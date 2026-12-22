"""train/egit_faz6.py: GPU gerektirmeyen kisimlar (canli test cumleleri, olcum, hata turleri)"""
import json

import pytest

from finetune.data_gen.faz6.kontrol import sorun
from finetune.ortak import KISA_SISTEM_PROMPT, cevap_json, normalize
from finetune.train import egit_faz6 as e


def test_sistem_promptu_ayni():
    assert e.KISA_SISTEM_PROMPT == KISA_SISTEM_PROMPT


@pytest.mark.parametrize('kategori, girdi, beklenen', e.CANLI_TESTLER)
def test_canli_test_cumleleri_normalize_ve_gecerli(kategori, girdi, beklenen):
    assert normalize(girdi) == girdi, 'girdi kullanımda LLM\'e giden (normalize) biçimde olmalı'
    assert sorun(girdi, beklenen) is None


def test_canli_testler_istenen_kategorileri_kapsar():
    kategoriler = {k for k, _, _ in e.CANLI_TESTLER}
    assert {'yonsuz_ilerle', 'cok_adim_4_5', 'harita', 'bilinmiyor', 'sure_hiz', 'irtifa'} <= kategoriler
    assert any(len(b) == 5 for _, _, b in e.CANLI_TESTLER)


def test_json_ayikla_ve_kanonik():
    assert e.json_ayikla('{"adimlar":[{"komut":"in"}]}<|im_end|>') == {'adimlar': [{'komut': 'in'}]}
    assert e.json_ayikla('cevap yok') is None
    assert e.kanonik([{'komut': 'yuksel', 'metre': 50}]) == e.kanonik([{'metre': 50.0, 'komut': 'yuksel'}])


B = [{'komut': 'git_yon', 'yon': 'geri', 'metre': 15}, {'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}]


@pytest.mark.parametrize('beklenen, tahmin, tur', [
    (B, B, None),
    (B, 'bozuk', 'json_bozuk'),
    (B, [{'komut': 'git_yon', 'yon': 'geri', 'metre': 15}, {'komut': 'git_yon', 'yon': 'geri', 'metre': 20}],
     'yon sizintisi (onceki adimin yonu)'),
    (B, B[:1], 'adim_sayisi'),
    (B, [B[0], {'komut': 'git_yon', 'yon': 'ileri', 'metre': 25}], 'sayi'),
    ([{'komut': 'bilinmiyor'}], [{'komut': 'yuksel', 'metre': 10}], 'uydurma (bilinmiyor bekleniyordu)'),
    ([{'komut': 'in'}], [{'komut': 'bilinmiyor'}], 'gereksiz bilinmiyor'),
    ([{'komut': 'yere_git', 'ad': 'gazi hastanesi'}], [{'komut': 'yakin_yere_git', 'tur': 'hastane'}],
     'yere_git/yakin_yere_git karisti'),
    ([{'komut': 'yuksel', 'metre': 20}], [{'komut': 'irtifaya_cik', 'metre': 20}], 'goreli/mutlak irtifa'),
    ([{'komut': 'git_yon', 'yon': 'kuzey', 'saniye': 10}], [{'komut': 'git_yon', 'yon': 'kuzey', 'metre': 10}],
     'alan (metre/saniye/hiz)'),
    ([{'komut': 'yere_git', 'ad': 'odtü'}], [{'komut': 'yere_git', 'ad': 'odtu'}], 'yer_adi'),
])
def test_hata_turu(beklenen, tahmin, tur):
    cevap = tahmin if isinstance(tahmin, str) else cevap_json(tahmin)
    assert e.hata_turu(beklenen, cevap) == tur


def test_ozetle():
    o = e.ozetle([(('TOPLAM', 'a'), None), (('TOPLAM', 'b'), 'sayi')])
    assert o['TOPLAM'] == (1, 2) and o['a'] == (1, 1) and o['b'] == (0, 1)


def test_varsayilan_argumanlar():
    a = e.arguman_ayristir([])
    assert a.max_seq_length == 384 and a.model == 'Qwen/Qwen3-0.6B' and 'q4_k_m' in a.gguf and 'q8_0' in a.gguf
    assert e.YANIT_BASI == '<|im_start|>assistant\n<think>\n\n</think>\n\n'


def test_veri_dogrula(tmp_path):
    satir = {'messages': [{'role': 'system', 'content': KISA_SISTEM_PROMPT}, {'role': 'user', 'content': 'in'},
                          {'role': 'assistant', 'content': json.dumps({'adimlar': [{'komut': 'in'}]})}],
             'meta': {'faz': 'faz6'}}
    assert e.veri_dogrula([satir], 'x') == {'faz6': 1}
    bozuk = {**satir, 'messages': [{'role': 'system', 'content': 'başka'}] + satir['messages'][1:]}
    with pytest.raises(SystemExit):
        e.veri_dogrula([bozuk], 'x')


def test_gomulu_veri_ozetleri_diskteki_veriyle_ayni():
    """veri yeniden uretilip degistiyse egit_faz6.DOSYA_SHA256 (ve VERI_SHA) guncellenmeli"""
    import os
    from finetune.data_gen.faz6.uret import CIKTI
    for ad, ozet in e.DOSYA_SHA256.items():
        yol = os.path.join(CIKTI, ad)
        if not os.path.exists(yol):
            pytest.skip('data_faz6 uretilmemis')
        assert e.sha256(yol) == ozet, ad


# --------------------------------------------------------------------------- Faz 6.1 olcum duzeltmeleri
def test_json_ayikla_think_ve_karakter_dizisindeki_parantez():
    cevap = '<think>plan {x}</think>\n{"adimlar":[{"komut":"yere_git","ad":"a}b"}]}<|im_end|>'
    assert e.json_ayikla(cevap) == {'adimlar': [{'komut': 'yere_git', 'ad': 'a}b'}]}
    assert e.json_ayikla('önce {bozuk sonra {"adimlar":[{"komut":"in"}]}') == {'adimlar': [{'komut': 'in'}]}


def test_json_kati():
    assert e.json_kati('<think>\n\n</think>\n\n{"adimlar":[{"komut":"in"}]}<|im_end|>') == {'adimlar': [{'komut': 'in'}]}
    assert e.json_kati('{"adimlar":[{"komut":"in"}]} ve fazlası') is None
    assert e.json_kati('[1, 2]') is None


def test_koordinat_yuvarlama_hatasi_gizlenmez():
    """eski kanonik() 3 basamaga yuvarliyordu: 39.9211 ~ 39.9208 (~33 m) dogru sayiliyordu"""
    b = [{'komut': 'git_koordinat', 'enlem': 39.9208, 'boylam': 32.8541}]
    assert e.hata_turu(b, cevap_json([{**b[0], 'enlem': 39.9211}])) == 'koordinat'
    assert e.hata_turu(b, cevap_json([{**b[0], 'enlem': 39.92080000001}])) is None  # 1e-6 icinde
    assert e.kanonik(b) != e.kanonik([{**b[0], 'enlem': 39.9211}])


@pytest.mark.parametrize('deger', ['true', 'NaN', 'Infinity', '"5"'])
def test_bool_nan_inf_ve_yazi_sayi_kabul_edilmez(deger):
    assert e.hata_turu([{'komut': 'yuksel', 'metre': 5}], '{"adimlar":[{"komut":"yuksel","metre":%s}]}' % deger) \
        in ('sema', 'sayi')
    assert e.sema_hatasi([{'komut': 'yuksel', 'metre': json.loads(deger) if deger != 'NaN' else float('nan')}])


def test_sayilar_matematiksel_esit_ve_tr_kucuk():
    assert e.hata_turu([{'komut': 'yuksel', 'metre': 5}], '{"adimlar":[{"komut":"yuksel","metre":5.0}]}') is None
    assert e.hata_turu([{'komut': 'yere_git', 'ad': 'istanbul'}], cevap_json([{'komut': 'yere_git', 'ad': 'İSTANBUL'}])) \
        is None
    assert e.tr_kucuk('IŞIK İZMİR') == 'ışık izmir'


def test_metrikler():
    b1 = [{'komut': 'git_yon', 'yon': 'kuzey', 'metre': 30}, {'komut': 'don', 'yon': 'sol', 'derece': 90}]
    kayitlar = [
        {'beklenen': b1, 'cevap': cevap_json(b1), 'meta': {'kategori': 'zincir'}},
        {'beklenen': b1, 'cevap': cevap_json([b1[0], {'komut': 'don', 'yon': 'sag', 'derece': 90}]), 'meta': {}},
        {'beklenen': [{'komut': 'bilinmiyor'}], 'cevap': cevap_json([{'komut': 'in'}]),
         'meta': {'negatif_kategori': 'negation'}},
        {'beklenen': [{'komut': 'in'}], 'cevap': cevap_json([{'komut': 'bilinmiyor'}]), 'meta': {}},
        {'beklenen': [{'komut': 'in'}], 'cevap': 'bozuk', 'meta': {}},
    ]
    m = e.metrikler(kayitlar, train_dizileri=frozenset({'git_yon>don'}))
    assert m['n'] == 5 and m['tam_eslesme'] == 0.2 and m['ayiklanan_json_gecerlilik'] == 0.8
    assert m['yon_dogrulugu'] == 0.75  # 4 hizali yonlu adimdan 3'u
    assert m['FAR (bilinmiyor yerine komut)'] == 1.0 and m['negatif_recall'] == 0.0
    assert m['FRR (komut yerine bilinmiyor)'] == 0.25
    assert m['kirilim']['dizi:gorulen'] == (1, 2) and m['kirilim']['negatif:negation'] == (0, 1)
    assert m['karisiklik']['bilinmiyor'] == {'in': 1}
    satir = e.hata_kaydi('girdi', b1, 'bozuk', {'faz': 'faz6_1', 'gurultu': 'ascii'}, 'json_bozuk')
    assert set(satir) >= {'input', 'expected', 'predicted', 'error_type', 'category', 'noise_type', 'step_count',
                          'source_phase'}


def test_veri_surumleri_ve_arguman():
    a = e.arguman_ayristir(['--veri', 'faz6_1'])
    assert a.veri == 'faz6_1' and e.veri_sha(a) is None  # Faz 6.1 icin uydurma commit SHA'si yok
    assert e.veri_sha(e.arguman_ayristir([])) == e.VERI_SHA and e.arguman_ayristir([]).max_yeni == 192
    assert e.VERI_SURUMLERI['faz6']['dosyalar'] is e.DOSYA_SHA256
    assert len(e.VERI_SURUMLERI['faz6_1']['eval_setleri']) == 8


def test_faz6_1_gomulu_ozetler_diskteki_veriyle_ayni():
    """data_faz6_1 yeniden uretilip degistiyse egit_faz6.VERI_SURUMLERI['faz6_1'] guncellenmeli"""
    import os
    from finetune.data_gen.faz6_1.uret import CIKTI
    for ad, ozet in e.VERI_SURUMLERI['faz6_1']['dosyalar'].items():
        yol = os.path.join(CIKTI, ad)
        if not os.path.exists(yol):
            pytest.skip('data_faz6_1 uretilmemis')
        assert e.sha256(yol) == ozet, ad


def test_sema_ozeti_canli_semayla_ayni_komutlar():
    import importlib.util
    import os
    from finetune.ortak import KOK
    spec = importlib.util.spec_from_file_location('sema61', os.path.join(KOK, 'llm', '01_llm_prompt_ve_parametreler.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert set(mod.KOMUTLAR) | {'bilinmiyor'} == set(e.SEMA)
