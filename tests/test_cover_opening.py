# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/cover_opening.py: a board over the opening of a wall, with the wall's own texture."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

import cover_opening as co  # noqa: E402
import test_copy_rigid_part as shared  # noqa: E402
from aoe3game import gr2_parts, gr2_write  # noqa: E402


def wall(bend=0.0):
    """A wall of 3 x 3 facing +z at z 2, with an opening of 1 x 1 in its middle; u is x / 3, v is y / 3."""
    xs = (0.0, 1.0, 2.0, 3.0)
    pos = [(x, y, 2.0) for y in xs for x in xs]
    uvs = [(x / 3 + (bend if i == 5 else 0.0), y / 3) for i, (x, y, _z) in enumerate(pos)]
    tris = []
    for r in range(3):
        for c in range(3):
            if (r, c) != (1, 1):
                a = 4 * r + c
                tris += [(a, a + 1, a + 5), (a + 5, a + 4, a)]
    # static_model takes Blender's axes (Z up, the front at -y, x the other way)
    return gr2_write.static_model("wall", [(-x, -z, y) for x, y, z in pos], [(0, -1, 0)] * 16, uvs, tris,
                                  texture="t\\a.ddt", bump="t\\a_b.ddt", units_per_meter=1.0, v_flip=False)


class CoverOpening(unittest.TestCase):
    AT = [(1.0, 2.0, 1.0, 2.0, 2.0)]

    def test_the_openings_are_read_from_one_line(self):
        self.assertEqual(co.parse_openings("1 2 3 4 5; -2 -1 3 4 5;"), [(1, 2, 3, 4, 5), (-2, -1, 3, 4, 5)])
        for bad in ("1 2 3 4", "2 1 3 4 5", "1 2 3 4 x"):
            with self.assertRaises(ValueError):
                co.parse_openings(bad)

    def test_the_board_covers_the_opening_with_the_walls_texture(self):
        out = co.covered(wall(), "wall", "wall", "board", self.AT, margin=0.1, thick=0.05)
        b = next(p for p in gr2_parts.mesh_parts(out) if p["name"] == "board")
        self.assertEqual(len(b["triangles"]), 10)
        self.assertTrue(np.allclose(b["positions"].min(0), (0.9, 0.9, 2.0)))
        self.assertTrue(np.allclose(b["positions"].max(0), (2.1, 2.1, 2.05)))
        front = b["normals"][:, 2] > 0.9
        self.assertTrue(np.allclose(b["uvs"][front], b["positions"][front][:, :2] / 3, atol=1e-5))
        self.assertGreater(gr2_parts.face_normals_ok(b["positions"], b["normals"], b["triangles"]), 0.99)

    def test_what_is_not_an_opening_is_refused(self):
        for data, at in ((wall(), [(1.2, 2.0, 1.0, 2.0, 2.0)]), (wall(), [(1.0, 2.0, 1.0, 2.0, 1.0)]),
                         (wall(bend=0.4), self.AT)):
            with self.assertRaises(co.Refused):
                co.covered(data, "wall", "wall", "board", at)

    def test_a_file_whose_types_have_more_members_is_read_back_whole(self):
        data = shared.with_component_names(wall())
        out = co.covered(data, "wall", "wall", "board", self.AT)      # with_mesh reads every object back
        self.assertEqual(len(gr2_parts.mesh_parts(out)), 2)


if __name__ == "__main__":
    unittest.main()
