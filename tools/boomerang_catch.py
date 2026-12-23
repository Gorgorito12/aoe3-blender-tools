# SPDX-License-Identifier: GPL-3.0-or-later
"""The body's catch for a returning boomerang (tools/boomerang_unit.py): a reload clip in which the
thrower watches the weapon come back, raises an open hand in front of the face, catches it, gives with
the arm and brings it down to the pose the next throw starts in.

    venv\\Scripts\\python -I tools/boomerang_catch.py --src <folder> --out <folder> [--name boomerang]
        [--catch 0.5] [--length 1.2] [--body body.gr2] [--throw-clip throw.gr2] [--weapon <name>.gr2]
        [--old-clip reload.gr2]

It writes `<name>_reload.gr2`, `catch-job.json` (the job of tools/check_anim.py; the old reload clip is
listed under `removed`) and prints where the middle of the weapon is at the catch, in the thrower's own
frame (metres to the right, up and forward): the point the flying weapon has to end at.

The clip is made on the human Bip01 rig of the body: it starts in the last pose of the throw clip and ends
in its first one, so neither seam jumps. The feet stay where the throw leaves them. The weapon is held as
in the first frame of the throw. Everything between is keyed below (`Gesture`), each part of the body with
its own times: the eyes lead, then the trunk, then the hand; the catch is felt in the hand first.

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
HAND = np.array([0.15, 1.80, 0.46])     # where the wrist waits, metres: right, up, forward of the body
OUT = (-0.50, 0.08, 0.86)       # the way the weapon points as it is caught: ahead and to his left
FACE = np.array([0.0, -0.05, 1.0])      # the way the face looks in the first frame of the throw
ROOT, HEAD, HOLDS = "bip01", "bip01 head", "bip01 prop1"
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
        ends = {}
        for s in "lr":
            for n, p in (("first", first), ("last", last)):
                ends[s, n] = (p[CHAIN[s, "arm"][2]], elbow_way(p, CHAIN[s, "arm"]))
        at_catch = lying(OUT)
        given = lying((-0.25, 0.30, 0.92), (0.30, 1.0, 0.0))
        K = gp.Keys
        self.move = K([(0.0, {"v": (0, 0, 0)}), (0.18, {"v": (0, -0.012, 0.025)}), (0.42, {"v": (0, 0.010, 0.07)}),
                       (CATCH, {"v": (0, 0.006, 0.065)}), (0.64, {"v": (0, -0.075, -0.05)}),
                       (0.92, {"v": (0, -0.02, -0.01)}), (LENGTH, {"v": (0, 0, 0)})])
        self.hips = K([(0.0, {"v": 0.0}), (0.40, {"v": -6.0}), (CATCH, {"v": -6.0}), (0.66, {"v": 4.0}),
                       (1.0, {"v": 0.0})])
        self.trunk = K([(0.0, {"v": (0, 0)}), (0.18, {"v": (-4, -8)}), (0.42, {"v": (-7, -30)}),
                        (CATCH, {"v": (-7, -30)}), (0.65, {"v": (2, 9)}), (0.95, {"v": (1, 2)}),
                        (LENGTH, {"v": (0, 0)})])
        self.look = K([(0.0, {"v": (-1.2, 2.1, 5.0), "w": 0.0}), (0.16, {"v": (-1.0, 2.1, 4.2), "w": 1.0}),
                       (0.42, {"v": (-0.35, 1.95, 1.6)}), (CATCH, {"v": (0.02, 1.86, 1.0)}),
                       (0.66, {"v": (0.10, 1.62, 1.0)}), (0.90, {"v": (-0.10, 1.70, 4.0), "w": 1.0}),
                       (LENGTH, {"v": (-0.10, 1.70, 5.0), "w": 0.0})])
        self.right = K([(0.0, {"v": ends["r", "first"][0][:3, 3], "pole": ends["r", "first"][1]}),
                        (0.20, {"v": (0.34, 1.34, 0.16), "pole": (0.75, -0.65, -0.15)}),
                        (0.42, {"v": HAND + (0, -0.02, -0.02), "pole": (0.60, -0.80, -0.20)}),
                        (CATCH, {"v": HAND, "pole": (0.60, -0.80, -0.20)}),
                        (0.63, {"v": (0.37, 1.52, 0.06), "pole": (0.80, -0.60, -0.40)}),
                        (0.90, {"v": (0.34, 1.27, -0.22), "pole": (0.60, -0.50, -0.60)}),
                        (LENGTH, {"v": ends["r", "last"][0][:3, 3], "pole": ends["r", "last"][1]})])
        self.left = K([(0.0, {"v": ends["l", "first"][0][:3, 3], "pole": ends["l", "first"][1]}),
                       (0.42, {"v": (-0.40, 1.17, 0.20), "pole": (-0.80, -0.50, -0.50)}),
                       (0.52, {"v": (-0.40, 1.17, 0.20), "pole": (-0.80, -0.50, -0.50)}),
                       (0.90, {"v": (-0.16, 1.30, 0.38), "pole": (-0.55, -0.75, -0.35)}),
                       (LENGTH, {"v": ends["l", "last"][0][:3, 3], "pole": ends["l", "last"][1]})])
        in_hand = self.hold[:3, :3].T
        carried = blend_turns(given @ in_hand, ends["r", "last"][0][:3, :3], 0.55)
        quats, before = [], None
        for t, m in ((0.0, ends["r", "first"][0][:3, :3]), (0.40, at_catch @ in_hand), (CATCH, at_catch @ in_hand),
                     (0.64, given @ in_hand), (0.90, carried), (LENGTH, ends["r", "last"][0][:3, :3])):
            q = ga.matrix_quat(m)
            q = -q if before is not None and q @ before < 0 else q
            quats.append((t, {"v": q}))
            before = q
        self.wrist = K(quats)
        self.base = K([(0.0, {"v": 0.0}), (0.55, {"v": 0.0}), (LENGTH, {"v": 1.0})])

    def limb(self, pose, side, part, target, pole, end_frame=None):
        return gp.two_bone_ik(pose, self.rig, *CHAIN[side, part], target, pole, Z, Z, end_frame)

    def turned(self, pose, bone, rot):
        return gp.transform_branch(pose, self.rig, bone, gp.about(pose[bone][:3, 3], rot))

    def at(self, t):
        w = self.base.at(t)["v"]
        p = self.first if w <= 0.0 else self.last if w >= 1.0 else gp.blend(self.rig, self.first, self.last, w)
        feet = {s: p[CHAIN[s, "leg"][2]].copy() for s in "lr"}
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
        hand = self.left.at(t)
        frame = blend_turns(self.first["bip01 l hand"], self.last["bip01 l hand"], w)
        p = self.limb(p, "l", "arm", hand["v"], hand["pole"], frame)
        hand = self.right.at(t)
        q = self.wrist.at(t)["v"]
        p = self.limb(p, "r", "arm", hand["v"], hand["pole"], quat_matrix(q / np.linalg.norm(q))[:3, :3])
        p = dict(p)
        p[HOLDS] = p["bip01 r hand"] @ self.hold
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
