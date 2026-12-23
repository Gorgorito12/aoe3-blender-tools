# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia mountain gun's missing clips, made from the stock falconet's: the deaths of the
deployed gun and of the gun in tow, a bored gesture and a cheer.

The unit is a flat rig: every bone hangs from `Bone_master` and carries a world frame. The cannon is
bones 1 to 6, the gunner `pm_00` to `pm_23` (the falconet's gunner, mirrored: **measured**, each of
his rest frames is `A . F . S . F` of the stock one, F the mirror of x, to 1.3 mm), the mule
`pm_24` to `pm_51` (a stock horse skeleton, smaller and posed otherwise) and `pm_hitch` its harness.

How a stock clip is carried over:
- the gunner takes the stock gunner's frames, mirrored, placed where he stands in our clip's first
  pose and facing the same way; the first moments blend from our pose to his, the lengths of his
  limbs kept (the blend is of rotations, the joints are chained again);
- the mule takes, bone by bone, the stock horse's motion since its first frame, scaled to its size
  and turned to its heading (the two stand alike in their first frames);
- the cannon moves as one piece with the stock carriage, about its own axle, scaled by the wheels.

    venv\\Scripts\\python -I tools/plasencia_unit.py --game <game copy> --src <folder> --out <folder>
        [--granny-helper <exe>] [--sheet] [--moments 5]

--src holds the unit's own files, uncompressed: `p500_unit.gr2`, `p500_travel.gr2`, `pm_rest.gr2`,
`p500_harnessed.gr2`. --out gets the new clips (`pm_die`, `pm_die_tow`, `pm_bored`, `pm_cheer`; with --mule
also the hitched gun's rest, `pm_rest_tow` and `pm_bored_tow`),
uncompressed, and with --sheet a contact sheet of each. Its outputs hold a game's motion: keep them
out of the repository.
"""
import argparse
import math
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

FALCONET = "units\\artillery\\falconet\\"
PEOPLE = ["Bip01 Head", "Bip01 L Calf", "Bip01 L Clavicle", "Bip01 L Foot", "Bip01 L ForeArm", "Bip01 L Thigh",
          "Bip01 L UpperArm", "Bip01 Neck", "Bip01 Pelvis", "Bip01 R Calf", "Bip01 R Clavicle", "Bip01 R Foot",
          "Bip01 R ForeArm", "Bip01 R Thigh", "Bip01 R UpperArm", "Bip01 Spine", "Bip01 Spine1", "Hat",
          "+Bip01 L ForeArm", "+Bip01 L Hand", "+Bip01 L UpperArm", "+Bip01 R ForeArm", "+Bip01 R Hand",
          "+Bip01 R UpperArm"]          # "+": a second bone on the same stock bone (the sleeves' own)
ANIMAL = ["HS Bone Arm Lt", "HS Bone Arm Rt", "HS Bone Chest", "HS Bone Clavicle Lt", "HS Bone Clavicle Rt",
          "HS Bone Forearm Lt", "HS Bone Forearm Rt", "HS Bone Head", "HS Bone Hip Lt", "HS Bone Hip Rt",
          "HS Bone Hoof Back Lt", "HS Bone Hoof Back Rt", "HS Bone Hoof Frnt Lt", "HS Bone Hoof Frnt Rt",
          "HS Bone Jaw", "HS Bone Leg Lt", "HS Bone Leg Rt", "HS Bone Neck Lower", "HS Bone Neck Upper",
          "HS Bone Pelvis", "HS Bone Shin Lt", "HS Bone Shin Rt", "HS Bone Shoulder Lt", "HS Bone Shoulder Rt",
          "HS Bone Stomach", "HS Bone Tail_01", "HS Bone Tail_02", "HS Bone Tail_03"]
FIRST_MAN, FIRST_ANIMAL, HITCH = 7, 31, 59
CANNON = range(1, 7)
# the gunner's joints, child -> parent (his limbs keep their lengths through a blend)
TREE = {"Bip01 Spine": "Bip01 Pelvis", "Bip01 Spine1": "Bip01 Spine", "Bip01 Neck": "Bip01 Spine1",
        "Bip01 Head": "Bip01 Neck", "Hat": "Bip01 Head",
        "Bip01 L Clavicle": "Bip01 Neck", "Bip01 L UpperArm": "Bip01 L Clavicle",
        "Bip01 L ForeArm": "Bip01 L UpperArm", "+Bip01 L Hand": "Bip01 L ForeArm",
        "Bip01 R Clavicle": "Bip01 Neck", "Bip01 R UpperArm": "Bip01 R Clavicle",
        "Bip01 R ForeArm": "Bip01 R UpperArm", "+Bip01 R Hand": "Bip01 R ForeArm",
        "+Bip01 L UpperArm": "Bip01 L Clavicle", "+Bip01 L ForeArm": "Bip01 L UpperArm",
        "+Bip01 R UpperArm": "Bip01 R Clavicle", "+Bip01 R ForeArm": "Bip01 R UpperArm",
        "Bip01 L Thigh": "Bip01 Pelvis", "Bip01 L Calf": "Bip01 L Thigh", "Bip01 L Foot": "Bip01 L Calf",
        "Bip01 R Thigh": "Bip01 Pelvis", "Bip01 R Calf": "Bip01 R Thigh", "Bip01 R Foot": "Bip01 R Calf"}
ORDER = ["Bip01 Pelvis", "Bip01 Spine", "Bip01 Spine1", "Bip01 Neck", "Bip01 Head", "Hat",
         "Bip01 L Clavicle", "Bip01 L UpperArm", "Bip01 L ForeArm", "+Bip01 L Hand", "+Bip01 L UpperArm",
         "+Bip01 L ForeArm", "Bip01 R Clavicle", "Bip01 R UpperArm", "Bip01 R ForeArm", "+Bip01 R Hand",
         "+Bip01 R UpperArm", "+Bip01 R ForeArm", "Bip01 L Thigh", "Bip01 L Calf", "Bip01 L Foot",
         "Bip01 R Thigh", "Bip01 R Calf", "Bip01 R Foot"]
MIRROR = np.diag([-1.0, 1.0, 1.0, 1.0])
FPS = 30.0
PLANTED_GIVE = 0.35             # of the stock man's knee bounce, what a gesture on planted feet keeps


def man(name):
    return FIRST_MAN + PEOPLE.index(name)


def stock_bone(name):
    return ("Bip01 Head" if name == "Hat" else name.lstrip("+")).lower()


def smooth(u):
    u = min(1.0, max(0.0, float(u)))
    return u * u * (3 - 2 * u)


def yaw_matrix(angle, offset=(0.0, 0.0, 0.0)):
    m = np.eye(4)
    c, s = math.cos(angle), math.sin(angle)
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    m[:3, 3] = offset
    return m


def heading(direction):
    """The yaw that turns +z onto a direction's part on the ground."""
    return math.atan2(direction[0], direction[2])


def rigid(m):
    u, _s, vt = np.linalg.svd(m[:3, :3])
    r = u @ vt
    if np.linalg.det(r) < 0:
        u[:, -1] = -u[:, -1]
        r = u @ vt
    out = np.eye(4)
    out[:3, :3] = r
    out[:3, 3] = m[:3, 3]
    return out


def blend(a, b, w):
    from aoe3game import gr2_anim as ga
    pa, qa = ga.split(a)
    pb, qb = ga.split(b)
    return ga.frame(pa + (pb - pa) * w, ga.slerp(qa, qb, w))


class Unit:
    """Our models and the poses the new clips start from."""

    def __init__(self, src):
        from aoe3game import gr2, gr2_anim as ga
        self.src = src
        self.rigs, self.start = {}, {}
        for key, model, clip in (("unit", "p500_unit", "pm_rest"), ("travel", "p500_travel", "p500_harnessed")):
            rig = ga.Rig.of(gr2.load(self._read(model)).root())
            self.rigs[key] = rig
            self.start[key] = [np.array(w) for w in rig.pose(ga.Animation.load(self._read(clip)), 0.0)]
        rest = self.rigs["unit"].rest_worlds()
        self.rest = [np.array(w) for w in rest]
        # each joint in its parent's frame: the lengths a blend must keep
        self.joint = {c: (np.linalg.inv(self.rest[man(p)]) @ self.rest[man(c)])[:3, 3] for c, p in TREE.items()}
        self.wheel_radius = float(self.start["unit"][2][1, 3])

    def _read(self, name):
        with open(os.path.join(self.src, name + ".gr2"), "rb") as fh:
            return fh.read()

    def chain(self, pose):
        """The gunner's joints put back at their lengths from his pelvis out (rotations kept)."""
        for c in ORDER[1:]:
            p = TREE[c]
            pose[man(c)][:3, 3] = (pose[man(p)] @ np.append(self.joint[c], 1.0))[:3]
        return pose


class Falconet:
    def __init__(self, game):
        from aoe3game import anim_check as ac, gr2, gr2_anim as ga
        self.game = game
        root = gr2.load(game.granny(FALCONET + "falconet")).root()
        self.rig, self.model = ga.Rig.of(root), ac.Model.of_root(root, name="falconet")
        self.clips = {}

    def pose(self, clip, t):
        """World frames by bone (lower case) with the runtime's scales, so a mirrored bone stays mirrored
        (the horse's left legs are: without it their movement went to other axes)."""
        from aoe3game import anim_check as ac, gr2
        if clip not in self.clips:
            self.clips[clip] = ac.Clip.of_root(gr2.load(self.game.granny(FALCONET + "falconet_" + clip)).root(), clip)
        a = self.clips[clip]
        out = {}
        for n, w in zip(self.model.names, ac.pose(self.model, a, min(t, a.duration))):
            w = np.array(w)
            out[n.lower()] = rigid(w) if np.linalg.det(w[:3, :3]) > 0 else w
        return out

    def duration(self, clip):
        self.pose(clip, 0.0)
        return self.clips[clip].duration


class Maker:
    def __init__(self, unit, stock):
        self.u, self.s = unit, stock

    # -- the gunner

    def gunner_frames(self, S):
        """The stock gunner's pose as our bones' frames, mirrored, where the stock one stands."""
        out = {n: MIRROR @ S[stock_bone(n)] @ MIRROR for n in PEOPLE if n != "Hat"}
        return out

    def place_gunner(self, S0, start):
        """The yaw and offset that put the mirrored stock gunner of S0 on our pelvis, facing as he does."""
        g = self.gunner_frames(S0)["Bip01 Pelvis"]
        ours = start[man("Bip01 Pelvis")]
        m = ours @ np.linalg.inv(g)
        a = math.atan2(m[0, 2], m[2, 2])
        p = yaw_matrix(a)
        off = ours[:3, 3] - (p @ g)[:3, 3]
        off[1] = self.u.rest[man("Bip01 Pelvis")][1, 3] - self._stock_rest_pelvis_height()
        return yaw_matrix(a, off)

    def _stock_rest_pelvis_height(self):
        return float(self.s.rig.rest_worlds()[self.s.rig.index["bip01 pelvis"]][1, 3])

    def gunner(self, pose, S, place, start, w):
        """Our gunner on the stock pose S (weight w of it over our `start` pose), written into pose."""
        g = self.gunner_frames(S)
        hat = np.linalg.inv(start[man("Bip01 Head")]) @ start[man("Hat")]
        for n in ORDER:
            if n == "Hat":
                target = pose[man("Bip01 Head")] @ hat
                pose[man(n)] = target
                continue
            target = place @ g[n]
            pose[man(n)] = target if w >= 1 else blend(start[man(n)], target, w)
        if w < 1:
            # a hand turns on its forearm: blended in the world it spun half a turn in a frame when the
            # arm of one pose hangs and the other's is raised
            for n in ("+Bip01 L Hand", "+Bip01 R Hand"):
                p = TREE[n]
                ours = np.linalg.inv(start[man(p)]) @ start[man(n)]
                theirs = np.linalg.inv(g[p]) @ g[n]
                pose[man(n)] = pose[man(p)] @ blend(ours, theirs, w)
            self.u.chain(pose)
            pose[man("Hat")] = pose[man("Bip01 Head")] @ hat
        return pose

    # -- the cannon and the mule: the stock motion since its first frame, about our own places

    def carry(self, S0, S, stock_bone_name, align):
        """A stock bone's motion from S0 to S as a motion of our space (`align` takes stock to ours)."""
        d = S[stock_bone_name] @ np.linalg.inv(S0[stock_bone_name])
        return align @ d @ np.linalg.inv(align)

    def cannon_align(self, S0, start, reverse=False):
        """Stock space to ours for the cannon: axle on axle, muzzle heading on ours, scaled by the wheels."""
        ax = S0["bone_cannonaxel"][:3, 3]
        lp = S0["bone_launchpoint"][:3, 3]
        ours_ax = start[4][:3, 3]
        ours_lp = start[5][:3, 3]
        a = heading(ours_lp - ours_ax) - heading(lp - ax)
        k = self.u.wheel_radius / float(S0["bone_wheelcannonr"][1, 3])
        m = yaw_matrix(a)
        m[:3, :3] *= k
        m[:3, 3] = ours_ax - m[:3, :3] @ ax
        m[1, 3] = 0.0                       # the ground stays the ground
        return m

    def animal_align(self, S0, start):
        """Stock space to ours for the mule: a similarity fitted on the two standing skeletons."""
        a = np.array([S0[n.lower()][:3, 3] for n in ANIMAL])
        b = np.array([start[FIRST_ANIMAL + i][:3, 3] for i in range(len(ANIMAL))])
        ca, cb = a.mean(0), b.mean(0)
        k = float(np.sqrt(((b - cb) ** 2).sum() / ((a - ca) ** 2).sum()))
        spine_a = S0["hs bone chest"][:3, 3] - S0["hs bone pelvis"][:3, 3]
        spine_b = start[FIRST_ANIMAL + ANIMAL.index("HS Bone Chest")][:3, 3] - \
            start[FIRST_ANIMAL + ANIMAL.index("HS Bone Pelvis")][:3, 3]
        m = yaw_matrix(heading(spine_b) - heading(spine_a))
        m[:3, :3] *= k
        m[:3, 3] = cb - m[:3, :3] @ ca
        m[1, 3] = 0.0
        return m

    # -- clips

    def borrowed(self, model, clip, t0, t1, lead, tail=0.0, cannon=False, animal=False, rate=1.0, planted=False):
        """Our poses over a stretch [t0, t1] of a stock clip: `lead` seconds of blend from our first
        pose, `tail` seconds of blend back to it (0: the clip ends where the stock one does)."""
        start = self.u.start[model]
        length = (t1 - t0) / rate                       # rate: how fast the stock clip is played
        n = int(round(length * FPS)) + 1
        times = np.linspace(0.0, length, n)
        if planted:                                     # his feet stay where he stands: only his body gestures
            from plasencia_moves import LEGS, Body, at, bent, tall
            body = Body(self.u)
            marks = {s: start[man(LEGS[s][2])].copy() for s in LEGS}
            ankles = {s: at(start, LEGS[s][2]) for s in LEGS}
            stock = [self.gunner_frames(self.s.pose(clip, t0 + t * rate)) for t in times]
            give = [min(bent(g, s, whole=True) for s in LEGS) for g in stock]
            stands = min(bent(start, s) for s in LEGS)
            rest_off = tall(start, ankles, stands)              # nearly 0: the soft minimum's own share
        S0 = self.s.pose(clip, t0)
        place = self.place_gunner(S0, start)
        ca = self.cannon_align(S0, start) if cannon else None
        aa = self.animal_align(S0, start) if animal else None
        poses = []
        for t in times:
            S = self.s.pose(clip, t0 + t * rate)
            pose = [m.copy() for m in start]
            w = smooth(t / lead) if lead > 0 else 1.0
            if tail > 0:
                w = min(w, smooth((times[-1] - t) / tail))
            self.gunner(pose, S, place, start, w)
            if planted:
                # as tall as he stands at rest: of the stock man's crouch only a share of its bounce
                knee = stands + PLANTED_GIVE * w * (give[len(poses)] - min(give))
                body.move(pose, np.array([0.0, tall(pose, ankles, knee) - (1.0 - w) * rest_off, 0.0]))
                for s, mark in marks.items():
                    pose[man(LEGS[s][2])][:3, :3] = mark[:3, :3]
                    body.reach(pose, LEGS[s], mark[:3, 3])
            if cannon:
                d = self.carry(S0, S, "bone_cannonbody", ca)
                for i in CANNON:
                    pose[i] = rigid(d @ start[i])
                wl = self.carry(S0, S, "bone_wheelcannonl", ca)
                wr = self.carry(S0, S, "bone_wheelcannonr", ca)
                pose[2], pose[3] = rigid(wr @ start[2]), rigid(wl @ start[3])
            if animal:
                for i, name in enumerate(ANIMAL):
                    pose[FIRST_ANIMAL + i] = rigid(self.carry(S0, S, name.lower(), aa) @ start[FIRST_ANIMAL + i])
                pose[HITCH] = rigid(self.carry(S0, S, "hs bone stomach", aa) @ start[HITCH])
            poses.append(pose)
        return times, poses

    def death(self):
        return self.borrowed("unit", "combatdeath", 0.0, self.s.duration("combatdeath"), 0.30, cannon=True)

    def death_tow(self):
        return self.borrowed("travel", "combatdeath", 0.0, self.s.duration("combatdeath"), 0.30, cannon=True,
                             animal=True)

    def bored(self):
        return self.borrowed("unit", "bombard_bored", 0.6, 3.4, 0.55, tail=0.55, planted=True)

    def cheer(self):
        return self.borrowed("unit", "cheer", 0.0, 2.0, 0.40, tail=0.60, rate=0.75, planted=True)


# The change of mode as it is (pm_limber, pm_unlimber: the gunner swings the gun round while the mule
# walks in from the side) with the mule at its full size all through: it shrank to a point in the
# first 0.14 s of its way in (and the last of its way out).
LIMBER_LENGTH = 4.0                         # the culverin's; pm_unlimber keeps its 2.0, the culverin's too
LEVEL = (0.04, 0.50)                        # the tube comes down to the horizontal in this share of pm_limber
TOW_ROOT = np.array([0.0, 0.0, 2.05])       # the point the mule was shrunk about, on its path


def tow_origin(s, reverse):
    def ramp(x, a, b):
        return smooth((x - a) / (b - a))
    t = 0.54 * min(1.0, s / 0.86) + 0.46 * ramp(s, 0.0, 0.86)
    return TOW_ROOT + np.array([-4.0 * (1 - t), 0.0, (1.6 if reverse else -1.68) * (1 - t * t)])


def full_size_tow(unit, name, reverse, finer=1):
    """(times, poses, scales) of a change of mode with the mule's size restored; the harness keeps
    its own growth onto the mule (its scale curve, as it was)."""
    from aoe3game import gr2, gr2_anim as ga
    rig = unit.rigs["travel"]
    data = unit._read(name)
    root = gr2.load(data).root()
    clip = ga.Animation(root)
    curves = {tr.get("Name").lower(): ga.Curve.of(tr.get("ScaleShearCurve"))
              for tr in root.get("TrackGroups")[0].get("TransformTracks")}
    n = finer * int(round(clip.duration / clip.timestep)) + 1
    times = np.linspace(0.0, clip.duration, n)
    poses, hitch = [], []
    for t in times:
        pose = [np.array(w) for w in rig.pose(clip, t)]
        s = t / clip.duration
        o = tow_origin(1 - s if reverse else s, reverse)
        for i in range(FIRST_ANIMAL, HITCH):
            c = curves[rig.names[i].lower()]
            k = 1.0 if c.empty() else float(np.asarray(c.sample(t)).ravel()[0])
            pose[i][:3, 3] = o + (pose[i][:3, 3] - o) / max(k, 1e-6)
        poses.append(pose)
        c = curves[rig.names[HITCH].lower()]
        hitch.append(np.eye(3).ravel() if c.empty() else np.asarray(c.sample(t), np.float64).ravel())
    # the gunner's blend from the swing to his place at the mule: 0.61 to 0.98 of the way
    way = [1 - t / clip.duration if reverse else t / clip.duration for t in times]
    w = [smooth((x - 0.61) / 0.37) for x in way]
    inside = [k for k, x in enumerate(way) if 0.61 <= x <= 0.98]
    first, last = (max(inside), min(inside)) if reverse else (min(inside), max(inside))
    span = w[last] - w[first]
    rejoin_upper(unit, poses, first, last, [(x - w[first]) / span for x in w])
    for pose in poses:
        pose[man("Hat")] = pose[man("Bip01 Head")] @ np.linalg.inv(poses[0][man("Bip01 Head")]) @ poses[0][man("Hat")]
    return times, poses, {rig.names[HITCH].lower(): np.array(hitch)}


UPPER = [n for n in ORDER[1:] if "Thigh" not in n and "Calf" not in n and "Foot" not in n]


def rejoin_upper(unit, poses, first, last, weights):
    """Between two frames of a clip, the gunner's upper body turned bone on bone: each bone's turn
    on its parent goes from what it is at `first` to what it is at `last`. A blend made bone by bone
    in the world sends a bone the other way round from its parent when the two poses face apart: the
    head swung 121 degrees off the chest for a frame in the changes of mode."""
    from aoe3game import gr2_anim as ga

    def turn(pose, c):
        return ga.split(np.linalg.inv(pose[man(TREE[c])]) @ pose[man(c)])[1]
    ends = {c: (turn(poses[first], c), turn(poses[last], c)) for c in UPPER}
    step = 1 if last > first else -1
    for k in range(first + step, last, step):
        w = weights[k]
        for c in UPPER:
            q = ga.slerp(ends[c][0], ends[c][1], w)
            parent = poses[k][man(TREE[c])]
            m = parent @ ga.frame(np.zeros(3), q)
            m[:3, 3] = (parent @ np.append(unit.joint[c], 1.0))[:3]
            poses[k][man(c)] = m
    return poses


def settle(unit, model, name, times, poses, floating_from=0.4):
    """A death's three bodies (gunner, mule, cannon) each kept on the ground: lifted when their skin
    dips under it, and let down by the end when the carried motion leaves them above it."""
    import check_anim  # noqa: F401  (its path set-up)
    from aoe3game import anim_check as ac
    rig = unit.rigs[model]
    tmp = tempfile.mkdtemp(prefix="plasencia-settle-")
    path = os.path.join(tmp, name + ".gr2")
    with open(path, "wb") as fh:
        fh.write(write_clip(rig, name, times, poses))
    spec = {"fps": FPS, "ground": 0.0,
            "actors": {"unit": {"model": os.path.abspath(os.path.join(unit.src, MODEL_FILE[model])), "rig": "bare"}},
            "clips": {name: {"anims": {"unit": path}}}}
    job = ac.Job(spec, ".")
    s = ac.sample(job, name)
    actor = job.actors["unit"]
    scale = float(actor.to_metres[1])

    def body(mesh):
        names = [n.lower() for n in mesh["skin_names"]]
        if any(n == "pm_hitch" or (n.startswith("pm_") and int(n[3:]) >= len(PEOPLE)) for n in names):
            return "mule"
        return "gunner" if any(n.startswith("pm_") for n in names) else "cannon"
    bodies = {"gunner": range(FIRST_MAN, FIRST_MAN + len(PEOPLE)), "cannon": CANNON,
              "mule": range(FIRST_ANIMAL, HITCH + 1)}
    n = len(times)
    low = {b: np.full(n, np.inf) for b in bodies}
    for k in range(n):
        for mesh, pts in zip(actor.model.meshes, ac.mesh_points(job, s, "unit", k)):
            b = body(mesh)
            low[b][k] = min(low[b][k], float(pts[:, 1].min()))
    report = {}
    for b, bones in bodies.items():
        if not np.isfinite(low[b]).all():
            continue
        lift = np.maximum(0.0, -low[b])
        if low[b][-1] > 0:
            ramp = np.array([smooth((t / times[-1] - floating_from) / (0.9 - floating_from)) for t in times])
            lift = np.maximum(lift - low[b][-1] * ramp, -low[b])
        soft = lift.copy()
        for _ in range(3):                                # eased, and never less than what is needed
            soft = np.maximum(lift, np.convolve(np.pad(soft, 2, mode="edge"), np.ones(5) / 5, mode="valid"))
        soft[0] = 0.0 if abs(lift[0]) < 1e-4 else soft[0]
        for k in range(n):
            for i in bones:
                if i < len(poses[k]):
                    poses[k][i][1, 3] += soft[k] / scale
        report[b] = (float(low[b].min()), float(low[b][-1]), float(np.abs(soft).max()))
    return poses, report


def write_clip(rig, name, times, poses, scales=None):
    from aoe3game import gr2, gr2_anim as ga
    tracks = []
    for k, (bone, parent) in enumerate(zip(rig.names, rig.parents)):
        pq = [ga.split(p[k] if parent < 0 else np.linalg.inv(p[parent]) @ p[k]) for p in poses]
        pos, quat = map(np.array, zip(*pq))
        tracks.append((bone, times, pos, quat))
    buf = ga.animation_file(name, times[-1], rig.names[0], tracks, basis=rig.basis, timestep=float(times[1]),
                            scales=scales)
    if not gr2.crc_ok(buf):
        raise RuntimeError(f"{name}: the written file fails its CRC")
    back = ga.Animation.load(buf)
    err = max(float(np.max(np.abs(np.array(rig.pose(back, t)) - np.array(p)))) for t, p in zip(times, poses))
    if err > 1e-3:
        raise RuntimeError(f"{name}: read back {err:.4f} from what was written")
    return buf


MOVES = {"pm_rest": "rest", "pm_act": "fire", "pm_back": "reload", "pm_start": "start", "pm_hurry": "hurry",
         "pm_roll": "march", "pm_stop": "stop"}     # plasencia_moves.py
TOW = {"pm_rest_tow": "rest", "pm_bored_tow": "bored"}             # plasencia_idle.py
LOOPS = ("pm_bored", "pm_rest", "pm_roll", "p500_harnessed", "p500_trot", *TOW)
CLIPS = {"pm_die": ("unit", "death"), "pm_die_tow": ("travel", "death_tow"), "pm_bored": ("unit", "bored"),
         "pm_cheer": ("unit", "cheer")}
MODEL_FILE = {"unit": "p500_unit.gr2", "travel": "p500_travel.gr2"}


def sheet(src, out, name, model, moments):
    import check_anim as ca
    from aoe3game import anim_check as ac
    spec = {"fps": 30, "ground": 0.0,
            "actors": {"unit": {"model": os.path.abspath(os.path.join(src, MODEL_FILE[model])), "rig": "bare"}},
            "clips": {name: {"anims": {"unit": os.path.abspath(os.path.join(out, name + ".gr2"))}}}}
    job = ac.Job(spec, ".")
    s = ac.sample(job, name)
    return ca.contact_sheet(job, s, os.path.join(out, name + "-sheet.png"), size=200, moments=moments)


def pm(name):
    return "pm_%02d" % ((PEOPLE + ANIMAL).index(name))


def human_rig():
    """check_anim's human rig on the flat rig's names (he has no toes and no spine2)."""
    def knee(side, s):
        return {"name": f"{'right' if side == 'left' else 'left'} knee", "upper": pm(f"Bip01 {s} Thigh"), "middle": pm(f"Bip01 {s} Calf"),
                "end": pm(f"Bip01 {s} Foot"), "bends": "back"}

    def elbow(side, s):
        return {"name": f"{'right' if side == 'left' else 'left'} elbow", "upper": pm(f"Bip01 {s} UpperArm"), "middle": pm(f"Bip01 {s} ForeArm"),
                "end": pm(f"+Bip01 {s} Hand"), "bends": "front"}
    return {"preset": "human", "chest": [pm("Bip01 Spine1")], "pelvis": pm("Bip01 Pelvis"),
            "look": [{"bone": pm("Bip01 Head")}, {"bone": pm("Bip01 Neck")}],
            "hinges": [knee("left", "L"), knee("right", "R"), elbow("left", "L"), elbow("right", "R")],
            # he is the stock gunner mirrored: his "L" bones are on his right
            "feet": [{"name": "right foot", "bone": pm("Bip01 L Foot")}, {"name": "left foot", "bone": pm("Bip01 R Foot")}],
            "hands": [pm("+Bip01 L Hand"), pm("+Bip01 R Hand")],
            "torso": {"a": pm("Bip01 Pelvis"), "b": pm("Bip01 Neck"), "radius": 0.12},
            "speed": {pm("Bip01 Head"): 800.0, pm("Bip01 Neck"): 800.0},
            "signature": [pm("Bip01 Pelvis"), pm("Bip01 L Foot"), pm("Bip01 R Foot")],
            "cross": [[pm("Bip01 R Foot"), pm("Bip01 L Foot")]]}


# A limit raised for a clip, and why (the reason goes in the script too: docs/animation-rules.md, B)
RAISED = {
    "pm_start": ({"cross": 0.16, "angular_speed": 1700.0}, "he goes sideways round the trail's end, his left foot passing "
                                                           "behind his right one, and he hurries: the game holds his order"),
    "pm_hurry": ({"cross": 0.20, "angular_speed": 2300.0}, "pm_start in a fight, in 0.55 s for 0.9: he runs"),
    "pm_stop": ({"angular_speed": 1700.0}, "he hurries back to his place"),
    "pm_roll": ({"angular_speed": 1600.0}, "the stock clip's own ankle as the foot leaves the ground (1531 deg/s)"),
    "p500_trot": ({"cross": 0.35}, "measured across the way he goes, each foot stays 16 cm to its own side; his "
                                   "hips are turned from it, so the length of the stride counts as crossing"),
    "pm_die": ({"cross": 0.40}, "the stock fall: he is thrown off his feet, his legs cross in the air"),
    "pm_die_tow": ({"cross": 0.40, "angular_speed": 2200.0},
                   "the stock fall, and the stock horse's hoof flicks as it rears (2040 deg/s for a frame)"),
    "pm_limber": ({"cross": 0.40}, "the swing as it was approved in game: he pivots half a turn round the gun"),
    "pm_unlimber": ({"cross": 0.40}, "the swing as it was approved in game: he pivots half a turn round the gun"),
}


def write_jobs(src, out, made, grips=()):
    """check_anim's job files, one a model (docs/animation-rules.md, "The job file")."""
    import json
    paths = []
    for model in ("unit", "travel"):
        clips = {}
        for name, (m, duration) in made.items():
            if m != model:
                continue
            c = {"anims": {"unit": name + ".gr2"}, "duration": round(float(duration), 4),
                 "loop": name in LOOPS}
            if name in RAISED:
                c["limits"] = dict(RAISED[name][0])
            if "die" in name:
                c["death"] = True
            clips[name] = c
        if not clips:
            continue
        job = {"fps": 30, "ground": 0.0,
               "actors": {"unit": {"model": os.path.abspath(os.path.join(src, MODEL_FILE[model])),
                                   "rig": human_rig()}},
               "clips": clips,
               "grips": [g for g in grips if set(g["clips"]) & set(clips)]}
        if grips and model == "unit":
            import plasencia_cord
            job["speed_exempt"] = [f"unit:{b}" for b in plasencia_cord.BONES]             # a rope, not a limb
        path = os.path.join(out, f"job-{model}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(job, fh, indent=1)
        paths.append(path)
    return paths


def stop0(src, out, clips, moments=5, size=300, azimuth=305.0, elevation=28.0):
    """The Stop 0 sketch: one row a clip, its moments left to right, one three-quarter view."""
    import check_anim as ca
    import make_dismount as md
    from aoe3game import anim_check as ac
    tiles = []
    for name, model in clips:
        spec = {"fps": 30, "ground": 0.0,
                "actors": {"unit": {"model": os.path.abspath(os.path.join(src, MODEL_FILE[model])), "rig": "bare"}},
                "clips": {name: {"anims": {"unit": os.path.abspath(os.path.join(out, name + ".gr2"))}}}}
        job = ac.Job(spec, ".")
        s = ac.sample(job, name)
        n = len(s.times)
        centre, span = ca.bounds(job, s, range(n))
        for i in range(moments):
            k = int(round(i * (n - 1) / (moments - 1)))
            img = ca.render(job, s, k, azimuth, elevation, size, centre, span)
            tiles.append(ca.caption(img, f"{name} {s.times[k]:.2f}S"))
    path = os.path.join(out, "stop0.png")
    md.save_png(path, md.sheet(tiles, moments))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True, help="a game copy (never the Steam folder): its falconet is read")
    ap.add_argument("--src", required=True, help="the unit's own models and first poses, uncompressed")
    ap.add_argument("--out", required=True)
    ap.add_argument("--granny-helper", default=os.path.join(HERE, "granny_recompress.exe"))
    ap.add_argument("--only", default="", help="clip names, comma separated")
    ap.add_argument("--moves", action="store_true",
                    help="also the gunner beside the trail: pm_rest, pm_act, pm_back, pm_roll made again from "
                         "the first ones in --src, and every other clip starting from the new rest")
    ap.add_argument("--mule", action="store_true",
                    help="the stock Missionary's mule in place of the falconet's horse, nearer the gun: p500_travel, "
                         "p500_harnessed and p500_trot written too, and every tow clip made for it")
    ap.add_argument("--sheet", action="store_true", help="a contact sheet of each clip")
    ap.add_argument("--stop0", action="store_true", help="one picture of every clip at a few moments")
    ap.add_argument("--moments", type=int, default=5)
    a = ap.parse_args(argv)
    import make_gun_camel as mgc
    game = mgc.Game(a.game, a.granny_helper, tempfile.mkdtemp(prefix="plasencia-"))
    os.makedirs(a.out, exist_ok=True)
    made, mule = {}, None
    if a.mule:
        import shutil
        import plasencia_mule as pmu
        mule = pmu.Mule(a.src, game)
        a.src = tempfile.mkdtemp(prefix="plasencia-mule-")
        made = mule.write(a.src)
        import plasencia_idle
        import plasencia_moves
        import plasencia_tow
        from aoe3game import gr2_anim as ga
        first = Unit(a.src)
        model = first._read("p500_travel")
        back = plasencia_tow.eye(model, first.start["travel"])        # the hitch goes to the unit's own position
        for name in made:
            clip = ga.Animation.load(first._read(name))
            times = np.linspace(0.0, clip.duration, int(round(clip.duration / clip.timestep)) + 1)
            poses = [[np.array(w) for w in first.rigs["travel"].pose(clip, float(t))] for t in times]
            poses = plasencia_tow.set_back(poses, back)
            if name == "p500_harnessed":                          # he stood by the mule on bent knees
                upright, up = plasencia_idle.upright(plasencia_moves.Body(first), poses[0])
                poses = [upright] * len(poses)
            with open(os.path.join(a.src, name + ".gr2"), "wb") as fh:
                fh.write(write_clip(first.rigs["travel"], name, times, poses))
        for name in [MODEL_FILE["travel"]] + [n + ".gr2" for n in made]:
            shutil.copyfile(os.path.join(a.src, name), os.path.join(a.out, name))
        model = plasencia_tow.hung_from_the_muzzle(model)
        with open(os.path.join(a.src, MODEL_FILE["travel"]), "wb") as fh:
            fh.write(model)
        model, names = plasencia_tow.renamed(model)
        with open(os.path.join(a.out, MODEL_FILE["travel"]), "wb") as fh:
            fh.write(model)
        print(f"in tow {back:.3f} further back; in the first <component> of the animation file:\n"
              + plasencia_tow.sections(names, float(first.start["travel"][2][2, 3]), back))
        print(f"mule: {len(mule.triangles)} triangles, {mule.size:.2f} of the horse's size, moved {mule.back:+.2f}, "
              f"withers at {pmu.withers(mule, Unit(a.src).start['travel']):.2f}; trot "
              + ", ".join(f"{k} {v:.2f}" for k, v in mule.trot_report.items()))
    if a.moves:
        import shutil
        import plasencia_cord
        import plasencia_tow
        if mule is None:
            src, a.src = a.src, tempfile.mkdtemp(prefix="plasencia-src-")
            for f in os.listdir(src):
                if f.lower().endswith(".gr2"):
                    shutil.copyfile(os.path.join(src, f), os.path.join(a.src, f))
        for name in ("p500_unit.gr2", "p500_props.gr2"):
            path = os.path.join(a.src, name)
            with open(path, "rb") as fh:
                data = plasencia_tow.hung_from_the_muzzle(fh.read())
            if name == "p500_unit.gr2":                          # the lanyard: only the fire clip draws it
                data = plasencia_cord.add(data)
            for to in (path, os.path.join(a.out, name)):
                with open(to, "wb") as fh:
                    fh.write(data)
    unit = Unit(a.src)
    maker = Maker(unit, Falconet(game))
    only = {c for c in a.only.split(",") if c}
    moves = None
    if a.moves:
        import plasencia_moves as pmv
        moves = pmv.Moves(unit, unit._read, game)
        for name, fn in MOVES.items():
            if only and name not in only:
                continue
            times, poses = getattr(moves, fn)()
            rig = moves.props if name == "pm_back" else unit.rigs["unit"]      # the reload has the charge
            if name == "pm_act":
                moves.cord.tie(rig.names, poses, times)
            with open(os.path.join(a.out, name + ".gr2"), "wb") as fh:
                fh.write(write_clip(rig, name, times, poses))
            made[name] = ("unit", times[-1])
            print(f"{name}: {times[-1]:.3f} s, {len(times)} keys, the gunner beside the trail")
            if a.sheet:
                print("  ", sheet(a.src, a.out, name, "unit", a.moments))
        unit.start["unit"] = [m.copy() for m in moves.rest0]      # the borrowed clips start where he now rests
    for name, reverse in (("pm_limber", False), ("pm_unlimber", True)):
        if (only and name not in only) or not os.path.isfile(os.path.join(a.src, name + ".gr2")):
            continue
        slower = 1.0 if reverse else LIMBER_LENGTH / 2.0
        times, poses, scales = full_size_tow(unit, name, reverse, finer=int(math.ceil(slower)))
        if mule is not None:
            poses = mule.move(poses)
        if moves is not None:
            poses = moves.join(times, poses, at_start=not reverse)
        if mule is not None:
            import plasencia_moves as pmv
            poses = plasencia_tow.set_back_changing(pmv.Body(unit), times, poses, back, reverse)
            poses = plasencia_idle.rise(pmv.Body(unit), times, poses, up, reverse)
        if moves is not None:                                    # the tube by itself: up in the line, level in tow
            import plasencia_moves as pmv
            for t, pose in zip(times, poses):
                s = t / times[-1]
                down = smooth(((1.0 - s if reverse else s) - LEVEL[0]) / (LEVEL[1] - LEVEL[0]))
                pmv.raise_tube(pose, moves.level, pmv.RAISED * (1.0 - down))
        times = times * slower
        with open(os.path.join(a.out, name + ".gr2"), "wb") as fh:
            fh.write(write_clip(unit.rigs["travel"], name, times, poses, scales))
        made[name] = ("travel", times[-1])
        print(f"{name}: {times[-1]:.3f} s, {len(times)} keys, the mule at full size")
        if a.sheet:
            print("  ", sheet(a.src, a.out, name, "travel", a.moments))
    idle = None
    if mule is not None:                                         # the hitched gun at rest is alive
        idle = plasencia_idle.Tow(unit, mule, unit._read("p500_travel"), game)
        for name, fn in TOW.items():
            if only and name not in only:
                continue
            times, poses = getattr(idle, fn)()
            with open(os.path.join(a.out, name + ".gr2"), "wb") as fh:
                fh.write(write_clip(unit.rigs["travel"], name, times, poses))
            made[name] = ("travel", times[-1])
            print(f"{name}: {times[-1]:.3f} s, {len(times)} keys, the mule and the gunner in tow")
            if a.sheet:
                print("  ", sheet(a.src, a.out, name, "travel", a.moments))
    for name, (model, fn) in CLIPS.items():
        if only and name not in only:
            continue
        times, poses = getattr(maker, fn)()
        if "die" in name:
            poses, report = settle(unit, model, name, times, poses)
            for body, (lowest, last, most) in report.items():
                print(f"   {body}: lowest {lowest:+.3f} m, at the end {last:+.3f} m, moved up to {most:.3f} m")
        with open(os.path.join(a.out, name + ".gr2"), "wb") as fh:
            fh.write(write_clip(unit.rigs[model], name, times, poses))
        made[name] = (model, times[-1])
        print(f"{name}: {times[-1]:.3f} s, {len(times)} keys, {model}")
        if a.sheet:
            print("  ", sheet(a.src, a.out, name, model, a.moments))
    for path in write_jobs(a.src, a.out, made, (moves.grips() if moves is not None else []) + (idle.grips() if idle is not None else [])):
        print(path)
    if a.stop0:
        made = [(n, "travel" if n in ("pm_limber", "pm_unlimber") else CLIPS.get(n, ("unit",))[0])
                for n in list(MOVES) + ["pm_die", "pm_die_tow", "pm_bored", "pm_cheer", "pm_limber", "pm_unlimber"]
                if os.path.isfile(os.path.join(a.out, n + ".gr2"))]
        print(stop0(a.src, a.out, made, a.moments))
    return 0


if __name__ == "__main__":
    sys.exit(main())
