"""UÇTAN UCA: telefon (WebSocket) -> telsiz köprüsü -> parser -> yürütücü, GERÇEK ROS düğümleri ve
gerçek DDS topic'leri üzerinden. Yalnızca LLM (yavaş çözücü taklidi) ve PX4 (sahte arayüz) sahtedir.

Çalışan sisteme karışmasın diye her test ayrı bir ROS_DOMAIN_ID ve yalnızca yerel keşifle koşar.
ROS / derlenmiş paketler yoksa atlanır.
"""
import asyncio
import importlib.util
import os
import random
import socket
import sys
import threading
import time
from types import SimpleNamespace

import pytest

rclpy = pytest.importorskip('rclpy')
pytest.importorskip('px4_msgs.msg')
msg = pytest.importorskip('drone_interfaces.msg')
if not hasattr(msg, 'MetinIstegi'):
    pytest.skip('drone_interfaces eski: ./scripts/derle.sh', allow_module_level=True)
from rclpy.executors import MultiThreadedExecutor  # noqa: E402
from std_msgs.msg import String  # noqa: E402

KOK = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(KOK, 'ros2_ws', 'src', 'mobile_bridge', 'test'))
sys.path.insert(0, os.path.join(KOK, 'ros2_ws', 'src', 'mission_executor', 'test'))
from test_kopru import Telefon  # noqa: E402
from test_istek import SahtePX4  # noqa: E402

_spec = importlib.util.spec_from_file_location('parser_entegrasyon', os.path.join(KOK, 'llm', '05_parser_node.py'))
pm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pm)


class YavasLLM:
    """'yavaş' geçen cümleleri 1.5 sn'de, diğerlerini hemen çözer; hepsi 30 sn 'bekle' görevi"""

    def coz(self, metin, onceden_normalize=False):
        if metin == 'dur':
            return SimpleNamespace(komut_var=True, adimlar=[{'komut': 'dur'}], kuyruga_ekle=False,
                                   metin='dur', kaynak='acil', hata='', sure_ms=0, llm_ms=0)
        if 'yavaş' in metin:
            time.sleep(1.5)
        return SimpleNamespace(komut_var=True, adimlar=[{'komut': 'bekle', 'saniye': 30.0}], kuyruga_ekle=False,
                               metin=metin, kaynak='llm', hata='', sure_ms=1, llm_ms=1)


def _bos_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@pytest.fixture
def sistem(tmp_path, monkeypatch):
    monkeypatch.setenv('ROS_DOMAIN_ID', str(random.randint(150, 230)))
    monkeypatch.setenv('ROS_AUTOMATIC_DISCOVERY_RANGE', 'LOCALHOST')
    from mobile_bridge import kopru_node
    from mission_executor import executor_node as en
    monkeypatch.setattr(kopru_node, 'VARSAYILAN_DIZIN', tmp_path)  # gerçek ~/.config'e dokunma
    port = _bos_port()
    k = 'telsiz_koprusu:'
    rclpy.init(args=['--ros-args',
                     '-p', f'{k}port:={port}', '-p', f'{k}host:=127.0.0.1', '-p', f'{k}tls:=false',
                     '-p', f'{k}stt_acik:=false', '-p', f'{k}token:=T', '-p', f'{k}komut_bekleme_s:=0.8',
                     '-p', 'command_parser:llm_acik:=false'])
    kopru = kopru_node.TelsizKoprusu()
    parser = pm.ParserNode()
    parser.cozucu = YavasLLM()
    yurutucu = en.MissionExecutorNode()
    yurutucu.px4 = SahtePX4()
    yurutucu._setpoint_hazir = True
    yurutucu.durum = en.HAVADA
    yurutucu.alinan = []  # (istek_id, yürütüldü mü)
    orijinal = yurutucu._komut_listesi_cb

    def kaydet(m):
        orijinal(m)
        yurutucu.alinan.append((m.istek_id, yurutucu.aktif_istek_id == m.istek_id and m.istek_id != ''))
    yurutucu.sub_command.callback = kaydet  # gerçek /drone/command aboneliği üzerinden
    test_dugumu = rclpy.create_node('entegrasyon_testi')
    pub_komut = test_dugumu.create_publisher(msg.CommandList, '/drone/command', 10)
    pub_iptal = test_dugumu.create_publisher(String, '/voice/iptal', 10)

    yurut = MultiThreadedExecutor(num_threads=6)
    for n in (kopru, parser, yurutucu, test_dugumu):
        yurut.add_node(n)
    t = threading.Thread(target=yurut.spin, daemon=True)
    t.start()
    time.sleep(1.0)  # DDS keşfi
    yield SimpleNamespace(port=port, kopru=kopru, parser=parser, yurutucu=yurutucu,
                          pub_komut=pub_komut, pub_iptal=pub_iptal)
    yurut.shutdown()
    kopru.kapat()
    for n in (kopru, parser, yurutucu, test_dugumu):
        n.destroy_node()
    rclpy.shutdown()
    t.join(5)


def calistir(senaryo):
    asyncio.run(senaryo())


async def _telefon(port):
    t = await Telefon(cihaz='entegrasyon').baglan(port)
    assert (await t.merhaba())['rol'] == 'operator'
    return t


async def _pingle(t, sure):
    son = time.time() + sure
    while time.time() < son:
        t.yolla('ping', t=1)
        await asyncio.sleep(0.25)


async def _topla(t, sure):
    """sure boyunca gelen mesajları toplar (ping atarak bağlantıyı canlı tutar)"""
    gelen, son = [], time.time() + sure
    while time.time() < son:
        t.yolla('ping', t=1)
        try:
            m = await t.al(zaman=0.25)
            if m['tip'] != 'pong':
                gelen.append(m)
        except asyncio.TimeoutError:
            pass
    return gelen


def test_mutlu_yol_komut_ve_geri_bildirim_kimlikle_doner(sistem):
    async def s():
        t = await _telefon(sistem.port)
        t.yolla('metin', id=1, metin='hızlı komut')
        gelen = await _topla(t, 2.0)
        komutlar = [m for m in gelen if m['tip'] == 'komut']
        assert [m['id'] for m in komutlar] == [1]
        assert any(m['tip'] == 'geri_bildirim' and m.get('id') == 1 and 'bekleniyor' in m['mesaj'] for m in gelen)
        assert sistem.yurutucu.aktif_istek_id.endswith('-1')
    calistir(s)


def test_yeni_komut_anlasilmamis_eskisinin_yerine_gecer(sistem):
    # köprü bekleme süresi gerçekçi olsun: #3, LLM #2 ile meşgulken kuyrukta bekler (vazgeçilen
    # istek LLM'i bitene kadar meşgul eder; HTTP isteği yarıda kesilemez)
    sistem.kopru.kopru.komut_bekleme_s = 5.0

    async def s():
        t = await _telefon(sistem.port)
        t.yolla('metin', id=2, metin='yavaş komut')   # LLM 1.5 sn
        await _pingle(t, 0.2)
        t.yolla('metin', id=3, metin='hızlı komut')
        gelen = await _topla(t, 3.0)                    # #2'nin LLM'i bitip yayınlamaya çalışsın
        assert [m['id'] for m in gelen if m['tip'] == 'komut'] == [3]
        assert any(m['tip'] == 'anlasilmadi' and m['id'] == 2 for m in gelen)
        yurutulen = [i for i, y in sistem.yurutucu.alinan if y]
        assert all(not i.endswith('-2') for i in yurutulen) and yurutulen[-1].endswith('-3')
    calistir(s)


def test_zaman_asimindan_sonra_gelen_cevap_hicbir_yerde_yurutulmez(sistem):
    async def s():
        t = await _telefon(sistem.port)
        t.yolla('metin', id=4, metin='yavaş komut')     # köprü 0.8 sn'de vazgeçer, LLM 1.5 sn
        gelen = await _topla(t, 3.0)
        assert any(m['tip'] == 'anlasilmadi' and m['id'] == 4 for m in gelen)
        assert [m for m in gelen if m['tip'] == 'komut'] == []          # sahipsiz kart yok
        assert all(not i.endswith('-4') for i, y in sistem.yurutucu.alinan if y)
        assert sistem.yurutucu.aktif is None                              # drone hiç kıpırdamadı
    calistir(s)


def test_iptalden_hemen_once_yayinlanan_komut_yurutucude_durdurulur(sistem):
    """parser'ın iptalden önce yayınladığı (yarış) komut DDS üzerinden gelir, iptal sonradan: durdurulur"""
    async def s():
        t = await _telefon(sistem.port)
        m = msg.CommandList()
        m.adimlar = [msg.DroneCommand(komut='bekle', saniye=30.0)]
        m.istek_id, m.metin, m.kaynak = 'yaris-1-1', 'yarış', 'llm'
        sistem.pub_komut.publish(m)
        await _pingle(t, 0.5)
        assert sistem.yurutucu.aktif_istek_id == 'yaris-1-1'
        sistem.pub_iptal.publish(String(data='yaris-1-1'))
        await _pingle(t, 0.5)
        assert sistem.yurutucu.aktif is None
        sistem.pub_komut.publish(m)  # aynı kimlik tekrar gelirse de yürütülmez
        await _pingle(t, 0.5)
        assert sistem.yurutucu.aktif is None
    calistir(s)


def test_acil_dur_kimlikli_bekleyenleri_de_temizler(sistem):
    async def s():
        t = await _telefon(sistem.port)
        t.yolla('metin', id=5, metin='yavaş komut')
        await _pingle(t, 0.2)
        t.yolla('acil_dur')
        gelen = await _topla(t, 2.5)
        assert any(m['tip'] == 'geri_bildirim' and m.get('acil') for m in gelen)
        assert [m for m in gelen if m['tip'] == 'komut' and m.get('id') == 5] == []
        assert all(not i.endswith('-5') for i, y in sistem.yurutucu.alinan if y)
    calistir(s)
