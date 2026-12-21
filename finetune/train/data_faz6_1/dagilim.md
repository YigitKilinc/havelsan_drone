# Faz 6.1 veri seti dağılımı

Üreten: `python3 -m finetune.data_gen.faz6_1.uret` (tohum 42, ölçek 1.0). Ayrıntılı ölçüler: `quality_report.json`. Sentetik veridir; gerçek kullanıcı verisi içermez (`noise_source` hiçbir satırda `real_stt` değil).

### Boyut

| bölüm | Faz 6.1 | Faz 6 |
|---|---|---|
| train | 40766 | 32365 |
| val | 4126 | 3467 |
| test | 4993 | 4204 |
| toplam | 49885 | 40036 |

### Kaynak faz

| faz | satır |
|---|---|
| faz5 | 5882 |
| faz6_1 | 44003 |

### Adım düzeyinde komut

| komut | train | val | test |
|---|---|---|---|
| alcal | 2697 | 333 | 323 |
| bekle | 3154 | 294 | 488 |
| don | 7867 | 713 | 848 |
| dur | 326 | 39 | 33 |
| eve_don | 1998 | 194 | 217 |
| git_koordinat | 1081 | 149 | 135 |
| git_yon | 32750 | 3025 | 3710 |
| hiz_ayarla | 1940 | 147 | 229 |
| in | 1785 | 170 | 218 |
| irtifaya_cik | 2994 | 311 | 392 |
| kalk | 5291 | 504 | 638 |
| yakin_yere_git | 2368 | 216 | 311 |
| yere_git | 7016 | 668 | 863 |
| yuksel | 3579 | 444 | 665 |

### git_yon yönü (tüm bölümler)

| yön | adım | Faz 6.1 | Faz 6 % |
|---|---|---|---|
| ileri | 12887 | %32.6 | 52.1 |
| geri | 5957 | %15.1 | 14.2 |
| sag | 3558 | %9.0 | 5.9 |
| sol | 3504 | %8.9 | 5.4 |
| guney | 3459 | %8.8 | 5.8 |
| bati | 3411 | %8.6 | 5.5 |
| kuzey | 3388 | %8.6 | 5.5 |
| dogu | 3321 | %8.4 | 5.6 |

### don yönü

| yön | adım |
|---|---|
| sag | 4456 |
| sol | 4972 |

### Adım sayısı

| adım | train | val | test |
|---|---|---|---|
| 1 | 22211 | 2381 | 2770 |
| 2 | 5273 | 522 | 687 |
| 3 | 5743 | 517 | 639 |
| 4 | 4724 | 458 | 588 |
| 5 | 2815 | 248 | 309 |

### Negatif oranı

| bölüm | Faz 6.1 | Faz 6 |
|---|---|---|
| train | %19.9 | %13.0 |
| val | %20.4 | %13.7 |
| test | %17.8 | %13.0 |

### Negatif kategorisi

| kategori | satır |
|---|---|
| bozuk_zincir | 1953 |
| self_correction | 898 |
| faz6_eksik | 852 |
| negation | 836 |
| faz6_desteklenmeyen | 768 |
| faz6_yarim | 452 |
| contradictory_command | 427 |
| cancellation | 417 |
| question | 398 |
| reported_speech | 353 |
| irrelevant_numeric_expression | 327 |
| past_tense | 269 |
| conditional | 248 |
| ambiguous_command | 236 |
| incomplete_speech | 218 |
| sohbet | 212 |
| hypothetical | 201 |
| command_discussion | 151 |
| eksik | 128 |
| yarim | 125 |
| context_dependent | 121 |
| desteklenmeyen | 119 |
| ek | 39 |
| belirsiz_bekle | 35 |
| faz5 | 30 |
| harita | 27 |

### Gürültü oranı (meta.gurultu dolu)

|  | Faz 6.1 | Faz 6 |
|---|---|---|
| pozitif | %22.6 | %16.8 |
| negatif | %24.3 | %0.0 |

### noise_source

| kaynak | satır |
|---|---|
| none | 38254 |
| synthetic | 11432 |
| synthetic_tts_stt | 199 |

### Sızıntı (bölümler arası; 9 genelleme ölçüsüdür)

| seviye | değer |
|---|---|
| 1_ham | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 2_normalize | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 3_maske | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 4_aile | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 8_yakin_kopya | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 4_sablon_ailesi | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 5_parent_id | {"train": 0, "val": 0, "test": 0} |
| 6_kardes | {"farkli_bolumde_kardes_grubu": 0} |
| 7_yer_adi_kanonik | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 7_yer_adi_grup | {"train∩val": 0, "train∩test": 0, "val∩test": 0} |
| 9_komut_dizisi | {"val": {"cok_adimli": 1745, "trainde_gorulmemis_dizi_satiri": 724, "gorulmemis_oran": 0.4149, "benzersiz_dizi": 1009, "trainde_olmayan_benzersiz_dizi": 557}, "test": {"cok_adimli": 2223, "trainde_gorulmemis_dizi_satiri": 867, "gorulmemis_oran": 0.39, "benzersiz_dizi": 1238, "trainde_olmayan_benzersiz_dizi": 651}} |
| 10_el_yazisi | {"train": 0, "val": 0, "test": 0} |
| 10_eval_setleri | {"test_negation": {"train_val_normalize": 0, "train_val_maske": 0}, "test_correction": {"train_val_normalize": 0, "train_val_maske": 0}, "test_contradiction": {"train_val_normalize": 0, "train_val_maske": 0}, "test_safety": {"train_val_normalize": 0, "train_val_maske": 0}, "test_unseen_chain": {"train_val_normalize": 0, "train_val_maske": 0}, "test_numeric": {"train_val_normalize": 0, "train_val_maske": 0}, "test_hard_negative": {"train_val_normalize": 0, "train_val_maske": 0}, "test_stt_noise": {"train_val_normalize": 0, "train_val_maske": 0}} |

### Üretimde atılan (ilk 30 neden)

| neden | satır |
|---|---|
| faz6_1: tekrar | 6041 |
| gurultu: guvenli kopya uretilemedi | 893 |
| sizinti [4 sablon ailesi] faz5 | 251 |
| sizinti [4/8 aile-yakin kopya] faz6_1 | 184 |
| sizinti [4/8 aile-yakin kopya] faz5 | 123 |
| faz6_1: elle yazilmis test setinde var | 103 |
| faz6_1: sayi cumlede yok | 46 |
| sizinti [3 maske] faz5 | 46 |
| faz6_1: baska bolumde var | 42 |
| faz5: tekrar | 27 |
| faz5: baska bolumde var | 22 |
| faz5 anlam [ek]: komut kaniti yok: irtifaya_cik | 13 |
| faz5 anlam [ek]: komut kaniti yok: kalk | 6 |
| sizinti [3 maske] faz6_1 | 6 |
| faz5 anlam [ek]: dur politikasi (kanit yok ya da yalniz bekle) | 4 |
| faz5 anlam [ek]: komut kaniti yok: eve_don | 3 |
| faz5 anlam [ek]: komut kaniti yok: alcal | 3 |
| faz5 anlam [cesitleme]: dur politikasi (kanit yok ya da yalniz bekle) | 2 |
| faz5 anlam [ek]: yon kaniti yok: git_yon.geri | 2 |
| faz5 anlam [ek]: komut kaniti yok: yakin_yere_git | 2 |
| faz5 anlam [ek]: yon kaniti yok: don.sag | 2 |
| faz5 anlam [ek]: yon kaniti yok: git_yon.guney | 2 |
| faz6_1: etikette olmayan sayi | 2 |
| faz5 anlam [ek]: yon kaniti yok: git_yon.ileri | 1 |
| faz5 anlam [ek]: yan cumle hizasi: yuksel 86 | 1 |
| faz5 anlam [ek]: komut kaniti yok: bekle | 1 |
| faz5 anlam [ek]: yan cumle hizasi: irtifaya_cik 80 | 1 |
| faz5 anlam [ek]: goreli etiket ama mutlak ifade (m'ye) | 1 |
| faz5 anlam [ek]: yan cumle hizasi: irtifaya_cik 15 | 1 |
| faz5 anlam [ek]: yan cumle hizasi: yuksel 146 | 1 |

### Faz 5 düzeltmeleri

| düzeltme | satır |
|---|---|
| bekle_dur | 6 |
| buyuk_i | 40 |
| kalk_cik | 17 |
| normalize | 85 |
| yonelme | 39 |

### Fiziksel akış bayrağı (meta.fiziksel_supheli)

| faz: bayrak | satır |
|---|---|
| faz5: ardisik_don | 11 |
| faz5: eve_don_sonrasi | 148 |
| faz5: havada_kalk | 89 |
| faz5: in_sonrasi_hareket | 98 |

### evaluation_sets

| set | madde |
|---|---|
| test_negation | 36 |
| test_correction | 25 |
| test_contradiction | 20 |
| test_safety | 29 |
| test_unseen_chain | 20 |
| test_numeric | 24 |
| test_hard_negative | 35 |
| test_stt_noise | 29 |

### Kabul kapıları

| kapı | değer | sonuç |
|---|---|---|
| gecersiz_jsonl | 0 | GEÇTİ |
| cevap_json_ve_sema_hatasi | 0 | GEÇTİ |
| bolum_ici_tekrar | 0 | GEÇTİ |
| celiskili_etiket_normalize | 0 | GEÇTİ |
| celiskili_etiket_maske | 0 | GEÇTİ |
| meta_uyumsuz | 0 | GEÇTİ |
| sizinti_toplam_seviye_1_8_10 | 0 | GEÇTİ |
| anlam_kapisi_hatasi | 0 | GEÇTİ |
| yeni_zincirde_fiziksel_supheli | 0 | GEÇTİ |
| canli_koruma_reddi | 0 | GEÇTİ |
| eval_acil_yol_tutarsiz | 0 | GEÇTİ |
| eval_madde_sorunu | 0 | GEÇTİ |
| negatif_orani_train | 0.199 | GEÇTİ |
| git_yon_ileri_yuzde | 32.6 | GEÇTİ |
| max_karakter | 199 | GEÇTİ |
