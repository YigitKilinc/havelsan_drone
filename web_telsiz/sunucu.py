#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""web_telsiz/sunucu.py: iPhone/PC tarayıcısı için hafif Web Telsiz HTTP sunucusu."""

import functools
import http.server
import json
import os
import socket
import sys
from pathlib import Path
from urllib.parse import urlsplit

# telsiz köprüsü açılışta tam adresini buraya yazar (kopru_node._adresi_yaz)
ADRES_DOSYASI = Path(os.environ.get('TELSIZ_ADRES_DOSYASI', '~/.config/drone_telsiz/adres.txt')).expanduser()


def kopru_bilgisi(yol: Path = ADRES_DOSYASI) -> dict:
    """köprünün şeması (ws/wss), portu, yolu ve parmak izi; token ASLA verilmez (sayfa ağdaki herkese açık)"""
    try:
        adres = yol.read_text(encoding='utf-8').strip()
    except OSError:
        return {}
    u = urlsplit(adres)
    if u.scheme not in ('ws', 'wss') or not u.port:
        return {}
    parmakizi = ''
    for parca in u.query.split('&'):
        if parca.startswith('parmakizi='):
            parmakizi = parca[len('parmakizi='):]
    return {'sema': u.scheme, 'port': u.port, 'yol': u.path or '/telsiz', 'parmakizi': parmakizi}


# yalnızca sayfanın kendisi sunulur: klasördeki kaynak kod, testler ve dizin listeleri ağa açılmaz
IZINLI_YOLLAR = frozenset({'/', '/index.html'})


class WebTelsizIsleyici(http.server.SimpleHTTPRequestHandler):
    def _izinli_mi(self) -> bool:
        yol = urlsplit(self.path).path
        if yol in IZINLI_YOLLAR:
            return True
        self.send_error(404, 'Not Found')  # durum satiri latin-1: turkce karakter olmaz
        return False

    def do_HEAD(self):
        if self._izinli_mi():
            super().do_HEAD()

    def do_GET(self):
        if urlsplit(self.path).path == '/kopru.json':
            govde = json.dumps(kopru_bilgisi()).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(govde)))
            self.end_headers()
            self.wfile.write(govde)
            return
        if self._izinli_mi():
            super().do_GET()


def yerel_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    port = int(os.environ.get("WEB_PORT", sys.argv[1] if len(sys.argv) > 1 else "8090"))
    dizin = os.path.dirname(os.path.abspath(__file__))
    handler = functools.partial(WebTelsizIsleyici, directory=dizin)

    class SessizSunucu(http.server.ThreadingHTTPServer):
        allow_reuse_address = True

    ip = yerel_ip()
    print("=" * 62)
    print(" 📱 WEB TELSİZ HAZIR (iPhone Safari / PC Tarayıcı)")
    print(f"    iPhone'dan aç : http://{ip}:{port}")
    print(f"    PC'den aç     : http://127.0.0.1:{port}")
    bilgi = kopru_bilgisi()
    sema = bilgi.get('sema', 'wss')
    print(f"    Not: Sayfa köprüyü kendisi bulur ({sema}://); yalnızca token'ı girin.")
    if sema == 'wss':
        print(f"    İlk seferde sertifikayı onaylayın: https://{ip}:{bilgi.get('port', 8765)}/")
    print("=" * 62, flush=True)

    with SessizSunucu(("0.0.0.0", port), handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nWeb Telsiz kapatıldı.")


if __name__ == "__main__":
    main()
