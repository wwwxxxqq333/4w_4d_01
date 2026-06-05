# 一键启动全部（Gazebo 用 obstacle.world，有障碍物）
ros2 launch manda_description sim_nav_launch.py





空地：

￼
ros2 launch manda_description sim_nav_launch.py world:=<path-to-empty.world>


killall -9 gazebo
killall -9 gzserver
killall -9 gzclient

完整操作流程
终端 1：启动仿真（SLAM 模式）
￼
ros2 launch manda_description sim_nav_launch.py
此时 Gazebo 打开鱼菜共生地图，机器人 spawn 在 (0,0)，Nav2 + SLAM Toolbox 开始在线建图，RViz 会显示激光雷达扫描和正在构建的地图。

终端 2：键盘控制机器人
￼
ros2 run teleop_twist_keyboard teleop_twist_keyboard
如果 teleop_twist_keyboard 没安装，先装一下：

￼
sudo apt install ros-humble-teleop-twist-keyboard
操作按键：

￼
  u    i    o
  j    k    l
  m    ,    .
i — 前进
, — 后退
j — 左移
l — 右移
u — 左转（逆时针）
o — 右转（顺时针）
k — 停止
开机器人绕地图跑一圈，让 SLAM 把地图建全。在 RViz 中可以看到 /map 正在逐步构建。

终端 3：保存地图
地图建好后，保存：

￼
ros2 run nav2_map_server map_saver_cli -f ~/aquaponics_map
这会生成两个文件：

~/aquaponics_map.yaml — 地图描述文件
~/aquaponics_map.pgm — 占栅格图像
提示：如果 ros2 run nav2_map_server map_saver_cli 找不到，装一下：

￼
sudo apt install ros-humble-nav2-map-server
之后：用保存的地图导航（不再跑 SLAM）
把地图文件复制到项目目录，然后启动时关闭 SLAM、指定地图路径：

￼
# 先把地图拷到项目根目录
cp ~/aquaponics_map.yaml ~/aquaponics_map.pgm /home/wxq/4w_4d/4w_4d-main/

# 用保存的地图启动（不需要 SLAM 了）
ros2 launch manda_description sim_nav_launch.py \
    slam:=False \
    map:=/home/wxq/4w_4d/4w_4d-main/aquaponics_map.yaml
这样 Nav2 直接用预建地图做 AMCL 定位 + 路径规划，不用重新跑 SLAM。

快速参考
用途	命令
一键启动 (SLAM 建图)	ros2 launch manda_description sim_nav_launch.py
键盘遥控	ros2 run teleop_twist_keyboard teleop_twist_keyboard
保存地图	ros2 run nav2_map_server map_saver_cli -f <path>
用预建地图导航	加参数 slam:=False map:=<xxx.yaml>
如果需要把地图保存路径写进 launch 文件做成默认行为，或者想要一键启动时就自动打开键盘控制，告诉我就行。


killall -9 gzserver gzclient rviz2 2>/dev/null

 全杀
killall -9 gzserver gzclient rviz2 2>/dev/null
for pid in $(ps aux | grep -E "fwids|odom_tf|nav2_|mppi_h|map_server|robot_state|lifecycle|controller_server|planner_server|behavior_server|velocity_smoother|waypoint|bt_navigator|smoother|map_saver|activate_lifecycle|set_initial_pose" | grep -v grep | awk '{print $2}'); do kill -9 $pid 2>/dev/null; done
sleep 2
接下来我将修改 gazebo_robot.launch.py：把 spawn 的 -z 默认值从 0.15 改为可配置的 robot_z（默认 0.0），以便机器人着地