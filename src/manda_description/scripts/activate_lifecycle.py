#!/usr/bin/env python3
"""Auto-activate all Nav2 lifecycle nodes after a short delay.

Runs once at startup to work around the lifecycle_manager bond-timeout
issue that occasionally aborts bringup.
"""
import time
import rclpy
from rclpy.node import Node
from lifecycle_msgs.srv import ChangeState


LIFECYCLE_NODES = [
    "map_server",
    "amcl",
    "controller_server",
    "planner_server",
    "behavior_server",
    "bt_navigator",
    "waypoint_follower",
    "velocity_smoother",
    "smoother_server",
]


class ActivateLifecycle(Node):
    def __init__(self):
        super().__init__("activate_lifecycle")
        self.get_logger().info("Waiting 8s for lifecycle nodes to settle...")
        time.sleep(8.0)

        for node_name in LIFECYCLE_NODES:
            self._activate(node_name)

        self.get_logger().info("All lifecycle nodes checked. Shutting down.")
        raise SystemExit

    def _activate(self, node_name: str):
        service = f"/{node_name}/change_state"
        client = self.create_client(ChangeState, service)

        if not client.wait_for_service(timeout_sec=5.0):
            self.get_logger().warn(
                f"{node_name}: service not available, skipping")
            return

        # transition: 2=cleanup (reset), 1=configure, 3=activate
        # cleanup first handles nodes left in broken state by lifecycle_manager
        for transition_id, label in [(2, "cleanup"), (1, "configure"), (3, "activate")]:
            req = ChangeState.Request()
            req.transition.id = transition_id
            req.transition.label = label

            future = client.call_async(req)
            rclpy.spin_until_future_complete(self, future, timeout_sec=5.0)

            if future.result() is not None:
                ok = "OK" if future.result().success else "skip"
                self.get_logger().info(f"{node_name}: {label} → {ok}")
            else:
                self.get_logger().warn(f"{node_name}: {label} timed out")


def main():
    rclpy.init()
    try:
        rclpy.spin(ActivateLifecycle())
    except SystemExit:
        pass
    finally:
        try:
            rclpy.shutdown()
        except Exception:
            pass


if __name__ == "__main__":
    main()
