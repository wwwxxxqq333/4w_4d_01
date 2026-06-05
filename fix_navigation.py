#!/usr/bin/env python3
"""
ROS 2 导航系统快速修复脚本
修复时间同步、控制器参数和行为树配置问题
"""

import yaml
import os
import sys
from pathlib import Path

def fix_nav2_params():
    """修复 nav2_params.yaml"""
    
    config_path = Path("/home/wxq/4w_4d/4w_4d-main/src/manda_description/config/nav2_params.yaml")
    
    if not config_path.exists():
        print(f"❌ 配置文件不存在: {config_path}")
        return False
    
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    print("🔧 正在修复配置参数...")
    
    # 1. 修复行为树循环持续时间
    if 'bt_navigator' in config:
        old_bt_loop = config['bt_navigator']['ros__parameters'].get('bt_loop_duration', 10)
        config['bt_navigator']['ros__parameters']['bt_loop_duration'] = 100  # 改为 100ms (10Hz)
        print(f"  ✓ 行为树循环时间: {old_bt_loop}ms → 100ms")
    
    # 2. 修复进度检查器参数
    if 'controller_server' in config:
        progress_checker = config['controller_server']['ros__parameters']['progress_checker']
        old_radius = progress_checker.get('required_movement_radius', 0.5)
        old_allowance = progress_checker.get('movement_time_allowance', 10.0)
        
        progress_checker['required_movement_radius'] = 0.15  # 降低到 0.15m
        progress_checker['movement_time_allowance'] = 20.0   # 增加到 20s
        
        print(f"  ✓ 进度检查半径: {old_radius}m → 0.15m")
        print(f"  ✓ 运动时间限制: {old_allowance}s → 20.0s")
        
        # 3. 降低速度阈值
        old_vx_threshold = config['controller_server']['ros__parameters'].get('min_x_velocity_threshold', 0.1)
        old_vy_threshold = config['controller_server']['ros__parameters'].get('min_y_velocity_threshold', 0.1)
        
        config['controller_server']['ros__parameters']['min_x_velocity_threshold'] = 0.001
        config['controller_server']['ros__parameters']['min_y_velocity_threshold'] = 0.001
        config['controller_server']['ros__parameters']['min_theta_velocity_threshold'] = 0.001
        
        print(f"  ✓ X速度阈值: {old_vx_threshold} → 0.001 m/s")
        print(f"  ✓ Y速度阈值: {old_vy_threshold} → 0.001 m/s")
        
        # 4. 增加目标容差
        goal_checker = config['controller_server']['ros__parameters']['general_goal_checker']
        old_xy_tol = goal_checker.get('xy_goal_tolerance', 0.25)
        old_yaw_tol = goal_checker.get('yaw_goal_tolerance', 0.25)
        
        goal_checker['xy_goal_tolerance'] = 0.5   # 增加到 0.5m
        goal_checker['yaw_goal_tolerance'] = 0.5  # 增加到 0.5rad
        
        print(f"  ✓ XY目标容差: {old_xy_tol}m → 0.5m")
        print(f"  ✓ 偏航目标容差: {old_yaw_tol}rad → 0.5rad")
    
    # 5. 修复 AMCL 参数
    if 'amcl' in config:
        amcl = config['amcl']['ros__parameters']
        old_update_d = amcl.get('update_min_d', 0.25)
        old_update_a = amcl.get('update_min_a', 0.2)
        
        amcl['update_min_d'] = 0.05   # 降低到 0.05m
        amcl['update_min_a'] = 0.05   # 降低到 0.05rad
        
        # 改进粒子滤波权重
        amcl['z_hit'] = 0.95
        amcl['z_short'] = 0.02
        amcl['z_max'] = 0.01
        amcl['z_rand'] = 0.02
        
        print(f"  ✓ AMCL最小距离: {old_update_d}m → 0.05m")
        print(f"  ✓ AMCL最小角度: {old_update_a}rad → 0.05rad")
        print(f"  ✓ 更新粒子滤波权重")
    
    # 6. 降低默认服务超时
    if 'bt_navigator' in config:
        old_timeout = config['bt_navigator']['ros__parameters'].get('default_server_timeout', 20)
        config['bt_navigator']['ros__parameters']['default_server_timeout'] = 30
        print(f"  ✓ 服务器超时: {old_timeout}s → 30s")
    
    # 保存修改
    with open(config_path, 'w') as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False)
    
    print(f"\n✅ 配置文件已保存: {config_path}")
    return True


def check_launch_files():
    """检查启动文件中的参数"""
    
    launch_dir = Path("/home/wxq/4w_4d/4w_4d-main/src/manda_description/launch")
    
    print("\n🔍 检查启动文件...")
    
    for launch_file in launch_dir.glob("*.py"):
        with open(launch_file, 'r') as f:
            content = f.read()
        
        if 'use_sim_time' not in content:
            print(f"  ⚠️  {launch_file.name}: 可能缺少 use_sim_time 参数")
        else:
            print(f"  ✓ {launch_file.name}: 已配置 use_sim_time")


def print_verification_commands():
    """打印验证命令"""
    
    print("\n" + "="*60)
    print("📋 修复后验证步骤")
    print("="*60)
    
    commands = [
        ("重新构建", "colcon build --packages-select manda_description"),
        ("设置环境", "cd /home/wxq/4w_4d/4w_4d-main && source install/setup.bash"),
        ("启动导航", "ros2 launch manda_description nav_sim_launch.py"),
        ("监控时钟", "ros2 topic echo /clock --field timestamp"),
        ("检查时间", "watch -n 1 'ros2 topic echo /scan_filtered --field header'"),
        ("查看日志", "tail -f ~/.ros/log/latest/controller_server.log | grep -E 'ERROR|WARN'"),
    ]
    
    for i, (desc, cmd) in enumerate(commands, 1):
        print(f"\n{i}. {desc}:")
        print(f"   {cmd}")


def main():
    print("\n" + "="*60)
    print("🚀 ROS 2 导航系统修复工具")
    print("="*60)
    
    try:
        # 修复配置
        if fix_nav2_params():
            # 检查启动文件
            check_launch_files()
            
            # 打印验证步骤
            print_verification_commands()
            
            print("\n" + "="*60)
            print("✅ 修复完成！")
            print("="*60)
            print("\n📝 重要修改说明：")
            print("  1. 行为树循环时间从 10ms 改为 100ms (10Hz)")
            print("  2. 进度检查器参数调整为更宽松")
            print("  3. 速度阈值降低以允许低速运动")
            print("  4. 目标容差增加到 0.5m/rad")
            print("  5. AMCL 定位更新更频繁")
            print("\n⚠️  下一步：重新构建并运行导航栈\n")
            
            return 0
        else:
            return 1
            
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
