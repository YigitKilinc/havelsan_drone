#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""telsiz köprüsü: ros2 launch mobile_bridge telsiz.launch.py [token:=GIZLI] [tls:=false]
[ortak_token_modu:=operator|izleyici|kapali] [admin_token:=YONETICI_ANAHTARI]"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    ayar = os.path.join(get_package_share_directory('mobile_bridge'), 'config', 'telsiz.yaml')
    return LaunchDescription([
        DeclareLaunchArgument('token', default_value='1453', description='sabit token (boş = rastgele)'),
        DeclareLaunchArgument('tls', default_value='true', description='false = şifresiz ws://'),
        DeclareLaunchArgument('ortak_token_modu', default_value='operator',
                              description='ortak token: operator | izleyici | kapali'),
        DeclareLaunchArgument('admin_token', default_value='1453', description='boş = her açılışta rastgele'),
        Node(package='mobile_bridge', executable='telsiz_koprusu', name='telsiz_koprusu',
             output='screen', parameters=[ayar, {'token': ParameterValue(LaunchConfiguration('token'), value_type=str),
                                                 'ortak_token_modu': LaunchConfiguration('ortak_token_modu'),
                                                 # '1453' sayı olarak okunmasın: düğüm string bekliyor
                                                 'admin_token': ParameterValue(LaunchConfiguration('admin_token'),
                                                                               value_type=str),
                                                 'tls': ParameterValue(LaunchConfiguration('tls'),
                                                                       value_type=bool)}]),
    ])
