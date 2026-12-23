# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of tools/plasencia_unit.py that need no game: the flat rig's names, the mirrored
figure in the checks' job, the mule's path in the change of mode, the upper body turned bone on
bone, the clip writer with a scale per key.

    venv\\Scripts\\python -I tests\\test_plasencia.py
"""
import math
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import plasencia_unit as pu  # noqa: E402
from aoe3game import gr2, gr2_anim as ga  # noqa: E402


def standing():
    """A fake unit whose gunner's joints are 0.3 apart along each parent's y, and his pose upright."""
    unit = pu.Unit.__new__(pu.Unit)
    unit.joint = {c: np.array([0.0, 0.3, 0.0]) for c in pu.TREE}
    pose = [np.eye(4) for _ in range(pu.FIRST_MAN + len(pu.PEOPLE))]
    unit.chain(pose)
    return unit, pose


def turned(pose, angle):
    m = pu.yaw_matrix(angle)
    return [m @ p for p in pose]


class Names(unittest.TestCase):
    def test_the_flat_rig_has_24_figure_bones_and_28_of_the_mule(self):
        self.assertEqual(len(pu.PEOPLE), 24)
        self.assertEqual(len(pu.ANIMAL), 28)
        self.assertEqual(pu.pm("Bip01 Head"), "pm_00")
        self.assertEqual(pu.pm("+Bip01 R UpperArm"), "pm_23")
        self.assertEqual(pu.pm("HS Bone Arm Lt"), "pm_24")
        self.assertEqual(pu.FIRST_ANIMAL + len(pu.ANIMAL), pu.HITCH)

    def test_every_figure_bone_has_its_place_in_the_chain(self):
        self.assertEqual(sorted(pu.ORDER), sorted(pu.PEOPLE))
        self.assertEqual(sorted(pu.TREE), sorted(n for n in pu.PEOPLE if n != "Bip01 Pelvis"))
        seen = {"Bip01 Pelvis"}
        for n in pu.ORDER[1:]:
            self.assertIn(pu.TREE[n], seen, n)       # a parent comes before its child
            seen.add(n)

    def test_a_second_bone_takes_the_stock_bone_of_its_name(self):
        self.assertEqual(pu.stock_bone("+Bip01 L Hand"), "bip01 l hand")
        self.assertEqual(pu.stock_bone("Hat"), "bip01 head")


class Job(unittest.TestCase):
    def test_the_mirrored_figure_has_his_left_on_the_r_bones(self):
        rig = pu.human_rig()
        feet = {f["name"]: f["bone"] for f in rig["feet"]}
        self.assertEqual(feet["left foot"], pu.pm("Bip01 R Foot"))
        self.assertEqual(rig["cross"], [[pu.pm("Bip01 R Foot"), pu.pm("Bip01 L Foot")]])
        knees = {h["name"]: h["upper"] for h in rig["hinges"]}
        self.assertEqual(knees["left knee"], pu.pm("Bip01 R Thigh"))

    def test_a_raised_limit_says_why(self):
        for clip, (limits, why) in pu.RAISED.items():
            self.assertTrue(limits and len(why) > 20, clip)


class Geometry(unittest.TestCase):
    def test_a_yaw_turns_z_onto_its_heading(self):
        for a in (-2.0, -0.3, 0.0, 1.1, 3.0):
            d = pu.yaw_matrix(a)[:3, :3] @ np.array([0.0, 0.0, 1.0])
            self.assertAlmostEqual(pu.heading(d), a, places=9)

    def test_the_mule_comes_from_four_units_aside_and_ends_at_its_place(self):
        for reverse in (False, True):
            np.testing.assert_allclose(pu.tow_origin(1.0, reverse), pu.TOW_ROOT, atol=1e-9)
            self.assertAlmostEqual(float(pu.tow_origin(0.0, reverse)[0]), -4.0)

    def test_a_chain_keeps_the_joints_at_their_lengths(self):
        unit, pose = standing()
        pose[pu.man("Bip01 Head")][:3, 3] += [0.5, 0.2, -0.1]
        unit.chain(pose)
        for c, p in pu.TREE.items():
            d = np.linalg.norm(pose[pu.man(c)][:3, 3] - pose[pu.man(p)][:3, 3])
            self.assertAlmostEqual(float(d), 0.3, places=9)


class UpperBody(unittest.TestCase):
    def test_no_bone_turns_the_other_way_round_from_its_parent(self):
        unit, pose = standing()
        n = 11
        first, last = turned(pose, 0.0), turned(pose, math.radians(179.0))
        poses = []
        for k in range(n):
            w = k / (n - 1)
            mid = turned(pose, math.radians(179.0) * w)
            # the fault: the head goes the other way round
            mid[pu.man("Bip01 Head")] = turned(pose, -math.radians(181.0) * w)[pu.man("Bip01 Head")]
            poses.append(mid)
        poses[0], poses[-1] = first, last
        off = np.linalg.inv(poses[5][pu.man("Bip01 Neck")]) @ poses[5][pu.man("Bip01 Head")]
        self.assertGreater(math.degrees(math.acos((np.trace(off[:3, :3]) - 1) / 2)), 90.0)
        pu.rejoin_upper(unit, poses, 0, n - 1, [k / (n - 1) for k in range(n)])
        for k in range(n):
            for c in pu.UPPER:
                off = np.linalg.inv(poses[k][pu.man(pu.TREE[c])]) @ poses[k][pu.man(c)]
                np.testing.assert_allclose(off[:3, :3], np.eye(3), atol=1e-6)
                np.testing.assert_allclose(off[:3, 3], [0.0, 0.3, 0.0], atol=1e-6)


class Writer(unittest.TestCase):
    def test_a_scale_per_key_is_written_as_a_curve(self):
        t = np.linspace(0.0, 1.0, 5)
        pos = np.zeros((5, 3))
        quat = np.tile([0.0, 0.0, 0.0, 1.0], (5, 1))
        scale = np.array([np.eye(3).ravel() * k for k in (0.1, 0.3, 0.5, 0.8, 1.0)])
        buf = ga.animation_file("c", 1.0, "root", [("root", t, pos, quat), ("b", t, pos + [[0, 1, 0]], quat)],
                                scales={"b": scale})
        self.assertTrue(gr2.crc_ok(buf))
        tracks = {tr.get("Name"): tr for tr in gr2.load(buf).root().get("TrackGroups")[0].get("TransformTracks")}
        c = ga.Curve.of(tracks["b"].get("ScaleShearCurve"))
        self.assertAlmostEqual(float(np.asarray(c.sample(0.5)).ravel()[0]), 0.5, places=5)
        self.assertTrue(ga.Curve.of(tracks["root"].get("ScaleShearCurve")).empty())


if __name__ == "__main__":
    unittest.main()
