"""Yürütücünün istek kimliği / iptal davranışı.

Saf testler (KomutKuyrugu, IptalDefteri) her yerde çalışır; düğüm testleri gerçek MissionExecutorNode'u
sahte bir PX4 arayüzüyle kurar (ROS + px4_msgs gerekir, yoksa atlanır).
"""
import pytest

from mission_executor.istek import IptalDefteri, KomutKuyrugu


# ---------------------------------------------------------------- saf: kuyruk ve defter
def test_kuyruk_adimlari_kimlikleriyle_tutar():
    k = KomutKuyrugu()
    k.ekle(['a1', 'a2'], 'A')
    k.ekle(['b1'], 'B')
    assert len(k) == 3 and bool(k) and list(k) == ['a1', 'a2', 'b1']
    assert k.popleft() == ('a1', 'A')


def test_kuyruktan_yalnizca_o_istek_cikar_sira_korunur():
    k = KomutKuyrugu()
    k.ekle(['a1'], 'A')
    k.ekle(['b1', 'b2'], 'B')
    k.ekle(['c1'], 'C')
    assert k.istegi_cikar('B') == 2
    assert [k.popleft() for _ in range(len(k))] == [('a1', 'A'), ('c1', 'C')]
    assert k.istegi_cikar('') == 0 and not k


def test_iptal_defteri_sinirli_ve_bos_kimlik_yok():
    d = IptalDefteri(boyut=2)
    d.ekle('')
    for i in 'xyz':
        d.ekle(i)
    assert 'x' not in d and 'y' in d and 'z' in d and '' not in d


# ---------------------------------------------------------------- düğüm: gerçek yürütücü + sahte PX4
rclpy = None


def _ros_var():
    global rclpy
    try:
        import rclpy as r
        import px4_msgs.msg  # noqa: F401
        from drone_interfaces.msg import CommandList  # noqa: F401
        rclpy = r
        return True
    except ImportError:
        return False


ros_gerekli = pytest.mark.skipif(not _ros_var(), reason='ROS / px4_msgs yok')


class SahtePX4:
    """yürütücünün kullandığı PX4Interface yüzeyi: hep havada, offboard'da, telemetri taze"""

    def __init__(self):
        from mission_executor.safety import Poz
        self._Poz = Poz
        self.hazir = self.havada = self.offboardda = self.armed = True
        self.yerde = False
        self.batarya_orani, self.ref_latlon = 1.0, None
        self.nav_state, self.telemetri_yasi_s = 14, 0.0
        self.vx = self.vy = self.vz = 0.0
        self.hedefler = []

    def poz(self):
        return self._Poz(0.0, 0.0, -20.0, 0.0)

    def hedef_yayinla(self, x, y, z, yaw):
        self.hedefler.append((x, y, z))

    def __getattr__(self, ad):  # arm, disarm, hiz_ayarla, setpoint_yayinla, inis_yap...: no-op
        return lambda *a, **k: None


@pytest.fixture
def yurutucu():
    from types import SimpleNamespace

    from mission_executor import executor_node as en
    rclpy.init()
    n = en.MissionExecutorNode()
    n.timer.cancel()  # döngüyü testler elle sürer
    n.px4 = SahtePX4()
    n._setpoint_hazir = True
    n.durum = en.HAVADA
    n.geri = []
    n.pub_feedback = SimpleNamespace(publish=lambda f: n.geri.append((f.durum, f.mesaj, f.istek_id)))
    yield n
    n.destroy_node()
    rclpy.shutdown()


def _liste(adimlar, istek_id, kuyruga_ekle=False):
    from drone_interfaces.msg import CommandList, DroneCommand
    m = CommandList()
    m.adimlar = [DroneCommand(**a) for a in adimlar]
    m.istek_id, m.kuyruga_ekle, m.metin, m.kaynak = istek_id, kuyruga_ekle, 'test', 'llm'
    return m


def _iptal(n, istek_id):
    from std_msgs.msg import String
    n._istek_iptal_cb(String(data=istek_id))


BEKLE = {'komut': 'bekle', 'saniye': 30.0}
YUKSEL = {'komut': 'yuksel', 'metre': 5.0}


@ros_gerekli
def test_yurutulen_adimin_geri_bildirimi_kendi_kimligini_tasir(yurutucu):
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'k-1-1'))
    assert yurutucu.aktif is not None and yurutucu.aktif_istek_id == 'k-1-1'
    assert any(i == 'k-1-1' and 'saniye bekleniyor' in m for _, m, i in yurutucu.geri)


@ros_gerekli
def test_iptal_edilmis_istegin_komutu_yurutulmez(yurutucu):
    _iptal(yurutucu, 'k-1-2')
    yurutucu._komut_listesi_cb(_liste([YUKSEL], 'k-1-2'))
    assert yurutucu.aktif is None and not yurutucu.komut_kuyrugu
    assert yurutucu.px4.hedefler == []  # drone'a hiçbir hedef gitmedi
    assert yurutucu.geri[-1][0] == 'BILGI' and yurutucu.geri[-1][2] == 'k-1-2'


@ros_gerekli
def test_yaris_yurutulmeye_baslamis_iptal_edilen_istek_durdurulur(yurutucu):
    """parser iptalden hemen önce yayınlamış: komut yürütülmeye başladı, sonra iptal geldi"""
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'k-1-3'))
    assert yurutucu.aktif is not None
    _iptal(yurutucu, 'k-1-3')
    assert yurutucu.aktif is None and yurutucu.aktif_istek_id == ''
    durum, mesaj, kimlik = yurutucu.geri[-1]
    assert durum == 'BILGI' and 'durduruldu' in mesaj and kimlik == 'k-1-3'


@ros_gerekli
def test_baska_istegin_iptali_yurutulen_gorevi_etkilemez(yurutucu):
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'k-1-4'))
    _iptal(yurutucu, 'k-1-99')
    assert yurutucu.aktif is not None and yurutucu.aktif_istek_id == 'k-1-4'


@ros_gerekli
def test_kuyruktaki_iptal_edilen_istegin_adimlari_cikarilir(yurutucu):
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'A'))
    yurutucu._komut_listesi_cb(_liste([YUKSEL, BEKLE], 'B', kuyruga_ekle=True))
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'C', kuyruga_ekle=True))
    assert len(yurutucu.komut_kuyrugu) == 3
    _iptal(yurutucu, 'B')
    assert yurutucu.aktif_istek_id == 'A'  # yürütülen görev sürüyor
    assert len(yurutucu.komut_kuyrugu) == 1 and yurutucu.komut_kuyrugu.popleft()[1] == 'C'


@ros_gerekli
def test_yurutulen_istek_iptal_edilince_sonraki_istek_baslar(yurutucu):
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'A'))
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'B', kuyruga_ekle=True))
    _iptal(yurutucu, 'A')
    assert yurutucu.aktif is not None and yurutucu.aktif_istek_id == 'B'


@ros_gerekli
def test_kimliksiz_iptal_yok_sayilir(yurutucu):
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'k-1-5'))
    _iptal(yurutucu, '')
    assert yurutucu.aktif is not None


@ros_gerekli
def test_dur_iptal_edilmis_kimlikle_bile_calisir(yurutucu):
    """acil 'dur' hiçbir zaman engellenmez"""
    yurutucu._komut_listesi_cb(_liste([BEKLE], 'k-1-6'))
    _iptal(yurutucu, 'k-1-7')
    yurutucu._komut_listesi_cb(_liste([{'komut': 'dur'}], 'k-1-7'))
    assert yurutucu.aktif is None
    assert yurutucu.geri[-1][0] == 'ACIL_DURDURULDU'


@ros_gerekli
def test_red_geri_bildirimi_istek_kimligini_tasir(yurutucu):
    yurutucu._komut_listesi_cb(_liste([{'komut': 'yuksel', 'metre': 5000.0}], 'k-1-8'))
    durum, _, kimlik = yurutucu.geri[-1]
    assert durum == 'REDDEDILDI' and kimlik == 'k-1-8'
