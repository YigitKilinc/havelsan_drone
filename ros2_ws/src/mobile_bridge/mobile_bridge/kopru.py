#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kopru.py: telsiz köprüsünün çekirdeği (ros'tan bağımsız; asyncio döngüsünde çalışır)"""

import asyncio
import hmac
import ipaddress
import itertools
import json
import os
import secrets
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

from mobile_bridge.protokol import (
    DURGUN_DURUMLAR, ORNEK_BAYT, ORNEKLEME_HZ, PROTOKOL_SURUMU, RED_DURUMLARI, YURUTME_DURUMLARI,
    adimlar_aciklamasi, adimlar_yapiliyor, json_coz, json_yaz, okunur_mesaj, ses_parcasi_coz,
)

ACIL_METIN = 'ACİL DUR (telsiz)'  # köprünün kendi 'dur' mesajını tanımak için
SttFonksiyonu = Callable[[bytes], Tuple[str, float]]  # pcm16 -> (metin, süre_ms)


class RosArayuzu(Protocol):
    # istek_id: telefon isteğinin kimliği; parser cevabına (CommandList/Feedback) aynen koyar
    def metin_yayinla(self, metin: str, istek_id: str = '') -> None: ...
    # t_konusma_bitti: telefonda tuş bırakıldığı an (time.time(), epoch sn); stt süresi buradan ölçülür
    def ses_metni_yayinla(self, metin: str, konusma_s: float, t_konusma_bitti: float,
                          istek_id: str = '') -> None: ...
    def acil_dur_yayinla(self) -> None: ...
    # '' = parser'da bekleyen HER ŞEY (acil dur, operatör koptu); kimlik = yalnızca o istek
    def iptal_yayinla(self, istek_id: str = '') -> None: ...


ADMIN_TIPLERI = frozenset({'admin_durum_iste', 'yasakla', 'yasak_kaldir', 'kullanici_ekle', 'kullanici_rol',
                           'kullanici_iptal', 'token_yenile', 'kullanici_adresi_iste'})
ADMIN_ROLU = 'admin'  # oturum rolü (telefondan istenen ve yönetici ekranının kullandığı)
# kullanıcı rolleri (token'a bağlı üst sınır): yonetici >= operator >= izleyici
ROLLER = ('yonetici', 'operator', 'izleyici')
RUTBE = {'izleyici': 0, 'operator': 1, 'yonetici': 2}
ORTAK_TOKEN_MODLARI = ('izleyici', 'operator', 'kapali')


@dataclass
class Kullanici:
    id: str
    ad: str
    rol: str
    token: str
    olusturma: float  # epoch saniye
    iptal: bool = False  # True: token geçersiz (kayıt kalır; token_yenile ile yeniden açılır)

    def genel(self) -> Dict[str, Any]:
        """yönetici listesine giden hali: token ASLA dahil edilmez"""
        return {'id': self.id, 'ad': self.ad, 'rol': self.rol, 'olusturma': self.olusturma, 'iptal': self.iptal}


@dataclass
class Yasak:
    ip: str
    sebep: str
    zaman: float  # epoch saniye
    otomatik: bool  # True = art arda hatalı token, False = yönetici elle yasakladı
    deneme: int = 0  # yasaklıyken kapıyı çalma sayısı


@dataclass
class PttKaydi:
    yalnizca_stt: bool
    pcm: bytearray = field(default_factory=bytearray)
    beklenen: int = 0
    kayip: int = 0
    tasti: bool = False
    parca_bayt: int = 0  # ilk parçanın boyu: kayıp parçalar bu boyda sessizlikle doldurulur
    t_bitti: float = 0.0  # ptt_bitti geldiği an (time.time())
    toplam: int = 0  # telefonun bildirdiği parça sayısı (sondan kayıplar dahil)
    nesil: int = 0  # konuşma başladığındaki komut nesli: arada ACİL DUR olduysa sonuç yürütülmez


@dataclass(eq=False)
class Oturum:
    ws: Any
    no: int
    son_gelen: float
    rol: str = ''  # '' = henüz merhaba yok
    cihaz: str = '?'
    komut_verdi: bool = False
    yonetici_hazir: bool = False  # admin_durum gönderildi: canlı günlük/yasak akışı başlayabilir
    kullanici_id: str = ''  # kişisel token ile girdiyse hangi kullanıcı ('' = ortak token / yönetici anahtarı)
    kullanici_ad: str = ''
    ptt: Dict[int, PttKaydi] = field(default_factory=dict)


@dataclass(eq=False)
class Tur:
    id: int
    oturum: Oturum
    istek_id: str = ''  # ROS tarafındaki kimlik: '<çalışma>-<oturum no>-<telefon id>'
    asama: str = 'komut'  # 'komut' (parser bekleniyor) | 'yurutme'
    zaman_asimi: Optional[asyncio.TimerHandle] = None
    bitis: Optional[asyncio.TimerHandle] = None


class Kopru:

    def __init__(self, ros: RosArayuzu, token: str = '', stt: Optional[SttFonksiyonu] = None,
                 stt_motoru: str = '', log: Callable[[str, str], None] = lambda s, m: None,
                 en_uzun_konusma_s: float = 30.0, baglanti_koparsa_dur: bool = True,
                 olum_s: float = 3.0, merhaba_s: float = 5.0, komut_bekleme_s: float = 20.0,
                 bitis_sessizlik_s: float = 1.5, acil_onay_s: float = 2.0,
                 hatali_deneme_siniri: int = 5, admin_token: str = '',
                 yasak_dosyasi: Optional[Path] = None, gunluk_boyutu: int = 500,
                 kullanici_dosyasi: Optional[Path] = None, ortak_token_modu: str = 'operator',
                 adres_tabani: str = '', en_cok_kayip_orani: float = 0.05, saat=time.monotonic):
        if ortak_token_modu not in ORTAK_TOKEN_MODLARI:
            raise ValueError(f'ortak_token_modu {ORTAK_TOKEN_MODLARI} olmalı: {ortak_token_modu!r}')
        self.ros, self.token, self.stt, self.stt_motoru = ros, token, stt, stt_motoru
        self._dis_log = log
        self.log = self._logla  # her kayıt hem terminale, hem yönetici günlüğüne gider
        self.admin_token = admin_token  # boş = yönetici arayüzü kapalı
        # ortak token (`token`): 'operator' = komut verebilir (varsayılan), 'izleyici' = yalnızca izler, 'kapali' = reddet
        self.ortak_token_modu = ortak_token_modu
        self.adres_tabani = adres_tabani  # 'wss://ip:port/yol?parmakizi=..' (token'sız): kişisel adres için
        self.kullanicilar: Dict[str, Kullanici] = {}
        self._kullanici_dosyasi = kullanici_dosyasi
        self._iptal_denemeleri: Dict[str, int] = {}
        self.gunluk: deque = deque(maxlen=gunluk_boyutu)
        self.en_buyuk_pcm = int(en_uzun_konusma_s * ORNEKLEME_HZ * ORNEK_BAYT)
        self.en_uzun_konusma_s = en_uzun_konusma_s
        # telsiz modunda bundan fazla parça kaybolan konuşma komut olarak YÜRÜTÜLMEZ
        self.en_cok_kayip_orani = en_cok_kayip_orani
        self.baglanti_koparsa_dur, self.olum_s, self.merhaba_s = baglanti_koparsa_dur, olum_s, merhaba_s
        self.komut_bekleme_s, self.bitis_sessizlik_s, self.acil_onay_s = (
            komut_bekleme_s, bitis_sessizlik_s, acil_onay_s)
        self._saat = saat
        # token deneme-yanılma koruması: art arda hatalı deneme sınırı aşılınca ip, bir yönetici
        # yasağı kaldırana kadar yasaklanır (süre dolunca kendiliğinden açılmaz). 0 = otomatik yasak yok
        self.hatali_deneme_siniri = hatali_deneme_siniri
        self._hatalar: Dict[str, int] = {}
        self.yasaklar: Dict[str, Yasak] = {}
        self._yasak_dosyasi = yasak_dosyasi
        self.oturumlar: List[Oturum] = []
        self.operator: Optional[Oturum] = None
        self.aktif: Optional[Tur] = None
        self._acil_bekleyen: List[Tuple[Oturum, asyncio.TimerHandle]] = []
        # ACİL DUR'da artar: o andan önce başlamış konuşmaların (STT sürüyor olsa bile) sonucu yürütülmez
        self._komut_nesli = 0
        self._sayac = itertools.count(1)
        self._gorevler = set()
        self._stt_havuzu = ThreadPoolExecutor(max_workers=1, thread_name_prefix='telsiz_stt')
        # istek kimliklerinin öneki: köprü yeniden başlarsa eski kimliklerle karışmasın
        self._calisma = secrets.token_hex(3)
        self._iptal_edilenler: Dict[str, None] = {}  # vazgeçtiğimiz istekler (sınırlı, sıralı)
        self._yasaklari_yukle()  # oturumlar/gunluk hazır olduktan sonra (hata günlüğe yazabilir)
        self._kullanicilari_yukle()

    # gönderim
    def _yolla(self, oturum: Oturum, tip: str, **alanlar):
        """senkron bağlamdan (zamanlayıcı, ros callback'i) sıralı gönderim"""
        g = asyncio.ensure_future(oturum.ws.metin_gonder(json_yaz(tip, **alanlar)))
        self._gorevler.add(g)
        g.add_done_callback(self._gorevler.discard)

    def _herkese(self, tip: str, **alanlar):
        for o in self.oturumlar:
            if o.rol and o.rol != ADMIN_ROLU:
                self._yolla(o, tip, **alanlar)

    # günlük, yasaklar ve yönetici arayüzü
    def _logla(self, seviye: str, mesaj: str):
        kayit = {'t': int(time.time() * 1000), 'seviye': seviye, 'mesaj': mesaj}
        self.gunluk.append(kayit)
        self._dis_log(seviye, mesaj)
        self._yoneticilere('admin_log', **kayit)

    def _yoneticilere(self, tip: str, **alanlar):
        for o in self.oturumlar:
            if o.rol == ADMIN_ROLU and o.yonetici_hazir:
                self._yolla(o, tip, **alanlar)

    def yasak_listesi(self) -> List[Dict[str, Any]]:
        return [asdict(y) for y in sorted(self.yasaklar.values(), key=lambda y: -y.zaman)]

    def _yasaklari_yukle(self):
        if self._yasak_dosyasi is None or not self._yasak_dosyasi.is_file():
            return
        try:
            for k in json.loads(self._yasak_dosyasi.read_text()):
                y = Yasak(str(k['ip']), str(k.get('sebep', '')), float(k.get('zaman', 0)),
                          bool(k.get('otomatik', False)), int(k.get('deneme', 0)))
                self.yasaklar[y.ip] = y
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.log('warn', f'yasak listesi okunamadı ({self._yasak_dosyasi}): {e}')

    def _json_kaydet(self, yol: Optional[Path], veri: Any, ne: str):
        """yalnızca sahibine okunur, atomik (geçici dosya + replace) yazım"""
        if yol is None:
            return
        try:
            yol.parent.mkdir(parents=True, exist_ok=True)
            gecici = yol.with_suffix('.tmp')
            fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as f:
                json.dump(veri, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())  # elektrik kesilirse yarım dosya kalmasın
            os.replace(gecici, yol)
            try:  # replace'in kendisi de kalıcı olsun (dizin girdisi)
                dfd = os.open(yol.parent, os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass
        except OSError as e:
            self.log('warn', f'{ne} yazılamadı ({yol}): {e}')

    def _yasaklari_kaydet(self):
        self._json_kaydet(self._yasak_dosyasi, self.yasak_listesi(), 'yasak listesi')

    def yasakla(self, ip: str, sebep: str, otomatik: bool = False):
        if ip in self.yasaklar:
            return
        self.yasaklar[ip] = Yasak(ip, sebep, time.time(), otomatik)
        self._hatalar.pop(ip, None)
        self._yasaklari_kaydet()
        self.log('warn', f'🚫 {ip} yasaklandı: {sebep}')
        for o in list(self.oturumlar):  # bağlı olanları at (yönetici oturumları hariç)
            if o.rol and o.rol != ADMIN_ROLU and getattr(o.ws, 'ip', None) == ip:
                g = asyncio.ensure_future(o.ws.kapat(1008, 'yasaklandı'))
                self._gorevler.add(g)
                g.add_done_callback(self._gorevler.discard)
        self._yoneticilere('admin_yasaklar', yasaklar=self.yasak_listesi())

    def yasagi_kaldir(self, ip: str) -> bool:
        if self.yasaklar.pop(ip, None) is None:
            return False
        self._hatalar.pop(ip, None)
        self._yasaklari_kaydet()
        self.log('info', f'✅ {ip} yasağı kaldırıldı')
        self._yoneticilere('admin_yasaklar', yasaklar=self.yasak_listesi())
        return True

    # kişisel kullanıcılar (token'a bağlı rol; ip'ye bakılmaz, yasaklardan bağımsızdır)
    def _kullanicilari_yukle(self):
        if self._kullanici_dosyasi is None or not self._kullanici_dosyasi.is_file():
            return
        atlanan, hata = 0, None
        try:
            kayitlar = json.loads(self._kullanici_dosyasi.read_text())
            if not isinstance(kayitlar, list):
                raise ValueError('liste değil')
            for k in kayitlar:
                try:
                    u = Kullanici(str(k['id']), str(k['ad']), str(k['rol']), str(k['token']),
                                  float(k.get('olusturma', 0)), bool(k.get('iptal', False)))
                except (KeyError, TypeError, ValueError):
                    atlanan += 1
                    continue
                if u.rol in ROLLER and u.token:
                    self.kullanicilar[u.id] = u
                else:
                    atlanan += 1
        except (OSError, ValueError) as e:
            hata = e
        if hata is not None or atlanan:
            # bir sonraki kayıt dosyayı ezer: okunamayan içerik kaybolmasın diye önce yedeklenir
            yedek = self._yedekle(self._kullanici_dosyasi)
            neden = f'okunamadı: {hata}' if hata is not None else f'{atlanan} bozuk kayıt atlandı'
            self.log('error', f'kullanıcı listesi {neden} ({self._kullanici_dosyasi}); '
                              f'yedek: {yedek or "ALINAMADI"}')

    @staticmethod
    def _yedekle(yol: Path) -> Optional[Path]:
        """dosyanın birebir kopyası: <ad>.bozuk-<zaman> (izin 600); başarısızsa None"""
        hedef = yol.with_name(f'{yol.name}.bozuk-{time.strftime("%Y%m%d-%H%M%S")}')
        n = 1
        while hedef.exists():
            hedef = yol.with_name(f'{yol.name}.bozuk-{time.strftime("%Y%m%d-%H%M%S")}-{n}')
            n += 1
        try:
            veri = yol.read_bytes()
            fd = os.open(hedef, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'wb') as f:
                f.write(veri)
            return hedef
        except OSError:
            return None

    def _kullanicilari_kaydet(self):
        self._json_kaydet(self._kullanici_dosyasi, [asdict(u) for u in self.kullanicilar.values()],
                          'kullanıcı listesi')

    def kullanici_listesi(self) -> List[Dict[str, Any]]:
        return [u.genel() for u in sorted(self.kullanicilar.values(), key=lambda u: u.olusturma)]

    def _kullanici_bul(self, token: str) -> Optional[Kullanici]:
        if not token:
            return None
        bulunan = None
        for u in self.kullanicilar.values():  # hepsiyle karşılaştır: erken çıkış süre farkı vermesin
            if hmac.compare_digest(token.encode(), u.token.encode()):
                bulunan = u
        return bulunan

    def kullanici_adresi(self, u: Kullanici) -> str:
        if not self.adres_tabani:
            return ''
        return f"{self.adres_tabani}{'&' if '?' in self.adres_tabani else '?'}token={u.token}"

    def _kullanici_degisti(self):
        self._kullanicilari_kaydet()
        self._yoneticilere('admin_kullanicilar', kullanicilar=self.kullanici_listesi())

    def _kullanicinin_oturumlarini_kapat(self, u: Kullanici, sebep: str):
        for o in list(self.oturumlar):
            if o.kullanici_id == u.id:
                g = asyncio.ensure_future(o.ws.kapat(1008, sebep))
                self._gorevler.add(g)
                g.add_done_callback(self._gorevler.discard)

    def kullanici_ekle(self, ad: str, rol: str) -> Kullanici:
        u = Kullanici(secrets.token_hex(4), ad, rol, secrets.token_urlsafe(18), time.time())
        self.kullanicilar[u.id] = u
        self.log('info', f'👤 kullanıcı eklendi: {u.ad} ({u.rol}, #{u.id})')
        self._kullanici_degisti()
        return u

    def _kullanici_adres_yolla(self, oturum: Oturum, u: Kullanici):
        self._yolla(oturum, 'kullanici_adresi', id=u.id, ad=u.ad, rol=u.rol, token=u.token,
                    adres=self.kullanici_adresi(u))

    def _admin_kullanici_mesaji(self, oturum: Oturum, tip: str, m: Dict[str, Any]):
        def hata(kod, mesaj):
            self._yolla(oturum, 'hata', kod=kod, mesaj=mesaj)

        if tip == 'kullanici_ekle':
            ad = ' '.join(str(m.get('ad', '')).split())[:40]
            if not ad:
                return hata('gecersiz_ad', 'kullanıcı adı boş olamaz')
            if m.get('rol') not in ROLLER:
                return hata('gecersiz_rol', f'rol {", ".join(ROLLER)} olmalı')
            self._kullanici_adres_yolla(oturum, self.kullanici_ekle(ad, m['rol']))
            return
        u = self.kullanicilar.get(str(m.get('id', '')))
        if u is None:
            return hata('kullanici_yok', 'böyle bir kullanıcı yok')
        if tip == 'kullanici_adresi_iste':
            self._kullanici_adres_yolla(oturum, u)
        elif tip == 'kullanici_rol':
            if m.get('rol') not in ROLLER:
                return hata('gecersiz_rol', f'rol {", ".join(ROLLER)} olmalı')
            if u.rol != m['rol']:
                self.log('info', f'👤 {u.ad}: rol {u.rol} -> {m["rol"]} (#{u.id})')
                u.rol = m['rol']
                self._kullanici_degisti()
                self._kullanicinin_oturumlarini_kapat(u, 'rol değişti')  # yeni rolle yeniden bağlansın
        elif tip == 'kullanici_iptal':
            if not u.iptal:
                u.iptal = True
                self.log('warn', f'👤 {u.ad}: token iptal edildi (#{u.id})')
                self._kullanici_degisti()
                self._kullanicinin_oturumlarini_kapat(u, 'erişim iptal edildi')
        elif tip == 'token_yenile':
            u.token, u.iptal = secrets.token_urlsafe(18), False
            self.log('info', f'👤 {u.ad}: token yenilendi (#{u.id})')
            self._kullanici_degisti()
            self._kullanicinin_oturumlarini_kapat(u, 'token yenilendi')
            self._kullanici_adres_yolla(oturum, u)

    def _admin_durumu(self, oturum: Oturum):
        self._yolla(oturum, 'admin_durum', yasaklar=self.yasak_listesi(), loglar=list(self.gunluk)[-200:],
                    hatali_deneme_siniri=self.hatali_deneme_siniri, kullanicilar=self.kullanici_listesi(),
                    ortak_token_modu=self.ortak_token_modu)
        oturum.yonetici_hazir = True

    def _admin_mesaj(self, oturum: Oturum, m: Dict[str, Any]):
        tip = m['tip']
        if tip == 'ping':
            self._yolla(oturum, 'pong', t=m.get('t'))
        elif tip == 'admin_durum_iste':
            self._admin_durumu(oturum)
        elif tip in ('kullanici_ekle', 'kullanici_rol', 'kullanici_iptal', 'token_yenile', 'kullanici_adresi_iste'):
            self._admin_kullanici_mesaji(oturum, tip, m)
        elif tip in ('yasakla', 'yasak_kaldir'):
            try:
                ip = str(ipaddress.ip_address(str(m.get('ip', '')).strip()))
            except ValueError:
                self._yolla(oturum, 'hata', kod='gecersiz_ip', mesaj=f"geçersiz IP: {str(m.get('ip', ''))[:45]}")
                return
            if tip == 'yasakla':
                self.yasakla(ip, f'yönetici elle yasakladı (#{oturum.no})')
            elif not self.yasagi_kaldir(ip):
                self._yolla(oturum, 'hata', kod='yasak_yok', mesaj=f'{ip} yasaklı değil')
        elif tip != 'merhaba':
            self._yolla(oturum, 'hata', kod='bilinmeyen_tip', mesaj=f'bilinmeyen mesaj: {tip}')

    # bağlantı yaşam döngüsü
    async def baglanti(self, ws):
        oturum = Oturum(ws, next(self._sayac), self._saat())
        self.oturumlar.append(oturum)
        try:
            if not await self._merhaba(oturum):
                return
            while True:
                mesaj = await ws.al()
                if mesaj is None:
                    break
                oturum.son_gelen = self._saat()
                try:
                    if isinstance(mesaj, bytes):
                        self._ses_parcasi(oturum, mesaj)
                    else:
                        self._mesaj(oturum, json_coz(mesaj))
                except Exception as e:  # noqa: BLE001 - tek bozuk mesaj bağlantıyı (ve drone'u) düşürmesin
                    self.log('error', f'#{oturum.no}: mesaj işlenemedi: {e!r}')
                    self._yolla(oturum, 'hata', kod='ic_hata', mesaj=f'köprü iç hatası: {e}')
        finally:
            self._oturum_bitti(oturum, 'bağlantı kapandı')

    async def _merhaba(self, oturum: Oturum) -> bool:
        ws = oturum.ws
        try:
            ilk = await asyncio.wait_for(ws.al(), self.merhaba_s)
        except asyncio.TimeoutError:
            ilk = None
        m = json_coz(ilk) if isinstance(ilk, str) else None
        if m is None or m['tip'] != 'merhaba':
            await ws.metin_gonder(json_yaz('hata', kod='protokol', mesaj='ilk mesaj merhaba olmalı'))
            await ws.kapat(1002)
            return False
        if m.get('surum') != PROTOKOL_SURUMU:
            await ws.metin_gonder(json_yaz('hata', kod='surum',
                                           mesaj=f'protokol sürümü {PROTOKOL_SURUMU} gerekli'))
            await ws.kapat(1002)
            return False
        ip = getattr(ws, 'ip', ws.uzak)
        istenen = m.get('rol', 'operator')
        yonetici = istenen == ADMIN_ROLU
        sonuc, kullanici, tavan, etiket = self._kimlik_coz(m)
        yonetici_gecerli = yonetici and sonuc == 'ok'
        yasak = self.yasaklar.get(ip)
        if yasak is not None and not yonetici_gecerli:  # doğru yönetici girişi yasağı aşar (kilitlenmesin)
            yasak.deneme += 1
            if yasak.deneme == 1 or yasak.deneme % 50 == 0:  # sürekli çalan kapı günlüğü doldurmasın
                self.log('warn', f'#{oturum.no} {ws.uzak}: yasaklı adres reddedildi ({yasak.deneme}. deneme)')
            await ws.metin_gonder(json_yaz('hata', kod='yetkisiz', mesaj='bu adres yasaklandı; '
                                           'yönetici yasağı kaldırana kadar bağlanamaz'))
            await ws.kapat(1008)
            return False
        if sonuc == 'admin_kapali':
            await ws.metin_gonder(json_yaz('hata', kod='admin_kapali', mesaj='yönetici arayüzü kapalı '
                                           '(köprü admin_token ile başlatılmamış, yönetici kullanıcı yok)'))
            await ws.kapat(1008)
            return False
        if sonuc in ('iptal', 'kapali'):  # bilinen ama geçersiz anahtar: tahmin değil, ip yasağına sayılmaz
            ne = kullanici.ad if kullanici else 'ortak token'
            if sonuc == 'iptal':
                sebep = 'bu kullanıcının erişimi iptal edildi; yöneticiden yeni QR isteyin'
            else:
                sebep = 'ortak token kapalı; yöneticiden kişisel QR isteyin'
            anahtar = kullanici.id if kullanici else 'ortak'
            sayi = self._iptal_denemeleri[anahtar] = self._iptal_denemeleri.get(anahtar, 0) + 1
            if sayi == 1 or sayi % 50 == 0:
                self.log('warn', f'#{oturum.no} {ws.uzak}: {ne}: {sebep.split(";")[0]} ({sayi}. deneme)')
            await ws.metin_gonder(json_yaz('hata', kod='yetkisiz', mesaj=sebep))
            await ws.kapat(1008)
            return False
        if sonuc != 'ok':  # yanlış anahtar: ip başına say, sınırda yasakla
            sayi = self._hatalar.get(ip, 0) + 1
            if self.hatali_deneme_siniri and sayi >= self.hatali_deneme_siniri:
                self.log('warn', f'#{oturum.no} {ws.uzak}: yanlış {etiket} ({sayi}. deneme)')
                self.yasakla(ip, f'art arda {sayi} hatalı {etiket}', otomatik=True)
            else:
                self._hatalar[ip] = sayi
                self.log('warn', f'#{oturum.no} {ws.uzak}: yanlış {etiket}, reddedildi '
                                 f'({sayi}/{self.hatali_deneme_siniri or "∞"})')
            await ws.metin_gonder(json_yaz('hata', kod='yetkisiz', mesaj=f'{etiket} yanlış'))
            await ws.kapat(1008)
            return False
        self._hatalar.pop(ip, None)
        oturum.cihaz = str(m.get('cihaz', '?'))[:40]
        if kullanici is not None:
            oturum.kullanici_id, oturum.kullanici_ad = kullanici.id, kullanici.ad
        operator_yetkili = not yonetici and istenen == 'operator' and RUTBE[tavan] >= RUTBE['operator']
        if operator_yetkili and self.operator is not None and self._ayni_telefon(self.operator, oturum):
            self._operatorlugu_devret(self.operator, oturum)
        if yonetici:
            oturum.rol = ADMIN_ROLU
        elif operator_yetkili and self.operator is None:
            self.operator, oturum.rol = oturum, 'operator'
        else:
            oturum.rol = 'izleyici'
            if istenen == 'operator' and RUTBE[tavan] < RUTBE['operator']:
                self.log('info', f'#{oturum.no} {ws.uzak}: operatör istendi ama yetki {tavan}: izleyici olarak bağlandı')
        oturum.son_gelen = self._saat()
        kilit = '🔒' if getattr(ws, 'sifreli', False) else '⚠ şifresiz'
        kim = f' [{oturum.kullanici_ad}]' if oturum.kullanici_ad else ''
        self.log('info', f'#{oturum.no} {ws.uzak} ({oturum.cihaz}){kim} bağlandı: {oturum.rol} [{kilit}]')
        await ws.metin_gonder(json_yaz(
            'hos_geldin', rol=oturum.rol, operator=oturum.rol == 'operator',
            kullanici=oturum.kullanici_ad, yetki=tavan,
            yer_stt=self.stt is not None, stt_motoru=self.stt_motoru,
            en_uzun_konusma_s=self.en_uzun_konusma_s, sunucu_saati=int(time.time() * 1000)))
        if yonetici:
            self._admin_durumu(oturum)
        return True

    def _kimlik_coz(self, m: Dict[str, Any]) -> Tuple[str, Optional[Kullanici], str, str]:
        """merhaba -> (sonuç, kullanıcı, rol tavanı, hata etiketi)

        sonuç: 'ok' | 'yanlis' | 'iptal' (iptal edilmiş kişisel token) | 'kapali' (ortak token kapalı)
        | 'admin_kapali'. Rol, istemcinin istediğine değil token'a bağlıdır: istenen yalnızca tavanı aşamaz.
        """
        token = str(m.get('token') or '')
        kullanici = self._kullanici_bul(token)
        if m.get('rol') == ADMIN_ROLU:
            anahtar = str(m.get('admin_token') or '')
            if (self.admin_token and anahtar
                    and hmac.compare_digest(anahtar.encode(), self.admin_token.encode())):
                return 'ok', None, 'yonetici', 'yönetici anahtarı'
            if kullanici is not None and kullanici.iptal:
                return 'iptal', kullanici, '', 'token'
            if kullanici is not None and kullanici.rol == 'yonetici':
                return 'ok', kullanici, 'yonetici', 'token'
            if not self.admin_token and not any(u.rol == 'yonetici' and not u.iptal
                                                for u in self.kullanicilar.values()):
                return 'admin_kapali', None, '', ''
            return 'yanlis', None, '', 'yönetici anahtarı' if anahtar else 'yönetici yetkisi (token)'
        if kullanici is not None:
            return ('iptal', kullanici, '', 'token') if kullanici.iptal else ('ok', kullanici, kullanici.rol, 'token')
        # fail-closed: köprünün token'ı boşsa ortak token ile kimse giremez (boş == boş eşleşmesin)
        if self.token and token and hmac.compare_digest(token.encode(), self.token.encode()):
            if self.ortak_token_modu == 'kapali':
                return 'kapali', None, '', 'token'
            return 'ok', None, 'operator' if self.ortak_token_modu == 'operator' else 'izleyici', 'token'
        return 'yanlis', None, '', 'token'

    @staticmethod
    def _ayni_telefon(eski: Oturum, yeni: Oturum) -> bool:
        """kısa kopma sonrası aynı telefonun yeni bağlantısı mı: aynı ip + aynı kimlik + aynı cihaz adı"""
        eski_ip, yeni_ip = getattr(eski.ws, 'ip', None), getattr(yeni.ws, 'ip', None)
        return (eski is not yeni and eski_ip is not None and eski_ip == yeni_ip
                and eski.kullanici_id == yeni.kullanici_id and eski.cihaz == yeni.cihaz)

    def _operatorlugu_devret(self, eski: Oturum, yeni: Oturum):
        """eski (yarı açık) oturum drone DURDURULMADAN kapatılır; aktif tur ve acil onayı yeniye geçer"""
        self.log('info', f'#{yeni.no} {yeni.ws.uzak}: aynı telefon yeniden bağlandı, '
                         f'operatörlük #{eski.no} oturumundan devralındı')
        if eski in self.oturumlar:
            self.oturumlar.remove(eski)
        eski.ptt.clear()
        yeni.komut_verdi = eski.komut_verdi
        if self.aktif is not None and self.aktif.oturum is eski:
            self.aktif.oturum = yeni
        self._acil_bekleyen = [(yeni if o is eski else o, z) for o, z in self._acil_bekleyen]
        self.operator = None
        g = asyncio.ensure_future(eski.ws.kapat(1000, 'aynı telefon yeniden bağlandı'))
        self._gorevler.add(g)
        g.add_done_callback(self._gorevler.discard)

    def _oturum_bitti(self, oturum: Oturum, sebep: str):
        if oturum not in self.oturumlar:
            return
        self.oturumlar.remove(oturum)
        oturum.ptt.clear()
        if self.aktif is not None and self.aktif.oturum is oturum:
            self._tur_kapat(self.aktif)
        if oturum is self.operator:
            self.operator = None
            if self.baglanti_koparsa_dur and oturum.komut_verdi:
                self.log('warn', f'operatör telsizi koptu ({sebep}): drone DURDURULUYOR')
                self.ros.iptal_yayinla()  # parser'da bekleyen cümle sonradan yayınlanmasın
                self.ros.acil_dur_yayinla()
                self._herkese('geri_bildirim', durum='telsiz_koptu',
                              mesaj='Operatör telsizi koptu: drone durduruldu')
            else:
                self.log('info', f'operatör ayrıldı ({sebep})')

    async def bekci(self, aralik_s: float = 0.5):
        """sessiz kalan (ping atmayan) oturumları kapatır"""
        while True:
            await asyncio.sleep(aralik_s)
            simdi = self._saat()
            for o in list(self.oturumlar):
                if o.rol and simdi - o.son_gelen > self.olum_s:
                    self.log('warn', f'#{o.no}: {self.olum_s:g} sn ses yok, bağlantı ölü sayıldı')
                    self._oturum_bitti(o, 'zaman aşımı')
                    await o.ws.kapat(1001, 'zaman aşımı')

    # telefondan gelenler
    def _mesaj(self, oturum: Oturum, m: Optional[Dict[str, Any]]):
        if m is None:
            return
        tip = m['tip']
        if oturum.rol == ADMIN_ROLU:
            self._admin_mesaj(oturum, m)  # yönetici drone'a komut veremez
        elif tip in ADMIN_TIPLERI:
            self.log('warn', f'#{oturum.no} {oturum.ws.uzak}: yetkisiz yönetici komutu ({tip})')
            self._yolla(oturum, 'hata', kod='admin_gerekli', mesaj='bu işlem için yönetici girişi gerekir')
        elif tip == 'ping':
            self._yolla(oturum, 'pong', t=m.get('t'))
        elif tip == 'acil_dur':
            self._acil_dur(oturum)
        elif tip in ('metin', 'ptt_basla', 'ptt_bitti', 'ptt_iptal', 'iptal'):
            kimlik = m.get('id')
            if not isinstance(kimlik, int):
                self._yolla(oturum, 'hata', kod='protokol', mesaj=f'{tip}: id eksik')
            elif oturum is not self.operator:
                self._yolla(oturum, 'hata', id=kimlik, kod='izleyici',
                            mesaj='izleyici komut veremez (yalnızca ACİL DUR)')
            else:
                getattr(self, '_' + tip)(oturum, kimlik, m)
        elif tip != 'merhaba':
            self._yolla(oturum, 'hata', kod='bilinmeyen_tip', mesaj=f'bilinmeyen mesaj: {tip}')

    def _metin(self, oturum: Oturum, kimlik: int, m):
        metin = str(m.get('metin', '')).strip()[:500]
        if not metin:
            self._yolla(oturum, 'anlasilmadi', id=kimlik, sebep='boş metin')
            return
        self.log('info', f'📱 metin #{kimlik}: "{metin}"')
        istek_id = self._istek_id(oturum, kimlik)
        self._tur_baslat(oturum, kimlik, istek_id)  # önce tur: eskisi iptal edilsin, sonra yenisi gitsin
        self.ros.metin_yayinla(metin, istek_id)

    def _iptal(self, oturum: Oturum, kimlik: int, m):
        """telefon henüz anlaşılmamış komuttan vazgeçti (■ ya da zaman aşımı)"""
        tur = self.aktif
        if tur is None or tur.id != kimlik or tur.asama != 'komut':
            return  # zaten yürütülüyor: durdurmak acil dur'un işi
        self.log('info', f'📱 #{kimlik} iptal edildi (komut gelmeden)')
        self._tur_kapat(tur)
        self._istegi_iptal_et(tur.istek_id)

    def _ptt_basla(self, oturum: Oturum, kimlik: int, m):
        if self.stt is None:
            self._yolla(oturum, 'hata', id=kimlik, kod='stt_yok', mesaj='yer istasyonunda STT hazır değil')
            return
        oturum.ptt.clear()  # aynı anda tek konuşma
        oturum.ptt[kimlik] = PttKaydi(yalnizca_stt=bool(m.get('yalnizca_stt')), nesil=self._komut_nesli)

    def _ptt_iptal(self, oturum: Oturum, kimlik: int, m):
        oturum.ptt.pop(kimlik, None)

    def _ptt_bitti(self, oturum: Oturum, kimlik: int, m):
        kayit = oturum.ptt.pop(kimlik, None)
        if kayit is None:
            self._yolla(oturum, 'hata', id=kimlik, kod='bilinmeyen_konusma', mesaj='ptt_basla gelmemişti')
            return
        kayit.t_bitti = time.time()  # konuşmanın bittiği an (stt süresi buradan başlar)
        beklenen = m.get('parca_sayisi')
        if isinstance(beklenen, int) and beklenen > kayit.beklenen:
            kayit.kayip += beklenen - kayit.beklenen  # sondan kaybolanlar
        kayit.toplam = max(kayit.beklenen, beklenen if isinstance(beklenen, int) else 0)
        g = asyncio.ensure_future(self._ptt_isle(oturum, kimlik, kayit))
        self._gorevler.add(g)
        g.add_done_callback(self._gorevler.discard)

    def _ses_parcasi(self, oturum: Oturum, cerceve: bytes):
        cozum = ses_parcasi_coz(cerceve)
        if cozum is None:
            return
        kimlik, sira, pcm = cozum
        kayit = oturum.ptt.get(kimlik)
        if kayit is None or sira < kayit.beklenen:  # bilinmeyen konuşma / yinelenen parça
            return
        if not kayit.parca_bayt:
            kayit.parca_bayt = len(pcm)
        bosluk = sira - kayit.beklenen
        kayit.kayip += bosluk
        kayit.beklenen = sira + 1
        # kayıp parçaların yeri sessizlikle doldurulur: kelimeler birbirine yapışmasın, süre doğru kalsın.
        # sınır, bellek AYRILMADAN önce tamsayıyla denetlenir: sira=0xFFFFFFFF gibi tek bir çerçeve
        # terabaytlarca dolgu istemesin (köprü OOM ile çökmesin)
        dolgu_bayt = bosluk * kayit.parca_bayt
        if len(kayit.pcm) + dolgu_bayt + len(pcm) > self.en_buyuk_pcm:
            kayit.tasti = True
            return
        kayit.pcm += bytes(dolgu_bayt)
        kayit.pcm += pcm

    async def _ptt_isle(self, oturum: Oturum, kimlik: int, kayit: PttKaydi):
        await oturum.ws.metin_gonder(json_yaz('isleniyor', id=kimlik, kayip_parca=kayit.kayip))
        pcm = bytes(kayit.pcm)
        if len(pcm) < ORNEKLEME_HZ * ORNEK_BAYT // 5:  # 200 ms'den kısa
            await oturum.ws.metin_gonder(json_yaz('anlasilmadi', id=kimlik, sebep='ses çok kısa'))
            return
        sebep = self._eksik_ses_sebebi(kayit)
        if sebep and not kayit.yalnizca_stt:
            # yanlış duyulmuş komut drone'u yanlış yere götürebilir: telsiz modunda yürütme
            self.log('warn', f'🎤 #{kimlik} reddedildi: {sebep}')
            await oturum.ws.metin_gonder(json_yaz('anlasilmadi', id=kimlik, sebep=f'{sebep}; tekrar söyleyin'))
            return
        try:
            metin, sure_ms = await asyncio.get_running_loop().run_in_executor(self._stt_havuzu, self.stt, pcm)
        except Exception as e:  # noqa: BLE001 - telefon sebebi görsün, köprü ölmesin
            self.log('error', f'STT hatası #{kimlik}: {e}')
            await oturum.ws.metin_gonder(json_yaz('hata', id=kimlik, kod='stt', mesaj=f'ses çevrilemedi: {e}'))
            return
        metin = (metin or '').strip()
        konusma_s = len(pcm) / (ORNEKLEME_HZ * ORNEK_BAYT)
        self.log('info', f'🎤 #{kimlik} {konusma_s:.1f} sn -> "{metin}" ({sure_ms:.0f} ms)'
                         + (' [yalnızca yazı]' if kayit.yalnizca_stt else ''))
        if not metin:
            await oturum.ws.metin_gonder(json_yaz('anlasilmadi', id=kimlik, sebep='ses anlaşılamadı'))
            return
        await oturum.ws.metin_gonder(json_yaz('duyuldu', id=kimlik, metin=metin, kaynak='yer_stt',
                                              stt_ms=int(sure_ms), kesildi=kayit.tasti))
        if not kayit.yalnizca_stt and kayit.nesil != self._komut_nesli:
            # konuşma sürerken / STT çalışırken ACİL DUR verildi: eski komut durmuş drone'u hareket ettirmesin
            self.log('warn', f'🎤 #{kimlik} ACİL DUR\'dan önce söylenmişti; yürütülmedi: "{metin}"')
            await oturum.ws.metin_gonder(json_yaz('anlasilmadi', id=kimlik,
                                                  sebep='ACİL DUR verildi; bu ses komutu yürütülmedi'))
            return
        if not kayit.yalnizca_stt and oturum is self.operator:
            istek_id = self._istek_id(oturum, kimlik)
            self._tur_baslat(oturum, kimlik, istek_id)
            self.ros.ses_metni_yayinla(metin, konusma_s, t_konusma_bitti=kayit.t_bitti or time.time(),
                                       istek_id=istek_id)

    def _eksik_ses_sebebi(self, kayit: PttKaydi) -> str:
        """kayıt komut olarak yürütülemeyecek kadar eksikse sebebi; sağlamsa ''"""
        if kayit.tasti:
            return f'konuşma {self.en_uzun_konusma_s:g} sn sınırını aştı, sonu kesildi'
        toplam = max(kayit.toplam, kayit.beklenen, 1)
        if kayit.kayip and kayit.kayip / toplam > self.en_cok_kayip_orani:
            return f'ses eksik geldi ({kayit.kayip}/{toplam} parça kayıp)'
        return ''

    def _acil_dur(self, oturum: Oturum):
        self.log('warn', f'🛑 ACİL DUR (#{oturum.no} {oturum.rol})')
        self._komut_nesli += 1
        self.ros.iptal_yayinla()  # parser'da çözülmekte olan cümle de çöpe
        self.ros.acil_dur_yayinla()
        zaman = asyncio.get_running_loop().call_later(self.acil_onay_s, self._acil_zaman_asimi, oturum)
        self._acil_bekleyen.append((oturum, zaman))

    def _acil_zaman_asimi(self, oturum: Oturum):
        for i, (o, _) in enumerate(self._acil_bekleyen):
            if o is oturum:
                del self._acil_bekleyen[i]
                self._yolla(o, 'geri_bildirim', acil=True, durum='hata',
                            mesaj="dur gönderildi ama yürütücüden onay gelmedi (executor çalışıyor mu?)")
                return

    # istek kimlikleri
    def _istek_id(self, oturum: Oturum, kimlik: int) -> str:
        return f'{self._calisma}-{oturum.no}-{kimlik}'

    def _bizim_mi(self, istek_id: str) -> bool:
        return istek_id.startswith(self._calisma + '-')

    def _istegi_iptal_et(self, istek_id: str):
        """parser bu isteği çözmesin/yayınlamasın; yayınladıysa executor yürütmesin (aynı topic)"""
        if not istek_id:
            return
        self._iptal_edilenler[istek_id] = None
        while len(self._iptal_edilenler) > 512:
            del self._iptal_edilenler[next(iter(self._iptal_edilenler))]
        self.ros.iptal_yayinla(istek_id)

    # turlar
    def _tur_baslat(self, oturum: Oturum, kimlik: int, istek_id: str = ''):
        eski = self.aktif
        if eski is not None:
            self._tur_kapat(eski)
            if eski.asama == 'komut':
                # yeni komut, henüz anlaşılmamış eskisinin yerine geçer: eskisinin geç gelen sonucu
                # yeni isteğe yazılmasın, drone'u da hareket ettirmesin
                self.log('info', f'#{eski.id} anlaşılmadan #{kimlik} geldi: #{eski.id} iptal edildi')
                self._istegi_iptal_et(eski.istek_id)
                self._yolla(eski.oturum, 'anlasilmadi', id=eski.id, sebep='yeni komut verildi, bundan vazgeçildi')
        oturum.komut_verdi = True
        tur = Tur(kimlik, oturum, istek_id)
        tur.zaman_asimi = asyncio.get_running_loop().call_later(
            self.komut_bekleme_s, self._komut_zaman_asimi, tur)
        self.aktif = tur

    def _tur_kapat(self, tur: Tur):
        for h in (tur.zaman_asimi, tur.bitis):
            if h is not None:
                h.cancel()
        if self.aktif is tur:
            self.aktif = None

    def _tur_bitir(self, tur: Tur, durum: str, mesaj: str):
        if self.aktif is not tur:
            return
        self._tur_kapat(tur)
        self._yolla(tur.oturum, 'geri_bildirim', id=tur.id, durum=durum, mesaj=mesaj)

    def _komut_zaman_asimi(self, tur: Tur):
        if self.aktif is tur and tur.asama == 'komut':
            self._tur_kapat(tur)
            self._istegi_iptal_et(tur.istek_id)  # geç gelen cevap yürütülmesin (parser + executor)
            self._yolla(tur.oturum, 'anlasilmadi', id=tur.id,
                        sebep='yer istasyonu cevap vermedi (parser çalışıyor mu?)')

    # ros'tan gelenler
    def ros_komut(self, adimlar: List[Dict[str, Any]], metin: str, kaynak: str, kuyruga_ekle: bool,
                  istek_id: str = ''):
        """parser'ın /drone/command'a yayınladığı liste; isteğe KİMLİĞİYLE bağlanır (sırayla değil)"""
        if metin == ACIL_METIN:
            return
        alanlar = dict(adimlar=adimlar, aciklama=adimlar_aciklamasi(adimlar),
                       sesli=adimlar_yapiliyor(adimlar), kaynak=kaynak, metin=metin, kuyruga_ekle=kuyruga_ekle)
        tur = self.aktif
        if istek_id and tur is not None and tur.istek_id == istek_id and tur.asama == 'komut':
            tur.zaman_asimi.cancel()
            tur.asama = 'yurutme'
            self._yolla(tur.oturum, 'komut', id=tur.id, **alanlar)
        elif istek_id in self._iptal_edilenler:
            # yarış: parser iptalden hemen önce yayınlamış; executor de aynı kimliği iptal listesinde
            # bulup yürütmez / durdurur. Telefona sahipsiz komut kartı gönderilmez.
            self.log('warn', f'iptal edilmiş isteğin [{istek_id}] geç gelen cevabı yok sayıldı: "{metin}"')
        else:
            self._herkese('komut', **alanlar)  # kimliksiz kaynak (terminal, mikrofon) ya da başka köprü

    def ros_geri_bildirim(self, durum: str, mesaj: str, istek_id: str = ''):
        """/drone/feedback (executor, parser, harita_node). Kimlikliyse yalnızca o isteğe bağlanır."""
        if mesaj.startswith('Komut işlendi'):  # parser'ın "yayınladım" bilgisi: 'komut' zaten gitti
            return
        mesaj = okunur_mesaj(mesaj)
        tur = self.aktif
        if istek_id and (tur is None or tur.istek_id != istek_id) and durum != 'ACIL_DURDURULDU':
            # eski / iptal edilmiş / başka kaynaktan bir isteğin geri bildirimi: aktif isteğe YAZILMAZ
            if istek_id in self._iptal_edilenler or durum in RED_DURUMLARI:
                self.log('info', f'eski isteğin [{istek_id}] geri bildirimi aktif isteğe yazılmadı: {durum} {mesaj}')
                return
            tur = None  # örn. önceki görevin adımları sürüyor: genel bilgi olarak herkese

        if durum == 'ACIL_DURDURULDU':
            for o, zaman in self._acil_bekleyen:
                zaman.cancel()
                self._yolla(o, 'geri_bildirim', acil=True, durum='acil_dur', mesaj=mesaj)
            self._acil_bekleyen.clear()
            if tur is not None:
                self._tur_bitir(tur, 'tamamlandi', mesaj)
            return

        if durum in RED_DURUMLARI:
            for o, zaman in self._acil_bekleyen:  # executor 'dur'u reddettiyse
                zaman.cancel()
                self._yolla(o, 'geri_bildirim', acil=True, durum='hata', mesaj=mesaj)
            self._acil_bekleyen.clear()
            if tur is None:
                self._herkese('geri_bildirim', durum=RED_DURUMLARI[durum], mesaj=mesaj)
            elif tur.asama == 'komut':  # parser anlayamadı / meşgul
                self._tur_kapat(tur)
                self._yolla(tur.oturum, 'anlasilmadi', id=tur.id, sebep=mesaj)
            else:  # executor güvenlikten reddetti
                self._tur_bitir(tur, RED_DURUMLARI[durum], mesaj)
            return

        yeni = 'bilgi' if durum not in YURUTME_DURUMLARI | DURGUN_DURUMLAR else 'yurutuyor'
        if tur is None or tur.asama != 'yurutme':
            self._herkese('geri_bildirim', durum=yeni, mesaj=mesaj)
            return
        if tur.bitis is not None:
            tur.bitis.cancel()
            tur.bitis = None
        # adım başlarken gelen teknik satır ekranda görünür, sesli okunmaz ('sesli' cümlesi zaten söylendi)
        ek = {'sessiz': True} if durum in YURUTME_DURUMLARI else {}
        self._yolla(tur.oturum, 'geri_bildirim', id=tur.id, durum=yeni, mesaj=mesaj, **ek)
        if durum in DURGUN_DURUMLAR:
            # sırada başka adım yoksa executor bir süre susar: tur biter
            tur.bitis = asyncio.get_running_loop().call_later(
                self.bitis_sessizlik_s, self._tur_bitir, tur, 'tamamlandi', '')

    def kapat(self):
        self._stt_havuzu.shutdown(wait=False, cancel_futures=True)
