# durum ve geri bildirim mesaji
string durum # BEKLEMEDE, KALKIYOR, HAVADA, YURUTULUYOR, INIYOR, EVE_DONUYOR, REDDEDILDI, ACIL_DURDURULDU, HATA, BILGI
string mesaj # kullaniciya veya loga iletilecek metin (ornegin: "20 metreye yukseliyorum")

uint32 istek_id # hangi istege ait (0 = istekten bagimsiz bilgi); yurutucu CommandList.istek_id yi tasir
