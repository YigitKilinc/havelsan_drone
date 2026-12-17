# Hata Düzeltmeleri — `kod_inceleme_raporu.md` incelemesi

**Tarih:** 17.12.2026 · **Dal:** `harita-mobil` · *(henüz commit edilmedi)*

Bu belge, kod inceleme raporundaki kritik bulguların (K1–K15) gerçekten var olup olmadığını, nasıl kanıtlandığını ve nasıl düzeltildiğini anlatır. Ayrıca uçtan uca testte bulunan, raporda olmayan iniş hatasını ve raporun "yüksek öncelikli" bölümünden düzeltilen üç maddeyi kapsar.

---

## Özet

| # | Bulgu | Gerçek mi? | Durum |
|---|---|---|---|
| **E1** | **Drone iniş yapıyor ama hiç disarm olmuyor; "in" bitmiyor** (raporda yok, uçtan uca testte bulundu) | ✅ Evet | Düzeltildi |
| K1 | Kalkışta sonsuz ARM/OFFBOARD döngüsü | ✅ Evet | Düzeltildi |
| K2 | Bayat telemetride ACİL DUR durumu/hedefi sıfırlamıyor | ✅ Evet | Düzeltildi |
| K3 | "sabit dur" → "bekle" (acil durdurma kayboluyor) | ✅ Evet | Düzeltildi |
| K4 | `05_parser_node` kendi `dur`'unu geri alıp sonraki komutu iptal ediyor | ✅ Evet | Düzeltildi |
| K5 | STT filtreleri "dur"u siliyor | ✅ Evet | Düzeltildi |
| K6 | `command_parser` acil durdurma yarışı + thread tıkanması | ✅ Evet | Düzeltildi |
| K7 | Mobil köprü: STT sürerken ACİL DUR, eski ses komutu sonra yürütülüyor | ✅ Evet | Düzeltildi |
| K8 | Mobil köprü: ses parçasında bellek tükenmesi (DoS) | ✅ Evet | Düzeltildi |
| K9 | Sabit "1453" parola, fail-open token, launch yaml'ı eziyor | ✅ Evet | Düzeltildi (QR girişle birlikte) |
| K10 | web_telsiz XSS + token'ın localStorage'a sızması | ✅ Evet | Düzeltildi |
| K11 | web_telsiz kaynak kodu ağa açık | ✅ Evet | Düzeltildi (HTTPS kısmı yapılmadı) |
| K12 | `mps` ↔ `hiz` alan adı çakışması | ✅ Evet | Düzeltildi |
| K13 | `drone_bringup` yanlış executable, `guvenlik.yaml` yok sayılıyor | ✅ Evet | Düzeltildi |
| K14 | `baslat.sh derle` `set -u` yüzünden kırılıyor | ✅ Evet | Düzeltildi |
| K15 | `sahte_sim` ve `mission_executor` testleri kırık | ✅ Evet | Düzeltildi |
| Y1 | `landed` hiç güncellenmiyor (yerde-disarm ölü kod) | ✅ Evet | Düzeltildi |
| Y2 | Failsafe/pilot devralırken zorla OFFBOARD isteniyor | ✅ Evet | Kısmen düzeltildi |
| Y6 | `harita_node`: `dur` gelince `_bekleyen` sayacı sızıyor | ✅ Evet | Düzeltildi |

Raporda "yanlış alarm" çıkan kritik bulgu olmadı; hepsi koddaki gerçek davranışla doğrulandı.

---

## Son test durumu (tüm düzeltmelerden sonra)

| Test | Sonuç |
|---|---|
| **Uçtan uca** (PX4 SITL + Gazebo + LLM + köprü + telefon taklidi) | **22/22** |
| `scripts/testleri_calistir.sh` (tüm paketler) | **✅ tüm testler geçti** |
| ├ mission_executor | 19 passed |
| ├ command_parser | 159 passed |
| ├ voice_input | 14 passed, 2 skipped |
| ├ latency_monitor | 4 passed |
| ├ mobile_bridge | 73 passed |
| ├ llm (parser zinciri + ROS) | 32 passed |
| └ web_telsiz | 16 passed |
| Mobil uygulama (`flutter test`) | 108 passed |
| `araclar/sahte_sim/sim.py` | TÜM KONTROLLER GEÇTİ |
| `araclar/sahte_sim/sim_harita.py` | TÜM KONTROLLER GEÇTİ |
| `./baslat.sh derle` | 8 paket derlendi, çıkış 0 |

**Uçtan uca testte sırayla denenenler:**
1. QR'ın köprü adresini birebir taşıdığı ve token'ın rastgele olduğu.
2. TLS parmak izinin eşleştiği, 1453'ün reddedildiği.
3. Yönetici girişi (yasak listesi dahil), kişisel kullanıcı ve kişisel QR.
4. Web telsiz sayfası ve PTT ile Whisper.
5. Uçuş: "5 metre kalk" → gerçekten ~5 m, "kuzeye 10 metre git", ACİL DUR, "in" → yerde ve **disarm**.

Test betiği: `/tmp/claude-1000/s/011628665406/scratchpad/uctan_uca.py` (geçici klasörde; kalıcı olsun istersen repoya taşıyabilirim).

---

## E1 — İniş tamamlanmıyordu (uçtan uca testte bulundu, raporda yok)

**Belirti:** "in" komutundan sonra drone yere iniyordu ama PX4 motorları kapatmıyordu (disarm yok). Bu yüzden yürütücü "iniş tamamlandı" demiyordu.

**Kök neden:**
- Yürütücü PX4 `AUTO_LAND` modundayken de saniyede 20 kez `TrajectorySetpoint` (hız 0) yayınlamaya devam ediyordu.
- PX4'ün `trajectory_setpoint` konusu böylece kendi iniş hızıyla (vz=0.7) bizim 0'ımız arasında gidip geliyordu.
- PX4'ün iniş dedektörü "alçalıyor muyum" bilgisini bu konudan okuyor. Değer sürekli değiştiği için "yere değdi" durumu hiç kesinleşmiyor, PX4 de disarm etmiyordu.
- Kanıt: `px4-listener trajectory_setpoint` çıktısında vz değerlerinin 0.7 ↔ 0 arasında değiştiği görüldü.

**Çözüm:**
- `px4_interface.py`: `setpoint_yayinla(dt, yorunge=True)` parametresi eklendi. `yorunge=False` olduğunda yalnızca `OffboardControlMode` kalp atışı gönderiliyor, yörünge gönderilmiyor.
- `executor_node.py`: yeni `_yorunge_yayinlansin()` yardımcısı eklendi. LAND/RTL sırasında PX4 beklenen moddaysa yörünge yayını susturuluyor.

**Test:**
- Uçtan uca testte "in" sonrası `arming_state=1` (disarm) görülüyor.
- `test_ucus_guvenligi.py` içinde LAND sırasında yörüngenin susturulduğunu doğrulayan bir test var.

---

## A. Uçuş güvenliği ve acil durdurma

### K1 — Kalkışta sonsuz ARM/OFFBOARD döngüsü

**Gerçek mi:** Evet. `_kalkis_denetle()` her saniye koşulsuz ARM + OFFBOARD gönderiyordu.

**Sonuç:**
- Pilot kumandadan kontrolü alsa ya da PX4 failsafe'e geçse bile yürütücü drone'u tekrar OFFBOARD'a zorluyordu.
- Ön uçuş kontrolü geçmeyen bir araçta bu istekler sonsuza kadar sürüyordu.

**Çözüm (`executor_node.py`, `px4_interface.py`):**
- PX4'ün `pre_flight_checks_pass` ve `failsafe` alanları artık okunuyor.
- `kalkis_zaman_asimi_s` (varsayılan 10 sn) parametresi eklendi. Süre dolarsa kalkış iptal ediliyor; mesaj ön uçuş kontrolünün geçip geçmediğini söylüyor.
- PX4 bir kez "armed + offboard" olduktan sonra bu durumdan çıkarsa (pilot devraldı / failsafe), yürütücü kalkışı **kontrolü geri istemeden** iptal ediyor. Bunun için yeni `_kalkisi_kes(..., kontrolu_al=False)` kullanılıyor.
- ARM/OFFBOARD isteği yalnızca PX4 henüz kontrolü almamışken tekrarlanıyor.

**Test:** `test/test_ucus_guvenligi.py`; zaman aşımı, pilot devralması, failsafe ve normal kalkış senaryoları.

### K2 — Bayat telemetride ACİL DUR yarım kalıyordu

**Gerçek mi:** Evet. Telemetri bayatken gelen `dur` kuyruğu ve aktif görevi temizliyordu, ama bunlar olduğu gibi kalıyordu:
- `durum` (KALKIYOR/İNİYOR...)
- `hedef_x/y/z`
- `aktif_istek_id`

Telemetri geri geldiğinde drone eski hedefe doğru devam edebiliyordu.

**Çözüm:** Bu dalda da hedef, o anki setpoint'e eşitleniyor. Ayrıca sıfırlananlar:
- `durum` → HAVADA/BEKLEMEDE
- `hedefe_varis_ani`, `aktif_istek_id`, kalkış sayacı

Geri bildirim `istek_id` ile gönderiliyor.

**Test:** `test_ucus_guvenligi.py` içinde bayat telemetri + dur senaryosu.

### K3 — "sabit dur" acil durdurmayı yok ediyordu

**Gerçek mi:** Evet. Normalizasyon tablosunda `"sabit dur": "bekle"` vardı. Acil kontrolü de yalnızca normalize metne bakıyordu, bu yüzden "sabit dur" acil sayılmıyordu.

**Çözüm:**
- `llm/02_turkce_normalizasyon.py`: eşleme `"dur"` yapıldı.
- `llm/05_parser_node.py`: acil kontrolü hem ham hem normalize metne bakıyor (`acil_mi(norm) or acil_mi(ham)`).

### K4 — `05_parser_node` kendi `dur` yankısıyla sonraki komutu iptal ediyordu

**Gerçek mi:** Evet. Düğüm `/drone/command`'a hem yayın yapıyor hem abone. Kendi yayınladığı `dur` DDS'ten geri gelince "dışarıdan dur geldi" sanıp o sırada çözülmekte olan bir sonraki komutu iptal ediyordu.

**Çözüm:**
- Yayınlanan her mesajın zaman damgası (`t_komut_hazir`) son 64 kayıtlık bir listede, kilitle korunarak tutuluyor.
- `_komut_cb` kendi yankısını tanıyıp yok sayıyor.

### K5 — STT filtreleri "dur"u siliyordu

**Gerçek mi:** Evet. Whisper'ın halüsinasyon/tekrar filtresi kısa ve tekrarlı metni ("dur dur dur") çöp sayıp atıyordu. Acil durdurma bu yüzden kayboluyordu.

**Çözüm (`llm/08_stt_sozluk_ve_filtre.py` ve `voice_input/stt.py` aynı şekilde):**
- Eleme dallarına "içinde durdurma kelimesi varsa eleme" koruması eklendi.
- Tekrar döngüsünde metin atılmak yerine, durdurma kelimesi geçen ilk cümle (yoksa "Dur.") döndürülüyor (`durdurma_parcasi()`).

### K6 — `command_parser`: acil durdurma yarışı ve thread tıkanması

**Gerçek mi:** Evet.
- LLM çağrısı sürerken "DUR" yayınlansa bile, eski çağrı bittiğinde sonucu yayınlanıp acil durdurmayı eziyordu.
- Her cümle sınırsız yeni thread açıyordu.

**Kanıt:** Yeni test eski kodda `[['yuksel'], ['dur']]` sırasıyla başarısız oluyordu; yani dur'dan sonra eski komut geçiyordu.

**Çözüm (`command_parser/parser_node.py`):**
- Tek işçi thread ve en fazla 8 iş alan sınırlı kuyruk.
- Acil yol: `_iptal_nesli` artırılıyor, kuyruk boşaltılıyor, `dur` anında yayınlanıyor.
- Normal yayın, nesil değişmediyse kilit altında yapılıyor.
- Kuyruk `task_done()` ile işaretleniyor; testler ve simülatör işin bittiğini `join()` ile bekleyebiliyor.

**Test:** `test/test_parser_node_acil.py` (2 test).

### K7 — Mobil köprü: ACİL DUR sonrası eski ses komutu yürütülüyordu

**Gerçek mi:** Evet. PTT bırakıldıktan sonra Whisper 1–3 sn çalışıyor. Bu arada ACİL DUR'a basılsa bile, STT bitince eski ses komutu yayınlanıp drone'u tekrar hareket ettiriyordu.

**Çözüm (`mobile_bridge/kopru.py`):**
- Köprüde bir `_komut_nesli` sayacı var. Her PTT kaydı başladığı andaki nesli saklıyor.
- `_acil_dur` nesli artırıyor.
- STT bittiğinde nesil değişmişse komut yayınlanmıyor. Telefona "ACİL DUR verildi; bu ses komutu yürütülmedi" gidiyor.

### K8 — Mobil köprü: bellek tükenmesi (DoS)

**Gerçek mi:** Evet. Büyük bir sıra numarası (`0xFFFFFFFF`) gönderen istemci, boyut kontrolünden **önce** devasa bir `bytes(...)` ayırtabiliyordu.

**Çözüm:** Boyut önce tamsayı olarak hesaplanıp `en_buyuk_pcm` ile karşılaştırılıyor. Bellek yalnızca sınır içindeyse ayrılıyor.

---

## B. Güvenlik açıkları

### K9 — Sabit "1453" parola, fail-open token, launch'ın yaml'ı ezmesi

**Gerçek mi:** Evet, üç ayrı sorun:
1. Varsayılan token herkesin bildiği "1453" idi.
2. Token boş/eksikken karşılaştırma kimi durumda geçiyordu (fail-open).
3. `telsiz.launch.py` `telsiz.yaml`'daki değerleri her zaman eziyordu.

**Çözüm (QR girişi taşınırken birlikte yapıldı):**
- `telsiz.yaml`: `token: ""`, `admin_token: ""`. Boş olunca köprü her açılışta **rastgele** token üretiyor.
- `baslat.sh` sistem açılınca QR'ı terminale basıyor; telefon QR ile bağlanıyor.
- Token karşılaştırması fail-closed: `if self.token and token and hmac.compare_digest(...)`.
- `telsiz.launch.py` `OpaqueFunction` ile yeniden yazıldı; yalnızca **açıkça verilen** argümanlar yaml'ın üstüne yazıyor.
- Kaba kuvvet denemelerine karşı IP yasağı eklendi: aynı IP'den 5 hatalı denemede yasak. Yönetici yasakları görüp kaldırabiliyor.

**Test:** Uçtan uca testte "1453 reddediliyor" ve "token rastgele (12 karakter)" kontrolleri. `mobile_bridge` testlerinde yasak senaryoları.

### K10 — web_telsiz XSS ve token sızıntısı

**Gerçek mi:** Evet.
- `addLog`, WebSocket'ten gelen metni `innerHTML` ile sayfaya basıyordu (XSS).
- `?ws=` parametresiyle sayfa, kullanıcı onayı olmadan herhangi bir sunucuya bağlanıyordu.
- Token'lı adres `localStorage`'a yazılıyordu.

**Çözüm (`web_telsiz/index.html`):**
- Log satırları `textContent` ile oluşturuluyor.
- `localStorage`'a token'sız adres yazılıyor; eski kayıtlar temizleniyor.
- `?ws=` ile otomatik bağlantı yalnızca sayfayla **aynı host'a** yapılıyor.

### K11 — web_telsiz kaynak kodu ağa açıktı

**Gerçek mi:** Evet. `SimpleHTTPRequestHandler` tüm klasörü (`sunucu.py`, testler, dizin listesi) 8090 portundan herkese sunuyordu.

**Çözüm (`web_telsiz/sunucu.py`):**
- Yalnızca `/`, `/index.html` ve `/kopru.json` sunuluyor; diğer her şeye 404 dönüyor.
- Yan bulgu: 404 mesajı Türkçe "Bulunamadı" olunca HTTP durum satırı (latin-1) hata verip bağlantıyı koparıyordu. Mesaj "Not Found" yapıldı.

**Test:** `test_kaynak_kod_ve_dizinler_aga_acilmaz`.

**Yapılmadı:** Raporun önerdiği "8090'a HTTPS" kısmı. Sayfa ses/komut verisi taşımıyor; asıl trafik zaten köprünün `wss` (TLS + parmak izi) bağlantısında.

---

## C. Çalışma zamanı ve sözleşme kırılmaları

### K12 — `mps` ↔ `hiz` alan adı çakışması

**Gerçek mi:** Evet. `DroneCommand.msg`'de `mps` alanı yok, `hiz` var. `command_parser` "hız ayarla" komutunda var olmayan alana yazmaya çalışıp hata veriyordu.

**Çözüm:**
- `command_parser/schema.py`: `MSG_ALAN_ADLARI = {'irtifa_m': 'metre', 'mps': 'hiz'}` her iki yönde de kullanılıyor.
- `voice_input/ses_testi.py`: `mps` yerine `hiz` ve `ad` kullanılıyor.

**Test:** `test_hiz_ayarla_mps_msg_hiz_alanina_gider_ve_geri_doner`.

### K13 — `drone_bringup` çöküyordu, `guvenlik.yaml` yok sayılıyordu

**Gerçek mi:** Evet.
- `executor.launch.py` var olmayan bir executable adını çağırıyordu.
- `all.launch.py`, COLCON_IGNORE'lu `latency_monitor`'ü koşulsuz başlatmaya çalışıyordu.
- `guvenlik.yaml`'daki parametrelerin çoğu (600 m irtifa vb.) kodda hiç okunmuyordu.

**Çözüm:**
- `executable='executor'`.
- `all.launch.py` / `ses_test.launch.py`: gecikme ölçümü `gecikme:=true` ile isteğe bağlı.
- `guvenlik.yaml` yalnızca yürütücünün **gerçekten okuduğu** parametrelerle yeniden yazıldı.
- Asıl güvenlik limitleri `safety.py`'de sabit: 50 m irtifa, 300 m geofence, tek adımda 50 m, 60 sn bekleme, 12 m/s, %25 batarya. Bunlar yaml'da yorum olarak belgelendi.

**Bilinçli karar:** Raporun önerdiği "yaml'daki limitleri koda bağla" yapılmadı. Eski yaml'daki 600 m / 1500 m gibi değerler bağlansaydı, şu an 50 m / 300 m olan güvenlik limitleri gevşerdi.

**Test:** `ros2 launch drone_bringup executor.launch.py` ile yürütücünün yeni yaml'la açıldığı görüldü.

### K14 — `baslat.sh derle` kırılıyordu

**Gerçek mi:** Evet. `set -u` açıkken ROS `setup.bash` kaynaklanınca "unbound variable" hatası çıkıyordu.

**Çözüm:** Kaynaklama `set +u … set -u` arasına alındı. `./baslat.sh derle` artık 8 paketi hatasız derliyor.

### K15 — `sahte_sim` ve `mission_executor` testleri kırıktı

**Gerçek mi:** Evet.
- `sim.py` açılışta `ImportError` veriyordu (`ExternalShutdownException` stub'da yok).
- `sim_harita.py` silinmiş `mission_executor.geo` modülünü arıyordu.
- Her ikisi de eski sınıf/topic adlarını kullanıyordu: `ExecutorNode`, `ex.kuyruk`, `hn._kuyruk`, `/fmu/out/vehicle_status_v1`, `/drone/emergency_stop`.
- `mission_executor` testleri ROS'suz koşamıyordu.

**Çözüm:**
- **Stub'lar** (`araclar/sahte_sim/stubs/`):
  - `ExternalShutdownException`, `SingleThreadedExecutor` ve `rclpy.serialization` eklendi.
  - `create_subscription(raw=...)`, `logger.warning` eklendi.
  - `DroneCommand` (`ad`, `hiz`) ve `CommandList`/`Feedback`/`VoiceText` (`istek_id`) güncellendi; `MetinIstegi` eklendi.
  - `VehicleStatus` (`takeoff_time`, `pre_flight_checks_pass`, `failsafe`, nav sabitleri) güncellendi.
- **`sim.py`:**
  - `MissionExecutorNode`, `komut_kuyrugu` ve `/fmu/out/vehicle_status` kullanılıyor; aracın `takeoff_time` modeli eklendi.
  - Senaryolar gerçek limitlere (50 m tavan) göre düzenlendi; tavanı aşan yükselme reddedilmeli.
  - Gecikme ölçüm adımı kaldırıldı (o düğüm artık bu zincirde yok).
- **`sim_harita.py`:**
  - Sahte harita sağlayıcısı enjekte ediliyor; işçi thread yerine kuyruk elle ve deterministik işleniyor.
  - Test yerleri 300 m geofence içine çekildi.
  - ACİL DUR köprünün yaptığı gibi `/drone/command`'a `dur` olarak veriliyor.
- `ros2_ws/src/mission_executor/pytest.ini` eklendi: ROS'suz 3 passed / 16 skipped, ROS'la 19 passed.

**Test:** İki simülatör de "TÜM KONTROLLER GEÇTİ".

---

## Raporun "yüksek öncelikli" bölümünden düzeltilenler

### Y1 — `landed` hiç güncellenmiyordu (yerde disarm ölü kod)

**Gerçek mi:** Evet. PX4 v1.15 bu kurulumda `vehicle_land_detected` konusunu DDS'e yayınlamıyor. Bu yüzden `landed` hep "bilinmiyor" kalıyordu.

**Çözüm (`px4_interface.py`):** `yerde` artık şu sırayla karar veriyor:
1. `landed` biliniyorsa o.
2. Değilse, disarm ise yerde.
3. Değilse, `VehicleStatus.takeoff_time == 0` ise yerde. PX4 bu değeri "kalkış algılandı"da yazar, disarm'da sıfırlar.

**Test:** `test_ucus_guvenligi.py` ve uçtan uca "PX4 yerde" kontrolü.

### Y2 — Failsafe/pilot devralırken zorla OFFBOARD isteniyordu

**Gerçek mi:** Evet.

**Çözüm (kısmen):** `_yerinde_kal()` ve `_iptal()` fonksiyonlarına `kontrolu_al` parametresi eklendi. Kalkış sırasında devralma algılanınca OFFBOARD bir daha istenmiyor (K1 ile birlikte).

**Eksik kalan:** Kalkış dışındaki uçuş anlarında pilot devralmasına karşı ayrıca bir koruma eklenmedi.

### Y6 — `harita_node`: `dur` gelince `_bekleyen` sayacı sızıyordu

**Gerçek mi:** Evet.
- `dur` geldiğinde kuyruktaki harita işleri atılıyordu, ama sayaç yalnızca işçi bir işi bitirince düşüyordu.
- Atılan işler işçiye hiç ulaşmadığı için `_bekleyen` kalıcı olarak > 0 kalıyordu.

**Sonuçları:**
- Sonraki tüm normal komutlar gereksizce harita kuyruğuna giriyordu ("gecikmesiz geçiş" kapanıyordu).
- Her `dur`'da sahte "bekleyen harita komutu iptal edildi" mesajı çıkıyordu.

**Kanıt:** `sim_harita.py` eski kodla `AssertionError: dur ile atılan iş sayaçta asılı kalmamalı` veriyor; yeni kodla geçiyor.

**Çözüm (`map_tools/harita_node.py`):** Kuyruktan atılan her iş için sayaç orada düşürülüyor.

---

## Yapılmayanlar / bilinen açık noktalar

| Konu | Neden |
|---|---|
| K11 — web_telsiz HTTPS | Sayfa yalnızca statik HTML; hassas trafik zaten TLS'li köprüden geçiyor. |
| O1 — `TrajectorySetpoint` NaN alanları | E1'deki iniş düzeltmesinden sonra pratik etkisi görülmedi; dokunulmadı. |
| Y2'nin kalkış dışı kısmı | Uçuş sırasındaki pilot devralması için ek koruma yok. |
| Rapordaki diğer yüksek öncelikli maddeler (Y3–Y5, Y7–Y10 ve sonrası) | Bu turda incelenmedi; kritik maddelere ve uçtan uca testle bulunanlara odaklanıldı. |
| Yürütücü Ctrl+C ile kapanırken çıkan traceback | Zararsız: rclpy, `destroy_node` sırasında ikinci KeyboardInterrupt'ı yakalıyor. Eskiden beri var. |

---

## Değişen dosyalar (bu inceleme kapsamında)

- **mission_executor:** `executor_node.py`, `px4_interface.py`, `test/test_ucus_guvenligi.py` (yeni), `pytest.ini` (yeni)
- **llm:** `02_turkce_normalizasyon.py`, `05_parser_node.py`, `08_stt_sozluk_ve_filtre.py`
- **command_parser:** `parser_node.py`, `schema.py`, `test/test_parser_node_acil.py` (yeni), `test/test_schema.py`
- **voice_input:** `stt.py`, `ses_testi.py`
- **mobile_bridge:** `kopru.py`, `kopru_node.py`, `ws.py`, `config/telsiz.yaml`, `launch/telsiz.launch.py`, `test/test_kopru.py`
- **map_tools:** `harita_node.py`
- **web_telsiz:** `index.html`, `sunucu.py`, `test/test_web_telsiz.py`
- **drone_bringup:** `launch/executor.launch.py`, `launch/all.launch.py`, `launch/ses_test.launch.py`, `config/guvenlik.yaml`
- **Kök:** `baslat.sh`, `.gitignore`, `scripts/qr_olustur.py` (yeni)
- **araclar/sahte_sim:** `sim.py`, `sim_harita.py`, `stubs/rclpy/{executors,node,serialization}.py`, `stubs/drone_interfaces/msg.py`, `stubs/px4_msgs/msg.py`
