#!/usr/bin/env python3
"""
Four-Wheel Independent Drive & Steering (FWIDS) Kinematic Controller.

Pure omnidirectional inverse-kinematics solver — no Ackermann mode,
no auto-hybrid switching, no distance-to-goal logic.  Simply converts
/cmd_vel (Twist) into per-wheel steer + rotor commands.

Kinematics model:
  δi     = atan2(vy + ω·xi,  vx - ω·yi)
  vwheel = sqrt((vx - ω·yi)² + (vy + ω·xi)²)

Features:
  1. Per-axis deadband (prevents static-friction deadlock).
  2. Pure-spin detection → X-shaped pivot (compatible with RPP rotate-to-heading).
  3. Shortest-path steering (flip wheel + 180° if |Δδ| > 90°).
  4. Steering alignment protection (soft scale rotor by cos(angle_error)).
  5. Steering rate limiting.
  6. Rotor acceleration limiting.
  7. Zero-velocity hold: keep last steer angle on full stop.

Subscribes: /cmd_vel (geometry_msgs/Twist)
Publishes:  Float64MultiArray to each wheel steer & rotor controller.
"""

import math
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_msgs.msg import Float64MultiArray


class FWIDSKinematicController(Node):
    def __init__(self):
        super().__init__("fwids_kinematic_controller")

        self.tire_radius = 0.1015

        # Wheel positions (xi, yi) from vehicle centre  [m]
        self.wheels = {
            "front_left":  ( 0.24,  0.19),
            "front_right": ( 0.24, -0.19),
            "rear_left":   (-0.24,  0.19),
            "rear_right":  (-0.24, -0.19),
        }

        self.steer_pubs = {}
        self.rotor_pubs = {}
        for name in self.wheels:
            self.steer_pubs[name] = self.create_publisher(
                Float64MultiArray, f"/{name}_steer_controller/commands", 10)
            self.rotor_pubs[name] = self.create_publisher(
                Float64MultiArray, f"/{name}_rotor_controller/commands", 10)

        # ---- cmd_vel -------------------------------------------------------
        self.sub_cmd = self.create_subscription(
            Twist, "/cmd_vel", self.cmd_vel_callback, 10)

        # ---- rate-limit state ----------------------------------------------
        self._rotor_vel = {name: 0.0 for name in self.wheels}
        self._steer_pos = {name: 0.0 for name in self.wheels}
        self._max_accel = 3.0           # max rotor accel  [rad/s²] — smooth start
        self._max_steer_rate = 1.5
        self._last_time = None

        self.get_logger().info(
            "FWIDS Kinematic Controller ready — PURE OMNI mode")

    # ------------------------------------------------------------------
    def cmd_vel_callback(self, msg: Twist):
        vx = msg.linear.x
        vy = msg.linear.y
        omega = msg.angular.z

        # 1. 过滤死区（防止物理静摩擦力导致死锁）
        if abs(vx) < 0.015:
            vx = 0.0
        if abs(vy) < 0.015:
            vy = 0.0
        if abs(omega) < 0.02:
            omega = 0.0

        # 2. 纯旋转检测 (用于 RPP 的原地 90 度转弯)
        is_pure_spin = (vx == 0.0 and vy == 0.0 and omega != 0.0)

        now = self.get_clock().now()
        dt = (now - self._last_time).nanoseconds * 1e-9 if self._last_time else 0.05
        self._last_time = now
        dt = max(dt, 0.001)

        zero_cmd = (vx == 0.0 and vy == 0.0 and omega == 0.0)

        for name, (xi, yi) in self.wheels.items():
            # --- 3. 万能全向逆运动学解算 (无条件执行) ------------------------
            if zero_cmd:
                # 刹车保位
                target_delta = self._steer_pos[name]
                target_rotor = 0.0
            elif is_pure_spin:
                # 完美的 X 形原地旋转姿态
                target_delta = math.atan2(xi, -yi)
                v_wheel = omega * math.sqrt(xi**2 + yi**2)
                target_rotor = v_wheel / self.tire_radius
            else:
                # 标准 Swerve 行驶 (直行或蟹行都用这个公式)
                v_wheel_x = vx - omega * yi
                v_wheel_y = vy + omega * xi
                target_delta = math.atan2(v_wheel_y, v_wheel_x)
                v_wheel = math.sqrt(v_wheel_x**2 + v_wheel_y**2)
                target_rotor = v_wheel / self.tire_radius

            # --- 4. Shortest-path steer ------------------------------------
            prev_delta = self._steer_pos[name]
            diff = (target_delta - prev_delta + math.pi) % (2.0 * math.pi) - math.pi
            if diff > math.pi / 2.0:
                target_delta = prev_delta + diff - math.pi
                target_rotor = -target_rotor
            elif diff < -math.pi / 2.0:
                target_delta = prev_delta + diff + math.pi
                target_rotor = -target_rotor
            else:
                target_delta = prev_delta + diff

            # --- 5. 转向对齐保护：角度误差大时软降速 -----------------------
            if abs(target_rotor) > 0.01:
                current_delta = self._steer_pos[name]
                angle_error = abs((target_delta - current_delta + math.pi) % (2.0 * math.pi) - math.pi)
                # cos 映射：对齐完美(=0°)→cos=1.0 全速；对齐差(=90°)→cos≈0 降速
                scale = max(0.6, math.cos(angle_error))
                target_rotor *= scale

            # --- 6. Steering rate limit ------------------------------------
            max_steer_step = self._max_steer_rate * dt
            limited_delta = max(
                prev_delta - max_steer_step,
                min(prev_delta + max_steer_step, target_delta))
            self._steer_pos[name] = limited_delta

            # --- 7. Rotor acceleration limit -------------------------------
            prev_rotor = self._rotor_vel[name]
            max_accel_step = self._max_accel * dt
            limited_rotor = max(
                prev_rotor - max_accel_step,
                min(prev_rotor + max_accel_step, target_rotor))
            self._rotor_vel[name] = limited_rotor

            # --- publish ---------------------------------------------------
            sm = Float64MultiArray()
            sm.data = [limited_delta]
            self.steer_pubs[name].publish(sm)
            rm = Float64MultiArray()
            rm.data = [limited_rotor]
            self.rotor_pubs[name].publish(rm)

        # log
        if not zero_cmd:
            mode = "SPIN" if is_pure_spin else "OMNI"
            self.get_logger().info(
                f"[{mode}] vx={vx:.2f} vy={vy:.2f} omega={omega:.2f}",
                throttle_duration_sec=2.0)


def main(args=None):
    rclpy.init(args=args)
    node = FWIDSKinematicController()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        try:
            rclpy.shutdown()
        except rclpy.exceptions.RCLError:
            pass


if __name__ == "__main__":
    main()
