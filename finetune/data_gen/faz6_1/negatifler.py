"""Faz 6.1 zor negatifleri -> {"adimlar":[{"komut":"bilinmiyor"}]}

Yeni JSON komutu EKLENMEZ: asagidaki konusmalarin hepsi 'bilinmiyor' (sistem tekrar ister). Hicbiri
acil kelime (dur/durdur/stop/acil/iptal/vazgeç/fren) icermez: onlar LLM'e gitmeden hizli yolda 'dur'
olur ve deterministik guvenlik katmaninin isidir (LLM'e tasinmaz).

Bosluklar (doldur_negatif):
  {m1} {m2} metre (farkli)   {d1} derece   {s1} saniye   {y1} {y2} dunya yonu yonelme (farkli)
  {ss1} {ss2} sağa/sola (farkli)   {yer} yer adi   {yer_e} {yer2_e} yer adi yonelme (farkli)
  {tur_e} yakin yer turu ("hastaneye")   {pos} bolumun sablonlarindan uretilmis tek adimli pozitif cumle
"""
import re

from .. import parametreler as p
from ..faz6 import negatifler as n6
from ..faz6.doldur import metre as metre_sec, saniye as saniye_sec, yer as tur_sec
from ..harita_sablonlari import kesmesiz, yonelme

# --- Faz 6 negatifleri: dogrulanmis hatalar cikarildi -------------------------------------------
# 'bir saniye bekle biraz' -> normalize "1 saniye bekle biraz" = gecerli bekle(1): negatif DEGIL
FAZ6_CIKARILAN = {'bir saniye bekle biraz'}
# yalniz birim kalan STT parcalari ("metre ilerle"): bir kez tutulur, dolgu/gurultu ile cogaltilmaz
# (Faz 6'da "hemen m ilerle" gibi yapay kaliplar uretiyordu)
TEK_KEZ = {'metre ilerle', 'saniye bekle', 'derece dön', 'metre yüksel', 'saniye ilerle', 'kuzeye metre git',
           'metre metre', 'metre ileri', 'derece'}


def faz6_negatifleri():
    return [(c, g) for c, g in n6.hepsi() if c not in FAZ6_CIKARILAN]


# --- yeni kategoriler --------------------------------------------------------------------------
KATEGORILER = {
    # olumsuz emir: yapma demek, yap demek degil
    'negation': [
        'sakın kalkma', 'kalkma', 'henüz kalkma', 'havalanma', 'şimdi havalanma', 'inme', 'sakın inme',
        'yere inme', 'iniş yapma', 'henüz iniş yapma', '{m1} metre ilerleme', 'sakın {m1} metre ilerleme',
        '{y1} gitme', '{y1} {m1} metre gitme', '{ss1} dönme', '{ss1} {d1} derece dönme', '{m1} metre yükselme',
        '{m1} metre alçalma', 'daha fazla yükselme', 'yükselme', 'alçalma', '{yer_e} gitme', '{yer_e} uçma',
        'sakın {yer_e} gitme', 'hızını artırma', 'hızlanma', 'yavaşlama', 'eve dönme', 'üsse dönme',
        'henüz eve dönme', 'geri çekilme', '{m1} metre geri gelme', 'en yakın {tur_e} gitme', '{ss1} kayma',
        '{m1} metre ilerlemeni istemiyorum', '{y1} gitmeni istemiyorum', 'kalkmanı istemiyorum',
        'inmeni istemiyorum', 'yükselmeni istemiyorum', '{yer_e} gitmeni istemiyorum', 'asla {yer_e} uçma',
        'hiçbir yere gitme', 'kesinlikle kalkma', 'bu sefer {ss1} dönme', '{m1} metre yükselmeyin',
        'şu an {y1} uçma', 'lütfen {m1} metre alçalma', 'daha fazla ilerleme', 'arkaya gitme',
        '{s1} saniye bile bekleme', 'irtifayı {m1} metre artırma', '{yer} tarafına gitme', 'kuleye yaklaşma',
        '{y1} doğru {m1} metre uçma', 'şimdilik inme', 'yükseğe çıkma', 'aşağı inme', 'sakın geri dönme',
    ],
    # oz duzeltme: konusmaci ayni cumlede kendini duzeltiyor; hangi deger kastedildi belirsiz -> tekrar iste
    'self_correction': [
        '{m1} metre ilerle yok yok {m2} metre ilerle', '{y1} git pardon {y2} git', '{y1} {m1} metre git hayır {y2}',
        '{ss1} dön yok {ss2} dön', '{m1} metre yüksel aslında {m2} metre olsun', '{yer_e} git yok {yer2_e} git',
        '{m1} metre şey yok {m2} metre alçal', '{ss1} {d1} derece dön pardon {ss2}', '{m1} metre yani {m2} metre yüksel',
        '{y1} değil {y2} {m1} metre git', '{m1} değil {m2} metre ilerle', 'yanlış söyledim {y2} git',
        '{m1} metre geri gel yok ileri git', 'önce {yer_e} git hayır hayır {yer2_e}', '{s1} saniye bekle yok yok kalk',
        'kalk pardon in', '{m1} metre ilerle düzeltiyorum {m2} metre', 'özür dilerim {y2} demek istedim',
        '{ss1} kay yanlış oldu {ss2} kay', '{m1} metreye çık yok {m2} metreye çık', 'eve dön yok yok {yer_e} git',
        '{y1} {m1} metre uç şey {y2} olacak', 'hızını {m1} yap pardon {m2} yap', '{ss1} dön hayır yanlış {ss2}',
        '{m1} metre alçal aslında yüksel', 'şey {yer_e} git yok yanlış {yer2_e} git',
    ],
    # celiskili komut: ayni anda yapilamaz
    'contradictory_command': [
        '{m1} metre yüksel ve aynı anda {m1} metre alçal', 'hem {ss1} hem {ss2} dön', 'kalk ama yerden ayrılma',
        '{y1} git ama {y1} gitme', 'hem yüksel hem alçal', 'ileri git ve aynı zamanda geri git',
        'aynı anda {ss1} ve {ss2} kay', 'in ama yere konma', 'hızlan ama yavaş git', '{m1} metre ilerle ama hiç hareket etme',
        '{yer_e} git ama {yer_e} gitme', 'hem {y1} hem {y2} uç aynı anda', 'yüksel ama irtifanı değiştirme',
        'kalk ama motorları çalıştırma', 'eve dön ama üsse gitme', '{m1} metre geri git ama geri gitme',
        'olduğun yerde kal ama {m1} metre ilerle aynı anda', 'aynı anda hem kalk hem in', '{ss1} dön ama yönünü değiştirme',
        'hem hızlan hem yavaşla',
    ],
    # iptal: komut verilip geri aliniyor (acil kelimeler olmadan)
    'cancellation': [
        '{pos} yok boşver', '{pos} neyse boş ver', '{pos} aslında hiçbir şey yapma', '{pos} unut bunu',
        '{pos} yapma şimdi', 'son komutu yapma', 'o komutu unut', 'az önce söylediğimi yapma',
        'söylediğimi geri alıyorum', '{pos} hayır gerek yok', '{pos} yok yapma', 'demin dediğimi unut',
        '{pos} dedim ama yapma', 'boşver o komutu', '{pos} neyse gerek kalmadı',
    ],
    # belirsiz: parametre ya da hedef konusmadan cikarilamiyor
    'ambiguous_command': [
        'şuraya git', 'oraya uç', 'buraya gel', 'onun yanına git', 'biraz daha', 'aynı yere git', 'öbür tarafa git',
        'karşıya geç', 'gerektiği kadar yüksel', 'yeterince ilerle', 'istediğin kadar git', 'uygun bir mesafe ilerle',
        'o tarafa dön', 'diğer yöne dön', 'şu binaya git', 'şu ağacın üstüne çık', 'oradaki direğe uç',
        'bir yere kadar git', 'mantıklı bir yüksekliğe çık', 'güvenli bir mesafeye çekil', 'onun arkasına geç',
        'şuradaki kırmızı çatıya git', 'biraz öteye git', 'kenara çekil', 'yakına gel biraz', 'uzaklaş biraz',
    ],
    # bilgi sorusu (emir degil). nazik emir sorulari ("20 metre yükselir misin") pozitiftir: minimal cift
    'question': [
        '{m1} metre yüksekte misin', 'kaç metre yüksekteyiz', '{y1} mi gidiyoruz', 'şu an {m1} metrede miyiz',
        'hızın {m1} metre saniye mi', '{yer} ne kadar uzakta', '{yer_e} kaç dakikada varırız',
        '{ss1} mı dönüyorsun', '{m1} metre mi ilerliyorsun', 'irtifan {m1} metre mi', 'hangi yöne bakıyoruz şu an',
        '{yer} burası mı', 'en yakın {tur_e} ne kadar var', 'batarya {s1} saniye yeter mi', '{y1} gidersek ne var',
        'şu an {m1} metrede mi uçuyorsun', '{m1} metre yükseklik güvenli mi', 'kaç derece döndün', '{yer} görünüyor mu',
        'yukarıda rüzgar var mı',
    ],
    'past_tense': [
        '{m1} metre ilerledin mi', 'az önce {ss1} döndün', 'dün {y1} {m1} metre gitmiştik', '{m1} metre yükselmiştin',
        'kalkmıştık zaten', '{yer_e} gitmiştik geçen hafta', 'zaten indin', 'demin {m1} metre alçaldın',
        '{s1} saniye bekledik', 'geçen sefer {yer_e} uçmuştuk', 'sabah eve dönmüştü', '{ss1} {d1} derece dönmüştün',
        'bir önceki uçuşta {m1} metreye çıkmıştık', 'dün {y1} uçmuştu',
    ],
    # aktarilan soz: baskasinin soyledigi emir bu drone'a verilmis degil
    'reported_speech': [
        'komutan {pos} dedi', 'ahmet {pos} demişti', 'o bana {pos} dedi', '{pos} diye bir mesaj geldi',
        'operatör {pos} dedi galiba', 'biri {pos} dedi', 'arkadaşım {pos} diyor', 'kulede {pos} dediler',
        'eğitmen {pos} demiş', 'telsizden {pos} dendi',
    ],
    # kosullu: sistem kosul degerlendirmez
    'conditional': [
        'rüzgar artarsa {m1} metre alçal', 'batarya azalırsa eve dön', 'eğer {yer} kapalıysa {yer2_e} git',
        'hava kararırsa in', 'sinyal giderse eve dön', 'gerekirse {m1} metre yüksel', 'engel görürsen {ss1} dön',
        'yağmur başlarsa in', 'araba görürsen takip et', 'batarya yüzde yirminin altına düşerse in',
        'bir şey görürsen {y1} git', '{yer} açıksa oraya git', 'rüzgar dinerse kalk', 'kuş yaklaşırsa {m1} metre yüksel',
        'eğer izin gelirse {yer_e} uç',
    ],
    'hypothetical': [
        '{m1} metre yükselsen ne olur', '{y1} gitseydin', 'keşke {m1} metre ilerleseydin', 'diyelim ki {yer_e} gittin',
        'farz et ki kalktın', '{ss1} dönsen nasıl olurdu', '{yer_e} gitsek kaç dakika sürer', 'inseydin daha iyiydi',
        '{m1} metreye çıksaydın görürdün', 'eve dönseydik', 'varsayalım {m1} metre alçaldın',
    ],
    # komut hakkinda konusma
    'command_discussion': [
        'yüksel komutu ne işe yarıyor', '{pos} komutunu nasıl veririm', 'dönüş komutunu açıklar mısın',
        'eve dön dersem ne yapar', 'kalk komutu kaç metreye çıkarıyor', '{pos} desem anlar mısın',
        'ilerle ile git arasındaki fark ne', 'hangi komutları biliyorsun', '{pos} komutu çalışıyor mu',
        'iniş komutu güvenli mi', 'yere git komutunu test edelim mi', 'bekle komutunun süresi ne kadar olabilir',
    ],
    # baglama bagli: onceki komutu bilmeden cozulemez (sistem durumsuz)
    'context_dependent': [
        'aynısını tekrar yap', 'bir daha yap', 'son komutu tekrarla', 'öncekinin aynısını yap', 'aynı mesafeyi git',
        'az önceki gibi dön', 'aynı yere geri git', 'bir öncekinin tersini yap', 'iki katı kadar ilerle',
        'yarısı kadar yüksel', 'aynı yöne devam', 'demin gittiğin yere git', 'bir önceki irtifaya dön',
        'aynı hızla devam et', 'tekrar et', 'öncekinden biraz fazla ilerle',
    ],
    # yarim kalmis konusma (fiil ya da sayi yok)
    'incomplete_speech': [
        '{y1} doğru', 'sonra {m1}', '{m1} metre ve', 've sonra {ss1}', '{yer_e} doğru şey', 'önce {ss1} ee',
        '{m1} metre şey', 'şey {y1} ee', 'kalkıp sonra', '{ss1} dönüp sonra ee', 'en son {yer}', 'ondan sonra {m1} metre',
        '{m1} metre {y1} ve ardından', 'hadi şey yani {yer}',
    ],
    # komutla ilgisiz sayi / olcu
    'irrelevant_numeric_expression': [
        'saat {s1} gibi buluşalım', '{m1} tane drone aldık', 'bugün {m1} kilometre yürüdüm', 'oda numarası {m1}',
        '{m1} lira verdim', '{m1} yaşındayım', 'bina {m1} metre yüksekliğinde', 'otopark {m1} metre ileride',
        '{yer} {m1} kilometre uzakta', 'masa {m1} santim', 'toplantı {s1} dakika sürdü', 'kat {m1} de oturuyorum',
        'ağaç {m1} metre boyunda', 'sıcaklık {d1} derece', 'kule {m1} metre yüksekliğinde', 'maç {m1} dakika sürdü',
        'sınavdan {m1} aldım', 'dün {m1} metre yüzdüm',
    ],
    # sure ya da acik tutma ifadesi olmayan bekle: dur mu, bekle(kac sn) mi belirsiz (dur politikasi)
    'belirsiz_bekle': [
        'bekle', 'tamam bekle', 'biraz bekle', 'bir bekle', 'az bekle', 'bekle bakalım', 'bekle lütfen',
        'hele bir bekle', 'şöyle bir bekle', 'bekle bir', 'peki bekle', 'şimdi bekle', 'bekle bekle',
    ],
}

# {pos} bosluklu kategoriler: pozitif cumle olumsuz/aktarilan/iptal edilmis bicimde gecer
POS_KATEGORILERI = {'cancellation', 'reported_speech', 'command_discussion'}
# gecerli komut iceren negatif kategoriler (tasarim geregi: icerik var ama emir degil)
KOMUT_ICEREBILIR = {'bozuk_zincir', 'negation', 'self_correction', 'contradictory_command', 'cancellation', 'question', 'past_tense',
                    'reported_speech', 'conditional', 'hypothetical', 'command_discussion'}

_BOSLUK = re.compile(r'\{(\w+)\}')


def _farkli(rng, sec, n=2):
    degerler = []
    while len(degerler) < n:
        d = sec()
        if all(d[1] != x[1] for x in degerler):
            degerler.append(d)
    return degerler


def doldur_negatif(rng, sablon, u, pos_sec=None):
    """negatif sablonunu doldurur; u: faz6 Uretici (yer adlari bolumden gelir). pos_sec() -> cumle"""
    bosluklar = set(_BOSLUK.findall(sablon))
    deger = {}
    if bosluklar & {'m1', 'm2'}:
        (deger['m1'], _), (deger['m2'], _) = _farkli(rng, lambda: metre_sec(rng))
    if 'd1' in bosluklar:
        deger['d1'] = p.derece(rng)[0]
    if 's1' in bosluklar:
        deger['s1'] = saniye_sec(rng)[0]
    if bosluklar & {'y1', 'y2'}:
        y1, y2 = rng.sample(['kuzey', 'guney', 'dogu', 'bati'], 2)
        deger['y1'], deger['y2'] = p.YONLER[y1][0], p.YONLER[y2][0]
    if bosluklar & {'ss1', 'ss2'}:
        a, b = rng.sample(['sag', 'sol'], 2)
        deger['ss1'], deger['ss2'] = p.YONLER[a][0], p.YONLER[b][0]
    if bosluklar & {'yer', 'yer_e', 'yer2_e'}:
        ad1 = u.yer_adi()
        ad2 = ad1
        for _ in range(20):
            ad2 = u.yer_adi()
            if ad2 != ad1:
                break
        ek1, ek2 = yonelme(ad1), yonelme(ad2)
        if rng.random() < 0.3:
            ek1, ek2 = kesmesiz(ek1), kesmesiz(ek2)
        deger.update(yer=ad1, yer_e=ek1, yer2_e=ek2)
    if 'tur_e' in bosluklar:
        deger['tur_e'] = tur_sec(rng)[0]
    if 'pos' in bosluklar:
        deger['pos'] = pos_sec()
    return sablon.format(**deger)


# gecerli bir sayili komut iceren negatif (orn. "1 saniye bekle biraz"): yalniz KOMUT_ICEREBILIR disinda hata
_GECERLI_KOMUT = re.compile(
    r"\b\d+(?:\.\d+)?(?:'\w+)? (?:m|saniye|°|dakika)\b(?: \S+){0,2}? "
    r"(?:ilerle|git|uç|yüksel|alçal|bekle|dön|çık|in|kal|kay|gel|tırman|süzül)\w*")


def gecerli_komut_iceriyor(norm):
    return bool(_GECERLI_KOMUT.search(norm))
