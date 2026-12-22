"""Faz 6 sablonlari: (metin, sabit alanlar, etiketler)

Bosluklar (doldur.py): {metre} {irtifa} {derece} {saniye} {dakika} {mps} {kmsaat} {enlem} {boylam}
  {yon} yonelme ('kuzeye', 'sağa', 'ileri')   {taraf} yalin ('kuzey', 'sağ', 'ön')
  {dunya} 'kuzey'  {dunya_e} 'kuzeye'  {sagsol} 'sağa'  {sagsol_ad} 'sağ'  {sagsol_den} 'sağdan'
  {yer} yakin yer turu yonelmesi ('hastaneye')
  {ssaniye} / {sdakika}: git_yon suresi (etikette 'saniye')
  {hiz} / {hiz_kmsaat}: o adima ozel hiz (etikette 'hiz', m/s)
Etiketler:
  ortuk     yon kelimesi gecmeyen hareket ("20 m ilerle", "düz git"): etiket hep 'ileri'
  zincir    cok adimli cumlede onceki adimdan sonra guvenle kullanilir ("devam et" degil: onceki yonu
            surdurmek de anlasilabilir, yalniz tek adimda/ilk adimda kullanilir)
  donus180  derecesi soylenmeyen arkaya donus (etikette 180)
"""


def S(metin, *etiketler, **sabit):
    return (metin, sabit, frozenset(etiketler))


ILERI, GERI = {'yon': 'ileri'}, {'yon': 'geri'}

SABLONLAR = {
    'git_yon': [
        # --- yonsuz / ortuk ileri (oncelikli: canli testteki "20 m ilerle" -> geri hatasi)
        S('{metre} metre ilerle', 'ortuk', 'zincir', **ILERI), S('ilerle {metre} metre', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre düz git', 'ortuk', 'zincir', **ILERI), S('{metre} metre düz ilerle', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre devam et', 'ortuk', **ILERI), S('düz devam et {metre} metre', 'ortuk', **ILERI),
        S('öne {metre} metre git', 'ortuk', 'zincir', **ILERI), S('önden {metre} metre ilerle', 'ortuk', 'zincir', **ILERI),
        S('ileriye doğru {metre} metre devam et', 'zincir', **ILERI), S('{metre} metre ileriye git', 'zincir', **ILERI),
        S('{metre} metre öne doğru uç', 'ortuk', 'zincir', **ILERI), S('dümdüz {metre} metre ilerle', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre dümdüz git', 'ortuk', 'zincir', **ILERI), S('baktığın yöne {metre} metre ilerle', 'ortuk', 'zincir', **ILERI),
        S('burnunun yönünde {metre} metre git', 'ortuk', 'zincir', **ILERI), S('{metre} metre kadar ilerle', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre ilerlesene', 'ortuk', 'zincir', **ILERI), S('{metre} metre ilerler misin', 'ortuk', 'zincir', **ILERI),
        S('düz {metre} metre git', 'ortuk', 'zincir', **ILERI), S('{metre} metre yol al', 'ortuk', **ILERI),
        S('{metre} metre daha ilerle', 'ortuk', 'zincir', **ILERI), S('{metre} metre daha devam et', 'ortuk', **ILERI),
        S('önüne doğru {metre} metre git', 'ortuk', 'zincir', **ILERI), S('dosdoğru {metre} metre git', 'ortuk', 'zincir', **ILERI),
        S('düz ilerle {metre} metre', 'ortuk', 'zincir', **ILERI), S('ilerle {metre} metre kadar', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre ilerleyiver', 'ortuk', 'zincir', **ILERI), S('bir {metre} metre ilerle', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre öne git', 'ortuk', 'zincir', **ILERI), S('ön tarafa {metre} metre uç', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre ileri doğru ilerle', 'zincir', **ILERI), S('ileri yönde {metre} metre git', 'zincir', **ILERI),
        S('{metre} metre ileri sür', 'zincir', **ILERI), S('ileri doğru {metre} metre ilerle', 'zincir', **ILERI),
        S('devam et {metre} metre', 'ortuk', **ILERI), S('{metre} metre düz uç', 'ortuk', 'zincir', **ILERI),
        S('{metre} metre ileri git', 'zincir', **ILERI), S('ileri {metre} metre uç', 'zincir', **ILERI),
        # --- ortuk / gunluk geri
        S('{metre} metre gerile', 'zincir', **GERI), S('{metre} metre geri çekil', 'zincir', **GERI),
        S('{metre} metre geri gel', 'zincir', **GERI), S('arkaya {metre} metre git', 'zincir', **GERI),
        S('{metre} metre geriye git', 'zincir', **GERI), S('geriye doğru {metre} metre uç', 'zincir', **GERI),
        S('arkaya doğru {metre} metre çekil', 'zincir', **GERI), S('{metre} metre arkaya çekil', 'zincir', **GERI),
        S('arka tarafa {metre} metre git', 'zincir', **GERI), S('{metre} metre geri bas', 'zincir', **GERI),
        S('geri çekil {metre} metre', 'zincir', **GERI), S('{metre} metre kadar geri gel', 'zincir', **GERI),
        S('{metre} metre geri uç', 'zincir', **GERI), S('arkana doğru {metre} metre git', 'zincir', **GERI),
        S('geri git {metre} metre', 'zincir', **GERI), S('{metre} metre geri geri git', 'zincir', **GERI),
        S('{metre} metre geriye doğru ilerle', 'zincir', **GERI), S('geri {metre} metre gel', 'zincir', **GERI),
        # --- yanal (sag / sol)
        S('{sagsol} {metre} metre kay', 'zincir'), S('{sagsol} {metre} metre yanla', 'zincir'),
        S('{sagsol_den} {metre} metre git', 'zincir'), S('{sagsol_den} {metre} metre ilerle', 'zincir'),
        S('{sagsol} doğru {metre} metre kay', 'zincir'), S('{metre} metre {sagsol} kay', 'zincir'),
        S('{sagsol_ad} tarafa {metre} metre kay', 'zincir'), S('{metre} metre {sagsol} yanaş', 'zincir'),
        S('{sagsol} {metre} metre yana git', 'zincir'), S('{metre} metre {sagsol_ad} yana kay', 'zincir'),
        S('{sagsol} {metre} metre git', 'zincir'), S('{metre} metre {sagsol} git', 'zincir'),
        S('{sagsol} {metre} metre uç', 'zincir'), S('{sagsol} {metre} metre ilerle', 'zincir'),
        S('{sagsol_ad} yöne {metre} metre git', 'zincir'), S('{sagsol_ad} tarafına {metre} metre uç', 'zincir'),
        S('yana doğru {sagsol} {metre} metre kay', 'zincir'), S('{sagsol_den} {metre} metre uç', 'zincir'),
        # --- dunya yonleri
        S('{dunya_e} {metre} metre git', 'zincir'), S('{dunya_e} {metre} metre uç', 'zincir'),
        S('{metre} metre {dunya_e} git', 'zincir'), S('{dunya} yönünde {metre} metre ilerle', 'zincir'),
        S('{dunya_e} doğru {metre} metre ilerle', 'zincir'), S('{dunya} istikametinde {metre} metre uç', 'zincir'),
        S('{metre} metre {dunya} yönüne git', 'zincir'), S('{dunya_e} {metre} metre ilerle', 'zincir'),
        S('{metre} metre {dunya_e} doğru uç', 'zincir'), S('{dunya} tarafına {metre} metre git', 'zincir'),
        S('{dunya_e} {metre} metre kadar uç', 'zincir'), S('{metre} metre {dunya} istikametine uç', 'zincir'),
        S('{dunya} {metre} metre git', 'zincir'), S('{dunya_e} doğru {metre} metre yol al', 'zincir'),
        # --- genel yon
        S('{yon} {metre} metre git', 'zincir'), S('{metre} metre {yon} uç', 'zincir'),
        S('{yon} doğru {metre} metre hareket et', 'zincir'), S('{taraf} tarafına {metre} metre ilerle', 'zincir'),
    ],
    # sureli yon ucusu (canli sema: git_yon {yon, saniye})
    'git_yon_sure': [
        S('{dunya_e} {ssaniye} saniye uç', 'zincir'), S('{ssaniye} saniye {dunya_e} git', 'zincir'),
        S('{dunya_e} doğru {ssaniye} saniye ilerle', 'zincir'), S('{ssaniye} saniye ilerle', 'ortuk', 'zincir', **ILERI),
        S('{ssaniye} saniye düz git', 'ortuk', 'zincir', **ILERI), S('{ssaniye} saniye geri gel', 'zincir', **GERI),
        S('{sagsol} {ssaniye} saniye git', 'zincir'), S('{dunya} yönünde {ssaniye} saniye uç', 'zincir'),
        S('{ssaniye} saniye boyunca {yon} uç', 'zincir'), S('{yon} {ssaniye} saniye boyunca git', 'zincir'),
        S('{ssaniye} saniye {yon} doğru uç', 'zincir'), S('{dunya_e} {sdakika} dakika uç', 'zincir'),
        S('{ssaniye} saniye öne doğru uç', 'ortuk', 'zincir', **ILERI), S('{sagsol} {ssaniye} saniye kay', 'zincir'),
        S('{ssaniye} saniye geriye uç', 'zincir', **GERI), S('{yon} {ssaniye} saniye uç', 'zincir'),
        S('{ssaniye} saniye boyunca ilerle', 'ortuk', 'zincir', **ILERI), S('{sdakika} dakika düz uç', 'ortuk', 'zincir', **ILERI),
        S('{dunya_e} {ssaniye} saniye kadar git', 'zincir'), S('{ssaniye} saniye {sagsol} uç', 'zincir'),
    ],
    # o adima ozel hiz (canli sema: git_yon/yuksel/alcal/irtifaya_cik {hiz}); kalici hiz hiz_ayarla'dir
    'adim_hizi': [
        S('{yon} {metre} metre {hiz} m/s ile git', 'zincir', komut='git_yon'),
        S('{metre} metre {yon} {hiz} metre saniye hızla git', 'zincir', komut='git_yon'),
        S('{dunya_e} {metre} metre saniyede {hiz} metre hızla uç', 'zincir', komut='git_yon'),
        S('{metre} metre {dunya_e} saatte {hiz_kmsaat} kilometre hızla git', 'zincir', komut='git_yon'),
        S('{yon} {metre} metre {hiz_kmsaat} km/saat ile uç', 'zincir', komut='git_yon'),
        S('{metre} metre ilerle {hiz} m/s hızla', 'ortuk', 'zincir', komut='git_yon', **ILERI),
        S('{hiz} m/s hızla {metre} metre ilerle', 'ortuk', 'zincir', komut='git_yon', **ILERI),
        S('{metre} metre ileri {hiz} m/s ile git', 'zincir', komut='git_yon', **ILERI),
        S('{sagsol} {metre} metre {hiz} metre saniye hızla kay', 'zincir', komut='git_yon'),
        S('{yon} {ssaniye} saniye {hiz} m/s ile uç', 'zincir', komut='git_yon'),
        S('{hiz} m/s hızla {metre} metre yüksel', 'zincir', komut='yuksel'),
        S('{metre} metre {hiz} metre saniye hızla yüksel', 'zincir', komut='yuksel'),
        S('{metre} metre yukarı çık {hiz} m/s ile', 'zincir', komut='yuksel'),
        S('{metre} metre alçal {hiz} m/s ile', 'zincir', komut='alcal'),
        S('yavaşça {hiz} m/s hızla {metre} metre alçal', 'zincir', komut='alcal'),
        S('{irtifa} metreye {hiz} m/s hızla çık', 'zincir', komut='irtifaya_cik'),
        S('{hiz} metre saniye hızla {irtifa} metreye in', 'zincir', komut='irtifaya_cik'),
        S('{metre} metre {yon} saniyede {hiz} metre hızla ilerle', 'zincir', komut='git_yon'),
        S('saatte {hiz_kmsaat} kilometre hızla {yon} {metre} metre uç', 'zincir', komut='git_yon'),
        S('{metre} metre geri {hiz} m/s ile gel', 'zincir', komut='git_yon', **GERI),
    ],
    'hiz_ayarla': [
        S('hızı {mps} m/s olarak ayarla', 'zincir'), S('hızını {mps} m/s yap', 'zincir'),
        S('uçuş hızını {mps} metre saniye yap', 'zincir'), S('hızı saatte {kmsaat} kilometre olarak ayarla', 'zincir'),
        S('seyir hızını {mps} m/s yap', 'zincir'), S('{mps} m/s hıza geç', 'zincir'),
        S('hızını {kmsaat} km/h yap', 'zincir'), S('bundan sonra {mps} m/s hızla uç', 'zincir'),
        S('hızını {mps} metre saniyeye çek', 'zincir'), S('hız limitini {mps} m/s yap', 'zincir'),
        S('varsayılan hızı {mps} m/s yap', 'zincir'), S('hızını saniyede {mps} metre olarak ayarla', 'zincir'),
        S('hızını {kmsaat} kilometre saate ayarla', 'zincir'), S('hızı {mps} m/s seviyesine düşür', 'zincir'),
    ],
    'yuksel': [
        S('{metre} metre daha yukarı', 'zincir'), S('{metre} metre yukarı doğru çık', 'zincir'),
        S('irtifayı {metre} metre yükselt', 'zincir'), S('{metre} metre yükseklik kazan', 'zincir'),
        S('yukarı doğru {metre} metre tırman', 'zincir'), S('{metre} metre yukarıya tırman', 'zincir'),
        S('{metre} metre yüksel bakalım', 'zincir'), S('olduğun yerden {metre} metre yüksel', 'zincir'),
        S('{metre} metre yükseğe çık', 'zincir'), S('bir {metre} metre yukarı çık', 'zincir'),
        S('{metre} metre irtifa artır', 'zincir'), S('{metre} metre üste çık', 'zincir'),
        S('mevcut irtifanın {metre} metre üstüne çık', 'zincir'), S('{metre} metre yükselsene', 'zincir'),
    ],
    'alcal': [
        S('{metre} metre aşağı süzül', 'zincir'), S('{metre} metre irtifa düşür', 'zincir'),
        S('aşağı doğru {metre} metre in', 'zincir'), S('{metre} metre aşağıya alçal', 'zincir'),
        S('{metre} metre daha aşağı', 'zincir'), S('olduğun yerden {metre} metre alçal', 'zincir'),
        S('{metre} metre aşağı insene', 'zincir'), S('irtifayı {metre} metre düşür', 'zincir'),
        S('{metre} metre alçalsana', 'zincir'), S('mevcut irtifadan {metre} metre in', 'zincir'),
        S('bir {metre} metre aşağı in', 'zincir'), S('{metre} metre aşağıya doğru süzül', 'zincir'),
    ],
    'irtifaya_cik': [
        S('{irtifa} metre seviyesine çık', 'zincir'), S('{irtifa} metre seviyesine in', 'zincir'),
        S('irtifanı {irtifa} metreye çek', 'zincir'), S('{irtifa} metre irtifaya alçal', 'zincir'),
        S('yükseklik {irtifa} metre olsun', 'zincir'), S('{irtifa} metrede sabitlen', 'zincir'),
        S('{irtifa} metre irtifada kal', 'zincir'), S('irtifayı {irtifa} metreye ayarla', 'zincir'),
        S('yerden {irtifa} metre yüksekliğe çık', 'zincir'), S('{irtifa} metreye kadar alçal', 'zincir'),
        S('{irtifa} metre yüksekliğe in', 'zincir'), S('irtifa {irtifa} metre', 'zincir'),
        S('{irtifa} metre yükseğe çık', 'zincir'), S('{irtifa} metreye yüksel', 'zincir'),
    ],
    'kalk': [
        S('{irtifa} metre yükseğe kalk', 'zincir'), S('{irtifa} metre irtifaya kalkış yap', 'zincir'),
        S('{irtifa} metreye kadar havalan', 'zincir'), S('kalkış yap {irtifa} metre', 'zincir'),
        S('havalan {irtifa} metreye kadar', 'zincir'), S('motorları çalıştır ve havalan', 'zincir'),
        S('kalkışı başlat', 'zincir'), S('havalanıver', 'zincir'), S('kalkış yapalım', 'zincir'),
        S('kalk bakalım', 'zincir'), S('yerden havalan', 'zincir'), S('kalkış yapabilirsin', 'zincir'),
        S('{irtifa} metreye kalkış yap', 'zincir'), S('drone havalansın', 'zincir'),
    ],
    'in': [
        S('güvenli iniş yap', 'zincir'), S('inişe başla', 'zincir'), S('yere doğru in ve kon', 'zincir'),
        S('iniş prosedürünü başlat', 'zincir'), S('yere in lütfen', 'zincir'), S('olduğun yere kon', 'zincir'),
        S('iniş yapıver', 'zincir'), S('aşağı in ve iniş yap', 'zincir'), S('yere iniver', 'zincir'),
        S('hemen iniş yap', 'zincir'), S('inişe geçebilirsin', 'zincir'), S('kon artık', 'zincir'),
    ],
    'don': [
        S('{sagsol} dön', 'zincir'), S('{sagsol} {derece} derece dön', 'zincir'),
        S('{derece} derece {sagsol} dön', 'zincir'), S('{sagsol} doğru dön', 'zincir'),
        S('{sagsol_ad} tarafa dön', 'zincir'), S('{sagsol} {derece} derece çevril', 'zincir'),
        S('burnunu {sagsol} {derece} derece çevir', 'zincir'), S('{sagsol} {derece} derece yön değiştir', 'zincir'),
        S('{derece} derece {sagsol_ad} tarafa dön', 'zincir'), S('{sagsol} dönüver', 'zincir'),
        S('{sagsol} kır', 'zincir'), S('{sagsol} {derece} derece kır', 'zincir'),
        S('yönünü {sagsol} çevir', 'zincir'), S('{sagsol_ad} tarafa {derece} derece yön değiştir', 'zincir'),
        S('{sagsol} {derece} derecelik bir dönüş yap', 'zincir'), S('{sagsol} doğru {derece} derece çevril', 'zincir'),
        # derecesiz arkaya donus -> 180 (yon: sag)
        S('arkana dön', 'donus180', 'zincir', yon='sag', derece=180),
        S('geriye dön', 'donus180', 'zincir', yon='sag', derece=180),
        S('arkaya dön', 'donus180', 'zincir', yon='sag', derece=180),
        S('u dönüşü yap', 'donus180', 'zincir', yon='sag', derece=180),
        S('yüzünü arkaya çevir', 'donus180', 'zincir', yon='sag', derece=180),
        S('burnunu arkaya çevir', 'donus180', 'zincir', yon='sag', derece=180),
        S('tam ters yöne dön', 'donus180', 'zincir', yon='sag', derece=180),
        S('arkanı dön', 'donus180', 'zincir', yon='sag', derece=180),
    ],
    'git_koordinat': [
        S('enlem {enlem} boylam {boylam} noktasına {irtifa} metre irtifada uç', 'zincir'),
        S('{enlem} {boylam} konumuna git', 'zincir'), S('koordinat {enlem} {boylam} irtifa {irtifa} metre', 'zincir'),
        S('enlem {enlem} boylam {boylam} konumuna {irtifa} metre yükseklikte git', 'zincir'),
        S('git enlem {enlem} boylam {boylam}', 'zincir'), S('hedef koordinat enlem {enlem} boylam {boylam}', 'zincir'),
        S('enlemi {enlem} boylamı {boylam} olan noktaya uç', 'zincir'),
        S('{enlem} enlem {boylam} boylam noktasına {irtifa} metrede git', 'zincir'),
        S('şu koordinatlara uç {enlem} {boylam}', 'zincir'), S('enlem {enlem} boylam {boylam} hedefine git', 'zincir'),
    ],
    'bekle': [
        S('{saniye} saniye oyalan', 'zincir'), S('{saniye} saniye orada bekle', 'zincir'),
        S('{saniye} saniye beklemeye geç', 'zincir'), S('{saniye} saniye sabit kal', 'zincir'),
        S('{saniye} saniye askıda kal', 'zincir'), S('{saniye} saniye havada süzül', 'zincir'),
        S('{dakika} dakika orada kal', 'zincir'), S('{saniye} saniye bekleyiver', 'zincir'),
        S('{saniye} saniye boyunca havada kal', 'zincir'), S('{saniye} saniye mola ver', 'zincir'),
        S('{dakika} dakika havada asılı kal', 'zincir'), S('{saniye} saniyelik bekleme yap', 'zincir'),
    ],
    'eve_don': [
        S('eve dönüş başlat', 'zincir'), S('üsse dönüş yap', 'zincir'), S('başlangıca dön', 'zincir'),
        S('eve geri uç', 'zincir'), S('eve dönüş moduna geç', 'zincir'), S('kalkış noktasına uç', 'zincir'),
        S('evine dön artık', 'zincir'), S('başlangıç noktasına uç', 'zincir'), S('üsse uç', 'zincir'),
        S('geldiğin noktaya geri dön', 'zincir'),
    ],
    'yakin_yere_git': [
        S('en yakındaki {yer} git', 'zincir'), S('bize en yakın {yer} uç', 'zincir'),
        S('çevredeki en yakın {yer} git', 'zincir'), S('en kısa yoldan en yakın {yer} git', 'zincir'),
        S('civardaki {yer} uç', 'zincir'), S('buralardaki en yakın {yer} git', 'zincir'),
        S('yakınlardaki {yer} git', 'zincir'), S('bulunduğun yere en yakın {yer} git', 'zincir'),
        S('en yakın {yer} kadar uç', 'zincir'), S('hemen en yakın {yer} uç', 'zincir'),
        S('yakındaki {yer} uç', 'zincir'), S('en yakın {yer} yönel', 'zincir'),
        S('yakındaki {yer} doğru uç', 'zincir'), S('en yakın {yer} rota çiz', 'zincir'),
    ],
}

# cok adimda adimin ulacli hali ("yükselip", "dönüp"); son adim olamaz
ULACLAR = {
    'git_yon': [
        S('{metre} metre ilerleyip', 'ortuk', **ILERI), S('{metre} metre düz gidip', 'ortuk', **ILERI),
        S('{metre} metre ileri gidip', **ILERI), S('öne {metre} metre gidip', 'ortuk', **ILERI),
        S('geri {metre} metre gelip', **GERI), S('{metre} metre geri çekilip', **GERI),
        S('{metre} metre gerileyip', **GERI), S('{sagsol} {metre} metre kayıp'),
        S('{sagsol_den} {metre} metre gidip'), S('{dunya_e} {metre} metre uçup'),
        S('{dunya_e} {metre} metre gidip'), S('{yon} {metre} metre ilerleyip'),
    ],
    'git_yon_sure': [S('{dunya_e} {ssaniye} saniye uçup'), S('{ssaniye} saniye ilerleyip', 'ortuk', **ILERI)],
    'adim_hizi': [S('{yon} {metre} metre {hiz} m/s ile gidip', komut='git_yon'),
                  S('{hiz} m/s hızla {metre} metre yükselip', komut='yuksel')],
    'don': [S('{sagsol} dönüp'), S('{sagsol} {derece} derece dönüp'), S('{derece} derece {sagsol} dönüp'),
            S('arkana dönüp', 'donus180', yon='sag', derece=180), S('{sagsol} kırıp')],
    'yuksel': [S('{metre} metre yükselip'), S('{metre} metre yukarı çıkıp'), S('{metre} metre tırmanıp')],
    'alcal': [S('{metre} metre alçalıp'), S('{metre} metre aşağı inip'), S('{metre} metre süzülüp')],
    'irtifaya_cik': [S('{irtifa} metreye çıkıp'), S('{irtifa} metreye inip'), S('irtifayı {irtifa} metre yapıp')],
    'kalk': [S('kalkıp'), S('havalanıp'), S('kalkış yapıp'), S('{irtifa} metreye kalkıp')],
    'bekle': [S('{saniye} saniye bekleyip'), S('{saniye} saniye havada kalıp'), S('{dakika} dakika bekleyip')],
    'hiz_ayarla': [S('hızını {mps} m/s yapıp'), S('hızı {mps} metre saniyeye ayarlayıp')],
    'yakin_yere_git': [S('en yakın {yer} gidip'), S('yakındaki {yer} uçup')],
}

# cok adimli cumle baglaclari: (metin, agirlik); '' bagsiz seri konusma, ',' whisper virgulu
BAGLACLAR = [
    ('sonra', 18), ('ve', 14), ('ardından', 8), ('daha sonra', 6), ('ondan sonra', 6), ('arkasından', 4),
    ('sonrasında', 5), ('akabinde', 3), ('sonra da', 4), ('ve sonra', 5), ('ve ardından', 3), ('', 8),
    (',', 6), ('ondan sonra da', 2), ('bunun ardından', 2), ('bitince', 2), ('daha sonra da', 2),
]
SON_BAGLACLAR = ['en son', 've son olarak', 'en sonunda', 'son olarak', 've en son']

# zincirde yonsuz adimdan once gelen "baglam" adimlari: yon sizintisini (onceki yonu kopyalama) kirar
BAGLAM_KISITLARI = [
    ({'komut': 'git_yon', 'yon': 'geri'}, 30),
    ({'komut': 'don'}, 28),
    ({'komut': 'git_yon', 'yon': 'sag'}, 7), ({'komut': 'git_yon', 'yon': 'sol'}, 7),
    ({'komut': 'git_yon', 'dunya': True}, 14),
    ({'komut': 'don', 'donus180': True}, 5),
    ({'komut': 'git_yon', 'yon': 'ileri'}, 5),
    ({'komut': 'yuksel'}, 2), ({'komut': 'alcal'}, 2),
]

# yere_git: Faz 5'in 30 sablonuna ek (bosluklar: {yer_e} yonelme, {yer} yalin)
HARITA_SABLONLARI = [
    '{yer_e} doğru yola çık', '{yer_e} rota oluştur', '{yer_e} uçuş başlat', '{yer} istikametine uç',
    '{yer} yönüne git', '{yer} üstüne uç', '{yer_e} varana kadar uç', '{yer_e} kadar ilerle',
    '{yer} civarına git', '{yer_e} gidiver', '{yer_e} gidebilir misin', '{yer_e} uçabilir misin',
    'hedef {yer}', 'hedefimiz {yer}', 'şimdi de {yer_e} git', 'oradan {yer_e} geç', '{yer_e} intikal et',
    '{yer_e} yol al', 'git {yer_e}', 'uç {yer_e}', 'hadi gidelim {yer_e}', '{yer} tarafına git',
    '{yer} üzerine doğru uç', 'beni {yer_e} götür', '{yer_e} doğru ilerle', '{yer_e} kadar uçuver',
    '{yer} konumuna uç', '{yer} noktasına git', '{yer_e} gitmeni istiyorum lütfen', 'rotayı {yer_e} ayarla',
    '{yer} hedefine uç', '{yer_e} yönelir misin', 'doğruca {yer_e} git', 'direkt {yer_e} uç',
]
HARITA_ULACLARI = ['{yer_e} gidince', '{yer_e} varıp', '{yer} üstüne çıkıp', '{yer_e} uçtuktan sonra',
                   '{yer_e} ulaşınca', '{yer_e} gelince', '{yer} üzerine varınca', '{yer_e} intikal edip']
