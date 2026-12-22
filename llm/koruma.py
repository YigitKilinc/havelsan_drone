#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parser koruması: LLM çıktısı cümleyle AÇIKÇA çelişiyorsa bütün liste reddedilir.

İlke: cümlede kanıtı görülen çelişki reddedilir, belirsizlik reddedilmez.
Girdi eğitim normalizasyonundan geçmiş cümledir (command_parser.normalize); Türkçe harfler sadeleştirilerek
karşılaştırılır, böylece "yuksel" / "yüksel" aynı kanıttır. Giriş noktası: uydurma_komut(metin, adimlar).
"""
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

MAX_ADIM = 5  # llm/01 MAX_ADIM ile aynı (test_koruma denetler)

# sayısal olmayan / kısa komutlarda LLM'in alakasız sohbeti komuta çevirmesini önleyen kök desenleri
_KOMUT_KOK_RE: Dict[str, re.Pattern] = {
    "kalk": re.compile(r'\b(?:kalk\w*|havalan\w*|hava\w*|uç\w*|uc\w*|yerden\b)', re.I),
    "in": re.compile(r'\b(?:in\w*|aşağ\w*|asag\w*|yere\b|kon\w*|alçal\w*|alcal\w*|topra\w*|zemin\w*|land\w*|teker\b)', re.I),
    "eve_don": re.compile(r'\b(?:ev\w*|üs\w*|us\w*|başlang\w*|baslang\w*|kalkış\w*|kalkis\w*|geri\b|dön\w*|don\w*|rtl\b|ana\b|nokta\w*|merkez\w*|yuva\w*)', re.I),
    # "kıpırdama" / "kımıldama": eğitim verisinde 'dur' (yerinde tut) etiketli geçerli tutma ifadeleri
    "dur": re.compile(r'\b(?:dur\w*|bekle\w*|asılı\b|asili\b|hover\b|iptal\b|kes\w*|fren\w*|stop\b|sabit\w*|kal\w*|hareket\w*|'
                      r'kıpırda\w*|kipirda\w*|kımılda\w*|kimilda\w*|vazge\w*)', re.I),
    "don": re.compile(r'\b(?:dön\w*|don\w*|sağ\w*|sag\w*|sol\w*|çevir\w*|cevir\w*|bak\w*|derece\b|yönel\w*|yonel\w*|kuzey\w*|güney\w*|doğu\w*|batı\w*)|°', re.I),
}


def tr_kucuk(metin: str) -> str:
    return metin.replace("İ", "i").replace("I", "ı").lower()


_SADE_TABLO = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_SAYI_TOKEN_RE = re.compile(r"(-?\d+(?:\.\d+)?)(?:'(\w*))?")

# yön kökleri: ekleri açıkça yazılır ("soluklan" sol değil, "sağlık" sağ değil, "doğru" doğu değil)
_YON_RE = {
    "sag": re.compile(r"sag(?:a\w*|i|in\w*|im\w*|da|dan|daki)?"),
    "sol": re.compile(r"sol(?:a\w*|u|un\w*|um\w*|la|da|dan|daki)?"),
    "ileri": re.compile(r"ileri\w*|on(?:e|u|un\w*|um\w*|den|de)|duz|dumduz|dosdogru|karsi\w*"),
    "geri": re.compile(r"geri\w*|arka(?!sin)\w*"),
    "kuzey": re.compile(r"kuzey\w*"),
    "guney": re.compile(r"guney\w*"),
    "dogu": re.compile(r"dogu(?!r)\w*"),
    "bati": re.compile(r"bati?(?:y\w*|n\w*|da\w*)?"),
}
_YON_ADI = {"sag": "sağ", "sol": "sol", "ileri": "ileri", "geri": "geri",
            "kuzey": "kuzey", "guney": "güney", "dogu": "doğu", "bati": "batı"}
_YUKARI_RE = re.compile(r"yukse+l\w*|yukar\w*|tirman\w*|cik\w*|artir\w*|kazan\w*|ust\w*|ekle\w*|tepe\w*|kalk\w*|havalan\w*")
_ASAGI_RE = re.compile(r"alcal\w*|alcak\w*|asag\w*|dusur\w*|dus|azalt\w*|alt\w*|indir\w*|suzul\w*|dal|kaybet\w*")
_IRTIFA_RE = re.compile(r"irtifa\w*|yukse[kg]\w*|seviye\w*|sabit\w*")
_EV_RE = re.compile(r"eve|evine|usse|yuvana|baslangic\w*")
_BEKLE_RE = re.compile(r"bekle\w*|kal(?!k)\w*|mola|oyalan\w*|asili|aski\w*|havada|hover|dur|suzul\w*")
_HIZ_SOZU_RE = re.compile(r"hiz\w*|surat\w*|yavas\w*")

# açık eylem sözleri -> bu sözü karşılayabilecek komutlar
_GENEL_HAREKET = frozenset({"git_yon", "git_koordinat", "yakin_yere_git", "yere_git", "eve_don", "hiz_ayarla",
                            "yuksel", "alcal", "irtifaya_cik"})
_EYLEMLER = (
    ("kalk", re.compile(r"kalk(?!tig|tik)\w*|haval(?!i\b|ima)\w*"), frozenset({"kalk"})),
    ("in", re.compile(r"in(?:is|ise|isi|ip|er|iver|sin|sene|elim|erek|ebilir\w*)?|kon(?:up|uver|sun|sana)?"),
     frozenset({"in", "alcal", "irtifaya_cik"})),
    ("yuksel", re.compile(r"yukse+l(?!ti)\w*|tirman\w*"), frozenset({"yuksel", "irtifaya_cik", "kalk"})),
    ("alcal", re.compile(r"alcal\w*"), frozenset({"alcal", "irtifaya_cik", "in"})),
    ("don", re.compile(r"don(?:u|un\w*|us\w*|er|up|erek|sun|sen\w*|elim|ebilir\w*|dur\w*|uver\w*|n)?|cevir\w*|cevril\w*|kir(?:ip|ar|sana)?"),
     frozenset({"don", "eve_don", "yere_git", "git_yon"})),
    ("bekle", re.compile(r"bekle\w*|kal(?:ip|ir|sin|sana|iver\w*|arak)?|mola|oyalan\w*"), frozenset({"bekle", "dur", "irtifaya_cik"})),
    ("git", re.compile(r"git(?:sin|sen\w*|elim|tik|ti|ip|erek|mek|men\w*|ebilir\w*)?|gid(?:er|ip|elim|erek|iver\w*|ebilir\w*)?|"
                       r"uc(?:ar|up|arak|uver\w*|sun|san\w*|alim|abilir\w*)?|ilerl\w*|kay(?:ar|ip|arak|iver\w*|sana)?|"
                       r"gerile\w*|yanas\w*|sur(?:er|up|sene)?|gel(?:ir|ip|erek|sen\w*|iver\w*)?|cekil\w*|cik(?:ar|ip|arak|sana|alim|iver\w*)?"), _GENEL_HAREKET),
    ("degistir", re.compile(r"azalt\w*|artir\w*|dusur\w*|indir\w*|suzul\w*|kazan\w*"), _GENEL_HAREKET | {"bekle"}),
)
_FIIL = r"(?:kalk|havalan|in|kon|yuksel|tirman|alcal|don|cevir|git|uc|ilerle|kay|gel|cekil|cik|bekle|yap|gec)"
_OLUMSUZ_EK = r"m(?:[ae](?:d[ae]n|sin\w*|yin\w*|y[ae]l[iu]m|y[ae]sin\w*|y[ae]c[ae][gk]\w*|m[ae]l[iu]\w*|z\w*)?|[iu]yor\w*)"
_OLUMSUZ_RE = re.compile(f"({_FIIL}){_OLUMSUZ_EK}")
_MASTAR_RE = re.compile(f"({_FIIL})m[ae](?:k|n|ni|ne|niz\\w*|si|sine|sini|mi\\w*|miz\\w*)")  # "uçmanı istemiyorum"
_ISTEMEZ_RE = re.compile(r"\b(?:istemi\w*|isteme[dmz]\w*|gerek yok|yok|yasak)\b")
_SIFAT_FIIL_RE = re.compile(r"\w+[dt][iu]g\w*")  # "havalandığın yere": eylem değil, yer tarifi
_ES_ZAMAN_RE = re.compile(r"\b(?:ayni anda|es zamanli\w*)\b")
_VAZGECME_RE = re.compile(r"\b(?:hayir|pardon|yanlis|bosver|aman|(?<!gerek )(?<!sorun )(?<!acelesi )(?<!acelen )yok)\b")
_AYRAC_RE = re.compile(r"sonra\w*|sonu\w*|ve|ardindan|arkasindan|akabinde|pesinden|bitince|once|evvel|son|de|da")
_DUZELTME_RE = re.compile(r"\b(?:yok|hayir|pardon|yanlis|degil|aman|vazgec\w*|yerine|bosver|duzelt\w*|demek iste\w*|yani|aslinda)\b")
_TEKRAR_RE = re.compile(r"\b(?:ayni|o kadar|bu kadar|kere|kez|defa|tekrar\w*|yine|hepsi\w*|her)\b")
_ZIT_YON_RE = re.compile(r"\b(?:yukari asagi|asagi yukari|ileri geri|geri ileri|saga sola|sola saga)\b")
_TERS_DONUS_RE = re.compile(r"\b(?:arka\w*|geri\w*|ters\w*|u donus\w*|yarim tur)\b")

# sayıdan sonra gelen ama komutların hiçbir alanına karşılık olmayan birimler
_YABANCI_BIRIM_RE = re.compile(r"santim\w*|cm|mm|milim\w*|km|kilometre\w*|dk|dakika\w*|saat\w*|gun|hafta|kat|adim\w*|feet|fit|mil|"
                               r"ceyrek|kala|gece|bucuk|tane|yuzde")
_KEZ_RE = re.compile(r"kere|kez|defa")


@dataclass
class _Sayi:
    deger: float
    birim: str  # 'm' | 'saniye' | 'derece' | 'hiz' | 'tur' | 'kez' | 'yabanci' | '' (yazılmamış)
    sira: int
    ek: str = ""  # "m'ye" -> 'ye' (mutlak irtifa işareti)


@dataclass
class _Parca:
    """cümlenin tek eylemlik dilimi: bir eylem sözü ya da bağlaçla biter"""
    sozler: List[str]
    bas: int
    eylem: str = ""

    def yonler(self) -> set:
        return {y for y, r in _YON_RE.items() if any(r.fullmatch(s) for s in self.sozler)}

    def var(self, desen: re.Pattern) -> bool:
        return any(desen.fullmatch(s) for s in self.sozler)


@dataclass
class _Eylem:
    ad: str
    karsilayan: frozenset
    sira: int
    istege_bagli: bool = False  # "inmeden önce bekle": inmek söylenmiş ama emredilmemiş
    tarz: bool = False  # "alçalarak 99 m'ye gel": ayrı adım olmak zorunda değil


def _sade(metin: str) -> str:
    return tr_kucuk(metin).translate(_SADE_TABLO)


def _birim_bul(t: List[str], i: int) -> Tuple[str, str]:
    """t[i] sayısının (birimi, birim eki)"""
    s1, _, ek = (t[i + 1] if i + 1 < len(t) else "").partition("'")
    s2 = t[i + 2] if i + 2 < len(t) else ""
    onceki = t[i - 1] if i else ""
    if onceki == "yuzde" or (onceki == "saat" and s1 != "m"):
        return "yabanci", ""
    if s1.startswith("metre"):  # "6 metreyle"
        s1 = "m"
    if s1 == "m":
        if re.match(r"(?:s|sn|saniye\w*)(?:'|$)", s2):
            # "196 m saniyede 6 m hızla": 196 mesafedir, hız sonraki sayıdır
            hiz_sonra = s2 == "saniyede" and i + 3 < len(t) and _SAYI_TOKEN_RE.fullmatch(t[i + 3])
            return ("m", ek) if hiz_sonra else ("hiz", "")
        if onceki == "saniyede" and not (i > 1 and _SAYI_TOKEN_RE.fullmatch(t[i - 2])):
            return "hiz", ""
        return "m", ek
    if s1 == "sn" or s1.startswith("saniye"):
        return "saniye", ""
    if s1 == "°" or s1.startswith("derec"):
        return "derece", ""
    if s1 == "tur":
        return "tur", ""
    if _KEZ_RE.fullmatch(s1):
        return "kez", ""
    if _YABANCI_BIRIM_RE.fullmatch(s1) or (s1 and re.match(r"(?:m|saniye|°)(?:'|$)", s2)
                                           and not _SAYI_TOKEN_RE.fullmatch(s1)):  # "20 uc m": çevrilememiş sayı
        return "yabanci", ""
    return "", ""


class _Cumle:
    """cümledeki kanıtlar: sayılar, dilimler, açık eylem sözleri"""

    def __init__(self, metin: str, adimlar: List[Dict[str, Any]] = ()):
        t = _sade(metin).split()
        self.ham_sozler = [x for s in t for x in s.split("'")]
        for i, s in enumerate(t):  # "sola değil sağa", "10 m değil 15 m": reddedilen söz kanıt değildir
            if s == "degil" and i:
                t[i - 1] = "<degil>"
                if i > 1 and _SAYI_TOKEN_RE.fullmatch(t[i - 2]):
                    t[i - 2] = "<degil>"
        # yer adının içindeki sözler ("batı parkı", "15 temmuz") yön, sayı ya da eylem kanıtı değildir
        for a in adimlar:
            if a.get("komut") == "yere_git" and not re.match(r"\d+(?:\.\d+)? (?:m|saniye|°)", str(a.get("ad", ""))):
                self._yer_adini_ayir(t, _sade(str(a.get("ad", ""))).replace("'", " ").split())
        self.sozler = t
        self.metin = " ".join(t)
        self.sayilar: List[_Sayi] = []
        for i, s in enumerate(t):
            m = _SAYI_TOKEN_RE.fullmatch(s)
            if m:
                birim, ek = _birim_bul(t, i)
                self.sayilar.append(_Sayi(float(m.group(1)), birim, i, ek or m.group(2) or ""))
        self.duzeltme = bool(_DUZELTME_RE.search(self.metin))
        self._bol()

    @staticmethod
    def _yer_adini_ayir(t: List[str], ad: List[str]):
        n = len(ad)
        for i in range(len(t) - n + 1):
            if n and all(t[i + j].startswith(ad[j][:max(3, len(ad[j]) - 1)]) for j in range(n)):
                t[i:i + n] = ["<yer>"] * n
                return

    def _bol(self):
        self.parcalar: List[_Parca] = []
        self.eylemler: List[_Eylem] = []
        self.olumsuz: List[str] = []
        t, bas = self.sozler, 0

        def kapat(son: int, eylem: str = ""):
            nonlocal bas
            if son > bas:
                self.parcalar.append(_Parca(t[bas:son], bas, eylem))
            bas = son

        for i, s in enumerate(t):
            sonraki = t[i + 1] if i + 1 < len(t) else ""
            once = sonraki in ("once", "evvel")
            olumsuz = _OLUMSUZ_RE.fullmatch(s) if not re.match(r"yap|sures", sonraki) else None
            if olumsuz is None and _ISTEMEZ_RE.search(" ".join(t[i + 1:i + 4])):
                olumsuz = _MASTAR_RE.fullmatch(s)
            if olumsuz:
                fiil = olumsuz.group(1)
                if fiil in ("yap", "gec"):  # "kalkış yapma": asıl eylem önceki sözdür, geri alınır
                    if self.eylemler and self.eylemler[-1].sira == i - 1:
                        self.olumsuz.append(self.eylemler.pop().ad)
                    kapat(i + 1)
                    continue
                ad = next((e[0] for e in _EYLEMLER if e[1].fullmatch(fiil)), "")
                if ad and once:  # "eve dönmeden önce alçal": söylenen eylem sonraya kalır
                    e = next(e for e in _EYLEMLER if e[0] == ad)
                    self.eylemler.append(_Eylem(ad, e[2], i, True))
                elif ad:
                    self.olumsuz.append(ad)
                kapat(i + 1)
                continue
            e = next((e for e in _EYLEMLER if e[1].fullmatch(s)), None) if not _SIFAT_FIIL_RE.fullmatch(s) else None
            if e and not re.match(r"nokta|yer(?:i|ine|e)?$|pist|yaptig", sonraki if e[0] in ("kalk", "in") and s.endswith("is") else ""):
                # "aşağı in ve iniş yap" tek eylemdir: arada sayı ya da yön yoksa aynı eylem bir kez sayılır
                onceki = self.eylemler[-1] if self.eylemler else None
                ara = t[onceki.sira + 1:i] if onceki else []
                tarz = re.search(r"[ae]rak$|[ae]rek$", s) is not None  # "alçalarak 99 m'ye gel"
                if s.startswith("cik") and not any(_SAYI_TOKEN_RE.fullmatch(x) for x in t[bas:i]):
                    tarz = True  # "uzaya çıkalım", "yola çık": ölçüsüz çıkmak kendi başına adım değildir
                ayni_eylem = onceki and not onceki.istege_bagli and (
                    onceki.ad == e[0] and not any(r.fullmatch(x) for r in _YON_RE.values() for x in ara)
                    or (onceki.ad, e[0]) == ("don", "git") and any(_EV_RE.fullmatch(x) for x in ara))
                if not ayni_eylem or any(_SAYI_TOKEN_RE.fullmatch(x) or x == "<yer>" for x in ara):
                    self.eylemler.append(_Eylem(e[0], e[2], i, tarz=tarz))
                kapat(i + 1, e[0])
            elif s == "hareket":
                kapat(i + 1)
            elif _AYRAC_RE.fullmatch(s):
                kapat(i)
                bas = i + 1
        kapat(len(t))

    def parca_no(self, sira: int) -> int:
        return next(n for n, p in enumerate(self.parcalar) if p.bas <= sira < p.bas + len(p.sozler))

    def olculer(self, p: _Parca) -> List[_Sayi]:
        """dilimdeki hız dışı sayılar"""
        return [s for s in self.sayilar if p.bas <= s.sira < p.bas + len(p.sozler) and s.birim != "hiz"]


_ARTIS_RE = re.compile(r"ekle\w*|artir\w*|azalt\w*|dusur\w*|kazan\w*|kaybet\w*")
_GORELI_RE = re.compile(r"yukar\w*|yuksel(?!t)\w*|tirman\w*")
_ALAN_BIRIMI = {"metre": "m", "irtifa_m": "m", "saniye": "saniye", "derece": "derece", "mps": "hiz", "hiz": "hiz",
                "enlem": "", "boylam": ""}
_BIRIM_ADI = {"m": "metre", "saniye": "saniye", "derece": "derece", "hiz": "m/s hız"}
_KOMUT_ADI = {"kalk": "kalkış", "in": "iniş", "yuksel": "yükselme", "alcal": "alçalma", "irtifaya_cik": "irtifaya çıkma",
              "git_yon": "yönlü uçuş", "don": "dönüş", "bekle": "bekleme", "hiz_ayarla": "hız ayarı",
              "git_koordinat": "koordinata gitme", "yakin_yere_git": "en yakın yere gitme", "yere_git": "yere gitme",
              "eve_don": "eve dönüş", "dur": "durma"}


def _adim_sayilari(adim: Dict[str, Any]) -> List[Tuple[str, float]]:
    return [(a, float(adim[a])) for a in _ALAN_BIRIMI if a in adim]


def _birim_uyar(alan: str, deger: float, s: _Sayi, c: _Cumle) -> bool:
    beklenen = _ALAN_BIRIMI[alan]
    if s.birim == "tur":
        return alan == "derece" and abs(s.deger * 360 - deger) < 1e-2
    if abs(s.deger - deger) >= (1e-6 if alan in ("enlem", "boylam") else 0.011):
        return False
    if alan in ("enlem", "boylam"):
        return s.birim in ("", "derece")
    if beklenen == "hiz" and s.birim == "m":  # "hızını 5 m yap"
        return any(_HIZ_SOZU_RE.fullmatch(x) for x in c.sozler)
    return s.birim in ("", beklenen)


def _sayilari_eslestir(c: _Cumle, adimlar: List[Dict[str, Any]]) -> Tuple[Dict[Tuple[int, str], _Sayi], Optional[str]]:
    """her adım alanını cümledeki AYRI bir sayıya bağlar; bağlanamayan alan çelişkidir"""
    bagli: Dict[Tuple[int, str], _Sayi] = {}
    kalan = list(c.sayilar)
    for n, adim in enumerate(adimlar):
        for alan, deger in _adim_sayilari(adim):
            uyan = [s for s in kalan if _birim_uyar(alan, deger, s, c)]
            if alan == "derece" and deger in (90.0, 180.0):  # "sola dön ... sağa 90 ° dön": 90 ikinci dönüşündür
                uyan = [s for s in uyan if adim["yon"] in (_donus_yonleri(c.parcalar[c.parca_no(s.sira)]) or {adim["yon"]})]
            if uyan:
                bagli[n, alan] = uyan[0]
                kalan.remove(uyan[0])
                continue
            if alan == "derece" and deger in (90.0, 180.0, 360.0):
                continue  # derecesiz dönüş: _donus_celiskisi denetler
            ayni = [s for s in c.sayilar if abs(s.deger - deger) < 0.011]
            if any(_birim_uyar(alan, deger, s, c) for s in ayni):
                if _TEKRAR_RE.search(c.metin):  # "aynı miktarda geri gel", "3 kere 5 m git"
                    continue
                return bagli, f"{deger:g} sayısı cümlede geçtiğinden fazla adımda kullanıldı"
            if ayni:
                return bagli, f"cümledeki {deger:g} sayısı '{_BIRIM_ADI.get(_ALAN_BIRIMI[alan], alan)}' değil"
            return bagli, f"cümlede olmayan bir sayı üretildi ({adim['komut']}.{alan}={deger:g})"
    return bagli, None


def _kullanilmayan_sayi(c: _Cumle, adimlar: List[Dict[str, Any]], bagli: Dict[Tuple[int, str], _Sayi]) -> Optional[str]:
    """söylenen her sayı bir adımda karşılık bulmalı"""
    if c.duzeltme or c.olumsuz:  # "10 metre, yok 15 metre yüksel": eski sayı bilerek bırakılır
        return None
    kullanilan = [s.sira for s in bagli.values()]
    for s in c.sayilar:
        if s.sira in kullanilan:
            continue
        if s.birim == "kez" and s.deger >= 1 and len(adimlar) >= s.deger:
            continue
        if any(abs(d.deger - s.deger) < 1e-9 and abs(d.sira - s.sira) == 1 for d in c.sayilar):
            continue  # kekeleme: "10 10 m git"
        return f"cümledeki {s.deger:g} sayısı komuta aktarılamadı"
    return None


def _cok_adim(c: _Cumle) -> Optional[str]:
    """MAX_ADIM'den fazla açık eylem: model fazlasını sessizce atar"""
    n = len([e for e in c.eylemler if not (e.istege_bagli or e.tarz)])
    olcu = [s for s in c.sayilar if s.birim in ("m", "saniye", "derece")]
    if c.duzeltme or max(n, len(olcu)) <= MAX_ADIM:
        return None
    return f"tek cümlede en fazla {MAX_ADIM} adım verilebilir ({max(n, len(olcu))} adım sayıldı); komutu bölerek söyleyin"


def _eksik_eylem(c: _Cumle, adimlar: List[Dict[str, Any]]) -> Optional[str]:
    """cümledeki her açık eylem sözü, sırasıyla ayrı bir adımda karşılık bulmalı (atlanan adım, ters sıra)"""
    if c.duzeltme or any(a.get("komut") == "dur" for a in adimlar):
        return None
    eylemler = list(c.eylemler)
    for i in range(len(eylemler) - 1):  # "inmeden önce bekle": önce bekle, sonra in
        if eylemler[i].istege_bagli:
            eylemler[i], eylemler[i + 1] = eylemler[i + 1], eylemler[i]
            break
    son = -1
    for e in eylemler:
        if e.tarz:
            continue
        yer = next((n for n in range(son + 1, len(adimlar)) if adimlar[n]["komut"] in e.karsilayan), None)
        if yer is not None:
            son = yer
        elif not e.istege_bagli:
            return f"cümledeki '{c.sozler[e.sira]}' eylemi komuta aktarılamadı"
        elif any(a["komut"] in e.karsilayan for a in adimlar):
            return "adımların sırası cümledekiyle uyuşmuyor"
    return None


def _ters_sira(c: _Cumle, adimlar: List[Dict[str, Any]], bagli: Dict[Tuple[int, str], _Sayi]) -> Optional[str]:
    """ölçüler cümledeki sırayla kullanılmalı; "...-meden önce" ve düzeltme cümlesi hariç"""
    if c.duzeltme or any(e.istege_bagli for e in c.eylemler):
        return None
    sira = [s.sira for (n, alan), s in sorted(bagli.items(), key=lambda x: x[0][0])
            if alan in ("metre", "irtifa_m", "saniye") or alan == "derece" and s.deger not in (90, 180)]  # 90/180 söylenmemiş olabilir
    return "adımların sırası cümledekiyle uyuşmuyor" if sira != sorted(sira) else None


def _olumsuz_eylem(c: _Cumle, adimlar: List[Dict[str, Any]]) -> Optional[str]:
    """yalnız olumsuz söylenen eylem ("sağa dönmeden ilerle") adım olamaz"""
    olumlu = {k for e in c.eylemler for k in e.karsilayan}
    gidis = {"git_yon", "git_koordinat", "yakin_yere_git", "yere_git", "eve_don"}
    yasak = {"don": {"don", "eve_don"}, "git": gidis | {"yuksel", "alcal", "irtifaya_cik"}, "yuksel": {"yuksel", "irtifaya_cik"},
             "alcal": {"alcal", "irtifaya_cik"}}
    for ad in c.olumsuz:
        for a in adimlar:
            if a["komut"] in yasak.get(ad, {ad}) - olumlu:
                return f"cümlede yapılmaması istenen eylem üretildi ({_KOMUT_ADI[a['komut']]})"
    return None


def _duzeltilen_sayi(c: _Cumle, adimlar: List[Dict[str, Any]], bagli: Dict[Tuple[int, str], _Sayi]) -> Optional[str]:
    """"20 metre yüksel, hayır 30": düzeltmeden önce söylenen sayı kullanılamaz"""
    m = _VAZGECME_RE.search(c.metin)
    if m is None:
        return None
    sinir = len(c.metin[:m.start()].split())
    for s in bagli.values():
        if s.sira < sinir and any(x.sira > sinir for x in c.sayilar):
            return f"{s.deger:g} sayısı cümlede düzeltilmiş ama eski değer kullanıldı"
    return None


def _es_zamanli(c: _Cumle, adimlar: List[Dict[str, Any]]) -> Optional[str]:
    """adımlar sırayla yürür; "aynı anda" istenen iki eylem yapılamaz"""
    if len(adimlar) > 1 and _ES_ZAMAN_RE.search(c.metin):
        return "adımlar sırayla yürütülür; aynı anda iki eylem yapılamaz"
    return None


def _dikey_destek(p: _Parca, komut: str) -> int:
    yukari, asagi = p.var(_YUKARI_RE), p.var(_ASAGI_RE) or p.eylem == "in"
    irtifa = p.var(_IRTIFA_RE)
    if komut == "irtifaya_cik":
        if yukari or asagi or irtifa:
            return 1
    else:
        bu, ters = (yukari, asagi) if komut == "yuksel" else (asagi, yukari)
        if bu or ters:
            return 1 if bu else -1
        if irtifa:  # "15 m yükseklikten uç", "yerden 28 m yükseklikte ol" göreli hareket değildir
            return -1 if komut == "alcal" or p.eylem == "git" else 1
    return -1 if p.yonler() or p.eylem in ("git", "don", "bekle") else 0


def _yatay_destek(p: _Parca, yon: str, coklu: bool = False) -> int:
    """1: dilim bu yönü destekler, -1: çelişir, 0: yön söylemiyor"""
    yonler = p.yonler()
    if yon == "geri" and "gari" in p.sozler:  # STT: "gari doğru uç"
        return 1
    if yonler:
        if yon in yonler:
            # "10 m sola dön": sol dönüşündür, uçuşun değil
            donusun = p.eylem == "don" and yonler == {yon} and yon in ("sag", "sol", "geri") and not p.var(_EV_RE)
            return -1 if donusun and not coklu else 1
        return 1 if coklu and yon == "ileri" and p.eylem == "git" else -1
    if coklu and yon == "ileri" and p.eylem == "git":
        return 1
    if p.eylem in ("yuksel", "alcal", "bekle", "in", "kalk") or p.var(_YUKARI_RE) or p.var(_ASAGI_RE):
        return -1
    return 1 if yon == "ileri" else 0


def _celisen_yon(c: _Cumle, adimlar: List[Dict[str, Any]], bagli: Dict[Tuple[int, str], _Sayi]) -> Optional[str]:
    """adımın sayısının geçtiği dilimdeki yön/eylem, adımın yönü/eylemiyle uyuşmalı"""
    for n, adim in enumerate(adimlar):
        k = adim["komut"]
        s = bagli.get((n, "metre")) or bagli.get((n, "saniye")) or bagli.get((n, "irtifa_m"))
        if s is None or k not in ("git_yon", "yuksel", "alcal", "irtifaya_cik", "bekle", "kalk"):
            continue
        no = c.parca_no(s.sira)
        p = c.parcalar[no]
        # eylemi sayıdan önce söyleyen cümle: "geri git 52 m", "yüksel 10 m alçal 2 m"
        olcu = c.olculer(p)
        zit = _ZIT_YON_RE.search(" ".join(p.sozler))
        if zit and len(olcu) == 1 and p.eylem != "don":
            return f"'{zit.group()}' zıt yönler; hangisi istendiği belli değil"
        coklu = len(olcu) > 1 and olcu[0] is s  # "alçal 22 m güneye 63 m git": 22 önceki eylemindir
        ilk = c.parcalar[0]
        fiil_once = ilk.eylem not in ("", "kalk", "in") and not c.olculer(ilk)  # "yüksel 5 m alçal 2 m"
        komsu = [q for q in c.parcalar[max(0, no - 1):no] if coklu or fiil_once or not p.eylem or not c.olculer(q)]
        # sondaki yalın yön: "7 m git sola"
        komsu += [q for q in c.parcalar[no + 1:no + 2] if all(
            any(r.fullmatch(x) for r in _YON_RE.values()) or re.match(r"taraf|dogru|yon|lutfen", x) for x in q.sozler)]
        if k == "git_yon":
            destek = lambda q: _yatay_destek(q, adim["yon"], len(c.olculer(q)) > 1)
            ad = f"'{_YON_ADI[adim['yon']]}' yönü"
        elif k in ("yuksel", "alcal", "irtifaya_cik"):
            destek = lambda q: _dikey_destek(q, k)
            ad = _KOMUT_ADI[k]
        elif k == "bekle":
            destek = lambda q: 1 if q.var(_BEKLE_RE) else (-1 if q.yonler() or q.eylem in ("yuksel", "alcal", "don", "git") else 0)
            ad = "bekleme"
        else:
            # "kalk 15 m yukarı": 15 m kalkış irtifası değil, ayrı bir yükselmedir
            baska = p.eylem != "kalk" and not s.ek and len(olcu) == 1 and not p.var(_IRTIFA_RE)
            destek = lambda q: -1 if baska and (q.var(_GORELI_RE) or q.yonler()) else 1
            ad = "kalkış irtifası"
        kendi = destek(p)
        if kendi == 1 or (kendi == 0 and not (k == "git_yon" and adim["yon"] != "ileri")):
            continue
        if k != "kalk" and any(destek(q) == 1 and (q.eylem or q.yonler()) for q in komsu):
            continue
        return f"{s.deger:g} için {ad} üretildi ama cümle bunu söylemiyor"
    return None


def _hiz_kapsami(c: _Cumle, adimlar: List[Dict[str, Any]], bagli: Dict[Tuple[int, str], _Sayi]) -> Optional[str]:
    """'1 m/s hızla 7 m git' yalnız o adımın hızıdır; kalıcı hız ayarı değildir"""
    for n, adim in enumerate(adimlar):
        s = bagli.get((n, "mps")) or bagli.get((n, "hiz"))
        if adim["komut"] != "hiz_ayarla" or s is None:
            continue
        p = c.parcalar[c.parca_no(s.sira)]
        tek_hiz = sum(x.birim == "hiz" and p.bas <= x.sira < p.bas + len(p.sozler) for x in c.sayilar) == 1
        if tek_hiz and p.eylem in ("git", "yuksel", "alcal") and c.olculer(p) and any(re.fullmatch(r"hizla|ile|hizda", x) for x in p.sozler):
            return f"{s.deger:g} m/s yalnız bir adım için söylendi ama kalıcı hız ayarı olarak çözüldü"
    return None


def _goreli_mutlak(c: _Cumle, adimlar: List[Dict[str, Any]], bagli: Dict[Tuple[int, str], _Sayi]) -> Optional[str]:
    """'9 m tırman' göreli, '9 m'ye tırman' mutlaktır"""
    for n, adim in enumerate(adimlar):
        s = bagli.get((n, "metre"))
        if s is None or s.birim != "m":
            continue
        p = c.parcalar[c.parca_no(s.sira)]
        if adim["komut"] == "irtifaya_cik" and not s.ek and (
                (p.var(_YUKARI_RE) or p.var(_ASAGI_RE)) and len(c.olculer(p)) == 1 and not p.var(_IRTIFA_RE) or p.var(_ARTIS_RE)):
            return f"'{s.deger:g} m' göreli söylendi ama yerden irtifa olarak çözüldü"
        if adim["komut"] in ("yuksel", "alcal") and s.ek in ("ye", "e", "ya", "a"):
            return f"'{s.deger:g} m'ye' yerden irtifa söylendi ama göreli hareket olarak çözüldü"
    return None


def _donus_celiskisi(c: _Cumle, adimlar: List[Dict[str, Any]], bagli: Dict[Tuple[int, str], _Sayi]) -> Optional[str]:
    """dönüş yönü ve söylenmeyen derece (yalın 90, arkana/ters yöne 180)"""
    bos = [p for p in c.parcalar if (p.eylem == "don" or (not p.eylem and p.yonler()))
           and not any(s.birim == "derece" and p.bas <= s.sira < p.bas + len(p.sozler) for s in c.sayilar)]
    for n, adim in enumerate(adimlar):
        if adim["komut"] != "don":
            continue
        s = bagli.get((n, "derece"))
        if s is not None:
            no = c.parca_no(s.sira)
            adaylar = [c.parcalar[no]]
            if not _donus_yonleri(adaylar[0]):  # "dönsene sola 55 °"
                adaylar = [q for q in c.parcalar[max(0, no - 1):no + 2] if _donus_yonleri(q)] or adaylar
        else:
            adaylar = [p for p in bos if _donus_derecesi_uyar(p, adim["derece"])]
            if not adaylar:
                return f"{adim['derece']:g} derecelik dönüş cümleyle uyuşmuyor"
        if not any(not _donus_yonleri(p) or adim["yon"] in _donus_yonleri(p) for p in adaylar):
            return f"dönüş yönü ({_YON_ADI[adim['yon']]}) cümledeki yönle uyuşmuyor"
        if s is None:
            bos.remove(next(p for p in adaylar if not _donus_yonleri(p) or adim["yon"] in _donus_yonleri(p)))
    return None


def _donus_yonleri(p: _Parca) -> set:
    m = " ".join(p.sozler)
    if "saat yon" in m:  # "saat yönünün tersine" = sol
        return {"sol"} if re.search(r"\b(?:ters\w*|aksi\w*)\b", m) else {"sag"}
    return p.yonler() & {"sag", "sol"}


def _donus_derecesi_uyar(p: _Parca, derece: float) -> bool:
    m = " ".join(p.sozler)
    if re.search(r"\btam tur\b", m):
        return derece == 360
    if _TERS_DONUS_RE.search(m) and not _donus_yonleri(p):
        return derece == 180
    return derece == 90


_YAKIN_RE = re.compile(r"\b(?:yakin\w*|civar\w*|cevre\w*|bura\w*|etraf\w*)")
_TUR_RE = {
    "hastane": re.compile(r"\b(?:hasta|acil serv|saglik|klinik|tip merkez|doktor)"),
    "eczane": re.compile(r"\b(?:eczane|ilac)"),
    "benzinlik": re.compile(r"\b(?:benzin|petrol|akaryakit|yakit|istasyon)"),
    "polis": re.compile(r"\b(?:polis|karakol|emniyet|jandarma)"),
    "itfaiye": re.compile(r"\bitfaiye"),
    "okul": re.compile(r"\b(?:\w*okul|lise|kolej)"),
    "park": re.compile(r"\b(?:\w*park|yesil alan|bahce)"),
    "market": re.compile(r"\b(?:\w*market|bakkal|manav)"),
}


def _yer_adi_uydurma(c: _Cumle, ad: str) -> bool:
    """yer adının her sözü (ek payı bırakılarak) cümlede geçmeli"""
    return any(not any(t.startswith(w[:max(3, len(w) - 2)]) for t in c.ham_sozler)
               for w in re.findall(r"\w+", ad) if len(w) >= 3)


def _dayanaksiz_eylem(c: _Cumle, adimlar: List[Dict[str, Any]]) -> Optional[str]:
    """cümlede sözü hiç geçmeyen eylem: en yakın yer, yer türü, hız ayarı"""
    for adim in adimlar:
        k = adim["komut"]
        if k == "don" and re.search(r"\b(?:kamera|gimbal)\w*", c.metin) and "burnu" not in c.metin:
            return "kamera komutu dönüşe çevrilemez"
        if k == "yere_git" and _yer_adi_uydurma(c, _sade(str(adim.get("ad", "")))):
            return f"cümlede olmayan yer adı üretildi ({adim['ad']})"
        if k == "yakin_yere_git":
            if not _YAKIN_RE.search(c.metin):
                return "cümlede 'en yakın' denmediği halde en yakın yere gitme üretildi"
            # "okulun yanındaki market": okul hedef değil, tariftir
            hedefler = re.sub(r"\S+[iu]n (?:yan|karsi|on|arka|dib)\w*nd[ae]ki\b", " ", c.metin)
            if not _TUR_RE[adim["tur"]].search(hedefler):
                return f"cümlede olmayan bir yer türü üretildi ({adim['tur']})"
        elif k == "hiz_ayarla" and not (any(_HIZ_SOZU_RE.fullmatch(x) for x in c.sozler)
                                        or any(s.birim == "hiz" for s in c.sayilar)):
            return "cümlede hız sözü yokken hız ayarı üretildi"
    return None


def _ilgisiz_komut(metin: str, adimlar: List[Dict[str, Any]]) -> Optional[str]:
    """adımın eylem kökü cümlede hiç geçmiyor; mesafesiz yön uçuşu da uydurmadır"""
    kucuk = tr_kucuk(metin)
    for adim in adimlar:
        k = adim.get("komut", "")
        kok_re = _KOMUT_KOK_RE.get(k)
        if kok_re is not None and not kok_re.search(kucuk):
            return f"LLM cümleyle ilgisiz komut üretti ({k}); reddedildi"
        if k == "git_yon" and "metre" not in adim and "saniye" not in adim:
            return "yönlü uçuş için mesafe ya da süre söylenmedi"
        if k == "hiz_ayarla" and "mps" not in adim and "hiz" not in adim:
            return "hız ayarı için değer söylenmedi"
    return None


def eksi_sayi(metin: str) -> Optional[str]:
    """normalize cümlede eksi sayı var mı ("eksi 10 m", "-10 m")? Eksi mesafe, süre ya da irtifa yoktur"""
    m = re.search(r"(?:\beksi |(?<!\S)-)(\d+(?:\.\d+)?)", tr_kucuk(metin))
    return f"eksi sayı (-{m.group(1)}) komuta çevrilemez" if m else None


def cok_adim(metin: str) -> Optional[str]:
    """cümlede MAX_ADIM'den fazla açık eylem varsa sebep"""
    return _cok_adim(_Cumle(metin))


def uydurma_komut(metin: str, adimlar: List[Dict[str, Any]]) -> Optional[str]:
    """adımlar cümleyle açıkça çelişiyorsa operatöre gösterilecek sebep, yoksa None (liste ya bütün geçer ya hiç)"""
    c = _Cumle(metin, adimlar)
    sebep = _cok_adim(c) or eksi_sayi(metin)
    if sebep:
        return sebep
    bagli, sebep = _sayilari_eslestir(c, adimlar)
    return (sebep
            or _ilgisiz_komut(metin, adimlar)
            or _dayanaksiz_eylem(c, adimlar)
            or _kullanilmayan_sayi(c, adimlar, bagli)
            or _olumsuz_eylem(c, adimlar)
            or _duzeltilen_sayi(c, adimlar, bagli)
            or _es_zamanli(c, adimlar)
            or _eksik_eylem(c, adimlar)
            or _ters_sira(c, adimlar, bagli)
            or _celisen_yon(c, adimlar, bagli)
            or _goreli_mutlak(c, adimlar, bagli)
            or _hiz_kapsami(c, adimlar, bagli)
            or _donus_celiskisi(c, adimlar, bagli))
