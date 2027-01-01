# SPDX-License-Identifier: GPL-3.0-or-later
"""Where each face of the castle lies on its texture. No Blender and no numpy here.

One sheet of 512 x 512, as the game's own forts have. REGIONS are rectangles of it, in points from its top left corner, DOT points to a
unit of the model (the forts have 15 to 16). `place` gives every face of a finished model its corners there. Sides that no view shows
together share one picture: the back has the front's, the far side that of the stair's side turned over, the round towers all the same."""
import math

import model as M

SHEET, DOT, GAP = 512, 15.75, 2
S = M.S
DOT_M = DOT * S                             # points to a metre of the real castle
LONG = 2 * (M.X - M.IN)                     # a wall between its towers, in metres
DEEP = 2 * (M.Y - M.IN)
SLOTS = 7                                   # sides of a round tower in its picture: half of them
ARC = [0.0]                                 # of a dome, from its foot up
for (_r0, _z0), (_r1, _z1) in zip(M.ROUND["dome"][1:], M.ROUND["dome"][2:]):
    ARC.append(ARC[-1] + math.hypot(_r1 - _r0, _z1 - _z0))
FACET = 2 * M.ROUND["foot"] * math.sin(math.pi / M.SIDES)
DISC = 3.2                                  # the dome's picture: its half width
RAIL, BEAM = 1.15, 0.45                     # of a balcony: one picture, the heads of the beams under the rail
PITCH = 0.30                                # from one baluster to the next
T, V = M.TALL, M.VAULT
WIDE, SIDE = T["x"][1] - T["x"][0], T["y"][1] - T["y"][0]
VEND = V["x"][1] - V["x"][0]
VLONG = V["y"][1] - V["y"][0]
_n = 6
VARC = sum(math.dist(*[(VEND / 2 * math.cos(math.pi * k / _n), (V["top"] - V["wall"]) * math.sin(math.pi * k / _n)) for k in (i, i + 1)]) for i in range(_n // 2))

# Every region in metres: wide, high
SIZES = {
    "front": (LONG, M.PARAPET), "stair": (DEEP, M.PARAPET), "round": (SLOTS * FACET, M.ROUND["top"]), "dome": (6.6, 6.6),
    "tall_a": (WIDE, T["top"] - M.CORNICE), "tall_b": (SIDE, T["top"] - M.ROOF), "rim": (WIDE + 2 * T["out"], T["parapet"] - T["top"]),
    "roof": (M.X - 0.6, M.Y - 0.6), "rubble": (9.9, 7.4), "vault": (VLONG, VARC), "vault_end": (VEND, V["top"] - M.ROOF),
    "gable": (6.0, M.BELL["arch"] - M.PARAPET + 0.5), "bell": (2.5, M.BELL["top"] - M.BELL["arch"] + 0.25), "hood": (2.0, 1.95),
    "merlon": (3 * 1.35, M.MERLON), "coping": (7.0, 0.62), "rail": (15.6, RAIL + BEAM), "rail_end": (1.15, RAIL + BEAM), "cap": (7.0, 0.16),
    "boards": (3.4, 1.15), "flight": (4.6, 1.15), "steps": (2.7, 1.2), "gate": (4.34, 4.71), "block": (3.05, M.BLOCK["top"]), "door": (1.5, 2.9), "cloth": (1.9, 1.89),
    "iron": (2.0, 0.3),
}
SHAPES = {k: (math.ceil(w * DOT_M), math.ceil(h * DOT_M)) for k, (w, h) in SIZES.items()}


def pack(sizes, wide=SHEET, high=SHEET, gap=GAP):
    """A place for every rectangle on one sheet: each as low and as far left as the ones before leave it, in the first order that fits."""
    orders = [lambda n: (-sizes[n][0] * sizes[n][1],), lambda n: (-sizes[n][1], -sizes[n][0]), lambda n: (-sizes[n][0], -sizes[n][1]),
              lambda n: (-max(sizes[n]), -min(sizes[n])), lambda n: (-sizes[n][0] - sizes[n][1],)]
    for first in (("front", "stair"), ("front", "stair", "round"), ("front", "stair", "round", "tall_a", "tall_b"), ()):
        for order in orders:
            top, out = [0] * (wide + gap), {}
            for n in sorted(sizes, key=lambda n: (first.index(n) if n in first else len(first), *order(n), n)):
                w, h = sizes[n][0] + gap, sizes[n][1] + gap
                y, _waste, x = min((max(top[x:x + w]), sum(max(top[x:x + w]) - t for t in top[x:x + w]), x) for x in range(0, wide + gap - w + 1))
                out[n] = (x, y, *sizes[n])
                top[x:x + w] = [y + h] * w
            if max(top) - gap <= high:
                return out
    raise ValueError("the sheet is too small")


REGIONS = pack(SHAPES)


def frame(pts, tris):
    """Each corner along the first edge and away from it, in metres."""
    n = M.normal(pts, tris)
    e = M.unit(M.sub(pts[1], pts[0]))
    f = M.cross(n, e)
    out = [(M.dot(M.sub(p, pts[0]), e) / S, M.dot(M.sub(p, pts[0]), f) / S) for p in pts]
    left = min(u for u, _ in out)
    return [(u - left, v) for u, v in out]


def longwise(pts, tris):
    """The same with the longest edge of the first two along the region."""
    return frame(pts, tris) if math.dist(pts[0], pts[1]) >= math.dist(pts[1], pts[2]) else [(v, u) for u, v in frame(pts, tris)]


class Placer:
    def __init__(self):
        self.seen = {}

    def turn(self, *key):
        """How many faces of this kind came before."""
        self.seen[key] = self.seen.get(key, -1) + 1
        return self.seen[key]

    def put(self, name, uv, flip=False):
        """Corners in metres from the region's lower left corner, as points of the sheet; flip: the picture turned over."""
        x, y, w, h = REGIONS[name]
        wide, high = SIZES[name]
        return [(x + (wide - u if flip else u) / wide * w, y + h - v / high * h) for u, v in uv]

    def fit(self, name, uv, along=0.0, up=0.0, flip=False):
        """Pressed where the face is larger than its region; along, up: 0 to 1, where in the room that is left."""
        wide, high = SIZES[name]
        mu, mv = max(u for u, _ in uv), max(v for _, v in uv)
        ku, kv = min(1, wide / max(mu, 1e-6)), min(1, high / max(mv, 1e-6))
        x, y = (wide - mu * ku) * along, (high - mv * kv) * up
        return self.put(name, [(x + u * ku, y + v * kv) for u, v in uv], flip)

    def strip(self, name, uv, low=0.0, high=None, step=0.0):
        """A long face at another start each time, between two heights of its region; step: the start is a multiple of it."""
        wide = SIZES[name][0]
        mu, mv = max(u for u, _ in uv), max(v for _, v in uv)
        start = max(0.0, wide - mu) * ((self.turn("strip", name) * 0.382) % 1.0)
        if step:
            start = step * int(start / step + 1e-6)
        k, top = min(1.0, wide / mu), SIZES[name][1] if high is None else high
        return self.put(name, [(start + u * k, low + v / mv * (top - low)) for u, v in uv])

    def shaft(self, pts):
        """A side of a round tower: its slot is counted from the side that looks away from the keep."""
        x, y = (sum(p[i] for p in pts) / len(pts) / S for i in (0, 1))
        cx, cy = self.middle(pts)
        k = round(math.atan2(y - cy, x - cx) / (2 * math.pi) * M.SIDES - 1)
        away = round(math.atan2(cy, cx - M.SHIFT) / (2 * math.pi) * M.SIDES - 1)
        return (k - away) % M.SIDES

    def middle(self, pts):
        """The middle of the round tower that these belong to."""
        x, y = (sum(p[i] for p in pts) / len(pts) / S for i in (0, 1))
        cx, cy = min(M.CORNERS, key=lambda c: math.hypot(c[0] + M.SHIFT - x, c[1] - y))
        return cx + M.SHIFT, cy

    def face(self, part, role, pts, tris, uv, _tag):
        t = self.turn(part, role)
        uv = [(u / S, v / S) for u, v in uv]
        z = [p[2] / S for p in pts]
        if part == "round towers":
            slot = self.shaft(pts)
            if role in ("shaft", "head"):
                u = (slot + 1) % SLOTS * FACET                           # its whole width at any height: the next side goes on where it ends
                return self.put("round", [(u, z[0]), (u + FACET, z[1]), (u + FACET, z[2]), (u, z[3])])
            if role == "rim":
                return self.put("coping", [(slot % 6 + 0, 0.05), (slot % 6 + 1, 0.05), (slot % 6 + 1, 0.57), (slot % 6, 0.57)])
            cx, cy = self.middle(pts)                              # a disc seen from above, its way down the dome as long as the dome's
            out = []
            for p, h in zip(pts, z):
                x, y = p[0] / S - cx, p[1] / S - cy
                i = min(range(len(ARC)), key=lambda i: abs(M.ROUND["dome"][i + 1][1] - h))
                k = DISC * (1 - ARC[i] / ARC[-1]) / max(math.hypot(x, y), 1e-6)
                out.append((3.3 + x * k, 3.3 + y * k))
            return self.put("dome", out)
        if part == "keep" and role in ("front", "back", "stair", "far"):
            return self.put("front" if role in ("front", "back") else "stair", uv, flip=role == "far")
        if role == "inside":                                       # the top of a wall's picture, pressed to the height
            if part == "keep":
                return self.put("front", [(u * LONG / max(q for q, _ in uv), M.PARAPET - 0.8 + v / max(q for _, q in uv) * 0.8) for u, v in uv], flip=t % 2)
            return self.fit("rim", uv, flip=t % 2)
        if role == "tower":
            i = max(range(len(pts)), key=lambda q: abs(M.normal(pts, tris)[0]) > 0.5)
            wide = abs(M.normal(pts, tris)[0]) < 0.5
            foot = M.CORNICE if wide else M.ROOF
            del i
            w = max(u for u, _ in uv)
            return self.put("tall_a" if wide else "tall_b", [(u * (WIDE if wide else SIDE) / w, max(0.0, q - foot)) for (u, _v), q in zip(uv, z)], flip=M.normal(pts, tris)[0] > 0.5)
        if role == "tower rim":
            return self.fit("rim", uv)
        if role == "roof":
            if part == "keep":                                     # from the middle outwards, so that the four meet
                return self.put("roof", [(abs(p[0] / S - M.SHIFT), abs(p[1] / S)) for p in pts])
            return self.fit("roof", uv, 0.3, 0.3)
        if role == "merlon":
            w, h, k = max(u for u, _ in uv), max(v for _, v in uv), (t * 5) % 3
            return self.put("merlon", [((k + 0.03 + 0.94 * u / w) * 1.35, v / h * M.MERLON) for u, v in uv])
        if role in ("merlon side", "ledge", "coping", "hood side", "bell side"):
            return self.strip("coping", longwise(pts, tris), 0.04, 0.58)
        if role == "vault":
            k = t if t < 3 else 5 - t                              # both sides of the ridge
            step = VARC / 3
            lo, hi = k * step, (k + 1) * step
            along = [q[1] / S - V["y"][0] for q in pts]
            return self.put("vault", [(u, v) for u, v in zip(along, (lo, lo, hi, hi) if t < 3 else (hi, hi, lo, lo))])
        if role == "vault end":
            return self.put("vault_end", uv)
        if role in ("vault wall", "ramp wall", "stair wall"):
            return self.fit("rubble", uv, (t * 0.382) % 1, 0.0 if role == "stair wall" else 0.5, flip=t % 2)
        if role == "block":
            return self.put("block", uv) if M.normal(pts, tris)[0] < -0.5 else self.fit("rubble", uv, 0.2)
        if role in ("gable", "bell", "hood", "door"):
            return self.fit(role, uv)
        if role == "gate":
            n = M.normal(pts, tris)
            if abs(n[0]) > 0.5:                                    # across the steps: the two faces with the arch
                y0, z0 = (M.STAIR["y"][0] - 0.07) * S, GATE
                return self.put("gate", [((p[1] - y0) / S, p[2] / S - z0) for p in pts])
            return self.strip("coping", longwise(pts, tris), 0.04, 0.58)
        if role == "steps":
            if part == "stone stair":
                w, h = max(u for u, _ in frame(pts, tris)), max(v for _, v in frame(pts, tris))
                return self.put("steps", [(u, 0.62 + v / h * 0.56) for u, v in self.across(pts)])
            return self.fit("steps", self.across(pts), 0.5)
        if role == "risers":
            h = max(v for _, v in uv)
            return self.put("steps", [(u, v / h * 0.6) for u, v in uv])
        if role == "beams":
            return self.strip("rail", uv, 0.0, BEAM)
        if role == "rail":
            if part == "wooden stair":
                a = frame(pts, tris)
                h = 1.4
                k = [0, 0, h, h]
                w = max(math.dist(pts[0][:2], pts[1][:2]) / S, 0.3)
                start = PITCH * ((t * 3) % 20)
                del a
                return self.put("rail", [(start, k[0] + 0.1), (start + w, k[1] + 0.1), (start + w, k[2] + 0.1), (start, k[3] + 0.1)])
            return self.strip("rail", uv, BEAM, BEAM + RAIL, PITCH)
        if role == "rail end":
            h = max(v for _, v in uv)
            return self.put("rail_end", [(u, v + RAIL + BEAM - h) for u, v in uv])
        if role == "rail top":
            return self.strip("cap", longwise(pts, tris), 0.02, 0.14)
        if role == "boards":
            return self.strip("boards", longwise(pts, tris))
        if role == "flight":
            return self.fit("flight", [(u, v) for u, v in longwise(pts, tris)])
        if role == "cloth":
            w, h = max(u for u, _ in uv), max(v for _, v in uv)
            return self.put("cloth", [(u / w * 1.9, v / h * 1.89) for u, v in uv])
        if role == "iron":
            k = max(0.01, max(z) - min(z))
            return self.put("iron", [(min(1.9, (q - min(z)) / k * 1.9), 0.04 + 0.2 * (i in (1, 2))) for i, q in enumerate(z)])
        raise ValueError(f"{part}: no place for {role}")

    def across(self, pts):
        """A step: across the way, and along it."""
        y0, x1 = min(p[1] for p in pts), max(p[0] for p in pts)
        return [((p[1] - y0) / S, (x1 - p[0]) / S) for p in pts]


def _gate_foot(model):
    return min(p[2] for f in model.faces if f[1] == "gate" for p in f[2]) / S


_MODEL = M.castle()
GATE = _gate_foot(_MODEL)


def place(model):
    """For every face: its corners on the sheet, in points from the top left."""
    p, out = Placer(), []
    for part, role, pts, tris, uv, tag in model.faces:
        out.append(out[-1] if tag == "back" else p.face(part, role, pts, tris, uv, tag))
    return out


if __name__ == "__main__":
    used = sum(w * h for _, _, w, h in REGIONS.values())
    print(f"{used / SHEET ** 2:.0%} of the sheet")
    spots = place(_MODEL)
    for (part, role, *_), c in zip(_MODEL.faces, spots):
        x, y = [a for a, _ in c], [b for _, b in c]
        if min(x) < -1 or min(y) < -1 or max(x) > SHEET + 1 or max(y) > SHEET + 1:
            print("off the sheet:", part, role, [tuple(round(v) for v in q) for q in c])
