# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for tools/make_command_icon.py. Needs numpy (the venv):

    venv/Scripts/python -I tests/test_command_icons.py
"""
import os
import pathlib
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))

import make_command_icon as mci  # noqa: E402
from aoe3game import ddt  # noqa: E402


PANEL = np.array([34, 32, 36])


def repair_button():
    """A stand-in for the game's repair button: an olive border, a dark panel and a bright "hammer" on it."""
    img = np.empty((32, 64, 3), np.uint8)
    img[:] = (99, 97, 66)
    img[3:29, 4:60] = PANEL
    img[5:25, 14:46] = (200, 190, 180)
    return ddt.write_bgra(img, alpha=0, usage=0, mips=False)


class CommandIcons(unittest.TestCase):
    def test_format_as_the_command_row(self):
        for state in ("on", "off"):
            data = mci.encode("autoscout", state, button=repair_button())
            h = ddt.read_header(data)
            self.assertEqual((h.width, h.height, h.format, h.alpha, h.usage, h.mips), (64, 32, ddt.BGRA, 0, 0, 1), state)
            self.assertEqual(len(data), 16 + 8 + 64 * 32 * 4, state)

    def test_button_and_compass(self):
        on, off = (mci.draw("autoscout", s, button=repair_button()).astype(int) for s in ("on", "off"))
        blank = mci.blank_button(repair_button())
        for img in (on, off):                                           # the game's border, at both ends
            self.assertLessEqual(np.abs(img[:, :3] - blank[:, :3]).max(), 1)
            self.assertLessEqual(np.abs(img[:, -3:] - blank[:, -3:]).max(), 1)
        self.assertLess(np.abs(blank[5:27, 10:50] - PANEL).max(), 2)  # the hammer is gone
        self.assertGreater(np.abs(on[2, 29:35] - blank[2, 29:35]).max(axis=1).min(), 40)  # over the top border
        red = (on[..., 0] > 130) & (on[..., 1] < 60)
        self.assertGreater(red[4:15, 32:45].sum(), 10)                  # the needle's north half
        self.assertEqual(red[17:].sum(), 0)
        red = (off[..., 0] > 200) & (off[..., 1] < 60)
        self.assertGreater(red.sum(), 200)                              # the "no" sign
        self.assertTrue((off[5:27, 7:13, 0] > off[5:27, 7:13, 1] + 20).all())  # the red panel

    def test_button_is_needed(self):
        with self.assertRaises(ValueError):
            mci.encode("autoscout", "on")
        with self.assertRaises(ValueError):
            mci.blank_button(ddt.write_bgra(np.zeros((64, 64, 3), np.uint8), alpha=0, usage=0, mips=False))

    def test_fattened(self):
        data = mci.encode("fattened", "on")
        h = ddt.read_header(data)
        self.assertEqual((h.width, h.height, h.format, h.alpha, h.usage, h.mips), (64, 64, ddt.BGRA, 0, 0, 1))
        img = np.asarray(ddt.decode(data))[..., :3].astype(int)
        self.assertTrue((img[0] < 20).all())                            # the wood frame: black outside
        self.assertTrue((img[2, 20:44, 0] > img[2, 20:44, 2]).all())    # then gold (more red than blue)
        wool = (img[..., 0] > 200) & (img[..., 1] > 190) & (img[..., 2] > 170)
        self.assertGreater(wool[14:46, 14:54].sum(), 300)               # the fleece
        red = (img[..., 0] > 170) & (img[..., 1] < 80)
        self.assertGreater(red[50:58, 12:52].sum(), 100)                # the food bar, full
        self.assertTrue(red[54, 13:51].all())                            # to its end
        blue = np.asarray(ddt.decode(mci.encode("fattened", "on", "blue")))[..., :3].astype(int)
        self.assertTrue((blue[0, :, 2] > blue[0, :, 0]).all())          # --frame blue
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(mci.main(["--glyph", "fattened", "--all", tmp]), 0)
            self.assertEqual(sorted(p.name for p in pathlib.Path(tmp).iterdir()), ["uhc_select_fattened.ddt"])

    def test_deterministic_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            button = pathlib.Path(tmp) / "repair.ddt"
            button.write_bytes(repair_button())
            out = pathlib.Path(tmp) / "out"
            args = ["--button", str(button), "--all", str(out)]
            self.assertEqual(mci.main(args), 0)
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["uhc_autoscout_start.ddt", "uhc_autoscout_stop.ddt"])
            self.assertEqual(mci.main(args + ["--check"]), 0)
            (out / "uhc_autoscout_stop.ddt").write_bytes(b"x")
            self.assertEqual(mci.main(args + ["--check"]), 1)


if __name__ == "__main__":
    unittest.main()
