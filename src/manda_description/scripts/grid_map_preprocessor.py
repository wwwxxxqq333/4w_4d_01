#!/usr/bin/env python3
"""Publish placeholder grid_maps so MPPI-H doesn't crash on empty maps."""
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy
from grid_map_msgs.msg import GridMap
from std_msgs.msg import Float32MultiArray, MultiArrayDimension, MultiArrayLayout

TRANSIENT_LOCAL = QoSProfile(depth=10, durability=DurabilityPolicy.TRANSIENT_LOCAL)


class GridMapPreprocessor(Node):
    def __init__(self):
        super().__init__("grid_map_preprocessor")
        self.pub_dist = self.create_publisher(GridMap, "/distance_error_map", TRANSIENT_LOCAL)
        self.pub_yaw = self.create_publisher(GridMap, "/ref_yaw_map", TRANSIENT_LOCAL)
        self.timer = self.create_timer(3.0, self.publish_placeholder)

    def _make_map(self, layer_name):
        msg = GridMap()
        # GridMap has a top-level header; fill it here
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "map"
        # info contains metadata (resolution, length, pose)
        msg.info.resolution = 1.0
        msg.info.length_x = 100.0
        msg.info.length_y = 100.0
        msg.info.pose.position.x = -50.0
        msg.info.pose.position.y = -50.0
        msg.layers = [layer_name]
        msg.basic_layers = [layer_name]
        # Publish a minimal, strictly-typed placeholder: 1x1 zero cell
        rows, cols = 1, 1
        arr = Float32MultiArray()
        arr.data = [0.0]
        # set simple layout (height x width)
        dim0 = MultiArrayDimension()
        dim0.label = "height"
        dim0.size = rows
        dim0.stride = rows * cols
        dim1 = MultiArrayDimension()
        dim1.label = "width"
        dim1.size = cols
        dim1.stride = cols
        arr.layout = MultiArrayLayout()
        arr.layout.dim = [dim0, dim1]
        arr.layout.data_offset = 0
        msg.data = [arr]
        msg.outer_start_index = 0
        msg.inner_start_index = 0
        return msg

    def publish_placeholder(self):
        self.pub_dist.publish(self._make_map("distance_error"))
        self.pub_yaw.publish(self._make_map("ref_yaw"))
        self.get_logger().info("Published grid_maps", throttle_duration_sec=30.0)


def main():
    rclpy.init()
    rclpy.spin(GridMapPreprocessor())


if __name__ == "__main__":
    main()
