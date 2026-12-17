import 'package:drone_voice_control/sohbet/sohbet_modelleri.dart';
import 'package:drone_voice_control/sohbet/sohbet_kontrolcusu.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'sahteler.dart';
import 'sohbet_test.dart' show SahteServis, kur;

/// Gönderildikten sonra bile (geç) kısmi sonuç yollayan tanıyıcı.
class GecSonucTanima extends SahteTanima {
  void Function(String)? kismi;
  @override
  Future<void> basla({required String dil, required bool cevrimdisi, void Function(String)? kismi}) async {
    this.kismi = kismi;
    await super.basla(dil: dil, cevrimdisi: cevrimdisi, kismi: kismi);
  }
}

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('gönderdikten sonra gelen geç kısmi sonuç kutuyu yeniden doldurmaz; yeni kayıt boş başlar', () async {
    final s = SahteServis();
    final t = GecSonucTanima()..sonuc = 'kuzeye 10 metre git';
    final k = kur(s, t: t);

    await k.mikrofonDegistir(); // dinle
    await k.gonder(); // dinlemeyi bitirir ve gönderir
    expect(s.istekler.single['mesaj'], 'kuzeye 10 metre git');
    expect(k.metin.text, isEmpty);

    t.kismi?.call('kuzeye 10 metre git'); // tanıyıcı geç bir sonuç daha yolladı
    expect(k.metin.text, isEmpty, reason: 'durdurulmuş oturumun sonucu kutuya yazılmamalı');

    s.akis.add(BittiOlayi());
    await s.akis.close();
    await Future<void>.delayed(Duration.zero);

    await k.mikrofonDegistir(); // yeni kayıt
    expect(k.metin.text, '20 metre', reason: 'eski komut değil yalnızca yeni kısmi sonuç');
    k.dispose();
  });
}
