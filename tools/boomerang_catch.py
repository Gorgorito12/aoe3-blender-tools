# SPDX-License-Identifier: GPL-3.0-or-later
"""The body's catch for a returning boomerang (tools/boomerang_unit.py): a reload clip in which the
thrower watches the weapon come back, steps half a pace towards it with an arm stretched out, catches it,
lets it swing on past his side in one arc and comes round into the pose the next throw starts in.

    venv\\Scripts\\python -I tools/boomerang_catch.py --src <folder> --out <folder> [--name boomerang]
        [--catch 0.5] [--length 1.2] [--body body.gr2] [--throw-clip throw.gr2] [--weapon <name>.gr2]
        [--old-clip reload.gr2]

It writes `<name>_reload.gr2`, `catch-job.json` (the job of tools/check_anim.py; the old reload clip is
listed under `removed`) and prints where the middle of the weapon is at the catch, in the thrower's own
frame (metres to the right, up and forward): the point the flying weapon has to end at.

The clip is made on the human Bip01 rig of the body: it starts in the last pose of the throw clip and ends
in its first one, so neither seam jumps. The front foot steps out and back, the rear one stays on its toes.
The weapon is held as in the first frame of the throw. Everything between is keyed below (`Gesture`), each
part of the body with its own times: the eyes lead, then the hips, the trunk and the hand; the catch is felt
in the hand first, then in the trunk, the hips and the front foot.

The key `returningProjectile` plays the first half faster than the second (0.37 and 1.37 s of the game for a
target 10 m away): the second half is keyed at about twice the pace it is seen at.

The body files are the game's: keep them and the outputs out of the repository.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
from aoe3game import gr2, gr2_anim as ga, gr2_mesh, gr2_pose as gp  # noqa: E402
from aoe3game.gr2_skin import quat_matrix  # noqa: E402

FPS = 60
CATCH = 0.50                    # seconds: when the keys below have the weapon in the hand
LENGTH = 1.20                   # ... and how long they are
HAND = np.array([0.13, 1.86, 0.78])     # where the wrist meets it, metres: right, up, forward of the body
OUT = (-0.50, 0.08, 0.86)       # the way the weapon points as it is caught: ahead and to his left
STEP = 0.18                     # how far the front foot steps out, metres
TOE = 0.20                      # from an ankle to its toes, and to the heel behind it
HEEL = 0.07
FACE = np.array([0.0, -0.05, 1.0])      # the way the face looks in the first frame of the throw
ROOT, HEAD, HOLDS = "bip01", "bip01 head", "bip01 prop1"
BAR = "bone hitpointbar"        # where the game draws the health bar: it does not follow the body, as in the stock clips
CHAIN = {(s, "arm"): tuple(f"bip01 {s} {b}" for b in ("upperarm", "forearm", "hand")) for s in "lr"}
CHAIN.update({(s, "leg"): tuple(f"bip01 {s} {b}" for b in ("thigh", "calf", "foot")) for s in "lr"})
Z = np.array([0.0, 0.0, 1.0])


def turn(axis, degrees):
    return gp.axis_matrix(np.asarray(axis, np.float64), degrees)


def lying(along, normal=(0.0, 1.0, 0.0)):
    """The weapon's turn (3 x 3) when its long axis points `along` and its flat side faces `normal`."""
    along = gp.unit(along)
    normal = gp.unit(np.asarray(normal, np.float64) - np.dot(normal, along) * along)
    return np.stack([along, np.cross(normal, along), normal], axis=1)


def bend_normal(pose, chain):
    """The normal of a limb's plane as it bends in a pose, in its upper bone's frame."""
    a, b, c = (pose[n][:3, 3] for n in chain)
    return pose[chain[0]][:3, :3].T @ gp.unit(np.cross(b - a, c - b))


class Path(gp.Keys):
    """Keys joined by a curve that goes through them without stopping (Catmull-Rom): the way of a hand. It
    starts and ends at rest."""

    def __init__(self, keys):
        super().__init__(keys)
        t = self.times[:, None]
        for name, (y, slopes, nd) in self.channels.items():
            slopes = np.zeros_like(y)
            slopes[1:-1] = (y[2:] - y[:-2]) / (t[2:] - t[:-2])
            self.channels[name] = (y, slopes, nd)


def elbow_way(pose, chain):
    """The direction the middle joint of a limb falls to in a pose: the pole that leaves the limb alone."""
    a, b, c = (pose[n][:3, 3] for n in chain)
    line = gp.unit(c - a)
    return gp.unit((b - a) - ((b - a) @ line) * line)


class Gesture:
    """The keyed catch on a rig: `at(t)` is the pose at t seconds, {bone (lower case): world frame}."""

    def __init__(self, rig, first, last):
        """first, last: the poses it starts and ends in (`Rig.by_name`)."""
        self.rig, self.first, self.last = rig, first, last
        self.hold = np.linalg.inv(last["bip01 r hand"]) @ last[HOLDS]        # the weapon in the hand
        self.face = last[HEAD][:3, :3].T @ gp.unit(FACE)
        self.bends = {key: bend_normal(last, chain) for key, chain in CHAIN.items()}
        self.palm = {n: p["bip01 l forearm"][:3, :3].T @ p["bip01 l hand"][:3, :3] for n, p in (("first", first), ("last", last))}
        ends = {}
        for s in "lr":
            for n, p in (("first", first), ("last", last)):
                ends[s, n] = (p[CHAIN[s, "arm"][2]][:3, 3], elbow_way(p, CHAIN[s, "arm"]))
        K = gp.Keys
        self.move = Path([(0.0, {"v": (0, 0, 0)}), (0.10, {"v": (0, -0.030, -0.035)}), (0.28, {"v": (0, -0.045, 0.10)}),
                          (0.46, {"v": (0, -0.060, 0.215)}), (0.52, {"v": (0, -0.065, 0.215)}),
                          (0.64, {"v": (0.01, -0.115, 0.08)}), (0.77, {"v": (0.02, -0.130, -0.06)}),
                          (0.93, {"v": (0.02, -0.095, -0.105)}), (1.07, {"v": (0.01, -0.035, -0.045)}), (LENGTH, {"v": (0, 0, 0)})])
        self.hips = Path([(0.0, {"v": 0.0}), (0.10, {"v": 3.0}), (0.30, {"v": -11.0}), (0.45, {"v": -18.0}),
                          (0.52, {"v": -17.0}), (0.68, {"v": 3.0}), (0.82, {"v": 9.0}), (1.02, {"v": 5.0}),
                          (LENGTH, {"v": 0.0})])
        self.trunk = Path([(0.0, {"v": (0, 0)}), (0.12, {"v": (2, 3)}), (0.30, {"v": (7, -18)}), (0.46, {"v": (11, -38)}),
                           (0.51, {"v": (10, -38)}), (0.62, {"v": (-3, -8)}), (0.74, {"v": (-3, 10)}),
                           (0.88, {"v": (2, 13)}), (1.05, {"v": (0, 9)}), (LENGTH, {"v": (0, 0)})])
        self.look = K([(0.0, {"v": (-0.6, 2.1, 5.0), "w": 0.0}), (0.14, {"v": (-0.7, 2.1, 4.2), "w": 1.0}),
                       (0.40, {"v": (-0.5, 2.0, 2.0)}), (CATCH, {"v": (-0.05, 1.92, 1.35)}),
                       (0.62, {"v": (0.40, 1.62, 0.95)}), (0.80, {"v": (0.60, 1.70, 3.0), "w": 1.0}), (1.0, {"v": (0.2, 1.70, 4.0), "w": 0.6}),
                       (LENGTH, {"v": (-0.05, 1.70, 5.0), "w": 0.0})])
        self.right = Path([(0.0, {"v": ends["r", "first"][0]}), (0.11, {"v": (0.33, 1.07, -0.18)}),
                           (0.26, {"v": (0.36, 1.33, 0.32)}), (0.40, {"v": (0.23, 1.73, 0.66)}), (CATCH, {"v": HAND}),
                           (0.56, {"v": (0.21, 1.82, 0.58)}), (0.64, {"v": (0.42, 1.60, 0.20)}),
                           (0.72, {"v": (0.53, 1.27, -0.16)}), (0.81, {"v": (0.47, 1.06, -0.34)}),
                           (0.92, {"v": (0.41, 1.15, -0.52)}), (1.05, {"v": (0.32, 1.35, -0.54)}),
                           (LENGTH, {"v": ends["r", "last"][0]})])
        self.right_elbow = K([(0.0, {"v": ends["r", "first"][1]}), (0.26, {"v": (0.75, -0.65, -0.10)}),
                              (CATCH, {"v": (0.60, -0.80, -0.10)}), (0.64, {"v": (0.70, -0.30, -0.65)}),
                              (0.84, {"v": (0.55, 0.00, -0.83)}), (LENGTH, {"v": ends["r", "last"][1]})])
        self.left = Path([(0.0, {"v": ends["l", "first"][0]}), (0.14, {"v": (-0.12, 1.30, 0.42)}),
                          (0.32, {"v": (-0.44, 1.18, 0.16)}), (0.48, {"v": (-0.50, 1.20, 0.00)}),
                          (0.62, {"v": (-0.62, 1.34, 0.12)}), (0.74, {"v": (-0.60, 1.44, 0.30)}),
                          (0.92, {"v": (-0.45, 1.44, 0.41)}), (1.06, {"v": (-0.17, 1.42, 0.49)}), (LENGTH, {"v": ends["l", "last"][0]})])
        self.left_elbow = K([(0.0, {"v": ends["l", "first"][1]}), (0.36, {"v": (-0.15, -0.35, -0.92)}),
                             (0.72, {"v": (-0.20, -0.65, -0.73)}), (LENGTH, {"v": ends["l", "last"][1]})])
        # the front foot: how far out, how high, and tipped (toes up on its heel, + ; heel up on its toes, -)
        self.front = K([(0.0, {"z": 0.0, "y": 0.0, "tip": 0.0}), (0.09, {"z": 0.0, "y": 0.0, "tip": -6.0}),
                        (0.23, {"z": 0.10, "y": 0.09, "tip": 10.0}), (0.35, {"z": STEP, "y": 0.0, "tip": 10.0}),
                        (0.41, {"z": STEP, "y": 0.0, "tip": 0.0}), (0.60, {"z": STEP, "y": 0.0, "tip": 0.0}),
                        (0.72, {"z": STEP, "y": 0.0, "tip": 10.0}), (0.85, {"z": 0.08, "y": 0.08, "tip": 8.0}),
                        (0.98, {"z": 0.0, "y": 0.0, "tip": 0.0}), (LENGTH, {"z": 0.0, "y": 0.0, "tip": 0.0})])
        self.rear = K([(0.0, {"tip": 0.0}), (0.14, {"tip": 0.0}), (0.44, {"tip": -30.0}), (0.52, {"tip": -30.0}),
                       (0.68, {"tip": 0.0}), (LENGTH, {"tip": 0.0})])
        self.base = K([(0.0, {"v": 0.0}), (0.55, {"v": 0.0}), (LENGTH, {"v": 1.0})])
        # the wrist, as the hand's turn from the forearm: the throw's own at both ends
        rel = {n: p["bip01 r forearm"][:3, :3].T @ p["bip01 r hand"][:3, :3] for n, p in (("first", first), ("last", last))}
        arm = self.reaching(CATCH)["bip01 r forearm"][:3, :3]
        rel["catch"] = arm.T @ lying(OUT) @ self.hold[:3, :3].T
        rel["given"] = blend_turns(rel["catch"], rel["last"], 0.45)
        quats, before = [], None
        for t, n in ((0.0, "first"), (0.38, "catch"), (0.52, "catch"), (0.64, "given"), (0.84, "last"), (LENGTH, "last")):
            q = ga.matrix_quat(rel[n])
            q = -q if before is not None and q @ before < 0 else q
            quats.append((t, {"v": q}))
            before = q
        self.wrist = K(quats)

    def limb(self, pose, side, part, target, pole, end_frame=None):
        return gp.two_bone_ik(pose, self.rig, *CHAIN[side, part], target, pole, Z, Z, end_frame, self.bends[side, part])

    def turned(self, pose, bone, rot):
        return gp.transform_branch(pose, self.rig, bone, gp.about(pose[bone][:3, 3], rot))

    def foot(self, frame, forward, up, tip):
        """An ankle's frame moved out, lifted and tipped: on its heel (tip above 0) or on its toes (below 0)."""
        ahead = frame[:3, 3] * (1, 0, 1)
        pivot = ahead + (0, 0, -HEEL if tip > 0 else TOE)
        moved = gp.about(pivot, turn((1, 0, 0), -tip)) @ frame
        moved[:3, 3] += (0, up, forward)
        return moved

    def reaching(self, t):
        """The pose at t with the right hand still as the forearm carries it."""
        w = self.base.at(t)["v"]
        p = self.first if w <= 0.0 else self.last if w >= 1.0 else gp.blend(self.rig, self.first, self.last, w)
        front = self.front.at(t)
        feet = {"l": self.foot(p[CHAIN["l", "leg"][2]], front["z"], front["y"], front["tip"]),
                "r": self.foot(p[CHAIN["r", "leg"][2]], 0.0, 0.0, self.rear.at(t)["tip"])}
        knees = {s: elbow_way(p, CHAIN[s, "leg"]) for s in "lr"}
        p = gp.translate(p, self.rig, ROOT, self.move.at(t)["v"])
        p = self.turned(p, ROOT, turn((0, 1, 0), self.hips.at(t)["v"]))
        pitch, yaw = self.trunk.at(t)["v"]
        half = turn((0, 1, 0), yaw / 2) @ turn((1, 0, 0), pitch / 2)
        for bone in ("bip01 spine", "bip01 spine1"):
            p = self.turned(p, bone, half)
        for s in "lr":
            p = self.limb(p, s, "leg", feet[s][:3, 3], knees[s], feet[s][:3, :3])
        look = self.look.at(t)
        face, to = p[HEAD][:3, :3] @ self.face, gp.unit(look["v"] - p[HEAD][:3, 3])
        axis = np.cross(face, to)
        s = float(np.linalg.norm(axis))
        if s > 1e-9 and look["w"] > 0.0:
            p = self.turned(p, HEAD, turn(axis / s, math.degrees(math.atan2(s, float(face @ to))) * look["w"]))
        p = self.limb(p, "l", "arm", self.left.at(t)["v"], self.left_elbow.at(t)["v"])
        p = self.palmed(p, "l", blend_turns(self.palm["first"], self.palm["last"], w))
        return self.limb(p, "r", "arm", self.right.at(t)["v"], self.right_elbow.at(t)["v"])

    def palmed(self, pose, side, rel):
        """The pose with a hand turned `rel` from its forearm."""
        hand = f"bip01 {side} hand"
        return self.turned(pose, hand, pose[f"bip01 {side} forearm"][:3, :3] @ rel @ pose[hand][:3, :3].T)

    def at(self, t):
        q = self.wrist.at(t)["v"]
        p = dict(self.palmed(self.reaching(t), "r", quat_matrix(q / np.linalg.norm(q))[:3, :3]))
        p[HOLDS] = p["bip01 r hand"] @ self.hold
        if BAR in p:
            p[BAR] = self.last[BAR]
        return p


def blend_turns(a, b, w):
    """The turn (3 x 3) a share w of the way from a's to b's, the short way."""
    return quat_matrix(ga.slerp(ga.matrix_quat(a[:3, :3]), ga.matrix_quat(b[:3, :3]), w))[:3, :3]


def clip_times(length, fps=FPS):
    return np.linspace(0.0, length, int(round(length * fps)) + 1)


def body_clip(name, rig, gesture, length, catch=CATCH):
    """Bytes of the clip. `catch` and `length` stretch the keys' two halves (before and after the catch)."""
    times = clip_times(length)
    old = np.where(times <= catch, times * CATCH / catch,
                   CATCH + (times - catch) * (LENGTH - CATCH) / (length - catch))
    local = [rig.localise(gesture.at(t)) for t in old]
    tracks = [(bone, times, np.array([k[i][0] for k in local]), np.array([k[i][1] for k in local]))
              for i, bone in enumerate(rig.names)]
    return ga.animation_file(name, length, "Bip01", tracks, basis=rig.basis, timestep=1.0 / FPS)


def weapon_middle(data, rig):
    """The middle of the weapon's mesh on its bone, in the body's axes and units."""
    turned, scale = ga.Rig.of(gr2.load(data).root()).basis.to(rig.basis)
    pts = np.concatenate([np.asarray(m["file_positions"], np.float64) for m in gr2_mesh.read(data)["meshes"]])
    return (turned @ ((pts.min(0) + pts.max(0)) / 2)) * scale


def write_job(a, out):
    here = os.path.abspath(a.src)
    unit = {"model": os.path.join(here, a.body), "rig": "human"}
    clip = {"anims": {"unit": f"{a.name}_reload.gr2"}, "duration": a.length, "loop": False}
    job = {"fps": 30, "ground": 0.0, "actors": {"unit": unit}, "clips": {"reload": clip},
           "removed": {"reload": "the crouch to take a new weapon from the belt: the weapon comes back"}}
    old = {"fps": 30, "ground": 0.0, "actors": {"unit": unit},
           "clips": {"reload": {"anims": {"unit": os.path.join(here, a.old_clip)}, "loop": False}}}
    for name, spec in (("catch-job.json", job), ("catch-old-job.json", old)):
        with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
            json.dump(spec, fh, indent=1)
    return os.path.join(out, "catch-job.json")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", required=True, help="the uncompressed body, throw clip, old reload clip and weapon")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="boomerang", help="the start of the written files' names")
    ap.add_argument("--body", default="body.gr2")
    ap.add_argument("--throw-clip", default="throw.gr2")
    ap.add_argument("--old-clip", default="reload.gr2", help="the reload clip it replaces, for the checks")
    ap.add_argument("--weapon", default="", help="the weapon's model (default <name>.gr2)")
    ap.add_argument("--catch", type=float, default=CATCH, help="seconds into the clip when it is caught")
    ap.add_argument("--length", type=float, default=LENGTH, help="the clip's length, seconds")
    a = ap.parse_args(argv)
    if not 0.2 <= a.catch <= a.length - 0.2:
        raise SystemExit("--catch has to leave 0.2 s before it and after it")

    def read(name):
        with open(os.path.join(a.src, name), "rb") as fh:
            return fh.read()
    rig = ga.Rig.of(gr2.load(read(a.body)).root())
    throw = ga.Animation.load(read(a.throw_clip))
    gesture = Gesture(rig, rig.by_name(rig.pose(throw, throw.duration)), rig.by_name(rig.pose(throw, 0.0)))
    data = body_clip(f"{a.name}_reload", rig, gesture, a.length, a.catch)
    if not gr2.crc_ok(data):
        raise RuntimeError("the written clip fails its CRC")
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, f"{a.name}_reload.gr2"), "wb") as fh:
        fh.write(data)
    print(f"{a.name}_reload.gr2: {a.length:.3f} s, the catch at {a.catch:.3f} s")
    middle = gesture.at(CATCH)[HOLDS] @ np.append(weapon_middle(read(a.weapon or a.name + ".gr2"), rig), 1.0)
    print(f"the weapon's middle at the catch: right {middle[0]:.2f}, up {middle[1]:.2f}, forward {middle[2]:.2f}")
    print(write_job(a, a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
