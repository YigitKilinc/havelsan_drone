"""metin normalizasyonu (gorev 2.1, MIMARI.txt 3.6)"""
import re
import unicodedata

# "on" (10) ile ayni yazilan zamir halleri: "ondan sonra" -> 10'dan sonra olmamali
ZAMIRLER = frozenset({'ona', 'ondan', 'onda', 'onu'})

BIRLER = {
    'sıfır': 0, 'bir': 1, 'iki': 2, 'üç': 3, 'dört': 4, 'beş': 5,
    'altı': 6, 'yedi': 7, 'sekiz': 8, 'dokuz': 9,
}
ONLAR = {
    'on': 10, 'yirmi': 20, 'otuz': 30, 'kırk': 40, 'elli': 50,
    'altmış': 60, 'yetmiş': 70, 'seksen': 80, 'doksan': 90,
}
CARPANLAR = {'yüz': 100, 'bin': 1000, 'milyon': 1000000}
SAYI_KELIMELERI = {**BIRLER, **ONLAR, **CARPANLAR}

# ek almis sayi kelimeleri icin unsuz yumusamasi: "dörde", "buçuğa"
YUMUSAMA = {'dörd': 'dört', 'buçuğ': 'buçuk'}
# yalnizca yon/yer ekleri: "yüze", "elliye", "ona", "bine", "yüzden"
EKLER = ('den', 'dan', 'ten', 'tan', 'ye', 'ya', 'de', 'da', 'te', 'ta', 'e', 'a')

# uzun secenekler once: yoksa "meter" kelimesinde "m" eslesir ve birim taninmaz
BIRIM_DESENI = re.compile(r"^(metre|meter|metve|mete|metro?|mt|m)('?)(.*)$")
KM_DESENI = re.compile(r"^(kilometre|km)('?)(.*)$")
DERECE_DESENI = re.compile(r"^(derece|°)('?)(.*)$")
# birim kelimesinin arkasina gelebilecek ekler ("metreye", "m'de", "metrelik")
BIRIM_EKLERI = {'', 'ye', 'ya', 'e', 'a', 'de', 'da', 'den', 'dan', 'lik', 'lık', 'yi', 'yı', 'si', 'sı'}
# "bir", "yarım" tek basina ancak arkasindan birim gelirse sayi sayilir ("bir şey" sayi degil)
_ZAMAN_DESENI = re.compile(r'^(saniye|sn|dakika|tur)\w*$')

_NOKTALAMA = re.compile(r"[^\w\s'.,°/-]")
_ONDALIK_VIRGUL = re.compile(r'(?<=\d),(?=\d)')
_RAKAM_BIRIM = re.compile(
    r"(?<=\d)((?:kilometre|metre|derece|santim|saniye|dakika)\w*|kmh|mps|mt|km|cm|dk|sn|m|°)(?=\s|'|$)")
# "-10 metre" -> "eksi 10"; "10-15" ve "10 - 15" araliktir, dokunulmaz
_EKSI_ISARETI = re.compile(r'(?:(?<=\s)|(?<=[(:=,])|^)[-−–](?=\d)')
# "1.500 metre" binlik ayracidir (1500); "1,500" ve "0.500" ondalik kalir
_BINLIK = re.compile(r"(?<![\d.,])([1-9]\d{0,2})\.(\d{3})(?=\s*(?:metre|meter|mt|m)(?:\w{0,3})\b(?!/))")
_APOSTROF = re.compile(r"[’‘`´]")


def tr_kucuk(metin):
    """turkce kurallarina uygun kucuk harf (ayrik yazilmis harfler once birlestirilir: I + U+0307 -> İ)"""
    metin = unicodedata.normalize('NFC', metin).replace('i\u0307', 'i')
    return metin.replace('I', 'ı').replace('İ', 'i').lower()


def _sayi_yaz(deger):
    if abs(deger - round(deger)) < 1e-9:
        return str(int(round(deger)))
    return f'{deger:g}'


_KALIN_UNLULER = frozenset('aıou')
_INCE_UNLULER = frozenset('eiöü')
# sayi gibi gorunen ama sayi olmayan ekli kelimeler: "yüzde 50" (yuzde = oran)
EKLI_SAYI_DEGIL = frozenset({'yüzde'})
# tek basina 'yüz' bu sozlerden once 'surat' anlamindadir, sayi degil: "yüz tanıma başlat" (100 tanıma degil)
YUZ_ISIM_DEVAMI = ('tanı', 'ifade', 'maske', 'hatla', 'bölge')


def _unlu_uyumu(kok, ek):
    """'bin'+'a' (bina) uyumsuz: ek unlusu kokun son unlusuyle ayni sinifta olmali"""
    kok_unlu = next((h for h in reversed(kok) if h in _KALIN_UNLULER or h in _INCE_UNLULER), None)
    ek_unlu = next((h for h in ek if h in _KALIN_UNLULER or h in _INCE_UNLULER), None)
    if kok_unlu is None or ek_unlu is None:
        return True
    return (kok_unlu in _KALIN_UNLULER) == (ek_unlu in _KALIN_UNLULER)


def _ekli_sayi(token):
    """'elliye' -> ('elli', 'ye'); ek yoksa ya da sayi degilse None"""
    if token in EKLI_SAYI_DEGIL:
        return None
    for ek in EKLER:
        if token.endswith(ek) and len(token) > len(ek):
            kok = token[:-len(ek)].rstrip("'")
            kok = YUMUSAMA.get(kok, kok)
            if (kok in SAYI_KELIMELERI or kok == 'buçuk') and _unlu_uyumu(kok, ek):
                return kok, ek
    return None


def _birim_mi(token):
    for desen in (BIRIM_DESENI, KM_DESENI, DERECE_DESENI):
        m = desen.match(token)
        if m and m.group(3) in BIRIM_EKLERI:
            return True
    return _ZAMAN_DESENI.match(token) is not None


def _sayi_mi(token):
    return token in SAYI_KELIMELERI


def _rakam_mi(token):
    return re.fullmatch(r'\d+(\.\d+)?', token) is not None


_KATLA = str.maketrans('çğıöşü', 'cgiosu')
_KATLI_SAYILAR = {k.translate(_KATLA): k for k in (*SAYI_KELIMELERI, 'buçuk')}
ONDALIK_AYRACLARI = frozenset({'virgül', 'virgul', 'nokta'})
_BAGLACLAR = frozenset({'ve', 'sonra', 'ardından', 'ardindan', 'arkasından', 'arkasindan', 'akabinde', 'önce', 'once'})
_BITISIK_BIRIM = re.compile(r"^(\D+?)((?:kilometre|santimetre|metre|santim|saniye|dakika|derece)\w*)$")


def katla(metin):
    """turkce harfleri ascii karsiligina indirir (uzunluk degismez)"""
    return metin.translate(_KATLA)


def _sayi_yazimi(token):
    """ascii yazilmis sayi kelimesinin dogrusu: 'dort' -> 'dört'; 'ön' ('on' degil) icin None"""
    dogru = _KATLI_SAYILAR.get(katla(token))
    if dogru is None:
        return None
    # eksik isaret kabul, fazla isaret degil; ı/i karisabilir
    uygun = all(h == d or h == katla(d) or {h, d} == {'ı', 'i'} for h, d in zip(token, dogru))
    return dogru if uygun else None


def _bitisik_sayi(token):
    """'yirmibeş' -> ['yirmi', 'beş'], 'onikiye' -> ['on', 'ikiye']; gecerli bir sayi degilse None"""
    kelimeler, kalan, top = [], token.replace("'", ''), _Toplayici()
    while kalan:
        for katli in _KATLI_SAYILAR:
            kelime = _sayi_yazimi(kalan[:len(katli)])
            if kelime and katla(kalan[:len(katli)]) == katli:
                break
        else:
            if len(kelimeler) >= 2 and kalan in EKLER and _unlu_uyumu(kelimeler[-1], kalan):
                kelimeler[-1] += kalan
                return kelimeler
            return None
        if top.buçuk or not top.sigar_mi(kelime):
            return None
        top.ekle(kelime)
        kelimeler.append(kelime)
        kalan = kalan[len(katli):]
    return kelimeler if len(kelimeler) >= 2 else None


def _uc_sayi_mi(token, oncekiler, sonraki, sonraki2):
    """'uc'/'uç': uc (3) mu, ucmak mi? birimden once ya da onluktan sonra sayidir"""
    onceki = oncekiler[-1] if oncekiler else ''
    if token == 'üc' or _olcu_birimi_mi(sonraki):
        return True
    if token == 'uç':
        return False
    if katla(sonraki) in ('yuz', 'bin', 'bucuk'):
        # "250 metre doğuya uc yüz otuz derece ..." : olcusu soylenmis yonun fiili
        return not any(_olcu_birimi_mi(t) for t in oncekiler[-3:])
    if sonraki in ONDALIK_AYRACLARI and _sayi_baslar(sonraki2):
        return True
    # "irtifayi yirmi uc yap" 23; "kuzeye yirmi uc", "... yirmi uc sonra dur" fiildir
    return (onceki in ONLAR or onceki in CARPANLAR) and bool(sonraki) and sonraki not in _BAGLACLAR


def yazim_duzelt(tokenler):
    """ascii ('yirmi bes'), bitisik ('yirmibeş', 'beşmetre') sayi yazimlarini tek bicime sokar"""
    cikti = []
    for i, tok in enumerate(tokenler):
        sonraki = tokenler[i + 1] if i + 1 < len(tokenler) else ''
        sonraki2 = tokenler[i + 2] if i + 2 < len(tokenler) else ''
        if tok in SAYI_KELIMELERI or tok == 'buçuk':
            cikti.append(tok)
            continue
        if katla(tok) == 'uc':
            cikti.append('üç' if _uc_sayi_mi(tok, cikti, sonraki, sonraki2) else tok)
            continue
        if tok == 'bi' and (sonraki in ('buçuk', 'bucuk') or BIRIM_DESENI.match(sonraki)):
            cikti.append('bir')
            continue
        if tok in ('negatif', 'minus') and _sayi_baslar(sonraki):
            cikti.append('eksi')
            continue
        dogru = _sayi_yazimi(tok)
        if dogru and 'ı' in tok and 'ı' not in dogru and \
                not (_olcu_birimi_mi(sonraki) or _sayi_yazimi(sonraki)):
            dogru = None  # "Iki" -> "ıki": yalniz olcu/sayi onunde duzeltilir ("ıki saat" egitimdeki gibi)
        if dogru:
            isim = dogru == 'yüz' and katla(sonraki).startswith(tuple(katla(d) for d in YUZ_ISIM_DEVAMI))
            cikti.append(tok if isim else dogru)
            continue
        ekli = _ascii_ekli_sayi(tok)
        if ekli:
            cikti.append(ekli)
            continue
        m = _BITISIK_BIRIM.match(tok)
        govde, birim = m.groups() if m else (tok, None)
        kelimeler = _bitisik_sayi(govde)
        if kelimeler is None and birim and _sayi_yazimi(govde):
            kelimeler = [_sayi_yazimi(govde)]
        if kelimeler:
            cikti += kelimeler + ([birim] if birim else [])
        else:
            cikti.append(tok)
    return cikti


def _ascii_ekli_sayi(token):
    """'dorde' -> 'dörde', 'altiya' -> 'altıya'; 'beste', 'yuzde' (oran) sayi degil"""
    if token in ('beste', 'yuzde'):
        return None
    for ek in EKLER:
        govde = token[:-len(ek)].rstrip("'") if token.endswith(ek) else ''
        if govde in SAYI_KELIMELERI:
            return None
        kok = _sayi_yazimi({'dord': 'dort', 'bucug': 'bucuk'}.get(govde, govde))
        if kok and _unlu_uyumu(kok, ek):
            return f"{kok}'{ek}"
    return None


class _Toplayici:
    """turkce sayi kelimelerini soldan saga toplar: 'bin iki yüz elli' -> 1250"""

    def __init__(self):
        self.toplam = 0
        self.grup = 0
        self.buçuk = False

    def sigar_mi(self, token):
        """'bir beş' 6 degil iki ayri sayidir: birler hanesi doluyken yeni birler/onlar gelmez"""
        if token in BIRLER:
            return self.grup % 10 == 0
        if token in ONLAR:
            return self.grup % 100 == 0
        return True

    def ekle(self, token):
        if _rakam_mi(token):
            self.grup += float(token)
        elif token in BIRLER or token in ONLAR:
            self.grup += SAYI_KELIMELERI[token]
        elif token == 'yüz':
            self.grup = (self.grup or 1) * 100
        elif token in ('bin', 'milyon'):
            self.toplam += (self.grup or 1) * CARPANLAR[token]
            self.grup = 0
        elif token == 'buçuk':
            self.buçuk = True

    def deger(self):
        return self.toplam + self.grup + (0.5 if self.buçuk else 0)


def _sayi_baslar(token):
    """token bir sayinin ilk parcasi olabilir mi"""
    return _sayi_mi(token) or _rakam_mi(token) or _sayi_yazimi(token) is not None or \
        (token not in ZAMIRLER and _ekli_sayi(token) is not None)


def _sayi_oku(tokenler, i):
    """i'den baslayan sayiyi okur: (deger, buçuk mu, ek, sonraki konum)"""
    top = _Toplayici()
    ek = ''
    n = len(tokenler)
    carpan = ''  # son okunan carpan: "2 bin 500", "5 yüz 50"
    while i < n:
        tok = tokenler[i]
        rakam = tok.isdigit() and int(tok) < CARPANLAR.get(carpan, 0) and tok[0] != '0'
        if (_sayi_mi(tok) and top.sigar_mi(tok) and not top.buçuk) or (tok == 'buçuk' and not top.buçuk) or \
                (_rakam_mi(tok) and top.deger() == 0 and i + 1 < n and
                 tokenler[i + 1] in (*CARPANLAR, 'buçuk')) or rakam:
            top.ekle(tok)
            carpan = tok if tok in ('yüz', 'bin') else ''
            i += 1
            continue
        parca = _ekli_sayi(tok)
        if parca and not top.buçuk and top.sigar_mi(parca[0]):
            top.ekle(parca[0])
            ek = parca[1]
            i += 1
        break
    return top.deger(), top.buçuk, ek, i


def _kesir_oku(tokenler, i):
    """ondalik ayracindan sonraki basamaklar: 'sıfır beş' -> '05', 'yirmi beş' -> '25', 'bir iki' -> '12'

    'virgül on iki buçuk' gibi anlamsiz kesirde None doner
    """
    basamaklar = ''
    n = len(tokenler)
    if tokenler[i].isdigit():
        return tokenler[i], '', i + 1
    while i < n and tokenler[i] in ('sıfır', '0'):
        basamaklar += '0'
        i += 1
    while i + 1 < n and tokenler[i] in BIRLER and (_ekli_sayi(tokenler[i + 1]) or (tokenler[i + 1],))[0] in BIRLER:
        basamaklar += str(BIRLER[tokenler[i]])  # basamak basamak okuma
        i += 1
    ek = ''
    if i < n and tokenler[i] not in ZAMIRLER and (_sayi_mi(tokenler[i]) or _ekli_sayi(tokenler[i])):
        deger, bucuk, ek, j = _sayi_oku(tokenler, i)
        if bucuk:
            return None, '', i
        basamaklar += str(int(deger))
        i = j
    elif i < n and basamaklar and tokenler[i].isdigit():  # "sıfır virgül sıfır 5"
        basamaklar += tokenler[i]
        i += 1
    return basamaklar, ek, i


def _sayilari_cevir(tokenler):
    cikti = []
    i = 0
    n = len(tokenler)
    while i < n:
        tok = tokenler[i]
        sonraki = tokenler[i + 1] if i + 1 < n else ''

        # sozlu ondalik: iki yani da sayi olan "virgül"/"nokta" ("bir nokta belirle" degil)
        if _sayi_mi(tok) or tok.isdigit():
            deger, bucuk, ek, j = (int(tok), False, '', i + 1) if tok.isdigit() and sonraki in ONDALIK_AYRACLARI \
                else _sayi_oku(tokenler, i)
            if j + 1 < n and not bucuk and not ek and tokenler[j] in ONDALIK_AYRACLARI and \
                    _sayi_baslar(tokenler[j + 1]) and '.' not in tokenler[j + 1]:
                kesir, ek, j = _kesir_oku(tokenler, j + 1)
                if kesir is not None:
                    kesir = kesir.rstrip('0')
                    cikti.append(str(int(deger)) + (f'.{kesir}' if kesir else '') + (f"'{ek}" if ek else ''))
                    i = j
                    continue

        # rakam + carpan: "5 yüz" -> 500, "3 buçuk" -> 3.5
        baslar = _sayi_mi(tok) or (_rakam_mi(tok) and (sonraki in CARPANLAR or
                                                       (sonraki == 'buçuk' and tok.isdigit())))
        ekli = None if baslar else _ekli_sayi(tok)
        if not baslar and not ekli:
            cikti.append(tok)
            i += 1
            continue
        if tok == 'yüzden' and cikti and cikti[-1] in ('o', 'bu', 'şu'):  # "bu yüzden": sebep
            cikti.append(tok)
            i += 1
            continue

        # tek basina "bir"/"on" gibi belirsiz kelimeler
        sonraki_kok = (_ekli_sayi(sonraki) or (sonraki,))[0]
        if tok == 'bir' and (sonraki_kok in BIRLER or sonraki_kok in ONLAR or sonraki_kok in ('yüz', 'bin')
                             or _rakam_mi(sonraki)):
            cikti.append(tok)
            i += 1
            continue
        if tok == 'bir' and not (_sayi_mi(sonraki) or sonraki == 'buçuk' or _ekli_sayi(sonraki)
                                 or _olcu_birimi_mi(sonraki) or _sure_saati_mi(tokenler, i + 1)):
            cikti.append(tok)
            i += 1
            continue
        if tok == 'yüz' and sonraki.startswith(YUZ_ISIM_DEVAMI) and not (cikti and _sayi_mi(cikti[-1])):
            cikti.append(tok)  # "yüz tanıma" (surat), "beş yüz" ise yukarida rakamla birlesir
            i += 1
            continue
        if ekli and tok in ZAMIRLER:  # "ona git", "ondan sonra" (zamir) sayi degil
            cikti.append(tok)
            i += 1
            continue

        deger, _, ek, i = _sayi_oku(tokenler, i)
        cikti.append(_sayi_yaz(deger) + (f"'{ek}" if ek else ''))
    return cikti


_TUR_ACILARI = {'ceyrek': '90', 'yarim': '180', 'tam': '360'}
_DONUS = ('dön', 'don', 'çevir', 'cevir', 'çevril', 'cevril', 'sağa', 'saga', 'sola', 'kendi')


def _donus_turu_mu(tokenler):
    """'tur' kendi ekseninde donus mu: "kulenin etrafında tam tur at" degil"""
    if any(katla(t).startswith(('etraf', 'cevresin')) for t in tokenler) and 'kendi' not in tokenler:
        return False
    return any(t.startswith(_DONUS) for t in tokenler) or tokenler[-1] == 'at'


def _yarim(tokenler):
    """'yarım metre' -> '0.5 metre', 'üç çeyrek metre' -> '0.75 metre', 'yarım tur dön' -> '180 derece dön'"""
    cikti = []
    i = 0
    n = len(tokenler)
    while i < n:
        tok = tokenler[i]
        sonraki = tokenler[i + 1] if i + 1 < n else ''
        sonraki2 = tokenler[i + 2] if i + 2 < n else ''
        kok = katla(tok)
        onceki = cikti[-1] if cikti else ''
        aci = _TUR_ACILARI.get(kok)
        if tok == 'bir' and sonraki == 'tur' and sonraki2.startswith(('dön', 'don')):
            aci = '360'
        sayi_once = onceki in BIRLER and onceki != 'bir' or onceki.isdigit()
        if aci and sonraki == 'tur' and not sayi_once and _donus_turu_mu(tokenler):
            cikti += [aci, 'derece']
            i += 2
            continue
        if kok == 'yarim' and (_olcu_birimi_mi(sonraki) or _sure_saati_mi(tokenler, i + 1)):
            cikti.append('0.5')
        elif kok == 'ceyrek' and sonraki != 'tur' and _olcu_birimi_mi(sonraki):
            kat = BIRLER.get(onceki, int(onceki) if onceki.isdigit() else 0)
            if kat:
                cikti.pop()
            cikti.append(_sayi_yaz((kat or 1) * 0.25))
        else:
            cikti.append(tok)
        i += 1
    return cikti


CM_DESENI = re.compile(r"^(santimetre|santim|santım|santi|cm)('?)(.*)$")
# santim eki -> metre eki: "santime" -> "m'ye"
_CM_EKLERI = {'': '', 'e': 'ye', 'ye': 'ye', 'de': 'de', 'den': 'den', 'lik': 'lik', 'i': 'yi', 'yi': 'yi',
              'yle': 'yle', 'le': 'yle'}
DAKIKA_DESENI = re.compile(r"^(dakika|dk)('?)(.*)$")
_DAKIKA_EKLERI = {'': '', 'lik': 'lik', 'ligina': 'liğine', 'ligine': 'liğine', 'da': 'de', 'dan': 'den', 'ya': 'ye',
                  'yi': 'yi', 'yla': 'yle', 'dir': 'dir'}
_HIZ_EKLERI = ('yle', 'le', 'lik', 'lık')
_SURE_DEVAMI = ('bekle', 'boyunca', 'havada', 'asılı', 'kal', 'süreyle', 'dur')
# "masa 165 santim": esya olcusu, komut degil (egitimdeki negatifler aynen kalir)
_OLCULEN_ESYA = frozenset({'masa', 'masanın', 'dolap', 'kapı', 'kutu', 'sandalye'})


def _olcu_birimi_mi(token):
    """uzunluk, sure, aci birimi mi (cekim ekleriyle)"""
    m = CM_DESENI.match(token)
    if m and m.group(3) in _CM_EKLERI:
        return True
    m = DAKIKA_DESENI.match(token)
    if m and katla(m.group(3)) in _DAKIKA_EKLERI:
        return True
    m = BIRIM_DESENI.match(token) or KM_DESENI.match(token)
    return _birim_mi(token) or bool(m and m.group(3) in _HIZ_EKLERI)


def _sure_saati_mi(tokenler, i):
    """'bir saat havada kal' suredir; 'iki saat sonra' degil"""
    return i + 1 < len(tokenler) and tokenler[i] == 'saat' and tokenler[i + 1].startswith(_SURE_DEVAMI)


def _yalin_birim(token, desen):
    m = desen.match(token)
    return bool(m and not m.group(3))


def _birlesir(cikti, desen):
    """cikti '... 30 metre [ve] 50' ile bitiyorsa ilk sayinin konumu; degilse None"""
    k = len(cikti) - 4 if len(cikti) >= 4 and cikti[-2] == 've' else len(cikti) - 3
    if k >= 0 and cikti[k].isdigit() and _yalin_birim(cikti[k + 1], desen):
        return k
    return None


def olculeri_birlestir(tokenler):
    """santim -> metre, dakika -> saniye; '30 metre 50 santim', '1 km 200 metre', '1 dakika 15 saniye' tek olcu"""
    t = []
    for tok in tokenler:  # "kilo metre", "santi metre" ayrik yazimi
        if t and t[-1] in ('kilo', 'santi') and tok.startswith('metre') and len(t) > 1 and _rakam_mi(t[-2]):
            t[-1] += tok
        else:
            t.append(tok)
    cikti = []
    n = len(t)
    for i, tok in enumerate(t):
        if not (cikti and _rakam_mi(cikti[-1])):
            cikti.append(tok)
            continue
        deger = float(cikti[-1])
        sonraki = t[i + 1] if i + 1 < n else ''

        m = CM_DESENI.match(tok)
        if m and m.group(3) in _CM_EKLERI and not (len(cikti) > 1 and cikti[-2] in _OLCULEN_ESYA):
            ek = _CM_EKLERI[m.group(3)]
            k = _birlesir(cikti, BIRIM_DESENI) if deger < 100 else None
            if k is not None:
                deger += float(cikti[k]) * 100
                del cikti[k + 1:]
            elif len(cikti) > 1 and cikti[-2].isdigit():  # "yirmi otuz santim": ikisi de santim
                cikti[-2] = _sayi_yaz(int(cikti[-2]) / 100)
            cikti[-1] = _sayi_yaz(round(deger / 100, 4))
            cikti.append("metre'" + ek if ek else 'metre')
            continue

        m = BIRIM_DESENI.match(tok)
        if m and (m.group(3) in BIRIM_EKLERI or m.group(3) in _HIZ_EKLERI) and deger < 1000:
            k = _birlesir(cikti, KM_DESENI)
            hiz = sonraki in ('s', 'sn', 'bölü', 'bolu') or sonraki.startswith(('saniye', 'hız', 'hiz'))
            if k is not None and not hiz and not (k and cikti[k - 1] == 'saatte'):
                cikti[k] = _sayi_yaz(float(cikti[k]) * 1000 + deger)
                del cikti[k + 1:]
                cikti.append(tok)
                continue

        if _sure_saati_mi(t, i):
            cikti[-1] = _yuvarla(deger * 3600)
            cikti.append('saniye')
            continue

        if _SANIYE_DESENI.match(tok):
            k = _birlesir(cikti, DAKIKA_DESENI)
            if k is not None:
                cikti[k] = _yuvarla(float(cikti[k]) * 60 + deger)
                del cikti[k + 1:]
        cikti.append(tok)

    for i in range(1, len(cikti)):
        m = DAKIKA_DESENI.match(cikti[i])
        if m and _rakam_mi(cikti[i - 1]) and katla(m.group(3)) in _DAKIKA_EKLERI:
            cikti[i - 1] = _yuvarla(float(cikti[i - 1]) * 60)
            if i > 1 and cikti[i - 2].isdigit():  # "beş on dakika": ikisi de dakika
                cikti[i - 2] = _yuvarla(int(cikti[i - 2]) * 60)
            cikti[i] = 'saniye' + _DAKIKA_EKLERI[katla(m.group(3))]
    return cikti


_SANIYE_DESENI = re.compile(r'^(saniye\w*|sn|sny)$')
_HIZ_BOLENI = {'saniyede': 1, 'dakikada': 60, 'saatte': 3.6}


def hizlari_cevir(tokenler):
    """'saniyede 6 metreyle' -> '6 m s hızla'; egitimde gorulen 'saniyede 6 m hızla / olarak / m'ye' aynen kalir"""
    cikti = []
    i = 0
    n = len(tokenler)
    while i < n:
        tok = tokenler[i]
        t1, t2, t3 = (tokenler[i + 1:i + 4] + ['', '', ''])[:3]
        onceki = cikti[-1] if cikti else ''
        desen = KM_DESENI if tok == 'saatte' else BIRIM_DESENI
        m = desen.match(t2)
        if tok in _HIZ_BOLENI and not _rakam_mi(onceki) and _rakam_mi(t1) and m and \
                (m.group(3) in _HIZ_EKLERI or m.group(3) in BIRIM_EKLERI):
            ek = m.group(3)
            arac = ek in ('yle', 'le') or t3 == 'ile'
            hiz_kelimesi = t3.startswith(('hız', 'hiz'))
            hiz = [_yuvarla(float(t1) / _HIZ_BOLENI[tok]), 'm']
            if ek in ('ye', 'ya', 'e', 'a'):  # "hızını saatte 36 km'ye çıkar" -> "10 m saniyeye çıkar"
                hiz = None if tok == 'saniyede' else hiz + ['saniyeye']
            elif tok == 'saatte' and (not ek or (ek == 'yle' and t3 == 'git')):
                hiz = None  # yalin km: _zaman_ve_hizi_cevir; "saatte 36 kilometreyle git" egitimdeki gibi kalir
            elif arac or ek in ('lik', 'lık'):
                hiz += ['s'] + ([] if hiz_kelimesi else ['hızla'])
            elif ek or (tok == 'saniyede' and (hiz_kelimesi or t3 == 'olarak')):
                hiz = None
            else:
                hiz_var = hiz_kelimesi or any(x.startswith(('hız', 'hiz')) for x in cikti) or not t3
                hiz += ['s'] + ([] if hiz_var else ['hızla'])
            if hiz:
                cikti += hiz
                i += 4 if t3 == 'ile' else 3
                continue
        # "36 km hızla" saatlik hizdir; "2 km" mesafe kalir
        if _rakam_mi(tok) and onceki != 'saatte' and _yalin_birim(t1, KM_DESENI) and \
                t2.startswith(('hızla', 'hizla', 'hızında', 'hizinda', 'hızıyla', 'hiziyla')):
            cikti += [_yuvarla(float(tok) / 3.6), 'm', 's']
            i += 2
            continue
        if _rakam_mi(tok) and t1 in ('mps', 'kmh'):
            cikti += [tok, 'm', 's'] if t1 == 'mps' else [_yuvarla(float(tok) / 3.6), 'm', 's']
            i += 2
            continue
        cikti.append(tok)
        i += 1
    return cikti


def metni_hazirla(metin):
    """kelimelere bolmeden onceki ortak adim: eksi isareti, binlik ayraci, rakama bitisik birim"""
    s = _APOSTROF.sub("'", metin)
    s = _EKSI_ISARETI.sub(' eksi ', s)
    s = _BINLIK.sub(r'\1\2', s)
    s = _ONDALIK_VIRGUL.sub('.', s)
    return _RAKAM_BIRIM.sub(r' \1', s)


def sayi_ve_olculer(tokenler):
    """iki normalizasyonun (egitim/llm ve hizli yol) ortak sayi + olcu adimi"""
    tokenler = _sayilari_cevir(_yarim(tokenler))
    return hizlari_cevir(olculeri_birlestir(tokenler))


def _birimleri_cevir(tokenler):
    cikti = []
    for tok in tokenler:
        onceki = cikti[-1] if cikti else ''
        sayi_once = _rakam_mi(onceki)

        m = KM_DESENI.match(tok)
        if m and m.group(3) in BIRIM_EKLERI:
            ek = m.group(3)
            if sayi_once:
                cikti[-1] = _sayi_yaz(float(onceki) * 1000)
                cikti.append("m'" + ek if ek else 'm')
            else:
                cikti.append('km')
            continue

        m = BIRIM_DESENI.match(tok)
        # "m" tek harfi ve "metro" yalnizca bir sayinin arkasindaysa birimdir
        if m and m.group(3) in BIRIM_EKLERI and (sayi_once or m.group(1) in ('metre', 'meter')):
            ek = m.group(3)
            cikti.append("m'" + ek if ek else 'm')
            continue

        m = DERECE_DESENI.match(tok)
        if m and m.group(3) in BIRIM_EKLERI:
            cikti.append('°')
            continue

        if tok == 'sn':
            cikti.append('saniye')
            continue
        cikti.append(tok)
    return cikti


def _yuvarla(deger):
    return _sayi_yaz(round(deger, 2))


SAAT_KELIMELERI = ('saat', 'saatte', 'saate', 'h', 'sa')


def _zaman_ve_hizi_cevir(tokenler):
    """Carpma/bolme llm'e birakilmaz: km/saat -> m/s (dakika -> saniye: olculeri_birlestir)"""
    t = [x for i, x in enumerate(tokenler)  # "m bölü saniye" -> "m saniye"
         if not (x == 'bölü' and 0 < i < len(tokenler) - 1 and tokenler[i - 1] == 'm')]
    cikti = []
    i = 0
    while i < len(t):
        tok = t[i]
        sonraki = t[i + 1] if i + 1 < len(t) else ''
        sonraki2 = t[i + 2] if i + 2 < len(t) else ''
        if _rakam_mi(tok) and sonraki == 'm' and sonraki2 in SAAT_KELIMELERI and \
                not (sonraki2 == 'saatte' and i + 3 < len(t) and _rakam_mi(t[i + 3])):
            # "20 m saatte 30000 m" -> 20 m mesafe, hiz saatte 30 km (asagidaki dal)
            cikti += [_yuvarla(float(tok) / 3600), 'm', 's']  # 15000 m saat
            i += 3
        elif tok == 'saatte' and _rakam_mi(sonraki) and sonraki2 == 'm':
            cikti += [_yuvarla(float(sonraki) / 3600), 'm', 's']  # saatte 15000 m
            i += 3
        else:
            cikti.append(tok)
            i += 1
    return cikti


def normalize(metin):
    """ham metni normalize eder (bkz. modul aciklamasi)"""
    if not metin:
        return ''
    s = tr_kucuk(metin)
    s = metni_hazirla(s)
    s = _NOKTALAMA.sub(' ', s)
    s = _RAKAM_BIRIM.sub(r' \1', s)
    s = s.replace('°', ' ° ')
    # rakam arasindaki nokta disindaki noktalar, virguller ve tireler bosluk olur
    s = re.sub(r'(?<!\d)\.|\.(?!\d)', ' ', s)
    s = re.sub(r'[,/-]', ' ', s)
    tokenler = [t.strip("'") for t in s.split()]
    tokenler = [t for t in tokenler if t]
    tokenler = sayi_ve_olculer(yazim_duzelt(tokenler))
    tokenler = _birimleri_cevir(tokenler)
    tokenler = _zaman_ve_hizi_cevir(tokenler)
    return ' '.join(tokenler)
