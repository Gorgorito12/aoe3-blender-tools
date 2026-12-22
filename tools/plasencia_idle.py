# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia gun in tow at rest: the mule and the gunner breathe, and now and then he pats it.
tools/plasencia_unit.py runs it (`--mule`); no command line of its own.

The hitched gun had one fixed pose (`p500_harnessed`), so nothing moved while it stood still, and in it he
stood on knees bent 40 degrees. The pose is set upright first (`upright`); both clips start and end in it, and
the change of mode is raised to it over its last (first) steps (`rise`).

- `pm_rest_tow` (a loop): the mule has the stock standing horse's motion (`horse_idle_a`) since its first
  frame, over the length of two of the gunner's breaths. He breathes, passes his weight from one leg to
  the other and glances at the mule once.
- `pm_bored_tow`: the mule swishes its tail (`horse_idle_i`) and lowers its head while he looks at it,
  lays the nearer hand on its back, pats it twice and lets the arm fall.

The mule's motion is carried over bone by bone in the world, as a turn and a move since the first frame:
a hoof that stands still in the stock clip stands still here, wherever our mule's leg is.
"""
import math

import numpy as np

from plasencia_unit import ANIMAL, FIRST_ANIMAL, FIRST_MAN, FPS, PEOPLE, blend, man, rigid, smooth

LIBRARY = "animation_library\\cavalry\\"
REST, BORED = LIBRARY + "horse_idle_a", LIBRARY + "horse_idle_i"
BORED_LENGTH = 4.0
NOD = 13.0                      # degrees the neck goes down while he pats it
NODS = ("HS Bone Neck Lower", "HS Bone Neck Upper", "HS Bone Head", "HS Bone Jaw")
PATS = (1.55, 2.05)             # when his palm is lifted between two pats
LIFTED = 0.07                   # ... and how far
SWAY = 0.022                    # his weight from one leg to the other (0.03 in the line, where he has more room)
BREATH, BREATH_LENGTH = 5.0, 2.667


KNEE = 10.0                     # degrees his knees bend as he stands by the mule (the stock grenadier's: 0 to 6)
RISE = (0.78, 1.0)              # the share of pm_limber over which he comes up to it
LOWER = ("Thigh", "Calf", "Foot")


def raised_by(body, pose, up):
    """The gunner `up` higher on the feet he stands on, his upper body in one piece."""
    from plasencia_moves import LEGS, at
    feet = {s: at(pose, LEGS[s][2]) for s in LEGS}
    p = body.move([np.array(m) for m in pose], np.array([0.0, up, 0.0]))
    for s, foot in feet.items():
        body.reach(p, LEGS[s], foot)
    for i in range(FIRST_MAN, FIRST_ANIMAL):
        if not any(part in PEOPLE[i - FIRST_MAN] for part in LOWER):
            p[i] = np.array(pose[i])
            p[i][1, 3] += up
    return p


def height_left(body, pose, knee):
    from plasencia_moves import LEGS, at, tall
    return tall(pose, {s: at(pose, LEGS[s][2]) for s in LEGS}, knee)


def upright(body, pose):
    """(the fixed pose with his legs nearly straight, how much higher he stands)."""
    up = height_left(body, pose, KNEE)
    return raised_by(body, pose, up), up


def rise(body, times, poses, up, reverse):
    """pm_limber (reverse: pm_unlimber) ended (begun) at the upright pose: he comes up as he takes his last
    steps, never higher than the leg under him reaches."""
    end = float(times[-1])
    out = []
    for t, p in zip(times, poses):
        s = 1.0 - t / end if reverse else t / end
        w = smooth((s - RISE[0]) / (RISE[1] - RISE[0]))
        out.append(raised_by(body, p, min(up * w, max(0.0, height_left(body, p, 4.0)))) if w > 0 else p)
    return out


def bone(name):
    return FIRST_ANIMAL + ANIMAL.index(name)


class Tow:
    def __init__(self, unit, mule, model, game):
        """unit: plasencia_unit.Unit of the finished tow model; mule: plasencia_mule.Mule; model: the bytes
        of that tow model; game: make_gun_camel.Game."""
        from plasencia_figure import Figure, palms
        from plasencia_moves import Body
        self.u, self.mule, self.game = unit, mule, game
        self.home = [np.array(m) for m in unit.start["travel"]]
        self.fig = Figure(Body(unit), self.home, palms(model, unit.rigs["travel"].names))
        self.stock = None
        # our figure's joints are chained at the rest's lengths, the fixed pose's are not quite (3 cm at a
        # shoulder): what is left between them at rest goes with each bone, so a clip starts in that very pose
        self.left = [np.linalg.inv(m) @ h for m, h in zip(self.standing(0.0), self.home)]

    # -- the mule

    def horse(self, clip):
        """(length, t -> its bones' frames, the runtime's scales kept) of a stock standing horse."""
        from aoe3game import anim_check as ac, gr2
        from plasencia_mule import PRIEST
        if self.stock is None:
            self.stock = ac.Model.of_root(gr2.load(self.game.granny(PRIEST)).root(), name="mule")
        a = ac.Clip.of_root(gr2.load(self.game.granny(clip)).root(), clip)
        index = [self.stock.index[n.lower()] for n in ANIMAL]
        return a.duration, lambda t: [np.array(ac.pose(self.stock, a, t)[i]) for i in index]

    def beast(self, clip, length, times, ease=0.0):
        """The mule's bones at each of `times`: the stock motion since its first frame, played over `length`.
        ease: seconds at each end over which it grows from our still pose (a clip that begins in mid swish)."""
        lasts, frames = self.horse(clip)
        first = frames(0.0)
        spine = [ANIMAL.index("HS Bone Chest"), ANIMAL.index("HS Bone Pelvis")]
        ours = [self.home[FIRST_ANIMAL + i][:3, 3] for i in spine]
        k = float(np.linalg.norm(ours[0] - ours[1]) / np.linalg.norm(first[spine[0]][:3, 3] - first[spine[1]][:3, 3]))
        drift = [m - f for m, f in zip(frames(lasts), first)]            # a loop that does not quite close is closed
        out = []
        for t in times:
            u = min(1.0, t / length)
            row = []
            for i, (m, f) in enumerate(zip(frames(u * lasts), first)):
                h = self.home[FIRST_ANIMAL + i]
                m = m - drift[i] * u
                d = rigid(np.block([[m[:3, :3] @ np.linalg.inv(f[:3, :3]), np.zeros((3, 1))], [np.zeros((1, 3)), np.ones((1, 1))]]))
                n = np.eye(4)
                n[:3, :3] = d[:3, :3] @ h[:3, :3]
                n[:3, 3] = h[:3, 3] + k * (m[:3, 3] - f[:3, 3])
                row.append(blend(h, n, smooth(min(t, length - t) / ease)) if ease else n)
            out.append(row)
        return out

    def nod(self, row, degrees):
        """The neck down by `degrees`, half where it leaves the chest and half further up."""
        from plasencia_moves import about, rot_x
        for start in (0, 1):
            m = about(rot_x(math.radians(degrees / 2)), row[ANIMAL.index(NODS[start])][:3, 3].copy())
            for n in NODS[start:]:
                i = ANIMAL.index(n)
                row[i] = m @ row[i]
        return row

    def whole(self, body, beast):
        p = [m.copy() for m in self.home]
        for i in range(FIRST_MAN, FIRST_ANIMAL):
            p[i] = body[i] @ self.left[i]
        for i, m in enumerate(beast):
            p[FIRST_ANIMAL + i] = m
        return p

    # -- the gunner

    def standing(self, t, sway=0.0, breath=0.0, **how):
        """He stands on his own marks, as tall as the leg under him lets him be, the exact first pose at rest."""
        from plasencia_moves import LEGS, at, bent, tall
        hips = self.fig.hips
        feet = {s: at(self.home, LEGS[s][2]) for s in LEGS}
        knee = min(bent(self.home, s) for s in LEGS)
        side = self.across()
        at_ = hips + side * sway
        how = dict(roll=-55.0 * sway * float(np.sign(side[0]) or 1.0), bend=-BREATH * breath, shrug=2.0 * breath, **how)
        still = tall(self.home, feet, knee)
        up = tall(self.fig.pose(hips=at_, **how), feet, knee + 2.0 * breath) - still
        return self.fig.pose(hips=at_ + (0.0, up, 0.0), **how)

    def across(self):
        """From his left foot to his right one, level: the way his weight goes."""
        from plasencia_moves import LEGS, at
        d = (at(self.home, LEGS["L"][2]) - at(self.home, LEGS["R"][2])) * (1.0, 0.0, 1.0)
        return d / np.linalg.norm(d)

    def head(self, row):
        return row[ANIMAL.index("HS Bone Head")][:3, 3]

    def near(self):
        """The side of his arm nearer the mule."""
        from plasencia_moves import ARMS, at
        middle = self.home[bone("HS Bone Chest")][0, 3]
        return min(ARMS, key=lambda s: abs(at(self.home, ARMS[s][0])[0] - middle))

    def back(self, row):
        """Where his palm lies on the mule: on top of its back, on his side of it, beside his shoulder."""
        from plasencia_moves import ARMS, at
        p = [m.copy() for m in self.home]
        for i, m in enumerate(row):
            p[FIRST_ANIMAL + i] = m
        skin = self.mule.skin(p)
        shoulder = at(self.home, ARMS[self.near()][0])
        middle = self.home[bone("HS Bone Chest")][0, 3]
        his = np.sign(shoulder[0] - middle)
        z = float(np.clip(shoulder[2] + 0.12, self.home[bone("HS Bone Pelvis")][2, 3], self.home[bone("HS Bone Chest")][2, 3]))
        band = skin[np.abs(skin[:, 2] - z) < 0.10]
        x = middle + his * 0.10
        on = band[np.abs(band[:, 0] - x) < 0.07]
        return np.array([x, float(on[:, 1].max()) + 0.025, z])

    # -- the clips

    @staticmethod
    def times(length):
        return np.linspace(0.0, length, int(round(length * FPS)) + 1)

    def rest(self):
        from plasencia_figure import Track
        length = 2 * BREATH_LENGTH
        times = self.times(length)
        sway = Track((0, 0.0), (0.9, 0.9 * SWAY), (2.1, SWAY), (3.4, -SWAY), (4.5, -0.9 * SWAY), (length, 0.0))
        aside = Track((0, 0.0), (1.7, 0.0), (2.3, 0.7), (3.2, 0.7), (3.9, 0.0), (length, 0.0))
        poses = []
        for t, row in zip(times, self.beast(REST, length, times)):
            breath = 0.5 - 0.5 * math.cos(2 * math.pi * t / BREATH_LENGTH)
            body = self.standing(t, sway(t), breath, look=self.head(row), look_weight=aside(t))
            poses.append(self.whole(body, row))
        return times, poses

    def bored(self):
        from plasencia_figure import SLEEVES, Track, calm
        times = self.times(BORED_LENGTH)
        side = self.near()
        look = Track((0, 0.0), (0.6, 0.85), (2.6, 0.85), (3.5, 0.0), (BORED_LENGTH, 0.0))
        nod = Track((0, 0.0), (1.2, 0.0), (1.9, NOD), (2.6, NOD), (3.4, 0.0), (BORED_LENGTH, 0.0))
        arm = Track((0, 0.0), (0.5, 0.0), (1.2, 1.0), (2.6, 1.0), (3.4, 0.0), (BORED_LENGTH, 0.0))
        arc = Track((0, 0.0), (0.5, 0.0), (0.95, 0.16), (1.25, 0.0), (1.4, 0.0), (PATS[0], LIFTED), (1.7, 0.0), (1.9, 0.0),
                    (PATS[1], LIFTED), (2.2, 0.0), (2.6, 0.0), (2.85, 0.12), (3.4, 0.0), (BORED_LENGTH, 0.0))
        lean = Track((0, 0.0), (0.5, 0.0), (1.2, 1.0), (2.6, 1.0), (3.5, 0.0), (BORED_LENGTH, 0.0))
        toward = float(np.sign(self.home[bone("HS Bone Chest")][0, 3] - self.fig.hips[0]) * np.sign(self.across()[0]))
        rows = [self.nod(row, nod(t)) for t, row in zip(times, self.beast(BORED, BORED_LENGTH, times, ease=0.5))]
        spots = [self.back(row) for row in rows]
        bodies = []
        for t, row, spot in zip(times, rows, spots):
            up = spot + (0.0, arc(t), 0.0)
            breath = 0.5 - 0.5 * math.cos(2 * math.pi * t / BORED_LENGTH)
            body = self.standing(t, toward * 0.03 * lean(t), breath, look=self.head(row), look_weight=look(t),
                                 hands={side: (up, arm(t))})
            bodies.append(body)
        calm(self.fig.b, bodies, SLEEVES)
        for t, body, spot in zip(times, bodies, spots):
            if 1.2 <= t <= 2.6:
                self.fig.put_palm(body, side, spot + (0.0, arc(t), 0.0), turns=6)
        return times, [self.whole(body, row) for body, row in zip(bodies, rows)]

    # -- for the checker

    def grips(self):
        """His palm on the mule's back between the pats, for check_anim's job."""
        from aoe3game import anim_check as ac
        from plasencia_moves import ARMS
        rig = self.u.rigs["travel"]
        axes, unit = rig.basis.to(ac.METRES)
        side, i = self.near(), bone("HS Bone Stomach")

        def there(offset):
            return (unit * (axes @ np.asarray(offset, np.float64))).tolist()
        at_ = np.linalg.inv(self.home[i]) @ np.append(self.back([self.home[FIRST_ANIMAL + k] for k in range(len(ANIMAL))]), 1.0)
        return [{"name": f"{'right' if side == 'L' else 'left'} palm on the mule's back", "clips": ["pm_bored_tow"],
                 "hand": {"bone": f"unit:{rig.names[man(ARMS[side][2])]}", "offset": there(self.fig.palm[side])},
                 "grip": {"bone": f"unit:{rig.names[i]}", "offset": there(at_[:3])},
                 "frames": [[1.27, 1.38], [1.72, 1.88], [2.22, 2.58]]}]
