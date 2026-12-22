# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia gun's own clips with the gunner at his place beside the trail: rest, fire, reload, the
start, the march and the stop. tools/plasencia_unit.py runs it (`--moves`); no command line of its own.

The first clips kept the gunner behind the trail. JTMaston's notes of 2026-12-21 put him beside the gun,
between the wheel and the trail's end, so that the recoil brings the wheel to his foot. The clips were
then made by moving and blending the old poses, and it showed: hands that missed what they held, feet
that slid, a man who did not notice his own gun going off. They are written now as what he does
(tools/plasencia_figure.py): where his hips, feet and palms are and what he looks at, beat by beat.

- `pm_rest` (two breaths, a loop): he stands with his arms hanging, his weight going from one leg to the
  other, and glances aside once.
- `pm_act` (the shot at the anim file's Attack tag): he braces, jerks the lanyard, ducks from the shot as
  the gun recoils and its trail lifts and falls, takes the wheel's rim and pushes the gun home.
- `pm_back` (starts in the fire clip's last pose): he opens the breech by its handle, takes a charge out
  of the pouch on his belt, rams it with his palm, shuts the breech and steps back to his place.
- `pm_start`, `pm_stop`: round to the trail's end, down with his knees, up with the trail; and back.
- `pm_hurry`: the start in a fight, in two thirds of the time: he bends to the trail instead of squatting.
- `pm_roll`: he pushes the gun by its trail, written stride by stride (`step`): the stock men who push
  something walk on bent knees with the foot hanging, and he looked like an ostrich. His palms are on the
  trail's rails, which rise and fall with his hips on an arc about the axle.
"""
import math

import numpy as np

from plasencia_unit import CANNON, FPS, ORDER, TREE, blend, man, smooth

PLACE = (-0.82, -1.20)          # the pelvis at rest (x, z): beside the trail, between wheel and tow eye
RECOIL = 0.47                   # the wheel's rear edge then stands 0.17 ahead of his right foot
LIFT = 7.0                      # degrees: the trail's end rises 0.2 in the recoil
CARRY = 25.0                    # degrees: the trail held at his hips in the march
BOB = 0.03                      # the trail's end and the hands on it, up and down in the march
BREATH = 6.0                    # degrees the chest turns in a breath (the stock grenadier's: 5.3)
BREATH_LENGTH = 2.667           # the length of his idle
KNEE = 7.0                      # degrees the knee he stands on bends at rest (the stock grenadier's: 0 to 6)
UPRIGHT = 6.0                   # degrees his back straightens at rest
GRIPS = {"L": 140.0, "R": 160.0}        # his palms on the left wheel's rim as he takes it: degrees from straight
RIM = 0.565                             # ahead over the top; they ride the rim as it rolls home
RIM_X = -0.485
RAISED = 20.0                   # degrees the tube points up in the line; in tow it lies as it did
TRUNNION = np.array([0.0, 0.80, -0.12])         # what it turns on, on top of the carriage's cheeks (the gun at rest)
RAIL = (0.150, 0.165, -1.68)    # where the palms take the trail (the gun at rest; the other hand at -x)
PACE = 3.0                      # the unit's speed: what the march's ground goes by at
STRIDES, TURNS = 5, 3           # of his legs and of the wheels in a loop of the march
FIRST = 0.25                    # where in a stride the loop starts: on his right foot, the left one passing it
STANCE = 0.52                   # the share of a stride a foot is on the ground
AHEAD = 0.32                    # how far ahead of his hips the heel lands ...
CLEAR = 0.05                    # ... and how high the foot goes on its way there: low, he has a load
HEEL = 60.0                     # degrees the foot tips as it leaves: he drives from the ball of it ...
BALL = (0.16, 0.11)             # ... which is this far ahead of the ankle, and below it
BEHIND = -2.36                  # his hips behind the axle in the march
TAKE = -1.95                    # ... and as he bends to take the trail or to set it down
HIPS, RISE = 0.95, 0.030        # their height, and up and down with each step
HIPS_TURN = 6.0                 # degrees his hips turn with the legs; his shoulders stay square to the trail
LEAN = (24.0, 20.0)             # degrees forward: his hips, and his back past them
HEAVE, LATE = 2.8, 0.3         # degrees his back goes down at each drive, and how much after the step (rad)
SURGE = 0.022                   # his hips forward and back with it
SWAY, ROLL = 0.035, 2.5         # his weight over the foot he stands on, and his hips' tilt (degrees)
EYES = 0.65                     # the height he looks at, 5 ahead of the axle
SQUARE = -23.0                  # degrees that bring his shoulders square (at rest his right one is behind)
HURRY_LENGTH = 0.55
START_LENGTH, STOP_LENGTH = 0.90, 0.85      # shorter ones sent his hands about at 7 m/s
RELOAD_LENGTH = 6.0 - 55 / 24    # with the shot (2.292 s) the culverin's 6 s from one shot to the next
WORK = 3.35 / (65 / 24)         # of which he works 3.35 (its beats are written for the first clip's 2.708), and waits
DIP = 0.09                      # his hips lower in the reload: the raised tube has its breech 0.19 lower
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

    def reach(self, pose, chain, target, keep_end=True, pole=None):
        """The limb `chain` (upper, lower, end) bent so that its end's joint is at `target`; the end
        keeps its own heading (a planted foot stays flat) unless keep_end is false (a hand follows).
        pole: the way the middle joint is to fall (an elbow: down and a little out); without it the
        joint stays on the side it is on."""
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
        if pole is not None:
            fall = np.asarray(pole) - axis * (np.asarray(pole) @ axis)
            if np.linalg.norm(fall) > 0.15:
                side = fall / np.linalg.norm(fall)
        ca = (l1 * l1 + dist * dist - l2 * l2) / (2 * l1 * dist)
        knee = h + axis * l1 * ca + side * l1 * math.sqrt(max(0.0, 1 - ca * ca))
        ankle = h + axis * dist
        r1, r2 = turn_onto(k - h, knee - h), turn_onto(a - k, ankle - knee)
        if pole is not None:
            # the upper arm rolled about itself so that its own front is on the inside of the elbow
            front = r1 @ pose[man(upper)][:3, :3] @ self.bend[upper]
            along = (knee - h) / np.linalg.norm(knee - h)
            flat, want = front - along * (front @ along), -(side - along * (side @ along))
            if min(np.linalg.norm(flat), np.linalg.norm(want)) > 1e-3:
                flat, want = flat / np.linalg.norm(flat), want / np.linalg.norm(want)
                roll = math.atan2(float(np.cross(flat, want) @ along), float(flat @ want))
                k = np.array([[0, -along[2], along[1]], [along[2], 0, -along[0]], [-along[1], along[0], 0]])
                roll *= 0.6
                r1 = (np.eye(3) + math.sin(roll) * k + (1 - math.cos(roll)) * k @ k) @ r1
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


def bent(pose, side, whole=False):
    """How far a knee of his is bent, in degrees (0: a straight leg). whole: `pose` is {bone name: frame}."""
    h, k, a = (pose[n][:3, 3] if whole else at(pose, n) for n in LEGS[side])
    u, v = k - h, a - k
    return math.degrees(math.acos(np.clip(u @ v / np.linalg.norm(u) / np.linalg.norm(v), -1.0, 1.0)))


def tall(pose, ankles, knee, soft=0.0015):
    """How far the pelvis is to rise for the straighter leg to be bent `knee` degrees, his ankles on
    {side: point}. Both legs count by a soft minimum, so the height has no corner where his weight
    passes from one to the other, and no foot is ever left short of the ground."""
    ups = []
    for side, ankle in ankles.items():
        h, k, a = (at(pose, n) for n in LEGS[side])
        l1, l2 = np.linalg.norm(k - h), np.linalg.norm(a - k)
        reach = l1 * l1 + l2 * l2 + 2 * l1 * l2 * math.cos(math.radians(knee))
        flat = float(np.sum((np.asarray(ankle) - h)[[0, 2]] ** 2))
        ups.append(ankle[1] + math.sqrt(max(reach - flat, 0.0)) - h[1])
    low = min(ups)
    return low - soft * math.log(sum(math.exp((low - u) / soft) for u in ups))


def raised(point_or_frame, degrees=RAISED):
    """A point or a frame of the tube (the gun at rest) with the tube raised on its trunnions."""
    m = about(rot_x(math.radians(-degrees)), TRUNNION)
    a = np.asarray(point_or_frame, np.float64)
    return m @ a if a.ndim == 2 else (m @ np.append(a, 1.0))[:3]


def raise_tube(pose, home, degrees):
    """The tube, its muzzle and its block raised on the gun as it stands in a pose."""
    m = pose[1] @ np.linalg.inv(home[1]) @ about(rot_x(math.radians(-degrees)), TRUNNION) @ home[1] @ np.linalg.inv(pose[1])
    for i in (5, 6):
        pose[i] = m @ pose[i]
    return pose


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
    def __init__(self, unit, read, game):
        """unit: plasencia_unit.Unit. read(name) -> the bytes of one of the unit's first files
        (uncompressed). game: make_gun_camel.Game, for the stock clip of the march."""
        from aoe3game import gr2, gr2_anim as ga
        from plasencia_figure import Figure, palms
        self.u, self.b, self.game = unit, Body(unit), game
        self.rig = unit.rigs["unit"]
        self.props = ga.Rig.of(gr2.load(read("p500_props")).root())
        self.old = {n: ga.Animation.load(read(n)) for n in ("pm_rest", "pm_act", "pm_back")}
        was = self.pose("pm_rest", 0.0)
        if at(was, "Bip01 Pelvis")[2] > -1.6:
            raise ValueError("pm_rest already has the gunner beside the trail: --src must hold the first clips")
        self.level = [m.copy() for m in was]            # the gun as it is in tow
        for i in (5, 6):
            was[i] = raised(was[i])
        self.home = was
        model = read("p500_unit")
        stands = self.standing(was)
        self.fig = Figure(self.b, stands, palms(model, self.rig.names))
        self.rest0 = self.whole(self.fig.pose())
        from plasencia_cord import Cord
        self.cord = Cord(self.home[1], self.fig.palm["L"], man(ARMS["L"][2]))
        self._pouch = self._point(model, "soldier14", "Bip01 Pelvis")
        self._grip = self._point(model, "breech_grip", None)
        self.held = None                                # the fire clip's last figure, once made

    def pose(self, clip, t, rig=None):
        a = self.old[clip]
        return [np.array(w) for w in (rig or self.rig).pose(a, min(max(t, 0.0), a.duration))]

    def _point(self, model, mesh, bone):
        """The middle of a mesh of the model, in the space of a bone of his (or of the breech)."""
        from aoe3game import gr2, gr2_parts
        index = 6 if bone is None else man(bone)
        name = self.rig.names[index]
        bind = next(np.linalg.inv(np.asarray(b.get("InverseWorldTransform"), np.float64).reshape(4, 4).T)
                    for b in gr2.load(model).root().get("Models")[0].get("Skeleton").get("Bones") if b.get("Name") == name)
        p = np.asarray(next(q for q in gr2_parts.mesh_parts(model) if q["name"] == mesh)["positions"])
        return (np.linalg.inv(bind) @ np.append((p.min(0) + p.max(0)) / 2, 1.0))[:3]

    def whole(self, body, back=0.0, lift=0.0):
        """The rig's pose with this gunner and the gun `back` behind its place, its trail lifted."""
        p = [m.copy() for m in self.home]
        for i in range(len(p)):
            if i not in CANNON:
                p[i] = body[i]
        return gun(p, self.home, back=back, lift_deg=lift, radius=self.u.wheel_radius)

    def settled(self, poses, marks):
        """The arms of a clip evened over time (`calm`), then each palm put back on what it holds:
        marks[k] = {side: point} for frame k (only the hands that hold something)."""
        from plasencia_figure import SLEEVES, calm
        calm(self.b, poses, SLEEVES)
        for p, m in zip(poses, marks):
            for side, point in m.items():
                self.fig.put_palm(p, side, point, turns=4)
        return poses

    @staticmethod
    def times(length):
        return np.linspace(0.0, length, int(round(length * FPS)) + 1)

    # -- rest

    def standing(self, was):
        """The first rest at the new place: upright, his arms hanging at his sides."""
        p = [m.copy() for m in was]
        pel = at(p, "Bip01 Pelvis")
        self.b.move(p, np.array([PLACE[0] - pel[0], 0.0, PLACE[1] - pel[2]]))
        feet = {s: at(p, LEGS[s][2]) for s in LEGS}
        self.b.move(p, np.array([0.0, tall(p, feet, KNEE), 0.0]))
        for side in LEGS:
            self.b.reach(p, LEGS[side], feet[side])
        self.b.turn(p, "Bip01 Spine", rot_x(math.radians(-UPRIGHT))[:3, :3])
        self.b.turn(p, "Bip01 Neck", rot_x(math.radians(UPRIGHT))[:3, :3])
        pel = at(p, "Bip01 Pelvis")
        for side in ("L", "R"):
            upper, _lower, _hand = ARMS[side]
            sx = 1.0 if at(p, upper)[0] > pel[0] else -1.0
            target = np.array([at(p, upper)[0] + sx * 0.09, pel[1] - 0.16, pel[2] + 0.06])
            self.b.reach(p, ARMS[side], target, keep_end=False)
        return p

    def rest(self):
        from plasencia_figure import Track
        length = 2 * BREATH_LENGTH
        times = self.times(length)
        hips = self.fig.hips
        feet = {s: at(self.fig.rest, LEGS[s][2]) for s in LEGS}
        sway = Track((0, 0.0), (0.9, 0.028), (2.1, 0.030), (3.4, -0.026), (4.5, -0.024), (length, 0.0))
        aside = Track((0, 0.0), (1.5, 0.0), (2.0, 1.0), (2.9, 1.0), (3.5, 0.0), (length, 0.0))
        poses = []
        for t in times:
            breath = 0.5 - 0.5 * math.cos(2 * math.pi * t / BREATH_LENGTH)
            x = sway(t)
            head = hips + (0.0, 0.70, 0.0)
            ahead = head + (0.0, -0.10, 4.0)
            how = dict(roll=-55.0 * x, bend=-BREATH * breath, twist=4.0 * aside(t), shrug=2.0 * breath,
                       look=ahead + np.array([-1.35, 0.0, 0.0]) * aside(t), look_weight=min(1.0, aside(t)))
            at_ = hips + (x, 0.0, 0.0)
            # as tall as the leg he stands on lets him be: the other knee gives, his feet stay flat
            at_ = at_ + (0.0, tall(self.fig.pose(hips=at_, **how), feet, KNEE + 3.0 * breath), 0.0)
            body = self.fig.pose(hips=at_, **how)
            ph = 2 * math.pi * t / length
            for side, late in (("L", 0.5), ("R", 1.9)):
                swing = math.sin(2 * ph + late) - math.sin(late)
                self.b.turn(body, ARMS[side][0], rot_x(math.radians(0.8 * BREATH * breath + 1.4 * swing))[:3, :3])
            poses.append(self.whole(body))
        return times, poses

    # -- fire

    def rim(self, side, back):
        """Where a palm rides the left wheel's rim when the gun is `back` behind its place."""
        a = math.radians(GRIPS[side]) - (RECOIL - back) / self.u.wheel_radius
        c = self.home[3][:3, 3]
        return np.array([RIM_X, c[1] + RIM * math.sin(a), -back + RIM * math.cos(a)])

    def fire(self):
        from plasencia_figure import Steps, Track
        length = self.old["pm_act"].duration
        times = self.times(length)
        hx, hy, hz = self.fig.hips
        right, left = self.fig.stand["L"], self.fig.stand["R"]
        hips = Track((0, (hx, hy, hz)), (0.32, (hx - 0.01, hy - 0.055, hz - 0.09)), (0.50, (hx - 0.01, hy - 0.06, hz - 0.10)),
                     (0.60, (hx - 0.02, hy - 0.075, hz - 0.13)), (0.72, (hx - 0.05, hy - 0.12, hz - 0.15)),
                     (0.92, (hx + 0.01, hy - 0.10, hz - 0.09)), (1.15, (hx + 0.06, hy - 0.17, hz - 0.02)),
                     (1.45, (hx + 0.06, hy - 0.19, hz + 0.09)), (1.80, (hx + 0.05, hy - 0.15, hz + 0.27)),
                     (2.05, (hx + 0.06, hy - 0.11, hz + 0.35)), (length, (hx + 0.08, hy - 0.09, hz + 0.35)))
        turn = Track((0, 0.0), (0.35, 14.0), (0.55, 12.0), (0.72, 2.0), (0.95, 12.0), (1.2, 20.0), (1.9, 18.0), (length, 26.0))
        tilt = Track((0, 0.0), (0.4, 3.0), (0.58, -2.0), (0.74, 5.0), (1.15, 14.0), (1.5, 20.0), (1.95, 13.0), (length, 9.0))
        bend = Track((0, 0.0), (0.4, 6.0), (0.56, -3.0), (0.72, 17.0), (0.92, 12.0), (1.15, 24.0), (1.5, 24.0), (2.0, 20.0), (length, 17.0))
        twist = Track((0, 0.0), (0.40, 10.0), (0.57, -10.0), (0.74, -14.0), (1.0, 4.0), (1.2, 8.0), (length, 8.0))
        shrug = Track((0, 0.0), (0.55, 0.0), (0.68, 13.0), (0.85, 5.0), (1.1, 0.0), (length, 0.0))
        muzzle, wheel = np.array([0.0, 0.85, 0.9]), np.array([RIM_X, 0.75, -1.0])
        look = Track((0, (hx, hy + 0.6, 3.0)), (0.22, muzzle), (0.57, muzzle), (0.70, (-0.9, 0.35, -0.2)), (0.95, wheel),
                     (1.35, wheel + (0, 0.1, 0.1)), (1.9, (RIM_X, 1.0, 0.0)), (length, (RIM_X + 0.1, 1.0, 0.0)))
        looks = Track((0, 0.0), (0.18, 1.0), (length, 1.0))
        feet = {"R": Steps(left, (0.08, 0.32, (left[0] - 0.05, left[1] - 0.22, -4.0)), (1.28, 1.54, (-0.88, -0.93, 4.0)),
                           (1.86, 2.10, (-0.80, -0.75, 14.0), 0.06)),
                "L": Steps(right, (1.57, 1.83, (-0.61, -1.01, 24.0)))}
        # the gun: thrown back, fastest at once, easing out; its trail up about the axle and down
        gone = Track((1.17, RECOIL), (1.30, RECOIL * 0.965), (1.60, RECOIL * 0.56), (1.85, RECOIL * 0.17), (2.06, 0.0), (length, 0.0))

        def back(t):
            if t <= SHOT:
                return 0.0
            if t < 0.95:
                return RECOIL * (1.0 - (1.0 - (t - SHOT) / (0.95 - SHOT)) ** 3)
            return gone(t)

        def lift(t):
            v = (t - SHOT) / 0.34
            return LIFT * math.sin(math.pi * v ** 0.6) if 0.0 < v < 1.0 else 0.0
        cord = Track((0, (-0.62, 0.95, -1.05)), (0.28, (-0.42, 1.02, -0.98)), (0.42, (-0.42, 1.03, -0.97)),
                     (SHOT, (-0.69, 1.11, -1.44)), (0.72, (-0.68, 1.04, -1.40)), (0.90, (-0.58, 0.98, -1.16)))
        thigh = Track((0, (-1.03, 0.86, -1.13)), (0.35, (-1.06, 0.86, -1.10)), (0.62, (-1.07, 0.88, -1.08)), (0.84, (-0.98, 1.00, -0.98)),
                      (0.98, (-0.84, 0.96, -1.00)))
        arm = {"L": Track((0, 0.0), (0.28, 1.0), (length, 1.0)), "R": Track((0, 0.0), (0.45, 0.4), (0.84, 1.0), (length, 1.0))}
        take = {"L": (0.90, 1.12), "R": (0.94, 1.17)}
        poses, marks = [], []
        for t in times:
            g = back(t)
            hands = {}
            for side, path in (("L", cord), ("R", thigh)):
                t0, t1 = take[side]
                w = smooth((t - t0) / (t1 - t0))
                free = path(t)
                over = np.array([0.0, 0.07, -0.03]) * math.sin(math.pi * w)        # onto the rim from above
                hands[side] = (free + (self.rim(side, g) - free) * w + over, arm[side](t))
            state = dict(hips=hips(t), turn=turn(t), tilt=tilt(t), bend=bend(t), twist=twist(t), shrug=shrug(t), look=look(t),
                         look_weight=looks(t), feet={s: f(t) for s, f in feet.items()}, hands=hands)
            body = self.fig.pose(**state)
            marks.append({s: self.rim(s, g) for s in take if t >= take[s][1]})
            if 0.36 <= t <= SHOT + 0.06:
                marks[-1]["L"] = hands["L"][0]                               # the jerk goes all the way
            poses.append(self.whole(body, back=g, lift=lift(t)))
        self.held = state
        return times, self.settled(poses, marks)

    # -- reload

    def handle(self):
        """The point of the breech's handle his palm takes, in the block's frame."""
        shut = self.breech(0.0)
        return np.linalg.inv(shut) @ (shut @ np.append(self._grip, 1.0) + (-0.02, 0.05, -0.02, 0.0))

    def breech(self, opened):
        """The breech block's frame, from shut (0) to open (1): the way it swung in the first clip."""
        return raised(self.pose("pm_back", 0.45 + 0.42 * opened)[6])

    def reload(self):
        from plasencia_figure import Steps, Track
        if self.held is None:
            self.fire()
        h = self.held
        length = self.old["pm_back"].duration
        times = self.times(RELOAD_LENGTH)
        end = self.fig.hips
        work = np.array([-0.54, end[1] - 0.10 - DIP, -0.97])
        hips = Track((0, h["hips"]), (0.36, work + (-0.02, 0.0, 0.0)), (0.60, work + (0.01, -0.02, 0.03)), (0.76, work + (0.03, -0.05, 0.06)), (1.10, work + (-0.03, 0.015, -0.02)),
                     (1.42, work + (0.04, -0.02, 0.02)), (1.62, work + (0.02, -0.01, 0.0)), (1.90, work + (0.02, 0.0, 0.0)),
                     (2.05, work + (-0.02, 0.01, -0.01)), (2.55, end + (0.0, -0.015, 0.0)), (length, end))
        turn = Track((0, h["turn"]), (0.42, 50.0), (1.95, 50.0), (2.58, 0.0), (length, 0.0))
        tilt = Track((0, h["tilt"]), (0.4, 9.0), (1.0, 5.0), (1.45, 11.0), (1.9, 9.0), (2.5, 0.0), (length, 0.0))
        bend = Track((0, h["bend"]), (0.40, 30.0), (0.76, 36.0), (1.02, 16.0), (1.40, 34.0), (1.60, 30.0), (1.88, 33.0), (2.1, 17.0), (2.62, 0.0), (length, 0.0))
        twist = Track((0, h["twist"]), (0.40, 0.0), (0.75, -4.0), (1.0, -8.0), (1.42, 12.0), (1.62, 6.0), (1.88, -10.0), (2.1, -4.0), (2.6, 0.0), (length, 0.0))
        shrug = Track((0, 0.0), (1.70, 0.0), (1.86, 5.0), (2.05, 0.0), (length, 0.0))
        lb, rb = h["feet"]["L"][0], h["feet"]["R"][0]
        sl, sr = self.fig.stand["L"], self.fig.stand["R"]
        feet = {"L": Steps(lb, (0.05, 0.25, (-0.47, -1.13, 54.0), 0.06), (2.30, 2.54, sl, 0.06)),
                "R": Steps(rb, (0.28, 0.47, (-0.66, -0.87, 42.0), 0.05), (2.02, 2.28, sr, 0.08))}
        opened = Track((0, 0.0), (0.44, 0.0), (0.72, 1.0), (1.64, 1.0), (1.88, 0.0), (length, 0.0))
        mouth = raised((0.0, 0.806, -0.66))
        bore = raised((0.0, 0.806, 0.34)) - mouth        # the way in

        def grip(t):
            return (self.breech(opened(t)) @ self.handle())[:3]

        def body_at(t, hands=None):
            return self.fig.pose(hips=hips(t), turn=turn(t), tilt=tilt(t), bend=bend(t), twist=twist(t), shrug=shrug(t), look=look(t),
                                 look_weight=looks(t), feet={s: f(t) for s, f in feet.items()}, hands=hands)
        ahead = np.array([end[0], end[1] + 0.6, 3.0])
        looks = Track((0, 1.0), (2.20, 1.0), (2.66, 0.0), (length, 0.0))
        look = Track((0, h["look"]), (0.25, mouth), (0.74, mouth), (0.92, (-0.30, 0.95, -0.80)), (1.08, (-0.28, 0.95, -0.82)),
                     (1.25, mouth), (1.95, mouth), (2.35, ahead), (length, ahead))
        pouch = (body_at(1.0)[man("Bip01 Pelvis")] @ np.append(self._pouch, 1.0))[:3]
        rim = {s: self.rim(s, 0.0) for s in GRIPS}
        tube = raised((-0.13, 0.93, -0.50))                                    # his left palm steadies on it
        side = mouth + (-0.10, 0.05, -0.20)
        left = Track((0, rim["R"]), (0.10, rim["R"] + (0.0, 0.01, -0.01)), (0.25, (-0.40, 1.13, -0.42)), (0.42, tube), (0.60, tube), (0.80, (-0.33, 0.86, -0.70)),
                     (1.00, pouch), (1.05, pouch),
                     (1.24, side), (1.38, mouth - 0.05 * bore), (1.52, mouth + 0.015 * bore), (1.70, side + (-0.05, 0.05, 0.04)),
                     (2.0, (-0.42, 0.98, -0.82)))
        free = Track((0.76, grip(0.76)), (1.0, (-0.22, 0.86, -1.02)), (1.45, (-0.24, 0.86, -1.03)), (1.64, grip(1.64)))
        first = Track((0, rim["L"]), (0.08, rim["L"] + (0.0, 0.01, -0.02)), (0.22, (-0.38, 1.14, -0.44)), (0.33, (-0.24, 0.90, -0.76)), (0.44, grip(0.44)))
        last = Track((1.90, grip(1.90)), (2.12, (-0.48, 0.98, -1.08)))
        holds = {"L": Track((0, 1.0), (2.02, 1.0), (2.34, 0.0), (length, 0.0)), "R": Track((0, 1.0), (1.86, 1.0), (2.22, 0.0), (length, 0.0))}
        inside = mouth + 0.20 * bore
        carried = Track((1.01, 0.0), (1.06, 1.0), (1.50, 1.0))
        poses, marks, self.charge = [], [], []
        base = self.pose("pm_back", 0.0, self.props)
        for t in np.minimum(times / WORK, length):
            if t < 0.44:
                r = first(t)
            elif t < 0.76 or 1.64 <= t < 1.90:
                r = grip(t)
            else:
                r = free(t) if t < 1.64 else last(t)
            body = body_at(t, {"L": (r, holds["L"](t)), "R": (left(t), holds["R"](t))})
            p = self.whole(body)
            p[6] = self.breech(opened(t))
            # the charge: in the pouch until his hand is there, then under his palm, then in the breech
            sack = (body[man("Bip01 Pelvis")] @ np.append(self._pouch, 1.0))[:3]
            palm = self.fig.hand(body, "R")
            if t <= 1.01:
                here = sack
            elif t < 1.38:
                w = carried(t)
                here = sack * (1 - w) + (palm + (0.02, -0.01, 0.05)) * w
            else:
                here = Track((1.38, palm + (0.02, -0.01, 0.05)), (1.39, palm + (0.02, -0.01, 0.05)))(t) if t < 1.52 else inside
                if t < 1.52:
                    w = smooth((t - 1.38) / 0.14)
                    here = here * (1 - w) + inside * w
            whole = [m.copy() for m in base]
            for i, name in enumerate(self.rig.names):
                if name in self.props.names:                                   # (the lanyard is not in it)
                    whole[self.props.names.index(name)] = p[i]
            whole[self.props.names.index("pm_prop")][:3, 3] = here
            self.charge.append(here)
            poses.append(whole)
            held = {"L": r} if 0.44 <= t < 0.76 or 1.64 <= t < 1.90 else {}
            if t <= 0.08 or 0.42 <= t <= 0.60 or 1.38 <= t <= 1.54:
                held["R"] = left(t)
            if t <= 0.08:
                held["L"] = r
            marks.append(held)
        return times, self.settled(poses, marks)

    # -- the march

    def rails(self, carried):
        """Where the palms are on the trail, the gun's body in this frame (4 x 4)."""
        inv = np.linalg.inv(self.home[1])
        return {s: (carried @ inv @ np.append((x, RAIL[1], RAIL[2]), 1.0))[:3] for s, x in (("L", RAIL[0]), ("R", -RAIL[0]))}

    def step(self, phase):
        """One foot of the march at a phase of its stride (0: its heel lands): its ankle ahead of the hips and
        above its place at rest, and its pitch in degrees (the toe down is positive)."""
        pace = self.pace * self.stride

        def planted(x):
            """On the ground, which goes back under him: the toe comes down, then the heel rises about the ball."""
            w = x / STANCE
            pitch = -12.0 * (1.0 - smooth(w / 0.16)) + HEEL * smooth((w - 0.5) / 0.56) ** 1.5
            a, b = math.radians(max(pitch, 0.0)), math.radians(max(-pitch, 0.0))
            ahead, high = BALL
            return np.array([AHEAD - pace * x + ahead * (1 - math.cos(a)) + high * math.sin(a),
                             ahead * math.sin(a) + high * (math.cos(a) - 1) + 0.07 * math.sin(b), pitch])
        if phase <= STANCE:
            return planted(phase)
        # in the air: from one to the other, leaving and arriving as fast as the ground goes, low over it
        e, air = 1e-3, 1.0 - STANCE
        w = (phase - STANCE) / air
        a, b = planted(STANCE), planted(0.0)
        da, db = (a - planted(STANCE - e)) / e * air, (planted(e) - b) / e * air
        da, db = da * (1.0, 0.35, 0.5), db * (1.0, 0.0, 0.0)
        out = (2 * w ** 3 - 3 * w ** 2 + 1) * a + (w ** 3 - 2 * w ** 2 + w) * da + (3 * w ** 2 - 2 * w ** 3) * b + (w ** 3 - w ** 2) * db
        out[1] = max(0.0, out[1]) + CLEAR * math.sin(math.pi * w) ** 1.2
        return out

    def march(self):
        """He pushes the gun by its trail: his back leans and keeps still, the leg behind drives him from the
        ball of its foot, the other goes ahead low over the ground."""
        from plasencia_figure import SLEEVES, calm, yaw
        round_ = TURNS * 2 * math.pi * self.u.wheel_radius
        length = round(round_ / PACE * FPS) / FPS
        self.pace, self.stride = round_ / length, length / STRIDES
        times = self.times(length)
        square = [m.copy() for m in self.fig.rest]           # before his back bends, or one shoulder rides up
        self.b.turn(square, "Bip01 Spine", yaw(SQUARE))
        poses, self.gaps = [], []
        for t in times:
            phase = (FIRST + (0.0 if t == times[-1] else t / self.stride)) % 1.0     # his right foot ("L") lands at 0
            q = 2 * math.pi * phase
            sunk = math.cos(2 * (q - 0.38))                                  # 1 just after a foot lands: his lowest
            turn = -HIPS_TURN * math.cos(q)                                  # the hip of the leg ahead goes with it
            drive = math.cos(2 * (q - 0.13 - LATE))                        # 1 as the leg behind drives
            lift = CARRY - math.degrees(0.6 * BOB * sunk / abs(RAIL[2]))
            frame = [m.copy() for m in self.home]
            gun(frame, self.home, back=0.0, lift_deg=lift)
            feet = {}
            for s, side, late in (("L", 1.0, 0.0), ("R", -1.0, 0.5)):
                z, up, pitch = self.step((phase + late) % 1.0)
                heel = 0.17 * math.sin(math.radians(max(pitch, 0.0)))        # Figure adds it
                feet[s] = ((-0.04 + side * 0.115, BEHIND + z, 4.0 * side), up - heel, pitch)
            body = self.fig._pose(hips=(-0.04 + SWAY * math.sin(q), HIPS - RISE * sunk, BEHIND + SURGE * math.sin(2 * (q - LATE))),
                                  turn=turn, tilt=LEAN[0] + 0.5 * HEAVE * drive, bend=LEAN[1] + HEAVE * drive, roll=-ROLL * math.sin(q),
                                  twist=-1.15 * turn, base=square, look=(0.0, EYES, 5.0), look_weight=0.85, feet=feet,
                                  hands={s: (point, 1.0) for s, point in self.rails(frame[1]).items()})
            p = self.whole(body, lift=lift)
            for i in WHEELS:
                p[i] = about(rot_x(2 * math.pi * TURNS * t / length), self.home[i][:3, 3]) @ self.home[i]
            poses.append(p)
        calm(self.b, poses, SLEEVES, passes=3, loop=True)
        for p in poses:
            for s, point in self.rails(p[1]).items():
                self.gaps.append(self.fig.put_palm(p, s, point, turns=4))
        return times, poses

    # -- into the march and out of it

    def _marching(self):
        if not hasattr(self, "_march0"):
            self._march0 = self.march()[1][0]
        return self._march0

    def start(self):
        """From his place to the first pose of the march: round to the trail's end, down, and up with it."""
        from plasencia_figure import Steps, Track
        to = self._marching()
        length = START_LENGTH
        times = self.times(length)
        a, b = self.fig.hips, at(to, "Bip01 Pelvis")
        foot = {s: at(to, LEGS[s][2]) for s in LEGS}
        hips = Track((0, a), (0.20, (a[0] + 0.15, a[1] - 0.06, a[2] - 0.20)), (0.38, (b[0] - 0.20, a[1] - 0.20, TAKE + 0.02)),
                     (0.52, (b[0] - 0.05, a[1] - 0.34, TAKE)), (0.70, (b[0] - 0.02, b[1] - 0.12, TAKE - 0.06)), (length, b))
        turn = Track((0, 0.0), (0.22, 24.0), (0.44, 12.0), (0.60, 0.0), (length, 0.0))
        tilt = Track((0, 0.0), (0.24, 10.0), (0.50, 32.0), (0.70, 18.0), (length, 8.0))
        bend = Track((0, 0.0), (0.22, 10.0), (0.50, 36.0), (0.70, 24.0), (length, 12.0))
        feet = {"L": Steps(self.fig.stand["L"], (0.02, 0.26, (-0.24, -1.98, 20.0), 0.10), (0.50, 0.80, (foot["L"][0], foot["L"][2], 0.0), 0.08)),
                "R": Steps(self.fig.stand["R"], (0.25, 0.50, (foot["R"][0] - 0.08, foot["R"][2], 6.0), 0.10))}
        rise = Track((0, 0.0), (0.54, 0.0), (length, self._lift_of(to)))
        eye = Track((0, (0.0, 0.6, -1.0)), (0.46, (0.0, 0.2, -1.5)), (length, (0.0, 0.9, 1.2)))
        looks = Track((0, 0.0), (0.34, 0.85), (0.46, 1.0), (length, 1.0))
        go = {"L": 0.50, "R": 0.54}
        return self._take_up(to, times, hips, turn, tilt, bend, feet, rise, eye, looks, go, 0.56)

    def hurry(self):
        """`start` in a fight: two quick steps, his back bent to the trail, up with it at once."""
        from plasencia_figure import Steps, Track
        to = self._marching()
        length = HURRY_LENGTH
        a, b = self.fig.hips, at(to, "Bip01 Pelvis")
        foot = {s: at(to, LEGS[s][2]) for s in LEGS}
        hips = Track((0, a), (0.12, (a[0] + 0.18, a[1] - 0.08, a[2] - 0.24)), (0.23, (b[0] - 0.15, a[1] - 0.20, TAKE + 0.02)),
                     (0.31, (b[0] - 0.05, a[1] - 0.26, TAKE)), (0.43, (b[0] - 0.02, b[1] - 0.09, TAKE - 0.06)), (length, b))
        turn = Track((0, 0.0), (0.15, 18.0), (0.27, 9.0), (0.37, 0.0), (length, 0.0))
        tilt = Track((0, 0.0), (0.14, 14.0), (0.31, 34.0), (0.43, 18.0), (length, 8.0))
        bend = Track((0, 0.0), (0.14, 16.0), (0.31, 44.0), (0.43, 26.0), (length, 12.0))
        feet = {"L": Steps(self.fig.stand["L"], (0.0, 0.16, (-0.24, -1.98, 20.0), 0.09), (0.31, 0.50, (foot["L"][0], foot["L"][2], 0.0), 0.07)),
                "R": Steps(self.fig.stand["R"], (0.15, 0.31, (foot["R"][0] - 0.08, foot["R"][2], 6.0), 0.09))}
        rise = Track((0, 0.0), (0.33, 0.0), (length, self._lift_of(to)))
        eye = Track((0, (0.0, 0.6, -1.0)), (0.28, (0.0, 0.2, -1.5)), (length, (0.0, 0.9, 1.2)))
        looks = Track((0, 0.0), (0.14, 0.2), (0.34, 1.0), (length, 1.0))
        return self._take_up(to, self.times(length), hips, turn, tilt, bend, feet, rise, eye, looks, {"L": 0.30, "R": 0.32}, 0.35)

    def _take_up(self, to, times, hips, turn, tilt, bend, feet, rise, eye, looks, go, seam):
        """The poses of a start: his hands on the rails from `go`, the march's own pose from `seam` on."""
        length = float(times[-1])
        foot = {s: at(to, LEGS[s][2]) for s in LEGS}
        hang = {s: self.fig.hand(self.rest0, s) for s in ("L", "R")}
        low = self.rails(self.home[1])
        poses, marks = [], []
        for t in times:
            frame = [m.copy() for m in self.home]
            gun(frame, self.home, back=0.0, lift_deg=rise(t))
            rails = self.rails(frame[1])
            body = self.fig.pose(hips=hips(t), turn=turn(t), tilt=tilt(t), bend=bend(t), look=eye(t), look_weight=looks(t),
                                 feet={s: f(t) for s, f in feet.items()}, hands={s: (rails[s] if t >= go[s] else hang[s] + (low[s] - hang[s]) * smooth(t / go[s]), smooth(t / 0.12)) for s in rails})
            w = smooth((t - seam) / (length - seam))
            if w > 0:
                feet_at = {s: at(body, LEGS[s][2]) * (1 - w) + foot[s] * w for s in LEGS}
                body = self.b.between(body, to, w)
                body[man("Hat")] = body[man("Bip01 Head")] @ np.linalg.inv(to[man("Bip01 Head")]) @ to[man("Hat")]
                for s in LEGS:
                    self.b.reach(body, LEGS[s], feet_at[s])
                if 0 < w < 1:
                    self.fig.follow(body, rails, feet_at)
            p = self.whole(body, lift=rise(t))
            if t == times[-1]:
                p = [m.copy() for m in to]
            poses.append(p)
            marks.append({s: rails[s] for s in rails if t >= go[s]})
        return times, self.settled(poses, marks)

    def _lift_of(self, pose):
        """The trail's lift in a pose, degrees."""
        r = pose[1][:3, :3] @ self.home[1][:3, :3].T
        return math.degrees(math.atan2(r[2, 1], r[1, 1])) * (1 if r[2, 1] > 0 else -1) if abs(r[2, 1]) < 1e-9 else \
            math.degrees(math.atan2(r[2, 1], r[1, 1]))

    def stop(self):
        """From the march to his place: the trail set down, let go, and two steps back beside the wheel."""
        from plasencia_figure import Steps, Track
        frm = self._marching()
        length = STOP_LENGTH
        times = self.times(length)
        a, b = at(frm, "Bip01 Pelvis"), self.fig.hips
        foot = {s: at(frm, LEGS[s][2]) for s in LEGS}
        hips = Track((0, a), (0.20, (a[0], a[1] - 0.16, TAKE - 0.02)), (0.34, (a[0] - 0.03, b[1] - 0.28, TAKE + 0.02)),
                     (0.52, (a[0] - 0.27, b[1] - 0.15, TAKE + 0.16)), (0.72, (b[0] + 0.05, b[1] - 0.03, b[2] - 0.09)), (length, b))
        turn = Track((0, 0.0), (0.34, -8.0), (0.54, -14.0), (0.78, 0.0), (length, 0.0))
        tilt = Track((0, 8.0), (0.34, 32.0), (0.56, 10.0), (0.78, 0.0), (length, 0.0))
        bend = Track((0, 12.0), (0.34, 36.0), (0.56, 14.0), (0.78, 0.0), (length, 0.0))
        # both feet out from under the trail before it is down, then back beside the wheel
        feet = {"R": Steps((foot["R"][0], foot["R"][2], 0.0), (0.17, 0.33, (-0.34, -2.04, 0.0), 0.07), (0.37, 0.61, self.fig.stand["R"], 0.12)),
                "L": Steps((foot["L"][0], foot["L"][2], 0.0), (0.02, 0.17, (foot["L"][0] - 0.02, -2.00, 0.0), 0.07),
                           (0.59, 0.82, self.fig.stand["L"], 0.12))}
        rise = Track((0, self._lift_of(frm)), (0.33, 0.0), (length, 0.0))
        eye = Track((0, (0.0, 0.9, 1.2)), (0.34, (0.0, 0.15, -1.6)), (0.48, (-0.3, 0.5, -1.0)), (0.66, (b[0], 1.5, 3.0)), (length, (b[0], 1.6, 4.0)))
        looks = Track((0, 1.0), (0.54, 1.0), (0.80, 0.0), (length, 0.0))
        hang = {s: self.fig.hand(self.rest0, s) for s in ("L", "R")}
        low = self.rails(self.home[1])
        off = {"L": 0.36, "R": 0.33}
        poses, marks = [], []
        for t in times:
            frame = [m.copy() for m in self.home]
            gun(frame, self.home, back=0.0, lift_deg=rise(t))
            rails = self.rails(frame[1])
            body = self.fig.pose(hips=hips(t), turn=turn(t), tilt=tilt(t), bend=bend(t), look=eye(t), look_weight=looks(t),
                                 feet={s: f(t) for s, f in feet.items()}, hands={s: (rails[s] if t <= off[s] else low[s] + (hang[s] - low[s]) * smooth((t - off[s]) / (length - 0.03 - off[s])),
                                            1.0 - smooth((t - length + 0.14) / 0.14)) for s in rails})
            w = 1.0 - smooth(t / 0.20)
            if w > 0:
                feet_at = {s: at(body, LEGS[s][2]) * (1 - w) + foot[s] * w for s in LEGS}
                body = self.b.between(body, frm, w)
                body[man("Hat")] = body[man("Bip01 Head")] @ np.linalg.inv(frm[man("Bip01 Head")]) @ frm[man("Hat")]
                for s in LEGS:
                    self.b.reach(body, LEGS[s], feet_at[s])
                if 0 < w < 1:
                    self.fig.follow(body, rails, feet_at)
            p = self.whole(body, lift=rise(t))
            if t == 0:
                p = [m.copy() for m in frm]
            poses.append(p)
            marks.append({s: rails[s] for s in rails if t <= off[s]})
        return times, self.settled(poses, marks)

    def grips(self):
        """What each palm holds and when, for check_anim's job (docs/animation-rules.md, `grips`)."""
        from aoe3game import anim_check as ac
        axes, unit = self.rig.basis.to(ac.METRES)       # the checker's space: a bone's own axes turn with it

        def there(offset):
            return (unit * (axes @ np.asarray(offset, np.float64))).tolist()
        thrown = self.whole(self.rest0, back=RECOIL)
        out = []

        def held(clip, what, side, bone, frame, point, *when):
            names = self.rig.names
            out.append({"name": f"{'right' if side == 'L' else 'left'} palm on the {what}", "clips": [clip],
                        "hand": {"bone": f"unit:{names[man(ARMS[side][2])]}", "offset": there(self.fig.palm[side])},
                        "grip": {"bone": f"unit:{names[bone]}", "offset": there((np.linalg.inv(frame) @ np.append(point, 1.0))[:3])},
                        "frames": [list(w) for w in when]})
        rail = self.rails(self.home[1])
        for side in ("L", "R"):
            held("pm_act", "wheel's rim", side, 3, thrown[3], self.rim(side, RECOIL), (1.20, 2.29))
            held("pm_roll", "trail", side, 1, self.home[1], rail[side], (0.0, 9.0))
            held("pm_start", "trail", side, 1, self.home[1], rail[side], (0.56, START_LENGTH))
            held("pm_hurry", "trail", side, 1, self.home[1], rail[side], (0.34, HURRY_LENGTH))
            held("pm_stop", "trail", side, 1, self.home[1], rail[side], (0.0, 0.32))
        held("pm_back", "breech's handle", "L", 6, np.eye(4), self.handle()[:3], (0.47 * WORK, 0.74 * WORK), (1.67 * WORK, 1.87 * WORK))
        return out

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
