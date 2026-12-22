"""Egitim orneklerinin GERCEK token uzunlugu (Qwen3 sohbet sablonu, enable_thinking=False)

    # 1) llama.cpp sunucusu ile (depodaki GGUF'un tokenizer'i; internet gerekmez)
    llm/llama.cpp/build/bin/llama-server -m models/Qwen3-0.6B-Q8_0.gguf --port 8099 &
    python3 -m finetune.data_gen.faz6_1.token_uzunlugu finetune/train/data_faz6_1 --llama-url http://127.0.0.1:8099
    # 2) HF tokenizer ile (transformers kuruluysa ve model yerelde/onbellekteyse)
    python3 -m finetune.data_gen.faz6_1.token_uzunlugu finetune/train/data_faz6_1 --hf-model unsloth/Qwen3-0.6B
    # 3) ikisi de yoksa: kaba vekil (karakter/3.0) -- GERCEK SAYI DEGILDIR, ciktida 'yontem' yazar

Sablon metni egit_faz6.py'deki ile aynidir: system + user + assistant (<think>\\n\\n</think>\\n\\n onekli).
Cikti: bolum basina p50/p95/p99/max tam ornek tokeni, cevap tokeni ve max_seq_length / max_new_tokens asimi.
"""
import argparse
import json
import os
import statistics
import urllib.request

SABLON = ('<|im_start|>system\n{s}<|im_end|>\n<|im_start|>user\n{u}<|im_end|>\n'
          '<|im_start|>assistant\n<think>\n\n</think>\n\n{a}<|im_end|>\n')
CEVAP = '{a}<|im_end|>'


def _llama_sayac(url):
    def say(metin):
        istek = urllib.request.Request(url.rstrip('/') + '/tokenize', method='POST',
                                       data=json.dumps({'content': metin, 'parse_special': True}).encode(),
                                       headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(istek, timeout=30) as r:
            return len(json.loads(r.read())['tokens'])
    return say


def _hf_sayac(model):
    from transformers import AutoTokenizer  # isteğe bağlı bağımlılık
    tok = AutoTokenizer.from_pretrained(model)
    return lambda metin: len(tok(metin, add_special_tokens=False)['input_ids'])


def _istatistik(x):
    s = sorted(x)
    return {'n': len(s), 'p50': s[len(s) // 2], 'p95': s[int(len(s) * 0.95)], 'p99': s[int(len(s) * 0.99)],
            'max': s[-1], 'ortalama': round(statistics.fmean(s), 1)}


def olc(dizin, say, max_seq_length=384, max_new_tokens=192, dosyalar=('train', 'val', 'test')):
    sonuc = {}
    for ad in dosyalar:
        yol = os.path.join(dizin, f'{ad}.jsonl')
        if not os.path.exists(yol):
            continue
        tam, cevap, asan, cevap_asan = [], [], [], 0
        with open(yol, encoding='utf-8') as f:
            for satir in f:
                m = json.loads(satir)['messages']
                n = say(SABLON.format(s=m[0]['content'], u=m[1]['content'], a=m[2]['content']))
                c = say(CEVAP.format(a=m[2]['content']))
                tam.append(n)
                cevap.append(c)
                if n > max_seq_length:
                    asan.append(m[1]['content'])
                cevap_asan += c > max_new_tokens
        sonuc[ad] = {'tam_ornek': _istatistik(tam), 'cevap': _istatistik(cevap),
                     f'max_seq_length_{max_seq_length}_asan': len(asan), 'asan_ornek': asan[:5],
                     f'max_new_tokens_{max_new_tokens}_asan_cevap': cevap_asan}
    return sonuc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dizin')
    ap.add_argument('--llama-url')
    ap.add_argument('--hf-model')
    ap.add_argument('--max-seq-length', type=int, default=384)
    ap.add_argument('--max-new-tokens', type=int, default=192)
    ap.add_argument('--json', help='sonucu bu dosyaya yaz')
    args = ap.parse_args(argv)
    if args.llama_url:
        say, yontem = _llama_sayac(args.llama_url), f'llama.cpp /tokenize ({args.llama_url})'
    elif args.hf_model:
        say, yontem = _hf_sayac(args.hf_model), f'transformers AutoTokenizer ({args.hf_model})'
    else:
        say, yontem = (lambda metin: int(len(metin) / 3.0) + 1), 'VEKIL: karakter/3.0 (gercek token sayisi degil)'
    sonuc = {'yontem': yontem, 'sablon': 'Qwen3 chat, enable_thinking=False', **olc(
        args.dizin, say, args.max_seq_length, args.max_new_tokens)}
    metin = json.dumps(sonuc, ensure_ascii=False, indent=1)
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            f.write(metin + '\n')
    print(metin)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
