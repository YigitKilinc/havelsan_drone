"""Faz 6 kalite kapilari: her ornek yazilmadan once buradan gecer

  1. sema   : yere_git dahil genis sema (dogrula_genis) + canli semanin sureli ucus / adim hizi alanlari
              (llm/01_llm_prompt_ve_parametreler.py: git_yon {yon, metre|saniye, hiz?}, yuksel/alcal/
              irtifaya_cik {metre, hiz?})
  2. sayi   : etiketteki her sayi normalize cumlede gecer (uydurma sayi yok); cumledeki her sayi etikette
              vardir. Istisna: derecesiz donus 90, "arkana dön" 180
  3. yer    : yere_git adi cumlede gecer (yumusamis hali de olur: alsancak -> alsancağa), sayi icermez
  4. normalize sizintisi: "bina" -> "1000'a", "yüzde" -> "100'de", "bir beş" -> "6", "km/h" -> "m h"
  5. acil   : acil kelimeli cumle LLM'e hic gitmez (hizli yol); 'dur' disinda etiketlenmez
"""
import re

from ...ortak import normalize, sayi  # command_parser yolunu ekler: once gelmeli
from ..harita_sablonlari import ad_gecer_mi
from ..kontrol import ACIL_KELIMELER, _sayi_mi

from command_parser.harita_komutlari import dogrula_genis  # noqa: E402
from command_parser.schema import YONLER  # noqa: E402

SAYI_ALANLARI = ('metre', 'irtifa_m', 'derece', 'saniye', 'mps', 'enlem', 'boylam', 'hiz')
HIZLI_KOMUTLAR = ('git_yon', 'yuksel', 'alcal', 'irtifaya_cik')
# derecesi soylenmeden 180 derece donus anlatan sozler
DONUS180_SOZLERI = ('arkana', 'arkanı', 'geriye dön', 'arkaya dön', 'u dönüşü', 'arkaya çevir', 'ters yöne',
                    'arkaya dönüp', 'arkana dönüp', 'arkasına dön')
# normalize hatalarinin izi (eski normalize ile uretilmis Faz 5 satirlarinda aranir)
SIZINTI_DESENLERI = [
    (re.compile(r"\b1000'(a|da|dan|ya)\b"), "bina -> 1000'a"),
    (re.compile(r"\b100'de\b"), "yüzde -> 100'de"),
    (re.compile(r'\bm h\b'), 'km/h -> m h'),
]


class Faz6SemaHatasi(ValueError):
    pass


def dogrula_faz6(adimlar):
    """dogrula_genis + canli semanin sureli ucus ve adim hizi alanlari; hata varsa Faz6SemaHatasi"""
    if not 1 <= len(adimlar) <= 5:
        raise Faz6SemaHatasi('adim sayisi 1-5 olmali')
    for adim in adimlar:
        genis = {k: v for k, v in adim.items() if k != 'hiz'}
        if 'hiz' in adim:
            if adim['komut'] not in HIZLI_KOMUTLAR:
                raise Faz6SemaHatasi(f"{adim['komut']}: adim hizi alamaz")
            if not isinstance(adim['hiz'], (int, float)) or isinstance(adim['hiz'], bool) or adim['hiz'] <= 0:
                raise Faz6SemaHatasi('hiz pozitif sayi olmali')
        if adim['komut'] == 'git_yon' and 'saniye' in adim:
            if set(adim) - {'komut', 'yon', 'saniye', 'hiz'} or 'metre' in adim:
                raise Faz6SemaHatasi(f'sureli git_yon gecersiz: {adim}')
            if adim.get('yon') not in YONLER:
                raise Faz6SemaHatasi(f'git_yon.yon gecersiz: {adim}')
            if not isinstance(adim['saniye'], (int, float)) or adim['saniye'] <= 0:
                raise Faz6SemaHatasi('saniye pozitif sayi olmali')
            continue
        try:
            dogrula_genis({'adimlar': [genis]})
        except ValueError as e:
            raise Faz6SemaHatasi(str(e)) from e
        for alan in SAYI_ALANLARI:
            if alan in adim and alan not in ('enlem', 'boylam') and adim[alan] <= 0:
                raise Faz6SemaHatasi(f'{alan} pozitif olmali: {adim}')


def normalize_sizintisi(norm):
    for desen, ad in SIZINTI_DESENLERI:
        if desen.search(norm):
            return ad
    return None


def sorun(norm, adimlar):
    """sorun yoksa None, varsa kisa aciklama"""
    try:
        dogrula_faz6(adimlar)
    except ValueError as e:
        return f'sema: {e}'
    if normalize(norm) != norm:
        return 'normalize tekrar uygulaninca degisiyor'
    sizinti = normalize_sizintisi(norm)
    if sizinti:
        return f'normalize sizintisi: {sizinti}'
    kelimeler = norm.split()
    if not ACIL_KELIMELER.isdisjoint(kelimeler) and 'dur' not in {a['komut'] for a in adimlar}:
        return "acil kelime var (LLM'e gitmez)"
    tokenler = set(norm.replace("'", ' ').split())
    bilinmiyor = any(a['komut'] == 'bilinmiyor' for a in adimlar)
    if bilinmiyor:
        return None if len(adimlar) == 1 else 'bilinmiyor tek adim olmali'
    for adim in adimlar:
        if adim['komut'] == 'yere_git':
            if not ad_gecer_mi(adim['ad'], norm):
                return 'ad cumlede yok'
            if any(_sayi_mi(t) for t in adim['ad'].split()):
                return 'yer adinda sayi'
        for alan in SAYI_ALANLARI:
            if alan not in adim:
                continue
            deger = str(sayi(adim[alan]))
            if deger in tokenler:
                continue
            # derecesiz donus: ayni cumlede baska bir donusun derecesi ('°') olabilir
            if adim['komut'] == 'don' and alan == 'derece':
                if adim[alan] == 90 or (adim[alan] == 180 and any(s in norm for s in DONUS180_SOZLERI)):
                    continue
            return f'sayi cumlede yok: {alan}={adim[alan]}'
    etiketteki = {str(sayi(a[alan])) for a in adimlar for alan in SAYI_ALANLARI if alan in a}
    fazla = [t for t in tokenler if _sayi_mi(t) and t not in etiketteki]
    if fazla:
        return f'etikette olmayan sayi: {fazla[0]}'
    return None
