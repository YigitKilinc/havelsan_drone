#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""acil_kelimeler.py: acil durdurma kuralının kaynağı

Sıra: masum söz silinir -> acil kelime ya da güçlü kalıp -> tek başına söz -> zayıf kalıp
(cümlede başka komut yoksa). Şüphede durma tarafı seçilir.
ROS paketi llm/ klasörüne bağımlı olmasın diye kural fast_path.py'de kopyadır: birini değiştirirsen
diğerini de değiştir (llm/test/test_acil_ifadeler.py eşitliği denetler).
"""

import re
import unicodedata

# --- ACİL KURAL BAŞI (llm/acil_kelimeler.py ile command_parser/fast_path.py'de birebir aynı; testle denetlenir)
ACIL_KELIMELER = frozenset({
    'dur', 'durun', 'durunuz', 'dursun', 'dursana', 'dursanıza', 'dursan', 'duralım', 'duruver',
    'durmalısın', 'durmalısınız', 'durmazsan', 'durmuyorsun', 'durmadın',
    'durdur', 'durdurun', 'durdurunuz', 'durdursun', 'durdursana', 'durduralım', 'durduruver',
    'stop', 'istop', 'halt', 'freeze', 'abort', 'cancel', 'brake', 'emergency', 'mayday',
    'acil', 'imdat',
    'iptal', 'ipta',  # 'ipta', 'kapırdama': whisper'ın gerçek hataları
    'vazgeç', 'vazgec',
    'fren', 'frenle', 'frenleyin', 'frenlesin', 'frenlesene', 'frenleyelim',
    'kıpırdama', 'kıpırdamayın', 'kıpırdanma', 'kapırdama', 'kımıldama', 'kımıldamayın', 'kımıldanma',
})

# Aşağıdaki kalıplar _sade() çıktısına uygulanır: küçük harf, aksansız, çift harfsiz ("bassana" -> "basana")

# acil kelime içeren ama kesin masum sözler: yalnız bu söz silinir, cümlenin kalanına yine bakılır
_MASUM = re.compile(
    r'\b(?:dur durak (?:bilm|yok|deme|tanima)\w*|iptal etme(?:yin|yiniz)?|fren yapma(?:yin|yiniz)?'
    r'|fren mesafe\w*|acil servis\w*)\b')

# kesilecek/bırakılacak şey hareket olmalı: "bağlantıyı kes", "yükü bırak" acil değil
_HAREKET_ADI = (r'(?:hareket(?:i|ini|leri|lerini)|(?:hareket et|git|ilerle|in|yuksel|don)meyi'
                r'|(?:uc|alcal|tirman|kalk)mayi|(?:ucus|donus)u(?:nu)?|(?:gidis|yukselis|alcalis|inis)i(?:ni)?'
                r'|motor(?:u|lari|larini)|gazi|hizi(?:ni)?|gorevi(?:ni)?|manevrayi)')
_KES = r'kes(?:iver|ene|elim)?'
_BIRAK = r'birak(?:in|sana|iver)?'
_FREN_BAS = r'(?:bas|asil|cek|yuklen|dokun)(?:in|sana|ana|iver)?'

# cümlede başka ne olursa olsun durdurur
_GUCLU = re.compile(r'\b(?:' + '|'.join((
    r'(?:acil|hemen)?(?:dur){1,}(?:un)?', r'(?:stop)+',  # bitişik yazım: "durdurdur", "acildur"
    r'dur(?:dur)?(?:ur|abilir) (?:musun|misin|musunuz|misiniz|muyuz|miyiz)', r'durmaz mi(?:sin|siniz)',
    r'dur(?:dur)?man(?:iz)? (?:lazim|gerek|gerekiyor|gerekli|sart)',
    r'dur(?:dur)?mani(?:zi)? (?:istiyorum|rica|emrediyorum)', r'durmak zorundasin',
    rf'{_HAREKET_ADI} (?:\w+ ){{0,2}}{_KES}', rf'{_HAREKET_ADI} kesin$', rf'{_KES} (?:\w+ ){{0,2}}{_HAREKET_ADI}',
    rf'fren(?:e|i|ine|ini|lere|leri) (?:\w+ )?{_FREN_BAS}', rf'{_FREN_BAS} (?:\w+ )?fren(?:e|i|ine|ini|lere|leri)',
)) + r')\b')

# yalnızca cümlede başka komut yoksa durdurur: "20 saniye sabit kal" beklemedir,
# "vazgeçtim sola dön" düzeltmedir; ikisi de llm'e gider
_ZAYIF = re.compile(r'\b(?:' + '|'.join((
    r'vazgec(?:tim|tik|iyorum|iyoruz|elim|sene|in|iniz)',
    r'(?:oldugun|oldugunuz|bulundugun) (?:yerde|noktada|konumda) (?:\w+ )?kal(?:in|sana)?',
    r'(?:yerinde|orada|orda|burada|sabit|hareketsiz|cakil|cakili|cakilip) (?:sabit )?kal(?:in|sana)?',
    r'kal (?:orada|orda|burada|oldugun yerde)',
    r'(?:hareket|devam) etme(?:yin)?', r'(?:hic|sakin|yerinden) oynama(?:yin)?', r'oynama(?:yin)? (?:sakin|yerinden)',
    r'daha (?:fazla|ileri) (?:git|ilerle|in|yuksel)me(?:yin)?', r'daha (?:fazla|ileri) (?:uc|yaklas|alcal)ma(?:yin)?',
    r'(?:gitme|ilerleme|ucma|yaklasma) (?:artik )?daha (?:fazla|ileri)',
    rf'{_HAREKET_ADI} (?:\w+ )?{_BIRAK}', rf'{_BIRAK} (?:\w+ )?{_HAREKET_ADI}', r'kesin (?:sunu|artik)',
    r'motor(?:u|lari|larini) (?:\w+ )?kapat(?:in|sana|iver)?',  # havada motor kapatılmaz, yalnız durur
    r'carp(?:acak|iyor)(?:sin|sun)', r'carp(?:acagiz|iyoruz|acak|iyor)',
)) + r')\b')
_BASKA_KOMUT = re.compile(
    r'\b(?:\d+|m|metre\w*|km|kilometre\w*|sn|saniye\w*|dk|dakika\w*|derece\w*|irtifa\w*|devam(?! etme)'
    r'|(?:git|gid|ilerle|yuksel|alcal|havalan|tirman|kalk|yonel|don|uc|cik|in|gel|gec|kon)'
    r'(?:[ea]|sene|sana|s[iu]n|y?[iu]n|y?[iu]p|y?[ea]lim|[iea]?r|y?[iu]ver)?)\b')

# cümle yalnızca bunlardan oluşuyorsa durdurur: "yeter artık", "kes şunu", "hop hop"
_TEK_BASINA = frozenset({'kes', 'yeter', 'oynama', 'hop', 'gitme', 'gitmeyin'})
_DOLGU_SADE = frozenset({
    'artik', 'hemen', 'sunu', 'bunu', 'tamam', 'lutfen', 'be', 'ya', 'yahu', 'abi', 'hadi', 'haydi', 'drone', 'dron',
    'lan', 'ulan', 'dedim', 'sana', 'bu', 'kadar', 'simdi', 'sakin', 'aman', 'hey', 'hayir'})

# "acil iniş yap" durmak değil inmektir. Yalnız cümlenin tamamı buysa: hızlı yol 'in' üretir, LLM'e kalmaz
_ACIL_INIS_DOLGU = r'(?:lütfen|hemen|şimdi|hadi|haydi|drone|tamam)'
_ACIL_INIS = re.compile(
    rf'(?:{_ACIL_INIS_DOLGU} )*acil(?:en)? (?:in|iniş|iniş yap|yere in|inişe geç)(?: {_ACIL_INIS_DOLGU})*')

_NOKTALAMA = re.compile(r'[^\w\s]|_')
_UZATMA = re.compile(r'([^\W\d])\1+')


def tr_kucuk(metin):
    """türkçe küçük harf: python'da 'İ'.lower() 'i' + birleşik nokta verir, 'I' -> 'i' olur"""
    return metin.replace('İ', 'i').replace('I', 'ı').lower()


def _sade(metin):
    """yalnızca acil karşılaştırması için: aksansız, noktalamasız, uzatmasız ("DUUUR!" -> "dur")"""
    s = _UZATMA.sub(r'\1', tr_kucuk(unicodedata.normalize('NFC', metin or '')))
    s = re.sub(r'\baçıl', 'ac_il', s)  # "sola açıl" aksansız yazılınca "acil" olmasın
    s = ''.join(h for h in unicodedata.normalize('NFKD', s) if not unicodedata.combining(h)).replace('ı', 'i')
    s = ' '.join(_NOKTALAMA.sub(' ', s).split())
    return re.sub(r'\bvaz gec', 'vazgec', s)


_ACIL_SADE = frozenset(_sade(k) for k in ACIL_KELIMELER)


def acil_mi(metin: str) -> bool:
    """metin acil durdurma istiyorsa True (ham ya da normalize metin)"""
    if _ACIL_INIS.fullmatch(' '.join(_NOKTALAMA.sub(' ', tr_kucuk(unicodedata.normalize('NFC', metin or ''))).split())):
        return False
    s = _MASUM.sub(' , ', _sade(metin))
    kelime_kumesi = set(s.split())
    if not _ACIL_SADE.isdisjoint(kelime_kumesi) or _GUCLU.search(s):
        return True
    if kelime_kumesi & _TEK_BASINA and kelime_kumesi <= _TEK_BASINA | _DOLGU_SADE:
        return True
    return bool(_ZAYIF.search(s)) and not _BASKA_KOMUT.search(s)
# --- ACİL KURAL SONU


if __name__ == '__main__':
    ornekler = {
        'DUR!': True, 'Durun lütfen': True, 'fren yap': True, 'Vazgeç.': True,
        'İPTAL': True, 'acil dur': True, 'durum nedir': False, 'kuzeye 50 m git': False,
        'duuur': True, 'hareketi kes': True, 'bağlantıyı kes': False, '20 saniye sabit kal': False,
    }
    hata = 0
    for cumle, beklenen in ornekler.items():
        sonuc = acil_mi(cumle)
        if sonuc != beklenen:
            hata += 1
            print(f'❌ {cumle!r}: {sonuc} (beklenen {beklenen})')
    print(f'{len(ornekler) - hata}/{len(ornekler)} geçti')
