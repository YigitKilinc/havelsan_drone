"""Sayı + birim söyleyiş envanteri: iki normalizasyon (LLM/eğitim ve hızlı yol) aynı anlamı üretmeli"""
import importlib.util
import json
import os

import pytest

KOK = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def _yukle(ad, dosya):
    spec = importlib.util.spec_from_file_location(ad, os.path.join(KOK, 'llm', dosya))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hizli_mod = _yukle('sayi_fast_path', '03_fast_path.py')
hizli_norm = _yukle('sayi_normalizer', '02_turkce_normalizasyon.py').normalize_et
from command_parser.normalize import normalize as llm_norm  # noqa: E402 (02 yolu ekler)

# (cümle, LLM girdisi[, hızlı yol metni]); üçüncü yoksa iki çıktı aynıdır
ENVANTER = [
    # ondalık: virgül / nokta
    ('sıfır virgül sekiz metre in', '0.8 m in'),
    ('üç virgül iki metre yüksel', '3.2 m yüksel'),
    ('üç virgül yirmi beş metre yüksel', '3.25 m yüksel'),
    ('sıfır virgül sıfır beş metre in', '0.05 m in'),
    ('iki nokta yetmiş beş metreye çık', "2.75 m'ye çık"),
    ('on iki virgül beşe çık', "12.5'e çık"),
    ('3 virgül 5 metre', '3.5 m'),
    ('3 nokta sıfır beş metre', '3.05 m'),
    ('on virgül sıfır metre', '10 m'),
    ('bir virgül beş metre alçal', '1.5 m alçal'),
    ('kırk bir nokta sıfır sekiz enlem yirmi dokuz nokta sıfır bir boylam', '41.08 enlem 29.01 boylam'),
    ('otuz dokuz nokta dokuz bir iki enlem', '39.912 enlem'),  # basamak basamak
    ('dört virgül beş dakika bekle', '270 saniye bekle'),
    ('1,5 metre in', '1.5 m in'),
    # masum "nokta" / "virgül"
    ('bir nokta belirle', 'bir nokta belirle'),
    ('iki nokta belirle', '2 nokta belirle'),
    ('nokta üç metre ileride', 'nokta 3 m ileride'),
    ('on metre virgül sonra beş metre in', '10 m virgül sonra 5 m in'),
    ('üç virgül on iki buçuk', '3 virgül 12.5'),
    # buçuk / yarım / çeyrek
    ('iki buçuk metre in', '2.5 m in'),
    ('3 buçuk metre in', '3.5 m in'),
    ('bi buçuk metre in', '1.5 m in'),
    ('yarım metre in', '0.5 m in'),
    ('çeyrek metre in', '0.25 m in'),
    ('üç çeyrek metre in', '0.75 m in'),
    ('yarım kilometre yüksel', '500 m yüksel'),
    ('on ikiye çeyrek kala kalk', "12'ye çeyrek kala kalk"),
    # santim, metre + santim
    ('dört yüz santim yüksel', '4 m yüksel'),
    ('elli santimetre yüksel', '0.5 m yüksel'),
    ('150 cm yüksel', '1.5 m yüksel'),
    ('50cm yüksel', '0.5 m yüksel'),
    ('bir santim in', '0.01 m in'),
    ('yirmi santime in', "0.2 m'ye in"),
    ('yirmi otuz santim yüksel', '0.2 0.3 m yüksel'),
    ('otuz metre elli santim git', '30.5 m git'),
    ('5 metre 5 cm git', '5.05 m git'),
    ("1 m 50 cm'ye çık", "1.5 m'ye çık"),
    ('iki metre ve elli santim yüksel', '2.5 m yüksel'),
    ('masa yüz altmış beş santim', 'masa 165 santim'),  # eşya ölçüsü: eğitimdeki negatif aynen
    # kilometre
    ('iki km ileri git', '2000 m ileri git'),
    ('bir buçuk km ileri git', '1500 m ileri git'),
    ('2 kilo metre ileri git', '2000 m ileri git'),
    ('1 km 200 metre ileri git', '1200 m ileri git'),
    ('saatte 30 km 200 metre ileri git', '8.33 m s 200 m ileri git'),  # hız + mesafe toplanmaz
    # süre
    ('yarım dakika bekle', '30 saniye bekle'),
    ('çeyrek dakika bekle', '15 saniye bekle'),
    ('bir buçuk dakika bekle', '90 saniye bekle'),
    ('1,5 dk bekle', '90 saniye bekle'),
    ('10sn bekle', '10 saniye bekle'),
    ('1 dakika 15 saniye bekle', '75 saniye bekle'),
    ('bir dakika yirmi saniye bekle', '80 saniye bekle'),
    ('2 dk 30 sn bekle', '150 saniye bekle'),
    ('1 dakika ve 15 saniye bekle', '75 saniye bekle'),
    ('beş altı dakika bekle', '300 360 saniye bekle'),
    ('yarım dakikalığına bekle', '30 saniyeliğine bekle'),
    ('iki dakikalık bekleme yap', '120 saniyelik bekleme yap'),
    ('yarım saat bekle', '1800 saniye bekle'),
    ('iki saat sonra', '2 saat sonra'),
    ('kaç dakika uçabilirsin', 'kaç dakika uçabilirsin'),
    # hız: modelin eğitimde gördüğü "N m s hızla"
    ('saniyede altı metreyle ileri otuz üç metre git', '6 m s hızla ileri 33 m git'),
    ('saniyede 5 metre ile ileri git', '5 m s hızla ileri git'),
    ('saniyede üç buçuk metrelik hızla git', '3.5 m s hızla git'),
    ('hızını saniyede dört metre yap', 'hızını 4 m s yap'),
    # eğitimde görülen biçimler LLM'e aynen gider; hızlı yol "m s" kullanır
    ('saniyede beş metre hızla git', 'saniyede 5 m hızla git', '5 m s hızla git'),
    ('hızını saniyede sekiz metreye ayarla', "hızını saniyede 8 m'ye ayarla", 'hızını 8 m s ayarla'),
    ('hızı saniyede 5 metre olarak ayarla', 'hızı saniyede 5 m olarak ayarla', 'hızı 5 m s olarak ayarla'),
    ('10 saniyede 5 metre git', '10 saniyede 5 m git'),
    ('dakikada altmış metre hızla git', '1 m s hızla git'),
    ('saatte 36 kilometreyle ileri git', '10 m s hızla ileri git'),
    ('saatte 36 kilometreyle git', 'saatte 36 kilometreyle git', '10 m s hızla git'),  # eğitimdeki negatif aynen
    ('Iki metre in', '2 m in'),
    ('I\u0307ki metre in', '2 m in'),  # ayrık İ (NFD)
    ('saatte 18 kilometre ile git', '5 m s ile git'),
    ("hızını saatte 36 km'ye çıkar", 'hızını 10 m saniyeye çıkar'),
    ('36 km hızla git', '10 m s hızla git'),
    ('36 km/h hızla git', '10 m s hızla git'),
    ('36 kmh ile git', '10 m s ile git'),
    ('5 m/s hızla git', '5 m s hızla git'),
    ('5 mps hızla git', '5 m s hızla git'),
    # eksi
    ('eksi on metreye in', "eksi 10 m'ye in"),
    ('-10 metreye in', "eksi 10 m'ye in"),
    ('−5 metre in', 'eksi 5 m in'),
    ('ileri -7 metre git', 'ileri eksi 7 m git'),
    ('negatif on metre yüksel', 'eksi 10 m yüksel'),
    ('eksi üç virgül beş metre in', 'eksi 3.5 m in'),
    ('enlem -33.5 boylam -70.6', 'enlem eksi 33.5 boylam eksi 70.6'),
    ('10-15 metre yüksel', '10 15 m yüksel'),
    ('10 - 15 metre yüksel', '10 15 m yüksel'),
    ('a-b', 'a b'),
    # açı
    ('doksan derece sağa dön', '90 ° sağa dön'),
    ('çeyrek tur sağa dön', '90 ° sağa dön'),
    ('yarım tur dön', '180 ° dön'),
    ('kendi etrafında tam tur dön', 'kendi etrafında 360 ° dön'),
    ('bir tur dön', '360 ° dön'),
    ('kulenin etrafında tam tur at', 'kulenin etrafında tam tur at'),  # yörünge: dönüş değil
    ('iki tur at', '2 tur at'),
    # ascii
    ('yirmi uc metre yüksel', '23 m yüksel'),
    ('yirmi uc metre uc', '23 m uc', '23 m git'),
    ('on metre uc uc saniye bekle', '10 m uc 3 saniye bekle', '10 m git 3 saniye bekle'),
    ('uc metre in', '3 m in'),
    ('uc yuz metre in', '300 m in'),
    ('uc bucuk metre in', '3.5 m in'),
    ('uc virgul bes metre in', '3.5 m in'),
    ('yirmi uce in', "23'e in"),
    ('hedef yirmi uc olsun', 'hedef 23 olsun'),
    ('kuzey yirmi uc', 'kuzey 20 uc', 'kuzey 20 git'),
    ('yirmi metre uc', '20 m uc', '20 m git'),
    ('yirmi uç metre yüksel', '23 m yüksel'),
    ('dort metre in', '4 m in'),
    ('altmis bes metre in', '65 m in'),
    ('yuz kirk metre in', '140 m in'),
    ('yetmis sekiz metre in', '78 m in'),
    ('sifir virgul alti metre in', '0.6 m in'),
    ('dorde in', "4'e in"),
    ('ön tarafa git', 'ön tarafa git'),
    ('yuz tanima baslat', 'yuz tanima baslat'),
    ('beste çal', 'beste çal'),
    # bitişik
    ('yirmibeş metre yüksel', '25 m yüksel'),
    ('yüzelli metreye çık', "150 m'ye çık"),
    ('onikiye çık', "12'ye çık"),
    ("onbeş'e çık", "15'e çık"),
    ('ikibuçuk metre in', '2.5 m in'),
    ('beşmetre in', '5 m in'),
    ('birbirine bak', 'birbirine bak'),
    # rakam + kelime, binlik
    ('2 bin 500 metre in', '2500 m in'),
    ('5 yüz metre in', '500 m in'),
    ('1.500 metre in', '1500 m in'),
    ('0.500 metre in', '0.500 m in'),
    # toplanmayan sayılar, zamirler
    ('bir elli metre yüksel', 'bir 50 m yüksel'),
    ('iki üç metre yüksel', '2 3 m yüksel'),
    ('ondan sonra on metre in', 'ondan sonra 10 m in'),
    ('bu yüzden dur', 'bu yüzden dur'),
]


@pytest.mark.parametrize('satir', ENVANTER, ids=lambda s: s[0])
def test_envanter(satir):
    cumle, llm, hizli = satir if len(satir) == 3 else (*satir, satir[1])
    assert llm_norm(cumle) == llm
    assert hizli_norm(cumle) == hizli


@pytest.mark.parametrize('cumle', ['eksi on metreye in', '-10 metre yüksel', 'ileri eksi yedi metre git'])
def test_eksi_hizli_yola_girmez(cumle):
    assert hizli_mod.coz(hizli_norm(cumle)) is None


@pytest.mark.parametrize('cumle, adim', [
    ('dört yüz santim yüksel', {'komut': 'yuksel', 'metre': 4.0}),
    ('1 dakika 15 saniye doğuya uç', {'komut': 'git_yon', 'yon': 'dogu', 'saniye': 75.0}),
    ('saniyede altı metreyle doğuya otuz üç metre uç', {'komut': 'git_yon', 'yon': 'dogu', 'metre': 33.0, 'hiz': 6.0}),
    ('sıfır virgül sıfır beş metre in', {'komut': 'alcal', 'metre': 0.05}),
])
def test_hizli_yol_degeri(cumle, adim):
    assert hizli_mod.coz(hizli_norm(cumle)) == {'adimlar': [adim]}


def test_egitim_verisiyle_uyum():
    """model bu girdilerle eğitildi: ham cümlenin normalize çıktısı eğitimdekiyle birebir aynı kalmalı"""
    klasor = os.path.join(KOK, 'finetune', 'train', 'data_faz6_1')
    if not os.path.isdir(klasor):
        pytest.skip('data_faz6_1 yok')
    for bolum in ('train', 'val', 'test'):
        with open(os.path.join(klasor, f'{bolum}.jsonl'), encoding='utf-8') as f:
            for satir in map(json.loads, f):
                assert llm_norm(satir['meta']['ham']) == satir['messages'][1]['content']
