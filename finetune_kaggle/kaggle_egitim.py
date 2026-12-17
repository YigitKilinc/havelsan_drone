# drone komut modeli - faz 5 fine-tune (kaggle, unsloth)


# hücre 1 - kurulum
import subprocess
import sys


def sh(komut):
    print("$", komut)
    subprocess.run(komut, shell=True, check=True)


sh(f'{sys.executable} -m pip install --no-cache-dir '
   '"unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"')
sh(f"{sys.executable} -m pip install --no-cache-dir --no-deps "
   "trl peft accelerate bitsandbytes")


# hücre 2 - faz 5 veri setini GitHub'dan çek (data_faz5: eski komutlar + yere_git)
import json
import os
import urllib.request

KISA_SISTEM_PROMPT = "Drone komutunu JSON'a çevir."
VERI_DIZIN = "/tmp/data_faz5"
TABAN_URL = "https://raw.githubusercontent.com/atobasgan/drone/main/finetune/data_faz5"

os.makedirs(VERI_DIZIN, exist_ok=True)
for dosya in ("train.jsonl", "val.jsonl"):
    urllib.request.urlretrieve(f"{TABAN_URL}/{dosya}", f"{VERI_DIZIN}/{dosya}")

with open(f"{VERI_DIZIN}/train.jsonl", "r", encoding="utf-8") as f:
    train_verisi = [json.loads(line) for line in f if line.strip()]

with open(f"{VERI_DIZIN}/val.jsonl", "r", encoding="utf-8") as f:
    val_verisi = [json.loads(line) for line in f if line.strip()]

# sistem promptu ve faz 5 yere_git örnekleri doğrulaması
assert train_verisi[0]["messages"][0]["content"] == KISA_SISTEM_PROMPT, train_verisi[0]["messages"][0]
yere_git_sayisi = sum('"yere_git"' in o["messages"][2]["content"] for o in train_verisi)
assert yere_git_sayisi > 0, "Faz 5 yere_git örnekleri bulunamadı!"

print(f"✅ Eğitim verisi (train): {len(train_verisi)} örnek (yere_git içeren: {yere_git_sayisi})")
print(f"✅ Doğrulama verisi (val): {len(val_verisi)} örnek")
print("\n--- İLK ÖRNEK KONTROLÜ ---")
print("System   :", train_verisi[0]["messages"][0]["content"])
print("User     :", train_verisi[0]["messages"][1]["content"])
print("Assistant:", train_verisi[0]["messages"][2]["content"])


# hücre 3 - Qwen3-0.6B ve LoRA adaptörünü yükle
from unsloth import FastLanguageModel

max_seq_length = 256
dtype = None  # T4'te float16, ampere+'ta bfloat16 otomatik seçilir
load_in_4bit = False  # 0.6B zaten çok küçük (~1.2 gb); 16-bit LoRA daha yüksek doğruluk verir

print("⏳ Qwen3-0.6B modeli Kaggle GPU belleğine yükleniyor...")
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="Qwen/Qwen3-0.6B",
    max_seq_length=max_seq_length,
    dtype=dtype,
    load_in_4bit=load_in_4bit,
)

model = FastLanguageModel.get_peft_model(
    model,
    r=16,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                    "gate_proj", "up_proj", "down_proj"],
    lora_alpha=16,
    lora_dropout=0,
    bias="none",
    use_gradient_checkpointing="unsloth",
    random_state=42,
)

model.print_trainable_parameters()
print("✅ Model ve LoRA adaptörü eğitime hazır!")


# hücre 4 - veriyi Qwen3 sohbet şablonuna çevir (enable_thinking=False)
from datasets import Dataset


def ornekleri_hazirla(satirlar):
    metinler = []
    for s in satirlar:
        m = s["messages"]
        # llama-server (--reasoning off) ile birebir aynı şablon
        prompt = tokenizer.apply_chat_template(
            m[:2],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        metinler.append({"text": prompt + m[2]["content"] + "<|im_end|>"})
    return Dataset.from_list(metinler)


train_dataset = ornekleri_hazirla(train_verisi)
val_dataset = ornekleri_hazirla(val_verisi)

print(f"✅ Eğitim seti hazır   : {len(train_dataset)} örnek")
print(f"✅ Doğrulama seti hazır: {len(val_dataset)} örnek")
print("\n--- MODELİN GÖRECEĞİ BİÇİM (ÖRNEK 1) ---")
print(train_dataset[0]["text"])


# hücre 5 - eğitim (yalnızca json cevabında kayıp + en iyi val checkpoint)
from trl import SFTConfig, SFTTrainer
from unsloth import is_bfloat16_supported
from unsloth.chat_templates import train_on_responses_only

trainer = SFTTrainer(
    model=model,
    tokenizer=tokenizer,
    train_dataset=train_dataset,
    eval_dataset=val_dataset,
    args=SFTConfig(
        dataset_text_field="text",
        max_length=max_seq_length,
        per_device_train_batch_size=8,
        gradient_accumulation_steps=2,  # efektif yığın boyutu = 16
        warmup_steps=29,  # ~580 adımın %5'i
        num_train_epochs=2,
        learning_rate=2e-4,
        fp16=not is_bfloat16_supported(),
        bf16=is_bfloat16_supported(),
        logging_steps=25,
        eval_strategy="steps",
        eval_steps=100,
        save_strategy="steps",
        save_steps=100,
        save_total_limit=1,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        optim="adamw_8bit",
        weight_decay=0.0,
        lr_scheduler_type="linear",
        seed=42,
        output_dir="/tmp/egitim_checkpoints",
        report_to="none",
    ),
)

# kayıp (loss) <think></think> bloğunu da atlayıp yalnızca json cevabında hesaplansın
trainer = train_on_responses_only(
    trainer,
    instruction_part="<|im_start|>user\n",
    response_part="<|im_start|>assistant\n<think>\n\n</think>\n\n",
)

# maskeleme doğrulaması (eğitilen kısım sadece json + <|im_end|> olmalı)
ornek_etiket = [t for t in trainer.train_dataset[0]["labels"] if t != -100]
assert ornek_etiket, "Maskeleme hatası: tüm etiketler -100 oldu!"
print("🎯 Maskelenmeyen (kayıp hesaplanan) hedef:", tokenizer.decode(ornek_etiket))

print("🚀 Eğitim başlıyor (T4 GPU'da yaklaşık 8-10 dakika sürer)...")
egitim_sonucu = trainer.train()
print(f"\n✅ Eğitim tamamlandı! Süre: {egitim_sonucu.metrics['train_runtime'] / 60:.1f} dakika")


# hücre 6 - canlı test (normal komutlar + faz 5 yere_git + negatif)
FastLanguageModel.for_inference(model)


def test_et(cumle):
    mesajlar = [
        {"role": "system", "content": KISA_SISTEM_PROMPT},
        {"role": "user", "content": cumle},
    ]
    girdi = tokenizer.apply_chat_template(
        mesajlar,
        tokenize=True,
        add_generation_prompt=True,
        enable_thinking=False,
        return_tensors="pt",
    ).to("cuda")

    cikti = model.generate(
        input_ids=girdi,
        max_new_tokens=128,
        do_sample=False,
        use_cache=True,
    )
    cevap = tokenizer.decode(cikti[0][girdi.shape[1]:], skip_special_tokens=True)
    print(f"🗣️ Girdi : {cumle}")
    print(f"🤖 JSON  : {cevap}\n")


# not: eğitim verisi normalize edilmiştir; test cümleleri de normalize biçimde verilir
for cumle in (
    "50 m yüksel",
    "50 m'ye çık",
    "önce 20 m yüksel sonra sağa 90 ° dön ve 40 m ileri git",
    "en yakın hastaneye git",
    "anıtkabir'e git",
    "armada'ya git",
    "10 m yüksel sonra belgrad ormanı'na git",
    "100 m'ye çık sonra 5 saniye bekle ardından eve dön",
    "bugün hava çok güzel",
):
    test_et(cumle)


# hücre 7 - gguf (Q8_0) olarak dışa aktar ve kaggle output'u temiz tut
import glob
import shutil

# yedek LoRA adaptörünü ziple (isteğe bağlı, ~40 mb)
LORA_GECICI = "/tmp/drone_faz5_lora"
model.save_pretrained(LORA_GECICI)
tokenizer.save_pretrained(LORA_GECICI)
shutil.make_archive("/kaggle/working/drone-0.6b-faz5-lora", "zip", LORA_GECICI)

# gguf dönüşümü geçici /tmp klasöründe yapılır (/kaggle/working şişmesin)
HF_GECICI = "/tmp/drone_faz5_hf"
print("⏳ Model GGUF (Q8_0) formatına dönüştürülüyor (Unsloth arka planda llama.cpp kullanır)...")
model.save_pretrained_gguf(
    HF_GECICI,
    tokenizer,
    quantization_method="q8_0",
)

bulunanlar = sorted(set(
    glob.glob("/tmp/drone_faz5_hf*/**/*.gguf", recursive=True)
    + glob.glob("/tmp/drone_faz5_hf*/*.gguf")
    + glob.glob("/kaggle/working/**/*.gguf", recursive=True)
))
assert bulunanlar, "GGUF dosyası üretilemedi!"

HEDEF_GGUF = "/kaggle/working/Qwen3-0.6B_FT.Q8_0.gguf"
if os.path.abspath(bulunanlar[0]) != os.path.abspath(HEDEF_GGUF):
    shutil.move(bulunanlar[0], HEDEF_GGUF)
for temizlenecek in (
    HF_GECICI,
    f"{HF_GECICI}_gguf",
    LORA_GECICI,
    "/kaggle/working/drone_faz5_hf_gguf",
):
    shutil.rmtree(temizlenecek, ignore_errors=True)

sh("ls -lh /kaggle/working")
print(f"""
✅ HAZIR! Kaggle Output sekmesinden indir:
   {HEDEF_GGUF}

Bilgisayarda:
   Mevcut models/Qwen3-0.6B_FT.Q8_0.gguf dosyasını yedekle, yerine bu dosyayı koy
   ve ./llm/baslat_llm_server.sh ile sunucuyu yeniden başlat.
""")
