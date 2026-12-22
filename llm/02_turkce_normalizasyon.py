#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""adım 2: gelişmiş türkçe metin normalizasyonu (text cleaning & standardization)"""

import os
import re
import sys
import time
from typing import Dict, List

# sayı ve ölçü kuralları LLM/eğitim normalizasyonuyla ortaktır: iki yol aynı sayıyı görür
_CP_DIZINI = os.path.abspath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "ros2_ws", "src", "command_parser"))
if os.path.isdir(_CP_DIZINI) and _CP_DIZINI not in map(os.path.abspath, sys.path):
    sys.path.append(_CP_DIZINI)
from command_parser.normalize import (  # noqa: E402
    BIRIM_DESENI, BIRIM_EKLERI, DERECE_DESENI, KM_DESENI, _rakam_mi, _sayi_yaz,
    metni_hazirla, sayi_ve_olculer, tr_kucuk, yazim_duzelt)


# 1. sözlükler ve haritalar

# eş anlamlı eylemler
EYLEM_ESANLAMLILARI: Dict[str, str] = {
    # kalkış
    "havalan": "kalk",
    "kalkış yap": "kalk",
    "kalkis yap": "kalk",
    "uçuşa geç": "kalk",
    "ucusa gec": "kalk",
    "uçuşa başla": "kalk",
    # iniş
    "yere in": "in",
    "iniş yap": "in",
    "inis yap": "in",
    "yeniş yap": "in",
    "yenis yap": "in",
    "inişe geç": "in",
    "alçal ve in": "in",
    # yöne gitme
    "uç": "git",
    "uc": "git",
    "sola gir": "sola git",
    "sağa gir": "sağa git",
    # yükselme
    "yukarı çık": "yüksel",
    "yukari cik": "yüksel",
    "irtifa al": "yüksel",
    "tırman": "yüksel",
    "tirman": "yüksel",
    # alçalma
    "aşağı in": "alçal",
    "asagi in": "alçal",
    "irtifa kaybet": "alçal",
    # durma
    "fren yap": "dur",
    "hemen dur": "dur",
    "acil dur": "dur",
    "motorları durdur": "dur",
    "stop": "dur",
    # bekleme
    "havada kal": "bekle",
    "havada bekle": "bekle",
    "asılı kal": "bekle",
    "asili kal": "bekle",
    # "sabit dur" bir durdurma emridir: "bekle"ye çevrilirse acil yol (acil_mi) atlanır
    "sabit dur": "dur",
    "hover yap": "bekle",
    # eve dönüş
    "kalkış noktasına dön": "eve dön",
    "başlangıç noktasına dön": "eve dön",
    "kalkis noktasina don": "eve dön",
    "üsse dön": "eve dön",
    "usse don": "eve dön",
    "eve git": "eve dön",
    "eve geri dön": "eve dön",
    # dönüş
    "burnunu çevir": "dön",
    "burnunu cevir": "dön",
    "dönüş yap": "dön",
    "donus yap": "dön",
    "soladın": "sola dön",
    "sağadın": "sağa dön",
    "derece sağ olun": "derece sağa dön",
    "° sağ olun": "° sağa dön",
}

# yön yönelme ekleri
YON_HARITASI: Dict[str, str] = {
    "ona doğru": "ona", "ona dogru": "ona",
    "kuzeye doğru": "kuzey", "kuzeye": "kuzey", "kuzey yönüne": "kuzey",
    "güneye doğru": "güney", "güneye": "güney", "guneye": "güney",
    "doğuya doğru": "doğu", "doğuya": "doğu", "doguya": "doğu",
    "batıya doğru": "batı", "batıya": "batı", "batiya": "batı",
    "sağa doğru": "sağa", "sağ tarafa": "sağa",
    "sola doğru": "sola", "sol tarafa": "sola",
    "ileriye doğru": "ileri", "ileri doğru": "ileri", "öne doğru": "ileri", "ileriye": "ileri",
    "geriye doğru": "geri", "geri doğru": "geri", "arkaya doğru": "geri", "arkana doğru": "geri",
    "arkana dogru": "geri", "arkaya dogru": "geri", "arkana": "geri", "geriye": "geri",
    "yukarıya doğru": "yukarı", "yukarıya": "yukarı",
    "aşağıya doğru": "aşağı", "aşağıya": "aşağı"
}

# nezaket ve dolgu sözcükleri
DOLGU_KELIMELERI: List[str] = [
    r"\blütfen\b", r"\blutfen\b",
    r"\brica etsem\b",
    r"\bzahmet olmazsa\b",
    r"\bşey\b", r"\bsey\b",
    r"\bııı+\b", r"\beee+\b",
    r"\byani\b"
]


# 2. yardımcı fonksiyonlar

def _birimleri_cevir(tokenler: List[str]) -> List[str]:
    """birimleri standartlaştırır ve ekleri korur"""
    cikti = []
    i = 0
    n = len(tokenler)
    while i < n:
        tok = tokenler[i]
        sonraki = tokenler[i + 1] if i + 1 < n else ''
        onceki = cikti[-1] if cikti else ''
        sayi_once = _rakam_mi(onceki)

        # 0. hız birimi: "saatte 36 kilometre", "saatte 18 km" -> m s (3.6'ya bölünür)
        if tok == 'saatte' and i + 2 < n and _rakam_mi(sonraki):
            km_m = KM_DESENI.match(tokenler[i + 2])
            if km_m and km_m.group(3) in ('', 'lik', 'lık', 'yle'):
                mps_deger = round(float(sonraki) / 3.6, 2)
                cikti.extend([_sayi_yaz(mps_deger), 'm', 's'] + (['hızla'] if km_m.group(3) == 'yle' else []))
                i += 3
                continue

        # 0b. hız birimi: km/saat, km/sa, km/h, kilometre bölü saat -> m s (3.6'ya bölünür)
        if tok in ('km', 'kilometre') and sayi_once:
            if sonraki in ('bölü', 'bolu', '/') and i + 2 < n and tokenler[i + 2] in ('sa', 'saat', 'saatte', 'h'):
                mps_deger = round(float(onceki) / 3.6, 2)
                cikti[-1] = _sayi_yaz(mps_deger)
                cikti.extend(['m', 's'])
                i += 3
                continue
            elif sonraki in ('sa', 'saat', 'saatte', 'h'):
                mps_deger = round(float(onceki) / 3.6, 2)
                cikti[-1] = _sayi_yaz(mps_deger)
                cikti.extend(['m', 's'])
                i += 2
                continue

        # 0c. "saniyede 6 m hızla", "hızını saniyede 6 m'ye ayarla" -> 6 m s
        if tok == 'saniyede' and not sayi_once and i + 2 < n and _rakam_mi(sonraki):
            m = BIRIM_DESENI.match(tokenler[i + 2])
            if m and m.group(3) in BIRIM_EKLERI:
                cikti.extend([sonraki, 'm', 's'])
                i += 3
                continue

        # hız birimi: m/s, m/sn, metre/saniye, metre bölü saniye -> m s
        if tok in ('m', 'mt', 'metre') and sayi_once:
            if sonraki in ('bölü', 'bolu', '/') and i + 2 < n and tokenler[i + 2] in ('s', 'sn', 'saniye'):
                cikti.extend(['m', 's'])
                i += 3
                continue
            elif sonraki in ('s', 'sn', 'saniye'):
                cikti.extend(['m', 's'])
                i += 2
                continue

        # 1. kilometre -> metre (2 km -> 2000 m)
        m = KM_DESENI.match(tok)
        if m and m.group(3) in BIRIM_EKLERI:
            ek = m.group(3)
            if sayi_once:
                cikti[-1] = _sayi_yaz(float(onceki) * 1000)
                cikti.append("m'" + ek if ek else 'm')
            else:
                cikti.append('km')
            i += 1
            continue

        # 2. metre / mt / m (100 metreye -> 100 m'ye)
        m = BIRIM_DESENI.match(tok)
        if m and m.group(3) in BIRIM_EKLERI and (sayi_once or m.group(1) in ('metre', 'meter')):
            ek = m.group(3)
            cikti.append("m'" + ek if ek else 'm')
            i += 1
            continue

        # 3. derece -> °
        m = DERECE_DESENI.match(tok)
        if m and m.group(3) in BIRIM_EKLERI:
            cikti.append('°')
            i += 1
            continue

        # 4. saniye
        if tok in ('sn', 'san', 'sny'):
            cikti.append('saniye')
            i += 1
            continue

        # 5. dakika (sayılı dakika olculeri_birlestir'de saniyeye çevrildi)
        if tok == 'dk':
            cikti.append('dakika')
            i += 1
            continue

        cikti.append(tok)
        i += 1
    return cikti


# 3. ana normalizasyon fonksiyonu

def normalize_et(ham_metin: str) -> str:
    """kullanıcıdan gelen ham türkçe metni temizler ve tek biçime sokar"""
    if not ham_metin or not ham_metin.strip():
        return ""

    # 1. türkçe kurallı küçük harf
    s = tr_kucuk(ham_metin)

    # 2. apostrof, ondalık virgül, eksi işareti, rakama bitişik birim
    s = metni_hazirla(s)

    # 3. hız birimlerini standartlaştır (m/s -> m s)
    s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:mps|m/sn|m/s)\b', r'\1 m s', s)
    s = re.sub(r'(\d+(?:\.\d+)?)\s*(?:km/h|kmh|km/sa)\b', r'\1 km/sa', s)

    # 4. derece sembolünü boşluklandır
    s = s.replace('°', ' ° ')

    # 5. zararlı noktalama işaretlerini ayıkla (sayı ondalığı . ve apostrof ' hariç)
    s = re.sub(r"[^\w\s'°.-]", " ", s)
    s = re.sub(r'(?<!\d)\.|\.(?!\d)', ' ', s)
    s = re.sub(r'[,/-]', ' ', s)

    # 6. rakam bitişiğindeki birimi ayır ("50m" -> "50 m")
    s = re.sub(r"(?<=\d)((?:kilometre|metre|derece)\w*|mt|km|m|°)(?=\s|'|$)", r' \1', s)

    # 6b. ascii/bitişik sayı yazımı ("yirmi uc metre uc"): 'uc' -> 'git' çevriminden önce olmalı
    s = ' '.join(yazim_duzelt(s.split()))

    # 7. dolgu ve nezaket sözcüklerini kaldır
    for kalip in DOLGU_KELIMELERI:
        s = re.sub(kalip, '', s)

    # 8. eş anlamlı eylemleri ve yön eklerini düzenle
    for eski, yeni in sorted(EYLEM_ESANLAMLILARI.items(), key=lambda x: -len(x[0])):
        s = re.sub(r'\b' + re.escape(eski) + r'\b', yeni, s)

    for eski, yeni in sorted(YON_HARITASI.items(), key=lambda x: -len(x[0])):
        s = re.sub(r'\b' + re.escape(eski) + r'\b', yeni, s)

    # 9. adım bağlaçlarını düzenle
    s = re.sub(r'\b(?:ardından|akabinde|daha sonra|sonrasında)\b', 'sonra', s)

    # 9b. 'ilerle': aynı adımda yön varsa 'git', yoksa 'ileri git'
    if 'ilerle' in s:
        _yon_var = re.compile(r'\b(?:ileri|geri|sağ|sağa|sol|sola|kuzey|güney|doğu|batı)\b')
        parcalar = re.split(r'(\bsonra\b|\bönce\b|\bve\b)', s)
        s = ''.join(
            re.sub(r'\bilerle\b', 'git' if _yon_var.search(p) else 'ileri git', p)
            for p in parcalar
        )

    # 10. kelimeleri tokenleştir ve sayı/birim dönüşümlerini yap
    tokenler = [t.strip("'") if not t.endswith("'ye") and not t.endswith("'ya") else t for t in s.split()]
    tokenler = [t for t in tokenler if t]

    tokenler = sayi_ve_olculer(tokenler)
    tokenler = _birimleri_cevir(tokenler)

    # 11. fazla boşlukları temizle
    sonuc = ' '.join(tokenler)
    sonuc = re.sub(r'\s+', ' ', sonuc).strip()
    return sonuc


# geriye dönük uyumluluk takma adı
normalize = normalize_et


# 4. kapsamli test senaryolari

if __name__ == "__main__":
    test_vakaları = [
        ("Beş Yüz Metre Yüksel!", "500 m yüksel"),
        ("100 metreye çık", "100 m'ye çık"),
        ("yirmi metre yukarı çık", "20 m yüksel"),
        ("yüz elli metre uç", "150 m git"),
        ("iki buçuk metre alçal", "2.5 m alçal"),
        ("sağa 90 derece dön", "sağa 90 ° dön"),
        ("kuzeye doğru 50 mt git", "kuzey 50 m git"),
        ("kuzeye 50 saniye git", "kuzey 50 saniye git"),
        ("ona doğru git", "ona git"),
        ("2 km ileri git", "2000 m ileri git"),
        ("5 sn asılı kal", "5 saniye bekle"),
        ("1 dk havada bekle", "60 saniye bekle"),
        ("lütfen kalkış yap ve üsse dön", "kalk ve eve dön"),
        ("36 km/saat hızla kuzeye 40 metre git", "10 m s hızla kuzey 40 m git"),
        ("20 metre ileri 25 km/sa ile git", "20 m ileri 6.94 m s ile git"),
        ("8 m/sn hızla 20 metre yüksel", "8 m s hızla 20 m yüksel"),
        ("saatte 36 kilometre hızla doğuya 80 metre git", "10 m s hızla doğu 80 m git"),
        ("sıfır nokta beş metre yukarı çık", "0.5 m yüksel"),
        ("bir virgül beş metre alçal", "1.5 m alçal"),
        ("bir nokta belirle", "bir nokta belirle"),
        ("DUR!", "dur")
    ]

    print("=" * 65)
    print(" 🚀 TÜRKÇE NORMALİZASYON TESTİ (Gelişmiş Versiyon)")
    print("=" * 65)

    basarili = 0
    t0 = time.perf_counter()
    for ham, beklenen in test_vakaları:
        cikti = normalize_et(ham)
        uyusuyor = (cikti == beklenen)
        durum = "✅" if uyusuyor else "❌"
        if uyusuyor:
            basarili += 1
        print(f"{durum} Ham: '{ham}'")
        print(f"   -> Çıktı:    '{cikti}'")
        if not uyusuyor:
            print(f"   -> Beklenen: '{beklenen}'")
    dt_ms = (time.perf_counter() - t0) * 1000

    print("=" * 65)
    print(f"Sonuç: {basarili}/{len(test_vakaları)} test geçti ({dt_ms:.2f} ms)")
