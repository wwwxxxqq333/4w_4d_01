import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, RegisterEventHandler, TimerAction, GroupAction
from launch.conditions import IfCondition
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.actions import IncludeLaunchDescription
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, SetRemap


def generate_launch_description():
    pkg_share = get_package_share_directory("manda_description")
    nav2_share = get_package_share_directory("nav2_bringup")
    mppi_h_share = get_package_share_directory("mppi_h")

    # ---- URDF ---------------------------------------------------------------
    urdf_file = os.path.join(pkg_share, "urdf", "fwids_vehicle.urdf")
    with open(urdf_file, "r") as f:
        robot_description = f.read()

    controller_yaml = os.path.join(pkg_share, "config", "fwids_controllers_ros2.yaml")
    robot_description = robot_description.replace(
        "config/fwids_controllers_ros2.yaml", controller_yaml)

    # ---- launch arguments ---------------------------------------------------
    use_gui = LaunchConfiguration("use_gui", default="true")
    spawn_robot = LaunchConfiguration("spawn_robot", default="true")

    # ---- Gazebo -------------------------------------------------------------
    world = LaunchConfiguration("world", default=os.path.join(
        pkg_share, "worlds", "aquaponics_map.world"))
    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(get_package_share_directory("gazebo_ros"), "launch", "gazebo.launch.py")
        ),
        launch_arguments={
            "world": world,
            "gui": use_gui,
            "verbose": "true",
        }.items(),
    )

    # ---- robot_state_publisher ----------------------------------------------
    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="screen",
        parameters=[{"robot_description": robot_description, "use_sim_time": True}],
    )

    # ---- kinematic controller -----------------------------------------------
    kinematic_controller = Node(
        package="manda_description",
        executable="fwids_kinematic_controller.py",
        name="fwids_kinematic_controller",
        output="screen",
    )

    # ---- odom -> base_footprint TF bridge -----------------------------------
    odom_tf_publisher = Node(
        package="manda_description",
        executable="odom_tf_publisher.py",
        name="odom_tf_publisher",
        output="screen",
        parameters=[{"use_sim_time": True}],
    )

    # ---- spawn robot --------------------------------------------------------
    spawn_entity = Node(
        package="gazebo_ros",
        executable="spawn_entity.py",
        name="spawn_fwids_vehicle",
        output="screen",
        arguments=["-topic", "robot_description",
                   "-entity", "fwids_vehicle",
                   "-x", "0.0", "-y", "0.0", "-z", "0.15"],
        condition=IfCondition(spawn_robot),
    )

    # ---- load controllers ---------------------------------------------------
    load_joint_state_broadcaster = ExecuteProcess(
        cmd=["ros2", "control", "load_controller", "--set-state", "active",
             "joint_state_broadcaster"],
        output="screen",
        condition=IfCondition(spawn_robot),
    )

    steer_names = [
        "front_left_steer_controller", "front_right_steer_controller",
        "rear_left_steer_controller", "rear_right_steer_controller",
    ]
    rotor_names = [
        "front_left_rotor_controller", "front_right_rotor_controller",
        "rear_left_rotor_controller", "rear_right_rotor_controller",
    ]

    steer_loaders = [
        ExecuteProcess(
            cmd=["ros2", "control", "load_controller", "--set-state", "active", n],
            output="screen",
            condition=IfCondition(spawn_robot),
        )
        for n in steer_names
    ]
    rotor_loaders = [
        ExecuteProcess(
            cmd=["ros2", "control", "load_controller", "--set-state", "active", n],
            output="screen",
            condition=IfCondition(spawn_robot),
        )
        for n in rotor_names
    ]

    # ---- scan filter (ScanShadowsFilter + RangeFilter) -----------------------
    scan_filter = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_share, "launch", "scan_filter_launch.py")
        ),
    )

    # ==========================================================================
    # 核心改动区域：Nav2 Bringup 与 权限隔离
    # ==========================================================================
    params_file = os.path.join(pkg_share, "config", "nav2_params.yaml")
    default_map = os.path.normpath(
        os.path.join(pkg_share, "..", "..", "..", "..", "aquaponics_map_new.yaml"))
    map_file = LaunchConfiguration("map", default=default_map)
    use_slam = LaunchConfiguration("slam", default="False")

    nav2_bringup = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(nav2_share, "launch", "bringup_launch.py")
        ),
        launch_arguments={
            "map": map_file,
            "params_file": params_file,
            "use_sim_time": "true",
            "slam": use_slam,
            "use_composition": "False",
        }.items(),
    )

    # 使用 GroupAction 包装 Nav2，把官方控制器的输出引流到黑洞 (dummy) 话题
    # 这样行为树 (BT) 依然能正常运转，但不会对小车产生任何实际物理控制
    nav2_isolated_group = GroupAction([
        SetRemap(src='/cmd_vel', dst='/cmd_vel_dummy_blackhole'),
        SetRemap(src='/cmd_vel_nav', dst='/cmd_vel_nav_dummy_blackhole'),
        nav2_bringup
    ])
    # ==========================================================================

    # ---- grid_map preprocessor (feeds MPPI-H required maps) ------------------
    grid_map_preprocessor = Node(
        package="manda_description",
        executable="grid_map_preprocessor.py",
        name="grid_map_preprocessor",
        output="screen",
    )

    # ---- MPPI-H hybrid controller (3D / 4D) ----------------------------------
    # 由于上面的 Nav2 被重映射了，这个节点将成为全场唯一合法的 /cmd_vel 发布者！
    mppi_h_config = os.path.join(mppi_h_share, "config", "mppi_h.yaml")
    mppi_h_lib = os.path.join(mppi_h_share, "..", "lib", "mppi_h")
    # Prepend mppi_h lib dir so the node can find its .so files
    os.environ["LD_LIBRARY_PATH"] = (
        mppi_h_lib + ":" + os.environ.get("LD_LIBRARY_PATH", "/usr/lib"))
    mppi_h_node = Node(
        package="mppi_h",
        executable="mppi_h_node",
        name="mppi_h",
        output="screen",
        parameters=[mppi_h_config],
    )

    # ---- auto-set initial pose for AMCL --------------------------------------
    set_initial_pose = Node(
        package="manda_description",
        executable="set_initial_pose.py",
        name="set_initial_pose",
        output="screen",
    )

    # ---- RViz with nav2 config ----------------------------------------------
    rviz = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        arguments=["-d", os.path.join(nav2_share, "rviz", "nav2_default_view.rviz")],
        parameters=[{"use_sim_time": True}],
    )

    # ---- event chain --------------------------------------------------------
    chain = [
        RegisterEventHandler(
            event_handler=OnProcessExit(
                target_action=spawn_entity,
                on_exit=[TimerAction(period=3.0, actions=[load_joint_state_broadcaster])],
            )
        ),
    ]
    prev = load_joint_state_broadcaster
    for sl in steer_loaders:
        chain.append(RegisterEventHandler(
            event_handler=OnProcessExit(target_action=prev, on_exit=[sl])))
        prev = sl
    for rl in rotor_loaders:
        chain.append(RegisterEventHandler(
            event_handler=OnProcessExit(target_action=prev, on_exit=[rl])))
        prev = rl

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "use_gui", default_value="true",
                description="Launch Gazebo client GUI"),
            DeclareLaunchArgument(
                "world", default_value=os.path.join(pkg_share, "worlds", "aquaponics_map.world"),
                description="Gazebo world file"),
            DeclareLaunchArgument(
                "slam", default_value="False",
                description="Whether to run SLAM (True) or use a pre-built map (False)"),
            DeclareLaunchArgument(
                "map", default_value=default_map,
                description="Path to map YAML file (only used when slam:=False)"),
            gazebo,
            robot_state_publisher,
            kinematic_controller,
            odom_tf_publisher,
            spawn_entity,
            scan_filter,
            nav2_isolated_group, # <--- 替换为带有权限隔离的 Nav2
            grid_map_preprocessor,
            mppi_h_node,         # <--- 真正的王者上位接管控制权
            set_initial_pose,
            rviz,
            # Auto-activate lifecycle nodes after bond timeout window
            TimerAction(
                period=12.0,
                actions=[
                    Node(
                        package="manda_description",
                        executable="activate_lifecycle.py",
                        name="activate_lifecycle",
                        output="screen",
                        parameters=[{"use_sim_time": True}],
                    )
                ],
            ),
        ] + chain
    )