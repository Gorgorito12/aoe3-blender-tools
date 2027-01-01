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


def made_up():
    """Stands for a copy of the game: noise of the sizes that the cuts need."""
    import numpy as np
    rng = np.random.default_rng(1)

    class Copy:
        def image(self, key): return rng.integers(60, 220, (512, 512, 4), np.uint8)
    return Copy()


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
        self.assertLessEqual(self.m.count() + mgc.P.count(), M.LIMIT)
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
            if role in A.CUT:                                      # on the rails' sheet, which repeats sideways: inside one of its rows
                self.assertTrue(any(min(ys) >= y - .01 and max(ys) <= y + h + .01 for y, h in A.ROWS.values()), (part, role, corners))
                continue
            self.assertTrue(any(min(xs) >= x - 1 and max(xs) <= x + w + 1 and min(ys) >= y - 1 and max(ys) <= y + h + 1
                                for x, y, w, h in A.REGIONS.values()), (part, role, corners))

    def test_rails(self):
        """Holes between the balusters, none in the hand rail nor in the beams, and both ends of the sheet meet."""
        import numpy as np
        import paint
        sheet = paint.rails(made_up())
        self.assertEqual((sheet.shape, sheet.dtype), ((A.RAIL_SHEET, A.RAIL_SHEET, 4), np.dtype(np.uint8)))
        for name, (top, high) in A.ROWS.items():
            row = sheet[top:top + high, :, 3]
            self.assertEqual(row[:3].min(), 255, name)
            self.assertLess(row[high // 3].min(), 10, name)
            self.assertGreater(row[high // 3].max(), 200, name)
            self.assertEqual(row[high - 8 if name != "flight rail" else high - 12].min(), 255, name)
        for wide in (A.PITCH, A.CROSS):
            self.assertAlmostEqual(A.RAIL_WIDE / wide, round(A.RAIL_WIDE / wide))

    def test_layout_merge_and_finish(self):
        import numpy as np
        import paint
        rgb, keep = paint.base(made_up())
        self.assertEqual(rgb.shape, (A.SHEET * paint.K,) * 2 + (3,))
        self.assertTrue(0 <= keep.min() and keep.max() <= 1)
        self.assertLess(np.abs(paint.merge(rgb, rgb.copy(), keep) - rgb).max(), 1)
        sheet = paint.finish(rgb)
        self.assertEqual((sheet.shape, sheet.dtype), ((A.SHEET, A.SHEET, 3), np.dtype(np.uint8)))

    def test_no_line_where_two_pictures_meet(self):
        """The towers' picture ends as it begins; round each door and window lies the stone of its wall, as it is there."""
        import numpy as np
        import paint
        sheet = paint.finish(paint.base(made_up())[0]).astype(float)
        x, y, w, h = A.REGIONS["round"]
        col = lambda i: sheet[y:y + h, x + i]  # noqa: E731
        beside = np.mean([np.abs(col(i) - col(i + 1)).mean() for i in range(w - 1)])
        self.assertLess(np.abs(col(w - 1) - col(0)).mean(), beside * 1.5)
        walls = A.under(self.m, self.places)
        self.assertEqual({n.split()[0] for n in walls}, set(paint.OPENING))
        self.assertEqual(sorted(walls), sorted(n for n in A.REGIONS if n.split()[0] in paint.OPENING))
        for name, (wall, (p, q)) in walls.items():
            x, y, w, h = A.REGIONS[name]
            X, Y, W, H = A.REGIONS[wall]
            off, near = [], []
            for i, j in [(i, j) for j in range(2, h // 2) for i in (0, w - 1)]:              # both sides, over the head of what is in it
                u, v = x + i + .5, y + j + .5
                a, b = p[0] * u + p[1] * v + p[2] - .5, q[0] * u + q[1] * v + q[2] - .5
                a = min(max(a, X), X + W - 2)
                k, m = int(a), int(b)
                f, g = a - k, b - m
                there = (sheet[m, k] * (1 - f) + sheet[m, k + 1] * f) * (1 - g) + (sheet[m + 1, k] * (1 - f) + sheet[m + 1, k + 1] * f) * g
                off.append(np.abs(sheet[y + j, x + i] - there).mean())
                near.append(np.abs(sheet[m, k] - sheet[m, k + 1]).mean())
            self.assertLess(np.mean(off), np.mean(near) * .7, (name, wall))

    def test_back_has_its_own_balcony_and_drains(self):
        rails = [pts for _p, role, pts, *_ in self.m.faces if role == "rail"]
        for side in (-1, 1):                                       # from tower to tower at the front and at the back
            self.assertTrue(any(all(y * side > M.Y * M.S for _, y, _ in r) and max(x for x, *_ in r) - min(x for x, *_ in r) > M.X * M.S for r in rails), side)
        x, y, w, h = A.REGIONS["back"]
        for at in M.DRAINS:                                        # both lie inside the back's picture, between its doors
            self.assertTrue(1 < M.X - M.IN - at < A.LONG - 1)
            for side, door, _z, wide, _h, _k in M.OPENINGS:
                if side == "back":
                    self.assertGreater(abs(at - door), wide / 2 + .3)

    def test_floors_and_their_doors(self):
        """The ground floor is the higher one, a soldier goes through its doors, and no door reaches the floor over it."""
        self.assertGreater(M.FLOOR, M.CORNICE - M.FLOOR)
        for side, _at, z, _w, h, kind in M.OPENINGS:
            if kind == "door" and z == 0:
                self.assertTrue(4.9 <= h < M.FLOOR - 1.5, (side, h))
            elif kind == "door" and z < M.CORNICE:
                self.assertTrue(z > M.FLOOR and z + h < M.CORNICE - .5, (side, h))

    def test_what_stands_round_it(self):
        """On the ground inside the castle's room, not before a door, one cannon to a tower."""
        P = mgc.P
        for name, x, y, _z, _turn in P.PLACES:
            self.assertTrue(abs(x + M.SHIFT) * M.S < M.HALF[0] - .4 and abs(y) * M.S < M.HALF[1] - .4, name)
            if y < -M.Y:
                for side, at, z, w, _h, kind in M.OPENINGS:
                    self.assertFalse(side == "front" and kind == "door" and z == 0 and abs(x - at) < w / 2 + .5, (name, at))
        self.assertEqual(sorted((x > 0, y > 0) for x, y, *_ in P.guns()), [(a, b) for a in (False, True) for b in (False, True)])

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
