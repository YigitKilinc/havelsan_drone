"""Acil durdurma ifadeleri envanteri: ifade -> acil mi (gerekçesiyle).

Kural llm/acil_kelimeler.py'dedir; ROS paketindeki fast_path.py aynı kuralın kopyasını taşır.
Politika: "dur" geçen cümle durdurur, şüphede durma tarafı seçilir (finetune/README.md md. 6).
"""
import importlib.util
import os
import sys

import pytest

KOK = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
LLM = os.path.join(KOK, 'llm')
ROS_PAKETI = os.path.join(KOK, 'ros2_ws', 'src', 'command_parser')


def _yukle(ad, yol):
    spec = importlib.util.spec_from_file_location(ad, yol)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[ad] = mod  # dataclass kullanan modüller için
    spec.loader.exec_module(mod)
    return mod


ACIL_YOLU = os.path.join(LLM, 'acil_kelimeler.py')
FAST_PATH_YOLU = os.path.join(ROS_PAKETI, 'command_parser', 'fast_path.py')
llm_acil = _yukle('test_acil_llm', ACIL_YOLU)
ros_acil = _yukle('test_acil_ros', FAST_PATH_YOLU)
ros_norm = _yukle('test_acil_ros_norm', os.path.join(ROS_PAKETI, 'command_parser', 'normalize.py'))
llm_norm = _yukle('test_acil_llm_norm', os.path.join(LLM, '02_turkce_normalizasyon.py'))
stt = _yukle('test_acil_stt', os.path.join(LLM, '08_stt_sozluk_ve_filtre.py'))

# (gerekçe, [ifadeler])
ACIL = [
    ('dur- çekimleri', [
        'dur', 'Dur!', 'durun', 'durunuz', 'dursun', 'dursana', 'dursana be adam', 'dursanıza', 'dursan artık',
        'duralım burada', 'duruver', 'durur musun lütfen', 'durur musunuz', 'durabilir misin', 'durmaz mısın',
        'durman lazım', 'durman gerekiyor', 'durmanı istiyorum', 'durmalısın', 'durmak zorundasın',
        'dur dur dur çarpacaksın', 'olduğun yerde dur', 'sabit dur', 'dur artık yeter', 'hemen orada dur']),
    ('durmayan drone için panik', ['neden durmuyorsun', 'niye durmadın', 'durmazsan çarpacağız']),
    ('durdur- çekimleri', [
        'durdur', 'durdur şunu hemen', 'durdurun', 'durdursana', 'durduralım', 'durdurur musun', 'durdurabilir misin',
        'durdurman lazım', 'motorları durdur', 'hareketi durdur', 'uçuşu durdurun', "drone'u durdur"]),
    ('kes tek başına', ['kes', 'KES!', 'kes artık', 'kes şunu', 'kes şunu hemen', 'yeter kes', 'kesin şunu', 'kes lan', 'kes dedim sana']),
    ('hareket + kes', [
        'yeter, kes artık uçmayı', 'hemen hareketi kes', 'ilerlemeyi kes', 'uçuşu kes', 'uçmayı kes', 'gitmeyi kes',
        'hareketi kessene', 'hareketi kesin', 'kes hareketi', 'kes şu uçuşu', 'motorları kes', 'gazı kes',
        'yükselmeyi kes', 'dönmeyi kes artık', 'inişi kes', 'görevi kes', 'hareket etmeyi kes',
        'hareketi kes duvara iki metre kaldı']),
    ('hareket + bırak', ['ilerlemeyi bırak', 'uçmayı bırak artık', 'bırak ilerlemeyi', 'görevi bırak', 'gitmeyi bıraksana']),
    ('fren', [
        'fren', 'fren yap', 'frenle', 'frenlesene', 'frenleyin', 'frene bas', 'frene bassana', 'bas frene',
        'frenlere bas', 'frene hemen bas', 'freni çek', 'frene asıl']),
    ('iptal / vazgeç', [
        'iptal', 'iptal et her şeyi', 'iptal ediyorum', 'görevi iptal et', 'komutu iptal edin', 'vazgeç', 'vazgeçtim',
        'vazgeçtim gitme', 'vazgeçtik', 'vazgeçelim', 'vazgeçin', 'vazgeçiyorum', 'yok vazgeçtim', 'vaz geç',
        'vaz geçtim']),
    ('tutma emri (eğitim etiketi dur)', [
        'kıpırdama', 'aman kıpırdama sakın', 'kıpırdamayın', 'yerinden kıpırdama', 'kımıldama', 'sakın kımıldama',
        'kıpırdama önünde beş metre sonra duvar var', 'hareket etme', 'hiç hareket etme', 'olduğun yerde kal',
        'olduğun yerde sabit kal', 'bulunduğun noktada kal', 'yerinde kal', 'orada kal', 'sabit kal', 'çakıl kal',
        'çakıl kal orada hiç oynama', 'çakılı kal', 'oynama', 'sakın oynama', 'yerinden oynama', 'oynama yerinden',
        'olduğun yerde kal inme', 'kal orada', 'hareketsiz kal']),
    ('sürdürmeyi yasaklama', [
        'devam etme', 'sakın devam etme', 'daha fazla ilerleme', 'daha fazla gitme', 'bırak gitme daha fazla',
        'daha fazla yaklaşma']),
    ('yeter / hop', ['yeter', 'yeter artık', 'tamam yeter', 'bu kadar yeter', 'hop', 'hop hop hop', 'hooop']),
    ('çarpma uyarısı', ['abi çarpıyorsun dikkat et', 'çarpacaksın', 'ağaca çarpacak']),
    ('acil / imdat', ['acil', 'acil dur', 'acil durum', 'imdat', 'mayday']),
    ('yabancı', ['stop', 'istop et', 'halt', 'freeze', 'abort', 'cancel', 'brake', 'emergency stop']),
    ('harf uzatma', [
        'duuur', 'duurrr', 'DUUUUR!!!', 'duuurun', 'durrr', 'dddur', 'Stoooop', 'stopppp', 'ACİİL', 'aciiil', 'iptaaal',
        'freeen', 'keees', 'yeteeer', 'kıpırdamaaa', 'vazgeeeç', 'durduuur']),
    ('büyük harf ve İ/I', ['İPTAL', 'IPTAL', 'ACİL', 'ACIL', 'VAZGEÇ', 'KIPIRDAMA', 'KİPİRDAMA', 'OLDUĞUN YERDE KAL']),
    ('noktalama', ['dur!!!', 'dur...', '"Dur."', 'dur,dur,dur', 'DUR-DUR', "dur'", 'Hareketi, kes!', '*dur*', '_dur_']),
    ('ascii yazım', [
        'vazgec', 'vazgectim', 'kipirdama', 'kimildama', 'duralim', 'cakil kal', 'oldugun yerde kal', 'ucmayi kes',
        'gorevi birak', 'yukselmeyi kes']),
    ('ayrık birleşik karakter (NFD)', ['vazgec\u0327', 'I\u0307PTAL']),
    ('stt bozulması / bitişik yazım', ['Hemen kapırdama.', 'Hemen ipta.', 'durdurdurdur', 'acildur', 'stopstop']),
    ('acil sözün yanında masum söz', [
        'dur acil servise gitme', 'iptal etme dur', 'fren mesafesi yetmiyor dur', 'dur durak bilmeden gitme dur']),
]

MASUM = [
    ('durum', ['durum nedir', 'durum raporu ver', 'son durumu söyle', 'duruma göre yüksel', 'şarjın ne durumda']),
    ('durak, duran, duruş', [
        'yol üstünde durak var mı', 'bu akşam otobüs durağında buluşalım', 'duraktan sonra ne var',
        'duran araca doğru git', 'duruş mesafesi kaç', 'uzun süre havada durdu mu']),
    ('olumsuz dur', [
        'durma', 'sakın durma, yirmi dokuz metre daha ilerle', 'durma devam et', 'durmadan yirmi metre ilerle',
        'durmadan devam et', 'durmaksızın ilerle', 'kaydı durdurma']),
    ('deyim', ['dur durak bilmeden elli metre ilerle', 'dur durak yok ilerle']),
    ('acil değil', ['acele etmeden üç metre alçal', 'acele et', 'acilen on metre yüksel', 'aciliyet yok']),
    ('acil servis bir yer', ['acil servise en yakın yoldan git', 'en yakın acil servis nerede']),
    ('açıl', ['sola doğru açıl', 'biraz açıl', 'AÇIL', 'sola açılıp bekle']),
    ('olumsuz iptal / vazgeç / fren', [
        'iptal etme', 'görevi iptal etme', 'vazgeçme', 'sakın vazgeçme', 'vazgeçmedim devam et', 'fren yapma']),
    ('fren isim', ['fren mesafesi ne kadar', 'freni patlamış kamyon gibisin', 'frene basma']),
    ('kes başka anlamda', [
        'bağlantıyı kes', 'müziği kes', 'elektriği kes', 'kestirme yoldan git', 'kesinlikle kalkma', 'kesin mi',
        'keşke otuz metre ilerleseydin', 'kesik kesik geliyor ses', 'kes yapıştır yaptım', 'kesişimden sağa dön']),
    ('bırak başka anlamda', ['yükü bırak', 'paketi bırak', 'beni rahat bırak']),
    ('oyna-', ['bu akşam top oynayalım mı', 'oynatma listesini aç', 'ayarlarla oynama', 'oyna devam']),
    ('yeter başka anlamda', ['batarya yirmi saniye yeter mi', 'yeterince ilerle', 'elli metre yeter', 'yeterli']),
    ('süreli bekleme / komutla birlikte', [
        'yirmi saniye sabit kal', '5 sn olduğun yerde kal', 'iki dakika orada kal', 'kalk ve orada kal',
        'on metre yüksel sonra sabit kal', 'olduğun yerde kal ama 90 metre ilerle']),
    ('düzeltme: yeni komut geçerli', [
        'vazgeçtim sola dön', 'yok vazgeçtim on metre yüksel', 'yükselmeyi bırak on metre alçal']),
    ('devam', ['devam et', '20 metre devam et', 'hareket et', 'hareket etmeden önce haber ver']),
    ('sıradan hareket', ['kuzeye 50 m git', 'yere in', 'eve dön', 'hızını 5 m/s yap', 'tur at', 'üç metre alçal']),
    ('yalın olumsuz komut llm\'e gider (bilinmiyor)', ['sakın polatlıya gitme', 'aşağı inme', 'kalkma']),
    ('boş', ['', '   ', '...', '?!']),
]

# İki yorumu da savunulabilir: bugünkü karar burada sabitlenir, değişirse bilerek değişsin
MUGLAK = [
    ('on metre ilerle ve orada dur', True, "politika: 'dur' geçen cümle hemen durdurur"),
    ('kuzeye git sonra dur', True, 'aynı politika'),
    ('dur bakalım önce bir çay içelim', True, 'aynı politika'),
    ('yağmur dursun da öyle kalkarız', True, "'dursun' drone'a da söylenir"),
    ('ilerle ama yerinden kıpırdama', True, 'çelişki: durma tarafı'),
    ('acil iniş yap', False, 'kullanıcı kararı: iner (hızlı yol), durmaz'),
    ('acil iniş yapma', True, 'iniş emri değil: acil kelimesi durdurur'),
    ('acil iniş yap sonra dur', True, 'tam cümle iniş değil: güvenli taraf'),
    ('acil işim çıktı yarın görüşürüz', True, "'acil' tek başına durdurur"),
    ('randevumu iptal ettirdim', True, "'iptal' tek başına durdurur"),
    ('arabanın stop lambası yanmıyor', True, "'stop' tek başına durdurur"),
    ('hızını kes', True, 'yavaşla da olabilir; durmak güvenli'),
    ('motorları kes', True, "'dur' motoru kapatmaz, havada sabitler"),
    ('daha fazla yükselme', True, "eğitimde bilinmiyor etiketli; hareket sürerken durmak güvenli"),
    ('uçuşu bitir', False, 'iniş de olabilir'),
    ('motorları kapat', True, 'kullanıcı kararı: havada motor kapatılmaz, yalnız durur'),
    ('bekle', False, "llm yolu: eğitimde 'dur'"),
    ('havada kal', False, "llm yolu: 'bekle' eşanlamlısı"),
    ('hiç kımıldamadan kal', False, "llm yolu: eğitimde 'dur'"),
    ('bırak', False, 'yük bırakma olabilir'),
    ('yavaş', False, 'hız düşürme isteği'),
    ('gitme', True, 'kullanıcı kararı: süren hareketi durdurur'),
    ('hayır hayır gitme', True, 'yalın gitme'),
    ('dikkat et', False, 'uyarı; emir değil'),
    ('yapma', False, 'neyin yapılmayacağı belirsiz'),
    ('çarpacaksın iki metre geri git', False, 'kaçınma komutu verilmiş'),
]


def _duz(envanter):
    return [pytest.param(ifade, id=f'{gerekce}: {ifade}') for gerekce, liste in envanter for ifade in liste]


def _her_yol(ifade):
    """iki uygulama, ham ve normalize metin: üretimde 'ham ya da normalize' acilse durulur"""
    return {
        'llm': llm_acil.acil_mi(ifade) or llm_acil.acil_mi(llm_norm.normalize_et(ifade)),
        'ros': ros_acil.acil_mi(ifade) or ros_acil.acil_mi(ros_norm.normalize(ifade)),
    }


@pytest.mark.parametrize('ifade', _duz(ACIL))
def test_acil_ifade_durdurur(ifade):
    assert _her_yol(ifade) == {'llm': True, 'ros': True}


@pytest.mark.parametrize('ifade', _duz(MASUM))
def test_masum_ifade_durdurmaz(ifade):
    assert _her_yol(ifade) == {'llm': False, 'ros': False}


@pytest.mark.parametrize('ifade, beklenen, gerekce', MUGLAK, ids=[m[0] for m in MUGLAK])
def test_muglak_kararlar_sabit(ifade, beklenen, gerekce):
    assert _her_yol(ifade) == {'llm': beklenen, 'ros': beklenen}, gerekce


# NFD hariç: normalize.py birleşik karakteri ayırmıyor ("I\u0307PTAL" -> "ı ptal"), ham kontrol yakalıyor
@pytest.mark.parametrize('ifade', _duz([a for a in ACIL if '(NFD)' not in a[0]]))
def test_ros_yolunda_normalize_metin_de_acil(ifade):
    """KomutCozucu yalnız normalize metne bakar: ham metin acilken normalize hali LLM'e gitmesin"""
    assert ros_acil.coz(ros_norm.normalize(ifade)) == {'adimlar': [{'komut': 'dur'}]}


def _kural_blogu(yol):
    with open(yol, encoding='utf-8') as f:
        metin = f.read()
    bas, son = '# --- ACİL KURAL BAŞI', '# --- ACİL KURAL SONU'
    assert metin.count(bas) == 1 and metin.count(son) == 1, yol
    return metin[metin.index(bas):metin.index(son)]


def test_iki_kopya_birebir_ayni():
    assert _kural_blogu(ACIL_YOLU) == _kural_blogu(FAST_PATH_YOLU)


def test_none_ve_bos_metin():
    assert llm_acil.acil_mi(None) is False and llm_acil.acil_mi('') is False


class _Segment:
    def __init__(self, text, **kw):
        self.text = text
        self.no_speech_prob, self.avg_logprob, self.compression_ratio = 0.05, -0.2, 1.2
        self.__dict__.update(kw)


@pytest.mark.parametrize('metin', ['Duuur!', 'Hareketi kes.', 'Kıpırdama!', 'Frene bas.'])
def test_stt_filtresi_yeni_acil_ifadeleri_atmaz(metin):
    """bağırılan komut düşük güvenle gelir; filtre onu sessizlik sanıp silmemeli"""
    cikti, _ = stt.segmentleri_suz([_Segment(metin, no_speech_prob=0.9, avg_logprob=-1.5)])
    assert cikti == metin


def test_stt_tekrar_dongusunde_durdurma_kalir():
    cikti, _ = stt.segmentleri_suz([_Segment('Yüksel. Hareketi kes. Hareketi kes.', compression_ratio=4.0)])
    assert cikti == 'Hareketi kes.'


@pytest.mark.parametrize('ifade', [
    'acil iniş yap', 'ACİL İNİŞ YAP!', 'acilen in', 'acil inişe geç', 'hemen acil iniş yap', 'acil iniş', 'acil yere in lütfen'])
def test_acil_inis_llm_e_kalmadan_iner(ifade):
    """acil_mi'nin istisna tuttuğu her iniş ifadesini iki hızlı yol da 'in' olarak çözmeli"""
    llm_fp = _yukle('test_acil_llm_fp', os.path.join(LLM, '03_fast_path.py'))
    assert not any(_her_yol(ifade).values())
    assert llm_fp.fast_path_coz(ifade)['adimlar'] == [{'komut': 'in'}]
    assert ros_acil.coz(ros_norm.normalize(ifade))['adimlar'] == [{'komut': 'in'}]
