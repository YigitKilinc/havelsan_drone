import 'dart:async';

import 'package:speech_to_text/speech_recognition_error.dart';
import 'package:speech_to_text/speech_recognition_result.dart';
import 'package:speech_to_text/speech_to_text.dart';

const droneSozlugu = [
  'kalk',
  'kalkış yap',
  'in',
  'iniş yap',
  'yüksel',
  'alçal',
  'metre',
  'metreye çık',
  'ileri',
  'geri',
  'sağa',
  'sola',
  'dön',
  'derece',
  'kuzeye',
  'güneye',
  'doğuya',
  'batıya',
  'dur',
  'bekle',
  'saniye',
  'eve dön',
  'en yakın hastane',
];

class TanimaSonucu {
  const TanimaSonucu(this.metin, this.guven);
  final String metin;
  final double? guven;
}

abstract class CihazTanima {
  Future<bool> hazirla();

  Future<void> basla({required String dil, required bool cevrimdisi, void Function(String)? kismi});

  Future<TanimaSonucu?> bitir({Duration bekle});
  Future<void> iptal();
}

class SistemTanima implements CihazTanima {
  final SpeechToText _stt = SpeechToText();
  SpeechRecognitionResult? _son;
  Completer<void>? _final;
  String? _hata;

  // Sürekli dikteye çevirme: Android tanıyıcı sessizlikten sonra yeni bir "parça" başlatıp
  // recognizedWords'ü sıfırlar; önceki parçalar silinmesin diye burada biriktirilir.
  String _birikmis = ''; // kesinleşmiş parçalar
  String _akim = ''; // şu anki (kısmi) parça
  bool _aktif = false; // kullanıcı durdurmadı
  int _yenidenSayisi = 0;
  String _dil = 'tr_TR';
  bool _cevrimdisi = false;
  void Function(String)? _kismi;

  static String _birlestir(String a, String b) {
    final x = a.trim(), y = b.trim();
    if (x.isEmpty) return y;
    if (y.isEmpty) return x;
    return '$x $y';
  }

  String get _tumu => _birlestir(_birikmis, _akim);

  /// Yeni kısmi sonuç, mevcut parçanın devamı mı yoksa tanıyıcı sıfırlanıp yeni parça mı başladı?
  static bool _devami(String eski, String yeni) {
    if (eski.isEmpty || yeni.isEmpty) return true;
    final a = eski.toLowerCase(), b = yeni.toLowerCase();
    final n = a.length < 3 ? a.length : 3;
    final m = b.length < n ? b.length : n;
    return a.substring(0, m) == b.substring(0, m);
  }

  void _parcayiKapat() {
    _birikmis = _birlestir(_birikmis, _akim);
    _akim = '';
  }

  void _hataGeldi(SpeechRecognitionError e) {
    _hata = e.errorMsg;
    _aktif = false; // hata: yeniden başlatma
    if (!(_final?.isCompleted ?? true)) _final!.complete();
  }

  void _durumGeldi(String durum) {
    if (durum != SpeechToText.doneStatus) return;
    if (_aktif && _hata == null && _yenidenSayisi < 40) {
      // kullanıcı hâlâ konuşuyor/duruyor ama tanıyıcı parçayı bitirdi: parçayı sakla, yeniden dinle
      _parcayiKapat();
      _yenidenSayisi++;
      unawaited(_dinle());
      return;
    }
    if (!(_final?.isCompleted ?? true)) _final!.complete();
  }

  @override
  Future<bool> hazirla() => _stt.initialize(onError: _hataGeldi, onStatus: _durumGeldi);

  Future<void> _dinle() async {
    try {
      await _stt.listen(
        onResult: (r) {
          if (!_aktif && (_final?.isCompleted ?? true)) return; // durdurulduktan sonra gelen geç sonuç
          _son = r;
          final kelimeler = r.recognizedWords;
          if (kelimeler.trim().isEmpty) return;
          if (!_devami(_akim, kelimeler)) _parcayiKapat();
          _akim = kelimeler;
          if (r.finalResult) _parcayiKapat();
          if (_aktif) _kismi?.call(_tumu);
          if (r.finalResult && !_aktif && !(_final?.isCompleted ?? true)) _final!.complete();
        },
        listenOptions: SpeechListenOptions(
          localeId: _dil,
          onDevice: _cevrimdisi,
          partialResults: true,
          listenMode: ListenMode.dictation,
          cancelOnError: true,
          pauseFor: const Duration(seconds: 15),
          listenFor: const Duration(seconds: 60),
          contextualPhrases: droneSozlugu,
        ),
      );
    } catch (e) {
      _hata = '$e';
      _aktif = false;
      if (!(_final?.isCompleted ?? true)) _final!.complete();
    }
  }

  @override
  Future<void> basla({required String dil, required bool cevrimdisi, void Function(String)? kismi}) async {
    _son = null;
    _hata = null;
    _birikmis = '';
    _akim = '';
    _yenidenSayisi = 0;
    _dil = dil;
    _cevrimdisi = cevrimdisi;
    _kismi = kismi;
    _aktif = true;
    _final = Completer<void>();
    _stt.errorListener = _hataGeldi;
    _stt.statusListener = _durumGeldi;
    await _dinle();
  }

  @override
  Future<TanimaSonucu?> bitir({Duration bekle = const Duration(milliseconds: 1500)}) async {
    _aktif = false;
    _kismi = null; // durdurulduktan sonra gelen sonuçlar metin kutusuna yazmasın
    await _stt.stop();
    final f = _final;
    if (f != null && !f.isCompleted) {
      await f.future.timeout(bekle, onTimeout: () {});
    }
    _parcayiKapat();
    final metin = _birikmis.trim();
    final r = _son;
    if (metin.isEmpty) {
      if (_hata != null) throw StateError(_hata!);
      return null;
    }
    return TanimaSonucu(metin, r != null && r.hasConfidenceRating ? r.confidence : null);
  }

  @override
  Future<void> iptal() {
    _aktif = false;
    _kismi = null;
    _birikmis = '';
    _akim = '';
    return _stt.cancel();
  }
}
