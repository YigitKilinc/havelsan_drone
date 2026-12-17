"""harita_node komut listesini yeniden yazarken istek kimliğini korur (ROS gerekir, yoksa atlanır)"""
import pytest

pytest.importorskip('rclpy')
pytest.importorskip('px4_msgs.msg')
msg = pytest.importorskip('drone_interfaces.msg')


def test_yeni_liste_istek_kimligini_ve_zamanlari_korur():
    from map_tools.harita_node import HaritaNode
    eski = msg.CommandList()
    eski.istek_id, eski.metin, eski.kaynak, eski.kuyruga_ekle = 'k-3-7', 'armadaya git', 'llm', True
    eski.t_metin_geldi.sec = 42
    yeni = HaritaNode.yeni_liste(eski, [{'komut': 'git_koordinat', 'enlem': 39.9, 'boylam': 32.8}])
    assert yeni.istek_id == 'k-3-7'
    assert (yeni.metin, yeni.kaynak, yeni.kuyruga_ekle, yeni.t_metin_geldi.sec) == ('armadaya git', 'llm', True, 42)
    assert [a.komut for a in yeni.adimlar] == ['git_koordinat']
