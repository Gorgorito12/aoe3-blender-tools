# SPDX-License-Identifier: GPL-3.0-or-later
"""The skin and skeleton check (aoe3game/skin_check.py, tools/check_skin.py) on synthetic models:
each rule on a sound model and a broken one, the packed stream, and what is never called ok. No
file of the game or of a mod is used. Plain Python with numpy.

    venv\\Scripts\\python -I tests\\test_skin_check.py
"""
import io
import json
import os
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import check_skin  # noqa: E402
from aoe3game import gr2_mesh, gr2_write  # noqa: E402
from aoe3game import skin_check as sc  # noqa: E402

# a biped's spine and arms, names as 3ds Max's Biped writes them: (name, parent, offset from it)
BONES = [("Bip01", None, (0, 0, 0)), ("Bip01 Pelvis", "Bip01", (0, 1.0, 0.0001)),
         ("Bip01 Spine", "Bip01 Pelvis", (0, 0.1, 0)), ("Bip01 Spine1", "Bip01 Spine", (0, 0.3, 0)),
         ("Bip01 Neck", "Bip01 Spine1", (0, 0.3, 0)), ("Bip01 Head", "Bip01 Neck", (0, 0.1, 0)),
         ("Bip01 L UpperArm", "Bip01 Spine1", (-0.2, 0.25, 0)), ("Bip01 L Forearm", "Bip01 L UpperArm", (0, -0.3, 0)),
         ("Bip01 L Hand", "Bip01 L Forearm", (0, -0.25, 0)), ("Bip01 Prop1", "Bip01 L Hand", (0, 0, 0))]


def skeleton(bones=BONES, scale=None):
    names = [b[0] for b in bones]
    out, world = [], []
    for name, parent, off in bones:
        p = names.index(parent) if parent else -1
        at = (np.array(world[p]) if p >= 0 else np.zeros(3)) + off
        world.append(at)
        flags, ss = 1, [1, 0, 0, 0, 1, 0, 0, 0, 1]
        if scale and name in scale:
            flags, ss = 5, [scale[name], 0, 0, 0, scale[name], 0, 0, 0, scale[name]]
        inv = np.eye(4)
        inv[3, :3] = -at
        out.append({"Name": name, "ParentIndex": p,
                    "Transform": {"flags": flags, "position": list(off), "orientation": [0, 0, 0, 1],
                                  "scale_shear": ss},
                    "InverseWorldTransform": list(inv.ravel())})
    return {"Name": "skeleton", "Bones": out}


def mesh(weights, name="body", width=4):
    """A mesh of one triangle per three vertices, its weights as stored (bytes)."""
    verts = [{"Position": (float(i), 0.0, 0.0), "BoneWeights": tuple(w) + (0,) * (width - len(w)),
              "BoneIndices": tuple(range(width))} for i, w in enumerate(weights)]
    n = len(verts) - len(verts) % 3
    return {"Name": name, "PrimaryVertexData": {"Vertices": verts},
            "PrimaryTopology": {"Indices": [{"Int32": i} for i in range(n)]},
            "BoneBindings": [{"BoneName": b[0]} for b in BONES[:width]]}


def rules(found):
    return {f["rule"]: f for f in found}


class Weights(unittest.TestCase):
    def check(self, weights, **kw):
        return rules(sc.check_root({"Meshes": [mesh(weights, **kw)], "Skeletons": [skeleton()]}, (2, 22, 30)))

    def test_a_sound_skin_passes(self):
        r = self.check([(255,), (200, 55), (100, 100, 55), (64, 64, 64, 63), (255,), (128, 127)])
        for rule in ("unweighted", "influences", "weight_sum"):
            self.assertEqual(r[rule]["status"], sc.OK, r[rule])

    def test_a_vertex_with_no_weight(self):
        r = self.check([(255,), (0,), (255,)])
        self.assertEqual((r["unweighted"]["status"], r["unweighted"]["level"], r["unweighted"]["count"]),
                         (sc.FOUND, sc.ERROR, 1))

    def test_five_influences(self):
        r = self.check([(51, 51, 51, 51, 51), (255,), (255,)], width=5)
        self.assertEqual((r["influences"]["status"], r["influences"]["level"]), (sc.FOUND, sc.ERROR))
        self.assertIn("5 a vertex", r["influences"]["message"])

    def test_weights_that_do_not_add_up(self):
        r = self.check([(200, 50), (255,), (255,)])
        self.assertEqual((r["weight_sum"]["status"], r["weight_sum"]["level"]), (sc.FOUND, sc.WARNING))
        self.assertIn("worst 250", r["weight_sum"]["message"])

    def test_unused_vertices_are_not_judged(self):
        r = self.check([(255,), (255,), (255,), (0,)])          # the fourth is in no triangle
        self.assertEqual(r["unweighted"]["status"], sc.OK)

    def test_a_rigid_mesh_is_bound_whole(self):
        m = mesh([(255,)] * 3)
        for v in m["PrimaryVertexData"]["Vertices"]:
            del v["BoneWeights"], v["BoneIndices"]
        r = rules(sc.check_root({"Meshes": [m], "Skeletons": [skeleton()]}))
        self.assertEqual(r["unweighted"]["status"], sc.OK)
        self.assertIn("bound whole", r["unweighted"]["message"])


class Packed(unittest.TestCase):
    """The packed stream (gr2_mesh.packed_skin): rigid blocks, then skinned vertices with two byte
    weights; one the reader does not know is never called ok."""

    class Blob:
        def __init__(self, raw):
            self.raw = raw
            self.type = type("T", (), {"members": [type("M", (), {"name": "FD"})()]})()

    def stream(self, skinned_weights):
        groups = [(1, 0, 0)]                                  # one block of four rigid vertices, bone 0
        rigid, skinned = 4, len(skinned_weights)
        table = struct.pack("<HHI", *groups[0])
        blocks = bytes(gr2_mesh.FD_BLOCK)
        sk = b"".join(struct.pack("<3f", 0, 0, 0) + bytes(w) + bytes((0, 1)) + bytes(8) + struct.pack("<2f", 0, 0)
                      for w in skinned_weights)
        body = table + blocks + sk
        head = struct.pack("<12I", gr2_mesh.FD_MAGIC, gr2_mesh.FD_HEADER + len(body) - 12, 0, rigid + skinned, 1,
                           len(table), 1, len(blocks), skinned, len(sk), rigid, 2) + bytes(gr2_mesh.FD_HEADER - 48)
        return head + body

    def check(self, raw, count):
        m = {"Name": "packed", "PrimaryVertexData": {"Vertices": self.Blob(raw)},
             "PrimaryTopology": {"Indices": [{"Int32": i} for i in range(count)]}}
        return rules(sc.check_root({"Meshes": [m], "Skeletons": [skeleton()]}))

    def test_sound_and_broken_packed_weights(self):
        r = self.check(self.stream([(200, 55), (255, 0)]), 6)
        self.assertEqual(r["weight_sum"]["status"], sc.OK, r["weight_sum"])
        self.assertEqual(r["unweighted"]["status"], sc.OK)
        r = self.check(self.stream([(200, 50), (0, 0)]), 6)
        self.assertEqual(r["weight_sum"]["status"], sc.FOUND)
        self.assertEqual(r["unweighted"]["count"], 1)
        self.assertIn("packed", r["unweighted"]["message"])

    def test_an_unknown_layout_is_not_checked(self):
        raw = bytearray(self.stream([(255, 0), (255, 0)]))
        raw[24:28] = struct.pack("<I", 2)                     # blocks that do not add up
        r = self.check(bytes(raw), 6)
        for rule in ("unweighted", "influences", "weight_sum"):
            self.assertEqual(r[rule]["status"], sc.NOT_CHECKED, r[rule])
            self.assertIn("does not know", r[rule]["message"])


class Skeleton(unittest.TestCase):
    def test_one_root_and_two(self):
        r = rules(sc.check_skeleton({"Skeletons": [skeleton()]}))
        self.assertEqual(r["roots"]["status"], sc.OK)
        self.assertIn("Bip01", r["roots"]["message"])
        two = BONES + [("Bip01 Footsteps", None, (0, 0, 0))]
        r = rules(sc.check_skeleton({"Skeletons": [skeleton(two)]}))
        self.assertEqual((r["roots"]["status"], r["roots"]["level"]), (sc.FOUND, sc.WARNING))
        self.assertIn("2 roots", r["roots"]["message"])

    def test_the_bone_budget(self):
        r = rules(sc.check_skeleton({"Skeletons": [skeleton()]}, (2, 22, 30)))
        self.assertEqual(r["bone_budget"]["status"], sc.OK)            # 10 bones
        many = BONES + [(f"Bip01 Extra{i}", "Bip01 Head", (0, 0.01 * (i + 1), 0)) for i in range(25)]
        r = rules(sc.check_skeleton({"Skeletons": [skeleton(many)]}, (2, 22, 30)))
        self.assertEqual((r["bone_budget"]["status"], r["bone_budget"]["level"]), (sc.FOUND, sc.INFO))   # 35
        many += [(f"Bip01 More{i}", "Bip01 Head", (0, -0.01 * (i + 1), 0)) for i in range(60)]
        r = rules(sc.check_skeleton({"Skeletons": [skeleton(many)]}, (2, 22, 30)))
        self.assertEqual((r["bone_budget"]["status"], r["bone_budget"]["level"]), (sc.FOUND, sc.WARNING))  # 95 > 72
        r = rules(sc.check_skeleton({"Skeletons": [skeleton()]}, None))
        self.assertEqual(r["bone_budget"]["status"], sc.NOT_CHECKED)

    def test_zero_length_bones(self):
        r = rules(sc.check_skeleton({"Skeletons": [skeleton()]}))
        self.assertEqual(r["zero_length"]["status"], sc.OK, r["zero_length"])   # a prop bone on the hand is fine
        r = rules(sc.check_skeleton({"Skeletons": [skeleton(scale={"Bip01 L Forearm": 0.0})]}))
        self.assertEqual((r["zero_length"]["status"], r["zero_length"]["level"]), (sc.FOUND, sc.WARNING))
        self.assertIn("Bip01 L Forearm", r["zero_length"]["message"])

    def test_no_skeleton_and_compressed_are_not_checked(self):
        r = rules(sc.check_root({"Meshes": [mesh([(255,)] * 3)]}))
        self.assertEqual(r["roots"]["status"], sc.NOT_CHECKED)
        data = bytearray(gr2_write.static_model("box", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 0, 1)] * 3,
                                                [(0, 0), (1, 0), (0, 1)], [(0, 1, 2)], texture="t", bump="b"))
        self.assertTrue(all(f["status"] == sc.OK or f["status"] == sc.NOT_CHECKED for f in sc.check_bytes(bytes(data))))


class CommandLine(unittest.TestCase):
    def test_a_model_and_a_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "box.gr2")
            with open(path, "wb") as f:
                f.write(gr2_write.static_model("box", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 0, 1)] * 3,
                                               [(0, 0), (1, 0), (0, 1)], [(0, 1, 2)], texture="t", bump="b",
                                               bones=[("bone_attach", (0.5, 0.5, 1.0))]))
            out, js = io.StringIO(), os.path.join(tmp, "r.json")
            with redirect_stdout(out):
                code = check_skin.main([tmp, "--kind", "buildings", "--json", js])
            self.assertEqual(code, 0, out.getvalue())
            self.assertIn("1 model(s)", out.getvalue())
            with open(js, encoding="utf-8") as f:
                rep = json.load(f)
            self.assertEqual(len(rep["files"]), 1)
            self.assertEqual({f["rule"] for f in rep["files"][0]["findings"]}, set(sc.RULES))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(check_skin.main([os.path.join(tmp, "missing.gr2")]), 2)


if __name__ == "__main__":
    unittest.main()
