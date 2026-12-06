# SPDX-License-Identifier: GPL-3.0-or-later
"""The leather cannon (tools/make_leather_cannon.py, carriage C) as a game unit on the falconet's
skeleton, its clips adapted from the falconet's: the cannon at its own size, smaller than the
falconet (wheels 0.9 units across against 1.6, the barrel 1.75 long against 2.3).

The falconet as the game poses it. Its cannon bones carry a scale (at rest and, the same, as a
constant curve in every clip: the axle 0.68, the wheels 0.80 ...), and a scale reaches the children:
the stock files' cannon is where those scaled frames put it (`Stock`). Its gunner hangs from
`Gunner_Parent`, which has none.

How the falconet's motion is carried to the smaller cannon (`Carriage`): in every frame the leather
cannon is solved from two points of the falconet's, its axle and the end of its trail. The axle
keeps the falconet's height above the ground less the difference of the wheels' radii (the wheels
stay on the ground); the trail's end goes where the falconet's goes (on the ground when deployed, at
the horse when limbered, in the gunner's hands while he lifts it); the carriage turns about its axle
to reach it, its roll the falconet's. A wheel turns as the falconet's does, faster by the ratio of
the radii (a looped clip rounded to whole turns). The barrel keeps its motion on the carriage (the
recoil's slide scaled to the barrel's length); the vent and the muzzle are the leather barrel's.

Stop 0 (docs/animation-rules.md): before any clip is written, a sketch of every clip at a few
moments, the falconet as it is beside the leather cannon on the same motion, and the contacts: where
the gunner's hands and the rammer touch the falconet (the muzzle, the vent, the trail, a wheel) and
how far from the same place of the leather cannon they then are. Those gaps are what the adapted
clips must close.

    venv\\Scripts\\python -I tools/leather_cannon_unit.py --game <game copy> --out <folder>
        [--granny-helper <exe>] [--moments 4]

What it writes in --out (nothing of the game: it only reads the copy):
- `stop0.png`: every clip at a few moments, the falconet and the leather cannon on its motion;
- `stop0-contacts.txt`: each contact of each clip, its time, the part touched and the gap.

Its outputs hold a game's models: keep them out of the repository.
"""
import argparse
import math
import os
import struct
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import make_leather_cannon as lc  # noqa: E402

FALCONET = "units\\artillery\\falconet\\"
MODELS = {"falconet": FALCONET + "falconet", "stripped": FALCONET + "falconet_stripped model"}
# each clip of the falconet's anim file, the model it shows (the stripped one has no horse) and
# whether it loops
CLIPS = [("walk", "falconet", True), ("idle", "falconet", True), ("cheer", "falconet", False),
         ("limber", "falconet", False), ("unlimber", "falconet", False), ("combatidle", "stripped", True),
         ("attack", "stripped", False), ("reload", "stripped", False), ("bombard_walk", "stripped", True),
         ("bombard_bored", "stripped", True), ("combatdeath", "falconet", False)]
RECOILS = ("recoil1", "recoil2", "recoil3")   # the deployed gun's short kicks (two keys, a few bones each)
# bombard_death: made anew (the deployed gun's death; the falconet's plays its one death for both)
CLIP_MODEL = {c: m for c, m, _l in CLIPS} | {r: "stripped" for r in RECOILS} | {"bombard_death": "stripped"}
LOOPS = {c for c, _m, loop in CLIPS if loop}
REF = "combatidle"              # deployed and still: where the trail's height on the ground is measured
# the falconet's cannon bones, by the leather cannon's piece on each
AXLE, BODY, BARREL = "bone_cannonaxel", "bone_cannonbody", "bone_cannon"
WHEELS = {"wheel_l": "bone_wheelcannonl", "wheel_r": "bone_wheelcannonr"}
WHEEL_PARENTS = {"wheel_l": "bone_wheel_parentl", "wheel_r": "bone_wheel_parentr"}
FUSE, LAUNCH = "bone_fuse", "bone_launchpoint"
PIECE_BONE = {"body": BODY, "axle": AXLE, "barrel": BARREL, **WHEELS}
HANDS = ("bip01 r hand", "bip01 l hand")
TOUCH = 0.16                    # a hand or the rammer's head this near the falconet's cannon touches it
RECOIL_CLIPS = ("attack",)      # the clips whose kick is shortened
RECOIL_SCALE = 0.67             # the leather cannon kicks back 0.9 units where the falconet kicks 1.34
# the clips where he stands upright, his right arm loose (the owner, 2026-12-01: leaning to rest a hand
# on the low wheel all through the idle looked strained), taken from the stock limbered idle's arm
UPRIGHT = ("combatidle", "bombard_bored")
LOOSE_ARM = "idle"
BORE_NEAR = 0.30                # the rammer's head this near the bore's axis ...
BORE_OUT = 0.35                 # ... and no farther out of the muzzle than this is in the bore
RAMMER = 2.10                   # the rammer's length along bone_plunger's +y (its head)
GAME_SCALE = lc.GAME_SCALE
SIDES = 8


def unit(v):
    v = np.asarray(v, np.float64)
    return v / max(np.linalg.norm(v), 1e-12)


def apply(m, pts):
    pts = np.asarray(pts, np.float64)
    return pts @ m[:3, :3].T + m[:3, 3]


def rigid(m):
    """The rotation of a frame with its scale taken out (polar decomposition), same origin."""
    u, _s, vt = np.linalg.svd(m[:3, :3])
    r = u @ vt
    if np.linalg.det(r) < 0:
        u[:, -1] = -u[:, -1]
        r = u @ vt
    out = np.eye(4)
    out[:3, :3] = r
    out[:3, 3] = m[:3, 3]
    return out


def framed(rot, origin):
    m = np.eye(4)
    m[:3, :3] = rot
    m[:3, 3] = origin
    return m


def axis_rot(axis, ang):
    a = unit(axis)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(ang) * k + (1 - math.cos(ang)) * (k @ k)


def basis(first, second):
    """Rows-as-columns frame: first axis along `first`, second the part of `second` square to it."""
    e1 = unit(first)
    e2 = unit(np.asarray(second, np.float64) - (np.asarray(second, np.float64) @ e1) * e1)
    return np.stack([e1, e2, np.cross(e1, e2)], 1)


# --------------------------------------------------------------------------------------------------
# The falconet as the runtime poses it


class Stock:
    def __init__(self, game):
        import make_gun_camel as mgc
        from aoe3game import gr2, gr2_mesh, gr2_parts
        from aoe3game.gr2_anim import Animation, Rig
        self.game = game
        self.rigs, self.figs, self.rest_scales, self.reads, self.datas = {}, {}, {}, {}, {}
        for key, rel in MODELS.items():
            data = game.granny(rel)
            root = gr2.load(data).root()
            rig = Rig.of(root)
            self.datas[key] = data
            self.rigs[key] = rig
            self.figs[key] = mgc.Figure(game, data)
            self.reads[key] = gr2_mesh.read(data)
            sc = []
            for b in root.get("Skeletons")[0].get("Bones"):
                t = b.get("Transform")
                sc.append(np.array(t["scale_shear"], float).reshape(3, 3) if int(t.get("flags") or 0) & 4
                          else np.eye(3))
            self.rest_scales[key] = sc
        self.clips, self.clip_scales, self.clip_roots = {}, {}, {}
        for name in [c for c, _m, _l in CLIPS] + list(RECOILS):
            data = game.granny(FALCONET + "falconet_" + name)
            self.clips[name] = Animation.load(data)
            self.clip_roots[name] = gr2.load(data).root()
            self.clip_scales[name] = self._scales(name)
        # the falconet's cannon: its mesh's points in each bone's frame (the scaled rest frame, as the
        # skinning puts them)
        rest = self.rest("stripped")
        p = next(q for q in gr2_parts.mesh_parts(self.datas["stripped"]) if q["name"] == "falconet")
        bones = np.array([(b or "").lower() for b in gr2_parts.triangle_bones(p)], dtype=object)
        self.cannon_local = {}
        for b in set(bones):
            if b in rest:
                v = p["positions"][np.unique(p["triangles"][bones == b])]
                self.cannon_local[b] = apply(np.linalg.inv(rest[b]), v)
        wheel = apply(rest[WHEELS["wheel_r"]], self.cannon_local[WHEELS["wheel_r"]])
        self.wheel_r = float(np.ptp(wheel[:, 1]) / 2)
        self.track = float(abs(rest[WHEELS["wheel_r"]][0, 3] - rest[AXLE][0, 3]))
        # the trail's end: the body's points farthest from the axle, their middle across, lowest
        body = apply(rest[BODY], self.cannon_local[BODY])
        ax = rest[AXLE][:3, 3]
        along = unit((body.mean(0) - ax) * [1, 0, 1])
        d = (body - ax) @ along
        end = body[d > d.max() - 0.06]
        trail = np.array([end[:, 0].mean(), end[:, 1].min(), (end @ along).max() * along[2] + ax[2] * (1 - abs(along[2]))])
        trail = ax + along * d.max()
        trail[1] = end[:, 1].min()
        trail[0] = end[:, 0].mean()
        self.trail_local = apply(np.linalg.inv(rest[BODY]), [trail])[0]
        # the barrel's breech and muzzle (the muzzle the end nearer the launch point)
        bar = apply(rest[BARREL], self.cannon_local[BARREL])
        u = unit(bar[np.argmax(bar[:, 2])] - bar[np.argmin(bar[:, 2])])
        t = bar @ u
        lo, hi = bar[t < t.min() + 0.03 * np.ptp(t)], bar[t > t.max() - 0.03 * np.ptp(t)]
        a, b = 0.5 * (lo.min(0) + lo.max(0)), 0.5 * (hi.min(0) + hi.max(0))
        launch = rest[LAUNCH][:3, 3]
        breech, muzzle = (a, b) if np.linalg.norm(b - launch) < np.linalg.norm(a - launch) else (b, a)
        self.breech_local = apply(np.linalg.inv(rest[BARREL]), [breech])[0]
        self.muzzle_local = apply(np.linalg.inv(rest[BARREL]), [muzzle])[0]
        axis = unit(muzzle - breech)
        self.barrel_length = float(np.linalg.norm(muzzle - breech))
        self.barrel_radius = float(np.max(np.linalg.norm(np.cross(bar - breech, axis), axis=1)))
        P = self.pose(REF, 0.0)
        self.trail_height = float(self.trail(P)[1])

    # -- poses

    def rest(self, model):
        rig = self.rigs[model]
        return self.worlds(model, list(rig.rest), self.rest_scales[model])

    def _scales(self, clip):
        """Each bone's scale in a clip as the runtime gives it: its track's constant curve, none for
        an empty curve, the rest's when the clip has no track for it."""
        from aoe3game.gr2_anim import Basis, Curve
        model = CLIP_MODEL[clip]
        rig = self.rigs[model]
        root = self.clip_roots[clip]
        C, _s = Basis.of(root).to(rig.basis)
        curves = {tr.get("Name").lower(): Curve.of(tr.get("ScaleShearCurve"))
                  for tr in root.get("TrackGroups")[0].get("TransformTracks")}
        out = []
        for i, n in enumerate(rig.names):
            c = curves.get(n.lower())
            if c is None:
                out.append(self.rest_scales[model][i])
            elif c.empty():
                out.append(np.eye(3))
            else:
                out.append(C @ np.asarray(c.controls[0], np.float64).reshape(3, 3) @ C.T)
        return out

    def locals_(self, clip, t):
        """[(position, quaternion)] of every bone of the clip's model at t, in the model's basis."""
        from aoe3game.gr2_anim import matrix_quat
        from aoe3game.gr2_skin import quat_matrix
        a, rig = self.clips[clip], self.rigs[CLIP_MODEL[clip]]
        c, s = a.basis.to(rig.basis)
        out = []
        for i, name in enumerate(rig.names):
            tr = a.tracks.get(name.lower())
            rp, rq = rig.rest[i]
            if tr is None:
                out.append((rp, rq))
                continue
            p, q = tr.local(t, (None, None))
            out.append((rp if p is None else s * (c @ p),
                        rq if q is None else matrix_quat(c @ quat_matrix(q) @ c.T)))
        return out

    def worlds(self, model, locs, scales):
        from aoe3game.gr2_anim import frame
        rig = self.rigs[model]
        out = []
        for i, ((p, q), S) in enumerate(zip(locs, scales)):
            m = frame(p, q)
            m[:3, :3] = m[:3, :3] @ S
            par = rig.parents[i]
            out.append(out[par] @ m if par >= 0 else m)
        return rig.by_name(out)

    def pose(self, clip, t):
        """World frames by bone name (scales included) of the clip at t."""
        return self.worlds(CLIP_MODEL[clip], self.locals_(clip, t), self.clip_scales[clip])

    # -- places on the falconet's cannon in a pose

    def trail(self, P):
        return apply(P[BODY], [self.trail_local])[0]

    def breech(self, P):
        return apply(P[BARREL], [self.breech_local])[0]

    def muzzle(self, P):
        return apply(P[BARREL], [self.muzzle_local])[0]

    def axle(self, P):
        return P[AXLE][:3, 3].copy()

    def bore_place(self, P, point):
        """(how far the point is out of the muzzle along the bore, negative inside; how far from the
        bore's axis)."""
        b, m = self.breech(P), self.muzzle(P)
        ax = unit(m - b)
        d = point - m
        along = float(d @ ax)
        return along, float(np.linalg.norm(d - along * ax))

    def across(self, P):
        """The axle's direction toward the unit's right wheel."""
        return unit(P[WHEELS["wheel_r"]][:3, 3] - P[WHEELS["wheel_l"]][:3, 3])

    def cannon_points(self, P, bone):
        return apply(P[bone], self.cannon_local[bone])

    def rammer_head(self, P):
        m = P.get("bone_plunger")
        return None if m is None else apply(rigid(m), [[0.0, RAMMER, 0.0]])[0]

    def items(self, clip, P, cannon=True):
        """The falconet's meshes posed at P (its cannon only when `cannon`), as render items."""
        from aoe3game import gr2_skin
        fig = self.figs[CLIP_MODEL[clip]]
        exact = {n: P[n.lower()] for n in fig.names if n.lower() in P}
        out = []
        for m, tex in fig.meshes:
            if not cannon and m["name"] == "falconet":
                continue
            p = gr2_skin.deform(m["file_positions"], m["vertex_bones4"], m["vertex_weights4"], m["skin_names"],
                                fig.skel, exact)
            uv = m["uvs"]
            out.append((p, None, np.stack([uv[:, 0], 1 - uv[:, 1]], 1), m["triangles"], tex, (150, 120, 90)))
        return out


# --------------------------------------------------------------------------------------------------
# The leather cannon's pieces, in game units, laid as designed (+z the muzzle's way, +x its right,
# ground y = 0)


SPIKE_HALF = 0.36     # the handspike: half its length across (units)
SPIKE_R = 0.040       # its radius
SPIKE_GRIP = 0.22     # each hand this far out from its middle
SPIKE_UP = 0.13       # its axis above the trail's end (through the trail's top) ...
SPIKE_FWD = 0.10      # ... and this far up the trail from its end


def spike_part(centre):
    """The handspike (a part, design axes): a round wooden bar across the trail, its ends bevelled."""
    prof = [(-SPIKE_HALF, 0.0), (-SPIKE_HALF, SPIKE_R * 0.85), (-SPIKE_HALF + 0.03, SPIKE_R),
            (SPIKE_HALF - 0.03, SPIKE_R), (SPIKE_HALF, SPIKE_R * 0.85), (SPIKE_HALF, 0.0)]
    bands = [("disc", "end", 0.0, 1.0), ("wrap", "wood", 0.0, 0.1), ("wrap", "wood", 0.1, 0.9),
             ("wrap", "wood", 0.9, 1.0), ("disc", "end", 1.0, 0.0)]
    q = lc.lathe(prof, bands, sides=7, smooth_deg=60.0)
    return lc.moved(q, lc.frame(origin=tuple(centre), x=(0, 0, -1), y=(0, 1, 0), z=(1, 0, 0)))


class Leather:
    def __init__(self, scale=GAME_SCALE, sides=SIDES, style="strips"):
        k = self.k = scale
        self.tex = lc.atlas(style=style)
        c = lc.mount_c_parts("game")
        s = lc.frame(scale=k)
        barrel = lc.barrel(detail="game", sides=sides)
        self.parts = {name: lc.moved(c[name], s) for name in ("body", "axle", "wheel_l", "wheel_r")}
        # the handspike across the trail's end, which he pushes the gun by (one with the body)
        self.spike_centre = lc.C_TRAIL_END * k + np.array([0.0, SPIKE_UP, SPIKE_FWD])
        self.parts["body"] = lc.merge([self.parts["body"], spike_part(self.spike_centre)])
        self.parts["barrel"] = lc.moved(barrel, s @ c["frame"])
        bf = s @ c["frame"]                                  # barrel frame with the scale k in it
        self.barrel_scaled = bf
        self.axle = c["axle_centre"] * k
        self.wheel_r = lc.C_WHEEL_R * k
        self.track = lc.C_TRACK * k
        self.wheels = {"wheel_l": self.axle + [-self.track, 0, 0], "wheel_r": self.axle + [self.track, 0, 0]}
        self.breech = apply(bf, [[0.0, 0.0, 0.0]])[0]
        self.muzzle = apply(bf, [[0.0, 0.0, lc.LENGTH]])[0]
        self.vent = apply(bf, [[0.0, lc.radius_at(lc.VENT), lc.VENT]])[0]
        self.barrel_radius = float(lc.radius_at(0.25)) * k
        self.trail = lc.C_TRAIL_END * k
        self.barrel_length = lc.LENGTH * k
        # each piece's frame in the design (rigid): what its bone's frame is when the cannon stands
        # as designed
        self.design = {"body": framed(np.eye(3), self.axle), "axle": framed(np.eye(3), self.axle),
                       "barrel": framed(bf[:3, :3] / k, bf[:3, 3])}
        for w, c_ in self.wheels.items():
            self.design[w] = framed(np.eye(3), c_)


# --------------------------------------------------------------------------------------------------
# The leather cannon solved on the falconet's motion


class Carriage:
    def __init__(self, stock, leather):
        self.s, self.l = stock, leather
        self.drop = stock.wheel_r - leather.wheel_r
        self.spin = stock.wheel_r / leather.wheel_r
        v = leather.trail - leather.axle
        self.trail_len = float(np.linalg.norm(v))
        self.trail_dir = unit(v)
        self.slide = leather.barrel_length / stock.barrel_length

    def body(self, P):
        """The body's frame (rotation, the axle's centre) in the falconet's pose P."""
        s, l = self.s, self.l
        A = s.axle(P)
        T = s.trail(P) - [0.0, s.trail_height, 0.0]
        y = l.wheel_r + (A[1] - s.wheel_r)
        h = A - T
        h[1] = 0.0
        if np.linalg.norm(h) < 1e-6:
            h = rigid(P[BODY])[:3, :3] @ np.array([0.0, 0.0, 1.0])
            h[1] = 0.0
        dh = math.sqrt(max(self.trail_len ** 2 - (y - T[1]) ** 2, 0.0))
        Ao = np.array([T[0], y, T[2]]) + unit(h) * dh
        X = s.across(P)
        R = basis(T - Ao, X) @ basis(self.trail_dir, [1.0, 0.0, 0.0]).T
        return framed(R, Ao)

    def frames(self, P, spin=None, shift=None):
        """The leather cannon's piece frames (rigid) in pose P: body, axle, barrel, the two wheels
        (turned by `spin` {wheel: radians} about the axle), and its bones' (cannon, fuse, launch
        point, wheel parents); all moved by `shift` (a shortened recoil), kept as "shift"."""
        out = self._frames(P, spin)
        d = np.zeros(3) if shift is None else np.asarray(shift, np.float64)
        for k in list(out):
            out[k] = out[k].copy()
            out[k][:3, 3] += d
        out["shift"] = d
        return out

    def _frames(self, P, spin=None):
        s, l = self.s, self.l
        B = self.body(P)
        to_world = B @ np.linalg.inv(l.design["body"])
        out = {"body": B, "axle": B.copy()}
        X = B[:3, :3] @ np.array([1.0, 0.0, 0.0])
        for w in WHEELS:
            c = apply(to_world, [l.wheels[w]])[0]
            out[WHEEL_PARENTS[w]] = framed(B[:3, :3], c)
            ang = 0.0 if spin is None else spin.get(w, 0.0)
            out[w] = framed(axis_rot(X, ang) @ B[:3, :3], c)
        # the barrel on the carriage, with the falconet barrel's motion on its own carriage
        Rel = np.linalg.inv(rigid(P[BODY])) @ rigid(P[BARREL])
        Rel0 = self.rel0
        D = np.linalg.inv(Rel0) @ Rel
        D[:3, 3] *= self.slide
        Bar = to_world @ l.design["barrel"] @ D
        out["barrel"] = Bar
        to_bar = Bar @ np.linalg.inv(l.design["barrel"])
        out[FUSE] = framed(Bar[:3, :3] @ self.fuse_rot, apply(to_bar, [l.vent])[0])
        out[LAUNCH] = framed(Bar[:3, :3] @ self.launch_rot, apply(to_bar, [l.muzzle])[0])
        return out

    def prepare(self):
        """What the frames need from the falconet's reference pose."""
        P = self.s.pose(REF, 0.0)
        self.rel0 = np.linalg.inv(rigid(P[BODY])) @ rigid(P[BARREL])
        self.fuse_rot = (np.linalg.inv(rigid(P[BARREL])) @ rigid(P[FUSE]))[:3, :3]
        self.launch_rot = (np.linalg.inv(rigid(P[BARREL])) @ rigid(P[LAUNCH]))[:3, :3]
        return self

    def wheel_angles(self, poses, loop=False):
        """{wheel: [radians per pose]}: each falconet wheel's turn about its axle, unwrapped, made
        faster by the radii's ratio (a loop rounded to whole turns)."""
        out = {}
        for w, bone in WHEELS.items():
            angs, prev = [], None
            ref = None
            for P in poses:
                rel = (np.linalg.inv(rigid(P[AXLE])) @ rigid(P[bone]))[:3, :3]
                if ref is None:
                    ref = rel
                d = ref.T @ rel
                axis_l = rigid(P[AXLE])[:3, :3].T @ self.s.across(P)
                # the angle about the axle's axis
                ang = math.atan2(float(axis_l @ np.array([d[2, 1] - d[1, 2], d[0, 2] - d[2, 0], d[1, 0] - d[0, 1]])),
                                 float(np.trace(d) - 1.0))
                if prev is not None:
                    while ang - prev > math.pi:
                        ang -= 2 * math.pi
                    while ang - prev < -math.pi:
                        ang += 2 * math.pi
                angs.append(ang)
                prev = ang
            a = np.array(angs) * self.spin
            if loop and len(a) > 1 and abs(a[-1] - a[0]) > 1e-6:
                total = a[-1] - a[0]
                whole = round(total / (2 * math.pi)) * 2 * math.pi
                a = a[0] + (a - a[0]) * (whole / total)
            out[w] = a
        return out

    # -- places on the leather cannon

    def place(self, F, piece, design_point):
        return apply(F[piece] @ np.linalg.inv(self.l.design[piece]), [design_point])[0]

    def items(self, F):
        out = []
        for piece, part in self.l.parts.items():
            q = lc.moved(part, F[piece] @ np.linalg.inv(self.l.design[piece]))
            out.append((q["positions"], q["normals"], q["uvs"], q["triangles"], self.l.tex, (150, 120, 90)))
        return out

    def counterpart(self, P, F, bone, point):
        """The leather cannon's place for a point on the falconet's cannon (world, pose P): a wheel's
        point keeps its direction from the wheel's centre, its distance scaled by the radii; a barrel's
        its share of the length from the breech and its offset scaled by the radii; the body's and
        the axle's its share of the way from the axle to the trail's end and its offset scaled."""
        s, l = self.s, self.l
        if bone in WHEELS.values() or bone in WHEEL_PARENTS.values():
            w = next(k for k in WHEELS if bone in (WHEELS[k], WHEEL_PARENTS[k]))
            c_f = P[WHEELS[w]][:3, 3]                  # the wheel's centre
            c_o = F[w][:3, 3]
            return c_o + (point - c_f) * (l.wheel_r / s.wheel_r)
        if bone == BARREL:
            b_f, m_f = s.breech(P), s.muzzle(P)
            ax = unit(m_f - b_f)
            u = (point - b_f) @ ax / s.barrel_length
            off = (point - b_f) - ((point - b_f) @ ax) * ax
            b_o = self.place(F, "barrel", l.breech)
            m_o = self.place(F, "barrel", l.muzzle)
            return b_o + u * (m_o - b_o) + off * (l.barrel_radius / s.barrel_radius)
        A_f, T_f = s.axle(P), s.trail(P)
        A_o, T_o = F["body"][:3, 3], self.place(F, "body", l.trail)
        ax = T_f - A_f
        u = (point - A_f) @ ax / (ax @ ax)
        off = (point - A_f) - u * ax
        return A_o + u * (T_o - A_o) + off * (l.wheel_r / s.wheel_r)


# --------------------------------------------------------------------------------------------------
# Contacts: where the gunner touches the falconet's cannon, and the gap to the same place of ours


def clip_poses(stock, carriage, clip, fps=30.0):
    """(times, falconet poses, leather frames) of a clip sampled at fps."""
    a = stock.clips[clip]
    n = max(2, int(round(a.duration * fps)) + 1)
    times = np.linspace(0.0, a.duration, n)
    poses = [stock.pose(clip, t) for t in times]
    spins = carriage.wheel_angles(poses, loop=clip in LOOPS)
    shifts = [None] * n
    if clip in RECOIL_CLIPS:
        # the kick shortened to the smaller gun's: the axle's travel from its first place scaled, and
        # the wheels turning as much less as they roll
        a0 = stock.axle(poses[0])
        shifts = [-(1.0 - RECOIL_SCALE) * ((stock.axle(P) - a0) * [1, 0, 1]) for P in poses]
        spins = {w: v * RECOIL_SCALE for w, v in spins.items()}
    frames = [carriage.frames(P, {w: spins[w][i] for w in WHEELS}, shifts[i]) for i, P in enumerate(poses)]
    return times, poses, frames


def contacts(stock, carriage, clip, times, poses, frames):
    """[(t, who, piece bone, falconet distance, leather gap, the hand's point, ours)] of the moments
    a hand or the rammer's head is within TOUCH of the falconet's cannon."""
    out = []
    for t, P, F in zip(times, poses, frames):
        pts = {"R hand": P[HANDS[0]][:3, 3], "L hand": P[HANDS[1]][:3, 3]}
        rh = stock.rammer_head(P)
        if rh is not None:
            pts["rammer"] = rh
        for who, q in pts.items():
            best = None
            for bone in stock.cannon_local:
                w = stock.cannon_points(P, bone)
                d = np.linalg.norm(w - q, axis=1)
                i = int(np.argmin(d))
                if best is None or d[i] < best[1]:
                    best = (bone, float(d[i]), w[i])
            if best is None or best[1] > TOUCH:
                continue
            bone, dist, on_f = best
            # a wheel's place is kept in its hub's frame, which does not turn: a hand that rolls the
            # wheel stays on its rim while the rim turns under it
            for w, wb in WHEELS.items():
                if bone == wb:
                    bone = WHEEL_PARENTS[w]
            ours = carriage.counterpart(P, F, bone, on_f)
            local = apply(np.linalg.inv(P[bone]), [on_f])[0]
            out.append((float(t), who, bone, dist, float(np.linalg.norm(ours - q)), q, ours, local))
    return out


# --------------------------------------------------------------------------------------------------
# The gunner on the leather cannon


RAMP = 0.15                     # seconds a hand takes to go onto or off the leather cannon
MERGE = 0.20                    # two touches closer than this are one
HOLD = 0.12                     # a palm this near the rammer's pole holds it
REACH = 0.97                    # an arm reaches this share of its length, no further
LEAN_MAX, DROP_MAX = 35.0, 0.30  # how far he leans (degrees) and bends his knees (units) to reach
DROP_COST = 2.5                 # bending the knees costs this much more than leaning: he leans first
POLE_SLOPE = 20.0               # degrees: the steepest the rammer slopes down into the bore
GROUNDED = 0.15                 # a rammer whose foot is this low rests on the ground: the hand follows it
UP = np.array([0.0, 1.0, 0.0])


def windows(cs, times, fps):
    """{who: [(t0, t1, bone, point in the bone's frame)]} of the contacts, touches closer than MERGE
    joined; the point is the touched place in the falconet bone's frame at the window's middle."""
    by = {}
    for t, who, bone, _d, _g, _q, _o, local in cs:
        by.setdefault((who, bone), []).append((t, local))
    out = {}
    for (who, bone), hits in by.items():
        hits.sort(key=lambda h: h[0])
        groups = [[hits[0]]]
        for h in hits[1:]:
            if h[0] - groups[-1][-1][0] <= MERGE + 1e-6:
                groups[-1].append(h)
            else:
                groups.append([h])
        for g in groups:
            mid = g[len(g) // 2]
            out.setdefault(who, []).append((g[0][0], g[-1][0], bone, mid[1]))
    return out


def weight(t, t0, t1, length, loop):
    """1 inside [t0, t1], easing to 0 over RAMP outside it (round the seam of a loop)."""
    def d(a, b):
        x = a - b
        if loop:
            x = (x + length / 2) % length - length / 2
        return x
    if t0 - 1e-9 <= t <= t1 + 1e-9:
        return 1.0
    gap = min(abs(d(t, t0)), abs(d(t, t1)))
    u = max(0.0, 1.0 - gap / RAMP)
    return u * u * (3 - 2 * u)


def smooth_series(v, fps, loop, hold=0.2, sigma=0.08):
    """A per-frame series made smooth and not lower than itself near its peaks: a running maximum
    over `hold` seconds, then a Gaussian of `sigma` seconds (round the seam of a loop)."""
    v = np.asarray(v, np.float64)
    n = len(v)
    if n < 3:
        return v
    h = max(1, int(round(hold * fps)))
    s = max(1, int(round(sigma * fps)))
    idx = np.arange(n)
    if loop:
        body = v[:-1]
        m = len(body)
        mx = np.array([body[(i + np.arange(-h, h + 1)) % m].max() for i in range(m)])
        k = np.exp(-0.5 * (np.arange(-3 * s, 3 * s + 1) / s) ** 2)
        k /= k.sum()
        sm = np.array([(mx[(i + np.arange(-3 * s, 3 * s + 1)) % m] * k).sum() for i in range(m)])
        return np.r_[sm, sm[:1]]
    mx = np.array([v[max(0, i - h):i + h + 1].max() for i in idx])
    k = np.exp(-0.5 * (np.arange(-3 * s, 3 * s + 1) / s) ** 2)
    k /= k.sum()
    pad = np.r_[np.full(3 * s, mx[0]), mx, np.full(3 * s, mx[-1])]
    return np.convolve(pad, k, mode="valid")


class Gunner:
    """The falconet's gunner moved onto the leather cannon: where he stands and steps warped with the
    cannon (the trail's end where it is, the space from the trail to the axle and from the axle to
    the muzzle shrunk to the leather cannon's, the space beyond each kept), his feet planted on the
    warped places; his hands on the leather cannon's counterpart of each place they touch, the rammer
    in the leather barrel's bore; leaning and bending his knees as much as he must to reach."""

    def __init__(self, stock, carriage):
        import make_pray as mp
        self.mp = mp
        self.s, self.c = stock, carriage
        self.bodies = {}
        for model in MODELS:
            read = stock.reads[model]
            mesh = next(m for m in read["meshes"] if m["name"] == "gunner")
            base = stock.pose(REF, 0.0) if model == "stripped" else stock.pose("idle", 0.0)
            self.bodies[model] = mp.Body(stock.rigs[model], {"mesh": mesh, "skel": read["skeletons"][0]}, base)
        # the falconet's wheels' outer faces across, and the leather's
        rest = stock.rest("stripped")
        wr = apply(rest[WHEELS["wheel_r"]], stock.cannon_local[WHEELS["wheel_r"]])
        self.x_f = float(np.abs(wr[:, 0] - rest[AXLE][0, 3]).max())
        self.x_o = carriage.l.track + 0.06 * carriage.l.k / 2

    # -- the warp of the ground plan

    def plan(self, P, F):
        s, l = self.s, self.c.l
        T = s.trail(P)
        A_f = s.axle(P)
        f = (A_f - T) * [1, 0, 1]
        if np.linalg.norm(f) < 1e-6:
            f = rigid(P[BODY])[:3, :3] @ np.array([0.0, 0.0, 1.0]) * [1, 0, 1]
        f = unit(f)
        x = np.cross(UP, f)
        sh = F.get("shift", np.zeros(3))
        A_o = F["body"][:3, 3] - sh                  # the plan as unshortened: his own kick is shortened apart
        m_f = s.muzzle(P)
        m_o = self.c.place(F, "barrel", l.muzzle) - sh
        return dict(T=T, f=f, x=x, za_f=(A_f - T) @ f, za_o=(A_o - T) @ f, zm_f=(m_f - T) @ f,
                    zm_o=(m_o - T) @ f, shift=np.zeros(3))

    def warp(self, g, p):
        """A point of the falconet's ground plan on the leather cannon's: warped, then moved with the
        shortened kick."""
        return self._warp(g, p) + g["shift"]

    def _warp(self, g, p):
        p = np.asarray(p, np.float64)
        d = p - g["T"]
        z, x = d @ g["f"], d @ g["x"]
        za_f, za_o, zm_f, zm_o = g["za_f"], g["za_o"], g["zm_f"], g["zm_o"]
        if z <= 0:
            z2 = z
        elif z <= za_f:
            z2 = z * za_o / max(za_f, 1e-6)
        elif z <= zm_f:
            z2 = za_o + (z - za_f) * (zm_o - za_o) / max(zm_f - za_f, 1e-6)
        else:
            z2 = z - zm_f + zm_o
        ax = abs(x)
        x2 = ax * self.x_o / self.x_f if ax <= self.x_f else ax - self.x_f + self.x_o
        x2 = math.copysign(x2, x)
        return p + g["f"] * (z2 - z) + g["x"] * (x2 - x)

    # -- a clip

    def adapt(self, clip, times, poses, frames, cs):
        """(new poses, report) of the clip: every frame's world frames with the gunner moved, the
        leather cannon's bones in, the rammer carried."""
        s, mp = self.s, self.mp
        model = CLIP_MODEL[clip]
        rig = s.rigs[model]
        body = self.bodies[model]
        n = len(times)
        length = s.clips[clip].duration
        loop = clip in LOOPS
        fps = (n - 1) / max(length, 1e-9)
        # each frame's touch of each hand and of the rammer's head on the barrel (from the contacts)
        touch = {"r": [None] * n, "l": [None] * n, "bore": [None] * n}
        index = {round(float(t), 6): i for i, t in enumerate(times)}
        for t, who, bone, _d, _g, _q, _o, local in cs:
            i = index.get(round(float(t), 6))
            if i is None:
                continue
            key = {"R hand": "r", "L hand": "l"}.get(who)
            if key is not None:
                touch[key][i] = (bone, local)
        # the rammer's head in the bore: near the barrel's axis between its breech and a little out of
        # its muzzle (deep in the bore it is far from the barrel's mesh: measured on the axis)
        for i, P in enumerate(poses):
            head = s.rammer_head(P)
            if head is None:
                continue
            depth, off = s.bore_place(P, head)
            if off < BORE_NEAR and -s.barrel_length <= depth <= BORE_OUT:
                touch["bore"][i] = (BARREL, depth)
        # a hand rests on the cannon only where it keeps still on it: one passing by is left alone
        for side in ("r", "l"):
            touch[side] = resting(touch[side], poses, body, side, fps)
        # standing upright in the idles: a hand that rested on the low wheel hangs loose instead
        loose = {}
        if clip in UPRIGHT:
            for side in ("r", "l"):
                on = [m if (m is not None and m[0] in WHEEL_PARENTS.values()) else None for m in touch[side]]
                if any(m is not None for m in on):
                    loose[side] = [w for w, _j in frame_weights(on, times, loop)]
                    touch[side] = [None if o is not None else m for o, m in zip(on, touch[side])]
        weights = {k: frame_weights(v, times, loop) for k, v in touch.items()}
        if not any(m is not None for v in touch.values() for m in v):
            # he never touches the cannon (limbered, the horse pulling it; or standing by it): he stays
            # as he is, an arm that rested on the wheel hanging loose
            out = []
            for i, (P, F) in enumerate(zip(poses, frames)):
                R = dict(P)
                dr = (self.warp(self.plan(P, F), P["bip01 pelvis"][:3, 3]) - P["bip01 pelvis"][:3, 3]) * [1, 0, 1] \
                    if loose else np.zeros(3)
                if loose:
                    R = mp.translate(R, rig, "bip01", dr)
                    if "bone_plunger" in R:
                        R = mp.translate(R, rig, "bone_plunger", dr)
                self._cannon_bones(R, F)
                out.append(R)
            out = self._loose(out, clip, times, loose, rig)
            return out, {"lean": 0.0, "drop": 0.0, "miss": 0.0, "windows": {}, "held": {}, "gunner": bool(loose),
                         "loose": {k: float(max(v)) for k, v in loose.items()}}
        # with a shortened kick he follows the gun as much less: each of his points' travel along the
        # kick from where it was at the clip's start scaled (a planted foot stays planted)
        kick = None
        if clip in RECOIL_CLIPS:
            a0 = s.axle(poses[0])
            far = max(poses, key=lambda P: np.linalg.norm((s.axle(P) - a0) * [1, 0, 1]))
            d = (s.axle(far) - a0) * [1, 0, 1]
            if np.linalg.norm(d) > 1e-6:
                kick = unit(d)

        def kicked(p, p0):
            if kick is None:
                return np.zeros(3)
            return -(1.0 - RECOIL_SCALE) * float((np.asarray(p) - np.asarray(p0)) @ kick) * kick
        pel0 = poses[0]["bip01 pelvis"][:3, 3]
        # 1. where he stands: his root, and the rammer with him, warped; the feet later
        moved, plans, shifts, bends = [], [], [], []
        for P, F in zip(poses, frames):
            g = self.plan(P, F)
            plans.append(g)
            pel = P["bip01 pelvis"][:3, 3]
            dr = (self.warp(g, pel) - pel) * [1, 0, 1] + kicked(pel, pel0)
            shifts.append(dr)
            Q = mp.translate(dict(P), rig, "bip01", dr)
            if "bone_plunger" in Q:
                Q = mp.translate(Q, rig, "bone_plunger", dr)
            moved.append(Q)
            bends.append(bend_normals(P))
        bends = fill_bends(bends, bend_normals(body.base, minimum=0.0))
        poles = fill_poles([limb_poles(P) for P in poses], limb_poles(body.base, minimum=0.0))
        # a knee points the way its foot does (steady where the stock leg is nearly straight)
        for P, pl in zip(poses, poles):
            for side in ("l", "r"):
                f = P[LEGS[side][2]]
                d = (apply(f, [body.toe_local[side]])[0] - apply(f, [body.heel_local[side]])[0]) * [1, 0, 1]
                if np.linalg.norm(d) > 1e-6:
                    pl[LEGS[side][0]] = unit(d) + 0.3 * UP
        # 2. what each hand must reach, frame by frame (a hand resting on the cannon keeps to it: the
        # rammer does not pull it away)
        targets, resting_on, on_wheel = [], [], {}
        for i, (P, F) in enumerate(zip(poses, frames)):
            tg = {}
            for side in ("r", "l"):
                w, j = weights[side][i]
                if w <= 0:
                    continue
                bone, local = touch[side][j]
                on_f = apply(P[bone], [local])[0]
                hand = P[ARMS[side][2]]
                palm = apply(hand, [body.palm_local[side]])[0]
                ours = self.c.counterpart(P, F, bone, on_f)
                tg[side] = (w, ours + (palm - on_f), hand[:3, :3].copy())
                if bone in WHEEL_PARENTS.values():
                    on_wheel.setdefault(i, set()).add(side)
            targets.append(tg)
            resting_on.append({side: w for side, (w, _p, _r) in tg.items()})
        # the rammer: in the bore, resting on the ground, or carried
        ram = self._rammer(times, poses, frames, shifts, touch, weights, body, loop)
        for i, r in enumerate(ram):
            if r is None:
                continue
            for side, hand_world, w in r["drive"]:
                if w <= 0 or (side in targets[i] and targets[i][side][0] >= w):
                    continue
                palm = apply(hand_world, [body.palm_local[side]])[0]
                targets[i][side] = (w, palm, hand_world[:3, :3].copy())
        # 3. how far, and which way, he leans and bends to reach: then smoothed
        lean, drop, ways = [], [], []
        for Q, tg in zip(moved, targets):
            way = self._way(Q, tg)
            a, b = self._fit(Q, rig, body, tg, way)
            lean.append(a)
            drop.append(b)
            ways.append(way)
        # smoothed lightly: a lean held over the frames around a need folds the arm in the frames that
        # do not need it
        lean = smooth_series(lean, fps, loop, hold=0.03, sigma=0.06)
        drop = smooth_series(drop, fps, loop, hold=0.03, sigma=0.06)
        ways = smooth_ways(ways, fps, loop)
        # where each foot goes: the warp's shift, held while the stock foot is planted (the warp moves
        # with the cannon: a planted foot must not slide with it), eased back after
        foot_shift = {}
        for side in ("l", "r"):
            foot = LEGS[side][2]
            toes = np.array([apply(P[foot], [body.toe_local[side]])[0] for P in poses])
            raw = np.array([(self.warp(g, t_) - t_) * [1, 0, 1] + kicked(t_, toes[0]) for g, t_ in zip(plans, toes)])
            foot_shift[side] = planted_shifts(toes, raw, fps)
        # 4. the poses
        out, miss = [], 0.0
        for i, (P, F, Q, tg, g) in enumerate(zip(poses, frames, moved, targets, plans)):
            R = self._lean_drop(Q, rig, ways[i], lean[i], drop[i])
            # feet on the warped places, the knees bent as the stock clip bends them
            for side in ("l", "r"):
                thigh, calf, foot = LEGS[side]
                f0 = P[foot]
                ankle = f0[:3, 3] + foot_shift[side][i]
                # never beyond the leg's reach: a straight leg turns over
                hip = R[thigh][:3, 3]
                leg = np.linalg.norm(R[calf][:3, 3] - hip) + np.linalg.norm(R[foot][:3, 3] - R[calf][:3, 3])
                far = np.linalg.norm(ankle - hip)
                if far > LEG_REACH * leg:
                    ankle = hip + (ankle - hip) * (LEG_REACH * leg / far)
                knee = poles[i].get(thigh)
                if knee is None:
                    knee = R[calf][:3, 3] - 0.5 * (R[thigh][:3, 3] + R[foot][:3, 3])
                R = mp.two_bone_ik(R, rig, thigh, calf, foot, ankle, knee, body.hinge[thigh], body.hinge[calf],
                                   end_frame=f0[:3, :3], bend_normal=bends[i].get(thigh))
            r = ram[i]
            # the hands on what they reach, the elbows bent as the stock clip bends them
            for side, (w, palm, rot) in tg.items():
                pl_i = poles[i]
                if side in on_wheel.get(i, ()):
                    # rolling a low wheel by its rim: the elbow out to his side and a little down (the
                    # stock elbow follows the falconet's tall wheel, and swings round on the small one)
                    across = unit(R["bip01 r upperarm"][:3, 3] - R["bip01 l upperarm"][:3, 3])
                    out_way = (across if side == "r" else -across) - 0.5 * UP
                    chest = rigid(R["bip01 spine1"])[:3, :3]
                    stock_way = chest @ pl_i[ARMS[side][0]] if ARMS[side][0] in pl_i else out_way
                    pl_i = dict(pl_i)
                    pl_i[ARMS[side][0]] = chest.T @ unit(stock_way * (1 - w) + unit(out_way) * w)
                R, m = self._hand(R, rig, body, side, w, palm, rot, bends[i], pl_i)
                if w > 0.99:
                    miss = max(miss, m)
            # the rammer: between the hand that carries it and where it is driven to; the other
            # hand that holds it back on it
            if r is not None:
                pl = r["fixed"]
                if r["carry"] is not None:
                    side, rel = r["carry"]
                    follow = R[ARMS[side][2]] @ rel
                    pl = follow if pl is None else blend_frames(follow, pl, r["w"])
                if pl is not None:
                    R = mp.set_frame(R, rig, "bone_plunger", pl)
                    for side, rel in r["held"]:
                        if r["carry"] is not None and side == r["carry"][0] and r["w"] <= 0:
                            continue
                        if resting_on[i].get(side, 0.0) >= max(r["w"], 1e-6):
                            continue
                        hw = rigid(pl) @ np.linalg.inv(rel)
                        palm = apply(hw, [body.palm_local[side]])[0]
                        R, _m = self._hand(R, rig, body, side, 1.0, palm, hw[:3, :3], bends[i], poles[i])
            self._cannon_bones(R, F)
            out.append(R)
        out = self._loose(out, clip, times, loose, rig)
        # no arm whips round between two frames (make_gun_camel.limit_rates, as the zamburak's)
        import make_gun_camel as mgc
        out = mgc.limit_rates(rig, out, ARM_RATE, fps, ARM_TURN_BONES)
        return out, {"lean": float(np.max(lean)), "drop": float(np.max(drop)), "miss": miss,
                     "windows": runs(touch, times), "held": held_runs(ram, times, resting_on), "gunner": True}

    def _loose(self, poses, clip, times, loose, rig):
        """The poses with each arm of `loose` ({side: weight per frame}) turned toward the stock
        limbered idle's (LOOSE_ARM: his right arm hanging by his side), joint by joint, as much as its
        weight; the idle's cycle fitted to the clip's length (whole cycles, so a loop stays one)."""
        if not loose:
            return poses
        from aoe3game.gr2_pose import set_frame
        s = self.s
        src = s.clips[LOOSE_ARM]
        src_names = {n.lower(): i for i, n in enumerate(s.rigs[CLIP_MODEL[LOOSE_ARM]].names)}
        L = s.clips[clip].duration
        cycles = max(1, int(round(L / src.duration)))
        out = []
        for i, (t, P) in enumerate(zip(times, poses)):
            R = dict(P)
            ts = (t / L * cycles % 1.0) * src.duration if L > 0 else 0.0
            locs = s.locals_(LOOSE_ARM, ts)
            for side, ws in loose.items():
                w = ws[i]
                if w <= 0:
                    continue
                for bone in (f"bip01 {side} clavicle",) + ARMS[side]:
                    j = rig.index[bone]
                    parent = R[rig.names[rig.parents[j]].lower()]
                    cur = rigid(np.linalg.inv(parent) @ R[bone])
                    from aoe3game.gr2_skin import quat_matrix
                    want = quat_matrix(locs[src_names[bone]][1])
                    new = framed(slerp_rot(cur[:3, :3], want, w), cur[:3, 3])
                    R = set_frame(R, rig, bone, parent @ new)
            out.append(R)
        return out

    @staticmethod
    def _cannon_bones(R, F):
        """R with the leather cannon's bones on its piece frames F."""
        for piece, bone in (("axle", AXLE), ("body", BODY), ("barrel", BARREL)):
            R[bone] = F[piece]
        for w, bone in WHEELS.items():
            R[bone] = F[w]
            R[WHEEL_PARENTS[w]] = F[WHEEL_PARENTS[w]]
        R[FUSE], R[LAUNCH] = F[FUSE], F[LAUNCH]

    def _hand(self, R, rig, body, side, w, palm, rot, bends, poles):
        """R with the palm of `side` moved `w` of the way to `palm`, turned toward `rot`; the elbow
        toward where the stock clip's points (turned as the chest is turned)."""
        up, fore, hand = ARMS[side]
        cur = apply(R[hand], [body.palm_local[side]])[0]
        goal = cur + w * (np.asarray(palm) - cur)
        rot_goal = slerp_rot(R[hand][:3, :3], rot, w)
        wrist = goal - rot_goal @ body.palm_local[side]
        pole = poles.get(up)
        if pole is None:
            pole = R[fore][:3, 3] - 0.5 * (R[up][:3, 3] + R[hand][:3, 3])
        else:
            # the stock elbow's way in the chest's frame, carried by the chest as it leans
            spine = rigid(R["bip01 spine1"])[:3, :3]
            pole = spine @ pole
        R = self.mp.two_bone_ik(R, rig, up, fore, hand, wrist, pole, body.hinge[up], body.hinge[fore],
                                end_frame=rot_goal, bend_normal=bends.get(up))
        got = apply(R[hand], [body.palm_local[side]])[0]
        return R, float(np.linalg.norm(got - goal))

    def _rammer(self, times, poses, frames, shifts, touch, weights, body, loop):
        """Per frame: None (no rammer), or {"fixed": its frame where it is driven to (None when a
        hand only carries it), "w": how much it is driven, "carry": (side, hand-to-rammer frame) of
        the hand that carries it, "held": [(side, hand-to-rammer)], "drive": [(side, hand frame,
        weight)] for the hands it pulls to itself}. In the bore: its head in the leather barrel's
        bore, its pole aimed there from the hand nearer its foot (a low gun is rammed with the pole
        sloping down). Resting on the ground: it stays where it is, moved with him."""
        n = len(times)
        info = []
        for i, (P, F) in enumerate(zip(poses, frames)):
            if "bone_plunger" not in P:
                info.append(None)
                continue
            pl = rigid(P["bone_plunger"])
            base, head = pl[:3, 3], apply(pl, [[0.0, RAMMER, 0.0]])[0]
            held, palms = [], []
            for side in ("r", "l"):
                hand = P[ARMS[side][2]]
                palm = apply(hand, [body.palm_local[side]])[0]
                u = np.clip((palm - base) @ (head - base) / (RAMMER ** 2), 0, 1)
                if np.linalg.norm(base + u * (head - base) - palm) < HOLD:
                    held.append((side, np.linalg.inv(rigid(hand)) @ pl))
                    palms.append((u, side, palm))
            info.append(dict(pl=pl, base=base, head=head, held=held, palms=palms,
                             ground=bool(held) and base[1] < GROUNDED))
        ground_w = frame_weights([("g", None) if (x is not None and x["ground"]) else None for x in info], times, loop)
        out = []
        last_carry, age = None, 0
        for i, (P, F, x) in enumerate(zip(poses, frames, info)):
            if x is None:
                out.append(None)
                continue
            pl, base, head = x["pl"], x["base"], x["head"]
            moved = framed(pl[:3, :3], base + shifts[i])
            carry = None
            foot_hand = min(x["palms"], key=lambda q: q[0]) if x["palms"] else None   # the hand nearer its foot
            if foot_hand is not None:
                # the hand that carried it last keeps it while it still holds it (no jump from hand to hand)
                side = last_carry[0] if last_carry and any(s_ == last_carry[0] for s_, _r in x["held"]) else foot_hand[1]
                carry = next((s_, rel) for s_, rel in x["held"] if s_ == side)
                last_carry, age = carry, 0
            elif last_carry is not None and age < LOST_GRIP:
                # the stock palm left the pole for a frame or two: it still carries it
                carry, age = last_carry, age + 1
            else:
                last_carry = None
            wb, jb = weights["bore"][i]
            wg = ground_w[i][0]
            fixed, w = None, 0.0
            if wb > 0 and x["palms"]:
                # the head as deep in the leather bore as in the falconet's, for the barrels' lengths;
                # keep the pole strictly collinear with the barrel's bore axis (-ax_o) so the shaft
                # slides straight through the muzzle without clipping out the barrel walls
                depth, _off = self.s.bore_place(P, head)
                muzzle_o = self.c.place(F, "barrel", self.c.l.muzzle)
                ax_o = unit(muzzle_o - self.c.place(F, "barrel", self.c.l.breech))
                target = muzzle_o + ax_o * (depth * self.c.slide if depth < 0 else depth)
                d = -ax_o
                rot = rotation_between(unit(head - base), d) @ pl[:3, :3]
                fixed, w = blend_frames(moved, framed(rot, target - d * RAMMER), wb), max(wb, wg)
            elif wg > 0:
                fixed, w = moved, wg
            if carry is None and fixed is None:
                fixed, w = moved, 1.0                         # nobody holds it: it stays, moved with him
            drive = [(side, fixed @ np.linalg.inv(rel), w) for side, rel in x["held"]] if fixed is not None else []
            out.append({"fixed": fixed, "w": w, "carry": carry, "held": x["held"], "drive": drive})
        return out

    def _way(self, Q, tg):
        """The level direction he leans toward: to the middle of what his hands reach."""
        if not tg:
            return None
        pts = [palm for _w, palm, _r in tg.values()]
        d = (np.mean(pts, 0) - Q["bip01 spine"][:3, 3]) * [1, 0, 1]
        return unit(d) if np.linalg.norm(d) > 1e-6 else None

    def _fit(self, Q, rig, body, tg, way):
        """(lean degrees, drop) the fewest that let every hand reach its goal."""
        if not tg:
            return 0.0, 0.0

        def short(lean, drop):
            R = self._lean_drop(Q, rig, way, lean, drop)
            worst = -1.0
            for side, (w, palm, rot) in tg.items():
                if w <= 0:
                    continue
                up, fore, hand = ARMS[side]
                L = np.linalg.norm(R[fore][:3, 3] - R[up][:3, 3]) + np.linalg.norm(R[hand][:3, 3] - R[fore][:3, 3])
                cur = apply(R[hand], [body.palm_local[side]])[0]
                goal = cur + w * (palm - cur)
                wrist = goal - rot @ body.palm_local[side]
                worst = max(worst, np.linalg.norm(wrist - R[up][:3, 3]) - REACH * L)
            return worst
        if short(0.0, 0.0) <= 0:
            return 0.0, 0.0
        best = None
        for lean in np.arange(0.0, LEAN_MAX + 1e-6, 5.0):
            for drop in np.arange(0.0, DROP_MAX + 1e-6, 0.05):
                if short(lean, drop) <= 0:
                    cost = lean / LEAN_MAX + DROP_COST * drop / DROP_MAX
                    if best is None or cost < best[0]:
                        best = (cost, lean, drop)
                    break
        return (LEAN_MAX, DROP_MAX) if best is None else (best[1], best[2])

    def _lean_drop(self, Q, rig, way, lean, drop):
        mp = self.mp
        R = dict(Q)
        if drop > 0:
            R = mp.translate(R, rig, "bip01", np.array([0.0, -drop, 0.0]))
        if lean > 0 and way is not None and np.linalg.norm(way) > 1e-6:
            axis = np.cross(UP, unit(way))
            R = mp.transform_branch(R, rig, "bip01 spine", mp.about(R["bip01 spine"][:3, 3],
                                                                    axis_rot(axis, math.radians(lean))))
        return R


def frame_weights(marks, times, loop):
    """[(weight, index of the nearest marked frame)] per frame: 1 on a marked frame (and on a gap of
    two frames or less between two), easing to 0 over RAMP seconds away from the nearest one (round
    the seam of a loop); (0, -1) where none is near."""
    n = len(times)
    on = [i for i, m in enumerate(marks) if m is not None]
    if not on:
        return [(0.0, -1)] * n
    length = times[-1] - times[0]
    out = []
    for i in range(n):
        best = None
        for j in on:
            d = abs(times[i] - times[j])
            if loop and length > 0:
                d = min(d, length - d)
            if best is None or d < best[0]:
                best = (d, j)
        d, j = best
        step = times[1] - times[0] if n > 1 else 1.0
        if d <= 2.01 * step and marks[i] is None:
            # a short gap between two marks: filled
            before = any(abs(times[i] - times[k]) <= 2.01 * step and times[k] < times[i] for k in on)
            after = any(abs(times[i] - times[k]) <= 2.01 * step and times[k] > times[i] for k in on)
            if before and after:
                out.append((1.0, j))
                continue
        u = max(0.0, 1.0 - d / RAMP)
        out.append((u * u * (3 - 2 * u), j))
    return out


def bend_normals(P, minimum=8.0):
    """{upper bone: the normal of its limb's plane in its own frame} where the limb is bent more than
    `minimum` degrees in pose P (cross(upper, middle)): two-bone IK then bends it the same way."""
    out = {}
    for up, fore, hand in list(ARMS.values()) + list(LEGS.values()):
        a, b, c = P[up][:3, 3], P[fore][:3, 3], P[hand][:3, 3]
        nrm = np.cross(b - a, c - b)
        if np.linalg.norm(nrm) < 1e-9:
            continue
        ang = math.degrees(math.acos(np.clip(unit(b - a) @ unit(c - b), -1, 1)))
        if ang > minimum:               # a small bend flips its plane easily: only a clear one
            out[up] = rigid(P[up])[:3, :3].T @ unit(nrm)
    return out


def limb_poles(P, minimum=8.0):
    """{upper bone: the way its middle joint points} where the limb is bent in pose P: an elbow's in
    the chest's frame (it leans with the chest), a knee's in the world's."""
    out = {}
    chest = rigid(P["bip01 spine1"])[:3, :3]
    for up, fore, hand in list(ARMS.values()) + list(LEGS.values()):
        a, b, c = P[up][:3, 3], P[fore][:3, 3], P[hand][:3, 3]
        ang = math.degrees(math.acos(np.clip(unit(b - a) @ unit(c - b), -1, 1)))
        d = b - 0.5 * (a + c)
        if ang > minimum and np.linalg.norm(d) > 1e-6:
            out[up] = chest.T @ unit(d) if up in (x[0] for x in ARMS.values()) else unit(d)
    return out


def fill_poles(poles, base):
    return fill_bends(poles, base)


def fill_bends(bends, base):
    """Each frame's bend normals, a limb nearly straight in a frame taking the nearest frame's (in
    its own frame, the plane a limb bends in stays put), else the base pose's."""
    n = len(bends)
    # a plane that turns over from one frame to the next (a limb nearly straight in the stock clip,
    # its plane noise) keeps the one before
    bends = [dict(b) for b in bends]
    for limb in [x[0] for x in list(ARMS.values()) + list(LEGS.values())]:
        last = base.get(limb)
        for b in bends:
            if limb not in b:
                continue
            if last is not None and float(b[limb] @ last) < 0.3:
                b[limb] = last
            last = b[limb]
    out = []
    for i in range(n):
        d = dict(bends[i])
        for limb in [x[0] for x in list(ARMS.values()) + list(LEGS.values())]:
            if limb in d:
                continue
            for k in range(1, n):
                for j in (i - k, i + k):
                    if 0 <= j < n and limb in bends[j]:
                        d[limb] = bends[j][limb]
                        break
                if limb in d:
                    break
            if limb not in d and limb in base:
                d[limb] = base[limb]
        out.append(d)
    return out


PLANT_SPEED, PLANT_HEIGHT = 0.30, 0.15   # a stock toe this slow (units/s) and this low is planted
LEG_REACH = 0.985               # a leg reaches this share of its length, no further
LOST_GRIP = 6                   # frames a hand keeps carrying the rammer after the stock palm leaves the pole
ARM_RATE = 1350.0               # degrees a second: the fastest an arm bone turns against its parent
ARM_TURN_BONES = tuple(f"bip01 {s} {b}" for s in ("l", "r") for b in ("clavicle", "upperarm", "forearm", "hand"))
SEAM_DRIFT = 0.05               # a loop whose track ends farther than this from its start travels: left as is


def planted_shifts(toes, raw, fps):
    """Each frame's shift of a foot: `raw` (the warp's), but held at its first value through each run
    of frames the stock toe is planted, then eased back to `raw` over RAMP seconds."""
    n = len(toes)
    vel = np.r_[np.linalg.norm(np.diff(toes, axis=0), axis=1) * fps, 0.0]
    planted = (vel < PLANT_SPEED) & (toes[:, 1] < PLANT_HEIGHT)
    out = raw.copy()
    i = 0
    ease = max(1, int(round(RAMP * fps)))
    while i < n:
        if not planted[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and planted[j + 1]:
            j += 1
        out[i:j + 1] = raw[i]
        for k in range(1, ease + 1):
            if j + k >= n or planted[j + k]:
                break
            u = k / (ease + 1)
            u = u * u * (3 - 2 * u)
            out[j + k] = raw[i] * (1 - u) + raw[j + k] * u
        i = j + 1
    return out


V_REST = 0.6                    # units a second: a palm slower than this on the touched part rests on it
MIN_REST = 0.20                 # seconds: the shortest rest that counts


def resting(marks, poses, body, side, fps):
    """`marks` (per frame (bone, point in the bone's frame) or None) kept only where the stock palm
    rests on the touched place: it moves slower than V_REST against it, for MIN_REST or longer."""
    n = len(marks)
    still = [False] * n
    hand = ARMS[side][2]
    for i, m in enumerate(marks):
        if m is None:
            continue
        bone, local = m
        j = i + 1 if i + 1 < n else i - 1
        if j < 0:
            continue
        palm_i = apply(poses[i][hand], [body.palm_local[side]])[0]
        palm_j = apply(poses[j][hand], [body.palm_local[side]])[0]
        pt_i = apply(poses[i][bone], [local])[0]
        pt_j = apply(poses[j][bone], [local])[0]
        v = np.linalg.norm((palm_j - palm_i) - (pt_j - pt_i)) * fps
        # a hand on a wheel rolls it (its palm going round with the rim): it is on the wheel however
        # it moves on it
        still[i] = v < V_REST or bone in WHEEL_PARENTS.values()
    out = [None] * n
    i = 0
    while i < n:
        if not still[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and still[j + 1] and marks[j + 1][0] == marks[i][0]:
            j += 1
        if (j - i) / fps >= MIN_REST - 1e-6:
            for k in range(i, j + 1):
                out[k] = marks[k]
        i = j + 1
    return out


def smooth_seam(pos, quats, k=4):
    """A looped track's frames next to the seam (k each side) drawn again as a Catmull-Rom curve
    through the frames beyond them, round the seam: the stock curves' ends, clamped by the reader
    (docs/animation-rules.md), leave a kink there that the game, padding them, does not show."""
    pos = np.array(pos, np.float64)
    quats = np.array(quats, np.float64)
    n = len(pos)
    m = n - 1                                   # the last frame is the first again
    if m < 2 * k + 6:
        return pos, quats

    def cr(p0, p1, p2, p3, u):
        return 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                      + (-p0 + 3 * p1 - 3 * p2 + p3) * u ** 3)
    a, b = m - k - 1, m + k + 1                 # the last good frame and the first good one (unrolled)
    for arr, is_q in ((pos, False), (quats, True)):
        s = arr[:m].copy()
        p0, p1, p2, p3 = s[(a - 1) % m], s[a % m], s[b % m], s[(b + 1) % m]
        if is_q:
            p0, p2, p3 = (q if q @ p1 >= 0 else -q for q in (p0, p2, p3))
        for j in range(a + 1, b):
            v = cr(p0, p1, p2, p3, (j - a) / (b - a))
            if is_q:
                v = v / np.linalg.norm(v)
            arr[j % m] = v
        arr[m] = arr[0]
    return pos, quats


def close_loop(pos, quats):
    """A looped track whose last key is its first again: the difference spread evenly over the clip."""
    from aoe3game.gr2_anim import matrix_quat
    from aoe3game.gr2_skin import quat_matrix
    pos = np.array(pos, np.float64)
    quats = np.array(quats, np.float64)
    n = len(pos)
    if n < 3:
        return pos, quats
    u = np.linspace(0.0, 1.0, n)[:, None]
    pos = pos - u * (pos[-1] - pos[0])
    last, first = quat_matrix(quats[-1]), quat_matrix(quats[0])
    fix = last.T @ first                       # in the bone's own frame: last @ fix = first
    ang = math.acos(np.clip((np.trace(fix) - 1) / 2, -1, 1))
    if ang > 1e-6:
        axis = unit([fix[2, 1] - fix[1, 2], fix[0, 2] - fix[2, 0], fix[1, 0] - fix[0, 1]])
        quats = np.array([matrix_quat(quat_matrix(q) @ axis_rot(axis, ang * k / (n - 1))) for k, q in enumerate(quats)])
    return pos, quats


def smooth_ways(ways, fps, loop, sigma=0.12):
    """Directions per frame (None where there is none) filled from the nearest and smoothed."""
    n = len(ways)
    have = [i for i, w in enumerate(ways) if w is not None]
    if not have:
        return [None] * n
    filled = np.array([ways[min(have, key=lambda j: abs(j - i))] for i in range(n)], np.float64)
    s = max(1, int(round(sigma * fps)))
    k = np.exp(-0.5 * (np.arange(-3 * s, 3 * s + 1) / s) ** 2)
    out = []
    for i in range(n):
        idx = i + np.arange(-3 * s, 3 * s + 1)
        idx = idx % (n - 1 if loop and n > 1 else n) if loop else np.clip(idx, 0, n - 1)
        v = (filled[idx] * k[:, None]).sum(0)
        out.append(unit(v) if np.linalg.norm(v) > 1e-9 else filled[i])
    return out


def runs(touch, times):
    """{who: [(t0, t1, bone)]}: each run of frames a hand (or the rammer's head) touches one part."""
    out = {}
    names = {"r": "R hand", "l": "L hand", "bore": "rammer"}
    for key, marks in touch.items():
        cur = None
        for i, m in enumerate(marks):
            bone = m[0] if m is not None else None
            if cur is not None and bone == cur[2]:
                cur[1] = float(times[i])
                continue
            if cur is not None:
                out.setdefault(names[key], []).append(tuple(cur))
            cur = [float(times[i]), float(times[i]), bone] if bone is not None else None
        if cur is not None:
            out.setdefault(names[key], []).append(tuple(cur))
    return out


def held_runs(ram, times, resting_on=None, slide=0.03):
    """{side: [(t0, t1)]}: each run of frames a hand holds the rammer without its hold sliding more
    than `slide` along the pole (a fixed grip the checks can hold it to), and does not rest on the
    cannon instead."""
    out = {}
    for side in ("r", "l"):
        cur, ref = None, None
        for i, r in enumerate(ram):
            rel = None if r is None else next((x[1] for x in r["held"] if x[0] == side), None)
            if rel is not None and resting_on is not None and resting_on[i].get(side, 0.0) > 0:
                rel = None
            if rel is not None and cur is not None and np.linalg.norm(rel[:3, 3] - ref) <= slide:
                cur[1] = float(times[i])
                continue
            if cur is not None and cur[1] > cur[0]:
                out.setdefault(side, []).append(tuple(cur))
            cur, ref = ([float(times[i]), float(times[i])], rel[:3, 3].copy()) if rel is not None else (None, None)
        if cur is not None and cur[1] > cur[0]:
            out.setdefault(side, []).append(tuple(cur))
    return out


ARMS = {s: (f"bip01 {s} upperarm", f"bip01 {s} forearm", f"bip01 {s} hand") for s in ("l", "r")}
LEGS = {s: (f"bip01 {s} thigh", f"bip01 {s} calf", f"bip01 {s} foot") for s in ("l", "r")}


def rotation_between(a, b):
    a, b = unit(a), unit(b)
    v = np.cross(a, b)
    c = float(a @ b)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3) if c > 0 else axis_rot(np.cross(a, [1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else
                                                np.cross(a, [0.0, 1.0, 0.0]), math.pi)
    return axis_rot(v, math.atan2(np.linalg.norm(v), c))


def slerp_rot(a, b, w):
    from aoe3game.gr2_anim import matrix_quat, slerp
    from aoe3game.gr2_skin import quat_matrix
    return quat_matrix(slerp(matrix_quat(a), matrix_quat(b), w))


def blend_frames(a, b, w):
    return framed(slerp_rot(a[:3, :3], b[:3, :3], w), a[:3, 3] + w * (b[:3, 3] - a[:3, 3]))


# --------------------------------------------------------------------------------------------------
# The game's files: the models and the clips


FOLDER = "WoL\\units\\artillery\\leather_cannon"
NAME = "leather_cannon"
# the gunner dressed as a Cuban insurgent (the owner's references, 2026-12-01): WoL's insurgent, his
# texture adapted (only the cloth's, boots' colours: the bandoliers, belt, buttons, folds and face as
# WoL painted them), and a campaign hat of the leather cannon's own on his head. The third age: light
# grey tunic, khaki trousers, brown boots, a tan hat with its brim up at the sides; the fourth, once
# the gun is upgraded (the anim file picks by the falconet's own upgrade tech, FieldGun, as the
# falconet changes its gunner's hat: WoL has no plain age tech): olive drab, black boots, a light
# grey hat with a creased crown, pinched in front.
GUNNER = ("WoL\\units\\espionage\\caudillo\\insurgente\\insurgente", "cacadore 2age")
HAT_SEAT = "WoL\\units\\espionage\\caudillo\\insurgente\\hat"     # where a hat sits on the head
OUTFITS = {"a3": {"tech": None, "tunic": (172, 168, 154), "trousers": (178, 158, 118), "boots": (92, 62, 40),
                  "shirt": (206, 200, 184), "strap": (120, 78, 44),
                  "hat": {"felt": (192, 160, 108), "band": (84, 56, 34), "straw": True, "crown": 1.60,
                          "dent": 0.16, "crease": 0.0, "pinch": 0.0, "brim": 2.25, "curl_sides": 0.38,
                          "curl_front": -0.05}},
           "a4": {"tech": "FieldGun", "tunic": (100, 106, 68), "trousers": (100, 106, 68), "boots": None,
                  "shirt": (206, 200, 184), "strap": (82, 52, 32),
                  "hat": {"felt": (204, 200, 186), "band": (150, 142, 124), "straw": False, "crown": 1.70,
                          "dent": 0.0, "crease": 0.14, "pinch": 0.12, "brim": 2.35, "curl_sides": 0.10,
                          "curl_front": -0.16}}}
DONKEY = ("units\\priests\\spanish_priest_donkey", "donkey")       # pulls the gun in place of the horse
OUR_BONES = (AXLE, BODY, BARREL, FUSE, LAUNCH) + tuple(WHEELS.values()) + tuple(WHEEL_PARENTS.values())
# each piece's mesh and the bone it hangs on (the axle tree is one with the body)
MESHES = (("leather_body", ("body", "axle"), BODY), ("leather_barrel", ("barrel",), BARREL),
          ("leather_wheel_l", ("wheel_l",), WHEELS["wheel_l"]), ("leather_wheel_r", ("wheel_r",), WHEELS["wheel_r"]))
MATERIAL = 2                     # the falconet cannon's material whose shader the leather cannon takes
STORE = "C:\\age3w\\art\\" + FOLDER + "\\"   # the stored texture path: the game reads the part after \art\


# the hat's crown radius at its base (model units): the gunner's head (the transplanted insurgent's) is
# 0.18 wide where WoL's insurgent's hat sits, and rises 0.134 above it at the back, so the crown is a
# little wider and the crowns' heights (in crown radii, OUTFITS) clear 1.34
HAT_RADIUS = 0.100
HAT_SIDES = 30            # with the profile's 20 bands, 1170 triangles: as many as WoL's machetero's hat (1176)
HAT_TEX = 256
# the hat's profile about its axis, from the crown's top to the brim's edge and back under it to the
# head: its kind, (r, h) and the texture's row it maps to. The crown's and the band's top heights are
# in the shape's crown heights, the rest in crown radii; a brim point's first number is how far out
# it lies between the crown (0) and the brim's edge (1)
HAT_PROFILE = (("crown", (0.00, 1.000), 0.00), ("crown", (0.25, 1.000), 0.08), ("crown", (0.45, 0.995), 0.15),
               ("crown", (0.63, 0.980), 0.22), ("crown", (0.80, 0.940), 0.30), ("crown", (0.90, 0.860), 0.37),
               ("crown", (0.97, 0.720), 0.44), ("crown", (0.995, 0.520), 0.50), ("crown", (1.00, 0.300), 0.56),
               ("crown", (1.01, 0.160), 0.61), ("band", (1.02, 0.030), 0.66),
               ("brim", (0.15, 0.000), 0.70), ("brim", (0.40, -0.010), 0.75), ("brim", (0.65, -0.020), 0.80),
               ("brim", (0.88, -0.030), 0.84), ("brim", (1.00, -0.040), 0.86), ("brim", (1.015, -0.070), 0.88),
               ("brim", (1.00, -0.100), 0.90), ("brim", (0.60, -0.090), 0.94), ("brim", (0.25, -0.075), 0.97),
               ("band", (1.00, -0.050), 1.00))


def hat_mesh(shape, radius=1.0):
    """A campaign hat (a part: positions, normals, uvs, triangles) on its own axes: +y up, +z to the
    front, the crown's base at the origin, `radius` the crown's at its base. `shape` (OUTFITS' "hat"):
    crown height, a round dent in its top or a crease from front to back, the front pinched, the brim's
    radius and its curl (up at the sides, down in front), all in crown radii."""
    n = HAT_SIDES
    rows = []
    for kind, (r, h), v in HAT_PROFILE:
        if kind == "brim":
            r = 1.0 + r * (shape["brim"] - 1.0)
        if kind == "crown":
            h = h * shape["crown"]
        rows.append((r, h, v, kind))
    pos, uvs = [], []
    for r, h, v, kind in rows:
        for j in range(n + 1):
            th = 2 * math.pi * j / n
            sx, cz = math.sin(th), math.cos(th)
            x, z, y = r * sx * 0.92, r * cz * 1.06, h
            if kind == "crown":
                up = max(0.0, h / shape["crown"] - 0.3) / 0.7          # 0 at the band, 1 at the top
                y -= shape["dent"] * math.exp(-(r / 0.55) ** 2) * shape["crown"]
                y -= shape["crease"] * math.exp(-(x / 0.50) ** 2) * up * shape["crown"]
                x *= 1.0 - shape["pinch"] * max(0.0, cz) ** 2 * up
            if kind == "brim":
                f = ((r - 1.0) / (shape["brim"] - 1.0)) ** 2
                y += f * (shape["curl_sides"] * sx * sx + shape["curl_front"] * max(0.0, cz)
                          + 0.5 * shape["curl_front"] * max(0.0, -cz))
            pos.append((x, y, z))
            uvs.append((j / n, v))
    pos = np.asarray(pos) * radius
    tris = []
    w = n + 1
    for i in range(len(rows) - 1):
        for j in range(n):
            a, b, c, d = i * w + j, i * w + j + 1, (i + 1) * w + j, (i + 1) * w + j + 1
            for t in ((a, c, b), (b, c, d)):
                if np.linalg.norm(np.cross(pos[t[1]] - pos[t[0]], pos[t[2]] - pos[t[0]])) > 1e-9 * radius ** 2:
                    tris.append(t)
    tris = np.asarray(tris)
    # the winding outward: the crown's top faces up
    top = tris[np.isin(tris, np.arange(w)).any(1)][0]
    if np.cross(pos[top[1]] - pos[top[0]], pos[top[2]] - pos[top[0]])[1] < 0:
        tris = tris[:, ::-1]
    nrm = np.zeros_like(pos)
    for t in tris:
        nrm[t] += np.cross(pos[t[1]] - pos[t[0]], pos[t[2]] - pos[t[0]])
    # the seam's two columns share their normals
    for i in range(len(rows)):
        s_ = nrm[i * w] + nrm[i * w + n]
        nrm[i * w] = nrm[i * w + n] = s_
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    return {"positions": pos, "normals": nrm, "uvs": np.asarray(uvs, np.float64), "triangles": tris}


def hat_texture(shape, seed=5):
    """The hat's texture (HAT_TEX square RGBA, rows top first; u round the hat, v down its profile):
    felt or straw in the shape's colour, lighter on the crown's top and the brim, shaded at the band
    and under the brim, the band in its own colour."""
    rng = np.random.default_rng(seed)
    s = HAT_TEX
    v = (np.arange(s) + 0.5)[:, None] / s * np.ones((1, s))
    u = (np.arange(s) + 0.5)[None, :] / s * np.ones((s, 1))
    felt = np.asarray(shape["felt"], np.float64)
    band = np.asarray(shape["band"], np.float64)
    k = np.ones((s, s))
    k += 0.10 * np.clip(1 - v / 0.36, 0, 1)                       # the crown's top in the light
    k -= 0.14 * np.clip((v - 0.44) / 0.12, 0, 1) * (v < 0.56)    # shade above the band
    k += 0.06 * np.clip((v - 0.66) / 0.08, 0, 1) * (v < 0.86)    # the brim's top
    k -= 0.10 * np.clip(1 - (v - 0.66) / 0.04, 0, 1) * (v >= 0.66) * (v < 0.86)   # at the crown's foot
    k = np.where(v >= 0.86, k * 0.62, k)                          # the edge and under the brim
    # the cloth: soft blotches and a fine grain; straw: a weave across
    blot = rng.normal(0, 1, (s // 16, s // 16))
    blot = np.kron(blot, np.ones((16, 16)))
    for _ in range(3):
        blot = (blot + np.roll(blot, 4, 0) + np.roll(blot, -4, 0) + np.roll(blot, 4, 1) + np.roll(blot, -4, 1)) / 5
    k += 0.035 * blot + 0.02 * rng.normal(0, 1, (s, s))
    if shape["straw"]:
        k += 0.045 * np.sign(np.sin(2 * math.pi * (u * 48 + v * 40))) * np.sign(np.sin(2 * math.pi * (u * 48 - v * 40)))
    rgb = felt[None, None] * k[..., None]
    on_band = (v >= 0.56) & (v < 0.66)
    edge = np.minimum(v - 0.56, 0.66 - v) / 0.10
    bk = 1.0 + 0.05 * rng.normal(0, 1, (s, s)) - 0.18 * (edge < 0.12)
    rgb = np.where(on_band[..., None], band[None, None] * bk[..., None], rgb)
    out = np.zeros((s, s, 4), np.uint8)
    out[..., :3] = np.clip(np.round(rgb), 0, 255)
    out[..., 3] = 255
    return out


def hat_seat(game, model_bytes):
    """Where a hat sits on the gunner's head, from WoL's insurgent's hat as the anim file hangs it (its
    model space on the head bone, its units and axes the model's): a 4 x 4 frame in the head bone's
    frame whose +y is the hat's up, +z the head's front, origin the crown's base; and the crown's
    radius there (model units)."""
    import make_gun_camel as mgc
    from aoe3game import gr2
    from aoe3game.gr2_anim import Basis
    data = game.granny(HAT_SEAT)
    C, sc = Basis.of(gr2.load(data).root()).to(Basis.of(gr2.load(model_bytes).root()))
    q = np.concatenate([(sc * (C @ np.asarray(p).T)).T for p, *_ in mgc.Figure(game, data).items()])
    c = q.mean(0)
    up = np.linalg.svd(q - c, full_matrices=False)[2][2]
    h = (q - c) @ up
    if np.percentile(h, 95) < -np.percentile(h, 5):
        up, h = -up, -h
    brim = np.percentile(h, 20)
    r = np.linalg.norm((q - c) - np.outer(h, up), axis=1)
    lo, hi = h.min(), h.max()
    band = np.abs(h - (lo + 0.55 * (hi - lo))) < 0.08 * (hi - lo)
    crown_r = float(np.median(r[band & (r < 0.5 * r.max())]))
    return c + up * brim, up, crown_r


def hat_frame(base, up, front):
    """The hat's frame in the head bone's: +y `up`, +z `front` made square to it, origin `base`."""
    up = unit(up)
    z = unit(front - up * (front @ up))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = np.cross(up, z), up, z, base
    return m


def adapt_body(rgba, o):
    """The insurgent's body texture adapted to an outfit: its brown cloth (the tunic and sleeves, the
    trousers) and, when the outfit names them, its boots in the outfit's colours, each texel's
    brightness over its region's kept (the folds and painted lines stay); his red shirt in the
    outfit's; the bandoliers, belt, buttons and face untouched. Regions as WoL's UVs lay them out."""
    img = np.asarray(rgba)[..., :3].astype(np.float32)
    h, w = img.shape[:2]
    y, x = np.mgrid[0:h, 0:w] * (512.0 / h)
    f = img / 255.0
    mx, mn = f.max(2), f.min(2)
    sat, val = (mx - mn) / np.maximum(mx, 1e-6), mx
    L = img @ np.array([0.299, 0.587, 0.114], np.float32)
    out = img.copy()

    def tint(weight, colour):
        m = weight > 0.5
        if not m.any():
            return
        k = L / max(float(L[m].mean()), 1e-3)
        new = np.clip(np.asarray(colour, np.float32)[None, None] * k[..., None], 0, 255)
        out[:] = out * (1 - weight[..., None]) + new * weight[..., None]
    red = ((img[..., 0] > 120) & (img[..., 1] < 80) & (img[..., 2] < 80)).astype(np.float32)
    brown = (np.clip((sat - 0.25) / 0.12, 0, 1) * np.clip((val - 0.18) / 0.08, 0, 1)
             * (img[..., 0] >= img[..., 2]) * (1 - red))
    sleeve = ((x < 115) & (y < 166)).astype(np.float32)
    tunic = ((x >= 150) & (y >= 118) & (y < 322)).astype(np.float32)
    trousers = ((x >= 157) & (y >= 322)).astype(np.float32)
    boots = (((x < 157) & (y >= 353)) | ((x < 95) & (y >= 229) & (y < 268))).astype(np.float32)
    # the crossed bandoliers out (the references wear one strap over the shoulder): each X's two
    # diagonals found by its cartridges, covered with the cloth's shading carried in from around,
    # the belt they lay over drawn through again
    straps, cover, belt = bandolier_lines(img, x, y, sat, val, red, tunic)
    holes = (cover | belt["mask"]) & (tunic > 0.5)
    img_c = _inpaint(img, holes, tunic > 0.5)
    brown = np.where(holes, 1.0, brown)
    img, L = img_c, img_c @ np.array([0.299, 0.587, 0.114], np.float32)
    out = img.copy()
    tint(brown * (sleeve + tunic), o["tunic"])
    tint(brown * trousers, o["trousers"])
    if o["boots"]:
        tint(boots * np.clip((val - 0.04) / 0.1, 0, 1), o["boots"])
    tint(red * tunic, o["shirt"])
    # one leather strap over the shoulder: on the front the X's "\" diagonal, on the back its "/",
    # from the shoulder down to the belt, flat leather in a dark outline as WoL paints its belt
    for b in straps:
        if b["keep"]:
            e = np.abs(b["n"])
            s_ = b["band_strap"]
            leather = np.asarray(o["strap"], np.float32) * (1.06 - 0.10 * (e / STRAP_HALF))[..., None]
            leather = np.where((e > STRAP_HALF - 1.6)[..., None], np.asarray(o["strap"], np.float32) * 0.42, leather)
            out[s_] = leather[s_]
    # the belt along WoL's curve, the same leather, and a brass buckle at the front's opening
    e = np.abs(y - np.where(np.isnan(belt["mid"]), -1e6, belt["mid"])[None, :])
    hw = belt["half"]
    m = belt["mask"]
    strap_c = np.asarray(o["strap"], np.float32)
    leather = strap_c * (1.04 - 0.10 * (e / hw))[..., None]
    leather = np.where((e > hw - 1.6)[..., None], strap_c * 0.42, leather)
    out[m] = leather[m]
    bx = BUCKLE_X
    if not np.isnan(belt["mid"][bx]):
        by = belt["mid"][bx]
        frame_ = (np.abs(x - bx) <= 6) & (np.abs(y - by) <= hw + 1.5)
        hole = (np.abs(x - bx) <= 3) & (np.abs(y - by) <= hw - 2)
        out[frame_] = (176, 150, 92)
        rim = frame_ & ~((np.abs(x - bx) <= 5) & (np.abs(y - by) <= hw + 0.5))
        out[rim] = (70, 54, 30)
        out[hole] = leather[hole] * 0.8
    res = np.array(rgba, np.uint8, copy=True)
    res[..., :3] = np.clip(np.round(out), 0, 255)
    return res


STRAP_HALF = 7.0      # the strap's half width (texels of a 512 texture)
COVER_HALF = 21.0     # the half width covered over each bandolier
BUCKLE_X = 396        # the front's opening (the buttons' column) on the texture, where the buckle goes


def _box(a, r):
    """A (2r+1)-square box blur of a 2-D array, its edges clamped."""
    p = np.pad(a.astype(np.float64), r, mode="edge")
    c = np.pad(p.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    k = 2 * r + 1
    return (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)


def _inpaint(img, holes, inside, iters=1500):
    """`img` (H x W x 3) with its `holes` filled smoothly from their edges (the steady state of heat
    spreading in from the texels around, Laplace's equation), only from texels `inside` (the panel:
    nothing leaks in from the next UV island): the seam does not show, as WoL's cloth is painted in
    smooth shades. A blurred average starts it, so that it settles quickly."""
    out = img.astype(np.float64).copy()
    known = inside & ~holes
    for c in range(3):
        w = _box(known, 24)
        out[..., c] = np.where(holes, _box(np.where(known, out[..., c], 0.0), 24) / np.maximum(w, 1e-9), out[..., c])
    ys, xs = np.nonzero(holes)
    h, w_ = holes.shape
    nb = []
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        yy, xx = np.clip(ys + dy, 0, h - 1), np.clip(xs + dx, 0, w_ - 1)
        ok = inside[yy, xx]
        nb.append((np.where(ok, yy, ys), np.where(ok, xx, xs), ok))
    cnt = sum(ok.astype(np.float64) for _, _, ok in nb)
    for _ in range(iters):
        acc = np.zeros((len(ys), 3))
        for yy, xx, ok in nb:
            acc += out[yy, xx] * ok[:, None]
        out[ys, xs] = acc / np.maximum(cnt, 1)[:, None]
    return out.astype(np.float32)


def bandolier_lines(img, x, y, sat, val, red, tunic):
    """The insurgent's crossed bandoliers on his texture: for each X (the back's on the left half,
    the front's on the right) its two diagonals, each a line fitted to its cartridges (light, little
    saturated texels, thick enough not to be the buttons), with the band COVER_HALF about it over the
    cartridges' length, the strap's band (STRAP_HALF, from the panel's top down to the belt) and
    whether the strap keeps it; and the belt (the dark texels outside the bandoliers, below them)."""
    cart = (tunic > 0.5) & (sat < 0.38) & (val > 0.42) & (red < 0.5)
    cart &= _box(cart, 7) > 0.18
    dark = (tunic > 0.5) & (val < 0.22)
    lines = []
    for half, back in (((x < 330), True), ((x >= 330), False)):
        sel = cart & half
        cy, cx = y[sel].mean(), x[sel].mean()
        for sgn in (1, -1):
            s2 = sel & (np.sign((x - cx) * (y - cy)) == sgn) & (np.abs(np.abs(x - cx) - np.abs(y - cy)) > 6)
            Pts = np.stack([x[s2], y[s2]], 1).astype(np.float64)
            c = Pts.mean(0)
            d = np.linalg.svd(Pts - c, full_matrices=False)[2][0]
            if d[1] < 0:
                d = -d                                    # along the line, downward
            xy = np.stack([x, y], -1)
            t = (xy - c) @ d
            n = (xy - c) @ np.array([-d[1], d[0]])
            tp = (Pts - c) @ d
            band = (tunic > 0.5) & (np.abs(n) < COVER_HALF) & (t > tp.min() - 8) & (t < tp.max() + 8)
            lines.append({"band": band, "n": n, "t": t, "slope": sgn, "back": back, "tmax": tp.max()})
    # covered: the bands, and every cartridge with a margin (the gaps between them, the dark rims)
    cover = np.zeros(x.shape, bool)
    for ln in lines:
        cover |= ln["band"]
    cover |= (_box(cart, 9) > 0.0) & (tunic > 0.5)
    cover &= (tunic > 0.5)
    # the belt: WoL's black band round the waist (a curve on each panel, level on the model), its
    # middle line a parabola fitted per panel to the columns where it shows clear of the cartridges,
    # its width theirs; the old band (with its rim) goes, the belt is drawn again along that curve
    h, w = x.shape
    band_y = (y > 200) & (y < 300) & (tunic > 0.5)
    dense = dark & (_box(dark, 5) > 0.55) & band_y
    old = (_box(dense, 2) > 0.0) & band_y
    vis = dense & ~(_box(cover, 2) > 0.0)
    belt = np.zeros(x.shape, bool)
    belt_mid = np.full(w, np.nan)
    half_w = 7.0
    for lo, hi in ((150, 330), (330, w)):
        cs, mids, widths = [], [], []
        for j in range(lo, hi):
            rows_ = np.nonzero(vis[:, j])[0]
            if len(rows_) < 8:
                continue
            run = max(np.split(rows_, np.nonzero(np.diff(rows_) > 1)[0] + 1), key=len)
            if 9 <= len(run) <= 26:
                cs.append(j)
                mids.append((run[0] + run[-1]) / 2)
                widths.append(len(run))
        if len(cs) < 10:
            continue
        fit = np.polyfit(cs, mids, 2)
        half_w = float(np.median(widths)) / 2
        jj = np.arange(lo, hi)
        belt_mid[lo:hi] = np.polyval(fit, jj)
    # the two panels meet at his sides (the back's right edge the front's left, the front's right
    # edge the back's left): each panel's curve tilted a little so that the belt meets itself there
    if not np.isnan(belt_mid[150]) and not np.isnan(belt_mid[w - 1]):
        side_a = (belt_mid[329] + belt_mid[330]) / 2
        side_b = (belt_mid[150] + belt_mid[w - 1]) / 2
        for lo, hi, at_lo, at_hi in ((150, 330, side_b, side_a), (330, w, side_a, side_b)):
            jj = np.arange(lo, hi)
            f = (jj - lo) / max(hi - 1 - lo, 1)
            belt_mid[lo:hi] += (at_lo - belt_mid[lo]) * (1 - f) + (at_hi - belt_mid[hi - 1]) * f
    ok = ~np.isnan(belt_mid)
    mid_map = np.where(ok, belt_mid, -1e6)[None, :]
    belt = (np.abs(y - mid_map) <= half_w) & (tunic > 0.5)
    belt_top = np.where(ok, belt_mid - half_w, 10 ** 6)
    for ln in lines:
        # the front's "\" (down to the right as the texture lies) and the back's "/"
        ln["keep"] = (ln["slope"] == 1) != ln["back"]
        stop = belt_top[np.clip(np.round(x).astype(int), 0, w - 1)]
        ln["band_strap"] = (tunic > 0.5) & (np.abs(ln["n"]) < STRAP_HALF) & (ln["t"] < ln["tmax"] + 30) & (y < stop + 4)
    return lines, cover | old, {"mask": belt, "mid": belt_mid, "half": half_w}


def gunner_texture(game):
    """The insurgent's body texture (RGBA) and its stored name."""
    from aoe3game import gr2_mesh
    names = [t for t in gr2_mesh.read(game.granny(GUNNER[0]))["textures"] if t and "_b." not in t.lower()]
    return game.texture(names[0]), names[0]


def transplant(target, source, source_mesh, replace, height_bones=("bip01 head", "bip01 l foot")):
    """The bytes of `target` (an uncompressed model) with its mesh `replace` taken out and the
    skinned mesh `source_mesh` of `source` put in, bound again to the target's skeleton: each vertex
    carried from the source's rest by its bones to the same bones at the target's rest (a bone the
    target lacks by its nearest ancestor that it has), the source first scaled so that the distance
    between `height_bones` is the target's. Written in the plain skinned layout (the game does not
    draw a packed stream edited in place, docs/game-formats.md); its materials and textures come
    with it. Returns (bytes, report)."""
    from aoe3game import gr2, gr2_edit
    from aoe3game.gr2_write import serialize
    tdoc = gr2.load(target)
    troot = gr2_edit.copy_tree(tdoc)
    rep = transplant_into(troot, source, source_mesh, replace, height_bones)
    return serialize(troot, type_tag=tdoc.c.type_tag), rep


def transplant_into(troot, source, source_mesh, replace, height_bones=("bip01 head", "bip01 l foot"), textures=None):
    """`transplant` on a model tree in memory (gr2_edit's), changed in place; `textures` {a stored
    texture name, lower case: the name it takes} renames the source's. Returns the report."""
    from aoe3game import gr2, gr2_edit, gr2_mesh, gr2_parts
    from aoe3game.gr2 import NORMAL_UINT8, REAL32, UINT8
    from aoe3game.gr2_anim import Rig
    from aoe3game.gr2_types import Spec
    from aoe3game.gr2_write import Flat, W
    sdoc = gr2.load(source)
    sroot = gr2_edit.copy_tree(sdoc)
    tbones = troot.values["Skeletons"][0].values["Bones"]
    tbind = {bw.values["Name"].lower(): np.linalg.inv(np.array(bw.values["InverseWorldTransform"], np.float64)
                                                      .reshape(4, 4)).T for bw in tbones}
    sbind = {k.lower(): np.asarray(v, np.float64).T for k, v in gr2_mesh.bind_matrices(sdoc.root()).items()}
    srig = Rig.of(sdoc.root())
    tnames = {bw.values["Name"].lower(): bw.values["Name"] for bw in tbones}

    def mapped(name):
        i = srig.index.get(name.lower())
        while i is not None and i >= 0:
            if srig.names[i].lower() in tnames:
                return tnames[srig.names[i].lower()]
            i = srig.parents[i]
        return None
    a, b = height_bones
    c = (np.linalg.norm(tbind[a][:3, 3] - tbind[b][:3, 3]) / np.linalg.norm(sbind[a][:3, 3] - sbind[b][:3, 3])
         if all(k in tbind and k in sbind for k in height_bones) else 1.0)
    part = next(p for p in gr2_parts.mesh_parts(source) if p["name"] == source_mesh)
    smesh = next(m for m in sroot.values["Meshes"] if m is not None and m.values.get("Name") == source_mesh)
    vs = next(m for m in sdoc.root().get("Meshes") if m is not None and m.get("Name") == source_mesh) \
        .get("PrimaryVertexData").get("Vertices")
    bones, weights = gr2_mesh.packed_skin(vs.raw) if gr2_mesh.is_packed(vs) else gr2_mesh._skin_columns(vs)
    names = [str(n) for n in part["skin_names"]]
    new_names, moves = [], []
    for n in names:
        t = mapped(n)
        if t is None:
            raise KeyError(f"no bone of the target for {n}")
        new_names.append(t)
        S = sbind[n.lower()].copy()
        S[:3, 3] *= c                                   # the source scaled about its origin
        M = tbind[t.lower()] @ np.linalg.inv(S)
        M[:3, :3] = M[:3, :3] * c                       # a vertex's offset from its bone scaled too
        moves.append(M)
    pos, nrm, tan, uvs = part["positions"], part["normals"], part["tangents"], part["uvs"]
    n = len(pos)
    new_p, new_n, new_t = np.zeros((n, 3)), np.zeros((n, 3)), np.zeros((n, 3))
    for i in range(n):
        acc_p, acc_n, acc_t = np.zeros(3), np.zeros(3), np.zeros(3)
        for k in range(2):
            bi, w = int(bones[i][k]), float(weights[i][k])
            if bi < 0 or w <= 0:
                continue
            M = moves[bi]
            R = M[:3, :3] / c
            acc_p += w * (M[:3, :3] @ pos[i] + M[:3, 3])
            acc_n += w * (R @ nrm[i])
            acc_t += w * (R @ tan[i][:3])
        new_p[i], new_n[i], new_t[i] = acc_p, unit(acc_n), unit(acc_t)
    raw = bytearray()
    for i in range(n):
        ws = [int(round(255 * float(w))) if b_ >= 0 else 0 for b_, w in zip(bones[i], weights[i])]
        bs = [int(b_) if b_ >= 0 else 0 for b_ in bones[i]]
        if sum(ws) <= 0:
            ws, bs = [255, 0], [bs[0], 0]
        ws[0] += 255 - sum(ws)
        raw += struct.pack("<3f8B3f3f2f", *new_p[i], ws[0], ws[1], 0, 0, bs[0], bs[1], 0, 0, *new_n[i], *new_t[i],
                           *uvs[i])
    vspec = Spec("VertexPWNTT", [(REAL32, "Position", None, 3), (NORMAL_UINT8, "BoneWeights", None, 4),
                                 (UINT8, "BoneIndices", None, 4), (REAL32, "Normal", None, 3),
                                 (REAL32, "Tangent", None, 3), (REAL32, "TextureCoordinates0", None, 2)])
    smesh.values["PrimaryVertexData"].values["Vertices"] = Flat(vspec, bytes(raw), n)
    for k, bb in enumerate(smesh.values.get("BoneBindings") or []):
        t = new_names[k] if k < len(new_names) else mapped(bb.values.get("BoneName"))
        bb.values["BoneName"] = t
        sel = (bones == k).any(1)
        if sel.any():
            loc = apply(np.linalg.inv(tbind[t.lower()]), new_p[sel])
            bb.values["OBBMin"] = tuple(float(v) for v in loc.min(0))
            bb.values["OBBMax"] = tuple(float(v) for v in loc.max(0))
        for key in ("TriangleIndices",):
            if bb.values.get(key) is not None:
                bb.values[key] = None
    # out with the old mesh, in with the new
    meshes = troot.values["Meshes"]
    old = next(m for m in meshes if m.values.get("Name") == replace)
    meshes.remove(old)
    troot.values["VertexDatas"] = [v for v in troot.values["VertexDatas"] if v is not old.values["PrimaryVertexData"]]
    troot.values["TriTopologies"] = [t for t in troot.values["TriTopologies"] if t is not old.values["PrimaryTopology"]]
    binding = troot.values["Models"][0].values["MeshBindings"]
    proto = next(b_ for b_ in binding if b_.values["Mesh"] is old)
    troot.values["Models"][0].values["MeshBindings"] = [b_ for b_ in binding if b_.values["Mesh"] is not old]
    smesh.values["Name"] = replace                  # the anim file's link sections name the meshes
    meshes.append(smesh)
    troot.values["VertexDatas"].append(smesh.values["PrimaryVertexData"])
    troot.values["TriTopologies"].append(smesh.values["PrimaryTopology"])
    mb = W(proto.spec, **dict(proto.values))
    mb.values["Mesh"] = smesh
    troot.values["Models"][0].values["MeshBindings"].append(mb)
    for tex in sroot.values.get("Textures") or []:
        new = (textures or {}).get((tex.values.get("FromFileName") or "").lower())
        if new:
            tex.values["FromFileName"] = new
    troot.values["Textures"] = list(troot.values.get("Textures") or []) + list(sroot.values.get("Textures") or [])
    troot.values["Materials"] = list(troot.values.get("Materials") or []) + list(sroot.values.get("Materials") or [])
    return {"scale": float(c), "vertices": n, "bones": sorted(set(new_names)),
            "unmapped": sorted({nm for nm, t in zip(names, new_names) if nm.lower() != t.lower()})}


RAMMER_POLE = 1.84              # the pole's length up to the head (units; the head's tip at ~RAMMER)


def rammer_part(seed=3):
    """A rough rammer in its bone's frame (bone_plunger: its foot at the origin, +y up the pole), as a
    insurgent's would be: a crooked branch, thicker at its foot, two knots, and for a head a rag or
    a piece of hide rolled round its end and tied with two rawhide thongs; as long as the falconet's,
    so its head is where the clips put it."""
    rng = np.random.default_rng(seed)
    L = RAMMER_POLE
    # the pole: five sides, a knot a third and two thirds up
    pole = [(0.0, 0.0), (0.0, 0.031), (0.62, 0.029), (0.66, 0.036), (0.70, 0.028), (1.24, 0.026), (1.28, 0.032),
            (1.32, 0.025), (L, 0.023)]
    bands = [("disc", "end", 0.0, 1.0)] + [("wrap", "wood", a / L * 0.9, b / L * 0.9)
                                           for (a, _r), (b, _s) in zip(pole[1:-1], pole[2:])]
    p = lc.lathe(pole, bands, sides=5, smooth_deg=50.0)
    # the head: a roll of rag or hide tied twice with thongs, sized to fit cleanly inside the 0.0525 bore radius
    head = [(L - 0.04, 0.0), (L - 0.04, 0.034), (L + 0.02, 0.046), (L + 0.05, 0.040), (L + 0.08, 0.047),
            (L + 0.14, 0.045), (L + 0.17, 0.039), (L + 0.20, 0.043), (L + 0.22, 0.028), (L + 0.225, 0.0)]
    hb = [("disc", "strap", 0.0, 0.6), ("wrap", "strap", 0.0, 0.3), ("wrap", "lash", 0.0, 0.5),
          ("wrap", "strap", 0.3, 0.6), ("wrap", "strap", 0.6, 0.9), ("wrap", "lash", 0.5, 1.0),
          ("wrap", "strap", 0.1, 0.4), ("wrap", "strap", 0.4, 0.7), ("disc", "strap", 0.6, 0.0)]
    h = lc.lathe(head, hb, sides=6, smooth_deg=60.0)
    q = lc.merge([p, h])
    pos = q["positions"].copy()
    z = pos[:, 2]
    # gentle rustic bow only along the lower handle so the upper pole & swab enter the bore straight
    taper = np.clip(1.0 - z / (L * 0.55), 0.0, 1.0)
    bow = np.stack([taper * (0.018 * np.sin(math.pi * np.minimum(z, L) / L) + 0.005 * np.sin(5.3 * z + rng.uniform(0, 6))),
                    taper * (0.008 * np.sin(2.1 * np.minimum(z, L) + rng.uniform(0, 6))), np.zeros_like(z)], 1)
    q["positions"] = pos + bow
    # the lathe's +z up the pole: the bone's +y
    return lc.moved(q, lc.frame(x=(1, 0, 0), y=(0, 0, -1), z=(0, 1, 0)))


def tangents(pos, nrm, uv, tris):
    """Per-vertex tangents along +u, square to the normals."""
    pos, nrm, uv = (np.asarray(a, np.float64) for a in (pos, nrm, uv))
    acc = np.zeros_like(pos)
    for a, b, c in np.asarray(tris):
        e1, e2 = pos[b] - pos[a], pos[c] - pos[a]
        d1, d2 = uv[b] - uv[a], uv[c] - uv[a]
        det = d1[0] * d2[1] - d2[0] * d1[1]
        if abs(det) < 1e-12:
            continue
        t = (e1 * d2[1] - e2 * d1[1]) / det
        acc[[a, b, c]] += t
    t = acc - np.einsum("ij,ij->i", acc, nrm)[:, None] * nrm
    bad = np.linalg.norm(t, axis=1) < 1e-9
    t[bad] = np.cross(nrm[bad], [0.0, 1.0, 0.0]) + 1e-6
    return t / np.linalg.norm(t, axis=1, keepdims=True)


# --------------------------------------------------------------------------------------------------
# Hauled by hand (the owner, 2026-12-01): no animal. The gunner pushes the gun by the handspike across
# its trail's end, as a wheelbarrow, the muzzle ahead; the gun never turns round. The hitched clips are
# made anew on the stripped model from the stock gunner's own motion (his walk, his idle, his cheer's
# raised arm, his fall), his hands closed over the handspike, his feet stepping between where he
# pushes and his place by the gun.

HAUL_CLIPS = ("walk", "idle", "cheer", "limber", "unlimber", "combatdeath", "bombard_death", "bombard_walk")
# those whose legs and body are the stock gunner's own (his walk, idle, fall): they keep the stock
# clips' own limits where those already fail; limber and unlimber are stepped anew
HAUL_FROM_STOCK = ("walk", "idle", "cheer", "combatdeath", "bombard_death", "bombard_walk")
HAUL_SPEED = 4.0      # the unit's speed (units a second): the wheels roll as far as it goes
GRIP_H = 1.00         # the handspike held this high: where his arms, hanging nearly straight, hold it
                      # as he leans into the push (the owner, 2026-12-01: a comfortable height)
HAUL_LEAN = 12.0      # degrees he leans into the push
HAUL_KNEES = 0.04     # his knees a little bent as he pushes (the knee's hinge fixed: no flip)
TRAIL_LOAD_DIP = 0.065  # keep a little more bend halfway through the lift
GRASP = 0.015         # a palm this near its place holds it
STEP_LIFT = 0.10      # a foot lifted this high as it steps
STOW_SIDE = 0.28      # the rammer laid this far to the side of the trail's middle (the barrel is narrower)
STOW_FOOT = 0.0       # its foot on the axle tree ...
STOW_UP = 0.05        # ... resting on top of it
FWD = np.array([0.0, 0.0, 1.0])
X_AXIS = np.array([1.0, 0.0, 0.0])
# the stock clips' own lengths: unlimber 2.33 s, limber 3.83 s, the beats of the approved script
# (the owner, 2026-12-01: he steps up to the rammer to take it or lay it down, rather than bending far
# from his place; at the stock clips' lengths the trail went up and down too fast: the clips are longer,
# and so are the leather cannon's own tactics' transitions, which time them)
HAUL_DURATION = {"unlimber": 2.9, "limber": 3.2}
UNLIMBER_BEATS = dict(lower=(0.00, 0.83), release=(0.83, 1.04), approach=(1.04, 2.01),
                      settle=(2.01, 2.90), look=(1.16, 1.73), look_up=(2.13, 2.75))
LIMBER_BEATS = dict(hold=(0.00, 0.16), lay=(0.16, 1.00), release=(1.00, 1.15), approach=(1.15, 2.10),
                    lift=(2.10, 2.95), look=(0.18, 0.76), look_up=(1.00, 1.24))
# moving the deployed gun (the owner, 2026-12-02: stooping 50 deg to push the low wheel looked odd):
# he walks upright behind the trail, lifting and pushing the handspike with his free hand at waist
# height (GRIP_H, HAUL_LEAN), while carrying the rammer upright in his other hand
BOMBARD_SPEED = HAUL_SPEED * 0.4      # the Bombard tactic's speed modifier
BOMBARD_SIDE_SHIFT = 0.16             # pelvis shifted toward his rammer side so his free shoulder lines up with the bar
BOMBARD_BAR_OFF = 0.05                # free hand grips just off the handspike's middle (balanced one-hand lift)
BOMBARD_RAMMER_LIFT = 0.16            # rammer carried this much higher while walking so its foot clears the ground
# the deployed clips' joins (the stock reload starts 0.63 away from his stance and ends 0.65 away):
# prepend and append real unhurried steps to/from his stance (keeping all of the stock reload's own
# walk in the middle), and ease the shot's end back into his stance
RELOAD_PAD = 0.40
ATTACK_EASE = 0.40
RAMMER_REACH_PHASE = 1.94  # the planted idle pose used to fit the grip beside the trail
REACH_DIST = 0.42     # his pelvis this far from where he takes the rammer, beside it
STAND_MAX = 0.22      # he pushes from no farther than this behind the handspike: elbows a little bent
HIPS_BACK = 0.35      # as he squats his hips go back this share of how far they go down
DEATH_BEATS = dict(release=(0.00, 0.25), fall=(0.10, 0.45), bounce=(0.45, 0.60))
# the gun broken as it dies (the owner, 2026-12-01: its death should show some destruction): its right
# wheel torn off and lying flat, the carriage down on that side, the barrel out of its cradles on the
# ground, the rammer off the carriage; splinters as it is hit, dust as each piece lands
BREAK_BEATS = dict(wheel=(0.10, 0.55), tilt=(0.20, 0.70), barrel=(0.30, 0.90), rammer=(0.40, 0.90))
HUB_REST = 0.10       # the bare axle end's height on the ground
WHEEL_REST = 0.06     # a wheel lying flat: its middle this high
DEATH_CLIPS = ("combatdeath", "bombard_death")
# his fall (the owner, 2026-12-01: the stock gunner's fall, a long dive, did not look natural): the
# stock fall (his own skeleton's: the game's other infantry deaths lack tracks for his neck and toes, and
# carried onto him they twisted) with its travel over the ground cut, so he drops near where he stood
DEATH_TRAVEL = 0.35
FALL_BLEND = 0.25     # seconds his stance blends into the fall
FEET_HELD = (1.35, 2.05)   # his feet held where he stood until his hips are on the ground, then let go
                           # slowly (sooner, the stock fall's legs flick up as he lands on his back)
STOCK_OF = {"bombard_death": "combatdeath"}   # a clip made anew: the stock clip whose length and tags it takes
# the particle sets of the game shown as it breaks (normalised times of the 2.5 s clip)
BREAK_PARTICLES = (("cannonball_impact_wood", 0.01), ("cannonball_impact_dirt", 0.22), ("cannonball_impact_dirt", 0.36))


def smooth01(u):
    u = min(max(float(u), 0.0), 1.0)
    return u * u * (3 - 2 * u)


def ramp(t, t0, t1):
    return smooth01((t - t0) / max(t1 - t0, 1e-9))


def heading(v):
    return math.atan2(float(v[0]), float(v[2]))


class Haul:
    """The hitched clips of the man-hauled gun, on the stripped model."""

    def __init__(self, stock, car, gun, combat):
        """`combat`: the adapted combat idle's first pose, the stance he takes by the deployed gun."""
        from aoe3game.gr2_pose import descendants
        self.s, self.c, self.g, self.mp = stock, car, gun, gun.mp
        self.l = car.l
        self.rig = stock.rigs["stripped"]
        self.rig_f = stock.rigs["falconet"]
        self.body = gun.bodies["stripped"]
        self.rest = stock.rest("stripped")
        self.combat = combat
        self.F_dep = car.frames(stock.pose(REF, 0.0))
        self.A = self.F_dep["body"][:3, 3].copy()
        xb = self.F_dep["body"][:3, :3] @ X_AXIS
        self.spin_sign = 1.0 if xb @ X_AXIS >= 0 else -1.0     # rolling forward turns the wheels so
        names = [n.lower() for n in self.rig.names]
        under = descendants(self.rig, "bip01")
        self.gunner = [n for n in names if n == "bip01" or n in under]
        self.arm = {sd: [f"bip01 {sd} clavicle", f"bip01 {sd} upperarm", f"bip01 {sd} forearm", f"bip01 {sd} hand"]
                    for sd in ("l", "r")}
        self.idle_d = stock.clips["idle"].duration
        self._stand = {}
        self.report = {}
        # the deployed stance: where he stands, and how he holds the rammer
        self.C = (combat["bip01 pelvis"][:3, 3][[0, 2]], self.facing(combat))
        # the hand that holds the rammer in that stance (the palm nearest its pole) and where on the
        # pole it holds it: he takes it from the trail and lays it there by the same place
        pl = rigid(combat["bone_plunger"])
        best = None
        for sd in ("r", "l"):
            palm = apply(combat[ARMS[sd][2]], [self.body.palm_local[sd]])[0]
            u_ = float(np.clip((palm - pl[:3, 3]) @ pl[:3, 1], 0.0, RAMMER_POLE))
            d = float(np.linalg.norm(pl[:3, 3] + pl[:3, 1] * u_ - palm))
            if best is None or d < best[0]:
                best = (d, sd, u_)
        _d, side, self.hold_u = best
        self.rammer_side = side
        self.rel_combat = np.linalg.inv(rigid(combat[ARMS[side][2]])) @ pl

    # -- the gun

    def trail_end(self, h):
        dh = math.sqrt(max(self.c.trail_len ** 2 - (h - self.l.wheel_r) ** 2, 0.0))
        return np.array([self.A[0], h, self.A[2] - dh])

    def held(self, h, spin=0.0):
        """The gun's frames: its axle where it stands deployed, on its wheels, the trail's end at
        height h (on the ground: as deployed); the wheels turned by `spin` radians."""
        l = self.l
        if h <= 1e-4 and abs(spin) < 1e-9:
            return {k: v.copy() for k, v in self.F_dep.items()}
        T = self.trail_end(h)
        Ao = np.array([T[0], l.wheel_r, self.A[2]])
        R = basis(T - Ao, X_AXIS) @ basis(self.c.trail_dir, [1.0, 0.0, 0.0]).T
        return self.from_body(framed(R, Ao), spin)

    def from_body(self, B, spin=0.0):
        """Every piece's frame with the body (the carriage) at B: the wheels on its axle turned by
        `spin`, the barrel in its cradles, the fuse and the launch point on the barrel."""
        l = self.l
        R = B[:3, :3]
        to_world = B @ np.linalg.inv(l.design["body"])
        F = {"body": B, "axle": B.copy(), "shift": np.zeros(3)}
        for w in WHEELS:
            c_ = apply(to_world, [l.wheels[w]])[0]
            F[WHEEL_PARENTS[w]] = framed(R, c_)
            F[w] = framed(axis_rot(R @ X_AXIS, spin) @ R, c_)
        self.barrel_on(F, to_world @ l.design["barrel"])
        return F

    def barrel_on(self, F, Bar):
        """F with the barrel at Bar, its fuse and launch point with it."""
        l = self.l
        F["barrel"] = Bar
        to_bar = Bar @ np.linalg.inv(l.design["barrel"])
        F[FUSE] = framed(Bar[:3, :3] @ self.c.fuse_rot, apply(to_bar, [l.vent])[0])
        F[LAUNCH] = framed(Bar[:3, :3] @ self.c.launch_rot, apply(to_bar, [l.muzzle])[0])
        return F

    def bar_world(self, F):
        """The handspike's middle in the world, the gun's frames F."""
        return apply(F["body"] @ np.linalg.inv(self.l.design["body"]), [self.l.spike_centre])[0]

    def held_bar(self, H, spin=0.0):
        """The gun's frames with its handspike H high (the trail's end raised as far as that takes);
        the trail's end height kept as "h"."""
        lo, hi = 0.0, 1.4
        if self.bar_world(self.held(0.0))[1] >= H:
            F = self.held(0.0, spin)
            F["h"] = 0.0
            return F
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            if self.bar_world(self.held(mid))[1] < H:
                lo = mid
            else:
                hi = mid
        F = self.held(0.5 * (lo + hi), spin)
        F["h"] = 0.5 * (lo + hi)
        return F

    def stowed(self, F):
        """The rammer laid along the trail beside its cheek on his side of the gun (clear of the
        barrel), its foot by the axle and its head toward the trail's end: where he holds it standing
        by the gun comes in front of his place there."""
        B = F["body"]
        T = self.c.place(F, "body", self.l.trail)
        along = unit(B[:3, 3] - T)
        side = unit(np.cross(along, UP))
        sg = 1.0 if (np.r_[self.C[0][0], 0.0, self.C[0][1]] - T) @ side >= 0 else -1.0
        foot = B[:3, 3] - along * STOW_FOOT + side * sg * STOW_SIDE + B[:3, :3] @ np.array([0.0, STOW_UP, 0.0])
        y = -along
        x = unit(np.cross(y, UP))
        return framed(np.stack([x, y, np.cross(x, y)], 1), foot)

    def turn_in_hand(self, rel_a, rel_b, u):
        """The rammer's frame in his hand going u of the way from rel_a to rel_b, turned about where
        he holds it (a plain blend of the two frames slid the pole a metre through his palm)."""
        g_p = np.array([0.0, self.hold_u, 0.0])
        ga, gb = apply(rel_a, [g_p])[0], apply(rel_b, [g_p])[0]
        R_ = slerp_rot(rel_a[:3, :3], rel_b[:3, :3], u)
        g = (1 - u) * ga + u * gb
        return framed(R_, g - R_ @ g_p)

    def bar_ground(self):
        """The handspike's height with the trail on the ground."""
        return float(self.bar_world(self.F_dep)[1])

    def trail_pose(self, held, v, ground_lean, ground_drop):
        """Raise or lower the trail with one continuous crouch and fixed footholds."""
        end = 1.0 - v
        height = end * self.bar_ground() + v * GRIP_H
        F = self.held_bar(height)
        base = self.compose(held, F, self.stowed(F))
        lean = ground_lean * end ** 2 + HAUL_LEAN * v ** 2
        drop = ground_drop * end + HAUL_KNEES * v + 4.0 * TRAIL_LOAD_DIP * v * end
        return self.grip(self.crouch(base, lean, drop), F)

    def rammer_grip(self, plunger):
        """Where he takes the rammer laid on the trail: where on its pole he holds it standing by the
        gun."""
        return plunger[:3, 3] + plunger[:3, 1] * self.hold_u

    # -- the gunner's body

    def facing(self, P):
        d = np.zeros(3)
        for sd in ("l", "r"):
            d += P[f"bip01 {sd} toe0"][:3, 3] - P[f"bip01 {sd} foot"][:3, 3]
        d[1] = 0.0
        return unit(d)

    def placed(self, P, xz, face):
        """A stock pose's gunner (by bone name) turned to face `face` with his pelvis over xz."""
        f = self.facing(P)
        Rz = axis_rot(UP, heading(face) - heading(f))
        p0 = P["bip01 pelvis"][:3, 3]
        M = np.eye(4)
        M[:3, :3] = Rz
        M[:3, 3] = np.array([xz[0], 0.0, xz[1]]) - Rz @ (p0 * [1, 0, 1])
        out = {}
        for k in self.gunner:
            if k in P:
                out[k] = M @ P[k]
        return out

    def compose(self, G, F, plunger):
        """A full pose of the stripped model: the gunner G, the gun's frames F, the rammer."""
        Q = dict(self.rest)
        Q.update(G)
        Q[AXLE], Q[BODY], Q[BARREL] = F["axle"], F["body"], F["barrel"]
        Q[FUSE], Q[LAUNCH] = F[FUSE], F[LAUNCH]
        for w, b in WHEELS.items():
            Q[b] = F[w]
            Q[WHEEL_PARENTS[w]] = F[WHEEL_PARENTS[w]]
        Q["bone_plunger"] = plunger
        return Q

    def leg(self, R, sd, pos, rot, face):
        """R with the leg of `sd` reaching its ankle to `pos`, the foot turned to `rot`, the knee bent
        forward (toward `face`): its bending plane given, so that a nearly straight leg does not flip."""
        th, ca, fo = f"bip01 {sd} thigh", f"bip01 {sd} calf", f"bip01 {sd} foot"
        if not hasattr(self, "_bend"):
            # the knee's hinge, fixed in the thigh's own frame (from the rest pose): the same axis
            # whatever the pose the leg is solved from
            n_rest = unit(np.cross(UP, self.facing(self.rest)))
            self._bend = {s_: rigid(self.rest[f"bip01 {s_} thigh"])[:3, :3].T @ n_rest for s_ in ("l", "r")}
        return self.mp.two_bone_ik(R, self.rig, th, ca, fo, pos, unit(face + UP * 0.1), self.body.hinge[th],
                                   self.body.hinge[ca], end_frame=rot, bend_normal=self._bend[sd])

    def crouch(self, Q, lean, drop, way=FWD, back=None, *, plant_feet=False):
        """Q lowered `drop` with his hips going back half as far (`back`), as one squats with a
        straight back, his torso tilted `lean` degrees toward `way` from the hips (negative: leaning
        back, his weight against the gun), his feet kept flat where they were."""
        face = self.facing(Q)
        back = HIPS_BACK * drop if back is None else back
        R = dict(Q)
        moved = drop > 1e-6 or back > 1e-6
        if moved:
            R = self.mp.translate(R, self.rig, "bip01", np.array([0.0, -drop, 0.0]) - face * back)
        if abs(lean) > 1e-6:
            axis = np.cross(UP, unit(way))
            R = self.mp.transform_branch(R, self.rig, "bip01 spine",
                                         self.mp.about(R["bip01 spine"][:3, 3], axis_rot(axis, math.radians(lean))))
        if moved or plant_feet:
            for sd in ("l", "r"):
                fo = f"bip01 {sd} foot"
                R = self.leg(R, sd, Q[fo][:3, 3], Q[fo][:3, :3], face)
        return R

    def reach_place(self):
        """Where he stands to take the rammer from the trail or lay it there: beside the place he
        holds it by, between it and his place by the gun, facing it."""
        if not hasattr(self, "_rp"):
            p = self.rammer_grip(self.stowed(self.F_dep))[[0, 2]]
            d = np.asarray(self.C[0], np.float64) - p
            d = d / max(float(np.linalg.norm(d)), 1e-9)
            self._rp = (p + d * REACH_DIST, np.array([-d[0], 0.0, -d[1]]))
        return self._rp

    def feet_between(self, R, A, B, t, t0, t1, first=None, *,
                     spans=((0.0, 0.55), (0.45, 1.0)), heights=(STEP_LIFT, STEP_LIFT)):
        """R with its feet stepping from where they stand in A to where they stand in B over [t0, t1],
        one foot then the other (`first`, or the one behind the way he goes), each lifted as it goes."""
        face = self.facing(R)
        way = (B["bip01 pelvis"][:3, 3] - A["bip01 pelvis"][:3, 3]) * [1, 0, 1]
        feet = sorted(("l", "r"), key=lambda sd: -float((A[f"bip01 {sd} foot"][:3, 3] * [1, 0, 1]) @ way))
        if first is not None:
            feet = [first, "r" if first == "l" else "l"]
        for sd, (start, end), height in zip(feet, spans, heights):
            v = ramp(t, t0 + start * (t1 - t0), t0 + end * (t1 - t0))
            fo = f"bip01 {sd} foot"
            fa, fb = A[fo], B[fo]
            travels = np.linalg.norm((fb[:3, 3] - fa[:3, 3]) * [1, 0, 1]) > 0.03
            lift = height * math.sin(math.pi * v) if travels else 0.0
            pos = (1 - v) * fa[:3, 3] + v * fb[:3, 3] + UP * lift
            R = self.leg(R, sd, pos, slerp_rot(rigid(fa)[:3, :3], rigid(fb)[:3, :3], v), face)
        return R

    def plant(self, R, A, B, u):
        """R (a blend of A and B) with its feet set on the ground between where they stand in A and in
        B: a blend of two stances otherwise lifts or sinks them."""
        face = self.facing(R)
        for sd in ("l", "r"):
            fo = f"bip01 {sd} foot"
            pos = (1 - u) * A[fo][:3, 3] + u * B[fo][:3, 3]
            rot = slerp_rot(rigid(A[fo])[:3, :3], rigid(B[fo])[:3, :3], u)
            R = self.leg(R, sd, pos, rot, face)
        return R

    def bar_grips(self, F, R):
        """{side: (palm, fingers, palm normal, elbow pole)}: each hand closed over the handspike, the
        palm on its top and back facing it, the fingers over it to the front, the elbow out and back."""
        to_world = F["body"] @ np.linalg.inv(self.l.design["body"])
        Rb = F["body"][:3, :3]
        xb, yb, zb = Rb @ X_AXIS, Rb @ UP, Rb @ FWD
        c0 = apply(to_world, [self.l.spike_centre])[0]
        out = {}
        for sd in ("r", "l"):
            hand = R[ARMS[sd][2]][:3, 3]
            sg = 1.0 if (hand - c0) @ xb >= 0 else -1.0
            d = unit(-zb * 0.45 + yb * 0.9)
            palm = c0 + xb * sg * SPIKE_GRIP + d * (SPIKE_R + 0.015)
            normal = -d
            finger = unit(np.cross(xb, normal))
            if finger @ zb < 0:
                finger = -finger
            out[sd] = (palm, finger, normal, unit(xb * sg * 0.8 - zb * 0.45 - yb * 0.3))
        return out

    def grip(self, R, F, sides=("r", "l")):
        for sd, (palm, finger, normal, pole) in self.bar_grips(F, R).items():
            if sd in sides:
                R = self.body.place_hand(R, sd, palm, finger, normal, pole)
        return R

    def miss(self, R, F, sides=("r", "l")):
        worst = 0.0
        for sd, (palm, _f, _n, _p) in self.bar_grips(F, R).items():
            if sd in sides:
                got = apply(R[ARMS[sd][2]], [self.body.palm_local[sd]])[0]
                worst = max(worst, float(np.linalg.norm(got - palm)))
        return worst

    def free_arms(self, R, face, swing=0.0):
        """His arms hanging by his sides, a little bent, swung `swing` (units) forward on the left and
        back on the right (negative: the other way)."""
        pel = R["bip01 pelvis"][:3, 3]
        xv = unit(np.cross(UP, face))
        for sd in ("r", "l"):
            sg = 1.0 if (R[ARMS[sd][2]][:3, 3] - pel) @ xv >= 0 else -1.0
            sw = swing * (1.0 if sd == "l" else -1.0)
            palm = pel + xv * sg * 0.25 - UP * 0.12 + face * (0.04 + sw)
            R = self.body.place_hand(R, sd, palm, -UP, -xv * sg, unit(-face * 0.6 + xv * sg * 0.4))
        return R

    def blend(self, A, B, bones, w):
        """A with each of `bones` (parents first) turned w of the way to B, in its parent's frame."""
        if w <= 0:
            return A
        if w >= 1:
            w = 1.0
        out = dict(A)
        order = [n.lower() for n in self.rig.names]
        bone_set, changed = set(bones), set()
        for i, n in enumerate(order):
            par = self.rig.parents[i]
            pn = order[par] if par >= 0 else None
            if n in bone_set:
                pa = A[pn] if pn else np.eye(4)
                pb = B[pn] if pn else np.eye(4)
                out[n] = (out[pn] if pn else np.eye(4)) @ blend_frames(np.linalg.inv(pa) @ A[n],
                                                                     np.linalg.inv(pb) @ B[n], w)
                changed.add(n)
            elif pn in changed and n != "bone_plunger":
                out[n] = out[pn] @ (np.linalg.inv(A[pn]) @ A[n])
                changed.add(n)
        return out

    # -- standing, pushing, stepping

    def idle_at(self, t, place):
        return self.placed(self.s.pose("idle", t % self.idle_d), place[0], place[1])

    def hold_place(self, clip):
        b0 = self.bar_world(self.held_bar(GRIP_H))
        return (np.array([b0[0], b0[2] - self.stand(clip)]), FWD)

    def stand(self, clip):
        """How far behind the trail's end he stands to push in `clip` (its first frame): the farthest
        his hands still close on the handspike from."""
        if clip in self._stand:
            return self._stand[clip]
        best = None
        for st in np.arange(STAND_MAX, -0.21, -0.02):
            R, F = self.pushing(clip, 0.0, st)
            m = self.miss(R, F)
            if best is None or m < best[1] - 1e-4:
                best = (st, m)
            if m < GRASP:
                break
        self._stand[clip] = float(best[0])
        return self._stand[clip]

    def pushing(self, clip, t, stand=None, spin=0.0, sides=("r", "l"), lean=HAUL_LEAN, knees=HAUL_KNEES, h=None):
        """(pose, gun frames) of him pushing: the stock clip's gunner at t behind the trail's end, the
        trail's end held at GRIP_H rising and falling with his pelvis, his hands on the handspike."""
        st = self.stand(clip) if stand is None else stand
        P = self.s.pose(clip, t)
        b0 = self.bar_world(self.held_bar(GRIP_H))
        G = self.placed(P, (b0[0], b0[2] - st), FWD)
        bob = P["bip01 pelvis"][1, 3] - self.s.pose(clip, 0.0)["bip01 pelvis"][1, 3]
        F = self.held_bar(GRIP_H + bob, spin) if h is None else self.held(h, spin)
        Q = self.compose(G, F, self.stowed(F))
        R = self.crouch(Q, lean, knees)
        return self.grip(R, F, sides), F

    def fit(self, base, F, way, palms):
        """(lean, knees) the fewest that let the hands of `palms` ({side: point}, or None: the
        handspike) reach from `base` (a full pose)."""
        best = None
        for lean in np.arange(0.0, 70.1, 5.0):
            for drop in np.arange(0.0, 0.86, 0.05):
                R = self.crouch(base, lean, drop, way)
                if palms is None:
                    R = self.grip(R, F)
                    m = self.miss(R, F)
                else:
                    m = 0.0
                    for sd, p in palms.items():
                        R, mm = self.g._hand(R, self.rig, self.body, sd, 1.0, p, R[ARMS[sd][2]][:3, :3], {}, {})
                        m = max(m, mm)
                # a squat with a straight back: the knees before the lean
                cost = (lean / 45.0) ** 2 + (drop / 0.85) ** 2
                if m < GRASP:
                    if best is None or best[3] >= GRASP or cost < best[0]:
                        best = (cost, lean, drop, m)
                    break
                if best is None or (best[3] >= GRASP and m < best[3]):
                    best = (99.0, lean, drop, m)
        return float(best[1]), float(best[2]), float(best[3])

    # -- the clips

    def clip(self, name, times):
        fn = {"walk": self._walk, "idle": self._idle, "cheer": self._cheer, "unlimber": self._unlimber,
              "limber": self._limber, "combatdeath": self._death, "bombard_death": self._bombard_death,
              "bombard_walk": self._bombard_walk}[name]
        poses, rep = fn(np.asarray(times, np.float64))
        rep.setdefault("lean", HAUL_LEAN)
        rep.setdefault("drop", HAUL_KNEES)
        rep.setdefault("windows", {})
        rep["miss"] = float(rep.get("miss", 0.0))
        return poses, rep

    def _loop(self, clip, times, spin_turns):
        D = float(times[-1])
        out, worst = [], 0.0
        for t in times:
            spin = self.spin_sign * 2 * math.pi * spin_turns * t / D
            R, F = self.pushing(clip, t, spin=spin)
            worst = max(worst, self.miss(R, F))
            out.append(R)
        return out, {"bar": {"r": [(0.0, D)], "l": [(0.0, D)]}, "miss": worst, "stand": self.stand(clip)}

    def _walk(self, times):
        D = float(times[-1])
        turns = max(1, int(round(HAUL_SPEED * D / (2 * math.pi * self.l.wheel_r))))
        poses, rep = self._loop("walk", times, turns)
        rep["turns"] = turns
        return poses, rep

    def _idle(self, times):
        return self._loop("idle", times, 0)

    def _cheer(self, times):
        D = float(times[-1])
        out, worst = [], 0.0
        for t in times:
            R, F = self.pushing("idle", (t / D) * self.idle_d)
            worst = max(worst, self.miss(R, F, ("l",)))
            w = ramp(t, 0.15, 0.45) * (1 - ramp(t, D - 0.55, D - 0.15))
            if w > 0:
                Pc = self.s.pose("cheer", t)
                ch = rigid(R["bip01 spine1"]) @ np.linalg.inv(rigid(Pc["bip01 spine1"]))
                Rc = dict(R)
                for b in self.arm["r"]:
                    Rc[b] = ch @ Pc[b]
                R = self.blend(R, Rc, self.arm["r"], w)
            out.append(R)
        return out, {"bar": {"l": [(0.0, D)], "r": [(0.0, 0.15), (D - 0.15, D)]}, "miss": worst}

    def _ground(self):
        """(lean, knees) of his crouch with his hands on the handspike of the trail on the ground."""
        if "ground" not in self.report:
            H = self.hold_place("idle")
            base = self.compose(self.idle_at(0.0, H), self.F_dep, self.stowed(self.F_dep))
            self.report["ground"] = self.fit(base, self.F_dep, FWD, None)
        return self.report["ground"]

    def _reach(self):
        """(lean, knees, the right hand's pose) of his reach to the rammer laid on the trail from his
        place by the gun."""
        if "reach" not in self.report:
            Sf = self.stowed(self.F_dep)
            p = self.rammer_grip(Sf)
            base = self.compose(self.idle_at(RAMMER_REACH_PHASE, self.reach_place()), self.F_dep, Sf)
            way = unit((p - base["bip01 spine"][:3, 3]) * [1, 0, 1])
            lean, drop, m = self.fit(base, self.F_dep, way, {self.rammer_side: p})
            self.report["reach"] = (lean, drop, m, way)
        return self.report["reach"]

    def _reaching(self, t, w, t_base):
        """The pose at his place reaching (w of the way) for the rammer on the trail."""
        lean, drop, _m, way = self._reach()
        Sf = self.stowed(self.F_dep)
        rp = self.reach_place()
        base = self.compose(self.idle_at(t_base, rp), self.F_dep, Sf)
        R = self.crouch(base, lean * w, drop * w, way, plant_feet=True)
        R = self.free_arms(R, rp[1])
        sd = self.rammer_side
        # Look and lean into the reach before the hand closes over the pole.
        reach = smooth01((w - 0.12) / 0.88)
        R, _m = self.g._hand(R, self.rig, self.body, sd, reach, self.rammer_grip(Sf), R[ARMS[sd][2]][:3, :3], {}, {})
        return R

    def watch_rammer(self, pose, t, beats):
        weight = ramp(t, *beats["look"]) * (1.0 - ramp(t, *beats["look_up"]))
        if weight <= 0.0:
            return pose
        head = pose["bip01 head"]
        # The insurgent mesh faces -Z in its head bone. Lead with the eyes
        # while the feet move, then look up as the rammer clears the trail.
        eyes = apply(head, [[-0.10, 0.0, -0.07]])[0]
        face = unit(-head[:3, 2])
        toward = unit(self.rammer_grip(self.stowed(self.F_dep)) - eyes)
        axis = np.cross(face, toward)
        if np.linalg.norm(axis) < 1e-6:
            return pose
        angle = math.acos(np.clip(face @ toward, -1.0, 1.0))
        turn = axis_rot(unit(axis), min(angle, math.radians(33.0)) * weight)
        return self.mp.transform_branch(pose, self.rig, "bip01 head", self.mp.about(head[:3, 3], turn))

    def release_trail(self, held, stowed, lean, drop, progress):
        """Let go with his weight still low, ready to step into the reach."""
        weight = 1.0 - 0.55 * progress
        base = self.compose(held, self.F_dep, stowed)
        crouched = self.crouch(base, lean * weight, drop * weight, plant_feet=True)
        free = self.free_arms(crouched, FWD)
        grip = self.grip(crouched, self.F_dep)
        return self.blend(free, grip, self.arm["r"] + self.arm["l"], 1.0 - progress)

    def low_diagonal_step(self, t, start, end, first, target):
        """Shift the weight over the lead foot and begin reaching as the feet gather."""
        u = ramp(t, start, end)
        pose = self.blend(first, target, self.gunner, u)
        # Stay below the upright idle stance while moving between the two grips.
        shift = 0.14 * math.sin(math.pi * u) ** 2
        pose = self.mp.translate(pose, self.rig, "bip01", UP * shift)
        return self.feet_between(pose, first, target, t, start, end,
                                 spans=((0.04, 0.63), (0.50, 0.94)), heights=(0.065, 0.038))

    def _unlimber(self, times):
        b = UNLIMBER_BEATS
        H = self.hold_place("idle")
        held = self.idle_at(0.0, H)
        lean_g, drop_g, _m = self._ground()
        Sf = self.stowed(self.F_dep)
        grab = self._reaching(b["approach"][1], 1.0, RAMMER_REACH_PHASE)
        released = self.release_trail(held, Sf, lean_g, drop_g, 1.0)
        rel_grab = np.linalg.inv(rigid(grab[ARMS[self.rammer_side][2]])) @ Sf
        out = []
        for t in times:
            if t <= b["lower"][1]:
                u = ramp(t, *b["lower"])
                R = self.trail_pose(held, 1.0 - u, lean_g, drop_g)
            elif t <= b["release"][1]:
                u = ramp(t, *b["release"])
                R = self.release_trail(held, Sf, lean_g, drop_g, u)
            elif t <= b["approach"][1]:
                R = self.low_diagonal_step(t, *b["approach"], released, grab)
            else:
                # Pull the pole clear before taking the short step back into position.
                start, end = b["settle"]
                u = ramp(t, start, end)
                R = self.feet_between(self.blend(grab, self.combat, self.gunner, u), grab, self.combat, t,
                                      start + 0.10, end)
                hand = rigid(R[ARMS[self.rammer_side][2]])
                R["bone_plunger"] = hand @ self.turn_in_hand(rel_grab, self.rel_combat, u)
                R = self._gun(R, self.F_dep)
            out.append(self.watch_rammer(R, t, b))
        return out, {"bar": {"r": [(0.0, b["lower"][1])], "l": [(0.0, b["lower"][1])]},
                     "rammer": {self.rammer_side: [(b["approach"][1], float(times[-1]))]},
                     "ground": self.report["ground"], "reach": self.report["reach"][:3]}

    def _gun(self, R, F):
        R = dict(R)
        R[AXLE], R[BODY], R[BARREL] = F["axle"], F["body"], F["barrel"]
        R[FUSE], R[LAUNCH] = F[FUSE], F[LAUNCH]
        for w, b in WHEELS.items():
            R[b] = F[w]
            R[WHEEL_PARENTS[w]] = F[WHEEL_PARENTS[w]]
        return R

    def _limber(self, times):
        b = LIMBER_BEATS
        H = self.hold_place("idle")
        held = self.idle_at(0.0, H)
        lean_g, drop_g, _m = self._ground()
        Sf = self.stowed(self.F_dep)
        lay = self._reaching(b["lay"][1], 1.0, b["lay"][1])
        rel_lay = np.linalg.inv(rigid(lay[ARMS[self.rammer_side][2]])) @ Sf
        end = self.trail_pose(held, 1.0, lean_g, drop_g)
        lift_start = self.trail_pose(held, 0.0, lean_g, drop_g)
        reach_lean, reach_drop, _m, way = self._reach()
        rp = self.reach_place()
        beside = self.compose(self.idle_at(b["lay"][1], rp), self.F_dep, Sf)
        low = self.crouch(beside, 0.55 * reach_lean, 0.72 * reach_drop, way)
        released = self.free_arms(low, rp[1])
        out = []
        for t in times:
            if t <= b["hold"][1]:
                R = dict(self.combat)
            elif t <= b["lay"][1]:
                # a step up to the rammer's place on the trail, laying it there
                u = ramp(t, *b["lay"])
                R = self.feet_between(self.blend(self.combat, lay, self.gunner, u), self.combat, lay, t, *b["lay"])
                R["bone_plunger"] = rigid(R[ARMS[self.rammer_side][2]]) @ self.turn_in_hand(self.rel_combat, rel_lay, u)
                R = self._gun(R, self.F_dep)
            elif t <= b["release"][1]:
                u = ramp(t, *b["release"])
                R = self.plant(self.blend(lay, released, self.gunner, u), lay, released, u)
                R["bone_plunger"] = Sf
            elif t <= b["approach"][1]:
                R = self.low_diagonal_step(t, *b["approach"], released, lift_start)
            elif t <= b["lift"][1]:
                u = ramp(t, *b["lift"])
                R = self.trail_pose(held, u, lean_g, drop_g)
            else:
                R = end
            out.append(self.watch_rammer(R, t, b))
        return out, {"bar": {"r": [(b["lift"][0], float(times[-1]))], "l": [(b["lift"][0], float(times[-1]))]},
                     "rammer": {self.rammer_side: [(0.0, b["lay"][1])]},
                     "ground": self.report["ground"], "reach": self.report["reach"][:3]}

    # -- the gun breaking

    def _break_ends(self):
        """The broken gun's resting places (deployed, in the world): the carriage's tilt (radians,
        about the line from the left wheel's foot to the trail's end) that sets the bare right axle
        end on the ground; the torn wheel lying flat outside it; the barrel on the ground beside the
        carriage; the gun's outward and forward ways."""
        if hasattr(self, "_brk"):
            return self._brk
        l = self.l
        D = l.design["body"]
        p0 = l.wheels["wheel_l"] - np.array([0.0, l.wheel_r, 0.0])
        axis = unit(l.trail - p0)

        def tilt(th):
            M = framed(axis_rot(axis, th), np.zeros(3))
            M[:3, 3] = p0 - M[:3, :3] @ p0
            return M
        to_world = self.F_dep["body"] @ np.linalg.inv(D)
        best = None
        for th in np.radians(np.arange(-45.0, 45.01, 0.25)):
            y = apply(to_world @ tilt(th), [l.wheels["wheel_r"]])[0][1]
            if best is None or abs(y - HUB_REST) < best[1]:
                best = (th, abs(y - HUB_REST))
        th = float(best[0])
        hub_l = self.F_dep["wheel_l"][:3, 3]
        hub_r = self.F_dep["wheel_r"][:3, 3]
        out = unit((hub_r - hub_l) * [1, 0, 1])
        fwd = unit((self.F_dep["body"][:3, :3] @ FWD) * [1, 0, 1])
        # the wheel: tipped over outward, a little turned, lying flat
        W0 = self.F_dep["wheel_r"]
        R_tip = None
        for sg in (1.0, -1.0):
            Rt = axis_rot(fwd, sg * math.pi / 2)
            if (Rt @ UP) @ out > 0:
                R_tip = Rt
        W1 = framed(axis_rot(UP, math.radians(20.0)) @ R_tip @ W0[:3, :3],
                    np.r_[(W0[:3, 3] + out * 0.42 - fwd * 0.12)[[0]], WHEEL_REST, (W0[:3, 3] + out * 0.42 - fwd * 0.12)[[2]]])
        # the barrel: on the ground beside the carriage, its axis level, turned and rolled a little
        B0 = self.F_dep["barrel"]
        a0 = B0[:3, :3] @ FWD
        a1 = axis_rot(UP, math.radians(-18.0)) @ unit(a0 * [1, 0, 1])
        R1 = axis_rot(a1, math.radians(70.0)) @ rotation_between(a0, a1) @ B0[:3, :3]
        c1 = B0[:3, 3] + out * 0.45 + fwd * 0.05
        c1[1] = l.barrel_radius * 1.25
        self._brk = dict(theta=th, tilt=tilt, out=out, fwd=fwd, wheel=W1, barrel=framed(R1, c1))
        return self._brk

    def _arc(self, A, B, u, hop=0.0, bounce=0.03):
        """A frame u of the way from A to B as a thing falls: level ease, a hop up, gravity down, a
        small bounce as it lands; its turn eased."""
        u = min(max(float(u), 0.0), 1.0)
        p = (1 - u) * A[:3, 3] + u * B[:3, 3]
        p[1] = A[1, 3] + (B[1, 3] - A[1, 3]) * u * u + hop * 4 * u * (1 - u)
        if u > 0.85:
            p[1] += bounce * math.sin(math.pi * (u - 0.85) / 0.15)
        return framed(slerp_rot(A[:3, :3], B[:3, :3], smooth01(u)), p)

    def broken(self, t, base_fn, rammer_start, rammer_window=None):
        """The gun's frames at t as it breaks, from base_fn(t) (the unbroken gun) and the rammer's
        frame at its window's start (it falls from there)."""
        bk, br = dict(BREAK_BEATS), self._break_ends()
        if rammer_window:
            bk["rammer"] = rammer_window
        D = self.l.design["body"]

        def intact(tt):
            th = br["theta"] * smooth01((tt - bk["tilt"][0]) / (bk["tilt"][1] - bk["tilt"][0]))
            # the tilt eased in, as a fall: slow, then quick to the ground
            Fb = base_fn(tt)
            return self.from_body(Fb["body"] @ np.linalg.inv(D) @ br["tilt"](th) @ D)
        F = intact(t)
        w0, w1 = bk["wheel"]
        if t > w0:
            W = self._arc(intact(w0)["wheel_r"], br["wheel"], (t - w0) / (w1 - w0), hop=0.05)
            F["wheel_r"] = W
            F[WHEEL_PARENTS["wheel_r"]] = W
        b0, b1 = bk["barrel"]
        if t > b0:
            self.barrel_on(F, self._arc(intact(b0)["barrel"], br["barrel"], (t - b0) / (b1 - b0), hop=0.12))
        r0, r1 = bk["rammer"]
        Sr = rammer_start
        a = Sr[:3, 1]
        a_h = unit(a * [1, 0, 1]) if np.linalg.norm(a * [1, 0, 1]) > 0.2 else br["fwd"]
        Rr = rotation_between(a, a_h) @ Sr[:3, :3]
        foot = Sr[:3, 3] + br["out"] * 0.55
        foot[1] = 0.03
        F["rammer"] = self._arc(Sr, framed(Rr, foot), (t - r0) / (r1 - r0), hop=0.04) if t > r0 else None
        return F

    # -- moving the deployed gun (upright one-hand push on the handspike, rammer in the other hand)

    def one_hand_bar_grip(self, F, R, side):
        """(palm, fingers, palm normal, elbow pole) of `side` gripping near the centre of the handspike."""
        to_world = F["body"] @ np.linalg.inv(self.l.design["body"])
        Rb = F["body"][:3, :3]
        xb, yb, zb = Rb @ X_AXIS, Rb @ UP, Rb @ FWD
        c0 = apply(to_world, [self.l.spike_centre])[0]
        hand = R[ARMS[side][2]][:3, 3]
        sg = 1.0 if (hand - c0) @ xb >= 0 else -1.0
        d = unit(-zb * 0.45 + yb * 0.9)
        palm = c0 + xb * sg * BOMBARD_BAR_OFF + d * (SPIKE_R + 0.015)
        normal = -d
        finger = unit(np.cross(xb, normal))
        if finger @ zb < 0:
            finger = -finger
        return palm, finger, normal, unit(xb * sg * 0.8 - zb * 0.45 - yb * 0.3)

    def _bombard_push_pose(self, t, stand, side_dir, spin=0.0):
        """(pose, free-hand miss) of walking upright behind the trail, lifting/pushing the handspike
        with his free hand while carrying the rammer upright in his other hand."""
        sd = self.rammer_side
        other = "r" if sd == "l" else "l"
        P = self.s.pose("walk", t)
        b0 = self.bar_world(self.held_bar(GRIP_H))
        xz = (b0 - side_dir * BOMBARD_SIDE_SHIFT - FWD * stand)[[0, 2]]
        G = self.placed(P, xz, FWD)
        bob = P["bip01 pelvis"][1, 3] - self.s.pose("walk", 0.0)["bip01 pelvis"][1, 3]
        F = self.held_bar(GRIP_H + bob, spin)
        Q = self.compose(G, F, None)
        R = self.crouch(Q, HAUL_LEAN, HAUL_KNEES)
        # rammer hand carried upright with his chest, lifted slightly so the pole's foot clears the ground
        stance_chest = rigid(self.combat["bip01 spine1"])
        chest = rigid(R["bip01 spine1"])
        hand = chest @ np.linalg.inv(stance_chest) @ rigid(self.combat[ARMS[sd][2]])
        wrist = hand[:3, 3] + UP * BOMBARD_RAMMER_LIFT
        pole = unit(chest[:3, :3] @ np.linalg.inv(stance_chest[:3, :3]) @ (
            self.combat[ARMS[sd][1]][:3, 3] - 0.5 * (self.combat[ARMS[sd][0]][:3, 3] + self.combat[ARMS[sd][2]][:3, 3])))
        up, fore, hd = ARMS[sd]
        R = self.mp.two_bone_ik(R, self.rig, up, fore, hd, wrist, pole, self.body.hinge[up], self.body.hinge[fore],
                                end_frame=hand[:3, :3])
        # tilt the rammer slightly back (~10 deg) so it rides like a carried staff clear of his hat/ground
        R["bone_plunger"] = rigid(R[hd]) @ self.rel_combat
        # free hand gripping the handspike near its centre
        palm, finger, normal, epole = self.one_hand_bar_grip(F, R, other)
        R = self.body.place_hand(R, other, palm, finger, normal, epole)
        got = apply(R[ARMS[other][2]], [self.body.palm_local[other]])[0]
        return self._gun(R, F), float(np.linalg.norm(got - palm))

    def _bombard_walk(self, times):
        D = float(times[-1])
        turns = max(1, int(round(BOMBARD_SPEED * D / (2 * math.pi * self.l.wheel_r))))
        sd = self.rammer_side
        other = "r" if sd == "l" else "l"
        G0 = self.placed(self.s.pose("walk", 0.0), (0.0, 0.0), FWD)
        side_dir = unit((G0[ARMS[other][0]][:3, 3] - G0["bip01 pelvis"][:3, 3]) * [1, 0, 1])
        # stand as far behind the handspike as lets his free hand close on it across the whole stride
        best = None
        for st in np.arange(STAND_MAX, -0.21, -0.02):
            m = max(self._bombard_push_pose(tt, st, side_dir, 0.0)[1] for tt in np.arange(8) * D / 8)
            if best is None or m < best[1] - 1e-4:
                best = (st, m)
            if m < GRASP:
                break
        st = float(best[0])
        out, worst = [], 0.0
        for t in times:
            spin = self.spin_sign * 2 * math.pi * turns * t / D
            R, m = self._bombard_push_pose(t, st, side_dir, spin)
            worst = max(worst, m)
            out.append(R)
        return out, {"bar": {other: [(0.0, D)]}, "rammer": {sd: [(0.0, D)]},
                     "miss": worst, "turns": turns, "stand": st, "lean": HAUL_LEAN, "drop": HAUL_KNEES}

    # -- the deployed clips' joins

    def ease_ends(self, times, poses, start=None, end=None):
        """The poses with their first `start` seconds stepping out of his stance by the gun into the
        clip, and their last `end` seconds stepping back into it: his body blended, his feet stepping
        from where they stand to where the clip's are, the rammer with his hand."""
        D = float(times[-1])
        S = self.combat
        sd = self.rammer_side
        hand = ARMS[sd][2]

        def rel(P):
            return np.linalg.inv(rigid(P[hand])) @ rigid(P["bone_plunger"])

        def crossing(seq):
            """How far, at worst, his feet cross over the steps (the left foot gone right of the
            right foot, as he faces)."""
            worst = 0.0
            for R in seq:
                xv = unit(np.cross(UP, self.facing(R)))
                worst = max(worst, float((R["bip01 l foot"][:3, 3] - R["bip01 r foot"][:3, 3]) @ xv))
            return worst

        def window(sel, A_of, B_of, t0, t1, a_to_b):
            best = None
            for first in ("l", "r"):
                seq = []
                for t, P in sel:
                    A, B = (S, P) if a_to_b else (P, S)
                    w = ramp(t, t0, t1)
                    R = self.feet_between(self.blend(A, B, self.gunner, w), A, B, t, t0, t1, first)
                    R["bone_plunger"] = rigid(R[hand]) @ self.turn_in_hand(rel(A), rel(B), w)
                    seq.append(R)
                c = crossing(seq)
                if best is None or c < best[0]:
                    best = (c, seq)
            return best[1]
        frames = list(zip(times, poses))
        out = [P for _t, P in frames]
        if start:
            idx = [i for i, (t, _P) in enumerate(frames) if t < start]
            for i, R in zip(idx, window([frames[i] for i in idx], None, None, 0.0, start, True)):
                out[i] = R
        if end:
            idx = [i for i, (t, _P) in enumerate(frames) if t > D - end]
            for i, R in zip(idx, window([frames[i] for i in idx], None, None, D - end, D, False)):
                out[i] = R
        return out

    def pad_ends(self, times, poses, pad_in=0.0, pad_out=0.0, fps=30.0):
        """Prepend `pad_in` seconds stepping from his combat stance into poses[0] and append
        `pad_out` seconds stepping from poses[-1] back into his combat stance (keeping every frame
        of the original clip untouched in the middle)."""
        S = self.combat
        sd = self.rammer_side
        hand = ARMS[sd][2]
        right_l = rigid(self.rest["bip01 pelvis"])[:3, :3].T @ X_AXIS

        def rel(P):
            return np.linalg.inv(rigid(P[hand])) @ rigid(P["bone_plunger"])

        def pelvis_right(R):
            rv = (rigid(R["bip01 pelvis"])[:3, :3] @ right_l) * [1, 0, 1]
            return unit(rv) if np.linalg.norm(rv) > 1e-6 else X_AXIS

        def crossing(seq):
            worst = -1e9
            for R in seq:
                rv = pelvis_right(R)
                for b in ("foot", "toe0"):
                    worst = max(worst, float((R[f"bip01 l {b}"][:3, 3] - R[f"bip01 r {b}"][:3, 3]) @ rv))
            return worst

        def bridge(A, B, dur):
            n = max(2, int(round(dur * fps)))
            ts = np.linspace(0.0, dur, n, endpoint=False)
            mid = 0.5 * dur
            best = None
            for out_arc in (0.0, 0.08, 0.16, 0.24):
                for first in ("l", "r"):
                    feet = [first, "r" if first == "l" else "l"]
                    windows = {feet[0]: (0.0, mid + 0.05 * dur), feet[1]: (mid - 0.05 * dur, dur)}
                    seq = []
                    for t in ts:
                        w = ramp(t, 0.0, dur)
                        R = self.blend(A, B, self.gunner, w)
                        face = self.facing(R)
                        rv = pelvis_right(R)
                        for fsd, (w0, w1) in windows.items():
                            v = ramp(t, w0, w1)
                            fo = f"bip01 {fsd} foot"
                            fa, fb = A[fo], B[fo]
                            lift = STEP_LIFT * math.sin(math.pi * v) if np.linalg.norm((fb[:3, 3] - fa[:3, 3]) * [1, 0, 1]) > 0.03 else 0.0
                            side_sg = -1.0 if fsd == "l" else 1.0
                            pos = ((1 - v) * fa[:3, 3] + v * fb[:3, 3]
                                   + UP * lift + rv * (side_sg * out_arc * math.sin(math.pi * v)))
                            R = self.leg(R, fsd, pos, slerp_rot(rigid(fa)[:3, :3], rigid(fb)[:3, :3], v), face)
                        R["bone_plunger"] = rigid(R[hand]) @ self.turn_in_hand(rel(A), rel(B), w)
                        seq.append(R)
                    c = crossing(seq)
                    if best is None or c < best[0]:
                        best = (c, seq)
                if best[0] <= 0.0:
                    break
            return ts, best[1]

        t_parts, p_parts = [], []
        if pad_in > 1e-6:
            ts, seq = bridge(S, poses[0], pad_in)
            t_parts.append(ts)
            p_parts.extend(seq)
        t_parts.append(np.asarray(times, np.float64) + pad_in)
        p_parts.extend(poses)
        if pad_out > 1e-6:
            ts, seq = bridge(poses[-1], S, pad_out)
            # drop duplicate start frame (poses[-1] is already the last frame of the middle), add final S
            t_parts.append(ts[1:] + pad_in + float(times[-1]))
            p_parts.extend(seq[1:])
            t_parts.append(np.array([pad_in + float(times[-1]) + pad_out]))
            p_parts.append(dict(S))
        return np.concatenate(t_parts), p_parts

    def _death(self, times):
        b = DEATH_BEATS
        start, F0 = self.pushing("idle", 0.0)
        h0 = F0["h"]
        P0 = self.s.pose("combatdeath", 0.0)
        H = (start["bip01 pelvis"][:3, 3][[0, 2]], self.facing(start))
        def trail_h(t):
            if t <= b["fall"][0]:
                return h0
            if t <= b["fall"][1]:
                u = (t - b["fall"][0]) / (b["fall"][1] - b["fall"][0])
                return h0 * (1 - u * u)
            if t <= b["bounce"][1]:
                return 0.04 * math.sin(math.pi * (t - b["bounce"][0]) / (b["bounce"][1] - b["bounce"][0]))
            return 0.0

        def base(t):
            return self.held(max(trail_h(t), 0.0))
        r0 = BREAK_BEATS["rammer"][0]
        rammer_start = self.stowed(self.broken(r0, base, np.eye(4)) | {"h": 0.0})
        out = []
        for t in times:
            F = self.broken(t, base, rammer_start)
            Q = self.compose(self.fall(start, t), F, F["rammer"] if F["rammer"] is not None else self.stowed(F))
            out.append(self._gun(Q, F) | {"bone_plunger": Q["bone_plunger"]})
        return out, {"bar": {"r": [(0.0, 0.03)], "l": [(0.0, 0.03)]}}

    def fall(self, start, t):
        """His fall at t from the stance `start`: the stock gunner's own fall (his skeleton's), its first
        pose's pelvis over his and facing his way, its travel over the ground cut to DEATH_TRAVEL (the
        owner, 2026-12-01: the stock fall's long dive did not look natural; he drops near where he
        stood); `start` blended into it over the first quarter second (his hands leave the handspike
        or the rammer as he goes)."""
        P0 = self.s.pose("combatdeath", 0.0)
        Pd = self.s.pose("combatdeath", t)
        place = (start["bip01 pelvis"][:3, 3][[0, 2]], self.facing(start))
        Rz = axis_rot(UP, heading(place[1]) - heading(self.facing(P0)))
        o0 = P0["bip01"][:3, 3]
        shift = (Pd["bip01"][:3, 3] - o0) * [1, 0, 1] * (DEATH_TRAVEL - 1.0)   # the travel taken back
        M = np.eye(4)
        M[:3, :3] = Rz
        M[:3, 3] = np.array([place[0][0], 0.0, place[0][1]]) - Rz @ (P0["bip01 pelvis"][:3, 3] * [1, 0, 1]) + Rz @ shift
        G = {k: M @ Pd[k] for k in self.gunner if k in Pd}
        Q = dict(start)
        Q.update(G)
        w = 1 - ramp(t, 0.0, FALL_BLEND)
        if w > 0:
            Q = self.plant(self.blend(Q, start, self.gunner, w), Q, start, w)
        # no hop (the owner, 2026-12-01: he jumped to die): his feet stay where he stood while his body
        # sinks, his knees giving way, until his hips are low; then his legs go out as he lies
        wp = 1 - ramp(t, *FEET_HELD)
        if wp > 0:
            face = self.facing(start)
            P = dict(Q)
            for sd in ("l", "r"):
                fo = f"bip01 {sd} foot"
                P = self.leg(P, sd, start[fo][:3, 3], start[fo][:3, :3], face)
            legs = [f"bip01 {sd} {b}" for sd in ("l", "r") for b in ("thigh", "calf", "foot", "toe0", "toe0nub")]
            Q = self.blend(Q, P, [b for b in legs if b in Q], wp)
        return {k_: Q[k_] for k_ in self.gunner}

    def _bombard_death(self, times):
        """Killed deployed: he falls from his place by the gun as the stock gunner does, the rammer
        drops from his hand, the gun breaks."""
        b = DEATH_BEATS
        P0 = self.s.pose("combatdeath", 0.0)
        start = self.combat
        place = self.C

        def base(t):
            return self.F_dep
        rammer_start = rigid(start["bone_plunger"])
        out = []
        for t in times:
            F = self.broken(t, base, rammer_start, rammer_window=(0.05, 0.60))
            # until the rammer falls it stays where his hand let it go
            pl = F["rammer"] if F["rammer"] is not None else rammer_start
            Q = self.compose(self.fall(start, t), F, pl)
            out.append(self._gun(Q, F) | {"bone_plunger": pl})
        return out, {}


def ease_deployed(stock, car, gun, combat, done):
    """The reload padded with real steps out of and back into his stance by the gun (preserving all
    of the stock reload's own walking steps in the middle), and the shot's end eased back into his
    stance (done changed in place)."""
    h = Haul(stock, car, gun, combat)
    if "reload" in done:
        times, _poses, _frames, new, rep = done["reload"]
        new_t, new_p = h.pad_ends(times, new, pad_in=RELOAD_PAD, pad_out=RELOAD_PAD)
        rep = dict(rep)
        for key in ("windows", "held"):
            if rep.get(key):
                rep[key] = {k: [(w[0] + RELOAD_PAD, w[1] + RELOAD_PAD) + tuple(w[2:]) for w in ws]
                            for k, ws in rep[key].items()}
        done["reload"] = (new_t, None, None, new_p, rep)
    if "attack" in done:
        times, poses, frames, new, rep = done["attack"]
        D = float(times[-1])
        hi = D - ATTACK_EASE

        def cut(ws):
            out = []
            for w in ws:
                t0, t1 = w[0], min(w[1], hi)
                if t1 > t0 + 1e-6:
                    out.append((t0, t1) + tuple(w[2:]))
            return out
        rep = dict(rep)
        for key in ("windows", "held"):
            if rep.get(key):
                rep[key] = {k: cut(v) for k, v in rep[key].items()}
        done["attack"] = (times, poses, frames, h.ease_ends(times, new, end=ATTACK_EASE), rep)


def clip_duration(stock, clip):
    """A written clip's length: its own (HAUL_DURATION), padded reload, or its stock clip's."""
    if clip == "reload":
        return float(stock.clips["reload"].duration + 2.0 * RELOAD_PAD)
    return float(HAUL_DURATION.get(clip) or stock.clips[STOCK_OF.get(clip, clip)].duration)


def out_model(clip):
    """The model a written clip shows: the hitched ones, made anew, the stripped one too."""
    return "stripped" if clip in HAUL_CLIPS else CLIP_MODEL[clip]


def haul_all(stock, car, gun, combat, only=None, fps=30.0):
    """{clip: (times, None, None, poses, report)} of the hitched clips, made anew."""
    h = Haul(stock, car, gun, combat)
    out = {}
    for clip in HAUL_CLIPS:
        if only and clip not in only:
            continue
        D = clip_duration(stock, clip)
        n = max(2, int(round(D * fps)) + 1)
        times = np.linspace(0.0, D, n)
        poses, rep = h.clip(clip, times)
        # every bone the clip does not write at the model's rest, as the game will hold it: a bone
        # written is written in its parent's frame (the deployed stance's falconet master, carried in
        # with it, put the launch point 4 units off)
        keep = set(h.gunner) | set(OUR_BONES) | {"bone_plunger"}
        poses = [{n: (m if n in keep else h.rest[n]) for n, m in P.items()} for P in poses]
        rep["gunner"] = True
        out[clip] = (times, None, None, poses, rep)
    return out


def balance_axle_reference(bones, deployed_q):
    """Keep the beam on the short arc when Granny blends deployed clips.

    The game uses the skeleton's local rest quaternion to choose the sign
    of each sample. The falconet rest axis is almost 180 degrees from the
    adapted gun, putting walk and idle on opposite sides of that reference.
    Move it halfway toward the adapted pose and counter-transform its
    immediate children so their rest-space placement and inverse binds stay valid.
    """
    from aoe3game.gr2_anim import frame, matrix_quat, slerp

    axis = next(i for i, bone in enumerate(bones) if bone.values["Name"].lower() == AXLE)
    axle = bones[axis]
    bind = axle.values["Transform"]
    old = frame(bind[1:4], bind[4:8])
    halfway = slerp(np.asarray(bind[4:8]), deployed_q, 0.5)
    new = frame(bind[1:4], halfway)
    axle.values["Transform"] = (bind[0] | 2, *bind[1:4], *halfway, *bind[8:])
    compensate = np.linalg.solve(new, old)
    for child in bones:
        if child.values["ParentIndex"] != axis:
            continue
        t = child.values["Transform"]
        local = compensate @ frame(t[1:4], t[4:8])
        q = matrix_quat(local[:3, :3])
        child.values["Transform"] = (t[0] | 3, *local[:3, 3], *q, *t[8:])


class Pack:
    """The leather cannon's two models (the falconet's, with and without the horse, its cannon mesh
    taken out, the leather cannon's pieces put in on the same bones, those bones' rest moved to the
    leather cannon's) and its clips."""

    def __init__(self, stock, carriage):
        self.s, self.c = stock, carriage

    def rest_frames(self, model):
        P = self.s.rest(model)
        F = self.c.frames(P)
        out = {AXLE: F["axle"], BODY: F["body"], BARREL: F["barrel"], FUSE: F[FUSE], LAUNCH: F[LAUNCH]}
        for w, b in WHEELS.items():
            out[b] = F[w]
            out[WHEEL_PARENTS[w]] = F[WHEEL_PARENTS[w]]
        return P, F, out

    def model(self, model, outfit=None):
        """The bytes of one of the two models; with `outfit` (a key of OUTFITS) the gunner wears that
        WoL soldier's body, and the horse is the donkey (DONKEY)."""
        from aoe3game import gr2, gr2_edit, gr2_parts
        from aoe3game.gr2_parts import _iwt, _transform
        from aoe3game.gr2_write import W, serialize
        s, l = self.s, self.c.l
        data = s.datas[model]
        doc = gr2.load(data)
        root = gr2_edit.copy_tree(doc)
        # 1. the falconet's cannon and its rammer out
        meshes = root.values["Meshes"]
        proto_binding = None
        for name in ("falconet", "screw_pole"):
            old = next(m for m in meshes if m.values.get("Name") == name)
            meshes.remove(old)
            root.values["VertexDatas"] = [v for v in root.values["VertexDatas"]
                                          if v is not old.values["PrimaryVertexData"]]
            root.values["TriTopologies"] = [t for t in root.values["TriTopologies"]
                                            if t is not old.values["PrimaryTopology"]]
            binding = root.values["Models"][0].values["MeshBindings"]
            proto_binding = proto_binding or next(b for b in binding if b.values["Mesh"] is old)
            root.values["Models"][0].values["MeshBindings"] = [b for b in binding if b.values["Mesh"] is not old]
        # 2. the cannon bones' rest: the leather cannon's, no scale
        P, F, ours = self.rest_frames(model)
        rig = s.rigs[model]
        worlds = dict(P)
        worlds.update(ours)
        for bw in root.values["Skeletons"][0].values["Bones"]:
            name = bw.values.get("Name").lower()
            if name not in ours:
                continue
            par = bw.values["ParentIndex"]
            pw = worlds[rig.names[par].lower()] if par >= 0 else np.eye(4)
            local = rigid(np.linalg.inv(pw) @ ours[name])
            bw.values["Transform"] = _transform(local)
            bw.values["InverseWorldTransform"] = _iwt(ours[name])
        if model == "stripped":
            from aoe3game.gr2_anim import matrix_quat

            deployed = self.c.frames(s.pose(REF, 0.0))["axle"]
            local = rigid(np.linalg.solve(worlds["bone_mastercannon"], deployed))
            balance_axle_reference(root.values["Skeletons"][0].values["Bones"], matrix_quat(local[:3, :3]))
        # 3. the leather cannon's pieces, rigid on those bones, with the falconet's material on the
        # leather cannon's textures
        mat = next(q for q in gr2_parts.mesh_parts(data) if q["name"] == "falconet")["materials"][MATERIAL]
        exact = {n.lower(): n for n in rig.names}             # a binding names its bone as the skeleton does
        parts, bones = [], []
        for mesh_name, pieces, low in MESHES:
            bone = exact[low]
            ps = [lc.moved(l.parts[p], F[p] @ np.linalg.inv(l.design[p])) for p in pieces]
            q = lc.merge(ps)
            n = len(q["triangles"])
            parts.append({"name": mesh_name, "bone": bone, "positions": q["positions"], "normals": q["normals"],
                          "uvs": q["uvs"], "triangles": q["triangles"],
                          "tangents": tangents(q["positions"], q["normals"], q["uvs"], q["triangles"]),
                          "materials": [mat] * n})
            bones.append((bone, -1, ours[low]))
        # the rough rammer on the falconet's rammer bone, where it stands at rest
        plunger = exact["bone_plunger"]
        rp = lc.moved(rammer_part(), P["bone_plunger"])
        n = len(rp["triangles"])
        parts.append({"name": "leather_rammer", "bone": plunger, "positions": rp["positions"],
                      "normals": rp["normals"], "uvs": rp["uvs"], "triangles": rp["triangles"],
                      "tangents": tangents(rp["positions"], rp["normals"], rp["uvs"], rp["triangles"]),
                      "materials": [mat] * n})
        bones.append((plunger, -1, P["bone_plunger"]))
        def add_rigid(bones_, parts_, texname):
            """The rigid parts into the model, their material's textures renamed to <STORE><texname>
            (.ddt, and _b.ddt for the bump)."""
            rigid_bytes = gr2_parts.rigid_model(data, bones_[0][0], bones_, parts_, source_name=NAME)
            groot = gr2_edit.copy_tree(gr2.load(rigid_bytes))
            for tex in groot.values.get("Textures") or []:
                f = (tex.values.get("FromFileName") or "").lower()
                tex.values["FromFileName"] = STORE + (texname + "_b.ddt" if f.endswith("_b.ddt") else texname + ".ddt")
            for gm in groot.values["Meshes"]:
                root.values["Meshes"].append(gm)
                root.values["VertexDatas"].append(gm.values["PrimaryVertexData"])
                root.values["TriTopologies"].append(gm.values["PrimaryTopology"])
                mb = W(proto_binding.spec, **dict(proto_binding.values))
                mb.values["Mesh"] = gm
                root.values["Models"][0].values["MeshBindings"].append(mb)
            root.values["Textures"] = list(root.values.get("Textures") or []) + list(groot.values.get("Textures") or [])
            root.values["Materials"] = (list(root.values.get("Materials") or [])
                                        + list(groot.values.get("Materials") or []))
        add_rigid(bones, parts, NAME)
        # 4. the insurgent gunner in his adapted texture, his hat, and the donkey
        self.report = {}
        if outfit is not None:
            _gt, gname = gunner_texture(s.game)
            self.report["gunner"] = transplant_into(root, s.game.granny(GUNNER[0]), GUNNER[1], "gunner",
                                                    textures={gname.lower(): STORE + f"{NAME}_gunner_{outfit}.ddt"})
            head = exact["bip01 head"]
            hp = lc.moved(self.hat_part(model, outfit), P["bip01 head"])
            n = len(hp["triangles"])
            add_rigid([(head, -1, P["bip01 head"])],
                      [{"name": "gunner_hat", "bone": head, "positions": hp["positions"], "normals": hp["normals"],
                        "uvs": hp["uvs"], "triangles": hp["triangles"],
                        "tangents": tangents(hp["positions"], hp["normals"], hp["uvs"], hp["triangles"]),
                        "materials": [mat] * n}], f"{NAME}_hat_{outfit}")
            if model == "falconet":
                self.report["donkey"] = transplant_into(root, s.game.granny(DONKEY[0]), DONKEY[1], "horse",
                                                        height_bones=("hs bone head", "hs bone hoof frnt lt"))
        return serialize(root, type_tag=doc.c.type_tag)

    def hat_part(self, model, outfit):
        """The outfit's hat in the head bone's frame (model units): sat where WoL's insurgent wears
        his, its front where the head faces at rest, a little wider than his crown so that it sits
        on the head and not in it."""
        s = self.s
        base, up, crown_r = hat_seat(s.game, s.datas[model])
        H = s.rest(model)["bip01 head"]
        front = np.linalg.inv(H[:3, :3]) @ np.array([0.0, 0.0, 1.0])
        return lc.moved(hat_mesh(OUTFITS[outfit]["hat"], HAT_RADIUS), hat_frame(base, up, front))

    def touched(self, model):
        """The bones the adapted clips move apart from their parents: the gunner's, the rammer and the
        cannon's (lower-case names)."""
        from aoe3game.gr2_pose import descendants
        rig = self.s.rigs[model]
        return set(OUR_BONES) | descendants(rig, "bip01") | {"bone_plunger"}

    def clip(self, clip, times, poses, gunner=True):
        """The bytes of an adapted clip: every bone the stock clip has a track for, and every bone it
        moves; the stock local frames and scales for the bones it leaves alone (the gunner's too
        when `gunner` is false: he is left as he is)."""
        from aoe3game.gr2_anim import animation_file, matrix_quat
        s = self.s
        if clip in HAUL_CLIPS:
            return self._haul_clip(clip, times, poses)
        a = s.clips[clip]
        model = CLIP_MODEL[clip]
        rig = s.rigs[model]
        scales = s.clip_scales[clip]
        stock_locs = [s.locals_(clip, min(max(float(t), 0.0), a.duration)) for t in times]
        touched = self.touched(model) if gunner else set(OUR_BONES)
        rest_w = s.rest(model)
        tracks, scale_out = [], {}
        for i, name in enumerate(rig.names):
            low = name.lower()
            # Hold bone_mastercannon at its model rest pose in every clip (as _haul_clip already
            # does). Stock deployed clips rotated bone_mastercannon 180 deg and shifted it 4.28 m
            # while counter-rotating bone_cannonaxel; blending between those and limber/unlimber/
            # bombard_walk made the cannon fly out of its ring and spin 180-360 deg mid-blend.
            if low == "bone_mastercannon":
                continue
            S = scales[i]
            plain = np.abs(S - np.eye(3)).max() < 1e-5
            ours = low in touched and (plain or low in OUR_BONES)
            if not ours and low not in a.tracks:
                continue
            if ours:
                par = rig.parents[i]
                par_low = rig.names[par].lower() if par >= 0 else None
                pos, quat = [], []
                for P in poses:
                    if par < 0:
                        pw = np.eye(4)
                    elif par_low == "bone_mastercannon":
                        pw = rest_w["bone_mastercannon"]
                    else:
                        pw = P[par_low]
                    L = rigid(np.linalg.inv(pw) @ P[low])
                    pos.append(L[:3, 3])
                    quat.append(matrix_quat(L[:3, :3]))
                if clip in LOOPS and np.linalg.norm(np.asarray(pos[-1]) - np.asarray(pos[0])) <= SEAM_DRIFT:
                    pos, quat = close_loop(pos, quat)
                    pos, quat = smooth_seam(pos, quat)
            else:
                pos = [loc[i][0] for loc in stock_locs]
                quat = [loc[i][1] for loc in stock_locs]
                if not plain:
                    scale_out[low] = [float(v) for v in S.ravel()]
                if clip in LOOPS and np.linalg.norm(np.asarray(pos[-1]) - np.asarray(pos[0])) <= SEAM_DRIFT:
                    # the stock curve's ends as the reader clamps them, not as the game pads them: two
                    # frames each side (more draws a walking foot into the ground)
                    pos, quat = smooth_seam(pos, quat, k=2)
            tracks.append((name, np.asarray(times), np.asarray(pos), np.asarray(quat)))
        name = f"{NAME}_{clip}"
        return animation_file(name, float(times[-1]), a.group_name, tracks, basis=rig.basis, accumulation=a.accumulation,
                              timestep=a.timestep, source=name, scales=scale_out)

    def _haul_clip(self, clip, times, poses):
        """A hitched clip made anew, on the stripped model: a track for every bone it poses (the
        gunner's from his root down, the gun's, the rammer); the others at the model's rest."""
        from aoe3game.gr2_anim import animation_file, matrix_quat
        a = self.s.clips[STOCK_OF.get(clip, clip)]
        rig = self.s.rigs["stripped"]
        touched = self.touched("stripped") | {"bip01"}
        tracks = []
        for i, name in enumerate(rig.names):
            low = name.lower()
            if low not in touched:
                continue
            par = rig.parents[i]
            pos, quat = [], []
            for P in poses:
                pw = P[rig.names[par].lower()] if par >= 0 else np.eye(4)
                L = rigid(np.linalg.inv(pw) @ P[low])
                pos.append(L[:3, 3])
                quat.append(matrix_quat(L[:3, :3]))
            if clip in LOOPS and np.linalg.norm(np.asarray(pos[-1]) - np.asarray(pos[0])) <= SEAM_DRIFT:
                pos, quat = close_loop(pos, quat)
                pos, quat = smooth_seam(pos, quat)
            tracks.append((name, np.asarray(times), np.asarray(pos), np.asarray(quat)))
        name = f"{NAME}_{clip}"
        return animation_file(name, clip_duration(self.s, clip), a.group_name, tracks, basis=rig.basis,
                              accumulation=a.accumulation, timestep=a.timestep, source=name, scales={})

    def recoil_poses(self, clip, ref_pose):
        """(times, poses) of a short kick: the adapted deployed pose `ref_pose` (the combat idle's first
        frame), the gunner's bones the kick moves turned by the kick's own turn of each, the cannon
        solved from the falconet's deployed pose with the kick's cannon bones."""
        from aoe3game.gr2_anim import frame
        from aoe3game.gr2_pose import descendants
        s, c = self.s, self.c
        a = s.clips[clip]
        rig = s.rigs["stripped"]
        times = np.array([0.0, a.duration])
        ref_locs = s.locals_(REF, 0.0)
        gunner = descendants(rig, "bip01")
        out = []
        for t in times:
            kick = s.locals_(clip, t)
            locs = [kick[i] if n.lower() in a.tracks else ref_locs[i] for i, n in enumerate(rig.names)]
            Pf = s.worlds("stripped", locs, s.clip_scales[REF])
            F = c.frames(Pf)
            R = dict(ref_pose)
            for i, n in enumerate(rig.names):                 # parents come first in the bone order
                low = n.lower()
                if low not in gunner:
                    continue
                par = rig.parents[i]
                pw0 = ref_pose[rig.names[par].lower()]
                L0 = np.linalg.inv(pw0) @ ref_pose[low]
                if low in a.tracks:
                    d = np.linalg.inv(frame(*ref_locs[i])) @ frame(*kick[i])
                    L0 = L0 @ d
                R[low] = R[rig.names[par].lower()] @ L0
            for piece, bone in (("axle", AXLE), ("body", BODY), ("barrel", BARREL)):
                R[bone] = F[piece]
            for w, bone in WHEELS.items():
                R[bone] = F[w]
                R[WHEEL_PARENTS[w]] = F[WHEEL_PARENTS[w]]
            R[FUSE], R[LAUNCH] = F[FUSE], F[LAUNCH]
            out.append(R)
        return times, out

    def precomp(self, clip, times, poses):
        """The clip's tag file: the stock one with every tag that names a bone moved to that bone in
        the adapted clip (the launch point to the leather muzzle, the hands, the health bar)."""
        from aoe3game import precomp
        from aoe3game.gr2_retarget import retarget_precomp
        raw = self.s.game._g.raw(FALCONET + "falconet_" + STOCK_OF.get(clip, clip) + ".gr2.precomp", "")
        pre = precomp.Precomp.parse(raw)
        rig = self.s.rigs[out_model(clip)]

        def pose_at(t):
            return poses[int(np.argmin(np.abs(np.asarray(times) - t)))]
        out, _moved, _kept = retarget_precomp(pre, rig, pose_at)
        return out.encode()


# --------------------------------------------------------------------------------------------------
# The sheet


def marker(p, size, colour):
    b = lc.box(tuple(p), (size, size, size))
    return (b["positions"], b["normals"], None, b["triangles"], None, colour)


def stop0(path, stock, carriage, moments=4, report=None):
    import make_gun_camel as mgc
    from PIL import Image
    rows, lines = [], []
    w, h = 300, 240
    for clip, model, _loop in CLIPS:
        times, poses, frames = clip_poses(stock, carriage, clip, fps=15.0)
        cs = contacts(stock, carriage, clip, times, poses, frames)
        idx = list(np.linspace(0, len(times) - 1, moments, endpoint=False).astype(int))
        if cs:
            worst = max(cs, key=lambda c: c[4] - c[3])
            j = int(np.argmin([abs(times[i] - worst[0]) for i in idx]))
            idx[j] = int(np.argmin(np.abs(times - worst[0])))
        tiles_f, tiles_l = [], []
        for i in idx:
            t, P, F = times[i], poses[i], frames[i]
            centre = P[AXLE][:3, 3] * [1, 0, 1] + [0, 0.9, 0]
            view = dict(span=6.0, centre=tuple(centre))
            marks = []
            for c in cs:
                if abs(c[0] - t) < 1e-6:
                    marks += [marker(c[5], 0.05, (255, 220, 40)), marker(c[6], 0.05, (230, 40, 40))]
            tiles_f.append(mgc.caption(lc.render(stock.items(clip, P), w, h, -50, 22, **view),
                                       f"FALCONET {clip.upper()} T={t:.2f}"))
            tiles_l.append(mgc.caption(lc.render(stock.items(clip, P, cannon=False) + carriage.items(F) + marks,
                                                 w, h, -50, 22, **view), f"LEATHER {clip.upper()} T={t:.2f}"))
        worst_gap = max((c[4] for c in cs), default=0.0)
        rows.append((f"{clip.upper()} ({stock.clips[clip].duration:.2f} S, {model.upper()} MODEL): "
                     f"{len(cs)} CONTACT MOMENTS, LARGEST GAP ON THE LEATHER CANNON {worst_gap:.2f} UNITS",
                     tiles_f + tiles_l))
        lines.append(f"{clip} ({stock.clips[clip].duration:.2f} s, {model}):")
        for t, who, bone, d, gap, _q, _o, _l in cs:
            lines.append(f"  t={t:5.2f} {who:7s} on {bone:18s} falconet {d:.2f}  leather gap {gap:.2f}")
    out = [mgc.title(moments * 2 * w, "LEATHER CANNON - STOP 0: THE FALCONET'S CLIPS ON THE SMALLER CANNON "
                                      "(YELLOW: THE GUNNER'S HAND OR RAMMER, RED: WHERE IT SHOULD TOUCH)",
                     back=(70, 40, 20))]
    for text, tiles in rows:
        out.append(mgc.title(moments * 2 * w, text, scale=1, back=(30, 30, 30)))
        out.append(mgc.grid(tiles, moments * 2))
    Image.fromarray(np.concatenate(out, 0)).save(path)
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return lines


def adapt_all(stock, car, gun, only=None, fps=30.0):
    """{clip: (times, falconet poses, leather frames, adapted poses, report)}."""
    out = {}
    for clip, _model, _loop in CLIPS:
        if only and clip not in only:
            continue
        times, poses, frames = clip_poses(stock, car, clip, fps)
        cs = contacts(stock, car, clip, times, poses, frames)
        new, rep = gun.adapt(clip, times, poses, frames, cs)
        out[clip] = (times, poses, frames, new, rep)
    return out


def adapted_sheet(path, stock, car, done, moments=4):
    """Each clip at a few moments: the falconet as it is, and the leather cannon with its gunner."""
    import make_gun_camel as mgc
    from PIL import Image
    w, h = 300, 240
    rows = []
    for clip, (times, poses, frames, new, rep) in done.items():
        if poses is None:                      # made anew (hauled by hand): no falconet clip beside it
            continue
        idx = list(np.linspace(0, len(times) - 1, moments, endpoint=False).astype(int))
        tf, tl = [], []
        for i in idx:
            P, F, R = poses[i], frames[i], new[i]
            centre = P[AXLE][:3, 3] * [1, 0, 1] + [0, 0.9, 0]
            view = dict(span=5.0, centre=tuple(centre))
            tf.append(mgc.caption(lc.render(stock.items(clip, P), w, h, -50, 22, **view),
                                  f"FALCONET {clip.upper()} T={times[i]:.2f}"))
            tl.append(mgc.caption(lc.render(stock.items(clip, R, cannon=False) + car.items(F), w, h, -50, 22, **view),
                                  f"LEATHER {clip.upper()} T={times[i]:.2f}"))
        rows.append((f"{clip.upper()}: LEANS UP TO {rep['lean']:.0f} DEG, BENDS {rep['drop']:.2f}, "
                     f"HANDS OFF THEIR PLACE AT MOST {rep['miss']:.3f}", tf + tl))
    out = [mgc.title(moments * 2 * w, "LEATHER CANNON - THE FALCONET'S CLIPS ADAPTED (LEFT: FALCONET, RIGHT: LEATHER)",
                     back=(70, 40, 20))]
    for text, tiles in rows:
        out.append(mgc.title(moments * 2 * w, text, scale=1, back=(30, 30, 30)))
        out.append(mgc.grid(tiles, moments * 2))
    Image.fromarray(np.concatenate(out, 0)).save(path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True, help="a game copy to read (the falconet's model and clips)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--granny-helper", default=os.path.join(HERE, "granny_recompress.exe"))
    ap.add_argument("--moments", type=int, default=4, help="moments drawn of each clip (default 4)")
    ap.add_argument("--stop0", action="store_true", help="the Stop 0 sketch: the falconet's motion, the gunner as is")
    ap.add_argument("--only", default="", help="these clips only, comma separated (default all)")
    ap.add_argument("--sheet", action="store_true", help="adapted.png: every clip, the falconet beside the leather")
    ap.add_argument("--clips", action="store_true", help="the models, clips and tag files below <out>\\art")
    ap.add_argument("--no-verify", action="store_true", help="skip the game runtime's checks of the written files")
    ap.add_argument("--models", action="store_true", help="the models only (the outfits), without adapting the clips")
    ap.add_argument("--pack", action="store_true", help="the textures, icon, portrait and anim file beside the clips "
                                                        "(after --clips, or on its own over <out>\\art)")
    ap.add_argument("--unit-data", metavar="COPY", help="also <out>\\data: COPY's protoy.xml and stringtabley.xml with "
                                                        "the LeatherCannon unit added (for tools/game_deploy.py --files)")
    a = ap.parse_args(argv)
    from aoe3game.deploy import RefusedPath, refuse_steam
    try:
        refuse_steam(a.out)
    except RefusedPath as e:
        sys.exit(f"leather_cannon_unit: {e}")
    os.makedirs(a.out, exist_ok=True)
    import make_gun_camel as mgc
    game = mgc.Game(a.game, a.granny_helper, tempfile.mkdtemp(prefix="leatherunit-"))
    stock = Stock(game)
    lea = Leather()
    car = Carriage(stock, lea).prepare()
    print(f"falconet: wheels r {stock.wheel_r:.2f}, track {stock.track:.2f}, barrel {stock.barrel_length:.2f} "
          f"(r {stock.barrel_radius:.2f}), trail height {stock.trail_height:.2f}; leather: wheels r {lea.wheel_r:.2f}, "
          f"track {lea.track:.2f}, barrel {lea.barrel_length:.2f}; trail {car.trail_len:.2f}; spin x{car.spin:.2f}")
    if a.stop0:
        lines = stop0(os.path.join(a.out, "stop0.png"), stock, car, a.moments, os.path.join(a.out, "stop0-contacts.txt"))
        print("\n".join(lines))
        return
    only = [c.strip() for c in a.only.split(",") if c.strip()] or None
    if a.unit_data:
        from aoe3game.deploy import RefusedPath as _R, refuse_steam as _rs
        try:
            _rs(a.unit_data)
        except _R as e:
            sys.exit(f"leather_cannon_unit: {e}")
        uid, ids = unit_data(a.unit_data, a.out)
        print(f"unit {UNIT}: id {uid}, texts {ids}")
    if a.models and not a.clips:
        write_art(a.out, game, a.game, a.granny_helper, stock, car, {}, verify=not a.no_verify)
    if a.pack and not a.clips:
        print("pack:", ", ".join(write_pack(a.out, game, stock)))
        write_tactics(a.game, a.out)
        return
    if a.models and not a.clips:
        return
    if a.unit_data and not a.clips:
        return
    gun = Gunner(stock, car)
    # the deployed clips adapted from the falconet's; the hitched ones made anew (hauled by hand), which
    # start and end in the combat idle's first pose
    done = adapt_all(stock, car, gun, [c for c, _m, _l in CLIPS if c not in HAUL_CLIPS and (not only or c in only)]
                     or ["__none__"])
    done.pop("__none__", None)
    combat = (done[REF] if REF in done else adapt_all(stock, car, gun, [REF])[REF])[3][0]
    if not only or set(only) & set(HAUL_CLIPS):
        done.update(haul_all(stock, car, gun, combat, only))
    ease_deployed(stock, car, gun, combat, done)
    for clip, (_t, _p, _f, _n, rep) in done.items():
        print(f"{clip}: lean {rep['lean']:.0f}, drop {rep['drop']:.2f}, miss {rep['miss']:.3f}, windows {rep['windows']}")
    if a.sheet:
        adapted_sheet(os.path.join(a.out, "adapted.png"), stock, car, done, a.moments)
    if a.clips:
        write_art(a.out, game, a.game, a.granny_helper, stock, car, done, verify=not a.no_verify)
        files = write_checks(a.out, game, stock, car, {c: v for c, v in done.items() if c not in RECOILS})
        print("check jobs:", ", ".join(sorted(files)))
        for model, clip, key, v in inherit_limits(files, os.path.join(a.out, "check")):
            print(f"  limit raised to the stock clip's own: {model} {clip} {key} ({v:.3f})")
        if a.pack:
            print("pack:", ", ".join(write_pack(a.out, game, stock)))
            write_tactics(a.game, a.out)


def write_art(out, game, game_dir, helper, stock, car, done, verify=True):
    """The models, the clips and their tag files below <out>\\art\\<FOLDER>; each read back and,
    unless told not, checked by the game's own runtime."""
    from aoe3game import gr2
    pack = Pack(stock, car)
    folder = os.path.join(out, "art", FOLDER)
    os.makedirs(folder, exist_ok=True)
    runtime = None
    if verify:
        import recompress_models as rm
        runtime = rm.Runtime(helper, os.path.join(game_dir, "granny2.dll"), tempfile.mkdtemp(prefix="leatherrt-"))
    report = []

    def put(fname, data):
        with open(os.path.join(folder, fname), "wb") as f:
            f.write(data)
        line = f"{fname}: {len(data)} bytes"
        if runtime is not None and fname.endswith(".gr2"):
            import make_gun_camel as mgc
            crc, read, packed = mgc.runtime_check(data, runtime, fname[-24:].replace("_", ""))
            line += f", runtime: crc {'ok' if crc else 'BAD'}, read {'ok' if read else 'REFUSED'}, packed {packed}"
            if not (crc and read):
                raise SystemExit(f"leather_cannon_unit: the game's runtime refused {fname}")
        report.append(line)
        print(line)
    models = {}
    for model, fname in (("stripped", NAME + "_stripped"),):     # no animal: one model shows every clip
        for outfit in OUTFITS:
            data = pack.model(model, outfit)
            put(f"{fname}_{outfit}.gr2", data)
            report.append(f"  {outfit}: " + "; ".join(f"{k} x{v['scale']:.2f}, {v['vertices']} vertices, "
                                                      f"by their nearest bones: {v['unmapped']}"
                                                      for k, v in pack.report.items()))
            models.setdefault(model, data)
    for clip, (times, _poses, _frames, new, rep) in done.items():
        data = pack.clip(clip, times, new, gunner=rep.get("gunner", True))
        put(f"{NAME}_{clip}.gr2", data)
        put(f"{NAME}_{clip}.gr2.precomp", pack.precomp(clip, times, new))
        err = read_back(models[out_model(clip)], data, times, new)
        report.append(f"  {clip} read back: largest bone gap {err:.4f}")
        print(report[-1])
    if REF in done:
        ref_pose = done[REF][3][0]
        for clip in RECOILS:
            times, poses = pack.recoil_poses(clip, ref_pose)
            data = pack.clip(clip, times, poses)
            put(f"{NAME}_{clip}.gr2", data)
            put(f"{NAME}_{clip}.gr2.precomp", pack.precomp(clip, times, poses))
            done[clip] = (times, None, None, poses, {})
    with open(os.path.join(out, "art-report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(report) + "\n")
    del gr2


def write_checks(out, game, stock, car, done):
    """The check_anim jobs (one per model the clips show) and their baselines (the stock clips on the
    stock models), below <out>\\check. Each names the grips the adapted clips keep: a palm on the
    leather cannon where the falconet's gunner touched the falconet, a palm on the rammer while he
    holds it; the barrel's size against him; his forearms out of his torso; nothing removed."""
    import json
    from aoe3game import gr2
    from aoe3game.gr2_anim import Basis
    check = os.path.join(out, "check")
    os.makedirs(os.path.join(check, "stock"), exist_ok=True)
    art = os.path.join(out, "art", FOLDER)
    upm = Basis.of(gr2.load(stock.datas["stripped"]).root()).upm
    gun = Gunner(stock, car)

    def stock_file(rel):
        dst = os.path.join(check, "stock", rel.replace("\\", "_") + ".gr2")
        if not os.path.exists(dst):
            with open(dst, "wb") as f:
                f.write(game.granny(rel))
        return dst.replace("\\", "/")
    grip_bone = {BODY: BODY, AXLE: BODY, BARREL: BARREL, **{b: WHEEL_PARENTS[w] for w, b in WHEELS.items()},
                 **{p: p for p in WHEEL_PARENTS.values()}}
    l = car.l
    breech = (np.linalg.inv(l.design["barrel"]) @ np.r_[l.breech, 1.0])[:3] / upm
    muzzle = (np.linalg.inv(l.design["barrel"]) @ np.r_[l.muzzle, 1.0])[:3] / upm
    files = {}
    for model, mname in (("falconet", NAME), ("stripped", NAME + "_stripped")):
        body = gun.bodies[model]
        # the stripped model keeps the horse's bones but not its mesh: no lying check there
        rig = "human" if model == "falconet" else {"preset": "human", "lying": False}
        hand = {s_: {"bone": f"unit:bip01 {s_} hand", "offset": (np.asarray(body.palm_local[s_]) / upm).tolist()}
                for s_ in ("l", "r")}
        clips, grips = {}, []
        for clip, (times, _p, _f, _n, rep) in done.items():
            if clip not in CLIP_MODEL or out_model(clip) != model:
                continue
            path = os.path.join(art, f"{NAME}_{clip}.gr2").replace("\\", "/")
            c = {"anims": {"unit": path}, "duration": round(clip_duration(stock, clip), 6),
                 "loop": clip in LOOPS, "death": clip in DEATH_CLIPS,
                 "ground_speed": "auto" if clip in ("walk", "bombard_walk") else 0.0}
            if clip == "reload":
                c["limits"] = {"penetration": 0.09}
            if clip in ("walk", "bombard_walk"):
                c["limits"] = {"sink": 0.06}
            clips[clip] = c
            fps = 30.0
            for who, ws in (rep.get("windows") or {}).items():
                side = {"R hand": "r", "L hand": "l"}.get(who)
                if side is None:
                    continue
                for t0, t1, bone in ws:
                    k0 = int(round(t0 * fps))
                    grips.append({"name": f"{who} on the leather {bone[5:]} ({clip} {t0:.2f}-{t1:.2f} s)",
                                  "clips": [clip], "hand": hand[side], "frames": [[t0, t1]],
                                  "max": 0.30 if bone in WHEEL_PARENTS.values() else 0.10,
                                  "grip": {"bone": f"unit:{grip_bone[bone]}", "at": hand[side], "frame": k0}})
            for side, ws in (rep.get("held") or {}).items():
                for t0, t1 in ws:
                    k0 = int(round(t0 * fps))
                    grips.append({"name": f"{side} palm on the rammer ({clip} {t0:.2f}-{t1:.2f} s)", "clips": [clip],
                                  "hand": hand[side], "frames": [[t0, t1]], "max": 0.05,
                                  "grip": {"bone": "unit:bone_plunger", "at": hand[side], "frame": k0}})
            # the hauled clips: his palms closed on the handspike, the rammer in his hand
            for side, ws in (rep.get("bar") or {}).items():
                for t0, t1 in ws:
                    grips.append({"name": f"{side} palm on the handspike ({clip} {t0:.2f}-{t1:.2f} s)",
                                  "clips": [clip], "hand": hand[side], "frames": [[t0, t1]], "max": 0.04,
                                  "grip": {"bone": f"unit:{BODY}", "at": hand[side], "frame": int(round(t0 * fps))}})
            for side, ws in (rep.get("wheel") or {}).items():
                for t0, t1, wbone in ws:
                    grips.append({"name": f"{side} palm on the wheel's rim ({clip} {t0:.2f}-{t1:.2f} s)",
                                  "clips": [clip], "hand": hand[side], "frames": [[t0, t1]], "max": 0.06,
                                  "grip": {"bone": f"unit:{wbone}", "at": hand[side],
                                           "frame": int(round(t0 * fps))}})
            for side, ws in (rep.get("rammer") or {}).items():
                for t0, t1 in ws:
                    grips.append({"name": f"{side} palm on the rammer ({clip} {t0:.2f}-{t1:.2f} s)", "clips": [clip],
                                  "hand": hand[side], "frames": [[t0, t1]], "max": 0.20,
                                  "grip": {"bone": "unit:bone_plunger", "at": hand[side],
                                           "frame": int(round(t0 * fps))}})
        if not clips:
            continue
        job = {"fps": 30, "ground": 0.0,
               "actors": {"unit": {"model": os.path.join(art, f"{mname}_{next(iter(OUTFITS))}.gr2").replace("\\", "/"),
                                   "rig": rig}},
               "clips": clips, "grips": grips,
               "flashes": [{"name": "the shot's smoke at the leather muzzle", "clips": ["attack"], "times": [0.08],
                            "flash": "unit:bone_launchpoint",
                            "muzzle": {"bone": "unit:bone_cannon", "offset": muzzle.tolist()}}],
               "sizes": [{"name": "the barrel against him", "a": {"bone": "unit:bone_cannon", "offset": breech.tolist()},
                          "b": {"bone": "unit:bone_cannon", "offset": muzzle.tolist()}, "of": "unit",
                          "min": 0.75, "max": 1.05}],
               "capsules": [{"name": "the leather barrel", "a": {"bone": "unit:bone_cannon", "offset": breech.tolist()},
                             "b": {"bone": "unit:bone_cannon", "offset": muzzle.tolist()},
                             "radius": float(l.barrel_radius / upm) * 0.8}],
               "penetration_points": [{"name": f"{s_} {part}", "bone": f"unit:bip01 {s_} {part}"}
                                      for s_ in ("l", "r") for part in ("calf", "foot", "forearm")],
               # the props, the footsteps marker and the end nubs carry no mesh
               "speed_exempt": ["unit:bip01 prop1", "unit:bip01 prop2", "unit:bip01 footsteps",
                                "unit:bip01 l toe0nub", "unit:bip01 r toe0nub", "unit:bip01 headnub"],
               "speed_limits": {"unit:bone_plunger": 1800.0},
               "reasons": {"grips 0.10": "a palm on the leather cannon keeps the place the falconet's gunner "
                                         "touched, carried to the smaller cannon; it slides as the stock palm "
                                         "slides on the falconet's wheel or trail (the baseline holds the stock "
                                         "palms to the same grips)",
                           "reload penetration 0.09": "drawing the rammer out he shoulders it, his left hand by "
                                                      "his collar: leaning to the low gun brings the forearm 8 cm "
                                                      "into the crude capsule round his torso (the pictures show "
                                                      "it at the shoulder, not in the chest)",
                           "walk sink 0.06": "his legs are the stock gunner's walk; the insurgent's boot (the "
                                             "transplanted body) reaches half a centimetre lower than the stock "
                                             "foot at the walk's lowest toe",
                           "handspike grips 0.04": "his palms are put on the handspike by IK each frame, within "
                                                   "1-2 cm at the top of a stride; the grip is measured from the "
                                                   "window's first frame, which carries its own offset",
                           "hauled rammer grips 0.20": "in the stance by the gun (the adapted combat idle) his left "
                                                       "palm is 6.6 cm off the pole; taking the rammer up from the "
                                                       "trail his palm closes on it, and as he lifts it and steps "
                                                       "back to his place it slides along the pole to his stance's "
                                                       "hold (17 cm at most), as one shifts a grip on a pole",
                           "rammer speed 1800":"drawn out of the bore he swings the rammer up to his shoulder: "
                                                "the leather barrel's lower muzzle makes the swing longer, its "
                                                "fastest frame 1500 deg/s (a prop, not a joint)",
                           "wheel grips 0.30":"a palm that rolls a wheel goes round with its rim, while the grip "
                                               "point is held fixed on the hub: the stock palm moves 20 cm so on "
                                               "the falconet's wheel; on the leather one it follows the smaller rim",
                           "rammer grips 0.05": "a palm keeps its hold on the rammer's pole (a hold that slides "
                                                "along the pole, as the stock reload's does, is not a fixed grip); "
                                                "the arm's turn rate limit pulls it a little off",
                           "sizes 0.75-1.05": "the approved size: the barrel 1.17 m against a man of 1.75 m at "
                                              "the game's scale (x1.5 against the gunner's x1.2); 'his height' "
                                              "is from his foot bones to his head bone, shorter than he is",
                           "attack kick 0.67": "the leather cannon kicks back two thirds of the falconet's way (0.9 "
                                               "units, not 1.34: three quarters of its own length was too far; the "
                                               "owner, 2026-12-01), the gunner following it as far"},
               "removed": {f"{c}: his right palm resting on the wheel": (
                   "the owner, 2026-12-01: leaning to rest a hand on the low leather wheel all through the idle "
                   "looked strained; he stands upright, the right arm hanging as in the stock limbered idle")
                   for c in UPRIGHT if c in clips}
               | {c: ("the owner, 2026-12-01: no animal, the gunner pushes the gun by a handspike, the muzzle "
                      "ahead: the donkey (its walk, idle and fall), the gun's half turn to hitch it, and the "
                      "rammer in his hand while hitched (it rides on the trail) are gone")
                  for c in HAUL_CLIPS if c in clips and c != "bombard_walk"}
               | ({"bombard_walk": "the owner, 2026-12-02: stooping to push the small wheel looked odd; he walks "
                                   "upright behind the trail, pushing the handspike with one hand and carrying "
                                   "the rammer in the other"}
                  if "bombard_walk" in clips else {})}
        base = {"fps": 30, "ground": 0.0,
                "actors": {"unit": {"model": stock_file(MODELS[model]), "rig": rig}},
                # the hauled clips are made anew, not from the stock ones: no stock limit to inherit, but
                # for the death, which is the stock gunner's own fall
                "clips": {clip: {"anims": {"unit": stock_file(FALCONET + "falconet_" + STOCK_OF.get(clip, clip))},
                                 "loop": clip in LOOPS, "death": clip in DEATH_CLIPS}
                          for clip in clips if clip not in HAUL_CLIPS or clip in HAUL_FROM_STOCK},
                "penetration_points": job["penetration_points"],
                # the stock clips have no handspike: the hauled clips' grips are not theirs to inherit
                "grips": [g for g in grips if not set(g["clips"]) & set(HAUL_CLIPS)]}
        for fname, spec in ((f"job-{model}.json", job), (f"baseline-{model}.json", base)):
            p = os.path.join(check, fname)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(spec, f, indent=1)
            files[fname] = p
    return files


INHERIT_MARGIN = 1.15           # a limit raised for a stock clip's own fault: its value times this, plus 1 cm


def inherit_limits(files, check_dir):
    """Each job's limits raised where the falconet's own clip (the baseline) already fails, to its
    value and a margin, with the reason written (docs/animation-rules.md: a limit is raised only
    with its reason): the adapted clip is then held to the stock clip, not to an ideal it never
    met. Returns [(model, clip, limit, value)]."""
    import json
    from aoe3game import anim_check as ac
    out = []
    for model in MODELS:
        jp, bp = (os.path.join(check_dir, f"{k}-{model}.json") for k in ("job", "baseline"))
        if not (os.path.exists(jp) and os.path.exists(bp)):
            continue
        job = json.load(open(jp, encoding="utf-8"))
        base = json.load(open(bp, encoding="utf-8"))
        rep = ac.check(ac.Job(base, check_dir))
        grips = {g.get("name"): g for g in job.get("grips") or []}
        for r in rep.failed:
            v = float(r.value or 0.0)
            new = v * INHERIT_MARGIN + 0.01
            item = str(r.item or "")
            if r.check == "grip" and item in grips:
                g = grips[item]
                g["max"] = max(float(g.get("max", 0.03)), new)
                key = f"grip {item}"
            else:
                key = {"sink": "sink", "plant": "slide", "cross": "cross", "penetration": "penetration",
                       "speed": "angular_speed", "hinge": "hinge_reverse"}.get(r.check)
                if r.check == "look":
                    key = ("look_yaw" if item.endswith("yaw") else
                           "look_pitch_up" if item.endswith("pitch up") else "look_pitch_down")
                if key is None or r.clip not in job["clips"]:
                    continue
                lim = job["clips"][r.clip].setdefault("limits", {})
                lim[key] = max(float(lim.get(key, 0.0)), new)
            job.setdefault("reasons", {})[f"{r.clip} {key} (stock)"] = (
                f"the falconet's own {r.clip} clip already has it ({r.detail}); the adaptation keeps that motion")
            out.append((model, r.clip, key, v))
        with open(jp, "w", encoding="utf-8") as f:
            json.dump(job, f, indent=1)
    return out


def anim_file(raw):
    """The leather cannon's anim file (text) from the falconet's: its two components showing the
    leather cannon's models (each outfit under its tech, both detail levels),
    the WoL hats hung on the gunner's head in place of the falconet's, the link sections naming the
    new meshes, every clip the leather cannon's; the tags, sounds, particles and decals kept."""
    import copy
    import xml.etree.ElementTree as ET
    import art_survey
    root = art_survey.anim_tree(raw)
    name = lambda e: (e.text or "").strip()  # noqa: E731
    # the falconet's hats out: the gunner's hat is a mesh of the leather cannon's models
    for att in list(root.findall("attachment")):
        if name(att) == "hats":
            root.remove(att)
    pieces = [m for m, _p, _b in MESHES]
    for comp in root.findall("component"):
        cname = name(comp)
        if cname not in ("falconet", "falconet Stripped"):
            continue
        # no animal: both components show the one model and turn rigidly as one piece (no link
        # sections: the falconet's let its towed gun swing on a hinge behind the horse, which made
        # the carriage whip through the gunner on turns and jump on Bombard <-> Limber switches)
        model = NAME + "_stripped"
        for sec in list(comp.findall("linksection")):
            comp.remove(sec)
        old = comp.find("logic")
        at = list(comp).index(old)
        comp.remove(old)
        low = ET.Element("logic", type="LowPoly")
        for branch in ("normal", "lowpoly"):
            b = ET.SubElement(low, branch)
            tech = ET.SubElement(b, "logic", type="Tech")
            for key, o in OUTFITS.items():
                t = ET.SubElement(tech, o["tech"] or "none")
                ar = ET.SubElement(t, "assetreference", type="GrannyModel")
                ET.SubElement(ar, "file").text = f"{FOLDER}\\{model}_{key}"
        comp.insert(at, low)
    # unify every animation on the single horse-free component `falconet` so switching between
    # Limber and Bombard never tears down/swaps the model component mid-transition
    for an in root.findall("anim"):
        for c in an.findall("component"):
            if name(c) == "falconet Stripped":
                c.text = "falconet"
    # every clip the leather cannon's
    for f in root.iter("file"):
        t = (f.text or "").strip()
        low_t = t.lower()
        if low_t.startswith(FALCONET.lower() + "falconet_"):
            f.text = f"{FOLDER}\\{NAME}_{t[len(FALCONET) + len('falconet_'):]}"
    # the deaths: the gun breaks (its own deployed death; the cart breaking as it does, splinters and
    # dust; no horse to whinny)
    for an in root.findall("anim"):
        aname = name(an).lower()
        if aname not in ("death_by_melee", "death_by_range", "bombard_death"):
            continue
        for ar in an.findall("assetreference"):
            if aname == "bombard_death":
                for f in ar.findall("file"):
                    f.text = f"{FOLDER}\\{NAME}_bombard_death"
            for tag in list(ar.findall("tag")):
                if tag.get("set") == "AmbienceHorse":
                    ar.remove(tag)
                elif tag.get("set") == "CartBreak":
                    tag.text = "0.05"
            for pset, at in BREAK_PARTICLES:
                e = ET.SubElement(ar, "tag", type="Particles", particlename=pset)
                e.text = f"{at:.2f}"
    ET.indent(root, space="\t")
    text = ET.tostring(root, encoding="unicode")
    return text.replace("\r\n", "\n").replace("\n", "\r\n") + "\r\n"


def write_pack(out, game, stock):
    """The textures, the icon and portrait and the anim file beside the models and clips in
    <out>\\art\\<FOLDER>."""
    from aoe3game import ddt, icons
    import make_gun_camel as mgc
    folder = os.path.join(out, "art", FOLDER)
    rgba = lc.atlas(style="strips")
    files = {f"{NAME}.ddt": ddt.write(rgba, ddt.DXT3, alpha=1, usage=0, mips=True),
             f"{NAME}_b.ddt": ddt.write_normal_map(ddt.normal_from_texture(rgba))}
    # each outfit's gunner (the insurgent's texture adapted) and hat
    body, _name = gunner_texture(game)
    looks = {}
    for key, o in OUTFITS.items():
        g, h = adapt_body(body, o), hat_texture(o["hat"])
        looks[key] = {"gunner": g, "gunner_hat": h}
        files[f"{NAME}_gunner_{key}.ddt"] = ddt.write(g, ddt.DXT1, alpha=0, usage=0, mips=True)
        files[f"{NAME}_hat_{key}.ddt"] = ddt.write(h, ddt.DXT1, alpha=0, usage=0, mips=True)
        files[f"{NAME}_hat_{key}_b.ddt"] = ddt.write_normal_map(ddt.normal_from_texture(h, strength=3.0))
    # the icon and the portrait: the third-age gunner by his gun, deployed, from the front three quarters
    key = next(iter(OUTFITS))
    mb = open(os.path.join(folder, f"{NAME}_stripped_{key}.gr2"), "rb").read()
    w = Written(mb, open(os.path.join(folder, f"{NAME}_{REF}.gr2"), "rb").read())
    P = w.pose(0.0)
    items = written_items(game, mgc.Figure(game, mb), P, rgba, looks[key])
    key_rgb = np.array([255, 0, 255])
    pts = np.concatenate([np.asarray(it[0]) for it in items])
    c = (pts.min(0) + pts.max(0)) / 2
    img = lc.render(items, 512, 512, -35, 18, float(np.ptp(pts, 0).max()) * 0.95, tuple(c), ground=False, ss=2,
                    background=tuple(int(v) for v in key_rgb))
    alpha = (np.abs(img.astype(int) - key_rgb).sum(2) > 30).astype(np.uint8) * 255
    shot = np.dstack([img, alpha])
    for size, fname, mips in ((64, f"{NAME}_icon_64x64.ddt", False), (128, f"{NAME}_portrait.ddt", False)):
        files[fname] = ddt.write(icons.compose(shot, size), ddt.DXT1, alpha=0, usage=0, mips=mips)
    raw = stock.game._g.raw(FALCONET + "falconet.xml.xmb", "")
    files[f"{NAME}.xml"] = anim_file(raw).encode("utf-8")
    # the ball, as large as the bore
    ball, s = ball_model(game)
    files[f"{NAME}_ball.gr2"] = ball
    files[f"{NAME}_ball.xml"] = ball_anim_file(stock.game._g.raw(BALL + ".xml.xmb", "")).encode("utf-8")
    print(f"ball: the cannonball x{s:.2f}")
    for fname, data in files.items():
        with open(os.path.join(folder, fname), "wb") as f:
            f.write(data)
    from PIL import Image
    Image.fromarray(shot).save(os.path.join(out, "icon-render.png"))
    return sorted(files)


BALL = "effects\\projectiles\\cannonball"      # the game's cannonball, shared by every cannon
BALL_UNIT = "LeatherCannonball"                  # the leather cannon's own: as large as its bore
BALL_FIT = 0.95                                  # the ball's diameter over the bore's
TACTICS = "leather_cannon.tactics"               # the falconet's, shooting BALL_UNIT


def ball_model(game):
    """The bytes of the leather cannon's ball: the game's cannonball (its mesh, material and
    bones) made as large as the leather cannon's bore (BALL_FIT of it), about its centre."""
    from aoe3game import gr2, gr2_mesh, gr2_parts
    from aoe3game.gr2_anim import Rig
    data = game.granny(BALL)
    part = gr2_parts.mesh_parts(data)[0]
    pos = np.asarray(part["positions"], np.float64)
    c = (pos.min(0) + pos.max(0)) / 2
    k = Leather().barrel_length / lc.LENGTH
    s = 2 * lc.BORE * k * BALL_FIT / float(np.ptp(pos, 0).max())
    root = gr2.load(data).root()
    rig = Rig.of(root)
    bind = {n.lower(): np.asarray(m, np.float64).T for n, m in gr2_mesh.bind_matrices(root).items()}
    bones = [(n, int(p), rigid(bind[n.lower()])) for n, p in zip(rig.names, rig.parents)]
    tri_mat = part.get("tri_material")
    tri_mat = [0] * len(part["triangles"]) if tri_mat is None else list(tri_mat)
    piece = {"name": part["name"], "bone": str(part["skin_names"][0]), "positions": c + (pos - c) * s,
             "normals": part["normals"], "uvs": part["uvs"], "triangles": part["triangles"],
             "tangents": part.get("tangents"), "materials": [part["materials"][int(i)] for i in tri_mat]}
    return gr2_parts.rigid_model(data, bones[0][0], bones, [piece], source_name=NAME + "_ball"), s


def ball_anim_file(raw, splash=0.4):
    """The ball's anim file from the cannonball's: our model, its water splash `splash` as large."""
    import xml.etree.ElementTree as ET
    import art_survey
    root = art_survey.anim_tree(raw)
    for f in root.iter("file"):
        if (f.text or "").strip().lower() == BALL:
            f.text = f"{FOLDER}\\{NAME}_ball"
    for tag in ("width", "height"):
        for e in root.iter(tag):
            e.text = f"{float(e.text) * splash:.2f}"
    ET.indent(root, space="\t")
    text = ET.tostring(root, encoding="unicode")
    return text.replace("\r\n", "\n").replace("\n", "\r\n") + "\r\n"


UNIT = "LeatherCannon"
TEXTS = {"name": "Leather Cannon",
         "rollover": "A light gun of wood wrapped in rawhide, as the Cuban insurgents built them in the Ten Years' "
                     "War. Shoots far; weak in close combat.",
         "short": "Light rawhide-wrapped gun of the Cuban insurgents."}


def unit_data(copy_dir, out):
    """<out>\\data\\protoy.xml and stringtabley.xml: the copy's own, with the LeatherCannon unit (the
    Falconet's block: its stats, tactics and commands, its train and tech lines left out; this
    unit's anim file, icon, portrait and three texts of its own) and its texts. Returns the unit's id
    and the texts' ids."""
    from aoe3game import proto
    ptext, penc = proto.read_text(os.path.join(copy_dir, "data", "protoy.xml"))
    stext, senc = proto.read_text(os.path.join(copy_dir, "data", "stringtabley.xml"))
    if UNIT in proto.Index(ptext).names:
        raise SystemExit(f"leather_cannon_unit: the copy has a {UNIT} already")
    uid = proto.Index(ptext).free_id()
    ids = proto.free_locids(stext, 3)
    name_id, roll_id, short_id = ids
    fields = {"AnimFile": f"{FOLDER}\\{NAME}.xml", "Icon": f"{FOLDER}\\{NAME}_icon_64x64",
              "PortraitIcon": f"{FOLDER}\\{NAME}_portrait", "DisplayNameID": str(name_id),
              "EditorNameID": str(name_id), "RolloverTextID": str(roll_id), "ShortRolloverTextID": str(short_id),
              "Tactics": TACTICS}
    block = proto.clone_unit(proto.unit_text(ptext, "Falconet"), name=UNIT, uid=uid, fields=fields,
                             drop=("Train", "Tech"))
    ptext = proto.insert_unit(ptext, block)
    # its ball: the cannonball's unit with the small ball's anim file
    ball_id = proto.Index(ptext).free_id()
    ptext = proto.insert_unit(ptext, proto.clone_unit(proto.unit_text(ptext, "Cannonball"), name=BALL_UNIT, uid=ball_id,
                                                      fields={"AnimFile": f"{FOLDER}\\{NAME}_ball.xml"}))
    stext = proto.add_strings(stext, {name_id: TEXTS["name"], roll_id: TEXTS["rollover"], short_id: TEXTS["short"]})
    os.makedirs(os.path.join(out, "data", "tactics"), exist_ok=True)
    proto.write_text(os.path.join(out, "data", "protoy.xml"), ptext, penc)
    proto.write_text(os.path.join(out, "data", "stringtabley.xml"), stext, senc)
    write_tactics(copy_dir, out)
    return uid, ids


def write_tactics(copy_dir, out):
    """<out>\\data\\tactics\\TACTICS: the falconet's, shooting the leather cannon's own ball, its
    hitching and unhitching transitions as long as the leather cannon's clips (HAUL_DURATION)."""
    import re
    with open(os.path.join(copy_dir, "data", "tactics", "falconet.tactics"), "rb") as f:
        tac = f.read().decode("utf-8", "replace")
    if "<projectile>Cannonball</projectile>" not in tac:
        raise SystemExit("leather_cannon_unit: falconet.tactics shoots no Cannonball")
    tac = tac.replace("<projectile>Cannonball</projectile>", f"<projectile>{BALL_UNIT}</projectile>")
    for anim, clip in (("Bombard_unlimber", "unlimber"), ("Bombard_limber", "limber")):
        tac, n = re.subn(rf"(<anim>{anim}</anim>\s*<length>)[^<]*(</length>)",
                         lambda m, c=clip: f"{m.group(1)}{HAUL_DURATION[c]:g}{m.group(2)}", tac)
        if n != 1:
            raise SystemExit(f"leather_cannon_unit: falconet.tactics has {n} {anim} transitions")
    os.makedirs(os.path.join(out, "data", "tactics"), exist_ok=True)
    with open(os.path.join(out, "data", "tactics", TACTICS), "wb") as f:
        f.write(tac.encode("utf-8"))


class Written:
    """A written model and clip posed as the runtime poses them (scales: the track's, none for an
    empty curve, the rest's for a bone without a track)."""

    def __init__(self, model_bytes, clip_bytes):
        from aoe3game import gr2
        from aoe3game.gr2_anim import Animation, Basis, Curve, Rig
        mroot = gr2.load(model_bytes).root()
        self.rig = rig = Rig.of(mroot)
        rest_s = []
        for b in mroot.get("Skeletons")[0].get("Bones"):
            t = b.get("Transform")
            rest_s.append(np.array(t["scale_shear"], float).reshape(3, 3) if int(t.get("flags") or 0) & 4
                          else np.eye(3))
        croot = gr2.load(clip_bytes).root()
        self.anim = Animation(croot)
        self.C, self.sc = Basis.of(croot).to(rig.basis)
        curves = {tr.get("Name").lower(): Curve.of(tr.get("ScaleShearCurve"))
                  for tr in croot.get("TrackGroups")[0].get("TransformTracks")}
        self.scales = []
        for i, n in enumerate(rig.names):
            c = curves.get(n.lower())
            self.scales.append(rest_s[i] if c is None else (np.eye(3) if c.empty() else
                                                            self.C @ np.asarray(c.controls[0]).reshape(3, 3) @ self.C.T))

    def pose(self, t):
        from aoe3game.gr2_anim import frame, matrix_quat
        from aoe3game.gr2_skin import quat_matrix
        rig, C, sc = self.rig, self.C, self.sc
        out = []
        for i, n in enumerate(rig.names):
            tr = self.anim.tracks.get(n.lower())
            rp, rq = rig.rest[i]
            if tr is None:
                p, q = rp, rq
            else:
                p, q = tr.local(t, (None, None))
                p = rp if p is None else sc * (C @ p)
                q = rq if q is None else matrix_quat(C @ quat_matrix(q) @ C.T)
            m = frame(p, q)
            m[:3, :3] = m[:3, :3] @ self.scales[i]
            par = rig.parents[i]
            out.append(out[par] @ m if par >= 0 else m)
        return rig.by_name(out)


def read_back(model_bytes, clip_bytes, times, poses):
    """The largest distance between a bone as written and as meant, over a few moments."""
    w = Written(model_bytes, clip_bytes)
    worst = 0.0
    for k in np.linspace(0, len(times) - 1, 7).astype(int):
        got = w.pose(times[k])
        for n, m in got.items():
            if n in poses[k]:
                worst = max(worst, float(np.linalg.norm(m[:3, 3] - poses[k][n][:3, 3])))
    return worst


def written_items(game, model_bytes, P, tex_override=None, textures=None):
    """The written model's meshes posed at P (render items), our texture on our pieces and
    `textures` {mesh name: RGBA} on the others it names (the textures not in the game copy)."""
    import make_gun_camel as mgc
    from aoe3game import gr2_skin
    fig = mgc.Figure(game, model_bytes) if not isinstance(model_bytes, mgc.Figure) else model_bytes
    exact = {n: P[n.lower()] for n in fig.names if n.lower() in P}
    out = []
    for m, tex in fig.meshes:
        p = gr2_skin.deform(m["file_positions"], m["vertex_bones4"], m["vertex_weights4"], m["skin_names"], fig.skel,
                            exact)
        uv = m["uvs"]
        if m["name"].startswith("leather_") and tex_override is not None:
            tex = tex_override
        elif textures and m["name"] in textures:
            tex = textures[m["name"]]
        out.append((p, None, np.stack([uv[:, 0], 1 - uv[:, 1]], 1), m["triangles"], tex, (150, 120, 90)))
    return out


if __name__ == "__main__":
    main()
