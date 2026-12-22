# LLM test ajanı

Türkçe komut çözücüyü (`llm/04_komut_cozucu.py`) eğitimde ve eski testlerde geçmeyen cümlelerle canlı zincirde ölçer.
Sonuçların yorumu: [docs/LLM_TEST_RAPORU.md](../../docs/LLM_TEST_RAPORU.md).

| Dosya | İçerik |
|---|---|
| `sorular.jsonl` | Elle yazılmış cümleler ve beklenen adımlar |
| `sorular.sha256` | Etiketlerin modelden önce dondurulduğunun kaydı; değişirse koşum başlamaz |
| `calistir.py` | Yenilik denetimi, koşum, puanlama |
| `kok_neden.jsonl` | Aktif modelin hatalarının incelenmiş kök nedenleri |
| `sondalar.jsonl` | Kök neden için düzeltilmiş girdilerle karşı-deneyler |
| `oneri_denemesi.py` | Genişletilmiş koruma ve virgül kuralı prototipleri (üretim koduna dokunmaz) |
| `rapor_denetle.py` | Rapordaki sayıları ham dosyalardan bağımsız olarak yeniden hesaplar |
| `sonuclar/` | Ham koşumlar (`kosum_*.jsonl`), koşum bilgisi (`*.meta.json`), `ozet.json`, `puanlar.jsonl` |

## Çalıştırma

`requests` kurulu bir Python gerekir (`/usr/bin/python3`). 8080 portu boş olmalı; betik sunucuyu
`baslat_llm_server.sh` ile aynı parametrelerle kendisi açar ve yalnız kendi açtığını kapatır.

```bash
cd llm/test_ajani
/usr/bin/python3 calistir.py yenilik
/usr/bin/python3 calistir.py kos --etiket faz6_1 --mod tam_hat
/usr/bin/python3 calistir.py kos --etiket faz6_1 --mod hizli_yolsuz
/usr/bin/python3 calistir.py kos --etiket faz5 --mod tam_hat --yama 1 --model ../../models/Qwen3-0.6B_FT_faz5_yedek.Q8_0.gguf
/usr/bin/python3 calistir.py ozet
```

`sonuclar/` düzeltme öncesi kodun sonuçlarını tutar ve rapor bunlara dayanır. Düzeltilmiş kodu ölçerken farklı bir
`--etiket` verin (örneğin `faz6_1_duzeltme`), yoksa bu dosyaların üzerine yazılır. `kimlik`, `dagilim_ici` ve `sonda`
işleri de vardır: `calistir.py --help`.

Yeni cümle eklerken: `sorular.jsonl`'ye yaz, `yenilik` temiz geçene kadar değiştir, eski `sorular.sha256`'yı
kaldırıp `dondur` çalıştır, sonra koş. Koşumdan sonra etiketi modele uydurma.

## Modlar

- `tam_hat`: canlı varsayılanlar (normalize, acil, hızlı yol, yer rehberi, LLM, koruma).
- `hizli_yolsuz`: yalnız hızlı yol regex'i kapalı. Normalize, acil kelime, yer rehberi, sohbet listesi ve koruma açık kalır.

İki modda da çözücünün kendi önbelleği kapalıdır (`onbellek_boyutu=0`). llama-server'ın istem önbelleği canlıdaki gibi açıktır.

## Puanlama

Çıktı, `beklenen` ya da `alternatifler`den biriyle adım adım aynıysa doğrudur. Sayı toleransı 0,011, koordinat
toleransı 1e-6. Rehberdeki bir yer için `yere_git` ile o yerin koordinatı eş sayılır. `mugla` satırları ana sayılara girmez.

| Sınıf | Anlamı |
|---|---|
| `yanlis_kabul` | Hiçbir komut beklenmezken hareket komutu üretildi (tehlikeli) |
| `yanlis_yurutme` | Komut bekleniyordu, hareket içeren farklı bir liste üretildi (tehlikeli) |
| `yanlis_red` | Geçerli komut boş döndü |
| `yanlis_kabul_hareketsiz`, `yanlis_hareketsiz` | Yanlış ama yalnız dur / bekle / hız içeriyor |
| `tasarim_geregi_dur` | Cümlede acil kelime masum geçti, drone tasarım gereği durdu (tam eşleşmede yine yanlış sayılır) |

## Kör test ve simülasyon (22 Aralık 2026)

- `kor_test/`: düzeltmeleri görmeyen ayrı bir ajanın yazdığı 200 cümle; düzeltmeler ölçülmeden önce kilitlendi. `eski` = düzeltme
  öncesi kod, `yeni` = düzeltme sonrası; model aynı. Set artık görüldü: sonraki düzeltmeler için yeni set yazılmalı.
  Koşmak için: `TEST_DIZINI=kor_test /usr/bin/python3 calistir.py kos --etiket <yeni_ad>`, sonra aynı değişkenle `ozet`.
- `simulasyon/kos.sh`: PX4 + Gazebo (ekransız) + model + yürütücü + parser'ı açar, 9 cümle gönderir, yalnız kendi açtıklarını
  kapatır. Kayıt: `simulasyon/sonuc_2026-12-22.log`.
