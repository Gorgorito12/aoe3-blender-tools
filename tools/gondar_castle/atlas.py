# SPDX-License-Identifier: GPL-3.0-or-later
"""Where each face of the castle lies on its texture. No Blender and no numpy here.

One sheet of 512 x 512, as the game's own forts have. REGIONS are rectangles of it, in points from its top left corner, DOT points to a
unit of the model (the forts have 15 to 16; the castle is smaller, so it can have more). `place` gives every face of a finished model its
corners there. Sides that no view shows together share one picture: the far side has that of the stair's side turned over, the round towers
all the same.

The open rails have a small sheet of their own, RAIL_SHEET x RAIL_SHEET, where alpha 0 is a hole. It repeats along its width."""
import math

import model as M

SHEET, GAP = 512, 2
S = M.S
DOT_M = 12.6                                # points to a metre of the real castle
DOT = DOT_M / S                             # 18.1
LONG = 2 * (M.X - M.IN)                     # a wall between its towers, in metres
DEEP = 2 * (M.Y - M.IN)
SLOTS = 7                                   # sides of a round tower in its picture: half of them
ARC = [0.0]                                 # of a dome, from its foot up
for (_r0, _z0), (_r1, _z1) in zip(M.ROUND["dome"][1:], M.ROUND["dome"][2:]):
    ARC.append(ARC[-1] + math.hypot(_r1 - _r0, _z1 - _z0))
FACET = 2 * M.ROUND["foot"] * math.sin(math.pi / M.SIDES)
DISC = 3.2                                  # the dome's picture: its half width
RAIL, BEAM = 1.15, 0.45                     # of a balcony: its rail, and the heads of the beams under it
PITCH = 0.30                                # from one baluster to the next
RAIL_SHEET, RAIL_WIDE, CROSS = 128, 4.8, 1.2                      # the sheet of the rails, its width in metres, one crossed panel
ROWS = {"rail": (0, 43), "cross": (43, 43), "flight rail": (86, 42)}                          # its rows: from the top, and how high
CUT = ("rail", "cross")                     # the roles that lie on it
T, V = M.TALL, M.VAULT
WIDE, SIDE = T["x"][1] - T["x"][0], T["y"][1] - T["y"][0]
VEND = V["x"][1] - V["x"][0]
VLONG = V["y"][1] - V["y"][0]
_n = 6
VARC = sum(math.dist(*[(VEND / 2 * math.cos(math.pi * k / _n), (V["top"] - V["wall"]) * math.sin(math.pi * k / _n)) for k in (i, i + 1)]) for i in range(_n // 2))

MERLON = 0.9

# Every region in metres: wide, high
SIZES = {
    "front": (LONG, M.PARAPET), "back": (LONG, M.PARAPET), "stair": (DEEP, M.PARAPET), "round": (SLOTS * FACET, M.ROUND["top"]), "dome": (6.6, 6.6),
    "tall_a": (WIDE, T["top"] - M.CORNICE), "tall_b": (SIDE, T["top"] - M.ROOF), "rim": (WIDE + 2 * T["out"], T["parapet"] - T["top"]),
    "roof": (M.X - 0.6, M.Y - 0.6), "rubble": (9.9, 7.4), "vault": (VLONG, VARC), "vault_end": (VEND, V["top"] - M.ROOF),
    "gable": (M.BELL["half"] - M.BELL["gable"], M.BELL["arch"] - M.PARAPET + 0.5), "portal": (2 * M.BELL["gable"], M.BELL["top"] - M.PARAPET), "bell": (1.12, 1.35),
    "hood": (2 * M.HOOD["half"], M.HOOD["top"] - T["top"] - 0.1), "entry": M.ENTRY, "head_door": (FACET, M.ROUND["top"] - M.ROOF),
    "merlon": (3 * MERLON, M.MERLON), "coping": (7.0, 0.62),
    "boards": (3.4, 1.15), "flight": (4.6, 1.15), "steps": (2.7, 1.2), "stairs": (0.99, 3.2), "gate": (4.34, 3.55), "block": (3.05, M.BLOCK["top"]),
    "iron": (2.0, 0.3),
}
# a door or window put before a wall: each has a region of its own, for the stone round it is that of its own wall (`under`)
SIZES.update({f"door {i}": (1.5, 2.9) for i in range(5)})
SIZES.update({f"window {i}": (1.15, 2.35) for i in range(3)})
SHAPES = {k: (math.ceil(w * DOT_M), math.ceil(h * DOT_M)) for k, (w, h) in SIZES.items()}


def pack(sizes, wide=SHEET, high=SHEET, gap=GAP):
    """A place for every rectangle on one sheet: each as low and as far left as the ones before leave it, in the first order that fits."""
    orders = [lambda n: (-sizes[n][0] * sizes[n][1],), lambda n: (-sizes[n][1], -sizes[n][0]), lambda n: (-sizes[n][0], -sizes[n][1]),
              lambda n: (-max(sizes[n]), -min(sizes[n])), lambda n: (-sizes[n][0] - sizes[n][1],)]
    for first in (("front", "back"), ("front", "back", "stair"), ("front", "stair", "back"), ("front", "stair"), ("front", "back", "stair", "round"), ()):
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
            if role == "head door":
                return self.put("head_door", [(0, 0), (FACET, 0), (FACET, M.ROUND["top"] - M.ROOF), (0, M.ROUND["top"] - M.ROOF)])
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
            return self.put("stair" if role == "far" else role, uv, flip=role == "far")
        if role == "inside":                                       # the top of a wall's picture, pressed to the height
            if part == "keep":
                return self.put("front", [(u * LONG / max(q for q, _ in uv), M.PARAPET - 0.8 + v / max(q for _, q in uv) * 0.8) for u, v in uv], flip=t % 2)
            return self.fit("rim", uv, flip=t % 2)
        if role == "tower":
            wide = abs(M.normal(pts, tris)[0]) < 0.5
            w, foot = max(u for u, _ in uv), M.CORNICE if wide else M.ROOF
            return self.put("tall_a" if wide else "tall_b", [(u * (WIDE if wide else SIDE) / w, max(0.0, q - foot)) for (u, _v), q in zip(uv, z)], flip=M.normal(pts, tris)[0] > 0.5)
        if role == "tower rim":
            return self.fit("rim", uv)
        if role == "roof":
            if part == "keep":                                     # from the middle outwards, so that the four meet
                return self.put("roof", [(abs(p[0] / S - M.SHIFT), abs(p[1] / S)) for p in pts])
            return self.fit("roof", uv, 0.3, 0.3)
        if role == "merlon":
            w, h, k = max(u for u, _ in uv), max(v for _, v in uv), (t * 5) % 3
            return self.put("merlon", [((k + 0.03 + 0.94 * u / w) * MERLON, v / h * M.MERLON) for u, v in uv])
        if role in ("slim", "slim head"):
            h, k, w = max(v for _, v in uv), t % 3, max(u for u, _ in uv)
            lo, hi = (0.0, 0.8) if role == "slim" else (0.8, 1.0)
            return self.put("merlon", [((k + 0.1 + 0.8 * u / w) * MERLON, (lo + v / h * (hi - lo)) * M.MERLON) for u, v in uv])
        if role == "stair wall":                                   # the stone stair's: all its blocks in one picture, that of the towers, which is plain up to the first floor
            x, k = [p[0] / S - M.SHIFT for p in pts], 0.85
            side = abs(M.normal(pts, tris)[1]) > 0.5
            y0 = min(p[1] for p in pts)
            return self.put("round", [((-M.X - a - (0 if side else (p[1] - y0) / S)) * k + 0.03, b * k) for a, b, p in zip(x, z, pts)])
        if role == "wing" and M.normal(pts, tris)[0] > 0.5:        # goes on from the tall tower's side, as in a mirror
            return self.put("tall_b", [(p[1] / S - T["y"][1], b - M.ROOF) for p, b in zip(pts, z)])
        if role in ("merlon side", "ledge", "coping", "hood side", "bell side", "reveal", "gate side", "portal side"):
            return self.strip("coping", longwise(pts, tris), 0.04, 0.58)
        if role == "vault":
            k = t if t < 3 else 5 - t                              # both sides of the ridge
            step = VARC / 3
            lo, hi = k * step, (k + 1) * step
            along = [min(VLONG, max(0.0, q[1] / S - V["y"][0])) for q in pts]
            return self.put("vault", [(u, v) for u, v in zip(along, (lo, lo, hi, hi) if t < 3 else (hi, hi, lo, lo))])
        if role == "vault end":
            return self.put("vault_end", uv)
        if role == "vault arch":                                   # the plaster under the arch: the head of that picture
            return self.put("vault_end", [(u * VEND / max(a for a, _ in uv), V["wall"] - M.ROOF + v) for u, v in uv])
        if role == "skirting":                                     # the plaster of the vault
            return self.fit("vault", uv, 0.3, 0.7)
        if role in ("vault wall", "ramp wall", "tower foot", "wing", "pier", "low wall", "vault back"):
            return self.fit("rubble", uv, (t * 0.382) % 1, 0.5, flip=t % 2)
        if role == "block":
            return self.put("block", uv) if M.normal(pts, tris)[0] < -0.5 else self.fit("rubble", uv, 0.2)
        if role in ("door", "window"):
            return self.fit(f"{role} {self.turn('patch', role)}", uv)
        if role in ("bell", "entry"):
            return self.fit(role, uv)
        x = [p[0] / S - M.SHIFT for p in pts]
        if role == "gable":                                        # both halves of the blind arch: from its middle outwards
            return self.put("gable", [(max(0.0, abs(a - M.BELL["x"]) - M.BELL["gable"]), b - M.PARAPET + 0.5) for a, b in zip(x, z)])
        if role == "portal":
            return self.put("portal", [(a - M.BELL["x"] + M.BELL["gable"], b - M.PARAPET) for a, b in zip(x, z)])
        if role == "hood":
            return self.put("hood", [(a - M.HOOD["x"] + M.HOOD["half"], b - T["top"] - 0.1) for a, b in zip(x, z)])
        if role == "gate":                                         # across the steps
            return self.put("gate", [(p[1] / S - M.STAIR["y"][0] + 0.07, b - GATE) for p, b in zip(pts, z)])
        if role == "steps":
            if part == "stone stair":
                w, h = max(u for u, _ in frame(pts, tris)), max(v for _, v in frame(pts, tris))
                return self.put("steps", [(u, 0.62 + v / h * 0.56) for u, v in self.across(pts)])
            return self.fit("steps", self.across(pts), 0.5)
        if role == "stairs":                                       # several steps in one picture, from below to above
            y, x = [p[1] / S for p in pts], [p[0] / S for p in pts]
            return self.put("stairs", [((a - min(x)) / (max(x) - min(x)) * SIZES["stairs"][0], (max(y) - b) / (max(y) - min(y)) * SIZES["stairs"][1]) for a, b in zip(x, y)])
        if role == "risers":
            h = max(v for _, v in uv)
            return self.put("steps", [(u, v / h * 0.6) for u, v in uv])
        if role in CUT:                                            # upright at any slope; whole panels, or from one baluster to another
            w, h = math.dist(pts[0][:2], pts[1][:2]) / S, (pts[3][2] - pts[0][2]) / S
            n = max(1, round(w / CROSS / 1.15)) * CROSS if role == "cross" else max(1, round(w / PITCH)) * PITCH
            row, high = ROWS["flight rail" if part == "wooden stair" and role == "rail" else role]
            up = min(1.0, h / (RAIL + BEAM))
            return [(a / RAIL_WIDE * RAIL_SHEET, row + high - b * high) for a, b in ((0, 1 - up), (n, 1 - up), (n, 1), (0, 1))]
        if role == "boards":
            return self.strip("boards", longwise(pts, tris))
        if role == "flight":
            return self.fit("flight", [(u, v) for u, v in longwise(pts, tris)])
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


def affine(a, b):
    """The 2 x 3 numbers that take the points a to the points b, both flat; of a face's corners the first three that are no line."""
    for i in range(1, len(a) - 1):
        (x0, y0), (x1, y1), (x2, y2) = a[0], a[i], a[i + 1]
        d = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(d) > 1e-6:
            break
    out = []
    for k in (0, 1):
        p, q = b[i][k] - b[0][k], b[i + 1][k] - b[0][k]
        m, n = (p * (y2 - y0) - q * (y1 - y0)) / d, (q * (x1 - x0) - p * (x2 - x0)) / d
        out.append((m, n, b[0][k] - m * x0 - n * y0))
    return out


def under(model, places):
    """For each door and window with a region of its own: {region: (the region of the wall it stands before, affine from the points of
    the first to those of the second)}. So the stone round it can be that wall's, point by point."""
    p, out, near = Placer(), {}, 0.1
    flat = lambda pts, n, e, o: [(M.dot(M.sub(q, o), e), q[2]) for q in pts]  # noqa: E731
    region = lambda c: next(k for k, (x, y, w, h) in REGIONS.items() if x - .01 <= sum(a for a, _ in c) / len(c) <= x + w + .01 and y - .01 <= sum(b for _, b in c) / len(c) <= y + h + .01)  # noqa: E731
    for (part, role, pts, tris, _uv, _tag), corners in zip(model.faces, places):
        if role == "head door":
            u, z = (p.shaft(pts) + 1) % SLOTS * FACET, [q[2] / S for q in pts]
            wall = p.put("round", [(u, z[0]), (u + FACET, z[1]), (u + FACET, z[2]), (u, z[3])])
            new = ("round", affine(corners, wall))
            if out.setdefault("head_door", new) != new:
                raise ValueError("the doors of the round towers stand on different sides of the picture")
        elif role in ("door", "window", "entry"):
            n, o = M.normal(pts, tris), pts[0]
            e = M.unit(M.sub(pts[1], pts[0]))
            mid = tuple(sum(q[i] for q in pts) / 4 for i in range(3))
            for (_p, r, q, t, _u, _t), c in zip(model.faces, places):
                if r in ("door", "window", "entry") or M.dot(M.normal(q, t), n) < 0.999 or not 0 < M.dot(M.sub(mid, q[0]), n) < near:
                    continue
                f, m = flat(q, n, e, o), flat([mid], n, e, o)[0]
                if all((b[0] - a[0]) * (m[1] - a[1]) - (b[1] - a[1]) * (m[0] - a[0]) > 0 for a, b in zip(f, f[1:] + f[:1]) if math.dist(a, b) > 1e-6):
                    g, h = affine(corners, flat(pts, n, e, o)), affine(f, c)
                    out[region(corners)] = (region(c), [(a * g[0][0] + b * g[1][0], a * g[0][1] + b * g[1][1], a * g[0][2] + b * g[1][2] + d) for a, b, d in h])
                    break
            else:
                raise ValueError(f"{part}: no wall behind its {role}")
    return out


if __name__ == "__main__":
    used = sum(w * h for _, _, w, h in REGIONS.values())
    print(f"{used / SHEET ** 2:.0%} of the sheet")
    spots = place(_MODEL)
    for (part, role, *_), c in zip(_MODEL.faces, spots):
        if role in CUT:
            continue
        x, y = [a for a, _ in c], [b for _, b in c]
        if min(x) < -1 or min(y) < -1 or max(x) > SHEET + 1 or max(y) > SHEET + 1:
            print("off the sheet:", part, role, [tuple(round(v) for v in q) for q in c])
