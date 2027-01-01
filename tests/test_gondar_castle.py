# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/make_gondar_castle.py: the model is the known one byte for byte and keeps to its limits; each face has its place on the
texture, in a region of its own; the paint is laid out here from made-up textures, not from the game's.
Holes and loose parts are what `--check` looks for (it needs bpy; this test does not).

    venv\\Scripts\\python -I tests\\test_gondar_castle.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_gondar_castle as mgc  # noqa: E402

A, M = mgc.A, mgc.M


class Castle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = M.castle()
        cls.places = A.place(cls.m)

    def test_same_every_time(self):
        made = mgc.digests(mgc.files(self.m, self.places))
        again = M.castle()
        self.assertEqual(made, mgc.digests(mgc.files(again, A.place(again))))
        with open(os.path.join(mgc.PARTS, "made.json"), encoding="utf-8") as f:
            self.assertEqual(made, json.load(f))

    def test_limits(self):
        self.assertLessEqual(self.m.count(), M.LIMIT)
        self.assertEqual(self.m.count(), sum(self.m.count(p) for p in self.m.parts()))
        for part, role, pts, *_ in self.m.faces:
            for x, y, z in pts:
                self.assertTrue(abs(x) <= M.HALF[0] and abs(y) <= M.HALF[1] and z >= 0, (part, role, x, y, z))

    def test_regions_do_not_touch(self):
        r = list(A.REGIONS.items())
        for i, (a, (x, y, w, h)) in enumerate(r):
            self.assertTrue(x >= 0 and y >= 0 and x + w <= A.SHEET and y + h <= A.SHEET, a)
            for b, (X, Y, W, H) in r[i + 1:]:
                self.assertFalse(x < X + W and X < x + w and y < Y + H and Y < y + h, (a, b))

    def test_every_face_lies_inside_one_region(self):
        """The paint goes on beyond each region, so one point over its edge is let through."""
        self.assertEqual(len(self.places), len(self.m.faces))
        for (part, role, pts, *_), corners in zip(self.m.faces, self.places):
            self.assertEqual(len(pts), len(corners), (part, role))
            xs, ys = zip(*corners)
            self.assertTrue(any(min(xs) >= x - 1 and max(xs) <= x + w + 1 and min(ys) >= y - 1 and max(ys) <= y + h + 1
                                for x, y, w, h in A.REGIONS.values()), (part, role, corners))

    def test_layout_merge_and_finish(self):
        import numpy as np
        import paint
        rng = np.random.default_rng(1)

        class Copy:                                                # stands for a copy of the game: noise of the sizes that the cuts need
            def image(self, key): return rng.integers(60, 220, (512, 512, 4), np.uint8)

        rgb, keep, own = paint.base(Copy())
        self.assertEqual(rgb.shape, (A.SHEET * paint.K,) * 2 + (3,))
        self.assertTrue(0 <= keep.min() and keep.max() <= 1)
        self.assertLess(np.abs(paint.merge(rgb, rgb.copy(), keep) - rgb).max(), 1)
        sheet = paint.finish(rgb, own)
        self.assertEqual((sheet.shape, sheet.dtype), ((A.SHEET, A.SHEET, 4), np.dtype(np.uint8)))
        x, y, w, h = A.REGIONS["cloth"]
        self.assertLess(np.median(sheet[y:y + h, x:x + w, 3]), 80)  # the owner's colour is on the cloths
        rest = sheet[..., 3].copy()
        rest[y - 1:y + h + 1, x - 1:x + w + 1] = 255
        self.assertEqual(rest.min(), 255)                          # and nowhere else

    def test_writes_its_files(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mgc.main(["--out", os.path.join(d, "new")]), 0)
            self.assertEqual(sorted(os.listdir(os.path.join(d, "new"))), ["castle.json", "castle.obj"])
            with open(os.path.join(d, "new", "castle.obj"), encoding="utf-8") as f:
                self.assertEqual(sum(line.startswith("f ") for line in f), self.m.count())

    def test_refusals(self):
        for args in ([], ["--out", "x", "--lora", "some.safetensors"], ["--out", "x", "--game", "y", "--lora", "a", "--sheet", "b"]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                mgc.main(args)


if __name__ == "__main__":
    unittest.main()
