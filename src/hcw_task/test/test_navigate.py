"""Test of the drive step against a stand-in for Nav2 (no simulation needed, ROS 2 installed, about 15 s).

    cd ~/hcw_ws && source scripts/env.sh && ROS_DOMAIN_ID=77 python3 -m unittest src/hcw_task/test/test_navigate.py -v

Run 138: the drive to storage timed out, but the task manager read the result of the previous drive ("succeeded")
and reported the delivery as completed. The way home was then refused, because the old goal was still being cancelled.
"""
import threading
import time
import unittest

import rclpy
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node

from hcw_task.task_manager import TaskManager

STORAGE_X = 30.9


class FakeNav2(Node):
    """Reaches every goal at once, except goals to `stuck_x` (never reached) and `closed_x` (rejected)."""

    def __init__(self, context):
        super().__init__('fake_nav2', context=context)
        self.stuck_x = self.closed_x = None
        self.cancelling = False
        ActionServer(self, NavigateToPose, 'navigate_to_pose', self.execute, goal_callback=self.on_goal,
                     cancel_callback=self.on_cancel, callback_group=ReentrantCallbackGroup())

    def on_goal(self, goal):
        x = goal.pose.pose.position.x
        return GoalResponse.REJECT if self.cancelling or x == self.closed_x else GoalResponse.ACCEPT

    def on_cancel(self, _):
        self.cancelling = True                  # no new goals until the robot has stopped, like the real one
        return CancelResponse.ACCEPT

    def execute(self, handle):
        if handle.request.pose.pose.position.x == self.stuck_x:
            while not handle.is_cancel_requested:
                time.sleep(0.02)
            time.sleep(0.5)
            handle.canceled()
            self.cancelling = False
        else:
            handle.succeed()
        return NavigateToPose.Result()


class DriveStep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rclpy.init()
        cls.context = rclpy.Context()
        cls.context.init()
        cls.nav2 = FakeNav2(cls.context)
        cls.executor = MultiThreadedExecutor(4, context=cls.context)
        cls.executor.add_node(cls.nav2)
        threading.Thread(target=cls.executor.spin, daemon=True).start()
        cls.task = TaskManager()

    @classmethod
    def tearDownClass(cls):
        cls.executor.shutdown()
        cls.task.destroy_node()
        cls.context.shutdown()
        rclpy.shutdown()

    def setUp(self):
        self.nav2.stuck_x = self.nav2.closed_x = None

    def test_arrival(self):
        self.assertEqual(self.task.navigate('collection_A', 5.0), (True, ''))

    def test_timeout_after_a_successful_drive_is_a_failure(self):
        self.assertTrue(self.task.navigate('collection_A', 5.0)[0])
        self.nav2.stuck_x = STORAGE_X
        self.assertEqual(self.task.navigate('storage', 2.0), (False, 'not reached within 2 s'))

    def test_the_next_drive_works_after_a_timeout(self):
        self.nav2.stuck_x = STORAGE_X
        self.assertFalse(self.task.navigate('storage', 2.0)[0])
        self.assertEqual(self.task.navigate('home', 5.0), (True, ''))

    def test_rejected_goal_after_a_successful_drive_is_a_failure(self):
        self.assertTrue(self.task.navigate('collection_A', 5.0)[0])
        self.nav2.closed_x = STORAGE_X
        self.assertEqual(self.task.navigate('storage', 5.0), (False, 'goal rejected by Nav2'))


if __name__ == '__main__':
    unittest.main()
