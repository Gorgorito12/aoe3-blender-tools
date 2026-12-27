# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of tools/shoulder_launcher_unit.py that need no game: the least turn between two directions,
the reload's beats, the clips' lengths and the animation file.

    venv\\Scripts\\python -I tests\\test_shoulder_launcher.py
"""
import os
import sys
import types
import unittest
import xml.etree.ElementTree as ET

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import shoulder_launcher_unit as sl  # noqa: E402

BORROWED = ("walk", "jog", "run", "idle", "bored", "death")


def lengths(shot, cycle, load):
    man = types.SimpleNamespace(clips={k: types.SimpleNamespace(duration=1.0) for k in BORROWED})
    return sl.lengths(man, shot, cycle, load)


class Turns(unittest.TestCase):
    def test_it_takes_one_direction_to_the_other_and_is_a_turn(self):
        rng = np.random.default_rng(3)
        for _ in range(50):
            a, b = rng.normal(size=3), rng.normal(size=3)
            r = sl.turn_between(a, b)
            np.testing.assert_allclose(r @ (a / np.linalg.norm(a)), b / np.linalg.norm(b), atol=1e-9)
            np.testing.assert_allclose(r @ r.T, np.eye(3), atol=1e-9)
            self.assertAlmostEqual(np.linalg.det(r), 1.0)

    def test_the_same_direction_and_the_opposite_one(self):
        a = np.array([0.0, 0.6, 0.8])
        np.testing.assert_allclose(sl.turn_between(a, a), np.eye(3))
        r = sl.turn_between(a, -a)
        np.testing.assert_allclose(r @ a, -a, atol=1e-9)
        self.assertAlmostEqual(np.linalg.det(r), 1.0)

    def test_a_mix_starts_at_one_frame_and_ends_at_the_other(self):
        a = sl.frame(np.eye(3), [0.0, 0.0, 0.0])
        b = sl.frame(sl.turn_between([0, 1, 0], [0, 0, 1]), [1.0, 2.0, 3.0])
        np.testing.assert_allclose(sl.mix(a, b, 0.0), a, atol=1e-9)
        np.testing.assert_allclose(sl.mix(a, b, 1.0), b, atol=1e-9)


class Times(unittest.TestCase):
    def test_the_reloads_beats_are_in_order(self):
        self.assertEqual(list(sl.BEATS.values()), sorted(sl.BEATS.values()))

    def test_a_shot_and_its_reload_last_the_units_cycle(self):
        for _folder, _hat, shot, cycle, load in sl.UNITS.values():
            size = lengths(shot, cycle, load)
            self.assertAlmostEqual(size["shot"] + size["reload"], cycle)
            self.assertLessEqual(size["load"], size["reload"] + 1e-9)       # he is loaded before the next shot
            self.assertLess(sl.FIRE, size["shot"])
            self.assertEqual(set(sl.CLIPS) - set(size), set())


class AnimFile(unittest.TestCase):
    def setUp(self):
        _folder, _hat, shot, cycle, load = sl.UNITS["cohete"]
        self.size = lengths(shot, cycle, load)
        self.text = sl.anim_file("some\\folder", "some\\hat", self.size)
        self.root = ET.fromstring(self.text.encode("utf-8"))
        self.anims = {a.text.strip(): a for a in self.root.findall("anim")}

    def test_it_has_windows_line_endings_only(self):
        self.assertEqual(self.text.count("\n"), self.text.count("\r\n"))

    def test_every_animation_names_a_clip_the_tool_writes(self):
        self.assertEqual(set(self.anims), {n for n, _ in sl.ANIMS})
        self.assertEqual({c for _, c in sl.ANIMS}, set(sl.CLIPS))
        for name, clip in sl.ANIMS:
            self.assertTrue(self.anims[name].find("assetreference/file").text.endswith("shoulder_" + clip))

    def test_the_rocket_leaves_when_it_did(self):
        attack = [t for t in self.anims["Bombard_ranged_attack"].iter("tag") if t.get("type") == "Attack"][0]
        self.assertAlmostEqual(float(attack.text) * self.size["shot"], sl.FIRE, places=3)

    def test_the_tags_are_inside_their_clips_and_only_the_shot_burns(self):
        for name, clip in sl.ANIMS:
            self.assertTrue(all(0.0 <= float(t.text) <= 1.0 for t in self.anims[name].iter("tag")), name)
            self.assertEqual(self.anims[name].find("attach") is not None, clip == "shot", name)

    def test_the_circle_under_him_is_marked_as_a_false_shadow(self):
        self.assertEqual(self.root.find("component/decal/texture").get("isfakeshadow"), "1")


if __name__ == "__main__":
    unittest.main()
