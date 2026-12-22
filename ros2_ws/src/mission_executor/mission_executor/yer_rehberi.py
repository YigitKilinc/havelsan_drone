#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""yer_rehberi.py: çevrimdışı yer rehberi (yer adı -> enlem/boylam)"""

import json
import os
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

# kaynak ağaçtaki varsayılan dosya (llm/ tarafı ve testler için)
VARSAYILAN_DOSYA = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config', 'yerler.json')


@dataclass(frozen=True)
class Yer:
    ad: str
    enlem: float
    boylam: float
    tur: str = ''
    takma_adlar: Tuple[str, ...] = ()


def yerleri_yukle(yol: Optional[str] = None) -> List[Yer]:
    """yerler.json'u okur ve doğrular"""
    yol = yol or VARSAYILAN_DOSYA
    with open(yol, encoding='utf-8') as f:
        veri = json.load(f)
    yerler = []
    for i, k in enumerate(veri.get('yerler', []), 1):
        try:
            enlem, boylam = float(k['enlem']), float(k['boylam'])
            ad = str(k['ad']).strip()
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"{yol}: {i}. kayıt hatalı ({e})") from e
        if not ad or not (-90.0 <= enlem <= 90.0) or not (-180.0 <= boylam <= 180.0):
            raise ValueError(f"{yol}: {i}. kayıt geçersiz ({ad!r}, {enlem}, {boylam})")
        takma = tuple(sorted({t.strip().lower() for t in k.get('takma_adlar', []) if t.strip()},
                             key=lambda t: (len(t), t), reverse=True))
        yerler.append(Yer(ad, enlem, boylam, str(k.get('tur', '')).strip().lower(), takma))
    return yerler


# "X'e git" ayrıştırma. Kalıplar ascii'ye katlanmış metinle eşleşir ("kizilaya", "kızılaya" aynı)
_KATLA = str.maketrans('çğıöşüâî', 'cgiosuai')
_YONELME = r"(?:'|\s)?(?:y?[ae]|n[ae])"
# "kızılay'ın üstüne", "odtü yönüne"
_KONUM_ADI = (r"(?:(?:'|\s)?n?[iu]n)?\s+(?:ustune|uzerine|konumuna|noktasina|hedefine|yonune|tarafina|"
              r"istikametine|civarina|yakinina)")
_IRTIFA_SOZU = (r"(?:\s+(?:irtifada|irtifadan|irtifayla|irtifa ile|yukseklikte|yukseklikten|yukseklikle|"
                r"yukseklik ile|yuksekliginde|yuksekten|yukaridan)|'(?:de|den))")
_SAYI = r"(\d+(?:\.\d+)?)\s*m"
_FIIL = (r"(?:git|uc|ilerle|gel|gec|var|yonel|gotur|gitsene|ucsana|ilerlesene|gotursene|gidiver|ucuver|gitsin|"
         r"ucsun|gidelim|ucalim|gider misin|ucar misin|goturur musun|gidebilir misin|ucabilir misin|"
         r"gitmeni istiyorum|ucmani istiyorum|yola (?:koyul|cik)|rota (?:ciz|olustur)|hareket et|intikal et|"
         r"ucus (?:yap|baslat))")
_ONCE = r"(?:(?:hadi|haydi|simdi|hemen|drone|tamam|lutfen|direkt|dogruca|beni|bizi)\s+)*"
_SONRA = r"(?:\s+(?:hadi|haydi|simdi|hemen|artik|bakalim|lutfen))*"


def _yer_kaliplari(ad: str) -> List[str]:
    """katlanmış ad için tam cümle kalıpları; varsa tek grup irtifadır"""
    hedef = re.escape(ad) + _YONELME
    genis = rf"(?:{hedef}(?:\s+(?:dogru|kadar|varana kadar))?|{re.escape(ad)}{_KONUM_ADI}(?:\s+dogru)?)"
    return [
        rf"{hedef}(?:\s+{_SAYI})?\s+{_FIIL}",           # "armadaya 15 m git": 15 m irtifa
        rf"{genis}(?:\s+{_SAYI}{_IRTIFA_SOZU})?\s+{_FIIL}",
        rf"{_SAYI}{_IRTIFA_SOZU}\s+{genis}\s+{_FIIL}",   # "15 m irtifadan odtüye git"
        rf"(?:git|uc|gidelim)\s+{hedef}",
        rf"(?:hedef|hedefimiz|rota|rotamiz)\s+{re.escape(ad)}",
        rf"(?:rotayi|rotani|hedefi)\s+(?:{hedef}\s+(?:cevir|ayarla|ciz|kir)|"
        rf"{re.escape(ad)}(?:\s+olarak)?\s+(?:belirle|ayarla|sec|yap))",
    ]


def yer_komutu_coz(metin: str, yerler: List[Yer]) -> Optional[Tuple[Yer, float]]:
    """normalize edilmiş tam cümle yalnızca "<yer>'e git" anlamındaysa (yer, irtifa_m) döner

    Fiil listesi kapalıdır: olumsuz ("gitme"), başka eylemli ya da çok adımlı cümle eşleşmez.
    """
    metin = metin.strip().translate(_KATLA)
    for yer in yerler:
        for ad in yer.takma_adlar:
            katli = ad.translate(_KATLA)
            if katli not in metin:
                continue
            for kalip in _yer_kaliplari(katli):
                m = re.fullmatch(_ONCE + kalip + _SONRA, metin)
                if m:
                    return yer, float(m.group(1)) if m.lastindex else 0.0
    return None


def kayitli_ad_bul(ad: str, yerler: List[Yer]) -> Optional[Tuple[Yer, str]]:
    """LLM'in ek ayıklamadan yazdığı ad ('kızılaya') -> (yer, 'kızılay'); kayıtlı değilse None"""
    metin = ad.strip().replace('I', 'ı').replace('İ', 'i').lower().translate(_KATLA)
    for yer in yerler:
        for takma in yer.takma_adlar:
            if re.fullmatch(re.escape(takma.translate(_KATLA)) + rf"(?:{_YONELME})?", metin):
                return yer, takma
    return None


# "en yakın hastaneye git" -> 'hastane'
TUR_BICIMLERI = {
    'hastane': ('hastaneye',),
    'eczane': ('eczaneye',),
    'benzinlik': ('benzinliğe', 'benzinlige', 'benzin istasyonuna', 'akaryakıt istasyonuna'),
    'polis': ('polise', 'karakola', 'polis merkezine'),
    'itfaiye': ('itfaiyeye', 'itfaiye istasyonuna'),
    'okul': ('okula',),
    'park': ('parka',),
    'market': ('markete',),
}
_TUR_RE = re.compile(
    r'(?:bana |buraya )?en yakın ('
    + '|'.join(sorted({b for bs in TUR_BICIMLERI.values() for b in bs}, key=len, reverse=True))
    + r')(?: kadar| doğru)?\s+(?:git|uç|götür|gidelim mi|gidelim|gider misin|uçar mısın|ilerle|gel)')


def yakin_yer_komutu_coz(metin: str) -> Optional[str]:
    """'en yakın hastaneye git' -> 'hastane'; eşleşmezse None"""
    m = _TUR_RE.fullmatch(metin.strip())
    if not m:
        return None
    for tur, bicimler in TUR_BICIMLERI.items():
        if m.group(1) in bicimler:
            return tur
    return None
