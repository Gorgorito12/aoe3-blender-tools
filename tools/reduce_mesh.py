# SPDX-License-Identifier: GPL-3.0-or-later
"""A mesh of a model with fewer triangles: a figure or a prop seen from far, or shown many times at once.

    python -I tools/reduce_mesh.py --model <model.gr2> --mesh <name> --triangles <n> --out <out.gr2>

--model is uncompressed (tools/uncompress_models.py expands a compressed one). Edges are closed one by one,
the one that changes the shape least first (quadric error): a corner moves onto its neighbour, so only the
triangle list changes. The vertices, with their texture coordinates, normals, weights and materials, stay in the
file as they were, and nothing has to be painted or skinned again. The corners no triangle uses any more stay
too: they are not drawn.

Kept: the line of the open edges, the texture seams (a corner goes only to one it is joined to on every side of
the seam), and no triangle turns over. It stops early when no edge is left to close under those rules, and says so.
`reduce_triangles` also takes other poses of the same corners (a figure standing, kneeling, lying), so that a
bend is judged where it opens.
"""
import argparse
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

from aoe3game import gr2, gr2_edit, gr2_parts  # noqa: E402
from aoe3game.gr2_write import Flat  # noqa: E402

LENGTH = 1e-5        # a small cost per metre moved: on a flat part the short edges go first
OPEN_EDGE = 3.0      # how much the line of an open edge counts against the surface


def _quadrics(points, corners):
    """The error matrix of each corner: its triangles' planes by area, and a wall along each open edge."""
    q = np.zeros((len(points), 4, 4))
    t = points[corners]
    cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    area = np.linalg.norm(cross, axis=1)
    normal = cross / np.maximum(area, 1e-12)[:, None]
    planes = np.c_[normal, -(normal * t[:, 0]).sum(1)]
    edges = {}
    for i, f in enumerate(corners):
        for v in f:
            q[v] += np.outer(planes[i], planes[i]) * area[i]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            edges.setdefault(tuple(sorted((f[a], f[b]))), []).append(i)
    for (a, b), owners in edges.items():
        if len(owners) == 1:
            along = points[b] - points[a]
            wall = np.cross(along, normal[owners[0]])
            size = np.linalg.norm(wall)
            if size > 1e-9:
                wall /= size
                plane = np.r_[wall, -wall @ points[a]]
                q[a] += np.outer(plane, plane) * (along @ along) * OPEN_EDGE
                q[b] += np.outer(plane, plane) * (along @ along) * OPEN_EDGE
    return q


def _turns_over(points, corners, a, b):
    """True when moving corner a onto b flattens one of the triangles `corners` or tilts it by over 75 degrees."""
    for f in corners:
        p = points[f]
        moved = p.copy()
        moved[list(f).index(a)] = points[b]
        u = np.cross(p[1] - p[0], p[2] - p[0])
        w = np.cross(moved[1] - moved[0], moved[2] - moved[0])
        size = np.linalg.norm(w)
        if size < 1e-7 or u @ w < 0.25 * np.linalg.norm(u) * size:
            return True
    return False


def reduce_triangles(positions, triangles, count, poses=(), keep=()):
    """(triangles, index of each in the old list), `count` of them or as few as the rules allow.

    positions: a row per vertex; vertices at the same place (a texture seam) are one corner. poses: more
    positions of the same vertices. keep: corners that never move, as indices of the sorted unique places."""
    tris = np.asarray(triangles, np.int64).copy()
    source = np.arange(len(tris))
    _, place = np.unique(np.asarray(positions, float).round(4), axis=0, return_inverse=True)
    place = place.ravel()
    clouds = []
    for pose in [positions, *poses]:
        cloud = np.zeros((place.max() + 1, 3))
        cloud[place] = pose
        clouds.append(cloud)
    errors = [_quadrics(c, place[tris]) for c in clouds]
    keep = set(keep)
    while len(tris) > count:
        corners = place[tris]
        around = {}
        for i, f in enumerate(corners):
            for v in f:
                around.setdefault(v, []).append(i)
        cost = {}
        for f in corners:
            for i in range(3):
                for a, b in ((f[i], f[(i + 1) % 3]), (f[(i + 1) % 3], f[i])):
                    if a in keep or (a, b) in cost:
                        continue
                    cost[a, b] = LENGTH * np.linalg.norm(clouds[0][a] - clouds[0][b]) ** 2 + sum(
                        np.r_[c[b], 1] @ q[a] @ np.r_[c[b], 1] for q, c in zip(errors, clouds))
        for (a, b), _e in sorted(cost.items(), key=lambda k: k[1]):
            both = [i for i in around[a] if b in corners[i]]
            rest = [i for i in around[a] if b not in corners[i]]
            # each vertex at a goes to the vertex at b on its own side of the seam
            to = {}
            for i in both:
                to.setdefault(tris[i][list(corners[i]).index(a)], tris[i][list(corners[i]).index(b)])
            if any(tris[i][list(corners[i]).index(a)] not in to for i in rest):
                continue
            near = [{v for i in around[k] for v in corners[i]} - {a, b} for k in (a, b)]
            if len(near[0] & near[1]) > len(both):          # it would pinch the surface
                continue
            if any(_turns_over(c, corners[rest], a, b) for c in clouds):
                continue
            for i in rest:
                k = list(corners[i]).index(a)
                tris[i][k] = to[tris[i][k]]
            for q in errors:
                q[b] += q[a]
            left = np.ones(len(tris), bool)
            left[both] = False
            tris, source = tris[left], source[left]
            break
        else:
            break
    return tris, source


def reduce_mesh(data, mesh_name, count, poses=(), keep=()):
    """(the new model's bytes, triangles before, triangles after). poses, keep: as in reduce_triangles. KeyError for a missing mesh."""
    part = next((p for p in gr2_parts.mesh_parts(data) if p["name"] == mesh_name), None)
    if part is None:
        raise KeyError(f"no mesh {mesh_name!r}")
    old = part["triangles"]
    new, source = reduce_triangles(part["positions"], old, count, poses, keep)
    mask = np.zeros(len(old), bool)
    mask[source] = True
    doc = gr2.load(gr2_parts.cut_triangles(data, mesh_name, mask))        # the groups and bindings follow the cut
    root = gr2_edit.copy_tree(doc)
    mesh = next(m for m in root.values["Meshes"] if m is not None and m.values.get("Name") == mesh_name)
    topo = mesh.values["PrimaryTopology"].values
    short = isinstance(topo.get("Indices16"), Flat) and topo["Indices16"].count
    key, kind = ("Indices16", "H") if short else ("Indices", "i")
    topo[key] = Flat(topo[key].spec, struct.pack(f"<{new.size}{kind}", *new.ravel().tolist()), new.size)
    out = gr2_parts.gr2_write_serialize(root, doc)
    gr2_edit.copy_tree(gr2.load(out))             # every object of the new file is read back
    return out, len(old), len(new)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for a in ("--model", "--mesh", "--out"):
        ap.add_argument(a, required=True)
    ap.add_argument("--triangles", type=int, required=True)
    a = ap.parse_args(argv)
    if os.path.abspath(a.out) == os.path.abspath(a.model):
        ap.error("--out is the model itself: write a new file")
    if "steamapps" in os.path.abspath(a.out).lower():
        ap.error("--out is inside the Steam folder: write it elsewhere")
    if a.triangles < 1:
        ap.error("--triangles must be 1 or more")
    with open(a.model, "rb") as f:
        data = f.read()
    try:
        out, before, after = reduce_mesh(data, a.mesh, a.triangles)
    except (KeyError, ValueError) as e:
        print(f"reduce_mesh: {e.args[0]}", file=sys.stderr)
        return 1
    with open(a.out, "wb") as f:
        f.write(out)
    print(f"{a.mesh}: {before} -> {after} triangles" + (
        "" if after <= a.triangles else f" (no edge left to close: {a.triangles} asked)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
