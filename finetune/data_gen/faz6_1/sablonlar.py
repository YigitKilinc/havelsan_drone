"""Faz 6.1 sablonlari: Faz 6 sablonlari + kok neden duzeltmeleri + yeni kategoriler

Faz 6 dosyasi (faz6/sablonlar.py) DEGISMEZ (Faz 6 yeniden uretilebilir kalsin); burada turetilir:
  - CIKARILAN : ayni yuzeye iki farkli etiket veren sablonlar. '{metre} metre yükseğe çık' hem yuksel
                (goreli) hem irtifaya_cik (mutlak) idi; politika: "N metre yükseğe çık" = MUTLAK irtifa
                (irtifaya_cik), goreli yukselis "N metre yüksel / yukarı çık / daha yukarı" ile anlatilir.
  - EK_*      : ileri disindaki yonlerin (geri, sag/sol, dunya yonleri) sablon cesitliligi; Faz 6'da git_yon
                adimlarinin %52'si 'ileri' idi.
  - DUR       : normal durdurma / yerinde tutma (acil olmayan, LLM'e giden) ifadeleri -> {"komut":"dur"}
  - NAZIK     : nazik soru bicimli emirler ("20 metre yükselir misin") -> pozitif; bilgi sorulariyla
                ("20 metre yüksekte misin") minimal cift olusturur (negatifler.py: soru)
"""
from ..faz6 import sablonlar as s6
from ..faz6.sablonlar import GERI, S

# (tur, metin): bu sablonlar Faz 6.1'de kullanilmaz
CIKARILAN = {('yuksel', '{metre} metre yükseğe çık')}

EK_SABLONLAR = {
    'git_yon': [
        # geri
        S('geri yönde {metre} metre uç', 'zincir', **GERI), S('{metre} metre geriye uç', 'zincir', **GERI),
        S('arka tarafa doğru {metre} metre ilerle', 'zincir', **GERI),
        S('{metre} metre arkaya doğru uç', 'zincir', **GERI), S('geriye {metre} metre git', 'zincir', **GERI),
        S('{metre} metre kadar geriye çekil', 'zincir', **GERI), S('{metre} metre geri sür', 'zincir', **GERI),
        S('{metre} metre geri yönde ilerle', 'zincir', **GERI), S('arkaya {metre} metre kadar uç', 'zincir', **GERI),
        # sag / sol
        S('{sagsol_ad} tarafa doğru {metre} metre git', 'zincir'), S('{metre} metre {sagsol_ad} tarafa uç', 'zincir'),
        S('{sagsol} doğru {metre} metre ilerle', 'zincir'), S('{metre} metre {sagsol} doğru git', 'zincir'),
        S('{sagsol_ad} yöne doğru {metre} metre uç', 'zincir'), S('{metre} metre {sagsol} hareket et', 'zincir'),
        S('{sagsol_den} {metre} metre kadar git', 'zincir'), S('{metre} metre {sagsol_ad} yöne kay', 'zincir'),
        S('{sagsol} {metre} metre kadar kay', 'zincir'),
        # dunya yonleri
        S('{dunya_e} doğru {metre} metre git', 'zincir'), S('{metre} metre {dunya_e} ilerle', 'zincir'),
        S('{dunya} yönüne {metre} metre uç', 'zincir'), S('{dunya} tarafına doğru {metre} metre ilerle', 'zincir'),
        S('{metre} metre {dunya} yönünde uç', 'zincir'), S('{dunya} istikametine {metre} metre git', 'zincir'),
        S('{metre} metre kadar {dunya_e} git', 'zincir'), S('{dunya_e} {metre} metre yol al', 'zincir'),
        S('{dunya} yönünde {metre} metre kadar git', 'zincir'),
    ],
    'git_yon_sure': [
        S('{ssaniye} saniye geriye doğru uç', 'zincir', **GERI), S('{sagsol_ad} tarafa {ssaniye} saniye uç', 'zincir'),
        S('{ssaniye} saniye {dunya} yönünde ilerle', 'zincir'), S('{dunya} istikametinde {ssaniye} saniye git', 'zincir'),
        S('{ssaniye} saniye {sagsol} doğru git', 'zincir'),
    ],
    # nazik soru bicimli emirler (pozitif); bilgi sorulari negatifler.py 'soru' kategorisinde
    'yuksel': [S('{metre} metre yükselir misin', 'zincir', 'nazik'), S('{metre} metre yukarı çıkar mısın', 'zincir', 'nazik')],
    'alcal': [S('{metre} metre alçalır mısın', 'zincir', 'nazik'), S('{metre} metre aşağı iner misin', 'zincir', 'nazik')],
    'don': [S('{sagsol} {derece} derece döner misin', 'zincir', 'nazik'), S('{sagsol} döner misin', 'zincir', 'nazik')],
    'kalk': [S('kalkış yapar mısın', 'zincir', 'nazik'), S('havalanır mısın', 'zincir', 'nazik')],
    'in': [S('yere iner misin', 'zincir', 'nazik'), S('iniş yapar mısın', 'zincir', 'nazik')],
    'eve_don': [S('eve döner misin', 'zincir', 'nazik'), S('üsse döner misin', 'zincir', 'nazik')],
    'bekle': [S('{saniye} saniye bekler misin', 'zincir', 'nazik'),
              S('{saniye} saniye havada kalır mısın', 'zincir', 'nazik')],
}
EK_SABLONLAR['git_yon'] += [
    S('{dunya_e} {metre} metre gider misin', 'zincir', 'nazik'), S('{metre} metre geri gelir misin', 'zincir', 'nazik', **GERI),
    S('{sagsol} {metre} metre kayar mısın', 'zincir', 'nazik'),
]

EK_ULACLAR = {
    'git_yon': [S('{metre} metre geriye gidip', **GERI), S('{sagsol_ad} tarafa {metre} metre kayıp'),
                S('{dunya} yönünde {metre} metre ilerleyip'), S('{metre} metre arkaya çekilip', **GERI)],
}

# normal durdurma / yerinde tutma (sure yok, acil kelime yok -> LLM'e gider) -> dur.
# Politika (anlam.dur_politikasi): ACIK tutma ifadesi = dur; tek basina "bekle", "tamam bekle",
# "biraz bekle" sure belirtmez -> bilinmiyor (negatifler.py: belirsiz_bekle). Sureli tutma -> bekle.
# Hepsi canli korumanin (llm/04 _KOMUT_KOK_RE['dur']) kokleriyle eslesir.
DUR = [
    S('olduğun yerde kal'), S('olduğun yerde bekle'), S('yerinde kal'), S('yerinde bekle'), S('sabit kal'),
    S('havada sabit kal'), S('havada kal'), S('havada bekle'), S('hareket etme'), S('hiç hareket etme'),
    S('kıpırdama'), S('havada asılı kal'), S('hover yap'), S('hover moduna geç'), S('beklemede kal'),
    S('bulunduğun noktada kal'), S('olduğun konumda sabit kal'), S('şimdilik olduğun yerde kal'),
    S('bu noktada sabit kal'), S('orada kal'), S('kımıldama'), S('havada öylece kal'), S('konumunda sabit kal'),
    S('olduğun yerde asılı kal'), S('olduğun yerde hover yap'), S('yerinde sabit kal'), S('olduğun yerde beklemede kal'),
]


def _birlestir(taban, ek):
    sonuc = {}
    for tur, liste in taban.items():
        sonuc[tur] = [t for t in liste if (tur, t[0]) not in CIKARILAN] + list(ek.get(tur, []))
    for tur, liste in ek.items():
        sonuc.setdefault(tur, list(liste))
    return sonuc


SABLONLAR = _birlestir(s6.SABLONLAR, {**EK_SABLONLAR, 'dur': DUR})
ULACLAR = _birlestir(s6.ULACLAR, EK_ULACLAR)

# baglaclar, baglam kisitlari ve harita sablonlari Faz 6'dakiyle ayni
BAGLACLAR, SON_BAGLACLAR, BAGLAM_KISITLARI = s6.BAGLACLAR, s6.SON_BAGLACLAR, s6.BAGLAM_KISITLARI
HARITA_SABLONLARI, HARITA_ULACLARI = s6.HARITA_SABLONLARI, s6.HARITA_ULACLARI

# git_yon yon secimi (kisitsiz adimda): hedef ~%30-35 ileri (kritik zincirlerin ortuk ilerisi dahil)
YON_AGIRLIK = [('ileri', 10), ('geri', 16), ('sag', 13), ('sol', 13), ('kuzey', 11), ('guney', 11), ('dogu', 11),
               ('bati', 11)]
# donus yonu (derecesiz 180 sablonlari etikette 'sag': sol hafif agirlikli secilerek dengelenir)
DON_AGIRLIK = [('sag', 44), ('sol', 56)]
