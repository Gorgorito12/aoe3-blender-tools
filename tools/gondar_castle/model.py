# SPDX-License-Identifier: GPL-3.0-or-later
"""Fasilides' Castle (Fasil Ghebbi, Gondar) as plain data: faces with a part, a material role and their place on it. No Blender here.

Only the main structure: the keep with its four round towers, the tall square tower, what stands on the roof, the balconies and the
outside stair. The ruins, the long wall, the annexe with its turret and the stables are left out.

Everything below is written in metres of the real castle, measured on the elevations and plans with a 5 m grid that the Zamani
Project (University of Cape Town) publishes; `S` takes them to the units of the stock models (a soldier is 3.7 high, 1 is 0.615 of
the game's units). No geometry of their survey is used. The keep is 21.6 m deep: 20.4 here, so that the stair has its room.

-Y is the front with the long balcony, -X the side with the stair, +X and +Y the two that the game's first view does not see; up is
+Z. The whole stands in the obstruction of the Agra Fort, 18 x 14 of the game's units: HALF."""
import math

UPM = 0.615157485
HALF = (9 / UPM, 7 / UPM)                   # 14.63 x 11.38
LIMIT = 2000
S = 0.87

SIDES = 14                                  # of a round tower
X, Y = 10.2, 10.05                          # half the keep; the round towers stand on its corners
IN = 1.9                                    # a wall ends this far from the corner, inside the round tower
FLOOR, CORNICE, PARAPET, MERLON, ROOF = 7.3, 14.7, 15.5, 1.5, 14.3
ROUND = dict(foot=2.65, head=2.33, top=19.0, dome=[(2.52, 19.0), (2.52, 19.35), (2.36, 20.3), (1.86, 21.15), (1.02, 21.68), (0.0, 21.85)])
TALL = dict(x=(2.9, 9.75), y=(-Y, -4.0), band=20.2, top=25.8, parapet=26.7, out=0.22)
VAULT = dict(x=(-5.6, -2.1), y=(1.5, 8.9), wall=19.0, top=20.8)
RAMP = dict(y=(-4.0, 6.6), x=(2.9, 4.6), high=20.9, low=16.6)
BELL = dict(x=-0.9, half=3.0, arch=16.9, gable=1.25, top=19.3)
STAIR = dict(y=(-7.75, -3.55), wall=0.75, land=1.5, far=9.6, steps=11, gate=0.52)
BLOCK = dict(y=(-3.55, -0.5), x=5.4, top=5.7)
POLE = dict(at=(8.6, -5.2), top=32.2, flag=(2.0, 1.5))

# What the texture draws on the walls: (wall, middle along it, sill, width, height, kind). `along` is +X on the front and the back, +Y on the
# two sides.
# The back shows the picture of the front and the far side that of the stair, turned over: no view has both.
OPENINGS = [
    ("front", -6.4, 0.0, 1.9, 4.1, "door"), ("front", -0.3, 0.0, 1.9, 4.1, "door"),
    ("front", -6.4, 7.5, 1.9, 4.3, "door"), ("front", -0.3, 7.5, 1.9, 4.3, "door"), ("front", 4.7, 7.5, 1.8, 4.3, "door"),
    ("front", 6.3, 16.0, 1.1, 2.1, "window"), ("front", 6.3, 20.5, 1.2, 2.5, "door"),
    ("stair", 6.2, 7.5, 1.8, 4.2, "door"), ("stair", 0.5, 7.5, 1.8, 4.2, "door"), ("stair", -5.6, 7.5, 1.8, 4.2, "door"),
    ("stair", 6.2, 3.6, 1.0, 1.6, "window"), ("stair", 2.6, 0.0, 1.7, 3.4, "door"),
    ("far", 6.2, 7.5, 1.8, 4.2, "door"), ("far", 0.5, 7.5, 1.8, 4.2, "door"), ("far", -5.6, 7.5, 1.8, 4.2, "door"),
    ("far", 6.2, 3.6, 1.0, 1.6, "window"), ("far", 2.6, 0.0, 1.7, 3.4, "door"),
    ("back", 6.4, 0.0, 1.9, 4.1, "door"), ("back", 0.3, 0.0, 1.9, 4.1, "door"),
    ("back", 6.4, 7.5, 1.9, 4.3, "door"), ("back", 0.3, 7.5, 1.9, 4.3, "door"), ("back", -4.7, 7.5, 1.8, 4.3, "door"),
]

CORNERS = ((-X, -Y), (X, -Y), (X, Y), (-X, Y))


class Model:
    def __init__(self):
        self.faces = []                     # (part, role, points, triangles, uv, tag: smooth group, or both / back for a face and its other side)

    def add(self, part, role, pts, tris=None, two=False, smooth=None):
        """A face, counter-clockwise seen from outside; two: seen from both sides."""
        pts = [tuple(float(c) for c in p) for p in pts]
        tris = tris or [(0, i, i + 1) for i in range(1, len(pts) - 1)]
        self.faces.append((part, role, pts, tris, None, "both" if two else smooth))
        if two:
            self.faces.append((part, role, pts, [t[::-1] for t in tris], None, "back"))

    def finished(self, shift):
        """In the units of the stock models, in the middle of its ground, each face with its uv: along the ground, and up."""
        m = Model()
        for part, role, pts, tris, _uv, tag in self.faces:
            p = [((x + shift) * S, y * S, z * S) for x, y, z in pts]
            m.faces.append((part, role, p, tris, flat_uv(p, tris), tag))
        return m

    def count(self, part=None):
        return sum(len(f[3]) for f in self.faces if part in (None, f[0]))

    def parts(self):
        return list(dict.fromkeys(f[0] for f in self.faces))


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def unit(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def normal(pts, tris):
    n = (0.0, 0.0, 0.0)
    for i, j, k in tris:
        c = cross(sub(pts[j], pts[i]), sub(pts[k], pts[i]))
        n = (n[0] + c[0], n[1] + c[1], n[2] + c[2])
    return unit(n)


def flat_uv(pts, tris):
    n = normal(pts, tris)
    u = unit(cross((0, 0, 1), n)) if abs(n[2]) < 0.999 else (1.0, 0.0, 0.0)
    v = cross(n, u)
    a = [(dot(p, u), dot(p, v)) for p in pts]
    lo = (min(x for x, _ in a), min(y for _, y in a))
    return [(x - lo[0], y - lo[1]) for x, y in a]


def rect(x0, y0, x1, y1, z): return [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]


def band(m, part, role, low, high, skip=(), smooth=None):
    """The wall between two outlines, counter-clockwise from above."""
    n = len(low)
    for k in range(n):
        if k not in skip:
            j = (k + 1) % n
            m.add(part, role, [low[k], low[j], high[j], high[k]], smooth=smooth)


def box(m, part, role, x0, y0, x1, y1, z0, z1, skip=(), top=None):
    """Four walls (0 looks to -Y, 1 to +X, 2 to +Y, 3 to -X) and a top; skip names those that nobody sees."""
    band(m, part, role, rect(x0, y0, x1, y1, z0), rect(x0, y0, x1, y1, z1), skip)
    if "top" not in skip:
        m.add(part, top or role, rect(x0, y0, x1, y1, z1))


def merlon(m, part, x, y, z, along, w=1.35, t=0.6, h=MERLON):
    """One of the battlements, with its round head; `along` is the direction of its wall."""
    c, s = along
    at = lambda a, b, up: (x + c * a - s * b, y + s * a + c * b, z + up)
    line = [(-w / 2, 0.0), (w / 2, 0.0), (w * 0.43, h * 0.74), (0.0, h), (-w * 0.43, h * 0.74)]
    m.add(part, "merlon", [at(a, -t / 2, up) for a, up in line])
    m.add(part, "merlon", [at(a, t / 2, up) for a, up in line[::-1]])
    for (a, u), (b, v) in zip(line[1:], line[2:] + line[:1]):
        m.add(part, "merlon side", [at(a, -t / 2, u), at(a, t / 2, u), at(b, t / 2, v), at(b, -t / 2, v)], smooth=None)


def battlements(m, part, a, b, z, n, **more):
    """n of them from a to b, evenly, half a gap at both ends."""
    d = unit((b[0] - a[0], b[1] - a[1], 0))
    for i in range(n):
        t = (i + 0.5) / n
        merlon(m, part, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z, d[:2], **more)


def ring(at, r, z, n=SIDES):
    return [(at[0] + r * math.cos(2 * math.pi * (k + 0.5) / n), at[1] + r * math.sin(2 * math.pi * (k + 0.5) / n), z) for k in range(n)]


def round_tower(m, cx, cy):
    part, r = "round towers", ROUND
    wide = lambda z: r["foot"] + (r["head"] - r["foot"]) * z / r["top"]
    at, tag, t = (cx, cy), ("round", cx, cy), TALL

    def within(radius, x0, y0, x1, y1):
        """The sides with both corners inside an outline: nobody sees them."""
        ins = [x0 <= x <= x1 and y0 <= y <= y1 for x, y, _ in ring(at, radius, 0)]
        return [k for k in range(SIDES) if ins[k] and ins[(k + 1) % SIDES]]
    inside = within(r["head"], -X, -Y, X, Y)
    tall = within(r["head"], t["x"][0], t["y"][0], t["x"][1], t["y"][1])        # the one at the foot of the tall tower
    band(m, part, "shaft", ring(at, wide(0), 0), ring(at, wide(ROOF), ROOF), inside, tag)
    band(m, part, "head", ring(at, wide(ROOF), ROOF), ring(at, r["head"], r["top"]), tall, tag)
    for (a, z0), (b, z1) in zip(r["dome"], r["dome"][1:]):
        skip = tall if z1 < 20.5 else ()
        role = "rim" if z1 - z0 < 0.5 and a == b else "dome"
        if b:
            band(m, part, role, ring(at, a, z0), ring(at, b, z1), skip, (role, cx, cy))
        else:
            low = ring(at, a, z0)
            for k in range(SIDES):
                m.add(part, role, [low[k], low[(k + 1) % SIDES], (*at, z1)], smooth=(role, cx, cy))


def keep(m):
    p, t, q = "keep", TALL, 0.3
    ends = [((-X + IN, -Y), (X - IN, -Y)), ((X, -Y + IN), (X, Y - IN)), ((X - IN, Y), (-X + IN, Y)), ((-X, Y - IN), (-X, -Y + IN))]
    for (a, b), name in zip(ends, ("front", "far", "back", "stair")):
        d = unit((b[0] - a[0], b[1] - a[1], 0))
        c, e = ((v[0] - d[1] * 2 * q, v[1] + d[0] * 2 * q) for v in (a, b))        # the inner side of the parapet
        m.add(p, name, [(*a, 0), (*b, 0), (*b, PARAPET), (*a, PARAPET)])
        m.add(p, "ledge", [(*a, PARAPET), (*b, PARAPET), (*e, PARAPET), (*c, PARAPET)])
        m.add(p, "inside", [(*e, ROOF), (*c, ROOF), (*c, PARAPET), (*e, PARAPET)])
    x, y = X - 2 * q, Y - 2 * q
    for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):                              # the roof in four, each the next one turned over
        m.add(p, "roof", rect(min(0, i * x), min(0, j * y), max(0, i * x), max(0, j * y), ROOF))
    w = ROUND["head"] + 0.1
    battlements(m, "battlements", (-X + w, -Y + q), (BELL["x"] - BELL["half"] - 0.1, -Y + q), PARAPET, 2)
    battlements(m, "battlements", (X - q, t["y"][1] + 0.1), (X - q, Y - w), PARAPET, 5)
    battlements(m, "battlements", (X - w, Y - q), (-X + w, Y - q), PARAPET, 7)
    battlements(m, "battlements", (-X + q, Y - w), (-X + q, -Y + w), PARAPET, 7)


def tall_tower(m):
    p, t = "tall tower", TALL
    (x0, x1), (y0, y1), o = t["x"], t["y"], t["out"]
    e = 0.06                                # before the keep's own front, so that the two are not in one plane
    low, mid, top = (rect(x0 - a, y0 - e - a, x1 + a, y1 + a, z) for a, z in ((0, ROOF), (0, t["band"]), (0, t["top"])))
    m.add(p, "tower", [(x0, y0 - e, CORNICE), (x1, y0 - e, CORNICE), mid[1], mid[0]])
    band(m, p, "tower", low, mid, (0,))
    band(m, p, "tower", mid, top)
    a, b = rect(x0 - o, y0 - e - o, x1 + o, y1 + o, t["top"]), rect(x0 - o, y0 - e - o, x1 + o, y1 + o, t["parapet"])
    w = 0.6
    c, d = (rect(x0 - o + w, y0 - e - o + w, x1 + o - w, y1 + o - w, z) for z in (t["parapet"], t["top"] + 0.1))
    band(m, p, "tower rim", a, b)
    for k in range(4):
        j = (k + 1) % 4
        m.add(p, "ledge", [b[k], b[j], c[j], c[k]])
        m.add(p, "inside", [d[j], d[k], c[k], c[j]])
    m.add(p, "roof", d)
    h, r = w / 2, t["parapet"]
    cx, cy = (x0 - o + h, x1 + o - h), (y0 - e - o + h, y1 + o - h)
    for (i, j), n in ((((cx[0], cy[0]), (cx[1], cy[0])), 5), (((cx[1], cy[0]), (cx[1], cy[1])), 5),
                      (((cx[1], cy[1]), (cx[0], cy[1])), 5), (((cx[0], cy[1]), (cx[0], cy[0])), 5)):
        d_ = unit((j[0] - i[0], j[1] - i[1], 0))
        for k in range(n):                  # one at each corner belongs to the wall that starts there
            if k in (2, 3) and i == (cx[0], cy[0]):
                continue                    # the little arch of the front stands here
            s = k / n
            merlon(m, p, i[0] + (j[0] - i[0]) * s, i[1] + (j[1] - i[1]) * s, r, d_[:2], w=0.85, t=0.55, h=1.5)
    y, g = y0 + 1.9, 0.07                   # the door to the wooden stair
    m.add(p, "door", [(x0 - g, y + 0.75, t["band"]), (x0 - g, y - 0.75, t["band"]), (x0 - g, y - 0.75, t["band"] + 2.9), (x0 - g, y + 0.75, t["band"] + 2.9)])
    # the arched hood over the top balcony
    ax, y = 6.3, y0 - e - o
    arch = [(-1.0, 0.0), (1.0, 0.0), (1.0, 0.9), (0.62, 1.65), (0.0, 1.95), (-0.62, 1.65), (-1.0, 0.9)]
    m.add(p, "hood", [(ax + a, y, r + u) for a, u in arch])
    m.add(p, "hood", [(ax + a, y + 1.0, r + u) for a, u in arch[::-1]])
    for (a, u), (b_, v) in zip(arch[1:], arch[2:] + arch[:1]):
        m.add(p, "hood side", [(ax + a, y, r + u), (ax + a, y + 1.0, r + u), (ax + b_, y + 1.0, r + v), (ax + b_, y, r + v)], smooth=("hood",))


def vault(m):
    p, v = "vaulted room", VAULT
    (x0, x1), (y0, y1), c, n = v["x"], v["y"], (v["x"][0] + v["x"][1]) / 2, 6
    half = (x1 - x0) / 2
    arc = [(c + half * math.cos(math.pi * k / n), v["wall"] + (v["top"] - v["wall"]) * math.sin(math.pi * k / n)) for k in range(n + 1)]
    line = [(x0, ROOF), (x1, ROOF)] + arc
    m.add(p, "vault end", [(x, y0, z) for x, z in line])
    m.add(p, "vault end", [(x, y1, z) for x, z in line[::-1]])
    m.add(p, "vault wall", [(x1, y0, ROOF), (x1, y1, ROOF), (x1, y1, v["wall"]), (x1, y0, v["wall"])])
    m.add(p, "vault wall", [(x0, y1, ROOF), (x0, y0, ROOF), (x0, y0, v["wall"]), (x0, y1, v["wall"])])
    for (a, z), (b, w) in zip(arc, arc[1:]):
        m.add(p, "vault", [(a, y0, z), (a, y1, z), (b, y1, w), (b, y0, w)], smooth=("vault",))


def ramp(m):
    """The walled stair on the roof, up to the room of the tall tower."""
    p, r = "roof stair", RAMP
    (y0, y1), (x0, x1), w = r["y"], r["x"], 0.35
    hi, lo, sink = r["high"], r["low"], 0.9
    for a, b in ((x0, x0 + w), (x1 - w, x1)):
        top = [(a, y0, hi), (b, y0, hi), (b, y0 + 1.2, hi), (b, y1, lo), (a, y1, lo), (a, y0 + 1.2, hi)]
        m.add(p, "ramp wall", [(b, y0, ROOF), (b, y1, ROOF), (b, y1, lo), (b, y0 + 1.2, hi), (b, y0, hi)])
        m.add(p, "ramp wall", [(a, y1, ROOF), (a, y0, ROOF), (a, y0, hi), (a, y0 + 1.2, hi), (a, y1, lo)])
        m.add(p, "ledge", [top[0], top[1], top[2], top[5]])
        m.add(p, "ledge", [top[5], top[2], top[3], top[4]])
        m.add(p, "ramp wall", [(b, y1, ROOF), (a, y1, ROOF), (a, y1, lo), (b, y1, lo)])
    a, b = x0 + w, x1 - w
    m.add(p, "steps", [(a, y0, hi - sink), (b, y0, hi - sink), (b, y0 + 1.2, hi - sink), (a, y0 + 1.2, hi - sink)])
    m.add(p, "steps", [(a, y0 + 1.2, hi - sink), (b, y0 + 1.2, hi - sink), (b, y1, ROOF), (a, y1, ROOF)])


def bell(m):
    """The arched gable over the middle of the front."""
    p, b = "bell gable", BELL
    c, h, n, y0, y1 = b["x"], b["half"], 6, -Y - 0.05, -Y + 0.75
    arc = [(c + h * math.cos(math.pi * k / n), PARAPET - 0.5 + (b["arch"] - PARAPET + 0.5) * math.sin(math.pi * k / n)) for k in range(n + 1)]
    m.add(p, "gable", [(x, y0, z) for x, z in arc])
    m.add(p, "gable", [(x, y1, z) for x, z in arc[::-1]])
    for (a, z), (e, w) in zip(arc, arc[1:]):
        m.add(p, "ledge", [(a, y0, z), (a, y1, z), (e, y1, w), (e, y0, w)])
    g, t, z = b["gable"], b["top"], b["arch"] - 0.25
    top = [(c - g, z), (c + g, z), (c + g, t - 1.3), (c + 0.45, t - 0.95), (c + 0.4, t - 0.25), (c, t), (c - 0.4, t - 0.25), (c - 0.45, t - 0.95), (c - g, t - 1.3)]
    y0, y1 = y0 + 0.1, y1 - 0.1
    m.add(p, "bell", [(x, y0, z) for x, z in top], [(0, 1, 2), (0, 2, 8), (8, 2, 3), (8, 3, 7), (7, 3, 4), (7, 4, 6), (6, 4, 5)])
    back = [(x, y1, z) for x, z in top]
    m.add(p, "bell", back, [(1, 0, 8), (1, 8, 2), (2, 8, 7), (2, 7, 3), (3, 7, 6), (3, 6, 4), (4, 6, 5)])
    for (a, z), (e, w) in zip(top[1:], top[2:] + top[:1]):
        m.add(p, "bell side", [(a, y0, z), (a, y1, z), (e, y1, w), (e, y0, w)])


def balcony(m, wall, at, half, z, out=1.15, high=1.15, ends=(True, True), cloth=(), inner=True):
    """A wooden balcony: its floor, the edge with the heads of its beams, the rail; `at` along the wall, whose outside is at the right
    hand of the way along it (front +X, far +Y, back -X, stair -Y)."""
    (ox, oy), (dx, dy) = wall
    nx, ny = dy, -dx
    w = 0.14
    pt = lambda a, b, h: (ox + dx * a + nx * b, oy + dy * a + ny * b, h)
    a, b = at - half, at + half
    p = "balconies"
    m.add(p, "boards", [pt(a, 0, z), pt(a, out, z), pt(b, out, z), pt(b, 0, z)])
    m.add(p, "beams", [pt(a, out, z - 0.45), pt(b, out, z - 0.45), pt(b, out, z), pt(a, out, z)])
    m.add(p, "rail", [pt(a, out, z), pt(b, out, z), pt(b, out, z + high), pt(a, out, z + high)])
    m.add(p, "rail top", [pt(a, out, z + high), pt(b, out, z + high), pt(b, out - w, z + high), pt(a, out - w, z + high)])
    if inner:                               # where a camera sees over the rail
        m.add(p, "rail", [pt(b, out - w, z), pt(a, out - w, z), pt(a, out - w, z + high), pt(b, out - w, z + high)])
    for e, on, s in ((a, ends[0], 1), (b, ends[1], -1)):
        if not on:
            continue
        side = [pt(e, 0, z - 0.45), pt(e, out, z - 0.45), pt(e, out, z + high), pt(e, 0, z + high)]
        m.add(p, "rail end", side if s > 0 else side[::-1])
        ins = [pt(e + s * w, 0, z), pt(e + s * w, out - w, z), pt(e + s * w, out - w, z + high), pt(e + s * w, 0, z + high)]
        m.add(p, "rail end", ins[::-1] if s > 0 else ins)
        t = [pt(e, 0, z + high), pt(e, out - w, z + high), pt(e + s * w, out - w, z + high), pt(e + s * w, 0, z + high)]
        m.add(p, "rail top", t if s > 0 else t[::-1])
    g = 0.06
    for c, h in cloth:                      # the owner's cloth over the rail
        m.add("cloths", "cloth", [pt(c - h, out + g, z - 0.75), pt(c + h, out + g, z - 0.75), pt(c + h, out + g, z + high - 0.01), pt(c - h, out + g, z + high - 0.01)], two=True)


WALLS = {"front": ((0, -Y), (1, 0)), "far": ((X, 0), (0, 1)), "back": ((0, Y), (-1, 0)), "stair": ((-X, 0), (0, -1))}


def balconies(m):
    w, t = ROUND["foot"] - 0.25, TALL
    balcony(m, WALLS["front"], 0, X - w, FLOOR, ends=(False, False), cloth=[(-3.4, 0.95), (2.2, 0.95), (6.4, 0.8)])
    balcony(m, WALLS["front"], BELL["x"], 2.3, CORNICE, cloth=[(BELL["x"], 0.9)])
    f = ((0, t["y"][0] - 0.06), (1, 0))
    balcony(m, f, 6.3, 1.5, t["band"], cloth=[(6.3, 0.6)])
    balcony(m, ((0, t["y"][0] - 0.06 - t["out"]), (1, 0)), 6.3, 1.2, t["top"] + 0.05, high=0.85)
    for y in (6.2, 0.5):
        balcony(m, WALLS["stair"], -y, 1.6, FLOOR, cloth=[(-y, 0.6)], inner=False)
    for y in (0.5, 6.2):
        balcony(m, WALLS["far"], y, 1.5, FLOOR, inner=False)


def wooden_stair(m):
    """Outside the tall tower, on its side towards -X: a landing at the door, a flight up to the corner, a second one to the top."""
    p, t = "wooden stair", TALL
    x, (y0, y1), z0, z1 = t["x"][0], t["y"], t["band"], t["top"]
    w, e, zm = 1.15, 0.1, (z0 + z1) / 2
    ya, yb, yc = y0 + 1.0, y0 + 2.4, y1 + w
    flat = lambda a, b, z: [(x - w, a, z), (x, a, z), (x, b, z), (x - w, b, z)]
    m.add(p, "boards", flat(ya, yb, z0))
    m.add(p, "flight", [(x - w, yb, z0), (x, yb, z0), (x, y1 - 0.2, zm), (x - w, y1 - 0.2, zm)], two=True)
    m.add(p, "boards", [(x - w, y1 - 0.2, zm), (x, y1 - 0.2, zm), (x, yc, zm), (x - w, yc, zm)])
    line = [(ya, z0), (yb, z0), (y1 - 0.2, zm), (yc, zm)]
    for (a, za), (b, zb) in zip(line, line[1:]):
        m.add(p, "rail", [(x - w, b, zb - 0.3), (x - w, a, za - 0.3), (x - w, a, za + 1.1), (x - w, b, zb + 1.1)], two=True)
    m.add(p, "rail", [(x - w, ya, z0 - 0.3), (x, ya, z0 - 0.3), (x, ya, z0 + 1.1), (x - w, ya, z0 + 1.1)], two=True)
    m.add(p, "boards", [(x, y1, zm), (x + 0.1, y1, zm), (x + 0.1, yc, zm), (x, yc, zm)])
    xb = t["x"][1] - 1.6                    # the second flight, on the side to +Y
    m.add(p, "flight", [(x + e, y1, zm), (xb, y1, z1), (xb, yc, z1), (x + e, yc, zm)], two=True)
    m.add(p, "boards", [(xb, y1, z1), (xb + 1.3, y1, z1), (xb + 1.3, yc, z1), (xb, yc, z1)], two=True)
    line = [(x - w, zm), (x + e, zm), (xb, z1), (xb + 1.3, z1)]
    for (a, za), (b, zb) in zip(line, line[1:]):
        m.add(p, "rail", [(b, yc, zb - 0.3), (a, yc, za - 0.3), (a, yc, za + 1.1), (b, yc, zb + 1.1)], two=True)
    m.add(p, "rail", [(xb + 1.3, y1, z1 - 0.3), (xb + 1.3, yc, z1 - 0.3), (xb + 1.3, yc, z1 + 1.1), (xb + 1.3, y1, z1 + 1.1)], two=True)


def stone_stair(m):
    """From the ground to the first floor, out to -X: steps between two walls that come down in three blocks, and a gate over them."""
    p, s = "stone stair", STAIR
    (y0, y1), w, n = s["y"], s["wall"], s["steps"]
    xa, xb = -X - s["land"], -X - s["far"]
    a, b, tread, rise = y0 + w, y1 - w, (xa - xb) / n, FLOOR / (n + 1)
    m.add(p, "steps", [(xa, a, FLOOR), (-X, a, FLOOR), (-X, b, FLOOR), (xa, b, FLOOR)])
    for k in range(n):
        x, z = xa - k * tread, FLOOR - (k + 1) * rise
        m.add(p, "risers", [(x, b, z), (x, a, z), (x, a, z + rise), (x, b, z + rise)])
        m.add(p, "steps", [(x - tread, a, z), (x, a, z), (x, b, z), (x - tread, b, z)])
    m.add(p, "risers", [(xb, b, 0), (xb, a, 0), (xb, a, rise), (xb, b, rise)])
    run = xa - xb                           # the walls: their height over each third of the way
    cuts = [-X, xa - run * 0.16, xa - run * 0.46, xa - run * 0.75, xb - 0.25]
    tops = [FLOOR + 1.2, FLOOR * 0.84 + 0.9, FLOOR * 0.54 + 0.9, FLOOR * 0.25 + 0.95]
    line = [(cuts[0], 0.0), (cuts[0], tops[0])]
    for i in range(4):
        line += [(cuts[i + 1], tops[i])] + ([(cuts[i + 1], tops[i + 1])] if i < 3 else [])
    line.append((cuts[4], 0.0))
    for u, v in ((y0, a), (b, y1)):
        quads = [[(cuts[i + 1], tops[i]), (cuts[i], tops[i]), (cuts[i], 0.0), (cuts[i + 1], 0.0)] for i in range(4)]
        for q in quads:
            m.add(p, "stair wall", [(x, u, z) for x, z in (q[3], q[2], q[1], q[0])])
            m.add(p, "stair wall", [(x, v, z) for x, z in (q[2], q[3], q[0], q[1])])
        for i in range(4):
            m.add(p, "coping", [(cuts[i + 1], u, tops[i]), (cuts[i], u, tops[i]), (cuts[i], v, tops[i]), (cuts[i + 1], v, tops[i])])
            z = tops[i + 1] if i < 3 else 0.0
            m.add(p, "stair wall", [(cuts[i + 1], v, z), (cuts[i + 1], u, z), (cuts[i + 1], u, tops[i]), (cuts[i + 1], v, tops[i])])
    gate(m, xa - run * 0.46, y0 - 0.07, a + 0.07, b - 0.07, y1 + 0.07, tops[2] - 0.05)


def gate(m, x, y0, a, b, y1, z):
    """The arch over the steps, on the two walls."""
    p, d, h, top = "stone stair", 0.45, 2.6, 3.9
    c, r, n = (a + b) / 2, (b - a) / 2, 4
    arc = [(c + r * math.cos(math.pi * k / n), z + h + r * 0.75 * math.sin(math.pi * k / n)) for k in range(n + 1)]
    outer = [(y1, z + top - 0.5), ((c + y1) / 2, z + top + 0.45), (c, z + top + 0.75), ((c + y0) / 2, z + top + 0.45), (y0, z + top - 0.5)]
    for sx, turn in ((x - d, False), (x + d, True)):
        def face(pts):
            pts = [(sx, y, u) for y, u in pts]
            m.add(p, "gate", pts[::-1] if turn else pts)
        face([(y1, z), (b, z), (b, z + h), (y1, outer[0][1])][::1])
        face([(a, z), (y0, z), (y0, outer[-1][1]), (a, z + h)])
        for k in range(n):
            face([outer[k], arc[k], arc[k + 1], outer[k + 1]])
    for (u, v), (q, w) in zip(outer, outer[1:]):
        m.add(p, "coping", [(x - d, q, w), (x - d, u, v), (x + d, u, v), (x + d, q, w)][::-1], smooth=("gate",))
    for (u, v), (q, w) in zip([(b, z)] + arc, arc + [(a, z)]):
        m.add(p, "gate", [(x - d, q, w), (x - d, u, v), (x + d, u, v), (x + d, q, w)])
    m.add(p, "gate", [(x - d, y0, z), (x + d, y0, z), (x + d, y0, outer[-1][1]), (x - d, y0, outer[-1][1])])
    m.add(p, "gate", [(x + d, y1, z), (x - d, y1, z), (x - d, y1, outer[0][1]), (x + d, y1, outer[0][1])])


def block(m):
    """The low room beside the stair."""
    b = BLOCK
    box(m, "stair room", "block", -X - b["x"], b["y"][0], -X, b["y"][1], 0, b["top"], skip=(0, 1), top="roof")


def pole(m):
    """On the tall tower."""
    (x, y), z = POLE["at"], TALL["top"]
    for (r, a), (q, b) in (((0.11, z), (0.07, POLE["top"])),):
        c = lambda r, h: [(x + i * r, y + j * r, h) for i, j in ((1, 0), (0, 1), (-1, 0), (0, -1))]
        band(m, "flag pole", "iron", c(r, a), c(q, b))
    for k in range(4):
        t = c(0.07, POLE["top"])
        m.add("flag pole", "iron", [t[k], t[(k + 1) % 4], (x, y, POLE["top"] + 0.35)])


SHIFT = (-(-X - STAIR["far"] - 0.25) - (X + ROUND["foot"])) / 2      # the whole in the middle of its ground


def castle():
    m = Model()
    keep(m)
    for cx, cy in CORNERS:
        round_tower(m, cx, cy)
    for part in (tall_tower, vault, ramp, bell, balconies, wooden_stair, stone_stair, block, pole):
        part(m)
    return m.finished(SHIFT)


def arch(w, h, n=6):
    r = w / 2
    return [(-r, 0), (r, 0)] + [(r * math.cos(math.pi * k / n), h - r + r * math.sin(math.pi * k / n)) for k in range(n + 1)]


def slits():
    """The narrow windows of the round towers: (tower, side, sill, width, height)."""
    out = []
    for t, (cx, cy) in enumerate(CORNERS):
        for away in (0, 4, -3):
            a = math.atan2(cy, cx) + away * 2 * math.pi / SIDES
            k = round(a / (2 * math.pi) * SIDES - 1) % SIDES
            out.append((t, k, 15.6, 0.55, 1.9))
            if away == 0:
                out.append((t, k, 8.4, 0.55, 1.8))
    return out


def marks():
    """The doors and windows as outlines just before their walls: for pictures of the unpainted model."""
    out = []
    lay = lambda o, u, up, n, w, h, g=0.05: [tuple((o[i] + (SHIFT if i == 0 else 0) + u[i] * a + up[i] * b + n[i] * g) * S for i in range(3)) for a, b in arch(w, h)]
    for t, k, z, w, h in slits():
        (cx, cy), r = CORNERS[t], ROUND
        wide = lambda z: (r["foot"] + (r["head"] - r["foot"]) * z / r["top"]) * math.cos(math.pi / SIDES)
        a = 2 * math.pi * (k + 1) / SIDES
        n = (math.cos(a), math.sin(a), 0)
        lean = (wide(z + h) - wide(z)) / h
        out.append(("window", lay((cx + n[0] * wide(z), cy + n[1] * wide(z), z), (-n[1], n[0], 0), (n[0] * lean, n[1] * lean, 1), n, w, h)))
    front = ((1, 0, 0), (0, 0, 1), (0, -1, 0))
    out.append(("window", lay((BELL["x"], -Y + 0.05, BELL["arch"] - 0.2), *front, 1.5, 1.5)))
    out.append(("window", lay((6.3, TALL["y"][0] - 0.06 - TALL["out"], TALL["parapet"]), *front, 1.25, 1.5)))
    out.append(("door", lay(((VAULT["x"][0] + VAULT["x"][1]) / 2, VAULT["y"][0], ROOF), *front, 1.3, 2.6)))
    out.append(("door", lay((-X - BLOCK["x"], (BLOCK["y"][0] + BLOCK["y"][1]) / 2, 0), (0, -1, 0), (0, 0, 1), (-1, 0, 0), 1.2, 2.8)))
    out.append(("door", lay((TALL["x"][0], TALL["y"][0] + 1.9, TALL["band"]), (0, -1, 0), (0, 0, 1), (-1, 0, 0), 1.2, 2.5)))
    for wall, at, z, w, h, kind in OPENINGS:
        (ox, oy), (dx, dy) = WALLS[wall]
        at = at if wall in ("front", "far") else -at
        g = 0.05 if wall != "front" or z < CORNICE or at < TALL["x"][0] else 0.11
        nx, ny = dy, -dx
        out.append((kind, [((ox + dx * (at + a) + nx * g + SHIFT) * S, (oy + dy * (at + a) + ny * g) * S, (z + u) * S) for a, u in arch(w, h)]))
    return out


if __name__ == "__main__":
    whole = castle()
    for name in whole.parts():
        print(f"{name:14} {whole.count(name)}")
    print("total", whole.count(), "of", LIMIT)
    for i in range(3):
        v = [p[i] for f in whole.faces for p in f[2]]
        print("XYZ"[i], round(min(v), 2), round(max(v), 2), *([f"half {HALF[i]:.2f}"] if i < 2 else []))
