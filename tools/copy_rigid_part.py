# SPDX-License-Identifier: GPL-3.0-or-later
"""A rigid piece of a model copied to other places of the same model: a wagon's gun, once per loophole.

    python -I tools/copy_rigid_part.py --model <model.gr2> --part-bone "<bone>" --bone <bone> --name <new mesh>
        --at "x y z yaw [bone]; ..." --out <out.gr2> [--remove "<bone>,<bone>"] [--aim x|y|z]

Without --name the copies go into the piece's own mesh.

--model is uncompressed (tools/uncompress_models.py expands a compressed one). The piece is every
triangle whose corners all hang on --part-bone, of one material. Each --at makes a copy: the piece is
turned `yaw` degrees about the vertical (0 keeps its direction, 90 turns +z to +x) and moved so that
its tip, the middle of its foremost end, is at x y z. With a bone's name after them, that bone (an
attach point no vertex hangs on, such as a muzzle) moves to the tip and keeps its axes.

The copies are one new mesh, bound whole to --bone, so they move with it in every animation, with the
piece's own material, normals, tangents and texture coordinates. When the anim file moves the piece's
mesh by its name (<linkcomponent>: a wagon's body that swings behind its team), leave --name out: a mesh
of another name would stay behind in every turn. --remove takes the triangles of
those bones out of the old mesh. Nothing else changes. The model has Y up and its front at +z, as
the game's units.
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
from aoe3game.gr2_types import schema  # noqa: E402
from aoe3game.gr2_write import Flat, W  # noqa: E402


class Refused(ValueError):
    pass


def piece(data, bone):
    """The rigid piece on `bone`: (mesh name, positions, normals, tangents, uvs, triangles, material index)."""
    for p in gr2_parts.mesh_parts(data):
        if bone not in p["skin_names"]:
            continue
        on = p["vertex_bone"][p["triangles"]] == p["skin_names"].index(bone)
        t = p["triangles"][on.all(1)]
        if not len(t):
            continue
        mats = set(p["tri_material"][on.all(1)].tolist())
        if len(mats) != 1:
            raise Refused(f"the piece on {bone} uses {len(mats)} materials")
        used, new = np.unique(t, return_inverse=True)
        return (p["name"], p["positions"][used], p["normals"][used], p["tangents"][used], p["uvs"][used],
                new.reshape(-1, 3), mats.pop())
    raise Refused(f"no triangle hangs on {bone!r}")


def turned(vectors, yaw):
    a = np.radians(yaw)
    c, s = np.cos(a), np.sin(a)
    return np.asarray(vectors) @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T


def tip(positions):
    """The middle of the foremost end (largest z)."""
    front = positions[positions[:, 2] > positions[:, 2].max() - 1e-3]
    return (front.min(0) + front.max(0)) / 2


def without(data, bones):
    """`data` with the triangles that hang whole on one of `bones` taken out."""
    for p in gr2_parts.mesh_parts(data):
        ids = [p["skin_names"].index(b) for b in bones if b in p["skin_names"]]
        gone = np.isin(p["vertex_bone"][p["triangles"]], ids).all(1)
        if gone.any():
            data = gr2_parts.cut_triangles(data, p["name"], ~gone)
    return data


def aimed(axis, yaw):
    """The world axes (columns) of an attach bone whose `axis` looks along a piece turned `yaw` degrees. Of the
    other two, y stays up, or z ahead when it is y that looks along the piece."""
    a = np.radians(yaw)
    along, up = np.array([np.sin(a), 0, np.cos(a)]), np.array([0, 1.0, 0])
    if axis == "x":
        return np.column_stack((along, up, np.cross(along, up)))
    if axis == "y":
        return np.column_stack((np.cross(along, np.cross(up, along)), along, np.cross(up, along)))
    return np.column_stack((np.cross(up, along), up, along))


def copy_part(data, part_bone, bone, name, places, remove=(), aim=None):
    """The new model's bytes. places: [(x, y, z, yaw, attach bone or None)]; aim: the axis of the attach
    bones that looks along their piece, None to keep the axes they had."""
    source, pos, nrm, tan, uvs, tris, material = piece(data, part_bone)
    end = tip(pos)
    P, N, T, U, F = [], [], [], [], []
    for x, y, z, yaw, _b in places:
        F.append(tris + sum(map(len, P)))
        P.append(turned(pos - end, yaw) + (x, y, z))
        N.append(turned(nrm, yaw))
        T.append(turned(tan, yaw))
        U.append(uvs)
    P, N, T, U, F = (np.concatenate(a) for a in (P, N, T, U, F))
    data = without(data, remove)
    if gr2_parts.face_normals_ok(P, N, F) < 0.9:
        raise Refused("the copies' faces do not look the way their normals do")
    return with_mesh(data, source, material, bone, name, (P, N, T, U, F),
                     [(b, (x, y, z), aim and aimed(aim, yaw)) for x, y, z, yaw, b in places if b is not None]), len(tris)


def with_mesh(data, source, material, bone, name, mesh, points=()):
    """`data` with one more mesh, bound whole to `bone`, of the material `material` of the mesh `source`; with no
    name, the same triangles in the mesh `source` itself.

    mesh: positions, normals, tangents, texture coordinates and triangles, in the model's own axes.
    points: [(bone, position, axes)], the attach points to move; axes: 3 x 3, a column each, None to keep
    them."""
    P, N, T, U, F = mesh
    if not name:
        data = gr2_parts.add_to_mesh(data, source, material, bone, P, N, T, U, F)
    doc = gr2.load(data)
    root, S = gr2_edit.copy_tree(doc), schema()
    v = root.values
    old = next(m for m in v["Meshes"] if m.values.get("Name") == source)
    if name and any(m.values.get("Name") == name for m in v["Meshes"]):
        raise Refused(f"the model has a mesh {name!r} already")
    bones = v["Skeletons"][0].values["Bones"]
    names = [b.values.get("Name") for b in bones]
    world = {n: np.linalg.inv(np.asarray(b.values["InverseWorldTransform"], np.float64).reshape(4, 4).T)
             for n, b in zip(names, bones)}
    for b in [bone] + [p[0] for p in points]:
        if b not in names:
            raise Refused(f"the skeleton has no bone {b!r}")
    for b, at, axes in points:
        w = world[b].copy()
        w[:3, 3] = at
        if axes is not None:
            w[:3, :3] = axes
        obj = bones[names.index(b)]
        obj.values["Transform"] = gr2_parts._transform(np.linalg.inv(world[names[obj.values["ParentIndex"]]]) @ w)
        obj.values["InverseWorldTransform"] = gr2_parts._iwt(w)

    if not name:
        return written(root, doc)

    def like(sample, spec, **values):
        """An object of the file's own type: its members can be more than the schema's (some files declare
        VertexComponentNames), and one written with fewer is read past its end."""
        return W(sample.spec if sample is not None else S[spec], **values)

    raw = np.hstack((P, N, T, U)).astype("<f4").tobytes()
    vdata = like(old.values["PrimaryVertexData"], "VertexData", Vertices=Flat(gr2_parts._pntt(), raw, len(P)),
                 VertexAnnotationSets=[])
    topo = like(old.values["PrimaryTopology"], "TriTopology",
                Groups=Flat(S["TriMaterialGroup"], struct.pack("<3i", 0, 0, len(F)), 1), Indices=[],
                Indices16=Flat(S["Int16"], F.astype("<u2").tobytes(), F.size))
    local = (np.c_[P, np.ones(len(P))] @ np.linalg.inv(world[bone]).T)[:, :3]
    made = like(old, "Mesh", Name=name, PrimaryVertexData=vdata, MorphTargets=[], PrimaryTopology=topo,
                MaterialBindings=[like(old.values["MaterialBindings"][material], "MaterialBinding",
                                       Material=old.values["MaterialBindings"][material].values["Material"])],
                BoneBindings=[like(old.values["BoneBindings"][0], "BoneBinding", BoneName=bone,
                                   OBBMin=tuple(local.min(0)), OBBMax=tuple(local.max(0)), TriangleIndices=[])],
                ExtendedData=old.values.get("ExtendedData"))
    v["Meshes"].append(made)
    v["VertexDatas"].append(vdata)
    v["TriTopologies"].append(topo)
    sample = (v["Models"][0].values["MeshBindings"] or [None])[0]
    v["Models"][0].values["MeshBindings"].append(like(sample, "ModelMeshBinding", Mesh=made))
    return written(root, doc)


def written(root, doc):
    out = gr2_parts.gr2_write_serialize(root, doc)
    gr2_edit.copy_tree(gr2.load(out))             # every object of the new file is read back
    return out


def parse_places(text):
    out = []
    for entry in filter(None, (e.strip() for e in text.split(";"))):
        w = entry.split(None, 4)
        if len(w) < 4:
            raise ValueError(f"{entry!r}: x y z yaw [bone]")
        out.append((*map(float, w[:4]), w[4] if len(w) > 4 else None))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for a in ("--model", "--part-bone", "--bone", "--at", "--out"):
        ap.add_argument(a, required=True)
    ap.add_argument("--name", help="the new mesh; without it the copies go into the piece's own mesh")
    ap.add_argument("--remove", default="")
    ap.add_argument("--aim", choices="xyz", help="the axis of the attach bones that looks along their piece: the game "
                    "turns what it shows there, a muzzle flash, with the bone")
    a = ap.parse_args(argv)
    if os.path.abspath(a.out) == os.path.abspath(a.model):
        ap.error("--out is the model itself: name another file")
    try:
        with open(a.model, "rb") as f:
            data = f.read()
        places = parse_places(a.at)
        out, tris = copy_part(data, a.part_bone, a.bone, a.name, places,
                              [b.strip() for b in a.remove.split(",") if b.strip()], a.aim)
    except (gr2.Compressed, gr2.Gr2Error, KeyError, ValueError, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    with open(a.out, "wb") as f:
        f.write(out)
    print(f"{a.name or 'in the same mesh'}: {len(places)} copies of {tris} triangles on {a.bone} -> {a.out} ({len(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
