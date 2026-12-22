"""Faz 6 sablon doldurucu: (sablon, kisit) -> (cumle, adim)

Faz 4'un doldur.py'si ile ayni bosluklari tanir (Faz 4 sablonlari da buradan doldurulur), ustune:
{dunya_e} {sagsol_den} {ssaniye} {sdakika} {hiz} {hiz_kmsaat}. Kisit ({'yon': 'geri'} gibi) verilirse
yon boslugu o yonle doldurulur; uymayan sablon uyar() ile onceden elenir.
"""
import re

from .. import parametreler as p

_BOSLUK = re.compile(r'\{(\w+)\}')
DUNYA = ('kuzey', 'guney', 'dogu', 'bati')
SAGSOL = ('sag', 'sol')
SAGSOL_DEN = {'sag': 'sağdan', 'sol': 'soldan'}
# yon boslugu -> o bosluga girebilecek yonler
YON_BOSLUKLARI = {
    'yon': tuple(p.YONLER), 'taraf': tuple(p.YONLER), 'dunya': DUNYA, 'dunya_e': DUNYA,
    'sagsol': SAGSOL, 'sagsol_ad': SAGSOL, 'sagsol_den': SAGSOL,
}
# yakin yer turleri: Faz 4'un yonelme hallerine ek gunluk soyleyisler
YERLER = {
    'hastane': ['hastaneye', 'hastaneye', 'devlet hastanesine', 'hastahaneye'],
    'eczane': ['eczaneye', 'eczaneye', 'nöbetçi eczaneye'],
    'benzinlik': ['benzinliğe', 'akaryakıt istasyonuna', 'benzin istasyonuna', 'petrol istasyonuna'],
    'polis': ['polis merkezine', 'karakola', 'polis karakoluna', 'emniyete'],
    'itfaiye': ['itfaiyeye', 'itfaiye istasyonuna', 'itfaiye merkezine'],
    'okul': ['okula', 'okula', 'ilkokula', 'liseye'],
    'park': ['parka', 'parka', 'oyun parkına'],
    'market': ['markete', 'markete', 'süpermarkete', 'bakkala'],
}


def yer(rng):
    tur = rng.choice(sorted(YERLER))
    return rng.choice(YERLER[tur]), tur


# etikette alan sirasi sabit (model hep ayni sirayi ogrensin); 'hiz' canli semadaki adim hizi
ALAN_SIRASI = ['komut', 'yon', 'metre', 'irtifa_m', 'derece', 'enlem', 'boylam', 'tur', 'ad', 'saniye', 'mps',
               'hiz']


def bosluklar(sablon):
    return _BOSLUK.findall(sablon)


def sema_sirasi(adim):
    return {k: adim[k] for k in ALAN_SIRASI if k in adim}


# parametreler (Faz 4'ten biraz daha genis: ondalik ve kucuk sayilar daha sik)
def metre(rng):
    if rng.random() < 0.08:
        deger = rng.choice([0.5, 1.5, 2.5, 3.5, 4.5, 7.5, 12.5, 17.5, 22.5, 2.25, 1.75])
        return p.sayi_bicimi(rng, deger, 0.35), deger
    return p.metre(rng)


def saniye(rng):
    if rng.random() < 0.08:
        deger = rng.choice([0.5, 1.5, 2.5, 3.5, 7.5])
        return p.sayi_bicimi(rng, deger, 0.4), deger
    return p.saniye(rng)


def ucus_saniye(rng):
    """sureli yon ucusu: 1-60 sn makul"""
    deger = p._sec(rng, [2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 45, 60], (1, 90))
    return p.sayi_bicimi(rng, deger), deger


def ucus_dakika(rng):
    deger = rng.choice([1, 2, 1.5, 0.5])
    return p.sayi_bicimi(rng, deger), deger * 60


def adim_hizi(rng):
    deger = p._sec(rng, [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 2.5, 1.5, 0.5], (1, 15))
    return p.sayi_bicimi(rng, deger, 0.4), deger


def adim_hizi_kmsaat(rng):
    deger = rng.choice([9, 18, 36, 54, 10, 20, 25, 30, 40, 45, 50, 60, 72])
    return p.sayi_bicimi(rng, deger, 0.35), round(deger / 3.6, 2)


def uyar(bosluk_adlari, sabit, kisit):
    """sablon kisita uyuyor mu? kisit: {'komut', 'yon'?, 'dunya'?, 'donus180'?}"""
    yon = kisit.get('yon')
    if kisit.get('dunya') and sabit.get('yon') is None:
        return any(b in ('dunya', 'dunya_e') for b in bosluk_adlari)
    if kisit.get('dunya'):
        return False
    if yon is None:
        return True
    if 'yon' in sabit:
        return sabit['yon'] == yon
    return any(yon in YON_BOSLUKLARI[b] for b in bosluk_adlari if b in YON_BOSLUKLARI)


def doldur(rng, sablon, komut, sabit=None, kisit=None):
    """(cumle, adim) dondurur; sabit alanlar etikete aynen girer"""
    sabit = dict(sabit or {})
    komut = sabit.pop('komut', komut)
    adim = {'komut': komut, **sabit}
    kisit = kisit or {}
    degerler = {}
    adlar = bosluklar(sablon)
    # yon: tek bir yon secilir, butun yon bosluklarina uygun bicimde yazilir
    yon_bosluklari = [b for b in adlar if b in YON_BOSLUKLARI]
    if yon_bosluklari and 'yon' not in sabit:
        adaylar = set(YON_BOSLUKLARI[yon_bosluklari[0]])
        for b in yon_bosluklari[1:]:
            adaylar &= set(YON_BOSLUKLARI[b])
        if kisit.get('yon'):
            adaylar &= {kisit['yon']}
        if kisit.get('dunya'):
            adaylar &= set(DUNYA)
        if not adaylar:
            raise ValueError(f'kisit {kisit} sablona uymuyor: {sablon}')
        adim['yon'] = rng.choice(sorted(adaylar))
    for ad in adlar:
        if ad == 'metre':
            degerler[ad], adim['metre'] = metre(rng)
        elif ad == 'irtifa':
            alan = 'irtifa_m' if komut in ('kalk', 'git_koordinat') else 'metre'
            degerler[ad], adim[alan] = p.irtifa(rng)
        elif ad == 'derece':
            degerler[ad], adim['derece'] = p.derece(rng)
        elif ad == 'saniye':
            degerler[ad], adim['saniye'] = saniye(rng)
        elif ad == 'dakika':
            degerler[ad], adim['saniye'] = p.dakika(rng)
        elif ad == 'ssaniye':
            degerler[ad], adim['saniye'] = ucus_saniye(rng)
        elif ad == 'sdakika':
            degerler[ad], adim['saniye'] = ucus_dakika(rng)
        elif ad == 'mps':
            degerler[ad], adim['mps'] = p.mps(rng)
        elif ad == 'kmsaat':
            degerler[ad], adim['mps'] = p.kmsaat(rng)
        elif ad == 'hiz':
            degerler[ad], adim['hiz'] = adim_hizi(rng)
        elif ad == 'hiz_kmsaat':
            degerler[ad], adim['hiz'] = adim_hizi_kmsaat(rng)
        elif ad in YON_BOSLUKLARI:
            yonelme, isim = p.YONLER[adim['yon']]
            degerler[ad] = {'yon': yonelme, 'taraf': isim, 'dunya': isim, 'dunya_e': yonelme, 'sagsol': yonelme,
                            'sagsol_ad': isim, 'sagsol_den': SAGSOL_DEN.get(adim['yon'], '')}[ad]
        elif ad == 'yer':
            degerler[ad], adim['tur'] = yer(rng)
        elif ad in ('enlem', 'boylam'):
            if 'enlem' not in adim:
                (degerler['enlem'], adim['enlem']), (degerler['boylam'], adim['boylam']) = p.koordinat(rng)
        else:
            raise ValueError(f'bilinmeyen bosluk {{{ad}}}: {sablon}')
    if komut == 'don' and 'derece' not in adim:
        adim['derece'] = 90  # derecesi soylenmeyen donus
    return sablon.format(**degerler), sema_sirasi(adim)
