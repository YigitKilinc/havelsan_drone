"""Web Telsiz testleri: sunucu.py (köprü bilgisi, token sızıntısı) ve gerçek tarayıcıyla uçtan uca
TLS'li köprü bağlantısı (google-chrome varsa).

    python3 -m pytest -q web_telsiz/test
"""
import asyncio
import functools
import http.server
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import urllib.request

import pytest

KOK = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(KOK, 'ros2_ws', 'src', 'mobile_bridge'))
sys.path.insert(0, os.path.join(KOK, 'web_telsiz'))

import sunucu  # noqa: E402
from mobile_bridge.kopru import Kopru  # noqa: E402
from mobile_bridge.tls import parmak_izi, sertifika_uret, sunucu_baglami  # noqa: E402
from mobile_bridge.ws import sunucu_baslat  # noqa: E402


# ---------------------------------------------------------------- sunucu.py: köprü bilgisi
def test_kopru_bilgisi_semayi_verir_tokeni_vermez(tmp_path):
    yol = tmp_path / 'adres.txt'
    yol.write_text('wss://192.168.1.5:8765/telsiz?token=GIZLI123&parmakizi=ABCDEF0123456789\n')
    bilgi = sunucu.kopru_bilgisi(yol)
    assert bilgi == {'sema': 'wss', 'port': 8765, 'yol': '/telsiz', 'parmakizi': 'ABCDEF0123456789'}
    assert 'GIZLI123' not in json.dumps(bilgi)


def test_kopru_bilgisi_tlssiz_kopru(tmp_path):
    yol = tmp_path / 'adres.txt'
    yol.write_text('ws://10.0.0.2:9000/telsiz?token=1453\n')
    assert sunucu.kopru_bilgisi(yol) == {'sema': 'ws', 'port': 9000, 'yol': '/telsiz', 'parmakizi': ''}


@pytest.mark.parametrize('icerik', ['', 'saçma', 'http://x:1/telsiz', 'wss://host/telsiz'])
def test_kopru_bilgisi_gecersiz_adres_bos_doner(tmp_path, icerik):
    yol = tmp_path / 'adres.txt'
    yol.write_text(icerik)
    assert sunucu.kopru_bilgisi(yol) == {}


def test_kopru_bilgisi_dosya_yoksa_bos(tmp_path):
    assert sunucu.kopru_bilgisi(tmp_path / 'yok.txt') == {}


def _bos_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _web_sunucusu(dizin, adres_dosyasi, monkeypatch):
    monkeypatch.setattr(sunucu, 'ADRES_DOSYASI', adres_dosyasi)
    monkeypatch.setattr(sunucu.kopru_bilgisi, '__defaults__', (adres_dosyasi,))
    handler = functools.partial(sunucu.WebTelsizIsleyici, directory=str(dizin))
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def test_kopru_json_ucu_token_sizdirmaz(tmp_path, monkeypatch):
    adres = tmp_path / 'adres.txt'
    adres.write_text('wss://127.0.0.1:8765/telsiz?token=COKGIZLI&parmakizi=0011223344556677')
    httpd = _web_sunucusu(os.path.join(KOK, 'web_telsiz'), adres, monkeypatch)
    try:
        port = httpd.server_address[1]
        ham = urllib.request.urlopen(f'http://127.0.0.1:{port}/kopru.json', timeout=5).read().decode()
        assert json.loads(ham)['sema'] == 'wss' and 'COKGIZLI' not in ham
        sayfa = urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=5).read().decode()
        assert 'kopru.json' in sayfa  # sayfa köprü bilgisini buradan alır
    finally:
        httpd.shutdown()


@pytest.mark.parametrize('yol', ['/sunucu.py', '/test/', '/test/test_web_telsiz.py', '/../README.md', '/__pycache__/'])
def test_kaynak_kod_ve_dizinler_aga_acilmaz(tmp_path, monkeypatch, yol):
    adres = tmp_path / 'adres.txt'
    adres.write_text('wss://127.0.0.1:8765/telsiz?token=T')
    httpd = _web_sunucusu(os.path.join(KOK, 'web_telsiz'), adres, monkeypatch)
    try:
        port = httpd.server_address[1]
        with pytest.raises(urllib.error.HTTPError) as hata:
            urllib.request.urlopen(f'http://127.0.0.1:{port}{yol}', timeout=5)
        assert hata.value.code == 404
        assert urllib.request.urlopen(f'http://127.0.0.1:{port}/index.html', timeout=5).status == 200
    finally:
        httpd.shutdown()


# ---------------------------------------------------------------- köprünün sertifika onay sayfası
class _SahteRos:
    def __init__(self):
        self.metinler = []

    def metin_yayinla(self, metin, istek_id=''):
        self.metinler.append(metin)

    def ses_metni_yayinla(self, *a, **k):
        pass

    def acil_dur_yayinla(self):
        pass

    def iptal_yayinla(self, istek_id=''):
        pass


class _TlsKopru:
    """ayrı thread'de gerçek TLS'li telsiz köprüsü"""

    def __init__(self, tmp_path, token='T'):
        self.sert, self.anah = tmp_path / 'sert.pem', tmp_path / 'anah.pem'
        sertifika_uret(self.sert, self.anah, ['127.0.0.1'])
        self.parmak = parmak_izi(self.sert)
        self.ros = _SahteRos()
        self.port = _bos_port()
        self.token = token
        self.dongu = asyncio.new_event_loop()
        hazir = threading.Event()

        def calis():
            asyncio.set_event_loop(self.dongu)
            self.kopru = Kopru(self.ros, token=token)
            self.sunucu = self.dongu.run_until_complete(sunucu_baslat(
                self.kopru.baglanti, '127.0.0.1', self.port,
                ssl_baglami=sunucu_baglami(self.sert, self.anah)))
            hazir.set()
            self.dongu.run_forever()
        self.thread = threading.Thread(target=calis, daemon=True)
        self.thread.start()
        assert hazir.wait(10)

    def adres(self):
        return f'wss://127.0.0.1:{self.port}/telsiz?token={self.token}&parmakizi={self.parmak[:16]}'

    def kapat(self):
        self.dongu.call_soon_threadsafe(self.sunucu.close)
        self.dongu.call_soon_threadsafe(self.dongu.stop)
        self.thread.join(5)


@pytest.fixture
def tls_kopru(tmp_path):
    k = _TlsKopru(tmp_path)
    yield k
    k.kapat()


def test_kopru_kok_adresi_sertifika_onay_sayfasi_doner(tls_kopru):
    baglam = ssl.create_default_context()
    baglam.check_hostname, baglam.verify_mode = False, ssl.CERT_NONE
    cevap = urllib.request.urlopen(f'https://127.0.0.1:{tls_kopru.port}/', context=baglam, timeout=5)
    assert cevap.status == 200 and 'text/html' in cevap.headers['Content-Type']
    assert 'sertifikası kabul edildi' in cevap.read().decode()


# ---------------------------------------------------------------- gerçek tarayıcı (uçtan uca)
CHROME = shutil.which('google-chrome') or shutil.which('chromium') or shutil.which('chromium-browser')


def _deneme_sayfasi(dizin, token):
    """gerçek index.html + açılınca token'ı yazıp 'Bağlan'a basan küçük ek"""
    with open(os.path.join(KOK, 'web_telsiz', 'index.html'), encoding='utf-8') as f:
        sayfa = f.read()
    ek = ('<script>setTimeout(() => { const u = document.getElementById("urlInput");'
          f' u.value = u.value.replace(/token=.*$/, "token={token}");'
          ' document.getElementById("connBtn").click(); }, 800);</script>')
    (dizin / 'index.html').write_text(sayfa.replace('</body>', ek + '</body>'), encoding='utf-8')


class _CDP:
    """Chrome DevTools Protocol için en küçük istemci (gerçek zamanlı bekleme; --dump-dom ağ beklemez)"""

    def __init__(self, ws_url):
        import base64
        import struct
        from urllib.parse import urlsplit
        self._struct = struct
        u = urlsplit(ws_url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=10)
        anahtar = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f'GET {u.path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\n'
                        f'Connection: Upgrade\r\nSec-WebSocket-Key: {anahtar}\r\n'
                        'Sec-WebSocket-Version: 13\r\n\r\n').encode())
        baslik = b''
        while b'\r\n\r\n' not in baslik:
            baslik += self.s.recv(1)
        assert b' 101 ' in baslik.split(b'\r\n')[0]
        self.no = 0

    def _oku(self, n):
        v = b''
        while len(v) < n:
            parca = self.s.recv(n - len(v))
            if not parca:
                raise ConnectionError('cdp kapandı')
            v += parca
        return v

    def cagir(self, yontem, **param):
        self.no += 1
        veri = json.dumps({'id': self.no, 'method': yontem, 'params': param}).encode()
        maske = os.urandom(4)
        n = len(veri)
        st = self._struct
        baslik = (st.pack('!BB', 0x81, 0x80 | n) if n < 126 else st.pack('!BBH', 0x81, 0x80 | 126, n))
        self.s.sendall(baslik + maske + bytes(b ^ maske[i % 4] for i, b in enumerate(veri)))
        while True:
            b1, b2 = self._oku(2)
            n = b2 & 0x7F
            if n == 126:
                (n,) = st.unpack('!H', self._oku(2))
            elif n == 127:
                (n,) = st.unpack('!Q', self._oku(8))
            m = json.loads(self._oku(n))
            if m.get('id') == self.no:
                return m

    def degerlendir(self, ifade):
        return self.cagir('Runtime.evaluate', expression=ifade, returnByValue=True)['result']['result'].get('value')


def _chrome_log(url, sertifika_hatasi_yoksay, profil, bekle_metin, sure_s=15.0, sonra=None):
    """sayfayı açar; log alanında bekle_metin görünene ya da süre dolana kadar bekler, log metnini döner"""
    import time
    port = _bos_port()
    arglar = [CHROME, '--headless=new', '--disable-gpu', '--no-sandbox', '--no-first-run',
              f'--user-data-dir={profil}', f'--remote-debugging-port={port}', url]
    if sertifika_hatasi_yoksay:  # = kullanıcı sertifikayı bir kez onaylamış
        arglar.insert(1, '--ignore-certificate-errors')
    surec = subprocess.Popen(arglar, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        son = time.time() + sure_s
        sayfa = None
        while time.time() < son and sayfa is None:
            try:
                liste = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list', timeout=2).read())
                sayfa = next((p for p in liste if p.get('type') == 'page' and p.get('url', '').startswith('http')), None)
            except OSError:
                pass
            time.sleep(0.2)
        assert sayfa is not None, 'chrome sayfası açılmadı'
        cdp = _CDP(sayfa['webSocketDebuggerUrl'])
        metin = ''
        while time.time() < son:
            metin = cdp.degerlendir("(document.getElementById('log')||{}).innerText || ''") or ''
            html = cdp.degerlendir("(document.getElementById('log')||{}).innerHTML || ''") or ''
            if bekle_metin in metin or bekle_metin in html:
                if sonra is not None:
                    sonra(cdp)
                return metin + '\n' + html
            time.sleep(0.25)
        return metin
    finally:
        surec.terminate()
        try:
            surec.wait(10)
        except subprocess.TimeoutExpired:
            surec.kill()


@pytest.mark.skipif(CHROME is None, reason='google-chrome / chromium yok')
def test_tarayici_tls_kopruye_baglanir_ve_komut_yollar(tls_kopru, tmp_path, monkeypatch):
    sayfa_dizini = tmp_path / 'web'
    sayfa_dizini.mkdir()
    _deneme_sayfasi(sayfa_dizini, tls_kopru.token)
    adres = tmp_path / 'adres.txt'
    adres.write_text(tls_kopru.adres())
    httpd = _web_sunucusu(sayfa_dizini, adres, monkeypatch)
    try:
        def komut_yaz(cdp):
            import time
            cdp.degerlendir("document.getElementById('cmdInput').value='10 metre yüksel';"
                            "document.getElementById('sendBtn').click(); 1")
            son = time.time() + 5
            while time.time() < son and not tls_kopru.ros.metinler:
                time.sleep(0.1)
        dom = _chrome_log(f'http://127.0.0.1:{httpd.server_address[1]}/', True, tmp_path / 'profil',
                          'Bağlandı (operator)', sonra=komut_yaz)
    finally:
        httpd.shutdown()
    assert 'Bağlandı (operator)' in dom, dom[-2000:]
    assert tls_kopru.ros.metinler == ['10 metre yüksel']  # tarayıcı -> wss -> köprü -> ROS


@pytest.mark.skipif(CHROME is None, reason='google-chrome / chromium yok')
def test_tarayici_sertifika_onaylanmamissa_onay_baglantisi_gosterir(tls_kopru, tmp_path, monkeypatch):
    sayfa_dizini = tmp_path / 'web'
    sayfa_dizini.mkdir()
    _deneme_sayfasi(sayfa_dizini, tls_kopru.token)
    adres = tmp_path / 'adres.txt'
    adres.write_text(tls_kopru.adres())
    httpd = _web_sunucusu(sayfa_dizini, adres, monkeypatch)
    try:
        dom = _chrome_log(f'http://127.0.0.1:{httpd.server_address[1]}/', False, tmp_path / 'profil2',
                          'Sertifikayı onayla')
    finally:
        httpd.shutdown()
    assert 'Sertifikayı onayla' in dom and f'https://127.0.0.1:{tls_kopru.port}/' in dom, dom[-2000:]
    assert 'Bağlandı (operator)' not in dom
