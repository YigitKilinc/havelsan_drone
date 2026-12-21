"""Faz 6.1 STT gurultusu: Faz 6 gurultusu + meta veri + guvenlik denetimi

Faz 6'daki hatalar:
  - negatiflerde gurultu_ekle(...)[0] cagrisi uygulanan bozulmalari atiyordu (meta.gurultu bos kaliyordu)
  - ('iniş yap', 'yeniş yap'): hicbir gercek / eski STT ciktisinda yok; canli koruma (llm/04
    uydurma_komut) 'yeniş'i 'in' koku saymadigi icin dogru LLM cevabi uretimde reddedilirdi -> cikarildi
Guvenlik (her gurultulu kopya icin; gecemeyen kopya atilir):
  - metin gercekten degisti
  - normalize sonrasi sayilar aynen korundu (sayi kaybi / uydurma yok)
  - olumsuzluk eki korundu (ilerleme -> ilerlem olmadi; olumlu cumle olumsuza donmedi)
  - pozitifte: Faz 6 kontrolu ve anlam kapisi gurultulu metinde de geciyor (etiket hala cikarilabilir)
  - yon kelimesi kaybolmadi
yere_git adi politikasi (kopyalama): ad, cumlede yazildigi bicimiyle etikete girer. Cumle ASCII'ye
dusmusse ("odtu'ye git") etiket de 'odtu' olur; degerlendirme Turkce duyarli tam eslesmedir
(egit_faz6.py hata_turu: odtü != odtu). Gerekce: gorulmemis adlarin Turkce karakterleri geri getirilemez.
"""
from collections import Counter
import re

from ...ortak import normalize
from ..faz6 import gurultu as g6
from ..faz6.kontrol import sorun as faz6_sorun
from . import anlam

EK_HATALARI = [h for h in g6.EK_HATALARI if h != ('iniş yap', 'yeniş yap')]
EK_KAYBI = g6.EK_KAYBI
_SAYI = re.compile(r'-?\d+(?:\.\d+)?')


def _bozulmalar(rng, cumle, adimlar):
    """Faz 6 gurultu_ekle ile ayni olasiliklar; EK_HATALARI Faz 6.1 listesi"""
    uygulanan = []
    if rng.random() < 0.45:
        yeni = g6._degistir(rng, cumle, EK_HATALARI)
        if yeni != cumle:
            cumle, uygulanan = yeni, uygulanan + ['kelime']
    if rng.random() < 0.3:
        yeni = g6._degistir(rng, cumle, EK_KAYBI)
        if yeni != cumle:
            cumle, uygulanan = yeni, uygulanan + ['ek_kaybi']
    if rng.random() < 0.2 and ' ve ' in f' {cumle} ':
        kelimeler = cumle.split()
        adaylar = [i for i, k in enumerate(kelimeler) if k == 've' and 0 < i < len(kelimeler) - 1]
        if adaylar:
            del kelimeler[rng.choice(adaylar)]
            cumle, uygulanan = ' '.join(kelimeler), uygulanan + ['baglac']
    if rng.random() < 0.22:
        yeni = g6.harf_dusur(rng, cumle, rng.choice([0.4, 0.7, 1.0]))
        if yeni != cumle:
            cumle, uygulanan = yeni, uygulanan + ['ascii']
            adimlar = [g6._ad_ascii(a, cumle) for a in adimlar]
    if rng.random() < 0.35:
        cumle, uygulanan = g6.dolgu(rng, cumle), uygulanan + ['dolgu']
    if rng.random() < 0.45:
        cumle, uygulanan = g6.whisper_bicimi(rng, cumle), uygulanan + ['bicim']
    return cumle, adimlar, uygulanan


def _yonler(norm):
    k = anlam._katla(norm)
    return {y for y, d in anlam.YON_KANIT.items() if d.search(k)}


def guvenlik_sorunu(temiz, gurultulu, adimlar, negatif):
    """gurultulu kopya guvenli mi? sorun yoksa None"""
    if gurultulu == temiz:
        return 'degismedi'
    n_temiz, n_gurultulu = normalize(temiz), normalize(gurultulu)
    if not n_gurultulu:
        return 'bos'
    if n_temiz == n_gurultulu:
        return 'normalize sonrasi ayni'
    if Counter(_SAYI.findall(n_temiz)) != Counter(_SAYI.findall(n_gurultulu)):
        return 'sayi degisti'
    if anlam.olumsuz_mu(n_temiz) != anlam.olumsuz_mu(n_gurultulu):
        return 'olumsuzluk degisti'
    if not _yonler(n_temiz) <= _yonler(n_gurultulu):
        return 'yon kelimesi kayboldu'
    if not negatif:
        neden = faz6_sorun(n_gurultulu, adimlar) or anlam.sorun(n_gurultulu, adimlar)
        if neden:
            return f'etiket cikarilamiyor: {neden}'
    return None


def gurultu_ekle(rng, cumle, adimlar, negatif=False, deneme=3):
    """(gurultulu_cumle, adimlar, uygulanan) ya da None (guvenli kopya uretilemedi)"""
    for _ in range(deneme):
        yeni, yeni_adimlar, uygulanan = _bozulmalar(rng, cumle, adimlar)
        if uygulanan and guvenlik_sorunu(cumle, yeni, yeni_adimlar, negatif) is None:
            return yeni, yeni_adimlar, uygulanan
    return None


dolgu = g6.dolgu
