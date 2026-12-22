"""Faz 6 veri seti: temizlenmis Faz 5 + kapsamli yeni ornekler -> finetune/train/data_faz6/

    python3 -m finetune.data_gen.faz6.uret                 # depo kokunden (~1 dk)
    python3 -m finetune.data_gen.faz6.uret --olcek 0.05    # kucuk deneme seti

Akis:
  1. havuzlar      : sablonlar ve yer adlari train/val/test'e AYRILIR. Faz 4 sablonlari ve Faz 5 yer adlari
                     Faz 5'teki bolumlerinde kalir (eski test seti yeni egitime sizmaz).
  2. tek adim      : yonsuz hareket, sureli ucus, adim hizi, irtifa/donus ayrimlari, harita ...
  3. zincirler     : 2-5 adim; "kritik" zincirlerde yonsuz "ilerle" geri/sol/kuzey/donusten hemen sonra gelir
  4. gurultu       : Whisper/STT bozulmalari ve konusma dili kopyalari
  5. negatifler    : eksik parametre, desteklenmeyen is, yarim cumle, tek adimi bozuk zincir (%13-14)
  6. faz 5         : faz5_temizle ile duzeltilmis eski satirlar
  7. temizle       : normalize, kontrol.sorun, el yazisi test seti, tekrar ve bolumler arasi sizinti
  8. yaz           : chat-JSONL + dagilim.md
Ayni tohumla her calistirma ayni veriyi uretir.
"""
import argparse
from collections import defaultdict, namedtuple
import os
import random

from ...ortak import FINETUNE, KOK, el_yazisi_cumleler, jsonl_yaz, normalize, sohbet_ornegi
from .. import harita_sablonlari as hs
from .. import uret as uret4
from . import faz5_temizle, gurultu, negatifler, sablonlar, yerler
from .doldur import bosluklar, doldur, uyar
from .kontrol import sorun

CIKTI = os.path.join(FINETUNE, 'train', 'data_faz6')
BOLUMLER = ('train', 'val', 'test')
OLCEK = {'train': 1.0, 'val': 0.1, 'test': 0.12}
Sablon = namedtuple('Sablon', 'metin komut sabit etiket kaynak sid')

# train icin hedef (temizlik oncesi) ornek sayilari
HEDEF = {
    'tek_hareket': 2600, 'tek_sureli': 700, 'tek_adim_hizi': 700, 'tek_hiz_ayarla': 350,
    'tek_yuksel': 450, 'tek_alcal': 350, 'tek_irtifaya_cik': 500, 'tek_kalk': 300, 'tek_in': 200,
    'tek_don': 700, 'tek_git_koordinat': 250, 'tek_bekle': 250, 'tek_eve_don': 150, 'tek_yakin_yere_git': 700,
    'tek_yere_git': 2400, 'zincir_kritik': 4500, 'zincir_genel': 5500, 'zincir_harita': 2200,
}
# zincirin orta adimlari: (tur, agirlik); tur = komut ya da git_yon_sure / adim_hizi
ORTA_ADIMLAR = [('git_yon', 30), ('don', 14), ('yuksel', 8), ('alcal', 5), ('irtifaya_cik', 6), ('bekle', 9),
                ('hiz_ayarla', 5), ('git_yon_sure', 4), ('adim_hizi', 4), ('yakin_yere_git', 3), ('yere_git', 5),
                ('git_koordinat', 2)]
TEK_KEZ = {'yere_git', 'yakin_yere_git', 'git_koordinat', 'hiz_ayarla'}
ADIM_SAYISI = [(2, 25), (3, 30), (4, 25), (5, 20)]


def agirlikli(rng, ciftler):
    return rng.choices([c for c, _ in ciftler], weights=[w for _, w in ciftler])[0]


def bol(rng, liste, val=0.1, test=0.1):
    liste = list(liste)
    rng.shuffle(liste)
    n = len(liste)
    n_test = max(1, round(n * test)) if n >= 3 else 0
    n_val = max(1, round(n * val)) if n >= 3 else 0
    return {'test': liste[:n_test], 'val': liste[n_test:n_test + n_val], 'train': liste[n_test + n_val:]}


# 1. havuzlar
def _tur_komutu(tur, sabit):
    return sabit.get('komut', 'git_yon') if tur in ('git_yon_sure', 'adim_hizi') else tur


def sablon_havuzu(rng):
    """{bolum: {(tur, ulac): [Sablon]}}"""
    havuz = {b: defaultdict(list) for b in BOLUMLER}
    # Faz 4 (Faz 5 verisini ureten bolme; ayni tohum -> ayni bolme)
    for b, girdiler in uret4.sablonlari_bol(random.Random(42)).items():
        for kaynak, komut, metin, sid in girdiler:
            if komut not in uret4.COK_ADIMA_GIRMEYEN:
                havuz[b][(komut, False)].append(Sablon(metin, komut, {}, frozenset({'zincir', 'faz4'}), kaynak, sid))
    # Faz 6: her tur, ortuk/sabit yon/180 gruplarina gore ayri bolunur (her bolumde her grup olsun)
    for ulac, sozluk in ((False, sablonlar.SABLONLAR), (True, sablonlar.ULACLAR)):
        for tur, liste in sozluk.items():
            gruplar = defaultdict(list)
            for i, (metin, sabit, etiket) in enumerate(liste):
                sid = f"faz6{'_ulac' if ulac else ''}:{tur}:{i}"
                s = Sablon(metin, _tur_komutu(tur, sabit), {k: v for k, v in sabit.items() if k != 'komut'},
                           etiket, 'faz6', sid)
                gruplar[('ortuk' in etiket, sabit.get('yon'), 'donus180' in etiket)].append(s)
            for anahtar in sorted(gruplar, key=str):
                for b, parca in bol(rng, gruplar[anahtar]).items():
                    havuz[b][(tur, ulac)] += parca
    return havuz


def harita_havuzu(rng):
    """yer adlari ve yere_git sablonlari; Faz 5'teki adlar/sablonlar Faz 5 bolumunde kalir"""
    r5 = random.Random(42)  # uret_harita.uret ile ayni sira: once adlar, sonra sablonlar
    adlar5 = hs_bol(r5, hs.YER_ADLARI)
    sablon5 = hs_bol(r5, hs.YERE_GIT_SABLONLARI)
    faz5_adlari = {normalize(a) for a in hs.YER_ADLARI}
    adlar = {b: [(normalize(a), 'faz5') for a in adlar5[b]] for b in BOLUMLER}
    gruplar = defaultdict(list)
    for ad, grup in yerler.hepsi():
        if normalize(ad) not in faz5_adlari:
            gruplar[grup].append(normalize(ad))
    for grup in sorted(gruplar):
        for b, parca in bol(rng, sorted(set(gruplar[grup])), 0.12, 0.15).items():
            adlar[b] += [(a, grup) for a in parca]
    sablon = {b: [(s, f'harita5:{hs.YERE_GIT_SABLONLARI.index(s)}') for s in sablon5[b]] for b in BOLUMLER}
    for b, parca in bol(rng, list(enumerate(sablonlar.HARITA_SABLONLARI))).items():
        sablon[b] += [(s, f'harita6:{i}') for i, s in parca]
    ulac = {b: [] for b in BOLUMLER}
    for kaynak, liste in (('harita5_ulac', hs.YERE_GIT_ULAC), ('harita6_ulac', sablonlar.HARITA_ULACLARI)):
        for b, parca in bol(rng, list(enumerate(liste)), 0.25, 0.25).items():
            ulac[b] += [(s, f'{kaynak}:{i}') for i, s in parca]
    return adlar, sablon, ulac


def hs_bol(rng, liste):
    """uret_harita.bol ile birebir ayni bolme"""
    from ..uret_harita import bol as bol5
    return bol5(rng, liste)


class Uretici:
    """bir bolumun (train/val/test) havuzlarindan ornek ureten yardimci"""

    def __init__(self, rng, bolum, havuz, harita):
        self.rng, self.b = rng, bolum
        self.havuz = havuz[bolum]
        adlar, sablon, ulac = harita
        self.adlar, self.yer_sablonlari, self.yer_ulaclari = adlar[bolum], sablon[bolum], ulac[bolum]
        self.tur_iceren = [a for a, g in self.adlar if g == 'tur_iceren' or any(
            t in a for t in ('hastane', 'park', 'lise', 'okul', 'eczane', 'karakol', 'polis', 'itfaiye'))]

    # --- tek parca
    def adaylar(self, tur, kisit, ulac=False):
        sonuc = []
        for s in self.havuz.get((tur, ulac), []):
            if kisit.get('ortuk') and 'ortuk' not in s.etiket:
                continue
            if tur == 'don' and bool(kisit.get('donus180')) != ('donus180' in s.etiket):
                continue
            if kisit.get('zincir') and 'zincir' not in s.etiket and not ulac:
                continue
            if uyar(bosluklar(s.metin), s.sabit, kisit):
                sonuc.append(s)
        return sonuc

    def parca(self, kisit, ulac=False):
        """(cumle, adim, sid) ya da None (bu bolumde uygun sablon yoksa)"""
        tur = kisit.get('tur', kisit['komut'])
        if tur == 'yere_git':
            return self.yere_git(ulac)
        adaylar = self.adaylar(tur, kisit, ulac)
        if not adaylar:
            return None
        agirlik = [1.5 if s.kaynak == 'faz6' else 1.0 for s in adaylar]
        s = self.rng.choices(adaylar, weights=agirlik)[0]
        cumle, adim = doldur(self.rng, s.metin, s.komut, s.sabit, kisit)
        return cumle, adim, s.sid

    def yer_adi(self, tur_iceren_orani=0.3):
        if self.tur_iceren and self.rng.random() < tur_iceren_orani:
            return self.rng.choice(self.tur_iceren)
        return self.rng.choice(self.adlar)[0]

    def yere_git(self, ulac=False, ad=None):
        ad = ad or self.yer_adi()
        liste = self.yer_ulaclari if ulac else self.yer_sablonlari
        metin, sid = self.rng.choice(liste)
        ek = hs.yonelme(ad)
        r = self.rng.random()
        if r < 0.3:
            ek = hs.kesmesiz(ek)  # whisper kesme yazmaz: "alsancağa"
        elif r < 0.38 and not ulac and metin.startswith('{yer_e} ') and len(metin.split()) == 2:
            ek = ad  # ek kaybi: "anıtkabir git"
        return metin.format(yer=ad, yer_e=ek), {'komut': 'yere_git', 'ad': ad}, sid

    # --- zincir
    def akis_kisitlari(self, n, sabitler=None):
        """genel ucus akisi: kalk basta, in/eve_don sonda, harita/koordinat en fazla bir kez"""
        sabitler = sabitler or {}
        kisitlar, kullanilan = [], set()
        for i in range(n):
            if i in sabitler:
                kisitlar.append(sabitler[i])
                kullanilan.add(sabitler[i].get('tur', sabitler[i]['komut']))
                continue
            r = self.rng.random()
            if i == 0 and r < 0.35:
                tur = 'kalk'
            elif i == n - 1 and r < 0.25:
                tur = self.rng.choice(['in', 'eve_don'])
            else:
                while True:
                    tur = agirlikli(self.rng, ORTA_ADIMLAR)
                    onceki = kisitlar[-1].get('tur', kisitlar[-1]['komut']) if kisitlar else None
                    if (tur in TEK_KEZ and tur in kullanilan) or (tur == onceki and tur in ('bekle', 'yuksel')):
                        continue
                    break
            kullanilan.add(tur)
            kisit = {'komut': _tur_komutu(tur, {}), 'tur': tur, 'zincir': True}
            if tur == 'git_yon' and self.rng.random() < 0.3:
                kisit.update(yon='ileri', ortuk=True)
            if tur == 'don' and self.rng.random() < 0.08:
                kisit['donus180'] = True
            kisitlar.append(kisit)
        return kisitlar

    def zincir(self, kisitlar, kaynak):
        """kisitlardan cumle kurar; ulac yalniz son olmayan adimda. None: uygun sablon yok"""
        n = len(kisitlar)
        ulaclar = [i < n - 1 and self.rng.random() < 0.18 for i in range(n)]
        parcalar = []
        for i, kisit in enumerate(kisitlar):
            p = self.parca(kisit, ulaclar[i]) if ulaclar[i] else None
            if p is None:
                ulaclar[i] = False
                p = self.parca(kisit)
            if p is None:
                return None
            parcalar.append(p)
        cumle = ('önce ' if self.rng.random() < 0.18 else '') + parcalar[0][0]
        for i in range(1, n):
            if ulaclar[i - 1]:
                cumle += ' ' + parcalar[i][0]
                continue
            if i == n - 1 and n >= 3 and self.rng.random() < 0.12:
                baglac = self.rng.choice(sablonlar.SON_BAGLACLAR)
            else:
                baglac = agirlikli(self.rng, sablonlar.BAGLACLAR)
            ayrac = ', ' if baglac == ',' else (' ' if not baglac else f' {baglac} ')
            cumle += ayrac + parcalar[i][0]
        return {'cumle': cumle, 'adimlar': [p[1] for p in parcalar], 'kaynak': kaynak,
                'sablon': '+'.join(p[2] for p in parcalar)}


# 2. tek adim
TEK_TURLER = {
    'tek_hareket': 'git_yon', 'tek_sureli': 'git_yon_sure', 'tek_adim_hizi': 'adim_hizi',
    'tek_hiz_ayarla': 'hiz_ayarla', 'tek_yuksel': 'yuksel', 'tek_alcal': 'alcal', 'tek_irtifaya_cik': 'irtifaya_cik',
    'tek_kalk': 'kalk', 'tek_in': 'in', 'tek_don': 'don', 'tek_git_koordinat': 'git_koordinat',
    'tek_bekle': 'bekle', 'tek_eve_don': 'eve_don', 'tek_yakin_yere_git': 'yakin_yere_git',
}


def tek_adimlar(u, kategori, adet):
    tur = TEK_TURLER.get(kategori)
    ornekler = []
    for i in range(adet):
        if kategori == 'tek_yere_git':
            cumle, adim, sid = u.yere_git(ad=u.yer_adi(0.35))
        else:
            kisit = {'komut': _tur_komutu(tur, {}), 'tur': tur}
            r = u.rng.random()
            if tur == 'git_yon' and r < 0.45:  # oncelik: yonsuz / ortuk ileri
                kisit.update(yon='ileri', ortuk=True)
            if tur == 'don':
                kisit['donus180'] = r < 0.15
            p = u.parca(kisit)
            if p is None:
                continue
            cumle, adim, sid = p
            if tur in ('in', 'eve_don', 'kalk') and i % 3 and u.rng.random() < 0.7:
                cumle = gurultu.dolgu(u.rng, cumle)  # parametresiz sablon ancak dolguyla cesitlenir
        ornekler.append({'cumle': cumle, 'adimlar': [adim], 'kaynak': kategori, 'sablon': sid})
    return ornekler


# 3. zincirler
def kritik_zincirler(u, adet):
    """yonsuz 'ilerle' (etiket: ileri) geri/sol/sag/dunya yonu/donusten HEMEN sonra: yon sizintisini kirar"""
    ornekler = []
    for _ in range(adet):
        r = u.rng.random()
        if r < 0.12:  # devriye: ilerle - dön - ilerle - dön - ilerle
            n = u.rng.choice([3, 4, 5])
            don = {'komut': 'don', 'tur': 'don', 'zincir': True}
            ilerle = {'komut': 'git_yon', 'tur': 'git_yon', 'yon': 'ileri', 'ortuk': True, 'zincir': True}
            kisitlar = [ilerle if i % 2 == 0 else don for i in range(n)]
            if u.rng.random() < 0.3:
                kisitlar[0] = {'komut': 'git_yon', 'tur': 'git_yon', 'yon': 'ileri', 'zincir': True}
        elif r < 0.2:  # dunya yonleriyle kare: kuzey -> dogu -> guney -> bati (+ ilerle)
            yonler = u.rng.choice([['kuzey', 'dogu', 'guney', 'bati'], ['guney', 'bati', 'kuzey', 'dogu'],
                                   ['dogu', 'guney', 'bati', 'kuzey']])
            kisitlar = [{'komut': 'git_yon', 'tur': 'git_yon', 'yon': y, 'dunya': True, 'zincir': True}
                        for y in yonler]
            if u.rng.random() < 0.5:
                kisitlar = kisitlar[:3] + [{'komut': 'git_yon', 'tur': 'git_yon', 'yon': 'ileri', 'ortuk': True,
                                            'zincir': True}]
            if u.rng.random() < 0.3:
                kisitlar = [{'komut': 'kalk', 'tur': 'kalk', 'zincir': True}] + kisitlar
        else:
            n = agirlikli(u.rng, ADIM_SAYISI)
            p = u.rng.randint(1, n - 1)
            baglam = dict(agirlikli(u.rng, sablonlar.BAGLAM_KISITLARI), zincir=True)
            baglam['tur'] = baglam['komut']
            if baglam.get('dunya'):
                baglam['yon'] = u.rng.choice(['kuzey', 'guney', 'dogu', 'bati'])
            hedef_tur = agirlikli(u.rng, [('git_yon', 85), ('git_yon_sure', 10), ('adim_hizi', 5)])
            hedef = {'komut': 'git_yon', 'tur': hedef_tur, 'yon': 'ileri', 'ortuk': True, 'zincir': True}
            if u.rng.random() < 0.12:  # tersi: ileri'den sonra geri (ileri kopyalanmasin)
                baglam = {'komut': 'git_yon', 'tur': 'git_yon', 'yon': 'ileri', 'ortuk': True, 'zincir': True}
                hedef = {'komut': 'git_yon', 'tur': 'git_yon', 'yon': 'geri', 'zincir': True}
            sabit = {p - 1: baglam, p: hedef}
            if n >= 4 and u.rng.random() < 0.35:  # ikinci bir baglam + yonsuz cift
                q = p + 2 if p + 2 < n else (p - 2 if p - 2 >= 1 else None)
                if q is not None and q - 1 not in sabit and q not in sabit:
                    sabit[q - 1] = dict(agirlikli(u.rng, sablonlar.BAGLAM_KISITLARI), zincir=True)
                    sabit[q - 1]['tur'] = sabit[q - 1]['komut']
                    if sabit[q - 1].get('dunya'):
                        sabit[q - 1]['yon'] = u.rng.choice(['kuzey', 'guney', 'dogu', 'bati'])
                    sabit[q] = dict(hedef, tur='git_yon')
            kisitlar = u.akis_kisitlari(n, sabit)
        o = u.zincir(kisitlar, 'zincir_kritik')
        if o:
            ornekler.append(o)
    return ornekler


def genel_zincirler(u, adet):
    ornekler = []
    for _ in range(adet):
        o = u.zincir(u.akis_kisitlari(agirlikli(u.rng, ADIM_SAYISI)), 'zincir_genel')
        if o:
            ornekler.append(o)
    return ornekler


def harita_zincirleri(u, adet):
    """yere_git ya da yakin_yere_git iceren 2-4 adim; ozel adla tur ayni zincirde de gecer"""
    ornekler = []
    for _ in range(adet):
        n = agirlikli(u.rng, [(2, 40), (3, 35), (4, 25)])
        tur = 'yere_git' if u.rng.random() < 0.75 else 'yakin_yere_git'
        poz = u.rng.randrange(n) if u.rng.random() < 0.6 else (1 if n > 1 else 0)
        sabit = {poz: {'komut': tur, 'tur': tur, 'zincir': True}}
        o = u.zincir(u.akis_kisitlari(n, sabit), 'zincir_harita')
        if o:
            ornekler.append(o)
    return ornekler


# 4. gurultu
def gurultulu_kopyalar(rng, ornekler, oran):
    kopyalar = []
    for o in ornekler:
        if rng.random() >= oran:
            continue
        cumle, adimlar, uygulanan = gurultu.gurultu_ekle(rng, o['cumle'], o['adimlar'])
        if uygulanan and cumle != o['cumle']:
            kopyalar.append({**o, 'cumle': cumle, 'adimlar': adimlar, 'gurultu': '+'.join(uygulanan)})
    return kopyalar


# 5. negatifler
def negatif_havuzu(rng):
    sabit = bol(rng, negatifler.hepsi(), 0.1, 0.12)
    bozuk = bol(rng, list(enumerate(negatifler.BOZUK_ADIMLAR)), 0.12, 0.15)
    return sabit, bozuk


def negatif_ornekler(u, sabit, bozuk, adet):
    ornekler = []
    n_sabit = int(adet * 0.6)
    for i in range(n_sabit):
        cumle, grup = sabit[i % len(sabit)]
        if i >= len(sabit):
            cumle = gurultu.dolgu(u.rng, cumle) if u.rng.random() < 0.6 else \
                gurultu.gurultu_ekle(u.rng, cumle, [{'komut': 'bilinmiyor'}])[0]
        ornekler.append({'cumle': cumle, 'adimlar': [{'komut': 'bilinmiyor'}], 'kaynak': f'negatif:{grup}',
                         'sablon': f'negatif6:{grup}'})
    for _ in range(adet - n_sabit):  # tek adimi bozuk zincir -> butun cumle bilinmiyor
        n = agirlikli(u.rng, [(2, 50), (3, 35), (4, 15)])
        o = u.zincir(u.akis_kisitlari(n), 'negatif:bozuk_zincir')
        if not o:
            continue
        i, kotu = u.rng.choice(bozuk)
        parcalar = o['cumle'].split(' sonra ')
        if len(parcalar) > 1 and u.rng.random() < 0.5:
            parcalar.insert(u.rng.randint(1, len(parcalar)), kotu)
            cumle = ' sonra '.join(parcalar)
        else:
            baglac = u.rng.choice(['sonra', 've', 'ardından', 'ondan sonra'])
            cumle = f'{kotu} {baglac} {o["cumle"]}' if u.rng.random() < 0.4 else f'{o["cumle"]} {baglac} {kotu}'
        ornekler.append({'cumle': cumle, 'adimlar': [{'komut': 'bilinmiyor'}], 'kaynak': 'negatif:bozuk_zincir',
                         'sablon': f'negatif6_bozuk:{i}'})
    return ornekler


# 7. temizle
def temizle(ornekler, yasakli, gorulen, sayac):
    temiz, bu_bolum = [], set()
    for o in ornekler:
        norm = o.get('norm') or normalize(o['cumle'])
        neden = sorun(norm, o['adimlar']) if norm else 'bos'
        if neden is None and norm in yasakli:
            neden = 'elle yazilmis test setinde var'
        if neden is None and norm in gorulen:
            neden = 'baska bolumde var'
        if neden is None and norm in bu_bolum:
            neden = 'tekrar'
        if neden:
            sayac[f"{o.get('faz', 'faz6')}: {neden.split(':')[0]}"] += 1
            continue
        bu_bolum.add(norm)
        temiz.append({**o, 'norm': norm})
    return temiz


def kategori(o):
    if o['adimlar'][0]['komut'] == 'bilinmiyor':
        return 'negatif'
    return o['kaynak']


def satir(o):
    meta = dict(ham=o['cumle'], kaynak=o['kaynak'], sablon=o['sablon'], gurultu=o.get('gurultu', ''),
                komutlar=[a['komut'] for a in o['adimlar']], faz=o.get('faz', 'faz6'),
                kategori=o.get('kategori') or kategori(o), adim_sayisi=len(o['adimlar']))
    if o.get('faz') == 'faz5':
        meta['faz5_duzeltme'] = o.get('faz5_duzeltme', [])
    return sohbet_ornegi(o['norm'], o['adimlar'], **meta)


def uret(tohum=42, olcek=1.0, gurultu_orani=0.3, negatif_orani=0.135):
    """{bolum: [satir]}, rapor bilgisi"""
    rng = random.Random(tohum)
    havuz = sablon_havuzu(rng)
    harita = harita_havuzu(rng)
    neg_sabit, neg_bozuk = negatif_havuzu(rng)
    faz5, atilan, duzeltilen = faz5_temizle.temizle()
    yasakli = el_yazisi_cumleler()
    gorulen, bolumler = set(), {}
    for b in ('test', 'val', 'train'):  # once test: ayni cumle train'de cikarsa train'den atilir
        u = Uretici(rng, b, havuz, harita)
        carpan = OLCEK[b] * olcek
        yeni = []
        for kat, hedef in HEDEF.items():
            adet = max(3, int(hedef * carpan))
            if kat.startswith('tek_'):
                yeni += tek_adimlar(u, kat, adet)
            elif kat == 'zincir_kritik':
                yeni += kritik_zincirler(u, adet)
            elif kat == 'zincir_genel':
                yeni += genel_zincirler(u, adet)
            else:
                yeni += harita_zincirleri(u, adet)
        yeni += gurultulu_kopyalar(rng, yeni, gurultu_orani)
        n_neg = int(len(yeni) * negatif_orani / (1 - negatif_orani))
        yeni += negatif_ornekler(u, neg_sabit[b], neg_bozuk[b], n_neg)
        temiz = temizle(faz5[b] + yeni, yasakli, gorulen, atilan)
        gorulen |= {o['norm'] for o in temiz}
        rng.shuffle(temiz)
        bolumler[b] = temiz
    adlar = {b: sorted({a for a, _ in harita[0][b]}) for b in BOLUMLER}
    return bolumler, {'atilan': atilan, 'duzeltilen': duzeltilen, 'adlar': adlar, 'tohum': tohum, 'olcek': olcek}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--tohum', type=int, default=42)
    ap.add_argument('--olcek', type=float, default=1.0, help='HEDEF sayilarinin carpani (deneme icin 0.05)')
    ap.add_argument('--cikti', default=CIKTI)
    args = ap.parse_args(argv)
    bolumler, rapor = uret(args.tohum, args.olcek)
    for b in BOLUMLER:
        jsonl_yaz(os.path.join(args.cikti, f'{b}.jsonl'), [satir(o) for o in bolumler[b]])
    from .dogrula import denetle
    from .rapor import dagilim_yaz
    hatalar, sizinti = denetle(args.cikti)
    dagilim_yaz(os.path.join(args.cikti, 'dagilim.md'), bolumler, rapor, sizinti, args,
                os.path.relpath(args.cikti, KOK))
    print(' | '.join(f'{b}: {len(bolumler[b])}' for b in BOLUMLER))
    for h in hatalar[:20]:
        print('HATA', h)
    print('TÜM KONTROLLER GEÇTİ' if not hatalar else f'{len(hatalar)} hata')
    return 1 if hatalar else 0


if __name__ == '__main__':
    raise SystemExit(main())
