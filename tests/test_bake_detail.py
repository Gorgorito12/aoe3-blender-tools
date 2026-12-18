# SPDX-License-Identifier: GPL-3.0-or-later
"""scripts/bake_detail.py and core/detail.py on models made here: the detail lands where it is, the
low mesh is only read, what is out of reach is said, the light of the photographs is evened. Needs
`bpy`.

    venv\\Scripts\\python -I tests\\test_bake_detail.py
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import bake_detail  # noqa: E402, I001  (bpy first)
import mesh_to_game  # noqa: E402
import numpy as np  # noqa: E402
from aoe3game import ddt  # noqa: E402
from core import detail, pngio  # noqa: E402

SIZE = 128
BUMP = (0.5, 0.25, 0.2, 0.12)          # a bump on the detailed panel: x, z, radius, height (metres)


def png(path):
    with open(path, "rb") as f:
        return np.asarray(pngio.read_png(f.read())).astype(int)


def panel(folder, name, n, picture=None, hole=False, scale=1.0):
    """A 2 x 2 m panel facing up (OBJ, Y up), n x n squares, V up toward -z; with n > 1, the bump."""
    v, vt, f = [], [], []
    for j in range(n + 1):
        for i in range(n + 1):
            x, z = 2 * i / n - 1, 2 * j / n - 1
            d = np.hypot(x - BUMP[0], z - BUMP[1]) / BUMP[2]
            y = BUMP[3] * np.sqrt(1 - d * d) if n > 1 and d < 1 else 0.0
            v.append(f"v {x * scale:.6f} {y * scale:.6f} {z * scale:.6f}")
            vt.append(f"vt {i / n:.6f} {1 - j / n:.6f}")
    for j in range(n):
        for i in range(n):
            if hole and i < n * 0.3 and j < n * 0.3:
                continue
            a, b = j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1
            f.append(f"f {a}/{a} {b}/{b} {b + 1}/{b + 1} {a + 1}/{a + 1}")
    lib, use = [], []
    if picture is not None:
        with open(os.path.join(folder, name + ".png"), "wb") as fh:
            fh.write(pngio.encode_png(picture))
        with open(os.path.join(folder, name + ".mtl"), "w") as fh:
            fh.write(f"newmtl m\nKd 1 1 1\nmap_Kd {name}.png\n")
        lib, use = [f"mtllib {name}.mtl"], ["usemtl m"]
    path = os.path.join(folder, name + ".obj")
    with open(path, "w") as fh:
        fh.write("\n".join(lib + v + vt + use + f) + "\n")
    return path


def halves():
    """Left red, right blue."""
    a = np.zeros((64, 64, 4), np.uint8)
    a[:, :32], a[:, 32:] = (200, 40, 40, 255), (40, 40, 200, 255)
    return a


class Bake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.low = panel(self.dir, "low", 1)

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, high, *more):
        out, log = os.path.join(self.dir, "out"), io.StringIO()
        with contextlib.redirect_stdout(log):
            rc = bake_detail.main(["--low", self.low, "--high", high, "--out", out, "--name", "p", "--size", str(SIZE),
                                   "--reach", "0.1", "--samples", "4", *more])
        return rc, out, log.getvalue()

    def test_colour_and_relief_land_where_they_are(self):
        with open(self.low, "rb") as f:
            before = f.read()
        rc, out, log = self.run_tool(panel(self.dir, "high", 80, halves()))
        self.assertEqual(rc, 0, log)
        with open(self.low, "rb") as f:
            self.assertEqual(f.read(), before)
        c = png(os.path.join(out, "p.png"))
        np.testing.assert_allclose(c[20, 20, :3], (200, 40, 40), atol=6)
        np.testing.assert_allclose(c[20, 108, :3], (40, 40, 200), atol=6)
        n = png(os.path.join(out, "p_normal.png"))[..., :3] - 127.5
        col, row = int((BUMP[0] + 1) / 2 * SIZE), int((BUMP[1] + 1) / 2 * SIZE)
        r = int(BUMP[2] / 2 * SIZE * 0.6)
        self.assertLess(np.abs(n[20, 20, :2]).max(), 3)              # flat away from the bump
        self.assertGreater(n[row, col + r, 0], 25)                   # its right side leans right (+X) ...
        self.assertLess(n[row, col - r, 0], -25)
        self.assertGreater(n[row - r, col, 1], 25)                   # ... its upper side up (+Y, V up)
        self.assertLess(n[row + r, col, 1], -25)
        self.assertFalse(os.path.exists(os.path.join(out, "p-gaps.png")))

    def test_the_game_files_hold_the_same(self):
        _, out, _ = self.run_tool(panel(self.dir, "high", 80, halves()))
        with open(os.path.join(out, "p_b.ddt"), "rb") as f:
            data = f.read()
        bump = np.asarray(ddt.decode(data)).astype(int)
        self.assertTrue(ddt.is_packed_normal_map(bump))
        n = png(os.path.join(out, "p_normal.png"))
        self.assertLess(np.abs(bump[..., 3] - n[..., 0]).mean(), 3)  # X in the alpha
        self.assertLess(np.abs(bump[..., 1] - n[..., 1]).mean(), 3)
        self.assertEqual(ddt.read_header(data).usage, 6)

    def test_mesh_to_game_takes_the_relief(self):
        _, out, _ = self.run_tool(panel(self.dir, "high", 80, halves()))
        game = os.path.join(self.dir, "game")
        with contextlib.redirect_stdout(io.StringIO()):
            mesh_to_game.main(["--in", self.low, "--out", game, "--name", "Panel", "--kind", "PROP", "--no-icons",
                               "--texture-png", os.path.join(out, "p.png"),
                               "--normal-png", os.path.join(out, "p_normal.png")])
        written = [os.path.join(d, f) for d, _, fs in os.walk(game) for f in fs if f == "panel_b.ddt"]
        self.assertEqual(len(written), 1)
        with open(written[0], "rb") as a, open(os.path.join(out, "p_b.ddt"), "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_another_size_is_fitted_and_as_placed_is_not(self):
        rc, out, log = self.run_tool(panel(self.dir, "high", 80, halves(), scale=37.0))
        self.assertEqual(rc, 0, log)
        np.testing.assert_allclose(png(os.path.join(out, "p.png"))[20, 20, :3], (200, 40, 40), atol=6)
        self.assertNotIn("WARNING the two differ: 2", log)
        rc, out, log = self.run_tool(panel(self.dir, "same", 80, halves()), "--as-placed")
        self.assertEqual(rc, 0, log)
        self.assertNotIn("scaled", log)

    def test_what_is_out_of_reach_is_said_and_marked(self):
        rc, out, log = self.run_tool(panel(self.dir, "high", 80, halves(), hole=True))
        self.assertEqual(rc, 0, log)
        self.assertRegex(log, r"WARNING (8|9)\.\d% of the surface")          # 0.3 x 0.3 of it
        red = (png(os.path.join(out, "p-gaps.png"))[..., :3] == (255, 0, 0)).all(axis=2)
        self.assertTrue(red[5, 5] and not red[64, 64])
        self.assertGreater(png(os.path.join(out, "p.png"))[5, 5, 0], 150)      # filled, not black

    def test_a_low_mesh_that_repeats_its_texture_is_refused(self):
        with open(self.low) as f:
            text = f.read().replace("vt 1.000000 1.000000", "vt 3.000000 1.000000")
        with open(self.low, "w") as f:
            f.write(text)
        rc, _, log = self.run_tool(panel(self.dir, "high", 8))
        self.assertEqual(rc, 1)
        self.assertIn("outside 0..1", log)


class Light(unittest.TestCase):
    def ball(self, lit):
        """A texture whose pixels face every way, one brown, lit from +x when asked."""
        y, x = np.mgrid[-1:1:96j, -1:1:96j]
        z = np.sqrt(np.maximum(0, 1 - x * x - y * y))
        facing, use = np.dstack([x, y, z]), x * x + y * y < 0.95
        rgb = np.ones((96, 96, 3)) * (120, 90, 60)
        return (rgb * np.exp(0.4 * x)[..., None] if lit else rgb), facing, use

    def test_a_lit_side_is_found_and_evened(self):
        rgb, facing, use = self.ball(True)
        slope, ratio = detail.light(rgb, facing, use)
        np.testing.assert_allclose(slope, (0.4, 0, 0), atol=0.02)
        self.assertGreater(ratio, 1.8)
        flat = detail.even(rgb, facing, use, slope)
        self.assertLess(detail.light(flat, facing, use)[1], 1.03)
        self.assertAlmostEqual(flat[use].mean(), rgb[use].mean(), delta=1.0)

    def test_an_even_picture_and_a_flat_panel_stay(self):
        rgb, facing, use = self.ball(False)
        self.assertLess(detail.light(rgb, facing, use)[1], 1.01)
        shaded = np.random.default_rng(1).integers(20, 220, (96, 96, 3))
        up = np.zeros((96, 96, 3))
        up[..., 2] = 1
        self.assertEqual(detail.light(shaded, up, use)[1], 1.0)

    def test_spread_does_not_wrap(self):
        a = np.zeros((4, 6, 3), np.uint8)
        a[:, 0] = 200
        known = np.zeros((4, 6), bool)
        known[:, [0, 4]] = True
        out = detail.spread(a, known)
        self.assertTrue((out[:, 1] == 200).all() and (out[:, 5] == 0).all())


if __name__ == "__main__":
    unittest.main()
