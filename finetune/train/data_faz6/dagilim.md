# Faz 6 veri dağılımı

Üretim: `python3 -m finetune.data_gen.faz6.uret --tohum 42 --olcek 1.0` → `finetune/train/data_faz6/`  
Denetim: `python3 -m finetune.data_gen.faz6.dogrula`

Temizlenmiş Faz 5 verisinin tamamı + yeni Faz 6 örnekleri tek sette. Her satırın `meta.faz` alanı `faz5` ya da `faz6`; Faz 5 satırlarında yapılan düzeltmeler `meta.faz5_duzeltme` listesinde.

## Özet

| bölüm | toplam | Faz 5 (temiz) | Faz 6 (yeni) | çok adımlı | negatif | negatif oranı (yeni) | STT gürültülü |
|---|---|---|---|---|---|---|---|
| train | 32365 | 4605 | 27760 | 15568 (48.1%) | 4192 (13.0%) | 13.1% | 4726 (14.6%) |
| val | 3467 | 798 | 2669 | 1545 (44.6%) | 475 (13.7%) | 13.9% | 498 (14.4%) |
| test | 4204 | 962 | 3242 | 1934 (46.0%) | 547 (13.0%) | 13.7% | 621 (14.8%) |

## Adım sayısı dağılımı (negatifler hariç)

| adım | train | val | test |
|---|---|---|---|
| 1 | 12605 | 1447 | 1723 |
| 2 | 4471 | 501 | 566 |
| 3 | 4619 | 431 | 578 |
| 4 | 3923 | 374 | 479 |
| 5 | 2555 | 239 | 311 |

## Komut dağılımı (adım sayısı)

| komut | train | val | test |
|---|---|---|---|
| alcal | 2351 | 248 | 447 |
| bekle | 2953 | 324 | 402 |
| bilinmiyor | 4192 | 475 | 547 |
| don | 7330 | 689 | 923 |
| dur | 137 | 15 | 13 |
| eve_don | 1768 | 170 | 230 |
| git_koordinat | 1015 | 130 | 158 |
| git_yon | 25799 | 2605 | 3001 |
| hiz_ayarla | 1812 | 140 | 212 |
| in | 1687 | 164 | 184 |
| irtifaya_cik | 2779 | 302 | 315 |
| kalk | 4373 | 462 | 538 |
| yakin_yere_git | 2072 | 240 | 257 |
| yere_git | 6434 | 606 | 858 |
| yuksel | 3361 | 338 | 522 |

## Özel durumlar

| durum | train | val | test |
|---|---|---|---|
| yönsüz/örtük ileri adımı içeren | 9610 | 938 | 1161 |
| kritik zincir (yönsüz adım başka yönden hemen sonra) | 5430 | 502 | 624 |
| süreli git_yon (saniye) | 2177 | 199 | 250 |
| adım hızı (hiz) | 2130 | 195 | 233 |
| derecesiz dönüş 90 | 2558 | 275 | 129 |
| arkaya dönüş 180 | 542 | 44 | 45 |
| ondalıklı sayı (koordinat hariç) | 4326 | 380 | 479 |
| 4-5 adımlı | 6478 | 613 | 790 |

## Kategori dağılımı

| kategori | train | val | test |
|---|---|---|---|
| cok_adim | 713 | 134 | 151 |
| harita_cok | 165 | 24 | 45 |
| harita_tek | 479 | 62 | 122 |
| negatif | 4192 | 475 | 547 |
| tek_adim | 2699 | 475 | 542 |
| tek_adim_hizi | 824 | 88 | 99 |
| tek_alcal | 339 | 29 | 39 |
| tek_bekle | 178 | 19 | 20 |
| tek_don | 406 | 46 | 49 |
| tek_eve_don | 99 | 9 | 10 |
| tek_git_koordinat | 275 | 29 | 36 |
| tek_hareket | 2379 | 255 | 276 |
| tek_hiz_ayarla | 194 | 16 | 13 |
| tek_in | 117 | 7 | 14 |
| tek_irtifaya_cik | 399 | 35 | 30 |
| tek_kalk | 214 | 22 | 25 |
| tek_sureli | 607 | 62 | 78 |
| tek_yakin_yere_git | 393 | 50 | 42 |
| tek_yere_git | 2573 | 200 | 283 |
| tek_yuksel | 430 | 43 | 45 |
| zincir_genel | 6617 | 624 | 797 |
| zincir_harita | 2643 | 261 | 317 |
| zincir_kritik | 5430 | 502 | 624 |

## Sızıntı kontrolü (hepsi 0 olmalı)

| kontrol | ortak | durum |
|---|---|---|
| cumle train∩val | 0 | ✅ |
| yer adı train∩val | 0 | ✅ |
| faz6 şablon train∩val | 0 | ✅ |
| cumle train∩test | 0 | ✅ |
| yer adı train∩test | 0 | ✅ |
| faz6 şablon train∩test | 0 | ✅ |
| cumle val∩test | 0 | ✅ |
| yer adı val∩test | 0 | ✅ |
| faz6 şablon val∩test | 0 | ✅ |
| el yazısı test ∩ train | 0 | ✅ |
| el yazısı test ∩ val | 0 | ✅ |
| el yazısı test ∩ test | 0 | ✅ |

## Faz 5 düzeltmeleri (satır sayısı)

| düzeltme | satır |
|---|---|
| normalize | 81 |
| buyuk_i | 40 |
| yonelme | 35 |
| kalk_cik | 17 |
| bekle_dur | 6 |

## Atılan örnekler (otomatik kontrol)

| neden | adet |
|---|---|
| faz6: tekrar | 6229 |
| faz6: sayi cumlede yok | 103 |
| faz6: elle yazilmis test setinde var | 96 |
| faz6: baska bolumde var | 70 |
| faz5: tekrar | 27 |
| faz6: ad cumlede yok | 23 |
| faz5: baska bolumde var | 6 |

## Yer adları (bölümler ayrık: test/val adları eğitimde hiç geçmez)

- **train** (332): abant gölü, abdi ipekçi parkı, agora ören yeri, ahlatlıbel, akköprü, alaaddin tepesi, alanya kalesi, altındağ, altınpark, amasra, amisos tepesi, anadolu medeniyetleri müzesi, anadoluhisarı, ankamall, ankara arena, ankara büyükşehir belediyesi, ankara emniyet müdürlüğü, ankara fen lisesi, ankara garı, ankara kalesi, ankara kent konseyi, ankara palas, ankara üniversitesi, ankara şehir hastanesi, antalya havalimanı, antrepo, anıtkabir, ar ge merkezi, arka bahçe, asansör, aselsan, aspendos, atakule, atatürk bulvarı, atatürk havalimanı, atatürk kültür merkezi, atatürk lisesi, atatürk parkı, atatürk stadyumu, ataşehir, atış poligonu, avanos, ayasofya, ayder yaylası, aşti, bahçeli, bakırköy meydanı, balgat, balçova, balıklıgöl, bandırma vapuru, baraj gölü, batıkent, bayraklı kuleleri, bayraklı şehir hastanesi, baz istasyonu, bağdat caddesi, bebek sahili, beyazıt meydanı, beylerbeyi sarayı, beytepe kampüsü, beşiktaş iskelesi, beşiktaş polis merkezi, bilkent, bisiklet yolu, bolu dağı, bornova, bostancı iskelesi, botanik parkı, bozcaada, boğaziçi köprüsü, boğaziçi üniversitesi, buca, bursa ulu camii, büyükada, caddebostan sahili, cebeci, cepa, cerrahpaşa hastanesi, cevahir avm, cumalıkızık, cumhuriyet okulu, demetevler, deniz feneri, depo binası, dere yatağı, deva eczanesi, değirmen, dikmen, dikmen vadisi, diyarbakır surları, düden şelalesi, dışkapı hastanesi, ege hastanesi, ege üniversitesi, elma bahçesi, elmadağ, eminönü, emirgan korusu, erciyes, erzurum kalesi, esenboğa havalimanı, esenboğa yolu, eskişehir yolu, etimesgut, etlik, etlik şehir hastanesi, etnografya müzesi, eymir gölü, eyüp sultan camii, eğitim sahası, fabrika, fatih parkı, fatih sultan mehmet köprüsü, fenerbahçe parkı, florya sahili, foça, futbol sahası, gazi hastanesi, gazi okulu, gazi ortaokulu, gazi üniversitesi, gaziosmanpaşa, gençlik parkı, gordion, gökçeada, göreme, göztepe hastanesi, göztepe parkı, gülhane parkı, gündoğdu meydanı, güvenlik kulübesi, güzelbahçe, hacettepe hastanesi, hacı bayram camii, hacıbayram, hamamönü, harikalar diyarı, harran, hasankeyf, hasanoğlan, haydarpaşa garı, heybeliada, hisar camii, hükümet konağı, inciraltı, iniş pisti, istanbul havalimanı, istiklal caddesi, istinye park, itü, izmir fen lisesi, izmit körfezi, kabataş erkek lisesi, kadifekale, kadıköy iskelesi, kale kapısı, kaleiçi, kanlıca, kantin, kapadokya, kapalıçarşı, karabük, kars kalesi, kartal hastanesi, kartal meydanı, karşıyaka iskelesi, karşıyaka çarşısı, kavşak benzin istasyonu, kaz dağları, kemeraltı, kent parkı, kentpark, kocaeli, kocatepe camii, kolej, konak meydanı, konak pier, konak polis merkezi, konferans salonu, kontrol kulesi, konya yolu, konyaaltı sahili, kordon, koza han, kozyatağı, kum ocağı, kumkapı, kurtboğazı barajı, kurtuluş parkı, kuzey kampüs, kuzguncuk, kuğulu park, köy okulu bahçesi, kültürpark, kütüphane, kınalıada, kız kulesi, kızkalesi, kızlarağası hanı, kızılay avm, kızılay eczanesi, kızılay karakolu, lara plajı, liman, mardin kalesi, marmara üniversitesi, marmaris limanı, maslak, mavişehir, maçka parkı, mecidiyeköy, melike hatun camii, meriç köprüsü, merkez eczanesi, merkez itfaiye istasyonu, merkez karakolu, mevlana bulvarı, millet bahçesi parkı, mimar sinan ortaokulu, miniatürk, moda sahili, mogan parkı, munzur vadisi, mühendislik fakültesi, mısır tarlası, mısır çarşısı, narlıdere, nemrut dağı, nişantaşı, numune hastanesi, nöbetçi kulübesi, odakule, olimpiyat stadyumu, organize sanayi bölgesi, ortaköy camii, otogar, otoyol benzinliği, palandöken, pamukkale, panora, pendik limanı, polatlı, pursaklar, radar istasyonu, rahmi koç müzesi, rektörlük, riva, rize kalesi, rumeli hisarı, rumelifeneri, rüzgar türbini, sabancı merkez camii, sabiha gökçen havalimanı, safranbolu, sahil benzinliği, sakarya caddesi, samanpazarı, sapanca gölü, sarıyer, sazova parkı, seferihisar, sera, sevgi parkı, seyhan barajı, sincan, sinop kalesi, siteler, soğuksu milli parkı, su deposu, su kulesi, söğütözü, süleymaniye camii, sıhhiye köprüsü, tandoğan, taş ocağı, tbmm, teleferik, tepecik hastanesi, topkapı sarayı, toplanma alanı, trafo merkezi, truva antik kenti, tunalı hilmi caddesi, tunus caddesi, tuz gölü, tuzla tersanesi, tuzluçayır, uludağ, ulus heykeli, ulus meydanı, urla iskelesi, uçhisar kalesi, validebağ korusu, van gölü, van kalesi, vodafone park, yaşamkent, yedigöller, yemekhane, yenikapı, yenimahalle, yht garı, yönetim binası, yürüyüş parkuru, yıldız marketi, yıldız parkı, zafer meydanı, zeugma müzesi, zeytinlik, zonguldak limanı, çankaya itfaiyesi, çankaya köşkü, çankaya polis merkezi, çay bahçesi, çayyolu, çifte minareli medrese, çiftlik evi, çubuk barajı, çukurambar, ölüdeniz, özgürlük parkı, ülker stadyumu, ümitköy, ürgüp, üsküdar meydanı, ıhlara vadisi, şehir hastanesi, şehir stadyumu, şifa eczanesi, şile feneri, şişli etfal hastanesi
- **val** (59): akdamar adası, akyaka, ana kapı, anadolu bulvarı, anadolu hisarı, ani harabeleri, arıtma tesisi, atatürk hastanesi, ayrancı, ağrı dağı, barış parkı, başakşehir şehir hastanesi, belediye binası, beypazarı, boztepe, cumhuriyet ilkokulu, cunda adası, dolmabahçe sarayı, esat, fethiye, galata kulesi, gaziantep kalesi, göksu parkı, gölcük, gölet, göztepe sahili, güvenpark, haliç köprüsü, ivedik, kapalı otopark, kaş, keçiören, kilyos, kurtuluş lisesi, kuğulu göl, kuşadası, kızılay meydanı, lodumlu, mamak, mesire alanı, mevlana müzesi, mogan gölü, nata vega, orman evi, ostim, pasaport iskelesi, piknik alanı, polonezköy, porsuk çayı, roketsan, seğmenler parkı, side, taksim meydanı, tepe noktası, test alanı, tren istasyonu, tıp fakültesi, çapa hastanesi, ılgaz dağı
- **test** (74): adnan menderes havalimanı, alaçatı, alsancak, ana hangar, ankapark, ankara hipodromu, armada, atatürk ilkokulu, atatürk orman çiftliği, ayvalık, bahçelievler, basmane garı, belgrad ormanı, bilkent şehir hastanesi, bodrum kalesi, bornova itfaiyesi, bostanlı, burgazada, cebeci stadyumu, datça, didim, efes antik kenti, emek, eryaman stadyumu, eğirdir gölü, forum bornova, galata köprüsü, galatasaray lisesi, göbeklitepe, gölbaşı, hava gözlem istasyonu, hayat eczanesi, helikopter pisti, hidiv kasrı, izmir ekonomi üniversitesi, kadıköy itfaiyesi, kampüs, karaköy, kavaklıdere, köy meydanı, köşe marketi, kızılcahamam, levent, lojistik deposu, maltepe, merkez camii, mta, odtü, odunpazarı, oran, otopark, perge, pierre loti tepesi, pist başı, saat kulesi, sanayi sitesi, selimiye camii, simülasyon merkezi, sirkeci garı, spor salonu, sultanahmet camii, sümela manastırı, taşköprü, termessos, tophane, uzungöl, yakıt deposu, yavuz selim okulu, yıldız teknik üniversitesi, zorlu center, çamlıca tepesi, çankaya belediyesi, çeşme kalesi, çırağan sarayı
