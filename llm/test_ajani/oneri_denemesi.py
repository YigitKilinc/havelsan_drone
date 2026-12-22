#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rapordaki iki önerinin PROTOTİPİ (üretim koduna dokunmaz).

  A) genişletilmiş koruma: kayıtlı çıktılar üzerinde, model yeniden koşulmadan
  B) virgül -> "sonra": iki yanında da eylem olan virgülü adım ayracına çevirip canlı zinciri yeniden koşar
Uyarı: kurallar bu setin hatalarına bakılarak yazıldı; bu setteki kazanç iyimserdir, yeni setle doğrulanmalıdır.
"""
import contextlib
import io
import json
import os
import re
import sys
from collections import Counter

import calistir as c

EYLEM = re.compile(r'\b(?:kalk|havalan|in|kon|yüksel|tırman|alçal|çık|dön|git|ilerle|uç|bekle|kay|gel|çekil)\b')
BIRIM = {'m': 'metre', 'saniye': 'saniye', '°': 'derece', 'santim': '?', 'dk': '?', 'saat': '?'}


def sayilar(metin):
    """[(değer, birim)]: birim '' ise yazılmamış; 'm s' / 'm saniye' hızdır"""
    t = metin.split()
    cik = []
    for i, x in enumerate(t):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:'\w+)?", x)
        if not m:
            continue
        s = t[i + 1].split("'")[0] if i + 1 < len(t) else ''
        s2 = t[i + 2] if i + 2 < len(t) else ''
        b = 'hiz' if s == 'm' and re.match(r'(s|sn|saniye\w*)$', s2) else BIRIM.get(re.sub(r'^saniye\w*', 'saniye', s), '')
        cik.append((float(m.group(1)), b))
    return cik


def genis_koruma(metin, adimlar):
    """reddetme sebebi ya da None; metin = LLM'e giden cümle"""
    if re.search(r'\beksi\b', metin):
        return 'negatif sayı'
    kalan = sayilar(metin)
    for a in adimlar:
        if a['komut'] == 'yakin_yere_git' and 'yakın' not in metin and 'yakin' not in metin:
            return 'cümlede "en yakın" yok'
        for alan, v in a.items():
            if not isinstance(v, (int, float)) or alan == 'komut':
                continue
            tip = {'irtifa_m': 'metre', 'mps': 'hiz'}.get(alan, alan)
            uyan = [n for n in kalan if abs(n[0] - v) < 0.011 and
                    (n[1] in ('', tip) or tip in ('enlem', 'boylam') or (tip == 'hiz' and n[1] == 'metre'))]
            if uyan:
                kalan.remove(uyan[0])
            elif not (tip == 'derece' and v in (90, 180)):
                return f'{a["komut"]}.{alan}={v:g} cümlede bu birimle yok'
    if kalan:
        return f'kullanılmayan sayı {[n[0] for n in kalan]}'
    if len(adimlar) == 5 and len(EYLEM.findall(metin)) > 5:
        return '5 adımdan fazla eylem var'
    return None


def virgul_ayrac(ham):
    p = re.split(r'(?<!\d),|,(?!\d)', ham)
    cik = p[0]
    from command_parser.normalize import normalize
    for sol, sag in zip(p, p[1:]):
        iki = EYLEM.search(normalize(sol)) and EYLEM.search(normalize(sag))
        bag = re.match(r'\s*(sonra|ardından|daha sonra|ondan sonra|ve|en son)\b', sag)
        cik += (' sonra' if iki and not bag else ',') + sag
    return cik


def main():
    from mission_executor.yer_rehberi import yerleri_yukle
    yerler = yerleri_yukle()
    q = {x['id']: x for x in c.jsonl(c.SORULAR)}
    kos = {x['id']: x for x in c.jsonl(os.path.join(c.SONUC, 'kosum_faz6_1_tam_hat.jsonl'))}
    net = [i for i in q if not q[i]['mugla']]
    puan = {i: c.puanla(q[i], kos[i], yerler) for i in q}
    det, sonra = [], {}
    for i in q:
        r = dict(kos[i])
        s = genis_koruma(r['llm']['girdi'], r['cikan']) if r['llm'] and r['cikan'] else None
        if s:
            r['cikan'] = []
            det.append({'id': i, 'cumle': q[i]['cumle'], 'onceki_sinif': puan[i]['sinif'], 'sebep': s})
        sonra[i] = c.puanla(q[i], r, yerler)
    say = lambda p, f: sum(bool(f(p[i])) for i in net)
    A = {'n': len(net), 'reddedilen': sum(d['id'] in net for d in det),
         'tehlikeli_once': say(puan, lambda x: x['tehlikeli']), 'tehlikeli_sonra': say(sonra, lambda x: x['tehlikeli']),
         'dogru_once': say(puan, lambda x: x['dogru']), 'dogru_sonra': say(sonra, lambda x: x['dogru']),
         'dogruyken_reddedilen': sum(puan[i]['dogru'] and not sonra[i]['dogru'] for i in net)}
    t = sayac = 0
    sebepler = Counter()
    for d in c.jsonl(os.path.join(c.KOK, 'finetune/train/data_faz6_1/test.jsonl')):
        ad = json.loads(d['messages'][2]['content'])['adimlar']
        if ad[0]['komut'] == 'bilinmiyor':
            continue
        t += 1
        s = genis_koruma(d['messages'][1]['content'], ad)
        if s:
            sayac += 1
            sebepler[re.sub(r'[\d.\[\], ]+', ' ', s)] += 1
    A['faz6_1_test_dogru_etikette_yanlis_ret'] = {**c.oran(sayac, t), 'sebepler': dict(sebepler.most_common(8))}

    os.environ.pop('DRONE_YONSUZ_ILERLE_YAMASI', None)
    hat = c.modul('komut_cozucu_canli', 'llm/04_komut_cozucu.py')
    cozucu = hat.KomutCozucu(onbellek_boyutu=0)
    B = []
    with c.sunucu(os.path.join(c.KOK, 'models/Qwen3-0.6B_FT.Q8_0.gguf'), os.path.join(c.SONUC, 'sunucu_oneri.log')):
        for i, x in q.items():
            yeni = virgul_ayrac(x['cumle'])
            if yeni == x['cumle'] or not kos[i]['llm']:
                continue
            with contextlib.redirect_stdout(io.StringIO()):
                r = cozucu.coz(yeni)
            p = c.puanla(x, {'cikan': r.adimlar}, yerler)
            B.append({'id': i, 'yeni_girdi': yeni, 'cikan': r.adimlar, 'onceki_sinif': puan[i]['sinif'], 'yeni_sinif': p['sinif']})
    ozet = {'A_genis_koruma': A, 'B_virgul': {
        'degisen_cumle': len(B), 'dogru_once': sum(b['onceki_sinif'] == 'dogru' for b in B),
        'dogru_sonra': sum(b['yeni_sinif'] == 'dogru' for b in B),
        'duzelen': [b['id'] for b in B if b['onceki_sinif'] != 'dogru' == b['yeni_sinif']],
        'bozulan': [b['id'] for b in B if b['onceki_sinif'] == 'dogru' != b['yeni_sinif']]}}
    json.dump(ozet, open(os.path.join(c.SONUC, 'oneri_ozet.json'), 'w'), ensure_ascii=False, indent=1)
    c.jsonl_yaz(os.path.join(c.SONUC, 'oneri_koruma.jsonl'), det)
    c.jsonl_yaz(os.path.join(c.SONUC, 'oneri_virgul.jsonl'), B)
    print(json.dumps(ozet, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
