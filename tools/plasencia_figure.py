# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia gunner posed by what he does, not by blending old poses: where his hips, feet and palms
are, how his back bends and what he looks at. tools/plasencia_moves.py writes its clips with it.

A clip is a set of channels, each a few keys in time (`Track`): the curve between keys is smooth and
never overshoots one, so a hand that rests on a wheel rests there. `Figure.pose` turns the channels'
values at one moment into the pose: the standing rest turned and moved, the back bent, the head
turned to its target, then legs and arms solved so that the soles stay on their marks and the palms
(not the wrists) on their grips. The limbs keep their lengths.

Names: his "L" bones are on his right (he is the stock gunner mirrored), and his right is +x.
"""
import math

import numpy as np

from plasencia_moves import ARMS, LEGS, at, turn_onto
from plasencia_unit import man, smooth

RIGHT, LEFT = "L", "R"          # his right hand is the arm of the "L" bones
HEAD_YAW, HEAD_PITCH = 62.0, 30.0
SHIFT = 0.22                    # how far his hips go over the foot he stands on while the other steps
LEND = 0.24                     # how far his hips and shoulders go after a hand that does not reach


class Track:
    """Keys (time, value) with a smooth curve between them (monotone cubic: no overshoot)."""

    def __init__(self, *keys):
        self.t = np.array([float(k[0]) for k in keys])
        self.v = np.array([np.atleast_1d(np.asarray(k[1], np.float64)) for k in keys])
        self.one = np.ndim(keys[0][1]) == 0
        n = len(self.t)
        self.m = np.zeros_like(self.v)
        if n > 2:
            h = np.diff(self.t)[:, None]
            d = np.diff(self.v, axis=0) / h
            for i in range(1, n - 1):
                same = d[i - 1] * d[i] > 0
                w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
                with np.errstate(divide="ignore", invalid="ignore"):
                    mean = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
                self.m[i] = np.where(same, mean, 0.0)

    def __call__(self, t):
        t = float(np.clip(t, self.t[0], self.t[-1]))
        i = int(np.clip(np.searchsorted(self.t, t, side="right") - 1, 0, max(len(self.t) - 2, 0)))
        if len(self.t) == 1:
            out = self.v[0]
        else:
            h = self.t[i + 1] - self.t[i]
            u = (t - self.t[i]) / h
            out = ((2 * u ** 3 - 3 * u ** 2 + 1) * self.v[i] + (u ** 3 - 2 * u ** 2 + u) * h * self.m[i]
                   + (-2 * u ** 3 + 3 * u ** 2) * self.v[i + 1] + (u ** 3 - u ** 2) * h * self.m[i + 1])
        return float(out[0]) if self.one else out


class Steps:
    """A foot: where it stands (x, z, yaw in degrees) and its steps (start, end, (x, z, yaw)[, lift])."""

    def __init__(self, stands, *steps):
        self.stands, self.steps = np.asarray(stands, np.float64), steps

    def __call__(self, t):
        """((x, z, yaw), height, pitch in degrees: the heel up as it leaves, the toe up as it lands)."""
        here = self.stands
        for step in self.steps:
            t0, t1, to = step[:3]
            lift = step[3] if len(step) > 3 else 0.09
            to = np.asarray(to, np.float64)
            if t <= t0:
                break
            if t >= t1:
                here = to
                continue
            u = (t - t0) / (t1 - t0)
            far = min(1.0, float(np.hypot(*(to - here)[:2])) / 0.45)          # a short step hardly tips the foot
            return here + (to - here) * smooth(u), lift * math.sin(math.pi * u ** 0.85), \
                far * (22.0 * math.sin(math.pi * min(1.0, u / 0.55)) * (u < 0.55) - 10.0 * math.sin(
                    math.pi * max(0.0, (u - 0.5) / 0.5)))
        return here, 0.0, 0.0


def about_axis(axis, degrees):
    a = np.asarray(axis, np.float64)
    a = a / np.linalg.norm(a)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    r = math.radians(degrees)
    return np.eye(3) + math.sin(r) * k + (1 - math.cos(r)) * k @ k


def yaw(degrees):
    return about_axis((0.0, 1.0, 0.0), degrees)


def palms(model, names):
    """{side: the middle of the hand's skin in its bone's space} from a model file (uncompressed)."""
    from aoe3game import gr2, gr2_parts
    binds = {b.get("Name").lower(): np.linalg.inv(np.asarray(b.get("InverseWorldTransform"), np.float64)
                                                  .reshape(4, 4).T)
             for b in gr2.load(model).root().get("Models")[0].get("Skeleton").get("Bones")}
    parts = gr2_parts.mesh_parts(model)
    out = {}
    for side, arm in ARMS.items():
        bone = names[man(arm[2])].lower()
        found = []
        for part in parts:
            skin = [n.lower() for n in part["skin_names"]]
            if bone in skin:
                found.append(np.asarray(part["positions"])[np.asarray(part["vertex_bone"]) == skin.index(bone)])
        p = np.concatenate(found)
        out[side] = (np.linalg.inv(binds[bone]) @ np.append((p.min(0) + p.max(0)) / 2, 1.0))[:3]
    return out


class Figure:
    def __init__(self, body, rest, palm):
        """body: plasencia_moves.Body; rest: his standing pose (all the rig's bones); palm: `palms`."""
        self.b, self.rest, self.palm = body, rest, palm
        self.hips = at(rest, "Bip01 Pelvis")
        self.sole = {s: at(rest, LEGS[s][2])[1] for s in LEGS}
        self.stand = {s: (at(rest, LEGS[s][2])[0], at(rest, LEGS[s][2])[2], 0.0) for s in LEGS}
        # the way his face points at rest, in the head bone's frame (his head and the unit face +z)
        self.face = rest[man("Bip01 Head")][:3, :3].T @ np.array([0.0, 0.0, 1.0])

    def hand(self, pose, side):
        return (pose[man(ARMS[side][2])] @ np.append(self.palm[side], 1.0))[:3]

    def put_palm(self, pose, side, target, turns=8):
        """The arm solved so that the palm is at `target`; how far it stays from it is returned."""
        bone = man(ARMS[side][2])
        chest = self._chest(pose)
        out = 1.0 if side == RIGHT else -1.0
        # an elbow falls: down, a little out and back from the chest (never above the shoulder)
        pole = np.array([0.0, -1.0, 0.0]) + chest @ np.array([0.30 * out, 0.0, -0.80])
        for _ in range(turns):
            self.b.reach(pose, ARMS[side], np.asarray(target) - pose[bone][:3, :3] @ self.palm[side], keep_end=False, pole=pole)
        return float(np.linalg.norm(self.hand(pose, side) - target))

    def follow(self, pose, holds, feet, turns=10):
        """A finished pose moved, whole but for its feet, after palms that fall short of what they hold
        ({side: point}); feet: {side: where its ankle is}."""
        pel = man("Bip01 Pelvis")
        for _ in range(turns):
            short = np.zeros(3)
            for s, point in holds.items():
                if self.put_palm(pose, s, point, turns=4) > 0.003:
                    d = np.asarray(point) - self.hand(pose, s)
                    short += d / len(holds)
            if not short.any():
                break
            pose[pel][:3, 3] += short
            self.b.u.chain(pose)
            for s, ankle in feet.items():
                self.b.reach(pose, LEGS[s], ankle)
        return pose

    def look(self, pose, target, weight=1.0):
        """Neck and head turned towards a point, within what a neck does from the chest."""
        head = man("Bip01 Head")
        now = pose[head][:3, :3] @ self.face
        want = np.asarray(target, np.float64) - at(pose, "Bip01 Head")
        want = want / np.linalg.norm(want)
        chest = self._chest(pose)
        local = chest.T @ want
        a = math.degrees(math.atan2(local[0], local[2]))
        e = math.degrees(math.asin(np.clip(local[1], -1.0, 1.0)))
        a, e = np.clip(a, -HEAD_YAW, HEAD_YAW), np.clip(e, -HEAD_PITCH, HEAD_PITCH)
        ca = math.cos(math.radians(e))
        want = chest @ np.array([ca * math.sin(math.radians(a)), math.sin(math.radians(e)), ca * math.cos(math.radians(a))])
        want = now + (want - now) * weight
        want /= np.linalg.norm(want)
        half = now + (want - now) * 0.4
        self.b.turn(pose, "Bip01 Neck", turn_onto(now, half / np.linalg.norm(half)))
        now = pose[head][:3, :3] @ self.face
        self.b.turn(pose, "Bip01 Head", turn_onto(now, want))

    def _chest(self, pose):
        """The chest's turn from the rest (3 x 3): its forward is +z there."""
        i = man("Bip01 Spine1")
        return pose[i][:3, :3] @ self.rest[i][:3, :3].T

    def pose(self, hips=None, bend=0.0, hands=None, **state):
        """`_pose`, the body lent to a hand that falls short: his hips go towards what it holds, and his
        back bends for what is low, until the palm is there (or LEND is spent)."""
        hips = np.array(self.hips if hips is None else hips, np.float64)
        for s, ((_x, _z, _y), height, _p) in (state.get("feet") or {}).items():
            if height > 0:                          # a foot in the air: his weight goes over the other one
                x, z, _ = state["feet"][LEFT if s == RIGHT else RIGHT][0]
                hips = hips + np.array([x - hips[0], 0.0, z - hips[2]]) * min(1.0, height / 0.08) * SHIFT
        moved, more = np.zeros(3), 0.0
        p = self._pose(hips=hips, bend=bend, hands=hands, **state)
        for _ in range(7):
            short = np.zeros(3)
            for s, (point, w) in (hands or {}).items():
                if w > 0 and self.miss[s] > 0.004:
                    d = self.short[s] * w * w
                    short += d if np.abs(d).max() > np.abs(short).max() else 0.0
            if not short.any():
                break
            step = short * (0.9, 0.35, 0.9)
            moved += step
            size = np.linalg.norm(moved)
            moved *= min(1.0, LEND / max(size, 1e-9))
            more = min(26.0, more + max(0.0, -short[1]) * 75.0)
            p = self._pose(hips=hips + moved, bend=bend + more, hands=hands, **state)
        return p

    def _pose(self, hips=None, turn=0.0, tilt=0.0, roll=0.0, bend=0.0, twist=0.0, shrug=0.0, look=None, look_weight=1.0,
             feet=None, hands=None, base=None):
        """hips: the pelvis (x, y, z). turn: the whole body's yaw; tilt, roll: the pelvis forward and
        sideways; bend, twist: the back forward and round, past the pelvis; shrug: the shoulders up; all
        in degrees. look: a point. feet: {side: ((x, z, yaw), height, pitch)}. hands: {side: (point, weight)}:
        the palm brought to the point by that weight from where the arm hangs."""
        p = [m.copy() for m in (self.rest if base is None else base)]
        pel = man("Bip01 Pelvis")
        self.b.turn(p, "Bip01 Pelvis", yaw(turn))
        p[pel][:3, 3] = self.hips if hips is None else hips
        self.b.u.chain(p)
        side_axis, ahead = yaw(turn)[:, 0], yaw(turn)[:, 2]
        self.b.turn(p, "Bip01 Pelvis", about_axis(ahead, roll) @ about_axis(side_axis, tilt))
        for bone, share in (("Bip01 Spine", 0.45), ("Bip01 Spine1", 0.55)):
            self.b.turn(p, bone, yaw(twist * share) @ about_axis(side_axis, bend * share) @ about_axis(ahead, -roll * 0.5))
        if shrug:
            self.b.turn(p, "Bip01 L Clavicle", about_axis(ahead, shrug))
            self.b.turn(p, "Bip01 R Clavicle", about_axis(ahead, -shrug))
        if look is not None:
            self.look(p, look, look_weight)
        for s in LEGS:
            (x, z, y), height, pitch = (self.stand[s], 0.0, 0.0) if feet is None else feet[s]
            foot = man(LEGS[s][2])
            p[foot][:3, :3] = yaw(y) @ about_axis((1.0, 0.0, 0.0), pitch) @ self.rest[foot][:3, :3]
            # the heel up about the ball of the foot, the toe up about the heel: the ankle rises with either
            rise = 0.17 * math.sin(math.radians(max(pitch, 0.0)))
            # the knee goes the way the foot points, a little after the hips
            self.b.reach(p, LEGS[s], (x, self.sole[s] + height + rise, z), pole=yaw(0.65 * y + 0.35 * turn)[:, 2])
        self.miss, self.short = {}, {}
        for s, (point, w) in (hands or {}).items():
            if w <= 0:
                continue
            free = self.hand(p, s)
            goal = free + (np.asarray(point) - free) * w
            self.miss[s] = self.put_palm(p, s, goal)
            self.short[s] = goal - self.hand(p, s)
        return p


def calm(body, poses, bones, passes=2, loop=False):
    """The turns of some of his bones evened over time (each frame with its two neighbours, 1-2-1), the
    clip's ends as they were: an arm solved frame by frame can spin about itself where it passes close
    to its shoulder. Joints are chained again; what a hand holds is to be solved again after it."""
    index = [man(b) for b in bones]
    n = len(poses)
    for _ in range(passes):
        turns = np.array([[p[i][:3, :3] for i in index] for p in poses])
        for k in range(0 if loop else 1, n if loop else n - 1):
            before, after = turns[(k - 1) % (n - 1) if loop else k - 1], turns[(k + 1) % (n - 1) if loop else k + 1]
            for j, i in enumerate(index):
                u, _s, vt = np.linalg.svd(before[j] + 2 * turns[k][j] + after[j])
                r = u @ vt
                if np.linalg.det(r) > 0:
                    poses[k][i][:3, :3] = r
        for p in poses:
            body.u.chain(p)
    return poses


SLEEVES = [b for arm in ARMS.values() for b in arm] + ["+Bip01 L UpperArm", "+Bip01 L ForeArm", "+Bip01 R UpperArm",
                                                       "+Bip01 R ForeArm"]
