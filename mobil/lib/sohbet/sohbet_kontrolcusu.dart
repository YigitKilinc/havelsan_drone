import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/foundation.dart' show ValueListenable;
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../durum/telsiz_kontrolcusu.dart' show TelsizKontrolcusu;
import '../geri_bildirim/geri_bildirimci.dart';
import '../ses/cihaz_tanima.dart';
import '../ses/mikrofon.dart';
import 'oturum_bilgisi.dart';
import 'sohbet_modelleri.dart';
import 'sohbet_servisi.dart';

class SohbetKontrolcusu extends ChangeNotifier {
  SohbetKontrolcusu({
    required this.servis,
    required this.tanima,
    this.mikrofon,
    this.geriBildirim,
    this.sesliYanit = true,
    this.titresim = true,
    Future<bool> Function()? internetKontrolu,
    Duration? internetAraligi,
    this.enFazlaMesaj = 200,
    this.dil = 'tr_TR',
  }) : _internetKontrolu = internetKontrolu ?? TelsizKontrolcusu.internetVarMi {
    unawaited(_internetiKontrolEt());
    _oturumKaynagi?.oturum.addListener(_oturumDegisti);
    _oturumKaynagi?.erisimHatasi.addListener(_oturumDegisti);
    baglantiOlayi?.addListener(_baglantiSesli);
    if (internetAraligi != null) {
      _zamanlayici = Timer.periodic(internetAraligi, (_) => unawaited(_internetiKontrolEt()));
    }
  }

  static const _anahtar = 'sohbetGecmisi';
  static const adresAnahtari = 'telsizAdresi';
  static const sesliAnahtari = 'sohbetSesli';
  static const titresimAnahtari = 'sohbetTitresim';

  final SohbetServisi servis;
  final CihazTanima tanima;

  final SesKaynagi? mikrofon;

  final GeriBildirimci? geriBildirim;
  bool sesliYanit;

  /// Komut kabul / red / acil durda titreşim (sesten bağımsız: gürültülü sahada da haber verir).
  bool titresim;

  /// Sıradaki komut öncelikli gidecek mi (gönderince kendiliğinden kapanır).
  bool oncelikli = false;
  final int enFazlaMesaj;
  final String dil;
  final Future<bool> Function() _internetKontrolu;
  Timer? _zamanlayici;

  final TextEditingController metin = TextEditingController();
  final List<SohbetMesaji> mesajlar = [];

  bool internetVar = true;
  bool dinliyor = false;

  bool yaziyaCevriliyor = false;
  bool _sunucuSttKullaniliyor = false;
  final BytesBuilder _kayit = BytesBuilder(copy: false);
  bool _tanimaHazir = false;
  String _onEk = '';
  String? uyari;
  bool _sesliGirildi = false;
  String? _sonGonderilen; // en son gönderilen komut metni: kutuda artık kalmasın

  StreamSubscription<SohbetOlayi>? _abonelik;
  SohbetMesaji? _akan;
  int _sayac = 0;

  bool get bekliyor => _akan != null;

  /// Köprünün bu telefona verdiği kimlik/rol; bilinmiyorsa (henüz bağlanmadı, HTTP servisi) null.
  OturumBilgisi? get oturum => _oturumKaynagi?.oturum.value;

  // servis (SohbetServisi) ile OturumBilgisiVeren ilişkisiz arayüzler: dart tür yükseltmez, açık dönüşüm gerekir
  OturumBilgisiVeren? get _oturumKaynagi => servis is OturumBilgisiVeren ? servis as OturumBilgisiVeren : null;

  /// Köprü erişimi reddettiyse (iptal edilmiş token, yasak…) mesajı.
  String? get erisimHatasi => _oturumKaynagi?.erisimHatasi.value;

  /// Mikrofon, yazma ve gönderme açık mı. Rol henüz bilinmiyorsa açık (köprü yine de denetler).
  bool get komutVerebilir => erisimHatasi == null && (oturum?.operator ?? true);

  /// Komut kapalıysa kullanıcıya söylenecek neden.
  String? get komutKapaliNedeni => erisimHatasi != null ? 'Erişim reddedildi: $erisimHatasi' : oturum?.komutKapaliNedeni;

  /// Bağlanıldı / bağlanılamadı bildirimleri; desteklemeyen servislerde null.
  ValueListenable<BaglantiOlayi?>? get baglantiOlayi => servis is BaglantiOlayiVeren ? (servis as BaglantiOlayiVeren).baglantiOlayi : null;

  /// Giriş yapınca/adres değişince bağlantıyı kurar; rol rozeti hemen görünür.
  Future<void> oturumuAc() async => await _oturumKaynagi?.oturumuAc();

  bool? _sonBaglantiBasarili; // önceki bağlantı olayı: true bağlandı, false koptu/bağlanamadı

  /// Bağlantı koptu / yeniden kuruldu / kurulamadı: Sesli açıksa söyler (havadaki drone'un haberleşmesi
  /// sessizce kopmasın). İlk başarılı bağlantı ve art arda aynı olay söylenmez.
  void _baglantiSesli() {
    final o = baglantiOlayi?.value;
    if (o == null) return;
    final onceki = _sonBaglantiBasarili;
    _sonBaglantiBasarili = o.basarili;
    final String? soz;
    if (o.basarili) {
      soz = onceki == false ? 'Yer istasyonuna yeniden bağlanıldı.' : null;
    } else {
      soz = onceki == true ? 'Yer istasyonuyla bağlantı koptu.' : 'Yer istasyonuna bağlanılamadı.';
    }
    if (soz == null || !sesliYanit || dinliyor || yaziyaCevriliyor) return; // dinlerken ses mikrofona karışır
    unawaited(geriBildirim?.soyle(soz));
  }

  void _oturumDegisti() {
    if (!komutVerebilir && (dinliyor || _sunucuSttKullaniliyor)) {
      // rol dinleme sürerken düştü: yarım kalan kaydı bırak
      dinliyor = false;
      _sunucuSttKullaniliyor = false;
      unawaited(tanima.iptal());
      unawaited(mikrofon?.kapat());
    }
    notifyListeners();
  }

  bool _komutKapaliysaUyar() {
    if (komutVerebilir) return false;
    uyari = komutKapaliNedeni;
    notifyListeners();
    return true;
  }

  Future<void> _internetiKontrolEt() async {
    final yeni = await _internetKontrolu();
    if (yeni != internetVar) {
      internetVar = yeni;
      notifyListeners();
    }
  }

  Future<void> yukle() async {
    final p = await SharedPreferences.getInstance();
    final ham = p.getString(_anahtar);
    if (ham == null) return;
    try {
      mesajlar
        ..clear()
        ..addAll([
          for (final m in jsonDecode(ham) as List) SohbetMesaji.fromJson(Map<String, dynamic>.from(m as Map)),
        ]);
    } catch (_) {
      mesajlar.clear();
    }
    notifyListeners();
  }

  Future<void> _kaydet() async {
    final p = await SharedPreferences.getInstance();
    await p.setString(_anahtar, jsonEncode([for (final m in mesajlar) m.toJson()]));
  }

  Future<void> gecmisiTemizle() async {
    await _cevabiKapat();
    mesajlar.clear();
    await _kaydet();
    notifyListeners();
  }

  bool _mikrofonMesgul = false;

  Future<void> mikrofonDegistir() async {
    if (_mikrofonMesgul) return; // art arda basış: yarım kalmış başlatma/bitirme üst üste binmesin
    _mikrofonMesgul = true;
    try {
      await _mikrofonIsle();
    } finally {
      _mikrofonMesgul = false;
    }
  }

  Future<void> _mikrofonIsle() async {
    await geriBildirim?.sustur(); // basınca okuma susar; susmadan dinleme açılmaz (ses mikrofona karışmasın)
    if (!dinliyor && _komutKapaliysaUyar()) return;
    if (dinliyor) {
      await _dinlemeyiBitir();
    } else {
      await _dinlemeyiBaslat();
    }
  }

  Future<void> _dinlemeyiBaslat() async {
    if (yaziyaCevriliyor) return;
    uyari = null;
    await geriBildirim?.sustur();
    if (!internetVar && mikrofon != null) return _sunucuDinlemeBaslat();
    try {
      if (!_tanimaHazir) _tanimaHazir = await tanima.hazirla();
      if (!_tanimaHazir) {
        uyari = 'Konuşma tanıma bu cihazda kullanılamıyor (mikrofon izni / Google ses servisi)';
        notifyListeners();
        return;
      }
      _bayatMetniTemizle();
      final onceki = metin.text.trimRight();
      _onEk = onceki.isEmpty ? '' : '$onceki ';
      dinliyor = true;
      notifyListeners();
      await tanima.basla(
        dil: dil,
        cevrimdisi: !internetVar,
        kismi: (m) {
          if (!dinliyor) return; // gönderildikten/durdurulduktan sonra gelen geç sonuç kutuyu doldurmasın
          metin.text = '$_onEk$m';
          metin.selection = TextSelection.collapsed(offset: metin.text.length);
          notifyListeners();
        },
      );
    } catch (e) {
      dinliyor = false;
      uyari = 'Dinleme başlamadı: $e';
      notifyListeners();
    }
  }

  /// Daha önce gönderilmiş (işlenmiş) komut kutuda kaldıysa mikrofonu açarken boşalt.
  void _bayatMetniTemizle() {
    final g = _sonGonderilen;
    if (g != null && metin.text.trim() == g) metin.clear();
    _sonGonderilen = null;
  }

  Future<void> _sunucuDinlemeBaslat() async {
    final m = mikrofon!;
    try {
      if (!await m.izinIste()) {
        uyari = 'Mikrofon izni verilmedi';
        notifyListeners();
        return;
      }
      _bayatMetniTemizle();
      final onceki = metin.text.trimRight();
      _onEk = onceki.isEmpty ? '' : '$onceki ';
      _kayit.clear();
      _sunucuSttKullaniliyor = true;
      dinliyor = true;
      notifyListeners();
      await m.ac(_kayit.add);
    } catch (e) {
      dinliyor = false;
      _sunucuSttKullaniliyor = false;
      uyari = 'Mikrofon açılamadı: $e';
      notifyListeners();
    }
  }

  Future<void> _sunucuDinlemeBitir() async {
    dinliyor = false;
    _sunucuSttKullaniliyor = false;
    yaziyaCevriliyor = true;
    notifyListeners();
    try {
      await mikrofon!.kapat();
      final pcm = _kayit.takeBytes();
      if (pcm.length < 16000 * 2 ~/ 5) {
        uyari = 'Ses çok kısa';
      } else {
        final sonuc = await servis.sesiYaziyaCevir(pcm);
        if (sonuc == null) {
          uyari = 'Ses anlaşılamadı';
        } else {
          metin.text = '$_onEk$sonuc';
          metin.selection = TextSelection.collapsed(offset: metin.text.length);
          _sesliGirildi = true;
        }
      }
    } catch (e) {
      uyari = 'Sunucuda ses tanıma başarısız: $e';
    }
    yaziyaCevriliyor = false;
    notifyListeners();
  }

  Future<void> _dinlemeyiBitir() async {
    if (_sunucuSttKullaniliyor) return _sunucuDinlemeBitir();
    dinliyor = false;
    notifyListeners();
    try {
      final sonuc = await tanima.bitir();
      if (sonuc == null) {
        uyari = 'Ses duyulmadı';
      } else {
        metin.text = '$_onEk${sonuc.metin}';
        metin.selection = TextSelection.collapsed(offset: metin.text.length);
        _sesliGirildi = true;
      }
    } catch (e) {
      uyari = internetVar
          ? 'Tanıma hatası: $e'
          : 'İnternet yok ve cihazda çevrimdışı Türkçe paketi yok olabilir ($e)';
    }
    notifyListeners();
  }

  /// Öncelikli komut işareti. Sunucu, "öncelikli" önekiyle gelen komutta çalışan görevi ve kuyruğu
  /// duraklatıp önce bunu çalıştırır; sonra kalan görevler sürer.
  static const oncelikOnEki = 'öncelikli';

  void oncelikliDegistir(bool acik) {
    if (oncelikli == acik) return;
    oncelikli = acik;
    notifyListeners();
  }

  Future<void> gonder() async {
    if (_komutKapaliysaUyar()) return;
    if (dinliyor) await _dinlemeyiBitir();
    final temiz = metin.text.trim();
    if (temiz.isEmpty) return;
    final oncelikliGidecek = oncelikli;
    if (bekliyor) {
      if (!oncelikliGidecek) return;
      // öncelikli komut sürüp giden cevabın beklemesini istemez: o cevap burada kapanır
      // (sunucuda yürüyen görev iptal edilmez; yalnızca duraklatılır)
      await _cevabiKapat();
    }
    oncelikli = false;
    unawaited(geriBildirim?.sustur());
    final kaynak = _sesliGirildi ? 'ses' : 'klavye';
    _sesliGirildi = false;
    _sonGonderilen = temiz;
    _onEk = '';
    metin.clear();
    uyari = null;

    final id = '${DateTime.now().microsecondsSinceEpoch}_${_sayac++}';
    final soru = SohbetMesaji(
      id: 'k$id',
      rol: MesajRolu.kullanici,
      satirlar: [temiz],
      kaynak: kaynak,
      oncelikli: oncelikliGidecek,
    );
    final cevap = SohbetMesaji(id: 'a$id', rol: MesajRolu.asistan, durum: MesajDurumu.akiyor);
    mesajlar
      ..add(soru)
      ..add(cevap);
    while (mesajlar.length > enFazlaMesaj) {
      mesajlar.removeAt(0);
    }
    _akan = cevap;
    notifyListeners();

    var yeniSatir = true;
    String? bekleyenDuyuru;
    _abonelik = servis.gonder(id: id, mesaj: oncelikliGidecek ? '$oncelikOnEki $temiz' : temiz, kaynak: kaynak).listen(
      (o) {
        switch (o) {
          case AdimOlayi(:final metin, :final duyuru, :final sessiz):
            cevap.satirlar.add(metin);
            if (duyuru) {
              bekleyenDuyuru = metin; // sunucu kabul edene kadar okunmaz
            } else {
              // sunucudan ilk (reddetmeyen) haber geldi: komut kabul edildi, duyuruyu şimdi oku
              final d = bekleyenDuyuru;
              bekleyenDuyuru = null;
              if (d != null) {
                _titre(Titresim.kabul); // sunucu komutu kabul etti
                _oku(d);
              }
              if (!sessiz) _oku(metin);
            }
            yeniSatir = false;
          case ParcaOlayi(:final metin):
            if (yeniSatir || cevap.satirlar.isEmpty) {
              cevap.satirlar.add(metin);
              yeniSatir = false;
            } else {
              cevap.satirlar[cevap.satirlar.length - 1] += metin;
            }
          case BittiOlayi():
            final d = bekleyenDuyuru;
            bekleyenDuyuru = null;
            if (d != null) _oku(d); // sunucu hiç itiraz etmedi
            _bitir(cevap, MesajDurumu.tamam);
          case HataOlayi(:final mesaj):
            bekleyenDuyuru = null; // reddedilen komut için "yapılıyor" denmez
            _titre(Titresim.red);
            cevap.satirlar.add(mesaj);
            _oku(mesaj);
            _bitir(cevap, MesajDurumu.hata);
        }
        notifyListeners();
      },
      onError: (Object e) {
        cevap.satirlar.add('Beklenmeyen hata: $e');
        _bitir(cevap, MesajDurumu.hata);
        notifyListeners();
      },
      onDone: () {
        if (_akan == cevap) _bitir(cevap, MesajDurumu.tamam);
        notifyListeners();
      },
      cancelOnError: true,
    );
  }

  bool get acilDurVar => servis is AcilDurdurabilir;

  Future<void> acilDur() async {
    final s = servis;
    if (s is! AcilDurdurabilir) return;
    unawaited(geriBildirim?.sustur());
    _titre(Titresim.acil);
    try {
      await (s as AcilDurdurabilir).acilDur();
      uyari = 'ACİL DUR: drone durduruldu';
    } catch (e) {
      uyari = 'ACİL DUR BAŞARISIZ: $e';
    }
    notifyListeners();
  }

  void _oku(String satir) {
    // dinlerken ya da yazıya çevirirken okunmaz: ses mikrofona karışır, tanıma bozulur
    if (!sesliYanit || dinliyor || yaziyaCevriliyor) return;
    final son = satir.trim();
    if (son.isEmpty || son.contains('kuyruğa alındı')) return; // iç bilgi satırı
    unawaited(geriBildirim?.soyle(son));
  }

  void titresimiAyarla(bool acik) {
    titresim = acik;
    unawaited(SharedPreferences.getInstance().then((p) => p.setBool(titresimAnahtari, acik)));
    if (acik) geriBildirim?.titresim(Titresim.kabul); // açınca bir kez titrer: çalıştığını hissettirir
    notifyListeners();
  }

  void _titre(Titresim t) {
    if (titresim) geriBildirim?.titresim(t);
  }

  void sesliYaniti(bool acik) {
    sesliYanit = acik;
    unawaited(SharedPreferences.getInstance().then((p) => p.setBool(sesliAnahtari, acik)));
    if (!acik) unawaited(geriBildirim?.sustur());
    notifyListeners();
  }

  void _bitir(SohbetMesaji cevap, MesajDurumu durum) {
    if (_akan != cevap) return;
    cevap.durum = durum;
    _akan = null;
    _abonelik = null;
    unawaited(_kaydet());
  }

  /// Durdur düğmesi: YALNIZCA sesli okumayı susturur. Komut ve görev sürer, cevap akmaya devam eder.
  Future<void> durdur() async => geriBildirim?.sustur();

  /// Cevabı uygulamada kapatır (görev sunucuda iptal edilmez); öncelikli komut ve geçmiş temizleme kullanır.
  Future<void> _cevabiKapat() async {
    final cevap = _akan;
    if (cevap == null) return;
    await _abonelik?.cancel();
    unawaited(geriBildirim?.sustur());
    _bitir(cevap, MesajDurumu.durduruldu);
    notifyListeners();
  }

  @override
  void dispose() {
    _oturumKaynagi?.oturum.removeListener(_oturumDegisti);
    _oturumKaynagi?.erisimHatasi.removeListener(_oturumDegisti);
    baglantiOlayi?.removeListener(_baglantiSesli);
    _zamanlayici?.cancel();
    unawaited(_abonelik?.cancel());
    unawaited(tanima.iptal());
    unawaited(mikrofon?.kapat());
    metin.dispose();
    super.dispose();
  }
}
