"""Uretilmis Faz 6 verisini bastan sona denetler (uret.py yazdiktan sonra ve testler cagirir)

    python3 -m finetune.data_gen.faz6.dogrula [dizin] [--ornek 30]
"""
import argparse
import importlib.util
import json
import os
import random
import re
from collections import defaultdict

from ...ortak import KISA_SISTEM_PROMPT, KOK, cevap_json, el_yazisi_cumleler, jsonl_oku
from ..stt_gurultusu import ASCII
from .kontrol import dogrula_faz6, sorun

BOLUMLER = ('train', 'val', 'test')
META_ALANLARI = ('ham', 'kaynak', 'sablon', 'gurultu', 'komutlar', 'faz', 'kategori', 'adim_sayisi')
_GEREKSIZ_SIFIR = re.compile(r'\d\.0(?!\d)')


def canli_dogrula():
    """canli parser'in (llm/01) semasi; yuklenemezse None"""
    yol = os.path.join(KOK, 'llm', '01_llm_prompt_ve_parametreler.py')
    try:
        spec = importlib.util.spec_from_file_location('llm_canli_sema', yol)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.dogrula
    except Exception:  # noqa: BLE001 (yalniz ek kontrol)
        return None


def satir_hatasi(s, canli=None):
    m = s.get('messages')
    if not isinstance(m, list) or [x.get('role') for x in m] != ['system', 'user', 'assistant']:
        return 'mesaj bicimi'
    if m[0]['content'] != KISA_SISTEM_PROMPT:
        return 'sistem promptu'
    try:
        adimlar = json.loads(m[2]['content'])['adimlar']
    except (ValueError, KeyError, TypeError):
        return 'cevap json degil'
    if m[2]['content'] != cevap_json(adimlar) or _GEREKSIZ_SIFIR.search(m[2]['content']):
        return 'cevap tek satir/bosluksuz/.0suz degil'
    try:
        dogrula_faz6(adimlar)
    except ValueError as e:
        return f'faz6 sema: {e}'
    if canli is not None:
        try:
            canli({'adimlar': adimlar})
        except ValueError as e:
            return f'canli sema: {e}'
    neden = sorun(m[1]['content'], adimlar)
    if neden:
        return f'kontrol: {neden}'
    eksik = [a for a in META_ALANLARI if a not in s.get('meta', {})]
    if eksik:
        return f'meta eksik: {eksik}'
    return None


def _katla(ad):
    return ad.translate(ASCII)


def sizinti_raporu(veri):
    """bolumler arasi ortak cumle / yer adi / faz6 sablon ve el yazisi test seti sayilari"""
    cumle = {b: {s['messages'][1]['content'] for s in veri[b]} for b in BOLUMLER}
    adlar, sablonlar = defaultdict(set), defaultdict(set)
    for b in BOLUMLER:
        for s in veri[b]:
            for a in json.loads(s['messages'][2]['content'])['adimlar']:
                if a['komut'] == 'yere_git':
                    adlar[b].add(_katla(a['ad']))
            if s['meta'].get('faz') == 'faz6':
                sablonlar[b] |= {sid for sid in s['meta']['sablon'].split('+') if not sid.startswith('negatif6:')}
    el = el_yazisi_cumleler()
    rapor = {}
    for a, b in (('train', 'val'), ('train', 'test'), ('val', 'test')):
        rapor[f'cumle {a}∩{b}'] = len(cumle[a] & cumle[b])
        rapor[f'yer adı {a}∩{b}'] = len(adlar[a] & adlar[b])
        rapor[f'faz6 şablon {a}∩{b}'] = len(sablonlar[a] & sablonlar[b])
    for b in BOLUMLER:
        rapor[f'el yazısı test ∩ {b}'] = len(cumle[b] & el)
    return rapor


def denetle(dizin):
    """(hatalar, sizinti_raporu)"""
    canli = canli_dogrula()
    hatalar = [] if canli else ['canli sema (llm/01) yuklenemedi']
    veri = {}
    for b in BOLUMLER:
        veri[b] = jsonl_oku(os.path.join(dizin, f'{b}.jsonl'))
        for i, s in enumerate(veri[b]):
            h = satir_hatasi(s, canli)
            if h:
                hatalar.append(f'{b}:{i + 1}: {h} | {s["messages"][1]["content"]!r}')
    rapor = sizinti_raporu(veri)
    hatalar += [f'sizinti: {k} = {v}' for k, v in rapor.items() if v]
    return hatalar, rapor


def main(argv=None):
    from .uret import CIKTI
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dizin', nargs='?', default=CIKTI)
    ap.add_argument('--ornek', type=int, default=0, help='gözle bakmak için rastgele örnek bas')
    args = ap.parse_args(argv)
    hatalar, rapor = denetle(args.dizin)
    for k, v in rapor.items():
        print(f'{k}: {v}')
    if args.ornek:
        satirlar = jsonl_oku(os.path.join(args.dizin, 'train.jsonl'))
        for s in random.Random(0).sample(satirlar, min(args.ornek, len(satirlar))):
            print(f"{s['meta']['kategori']:>22} | {s['messages'][1]['content']}\n{'':>22} > {s['messages'][2]['content']}")
    for h in hatalar[:30]:
        print('HATA', h)
    print('TÜM KONTROLLER GEÇTİ' if not hatalar else f'{len(hatalar)} hata')
    return 1 if hatalar else 0


if __name__ == '__main__':
    raise SystemExit(main())
