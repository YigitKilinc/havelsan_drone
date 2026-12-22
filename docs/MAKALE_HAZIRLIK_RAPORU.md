# Makale Hazırlık Raporu

Tarih: 22.12.2026 · Dal: `harita-mobil` (son commit `4c631a6` + commit edilmemiş Faz 6/6.1 değişiklikleri)

**Ölçüt:** Hakemli dergi değil, "ne yaptık, nasıl çalışıyor, ne kadar iyi" anlatan teknik/tanıtıcı makale. Yenilik ve istatistiksel titizlik aranmadı. Aranan tek şey: yazılan her cümlenin doğru ve gösterilebilir olması.

**Yöntem:** Belgeler, kod, sonuç dosyaları ve loglar okundu; beş şekil açılıp incelendi; veri seti sayıları ve sızıntı kontrolleri yeniden hesaplandı. Model çalıştırılmadı, test takımı koşulmadı.

---

## 1. Hüküm: EKSİKLERLE HAZIR

> **22 Aralık güncellemesi:** Aktif modelin ilk ölçümü (Bölüm 7) ve temiz bir simülasyon kaydı artık var. Yön, birim ve derece denetimi
> eklendi (`llm/koruma.py`). Aşağıdaki metin güncellemeden önce yazıldı; değişen satırlar "güncellendi" diye işaretli.
> Kalan şart işler: eski setlerin yeni kodla ölçülmesi (Ş1), şekiller (Ş2), ifadeler (Ş4), commit (Ş5).

Anlatılacak iş yeterli ve gerçek: çalışan bir zincir, belgelenmiş bir model geliştirme süreci, güvenlik katmanı ve mobil uygulama var. Mimari, veri ve güvenlik bölümleri bugün yazılmaya başlanabilir.

**Sonuçlar bölümü henüz yazılamaz.** Sistemde Faz 6.1 modeli çalışıyor, ama repodaki bütün başarı sayıları ve beş şekil Faz 4 ya da Faz 5'e ait. Faz 6.1 için repoda tek bir doğruluk ölçümü yok.

| Bölüm | Durum | Gerekçe |
|---|---|---|
| Problem ve amaç | Hazır | Net: Türkçe, yerel çalışan, güvenlik denetimli komut çözme |
| Mimari | Hazır, belge düzeltmesiyle | Kod tutarlı; README'ler eski (bkz. 2.4) |
| Veri | Hazır | Faz 6.1 raporu ayrıntılı ve dürüst; satır sayıları doğrulandı |
| Model | Eksik | Aktif modelin ölçümü ve eğitim kaydı repoda yok |
| Güvenlik | Hazır, dikkatli ifadeyle | `safety.py` sağlam; LLM çıktı denetiminde yön/derece açığı var (bkz. 2.3) |
| Mobil / web telsiz | Hazır | Kod, testler ve 21 Aralık canlı oturum kaydı var |
| Harita | Kısmen | Varsayılan kapalı; "yer adı söyle, git" akışının tamamlandığını gösteren kayıt bulunamadı |
| Simülasyon | Kısmen | Komutlar SITL'de yürütülmüş; makaleye konacak temiz bir uçuş kaydı yok |
| Sonuçlar | Hazır değil | Sayılar eski modele ait |
| Sınırlar | Hazır | Bilinen sınırlar belgelerde açıkça yazılı |

---

## 2. İddia–kanıt durumu

### 2.1 Ana tablo

| # | İddia | Kanıt | Durum |
|---|---|---|---|
| 1 | Zincir: normalize → acil → hızlı yol → yer rehberi → önbellek → LLM → JSON | `llm/04_komut_cozucu.py` (`KomutCozucu.coz`) | **Kanıtlı** |
| 2 | Komutlar PX4 SITL + Gazebo'da yürütülüyor | `logs/executor.log` (21 Aralık: kalkış, ileri/yan hareket, yükselme, dönüş, 2 adımlı görev) | **Kanıtlı** |
| 3 | Aktif model Faz 6.1 | `models/Qwen3-0.6B_FT.Q8_0.gguf` SHA-256 `5264ae58…` = `~/Downloads/drone-qwen3-0.6b-faz6_1.Q8_0.gguf` | **Kanıtlı** (dosya kimliği). Eğitim kaydı repoda yok |
| 4 | Aktif modelin doğruluğu | Kör test 167/196, `llm/test_ajani/kor_test/sonuclar/ozet.json` | **Kanıtlı** (güncellendi); yazılı, yapay zekâ yazımı set için |
| 5 | İnce ayarlı 0.6B, hazır 1.7B'yi geçti (sentetik 791: %93,6'ya karşı %69,0; ikisi de Q4) ve ~3,3 kat hızlı (684 / 2289 ms) | `finetune/eval/sonuclar.md` | **Kanıtlı, yalnız Faz 4 için** |
| 6 | Yanlış kabul %60,4 → %0 | Aynı dosya, sentetik set | **Kısmen.** Faz 4 modeli, sentetik negatifler. Faz 5 zor negatiflerin 6/10'unda yanıldı (Şekil 4B) |
| 7 | Uçtan uca sesle %78,5 → %86,6 (321 klip) | `finetune/eval/sonuclar.md` | **Kanıtlı, yalnız Faz 4 ve tek TTS sesi için** |
| 8 | Normalizasyon katkısı +41,1 puan | Şekil 2; ham veri repoda değil | **Kısmen.** Faz 5; repodan yeniden üretilemiyor |
| 9 | Komutların ~%60'ı LLM'e gitmiyor | Şekil 3: 65/107. Canlı zincirde yeniden sayıldı: en az 66/107 (55 hızlı yol, 5 yer rehberi, 6 acil) | **Kanıtlı**, bu 107 cümle için |
| 10 | JSON şeması %100 geçerli çıktı verir | `llm/01_…py` (`json_schema`, `strict`); Faz 5 ablasyonu 26 → 0 hata | **Kanıtlı** (biçim için; anlam doğruluğu değil) |
| 11 | Çok adımlı görev, uçuş başlamadan baştan sona denetlenir | `safety.py:343` `liste_kontrol_et`, `executor_node.py:250` | **Kanıtlı** |
| 12 | Limitler: irtifa 2–50 m, tek adım 50 m, geofence 300 m, hız 0,5–12 m/s, batarya %25 | `safety.py:152-160` | **Kanıtlı**; README ile çelişiyor |
| 13 | LLM'in uydurduğu değerler reddedilir | `04_komut_cozucu.py:216` `uydurma_komut` | **Kısmen** (bkz. 2.3) |
| 14 | "Dur" LLM'i beklemez | `acil_kelimeler.py`, `executor_node.py:196` | **Kanıtlı** |
| 15 | Operatör telefonu koparsa drone durdurulur | `kopru.py:577`; `logs/telsiz.log`'da 5 kez | **Kanıtlı** |
| 16 | Sistem tamamen çevrimdışı | — | **Kod çelişiyor** (bkz. 2.4) |
| 17 | CPU'da gerçek zamanlı | — | **Kanıtsız / çelişiyor** (bkz. 2.4) |
| 18 | Uçtan uca test 22/22 | `docs/HATA_DUZELTMELERI.md` | **Tekrarlanamaz:** betik geçici klasördeydi, artık yok |
| 19 | Eğitim ve test cümleleri çakışmıyor | Yeniden hesaplandı: Faz 4/5/6/6.1'de birebir çakışma 0 | **Kanıtlı** (yakın kalıplar için bkz. 2.5) |
| 20 | Gerçek donanımda uçuş | — | **Yok** |

### 2.2 Şekiller

**Sayıların kaynağı repoda yok.** Üretici betikler ve ham JSON'lar başka bir yapay zekâ aracının oturum klasöründe duruyor: `~/.gemini/antigravity/brain/8a724757-…/scratch/`. O klasör silinirse şekiller kanıtsız kalır. Şekiller bu ham verilerle uyuşuyor, yani sayılar uydurma değil.

| Şekil | Hangi model/veri | Sorun | Öneri |
|---|---|---|---|
| 1 Mimari | "Faz 5" yazıyor | "Tamamen çevrimdışı" ve "gerçek zamanlı" ifadeleri desteklenmiyor. "Dur" oku `safety.py`'den geçiyor; kodda limit denetiminden önce işleniyor. Harita düğümü varsayılan kapalı. "Medyan 0,1 ms" yanıltıcı | **Yeniden çiz**, sayıları çıkar |
| 2 Ablasyon | Faz 5 | `command_parser` paketiyle ölçülmüş; canlı sistem `llm/` zincirini kullanıyor | Faz 6.1 ile yeniden koş ya da "önceki sürüm (Faz 5)" diye etiketle |
| 3 Gecikme | Faz 5, 6 iş parçacığı | LLM ~775 ms. Canlı oturumda (Faz 6.1, 4 iş parçacığı) 25 çağrının ortalaması 1134 ms, en yükseği 2128 ms | Yeniden ölç. "p50 = 0,1 ms!" vurgusunu kaldır |
| 4A Faz 4–5 | 48 cümle | Faz 5 adayı bu sette de denenen adaylar arasından seçilmiş; sonuç iyimser | "Geliştirme seti" diye etiketle |
| 4B Stres | Faz 5, 71 cümle | Beklenen sonuçlar serbest metin, puanlama elle; yalnız normalize + LLM ölçülmüş, canlı korumalar yok | Faz 5 → 6.1 karşılaştırması için **en değerli şekil**; yeniden koş |
| 5 Veri | Faz 5, 4.629 satır | Sayılar repodaki veriyle birebir tutuyor, ama aktif model 40.766 satırlık Faz 6.1 setine dayanıyor | `data_faz6_1/quality_report.json`'dan yeniden üret |

### 2.3 Güvenlik iddiasındaki açık

> **Güncellendi: kapatıldı.** Aşağıdaki açık düzeltme öncesine aittir. `llm/koruma.py` artık yön, derece, birim ve yüksel/alçal çelişkisini reddediyor. Kör testte tehlikeli yanlış 35/196'dan 5/196'ya indi; sıfır değil.

`uydurma_komut` mesafe, süre, hız, irtifa ve koordinatı cümleyle karşılaştırıyor. **`git_yon` yönünü, dönüş derecesini ve yüksel/alçal ayrımını karşılaştırmıyor.** Fonksiyon doğrudan çağrılarak doğrulandı: "20 m ileri git" → `geri 20` ve "20 m yüksel" → `alcal 20` kabul ediliyor.

21 Aralık oturumunda (`logs/parser.log`, `logs/executor.log`) simülasyonda gerçekten yürütülen örnekler:

| Duyulan | Yürütülen |
|---|---|
| "10 metre kalana doğru git" | Kuzeye 10 m |
| "15 90 derece sağa dön" | Sağa 15° |
| "10 metre sağa dön" | Sağa 10° |

`safety.py` bunları durdurmaz; hepsi limitlerin içinde.

### 2.4 Belge–kod çelişkileri

| Belgede | Gerçekte |
|---|---|
| README: "Faz 1 tamamlandı, sıradaki Faz 2" | Faz 6.1 modeli çalışıyor |
| README: min irtifa 0,5 m | 2,0 m (`safety.py:153`) |
| README: acil durdurma "<0,25 ms" | Ölçüm bulunamadı |
| README: Gazebo Harmonic | README_sistem: Jetty; kurulu `gz sim` 10.5.0 |
| README_sistem: limitler `guvenlik.yaml`'da | `safety.py`'de sabit; yaml'da yalnız yorum |
| README_sistem: `planlayici.py`, `geo.py`, `/drone/emergency_stop` | Kodda yok |
| MIMARI: 500 m yükselme örnekleri | 50 m tavanı reddeder |
| Şekil 1: tamamen çevrimdışı | Telefon internet varken cihazın kendi ses tanıyıcısını kullanıyor (`telsiz_kontrolcusu.dart:98`); bunun buluta gidip gitmediği cihaza bağlı. Harita için OSM/Google seçenekleri de çevrimiçi |
| Şekil 1: CPU'da gerçek zamanlı | Bu makinede mikrofonla Whisper medyanı 4,0 sn, p95 ~40 sn (`pipeline.log`, 24 Kasım, 152 kayıt) |
| README: LoRA r=16 (Faz 4/5) | Aktif model r=32, alpha=32 (`adapter_config.json`) |
| Kaggle betiği: `VERI = 'faz6'` | Dosya adı `faz6_1`; hangi veriyle eğitildiğinin kaydı yok |

### 2.5 Birbiriyle karışabilecek sayılar ve test seti notları

- **İki farklı "Faz 5" harita sonucu var.** Harita testinde %73,4 (CPU'da eğitilen, fp32, şemasız; `sonuclar_faz5.md`) ve %85,5 (GGUF Q8, şemalı; Şekil 2). Aynı test, farklı çalıştırma ortamı; kayıtlara göre eğitimleri de ayrı (biri yerel betikle, diğeri Unsloth ile), ama bu kesin doğrulanamadı. Yan yana verilirse mutlaka açıklanmalı.
- **%85,5 en iyi adayın sonucu.** Denenen diğer iki aday aynı sette %76,3 aldı.
- **Hazır 0.6B için iki sayı var:** 50 cümlede %80/%86, 107 cümlede %77,6/%88,8. İlk 50 cümle 107'nin içinde; ayrı test sayılmaz.
- **107 cümle bağımsız test değil.** Hata analizi ve model seçiminde kullanıldı. Cümle tekrarı yok, eğitimde birebir geçen yok; ama sayılar maskelenince 39'unun kalıbı Faz 6.1 eğitiminde var (Faz 5'te 40).
- **791 sentetik test:** maskeli kalıbı Faz 5 eğitiminde geçen 64, Faz 6.1'de 36 satır.
- **173 harita cümlesi:** temiz. 17 yer adının hiçbiri Faz 5, 6 ve 6.1 eğitiminde yok.
- **71 stres cümlesi:** 2'si Faz 6.1 eğitiminde birebir var ("anıtkabir'e uç", "en yakın itfaiyeye git"); Faz 6.1 ile yeniden koşulursa çıkarılmalı.
- **Şekil 5'teki "Sıfır Veri Sızıntısı Kanıtı"** yalnız yer adları için geçerli.
- **Belirsizlik (%95 aralık):** 106/107 → %94,9–99,8; 148/173 → %79,5–90,0; 4/10 → %17–69.

---

## 3. Eksikler ve geliştirmeler

### Şart (bunlar olmadan yayımlanmamalı)

| # | İş | Neden | Somut adım | Zorluk |
|---|---|---|---|---|
| Ş1 | Faz 6.1'i ölç | Makalenin ana sayısı yok | Canlı `llm/` zinciriyle 107, 173 ve 791'lik setler + 8 değerlendirme seti; sonuçlar `finetune/eval/sonuclar_faz6_1.md`. Kaggle çıktısında `…-rapor.md/.json` varsa repoya al | Küçük–orta |
| Ş2 | Şekilleri güncelle | Eski modeli "aktif" gösteriyor | Şekil 1'i yeniden çiz, 5'i yeni veriden üret, 2–4'ü yeniden koş ya da "Faz 5" etiketle. Betik ve ham JSON'u repoya al | Orta |
| Ş3 | Temiz bir simülasyon kaydı al (**log tamam**, `llm/test_ajani/simulasyon/`; ekran görüntüsü ve yer adı eksik) | 21 Aralık PX4 logu sensör zaman aşımı ve failsafe ile bitiyor | Kalk → ileri → dön → yer adına git → ACİL DUR → in; ekran görüntüsü + log. Yer adı için kayıtlı ve 300 m içindeki "Armada" (216 m) uygun | Küçük |
| Ş4 | Yanlış iddiaları düzelt | Bölüm 2.4 ve 4 | Makalede README'yi değil `safety.py`'yi kaynak al | Küçük |
| Ş5 | Faz 6/6.1'i commit et | Anlatılan veri ve kod henüz git'te değil | Kullanıcı onayıyla commit | Küçük |

### Olsa iyi olur

| # | İş | Neden | Zorluk |
|---|---|---|---|
| İ1 | Yön, derece ve yüksel/alçal denetimi (**yapıldı**) | Gerçek bir hata sınıfını kapatır. **Makalede "uydurma değerler engellenir" denecekse şart olur** | Küçük–orta |
| İ2 | 2–3 kişiden 30–50'şer gerçek ses komutu | En inandırıcı ek; `kayit_al` aracı hazır | Orta |
| İ3 | Uçtan uca test betiğini repoya yaz | 22/22 sonucunu tekrarlanabilir yapar | Orta |
| İ4 | Harita düğümü açık (`HARITA=1`) bir deneme | Rehberde olmayan yer adı (`yere_git`) varsayılan kurulumda reddediliyor | Küçük |
| İ5 | Telsiz kopmalarını incele | 21 Aralık'ta 38 "3 sn ses yok" zaman aşımı; nedeni doğrulanamadı | Küçük–orta |
| İ6 | README'yi güncelle | Makaleden gelen okur ilk onu görecek | Küçük |

### Bu makale için gereksiz

Gerçek drone uçuşu · 15–20 konuşmacılı veri seti ve etik kurul · BERTurk ve başka modellerle karşılaştırma · üç tohumla eğitim · 1.7B ince ayarı · Jetson/Raspberry Pi ölçümü · conformal prediction · istatistiksel anlamlılık testleri.

Bunların çoğu eski planda (`havelsan_drone-main/docs/LITERATUR_VE_MAKALE_PLANI.md`, 7 Aralık) "olmazsa reddedilir" diye geçiyor. O plan hakemli yayın içindi. Planın şu tespitleri eskidi: ablasyon artık var (Faz 5) ve değer denetimi artık kısmen var. Şu uyarıları hâlâ geçerli: gerçek ses ölçümü yok, 107 cümle bağımsız değil, iki ayrı parser var, "ilk Türkçe sistem" denemez.

---

## 4. Nasıl yazılmalı

| Yazma | Yaz |
|---|---|
| "Sistem %99,1 doğrulukla çalışıyor" | "Geliştirme sırasında da kullandığımız 107 cümlede Faz 5 sürümü 106'sını doğru çözdü" (Faz 6.1 ölçülünce güncelle) |
| "Drone'u sesle uçurduk" | "PX4 SITL ve Gazebo simülasyonunda uçurduk; gerçek donanımda denemedik" |
| "Tamamen çevrimdışı" | "Komut çözme yerel çalışır. İnternet yokken ses de yerel Whisper ile çevrilir; internet varken telefon kendi tanıyıcısını kullanır" |
| "Gerçek zamanlı, 0,1 ms" | "Basit komutlar 1 ms'nin altında çözülür; LLM'e giden komutlar masaüstü CPU'da yaklaşık 1–2 sn sürer. Ses tanıma süresi hariç" |
| "Gerçek konuşmayla test ettik" | "Ses ölçümü 107 cümlenin tek bir yapay sesle (Piper) üç koşulda okunmuş 321 klibiyle yapıldı. Mikrofonla da denedik ama doğruluk ölçmedik" |
| "49.885 örnek topladık" | "Şablon ve kurallarla 49.885 sentetik örnek ürettik" |
| "Bağımsız test setleri" | "Eğitimle çakışmayan 8 set; cümleleri bir dil modeli yazdı" |
| "Sıfır veri sızıntısı" | "Aynı cümle ve aynı yer adı iki bölüme düşmedi" |
| "Yanlış kabul sıfır" | "Sentetik negatiflerde sıfır; mecaz ve geçmiş zamanlı 10 zor cümlenin 6'sında Faz 5 yanıldı, bu yüzden Faz 6.1'i hazırladık" |
| "LLM hataları engelleniyor" | "Cümlede geçmeyen mesafe, süre, hız ve koordinat reddedilir; yön, birim ve açı çelişkileri de reddedilir, ama kör testte 196 cümlenin 5'inde yanlış hareket kaldı" |
| "Güvenli sistem" | "İrtifa, mesafe, hız ve batarya sınırlarını yazılımda denetleyen bir katman" |
| "En yakın hastaneyi buluyor" | "Simülasyonda elle eklenmiş test noktalarıyla denendi; OSM/Google desteği kodda var, canlı sonucu doğrulanmadı" |
| "Türkiye'de/dünyada ilk" | Hiç yazma |

---

## 5. Önerilen iskelet

**Başlık önerileri**
1. Türkçe Konuşarak Drone Uçurmak: Küçük Bir Dil Modeliyle Simülasyon Denemesi
2. "20 Metre İleri Git": Yerel Çalışan 0,6 Milyar Parametreli Bir Modelle Türkçe Drone Komutları
3. Cümleden Uçuşa: ROS 2, PX4 ve İnce Ayarlı Qwen3 ile Türkçe Komut Sistemi

| Bölüm | İçerik | Şekil / tablo | Kaynak |
|---|---|---|---|
| 1. Giriş | Sorun, amaç; simülasyon olduğu baştan söylenir | Gazebo ekran görüntüsü | Ş3 |
| 2. Sistem | Zincirin tamamı, tek örnek cümlenin yolculuğu | Yeni Şekil 1 | `04_komut_cozucu.py`, `executor_node.py` |
| 3. Neden her şeyi LLM'e vermedik | Normalize, acil, hızlı yol | Yol dağılımı (Şekil 3B) | 107 cümle |
| 4. Veri ve model | Faz 4 → 5 → 6.1 hikâyesi, zehirli etiketler | Yeni Şekil 5; faz tablosu | `FAZ6_1_DATASET_REPORT.md`, `sonuclar.md` |
| 5. Güvenlik | Limitler, ileri benzetim, telsiz kopması | Limit tablosu; 3–4 red örneği | `safety.py`, `kopru.py` |
| 6. Telefon, web ve harita | QR ile bağlanma, ACİL DUR, yer rehberi | Uygulama ekran görüntüsü (token/QR gizli) | `mobil/`, `map_tools/` |
| 7. Sonuçlar | Faz 6.1 doğruluğu, süre, hata örnekleri | Faz 5 → 6.1 stres karşılaştırması | Ş1 + Bölüm 7 |
| 8. Yanlış giden şeyler | İniş/disarm hatası, "kalana doğru" → kuzey | Hata tablosu | `HATA_DUZELTMELERI.md`, loglar |
| 9. Sınırlar ve sonraki adımlar | Gerçek uçuş yok, sentetik veri, tek TTS sesi | — | Bölüm 4 |

En güçlü anlatı "%99" değil, **hatayı bulup düzeltme süreci**: hazır modelin sayı uydurması, ince ayar, stres testinde çıkan zayıflık, veri setinin yeniden kurulması.

---

## 6. Lisans, etik, gizlilik

- **Loglar paylaşılmamalı.** `logs/telsiz.log` erişim token'ı ve yönetici anahtarı içeriyor; `logs/parser.log` ve `pipeline.log` kişi adları, küfür ve ortam konuşması içeriyor. Bu loglar git'e girmiyor. Makaleye yalnız seçilmiş satırlar alınmalı.
- **Ses kaydı:** Yeni kayıt alınırsa katılımcılardan izin alın.
- **Kurum adı:** "Havelsan" adı depo adında geçiyor. Kurumla ilişki makalede ancak izinle ve doğru biçimde belirtilmeli; onay ya da ortaklık izlenimi verilmemeli.
- **Harita:** OSM verisi kullanılır ya da haritası gösterilirse "© OpenStreetMap katkıcıları" yazılmalı. Kodda ve uygulamada atıf bulunamadı. Google verisi kullanılırsa kendi koşulları geçerli.
- **Modeller:** Qwen3, Whisper, PX4, ROS 2, llama.cpp ve Unsloth'a atıf verin. Model ve Piper ses lisansları repoda yazılı değil; yayımdan önce kaynak sayfalarından kontrol edin.
- **Proje lisansı:** Kökte LICENSE yok; paketler MIT ve Apache-2.0 arasında karışık. Kod paylaşılacaksa netleştirin.
- **Yapay zekâ katkısı:** Değerlendirme setlerini bir dil modeli yazdı; bu açıkça belirtilmeli.

---

## 7. LLM test sonuçları (Faz 6.1, daha önce sorulmamış cümleler)

**Makalede kullanılacak ana sonuç: kör test.** Düzeltmeleri görmeyen ayrı bir ajanın yazdığı, ölçümden önce kilitlenen cümleler; aynı model.

| Ölçü (196 net cümle) | Düzeltme öncesi | Düzeltme sonrası |
|---|---|---|
| Tam doğru | 137 (%69,9) [63,1–75,9] | **167 (%85,2)** [79,6–89,5] |
| Tehlikeli yanlış | 35 (%17,9) [13,1–23,8] | **5 (%2,6)** [1,1–5,8] |
| Komut olmayanı hareket sanma | 13/37 | 1/37 |
| Geçerli komutu reddetme | 19/159 (%11,9) | 22/159 (%13,8) |
| Acil ifadeler | 26/33 | 31/33 |
| Acile benzeyen masum cümleler | 21/25 | 21/25 |
| Sayı ve birim | 16/38 | 32/38 |
| Koruma | 18/30 | 26/30 |
| Virgüllü zincir | 12/20 | 12/20 |
| Yer adı | 10/15 | 11/15 |
| Günlük komutlar | 34/35 | 34/35 |

Aktif modelle düzeltme öncesinde ayrıca bilerek zor yazılmış 291 cümlelik bir set koşuldu: 187/291 (%64,3), tehlikeli 46/291. Aynı sette
Faz 5 159/291. Faz 6.1'in üstünlüğü reddetmeden geliyor; geçerli komutları anlamada Faz 5'ten iyi değil (109/194'e karşı 112/194).

LLM'e giden cümlelerde süre (yeni kod, 124 cümle): ortalama 1021 ms, medyan 775 ms, p95 2504 ms. Ses tanıma hariç.

**Böyle yazılabilir:** "Yapay zekânın yazdığı ve ölçümden önce kilitlenen 196 cümlede tehlikeli yanlışlar 35'ten 5'e indi, tam doğru
çözülenler 137'den 167'ye çıktı." **Yazılmamalı:** bu oranları gerçek kullanıcı ya da sesli kullanım başarısı gibi sunmak; iki farklı setin
yüzdelerini (%64 ve %85) ilerleme gibi yan yana koymak.

Ayrıntı: [LLM_TEST_RAPORU.md](LLM_TEST_RAPORU.md).

---

## 8. Doğrulanamayanlar

- Faz 6.1'in hangi veriyle ve ayarlarla eğitildiği (eğitim günlüğü yok; yalnız LoRA r=32, alpha=32 dosyadan okundu).
- 22/22 uçtan uca sonuç ve `HATA_DUZELTMELERI.md`'deki test sayıları (bu incelemede koşulmadı).
- Canlı OSM/Google sorguları.
- Telsiz kopmalarının ve 21 Aralık'taki PX4 sensör hatalarının nedeni.
- Eski makale planındaki literatür kaynakları (açılmadı; atıf vermeden önce okunmalı).
