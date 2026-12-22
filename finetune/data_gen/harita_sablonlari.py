"""gorev 5.4: "Anıtkabir'e git" -> yere_git {ad} icin sablonlar ve yer adlari"""

# bosluklar: {yer_e} yonelme hali ("anıtkabir'e"), {yer} yalin hal ("anıtkabir")
YERE_GIT_SABLONLARI = [
    '{yer_e} git', '{yer_e} uç', '{yer_e} doğru uç', '{yer_e} doğru git', '{yer_e} kadar uç',
    '{yer_e} götür', 'hemen {yer_e} git', 'şimdi {yer_e} uç', '{yer_e} gidelim', '{yer_e} uçar mısın',
    '{yer_e} gider misin', '{yer_e} git lütfen', 'lütfen {yer_e} uç', '{yer} üzerine uç',
    '{yer} üstüne git', '{yer} tarafına uç', '{yer} yakınına git', '{yer_e} yönel', 'rotayı {yer_e} çevir',
    '{yer_e} gitmeni istiyorum', '{yer_e} bir uç', 'drone {yer_e} gitsin', '{yer} konumuna git',
    '{yer_e} uçuş yap', '{yer_e} kadar git', 'bizi {yer_e} götür', '{yer} üzerine git', '{yer_e} rota çiz',
    '{yer} civarına uç', 'haydi {yer_e} uç',
]

# cok adimli cumlede yere_git ilk adimsa ulac: "anıtkabir'e gidip in"
YERE_GIT_ULAC = ['{yer_e} gidip', '{yer_e} uçup', '{yer_e} varınca', '{yer} üzerine gidip']

# (yalin ad, iyelik eki var mi)
YER_ADLARI = [
    # ankara
    'Anıtkabir', 'Kızılay Meydanı', 'Atakule', 'Gençlik Parkı', 'Ankara Kalesi', 'Kocatepe Camii',
    'Ulus Meydanı', 'Hamamönü', 'Seğmenler Parkı', 'Botanik Parkı', 'Dikmen Vadisi', 'Eymir Gölü',
    'Mogan Gölü', 'Ankara Garı', 'Tunalı Hilmi Caddesi', 'Armada', 'Kuğulu Park', 'Aşti',
    'Esenboğa Havalimanı', 'Atatürk Orman Çiftliği', 'ODTÜ', 'Bilkent', 'Hacettepe Hastanesi',
    'Gazi Hastanesi', 'Çankaya Köşkü', 'Etimesgut', 'Gölbaşı', 'Kurtuluş Parkı', 'Abdi İpekçi Parkı',
    'Harikalar Diyarı', 'Ankapark', 'Sıhhiye Köprüsü', 'Ankara Üniversitesi', 'Kavaklıdere', 'Çayyolu',
    'Batıkent', 'Keçiören', 'Altınpark', 'Hacı Bayram Camii', 'Cebeci Stadyumu', 'Kuğulu Göl',
    'Beypazarı', 'Ahlatlıbel', 'Göksu Parkı', 'Sakarya Caddesi', 'Ulus Heykeli', 'Tandoğan',
    # istanbul, izmir ve digerleri
    'Galata Kulesi', 'Kız Kulesi', 'Taksim Meydanı', 'Sultanahmet Camii', 'Ayasofya', 'Dolmabahçe Sarayı',
    'Emirgan Korusu', 'Maçka Parkı', 'Kadıköy İskelesi', 'Belgrad Ormanı', 'Saat Kulesi', 'Kordon',
    'Kültürpark', 'Konak Meydanı', 'Alsancak', 'Bostanlı', 'Karşıyaka Çarşısı', 'Kemeraltı',
    # adi konmus genel yerler
    'Merkez Camii', 'Belediye Binası', 'Hükümet Konağı', 'Şehir Stadyumu', 'Otogar', 'Kampüs',
    'Futbol Sahası', 'Spor Salonu', 'Köy Meydanı', 'Liman', 'Deniz Feneri', 'Su Deposu', 'Baraj Gölü',
    'Kuzguncuk', 'Çamlıca Tepesi', 'Orman Evi', 'Fabrika', 'Tren İstasyonu', 'Şehir Hastanesi',
]

# "bir yere git" turu: yer belirsiz -> bilinmiyor
HARITA_NEGATIFLERI = [
    'oraya git', 'şuraya uç', 'bir yere git', 'herhangi bir yere uç', 'başka bir yere git',
    'oraya doğru uç', 'şu tarafa git', 'bilmediğin bir yere git', 'güzel bir yere uç', 'uzak bir yere git',
    'bir yerlere uç', 'şuraya kadar git', 'beni bir yere götür', 'gideceğin yere git', 'o yere uç',
    'bir yere uçalım', 'oraya kadar uç', 'şu binaya git', 'şuradaki yere uç', 'herhangi bir yere götür',
    'gitmek istediğim yere git', 'oraya bir uç', 'bir yere doğru git', 'nereye gidiyorsun',
    'anıtkabir nerede', 'kızılay ne kadar uzak', 'galata kulesi kaç metre', 'atakule güzel mi',
    'gençlik parkını sever misin', 'ankara kalesi tarihi bir yer',
]

_KALIN = set('aıou')
_INCE = set('eiöü')


def _son_unlu(kelime):
    for h in reversed(kelime):
        if h in _KALIN or h in _INCE:
            return h
    return 'e'


# tek kelime ama iyelik ekli birlesik adlar: gölbaşı'na, çayyolu'na, hamamönü'ne, kemeraltı'na
IYELIKLI_SONLAR = ('başı', 'yolu', 'önü', 'köyü', 'suyu', 'gözü', 'içi', 'altı', 'üstü', 'ağzı', 'pınarı',
                   'deresi', 'tepesi', 'evleri', 'bağları', 'yurdu', 'yeri', 'boyu', 'kapısı', 'kulesi',
                   'çeşmesi', 'yalısı', 'ovası', 'adası', 'burnu', 'limanı', 'sarayı', 'hisarı', 'kalesi',
                   # Faz 6.1: beypazarı'na, kozyatağı'na, nişantaşı'na, söğütözü'ne, rumelifeneri'ne ...
                   # (kapalıçarşı / yenikapı / kumkapı sifat tamlamasidir, iyeliksiz: 'ya' dogru)
                   'pazarı', 'yatağı', 'taşı', 'özü', 'feneri', 'bahçesi', 'dağı', 'gölü', 'köprüsü',
                   'alanı', 'meydanı', 'çayırı', 'tarlası', 'bayırı', 'çiftliği', 'sokağı', 'ırmağı', 'yaylası',
                   'kaynağı', 'sırtı', 'koyu', 'beli', 'bükü', 'ağacı', 'çukuru', 'deresi', 'konağı')
# kurala uymayan adlar: kisaltmalar harf adiyla okunur (te-be-me-me -> 'ye), iyeliksiz -i/-u sonlular
YONELME_OZEL = {
    'tbmm': "tbmm'ye", 'mta': "mta'ya", 'kocaeli': "kocaeli'ne", 'tobb etü': "tobb etü'ye",
    'yht garı': "yht garı'na", 'ntv': "ntv'ye", 'mtv': "mtv'ye", 'ptt': "ptt'ye",
    'ptt merkezi': "ptt merkezi'ne", 'trt binası': "trt binası'na", 'aşti': "aşti'ye",
}
_UNLULER = _KALIN | _INCE
# son kelimesi kisaltma olan adlar harf adiyla okunur: cevahir avm'ye (a-ve-me), kızılay avm'ye
KISALTMA_EKLERI = {'avm': 'ye', 'tbmm': 'ye', 'yht': 'ye', 'mta': 'ya', 'ptt': 'ye', 'ntv': 'ye', 'mtv': 'ye',
                   'trt': 'ye', 'thk': 'ya'}


def _iyelikli_mi(ad):
    son_kelime = ad.split()[-1]
    if ' ' in ad and son_kelime[-1] in 'ıiuü':
        return True  # birlesik ad + iyelik (parkı, camii, meydanı)
    return any(son_kelime.endswith(s) and len(son_kelime) > len(s) for s in IYELIKLI_SONLAR)


def yonelme(ad):
    """yalin yer adi -> yonelme hali, kesme isaretiyle: anıtkabir -> anıtkabir'e"""
    if ad in YONELME_OZEL:
        return YONELME_OZEL[ad]
    son_kelime = ad.split()[-1]
    if son_kelime in KISALTMA_EKLERI:
        return f"{ad}'{KISALTMA_EKLERI[son_kelime]}"
    if not any(h in _UNLULER for h in son_kelime):
        # unlusuz kisaltma harf adiyla okunur: avm -> a-ve-me'ye, thk -> te-ha-ka'ya
        return f"{ad}'{'ya' if son_kelime[-1] == 'k' else 'ye'}"
    ek = 'a' if _son_unlu(ad) in _KALIN else 'e'
    son = ad[-1]
    if son in _UNLULER:
        # iyelikli ad -> n (gençlik parkı'na, gölbaşı'na); unluyle biten yalin ad -> y (atakule'ye)
        tampon = 'n' if _iyelikli_mi(ad) else 'y'
        return f"{ad}'{tampon}{ek}"
    return f"{ad}'{ek}"


def kesmesiz(ekli):
    """konusmadaki (STT) hali: kesme yok, cok heceli adda sondaki k yumusar
    alsancak'a -> alsancağa, kuzguncuk'a -> kuzguncuğa, odakule'ye -> odakuleye, bilkent'e -> bilkente"""
    if "'" not in ekli:
        return ekli
    govde, ek = ekli.rsplit("'", 1)
    son_kelime = govde.split()[-1]
    hece = sum(1 for h in son_kelime if h in _UNLULER)
    if ek[:1] in _UNLULER and hece > 1 and son_kelime[-1] == 'k' and son_kelime[-2] in _UNLULER:
        govde = govde[:-1] + 'ğ'
    return govde + ek


def ad_gecer_mi(ad, metin):
    """yer adi (ya da ek almis yumusak hali: alsancak -> alsancağ) metinde geciyor mu"""
    if ad in metin:
        return True
    return ad.endswith('k') and ((ad[:-1] + 'ğ') in metin or (ad[:-1] + 'g') in metin)
