# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia gun's tow animal: the stock Missionary's mule in place of the falconet's horse, and
nearer the gun. tools/plasencia_unit.py runs it (`--mule`); it has no command line of its own.

The stock mule hangs on the same skeleton as the stock falconet's horse ("HS Bone ..."), which is the
animal the unit had. The unit's rig keeps those bones under flat names (pm_24 .. pm_51) with axes of
their own, so the mule's skin cannot be copied bone on bone. `bone_axes` finds them from the horse
itself: the unit's horse is the stock mesh, vertex for vertex (the texture points match), so the turn
of each bone is the one that rebuilds the unit's horse from the stock one. Some of the stock bones of
the left side are mirrored in the bind pose; the turn of such a bone is a reflection too.

Then the mule is a similarity of the horse's own movement: SIZE about the ground, and moved back
until its hindquarters stand GAP ahead of the trail's eye. `nearer` is that map; it applies to the
mule's bones in every clip of the tow and, fading along the traces, to the harness.

The trot is made again (`trot`). The first one stepped at 1.3 units a second while the unit moves at
3.0, so hooves, feet and wheels slipped, and it was a stretch of 2.75 s cut in mid stride. The mule now
has the stock falconet horse's own gait, which at its size steps at 2.9; the gunner marches beside it
with the stock rifleman's march in formation, whole (a jog's legs under another walk's arms looked
wrong, and a settler's walk looked like a settler), its steps lengthened (2.6); the hand that carried
the rifle holds the mule's trace (`lead`); and the wheels turn three times in two strides of the mule's
gait (3.1).
"""
import math
import os
import struct

import numpy as np

from plasencia_unit import ANIMAL, FIRST_ANIMAL, HITCH, MODEL_FILE

PRIEST = "units\\priests\\spanish_priest"
SIZE = 0.85                     # of the falconet horse's size: a mule's withers beside the gunner's chest
GAP = 0.12                      # between the swingletree and the hindmost hoof or thigh in the trot
SKIN = "C:\\art\\units\\priests\\spanish_priest_donkey"          # stock textures, named, not copied
HORSE_SCALE = 0.89              # the unit's horse against the stock one
WALK = "animation_library\\range\\march_rifleman"
WALKER = "units\\infantry_ranged\\musketeer\\musketeer_2age"     # a stock man's skeleton to read it on
GAITS = 2                       # turns of the horse's gait in the loop: the wheels then end as they began
WALKS = 5                       # of the gunner's strides in the loop
REACH = 1.25                    # his steps against the clip's
DIP = 0.02                      # his hips lower for it
SWING = 0.72                    # of the free arm's swing (the clip's goes up to the shoulder)
ASIDE = 0.70                    # how far from the mule's middle he marches
WHEEL_TURNS = 3                 # in the loop
NAMES = [n.lower() for n in ANIMAL]
TAIL = ("hs bone tail_01", "hs bone tail_02", "hs bone tail_03")
ELSEWHERE = {"hs bone ear left": "hs bone head", "hs bone ear right": "hs bone head",
             "hs bone master": "hs bone stomach"}                # bones our rig has not


def bind_frames(data):
    """{bone (lower case): its 4 x 4 bind frame, columns} of a model's first skeleton."""
    from aoe3game import gr2
    bones = gr2.load(data).root().get("Models")[0].get("Skeleton").get("Bones")
    return {b.get("Name").lower(): np.linalg.inv(np.asarray(b.get("InverseWorldTransform"), np.float64)
                                                 .reshape(4, 4).T) for b in bones}


def unscaled(m):
    """(the frame with unit axes, a mirrored one still mirrored; its middle axis scale)."""
    size = np.linalg.norm(m[:3, :3], axis=0)
    out = m.copy()
    out[:3, :3] = m[:3, :3] / size
    return out, float(np.median(size))


def skin_of(part, bones, rename):
    """The weights of a mesh (vertices x bones) over the list `bones`, each of its own bones renamed."""
    from aoe3game import gr2_mesh
    vs = part["mesh"].get("PrimaryVertexData").get("Vertices")
    ix, w = gr2_mesh.packed_skin(vs.raw) if gr2_mesh.is_packed(vs) else gr2_mesh._skin_columns(vs)
    out = np.zeros((len(w), len(bones)))
    col = np.array([bones.index(rename(n.lower())) for n in part["skin_names"]])
    for k in range(ix.shape[1]):
        ok = np.where(ix[:, k] >= 0)[0]
        np.add.at(out, (ok, col[ix[ok, k]]), w[ok, k])
    return out / out.sum(1, keepdims=True)


def orthogonal(m, sign):
    """The rotation (sign 1) or reflection (sign -1) nearest to m."""
    u, _s, vt = np.linalg.svd(m)
    return u @ np.diag([1.0, 1.0, np.sign(np.linalg.det(u @ vt)) * sign]) @ vt


def part_named(data, name):
    from aoe3game import gr2_parts
    return next(p for p in gr2_parts.mesh_parts(data) if p["name"] == name)


def same_vertices(uv_a, uv_b, wa, wb, xa, xb):
    """For each vertex of a, the vertex of b at its texture point, on its side and with its weights."""
    d = np.sqrt(((uv_a[:, None] - uv_b[None]) ** 2).sum(-1))
    if d.min(1).max() > 1e-3:
        raise ValueError("the unit's animal is not the stock falconet's horse: its texture points differ")
    pick = d.argmin(1)
    for i in range(len(uv_a)):
        c = np.where(d[i] < 1e-4)[0]
        if len(c) > 1:
            pick[i] = c[(np.abs(wb[c] - wa[i]).sum(1) * 10 + np.abs(xb[c] * HORSE_SCALE - xa[i])).argmin()]
    return pick


def solve_axes(rest, stock, weights, before, after, scale, rounds=4000, tol=1e-5):
    """{bone: Q} (3 x 3, a turn or a reflection) with after = sum of weight * rest @ scale * Q @ (the
    point in the stock bone's frame), and the worst error left."""
    n = len(before)
    flat = np.c_[before, np.ones(n)]
    local, q = {}, {}
    sign = {b: float(np.sign(np.linalg.det(stock[b][:3, :3]))) for b in NAMES}
    for b in NAMES:
        local[b] = (np.linalg.inv(unscaled(stock[b])[0]) @ flat.T).T[:, :3]
        q[b] = np.array([[0.0, -sign[b], 0.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]])

    def term(j, b):
        return weights[:, j:j + 1] * ((rest[b][:3, :3] @ (scale * q[b] @ local[b].T)).T + rest[b][:3, 3])
    terms = [term(j, b) for j, b in enumerate(NAMES)]
    total = sum(terms)
    for _ in range(rounds):
        for j, b in enumerate(NAMES):
            w = weights[:, j]
            on = w > 1e-6
            if not on.any():
                continue
            want = (after - (total - terms[j]))[on] - w[on, None] * rest[b][:3, 3]
            q[b] = orthogonal(((w[on, None] * scale * local[b][on]).T @ (want @ rest[b][:3, :3])).T, sign[b])
            new = term(j, b)
            total = total + new - terms[j]
            terms[j] = new
        if np.abs(total - after).max() < tol:
            break
    return q, float(np.linalg.norm(total - after, axis=1).max())


def bone_axes(travel, falconet):
    """solve_axes between the stock falconet's horse and the unit's (both model files, uncompressed)."""
    ours, theirs = part_named(travel, "horse19"), part_named(falconet, "horse")
    rest_all = bind_frames(travel)
    rest = {b: rest_all["pm_%02d" % (24 + i)] for i, b in enumerate(NAMES)}
    wa = skin_of(ours, NAMES, lambda n: NAMES[int(n[3:]) - 24])
    wb = skin_of(theirs, NAMES, lambda n: n)
    pa, pb = np.asarray(ours["positions"]), np.asarray(theirs["positions"])
    pick = same_vertices(np.asarray(ours["uvs"]), np.asarray(theirs["uvs"]), wa, wb, pa[:, 0], pb[:, 0])
    q, err = solve_axes(rest, bind_frames(falconet), wa, pb[pick], pa, HORSE_SCALE)
    if err > 0.001:
        raise ValueError(f"the bones' axes leave {err * 100:.1f} cm between the two horses")
    return q, rest


class Mule:
    def __init__(self, src, game, size=SIZE, gap=GAP):
        """src: the unit's own uncompressed files, with the falconet's horse; game: make_gun_camel.Game."""
        from aoe3game import gr2, gr2_anim as ga
        from plasencia_unit import FALCONET
        self.src, self.size, self.game = src, size, game
        self.travel = self._read("p500_travel")
        self.rig = ga.Rig.of(gr2.load(self.travel).root())
        self.stock = game.granny(FALCONET + "falconet")
        self.axes, self.rest = bone_axes(self.travel, self.stock)
        self._mesh(game.granny(PRIEST))
        self.back = 0.0
        self.back = self._place(gap)

    def _read(self, name):
        with open(os.path.join(self.src, name + ".gr2"), "rb") as fh:
            return fh.read()

    def _mesh(self, priest):
        """The mule's skin on our bones, at our clips' size once they are made nearer (`size`)."""
        part = part_named(priest, "donkey")
        stock = bind_frames(priest)
        self.weights = skin_of(part, NAMES, lambda n: ELSEWHERE.get(n, n))
        p, nrm = np.asarray(part["positions"], np.float64), np.asarray(part["normals"], np.float64)
        flat = np.c_[p, np.ones(len(p))]
        self.local, self.turn = {}, {}
        pos, out = np.zeros_like(p), np.zeros_like(p)
        for j, b in enumerate(NAMES):
            frame, s = unscaled(stock[b])
            a = self.axes[b]
            self.local[b] = (self.size * HORSE_SCALE / s) * (a @ (np.linalg.inv(frame) @ flat.T)[:3]).T
            r = self.rest[b]
            pos += self.weights[:, j:j + 1] * ((r[:3, :3] @ self.local[b].T).T + r[:3, 3])
            out += self.weights[:, j:j + 1] * (r[:3, :3] @ a @ frame[:3, :3].T @ nrm.T).T
        self.positions = pos
        self.normals = out / np.linalg.norm(out, axis=1, keepdims=True)
        self.uvs, self.triangles = np.asarray(part["uvs"]), np.asarray(part["triangles"])
        blanket = [i for i, m in enumerate(part["materials"]) if "playercolor" in (m.get("Name") or "")]
        self.blanket = np.isin(np.asarray(part["tri_material"]), blanket)

    # -- nearer the gun

    def nearer(self, points):
        """The map of the tow's mule: SIZE about the ground under the gun's axle, then back."""
        return np.asarray(points, np.float64) * self.size + (0.0, 0.0, self.back)

    def move(self, poses):
        """A tow clip's mule bones through `nearer` (their turns stay)."""
        for pose in poses:
            for i in range(FIRST_ANIMAL, HITCH):
                pose[i] = np.array(pose[i])
                pose[i][:3, 3] = self.nearer(pose[i][:3, 3])
        return poses

    def skin(self, pose):
        """The mule's vertices in a pose of the travel rig that `move` has been through."""
        out = np.zeros_like(self.positions)
        for j, b in enumerate(NAMES):
            m = np.asarray(pose[FIRST_ANIMAL + j])
            out += self.weights[:, j:j + 1] * ((m[:3, :3] @ self.local[b].T).T + m[:3, 3])
        return out

    def _place(self, gap):
        """How far to move it so that nothing but its tail comes nearer the swingletree than `gap`."""
        from aoe3game import gr2, gr2_anim as ga
        body = self.weights[:, [NAMES.index(t) for t in TAIL]].sum(1) < 0.5
        clip = ga.Animation.load(self._read("p500_harnessed"))
        self.trot_times, self.trot_poses = self.trot()
        stands = [[np.array(w) for w in self.rig.pose(clip, 0.0)]]
        hind = min(self.skin(p)[body, 2].min() for p in self.move([[m.copy() for m in q] for q in stands + self.trot_poses]))
        tree = part_named(self.travel, "harness24")
        frames = {n.lower(): np.array(w) for n, w in zip(self.rig.names, stands[0])}
        hang = frames["pm_hitch"] @ np.linalg.inv(bind_frames(self.travel)["pm_hitch"])
        self.to_tow = hang
        front = (hang @ np.c_[tree["positions"], np.ones(len(tree["positions"]))].T)[2].max()
        self.tree = float(front)
        return float(front + gap - hind)

    # -- the model

    def _harness(self, positions):
        """The harness on the nearer mule: its collar goes with the mule, its swingletree stays with the
        gun, the traces run between them."""
        p = np.c_[positions, np.ones(len(positions))]
        w = (self.to_tow @ p.T).T[:, :3]
        far = 2.36                                       # where the collar pads begin, in the tow
        u = np.clip((w[:, 2] - self.tree) / (far - self.tree), 0.0, 1.0)[:, None]
        w = w * (1 - u) + self.nearer(w) * u
        return (np.linalg.inv(self.to_tow) @ np.c_[w, np.ones(len(w))].T).T[:, :3]

    def model(self):
        """p500_travel with the mule in place of the horse and the harness fitted (bytes)."""
        import swap_rigid_part as srp
        from aoe3game import gr2, gr2_edit, gr2_parts
        from aoe3game.gr2_write import Flat, W
        doc = gr2.load(self.travel)
        root = gr2_edit.copy_tree(doc)
        meshes = {m.values["Name"]: m for m in root.values["Meshes"]}

        def clone(node, memo):
            if isinstance(node, list):
                return [clone(x, memo) for x in node]
            if not isinstance(node, W):
                return node
            if id(node) not in memo:
                memo[id(node)] = new = W(node.spec)
                new.values = {k: clone(v, memo) for k, v in node.values.items()}
            return memo[id(node)]

        def dress(material, name):
            """A copy of a material of the model with the mule's stock textures."""
            new = clone(material, {})
            new.values["Name"] = name
            for mp in new.values["Maps"]:
                bump = "bump" in (mp.values["Usage"] or "").lower()
                mp.values["Map"].values["Texture"].values["FromFileName"] = SKIN + ("_b.ddt" if bump else ".ddt")
            root.values["Materials"].append(new)
            root.values["Textures"] += [mp.values["Map"].values["Texture"] for mp in new.values["Maps"]]
            return new

        mule = meshes["horse19"]
        solid = mule.values["MaterialBindings"][0]
        owner = clone(meshes["stripe"].values["MaterialBindings"][0], {})
        gone = solid.values["Material"]
        solid.values["Material"] = dress(gone, "mule")
        owner.values["Material"] = dress(owner.values["Material"], "mule blanket, owner's colour")
        mule.values["MaterialBindings"] = [solid, owner]
        mule.values["Name"] = "mule19"
        old = [mp.values["Map"].values["Texture"] for mp in gone.values["Maps"]]
        maps = [mp.values["Map"] for mp in gone.values["Maps"]]
        root.values["Materials"] = [m for m in root.values["Materials"] if m is not gone and all(m is not x for x in maps)]
        root.values["Textures"] = [t for t in root.values["Textures"] if all(t is not x for x in old)]

        order = np.r_[np.where(~self.blanket)[0], np.where(self.blanket)[0]]
        tris = self.triangles[order]
        facing = gr2_parts.face_normals_ok(self.positions, self.normals, tris)
        if facing < 0.9:
            raise ValueError(f"only {facing:.0%} of the mule's triangles face outward")
        tan = srp.tangents(self.positions, self.normals, self.uvs, tris)
        binds = {b.values["BoneName"].lower(): b for b in mule.values["BoneBindings"]}
        names = [b.values["BoneName"].lower() for b in mule.values["BoneBindings"]]
        slot = [names.index("pm_%02d" % (24 + j)) for j in range(len(NAMES))]
        verts = mule.values["PrimaryVertexData"].values["Vertices"]
        raw = bytearray()
        for i in range(len(self.positions)):
            top = np.argsort(-self.weights[i], kind="stable")[:4]
            w = np.round(self.weights[i][top] * 255).astype(int)
            w[0] += 255 - w.sum()
            cols = {"Position": self.positions[i], "Normal": self.normals[i], "Tangent": tan[i],
                    "TextureCoordinates0": self.uvs[i]}
            for _kind, member, _ref, width in verts.spec.members:
                if member == "BoneWeights":
                    raw += bytes(int(x) for x in w)
                elif member == "BoneIndices":
                    raw += bytes(slot[j] if x else 0 for j, x in zip(top, w))
                else:
                    raw += struct.pack(f"<{width}f", *cols[member])
        mule.values["PrimaryVertexData"].values["Vertices"] = Flat(verts.spec, raw, len(self.positions))
        topo = mule.values["PrimaryTopology"].values
        flat = tris.ravel().tolist()
        topo["Indices16"] = Flat(topo["Indices16"].spec, struct.pack(f"<{len(flat)}H", *flat), len(flat))
        first = int((~self.blanket).sum())
        topo["Groups"] = Flat(topo["Groups"].spec, struct.pack("<6i", 0, 0, first, 1, first, len(tris) - first), 2)
        for j, b in enumerate(NAMES):
            on = self.weights[:, j] > 0.02
            box = self.local[b][on] if on.any() else np.zeros((1, 3))
            v = binds["pm_%02d" % (24 + j)].values
            v["OBBMin"], v["OBBMax"] = tuple(box.min(0).tolist()), tuple(box.max(0).tolist())
        for name in ("harness20", "harness21", "harness22", "harness23"):
            m = meshes[name]
            v = m.values["PrimaryVertexData"].values["Vertices"]
            size = len(v.raw) // v.count
            at = 0
            for kind, member, _ref, width in v.spec.members:
                if member == "Position":
                    break
                at += 4 * width if kind == gr2.REAL32 else width
            raw = bytearray(v.raw)
            p = np.array([struct.unpack_from("<3f", raw, k * size + at) for k in range(v.count)])
            p = self._harness(p)
            for k in range(v.count):
                struct.pack_into("<3f", raw, k * size + at, *p[k])
            m.values["PrimaryVertexData"].values["Vertices"] = Flat(v.spec, raw, v.count)
            bind = m.values["BoneBindings"][0]
            local = srp._to_bone(root, bind.values["BoneName"], p)
            bind.values["OBBMin"], bind.values["OBBMax"] = tuple(local.min(0).tolist()), tuple(local.max(0).tolist())
        return gr2_parts.gr2_write_serialize(root, doc)

    def gait(self):
        """(length, t -> the mule's bones on our rig, before `move`) of the stock horse's walk in the tow.
        Its poses keep the runtime's scales: the left side's bones are mirrored by one."""
        from aoe3game import anim_check as ac, gr2
        from plasencia_unit import FALCONET
        model = ac.Model.of_root(gr2.load(self.stock).root(), name="falconet")
        clip = ac.Clip.of_root(gr2.load(self.game.granny(FALCONET + "falconet_walk")).root(), "falconet_walk")
        at = [model.index[b] for b in NAMES]

        def spine(pose):
            return (pose[at[NAMES.index("hs bone chest")]][2, 3] + pose[at[NAMES.index("hs bone pelvis")]][2, 3]) / 2
        middle = np.mean([spine(ac.pose(model, clip, t)) for t in np.linspace(0.0, clip.duration, 12, endpoint=False)])

        def bones(t, where):
            pose = ac.pose(model, clip, t)
            out = []
            for b, i in zip(NAMES, at):
                m = np.eye(4)
                m[:3, :3] = unscaled(pose[i])[0][:3, :3] @ self.axes[b].T
                m[:3, 3] = HORSE_SCALE * pose[i][:3, 3] + (0.0, 0.0, where - HORSE_SCALE * middle)
                out.append(m)
            return out
        return clip.duration, bones

    def trot(self):
        """(times, poses) of the tow on the move, before `move`: a true loop at the unit's speed."""
        from aoe3game import gr2, gr2_anim as ga
        from plasencia_moves import LEGS, Body, at, rot_x
        from plasencia_unit import FIRST_MAN, FPS, MIRROR, PEOPLE, Unit, man, rigid, stock_bone
        old = ga.Animation.load(self._read("p500_trot"))
        home = [np.array(w) for w in self.rig.pose(old, 0.0)]
        unit = Unit(self.src)
        hat = np.linalg.inv(home[man("Bip01 Head")]) @ home[man("Hat")]
        people = range(FIRST_MAN, FIRST_ANIMAL)
        stock = ga.Rig.of(gr2.load(self.game.granny(WALKER)).root())
        index = {n.lower(): i for i, n in enumerate(stock.names)}
        clip = ga.Animation.load(self.game.granny(WALK))
        pel = man("Bip01 Pelvis")
        body = Body(unit)

        def walker(phase):
            """The settler's pose on our gunner (a stock man mirrored), his hips where they were."""
            w = stock.pose(clip, phase % 1.0 * clip.duration)
            pose = [m.copy() for m in home]
            for n in PEOPLE:
                if n != "Hat":
                    pose[man(n)] = MIRROR @ rigid(np.array(w[index[stock_bone(n)]])) @ MIRROR
            pose[pel][0, 3], pose[pel][2, 3] = ASIDE, home[pel][2, 3]
            unit.chain(pose)
            feet = {s: at(pose, LEGS[s][2]) for s in LEGS}
            pose[pel][1, 3] -= DIP
            unit.chain(pose)
            for s, foot in feet.items():
                foot[2] = pose[pel][2, 3] + (foot[2] - pose[pel][2, 3]) * REACH
                body.reach(pose, LEGS[s], foot)
            pose[man("Hat")] = pose[man("Bip01 Head")] @ hat
            return pose

        def soles(poses):
            return min(p[man(f"Bip01 {s} Foot")][1, 3] for p in poses for s in "LR")
        lift = soles([[np.array(w) for w in self.rig.pose(old, t)] for t in np.linspace(0.0, 1.0, 25)]) - \
            soles([walker(p) for p in np.linspace(0.0, 1.0, 48, endpoint=False)])

        gait, beast = self.gait()
        length = gait * GAITS
        where = float((home[FIRST_ANIMAL + NAMES.index("hs bone chest")][2, 3]
                       + home[FIRST_ANIMAL + NAMES.index("hs bone pelvis")][2, 3]) / 2)
        times = np.linspace(0.0, length, int(round(length * FPS)) + 1)
        poses = []
        for t in times:
            u = 0.0 if t == times[-1] else t / length
            pose = [m.copy() for m in home]
            he = walker(u * WALKS)
            for i in people:
                pose[i] = he[i]
                pose[i][1, 3] += lift
            for j, m in enumerate(beast(u * GAITS % 1.0 * gait, where)):
                pose[FIRST_ANIMAL + j] = m
            turn = rot_x(2 * math.pi * WHEEL_TURNS * t / length)[:3, :3]       # rolling towards +z
            for i in (2, 3):
                pose[i][:3, :3] = turn @ home[i][:3, :3]
            poses.append(pose)
        self.trot_report = {"length": length, "his stride": length / WALKS}
        return times, poses

    def trace_at(self, z):
        """The middle of the trace on the gunner's side at a depth z of the tow, the harness fitted."""
        best = None
        for name in ("harness22", "harness23"):
            p = self._harness(np.asarray(part_named(self.travel, name)["positions"]))
            w = (self.to_tow @ np.c_[p, np.ones(len(p))].T).T[:, :3]
            if w[:, 0].mean() > 0:
                order = np.argsort(w[:, 2])
                best = np.array([np.interp(z, w[order, 2], np.convolve(np.pad(w[order, k], 6, mode="edge"),
                                                                       np.ones(13) / 13, mode="valid"))
                                 for k in range(3)])
        return best

    def palm(self, hand):
        """The middle of a hand's skin in its own bone's space (`hand`: a name of the gunner's bones)."""
        from aoe3game import gr2_parts
        from plasencia_unit import man
        bone = self.rig.names[man(hand)].lower()
        frame = bind_frames(self.travel)[bone]
        found = []
        for part in gr2_parts.mesh_parts(self.travel):
            names = [n.lower() for n in part["skin_names"]]
            if bone in names:
                on = np.asarray(part["vertex_bone"]) == names.index(bone)
                found.append(np.asarray(part["positions"])[on])
        p = np.concatenate(found)
        return (np.linalg.inv(frame) @ np.append((p.min(0) + p.max(0)) / 2, 1.0))[:3]

    def lead(self, poses):
        """His hand on the mule's side, the still one of the march, on the trace; the free arm's swing
        brought down to SWING of the clip's."""
        from plasencia_moves import ARMS, Body, at, turn_onto
        from plasencia_unit import Unit, man
        body = Body(Unit(self.src))
        side = min(ARMS, key=lambda s: at(poses[0], ARMS[s][0])[0])            # the shoulder nearer the mule
        z = float(np.mean([at(p, ARMS[side][0])[2] for p in poses])) + 0.12
        grip = self.trace_at(z) + (0.0, 0.03, 0.0)                             # the palm on the top of the bar
        palm = self.palm(ARMS[side][2])
        free = "R" if side == "L" else "L"
        down = np.array([0.12, -1.0, 0.0])
        down /= np.linalg.norm(down)
        gap = 0.0
        for p in poses:
            arm = at(p, ARMS[free][2]) - at(p, ARMS[free][0])                  # turned whole, from the shoulder
            body.turn(p, ARMS[free][0], turn_onto(arm, down + (arm / np.linalg.norm(arm) - down) * SWING))
            for _ in range(8):                                                 # the hand turns with the arm
                hand = p[man(ARMS[side][2])]
                body.reach(p, ARMS[side], grip - hand[:3, :3] @ palm, keep_end=False)
            hand = p[man(ARMS[side][2])]
            gap = max(gap, float(np.linalg.norm((hand @ np.append(palm, 1.0))[:3] - grip)))
        self.trot_report["his palm from the trace, cm"] = gap * 100
        return poses

    def write(self, folder):
        """The unit's files in `folder`, as --src had them, with the tow model, its idle and its trot
        made again for the mule. The changes of mode are left as they were (full_size_tow reads them)."""
        import shutil
        from aoe3game import gr2_anim as ga
        from plasencia_unit import write_clip
        os.makedirs(folder, exist_ok=True)
        for f in os.listdir(self.src):
            if f.lower().endswith(".gr2"):
                shutil.copyfile(os.path.join(self.src, f), os.path.join(folder, f))
        with open(os.path.join(folder, MODEL_FILE["travel"]), "wb") as fh:
            fh.write(self.model())
        made = {}
        for name in ("p500_harnessed", "p500_trot"):
            if name == "p500_trot":
                times, poses = self.trot_times, self.lead(self.trot_poses)
            else:
                clip = ga.Animation.load(self._read(name))
                n = max(1, int(round(clip.duration / clip.timestep)))
                times = np.linspace(0.0, clip.duration, n + 1)
                poses = [[np.array(w) for w in self.rig.pose(clip, float(t))] for t in times]
            self.move(poses)
            with open(os.path.join(folder, name + ".gr2"), "wb") as fh:
                fh.write(write_clip(self.rig, name, times, poses))
            made[name] = ("travel", times[-1])
        return made


def withers(mule, pose):
    """The height of its back over the shoulders in a pose, for the report."""
    v = mule.skin(pose)
    j = NAMES.index("hs bone chest")
    on = mule.weights[:, j] > 0.5
    return float(v[on, 1].max()) if on.any() else math.nan
