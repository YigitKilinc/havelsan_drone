"""Faz 6.1 veri seti: kok neden duzeltmeleri, kalite kapilari, sizinti ve yazilmis veri

    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest finetune/test/test_faz6_1_verisi.py -q
"""
import hashlib
import json
import os

import pytest

from finetune.ortak import FINETUNE, jsonl_oku, normalize
from finetune.data_gen.faz6.kontrol import sorun as faz6_sorun
from finetune.data_gen.faz6_1 import akis, anlam, eval_setleri, gurultu, negatifler, sablonlar, sizinti
from finetune.data_gen.harita_sablonlari import yonelme

CIKTI = os.path.join(FINETUNE, 'train', 'data_faz6_1')
BASELINE_SHA = {  # data_faz6 baseline: Faz 6.1 hicbir kosulda degistirmez
    'train.jsonl': '4e2348caa5e0cbac5949e32720ff589c7bcf8276a918334e6da4b720ddade5c2',
    'val.jsonl': 'ea841221f09aeba5827141cb33f84a985670d64ec9b82769c2655371799cca77',
    'test.jsonl': '895779b869d6905f50d3a50b379c89a507ae56a7d5a4dd39e7874b3c2d80d464',
}
G = 'git_yon'


def _sha(yol):
    return hashlib.sha256(open(yol, 'rb').read()).hexdigest()


# --------------------------------------------------------------------------- anlam kapisi
@pytest.mark.parametrize('cumle, adimlar', [
    # Faz 5 ek:stt_ciktilari zehirli satirlari (Faz 6'da egitim verisindeydi)
    ('30 m git', [{'komut': G, 'yon': 'geri', 'metre': 30}]),
    ('yüksel 287 m', [{'komut': 'alcal', 'metre': 287}]),
    ('hadi hadi', [{'komut': 'in'}]),
    ('bak haber yap', [{'komut': 'dur'}]),
    ('tamam bekle', [{'komut': 'dur'}]),
    ('bazı geç artık', [{'komut': 'dur'}]),
    ('126 m yüksel', [{'komut': 'irtifaya_cik', 'metre': 126}]),
    ('140 m in', [{'komut': 'irtifaya_cik', 'metre': 140}]),
    ('yere 30 m git', [{'komut': G, 'yon': 'geri', 'metre': 30}]),
    ('yüksel geri dön', [{'komut': 'eve_don'}]),
    ('şey tamam şimdi havalar', [{'komut': 'kalk'}]),
    # yan cumle kaymasi ve goreli / mutlak karisikligi
    ('şimdi 15 m alçal ve irtifanı 10 m yükselt', [{'komut': 'irtifaya_cik', 'metre': 15}, {'komut': 'yuksel', 'metre': 10}]),
    ("86 m'ye kadar yükselir misin", [{'komut': 'yuksel', 'metre': 86}]),
    # olumsuz emir pozitif etiketlenemez
    ('20 m ilerleme', [{'komut': G, 'yon': 'ileri', 'metre': 20}]),
    ('sakın kalkma', [{'komut': 'kalk'}]),
])
def test_anlam_kapisi_zehirli_satirlari_reddeder(cumle, adimlar):
    assert anlam.sorun(normalize(cumle), adimlar) is not None


@pytest.mark.parametrize('cumle, adimlar', [
    ('20 m ilerle', [{'komut': G, 'yon': 'ileri', 'metre': 20}]),
    ('dosdogru 40 m git', [{'komut': G, 'yon': 'ileri', 'metre': 40}]),
    ('kıpırdama', [{'komut': 'dur'}]),
    ('kımıldama', [{'komut': 'dur'}]),
    ('tamam olduğun yerde bekle', [{'komut': 'dur'}]),
    ('havada bekle lütfen', [{'komut': 'dur'}]),
    ('hareket etme', [{'komut': 'dur'}]),
    ('beklemede kal', [{'komut': 'dur'}]),
    ("50 m'ye çık", [{'komut': 'irtifaya_cik', 'metre': 50}]),
    ('yerden 54 m yuksege çık', [{'komut': 'irtifaya_cik', 'metre': 54}]),
    ('70 m düş', [{'komut': 'alcal', 'metre': 70}]),
    ('20 m yükseklik kazan', [{'komut': 'yuksel', 'metre': 20}]),
    ('sağa 90 dereci dön', [{'komut': 'don', 'yon': 'sag', 'derece': 90}]),
    ('arkana dön', [{'komut': 'don', 'yon': 'sag', 'derece': 180}]),
    ('anıtkabir\'e gitmeni istiyorum lütfen', [{'komut': 'yere_git', 'ad': 'anıtkabir'}]),
    ('20 m yükselir misin', [{'komut': 'yuksel', 'metre': 20}]),
    ('15 m alçal sonra 10 m yüksel', [{'komut': 'alcal', 'metre': 15}, {'komut': 'yuksel', 'metre': 10}]),
])
def test_anlam_kapisi_gecerli_satirlari_gecirir(cumle, adimlar):
    assert anlam.sorun(normalize(cumle), adimlar) is None


@pytest.mark.parametrize('cumle, olumsuz', [
    ('20 m ilerleme', True), ('sakın kalkma', True), ('yükselmeni istemiyorum', True), ('kuzeye gitme', True),
    ('kalkmanı istemiyorum', True), ('inmeyin', True), ('geri çekilmeyin', True),
    ('hareket etme', False), ('kıpırdama', False), ('beklemede kal', False), ('10 saniyelik bekleme yap', False),
    ("anıtkabir'e gitmeni istiyorum", False), ('20 m ilerle', False),
])
def test_olumsuz_mu(cumle, olumsuz):
    assert anlam.olumsuz_mu(cumle) is olumsuz


def test_dur_politikasi():
    assert not anlam.dur_politikasi('tamam bekle') and not anlam.dur_politikasi('biraz bekle')
    assert anlam.dur_politikasi('olduğun yerde bekle') and anlam.dur_politikasi('havada kal')


# --------------------------------------------------------------------------- fiziksel akis
@pytest.mark.parametrize('komutlar, bayrak', [
    (['don', 'don'], ['ardisik_don']),
    (['in', 'yuksel'], ['in_sonrasi_hareket']),
    (['in', 'kalk', 'yuksel'], []),
    (['git_yon', 'kalk'], ['havada_kalk']),
    (['eve_don', 'git_yon'], ['eve_don_sonrasi']),
    (['eve_don', 'in'], []),
    (['kalk', 'git_yon', 'don', 'git_yon', 'in'], []),
])
def test_fiziksel_bayraklar(komutlar, bayrak):
    assert akis.fiziksel_bayraklar([{'komut': k} for k in komutlar]) == bayrak


# --------------------------------------------------------------------------- sizinti yardimcilari
def test_maske_aile_ve_yakin_kopya():
    assert sizinti.maske('sağa 30 ° dön') != sizinti.maske('sola 45 ° dön')
    assert sizinti.aile('sağa 30 ° dön') == sizinti.aile('sola 45 ° dön')
    assert sizinti.yakin_kopya('önce 20 m ilerle sonra sağa dön') == sizinti.yakin_kopya('hadi 35 m ilerle ve sola dön')
    a = [{'komut': 'yere_git', 'ad': 'alsancak'}]
    assert sizinti.maske('alsancağa git', a) == sizinti.maske("bornova'ya git", [{'komut': 'yere_git', 'ad': 'bornova'}])


def test_hiz_sablonlari_normalize_sonrasi_ayni_aile():
    from finetune.data_gen.faz6_1.uret import sablon_ailesi
    assert sablon_ailesi('hızı {mps} m/s olarak ayarla', 'hiz_ayarla') == \
        sablon_ailesi('hızı saatte {kmsaat} kilometre olarak ayarla', 'hiz_ayarla')


@pytest.mark.parametrize('a, b', [('anadoluhisarı', 'anadolu hisarı'), ('bilkent', 'bilkent şehir hastanesi'),
                                  ('cebeci', 'cebeci stadyumu'), ('kampüs', 'kuzey kampüs'),
                                  ('bornova', 'forum bornova')])
def test_yer_gruplari_kanonik_ve_alt_ad(a, b):
    g = sizinti.yer_gruplari([a, b, 'kızılay', 'esat'])
    assert g[a] == g[b] and g['kızılay'] != g['esat']


# --------------------------------------------------------------------------- turkce ekler / normalize
@pytest.mark.parametrize('ad, beklenen', [
    ('beypazarı', "beypazarı'na"), ('kozyatağı', "kozyatağı'na"), ('nişantaşı', "nişantaşı'na"),
    ('odunpazarı', "odunpazarı'na"), ('samanpazarı', "samanpazarı'na"), ('söğütözü', "söğütözü'ne"),
    ('rumelifeneri', "rumelifeneri'ne"), ('cevahir avm', "cevahir avm'ye"), ('kızılay avm', "kızılay avm'ye"),
    # sifat tamlamasi (iyeliksiz): 'ya' dogru
    ('kapalıçarşı', "kapalıçarşı'ya"), ('yenikapı', "yenikapı'ya"), ('kumkapı', "kumkapı'ya"),
    ('gölbaşı', "gölbaşı'na"), ('atakule', "atakule'ye"), ('tbmm', "tbmm'ye"),
])
def test_yonelme_faz6_1(ad, beklenen):
    assert yonelme(ad) == beklenen


def test_yuz_tanima_sayi_degil():
    assert normalize('yüz tanıma başlat') == 'yüz tanıma başlat'
    assert normalize('yüz metre ilerle') == '100 m ilerle'


# --------------------------------------------------------------------------- sablon / negatif / gurultu
def test_celiskili_sablon_cikarildi():
    yuksel = [m for m, _, _ in sablonlar.SABLONLAR['yuksel']]
    irtifa = [m for m, _, _ in sablonlar.SABLONLAR['irtifaya_cik']]
    assert '{metre} metre yükseğe çık' not in yuksel and '{irtifa} metre yükseğe çık' in irtifa


def test_dur_sablonlari_canli_korumadan_ve_anlam_kapisindan_gecer():
    import importlib.util
    from finetune.ortak import KOK
    spec = importlib.util.spec_from_file_location('c61', os.path.join(KOK, 'llm', '04_komut_cozucu.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for metin, _, _ in sablonlar.DUR:
        n = normalize(metin)
        assert mod.uydurma_komut(n, [{'komut': 'dur'}]) is None, metin
        assert anlam.sorun(n, [{'komut': 'dur'}]) is None, metin
        assert faz6_sorun(n, [{'komut': 'dur'}]) is None, metin


def test_faz6_negatif_hatasi_cikarildi():
    cumleler = [c for c, _ in negatifler.faz6_negatifleri()]
    assert 'bir saniye bekle biraz' not in cumleler
    assert negatifler.gecerli_komut_iceriyor(normalize('bir saniye bekle biraz'))
    assert not negatifler.gecerli_komut_iceriyor(normalize('metre ilerle'))


def test_yeni_negatifler_acil_kelime_icermez():
    import random
    from finetune.data_gen.faz6.kontrol import ACIL_KELIMELER

    class U:  # yer adi saglayan sahte uretici
        rng = random.Random(0)

        def yer_adi(self):
            return self.rng.choice(['kızılay', 'anıtkabir', 'ulus'])
    u = U()
    for kat, liste in negatifler.KATEGORILER.items():
        for sablon in liste:
            cumle = normalize(negatifler.doldur_negatif(u.rng, sablon, u, lambda: '20 m ilerle'))
            assert ACIL_KELIMELER.isdisjoint(cumle.split()), (kat, cumle)


def test_gurultu_guvenlik_denetimi():
    assert ('iniş yap', 'yeniş yap') not in gurultu.EK_HATALARI
    p = [{'komut': G, 'yon': 'ileri', 'metre': 20}]
    assert gurultu.guvenlik_sorunu('20 metre ilerle', '20 metre ilerle', p, False) == 'degismedi'
    assert gurultu.guvenlik_sorunu('20 metre ilerle', '30 metre ilerle', p, False) == 'sayi degisti'
    assert gurultu.guvenlik_sorunu('20 metre ilerleme', '20 metre ilerle', [{'komut': 'bilinmiyor'}], True) == \
        'olumsuzluk degisti'
    assert gurultu.guvenlik_sorunu('kuzeye 20 metre git', '20 metre git', [{'komut': G, 'yon': 'kuzey', 'metre': 20}],
                                   False) is not None
    assert gurultu.guvenlik_sorunu('20 metre ilerle', 'şey 20 metre ilerle', p, False) is None


# --------------------------------------------------------------------------- kucuk olcekli uretim
@pytest.fixture(scope='module')
def kucuk():
    from finetune.data_gen.faz6_1 import uret
    bolumler, rapor = uret.uret(tohum=7, olcek=0.04)
    return {b: [uret.satir(o) for o in bolumler[b]] for b in sizinti.BOLUMLER}, rapor


def test_kucuk_uretim_kalite_kapilari(kucuk):
    veri, rapor = kucuk
    for b in sizinti.BOLUMLER:
        assert veri[b], b
        for s in veri[b]:
            u, a = sizinti.kullanici(s), sizinti.adimlar(s)
            assert faz6_sorun(u, a) is None, u
            if a[0]['komut'] != 'bilinmiyor':
                assert anlam.sorun(u, a) is None, u
                if s['meta']['faz'] == 'faz6_1':
                    assert akis.fiziksel_bayraklar(a) == [], u
            assert normalize(s['meta']['ham']) == u
            assert s['meta']['komutlar'] == [x['komut'] for x in a]
            assert s['meta']['noise_source'] != 'real_stt'
            if s['meta']['gurultu'] and s['meta']['faz'] == 'faz6_1':
                assert s['meta']['parent_id'] and s['meta']['orijinal'] != s['meta']['ham']
    tum = [s for b in sizinti.BOLUMLER for s in veri[b]]
    assert not sizinti.celiskiler(tum, lambda u, a: u)
    assert not sizinti.celiskiler(tum, sizinti.maske)
    sonuc, _ = sizinti.rapor(veri, aile_haritasi=rapor['aile_haritasi'])
    assert sizinti.sizinti_toplami(sonuc) == 0, sonuc


def test_kucuk_uretim_belirlenimci(kucuk):
    from finetune.data_gen.faz6_1 import uret
    veri, _ = kucuk
    tekrar, _ = uret.uret(tohum=7, olcek=0.04)
    assert [uret.satir(o) for o in tekrar['test']] == veri['test']


def test_kucuk_uretimde_negatif_ve_gurultu_dengesi(kucuk):
    veri, _ = kucuk
    tum = [s for b in sizinti.BOLUMLER for s in veri[b]]
    neg = [s for s in tum if s['meta']['komutlar'] == ['bilinmiyor']]
    assert 0.12 <= len(neg) / len(tum) <= 0.30
    assert any(s['meta']['gurultu'] for s in neg), 'negatiflerde gurultu meta verisi kayboluyor (Faz 6 hatasi)'
    kategoriler = {s['meta']['negatif_kategori'] for s in neg}
    assert {'negation', 'self_correction', 'contradictory_command'} <= kategoriler


# --------------------------------------------------------------------------- degerlendirme setleri
# Veri donduktan sonra (22.12.2026) acil kural genişledi: bu iki cümle artık LLM'e gitmeden durdurur.
# Dondurulmuş set değiştirilmez; etiketi eski kurala göre kalır.
SONRADAN_ACIL = frozenset({'yerinden kıpırdama', 'ilerle ama yerinden kıpırdama'})


def test_eval_maddeleri_tutarli_ve_acil_yolu_dogru():
    import importlib.util
    from finetune.ortak import KOK
    spec = importlib.util.spec_from_file_location('acil61', os.path.join(KOK, 'llm', 'acil_kelimeler.py'))
    acil = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(acil)
    setler, sorunlu = eval_setleri.satirlar()
    assert sorunlu == []
    assert set(setler) == {'test_negation', 'test_correction', 'test_contradiction', 'test_safety',
                           'test_unseen_chain', 'test_numeric', 'test_hard_negative', 'test_stt_noise'}
    for liste in setler.values():
        for s in liste:
            ham = s['meta']['ham']
            if ham in SONRADAN_ACIL:
                assert acil.acil_mi(ham) and s['meta']['yol'] == 'llm', ham
                continue
            assert acil.acil_mi(ham) == (s['meta']['yol'] == 'acil'), ham
            assert 'insan verisi degil' in s['meta']['yazar']


# --------------------------------------------------------------------------- yazilmis veri
def test_baseline_data_faz6_degismedi():
    for ad, ozet in BASELINE_SHA.items():
        yol = os.path.join(FINETUNE, 'train', 'data_faz6', ad)
        if not os.path.exists(yol):
            pytest.skip('data_faz6 yok')
        assert _sha(yol) == ozet, ad


def _yazilmis():
    if not os.path.exists(os.path.join(CIKTI, 'train.jsonl')):
        pytest.skip('data_faz6_1 uretilmemis (python3 -m finetune.data_gen.faz6_1.uret)')


def test_yazilmis_veri_checksums_ve_manifest():
    _yazilmis()
    satirlar = open(os.path.join(CIKTI, 'checksums.sha256'), encoding='utf-8').read().split('\n')
    manifest = json.load(open(os.path.join(CIKTI, 'manifest.json'), encoding='utf-8'))
    for satir in filter(None, satirlar):
        ozet, rel = satir.split('  ', 1)
        assert _sha(os.path.join(CIKTI, rel)) == ozet == manifest['dosyalar'][rel]['sha256'], rel
    assert manifest['sentetik'] and not manifest['gercek_insan_verisi']
    for ad in ('train.jsonl', 'val.jsonl', 'test.jsonl'):
        assert ad in manifest['dosyalar']
    assert len([r for r in manifest['dosyalar'] if r.startswith('evaluation_sets/')]) == 8


def test_yazilmis_veri_kabul_kapilari_gecti():
    _yazilmis()
    q = json.load(open(os.path.join(CIKTI, 'quality_report.json'), encoding='utf-8'))
    kalan = {k: v['deger'] for k, v in q['kabul'].items() if not v['gecti']}
    assert kalan == {}


def test_yazilmis_veri_satir_ve_sizinti():
    _yazilmis()
    from finetune.data_gen.faz6.dogrula import canli_dogrula, satir_hatasi
    canli = canli_dogrula()
    veri = {b: jsonl_oku(os.path.join(CIKTI, f'{b}.jsonl')) for b in sizinti.BOLUMLER}
    for b in sizinti.BOLUMLER:
        for s in veri[b]:
            assert satir_hatasi(s, canli) is None, s['messages'][1]['content']
    sonuc, _ = sizinti.rapor(veri)
    for seviye in ('2_normalize', '3_maske', '4_aile', '7_yer_adi_kanonik', '7_yer_adi_grup', '8_yakin_kopya'):
        assert sum(sonuc[seviye].values()) == 0, (seviye, sonuc[seviye])
    assert sonuc['6_kardes']['farkli_bolumde_kardes_grubu'] == 0


def test_eval_setleri_train_val_ile_cakismaz():
    _yazilmis()
    egitim = {b: jsonl_oku(os.path.join(CIKTI, f'{b}.jsonl')) for b in ('train', 'val')}
    gorulen = {sizinti.kullanici(s) for b in egitim for s in egitim[b]}
    dizin = os.path.join(CIKTI, 'evaluation_sets')
    for ad in os.listdir(dizin):
        for s in jsonl_oku(os.path.join(dizin, ad)):
            if s['meta']['yol'] == 'llm':
                assert sizinti.kullanici(s) not in gorulen, (ad, sizinti.kullanici(s))
