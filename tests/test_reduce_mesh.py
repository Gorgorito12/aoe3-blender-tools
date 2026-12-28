# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/reduce_mesh.py on models made here: a flat grid loses its inner triangles and keeps its outline, a box
keeps its shape, a texture seam holds, a bend seen only in another pose is kept, and the file's vertices stay.

    venv\\Scripts\\python -I tests\\test_reduce_mesh.py
"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import reduce_mesh as rm  # noqa: E402
from aoe3game import gr2_parts, gr2_write  # noqa: E402


def grid(n, seam=False):
    """An n x n flat grid of 1 m squares on y = 0; with a seam, two vertices along its middle line."""
    pos, uvs, tris, index = [], [], [], {}

    def vertex(x, z, side):
        key = (x, z, side if seam and x == n // 2 else 0)
        if key not in index:
            index[key] = len(pos)
            pos.append((float(x), 0.0, float(z)))
            uvs.append((x / n + (0.5 if key[2] else 0.0), z / n))
        return index[key]

    for x in range(n):
        for z in range(n):
            s = int(x >= n // 2)
            a, b, c, d = vertex(x, z, s), vertex(x, z + 1, s), vertex(x + 1, z + 1, s), vertex(x + 1, z, s)
            tris += [(a, b, c), (a, c, d)]
    return np.array(pos), np.array(uvs), np.array(tris)


def area(pos, tris):
    t = pos[tris]
    return np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2


class Reduce(unittest.TestCase):
    def test_a_flat_grid_keeps_its_outline(self):
        pos, _uv, tris = grid(6)
        new, src = rm.reduce_triangles(pos, tris, 2)
        self.assertLess(len(new), 12)
        self.assertEqual(len(new), len(src))
        self.assertAlmostEqual(area(pos, new), 36.0, places=6)
        n = np.cross(pos[new][:, 1] - pos[new][:, 0], pos[new][:, 2] - pos[new][:, 0])
        self.assertTrue((n[:, 1] > 0).all(), "a triangle turned over")

    def test_a_seam_keeps_its_two_sides(self):
        pos, uv, tris = grid(6, seam=True)
        new, _src = rm.reduce_triangles(pos, tris, 4)           # two a side
        self.assertLess(len(new), len(tris))
        self.assertAlmostEqual(area(pos, new), 36.0, places=6)
        for t in new:                                # no triangle takes vertices of both sides
            left = pos[t][:, 0].mean() < 3
            for v in t:
                if pos[v][0] == 3:
                    self.assertAlmostEqual(uv[v][0], 0.5 if left else 1.0)

    def test_a_bend_in_another_pose_is_kept(self):
        pos, _uv, tris = grid(4)
        bent = pos.copy()
        bent[:, 1] = np.maximum(pos[:, 0] - 2, 0)     # folded along x = 2
        new, _src = rm.reduce_triangles(pos, tris, 4, poses=[bent])
        self.assertAlmostEqual(area(bent, new), area(bent, tris), places=6)
        self.assertTrue((pos[np.unique(new)][:, 0] == 2).any())

    def test_a_model(self):
        pos, uv, tris = grid(6)
        data = gr2_write.static_model("m", pos.tolist(), [(0, 1, 0)] * len(pos), uv.tolist(), tris.tolist(),
                                      texture="t\\a.ddt", bump="t\\a_b.ddt")
        name = gr2_parts.mesh_parts(data)[0]["name"]
        with tempfile.TemporaryDirectory() as d:
            a, b = os.path.join(d, "a.gr2"), os.path.join(d, "b.gr2")
            with open(a, "wb") as f:
                f.write(data)
            said = io.StringIO()
            with redirect_stdout(said):
                self.assertEqual(rm.main(["--model", a, "--mesh", name, "--triangles", "20", "--out", b]), 0)
            self.assertIn("72 -> ", said.getvalue())
            with open(b, "rb") as f:
                part = gr2_parts.mesh_parts(f.read())[0]
            self.assertLessEqual(len(part["triangles"]), 20)
            self.assertEqual(len(part["tri_material"]), len(part["triangles"]))
            old = gr2_parts.mesh_parts(data)[0]
            np.testing.assert_array_equal(part["positions"], old["positions"])
            np.testing.assert_array_equal(part["uvs"], old["uvs"])
            self.assertAlmostEqual(area(part["positions"], part["triangles"]) / area(old["positions"], old["triangles"]), 1.0,
                                   places=4)
            with redirect_stderr(io.StringIO()):
                self.assertEqual(rm.main(["--model", a, "--mesh", "none", "--triangles", "9", "--out", b]), 1)
                for bad in (a, os.path.join(d, "steamapps", "x.gr2")):
                    with self.assertRaises(SystemExit):
                        rm.main(["--model", a, "--mesh", name, "--triangles", "9", "--out", bad])


if __name__ == "__main__":
    unittest.main(verbosity=1)
