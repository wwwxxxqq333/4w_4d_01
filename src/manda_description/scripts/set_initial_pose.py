#!/usr/bin/env python3
"""Publish initial pose to AMCL once after startup, so the user doesn't
need to click "2D Pose Estimate" in RViz every time.

The robot spawns at Gazebo world (0,0) and the aquaponics map origin is
(-34.3, -7.24), so the initial pose in the map frame is (34.3, 7.24, 0).
"""
import time
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseWithCovarianceStamped


class InitialPoseSetter(Node):
    def __init__(self):
        super().__init__("initial_pose_setter")
        self.pub = self.create_publisher(
            PoseWithCovarianceStamped, "/initialpose", 10)

        # Wait for AMCL to be ready
        self.get_logger().info("Waiting 5 s for AMCL to initialise...")
        time.sleep(5.0)

        msg = PoseWithCovarianceStamped()
        msg.header.frame_id = "map"
        msg.header.stamp = self.get_clock().now().to_msg()

        # Robot spawn @ world (0,0), map origin (-34.3, -7.24)
        msg.pose.pose.position.x = 34.3
        msg.pose.pose.position.y = 7.24
        msg.pose.pose.position.z = 0.0
        msg.pose.pose.orientation.x = 0.0
        msg.pose.pose.orientation.y = 0.0
        msg.pose.pose.orientation.z = 0.0
        msg.pose.pose.orientation.w = 1.0

        # Covariance: moderate uncertainty (0.5 m pos, 0.5 rad yaw)
        msg.pose.covariance[0] = 0.25
        msg.pose.covariance[7] = 0.25
        msg.pose.covariance[35] = 0.0685

        self.pub.publish(msg)
        self.get_logger().info(
            f"Initial pose set → map ({msg.pose.pose.position.x:.1f}, "
            f"{msg.pose.pose.position.y:.1f})"
        )


def main():
    rclpy.init()
    InitialPoseSetter()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
