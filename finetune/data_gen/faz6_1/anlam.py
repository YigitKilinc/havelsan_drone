"""Girdi <-> etiket anlam tutarliligi (Faz 6.1 kalite kapisi)

Faz 5'ten gelen ek:stt_ciktilari satirlarinda Piper -> Whisper dongusunde kelime degistigi halde eski
etiket korunmustu ("yüksel 287 m" -> alcal, "30 m git" -> geri). Bu modul her adimin komutunun ve
yonunun normalize cumlede SOZCUK KANITI ile desteklendigini denetler; desteklenmeyen ya da ters
anlamli satir egitime girmez. Kurallar bilerek tutucu: kanit yoksa satir atilir (yanlis etiket,
eksik ornekten daha zararli).

Ayrica:
  - dur / bekle sinir politikasi (dur_politikasi)
  - olumsuz emir tespiti (olumsuz_mu): "ilerleme", "kalkma", "dönme", "istemiyorum", "sakın"
"""
import re

from ...ortak import normalize
from ..stt_gurultusu import ASCII

# acil durdurma kelimelerinin tek kaynagi llm/acil_kelimeler.py ile ayni kume (LLM'e hic gitmezler)
ACIL_KELIMELER = frozenset({'dur', 'durun', 'dursun', 'dursana', 'durdur', 'durdurun', 'stop', 'acil', 'iptal',
                            'vazgeç', 'vazgec', 'fren'})

# komut -> cumlede bulunmasi gereken kanit (en az biri). Desenler normalize + kucuk harf metinde aranir.
_K = {
    'kalk': r'\b(?:kalk\w*|havalan\w*|uçuşa başla|motorları çalıştır)',
    'in': r'\b(?:in|iner?|inse\w*|ini[şs]\w*|iniver|inebilirsin|kon|kon\w+|teker|yeniş)\b|\bin\w*\b',
    'yuksel': r'\b(?:yüksel\w*|yuksel\w*|yukarı\w*|yukari\w*|tırman\w*|tirman\w*|yükselt\w*|irtifa kazan|'
              r'irtifa al|irtifa artır|irtifayı \S+ m artır|irtifanı \S+ m yükselt|yüksekliği \S+ m artır|'
              r'yükseklik kazan|üste çık|üstüne çık|çık|cik|çıkıp|çıksana|yükseğe|yüksek|yüksen|yüksele|artır\w*)',
    'alcal': r'\b(?:alçal\w*|alcal\w*|aşağı\w*|asagi\w*|in|inip|insene|düş\w*|dus\w*|azalt|süzül\w*|'
             r'suzul\w*|irtifa kaybet|irtifa düşür|alçak|alçan|alçalt)\b',
    'irtifaya_cik': r"(?:m'(?:ye|e|ya|a|de|da|yi|yı)\b|\birtifa\w*|\byüksekli\w*|\bseviye\w*|"
                    r"\bmetrede\b|\byükseğe\b|\byükseklik\w*)",
    'don': r'\b(?:dön\w*|don\w*|çevril\w*|çevri\w*|çevir\w*|kır\w*|kırıp|yön değiştir|'
           r'dönüş\w*|donus\w*|u dönüşü|değiştir\w*|derec\w*)|soladın|sağadın|°',
    'git_koordinat': r'\b(?:enlem\w*|boylam\w*|koordinat\w*|konum\w*|\d+\.\d{3,} \d+\.\d{3,})',
    'yakin_yere_git': r'\b(?:hastane|hastahane|eczane|benzin|akaryakıt|petrol|polis|karakol|emniyet|itfaiye|okul|'
                      r'ilkokul|lise|park|market|süpermarket|bakkal)\w*',
    'bekle': r'\b(?:bekle\w*|kal\w*|hover|asılı|asili|oyalan\w*|mola|süzül|askıda|beklemeye|bekleme)',
    'hiz_ayarla': r'\b(?:hız\w*|hiz\w*|hızlan\w*|yavaşla\w*|yavaş|yavasla\w*)|\bm s\b|\bm saniye\w*|saniyede \S+ m\b',
    'eve_don': r'\b(?:ev\w*|üs\w*|kalkış nokta\w*|başlangıç\w*|başlangıca|geldiğin|kalktığın|başladığ\w*|'
               r'kalkış yaptığın|kalkış yerine|geldiğin noktaya)',
    'dur': r'\b(?:dur\w*|stop|iptal|vazgeç|vazgec|fren|kal\b|kal\w*|kıpırda\w*|kımılda\w*|hareket etme|hover|asılı|sabit|'
           r'olduğun yerde|yerinde|havada|beklemede)',
}
def _katla(metin):
    """turkce harfleri ASCII'ye katlar: STT harf dusmesine ('dosdogru', 'kalktigin') duyarsiz eslesme"""
    return metin.translate(ASCII)


KANIT = {k: re.compile(_katla(v)) for k, v in _K.items()}

# yon -> kanit; ileri icin ortuk hareket fiilleri de kanittir ("20 m ilerle", "düz git", "öne")
_YON = {
    'ileri': r'\b(?:ileri\w*|ilerle\w*|ilerli|ilerla|ön\b|öne\b|önden|önüne|önünde|ön taraf\w*|düz\w*|duz\w*|'
             r'dümdüz|dosdoğru|devam\w*|yol al|baktığın yön\w*|burnunun yönünde)',
    'geri': r'\b(?:geri\w*|gari|arka\w*|arkana|gerile\w*)',
    'sag': r'\b(?:sağ\w*|sag\w*)',
    'sol': r'\b(?:sol\w*)',
    'kuzey': r'\bkuzey\w*',
    'guney': r'\b(?:güney\w*|guney\w*)',
    'dogu': r'\b(?:doğu\w*|dogu\w*)',
    'bati': r'\b(?:batı\w*|bati\w*)',
}
YON_KANIT = {k: re.compile(_katla(v)) for k, v in _YON.items()}

# ters anlam: cumlede bu fiil var ama etikette ona karsilik gelen komut yoksa satir supheli
_TERS = [
    (re.compile(_katla(r'\b(?:yüksel\w*|tırman\w*)')), {'yuksel', 'irtifaya_cik', 'kalk'}),
    (re.compile(_katla(r'\b(?:alçal\w*)')), {'alcal', 'irtifaya_cik', 'in'}),
]

# yalniz dolgu / nezaket sozleri (anlam tasimaz)
DOLGU = frozenset({'şey', 'eee', 'ee', 'ııı', 'ıı', 'hadi', 'haydi', 'drone', 'drona', 'tamam', 'şimdi', 'evet',
                   'peki', 'bak', 'acaba', 'yani', 'lütfen', 'lutfen', 'hemen', 'pekala', 'bakalım', 'artık',
                   'mı', 'mi', 'olur', 'hani', 'bir', 'de', 'da', 'o', 'zaman', 'sey', 'simdi', 'haydı'})

# olumsuz emir / istek: fiil + -ma/-me (+ eksiz), "istemiyorum", "sakın", "asla", "yapma", "etme"
_OLUMSUZ_FIIL = re.compile(
    r'\b(?:kalkma|havalanma|inme|konma|ilerleme|gitme|uçma|ucma|gelme|dönme|donme|çıkma|yükselme|alçalma|'
    r'tırmanma|çekilme|kayma|yanaşma|bekleme(?!ye| yap)|hızlanma|yavaşlama|artırma|azaltma|başlatma|yapma|'
    r'etme|geçme|sapma|yaklaşma|çevirme|çevrilme|uzaklaşma)(?:yın|yin|sın|sin|ın|in)?\b')
_OLUMSUZ_KELIME = re.compile(r'\b(?:istemiyorum|istemem|sakın|sakin|asla|hiçbir|yasak|olmasın|olmaz)\b')


def olumsuz_mu(norm):
    """olumsuz emir/istek iceriyor mu? ('hareket etme' / 'kıpırdama' dur'dur: istisna)"""
    temiz = norm.replace('hareket etme', ' ').replace('kıpırdama', ' ')
    return bool(_OLUMSUZ_KELIME.search(temiz) or _OLUMSUZ_FIIL.search(temiz))


def anlamli_kelimeler(norm):
    return [k for k in norm.split() if k not in DOLGU]


def dur_politikasi(norm):
    """'dur' etiketinin politikaya uygunlugu.

    dur (normal durdurma / yerinde tutma) = acik tutma ifadesi: "olduğun yerde kal/bekle", "yerinde kal",
    "sabit kal", "havada kal/bekle", "hareket etme", "kıpırdama", "hover yap", "asılı kal", acil kelimeler.
    Tek basina (yalniz dolgu ile) "bekle" sure belirtmez -> bilinmiyor ("tamam bekle", "bekle lütfen")."""
    anlamli = anlamli_kelimeler(norm)
    if anlamli in (['bekle'], ['biraz', 'bekle']):
        return False
    return bool(KANIT['dur'].search(_katla(norm)))


def sorun(norm, adimlar):
    """anlam tutarsizligi yoksa None; varsa kisa aciklama"""
    komutlar = [a['komut'] for a in adimlar]
    if komutlar == ['bilinmiyor']:
        return None
    if olumsuz_mu(norm):
        return 'olumsuz emir pozitif etiketlenmis'
    norm = _katla(norm)  # STT harf dusmesine duyarsiz: desenler de katlanmis
    for a in adimlar:
        k = a['komut']
        if k == 'dur':
            if not dur_politikasi(norm):
                return 'dur politikasi (kanit yok ya da yalniz bekle)'
            continue
        if k == 'yere_git':
            continue  # ad kontrolu faz6.kontrol'de
        desen = KANIT.get(k)
        if desen and not desen.search(norm):
            return f'komut kaniti yok: {k}'
        if k == 'irtifaya_cik' and 'irtifaya_cik' in komutlar and not KANIT['irtifaya_cik'].search(norm):
            return 'mutlak irtifa kaniti yok'
        if k in ('git_yon', 'don') and a.get('derece') != 180:
            yon = a.get('yon')
            if yon and not YON_KANIT[yon].search(norm):
                return f'yon kaniti yok: {k}.{yon}'
    for desen, gerekli in _TERS:
        if desen.search(norm) and not gerekli & set(komutlar):
            return 'ters anlam (fiil etiketle celisiyor)'
    if 'yuksel' in komutlar and len(adimlar) == 1 and re.search(r"m'(?:ye|e|ya|a)\b", norm):
        return "goreli etiket ama mutlak ifade (m'ye)"
    if 'alcal' in komutlar and len(adimlar) == 1 and re.search(r"m'(?:ye|e|ya|a)\b", norm):
        return "goreli etiket ama mutlak ifade (m'ye)"
    if 'irtifaya_cik' in komutlar and len(adimlar) == 1 and re.fullmatch(r'\S+ m (?:yuksel|in|alcal)', norm):
        return 'mutlak etiket ama goreli ifade'
    return hizalama_sorunu(norm, adimlar)


def ham_sorun(ham, adimlar):
    return sorun(normalize(ham), adimlar)


# --- yan cumle (clause) duzeyinde sayi hizalamasi -------------------------------------------
# Cumle duzeyindeki kanit, "15 m alçal ve irtifanı 10 m yükselt" -> irtifaya_cik 15 gibi
# adimlar arasi kaymayi yakalamaz. Sayili her adim icin, o sayinin gectigi yan cumlede komutun
# kaniti aranir; karsit komutun kaniti (alçal <-> yüksel, mutlak <-> goreli) varsa satir supheli.
_BAGLAC = re.compile(
    r'\b(?:daha sonra|ondan sonra|bunun ardından|bunun arkasından|ardından|arkasından|sonrasında|sonra|'
    r'en son|bitince|akabinde|ve|sora|sogra|ardindan|arkasindan|sonrasinda)\b|,')
# -ip / -ıp / -yup ulaclari da yan cumle sinirdir ("aşağı inip 12 m saniye ...")
_ULAC = re.compile(r'(\b\w+(?:ıp|ip|up|üp|yıp|yip|yup|yüp)\b)')

_YUKARI = re.compile(_katla(r'\b(?:yüksel\w*|yukarı\w*|tırman\w*|yükselt\w*|artır\w*|çık\w*|cık\w*|yüksek|'
                            r'yüksen|yükseklik kazan|irtifa al|irtifa kazan|irtifa ekle)'))
_ASAGI = re.compile(_katla(r'\b(?:alçal\w*|aşağı\w*|aşığı|in|inip|insene|indir\w*|düş\w*|azalt\w*|alçak|alçan|'
                           r'süzül\w*|irtifa kaybet)\b'))
# mutlak irtifa: "N m'ye/m'de/m'yi", "yerden", "yükseğe", "irtifa/yükseklik/seviye" (Faz 5'te STT "m'ye"yi
# "m'yi" yaziyordu; o kalip egitimde irtifaya_cik etiketli)
_MUTLAK = re.compile(r"\d m'(?:ye|e|ya|a|de|da|yi|yı)\b|" + _katla(r'\b(?:irtifa\w*|yüksekli\w*|seviye\w*|yerden|'
                                                                    r'yükseğe|yuksege)'))


def yan_cumleler(norm):
    norm = _ULAC.sub(r'\1 ,', norm)
    return [p.strip() for p in _BAGLAC.split(norm) if p and p.strip()]


def _sayi_metni(deger):
    deger = float(deger)
    return str(int(deger)) if deger == int(deger) else repr(deger)


def hizalama_sorunu(norm, adimlar):
    """sayili adimlarin yan cumle hizasi; sorun yoksa None"""
    parcalar = [_katla(p) for p in yan_cumleler(norm)]
    for a in adimlar:
        k = a['komut']
        if k not in ('yuksel', 'alcal', 'irtifaya_cik'):
            continue
        n = _sayi_metni(a['metre'])
        adaylar = [p for p in parcalar if re.search(rf'(?<![\d.]){re.escape(n)}(?![\d.])', p)]
        if not adaylar:
            continue  # sayi yan cumleye ayrismadi (harita/ulac durumlari); cumle duzeyi yeterli
        def uygun(p):
            if k == 'yuksel':
                return bool(_YUKARI.search(p)) and not (_ASAGI.search(p) and not _YUKARI.search(p)) \
                    and not re.search(rf"{re.escape(n)} m'(?:ye|e|ya|a)\b", p)
            if k == 'alcal':
                return bool(_ASAGI.search(p)) and not re.search(rf"{re.escape(n)} m'(?:ye|e|ya|a)\b", p)
            return bool(_MUTLAK.search(p))
        if not any(uygun(p) for p in adaylar):
            return f'yan cumle hizasi: {k} {n}'
    return None
