"""Üretimdeki parser zinciri (llm/02-04) için regresyon testleri.

Çalışan sistem (baslat.sh -> llm/05_parser_node.py) bu dosyaları kullanır; command_parser paketi
ise eğitim verisini ve değerlendirmeyi üretir. İkisinin LLM'e verdiği metin aynı olmalı.
"""
import importlib.util
import json
import os

import pytest

KOK = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
LLM = os.path.join(KOK, 'llm')


def _yukle(ad, dosya):
    spec = importlib.util.spec_from_file_location(ad, os.path.join(LLM, dosya))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


norm_mod = _yukle('uretim_normalizer', '02_turkce_normalizasyon.py')
cozucu_mod = _yukle('uretim_cozucu', '04_komut_cozucu.py')


# ---------------------------------------------------------------- "ondan sonra" hatası
@pytest.mark.parametrize('girdi, beklenen', [
    ('beş metre ileri git ondan sonra in', '5 m ileri git ondan sonra in'),
    ('ondan sonra sağa dön', 'ondan sonra sağa dön'),
    ('on beş metre saniyeyle uç ondan sonra sağ tarafa 270 derece dön', None),
    ('ona doğru git', 'ona git'),
    ('onda bekle', 'onda bekle'),
])
def test_on_zamirleri_sayiya_cevrilmez(girdi, beklenen):
    cikti = norm_mod.normalize_et(girdi)
    assert "10'dan" not in cikti and "10'da" not in cikti and "10'a" not in cikti
    if beklenen is not None:
        assert cikti == beklenen


@pytest.mark.parametrize('girdi, beklenen', [
    ('on metre yüksel', '10 m yüksel'),
    ('ona kadar say', 'ona kadar say'),
    ('yüz on metre ileri git', '110 m ileri git'),
    ("on beş metreye çık", "15 m'ye çık"),
])
def test_on_sayisi_hala_cevrilir(girdi, beklenen):
    assert norm_mod.normalize_et(girdi) == beklenen


# ---------------------------------------------------------------- LLM girdisi = eğitim girdisi
class _LLMYakala:
    def __init__(self):
        self.girdiler = []

    def __call__(self, metin, normalize_aktif=True, **kw):
        self.girdiler.append(metin)
        return {'adimlar': [{'komut': 'bilinmiyor'}]}


@pytest.fixture
def yakala(monkeypatch):
    y = _LLMYakala()
    monkeypatch.setattr(cozucu_mod, 'llm_ayristir', y)
    return y


def test_llm_egitim_normalizasyonunu_alir(yakala):
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0)
    c.coz('yüz elli metreyi havalan')
    # üretim normalizasyonu "150 m'yi kalk" yapardı; model "havalan" ile eğitildi
    assert yakala.girdiler == ["150 m'yi havalan"]


def test_llm_bagaci_ayiklanmis_govdeyi_alir(yakala):
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0)
    z = c.coz('ardından kuzeye kırk metre uç')
    assert z.kuyruga_ekle
    assert yakala.girdiler == ['kuzeye 40 m uç']


def _egitim_satirlari():
    # faz 6 (temizlenmis faz 5'i de icerir, duzeltilmis normalize ile uretildi) varsa o; yoksa faz 5
    faz6 = os.path.join(KOK, 'finetune', 'train', 'data_faz6', 'train.jsonl')
    yollar = [faz6] if os.path.exists(faz6) else [
        os.path.join(KOK, 'finetune', 'data_faz5', ad) for ad in ('train.jsonl', 'train_harita.jsonl')]
    for yol in yollar:
        if os.path.exists(yol):
            with open(yol, encoding='utf-8') as f:
                for satir in f:
                    yield json.loads(satir)


def test_her_egitim_cumlesinde_llm_girdisi_egitimdekiyle_ayni(monkeypatch):
    satirlar = list(_egitim_satirlari())
    if not satirlar:
        pytest.skip('finetune/data_faz5 yok')
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0)
    farkli, cagrilan = [], 0
    for r in satirlar:
        y = _LLMYakala()
        monkeypatch.setattr(cozucu_mod, 'llm_ayristir', y)
        c.coz(r['meta']['ham'])
        if not y.girdiler:  # acil / yer rehberi / komut dışı ifade: LLM'e hiç gitmedi
            continue
        cagrilan += 1
        beklenen = cozucu_mod.llm_govdesi(r['messages'][1]['content'])
        if y.girdiler[0] != beklenen:
            farkli.append((r['meta']['ham'], y.girdiler[0], beklenen))
    assert cagrilan > len(satirlar) * 0.9
    assert farkli == [], f'{len(farkli)} cümlede LLM girdisi eğitimden farklı, ilk 5: {farkli[:5]}'


def test_hizli_yol_kendi_bicimiyle_calismaya_devam_eder(yakala):
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=True, onbellek_boyutu=0)
    z = c.coz('yüz elli metreye havalan')
    assert yakala.girdiler == []  # LLM'e gitmeden hızlı yol çözdü
    assert z.kaynak == 'hizli_yol' and z.komut_var


def test_onbellek_llm_govdesiyle_calisir(monkeypatch):
    sayac = {'n': 0}

    def sahte(metin, normalize_aktif=True, **kw):
        sayac['n'] += 1
        return {'adimlar': [{'komut': 'git_yon', 'yon': 'kuzey', 'metre': 40}]}
    monkeypatch.setattr(cozucu_mod, 'llm_ayristir', sahte)
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=8)
    assert c.coz('biraz kuzeye kırk metre kadar gider misin').kaynak == 'llm'
    assert c.coz('biraz kuzeye kırk metre kadar gider misin').kaynak == 'onbellek'
    assert sayac['n'] == 1


def test_uydurma_sayi_llm_govdesine_gore_denetlenir(monkeypatch):
    monkeypatch.setattr(cozucu_mod, 'llm_ayristir',
                        lambda m, normalize_aktif=True, **kw: {'adimlar': [{'komut': 'yuksel', 'metre': 999}]})
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0)
    z = c.coz('biraz daha yukarıya otuz metre çıkar mısın')
    assert not z.komut_var and z.hata  # 999 cümlede yok: reddedildi
