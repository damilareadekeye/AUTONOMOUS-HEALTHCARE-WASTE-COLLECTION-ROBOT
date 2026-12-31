"""Unit test of the drop point rule (needs only numpy).

    cd ~/hcw_ws && source scripts/env.sh && python3 -m unittest src/hcw_task/test/test_drop_check.py -v

Layout as in locations.yaml: the robot stops at (30.9, -11.5), the drop point is 0.55 m north of it and the wall
is at y -10.63.
"""
import math
import unittest

import numpy as np

from hcw_task.drop_check import BLOCKED, FREE, UNKNOWN, drop_point_state

DROP = (30.9, -10.95, 0.0)
WALL_Y = -10.63
BEAMS = 360            # as the simulated laser
RANGE_MIN = 0.164
SHELVES = [(28.8, 30.2, -10.98, -10.63), (31.6, 33.0, -10.98, -10.63)]      # optional props (world_builder.py)


def scan(robot=(30.9, -11.5, 0.0), boxes=(), pose_error=(0.0, 0.0, 0.0)):
    """State of the drop point for a simulated scan. boxes: (x_min, x_max, y_min, y_max)."""
    inc = 2 * math.pi / BEAMS
    ranges = []
    for i in range(BEAMS):
        a = robot[2] - math.pi + i * inc
        ux, uy = math.cos(a), math.sin(a)
        best = (WALL_Y - robot[1]) / uy if uy > 1e-6 else math.inf
        for x0, x1, y0, y1 in boxes:
            for t in [(x - robot[0]) / ux for x in (x0, x1) if abs(ux) > 1e-9] + \
                     [(y - robot[1]) / uy for y in (y0, y1) if abs(uy) > 1e-9]:
                x, y = robot[0] + t * ux, robot[1] + t * uy
                if t > 0 and x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6:
                    best = min(best, t)
        ranges.append(best)
    believed = tuple(p + e for p, e in zip(robot, pose_error))
    return drop_point_state(ranges, -math.pi, inc, RANGE_MIN, believed, DROP)


class DropPointRule(unittest.TestCase):
    def test_empty_bay_is_free(self):
        self.assertEqual(scan(), FREE)

    def test_free_from_every_stop_inside_the_goal_tolerance(self):
        for dx in (-0.15, 0.0, 0.15):
            for dy in (-0.15, 0.0, 0.15):
                for yaw in (-0.15, 0.0, 0.15):
                    self.assertEqual(scan(robot=(30.9 + dx, -11.5 + dy, yaw)), FREE, (dx, dy, yaw))

    def test_small_localisation_error_does_not_block(self):
        for e in ((0.0, 0.10, 0.0), (0.0, -0.10, 0.0), (0.10, 0.0, 0.05), (-0.10, 0.0, -0.05)):
            self.assertEqual(scan(pose_error=e), FREE, e)

    def test_robot_0_2_m_off_along_the_wall(self):
        """Measured in the simulation: the position along the corridor can be 0.2 m wrong."""
        for e in ((-0.21, 0.02, 0.02), (0.21, -0.02, -0.02)):
            for dx in (-0.15, 0.0, 0.15):
                robot = (30.9 + dx, -11.5, 0.0)
                self.assertEqual(scan(robot, SHELVES, e), FREE, (e, dx))
                self.assertEqual(scan(robot, SHELVES + [(30.7, 31.1, -11.15, -10.75)], e), BLOCKED, (e, dx))
                self.assertEqual(scan(robot, SHELVES + [(30.88, 30.92, -10.97, -10.93)], e), BLOCKED, (e, dx))

    def test_container_on_the_drop_point_blocks(self):
        self.assertEqual(scan(boxes=[(30.7, 31.1, -11.15, -10.75)]), BLOCKED)

    def test_object_covering_half_of_the_drop_point_blocks(self):
        self.assertEqual(scan(boxes=[(30.95, 31.6, -11.15, -10.75)]), BLOCKED)

    def test_thin_pole_blocks(self):
        self.assertEqual(scan(boxes=[(30.88, 30.92, -10.97, -10.93)]), BLOCKED)

    def test_object_between_robot_and_drop_point_blocks(self):
        self.assertEqual(scan(boxes=[(30.8, 31.0, -11.28, -11.22)]), BLOCKED)

    def test_shelves_on_both_sides_do_not_block(self):
        self.assertEqual(scan(boxes=SHELVES), FREE)

    def test_too_far_away_is_unknown(self):
        self.assertEqual(scan(robot=(21.2, -11.7, 0.0)), UNKNOWN)
        self.assertEqual(scan(robot=(29.5, -13.0, 0.0)), UNKNOWN)      # about where the robot was in run 138

    def test_no_usable_ranges_is_unknown(self):
        inc = 2 * math.pi / BEAMS
        for bad in (np.full(BEAMS, np.nan), np.full(BEAMS, -np.inf), np.zeros(BEAMS)):
            self.assertEqual(drop_point_state(bad, -math.pi, inc, RANGE_MIN, (30.9, -11.5, 0.0), DROP), UNKNOWN)

    def test_a_beam_that_meets_nothing_counts_as_free(self):
        inc = 2 * math.pi / BEAMS
        self.assertEqual(drop_point_state(np.full(BEAMS, np.inf), -math.pi, inc, RANGE_MIN, (30.9, -11.5, 0.0), DROP), FREE)


if __name__ == '__main__':
    unittest.main()
