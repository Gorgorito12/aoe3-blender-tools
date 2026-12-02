# SPDX-License-Identifier: GPL-3.0-or-later
"""scripts/destruction.py on a generated house with an armature (bone_main): the cut, the bones and
weights, the base pieces resting and the others under the ground at the end, the same result for a
seed, and the FBX round trip (export with the script's FBX_SETTINGS, import, compare). No game file.

    venv\\Scripts\\python -I tests\\test_destruction.py
    "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" -b --factory-startup --python tests\\test_destruction.py
"""
import dataclasses
import os
import sys
import tempfile
import unittest

import bpy  # noqa: I001
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import destruction as ds  # noqa: E402
from aoe3_blender_tools.core import blender_io, building, paint  # noqa: E402


def house_scene(preset="COLONIAL_HOUSE"):
    """A fresh scene: a generated house mesh and an armature with bone_main and a flag bone."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    p = dataclasses.replace(building.PRESETS[preset], detail="MEDIUM")
    model = building.build(p)
    mesh = blender_io.create_object(model, paint.paint(model))
    for c in list(mesh.children):
        bpy.data.objects.remove(c)
    arm = bpy.data.objects.new("Building", bpy.data.armatures.new("Building"))
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    main = arm.data.edit_bones.new("bone_main")
    main.head, main.tail = (0, 0, 0), (0, 0.5, 0)
    flag = arm.data.edit_bones.new("bone_flag_civ")
    flag.head, flag.tail, flag.parent = (0, 0.2, 7.9), (0, 0.5, 7.9), main
    bpy.ops.object.mode_set(mode="OBJECT")
    return arm, mesh


def group_points(ob, frame):
    """{group name: the evaluated (deformed) world positions of its vertices} at a frame."""
    bpy.context.scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(len(me.vertices) * 3, np.float64)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) @ np.array(ob.matrix_world)[:3, :3].T + np.array(ob.matrix_world)[:3, 3]
    finally:
        ev.to_mesh_clear()
    names = {g.index: g.name for g in ob.vertex_groups}
    out = {}
    for v in ob.data.vertices:
        for g in v.groups:
            out.setdefault(names[g.group], []).append(co[v.index])
    return {k: np.array(v) for k, v in out.items()}


def weights(ob):
    """Per vertex [(group name, weight)]."""
    names = {g.index: g.name for g in ob.vertex_groups}
    return [[(names[g.group], g.weight) for g in v.groups] for v in ob.data.vertices]


class Destruction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arm, cls.mesh = house_scene()
        cls.mesh_before = np.array([v.co[:] for v in cls.mesh.data.vertices])
        cls.rep = ds.run(cls.arm, [cls.mesh], pieces=12, seed=4, duration=4.0, fps=60)
        cls.death = bpy.data.objects[cls.rep["objects"][0]]
        cls.n = cls.rep["frames"]
        cls.first = group_points(cls.death, 0)               # frame 0 is time 0
        cls.last = group_points(cls.death, cls.n - 1)

    def test_the_cut(self):
        self.assertEqual(self.rep["pieces"], 12)
        self.assertGreaterEqual(self.rep["base_pieces"], 1)
        self.assertLess(self.rep["base_pieces"], self.rep["pieces"])
        self.assertEqual(len(self.death.data.polygons), self.rep["triangles"])
        # every piece closed on its cut: the death mesh covers at least the house's own area
        area = lambda me: sum(p.area for p in me.polygons)  # noqa: E731
        self.assertGreater(area(self.death.data), area(self.mesh.data) * 0.98)

    def test_bones_under_bone_main(self):
        bones = self.arm.data.bones
        debris = [b for b in bones if b.name.startswith("bone_debris_")]
        self.assertEqual(len(debris), self.rep["pieces"])
        for b in debris:
            self.assertEqual(b.parent.name, "bone_main")
            m = np.array(b.matrix_local)
            self.assertTrue(np.allclose(m[:3, :3], np.eye(3), atol=1e-6), b.name)   # a plain translation
        self.assertIn("bone_flag_civ", bones)                                       # the rest is kept
        self.assertEqual(self.arm.animation_data.action.name, "Death")

    def test_one_group_a_vertex_at_weight_one(self):
        w = weights(self.death)
        self.assertTrue(all(len(g) == 1 and abs(g[0][1] - 1.0) < 1e-6 for g in w))
        self.assertEqual({g.name for g in self.death.vertex_groups}, set(self.rep["bones"]))
        mod = self.death.modifiers["Armature"]
        self.assertIs(mod.object, self.arm)

    def test_the_mesh_is_left_alone(self):
        self.assertTrue(np.allclose(self.mesh_before, np.array([v.co[:] for v in self.mesh.data.vertices])))

    def test_the_rest_pose_is_the_house(self):
        parts = self.rep["parts"]
        for k, name in enumerate(self.rep["bones"]):
            want = np.unique(np.round(parts[k]["tris"].reshape(-1, 3), 4), axis=0)
            got = np.unique(np.round(self.first[name], 4), axis=0)
            self.assertLess(np.abs(np.sort(want, axis=0) - np.sort(got, axis=0)).max(), 1e-3, name)

    def test_base_pieces_rest_the_others_end_under_the_ground(self):
        g = self.rep["ground"]
        on_ground = 0
        for k, name in enumerate(self.rep["bones"]):
            if self.rep["parts"][k]["base"]:                 # where they stood (on the ground or on each other)
                self.assertLess(np.abs(self.last[name] - self.first[name]).max(), 1e-4, name)
                on_ground += abs(self.last[name][:, 2].min() - g) < 1e-3
            else:
                self.assertLess(self.last[name][:, 2].max(), g - 0.01, name)
        self.assertGreater(on_ground, 0)

    def test_nothing_moves_at_first_and_the_fallen_go_under_before_the_end(self):
        early = group_points(self.death, int(0.2 * 60))
        for name in self.rep["bones"]:
            self.assertLess(np.abs(early[name] - self.first[name]).max(), 1e-5, name)
        end = int(round((4.0 - ds.END_MARGIN) * 60))
        late = group_points(self.death, end)
        g = self.rep["ground"]
        for k, name in enumerate(self.rep["bones"]):
            if not self.rep["parts"][k]["base"]:
                self.assertLess(late[name][:, 2].max(), g, name)

    def test_the_same_seed_gives_the_same_result(self):
        mats = self.rep["matrices"]
        arm, mesh = house_scene()
        again = ds.run(arm, [mesh], pieces=12, seed=4, duration=4.0, fps=60)
        self.assertTrue(np.allclose(mats, again["matrices"]))
        self.assertEqual(self.rep["triangles"], again["triangles"])
        other = ds.run(arm, [mesh], pieces=12, seed=5, duration=4.0, fps=60)      # run again on the same armature
        self.assertFalse(mats.shape == other["matrices"].shape and np.allclose(mats, other["matrices"]))
        self.assertEqual(len([b for b in arm.data.bones if b.name.startswith("bone_debris_")]), other["pieces"])
        type(self).setUpClass()                                                       # the class scene is gone

    def test_pieces_option_and_limits(self):
        arm, mesh = house_scene()
        rep = ds.run(arm, [mesh], pieces=24, seed=4, duration=3.3, fps=60)
        self.assertEqual(rep["pieces"], 24)
        self.assertEqual(rep["frames"], int(round(3.3 * 60)) + 1)
        with self.assertRaises(ds.DestructionError):
            ds.run(arm, [mesh], pieces=40)
        type(self).setUpClass()


class Insides(unittest.TestCase):
    def test_the_insides_take_a_dark_warm_even_patch_not_a_window(self):
        """In game the insides once took a window painted on a wall (grey-blue glass) and read
        light grey-blue; they must take an even, warm or grey, dark patch of the texture."""
        for preset in ("COLONIAL_HOUSE", "MANSION"):
            arm, mesh = house_scene(preset)
            bm, mats = ds.building_bmesh([mesh])
            mi, uv = ds.core_uv(bm, mats)
            bm.free()
            img = next(n.image for n in mats[mi].node_tree.nodes if n.type == "TEX_IMAGE")
            w, h = img.size
            a = np.empty(w * h * 4, np.float32)
            img.pixels.foreach_get(a)
            a = a.reshape(h, w, 4)
            x, y, r = int(uv[0] * (w - 1)), int(uv[1] * (h - 1)), int(ds.CORE_PATCH * min(w, h))
            blk = a[y - r:y + r + 1, x - r:x + r + 1, :3].reshape(-1, 3)
            lum = blk @ np.array([0.299, 0.587, 0.114])
            mean = blk.mean(0)
            self.assertLessEqual(mean[2], mean[0] + 0.02, preset)        # not bluish
            self.assertLessEqual(float(lum.std()), ds.CORE_EVEN + 1e-6, preset)
            self.assertLess(float(lum.mean()), 0.4, preset)              # dark


class MovedArmature(unittest.TestCase):
    def test_an_armature_turned_moved_and_scaled(self):
        """The pieces go where the collapse says whatever the armature's own place, turn and scale."""
        from mathutils import Euler, Matrix
        arm, mesh = house_scene()
        arm.matrix_world = Matrix.Translation((3.0, -2.0, 0.0)) @ Euler((0.0, 0.0, 0.6)).to_matrix().to_4x4()             @ Matrix.Scale(1.5, 4)
        rep = ds.run(arm, [mesh], pieces=12, seed=4, duration=4.0, fps=60)
        death = bpy.data.objects[rep["objects"][0]]
        for f in (0, 90, rep["frames"] - 1):
            got = group_points(death, f)
            for k, name in enumerate(rep["bones"]):
                P = rep["parts"][k]["tris"].reshape(-1, 3)
                M = rep["matrices"][k, f]
                want = P @ M[:3, :3].T + M[:3, 3]
                d = np.linalg.norm(got[name][:, None, :] - want[None, :, :], axis=2)
                self.assertLess(max(d.min(1).max(), d.min(0).max()), 1e-3, (f, name))   # the same corners


class FbxRoundTrip(unittest.TestCase):
    """Export the armature and the death mesh with FBX_SETTINGS, import the file into an empty
    scene: the same bones (bone_main the root), the same weights, and every piece where it was at
    each frame (within 1 mm)."""

    def test_round_trip(self):
        arm, mesh = house_scene()
        rep = ds.run(arm, [mesh], pieces=12, seed=4, duration=4.0, fps=60)
        death = bpy.data.objects[rep["objects"][0]]
        frames = [0, 1, 40, 80, 120, 160, 200, rep["frames"] - 1]
        before = {f: group_points(death, f) for f in frames}
        names = {b.name for b in arm.data.bones}
        path = os.path.join(tempfile.mkdtemp(), "death.fbx")
        ds.export_fbx(path, arm, [death])
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=path, use_anim=True, ignore_leaf_bones=False,
                                 automatic_bone_orientation=False)
        arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        self.assertEqual(len(arms), 1)
        self.assertEqual(len(meshes), 1)
        a, m = arms[0], meshes[0]
        self.assertEqual({b.name for b in a.data.bones}, names)
        roots = [b.name for b in a.data.bones if b.parent is None]
        self.assertEqual(roots, ["bone_main"])
        w = weights(m)
        self.assertTrue(all(len(g) == 1 and abs(g[0][1] - 1.0) < 1e-4 for g in w))
        self.assertTrue(a.animation_data and a.animation_data.action)
        start, stop = a.animation_data.action.frame_range              # Blender's importer puts time 0 on
        self.assertEqual(round(stop - start), rep["frames"] - 1)         # its scene's first frame (1)
        worst = 0.0
        for f in frames:
            after = group_points(m, f + int(round(start)))
            for name, pts in before[f].items():
                worst = max(worst, float(np.linalg.norm(after[name].mean(0) - pts.mean(0))),
                            float(abs(after[name][:, 2].max() - pts[:, 2].max())))
        self.assertLess(worst, 1e-3, f"pieces moved {worst * 1000:.2f} mm in the round trip")


if __name__ == "__main__":
    argv = [sys.argv[0]] + (sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    unittest.main(argv=argv)
