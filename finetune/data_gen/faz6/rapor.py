"""dagilim.md: Faz 6 veri setinin dagilim ve kalite raporu"""
from collections import Counter

from . import sablonlar

BOLUMLER = ('train', 'val', 'test')
# yon kelimesi gecmeyen (ortuk ileri) sablon kimlikleri
ORTUK_SIDLER = {f"faz6{'_ulac' if u else ''}:{tur}:{i}"
                for u, sozluk in ((False, sablonlar.SABLONLAR), (True, sablonlar.ULACLAR))
                for tur, liste in sozluk.items() for i, (_, _, etiket) in enumerate(liste) if 'ortuk' in etiket}


def _yuzde(a, b):
    return f'{100 * a / b:.1f}%' if b else '-'


def _tablo(f, baslik, satirlar, sutunlar):
    f.write(f'\n## {baslik}\n\n| {" | ".join(sutunlar)} |\n|{"---|" * len(sutunlar)}\n')
    for s in satirlar:
        f.write('| ' + ' | '.join(str(x) for x in s) + ' |\n')


def dagilim_yaz(yol, bolumler, rapor, sizinti, args, cikti_rel):
    with open(yol, 'w', encoding='utf-8') as f:
        f.write('# Faz 6 veri dağılımı\n\n')
        f.write(f'Üretim: `python3 -m finetune.data_gen.faz6.uret --tohum {args.tohum} --olcek {args.olcek}` '
                f'→ `{cikti_rel}/`  \nDenetim: `python3 -m finetune.data_gen.faz6.dogrula`\n\n')
        f.write('Temizlenmiş Faz 5 verisinin tamamı + yeni Faz 6 örnekleri tek sette. Her satırın '
                '`meta.faz` alanı `faz5` ya da `faz6`; Faz 5 satırlarında yapılan düzeltmeler '
                '`meta.faz5_duzeltme` listesinde.\n')

        satirlar = []
        for b in BOLUMLER:
            o = bolumler[b]
            faz = Counter(x.get('faz', 'faz6') for x in o)
            neg = sum(1 for x in o if x['adimlar'][0]['komut'] == 'bilinmiyor')
            neg6 = sum(1 for x in o if x['adimlar'][0]['komut'] == 'bilinmiyor' and x.get('faz', 'faz6') == 'faz6')
            gur = sum(1 for x in o if x.get('gurultu'))
            cok = sum(1 for x in o if len(x['adimlar']) > 1)
            satirlar.append([b, len(o), faz['faz5'], faz['faz6'], f'{cok} ({_yuzde(cok, len(o))})',
                             f'{neg} ({_yuzde(neg, len(o))})', _yuzde(neg6, faz['faz6']), f'{gur} ({_yuzde(gur, len(o))})'])
        _tablo(f, 'Özet', satirlar, ['bölüm', 'toplam', 'Faz 5 (temiz)', 'Faz 6 (yeni)', 'çok adımlı',
                                     'negatif', 'negatif oranı (yeni)', 'STT gürültülü'])

        sayim = {b: Counter(len(x['adimlar']) for x in bolumler[b] if x['adimlar'][0]['komut'] != 'bilinmiyor')
                 for b in BOLUMLER}
        _tablo(f, 'Adım sayısı dağılımı (negatifler hariç)',
               [[n] + [sayim[b][n] for b in BOLUMLER] for n in range(1, 6)], ['adım', *BOLUMLER])

        komutlar = sorted({a['komut'] for b in BOLUMLER for x in bolumler[b] for a in x['adimlar']})
        satir_k = []
        for k in komutlar:
            satir_k.append([k] + [sum(1 for x in bolumler[b] for a in x['adimlar'] if a['komut'] == k)
                                  for b in BOLUMLER])
        _tablo(f, 'Komut dağılımı (adım sayısı)', satir_k, ['komut', *BOLUMLER])

        ozel = {
            'yönsüz/örtük ileri adımı içeren': lambda x: not ORTUK_SIDLER.isdisjoint(x['sablon'].split('+')),
            'kritik zincir (yönsüz adım başka yönden hemen sonra)': lambda x: x['kaynak'] == 'zincir_kritik',
            'süreli git_yon (saniye)': lambda x: any(a['komut'] == 'git_yon' and 'saniye' in a for a in x['adimlar']),
            'adım hızı (hiz)': lambda x: any('hiz' in a for a in x['adimlar']),
            'derecesiz dönüş 90': lambda x: any(a['komut'] == 'don' and a['derece'] == 90 and '90' not in x['norm']
                                                for a in x['adimlar']),
            'arkaya dönüş 180': lambda x: any(a['komut'] == 'don' and a['derece'] == 180 and '180' not in x['norm']
                                              for a in x['adimlar']),
            'ondalıklı sayı (koordinat hariç)': lambda x: any(
                isinstance(v, float) and not v.is_integer()
                for a in x['adimlar'] for k, v in a.items() if k not in ('enlem', 'boylam')),
            '4-5 adımlı': lambda x: len(x['adimlar']) >= 4,
        }
        _tablo(f, 'Özel durumlar', [[ad] + [sum(1 for x in bolumler[b] if fn(x)) for b in BOLUMLER]
                                    for ad, fn in ozel.items()],
               ['durum', *BOLUMLER])

        kat = Counter()
        for b in BOLUMLER:
            for x in bolumler[b]:
                kat[(x.get('kategori') or _kat(x), b)] += 1
        adlar = sorted({k for k, _ in kat})
        _tablo(f, 'Kategori dağılımı', [[k] + [kat[(k, b)] for b in BOLUMLER] for k in adlar],
               ['kategori', *BOLUMLER])

        _tablo(f, 'Sızıntı kontrolü (hepsi 0 olmalı)', [[k, v, '✅' if v == 0 else '❌'] for k, v in sizinti.items()],
               ['kontrol', 'ortak', 'durum'])

        _tablo(f, 'Faz 5 düzeltmeleri (satır sayısı)', rapor['duzeltilen'].most_common(), ['düzeltme', 'satır'])
        _tablo(f, 'Atılan örnekler (otomatik kontrol)', sorted(rapor['atilan'].items(), key=lambda x: -x[1]),
               ['neden', 'adet'])

        f.write('\n## Yer adları (bölümler ayrık: test/val adları eğitimde hiç geçmez)\n\n')
        for b in BOLUMLER:
            a = rapor['adlar'][b]
            f.write(f'- **{b}** ({len(a)}): {", ".join(a)}\n')


def _kat(x):
    return 'negatif' if x['adimlar'][0]['komut'] == 'bilinmiyor' else x['kaynak']
