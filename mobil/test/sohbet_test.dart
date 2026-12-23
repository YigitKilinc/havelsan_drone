import 'dart:async';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:drone_voice_control/sohbet/sohbet_ekrani.dart';
import 'package:drone_voice_control/sohbet/sohbet_kontrolcusu.dart';
import 'package:drone_voice_control/sohbet/sohbet_modelleri.dart';
import 'package:drone_voice_control/geri_bildirim/geri_bildirimci.dart';
import 'package:drone_voice_control/sohbet/sohbet_servisi.dart';
import 'package:drone_voice_control/sohbet/telsiz_sohbet_servisi.dart';

import 'sahteler.dart';

class SahteServis implements SohbetServisi {
  final List<Map<String, String>> istekler = [];
  late StreamController<SohbetOlayi> akis;
  String? sttSonucu = 'yer stt metni';
  int sttBayt = 0;

  @override
  Future<String?> sesiYaziyaCevir(Uint8List pcm16) async {
    sttBayt = pcm16.length;
    return sttSonucu;
  }

  @override
  Stream<SohbetOlayi> gonder({required String id, required String mesaj, required String kaynak}) {
    istekler.add({'mesaj': mesaj, 'kaynak': kaynak});
    akis = StreamController<SohbetOlayi>();
    return akis.stream;
  }
}

SohbetKontrolcusu kur(
  SahteServis s, {
  SahteTanima? t,
  bool internet = true,
  SahteMikrofon? m,
  SahteGeriBildirim? g,
}) => SohbetKontrolcusu(
  servis: s,
  tanima: t ?? SahteTanima(),
  mikrofon: m,
  geriBildirim: g,
  internetKontrolu: () async => internet,
);

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('mikrofon -> metin alanına yazar -> gönder -> adımlar sohbette akar', (tester) async {
    final s = SahteServis();
    final k = kur(s);
    await tester.pumpWidget(MaterialApp(theme: sohbetTemasi(), home: SohbetEkrani(kontrolcu: k)));
    await tester.pump();
    expect(find.text('Ne yapmamı istersin?'), findsOneWidget);
    expect(find.text('10 metre yüksel'), findsNothing);

    await tester.tap(find.byKey(const Key('mikrofon')));
    await tester.pump();
    expect(k.dinliyor, isTrue);
    expect(find.text('20 metre'), findsOneWidget, reason: 'ara sonuç alanda');

    await tester.tap(find.byKey(const Key('mikrofon')));
    await tester.pump();
    expect(k.dinliyor, isFalse);
    expect(find.text('20 metre yüksel'), findsOneWidget);
    expect(s.istekler, isEmpty);

    await tester.tap(find.byKey(const Key('gonder')));
    await tester.pump();
    expect(s.istekler.single, {'mesaj': '20 metre yüksel', 'kaynak': 'ses'});
    expect(k.metin.text, isEmpty);
    expect(find.text('20 metre yüksel'), findsOneWidget, reason: 'kullanıcı baloncuğu');
    expect(find.byKey(const Key('yaziyor')), findsOneWidget);

    s.akis.add(const AdimOlayi('Motorlar çalışıyor'));
    s.akis.add(const AdimOlayi(''));
    s.akis.add(const ParcaOlayi('20 metreye '));
    s.akis.add(const ParcaOlayi('yükseliyorum'));
    await tester.pump();
    expect(find.text('Motorlar çalışıyor'), findsOneWidget);
    expect(find.text('20 metreye yükseliyorum'), findsOneWidget);

    s.akis.add(const BittiOlayi());
    await tester.pump();
    await tester.pump();
    expect(find.byKey(const Key('yaziyor')), findsNothing);
    expect(k.bekliyor, isFalse);
    await s.akis.close();
  });

  test('geçmiş kalıcı: yeni kontrolcü eski mesajları yükler', () async {
    final s = SahteServis();
    final k = kur(s);
    k.metin.text = '100 metre yüksel';
    await k.gonder();
    s.akis.add(const AdimOlayi('Yükseliyorum'));
    s.akis.add(const BittiOlayi());
    await pumpEventQueue();

    final k2 = kur(SahteServis());
    await k2.yukle();
    expect(k2.mesajlar.map((m) => m.metin), ['100 metre yüksel', 'Yükseliyorum']);
    expect(k2.mesajlar.last.durum, MesajDurumu.tamam);
  });

  test('hata olayı ve durdur (yalnızca okumayı susturur)', () async {
    final s = SahteServis();
    final g = SahteGeriBildirim();
    final k = kur(s, g: g);
    k.metin.text = 'a';
    await k.gonder();
    s.akis.add(const HataOlayi('sunucu yok'));
    await pumpEventQueue();
    expect(k.mesajlar.last.durum, MesajDurumu.hata);
    expect(k.mesajlar.last.metin, 'sunucu yok');

    k.metin.text = 'b';
    await k.gonder();
    expect(k.bekliyor, isTrue);
    final once = g.susturma;
    await k.durdur();
    expect(g.susturma, greaterThan(once)); // yalnızca okuma susar
    expect(k.bekliyor, isTrue); // komut ve cevap sürer
    expect(k.mesajlar.last.durum, MesajDurumu.akiyor);
  });

  test('internet yoksa cihaz üstü tanıma istenir', () async {
    final t = SahteTanima();
    final k = kur(SahteServis(), t: t, internet: false);
    await pumpEventQueue();
    expect(k.internetVar, isFalse);
    await k.mikrofonDegistir();
    expect(t.sonCevrimdisi, isTrue);
  });

  test('internet yoksa ses kaydı backend STT\'ye gider, metin alana yazılır', () async {
    final s = SahteServis();
    final m = SahteMikrofon();
    final t = SahteTanima();
    final k = kur(s, t: t, internet: false, m: m);
    await pumpEventQueue();
    await k.mikrofonDegistir();
    expect(k.dinliyor, isTrue);
    expect(m.acik, isTrue);
    expect(t.dinliyor, isFalse, reason: 'telefon STT kullanılmaz');
    m.besle(1000);
    await k.mikrofonDegistir();
    expect(k.metin.text, 'yer stt metni');
    expect(s.sttBayt, 32000, reason: '1 sn = 16000 örnek x 2 bayt');
    expect(m.acik, isFalse);
    expect(k.yaziyaCevriliyor, isFalse);
  });

  test('internet varsa telefon STT kullanılır (mikrofon açılmaz)', () async {
    final m = SahteMikrofon();
    final k = kur(SahteServis(), internet: true, m: m);
    await pumpEventQueue();
    await k.mikrofonDegistir();
    expect(m.acik, isFalse);
    await k.mikrofonDegistir();
    expect(k.metin.text, '20 metre yüksel');
  });

  test('cevap adımları sesli okunur; kapalıysa okunmaz', () async {
    final s = SahteServis();
    final g = SahteGeriBildirim();
    final k = kur(s, g: g);
    k.metin.text = 'x';
    await k.gonder();
    s.akis.add(const AdimOlayi('Kalkıyorum'));
    s.akis.add(const AdimOlayi('20 metreye çıkıyorum'));
    s.akis.add(const BittiOlayi());
    await pumpEventQueue();
    expect(g.soylenen, ['Kalkıyorum', '20 metreye çıkıyorum']);

    g.soylenen.clear();
    k.sesliYaniti(false);
    k.metin.text = 'y';
    await k.gonder();
    s.akis.add(const AdimOlayi('sessiz'));
    s.akis.add(const BittiOlayi());
    await pumpEventQueue();
    expect(g.soylenen, isEmpty);
  });

  testWidgets('sağ üstteki Sesli tiki okumayı açıp kapatır', (tester) async {
    final s = SahteServis();
    final k = kur(s);
    await tester.pumpWidget(MaterialApp(theme: sohbetTemasi(), home: SohbetEkrani(kontrolcu: k)));
    await tester.pump();
    expect(k.sesliYanit, isTrue);
    await tester.tap(find.byKey(const Key('sesliAnahtari')));
    await tester.pump();
    expect(k.sesliYanit, isFalse);
    expect(find.text('Sessiz'), findsOneWidget);
    await tester.tap(find.byKey(const Key('sesliAnahtari')));
    await tester.pump();
    expect(k.sesliYanit, isTrue);
  });

  testWidgets('öncelikli komut sürerken bile gider, "öncelikli" önekiyle', (tester) async {
    final s = SahteServis();
    final k = kur(s);
    await tester.pumpWidget(MaterialApp(theme: sohbetTemasi(), home: SohbetEkrani(kontrolcu: k)));
    await tester.pump();
    k.metin.text = '10 metre yüksel';
    await k.gonder();
    expect(s.istekler.last['mesaj'], '10 metre yüksel');
    expect(k.bekliyor, isTrue);

    k.metin.text = 'dön';
    unawaited(k.gonder());
    await tester.pump(); // öncelik kapalı: bekleyen cevap varken gitmez
    expect(s.istekler.length, 1);

    k.oncelikliDegistir(true);
    await tester.runAsync(() => k.gonder());
    expect(s.istekler.last['mesaj'], 'öncelikli dön');
    expect(k.oncelikli, isFalse); // gönderince kapanır
    expect(k.mesajlar.where((m) => m.oncelikli).length, 1);
  });

  testWidgets('mikrofona basınca sesli okuma susar (cevap sürerken de)', (tester) async {
    final s = SahteServis();
    final g = SahteGeriBildirim();
    final k = kur(s, g: g);
    await tester.pumpWidget(MaterialApp(theme: sohbetTemasi(), home: SohbetEkrani(kontrolcu: k)));
    await tester.pump();
    k.metin.text = '10 metre yüksel';
    await k.gonder();
    expect(k.bekliyor, isTrue);
    final once = g.susturma;
    await tester.runAsync(() async {
      await tester.tap(find.byKey(const Key('mikrofon')));
    });
    await tester.pump();
    expect(g.susturma, greaterThan(once));
    expect(k.dinliyor, isTrue); // okuma susar, dinleme de başlar
    // dinlerken gelen adım okunmaz (ses mikrofona karışmasın)
    s.akis.add(const AdimOlayi('10 m yükseldi.'));
    await tester.pump();
    expect(g.soylenen, isNot(contains('10 m yükseldi.')));
  });

  testWidgets('görev adımları sesli okunur: anlaşıldı + 10 m yükseldi, iç bilgi satırı okunmaz', (tester) async {
    final s = SahteServis();
    final g = SahteGeriBildirim();
    final k = kur(s, g: g);
    await tester.pumpWidget(MaterialApp(theme: sohbetTemasi(), home: SohbetEkrani(kontrolcu: k)));
    await tester.pump();
    k.metin.text = '10 metre yüksel';
    await k.gonder();
    s.akis.add(const AdimOlayi('Anlaşıldı: 10 m yüksel', duyuru: true));
    s.akis.add(const AdimOlayi('1 yeni görev adımı kuyruğa alındı.'));
    s.akis.add(const AdimOlayi('10 m yükseldi.'));
    await tester.pump();
    expect(g.soylenen, ['Anlaşıldı: 10 m yüksel', '10 m yükseldi.']);
  });

  testWidgets('reddedilen komut için "yükseliyor" denmez, yalnızca red okunur', (tester) async {
    final s = SahteServis();
    final g = SahteGeriBildirim();
    final k = kur(s, g: g);
    await tester.pumpWidget(MaterialApp(theme: sohbetTemasi(), home: SohbetEkrani(kontrolcu: k)));
    await tester.pump();
    k.metin.text = '60 metre yüksel';
    await k.gonder();
    s.akis.add(const AdimOlayi('Drone 60 metre yükseliyor.', duyuru: true));
    await tester.pump();
    expect(g.soylenen, isEmpty); // kabul haberi gelene kadar susar
    s.akis.add(const HataOlayi('Bu komut uygulanamaz: hedef irtifa 70 metre olurdu, en fazla 50 metre izin var'));
    await tester.pump();
    expect(g.soylenen, ['Bu komut uygulanamaz: hedef irtifa 70 metre olurdu, en fazla 50 metre izin var']);
    expect(k.mesajlar.last.satirlar.first, 'Drone 60 metre yükseliyor.'); // ekranda anlaşılan görünür
  });

  testWidgets('adım başlarken gelen teknik cümle (sessiz) okunmaz, Drone cümleleri okunur', (tester) async {
    final s = SahteServis();
    final g = SahteGeriBildirim();
    final k = kur(s, g: g);
    await tester.pumpWidget(MaterialApp(theme: sohbetTemasi(), home: SohbetEkrani(kontrolcu: k)));
    await tester.pump();
    k.metin.text = '10 metre yüksel';
    await k.gonder();
    s.akis.add(const AdimOlayi('Drone 10 metre yükseliyor.', duyuru: true));
    s.akis.add(const AdimOlayi("'yuksel': hedef irtifa 40.0 m.", sessiz: true));
    s.akis.add(const AdimOlayi('Drone 10 metre yükseldi.'));
    await tester.pump();
    expect(g.soylenen, ['Drone 10 metre yükseliyor.', 'Drone 10 metre yükseldi.']);
    expect(k.mesajlar.last.satirlar, contains("'yuksel': hedef irtifa 40.0 m.")); // ekranda yazılı kalır
  });

  test('bağlantı koptu / yeniden kuruldu sesli söylenir; sessizde söylenmez', () async {
    final b = SahteBaglanti();
    final g = SahteGeriBildirim();
    final servis = TelsizSohbetServisi(() => 'wss://10.0.0.5:8765/telsiz?token=T', baglanti: b);
    final k = SohbetKontrolcusu(
      servis: servis,
      tanima: SahteTanima(),
      geriBildirim: g,
      internetKontrolu: () async => true,
    );
    b.gelsin({'tip': 'hos_geldin', 'rol': 'operator'}); // ilk bağlantı: söylenmez
    await pumpEventQueue();
    expect(g.soylenen, isEmpty);

    b.koptu();
    await pumpEventQueue();
    expect(g.soylenen, ['Yer istasyonuyla bağlantı koptu.']);

    b.gelsin({'tip': 'hos_geldin', 'rol': 'operator'});
    await pumpEventQueue();
    expect(g.soylenen.last, 'Yer istasyonuna yeniden bağlanıldı.');

    k.sesliYaniti(false); // Sessiz
    b.koptu();
    await pumpEventQueue();
    expect(g.soylenen.length, 2); // yeni bir şey söylenmedi
    k.dispose();
  });

  test('titreşim: komut kabul, red ve acil dur; kapatılınca titremez', () async {
    final s = SahteServis();
    final g = SahteGeriBildirim();
    final k = kur(s, g: g);
    k.metin.text = 'a';
    await k.gonder();
    s.akis.add(const AdimOlayi('Drone yükseliyor.', duyuru: true));
    s.akis.add(const AdimOlayi('kuyruğa alındı', sessiz: true));
    await pumpEventQueue();
    expect(g.titresimler, [Titresim.kabul]);

    s.akis.add(const HataOlayi('olmaz'));
    await pumpEventQueue();
    expect(g.titresimler, [Titresim.kabul, Titresim.red]);

    k.titresimiAyarla(false);
    k.metin.text = 'b';
    await k.gonder();
    s.akis.add(const HataOlayi('yine olmaz'));
    await pumpEventQueue();
    expect(g.titresimler.length, 2); // kapalı: ek titreşim yok
  });
}
