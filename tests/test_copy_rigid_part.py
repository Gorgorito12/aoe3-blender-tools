# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/copy_rigid_part.py: a rigid piece copied to other places of its model, and the old one taken out."""
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

import add_attachpoints as ap  # noqa: E402
import copy_rigid_part as crp  # noqa: E402
from aoe3game import gr2, gr2_edit, gr2_mesh, gr2_parts  # noqa: E402
from aoe3game.gr2_types import Spec  # noqa: E402
from test_gun_camel import quad_model  # noqa: E402


def with_component_names(data):
    """The model written as some files of the game declare it: a vertex data with VertexComponentNames."""
    doc = gr2.load(data)
    root = gr2_edit.copy_tree(doc)
    for vd in root.values["VertexDatas"]:
        a, b = vd.spec.members
        if len(vd.spec.members) == 2:
            text = Spec("ComponentName", [(gr2.STRING, "Name", None, 0)])
            vd.spec.members[:] = [a, (gr2.REF_TO_ARRAY, "VertexComponentNames", text, 0), b]
    return gr2_parts.gr2_write_serialize(root, doc)


class CopyRigidPart(unittest.TestCase):
    def test_the_places_are_read_from_one_line(self):
        self.assertEqual(crp.parse_places("1 2 3 90 bone muzzle; -1 2 3 0;"),
                         [(1.0, 2.0, 3.0, 90.0, "bone muzzle"), (-1.0, 2.0, 3.0, 0.0, None)])
        for bad in ("1 2 3", "1 2 3 x"):
            with self.assertRaises(ValueError):
                crp.parse_places(bad)

    def test_ninety_degrees_turn_the_front_to_the_side(self):
        self.assertTrue(np.allclose(crp.turned([(0, 0, 1)], 90), [(1, 0, 0)]))

    def test_each_copy_has_its_tip_where_it_was_asked(self):
        data = ap.with_points(quad_model(), [("muzzle", "part", (0, 0, 0))])
        out, triangles = crp.copy_part(data, "part", "part", "guns", [(5, 1, 2, 0, "muzzle"), (-5, 1, 2, 90, None)])
        self.assertEqual(triangles, 4)
        meshes = {m["name"]: m for m in gr2_mesh.read(out)["meshes"]}
        self.assertEqual(len(meshes["guns"]["triangles"]), 8)
        self.assertEqual(len(meshes["part"]["triangles"]), 4)
        p = next(q for q in gr2_parts.mesh_parts(out) if q["name"] == "guns")["positions"]
        half = len(p) // 2
        self.assertTrue(np.allclose(crp.tip(p[:half]), (5, 1, 2)))
        self.assertAlmostEqual(p[half:, 0].max(), -5, places=5)
        self.assertTrue(np.allclose(ap.rest_worlds(out)["muzzle"][:3, 3], (5, 1, 2)))

    def test_a_file_whose_types_have_more_members_is_read_back_whole(self):
        data = with_component_names(quad_model())
        out, _triangles = crp.copy_part(data, "part", "part", "guns", [(5, 1, 2, 0, None)])
        root = gr2_edit.copy_tree(gr2.load(out))
        self.assertEqual([[m[1] for m in v.spec.members] for v in root.values["VertexDatas"]],
                         [["Vertices", "VertexComponentNames", "VertexAnnotationSets"]] * 2)

    def test_what_is_not_there_is_refused(self):
        data = quad_model()
        for args in (("no_bone", "part", "guns", [(0, 0, 0, 0, None)]), ("part", "part", "part", [(0, 0, 0, 0, None)]),
                     ("part", "part", "guns", [(0, 0, 0, 0, "no_bone")])):
            with self.assertRaises(ValueError):
                crp.copy_part(data, *args)


if __name__ == "__main__":
    unittest.main()
