import 'package:drone_voice_control/sohbet/oturum_bilgisi.dart';
import 'package:drone_voice_control/sohbet/telsiz_sohbet_servisi.dart';
import 'package:flutter_test/flutter_test.dart';

import 'sahteler.dart';

void main() {
  test('bağlanınca başarı, kopunca hata bildirimi; art arda aynı hata tekrar bildirilmez', () {
    final b = SahteBaglanti();
    final s = TelsizSohbetServisi(() => 'wss://1.2.3.4:8765/telsiz?token=T', baglanti: b);
    final olaylar = <BaglantiOlayi>[];
    s.baglantiOlayi.addListener(() => olaylar.add(s.baglantiOlayi.value!));

    b.sonHata = 'ulaşılamadı';
    b.koptu();
    b.koptu(); // yeniden deneme: aynı durum
    expect(olaylar.length, 1);
    expect(olaylar.single.basarili, isFalse);
    expect(olaylar.single.mesaj, 'ulaşılamadı');

    b.gelsin({'tip': 'hos_geldin', 'rol': 'operator'});
    expect(olaylar.length, 2);
    expect(olaylar.last.basarili, isTrue);
  });
}
