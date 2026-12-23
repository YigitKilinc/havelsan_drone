import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:drone_voice_control/sohbet/tanitim_ekrani.dart';

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('tanıtım ileri ile gezilir, Başla ile biter ve bir daha görülmüş sayılır', (tester) async {
    var bitti = false;
    await tester.pumpWidget(MaterialApp(home: TanitimEkrani(bitti: () => bitti = true)));
    expect(await TanitimEkrani.gorulduMu(), isFalse);
    expect(find.text('İleri'), findsOneWidget);
    for (var i = 0; i < 4; i++) {
      await tester.tap(find.byKey(const Key('tanitimIleri')));
      await tester.pumpAndSettle();
    }
    expect(find.text('Başla'), findsOneWidget);
    await tester.runAsync(() async {
      await tester.tap(find.byKey(const Key('tanitimIleri')));
      await Future<void>.delayed(const Duration(milliseconds: 200));
    });
    expect(bitti, isTrue);
    expect(await tester.runAsync(TanitimEkrani.gorulduMu), isTrue);
  });

  testWidgets('Atla da tanıtımı bitirir', (tester) async {
    var bitti = false;
    await tester.pumpWidget(MaterialApp(home: TanitimEkrani(bitti: () => bitti = true)));
    await tester.runAsync(() async {
      await tester.tap(find.byKey(const Key('tanitimAtla')));
      await Future<void>.delayed(const Duration(milliseconds: 200));
    });
    expect(bitti, isTrue);
  });
}
