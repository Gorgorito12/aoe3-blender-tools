# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia gun's lanyard: a cord from the vent to the gunner's right hand, slack while he waits and
taut when he jerks it. tools/plasencia_unit.py runs it (with `--moves`); no command line of its own.

The model gets one thin mesh, a tube of rings, and a bone for each ring (whole on it: the game blends no
more than two bones in a vertex, too few for a curve). All the bones have one bind frame, at the vent:
the rings lie on one another there and draw nothing, until the one clip that moves them lays them out
along a curve. That is the fire clip: he pays the cord out of his fist to the vent as he braces (OUT),
jerks it, and takes it back into his fist (BACK). In every other clip there is no cord.

The sag is what the cord's length leaves over the distance it spans, and its middle follows that with a
little lag, so it swings when he moves and snaps straight when he pulls.
"""
import math
import struct

import numpy as np

from plasencia_unit import FPS, man, smooth

RINGS = 9
BONES = tuple(f"cord_{i}" for i in range(RINGS))
MESH = "lanyard"
VENT = np.array([-0.02, 0.945, -0.52])      # on top of the tube, over the breech (the gun at rest)
LENGTH = 1.04                               # a little under what it spans when he has jerked it
SAG = 0.34                                  # the most it hangs
RADIUS = 0.017                              # thick for a cord: it is to be seen from the game's camera
OUT, BACK = (0.22, 0.38), (0.72, 0.90)      # seconds of the fire clip: paid out of his fist, taken back
PULL, DAMP = 15.0, 0.38                     # its middle's swing: how fast (1/s) and how soon it dies
STRAW = (300 / 512, 60 / 512)               # a point of plain straw on the hat's texture: the cord's colour


def add(model):
    """An uncompressed model of the unit with the lanyard's bones and mesh (bytes)."""
    from aoe3game import gr2, gr2_edit, gr2_parts
    from aoe3game.gr2_write import Flat, W
    bind = np.eye(4)
    bind[:3, 3] = VENT
    data = gr2_parts.add_bones(model, [(b, "Bone_master", bind, bind) for b in BONES])
    doc = gr2.load(data)
    root = gr2_edit.copy_tree(doc)
    meshes = {m.values["Name"]: m for m in root.values["Meshes"]}
    like, hat = meshes["soldier13"], next(m for n, m in meshes.items() if n.startswith("hat"))

    def copy(node, deep):
        new = W(node.spec)
        new.values = dict(node.values)
        for k in deep:
            new.values[k] = copy(new.values[k], ())
        return new
    mesh = copy(like, ("PrimaryVertexData", "PrimaryTopology"))
    mesh.values["Name"] = MESH
    mesh.values["MaterialBindings"] = [copy(b, ()) for b in hat.values["MaterialBindings"]]
    vdata, topo = mesh.values["PrimaryVertexData"], mesh.values["PrimaryTopology"]
    spec = vdata.values["Vertices"].spec
    around = [(math.cos(a), math.sin(a)) for a in np.arange(4) * math.pi / 2 + math.pi / 4]
    raw, tris = bytearray(), []
    for r in range(RINGS):
        for x, y in around:
            n = (x, y, 0.0)                               # across the cord: along it is each bone's z
            cols = {"Position": tuple(VENT + RADIUS * np.array(n)), "Normal": n, "Tangent": (0.0, 0.0, 1.0),
                    "TextureCoordinates0": STRAW}
            for _kind, member, _ref, width in spec.members:
                if member == "BoneWeights":
                    raw += bytes((255, 0, 0, 0))
                elif member == "BoneIndices":
                    raw += bytes((r, 0, 0, 0))
                else:
                    raw += struct.pack(f"<{width}f", *cols[member])
        if r:
            for k in range(4):
                a, b, c, d = 4 * (r - 1) + k, 4 * (r - 1) + (k + 1) % 4, 4 * r + k, 4 * r + (k + 1) % 4
                tris += [a, b, d, a, d, c]
    vdata.values["Vertices"] = Flat(spec, raw, RINGS * 4)
    topo.values["Indices16"] = Flat(topo.values["Indices16"].spec, struct.pack(f"<{len(tris)}H", *tris), len(tris))
    topo.values["Groups"] = Flat(topo.values["Groups"].spec, struct.pack("<3i", 0, 0, len(tris) // 3), 1)
    binds = []
    for name in BONES:
        b = copy(like.values["BoneBindings"][0], ())
        b.values.update(BoneName=name, OBBMin=(-RADIUS,) * 3, OBBMax=(RADIUS,) * 3)
        binds.append(b)
    mesh.values["BoneBindings"] = binds
    root.values["Meshes"].append(mesh)
    root.values["VertexDatas"].append(vdata)
    root.values["TriTopologies"].append(topo)
    model_ = root.values["Models"][0]
    bound = copy(model_.values["MeshBindings"][0], ())
    bound.values["Mesh"] = mesh
    model_.values["MeshBindings"].append(bound)
    return gr2_parts.gr2_write_serialize(root, doc)


def along(direction, side):
    """A frame's turn with its z along a direction and its x as near `side` as it can be."""
    z = np.asarray(direction, np.float64)
    size = np.linalg.norm(z)
    z = z / size if size > 1e-6 else np.array([0.0, 0.0, -1.0])
    x = side - z * (side @ z)
    if np.linalg.norm(x) < 1e-3:
        x = np.cross((0.3, 1.0, 0.2), z)
    x = x / np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], axis=1)


def hanging(a, e):
    """How far the middle of the cord hangs under the line between its ends."""
    d = float(np.linalg.norm(e - a))
    return min(SAG, 0.62 * math.sqrt(max(0.0, LENGTH ** 2 - d * d))) if d < LENGTH else 0.0


class Cord:
    def __init__(self, home, palm, hand):
        """home: the gun's body frame at rest; palm: the middle of his right palm in the frame of the
        bone `hand` (an index of the rig)."""
        from plasencia_moves import raised
        self.vent = np.linalg.inv(home) @ np.append(raised(VENT), 1.0)
        self.palm, self.hand = np.append(palm, 1.0), hand

    def ends(self, pose):
        return (pose[1] @ self.vent)[:3], (pose[self.hand] @ self.palm)[:3]

    def tie(self, names, poses, times):
        """The cord's bones set in every pose of the fire clip."""
        index = [names.index(b) for b in BONES]
        spans = [self.ends(p) for p in poses]

        def middle(a, e):
            s = hanging(a, e)
            return (a + e) / 2 + np.array([-0.30 * s, -s, 0.0]), s
        at, speed = middle(*spans[0])[0], np.zeros(3)
        mids = [None] * len(poses)
        dt = 1.0 / (FPS * 4)
        for k, (a, e) in enumerate(spans):
            want, s = middle(a, e)
            if k:
                for _ in range(4):
                    speed = speed + (PULL ** 2 * (want - at) - 2 * DAMP * PULL * speed) * dt
                    at = at + speed * dt
            free = min(1.0, s / 0.12)                     # taut, its middle is on the line
            mids[k] = want + (at - want) * free
        side = np.array([0.0, 0.0, 1.0])                  # carried along the cord and from pose to pose: no twist
        for t, p, (a, e), m in zip(times, poses, spans, mids):
            # from his fist (1) as far towards the vent (0) as it is paid out
            paid = smooth((t - OUT[0]) / (OUT[1] - OUT[0])) * (1.0 - smooth((t - BACK[0]) / (BACK[1] - BACK[0])))
            part = np.linspace(1.0 - paid, 1.0, RINGS)[:, None]
            bend = 2 * m - (a + e) / 2
            line = (1 - part) ** 2 * a + 2 * part * (1 - part) * bend + part ** 2 * e
            ways = 2 * (1 - part) * (bend - a) + 2 * part * (e - bend)
            run = side
            for n, i in enumerate(index):
                p[i] = np.eye(4)
                p[i][:3, :3], p[i][:3, 3] = along(ways[n], run), line[n]
                run = p[i][:3, 0]
                if n == 0:
                    side = run
        return poses
