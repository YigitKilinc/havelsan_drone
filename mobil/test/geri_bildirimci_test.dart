import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:drone_voice_control/geri_bildirim/geri_bildirimci.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  Future<List<MethodCall>> cagrilar(TargetPlatform platform) async {
    final gelen = <MethodCall>[];
    const kanal = MethodChannel('flutter_tts');
    final m = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    m.setMockMethodCallHandler(kanal, (c) async {
      gelen.add(c);
      return 1;
    });
    debugDefaultTargetPlatformOverride = platform;
    try {
      final g = CihazGeriBildirimci();
      await g.soyle('bir');
      await g.soyle('iki');
    } finally {
      debugDefaultTargetPlatformOverride = null;
      m.setMockMethodCallHandler(kanal, null);
    }
    return gelen;
  }

  test('Android: cümleler sıraya eklenir (varsayılan mod okunurken geleni atar)', () async {
    final c = await cagrilar(TargetPlatform.android);
    expect(c.where((m) => m.method == 'setQueueMode').single.arguments, 1);
    expect(c.where((m) => m.method == 'speak').length, 2);
    expect(c.where((m) => m.method == 'stop'), isEmpty);
  });

  test('iOS: desteklenmeyen setQueueMode çağrılmaz', () async {
    final c = await cagrilar(TargetPlatform.iOS);
    expect(c.where((m) => m.method == 'setQueueMode'), isEmpty);
    expect(c.where((m) => m.method == 'speak').length, 2);
  });
}
