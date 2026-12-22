"""Parser koruması (llm/koruma.py): her kural için reddetmesi ve geçirmesi gereken örnekler.

Cümleler LLM'e giden, eğitim normalizasyonundan geçmiş biçimdedir.
"""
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


hat = _yukle('koruma_cozucu', '04_komut_cozucu.py')
koruma = hat._koruma


def a(komut, **alanlar):
    return {'komut': komut, **alanlar}


def git(yon, metre=None, **k):
    return a('git_yon', yon=yon, **({} if metre is None else {'metre': float(metre)}), **k)


def don(yon, derece=90.0):
    return a('don', yon=yon, derece=float(derece))


# (kural, cümle, adımlar)
RED = [
    ('uydurma sayı', '30 m yüksel', [a('yuksel', metre=999.0)]),
    ('uydurma koordinat', 'enlem 39.9 boylam 32.8 noktasına git', [a('git_koordinat', enlem=39.8, boylam=32.8)]),
    ('uydurma hız', '14 m ileri git', [git('ileri', 14, hiz=1.0)]),
    ('aynı sayı iki kez', '8 m ileri git ve geri dön', [git('ileri', 8), git('geri', 8)]),
    ('birim: saniye metre oldu', '3 m s ile 6 saniye ileri git', [git('ileri', 6, hiz=3.0)]),
    ('birim: metre saniye oldu', '9 m sola git', [git('sol', saniye=9.0)]),
    ('birim: tanınmayan', '400 santim yüksel', [a('yuksel', metre=400.0)]),
    ('birim: çevrilememiş sayı', 'kuzeye 40 uc m uc', [git('kuzey', 40)]),
    ('kullanılmayan sayı', '60 saniye 15 saniye doğuya uç', [git('dogu', saniye=15.0)]),
    ('kullanılmayan sayı: hız', '6 m s hızla doğuya 33 m uç', [git('dogu', 33)]),
    ('tekrar sayısı', '3 kere 5 m ileri git', [git('ileri', 5)]),
    ('5 adımdan fazla', 'kalk 5 m yüksel sağa dön 6 m git sola dön 6 m git in',
     [a('kalk'), a('yuksel', metre=5.0), don('sag'), git('ileri', 6), don('sol')]),
    ('sondaki in düştü', '10 m yüksel 5 m sağa git ve in', [a('yuksel', metre=10.0), git('sag', 5)]),
    ('ortadaki eylem düştü', 'kalk 10 m yüksel sağa dön', [a('kalk', irtifa_m=10.0), don('sag')]),
    ('ters sıra', 'eve dönmeden önce 4 m alçal', [a('eve_don'), a('alcal', metre=4.0)]),
    ('ters ölçü sırası', '7 m ileri git sonra 9 m yüksel', [a('yuksel', metre=9.0), git('ileri', 7)]),
    ('yön: sol yerine sağ', '10 m sola git', [git('sag', 10)]),
    ('yön: yönsüz ilerle geri oldu', 'sola dön ve 20 m ilerle', [don('sol'), git('geri', 20)]),
    ('yön: dönüşün yönü uçuşa geçti', 'sola dön sonra 7 m git', [don('sol'), git('sol', 7)]),
    ('yön: soluklan sol değildir', '3 saniye soluklan', [git('sol', saniye=3.0)]),
    ('yön: dünya yönü', 'kuzeye 10 m git', [git('guney', 10)]),
    ('yön: reddedilen yön', 'sola değil sağa 10 m git', [git('sol', 10)]),
    ('zıt yönler', 'yukarı aşağı 10 m', [a('alcal', metre=10.0)]),
    ('dikey ters', '10 m alçal', [a('yuksel', metre=10.0)]),
    ('tırmanma ileri oldu', '12 m daha tırman', [git('ileri', 12)]),
    ('kalkış irtifası değil', 'kalkış 15 m yukarı', [a('kalk', irtifa_m=15.0)]),
    ('göreli mutlak oldu', '9 m tırman', [a('irtifaya_cik', metre=9.0)]),
    ('mutlak göreli oldu', "40 m'ye çık", [a('yuksel', metre=40.0)]),
    ('dönüş yönü', '45 ° sağa dön', [don('sol', 45)]),
    ('saat yönünün tersi soldur', 'saat yönünün tersine 70 ° dön', [don('sag', 70)]),
    ('arkana dön 180', 'arkana dön', [don('sag', 90)]),
    ('derecesiz 90', 'sola dön', [don('sol', 180)]),
    ('olumsuz: -meden', 'sağa dönmeden 10 m ilerle', [don('sag'), git('ileri', 10)]),
    ('olumsuz: emir', 'üsse dönmesin', [a('eve_don')]),
    ('olumsuz: istemiyorum', 'güneye 40 m uçmanı istemiyorum', [git('guney', 40)]),
    ('düzeltilen sayı', '20 saniye bekle hayır 30', [a('bekle', saniye=20.0), a('bekle', saniye=30.0)]),
    ('aynı anda', 'aynı anda kalk ve in', [a('kalk'), a('in')]),
    ('hız yalnız adımın', '1 m s hızla kuzeye 7 m git', [a('hiz_ayarla', mps=1.0), git('kuzey', 7)]),
    ('hız sözü yok', '5 ileri git', [a('hiz_ayarla', mps=5.0)]),
    ('en yakın denmedi', 'çamlıca kulesine uç', [a('yakin_yere_git', tur='market')]),
    ('yer türü yok', 'en yakın sağlık ocağına git', [a('yakin_yere_git', tur='okul')]),
    ('tarif eden yer hedef değil', 'en yakın okulun yanındaki markete git',
     [a('yakin_yere_git', tur='okul'), a('yakin_yere_git', tur='market')]),
    ('uydurma yer adı', 'otoparka git', [a('yere_git', ad='otozark')]),
    ('kamera dönüş değildir', 'kamerayı 45 ° sola çevir', [don('sol', 45)]),
    ('kalkış sözü yok', 'hadi hadi', [a('kalk')]),
    ('mesafesiz uçuş', 'ileri git', [git('ileri')]),
]

GECER = [
    ('hız cümlesi', '6 m s hızla doğuya 33 m uç', [git('dogu', 33, hiz=6.0)]),
    ('mesafe + saniyede hız', 'kuzeye 196 m saniyede 6 m hızla uç', [git('kuzey', 196, hiz=6.0)]),
    ('birim yazılmamış', 'kuzeye 15 doğuya 25 m git', [git('kuzey', 15), git('dogu', 25)]),
    ('aynı miktarda', 'sağa dönüp 21 m yürü ardından aynı miktarda geri gel', [don('sag'), git('ileri', 21), git('geri', 21)]),
    ('tekrar sayısı uygulandı', '3 kere 5 m ileri git', [git('ileri', 5)] * 3),
    ('kekeleme', 'ileri 10 10 m git', [git('ileri', 10)]),
    ('düzeltme: yeni sayı', '10 m aman 15 m yüksel', [a('yuksel', metre=15.0)]),
    ('tam 5 adım', 'kalk 5 m yüksel sağa dön 6 m git in',
     [a('kalk'), a('yuksel', metre=5.0), don('sag'), git('ileri', 6), a('in')]),
    ('aynı eylem iki sözle', 'kalk sonra aşağı in ve iniş yap', [a('kalk'), a('in')]),
    ('kalkış noktası eylem değil', 'kalkış yaptığın yere dön', [a('eve_don')]),
    ('inmeden önce', 'inmeden önce 8 saniye bekle', [a('bekle', saniye=8.0)]),
    ('önce / sonra sırası', 'eve dönmeden önce 4 m alçal', [a('alcal', metre=4.0), a('eve_don')]),
    ('yönsüz ilerle ileridir', 'sola dön ve 20 m ilerle', [don('sol'), git('ileri', 20)]),
    ('sayı fiilden sonra', 'geri git 52 m', [git('geri', 52)]),
    ('fiil önce zinciri', 'yüksel 5 m alçal 2 m bekle 7 saniye',
     [a('yuksel', metre=5.0), a('alcal', metre=2.0), a('bekle', saniye=7.0)]),
    ('yazım: türkçe harfsiz', '10 m yuksel sonra sola don', [a('yuksel', metre=10.0), don('sol')]),
    ('mutlak irtifa', "9 m'ye tırman", [a('irtifaya_cik', metre=9.0)]),
    ('irtifa sözüyle mutlak', 'irtifa 30 m olsun', [a('irtifaya_cik', metre=30.0)]),
    ('yükseğe çık mutlaktır', '40 m yükseğe çık', [a('irtifaya_cik', metre=40.0)]),
    ('tarz bildiren fiil', "alçalarak 99 m'ye gelsene", [a('irtifaya_cik', metre=99.0)]),
    ('saat yönünün tersi', 'saat yönünün tersine 70 ° dön', [don('sol', 70)]),
    ('çeyrek tur', '0.25 tur sağa dön', [don('sag', 90)]),
    ('u dönüşü', 'u dönüşü yap ve 12 m ilerle', [don('sag', 180), git('ileri', 12)]),
    ('isim-fiil olumsuz değildir', 'anıtkabire gitmeni istiyorum', [a('yere_git', ad='anıtkabir')]),
    ('bekleme olumsuz değildir', '5 saniyelik bekleme yap', [a('bekle', saniye=5.0)]),
    ('durmadan', 'durmadan 20 m ilerle', [git('ileri', 20)]),
    ('kalıcı hız', 'bundan böyle 5 m s hızla uç', [a('hiz_ayarla', mps=5.0)]),
    ('ondalık', '0.8 m geriye çekil', [git('geri', 0.8)]),
    ('dakikadan çevrilmiş süre', '75 saniye bekle', [a('bekle', saniye=75.0)]),
    ('yer adındaki yön', 'batı parkına git sonra 10 m doğuya uç', [a('yere_git', ad='batı parkı'), git('dogu', 10)]),
    ('yer türü eş anlamlı', 'yakındaki karakola uç', [a('yakin_yere_git', tur='polis')]),
    ('tutma', 'olduğun yerde kıpırdamadan bekle', [a('dur')]),
    ('koordinat', 'enlem 39.9 boylam 32.8 noktasına git', [a('git_koordinat', enlem=39.9, boylam=32.8)]),
]


@pytest.mark.parametrize('cumle, adimlar', [x[1:] for x in RED], ids=[x[0] for x in RED])
def test_celiski_reddedilir(cumle, adimlar):
    sebep = koruma.uydurma_komut(cumle, adimlar)
    assert isinstance(sebep, str) and sebep


@pytest.mark.parametrize('cumle, adimlar', [x[1:] for x in GECER], ids=[x[0] for x in GECER])
def test_dogru_cikti_gecer(cumle, adimlar):
    assert koruma.uydurma_komut(cumle, adimlar) is None


def test_max_adim_sema_ile_ayni():
    assert koruma.MAX_ADIM == hat._mod_llm.MAX_ADIM


# ---------------------------------------------------------------- boru hattı
def _hat(monkeypatch, adimlar):
    cagri = []

    def sahte(metin, normalize_aktif=True, **kw):
        cagri.append(metin)
        return {'adimlar': adimlar}
    monkeypatch.setattr(hat, 'llm_ayristir', sahte)
    return hat.KomutCozucu(llm_aktif=True, onbellek_boyutu=8), cagri


@pytest.mark.parametrize('cikti', [[a('kalk'), a('yuksel', metre=5.0), don('sag'), git('ileri', 6), don('sol')], [a('bilinmiyor')]])
def test_bes_adimdan_fazlasi_butun_olarak_ve_anlasilir_sebeple_reddedilir(monkeypatch, cikti):
    c, cagri = _hat(monkeypatch, cikti)
    cumle = 'kalk beş metre yüksel sağa dön altı metre git sola dön altı metre git in'
    z = c.coz(cumle)
    assert z.adimlar == [] and 'en fazla 5 adım' in z.hata and 'bölerek' in z.hata
    assert c.coz(cumle).kaynak != 'onbellek' and len(cagri) == 2  # reddedilen sonuç önbelleğe girmez


@pytest.mark.parametrize('cumle', ['eksi on metreye in', '-10 metre yüksel', 'ileri eksi yedi metre git', '-5 metre geri git'])
def test_eksi_sayi_hicbir_yoldan_gecmez(monkeypatch, cumle):
    c, cagri = _hat(monkeypatch, [a('yuksel', metre=10.0)])
    z = c.coz(cumle)
    assert z.adimlar == [] and 'eksi' in z.hata and cagri == []


def test_eksi_sayi_acil_durumu_engellemez(monkeypatch):
    c, _ = _hat(monkeypatch, [])
    assert c.coz('acil dur eksi on').adimlar == [a('dur')]


def test_eksik_kelimesi_eksi_sayi_degildir():
    assert koruma.eksi_sayi('eksik 10 m git') is None and koruma.eksi_sayi('10-15 m git') is None


def test_kayitli_yer_adinin_eki_atilir(monkeypatch):
    # tek adımlısını yer rehberi zaten çözer; çok adımlısı LLM'e gider
    c, _ = _hat(monkeypatch, [a('yere_git', ad='kızılaya'), a('in')])
    assert c.coz('kızılaya git sonra yere in').adimlar == [a('yere_git', ad='kızılay'), a('in')]
    c, _ = _hat(monkeypatch, [a('yere_git', ad='sivas kalesi'), a('in')])  # rehberde yok: dokunulmaz
    assert c.coz('sivas kalesine git sonra yere in').adimlar == [a('yere_git', ad='sivas kalesi'), a('in')]


# ---------------------------------------------------------------- yanlış red denetimi
def test_egitim_etiketlerinde_yanlis_red_yok_denecek_kadar_az():
    dizin = os.path.join(KOK, 'finetune', 'train', 'data_faz6_1')
    if not os.path.isdir(dizin):
        pytest.skip('eğitim verisi yok')
    n, red = 0, []
    for ad in ('val.jsonl', 'test.jsonl'):
        with open(os.path.join(dizin, ad), encoding='utf-8') as f:
            for satir in f:
                m = json.loads(satir)['messages']
                adimlar = json.loads(m[2]['content'])['adimlar']
                if adimlar[0]['komut'] == 'bilinmiyor':
                    continue
                n += 1
                sebep = koruma.uydurma_komut(m[1]['content'], adimlar)
                if sebep:
                    red.append((m[1]['content'], sebep))
    assert n > 7000 and len(red) <= 3, red[:5]
