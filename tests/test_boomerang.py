# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of tools/boomerang_unit.py that need no game: the weapon laid flat, the spin that only
turns its bone, the hand's clips that switch in one frame, the projectile's anim file.

    venv\\Scripts\\python -I tests\\test_boomerang.py
"""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import boomerang_unit as bu  # noqa: E402
from aoe3game import gr2, gr2_anim as ga  # noqa: E402


class Flat(unittest.TestCase):
    def test_the_thin_axis_ends_along_up(self):
        for thin in range(3):
            for up in ((0, 0, 1), (0, 1, 0), (1, 0, 0)):
                axis = np.zeros(3)
                axis[thin] = 1.0
                np.testing.assert_allclose(bu.lay_flat(thin, up) @ axis, up, atol=1e-9)

    def test_a_weapon_already_flat_is_not_turned(self):
        np.testing.assert_allclose(bu.lay_flat(2, (0, 0, 1)), np.eye(3), atol=1e-12)


class Spin(unittest.TestCase):
    def setUp(self):
        self.clip = ga.Animation.load(bu.spin_clip("w_spin", "Model", ga.STOCK, 0.3))

    def test_it_is_one_turn_of_the_given_length_and_a_valid_file(self):
        self.assertAlmostEqual(self.clip.duration, 0.3, places=6)
        self.assertTrue(gr2.crc_ok(bu.spin_clip("w_spin", "Model", ga.STOCK, 0.3)))

    def test_the_track_never_moves_the_root(self):
        track = self.clip.tracks["model"]
        for t in np.linspace(0.0, 0.3, 13):
            position, _ = track.local(t, (np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0])))
            np.testing.assert_allclose(position, 0.0, atol=1e-9)

    def test_the_last_key_is_the_first_pose_again(self):
        track = self.clip.tracks["model"]
        rest = (np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0]))
        first, last = track.local(0.0, rest)[1], track.local(0.3, rest)[1]
        self.assertAlmostEqual(abs(float(first @ last)), 1.0, places=6)


class Lean(unittest.TestCase):
    def test_the_leaning_spin_still_never_moves_the_root_and_closes(self):
        clip = ga.Animation.load(bu.spin_clip("w_spin", "Model", ga.STOCK, 0.18, 35.0))
        track = clip.tracks["model"]
        rest = (np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0]))
        np.testing.assert_allclose(track.local(0.09, rest)[0], 0.0, atol=1e-9)
        self.assertAlmostEqual(abs(float(track.local(0.0, rest)[1] @ track.local(0.18, rest)[1])), 1.0, places=6)

    def test_the_first_pose_is_the_lean_alone(self):
        clip = ga.Animation.load(bu.spin_clip("w_spin", "Model", ga.STOCK, 0.18, 35.0))
        first = clip.tracks["model"].local(0.0, (np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0])))[1]
        lean = ga.axis_quat(ga.STOCK.back, 35.0)
        self.assertAlmostEqual(abs(float(first @ lean)), 1.0, places=6)

    def test_two_turns_in_a_row_are_one_after_the_other(self):
        a, b = ga.axis_quat((0, 0, 1), 90.0), ga.axis_quat((1, 0, 0), 90.0)
        np.testing.assert_allclose(bu.quat_times(a, a), ga.axis_quat((0, 0, 1), 180.0), atol=1e-12)
        self.assertFalse(np.allclose(bu.quat_times(a, b), bu.quat_times(b, a)))


class Hand(unittest.TestCase):
    def test_the_weapon_is_shown_until_the_release_and_gone_after(self):
        scales = bu.shown_scales([0.0, 0.5, 0.6, 1.0], lambda t: t < 0.6)
        np.testing.assert_allclose(scales[1], np.eye(3).ravel())
        np.testing.assert_allclose(scales[2], np.eye(3).ravel() * bu.GONE)

    def test_a_change_outside_the_clip_is_refused(self):
        with self.assertRaises(ValueError):
            bu.hand_clip("w_throw", "Model", ga.STOCK, 1.0, 1.5, True)

    def test_the_clip_keeps_its_body_clips_length(self):
        clip = ga.Animation.load(bu.hand_clip("w_catch", "Model", ga.STOCK, 1.2, 0.5, False))
        self.assertAlmostEqual(clip.duration, 1.2, places=6)


class AnimFile(unittest.TestCase):
    def test_it_names_the_model_and_the_spin_with_windows_line_endings(self):
        text = bu.projectile_animfile("a\\b_projectile", "a\\b_spin")
        self.assertIn("<file>a\\b_projectile</file>", text)
        self.assertIn("<file>a\\b_spin</file>", text)
        self.assertNotIn("\n", text.replace("\r\n", ""))


if __name__ == "__main__":
    unittest.main()
