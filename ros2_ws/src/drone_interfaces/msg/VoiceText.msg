# stt_node -> command_parser
string metin # stt ham çıktısı (normalizasyonu parser yapar)
string kaynak # mikrofon | dosya | telefon | yazi (telefondan yazılı metin)
string dosya # dosya modunda wav yolu (test eşleştirmesi için)
builtin_interfaces/Time t_konusma_bitti # t0: vad konuşma bitti (dosya modunda: dosya alındı)
builtin_interfaces/Time t_stt_bitti # t1: stt çıktı verdi
uint32 istek_id # telsiz köprüsünün verdiği istek kimliği (0 = bilinmiyor); parser/yürütücü aynen geri yayar
float32 konusma_s # konuşma parçasının uzunluğu
