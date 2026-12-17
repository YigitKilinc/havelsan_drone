"""command_parser/parser_node: llm sürerken gelen ACİL DUR, eski cümlenin sonucunu geçersiz kılar
ve callback thread'leri llm kilidinde beklemez (ROS yoksa atlanır)."""
import threading
import time

import pytest

rclpy = pytest.importorskip('rclpy')
pytest.importorskip('drone_interfaces.msg')


class YavasCozucu:
    """'dur' dışındaki her cümlede llm gibi bekler"""

    def __init__(self, gercek):
        self.gercek = gercek
        self.basladi = threading.Event()

    def coz(self, ham):
        if 'dur' not in ham.lower():
            self.basladi.set()
            time.sleep(0.5)
        return self.gercek.coz(ham)


@pytest.fixture
def dugum():
    from rclpy.parameter import Parameter

    from command_parser.parser_node import ParserNode
    rclpy.init()
    n = ParserNode.__new__(ParserNode)
    ParserNode.__init__(n)
    n.set_parameters([Parameter('llm_acik', value=False)])
    n.yayinlar = []
    n.komut_pub = type('P', (), {'publish': lambda _s, m: n.yayinlar.append(m)})()
    n.feedback_pub = type('P', (), {'publish': lambda _s, m: None})()
    n.cozucu = YavasCozucu(n.cozucu)
    yield n
    n.destroy_node()
    rclpy.shutdown()


def test_llm_surerken_gelen_dur_eski_sonucu_gecersiz_kilar(dugum):
    dugum._isle('5 metre yüksel')
    assert dugum.cozucu.basladi.wait(2.0)  # işçi cümleyi çözmeye başladı
    t0 = time.monotonic()
    dugum._isle('DUR!')
    assert time.monotonic() - t0 < 0.3  # acil yol kilidi beklemedi
    time.sleep(1.0)  # eski cümlenin "llm"i biter
    komutlar = [[a.komut for a in m.adimlar] for m in dugum.yayinlar]
    assert komutlar == [['dur']]  # 'yüksel' dur'dan sonra yayınlanıp onu ezmedi


def test_normal_komut_hala_yayinlanir(dugum):
    dugum._isle('5 metre yüksel')
    time.sleep(1.0)
    assert [[a.komut for a in m.adimlar] for m in dugum.yayinlar] == [['yuksel']]
