# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/swap_rigid_part.py on models made here: a mesh on one bone takes another mesh's vertices and
triangles and keeps its name, bone and material; the rest of the model stays; a skinned layout gets
one bone at full weight; a part without tangents gets them; what cannot be replaced is refused.

    venv\\Scripts\\python -I tests\\test_swap_rigid_part.py
"""
import io
import os
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import swap_rigid_part as sw  # noqa: E402
from aoe3game import gr2, gr2_parts, gr2_write  # noqa: E402
from aoe3game.gr2_types import Spec  # noqa: E402


def box(lo, hi):
    """A box with outward faces (counter-clockwise from outside), a normal per face."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    faces = [((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (-1, 0, 0)),
             ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), (1, 0, 0)),
             ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (0, -1, 0)),
             ((x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (0, 1, 0)),
             ((x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (0, 0, -1)),
             ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), (0, 0, 1))]
    pos, nrm, uvs, tris = [], [], [], []
    for *corners, n in faces:
        k = len(pos)
        pos += corners
        nrm += [n] * 4
        uvs += [(0, 0), (1, 0), (1, 1), (0, 1)]
        tris += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return np.array(pos, float), np.array(nrm, float), np.array(uvs, float), np.array(tris)


def pyramid(base=0.5, height=1.0, tangent=False):
    """A four-sided pyramid on y = 0, a normal per face."""
    b = base
    foot = [(-b, 0, -b), (b, 0, -b), (b, 0, b), (-b, 0, b)]
    pos, nrm, uvs, tris = [], [], [], []
    for i in range(4):
        a, c, top = np.array(foot[i]), np.array(foot[(i + 1) % 4]), np.array((0, height, 0))
        n = np.cross(top - a, c - a)
        k = len(pos)
        pos += [a, top, c]
        nrm += [n / np.linalg.norm(n)] * 3
        uvs += [(0, 1), (0.5, 0), (1, 1)]
        tris.append((k, k + 1, k + 2))
    k = len(pos)
    pos += [np.array(p) for p in foot]
    nrm += [(0, -1, 0)] * 4
    uvs += [(0, 0), (1, 0), (1, 1), (0, 1)]
    tris += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return np.array(pos, float), np.array(nrm, float), np.array(uvs, float), np.array(tris)


def source():
    return gr2_write.static_model("src", [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 0, 1)] * 3,
                                  [(0, 0), (1, 0), (0, 1)], [(0, 1, 2)], texture="t\\a.ddt", bump="t\\a_b.ddt")


def unit():
    """A body on the root and a hat on its own bone, two units up."""
    src = source()
    mat = gr2_parts.mesh_parts(src)[0]["materials"][0]
    head = np.eye(4)
    head[1, 3] = 2.0
    parts = []
    for name, bone, (lo, hi) in (("body", "root", ((-1, 0, -1), (1, 2, 1))), ("hat", "head", ((-0.5, 2, -0.5), (0.5, 2.4, 0.5)))):
        p, n, u, t = box(lo, hi)
        parts.append({"name": name, "bone": bone, "positions": p, "normals": n, "tangents": np.tile((1.0, 0, 0), (len(p), 1)),
                      "uvs": u, "triangles": t, "materials": [mat] * len(t)})
    return gr2_parts.rigid_model(src, "root", [("root", -1, np.eye(4)), ("head", 0, head)], parts)


def part_file(tangent=False, flip=False):
    src = source()
    mat = gr2_parts.mesh_parts(src)[0]["materials"][0]
    p, n, u, t = pyramid()
    if flip:
        t = t[:, ::-1]
    part = {"name": "cone", "bone": "b", "positions": p, "normals": n, "uvs": u, "triangles": t, "materials": [mat] * len(t)}
    if tangent:
        part["tangents"] = np.tile((0.0, 0, 1), (len(p), 1))
    return gr2_parts.rigid_model(src, "b", [("b", -1, np.eye(4))], [part])


def by_name(data):
    return {p["name"]: p for p in gr2_parts.mesh_parts(data)}


class Swap(unittest.TestCase):
    def test_the_mesh_takes_the_part_and_the_rest_stays(self):
        model = unit()
        part = sw.read_part(part_file(), move=(0, 2, 0))
        out, rep = sw.swap(model, "hat", part)
        before, after = by_name(model), by_name(out)
        self.assertEqual(rep["was"], (24, 12))
        self.assertEqual(rep["now"], (16, 6))
        self.assertEqual(rep["bone"], "head")
        self.assertEqual(list(after), ["body", "hat"])
        self.assertEqual(after["hat"]["skin_names"], ["head"])
        self.assertEqual(len(after["hat"]["triangles"]), 6)
        np.testing.assert_allclose(after["hat"]["positions"], pyramid()[0] + (0, 2, 0), atol=1e-6)
        np.testing.assert_allclose(after["hat"]["normals"], pyramid()[1], atol=1e-6)        # his shading is kept
        np.testing.assert_array_equal(after["body"]["positions"], before["body"]["positions"])
        np.testing.assert_array_equal(after["body"]["triangles"], before["body"]["triangles"])
        self.assertEqual(after["hat"]["materials"][0].get("Name"), before["hat"]["materials"][0].get("Name"))
        bind = after["hat"]["mesh"].get("BoneBindings")[0]
        np.testing.assert_allclose(bind.get("OBBMin"), (-0.5, 0, -0.5), atol=1e-6)         # in the bone's own space
        np.testing.assert_allclose(bind.get("OBBMax"), (0.5, 1, 0.5), atol=1e-6)

    def test_scale_then_move(self):
        part = sw.read_part(part_file(), scale=0.01, move=(1, 2, 3))
        np.testing.assert_allclose(part["positions"], pyramid()[0] * 0.01 + (1, 2, 3), atol=1e-7)

    def test_tangents_are_made_when_the_part_has_none(self):
        out, _ = sw.swap(unit(), "hat", sw.read_part(part_file()))
        hat = by_name(out)["hat"]
        t, n = hat["tangents"], hat["normals"]
        np.testing.assert_allclose(np.linalg.norm(t, axis=1), 1.0, atol=1e-5)
        np.testing.assert_allclose((t * n).sum(1), 0.0, atol=1e-5)
        np.testing.assert_allclose(t[12:], np.tile((1.0, 0, 0), (4, 1)), atol=1e-5)        # the base: U runs along x
        kept, _ = sw.swap(unit(), "hat", sw.read_part(part_file(tangent=True)))
        np.testing.assert_allclose(by_name(kept)["hat"]["tangents"], np.tile((0.0, 0, 1), (16, 1)), atol=1e-6)

    def test_a_skinned_layout_gets_one_bone_at_full_weight(self):
        spec = Spec("V", [(gr2.REAL32, "Position", None, 3), (gr2.NORMAL_UINT8, "BoneWeights", None, 4),
                          (gr2.UINT8, "BoneIndices", None, 4), (gr2.REAL32, "Normal", None, 3),
                          (gr2.REAL32, "Tangent", None, 3), (gr2.REAL32, "TextureCoordinates0", None, 2)])
        raw = sw.pack_vertices(spec, [(1, 2, 3)], [(0, 1, 0)], [(1, 0, 0)], [(0.25, 0.75)])
        self.assertEqual(len(raw), 52)
        self.assertEqual(struct.unpack_from("<3f", raw, 0), (1.0, 2.0, 3.0))
        self.assertEqual(raw[12:20], bytes((255, 0, 0, 0, 0, 0, 0, 0)))
        self.assertEqual(struct.unpack_from("<8f", raw, 20), (0.0, 1.0, 0.0, 1.0, 0.0, 0.0, 0.25, 0.75))
        odd = Spec("V", [(gr2.REAL32, "Position", None, 3), (gr2.REAL32, "DiffuseColor0", None, 3)])
        with self.assertRaises(sw.Refused):
            sw.pack_vertices(odd, [(0, 0, 0)], [(0, 1, 0)], [(1, 0, 0)], [(0, 0)])

    def test_refusals(self):
        model = unit()
        with self.assertRaises(sw.Refused) as e:
            sw.swap(model, "cap", sw.read_part(part_file()))
        self.assertIn("body, hat", str(e.exception))
        with self.assertRaises(sw.Refused) as e:
            sw.swap(model, "hat", sw.read_part(part_file(flip=True)))
        self.assertIn("face", str(e.exception))
        with self.assertRaises(sw.Refused):
            sw.read_part(part_file(), name="none")

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, p, o = (os.path.join(tmp, n) for n in ("unit.gr2", "part.gr2", "out.gr2"))
            with open(m, "wb") as f:
                f.write(unit())
            with open(p, "wb") as f:
                f.write(part_file())
            buf, err = io.StringIO(), io.StringIO()
            with redirect_stdout(buf), redirect_stderr(err):
                rc = sw.main(["--model", m, "--mesh", "hat", "--part", p, "--out", o, "--move", "0", "2", "0"])
                bad = sw.main(["--model", m, "--mesh", "nope", "--part", p, "--out", o])
            self.assertEqual(rc, 0, err.getvalue())
            self.assertIn("24 vertices, 12 triangles -> 16 vertices, 6 triangles", buf.getvalue())
            self.assertEqual(bad, 2)
            self.assertIn("no mesh 'nope'", err.getvalue())
            with open(o, "rb") as f:
                self.assertEqual(len(by_name(f.read())["hat"]["triangles"]), 6)
            with open(m, "rb") as f:
                self.assertEqual(f.read(), unit())                                          # the input is not touched


if __name__ == "__main__":
    unittest.main()
