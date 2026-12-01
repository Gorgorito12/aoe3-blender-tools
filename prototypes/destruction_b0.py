# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage B0 prototype of a building's destruction: a generated building cut into rigid pieces, the
collapse simulated with Blender's rigid bodies, and the motion baked onto bones. Only for the
pictures of the proposal; the tool itself (an add-on operator, its panel, the studio entry and the
tests) comes after approval.

    venv\\Scripts\\python -I prototypes/destruction_b0.py --out <folder> [--preset COLONIAL_HOUSE]
        [--detail MEDIUM] [--pieces 12] [--seed 4] [--duration 4.0] [--fps 60] [--kick 1.0]
        [--simulate 10]
        [--blend] [--stills]

What it does, all headless and with nothing downloaded:
1. **Cut.** Seeds are drawn (numpy, by --seed) inside the building's solid: the convex hulls of its
   connected parts (walls, roof, chimney...). Each seed's Voronoi cell is the intersection of the
   half-spaces nearer to it than to every other seed (heights counted Z_STRETCH times, so the
   pieces are flatter than wide); the building's faces are clipped to the cell
   with bmesh's bisect (UVs interpolated by Blender). Interior faces: each part's convex hull is
   clipped to the cell too and its cut holes filled; the filled faces are the piece's inside, with
   the building's material and UVs projected onto a patch of the plinth's stone.
2. **Simulate.** One object per piece (its origin at its centre), rigid bodies with a convex hull
   shape on a passive ground at z = 0; each piece is carried for the first 0.1 s outward from the
   building's axis, tipping outward about its lower outer edge and turning a little (from the
   seed), then let go to gravity; the damping rises late (CALM) and Bullet puts still pieces to
   sleep; the frames are stepped in order (--simulate seconds) and each piece's world matrix read
   (the same motion `rigidbody.bake_to_keyframes` would key). The clip (--duration) plays the
   simulation evenly faster when the pieces come to rest later than its last 0.4 s (at most
   MAX_SPEEDUP), so that it ends at rest; a piece that Bullet lets sink under the ground for a frame
   is lifted back to it.
3. **Bake.** (a) The game's form: `<name>_death_model.gr2`, a skeleton `bone_main` with one
   `bone_debris_NN` per piece (one level deep, as the stock buildings) and the attach bones, each
   piece a rigid mesh bound whole to its bone (aoe3game/gr2_parts.rigid_model); and
   `<name>_death.gr2`, the clip (aoe3game/gr2_anim.animation_file: tracks sorted by name, one group
   named bone_main, no root accumulation). (b) With --blend, Blender's form: an Armature with the
   same bones, one mesh whose pieces each have one vertex group at weight 1, and an action "Death"
   keyed on every frame; the armature's pose is compared with the simulation at four frames.
4. Writes `job.json` for tools/check_anim.py (death per piece, the clip's length, speeds) and
   `stats.json` (pieces, triangles, bones, times).

The cut is deterministic: the same seed and options give the same pieces; the simulation is
Bullet's, run the same way each time.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time

import bpy  # noqa: I001  (bpy first: it makes bmesh and mathutils importable)
import bmesh
import numpy as np
from bpy_extras import anim_utils
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))

import dataclasses  # noqa: E402

from aoe3_blender_tools.core import blender_io, building, paint  # noqa: E402
from aoe3game import gr2_parts, gr2_write  # noqa: E402
from aoe3game.gr2_anim import animation_file, matrix_quat, slerp  # noqa: E402
from aoe3game.gr2_skin import quat_matrix  # noqa: E402

UPM = gr2_write.STOCK_BASIS["units_per_meter"]
# Blender (x right, y back... z up, metres) to the stock file axes: gr2_write.to_file, (-x, z, -y)
AXES = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
DENSITY = 1800.0          # kg per cubic metre, masonry
KICK_FRAMES = 7           # the start's carried frames (0.1 s at 60 a second)
REST_SPEED = 0.02         # m/s: no vertex of any piece faster than this is "at rest"
FRICTION = 0.6
BASE_KICK, TOP_KICK = 0.3, 0.3   # the start's outward speed, per metre from the axis, at the base and the top
TILT = 60.0               # degrees a second: each piece tips outward about its lower outer edge
Z_STRETCH = 1.8          # heights count this much more in the cut: flatter pieces
CALM = (3.5, 4.5)         # simulated seconds: the damping rises between them (the last pieces creep)
MAX_SPEEDUP = 2.0         # the clip plays the simulation at most this much faster than real time


# --------------------------------------------------------------------------------------------------
# The cut


def islands(bm):
    """The building's connected parts: lists of faces sharing edges."""
    bm.faces.ensure_lookup_table()
    seen, out = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, comp = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            comp.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        out.append(comp)
    return out


def hull(points):
    """A closed convex hull (bmesh) of points, its normals outward; None when it has no volume."""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in points]
    res = bmesh.ops.convex_hull(bm, input=vs, use_existing_faces=False)
    junk = list({g for g in res["geom_interior"] + res["geom_unused"] if isinstance(g, bmesh.types.BMVert)})
    if junk:
        bmesh.ops.delete(bm, geom=junk, context="VERTS")
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    if len(bm.faces) < 4:
        bm.free()
        return None
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    vol = bm.calc_volume(signed=False)
    if vol < 1e-3:
        bm.free()
        return None
    return bm


def hull_planes(bm):
    return [(np.array(f.verts[0].co), np.array(f.normal)) for f in bm.faces]


def inside(planes, p, eps=1e-6):
    return all(float(n @ (p - c)) <= eps for c, n in planes)


def seeds_in(hulls, n, rng, lo, hi):
    """n points drawn uniformly in the union of the hulls (rejection in the bounding box)."""
    planes = [hull_planes(h) for h in hulls]
    out, tries = [], 0
    while len(out) < n:
        tries += 1
        if tries > 200000:
            raise RuntimeError("no room for the seeds")
        p = lo + rng.random(3) * (hi - lo)
        if any(inside(pl, p) for pl in planes):
            out.append(p)
    return np.array(out)


def cell_planes(seeds, i):
    """The half-spaces of seed i's Voronoi cell: (a point on the plane, its normal pointing away). The
    distance is measured with heights stretched by Z_STRETCH, so the cells are flatter than they are
    wide (courses of masonry, which fall rather than stand); its bisectors are still planes, through
    the midpoints, with the normal S^2 (s_j - s_i)."""
    out = []
    s2 = np.array([1.0, 1.0, Z_STRETCH ** 2])
    for j, s in enumerate(seeds):
        if j != i:
            d = (s - seeds[i]) * s2
            out.append(((seeds[i] + s) / 2.0, d / np.linalg.norm(d)))
    return out


def clip(bm, planes, fill=False, cap=None):
    """Clip a bmesh to the half-spaces in place; with `fill`, close each cut (the mesh is a convex
    hull, so its only open loop is the cut) and mark the new faces in the int layer `cap`."""
    for co, no in planes:
        if not bm.verts:
            return
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5,
                               plane_co=Vector(co), plane_no=Vector(no), clear_outer=True)
        if fill and bm.verts:
            edges = [e for e in bm.edges if e.is_boundary]
            if edges:
                for f in bmesh.ops.holes_fill(bm, edges=edges, sides=0)["faces"]:
                    f[cap] = 1


def region_uv_box(model, name):
    """(u0, v0, u1, v1) of an atlas region in Blender's UVs (v up), a little inside its edges."""
    a = model.atlas
    if name not in a:
        name = max(a.regions, key=lambda r: a.regions[r].world_w * a.regions[r].world_h)
    r = a[name]
    pad = 2.0
    u0, u1 = (r.x + pad) / a.size, (r.x + r.w - pad) / a.size
    v0, v1 = 1.0 - (r.y + r.h - pad) / a.size, 1.0 - (r.y + pad) / a.size
    return u0, v0, u1, v1, r.world_w, r.world_h


def triangles_of(bm, uv_layer, cap_layer=None, cap_box=None):
    """Triangles of a bmesh: positions (T x 3 x 3), uvs (T x 3 x 2), normals (T x 3), cap flags.
    Cap faces get UVs projected on their plane into `cap_box` (1 m = 1 m of the region, squeezed to fit)."""
    if cap_layer is not None and cap_box is not None:
        u0, v0, u1, v1, ww, wh = cap_box
        for f in bm.faces:
            if not f[cap_layer]:
                continue
            n = np.array(f.normal)
            e1 = np.cross(n, [0.0, 0.0, 1.0])
            if np.linalg.norm(e1) < 1e-3:
                e1 = np.array([1.0, 0.0, 0.0])
            e1 /= np.linalg.norm(e1)
            e2 = np.cross(n, e1)
            pts = np.array([[np.array(l.vert.co) @ e1, np.array(l.vert.co) @ e2] for l in f.loops])
            pts -= pts.min(0)
            ext = np.maximum(pts.max(0), [ww, wh])
            for l, (a, b) in zip(f.loops, pts):
                l[uv_layer].uv = (u0 + a / ext[0] * (u1 - u0), v0 + b / ext[1] * (v1 - v0))
    tri = bmesh.ops.triangulate(bm, faces=bm.faces[:])
    del tri
    P, U, N, C = [], [], [], []
    for f in bm.faces:
        p = [np.array(l.vert.co) for l in f.loops]
        area = np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) / 2
        if area < 1e-7:
            continue
        P.append(p)
        U.append([tuple(l[uv_layer].uv) for l in f.loops])
        N.append(np.array(f.normal))
        C.append(bool(f[cap_layer]) if cap_layer is not None else False)
    return np.array(P).reshape(-1, 3, 3), np.array(U).reshape(-1, 3, 2), np.array(N).reshape(-1, 3), C


def fracture(obj, model, pieces, seed):
    """[{"positions" T x 3 x 3, "uvs", "normals", "cap"}] per piece (Blender metres, object space),
    and the seeds."""
    base = bmesh.new()
    base.from_mesh(obj.data)
    bmesh.ops.remove_doubles(base, verts=base.verts[:], dist=1e-5)
    uv = base.loops.layers.uv.active
    parts = islands(base)
    hulls = []
    for comp in parts:
        pts = {tuple(round(c, 6) for c in v.co) for f in comp for v in f.verts}
        h = hull([Vector(p) for p in pts])
        if h is not None:
            hulls.append(h)
    co = np.array([v.co for v in base.verts])
    rng = np.random.default_rng(seed)
    seeds = seeds_in(hulls, pieces, rng, co.min(0), co.max(0))
    cap_box = region_uv_box(model, "plinth")
    out = []
    for i in range(len(seeds)):
        planes = cell_planes(seeds, i)
        surf = base.copy()
        clip(surf, planes)
        P, U, N, _ = triangles_of(surf, surf.loops.layers.uv.active)
        surf.free()
        caps_P, caps_U, caps_N = [], [], []
        for h in hulls:
            hb = h.copy()
            cap = hb.faces.layers.int.new("cap")
            uvl = hb.loops.layers.uv.new("UVMap")
            clip(hb, planes, fill=True, cap=cap)
            if hb.faces:
                bmesh.ops.delete(hb, geom=[f for f in hb.faces if not f[cap]], context="FACES_ONLY")
                p, u, n, _ = triangles_of(hb, uvl, cap, cap_box)
                caps_P.append(p)
                caps_U.append(u)
                caps_N.append(n)
            hb.free()
        cp = np.concatenate(caps_P) if caps_P else np.zeros((0, 3, 3))
        cu = np.concatenate(caps_U) if caps_U else np.zeros((0, 3, 2))
        cn = np.concatenate(caps_N) if caps_N else np.zeros((0, 3))
        if not len(P) and not len(cp):
            continue
        out.append({"positions": np.concatenate([P, cp]), "uvs": np.concatenate([U, cu]),
                    "normals": np.concatenate([N, cn]),
                    "cap": np.r_[np.zeros(len(P), bool), np.ones(len(cp), bool)]})
    for h in hulls:
        h.free()
    base.free()
    return out, seeds, len(hulls)


# --------------------------------------------------------------------------------------------------
# Blender objects and the simulation


def piece_objects(pieces, material, collection):
    objs = []
    for k, pc in enumerate(pieces):
        P = pc["positions"].reshape(-1, 3)
        tri_area = np.linalg.norm(np.cross(pc["positions"][:, 1] - pc["positions"][:, 0],
                                           pc["positions"][:, 2] - pc["positions"][:, 0]), axis=1)
        centre = (pc["positions"].mean(1) * tri_area[:, None]).sum(0) / tri_area.sum()
        pc["centre"] = centre
        me = bpy.data.meshes.new(f"debris_{k:02d}")
        me.from_pydata([tuple(p - centre) for p in P], [], [(3 * t, 3 * t + 1, 3 * t + 2) for t in range(len(pc["positions"]))])
        uvl = me.uv_layers.new(name="UVMap")
        uvl.data.foreach_set("uv", pc["uvs"].reshape(-1).astype(np.float32))
        me.materials.append(material)
        me.validate()
        me.update()
        ob = bpy.data.objects.new(f"debris_{k:02d}", me)
        ob.location = Vector(centre)
        collection.objects.link(ob)
        objs.append(ob)
    return objs


def hull_volume(points):
    h = hull([Vector(p) for p in points])
    if h is None:
        return 0.01
    v = h.calc_volume(signed=False)
    h.free()
    return v


def simulate(objs, pieces, frames, fps, kick, seed):
    sc = bpy.context.scene
    sc.render.fps = fps
    sc.frame_start, sc.frame_end = 1, frames
    with bpy.context.temp_override(scene=sc):
        bpy.ops.rigidbody.world_add()
    rbw = sc.rigidbody_world
    rbw.substeps_per_frame = 10
    rbw.solver_iterations = 30
    rbw.point_cache.frame_start, rbw.point_cache.frame_end = 1, frames
    gme = bpy.data.meshes.new("Ground")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(80.0, 80.0, 2.0), verts=bm.verts[:])
    bm.to_mesh(gme)
    bm.free()
    ground = bpy.data.objects.new("Ground", gme)
    ground.location = (0.0, 0.0, -1.0)      # a BOX shape is centred on the origin: the mesh must be too
    sc.collection.objects.link(ground)
    every = objs + [ground]
    with bpy.context.temp_override(scene=sc, object=objs[0], active_object=objs[0], selected_objects=objs,
                                   selected_editable_objects=objs):
        bpy.ops.rigidbody.objects_add(type="ACTIVE")
    with bpy.context.temp_override(scene=sc, object=ground, active_object=ground, selected_objects=[ground],
                                   selected_editable_objects=[ground]):
        bpy.ops.rigidbody.objects_add(type="PASSIVE")
    ground.rigid_body.collision_shape = "BOX"
    for ob in every:
        rb = ob.rigid_body
        rb.friction = FRICTION
        rb.restitution = 0.05
        rb.use_margin = True
        rb.collision_margin = 0.0 if ob is ground else 0.01
    for ob, pc in zip(objs, pieces):
        rb = ob.rigid_body
        rb.collision_shape = "CONVEX_HULL"
        rb.mass = DENSITY * hull_volume(pc["positions"].reshape(-1, 3))
    # The start: every piece is carried (kinematic) for KICK_FRAMES frames, then let go and Bullet
    # carries its speed on. The carry spreads the pieces out level from the building's axis (nearer
    # pieces slower, so neighbours part rather than run into each other), tips each outward about its
    # lower outer edge and turns it a little about the vertical, from the seed. Split impulses keep
    # any small overlap from throwing pieces.
    rbw.use_split_impulse = True
    rng = np.random.default_rng(seed + 7919)
    centre = np.mean([pc["centre"] for pc in pieces], axis=0)
    dt = (KICK_FRAMES - 1) / fps
    top = max(float(pc["positions"][..., 2].max()) for pc in pieces)
    for ob, pc in zip(objs, pieces):
        c = pc["centre"]
        d = c - centre
        d[2] = 0.0
        if np.linalg.norm(d) < 0.3:                                    # a piece on the axis: any side
            ang = rng.random() * 2 * math.pi
            d = 0.3 * np.array([math.cos(ang), math.sin(ang), 0.0])
        out = d / np.linalg.norm(d)
        up = c[2] / top                                                # 0 at the base, 1 at the top
        v = kick * (BASE_KICK - (BASE_KICK - TOP_KICK) * up) * d          # metres a second
        spin = kick * np.radians(30.0) * (rng.random() - 0.5)          # about the vertical
        # the tilt: the piece tips outward about its lower outer edge (walls fall away from the house)
        P = pc["positions"].reshape(-1, 3)
        pivot = c + out * float(((P - c) @ out).max())
        pivot[2] = float(P[:, 2].min())
        axis = Vector(np.cross([0.0, 0.0, 1.0], out))
        tilt = kick * np.radians(TILT) * (0.5 + rng.random())         # radians a second
        ob.rigid_body.kinematic = True
        ob.rigid_body.keyframe_insert("kinematic", frame=1)
        for f in range(KICK_FRAMES):
            t = f / fps
            R = Matrix.Rotation(tilt * t, 3, axis) @ Matrix.Rotation(spin * t, 3, "Z")
            ob.location = Vector(pivot) + Matrix.Rotation(tilt * t, 3, axis) @ Vector(c - pivot) + Vector(v * t)
            ob.rotation_euler = R.to_euler()
            ob.keyframe_insert("location", frame=1 + f)
            ob.keyframe_insert("rotation_euler", frame=1 + f)
        ob.rigid_body.kinematic = False
        ob.rigid_body.keyframe_insert("kinematic", frame=KICK_FRAMES + 1)
        # the end: rubble's friction and damping (rising once most has fallen, CALM), and Bullet's sleep
        # for what has stopped (no jitter)
        rb = ob.rigid_body
        for t, lin, ang in ((0.0, 0.3, 0.5), (CALM[0], 0.3, 0.5), (CALM[1], 0.9, 0.95)):
            rb.linear_damping, rb.angular_damping = lin, ang
            rb.keyframe_insert("linear_damping", frame=1 + int(round(t * fps)))
            rb.keyframe_insert("angular_damping", frame=1 + int(round(t * fps)))
        rb.use_deactivation = True
        rb.deactivate_linear_velocity, rb.deactivate_angular_velocity = 0.3, 0.4
        cb = anim_utils.action_get_channelbag_for_slot(ob.animation_data.action, ob.animation_data.action_slot)
        for fc in cb.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT" if fc.data_path.endswith("kinematic") else "LINEAR"
    mats = np.zeros((len(objs), frames, 4, 4))
    for f in range(1, frames + 1):
        sc.frame_set(f)
        for k, ob in enumerate(objs):
            mats[k, f - 1] = np.array(ob.matrix_world)
    return mats


def vertex_speeds(pieces, mats, fps):
    """The fastest vertex of all pieces between each two frames (m/s)."""
    sp = np.zeros(mats.shape[1] - 1)
    for k, pc in enumerate(pieces):
        P = pc["positions"].reshape(-1, 3) - pc["centre"]
        W = np.einsum("fij,vj->fvi", mats[k, :, :3, :3], P) + mats[k, :, None, :3, 3]
        sp = np.maximum(sp, np.linalg.norm(np.diff(W, axis=0), axis=2).max(1) * fps)
    return sp


def retime(pieces, mats, fps, duration):
    """The clip from the simulation: the simulation runs until every piece rests (no vertex faster
    than REST_SPEED from then on); when that is later than the clip's last 0.4 s, the clip plays it
    faster, evenly (at most MAX_SPEEDUP times), so that it ends at rest. Returns the clip's matrices
    (pieces x frames x 4 x 4), the speed-up and the simulated time of rest."""
    sp = vertex_speeds(pieces, mats, fps)
    moving = np.nonzero(sp > REST_SPEED)[0]
    rest = float((moving[-1] + 1) / fps) if len(moving) else 0.0
    factor = min(MAX_SPEEDUP, max(1.0, rest / max(duration - 0.4, 0.1)))
    n = int(round(duration * fps)) + 1
    out = np.zeros((len(pieces), n, 4, 4))
    last = mats.shape[1] - 1
    for f in range(n):
        s = min(f * factor, last)
        a = int(math.floor(s))
        b = min(a + 1, last)
        u = s - a
        for k in range(len(pieces)):
            m = np.eye(4)
            m[:3, 3] = (1 - u) * mats[k, a, :3, 3] + u * mats[k, b, :3, 3]
            q = slerp(matrix_quat(mats[k, a, :3, :3]), matrix_quat(mats[k, b, :3, :3]), u)
            m[:3, :3] = quat_matrix(q)
            out[k, f] = m
    return out, factor, rest


def keep_above_ground(pieces, mats):
    """Lift a piece at a frame where a vertex of it is under the ground (Bullet lets a piece sink a
    few centimetres for a frame or two where it is let go or lands). Returns the largest lift (m)."""
    worst = 0.0
    for k, pc in enumerate(pieces):
        P = pc["positions"].reshape(-1, 3) - pc["centre"]
        low = np.einsum("fj,vj->fv", mats[k, :, 2, :3], P).min(1) + mats[k, :, 2, 3]
        lift = np.maximum(0.0, -low)
        mats[k, :, 2, 3] += lift
        worst = max(worst, float(lift.max()))
    return worst


# --------------------------------------------------------------------------------------------------
# Baking


def to_file_frame(m):
    """A Blender world matrix (metres) in the stock file's axes and units (rigid)."""
    out = np.eye(4)
    out[:3, :3] = AXES @ m[:3, :3] @ AXES.T
    out[:3, 3] = UPM * (AXES @ m[:3, 3])
    return out


def game_files(out, name, obj, pieces, mats, attach, fps, duration):
    """The death model and clip (bytes written to `out`); returns their paths and the bone names."""
    positions, normals, uvs, tris = blender_io.game_mesh(obj)
    source = gr2_write.static_model(name, positions, normals, uvs, tris,
                                    texture=f"buildings\\destruction\\{name.lower()}",
                                    bump="shared\\flat_normal", bones=attach)
    material = gr2_parts.mesh_parts(source)[0]["materials"][0]
    bones = [("bone_main", -1, np.eye(4))]
    parts = []
    rest = []
    for k, pc in enumerate(pieces):
        w = np.eye(4)
        w[:3, 3] = UPM * (AXES @ pc["centre"])
        rest.append(w)
        bname = f"bone_debris_{k:02d}"
        bones.append((bname, 0, w))
        P = UPM * (pc["positions"].reshape(-1, 3) @ AXES.T)
        N = np.repeat(pc["normals"] @ AXES.T, 3, axis=0)
        T = np.arange(len(P)).reshape(-1, 3)
        g = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        flip = np.einsum("ij,ij->i", g, N[T[:, 0]]) < 0
        T[flip] = T[flip][:, ::-1]
        UV = pc["uvs"].reshape(-1, 2).copy()
        UV[:, 1] = 1.0 - UV[:, 1]
        parts.append({"name": f"debris_{k:02d}", "bone": bname, "positions": P, "normals": N, "uvs": UV,
                      "triangles": T, "materials": [material] * len(T)})
        assert gr2_parts.face_normals_ok(P, N, T) == 1.0
    # attach bones (flag, chimney smoke) ride on the piece nearest them
    att_rest, att_piece = [], []
    for aname, apos in attach:
        a = np.asarray(apos)
        near = min(range(len(pieces)), key=lambda k: np.min(np.linalg.norm(pieces[k]["positions"].reshape(-1, 3) - a,
                                                                            axis=1)))
        w = np.eye(4)
        w[:3, 3] = UPM * (AXES @ a)
        bones.append((aname, 0, w))
        att_rest.append(w)
        att_piece.append(near)
    model = gr2_parts.rigid_model(source, "bone_main", bones, parts, source_name=f"{name}_death_model")
    times = np.arange(mats.shape[1]) / fps
    tracks = []
    world = [[to_file_frame(mats[k, f]) for f in range(mats.shape[1])] for k in range(len(pieces))]
    for k in range(len(pieces)):
        tracks.append((f"bone_debris_{k:02d}", times, np.array([w[:3, 3] for w in world[k]]),
                       np.array([matrix_quat(w[:3, :3]) for w in world[k]])))
    for (aname, _), w0, k in zip(attach, att_rest, att_piece):
        fr = [world[k][f] @ np.linalg.inv(rest[k]) @ w0 for f in range(len(times))]
        tracks.append((aname, times, np.array([w[:3, 3] for w in fr]), np.array([matrix_quat(w[:3, :3]) for w in fr])))
    clip = animation_file(f"{name}_death", duration, "bone_main", tracks, accumulation=0, timestep=1.0 / fps)
    mpath = os.path.join(out, f"{name.lower()}_death_model.gr2")
    cpath = os.path.join(out, f"{name.lower()}_death.gr2")
    with open(mpath, "wb") as f:
        f.write(model)
    with open(cpath, "wb") as f:
        f.write(clip)
    return mpath, cpath, [b[0] for b in bones]


def blender_bake(pieces, mats, objs, material, fps):
    """An Armature (bone_main and one bone_debris_NN per piece), one mesh skinned whole per piece, and
    an action "Death" keyed on every frame. Returns the rig, the mesh and the largest gap (metres)
    between the armature's mesh and the simulated pieces at four frames."""
    sc = bpy.context.scene
    arm = bpy.data.armatures.new("bone_main")
    rig = bpy.data.objects.new("Destruction", arm)
    sc.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    if True:
        bpy.ops.object.mode_set(mode="EDIT")
        main = arm.edit_bones.new("bone_main")
        main.head, main.tail = (0.0, 0.0, 0.0), (0.0, 0.5, 0.0)
        for k, pc in enumerate(pieces):
            b = arm.edit_bones.new(f"bone_debris_{k:02d}")
            c = Vector(pc["centre"])
            b.head, b.tail = c, c + Vector((0.0, 0.3, 0.0))     # along +Y, roll 0: its frame is a translation
            b.parent = main
        bpy.ops.object.mode_set(mode="OBJECT")
    # one mesh, every piece in place, one vertex group each
    verts, faces, uvs, groups = [], [], [], []
    for k, pc in enumerate(pieces):
        P = pc["positions"].reshape(-1, 3)
        base = len(verts)
        verts += [tuple(p) for p in P]
        faces += [(base + 3 * t, base + 3 * t + 1, base + 3 * t + 2) for t in range(len(pc["positions"]))]
        uvs.append(pc["uvs"].reshape(-1))
        groups.append((base, len(P)))
    me = bpy.data.meshes.new("Destruction_mesh")
    me.from_pydata(verts, [], faces)
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.concatenate(uvs).astype(np.float32))
    me.materials.append(material)
    me.update()
    mob = bpy.data.objects.new("Destruction_mesh", me)
    sc.collection.objects.link(mob)
    for k, (start, count) in enumerate(groups):
        vg = mob.vertex_groups.new(name=f"bone_debris_{k:02d}")
        vg.add(list(range(start, start + count)), 1.0, "REPLACE")
    mob.parent = rig
    mod = mob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    # the action: per bone, location and rotation (its rest frame is a translation to its centre)
    act = bpy.data.actions.new("Death")
    rig.animation_data_create()
    rig.animation_data.action = act
    slot = rig.animation_data.action_slot or act.slots.new(id_type="OBJECT", name=rig.name)
    rig.animation_data.action_slot = slot
    cb = anim_utils.action_ensure_channelbag_for_slot(act, slot)
    n = mats.shape[1]
    frames = np.arange(1, n + 1, dtype=np.float64)
    for k, pc in enumerate(pieces):
        pb = rig.pose.bones[f"bone_debris_{k:02d}"]
        pb.rotation_mode = "QUATERNION"
        c = pc["centre"]
        loc = mats[k, :, :3, 3] - c
        q = np.array([Matrix(mats[k, f, :3, :3].tolist()).to_quaternion()[:] for f in range(n)])  # w x y z
        for i in range(1, n):
            if q[i] @ q[i - 1] < 0:
                q[i] = -q[i]
        path = f'pose.bones["{pb.name}"]'
        for prop, data in (("location", loc), ("rotation_quaternion", q)):
            for j in range(data.shape[1]):
                fc = cb.fcurves.new(f"{path}.{prop}", index=j, group_name=pb.name)
                fc.keyframe_points.add(n)
                fc.keyframe_points.foreach_set("co", np.c_[frames, data[:, j]].ravel().astype(np.float32))
                fc.keyframe_points.foreach_set("interpolation", [1] * n)     # LINEAR
                fc.update()
    # compare: the armature's mesh against the pieces as simulated
    for ob in objs:
        ob.hide_viewport = True
    worst = 0.0
    for f in (1, n // 3, 2 * n // 3, n):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = mob.evaluated_get(dg)
        tmp = ev.to_mesh()
        got = np.empty(len(tmp.vertices) * 3, np.float32)
        tmp.vertices.foreach_get("co", got)
        ev.to_mesh_clear()
        got = got.reshape(-1, 3) @ np.array(mob.matrix_world)[:3, :3].T + np.array(mob.matrix_world)[:3, 3]
        want = []
        for k, pc in enumerate(pieces):
            P = pc["positions"].reshape(-1, 3) - pc["centre"]
            m = mats[k, f - 1]
            want.append(P @ m[:3, :3].T + m[:3, 3])
        worst = max(worst, float(np.abs(got - np.concatenate(want)).max()))
    return rig, mob, worst


# --------------------------------------------------------------------------------------------------
# Pictures


def stills(out, name, objs, pieces, obj, size=(1400, 700)):
    """`<name>-pieces-exploded.png`: the intact building beside its pieces pushed apart from its
    centre, each piece in its own colour (Workbench, random colours)."""
    sc = bpy.context.scene
    sc.frame_set(1)
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.image_settings.media_type = "IMAGE"
    sc.render.image_settings.file_format = "PNG"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.show_object_outline = True
    sc.world = sc.world or bpy.data.worlds.new("World")
    sc.render.film_transparent = False
    # the rigid body world would move them: drop it for the stills
    if sc.rigidbody_world:
        with bpy.context.temp_override(scene=sc):
            bpy.ops.rigidbody.world_remove()
    ground = bpy.data.objects.get("Ground")
    if ground:
        ground.hide_render = True
    centre = np.mean([pc["centre"] for pc in pieces], axis=0)
    shift = 9.0
    for ob, pc in zip(objs, pieces):
        ob.animation_data_clear()                     # the start's keys would put them back
        ob.hide_viewport = ob.hide_render = False
        d = pc["centre"] - centre
        ob.location = Vector(pc["centre"] + 0.9 * d + np.array([shift, 0.0, 0.0]))
        ob.rotation_euler = (0.0, 0.0, 0.0)
    intact = obj.copy()
    intact.data = obj.data
    sc.collection.objects.link(intact)
    intact.location = (-shift, 0.0, 0.0)
    obj.hide_render = True
    for o in bpy.data.objects:
        if o.name.startswith("Destruction"):
            o.hide_render = True
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 44.0
    target = Vector((1.5, 0.0, 2.0))
    eye = target + Vector((14.0, -40.0, 22.0))
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam
    paths = []
    sh.color_type = "RANDOM"
    intact.hide_render = False
    p = os.path.join(out, f"{name.lower()}-pieces-exploded.png")
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    paths.append(p)
    sh.color_type = "TEXTURE"
    p = os.path.join(out, f"{name.lower()}-pieces-exploded-textured.png")
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    paths.append(p)
    return paths


# --------------------------------------------------------------------------------------------------


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--preset", default="COLONIAL_HOUSE")
    ap.add_argument("--detail", default="MEDIUM")
    ap.add_argument("--pieces", type=int, default=12)
    ap.add_argument("--seed", type=int, default=4)
    ap.add_argument("--duration", type=float, default=4.0)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--kick", type=float, default=1.0, help="the outward push at the start, about 1 m/s at 1 (0: none)")
    ap.add_argument("--simulate", type=float, default=10.0, help="seconds simulated (the clip is taken from them)")
    ap.add_argument("--blend", action="store_true", help="also bake to a Blender Armature and save a .blend")
    ap.add_argument("--stills", action="store_true", help="render the pieces pushed apart")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    stats = {"preset": args.preset, "detail": args.detail, "seed": args.seed, "pieces_asked": args.pieces,
             "duration_s": args.duration, "fps": args.fps, "kick": args.kick,
             "simulate": args.simulate}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    p = dataclasses.replace(building.PRESETS[args.preset], detail=args.detail)
    model = building.build(p)
    obj = blender_io.create_object(model, paint.paint(model))
    name = p.name
    stats["building_triangles"] = len(blender_io.game_mesh(obj)[3])
    attach = blender_io.game_bones(obj)
    t0 = time.perf_counter()
    pieces, seeds, nh = fracture(obj, model, args.pieces, args.seed)
    stats["cut_s"] = round(time.perf_counter() - t0, 2)
    stats["solid_parts"] = nh
    stats["pieces"] = len(pieces)
    stats["piece_triangles"] = [int(len(pc["positions"])) for pc in pieces]
    stats["triangles"] = int(sum(stats["piece_triangles"]))
    stats["interior_triangles"] = int(sum(int(pc["cap"].sum()) for pc in pieces))
    col = bpy.context.scene.collection
    objs = piece_objects(pieces, obj.data.materials[0], col)
    sim_frames = int(round(args.simulate * args.fps)) + 1
    t0 = time.perf_counter()
    sim = simulate(objs, pieces, sim_frames, args.fps, args.kick, args.seed)
    stats["simulate_s"] = round(time.perf_counter() - t0, 2)
    stats["simulated_s"] = args.simulate
    mats, factor, rest = retime(pieces, sim, args.fps, args.duration)
    stats["lifted_m"] = round(keep_above_ground(pieces, mats), 4)
    frames = mats.shape[1]
    stats["sim_rest_s"] = round(rest, 3)
    stats["speedup"] = round(factor, 3)
    np.save(os.path.join(args.out, "matrices.npy"), mats)
    # what the simulation did: lowest vertex at any frame, the last second's motion
    low, last_move = math.inf, 0.0
    for k, pc in enumerate(pieces):
        P = pc["positions"].reshape(-1, 3) - pc["centre"]
        for f in range(frames):
            m = mats[k, f]
            q = P @ m[:3, :3].T + m[:3, 3]
            low = min(low, float(q[:, 2].min()))
        a = P @ mats[k, -2, :3, :3].T + mats[k, -2, :3, 3]
        b = P @ mats[k, -1, :3, :3].T + mats[k, -1, :3, 3]
        last_move = max(last_move, float(np.linalg.norm(a - b, axis=1).max()) * args.fps)
    speeds = vertex_speeds(pieces, mats, args.fps)
    moving = np.nonzero(speeds > 0.05)[0]
    stats["still_from_s"] = round(float((moving[-1] + 1) / args.fps) if len(moving) else 0.0, 3)
    stats["lowest_vertex_m"] = round(low, 4)
    stats["last_frame_speed_m_s"] = round(last_move, 4)
    hz = max(float(pc["positions"][..., 2].max()) for pc in pieces)
    end_top = max(float(((pc["positions"].reshape(-1, 3) - pc["centre"]) @ mats[k, -1, 2, :3]).max() + mats[k, -1, 2, 3])
                  for k, pc in enumerate(pieces))
    stats["height_kept"] = round(end_top / hz, 3)       # the pile's top against the building's
    stats["travel_m"] = round(float(max(np.linalg.norm(mats[k, -1, :3, 3] - mats[k, 0, :3, 3])
                                        for k in range(len(pieces)))), 2)
    t0 = time.perf_counter()
    mpath, cpath, bones = game_files(args.out, name, obj, pieces, mats, attach, args.fps, args.duration)
    stats["gr2_bake_s"] = round(time.perf_counter() - t0, 2)
    stats["bones"] = len(bones)
    stats["bone_names"] = bones
    with open(cpath, "rb") as f:
        stats["clip_sha256"] = hashlib.sha256(f.read()).hexdigest()
    with open(mpath, "rb") as f:
        stats["model_sha256"] = hashlib.sha256(f.read()).hexdigest()
    job = {"fps": args.fps, "ground": 0.0,
           "actors": {"building": {"model": os.path.basename(mpath), "rig": "bare", "parts": "meshes"}},
           "clips": {"death": {"anims": {"building": os.path.basename(cpath)}, "duration": args.duration,
                               "death": True, "loop": False}}}
    with open(os.path.join(args.out, "job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, indent=1)
    if args.blend:
        t0 = time.perf_counter()
        _rig, _mob, gap = blender_bake(pieces, mats, objs, obj.data.materials[0], args.fps)
        stats["blender_bake_s"] = round(time.perf_counter() - t0, 2)
        stats["blender_bake_gap_m"] = gap
    if args.stills:
        stats["stills"] = stills(args.out, name, objs, pieces, obj)
    if args.blend:
        # leave only what a modder would export: the armature, its mesh and the action
        for o in list(bpy.data.objects):
            if o.name.startswith("debris_") or o.name in ("Ground", "Cam") or o.type == "EMPTY" or (
                    o is not obj and o.type == "MESH" and o.data is obj.data):
                bpy.data.objects.remove(o)
        if bpy.context.scene.rigidbody_world:
            with bpy.context.temp_override(scene=bpy.context.scene):
                bpy.ops.rigidbody.world_remove()
        obj.hide_viewport = obj.hide_render = True
        for o in bpy.data.objects:
            if o.name.startswith("Destruction"):
                o.hide_viewport = o.hide_render = False
        bpy.context.scene.frame_set(1)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.path.abspath(args.out), f"{name.lower()}_death.blend"))
    with open(os.path.join(args.out, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1)
    print(json.dumps({k: v for k, v in stats.items() if k not in ("bone_names", "piece_triangles")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
