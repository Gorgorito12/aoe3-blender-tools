# SPDX-License-Identifier: GPL-3.0-or-later
"""The gait of a harnessed horse while the cart behind it turns: the game's canter, going to a side.

    python -I tools/cart_horse_turn.py --game <WoL copy> --out <folder> [--name carreta_blindada_horse] [--crab 28] [--ahead 1.748]

When a cart turns, its shafts swing the horse sideways as well as forward. Each hoof comes down out to that side and stays where
it came down while the horse goes round over it, so its legs cross. The beats are the game's own clip's, so that one can take
over from the other in the middle of a stride (the key `towTurn` of the DLL does it). Writes <name>_left.gr2 and
<name>_right.gr2, and prints how fast the hooves slide beside the game's own clip.

It was made for the horse of the game's war wagon. `--model`, `--clip`, `--pace` (metres a second at which the ground goes by
under the clip), `--strides` (in the clip), `--step` and `--swing` (see STEP) are for another one. The game is only read."""
import argparse
import math
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools")]

from aoe3game import gr2, gr2_anim as ga, gr2_pose as gp

B = "hs bone "
# leg: (upper bone, middle, hoof), the way its joint bends (ahead or back)
LEGS = {"fr": (("arm rt", "forearm rt", "hoof frnt rt"), 1.0), "bl": (("leg lt", "shin lt", "hoof back lt"), -1.0),
        "fl": (("arm lt", "forearm lt", "hoof frnt lt"), 1.0), "br": (("leg rt", "shin rt", "hoof back rt"), -1.0)}
# all of these for a crab of 45 degrees: how far each part turns to look where it goes, degrees
LEADS = {"master": 9.0, "chest": 6.0, "stomach": -9.0, "neck lower": 13.0, "neck upper": 9.0, "head": 5.0}
TAIL = {"tail_01": -14.0, "tail_02": -10.0, "tail_03": -8.0}
LEANS, SITS = 6.0, 0.035                                    # degrees into the turn, and metres it goes down for its legs to cross
STEP, SWING = 0.075, 0.045                                  # seconds a hoof is behind or ahead of its middle on the ground, and more in the air
FPS = 30


def frame(rot, pos):
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = rot, pos
    return m


class Horse:
    def __init__(self, model, pace=6.2, strides=1, step=STEP, swing=SWING):
        self.rig = ga.Rig.of(gr2.load(model).root())
        self.pace, self.strides, self.step, self.swing = pace, strides, step, swing
        built = self.rig.by_name([ga.convert_frame(w, *self.rig.basis.to(ga.STOCK)) for w in self.rig.rest_worlds()])
        self.bend = {k: built[B + bones[0]][:3, :3].T @ np.array([s, 0.0, 0.0]) for k, (bones, s) in LEGS.items()}
        self.middles = {}

    def clip(self, clip, t):
        """Its pose in the game's clip, which goes round."""
        return self.rig.by_name(self.rig.pose(clip, t % (clip.duration - 1e-4), ga.STOCK))

    def turned(self, p, bone, axis, degrees):
        """The bone and all that hangs from it turned about its own place."""
        bone = B + bone
        return gp.transform_branch(p, self.rig, bone, gp.about(p[bone][:3, 3], gp.axis_matrix(axis, degrees)))

    def under(self, clip, k):
        """Where a hoof is when the horse is right over it: in the middle of its time on the ground."""
        if k not in self.middles:
            hoof = B + LEGS[k][0][2]
            at = np.array([self.clip(clip, t)[hoof][:3, 3] for t in np.linspace(0.0, clip.duration / self.strides, 64, endpoint=False)])
            down = at[at[:, 1] < at[:, 1].min() + 0.02]
            self.middles[k] = np.array([down[:, 0].mean(), down[:, 1].mean(), (down[:, 2].min() + down[:, 2].max()) / 2])
        return self.middles[k]

    def turns(self, clip, t, crab, ahead):
        """Its pose while the cart turns, for the same moment of the game's clip.
        crab: degrees between where the shafts point and where the horse goes, to its right. ahead: metres from the point
        the cart turns about."""
        share = crab / 45.0
        way = math.radians(crab)
        on, round_ = self.pace * math.cos(way), self.pace * math.sin(way) / ahead          # metres and radians a second
        now = self.clip(clip, t)
        p = gp.translate(now, self.rig, B + "master", np.array([0.0, -SITS * abs(share), 0.0]))
        p = self.turned(p, "master", (0, 0, 1.0), -LEANS * share)
        for bone, degrees in (*LEADS.items(), *TAIL.items()):
            p = self.turned(p, bone, (0, 1.0, 0), degrees * share)
        lead = gp.axis_matrix((0, 1.0, 0), LEADS["master"] * share)
        middle = np.array([round_ and on / round_, 0.0, -ahead])                  # what the cart turns round
        for k, (bones, s) in LEGS.items():
            foot, mean = now[B + bones[2]], self.under(clip, k)
            late = (mean[2] - foot[2, 3]) / self.pace                              # seconds since the horse was right over it
            far = abs(late) - self.step
            if far > 0:                                                            # in the air it does not swing out as far
                late = math.copysign(self.step + self.swing * math.tanh(far / self.swing), late)
            turn = gp.axis_matrix((0, 1.0, 0), -math.degrees(round_ * late))
            place = lead @ np.array([foot[0, 3], 0.0, mean[2]])
            place = middle + turn @ (place - middle) if round_ else place - [0.0, 0.0, on * late]
            place[1] = foot[1, 3]
            side = np.array([1.0, 0, 0])
            p = gp.two_bone_ik(p, self.rig, *(B + b for b in bones), place, np.array([0, 0, s]), side, side,
                               turn @ lead @ foot[:3, :3], self.bend[k])
        return p

    def slides(self, clip, crab, ahead):
        """How fast its hooves slide on the ground while they carry it, metres a second, as the cart turns."""
        way, step, out = math.radians(crab), 1 / 60, []
        on, round_ = self.pace * math.cos(way), self.pace * math.sin(way) / ahead
        poses = [self.turns(clip, t, crab, ahead) for t in np.arange(0.0, clip.duration / self.strides, step)]
        for bones, _s in LEGS.values():
            at = np.array([p[B + bones[2]][:3, 3] for p in poses])
            down = at[:, 1] < at[:, 1].min() + 0.02
            for a in np.flatnonzero(down[:-1] & down[1:]):
                now, then = at[a], at[a + 1]
                by = (then - now) / step + [round_ * (now[2] + ahead), 0.0, on - round_ * now[0]]
                out.append(math.hypot(by[0], by[2]))
        return float(np.mean(out))

    def write(self, name, clip, crab, ahead):
        """The bytes of the new clip."""
        from plasencia_unit import write_clip
        times = np.linspace(0, clip.duration, int(round(clip.duration * FPS)) + 1)
        poses = [self.turns(clip, min(float(t), clip.duration - 1e-3), crab, ahead) for t in times]
        return write_clip(self.rig, name, times, [[p[n.lower()] for n in self.rig.names] for p in poses])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", required=True, help="a copy of the game with the mod")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="carreta_blindada_horse")
    ap.add_argument("--model", default="units/cavalry/war_wagon/war_wagon_horse_age01")
    ap.add_argument("--clip", default="animation_library/cavalry/horse_canter")
    ap.add_argument("--crab", type=float, default=28.0, help="degrees between where the shafts point and where the horse goes")
    ap.add_argument("--ahead", type=float, default=1.748, help="metres from the point the cart turns about to the horse")
    ap.add_argument("--pace", type=float, default=6.2)
    ap.add_argument("--strides", type=int, default=1)
    ap.add_argument("--step", type=float, default=STEP)
    ap.add_argument("--swing", type=float, default=SWING)
    ap.add_argument("--helper", default=os.path.join(HERE, "granny_recompress.exe"))
    a = ap.parse_args(argv)
    out = os.path.realpath(a.out).lower().replace("\\", "/") + "/"
    if "/steamapps/" in out:
        raise SystemExit(f"{a.out}: not inside the game's folder")
    import make_gun_camel as mgc
    with tempfile.TemporaryDirectory(prefix="horse_") as tmp:
        game = mgc.Game(a.game, a.helper, tmp)
        horse, clip = Horse(game.granny(a.model), a.pace, a.strides, a.step, a.swing), ga.Animation.load(game.granny(a.clip))
    os.makedirs(a.out, exist_ok=True)
    print(f"the game's own clip: hooves slide {horse.slides(clip, 0.0, a.ahead):.2f} m/s")
    for side, crab in (("left", -a.crab), ("right", a.crab)):
        name = f"{a.name}_{side}"
        with open(os.path.join(a.out, name + ".gr2"), "wb") as fh:
            fh.write(horse.write(name, clip, crab, a.ahead))
        print(f"{name}.gr2: hooves slide {horse.slides(clip, crab, a.ahead):.2f} m/s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
