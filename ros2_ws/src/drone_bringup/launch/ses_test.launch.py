"""gorev 3.2 / 3.4: yurutucusuz dogruluk testi (drone ucmaz)"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    launch_dir = os.path.join(get_package_share_directory('drone_bringup'), 'launch')

    def dahil(ad, kosul=None, **arg):
        return IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(launch_dir, ad)),
            launch_arguments=arg.items(), condition=kosul)

    return LaunchDescription([
        # latency_monitor paketi COLCON_IGNORE ile derleme dışı: varsayılan kapalı (yoksa launch çöker)
        DeclareLaunchArgument('gecikme', default_value='false', description='latency_monitor (derlenmişse)'),
        dahil('ses.launch.py', mod='dosya'),
        dahil('parser.launch.py'),
        dahil('gecikme.launch.py', IfCondition(LaunchConfiguration('gecikme'))),
    ])
