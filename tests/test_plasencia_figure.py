# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/plasencia_figure.py: the curves between keys, the steps, and the palms on their marks."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "aoe3_blender_tools"))
import plasencia_figure as pf  # noqa: E402
import plasencia_moves as pmv  # noqa: E402
from plasencia_unit import man  # noqa: E402
from test_plasencia_moves import FakeUnit  # noqa: E402


class Curves(unittest.TestCase):
    def test_a_track_goes_through_its_keys_and_never_past_them(self):
        track = pf.Track((0, 0.0), (0.3, 1.0), (0.5, 1.0), (0.6, -0.4), (1.0, 0.0))
        for t, v in zip(track.t, track.v):
            self.assertAlmostEqual(track(t), v[0])
        values = np.array([track(t) for t in np.linspace(-0.2, 1.4, 400)])
        self.assertLessEqual(values.max(), 1.0 + 1e-9)
        self.assertGreaterEqual(values.min(), -0.4 - 1e-9)
        held = [track(t) for t in np.linspace(0.3, 0.5, 20)]
        np.testing.assert_allclose(held, 1.0, atol=1e-9)                # a hand that rests, rests

    def test_a_track_of_points(self):
        track = pf.Track((0, (0.0, 1.0, 2.0)), (1, (1.0, 1.0, 0.0)))
        np.testing.assert_allclose(track(0.5), (0.5, 1.0, 1.0))

    def test_a_foot_stands_still_between_its_steps_and_lifts_while_it_travels(self):
        foot = pf.Steps((0.0, 0.0, 0.0), (0.2, 0.4, (0.1, 0.5, 10.0)), (0.6, 0.8, (0.1, 1.0, 0.0)))
        for t, at in ((0.0, (0.0, 0.0, 0.0)), (0.2, (0.0, 0.0, 0.0)), (0.5, (0.1, 0.5, 10.0)), (1.0, (0.1, 1.0, 0.0))):
            where, height, _pitch = foot(t)
            np.testing.assert_allclose(where, at)
            self.assertEqual(height, 0.0)
        self.assertGreater(foot(0.3)[1], 0.05)


class Man(unittest.TestCase):
    def setUp(self):
        self.u = FakeUnit()
        self.fig = pf.Figure(pmv.Body(self.u), self.u.pose(), {"L": np.array([0.0, -0.08, 0.0]), "R": np.array([0.0, -0.08, 0.0])})

    def feet(self, pose):
        return np.array([pmv.at(pose, pmv.LEGS[s][2]) for s in ("L", "R")])

    def test_the_palm_and_not_the_wrist_goes_to_the_mark(self):
        mark = pmv.at(self.fig.rest, "Bip01 L UpperArm") + (0.05, -0.45, 0.35)
        p = self.fig.pose(hands={"L": (mark, 1.0)})
        np.testing.assert_allclose(self.fig.hand(p, "L"), mark, atol=2e-3)
        self.assertGreater(np.linalg.norm(pmv.at(p, "+Bip01 L Hand") - mark), 0.05)

    def test_his_body_goes_after_a_hand_that_does_not_reach_and_his_feet_stay(self):
        mark = pmv.at(self.fig.rest, "Bip01 L UpperArm") + (0.0, -0.45, 0.85)
        p = self.fig.pose(hands={"L": (mark, 1.0)})
        self.assertLess(self.fig.miss["L"], 0.02)
        self.assertGreater(pmv.at(p, "Bip01 Pelvis")[2], self.fig.hips[2] + 0.02)
        np.testing.assert_allclose(self.feet(p)[:, 1], self.feet(self.fig.rest)[:, 1], atol=0.02)

    def test_an_elbow_falls_below_the_line_from_shoulder_to_hand(self):
        shoulder = pmv.at(self.fig.rest, "Bip01 R UpperArm")
        mark = shoulder + (0.1, -0.1, 0.45)
        p = self.fig.pose(hands={"R": (mark, 1.0)})
        a, e, h = (pmv.at(p, b) for b in pmv.ARMS["R"])
        middle = a + (h - a) * float((e - a) @ (h - a) / ((h - a) @ (h - a)))
        self.assertLess(e[1], middle[1])

    def test_the_head_turns_no_further_than_a_neck_does(self):
        p = self.fig.pose(look=self.fig.hips + (0.0, 0.8, -5.0))
        face = p[man("Bip01 Head")][:3, :3] @ self.fig.face
        self.assertLessEqual(abs(np.degrees(np.arctan2(face[0], face[2]))), pf.HEAD_YAW + 1.0)


if __name__ == "__main__":
    unittest.main()
