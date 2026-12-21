# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/plasencia_cord.py: slack, taut, and a loop that closes."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "aoe3_blender_tools"))
import plasencia_cord as pc  # noqa: E402

NAMES = ["root", "gun", "hand"] + list(pc.BONES)


def poses(hands):
    out = []
    for at in hands:
        p = [np.eye(4) for _ in NAMES]
        p[2][:3, 3] = at
        out.append(p)
    return out


def tied(hands, **how):
    made = poses(hands)
    times = np.arange(len(made)) / pc.FPS
    pc.Cord(np.eye(4), np.zeros(3), 2).tie(NAMES, made, times, **how)
    return np.array([[p[i][:3, 3] for i in range(3, len(NAMES))] for p in made]), made


class Lanyard(unittest.TestCase):
    def test_it_runs_from_the_vent_to_the_hand(self):
        line, _ = tied([(-0.6, 0.9, -1.1)] * 5)
        np.testing.assert_allclose(line[-1][0], pc.VENT)
        np.testing.assert_allclose(line[-1][-1], (-0.6, 0.9, -1.1))

    def test_slack_it_hangs_and_pulled_past_its_length_it_is_straight(self):
        near, far = pc.VENT + (-0.4, 0.0, -0.4), pc.VENT + (-0.5, 0.1, -1.0)
        line, _ = tied([near] * 4)
        self.assertLess(line[-1][pc.RINGS // 2][1], pc.VENT[1] - 0.2)
        line, _ = tied([near] * 4 + [far])
        way = (line[-1][-1] - line[-1][0]) / np.linalg.norm(line[-1][-1] - line[-1][0])
        off = line[-1] - line[-1][0]
        self.assertLess(np.linalg.norm(off - np.outer(off @ way, way), axis=1).max(), 1e-6)

    def test_a_loop_ends_as_it_begins(self):
        a = np.linspace(0, 2 * np.pi, 31)
        hands = np.stack([-0.6 + 0.05 * np.sin(a), 0.9 + 0 * a, -1.1 + 0.05 * np.cos(a)], axis=1)
        line, made = tied(hands, loop=True)
        np.testing.assert_allclose(line[0], line[-1], atol=1e-9)
        np.testing.assert_allclose(made[0][5], made[-1][5], atol=1e-9)

    def test_let_go_its_end_is_on_the_ground(self):
        line, _ = tied([(-0.6, 0.9, -1.1)] * 40, slips=(0.2, 0.6))
        self.assertLess(line[-1][-1][1], 0.05)
        self.assertGreaterEqual(line[..., 1].min(), 0.0)


if __name__ == "__main__":
    unittest.main()
