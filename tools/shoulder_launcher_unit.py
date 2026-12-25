# SPDX-License-Identifier: GPL-3.0-or-later
"""A rocket launcher carried and fired from the shoulder, as the stock Abus gunner does with his gun.

A unit whose launcher stands on a tripod all the time, pushed about by its gunner with a falconet's clips,
becomes one man with one mode, as the Abus gunner: the tube nearly flat on his shoulder when he walks, its
muzzle ahead; upright beside him at rest; and on its two front legs, pointed up by `AIM` degrees, from his
first shot until he moves. The man and his hat stay the mod's own models; his clips are the Abus gunner's put
on his skeleton (aoe3game.gr2_retarget), with the hands and feet solved again, because his shins and forearms
are shorter and the tube is thicker than the gun, and some of his own.

- **The launcher** (`Launcher`): the mod's model in four pieces (tube with its rod, two front legs,
  rear leg), each on a bone of its own, in the frame of the tube: y along it to the muzzle, z to the
  side of the legs, the origin in the middle of its rear end. The Abus gun's bone has the same axes.
- **The man** (`Man`): the Abus clip at a time, on his skeleton, with the launcher in place of the gun.

--game reads everything from a copy of the game with the mod; --out gets, a folder a unit, its model, its
clips, its animation file and the job for tools/check_anim.py. Its outputs hold a game's models' sizes: keep them out of the repository.
"""
import argparse
import json
import math
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

from aoe3game import gr2, gr2_anim as ga, gr2_parts, gr2_pose as gp  # noqa: E402
from aoe3game.gr2_retarget import Retarget  # noqa: E402

AIM = 20.0                      # degrees the tube points up when he is ready and as he fires
TUBE = "bone_tube"
LEGS = ("bone_leg_l", "bone_leg_r", "bone_leg_rear")
GUN = "bone_cannon"
CLOSER = 0.12                   # the rod under the tube goes this much nearer to it, to fit on a shoulder
ARM = {s: tuple(f"bip01 {s} {b}" for b in ("upperarm", "forearm", "hand")) for s in "lr"}
LEG = {s: tuple(f"bip01 {s} {b}" for b in ("thigh", "calf", "foot")) for s in "lr"}
Z = np.array([0.0, 0.0, 1.0])


def apply(m, pts):
    pts = np.asarray(pts, np.float64)
    return pts @ m[:3, :3].T + m[:3, 3]


def frame(rot, pos):
    m = np.eye(4)
    m[:3, :3] = rot
    m[:3, 3] = pos
    return m


def turn_between(a, b):
    """The smallest turn (3 x 3) that takes direction a to direction b."""
    a, b = gp.unit(a), gp.unit(b)
    axis = np.cross(a, b)
    s, c = float(np.linalg.norm(axis)), float(a @ b)
    if s < 1e-9:
        return np.eye(3) if c > 0 else 2 * np.outer(gp.unit(np.cross(a, [0.3, 0.5, 0.8])), gp.unit(np.cross(a, [0.3, 0.5, 0.8]))) - np.eye(3)
    return gp.axis_matrix(axis / s, math.degrees(math.atan2(s, c)))


class Launcher:
    """The launcher's pieces in the frame of its tube."""

    def __init__(self, data):
        part = gr2_parts.mesh_parts(data)[0]
        c, s = ga.Rig.of(gr2.load(data).root()).basis.to(ga.STOCK)
        pos, nrm = s * part["positions"] @ c.T, part["normals"] @ c.T
        tris = part["triangles"][:, ::-1] if np.linalg.det(c) < 0 else part["triangles"]
        comp = gr2_parts.components(part["positions"], part["triangles"], 3)
        sets = {k: np.unique(tris[comp == k]) for k in range(comp.max() + 1)}
        self.part, self.tris = part, tris

        def axis(k):
            p = pos[sets[k]]
            return np.linalg.svd(p - p.mean(0), full_matrices=False)[2][0]
        tube = max(sets, key=lambda k: int((comp == k).sum()))
        along = axis(tube)
        rod = max((k for k in sets if k != tube), key=lambda k: abs(axis(k) @ along))
        legs = [k for k in sets if k not in (tube, rod)]
        pair = max(legs, key=lambda k: np.ptp(pos[sets[k]][:, 0]))              # the two front legs, one piece
        rear = next(k for k in legs if k != pair)
        middle = pos[sets[tube]].mean(0)
        if (pos[sets[pair]].mean(0) - middle) @ along < 0:
            along = -along
        down = pos[sets[pair]].mean(0) - middle
        down = gp.unit(down - (down @ along) * along)
        rot = np.stack([np.cross(along, down), along, down])                    # rows: the tube's x, y, z
        q = (pos - middle) @ rot.T
        ends = q[sets[tube]][:, 1]
        centre = (q[sets[tube]].min(0) + q[sets[tube]].max(0)) / 2
        q -= [centre[0], ends.min(), centre[2]]
        q[np.concatenate([sets[k] for k in (rod, pair, rear)]), 2] -= CLOSER    # its struts go into the tube
        self.pos, self.nrm = q, nrm @ rot.T
        self.length = float(np.ptp(ends))
        self.radius = float(np.ptp(q[sets[tube]][:, 0]) / 2)
        self.piece = np.zeros(len(tris), np.int64)                              # 0 the tube, 1.. a leg of LEGS
        self.piece[comp == rear] = 3
        for i in np.where(comp == pair)[0]:
            x = q[tris[i], 0]
            self.piece[i] = 1 if x[np.abs(x).argmax()] < 0 else 2
        self.pivot, self.tip, self.reach = {}, {}, {}
        for n, bone in enumerate(LEGS, 1):
            v = q[np.unique(tris[self.piece == n])]
            far = np.linalg.norm(v * [1, 0, 1], axis=1)
            self.pivot[bone] = v[far < far.min() + 0.15 * np.ptp(far)].mean(0)
            self.tip[bone] = v[far > far.max() - 0.05 * np.ptp(far)].mean(0)
            self.reach[bone] = float(np.linalg.norm(self.tip[bone] - self.pivot[bone]))

    def folded(self):
        """{leg: its frame in the tube's} with the three legs shut against the rod."""
        out = {}
        for n, bone in enumerate(LEGS):
            front = bone != LEGS[2]
            way = np.array([(-0.012, 0.012, 0.0)[n], -1.0 if front else 1.0, 0.0])
            at = self.pivot[bone] + [(-0.045, 0.045, 0.0)[n], 0.0, 0.0]
            if not front:                                                       # no further than the muzzle
                at[1] += min(0.0, self.length - 0.03 - (at[1] + self.reach[bone]))
            out[bone] = frame(turn_between(self.tip[bone] - self.pivot[bone], way), at)
        return out

    def standing(self, tube, tips):
        """The front legs' frames in the tube's for their tips on two points of the ground (or as near as
        they reach), the rear leg shut. `tube`: the tube's frame in the world."""
        out, inv = self.folded(), np.linalg.inv(tube)
        for bone, tip in zip(LEGS[:2], tips):
            way = apply(inv, tip) - self.pivot[bone]
            out[bone] = frame(turn_between(self.tip[bone] - self.pivot[bone], way), self.pivot[bone])
        return out

    def ground(self, tube, spread, ahead=None):
        """Where the front legs' tips stand for a tube's frame: `spread` to each side of the tube, as far
        ahead as their length allows."""
        out = []
        for side, bone in zip((-1.0, 1.0), LEGS[:2]):
            p = apply(tube, self.pivot[bone])
            flat = self.reach[bone] ** 2 - (p[1] - 0.02) ** 2 - spread ** 2
            z = p[2] + (math.sqrt(max(flat, 0.0)) if ahead is None else ahead)
            out.append(np.array([p[0] + side * spread, 0.02, z]))
        return out

    def lowest(self, tube, legs):
        """The height of its lowest point."""
        return min(q[0][np.unique(q[1]), 1].min() for q in self.items(tube, legs, None))

    def items(self, tube, legs, texture=None):
        """What a drawing of it needs: [(points, triangles, uvs, texture, colour)]."""
        out = []
        uv = np.stack([self.part["uvs"][:, 0], 1.0 - self.part["uvs"][:, 1]], 1)
        for n, bone in enumerate((None,) + LEGS):
            m = tube if bone is None else tube @ legs[bone] @ frame(np.eye(3), -self.pivot[bone])
            out.append((apply(m, self.pos), self.tris[self.piece == n], uv, texture, (120, 85, 50)))
        return out


class Skin:
    """A model drawn on world frames of its bones: {lower-case bone: 4 x 4} in the stock axes."""

    def __init__(self, data, texture=None):
        root = gr2.load(data).root()
        self.rig, self.texture, self.meshes = ga.Rig.of(root), texture, []
        self.c, self.s = self.rig.basis.to(ga.STOCK)
        binds = {}
        for b in root.get("Models")[0].get("Skeleton").get("Bones"):
            m = np.linalg.inv(np.asarray(b.get("InverseWorldTransform"), np.float64).reshape(4, 4).T)
            binds[b.get("Name").lower()] = ga.convert_frame(m, self.c, self.s)
        from aoe3game import gr2_mesh
        for m in gr2_mesh.read(data)["meshes"]:
            p = self.s * m["file_positions"].astype(np.float64) @ self.c.T
            names = [n.lower() for n in m["skin_names"]] or [self.rig.names[0].lower()]
            local = {n: apply(np.linalg.inv(binds[n]), p) for n in names}
            w = m["vertex_weights4"].astype(np.float64) if m["vertex_weights4"] is not None else np.ones((len(p), 1))
            b = m["vertex_bones4"] if m["vertex_bones4"] is not None else np.zeros((len(p), 1), np.int64)
            self.meshes.append((names, local, b, w / np.maximum(w.sum(1, keepdims=True), 1e-9), m["triangles"], m["uvs"]))

    def points(self, pose):
        out = []
        for names, local, bones, weights, _t, _u in self.meshes:
            p = np.zeros((len(bones), 3))
            for i, n in enumerate(names):
                w = np.where(bones == i, weights, 0.0).sum(1)
                if w.any():
                    p += w[:, None] * apply(pose[n], local[n])
            out.append(p)
        return out

    def items(self, pose):
        return [(p, m[4], m[5], self.texture, (150, 120, 90)) for p, m in zip(self.points(pose), self.meshes)]

    def middle(self, bone):
        """The middle of the skin of a bone, in the bone's frame."""
        for names, local, bones, weights, _t, _u in self.meshes:
            if bone in names:
                p = local[bone][bones[np.arange(len(bones)), weights.argmax(1)] == names.index(bone)]
                if len(p):
                    return (p.min(0) + p.max(0)) / 2
        raise KeyError(bone)


STOCK_LOOPS = ("walk", "jog", "run", "idle", "bored")


LIES = 0.10                         # the tube's middle over the ground when it lies there


def around(clip):
    """Makes the curves of a loop go on past its ends, as the runtime plays them: without it the reader holds
    the last points of the stock clips' sparse curves, and the loop stops for a moment at its seam."""
    for tr in clip.tracks.values():
        for c in (tr.position, tr.orientation):
            n = len(c.knots) if c is not None else 0
            if n < 4 or c.degree < 1:
                continue
            k, p, d = c.knots, c.controls, c.knots[-1] - c.knots[0]
            before, after = p[-4:-1].copy(), p[1:4].copy()
            if c.dim == 4:                                  # one side of the sphere for the turns
                before *= np.sign(before[-1] @ p[0]) or 1.0
                after *= np.sign(after[0] @ p[-1]) or 1.0
            c.knots, c.controls = np.concatenate([k[-4:-1] - d, k, k[1:4] + d]), np.concatenate([before, p, after])


def lerp_turn(a, b, w):
    """The turn (3 x 3) a share w of the way from a's to b's, the short way."""
    return ga.quat_matrix(ga.slerp(ga.matrix_quat(a[:3, :3]), ga.matrix_quat(b[:3, :3]), w))[:3, :3]


class Man:
    """The gunner in the Abus gunner's clips, with the launcher where the gun was."""

    def __init__(self, gunner, abus, clips, launcher):
        """gunner, abus: the bytes of their models; clips: {name: bytes} of the Abus gunner's."""
        self.skin, self.abus, self.launcher = Skin(gunner), Skin(abus), launcher
        self.rig = self.skin.rig
        for bone in ("bone_master", "gunner_parent"):       # he stood beside a falconet: now at the unit's own place
            if self.rig.has(bone):
                i = self.rig.index[bone]
                self.rig.rest[i] = (np.zeros(3), self.rig.rest[i][1])
        self.clips = {k: ga.Animation.load(v) for k, v in clips.items()}
        for k in STOCK_LOOPS:
            around(self.clips[k])
        self.sole = {s: self._sole(s) for s in "lr"}
        self.move = Retarget(self.abus.rig, self.rig)
        self.rest = self.rig.by_name(self.rig.rest_worlds())
        src = self.abus.rig.by_name(self.abus.rig.rest_worlds())
        self.palm = {s: self.skin.middle(ARM[s][2]) for s in "lr"}
        self.src_palm = {s: self.abus.middle(ARM[s][2]) for s in "lr"}
        # his ankle and the Abus gunner's at rest, both standing flat: what one is from the other
        self.ankle = {s: (np.linalg.inv(src[LEG[s][2]]) @ np.append(
            src[LEG[s][2]][:3, 3] + [0.0, self.rest[LEG[s][2]][1, 3] - src[LEG[s][2]][1, 3], 0.0], 1.0))[:3] for s in "lr"}
        self.bends = {}
        for part, chain, sign in ((p, c, g) for p, c, g in (("arm", ARM, 1.0), ("leg", LEG, -1.0))):
            for s in "lr":
                # the hinge's normal in the upper bone's frame, as a limb bent the right way has it
                up = self.rest[chain[s][0]]
                a, b = self.rest[chain[s][0]][:3, 3], self.rest[chain[s][1]][:3, 3]
                self.bends[s, part] = up[:3, :3].T @ gp.unit(np.cross(b - a, sign * Z))
        self.face = self.rest["bip01 head"][:3, :3].T @ Z

    def _sole(self, side):
        """The skin of his foot, in its bone's frame."""
        names, local, bones, weights, _t, _u = self.skin.meshes[0]
        i = names.index(LEG[side][2])
        return local[LEG[side][2]][bones[np.arange(len(bones)), weights.argmax(1)] == i]

    def source(self, clip, t):
        """(the Abus gunner's pose, his gun's frame) at a time of one of his clips. At the very end of a clip
        that is no loop the reader has no curve left: a hair before it."""
        a = self.clips[clip]
        at = lambda x: self.abus.rig.by_name(self.abus.rig.pose(a, x, ga.STOCK))      # noqa: E731
        if clip in STOCK_LOOPS:                             # they turn back sharply at the seam: rounded there
            x = t % a.duration
            near = 1.0 - min(x, a.duration - x) / 0.12
            p = at(x)
            if near > 0:
                p = gp.blend(self.abus.rig, p, gp.blend(self.abus.rig, at(x - 0.05), at(x + 0.05), 0.5),
                             (0.35 if clip == "run" else 0.75) * gp.smooth(near))
        else:
            p = at(min(t, a.duration - 1e-3))
        return p, p[GUN]

    def carried(self, src):
        """His pose for one of the Abus gunner's: same turns, thighs hung from the pelvis, soles where they were."""
        p = self.rig.by_name(self.move.worlds(src))
        pel = p["bip01 pelvis"] @ np.linalg.inv(self.rest["bip01 pelvis"])
        for s in "lr":
            p = gp.set_frame(p, self.rig, LEG[s][0], frame(p[LEG[s][0]][:3, :3], (pel @ self.rest[LEG[s][0]])[:3, 3]))
            p = self.limb(p, s, "leg", apply(src[LEG[s][2]], self.ankle[s]), p[LEG[s][2]][:3, :3])
        return self.grounded(p)

    def grounded(self, p):
        """No sole under the ground: his feet are longer than the Abus gunner's, and tip as his do."""
        for s in "lr":
            foot = p[LEG[s][2]]
            low = apply(foot, self.sole[s])[:, 1].min()
            if low < 0:
                p = self.limb(p, s, "leg", foot[:3, 3] - [0.0, low, 0.0], foot[:3, :3])
        return p

    def limb(self, pose, side, part, target, end=None, pole=None):
        chain = (ARM if part == "arm" else LEG)[side]
        a, b, c = (pose[n][:3, 3] for n in chain)
        if pole is None:
            line = gp.unit(c - a)
            pole = (b - a) - ((b - a) @ line) * line
            if part == "leg":                               # a straight knee says nothing: it points with the foot
                ahead = pose[chain[2]][:3, :3] @ self.rest[chain[2]][:3, :3].T @ Z
                pole = pole + 0.08 * gp.unit(ahead - (ahead @ line) * line)
            elif np.linalg.norm(pole) < 1e-4:
                pole = pose[chain[0]][:3, :3] @ self.rest[chain[0]][:3, :3].T @ -Z
        return gp.two_bone_ik(pose, self.rig, *chain, target, pole, Z, Z, end, self.bends[side, part])

    def hand(self, pose, side):
        return apply(pose[ARM[side][2]], self.palm[side])

    def put_palm(self, pose, side, target, pole=None, turns=14):
        """The arm solved so that the palm, not the wrist, is at `target`."""
        for _ in range(turns):
            h = pose[ARM[side][2]]
            pose = self.limb(pose, side, "arm", np.asarray(target) - h[:3, :3] @ self.palm[side], pole=pole)
        return pose

    def turned(self, pose, bone, rot):
        return gp.transform_branch(pose, self.rig, bone, gp.about(pose[bone][:3, 3], rot))

    def looking(self, pose, target, weight=1.0):
        """Neck and head turned to a point."""
        for bone, share in (("bip01 neck", 0.4), ("bip01 head", 1.0)):
            now = pose["bip01 head"][:3, :3] @ self.face
            want = gp.unit(np.asarray(target, np.float64) - pose["bip01 head"][:3, 3])
            r = turn_between(now, want)
            pose = self.turned(pose, bone, lerp_turn(np.eye(3), r, share * weight))
        return pose

    # ----------------------------------------------------------------------------------------------
    # The launcher on him

    ON = 0.52                       # units of the tube behind the shoulder it rests on when he aims
    OVER = 0.22                     # the middle of the tube over his shoulder's joint: the rod on his shoulder
    CROUCH = 0.13                   # how much lower his hips are than the Abus gunner's as he aims
    SPREAD = 0.42                   # each front leg's tip from the middle, standing
    KICK = 8.0                      # degrees the shot throws the muzzle up
    BACK = 0.98                     # units of the tube behind his shoulder when he carries it: its middle, in balance
    CARRY = {"walk": 9.0, "jog": 9.0, "run": 6.0}           # degrees the muzzle points up then
    ROLL = 45.0                     # degrees it is turned on itself then: its shut legs below and outside his shoulder
    TAKE = (1.52, 100.0)            # his palm on it then, ahead of the shoulder and on top
    BESIDE = (1.42, 100.0)          # and on the tube that stands beside him
    DOWN = (62.0, 0.33, 0.02)       # the tube set down to load: its slope, and where its rear end stands (x, z)
    ASIDE = np.array([-0.12, 0.0, -0.08])   # his place beside it then, from the Abus gunner's
    GAZE = 3.0                      # degrees up he looks as he aims: along the ground ahead, at who he fires at
    HOLD = {"r": (0.84, 60.0), "l": (0.90, -45.0)}      # each palm on the tube as he aims: along it, around it
    POLE = {"r": np.array([0.55, -0.8, -0.1]), "l": np.array([-0.5, -0.85, 0.0])}      # where his elbows point as he aims
    LOW, BEHIND = np.array([0.6, -0.1, -0.8]), np.array([0.55, 0.0, -0.85])     # and the right one as he loads
    HIGH, SIDE = np.array([0.8, -0.55, -0.1]), np.array([0.7, -0.4, -0.55])

    def sloped(self, degrees, at, yaw=0.0):
        """A tube's frame that points ahead and up, its rear end at a point."""
        a = math.radians(degrees)
        m = np.stack([[1.0, 0.0, 0.0], [0.0, math.sin(a), math.cos(a)], [0.0, -math.cos(a), math.sin(a)]], 1)
        return frame(gp.axis_matrix((0, 1.0, 0), yaw) @ m, at)

    def aimed(self, shoulder, degrees, side=0.03, on=None, yaw=0.0):
        """The tube's frame on a shoulder's joint, its muzzle ahead and up."""
        m = self.sloped(degrees, (0, 0, 0), yaw)
        m[:3, 3] = np.asarray(shoulder) + [side, 0.0, 0.0] - m[:3, 2] * self.OVER - m[:3, 1] * (self.ON if on is None else on)
        return m

    def grip(self, tube, along, around, off=0.035):
        """A palm's place on the tube: `along` it, `around` it in degrees (0 under it, 90 on his right)."""
        a = math.radians(around)
        r = self.launcher.radius + off
        return apply(tube, [r * math.sin(a), along, r * math.cos(a)])

    def loader(self, t, b):
        """The Abus gunner's pose for a moment of the reload: his own beats, without the priming of the pan."""
        tau = keyed(t, ((0.0, 0.0), (b["down"], 0.70), (b["took"], 1.02), (b["pushed"], 1.25), (b["up"], 1.27)))
        a = self.source("reload", tau)[0]
        u = gp.smooth((t - b["pushed"]) / (0.6 * (b["on"] - b["pushed"])))
        if u <= 0:
            return a
        late = keyed(t, ((b["pushed"], 2.20), (b["up"] + 0.45 * (b["on"] - b["up"]), 2.22), (b["on"], 2.38), (b["end"], 2.64)))
        return gp.blend(self.abus.rig, a, self.source("reload", late)[0], u)

    def stance(self, clip, tau, w=1.0, rise=0.0, sink=(0.0, 0.0, 0.0), bend=0.0, breath=0.0):
        """His body in the Abus gunner's shot or reload: `w` 1 aiming under the tube, 0 beside the tube he
        loads. `rise`: how much of the crouch the clip's own dip already gives. For the reload `tau` is his
        pose (`loader`)."""
        src = tau if clip == "reload" else self.source(clip, tau)[0]
        p = self.carried(src)
        feet = {s: p[LEG[s][2]].copy() for s in "lr"}
        if clip == "reload":                                # his right foot steps ahead: to its new place
            z = feet["r"][2, 3]
            feet["r"][:3, 3] += self.ASIDE * float(np.clip((z + 0.46) / 0.51, 0.0, 1.0))
        move = w * np.array([-0.05, -max(0.0, self.CROUCH - rise), 0.0]) + (1 - w) * (self.ASIDE * [0.8, 1, 1] + sink)
        p = gp.translate(p, self.rig, "bip01", move + [0.0, -0.007 * breath, 0.0])
        lean = gp.axis_matrix((0, 0, 1), 6.0 * w) @ gp.axis_matrix((1, 0, 0), -4.0 * w + bend * (1 - w) + 0.9 * breath)
        p = self.turned(p, "bip01 spine", lean)
        for s in "lr":
            p = self.limb(p, s, "leg", feet[s][:3, 3], feet[s][:3, :3])
        return self.turned(p, "bip01 head", gp.axis_matrix((0, 0, 1), 12.0 * w))

    def sunk(self, p, by):
        """His hips moved up or down, his feet where they are."""
        feet = {s: p[LEG[s][2]].copy() for s in "lr"}
        p = gp.translate(p, self.rig, "bip01", (0.0, by, 0.0))
        for s in "lr":
            p = self.limb(p, s, "leg", feet[s][:3, 3], feet[s][:3, :3])
        return p

    def watch(self, p, w, tube, target=None, turn=0.0):
        """His face: along the aim (`w` 1), or at the muzzle of the tube he loads."""
        eye = p["bip01 head"][:3, 3]
        aim = np.array([0.02, math.sin(math.radians(self.GAZE)), math.cos(math.radians(self.GAZE))])
        if turn:
            aim = gp.axis_matrix((0, 1, 0), turn) @ aim
        near = gp.unit((apply(tube, [0.0, self.launcher.length - 0.15, 0.0]) if target is None else target) - eye)
        chest = p["bip01 spine1"][:3, :3] @ self.rest["bip01 spine1"][:3, :3].T     # no further than his neck turns
        x, y, z = chest.T @ gp.unit(w * aim + (1 - w) * near)
        yaw, up = math.atan2(x, z), math.asin(float(np.clip(y, -1, 1)))
        yaw, up = float(np.clip(yaw, -1.1, 1.1)), float(np.clip(up, -0.62, 0.64))
        way = chest @ [math.sin(yaw) * math.cos(up), math.sin(up), math.cos(yaw) * math.cos(up)]
        return self.looking(p, eye + 5.0 * way, w + (1 - w) * 0.85)

    def on_legs(self, tube):
        """The legs' frames for a tube: their tips on the ground as far ahead as they reach, which slides
        them out as the tube comes down; off the ground, hanging as they stood, when it is thrown up."""
        L = self.launcher
        if self._hang is None:
            _p, still = self.aim_pose()
            self._hang = [g - apply(still, L.pivot[b]) for g, b in zip(L.ground(still, self.SPREAD), LEGS)]
        tips = L.ground(tube, self.SPREAD)
        for i, bone in enumerate(LEGS[:2]):
            pivot = apply(tube, L.pivot[bone])
            if (pivot + self._hang[i])[1] >= 0.02:
                tips[i] = pivot + self._hang[i]
        return L.standing(tube, tips)

    _hang = None

    def hands(self, p, tube, right=None, left=None, elbow=None):
        """Both palms: each at a point, or where it holds the tube as he aims. `elbow`: where the right one points."""
        for s, at in (("r", right), ("l", left)):
            p = self.put_palm(p, s, self.grip(tube, *self.HOLD[s]) if at is None else at,
                              pole=elbow if s == "r" and elbow is not None else self.POLE[s])
        return p

    def aim_pose(self, breath=0.0, turn=0.0):
        """He waits: the tube on his shoulder, its two front legs on the ground: (pose, tube), hands not yet."""
        p = self.stance("attack", 0.0, breath=breath)
        p = self.watch(p, 1.0, None, target=np.zeros(3), turn=turn)
        return p, self.aimed(p["bip01 r upperarm"][:3, 3], AIM)

    # ----------------------------------------------------------------------------------------------
    # The clips: each gives (pose, tube, legs, rocket frame or None) at a time

    def ready(self, t, length):
        """Between two shots: ready to fire, breathing, his eyes along the ground ahead."""
        u = t / length
        p, tube = self.aim_pose((1 - math.cos(4 * math.pi * u)) / 2, 5.0 * math.sin(2 * math.pi * u))
        return self.hands(p, tube), tube, self.on_legs(tube), None

    def carry(self, clip, t):
        """He walks (or runs) with the tube in balance on his shoulder, its muzzle ahead, a hand on its front half.
        It gives a little with each step, a moment after his shoulder, and turns less than his chest."""
        p = self.carried(self.source(clip, t)[0])
        line = p["bip01 r upperarm"][:3, 3] - p["bip01 l upperarm"][:3, 3]
        yaw = 0.3 * math.degrees(math.atan2(-line[2], line[0]))
        give = (2.2 if clip == "run" else 1.2) * math.sin(4 * math.pi * (t / self.clips[clip].duration - 0.10))
        tube = self.aimed(p["bip01 r upperarm"][:3, 3], self.CARRY[clip] + give, on=self.BACK, yaw=yaw)
        tube = tube @ frame(gp.axis_matrix((0, 1.0, 0), self.ROLL), (0, 0, 0))
        p = self.put_palm(p, "r", self.grip(tube, *self.TAKE), pole=(0.7, -0.5, 0.2))
        return p, tube, self.launcher.folded(), None

    def upright(self, t, fist=0.0, sway=0.0, breath=0.0, gaze=None):
        """At rest: the tube stands beside him with its legs shut, his hand on it. `fist`: his left fist raised,
        0 to 1. `sway`: his weight on one leg or the other, -1 to 1. `gaze`: (which way he looks from his eyes, how much)."""
        p = self.carried(self.source("idle", t % self.clips["idle"].duration)[0])
        feet = {s: p[LEG[s][2]].copy() for s in "lr"}
        p = gp.translate(p, self.rig, "bip01", (0.025 * sway + 0.015, -0.012 * sway ** 2 - 0.006 * breath, 0.0))
        p = self.turned(p, "bip01 pelvis", gp.axis_matrix((0, 0, 1), -2.5 * sway))
        p = self.turned(p, "bip01 spine", gp.axis_matrix((0, 0, 1), 2.0 * sway) @ gp.axis_matrix((1, 0, 0), 1.0 * breath))
        for s in "lr":
            p = self.limb(p, s, "leg", feet[s][:3, 3], feet[s][:3, :3])
        if gaze:                                            # his arms hang from his neck's bone: before his hand
            p = self.looking(p, p["bip01 head"][:3, 3] + gaze[0], gaze[1])
        tube = self.source("idle", 0.0)[1].copy()
        tube[:3, 3] += [0.02, 0.0, 0.05]
        tube[1, 3] += 0.01 - self.launcher.lowest(tube, self.launcher.folded())
        still = p
        if fist > 0:
            p = self.turned(p, "bip01 spine", gp.axis_matrix((1, 0, 0), -7.0 * fist))
            low = self.hand(p, "l")
            high = p["bip01 l upperarm"][:3, 3] + [-0.12, 0.62, 0.16]
            way = low + (high - low) * fist + np.array([-0.16, 0.0, 0.22]) * math.sin(math.pi * fist)
            p = self.put_palm(p, "l", way, pole=(-0.9, -0.35, 0.1))
            p = self.looking(p, p["bip01 head"][:3, 3] + [-0.15, 0.9 * fist, 3.0], 0.8 * fist)
            p = gp.blend(self.rig, still, p, gp.smooth(fist / 0.35))
        return self.put_palm(p, "r", self.grip(tube, *self.BESIDE), pole=(0.8, -0.5, -0.4)), tube, self.launcher.folded(), None

    def idle(self, t, length):
        """He breathes, his weight goes from one leg to the other, and his eyes go along the ground ahead."""
        u = t / length
        return self.upright(t, 0.0, math.sin(2 * math.pi * u), (1 - math.cos(6 * math.pi * u)) / 2,
                            ([0.7 * math.sin(2 * math.pi * u - 0.6), 0.05, 3.0], 0.7))

    def bored(self, t, length):
        """He wipes his brow with his free hand, looks at the sky, and lets it drop."""
        b = [x * length for x in (0.10, 0.32, 0.36, 0.60, 0.80)]
        w = gp.smooth((t - b[0]) / (b[1] - b[0])) * (1 - gp.smooth((t - b[3]) / (b[4] - b[3])))       # 1: at his brow
        q, *rest = self.upright(t, 0.0, 0.8 * w, 0.0, ([-0.3, 0.55 * w, 3.0], 0.7 + 0.1 * w))
        wipe = gp.smooth((t - b[1]) / (b[3] - b[1]))
        head = q["bip01 head"]
        brow = head[:3, 3] + (head[:3, :3] @ self.face) * 0.17 + [0.09 - 0.17 * wipe, 0.17, 0.0]
        home = self.hand(q, "l")
        way = home + (brow - home) * w + np.array([-0.18, 0.0, 0.16]) * math.sin(math.pi * w)
        return gp.blend(self.rig, q, self.put_palm(q, "l", way, pole=(-0.9, -0.2, 0.35)), gp.smooth(w / 0.3)), *rest

    def shot(self, t, length):
        """The shot: he holds still until `FIRE`, is thrown back, and settles."""
        tau = keyed(t, ((0.0, 0.0), (FIRE, 0.0), (FIRE + 0.21, 0.45), (length, 1.56)))
        dip = self.source("attack", 0.0)[0]["bip01 pelvis"][1, 3] - self.source("attack", tau)[0]["bip01 pelvis"][1, 3]
        p = self.stance("attack", tau, rise=0.7 * dip)
        up = [math.degrees(math.asin(self.source("attack", x)[1][1, 1])) for x in (0.0, tau)]
        p = self.watch(p, 1.0, None, target=np.zeros(3))
        tube = self.aimed(p["bip01 r upperarm"][:3, 3], AIM + self.KICK * (up[1] - up[0]) / 18.0)
        home = gp.smooth((t - length + 0.25) / 0.25)
        if home > 0:
            q, still = self.aim_pose()
            p, tube = gp.blend(self.rig, p, q, home), mix(tube, still, home)
        return self.hands(p, tube), tube, self.on_legs(tube), None

    def reload(self, t, length):
        """The reload, its beats those of `BEATS` (seconds of the shorter clip), stretched to `length` less
        the time he waits on aim."""
        b = {k: v * length / BEATS["end"] for k, v in BEATS.items()}
        s = gp.smooth(t / b["down"]) * (1 - gp.smooth((t - b["up"]) / (b["on"] - b["up"])))       # 1: set down
        w = 1 - s
        reach = gp.smooth((t - b["took"]) / (b["over"] - b["took"])) * (1 - gp.smooth((t - b["pushed"]) / (b["back"] - b["pushed"])))
        knees = -0.13 * math.sin(math.pi * s) if t > b["pushed"] else -0.05 * math.sin(math.pi * s)     # he lifts with his legs
        p = self.stance("reload", self.loader(t, b), w, sink=np.array([0.02, 0.02, 0.07]) * reach, bend=9.0 * reach)
        p = self.sunk(p, knees)
        a, x, z = self.DOWN
        low = np.array([x, 0.01 + self.launcher.radius * math.cos(math.radians(a)), z])
        high = self.aimed(p["bip01 r upperarm"][:3, 3], AIM)
        out = 0.05 * math.sin(math.pi * s)                                      # past his hip
        tube = self.sloped(AIM + (a - AIM) * s, high[:3, 3] * w + low * s + [out, 0.0, 0.0])
        home = gp.smooth((t - length + 0.2) / 0.2)
        p = self.watch(p, w, tube)
        if home > 0:
            q, still = self.aim_pose()
            p, tube = gp.blend(self.rig, p, q, home), mix(tube, still, home)
        left = self.grip(tube, self.HOLD["l"][0] + 0.25 * s, self.HOLD["l"][1] - 20.0 * s)
        right, elbow, rocket = self.right_hand(t, b, p, tube, s)
        p = self.hands(p, tube, right, left, elbow)
        if rocket is not None:
            nose, turn = rocket
            rocket = frame(turn, self.hand(p, "r") + turn[:, 1] * nose)
        return p, tube, self.on_legs(tube), rocket

    def right_hand(self, t, b, p, tube, s):
        """(where his right palm goes, where its elbow points, (the rocket's middle from the palm along its
        axis, its turn) or None)."""
        L = self.launcher.length
        hip = p["bip01 pelvis"][:3, 3] + [0.27, 0.0, -0.17]
        late = self.grip(tube, 1.40, 80.0)
        mouth = lambda up: apply(tube, [0.0, L + up, 0.0])      # noqa: E731
        ways = ((b["down"], self.grip(tube, self.HOLD["r"][0] + 0.16, self.HOLD["r"][1]), self.LOW), (b["hip"], hip, self.BEHIND), (b["took"], hip, self.BEHIND),
                (b["over"], mouth(0.27), self.HIGH), (b["pushed"], mouth(0.04), self.HIGH), (b["back"], late, self.SIDE))
        bulge = {1: np.array([0.10, 0.0, 0.0]), 3: np.array([0.24, 0.0, 0.05]), 5: np.array([0.10, 0.05, 0.0])}
        if t <= ways[0][0]:
            at, elbow = self.grip(tube, self.HOLD["r"][0] + 0.16 * s, self.HOLD["r"][1]), self.POLE["r"] + (self.LOW - self.POLE["r"]) * s
        elif t >= ways[-1][0]:                                  # his hand slides back as the tube comes up
            u = gp.smooth((t - b["back"]) / (b["on"] - b["back"]))
            at = self.grip(tube, 1.40 + (self.HOLD["r"][0] - 1.40) * u, 80.0 + (self.HOLD["r"][1] - 80.0) * u)
            elbow = self.SIDE + (self.POLE["r"] - self.SIDE) * u
        else:
            i = next(k for k in range(1, len(ways)) if t < ways[k][0])
            u = (t - ways[i - 1][0]) / (ways[i][0] - ways[i - 1][0])
            e = gp.smooth(u)
            at = ways[i - 1][1] * (1 - e) + ways[i][1] * e + bulge.get(i, 0.0) * math.sin(math.pi * u) ** 2
            elbow = ways[i - 1][2] * (1 - e) + ways[i][2] * e
        if not b["hip"] <= t < b["pushed"]:
            return at, elbow, None
        first = gp.axis_matrix((1, 0, 0), 25.0)
        turn = lerp_turn(first, tube[:3, :3], gp.smooth((t - b["took"]) / (0.8 * (b["over"] - b["took"]))))
        return at, elbow, (-0.36 * gp.smooth((t - b["over"]) / (0.9 * (b["pushed"] - b["over"]))), turn)

    def cheer(self, t, length):
        """The tube stands at his right, his hand on it, and his left fist goes up twice."""
        f = keyed(t / length, ((0.0, 0.0), (0.06, 0.0), (0.24, 1.0), (0.32, 1.0), (0.46, 0.45), (0.62, 1.0), (0.72, 1.0),
                               (0.96, 0.0), (1.0, 0.0)))
        return self.upright(t, f)

    def death(self, t):
        """The Abus gunner's death; the launcher leaves his hands and drops with its legs shut: the breech with
        him, the muzzle by its own weight (his gun, half as heavy, stands on its butt a while)."""
        src, gun = self.source("death", t)
        legs, length = self.launcher.folded(), self.launcher.length
        held = self.source("death", 0.0)[1]
        way, breech = held[:3, 1], gun[:3, 3].copy()
        ahead = gp.unit([way[0], 0.0, way[2]])
        left, lands = 0.12, 0.68                            # out of his hands; the muzzle on the ground
        s = gp.smooth((t - 0.25) / 0.25)                    # the breech is down, a hand ahead of his knees
        breech = breech * (1 - s) + np.array([0.02, LIES, 0.52]) * s
        first = held[1, 3] + length * way[1]
        muzzle = first - (first - LIES) * max(0.0, (t - left) / (lands - left)) ** 2
        if t > lands:                                       # it jumps once
            muzzle = LIES + 0.13 * math.sin(math.pi * min(1.0, (t - lands) / 0.2))
        up = math.asin(float(np.clip((muzzle - breech[1]) / length, -0.95, 0.95))) - math.asin(way[1])
        turn = gp.axis_matrix((0, 1.0, 0), -20.0 * gp.smooth((t - left) / (lands - left)))
        tube = frame(turn @ gp.axis_matrix(np.cross(ahead, [0, 1.0, 0]), math.degrees(up)) @ held[:3, :3], breech)
        tube[1, 3] += max(0.0, 0.015 - self.launcher.lowest(tube, legs))
        return self.carried(src), tube, legs, None


FIRE = 0.30                         # seconds into the shot clip when the rocket leaves: the game has joined the march to it
# The reload's moments, in seconds of a clip of `end`: the tube on the ground, his hand behind his hip, the rocket
# taken, over the muzzle, pushed in; he starts to lift, his hand is back on the tube, it is on his shoulder.
BEATS = {"down": 0.45, "hip": 0.68, "took": 0.76, "over": 1.06, "pushed": 1.24, "up": 1.28, "back": 1.40, "on": 1.86, "end": 2.0}


def keyed(t, keys):
    """A value on the monotone curve through its keys."""
    return gp.Keys([(k, {"v": v}) for k, v in keys]).at(t)["v"]


def mix(a, b, w):
    """A frame a share w of the way from a to b."""
    return frame(lerp_turn(a, b, w), a[:3, 3] * (1 - w) + b[:3, 3] * w)


# --------------------------------------------------------------------------------------------------
# The model: the gunner with the launcher and the rocket on bones of their own

ROOT, LAUNCHER, POINT, FUSE, ROCKET, BAR = ("Bone_master", "bone_launcher", "bone_launchpoint", "bone_fuse", "bone_rocket",
                                            "bone hitpointbar")
BAR_AT = 2.97                       # the health bar's height, the Abus gunner's; it never moves
GONE = 0.001                        # a scale of zero makes a matrix the runtime cannot invert
ROCKET_SIZE = {"radius": 0.055, "body": (-0.14, 0.20), "stick": 0.25}      # the rocket in his hand, its nose along +y


def hand_rocket(data):
    """The stock rocket's parts made as long as a man loads: (positions, normals, part). Its stick is cut."""
    part = gr2_parts.mesh_parts(data)[0]
    pos, nrm = part["positions"].copy(), part["normals"].copy()
    z = pos[:, 2]
    neck = np.unique(np.round(z, 2))[2]                         # where the stick ends and the body starts
    body = pos[z >= neck - 0.02]
    middle, half = (body.min(0) + body.max(0)) / 2, (body.max(0) - body.min(0)) / 2
    r, (lo, hi), stick = ROCKET_SIZE["radius"], ROCKET_SIZE["body"], ROCKET_SIZE["stick"]
    k = r / half[:2].max()
    along = np.where(z >= neck - 0.02, lo + (z - neck) * (hi - lo) / (z.max() - neck), lo + (z - neck) * stick / (neck - z.min()))
    q = np.stack([(pos[:, 0] - middle[0]) * k, along, -(pos[:, 1] - middle[1]) * k], 1)
    n = np.stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]], 1)
    return q, n, part


def unit_model(gunner, man, rocket):
    """The bytes of the gunner's model with the launcher (tube and three legs) and a rocket as rigid meshes on
    bones added to his skeleton, and bones for the rocket's start, the fuse and the health bar."""
    from make_gun_camel import dead_model
    L, root = man.launcher, gr2.load(gunner).root()
    bind = {}
    for b in root.get("Skeletons")[0].get("Bones"):
        bind[b.get("Name")] = np.linalg.inv(np.asarray(b.get("InverseWorldTransform"), np.float64).reshape(4, 4).T)
    tube = frame(np.eye(3), [0.5, 0.1, 0.3])
    turn = np.stack([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]], 1)                 # its z along the tube
    worlds = {LAUNCHER: ("Bip01", tube), **{leg: (LAUNCHER, tube @ frame(np.eye(3), L.pivot[leg])) for leg in LEGS},
              POINT: (LAUNCHER, tube @ frame(turn, [0.0, L.length, 0.0])), FUSE: (LAUNCHER, tube @ frame(turn, [0.0, 0.02, 0.0])),
              ROCKET: ("Bip01 R Hand", bind["Bip01 R Hand"]), BAR: (ROOT, frame(np.eye(3), [0.0, BAR_AT, 0.0]))}
    bones = []
    for name, (parent, world) in worlds.items():
        up = worlds[parent][1] if parent in worlds else bind[parent]
        bones.append((name, parent, np.linalg.inv(up) @ world, world))
    boned = gr2_parts.add_bones(gunner, bones)
    p, mats, meshes = L.part, L.part["materials"], []
    for n, bone in enumerate((LAUNCHER,) + LEGS):
        sel = np.where(L.piece == n)[0]
        used, tris = np.unique(L.tris[sel], return_inverse=True)
        meshes.append({"name": f"launcher_{n}", "bone": bone, "positions": apply(tube, L.pos[used]), "normals": L.nrm[used],
                       "uvs": p["uvs"][used], "triangles": tris.reshape(-1, 3),
                       "materials": [mats[p["tri_material"][i]] for i in sel]})
    q, n, rp = hand_rocket(rocket)
    w = worlds[ROCKET][1]
    meshes.append({"name": "rocket_in_hand", "bone": ROCKET, "positions": apply(w, q), "normals": n @ w[:3, :3].T, "uvs": rp["uvs"],
                   "triangles": rp["triangles"], "materials": [rp["materials"][i] for i in rp["tri_material"]]})
    for m in meshes:                                            # his own meshes have tangents, and so must these
        t = np.cross(m["normals"], [0.31, 0.77, 0.55])
        m["tangents"] = t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    parts = gr2_parts.rigid_model(gunner, "launcher", [(LAUNCHER, -1, tube)] + [(b, 0, worlds[b][1]) for b in LEGS + (ROCKET,)],
                                  meshes)
    return dead_model(boned, parts, np.eye(4), LAUNCHER, {m["name"]: m["bone"] for m in meshes})


def write_clip(rig, name, times, frames):
    """The bytes of a clip on the unit model's skeleton. frames: what the clips of `Man` give, one a time."""
    from plasencia_unit import write_clip as write
    poses, shown = [], []
    spare = {n.lower(): m for n, m in zip(rig.names, rig.rest_worlds())}
    for p, tube, legs, rocket in frames:
        q = dict(p)
        q[LAUNCHER] = tube
        for leg in LEGS:
            q[leg] = tube @ legs[leg]
        q[POINT] = tube @ np.linalg.inv(spare[LAUNCHER]) @ spare[POINT]
        q[FUSE] = tube @ np.linalg.inv(spare[LAUNCHER]) @ spare[FUSE]
        q[ROCKET] = p["bip01 r hand"] if rocket is None else rocket
        q[BAR] = frame(np.eye(3), [0.0, BAR_AT, 0.0])
        poses.append([q[n.lower()] for n in rig.names])
        shown.append(np.eye(3).ravel() * (GONE if rocket is None else 1.0))
    scales = {ROCKET: np.array(shown) if len({tuple(s) for s in shown}) > 1 else shown[0]}
    return write(rig, name, times, poses, scales)


CLIPS = ("walk", "jog", "run", "idle", "bored", "ready", "shot", "reload", "cheer", "death")
LOOPS = ("walk", "jog", "run", "idle", "bored", "ready")


def lengths(man, shot, cycle, reload):
    """Seconds of each clip. shot: his attack's; cycle: seconds from one shot to the next; reload: how long he
    takes to load (he waits on aim for the rest)."""
    out = {k: man.clips[k].duration for k in ("walk", "jog", "run", "death")}
    three = 3 * man.clips["idle"].duration                  # his feet and hands go through the stock idle three times
    return {**out, "idle": three, "bored": three, "ready": 4.0, "cheer": 7.0 / 3.0, "shot": shot, "reload": cycle - shot, "load": reload}


def sample(man, clip, size, fps=30.0):
    """(times, frames) of a clip."""
    n = max(2, int(round(size[clip] * fps)) + 1)
    times = np.linspace(0.0, size[clip], n)
    if clip in ("walk", "jog", "run"):
        f = lambda t: man.carry(clip, t)                                    # noqa: E731
    elif clip == "reload":
        f = lambda t: man.reload(min(t, size["load"]), size["load"])        # noqa: E731
    else:
        f = man.death if clip == "death" else (lambda t: getattr(man, clip)(t, size[clip]))
    frames = [f(t) for t in times]
    if clip in LOOPS:
        frames[-1] = frames[0]
    return times, frames


# --------------------------------------------------------------------------------------------------
# The checks' job

# A limit raised for a clip, and why (docs/animation-rules.md, B)
STOCK = "the Abus gunner's own clip, whose turns are kept: "
RAISED = {
    "death": ({"look_pitch_down": 45.0}, STOCK + "his head falls on his chest (847 deg/s, so the head's limit is 860)"),
    "run": ({"angular_speed": 1600.0}, STOCK + "his left foot as it leaves the ground (1550 deg/s)"),
}

# What the unit did with a falconet's clips and does no more, and why (docs/animation-rules.md, A3)
REMOVED = {
    "the two modes, to march and to fire": "he walks and fires in one, as the Abus gunner",
    "the stand's rear leg, unfolded": "his shoulder holds that end; it stays folded under the tube",
    "shot: the torch in his left hand": "both hands hold the tube; the fuse's sparks and smoke stay",
    "reload: the stick of dynamite, and his walk round the stand": "he takes a rocket from behind his hip and loads it from where he is",
}


def write_job(man, out, size, load):
    """check_anim's job for the unit model and its clips (docs/animation-rules.md)."""
    m = 1.0 / man.rig.basis.upm
    local = lambda along, around: [float(v) * m for v in man.grip(np.eye(4), along, around)]      # noqa: E731
    palm = {s: {"bone": f"unit:bip01 {s} hand", "offset": [float(v) * m for v in man.palm[s]]} for s in "lr"}
    def grip(name, clips, side, along, around, frames=None):
        g = {"name": name, "clips": clips, "hand": palm[side], "grip": {"bone": "unit:" + LAUNCHER, "offset": local(along, around)}}
        return {**g, "frames": frames} if frames else g
    k = load / BEATS["end"]
    clips = {}
    for c in CLIPS:
        clips[c] = {"anims": {"unit": c + ".gr2"}, "duration": round(float(size[c]), 4), "loop": c in LOOPS}
        if c in RAISED:
            clips[c]["limits"] = dict(RAISED[c][0])
    clips["death"]["death"] = True
    clips["reload"]["routes"] = {"rocket": {"start": "hidden", "end": "hidden"}}
    job = {"fps": 30, "ground": 0.0,
           "actors": {"unit": {"model": "unit.gr2", "rig": "human"}},
           "clips": clips,
           "grips": [grip("right palm on the tube, aiming", ["ready", "shot"], "r", *man.HOLD["r"]),
                     grip("left palm on the tube, aiming", ["ready", "shot"], "l", *man.HOLD["l"]),
                     grip("right palm on the tube, on his shoulder", ["walk", "jog", "run"], "r", *man.TAKE),
                     grip("right palm on the tube, at rest", ["idle", "bored", "cheer"], "r", *man.BESIDE),
                     grip("right palm on the tube, setting it down", ["reload"], "r", *man.HOLD["r"], frames=[[0.0, 0.05 * k]]),
                     grip("right palm on the tube, on aim again", ["reload"], "r", *man.HOLD["r"],
                          frames=[[BEATS["on"] * k, size["reload"]]])],
           "capsules": [{"name": "tube", "a": "unit:" + FUSE, "b": "unit:" + POINT, "radius": 0.2, "allow": ["unit:bip01 l hand", "unit:bip01 r hand"]},
                        {"name": "behind his hip", "a": "unit:bip01 pelvis", "b": {"bone": "unit:bip01 pelvis", "at": "unit:bip01 pelvis"},
                         "radius": 0.6, "allow": ["unit:bip01 l hand", "unit:bip01 r hand"]}],
           "props": {"rocket": {"bone": "unit:" + ROCKET, "size": 0.3, "hide_in": ["tube", "behind his hip"]}},
           "speed_limits": {"bip01 head": 860.0},
           "speed_exempt": ["unit:" + b for b in (LAUNCHER, POINT, FUSE, ROCKET) + LEGS],
           "notes": {k: v[1] for k, v in RAISED.items()},
           "removed": dict(REMOVED)}
    path = os.path.join(out, "job.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(job, fh, indent=1)
    return path


# --------------------------------------------------------------------------------------------------
# The game's animation file

# One mode: its tactic names the plain ones, and the attack's keep the names its actions have.
ANIMS = (("Walk", "walk"), ("Jog", "jog"), ("Run", "run"), ("Idle", "idle"), ("Bored", "bored"), ("Cheer", "cheer"),
         ("Death_by_melee", "death"), ("Death_by_range", "death"), ("Bombard_ranged_idle", "ready"), ("Bombard_ranged_attack", "shot"),
         ("Bombard_reload", "reload"), ("Bombard_bored", "ready"))
STEPS = {"walk": (0.15, 0.65), "jog": (0.60, 0.10), "run": (0.18, 0.68)}       # left and right, the Abus gunner's own
LANDS = 0.68                        # seconds into the death when the launcher is on the ground


def anim_file(folder, hat, size):
    """The text of a unit's animation file. folder: the art folder of its new files; hat: the hat's model."""
    sound = '<tag type="SpecificSoundSet" checkvisible="1" set="{}">{:.4g}</tag>'
    tags = {"shot": [f'<tag type="Attack">{FIRE / size["shot"]:.4g}</tag>', sound.format("DERocketShoot", (FIRE - 0.05) / size["shot"]),
                     sound.format("GrenadeLight", (FIRE + 0.277) / size["shot"])],
            "death": [sound.format("Thud", LANDS / size["death"]), sound.format("CartBreak", LANDS / size["death"]),
                      sound.format("RagdollImpact", 0.52), sound.format("RagdollImpact", 0.73)]}
    for clip, (left, right) in STEPS.items():
        tags[clip] = [f'<tag type="FootstepLeft">{left}</tag>', f'<tag type="FootstepRight">{right}</tag>']
    fuse = [f'  <attach a="{a}" frombone="bone_fuse" tobone="bone_fuse" syncanims="0"/>' for a in ("fusesparks", "fusesmoke")]
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<animfile>", " <definebone>bone_launchpoint</definebone>",
           " <definebone>bone_fuse</definebone>", " <attachment>hat", '  <component>hat<assetreference type="GrannyModel">'
           f"<file>{hat}</file></assetreference></component>", "  <anim>Idle<component>hat</component></anim>", " </attachment>"]
    for a in ("fusesparks", "fusesmoke"):
        out += [f" <attachment>{a}", f'  <component>{a}<assetreference type="ParticleSystem"><file>effects\\spc\\{a}.particle</file>'
                "</assetreference></component>", f"  <anim>None<component>{a}</component></anim>", " </attachment>"]
    out += [" <component>gunner", f'  <assetreference type="GrannyModel"><file>{folder}\\shoulder_unit</file></assetreference>',
            '  <attach a="hat" frombone="bone_hat" tobone="Bip01 Head" syncanims="0"/>',
            "  <decal><effecttype>default</effecttype><texture isfakeshadow=\"1\">shadows_selections\\shadow_circle_128x128</texture>"
            "<selectedtexture>shadows_selections\\selection_oval_32x64</selectedtexture><width>2.00</width><height>4.00</height></decal>",
            "  <watersplash><texture>units\\artillery\\cannon\\wheel_B</texture><width>1.75</width><height>2.00</height></watersplash>",
            " </component>"]
    for name, clip in ANIMS:
        out += [f" <anim>{name}", f'  <assetreference type="GrannyAnim"><file>{folder}\\shoulder_{clip}</file>']
        out += ["   " + t for t in tags.get(clip, [])] + ["  </assetreference>", "  <component>gunner</component>"]
        out += (fuse if clip == "shot" else []) + [" </anim>"]
    return "\r\n".join(out + ["</animfile>", ""])


# --------------------------------------------------------------------------------------------------
# Run

ABUS = "units/artillery/abus_gun/abus_gunner"
LAUNCHER_MODEL = "WoL/units/artillery/cohete/cohete"
ROCKET_MODEL = "effects/projectiles/rocket"
# Per unit: its art folder, its hat, and seconds: the shot clip, from one shot to the next (its rate of fire), the loading.
UNITS = {"cohete": ("WoL/units/artillery/cohete", "WoL/units/artillery/cohete/hat", 1.0, 3.0, 2.0),
         "mussak": ("WoL/units/artillery/Mussak", "WoL/units/infantry_ranged/janbaz/JanbazHat_Model", 1.6, 5.0, 3.0)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True, help="a game copy with the mod (never the Steam folder): its art is read")
    ap.add_argument("--out", required=True, help="where the files go, a folder a unit")
    ap.add_argument("--unit", action="append", choices=sorted(UNITS), help="only this unit (repeat)")
    ap.add_argument("--only", default="", help="clip names, comma separated")
    ap.add_argument("--granny-helper", default=os.path.join(HERE, "granny_recompress.exe"))
    a = ap.parse_args(argv)
    import make_gun_camel as mgc
    game = mgc.Game(a.game, a.granny_helper, tempfile.mkdtemp(prefix="shoulder-"))
    abus = {c: game.granny(f"{ABUS}_{c}") for c in ("idle", "walk", "jog", "run", "attack", "reload", "bored", "death")}
    launcher = Launcher(game.granny(LAUNCHER_MODEL))
    only = [c for c in a.only.split(",") if c] or CLIPS
    for unit in a.unit or sorted(UNITS):
        folder, hat, shot, cycle, load = UNITS[unit]
        gunner = game.granny(folder + "/gunner")
        man = Man(gunner, game.granny(ABUS), abus, launcher)
        size, out = lengths(man, shot, cycle, load), os.path.join(a.out, unit)
        os.makedirs(out, exist_ok=True)
        model = unit_model(gunner, man, game.granny(ROCKET_MODEL))
        with open(os.path.join(out, "unit.gr2"), "wb") as fh:
            fh.write(model)
        rig = ga.Rig.of(gr2.load(model).root())
        for clip in only:
            times, frames = sample(man, clip, size)
            with open(os.path.join(out, clip + ".gr2"), "wb") as fh:
                fh.write(write_clip(rig, f"{unit}_{clip}", times, frames))
            print(f"{unit} {clip}: {times[-1]:.3f} s, {len(times)} keys")
        with open(os.path.join(out, unit + ".xml"), "w", encoding="utf-8", newline="") as fh:
            fh.write(anim_file(folder.replace("/", "\\"), hat.replace("/", "\\"), size))
        print(write_job(man, out, size, load))
    return 0


if __name__ == "__main__":
    sys.exit(main())
