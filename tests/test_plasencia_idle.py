# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/plasencia_idle.py: the gunner set upright on his own feet, and the change of mode raised to it."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "aoe3_blender_tools"))
import plasencia_idle as pi  # noqa: E402
import plasencia_moves as pmv  # noqa: E402
from plasencia_unit import man  # noqa: E402
from test_plasencia_moves import FakeUnit  # noqa: E402


def feet(pose):
    return np.array([pmv.at(pose, pmv.LEGS[s][2]) for s in ("L", "R")])


class Upright(unittest.TestCase):
    def setUp(self):
        self.u = FakeUnit()
        self.b = pmv.Body(self.u)
        stands = self.u.pose()
        low = self.b.move([m.copy() for m in stands], np.array([0.0, -0.08, 0.0]))        # on bent knees
        for s, foot in zip(("L", "R"), feet(stands)):
            self.b.reach(low, pmv.LEGS[s], foot)
        self.low = low

    def test_his_legs_straighten_and_his_feet_stay(self):
        before = min(pmv.bent(self.low, s) for s in "LR")
        self.assertGreater(before, 2 * pi.KNEE)
        pose, up = pi.upright(self.b, self.low)
        self.assertGreater(up, 0.0)
        np.testing.assert_allclose(feet(pose), feet(self.low), atol=1e-4)
        self.assertLess(min(pmv.bent(pose, s) for s in "LR"), pi.KNEE + 2.0)
        for n in ("Bip01 Head", "+Bip01 L Hand"):                       # his upper body goes up in one piece
            np.testing.assert_allclose(pmv.at(pose, n) - pmv.at(self.low, n), (0.0, up, 0.0), atol=1e-9)

    def test_the_change_of_mode_ends_or_begins_at_the_upright_pose(self):
        pose, up = pi.upright(self.b, self.low)
        times = np.linspace(0.0, 2.0, 21)
        for reverse, end, untouched in ((False, -1, 0), (True, 0, -1)):
            out = pi.rise(self.b, times, [[m.copy() for m in self.low] for _ in times], up, reverse)
            np.testing.assert_allclose(out[end][man("Bip01 Pelvis")], pose[man("Bip01 Pelvis")], atol=1e-6)
            np.testing.assert_allclose(out[untouched], self.low, atol=1e-12)
            heights = [p[man("Bip01 Pelvis")][1, 3] for p in out]
            self.assertTrue(np.all(np.diff(heights[::-1] if reverse else heights) >= -1e-9))
            for p in out:
                np.testing.assert_allclose(feet(p), feet(self.low), atol=1e-4)


if __name__ == "__main__":
    unittest.main()
