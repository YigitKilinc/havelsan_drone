# Görev: Faz 6 Kapsamlı Türkçe Drone Komut Veri Seti Üretimi, Ayrı Push ve Cloud Fine-Tune Hazırlığı

## 1. Bağlam ve Mevcut Durum Analizi
Önce şu konumdaki mevcut Faz 5 veri setini ve üretim/eğitim kodlarını incele:
- Repo / klasör: `https://github.com/YigitKilinc/havelsan_drone/tree/main/finetune` (yerelde `finetune/` ve `finetune_kaggle/`)
- Mevcut Faz 5 verileri: `finetune/data_faz5/` (`train.jsonl` [4629], `val.jsonl` [805], `test.jsonl` [964] ve `*_harita.jsonl`)
- Mevcut şema, normalizasyon ve eğitim dosyaları:
  - `finetune/ortak.py`
  - `finetune/data_gen/` (`sablonlar.py`, `cesitleme.py`, `ek_sablonlar.py`, `harita_sablonlari.py`, `negatifler.py`, `stt_gurultusu.py`, `kontrol.py`, `uret.py`, `uret_harita.py`)
  - `ros2_ws/src/command_parser/command_parser/{normalize.py, schema.py, harita_komutlari.py, prompt.py}`
  - `llm/01_llm_prompt_ve_parametreler.py`
  - `finetune_kaggle/kaggle_egitim.py`

**Çözülmesi gereken temel problemler:**
1. Canlı testte çok adımlı komutta yönsüz `"ilerle"` ifadesi (ör. `"30 metre ileri git sonra 15 metre geri gel sonra 90 derece sola dön ve 20 metre ilerle"`) model tarafından yanlış yöne (`yon: "geri"`) çevrildi; çünkü Faz 5 eğitim şablonlarında yön kelimesi olmadan kullanılan `"ilerle"` kalıpları ve 4–5 adımlı zincirler yok.
2. Eğitim verisini **cloud GPU** üzerinde eğiteceğimiz için örnek sayısı kısıtımız yok; hedefimiz `Qwen3-0.6B` (ve isteğe bağlı `1.7B`) modelinin gerçek saha/STT/telsiz kullanımında karşılaşabileceği **her türlü Türkçe komut senaryosunu** yüksek doğrulukla çözecek kapsamlı, temiz ve dengeli bir **Faz 6** veri seti oluşturmak.

---

## 2. Eski Faz 5 Verisindeki Bilinen Hataların Temizlenmesi (Birleştirme Öncesi)
Yeni veri seti **hem eski Faz 5 örneklerini hem de yeni üretilecek örnekleri tek sette** içerecek. Ancak eski Faz 5 verilerini devralmadan önce aşağıdaki doğrulanmış veri/üretim hatalarını düzelt (veya temizlenmiş kopya üzerinden üret):
- `finetune/data_gen/stt_gurultusu.py`: `cumle[0].upper()` Python'da Türkçe `'i'` → `'I'` → `tr_kucuk` sonrası `'ı'` yaptığı için bozulan örnekleri (`"ırtifa..."`, `"ıleri..."`, `"ın..."`) Türkçe büyük harf dönüşümüyle düzelt.
- `finetune/data_gen/harita_sablonlari.py`: `yonelme()` fonksiyonundaki iyelikli bileşik yer adı hatalarını (`gölbaşı'ya` → `gölbaşı'na`, `çayyolu'ya` → `çayyolu'na`, `hamamönü'ye` → `hamamönü'ne`) düzelt ve kesmesiz STT kopyalarında Türkçe ünsüz yumuşamasını (`alsancağa`, `kuzguncuğa`, `odakuleye`) destekle.
- `finetune/data_gen/cesitleme.py`: `'kalk ve {irtifa} metreye çık'` gibi çok adımlı cümlelerin tek adım (`kalk`) yerine tutarlı biçimde etiketlenmesini sağla.
- `normalize.py`: `"yüzde"` → `"100'de"`, `"bina"` → `"1000'a"`, `"bir beş"` → `"6"`, `"km/h"` → `"m h"` gibi normalizasyon hatalarının eğitim verisine sızmasını kontrol et ve temizle.

---

## 3. Yeni Üretilecek Kapsamlı Eğitim Verisi Senaryoları (Hedef: ~20.000 – 35.000+ Yüksek Kaliteli Eğitim Örneği)
Üretim deterministik (sabit seed ile tekrar üretilebilir), şemaya %100 uyumlu ve gerçek `normalize()` çıktısı üzerinden yapılmalıdır. Şu kategorilerin tamamını kapsa:

1. **Yönsüz / Örtük Yönlü Hareket Kalıpları (Öncelikli):**
   - `"20 m ilerle"`, `"ilerle 30 m"`, `"50 m düz git"`, `"15 m düz ilerle"`, `"10 m devam et"`, `"düz devam et 25 m"`, `"öne 20 m git"`, `"önden 10 m ilerle"`, `"ileriye doğru 30 m devam et"` → `{"komut":"git_yon","yon":"ileri","metre":X}`
   - `"15 m gerile"`, `"20 m geri çekil"`, `"10 m geri gel"`, `"arkaya 15 m git"` → `{"komut":"git_yon","yon":"geri","metre":X}`
   - `"sağa 10 m kay"`, `"sola 15 m yanla"`, `"sağdan 20 m git"`, `"soldan 10 m ilerle"` → `sag` / `sol`
   - **Kritik zincir testleri:** Önceki adımda `geri`/`sol`/`kuzey` geçtikten hemen sonra yönsüz `"ilerle"` gelen 2–5 adımlı zincirler (`"30 m ileri git sonra 15 m geri gel sonra 90 ° sola dön ve 20 m ilerle"` benzeri yüzlerce farklı kombinasyon — yön sızıntısını (carry-over hallucination) tamamen kırmak için).

2. **Uzun ve Karmaşık Çok Adımlı Görev Zincirleri (2, 3, 4 ve 5 adım — `MAX_ADIM = 5`):**
   - Sadece 2–3 adım değil, **4 ve 5 adımlı** gerçekçi uçuş görevleri:
     - Kalkış → yükselme → dönüş → yönsüz ilerleme → bekleme / iniş
     - Yön değişimli kare/zigzag/devriye rotaları (`kuzey -> doğu -> güney -> batı`, `ileri -> sağa dön -> ilerle -> sola dön -> ilerle`)
     - Hız ayarı + hareket + yer/harita + bekleme + eve dönüş zincirleri
   - Türkçe bağlaç ve ulaç çeşitliliği: `önce ... sonra ...`, `... ve ...`, `... ardından ...`, `... ondan sonra ...`, `... sonrasında ...`, `... akabinde ...`, `... yapıp ...`, `... dönüp ...`, `... yükselip ...`, virgüllü/bağlaçsız seri konuşma (`"kalk 20 m yüksel 30 m ilerle sağa dön"`).

3. **Süreli Uçuş (`git_yon` + `saniye`) ve Adım Bazlı Hız (`hiz`) — Canlı Şema ile Tam Uyum:**
   - Önce şemada (`command_parser/schema.py` ve `llm/01_llm_prompt_ve_parametreler.py`) aktif olan tüm komut/alan sözleşmesini doğrula.
   - Süreli yön uçuşu: `"kuzeye 10 saniye uç"`, `"5 saniye ilerle"`, `"sağa 8 saniye git"`, `"15 saniye geri gel"` (eğer canlı şemada `saniye` aktifse).
   - Adıma özel hız vs kalıcı `hiz_ayarla` ayrımı: `"20 m ileri 6 m/s ile git sonra 5 m yüksel"` vs `"hızını 8 m/s yap sonra 50 m ilerle"` (km/saat → m/s normalize edilmiş halleri dahil).

4. **Zenginleştirilmiş Harita / Yer Komutları (`yere_git` vs `yakin_yere_git`):**
   - `yere_git` için yer adı havuzunu ciddi ölçüde genişlet (en az **200–300+ farklı yer adı**: Ankara/İstanbul/İzmir/Anadolu mahalleleri, kampüsler, kısaltmalar `ODTÜ`, `AŞTİ`, `İTÜ`, `TBMM`, `YHT`, çok kelimeli yerler, hastane/park/okul/cami/AVM/meydan/cadde/köprü/stadyum/fabrika/depo özel adları).
   - **Kritik ayrım örnekleri:**
     - Genel tür: `"en yakın hastaneye git"`, `"yakındaki eczaneye uç"` → `yakin_yere_git`
     - Özel ad (içinde tür kelimesi geçse bile!): `"gazi hastanesine git"`, `"şehir hastanesine uç"`, `"gençlik parkına git"`, `"atatürk lisesine git"` → `yere_git`
   - Tüm Türkçe çekim ekleri, kesmeli/kesmesiz STT çıktıları, ünsüz yumuşaması, devrik/günlük söyleyişler ve `yere_git` içeren 2–4 adımlı görevler.

5. **Göreli vs Mutlak İrtifa, Dönüş ve Koordinat Sınır Durumları:**
   - `"20 m yüksel"` (`yuksel`) vs `"20 m'ye çık"` / `"irtifayı 20 m yap"` (`irtifaya_cik`) vs `"20 m'ye kalk"` (`kalk`) ince ayrımları.
   - `"10 m alçal"` (`alcal`) vs `"10 m'ye in"` (`irtifaya_cik`) vs `"yere in"` (`in`).
   - Derecesiz dönüş (`"sağa dön"` → `90`), yarım/tam dönüş (`"arkana dön"` / `"geriye dön"` → `180`, `"sağa 45 ° dön"`), ondalıklı sayılar (`"2.5 m yüksel"`, `"1.5 saniye bekle"`), `git_koordinat` (irtifalı/irtifasız).

6. **Gerçekçi Türkçe Whisper STT Gürültüsü ve Konuşma Dili:**
   - Türkçe karakter düşmesi (`yuksel`, `saga`, `alcal`, `ilerle`, `don`), ek kaybı (`"sağ dön"`, `"kuzey 30 m git"`, `"anıtkabir git"`), yaygın STT yanlış duymaları (`ilerli`, `meter`, `soladın`, `yeniş yap`), dolgu/nezaket sözleri (`"şey"`, `"eee"`, `"lütfen"`, `"acaba"`, `"drone"`, `"hadi"`, `"birazcık"`), devrik cümleler (`"ilerle 20 m"`, `"yüksel 15 m sonra dön sola"`).

7. **Zorlu Negatifler (`bilinmiyor`) — Sayı/Yön Uydurmayı Engellemek İçin (%12–15 oranında):**
   - Eksik parametreli komutlar: `"ilerle"`, `"biraz ilerle"`, `"biraz yüksel"`, `"kuzeye git"`, `"dön"`, `"bekle"`, `"hızını ayarla"`, `"koordinata git"` → `bilinmiyor` (derecesiz sağa/sola dönüş hariç).
   - Drone dışı / desteklenmeyen komutlar: `"fotoğraf çek"`, `"videoyu başlat"`, `"kaydı durdur"`, `"kamerayı aşağı çevir"`, `"ışıkları aç"`, `"batarya yüzde kaç"`, `"anıtkabir ne kadar uzak"`, `"hava nasıl"`, `"merhaba nasılsın"`.
   - Yarım kalmış/bozuk STT parçaları: `"sonra 20"`, `"metre ileri"`, `"eee şey"`.
   - Çok adımlı cümlede tek bir adım anlamsız/eksikse temkinli kural gereği tüm cümlenin `bilinmiyor` olması.

---

## 4. Veri Biçimi, Kalite Kapıları ve Sızıntı (Leakage) Kontrolü
- **Chat-JSONL formatı** `finetune/ortak.py` ile birebir aynı olmalı:
  ```json
  {"messages": [{"role": "system", "content": "Drone komutunu JSON'a çevir."}, {"role": "user", "content": "<normalize_girdi>"}, {"role": "assistant", "content": "{\"adimlar\":[...]}"}], "meta": {"ham": "...", "kaynak": "...", "sablon": "...", "gurultu": "...", "komutlar": [...]}}
  ```
- **Zorunlu doğrulama kontrolleri (otomatik test ve rapor):**
  1. Her satır geçerli JSON ve aktif şemadan (`dogrula` / `dogrula_genis`) %100 geçmeli; `assistant` çıktısı tek satır, boşluksuz, gereksiz `.0` olmadan (`50.0` → `50`) olmalı.
  2. Her sayısal değer normalize edilmiş kullanıcı girdisinde gerçekten geçmeli (uydurma sayı = 0; yalnızca derecesiz dönüşte `90` istisnası).
  3. **Sıfır sızıntı (Zero Leakage):**
     - `train`, `val` ve `test` arasında **sıfır ortak normalize cümle**.
     - Şablon bazında ayrık bölme ve `yere_git` yer adlarında `train`/`val`/`test` tamamen ayrık kümeler.
     - Elle yazılmış dış test setleri (`recordings/cumleler.jsonl`, `ros2_ws/src/command_parser/data/metin_test_seti.jsonl`) eğitim verisine **asla** girmemeli.
  4. **Eski + Yeni Birleştirme:** Mevcut Faz 5 (`data_faz5`) örneklerinin temizlenmiş tamamı + yeni üretilen kapsamlı Faz 6 örnekleri tek birleşik `train.jsonl`, `val.jsonl`, `test.jsonl` setinde toplanmalı; ayrıca hangi örneklerin eski Faz 5, hangilerinin yeni Faz 6 olduğu `meta` alanında izlenebilir olmalı ve detaylı `dagilim.md` raporu üretilmeli.

---

## 5. Git / Ayrı Push ve Cloud Eğitim (Fine-Tune) Çıktıları
1. **Ayrı klasör ve ayrı dal/push:**
   - Eski `finetune/data_faz5/` klasörüne dokunmadan yeni veri setini ayrı bir klasörde (ör. `finetune/data_faz6/` veya ayrı üretim modülüyle) oluştur.
   - Değişiklikleri ayrı bir git dalında (ör. `feat/faz6-dataset`) temiz commit mesajıyla push'lamaya hazırla (veya izin verdiğimde doğrudan push'la).
2. **Cloud Eğitim Betiği Güncellemesi (`finetune_kaggle/kaggle_egitim.py` veya yeni `kaggle_egitim_faz6.py`):**
   - Yeni birleşik `data_faz6` (`train.jsonl`, `val.jsonl`, `test.jsonl`) dosyalarını sabit commit SHA veya doğrulanmış URL'den çeksin.
   - `Qwen/Qwen3-0.6B` (ve parametreyle `Qwen/Qwen3-1.7B` seçeneği) için Unsloth 16-bit LoRA, `enable_thinking=False`, `train_on_responses_only` (`response_part="<|im_start|>assistant\n<think>\n\n</think>\n\n"`) yapısını korusun.
   - Büyüyen veri setine (20k–35k+ örnek) uygun hiperparametreleri (ör. `max_seq_length=384` — 5 adımlı zincirler kesilmesin diye, uygun `warmup_ratio=0.05`, cosine lr scheduler, `eval_steps`/`save_steps`, `load_best_model_at_end=True`) ayarlasın.
   - Eğitim sonunda otomatik olarak:
     - Canlı doğrulama örneklerinde yönsüz `"ilerle"`, 4–5 adımlı karşıt yönlü zincirler, `yere_git` vs `yakin_yere_git`, `bilinmiyor` testlerini çalıştırsın,
     - `test.jsonl` üzerinde tam doğruluk (exact match) + hata türü dökümü çıkarsın,
     - Hem `Q8_0` hem `Q4_K_M` GGUF çıktılarını üretsin.

---

## 6. Teslim Edilecekler
1. Veri üretim betikleri + düzeltilen `data_gen` hataları + doğrulama testleri (`pytest` ile tümü yeşil).
2. Birleşik Faz 6 veri seti (`train.jsonl`, `val.jsonl`, `test.jsonl`) + detaylı `dagilim.md` (eski/yeni oranları, komut dağılımı, adım sayısı dağılımı, negatif oranı, sızıntı kontrol sonucu).
3. Güncellenmiş Cloud/Kaggle eğitim betiği (`finetune_kaggle/kaggle_egitim_faz6.py`).
4. Ayrı branch / push özeti ve eğitim sonrası beklenen test komutları.
