# SPDX-License-Identifier: GPL-3.0-or-later
"""How a deployed camel steps: the gait camel_walk.py (its walk) and camel_turn.py (its turn on the spot) share.

A camel walks by the side, not by diagonals: the hind hoof and then the front hoof of one side, then the other
side's (the game's camel does it in its walk clip). Each hoof stays on the ground for DUTY of the cycle, as far
ahead of its hip as behind it, so no leg is asked for more than its length (before 2026-12-27 a hoof stepped only
ahead or only behind its place, half a stride away: the hind legs did not reach and the hooves hung in the air).
It leaves the ground heel first about its toe, travels folded back, and comes down heel first. The trunk, the
shoulders, the hips and the neck move as in the game's walk clip, SWAY of it, about the stance they have here.

A pose in between (rising, settling) is solved the same way: the trunk blended, each hoof on a path of its own that
never leaves the ground without another holding the body (`Between`).
"""
import math

import numpy as np

import camel_turn as ct

WALK_CLIP = "zamburak_camel_walk00"   # the game's walk: the trunk's motion
CLIP_MID = 0.10                # the point of that clip where the left legs are at mid-stance
SWAY = 0.45                    # the share of its motion the trunk makes here (the clip goes about 5.5 units a second)
SWAY_BONES = ("hs bone chest", "hs bone stomach", "hs bone pelvis", "hs bone hip", "hs bone clavicle", "hs bone shoulder",
              "hs bone neck lower", "hs bone neck upper", "hs bone head")
DUTY = 0.64                    # the share of a cycle a hoof is on the ground
FRONT_AFTER = 0.09             # the front hoof comes down this much of a cycle after the hind one of its side
TRACK = {"frnt": 0.09, "back": 0.17}  # half the distance between a pair's hooves (the clip's: 0.03 to 0.12, faster)
AHEAD = {"frnt": 0.21, "back": -0.95}  # where a hoof stands under its hip: along the body from the unit's origin
LIFT = {"frnt": 0.13, "back": 0.12}   # how high the toe passes over the ground
HEEL_OFF = 0.30                # the last share of the stance: the heel leaves, the toe stays
TOE_OFF = 34.0                 # degrees the hoof has turned about its toe as it leaves
FOLD = 44.0                    # and the most it folds back on its way
HEEL_DOWN = 10.0               # degrees the toe is up as it comes down
SOLE = 0.020                   # a planted hoof's lowest point (as standing)
HOOVES = {"back lt": 0.0, "frnt lt": FRONT_AFTER, "back rt": 0.5, "frnt rt": 0.5 + FRONT_AFTER}
PITCH, DROP = 0.5, 0.10        # the stance: the trunk level, lowered this much from the standing idle (the legs reach)
RUMP_FIRST = 12.0              # degrees the rump leads the chest half way up or down
CLEAR = 0.012                  # a knee's or a hock's lowest point as it lies down or gets up
HOCK_UP = 0.7                  # how much the hock looks up, against back
# getting up, one side at a time, so that a hoof always holds it: the left hooves push from where they lie while the
# right ones step; then those push and the left ones step (when each side leaves the ground and lands; a front hoof
# goes and lands UP_FRONT later, once the chest is off it)
UP_STEP = {"rt": (0.05, 0.54), "lt": (0.44, 0.90)}
UP_FRONT = (0.05, 0.10)
UNFOLD = 0.78                  # the hooves have turned onto their soles by here
DOWN_HOLD = 0.30               # lying down: a hoof in the air is down by here
# and the front hooves fold first (it kneels), then the hind ones: when each one goes and when it is where it lies
FRONT_DOWN, HIND_DOWN = (0.10, 0.55), (0.50, 0.94)
DOWN_K, DOWN_POINTS = 12, 16   # the table of lying down: lifts 1/12 .. 11/12 (the step's own pose over them), at 16 points
# point 0 of a cycle: all four on the ground (the left just down, the right about to leave)
START = 0.5 * (FRONT_AFTER + DUTY - 0.5)


def bone_of(hoof):
    return "hs bone hoof " + hoof


def ramp(u, a, b):
    return ct.smooth((u - a) / (b - a)) if b > a else float(u >= b)


def inverse(y):
    """The u in [0, 1] whose smoothstep is y."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if ct.smooth(mid) < y else (lo, mid)
    return 0.5 * (lo + hi)


def _pitch_curve(duty):
    from aoe3game.gr2_pose import _monotone_slopes
    air = 1.0 - duty
    keys = np.array([(0.0, 0.0), (duty * (1.0 - HEEL_OFF), 0.0), (duty * 0.90, 0.45 * TOE_OFF), (duty, TOE_OFF),
                     (duty + 0.28 * air, FOLD), (duty + 0.80 * air, -HEEL_DOWN), (1.0, 0.0)])
    t, y = keys[:, 0], keys[:, 1]
    m = np.asarray(_monotone_slopes(t, y))

    def at(x):
        i = min(max(int(np.searchsorted(t, x, side="right")) - 1, 0), len(t) - 2)
        h = t[i + 1] - t[i]
        u = (x - t[i]) / h
        return float((2 * u**3 - 3 * u**2 + 1) * y[i] + (u**3 - 2 * u**2 + u) * h * m[i] + (3 * u**2 - 2 * u**3) * y[i + 1]
                     + (u**3 - u**2) * h * m[i + 1])
    return at


_PITCH = {}


def step(hoof, p, duty=DUTY):
    """(where the toe is, in cycles of ground ahead of its place; its lift 0..1; the hoof's pitch, degrees: toe
    trailing positive; on the ground?) at point `p` of a cycle."""
    t = (p + START - HOOVES[hoof]) % 1.0
    if duty not in _PITCH:
        _PITCH[duty] = _pitch_curve(duty)
    pitch = _PITCH[duty](t)
    if t < duty:
        return 0.5 * duty - t, 0.0, pitch, True
    u = (t - duty) / (1.0 - duty)
    return -0.5 * duty + ct.smooth(u) - (1.0 - duty) * u, math.sin(math.pi * u ** 0.85), pitch, False


class Gait:
    """The poses of one unit's camel. `pitch`, `drop`: how far its trunk is tipped nose down about the pelvis
    (degrees) and lowered from the standing idle; `way(s)`: the 4 x 4 move of the model's space under a hoof `s`
    cycles of ground ahead of its place; `wider`: metres each hoof stands farther out than in the walk; `apart`: in
    cycles, how far ahead of its place the leading hoof of each pair keeps (and the other behind it), so that legs
    that step sideways do not cross."""

    def __init__(self, author, way, pitch=PITCH, drop=DROP, wider=0.0, apart=0.0):
        self.a, self.way, self.wider = author, way, wider
        self.cam = author.u.camel
        self.H0 = self.stance(pitch, drop)
        self._hooves()
        self.lies = {h: float(self.cam.part_points(author.P_k, [bone_of(h)])[:, 1].min()) for h in HOOVES}
        # how each leg bends, in its upper bone's frame (lying, where both are well bent): it never flips its twist
        self.bends = {}
        for chain in (ct.FRONT, ct.BACK):
            for side in (" lt", " rt"):
                A, B, C = (author.P_k[b + side] for b in chain)
                self.bends[chain[0] + side] = np.linalg.inv(A[:3, :3]) @ np.cross(B[:3, 3] - A[:3, 3], C[:3, 3] - B[:3, 3])
        self.apart = dict.fromkeys(HOOVES, 0.0)
        for h in HOOVES if apart else ():              # sideways steps: the hoof ahead of its pair's other stays so
            other = h.split()[0] + (" rt" if h.endswith("lt") else " lt")
            go = (way(0.01) @ self.flat[h][:, 3] - self.flat[h][:, 3])[:3]
            ahead = float((self.flat[h][:3, 3] - self.flat[other][:3, 3]) @ go) > 0
            self.apart[h] = apart if ahead else -apart
        self._clip()

    def stance(self, pitch, drop):
        from aoe3game.gr2_pose import about, axis_matrix, transform_branch
        a, rig = self.a, self.cam.rig
        S = a.S
        pel = S["hs bone pelvis"][:3, 3]
        turn = min((about(pel, axis_matrix(a.side, sg * pitch)) for sg in (1.0, -1.0)), key=lambda m: (m[:3, :3] @ a.fwd)[1])
        P = transform_branch(S, rig, "hs bone chest", a.u.mgc.tr((0.0, -drop, 0.0)) @ turn)
        neck = P["hs bone neck lower"][:3, 3]
        return max((transform_branch(P, rig, "hs bone neck lower", about(neck, axis_matrix(a.side, sg * pitch)))
                    for sg in (1.0, -1.0)), key=lambda Q: Q["hs bone head"][1, 3])

    def _hooves(self):
        """Each hoof flat on the ground, its toe straight ahead, at its place; its toe and its sole's points in
        its own frame."""
        from aoe3game.gr2_pose import axis_matrix
        a = self.a
        self.flat, self.toe, self.sole = {}, {}, {}
        for h in HOOVES:
            b, end = bone_of(h), h.split()[0]
            F = a.S[b].copy()
            pts = self.cam.part_points(a.S, [b])
            loc = (np.linalg.inv(F) @ np.c_[pts, np.ones(len(pts))].T).T[:, :3]
            low = loc[pts[:, 1] < pts[:, 1].min() + 0.05]
            front = low[np.argsort(-((F[:3, :3] @ low.T).T @ a.fwd))[:2]].mean(0)
            # straight ahead: the line from the hoof's bone to its toe along the body
            d = F[:3, :3] @ front
            yaw = math.degrees(math.atan2(d[0], d[2]) - math.atan2(a.fwd[0], a.fwd[2]))
            out = 6.0 * (1.0 if h.endswith("rt") else -1.0) * (1.0 if a.side[0] > 0 else -1.0)
            F[:3, :3] = axis_matrix(np.array([0.0, 1.0, 0.0]), -yaw + out) @ F[:3, :3]
            self.sole[h], self.toe[h] = loc, front
            side = float(np.sign((a.S[b][:3, 3] - a.S["hs bone pelvis"][:3, 3]) @ a.side))
            T = AHEAD[end] * a.fwd + side * (TRACK[end] + self.wider) * a.side + self.origin()
            low_y = float((F[:3, :3] @ loc.T)[1].min())
            F[:3, 3] = T
            F[1, 3] = SOLE - low_y
            self.flat[h] = F

    def origin(self):
        """The body's own middle line at the unit's origin."""
        a = self.a
        c = 0.5 * (a.S["hs bone chest"][:3, 3] + a.S["hs bone pelvis"][:3, 3])
        return np.array([1.0, 0.0, 1.0]) * ((c @ a.side) * a.side)

    def _clip(self):
        from aoe3game.gr2_anim import matrix_quat
        u = self.a.u
        clip = self.cam.anim(u.mgc.ZAMB + WALK_CLIP)
        n = 48
        rows = [self.cam.locals_(clip, clip.duration * k / n) for k in range(n)]
        self.sway = {}
        for name, i in u.index.items():
            if not name.startswith(SWAY_BONES):
                continue
            pos = np.array([r[i][0] for r in rows], np.float64)
            quat = np.array([r[i][1] for r in rows], np.float64)
            for k in range(1, n):
                if quat[k] @ quat[k - 1] < 0:
                    quat[k] = -quat[k]
            mean = quat.mean(0) / np.linalg.norm(quat.mean(0))
            self.sway[name] = (pos - pos.mean(0), quat, mean)
        self._mq = matrix_quat

    def trunk(self, p):
        """The stance with the trunk moved as the clip moves it at this point of the cycle."""
        rig, u = self.cam.rig, self.a.u
        k = ((p + START - 0.5 * DUTY - 0.5 * FRONT_AFTER + CLIP_MID) % 1.0) * 48
        k0, f = int(k) % 48, k - int(k)
        W = {n: v.copy() for n, v in self.H0.items()}
        for name in rig.names:                         # parents come first
            n = name.lower()
            if n not in self.sway:
                continue
            i = u.index[n]
            pos, quat, mean = self.sway[n]
            q = quat[k0] + f * (quat[(k0 + 1) % 48] - quat[k0])
            q = q / np.linalg.norm(q)
            d = ct.qmul(q, mean * np.array([-1.0, -1.0, -1.0, 1.0]))   # the turn in the parent's frame
            d = np.array([0.0, 0.0, 0.0, 1.0]) + SWAY * ((d if d[3] >= 0 else -d) - np.array([0.0, 0.0, 0.0, 1.0]))
            R = ct.quat_matrix_of(d / np.linalg.norm(d))
            par = W[rig.names[rig.parents[i]].lower()]
            P3 = par[:3, :3]
            turn = np.eye(4)
            turn[:3, :3] = P3 @ R @ np.linalg.inv(P3)
            turn[:3, 3] = W[n][:3, 3] - turn[:3, :3] @ W[n][:3, 3]
            if n == "hs bone chest":                   # the trunk's root: it bobs and rolls
                turn[:3, 3] += P3 @ (SWAY * (pos[k0] + f * (pos[(k0 + 1) % 48] - pos[k0])))
            from aoe3game.gr2_pose import transform_branch
            W = transform_branch(W, rig, n, turn)
        return W

    def step(self, h, p):
        where, up, pitch, ground = step(h, p)
        return where + self.apart[h], up, pitch, ground

    def hoof(self, h, p):
        """The hoof's target frame at point `p`."""
        where, up, pitch, _down = self.step(h, p)
        return self.placed(h, self.way(where), up * LIFT[h.split()[0]], pitch)

    def placed(self, h, move, up, pitch):
        """The hoof `h` flat at its place moved by `move`, turned `pitch` degrees about its toe (heel up) and
        lifted `up`; its lowest point never under the ground."""
        from aoe3game.gr2_pose import axis_matrix
        F = move @ self.flat[h]
        toe = F[:3, :3] @ self.toe[h] + F[:3, 3]
        fwd = move[:3, :3] @ self.a.fwd
        side = move[:3, :3] @ self.a.side
        m = min((axis_matrix(side, sg * pitch) for sg in (1.0, -1.0)), key=lambda q: (q @ fwd)[1] * (1 if pitch >= 0 else -1))
        G = F.copy()
        G[:3, :3] = m @ F[:3, :3]
        G[:3, 3] = toe - G[:3, :3] @ self.toe[h]
        low = float((G[:3, :3] @ self.sole[h].T)[1].min() + G[1, 3])
        G[1, 3] += SOLE - low + up
        return G

    def legs(self, W, frames):
        """`W` with each leg solved to its hoof's frame: two-bone IK, the carpus forward, the hock back and up (up
        alone when the leg lies along the ground, as it folds)."""
        from aoe3game.gr2_pose import two_bone_ik
        a = self.a
        for h, F in frames.items():
            end, side = h.split()
            chain, pole = (ct.FRONT, a.fwd) if end == "frnt" else (ct.BACK, HOCK_UP * np.array([0.0, 1.0, 0.0]) - a.fwd)
            upper, middle, hoof = (b + " " + side for b in chain)
            W = two_bone_ik(W, self.cam.rig, upper, middle, hoof, F[:3, 3], pole, None, None, end_frame=F[:3, :3],
                            bend_normal=self.bends[upper])
        return W

    def body(self, p):
        return self.legs(self.trunk(p), {h: self.hoof(h, p) for h in HOOVES})

    # -- getting up and lying down

    def _solved(self, W, frames, lift):
        """`W` (the trunk blended, `lift` of the way up) tipped rump first, its legs on `frames`, nothing under
        the ground."""
        from aoe3game.gr2_pose import about, axis_matrix, transform_branch
        a, cam, rig = self.a, self.cam, self.cam.rig
        ch = W["hs bone chest"][:3, 3]
        extra = RUMP_FIRST * math.sin(math.pi * lift)
        W = transform_branch(W, rig, "hs bone chest", min((about(ch, axis_matrix(a.side, sg * extra)) for sg in (1.0, -1.0)),
                                                          key=lambda m: (m[:3, :3] @ a.fwd)[1]))
        for _ in range(4):
            Q = self.legs(W, frames)
            knees = min(float(cam.part_points(Q, [b + s])[:, 1].min()) for s in (" lt", " rt")
                        for b in ("hs bone forearm", "hs bone shin"))
            if knees >= CLEAR - 2e-3:
                break
            up = np.eye(4)
            up[1, 3] = CLEAR - knees
            W = transform_branch(W, rig, "hs bone chest", up)
        return Q

    def _on_path(self, h, move, up, pitch, share):
        """The hoof `h` placed (see `placed`), its frame `share` of the way from the lying one's to that (a fore one
        lies with its sole up and the toe back: its toe passes under it as a hoof folds, never over: before 2026-12-27
        it pointed at the sky; a hind one lies on its sole), its lowest point `up` over the ground."""
        G = self.placed(h, move, up, pitch)
        G[:3, :3] = ct.flex(self.a.P_k[bone_of(h)][:3, :3], G[:3, :3], -self.a.side, share)
        low = float((G[:3, :3] @ self.sole[h].T)[1].min() + G[1, 3])
        G[1, 3] += self.lies[h] + (SOLE - self.lies[h]) * share + up - low
        return G

    def rise(self, lift, row, ahead=0.0):
        """The camel `lift` of the way up from lying to point 0 (`row`: its track row). `ahead`: the cycles of
        ground it goes meanwhile (a planted hoof stays behind with the ground)."""
        t = inverse(lift)
        W = self.a.composed(row, 0.0, lift)
        frames = {}
        for h in HOOVES:
            where, _u, pitch, _d = self.step(h, 0.0)
            K = self.a.P_k[bone_of(h)][:3, 3]
            t0, t1 = UP_STEP[h[-2:]]
            if h.startswith("frnt"):
                t0, t1 = t0 + UP_FRONT[0], t1 + UP_FRONT[1]
            # where it lies, left behind by the way gone while it pushes
            K = K + (self.way(-ahead * min(t, t0)) @ self.flat[h][:, 3] - self.flat[h][:, 3])[:3]
            at = where + ahead * (1.0 - t)              # the place on the ground it comes down on, as it goes by
            G = self._on_path(h, self.way(at), 0.0, pitch * ramp(t, 0.7, 1.0), ramp(t, 0.0, UNFOLD))
            k = ramp(t, t0, t1)
            G[[0, 2], 3] = (1.0 - k) * K[[0, 2]] + k * G[[0, 2], 3]
            G[1, 3] += LIFT[h.split()[0]] * math.sin(math.pi * k) ** 1.2
            frames[h] = G
        return self._solved(W, frames, lift)

    def down(self, p, lift, row):
        """The camel lying down from point `p` of its step (`row`: its track row there), still `lift` of the way
        up: the hooves in the air come down where they will lie; of those on the ground, the front ones fold under it
        first, then the hind ones, low, so that one always holds it."""
        t = inverse(1.0 - lift)
        W = self.a.composed(row, 0.0, lift)
        frames = {}
        for h in HOOVES:
            where, up, pitch, ground = self.step(h, p)
            K = self.a.P_k[bone_of(h)][:3, 3]
            fall = 1.0 - ramp(t, 0.0, DOWN_HOLD)
            G = self._on_path(h, self.way(where), up * LIFT[h.split()[0]] * fall, pitch * fall, 1.0 - ramp(t, 1.0 - UNFOLD, 1.0))
            k = ramp(t, *(FRONT_DOWN if h.startswith("frnt") else HIND_DOWN)) if ground else ramp(t, 0.0, 0.5)
            G[[0, 2], 3] = (1.0 - k) * G[[0, 2], 3] + k * K[[0, 2]]
            if ground:
                G[1, 3] += 0.05 * math.sin(math.pi * k)
            frames[h] = G
        return self._solved(W, frames, lift)

    def stretch(self, W, frames):
        """{hoof: how far its target is from its thigh, in lengths of the leg}."""
        out = {}
        for h, F in frames.items():
            end, side = h.split()
            up, mid, _e = ct.FRONT if end == "frnt" else ct.BACK
            A, B, C = (W[b + " " + side][:3, 3] for b in (up, mid, _e))
            out[h] = float(np.linalg.norm(F[:3, 3] - A) / (np.linalg.norm(B - A) + np.linalg.norm(C - B)))
        return out
