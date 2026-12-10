import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../baglanti/telsiz_istemcisi.dart';
import '../durum/modeller.dart';
import '../protokol/baglanti_adresi.dart';
import 'admin_kontrolcusu.dart';
import 'admin_modelleri.dart';

const adminAnahtariKaydi = 'adminAnahtari';

/// Anahtar girilmeden, kayıtlı adresteki kişisel token (yönetici rolündeyse) ile girildi.
const adminKullaniciModuKaydi = 'adminKullaniciModu';

typedef AdminBaglantiUretici = TelsizBaglantisi Function(String adminAnahtari);

/// [adminAnahtari] boşsa yalnızca rol istenir; köprü adresteki kişisel token'ın yönetici olup olmadığına bakar.
TelsizBaglantisi _gercekBaglanti(String adminAnahtari) =>
    TelsizIstemcisi(merhabaEk: {'rol': 'admin', if (adminAnahtari.isNotEmpty) 'admin_token': adminAnahtari});

/// Yönetici ekranı: köprünün canlı günlüğü ve kişisel kullanıcılar
/// (ekle, rol değiştir, token iptal/yenile, kişisel adres göster).
/// Giriş: köprünün terminalde bastığı "Yönetici anahtarı" ya da yönetici rolündeki kişisel token.
class AdminEkrani extends StatefulWidget {
  const AdminEkrani({super.key, required this.adres, this.baglantiUretici = _gercekBaglanti});

  /// Kayıtlı sunucu adresi (wss://IP:8765/telsiz?token=...&parmakizi=...).
  final String adres;
  final AdminBaglantiUretici baglantiUretici;

  @override
  State<AdminEkrani> createState() => _AdminEkraniState();
}

class _AdminEkraniState extends State<AdminEkrani> {
  final _anahtarKutusu = TextEditingController();
  AdminKontrolcusu? _k;
  String _anahtar = '';
  bool _kaydedildi = false;
  String? _girisHatasi;

  @override
  void initState() {
    super.initState();
    _kayitliAnahtariYukle();
  }

  @override
  void dispose() {
    _k?.removeListener(_izle);
    _k?.dispose();
    _anahtarKutusu.dispose();
    super.dispose();
  }

  Future<void> _kayitliAnahtariYukle() async {
    final p = await SharedPreferences.getInstance();
    final kayitli = p.getString(adminAnahtariKaydi) ?? '';
    final kullaniciModu = p.getBool(adminKullaniciModuKaydi) ?? false;
    if ((kayitli.isNotEmpty || kullaniciModu) && mounted) {
      _kaydedildi = true;
      await _girisYap(kayitli);
    }
  }

  Future<void> _girisYap(String anahtar) async {
    final a = BaglantiAdresi.coz(widget.adres);
    if (a == null) {
      setState(() => _girisHatasi = 'Önce sunucu adresini girin (sohbet ekranı → menü → Sunucu adresi / QR ile bağlan)');
      return;
    }
    _k?.removeListener(_izle);
    _k?.dispose();
    final k = AdminKontrolcusu(baglanti: widget.baglantiUretici(anahtar), adres: a);
    k.addListener(_izle);
    setState(() {
      _k = k;
      _anahtar = anahtar;
      _girisHatasi = null;
    });
    await k.baslat();
  }

  void _izle() {
    final k = _k;
    if (k == null || !mounted) return;
    if (k.bagli && !_kaydedildi) {
      _kaydedildi = true; // giriş yalnızca işe yaradıktan sonra saklanır
      final anahtar = _anahtar;
      SharedPreferences.getInstance().then((p) async {
        if (anahtar.isEmpty) {
          await p.remove(adminAnahtariKaydi);
          await p.setBool(adminKullaniciModuKaydi, true);
        } else {
          await p.setString(adminAnahtariKaydi, anahtar);
          await p.remove(adminKullaniciModuKaydi);
        }
      });
    }
    if (k.verilenAdres != null) _adresiGoster(k);
    if (k.durum == BaglantiDurumu.hata && !_kaydedildi) {
      // yanlış anahtar: giriş formuna dön
      final hata = k.baglantiHatasi ?? 'bağlanılamadı';
      k.removeListener(_izle);
      scheduleMicrotask(k.dispose); // bildirim sürerken dispose edilmez
      setState(() {
        _k = null;
        _girisHatasi = hata;
      });
    } else {
      setState(() {});
    }
  }

  void _adresiGoster(AdminKontrolcusu k) {
    final a = k.verilenAdres;
    if (a == null) return;
    k.adresiTemizle(); // bildirmeden: aynı adres iki kez gösterilmesin
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      showDialog<void>(
        context: context,
        builder: (dialog) {
          final metin = a.adres.isEmpty ? a.token : a.adres;
          return AlertDialog(
            key: const Key('adresDialogu'),
            title: Text('${a.ad} (${a.rol.etiket})'),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(a.adres.isEmpty
                      ? 'Köprü adres tabanını bilmiyor; yalnızca token:'
                      : 'Kişisel bağlantı. Yalnızca ${a.ad} ile paylaşın; token içerir:'),
                  const SizedBox(height: 8),
                  SelectableText(metin, key: const Key('kisiselAdres'), style: const TextStyle(fontSize: 12)),
                  const SizedBox(height: 12),
                  Text(
                    'QR için bilgisayarda:\npython3 scripts/qr_olustur.py --kullanici "${a.ad}"',
                    style: const TextStyle(fontSize: 12, color: Color(0xFF9B9B9B)),
                  ),
                ],
              ),
            ),
            actions: [
              TextButton(
                key: const Key('adresKopyala'),
                onPressed: () => Clipboard.setData(ClipboardData(text: metin)),
                child: const Text('Kopyala'),
              ),
              TextButton(onPressed: () => Navigator.pop(dialog), child: const Text('Kapat')),
            ],
          );
        },
      );
    });
  }

  Future<void> _cikis() async {
    final p = await SharedPreferences.getInstance();
    await p.remove(adminAnahtariKaydi);
    await p.remove(adminKullaniciModuKaydi);
    _k?.removeListener(_izle);
    _k?.dispose();
    if (!mounted) return;
    setState(() {
      _k = null;
      _kaydedildi = false;
      _girisHatasi = null;
      _anahtarKutusu.clear();
    });
  }

  @override
  Widget build(BuildContext context) => _k == null ? _giris() : _yonetim(_k!);

  Widget _giris() => Scaffold(
    appBar: AppBar(title: const Text('Yönetici girişi')),
    body: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            'Köprü açılırken terminalde basılan "Yönetici anahtarı"nı girin. '
            'Boş bırakırsanız bu telefondaki kayıtlı adresin kişisel token\'ı denenir '
            '(yalnızca rolü "yönetici" ise girer).',
          ),
          const SizedBox(height: 16),
          TextField(
            key: const Key('adminAnahtari'),
            controller: _anahtarKutusu,
            obscureText: true,
            autocorrect: false,
            enableSuggestions: false,
            decoration: InputDecoration(labelText: 'Yönetici anahtarı', errorText: _girisHatasi, errorMaxLines: 4),
            onSubmitted: (_) => _gonder(),
          ),
          const SizedBox(height: 16),
          FilledButton(key: const Key('adminGiris'), onPressed: _gonder, child: const Text('Giriş')),
        ],
      ),
    ),
  );

  void _gonder() {
    _kaydedildi = false;
    _girisYap(_anahtarKutusu.text.trim());
  }

  Widget _yonetim(AdminKontrolcusu k) {
    final bagli = k.bagli;
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Yönetici'),
          actions: [
            Tooltip(
              message: bagli ? 'Bağlı' : (k.baglantiHatasi ?? 'Bağlanıyor…'),
              child: Icon(Icons.circle, size: 12, color: bagli ? Colors.greenAccent : Colors.orangeAccent),
            ),
            IconButton(tooltip: 'Yenile', icon: const Icon(Icons.refresh), onPressed: bagli ? k.yenile : null),
            IconButton(tooltip: 'Çıkış (anahtarı unut)', icon: const Icon(Icons.logout), onPressed: _cikis),
          ],
          bottom: TabBar(
            tabs: [
              const Tab(text: 'Günlük'),
              Tab(text: 'Kullanıcılar (${k.kullanicilar.length})'),
            ],
          ),
        ),
        body: Column(
          children: [
            if (!bagli)
              MaterialBanner(
                content: Text(k.baglantiHatasi ?? 'Köprüye bağlanılıyor…'),
                actions: const [SizedBox.shrink()],
              ),
            if (k.uyari != null)
              MaterialBanner(
                key: const Key('adminUyari'),
                backgroundColor: const Color(0xFF4A2020),
                content: Text(k.uyari!),
                actions: const [SizedBox.shrink()],
              ),
            Expanded(
              child: TabBarView(children: [_GunlukSekmesi(k: k), _KullaniciSekmesi(k: k)]),
            ),
          ],
        ),
      ),
    );
  }
}

String _iki(int n) => n.toString().padLeft(2, '0');
String _saat(DateTime t) => '${_iki(t.hour)}:${_iki(t.minute)}:${_iki(t.second)}';
class _GunlukSekmesi extends StatefulWidget {
  const _GunlukSekmesi({required this.k});
  final AdminKontrolcusu k;

  @override
  State<_GunlukSekmesi> createState() => _GunlukSekmesiState();
}

class _GunlukSekmesiState extends State<_GunlukSekmesi> with AutomaticKeepAliveClientMixin {
  bool _yalnizcaUyari = false;

  @override
  bool get wantKeepAlive => true;

  static Color _renk(LogSeviyesi s) => switch (s) {
    LogSeviyesi.hata => const Color(0xFFFF6B6B),
    LogSeviyesi.uyari => const Color(0xFFFFB74D),
    LogSeviyesi.bilgi => const Color(0xFFCFCFCF),
  };

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final tumu = widget.k.loglar;
    final gorunen = _yalnizcaUyari ? [for (final l in tumu) if (l.seviye != LogSeviyesi.bilgi) l] : tumu;
    return Column(
      children: [
        SwitchListTile(
          key: const Key('yalnizcaUyari'),
          dense: true,
          title: const Text('Yalnızca uyarı ve hatalar'),
          value: _yalnizcaUyari,
          onChanged: (v) => setState(() => _yalnizcaUyari = v),
        ),
        Expanded(
          child: gorunen.isEmpty
              ? const Center(child: Text('Günlük boş'))
              : ListView.builder(
                  reverse: true, // en yeni altta, kendiliğinden o satırda açılır
                  itemCount: gorunen.length,
                  itemBuilder: (_, i) {
                    final l = gorunen[gorunen.length - 1 - i];
                    return Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 2),
                      child: SelectableText.rich(
                        TextSpan(
                          style: TextStyle(fontSize: 13, color: _renk(l.seviye)),
                          children: [
                            TextSpan(text: '${_saat(l.zaman)}  ', style: const TextStyle(color: Color(0xFF9B9B9B))),
                            TextSpan(text: l.mesaj),
                          ],
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}

Future<bool> _onayla(BuildContext context, String baslik, String metin, {String evet = 'Evet'}) async =>
    await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: Text(baslik),
        content: Text(metin),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Vazgeç')),
          TextButton(key: const Key('onayEvet'), onPressed: () => Navigator.pop(context, true), child: Text(evet)),
        ],
      ),
    ) ??
    false;

class _KullaniciSekmesi extends StatelessWidget {
  const _KullaniciSekmesi({required this.k});
  final AdminKontrolcusu k;

  static String _modMetni(String mod) => switch (mod) {
    'izleyici' => 'Ortak token: yalnızca izleyici (komut veremez). Operatörlere kişisel token verin.',
    'operator' => 'Ortak token: operatör yetkili (eski davranış). Köprüyü ortak_token_modu:=izleyici ile açın.',
    'kapali' => 'Ortak token: kapalı. Yalnızca kişisel token\'lar girer.',
    _ => '',
  };

  Future<void> _ekle(BuildContext context) async {
    final ad = TextEditingController();
    var rol = KullaniciRolu.operator;
    final sonuc = await showDialog<(String, KullaniciRolu)>(
      context: context,
      builder: (_) => StatefulBuilder(
        builder: (context, setState) => AlertDialog(
          title: const Text('Kullanıcı ekle'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                key: const Key('kullaniciAd'),
                controller: ad,
                autofocus: true,
                maxLength: 40,
                decoration: const InputDecoration(labelText: 'Ad'),
              ),
              DropdownButton<KullaniciRolu>(
                key: const Key('kullaniciRol'),
                isExpanded: true,
                value: rol,
                items: [for (final r in KullaniciRolu.values) DropdownMenuItem(value: r, child: Text(r.etiket))],
                onChanged: (r) => setState(() => rol = r ?? rol),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('Vazgeç')),
            TextButton(
              key: const Key('kullaniciEkleOnay'),
              onPressed: () {
                if (ad.text.trim().isEmpty) return;
                Navigator.pop(context, (ad.text.trim(), rol));
              },
              child: const Text('Ekle'),
            ),
          ],
        ),
      ),
    );
    ad.dispose();
    if (sonuc != null) k.kullaniciEkle(sonuc.$1, sonuc.$2);
  }

  Future<void> _islem(BuildContext context, KullaniciKaydi u, String secim) async {
    switch (secim) {
      case 'adres':
        k.adresIste(u.id);
      case 'iptal':
        if (await _onayla(context, 'Token iptal edilsin mi?',
            '${u.ad} artık bağlanamaz; açık oturumu kapanır (komut vermişse drone durdurulur). '
            'Sonra "Token\'ı yenile" ile yeniden açabilirsiniz.', evet: 'İptal et')) {
          k.tokenIptal(u.id);
        }
      case 'yenile':
        if (await _onayla(context, 'Token yenilensin mi?',
            '${u.ad} için eski token/QR geçersiz olur, açık oturumu kapanır ve yeni bir adres üretilir.',
            evet: 'Yenile')) {
          k.tokenYenile(u.id);
        }
      default:
        final rol = KullaniciRolu.kodundan(secim.replaceFirst('rol_', ''));
        if (rol != null &&
            await _onayla(context, 'Rol değişsin mi?',
                '${u.ad}: ${u.rol.etiket} → ${rol.etiket}. Açık oturumu kapanır, yeni rolle yeniden bağlanır.',
                evet: 'Değiştir')) {
          k.rolDegistir(u.id, rol);
        }
    }
  }

  @override
  Widget build(BuildContext context) {
    final mod = _modMetni(k.ortakTokenModu);
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
          child: Row(
            children: [
              Expanded(
                child: Text(mod, style: const TextStyle(fontSize: 12, color: Color(0xFF9B9B9B))),
              ),
              const SizedBox(width: 8),
              FilledButton.icon(
                key: const Key('kullaniciEkle'),
                onPressed: k.bagli ? () => _ekle(context) : null,
                icon: const Icon(Icons.person_add, size: 18),
                label: const Text('Ekle'),
              ),
            ],
          ),
        ),
        Expanded(
          child: k.kullanicilar.isEmpty
              ? const Center(child: Text('Kişisel kullanıcı yok'))
              : ListView.builder(
                  itemCount: k.kullanicilar.length,
                  itemBuilder: (_, i) {
                    final u = k.kullanicilar[i];
                    return ListTile(
                      key: Key('kullanici_${u.id}'),
                      leading: Icon(u.iptal ? Icons.person_off : Icons.person),
                      title: Text(
                        u.ad,
                        style: TextStyle(
                          fontWeight: FontWeight.w600,
                          decoration: u.iptal ? TextDecoration.lineThrough : null,
                        ),
                      ),
                      subtitle: Text('${u.rol.etiket}${u.iptal ? " · erişim iptal edildi" : ""}'),
                      trailing: PopupMenuButton<String>(
                        key: Key('menu_${u.id}'),
                        enabled: k.bagli,
                        onSelected: (v) => _islem(context, u, v),
                        itemBuilder: (_) => [
                          if (!u.iptal) const PopupMenuItem(value: 'adres', child: Text('Kişisel adresi göster')),
                          for (final r in KullaniciRolu.values)
                            if (r != u.rol) PopupMenuItem(value: 'rol_${r.kod}', child: Text('Rol: ${r.etiket} yap')),
                          if (!u.iptal) const PopupMenuItem(value: 'iptal', child: Text('Token\'ı iptal et')),
                          const PopupMenuItem(value: 'yenile', child: Text('Token\'ı yenile')),
                        ],
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }
}
