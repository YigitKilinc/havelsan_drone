# drone komut modeli - faz 6 fine-tune (kaggle / colab, unsloth)
# Asil betik: finetune/train/egit_faz6.py (veriyi sabit commit'ten indirir, SHA-256 ile dogrular,
# egitir, test raporu ve Q8_0 + Q4_K_M GGUF uretir). Bu dosya onu indirip calistirir.
# Kaggle: Settings -> Accelerator: GPU (T4 x2 / P100 / L4), Internet: On.


# hücre 1 - kurulum
import subprocess
import sys

subprocess.run(f'{sys.executable} -m pip install --no-cache-dir '
               '"unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git"', shell=True, check=True)
subprocess.run(f'{sys.executable} -m pip install --no-cache-dir --no-deps trl peft accelerate bitsandbytes',
               shell=True, check=True)


# hücre 2 - eğitim betiğini indir
import urllib.request

DEPO = 'YigitKilinc/havelsan_drone'
BETIK_REF = 'feat/faz6-dataset'  # main'e birlesince 'main' ya da sabit bir commit SHA'si
urllib.request.urlretrieve(f'https://raw.githubusercontent.com/{DEPO}/{BETIK_REF}/finetune/train/egit_faz6.py',
                           '/tmp/egit_faz6.py')
sys.path.insert(0, '/tmp')
import egit_faz6  # noqa: E402


# hücre 3 - eğit + ölç + GGUF (çıktılar /kaggle/working)
# 1.7B için: ['--model', 'Qwen/Qwen3-1.7B']    duman testi için: ['--hizli']
egit_faz6.main([])
