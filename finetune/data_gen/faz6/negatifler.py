"""Faz 6 zor negatifleri -> {"adimlar":[{"komut":"bilinmiyor"}]}

Amac: modelin eksik parametreyi (sayi / yon / yer) UYDURMAMASI. Derecesiz "sağa dön" (90) ve
"arkana dön" (180) negatif DEGILDIR.
"""

NEGATIFLER = {
    # parametre eksik: sayi, yon ya da sure yok
    'eksik': [
        'ilerle', 'biraz ilerle', 'ilerle biraz', 'düz git', 'düz ilerle', 'devam et', 'düz devam et',
        'öne git', 'biraz öne git', 'gerile', 'geri çekil', 'biraz geri çekil', 'biraz yüksel', 'biraz alçal',
        'biraz yukarı çık', 'yükseğe çık', 'irtifa kazan', 'kuzeye git', 'güneye doğru uç',
        'doğu yönünde ilerle', 'batıya uç', 'sağa kay', 'sola yanaş', 'sağdan git', 'soldan ilerle', 'dön',
        'biraz dön', 'bekle', 'biraz bekle', 'bir süre bekle', 'birazcık bekle', 'hızını ayarla',
        'hızlan biraz', 'hızını artır', 'yavaşla biraz', 'koordinata git', 'şu koordinata uç',
        'enlem boylama git', 'irtifaya çık', 'yüksekliği ayarla', 'kuzeye saniye uç', 'birkaç metre ilerle',
        'birkaç saniye bekle', 'biraz sağa kay', 'az ileri git', 'çok az yüksel', 'birkaç metre yüksel',
        'bir miktar ilerle', 'epey ilerle', 'uzağa git', 'yakına gel', 'yanıma gel', 'en yakına uç',
        'ilerler misin', 'biraz ilerler misin', 'öne doğru uç', 'dümdüz git', 'yol al', 'ileri doğru devam et',
        'yükselsene', 'alçalsana biraz', 'biraz daha ilerle', 'biraz daha geri gel', 'geriye doğru uç',
        'arkaya git', 'yana kay', 'sağa doğru biraz git', 'hızı değiştir', 'hızını düşür', 'bir yere uç',
        'metre ilerle', 'saniye bekle', 'derece dön', 'metre yüksel', 'saniye ilerle', 'kuzeye metre git',
        'enleme git', 'boylam noktasına git', 'irtifayı yükselt', 'aşağı süzül', 'yukarı tırman',
        'yüksekliği değiştir', 'hızını biraz azalt', 'bir saniye bekle biraz', 'birkaç derece dön',
    ],
    # drone'un yapamadigi, semada olmayan ya da soru
    'desteklenmeyen': [
        'fotoğraf çek', 'bir fotoğraf çeker misin', 'videoyu başlat', 'video kaydını başlat',
        'kamerayı aşağı çevir', 'kamerayı yukarı kaldır', 'kamerayı aç', 'ışıkları aç', 'farları yak',
        'batarya yüzde kaç', 'pil yüzde kaç', 'şarj ne kadar kaldı', 'anıtkabir ne kadar uzak',
        'kızılay ne kadar uzakta', 'hava nasıl', 'merhaba nasılsın', 'selam', 'iyi misin', 'hızın kaç',
        'neredeyiz', 'konumumuz ne', 'yükü bırak', 'paketi at', 'kargoyu bırak', 'müzik aç', 'şu arabayı takip et',
        'termal kamerayı aç', 'gece görüşünü aç', 'uzaklaştır', 'fotoğrafları gönder', 'haritayı aç',
        'rotayı kaydet', 'görevi kaydet', 'sinyal gücü ne', 'gps bağlı mı', 'motor sıcaklığı kaç',
        'en fazla kaç metre yükselebilirsin', 'kaç saniye havada kalabilirsin', 'ne kadar hızlı gidebilirsin',
        'yüzde elli şarj kaldı mı', 'hangi yöne bakıyorsun', 'kuzey ne tarafta', 'en yakın hastane nerede',
        'gazi hastanesi açık mı', 'eczane nöbetçi mi bugün', 'kaç kişi var aşağıda', 'çekimi başlat',
        'panoramik fotoğraf çek', 'kaydı başlat', 'hoparlörü aç', 'anons yap', 'yük kancasını aç',
        'iniş takımlarını kaldır', 'pervaneleri kontrol et', 'kalibrasyon yap', 'pusulayı kalibre et',
        'yazılımı güncelle', 'logları gönder', 'bataryayı değiştir', 'geofence ayarla', 'görüntüyü büyüt',
        'yüz tanıma başlat', 'nesne takibini aç', 'etrafı tara', 'alanı haritala', 'sesli komutu kapat',
        'telsizi kapat', 'bağlantıyı kes', 'kaç derece dönebilirsin', 'rüzgar ne kadar sert',
        'drone kaç kilo taşır', 'gimbalı sabitle', 'kamerayı sola çevir', 'kamerayı sağa döndür',
    ],
    # yarim kalmis / bozuk STT parcalari
    'yarim': [
        'sonra 20', 'sonra 20 metre', 'metre ileri', '20 metre', 'eee şey', 'şey yani', 've sonra', 'ondan sonra',
        'sonra da', 'yani şey', 'ıı şey', 'ee tamam', 'ileri ve', 'sağa ve', 'metre metre', 'derece', 'otuz',
        'kırk beş derece', 'yüz elli', 'devam edecek', 'mm', 'hı hı', 'evet evet', 'tamam tamam',
        'önce sonra', 've ardından', 'ardından', 'yüz metre sonra', 'on beş saniye', 'sağa doğru şey',
        'kuzeye doğru ee', 'şey ilerle şey', 'bir de şey', 'sonra şey', 'ee sonra', 'en son', 'son olarak',
        'tamam o zaman', 'şimdi şey', 'yani demek istediğim', 'neyse', 'boş ver', 'unut gitsin',
        'izlediğiniz için teşekkür ederim', 'altyazı m k', 'abone olun', 'sesli', 'hmm hmm', 'ııı ee',
    ],
}

# cok adimli cumleye eklenen "bozuk" adim: cumlenin tamami bilinmiyor olur (temkinli kural)
BOZUK_ADIMLAR = [
    'ilerle', 'biraz ilerle', 'düz git', 'biraz yüksel', 'biraz alçal', 'kuzeye git', 'batıya uç', 'sağa kay',
    'gerile', 'dön', 'biraz bekle', 'hızını ayarla', 'koordinata git', 'fotoğraf çek', 'videoyu başlat',
    'kamerayı aşağı çevir', 'ışıkları aç', 'yükü bırak', 'şu arabayı takip et', 'etrafı tara', 'öne git',
    'biraz geri çekil', 'yükseğe çık', 'bir yere uç', 'irtifaya çık', 'güneye doğru uç', 'birkaç metre ilerle',
    'bir süre bekle', 'hızlan biraz', 'soldan ilerle', 'kaydı başlat', 'panoramik fotoğraf çek', 'devam et',
    'yanıma gel', 'oraya git', 'şuraya uç', 'biraz dön', 'arkaya git', 'yol al', 'çekimi başlat',
]


def hepsi():
    """[(cumle, grup), ...]"""
    return [(c, grup) for grup, cumleler in NEGATIFLER.items() for c in cumleler]
