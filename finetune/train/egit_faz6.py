#!/usr/bin/env python3
"""Faz 6 / 6.1 cloud fine-tune: Qwen3-0.6B (ya da 1.7B) + Unsloth 16-bit LoRA -> test raporu -> GGUF (Q8_0, Q4_K_M)

Kaggle / Colab / herhangi bir CUDA makinesinde tek dosya olarak calisir; depoyu klonlamak gerekmez.

    pip install "unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"   # bir kez (ya da --kur)
    python3 egit_faz6.py                                  # Qwen3-0.6B, varsayilan hiperparametreler
    python3 egit_faz6.py --model Qwen/Qwen3-1.7B          # 1.7B (lr / epoch otomatik ayarlanir)
    python3 egit_faz6.py --veri-dizin finetune/train/data_faz6   # depo klonluysa yerel veri
    python3 egit_faz6.py --sadece-degerlendir cikti_faz6/lora    # egitilmis adaptoru yeniden olc
    python3 egit_faz6.py --hizli                          # 200 adimlik duman testi (kurulumu dogrular)
    python3 egit_faz6.py --veri faz6_1 --veri-dizin finetune/train/data_faz6_1   # Faz 6.1 (+ evaluation_sets)
    python3 egit_faz6.py --veri faz6_1 --sha <commit>     # Faz 6.1 depoya gonderildikten sonra (SHA-256 dogrulanir)

Akis:
  1. veri      : data_faz6 {train,val,test}.jsonl sabit commit'ten indirilir, SHA-256 ile dogrulanir
  2. kontrol   : sistem prompt'u, json cevaplar, token uzunlugu (max_seq_length=384: 5 adimli zincir kesilmez)
  3. egitim    : Unsloth 16-bit LoRA, enable_thinking=False, yalniz cevapta kayip (train_on_responses_only),
                 cosine lr, warmup %5, eval/save her ~%10 epoch, en iyi val checkpoint'i yuklenir
  4. olcum     : canli dogrulama cumleleri (yonsuz 'ilerle', 4-5 adimli karsit yonlu zincir, yere_git vs
                 yakin_yere_git, bilinmiyor) + test.jsonl + evaluation_sets (Faz 6.1) + el yazisi setler:
                 kati/ayiklanan JSON gecerliligi, sema, tam eslesme, komut P/R/F1, yon/sayi/koordinat/slot,
                 adim sayisi, dizi, negatif recall, FAR/FRR, uydurma/eksik/fazla parametre, gorulen/gorulmemis
                 dizi, temiz/gurultulu, kategori ve adim sayisi kirilimlari, karisiklik matrisi, hata JSONL
  5. disa aktar: LoRA zip, Q8_0 ve Q4_K_M GGUF, rapor.md / rapor.json
Prompt llama-server ile birebir aynidir: sistem "Drone komutunu JSON'a çevir.", Qwen3 sohbet sablonu,
asistan cevabi bos <think></think> blogundan sonra baslar.
"""
import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import math
import re
import urllib.request
from collections import Counter, defaultdict

KISA_SISTEM_PROMPT = "Drone komutunu JSON'a çevir."
YANIT_BASI = '<|im_start|>assistant\n<think>\n\n</think>\n\n'
DEPO = 'YigitKilinc/havelsan_drone'
# veri setinin bulundugu commit ve dosya ozetleri (python3 -m finetune.data_gen.faz6.uret ciktisi)
VERI_SHA = '88f58a7a62854b76a985f16e3ca9d3590f04a0f6'  # data_faz6'yi ekleyen commit
VERI_YOLU = 'finetune/train/data_faz6'
DOSYA_SHA256 = {
    'train.jsonl': '4e2348caa5e0cbac5949e32720ff589c7bcf8276a918334e6da4b720ddade5c2',
    'val.jsonl': 'ea841221f09aeba5827141cb33f84a985670d64ec9b82769c2655371799cca77',
    'test.jsonl': '895779b869d6905f50d3a50b379c89a507ae56a7d5a4dd39e7874b3c2d80d464',
}
# veri surumleri: data_faz6 (yukaridaki commit) ve data_faz6_1 (python3 -m finetune.data_gen.faz6_1.uret).
# Faz 6.1 henuz bir commit'te degil: sha None -> --veri-dizin ya da --sha <commit> verilmeli (uydurma SHA yok).
EVAL_SETLERI_61 = ('test_negation', 'test_correction', 'test_contradiction', 'test_safety', 'test_unseen_chain',
                   'test_numeric', 'test_hard_negative', 'test_stt_noise')
VERI_SURUMLERI = {
    'faz6': {'yol': VERI_YOLU, 'sha': VERI_SHA, 'dosyalar': DOSYA_SHA256, 'eval_setleri': ()},
    'faz6_1': {'yol': 'finetune/train/data_faz6_1', 'sha': None, 'eval_setleri': EVAL_SETLERI_61, 'dosyalar': {
        'train.jsonl': '3be4cf93a805f20d110df542869ac53eb1c800651c3664941c9a0732fb5ea4cb',
        'val.jsonl': 'ffab58aeacfe09c6fce13e56a068b55e8d60d63045fbed491ebe511f5096f360',
        'test.jsonl': '76842324af0e38330c39c807a4107e9d4afc97d48498164af1993bcf810bb668',
    }},
}
EL_YAZISI = ['recordings/cumleler.jsonl', 'ros2_ws/src/command_parser/data/metin_test_seti.jsonl']
NORMALIZE_YOLU = 'ros2_ws/src/command_parser/command_parser/normalize.py'

# modele gore varsayilanlar (komut satiri her birini ezebilir)
MODEL_AYARLARI = {
    'Qwen/Qwen3-0.6B': dict(lr=2e-4, epoch=3, lora_r=32, batch=16, birikim=2),
    'Qwen/Qwen3-1.7B': dict(lr=1e-4, epoch=2, lora_r=32, batch=16, birikim=2),
}
SAYI_ALANLARI = ('metre', 'irtifa_m', 'derece', 'enlem', 'boylam', 'saniye', 'mps', 'hiz')
KOORDINAT_ALANLARI = ('enlem', 'boylam')
KOORDINAT_TOLERANS = 1e-6  # derece (~0.1 m); 3 basamak yuvarlama (~110 m) koordinat hatasini gizliyordu
# canli sema (llm/01_llm_prompt_ve_parametreler.py KOMUTLAR) ozeti: komut -> (zorunlu, istege bagli) alanlar
SEMA = {
    'kalk': ((), ('irtifa_m',)), 'in': ((), ()), 'yuksel': (('metre',), ('hiz',)), 'alcal': (('metre',), ('hiz',)),
    'irtifaya_cik': (('metre',), ('hiz',)), 'git_yon': (('yon',), ('metre', 'saniye', 'hiz', 'mps')),
    'don': (('yon', 'derece'), ()), 'git_koordinat': (('enlem', 'boylam'), ('irtifa_m', 'hiz', 'mps')),
    'bekle': (('saniye',), ()), 'dur': ((), ()), 'eve_don': ((), ()), 'hiz_ayarla': (('mps',), ()),
    'yakin_yere_git': (('tur',), ('hiz', 'mps')), 'yere_git': (('ad',), ()), 'bilinmiyor': ((), ()),
}
YONLER = {'ileri', 'geri', 'sag', 'sol', 'kuzey', 'guney', 'dogu', 'bati'}

# --------------------------------------------------------------------------- canli dogrulama cumleleri
# girdiler normalize() ciktisi bicimindedir (kullanimda LLM'e giden metin); test_egit_faz6.py denetler.
# (kategori, girdi, beklenen adimlar)
CANLI_TESTLER = [
    ('yonsuz_ilerle', '20 m ilerle', [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}]),
    ('yonsuz_ilerle', 'ilerle 30 m', [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 30}]),
    ('yonsuz_ilerle', '50 m düz git', [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 50}]),
    ('yonsuz_ilerle', '10 m devam et', [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 10}]),
    ('yonsuz_ilerle', '15 m gerile', [{'komut': 'git_yon', 'yon': 'geri', 'metre': 15}]),
    ('yonsuz_ilerle', 'sağa 10 m kay', [{'komut': 'git_yon', 'yon': 'sag', 'metre': 10}]),
    ('yonsuz_ilerle', '30 m ileri git sonra 15 m geri gel sonra 90 ° sola dön ve 20 m ilerle',
     [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 30}, {'komut': 'git_yon', 'yon': 'geri', 'metre': 15},
      {'komut': 'don', 'yon': 'sol', 'derece': 90}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}]),
    ('yonsuz_ilerle', '15 m geri gel sonra 25 m ilerle',
     [{'komut': 'git_yon', 'yon': 'geri', 'metre': 15}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 25}]),
    ('yonsuz_ilerle', 'kuzeye 40 m git ardından 10 m ilerle',
     [{'komut': 'git_yon', 'yon': 'kuzey', 'metre': 40}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 10}]),
    ('yonsuz_ilerle', 'arkana dön sonra 30 m ilerle',
     [{'komut': 'don', 'yon': 'sag', 'derece': 180}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 30}]),
    ('yonsuz_ilerle', 'sola 15 m kay ve 20 m düz git',
     [{'komut': 'git_yon', 'yon': 'sol', 'metre': 15}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}]),
    ('cok_adim_4_5', 'kalk 20 m yüksel sonra sağa dön 30 m ilerle ve in',
     [{'komut': 'kalk'}, {'komut': 'yuksel', 'metre': 20}, {'komut': 'don', 'yon': 'sag', 'derece': 90},
      {'komut': 'git_yon', 'yon': 'ileri', 'metre': 30}, {'komut': 'in'}]),
    ('cok_adim_4_5', 'kuzeye 50 m git sonra doğuya 50 m git sonra güneye 50 m git sonra batıya 50 m git',
     [{'komut': 'git_yon', 'yon': y, 'metre': 50} for y in ('kuzey', 'dogu', 'guney', 'bati')]),
    ('cok_adim_4_5', "önce 10 m'ye kalk sonra hızını 5 m s yap ardından 40 m ilerle 10 saniye bekle ve eve dön",
     [{'komut': 'kalk', 'irtifa_m': 10}, {'komut': 'hiz_ayarla', 'mps': 5},
      {'komut': 'git_yon', 'yon': 'ileri', 'metre': 40}, {'komut': 'bekle', 'saniye': 10}, {'komut': 'eve_don'}]),
    ('cok_adim_4_5', '20 m ileri git sonra sola dön 20 m ilerle sonra sola dön ve 20 m ilerle',
     [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}, {'komut': 'don', 'yon': 'sol', 'derece': 90},
      {'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}, {'komut': 'don', 'yon': 'sol', 'derece': 90},
      {'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}]),
    ('cok_adim_4_5', 'havalanıp 30 m geri çekil sonra 45 ° sağa dön ve 60 m ilerle',
     [{'komut': 'kalk'}, {'komut': 'git_yon', 'yon': 'geri', 'metre': 30},
      {'komut': 'don', 'yon': 'sag', 'derece': 45}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 60}]),
    ('sure_hiz', 'kuzeye 10 saniye uç', [{'komut': 'git_yon', 'yon': 'kuzey', 'saniye': 10}]),
    ('sure_hiz', '5 saniye ilerle', [{'komut': 'git_yon', 'yon': 'ileri', 'saniye': 5}]),
    ('sure_hiz', '20 m ileri 6 m s ile git sonra 5 m yüksel',
     [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 20, 'hiz': 6}, {'komut': 'yuksel', 'metre': 5}]),
    ('sure_hiz', 'hızını 8 m s yap sonra 50 m ilerle',
     [{'komut': 'hiz_ayarla', 'mps': 8}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 50}]),
    ('irtifa', '20 m yüksel', [{'komut': 'yuksel', 'metre': 20}]),
    ('irtifa', "20 m'ye çık", [{'komut': 'irtifaya_cik', 'metre': 20}]),
    ('irtifa', 'irtifayı 20 m yap', [{'komut': 'irtifaya_cik', 'metre': 20}]),
    ('irtifa', "20 m'ye kalk", [{'komut': 'kalk', 'irtifa_m': 20}]),
    ('irtifa', '10 m alçal', [{'komut': 'alcal', 'metre': 10}]),
    ('irtifa', "10 m'ye in", [{'komut': 'irtifaya_cik', 'metre': 10}]),
    ('irtifa', 'yere in', [{'komut': 'in'}]),
    ('irtifa', '2.5 m yüksel', [{'komut': 'yuksel', 'metre': 2.5}]),
    ('irtifa', '1.5 saniye bekle', [{'komut': 'bekle', 'saniye': 1.5}]),
    ('donus', 'sağa dön', [{'komut': 'don', 'yon': 'sag', 'derece': 90}]),
    ('donus', 'arkana dön', [{'komut': 'don', 'yon': 'sag', 'derece': 180}]),
    ('donus', 'sağa 45 ° dön', [{'komut': 'don', 'yon': 'sag', 'derece': 45}]),
    ('harita', 'en yakın hastaneye git', [{'komut': 'yakin_yere_git', 'tur': 'hastane'}]),
    ('harita', 'yakındaki eczaneye uç', [{'komut': 'yakin_yere_git', 'tur': 'eczane'}]),
    ('harita', 'gazi hastanesine git', [{'komut': 'yere_git', 'ad': 'gazi hastanesi'}]),
    ('harita', 'şehir hastanesine uç', [{'komut': 'yere_git', 'ad': 'şehir hastanesi'}]),
    ('harita', 'gençlik parkına git', [{'komut': 'yere_git', 'ad': 'gençlik parkı'}]),
    ('harita', 'atatürk lisesine git', [{'komut': 'yere_git', 'ad': 'atatürk lisesi'}]),
    ('harita', "kalkıp anıtkabir'e git", [{'komut': 'kalk'}, {'komut': 'yere_git', 'ad': 'anıtkabir'}]),
    ('harita', "20 m yüksel sonra odtü'ye uç ve 10 saniye bekle",
     [{'komut': 'yuksel', 'metre': 20}, {'komut': 'yere_git', 'ad': 'odtü'}, {'komut': 'bekle', 'saniye': 10}]),
    ('bilinmiyor', 'ilerle', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'biraz yüksel', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'kuzeye git', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'dön', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'bekle', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'fotoğraf çek', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'batarya yüzde kaç', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'anıtkabir ne kadar uzak', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'merhaba nasılsın', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', 'sonra 20', [{'komut': 'bilinmiyor'}]),
    ('bilinmiyor', '20 m yüksel sonra biraz ilerle', [{'komut': 'bilinmiyor'}]),
]


# --------------------------------------------------------------------------- veri
def sha256(yol):
    h = hashlib.sha256()
    with open(yol, 'rb') as f:
        for parca in iter(lambda: f.read(1 << 20), b''):
            h.update(parca)
    return h.hexdigest()


def ham_url(sha, yol, depo=DEPO):
    return f'https://raw.githubusercontent.com/{depo}/{sha}/{yol}'


def veri_sha(args):
    """kullanilacak commit: --sha verilmisse o, yoksa surumun dogrulanmis commit'i (Faz 6.1 icin yok)"""
    return args.sha or VERI_SURUMLERI[args.veri]['sha']


def veri_hazirla(args):
    """secilen surumu (data_faz6 / data_faz6_1) indirir ya da yerelden alir; SHA-256 ozetini dogrular"""
    surum = VERI_SURUMLERI[args.veri]
    eval_adlari = [f'evaluation_sets/{a}.jsonl' for a in surum['eval_setleri']]
    if args.veri_dizin:
        hedef = args.veri_dizin
    else:
        sha = veri_sha(args)
        if not sha:
            raise SystemExit(f'❌ {args.veri} henüz bir commit\'te değil: --veri-dizin ya da --sha <commit> verin')
        hedef = os.path.join(args.calisma, os.path.basename(surum['yol']))
        os.makedirs(os.path.join(hedef, 'evaluation_sets'), exist_ok=True)
        for ad in ('train.jsonl', 'val.jsonl', 'test.jsonl', *eval_adlari):
            yol = os.path.join(hedef, ad)
            if not os.path.exists(yol):
                url = ham_url(sha, f"{surum['yol']}/{ad}", args.depo)
                print(f'⬇️  {url}')
                urllib.request.urlretrieve(url, yol)
    for ad, beklenen in surum['dosyalar'].items():
        yol = os.path.join(hedef, ad)
        if os.path.exists(yol) and sha256(yol) != beklenen:
            mesaj = f'{ad} SHA-256 gömülü özetle uyuşmuyor ({args.veri})'
            if args.veri_dizin:
                print(f'⚠️  {mesaj}: yerel veri farklı bir üretim olabilir')
            else:
                raise SystemExit(f'❌ {mesaj}: veri beklenen sürüm değil')
    return hedef


def jsonl_oku(yol):
    with open(yol, encoding='utf-8') as f:
        return [json.loads(s) for s in f if s.strip() and not s.startswith('#')]


def veri_dogrula(satirlar, ad):
    """bicim kontrolu; sorun varsa SystemExit"""
    for i, s in enumerate(satirlar):
        m = s['messages']
        if [x['role'] for x in m] != ['system', 'user', 'assistant'] or m[0]['content'] != KISA_SISTEM_PROMPT:
            raise SystemExit(f'❌ {ad}:{i + 1} mesaj bicimi / sistem promptu hatali')
        json.loads(m[2]['content'])
    return Counter(s.get('meta', {}).get('faz', '?') for s in satirlar)


# --------------------------------------------------------------------------- olcum (GPU gerektirmez)
_THINK = re.compile(r'<think>.*?</think>', re.S)


def tr_kucuk(metin):
    """Turkce kucuk harf: 'İ'.lower() 'i̇' (birlesik nokta) verir, 'I'.lower() 'i' olur; ikisi de yanlis"""
    return metin.replace('İ', 'i').replace('I', 'ı').lower()


def _temiz_cevap(metin):
    metin = _THINK.sub('', metin or '')
    return metin.replace('<|im_end|>', '').replace('<|endoftext|>', '').strip()


def json_ayikla(metin):
    """model cevabindaki ilk JSON nesnesi (<think>...</think> atilir, json.JSONDecoder().raw_decode ile:
    karakter dizisindeki '{' / '}' parantez sayimini bozmaz); yoksa None"""
    metin = _temiz_cevap(metin)
    cozucu = json.JSONDecoder()
    bas = metin.find('{')
    while bas >= 0:
        try:
            veri, _ = cozucu.raw_decode(metin, bas)
            if isinstance(veri, dict):
                return veri
        except ValueError:
            pass
        bas = metin.find('{', bas + 1)
    return None


def json_kati(metin):
    """cevabin TAMAMI tek bir JSON nesnesi mi (<think> blogu ve bitis tokeni haric)? nesne ya da None"""
    try:
        veri = json.loads(_temiz_cevap(metin))
    except ValueError:
        return None
    return veri if isinstance(veri, dict) else None


def _sayi_mi(v):
    """gecerli JSON sayisi: bool degil, NaN / Inf degil"""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _deger_esit(alan, b, t):
    """alan bazli karsilastirma: koordinat 1e-6 toleransla, diger sayilar matematiksel esitlik (5 == 5.0),
    yazilar Turkce kucuk harf + bosluk kirpma (yer adinda Turkce karakter duyarli: odtü != odtu)"""
    if _sayi_mi(b):
        if not _sayi_mi(t):
            return False
        if alan in KOORDINAT_ALANLARI:
            return abs(float(b) - float(t)) <= KOORDINAT_TOLERANS
        return float(b) == float(t)
    if isinstance(b, str):
        return isinstance(t, str) and tr_kucuk(b.strip()) == tr_kucuk(t.strip())
    return b == t


def adim_esit(b, t):
    return isinstance(t, dict) and set(b) == set(t) and all(_deger_esit(k, b[k], t[k]) for k in b)


def adimlar_esit(beklenen, tahmin):
    return isinstance(tahmin, list) and len(beklenen) == len(tahmin) and all(
        adim_esit(b, t) for b, t in zip(beklenen, tahmin))


def kanonik(adimlar):
    """karsilastirma anahtari (geriye uyumluluk): sirali anahtarlar, YUVARLAMASIZ sayilar (koordinat
    toleransi icin adimlar_esit kullanilir), Turkce kucuk harf yazilar; bool / NaN / Inf -> None"""
    sonuc = []
    for a in adimlar:
        if not isinstance(a, dict):
            return None
        oge = []
        for k, v in sorted(a.items()):
            if isinstance(v, bool) or (isinstance(v, float) and not math.isfinite(v)):
                return None
            if isinstance(v, (int, float)):
                v = float(v)
            elif isinstance(v, str):
                v = tr_kucuk(v.strip())
            oge.append((k, v))
        sonuc.append(tuple(oge))
    return sonuc


def sema_hatasi(tahmin):
    """tahmin edilen adimlar canli semaya (ozet) uyuyor mu? sorun yoksa None"""
    if not isinstance(tahmin, list) or not 1 <= len(tahmin) <= 5:
        return 'adim listesi 1-5 olmali'
    for a in tahmin:
        if not isinstance(a, dict) or a.get('komut') not in SEMA:
            return f'bilinmeyen komut: {a.get("komut") if isinstance(a, dict) else a!r}'
        zorunlu, istege = SEMA[a['komut']]
        if set(zorunlu) - set(a):
            return f"{a['komut']}: eksik alan {sorted(set(zorunlu) - set(a))}"
        if set(a) - set(zorunlu) - set(istege) - {'komut'}:
            return f"{a['komut']}: fazla alan {sorted(set(a) - set(zorunlu) - set(istege) - {'komut'})}"
        for k, v in a.items():
            if k in SAYI_ALANLARI and not _sayi_mi(v):
                return f'{k} sayi degil (bool / NaN / Inf / yazi)'
        if 'yon' in a and a['yon'] not in YONLER:
            return f"gecersiz yon: {a['yon']}"
        if a['komut'] == 'git_yon' and not {'metre', 'saniye'} & set(a):
            return 'git_yon: metre ya da saniye gerekli'
    if any(a['komut'] == 'bilinmiyor' for a in tahmin) and len(tahmin) > 1:
        return 'bilinmiyor tek adim olmali'
    return None


def hata_turu(beklenen, cevap):
    """None (dogru) ya da hata turu"""
    veri = json_ayikla(cevap)
    if veri is None or not isinstance(veri.get('adimlar'), list) or not veri['adimlar']:
        return 'json_bozuk'
    tahmin = veri['adimlar']
    if kanonik(tahmin) is None or any(not isinstance(a, dict) for a in tahmin):
        return 'sema'
    if adimlar_esit(beklenen, tahmin):
        return None
    b_bil = beklenen[0]['komut'] == 'bilinmiyor'
    t_bil = any(a.get('komut') == 'bilinmiyor' for a in tahmin)
    if b_bil and not t_bil:
        return 'uydurma (bilinmiyor bekleniyordu)'
    if t_bil and not b_bil:
        return 'gereksiz bilinmiyor'
    if len(tahmin) != len(beklenen):
        return 'adim_sayisi'
    for i, (b, t) in enumerate(zip(beklenen, tahmin)):
        if b.get('komut') != t.get('komut'):
            if {b.get('komut'), t.get('komut')} == {'yere_git', 'yakin_yere_git'}:
                return 'yere_git/yakin_yere_git karisti'
            if {b.get('komut'), t.get('komut')} <= {'yuksel', 'irtifaya_cik', 'alcal', 'kalk', 'in'}:
                return 'goreli/mutlak irtifa'
            return 'komut'
        if b.get('yon') != t.get('yon'):
            onceki = beklenen[i - 1].get('yon') if i else None
            if b.get('yon') == 'ileri' and t.get('yon') == onceki:
                return 'yon sizintisi (onceki adimin yonu)'
            return 'yon'
        if set(b) != set(t):
            return 'alan (metre/saniye/hiz)'
        if 'ad' in b and not _deger_esit('ad', b['ad'], t.get('ad')):
            return 'yer_adi'
        if any(k in KOORDINAT_ALANLARI and not _deger_esit(k, b[k], t[k]) for k in b):
            return 'koordinat'
        if any(k in SAYI_ALANLARI and not _deger_esit(k, b[k], t[k]) for k in b):
            return 'sayi'
    return 'diger'


def _f1(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def _oran(a, b):
    return round(a / b, 4) if b else None


def metrikler(kayitlar, train_dizileri=frozenset()):
    """kayit: {'beklenen': [adim], 'cevap': str, 'meta': {...}} -> metrik sozlugu.
    Adim hizalamasi konumsaldir (ayni sirada ayni komut); P/R/F1 komut coklu kumesi uzerindendir."""
    n = len(kayitlar)
    say = Counter()
    tp, fp, fn = Counter(), Counter(), Counter()
    karisiklik = defaultdict(Counter)
    kirilim = defaultdict(lambda: [0, 0])
    for k in kayitlar:
        b, cevap, meta = k['beklenen'], k['cevap'], k.get('meta') or {}
        kati = json_kati(cevap)
        veri = json_ayikla(cevap)
        say['kati_json'] += kati is not None and isinstance(kati.get('adimlar'), list)
        tahmin = veri.get('adimlar') if veri and isinstance(veri.get('adimlar'), list) else None
        say['ayiklanan_json'] += tahmin is not None
        sema_ok = tahmin is not None and sema_hatasi(tahmin) is None
        say['sema'] += sema_ok
        dogru = tahmin is not None and adimlar_esit(b, tahmin)
        say['tam_eslesme'] += dogru
        t = [a for a in (tahmin or []) if isinstance(a, dict)]
        b_kom, t_kom = [a['komut'] for a in b], [a.get('komut') for a in t]
        say['niyet'] += b_kom == t_kom
        say['adim_sayisi'] += len(b) == len(t)
        b_bil, t_bil = b_kom == ['bilinmiyor'], 'bilinmiyor' in t_kom
        if b_bil:
            say['negatif'] += 1
            say['negatif_yakalanan'] += t_bil and len(t) == 1
            say['yanlis_kabul'] += bool(t) and not t_bil
        else:
            say['pozitif'] += 1
            say['yanlis_red'] += t_bil
        bc, tc = Counter(b_kom), Counter(t_kom)
        for kom in set(bc) | set(tc):
            ortak = min(bc[kom], tc[kom])
            tp[kom] += ortak
            fp[kom] += tc[kom] - ortak
            fn[kom] += bc[kom] - ortak
        for i in range(max(len(b), len(t))):
            karisiklik[b_kom[i] if i < len(b) else '∅'][t_kom[i] if i < len(t) else '∅'] += 1
        say['fazla_adim'] += len(t) > len(b)
        for ba, ta in zip(b, t):
            if ba['komut'] != ta.get('komut'):
                continue
            say['hizali_adim'] += 1
            alanlar = [x for x in ba if x != 'komut']
            say['slot'] += len(alanlar)
            say['slot_dogru'] += sum(x in ta and _deger_esit(x, ba[x], ta[x]) for x in alanlar)
            say['uydurma_param'] += bool(set(ta) - set(ba))
            say['eksik_param'] += bool(set(ba) - set(ta))
            if 'yon' in ba:
                say['yon'] += 1
                say['yon_dogru'] += ta.get('yon') == ba['yon']
            for x in ba:
                if x in SAYI_ALANLARI and x not in KOORDINAT_ALANLARI:
                    say['sayi'] += 1
                    say['sayi_dogru'] += x in ta and _deger_esit(x, ba[x], ta[x])
            if ba['komut'] == 'git_koordinat':
                say['koordinat'] += 1
                say['koordinat_dogru'] += all(x in ta and _deger_esit(x, ba[x], ta[x]) for x in KOORDINAT_ALANLARI)
        dizi = '>'.join(b_kom)
        anahtarlar = ['TOPLAM', f"adim:{len(b)}", f"kategori:{meta.get('kategori', meta.get('alt_kategori', '?'))}",
                      'gurultulu' if meta.get('gurultu') or meta.get('noise_source') not in (None, 'none') else 'temiz',
                      f"faz:{meta.get('faz', meta.get('eval_seti', '?'))}"]
        if meta.get('negatif_kategori'):
            anahtarlar.append(f"negatif:{meta['negatif_kategori']}")
        if len(b) > 1 and train_dizileri:
            anahtarlar.append('dizi:gorulen' if dizi in train_dizileri else 'dizi:gorulmemis')
        for a in anahtarlar:
            kirilim[a][0] += dogru
            kirilim[a][1] += 1
    komut_f1 = {}
    for kom in sorted(set(tp) | set(fp) | set(fn)):
        p, r, f = _f1(tp[kom], fp[kom], fn[kom])
        komut_f1[kom] = {'p': round(p, 4), 'r': round(r, 4), 'f1': round(f, 4), 'destek': tp[kom] + fn[kom]}
    gercek = [k for k in komut_f1 if komut_f1[k]['destek']]
    _, _, mikro = _f1(sum(tp.values()), sum(fp.values()), sum(fn.values()))
    return {
        'n': n,
        'kati_json_gecerlilik': _oran(say['kati_json'], n), 'ayiklanan_json_gecerlilik': _oran(say['ayiklanan_json'], n),
        'sema_gecerlilik': _oran(say['sema'], n), 'tam_eslesme': _oran(say['tam_eslesme'], n),
        'niyet_dogrulugu (komut dizisi)': _oran(say['niyet'], n), 'adim_sayisi_dogrulugu': _oran(say['adim_sayisi'], n),
        'komut_makro_f1': round(sum(komut_f1[k]['f1'] for k in gercek) / len(gercek), 4) if gercek else None,
        'komut_mikro_f1': round(mikro, 4), 'komut_prf': komut_f1,
        'slot_dogrulugu': _oran(say['slot_dogru'], say['slot']), 'yon_dogrulugu': _oran(say['yon_dogru'], say['yon']),
        'sayi_dogrulugu': _oran(say['sayi_dogru'], say['sayi']),
        'koordinat_dogrulugu': _oran(say['koordinat_dogru'], say['koordinat']),
        'negatif_recall': _oran(say['negatif_yakalanan'], say['negatif']),
        'FAR (bilinmiyor yerine komut)': _oran(say['yanlis_kabul'], say['negatif']),
        'FRR (komut yerine bilinmiyor)': _oran(say['yanlis_red'], say['pozitif']),
        'uydurma_parametre_orani': _oran(say['uydurma_param'], say['hizali_adim']),
        'eksik_parametre_orani': _oran(say['eksik_param'], say['hizali_adim']),
        'fazla_adim_orani': _oran(say['fazla_adim'], n),
        'kirilim': {k: (v[0], v[1]) for k, v in sorted(kirilim.items())},
        'karisiklik': {b: dict(v) for b, v in sorted(karisiklik.items())},
    }


def hata_kaydi(girdi, beklenen, cevap, meta, hata):
    """hata JSONL satiri"""
    veri = json_ayikla(cevap)
    return {'input': girdi, 'expected': beklenen, 'predicted': veri.get('adimlar') if veri else None,
            'raw_output': (cevap or '').strip(), 'error_type': hata,
            'category': meta.get('kategori', meta.get('alt_kategori')),
            'negative_category': meta.get('negatif_kategori'), 'noise_type': meta.get('gurultu') or None,
            'noise_source': meta.get('noise_source'), 'step_count': len(beklenen),
            'source_phase': meta.get('faz', meta.get('eval_seti'))}


def ozetle(sonuclar):
    """[(grup_anahtarlari, hata)] -> tablo verisi"""
    toplam, dogru = Counter(), Counter()
    for anahtarlar, hata in sonuclar:
        for k in anahtarlar:
            toplam[k] += 1
            dogru[k] += hata is None
    return {k: (dogru[k], toplam[k]) for k in sorted(toplam, key=str)}


# --------------------------------------------------------------------------- GPU kismi
def kur():
    subprocess.run(f'{sys.executable} -m pip install --no-cache-dir '
                   '"unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"', shell=True, check=True)
    subprocess.run(f'{sys.executable} -m pip install --no-cache-dir --no-deps trl peft accelerate bitsandbytes',
                   shell=True, check=True)


def prompt_metni(tokenizer, kullanici):
    return tokenizer.apply_chat_template(
        [{'role': 'system', 'content': KISA_SISTEM_PROMPT}, {'role': 'user', 'content': kullanici}],
        tokenize=False, add_generation_prompt=True, enable_thinking=False)


def veri_kumesi(tokenizer, satirlar, max_len):
    from datasets import Dataset
    metinler = [prompt_metni(tokenizer, s['messages'][1]['content']) + s['messages'][2]['content'] + '<|im_end|>'
                for s in satirlar]
    assert metinler[0].count(YANIT_BASI) == 1, 'sohbet sablonu beklenen <think></think> blogunu uretmedi'
    uzunluk = [len(tokenizer(m, add_special_tokens=False)['input_ids']) for m in metinler]
    kesilen = sum(u > max_len for u in uzunluk)
    print(f'   token: en uzun {max(uzunluk)}, ortalama {sum(uzunluk) / len(uzunluk):.0f}, '
          f'{max_len} üstü (kesilecek) {kesilen}')
    if kesilen:
        raise SystemExit(f'❌ {kesilen} örnek max_seq_length={max_len} sınırını aşıyor: --max-seq-length artır')
    return Dataset.from_list([{'text': m} for m in metinler])


def uret_cevaplar(model, tokenizer, girdiler, toplu=64, max_yeni=192):  # max_yeni: --max-yeni (192)
    """toplu, acgozlu (greedy) cozumleme; sol dolgu"""
    import torch
    tokenizer.padding_side = 'left'
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    cevaplar = []
    for i in range(0, len(girdiler), toplu):
        parti = [prompt_metni(tokenizer, g) for g in girdiler[i:i + toplu]]
        kod = tokenizer(parti, return_tensors='pt', padding=True, add_special_tokens=False).to(model.device)
        with torch.no_grad():
            cikti = model.generate(**kod, max_new_tokens=max_yeni, do_sample=False, use_cache=True,
                                   pad_token_id=tokenizer.pad_token_id)
        for satir in cikti[:, kod['input_ids'].shape[1]:]:
            cevaplar.append(tokenizer.decode(satir, skip_special_tokens=True))
        print(f'   … {min(i + toplu, len(girdiler))}/{len(girdiler)}', end='\r')
    print()
    return cevaplar


def el_yazisi_setleri(args):
    """elle yazilmis test setleri + normalize.py (ayni commit) -> [(kategori, normalize girdi, beklenen)]"""
    import importlib.util
    dizin = os.path.join(args.calisma, 'el_yazisi')
    os.makedirs(dizin, exist_ok=True)
    try:
        yollar = {}
        for yol in EL_YAZISI + [NORMALIZE_YOLU]:
            yerel = os.path.join(dizin, os.path.basename(yol))
            kaynak = os.path.join(args.depo_kok, yol) if args.depo_kok else None
            if kaynak and os.path.exists(kaynak):
                shutil.copy(kaynak, yerel)
            elif not os.path.exists(yerel):
                # Faz 6.1 henuz commit'lenmemisse el yazisi setler Faz 6 commit'inden alinir (--depo-kok onerilir)
                urllib.request.urlretrieve(ham_url(veri_sha(args) or VERI_SHA, yol, args.depo), yerel)
            yollar[yol] = yerel
        spec = importlib.util.spec_from_file_location('drone_normalize', yollar[NORMALIZE_YOLU])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:  # noqa: BLE001 (istege bagli olcum)
        print(f'⚠️  el yazısı setler alınamadı: {e}')
        return []
    ornekler, gorulen = [], set()
    for yol in EL_YAZISI:
        for o in jsonl_oku(yollar[yol]):
            norm = mod.normalize(o['metin'])
            if norm not in gorulen:
                gorulen.add(norm)
                ornekler.append((f'el_yazisi:{os.path.basename(yol)}', norm, o['beklenen']['adimlar']))
    return ornekler


def eval_setlerini_oku(veri_dizin, args):
    """Faz 6.1 evaluation_sets/*.jsonl -> {ad: [satir]} (yol == 'acil' maddeler LLM'e gitmez: ayri sayilir)"""
    sonuc = {}
    for ad in VERI_SURUMLERI[args.veri]['eval_setleri']:
        yol = os.path.join(veri_dizin, 'evaluation_sets', f'{ad}.jsonl')
        if os.path.exists(yol):
            sonuc[ad] = jsonl_oku(yol)
    return sonuc


def _olc(model, tokenizer, args, satirlar, train_dizileri, hata_yolu=None):
    """[(girdi, beklenen, meta)] -> (metrikler, ozet, hata_kayitlari)"""
    cevaplar = uret_cevaplar(model, tokenizer, [g for g, _, _ in satirlar], args.olcum_toplu, args.max_yeni)
    kayitlar, sonuclar, hatalar = [], [], []
    for (girdi, b, meta), c in zip(satirlar, cevaplar):
        hata = hata_turu(b, c)
        kayitlar.append({'beklenen': b, 'cevap': c, 'meta': meta})
        sonuclar.append((('TOPLAM', f"kategori:{meta.get('kategori', meta.get('alt_kategori'))}"), hata))
        if hata:
            hatalar.append(hata_kaydi(girdi, b, c, meta, hata))
    if hata_yolu:
        with open(hata_yolu, 'w', encoding='utf-8') as f:
            for h in hatalar:
                f.write(json.dumps(h, ensure_ascii=False) + '\n')
    return metrikler(kayitlar, train_dizileri), ozetle(sonuclar), hatalar


def degerlendir(model, tokenizer, args, test, eval_setleri=None, train_dizileri=frozenset(), ad='drone'):
    """canli testler + test.jsonl + evaluation_sets + el yazisi setler -> rapor sozlugu; hata JSONL'leri cikti'ya"""
    from unsloth import FastLanguageModel
    FastLanguageModel.for_inference(model)
    os.makedirs(args.cikti, exist_ok=True)
    rapor = {}

    print('🧪 Canlı doğrulama cümleleri')
    cevaplar = uret_cevaplar(model, tokenizer, [g for _, g, _ in CANLI_TESTLER], args.olcum_toplu, args.max_yeni)
    canli = []
    for (kat, girdi, beklenen), cevap in zip(CANLI_TESTLER, cevaplar):
        hata = hata_turu(beklenen, cevap)
        canli.append({'kategori': kat, 'girdi': girdi, 'cevap': cevap.strip(), 'hata': hata})
        print(f"   {'✅' if hata is None else '❌'} [{kat}] {girdi}\n      → {cevap.strip()}"
              + (f'   ({hata})' if hata else ''))
    rapor['canli'] = canli
    rapor['canli_ozet'] = ozetle([((c['kategori'], 'TOPLAM'), c['hata']) for c in canli])

    if test:
        print(f'🧪 test.jsonl ({len(test)} örnek)')
        satirlar = [(s['messages'][1]['content'], json.loads(s['messages'][2]['content'])['adimlar'], s.get('meta', {}))
                    for s in test]
        m, ozet, hatalar = _olc(model, tokenizer, args, satirlar, train_dizileri,
                                os.path.join(args.cikti, f'{ad}-hatalar-test.jsonl'))
        rapor['test_metrik'] = m
        rapor['test_ozet'] = m['kirilim']
        rapor['test_hata_turleri'] = Counter(h['error_type'] for h in hatalar).most_common()
        rapor['test_hatalar'] = hatalar

    for set_ad, liste in (eval_setleri or {}).items():
        llm = [s for s in liste if s.get('meta', {}).get('yol', 'llm') == 'llm']
        if not llm:
            continue
        print(f'🧪 evaluation_sets/{set_ad} ({len(llm)} madde; {len(liste) - len(llm)} acil yol maddesi LLM dışı)')
        satirlar = [(s['messages'][1]['content'], json.loads(s['messages'][2]['content'])['adimlar'], s['meta'])
                    for s in llm]
        m, _, hatalar = _olc(model, tokenizer, args, satirlar, train_dizileri,
                             os.path.join(args.cikti, f'{ad}-hatalar-{set_ad}.jsonl'))
        rapor.setdefault('eval_setleri', {})[set_ad] = {'metrik': m, 'hata_turleri': Counter(
            h['error_type'] for h in hatalar).most_common(), 'acil_yol_haric': len(liste) - len(llm)}

    el = el_yazisi_setleri(args) if not args.el_yazisi_atla else []
    if el:
        print(f'🧪 Elle yazılmış test setleri ({len(el)} cümle, yalnız LLM)')
        satirlar = [(g, b, {'kategori': k, 'faz': 'el_yazisi'}) for k, g, b in el]
        m, ozet, hatalar = _olc(model, tokenizer, args, satirlar, train_dizileri,
                                os.path.join(args.cikti, f'{ad}-hatalar-el_yazisi.jsonl'))
        rapor['el_yazisi_metrik'] = m
        rapor['el_yazisi_ozet'] = ozet
        rapor['el_yazisi_hatalar'] = hatalar
    return rapor


ANA_METRIKLER = ('n', 'kati_json_gecerlilik', 'ayiklanan_json_gecerlilik', 'sema_gecerlilik', 'tam_eslesme',
                 'niyet_dogrulugu (komut dizisi)', 'adim_sayisi_dogrulugu', 'komut_makro_f1', 'komut_mikro_f1',
                 'slot_dogrulugu', 'yon_dogrulugu', 'sayi_dogrulugu', 'koordinat_dogrulugu', 'negatif_recall',
                 'FAR (bilinmiyor yerine komut)', 'FRR (komut yerine bilinmiyor)', 'uydurma_parametre_orani',
                 'eksik_parametre_orani', 'fazla_adim_orani')


def rapor_yaz(rapor, args, yol_md, yol_json, ek=None):
    def tablo(baslik, ozet):
        satirlar = [f'\n## {baslik}\n', '| grup | doğru | toplam | doğruluk |', '|---|---|---|---|']
        for k, (d, t) in ozet.items():
            satirlar.append(f'| {k} | {d} | {t} | {100 * d / t:.1f}% |')
        return '\n'.join(satirlar) + '\n'

    def metrik_tablosu(baslik, m):
        satirlar = [f'\n## {baslik}\n', '| metrik | değer |', '|---|---|']
        satirlar += [f'| {k} | {m.get(k)} |' for k in ANA_METRIKLER]
        satirlar += ['', '| komut | P | R | F1 | destek |', '|---|---|---|---|---|']
        satirlar += [f"| {k} | {v['p']} | {v['r']} | {v['f1']} | {v['destek']} |" for k, v in m['komut_prf'].items()]
        return '\n'.join(satirlar) + '\n'

    with open(yol_json, 'w', encoding='utf-8') as f:
        json.dump({**rapor, 'ayarlar': vars(args), **(ek or {})}, f, ensure_ascii=False, indent=1, default=str)
    with open(yol_md, 'w', encoding='utf-8') as f:
        f.write(f'# {args.veri} eğitim raporu: {args.model}\n\n')
        for k, v in (ek or {}).items():
            f.write(f'- **{k}**: {v}\n')
        f.write(tablo('Canlı doğrulama cümleleri', rapor.get('canli_ozet', {})))
        for c in rapor.get('canli', []):
            if c['hata']:
                f.write(f"- ❌ `{c['girdi']}` → `{c['cevap']}` ({c['hata']})\n")
        if 'test_metrik' in rapor:
            f.write(metrik_tablosu('test.jsonl metrikleri', rapor['test_metrik']))
            f.write(tablo('test.jsonl tam doğruluk kırılımları (exact match)', rapor['test_ozet']))
            f.write('\n## Hata türleri (test.jsonl)\n\n| tür | adet |\n|---|---|\n')
            for tur, n in rapor['test_hata_turleri']:
                f.write(f'| {tur} | {n} |\n')
            f.write('\n### İlk 40 hata (tamamı: *-hatalar-test.jsonl)\n\n')
            for h in rapor['test_hatalar'][:40]:
                f.write(f"- [{h['error_type']}] `{h['input']}`\n  - beklenen `{h['expected']}`\n"
                        f"  - cevap `{h['raw_output']}`\n")
        for set_ad, v in rapor.get('eval_setleri', {}).items():
            f.write(metrik_tablosu(f'evaluation_sets/{set_ad}', v['metrik']))
        if 'el_yazisi_metrik' in rapor:
            f.write(metrik_tablosu('Elle yazılmış test setleri (yalnız LLM)', rapor['el_yazisi_metrik']))


def egit(args):
    import torch
    from transformers import EarlyStoppingCallback
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel, is_bfloat16_supported
    from unsloth.chat_templates import train_on_responses_only

    ayar = {**MODEL_AYARLARI.get(args.model, MODEL_AYARLARI['Qwen/Qwen3-0.6B'])}
    for k in ayar:
        if getattr(args, k) is not None:
            ayar[k] = getattr(args, k)
    print(f'⚙️  {args.model} | {ayar} | GPU: {torch.cuda.get_device_name(0)}')

    veri_dizin = veri_hazirla(args)
    bolum = {b: jsonl_oku(os.path.join(veri_dizin, f'{b}.jsonl')) for b in ('train', 'val', 'test')}
    for b, satirlar in bolum.items():
        print(f'✅ {b}: {len(satirlar)} örnek {dict(veri_dogrula(satirlar, b))}')
    eval_setleri = eval_setlerini_oku(veri_dizin, args)
    if eval_setleri:
        print(f'✅ evaluation_sets: { {k: len(v) for k, v in eval_setleri.items()} }')
    # gorulen / gorulmemis komut dizisi kirilimi icin
    train_dizileri = frozenset('>'.join(a['komut'] for a in json.loads(s['messages'][2]['content'])['adimlar'])
                               for s in bolum['train'])

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.sadece_degerlendir or args.model, max_seq_length=args.max_seq_length,
        dtype=None, load_in_4bit=False)
    if not args.sadece_degerlendir:
        model = FastLanguageModel.get_peft_model(
            model, r=ayar['lora_r'], lora_alpha=ayar['lora_r'], lora_dropout=0, bias='none',
            target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'],
            use_gradient_checkpointing='unsloth', random_state=args.tohum)
        model.print_trainable_parameters()

        train = bolum['train'][:args.hizli * ayar['batch'] * ayar['birikim']] if args.hizli else bolum['train']
        train_ds = veri_kumesi(tokenizer, train, args.max_seq_length)
        val_ds = veri_kumesi(tokenizer, bolum['val'][:512] if args.hizli else bolum['val'], args.max_seq_length)
        adim_epoch = max(1, len(train_ds) // (ayar['batch'] * ayar['birikim']))
        eval_adim = max(20, adim_epoch // 10)
        print(f'📐 epoch başına {adim_epoch} adım, eval/save her {eval_adim} adımda')

        trainer = SFTTrainer(
            model=model, tokenizer=tokenizer, train_dataset=train_ds, eval_dataset=val_ds,
            callbacks=[EarlyStoppingCallback(early_stopping_patience=args.erken_durdur)] if args.erken_durdur else [],
            args=SFTConfig(
                dataset_text_field='text', max_length=args.max_seq_length, packing=False,
                per_device_train_batch_size=ayar['batch'], per_device_eval_batch_size=ayar['batch'] * 2,
                gradient_accumulation_steps=ayar['birikim'], num_train_epochs=1 if args.hizli else ayar['epoch'],
                learning_rate=ayar['lr'], warmup_ratio=0.05, lr_scheduler_type='cosine', weight_decay=0.01,
                max_grad_norm=1.0, optim='adamw_8bit', fp16=not is_bfloat16_supported(),
                bf16=is_bfloat16_supported(), logging_steps=25, eval_strategy='steps', eval_steps=eval_adim,
                save_strategy='steps', save_steps=eval_adim, save_total_limit=2, load_best_model_at_end=True,
                metric_for_best_model='eval_loss', greater_is_better=False, seed=args.tohum,
                output_dir=os.path.join(args.calisma, 'checkpoints'), report_to='none', dataset_num_proc=2))
        trainer = train_on_responses_only(trainer, instruction_part='<|im_start|>user\n', response_part=YANIT_BASI)
        etiket = [t for t in trainer.train_dataset[0]['labels'] if t != -100]
        hedef = tokenizer.decode(etiket)
        print('🎯 Kayıp hesaplanan kısım:', hedef)
        assert etiket and hedef.lstrip().startswith('{"adimlar"') and 'system' not in hedef, 'maskeleme hatası'

        bas = time.time()
        sonuc = trainer.train()
        egitim_dk = (time.time() - bas) / 60
        en_iyi = trainer.state.best_model_checkpoint
        print(f'✅ Eğitim bitti: {egitim_dk:.1f} dk, en iyi checkpoint: {en_iyi}')
    else:
        sonuc, egitim_dk, en_iyi = None, 0, '-'

    test = bolum['test'][:300] if args.hizli else bolum['test']
    ad = args.ad or f"drone-{args.model.split('/')[-1].lower()}-{args.veri.replace('_', '')}"
    os.makedirs(args.cikti, exist_ok=True)
    rapor = degerlendir(model, tokenizer, args, test, eval_setleri, train_dizileri, ad)
    ek = {'veri': f'{args.veri} @ ' + (args.veri_dizin or f'{args.depo}@{veri_sha(args)}'),
          'eğitim süresi (dk)': f'{egitim_dk:.1f}',
          'test doğruluğu': '{}/{}'.format(*rapor['test_ozet']['TOPLAM']) if 'test_ozet' in rapor else '-',
          'son eğitim kaybı': f"{sonuc.training_loss:.4f}" if sonuc else '-',
          'en iyi checkpoint (val eval_loss)': en_iyi}
    rapor_yaz(rapor, args, os.path.join(args.cikti, f'{ad}-rapor.md'), os.path.join(args.cikti, f'{ad}-rapor.json'), ek)

    if args.sadece_degerlendir:
        return
    lora = os.path.join(args.calisma, 'lora')
    model.save_pretrained(lora)
    tokenizer.save_pretrained(lora)
    shutil.make_archive(os.path.join(args.cikti, f'{ad}-lora'), 'zip', lora)
    if args.gguf:
        gguf_aktar(model, tokenizer, args, ad)
    print(f"\n✅ HAZIR → {args.cikti}\n{subprocess.run(['ls', '-lh', args.cikti], capture_output=True, text=True).stdout}")


def gguf_aktar(model, tokenizer, args, ad):
    """Q8_0 ve Q4_K_M GGUF; ara dosyalar calisma dizininde kalir (cikti sismesin)"""
    gecici = os.path.join(args.calisma, 'gguf')
    yontemler = [q.strip().lower() for q in args.gguf.split(',') if q.strip()]
    print(f'⏳ GGUF: {yontemler}')
    model.save_pretrained_gguf(gecici, tokenizer, quantization_method=yontemler)
    bulunan = glob.glob(os.path.join(args.calisma, '**', '*.gguf'), recursive=True) + glob.glob('*.gguf')
    for q in yontemler:
        aday = [y for y in bulunan if q in os.path.basename(y).lower()]
        if not aday:
            print(f'⚠️  {q} GGUF bulunamadı')
            continue
        hedef = os.path.join(args.cikti, f'{ad}.{q.upper()}.gguf')
        shutil.move(aday[0], hedef)
        print(f'   → {hedef}')


def arguman_ayristir(argv=None):
    kaggle = os.path.isdir('/kaggle/working')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', default='Qwen/Qwen3-0.6B', help='Qwen/Qwen3-0.6B ya da Qwen/Qwen3-1.7B')
    ap.add_argument('--depo', default=DEPO)
    ap.add_argument('--veri', choices=sorted(VERI_SURUMLERI), default='faz6',
                    help='veri sürümü: faz6 (data_faz6) ya da faz6_1 (data_faz6_1 + evaluation_sets)')
    ap.add_argument('--sha', help='veri setinin commit SHA\'sı (varsayılan: sürümün doğrulanmış commit\'i)')
    ap.add_argument('--veri-dizin', help='indirmek yerine yerel veri dizini (data_faz6 / data_faz6_1)')
    ap.add_argument('--depo-kok', help='depo klonluysa kökü (el yazısı setler indirilmez)')
    ap.add_argument('--calisma', default='/tmp/drone_faz6', help='ara dosyalar (checkpoint, gguf ara çıktıları)')
    ap.add_argument('--cikti', default='/kaggle/working' if kaggle else 'cikti_faz6')
    ap.add_argument('--ad', help='çıktı dosya adı öneki (varsayılan drone-<model>-faz6)')
    ap.add_argument('--max-seq-length', type=int, default=384)
    ap.add_argument('--max-yeni', type=int, default=192, help='ölçümde en fazla üretilecek token (max_new_tokens)')
    ap.add_argument('--lr', type=float)
    ap.add_argument('--epoch', type=float)
    ap.add_argument('--lora-r', dest='lora_r', type=int)
    ap.add_argument('--batch', type=int, help='cihaz başına yığın')
    ap.add_argument('--birikim', type=int, help='gradient accumulation')
    ap.add_argument('--erken-durdur', type=int, default=4, help='eval_loss iyileşmezse kaç değerlendirme sonra dur')
    ap.add_argument('--gguf', default='q8_0,q4_k_m', help='boş bırak: GGUF üretme')
    ap.add_argument('--olcum-toplu', type=int, default=64)
    ap.add_argument('--el-yazisi-atla', action='store_true')
    ap.add_argument('--sadece-degerlendir', metavar='LORA_DIZINI')
    ap.add_argument('--hizli', type=int, nargs='?', const=200, default=0, help='duman testi: N adım')
    ap.add_argument('--tohum', type=int, default=42)
    ap.add_argument('--kur', action='store_true', help='önce unsloth / trl kur')
    return ap.parse_args(argv)


def main(argv=None):
    args = arguman_ayristir(argv)
    os.makedirs(args.calisma, exist_ok=True)
    if args.kur:
        kur()
    egit(args)


if __name__ == '__main__':
    main()
