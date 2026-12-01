# SPDX-License-Identifier: GPL-3.0-or-later
"""The skin and the skeleton of a model, checked before it goes to the game (tools/check_skin.py is
the command). Pure Python with numpy. The list of faults comes from the rig check of blender-skills
(MIT; its rig_check.py assumes Rigify and Mixamo rigs and runs inside Blender): this is our own, on
the Granny file itself, for the game's skeletons (3ds Max Biped, `Bip01 ...`, 22 to 30 bones on a
human; the quadrupeds' `HS Bone ...`).

Rules, each answered for the file as ok, found (with its level) or not checked (with the reason):

- `unweighted`  a vertex the triangles use whose weights add up to nothing: it follows no bone (ERROR).
- `influences`  a vertex with more than four bones of weight (ERROR). The plain layouts hold four
  (`BoneWeights` and `BoneIndices`, four bytes each) and the packed stream two, so a file the game
  reads cannot have more: the rule guards a writer and a layout of another width.
- `weight_sum`  a vertex whose weights, stored as bytes, do not add up to 255 (16-bit: 65535; floats:
  1): the stock files' do (docs/game-formats.md); whether the runtime normalises them is to verify
  (WARNING).
- `bone_budget` the skeleton's bones against the measured models of the same kind
  (profiles/models.json, the group's quartiles): above three quarters is said (INFO), above the
  outlier fence (the upper quartile plus 1.5 times the middle half, at least twice the upper
  quartile) is a WARNING. Measured (2026-12-01): against the units' fence of 72, 34 of 1,658 skinned
  stock units and 29 of 1,878 of a mod's are above it (cavalry and big animals).
- `roots`       a skeleton has exactly one bone without a parent (WARNING otherwise).
- `zero_length` a bone of no size. A Granny bone is a frame, not a segment from a head to a tail:
  what has no length is a frame whose axes collapse (a scale of 0), which takes every vertex bound
  to it to one point (WARNING). Rigify's sense, a bone whose children all sit on its own head, was
  tried and dropped: the stock models have hundreds (a root under its parts, a prop bone on a hand),
  and our import gives such a bone a direction of its own.

Measured on a Wars of Liberty copy (2026-12-01, its archives and its own loose files, 14,337 models
of which 3,937 skinned, plain and packed): no vertex breaks the three weight rules (every byte sum is
255 exactly), 21 skeletons have more than one root, and no bone has no size.

The weights are read from the plain layouts and from the packed stream (`gr2_mesh.packed_skin`, two
bones a vertex); a packed stream whose layout this reader does not know, and a compressed file, are
"not checked", never "ok". A mesh without weights is bound whole to one bone: its vertices all
follow it.
"""
import struct

import numpy as np

from . import gr2, gr2_mesh, gr2_skin

OK, FOUND, NOT_CHECKED = "ok", "found", "not checked"
ERROR, WARNING, INFO = "ERROR", "WARNING", "INFO"
RULES = ("unweighted", "influences", "weight_sum", "bone_budget", "roots", "zero_length")
LEVEL = {"unweighted": ERROR, "influences": ERROR, "weight_sum": WARNING, "bone_budget": WARNING,
         "roots": WARNING, "zero_length": WARNING}
MAX_INFLUENCES = 4
ZERO_LENGTH = 1e-3          # a bone's axis this short against the skeleton's median axis has no size
FULL = {gr2.UINT8: 255, gr2.NORMAL_UINT8: 255, gr2.UINT16: 65535, gr2.NORMAL_UINT16: 65535, gr2.REAL32: 1.0}


def finding(rule, status, message, count=0, level=None):
    return {"rule": rule, "status": status, "level": level or (LEVEL[rule] if status == FOUND else None),
            "count": int(count), "message": message}


def _used(tt, n):
    """The vertices the mesh's triangles use (a packed stream pads its last block with unused ones)."""
    tris = gr2_mesh._indices(tt) if tt is not None else np.zeros((0, 3), np.int64)
    used = np.zeros(n, bool)
    t = tris[(tris >= 0) & (tris < n)]
    used[t] = True
    return used


def mesh_weights(m):
    """(weights N x k as stored, full value or None, layout word, used vertices) of one mesh, or
    (None, None, reason, None) when its weights cannot be read; weights None and full None for a
    mesh without weights (bound whole to one bone)."""
    vd, tt = m.get("PrimaryVertexData"), m.get("PrimaryTopology")
    vs = vd.get("Vertices") if vd is not None else None
    if vs is None:
        return None, None, "no vertices", None
    if not isinstance(vs, list) and gr2_mesh.is_packed(vs):
        try:
            gr2_mesh.packed(vs.raw)
        except gr2.Gr2Error:
            return None, None, "a packed layout this reader does not know", None
        (_m, _s, _h, count, groups, table, _b, rigid_bytes, skinned, _sb, rigid,
         _n) = struct.unpack_from("<12I", vs.raw, 0)
        w = np.zeros((count, 2), np.float64)
        bones, _ = gr2_mesh.packed_skin(vs.raw)
        w[:rigid, 0] = np.where(bones[:rigid, 0] >= 0, 255.0, 0.0)          # a rigid group: its bone, whole
        b = np.frombuffer(vs.raw, np.uint8, skinned * gr2_mesh.FD_SKINNED,
                          gr2_mesh.FD_HEADER + table + rigid_bytes).reshape(skinned, gr2_mesh.FD_SKINNED)
        w[rigid:] = b[:, 12:14]
        return w, 255, "packed", _used(tt, count)
    if isinstance(vs, list):
        vals = [v.get("BoneWeights") for v in vs]
        if not vals or vals[0] is None:
            return None, None, "plain, no weights", _used(tt, len(vs))
        w = np.array([list(v) if isinstance(v, (list, tuple)) else [v] for v in vals], np.float64)
        full = 255 if np.all(w == np.round(w)) and w.max() > 1.0 else 1.0
        return w, full, "plain", _used(tt, len(vs))
    mem = vs.type.member("BoneWeights") if vs.type else None
    if mem is None:
        return None, None, "plain, no weights", _used(tt, vs.count)
    col = vs.column("BoneWeights")
    if col is None:
        return None, None, "weights of a type this reader does not know", None
    w = np.array(col, np.float64).reshape(vs.count, -1)
    return w, FULL.get(mem.kind), "plain", _used(tt, vs.count)


def check_meshes(root):
    """The three weight rules over every mesh of a file's root."""
    meshes = [m for m in (root.get("Meshes") or []) if m is not None]
    out = {r: [] for r in ("unweighted", "influences", "weight_sum")}
    unread, unknown_sum, judged = [], [], 0
    for m in meshes:
        name = m.get("Name") or "mesh"
        w, full, layout, used = mesh_weights(m)
        if w is None:
            if used is None:
                unread.append(f"{name} ({layout})")
            continue
        judged += 1
        w = w[used]
        if not len(w):
            continue
        total = w.sum(axis=1)
        n = len(w)
        zero = int((total <= 0).sum())
        if zero:
            out["unweighted"].append((zero, f"{name}: {zero} of {n} used vertices have no weight ({layout})"))
        many = int(((w > 0).sum(axis=1) > MAX_INFLUENCES).sum())
        if many:
            out["influences"].append((many, f"{name}: {many} of {n} used vertices have more than "
                                            f"{MAX_INFLUENCES} bones ({layout}, {w.shape[1]} a vertex)"))
        if full is None:
            unknown_sum.append(name)
        else:
            tol = 1e-3 if full == 1.0 else 0.0
            off = int(((total > 0) & (np.abs(total - full) > tol)).sum())
            if off:
                worst = total[(total > 0)][np.argmax(np.abs(total[total > 0] - full))]
                out["weight_sum"].append((off, f"{name}: {off} of {n} used vertices have weights adding up to "
                                               f"other than {full:g} (worst {worst:g}; {layout})"))
    res = []
    for rule, found in out.items():
        missing = unread + ([f"{n} (weights of a kind whose full value is not known)" for n in unknown_sum]
                            if rule == "weight_sum" else [])
        if found:
            note = f" (not read: {', '.join(missing)})" if missing else ""
            res.append(finding(rule, FOUND, "; ".join(t for _, t in found) + note, sum(c for c, _ in found)))
        elif not meshes:
            res.append(finding(rule, NOT_CHECKED, "the file has no mesh"))
        elif missing:            # never "ok" for weights that were not read
            res.append(finding(rule, NOT_CHECKED, (f"{judged} skinned mesh(es) hold to it; " if judged else "")
                               + "not read: " + ", ".join(missing)))
        elif not judged:
            res.append(finding(rule, OK, "no mesh has weights: each is bound whole to one bone"))
        else:
            res.append(finding(rule, OK, f"{judged} skinned mesh(es) hold to it"))
    return res


def check_skeleton(root, budget=None, kind="units"):
    """The three skeleton rules. budget: the group's bone quartiles (q25, q50, q75) or None."""
    sks = [s for s in gr2_skin.skeletons(root) if s["bones"]]
    if not sks:
        return [finding(r, NOT_CHECKED, "the file has no skeleton") for r in ("bone_budget", "roots", "zero_length")]
    res = []
    n = max(len(s["bones"]) for s in sks)
    if budget is None:
        res.append(finding("bone_budget", NOT_CHECKED, f"{n} bones; no measured budget for {kind}"))
    else:
        q25, q50, q75 = (float(x) for x in budget)
        fence = max(q75 + 1.5 * (q75 - q25), 2.0 * q75)     # a group of one size has no middle half
        words = f"{n} bones; the measured {kind} have {q25:g} to {q75:g} (median {q50:g})"
        if n > fence:
            res.append(finding("bone_budget", FOUND, f"{words}: above the outlier fence of {fence:g}", 1))
        elif n > q75:
            res.append(finding("bone_budget", FOUND, f"{words}: above three quarters of them", 1, INFO))
        else:
            res.append(finding("bone_budget", OK, words))
    roots = []
    for s in sks:
        r = [b["name"] for b in s["bones"] if b["parent"] < 0]
        if len(r) != 1:
            roots.append(f"{s['name'] or 'skeleton'}: {len(r)} roots ({', '.join(map(str, r[:6]))}"
                         + (", ..." if len(r) > 6 else "") + ")")
    res.append(finding("roots", FOUND, "; ".join(roots), len(roots)) if roots else
               finding("roots", OK, "one root: " + ", ".join(str(next(b["name"] for b in s["bones"] if b["parent"] < 0))
                                                          for s in sks)))
    zero = []
    for s in sks:
        axes = np.array([np.linalg.norm(b["world"][:3, :3], axis=0) for b in s["bones"]])   # bones x 3
        typical = float(np.median(axes)) or 1.0
        for i, b in enumerate(s["bones"]):
            if axes[i].min() < ZERO_LENGTH * typical:
                zero.append(str(b["name"]))
    res.append(finding("zero_length", FOUND, f"{len(zero)} bone(s) of no size (their axes collapse to a point, "
                       "and every vertex bound to them with it): " + ", ".join(zero[:8])
                       + (", ..." if len(zero) > 8 else ""), len(zero)) if zero else
               finding("zero_length", OK, "every bone has a size"))
    return res


def check_root(root, budget=None, kind="units"):
    """Every rule on a loaded file's root, in RULES order."""
    by = {f["rule"]: f for f in check_meshes(root) + check_skeleton(root, budget, kind)}
    return [by[r] for r in RULES]


def check_bytes(data, budget=None, kind="units"):
    """Every rule on a Granny file's bytes; a compressed file is not checked."""
    try:
        root = gr2.load(data).root()
    except gr2.Compressed:
        return [finding(r, NOT_CHECKED, "compressed: expand it first (tools/uncompress_models.py)") for r in RULES]
    return check_root(root, budget, kind)


def worst_level(findings):
    """ERROR, WARNING, INFO or None over the findings."""
    levels = [f["level"] for f in findings if f["status"] == FOUND]
    for lv in (ERROR, WARNING, INFO):
        if lv in levels:
            return lv
    return None
