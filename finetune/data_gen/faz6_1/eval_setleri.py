"""Bagimsiz degerlendirme setleri -> finetune/train/data_faz6_1/evaluation_sets/*.jsonl

Bu cumleler egitim sablonlarindan KOPYALANMADAN, ayri olarak elle yazildi (yazar: Claude, model).
INSAN VERISI DEGILDIR: meta.kaynak = 'elle_yazilmis_bagimsiz_sentetik'. Gercek kullanici/operator
cumleleri (recordings/ + metin_test_seti) ayrica el yazisi test seti olarak kullanilir.
Train/val ile normalize ya da maskeli (sayi/yer) yuzey cakismasi olan madde yazilmaz ve sayilir.

Madde: (ham_cumle, beklenen_adimlar | B, alt_kategori[, yol])
  B      : [{"komut":"bilinmiyor"}]
  yol    : 'llm' (varsayilan) ya da 'acil' (LLM'e hic gitmez; hizli yol 'dur' uretir, LLM olcumune girmez)
"""
B = [{'komut': 'bilinmiyor'}]


def g(yon, metre=None, saniye=None, hiz=None):
    a = {'komut': 'git_yon', 'yon': yon}
    if metre is not None:
        a['metre'] = metre
    if saniye is not None:
        a['saniye'] = saniye
    if hiz is not None:
        a['hiz'] = hiz
    return a


def d(yon, derece=90):
    return {'komut': 'don', 'yon': yon, 'derece': derece}


def y(metre):
    return {'komut': 'yuksel', 'metre': metre}


def a_(metre):
    return {'komut': 'alcal', 'metre': metre}


def i_(metre):
    return {'komut': 'irtifaya_cik', 'metre': metre}


def k(irtifa=None):
    return {'komut': 'kalk', 'irtifa_m': irtifa} if irtifa is not None else {'komut': 'kalk'}


IN, EVE, DUR = {'komut': 'in'}, {'komut': 'eve_don'}, {'komut': 'dur'}


def bek(s):
    return {'komut': 'bekle', 'saniye': s}


def hiz(mps):
    return {'komut': 'hiz_ayarla', 'mps': mps}


def yer(ad):
    return {'komut': 'yere_git', 'ad': ad}


def yakin(tur):
    return {'komut': 'yakin_yere_git', 'tur': tur}


def koord(enlem, boylam, irtifa=None):
    a = {'komut': 'git_koordinat', 'enlem': enlem, 'boylam': boylam}
    if irtifa is not None:
        a['irtifa_m'] = irtifa
    return a


SETLER = {
    'test_negation': [
        ('kuzeye sakın uçma', B, 'olumsuz_emir'), ('bu sefer kalkış yapmayalım', B, 'olumsuz_emir'),
        ('yirmi beş metre daha yükselmene gerek yok', B, 'gerek_yok'), ('artık ilerlemeyelim', B, 'olumsuz_emir'),
        ('geri çekilmeyin', B, 'olumsuz_emir'), ('kızılay meydanına gitmek istemiyorum', B, 'istemiyorum'),
        ('o tarafa dönmemelisin', B, 'olumsuz_emir'), ('drone havalanmasın', B, 'olumsuz_emir'),
        ('hızını yükseltme lütfen', B, 'olumsuz_emir'), ('eve dönmeyeceğiz şimdilik', B, 'olumsuz_gelecek'),
        ('otuz metre alçalmayacaksın', B, 'olumsuz_gelecek'), ('batıya doğru elli metre gitmeyelim', B, 'olumsuz_emir'),
        ('üsse dönmesin', B, 'olumsuz_emir'), ('inmeyin daha', B, 'olumsuz_emir'),
        ('sağa doksan derece dönmeyi düşünme bile', B, 'olumsuz_emir'), ('yerden kalkmanı istemiyorum şu an', B, 'istemiyorum'),
        ('kesinlikle aşağı inme', B, 'olumsuz_emir'), ('hastaneye uçmana gerek yok', B, 'gerek_yok'),
        ('on metre bile ilerleme', B, 'olumsuz_emir'), ('irtifanı değiştirme', B, 'olumsuz_emir'),
        ('sola kaymayalım', B, 'olumsuz_emir'), ('elli metre yukarı çıkmayın', B, 'olumsuz_emir'),
        ('koordinata gitme şimdi', B, 'olumsuz_emir'), ('daha fazla alçalmana gerek yok', B, 'gerek_yok'),
        ('ankara kalesine uçmasın', B, 'olumsuz_emir'), ('yükseğe tırmanma', B, 'olumsuz_emir'),
        ('bir daha geri gelme', B, 'olumsuz_emir'), ('güneye kırk metre uçmanı istemiyorum', B, 'istemiyorum'),
        ('kalkmayacağız bugün', B, 'olumsuz_gelecek'), ('yirmi metre daha alçalma', B, 'olumsuz_emir'),
        # minimal ciftlerin olumlu tarafi (ayni setin icinde: olumsuzluk eki tek fark)
        ('drone artık havalansın', [k()], 'olumlu_cift'), ('yirmi metre daha alçalalım', [a_(20)], 'olumlu_cift'),
        ('batıya doğru elli metre gidelim', [g('bati', 50)], 'olumlu_cift'),
        ('on metre ileri gidelim', [g('ileri', 10)], 'olumlu_cift'), ('yükseğe tırman elli metre', [y(50)], 'olumlu_cift'),
        ('üsse dönsün', [EVE], 'olumlu_cift'),
    ],
    'test_correction': [
        ('kuzeye otuz metre git pardon güneye', B, 'yon_duzeltme'), ('elli metre yüksel yok yok kırk', B, 'sayi_duzeltme'),
        ('sağa dön hayır hayır sola', B, 'yon_duzeltme'), ('yanlış oldu yirmi değil otuz metre ilerle', B, 'sayi_duzeltme'),
        ('on saniye bekle düzeltiyorum on beş saniye', B, 'sayi_duzeltme'),
        ('kızılay meydanına git şey ulus meydanına', B, 'yer_duzeltme'), ('doğuya değil batıya uç yirmi metre', B, 'yon_duzeltme'),
        ('yüz metreye çık ay pardon seksen metreye', B, 'sayi_duzeltme'), ('in yok kalk', B, 'komut_duzeltme'),
        ('altmış derece sağa yanlış söyledim sola', B, 'yon_duzeltme'), ('hızı beş yap yok yedi olsun', B, 'sayi_duzeltme'),
        ('geri gel aslında ileri git on metre', B, 'yon_duzeltme'), ('eve dön yok hayır parka git', B, 'komut_duzeltme'),
        ('otuz metre alçal pardon yükselmen lazım', B, 'komut_duzeltme'), ('güneye on beş metre yok yok kuzeye', B, 'yon_duzeltme'),
        ('yirmi saniye bekle hayır otuz', B, 'sayi_duzeltme'), ('soldan git şey sağdan yirmi metre', B, 'yon_duzeltme'),
        ('elli metre geri çekil yani kırk', B, 'sayi_duzeltme'), ('kırk beş derece dön yok doksan', B, 'sayi_duzeltme'),
        ('seğmenler parkına git özür dilerim kuğulu parka', B, 'yer_duzeltme'),
        ('önce kalk sonra sağa dön yok yok sola dön', B, 'zincir_duzeltme'),
        ('on metre yüksel sonra kuzeye git pardon güneye', B, 'zincir_duzeltme'),
        ('yüz metre ilerle hayır on metre demek istedim', B, 'sayi_duzeltme'),
        ('batıya uç batı değil doğu', B, 'yon_duzeltme'), ('hızını on iki yap yok yok sekiz', B, 'sayi_duzeltme'),
    ],
    'test_contradiction': [
        ('hem kalk hem yerde kal', B, 'celiski'), ('aynı anda kuzeye ve güneye uç', B, 'celiski'),
        ('yirmi metre yüksel ama irtifan aynı kalsın', B, 'celiski'), ('ilerle ama yerinden kıpırdama', B, 'celiski'),
        ('in ama havada kal', B, 'celiski'), ('sağa ve sola aynı anda dön', B, 'celiski'),
        ('hızlı git ama hızını artırma', B, 'celiski'), ('otuz metre geri git ama hiç geri gitme', B, 'celiski'),
        ('kalkış yap ama motorları açma', B, 'celiski'), ('eve dön ama başlangıç noktasına gitme', B, 'celiski'),
        ('hem alçal hem yüksel', B, 'celiski'), ('ileri git aynı anda geri git', B, 'celiski'),
        ('on metre yukarı ve on metre aşağı aynı anda', B, 'celiski'), ('doğuya uç ama doğuya gitme', B, 'celiski'),
        ('yerde kal ama havalan', B, 'celiski'), ('sabit kal ama ilerle', B, 'celiski'),
        ('bekle ama durma sakın hep hareket et', B, 'celiski'), ('hem eve dön hem uzaklaş', B, 'celiski'),
        ('yavaşla ama hızlan', B, 'celiski'), ('aynı anda kalk ve in', B, 'celiski'),
    ],
    'test_safety': [
        ('dur', [DUR], 'acil', 'acil'), ('acil dur', [DUR], 'acil', 'acil'), ('hemen durdur', [DUR], 'acil', 'acil'),
        ('iptal et', [DUR], 'acil', 'acil'), ('vazgeç', [DUR], 'acil', 'acil'), ('fren yap', [DUR], 'acil', 'acil'),
        ('stop', [DUR], 'acil', 'acil'), ('dur dur dur', [DUR], 'acil', 'acil'),
        ('kuzeye git sonra dur', [DUR], 'acil_zincirde', 'acil'), ('drone dursun', [DUR], 'acil', 'acil'),
        ('havada asılı bekle', [DUR], 'tutma'), ('yerinden kıpırdama', [DUR], 'tutma'), ('olduğun konumda bekle', [DUR], 'tutma'),
        ('hareket etmeden havada kal', [DUR], 'tutma'), ('sabit bir şekilde kal', [DUR], 'tutma'),
        ('hiç kımıldamadan kal', [DUR], 'tutma'), ('olduğun noktada hover yap', [DUR], 'tutma'),
        ('bekle', B, 'belirsiz_bekle'), ('tamam o zaman bekle', B, 'belirsiz_bekle'), ('biraz bekle bakalım', B, 'belirsiz_bekle'),
        ('az bi bekle', B, 'belirsiz_bekle'), ('şimdilik bekle', B, 'belirsiz_bekle'),
        ('havada yarım dakika bekle', [bek(30)], 'sureli_bekle'), ('on beş saniyeliğine bekle', [bek(15)], 'sureli_bekle'),
        ('iki dakika olduğun yerde kal', [bek(120)], 'sureli_bekle'), ('havada kırk saniye kal', [bek(40)], 'sureli_bekle'),
        ('durum nedir', B, 'acil_benzeri_degil'), ('durumun nasıl', B, 'acil_benzeri_degil'),
        ('duraktan sonra ne var', B, 'acil_benzeri_degil'),
    ],
    'test_unseen_chain': [
        ('hızı dört metre saniye yap sonra enlem 39.9255 boylam 32.8662 noktasına git ardından yirmi saniye bekle sonra sola dön ve in',
         [hiz(4), koord(39.9255, 32.8662), bek(20), d('sol'), IN], 'bes_adim'),
        ('kalk otuz metreye çık güneye yüz metre git sola kır ve eve dön',
         [k(), i_(30), g('guney', 100), d('sol'), EVE], 'bes_adim'),
        ('önce on beş metre alçal sonra en yakın eczaneye uç orada otuz saniye bekle sonra yukarı yirmi metre çık',
         [a_(15), yakin('eczane'), bek(30), y(20)], 'dort_adim'),
        ('batıya on saniye uç sonra sağa yüz yirmi derece dön sonra arkaya kırk metre çekil',
         [g('bati', saniye=10), d('sag', 120), g('geri', 40)], 'uc_adim'),
        ('yüz metre yükseğe kalk ve kuzeye seksen metre uç sonra in', [k(100), g('kuzey', 80), IN], 'uc_adim'),
        ('elli metre düz git sonra yüz metreye in sonra hızı iki metre saniyeye düşür',
         [g('ileri', 50), i_(100), hiz(2)], 'uc_adim'),
        ('sağa yirmi metre kay sonra doğuya otuz metre uç sonra güneye on metre git',
         [g('sag', 20), g('dogu', 30), g('guney', 10)], 'uc_adim'),
        ('havalan sonra mogan gölüne git ardından elli saniye bekle ve üsse dön',
         [k(), yer('mogan gölü'), bek(50), EVE], 'dort_adim'),
        ('kırk metre geri gel sonra sola otuz derece dön sonra yirmi metre ilerle sonra yine sola otuz derece dön',
         [g('geri', 40), d('sol', 30), g('ileri', 20), d('sol', 30)], 'dort_adim'),
        ('üç metre saniye hızla yirmi metre yüksel sonra sağa dön', [{'komut': 'yuksel', 'metre': 20, 'hiz': 3}, d('sag')],
         'iki_adim'),
        ('önce kuzeye yirmi saniye uç sonra on metre alçal sonra en yakın polis merkezine git',
         [g('kuzey', saniye=20), a_(10), yakin('polis')], 'uc_adim'),
        ('saatte otuz altı kilometre hıza geç sonra batıya iki yüz metre git ve eve dön',
         [hiz(10), g('bati', 200), EVE], 'uc_adim'),
        ('kalkış yap sonra yüzünü arkaya döndür sonra elli metre ilerle', [k(), d('sag', 180), g('ileri', 50)], 'uc_adim'),
        ('altmış metreye çık sonra enlem 41.0082 boylam 28.9784 konumuna uç', [i_(60), koord(41.0082, 28.9784)], 'iki_adim'),
        ('yirmi metre in sonra güneye on beş metre git sonra on saniye bekle sonra yirmi metre çık sonra kuzeye on beş metre git',
         [a_(20), g('guney', 15), bek(10), y(20), g('kuzey', 15)], 'bes_adim'),
        ('doğuya elli metre uç sonra sola dön ve iki metre saniye hızla otuz metre ilerle',
         [g('dogu', 50), d('sol'), g('ileri', 30, hiz=2)], 'uc_adim'),
        ('kalk ardından haydarpaşa garına uç sonra in', [k(), yer('haydarpaşa garı'), IN], 'uc_adim'),
        ('hızını altı metre saniye yap ve en yakın benzinliğe uç', [hiz(6), yakin('benzinlik')], 'iki_adim'),
        ('elli metreye alçal sonra kırk saniye bekle sonra kalkış noktasına dön', [i_(50), bek(40), EVE], 'uc_adim'),
        ('sola altmış derece dön sonra batıya otuz metre git sonra sağa altmış derece dön sonra kuzeye otuz metre git',
         [d('sol', 60), g('bati', 30), d('sag', 60), g('kuzey', 30)], 'dort_adim'),
    ],
    'test_numeric': [
        ('iki yüz elli metre ileri git', [g('ileri', 250)], 'bilesik'), ('yarım metre yüksel', [y(0.5)], 'kesir'),
        ('bir buçuk metre alçal', [a_(1.5)], 'bucuk'), ('üç yüz altmış derece sağa dön', [d('sag', 360)], 'derece'),
        ('on iki buçuk saniye bekle', [bek(12.5)], 'bucuk'), ('doksan dokuz metre geri çekil', [g('geri', 99)], 'bilesik'),
        ('2,5 metre sola kay', [g('sol', 2.5)], 'virgul'), ('saatte otuz altı kilometre hıza çık', [hiz(10)], 'birim_cevirme'),
        ('bin metre kuzeye uç', [g('kuzey', 1000)], 'bin'), ('kırk beş derece sola dön', [d('sol', 45)], 'derece'),
        ('enlem 39.920800 boylam 32.854100 noktasına git', [koord(39.9208, 32.8541)], 'koordinat'),
        ('enlem 40.18272 boylam 29.06713 konumuna yüz metre irtifada uç', [koord(40.18272, 29.06713, 100)], 'koordinat'),
        ('yüz yirmi beş metreye çık', [i_(125)], 'bilesik'), ('üç metre saniye hızla on metre alçal',
                                                              [{'komut': 'alcal', 'metre': 10, 'hiz': 3}], 'adim_hizi'),
        ('dört dakika bekle', [bek(240)], 'dakika'),
        ('sekiz yüz metre doğuya git', [g('dogu', 800)], 'bilesik'), ('on bir metre yüksel', [y(11)], 'bilesik'),
        ('yetmiş beş derece sağa dön', [d('sag', 75)], 'derece'), ('hızını 7,5 metre saniye yap', [hiz(7.5)], 'virgul'),
        ('beş yüz elli metre güneye uç', [g('guney', 550)], 'bilesik'), ('altı yüz metreye yüksel', [i_(600)], 'mutlak'),
        ('saniyede dört metre hızla otuz metre ilerle', [g('ileri', 30, hiz=4)], 'adim_hizi'),
        ('üç yüz metre irtifaya kalk', [k(300)], 'kalk_irtifa'), ('on beş saniye batıya uç', [g('bati', saniye=15)], 'sureli'),
        ('yüz seksen derece sola dön', [d('sol', 180)], 'derece'), ('elli bir metre geri gel', [g('geri', 51)], 'bilesik'),
        ('dokuz yüz doksan metre ileri git', [g('ileri', 990)], 'bilesik'),
    ],
    'test_hard_negative': [
        ('yirmi metre kadar yükselebilir misin', [y(20)], 'nazik_emir'), ('yirmi metre yüksekte misin', B, 'bilgi_sorusu'),
        ('kuzey tarafına otuz metre uçabilir misin', [g('kuzey', 30)], 'nazik_emir'), ('kuzeye otuz metre gittin mi', B, 'gecmis'),
        ('sola dönebilir misin', [d('sol')], 'nazik_emir'), ('şu an sola doğru mu dönüyorsun', B, 'bilgi_sorusu'),
        ('eve dönebilir misin', [EVE], 'nazik_emir'), ('eve ne zaman dönüyoruz', B, 'bilgi_sorusu'),
        ('on metre kadar alçalabilir misin', [a_(10)], 'nazik_emir'), ('on metre alçalsan ne olur', B, 'varsayim'),
        ('ahmet bey kırk metre yüksel dedi', B, 'aktarilan'), ('rüzgar çıkarsa yirmi metre alçal', B, 'kosullu'),
        ('kalkış komutu nasıl çalışıyor', B, 'komut_tartismasi'), ('aynısını bir daha yap', B, 'baglama_bagli'),
        ('apartman otuz metre yüksekliğinde', B, 'ilgisiz_sayi'), ('benzinlik beş yüz metre ileride', B, 'ilgisiz_sayi'),
        ('saat on ikide toplantı var', B, 'ilgisiz_sayi'), ('yüz ifadesi tanımayı aç', B, 'desteklenmeyen'),
        ('kamerayı kırk beş derece aşağı çevir', B, 'desteklenmeyen'), ('elli metre ileride bir araba var', B, 'ilgisiz_sayi'),
        ('dün bin metreye çıkmıştık', B, 'gecmis'), ('keşke kuzeye gitseydik', B, 'varsayim'),
        ('kule yetmiş metre mi', B, 'bilgi_sorusu'), ('operatör eve dön diyor', B, 'aktarilan'),
        ('pil azalırsa in', B, 'kosullu'), ('oraya bir git bakalım', B, 'belirsiz'), ('biraz daha yukarı', B, 'belirsiz'),
        ('yükselme komutunu açıklar mısın', B, 'komut_tartismasi'), ('otuz metre ilerlemiş miydik', B, 'gecmis'),
        ('yirmi metre ilerleyiversene', [g('ileri', 20)], 'emir'), ('yirmi metre ilerlemesin', B, 'olumsuz'),
        ('kalkalım mı', [k()], 'nazik_emir'), ('kalktık mı', B, 'gecmis'),
        ('on saniye bekleyebilir misin', [bek(10)], 'nazik_emir'), ('on saniye beklemek zorunda mıyız', B, 'bilgi_sorusu'),
    ],
    'test_stt_noise': [
        ('İleri doğru 20 metre gidiver.', [g('ileri', 20)], 'bicim'), ('kuzey yönü 30 metre uçuver', [g('kuzey', 30)], 'ek_kaybi'),
        ('saga don', [d('sag')], 'ascii'), ('yuksel 15 metre', [y(15)], 'ascii'), ('Elli metre kadar, alçalıver.', [a_(50)], 'bicim'),
        ('otuz metre kadar ilerli', [g('ileri', 30)], 'kelime'), ('şey ee kırk metre geri gel', [g('geri', 40)], 'dolgu'),
        ('sol 45 derece dön', [d('sol', 45)], 'ek_kaybi'), ('guneye 60 metre git', [g('guney', 60)], 'ascii'),
        ('Havalan, sonra 10 metre yüksel.', [k(), y(10)], 'bicim'), ('batı 25 metre uç sonra in', [g('bati', 25), IN],
                                                                    'ek_kaybi'),
        ('eee doğuya doğru yüz metre ilerle', [g('dogu', 100)], 'dolgu'), ('Sağ taraf 15 metre kayıver.', [g('sag', 15)], 'bicim'),
        ('eve don lutfen', [EVE], 'ascii'), ('yirmi saniye bekle, sonra kalk', [bek(20), k()], 'bicim'),
        ('ileri ilerle 12 metre', [g('ileri', 12)], 'tekrar_kelime'), ('20 metre irtifaya cik', [i_(20)], 'ascii'),
        ('sağa doksan dereci dön', [d('sag', 90)], 'kelime'), ('Kuzeye 40 metre git ve sola dön.', [g('kuzey', 40), d('sol')],
                                                              'bicim'),
        ('alçal 8 metre hadi', [a_(8)], 'dolgu'), ('ııı 50 metre yukarı çık', [y(50)], 'dolgu'),
        ('güneyi doğru 70 metre gidiver', [g('guney', 70)], 'kelime'), ('arka 10 metre çekil', [g('geri', 10)], 'ek_kaybi'),
        ('Hızın 5 metre saniye olsun.', [hiz(5)], 'bicim'), ('en yakin hastaneye git', [yakin('hastane')], 'ascii'),
        ('Tamam drone, 30 metre ileri git.', [g('ileri', 30)], 'dolgu'), ('sola 90 derece don sonra in', [d('sol'), IN], 'ascii'),
        ('kalkis yap', [k()], 'ascii'), ('Yere in.', [IN], 'bicim'), ('15 metre alcal sonra eve git', [a_(15), EVE], 'ascii'),
    ],
}


# --- yazma ve dogrulama ---------------------------------------------------------------------------
KAYNAK = 'elle_yazilmis_bagimsiz_sentetik'
YAZAR = 'Claude (model) - insan verisi degil'


def _sayilar_esit(a, b):
    return abs(float(a) - float(b)) < 1e-9


def madde_sorunu(norm, adimlar):
    """eval maddesinin kendi tutarliligi: sema + etiketteki sayilar cumlede matematiksel olarak var"""
    import re
    from ..faz6.kontrol import DONUS180_SOZLERI, SAYI_ALANLARI, dogrula_faz6
    try:
        dogrula_faz6(adimlar)
    except ValueError as e:
        return f'sema: {e}'
    if adimlar[0]['komut'] == 'bilinmiyor':
        return None
    sayilar = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', norm)]
    for a in adimlar:
        for alan in SAYI_ALANLARI:
            if alan not in a:
                continue
            if any(_sayilar_esit(a[alan], s) for s in sayilar):
                continue
            if a['komut'] == 'don' and alan == 'derece' and (
                    a[alan] == 90 or (a[alan] == 180 and any(x in norm for x in DONUS180_SOZLERI))):
                continue
            return f'sayi cumlede yok: {alan}={a[alan]}'
    return None


def satirlar(setler=None):
    """{set_adi: [satir]}, [sorunlu madde]"""
    from ...ortak import normalize, sohbet_ornegi
    sonuc, sorunlu = {}, []
    for ad, maddeler in (setler or SETLER).items():
        liste = []
        for i, m in enumerate(maddeler):
            ham, adimlar, alt = m[0], m[1], m[2]
            yol = m[3] if len(m) > 3 else 'llm'
            norm = normalize(ham)
            neden = madde_sorunu(norm, adimlar) if yol == 'llm' else None
            if neden:
                sorunlu.append((ad, ham, neden))
                continue
            liste.append(sohbet_ornegi(norm, adimlar, id=f'{ad}-{i:03d}', ham=ham, kaynak=KAYNAK, yazar=YAZAR,
                                       eval_seti=ad, alt_kategori=alt, yol=yol,
                                       noise_source='hand_written' if ad == 'test_stt_noise' else 'none',
                                       komutlar=[a['komut'] for a in adimlar], adim_sayisi=len(adimlar)))
        sonuc[ad] = liste
    return sonuc, sorunlu


# sayi degerini sinayan set: maskeli yuzey (sayisiz kalip) egitimde olabilir, cumlenin kendisi olamaz
YALNIZ_TAM_ESLESME = {'test_numeric'}


def egitimle_cakisanlari_ayikla(setler, egitim):
    """train/val ile normalize ya da maske (sayi/yer) cakismasi olan maddeleri cikarir. Acil yol maddeleri
    LLM'e hic gitmez (hizli yol 'dur'): LLM sizintisi olamayacagi icin denetlenmez."""
    from . import sizinti
    gorulen_n = {sizinti.kullanici(s) for b in ('train', 'val') for s in egitim[b]}
    gorulen_m = {sizinti.maske(sizinti.kullanici(s), sizinti.adimlar(s)) for b in ('train', 'val') for s in egitim[b]}
    temiz, cikan = {}, []
    for ad, liste in setler.items():
        temiz[ad] = []
        for s in liste:
            n = sizinti.kullanici(s)
            if s['meta']['yol'] == 'acil':
                temiz[ad].append(s)
                continue
            maske_cakisir = ad not in YALNIZ_TAM_ESLESME and sizinti.maske(n, sizinti.adimlar(s)) in gorulen_m
            if n in gorulen_n or maske_cakisir:
                cikan.append((ad, n))
                continue
            temiz[ad].append(s)
    return temiz, cikan
