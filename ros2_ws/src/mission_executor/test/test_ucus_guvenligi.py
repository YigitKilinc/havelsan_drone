"""Uçuş güvenliği düzeltmeleri (bkz. docs/HATA_DUZELTMELERI.md):

- kalkışta sınırsız ARM/OFFBOARD tekrarının olmaması, pilot/failsafe devralınca kontrolün geri alınmaması
- bayat telemetride ACİL DUR'un durum ve hedefi de sıfırlaması
- PX4 LAND/RTL'deyken yörünge setpoint'inin susması (iniş algılayıcısı karışmasın)
- `yerde` bilgisinin VehicleStatus.takeoff_time ile belirlenmesi

Gerçek MissionExecutorNode sahte bir PX4 arayüzüyle kurulur (ROS + px4_msgs gerekir, yoksa atlanır).
"""
import pytest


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
    """durumu test içinden değiştirilebilen, çağrıları sayan PX4Interface yüzeyi (başlangıçta yerde)"""

    def __init__(self):
        from mission_executor.safety import Poz
        self._Poz = Poz
        self.hazir = True
        self.armed = False
        self.havada = False
        self.yerde = True
        self.offboardda = False
        self.nav_state = 4
        self.pre_flight_checks_pass = True
        self.batarya_orani, self.ref_latlon = 1.0, None
        self.telemetri_yasi_s = 0.0
        self.vx = self.vy = self.vz = 0.0
        self.z = 0.0
        self.hedef_x = self.hedef_y = self.hedef_z = 0.0
        self.setpoint_x = self.setpoint_y = self.setpoint_z = 0.0
        self.cagri = {'arm': 0, 'disarm': 0, 'offboard_moduna_gec': 0}
        self.yorunge = []

    def poz(self):
        return self._Poz(0.0, 0.0, self.z, 0.0)

    def hedef_yayinla(self, x, y, z, yaw=0.0):
        self.hedef_x, self.hedef_y, self.hedef_z = x, y, z

    def arm(self):
        self.cagri['arm'] += 1

    def disarm(self):
        self.cagri['disarm'] += 1

    def offboard_moduna_gec(self):
        self.cagri['offboard_moduna_gec'] += 1

    def setpoint_yayinla(self, dt=0.05, yorunge=True):
        self.yorunge.append(yorunge)

    def __getattr__(self, ad):  # hiz_ayarla, inis_yap, eve_don...: no-op
        return lambda *a, **k: None


class Saat:
    def __init__(self):
        self.t = 100.0


@pytest.fixture
def yurutucu():
    from types import SimpleNamespace

    from mission_executor import executor_node as en
    rclpy.init()
    n = en.MissionExecutorNode()
    n.timer.cancel()  # döngüyü testler elle sürer
    n.px4 = SahtePX4()
    n._setpoint_hazir = True
    n.durum = en.BEKLEMEDE
    n.geri = []
    n.pub_feedback = SimpleNamespace(publish=lambda f: n.geri.append((f.durum, f.mesaj, f.istek_id)))
    saat = Saat()
    n._simdi = lambda: saat.t
    n.saat = saat
    yield n
    n.destroy_node()
    rclpy.shutdown()


def _liste(adimlar, istek_id='i-1'):
    from drone_interfaces.msg import CommandList, DroneCommand
    m = CommandList()
    m.adimlar = [DroneCommand(**a) for a in adimlar]
    m.istek_id, m.kuyruga_ekle, m.metin, m.kaynak = istek_id, False, 'test', 'llm'
    return m


def _ilerle(n, saniye, adim=0.05):
    for _ in range(int(round(saniye / adim))):
        n.saat.t += adim
        n._dongu()


KALK = {'komut': 'kalk', 'metre': 5.0}


# ---------------------------------------------------------------- K1: kalkış ARM/OFFBOARD döngüsü
@ros_gerekli
def test_kalkis_arm_kabul_edilmezse_sinirli_sure_sonra_iptal(yurutucu):
    from mission_executor.executor_node import BEKLEMEDE
    yurutucu.px4.pre_flight_checks_pass = False
    yurutucu._komut_listesi_cb(_liste([KALK]))
    _ilerle(yurutucu, 30.0)
    # 10 sn'lik süre dolunca deneme biter: 30 sn boyunca ARM spam'i yok
    assert yurutucu.px4.cagri['arm'] <= 12
    sonraki = yurutucu.px4.cagri['arm']
    _ilerle(yurutucu, 10.0)
    assert yurutucu.px4.cagri['arm'] == sonraki
    assert yurutucu.durum == BEKLEMEDE and yurutucu.aktif is None
    durum, mesaj, kimlik = yurutucu.geri[-1]
    assert durum == 'HATA' and 'ön uçuş' in mesaj and kimlik == 'i-1'


@ros_gerekli
def test_pilot_kalkista_disarm_ederse_yeniden_arm_edilmez(yurutucu):
    yurutucu._komut_listesi_cb(_liste([KALK]))
    yurutucu.px4.armed = yurutucu.px4.offboardda = True  # PX4 kabul etti
    _ilerle(yurutucu, 0.5)
    armlar = yurutucu.px4.cagri['arm']
    yurutucu.px4.armed = yurutucu.px4.offboardda = False  # pilot RC ile disarm etti
    _ilerle(yurutucu, 5.0)
    assert yurutucu.px4.cagri['arm'] == armlar  # zorla yeniden ARM yok
    assert yurutucu.aktif is None and yurutucu.geri[-1][0] == 'HATA'


@ros_gerekli
def test_pilot_kalkista_moda_mudahale_ederse_offboard_geri_alinmaz(yurutucu):
    yurutucu._komut_listesi_cb(_liste([KALK]))
    yurutucu.px4.armed = yurutucu.px4.offboardda = True
    _ilerle(yurutucu, 0.5)
    istek = yurutucu.px4.cagri['offboard_moduna_gec']
    yurutucu.px4.offboardda, yurutucu.px4.nav_state = False, 2  # pilot POSCTL'e aldı
    yurutucu.px4.havada, yurutucu.px4.yerde = True, False
    _ilerle(yurutucu, 5.0)
    assert yurutucu.px4.cagri['offboard_moduna_gec'] == istek
    assert yurutucu.aktif is None and 'offboard' in yurutucu.geri[-1][1]


@ros_gerekli
def test_normal_kalkis_hala_tamamlanir(yurutucu):
    from mission_executor.executor_node import HAVADA
    yurutucu._komut_listesi_cb(_liste([KALK]))
    yurutucu.px4.armed = yurutucu.px4.offboardda = True
    yurutucu.px4.havada, yurutucu.px4.yerde = True, False
    yurutucu.px4.z = yurutucu.px4.hedef_z  # hedefe vardı
    _ilerle(yurutucu, 3.0)
    assert yurutucu.durum == HAVADA and any("'kalk' adımı tamamlandı" in m for _, m, _ in yurutucu.geri)


# ---------------------------------------------------------------- K2: bayat telemetride ACİL DUR
@ros_gerekli
def test_bayat_telemetride_acil_dur_kalkis_durumunu_ve_hedefi_sifirlar(yurutucu):
    from mission_executor.executor_node import BEKLEMEDE, KALKIYOR
    yurutucu._komut_listesi_cb(_liste([KALK], 'k-7'))
    assert yurutucu.durum == KALKIYOR
    yurutucu.px4.setpoint_z = -0.5  # drone'un o an komut aldığı nokta
    yurutucu.px4.hazir = False  # telemetri kısa süreliğine bayat
    yurutucu._komut_listesi_cb(_liste([{'komut': 'dur'}], 'k-8'))
    assert yurutucu.durum == BEKLEMEDE and yurutucu.aktif is None
    assert yurutucu.px4.hedef_z == -0.5  # iptal edilen 5 m'lik hedef bırakıldı
    assert yurutucu.geri[-1][0] == 'ACIL_DURDURULDU' and yurutucu.geri[-1][2] == 'k-8'
    yurutucu.px4.hazir = True  # telemetri döndü: kalkış denetimi kaldığı yerden SÜRMEZ
    armlar = yurutucu.px4.cagri['arm']
    _ilerle(yurutucu, 3.0)
    assert yurutucu.px4.cagri['arm'] == armlar


# ---------------------------------------------------------------- iniş: yörünge setpoint'i susar
@ros_gerekli
def test_px4_landdeyken_yorunge_setpointi_yayinlanmaz(yurutucu):
    from mission_executor.px4_interface import NAV_AUTO_LAND, NAV_OFFBOARD
    p = yurutucu.px4
    p.armed = p.offboardda = p.havada = True
    p.yerde, p.nav_state = False, NAV_OFFBOARD
    yurutucu._komut_listesi_cb(_liste([{'komut': 'in'}]))
    yurutucu.saat.t += 0.05
    yurutucu._dongu()
    assert p.yorunge[-1] is True  # PX4 henüz LAND'e geçmedi: drone yerinde tutulur
    p.offboardda, p.nav_state = False, NAV_AUTO_LAND
    _ilerle(yurutucu, 1.0)
    assert not any(p.yorunge[-20:])  # LAND'de yalnızca kalp atışı
    p.armed, p.havada, p.yerde = False, False, True  # PX4 indi ve disarm etti
    _ilerle(yurutucu, 0.2)
    assert any('İniş başarıyla tamamlandı' in m for _, m, _ in yurutucu.geri)
    assert p.yorunge[-1] is True


# ---------------------------------------------------------------- yerde: takeoff_time
def test_yerde_takeoff_time_ile_belirlenir():
    pytest.importorskip('px4_msgs')
    from types import SimpleNamespace

    from mission_executor.px4_interface import PX4Interface
    p = SimpleNamespace(landed=None, arming_state=2, takeoff_time=0)
    yerde = PX4Interface.yerde.fget
    assert yerde(SimpleNamespace(**vars(p), armed=True)) is True  # armed ama kalkış algılanmadı
    p.takeoff_time = 123
    assert yerde(SimpleNamespace(**vars(p), armed=True)) is False
    assert yerde(SimpleNamespace(**vars(p), armed=False)) is True
