# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia gun's own clips with the gunner at his place beside the trail: rest, fire, reload and
the march. tools/plasencia_unit.py runs it (`--moves`); it has no command line of its own.

The first clips kept the gunner behind the trail: he walked to the wheel to fire and back at the end
of the reload. JTMaston's notes of 2026-12-21 put him beside the gun, between the wheel and the trail's
end, so that the recoil brings the wheel to his foot. What each clip is made of:

- `pm_rest` (3 s loop): the old standing pose at the new place, the arms hanging, a breath a loop (the
  spine leans back and the neck answers, the upper arms sway a little).
- `pm_act` (the old length, the shot at the old moment): he braces where he stands; the gun recoils
  (fastest at the start, easing out) and its trail lifts about the axle and falls; he steps to the
  wheel; then the old push, its strides lengthened by the recoil's ratio, takes the gun home.
- `pm_back` (the old length): the old reload at the breech, then two steps back to his place.
- `pm_roll` (the old loop): the old march, the trail and the hands on it rising and falling with each
  step, on an arc about the axle.

Feet are planted by a two-bone solve (the thigh and the calf turned the least that takes the ankle to
its place); a foot that moved in the old clip moves here, one that stood stands.
"""
import math

import numpy as np

from plasencia_unit import CANNON, FPS, ORDER, TREE, blend, man, smooth

PLACE = (-0.82, -1.20)          # the pelvis at rest (x, z): beside the trail, between wheel and tow eye
RECOIL = 0.47                   # the wheel's rear edge then stands 0.17 ahead of his right foot
LIFT = 7.0                      # degrees: the trail's end rises 0.2
BOB = 0.03                      # the trail's end and the hands on it, up and down in the march
REST_LENGTH = 2.667             # the stock grenadier's idle, whose chest turns 5.3 degrees in a breath
BREATH = 6.0                    # degrees the chest turns in a breath
STAND = 0.065                   # how much taller he stands than in the first clips (his knees were bent 50 degrees)
UPRIGHT = 6.0                   # degrees his back straightens at rest
# where each hand holds the left wheel's rim while he pushes: the angle from straight ahead over the
# top, when he takes it; the hands ride the rim as it rolls home
GRIPS = {"L": 142.0, "R": 160.0}
RIM = 0.53
SHOT = 0.583                    # the Attack tag of the anim file (0.254545 of the clip)
KIDS = {}
for _c, _p in TREE.items():
    KIDS.setdefault(_p, []).append(_c)
TWINS = {"Bip01 L UpperArm": "+Bip01 L UpperArm", "Bip01 L ForeArm": "+Bip01 L ForeArm",
         "Bip01 R UpperArm": "+Bip01 R UpperArm", "Bip01 R ForeArm": "+Bip01 R ForeArm"}
LEGS = {"L": ("Bip01 L Thigh", "Bip01 L Calf", "Bip01 L Foot"), "R": ("Bip01 R Thigh", "Bip01 R Calf", "Bip01 R Foot")}
ARMS = {"L": ("Bip01 L UpperArm", "Bip01 L ForeArm", "+Bip01 L Hand"),
        "R": ("Bip01 R UpperArm", "Bip01 R ForeArm", "+Bip01 R Hand")}
GUN = (1, 4, 5, 6)              # body, axle, muzzle, breech: one piece
WHEELS = (2, 3)


def at(pose, name):
    return pose[man(name)][:3, 3].copy()


def rot_x(angle):
    c, s = math.cos(angle), math.sin(angle)
    m = np.eye(4)
    m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    return m


def about(m, point):
    """The rotation m (4 x 4) about a point."""
    a, b = np.eye(4), np.eye(4)
    a[:3, 3], b[:3, 3] = -np.asarray(point), point
    return b @ m @ a


def turn_onto(a, b):
    """The least rotation (3 x 3) that takes direction a onto direction b."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v, c = np.cross(a, b), float(a @ b)
    if c < -0.999999:
        axis = np.cross(a, (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0))
        axis /= np.linalg.norm(axis)
        return 2.0 * np.outer(axis, axis) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1.0 + c)


class Body:
    """The gunner's joints on the flat rig: rotations set here, positions chained from the pelvis."""

    def __init__(self, unit):
        from aoe3game import anim_check as ac
        self.u = unit
        # the way each hinge bends, in its upper bone's own frame (as check_anim judges it)
        self.bend = {}
        for chain, sign in ((LEGS["L"], -1.0), (LEGS["R"], -1.0), (ARMS["L"], 1.0), (ARMS["R"], 1.0)):
            self.bend[chain[0]] = sign * (unit.rest[man(chain[0])][:3, :3].T @ np.asarray(ac.FORWARD, np.float64))

    def move(self, pose, d):
        pose[man("Bip01 Pelvis")][:3, 3] += d
        return self.u.chain(pose)

    def turn(self, pose, bone, r):
        """Bone and all that hangs from it turned by r (3 x 3, world) about its joint."""
        todo = [bone]
        while todo:
            b = todo.pop()
            pose[man(b)][:3, :3] = r @ pose[man(b)][:3, :3]
            if b in TWINS:
                pose[man(TWINS[b])][:3, :3] = r @ pose[man(TWINS[b])][:3, :3]
            todo += [k for k in KIDS.get(b, []) if not k.startswith("+") or k.endswith("Hand")]
        return self.u.chain(pose)

    def reach(self, pose, chain, target, keep_end=True):
        """The limb `chain` (upper, lower, end) bent so that its end's joint is at `target`; the end
        keeps its own heading (a planted foot stays flat) unless keep_end is false (a hand follows)."""
        upper, lower, end = chain
        h, k, a = at(pose, upper), at(pose, lower), at(pose, end)
        l1, l2 = np.linalg.norm(k - h), np.linalg.norm(a - k)
        d = np.asarray(target, np.float64) - h
        dist = min(max(np.linalg.norm(d), abs(l1 - l2) + 1e-4), l1 + l2 - 1e-4)
        axis = d / np.linalg.norm(d)
        side = (k - h) - axis * ((k - h) @ axis)                 # the bend stays on the side it is on ...
        hint = -(pose[man(upper)][:3, :3] @ self.bend[upper])    # ... unless the joint does not bend that way
        hint = hint - axis * (hint @ axis)
        hint /= max(np.linalg.norm(hint), 1e-9)
        if np.linalg.norm(side) < 1e-6:
            side = hint
        else:
            side /= np.linalg.norm(side)
            side = side + (hint - side) * (1.0 - smooth(float(side @ hint) / 0.5))
        side /= np.linalg.norm(side)
        ca = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
        knee = h + axis * l1 * ca + side * l1 * math.sqrt(max(0.0, 1 - ca * ca))
        ankle = h + axis * dist
        r1, r2 = turn_onto(k - h, knee - h), turn_onto(a - k, ankle - knee)
        end_was = pose[man(end)][:3, :3].copy()
        for bone, r in ((upper, r1), (lower, r2)):
            pose[man(bone)][:3, :3] = r @ pose[man(bone)][:3, :3]
            if bone in TWINS:
                pose[man(TWINS[bone])][:3, :3] = r @ pose[man(TWINS[bone])][:3, :3]
        pose[man(end)][:3, :3] = end_was if keep_end else r2 @ end_was
        return self.u.chain(pose)

    def between(self, a, b, w):
        """The gunner of pose a on his way to pose b (weight w), limbs at their lengths."""
        out = [m.copy() for m in a]
        for n in ORDER:
            out[man(n)] = blend(a[man(n)], b[man(n)], w)
        return self.u.chain(out)

    def stepped(self, a, b, t, t0, t1, steps, lift=0.07):
        """From a to b over [t0, t1] with each foot stepping in its own window: steps = {"L": (s0, s1)}."""
        out = self.between(a, b, smooth((t - t0) / (t1 - t0)))
        for side, (s0, s1) in steps.items():
            foot = LEGS[side][2]
            u = smooth((t - s0) / (s1 - s0))
            target = at(a, foot) + (at(b, foot) - at(a, foot)) * u
            target[1] += lift * math.sin(math.pi * u)
            out[man(foot)][:3, :3] = blend(a[man(foot)], b[man(foot)], u)[:3, :3]
            self.reach(out, LEGS[side], target)
        return out


def gun(pose, home, back=0.0, lift_deg=0.0, radius=0.555):
    """The gun `back` behind its place, its trail lifted about the axle, the wheels rolled."""
    axle = home[4][:3, 3]
    shift = np.eye(4)
    shift[2, 3] = -back
    m = shift @ about(rot_x(math.radians(lift_deg)), axle)
    for i in GUN:
        pose[i] = m @ home[i]
    for i in WHEELS:
        pose[i] = shift @ about(rot_x(-back / radius), home[i][:3, 3]) @ home[i]
    return pose


class Moves:
    def __init__(self, unit, read):
        """unit: plasencia_unit.Unit. read(name) -> the bytes of an old clip (uncompressed)."""
        from aoe3game import gr2_anim as ga
        self.u, self.b = unit, Body(unit)
        self.rig = unit.rigs["unit"]
        self.old = {n: ga.Animation.load(read(n)) for n in ("pm_rest", "pm_act", "pm_back", "pm_roll")}
        was = self.pose("pm_rest", 0.0)
        if at(was, "Bip01 Pelvis")[2] > -1.6:
            raise ValueError("pm_rest already has the gunner beside the trail: --src must hold the first clips")
        self.home = was
        self.held = None                                # the fire clip's last pose, once made
        self.rest0 = self.standing(was)

    def pose(self, clip, t):
        a = self.old[clip]
        return [np.array(w) for w in self.rig.pose(a, min(max(t, 0.0), a.duration))]

    # -- rest

    def standing(self, was):
        """The old rest at the new place, his arms hanging at his sides."""
        p = [m.copy() for m in was]
        pel = at(p, "Bip01 Pelvis")
        self.b.move(p, np.array([PLACE[0] - pel[0], 0.0, PLACE[1] - pel[2]]))
        feet = {s: at(p, LEGS[s][2]) for s in LEGS}
        self.b.move(p, np.array([0.0, STAND, 0.0]))
        for side in LEGS:
            self.b.reach(p, LEGS[side], feet[side])
        self.b.turn(p, "Bip01 Spine", rot_x(math.radians(-UPRIGHT))[:3, :3])
        self.b.turn(p, "Bip01 Neck", rot_x(math.radians(UPRIGHT))[:3, :3])
        pel = at(p, "Bip01 Pelvis")
        for side in ("L", "R"):
            upper, _lower, hand = ARMS[side]
            sx = 1.0 if at(p, upper)[0] > pel[0] else -1.0
            target = np.array([at(p, upper)[0] + sx * 0.09, pel[1] - 0.16, pel[2] + 0.06])
            self.b.reach(p, ARMS[side], target, keep_end=False)
        return p

    def rest(self):
        n = int(round(REST_LENGTH * FPS))
        times = np.arange(n + 1) / FPS
        poses = []
        for t in times:
            ph = 2 * math.pi * t / REST_LENGTH
            breath = 0.5 - 0.5 * math.cos(ph)
            p = [m.copy() for m in self.rest0]
            feet = {s: at(p, LEGS[s][2]) for s in LEGS}
            self.b.move(p, np.array([0.0, -0.015 * breath, 0.0]))
            for side in LEGS:
                self.b.reach(p, LEGS[side], feet[side])
            self.b.turn(p, "Bip01 Spine", rot_x(math.radians(-0.4 * BREATH * breath))[:3, :3])      # the back
            self.b.turn(p, "Bip01 Spine1", rot_x(math.radians(-0.6 * BREATH * breath))[:3, :3])     # the chest
            self.b.turn(p, "Bip01 Neck", rot_x(math.radians(0.85 * BREATH * breath))[:3, :3])       # the head stays level
            for side, phase in (("L", 0.6), ("R", 2.1)):
                sway = math.sin(ph + phase) - math.sin(phase)
                self.b.turn(p, ARMS[side][0], rot_x(math.radians(0.8 * BREATH * breath + 1.6 * sway))[:3, :3])
            poses.append(p)
        return times, poses

    # -- fire

    def old_gun(self, clip, t):
        return float(self.pose(clip, t)[4][2, 3])

    def fire(self):
        d = self.old["pm_act"].duration
        n = int(round(d * FPS))
        times = np.linspace(0.0, d, n + 1)
        scan = np.linspace(0.0, d, 400)
        zs = [self.old_gun("pm_act", t) for t in scan]
        peak_t, peak = float(scan[int(np.argmin(zs))]), -float(min(zs))        # the old recoil's end
        k = RECOIL / peak
        going = [t for t, z in zip(scan, zs) if t > peak_t and z > -0.97 * peak]
        peak_t = float(going[0])                       # the old push waited 0.3 s with the gun still: skipped
        t_grab, t_push = 0.95, 1.25

        def pushing(t):
            """The old push at its own time for ours, the gun there, and how far behind the old he is."""
            tp = peak_t + (t - t_push) / (d - t_push) * (d - peak_t)
            g = self.old_gun("pm_act", tp)
            return tp, g * k, g * (k - 1.0)

        # the stance he fires from: the old one at the shot, where he now stands
        fire_old = self.pose("pm_act", SHOT)
        stance = [m.copy() for m in fire_old]
        pel = at(stance, "Bip01 Pelvis")
        self.b.move(stance, np.array([PLACE[0] - 0.03 - pel[0], 0.0, PLACE[1] + 0.02 - pel[2]]))

        def hold(body, g, w=1.0):
            """The hands (weight w) on the wheel's rim, riding it as it rolls: g is the gun's place (< 0)."""
            c = self.home[3][:3, 3] + (0.0, 0.0, g)
            for side, deg in GRIPS.items():
                a = math.radians(deg) - (g + RECOIL) / self.u.wheel_radius
                grip = c + np.array([-0.02, RIM * math.sin(a), RIM * math.cos(a)])
                now = at(body, ARMS[side][2])
                self.b.reach(body, ARMS[side], now + (grip - now) * w, keep_end=False)
            return body

        for side in ARMS:                                               # an elbow of the first clip bent backwards here
            self.b.reach(stance, ARMS[side], at(stance, ARMS[side][2]))
        tp0, _g0, off0 = pushing(t_push)
        grab = self.b.move(self.pose("pm_act", tp0), np.array([0.0, 0.0, off0]))
        hold(grab, -RECOIL)
        foot_off = {"L": off0, "R": off0}
        last_foot = {s: at(self.pose("pm_act", tp0), LEGS[s][2]) for s in LEGS}
        poses = []
        for t in times:
            p = [m.copy() for m in self.home]
            if t <= SHOT:
                g, lift = 0.0, 0.0
                body = self.b.stepped(self.rest0, stance, t, 0.10, 0.48, {"L": (0.10, 0.30), "R": (0.28, 0.48)})
            elif t < t_push:
                u = min(1.0, (t - SHOT) / (t_grab - SHOT))
                g = -RECOIL * (1.0 - (1.0 - u) ** 3)                       # fastest at the start, easing out
                v = min(1.0, (t - SHOT) / 0.34)
                lift = LIFT * math.sin(math.pi * v ** 0.6) if v < 1.0 else 0.0
                if t < t_grab:
                    flinch = self.pose("pm_act", SHOT + (t - SHOT) * 0.5)   # the old start of his reaction, slower
                    body = self.b.move(flinch, at(stance, "Bip01 Pelvis") - at(fire_old, "Bip01 Pelvis"))
                    for side in LEGS:
                        body[man(LEGS[side][2])][:3, :3] = stance[man(LEGS[side][2])][:3, :3]
                        self.b.reach(body, LEGS[side], at(stance, LEGS[side][2]))
                    for side in ARMS:                                   # an elbow of the first clip bent backwards here
                        self.b.reach(body, ARMS[side], at(body, ARMS[side][2]))
                    held = body
                else:
                    body = self.b.stepped(held, grab, t, t_grab, t_push, {"L": (t_grab + 0.02, t_grab + 0.17),
                                                                            "R": (t_grab + 0.13, t_push - 0.01)})
            else:
                tp, g, off = pushing(t)
                lift = 0.0
                src = self.pose("pm_act", tp)
                body = self.b.move([m.copy() for m in src], np.array([0.0, 0.0, off]))
                for side in LEGS:                                           # a foot keeps its ground while it stands
                    foot = at(src, LEGS[side][2])
                    if np.linalg.norm(foot - last_foot[side]) * FPS > 0.25:
                        foot_off[side] = off
                    last_foot[side] = foot
                    self.b.reach(body, LEGS[side], foot + (0.0, 0.0, foot_off[side]))
                hold(body, g)
            for i in range(len(p)):
                if i not in CANNON:
                    p[i] = body[i]
            gun(p, self.home, back=-g, lift_deg=lift, radius=self.u.wheel_radius)
            poses.append(p)
        self.held = [m.copy() for m in poses[-1]]       # the reload starts from here
        return times, poses

    # -- reload

    def reload(self):
        if self.held is None:
            self.fire()
        d = self.old["pm_back"].duration
        times = np.linspace(0.0, d, int(round(d * FPS)) + 1)
        t0 = 2.05
        leaving = self.pose("pm_back", t0)
        poses = []
        for t in times:
            p = self.pose("pm_back", t)
            if t < 0.3:                                                     # his hands leave the rim
                was = self.pose("pm_back", 0.0)
                for side in ARMS:
                    d0 = at(self.held, ARMS[side][2]) - at(was, ARMS[side][2])
                    self.b.reach(p, ARMS[side], at(p, ARMS[side][2]) + d0 * (1.0 - smooth(t / 0.3)), keep_end=False)
            if t > t0:
                body = self.b.stepped(leaving, self.rest0, t, t0, d - 0.02,
                                      {"L": (t0 + 0.03, t0 + 0.32), "R": (t0 + 0.30, d - 0.05)})
                for i in range(len(p)):
                    if i not in CANNON:
                        p[i] = body[i]
            poses.append(p)
        return times, poses

    # -- the march

    def march(self):
        d = self.old["pm_roll"].duration
        times = np.linspace(0.0, d, int(round(d * FPS)) + 1)
        axle = self.pose("pm_roll", 0.0)[4][:3, 3]
        reach = abs(float(at(self.pose("pm_roll", 0.0), ARMS["L"][2])[2] - axle[2]))
        poses = []
        for t in times:
            p = self.pose("pm_roll", t)
            m = about(rot_x(BOB * math.cos(4 * math.pi * t / d) / reach), axle)   # two steps a loop
            hands = {s: (m @ np.append(at(p, ARMS[s][2]), 1.0))[:3] for s in ARMS}
            for i in GUN:
                p[i] = m @ p[i]
            for s in ARMS:
                self.b.reach(p, ARMS[s], hands[s], keep_end=False)
            poses.append(p)
        return times, poses

    # -- the change of mode: it starts and ends where he now rests

    def join(self, times, poses, at_start, span=0.5):
        """A clip of the travel rig that starts (or ends) at the old rest: its first (last) `span`
        seconds blended from (to) the new rest, a step with each foot."""
        out = []
        end = float(times[-1])
        for t, p in zip(times, poses):
            w0, w1 = (0.0, span) if at_start else (end - span, end)
            if w0 <= t <= w1:
                p = [m.copy() for m in p]
                rest = [m.copy() for m in p]
                for n in ORDER:
                    rest[man(n)] = self.rest0[man(n)]
                a, b = (rest, p) if at_start else (p, rest)
                body = self.b.stepped(a, b, t, w0, w1, {"L": (w0 + 0.03, w0 + 0.27), "R": (w0 + 0.24, w1 - 0.02)})
                for n in ORDER:
                    p[man(n)] = body[man(n)]
            out.append(p)
        return out
