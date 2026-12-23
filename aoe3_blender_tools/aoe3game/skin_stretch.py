# SPDX-License-Identifier: GPL-3.0-or-later
"""A piece of skin a pose tears away from the rest: what a vertex bound to the wrong bone looks like
once the figure moves (a spike, a web between the hand and the hip). Pure Python with numpy; the
`stretch` check of anim_check.py and `tools/check_skin.py --poses` use it.

The measure. Every edge of the mesh is compared with its length in the bind pose. Edges are joined
from the one that grew least to the one that grew most; when the edge that joins a piece of at most
`PIECE` places to a larger one had to grow, the piece hangs from the body only by edges that grew at
least that much. That growth, in metres, is how far the piece is torn away. A clip may draw the whole
figure larger (the home city's do): lengths are first divided by the size the figure has in the pose, the
median of its edges' growth.

Why not the longest edge, or the share an edge grew by. Both were tried on the game's own units
(2026-12-18, 299 stock models on 2,156 of their clips): the figures have some 230 triangles, the edge
that closes an elbow is about 1 cm long, and it grows 8 times in half the stock clips and up to 18 in
a tenth of them; half the clips have an edge that grows 0.33 m. A sound joint always keeps an edge
that hardly grows, on the outside of the bend; a piece on the wrong bone keeps none.

Corners at one place are one (a texture seam repeats them), so a seam that opens is not seen. Only
vertices of the figure's own bones (`Bip01 ...`, not the `Prop` bones a weapon hangs on) are judged.
"""
import numpy as np

from .gr2_pose import about, axis_matrix, transform_branch, unit
from .gr2_skin import deform

WELD = 1e-4            # corners closer than this are one place (metres)
PIECE = 12             # a piece has at most this many places (a figure has some 160)
STILL = 0.02           # an edge that grew less than this holds its ends together


def is_body(bone):
    b = bone.lower()
    return b.startswith("bip01") and "prop" not in b


class Skin:
    """A mesh (gr2_mesh.read) ready to be measured. `axes`, `scale`: from the file's axes and units
    to the space of the points given to `torn`, in metres. `edges` is empty when the mesh has no
    skin or nothing on the figure's bones."""

    def __init__(self, mesh, axes, scale):
        self.mesh = mesh
        tris = mesh.get("triangles")
        tris = np.zeros((0, 3), np.int64) if tris is None else np.asarray(tris, np.int64).reshape(-1, 3)
        p = scale * (np.asarray(mesh["file_positions"], np.float64) @ np.asarray(axes).T)
        _, place = np.unique(np.round(p / WELD), axis=0, return_inverse=True)
        place = np.asarray(place).ravel()
        self.count = int(place.max()) + 1 if len(place) else 0
        body = np.array([is_body(str(n)) for n in mesh["skin_names"]] + [False])      # -1: no bone
        body = body[np.asarray(mesh["vertex_bones4"])[:, 0]]
        e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
        e = e[body[e].all(axis=1) & (place[e[:, 0]] != place[e[:, 1]])] if len(e) else e
        self.edges, self.places = e, place[e]
        self.rest = np.linalg.norm(p[e[:, 0]] - p[e[:, 1]], axis=1)

    def torn(self, points):
        """(metres, vertex of the piece, vertex it is torn from, places in the piece) of the piece
        furthest from the rest of the mesh posed at `points`; (0.0, None, None, 0) when none is."""
        best = (0.0, None, None, 0)
        if not len(self.edges):
            return best
        e = self.edges
        length = np.linalg.norm(points[e[:, 0]] - points[e[:, 1]], axis=1)
        known = self.rest > WELD
        size_now = float(np.median(length[known] / self.rest[known])) if known.any() else 1.0
        if size_now < 0.05:                                # the whole figure scaled away: nothing to see
            return best
        grew = length / size_now - self.rest
        parent, size = list(range(self.count)), [1] * self.count

        def root(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        order = np.argsort(np.where(grew > STILL, grew, 0.0), kind="stable")
        for i in order.tolist():
            a, b = root(self.places[i, 0]), root(self.places[i, 1])
            if a == b:
                continue
            small = 0 if size[a] <= size[b] else 1
            n = min(size[a], size[b])
            if n <= PIECE and grew[i] > max(STILL, best[0]):
                best = (float(grew[i]), int(e[i, small]), int(e[i, 1 - small]), n)
            parent[a] = b
            size[b] += size[a]
        return best

    def bone(self, vertex):
        """The name of the bone a vertex follows most."""
        return str(self.mesh["skin_names"][int(np.asarray(self.mesh["vertex_bones4"])[vertex, 0])])


def posed(mesh, skeleton, frames, axes, scale):
    """The mesh's vertices (as Skin's points) with its bones at `frames` ({bone name: 4 x 4})."""
    p = deform(mesh["file_positions"], mesh["vertex_bones4"], mesh["vertex_weights4"], mesh["skin_names"],
               skeleton, frames)
    return scale * (p @ np.asarray(axes).T)


# --------------------------------------------------------------------------------------------------
# Test poses: the same motion for every human figure, before it has a clip of its own


def _turn(a, b):
    a, b = unit(a), unit(b)
    axis = np.cross(a, b)
    n = np.linalg.norm(axis)
    return np.eye(3) if n < 1e-9 else axis_matrix(axis / n, np.degrees(np.arctan2(n, a @ b)))


def test_poses(rig, rest, axes):
    """{name: pose} of a human figure (Bip01 names): the arms hanging, out to the sides, 60 degrees
    forward and overhead, the head turned 60 and bowed 40 degrees, each thigh lifted 60 degrees with
    the shin hanging. A pose is {lower-case bone: 4 x 4 world frame} in the file's axes. `rig`: names,
    parents and index (anim_check.Model); `rest`: its rest pose; `axes`: the file's axes to the stock
    ones (x the unit's right, y up, z ahead). A limb the rig lacks is left as it stands."""
    axes = np.asarray(axes)

    def way(*v):
        return axes.T @ np.array(v, np.float64)

    def aim(pose, upper, middle, to):
        if upper not in pose or middle not in pose:
            return pose
        at = pose[upper][:3, 3]
        return transform_branch(pose, rig, upper, about(at, _turn(pose[middle][:3, 3] - at, to)))

    ahead = (np.cos(np.radians(60)), np.sin(np.radians(60)))
    out = {}
    for name, to in (("arms hanging", lambda x: way(0.15 * x, -1, 0)), ("arms to the sides", lambda x: way(x, 0, 0)),
                     ("arms forward", lambda x: way(0.1 * x, -ahead[0], ahead[1])),
                     ("arms overhead", lambda x: way(0.4 * x, 1, 0))):
        pose = rest
        for side, x in (("l", -1), ("r", 1)):
            pose = aim(pose, f"bip01 {side} upperarm", f"bip01 {side} forearm", to(x))
        out[name] = pose
    head = "bip01 head"
    if head in rest:
        hand = np.sign(np.linalg.det(axes))
        for name, axis, degrees in (("head turned", (0, 1, 0), 60.0), ("head bowed", (1, 0, 0), 40.0)):
            out[name] = transform_branch(rest, rig, head, about(rest[head][:3, 3],
                                                                axis_matrix(way(*axis), hand * degrees)))
    for side, word in (("l", "left"), ("r", "right")):
        pose = aim(rest, f"bip01 {side} thigh", f"bip01 {side} calf", way(0, -ahead[0], ahead[1]))
        out[f"{word} leg lifted"] = aim(pose, f"bip01 {side} calf", f"bip01 {side} foot", way(0, -1, 0))
    return out
