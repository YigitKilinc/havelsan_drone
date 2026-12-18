"""Faz 5 verisini (finetune/data_faz5/) Faz 6'ya devralmadan once temizler. data_faz5/ DEGISMEZ.

Duzeltilen dogrulanmis hatalar (her satirin meta.faz5_duzeltme listesine yazilir):
  buyuk_i     stt_gurultusu.whisper_bicimi 'i'.upper() -> 'I' -> tr_kucuk 'ı' ("ırtifayı", "ıleri")
  yonelme     iyelikli tek kelime adlar: gölbaşı'ya -> gölbaşı'na, çayyolu'ya -> çayyolu'na,
              hamamönü'ye -> hamamönü'ne, kemeraltı'ya -> kemeraltı'na
  kesmesiz    kesmesiz STT kopyasinda yumusama: alsancaka -> alsancağa, kuzguncuka -> kuzguncuğa
  kalk_cik    'kalk ve {irtifa} metreye çık' tek adim (kalk irtifa_m) etiketlenmisti -> kalk + irtifaya_cik
  bekle_dur   tek basina "bekle" dur etiketlenmisti -> bilinmiyor (sure yok: temkinli kural)
  normalize   cumle duzeltilmis normalize() ile yeniden uretilir (bina -> 1000'a, yüzde -> 100'de,
              bir beş -> 6, km/h -> m h hatalari)
Sonra her satir Faz 6 kontrolunden (kontrol.sorun) gecer; gecemeyen atilir ve sayilir.
"""
import json
import os
from collections import Counter

from ...ortak import FINETUNE, jsonl_oku, normalize
from .. import cesitleme, sablonlar
from ..harita_sablonlari import _KALIN, _son_unlu, kesmesiz, yonelme
from .kontrol import sorun

VERI_FAZ5 = os.path.join(FINETUNE, 'data_faz5')
BOLUMLER = ('train', 'val', 'test')
KALK_CIK_SID = f"cesitleme:kalk:{cesitleme.CESITLEME['kalk'].index('kalk {irtifa} metreye kadar')}"
BEKLE_DUR_SID = f"sablon:dur:{sablonlar.SABLONLAR['dur'].index('bekle')}"


def eski_yonelme(ad):
    """Faz 5'te kullanilan (hatali) yonelme: yalniz cok kelimeli adda 'n' tamponu"""
    ek = 'a' if _son_unlu(ad) in _KALIN else 'e'
    son = ad[-1]
    if son in 'aıoueiöü':
        tampon = 'n' if ' ' in ad and son in 'ıiuü' else 'y'
        return f"{ad}'{tampon}{ek}"
    return f"{ad}'{ek}"


def _buyuk_i(ham, gurultu):
    if 'bicim' in gurultu and ham.startswith('I') and not ham.startswith('Iı'):
        return 'İ' + ham[1:]
    return ham


def _yonelme(ham, adimlar):
    for a in adimlar:
        if a['komut'] != 'yere_git':
            continue
        yanlis, dogru = eski_yonelme(a['ad']), yonelme(a['ad'])
        if yanlis != dogru:
            ham = ham.replace(yanlis, dogru)
        ham = ham.replace(yanlis.replace("'", ''), kesmesiz(dogru)).replace(dogru.replace("'", ''), kesmesiz(dogru))
    return ham


def _kalk_cik(adimlar, sablon):
    """sablon kimliklerinden kalk_cik olan adimi ikiye boler"""
    sidler = sablon.split('+')
    if KALK_CIK_SID not in sidler or len(sidler) != len(adimlar):
        return adimlar
    yeni = []
    for sid, a in zip(sidler, adimlar):
        if sid == KALK_CIK_SID and a['komut'] == 'kalk' and 'irtifa_m' in a:
            yeni += [{'komut': 'kalk'}, {'komut': 'irtifaya_cik', 'metre': a['irtifa_m']}]
        else:
            yeni.append(a)
    return yeni


def satiri_temizle(satir):
    """(ham, adimlar, duzeltmeler) dondurur"""
    meta = satir['meta']
    adimlar = json.loads(satir['messages'][2]['content'])['adimlar']
    ham, duzeltmeler = meta['ham'], []
    for ad, fonk in (('buyuk_i', lambda h: _buyuk_i(h, meta.get('gurultu', ''))),
                     ('yonelme', lambda h: _yonelme(h, adimlar))):
        yeni = fonk(ham)
        if yeni != ham:
            ham, duzeltmeler = yeni, duzeltmeler + [ad]
    yeni_adimlar = _kalk_cik(adimlar, meta.get('sablon', ''))
    if yeni_adimlar != adimlar:
        adimlar, duzeltmeler = yeni_adimlar, duzeltmeler + ['kalk_cik']
    if meta.get('sablon') == BEKLE_DUR_SID and adimlar == [{'komut': 'dur'}]:
        adimlar, duzeltmeler = [{'komut': 'bilinmiyor'}], duzeltmeler + ['bekle_dur']
    if normalize(ham) != satir['messages'][1]['content']:
        duzeltmeler.append('normalize')
    return ham, adimlar, duzeltmeler


def temizle(dizin=VERI_FAZ5):
    """{bolum: [ornek]}, sayaclar. ornek: {'cumle', 'norm', 'adimlar', 'meta'}"""
    sonuc, atilan, duzeltilen = {}, Counter(), Counter()
    for b in BOLUMLER:
        ornekler = []
        for satir in jsonl_oku(os.path.join(dizin, f'{b}.jsonl')):
            ham, adimlar, duzeltmeler = satiri_temizle(satir)
            norm = normalize(ham)
            neden = sorun(norm, adimlar) if norm else 'bos'
            if neden:
                atilan[f'faz5: {neden.split(":")[0]}'] += 1
                continue
            duzeltilen.update(duzeltmeler)
            eski = satir['meta']
            ornekler.append({
                'cumle': ham, 'norm': norm, 'adimlar': adimlar,
                'kaynak': eski['kaynak'], 'sablon': eski['sablon'], 'gurultu': eski.get('gurultu', ''),
                'faz': 'faz5', 'kategori': _kategori(eski['kaynak'], adimlar), 'faz5_duzeltme': duzeltmeler,
            })
        sonuc[b] = ornekler
    return sonuc, atilan, duzeltilen


def _kategori(kaynak, adimlar):
    if adimlar[0]['komut'] == 'bilinmiyor':
        return 'negatif'
    if kaynak.startswith('harita'):
        return 'harita_cok' if len(adimlar) > 1 else 'harita_tek'
    return 'cok_adim' if len(adimlar) > 1 else 'tek_adim'
