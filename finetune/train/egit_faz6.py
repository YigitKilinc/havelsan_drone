#!/usr/bin/env python3
"""Faz 6 cloud fine-tune: Qwen3-0.6B (ya da 1.7B) + Unsloth 16-bit LoRA -> test raporu -> GGUF (Q8_0, Q4_K_M)

Kaggle / Colab / herhangi bir CUDA makinesinde tek dosya olarak calisir; depoyu klonlamak gerekmez.

    pip install "unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"   # bir kez (ya da --kur)
    python3 egit_faz6.py                                  # Qwen3-0.6B, varsayilan hiperparametreler
    python3 egit_faz6.py --model Qwen/Qwen3-1.7B          # 1.7B (lr / epoch otomatik ayarlanir)
    python3 egit_faz6.py --veri-dizin finetune/train/data_faz6   # depo klonluysa yerel veri
    python3 egit_faz6.py --sadece-degerlendir cikti_faz6/lora    # egitilmis adaptoru yeniden olc
    python3 egit_faz6.py --hizli                          # 200 adimlik duman testi (kurulumu dogrular)

Akis:
  1. veri      : data_faz6 {train,val,test}.jsonl sabit commit'ten indirilir, SHA-256 ile dogrulanir
  2. kontrol   : sistem prompt'u, json cevaplar, token uzunlugu (max_seq_length=384: 5 adimli zincir kesilmez)
  3. egitim    : Unsloth 16-bit LoRA, enable_thinking=False, yalniz cevapta kayip (train_on_responses_only),
                 cosine lr, warmup %5, eval/save her ~%10 epoch, en iyi val checkpoint'i yuklenir
  4. olcum     : canli dogrulama cumleleri (yonsuz 'ilerle', 4-5 adimli karsit yonlu zincir, yere_git vs
                 yakin_yere_git, bilinmiyor) + test.jsonl tam dogruluk + hata turu dokumu + el yazisi setler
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
import urllib.request
from collections import Counter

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
EL_YAZISI = ['recordings/cumleler.jsonl', 'ros2_ws/src/command_parser/data/metin_test_seti.jsonl']
NORMALIZE_YOLU = 'ros2_ws/src/command_parser/command_parser/normalize.py'

# modele gore varsayilanlar (komut satiri her birini ezebilir)
MODEL_AYARLARI = {
    'Qwen/Qwen3-0.6B': dict(lr=2e-4, epoch=3, lora_r=32, batch=16, birikim=2),
    'Qwen/Qwen3-1.7B': dict(lr=1e-4, epoch=2, lora_r=32, batch=16, birikim=2),
}
SAYI_ALANLARI = ('metre', 'irtifa_m', 'derece', 'enlem', 'boylam', 'saniye', 'mps', 'hiz')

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


def veri_hazirla(args):
    """data_faz6'yi indirir (ya da yerelden alir) ve ozetini dogrular; dizin dondurur"""
    if args.veri_dizin:
        return args.veri_dizin
    hedef = os.path.join(args.calisma, 'data_faz6')
    os.makedirs(hedef, exist_ok=True)
    for ad in ('train.jsonl', 'val.jsonl', 'test.jsonl'):
        yol = os.path.join(hedef, ad)
        if not os.path.exists(yol):
            print(f'⬇️  {ham_url(args.sha, f"{VERI_YOLU}/{ad}", args.depo)}')
            urllib.request.urlretrieve(ham_url(args.sha, f'{VERI_YOLU}/{ad}', args.depo), yol)
        beklenen = DOSYA_SHA256.get(ad)
        if beklenen and args.sha == VERI_SHA and sha256(yol) != beklenen:
            raise SystemExit(f'❌ {ad} SHA-256 uyusmuyor: veri beklenen surum degil ({args.sha})')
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
def json_ayikla(metin):
    """model cevabindaki ilk {...} json'u; yoksa None"""
    metin = metin.strip()
    bas = metin.find('{')
    if bas < 0:
        return None
    derinlik = 0
    for i in range(bas, len(metin)):
        if metin[i] == '{':
            derinlik += 1
        elif metin[i] == '}':
            derinlik -= 1
            if derinlik == 0:
                try:
                    return json.loads(metin[bas:i + 1])
                except ValueError:
                    return None
    return None


def kanonik(adimlar):
    """karsilastirma: sirali anahtarlar, 3 basamak yuvarlanmis sayilar, kucuk harf yer adi"""
    sonuc = []
    for a in adimlar:
        if not isinstance(a, dict):
            return None
        oge = []
        for k, v in sorted(a.items()):
            if isinstance(v, bool):
                return None
            if isinstance(v, (int, float)):
                v = round(float(v), 3)
            elif isinstance(v, str):
                v = v.strip().lower()
            oge.append((k, v))
        sonuc.append(tuple(oge))
    return sonuc


def hata_turu(beklenen, cevap):
    """None (dogru) ya da hata turu"""
    veri = json_ayikla(cevap)
    if veri is None or not isinstance(veri.get('adimlar'), list) or not veri['adimlar']:
        return 'json_bozuk'
    tahmin = veri['adimlar']
    if kanonik(tahmin) is None:
        return 'sema'
    if kanonik(tahmin) == kanonik(beklenen):
        return None
    b_bil = beklenen[0]['komut'] == 'bilinmiyor'
    t_bil = any(isinstance(a, dict) and a.get('komut') == 'bilinmiyor' for a in tahmin)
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
        if b.get('ad', '').lower() != str(t.get('ad', '')).strip().lower():
            return 'yer_adi'
        if any(round(float(b[k]), 3) != round(float(t[k]), 3) for k in SAYI_ALANLARI if k in b):
            return 'sayi'
    return 'diger'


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


def uret_cevaplar(model, tokenizer, girdiler, toplu=64, max_yeni=192):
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
                urllib.request.urlretrieve(ham_url(args.sha, yol, args.depo), yerel)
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


def degerlendir(model, tokenizer, args, test):
    """canli testler + test.jsonl + el yazisi setler -> rapor sozlugu"""
    from unsloth import FastLanguageModel
    FastLanguageModel.for_inference(model)
    rapor = {}

    print('🧪 Canlı doğrulama cümleleri')
    cevaplar = uret_cevaplar(model, tokenizer, [g for _, g, _ in CANLI_TESTLER], args.olcum_toplu)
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
        beklenenler = [json.loads(s['messages'][2]['content'])['adimlar'] for s in test]
        cevaplar = uret_cevaplar(model, tokenizer, [s['messages'][1]['content'] for s in test], args.olcum_toplu)
        sonuclar, hatalar = [], []
        for s, b, c in zip(test, beklenenler, cevaplar):
            hata = hata_turu(b, c)
            meta = s.get('meta', {})
            anahtarlar = ('TOPLAM', f"faz:{meta.get('faz')}", f"kategori:{meta.get('kategori')}",
                          f"adim:{len(b)}", 'gurultulu' if meta.get('gurultu') else 'temiz')
            sonuclar.append((anahtarlar, hata))
            if hata:
                hatalar.append({'girdi': s['messages'][1]['content'], 'beklenen': s['messages'][2]['content'],
                                'cevap': c.strip(), 'hata': hata, 'kategori': meta.get('kategori')})
        rapor['test_ozet'] = ozetle(sonuclar)
        rapor['test_hata_turleri'] = Counter(h['hata'] for h in hatalar).most_common()
        rapor['test_hatalar'] = hatalar

    el = el_yazisi_setleri(args) if not args.el_yazisi_atla else []
    if el:
        print(f'🧪 Elle yazılmış test setleri ({len(el)} cümle, yalnız LLM)')
        cevaplar = uret_cevaplar(model, tokenizer, [g for _, g, _ in el], args.olcum_toplu)
        sonuc = [((k, 'TOPLAM'), hata_turu(b, c)) for (k, _, b), c in zip(el, cevaplar)]
        rapor['el_yazisi_ozet'] = ozetle(sonuc)
        rapor['el_yazisi_hatalar'] = [{'girdi': g, 'beklenen': b, 'cevap': c.strip(), 'hata': h}
                                      for (_, g, b), c, (_, h) in zip(el, cevaplar, sonuc) if h]
    return rapor


def rapor_yaz(rapor, args, yol_md, yol_json, ek=None):
    def tablo(baslik, ozet):
        satirlar = [f'\n## {baslik}\n', '| grup | doğru | toplam | doğruluk |', '|---|---|---|---|']
        for k, (d, t) in ozet.items():
            satirlar.append(f'| {k} | {d} | {t} | {100 * d / t:.1f}% |')
        return '\n'.join(satirlar) + '\n'

    with open(yol_json, 'w', encoding='utf-8') as f:
        json.dump({**rapor, 'ayarlar': vars(args), **(ek or {})}, f, ensure_ascii=False, indent=1, default=str)
    with open(yol_md, 'w', encoding='utf-8') as f:
        f.write(f'# Faz 6 eğitim raporu: {args.model}\n\n')
        for k, v in (ek or {}).items():
            f.write(f'- **{k}**: {v}\n')
        f.write(tablo('Canlı doğrulama cümleleri', rapor.get('canli_ozet', {})))
        for c in rapor.get('canli', []):
            if c['hata']:
                f.write(f"- ❌ `{c['girdi']}` → `{c['cevap']}` ({c['hata']})\n")
        if 'test_ozet' in rapor:
            f.write(tablo('test.jsonl tam doğruluk (exact match)', rapor['test_ozet']))
            f.write('\n## Hata türleri (test.jsonl)\n\n| tür | adet |\n|---|---|\n')
            for tur, n in rapor['test_hata_turleri']:
                f.write(f'| {tur} | {n} |\n')
            f.write('\n### İlk 40 hata\n\n')
            for h in rapor['test_hatalar'][:40]:
                f.write(f"- [{h['hata']}] `{h['girdi']}`\n  - beklenen `{h['beklenen']}`\n  - cevap `{h['cevap']}`\n")
        if 'el_yazisi_ozet' in rapor:
            f.write(tablo('Elle yazılmış test setleri (yalnız LLM)', rapor['el_yazisi_ozet']))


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
        print(f'✅ Eğitim bitti: {egitim_dk:.1f} dk, en iyi checkpoint: {trainer.state.best_model_checkpoint}')
    else:
        sonuc, egitim_dk = None, 0

    test = bolum['test'][:300] if args.hizli else bolum['test']
    rapor = degerlendir(model, tokenizer, args, test)
    ad = args.ad or f"drone-{args.model.split('/')[-1].lower()}-faz6"
    os.makedirs(args.cikti, exist_ok=True)
    ek = {'veri': f'{args.depo}@{args.sha}' if not args.veri_dizin else args.veri_dizin,
          'eğitim süresi (dk)': f'{egitim_dk:.1f}',
          'test doğruluğu': '{}/{}'.format(*rapor['test_ozet']['TOPLAM']) if 'test_ozet' in rapor else '-',
          'son eğitim kaybı': f"{sonuc.training_loss:.4f}" if sonuc else '-'}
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
    ap.add_argument('--sha', default=VERI_SHA, help='veri setinin commit SHA\'sı (varsayılan: doğrulanmış sürüm)')
    ap.add_argument('--veri-dizin', help='indirmek yerine yerel data_faz6 dizini')
    ap.add_argument('--depo-kok', help='depo klonluysa kökü (el yazısı setler indirilmez)')
    ap.add_argument('--calisma', default='/tmp/drone_faz6', help='ara dosyalar (checkpoint, gguf ara çıktıları)')
    ap.add_argument('--cikti', default='/kaggle/working' if kaggle else 'cikti_faz6')
    ap.add_argument('--ad', help='çıktı dosya adı öneki (varsayılan drone-<model>-faz6)')
    ap.add_argument('--max-seq-length', type=int, default=384)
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
