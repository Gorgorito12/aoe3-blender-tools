# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/plasencia_moves.py: the pieces that need no game files."""
import math
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "aoe3_blender_tools"))
import plasencia_moves as pmv  # noqa: E402
from plasencia_unit import ORDER, PEOPLE, TREE, man  # noqa: E402


class FakeUnit:
    """A stick gunner: every joint 0.4 below (legs, arms) or above its parent, frames unturned."""

    def __init__(self):
        self.joint = {}
        for c in TREE:
            down = any(k in c for k in ("Thigh", "Calf", "Foot", "Arm", "Hand"))
            side = -0.2 if " L " in c else 0.2 if " R " in c else 0.0
            self.joint[c] = np.array([side if ("Thigh" in c or "Clavicle" in c) else 0.0, -0.4 if down else 0.2,
                                      0.02 if ("Calf" in c or "ForeArm" in c) else 0.0])
        self.rest = self.pose()
        self.wheel_radius = 0.555

    def pose(self):
        p = [np.eye(4) for _ in range(man(PEOPLE[0]) + len(PEOPLE))]
        p[man("Bip01 Pelvis")][1, 3] = 1.0
        return self.chain(p)

    def chain(self, pose):
        for c in ORDER[1:]:
            pose[man(c)][:3, 3] = (pose[man(TREE[c])] @ np.append(self.joint[c], 1.0))[:3]
        return pose


class Pieces(unittest.TestCase):
    def test_the_least_turn_takes_one_direction_onto_the_other(self):
        for a, b in (((1, 0, 0), (0, 1, 0)), ((0.2, -1, 0.3), (0.5, 0.5, -1)), ((0, 0, 1), (0, 0, -1))):
            a, b = np.array(a, float), np.array(b, float)
            r = pmv.turn_onto(a, b)
            np.testing.assert_allclose(r @ a / np.linalg.norm(a), b / np.linalg.norm(b), atol=1e-9)
            np.testing.assert_allclose(r @ r.T, np.eye(3), atol=1e-9)

    def test_the_gun_recoils_rolls_its_wheels_and_lifts_its_trail_about_the_axle(self):
        home = [np.eye(4) for _ in range(7)]
        for i in (1, 4):
            home[i][1, 3] = 0.553
        home[2][:3, 3], home[3][:3, 3] = (0.436, 0.555, 0.0), (-0.436, 0.555, 0.0)
        home[5][:3, 3], home[6][:3, 3] = (0.0, 0.837, 0.547), (0.0, 0.806, -0.618)
        p = pmv.gun([m.copy() for m in home], home, back=0.47, lift_deg=7.0)
        np.testing.assert_allclose(p[4][:3, 3], (0.0, 0.553, -0.47), atol=1e-9)       # the axle only goes back
        self.assertLess(p[5][1, 3], home[5][1, 3])                                    # the muzzle dips
        self.assertGreater(p[6][1, 3], home[6][1, 3])                                 # the breech, behind the axle, rises
        np.testing.assert_allclose(p[2][:3, 3], (0.436, 0.555, -0.47), atol=1e-9)
        roll = math.atan2(p[2][2, 1], p[2][1, 1])
        self.assertAlmostEqual(abs(roll), 0.47 / 0.555, places=6)                     # rolled, not slid

    def test_the_tube_points_up_on_its_trunnions_wherever_the_gun_stands(self):
        home = [np.eye(4) for _ in range(7)]
        home[1][1, 3] = home[4][1, 3] = 0.553
        home[2][:3, 3], home[3][:3, 3] = (0.436, 0.555, 0.0), (-0.436, 0.555, 0.0)
        home[5][:3, 3], home[6][:3, 3] = (0.0, 0.837, 0.547), (0.0, 0.806, -0.618)
        for back, lift in ((0.0, 0.0), (0.47, 7.0)):
            level = pmv.gun([m.copy() for m in home], home, back=back, lift_deg=lift)
            up = pmv.raise_tube([m.copy() for m in level], home, 20.0)
            along = lambda p: p[5][:3, 3] - p[6][:3, 3]  # noqa: E731
            a, b = along(level), along(up)
            self.assertAlmostEqual(math.degrees(math.atan2(b[1], b[2]) - math.atan2(a[1], a[2])), 20.0, places=6)
            self.assertAlmostEqual(np.linalg.norm(a), np.linalg.norm(b), places=9)
            for i in range(5):
                np.testing.assert_allclose(up[i], level[i])                            # carriage and wheels stay
        np.testing.assert_allclose(pmv.raised(home[5]), pmv.raise_tube([m.copy() for m in home], home, pmv.RAISED)[5], atol=1e-9)

    def test_a_limb_reaches_its_target_at_its_own_lengths(self):
        u = FakeUnit()
        b = pmv.Body(u)
        p = u.pose()
        for chain in (pmv.LEGS["L"], pmv.ARMS["R"]):
            hip = pmv.at(p, chain[0])
            target = hip + np.array([0.1, -0.55, 0.25])
            b.reach(p, chain, target)
            np.testing.assert_allclose(pmv.at(p, chain[2]), target, atol=1e-6)
            self.assertAlmostEqual(np.linalg.norm(pmv.at(p, chain[1]) - hip), np.linalg.norm(u.joint[chain[1]]), places=6)

    def test_a_target_out_of_reach_leaves_the_limb_straight_towards_it(self):
        u = FakeUnit()
        b = pmv.Body(u)
        p = u.pose()
        hip = pmv.at(p, "Bip01 L Thigh")
        b.reach(p, pmv.LEGS["L"], hip + np.array([0.0, -5.0, 0.0]))
        foot = pmv.at(p, "Bip01 L Foot")
        self.assertLess(np.linalg.norm(foot - hip), 0.81)
        self.assertAlmostEqual(foot[0], hip[0], places=3)

    def test_he_stands_as_tall_as_the_straighter_leg_lets_him(self):
        u = FakeUnit()
        b = pmv.Body(u)
        p = u.pose()
        hip = pmv.at(p, "Bip01 Pelvis")
        # one foot a little ahead, one under him: neither hip height is given
        feet = {"L": hip + np.array([-0.2, -1.1, 0.0]), "R": hip + np.array([0.2, -1.1, 0.12])}
        b.move(p, np.array([0.0, pmv.tall(p, feet, 7.0), 0.0]))
        for s in feet:
            b.reach(p, pmv.LEGS[s], feet[s])
            np.testing.assert_allclose(pmv.at(p, pmv.LEGS[s][2]), feet[s], atol=1e-6)      # no foot in the air
        knees = [pmv.bent(p, s) for s in feet]
        self.assertGreater(min(knees), 6.9)
        self.assertLess(min(knees), 11.0)


if __name__ == "__main__":
    unittest.main()
