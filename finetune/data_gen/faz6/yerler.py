"""Faz 6 yere_git yer adi havuzu (Faz 5'in 84 adina ek ~300 ad)

Kurallar (test_faz6_verisi.py denetler):
  - normalize edilmis ad sayi icermez ("Dokuz Eylül" -> "9 eylül" oldugu icin alinmadi)
  - acil kelime icermez (dur, stop, acil, iptal)
  - Faz 5 adlariyla cakismaz; Faz 5'teki adlar Faz 5'teki bolumunde kalir (uret.py)

TUR_ICEREN_OZEL_ADLAR ayri tutulur: icinde tur kelimesi gecen ozel adlar ("gazi hastanesine git")
yakin_yere_git DEGIL yere_git'tir. Bu grup her bolume ayri bolunur ki test setinde de bulunsun.
"""

ANKARA = [
    'TBMM', 'Gazi Üniversitesi', 'Beytepe Kampüsü', 'Bilkent Şehir Hastanesi', 'Etlik Şehir Hastanesi',
    'Numune Hastanesi', 'Dışkapı Hastanesi', 'YHT Garı', 'Kızılay AVM', 'Ankamall', 'Kentpark', 'Cepa',
    'Panora', 'Nata Vega', 'Gordion', 'Ankara Arena', 'Eryaman Stadyumu', 'Sincan', 'Polatlı', 'Pursaklar',
    'Elmadağ', 'Mamak', 'Altındağ', 'Yenimahalle', 'Demetevler', 'Bahçelievler', 'Emek', 'Balgat',
    'Ümitköy', 'Yaşamkent', 'Dikmen', 'Cebeci', 'Kolej', 'Maltepe', 'Tunus Caddesi', 'Atatürk Bulvarı',
    'Eskişehir Yolu', 'Konya Yolu', 'Mevlana Bulvarı', 'Zafer Meydanı', 'Güvenpark', 'Ankara Hipodromu',
    'Rahmi Koç Müzesi', 'Anadolu Medeniyetleri Müzesi', 'Etnografya Müzesi', 'Melike Hatun Camii',
    'Ankara Palas', 'MTA', 'Aselsan', 'Roketsan', 'Çankaya Belediyesi', 'Ankara Büyükşehir Belediyesi',
    'Ankara Emniyet Müdürlüğü', 'Bahçeli', 'Ostim', 'İvedik', 'Siteler', 'Hacıbayram', 'Samanpazarı',
    'Kale Kapısı', 'Mogan Parkı', 'Ankara Kent Konseyi', 'Kızılcahamam', 'Soğuksu Milli Parkı',
    'Çubuk Barajı', 'Kurtboğazı Barajı', 'Anadolu Bulvarı', 'Esat', 'Ayrancı', 'Gaziosmanpaşa', 'Oran',
    'Çukurambar', 'Söğütözü', 'Etlik', 'Akköprü', 'Esenboğa Yolu', 'Hasanoğlan', 'Lodumlu', 'Tuzluçayır',
]

ISTANBUL = [
    'Topkapı Sarayı', 'Beylerbeyi Sarayı', 'Rumeli Hisarı', 'Anadolu Hisarı', 'Yıldız Parkı',
    'Gülhane Parkı', 'Fenerbahçe Parkı', 'Göztepe Parkı', 'Moda Sahili', 'Caddebostan Sahili',
    'Bebek Sahili', 'Ortaköy Camii', 'Eminönü', 'Karaköy', 'Beşiktaş İskelesi', 'Üsküdar Meydanı',
    'Haydarpaşa Garı', 'Sirkeci Garı', 'Atatürk Havalimanı', 'İstanbul Havalimanı', 'Sabiha Gökçen Havalimanı',
    'İTÜ', 'Boğaziçi Üniversitesi', 'Yıldız Teknik Üniversitesi', 'Marmara Üniversitesi',
    'Vodafone Park', 'Ülker Stadyumu', 'Olimpiyat Stadyumu', 'Kapalıçarşı', 'Mısır Çarşısı',
    'İstiklal Caddesi', 'Bağdat Caddesi', 'Nişantaşı', 'Levent', 'Maslak', 'Mecidiyeköy', 'Zorlu Center',
    'Cevahir AVM', 'İstinye Park', 'Florya Sahili', 'Bakırköy Meydanı', 'Pierre Loti Tepesi', 'Miniatürk',
    'Hidiv Kasrı', 'Validebağ Korusu', 'Atatürk Kültür Merkezi', 'Haliç Köprüsü', 'Galata Köprüsü',
    'Boğaziçi Köprüsü', 'Fatih Sultan Mehmet Köprüsü', 'Kumkapı', 'Yenikapı', 'Sarıyer', 'Rumelifeneri',
    'Şile Feneri', 'Polonezköy', 'Heybeliada', 'Büyükada', 'Burgazada', 'Kınalıada', 'Eyüp Sultan Camii',
    'Süleymaniye Camii', 'Beyazıt Meydanı', 'Çırağan Sarayı', 'Kanlıca', 'Anadoluhisarı', 'Kilyos',
    'Riva', 'Tuzla Tersanesi', 'Pendik Limanı', 'Kartal Meydanı', 'Ataşehir', 'Kozyatağı', 'Bostancı İskelesi',
]

IZMIR = [
    'Kadifekale', 'Asansör', 'Gündoğdu Meydanı', 'İnciraltı', 'Bornova', 'Buca', 'Karşıyaka İskelesi',
    'Pasaport İskelesi', 'Ege Üniversitesi', 'İzmir Ekonomi Üniversitesi', 'Atatürk Stadyumu',
    'Forum Bornova', 'Agora Ören Yeri', 'Efes Antik Kenti', 'Çeşme Kalesi', 'Urla İskelesi',
    'Adnan Menderes Havalimanı', 'Tepecik Hastanesi', 'Bayraklı Şehir Hastanesi', 'Mavişehir', 'Narlıdere',
    'Balçova', 'Güzelbahçe', 'Teleferik', 'Odakule', 'Göztepe Sahili', 'Basmane Garı', 'Alaçatı',
    'Seferihisar', 'Foça', 'Konak Pier', 'Hisar Camii', 'Kızlarağası Hanı', 'Bayraklı Kuleleri',
]

ANADOLU = [
    'Uludağ', 'Bursa Ulu Camii', 'Koza Han', 'Tophane', 'Cumalıkızık', 'Kaleiçi', 'Konyaaltı Sahili',
    'Lara Plajı', 'Düden Şelalesi', 'Antalya Havalimanı', 'Mevlana Müzesi', 'Alaaddin Tepesi', 'Erciyes',
    'Odunpazarı', 'Porsuk Çayı', 'Sazova Parkı', 'Sümela Manastırı', 'Uzungöl', 'Boztepe', 'Amisos Tepesi',
    'Bandırma Vapuru', 'Zeugma Müzesi', 'Gaziantep Kalesi', 'Balıklıgöl', 'Göbeklitepe', 'Mardin Kalesi',
    'Diyarbakır Surları', 'Palandöken', 'Çifte Minareli Medrese', 'Akdamar Adası', 'Van Kalesi', 'Göreme',
    'Uçhisar Kalesi', 'Ürgüp', 'Avanos', 'Pamukkale', 'Bodrum Kalesi', 'Marmaris Limanı', 'Fethiye',
    'Ölüdeniz', 'Kaş', 'Alanya Kalesi', 'Side', 'Selimiye Camii', 'Meriç Köprüsü', 'Truva Antik Kenti',
    'Sapanca Gölü', 'Abant Gölü', 'Yedigöller', 'Safranbolu', 'Amasra', 'Ayder Yaylası', 'Ani Harabeleri',
    'Sabancı Merkez Camii', 'Taşköprü', 'Seyhan Barajı', 'Kızkalesi', 'Ihlara Vadisi', 'Eğirdir Gölü',
    'Tuz Gölü', 'Van Gölü', 'Nemrut Dağı', 'Ağrı Dağı', 'Kocaeli', 'İzmit Körfezi', 'Bolu Dağı', 'Gölcük',
    'Karabük', 'Zonguldak Limanı', 'Sinop Kalesi', 'Rize Kalesi', 'Hasankeyf', 'Harran', 'Kapadokya',
    'Aspendos', 'Perge', 'Termessos', 'Datça', 'Akyaka', 'Kuşadası', 'Didim', 'Ayvalık', 'Cunda Adası',
    'Bozcaada', 'Gökçeada', 'Kaz Dağları', 'Ilgaz Dağı', 'Munzur Vadisi', 'Erzurum Kalesi', 'Kars Kalesi',
]

GENEL = [
    'Lojistik Deposu', 'Kuzey Kampüs', 'Ana Hangar', 'Kontrol Kulesi', 'Pist Başı', 'İniş Pisti',
    'Test Alanı', 'Atış Poligonu', 'Yakıt Deposu', 'Nöbetçi Kulübesi', 'Güvenlik Kulübesi', 'Toplanma Alanı',
    'Kantin', 'Yemekhane', 'Kütüphane', 'Rektörlük', 'Mühendislik Fakültesi', 'Tıp Fakültesi',
    'Konferans Salonu', 'Otopark', 'Kapalı Otopark', 'Çiftlik Evi', 'Sera', 'Rüzgar Türbini', 'Trafo Merkezi',
    'Arıtma Tesisi', 'Sanayi Sitesi', 'Organize Sanayi Bölgesi', 'Zeytinlik', 'Elma Bahçesi', 'Mısır Tarlası',
    'Çay Bahçesi', 'Piknik Alanı', 'Mesire Alanı', 'Yürüyüş Parkuru', 'Bisiklet Yolu', 'Gölet', 'Dere Yatağı',
    'Tepe Noktası', 'Radar İstasyonu', 'Baz İstasyonu', 'Hava Gözlem İstasyonu', 'Helikopter Pisti',
    'Ana Kapı', 'Arka Bahçe', 'Depo Binası', 'Yönetim Binası', 'Ar Ge Merkezi', 'Simülasyon Merkezi',
    'Eğitim Sahası', 'Köy Okulu Bahçesi', 'Su Kulesi', 'Değirmen', 'Taş Ocağı', 'Kum Ocağı', 'Antrepo',
]

# icinde tur kelimesi (hastane, eczane, park, okul/lise, polis, itfaiye, market, benzinlik) gecen OZEL adlar
TUR_ICEREN_OZEL_ADLAR = [
    'Çapa Hastanesi', 'Cerrahpaşa Hastanesi', 'Şişli Etfal Hastanesi', 'Başakşehir Şehir Hastanesi',
    'Ankara Şehir Hastanesi', 'Atatürk Hastanesi', 'Ege Hastanesi', 'Göztepe Hastanesi', 'Kartal Hastanesi',
    'Sevgi Parkı', 'Barış Parkı', 'Özgürlük Parkı', 'Fatih Parkı', 'Kent Parkı', 'Atatürk Parkı',
    'Millet Bahçesi Parkı', 'Atatürk Lisesi', 'Ankara Fen Lisesi', 'Kurtuluş Lisesi', 'Galatasaray Lisesi',
    'Kabataş Erkek Lisesi', 'İzmir Fen Lisesi', 'Cumhuriyet İlkokulu', 'Gazi Ortaokulu', 'Atatürk İlkokulu',
    'Mimar Sinan Ortaokulu', 'Merkez Eczanesi', 'Hayat Eczanesi', 'Şifa Eczanesi', 'Kızılay Eczanesi',
    'Deva Eczanesi', 'Çankaya Polis Merkezi', 'Kızılay Karakolu', 'Merkez Karakolu', 'Beşiktaş Polis Merkezi',
    'Konak Polis Merkezi', 'Merkez İtfaiye İstasyonu', 'Çankaya İtfaiyesi', 'Kadıköy İtfaiyesi',
    'Bornova İtfaiyesi', 'Köşe Marketi', 'Yıldız Marketi', 'Sahil Benzinliği', 'Otoyol Benzinliği',
    'Kavşak Benzin İstasyonu', 'Gazi Okulu', 'Cumhuriyet Okulu', 'Yavuz Selim Okulu',
]


def hepsi():
    """[(ad, grup)]: grup 'tur_iceren' ya da 'genel' (bolme her grupta ayri yapilir)"""
    genel = ANKARA + ISTANBUL + IZMIR + ANADOLU + GENEL
    return [(a, 'genel') for a in genel] + [(a, 'tur_iceren') for a in TUR_ICEREN_OZEL_ADLAR]
