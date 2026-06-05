import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    pkg_share = get_package_share_directory("manda_description")

    # ---- ScanShadowsFilter + RangeFilter ----------------------------------
    # Removes LiDAR trailing shadow ghosts (edge refraction),
    # filters near-field blind-spot noise and out-of-range readings,
    # publishes /scan_filtered for costmap + SLAM consumption.
    scan_filter_node = Node(
        package="laser_filters",
        executable="scan_to_scan_filter_chain",
        name="scan_shadow_filter",
        output="screen",
        parameters=[
            os.path.join(pkg_share, "config", "scan_filter.yaml"),
            {"use_sim_time": True},
        ],
        remappings=[
            ("scan", "/scan"),
            ("scan_filtered", "/scan_filtered"),
        ],
    )

    return LaunchDescription([scan_filter_node])
