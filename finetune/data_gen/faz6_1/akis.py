"""Fiziksel ucus akisi bayraklari (anlam hatasi DEGIL: anlamca dogru ama ucusta supheli diziler)

  ardisik_don        don -> don ("sağa dön sonra sola 30 derece dön"): anlamca gecerli, gercekte nadir
  in_sonrasi_hareket in'den sonra kalk olmadan hareket (yerdeyken git_yon / don / yuksel ...)
  havada_kalk        ilk adim olmayan ve oncesinde 'in' bulunmayan kalk (zaten havadayken kalk)
  eve_don_sonrasi    eve_don'dan sonra 'in' disinda adim (RTL genelde inisle biter)

Yeni Faz 6.1 zincirleri bu bayraklardan hicbirini tasimaz (uretimde reddedilir). Faz 5'ten gelen,
anlamca dogru satirlar atilmaz; meta.fiziksel_supheli listesine yazilir ve rapor edilir.
"""
HAREKET = {'git_yon', 'don', 'yuksel', 'alcal', 'irtifaya_cik', 'git_koordinat', 'yakin_yere_git', 'yere_git',
           'bekle', 'hiz_ayarla'}


def fiziksel_bayraklar(adimlar):
    ks = [a['komut'] for a in adimlar]
    bayrak = []
    if any(ks[i] == 'don' and ks[i + 1] == 'don' for i in range(len(ks) - 1)):
        bayrak.append('ardisik_don')
    for i, k in enumerate(ks):
        if k != 'in':
            continue
        for sonraki in ks[i + 1:]:
            if sonraki == 'kalk':
                break
            if sonraki in HAREKET:
                bayrak.append('in_sonrasi_hareket')
                break
        if 'in_sonrasi_hareket' in bayrak:
            break
    if any(k == 'kalk' and i > 0 and ks[i - 1] != 'in' for i, k in enumerate(ks)):
        bayrak.append('havada_kalk')
    if any(k == 'eve_don' and any(x != 'in' for x in ks[i + 1:]) for i, k in enumerate(ks)):
        bayrak.append('eve_don_sonrasi')
    return bayrak
