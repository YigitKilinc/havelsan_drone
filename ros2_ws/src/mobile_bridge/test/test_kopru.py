# -*- coding: utf-8 -*-
"""telsiz köprüsü testleri: gerçek soket üzerinden telefonu taklit eden istemci + sahte ros"""

import asyncio
import base64
import json
import os
import ssl
import struct
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from mobile_bridge.kopru import ACIL_METIN, Kopru  # noqa: E402
from mobile_bridge.protokol import adimlar_aciklamasi, adimlar_yapiliyor, okunur_mesaj, ses_parcasi_coz  # noqa: E402
from mobile_bridge.tls import parmak_izi, sertifika_uret, sunucu_baglami  # noqa: E402
from mobile_bridge.ws import kabul_anahtari, sunucu_baslat  # noqa: E402


# sahte ros ve telefon
class SahteRos:
    def __init__(self):
        self.metinler, self.sesler, self.acil, self.iptal = [], [], 0, 0
        self.ses_bitis_zamanlari = []
        self.istekler = []  # yayınlanan isteklerin kimlikleri (sırayla)
        self.iptal_idler = []  # iptal_yayinla argümanları ('' = hepsi)

    def iptal_yayinla(self, istek_id=''):
        self.iptal += 1
        self.iptal_idler.append(istek_id)

    def metin_yayinla(self, metin, istek_id=''):
        self.metinler.append(metin)
        self.istekler.append(istek_id)

    def ses_metni_yayinla(self, metin, konusma_s, t_konusma_bitti=None, istek_id=''):
        self.sesler.append((metin, konusma_s))
        self.ses_bitis_zamanlari.append(t_konusma_bitti)
        self.istekler.append(istek_id)

    def acil_dur_yayinla(self):
        self.acil += 1


def _son(ros):
    return ros.istekler[-1] if ros.istekler else ''


def parser_cevabi(kopru, ros, adimlar, metin='', kaynak='hizli_yol', kuyruga_ekle=False, istek_id=None):
    """parser'ın /drone/command'ı: varsayılan olarak SON isteğin kimliğiyle (gerçek parser gibi)"""
    kopru.ros_komut(adimlar, metin, kaynak, kuyruga_ekle, _son(ros) if istek_id is None else istek_id)


def geri_bildirim(kopru, ros, durum, mesaj, istek_id=None):
    """/drone/feedback: varsayılan olarak SON isteğin kimliğiyle"""
    kopru.ros_geri_bildirim(durum, mesaj, _son(ros) if istek_id is None else istek_id)


class Telefon:
    """maskeli çerçeveler yollayan minimal WebSocket istemcisi (flutter'ın yaptığı gibi)

    Testlerde bütün telefonlar 127.0.0.1'den bağlanır; gerçekte farklı telefonların ip'si farklıdır.
    Köprü 'aynı ip + aynı kimlik + aynı cihaz adı'nı aynı telefon sayar, bu yüzden her sahte
    telefonun varsayılan cihaz adı ayrıdır (aynı telefonu taklit etmek için cihaz= verin).
    """
    _sayac = 0

    def __init__(self, cihaz=None):
        Telefon._sayac += 1
        self.cihaz = cihaz or f'test-{Telefon._sayac}'

    async def baglan(self, port, yol='/telsiz', ssl_baglami=None):
        self.r, self.w = await asyncio.open_connection('127.0.0.1', port, ssl=ssl_baglami)
        anahtar = base64.b64encode(os.urandom(16)).decode()
        self.w.write((f'GET {yol} HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
                      f'Sec-WebSocket-Key: {anahtar}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        baslik = (await self.r.readuntil(b'\r\n\r\n')).decode()
        assert baslik.startswith('HTTP/1.1 101'), baslik
        assert kabul_anahtari(anahtar) in baslik
        return self

    def _cerceve(self, opkod, veri):
        maske = os.urandom(4)
        n = len(veri)
        baslik = (struct.pack('!BB', 0x80 | opkod, 0x80 | n) if n < 126
                  else struct.pack('!BBH', 0x80 | opkod, 0x80 | 126, n))
        self.w.write(baslik + maske + bytes(b ^ maske[i % 4] for i, b in enumerate(veri)))

    def yolla(self, tip, **alanlar):
        self._cerceve(0x1, json.dumps({'tip': tip, **alanlar}).encode())

    def ses(self, kimlik, sira, pcm):
        self._cerceve(0x2, struct.pack('<II', kimlik, sira) + pcm)

    async def al(self, zaman=2.0):
        b1, b2 = await asyncio.wait_for(self.r.readexactly(2), zaman)
        n = b2 & 0x7F
        if n == 126:
            (n,) = struct.unpack('!H', await self.r.readexactly(2))
        veri = await self.r.readexactly(n)
        if b1 & 0x0F == 0x8:
            return {'tip': '__kapandi__', 'kod': struct.unpack('!H', veri[:2])[0] if veri else None}
        return json.loads(veri)

    async def bekle(self, tip, zaman=2.0):
        """'tip' gelene kadar diğerlerini atla (ör. herkese giden bilgiler)"""
        while True:
            m = await self.al(zaman)
            if m['tip'] == tip:
                return m

    async def merhaba(self, token='T', rol='operator'):
        self.yolla('merhaba', surum=1, token=token, rol=rol, cihaz=self.cihaz)
        return await self.al()

    def kapat(self):
        self.w.close()


def calistir(senaryo, sunucu_ayari=None, **kopru_ayari):
    """köprüyü rastgele portta açıp senaryoyu (async) çalıştırır"""
    async def ana():
        ros = SahteRos()
        ayar = dict(token='T', bitis_sessizlik_s=0.1, acil_onay_s=0.3, komut_bekleme_s=1.0,
                ortak_token_modu='operator')  # eski testler ortak token'ı operatör sayar; yeni mod ayrı test edilir
        ayar.update(kopru_ayari)
        kopru = Kopru(ros, **ayar)
        sunucu = await sunucu_baslat(kopru.baglanti, '127.0.0.1', 0, **(sunucu_ayari or {}))
        port = sunucu.sockets[0].getsockname()[1]
        bekci = asyncio.ensure_future(kopru.bekci(0.05))
        try:
            await senaryo(port, kopru, ros)
        finally:
            bekci.cancel()
            sunucu.close()
            kopru.kapat()
    asyncio.run(ana())


async def bir_an():
    await asyncio.sleep(0.05)


# bağlantı ve yetki
def test_yanlis_token_reddedilir():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        assert (await t.merhaba(token='yanlis')) == {'tip': 'hata', 'kod': 'yetkisiz', 'mesaj': 'token yanlış'}
        assert (await t.al())['tip'] == '__kapandi__'
    calistir(s)


def test_art_arda_yanlis_token_adresi_suresiz_yasaklar():
    async def s(port, kopru, ros):
        for _ in range(3):
            t = await Telefon().baglan(port)
            assert (await t.merhaba(token='yanlis'))['mesaj'] == 'token yanlış'
            t.kapat()
        assert '127.0.0.1' in kopru.yasaklar and kopru.yasaklar['127.0.0.1'].otomatik
        await asyncio.sleep(0.3)  # süre dolmaz: doğru token bile yasak kalkana kadar reddedilir
        t = await Telefon().baglan(port)
        m = await t.merhaba(token='T')
        assert m['kod'] == 'yetkisiz' and 'yasaklandı' in m['mesaj']
        assert kopru.yasaklar['127.0.0.1'].deneme == 1
        t.kapat()
    calistir(s, hatali_deneme_siniri=3)


def test_dogru_token_hata_sayacini_sifirlar():
    async def s(port, kopru, ros):
        for token in ('yanlis', 'T', 'yanlis', 'T'):
            t = await Telefon().baglan(port)
            m = await t.merhaba(token=token)
            assert m['tip'] == ('hos_geldin' if token == 'T' else 'hata')
            t.kapat()
            await bir_an()
    calistir(s, hatali_deneme_siniri=2)


def test_baglanti_siniri_asilinca_503():
    async def s(port, kopru, ros):
        ilk = await Telefon().baglan(port)
        await ilk.merhaba()
        r, w = await asyncio.open_connection('127.0.0.1', port)
        w.write(b'GET /telsiz HTTP/1.1\r\nHost: x\r\n\r\n')
        assert (await r.readline()).startswith(b'HTTP/1.1 503')
        w.close()
        ilk.kapat()
    calistir(s, sunucu_ayari={'en_cok_baglanti': 1})


@pytest.fixture
def sertifika(tmp_path):
    sert, anah = tmp_path / 's.pem', tmp_path / 'a.pem'
    sertifika_uret(sert, anah)
    assert oct(anah.stat().st_mode & 0o777) == '0o600'
    return sert, anah


def _sabitleyen_istemci(beklenen_izi):
    """telefonun yaptığı gibi: CA yok, sertifikayı SHA-256 parmak izine göre doğrula"""
    baglam = ssl.create_default_context()
    baglam.check_hostname = False
    baglam.verify_mode = ssl.CERT_NONE

    async def dogrula(t):
        import hashlib
        der = t.w.get_extra_info('ssl_object').getpeercert(binary_form=True)
        assert hashlib.sha256(der).hexdigest().upper() == beklenen_izi
    return baglam, dogrula


def test_tls_wss_uzerinden_merhaba_ve_parmak_izi(sertifika):
    sert, anah = sertifika
    izi = parmak_izi(sert)
    assert len(izi) == 64

    async def s(port, kopru, ros):
        baglam, dogrula = _sabitleyen_istemci(izi)
        t = await Telefon().baglan(port, ssl_baglami=baglam)
        await dogrula(t)
        assert (await t.merhaba())['tip'] == 'hos_geldin'
        t.yolla('metin', id=1, metin='kalk')
        await bir_an()
        assert ros.metinler == ['kalk']
        t.kapat()
    calistir(s, sunucu_ayari={'ssl_baglami': sunucu_baglami(sert, anah)})


def test_tls_sunucusu_sifresiz_istemciyi_kabul_etmez(sertifika):
    async def s(port, kopru, ros):
        r, w = await asyncio.open_connection('127.0.0.1', port)
        w.write(b'GET /telsiz HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\n\r\n')
        veri = await asyncio.wait_for(r.read(100), 6.0)
        assert not veri.startswith(b'HTTP/1.1 101')
        w.close()
    calistir(s, sunucu_ayari={'ssl_baglami': sunucu_baglami(*sertifika)})


def test_tls_eski_surumu_reddeder(sertifika):
    async def s(port, kopru, ros):
        baglam = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        baglam.check_hostname, baglam.verify_mode = False, ssl.CERT_NONE
        try:
            baglam.maximum_version = ssl.TLSVersion.TLSv1_1
            baglam.minimum_version = ssl.TLSVersion.TLSv1
        except (ValueError, ssl.SSLError):
            pytest.skip('yerel openssl TLS 1.1 desteklemiyor')
        with pytest.raises((ssl.SSLError, ConnectionError)):
            await asyncio.open_connection('127.0.0.1', port, ssl=baglam)
    calistir(s, sunucu_ayari={'ssl_baglami': sunucu_baglami(*sertifika)})


def test_yanlis_yol_404():
    async def s(port, kopru, ros):
        r, w = await asyncio.open_connection('127.0.0.1', port)
        w.write(b'GET /baska HTTP/1.1\r\nHost: x\r\n\r\n')
        assert (await r.readline()).startswith(b'HTTP/1.1 404')
        w.close()
    calistir(s)


def test_tek_operator_ikincisi_izleyici_ve_ping():
    async def s(port, kopru, ros):
        a = await Telefon().baglan(port)
        h = await a.merhaba()
        assert h['tip'] == 'hos_geldin' and h['rol'] == 'operator' and h['yer_stt'] is False
        b = await Telefon().baglan(port)
        assert (await b.merhaba())['rol'] == 'izleyici'
        b.yolla('metin', id=5, metin='kalk')
        assert (await b.al()) == {'tip': 'hata', 'id': 5, 'kod': 'izleyici',
                                  'mesaj': 'izleyici komut veremez (yalnızca ACİL DUR)'}
        assert ros.metinler == []
        b.yolla('ping', t=123)
        assert (await b.al()) == {'tip': 'pong', 't': 123}
    calistir(s)


# metin turu
def test_metin_komut_yurutme_tamamlandi():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=7, metin='kuzeye 50 metre git', kaynak='klavye')
        await bir_an()
        assert ros.metinler == ['kuzeye 50 metre git']
        parser_cevabi(kopru, ros, [{'komut': 'git_yon', 'yon': 'kuzey', 'metre': 50.0}], 'kuzey 50 m git', 'hizli_yol', False)
        k = await t.al()
        assert k['tip'] == 'komut' and k['id'] == 7 and k['aciklama'] == 'kuzeye 50 m git'
        assert k['sesli'] == 'Drone kuzeye 50 metre gidiyor.'  # telefon bunu okur
        geri_bildirim(kopru, ros, 'YURUTULUYOR', 'Komut işlendi (hizli_yol): 1 adım.')
        geri_bildirim(kopru, ros, 'YURUTULUYOR', 'kuzey yönünde 50.0 m ilerleniyor.')
        assert (await t.al()) == {'tip': 'geri_bildirim', 'id': 7, 'durum': 'yurutuyor',
                                  'mesaj': 'kuzey yönünde 50.0 m ilerleniyor.', 'sessiz': True}
        geri_bildirim(kopru, ros, 'HAVADA', "'git_yon' adımı tamamlandı.")
        assert (await t.al()) == {'tip': 'geri_bildirim', 'id': 7, 'durum': 'yurutuyor',
                                  'mesaj': 'Drone hedefe ulaştı.'}  # sessiz yok: okunur
        assert (await t.al()) == {'tip': 'geri_bildirim', 'id': 7, 'durum': 'tamamlandi', 'mesaj': ''}
        assert kopru.aktif is None
    calistir(s)


def test_cok_adimda_havada_sonrasi_yeni_adim_turu_bitirmez():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=1, metin='kalk ve yüksel')
        await bir_an()
        parser_cevabi(kopru, ros, [{'komut': 'kalk', 'metre': 3.0}, {'komut': 'yuksel', 'metre': 5.0}], 'm', 'llm', False)
        await t.bekle('komut')
        geri_bildirim(kopru, ros, 'HAVADA', "'kalk' adımı tamamlandı.")
        geri_bildirim(kopru, ros, 'YURUTULUYOR', "'yuksel': hedef irtifa 8.0 m.")  # 1.5 sn dolmadan
        await asyncio.sleep(0.2)
        assert kopru.aktif is not None  # bitiş zamanlayıcısı iptal edildi
    calistir(s)


def test_parser_anlamazsa_anlasilmadi_executor_reddederse_reddedildi():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=2, metin='bugün hava nasıl')
        await bir_an()
        geri_bildirim(kopru, ros, 'REDDEDILDI', "Anlaşılamadı: 'bugün hava nasıl'")
        assert (await t.al()) == {'tip': 'anlasilmadi', 'id': 2, 'sebep': "Anlaşılamadı: 'bugün hava nasıl'"}
        t.yolla('metin', id=3, metin='kuzeye 80 metre git')
        await bir_an()
        parser_cevabi(kopru, ros, [{'komut': 'git_yon'}], 'm', 'hizli_yol', False)
        await t.bekle('komut')
        geri_bildirim(kopru, ros, 'REDDEDILDI', 'Tek adımda maksimum 50 m gidilebilir')
        assert (await t.al()) == {'tip': 'geri_bildirim', 'id': 3, 'durum': 'reddedildi',
                                  'mesaj': 'Tek adımda maksimum 50 m gidilebilir'}
    calistir(s)


def test_parser_cevap_vermezse_zaman_asimi():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=4, metin='kalk')
        m = await t.al(zaman=3)
        assert m['tip'] == 'anlasilmadi' and 'parser' in m['sebep']
    calistir(s, komut_bekleme_s=0.2)


def test_zaman_asiminda_parser_iptal_edilir():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=4, metin='karmaşık cümle')
        await t.bekle('anlasilmadi', zaman=3)
        assert ros.iptal == 1  # geç gelen llm cevabı yürütülmesin
    calistir(s, komut_bekleme_s=0.2)


def test_telefon_iptali_yalnizca_komut_gelmeden_gecerli():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=5, metin='karmaşık cümle')
        await bir_an()
        t.yolla('iptal', id=5)
        await bir_an()
        assert ros.iptal == 1 and kopru.aktif is None
        # komut geldikten sonra 'iptal' drone'u durdurmaz (o iş acil dur'un)
        t.yolla('metin', id=6, metin='kalk')
        await bir_an()
        parser_cevabi(kopru, ros, [{'komut': 'kalk'}], 'kalk', 'hizli_yol', False)
        await t.bekle('komut')
        t.yolla('iptal', id=6)
        await bir_an()
        assert ros.iptal == 1 and kopru.aktif is not None and ros.acil == 0
    calistir(s)


def test_kendi_acil_mesaji_komut_sayilmaz():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=9, metin='kalk')
        await bir_an()
        parser_cevabi(kopru, ros, [{'komut': 'dur'}], ACIL_METIN, 'acil', False)
        await bir_an()
        assert kopru.aktif.asama == 'komut'  # hâlâ parser bekleniyor
    calistir(s)


# acil dur
def test_acil_dur_onayi_ve_zaman_asimi():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('acil_dur')
        await bir_an()
        assert ros.acil == 1 and ros.iptal == 1  # parser'daki bekleyen cümle de iptal
        geri_bildirim(kopru, ros, 'ACIL_DURDURULDU', 'Acil durdurma tetiklendi. Drone sabitlendi.')
        assert (await t.al()) == {'tip': 'geri_bildirim', 'acil': True, 'durum': 'acil_dur',
                                  'mesaj': 'Acil durdurma tetiklendi. Drone sabitlendi.'}
        t.yolla('acil_dur')  # bu sefer executor cevap vermiyor
        m = await t.al()
        assert m['acil'] is True and m['durum'] == 'hata' and 'onay' in m['mesaj']
    calistir(s)


def test_izleyici_de_acil_dur_verebilir():
    async def s(port, kopru, ros):
        a = await Telefon().baglan(port)
        await a.merhaba()
        b = await Telefon().baglan(port)
        await b.merhaba(rol='izleyici')
        b.yolla('acil_dur')
        await bir_an()
        assert ros.acil == 1
    calistir(s)


# ses (whisper)
def sahte_stt(pcm):
    return ('kuzeye 50 metre git', 123.0) if len(pcm) > 0 else ('', 0.0)


def test_ses_yalnizca_yazi_komut_calistirmaz():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        assert (await t.merhaba())['yer_stt'] is True
        t.yolla('ptt_basla', id=11, yalnizca_stt=True)
        for i in range(25):  # 25 x 20 ms = 0,5 sn
            t.ses(11, i, bytes(640))
        t.yolla('ptt_bitti', id=11, parca_sayisi=25)
        assert (await t.al()) == {'tip': 'isleniyor', 'id': 11, 'kayip_parca': 0}
        d = await t.al()
        assert d['tip'] == 'duyuldu' and d['metin'] == 'kuzeye 50 metre git' and d['stt_ms'] == 123
        await bir_an()
        assert ros.sesler == [] and kopru.aktif is None
    calistir(s, stt=sahte_stt)


def test_ses_telsiz_modu_parsera_gider_ve_kayip_parca_sessizlikle_doldurulur():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('ptt_basla', id=12)
        for i in range(25):
            if i != 7:  # 25 parçadan 1'i kayıp (%4 < %5 eşiği)
                t.ses(12, i, bytes(640 * 5))
        t.yolla('ptt_bitti', id=12, parca_sayisi=25)
        assert (await t.al())['kayip_parca'] == 1
        assert (await t.al())['tip'] == 'duyuldu'
        await bir_an()
        # kayıp parçanın yeri sessizlikle dolduruldu: süre 25 parça (2.5 sn), 24 değil
        assert ros.sesler == [('kuzeye 50 metre git', pytest.approx(2.5))]
        assert kopru.aktif.id == 12
    calistir(s, stt=sahte_stt)


def test_kisa_ses_ve_stt_yoksa():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('ptt_basla', id=13)
        t.ses(13, 0, bytes(640))
        t.yolla('ptt_bitti', id=13, parca_sayisi=1)
        await t.bekle('isleniyor')
        assert (await t.al()) == {'tip': 'anlasilmadi', 'id': 13, 'sebep': 'ses çok kısa'}
        kopru.stt = None
        t.yolla('ptt_basla', id=14)
        assert (await t.al())['kod'] == 'stt_yok'
    calistir(s, stt=sahte_stt)


# telsiz koptu
def test_operator_koparsa_drone_durur_izleyiciye_bildirilir():
    async def s(port, kopru, ros):
        a = await Telefon().baglan(port)
        await a.merhaba()
        b = await Telefon().baglan(port)
        await b.merhaba()
        a.yolla('metin', id=1, metin='kalk')
        await bir_an()
        a.kapat()
        m = await b.bekle('geri_bildirim')
        assert m['durum'] == 'telsiz_koptu'
        assert ros.acil == 1 and ros.iptal == 1 and kopru.operator is None
    calistir(s)


def test_komut_vermeyen_operator_ayrilirsa_dur_yok():
    async def s(port, kopru, ros):
        a = await Telefon().baglan(port)
        await a.merhaba()
        a.kapat()
        await asyncio.sleep(0.2)
        assert ros.acil == 0 and kopru.operator is None
    calistir(s)


def test_bekci_sessiz_operatoru_dusurur():
    async def s(port, kopru, ros):
        a = await Telefon().baglan(port)
        await a.merhaba()
        a.yolla('metin', id=1, metin='kalk')  # sonra hiç ping yok
        m = await a.bekle('__kapandi__', zaman=2)
        assert m['kod'] == 1001 and ros.acil == 1
    calistir(s, olum_s=0.3, komut_bekleme_s=5)


# protokol yardımcıları
def test_aciklama_ve_ses_parcasi():
    assert adimlar_aciklamasi([{'komut': 'kalk', 'metre': 3.0}, {'komut': 'don', 'derece': -45.0},
                               {'komut': 'git_yon', 'yon': 'ileri', 'metre': 20.0, 'hiz': 6.94},
                               {'komut': 'yere_git', 'ad': 'armada'}]) == \
        "3 m'ye kalk → sola 45° dön → ileri 20 m git (6.94 m/s) → armada konumuna git"
    assert ses_parcasi_coz(struct.pack('<II', 7, 3) + b'\x01\x00') == (7, 3, b'\x01\x00')
    assert ses_parcasi_coz(b'\x00\x01') is None
    assert ses_parcasi_coz(struct.pack('<II', 7, 3) + b'\x01') is None  # tek bayt pcm


def test_sesli_cumleler():
    assert adimlar_yapiliyor([{'komut': 'kalk', 'metre': 3.0}, {'komut': 'don', 'derece': -45.0},
                              {'komut': 'git_yon', 'yon': 'sag', 'metre': 2.5}, {'komut': 'eve_don'}]) == \
        'Drone 3 metre yüksekliğe kalkıyor, ardından sola 45 derece dönüyor, ' \
        'ardından sağa 2.5 metre gidiyor, ardından eve dönüyor.'
    assert adimlar_yapiliyor([{'komut': 'kalk'}]) == 'Drone kalkıyor.'
    assert adimlar_yapiliyor([{'komut': 'don', 'yon': 'sol', 'derece': 90.0}]) == 'Drone sola 90 derece dönüyor.'
    assert adimlar_yapiliyor([{'komut': 'git_yon', 'yon': 'ileri', 'saniye': 5.0}]) == 'Drone ileri 5 saniye gidiyor.'
    assert adimlar_yapiliyor([]) == ''
    # parser'ın üretebildiği her komutun bir cümlesi var
    for k in ('kalk', 'in', 'yuksel', 'alcal', 'irtifaya_cik', 'git_yon', 'don', 'git_koordinat',
              'yakin_yere_git', 'yere_git', 'bekle', 'hiz_ayarla', 'eve_don', 'dur'):
        assert 'komutu uyguluyor' not in adimlar_yapiliyor([{'komut': k}]), k
    assert okunur_mesaj("'yuksel' adımı tamamlandı.") == 'Drone yükseldi.'
    assert okunur_mesaj("'bilinmeyen' adımı tamamlandı.") == "'bilinmeyen' adımı tamamlandı."
    assert okunur_mesaj('İniş başarıyla tamamlandı.') == 'İniş başarıyla tamamlandı.'


# yönetici: günlük ve kullanıcı yönetimi
async def yonetici(port, token='A'):
    t = await Telefon().baglan(port)
    t.yolla('merhaba', surum=1, admin_token=token, rol='admin', cihaz='admin')
    return t


def test_yonetici_yanlis_anahtarla_girilemez_ve_ayni_sayaca_yazilir():
    async def s(port, kopru, ros):
        for _ in range(2):
            t = await yonetici(port, 'yanlis')
            m = await t.al()
            assert m['kod'] == 'yetkisiz' and 'yönetici anahtarı' in m['mesaj']
            t.kapat()
        assert '127.0.0.1' in kopru.yasaklar
    calistir(s, admin_token='A', hatali_deneme_siniri=2)


def test_yonetici_yasakli_adresten_girip_yasagi_kaldirabilir():
    async def s(port, kopru, ros):
        for _ in range(2):
            t = await Telefon().baglan(port)
            await t.merhaba(token='yanlis')
            t.kapat()
        assert '127.0.0.1' in kopru.yasaklar
        a = await yonetici(port)  # aynı (yasaklı) adres; doğru yönetici anahtarı yasağı aşar
        assert (await a.al())['tip'] == 'hos_geldin'
        d = await a.bekle('admin_durum')
        assert [y['ip'] for y in d['yasaklar']] == ['127.0.0.1'] and d['yasaklar'][0]['otomatik']
        a.yolla('yasak_kaldir', ip='127.0.0.1')
        assert (await a.bekle('admin_yasaklar'))['yasaklar'] == []
        t = await Telefon().baglan(port)  # artık normal kullanıcı da girer
        assert (await t.merhaba(token='T'))['tip'] == 'hos_geldin'
    calistir(s, admin_token='A', hatali_deneme_siniri=2)


def test_yonetici_ip_yasaklar_baglantiyi_koparir_ve_yasak_yeniden_acilista_korunur(tmp_path):
    dosya = tmp_path / 'yasaklar.json'

    async def s(port, kopru, ros):
        a = await yonetici(port)
        await a.bekle('admin_durum')
        t = await Telefon().baglan(port)
        assert (await t.merhaba())['tip'] == 'hos_geldin'
        a.yolla('yasakla', ip='127.0.0.1')
        assert [y['ip'] for y in (await a.bekle('admin_yasaklar'))['yasaklar']] == ['127.0.0.1']
        assert (await t.bekle('__kapandi__'))['kod'] == 1008  # bağlı kullanıcı atıldı
        assert (await a.al())['tip'] in ('admin_log', 'pong')  # yönetici oturumu açık kaldı
        assert oct(dosya.stat().st_mode & 0o777) == '0o600'
        kopru2 = Kopru(SahteRos(), token='T', yasak_dosyasi=dosya)
        assert kopru2.yasaklar['127.0.0.1'].sebep.startswith('yönetici elle')
        kopru2.kapat()
    calistir(s, admin_token='A', yasak_dosyasi=dosya)


def test_yonetici_gecersiz_ip_ve_olmayan_yasak_hata_verir():
    async def s(port, kopru, ros):
        a = await yonetici(port)
        await a.bekle('admin_durum')
        a.yolla('yasakla', ip='abc')
        assert (await a.bekle('hata'))['kod'] == 'gecersiz_ip'
        a.yolla('yasak_kaldir', ip='10.0.0.9')
        assert (await a.bekle('hata'))['kod'] == 'yasak_yok'
    calistir(s, admin_token='A')


def test_yonetici_kapaliysa_reddedilir():
    async def s(port, kopru, ros):
        t = await yonetici(port, '')
        assert (await t.al())['kod'] == 'admin_kapali'
    calistir(s)


def test_yonetici_acilista_durum_ve_canli_log_alir():
    async def s(port, kopru, ros):
        a = await yonetici(port)
        assert (await a.al())['tip'] == 'hos_geldin'
        d = await a.al()
        assert d['tip'] == 'admin_durum' and d['yasaklar'] == []
        assert any('bağlandı: admin' in k['mesaj'] for k in d['loglar'])
        t = await Telefon().baglan(port)
        await t.merhaba(token='yanlis')
        log = await a.bekle('admin_log')
        assert 'yanlış token' in log['mesaj'] and log['seviye'] == 'warn' and log['t'] > 0
    calistir(s, admin_token='A')


def test_normal_kullanici_yonetici_komutu_veremez():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('kullanici_ekle', ad='Ali', rol='yonetici')
        assert (await t.bekle('hata'))['kod'] == 'admin_gerekli'
        assert kopru.kullanicilar == {}
    calistir(s, admin_token='A')


def test_yonetici_drone_komutu_veremez_ve_geri_bildirim_almaz():
    async def s(port, kopru, ros):
        a = await yonetici(port)
        await a.bekle('admin_durum')
        a.yolla('metin', id=1, metin='kalk')
        assert (await a.bekle('hata'))['kod'] == 'bilinmeyen_tip'
        assert ros.metinler == []
        geri_bildirim(kopru, ros, 'HAVADA', 'x')  # drone bilgisi yöneticiye gitmez
        a.yolla('ping', t=1)
        assert (await a.bekle('pong'))['t'] == 1
    calistir(s, admin_token='A')


# kişisel kullanıcılar: token'a bağlı rol, iptal, kalıcılık, ortak token geçişi
async def kullanici_olustur(a, ad, rol):
    a.yolla('kullanici_ekle', ad=ad, rol=rol)
    return await a.bekle('kullanici_adresi')


async def kisi(port, token, rol='operator'):
    """kişisel token ile bağlanır; (telefon, ilk cevap)"""
    t = await Telefon().baglan(port)
    return t, await t.merhaba(token=token, rol=rol)


async def yonetici_hazir(port):
    a = await yonetici(port)
    assert (await a.al())['tip'] == 'hos_geldin'
    await a.bekle('admin_durum')
    return a


def test_rol_token_a_baglidir_izleyici_token_operator_olamaz():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        op = await kullanici_olustur(a, 'Ali', 'operator')
        izl = await kullanici_olustur(a, 'Veli', 'izleyici')
        assert op['rol'] == 'operator' and op['token'] != izl['token'] and len(op['token']) >= 20

        t, m = await kisi(port, izl['token'], rol='operator')  # operatör ister, token izleyici
        assert m['tip'] == 'hos_geldin' and m['rol'] == 'izleyici' and m['operator'] is False
        t.yolla('metin', id=1, metin='kalk')
        assert (await t.bekle('hata'))['kod'] == 'izleyici'
        assert ros.metinler == []
        t.kapat()

        t, m = await kisi(port, op['token'], rol='izleyici')  # operatör token'ı izleyici de olabilir
        assert m['rol'] == 'izleyici'
        t.kapat()
        await bir_an()

        t, m = await kisi(port, op['token'])
        assert m['rol'] == 'operator'
        t.yolla('metin', id=2, metin='kalk')
        await bir_an()
        assert ros.metinler == ['kalk']
        t.kapat()
    calistir(s, admin_token='A')


def test_ayni_anda_tek_operator_kurali_kisisel_tokenlarda_da_gecerli():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        bir = await kullanici_olustur(a, 'Bir', 'operator')
        iki = await kullanici_olustur(a, 'Iki', 'operator')
        yon = await kullanici_olustur(a, 'Yon', 'yonetici')
        t1, m1 = await kisi(port, bir['token'])
        t2, m2 = await kisi(port, iki['token'])
        t3, m3 = await kisi(port, yon['token'])  # yönetici rolü de operatör slotunu paylaşır
        assert (m1['rol'], m2['rol'], m3['rol']) == ('operator', 'izleyici', 'izleyici')
        t1.kapat()
        await bir_an()
        t4, m4 = await kisi(port, iki['token'])  # slot boşaldı
        assert m4['rol'] == 'operator'
        for t in (t2, t3, t4):
            t.kapat()
    calistir(s, admin_token='A')


def test_ortak_token_gecis_modlari():
    async def izleyici_modu(port, kopru, ros):
        t, m = await kisi(port, 'T', rol='operator')
        assert m['rol'] == 'izleyici'
        t.yolla('metin', id=1, metin='kalk')
        assert (await t.bekle('hata'))['kod'] == 'izleyici'
        assert ros.metinler == []
        t.kapat()
    calistir(izleyici_modu, ortak_token_modu='izleyici')

    async def operator_modu(port, kopru, ros):
        t, m = await kisi(port, 'T')
        assert m['rol'] == 'operator'
        t.kapat()
    calistir(operator_modu, ortak_token_modu='operator')

    async def kapali_modu(port, kopru, ros):
        a = await yonetici_hazir(port)
        op = await kullanici_olustur(a, 'Ali', 'operator')
        t, m = await kisi(port, 'T')
        assert m['kod'] == 'yetkisiz' and 'ortak token kapalı' in m['mesaj']
        t.kapat()
        t, m = await kisi(port, op['token'])  # kişisel token çalışır
        assert m['rol'] == 'operator'
        t.kapat()
    calistir(kapali_modu, ortak_token_modu='kapali', admin_token='A')


def test_varsayilan_ortak_token_modu_operatordur_ve_gecersiz_mod_reddedilir():
    async def s(port, kopru, ros):
        assert kopru.ortak_token_modu == 'operator'
        t, m = await kisi(port, 'T')
        assert m['rol'] == 'operator'  # tek kişilik kullanım: ortak token komut verebilir
        t.kapat()
    calistir(s)
    with pytest.raises(ValueError):
        Kopru(SahteRos(), ortak_token_modu='herkes')
    assert Kopru.__init__.__defaults__ is not None
    import inspect
    assert inspect.signature(Kopru.__init__).parameters['ortak_token_modu'].default == 'operator'


def test_kullanici_listesi_kalicidir_token_listede_ve_logda_yoktur(tmp_path):
    dosya = tmp_path / 'kullanicilar.json'

    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        yeni = await kullanici_olustur(a, '  Ayşe   Yılmaz ', 'operator')
        assert yeni['ad'] == 'Ayşe Yılmaz'
        a.yolla('admin_durum_iste')
        durum = await a.bekle('admin_durum')
        liste = durum['kullanicilar']
        assert [(k['ad'], k['rol'], k['iptal']) for k in liste] == [('Ayşe Yılmaz', 'operator', False)]
        assert yeni['token'] not in json.dumps(durum)  # liste ve günlükte token yok
        assert all(yeni['token'] not in k['mesaj'] for k in kopru.gunluk)
        assert oct(dosya.stat().st_mode & 0o777) == '0o600'
        assert json.loads(dosya.read_text())[0]['token'] == yeni['token']

        kopru2 = Kopru(SahteRos(), token='T', kullanici_dosyasi=dosya)  # "yeniden başlatma"
        assert [(u.ad, u.rol, u.token) for u in kopru2.kullanicilar.values()] == [
            ('Ayşe Yılmaz', 'operator', yeni['token'])]
        kopru2.kapat()
    calistir(s, admin_token='A', kullanici_dosyasi=dosya)


def test_bozuk_kullanici_dosyasi_koprüyu_cokertmez(tmp_path):
    dosya = tmp_path / 'kullanicilar.json'
    dosya.write_text('{bozuk')
    kopru = Kopru(SahteRos(), kullanici_dosyasi=dosya)
    assert kopru.kullanicilar == {} and any('okunamadı' in k['mesaj'] for k in kopru.gunluk)
    kopru.kapat()


def test_kisisel_adres_ortak_tabana_kullanici_tokeni_eklenir():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        y = await kullanici_olustur(a, 'Ali', 'izleyici')
        assert y['adres'] == f"wss://10.0.0.5:8765/telsiz?parmakizi=ABCDEF0123456789&token={y['token']}"
        a.yolla('kullanici_adresi_iste', id=y['id'])
        assert (await a.bekle('kullanici_adresi')) == {'tip': 'kullanici_adresi', **{
            k: y[k] for k in ('id', 'ad', 'rol', 'token', 'adres')}}
    calistir(s, admin_token='A', adres_tabani='wss://10.0.0.5:8765/telsiz?parmakizi=ABCDEF0123456789')


def test_token_iptali_oturumu_atar_drone_durur_ip_yasaklanmaz():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        u = await kullanici_olustur(a, 'Ali', 'operator')
        t, m = await kisi(port, u['token'])
        assert m['rol'] == 'operator'
        t.yolla('metin', id=1, metin='kalk')
        await bir_an()
        a.yolla('kullanici_iptal', id=u['id'])
        assert [k['iptal'] for k in (await a.bekle('admin_kullanicilar'))['kullanicilar']] == [True]
        assert (await t.bekle('__kapandi__'))['kod'] == 1008
        await bir_an()
        assert ros.acil == 1  # komut vermiş operatörün oturumu düştü: güvenlik için drone durdu
        for _ in range(4):  # sınırın (2) üstünde denemeler: iptal edilmiş token ip yasağına sayılmaz
            t, m = await kisi(port, u['token'])
            assert m['kod'] == 'yetkisiz' and 'iptal edildi' in m['mesaj']
            t.kapat()
        assert kopru.yasaklar == {}
    calistir(s, admin_token='A', hatali_deneme_siniri=2)


def test_token_yenile_eskisini_oldurur_yenisini_acar_iptali_kaldirir():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        u = await kullanici_olustur(a, 'Ali', 'operator')
        a.yolla('kullanici_iptal', id=u['id'])
        await a.bekle('admin_kullanicilar')
        a.yolla('token_yenile', id=u['id'])
        yeni = await a.bekle('kullanici_adresi')
        assert yeni['token'] != u['token'] and yeni['id'] == u['id']
        assert [k['iptal'] for k in kopru.kullanici_listesi()] == [False]
        t, m = await kisi(port, u['token'])
        assert m['mesaj'] == 'token yanlış'  # eski token artık tanınmıyor
        t.kapat()
        t, m = await kisi(port, yeni['token'])
        assert m['rol'] == 'operator'
        t.kapat()
    calistir(s, admin_token='A')


def test_rol_degisince_oturum_kapanir_yeni_rolle_girer_yonetici_kendi_tokeniyle_yonetir():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        u = await kullanici_olustur(a, 'Ali', 'operator')
        t, m = await kisi(port, u['token'])
        assert m['rol'] == 'operator'
        a.yolla('kullanici_rol', id=u['id'], rol='izleyici')
        assert (await a.bekle('admin_kullanicilar'))['kullanicilar'][0]['rol'] == 'izleyici'
        assert (await t.bekle('__kapandi__'))['kod'] == 1008
        t, m = await kisi(port, u['token'])
        assert m['rol'] == 'izleyici'  # operatör istese de token artık izleyici
        t.kapat()

        # yöneticiliğe terfi: kendi token'ıyla (yönetici anahtarı olmadan) yönetici oturumu açar
        a.yolla('kullanici_rol', id=u['id'], rol='yonetici')
        await a.bekle('admin_kullanicilar')
        t = await Telefon().baglan(port)
        t.yolla('merhaba', surum=1, token=u['token'], rol='admin', cihaz='ali')
        assert (await t.al())['rol'] == 'admin'
        assert [k['ad'] for k in (await t.bekle('admin_durum'))['kullanicilar']] == ['Ali']
        t.kapat()

        # görevden alınınca yönetici girişi kapanır
        a.yolla('kullanici_rol', id=u['id'], rol='operator')
        await a.bekle('admin_kullanicilar')
        t = await Telefon().baglan(port)
        t.yolla('merhaba', surum=1, token=u['token'], rol='admin', cihaz='ali')
        m = await t.al()
        assert m['kod'] == 'yetkisiz' and 'yönetici yetkisi' in m['mesaj']
        t.kapat()
    calistir(s, admin_token='A')


def test_operator_tokeniyle_yonetici_istemek_ip_sayacina_yazilir():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        u = await kullanici_olustur(a, 'Ali', 'operator')
        for _ in range(2):
            t = await Telefon().baglan(port)
            t.yolla('merhaba', surum=1, token=u['token'], rol='admin', cihaz='x')
            assert (await t.al())['kod'] == 'yetkisiz'
            t.kapat()
        assert '127.0.0.1' in kopru.yasaklar
    calistir(s, admin_token='A', hatali_deneme_siniri=2)


def test_ban_ip_iptal_token_ayri_calisir():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        u = await kullanici_olustur(a, 'Ali', 'operator')
        a.yolla('yasakla', ip='127.0.0.1')
        await a.bekle('admin_yasaklar')
        assert kopru.kullanicilar[u['id']].iptal is False  # ban kullanıcıyı iptal etmez
        t, m = await kisi(port, u['token'])
        assert m['kod'] == 'yetkisiz' and 'yasaklandı' in m['mesaj']  # geçerli token ip yasağını aşamaz
        t.kapat()
        a.yolla('yasak_kaldir', ip='127.0.0.1')
        await a.bekle('admin_yasaklar')
        t, m = await kisi(port, u['token'])
        assert m['rol'] == 'operator'
        t.kapat()
        await bir_an()
        a.yolla('kullanici_iptal', id=u['id'])
        await a.bekle('admin_kullanicilar')
        assert kopru.yasaklar == {}  # iptal ip yasağı koymaz
        t, m = await kisi(port, u['token'])
        assert 'iptal edildi' in m['mesaj']
        t.kapat()
    calistir(s, admin_token='A')


def test_kullanici_yonetimi_dogrulama_hatalari():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        for alanlar, kod in [
            (dict(tip='kullanici_ekle', ad='   ', rol='operator'), 'gecersiz_ad'),
            (dict(tip='kullanici_ekle', ad='Ali', rol='root'), 'gecersiz_rol'),
            (dict(tip='kullanici_rol', id='yok', rol='operator'), 'kullanici_yok'),
            (dict(tip='kullanici_iptal', id='yok'), 'kullanici_yok'),
            (dict(tip='token_yenile', id='yok'), 'kullanici_yok'),
            (dict(tip='kullanici_adresi_iste', id='yok'), 'kullanici_yok'),
        ]:
            a.yolla(**alanlar)
            assert (await a.bekle('hata'))['kod'] == kod
        u = await kullanici_olustur(a, 'Ali', 'operator')
        a.yolla('kullanici_rol', id=u['id'], rol='root')
        assert (await a.bekle('hata'))['kod'] == 'gecersiz_rol'
        assert [x['rol'] for x in kopru.kullanici_listesi()] == ['operator']
    calistir(s, admin_token='A')


def test_operator_kullanici_kullanici_yonetemez():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        u = await kullanici_olustur(a, 'Ali', 'operator')
        t, _ = await kisi(port, u['token'])
        for tip, alan in [('kullanici_ekle', dict(ad='Hile', rol='yonetici')), ('kullanici_rol', dict(id=u['id'], rol='yonetici')),
                          ('kullanici_iptal', dict(id=u['id'])), ('token_yenile', dict(id=u['id'])),
                          ('kullanici_adresi_iste', dict(id=u['id']))]:
            t.yolla(tip, **alan)
            assert (await t.bekle('hata'))['kod'] == 'admin_gerekli'
        assert [x['rol'] for x in kopru.kullanici_listesi()] == ['operator']
    calistir(s, admin_token='A')


def test_hos_geldin_kullanici_adi_ve_token_yetkisini_tasir():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        op = await kullanici_olustur(a, 'Ali Veli', 'operator')
        izl = await kullanici_olustur(a, 'Zeynep', 'izleyici')
        yon = await kullanici_olustur(a, 'Yasemin', 'yonetici')

        t, m = await kisi(port, op['token'])
        assert (m['kullanici'], m['yetki'], m['rol'], m['operator']) == ('Ali Veli', 'operator', 'operator', True)
        t2, m2 = await kisi(port, yon['token'])  # yönetici rolü ama operatör yuvası dolu
        assert (m2['kullanici'], m2['yetki'], m2['rol']) == ('Yasemin', 'yonetici', 'izleyici')
        t3, m3 = await kisi(port, izl['token'], rol='operator')
        assert (m3['kullanici'], m3['yetki'], m3['rol']) == ('Zeynep', 'izleyici', 'izleyici')
        t4, m4 = await kisi(port, 'T')  # ortak token: ad yok
        assert (m4['kullanici'], m4['yetki'], m4['rol']) == ('', 'izleyici', 'izleyici')
        for x in (t, t2, t3, t4):
            x.kapat()

        # rol değişince köprü oturumu kapatır; yeniden bağlanınca hos_geldin yeni rolü söyler
        t, m = await kisi(port, op['token'])
        assert m['rol'] == 'operator'
        a.yolla('kullanici_rol', id=op['id'], rol='izleyici')
        assert (await t.bekle('__kapandi__'))['kod'] == 1008
        t, m = await kisi(port, op['token'])
        assert (m['yetki'], m['rol'], m['kullanici']) == ('izleyici', 'izleyici', 'Ali Veli')
        t.kapat()
    calistir(s, admin_token='A', ortak_token_modu='izleyici')


# ---------------------------------------------------------------- D: eksik ses kayıtları
def _konus(t, kimlik, gelen, toplam, yalnizca_stt=False):
    t.yolla('ptt_basla', id=kimlik, yalnizca_stt=yalnizca_stt)
    for i in gelen:
        t.ses(kimlik, i, bytes(640 * 5))
    t.yolla('ptt_bitti', id=kimlik, parca_sayisi=toplam)


def test_cok_kayipli_ses_telsiz_modunda_yurutulmez():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        _konus(t, 7, (0, 4, 9), 10)  # 10 parçadan 7'si kayıp
        assert (await t.al())['kayip_parca'] == 7
        m = await t.al()
        assert m['tip'] == 'anlasilmadi' and m['id'] == 7
        assert 'ses eksik geldi (7/10 parça kayıp)' in m['sebep'] and 'tekrar söyleyin' in m['sebep']
        await bir_an()
        assert ros.sesler == [] and kopru.aktif is None  # parser'a hiç gitmedi
    calistir(s, stt=sahte_stt)


def test_sondan_kaybolan_parcalar_da_sayilir():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        _konus(t, 8, range(18), 20)  # son 2 parça hiç gelmedi: 2/20 = %10
        assert (await t.al())['kayip_parca'] == 2
        assert (await t.al())['tip'] == 'anlasilmadi'
        assert ros.sesler == []
    calistir(s, stt=sahte_stt)


def test_kayip_esigi_ayarlanabilir():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        _konus(t, 9, (0, 1, 3, 4), 6)  # 2/6 kayıp, eşik %50
        await t.bekle('duyuldu')
        await bir_an()
        assert len(ros.sesler) == 1
    calistir(s, stt=sahte_stt, en_cok_kayip_orani=0.5)


def test_sonu_kesilen_uzun_konusma_yurutulmez():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        _konus(t, 10, range(12), 12)  # 12 x 0.1 sn > 1 sn sınırı
        await t.al()
        m = await t.al()
        assert m['tip'] == 'anlasilmadi' and 'sonu kesildi' in m['sebep']
        assert ros.sesler == []
    calistir(s, stt=sahte_stt, en_uzun_konusma_s=1.0)


def test_kayipli_ses_yalnizca_yazi_modunda_yine_yaziya_cevrilir():
    """yazı modunda metin kullanıcıya gösterilir, komut yürütülmez: reddetmek gereksiz"""
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        _konus(t, 11, (0, 4, 9), 10, yalnizca_stt=True)
        await t.al()
        assert (await t.al())['tip'] == 'duyuldu'
        assert ros.sesler == []
    calistir(s, stt=sahte_stt)


def test_kayip_parcanin_yeri_sessizlikle_doldurulur():
    goren = {}

    def stt(pcm):
        goren['pcm'] = pcm
        return 'kalk', 1.0

    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('ptt_basla', id=13)
        for i in range(40):
            if i != 20:
                t.ses(13, i, bytes([1]) * 640)
        t.yolla('ptt_bitti', id=13, parca_sayisi=40)
        await t.bekle('duyuldu')
    calistir(s, stt=stt)
    pcm = goren['pcm']
    assert len(pcm) == 40 * 640
    assert pcm[20 * 640:21 * 640] == bytes(640) and pcm[:640] == bytes([1]) * 640


# ---------------------------------------------------------------- E: operatör kısa kopup dönerse
def test_ayni_telefon_yeniden_baglaninca_operatorlugu_devralir_drone_durmaz():
    sonuc = {}

    async def s(port, kopru, ros):
        eski = await Telefon(cihaz='pixel-7').baglan(port)
        assert (await eski.merhaba())['rol'] == 'operator'
        eski.yolla('metin', id=1, metin='kalk')
        await bir_an()
        # wifi titredi: eski TCP yarı açık kaldı, telefon yeni bağlantı açtı
        yeni = await Telefon(cihaz='pixel-7').baglan(port)
        sonuc['rol'] = (await yeni.merhaba())['rol']
        sonuc['eski_kapandi'] = (await eski.bekle('__kapandi__'))['kod']
        # parser'ın cevabı yeni bağlantıya gider (aktif tur devredildi)
        parser_cevabi(kopru, ros, [{'komut': 'kalk'}], 'kalk', 'hizli_yol', False)
        sonuc['komut_id'] = (await yeni.bekle('komut'))['id']
        await asyncio.sleep(0.3)  # eski bağlantının kapanması (finally -> _oturum_bitti) işlendi
        sonuc['oturum_sayisi'] = len(kopru.oturumlar)
        sonuc['acil'] = ros.acil
        yeni.yolla('metin', id=2, metin='10 metre yüksel')
        await bir_an()
        sonuc['metinler'] = list(ros.metinler)
        sonuc['operator'] = kopru.operator is not None and kopru.operator.cihaz == 'pixel-7'

    calistir(s, olum_s=5.0)
    assert sonuc['rol'] == 'operator' and sonuc['eski_kapandi'] == 1000
    assert sonuc['komut_id'] == 1
    assert sonuc['acil'] == 0  # operatör kopmadı, drone durdurulmadı
    assert sonuc['metinler'] == ['kalk', '10 metre yüksel'] and sonuc['operator']
    assert sonuc['oturum_sayisi'] == 1


def test_ayni_ipden_farkli_cihaz_operatorlugu_devralamaz():
    async def s(port, kopru, ros):
        a = await Telefon(cihaz='pixel-7').baglan(port)
        assert (await a.merhaba())['rol'] == 'operator'
        b = await Telefon(cihaz='iphone-15').baglan(port)
        assert (await b.merhaba())['rol'] == 'izleyici'
        assert kopru.operator.cihaz == 'pixel-7'
    calistir(s)


def test_farkli_kimlikle_ayni_cihaz_operatorlugu_devralamaz():
    async def s(port, kopru, ros):
        a = await yonetici_hazir(port)
        u = await kullanici_olustur(a, 'Ali', 'operator')
        t1 = await Telefon(cihaz='pixel-7').baglan(port)
        assert (await t1.merhaba())['rol'] == 'operator'  # ortak token
        t2 = await Telefon(cihaz='pixel-7').baglan(port)
        assert (await t2.merhaba(token=u['token']))['rol'] == 'izleyici'  # kişisel token: başka kimlik
    calistir(s, admin_token='A')


def test_devralinan_oturumun_acil_onayi_yeni_baglantiya_gider():
    async def s(port, kopru, ros):
        eski = await Telefon(cihaz='pixel-7').baglan(port)
        await eski.merhaba()
        eski.yolla('acil_dur')
        await bir_an()
        yeni = await Telefon(cihaz='pixel-7').baglan(port)
        await yeni.merhaba()
        geri_bildirim(kopru, ros, 'ACIL_DURDURULDU', 'Drone sabitlendi.')
        m = await yeni.bekle('geri_bildirim')
        assert m['acil'] is True and m['durum'] == 'acil_dur'
    calistir(s)


# ---------------------------------------------------------------- F: kullanıcı dosyası tutarlılığı
def _kullanici_kaydi(ad, token='X' * 24):
    return {'id': ad.lower(), 'ad': ad, 'rol': 'operator', 'token': token, 'olusturma': 1.0}


def test_bozuk_kullanici_dosyasi_yedeklenir_ezilmez(tmp_path):
    dosya = tmp_path / 'kullanicilar.json'
    ham = json.dumps([_kullanici_kaydi('Ali')])[:-3]  # yarım yazılmış
    dosya.write_text(ham)
    loglar = []
    k = Kopru(SahteRos(), token='T', kullanici_dosyasi=dosya, log=lambda s, m: loglar.append((s, m)))
    yedekler = list(tmp_path.glob('kullanicilar.json.bozuk-*'))
    assert len(yedekler) == 1 and yedekler[0].read_text() == ham
    assert oct(yedekler[0].stat().st_mode & 0o777) == '0o600'
    assert any(s == 'error' and 'yedek' in m for s, m in loglar)

    async def ekle():
        k.kullanici_ekle('Veli', 'izleyici')
    asyncio.run(ekle())
    k.kapat()
    assert yedekler[0].read_text() == ham  # yeni kayıt yedeği bozmaz; Ali elle kurtarılabilir


def test_kismen_bozuk_kayitlar_atlanir_ve_dosya_yedeklenir(tmp_path):
    dosya = tmp_path / 'kullanicilar.json'
    kayitlar = [_kullanici_kaydi('Ali'), {'id': 'x'}, {**_kullanici_kaydi('Can'), 'rol': 'kral'}]
    dosya.write_text(json.dumps(kayitlar))
    k = Kopru(SahteRos(), token='T', kullanici_dosyasi=dosya)
    assert [u.ad for u in k.kullanicilar.values()] == ['Ali']
    assert len(list(tmp_path.glob('kullanicilar.json.bozuk-*'))) == 1
    k.kapat()


def test_saglam_dosya_yedeklenmez_ve_kayit_atomiktir(tmp_path):
    dosya = tmp_path / 'kullanicilar.json'
    dosya.write_text(json.dumps([_kullanici_kaydi('Ali')]))
    k = Kopru(SahteRos(), token='T', kullanici_dosyasi=dosya)
    assert list(tmp_path.glob('*.bozuk-*')) == []

    async def ekle():
        k.kullanici_ekle('Veli', 'izleyici')
    asyncio.run(ekle())
    k.kapat()
    assert [u['ad'] for u in json.loads(dosya.read_text())] == ['Ali', 'Veli']
    assert list(tmp_path.glob('*.tmp')) == []  # geçici dosya kalmadı
    assert oct(dosya.stat().st_mode & 0o777) == '0o600'
    k2 = Kopru(SahteRos(), token='T', kullanici_dosyasi=dosya)
    assert [u.ad for u in k2.kullanicilar.values()] == ['Ali', 'Veli']
    k2.kapat()


def test_liste_olmayan_json_da_bozuk_sayilir(tmp_path):
    dosya = tmp_path / 'kullanicilar.json'
    dosya.write_text('{"ali": 1}')
    k = Kopru(SahteRos(), token='T', kullanici_dosyasi=dosya)
    assert k.kullanicilar == {} and len(list(tmp_path.glob('*.bozuk-*'))) == 1
    k.kapat()


# ---------------------------------------------------------------- G: gecikme damgaları
def test_konusma_bitti_zamani_stt_oncesindeki_andir():
    import time as _time
    zamanlar = {}

    def yavas_stt(pcm):
        zamanlar['stt_basladi'] = _time.time()
        _time.sleep(0.3)
        return 'kalk', 300.0

    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        _konus(t, 14, range(5), 5)
        zamanlar['gonderildi'] = _time.time()
        await t.bekle('duyuldu')
        zamanlar['bitti'] = _time.time()
        await bir_an()
    ros_ref = {}

    async def sarmal(port, kopru, ros):
        ros_ref['ros'] = ros
        await s(port, kopru, ros)
    calistir(sarmal, stt=yavas_stt)
    t0 = ros_ref['ros'].ses_bitis_zamanlari[0]
    assert t0 is not None
    assert t0 <= zamanlar['stt_basladi'] + 0.01           # stt'den ÖNCE (eskiden stt bitince)
    assert zamanlar['bitti'] - t0 >= 0.3                   # stt süresi ölçüme giriyor
    assert abs(t0 - zamanlar['gonderildi']) < 0.2


# ---------------------------------------------------------------- B/C: istek kimliği ve iptal
def test_istek_kimligi_oturum_ve_kopru_calismasina_ozgudur():
    async def s(port, kopru, ros):
        a = await Telefon().baglan(port)
        await a.merhaba()
        a.yolla('metin', id=1, metin='kalk')
        await bir_an()
        kimlik = ros.istekler[-1]
        assert kimlik.startswith(kopru._calisma + '-') and kimlik.endswith('-1')
        k2 = Kopru(SahteRos(), token='T')
        assert k2._calisma != kopru._calisma  # yeniden başlayan köprü eski kimlikleri sahiplenmez
        k2.kapat()
    calistir(s)


def test_gec_gelen_eski_cevap_yeni_istege_yazilmaz():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=1, metin='kuzeye 30 metre git')
        await bir_an()
        id1 = ros.istekler[-1]
        t.yolla('metin', id=2, metin='10 metre yüksel')
        m = await t.bekle('anlasilmadi')  # #1 yeni komutla geçersiz kaldı: telefona söylenir
        assert m['id'] == 1 and 'vazgeçildi' in m['sebep']
        assert ros.iptal_idler == [id1]   # parser ve executor #1'i bırakır
        id2 = ros.istekler[-1]
        parser_cevabi(kopru, ros, [{'komut': 'git_yon', 'metre': 30, 'yon': 'kuzey'}],
                      'kuzeye 30 m git', istek_id=id1)  # #1'in geç cevabı
        parser_cevabi(kopru, ros, [{'komut': 'yuksel', 'metre': 10}], '10 m yüksel', istek_id=id2)
        m = await t.bekle('komut')
        assert m['id'] == 2 and m['metin'] == '10 m yüksel'  # #2'ye kendi cevabı
    calistir(s)


def test_gec_gelen_eski_red_yeni_istegi_dusurmez():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=1, metin='saçma bir cümle')
        await bir_an()
        id1 = ros.istekler[-1]
        t.yolla('metin', id=2, metin='10 metre yüksel')
        await t.bekle('anlasilmadi')  # #1 için (yeni komut geldi)
        geri_bildirim(kopru, ros, 'REDDEDILDI', "Anlaşılamadı: 'saçma bir cümle'", istek_id=id1)
        await bir_an()
        assert kopru.aktif is not None and kopru.aktif.id == 2 and kopru.aktif.asama == 'komut'
        parser_cevabi(kopru, ros, [{'komut': 'yuksel', 'metre': 10}], '10 m yüksel')
        assert (await t.bekle('komut'))['id'] == 2
    calistir(s)


def test_kendi_isteginin_reddi_hala_ona_gider():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=4, metin='bugün hava nasıl')
        await bir_an()
        geri_bildirim(kopru, ros, 'REDDEDILDI', "Anlaşılamadı: 'bugün hava nasıl'")
        m = await t.bekle('anlasilmadi')
        assert m['id'] == 4
    calistir(s)


def test_zaman_asiminda_kimlikli_iptal_ve_gec_cevap_sahipsiz_gonderilmez():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        b = await Telefon().baglan(port)  # izleyici: sahipsiz komut kartı ona da gitmemeli
        await b.merhaba()
        t.yolla('metin', id=3, metin='karmaşık cümle')
        await t.bekle('anlasilmadi', zaman=3)
        id3 = ros.istekler[-1]
        assert ros.iptal_idler == [id3]
        parser_cevabi(kopru, ros, [{'komut': 'kalk', 'metre': 5}], 'kalk', 'llm')  # geç cevap
        for tel in (t, b):
            with pytest.raises(asyncio.TimeoutError):
                await tel.bekle('komut', zaman=0.3)
    calistir(s, komut_bekleme_s=0.2)


def test_kimliksiz_komut_aktif_istegi_kacirmaz():
    """terminal / mikrofon gibi kimliksiz kaynağın komutu telefonun bekleyen isteğine yazılmaz"""
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=5, metin='20 metre ileri git')
        await bir_an()
        parser_cevabi(kopru, ros, [{'komut': 'kalk'}], 'kalk', istek_id='')
        m = await t.bekle('komut')
        assert 'id' not in m  # herkese bilgi olarak
        assert kopru.aktif.id == 5 and kopru.aktif.asama == 'komut'  # hâlâ kendi cevabını bekliyor
        parser_cevabi(kopru, ros, [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}], '20 m ileri git')
        assert (await t.bekle('komut'))['id'] == 5
    calistir(s)


def test_baska_istegin_yurutme_bilgisi_genel_bilgi_olarak_gider():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=6, metin='kalk')
        await bir_an()
        parser_cevabi(kopru, ros, [{'komut': 'kalk'}], 'kalk')
        await t.bekle('komut')
        geri_bildirim(kopru, ros, 'YURUTULUYOR', 'önceki görev sürüyor', istek_id='baska-1-9')
        m = await t.bekle('geri_bildirim')
        assert 'id' not in m and m['durum'] == 'yurutuyor'
        geri_bildirim(kopru, ros, 'YURUTULUYOR', 'kalkılıyor')
        m = await t.bekle('geri_bildirim')
        assert m['id'] == 6
    calistir(s)


def test_telefon_iptali_kimlikli_gider():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('metin', id=7, metin='karmaşık cümle')
        await bir_an()
        t.yolla('iptal', id=7)
        await bir_an()
        assert ros.iptal_idler == [ros.istekler[-1]] and kopru.aktif is None
    calistir(s)


def test_acil_dur_genel_iptal_yollar():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        t.yolla('acil_dur')
        await bir_an()
        assert ros.iptal_idler == [''] and ros.acil == 1  # '' = parser'da bekleyen her şey
    calistir(s)


def test_ses_istegi_de_kimlik_tasir():
    async def s(port, kopru, ros):
        t = await Telefon().baglan(port)
        await t.merhaba()
        _konus(t, 15, range(5), 5)
        await t.bekle('duyuldu')
        await bir_an()
        assert ros.istekler[-1].endswith('-15') and kopru.aktif.istek_id == ros.istekler[-1]
        parser_cevabi(kopru, ros, [{'komut': 'kalk'}], 'kalk')
        assert (await t.bekle('komut'))['id'] == 15
    calistir(s, stt=sahte_stt)
