# SPDX-License-Identifier: GPL-3.0-or-later
"""The Armoured Cannon (Fahrpanzer): a turret on a carriage that its horse never leaves.

The model comes as one welded mesh, with its wheels as attachments. This tool makes one model of it with the parts that
move on bones of their own: the turret, the barrel that recoils into it, the wheels, the front axle with the two shafts,
and the horse, an attachment. To fire, the carriage stays where it stopped, the horse steps aside with the front axle
and only the turret goes round. The clips of the horse (`armoured_horse_*`) are made here too, with its hooves planted.

Three bones are there for the game to turn (things-new, `towBend`): `bone_hold`, the carriage, so that it stays as the
unit turns to aim; `bone_dome`, the turret, back the other way; `bone_fore`, the front axle with the horse. In tow the
bed, the front wheels and the shafts turn with the horse and the rest follows late (`sections`: the `<linksection>`s of
docs/game-formats.md, "Towed pieces").

--game reads everything from a copy of the game with the mod; --out gets the model, the clips, the two animation files
and a job for tools/check_anim.py. Its outputs hold a game's models' sizes: keep them out of the repository."""
import argparse
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (HERE, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools")) if p not in sys.path]

import numpy as np  # noqa: E402

from aoe3game import gr2, gr2_anim as ga, gr2_parts, gr2_pose as gp  # noqa: E402

INCH = 1.0 / 64.0                                           # game units an inch: the model says 1000 a metre, and is in inches
TO_STOCK = np.array([[-1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])     # its axes (Z up) to the game's (Y up)
BACK = 0.48                                                 # the share of the barrel that shows which goes into the turret
FLASH = 0.40                                                # seconds into the clip: the shot
IN, HELD, OUT, END = 0.50, 0.60, 1.90, 2.333                # all the way in; starts back; in its place; the clip's end


class Cannon:
    """The welded model in pieces, in the frame of its body's bone (stock axes, game units)."""

    def __init__(self, data):
        self.part = gr2_parts.mesh_parts(data)[0]
        rest = [b for b in self.part["doc"].root().get("Skeletons")[0].get("Bones") if b.get("Name") == "bone_body"][0]
        at = np.asarray(rest.get("Transform")["position"], float)
        self.pos = INCH * ((self.part["positions"] - at) @ TO_STOCK.T)
        self.tris = self.part["triangles"][:, ::-1]         # the change of axes mirrors, so the winding turns too
        self.piece = gr2_parts.components(self.part["positions"], self.tris, 2)
        self.barrel = self._barrel()
        self.shows = self._shows()
        tube = self.pos[np.unique(self.tris[self.piece == self.barrel])]
        end = tube[tube[:, 2] < tube[:, 2].min() + 0.02]
        self.muzzle = (end.min(0) + end.max(0)) / 2

    def _barrel(self):
        """The number of the barrel's piece: the long closed one that sticks out furthest to the rear."""
        def far(k):
            return self.pos[np.unique(self.tris[self.piece == k]), 2].min()
        return min(range(self.piece.max() + 1), key=far)

    def _shows(self):
        """Game units of the barrel outside the turret, along it."""
        tube = self.pos[np.unique(self.tris[self.piece == self.barrel])]
        rest = self.pos[np.unique(self.tris[self.piece != self.barrel])]
        high = rest[np.abs(rest[:, 1] - tube[:, 1].mean()) < 0.35]
        return high[:, 2].min() - tube[:, 2].min()

    def split(self):
        """(triangles of the barrel, triangles of the rest)."""
        on = self.piece == self.barrel
        return self.tris[on], self.tris[~on]


def recoil(t):
    """How far in the barrel is at a time of the shot clip: 0 its place, 1 all the way in."""
    if t <= FLASH or t >= OUT:
        return 0.0
    if t < IN:
        return math.sin((t - FLASH) / (IN - FLASH) * math.pi / 2)       # at once, and stops
    if t <= HELD:
        return 1.0
    w = (t - HELD) / (OUT - HELD)
    return 1.0 - (3 * w ** 2 - 2 * w ** 3) ** 0.85                       # slow, and softer at the end


# --------------------------------------------------------------------------------------------------
# The model

ROOT, HOLD, BED, DOME, GUN, POINT = "Bone_master", "bone_hold", "bone_bed", "bone_dome", "bone_gun", "Bone_launchpoint"
REAR, FORE, FRONT, SHAFTS, HORSE = "bone_axle_rear", "bone_fore", "bone_axle_front", "bone_shafts", "Bone_horse"
BONES = ((ROOT, None), (HOLD, ROOT), (BED, HOLD), (DOME, BED), (GUN, DOME), (POINT, DOME), (REAR, BED), (FORE, BED),
         (FRONT, FORE), (SHAFTS, FORE), (HORSE, FORE))
PREFIX = "towed_"               # of the meshes' names, which the animation file's sections name
HITCH = np.array([0.006, 0.604, -0.018])                    # the front axle, at the unit's own position in tow
DOME_AT = np.array([0.015, 0.0, -1.655])                    # the turret's axis, over the rear axle
DOME_FROM = 1.5                                             # metres up: a piece that reaches there is the turret's
HORSE_AT = np.array([0.0, 0.005, 2.33])
WHEELS = {REAR: (0.478, 0.478, 0.478), FRONT: (0.356, 0.296, 0.296)}        # the size of the wheels' model at each axle
RADIUS = {REAR: 0.938, FRONT: 0.581}
REAR_AT = np.array([0.0, -0.002, 0.0])                      # the rear axle, from the body's bone
# The shafts, one on each side of the horse, from under the bed to its harness: (x, y, z) at both ends, and how thick.
SHAFT = ((0.30, 0.62, 0.45), (0.43, 1.22, 2.75), 0.035)
DROP = (0.35, 0.95)                                         # seconds into the fall in which they drop with the horse

# To fire: the carriage rolls on until the turret is where the unit stands, and the horse steps aside.
ROLLS, ASIDE = -DOME_AT[2], 55.0
DEPLOY, HITCH_UP, STANDS, WAITS = 2.0, 4.0, 4.333, 4.0      # seconds: to fire, back in tow, ready, waiting in tow
FALLS = 3.0                                                 # the horse's fall; the carriage's own ends at END
PACE = 3.0                                                  # metres a second at which the game plays a walk at its own speed
TURNS = {REAR: 5, FRONT: 8}                                 # of the wheels in a loop: 9.6 metres are three loops of the horse's trot
MARCH, DRAW = 9.6, 9.825                                    # and with the turret forward, 20 strides of a walk
AMBLE = DRAW / 5


def frame(r, p):
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = r, p
    return out


def cut_beam(pos, nrm, uvs, z, front):
    """A beam along z (a closed box) with only its part in front of `z`, or behind it: (positions, uvs). The corners on
    the other side slide along their edges to the cut, so the box stays closed."""
    away = pos[:, 2] < z if front else pos[:, 2] >= z
    keep = np.where(~away)[0]
    pos2, uvs2 = pos.copy(), uvs.copy()
    for i in np.where(away)[0]:
        off = np.linalg.norm(pos[keep, :2] - pos[i, :2], axis=1)
        same = nrm[keep] @ nrm[i] > 0.9
        j = keep[np.argmin(off + (~same if same.any() else 0))]
        w = (z - pos[i, 2]) / (pos[j, 2] - pos[i, 2])
        pos2[i] = pos[i] + w * (pos[j] - pos[i])
        if same.any():                                      # the face at the end keeps its own bit of the texture
            uvs2[i] = uvs[i] + w * (uvs[j] - uvs[i])
    return pos2, uvs2


def fore_carriage(cannon, body):
    """The carriage in parts: {name: (positions, normals, uvs, triangles, materials)} of the `dome` without its barrel, of
    the `bed` it stands on, and of `fore` and `shafts`, which turn with the horse, in the unit's frame. The front of the
    bed and of its two beams goes with the front axle, cut above it, and two shafts reach the horse."""
    p = cannon.part
    pos, nrm = cannon.pos @ body[:3, :3].T + body[:3, 3], p["normals"] @ TO_STOCK.T @ body[:3, :3].T
    parts = {"bed": [], "dome": [], "fore": [], "shafts": []}
    beams = []
    for k in range(cannon.piece.max() + 1):
        if k == cannon.barrel:
            continue
        sel = np.where(cannon.piece == k)[0]
        used, tris = np.unique(cannon.tris[sel], return_inverse=True)
        q, n, uv, tris = pos[used], nrm[used], p["uvs"][used], tris.reshape(-1, 3)
        mats = [p["materials"][p["tri_material"][i]] for i in sel]
        if q[:, 2].min() > HITCH[2]:
            parts["fore"].append((q, n, uv, tris, mats))
        elif q[:, 2].max() > HITCH[2] and np.ptp(q[:, 2]) > 2.0:
            beams.append((q, n, uv, tris, mats))
            for name, front in (("bed", False), ("fore", True)):
                cut, uv2 = cut_beam(q, n, uv, HITCH[2], front)
                parts[name].append((cut, n, uv2, tris, mats))
        else:
            parts["dome" if q[:, 1].max() > DOME_FROM else "bed"].append((q, n, uv, tris, mats))
    start, end, thick = np.array(SHAFT[0]), np.array(SHAFT[1]), SHAFT[2]
    for side, (q, n, uv, tris, mats) in zip((-1.0, 1.0), sorted(beams, key=lambda b: b[0][:, 0].mean())):
        a, b = start * [side, 1, 1], end * [side, 1, 1]
        z = (b - a) / np.linalg.norm(b - a)
        x = np.cross([0, 1.0, 0], z)
        x /= np.linalg.norm(x)
        turn = np.stack([x, np.cross(z, x), z], 1)
        ends = q[:, 2] > q[:, 2].mean()
        flat = np.zeros((len(q), 3))
        for on in (ends, ~ends):                            # each end of the beam becomes a small square
            mid = (q[on, :2].min(0) + q[on, :2].max(0)) / 2
            flat[on, :2] = np.sign(q[on, :2] - mid) * thick
        parts["shafts"].append((flat @ turn.T + np.where(ends[:, None], b, a), np.round(n) @ turn.T, uv, tris, mats))
    out = {}
    for name, some in parts.items():
        at = np.cumsum([0] + [len(s[0]) for s in some])
        out[name] = tuple(np.concatenate([s[i] for s in some]) for i in range(3)) + (
            np.concatenate([s[3] + o for s, o in zip(some, at)]), [m for s in some for m in s[4]])
    return out


def meshes(cannon, wheels, body):
    """The parts for gr2_parts.rigid_model, as they stand in tow."""
    p = cannon.part
    out = []
    parts = fore_carriage(cannon, body)
    used, tris = np.unique(cannon.tris[cannon.piece == cannon.barrel], return_inverse=True)
    parts["gun"] = (cannon.pos[used] @ body[:3, :3].T + body[:3, 3], p["normals"][used] @ TO_STOCK.T @ body[:3, :3].T, p["uvs"][used],
                    tris.reshape(-1, 3), [p["materials"][p["tri_material"][i]] for i in np.where(cannon.piece == cannon.barrel)[0]])
    for name, bone in (("bed", BED), ("dome", DOME), ("gun", GUN), ("fore", FORE), ("shafts", SHAFTS)):
        q, n, uv, tris, mats = parts[name]
        out.append({"name": name, "bone": bone, "positions": q, "normals": n, "uvs": uv, "triangles": tris, "materials": mats})
    w = gr2_parts.mesh_parts(wheels)[0]
    for name, bone, at in (("wheels", REAR, body[:3, 3] + REAR_AT), ("front_wheels", FRONT, HITCH)):
        size = np.array(WHEELS[bone])
        n = w["normals"] / size
        out.append({"name": name, "bone": bone, "positions": w["positions"] * size + at,
                    "normals": n / np.linalg.norm(n, axis=1, keepdims=True), "tangents": w["tangents"],
                    "uvs": w["uvs"], "triangles": w["triangles"], "materials": [w["materials"][i] for i in w["tri_material"]]})
    for m in out:
        m["name"] = PREFIX + m["name"]
    return out


# --------------------------------------------------------------------------------------------------
# How it moves


def turn_y(degrees):
    return gp.axis_matrix((0, 1.0, 0), degrees)


def rolled(way):
    """{axle: the turn of its wheels} once the carriage has rolled that far."""
    return {axle: gp.axis_matrix((1.0, 0, 0), math.degrees(way / r)) for axle, r in RADIUS.items()}


def spun(share):
    """The same for a share of a loop, in which the wheels turn a whole number of times."""
    return {axle: gp.axis_matrix((1.0, 0, 0), 360.0 * share * n) for axle, n in TURNS.items()}


def deploys(t):
    """(metres rolled, degrees of the front axle, degrees of the turret) that far into getting ready to fire."""
    return (ROLLS * (1 - (1 - min(max(t, 0.0) / 1.1, 1.0)) ** 2), ASIDE * gp.smooth((t - 0.15) / 1.65), 180.0 * gp.smooth((t - 0.5) / 1.3))


def hitches(t):
    """The same on the way back: the turret first, then the carriage and the horse."""
    back = 1.0 - gp.smooth((t - 1.0) / 2.2)
    return ROLLS * back, ASIDE * back, 180.0 * (1.0 - gp.smooth(t / 1.8))


class Moves:
    """The frames of the cannon's bones in every clip."""

    def __init__(self, cannon, model, rotating, clips):
        self.cannon = cannon
        self.rig = ga.Rig.of(gr2.load(model).root())
        self.wheel = ga.Rig.of(gr2.load(rotating).root())
        self.clips = {k: ga.Animation.load(v) for k, v in clips.items()}
        self.body = self.stock("walk", 0.0)

    def stock(self, clip, t):
        a = self.clips[clip]
        return self.rig.by_name(self.rig.pose(a, min(t, a.duration - 1e-3), ga.STOCK))["bone_body"]

    def pose(self, way=0.0, aside=0.0, dome=0.0, wheels=None, rock=np.eye(4), inwards=0.0, shafts=0.0):
        """{bone: frame}. way: how far the carriage has rolled; aside: the front axle's turn; dome: the turret's; rock: how
        the carriage moves over its wheels; inwards: the barrel, 1 all the way in; shafts: 1 on the ground."""
        wheels = wheels or rolled(way)
        ground = frame(np.eye(3), [0.0, 0.0, way])
        bed, fore = ground @ rock, frame(turn_y(aside), HITCH)
        top = bed @ frame(turn_y(dome), DOME_AT) @ frame(np.eye(3), -DOME_AT) @ self.body
        out_of = frame(np.stack([[-1.0, 0, 0], [0, 1.0, 0], [0, 0, -1.0]], 1), self.cannon.muzzle)     # it looks out of the barrel
        return {ROOT: np.eye(4), HOLD: np.eye(4), BED: bed, DOME: bed @ frame(turn_y(dome), DOME_AT),
                GUN: top @ frame(np.eye(3), [0.0, 0.0, self.cannon.shows * BACK * inwards]), POINT: top @ out_of,
                REAR: ground @ frame(wheels[REAR], self.body[:3, 3] + REAR_AT), FORE: bed @ fore,
                FRONT: ground @ fore @ frame(wheels[FRONT], [0, 0, 0]),
                SHAFTS: self.dropped(bed @ fore @ frame(np.eye(3), -HITCH), shafts),
                HORSE: ground @ fore @ frame(np.eye(3), HORSE_AT - HITCH)}

    def rocks(self, share, times, degrees, lift=0.0):
        """The carriage as it rocks lightly over its rear axle, that many times in a loop."""
        a = 2 * math.pi * times * share
        at = self.body[:3, 3]
        r = gp.axis_matrix((1.0, 0, 0), degrees * math.sin(a))
        return frame(r, at - r @ at + [0.0, lift * math.sin(2 * a), 0.0])

    def march(self, t):
        """In tow, in step with the horse's trot."""
        u = t / MARCH
        return self.pose(wheels=spun(u), rock=self.rocks(u, 3 * 4, 0.35, 0.008))

    def draws(self, t):
        """The horse draws it ahead a little, ready to fire: the turret looks over the horse."""
        u, at = t / DRAW, rolled(ROLLS)
        wheels = {k: m @ at[k] for k, m in spun(u).items()}
        return self.pose(ROLLS, 0.0, 180.0, wheels, self.rocks(u, 5 * 4, 0.25))

    def ready(self, inwards=0.0):
        return self.pose(ROLLS, ASIDE, 180.0, inwards=inwards)

    def falls(self, t, *at):
        """The Great Bombard's fall, from where it stands: the carriage breaks and drops, and the horse with it."""
        t = min(t, END)                                     # the horse's fall is longer
        first, now = self.stock("death", 0.0), self.stock("death", t)
        half = turn_y(180.0)
        body = frame(half @ now[:3, :3] @ first[:3, :3].T @ half.T @ self.body[:3, :3], self.body[:3, 3] + half @ (now[:3, 3] - first[:3, 3]))
        rock = body @ np.linalg.inv(self.body)
        a = self.clips["death"]
        turn = self.wheel.by_name(self.wheel.pose(a, min(t, a.duration - 1e-3), ga.STOCK))["bone_wheelr"][:3, :3]
        way = at[0] if at else 0.0
        wheels = {k: turn @ m for k, m in rolled(way).items()}
        w = min(max((t - DROP[0]) / (DROP[1] - DROP[0]), 0.0), 1.0) ** 2
        q = self.pose(*at, wheels=wheels, rock=rock, shafts=w)
        # the rear wheels go with the axle that breaks
        q[REAR] = q[BED] @ frame(np.eye(3), self.body[:3, 3] + REAR_AT) @ frame(wheels[REAR], [0, 0, 0])
        return q

    @staticmethod
    def dropped(fore, share):
        """The shafts that share of their way down, about their end under the bed, until the other one is on the ground."""
        hinge, tip = np.array([0.0, *SHAFT[0][1:]]), np.array([0.0, *SHAFT[1][1:]])

        def at(angle):
            turn = gp.axis_matrix((1.0, 0, 0), angle)
            return fore @ frame(turn, hinge - turn @ hinge)
        if share <= 0.0:
            return at(0.0)
        low, high = 0.0, 80.0
        for _ in range(30):
            mid = (low + high) / 2
            low, high = (mid, high) if (at(mid) @ np.append(tip, 1.0))[1] > 2 * SHAFT[2] else (low, mid)
        return at(share * low)


class Horse:
    """The horse's own clips, in the frame of its bone on the cannon."""

    B = "hs bone "
    # leg: (upper bone, middle, hoof), the way its joint bends (ahead or back), the pair it steps with
    LEGS = {"fr": (("arm rt", "forearm rt", "hoof frnt rt"), 1.0, 0), "bl": (("leg lt", "shin lt", "hoof back lt"), -1.0, 0),
            "fl": (("arm lt", "forearm lt", "hoof frnt lt"), 1.0, 1), "br": (("leg rt", "shin rt", "hoof back rt"), -1.0, 1)}
    WALK = {"bl": 0.0, "fl": 0.25, "br": 0.5, "fr": 0.75}       # the order of its hooves, in strides
    DOWN = 0.64                                                 # the share of a stride a hoof is on the ground
    LIFT, TOE = 0.15, 28.0                                      # metres and degrees of a hoof half way through its step

    def __init__(self, model, idle):
        self.rig = ga.Rig.of(gr2.load(model).root())
        self.idle = ga.Animation.load(idle)
        self.still = self.at(self.idle, 0.0)
        self.rest = {k: self.still[self.B + bones[2]].copy() for k, (bones, _s, _p) in self.LEGS.items()}
        self.bend = {k: self.still[self.B + bones[0]][:3, :3].T @ np.array([s, 0.0, 0.0]) for k, (bones, s, _p) in self.LEGS.items()}

    def at(self, clip, t):
        return self.rig.by_name(self.rig.pose(clip, t % (clip.duration - 1e-3), ga.STOCK))

    def waits(self, t, long, speed=1.0):
        """It breathes and looks about, and begins and ends in the pose every other clip of it starts from."""
        w = gp.smooth(min(t, long - t) / 0.4)
        return gp.blend(self.rig, self.still, self.at(self.idle, t * speed), w)

    def nods(self, p, degrees):
        neck = self.B + "neck lower"
        return gp.transform_branch(p, self.rig, neck, gp.about(p[neck][:3, 3], gp.axis_matrix((1.0, 0, 0), degrees)))

    def sinks(self, p, by):
        return gp.translate(p, self.rig, self.B + "master", np.array([0.0, by, 0.0]))

    def leg(self, p, k, foot):
        """The leg with its hoof there, in the horse's frame."""
        bones, s, _pair = self.LEGS[k]
        side = np.array([1.0, 0, 0])
        return gp.two_bone_ik(p, self.rig, *(self.B + b for b in bones), foot[:3, 3], np.array([0, 0, s]), side, side, foot[:3, :3], self.bend[k])

    def steps(self, way, t, long, t0, t1, n):
        """It goes where `way(t)` has its frame between t0 and t1 of a clip that long, in n steps by diagonal pairs, each
        hoof still while it is down. way: seconds -> the 4 x 4 frame of the horse's bone."""
        each = (t1 - t0) / n
        w = gp.smooth(min((t - t0) / 0.2, (t1 - t) / 0.2))
        beat = 2 * math.pi * (t - t0) / each
        p = self.nods(self.sinks(self.waits(t, long), (-0.035 - 0.015 * math.cos(beat)) * w), (6.0 + 3.0 * math.sin(beat)) * w)
        now = np.linalg.inv(way(t))
        for k, (_bones, _s, pair) in self.LEGS.items():
            foot = now @ way(t0) @ self.rest[k]
            for j in range(pair, n, 2):
                a = t0 + j * each
                if t <= a:
                    break
                # it comes down where the horse will be half a step later, and the last two where it stops
                there = now @ way(t1 if j >= n - 2 else min(a + 1.5 * each, t1)) @ self.rest[k]
                u = (t - a) / each
                if u >= 1.0:
                    foot = there
                    continue
                foot = mixed(foot, there, gp.smooth(u))
                foot = self.stepping(foot, foot[:3, :3] @ self.rest[k][:3, :3].T @ np.array([1.0, 0, 0]), u)
                break
            p = self.leg(p, k, foot)
        return p

    def stepping(self, foot, side, u):
        """A hoof (in the horse's frame) a share u of its way through a step: up, its toe down."""
        up = math.sin(math.pi * u)
        out = foot.copy()
        out[1, 3] += self.LIFT * up
        out[:3, :3] = gp.axis_matrix(side, self.TOE * up) @ out[:3, :3]
        return out

    def ambles(self, t, long, strides):
        """A walk, four beats a stride, at PACE in the clip's own time: a hoof on the ground goes back as fast as that."""
        u = t / long * strides
        stride = PACE * long / strides
        beat = 2 * math.pi * 2 * u
        p = self.nods(self.sinks(dict(self.still), -0.045 - 0.012 * math.cos(beat)), 7.0 + 3.0 * math.sin(beat))
        for k, first in self.WALK.items():
            x = (u + first) % 1.0
            foot = self.rest[k].copy()
            half = stride * self.DOWN / 2
            if x < self.DOWN:
                foot[2, 3] += half - stride * x
            else:
                v = (x - self.DOWN) / (1.0 - self.DOWN)
                # it leaves and comes down at the ground's own speed
                slip = -stride * (1.0 - self.DOWN)
                foot[2, 3] += (2 * v ** 3 - 3 * v ** 2 + 1) * -half + (v ** 3 - 2 * v ** 2 + v) * slip + (-2 * v ** 3 + 3 * v ** 2) * half + (v ** 3 - v ** 2) * slip
                foot = self.stepping(foot, np.array([1.0, 0, 0]), v)
            p = self.leg(p, k, foot)
        return p


def mixed(a, b, w):
    """A frame a share w of the way from a to b."""
    from shoulder_launcher_unit import mix
    return mix(a, b, w)


def startled(t):
    """Degrees the horse's head goes up by, that far into the clip of a shot."""
    return -13.0 * gp.smooth((t - FLASH) / 0.14) * (1.0 - gp.smooth((t - 0.80) / 0.75))


# --------------------------------------------------------------------------------------------------
# The clips


def horse_at(moves, move):
    """way(t) of the horse for a move of the carriage (deploys or hitches)."""
    return lambda t: moves.pose(*move(t))[HORSE]


# clip: (seconds, keys a second, the cannon's frame at a time, the horse's)
CLIPS = {
    "march": (MARCH, 30, lambda m, h, t: m.march(t), None),
    "waits": (WAITS, 30, lambda m, h, t: m.pose(), None),
    "deploy": (DEPLOY, 30, lambda m, h, t: m.pose(*deploys(t)), lambda m, h, t: h.steps(horse_at(m, deploys), t, DEPLOY, 0.0, 1.9, 6)),
    "hitch": (HITCH_UP, 30, lambda m, h, t: m.pose(*hitches(t)), lambda m, h, t: h.steps(horse_at(m, hitches), t, HITCH_UP, 1.0, 3.3, 7)),
    "ready": (STANDS, 30, lambda m, h, t: m.ready(), None),
    "shot": (END, 30, lambda m, h, t: m.ready(recoil(t)), lambda m, h, t: h.nods(h.waits(t, END, 0.55), startled(t))),
    "load": (END, 30, lambda m, h, t: m.ready(), lambda m, h, t: h.waits(t, END, 0.55)),
    "draw": (DRAW, 30, lambda m, h, t: m.draws(t), None),
    "amble": (AMBLE, 60, None, lambda m, h, t: h.ambles(t, AMBLE, 4)),
    "march_death": (FALLS, 30, lambda m, h, t: m.falls(t), None),
    "ready_death": (FALLS, 30, lambda m, h, t: m.falls(t, ROLLS, ASIDE, 180.0), None)}
LOOPS = ("march", "waits", "ready", "draw", "amble")
CAVALRY = "animation_library\\cavalry\\horse_"
THEIRS = {"march": ("trot",), "waits": ("idle_b", "idle_c", "idle_d", "idle_f", "idle_g"), "ready": ("idle_a",),
          "march_death": ("deathA",), "ready_death": ("deathA",)}                    # the horse's own, as long as the cannon's


def sample(moves, horse, clip):
    """(times, the cannon's frames, the horse's or None) of a clip."""
    long, fps, cannon, steps = CLIPS[clip]
    times = np.linspace(0.0, long, int(round(long * fps)) + 1)
    out = [[f(moves, horse, float(t)) for t in times] if f else None for f in (cannon, steps)]
    if clip in LOOPS:
        for frames in out:
            if frames:
                frames[-1] = frames[0]
    return times, *out


def write_clip(rig, name, times, frames, lower=False):
    from plasencia_unit import write_clip as write
    return write(rig, name, times, [[q[n.lower() if lower else n] for n in rig.names] for q in frames])


def unit_model(cannon, wheels, moves):
    """The bytes of the model, as it stands in tow."""
    worlds = moves.pose()
    names = [b for b, _ in BONES]
    bones = [(b, -1 if up is None else names.index(up), worlds[b]) for b, up in BONES]
    return gr2_parts.rigid_model(wheels, "armoured_cannon", bones, meshes(cannon, wheels, moves.body))


def write_job(out):
    """check_anim's job for the clips (docs/animation-rules.md)."""
    hooves = [{"name": n, "bone": "HS Bone Hoof " + b} for n, b in (("front right", "Frnt Rt"), ("front left", "Frnt Lt"),
                                                                    ("back right", "Back Rt"), ("back left", "Back Lt"))]
    clips, notes = {}, {}
    for c, (long, _fps, cannon, steps) in CLIPS.items():
        anims = {k: f for k, f in (("cannon", cannon and c + ".gr2"), ("horse", steps and f"horse_{c}.gr2")) if f}
        clips[c] = {"anims": anims, "duration": round(long, 4), "loop": c in LOOPS}
        if c.endswith("death"):
            clips[c]["death"] = True
            notes[c] = "the Great Bombard's own fall, which the unit has always used: its wheels go into the ground"
        if c == "amble":
            clips[c].update(ground_speed=PACE, limits={"angular_speed": 4000.0})
            notes[c] = "the game plays it at 0.39 of its speed, the unit's own when it is ready to fire"
    path = os.path.join(out, "job.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"fps": 30, "ground": 0.0,
                   "actors": {"cannon": {"model": "unit.gr2"},
                              "horse": {"model": "horse.gr2", "rig": {"preset": "bare", "feet": hooves},
                                        "attach": {"to": "cannon", "bone": HORSE}}},
                   "clips": clips, "notes": notes, "removed": {}}, fh, indent=1)
    return path


# --------------------------------------------------------------------------------------------------
# The game's animation files

ANIMS = (("Walk", "march"), ("Jog", "march"), ("Run", "march"), ("Idle", "waits"), ("Bored", "waits"), ("Cheer", "waits"),
         ("Death_by_melee", "march_death"), ("Death_by_range", "march_death"), ("Limber", "hitch"), ("Unlimber", "deploy"),
         ("Bombard_ranged_idle", "ready"), ("Bombard_ranged_attack", "shot"), ("Bombard_reload", "load"), ("Bombard_aim", "ready"),
         ("Bombard_ranged_bored", "ready"), ("Bombard_melee_idle", "ready"), ("Bombard_melee_attack", "shot"),
         ("Bombard_walk", "draw"), ("Bombard_jog", "draw"), ("Bombard_run", "draw"), ("Bombard_limber", "hitch"),
         ("Bombard_unlimber", "deploy"), ("Bombard_death", "ready_death"))
FALL = [("BuildingPartImpact", 0.03), ("BuildingPartImpact", 0.15), ("Thud", 0.15), ("RagdollImpact", 0.42), ("RagdollImpact", 0.5),
        ("AmbienceHorse", 0.09), ("CartBreak", 0.41)]


def sections():
    """The <linksection>s of the animation file: the axle, the bed's front and the shafts turn with the horse, the rest follows."""
    def one(offset, names, constraint):
        return (f"<linksection><linkoffset>{offset:g}</linkoffset>"
                + "".join(f"<linkcomponent>{PREFIX}{n}</linkcomponent>" for n in names)
                + f"<linkconstraint>{constraint}</linkconstraint></linksection>")
    return [one(0.1, ["front_wheels", "fore", "shafts"], 0), one(-1.74, ["bed", "dome", "gun", "wheels"], 1)]


def sound(name, at):
    return f'<tag type="SpecificSoundSet" checkvisible="1" set="{name}">{at:g}</tag>'


def decal(selected, width, height, more=""):
    return ('  <decal><effecttype>default</effecttype><texture isfakeshadow="1">shadows_selections\\shadow_circle_128x128</texture>'
            f"<selectedtexture>shadows_selections\\{selected}</selectedtexture><width>{width:.2f}</width><height>{height:.2f}</height>{more}</decal>")


def anim_file(folder):
    """The text of the unit's animation file. folder: the art folder of its new files."""
    tags = {"shot": ['<tag type="Attack">0.2</tag>', sound("CannonShoot", 0.17),
                     '<tag type="Particles" particlename="smallcannonmuzzle">0.17</tag>'],
            "march_death": [sound(*s) for s in FALL], "ready_death": [sound(*s) for s in FALL]}
    splash = ("  <watersplash><texture>units\\artillery\\cannon\\wheel_B</texture><width>1.75</width><height>2.00</height>"
              "</watersplash>")
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<animfile>", " <definebone>Bone_launchpoint</definebone>",
           " <definebone>Bone_horse</definebone>", f" <attachment>horse<include>{folder}\\armoured_horse.xml</include></attachment>",
           " <component>unit"] + ["  " + s for s in sections()]
    out += [f'  <assetreference type="GrannyModel"><file>{folder}\\armoured_unit</file></assetreference>',
            decal("selection_square_128x128", 4, 6), splash, " </component>"]
    for name, clip in ANIMS:
        out += [f" <anim>{name}", f'  <assetreference type="GrannyAnim"><file>{folder}\\armoured_{clip}</file>']
        out += ["   " + t for t in tags.get(clip, [])]
        out += ["  </assetreference>", "  <component>unit</component>",
                '  <attach a="horse" frombone="" tobone="Bone_horse" syncanims="1"/>', " </anim>"]
    return "\r\n".join(out + ["</animfile>", ""])


def horse_file(folder):
    """The text of the horse's animation file: a clip for each of the unit's, so that the game keeps them in step."""
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<animfile>", " <component>ModelComp",
           '  <assetreference type="GrannyModel"><file>units\\villagers\\covered_wagon\\covered_wagon_horse</file></assetreference>',
           decal("selection_oval_64x128", 2.5, 7, "<xoffset>0.00</xoffset><zoffset>-2.00</zoffset>"), " </component>"]
    for name, clip in ANIMS:
        out.append(f" <anim>{name}")
        ours = "amble" if clip == "draw" else clip
        files = [f"{folder}\\armoured_horse_{ours}"] if CLIPS[ours][3] else [CAVALRY + c for c in THEIRS[clip]]
        if name in ("Jog", "Run"):
            files = [CAVALRY + {"Jog": "jog", "Run": "canter"}[name]]
        for f in files:
            weight = "<weight>10</weight>" if len(files) > 1 else ""
            fall = "".join(sound(*s) for s in FALL) if clip.endswith("death") else ""
            out.append(f'  <assetreference type="GrannyAnim"><file>{f}</file>{weight}{fall}</assetreference>')
        out += ["  <component>ModelComp</component>", " </anim>"]
    return "\r\n".join(out + ["</animfile>", ""])


# --------------------------------------------------------------------------------------------------
# Run

FOLDER = "units/artillery/Fahrpanzer"
BOMBARD = "units/artillery/great_bombard/great_bombard_"
WAGON_HORSE = "units/villagers/covered_wagon/covered_wagon_horse"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True, help="a game copy with the mod (never the Steam folder): its art is read")
    ap.add_argument("--out", required=True)
    ap.add_argument("--granny-helper", default=os.path.join(HERE, "granny_recompress.exe"))
    a = ap.parse_args(argv)
    import make_gun_camel as mgc
    game = mgc.Game(a.game, a.granny_helper, tempfile.mkdtemp(prefix="armoured-"))
    welded, wheels = game.granny(FOLDER + "/Fahrpanzer"), game.granny(FOLDER + "/wheels")
    cannon = Cannon(welded)
    moves = Moves(cannon, welded, game.granny(FOLDER + "/Rotatingbone for cannons"),
                  {c: game.granny(BOMBARD + c) for c in ("walk", "death")})
    animal = game.granny(WAGON_HORSE)
    horse = Horse(animal, game.granny((CAVALRY + "idle_a").replace("\\", "/")))
    os.makedirs(a.out, exist_ok=True)
    unit = unit_model(cannon, wheels, moves)
    files = {"unit.gr2": unit, "horse.gr2": animal}         # the horse only for the checks
    rig = ga.Rig.of(gr2.load(unit).root())
    print(f"the barrel shows {cannon.shows:.3f} and goes in {cannon.shows * BACK:.3f}")
    for clip in CLIPS:
        times, frames, steps = sample(moves, horse, clip)
        if frames:
            files[clip + ".gr2"] = write_clip(rig, "armoured_" + clip, times, frames)
        if steps:
            files[f"horse_{clip}.gr2"] = write_clip(horse.rig, "armoured_horse_" + clip, times, steps, lower=True)
        print(f"{clip}: {times[-1]:.3f} s, {len(times)} keys" + (", the horse's" + " too" * bool(frames) if steps else ""))
    for name, text in (("Fahrpanzer.xml", anim_file(FOLDER.replace("/", "\\"))), ("armoured_horse.xml", horse_file(FOLDER.replace("/", "\\")))):
        files[name] = text.encode("utf-8")
    for name, data in files.items():
        with open(os.path.join(a.out, name), "wb") as fh:
            fh.write(data)
    print(write_job(a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
