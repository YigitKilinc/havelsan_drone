#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""telsiz köprüsü: ros2 launch mobile_bridge telsiz.launch.py [token:=GIZLI] [tls:=false]
[ortak_token_modu:=operator|izleyici|kapali] [admin_token:=YONETICI_ANAHTARI]

Verilmeyen (boş) argümanlar config/telsiz.yaml'daki değeri EZMEZ: yaml'a yazılan token/tls/mod geçerli
kalır. token ve admin_token yaml'da da boşsa düğüm her açılışta rastgele üretir (telefona QR ile verilir)."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

ARGUMANLAR = {
    # ad: (açıklama, dönüştürücü)
    'token': ('ortak token (boş = yaml / rastgele)', str),
    'admin_token': ('yönetici anahtarı (boş = yaml / rastgele)', str),
    'ortak_token_modu': ('operator | izleyici | kapali (boş = yaml)', str),
    'tls': ('true | false (boş = yaml; false = şifresiz ws://)', lambda v: v.strip().lower() in ('1', 'true', 'yes')),
}


def _dugum(context):
    ayar = os.path.join(get_package_share_directory('mobile_bridge'), 'config', 'telsiz.yaml')
    ustune = {}
    for ad, (_, cevir) in ARGUMANLAR.items():
        deger = LaunchConfiguration(ad).perform(context)
        if deger != '':
            # sayısal token (ör. 1234) sayı olarak okunmasın: düğüm string bekliyor
            ustune[ad] = cevir(deger)
    return [Node(package='mobile_bridge', executable='telsiz_koprusu', name='telsiz_koprusu',
                 output='screen', parameters=[ayar, ustune] if ustune else [ayar])]


def generate_launch_description():
    return LaunchDescription(
        [DeclareLaunchArgument(ad, default_value='', description=aciklama)
         for ad, (aciklama, _) in ARGUMANLAR.items()]
        + [OpaqueFunction(function=_dugum)])
