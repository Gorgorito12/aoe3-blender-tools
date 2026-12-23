# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of tools/boomerang_unit.py that need no game: the weapon laid flat, the spin that only
turns its bone, the hand's clips that switch at once, the projectile's anim file; and the catch of
tools/boomerang_catch.py on a plain human rig.

    venv\\Scripts\\python -I tests\\test_boomerang.py
"""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import boomerang_catch as bc  # noqa: E402
import boomerang_unit as bu  # noqa: E402
from aoe3game import gr2, gr2_anim as ga  # noqa: E402
from aoe3game.gr2_skin import quat_matrix  # noqa: E402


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
        self.clip = ga.Animation.load(bu.spin_clip("w_spin", "Model", 0.3))

    def test_it_is_one_turn_of_the_given_length_and_a_valid_file(self):
        self.assertAlmostEqual(self.clip.duration, 0.3, places=6)
        self.assertTrue(gr2.crc_ok(bu.spin_clip("w_spin", "Model", 0.3)))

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
        clip = ga.Animation.load(bu.spin_clip("w_spin", "Model", 0.18, 35.0))
        track = clip.tracks["model"]
        rest = (np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0]))
        np.testing.assert_allclose(track.local(0.09, rest)[0], 0.0, atol=1e-9)
        self.assertAlmostEqual(abs(float(track.local(0.0, rest)[1] @ track.local(0.18, rest)[1])), 1.0, places=6)

    def test_the_first_pose_is_the_lean_alone(self):
        clip = ga.Animation.load(bu.spin_clip("w_spin", "Model", 0.18, 35.0))
        first = clip.tracks["model"].local(0.0, (np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0])))[1]
        lean = ga.axis_quat(ga.STOCK.back, 35.0)
        self.assertAlmostEqual(abs(float(first @ lean)), 1.0, places=6)

    def test_the_clip_is_in_the_games_axes(self):
        # The game does not turn a clip to its axes: one in 3ds Max's rolled about the line of flight.
        basis = ga.Basis.of(gr2.load(bu.spin_clip("w_spin", "Model", 0.24)).root())
        np.testing.assert_allclose((basis.right, basis.up, basis.back),
                                   (ga.STOCK.right, ga.STOCK.up, ga.STOCK.back))

    def test_it_turns_and_leans_to_the_side_it_comes_back_on(self):
        rest = (np.zeros(3), np.array([0.0, 0.0, 0.0, 1.0]))
        for side in (1, -1):
            towards = side * ga.STOCK.right  # a projectile flies towards its model's back axis, +Z
            flat = ga.Animation.load(bu.spin_clip("w_spin", "Model", 0.24, 0.0, side)).tracks["model"]
            quarter = quat_matrix(flat.local(0.06, rest)[1])[:3, :3]
            np.testing.assert_allclose(quarter @ ga.STOCK.back, towards, atol=1e-6)  # the front goes to that side
            np.testing.assert_allclose(quarter @ ga.STOCK.up, ga.STOCK.up, atol=1e-6)
            leaning = ga.Animation.load(bu.spin_clip("w_spin", "Model", 0.24, 20.0, side)).tracks["model"]
            for t in (0.0, 0.06, 0.15):
                up = quat_matrix(leaning.local(t, rest)[1])[:3, :3] @ ga.STOCK.up
                self.assertAlmostEqual(float(up @ towards), np.sin(np.radians(20.0)), places=5)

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

    def test_the_switch_takes_less_than_a_frame_of_any_screen(self):
        track = gr2.load(bu.hand_clip("w_catch", "Model", ga.STOCK, 1.2, 0.5, False)).root()
        curve = track.get("TrackGroups")[0].get("TransformTracks")[0].get("ScaleShearCurve")
        knots = np.frombuffer(bytes(curve.get("Knots").raw), "<f4")
        self.assertLess(float(np.min(np.diff(knots))), 1.0 / 240.0)


# A man facing +z, his right at +x: joint positions in metres, every bone unturned.
JOINTS = (("Bip01", None, (0, 1.05, 0)), ("Bip01 Pelvis", "Bip01", (0, 1.05, 0)),
          ("Bip01 L Thigh", "Bip01 Pelvis", (-0.12, 1.0, 0)), ("Bip01 L Calf", "Bip01 L Thigh", (-0.14, 0.56, 0.14)),
          ("Bip01 L Foot", "Bip01 L Calf", (-0.18, 0.12, 0.10)), ("Bip01 R Thigh", "Bip01 Pelvis", (0.12, 1.0, 0)),
          ("Bip01 R Calf", "Bip01 R Thigh", (0.13, 0.56, 0.06)), ("Bip01 R Foot", "Bip01 R Calf", (0.14, 0.12, -0.12)),
          ("Bip01 Spine", "Bip01", (0, 1.2, 0)), ("Bip01 Spine1", "Bip01 Spine", (0, 1.45, 0)),
          ("Bip01 R Clavicle", "Bip01 Spine1", (0.04, 1.65, 0)), ("Bip01 R UpperArm", "Bip01 R Clavicle", (0.18, 1.62, 0)),
          ("Bip01 R ForeArm", "Bip01 R UpperArm", (0.28, 1.35, -0.08)), ("Bip01 R Hand", "Bip01 R ForeArm", (0.30, 1.15, 0.12)),
          ("Bip01 Prop1", "Bip01 R Hand", (0.32, 1.12, 0.20)), ("Bip01 Head", "Bip01 Spine1", (0, 1.75, 0)),
          ("Bip01 L Clavicle", "Bip01 Spine1", (-0.04, 1.65, 0)), ("Bip01 L UpperArm", "Bip01 L Clavicle", (-0.18, 1.62, 0)),
          ("Bip01 L ForeArm", "Bip01 L UpperArm", (-0.28, 1.35, -0.05)),
          ("Bip01 L Hand", "Bip01 L ForeArm", (-0.24, 1.22, 0.20)))


class Catch(unittest.TestCase):
    def setUp(self):
        names = [n for n, _p, _at in JOINTS]
        where = {n: np.array(at, np.float64) for n, _p, at in JOINTS}
        rest = [(where[n] - (where[p] if p else 0.0), np.array([0.0, 0.0, 0.0, 1.0])) for n, p, _at in JOINTS]
        self.rig = ga.Rig(names, [names.index(p) if p else -1 for _n, p, _at in JOINTS], rest, ga.STOCK)
        self.last = self.rig.by_name(self.rig.rest_worlds())
        self.first = bc.gp.rotate_about(self.last, self.rig, "bip01 spine", "bip01 spine", (0, 1, 0), 20.0)
        self.gesture = bc.Gesture(self.rig, self.first, self.last)

    def test_it_starts_and_ends_in_the_poses_given(self):
        for t, pose in ((0.0, self.first), (bc.LENGTH, self.last)):
            for bone, frame in self.gesture.at(t).items():
                if bone != bc.HOLDS or t > 0.0:      # the weapon is out of sight at the start: held already
                    np.testing.assert_allclose(frame, pose[bone], atol=2e-3, err_msg=bone)

    def test_the_hand_is_up_in_front_at_the_catch_and_the_eyes_are_on_it(self):
        pose = self.gesture.at(bc.CATCH)
        hand, head = pose["bip01 r hand"][:3, 3], pose[bc.HEAD]
        np.testing.assert_allclose(hand, bc.HAND, atol=1e-3)
        self.assertGreater(hand[1], head[1, 3] - 0.1)
        face = head[:3, :3] @ self.gesture.face
        self.assertGreater(float(face @ bc.gp.unit(hand - head[:3, 3])), 0.8)

    def test_the_front_foot_steps_out_and_back_and_the_rear_one_keeps_its_toes(self):
        toe = np.array([0.0, 0.0, bc.TOE])
        rest = self.last["bip01 r foot"][:3, 3] * (1, 0, 1) + toe
        in_foot = np.linalg.inv(self.last["bip01 r foot"]) @ np.append(rest, 1.0)
        out = []
        for t in np.linspace(0.0, bc.LENGTH, 49):
            pose = self.gesture.at(t)
            np.testing.assert_allclose((pose["bip01 r foot"] @ in_foot)[:3], rest, atol=1e-6)
            out.append(pose["bip01 l foot"][2, 3] - self.last["bip01 l foot"][2, 3])
        self.assertGreater(max(out), bc.STEP * 0.9)
        self.assertLess(abs(out[0]) + abs(out[-1]), 1e-6)

    def test_the_weapon_stays_in_the_hand_and_no_elbow_bends_backward(self):
        for t in np.linspace(0.0, bc.LENGTH, 49):
            pose = self.gesture.at(t)
            np.testing.assert_allclose(np.linalg.inv(pose["bip01 r hand"]) @ pose[bc.HOLDS], self.gesture.hold, atol=1e-9)
            for side in "lr":
                chain = bc.CHAIN[side, "arm"]
                a, b, c = (pose[n][:3, 3] for n in chain)
                bend = np.cross(b - a, c - b)
                if np.linalg.norm(bend) > 0.02 * np.linalg.norm(b - a) * np.linalg.norm(c - b):
                    self.assertGreater(float(bend @ (pose[chain[0]][:3, :3] @ self.gesture.bends[side, "arm"])), 0.0)

    def test_a_path_goes_through_its_keys_without_stopping(self):
        path = bc.Path([(0.0, {"v": (0.0, 0.0)}), (0.5, {"v": (1.0, 1.0)}), (1.0, {"v": (2.0, 0.0)})])
        np.testing.assert_allclose(path.at(0.5)["v"], (1.0, 1.0))
        step = path.at(0.501)["v"] - path.at(0.499)["v"]
        self.assertGreater(float(step[0]), 0.0035)      # 2 m/s across: the middle key does not halt it

    def test_another_catch_time_and_length_only_stretch_it(self):
        data = bc.body_clip("w_reload", self.rig, self.gesture, 1.5, 0.75)
        self.assertTrue(gr2.crc_ok(data))
        clip = ga.Animation.load(data)
        self.assertAlmostEqual(clip.duration, 1.5, places=6)
        hand = self.rig.by_name(self.rig.pose(clip, 0.75))["bip01 r hand"][:3, 3]
        np.testing.assert_allclose(hand, bc.HAND, atol=2e-3)


class AnimFile(unittest.TestCase):
    def test_it_names_the_model_and_the_spin_with_windows_line_endings(self):
        text = bu.projectile_animfile("a\\b_projectile", "a\\b_spin")
        self.assertIn("<file>a\\b_projectile</file>", text)
        self.assertIn("<file>a\\b_spin</file>", text)
        self.assertNotIn("\n", text.replace("\r\n", ""))


if __name__ == "__main__":
    unittest.main()
