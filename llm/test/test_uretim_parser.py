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


def _egitim_verisi():
    """(yollar, yama_acik): en yeni veri seti. Faz 6 / 6.1 yonsuz 'ilerle'yi ogretir -> yonsuz ilerle
    yamasi KAPALI olmali (DRONE_YONSUZ_ILERLE_YAMASI=0); Faz 5 modeli icin yama acik kalir."""
    for surum in ('data_faz6_1', 'data_faz6'):
        yol = os.path.join(KOK, 'finetune', 'train', surum, 'train.jsonl')
        if os.path.exists(yol):
            return [yol], False
    return [os.path.join(KOK, 'finetune', 'data_faz5', ad) for ad in ('train.jsonl', 'train_harita.jsonl')], True


def _egitim_satirlari():
    yollar, _ = _egitim_verisi()
    for yol in yollar:
        if os.path.exists(yol):
            with open(yol, encoding='utf-8') as f:
                for satir in f:
                    yield json.loads(satir)


def test_her_egitim_cumlesinde_llm_girdisi_egitimdekiyle_ayni(monkeypatch):
    satirlar = list(_egitim_satirlari())
    if not satirlar:
        pytest.skip('egitim verisi yok')
    _, yama = _egitim_verisi()
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0, yonsuz_ilerle_yamasi=yama)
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


def test_yonsuz_ilerle_yamasi_faz6_verisinde_girdiyi_bozar(monkeypatch):
    """Faz 6/6.1 modeliyle yama ACIK birakilirsa LLM girdisi egitimdekinden sapar: bayrak bu yuzden var"""
    _, yama = _egitim_verisi()
    if yama:
        pytest.skip('Faz 6 / 6.1 verisi yok')
    y = _LLMYakala()
    monkeypatch.setattr(cozucu_mod, 'llm_ayristir', y)
    cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0,
                           yonsuz_ilerle_yamasi=True).coz('yirmi metre ilerle')
    assert y.girdiler == ['20 m ileri ilerle']  # egitimde '20 m ilerle' -> ileri


@pytest.mark.parametrize('deger, acik', [(None, False), ('1', True), ('true', True), ('0', False), ('false', False), ('off', False)])
def test_yonsuz_ilerle_yamasi_ortam_degiskeni(monkeypatch, deger, acik):
    if deger is None:
        monkeypatch.delenv(cozucu_mod.YONSUZ_ILERLE_ORTAM_DEGISKENI, raising=False)
    else:
        monkeypatch.setenv(cozucu_mod.YONSUZ_ILERLE_ORTAM_DEGISKENI, deger)
    assert cozucu_mod.KomutCozucu(llm_aktif=False).yonsuz_ilerle_yamasi is acik
    # acik parametre ortam degiskenini ezer
    assert cozucu_mod.KomutCozucu(llm_aktif=False, yonsuz_ilerle_yamasi=not acik).yonsuz_ilerle_yamasi is (not acik)


def test_yonsuz_ilerle_yamasi_kapaliyken_girdi_aynen_gider(yakala):
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0, yonsuz_ilerle_yamasi=False)
    c.coz('90 derece sola dön ve 20 metre ilerle')
    assert yakala.girdiler == ['90 ° sola dön ve 20 m ilerle']


# ---------------------------------------------------------------- canli koruma (uydurma_komut)
@pytest.mark.parametrize('metin, adimlar', [
    ('kıpırdama', [{'komut': 'dur'}]),
    ('olduğun yerde kıpırdamadan bekle', [{'komut': 'dur'}]),
    ('kımıldama', [{'komut': 'dur'}]),
])
def test_tutma_ifadeleri_canli_korumadan_gecer(metin, adimlar):
    assert cozucu_mod.uydurma_komut(metin, adimlar) is None


def test_canli_koruma_ilgisiz_komutu_hala_reddeder():
    assert cozucu_mod.uydurma_komut('hadi hadi', [{'komut': 'in'}])
    assert cozucu_mod.uydurma_komut('bak haber yap', [{'komut': 'dur'}])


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


# ---------------------------------------------------------------- yönsüz "ilerle" hatası
# "sola dön ve 20 metre ilerle" -> model 20 m GERİ üretiyordu: eğitimde 'ilerle' hep bir yönle geçer
@pytest.mark.parametrize('girdi, beklenen', [
    ('20 m ilerle', '20 m ileri ilerle'),
    ('90 ° sola dön ve 20 m ilerle', '90 ° sola dön ve 20 m ileri ilerle'),
    ('50 m ilerler misin', '50 m ileri ilerler misin'),
    ('batı yönünde 374 m kadar ilerle', None),
    ('80 m geri ilerle', None),
    ('ilerle doğuya 120 m', None),
    ('önce kalkış noktasına geri dön sonra güneye 25 m ilerle', None),
    ('10 m yüksel', None),
])
def test_yonsuz_ilerle_ileri_olur(girdi, beklenen):
    assert cozucu_mod.yonsuz_ilerle_duzelt(girdi) == (beklenen or girdi)


def test_donusten_sonra_ilerle_llm_e_yonuyle_gider(yakala):
    # yama acik (eski Faz 5 modeli geri uyumluluk modu): DRONE_YONSUZ_ILERLE_YAMASI=1 ile acilir
    c = cozucu_mod.KomutCozucu(llm_aktif=True, hizli_yol_aktif=False, onbellek_boyutu=0, yonsuz_ilerle_yamasi=True)
    c.coz('30 metre ileri git sonra 15 metre geri gel sonra 90 derece sola dön ve 20 metre ilerle')
    assert yakala.girdiler == ['30 m ileri git sonra 15 m geri gel sonra 90 ° sola dön ve 20 m ileri ilerle']
