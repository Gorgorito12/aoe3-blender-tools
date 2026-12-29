# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/make_cuban_tents.py without the game: its steps are all there and in an order that works, the game's folder is
refused, a file that differs is named, the building steps are sound XML, and no path of one computer is left in the parts.
Whether the files come out right is what `--check` says, with a copy of the game.

    venv\\Scripts\\python -I tests\\test_make_cuban_tents.py
"""
import glob
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.append(os.path.join(ROOT, "tools", "cuban_tents"))
import make_cuban_tents as mct  # noqa: E402
import consteps  # noqa: E402


class Steps(unittest.TestCase):
    def test_every_step_is_there(self):
        for only in (None, "big", "houses"):
            for group in mct.steps(only):
                self.assertTrue(group)
                for step in group:
                    self.assertTrue(os.path.exists(os.path.join(mct.PARTS, step.split()[0] + ".py")), step)

    def test_order(self):
        for only, before in (("big", ["paint8 s", "paint9 s", "paint10", "decal7", "decal9", "damage11 inner s", "build11 s"]),
                             ("houses", ["paint8 b", "paint9 b", "paint10", "paint_h", "damage_h paint", "damage_h inner a", "build_h abc"])):
            for which in (only, None):
                place = {s: i for i, group in enumerate(mct.steps(which)) for s in group}
                at = [place[s] for s in before]
                self.assertEqual(at, sorted(set(at)), (which, before))
        self.assertFalse([s for g in mct.steps("big") for s in g if "_h" in s])

    def test_both_are_everything(self):
        flat = lambda only: sorted(s for g in mct.steps(only) for s in g)
        self.assertEqual(flat(None), sorted(set(flat("big")) | set(flat("houses"))))


class Folders(unittest.TestCase):
    def test_refused(self):
        with tempfile.TemporaryDirectory() as d:
            game, out, work = (os.path.join(d, n) for n in ("game", "out", "work"))
            os.makedirs(work)
            mct.refuse(game, out, work)
            for bad in ((game, os.path.join(game, "art"), work), (game, out, os.path.join(game, "w")),
                        (game, os.path.join(d, "steamapps", "common", "x"), work)):
                with self.assertRaises(SystemExit):
                    mct.refuse(*bad)
            open(os.path.join(work, "old.png"), "w").close()
            with self.assertRaises(SystemExit):
                mct.refuse(game, out, work)

    def test_differences(self):
        known = {"a/cuban_tent_house_a.gr2": "1", "a/cuban_tent_stable.gr2": "2"}
        self.assertEqual(mct.differences(dict(known), known), [])
        self.assertEqual(mct.differences({"a/cuban_tent_house_a.gr2": "1"}, known, "houses"), [])
        self.assertEqual(len(mct.differences({"a/cuban_tent_house_a.gr2": "9", "b": "3"}, known)), 3)

    def test_known_files(self):
        with open(os.path.join(mct.PARTS, "made.json"), encoding="utf-8") as fh:
            known = json.load(fh)
        self.assertEqual(len(known), 72)
        self.assertTrue(all(len(h) == 64 for h in known.values()))


class Parts(unittest.TestCase):
    def test_building_steps(self):
        text = consteps.con_steps("4x4", {"a_": "x\\a_con", "b_": "x\\b_con"}, lambda p: "x\\" + p + "ground", (9, 9), "sel")
        names = [m.text.strip() for m in ET.fromstring(f"<animfile>{text}</animfile>").findall("submodel")]
        self.assertEqual(names, ["stage1", "stage2", "a_con", "b_con"])

    def test_no_path_of_one_computer(self):
        for path in glob.glob(os.path.join(mct.PARTS, "*.py")):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertTrue(text.startswith("# SPDX-License-Identifier: GPL-3.0-or-later"), path)
            self.assertNotIn(":/Users", text, path)
            self.assertNotIn(":\\Users", text, path)
            compile(text, path, "exec")


if __name__ == "__main__":
    unittest.main()
