# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/reference_sheet.py on a model and pictures made here: a model a tenth wider than its reference
is said to be a tenth wider, where it differs is said, the sides are the right way round, and a picture
whose object cannot be told from its background is refused.

    venv\\Scripts\\python -I tests\\test_reference_sheet.py
"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import reference_sheet as rs  # noqa: E402

BOXES = [((-0.5, 0.5), (0.0, 1.0), (-0.25, 0.25)),         # x, y (up), z: a body 1 m wide, 0.5 deep ...
         ((-0.2, 0.2), (1.0, 2.0), (-0.2, 0.2)),           # ... a neck on it ...
         ((-0.1, 0.1), (0.0, 0.5), (0.25, 0.75))]          # ... and a foot ahead


def model(folder, boxes=BOXES):
    """The boxes as an OBJ (Y up, the front toward +z as glTF's and the toolkit's imports)."""
    v, f = [], []
    for (x0, x1), (y0, y1), (z0, z1) in boxes:
        n = len(v) + 1
        v += [f"v {x} {y} {z}" for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        for a, b, c, d in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            f.append("f " + " ".join(f"{n + i}/1" for i in (a, b, c, d)))
    path = os.path.join(folder, "model.obj")
    with open(path, "w") as fh:
        fh.write("\n".join(v + ["vt 0.5 0.5"] + f) + "\n")
    return path


def drawing(folder, name, rects, ground=(255, 255, 255), alpha=False):
    """Rectangles (x0, x1, y0, y1 in metres, y up, the picture 4 m wide and 3 high at 100 px a metre)."""
    a = np.zeros((300, 400, 4), np.uint8)
    a[..., :3], a[..., 3] = ground, 0 if alpha else 255
    for x0, x1, y0, y1 in rects:
        a[int(250 - y1 * 100):int(250 - y0 * 100), int(200 + x0 * 100):int(200 + x1 * 100)] = (90, 60, 40, 255)
    path = os.path.join(folder, name)
    Image.fromarray(a).save(path)
    return path


FRONT = [(-0.5, 0.5, 0, 1), (-0.2, 0.2, 1, 2)]


class Sheet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.model = model(self.dir)
        self.out = os.path.join(self.dir, "sheet.png")

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, *args):
        log, err = io.StringIO(), io.StringIO()
        with redirect_stdout(log), redirect_stderr(err):
            rc = rs.main(["--model", self.model, "--out", self.out, *args])
        return rc, log.getvalue() + err.getvalue()

    def widths(self, rects, view="front", azimuth=0.0):
        _, ref = rs.picture(drawing(self.dir, "r.png", rects), 30)
        return rs.compare(ref, rs.seen(rs.model_items(self.model), azimuth)[1])

    def test_the_same_shape_differs_by_nothing(self):
        r = self.widths(FRONT)
        self.assertAlmostEqual(r["width"], 0.0, delta=0.01)
        self.assertGreater(r["shared"], 0.98)
        self.assertLess(max(abs(d) for _, d in r["bands"]), 0.02)

    def test_a_tenth_wider_is_said_as_a_tenth(self):
        narrow = [(x0 / 1.1, x1 / 1.1, y0, y1) for x0, x1, y0, y1 in FRONT]
        self.assertAlmostEqual(self.widths(narrow)["width"], 0.10, delta=0.015)
        rc, log = self.run_tool("--front", drawing(self.dir, "narrow.png", narrow))
        self.assertEqual(rc, 0, log)
        self.assertRegex(log, r"front: the model is (9|10|11)\.\d% wider")

    def test_where_it_differs_is_said(self):
        r = self.widths([(-0.5, 0.5, 0, 1), (-0.4, 0.4, 1, 2)])          # the reference's neck is twice as wide
        self.assertAlmostEqual(r["width"], 0.0, delta=0.01)
        for at, d in r["bands"]:
            self.assertAlmostEqual(d, -0.4 if at > 0.5 else 0.0, delta=0.06, msg=str(at))

    def test_the_side_is_the_side_asked_for(self):
        # seen from its own right the model faces the right of the picture: its foot is there
        foot_right = [(-0.25, 0.25, 0, 1), (-0.2, 0.2, 1, 2), (0.25, 0.75, 0, 0.5)]
        foot_left = [(-x1, -x0, y0, y1) for x0, x1, y0, y1 in foot_right]
        self.assertGreater(self.widths(foot_right, azimuth=90.0)["shared"], 0.97)
        self.assertLess(self.widths(foot_left, azimuth=90.0)["shared"], 0.8)
        self.assertGreater(self.widths(foot_left, azimuth=-90.0)["shared"], 0.97)

    def test_the_sheet_holds_a_row_for_each_picture(self):
        rc, log = self.run_tool("--front", drawing(self.dir, "f.png", FRONT),
                                "--back", drawing(self.dir, "b.png", FRONT, alpha=True))
        self.assertEqual(rc, 0, log)
        with Image.open(self.out) as im:
            self.assertEqual(im.size[1], 2 * (rs.TALL + 2 * rs.MARGIN))
            self.assertEqual(im.size[0] % 3, 0)

    def test_a_busy_background_is_refused(self):
        noise = np.random.default_rng(1).integers(0, 255, (300, 400, 3), np.uint8)
        path = os.path.join(self.dir, "street.png")
        Image.fromarray(noise).save(path)
        rc, log = self.run_tool("--front", path)
        self.assertEqual(rc, 2)
        self.assertIn("cut the object out", log)
        self.assertFalse(os.path.exists(self.out))


if __name__ == "__main__":
    unittest.main()
