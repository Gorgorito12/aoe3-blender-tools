# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage B0 prototype of a building's destruction: a generated building cut into rigid pieces, the
collapse timed and laid down as a pile (or simulated with Blender's rigid bodies), and the motion
baked onto bones. Only for the pictures of the proposal; the tool itself (an add-on operator, its
panel, the studio entry and the tests) comes after approval.

    venv\\Scripts\\python -I prototypes/destruction_b0.py --out <folder> [--preset COLONIAL_HOUSE]
        [--detail MEDIUM] [--pieces 12] [--seed 4] [--duration 4.0] [--fps 60] [--kick 1.0]
        [--method pile|physics] [--simulate 10] [--blend] [--stills]

What it does, all headless and with nothing downloaded:
1. **Cut.** The building's solid is the convex hull of each connected part (walls, roof, chimney...);
   a part big enough is a shell WALL metres thick round an empty inside, as a house is. That shell
   is cut wall by wall (PANELS): each face of it (a wall, the floor, a gable slope) is a panel, the
   space where that face is the nearest outside, parted from the others by mitre planes; seeds
   (numpy, by --seed) fall in each panel by its share of the area, and each seed's Voronoi cell
   within its panel (heights counted Z_STRETCH times: courses) is a piece. A building with no
   shell is cut by plain Voronoi cells. The building's faces are clipped to each cell with bmesh's
   bisect (UVs interpolated by Blender). The insides are the cut faces through each part's solid
   and the shell's inner faces, with the building's material and UVs on the middle of the darkest
   even region of its own texture (a dark core); where two parts' solids overlap, only the bigger
   one keeps the inside there (no faces drawn over each other).
2. **Collapse** (--method pile, the default; `pile`): nothing moves for DELAY seconds; the pieces
   standing on the ground give way round the building in turn, and each piece above goes just
   after the pieces it rests on; each falls as a body falls, the walls turning about their own line,
   outward or into the house; where each comes to lie is chosen before it moves (the lowest pose
   among a few turns and places, set down on the ground or on the pieces already down) within the
   footprint and MARGIN metres more; it lands with a short rock and lies still, the last by
   LAND_BY. No solver: nothing can stand, fly away or creep, but pieces are kept apart only at their
   corners (an edge can still cross another piece, and a piece can pass through another on its way
   down). --method physics uses Bullet's rigid bodies instead (`simulate`, kept to compare: on
   this house the pieces scatter several metres and are still moving at 4 s).
3. **Bake.** (a) The game's form: `<name>_death_model.gr2`, a skeleton `bone_main` with one
   `bone_debris_NN` per piece (one level deep, as the stock buildings) and the attach bones, each
   piece a rigid mesh bound whole to its bone (aoe3game/gr2_parts.rigid_model); and
   `<name>_death.gr2`, the clip (aoe3game/gr2_anim.animation_file: tracks sorted by name, one group
   named bone_main, no root accumulation). (b) With --blend, Blender's form: an Armature with the
   same bones, one mesh whose pieces each have one vertex group at weight 1, and an action "Death"
   keyed on every frame; the armature's pose is compared with the collapse at four frames.
4. Writes `job.json` for tools/check_anim.py (death per piece, the clip's length, speeds) and
   `stats.json` (pieces, triangles, bones, times, when it moves and rests, how far beyond the
   footprint, how deep pieces overlap by their convex hulls).

The same seed and options give the same files.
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
# The timed pile (the default method)
DELAY, GROUND_SPAN = 0.3, 1.0   # seconds: nothing; then what stands on the ground goes round the house
FOLLOW, JITTER = 0.15, 0.1       # seconds: a piece goes this long after what holds it; jitter
PILE_TOP = 0.75           # share of the building's height a pose may not top (unless nothing else fits)
LAND_BY = 3.1             # seconds: the schedule is pressed together so the last piece lands by then
TIP_TIME = 1.0            # seconds at least for a piece to tip over (a toppling wall is not instant)
TIP_RANGE = (0.0, 96.0)   # degrees a wall piece may end turned (the lowest pose wins)
TUMBLE = 60.0             # degrees at most a middle piece ends tumbled
TURNS = 13                # turns tried for each piece's resting pose
SPIN = 12.0               # degrees at most about the vertical
DRIFT = 1.0               # metres at most a piece moves outward besides its turn
MARGIN = 2.0              # metres beyond the footprint a piece may reach
OUT_SHARE = 0.7           # the share of the wall pieces that fall outward (the others into the house)
ROCK = 2.5                # degrees of the rock as a piece lands
SLIDE, SLIDE_COST = 1.5, 0.6   # metres a piece may land aside of its path, and metres of height that
                               # one metre aside is worth (it prefers a lower place a little aside)
OFFSETS = np.array([[0.0, 0.0]] + [[math.cos(a), math.sin(a)] for a in np.radians(np.arange(0, 360, 45))]
                   + [[0.5 * math.cos(a), 0.5 * math.sin(a)] for a in np.radians(np.arange(22.5, 360, 45))])

# Blender (x right, y back... z up, metres) to the stock file axes: gr2_write.to_file, (-x, z, -y)
AXES = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
DENSITY = 1800.0          # kg per cubic metre, masonry
# The physics method (--method physics: Bullet's rigid bodies)
KICK_FRAMES = 7           # the start's carried frames (0.1 s at 60 a second)
SIM_DELAY, SIM_STAGGER, SIM_JITTER = 0.3, 1.0, 0.15   # seconds: nothing; the lowest to the highest let go
SIM_TILT = 60.0           # degrees a second: the outer pieces are let go tipping about their lower edge
SIM_PUSH = 0.15           # metres a second per metre from the axis: the outward slide they are let go with
SIM_OUT_SHARE = 0.7       # the share of the pieces that tip outward (the others into the house)
SIM_SPIN = 20.0           # degrees a second at most about the vertical
SHAPE = "CONVEX_HULL"     # Bullet's shape of a piece; MESH follows a hollow piece's own faces
SIM_MARGIN = 0.0          # Bullet's margin round a piece (a piece rests this far above what holds it)
REST_SPEED = 0.02         # m/s: no vertex of any piece faster than this is "at rest"
FRICTION = 0.9
Z_STRETCH = 1.8           # heights count this much more in the cut: flatter pieces
WALL = 0.5                # metres: a big part is a shell this thick round an empty inside
PANELS = True             # a hollow building is cut wall by wall (thin panels), not across its corners
CALM = (2.8, 3.5)         # simulated seconds: the damping rises between them (the last pieces creep)
DAMP = (0.3, 0.5)         # linear and angular damping while it comes down (rolling pieces roll less far)
SLEEP = (0.5, 0.6)        # m/s and rad/s under which Bullet lets a still piece sleep
MAX_SPEEDUP = 1.0         # the clip plays the simulation at most this much faster than real time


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


def polytope(planes, lo, hi):
    """The closed convex solid (bmesh, normals outward) of half-spaces, inside the box lo..hi;
    None when it is empty or flat."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(hi - lo), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=Vector((hi + lo) / 2.0), verts=bm.verts[:])
    cap = bm.faces.layers.int.new("cap")
    clip(bm, planes, fill=True, cap=cap)
    if len(bm.faces) < 4 or bm.calc_volume(signed=False) < 1e-2:
        bm.free()
        return None
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def solid_of(h, wall):
    """A part's solid: its hull, hollowed to a shell `wall` metres thick when it is big enough
    (every side over four walls): a house's walls stand round an empty inside, so what falls has
    somewhere to fall. (hull, inner hull or None, the hull's planes, the inner's planes)."""
    planes = hull_planes(h)
    co = np.array([v.co for v in h.verts])
    lo, hi = co.min(0), co.max(0)
    inner = None
    if wall > 0 and np.all(hi - lo > 4.0 * wall):
        inner = polytope([(c - n * wall, n) for c, n in planes], lo - 1.0, hi + 1.0)
    return {"hull": h, "inner": inner, "planes": planes, "inner_planes": hull_planes(inner) if inner else None}


def in_solid(sol, p, eps=1e-6):
    return inside(sol["planes"], p, eps) and not (sol["inner"] is not None and inside(sol["inner_planes"], p, -eps))


def seeds_in(solids, n, rng, lo, hi):
    """n points drawn uniformly in the union of the solids (rejection in the bounding box)."""
    out, tries = [], 0
    while len(out) < n:
        tries += 1
        if tries > 400000:
            raise RuntimeError("no room for the seeds")
        p = lo + rng.random(3) * (hi - lo)
        if any(in_solid(sol, p) for sol in solids):
            out.append(p)
    return np.array(out)


def unique_planes(sol):
    """The distinct face planes of a solid's hull: [(point, unit normal, area)]."""
    out = []
    for f in sol["hull"].faces:
        n = np.array(f.normal)
        c = np.array(f.verts[0].co)
        for q in out:
            if np.dot(q[1], n) > 0.999 and abs(float(q[1] @ (c - q[0]))) < 1e-3:
                q[2] += f.calc_area()
                break
        else:
            out.append([c, n, f.calc_area()])
    return [tuple(q) for q in out]


def panel_seeds(solids, shell, n, rng, lo, hi):
    """Seeds for a hollow building cut into panels: each face of the shell (a wall, the floor, a
    gable slope) is a panel, the part of space where that face is the nearest outside; its seeds,
    as many as its share of the area (one at least), lie in the shell within it. Returns the seeds
    and, for each, its face's index into the shell's distinct planes (kept on the shell)."""
    planes = unique_planes(shell)
    shell["panels"] = planes
    area = np.array([a for _c, _n, a in planes])
    count = np.maximum(1, np.round(n * area / area.sum())).astype(int)
    while count.sum() > n and (count > 1).any():
        count[np.argmax(np.where(count > 1, count, 0))] -= 1
    while count.sum() < n:
        count[np.argmax(area / count)] += 1
    seeds, faces = [], []
    for fi, want in enumerate(count):
        got, tries = 0, 0
        while got < want and tries < 200000:
            tries += 1
            p = lo + rng.random(3) * (hi - lo)
            if not in_solid(shell, p):
                continue
            if int(np.argmax([float(nn @ (p - c)) for c, nn, _a in planes])) != fi:
                continue
            seeds.append(p)
            faces.append(fi)
            got += 1
    return np.array(seeds), (shell, np.array(faces))


def panel_planes(seeds, faces, i):
    """The half-spaces of seed i's piece in a panel cut: the mitre planes that part its face's panel
    from the others (n_g - n_f) . x <= n_g . c_g - n_f . c_f, then the Voronoi cells among the seeds
    of the same face (heights counted Z_STRETCH times)."""
    shell, fidx = faces
    planes = shell["panels"]
    f = fidx[i]
    cf, nf, _a = planes[f]
    out = []
    for g, (cg, ng, _b) in enumerate(planes):
        if g == f:
            continue
        m = ng - nf
        L = float(np.linalg.norm(m))
        if L < 1e-6:
            continue
        dd = float(ng @ cg - nf @ cf)
        out.append((m * dd / (L * L), m / L))
    s2 = np.array([1.0, 1.0, Z_STRETCH ** 2])
    for j, sj in enumerate(seeds):
        if j != i and fidx[j] == f:
            d = (sj - seeds[i]) * s2
            out.append(((seeds[i] + sj) / 2.0, d / np.linalg.norm(d)))
    return out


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


def core_region(model, texture):
    """The atlas region the pieces' inside faces are drawn from: the darkest even one of the
    building's own texture (mean brightness plus twice its spread, lowest first; at least 0.5 m
    a side), so that a broken inside reads as a dark core in the building's own colours."""
    a = model.atlas
    tex = np.asarray(texture)[..., :3].astype(np.float64)
    f = tex.shape[0] / a.size
    best = None
    for name, r in a.regions.items():
        if r.world_w < 0.5 or r.world_h < 0.25:
            continue
        blk = tex[int(r.y * f):int((r.y + r.h) * f), int(r.x * f):int((r.x + r.w) * f)].reshape(-1, 3)
        if not len(blk):
            continue
        lum = blk @ [0.299, 0.587, 0.114]
        score = float(lum.mean() + 2.0 * lum.std())
        if best is None or score < best[0]:
            best = (score, name, blk.mean(0))
    return best[1], best[2]


def split_by(bm, planes):
    for c, n in planes:
        if not bm.verts:
            return
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5,
                               plane_co=Vector(c), plane_no=Vector(n))


def drop_inside(bm, solids):
    """Take out of `bm` (inside faces of one part) what lies within the other parts' solids, which
    draw their own inside there: two faces drawn over each other flicker. The faces are split along
    each solid's planes first, so each piece of them is wholly in or out."""
    for sol in solids:
        if not bm.verts:
            return
        h = sol["hull"]
        lo = np.array([min(v.co[i] for v in h.verts) for i in range(3)]) - 1e-4
        hi = np.array([max(v.co[i] for v in h.verts) for i in range(3)]) + 1e-4
        co = np.array([v.co for v in bm.verts])
        if np.any(co.max(0) < lo) or np.any(co.min(0) > hi):
            continue
        split_by(bm, sol["planes"])
        if sol["inner"] is not None:
            split_by(bm, sol["inner_planes"])
        gone = [f for f in bm.faces if in_solid(sol, np.array(f.calc_center_median()), eps=-1e-4)]
        if gone:
            bmesh.ops.delete(bm, geom=gone, context="FACES")


def region_uv_box(model, name, share=0.5):
    """(u0, v0, u1, v1, w, h) of the middle `share` of an atlas region in Blender's UVs (v up)."""
    a = model.atlas
    r = a[name]
    cx, cy = r.x + r.w / 2.0, r.y + r.h / 2.0
    hw, hh = r.w * share / 2.0, r.h * share / 2.0
    u0, u1 = (cx - hw) / a.size, (cx + hw) / a.size
    v0, v1 = 1.0 - (cy + hh) / a.size, 1.0 - (cy - hh) / a.size
    return u0, v0, u1, v1, r.world_w * share, r.world_h * share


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


def fracture(obj, model, pieces, seed, texture):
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
    hulls.sort(key=lambda h: -h.calc_volume(signed=False))      # the bigger part keeps a shared inside
    solids = [solid_of(h, WALL) for h in hulls]
    co = np.array([v.co for v in base.verts])
    rng = np.random.default_rng(seed)
    shell = next((sol for sol in solids if sol["inner"] is not None), None) if PANELS else None
    if shell is not None:
        seeds, faces = panel_seeds(solids, shell, pieces, rng, co.min(0), co.max(0))
    else:
        seeds, faces = seeds_in(solids, pieces, rng, co.min(0), co.max(0)), None
    core, _colour = core_region(model, texture)
    cap_box = region_uv_box(model, core)
    out = []
    for i in range(len(seeds)):
        planes = cell_planes(seeds, i) if faces is None else panel_planes(seeds, faces, i)
        surf = base.copy()
        clip(surf, planes)
        P, U, N, _ = triangles_of(surf, surf.loops.layers.uv.active)
        surf.free()
        caps_P, caps_U, caps_N = [], [], []
        for j, sol in enumerate(solids):
            for which in ("hull", "inner"):
                if sol[which] is None:
                    continue
                hb = sol[which].copy()
                cap = hb.faces.layers.int.get("cap") or hb.faces.layers.int.new("cap")
                uvl = hb.loops.layers.uv.new("UVMap")
                if which == "hull":                # the cut faces through the solid
                    clip(hb, planes, fill=True, cap=cap)
                    bmesh.ops.delete(hb, geom=[f for f in hb.faces if not f[cap]], context="FACES_ONLY")
                    if sol["inner"] is not None:   # not across the empty inside
                        drop_inside(hb, [{"hull": sol["inner"], "inner": None, "planes": sol["inner_planes"]}])
                else:                              # the shell's inner face, facing the empty inside
                    clip(hb, planes)
                    for f in hb.faces:
                        f[cap] = 1
                    bmesh.ops.reverse_faces(hb, faces=hb.faces[:])
                    hb.normal_update()
                drop_inside(hb, solids[:j])
                if hb.faces:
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
    for sol in solids:
        sol["hull"].free()
        if sol["inner"] is not None:
            sol["inner"].free()
    base.free()
    return out, seeds, sum(1 for sol in solids if sol["inner"] is not None)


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
        rb.collision_margin = 0.0 if ob is ground else SIM_MARGIN
    for ob, pc in zip(objs, pieces):
        rb = ob.rigid_body
        rb.collision_shape = SHAPE
        rb.mass = DENSITY * hull_volume(pc["positions"].reshape(-1, 3))
    # The start. Every piece is held (kinematic) where it stands, and let go in turn: nothing for
    # SIM_DELAY seconds, then the lowest pieces first and the highest SIM_STAGGER seconds later
    # (SIM_JITTER from the seed), so the walls give way before what they held comes down. In its
    # last KICK_FRAMES frames before it is let go a piece is carried into a tip about its lower
    # edge, outward or into the house (SIM_OUT_SHARE outward; SIM_TILT degrees a second, the most for
    # the outermost, none on the axis), a small outward slide (SIM_PUSH metres a second per metre
    # from the axis) and a slight turn about the vertical; Bullet carries that speed on and
    # gravity does the rest. Split impulses keep a small overlap from throwing a piece.
    rbw.use_split_impulse = True
    rng = np.random.default_rng(seed + 7919)
    centre = np.mean([pc["centre"] for pc in pieces], axis=0)
    top = max(float(pc["positions"][..., 2].max()) for pc in pieces)
    reach = max(float(np.linalg.norm((pc["centre"] - centre)[:2])) for pc in pieces) or 1.0
    for ob, pc in zip(objs, pieces):
        c = pc["centre"]
        P = pc["positions"].reshape(-1, 3)
        d = c - centre
        d[2] = 0.0
        if np.linalg.norm(d) < 1e-3:
            ang = rng.random() * 2 * math.pi
            d = np.array([math.cos(ang), math.sin(ang), 0.0]) * 1e-3
        out = d / np.linalg.norm(d)
        outer = float(np.linalg.norm(d)) / reach                     # 0 on the axis, 1 the outermost
        base = float(P[:, 2].min()) / top                             # 0 on the ground, 1 at the top
        r_out, r_jit, r_w, r_spin = rng.random(4)
        way = out if r_out < SIM_OUT_SHARE else -out
        pivot = c + way * float(((P - c) @ way).max())                # its lower edge on that side
        pivot[2] = float(P[:, 2].min())
        axis = Vector(np.cross([0.0, 0.0, 1.0], way))
        w = kick * np.radians(SIM_TILT) * outer * (0.6 + 0.8 * r_w)    # radians a second
        v = kick * SIM_PUSH * d                                       # metres a second
        spin = kick * np.radians(SIM_SPIN) * (r_spin - 0.5)
        rf = 1 + int(round((SIM_DELAY + SIM_STAGGER * base + SIM_JITTER * r_jit) * fps))
        ob.rigid_body.kinematic = True
        ob.rigid_body.keyframe_insert("kinematic", frame=1)
        ob.keyframe_insert("location", frame=1)
        ob.keyframe_insert("rotation_euler", frame=1)
        for f in range(KICK_FRAMES):
            t = f / fps
            R = Matrix.Rotation(w * t, 3, axis)
            ob.location = Vector(pivot) + R @ Vector(c - pivot) + Vector(v * t)
            ob.rotation_euler = (R @ Matrix.Rotation(spin * t, 3, "Z")).to_euler()
            ob.keyframe_insert("location", frame=max(2, rf - KICK_FRAMES + 1 + f))
            ob.keyframe_insert("rotation_euler", frame=max(2, rf - KICK_FRAMES + 1 + f))
        ob.rigid_body.kinematic = False
        ob.rigid_body.keyframe_insert("kinematic", frame=rf + 1)
        # the end: rubble's friction and damping (rising once most has fallen, CALM), and Bullet's sleep
        # for what has stopped (no jitter)
        rb = ob.rigid_body
        for t, lin, ang in ((0.0, DAMP[0], DAMP[1]), (CALM[0], DAMP[0], DAMP[1]), (CALM[1], 0.98, 0.99)):
            rb.linear_damping, rb.angular_damping = lin, ang
            rb.keyframe_insert("linear_damping", frame=1 + int(round(t * fps)))
            rb.keyframe_insert("angular_damping", frame=1 + int(round(t * fps)))
        rb.deactivate_linear_velocity, rb.deactivate_angular_velocity = SLEEP
        rb.use_deactivation = False            # no sleep while it comes down: a slow piece must not freeze
        rb.keyframe_insert("use_deactivation", frame=1)
        rb.use_deactivation = True
        rb.keyframe_insert("use_deactivation", frame=1 + int(round(CALM[0] * fps)))
        cb = anim_utils.action_get_channelbag_for_slot(ob.animation_data.action, ob.animation_data.action_slot)
        for fc in cb.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT" if fc.data_path.endswith(("kinematic", "use_deactivation")) else "LINEAR"
    mats = np.zeros((len(objs), frames, 4, 4))
    for f in range(1, frames + 1):
        sc.frame_set(f)
        for k, ob in enumerate(objs):
            mats[k, f - 1] = np.array(ob.matrix_world)
    return mats


# --------------------------------------------------------------------------------------------------
# The collapse as a timed pile (the default): no solver, so nothing can stand, fly or creep


def _rot(axis, angle):
    """3 x 3 rotation about a unit axis (radians)."""
    x, y, z = axis
    c, s = math.cos(angle), math.sin(angle)
    C = 1.0 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def surface_height(xy, tris, lowest=False):
    """The height of the highest of the triangles (T x 3 x 3) over each point (N x 2), -inf where
    none is; with `lowest`, of the lowest, +inf where none is."""
    out = np.full(len(xy), np.inf if lowest else -np.inf)
    if not len(tris) or not len(xy):
        return out
    lo, hi = xy.min(0), xy.max(0)                         # only the triangles over these points
    tris = tris[(tris[:, :, 0].max(1) >= lo[0]) & (tris[:, :, 0].min(1) <= hi[0]) &
                (tris[:, :, 1].max(1) >= lo[1]) & (tris[:, :, 1].min(1) <= hi[1])]
    if not len(tris):
        return out
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    v0, v1 = (b - a)[:, :2], (c - a)[:, :2]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) > 1e-9
    a, b, c, v0, v1, den = a[ok], b[ok], c[ok], v0[ok], v1[ok], den[ok]
    if not len(a):
        return out
    for i in range(0, len(xy), 256):
        p = xy[i:i + 256, None, :] - a[None, :, :2]
        u = (p[..., 0] * v1[:, 1] - v1[:, 0] * p[..., 1]) / den
        v = (v0[:, 0] * p[..., 1] - p[..., 0] * v0[:, 1]) / den
        hit = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        z = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
        if lowest:
            out[i:i + 256] = np.where(hit, z, np.inf).min(axis=1)
        else:
            out[i:i + 256] = np.where(hit, z, -np.inf).max(axis=1)
    return out


def pile(pieces, fps, duration, seed, kick=1.0):
    """Each piece's world matrix at every frame of the clip (pieces x frames x 4 x 4): a collapse
    timed by gravity and laid down as a pile.
    - Nothing moves for DELAY seconds; then the pieces standing on the ground give way round the
      building in turn (from a side the seed picks, over GROUND_SPAN seconds), and each piece above
      goes FOLLOW seconds after the last of the pieces it rests on (JITTER from the seed): the
      walls give way and what they held comes down after them, never hanging in the air. The
      schedule is pressed together (never stretched) so that the last piece lands by LAND_BY.
    - A piece falls as a body falls (a drop h takes sqrt(2 h / g)), and takes at least TIP_TIME
      seconds when it only tips over. An outer piece turns outward or into the house (OUT_SHARE
      outward) about the line along its wall; a middle one tumbles a little about a level line from
      the seed; each turns a little about the vertical (SPIN).
    - Where it comes to lie is chosen before it moves: of TURNS turns (and the pose that lays it
      flat, its thinnest side down) and a few places up to SLIDE
      metres aside of its path (each metre aside counted as SLIDE_COST metres of height), the one
      whose top ends lowest (it lies flat), set down on the ground or on the pieces that came down before it (the
      highest surface under any of its corners: one corner touches), drifted outward at most DRIFT
      metres and kept inside the footprint and MARGIN metres more.
    - On the way down it is lifted wherever a corner would go under the ground or under the pieces
      already down; it lands with a short rock (ROCK degrees) and then lies still."""
    rng = np.random.default_rng(seed + 104729)
    rest = [pc["positions"].reshape(-1, 3) - pc["centre"] for pc in pieces]
    allp = np.concatenate([pc["positions"].reshape(-1, 3) for pc in pieces])
    lo, hi = allp[:, :2].min(0) - MARGIN, allp[:, :2].max(0) + MARGIN
    centre = (allp[:, :2].min(0) + allp[:, :2].max(0)) / 2.0
    top = float(allp[:, 2].max())
    reach = max(float(np.linalg.norm(pc["centre"][:2] - centre)) for pc in pieces) or 1.0
    n = int(round(duration * fps)) + 1
    g = 9.81
    zaxis = np.array([0.0, 0.0, 1.0])
    plans = []
    for k, pc in enumerate(pieces):
        c = pc["centre"]
        P = pc["positions"].reshape(-1, 3)
        d = c[:2] - centre
        dist = float(np.linalg.norm(d))
        out = np.array([*(d / dist), 0.0]) if dist > 1e-3 else np.array([1.0, 0.0, 0.0])
        outer = dist / reach
        base = float(P[:, 2].min()) / top
        r = rng.random(5)
        if outer > 0.45:                                  # a wall: it tips along its own line
            way = out if r[1] < OUT_SHARE else -out
            axis = np.cross(zaxis, way)
            angles = np.radians(np.linspace(TIP_RANGE[0], TIP_RANGE[1], TURNS))
        else:                                             # the middle: it tumbles a little
            ang = r[1] * 2 * math.pi
            way = out
            axis = np.array([math.cos(ang), math.sin(ang), 0.0])
            angles = np.radians(np.linspace(-TUMBLE, TUMBLE, TURNS))
        plans.append({"k": k, "c": c, "axis": axis, "angles": angles * kick, "jit": r[0],
                      "lo": P.min(0), "hi": P.max(0),
                      "around": (math.atan2(out[1], out[0]) - 2 * math.pi * r[4]) % (2 * math.pi),
                      "spin": kick * np.radians(SPIN) * (r[2] - 0.5) * 2,
                      "drift": kick * DRIFT * outer * (0.3 + 0.7 * r[3]) * way,
                      "guess": float(c[2] - P[:, 2].min())})
    # When each goes: what stands on the ground gives way round the building in turn (from a side
    # the seed picks, over GROUND_SPAN seconds after DELAY); a piece above goes FOLLOW seconds after
    # the last of the pieces it rests on (those below it whose plan overlaps its own), so nothing
    # hangs in the air.
    for p in sorted(plans, key=lambda q: q["lo"][2]):
        below = [q for q in plans if q is not p and "release" in q and q["lo"][2] < p["lo"][2] - 0.05
                 and q["hi"][2] >= p["lo"][2] - 0.5 and np.all(q["lo"][:2] <= p["hi"][:2])
                 and np.all(p["lo"][:2] <= q["hi"][:2])]
        if p["lo"][2] < 0.4 or not below:
            p["release"] = DELAY + GROUND_SPAN * p["around"] / (2 * math.pi) + JITTER * p["jit"]
        else:
            p["release"] = max(q["release"] for q in below) + FOLLOW + JITTER * p["jit"]
    for p in plans:                                       # the order they will arrive in (a guess)
        p["arrive"] = p["release"] + max(TIP_TIME, math.sqrt(2 * max(p["guess"], 0.05) / g))
    landed = np.zeros((0, 3, 3))
    for p in sorted(plans, key=lambda q: q["arrive"]):
        k = p["k"]
        Tk = pieces[k]["positions"].reshape(-1, 3, 3) - p["c"]
        best = None
        # the turns along its fall, and the pose that lays it flat (its thinnest side down)
        _u, _s, vt = np.linalg.svd(rest[k] - rest[k].mean(0), full_matrices=False)
        thin = vt[2]
        flat = []
        for sign in (1.0, -1.0):
            a = np.cross(sign * thin, zaxis)
            if np.linalg.norm(a) > 1e-6:
                flat.append(_rot(a / np.linalg.norm(a), math.acos(max(-1.0, min(1.0, float(sign * thin @ zaxis))))))
            else:
                flat.append(np.eye(3) if sign * thin[2] > 0 else _rot(np.array([1.0, 0.0, 0.0]), math.pi))
        turns = [_rot(p["axis"], a) for a in p["angles"]] + flat
        for Rt in turns:
            R = Rt @ _rot(zaxis, p["spin"])
            V = rest[k] @ R.T
            for off in OFFSETS:                           # it may roll or slide aside to a lower place
                xy = p["c"][:2] + p["drift"][:2] + SLIDE * off
                vmin, vmax = (V[:, :2] + xy).min(0), (V[:, :2] + xy).max(0)
                xy = xy + np.maximum(0.0, lo - vmin) - np.maximum(0.0, vmax - hi)
                under = np.maximum(surface_height(V[:, :2] + xy, landed), 0.0)
                z = float((under - V[:, 2]).max())        # the lowest it can lie: a corner touches
                if len(landed):                           # nor a corner of what lies below poking into it
                    L = landed.reshape(-1, 3)
                    L = L[np.all((L[:, :2] >= (V[:, :2] + xy).min(0)) & (L[:, :2] <= (V[:, :2] + xy).max(0)), axis=1)]
                    if len(L):
                        bottom = surface_height(L[:, :2] - xy, Tk @ R.T, lowest=True)
                        ok = np.isfinite(bottom)
                        if ok.any():
                            z = max(z, float((L[ok, 2] - bottom[ok]).max()))
                # the pose whose top is lowest (it lies flat), a place aside costing a little
                topz = z + float(V[:, 2].max())
                score = topz + SLIDE_COST * float(np.linalg.norm(xy - p["c"][:2] - p["drift"][:2]))
                if topz > PILE_TOP * top:                 # a pile never stands taller than this
                    score += 100.0 + topz
                if best is None or score < best[0] - 1e-6:
                    best = (score, R, np.array([xy[0], xy[1], z]))
        _s, p["R"], p["pos"] = best
        p["fall"] = max(TIP_TIME, math.sqrt(2 * max(float(p["c"][2] - p["pos"][2]), 0.0) / g))
        p["land"] = p["release"] + p["fall"]
        T = pieces[k]["positions"].reshape(-1, 3, 3) - p["c"]
        p["first"] = len(landed)
        landed = np.concatenate([landed, T @ p["R"].T + p["pos"]])
        p["last"] = len(landed)
    # the whole schedule pressed together (never stretched) so that the last piece lands by LAND_BY
    late = max(p["land"] for p in plans)
    if late > LAND_BY:
        squeeze = min((LAND_BY - DELAY - p["fall"]) / max(p["release"] - DELAY, 1e-6) for p in plans
                      if p["release"] > DELAY)
        squeeze = max(0.0, min(1.0, squeeze))
        for p in plans:
            p["release"] = DELAY + (p["release"] - DELAY) * squeeze
            p["land"] = p["release"] + p["fall"]
    mats = np.zeros((len(pieces), n, 4, 4))
    ident = np.array([0.0, 0.0, 0.0, 1.0])
    for p in plans:
        k = p["k"]
        q1 = matrix_quat(p["R"])
        for f in range(n):
            t = f / fps
            u = min(max((t - p["release"]) / p["fall"], 0.0), 1.0)
            # the drop as a fall (h u^2); the turn eased in (a tipping body starts slowly)
            z = p["c"][2] + (p["pos"][2] - p["c"][2]) * u * u
            xy = p["c"][:2] + (p["pos"][:2] - p["c"][:2]) * (u * u * (3 - 2 * u))
            R = quat_matrix(slerp(ident, q1, u * u))
            after = t - p["land"]
            if after > 0:                                 # the rock on landing, dying away
                rock = np.radians(ROCK) * math.exp(-after / 0.12) * math.sin(2 * math.pi * after / 0.3)
                R = _rot(p["axis"], rock) @ R
            m = np.eye(4)
            m[:3, :3] = R
            m[:3, 3] = [xy[0], xy[1], z]
            if 0.0 < u or after > 0:
                # lifted over the ground and over the pieces already down where it passes
                V = rest[k] @ R.T + m[:3, 3]
                parts = [landed[q["first"]:q["last"]] for q in plans if q["first"] < p["first"] and q["land"] <= t]
                under = surface_height(V[:, :2], np.concatenate(parts)) if parts else np.full(len(V), -np.inf)
                lift = float((np.maximum(under, 0.0) - V[:, 2]).max())
                if lift > 0:
                    m[2, 3] += lift
            mats[k, f] = m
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


def motion(pieces, mats, fps, footprint=None):
    """What the clip shows: when the first piece moves (start_s); when the top of the building has
    come halfway down (half_down_s); from when every vertex is still (still_from_s, under
    REST_SPEED); the pile's top against the building's (height_kept); how far a vertex lies outside
    the building's footprint (its rectangle at rest, eaves included) at the end and at worst
    (spread_end_m, spread_max_m); and the vertices' travel in each third of the clip."""
    sp = vertex_speeds(pieces, mats, fps)
    moving = np.nonzero(sp > REST_SPEED)[0]
    rest_all = [pc["positions"].reshape(-1, 3) for pc in pieces]
    allp = np.concatenate(rest_all)
    lo, hi = (footprint if footprint is not None else (allp[:, :2].min(0), allp[:, :2].max(0)))
    top0 = float(allp[:, 2].max())
    n = mats.shape[1]
    tops = np.zeros(n)
    spread = np.zeros(n)
    travel = np.zeros(n - 1)
    for k, pc in enumerate(pieces):
        P = rest_all[k] - pc["centre"]
        W = np.einsum("fij,vj->fvi", mats[k, :, :3, :3], P) + mats[k, :, None, :3, 3]
        tops = np.maximum(tops, W[..., 2].max(1))
        out = np.maximum(0.0, np.maximum(lo - W[..., :2], W[..., :2] - hi))
        spread = np.maximum(spread, np.linalg.norm(out, axis=2).max(1))
        travel += np.linalg.norm(np.diff(W, axis=0), axis=2).mean(1)
    half = np.nonzero(tops < 0.5 * top0)[0]
    thirds = [round(float(travel[i * (n - 1) // 3:(i + 1) * (n - 1) // 3].sum() / max(travel.sum(), 1e-9)), 2)
              for i in range(3)]
    return {"start_s": round(float(moving[0] / fps) if len(moving) else 0.0, 3),
            "half_down_s": round(float(half[0] / fps), 3) if len(half) else None,
            "still_from_s": round(float((moving[-1] + 1) / fps) if len(moving) else 0.0, 3),
            "height_kept": round(float(tops[-1] / top0), 3),
            "spread_end_m": round(float(spread[-1]), 2), "spread_max_m": round(float(spread.max()), 2),
            "travel_thirds": thirds}


def overlaps(pieces, mats, every=2, frames=None):
    """How deep one piece goes into another's convex hull at worst while they move (every few
    frames): (depth in metres, frame, piece, piece). Pieces lying against each other count 0."""
    hulls = []
    for pc in pieces:
        h = hull([Vector(p) for p in {tuple(np.round(q, 5)) for q in pc["positions"].reshape(-1, 3) - pc["centre"]}])
        hulls.append(np.array([(*np.array(f.normal), float(np.array(f.normal) @ np.array(f.verts[0].co)))
                               for f in h.faces]) if h is not None else None)
        if h is not None:
            h.free()
    rest = [pc["positions"].reshape(-1, 3) - pc["centre"] for pc in pieces]
    worst = (0.0, 0, -1, -1)
    for f in (frames if frames is not None else range(0, mats.shape[1], every)):
        W = [rest[k] @ mats[k, f, :3, :3].T + mats[k, f, :3, 3] for k in range(len(pieces))]
        box = [(w.min(0), w.max(0)) for w in W]
        for a in range(len(pieces)):
            for b in range(len(pieces)):
                if a == b or hulls[b] is None or np.any(box[a][0] > box[b][1]) or np.any(box[b][0] > box[a][1]):
                    continue
                local = (W[a] - mats[b, f, :3, 3]) @ mats[b, f, :3, :3]       # a's corners in b's frame
                d = local @ hulls[b][:, :3].T - hulls[b][:, 3]                 # signed distance to each face
                depth = -d.max(1)                                              # inside: all negative
                m = float(depth.max())
                if m > worst[0]:
                    worst = (m, f, a, b)
    return worst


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


def game_files(out, name, obj, pieces, mats, attach, fps, duration, source=None, files=None):
    """The death model and clip (bytes written to `out`); returns their paths and the bone names.
    `source`: a model (bytes) whose material the pieces take (a bundle's building); `files`: the
    two file names (model, clip)."""
    if source is None:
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
    mname, cname = files or (f"{name.lower()}_death_model.gr2", f"{name.lower()}_death.gr2")
    mpath = os.path.join(out, mname)
    cpath = os.path.join(out, cname)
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
    ap.add_argument("--method", choices=("pile", "physics"), default="pile",
                    help="pile: a collapse timed by gravity and laid as a pile (the default); physics: Bullet's "
                         "rigid bodies (they leave a chunky shell standing, or throw pieces)")
    ap.add_argument("--kick", type=float, default=1.0, help="the strength of the collapse (turns, drift); 1 is the default")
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
    pieces, seeds, nh = fracture(obj, model, args.pieces, args.seed, blender_io.texture_rgba(obj))
    stats["core_region"] = core_region(model, blender_io.texture_rgba(obj))[0]
    stats["cut_s"] = round(time.perf_counter() - t0, 2)
    stats["hollow_parts"] = nh
    stats["pieces"] = len(pieces)
    stats["piece_triangles"] = [int(len(pc["positions"])) for pc in pieces]
    stats["triangles"] = int(sum(stats["piece_triangles"]))
    stats["interior_triangles"] = int(sum(int(pc["cap"].sum()) for pc in pieces))
    col = bpy.context.scene.collection
    objs = piece_objects(pieces, obj.data.materials[0], col)
    t0 = time.perf_counter()
    stats["method"] = args.method
    if args.method == "pile":
        mats = pile(pieces, args.fps, args.duration, args.seed, args.kick)
    else:
        sim_frames = int(round(args.simulate * args.fps)) + 1
        sim = simulate(objs, pieces, sim_frames, args.fps, args.kick, args.seed)
        stats["simulated_s"] = args.simulate
        mats, factor, rest = retime(pieces, sim, args.fps, args.duration)
        stats["sim_rest_s"] = round(rest, 3)
        stats["speedup"] = round(factor, 3)
    stats["simulate_s"] = round(time.perf_counter() - t0, 2)
    stats["lifted_m"] = round(keep_above_ground(pieces, mats), 4)
    frames = mats.shape[1]
    stats.update(motion(pieces, mats, args.fps))
    depth, f, a, b = overlaps(pieces, mats)
    stats["deepest_overlap_m"] = round(depth, 3)
    stats["deepest_overlap_at"] = [round(f / args.fps, 3), a, b]
    stats["overlap_at_rest_m"] = round(overlaps(pieces, mats, frames=[mats.shape[1] - 1])[0], 3)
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
    stats["lowest_vertex_m"] = round(low, 4)
    stats["last_frame_speed_m_s"] = round(last_move, 4)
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
