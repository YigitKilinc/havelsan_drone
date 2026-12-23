import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

const tanitimAnahtari = 'tanitimGoruldu';

class _Sayfa {
  const _Sayfa(this.ikon, this.baslik, this.metin);
  final IconData ikon;
  final String baslik;
  final String metin;
}

const _sayfalar = [
  _Sayfa(Icons.flight, 'DroneVoice\'a hoş geldin',
      'Dronu konuşarak ya da yazarak yönet. "100 metre yüksel", "sağa dön", "eve dön" gibi doğal cümleler yeter.'),
  _Sayfa(Icons.mic, 'Konuş ya da yaz',
      'Mikrofona dokunup konuş, bitince tekrar dokun. Metin kutuya yazılır; kontrol edip gönder. Klavyeyle de yazabilirsin.'),
  _Sayfa(Icons.volume_up, 'Sesli ya da sessiz',
      'Sağ üstteki düğme açıkken yapılanlar sesli okunur. Kapatırsan "Sessiz" olur ve uygulama konuşmaz.'),
  _Sayfa(Icons.qr_code_scanner, 'Bağlan',
      'Sağ üstteki menüden "QR ile bağlan"ı seç ve yer istasyonunun gösterdiği kodu okut. ACİL DUR düğmesi her zaman en üstte.'),
];

/// İlk açılışta uygulamayı tanıtır; bitince (ya da Atla) bir daha otomatik gösterilmez.
class TanitimEkrani extends StatefulWidget {
  const TanitimEkrani({super.key, required this.bitti});

  final VoidCallback bitti;

  static Future<bool> gorulduMu() async =>
      (await SharedPreferences.getInstance()).getBool(tanitimAnahtari) ?? false;

  @override
  State<TanitimEkrani> createState() => _TanitimEkraniState();
}

class _TanitimEkraniState extends State<TanitimEkrani> {
  final _kontrol = PageController();
  int _sayfa = 0;

  bool get _son => _sayfa == _sayfalar.length - 1;

  Future<void> _bitir() async {
    final p = await SharedPreferences.getInstance();
    await p.setBool(tanitimAnahtari, true);
    widget.bitti();
  }

  @override
  void dispose() {
    _kontrol.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Column(
        children: [
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(key: const Key('tanitimAtla'), onPressed: _bitir, child: const Text('Atla')),
          ),
          Expanded(
            child: PageView(
              controller: _kontrol,
              onPageChanged: (i) => setState(() => _sayfa = i),
              children: [
                for (final s in _sayfalar)
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 32),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(s.ikon, size: 84),
                        const SizedBox(height: 28),
                        Text(s.baslik,
                            textAlign: TextAlign.center,
                            style: const TextStyle(fontSize: 26, fontWeight: FontWeight.w600)),
                        const SizedBox(height: 14),
                        Text(s.metin,
                            textAlign: TextAlign.center,
                            style: const TextStyle(fontSize: 16, height: 1.45, color: Color(0xFF9B9B9B))),
                      ],
                    ),
                  ),
              ],
            ),
          ),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              for (var i = 0; i < _sayfalar.length; i++)
                AnimatedContainer(
                  duration: const Duration(milliseconds: 200),
                  margin: const EdgeInsets.all(4),
                  width: i == _sayfa ? 20 : 8,
                  height: 8,
                  decoration: BoxDecoration(
                    color: i == _sayfa ? Colors.white : const Color(0xFF4A4A4A),
                    borderRadius: BorderRadius.circular(4),
                  ),
                ),
            ],
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(24, 16, 24, 24),
            child: SizedBox(
              width: double.infinity,
              child: FilledButton(
                key: const Key('tanitimIleri'),
                style: FilledButton.styleFrom(backgroundColor: Colors.white, foregroundColor: Colors.black),
                onPressed: _son
                    ? _bitir
                    : () => _kontrol.nextPage(
                        duration: const Duration(milliseconds: 250),
                        curve: Curves.easeOut,
                      ),
                child: Text(_son ? 'Başla' : 'İleri'),
              ),
            ),
          ),
        ],
      ),
    ),
  );
}
