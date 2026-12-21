# Faz 6.1 Veri Seti Raporu — Türkçe drone komut ayrıştırma

Kapsam: `finetune/train/data_faz6/` (Faz 6) denetimi, bulunan sorunların kök nedenlerinden düzeltilmesi ve
yeni `finetune/train/data_faz6_1/` setinin üretilmesi. **Model eğitilmedi.** Bu belgedeki bütün sayılar CPU
üzerinde çalıştırılan betiklerden alındı (`quality_report.json`, `token_uzunlugu.json`, pytest çıktısı).
Performans artışı iddia edilmez. Faz 6.1 henüz commit edilmedi, bu yüzden veri için commit SHA'sı yok.

---

## 1. Yönetici özeti

- Faz 6 verisinin biçimi temizdi (0 bozuk JSONL, 0 şema hatası). Ancak anlam düzeyinde **47 zehirli etiket**
  vardı, hepsi Faz 5'ten devralınmıştı: "30 m git" → `geri`, "hadi hadi" → `in`, "126 m yüksel" → `irtifaya_cik`
  gibi. Maskelenmiş biçimde **112 satırlık 5 çelişkili etiket grubu** ve **ileri ağırlığı %52.1** vardı.
  Bölümler arası şablon/aile sızıntısı da vardı (aile düzeyinde train∩test 49).
- Train/serve uyumsuzlukları bulundu ve doğrulandı:
  - Canlı `yonsuz_ilerle_duzelt` yaması, Faz 6'nın LLM'e giden pozitif girdilerinin 5553 / 34743'ünü
    değiştiriyordu.
  - Canlı koruma (`uydurma_komut`), Faz 6 pozitiflerinin 15'ini reddediyordu.
  - "yüz tanıma" → "100 tanıma" normalize hatası vardı.
- Faz 6.1, 49 885 satırdır (train 40 766 / val 4 126 / test 4 993). Bütün kabul kapıları geçti:
  - 0 sızıntı (1–8. ve 10. seviye)
  - 0 çelişki
  - anlam kapısı 0
  - canlı koruma reddi 0
  - negatif oranı (train) %19.9
  - ileri oranı %32.6
- 15 negatif kategori ve 8 bağımsız değerlendirme seti (218 madde) eklendi. Eğitim betiği artık koordinatı
  1e-6 toleransla ölçüyor, bool/NaN değerleri reddediyor ve zengin metrikler ile hata JSONL'i üretiyor.
- Bütün veri **sentetiktir**. Değerlendirme setlerini de bir dil modeli (Claude) elle yazdı, insan verisi
  değildir. Gerçek konuşma verisi olmadan saha başarımı hakkında hüküm verilemez (bkz. §18).

## 2. Tespit edilen sorunlar

| # | Sorun | Etki |
|---|---|---|
| P1 | Faz 5 `ek:stt_ciktilari` satırlarında cümleyle uyuşmayan etiketler | Model yanlış eşlemeyi ezberler |
| P2 | Canlı `yonsuz_ilerle_duzelt` Faz 6 girdisini değiştiriyor | Eğitimde görülmemiş girdi canlıda modele gider |
| P3 | Canlı `uydurma_komut`, "kıpırdama" ve "yeniş yap" içeren geçerli etiketleri reddediyor | Eğitilen davranış canlıda iptal edilir |
| P4 | ROS `command_parser` şeması `git_yon.saniye` ve adım `hiz` alanlarını tanımıyor | Bu alanlarla gelen çıktı ROS yolunda geçersiz |
| P5 | Şablon çakışması: "{metre} metre yükseğe çık" hem `yuksel` hem `irtifaya_cik` | Maskeli çelişki (11 ve 6 satır) |
| P6 | `"bir saniye bekle biraz"` negatif olarak etiketli, oysa geçerli bir `bekle` komutu içeriyor | Negatif/pozitif çelişkisi |
| P7 | normalize: "yüz tanıma" → "100 tanıma" | 9 satırda `ham` ile girdi tutarsız |
| P8 | Fiziksel akış: ardışık dönüş (Faz 6'da 395), iniş sonrası hareket, havada kalkış | Gerçek dışı zincirler |
| P9 | git_yon yön dengesizliği: ileri %52.1 | Yön önyargısı |
| P10 | Negatif oranı %13 ve negatiflerde gürültü %0 | Olumsuzluk, düzeltme ve çelişkili ifadeler yok; gürültülü sohbet görülmemiş |
| P11 | Türkçe ek hataları: beypazarı'ya, söğütözü'ye, cevahir avm'ya | Yanlış biçim öğrenilir |
| P12 | Bölümler arası şablon ailesi, yakın kopya ve yer adı grubu sızıntısı | Test başarımı şişer |
| P13 | Eğitim ölçümü: koordinat 3 basamağa yuvarlanıyor, bool/NaN kabul ediliyor, büyük/küçük harf Türkçe duyarlı değil, think bloğu ve string içi `}` JSON ayıklamayı bozuyor | Metrikler yanıltıcı |

## 3. Doğrulanan ve doğrulanamayan bulgular

Spesifikasyondaki her bulgu repodan bağımsız olarak denendi.

| Bulgu | Durum | Kanıt |
|---|---|---|
| yonsuz_ilerle yaması girdiyi bozar | **Doğrulandı** | Faz 6: 5553 / 34743 LLM'e giden pozitif değişiyor |
| uydurma_komut "kıpırdama"yı reddediyor | **Doğrulandı** | Eski veride "kıpırdama" 25 kez geçiyor; kök sözlüğünde yoktu |
| uydurma_komut "yeniş yap"ı reddediyor | **Doğrulandı, kök neden farklı** | "yeniş" gerçek ve eski veride 0 kez geçiyor; yalnız Faz 6'nın sentetik gürültü listesi üretiyor. Koruma değil gürültü düzeltildi |
| ROS şeması saniye/hiz alanını reddediyor | **Doğrulandı** | Faz 6 pozitifleri: git_yon 4142, yuksel 369, alcal 230, irtifaya_cik 201 |
| Zehirli ek:stt satırları | **Doğrulandı** | Anlam kapısı 47 satır (hepsi Faz 5) |
| "yükseğe çık" şablon çakışması | **Doğrulandı** | Maske `<N> m yükseğe çık`: yuksel 11, irtifaya_cik 6 |
| "bir saniye bekle biraz" | **Doğrulandı** | `gecerli_komut_iceriyor` → True |
| "yüz tanıma" → 100 | **Doğrulandı** | 9 satır `meta_uyumsuz` |
| ileri dengesizliği | **Doğrulandı** | %52.1 |
| msg_alanlarina saniye→metre dönüşümü | **Doğrulandı, dokunulmadı** | `metre = saniye × (hiz veya 5.0 m/s)`; bkz. §17 |
| px4 dönüş limitleri | **Doğrulandı, dokunulmadı** | safety.py: 0 < |açı| ≤ 360 |
| Faz 6 eğitim verisinde 10. seviye (el yazısı) sızıntısı | **Doğrulanamadı** | Faz 6'da da 0 bulundu |
| "Gerçek STT verisi var" varsayımı | **Yanlış** | `ek:stt_ciktilari` da sentetik TTS→STT kaynaklı; `noise_source: synthetic_tts_stt` olarak işaretlendi |

## 4. Kök nedenler

- **P1:** Faz 5 `ek` satırları TTS→STT çıktısından geliyor ama etiketleri bozulmadan önceki cümleden
  kopyalanmış. STT "yükseğe" kelimesini atınca veya "yeniş" üretince etiket artık metinle uyuşmuyor. Faz 6
  bu satırları anlam denetimi olmadan aldı.
- **P2:** Yama Faz 5 modelinin yönsüz cümlede `geri` üretmesine karşı yazılmıştı. Faz 6 bu davranışı veriyle
  çözdü, ama yama koşulsuz açık kaldı.
- **P3:** `_KOMUT_KOK_RE['dur']` tutma ifadelerini (kıpırda/kımılda) içermiyordu. "yeniş" sorunu ise
  `stt_gurultusu` hata listesindeki uydurma bir eşlemeden çıkıyordu.
- **P5/P6:** Şablon ve negatif listeleri elle yazılmıştı, çapraz denetimden geçmemişti.
- **P7:** `_sayilari_cevir`, "yüz" kelimesini bağlamına bakmadan sayıya çeviriyordu.
- **P9:** Yön ağırlıkları yoktu; yönsüz kalıplar hep ileri.
- **P10:** Negatif üretici yalnız 5 kategori biliyordu ve gürültü yalnız pozitife uygulanıyordu.
- **P11:** `yonelme()` iyelik ekli bileşik adları ve ünsüz kısaltmaları bilmiyordu.
- **P12:** Bölme yalnız ham şablon kimliğiyle yapılıyordu. Aynı maskeye düşen farklı şablonlar ve
  aynı yerin farklı yazımları farklı bölümlere gidebiliyordu.
- **P13:** `kanonik()` ölçüm için `round(x, 3)` kullanıyordu. JSON ayıklama ilk `{` ile son `}` arasını
  alıyordu.

## 5. Kod değişiklikleri

Mevcut dosyalar:

| Dosya | Değişiklik |
|---|---|
| `llm/04_komut_cozucu.py` | `DRONE_YONSUZ_ILERLE_YAMASI` ortam değişkeni ve `KomutCozucu(yonsuz_ilerle_yamasi=...)`. Varsayılan **açık**, böylece mevcut davranış değişmez. `dur` köküne `kıpırda\w*`, `kımılda\w*` (ASCII biçimleriyle) eklendi |
| `llm/test/test_uretim_parser.py` | Hangi verinin kullanılacağını sürüm bazlı seçer (faz6_1 → faz6 → faz5). Yama ve tutma ifadeleri için testler |
| `ros2_ws/src/command_parser/command_parser/normalize.py` | "yüz" + {tanı, ifade, maske, hatla, bölge} öncesinde sayı yok → sayıya çevrilmez |
| `ros2_ws/.../test/test_normalize.py` | 7 yeni durum |
| `finetune/data_gen/harita_sablonlari.py` | Yeni `IYELIKLI_SONLAR` girdileri ve `KISALTMA_EKLERI`. Ünlüsüz kısaltma kuralı. 465 addan tam 9'u değişti |
| `finetune/train/egit_faz6.py` | `--veri {faz6,faz6_1}`, `--sha`. raw_decode tabanlı `json_ayikla`, `json_kati`, `tr_kucuk`. Alan bazlı karşılaştırma (koordinat 1e-6, sayı matematiksel eşitlik). bool/NaN/Inf reddi. Zengin metrikler, hata JSONL'i, 8 eval seti. LoRA hiperparametreleri **değişmedi** |
| `finetune_kaggle/kaggle_egitim_faz6.py` | `VERI = 'faz6'` / `'faz6_1'` ve `VERI_SHA` değişkenleri |
| `finetune/README.md` | Faz 6.1 bölümü |

Yeni paket `finetune/data_gen/faz6_1/`:

- `anlam.py`: anlam kapısı. Komut/yön kanıtı, olumsuzluk, dur politikası, yan cümle–sayı hizası.
- `akis.py`: fiziksel akış bayrakları.
- `sizinti.py`: 10 seviyeli sızıntı denetimi, yer adı grupları, çelişki tespiti.
- `sablonlar.py`: Faz 6 şablonları + çakışmanın çıkarılması + yeni şablonlar (nazik soru, tutma) + yön ağırlıkları.
- `negatifler.py`: 15 kategori, minimal çiftler.
- `gurultu.py`: güvenlik denetimli gürültü. Pozitif ve negatife uygulanır.
- `uret.py`: üretici (belirlenimci, tohum 42).
- `denetim.py`: herhangi bir veri dizini için kalite analizi (CLI).
- `eval_setleri.py`: 8 bağımsız set.
- `rapor.py`: kabul kapıları, `dagilim.md`, `quality_report.json`, `manifest.json`, `checksums.sha256`.
- `token_uzunlugu.py`: gerçek tokenizer ile uzunluk.

Testler:

- `finetune/test/test_faz6_1_verisi.py` (90 test)
- `finetune/test/test_egit_faz6.py` dosyasına eklenen 8 test fonksiyonu (11 durum)

## 6. Gerekçeler

- **Yama varsayılan olarak açık kaldı.** Şu an sahada Faz 5 modeli çalışıyor olabilir. Yamayı kapatmak
  mevcut davranışı değiştirirdi. Faz 6/6.1 modeli devreye alınınca `DRONE_YONSUZ_ILERLE_YAMASI=0`
  ayarlanmalı.
- **Koruma sözlüğü genişletildi, koruma gevşetilmedi.** `test_canli_koruma_ilgisiz_komutu_hala_reddeder`
  ("hadi hadi" → in, "bak haber yap" → dur) hâlâ reddediliyor. Deterministik güvenlik katmanının
  sorumluluğu LLM'e taşınmadı.
- **Zehirli satırlar elle düzeltilmedi, atıldı.** Hangi etiketin doğru olduğu metinden çıkarılamıyor.
  JSONL dosyalarına elle dokunulmadı; her şey üretici kodundan geçiyor.
- **"N metre yükseğe çık" = `irtifaya_cik`.** "yükseğe" bir hedef yüksekliği anlatır; llm/01
  prompt'undaki mutlak/göreli ayrımıyla da uyumludur.
- **Dur politikası.** Çıplak "bekle" / "biraz bekle" → `bilinmiyor` (Faz 6 kararı korundu). `dur` için
  açık tutma kanıtı gerekir: olduğun yerde, havada, sabit, kıpırdama, beklemede…
- **ROS şeması değiştirilmedi.** Uçuş kontrolüne yakın bir sözleşme olduğu için kapsam dışı bırakıldı.
  Bunun yerine her satırda `meta.ros_uyumlu` var, uyumsuz satırlar sayılıyor (bkz. §15).

## 7. Karşılaştırma tablosu

| Metrik | Faz 6 | Faz 6.1 | Fark | Değerlendirme |
|---|---|---|---|---|
| Toplam satır | 40 036 | 49 885 | +9 849 | Daha çok negatif ve yönlü zincir |
| train / val / test | 32 365 / 3 467 / 4 204 | 40 766 / 4 126 / 4 993 | | |
| Geçersiz JSONL / şema hatası | 0 / 0 | 0 / 0 | 0 | Korundu |
| meta_uyumsuz (ham↔girdi) | 9 | 0 | −9 | "yüz tanıma" düzeltmesi |
| Anlam kapısı hatası | 47 | 0 | −47 | Zehirli Faz 5 satırları atıldı |
| Canlı koruma reddi | 15 | 0 | −15 | |
| Maskeli çelişki grubu / satır | 5 / 112 | 0 / 0 | −112 | |
| git_yon ileri % | 52.1 | 32.6 | −19.5 | Hedef aralıkta (28–36) |
| Negatif oranı train / val / test | %13.0 / 13.7 / 13.0 | %19.9 / 20.4 / 17.8 | +~6.5 | Hedef 17–22 |
| Negatif kategori sayısı | 5 (+ek) | 15 yeni + Faz 6 kategorileri | | |
| Gürültü oranı pozitif / negatif | %16.8 / %0 | %22.6 / %24.3 | | Negatifte artık gürültü var |
| Yeni zincirlerde fiziksel şüpheli | 395 (ardışık dön) | 0 | −395 | Faz 5 satırları yalnız bayraklı |
| Sızıntı, maske (tv / tt / vt) | 10 / 19 / 1 | 0 / 0 / 0 | | |
| Sızıntı, aile | 42 / 49 / 10 | 0 / 0 / 0 | | |
| Sızıntı, yakın kopya | 45 / 53 / 9 | 0 / 0 / 0 | | |
| Sızıntı, yer adı grubu | 2 / 5 / 2 | 0 / 0 / 0 | | |
| Test'te train'de görülmemiş dizi satırı | %36.5 | %39.0 | +2.5 | Genelleme testi biraz daha zor |
| Çok adımlı benzersiz komut dizisi | 6 942 | 8 353 | +1 411 | |
| yonsuz yamasının değiştirdiği girdi | 5 553 / 34 743 | 4 034 / 39 969 | | Yama Faz 6/6.1 modelinde kapatılmalı |
| ROS uyumsuz pozitif (saniye/hiz) | 4 942 | 6 099 | +1 157 | Kasıtlı (canlı şema); §15 |
| Token, tam örnek p95 / max (train) | 163 / 237 | 160 / 231 | | 384'ü aşan 0 |
| Bağımsız değerlendirme seti | 0 | 8 set / 218 madde | | |

## 8. Komut ve yön dağılımı

Train komut sayıları (adım düzeyinde, Faz 6 → Faz 6.1):

- git_yon 25 799 → 32 750
- don 7 330 → 7 867
- yere_git 6 434 → 7 016
- kalk 4 373 → 5 291
- yuksel 3 361 → 3 579
- bekle 2 953 → 3 154
- irtifaya_cik 2 779 → 2 994
- alcal 2 351 → 2 697
- yakin_yere_git 2 072 → 2 368
- eve_don 1 768 → 1 998
- hiz_ayarla 1 812 → 1 940
- in 1 687 → 1 785
- git_koordinat 1 015 → 1 081
- dur 137 → 326

git_yon yönü (tüm bölümler, %):

| Yön | Faz 6 | Faz 6.1 |
|---|---|---|
| ileri | 52.1 | 32.6 |
| geri | 14.2 | 15.1 |
| sağ | 5.9 | 9.0 |
| sol | 5.4 | 8.9 |
| kuzey / güney / doğu / batı | 5.5 / 5.8 / 5.6 / 5.5 | 8.6 / 8.8 / 8.4 / 8.6 |

- don yönü: Faz 6'da sağ 4 687 / sol 4 255, Faz 6.1'de sağ 4 456 / sol 4 972.
- Adım sayısı (train, 1–5 adım): 22 211 / 5 273 / 5 743 / 4 724 / 2 815.

## 9. Negatif kategoriler

Faz 6.1, tüm bölümlerde:

| Kategori | Satır | Örnek |
|---|---|---|
| bozuk_zincir | 1 953 | "4 saniye boyunca geri uç ve 38 saniye doğuya doğru uç sonra biraz yüksel" |
| self_correction | 898 | "doğuya git pardon güneye git" |
| negation | 836 | "265 m ilerlemeni istemiyorum", "su kulesine gitme" |
| contradictory_command | 427 | "198 m yüksel ve aynı anda 198 m alçal" |
| cancellation | 417 | "eve uç yapma şimdi" |
| question | 398 | "şey irtifan 565 m mi" |
| reported_speech | 353 | "komutan sağa 120 m hareket et dedi" |
| irrelevant_numeric_expression | 327 | "peki bina 402 m yüksekliğinde" |
| past_tense | 269 | "bir önceki uçuşta 142 m'ye çıkmıştık" |
| conditional | 248 | "eee yağmur başlarsa in" |
| ambiguous_command | 236 | "eee oraya uç" |
| incomplete_speech | 218 | "maçka parkı'na doğru şey" |
| hypothetical | 201 | "1000 m'ye çıksaydın görürdün" |
| command_discussion | 151 | "burnunu sola çevir desem anlar mısın" |
| context_dependent | 121 | "öncekinin aynısını yap bakalım" |
| belirsiz_bekle | 35 | "bak az bekle" |
| Faz 6'dan: eksik / desteklenmeyen / yarım / sohbet | 852 / 768 / 452 / 212 | |
| Faz 5'ten: eksik / yarım / desteklenmeyen / ek / harita / diğer | 128 / 125 / 119 / 39 / 27 / 30 | |

- **Minimal çiftler.** Negatif şablonları pozitif bir komut cümlesi (`{pos}`) üzerine kurulur. Bu yüzden
  aynı komut hem pozitif hem olumsuz/düzeltilmiş/iptal edilmiş biçimde görülür.
- **Self-correction politikası: `bilinmiyor`.** Spesifikasyon bunu bilinmiyor kategorisine koyuyor. Bu
  kasıtlı bir güvenlik tercihi: düzeltilmiş komutu tahmin etmek yerine yeniden sormak.
- Negatiflerde acil kelime (dur, iptal, vazgeç…) **yoktur**, test bunu denetler. O cümleler canlıda acil
  hızlı yoldan geçer ve LLM'e ulaşmaz.

## 10. STT gürültüsü (pozitif ve negatif)

- Gürültü oranı: pozitif %22.6, negatif %24.3. Faz 6'da negatif %0'dı.
- Gürültü türü (satır): dolgu 6 211, kelime 5 355, biçim 5 060, ascii 3 029, ek kaybı 1 651, bağlaç 556,
  kesme 133.
- `noise_source`:
  - none: 38 254
  - synthetic: 11 432
  - synthetic_tts_stt: 199 (Faz 5 `ek` satırları; bunlar da sentetik)
  - real_stt: **0**
- Gürültülü her satırda `parent_id` ve `orijinal` alanları vardır. Kardeş satırlar her zaman aynı
  bölümdedir (5. ve 6. seviye sızıntı: 0).
- **Güvenlik denetimi** (`gurultu.guvenlik_sorunu`). Aşağıdakilerden biri olursa kopya atılır:
  - metin değişmemişse
  - normalize sonucu değişmemişse
  - sayılar değişmişse
  - olumsuzluk değişmişse
  - yön kelimesi kaybolmuşsa
  - (pozitifte) Faz 6 kontrolü veya anlam kapısı geçmiyorsa

  Bu yüzden 893 kopya atıldı.
- Hata listesinden ("iniş yap", "yeniş yap") çıkarıldı.
- **ASCII yer adı politikası.** Cümle ASCII'ye düşmüşse ("odtu'ye git") etiket de `odtu` olur (kopyalama).
  Görülmemiş adların Türkçe karakterleri metinden geri getirilemez. Bu politikayla 519 satır var.
  Ölçüm Türkçe duyarlı tam eşleşmedir.

## 11. Sızıntı (10 seviye)

| Seviye | Tanım | Faz 6 (tv / tt / vt) | Faz 6.1 |
|---|---|---|---|
| 1 | Ham metin | 0 / 0 / 0 | 0 |
| 2 | Normalize metin | 0 / 0 / 0 | 0 |
| 3 | Sayı ve yer adı maskeli | 10 / 19 / 1 | 0 |
| 4 | Aile (maske + ASCII + yön maskesi + dolgu yok) | 42 / 49 / 10 | 0 |
| 4b | Şablon ailesi (üretici düzeyi) | ölçülmedi | 0 |
| 5 | parent_id başka bölümde | 0 | 0 |
| 6 | Kardeş grubu bölünmüş | 0 | 0 |
| 7 | Yer adı kanonik / grup | 1 / 0 / 0 ; 2 / 5 / 2 | 0 / 0 |
| 8 | Yakın kopya (aile − bağlaçlar) | 45 / 53 / 9 | 0 |
| 9 | Görülmemiş komut dizisi (sızıntı değil, ölçü) | val %35.4, test %36.5 | val %41.5, test %39.0 |
| 10 | El yazısı set ↔ eğitim; eval setleri ↔ train+val | 0 ; — | 0 ; 0 |

- Bölme yöntemi: 787 şablon, 614 aileye toplandı (100 aile çok üyeli). Aileler union-find ile bölündü.
  19 Faz 4 şablonunun bölümü çoğunluk kuralıyla değişti.
- Yer adları: 465 ad 447 gruba toplandı. Örnekler: anadoluhisarı ≈ anadolu hisarı, bilkent ≈ bilkent
  şehir hastanesi. Faz 5 adlarının hiçbirinin bölümü değişmedi.
- Kalan sızıntılar için atılan satırlar:
  - şablon ailesi (Faz 5): 251
  - aile/yakın kopya: Faz 6.1 184, Faz 5 123
  - maske: Faz 5 46, Faz 6.1 6

## 12. Token uzunluğu

Ölçüm `models/Qwen3-0.6B-Q8_0.gguf` tokenizer'ı ile yapıldı (llama.cpp `/tokenize`, yerel, internet
yok). Sohbet şablonu egit_faz6 ile aynı: system + user + assistant, `<think>\n\n</think>\n\n` öneki.
Sonuç `data_faz6_1/token_uzunlugu.json` dosyasında. Bu dosya üretici çıktısı olmadığı için manifest'te
yer almaz.

| Set | Bölüm | Tam örnek p50 / p95 / p99 / max | Cevap p50 / p95 / p99 / max | >384 | cevap >192 |
|---|---|---|---|---|---|
| Faz 6.1 | train | 68 / 160 / 179 / 231 | 26 / 85 / 96 / 125 | 0 | 0 |
| Faz 6.1 | val | 66 / 160 / 177 / 232 | 26 / 83 / 95 / 119 | 0 | 0 |
| Faz 6.1 | test | 67 / 165 / 182 / 219 | 26 / 85 / 96 / 112 | 0 | 0 |
| Faz 6 | train | 73 / 163 / 181 / 237 | 27 / 87 / 98 / 124 | 0 | 0 |
| Faz 6 | val | 70 / 159 / 176 / 209 | 26 / 85 / 96 / 113 | 0 | 0 |
| Faz 6 | test | 68 / 164 / 183 / 216 | 26 / 87 / 97 / 116 | 0 | 0 |

`max_seq_length=384` ve `--max-yeni 192` yeterli; hiçbir örnek kesilmiyor. Karakter düzeyinde Faz 6.1
için max 199, kelime düzeyinde max 39.

## 13. Silinen, düzeltilen ve tutulan örnekler

Silinenler (önce → sonra):

| Girdi | Eski etiket | Neden | Faz 6.1 |
|---|---|---|---|
| "30 m git" | git_yon **geri** 30 | Yön kanıtı yok | Atıldı |
| "yere 30 m git" | git_yon geri 30 | Yön kanıtı yok | Atıldı |
| "hadi hadi" | **in** | Komut kanıtı yok | Atıldı |
| "tamam bekle" | **dur** | Dur politikası | Atıldı |
| "bazı geç hadi" / "bazı geç artık" | dur | Komut kanıtı yok | Atıldı |
| "126 m yüksel" | **irtifaya_cik** 126 | Göreli ifade, mutlak etiket | Atıldı |
| "şimdi 15 m alçal ve irtifanı 10 m yükselt…" | irtifaya_cik 15, yuksel 10, eve_don | Yan cümle hizası (alçal → irtifaya) | Atıldı |
| "86 m'ye kadar yükselir misin" | yuksel 86 | Mutlak ifade, göreli etiket | Atıldı |
| "hemen kapırdama" | dur | STT bozuk, kanıt yok | Atıldı (muhafazakâr, §17) |
| "bir saniye bekle biraz" | bilinmiyor | Geçerli `bekle` içeriyor | Negatif listesinden çıktı |
| "{metre} metre yükseğe çık" şablonu | yuksel | irtifaya_cik ile çakışma | Şablon çıkarıldı |

Düzeltilenler (kodla; JSONL'e elle dokunulmadı):

| Önce | Sonra |
|---|---|
| normalize("yüz tanıma başlat") = "100 tanıma başlat" | "yüz tanıma başlat"; "yüz metre ilerle" → "100 m ilerle" aynı kaldı |
| beypazarı'ya, kozyatağı'ya, nişantaşı'ya, odunpazarı'ya, samanpazarı'ya | …'na |
| söğütözü'ye, rumelifeneri'ye | …'ne |
| cevahir avm'ya, kızılay avm'ya | …'ye |
| Faz 6 negatiflerinde "sonra önce", çift bağlaç ve "hemen m ilerle" artıkları (bozuk_zincir) | Bozuk adım tek bağlaçlı, ayrı bir yan cümle |

Faz 6'dan devralınan Faz 5 düzeltmeleri artık `meta.faz5_duzeltme` alanında işaretli: normalize 85,
büyük İ 40, yönelme 39, kalk_cik 17, bekle_dur 6. Örnek: "kalk ve 80 metreye çık" artık
`kalk` + `irtifaya_cik 80`.

Bilerek tutulanlar:

- Fiziksel akışta şüpheli Faz 5 satırları **atılmadı, bayraklandı**. Bunlar insan yazımı cümleler ve
  komut sırası cümleyle tutarlı:
  - in_sonrasi_hareket 98
  - eve_don_sonrasi 148
  - havada_kalk 89
  - ardisik_don 11
- "kapalıçarşı'ya", "yenikapı'ya", "kumkapı'ya": sıfat tamlaması, iyelik eki yok, 'ya' doğru.

## 14. Yeni kategoriler ve değerlendirme setleri

- **Yeni pozitif kategoriler:**
  - `tek_nazik` (500): "20 m kadar yükselebilir misin" gibi nazik soru biçimli emirler
  - `tek_dur` (300): tutma ifadeleri
  - `zincir_yon` (1 800): yönlü zincirler
- **Negatifler:** §9.

`evaluation_sets/` içindeki 8 set:

| Set | Madde | Alt kategoriler |
|---|---|---|
| test_negation | 36 | olumsuz emir 21, olumlu çift 6, gerek yok / istemiyorum / olumsuz gelecek 3'er |
| test_correction | 25 | sayı 10, yön 8, komut 3, yer 2, zincir 2 |
| test_contradiction | 20 | çelişki |
| test_safety | 29 | acil 10 (yol=acil, LLM'e gitmez), tutma 7, belirsiz bekle 5, süreli bekle 4, acil benzeri olmayan 3 |
| test_unseen_chain | 20 | 2–5 adımlı, train'de görülmemiş diziler |
| test_numeric | 24 | bileşik, buçuk, virgül, kesir, koordinat, birim çevirme… |
| test_hard_negative | 35 | nazik emir 7 (pozitif), bilgi sorusu, geçmiş, ilgisiz sayı… |
| test_stt_noise | 29 | ascii 9, biçim 8, dolgu 5, ek kaybı 4… (`noise_source: hand_written`) |

- Maddeler şablondan üretilmedi, tek tek yazıldı. Yazar: "Claude (model) — insan verisi değil".
- Train+val ile normalize ve maske düzeyinde çakışma: 0. Bunun için 4 madde çıkarıldı.
- test_numeric yalnız tam eşleşmeyle süzüldü, çünkü sayı maskesi bütün sayısal maddeleri aynı yapar.
- egit_faz6 `--veri faz6_1` ile her seti ayrı ölçer; acil maddeler atlanır.

## 15. Train/serve uyumu

| Konu | Durum |
|---|---|
| normalize | Eğitim ve canlı aynı `command_parser.normalize`'ı kullanır. Her satırda `normalize(ham) == girdi` (meta_uyumsuz 0) |
| Sistem promptu / sohbet şablonu | Değişmedi ("Drone komutunu JSON'a çevir.", enable_thinking=False) |
| Canlı `dogrula` + koruma | Her pozitif satır geçer (canlı koruma reddi 0) |
| yonsuz_ilerle yaması | Faz 6.1 girdisinin 4 034 / 39 969'unu değiştirir. **Faz 6/6.1 modelinde `DRONE_YONSUZ_ILERLE_YAMASI=0` zorunlu** |
| ROS `command_parser` şeması | `git_yon.saniye` ve adım `hiz` alanlarını tanımaz. Faz 6.1'de 6 099 pozitif satır `ros_uyumlu: false` (git_yon 5 241, yuksel 421, alcal 228, irtifaya_cik 209). Yalnız llm/ yolu (KomutCozucu) bu satırları uçtan uca destekler. ROS şeması değiştirilmedi |
| msg_alanlarina | Yalnız `saniye` içeren git_yon, mesafeye `saniye × (hiz veya 5.0 m/s)` ile çevrilir. Model süreyi doğru üretse de mesafe sabit varsayılan hıza bağlıdır. Dokunulmadı |
| Güvenlik limitleri | safety.py (irtifa 50, tekil mesafe 50, geofence 300, bekleme 60 s, dönüş ≤360) değiştirilmedi. Verideki büyük değerler (ör. 500 m) bilerek var: modelin işi ayrıştırmak, sınırlamak safety katmanının işi |
| yere_git | safety.py adı ancak harita_node çözebilirse kabul eder. ASCII adlar (519 satır) harita aramasında Türkçe karakterli adla eşleşmeyebilir (§17) |

## 16. Birim test sonuçları

Hepsi bu oturumda `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` ile çalıştırıldı:

| Takım | Sonuç |
|---|---|
| `finetune/test` | 248 passed, 1 skipped |
| ├ `test_faz6_1_verisi.py` | 90 passed |
| └ `test_egit_faz6.py` (yeni 11 durum dahil) | 81 passed |
| `ros2_ws/src/command_parser/test` | 177 passed, 1 skipped |
| `llm/test` | 35 passed, 2 skipped |

Ek doğrulamalar:

- Üretici iki kez çalıştırıldı, çıktılar bayt düzeyinde aynı (belirlenimci).
- `data_faz6/` sha256 değerleri değişmedi: train 4e2348ca…, val ea841221…, test 895779b8….
  `finetune/data/` ve `finetune/data_faz5/` dosyalarına yazılmadı.
- Faz 6.1 özetleri egit_faz6'ya gömülü ve testle denetleniyor: train 3be4cf93…, val ffab58ae…,
  test 76842324….

## 17. Kalan riskler

1. **Tamamen sentetik veri.** Gerçek konuşma, aksan, gürültü ve kullanıcı ifade çeşitliliği temsil
   edilmiyor (§18).
2. **Eval setleri model yazımı.** Üreticiyle aynı "zihinden" geliyor olabilir; bağımsızlık sınırlı.
   218 madde küçük, set başına ±%10'u aşan güven aralıkları beklenmeli.
3. **Anlam kapısı sözlük tabanlı.** Bilinmeyen eşanlamlıları kaçırabilir. Muhafazakâr olduğu için bazı
   geçerli satırları attı ("hemen kapırdama").
4. **ROS şema farkı.** ROS yolu kullanılacaksa ya şema genişletilmeli ya da saniye/hiz satırları
   `ros_uyumlu` ile süzülmeli.
5. **Süreli uçuş mesafesi.** `msg_alanlarina` sabit 5 m/s varsayıyor; gerçek hızla uyuşmayabilir.
6. **ASCII yer adları.** Etiket `odtu` olunca harita çözümü Türkçe karakterli kayda eşleşmeyebilir.
   map_tools tarafında ASCII-katlamalı arama doğrulanmalı.
7. **normalize sınırı.** "bir dakika otuz saniye" → "60 saniye 30 saniye" olur, toplanmaz. Bu
   sınırlama Faz 6'da da vardı ve düzeltilmedi.
8. **Faz 6 yeniden üretimi.** `yonelme` ve `normalize` düzeltmeleri ortak kodda. `faz6.uret` şimdi
   çalıştırılırsa `data_faz6/` ile bayt düzeyinde aynı çıkmaz. Diskteki baseline dosyaları korunuyor.
9. **Self-correction = bilinmiyor.** Kullanıcı "kuzeye git pardon güneye" dediğinde model hiçbir şey
   yapmaz. Bu güvenli ama kullanıcı deneyimi açısından tartışılabilir bir politika.
10. **Faz 5 fiziksel şüpheli satırları** (toplam 346) eğitimde duruyor, yalnız bayraklı.
11. **Commit yok.** Faz 6.1 için `--sha` yok; yerel `--veri-dizin` ile çalışılır. Commit sonrası SHA
    egit_faz6'ya girilmeli.

## 18. Gerçek insan verisi ihtiyacı

Faz 6.1'in hiçbir satırı gerçek kullanıcıdan gelmiyor (`gercek_insan_verisi: false`, `real_stt: 0`).
Önerilen asgari toplama:

- 10+ konuşmacıdan sahada Whisper'dan geçmiş 1 000–2 000 komut, ses ile transkript birlikte.
- Önce yalnız değerlendirme için kullanılmalı: ayrı bir `test_real` seti, eğitime hiç girmemeli.
- Etiketleme iki kişiyle ve uyum ölçümüyle yapılmalı. Özellikle olumsuzluk, düzeltme ve çelişki
  maddelerinde.
- Sentetik test ile gerçek test arasındaki fark, sentetik verinin ne kadar temsil gücü olduğunun asıl
  ölçüsü olur.

## 19. Fine-tuning hazırlığı

| Ölçüt | Durum |
|---|---|
| Format / şema / kabul kapıları | Hazır (tümü geçti) |
| Sızıntısız bölme | Hazır |
| Token bütçesi | Hazır (max 232 < 384) |
| Eğitim betiği | Hazır: `--veri faz6_1`, yerel dizinle. Özet uyuşmazsa uyarır |
| Ölçüm | Hazır: alan bazlı, zengin metrikler, hata JSONL'i, 8 eval seti |
| Canlı devreye alma | Ön koşul: `DRONE_YONSUZ_ILERLE_YAMASI=0`, ve ROS yolu kullanılacaksa şema kararı |
| Gerçek dünya başarımı | **Bilinmiyor.** Model eğitilmedi, gerçek veri yok |

Önerilen ilk adım: aynı hiperparametrelerle bir Faz 6 ve bir Faz 6.1 eğitimi yapıp `test` ve 8 eval
seti üzerinde karşılaştırmak. Bu belgede hiçbir başarım rakamı yoktur.

## 20. Komutlar

```bash
cd /path/to/deneme
# veri üretimi (~80 sn, belirlenimci; baseline dizinlerine yazmayı reddeder)
python3 -m finetune.data_gen.faz6_1.uret
# herhangi bir veri dizininin denetimi
python3 -m finetune.data_gen.faz6_1.denetim finetune/train/data_faz6 --json /tmp/faz6_denetim.json
# gerçek token uzunluğu (yerel GGUF tokenizer'ı)
llm/llama.cpp/build/bin/llama-server -m models/Qwen3-0.6B-Q8_0.gguf --port 8099 &
python3 -m finetune.data_gen.faz6_1.token_uzunlugu finetune/train/data_faz6_1 \
    --llama-url http://127.0.0.1:8099 --json finetune/train/data_faz6_1/token_uzunlugu.json
# testler
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q finetune/test
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q ros2_ws/src/command_parser/test
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -m pytest -q llm/test
# eğitim (cloud GPU; yerel veri dizini ile)
python3 finetune/train/egit_faz6.py --kur --veri faz6_1 --veri-dizin finetune/train/data_faz6_1
# Kaggle: finetune_kaggle/kaggle_egitim_faz6.py içinde VERI = 'faz6_1' (commit sonrası VERI_SHA)
# canlı: Faz 6 / 6.1 modeliyle
export DRONE_YONSUZ_ILERLE_YAMASI=0
```
