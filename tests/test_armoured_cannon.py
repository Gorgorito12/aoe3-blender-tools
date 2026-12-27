# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of tools/armoured_cannon_unit.py that need no game: the recoil's curve, the barrel found in a
welded mesh, the sections that bend in tow and the animation file.

    venv\\Scripts\\python -I tests\\test_armoured_cannon.py
"""
import os
import sys
import unittest
import xml.etree.ElementTree as ET

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import armoured_cannon_unit as ac  # noqa: E402


class Recoil(unittest.TestCase):
    def test_it_is_still_before_the_shot_and_back_in_its_place_at_the_end(self):
        for t in (0.0, ac.FLASH, ac.OUT, ac.END):
            self.assertEqual(ac.recoil(t), 0.0)

    def test_it_goes_in_at_once_and_stays_a_moment(self):
        self.assertAlmostEqual(ac.recoil(ac.IN), 1.0)
        self.assertAlmostEqual(ac.recoil(ac.HELD), 1.0)

    def test_it_comes_out_slower_than_it_went_in_and_never_turns_back(self):
        out = [ac.recoil(t) for t in np.linspace(ac.HELD, ac.OUT, 60)]
        self.assertTrue(all(b <= a + 1e-12 for a, b in zip(out, out[1:])))
        self.assertGreater(ac.OUT - ac.HELD, 5 * (ac.IN - ac.FLASH))

    def test_it_has_no_jump(self):
        t = np.linspace(0.0, ac.END, 2000)
        self.assertLess(np.abs(np.diff([ac.recoil(x) for x in t])).max(), 0.03)


def box(x, y, z):
    """The corners of a box: (low, high) an axis."""
    return np.array([(a, b, c) for a in x for b in y for c in z], float)


class Barrel(unittest.TestCase):
    def setUp(self):
        c = ac.Cannon.__new__(ac.Cannon)
        turret, tube = box((-0.5, 0.5), (0.0, 1.0), (-0.5, 0.5)), box((-0.1, 0.1), (0.4, 0.6), (-1.5, 0.2))
        c.pos = np.concatenate([turret, tube])
        faces = np.array([(i, j, k) for i, j, k in ((0, 1, 2), (1, 3, 2), (4, 5, 6), (5, 7, 6), (0, 1, 4), (2, 3, 6))])
        c.tris = np.concatenate([faces, faces + 8])
        c.piece = np.repeat([0, 1], len(faces))
        self.cannon = c

    def test_the_piece_that_sticks_out_furthest_is_the_barrel(self):
        self.assertEqual(self.cannon._barrel(), 1)

    def test_it_measures_what_shows_of_it(self):
        self.cannon.barrel = 1
        # The corners of this turret are over and under the barrel's height by more than the measure's reach.
        self.cannon.pos[:8, 1] = np.tile([0.3, 0.3, 0.7, 0.7], 2)
        self.assertAlmostEqual(self.cannon._shows(), 1.0)

    def test_the_two_halves_have_every_triangle_once(self):
        self.cannon.barrel = 1
        on, off = self.cannon.split()
        self.assertEqual(len(on) + len(off), len(self.cannon.tris))
        self.assertTrue((on >= 8).all() and (off < 8).all())


class Beam(unittest.TestCase):
    def setUp(self):
        """A box from z = -3 to 1, with a corner for each face it has."""
        pos, nrm, uvs = [], [], []
        for axis in range(3):
            for side in (0, 1):
                for a in (0, 1):
                    for b in (0, 1):
                        at = [0, 0, 0]
                        at[axis], at[(axis + 1) % 3], at[(axis + 2) % 3] = side, a, b
                        pos.append((at[0], at[1], 4.0 * at[2] - 3.0))
                        nrm.append(np.eye(3)[axis] * (2 * side - 1))
                        uvs.append((at[2], at[0] + at[1]))
        self.pos, self.nrm, self.uvs = np.array(pos, float), np.array(nrm, float), np.array(uvs, float)

    def test_the_two_parts_meet_at_the_cut_and_stay_closed(self):
        back, _ = ac.cut_beam(self.pos, self.nrm, self.uvs, 0.0, False)
        front, _ = ac.cut_beam(self.pos, self.nrm, self.uvs, 0.0, True)
        self.assertEqual((back[:, 2].min(), back[:, 2].max()), (-3.0, 0.0))
        self.assertEqual((front[:, 2].min(), front[:, 2].max()), (0.0, 1.0))
        np.testing.assert_allclose(back[:, :2], self.pos[:, :2])
        np.testing.assert_allclose(front[:, :2], self.pos[:, :2])

    def test_the_texture_does_not_stretch(self):
        cut, uvs = ac.cut_beam(self.pos, self.nrm, self.uvs, 0.0, False)
        sides = self.nrm[:, 2] == 0
        np.testing.assert_allclose(uvs[sides, 0], (cut[sides, 2] + 3.0) / 4.0)


class Shafts(unittest.TestCase):
    def tip(self, share, fore):
        return (ac.Moves.dropped(fore, share) @ np.array([0.0, *ac.SHAFT[1][1:], 1.0]))[1]

    def test_they_drop_until_their_ends_are_on_the_ground(self):
        for lift in (0.0, 0.2):
            fore = ac.frame(np.eye(3), [0.0, lift, 0.0])
            self.assertAlmostEqual(self.tip(0.0, fore), ac.SHAFT[1][1] + lift)
            self.assertAlmostEqual(self.tip(1.0, fore), 2 * ac.SHAFT[2], places=3)
            self.assertGreater(self.tip(0.5, fore), 2 * ac.SHAFT[2])

    def test_they_stay_hinged_to_the_bed(self):
        hinge = np.array([0.0, *ac.SHAFT[0][1:], 1.0])
        np.testing.assert_allclose(ac.Moves.dropped(np.eye(4), 1.0) @ hinge, hinge, atol=1e-9)


class Changes(unittest.TestCase):
    def test_they_start_in_one_mode_and_end_in_the_other(self):
        tow, ready = (0.0, 0.0, 0.0), (ac.ROLLS, ac.ASIDE, 180.0)
        np.testing.assert_allclose(ac.deploys(0.0), tow, atol=1e-9)
        np.testing.assert_allclose(ac.deploys(ac.DEPLOY), ready, atol=1e-9)
        np.testing.assert_allclose(ac.hitches(0.0), ready, atol=1e-9)
        np.testing.assert_allclose(ac.hitches(ac.HITCH_UP), tow, atol=1e-9)

    def test_nothing_goes_back_and_forth(self):
        go = np.diff([ac.deploys(t) for t in np.linspace(0.0, ac.DEPLOY, 90)], axis=0)
        back = np.diff([ac.hitches(t) for t in np.linspace(0.0, ac.HITCH_UP, 90)], axis=0)
        self.assertTrue((go >= -1e-9).all() and (back <= 1e-9).all())

    def test_the_wheels_close_their_loop_and_hardly_slide(self):
        for axle, m in ac.spun(1.0).items():
            np.testing.assert_allclose(m, np.eye(4)[:len(m), :len(m)], atol=1e-9)
            for seconds in (ac.MARCH, ac.DRAW):
                self.assertLess(abs(ac.TURNS[axle] * 2 * np.pi * ac.RADIUS[axle] / (seconds * ac.PACE) - 1), 0.03)


class AnimFile(unittest.TestCase):
    def setUp(self):
        self.text = ac.anim_file("units\\some\\folder")
        self.root = ET.fromstring(self.text.encode("utf-8"))

    def test_it_has_windows_line_endings_only(self):
        self.assertEqual(self.text.count("\n"), self.text.count("\r\n"))

    def test_every_animation_names_a_clip_and_keeps_the_horse(self):
        anims = {a.text.strip(): a for a in self.root.findall("anim")}
        self.assertEqual(set(anims), {n for n, _ in ac.ANIMS})
        for name, clip in ac.ANIMS:
            self.assertTrue(anims[name].find("assetreference/file").text.endswith("armoured_" + clip))
            self.assertTrue(ac.CLIPS[clip][2], name)
            self.assertEqual(anims[name].find("attach").get("syncanims"), "1", name)

    def test_the_piece_behind_the_hitch_is_every_mesh_but_the_fore_carriage(self):
        lead, late = self.root.find("component").findall("linksection")
        self.assertEqual([c.text for c in lead.findall("linkcomponent")], ["towed_front_wheels", "towed_fore", "towed_shafts"])
        self.assertEqual([c.text for c in late.findall("linkcomponent")], ["towed_bed", "towed_dome", "towed_gun", "towed_wheels"])
        self.assertEqual((lead.find("linkconstraint").text, late.find("linkconstraint").text), ("0", "1"))

    def test_the_horse_has_a_clip_for_each_of_the_units(self):
        horse = {a.text.strip(): [f.text for f in a.iter("file")] for a in
                 ET.fromstring(ac.horse_file("some\\folder").encode("utf-8")).findall("anim")}
        self.assertEqual(set(horse), {n for n, _ in ac.ANIMS})
        for name, clip in ac.ANIMS:
            for f in horse[name]:
                ours = f.startswith("some\\folder\\armoured_horse_")
                self.assertTrue(ours or f.startswith(ac.CAVALRY), f)
                if ours:
                    self.assertTrue(ac.CLIPS[f.rsplit("horse_", 1)[1]][3], f)

    def test_the_shot_hits_and_smokes(self):
        shot = [a for a in self.root.findall("anim") if a.text.strip() == "Bombard_ranged_attack"][0]
        self.assertEqual({t.get("type") for t in shot.iter("tag")}, {"Attack", "SpecificSoundSet", "Particles"})


if __name__ == "__main__":
    unittest.main()
