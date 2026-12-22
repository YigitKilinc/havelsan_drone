#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/LLM_TEST_RAPORU.md içindeki sayıları ham dosyalardan, calistir.py'yi KULLANMADAN yeniden hesaplar ve arar."""
import glob
import hashlib
import json
import math
import os
import re
import sys

B = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(os.path.dirname(B))
RAPOR = open(os.path.join(KOK, 'docs/LLM_TEST_RAPORU.md'), encoding='utf-8').read()
oku = lambda yol: [json.loads(s) for s in open(os.path.join(B, yol), encoding='utf-8')]
YER = {t: (y['enlem'], y['boylam']) for y in json.load(open(os.path.join(
    KOK, 'ros2_ws/src/mission_executor/config/yerler.json')))['yerler'] for t in y['takma_adlar']}


def sade(liste):
    """adımları karşılaştırılabilir demetlere çevirir"""
    c = []
    for a in liste:
        a = {('hiz' if k == 'mps' else k): v for k, v in a.items()}
        if a['komut'] == 'kalk' and 'metre' in a:
            a['irtifa_m'] = a.pop('metre')
        if a['komut'] == 'yere_git' and a['ad'].replace("'", '') in YER:
            e, b = YER[a['ad'].replace("'", '')]
            a = {'komut': 'git_koordinat', 'enlem': e, 'boylam': b}
        c.append(tuple(sorted((k, round(v, 5 if k in ('enlem', 'boylam') else 2) if isinstance(v, (int, float))
                               else v.replace("'", '')) for k, v in a.items())))
    return c


def yuzde(k, n):
    return f'%{100 * k / n:.1f}'.replace('.', ',')


def aralik(k, n):
    z, p = 1.959964, k / n
    o, h = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ' [' + '–'.join(f'{abs(100 * (o + s * h) / (1 + z * z / n)):.1f}'.replace('.', ',') for s in (-1, 1)) + ']'


sorular = oku('sorular.jsonl')
Q = {q['id']: q for q in sorular}
net = [q['id'] for q in sorular if not q['mugla']]
HAREKETSIZ = {'dur', 'bekle', 'hiz_ayarla'}
hatalar, denenen = [], 0


def ara(ad, metin):
    global denenen
    denenen += 1
    if metin not in RAPOR:
        hatalar.append(f'{ad}: raporda yok -> {metin!r}')


def kosum(ad):
    r = {x['id']: x for x in oku(f'sonuclar/kosum_{ad}.jsonl')}
    d = {i: any(sade(b) == sade(r[i]['cikan']) for b in [Q[i]['beklenen']] + Q[i]['alternatifler']) for i in Q}
    h = {i: any(a['komut'] not in HAREKETSIZ for a in r[i]['cikan']) for i in Q}
    return r, d, h


satir = {}
for ad in ('faz6_1_tam_hat', 'faz5_tam_hat'):
    r, d, h = kosum(ad)
    bos, dolu = [i for i in net if not Q[i]['beklenen']], [i for i in net if Q[i]['beklenen']]
    red = [i for i in dolu if [] not in Q[i]['alternatifler']]
    acil = [i for i in net if Q[i]['kategori'] == 'acil_ifade']
    tur = lambda l: [dict(a)['komut'] for a in sade(l)]
    satir[ad] = {
        'Tam eşleşme': (sum(d[i] for i in net), len(net), 1),
        'Komut beklenen': (sum(d[i] for i in dolu), len(dolu), 0), 'Boş beklenen': (sum(d[i] for i in bos), len(bos), 0),
        'Komut türü': (sum(any(tur(b) == tur(r[i]['cikan']) for b in [Q[i]['beklenen']] + Q[i]['alternatifler'])
                           for i in net), len(net), 1),
        'Yanlış kabul': (sum(h[i] and not d[i] for i in bos), len(bos), 1),
        'Yanlış yürütme': (sum(h[i] and not d[i] for i in dolu), len(dolu), 1),
        'Tehlikeli': (sum(h[i] and not d[i] for i in net), len(net), 1),
        'Yanlış ret': (sum(not r[i]['cikan'] for i in red), len(red), 1),
        'Acil': (sum(d[i] for i in acil), len(acil), 1)}
    if ad == 'faz6_1_tam_hat':
        R, DD, HH = r, d, h
    else:
        D5 = d
for k in satir['faz6_1_tam_hat']:  # tablo satırı: iki modelin değeri aynı satırda olmalı
    h = [f'{a}/{n} ({yuzde(a, n)})' + (aralik(a, n) if ci else '')
         for a, n, ci in (satir[m][k] for m in ('faz6_1_tam_hat', 'faz5_tam_hat'))]
    denenen += 1
    if not any(h[0] in s and h[1] in s for s in RAPOR.splitlines() if s.startswith('|')):
        hatalar.append(f'{k}: {h}')

teh = [i for i in net if HH[i] and not DD[i]]
ara('safety geçen', f'Bu {len(teh)} çıktının {sum(R[i]["safety"] == "GECTI" for i in teh)} tanesi')
_, dh, _ = kosum('faz6_1_hizli_yolsuz')
n = sum(dh[i] for i in net)
ara('hızlı yolsuz', f'sonuç {n}/{len(net)} ({yuzde(n, len(net))})')
ta = [i for i in net if Q[i].get('tasarim_geregi_dur') and R[i]['cikan'] == [{'komut': 'dur'}]]
n = sum(DD[i] for i in net) + len(ta)
ara('tasarım', f'duran {len(ta)} cümle doğru sayılırsa aktif modelin tam eşleşmesi {n}/{len(net)} ({yuzde(n, len(net))})')
kay = lambda k: sum(x['kaynak'] == k for x in R.values())
ara('kaynak', f'LLM {kay("llm")}, acil yol {kay("acil")}, hızlı yol {kay("hizli_yol")}, yer rehberi {kay("yer_rehberi")}')
mug = [i for i in Q if Q[i]['mugla']]
assert sum(DD[i] for i in mug) == sum(D5[i] for i in mug)
ara('muğlak', f'Muğlak {len(mug)} cümlede iki model de {sum(DD[i] for i in mug)} kabul')
a, b = sum(DD[i] and not D5[i] for i in net), sum(D5[i] and not DD[i] for i in net)
p = 2 * sum(math.comb(a + b, i) for i in range(min(a, b) + 1)) / 2 ** (a + b)
ara('mcnemar', f'bildiği {a}, yalnız Faz 5\'in bildiği {b} cümle var (kesin McNemar testi, p = {p:.4f}'.replace('0.', '0,'))
for ad, k in (('adim_4_5', '4-5 adımlı zincir'), ('devrik_uzun', 'Devrik / uzun cümle')):
    g = [i for i in net if Q[i]['kategori'] == ad]
    ara(ad, f'| {k} | {sum(D5[i] for i in g)}/{len(g)} | {sum(DD[i] for i in g)}/{len(g)} |')
sut = [s for s in RAPOR.split('### Kategoriler')[1].split('### Gecikme')[0].splitlines() if re.match(r'\| \w', s)][1:]
for k, s in zip(dict.fromkeys(q['kategori'] for q in sorular), sut):
    g = [i for i in net if Q[i]['kategori'] == k]
    yr = sum(1 for i in g if not DD[i] and not R[i]['cikan'])
    bek = f'| {sum(DD[i] for i in g)}/{len(g)} | {yuzde(sum(DD[i] for i in g), len(g))[1:]} | {sum(i in teh for i in g)} | {yr} | {sum(D5[i] for i in g)}/{len(g)} |'
    denenen += 1
    if not s.endswith(bek):
        hatalar.append(f'kategori {k}: {s} != {bek}')
t = sorted(x['sure_ms'] for x in R.values() if x['llm'])
ort, med, p95 = sum(t) / len(t), t[len(t) // 2], t[math.ceil(.95 * len(t)) - 1]
ara('gecikme', f"{len(t)} cümlede ortalama {ort:.0f} ms, medyan {med:.0f} ms, p95 {p95:.0f} ms, en yüksek {t[-1]:.0f} ms")
for m, ek in (('faz6_1', 'aktif model '), ('faz5', 'Faz 5 ')):
    for dosya in ('dagilim_ici', 'kimlik'):
        x = oku(f'sonuclar/{dosya}_{m}.jsonl')
        x2 = [sade(y['beklenen']) == sade(y['cikan'] or []) for y in x]
        ara(f'{dosya} {m}', f'{sum(x2)}/{len(x2)} ({yuzde(sum(x2), len(x2))})')
A = {x['id']: x for x in R.values() if x['llm']}
H = {x['id']: x for x in oku('sonuclar/kosum_faz6_1_hizli_yolsuz.jsonl') if x['llm']}
ara('tekrar', f'ortak {sum(A[i]["llm"]["ham"] == H[i]["llm"]["ham"] for i in A if i in H)} LLM girdisinin')

egitim = [json.loads(s) for s in open(os.path.join(KOK, 'finetune/train/data_faz6_1/train.jsonl'), encoding='utf-8')]
girdi = [(x['messages'][1]['content'], json.loads(x['messages'][2]['content'])['adimlar']) for x in egitim]
soz = {w for g, _ in girdi for w in g.split()}
yeni = lambda i: any(not re.match(r'[\d.]', w) and w not in soz for w in A[i]['llm']['girdi'].split())
dg, yn = [i for i in A if DD[i]], [i for i in A if not DD[i]]
ara('görülmemiş kelime', f'doğru cevaplarda {sum(map(yeni, dg))}/{len(dg)}, yanlışlarda {sum(map(yeni, yn))}/{len(yn)}')
ama = [a for g, a in girdi if 'ama' in g.split()]
ara('ama', f'"ama" geçen {len(ama)} satırın {sum(a[0]["komut"] == "bilinmiyor" for a in ama)}\'si')
BAG = re.compile(r'\b(sonra\w*|ardından|ardindan|arkasından|arkasindan|akabinde|ve|bitince|de|da|en son\w*|son olarak|önce|once)\b'
                 r'|\w(?:ıp|ip|up|üp|ınca|ince|unca)\b')
cok = [g for g, a in girdi if len(a) > 1]
ara('ayraçsız', f'çok adımlı {len(cok):,} eğitim satırının yalnız {sum(not BAG.search(g) for g in cok)}\'sında'.replace(',', '.', 1))
kn = oku('kok_neden.jsonl')
ara('hata sayısı', f'Muğlaklar dışındaki {sum(not DD[i] for i in net)} hatanın')
ara('ek', f'Muğlak cümleler dahil {len(kn)} satır')
assert {x['id'] for x in kn} == {i for i in Q if not DD[i]}
ekl = RAPOR.split('## Ek:')[1]
for i in Q:
    if not DD[i]:
        denenen += 1
        if f'| {i} ' not in ekl or Q[i]['cumle'].replace('|', '\\|') not in ekl:
            hatalar.append(f'ekte yok: {i}')
s12 = [x for x in oku('sonuclar/sonda_faz6_1.jsonl') if x.get('max_adim')]
assert len(s12) == 8 and sum(x['finish_reason'] == 'length' for x in s12) == 1
ara('sonda', f'{len(oku("sonuclar/sonda_faz6_1.jsonl"))} karşı-deneyle')
ara('ilk taslak', f'İlk taslakta {sum(bool(x["sorun"]) for x in oku("sonuclar/yenilik_ilk_taslak.jsonl"))} cümle')
b = sorted(x['benzerlik'] for x in oku('sonuclar/yenilik.jsonl'))
ara('benzerlik', f'medyanı 0,{round(100 * b[len(b) // 2])}, en yükseği 0,{round(100 * b[-1])}')
kor = {x['id'] for x in oku('sonuclar/oneri_koruma.jsonl')}
ara('koruma tehlikeli', f'| Tehlikeli çıktı | {len(teh)} | {sum(i not in kor for i in teh)} |')
son = sum((not Q[i]['beklenen'] or [] in Q[i]['alternatifler']) if i in kor else DD[i] for i in net)
ara('koruma tam', f'| Tam eşleşme | {sum(DD[i] for i in net)} | {son} |')
v = oku('sonuclar/oneri_virgul.jsonl')
v2 = sum(any(sade(b) == sade(x['cikan']) for b in [Q[x['id']]['beklenen']] + Q[x['id']]['alternatifler']) for x in v)
ara('virgül', f'değişen {len(v)} cümlede doğru sayısı {sum(DD[x["id"]] for x in v)} iken {v2} oldu')
ozet = hashlib.sha256(open(os.path.join(B, 'sorular.jsonl'), 'rb').read()).hexdigest()
ara('sha', ozet[:16])
for yol in glob.glob(os.path.join(B, 'sonuclar/kosum_*.meta.json')):
    m = json.load(open(yol))
    denenen += 1
    if m['sorular_sha256'] != ozet or m['pytest_calisiyor_bas'] or m['pytest_calisiyor_son']:
        hatalar.append(f'{yol}: sha ya da yük uyuşmuyor')
print(f'{denenen - len(hatalar)}/{denenen} denetim geçti')
print('\n'.join(hatalar))
sys.exit(bool(hatalar))
