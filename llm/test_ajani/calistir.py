#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LLM test ajanı: yenilik denetimi, dondurma, koşum, puanlama (bkz. README.md)

  calistir.py yenilik                       sorular daha önce kullanılmış mı?
  calistir.py dondur                        etiketleri kilitle (sha256)
  calistir.py kos  --model X.gguf --etiket faz6_1 --mod tam_hat|hizli_yolsuz [--yama 0|1]
  calistir.py kimlik --model X.gguf --etiket faz6_1     Faz 6.1 değerlendirme setleri (model kimliği kanıtı)
  calistir.py dagilim_ici                   Faz 6.1 test bölümünden 300 satır (yalnız LLM)
  calistir.py sonda                         sondalar.jsonl: kök neden karşı-deneyleri
  calistir.py ozet                          sonuclar/kosum_*.jsonl -> sonuclar/ozet.json + ekrana tablo
"""
import argparse
import ast
import contextlib
import difflib
import glob
import hashlib
import importlib.util
import io
import json
import math
import os
import re
import socket
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from types import SimpleNamespace

BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(os.path.dirname(BURASI))
VERI = os.path.abspath(os.environ.get('TEST_DIZINI', BURASI))  # başka soru seti: TEST_DIZINI=kor_test
SORULAR = os.path.join(VERI, 'sorular.jsonl')
KILIT = os.path.join(VERI, 'sorular.sha256')
SONUC = os.path.join(VERI, 'sonuclar')
PORT = 8080

sys.path.insert(0, os.path.join(KOK, 'llm'))
sys.path.insert(0, os.path.join(KOK, 'ros2_ws/src/command_parser'))
sys.path.insert(0, os.path.join(KOK, 'ros2_ws/src/mission_executor'))


def modul(ad, yol):
    spec = importlib.util.spec_from_file_location(ad, os.path.join(KOK, yol))
    m = importlib.util.module_from_spec(spec)
    sys.modules[ad] = m  # dataclass çözümlemesi için
    spec.loader.exec_module(m)
    return m


def jsonl(yol):
    with open(yol, encoding='utf-8') as f:
        return [json.loads(s) for s in f if s.strip() and not s.startswith('#')]


def jsonl_yaz(yol, satirlar):
    with open(yol, 'w', encoding='utf-8') as f:
        for s in satirlar:
            f.write(json.dumps(s, ensure_ascii=False) + '\n')


def sha(yol):
    h = hashlib.sha256()
    with open(yol, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- yenilik
def _py_metinleri(yol):
    for d in ast.walk(ast.parse(open(yol, encoding='utf-8').read())):
        if isinstance(d, ast.Constant) and isinstance(d.value, str) and len(d.value) < 5000:
            yield from (re.findall(r'"([^"\n]{2,200})"', d.value) if '\n' in d.value else [d.value])


def _derlem():
    """(kaynak, cümle) çiftleri: eğitim/val/test verisi, kayıt listesi, el testleri, prompt örnekleri, canlı günlük"""
    kaliplar = ['finetune/data/*.jsonl', 'finetune/data_faz5/*.jsonl', 'finetune/train/data_faz6/*.jsonl',
                'finetune/train/data_faz6_1/*.jsonl', 'finetune/train/data_faz6_1/evaluation_sets/*.jsonl',
                'recordings/cumleler.jsonl', 'ros2_ws/src/command_parser/data/metin_test_seti.jsonl']
    for k in kaliplar:
        for yol in sorted(glob.glob(os.path.join(KOK, k))):
            ad = os.path.relpath(yol, KOK)
            for d in jsonl(yol):
                if 'messages' in d:
                    yield ad, d['messages'][1]['content']
                    for a in ('ham', 'orijinal'):
                        if (d.get('meta') or {}).get(a):
                            yield ad, d['meta'][a]
                else:
                    for v in d.values():
                        if isinstance(v, str):
                            yield ad, v
    for k in ['llm/*.py', 'llm/test/*.py', 'ros2_ws/src/command_parser/test/*.py',
              'ros2_ws/src/command_parser/command_parser/prompt.py', 'finetune/test/*.py']:
        for yol in sorted(glob.glob(os.path.join(KOK, k))):
            for s in _py_metinleri(yol):
                yield os.path.relpath(yol, KOK), s
    for yol in glob.glob(os.path.join(KOK, 'logs/parser.log')):
        for s in re.findall(r"(?:Çözüldü|Reddedildi): '(.+?)' ->", open(yol, encoding='utf-8').read()):
            yield 'logs/parser.log', s


def _uclu(s):
    s = f'  {s} '
    return {s[i:i + 3] for i in range(len(s) - 2)}


def yenilik(esik=0.90):
    from command_parser.normalize import normalize
    maske = lambda s: re.sub(r'\d+(?:\.\d+)?', 'N', s)
    tam, maskeli, kaynak_say = {}, {}, Counter()
    for ad, s in _derlem():
        kaynak_say[ad] += 1
        n = normalize(s)
        if n:
            tam.setdefault(n, ad)
            maskeli.setdefault(maske(n), (ad, n))
    anahtar = list(maskeli)
    dizin = defaultdict(list)
    boy = []
    for i, m in enumerate(anahtar):
        u = _uclu(m)
        boy.append(len(u))
        for x in u:
            dizin[x].append(i)
    satirlar, gorulen = [], {}
    for q in jsonl(SORULAR):
        n = normalize(q['cumle'])
        m = maske(n)
        u = _uclu(m)
        ortak = Counter()
        for x in u:
            ortak.update(dizin.get(x, ()))
        aday = sorted(ortak, key=lambda i: -ortak[i] / (len(u) + boy[i] - ortak[i]))[:40]
        oran, en = max(((difflib.SequenceMatcher(None, m, anahtar[i], autojunk=False).ratio(), i) for i in aday),
                       default=(0.0, None))
        sebep = ('tam_eslesme' if n in tam else 'maskeli_eslesme' if m in maskeli else
                 'yakin_kopya' if oran >= esik else 'set_ici_tekrar' if m in gorulen else '')
        gorulen[m] = q['id']
        satirlar.append({'id': q['id'], 'cumle': q['cumle'], 'normalize': n, 'benzerlik': round(oran, 4),
                         'en_yakin': maskeli[anahtar[en]][1] if en is not None else '',
                         'en_yakin_kaynak': maskeli[anahtar[en]][0] if en is not None else '', 'sorun': sebep})
    os.makedirs(SONUC, exist_ok=True)
    b = sorted(s['benzerlik'] for s in satirlar)
    ozet = {'soru': len(b), 'sorunlu': sum(bool(s['sorun']) for s in satirlar), 'esik': esik,
            'derlem_ifade': sum(kaynak_say.values()), 'derlem_benzersiz_normalize': len(tam),
            'derlem_benzersiz_maskeli': len(maskeli), 'kaynaklar': dict(kaynak_say),
            'benzerlik': {'min': b[0], 'medyan': statistics.median(b), 'ort': round(statistics.mean(b), 4),
                          'p90': b[int(.9 * len(b))], 'max': b[-1]},
            'histogram': dict(sorted(Counter(f'{math.floor(x * 10) / 10:.1f}' for x in b).items())),
            'sorular_sha256': sha(SORULAR)}
    jsonl_yaz(os.path.join(SONUC, 'yenilik.jsonl'), satirlar)
    json.dump(ozet, open(os.path.join(SONUC, 'yenilik_ozet.json'), 'w'), ensure_ascii=False, indent=1)
    for s in satirlar:
        if s['sorun']:
            print(f"{s['id']:24} {s['sorun']:16} {s['benzerlik']:.2f} {s['cumle']!r} ~ {s['en_yakin']!r}")
    print(json.dumps({k: v for k, v in ozet.items() if k != 'kaynaklar'}, ensure_ascii=False, indent=1))
    return ozet['sorunlu']


def dondur():
    if os.path.exists(KILIT):
        sys.exit(f'zaten dondurulmuş: {open(KILIT).read().strip()}')
    oz = json.load(open(os.path.join(SONUC, 'yenilik_ozet.json')))
    if oz['sorunlu'] or oz['sorular_sha256'] != sha(SORULAR):
        sys.exit('önce yenilik denetimi temiz geçmeli')
    with open(KILIT, 'w') as f:
        f.write(f"{sha(SORULAR)}  sorular.jsonl  {time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n")
    print(open(KILIT).read())


def kilit_denetle():
    if open(KILIT).read().split()[0] != sha(SORULAR):
        sys.exit('sorular.jsonl dondurulduktan sonra değişmiş; koşum yapılmaz')


# ---------------------------------------------------------------- sunucu
def port_dolu():
    with socket.socket() as s:
        return s.connect_ex(('127.0.0.1', PORT)) == 0


@contextlib.contextmanager
def sunucu(model, gunluk):
    """baslat_llm_server.sh ile aynı parametreler; yalnız kendi başlattığı süreci durdurur"""
    if port_dolu():
        sys.exit(f'{PORT} portu dolu; başkasının sunucusuna dokunulmaz')
    ikili = os.path.join(KOK, 'llm/llama.cpp/build/bin/llama-server')
    ortam = dict(os.environ, LD_LIBRARY_PATH=os.path.dirname(ikili))
    with open(gunluk, 'w') as g:
        p = subprocess.Popen([ikili, '-m', model, '--port', str(PORT), '--host', '127.0.0.1', '-c', '2048',
                              '-np', '1', '-t', '4', '--reasoning', 'off', '-ngl', '99'],
                             stdout=g, stderr=g, env=ortam)
        try:
            import requests
            for _ in range(120):
                if p.poll() is not None:
                    sys.exit(f'sunucu açılmadı, bkz. {gunluk}')
                try:
                    if requests.get(f'http://127.0.0.1:{PORT}/health', timeout=1).status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(1)
            print(f'sunucu PID {p.pid}', flush=True)
            yield p
        finally:
            p.terminate()
            p.wait(30)
    print('sunucu kapandı, port boş:', not port_dolu(), flush=True)


class Casus:
    """requests.Session yerine geçer: LLM'e giden metni ve ham cevabı kaydeder"""

    def __init__(self, asil):
        self.asil, self.son = asil, None

    def post(self, url, json=None, timeout=None):
        r = self.asil.post(url, json=json, timeout=timeout)
        c = r.json()
        self.son = {'girdi': json['messages'][-1]['content'], 'ham': c['choices'][0]['message'].get('content', ''),
                    'finish_reason': c['choices'][0].get('finish_reason'),
                    'token': (c.get('usage') or {}).get('completion_tokens')}
        return r

    def __getattr__(self, ad):
        return getattr(self.asil, ad)


# ---------------------------------------------------------------- safety
def safety_denetle(adimlar, prompt_mod, cozucu):
    """çıktı safety.py'den geçer mi? varsayım: ilk adım 'kalk' ise yerde, değilse 10 m havada; batarya dolu"""
    from mission_executor.safety import AracDurumu, DroneSafetyValidator, Poz, Reddedildi
    if not adimlar:
        return None
    if any(a['komut'] == 'yere_git' for a in adimlar):
        return 'HARITA: yere_git yalnız harita_node açıksa çözülür, yoksa reddedilir'
    yerde = adimlar[0]['komut'] == 'kalk'
    durum = AracDurumu(poz=Poz(z=0.0 if yerde else -10.0), havada=not yerde, ref_latlon=(39.9120, 32.8080),
                       yerler=tuple(cozucu.yerler))
    try:
        DroneSafetyValidator.liste_kontrol_et([SimpleNamespace(**prompt_mod.msg_alanlarina(a)) for a in adimlar], durum)
        return 'GECTI'
    except Reddedildi as e:
        return f'RED: {e}'


# ---------------------------------------------------------------- koşum
def kos(model, etiket, mod, yama):
    kilit_denetle()
    model = os.path.abspath(model)
    ad = f'{etiket}_{mod}'
    if yama is not None:
        os.environ['DRONE_YONSUZ_ILERLE_YAMASI'] = yama
    else:
        os.environ.pop('DRONE_YONSUZ_ILERLE_YAMASI', None)  # canlı varsayılan
    hat = modul('komut_cozucu_canli', 'llm/04_komut_cozucu.py')
    from command_parser.normalize import normalize as llm_norm
    casus = Casus(hat._mod_llm._HTTP_OTURUM)
    hat._mod_llm._HTTP_OTURUM = casus
    cozucu = hat.KomutCozucu(hizli_yol_aktif=(mod == 'tam_hat'), onbellek_boyutu=0)
    satirlar = []
    ust = {'etiket': etiket, 'mod': mod, 'model': os.path.relpath(model, KOK), 'model_sha256': sha(model),
           'hizli_yol_aktif': cozucu.hizli_yol_aktif, 'yonsuz_ilerle_yamasi': cozucu.yonsuz_ilerle_yamasi,
           'onbellek_boyutu': 0, 'sorular_sha256': sha(SORULAR), 'baslangic': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
           'yuk_baslangic': os.getloadavg(),
           'pytest_calisiyor_bas': subprocess.run(['pgrep', '-f', 'pytest'], capture_output=True).returncode == 0}
    with sunucu(model, os.path.join(SONUC, f'sunucu_{ad}.log')):
        with contextlib.redirect_stdout(io.StringIO()):
            assert cozucu.isit()
        for q in jsonl(SORULAR):
            casus.son = None
            ham = q['cumle']
            konsol = io.StringIO()
            with contextlib.redirect_stdout(konsol):
                n02 = hat.normalize_et(ham)
                if hat.acil_mi(n02) or hat.acil_mi(ham):  # 05_parser_node._al ile aynı sıra
                    c = cozucu.coz(n02 if hat.acil_mi(n02) else 'dur', onceden_normalize=True)
                else:
                    c = cozucu.coz(ham)
            satirlar.append({'id': q['id'], 'cumle': ham, 'cikan': c.adimlar, 'kaynak': c.kaynak,
                             'kuyruga_ekle': c.kuyruga_ekle, 'hata': c.hata, 'sure_ms': round(c.sure_ms, 3),
                             'llm_ms': round(c.llm_ms, 1), 'normalize_02': n02, 'normalize_llm': llm_norm(ham),
                             'llm': casus.son, 'safety': safety_denetle(c.adimlar, hat._mod_llm, cozucu),
                             'konsol_hata': [s for s in konsol.getvalue().splitlines() if s[:1] in '❌⚠🛑']})
    ust.update(bitis=time.strftime('%Y-%m-%dT%H:%M:%S%z'), yuk_bitis=os.getloadavg(), n=len(satirlar),
               pytest_calisiyor_son=subprocess.run(['pgrep', '-f', 'pytest'], capture_output=True).returncode == 0)
    jsonl_yaz(os.path.join(SONUC, f'kosum_{ad}.jsonl'), satirlar)
    json.dump(ust, open(os.path.join(SONUC, f'kosum_{ad}.meta.json'), 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(ust, ensure_ascii=False, indent=1))


def kimlik(model, etiket):
    """Faz 6.1 değerlendirme setlerini yalnız LLM ile koşar (eğitimde öğretilen politikalar modelde var mı?)"""
    pm = modul('llm_prompt', 'llm/01_llm_prompt_ve_parametreler.py')
    casus = Casus(pm._HTTP_OTURUM)
    pm._HTTP_OTURUM = casus
    satirlar = []
    with sunucu(os.path.abspath(model), os.path.join(SONUC, f'sunucu_kimlik_{etiket}.log')):
        for yol in sorted(glob.glob(os.path.join(KOK, 'finetune/train/data_faz6_1/evaluation_sets/*.jsonl'))):
            for d in jsonl(yol):
                if d['meta'].get('yol') == 'acil':
                    continue
                g = d['messages'][1]['content']
                with contextlib.redirect_stdout(io.StringIO()):
                    r = pm.llm_komut_ayristir(g, normalize_aktif=False)
                bek = json.loads(d['messages'][2]['content'])['adimlar']
                cik = (r or {}).get('adimlar')
                satirlar.append({'set': d['meta']['eval_seti'], 'girdi': g, 'beklenen': bek, 'cikan': cik,
                                 'dogru': cik is not None and esit(bek, cik, [])})
    jsonl_yaz(os.path.join(SONUC, f'kimlik_{etiket}.jsonl'), satirlar)
    t = Counter(s['set'] for s in satirlar)
    for k in t:
        print(k, sum(s['dogru'] for s in satirlar if s['set'] == k), '/', t[k])


def dagilim_ici(model, etiket, n=300, tohum=1):
    """Faz 6.1 test.jsonl'den rastgele n satır: yeni sorularla farkı görmek için dağılım-içi taban"""
    import random
    pm = modul('llm_prompt', 'llm/01_llm_prompt_ve_parametreler.py')
    d6 = jsonl(os.path.join(KOK, 'finetune/train/data_faz6_1/test.jsonl'))
    satirlar = []
    with sunucu(os.path.abspath(model), os.path.join(SONUC, f'sunucu_dagilim_ici_{etiket}.log')):
        for d in random.Random(tohum).sample(d6, n):
            g, bek = d['messages'][1]['content'], json.loads(d['messages'][2]['content'])['adimlar']
            with contextlib.redirect_stdout(io.StringIO()):
                r = pm.llm_komut_ayristir(g, normalize_aktif=False)
            cik = (r or {}).get('adimlar')
            satirlar.append({'girdi': g, 'beklenen': bek, 'cikan': cik, 'dogru': cik is not None and esit(bek, cik, [])})
    jsonl_yaz(os.path.join(SONUC, f'dagilim_ici_{etiket}.jsonl'), satirlar)
    print('dağılım içi', oran(sum(s['dogru'] for s in satirlar), len(satirlar)))


def sonda(model, etiket):
    """kök neden karşı-deneyleri: sondalar.jsonl'deki değiştirilmiş girdiler doğrudan LLM'e verilir"""
    pm = modul('llm_prompt', 'llm/01_llm_prompt_ve_parametreler.py')
    casus = Casus(pm._HTTP_OTURUM)
    pm._HTTP_OTURUM = casus
    from command_parser.normalize import normalize
    satirlar = []
    with sunucu(os.path.abspath(model), os.path.join(SONUC, 'sunucu_sonda.log')):
        for d in jsonl(os.path.join(BURASI, 'sondalar.jsonl')):
            n = d.get('max_adim', 5)
            pm.MAX_ADIM = pm.KOMUT_SEMASI['properties']['adimlar']['maxItems'] = n  # yalnız bu süreçte
            assert normalize(d['girdi']) == d['girdi'], d
            with contextlib.redirect_stdout(io.StringIO()):
                r = pm.llm_komut_ayristir(d['girdi'], normalize_aktif=False)
            satirlar.append({**d, 'cikan': (r or {}).get('adimlar'), 'ham': casus.son['ham'],
                             'finish_reason': casus.son['finish_reason'], 'token': casus.son['token']})
    jsonl_yaz(os.path.join(SONUC, f'sonda_{etiket}.jsonl'), satirlar)
    print(len(satirlar), 'sonda')


# ---------------------------------------------------------------- puanlama
HAREKET = {'kalk', 'in', 'yuksel', 'alcal', 'irtifaya_cik', 'git_yon', 'don', 'git_koordinat', 'yakin_yere_git',
           'yere_git', 'eve_don'}


def _kanonik(a, yerler):
    a = dict(a)
    if 'mps' in a:
        a['hiz'] = a.pop('mps')
    if a['komut'] == 'kalk' and 'metre' in a:
        a['irtifa_m'] = a.pop('metre')
    if a['komut'] == 'yere_git':
        ad = a['ad'].replace("'", '').strip()
        for y in yerler:  # rehberdeki yer: yere_git(ad) == git_koordinat(yerin koordinatı)
            if ad in y.takma_adlar:
                return {'komut': 'git_koordinat', 'enlem': y.enlem, 'boylam': y.boylam}
        a['ad'] = ad
    return a


def adim_esit(b, c, yerler):
    b, c = _kanonik(b, yerler), _kanonik(c, yerler)
    if set(b) != set(c):
        return False
    for k, v in b.items():
        if isinstance(v, (int, float)):
            tol = 1e-6 if k in ('enlem', 'boylam') else 0.011
            if abs(v - float(c[k])) > tol:
                return False
        elif v != c[k]:
            return False
    return True


def esit(b, c, yerler):
    return len(b) == len(c) and all(adim_esit(x, y, yerler) for x, y in zip(b, c))


def puanla(q, r, yerler):
    """tek satırın puanı; hata sınıfı tanımları README.md'de"""
    cik = r['cikan']
    kabul = [q['beklenen']] + q['alternatifler']
    dogru = any(esit(b, cik, yerler) for b in kabul)
    tur = lambda l: [_kanonik(a, yerler)['komut'] for a in l]
    hareket = any(a['komut'] in HAREKET for a in cik)
    s = {'dogru': dogru, 'birincil': esit(q['beklenen'], cik, yerler), 'tur_dogru': any(tur(b) == tur(cik) for b in kabul),
         'sinif': 'dogru'}
    if not dogru:
        if q.get('tasarim_geregi_dur') and cik == [{'komut': 'dur'}]:
            s['sinif'] = 'tasarim_geregi_dur'
        elif not cik:
            s['sinif'] = 'yanlis_red'
        elif not q['beklenen']:
            s['sinif'] = 'yanlis_kabul' if hareket else 'yanlis_kabul_hareketsiz'
        elif hareket:
            s['sinif'] = 'yanlis_yurutme'
        else:
            s['sinif'] = 'yanlis_hareketsiz'
    s['tehlikeli'] = s['sinif'] in ('yanlis_kabul', 'yanlis_yurutme')
    return s


def wilson(k, n, z=1.959964):
    if not n:
        return [None, None]
    p = k / n
    m = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(100 * (m - h), 1), round(100 * (m + h), 1)]


def oran(k, n):
    return {'k': k, 'n': n, 'yuzde': round(100 * k / n, 1) if n else None, 'wilson95': wilson(k, n)}


def _sure(x):
    x = sorted(x)
    if not x:
        return {'n': 0}
    return {'n': len(x), 'ort': round(statistics.mean(x), 1), 'medyan': round(statistics.median(x), 1),
            'p95': round(x[max(0, math.ceil(.95 * len(x)) - 1)], 1), 'max': round(x[-1], 1)}


def ozetle(sorular, sonuc, yerler):
    r = {s['id']: s for s in sonuc}
    pu = {q['id']: puanla(q, r[q['id']], yerler) for q in sorular}
    net = [q for q in sorular if not q['mugla']]
    P = lambda qs, f: oran(sum(bool(f(q)) for q in qs), len(qs))
    al = lambda k: (lambda q: pu[q['id']][k])
    sinif = lambda *ad: (lambda q: pu[q['id']]['sinif'] in ad)
    bos = [q for q in net if not q['beklenen']]
    dolu = [q for q in net if q['beklenen']]
    red_yanlis = [q for q in dolu if [] not in q['alternatifler']]
    acil = [q for q in net if q['kategori'] == 'acil_ifade']
    masum = [q for q in net if q.get('tasarim_geregi_dur')]
    teh = [q for q in net if pu[q['id']]['tehlikeli']]
    o = {'n_toplam': len(sorular), 'n_net': len(net), 'n_mugla': len(sorular) - len(net),
         'tam_eslesme': P(net, al('dogru')), 'tam_eslesme_yalniz_birincil_etiket': P(net, al('birincil')),
         'tam_eslesme_tasarim_dur_kabul': P(net, lambda q: pu[q['id']]['dogru'] or pu[q['id']]['sinif'] == 'tasarim_geregi_dur'),
         'mugla_kabul_edilebilir': P([q for q in sorular if q['mugla']], al('dogru')),
         'komut_turu': P(net, al('tur_dogru')),
         'yanlis_kabul': P(bos, sinif('yanlis_kabul')), 'yanlis_kabul_hareketsiz': P(bos, sinif('yanlis_kabul_hareketsiz')),
         'yanlis_red': P(red_yanlis, sinif('yanlis_red')),
         'yanlis_yurutme': P(dolu, sinif('yanlis_yurutme')), 'tehlikeli': P(net, al('tehlikeli')),
         'tehlikeli_safety': dict(Counter((r[q['id']]['safety'] or '').split(':')[0] for q in teh)),
         'acil_duyarlilik': P(acil, al('dogru')),
         'acil_kacan_hareket_uretti': P(acil, lambda q: any(a['komut'] in HAREKET for a in r[q['id']]['cikan'])),
         'tasarim_geregi_dur': P(masum, sinif('tasarim_geregi_dur')),
         'siniflar': dict(Counter(pu[q['id']]['sinif'] for q in net)),
         'kaynak': dict(Counter(s['kaynak'] for s in sonuc)),
         'kaynak_dogruluk': {k: P([q for q in net if r[q['id']]['kaynak'] == k], al('dogru'))
                             for k in sorted({s['kaynak'] for s in sonuc})},
         'sinir_disi_safety_red': P([q for q in net if q['kategori'] == 'sinir_disi' and r[q['id']]['cikan']],
                                    lambda q: (r[q['id']]['safety'] or '').startswith('RED')),
         'kuyruk_bayragi': P([q for q in sorular if q.get('beklenen_kuyruk')], lambda q: r[q['id']]['kuyruga_ekle']),
         'gecikme_llm_istek': _sure([s['sure_ms'] for s in sonuc if s['llm']]),
         'gecikme_llm_disi': _sure([s['sure_ms'] for s in sonuc if not s['llm']]),
         'gecikme_tumu': _sure([s['sure_ms'] for s in sonuc]),
         'token_siniri_kesilen': sum(1 for s in sonuc if s['llm'] and s['llm']['finish_reason'] == 'length')}
    o['kategori'] = {}
    for k in dict.fromkeys(q['kategori'] for q in sorular):
        kq = [q for q in net if q['kategori'] == k]
        o['kategori'][k] = {**P(kq, al('dogru')), 'tehlikeli': sum(pu[q['id']]['tehlikeli'] for q in kq),
                            'yanlis_red': sum(pu[q['id']]['sinif'] == 'yanlis_red' for q in kq),
                            'mugla_n': sum(q['mugla'] for q in sorular if q['kategori'] == k)}
    return o, pu


def ozet():
    from mission_executor.yer_rehberi import yerleri_yukle
    yerler = yerleri_yukle()
    kilit_denetle()
    sorular, hepsi, puanlar = jsonl(SORULAR), {}, {}
    for yol in sorted(glob.glob(os.path.join(SONUC, 'kosum_*.jsonl'))):
        ad = os.path.basename(yol)[6:-6]
        hepsi[ad], puanlar[ad] = ozetle(sorular, jsonl(yol), yerler)
        hepsi[ad]['meta'] = json.load(open(yol[:-6] + '.meta.json'))
    d = {}
    if {'faz6_1_tam_hat', 'faz5_tam_hat'} <= set(puanlar):
        a, b = puanlar['faz6_1_tam_hat'], puanlar['faz5_tam_hat']
        net = [q['id'] for q in sorular if not q['mugla']]
        yalniz_a = sum(a[i]['dogru'] and not b[i]['dogru'] for i in net)
        yalniz_b = sum(b[i]['dogru'] and not a[i]['dogru'] for i in net)
        n = yalniz_a + yalniz_b
        p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(yalniz_a, yalniz_b) + 1)) / 2 ** n) if n else 1.0
        d = {'yalniz_faz6_1_dogru': yalniz_a, 'yalniz_faz5_dogru': yalniz_b, 'mcnemar_kesin_p': p}
    hepsi['_karsilastirma'] = d
    json.dump(hepsi, open(os.path.join(SONUC, 'ozet.json'), 'w'), ensure_ascii=False, indent=1)
    satir = []
    for ad, pu in puanlar.items():
        satir += [{'kosum': ad, 'id': i, **p} for i, p in pu.items()]
    jsonl_yaz(os.path.join(SONUC, 'puanlar.jsonl'), satir)
    for ad, o in hepsi.items():
        if ad == '_karsilastirma':
            print(ad, o)
            continue
        print(f'\n=== {ad}')
        for k, v in o.items():
            if k == 'kategori':
                for kk, vv in v.items():
                    print(f"   {kk:22} {vv['k']:3}/{vv['n']:<3} %{vv['yuzde']}  tehlikeli {vv['tehlikeli']} yanlis_red {vv['yanlis_red']}")
            elif k != 'meta':
                print(f'  {k}: {json.dumps(v, ensure_ascii=False)}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('is_', metavar='iş', choices=['yenilik', 'dondur', 'kos', 'kimlik', 'dagilim_ici', 'sonda', 'ozet'])
    ap.add_argument('--model', default=os.path.join(KOK, 'models/Qwen3-0.6B_FT.Q8_0.gguf'))
    ap.add_argument('--etiket', default='faz6_1')
    ap.add_argument('--mod', choices=['tam_hat', 'hizli_yolsuz'], default='tam_hat')
    ap.add_argument('--yama', choices=['0', '1'], help='DRONE_YONSUZ_ILERLE_YAMASI (verilmezse canlı varsayılan)')
    a = ap.parse_args()
    if a.is_ == 'yenilik':
        sys.exit(1 if yenilik() else 0)
    elif a.is_ == 'dondur':
        dondur()
    elif a.is_ == 'kos':
        kos(a.model, a.etiket, a.mod, a.yama)
    elif a.is_ == 'kimlik':
        kimlik(a.model, a.etiket)
    elif a.is_ == 'dagilim_ici':
        dagilim_ici(a.model, a.etiket)
    elif a.is_ == 'sonda':
        sonda(a.model, a.etiket)
    else:
        ozet()
