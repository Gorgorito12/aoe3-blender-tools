# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/cart_horse_turn.py on a horse of bones made here, whose hooves go round like a canter's: straight on nothing moves,
to a side the hooves stay on the turning ground, the two sides are each other's mirror, and the written clip goes round.

    venv\\Scripts\\python -I tests\\test_cart_horse_turn.py
"""
import math
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import cart_horse_turn as cht  # noqa: E402
from aoe3game import gr2_anim as ga, gr2_pose as gp  # noqa: E402

PACE, LONG, AHEAD = 6.2, 0.6, 1.748
BODY = [("master", None, (0, 1.3, 0)), ("stomach", "master", (0, 1.3, -0.3)), ("chest", "master", (0, 1.3, 0.4)),
        ("neck lower", "chest", (0, 1.5, 0.7)), ("neck upper", "neck lower", (0, 1.8, 0.9)), ("head", "neck upper", (0, 2.0, 1.1)),
        ("tail_01", "stomach", (0, 1.3, -0.8)), ("tail_02", "tail_01", (0, 1.2, -0.9)), ("tail_03", "tail_02", (0, 1.0, -1.0))]
PHASE = {"fr": 0.0, "fl": 0.15, "br": 0.5, "bl": 0.65}


class Rig:
    """What cart_horse_turn asks of a gr2_anim.Rig, for a clip that is a function of time."""
    basis = ga.STOCK

    def __init__(self):
        self.names, self.parents, self.places = [], [], []
        self.index = {}
        for n, up, at in BODY:
            self.add(n, up, at)
        for k, (bones, bend) in cht.LEGS.items():
            x, z = (0.2 if k[1] == "r" else -0.2), (0.45 if k[0] == "f" else -0.45)
            for n, up, at in zip(bones, ("chest" if k[0] == "f" else "stomach", *bones), ((x, 1.15, z), (x, 0.6, z + 0.12 * bend), (x, 0.08, z))):
                self.add(n, up, at)

    def add(self, name, up, at):
        self.names.append(cht.B + name)
        self.index[cht.B + name] = len(self.index)
        self.parents.append(-1 if up is None else self.names.index(cht.B + up))
        self.places.append(np.array(at, float))

    def by_name(self, worlds):
        return dict(zip(self.names, worlds))

    def rest_worlds(self):
        return [cht.frame(np.eye(3), p) for p in self.places]

    def pose(self, clip, t, _basis):
        """Each hoof goes back with the ground for a third of the stride, and comes forward in the air for the rest."""
        p = self.by_name(self.rest_worlds())
        for k, (bones, bend) in cht.LEGS.items():
            u = (t / LONG + PHASE[k]) % 1.0
            reach = PACE * LONG / 3 / 2
            z = reach * (1 - 6 * u) if u < 1 / 3 else -reach * math.cos(math.pi * (u - 1 / 3) * 1.5)
            y = 0.0 if u < 1 / 3 else 0.2 * math.sin(math.pi * (u - 1 / 3) * 1.5)
            hoof = p[cht.B + bones[2]][:3, 3] + [0, y, z * 0.55]
            side = np.array([1.0, 0, 0])
            p = gp.two_bone_ik(p, self, *(cht.B + b for b in bones), hoof, np.array([0, 0, bend]), side, side, np.eye(3), np.array([bend, 0, 0]))
        return [p[n] for n in self.names]


class Clip:
    duration = LONG


def horse():
    h = cht.Horse.__new__(cht.Horse)
    h.rig, h.pace, h.strides, h.step, h.swing, h.middles = Rig(), PACE * 0.55, 1, cht.STEP, cht.SWING, {}
    h.bend = {k: np.array([s, 0.0, 0.0]) for k, (_b, s) in cht.LEGS.items()}
    return h


class Turn(unittest.TestCase):
    def test_straight_is_the_same_on_the_ground(self):
        h = horse()
        for t in np.linspace(0, LONG, 7, endpoint=False):
            now, new = h.clip(Clip, t), h.turns(Clip, t, 0.0, AHEAD)
            for bones, _s in cht.LEGS.values():
                a, b = now[cht.B + bones[2]][:3, 3], new[cht.B + bones[2]][:3, 3]
                self.assertAlmostEqual(a[0], b[0], 3)
                self.assertAlmostEqual(a[1], b[1], 3)
                if a[1] < 0.081 and abs(a[2] - h.under(Clip, next(k for k, v in cht.LEGS.items() if v[0] == bones))[2]) < h.pace * h.step:
                    self.assertAlmostEqual(a[2], b[2], 3)

    def test_hooves_stay_on_the_turning_ground(self):
        h = horse()
        straight = h.slides(Clip, 0.0, AHEAD)
        for crab in (-28.0, 28.0):
            self.assertLess(h.slides(Clip, crab, AHEAD), straight + 0.35)

    def test_sides_are_mirrors(self):
        h = horse()
        out = lambda crab: np.mean([h.turns(Clip, t, crab, AHEAD)[cht.B + "head"][0, 3] for t in (0.0, 0.2, 0.4)])
        self.assertAlmostEqual(out(28.0), -out(-28.0), 4)
        self.assertGreater(out(28.0), 0.05)

    def test_goes_round(self):
        h = horse()
        a, b = h.turns(Clip, 0.0, 28.0, AHEAD), h.turns(Clip, LONG - 1e-4, 28.0, AHEAD)
        self.assertLess(max(np.abs(a[n][:3, 3] - b[n][:3, 3]).max() for n in a), 0.01)


if __name__ == "__main__":
    unittest.main()
