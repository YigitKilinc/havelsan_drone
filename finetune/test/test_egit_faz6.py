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
