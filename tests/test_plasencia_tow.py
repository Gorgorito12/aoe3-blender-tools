# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/plasencia_tow.py and tools/plasencia_wear.py: the pieces that need no game files."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "aoe3_blender_tools"))
import plasencia_tow as pt  # noqa: E402
import plasencia_wear as pw  # noqa: E402


class Tow(unittest.TestCase):
    def test_a_planted_foot_keeps_its_share_and_the_ends_are_exact(self):
        way = list(np.linspace(0, 1, 11))
        high = [0.11, 0.11, 0.3, 0.3, 0.11, 0.11, 0.11, 0.3, 0.3, 0.11, 0.11]
        got = pt.held(high, way)
        self.assertEqual((got[0], got[1], got[-1], got[-2]), (0.0, 0.0, 1.0, 1.0))
        self.assertEqual(len(set(got[4:7])), 1)
        self.assertTrue(all(b >= a for a, b in zip(got, got[1:])))

    def test_everything_but_the_root_goes_back(self):
        poses = pt.set_back([[np.eye(4) for _ in range(4)]], 0.5)
        self.assertEqual([p[2, 3] for p in poses[0]], [0.0, -0.5, -0.5, -0.5])

    def test_the_sections_share_out_every_mesh_once(self):
        names = [pt.PREFIX + n for n in pt.GUN + ("mule19", "hat17")]
        lead, *steps, gun = pt.sections(names, -1.18, 0.56).split("\n")
        self.assertEqual([s.count("<linkconstraint>1<") for s in steps], [1, 1])     # three follow, as the falconet's
        self.assertFalse([n for n in names for s in steps if f">{n}<" in s])
        self.assertEqual(lead.count("<linkcomponent>"), 2)
        self.assertEqual(gun.count("<linkcomponent>"), len(pt.GUN))
        self.assertIn("<linkoffset>-1.74</linkoffset>", gun)
        self.assertIn("<linkconstraint>1</linkconstraint>", gun)
        self.assertIn(">towed_tow_eye<", gun)


class Wear(unittest.TestCase):
    def setUp(self):
        self.colour = np.full((64, 64, 4), 120, np.uint8)
        self.colour[..., 3] = 255
        self.colour[:8, :8, 3] = 0                       # the player-colour stripe
        self.bump = np.full((64, 64, 4), 128, np.uint8)
        self.bump[:, :32, 0], self.bump[:, 32:, 0] = 130, 15      # metal, wood

    def test_the_metal_shines_less_and_the_stripe_and_the_normals_stay(self):
        c, b = pw.worn(self.colour, self.bump)
        self.assertLess(b[8:, :32, 0].mean(), 75)
        self.assertLessEqual(b[:, 32:, 0].max(), 15)
        np.testing.assert_array_equal(c[:8, :8], self.colour[:8, :8])
        np.testing.assert_array_equal(b[..., 1:], self.bump[..., 1:])
        np.testing.assert_array_equal(c[..., 3], self.colour[..., 3])

    def test_with_every_amount_at_zero_nothing_changes(self):
        c, b = pw.worn(self.colour, self.bump, shine=1, rust=0, grime=0, damage=0)
        np.testing.assert_array_equal(c, self.colour)
        np.testing.assert_array_equal(b, self.bump)


if __name__ == "__main__":
    unittest.main()
