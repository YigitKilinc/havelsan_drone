"""Faz 6 veri seti: duzeltilen uretim hatalari, kalite kapilari, sizinti ve yazilmis dosyalarin denetimi"""
import json
import os
import random

import pytest

from finetune.data_gen import cesitleme
from finetune.data_gen import harita_sablonlari as hs
from finetune.data_gen.faz6 import faz5_temizle, gurultu, uret, yerler
from finetune.data_gen.faz6.dogrula import canli_dogrula, denetle, satir_hatasi
from finetune.data_gen.faz6.kontrol import dogrula_faz6, sorun
from finetune.data_gen.stt_gurultusu import tr_buyuk, whisper_bicimi
from finetune.ortak import jsonl_oku, normalize

VERI = uret.CIKTI


# ---------------------------------------------------------------- duzeltilen Faz 5 hatalari
def test_whisper_bicimi_turkce_buyuk_harf():
    assert tr_buyuk('i') == 'İ' and tr_buyuk('ı') == 'I'
    for cumle in ('irtifayı 30 metre yap', 'ileri 20 metre git', 'in'):
        assert normalize(whisper_bicimi(random.Random(0), cumle)).startswith(cumle.split()[0])


@pytest.mark.parametrize('ad, beklenen', [
    ('gölbaşı', "gölbaşı'na"), ('çayyolu', "çayyolu'na"), ('hamamönü', "hamamönü'ne"),
    ('kemeraltı', "kemeraltı'na"), ('anıtkabir', "anıtkabir'e"), ('atakule', "atakule'ye"),
    ('gençlik parkı', "gençlik parkı'na"), ('bahçeli', "bahçeli'ye"), ('tbmm', "tbmm'ye"), ('odtü', "odtü'ye"),
])
def test_iyelikli_yonelme(ad, beklenen):
    assert hs.yonelme(ad) == beklenen


@pytest.mark.parametrize('ekli, beklenen', [
    ("alsancak'a", 'alsancağa'), ("kuzguncuk'a", 'kuzguncuğa'), ("odakule'ye", 'odakuleye'),
    ("bilkent'e", 'bilkente'), ("konak'a", 'konağa'), ("gölbaşı'na", 'gölbaşına'),
])
def test_kesmesiz_yumusama(ekli, beklenen):
    assert hs.kesmesiz(ekli) == beklenen


def test_yumusamis_ad_cumlede_taninir():
    assert hs.ad_gecer_mi('alsancak', 'alsancağa git') and hs.ad_gecer_mi('alsancak', 'alsancaga git')
    assert not hs.ad_gecer_mi('alsancak', 'bornovaya git')


def test_cok_adimli_cumle_tek_adim_sablonunda_yok():
    """'kalk ve X metreye çık' iki adimdir: tek adimlik kalk sablonlarinda olmamali"""
    assert not [s for s in cesitleme.CESITLEME['kalk'] if ' ve ' in s and '{irtifa}' in s]


@pytest.mark.parametrize('girdi, beklenen', [
    ('bina', 'bina'), ('yüzde elli', 'yüzde 50'), ('bir beş metre yüksel', 'bir 5 m yüksel'),
    ('50 km/h ile git', '13.89 m s ile git'), ('ileri 324 metre saatte 45 kilometre ile uç', 'ileri 324 m 12.5 m s ile uç'),
    ('hızını kırk kilometre saate ayarla', 'hızını 11.11 m s ayarla'), ('on beşe çık', "15'e çık"),
])
def test_normalize_hatalari_duzeldi(girdi, beklenen):
    assert normalize(girdi) == beklenen


def test_faz5_satir_temizligi():
    def satir(ham, user, adimlar, sablon='x', gurultu=''):
        return {'messages': [{}, {'content': user}, {'content': json.dumps({'adimlar': adimlar})}],
                'meta': {'ham': ham, 'sablon': sablon, 'gurultu': gurultu, 'kaynak': 'x'}}
    ham, _, d = faz5_temizle.satiri_temizle(satir('Irtifayı 30 metre yap.', 'ırtifayı 30 m yap',
                                                  [{'komut': 'irtifaya_cik', 'metre': 30}], gurultu='bicim'))
    assert normalize(ham) == 'irtifayı 30 m yap' and 'buyuk_i' in d
    ham, _, d = faz5_temizle.satiri_temizle(satir("gölbaşı'ya git", "gölbaşı'ya git",
                                                  [{'komut': 'yere_git', 'ad': 'gölbaşı'}]))
    assert ham == "gölbaşı'na git" and 'yonelme' in d
    ham, _, _ = faz5_temizle.satiri_temizle(satir('alsancaka uç', 'alsancaka uç', [{'komut': 'yere_git', 'ad': 'alsancak'}]))
    assert ham == 'alsancağa uç'
    _, adimlar, d = faz5_temizle.satiri_temizle(satir('kalk ve 30 metreye çık', "kalk ve 30 m'ye çık",
                                                      [{'komut': 'kalk', 'irtifa_m': 30}], faz5_temizle.KALK_CIK_SID))
    assert adimlar == [{'komut': 'kalk'}, {'komut': 'irtifaya_cik', 'metre': 30}] and 'kalk_cik' in d
    _, adimlar, _ = faz5_temizle.satiri_temizle(satir('bekle', 'bekle', [{'komut': 'dur'}], faz5_temizle.BEKLE_DUR_SID))
    assert adimlar == [{'komut': 'bilinmiyor'}]


# ---------------------------------------------------------------- kalite kapilari
def test_kontrol_kurallari():
    assert sorun('20 m ilerle', [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 20}]) is None
    assert sorun('20 m ilerle', [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 25}]).startswith('sayi')
    assert sorun('sağa dön', [{'komut': 'don', 'yon': 'sag', 'derece': 90}]) is None
    assert sorun('arkana dön', [{'komut': 'don', 'yon': 'sag', 'derece': 180}]) is None
    assert sorun('sağa dön', [{'komut': 'don', 'yon': 'sag', 'derece': 180}]).startswith('sayi')
    assert sorun('kuzeye 10 saniye uç', [{'komut': 'git_yon', 'yon': 'kuzey', 'saniye': 10}]) is None
    assert sorun('20 m ileri 6 m s ile git', [{'komut': 'git_yon', 'yon': 'ileri', 'metre': 20, 'hiz': 6}]) is None
    assert sorun("alsancağa git", [{'komut': 'yere_git', 'ad': 'alsancak'}]) is None
    assert sorun('30 m ilerle', [{'komut': 'bilinmiyor'}]) is None
    assert sorun('hemen dur', [{'komut': 'bilinmiyor'}]).startswith('acil')
    assert sorun("1000'a git", [{'komut': 'bilinmiyor'}]).startswith('normalize sizintisi')
    with pytest.raises(ValueError):
        dogrula_faz6([{'komut': 'git_yon', 'yon': 'ileri', 'metre': 5, 'saniye': 3}])
    with pytest.raises(ValueError):
        dogrula_faz6([{'komut': 'bekle', 'saniye': 3, 'hiz': 2}])


def test_yer_adlari_kurallara_uyuyor():
    adlar = [normalize(a) for a, _ in yerler.hepsi()]
    assert len(set(adlar)) == len(adlar), 'tekrarlanan yer adi'
    assert len(set(adlar) | {normalize(a) for a in hs.YER_ADLARI}) >= 300
    for ad in adlar:
        assert sorun(f'{hs.yonelme(ad)} git', [{'komut': 'yere_git', 'ad': ad}]) is None, ad
        assert sorun(f'{hs.kesmesiz(hs.yonelme(ad))} uç', [{'komut': 'yere_git', 'ad': ad}]) is None, ad


def test_gurultu_sayi_kelimelerini_bozmaz():
    rng = random.Random(1)
    for _ in range(200):
        assert gurultu.harf_dusur(rng, 'ön tarafa dört metre yüksel', 1.0).split()[0:3] == ['ön', 'tarafa', 'dört']


@pytest.fixture(scope='module')
def kucuk():
    return uret.uret(tohum=7, olcek=0.03)


def test_uretim_tekrarlanabilir(kucuk):
    tekrar, _ = uret.uret(tohum=7, olcek=0.03)
    assert [o['norm'] for o in tekrar['test']] == [o['norm'] for o in kucuk[0]['test']]
    assert [o['adimlar'] for o in tekrar['train']] == [o['adimlar'] for o in kucuk[0]['train']]


def test_kucuk_uretim_temiz(kucuk, tmp_path):
    bolumler, _ = kucuk
    for b in uret.BOLUMLER:
        from finetune.ortak import jsonl_yaz
        jsonl_yaz(str(tmp_path / f'{b}.jsonl'), [uret.satir(o) for o in bolumler[b]])
    hatalar, sizinti = denetle(str(tmp_path))
    assert not hatalar, hatalar[:5]
    assert not any(sizinti.values())


# ---------------------------------------------------------------- yazilmis veri seti (finetune/train/data_faz6)
veri_var = pytest.mark.skipif(not os.path.exists(os.path.join(VERI, 'train.jsonl')), reason='data_faz6 uretilmemis')


@pytest.fixture(scope='module')
def veri():
    return {b: jsonl_oku(os.path.join(VERI, f'{b}.jsonl')) for b in uret.BOLUMLER}


@veri_var
def test_yazilmis_veri_tum_kontrollerden_gecer():
    hatalar, sizinti = denetle(VERI)
    assert not hatalar, hatalar[:10]
    assert set(sizinti.values()) == {0}


@veri_var
def test_canli_sema_yuklenir_ve_ornegi_kabul_eder(veri):
    assert canli_dogrula() is not None
    assert satir_hatasi(veri['train'][0], canli_dogrula()) is None


@veri_var
def test_eski_ve_yeni_birlikte_ve_izlenebilir(veri):
    for b, satirlar in veri.items():
        faz = {s['meta']['faz'] for s in satirlar}
        assert faz == {'faz5', 'faz6'}, b
    faz5 = sum(1 for s in veri['train'] if s['meta']['faz'] == 'faz5')
    assert faz5 >= 0.99 * len(jsonl_oku(os.path.join(faz5_temizle.VERI_FAZ5, 'train.jsonl')))
    assert 20000 <= len(veri['train'])


@veri_var
def test_dagilim_hedefleri(veri):
    yeni = [s for s in veri['train'] if s['meta']['faz'] == 'faz6']
    neg = sum(1 for s in yeni if s['meta']['komutlar'] == ['bilinmiyor'])
    assert 0.12 <= neg / len(yeni) <= 0.15
    adim = {s['meta']['adim_sayisi'] for s in yeni}
    assert {1, 2, 3, 4, 5} <= adim
    komutlar = {k for s in yeni for k in s['meta']['komutlar']}
    assert {'yere_git', 'yakin_yere_git', 'git_yon', 'don', 'kalk', 'bilinmiyor', 'hiz_ayarla'} <= komutlar


@veri_var
def test_yonsuz_ilerle_hep_ileri(veri):
    """yon kelimesi olmayan 'X m ilerle' adimi: etiket her zaman ileri (canli test hatasi)"""
    bulunan = 0
    for s in veri['train'] + veri['test']:
        user = s['messages'][1]['content']
        adimlar = json.loads(s['messages'][2]['content'])['adimlar']
        if s['meta']['kaynak'] == 'zincir_kritik' and len(adimlar) >= 4 and 'ilerle' in user:
            bulunan += 1
        if user.endswith(' m ilerle') and len(adimlar) == 1 and adimlar[0]['komut'] == 'git_yon' and \
                len(user.split()) == 3:
            assert adimlar[0]['yon'] == 'ileri', user
    assert bulunan > 100


@veri_var
def test_ozel_ad_tur_kelimesi_icerse_de_yere_git(veri):
    ornekler = [json.loads(s['messages'][2]['content'])['adimlar'] for s in veri['test']]
    adlar = {a['ad'] for adimlar in ornekler for a in adimlar if a['komut'] == 'yere_git'}
    assert any('hastane' in a for a in adlar) and any(a.endswith(('parkı', 'park')) for a in adlar)
