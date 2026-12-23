import 'package:flutter/material.dart';

import 'sohbet/sohbet_uygulamasi.dart';
import 'sohbet/tanitim_ekrani.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final kontrolcu = await SohbetUygulamasi.olustur();
  runApp(SohbetUygulamasi(kontrolcu: kontrolcu, tanitimGoster: !await TanitimEkrani.gorulduMu()));
}
