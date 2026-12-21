# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/add_attachpoints.py: bones no vertex is bound to, added where they are asked for."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

import add_attachpoints as ap  # noqa: E402
from aoe3game import gr2_mesh  # noqa: E402
from test_gun_camel import quad_model  # noqa: E402


class AddAttachpoints(unittest.TestCase):
    def test_the_bones_are_read_from_one_line(self):
        self.assertEqual(ap.parse_bones("bone_muzzler01 part 1 2 3; bone_muzzlel01 part -1 2 3;"),
                         [("bone_muzzler01", "part", (1.0, 2.0, 3.0)), ("bone_muzzlel01", "part", (-1.0, 2.0, 3.0))])
        for bad in ("", "bone_muzzler01 part 1 2", "bone_muzzler01 part 1 2 x"):
            with self.assertRaises(ValueError):
                ap.parse_bones(bad)

    def test_each_point_is_where_it_was_asked_and_the_mesh_is_unchanged(self):
        data = quad_model()
        out = ap.with_points(data, [("bone_muzzler01", "part", (0.5, 1.0, 0.25)),
                                    ("bone_muzzlel01", "part", (-0.5, 1.0, 0.25))])
        worlds = ap.rest_worlds(out)
        self.assertTrue(np.allclose(worlds["bone_muzzler01"][:3, 3], (0.5, 1.0, 0.25)))
        self.assertTrue(np.allclose(worlds["bone_muzzlel01"][:3, 3], (-0.5, 1.0, 0.25)))
        self.assertTrue(np.allclose(worlds["bone_muzzler01"][:3, :3], worlds["part"][:3, :3]))
        self.assertTrue(np.array_equal(gr2_mesh.read(out)["meshes"][0]["triangles"],
                                       gr2_mesh.read(data)["meshes"][0]["triangles"]))
        self.assertTrue(any(line.startswith("bone 'bone_muzzlel01' parent 'part'") for line in ap.listing(out)))

    def test_an_unknown_parent_or_a_name_taken_is_refused(self):
        data = quad_model()
        with self.assertRaises(ValueError):
            ap.with_points(data, [("bone_muzzler01", "no_such_bone", (0, 0, 0))])
        with self.assertRaises(ValueError):
            ap.with_points(data, [("part", "part", (0, 0, 0))])


if __name__ == "__main__":
    unittest.main()
