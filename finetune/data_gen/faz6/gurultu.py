"""Faz 6 Whisper STT gurultusu ve konusma dili

Faz 4'un stt_gurultusu.py'sine ek olarak:
  - turkce karakter dusmesi kelime bazinda (yuksel, saga, alcal, don); sayi kelimeleri bozulmaz
    (normalize "dort"u sayi saymaz: Whisper sayilari zaten dogru yazar)
  - ek kaybi ("sağa dön" -> "sağ dön", "kuzeye 30 m git" -> "kuzey 30 m git")
  - yaygin yanlis duyumlar (ilerli, meter, soladın, yeniş yap)
  - dolgu / nezaket sozleri basta, sonda ve adimlar arasinda (şey, eee, lütfen, acaba, drone, hadi)
  - Whisper bicimi: turkce buyuk harfle baslar, virgul / nokta
yere_git adi harf dusmesine ugrarsa etiketteki ad da ayni bicime gelir (ad cumleden kopyalanir).
"""
from ...ortak import normalize
from ..stt_gurultusu import ASCII, KELIME_HATALARI, tr_buyuk

# (dogru, yanlis): butun kelime ya da kelime grubu eslesirse
EK_HATALARI = KELIME_HATALARI + [
    ('ilerle', 'ilerli'), ('ilerle', 'ilerla'), ('metre', 'meter'),
    ('sola dön', 'soladın'), ('sağa dön', 'sağadın'), ('iniş yap', 'yeniş yap'), ('iniş', 'inişi'),
    ('yüksel', 'yüksen'), ('yüksel', 'yüksele'), ('alçal', 'alçan'), ('dön', 'dönn'), ('git', 'gid'),
    ('kuzeye', 'kuzeyi'), ('batıya', 'batıyı'), ('doğuya', 'doğuyu'), ('geri', 'gari'), ('geri gel', 'geri gelin'),
    ('ardından', 'arttından'), ('sonra', 'sora'), ('sonra', 'soğra'),
    ('ilerleyip', 'ilerleyipte'), ('yükselip', 'yükselipte'), ('derece', 'dereci'),
]
EK_KAYBI = [('sağa', 'sağ'), ('sola', 'sol'), ('kuzeye', 'kuzey'), ('güneye', 'güney'), ('doğuya', 'doğu'),
            ('batıya', 'batı'), ('arkaya', 'arka'), ('ileriye', 'ileri'), ('geriye', 'geri')]
DOLGU_BAS = ['şey', 'eee', 'ııı', 'hadi', 'drone', 'tamam', 'şimdi', 'evet', 'peki', 'bak', 'acaba', 'şey yani',
             'tamam drone', 'drone hadi', 'ee şimdi', 'lütfen', 'hemen', 'pekala', 'haydi bakalım']
DOLGU_SON = ['lütfen', 'hadi', 'bakalım', 'tamam mı', 'acaba', 'şimdi', 'hemen', 'olur mu', 'tamam']
DOLGU_ARA = ['eee', 'şey', 'ııı', 'yani', 'hani', 'ee']
ARA_BAGLACLAR = {'sonra', 've', 'ardından', 'arkasından', 'sonrasında', 'akabinde', 'bitince', 'önce'}
_SAYI_KELIMELERI = {'sıfır', 'bir', 'iki', 'üç', 'dört', 'beş', 'altı', 'yedi', 'sekiz', 'dokuz', 'on', 'yirmi',
                    'otuz', 'kırk', 'elli', 'altmış', 'yetmiş', 'seksen', 'doksan', 'yüz', 'bin', 'buçuk',
                    'yarım'}


def _sayi_kelimesi_mi(kelime):
    return any(kelime.startswith(s) for s in _SAYI_KELIMELERI) or kelime in ('ona', 'onu', 'onda', 'ondan')


def _degistir(rng, cumle, liste):
    """cumlede gecen (dogru -> yanlis) ciftlerinden birini uygular"""
    k = f' {cumle} '
    adaylar = [(d, y) for d, y in liste if f' {d} ' in k]
    if not adaylar:
        return cumle
    d, y = rng.choice(adaylar)
    return k.replace(f' {d} ', f' {y} ', 1).strip()


def harf_dusur(rng, cumle, oran):
    """kelime bazinda turkce karakter kaybi; sayi kelimeleri korunur, sayiya donusen kelime ('ön' -> 'on')
    bozulmaz"""
    kelimeler = []
    for k in cumle.split():
        yeni = k.translate(ASCII)
        if not _sayi_kelimesi_mi(k) and not _sayi_kelimesi_mi(yeni) and rng.random() < oran:
            k = yeni
        kelimeler.append(k)
    return ' '.join(kelimeler)


def dolgu(rng, cumle):
    r = rng.random()
    if r < 0.5:
        return f'{rng.choice(DOLGU_BAS)} {cumle}'
    if r < 0.8:
        return f'{cumle} {rng.choice(DOLGU_SON)}'
    # ara dolgu yalniz baglactan hemen sonra: sayinin ("yirmi ee beş") ya da yer adinin ortasina girmez
    kelimeler = cumle.split()
    yerler = [i + 1 for i, k in enumerate(kelimeler[:-1]) if k in ARA_BAGLACLAR]
    if not yerler:
        return f'{rng.choice(DOLGU_BAS)} {cumle}'
    i = rng.choice(yerler)
    return ' '.join(kelimeler[:i] + [rng.choice(DOLGU_ARA)] + kelimeler[i:])


def whisper_bicimi(rng, cumle):
    cumle = tr_buyuk(cumle[0]) + cumle[1:]
    if rng.random() < 0.4:
        for b in (' sonra ', ' ardından ', ' ve ', ' daha sonra '):
            cumle = cumle.replace(b, ',' + b)
    return cumle + rng.choice(['.', '.', '', '!', '?' if cumle.endswith('mısın') else '.'])


def gurultu_ekle(rng, cumle, adimlar):
    """(cumle, adimlar, uygulanan) — adimlar yalniz yere_git adi harf dusmesine ugrarsa degisir"""
    uygulanan = []
    if rng.random() < 0.45:
        yeni = _degistir(rng, cumle, EK_HATALARI)
        if yeni != cumle:
            cumle, uygulanan = yeni, uygulanan + ['kelime']
    if rng.random() < 0.3:
        yeni = _degistir(rng, cumle, EK_KAYBI)
        if yeni != cumle:
            cumle, uygulanan = yeni, uygulanan + ['ek_kaybi']
    if rng.random() < 0.2 and ' ve ' in f' {cumle} ':
        kelimeler = cumle.split()
        adaylar = [i for i, k in enumerate(kelimeler) if k == 've' and 0 < i < len(kelimeler) - 1]
        if adaylar:
            del kelimeler[rng.choice(adaylar)]
            cumle, uygulanan = ' '.join(kelimeler), uygulanan + ['baglac']
    if rng.random() < 0.22:
        yeni = harf_dusur(rng, cumle, rng.choice([0.4, 0.7, 1.0]))
        if yeni != cumle:
            cumle, uygulanan = yeni, uygulanan + ['ascii']
            adimlar = [_ad_ascii(a, cumle) for a in adimlar]
    if rng.random() < 0.35:
        cumle, uygulanan = dolgu(rng, cumle), uygulanan + ['dolgu']
    if rng.random() < 0.45:
        cumle, uygulanan = whisper_bicimi(rng, cumle), uygulanan + ['bicim']
    return cumle, adimlar, uygulanan


def _ad_ascii(adim, cumle):
    """yere_git adi cumlede harf dusmesine ugradiysa etiketteki ad da o bicime gelir"""
    if adim['komut'] != 'yere_git':
        return adim
    ascii_ad = adim['ad'].translate(ASCII)
    if adim['ad'] not in normalize(cumle) and ascii_ad in normalize(cumle):
        return {**adim, 'ad': ascii_ad}
    return adim
