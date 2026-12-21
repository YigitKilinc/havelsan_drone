"""Faz 6.1 raporlari ve kabul kapilari

Yazilanlar (data_faz6_1/): quality_report.json, dagilim.md, manifest.json, checksums.sha256,
evaluation_sets/*.jsonl. Kabul kapilarindan biri bile tutmazsa hata listesi doner (uret.py cikis kodu 1).
"""
import hashlib
import json
import os
import platform
import subprocess

from ...ortak import FINETUNE, KOK, jsonl_yaz
from ..faz6.dogrula import canli_dogrula, satir_hatasi
from . import denetim, eval_setleri, sizinti

BOLUMLER = sizinti.BOLUMLER
BASELINE = os.path.join(FINETUNE, 'train', 'data_faz6')
SURUM = 'faz6_1'
# kabul araliklari (FAZ6_1 gorev tanimi)
NEGATIF_ARALIK = (0.17, 0.22)   # train
ILERI_ARALIK = (28.0, 36.0)     # git_yon yuzdesi
KARAKTER_SINIRI = 400           # max_seq_length=384 token icin kaba ust sinir (gercek sayim: token_uzunlugu.py)
MODULLER = ('__init__.py', 'akis.py', 'anlam.py', 'denetim.py', 'eval_setleri.py', 'gurultu.py', 'negatifler.py',
            'rapor.py', 'sablonlar.py', 'sizinti.py', 'uret.py', 'token_uzunlugu.py')


def sha256(yol):
    h = hashlib.sha256()
    with open(yol, 'rb') as f:
        for parca in iter(lambda: f.read(1 << 20), b''):
            h.update(parca)
    return h.hexdigest()


def _git(*arg):
    try:
        return subprocess.run(['git', '-C', KOK, *arg], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def kabul_kapilari(q, eval_bilgi):
    """{kapi: (deger, gecti_mi)}"""
    k = {}
    k['gecersiz_jsonl'] = sum(q['gecersiz_jsonl'].values())
    k['cevap_json_ve_sema_hatasi'] = sum(q['hatalar'].values())
    k['bolum_ici_tekrar'] = sum(q['tekrar_bolum_ici'].values())
    k['celiskili_etiket_normalize'] = q['celiskili_etiket_normalize']['satir']
    k['celiskili_etiket_maske'] = q['celiskili_etiket_maske']['satir']
    k['meta_uyumsuz'] = sum(q['meta_uyumsuz'].values())
    k['sizinti_toplam_seviye_1_8_10'] = sizinti.sizinti_toplami(q['sizinti'])
    k['anlam_kapisi_hatasi'] = q['anlam_kapisi']['toplam']
    k['yeni_zincirde_fiziksel_supheli'] = sum(v for kk, v in q['fiziksel_akis'].items() if kk.startswith(SURUM))
    k['canli_koruma_reddi'] = q['canli_koruma_red']['toplam']
    k['eval_acil_yol_tutarsiz'] = eval_bilgi['acil_tutarsiz']
    k['eval_madde_sorunu'] = len(eval_bilgi['sorunlu'])
    sonuc = {ad: (v, v == 0) for ad, v in k.items()}
    neg = q['negatif_orani']['train']
    sonuc['negatif_orani_train'] = (neg, NEGATIF_ARALIK[0] <= neg <= NEGATIF_ARALIK[1])
    ileri = q['git_yon_yon'].get('ileri', [0, 0])[1]
    sonuc['git_yon_ileri_yuzde'] = (ileri, ILERI_ARALIK[0] <= ileri <= ILERI_ARALIK[1])
    sonuc['max_karakter'] = (q['uzunluk_karakter']['max'], q['uzunluk_karakter']['max'] <= KARAKTER_SINIRI)
    return sonuc


def _acil_mi():
    return denetim._acil_mi()


def evaluation_sets_yaz(cikti, veri):
    setler, sorunlu = eval_setleri.satirlar()
    setler, cikan = eval_setleri.egitimle_cakisanlari_ayikla(setler, veri)
    acil_mi = _acil_mi()
    acil_tutarsiz = [(ad, s['meta']['ham']) for ad, liste in setler.items() for s in liste
                     if acil_mi(s['meta']['ham']) != (s['meta']['yol'] == 'acil')]
    dizin = os.path.join(cikti, 'evaluation_sets')
    os.makedirs(dizin, exist_ok=True)
    for ad, liste in setler.items():
        jsonl_yaz(os.path.join(dizin, f'{ad}.jsonl'), liste)
    return setler, {'madde': {ad: len(v) for ad, v in setler.items()}, 'egitimle_cakisip_cikan': cikan,
                    'sorunlu': sorunlu, 'acil_tutarsiz': len(acil_tutarsiz), 'acil_tutarsiz_ornek': acil_tutarsiz[:5],
                    'kaynak': eval_setleri.KAYNAK, 'yazar': eval_setleri.YAZAR}


def _tablo(f, baslik, satirlar, sutunlar):
    f.write(f'\n### {baslik}\n\n| {" | ".join(sutunlar)} |\n|{"|".join("---" for _ in sutunlar)}|\n')
    for s in satirlar:
        f.write('| ' + ' | '.join(str(x) for x in s) + ' |\n')


def dagilim_yaz(yol, q, b6, uretim, kabul, eval_bilgi):
    with open(yol, 'w', encoding='utf-8') as f:
        f.write('# Faz 6.1 veri seti dağılımı\n\n')
        f.write('Üreten: `python3 -m finetune.data_gen.faz6_1.uret` (tohum '
                f"{uretim['tohum']}, ölçek {uretim['olcek']}). Ayrıntılı ölçüler: `quality_report.json`. "
                'Sentetik veridir; gerçek kullanıcı verisi içermez (`noise_source` hiçbir satırda `real_stt` değil).\n')
        _tablo(f, 'Boyut', [[b, q['satir'][b], b6['satir'].get(b, '-') if b6 else '-'] for b in (*BOLUMLER, 'toplam')],
               ['bölüm', 'Faz 6.1', 'Faz 6'])
        _tablo(f, 'Kaynak faz', sorted(q['faz'].items()), ['faz', 'satır'])
        komutlar = sorted({k for b in BOLUMLER for k in q['komut'][b]})
        _tablo(f, 'Adım düzeyinde komut', [[k] + [q['komut'][b].get(k, 0) for b in BOLUMLER] for k in komutlar],
               ['komut', *BOLUMLER])
        _tablo(f, 'git_yon yönü (tüm bölümler)',
               [[y, v[0], f'%{v[1]}', b6['git_yon_yon'].get(y, ['-', '-'])[1] if b6 else '-']
                for y, v in q['git_yon_yon'].items()], ['yön', 'adım', 'Faz 6.1', 'Faz 6 %'])
        _tablo(f, 'don yönü', sorted(q['don_yon'].items()), ['yön', 'adım'])
        _tablo(f, 'Adım sayısı', [[n] + [q['adim_sayisi'][b].get(n, 0) for b in BOLUMLER]
                                   for n in sorted({n for b in BOLUMLER for n in q['adim_sayisi'][b]})],
               ['adım', *BOLUMLER])
        _tablo(f, 'Negatif oranı', [[b, f"%{100 * q['negatif_orani'][b]:.1f}",
                                     f"%{100 * b6['negatif_orani'][b]:.1f}" if b6 else '-'] for b in BOLUMLER],
               ['bölüm', 'Faz 6.1', 'Faz 6'])
        _tablo(f, 'Negatif kategorisi', list(q['negatif_kategori'].items()), ['kategori', 'satır'])
        _tablo(f, 'Gürültü oranı (meta.gurultu dolu)',
               [[g, f'%{100 * v:.1f}', f"%{100 * b6['gurultu_orani'][g]:.1f}" if b6 else '-']
                for g, v in q['gurultu_orani'].items()], ['', 'Faz 6.1', 'Faz 6'])
        _tablo(f, 'noise_source', sorted(q['noise_source'].items()), ['kaynak', 'satır'])
        _tablo(f, 'Sızıntı (bölümler arası; 9 genelleme ölçüsüdür)',
               [[sv, json.dumps(v, ensure_ascii=False)] for sv, v in q['sizinti'].items()], ['seviye', 'değer'])
        _tablo(f, 'Üretimde atılan (ilk 30 neden)',
               sorted(uretim['atilan'].items(), key=lambda x: -x[1])[:30], ['neden', 'satır'])
        _tablo(f, 'Faz 5 düzeltmeleri', sorted(uretim['duzeltilen'].items()), ['düzeltme', 'satır'])
        _tablo(f, 'Fiziksel akış bayrağı (meta.fiziksel_supheli)', sorted(q['fiziksel_akis'].items()),
               ['faz: bayrak', 'satır'])
        _tablo(f, 'evaluation_sets', list(eval_bilgi['madde'].items()), ['set', 'madde'])
        _tablo(f, 'Kabul kapıları', [[k, v[0], 'GEÇTİ' if v[1] else 'KALDI'] for k, v in kabul.items()],
               ['kapı', 'değer', 'sonuç'])


def manifest_yaz(cikti, uretim, args):
    dosyalar = {}
    for kok, _, adlar in os.walk(cikti):
        for ad in sorted(adlar):
            if ad in ('manifest.json', 'checksums.sha256'):
                continue
            yol = os.path.join(kok, ad)
            rel = os.path.relpath(yol, cikti)
            satir = sum(1 for _ in open(yol, encoding='utf-8')) if ad.endswith('.jsonl') else None
            dosyalar[rel] = {'sha256': sha256(yol), 'bayt': os.path.getsize(yol), 'satir': satir}
    modul_dizini = os.path.dirname(os.path.abspath(__file__))
    kod = {m: sha256(os.path.join(modul_dizini, m)) for m in MODULLER if os.path.exists(os.path.join(modul_dizini, m))}
    normalize_yolu = os.path.join(KOK, 'ros2_ws', 'src', 'command_parser', 'command_parser', 'normalize.py')
    kod['command_parser/normalize.py'] = sha256(normalize_yolu)
    manifest = {
        'veri_seti': 'drone komut ayristirma (Turkce) - Faz 6.1', 'surum': SURUM,
        'format': 'chat-JSONL (system/user/assistant) + meta', 'sistem_promptu': "Drone komutunu JSON'a çevir.",
        'uretici': 'python3 -m finetune.data_gen.faz6_1.uret', 'tohum': uretim['tohum'], 'olcek': uretim['olcek'],
        'gurultu_orani': uretim['gurultu_orani'], 'negatif_orani_hedefi': uretim['negatif_orani'],
        'baseline_korunan': ['finetune/data/', 'finetune/data_faz5/', 'finetune/train/data_faz6/'],
        'dosyalar': dosyalar, 'kod_sha256': kod,
        # git durumu bilgi amaclidir: HEAD mevcut commit, uretici kod commit edilmemis olabilir (kirli)
        'git_head': _git('rev-parse', 'HEAD'), 'git_kirli': bool(_git('status', '--porcelain')),
        'python': platform.python_version(), 'sentetik': True, 'gercek_insan_verisi': False,
        'argumanlar': {k: v for k, v in args.items() if k != 'cikti'},
    }
    with open(os.path.join(cikti, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
        f.write('\n')
    with open(os.path.join(cikti, 'checksums.sha256'), 'w', encoding='utf-8') as f:
        for rel in sorted(dosyalar):
            f.write(f"{dosyalar[rel]['sha256']}  {rel}\n")


def tum_raporlar(cikti, uretim, args):
    veri, gecersiz = denetim.satirlari_oku(cikti)
    canli = canli_dogrula()
    hatalar = [] if canli else ['canli sema (llm/01) yuklenemedi']
    for b in BOLUMLER:
        for i, s in enumerate(veri[b]):
            h = satir_hatasi(s, canli)
            if h:
                hatalar.append(f'{b}:{i + 1}: {h} | {s["messages"][1]["content"]!r}')
    setler, eval_bilgi = evaluation_sets_yaz(cikti, veri)
    q = denetim.analiz(veri, gecersiz, uretim['aile_haritasi'], setler)
    b6 = None
    if os.path.isdir(BASELINE):
        v6, g6 = denetim.satirlari_oku(BASELINE)
        b6 = denetim.analiz(v6, g6)
    kabul = kabul_kapilari(q, eval_bilgi)
    hatalar += [f'kabul kapısı: {k} = {v[0]}' for k, v in kabul.items() if not v[1]]
    rapor = {
        'surum': SURUM, 'faz6_1': q, 'faz6_baseline': b6,
        'uretim': {'atilan': dict(sorted(uretim['atilan'].items(), key=lambda x: -x[1])),
                   'atilan_ornek': uretim['atilan_ornek'], 'faz5_duzeltilen': dict(uretim['duzeltilen']),
                   'sablon_bolme': uretim['sablon'], 'yer_bolme': uretim['yer']},
        'evaluation_sets': eval_bilgi, 'kabul': {k: {'deger': v[0], 'gecti': v[1]} for k, v in kabul.items()},
    }
    with open(os.path.join(cikti, 'quality_report.json'), 'w', encoding='utf-8') as f:
        json.dump(rapor, f, ensure_ascii=False, indent=1, default=str)
        f.write('\n')
    dagilim_yaz(os.path.join(cikti, 'dagilim.md'), q, b6, uretim, kabul, eval_bilgi)
    manifest_yaz(cikti, uretim, args)
    return hatalar
