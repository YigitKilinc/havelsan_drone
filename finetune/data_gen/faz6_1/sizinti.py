"""10 seviyeli sizinti denetimi ve bunun icin gereken maskeleme / gruplama yardimcilari

Seviyeler (bolumler arasi, train/val/test):
  1. ham          : modele giden normalize oncesi metin (meta.ham) ayni
  2. normalize    : modele giden metin (messages[1]) ayni
  3. maske        : sayi -> <N>, yer adi -> <YER> sonrasi ayni ("sağa 30 ° dön" ~ "sağa 45 ° dön")
  4. aile         : maske + yon -> <YON> + dolgu atilmis yuzey ailesi ayni ("sağa <N> ° dön" ~ "sola <N> ° dön");
                    ayrica sablon kimliklerinin ailesi (Faz 4/5/6 sablonlari) bolumler arasinda ortak mi
  5. parent_id    : bir satirin kaynagi (parent_id) baska bolumde
  6. kardes       : ayni parent_id'den turemis satirlar farkli bolumlerde
  7. yer adi      : bosluksuz/ASCII kanonik ad ve alt-ad kapsamasi (bilkent ~ bilkent şehir hastanesi)
  8. yakin kopya  : aile anahtari + baglac/dolgu/"önce" farklarindan arindirilmis anahtar ayni
  9. komut dizisi : test/val'deki komut dizisi train'de var mi (sizinti DEGIL, genelleme olcusu)
 10. el yazisi    : insan yazimi test cumleleri (recordings + metin_test_seti) ve evaluation_sets egitimde mi

Ayni JSON ciktisinin farkli bolumlerde bulunmasi sizinti degildir (etiket uzayi kucuk).
"""
import json
import re
from collections import Counter, defaultdict

from ..harita_sablonlari import kesmesiz
from ..stt_gurultusu import ASCII

BOLUMLER = ('train', 'val', 'test')
CIFTLER = (('train', 'val'), ('train', 'test'), ('val', 'test'))

_SAYI = re.compile(r'-?\d+(?:\.\d+)?')
_YON = re.compile(r"\b(?:(?:sag|sol|ileri|geri|kuzey|guney|dogu|bati|arka)\w*|on|one|onune|onunde|onden)\b")
# anlam tasimayan sozler: yakin kopya anahtarinda atilir
DOLGU = frozenset({'şey', 'eee', 'ee', 'ııı', 'ıı', 'hadi', 'haydi', 'drone', 'drona', 'tamam', 'şimdi', 'evet', 'peki',
                   'bak', 'acaba', 'yani', 'hani', 'lütfen', 'hemen', 'pekala', 'bakalım', 'artık', 'önce', 'bir',
                   'de', 'da', 'mı', 'mi', 'olur', 'mu', 'rica', 'etsem', 'haydı', 'sey', 'simdi', 'lutfen', 'bakalim'})
BAGLACLAR = frozenset({'sonra', 've', 'ardından', 'arkasından', 'sonrasında', 'akabinde', 'bitince', 'ondan',
                       'daha', 'bunun', 'en', 'son', 'olarak', 'ardindan', 'arkasindan', 'sonrasinda', 'sora',
                       'sogra', 'soğra', ','})


def katla(metin):
    """ASCII katlama (STT harf dusmesi ve yazim farklarina duyarsiz karsilastirma)"""
    return metin.translate(ASCII)


def kullanici(satir):
    return satir['messages'][1]['content']


def adimlar(satir):
    return json.loads(satir['messages'][2]['content'])['adimlar']


# --- yer adlari --------------------------------------------------------------------------------------
_IYELIK = re.compile(r'(?:sı|si|su|sü|ı|i|u|ü)$')


def yer_kanonik(ad):
    """'Anadolu Hisarı' ~ 'anadoluhisarı' ~ 'anadolu hisari': kucuk harf, ASCII, bosluk/kesme yok"""
    return re.sub(r"[\s'’.-]", '', katla(ad.lower()))


def _kelime_koku(k):
    k = katla(k)
    return _IYELIK.sub('', k) if len(k) > 4 else k


def _kelimeler(ad):
    return tuple(_kelime_koku(k) for k in re.findall(r'\w+', ad.lower()))


def _kapsar_mi(kisa, uzun):
    """kisa adin kelimeleri uzun adda ardisik geciyor mu (iyelik eki atilarak): kampüs ~ kuzey kampüsü"""
    n = len(kisa)
    return n > 0 and any(uzun[i:i + n] == kisa for i in range(len(uzun) - n + 1))


def yer_gruplari(adlar):
    """{ad: grup_kimligi}: kanonik esitlik ve alt-ad kapsamasiyla birlesim-bul (union-find)"""
    adlar = sorted(set(adlar))
    ata = {a: a for a in adlar}

    def bul(a):
        while ata[a] != a:
            ata[a] = ata[ata[a]]
            a = ata[a]
        return a

    def birles(a, b):
        ra, rb = bul(a), bul(b)
        if ra != rb:
            ata[max(ra, rb)] = min(ra, rb)

    kanonik = defaultdict(list)
    for a in adlar:
        kanonik[yer_kanonik(a)].append(a)
    for grup in kanonik.values():
        for a in grup[1:]:
            birles(grup[0], a)
    kelimeler = {a: _kelimeler(a) for a in adlar}
    # kisa ad uzun adin icinde geciyorsa ayni grup (tek kelimelik genel adlar da dahil: 'kampüs')
    sirali = sorted(adlar, key=lambda a: len(kelimeler[a]))
    for i, kisa in enumerate(sirali):
        for uzun in sirali[i + 1:]:
            if len(kelimeler[uzun]) > len(kelimeler[kisa]) and _kapsar_mi(kelimeler[kisa], kelimeler[uzun]):
                birles(kisa, uzun)
    return {a: bul(a) for a in adlar}


# --- maskeleme -----------------------------------------------------------------------------------
def _yer_maskele(metin, adimlar_):
    for a in adimlar_:
        if a.get('komut') != 'yere_git':
            continue
        ad = a['ad']
        bicimler = {ad, kesmesiz(ad), ad[:-1] + 'ğ', ad[:-1] + 'g', katla(ad)}
        for b in sorted(bicimler, key=len, reverse=True):
            if len(b) >= 2:
                metin = re.sub(r'(?<!\w)' + re.escape(b) + r"\S*", '<YER>', metin)
    return metin


def maske(norm, adimlar_=()):
    """seviye 3: sayi -> <N>, yer adi -> <YER>"""
    return _SAYI.sub('<N>', _yer_maskele(norm, adimlar_))


def aile(norm, adimlar_=()):
    """seviye 4: maske + ASCII + yon -> <YON> + dolgu atilmis"""
    m = _YON.sub('<YON>', katla(maske(norm, adimlar_)))
    return ' '.join(k for k in m.split() if katla(k) not in {katla(d) for d in DOLGU})


def yakin_kopya(norm, adimlar_=()):
    """seviye 8: aile + baglaclar atilmis + kelime cokluk kumesi (sira farki da yakin kopya sayilir degil;
    sira korunur, yalniz baglac/dolgu farklari yok sayilir)"""
    return ' '.join(k for k in aile(norm, adimlar_).split() if k not in {katla(b) for b in BAGLACLAR})


def komut_imzasi(adimlar_):
    """etiket imzasi: komut + yon + tur + alan adlari (sayi degerleri haric); celiskili etiket denetimi icin"""
    parcalar = []
    for a in adimlar_:
        alanlar = ','.join(sorted(k for k in a if k not in ('komut', 'yon', 'tur', 'ad')))
        parcalar.append(f"{a['komut']}:{a.get('yon', '')}:{a.get('tur', '')}:{alanlar}")
    return '|'.join(parcalar)


def komut_dizisi(adimlar_):
    return '>'.join(a['komut'] + (f".{a['yon']}" if 'yon' in a and a['komut'] == 'git_yon' else '')
                    for a in adimlar_)


# --- celiskili etiket --------------------------------------------------------------------------------
def celiskiler(satirlar, anahtar):
    """ayni anahtara farkli etiket imzasi verilen gruplar: {anahtar: Counter(imza)}"""
    gruplar = defaultdict(Counter)
    for s in satirlar:
        a = adimlar(s)
        gruplar[anahtar(kullanici(s), a)][komut_imzasi(a)] += 1
    return {k: v for k, v in gruplar.items() if len(v) > 1}


# --- 10 seviye ---------------------------------------------------------------------------------------
def _kesisim(kumeler):
    return {f'{a}∩{b}': len(kumeler[a] & kumeler[b]) for a, b in CIFTLER}


def sablon_aileleri(veri, aile_haritasi):
    """sablon kimligi -> aile; satirlarin sablon ailelerinin bolumler arasi kesisimi (negatifler haric)"""
    kumeler = {b: set() for b in BOLUMLER}
    for b in BOLUMLER:
        for s in veri[b]:
            for sid in s['meta'].get('sablon', '').split('+'):
                if sid in aile_haritasi:
                    kumeler[b].add(aile_haritasi[sid])
    return _kesisim(kumeler)


def rapor(veri, el_yazisi=(), eval_setleri=None, aile_haritasi=None):
    """{seviye: {cift: sayi}} ve ornekler; veri = {bolum: [satir]}"""
    sonuc, ornek = {}, {}

    def kume(f):
        return {b: {f(s) for s in veri[b]} for b in BOLUMLER}

    seviyeler = {
        '1_ham': lambda s: s['meta'].get('ham', kullanici(s)),
        '2_normalize': kullanici,
        '3_maske': lambda s: maske(kullanici(s), adimlar(s)),
        '4_aile': lambda s: aile(kullanici(s), adimlar(s)),
        '8_yakin_kopya': lambda s: yakin_kopya(kullanici(s), adimlar(s)),
    }
    for ad, f in seviyeler.items():
        k = kume(f)
        sonuc[ad] = _kesisim(k)
        ortak = k['train'] & (k['val'] | k['test'])
        ornek[ad] = sorted(ortak)[:5]
    if aile_haritasi:
        sonuc['4_sablon_ailesi'] = sablon_aileleri(veri, aile_haritasi)
    # 5 / 6: parent_id
    ebeveyn_bolum = {}
    for b in BOLUMLER:
        for s in veri[b]:
            ebeveyn_bolum.setdefault(s['meta'].get('id'), b)
    parent = {f'{b}': 0 for b in BOLUMLER}
    kardes = defaultdict(set)
    for b in BOLUMLER:
        for s in veri[b]:
            p = s['meta'].get('parent_id')
            if p:
                kardes[p].add(b)
                if ebeveyn_bolum.get(p, b) != b:
                    parent[b] += 1
    sonuc['5_parent_id'] = parent
    sonuc['6_kardes'] = {'farkli_bolumde_kardes_grubu': sum(1 for v in kardes.values() if len(v) > 1)}
    # 7: yer adlari (kanonik + alt-ad grubu)
    adlar = {b: {a['ad'] for s in veri[b] for a in adimlar(s) if a['komut'] == 'yere_git'} for b in BOLUMLER}
    gruplar = yer_gruplari(set().union(*adlar.values()))
    sonuc['7_yer_adi_kanonik'] = _kesisim({b: {yer_kanonik(a) for a in adlar[b]} for b in BOLUMLER})
    sonuc['7_yer_adi_grup'] = _kesisim({b: {gruplar[a] for a in adlar[b]} for b in BOLUMLER})
    ornek['7_yer_adi_grup'] = sorted({gruplar[a] for a in adlar['train']} & {gruplar[a] for a in adlar['test']})[:8]
    # 9: komut dizisi (genelleme olcusu)
    diziler = kume(lambda s: komut_dizisi(adimlar(s)))
    sonuc['9_komut_dizisi'] = {}
    for b in ('val', 'test'):
        cok = [s for s in veri[b] if len(adimlar(s)) > 1]
        gorulmemis = [s for s in cok if komut_dizisi(adimlar(s)) not in diziler['train']]
        sonuc['9_komut_dizisi'][b] = {
            'cok_adimli': len(cok), 'trainde_gorulmemis_dizi_satiri': len(gorulmemis),
            'gorulmemis_oran': round(len(gorulmemis) / max(1, len(cok)), 4),
            'benzersiz_dizi': len({komut_dizisi(adimlar(s)) for s in cok}),
            'trainde_olmayan_benzersiz_dizi': len({komut_dizisi(adimlar(s)) for s in gorulmemis})}
    # 10: el yazisi ve evaluation_sets
    el = set(el_yazisi)
    sonuc['10_el_yazisi'] = {b: len(kume(kullanici)[b] & el) for b in BOLUMLER}
    if eval_setleri:
        egitim = kume(kullanici)
        egitim_maske = kume(lambda s: maske(kullanici(s), adimlar(s)))
        sonuc['10_eval_setleri'] = {}
        for ad, satirlar in eval_setleri.items():
            satirlar = [s for s in satirlar if s['meta'].get('yol', 'llm') != 'acil']  # LLM'e gitmez
            n = {kullanici(s) for s in satirlar}
            # sayi degerini sinayan setlerde maskeli kalip egitimde olabilir (eval_setleri.YALNIZ_TAM_ESLESME)
            m = set() if ad == 'test_numeric' else {maske(kullanici(s), adimlar(s)) for s in satirlar}
            sonuc['10_eval_setleri'][ad] = {
                'train_val_normalize': len(n & (egitim['train'] | egitim['val'])),
                'train_val_maske': len(m & (egitim_maske['train'] | egitim_maske['val']))}
    return sonuc, ornek


def sizinti_toplami(sonuc):
    """sifir olmasi gereken seviyelerin toplami (9 haric; 1_ham eski verilerde bilgi amacli)"""
    toplam = 0
    for ad, v in sonuc.items():
        if ad.startswith(('9_', '1_')):
            continue
        if ad == '10_eval_setleri':
            toplam += sum(x['train_val_normalize'] + x['train_val_maske'] for x in v.values())
        else:
            toplam += sum(v.values())
    return toplam
