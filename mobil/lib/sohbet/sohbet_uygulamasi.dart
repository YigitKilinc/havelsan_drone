import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../geri_bildirim/geri_bildirimci.dart';
import '../ses/cihaz_tanima.dart';
import '../ses/mikrofon.dart';
import 'sohbet_ekrani.dart';
import 'sohbet_kontrolcusu.dart';
import 'tanitim_ekrani.dart';
import 'telsiz_sohbet_servisi.dart';

const varsayilanAdres = 'wss://10.0.2.2:8765/telsiz';

class SohbetUygulamasi extends StatefulWidget {
  const SohbetUygulamasi({super.key, required this.kontrolcu, this.tanitimGoster = false});

  final SohbetKontrolcusu kontrolcu;

  /// İlk kurulumda (tanıtım daha önce görülmediyse) önce tanıtım açılır.
  final bool tanitimGoster;

  static Future<SohbetKontrolcusu> olustur() async {
    final p = await SharedPreferences.getInstance();
    String adres() => p.getString(SohbetKontrolcusu.adresAnahtari) ?? varsayilanAdres;
    return SohbetKontrolcusu(
      servis: TelsizSohbetServisi(adres),
      tanima: SistemTanima(),
      mikrofon: Mikrofon(),
      geriBildirim: CihazGeriBildirimci(), // titreşimi denetleyici açıp kapatır (menü → Titreşim)
      sesliYanit: p.getBool(SohbetKontrolcusu.sesliAnahtari) ?? true,
      titresim: p.getBool(SohbetKontrolcusu.titresimAnahtari) ?? true,
      internetAraligi: const Duration(seconds: 10),
    );
  }

  @override
  State<SohbetUygulamasi> createState() => _SohbetUygulamasiState();
}

class _SohbetUygulamasiState extends State<SohbetUygulamasi> {
  late bool _tanitim = widget.tanitimGoster;

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'DroneVoice',
    debugShowCheckedModeBanner: false,
    theme: sohbetTemasi(),
    home: _tanitim
        ? TanitimEkrani(bitti: () => setState(() => _tanitim = false))
        : SohbetEkrani(kontrolcu: widget.kontrolcu),
  );
}
