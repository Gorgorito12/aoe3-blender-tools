# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/make_filled_decals.py: the holes of a selection picture get the fill, the line and the file's format stay."""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "aoe3_blender_tools")]
import numpy as np  # noqa: E402

import make_filled_decals as M  # noqa: E402
from aoe3game import ddt  # noqa: E402


def ring(size=64, radius=28, width=2, gap=0):
    y, x = np.mgrid[:size, :size] - (size - 1) / 2
    r = np.hypot(x, y)
    a = np.zeros((size, size, 4), np.uint8)
    a[..., :3] = 255
    a[..., 3] = np.where(np.abs(r - radius) <= width, 255, 0)
    if gap:
        a[size // 2 - gap // 2:size // 2 - gap // 2 + gap, size // 2:, 3] = 0
    return a


class FilledDecals(unittest.TestCase):
    def test_ring(self):
        a = ring()
        b = M.filled(a, 0.7)
        self.assertEqual(b[32, 32, 3], round(0.7 * 255))
        self.assertEqual(b[0, 0, 3], 0)
        line = a[..., 3] == 255
        self.assertTrue((b[line] == a[line]).all())

    def test_open_outline_is_closed(self):
        b = M.filled(ring(gap=4), 0.5)
        self.assertEqual(b[32, 20, 3], 128)
        self.assertEqual(b[1, 1, 3], 0)

    def test_centre_only(self):
        a = np.maximum(ring(), ring(radius=16))
        b = M.filled(a, 0.7, centre=True)
        self.assertEqual(b[32, 10, 3], 0)     # between both rings
        self.assertEqual(b[32, 32, 3], round(0.7 * 255))
        self.assertGreater(M.filled(a, 0.7)[32, 10, 3], 0)

    def test_file_keeps_its_format(self):
        for fmt, mips in ((ddt.DXT5, True), (1, False)):
            raw = (ddt.write_dxt(ring(), fmt, alpha=4, mips=mips) if fmt == ddt.DXT5
                   else ddt.write(ring(), fmt, alpha=1, mips=mips))
            data, _, _ = M.make(raw, 0.7, False)
            h, g = ddt.read_header(raw), ddt.read_header(data)
            self.assertEqual((h.width, h.height, h.format, h.alpha, h.usage, h.mips, len(raw)),
                             (g.width, g.height, g.format, g.alpha, g.usage, g.mips, len(data)))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            (t / "art" / "sel two").mkdir(parents=True)
            (t / "art" / "sel two" / "a.ddt").write_bytes(ddt.write_dxt(ring(), ddt.DXT5, alpha=4))
            (t / "list.txt").write_text("# a comment\nsel two\\a\tcentre\n", encoding="utf-8")
            args = [str(t / "art"), str(t / "list.txt"), "--out", str(t / "out")]
            self.assertEqual(M.main(args), 0)
            self.assertTrue((t / "out" / "sel two" / "a_filled.ddt").is_file())
            self.assertEqual(M.main(args + ["--check"]), 0)
            (t / "list.txt").write_text("no\\such\n", encoding="utf-8")
            self.assertEqual(M.main(args), 1)


if __name__ == "__main__":
    unittest.main()
