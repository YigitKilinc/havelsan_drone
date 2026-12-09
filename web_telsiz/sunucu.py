#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""web_telsiz/sunucu.py: iPhone/PC tarayıcısı için hafif Web Telsiz HTTP sunucusu."""

import functools
import http.server
import os
import socket
import sys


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
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=dizin)

    class SessizSunucu(http.server.ThreadingHTTPServer):
        allow_reuse_address = True

    ip = yerel_ip()
    print("=" * 62)
    print(" 📱 WEB TELSİZ HAZIR (iPhone Safari / PC Tarayıcı)")
    print(f"    iPhone'dan aç : http://{ip}:{port}")
    print(f"    PC'den aç     : http://127.0.0.1:{port}")
    print("    Not: Sayfa açılınca telsiz penceresindeki ws://... adresini girin.")
    print("=" * 62, flush=True)

    with SessizSunucu(("0.0.0.0", port), handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nWeb Telsiz kapatıldı.")


if __name__ == "__main__":
    main()
