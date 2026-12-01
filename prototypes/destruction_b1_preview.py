# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage B1: the fixed preview of what scripts/destruction.py made in a .blend, and the picture of its
FBX round trip. Not part of the script a modder runs: it reads the result as the game would get it.

    venv\\Scripts\\python -I prototypes/destruction_b1_preview.py <result.blend> <result.fbx> <out folder>

- The death mesh's pieces (one vertex group each) and the Death action's frames are written as a
  .gr2 model and clip (aoe3game, through prototypes/destruction_b0.game_files) with a job for
  tools/check_anim.py: per piece, the clip's length, and the stock sinking (`"sink": true`: a piece
  rests, or ends wholly under the ground).
- `fbx-round-trip.png`: the death mesh in Blender (top row) and the FBX imported into an empty scene
  (bottom row) at the same four moments, drawn alike on a ground plane (what has sunk is hidden); and `fbx-round-trip.json` with the largest
  gap between them over every frame.
"""
import json
import os
import sys

import bpy  # noqa: I001
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))

import destruction_b0 as b0  # noqa: E402


def scene_parts():
    """(armature, death object, pieces as b0 wants them, object-style world matrices per frame)."""
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.animation_data and o.animation_data.action)
    death = next(o for o in bpy.data.objects if o.get("aoe3_destruction") == arm.name)
    sc = bpy.context.scene
    sc.frame_set(sc.frame_start)
    me = death.data
    W = np.array(death.matrix_world)
    names = {g.index: g.name for g in death.vertex_groups}
    owner = np.array([names[v.groups[0].group] for v in me.vertices])
    co = np.array([v.co[:] for v in me.vertices]) @ W[:3, :3].T + W[:3, 3]
    uv = me.uv_layers.active.data
    bones = sorted(set(owner))
    pieces = []
    for b in bones:
        tris, uvs, nrm = [], [], []
        for p in me.polygons:
            if owner[p.vertices[0]] != b:
                continue
            idx = list(p.vertices)
            for i in range(1, len(idx) - 1):
                t = [idx[0], idx[i], idx[i + 1]]
                li = [p.loop_indices[0], p.loop_indices[i], p.loop_indices[i + 1]]
                tris.append(co[t])
                uvs.append([uv[j].uv[:] for j in li])
                nrm.append((W[:3, :3] @ np.array(p.normal)))
        T = np.array(tris)
        pieces.append({"name": b, "positions": T, "uvs": np.array(uvs), "normals": np.array(nrm),
                       "centre": b0_centre(T), "cap": np.zeros(len(T), bool)})
    A = np.array(arm.matrix_world)
    Ai = np.linalg.inv(A)
    n = sc.frame_end - sc.frame_start + 1
    mats = np.zeros((len(pieces), n, 4, 4))
    for f in range(n):
        sc.frame_set(sc.frame_start + f)
        for k, pc in enumerate(pieces):
            pb = arm.pose.bones[pc["name"]]
            D = A @ np.array(pb.matrix) @ np.linalg.inv(np.array(arm.data.bones[pc["name"]].matrix_local)) @ Ai
            m = np.eye(4)
            m[:3, 3] = pc["centre"]
            mats[k, f] = D @ m                                   # the piece's frame (rest: its centre)
    sc.frame_set(sc.frame_start)
    return arm, death, pieces, mats


def b0_centre(T):
    a = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    return (T.mean(1) * a[:, None]).sum(0) / max(a.sum(), 1e-12)


def render_row(objs, frames, offset, out_png, ortho=30.0):
    """The objects at four frames, one picture each, drawn alike (Workbench, a fixed camera)."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = 420, 320
    sc.render.image_settings.media_type = "IMAGE"
    sc.render.image_settings.file_format = "PNG"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "OBJECT"             # alike in both rows (the FBX does not carry the image)
    sc.display.shading.show_object_outline = True
    sc.world = sc.world or bpy.data.worlds.new("World")
    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = ortho
    target = Vector((0.0, 0.0, 2.0))
    eye = target + Vector((18.0, -30.0, 16.0))
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    gm = bpy.data.meshes.new("PreviewGround")               # the ground hides what has sunk, as in game
    gm.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new("PreviewGround", gm)
    sc.collection.objects.link(ground)
    ground.color = (0.33, 0.40, 0.30, 1.0)
    for o in objs:
        o.color = (0.80, 0.68, 0.52, 1.0)
    keep = {o.name for o in objs} | {cam.name, ground.name}
    for o in bpy.data.objects:
        o.hide_render = o.name not in keep
    paths = []
    for f in frames:
        sc.frame_set(f + offset)
        p = out_png.replace(".png", f"_{f}.png")
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    bpy.data.objects.remove(cam)
    bpy.data.objects.remove(ground)
    return paths


def main(argv):
    blend, fbx, out = argv[0], argv[1], argv[2]
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
    sc = bpy.context.scene
    fps = sc.render.fps
    arm, death, pieces, mats = scene_parts()
    duration = (mats.shape[1] - 1) / fps
    name = death.name.replace("_death", "")
    mpath, cpath, bones = b0.game_files(out, name, death, pieces, mats, [], fps, duration)
    job = {"fps": fps, "ground": 0.0,
           "actors": {"building": {"model": os.path.basename(mpath), "rig": "bare", "parts": "meshes"}},
           "clips": {"death": {"anims": {"building": os.path.basename(cpath)}, "duration": duration,
                               "death": True, "loop": False, "sink": True}}}
    with open(os.path.join(out, "job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, indent=1)
    # the FBX round trip, drawn
    frames = [0, int(round(mats.shape[1] / 3)), int(round(2 * mats.shape[1] / 3)), mats.shape[1] - 1]
    before = render_row([death], frames, sc.frame_start, os.path.join(out, "_blender.png"))
    snap = {}
    for f in range(mats.shape[1]):
        sc.frame_set(sc.frame_start + f)
        snap[f] = evaluated(death)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=os.path.abspath(fbx), use_anim=True, ignore_leaf_bones=False,
                             automatic_bone_orientation=False)
    a2 = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    m2 = next(o for o in bpy.data.objects if o.type == "MESH")
    start = int(round(a2.animation_data.action.frame_range[0]))
    after = render_row([a2, m2], frames, start, os.path.join(out, "_fbx.png"))
    worst = 0.0
    for f in range(mats.shape[1]):
        bpy.context.scene.frame_set(start + f)
        e = evaluated(m2)
        worst = max(worst, float(np.abs(np.sort(e, axis=0) - np.sort(snap[f], axis=0)).max()))
    from PIL import Image, ImageDraw
    tiles = [Image.open(p).convert("RGB") for p in before + after]
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 4, h * 2 + 2 * 22), (30, 30, 30))
    draw = ImageDraw.Draw(sheet)
    for i, t in enumerate(tiles):
        r, c = divmod(i, 4)
        sheet.paste(t, (c * w, r * (h + 22) + 22))
        label = ("IN BLENDER" if r == 0 else "FBX RE-IMPORTED") + f"  {frames[c] / fps:.2f} S"
        draw.text((c * w + 6, r * (h + 22) + 5), label, fill=(235, 235, 235))
    sheet.save(os.path.join(out, "fbx-round-trip.png"))
    for p in before + after:
        os.remove(p)
    rep = {"frames": mats.shape[1], "fps": fps, "pieces": len(pieces), "bones_fbx": len(a2.data.bones),
           "largest_gap_m": worst, "import_first_frame": start}
    with open(os.path.join(out, "fbx-round-trip.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps(rep, indent=1))
    return 0


def evaluated(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(len(me.vertices) * 3, np.float64)
        me.vertices.foreach_get("co", co)
        W = np.array(ob.matrix_world)
        return co.reshape(-1, 3) @ W[:3, :3].T + W[:3, 3]
    finally:
        ev.to_mesh_clear()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
