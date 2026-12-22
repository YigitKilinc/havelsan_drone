"""Veri seti analizi: Faz 6 (baseline) ve Faz 6.1 icin ayni olculer

    python3 -m finetune.data_gen.faz6_1.denetim finetune/train/data_faz6 [--json cikti.json]

Olculer: format / sema (faz6, canli llm/01, ROS dogrula_genis) / tekrar / celiskili etiket (normalize ve
maskeli) / komut, yon, sayi, uzunluk dagilimlari / negatif ve gurultu oranlari / anlam kapisi / fiziksel
akis / canli koruma (llm/04 uydurma_komut) / yonsuz ilerle yamasi etkisi / sizinti (sizinti.rapor).
Hicbir dosya degistirilmez.
"""
import argparse
from collections import Counter, defaultdict
import importlib.util
import json
import os
import statistics

from ...ortak import KOK, cevap_json, el_yazisi_cumleler, normalize
from ..faz6.dogrula import canli_dogrula
from ..faz6.kontrol import dogrula_faz6, sorun as faz6_sorun
from . import akis, anlam, sizinti

BOLUMLER = sizinti.BOLUMLER


def satirlari_oku(dizin):
    """{bolum: [satir]}, {bolum: gecersiz_jsonl_satir_sayisi}"""
    veri, gecersiz = {}, {}
    for b in BOLUMLER:
        satirlar, hata = [], 0
        with open(os.path.join(dizin, f'{b}.jsonl'), encoding='utf-8') as f:
            for satir in f:
                try:
                    satirlar.append(json.loads(satir))
                except ValueError:
                    hata += 1
        veri[b], gecersiz[b] = satirlar, hata
    return veri, gecersiz


def _cozucu():
    """llm/04 (canli koruma + yonsuz ilerle yamasi); yuklenemezse None"""
    try:
        spec = importlib.util.spec_from_file_location('denetim_cozucu', os.path.join(KOK, 'llm', '04_komut_cozucu.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:  # noqa: BLE001
        return None


def _acil_mi():
    spec = importlib.util.spec_from_file_location('denetim_acil', os.path.join(KOK, 'llm', 'acil_kelimeler.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.acil_mi


def _istatistik(degerler):
    if not degerler:
        return {}
    s = sorted(degerler)
    return {'ortalama': round(statistics.fmean(s), 2), 'p50': s[len(s) // 2], 'p95': s[int(len(s) * 0.95)],
            'p99': s[int(len(s) * 0.99)], 'max': s[-1]}


def _kova(x, sinirlar):
    for s in sinirlar:
        if x <= s:
            return f'<={s}'
    return f'>{sinirlar[-1]}'


def analiz(veri, gecersiz_jsonl=None, aile_haritasi=None, eval_setleri=None):
    canli = canli_dogrula()
    cozucu = _cozucu()
    acil_mi = _acil_mi()
    from command_parser.harita_komutlari import dogrula_genis
    r = {'satir': {b: len(veri[b]) for b in BOLUMLER}}
    r['satir']['toplam'] = sum(r['satir'].values())
    r['gecersiz_jsonl'] = gecersiz_jsonl or {b: 0 for b in BOLUMLER}
    hatalar = Counter()
    ros = Counter()
    anlam_hata = Counter()
    anlam_ornek = defaultdict(list)
    fiziksel = Counter()
    koruma = Counter()
    koruma_ornek = []
    yama_farkli = 0
    yama_cagrilan = 0
    ascii_ad = 0
    meta_uyumsuz = Counter()
    komut = {b: Counter() for b in BOLUMLER}
    yon = Counter()
    don_yon = Counter()
    don_derece = Counter()
    metre = Counter()
    saniye = Counter()
    hiz = Counter()
    adim = {b: Counter() for b in BOLUMLER}
    uzunluk_karakter, uzunluk_kelime = [], []
    negatif = {b: 0 for b in BOLUMLER}
    negatif_kat = Counter()
    gurultu = {'pozitif': [0, 0], 'negatif': [0, 0]}
    gurultu_tur = Counter()
    gurultu_kaynagi = Counter()
    faz = Counter()
    for b in BOLUMLER:
        idler = {s.get('meta', {}).get('id') for s in veri[b]}
        for s in veri[b]:
            m = s.get('messages', [])
            meta = s.get('meta', {})
            try:
                adimlar = json.loads(m[2]['content'])['adimlar']
            except (ValueError, KeyError, TypeError, IndexError):
                hatalar['cevap json degil'] += 1
                continue
            if m[2]['content'] != cevap_json(adimlar):
                hatalar['cevap kanonik degil'] += 1
            kullanici = m[1]['content']
            try:
                dogrula_faz6(adimlar)
            except ValueError:
                hatalar['faz6 sema'] += 1
            if canli is not None:
                try:
                    canli({'adimlar': adimlar})
                except ValueError:
                    hatalar['canli sema (llm/01)'] += 1
            if adimlar[0]['komut'] != 'bilinmiyor':
                try:
                    dogrula_genis({'adimlar': [{k: v for k, v in a.items()} for a in adimlar]})
                except (ValueError, TypeError, KeyError) as e:
                    ros[str(e).split(':')[0][:60]] += 1
            neden = faz6_sorun(kullanici, adimlar)
            if neden:
                hatalar[f'faz6 kontrol: {neden.split(":")[0]}'] += 1
            # meta tutarliligi
            if meta.get('komutlar') != [a['komut'] for a in adimlar]:
                meta_uyumsuz['komutlar'] += 1
            if meta.get('adim_sayisi') != len(adimlar):
                meta_uyumsuz['adim_sayisi'] += 1
            if 'ham' in meta and normalize(meta['ham']) != kullanici:
                meta_uyumsuz['ham normalize != girdi'] += 1
            if meta.get('gurultu') and meta.get('noise_source', 'synthetic') == 'none':
                meta_uyumsuz['gurultu var ama noise_source none'] += 1
            if meta.get('noise_source') == 'real_stt':
                meta_uyumsuz['real_stt etiketi (sentetik veride olamaz)'] += 1
            if meta.get('parent_id') and meta['parent_id'] not in idler:
                meta_uyumsuz['parent_id ayni bolumde yok'] += 1
            faz[meta.get('faz', '?')] += 1
            neg = adimlar[0]['komut'] == 'bilinmiyor'
            uzunluk_karakter.append(len(kullanici))
            uzunluk_kelime.append(len(kullanici.split()))
            adim[b][len(adimlar)] += 1
            g = 'negatif' if neg else 'pozitif'
            gurultu[g][1] += 1
            if meta.get('gurultu'):
                gurultu[g][0] += 1
                gurultu_tur.update(meta['gurultu'].split('+'))
            gurultu_kaynagi[meta.get('noise_source', 'yok(eski meta)')] += 1
            if neg:
                negatif[b] += 1
                negatif_kat[meta.get('negatif_kategori') or meta.get('kaynak', '?')] += 1
                continue
            for a in adimlar:
                komut[b][a['komut']] += 1
                if a['komut'] == 'git_yon':
                    yon[a['yon']] += 1
                if a['komut'] == 'don':
                    don_yon[a.get('yon', '-')] += 1
                    don_derece[_kova(a['derece'], [45, 90, 180, 270, 360])] += 1
                if 'metre' in a:
                    metre[_kova(a['metre'], [1, 5, 10, 50, 100, 500, 1000])] += 1
                if a['komut'] == 'bekle' or (a['komut'] == 'git_yon' and 'saniye' in a):
                    saniye[_kova(a['saniye'], [1, 5, 10, 30, 60, 120, 600])] += 1
                if 'hiz' in a or 'mps' in a:
                    hiz[_kova(a.get('hiz', a.get('mps')), [1, 3, 5, 10, 15])] += 1
            # ASCII'ye dusmus cumleden kopyalanmis yere_git adi (kopyalama politikasi: gurultu.py)
            if 'ascii' in meta.get('gurultu', '') and any(a['komut'] == 'yere_git' for a in adimlar):
                ascii_ad += 1
            neden = anlam.sorun(kullanici, adimlar)
            if neden:
                k = f"{meta.get('faz', '?')}/{meta.get('kaynak', '?')}: {neden.split(':')[0]}"
                anlam_hata[k] += 1
                if len(anlam_ornek[k]) < 3:
                    anlam_ornek[k].append([kullanici, m[2]['content']])
            for bayrak in akis.fiziksel_bayraklar(adimlar):
                fiziksel[f"{meta.get('faz', '?')}: {bayrak}"] += 1
            if cozucu is not None and not acil_mi(meta.get('ham', kullanici)):
                h = cozucu.uydurma_komut(kullanici, adimlar)
                if h:
                    koruma[h.split('(')[0].strip()] += 1
                    if len(koruma_ornek) < 10:
                        koruma_ornek.append([kullanici, h])
                yama_cagrilan += 1
                if cozucu.yonsuz_ilerle_duzelt(kullanici) != kullanici:
                    yama_farkli += 1
    r['hatalar'] = dict(hatalar)
    r['meta_uyumsuz'] = dict(meta_uyumsuz)
    r['ros_uyumsuz_pozitif'] = dict(ros)
    r['faz'] = dict(faz)
    r['komut'] = {b: dict(komut[b].most_common()) for b in BOLUMLER}
    toplam_yon = sum(yon.values()) or 1
    r['git_yon_yon'] = {k: [v, round(100 * v / toplam_yon, 1)] for k, v in yon.most_common()}
    r['don_yon'] = dict(don_yon)
    r['don_derece'] = dict(don_derece)
    r['metre'] = dict(metre)
    r['saniye'] = dict(saniye)
    r['hiz'] = dict(hiz)
    r['adim_sayisi'] = {b: dict(sorted(adim[b].items())) for b in BOLUMLER}
    r['uzunluk_karakter'] = _istatistik(uzunluk_karakter)
    r['uzunluk_kelime'] = _istatistik(uzunluk_kelime)
    r['negatif_orani'] = {b: round(negatif[b] / max(1, len(veri[b])), 4) for b in BOLUMLER}
    r['negatif_kategori'] = dict(negatif_kat.most_common())
    r['gurultu_orani'] = {g: round(v[0] / max(1, v[1]), 4) for g, v in gurultu.items()}
    r['gurultu_turu'] = dict(gurultu_tur.most_common())
    r['noise_source'] = dict(gurultu_kaynagi)
    r['anlam_kapisi'] = {'toplam': sum(anlam_hata.values()), 'neden': dict(anlam_hata.most_common()),
                         'ornek': dict(anlam_ornek)}
    r['fiziksel_akis'] = dict(fiziksel)
    r['canli_koruma_red'] = {'toplam': sum(koruma.values()), 'neden': dict(koruma), 'ornek': koruma_ornek}
    r['yonsuz_ilerle_yamasi'] = {'llm_e_giden_pozitif': yama_cagrilan, 'yama_girdiyi_degistirir': yama_farkli}
    r['yere_git_ascii_ad'] = ascii_ad
    # tekrar ve celiski
    tum = [s for b in BOLUMLER for s in veri[b]]
    r['tekrar_bolum_ici'] = {b: len(veri[b]) - len({s['messages'][1]['content'] for s in veri[b]}) for b in BOLUMLER}
    for ad, anahtar in (('normalize', lambda u, a: u), ('maske', sizinti.maske)):
        c = sizinti.celiskiler(tum, anahtar)
        r[f'celiskili_etiket_{ad}'] = {'grup': len(c), 'satir': sum(sum(v.values()) for v in c.values()),
                                       'ornek': [[k, dict(v)] for k, v in list(c.items())[:8]]}
    # cok adim
    cok = [s for s in tum if len(sizinti.adimlar(s)) > 1]
    r['cok_adim'] = {'satir': len(cok), 'benzersiz_dizi': len({sizinti.komut_dizisi(sizinti.adimlar(s)) for s in cok})}
    r['sizinti'], r['sizinti_ornek'] = sizinti.rapor(veri, el_yazisi_cumleler(), eval_setleri, aile_haritasi)
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('dizin')
    ap.add_argument('--json', help='raporu bu dosyaya yaz')
    args = ap.parse_args(argv)
    veri, gecersiz = satirlari_oku(args.dizin)
    r = analiz(veri, gecersiz)
    metin = json.dumps(r, ensure_ascii=False, indent=1)
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            f.write(metin + '\n')
    else:
        print(metin)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
