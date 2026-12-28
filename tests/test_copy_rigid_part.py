# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/copy_rigid_part.py: a rigid piece copied to other places of its model, and the old one taken out."""
import os
import struct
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
from aoe3game.gr2_write import Flat  # noqa: E402
from test_gun_camel import packed_stream, quad_model  # noqa: E402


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


def packed_model():
    """A model whose only mesh has the game's packed vertices: four rigid ones and a skinned one."""
    root = gr2_edit.copy_tree(gr2.load(quad_model(tris=[(0, 1, 2), (0, 2, 3), (1, 2, 4)])))
    raw = packed_stream([(64, 64, 127)] * 4, (64, 64, 127))
    mesh = root.values["Meshes"][0].values
    mesh["PrimaryVertexData"].values["Vertices"] = Flat(Spec("FDVertex", [(gr2.UINT8, "FD", None, 0)]), raw, len(raw))
    topo = mesh["PrimaryTopology"].values
    topo["Indices16"] = Flat(topo["Indices16"].spec, struct.pack("<9H", 0, 1, 3, 0, 3, 2, 1, 4, 3), 9)
    return gr2_parts.gr2_write_serialize(root, gr2.load(quad_model()))


SQUARE = ([(0, 0, 9), (1, 0, 9), (1, 1, 9), (0, 1, 9)], [(0, 0, 1)] * 4, [(1, 0, 0)] * 4,
          [(0, 0), (1, 0), (1, 1), (0, 1)], [(0, 1, 2), (0, 2, 3)])


class InTheSameMesh(unittest.TestCase):
    def mesh(self, data):
        return gr2.load(data).root().get("Meshes")[0]

    def test_a_packed_mesh_is_written_plain_with_the_new_triangles_after_its_own(self):
        data = packed_model()
        before = gr2_parts.mesh_parts(data)[0]
        out = gr2_parts.add_to_mesh(data, "part", 0, "part", *SQUARE)
        meshes = gr2_edit.copy_tree(gr2.load(out)).values["Meshes"]
        self.assertEqual(len(meshes), 1)
        vs = meshes[0].values["PrimaryVertexData"].values["Vertices"]
        self.assertEqual([m[1] for m in vs.spec.members], [p[0] for p in gr2_parts.PLAIN])
        after = gr2_parts.mesh_parts(out)[0]
        n, t = len(before["positions"]), len(before["triangles"])
        self.assertEqual((len(after["positions"]), len(after["triangles"])), (n + 4, t + 2))
        self.assertTrue(np.array_equal(np.asarray(after["positions"])[:n], np.asarray(before["positions"])))
        self.assertTrue(np.array_equal(np.asarray(after["triangles"])[:t], np.asarray(before["triangles"])))
        self.assertTrue(np.allclose(np.asarray(after["normals"])[:n], np.asarray(before["normals"]), atol=1e-6))
        self.assertTrue(np.allclose(np.asarray(after["positions"])[n:], SQUARE[0]))
        self.assertEqual(np.asarray(after["triangles"])[t:].min(), n)
        self.assertEqual(self.mesh(out).get("BoneBindings")[0].get("OBBMax")[2], 9.0)

    def test_a_second_piece_goes_in_the_same_way(self):
        out = gr2_parts.add_to_mesh(gr2_parts.add_to_mesh(packed_model(), "part", 0, "part", *SQUARE),
                                    "part", 0, "part", *SQUARE)
        m = gr2_mesh.read(out)["meshes"][0]
        self.assertEqual((len(m["positions"]), len(m["triangles"])), (13, 7))

    def test_the_copies_go_into_the_pieces_own_mesh_without_a_name(self):
        data = ap.with_points(packed_model(), [("muzzle", "part", (0, 0, 0))])
        rigid = crp.piece(data, "part")[5]
        out, triangles = crp.copy_part(data, "part", "part", None, [(5, 1, 2, 0, "muzzle"), (-5, 1, 2, 90, None)])
        self.assertEqual(triangles, len(rigid))
        self.assertEqual([m["name"] for m in gr2_mesh.read(out)["meshes"]], ["part"])
        self.assertEqual(len(gr2_mesh.read(out)["meshes"][0]["triangles"]), 3 + 2 * triangles)
        self.assertTrue(np.allclose(ap.rest_worlds(out)["muzzle"][:3, 3], (5, 1, 2)))

    def test_what_it_cannot_write_is_refused(self):
        for args, error in ((("none", 0, "part"), KeyError), (("part", 0, "none"), KeyError),
                            (("part", 7, "part"), ValueError)):
            with self.assertRaises(error):
                gr2_parts.add_to_mesh(packed_model(), *args, *SQUARE)
        with self.assertRaises(ValueError):                          # a building's vertices: no weights
            gr2_parts.add_to_mesh(quad_model(), "part", 0, "part", *SQUARE)


class Aim(unittest.TestCase):
    def test_the_axis_looks_along_the_piece(self):
        for yaw, along in ((0, (0, 0, 1)), (90, (1, 0, 0)), (-90, (-1, 0, 0)), (30, (0.5, 0, 3 ** 0.5 / 2))):
            for k, axis in enumerate("xyz"):
                m = crp.aimed(axis, yaw)
                self.assertTrue(np.allclose(m[:, k], along), (axis, yaw))
                self.assertTrue(np.allclose(m.T @ m, np.eye(3)))
                self.assertAlmostEqual(np.linalg.det(m), 1.0)

    def test_the_attach_bone_turns_with_it(self):
        data = ap.with_points(quad_model(), [("muzzle", "part", (0, 0, 0))])
        kept, _n = crp.copy_part(data, "part", "part", "guns", [(5, 1, 2, 90, "muzzle")])
        self.assertTrue(np.allclose(ap.rest_worlds(kept)["muzzle"][:3, :3], ap.rest_worlds(data)["muzzle"][:3, :3]))
        out, _n = crp.copy_part(data, "part", "part", "guns", [(5, 1, 2, 90, "muzzle")], aim="y")
        self.assertTrue(np.allclose(ap.rest_worlds(out)["muzzle"][:3, 1], (1, 0, 0), atol=1e-6))
        self.assertTrue(np.allclose(ap.rest_worlds(out)["muzzle"][:3, 3], (5, 1, 2), atol=1e-6))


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
