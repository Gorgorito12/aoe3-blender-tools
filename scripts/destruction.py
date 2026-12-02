# SPDX-License-Identifier: GPL-3.0-or-later
"""Destruction: cut a building into pieces on its armature, and bake a collapse onto them.

A script for Blender 5.x on its own: it needs only Blender (bpy, bmesh, mathutils and the numpy
Blender ships with), not this repository's add-on.

From Blender's Scripting tab:
    1. Select the building's armature (it has the bone `bone_main`) and the building mesh (one or
       more mesh objects); the armature may be the active one.
    2. Set PIECES, SEED, DURATION (and the others below if you like).
    3. Run Script.

From a command line (the same thing, headless):
    blender -b <file.blend> --python scripts/destruction.py -- [--armature NAME] [--mesh NAME ...]
        [--pieces 12] [--seed 4] [--duration 4.0] [--fps 60] [--base 0.2] [--split]
        [--out <file.blend>] [--fbx <file.fbx>]
    blender -b --factory-startup -P scripts/destruction.py -- --blend <file.blend> ...   (the studio)
Without --armature and --mesh it takes the objects selected in the file.

What it makes (as the game's own buildings die: a death model whose pieces each hang on a bone
under `bone_main`, one level deep, and a death animation in which the pieces go down through the
ground before the rubble shows):
- On the armature: one bone `bone_debris_NN` per piece, a child of `bone_main`, its rest frame a
  plain translation to the piece's centre. Nothing else of the armature changes.
- A new mesh object `<mesh>_death` (the building mesh itself is left as it was): the building cut
  into the pieces, each piece closed (its broken inside drawn from the darkest area of the
  building's own texture), each vertex in one vertex group `bone_debris_NN` at weight 1, an
  Armature modifier, parented to the armature. With SPLIT (--split), one object per piece instead.
- An action `Death` on the armature, keyed on every frame (DURATION seconds at FPS frames a
  second): a short pause; then the pieces above the base band give way round the building, each
  piece above after the ones it rests on; they fall as bodies fall, the walls turning outward or
  into the house, and sink through the ground until wholly under it before the clip ends. The
  pieces of the base band (BASE_SHARE of the height) stay on the ground. The same SEED gives the
  same result.
- The scene's frame rate and range are set to the clip, ready for FBX export (see FBX_SETTINGS).

How it cuts (all its own code, nothing downloaded): each connected part of the mesh becomes a
solid (its convex hull; a big one a hollow shell WALL metres thick, as a house's walls stand
round an empty inside); the shell is parted wall by wall (each face of it, a wall, the floor or a
roof slope, is a panel, parted from the others by mitre planes), and in two bands (the base band
and the rest); within each, Voronoi cells of seeds drawn by SEED (heights counted Z_STRETCH times,
so the pieces are courses). The mesh's faces are clipped to each cell with bmesh's bisect (UVs and
materials kept); the inside of each piece is closed with the cut faces through the solids.
"""
import argparse
import math
import os
import sys

import bpy  # noqa: I001  (bpy first: it makes bmesh and mathutils importable)
import bmesh
import numpy as np
from mathutils import Matrix, Vector

# --------------------------------------------------------------------------------------------------
# Settings (the Scripting tab's; the command line's options override them)

PIECES = 12           # how many pieces (at most 32, as the stock buildings' bones)
SEED = 4              # the same seed gives the same cut and the same collapse
DURATION = 4.0        # seconds of the Death clip (the stock clips last about 3.3 to 4.2 s)
FPS = 60              # frames a second (the stock death clips are sampled at 60)
BASE_SHARE = 0.2      # the base band that stays on the ground: this share of the building's height
SPLIT = False         # one object per piece instead of one mesh with a vertex group per piece

# How it looks (seldom changed)
WALL = 0.5            # metres: a big part is a shell this thick round an empty inside
Z_STRETCH = 1.8       # heights count this much more in the cut: flatter pieces
DELAY = 0.3           # seconds before anything moves
GROUND_SPAN = 1.0     # seconds over which the lowest falling pieces give way, round the building
FOLLOW = 0.15         # seconds a piece goes after the pieces it rests on
JITTER = 0.1          # seconds of jitter on each start (from the seed)
TIP = (30.0, 80.0)    # degrees a wall piece turns as it falls (outward or into the house)
TUMBLE = 35.0         # degrees at most a middle piece turns as it falls
OUT_SHARE = 0.6       # the share of the wall pieces that fall outward
DRIFT = 0.8           # metres at most a piece moves outward as it falls
SINK_MAX = 3.0        # metres a second at most a piece sinks once it reaches the ground
END_MARGIN = 0.2      # seconds before the clip's end by which every falling piece is wholly under
BURY = 0.05           # metres under the ground the highest point of a buried piece ends
CORE_PATCH = 0.01     # UV half-size of the patch of texture the insides are drawn from
CORE_EVEN = 0.03      # the most its brightness may vary (0 to 1) to count as even
MAX_PIECES = 32
BONE_PREFIX = "bone_debris_"
MAIN_BONE = "bone_main"
ACTION = "Death"
GRAVITY = 9.81

# What to tick in File > Export > FBX for the converter (the round trip of tests/test_destruction.py
# keeps every bone, weight and frame with these)
FBX_SETTINGS = dict(
    use_selection=True, object_types={"ARMATURE", "MESH"}, apply_unit_scale=True, apply_scale_options="FBX_SCALE_NONE",
    axis_forward="-Z", axis_up="Y", use_mesh_modifiers=False, add_leaf_bones=False, primary_bone_axis="Y",
    secondary_bone_axis="X", armature_nodetype="NULL", use_armature_deform_only=False, bake_anim=True,
    bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False,
    bake_anim_force_startend_keying=True, bake_anim_step=1.0, bake_anim_simplify_factor=0.0)


class DestructionError(RuntimeError):
    pass


# --------------------------------------------------------------------------------------------------
# Geometry


def _hull(points):
    """A closed convex hull (bmesh, normals outward) of points; None when it has no volume."""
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
    if bm.calc_volume(signed=False) < 1e-3:
        bm.free()
        return None
    return bm


def _planes(bm):
    return [(np.array(f.verts[0].co), np.array(f.normal)) for f in bm.faces]


def _inside(planes, p, eps=1e-6):
    return all(float(n @ (p - c)) <= eps for c, n in planes)


def _clip(bm, planes, fill=False, cap=None):
    """Clip a bmesh to half-spaces (point, normal: the side the normal points to goes); with `fill`,
    close each cut (a convex hull's only open loop) and mark the new faces in the layer `cap`."""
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


def _polytope(planes, lo, hi):
    """The closed convex solid of half-spaces inside the box lo..hi; None when empty or flat."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(hi - lo), verts=bm.verts[:])
    bmesh.ops.translate(bm, vec=Vector((hi + lo) / 2.0), verts=bm.verts[:])
    cap = bm.faces.layers.int.new("cap")
    _clip(bm, planes, fill=True, cap=cap)
    if len(bm.faces) < 4 or bm.calc_volume(signed=False) < 1e-2:
        bm.free()
        return None
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def _solid(h, wall):
    """A part's solid: its hull, hollowed to a shell `wall` thick when every side is over 4 walls."""
    planes = _planes(h)
    co = np.array([v.co for v in h.verts])
    lo, hi = co.min(0), co.max(0)
    inner = None
    if wall > 0 and np.all(hi - lo > 4.0 * wall):
        inner = _polytope([(c - n * wall, n) for c, n in planes], lo - 1.0, hi + 1.0)
    return {"hull": h, "inner": inner, "planes": planes, "inner_planes": _planes(inner) if inner else None,
            "lo": lo, "hi": hi}


def _in_solid(sol, p, eps=1e-6):
    return _inside(sol["planes"], p, eps) and not (sol["inner"] is not None and _inside(sol["inner_planes"], p, -eps))


def _drop_inside(bm, solids):
    """Take out of `bm` what lies within these solids (their own insides are drawn there)."""
    for sol in solids:
        if not bm.verts:
            return
        co = np.array([v.co for v in bm.verts])
        if np.any(co.max(0) < sol["lo"] - 1e-4) or np.any(co.min(0) > sol["hi"] + 1e-4):
            continue
        for planes in (sol["planes"], sol["inner_planes"] or []):
            for c, n in planes:
                if bm.verts:
                    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5,
                                           plane_co=Vector(c), plane_no=Vector(n))
        gone = [f for f in bm.faces if _in_solid(sol, np.array(f.calc_center_median()), eps=-1e-4)]
        if gone:
            bmesh.ops.delete(bm, geom=gone, context="FACES")


def _distinct_planes(sol):
    """The distinct face planes of a solid's hull: [(point, unit normal)]."""
    out = []
    for c, n in sol["planes"]:
        if not any(np.dot(q[1], n) > 0.999 and abs(float(q[1] @ (c - q[0]))) < 1e-3 for q in out):
            out.append((c, n))
    return out


def _islands(bm):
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


# --------------------------------------------------------------------------------------------------
# The building's mesh


def building_bmesh(meshes):
    """One bmesh of the meshes (modifiers applied) in world space, with one UV layer, the material
    slots of all of them (returned) and triangles."""
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    materials = []
    for ob in meshes:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            slot = []
            for m in me.materials:
                if m is not None and m not in materials:
                    materials.append(m)
                slot.append(materials.index(m) if m is not None else 0)
            uvs = me.uv_layers.active.data if me.uv_layers.active else None
            M = ob.matrix_world
            verts = [bm.verts.new(M @ v.co) for v in me.vertices]
            for p in me.polygons:
                try:
                    f = bm.faces.new([verts[i] for i in p.vertices])
                except ValueError:                       # a repeated face
                    continue
                f.material_index = slot[p.material_index] if p.material_index < len(slot) else 0
                f.smooth = p.use_smooth
                if uvs is not None:
                    for loop, li in zip(f.loops, p.loop_indices):
                        loop[uv].uv = uvs[li].uv
        finally:
            ev.to_mesh_clear()
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    return bm, materials


def core_uv(bm, materials):
    """(material index, UV) of the spot of the building's own texture the pieces' broken insides
    are drawn from: the darkest even patch (as big as the insides' patch, CORE_PATCH; its brightness
    varying at most CORE_EVEN) of a warm or grey colour (wood, earth, stone), taken at the middle of
    the building's faces. A cool, bluish patch, or one crossing an edge, is left out: that is a
    window's glass or frame painted on a wall, which on the flat, sunlit insides read light
    grey-blue in game. With no such patch the darkest one; without a readable texture, the
    first material and the middle of the UVs."""
    uv = bm.loops.layers.uv.active
    best, any_best = None, None
    images = []
    for m in materials:
        img = None
        if m is not None and m.node_tree is not None:
            for n in m.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is not None and n.image.size[0] > 0:
                    img = n.image
                    break
        images.append(img)
    pix = {}
    for f in bm.faces:
        img = images[f.material_index] if f.material_index < len(images) else None
        if img is None:
            continue
        if img.name not in pix:
            w, h = img.size
            a = np.empty(w * h * 4, np.float32)
            img.pixels.foreach_get(a)
            pix[img.name] = a.reshape(h, w, 4)
        a = pix[img.name]
        h, w = a.shape[:2]
        r = max(2, int(round(CORE_PATCH * min(w, h))))
        c = np.mean([np.array(lp[uv].uv) for lp in f.loops], axis=0)
        x, y = int((c[0] % 1.0) * (w - 1)), int((c[1] % 1.0) * (h - 1))
        if x < r or y < r or x + r >= w or y + r >= h:
            continue
        blk = a[y - r:y + r + 1, x - r:x + r + 1, :3].reshape(-1, 3)
        lum = blk @ np.array([0.299, 0.587, 0.114])
        score = float(lum.mean() + 2.0 * lum.std())
        mean = blk.mean(0)
        cool = mean[2] > mean[0] + 0.02                     # blue above red: glass, a painted detail
        even = float(lum.std()) <= CORE_EVEN                # no edge of a window or a beam in it
        cand = (score, f.material_index, c)
        if any_best is None or score < any_best[0]:
            any_best = cand
        if not cool and even and (best is None or score < best[0]):
            best = cand
    best = best or any_best
    if best is not None:
        return best[1], best[2]
    allv = [np.array(lp[uv].uv) for f in bm.faces for lp in f.loops] or [np.array([0.5, 0.5])]
    return 0, np.mean(allv, axis=0)


# --------------------------------------------------------------------------------------------------
# The cut


def _bins(solids, shell, ground, zb, rng, surface_points):
    """Sample points of the building (in its solids, and on its faces) sorted into bins: the shell's
    panel (the face nearest the outside, or 0 without a shell) and the band (0 base, 1 above)."""
    lo = np.min([s["lo"] for s in solids], axis=0)
    hi = np.max([s["hi"] for s in solids], axis=0)
    pts = lo + rng.random((20000, 3)) * (hi - lo)
    keep = np.array([any(_in_solid(s, p) for s in solids) for p in pts])
    pts = np.concatenate([pts[keep], surface_points])
    faces = _distinct_planes(shell) if shell is not None else None
    if faces:
        C = np.array([c for c, _n in faces])
        N = np.array([n for _c, n in faces])
        panel = np.argmax(np.einsum("pk,fk->pf", pts, N) - np.einsum("fk,fk->f", C, N)[None, :], axis=1)
    else:
        panel = np.zeros(len(pts), int)
    band = (pts[:, 2] > zb).astype(int)
    return pts, panel, band, faces


def _cell_planes(seeds, keys, i, faces, zb):
    """The half-spaces of seed i's cell: its band, its panel's mitre planes, and the Voronoi
    planes among the seeds of the same panel and band (heights counted Z_STRETCH times)."""
    f, b = keys[i]
    out = [(np.array([0.0, 0.0, zb]), np.array([0.0, 0.0, 1.0 if b == 0 else -1.0]))]
    if faces:
        cf, nf = faces[f]
        for g, (cg, ng) in enumerate(faces):
            m = ng - nf
            L = float(np.linalg.norm(m))
            if g == f or L < 1e-6:
                continue
            out.append((m * float(ng @ cg - nf @ cf) / (L * L), m / L))
    s2 = np.array([1.0, 1.0, Z_STRETCH ** 2])
    for j, sj in enumerate(seeds):
        if j != i and keys[j] == keys[i]:
            d = (sj - seeds[i]) * s2
            out.append(((seeds[i] + sj) / 2.0, d / np.linalg.norm(d)))
    return out


def cut(bm, materials, pieces, seed, base_share):
    """The pieces: [{"tris": T x 3 x 3 world, "uvs": T x 3 x 2, "mats": T, "base": bool}] and the
    ground's height. Deterministic for a seed."""
    rng = np.random.default_rng(seed)
    co = np.array([v.co for v in bm.verts])
    ground, top = float(co[:, 2].min()), float(co[:, 2].max())
    zb = ground + base_share * (top - ground)
    hulls = []
    for comp in _islands(bm):
        pts = {tuple(round(c, 6) for c in v.co) for f in comp for v in f.verts}
        h = _hull([Vector(p) for p in pts])
        if h is not None:
            hulls.append(h)
    if not hulls:
        raise DestructionError("the mesh has no volume to cut")
    hulls.sort(key=lambda h: -h.calc_volume(signed=False))
    solids = [_solid(h, WALL) for h in hulls]
    shell = next((s for s in solids if s["inner"] is not None), None)
    centres = np.array([f.calc_center_median() for f in bm.faces])
    pts, panel, band, faces = _bins(solids, shell, ground, zb, rng, centres)
    keys_all = list(zip(panel.tolist(), band.tolist()))
    bins = sorted(set(keys_all))
    if len(bins) > pieces:                               # too few pieces for every panel: bands only
        faces = None
        keys_all = list(zip([0] * len(pts), band.tolist()))
        bins = sorted(set(keys_all))
    counts = {k: 1 for k in bins}
    share = {k: sum(1 for x in keys_all if x == k) for k in bins}
    for _ in range(max(0, pieces - len(bins))):
        k = max(bins, key=lambda b: share[b] / counts[b])
        counts[k] += 1
    seeds, keys = [], []
    for k in bins:
        idx = [i for i, x in enumerate(keys_all) if x == k]
        for i in rng.choice(idx, size=min(counts[k], len(idx)), replace=False):
            seeds.append(pts[i])
            keys.append(k)
    seeds = np.array(seeds)
    mat_core, uv_core = core_uv(bm, materials)
    uvl = bm.loops.layers.uv.active
    out = []
    for i in range(len(seeds)):
        planes = _cell_planes(seeds, keys, i, faces, zb)
        tris, uvs, mats = [], [], []
        surf = bm.copy()
        _clip(surf, planes)
        bmesh.ops.triangulate(surf, faces=surf.faces[:])
        layer = surf.loops.layers.uv.active
        for f in surf.faces:
            if f.calc_area() > 1e-8:
                tris.append([np.array(lp.vert.co) for lp in f.loops])
                uvs.append([np.array(lp[layer].uv) for lp in f.loops])
                mats.append(f.material_index)
        surf.free()
        for j, sol in enumerate(solids):
            for which in ("hull", "inner"):
                if sol[which] is None:
                    continue
                hb = sol[which].copy()
                cap = hb.faces.layers.int.get("cap") or hb.faces.layers.int.new("cap")
                if which == "hull":                    # the faces of the cut through the solid
                    for f in hb.faces:
                        f[cap] = 0
                    _clip(hb, planes, fill=True, cap=cap)
                    bmesh.ops.delete(hb, geom=[f for f in hb.faces if not f[cap]], context="FACES_ONLY")
                    if sol["inner"] is not None:
                        _drop_inside(hb, [{"hull": sol["inner"], "inner": None, "planes": sol["inner_planes"],
                                           "inner_planes": None, "lo": sol["lo"], "hi": sol["hi"]}])
                else:                                  # the shell's inner faces, facing its empty inside
                    _clip(hb, planes)
                    bmesh.ops.reverse_faces(hb, faces=hb.faces[:])
                _drop_inside(hb, solids[:j])
                hb.normal_update()
                bmesh.ops.triangulate(hb, faces=hb.faces[:])
                for f in hb.faces:
                    if f.calc_area() <= 1e-8:
                        continue
                    p = [np.array(v.co) for v in f.verts]
                    if which == "hull":                # the cut faces look out of the cell
                        n = np.cross(p[1] - p[0], p[2] - p[0])
                        c = np.mean(p, axis=0)
                        best = min(planes, key=lambda pl: abs(float(pl[1] @ (c - pl[0]))))
                        if n @ best[1] < 0:
                            p = [p[0], p[2], p[1]]
                    tris.append(p)
                    uvs.append(_core_patch(p, uv_core))
                    mats.append(mat_core)
                hb.free()
        if not tris:
            continue
        T = np.array(tris)
        out.append({"tris": T, "uvs": np.array(uvs), "mats": np.array(mats), "base": keys[i][1] == 0,
                    "centre": _centre(T)})
    for sol in solids:
        sol["hull"].free()
        if sol["inner"] is not None:
            sol["inner"].free()
    return out, ground


def _core_patch(p, uv0, size=None):
    """UVs of an inside face: a small patch round the dark spot, laid by the face's own plane."""
    size = CORE_PATCH if size is None else size
    n = np.cross(p[1] - p[0], p[2] - p[0])
    n = n / (np.linalg.norm(n) or 1.0)
    e1 = np.cross(n, [0.0, 0.0, 1.0])
    if np.linalg.norm(e1) < 1e-3:
        e1 = np.array([1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(n, e1)
    return [uv0 + size * np.array([math.tanh(q @ e1 / 4.0), math.tanh(q @ e2 / 4.0)]) for q in p]


def _centre(T):
    a = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    return (T.mean(1) * a[:, None]).sum(0) / max(a.sum(), 1e-12)


# --------------------------------------------------------------------------------------------------
# The collapse


def _rot(axis, angle):
    x, y, z = axis
    c, s = math.cos(angle), math.sin(angle)
    C = 1.0 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def collapse(pieces, ground, duration, fps, seed):
    """Each piece's world motion at every frame (pieces x frames x 4 x 4: the transform from its
    place in the building to where it is). The base pieces stay; the others give way round the
    building (the lowest first, each piece above after those it rests on), fall as bodies fall
    while they turn, and sink through the ground until wholly under it by duration - END_MARGIN."""
    rng = np.random.default_rng(seed + 104729)
    n = int(round(duration * fps)) + 1
    allp = np.concatenate([pc["tris"].reshape(-1, 3) for pc in pieces])
    centre = (allp[:, :2].min(0) + allp[:, :2].max(0)) / 2.0
    reach = max(float(np.linalg.norm(pc["centre"][:2] - centre)) for pc in pieces) or 1.0
    end = duration - END_MARGIN
    z = np.array([0.0, 0.0, 1.0])
    plans = []
    for k, pc in enumerate(pieces):
        P = pc["tris"].reshape(-1, 3)
        c = pc["centre"]
        r = rng.random(6)
        if pc["base"]:
            plans.append(None)
            continue
        d = c[:2] - centre
        dist = float(np.linalg.norm(d))
        out = np.array([*(d / dist), 0.0]) if dist > 1e-3 else np.array([1.0, 0.0, 0.0])
        outer = dist / reach
        if outer > 0.45:                                 # a wall: it turns about its own line
            way = out if r[1] < OUT_SHARE else -out
            axis = np.cross(z, way)
            angle = math.radians(TIP[0] + (TIP[1] - TIP[0]) * r[2])
        else:
            a = r[1] * 2 * math.pi
            way = out
            axis = np.array([math.cos(a), math.sin(a), 0.0])
            angle = math.radians(TUMBLE) * (2 * r[2] - 1)
        R = _rot(axis, angle) @ _rot(z, math.radians(10.0) * (2 * r[3] - 1))
        rel = (P - c) @ R.T
        drift = DRIFT * outer * (0.3 + 0.7 * r[4]) * way
        drop = float(c[2] + rel[:, 2].min() - ground)    # to its lowest point on the ground
        fall = math.sqrt(2 * max(drop, 0.02) / GRAVITY)
        depth = float(rel[:, 2].max() - rel[:, 2].min()) + BURY   # then wholly under it
        plans.append({"k": k, "c": c, "R": R, "drift": drift, "fall": fall, "depth": depth,
                      "lo": P.min(0), "hi": P.max(0), "jit": r[5],
                      "around": (math.atan2(out[1], out[0]) - 2 * math.pi * r[0]) % (2 * math.pi)})
    moving = [p for p in plans if p is not None]
    # when each goes: the lowest round the building, the others after what holds them
    base_tops = [pc["tris"].reshape(-1, 3)[:, 2].max() for pc in pieces if pc["base"]]
    zb = max(base_tops) if base_tops else ground
    for p in sorted(moving, key=lambda q: q["lo"][2]):
        below = [q for q in moving if q is not p and "release" in q and q["lo"][2] < p["lo"][2] - 0.05
                 and q["hi"][2] >= p["lo"][2] - 0.5 and np.all(q["lo"][:2] <= p["hi"][:2])
                 and np.all(p["lo"][:2] <= q["hi"][:2])]
        if p["lo"][2] <= zb + 0.3 or not below:
            p["release"] = DELAY + GROUND_SPAN * p["around"] / (2 * math.pi) + JITTER * p["jit"]
        else:
            p["release"] = max(q["release"] for q in below) + FOLLOW + JITTER * p["jit"]
    # pressed together (never stretched) so that each can sink out of sight in time
    if moving:
        squeeze = 1.0
        for p in moving:
            latest = end - p["depth"] / SINK_MAX - p["fall"]
            if p["release"] > latest and p["release"] > DELAY:
                squeeze = min(squeeze, max(0.0, (latest - DELAY) / (p["release"] - DELAY)))
        for p in moving:
            p["release"] = DELAY + (p["release"] - DELAY) * squeeze
    mats = np.tile(np.eye(4), (len(pieces), n, 1, 1))
    ident = np.array([0.0, 0.0, 0.0, 1.0])
    tau = 0.15
    for p in moving:
        k = p["k"]
        q1 = _quat(p["R"])
        hit = p["release"] + p["fall"]
        vc = GRAVITY * p["fall"]
        T = max(end - hit, 0.05)
        e = 1.0 - math.exp(-T / tau)
        vs = max(0.3, (p["depth"] - vc * tau * e) / max(T - tau * e, 1e-3))
        for f in range(n):
            t = f / fps
            u = min(max((t - p["release"]) / p["fall"], 0.0), 1.0)
            pos = p["c"] + p["drift"] * (u * u * (3 - 2 * u))
            pos = pos - np.array([0.0, 0.0, 0.5 * GRAVITY * (min(max(t - p["release"], 0.0), p["fall"])) ** 2])
            if t > hit:                                   # through the ground, slowing to its sink
                a = t - hit
                sunk = vs * a + (vc - vs) * tau * (1.0 - math.exp(-a / tau))
                pos[2] -= min(sunk, p["depth"] + 0.5)
            R = _qmat(_slerp(ident, q1, u * u))
            m = np.eye(4)
            m[:3, :3] = R
            m[:3, 3] = pos - R @ p["c"]                   # turning about the piece's centre
            mats[k, f] = m
    return mats


def _quat(m):
    t = m[0, 0] + m[1, 1] + m[2, 2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = ((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s)
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = (0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s)
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = ((m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s)
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = ((m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s)
    q = np.array(q)
    return q / np.linalg.norm(q)


def _qmat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _slerp(a, b, u):
    d = float(a @ b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + u * (b - a)
        return q / np.linalg.norm(q)
    th = math.acos(min(1.0, d))
    return (math.sin((1 - u) * th) * a + math.sin(u * th) * b) / math.sin(th)


# --------------------------------------------------------------------------------------------------
# Into the scene


def _main_bone(arm):
    for b in arm.data.bones:
        if b.name.lower() == MAIN_BONE:
            return b.name
    raise DestructionError(f"the armature {arm.name} has no bone {MAIN_BONE}")


def clear_previous(arm):
    """Take out what an earlier run made: its debris bones, death mesh objects and Death action."""
    for ob in list(bpy.data.objects):
        if ob.get("aoe3_destruction") == arm.name:
            bpy.data.objects.remove(ob)
    old = [b.name for b in arm.data.bones if b.name.startswith(BONE_PREFIX) and b.name[len(BONE_PREFIX):].isdigit()]
    if old:
        _edit(arm, lambda eb: [eb.remove(eb[n]) for n in old])
    act = bpy.data.actions.get(ACTION)
    if act is not None and act.get("aoe3_destruction"):
        bpy.data.actions.remove(act)


def _edit(arm, fn):
    view = bpy.context.view_layer
    prev = view.objects.active
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    arm.hide_set(False)
    view.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        fn(arm.data.edit_bones)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        view.objects.active = prev


def build(arm, meshes, pieces, mats, fps, split=False):
    """Bones, the death mesh (or one object per piece) and the Death action on the armature."""
    main = _main_bone(arm)
    A = np.array(arm.matrix_world)
    Ai = np.linalg.inv(A)
    scale = float(np.linalg.norm(A[:3, 0])) or 1.0
    names = [f"{BONE_PREFIX}{k:02d}" for k in range(len(pieces))]
    heads = [(Ai @ np.r_[pc["centre"], 1.0])[:3] for pc in pieces]

    def add(eb):
        for name, h in zip(names, heads):
            b = eb.new(name)
            b.head = Vector(h)
            b.tail = Vector(h + np.array([0.0, 0.25 / scale, 0.0]))   # along +Y, roll 0: a plain translation
            b.roll = 0.0
            b.parent = eb[main]
            b.use_connect = False
            b.use_deform = True
    _edit(arm, add)
    # the mesh: world coordinates at rest, parented to the armature without moving
    col = bpy.data.collections.get("Destruction") or bpy.data.collections.new("Destruction")
    if col.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(col)
    base_name = meshes[0].name
    groups = [[k] for k in range(len(pieces))] if split else [list(range(len(pieces)))]
    made = []
    for g in groups:
        bm = bmesh.new()
        uvl = bm.loops.layers.uv.new("UVMap")
        owner = bm.verts.layers.int.new("piece")
        for k in g:
            T, U, M = pieces[k]["tris"], pieces[k]["uvs"], pieces[k]["mats"]
            vs = []
            for t in range(len(T)):
                tv = [bm.verts.new(Vector(q)) for q in T[t]]
                for v in tv:
                    v[owner] = k
                vs += tv
                try:
                    f = bm.faces.new(tv)
                except ValueError:
                    continue
                f.material_index = int(M[t])
                for lp, uv in zip(f.loops, U[t]):
                    lp[uvl].uv = Vector(uv)
            bmesh.ops.remove_doubles(bm, verts=vs, dist=1e-6)       # welded within its own piece only
        name = f"{base_name}_death" if not split else f"{base_name}_death_{g[0]:02d}"
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        for m in _materials(meshes):
            me.materials.append(m)
        me.update()
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        ob["aoe3_destruction"] = arm.name
        piece = np.empty(len(me.vertices), np.int32)
        me.attributes["piece"].data.foreach_get("value", piece)
        for k in g:                                  # every vertex in its piece's group, weight 1
            vg = ob.vertex_groups.new(name=names[k])
            idx = np.nonzero(piece == k)[0].tolist()
            if idx:
                vg.add(idx, 1.0, "REPLACE")
        me.attributes.remove(me.attributes["piece"])
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = arm
        made.append(ob)
    # the action: each debris bone's frame every frame
    from bpy_extras import anim_utils
    act = bpy.data.actions.new(ACTION)
    act["aoe3_destruction"] = True
    act.use_fake_user = True
    if arm.animation_data is None:
        arm.animation_data_create()
    if arm.animation_data.action is not None:
        arm.animation_data.action.use_fake_user = True          # the armature's earlier action is kept
    arm.animation_data.action = act
    slot = arm.animation_data.action_slot or act.slots.new(id_type="OBJECT", name=arm.name)
    arm.animation_data.action_slot = slot
    cb = anim_utils.action_ensure_channelbag_for_slot(act, slot)
    n = mats.shape[1]
    frames = np.arange(0, n, dtype=np.float64)                  # frame 0 is time 0, as in the game's clips
    for k, name in enumerate(names):
        pb = arm.pose.bones[name]
        pb.rotation_mode = "QUATERNION"
        rest = np.array(arm.data.bones[name].matrix_local)
        loc, rot = np.zeros((n, 3)), np.zeros((n, 4))
        for f in range(n):
            D = Ai @ mats[k, f] @ A                              # the motion in the armature's space
            basis = np.linalg.inv(rest) @ D @ rest
            loc[f] = basis[:3, 3]
            q = _quat(basis[:3, :3])                             # x y z w
            rot[f] = (q[3], q[0], q[1], q[2])
            if f and rot[f] @ rot[f - 1] < 0:
                rot[f] = -rot[f]
        path = f'pose.bones["{name}"]'
        for prop, data in (("location", loc), ("rotation_quaternion", rot)):
            for j in range(data.shape[1]):
                fc = cb.fcurves.new(f"{path}.{prop}", index=j, group_name=name)
                fc.keyframe_points.add(n)
                fc.keyframe_points.foreach_set("co", np.c_[frames, data[:, j]].ravel().astype(np.float32))
                fc.keyframe_points.foreach_set("interpolation", [1] * n)       # LINEAR
                fc.update()
    sc = bpy.context.scene
    sc.render.fps = fps
    sc.render.fps_base = 1.0
    sc.frame_start, sc.frame_end = 0, n - 1
    sc.frame_set(0)
    return made, names


def _materials(meshes):
    out = []
    for ob in meshes:
        for m in ob.data.materials:
            if m is not None and m not in out:
                out.append(m)
    return out


# --------------------------------------------------------------------------------------------------
# The whole of it


def run(arm, meshes, pieces=PIECES, seed=SEED, duration=DURATION, fps=FPS, base_share=BASE_SHARE, split=SPLIT):
    """Cut, collapse and build. Returns a report (dict)."""
    if arm is None or arm.type != "ARMATURE":
        raise DestructionError("select the building's armature (with bone_main)")
    if not meshes:
        raise DestructionError("select the building mesh")
    pieces = int(pieces)
    if not 2 <= pieces <= MAX_PIECES:
        raise DestructionError(f"pieces must be 2 to {MAX_PIECES}")
    _main_bone(arm)
    clear_previous(arm)
    bm, materials = building_bmesh(meshes)
    try:
        parts, ground = cut(bm, materials, pieces, seed, base_share)
    finally:
        bm.free()
    if len(parts) > MAX_PIECES:
        raise DestructionError(f"the cut made {len(parts)} pieces, over {MAX_PIECES}")
    mats = collapse(parts, ground, duration, fps, seed)
    made, names = build(arm, meshes, parts, mats, fps, split)
    return {"pieces": len(parts), "base_pieces": sum(1 for p in parts if p["base"]),
            "triangles": int(sum(len(p["tris"]) for p in parts)), "bones": names, "objects": [o.name for o in made],
            "frames": mats.shape[1], "ground": ground, "action": ACTION, "matrices": mats, "parts": parts}


def export_fbx(path, arm, objects):
    """The armature and the death mesh to FBX with FBX_SETTINGS (the selection is restored)."""
    view = bpy.context.view_layer
    keep = [o for o in bpy.context.selected_objects]
    active = view.objects.active
    for o in keep:
        o.select_set(False)
    for o in [arm] + list(objects):
        o.select_set(True)
    view.objects.active = arm
    try:
        bpy.ops.export_scene.fbx(filepath=path, **FBX_SETTINGS)
    finally:
        for o in [arm] + list(objects):
            o.select_set(False)
        for o in keep:
            o.select_set(True)
        view.objects.active = active


def _selection(arm_name=None, mesh_names=None):
    if arm_name:
        arm = bpy.data.objects.get(arm_name)
    else:
        arms = [o for o in bpy.context.selected_objects if o.type == "ARMATURE"]
        act = bpy.context.view_layer.objects.active
        arm = act if act is not None and act.type == "ARMATURE" else (arms[0] if arms else None)
    if mesh_names:
        meshes = [bpy.data.objects.get(n) for n in mesh_names]
        if any(m is None for m in meshes):
            raise DestructionError(f"no mesh object named {', '.join(n for n, m in zip(mesh_names, meshes) if m is None)}")
    else:
        meshes = [o for o in bpy.context.selected_objects if o.type == "MESH" and not o.get("aoe3_destruction")]
    return arm, meshes


def main(argv):
    ap = argparse.ArgumentParser(prog="destruction.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--blend", help="open this .blend first (the studio; Blender's own command line opens it itself)")
    ap.add_argument("--armature", help="the armature's object name (default: the selected one)")
    ap.add_argument("--mesh", action="append", help="a building mesh's object name (repeat; default: the selected ones)")
    ap.add_argument("--pieces", type=int, default=PIECES)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--duration", type=float, default=DURATION)
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--base", type=float, default=BASE_SHARE, help="the base band's share of the height that stays")
    ap.add_argument("--split", action="store_true", help="one object per piece")
    ap.add_argument("--out", help="save the result to this .blend")
    ap.add_argument("--fbx", help="export the armature and the death mesh to this .fbx")
    args = ap.parse_args(argv)
    if args.blend:
        bpy.ops.wm.open_mainfile(filepath=os.path.abspath(args.blend))
    arm, meshes = _selection(args.armature, args.mesh)
    rep = run(arm, meshes, args.pieces, args.seed, args.duration, args.fps, args.base, args.split)
    print(f"destruction: {rep['pieces']} pieces ({rep['base_pieces']} stay on the ground), {rep['triangles']} "
          f"triangles, {len(rep['bones'])} bones under {MAIN_BONE}, action {ACTION} of {rep['frames']} frames "
          f"at {args.fps} a second; made {', '.join(rep['objects'])}")
    if args.out:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.out))
        print(f"saved {args.out}")
    if args.fbx:
        export_fbx(os.path.abspath(args.fbx), arm, [bpy.data.objects[n] for n in rep["objects"]])
        print(f"exported {args.fbx}")
    return 0


if __name__ == "__main__":
    if "--" in sys.argv:
        try:
            sys.exit(main(sys.argv[sys.argv.index("--") + 1:]))
        except DestructionError as exc:
            print(f"destruction: {exc}", file=sys.stderr)
            sys.exit(1)
    else:                                      # Blender's Scripting tab: the selection and the settings above
        a, m = _selection()
        report = run(a, m)
        print(f"destruction: {report['pieces']} pieces, {report['triangles']} triangles, "
              f"{len(report['bones'])} bones, action {ACTION}")
