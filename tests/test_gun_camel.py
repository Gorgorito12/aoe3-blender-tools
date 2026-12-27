# SPDX-License-Identifier: GPL-3.0-or-later
"""A model taken apart by bone and written again (aoe3game/gr2_parts.py) and the pieces of
tools/make_gun_camel.py that need no game: synthetic streams, meshes and placements only.

    venv\\Scripts\\python -I tests\\test_gun_camel.py
"""
import math
import os
import struct
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import make_gun_camel as gc  # noqa: E402
from aoe3game import gr2, gr2_mesh, gr2_parts, gr2_skin, gr2_write  # noqa: E402
from aoe3game.gr2_anim import Rig  # noqa: E402


def packed_stream(rigid_normals, skinned_normal):
    """A packed vertex stream: one rigid block of four vertices on bone 0, one skinned vertex."""
    head = 64
    table = struct.pack("<HHI", 1, 0, 0)
    block = bytearray(112)
    xs, ys, zs = [0.0, 1.0, 0.0, 1.0], [0.0, 0.0, 1.0, 1.0], [0.5] * 4
    struct.pack_into("<12f", block, 0, *xs, *ys, *zs)
    for k, n in enumerate(rigid_normals):
        block[48 + 4 * k:52 + 4 * k] = bytes(n) + b"\xff"
    struct.pack_into("<8f", block, 80, *([0.25, 0.75] * 4))
    sk = bytearray(32)
    struct.pack_into("<3f", sk, 0, 2.0, 2.0, 2.0)
    sk[12:16] = bytes([255, 0, 0, 0])
    sk[16:20] = bytes(skinned_normal) + b"\xff"
    struct.pack_into("<2f", sk, 24, 0.5, 0.5)
    body = table + bytes(block) + bytes(sk)
    words = [gr2_mesh.FD_MAGIC, head + len(body) - 12, 0, 5, 1, len(table), 1, 112, 1, 32, 4, 1]
    return struct.pack("<12I", *words) + bytes(head - 48) + body


def quad_model(name="part", tris=None):
    pos = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (3, 0, 0), (3, 1, 0)]
    nrm = [(0, 0, 1)] * len(pos)
    uvs = [(p[0] / 3.0, p[1]) for p in pos]
    tris = tris or [(0, 1, 2), (0, 2, 3), (4, 5, 6), (1, 4, 2)]
    return gr2_write.static_model(name, pos, nrm, uvs, tris, texture="t\\a.ddt", bump="t\\a_b.ddt")


class PackedNormals(unittest.TestCase):
    def test_bytes_biased_by_64_of_127(self):
        raw = packed_stream([(127, 64, 64), (0, 64, 64), (64, 127, 64), (64, 48, 125)], (64, 64, 0))
        n = gr2_parts.packed_normals(raw)
        self.assertEqual(n.shape, (5, 3))
        self.assertTrue(np.allclose(n[0], (1, 0, 0), atol=0.02))
        self.assertTrue(np.allclose(n[1], (-1, 0, 0), atol=0.02))
        self.assertTrue(np.allclose(n[2], (0, 1, 0), atol=0.02))
        self.assertTrue(np.allclose(n[3], (0, -0.25, 0.97), atol=0.03))
        self.assertTrue(np.allclose(n[4], (0, 0, -1), atol=0.02))
        self.assertTrue(np.allclose(np.linalg.norm(n, axis=1), 1.0))

    def test_a_bad_stream_is_refused(self):
        raw = bytearray(packed_stream([(64, 64, 127)] * 4, (64, 64, 127)))
        raw[0] ^= 1
        with self.assertRaises(gr2.Gr2Error):
            gr2_parts.packed_normals(bytes(raw))


class Components(unittest.TestCase):
    def test_welded_by_position(self):
        pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 0, 0.0], [2, 0, 0], [1, 1, 0],
                        [5, 5, 5], [6, 5, 5], [5, 6, 5]], np.float64)
        tris = np.array([[0, 1, 2], [3, 4, 5], [6, 7, 8]])
        c = gr2_parts.components(pos, tris)
        self.assertEqual(c[0], c[1])            # share the corner (1, 0, 0), stored twice
        self.assertNotEqual(c[0], c[2])
        self.assertEqual(list(c), [0, 0, 1])


class Cut(unittest.TestCase):
    def test_only_the_triangles_change(self):
        data = quad_model()
        keep = np.array([True, True, False, True])
        out = gr2_parts.cut_triangles(data, "part", keep)
        a, b = gr2_mesh.read(data)["meshes"][0], gr2_mesh.read(out)["meshes"][0]
        self.assertEqual(len(b["triangles"]), 3)
        self.assertTrue(np.array_equal(a["triangles"][keep], b["triangles"]))
        self.assertTrue(np.array_equal(a["file_positions"], b["file_positions"]))
        self.assertTrue(gr2.crc_ok(out))
        g = gr2.load(out).root().get("Meshes")[0].get("PrimaryTopology").get("Groups")
        self.assertEqual(struct.unpack_from("<3i", g.raw, 0), (0, 0, 3))

    def test_wrong_mask_or_mesh(self):
        data = quad_model()
        with self.assertRaises(ValueError):
            gr2_parts.cut_triangles(data, "part", [True])
        with self.assertRaises(KeyError):
            gr2_parts.cut_triangles(data, "nothing", [True] * 4)


class RigidModel(unittest.TestCase):
    def setUp(self):
        self.src = quad_model()
        part = gr2_parts.mesh_parts(self.src)[0]
        self.part = part
        sel = np.array([True, True, False, False])
        self.a = gc.sub_part(part, sel)
        self.b = gc.sub_part(part, ~sel)

    def bones(self):
        spin = np.eye(4)
        spin[:3, 3] = (2.5, 0.5, 0.0)
        return [("root", -1, np.eye(4)), ("bone_a", 0, gc.tr((0.5, 0.5, 0.0))), ("bone_b", 1, spin)]

    def write(self):
        parts = [dict(self.a, name="a", bone="bone_a"), dict(self.b, name="b", bone="bone_b")]
        return gr2_parts.rigid_model(self.src, "root", self.bones(), parts)

    def test_read_back_parts_bones_materials(self):
        data = self.write()
        self.assertTrue(gr2.crc_ok(data))
        read = gr2_mesh.read(data)
        self.assertEqual([m["name"] for m in read["meshes"]], ["a", "b"])
        self.assertEqual([m["bound_to"] for m in read["meshes"]], [["bone_a"], ["bone_b"]])
        self.assertTrue(np.allclose(read["meshes"][0]["file_positions"], self.a["positions"], atol=1e-6))
        self.assertEqual(len(read["meshes"][1]["triangles"]), 2)
        rig = Rig.of(gr2.load(data).root())
        rest = rig.by_name(rig.rest_worlds())
        self.assertTrue(np.allclose(rest["bone_b"][:3, 3], (2.5, 0.5, 0.0), atol=1e-6))
        self.assertTrue(read["textures"] and any("a.ddt" in (t or "") for t in read["textures"]))

    def test_a_turned_bone_turns_only_its_part(self):
        data = self.write()
        read = gr2_mesh.read(data)
        skel = read["skeletons"][0]
        rig = Rig.of(gr2.load(data).root())
        pose = rig.by_name(rig.rest_worlds())
        turn = gc.tr((2.5, 0.5, 0.0)) @ gc.rot4(gc.axis_matrix(gc.Z, 90.0)) @ gc.tr((-2.5, -0.5, 0.0))
        pose["bone_b"] = turn @ pose["bone_b"]
        exact = {n: pose[n.lower()] for n in rig.names}
        a, b = read["meshes"]
        pa = gr2_skin.deform(a["file_positions"], a["vertex_bones4"], a["vertex_weights4"], a["skin_names"], skel, exact)
        pb = gr2_skin.deform(b["file_positions"], b["vertex_bones4"], b["vertex_weights4"], b["skin_names"], skel, exact)
        self.assertTrue(np.allclose(pa, a["file_positions"], atol=1e-6))
        self.assertTrue(np.allclose(pb, gc.apply(turn, b["file_positions"]), atol=1e-5))


class InGameFixes(unittest.TestCase):
    """What the game needed (2026-11-23): a packed stream 16-byte aligned, bones added for the launch
    point, tangents on the gun's vertices, constant scales in a clip."""

    def test_a_packed_stream_is_written_16_byte_aligned(self):
        from aoe3game.gr2_types import Spec
        from aoe3game import gr2 as g2
        raw = packed_stream([(64, 64, 127)] * 4, (64, 64, 127))
        fd = Spec("FDVertex", [(g2.UINT8, "FD", None, 0)])
        from aoe3game.gr2_types import schema
        S = schema()
        root = gr2_write.W(S["VertexData"], Vertices=gr2_write.Flat(fd, raw, len(raw)), VertexAnnotationSets=[])
        data = gr2_write.serialize(root)
        at = data.find(struct.pack("<I", gr2_mesh.FD_MAGIC))
        self.assertEqual(at % 16, 0)
        self.assertTrue(gr2.crc_ok(data))
        self.assertEqual(gr2.load(data).root().get("Vertices").raw, raw)

    def test_bones_added_at_the_end(self):
        data = quad_model()
        local = gc.tr((0.1, 0.2, 0.3))
        out = gr2_parts.add_bones(data, [("bone_launchpoint", "part", local, local)])
        rig = Rig.of(gr2.load(out).root())
        self.assertEqual(rig.names[-1], "bone_launchpoint")
        self.assertTrue(np.allclose(rig.by_name(rig.rest_worlds())["bone_launchpoint"][:3, 3], (0.1, 0.2, 0.3)))
        self.assertTrue(np.array_equal(gr2_mesh.read(out)["meshes"][0]["triangles"],
                                       gr2_mesh.read(data)["meshes"][0]["triangles"]))
        with self.assertRaises(ValueError):
            gr2_parts.add_bones(out, [("bone_launchpoint", "part", local, local)])

    def test_tangents_are_written_and_read_back(self):
        src = quad_model()
        part = gc.sub_part(gr2_parts.mesh_parts(src)[0], np.array([True, True, False, False]))
        part["tangents"] = np.tile([1.0, 0.0, 0.0], (len(part["positions"]), 1))
        out = gr2_parts.rigid_model(src, "root", [("root", -1, np.eye(4)), ("bone_a", 0, np.eye(4))],
                                    [dict(part, name="a", bone="bone_a")])
        back = gr2_parts.mesh_parts(out)[0]
        self.assertTrue(np.allclose(back["tangents"], part["tangents"]))
        self.assertTrue(np.allclose(back["positions"], part["positions"]))

    def test_a_constant_scale_in_a_clip(self):
        from aoe3game.gr2_anim import animation_file, Curve
        t = np.array([0.0, 1.0])
        tracks = [("Root", t, np.zeros((2, 3)), np.tile([0, 0, 0, 1.0], (2, 1)))]
        data = animation_file("x", 1.0, "Root", tracks, scales={"root": [2, 0, 0, 0, 2, 0, 0, 0, 2]})
        tr = gr2.load(data).root().get("TrackGroups")[0].get("TransformTracks")[0]
        c = Curve.of(tr.get("ScaleShearCurve"))
        self.assertTrue(np.allclose(c.controls[0], [2, 0, 0, 0, 2, 0, 0, 0, 2]))
        plain = animation_file("x", 1.0, "Root", tracks)
        tr = gr2.load(plain).root().get("TrackGroups")[0].get("TransformTracks")[0]
        self.assertTrue(Curve.of(tr.get("ScaleShearCurve")).empty())


class SwivelCut(unittest.TestCase):
    def test_pieces_and_post(self):
        # a body at x >= 0, and two pieces at x < -0.2 above y 1.6: a vertical post and a bar on it
        pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0],
                        [-0.3, 1.7, 0], [-0.3, 2.4, 0], [-0.3, 2.4, 0.1],
                        [-0.3, 2.45, -0.3], [-0.3, 2.45, 0.7], [-0.3, 2.5, 0.2]], np.float64)
        tris = np.array([[0, 1, 2], [3, 4, 5], [6, 7, 8]])
        part = {"positions": pos, "triangles": tris, "vertex_bone": np.zeros(len(pos), np.int64),
                "skin_names": ["Chest"]}
        mask, pieces = gc.swivel_pieces(part, "Chest", -0.18, 1.6)
        self.assertEqual(list(mask), [False, True, True])
        posts = [p for p in pieces if p[2]]
        self.assertEqual(len(posts), 1)
        self.assertEqual(list(posts[0][1]), [1])
        top = gc.post_top(part, pieces)
        self.assertAlmostEqual(top[1], 2.4)
        self.assertAlmostEqual(top[0], -0.3)


class FakeSource:
    trunnion = np.array([0.05, 1.2, 0.1])
    barrel_at = np.array([0.05, 1.3, 0.4])
    crank_at = np.array([0.22, 1.25, -0.5])
    muzzle_at = np.array([0.05, 1.2, 1.25])
    handle = np.array([0.31, 1.03, -0.5])
    seat = 0.06
    breech_top = np.array([0.05, 1.43, -0.75])
    mag_top = np.array([0.0, 2.4, -0.3])
    mag_base = np.array([0.0, 1.5, -0.3])
    ammo_rest = gc.tr((0.0, 1.95, -0.31))
    parts = {}


class Design(unittest.TestCase):
    def setUp(self):
        r = gc.rot4(gc.axis_matrix(gc.Y, 90.0))[:3, :3] * 0.9
        self.bind = np.eye(4)
        self.bind[:3, :3] = r
        self.bind[:3, 3] = (0.0, 1.5, 0.4)
        self.post = np.array([-0.24, 2.39, 0.4])

    def test_scale_seen_in_game_and_mirror(self):
        g = gc.GunDesign(FakeSource(), self.bind, self.post, 0.55)
        self.assertAlmostEqual(g.bind_scale, 0.9)
        self.assertAlmostEqual(g.s, 0.55 * 0.9)
        self.assertTrue(np.allclose(g.at["cannon"], self.post + (0, g.s * 0.06, 0)))
        m = gc.GunDesign(FakeSource(), self.bind, self.post, 0.55, mirror=True)
        d, dm = g.handle - g.pivot, m.handle - m.pivot
        self.assertAlmostEqual(d[0], -dm[0])
        self.assertAlmostEqual(d[1], dm[1])
        # drawn through the mount at its bind, the gun is `scale` of its own size: 1 / bind scale
        seen = gc.point(self.bind @ g.S, g.handle) - gc.point(self.bind @ g.S, g.pivot)
        self.assertTrue(np.allclose(seen, d))

    def test_model_frames_and_spin(self):
        g = gc.GunDesign(FakeSource(), self.bind, self.post, 0.7)
        rest = g.frames({})
        spun = g.frames({"barrel": 123.0, "crank": -45.0})
        # the barrel turns about its own axis: its origin stays
        self.assertTrue(np.allclose(spun["barrel"][:3, 3], rest["barrel"][:3, 3]))
        self.assertFalse(np.allclose(spun["barrel"][:3, :3], rest["barrel"][:3, :3]))
        self.assertTrue(np.allclose(spun["barrel"][:3, :3] @ gc.Z, gc.Z))
        self.assertTrue(np.allclose(spun["crank"][:3, :3] @ gc.X, gc.X))
        # the gun model's space is the mount bone's: a design frame and back
        m = g.to_model(rest["crank"])
        back = self.bind @ m
        self.assertTrue(np.allclose(back[:3, 3], rest["crank"][:3, 3]))


class Flash(unittest.TestCase):
    """The stock gun's muzzle flash, attached on the gun's bone_launchpoint once a shot (not a Particles tag on the
    camel's clip, which burst the way the camel faced)."""

    def test_four_particles_a_shot_delayed_to_it(self):
        names = gc.flash_names("gun", 1.0)
        self.assertEqual(len(names), gc.SHOTS * len(gc.FLASH_FX))
        self.assertEqual(sorted({t for _n, _s, t in names}), gc.Unit.shots(1.0))
        self.assertEqual(len({n for n, _s, _t in names}), len(names))
        self.assertTrue(all(s.startswith("units\\artillery\\organ_gun\\organ_muzzle_") for _n, s, _t in names))

    def test_the_xml_attaches_each_on_the_guns_launch_bone(self):
        blocks, lines = gc.flash_xml("WoL\\x", "gun", 1.0)
        n = gc.SHOTS * len(gc.FLASH_FX)
        self.assertEqual(blocks.count("<attachment>"), n)
        self.assertEqual(lines.count('frombone="bone_launchpoint" tobone="bone_launchpoint" syncanims="0"'), n)
        self.assertIn("<file>WoL\\x\\flash_gun_0_flame.particle</file>", blocks)

    def test_no_particles_tag_on_the_camel(self):
        tags = gc._tags({"do": "fire"}, 1.0)
        self.assertNotIn("Particles", tags)
        self.assertEqual(tags.count('type="Attack"'), gc.SHOTS)

    def test_the_launch_bone_keeps_the_stock_axes(self):
        # the flash's particles leave along the bone's +z, down the barrels (the stock bone_muzzle's axes)
        g = gc.GunDesign(FakeSource(), np.eye(4), np.zeros(3), 0.55)
        for st in ({}, {"yaw": 40.0}):
            f = g.frames(st)
            self.assertTrue(np.allclose(f["muzzle"][:3, :3], f["cannon"][:3, :3]))


class Rhythm(unittest.TestCase):
    def test_whole_turns_so_shots_join(self):
        u = gc.Unit.__new__(gc.Unit)
        u.gun = gc.GunDesign(FakeSource(), np.eye(4), np.zeros(3), 0.55)
        a, b = u.fire_state(0.0, 1.0), u.fire_state(1.0, 1.0)
        self.assertAlmostEqual((b["barrel"] - a["barrel"]) % 360.0, 0.0)
        self.assertAlmostEqual((b["crank"] - a["crank"]) % 360.0, 0.0)
        self.assertAlmostEqual(abs(b["barrel"] / b["crank"]), gc.BARREL_TURNS / gc.CRANK_TURNS)
        self.assertEqual(len(gc.Unit.shots(1.0)), gc.SHOTS)
        self.assertEqual(a["recoil"], 0.0)

    def test_the_reload_starts_and_ends_seated(self):
        self.assertEqual(gc.RELOAD[0], (0.0, "rest"))
        self.assertEqual(gc.RELOAD[-1], (1.0, "rest"))
        u = gc.Unit.__new__(gc.Unit)
        u.variant = u.style = "A"
        u.gun = gc.GunDesign(FakeSource(), np.eye(4), np.zeros(3), 0.55)
        keys = u.magazine_keys(np.array([-0.5, 1.0, 0.0]))
        for share in (0.0, 1.0):
            m = u.magazine_frame(keys, share)
            self.assertTrue(np.allclose(m[:3, 3], u.gun.at["ammo"]))
            self.assertTrue(np.allclose(m[:3, :3], np.eye(3)))

    def test_the_climb_holds_the_camel_down(self):
        b = {c["name"]: c for c in gc.CLIPS["B"]}
        # he gets off while it settles: his leg goes over once its rump is down, and he is off before the clip ends
        self.assertGreater(b["deploy"]["off_at"], gc.Camel.LIE_LENGTH / 2.0)
        self.assertLess(b["deploy"]["off_at"], gc.Camel.LIE_LENGTH)
        self.assertGreater(b["deploy"]["length"], gc.Camel.LIE_LENGTH + 1.0)
        self.assertGreater(b["undeploy"].get("hold_before", 0.0), 1.0)    # gets on before it rises
        for variant in ("A", "B"):
            names = {c["name"] for c in gc.CLIPS[variant]}
            self.assertTrue({"walk", "jog", "run"} <= names, variant)
            moving = [c for c in gc.CLIPS[variant] if c["name"] in ("walk", "jog", "run")]
            self.assertTrue(all(c.get("gait") and not c.get("rider") for c in moving), variant)
            run = next(c for c in moving if c["name"] == "run")
            self.assertTrue(run.get("reins_only"), variant)          # the gallop moves the gun against him

    def test_every_clip_names_its_length(self):
        for variant, clips in gc.CLIPS.items():
            self.assertEqual(len(clips), len({c["name"] for c in clips}), variant)
            names = [c["anim"] for c in clips if not c["anim"].endswith("bored")]     # the game picks among the bored ones
            self.assertEqual(len(names), len(set(names)), variant)
            for c in clips:
                self.assertTrue(("camel" in c) or ("borrow" in c) or ("still" in c and "length" in c), c)


class LyingDown(unittest.TestCase):
    """The camel's own way down and up, its fall and its rider's gestures (2026-12-24)."""

    def test_down_starts_standing_and_ends_lying_and_up_the_other_way(self):
        ch = gc.Camel._channel
        for table, first, last in ((gc.Camel.LIE, 0.0, 1.0), (gc.Camel.RISE, 1.0, 0.0)):
            length = gc.Camel.LIE_LENGTH if table is gc.Camel.LIE else gc.Camel.RISE_LENGTH
            for name, keys in table.items():
                times = [t for t, _v in keys]
                self.assertEqual(times, sorted(times), name)
                self.assertLessEqual(times[-1], length, name)
                if name in ("look", "bump"):            # there and back
                    self.assertEqual((ch(keys, 0.0), ch(keys, length)), (0.0, 0.0), name)
                else:
                    self.assertEqual((ch(keys, 0.0), ch(keys, length)), (first, last), name)

    def test_the_front_kneels_before_the_rump_goes_down(self):
        lie = gc.Camel.LIE
        self.assertLess(lie["kneel"][-1][0], lie["hl"][0][0])

    def test_a_gesture_starts_and_ends_at_rest(self):
        self.assertEqual(set(gc.ACT_KEYS), set(gc.ACT_BODY))
        for name, keys in gc.ACT_KEYS.items():
            self.assertEqual((keys[0], keys[-1]), ((0.0, "rest"), (1.0, "rest")), name)
        for name, keys in gc.ACT_BODY.items():
            for k in (keys[0], keys[-1]):
                self.assertEqual(tuple(k[1:]), (0, 0, 0, 0), name)

    def test_an_act_of_the_lying_camel_starts_and_ends_at_rest(self):
        for name, act in gc.LIFE.items():
            for part in ("neck", "head", "tail"):
                keys = act[part]
                times = [k[0] for k in keys]
                self.assertEqual(times, sorted(times), (name, part))
                self.assertEqual((times[0], times[-1]), (0.0, act["length"]), (name, part))
                self.assertFalse(any(keys[0][1:]) or any(keys[-1][1:]), (name, part))
            for when, count in act["chew"]:
                self.assertLess(when + 0.42 * count, act["length"], name)
            for when, seconds, _deg in act.get("shake", ()):
                self.assertLess(when + seconds, act["length"], name)
            self.assertEqual(round(act["length"] * 30, 2) % 1, 0.0, name)       # whole frames

    def test_the_bored_clips_keep_the_gun_at_its_rest(self):
        """turretArc brings the gun home in a clip whose name holds "deploy"; each needs an act of the camel's."""
        bored = [c for c in gc.CLIPS["B"] if c["anim"] == "Bombard_bored"]
        self.assertEqual(len(bored), 3)
        for c in bored:
            self.assertIn("deploy", c["name"])
            self.assertEqual(c["length"], gc.LIFE[c["life"]]["length"])

    def test_the_gunner_looks_at_his_camel_and_back(self):
        self.assertEqual(gc.watching(1.0, None), 0.0)
        self.assertEqual([gc.watching(t, (1.0, 3.0)) for t in (0.0, 1.0, 2.0, 3.0, 3.5)], [0.0, 0.0, 1.0, 1.0, 0.0])
        ahead, left = np.array([0.0, 0.0, 1.0]), np.array([1.0, 0.0, 0.0])
        np.testing.assert_allclose(gc.unit(gc.turned_to(ahead, left, 0.5)), (math.sqrt(0.5), 0.0, math.sqrt(0.5)), atol=1e-9)

    def test_the_tail_hangs_whatever_the_clip_does_with_its_bone(self):
        """The gallop lifts a horse's tail 80 degrees; this one is a stiff board and may swing a third of that."""
        class Rig:
            names = ["HS Bone Pelvis", gc.TAIL]

            def rest_worlds(self):
                return [np.eye(4), gc.tr((0.0, 0.0, -0.5))]
        cam = gc.Camel.__new__(gc.Camel)
        cam.rig = Rig()
        hips = gc.tr((0.0, 1.0, 0.0))
        for lifted in (0.0, 20.0, 80.0, 100.0):
            tail = hips @ gc.tr((0.0, 0.1, -0.5))
            tail[:3, :3] = gc.axis_matrix(np.array([1.0, 0.0, 0.0]), lifted)
            P = cam.hung_tail({"hs bone pelvis": hips, gc.TAIL: tail})
            shown = math.degrees(math.acos(min(1.0, float(P[gc.TAIL][1, 1]))))
            self.assertAlmostEqual(shown, lifted / (1.0 + lifted / gc.Camel.TAIL_SOFT), places=4)
            np.testing.assert_allclose(P[gc.TAIL][:3, 3], (0.0, 1.0, -0.5), atol=1e-9)     # its root stays on the rump

    def test_a_frame_is_mixed_the_short_way(self):
        A, B = np.eye(4), np.eye(4)
        B[:3, :3] = gc.axis_matrix(np.array([0.0, 1.0, 0.0]), 90.0)
        B[:3, 3] = (2.0, 0.0, 0.0)
        M = gc.frame_mix(A, B, 0.5)
        np.testing.assert_allclose(M[:3, 3], (1.0, 0.0, 0.0), atol=1e-9)
        np.testing.assert_allclose(M[:3, :3], gc.axis_matrix(np.array([0.0, 1.0, 0.0]), 45.0), atol=1e-6)


class Refusals(unittest.TestCase):
    def test_steam_is_refused(self):
        code = gc.main(["--game", "C:\\nowhere", "--out",
                        "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Age Of Empires 3\\x"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
