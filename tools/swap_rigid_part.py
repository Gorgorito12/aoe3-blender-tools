# SPDX-License-Identifier: GPL-3.0-or-later
"""One rigid mesh of a model replaced by another: a unit's hat, a prop on a bone, a part of a gun.

    venv\\Scripts\\python -I tools/swap_rigid_part.py --model <model.gr2> --mesh <name> --part <part.gr2>
        --out <out.gr2> [--part-mesh <name>] [--scale 1.0] [--move x y z]

--model and --part are uncompressed (tools/uncompress_models.py, or the Granny helper, expand a
compressed one). The mesh `--mesh` of the model must hang whole on one bone and use one material:
it keeps its name, bone, material and vertex layout, and takes the part's vertices and triangles.
Nothing else of the model changes: skeleton, every other mesh, materials and textures are written
again from the model's own tree.

The part's first mesh (or `--part-mesh`) gives positions, normals, UVs and triangles. Its positions
are the model's own (the model's axes and units, where the old mesh stands at rest), after `--scale`
(about the part's origin) and then `--move`. Normals are kept as the part has them, so its smooth
and hard edges stay; a part with no tangents gets them from its UVs.

Prints what it replaced, and refuses a mesh on several bones, with several materials or with packed
vertices, and a part whose triangles face inward (normals against the winding).
"""
import argparse
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

from aoe3game import gr2, gr2_edit, gr2_mesh, gr2_parts  # noqa: E402
from aoe3game.gr2_write import Flat  # noqa: E402

FLOATS = {"Position": 3, "Normal": 3, "Tangent": 3, "TextureCoordinates0": 2}


class Refused(ValueError):
    pass


def tangents(positions, normals, uvs, triangles):
    """A unit tangent per vertex (the direction U grows along the surface), square to its normal."""
    P, N, U = (np.asarray(a, np.float64) for a in (positions, normals, uvs))
    T = np.asarray(triangles, np.int64)
    acc = np.zeros_like(P)
    e1, e2 = P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]
    d1, d2 = U[T[:, 1]] - U[T[:, 0]], U[T[:, 2]] - U[T[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    ok = np.abs(det) > 1e-12
    t = np.zeros_like(e1)
    t[ok] = (e1[ok] * d2[ok, 1:2] - e2[ok] * d1[ok, 1:2]) / det[ok, None]
    for k in range(3):
        np.add.at(acc, T[:, k], t)
    acc -= N * (acc * N).sum(1)[:, None]
    length = np.linalg.norm(acc, axis=1)
    flat = length < 1e-9                                 # no UV direction there: any vector square to the normal
    if flat.any():
        axis = np.where(np.abs(N[flat, :1]) < 0.9, [[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]])
        acc[flat] = np.cross(N[flat], axis)
        length[flat] = np.linalg.norm(acc[flat], axis=1)
    return acc / length[:, None]


def pack_vertices(spec, positions, normals, tans, uvs):
    """The vertex bytes of `spec` (a plain layout: floats, and a skin of one bone at full weight)."""
    cols = {"Position": positions, "Normal": normals, "Tangent": tans, "TextureCoordinates0": uvs}
    out = bytearray()
    for i in range(len(positions)):
        for kind, name, _ref, width in spec.members:
            if name in FLOATS and kind == gr2.REAL32 and width == FLOATS[name]:
                out += struct.pack(f"<{width}f", *cols[name][i])
            elif name == "BoneWeights" and width == 4:
                out += bytes((255, 0, 0, 0))
            elif name == "BoneIndices" and width == 4:
                out += bytes(4)
            else:
                raise Refused(f"the mesh's vertices have a member {name!r} this tool does not write")
    return bytes(out)


def swap(model, mesh_name, part):
    """`model` (bytes, uncompressed) with the mesh `mesh_name` rebuilt from `part` (a dict: positions,
    normals, uvs, triangles, optionally tangents; model space). Returns (bytes, report dict)."""
    doc = gr2.load(model)
    root = gr2_edit.copy_tree(doc)
    mesh = next((m for m in root.values.get("Meshes") or [] if m is not None and m.values.get("Name") == mesh_name),
                None)
    if mesh is None:
        names = [m.values.get("Name") for m in root.values.get("Meshes") or [] if m is not None]
        raise Refused(f"no mesh {mesh_name!r} (the model has {', '.join(names)})")
    binds = [b for b in mesh.values.get("BoneBindings") or [] if b is not None]
    if len(binds) != 1:
        raise Refused(f"{mesh_name} hangs on {len(binds)} bones: only a mesh on one bone is replaced")
    if len([b for b in mesh.values.get("MaterialBindings") or [] if b is not None]) != 1:
        raise Refused(f"{mesh_name} uses several materials")
    vdata, topo = mesh.values["PrimaryVertexData"], mesh.values["PrimaryTopology"]
    old = vdata.values["Vertices"]
    if not isinstance(old, Flat) or any(m[1] == "Position" and m[0] != gr2.REAL32 for m in old.spec.members) \
            or not any(m[1] == "Position" for m in old.spec.members):
        raise Refused(f"{mesh_name} has packed vertices")
    P = np.asarray(part["positions"], np.float64)
    N = np.asarray(part["normals"], np.float64)
    U = np.asarray(part["uvs"], np.float64)
    T = np.asarray(part["triangles"], np.int64)
    if not len(T) or T.max() >= len(P):
        raise Refused("the part has no triangles, or a triangle past its vertices")
    facing = gr2_parts.face_normals_ok(P, N, T)
    if facing < 0.9:
        raise Refused(f"only {facing:.0%} of the part's triangles face the way its normals do")
    tan = part.get("tangents")
    tan = None if tan is None else np.asarray(tan, np.float64)
    if tan is None or not np.abs(tan).sum(1).all():
        tan = tangents(P, N, U, T)
    was = (old.count, _index_count(topo) // 3)
    vdata.values["Vertices"] = Flat(old.spec, pack_vertices(old.spec, P, N, tan, U), len(P))
    flat = T.ravel().tolist()
    i16, i32 = topo.values.get("Indices16"), topo.values.get("Indices")
    if len(P) <= 0xFFFF and isinstance(i16, Flat):
        topo.values["Indices16"] = Flat(i16.spec, struct.pack(f"<{len(flat)}H", *flat), len(flat))
    elif isinstance(i32, Flat):
        topo.values["Indices"] = Flat(i32.spec, struct.pack(f"<{len(flat)}i", *flat), len(flat))
    else:
        raise Refused(f"{mesh_name}: {len(P)} vertices do not fit its 16-bit triangles")
    groups = topo.values["Groups"]
    mat = struct.unpack_from("<i", groups.raw, 0)[0] if groups.count else 0
    topo.values["Groups"] = Flat(groups.spec, struct.pack("<3i", mat, 0, len(T)), 1)
    for name in ("VertexToVertexMap", "VertexToTriangleMap", "SideToNeighborMap", "BonesForTriangle",
                 "TriangleToBoneIndices"):                # maps of the old triangles: the runtime needs none
        if isinstance(topo.values.get(name), Flat):
            topo.values[name] = None
    bind = binds[0]
    bone = bind.values["BoneName"]
    local = _to_bone(root, bone, P)
    bind.values["OBBMin"], bind.values["OBBMax"] = tuple(local.min(0).tolist()), tuple(local.max(0).tolist())
    if isinstance(bind.values.get("TriangleIndices"), Flat):
        bind.values["TriangleIndices"] = None
    out = gr2_parts.gr2_write_serialize(root, doc)
    return out, {"mesh": mesh_name, "bone": bone, "was": was, "now": (len(P), len(T))}


def _index_count(topo):
    for key in ("Indices16", "Indices"):
        v = topo.values.get(key)
        if isinstance(v, Flat) and v.count:
            return v.count
    return 0


def _to_bone(root, bone, positions):
    """Model-space positions in the space of `bone` (its inverse world transform, rows as stored)."""
    for model in root.values.get("Models") or []:
        skeleton = model.values.get("Skeleton") if model is not None else None
        for b in (skeleton.values.get("Bones") if skeleton is not None else None) or []:
            if b.values.get("Name") == bone:
                m = np.asarray(b.values["InverseWorldTransform"], np.float64).reshape(4, 4)
                return (np.c_[positions, np.ones(len(positions))] @ m)[:, :3]
    raise Refused(f"the model has no bone {bone!r}")


def read_part(data, name=None, scale=1.0, move=(0.0, 0.0, 0.0)):
    """The mesh `name` (default: the first) of an uncompressed model as a part, scaled and moved."""
    parts = gr2_parts.mesh_parts(data)
    if not parts:
        raise Refused("the part file has no mesh")
    part = parts[0] if name is None else next((p for p in parts if p["name"] == name), None)
    if part is None:
        raise Refused(f"the part file has no mesh {name!r} (it has {', '.join(p['name'] for p in parts)})")
    if gr2_mesh.is_packed(part["mesh"].get("PrimaryVertexData").get("Vertices")):
        raise Refused("the part has packed vertices")
    pos = np.asarray(part["positions"], np.float64) * float(scale) + np.asarray(move, np.float64)
    return {"positions": pos, "normals": part["normals"], "tangents": part["tangents"], "uvs": part["uvs"],
            "triangles": part["triangles"], "name": part["name"]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", required=True, help="the model to change, uncompressed")
    ap.add_argument("--mesh", required=True, help="the name of its mesh to replace")
    ap.add_argument("--part", required=True, help="an uncompressed model whose mesh takes its place")
    ap.add_argument("--part-mesh", default=None, help="which mesh of the part file (default: the first)")
    ap.add_argument("--scale", type=float, default=1.0, help="the part's size, about its origin")
    ap.add_argument("--move", type=float, nargs=3, default=(0.0, 0.0, 0.0), metavar=("X", "Y", "Z"),
                    help="then moved by this, in the model's axes and units")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if os.path.abspath(a.out) == os.path.abspath(a.model):
        ap.error("--out is the model itself: name another file")
    try:
        with open(a.model, "rb") as f:
            model = f.read()
        with open(a.part, "rb") as f:
            part = read_part(f.read(), a.part_mesh, a.scale, a.move)
        out, rep = swap(model, a.mesh, part)
    except gr2.Compressed as e:
        print(f"compressed: expand it first ({e})", file=sys.stderr)
        return 2
    except (Refused, gr2.Gr2Error, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "wb") as f:
        f.write(out)
    size = np.ptp(part["positions"], 0)
    print(f"{rep['mesh']} on {rep['bone']}: {rep['was'][0]} vertices, {rep['was'][1]} triangles -> "
          f"{rep['now'][0]} vertices, {rep['now'][1]} triangles (from {part['name']}), "
          f"{size[0]:.3f} x {size[1]:.3f} x {size[2]:.3f} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
