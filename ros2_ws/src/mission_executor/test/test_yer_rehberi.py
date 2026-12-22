"""yer rehberi: ek almış yer adları, irtifa söyleyişleri, eşleşmemesi gereken cümleler (ROS'suz)"""
import pytest

from mission_executor.yer_rehberi import kayitli_ad_bul, yakin_yer_komutu_coz, yer_komutu_coz, yerleri_yukle

YERLER = yerleri_yukle()


# girdiler llm/02 normalize çıktısı biçimindedir ("uç" -> "git", "on beş metre" -> "15 m")
@pytest.mark.parametrize('metin, ad, irtifa', [
    ('armadaya git', 'Armada AVM', 0), ("armada'ya git", 'Armada AVM', 0), ('armadaya 20 m git', 'Armada AVM', 20),
    ('armadaya 20 m irtifada git', 'Armada AVM', 20), ('odtüye 15 m yükseklikten git', 'ODTÜ', 15),
    ("odtü'ye 15 m irtifadan git", 'ODTÜ', 15), ("odtüye 15 m'den git", 'ODTÜ', 15),
    ('15 m irtifadan odtüye git', 'ODTÜ', 15), ('12.5 m yükseklikte atakuleye git', 'Atakule', 12.5),
    ('odtüye 30 m irtifayla git', 'ODTÜ', 30), ('odtüye doğru 10 m irtifada git', 'ODTÜ', 10),
    ('kızılaya doğru yola koyul', 'Kızılay Meydanı', 0), ('kızılaya doğru git', 'Kızılay Meydanı', 0),
    ("armada'ya kadar git", 'Armada AVM', 0), ('armadaya kadar uçuver', 'Armada AVM', 0),
    ('beni atakuleye kadar götürsene', 'Atakule', 0), ('kızılay meydanına git', 'Kızılay Meydanı', 0),
    ('odtü kampüsüne git', 'ODTÜ', 0), ('orta doğu teknik üniversitesine git', 'ODTÜ', 0),
    ('armada alışveriş merkezine git', 'Armada AVM', 0), ("armada avm'ye git", 'Armada AVM', 0),
    ('anıt kabire git', 'Anıtkabir', 0), ('anıtkebire git', 'Anıtkabir', 0), ('anitkabire git', 'Anıtkabir', 0),
    ('kizilaya dogru git', 'Kızılay Meydanı', 0), ('rotayı anıtkabir olarak belirle', 'Anıtkabir', 0),
    ("rotayı anıtkabir'e ayarla", 'Anıtkabir', 0), ('hedefimiz atakule', 'Atakule', 0), ('git atakuleye', 'Atakule', 0),
    ('atakulenin üstüne git', 'Atakule', 0), ('kızılay yönüne git', 'Kızılay Meydanı', 0),
    ('armadaya gider misin', 'Armada AVM', 0), ('hadi armadaya gidelim', 'Armada AVM', 0),
    ('odtüye git hemen', 'ODTÜ', 0),
])
def test_kayitli_yer(metin, ad, irtifa):
    yer, bulunan = yer_komutu_coz(metin, YERLER)
    assert (yer.ad, bulunan) == (ad, irtifa)


@pytest.mark.parametrize('metin', [
    'odtüye gitme', 'odtüye git me', 'sakın odtüye git', 'odtüye bakmadan yüksel', 'odtüye bak', 'odtüye gitmeden in',
    'odtüye git sonra in', 'odtüye git ve in', 'kalk ve odtüye git', 'odtüden git', 'odtü nerede', 'odtü', 'odtüye',
    'odtüye gittin mi', 'odtüye gitsek kaç dakika sürer', 'rotayı odtüye çevirme', 'hedef odtü değil',
    'odtüye doğru 20 m git',           # irtifa değil mesafe: kesin değil
    'odtüye eksi 10 m irtifada git', 'odtüye 10 15 m irtifada git', 'odtüye 5 m s hızla git',
    'kızılay karakoluna git', 'armadanın yanındaki markete git', 'galata kulesine git', 'armadalara git',
])
def test_eslesmemeli(metin):
    assert yer_komutu_coz(metin, YERLER) is None


@pytest.mark.parametrize('ad, takma', [
    ('kızılaya', 'kızılay'), ("Kızılay'a", 'kızılay'), ('kızılay meydanına', 'kızılay meydanı'), ('ODTÜ', 'odtü'),
    ('anıtkebire', 'anıtkebir'), ('armada', 'armada'), ('atakuleye', 'atakule'),
])
def test_kayitli_ad_bul(ad, takma):
    assert kayitli_ad_bul(ad, YERLER)[1] == takma


@pytest.mark.parametrize('ad', ['galata kulesine', 'kızılay karakolu', 'armadalar', ''])
def test_kayitli_olmayan_ad(ad):
    assert kayitli_ad_bul(ad, YERLER) is None


def test_yakin_yer_degismedi():
    assert yakin_yer_komutu_coz('en yakın hastaneye git') == 'hastane'
    assert yakin_yer_komutu_coz('en yakın hastaneye gitme') is None
