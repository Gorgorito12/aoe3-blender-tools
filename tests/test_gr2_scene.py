# SPDX-License-Identifier: GPL-3.0-or-later
"""aoe3game/gr2_scene.py (plain Python, no game files): a model of several materials written and read back,
the format's signed 16-bit indices, and the split of a scene into models the game can keep in memory.

    python -I tests\\test_gr2_scene.py
"""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
from aoe3game import gr2_mesh, gr2_scene as gs  # noqa: E402


def sheet(n, texture, x=0.0):
    """A flat grid of n x n squares, one metre each, looking up."""
    g = np.arange(n + 1.0)
    X, Y = np.meshgrid(g, g, indexing="ij")
    P = np.stack([X.ravel() + x, Y.ravel(), np.zeros(X.size)], axis=1)
    i = (np.arange(n)[:, None] * (n + 1) + np.arange(n)).ravel()
    T = np.concatenate([np.stack([i, i + n + 1, i + n + 2], 1), np.stack([i, i + n + 2, i + 1], 1)])
    return {"texture": texture, "positions": P, "normals": np.tile([0.0, 0.0, 1.0], (len(P), 1)),
            "uvs": P[:, :2] / n, "triangles": T, "light": np.linspace(0, 1, len(P))}


def area(meshes):
    out = 0.0
    for m in meshes:
        P, T = np.asarray(m["positions"]), np.asarray(m["triangles"])
        out += np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1).sum() / 2
    return out


class Scene(unittest.TestCase):
    def test_written_and_read_back(self):
        a, b = sheet(3, "D:\\art\\one.tga"), sheet(2, "D:\\art\\two.tga", 10)
        got = gr2_mesh.read(gs.static_scene("piece", [a, b], bones=[("bone_prop", (1, 2, 3), None)]))
        self.assertEqual([len(m["triangles"]) for m in got["meshes"]], [18 + 8])
        self.assertAlmostEqual(area(got["meshes"]), 9 + 4, places=3)
        self.assertIn("bone_prop", str(got["bones"]))
        m = got["meshes"][0]
        P = np.asarray(m["positions"])
        self.assertLess(np.abs(P[:, 2]).max(), 1e-5)
        self.assertGreater(np.asarray(m["normals"])[:, 2].min(), 0.999)
        T = np.asarray(m["triangles"])                                  # still looking up
        self.assertGreater(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])[:, 2].min(), 0)

    def test_indices_are_signed(self):
        """182 x 182 vertices pass 32,767: two meshes, no index read as negative, nothing lost."""
        with self.assertRaises(ValueError):
            gs.split([sheet(181, None)])
        parts = [sheet(120, None), sheet(130, None, 200)]               # 14,641 and 17,161 vertices
        got = gr2_mesh.read(gs.static_scene("big", parts + [sheet(60, None, 400)]))
        self.assertEqual(len(got["meshes"]), 2)
        self.assertAlmostEqual(area(got["meshes"]), 120 ** 2 + 130 ** 2 + 60 ** 2, delta=1)

    def test_a_sliver_has_a_normal(self):
        p = sheet(1, None)
        p["normals"] = np.zeros_like(p["normals"])
        got = gr2_mesh.read(gs.static_scene("sliver", [p]))
        self.assertTrue(np.isfinite(np.asarray(got["meshes"][0]["normals"])).all())


class Drawers(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(gs.drawer(10922), 524288)
        self.assertIsNone(gs.drawer(10923))
        self.assertEqual(gs.drawer(5461), 262144)
        self.assertEqual(gs.drawer(5462), 524288)
        self.assertEqual(gs.drawers([8000] * 10 + [100]), [(8192, 1, 320), (524288, 10, 8)])

    def test_spread_keeps_every_face_and_the_limits(self):
        parts = [sheet(70, "a"), sheet(60, "b", 100), sheet(20, "a", 200), sheet(55, "c", 300)]
        files = gs.spread(parts, large=1, middle=1)
        sizes = [sum(len(p["positions"]) for p in f) for f in files]
        self.assertLessEqual(sizes[0], 10922)
        self.assertLessEqual(sizes[1], 5461)
        self.assertTrue(all(n <= 2730 for n in sizes[2:]), sizes)
        self.assertAlmostEqual(sum(area(f) for f in files), 70 ** 2 + 60 ** 2 + 20 ** 2 + 55 ** 2, places=3)
        self.assertTrue(all(want <= there for _s, want, there in gs.drawers(sizes)))
        for f in files:
            for p in f:
                self.assertEqual(len(p["positions"]), len(p["light"]))
                self.assertLess(np.asarray(p["triangles"]).max(), len(p["positions"]))


if __name__ == "__main__":
    unittest.main()
