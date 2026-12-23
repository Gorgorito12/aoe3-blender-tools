# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/plasencia_cord.py: out of his fist, slack, taut, and back into it."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "aoe3_blender_tools"))
import plasencia_cord as pc  # noqa: E402
from plasencia_moves import raised  # noqa: E402

NAMES = ["root", "gun", "hand"] + list(pc.BONES)


def poses(hands):
    out = []
    for at in hands:
        p = [np.eye(4) for _ in NAMES]
        p[2][:3, 3] = at
        out.append(p)
    return out


def tied(hands, start=pc.OUT[1]):
    """The cord's rings frame by frame, the clip's clock at `start` in the first frame."""
    made = poses(hands)
    times = start + np.arange(len(made)) / pc.FPS
    pc.Cord(np.eye(4), np.zeros(3), 2).tie(NAMES, made, times)
    return np.array([[p[i][:3, 3] for i in range(3, len(NAMES))] for p in made])


class Lanyard(unittest.TestCase):
    def test_paid_out_it_runs_from_the_vent_to_the_hand(self):
        line = tied([(-0.6, 0.9, -1.1)] * 4)
        np.testing.assert_allclose(line[-1][0], raised(pc.VENT), atol=1e-9)
        np.testing.assert_allclose(line[-1][-1], (-0.6, 0.9, -1.1))

    def test_slack_it_hangs_and_pulled_past_its_length_it_is_straight(self):
        near, far = raised(pc.VENT) + (-0.4, 0.0, -0.4), raised(pc.VENT) + (-0.5, 0.1, -1.0)
        self.assertLess(tied([near] * 4)[-1][pc.RINGS // 2][1], raised(pc.VENT)[1] - 0.2)
        line = tied([near] * 4 + [far])[-1]
        way = (line[-1] - line[0]) / np.linalg.norm(line[-1] - line[0])
        off = line - line[0]
        self.assertLess(np.linalg.norm(off - np.outer(off @ way, way), axis=1).max(), 1e-6)

    def test_before_and_after_the_shot_it_is_all_in_his_fist(self):
        hand = np.array([-0.6, 0.9, -1.1])
        for start in (0.0, pc.BACK[1]):
            line = tied([hand] * 3, start=start)[0]
            np.testing.assert_allclose(line, np.tile(hand, (pc.RINGS, 1)), atol=1e-9)

    def test_it_comes_out_little_by_little(self):
        hand = np.array([-0.6, 0.9, -1.1])
        line = tied([hand] * 6, start=pc.OUT[0])
        far = np.linalg.norm(line[:, 0] - hand, axis=1)
        self.assertTrue((np.diff(far) > -1e-9).all())
        self.assertLess(np.diff(far).max(), 0.5)


if __name__ == "__main__":
    unittest.main()
