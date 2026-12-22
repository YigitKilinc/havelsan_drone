"""Faz 6.1 veri seti -> finetune/train/data_faz6_1/   (data/, data_faz5/, train/data_faz6/ DEGISMEZ)

    python3 -m finetune.data_gen.faz6_1.uret                 # depo kokunden (~3 dk)
    python3 -m finetune.data_gen.faz6_1.uret --olcek 0.05    # kucuk deneme seti

Faz 6'ya gore kok neden duzeltmeleri:
  1. bolme ONCE ve GRUP bazli: sablonlar yuzey AILESINE gore (sayi/yon/dolgu maskeli; "sağa <N> ° dön" ile
     "sola <N> ° dön" ayni aile), yer adlari kanonik + alt-ad gruplarina gore ("bilkent" ~ "bilkent şehir
     hastanesi") bolunur; Faz 4/5'teki bolumler korunur. Gurultulu kopyalar parent_id ile ebeveynin
     bolumunde uretilir.
  2. anlam kapisi (anlam.py): her pozitif satirin komut/yon/irtifa turu cumlede sozcuk kanitiyla desteklenir
     (Faz 5 ek:stt_ciktilari zehirli satirlari: "yüksel 287 m" -> alcal ...)
  3. yon dengesi: git_yon'da ileri %52 -> hedef %30-35 (ortuk ilerle gucu korunarak)
  4. fiziksel akis: yeni zincirlerde ardisik don / in sonrasi hareket / havada kalk / eve_don sonrasi yok
  5. yeni negatifler: olumsuz emir, oz duzeltme, celiski, iptal, belirsiz, bilgi sorusu, gecmis zaman,
     aktarilan soz, kosul, varsayim, komut tartismasi, baglama bagli, yarim konusma, ilgisiz sayi,
     belirsiz bekle (dur politikasi)
  6. gurultu meta verisi korunur ve guvenlik denetiminden gecer (gurultu.py)
  7. son gecis: ayni (maskeli) yuzeye farkli etiket ve 10 seviyeli sizinti (sizinti.py) temizlenir
Ayni tohumla her calistirma ayni veriyi uretir (dosya baytlari ayni).
"""
import argparse
from collections import Counter, defaultdict
import json
import os
import random

from ...ortak import FINETUNE, KOK, el_yazisi_cumleler, jsonl_yaz, normalize, sohbet_ornegi
from .. import harita_sablonlari as hs
from .. import uret as uret4
from ..faz6 import faz5_temizle, yerler
from ..faz6 import uret as u6
from ..faz6.doldur import YON_BOSLUKLARI, bosluklar, doldur
from ..faz6.kontrol import sorun as faz6_sorun
from . import akis, anlam, gurultu, negatifler, sablonlar as S61, sizinti

CIKTI = os.path.join(FINETUNE, 'train', 'data_faz6_1')
BOLUMLER = ('train', 'val', 'test')
OLCEK = {'train': 1.0, 'val': 0.1, 'test': 0.12}
FAZ = 'faz6_1'
Sablon = u6.Sablon
agirlikli = u6.agirlikli

# train icin hedef (temizlik oncesi) pozitif sayilari
HEDEF = {
    'tek_hareket': 2400, 'tek_sureli': 700, 'tek_adim_hizi': 650, 'tek_hiz_ayarla': 350, 'tek_yuksel': 450,
    'tek_alcal': 350, 'tek_irtifaya_cik': 500, 'tek_kalk': 300, 'tek_in': 200, 'tek_don': 700,
    'tek_git_koordinat': 250, 'tek_bekle': 250, 'tek_eve_don': 150, 'tek_yakin_yere_git': 700,
    'tek_yere_git': 2400, 'tek_dur': 300, 'tek_nazik': 500,
    'zincir_kritik': 3800, 'zincir_yon': 1800, 'zincir_genel': 5800, 'zincir_harita': 2300,
}
# negatif kategori agirliklari (temel ornek; gurultulu kopyalar ustune eklenir)
NEGATIF_AGIRLIK = {  # noqa: E121
    'negation': 800, 'self_correction': 600, 'contradictory_command': 400, 'cancellation': 300,
    'ambiguous_command': 300, 'question': 300, 'past_tense': 200, 'reported_speech': 200, 'conditional': 200,
    'hypothetical': 150, 'command_discussion': 150, 'context_dependent': 150, 'incomplete_speech': 200,
    'irrelevant_numeric_expression': 200, 'belirsiz_bekle': 80,
    'faz6_sabit': 1400, 'bozuk_zincir': 1100,
}
TEK_ORTUK_ORANI = 0.25     # Faz 6: 0.45
ZINCIR_ORTUK_ORANI = 0.15  # Faz 6: 0.30
_TERCIH = {'test': 0, 'val': 1, 'train': 2}  # esitlikte eval bolumu korunur
ORNEK_SAYISI = 4  # her atilma nedeni icin rapora yazilan ornek


def _kaydet(sayac, ornekler, neden, o):
    sayac[neden] += 1
    liste = ornekler.setdefault(neden, [])
    if len(liste) < ORNEK_SAYISI:
        liste.append({'girdi': o.get('norm') or normalize(o['cumle']), 'ham': o['cumle'],
                      'etiket': o['adimlar'], 'kaynak': o.get('kaynak')})


def _cogunluk(sayac):
    return min(sayac, key=lambda b: (-sayac[b], _TERCIH[b]))


# 1. havuzlar -------------------------------------------------------------------------------------
_SABIT_YON = {'yon': 'kuzeye', 'taraf': 'kuzey', 'dunya': 'kuzey', 'dunya_e': 'kuzeye', 'sagsol': 'sağa',
              'sagsol_ad': 'sağ', 'sagsol_den': 'sağdan'}


def sablon_ailesi(metin, komut):
    """sablonun yuzey ailesi: yon bosluklari sabit kelimeyle, sayilar dolduruculyla doldurulup maskelenir"""
    for b, k in _SABIT_YON.items():
        metin = metin.replace('{' + b + '}', k)
    metin = metin.replace('{yer}', 'hastaneye')
    cumle, _ = doldur(random.Random(0), metin, komut, {}, {})
    return sizinti.aile(normalize(cumle))


def _birlesim(anahtarlar):
    """{oge: [anahtar,...]} -> {oge: grup}; ortak anahtari olan ogeler ayni grup"""
    ata = {}

    def bul(x):
        ata.setdefault(x, x)
        while ata[x] != x:
            ata[x] = ata[ata[x]]
            x = ata[x]
        return x
    for oge, ks in anahtarlar.items():
        for k in ks:
            ra, rb = bul(('o', oge)), bul(('k', k))
            if ra != rb:
                ata[max(ra, rb)] = min(ra, rb)
    return {oge: bul(('o', oge)) for oge in anahtarlar}


def _faz6_sid(tur, metin, ulac):
    kaynak = u6.sablonlar.ULACLAR if ulac else u6.sablonlar.SABLONLAR
    for i, (m, _, _) in enumerate(kaynak.get(tur, [])):
        if m == metin:
            return f"faz6{'_ulac' if ulac else ''}:{tur}:{i}"
    liste = S61.ULACLAR if ulac else S61.SABLONLAR
    j = [m for m, _, _ in liste[tur]].index(metin)
    return f"faz61{'_ulac' if ulac else ''}:{tur}:{j}"


def sablon_havuzu(rng):
    """({bolum: {(tur, ulac): [Sablon]}}, {sid: aile}, rapor). Bolme aile bazli; Faz 4 bolumu korunur."""
    girdiler = []  # (sid, tur, ulac, Sablon, faz4_bolumu, havuza_girer, grup_anahtari)
    for b, liste in uret4.sablonlari_bol(random.Random(42)).items():
        for kaynak, komut, metin, sid in liste:
            s = Sablon(metin, komut, {}, frozenset({'zincir', 'faz4'}), kaynak, sid)
            girdiler.append((sid, komut, False, s, b, komut not in uret4.COK_ADIMA_GIRMEYEN, None))
    for ulac, sozluk in ((False, S61.SABLONLAR), (True, S61.ULACLAR)):
        for tur, liste in sozluk.items():
            for metin, sabit, etiket in liste:
                sid = _faz6_sid(tur, metin, ulac)
                s = Sablon(metin, u6._tur_komutu(tur, sabit), {k: v for k, v in sabit.items() if k != 'komut'},
                           etiket, 'faz6', sid)
                # nazik soru sablonlari turlerden bagimsiz tek grupta bolunur (her bolumde nazik ornek olsun)
                anahtar = ('nazik',) if 'nazik' in etiket else (
                    tur, ulac, 'ortuk' in etiket, sabit.get('yon'), 'donus180' in etiket)
                girdiler.append((sid, tur, ulac, s, None, True, anahtar))
    aile = {g[0]: sablon_ailesi(g[3].metin, g[3].komut) for g in girdiler}
    grup = _birlesim({g[0]: [aile[g[0]]] for g in girdiler})
    uyeler = defaultdict(list)
    for g in girdiler:
        uyeler[grup[g[0]]].append(g)
    grup_bolumu, serbest = {}, defaultdict(list)
    for gid, gs in uyeler.items():
        faz4 = Counter(g[4] for g in gs if g[4])
        if faz4:
            grup_bolumu[gid] = _cogunluk(faz4)
        else:
            serbest[gs[0][6]].append(gid)
    for anahtar in sorted(serbest, key=str):
        for b, parca in u6.bol(rng, sorted(serbest[anahtar], key=str)).items():
            for gid in parca:
                grup_bolumu[gid] = b
    havuz = {b: defaultdict(list) for b in BOLUMLER}
    tasinan = 0
    for g in girdiler:
        b = grup_bolumu[grup[g[0]]]
        tasinan += bool(g[4] and g[4] != b)
        if g[5]:
            havuz[b][(g[1], g[2])].append(g[3])
    aile_haritasi = {g[0]: str(grup[g[0]]) for g in girdiler}
    rapor = {'sablon': len(girdiler), 'aile': len(uyeler), 'faz4_bolumu_degisen_sablon': tasinan,
             'cok_uyeli_aile': sum(1 for gs in uyeler.values() if len(gs) > 1)}
    return havuz, aile_haritasi, rapor, {sid: grup_bolumu[grup[sid]] for sid in aile_haritasi}


def _harita_ailesi(metin):
    m = normalize(metin.format(yer='zzyer', yer_e='zzyere'))
    return sizinti.aile(m).replace('zzyere', '<YER>').replace('zzyer', '<YER>')


def harita_havuzu(rng):
    """(adlar, sablon, ulac), yer_bolumu, rapor. Yer adlari grup bazli; Faz 5 bolumleri korunur."""
    r5 = random.Random(42)  # uret_harita.uret ile ayni sira: once adlar, sonra sablonlar
    adlar5 = u6.hs_bol(r5, hs.YER_ADLARI)
    sablon5 = u6.hs_bol(r5, hs.YERE_GIT_SABLONLARI)
    faz5_bolum = {normalize(a): b for b in BOLUMLER for a in adlar5[b]}
    tur = {normalize(a): g for a, g in yerler.hepsi()}
    hepsi = sorted(set(faz5_bolum) | set(tur))
    gruplar = sizinti.yer_gruplari(hepsi)
    uyeler = defaultdict(list)
    for a in hepsi:
        uyeler[gruplar[a]].append(a)
    grup_bolumu, serbest = {}, defaultdict(list)
    for gid, adlar_ in uyeler.items():
        f5 = Counter(faz5_bolum[a] for a in adlar_ if a in faz5_bolum)
        if f5:
            grup_bolumu[gid] = _cogunluk(f5)
        else:
            serbest['tur_iceren' if any(tur.get(a) == 'tur_iceren' for a in adlar_) else 'genel'].append(gid)
    for k in sorted(serbest):
        for b, parca in u6.bol(rng, sorted(serbest[k]), 0.12, 0.15).items():
            for gid in parca:
                grup_bolumu[gid] = b
    yer_bolumu = {a: grup_bolumu[gruplar[a]] for a in hepsi}
    adlar = {b: [(a, 'faz5' if a in faz5_bolum else tur[a]) for a in hepsi if yer_bolumu[a] == b] for b in BOLUMLER}
    # yere_git sablonlari: aile bazli (Faz 5 bolumu korunur)
    girdiler = [(s, f'harita5:{hs.YERE_GIT_SABLONLARI.index(s)}', b) for b in BOLUMLER for s in sablon5[b]]
    girdiler += [(s, f'harita6:{i}', None) for i, s in enumerate(S61.HARITA_SABLONLARI)]
    sablon = _aile_bol(rng, girdiler, 0.1, 0.1)
    ulac_girdi = [(s, f'harita5_ulac:{i}', None) for i, s in enumerate(hs.YERE_GIT_ULAC)]
    ulac_girdi += [(s, f'harita6_ulac:{i}', None) for i, s in enumerate(S61.HARITA_ULACLARI)]
    ulac = _aile_bol(rng, ulac_girdi, 0.25, 0.25)
    rapor = {'yer_adi': len(hepsi), 'yer_grubu': len(uyeler),
             'cok_uyeli_grup': sum(1 for v in uyeler.values() if len(v) > 1),
             'faz5_bolumu_degisen_ad': sum(1 for a, b in faz5_bolum.items() if yer_bolumu[a] != b)}
    return (adlar, sablon, ulac), yer_bolumu, gruplar, rapor


def _aile_bol(rng, girdiler, val, test):
    aile = {sid: _harita_ailesi(s) for s, sid, _ in girdiler}
    grup = _birlesim({sid: [aile[sid]] for _, sid, _ in girdiler})
    uyeler = defaultdict(list)
    for g in girdiler:
        uyeler[grup[g[1]]].append(g)
    grup_bolumu, serbest = {}, []
    for gid, gs in uyeler.items():
        f5 = Counter(g[2] for g in gs if g[2])
        if f5:
            grup_bolumu[gid] = _cogunluk(f5)
        else:
            serbest.append(gid)
    for b, parca in u6.bol(rng, sorted(serbest, key=str), val, test).items():
        for gid in parca:
            grup_bolumu[gid] = b
    sonuc = {b: [] for b in BOLUMLER}
    for s, sid, _ in girdiler:
        sonuc[grup_bolumu[grup[sid]]].append((s, sid))
    return sonuc


def negatif_havuzu(rng):
    """{kategori: {bolum: [sablon]}}: her kategori kendi icinde sablon bazli bolunur"""
    havuz = {}
    for kat, liste in sorted(negatifler.KATEGORILER.items()):
        havuz[kat] = u6.bol(rng, list(enumerate(liste)), 0.12, 0.15)
    havuz['faz6_sabit'] = u6.bol(rng, negatifler.faz6_negatifleri(), 0.1, 0.12)
    havuz['bozuk_zincir'] = u6.bol(rng, list(enumerate(u6.negatifler.BOZUK_ADIMLAR)), 0.12, 0.15)
    return havuz


# 2. uretici --------------------------------------------------------------------------------------
class Uretici61(u6.Uretici):
    """Faz 6 ureticisi + yon dengesi + fiziksel akis + nazik / dur sablonlari"""

    def adaylar(self, tur, kisit, ulac=False):
        sonuc = super().adaylar(tur, kisit, ulac)
        if kisit.get('nazik'):
            sonuc = [s for s in sonuc if 'nazik' in s.etiket]
        return sonuc

    def parca(self, kisit, ulac=False):
        tur = kisit.get('tur', kisit['komut'])
        if tur in ('git_yon', 'git_yon_sure') and not kisit.get('yon') and not kisit.get('dunya'):
            dengeli = dict(kisit, yon=agirlikli(self.rng, S61.YON_AGIRLIK))
            p = super().parca(dengeli, ulac)
            if p is not None:
                return p
        if tur == 'don' and not kisit.get('donus180') and not kisit.get('yon'):
            p = super().parca(dict(kisit, yon=agirlikli(self.rng, S61.DON_AGIRLIK)), ulac)
            if p is not None:
                return p
        return super().parca(kisit, ulac)

    def akis_kisitlari(self, n, sabitler=None):
        """Faz 6 akisi; ortuk ileri orani dusuk, art arda don yok"""
        sabitler = sabitler or {}
        kisitlar, kullanilan = [], set()
        for i in range(n):
            if i in sabitler:
                kisitlar.append(sabitler[i])
                kullanilan.add(sabitler[i].get('tur', sabitler[i]['komut']))
                continue
            r = self.rng.random()
            sonraki = sabitler.get(i + 1, {}).get('komut')
            if i == 0 and r < 0.35:
                tur = 'kalk'
            elif i == n - 1 and r < 0.25:
                tur = self.rng.choice(['in', 'eve_don'])
            else:
                while True:
                    tur = agirlikli(self.rng, u6.ORTA_ADIMLAR)
                    onceki = kisitlar[-1].get('tur', kisitlar[-1]['komut']) if kisitlar else None
                    if (tur in u6.TEK_KEZ and tur in kullanilan) or (tur == onceki and tur in ('bekle', 'yuksel')):
                        continue
                    if tur == 'don' and 'don' in (onceki, sonraki):
                        continue
                    break
            kullanilan.add(tur)
            kisit = {'komut': u6._tur_komutu(tur, {}), 'tur': tur, 'zincir': True}
            if tur == 'git_yon' and self.rng.random() < ZINCIR_ORTUK_ORANI:
                kisit.update(yon='ileri', ortuk=True)
            if tur == 'don' and self.rng.random() < 0.08:
                kisit['donus180'] = True
            kisitlar.append(kisit)
        return kisitlar

    def zincir(self, kisitlar, kaynak):
        o = super().zincir(kisitlar, kaynak)
        if o is None or akis.fiziksel_bayraklar(o['adimlar']):
            return None
        return o


def tek_adimlar(u, kategori, adet):
    if kategori == 'tek_dur':
        return [{'cumle': c, 'adimlar': [a], 'kaynak': kategori, 'sablon': sid}
                for c, a, sid in (_dolgulu(u, u.parca({'komut': 'dur', 'tur': 'dur'})) for _ in range(adet)) if c]
    if kategori == 'tek_nazik':
        ornekler = []
        turler = sorted({t for (t, ul), ss in u.havuz.items() if not ul and any('nazik' in s.etiket for s in ss)})
        for _ in range(adet if turler else 0):
            tur = u.rng.choice(turler)
            p = u.parca({'komut': u6._tur_komutu(tur, {}), 'tur': tur, 'nazik': True})
            if p:
                ornekler.append({'cumle': p[0], 'adimlar': [p[1]], 'kaynak': kategori, 'sablon': p[2]})
        return ornekler
    tur = u6.TEK_TURLER.get(kategori)
    ornekler = []
    for i in range(adet):
        if kategori == 'tek_yere_git':
            cumle, adim, sid = u.yere_git(ad=u.yer_adi(0.35))
        else:
            kisit = {'komut': u6._tur_komutu(tur, {}), 'tur': tur}
            r = u.rng.random()
            if tur == 'git_yon' and r < TEK_ORTUK_ORANI:
                kisit.update(yon='ileri', ortuk=True)
            if tur == 'don':
                kisit['donus180'] = r < 0.12
            p = u.parca(kisit)
            if p is None:
                continue
            cumle, adim, sid = p
            if tur in ('in', 'eve_don', 'kalk') and i % 3 and u.rng.random() < 0.7:
                cumle = gurultu.dolgu(u.rng, cumle)
        ornekler.append({'cumle': cumle, 'adimlar': [adim], 'kaynak': kategori, 'sablon': sid})
    return ornekler


def _dolgulu(u, p):
    if p is None:
        return None, None, None
    cumle, adim, sid = p
    if u.rng.random() < 0.5:
        cumle = gurultu.dolgu(u.rng, cumle)
    return cumle, adim, sid


def yon_zincirleri(u, adet):
    """acik yonlu (ileri disi agirlikli) hareket zincirleri: yon gecisini ogretir ("geri 20 m gel sonra
    sola 10 m kay sonra kuzeye 30 m uç"); arada tek don olabilir"""
    ornekler = []
    for _ in range(adet):
        n = agirlikli(u.rng, [(2, 40), (3, 35), (4, 25)])
        kisitlar = []
        for i in range(n):
            if i and kisitlar[-1]['komut'] != 'don' and u.rng.random() < 0.2:
                kisitlar.append({'komut': 'don', 'tur': 'don', 'zincir': True})
                continue
            tur = 'git_yon_sure' if u.rng.random() < 0.12 else 'git_yon'
            kisitlar.append({'komut': 'git_yon', 'tur': tur, 'zincir': True})
        if u.rng.random() < 0.25:
            kisitlar = [{'komut': 'kalk', 'tur': 'kalk', 'zincir': True}] + kisitlar[:4]
        o = u.zincir(kisitlar[:5], 'zincir_yon')
        if o:
            ornekler.append(o)
    return ornekler


# 3. negatifler -----------------------------------------------------------------------------------
_BAGLAC_BASLARI = ('sonra', 've', 'ardından', 'ondan sonra', 'daha sonra', 'arkasından')


def _pos_cumle(u):
    """{pos} boslugu icin bolumun sablonlarindan tek adimli pozitif cumle"""
    for _ in range(10):
        tur = agirlikli(u.rng, [('git_yon', 30), ('yuksel', 10), ('alcal', 8), ('don', 12), ('kalk', 6), ('in', 6),
                                ('eve_don', 5), ('bekle', 6), ('irtifaya_cik', 6), ('yere_git', 11)])
        p = u.parca({'komut': tur, 'tur': tur})
        if p:
            return p[0]
    return 'kalk'


def negatif_ornekler(u, havuz, b, adetler):
    ornekler = []
    for kat, adet in adetler.items():
        if kat == 'faz6_sabit':
            liste = havuz[kat][b]
            for i in range(adet):
                cumle, grup = liste[i % len(liste)]
                if i >= len(liste):
                    if cumle in negatifler.TEK_KEZ:
                        continue
                    cumle = gurultu.dolgu(u.rng, cumle)
                ornekler.append({'cumle': cumle, 'kaynak': f'negatif:{grup}', 'sablon': f'negatif6:{grup}',
                                 'negatif_kategori': f'faz6_{grup}'})
        elif kat == 'bozuk_zincir':
            for _ in range(adet):
                o = _bozuk_zincir(u, havuz[kat][b])
                if o:
                    ornekler.append(o)
        else:
            liste = havuz[kat][b]
            if not liste:
                continue
            for _ in range(adet):
                i, sablon = u.rng.choice(liste)
                cumle = negatifler.doldur_negatif(u.rng, sablon, u, lambda: _pos_cumle(u))
                if u.rng.random() < 0.3:
                    cumle = gurultu.dolgu(u.rng, cumle)
                ornekler.append({'cumle': cumle, 'kaynak': f'negatif:{kat}', 'sablon': f'negatif61:{kat}:{i}',
                                 'negatif_kategori': kat})
    for o in ornekler:
        o['adimlar'] = [{'komut': 'bilinmiyor'}]
    return ornekler


def _bozuk_zincir(u, bozuk):
    """tek adimi bozuk zincir -> butun cumle bilinmiyor. Faz 6'daki "sonra önce", cift baglac ve
    "hemen m ilerle" artiklari olmadan: bozuk adim ayri bir yan cumle olarak, tek baglacla eklenir"""
    n = agirlikli(u.rng, [(2, 50), (3, 35), (4, 15)])
    kisitlar = u.akis_kisitlari(n)
    parcalar = []
    for k in kisitlar:
        p = u.parca(k)
        if p is None:
            return None
        parcalar.append(p[0])
    i, kotu = u.rng.choice(bozuk)
    parcalar.insert(u.rng.randint(0, len(parcalar)), kotu)
    cumle = parcalar[0]
    for p in parcalar[1:]:
        cumle += f' {u.rng.choice(_BAGLAC_BASLARI)} {p}'
    return {'cumle': cumle, 'kaynak': 'negatif:bozuk_zincir', 'sablon': f'negatif6_bozuk:{i}',
            'negatif_kategori': 'bozuk_zincir'}


# 4. gurultu --------------------------------------------------------------------------------------
def gurultulu_kopyalar(rng, ornekler, oran, sayac):
    kopyalar = []
    for o in ornekler:
        if rng.random() >= oran:
            continue
        negatif = o['adimlar'][0]['komut'] == 'bilinmiyor'
        sonuc = gurultu.gurultu_ekle(rng, o['cumle'], o['adimlar'], negatif=negatif)
        if sonuc is None:
            sayac['gurultu: guvenli kopya uretilemedi'] += 1
            continue
        cumle, adimlar, uygulanan = sonuc
        kopyalar.append({**o, 'cumle': cumle, 'adimlar': adimlar, 'gurultu': '+'.join(uygulanan),
                         'orijinal': o['cumle'], 'parent_id': o['id'], 'noise_source': 'synthetic'})
    return kopyalar


# 5. faz 5 ----------------------------------------------------------------------------------------
def faz5_satirlari(sayac, kayit=None):
    """Faz 6'nin Faz 5 temizligi + anlam kapisi + gecerli komutlu negatif + fiziksel bayrak"""
    faz5, atilan, duzeltilen = faz5_temizle.temizle()
    for k, v in atilan.items():
        sayac[k] += v
    sonuc = {}
    for b in BOLUMLER:
        satirlar = []
        for j, o in enumerate(faz5[b]):
            negatif = o['adimlar'][0]['komut'] == 'bilinmiyor'
            neden = None
            if negatif and negatifler.gecerli_komut_iceriyor(o['norm']):
                neden = 'negatif ama gecerli sayili komut iceriyor'
            elif not negatif:
                neden = anlam.sorun(o['norm'], o['adimlar'])
            if neden:
                _kaydet(sayac, kayit if kayit is not None else {}, f"faz5 anlam [{o['kaynak']}]: {neden}", o)
                continue
            kaynak_stt = o['kaynak'] == 'ek'
            satirlar.append({**o, 'id': f'f5-{b}-{j:05d}', 'orijinal': o['cumle'],
                             'noise_source': 'synthetic_tts_stt' if kaynak_stt else (
                                 'synthetic' if o.get('gurultu') else 'none'),
                             'fiziksel_supheli': akis.fiziksel_bayraklar(o['adimlar']),
                             'negatif_kategori': o['kaynak'].split(':', 1)[1] if negatif and ':' in o['kaynak']
                             else ('faz5' if negatif else None)})
        sonuc[b] = satirlar
    return sonuc, duzeltilen


# 6. temizle --------------------------------------------------------------------------------------
def temizle(ornekler, yasakli, gorulen, sayac, kayit=None):
    temiz, bu_bolum = [], set()
    kayit = {} if kayit is None else kayit
    for o in ornekler:
        norm = o.get('norm') or normalize(o['cumle'])
        neden = faz6_sorun(norm, o['adimlar']) if norm else 'bos'
        negatif = o['adimlar'][0]['komut'] == 'bilinmiyor'
        if neden is None and not negatif and o.get('faz') != 'faz5':
            neden = anlam.sorun(norm, o['adimlar'])
        if neden is None and negatif and o.get('negatif_kategori') not in negatifler.KOMUT_ICEREBILIR \
                and negatifler.gecerli_komut_iceriyor(norm):
            neden = 'negatif ama gecerli sayili komut iceriyor'
        if neden is None and norm in yasakli:
            neden = 'elle yazilmis test setinde var'
        if neden is None and norm in gorulen:
            neden = 'baska bolumde var'
        if neden is None and norm in bu_bolum:
            neden = 'tekrar'
        if neden:
            _kaydet(sayac, kayit, f"{o.get('faz', FAZ)}: {neden.split(':')[0]}", {**o, 'norm': norm})
            continue
        bu_bolum.add(norm)
        temiz.append({**o, 'norm': norm})
    return temiz


def etiket_celiskileri(bolumler, sayac, kayit):
    """ayni normalize ya da maskeli yuzeye farkli etiket imzasi: azinlik etiketi (ya da %90 cogunluk yoksa
    hepsi) atilir"""
    for anahtar_ad, anahtar in (('normalize', lambda o: o['norm']),
                                ('maske', lambda o: sizinti.maske(o['norm'], o['adimlar']))):
        gruplar = defaultdict(Counter)
        for b in BOLUMLER:
            for o in bolumler[b]:
                gruplar[anahtar(o)][sizinti.komut_imzasi(o['adimlar'])] += 1
        tut = {}
        for k, imzalar in gruplar.items():
            if len(imzalar) > 1:
                imza, n = imzalar.most_common(1)[0]
                tut[k] = imza if n / sum(imzalar.values()) >= 0.9 else None
        for b in BOLUMLER:
            kalan = []
            for o in bolumler[b]:
                k = anahtar(o)
                if k in tut and sizinti.komut_imzasi(o['adimlar']) != tut[k]:
                    _kaydet(sayac, kayit, f'celiskili etiket ({anahtar_ad})', o)
                    continue
                kalan.append(o)
            bolumler[b] = kalan
    return bolumler


def sizinti_temizle(bolumler, yer_gruplari, sablon_bolumu, sayac, kayit):
    """bolumler arasi ortak anahtarli satirlardan cogunluk bolumu disindakiler atilir. Sira: parent_id,
    sablon ailesi, maske (3), yakin kopya (4 + 8), yer adi grubu (7)"""
    def gecis(ad, anahtarlar):
        gruplar = defaultdict(Counter)
        for b in BOLUMLER:
            for o in bolumler[b]:
                for k in anahtarlar(o):
                    gruplar[k][b] += 1
        hedef = {k: _cogunluk(v) for k, v in gruplar.items() if len(v) > 1}
        for b in BOLUMLER:
            kalan = []
            for o in bolumler[b]:
                if any(k in hedef and hedef[k] != b for k in anahtarlar(o)):
                    _kaydet(sayac, kayit, f"sizinti [{ad}] {o.get('faz', FAZ)}", o)
                    continue
                kalan.append(o)
            bolumler[b] = kalan

    gecis('5-6 parent_id', lambda o: [o.get('parent_id') or o['id']])
    # 4b: sablon kimliginin ailesi baska bolume atanmissa (Faz 5 satirlari)
    for b in BOLUMLER:
        kalan = []
        for o in bolumler[b]:
            if any(sablon_bolumu.get(sid, b) != b for sid in o['sablon'].split('+')):
                _kaydet(sayac, kayit, f"sizinti [4 sablon ailesi] {o.get('faz', FAZ)}", o)
                continue
            kalan.append(o)
        bolumler[b] = kalan
    gecis('3 maske', lambda o: [sizinti.maske(o['norm'], o['adimlar'])])
    gecis('4/8 aile-yakin kopya', lambda o: [sizinti.yakin_kopya(o['norm'], o['adimlar'])])
    gecis('7 yer grubu', lambda o: [yer_gruplari.get(a['ad'], sizinti.yer_kanonik(a['ad']))
                                    for a in o['adimlar'] if a['komut'] == 'yere_git'])
    return bolumler


# 7. satir ----------------------------------------------------------------------------------------
def _ros_uyumlu(adimlar):
    """ROS command_parser (dogrula_genis) bu etiketi kabul ediyor mu? git_yon.saniye ve adim 'hiz'i yalniz
    canli llm/ yolunda var (sozlesme farki: FAZ6_1_DATASET_REPORT.md, bolum 15)"""
    from command_parser.harita_komutlari import dogrula_genis
    try:
        dogrula_genis({'adimlar': adimlar})
        return True
    except (ValueError, TypeError, KeyError):
        return False


def kategori(o):
    if o['adimlar'][0]['komut'] == 'bilinmiyor':
        return 'negatif'
    return o.get('kategori') or o['kaynak']


def satir(o):
    meta = dict(
        id=o['id'], parent_id=o.get('parent_id'), ham=o['cumle'], orijinal=o.get('orijinal', o['cumle']),
        kaynak=o['kaynak'], sablon=o['sablon'], gurultu=o.get('gurultu', ''),
        noise_source=o.get('noise_source', 'none'), komutlar=[a['komut'] for a in o['adimlar']],
        faz=o.get('faz', FAZ), kategori=kategori(o), adim_sayisi=len(o['adimlar']),
        negatif_kategori=o.get('negatif_kategori'), ros_uyumlu=_ros_uyumlu(o['adimlar']),
        fiziksel_supheli=o.get('fiziksel_supheli', []))
    if o.get('faz') == 'faz5':
        meta['faz5_duzeltme'] = o.get('faz5_duzeltme', [])
    return sohbet_ornegi(o['norm'], o['adimlar'], **meta)


# 8. uret -----------------------------------------------------------------------------------------
def uret(tohum=42, olcek=1.0, gurultu_orani=0.3, negatif_orani=0.23):
    """{bolum: [ornek]}, rapor"""
    rng = random.Random(tohum)
    havuz, aile_haritasi, sablon_raporu, sablon_bolumu = sablon_havuzu(rng)
    harita, yer_bolumu, yer_gruplari, yer_raporu = harita_havuzu(rng)
    neg_havuz = negatif_havuzu(rng)
    sayac, kayit = Counter(), {}
    faz5, duzeltilen = faz5_satirlari(sayac, kayit)
    yasakli = el_yazisi_cumleler()
    gorulen, bolumler = set(), {}
    for b in ('test', 'val', 'train'):  # once test: ayni cumle train'de cikarsa train'den atilir
        u = Uretici61(rng, b, havuz, harita)
        carpan = OLCEK[b] * olcek
        yeni = []
        for kat, hedef in HEDEF.items():
            adet = max(3, int(hedef * carpan))
            if kat.startswith('tek_'):
                yeni += tek_adimlar(u, kat, adet)
            elif kat == 'zincir_kritik':
                yeni += [o for o in u6.kritik_zincirler(u, adet)]
            elif kat == 'zincir_yon':
                yeni += yon_zincirleri(u, adet)
            elif kat == 'zincir_genel':
                yeni += u6.genel_zincirler(u, adet)
            else:
                yeni += u6.harita_zincirleri(u, adet)
        for i, o in enumerate(yeni):
            o['id'] = f'f61-{b}-p{i:06d}'
        yeni += gurultulu_kopyalar(rng, yeni, gurultu_orani, sayac)
        n_neg = int(len(yeni) * negatif_orani / (1 - negatif_orani) / (1 + gurultu_orani * 0.8))
        toplam_agirlik = sum(NEGATIF_AGIRLIK.values())
        adetler = {k: max(2, round(n_neg * v / toplam_agirlik)) for k, v in NEGATIF_AGIRLIK.items()}
        neg = negatif_ornekler(u, neg_havuz, b, adetler)
        for i, o in enumerate(neg):
            o['id'] = f'f61-{b}-n{i:06d}'
        neg += gurultulu_kopyalar(rng, neg, gurultu_orani, sayac)
        temiz = temizle(faz5[b] + yeni + neg, yasakli, gorulen, sayac, kayit)
        gorulen |= {o['norm'] for o in temiz}
        bolumler[b] = temiz
    bolumler = etiket_celiskileri(bolumler, sayac, kayit)
    bolumler = sizinti_temizle(bolumler, yer_gruplari, sablon_bolumu, sayac, kayit)
    for b in BOLUMLER:
        bolumler[b].sort(key=lambda o: o['id'])
        random.Random(f'{tohum}-{b}').shuffle(bolumler[b])
    return bolumler, {'atilan': sayac, 'atilan_ornek': kayit, 'duzeltilen': duzeltilen, 'tohum': tohum, 'olcek': olcek,
                      'sablon': sablon_raporu, 'yer': yer_raporu, 'aile_haritasi': aile_haritasi,
                      'gurultu_orani': gurultu_orani, 'negatif_orani': negatif_orani}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--tohum', type=int, default=42)
    ap.add_argument('--olcek', type=float, default=1.0, help='HEDEF sayilarinin carpani (deneme icin 0.05)')
    ap.add_argument('--cikti', default=CIKTI)
    ap.add_argument('--rapor-yok', action='store_true', help='yalniz jsonl yaz (testler icin hizli)')
    args = ap.parse_args(argv)
    for yasak in ('data', 'data_faz5', os.path.join('train', 'data_faz6')):
        if os.path.abspath(args.cikti) == os.path.abspath(os.path.join(FINETUNE, yasak)):
            raise SystemExit(f'{yasak}/ baseline olarak korunur: uzerine yazilmaz')
    bolumler, rapor = uret(args.tohum, args.olcek)
    os.makedirs(args.cikti, exist_ok=True)
    for b in BOLUMLER:
        jsonl_yaz(os.path.join(args.cikti, f'{b}.jsonl'), [satir(o) for o in bolumler[b]])
    print(' | '.join(f'{b}: {len(bolumler[b])}' for b in BOLUMLER))
    if args.rapor_yok:
        return 0
    from .rapor import tum_raporlar
    hatalar = tum_raporlar(args.cikti, rapor, vars(args))
    for h in hatalar[:30]:
        print('HATA', h)
    print('TÜM KONTROLLER GEÇTİ' if not hatalar else f'{len(hatalar)} hata')
    return 1 if hatalar else 0


if __name__ == '__main__':
    raise SystemExit(main())
