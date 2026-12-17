"""Çalışan parser düğümünün (llm/05_parser_node.py) istek kimliği ve iptal testleri.

Gerçek ParserNode kurulur (ROS gerekir: source ros2_ws/install/setup.bash); yalnızca çözücü
sahtedir (yavaş "LLM" taklidi) ve yayıncılar yakalanır. ROS yoksa testler atlanır.
"""
import importlib.util
import os
import sys
import threading
import time
from types import SimpleNamespace

import pytest

rclpy = pytest.importorskip('rclpy')
msg_mod = pytest.importorskip('drone_interfaces.msg')
if not hasattr(msg_mod, 'MetinIstegi'):
    pytest.skip('drone_interfaces eski: ./scripts/derle.sh drone_interfaces', allow_module_level=True)
from drone_interfaces.msg import MetinIstegi, VoiceText  # noqa: E402
from std_msgs.msg import String  # noqa: E402

YOL = os.path.join(os.path.dirname(__file__), '..', '05_parser_node.py')
spec = importlib.util.spec_from_file_location('parser_dugumu_test', YOL)
pm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pm)


class YavasCozucu:
    """LLM taklidi: her cümleyi 'sure' saniyede çözer; çözdüğü sırayı kaydeder"""

    def __init__(self, sure=0.2):
        self.sure = sure
        self.cozulen = []

    def coz(self, metin, onceden_normalize=False):
        if metin == 'dur':
            return SimpleNamespace(komut_var=True, adimlar=[{'komut': 'dur'}], kuyruga_ekle=False,
                                   metin='dur', kaynak='acil', hata='', sure_ms=0, llm_ms=0)
        time.sleep(self.sure)
        self.cozulen.append(metin)
        if 'saçma' in metin:
            return SimpleNamespace(komut_var=False, adimlar=[], kuyruga_ekle=False, metin=metin,
                                   kaynak='llm', hata='bilinmiyor', sure_ms=1, llm_ms=1)
        return SimpleNamespace(komut_var=True, adimlar=[{'komut': 'kalk', 'metre': 5}], kuyruga_ekle=False,
                               metin=metin, kaynak='llm', hata='', sure_ms=1, llm_ms=1)


@pytest.fixture
def dugum():
    rclpy.init(args=['x', '--ros-args', '-p', 'llm_acik:=false'])
    n = pm.ParserNode()
    n.cozucu = YavasCozucu()
    n.yayinlanan = []  # (metin, istek_id)
    n.geri = []        # (durum, mesaj, istek_id)
    n.komut_pub = SimpleNamespace(publish=lambda m: n.yayinlanan.append((m.metin, m.istek_id)))
    n.feedback_pub = SimpleNamespace(publish=lambda f: n.geri.append((f.durum, f.mesaj, f.istek_id)))
    yield n
    n.destroy_node()
    rclpy.shutdown()


def istek(n, metin, istek_id):
    n._istek_cb(MetinIstegi(metin=metin, istek_id=istek_id, kaynak='telefon'))


def iptal(n, istek_id=''):
    n._iptal_cb(String(data=istek_id))


def bekle(kosul, sure=3.0):
    son = time.time() + sure
    while time.time() < son:
        if kosul():
            return True
        time.sleep(0.02)
    return False


def metinler(n):
    return [m for m, _ in n.yayinlanan]


# ---------------------------------------------------------------- kimlik taşınır
def test_cevap_istek_kimligini_tasir(dugum):
    istek(dugum, 'beş metre kalk', 'k-1-1')
    assert bekle(lambda: dugum.yayinlanan)
    assert dugum.yayinlanan[0][1] == 'k-1-1'
    assert any(i == 'k-1-1' and m.startswith('Komut işlendi') for _, m, i in dugum.geri)


def test_red_de_istek_kimligini_tasir(dugum):
    istek(dugum, 'saçma bir cümle', 'k-1-2')
    assert bekle(lambda: dugum.geri)
    assert dugum.geri[0][0] == 'REDDEDILDI' and dugum.geri[0][2] == 'k-1-2'


def test_ses_istegi_kimligi(dugum):
    dugum._ses_cb(VoiceText(metin='beş metre kalk', kaynak='telefon', istek_id='k-1-3'))
    assert bekle(lambda: dugum.yayinlanan)
    assert dugum.yayinlanan[0][1] == 'k-1-3'


def test_kimliksiz_kaynaklar_eskisi_gibi(dugum):
    dugum._metin_cb(String(data='beş metre kalk'))
    assert bekle(lambda: dugum.yayinlanan)
    assert dugum.yayinlanan[0][1] == ''


# ---------------------------------------------------------------- C: iptal yarışları
def test_iptal_ve_yeni_komut_ters_sirada_gelirse_yeni_komut_kaybolmaz(dugum):
    """telefon: iptal(#1) sonra metin(#2). İki ayrı topic: #2 önce işlenebilir. Eskiden #2 de iptal oluyordu."""
    istek(dugum, 'birinci komut', 'k-1-1')
    time.sleep(0.05)                       # #1 "LLM"de
    istek(dugum, 'ikinci komut', 'k-1-2')  # kötü sıra: #2 iptalden önce
    iptal(dugum, 'k-1-1')
    assert bekle(lambda: 'ikinci komut' in metinler(dugum))
    time.sleep(0.3)
    assert metinler(dugum) == ['ikinci komut']


def test_iptal_istekten_once_gelirse_istek_atilir(dugum):
    iptal(dugum, 'k-1-5')
    istek(dugum, 'beşinci komut', 'k-1-5')
    istek(dugum, 'altıncı komut', 'k-1-6')
    assert bekle(lambda: metinler(dugum) == ['altıncı komut'])
    assert 'beşinci komut' not in dugum.cozucu.cozulen  # LLM'e hiç gitmedi


def test_kuyruktaki_yalnizca_iptal_edilen_atilir(dugum):
    istek(dugum, 'birinci komut', 'k-1-1')  # işçi bununla meşgul
    time.sleep(0.05)
    istek(dugum, 'ikinci komut', 'k-1-2')
    istek(dugum, 'üçüncü komut', 'k-1-3')
    iptal(dugum, 'k-1-2')
    assert bekle(lambda: len(dugum.yayinlanan) >= 2, 4)
    time.sleep(0.4)
    assert metinler(dugum) == ['birinci komut', 'üçüncü komut']
    assert 'ikinci komut' not in dugum.cozucu.cozulen


def test_llm_calisirken_gelen_iptal_yayini_engeller(dugum):
    istek(dugum, 'uzun komut', 'k-1-9')
    time.sleep(0.05)
    iptal(dugum, 'k-1-9')
    time.sleep(0.5)
    assert dugum.yayinlanan == []
    assert dugum.cozucu.cozulen == ['uzun komut']  # çözüldü ama yayınlanmadı


def test_kontrol_ile_yayin_arasinda_iptal_kacmaz(dugum):
    """kontrol ve yayın tek kilit altında: iptal ya yayından ÖNCE işlenir (yayın olmaz) ya da yayın
    BİTTİKTEN sonra (o zaman executor kimliği iptal listesinde bulup durdurur)"""
    sira = []
    yayin_basladi = threading.Event()

    def yavas_yayin(m):
        yayin_basladi.set()
        time.sleep(0.2)
        sira.append('yayin_bitti')
    dugum.komut_pub = SimpleNamespace(publish=yavas_yayin)
    istek(dugum, 'komut', 'k-1-7')
    assert yayin_basladi.wait(3)
    iptal(dugum, 'k-1-7')  # yayın sürerken: kilidi bekler
    sira.append('iptal_islendi')
    assert sira == ['yayin_bitti', 'iptal_islendi']


def test_genel_iptal_bekleyenlerin_hepsini_atar(dugum):
    istek(dugum, 'birinci komut', 'k-1-1')
    time.sleep(0.05)
    istek(dugum, 'ikinci komut', 'k-1-2')
    iptal(dugum, '')
    time.sleep(0.6)
    assert dugum.yayinlanan == []


def test_acil_her_seyin_onune_gecer_ve_hemen_yayinlanir(dugum):
    istek(dugum, 'birinci komut', 'k-1-1')
    time.sleep(0.05)
    istek(dugum, 'dur', 'k-1-2')
    assert bekle(lambda: dugum.yayinlanan)
    assert dugum.yayinlanan[0] == ('dur', 'k-1-2')
    time.sleep(0.4)
    assert metinler(dugum) == ['dur']  # birinci komut iptal edildi


def test_iptal_defteri_sinirlidir():
    d = pm.IptalDefteri(boyut=3)
    for i in range(5):
        d.ekle(f'k{i}')
    assert 'k0' not in d and 'k1' not in d and 'k4' in d
    assert '' not in d
