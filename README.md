# Otonom Ses ve LLM Kontrollü İHA Sistemi

Bu proje, sesli komutlar ve Büyük Dil Modelleri (LLM) aracılığıyla PX4 Autopilot ve ROS 2 tabanlı otonom insansız hava araçlarının (İHA / Multirotor) görev planlamasını ve güvenli kontrolünü gerçekleştiren iki katmanlı bir otonom uçuş kontrol sistemidir.

---

## 📌 Proje Durumu: FAZ 1 Tamamlandı ✅

Faz 1 kapsamında deterministik robotik kontrol, donanım soyutlama (HAL), emniyet filtreleri ve Offboard kontrol döngüsü canlı Gazebo Harmonic simülasyonunda test edilmiş ve doğrulanmıştır.

### Mimari Bileşenler

```
[Kullanıcı / LLM / Terminal]
            │ (CommandList.msg / DroneCommand.msg)
            ▼
   [/drone/command Topic]
            │
            ▼
┌────────────────────────────────────────────────────────┐
│             mission_executor (ROS 2 Düğümü)            │
│                                                        │
│  1. Fast-Path Bypass: Acil Durdurma (<0.25 ms kesme)   │
│  2. Safety Layer (safety.py):                          │
│     - İrtifa tavanı (maks 50m, min 0.5m)               │
│     - Yere çarpma önleme kümülatif simülasyonu         │
│     - Dinamik hız limitleri (0.5 - 12.0 m/s)           │
│  3. 20 Hz Offboard Döngüsü (executor_node.py):         │
│     - Heartbeat / Trajectory Setpoint yayını           │
│     - FIFO görev kuyruğu ve durum makinesi (FSM)       │
│     - Görev bitimi otomatik hız sıfırlama              │
│  4. Donanım Soyutlama Katmanı (px4_interface.py):      │
│     - Gövde ekseninden Dünya NED eksenine dönüşüm      │
│     - MAVLink VehicleCommand & Setpoint paketleme      │
│                                                        │
│  [Publisher] /drone/feedback  (Anlık durum bildirim)   │
└──────────────────────────┬─────────────────────────────┘
                           │ (DDS / UDP 8888)
                           ▼
                  [MicroXRCEAgent]
                           │
                           ▼
              [PX4 Autopilot / Gazebo SITL]
```

---

## 📂 Dizin Yapısı

* **`ros2_ws/src/drone_interfaces/`**: Özel ROS 2 mesaj tipleri:
  * `DroneCommand.msg`: Tekil komut (komut türü, metre, yön, derece, enlem, boylam, hız).
  * `CommandList.msg`: Çok adımlı sıralı komut listesi ve kuyruk ekleme bayrağı.
  * `Feedback.msg`: Dronun operatöre veya LLM'e döndüğü durum ve açıklama mesajı.
* **`ros2_ws/src/mission_executor/`**: Ana görev icra ve emniyet paketi:
  * `executor_node.py`: 20 Hz Offboard yürütücü ve durum makinesi.
  * `safety.py`: Havacılık ve fiziksel limit güvenlik doğrulayıcısı.
  * `px4_interface.py`: PX4 uORB ve ROS 2 (uXRCE-DDS) sürücüsü.
  * `drone_bringup.launch.py`: Sistemi tek komutla ayağa kaldıran ROS 2 Launch dosyası.
* **`ros2_ws/src/px4_msgs/`**: PX4 v1.15.0 uyumlu uORB mesaj tanımları.
* **`test_drone_logic.py`**: Tüm görev ve güvenlik mantığını bağımsız test eden simülasyon testi.

---

## 🚀 Kurulum ve Çalıştırma

### 1. Çalışma Alanını Derleme
```bash
cd ros2_ws
colcon build --symlink-install --packages-select drone_interfaces mission_executor
source install/setup.bash
```

### 2. Canlı Simülasyonu Başlatma (4 Terminal)

* **Terminal 1 (PX4 & Gazebo):**
  ```bash
  cd PX4-Autopilot
  make px4_sitl gz_x500
  ```
  Ankara konumlu dünya ile (yer adı komutlarını denemek için):
  ```bash
  ./simulasyon/gazebo_ankara.sh
  ```
  > Açık bir Gazebo varsa önce kapatın; PX4 çalışan dünyayı yeniden kullanır.

* **Terminal 2 (MicroXRCEAgent Köprüsü):**
  ```bash
  MicroXRCEAgent udp4 -p 8888
  ```

* **Terminal 3 (Mission Executor):**
  ```bash
  cd ros2_ws && source install/setup.bash
  ros2 run mission_executor executor
  # VEYA Launch ile:
  # ros2 launch mission_executor drone_bringup.launch.py
  ```

* **Terminal 4 (Komut Örneği):**
  ```bash
  cd ros2_ws && source install/setup.bash
  ros2 topic pub --once /drone/command drone_interfaces/msg/CommandList "{
    kuyruga_ekle: false,
    adimlar: [
      {komut: 'kalk', metre: 3.0},
      {komut: 'git_yon', yon: 'ileri', metre: 15.0, hiz: 6.94},
      {komut: 'in'}
    ]
  }"
  ```

### 3. Konum Modeli ve Yer Adı Komutları

Gazebo yalnızca fizik motorudur; zemin boş ve düzdür (bina/yol yok). Dünya dosyasındaki
`<spherical_coordinates>` sahnenin (0,0) noktasının enlem/boylamını söyler; drone'un GPS'i
buradan **sahte** olarak üretilir. Varsayılan dünya Zürih'tedir, `simulasyon/worlds/ankara.sdf`
ise 39.9120 K / 32.8080 D'dedir (Armada AVM'ye ~215 m).

"X'e git" denince harita/OSM takip edilmez, Gazebo ışınlanmaz: hedef enlem/boylam, PX4'ün
NED orijinine göre metreye çevrilir (`safety.enlem_boylam_to_ned`) ve drone boş zeminde
**düz çizgide** oraya uçar. Geofence (`GEOFENCE_YARICAP`, 300 m) kalkış noktasından uzak
hedefleri reddeder.

Yer adları **çevrimdışı** bir tablodan çözülür (internet yok):
`ros2_ws/src/mission_executor/config/yerler.json` (kod: `mission_executor/yer_rehberi.py`).

| Cümle | Üretilen komut | Nerede çözülür |
|---|---|---|
| "Armada'ya git", "armadaya 20 metre irtifada git" | `git_koordinat {enlem, boylam}` | `llm/04_komut_cozucu.py` (LLM'e gitmez) |
| "en yakın hastaneye git" | `yakin_yere_git {tur}` | En yakın kaydı `executor_node` drone konumuna göre seçer |

* Gerçek yerlerin koordinatları yaklaşıktır; `TEST ...` kayıtları simülasyon için uydurmadır.
* Listede olmayan yer adı LLM'e düşer: model `yere_git {ad}` üretir (faz5 eğitimi), koordinatı
  aşağıdaki harita düğümü bulur. LLM cümlede geçmeyen bir koordinat üretirse komut reddedilir.
* Yeni yer eklemek için `yerler.json`'a kayıt ekleyip `colcon build` yapın.

#### Harita düğümü (`map_tools`)

```
parser ─/drone/command─> harita_node ─/drone/command_harita─> mission_executor
            yere_git {ad}          -> [irtifaya_cik 30] + git_koordinat
            yakin_yere_git {tur}   -> [irtifaya_cik 30] + git_koordinat
```

```bash
colcon build --symlink-install --packages-select drone_interfaces mission_executor map_tools
ros2 launch map_tools harita_bringup.launch.py saglayici:=yerel   # çevrimdışı (simülasyon)
ros2 launch map_tools harita_bringup.launch.py saglayici:=osm     # OpenStreetMap (internet)
ros2 launch map_tools harita_bringup.launch.py saglayici:=google  # GOOGLE_MAPS_API_KEY gerekir
```

Bu launch, Terminal 3'teki executor'ın yerine geçer (executor'ı kendisi başlatır).
Ayarlar: `ros2_ws/src/map_tools/config/harita.yaml` (arama yarıçapı 3 km, bulunan yer en çok
300 m uzakta olabilir, seyir irtifası 30 m). Bulunamayan / uzak / servis hatası olan komut
TÜMÜYLE reddedilir, drone kıpırdamaz. Elle sorgu: `ros2 launch ... places:=true` ve
`ros2 service call /map/find_nearest drone_interfaces/srv/FindNearest "{tur: 'hastane', enlem: 39.912, boylam: 32.808}"`.
Testler (ağa çıkmaz): `python3 -m pytest ros2_ws/src/map_tools/test`.

### 4. Mobil Telsiz Uygulaması (`mobil/` + `mobile_bridge`)

Telefon (Flutter, `mobil/`) yalnızca arayüzdür; bilgisayardaki telsiz köprüsüne bağlanır:

```bash
ros2 launch mobile_bridge telsiz.launch.py     # terminale ws://<IP>:8765/telsiz?token=... basar
```

Uygulamada sağ üst menü → *Sunucu adresi* → o satırı gir. İnternet yokken ses köprüdeki
Whisper'la yazıya çevrilir; ACİL DUR doğrudan yürütücüye gider; komut vermiş telefonun
bağlantısı koparsa drone durdurulur. Ayrıntı: [mobil/BACKEND_BAGLANTISI.md](mobil/BACKEND_BAGLANTISI.md).

---

## 🔮 Sıradaki Aşama: FAZ 2 (LLM & Ses Kontrolü)
* Mikrofon / Whisper STT ses tanıma katmanı.
* LLM Function Calling ile serbest metinden `CommandList` JSON üretimi.
* `llm_commander_node` köprüsü ile iki yönlü canlı sesli kontrol.
