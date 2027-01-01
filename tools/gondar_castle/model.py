# SPDX-License-Identifier: GPL-3.0-or-later
"""Fasilides' Castle (Fasil Ghebbi, Gondar) as plain data: faces with a part, a material role and their place on it. No Blender here.

Only the main structure: the keep with its four round towers, the tall square tower, what stands on the roof, the balconies and the
outside stair. The ruins, the long wall, the annexe with its turret and the stables are left out.

Everything below is written in metres of the real castle, measured on the elevations and plans with a 5 m grid that the Zamani
Project (University of Cape Town) publishes; `S` takes them to the units of the stock models (a soldier is 3.7 high, 1 is 0.615 of
the game's units). No geometry of their survey is used. The keep is 21.6 m deep: 20.4 here, so that the stair has its room.

-Y is the front with the long balcony, -X the side with the stair, +X and +Y the two that the game's first view does not see; up is
+Z. The whole stands in 14 x 11 of the game's units: HALF. Faces that no camera of the game's ever shows are left out where they are made."""
import math

UPM = 0.615157485
HALF = (7 / UPM, 5.5 / UPM)                 # 11.38 x 8.94
LIMIT = 2000
S = 0.696                                   # 0.8 of the first one, 0.87

SIDES = 14                                  # of a round tower
X, Y = 10.2, 10.05                          # half the keep; the round towers stand on its corners
IN = 1.9                                    # a wall ends this far from the corner, inside the round tower
FLOOR, CORNICE, PARAPET, MERLON, ROOF = 9.1, 14.7, 15.5, 1.4, 14.3          # the real one has its first floor at 7.3: here the ground floor is for soldiers
THICK = 0.6                                 # of a parapet
ROUND = dict(foot=2.65, head=2.33, top=19.0, dome=[(2.52, 19.0), (2.26, 20.55), (1.38, 21.5), (0.0, 21.88)])      # its stone rim is painted
TALL = dict(x=(3.0, X + 0.06), y=(-Y, -4.0), band=20.2, top=25.8, parapet=26.7, out=0.22)
WALK = dict(y=-2.85, z=20.05, high=21.25, wing=9.46)           # the gallery behind the tall tower, between its wing wall and the roof stair
RAMP = dict(x=(2.36, 4.05), y=(-4.86, 6.3), flat=-1.5, low=16.5, wall=0.35)
VAULT = dict(x=(-5.7, -2.5), y=(2.6, Y + 0.05), wall=19.0, top=20.8, eave=0.14)
BELL = dict(x=-0.9, half=3.45, arch=16.9, gable=1.45, top=18.15, hole=(0.62, 16.75))
HOOD = dict(x=6.4, half=1.0, hole=(0.55, 27.1), top=28.65)
GAP = (6.25, 7.3)                           # where the wooden stair comes out on the tall tower
WOOD = dict(wide=1.15, door=(-8.7, -7.45), turn=-4.85, land=(6.0, 7.78), z=(20.3, 22.85, 25.75))
STAIR = dict(y=(-7.75, -3.55), wall=0.75, land=1.1, far=9.38, steps=11, gate=0.52)
BLOCK = dict(y=(-3.55, -0.5), x=5.3, top=7.0)
ENTRY = (2.5, 4.3)                          # the piece of wall with the door at the head of the stone stair
POLE = dict(at=(8.6, -5.2), top=33.7, flag=(2.0, 1.5))

# What the texture draws on the walls: (wall, middle along it, sill, width, height, kind). `along` is +X on the front and the back, +Y on the
# two sides.
# The far side shows the picture of the stair's, turned over: no view has both.
LOW, HIGH, SILL = (2.3, 5.7), (1.65, 3.5), FLOOR + 0.2            # the doors of the two floors: of the ground floor a soldier (5.3) goes through
SIDE_LOW, SIDE_HIGH = (2.1, 5.0), (1.6, 3.4)
OPENINGS = [
    ("front", -6.4, 0.0, *LOW, "door"), ("front", -0.3, 0.0, *LOW, "door"),
    ("front", -6.4, SILL, *HIGH, "door"), ("front", -0.3, SILL, *HIGH, "door"), ("front", 4.7, SILL, *HIGH, "door"),
    ("front", 6.4, 15.3, 1.1, 2.1, "window"), ("front", 6.4, 20.5, 1.2, 2.5, "door"),
    ("stair", 5.3, SILL, *SIDE_HIGH, "door"), ("stair", -0.2, SILL, *SIDE_HIGH, "door"), ("stair", 5.3, 6.4, 0.8, 1.5, "window"), ("stair", 1.3, 0.0, *SIDE_LOW, "door"),
    ("far", 5.3, SILL, *SIDE_HIGH, "door"), ("far", -0.2, SILL, *SIDE_HIGH, "door"), ("far", 5.3, 6.4, 0.8, 1.5, "window"), ("far", 1.3, 0.0, *SIDE_LOW, "door"),
    ("back", 6.4, 0.0, *LOW, "door"), ("back", 0.3, 0.0, *LOW, "door"),
    ("back", 6.4, SILL, *HIGH, "door"), ("back", 0.3, SILL, *HIGH, "door"), ("back", -6.35, SILL, *HIGH, "door"),
    ("back", -4.1, 12.95, 0.5, 0.85, "window"),
]

DRAINS = (3.3, -4.95)                       # along the back: the two channels that take the rain of the roof down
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


def merlon(m, part, x, y, z, along, w=0.9, t=THICK, h=MERLON):
    """One of the battlements, with its round head; `along` is the direction of its wall."""
    c, s = along
    at = lambda a, b, up: (x + c * a - s * b, y + s * a + c * b, z + up)
    line = [(-w / 2, 0.0), (w / 2, 0.0), (w * 0.44, h * 0.76), (0.0, h), (-w * 0.44, h * 0.76)]
    m.add(part, "merlon", [at(a, -t / 2, up) for a, up in line])
    m.add(part, "merlon", [at(a, t / 2, up) for a, up in line[::-1]])
    for (a, u), (b, v) in zip(line[1:], line[2:] + line[:1]):
        m.add(part, "merlon side", [at(a, -t / 2, u), at(a, t / 2, u), at(b, t / 2, v), at(b, -t / 2, v)], smooth=None)


def slim(m, part, x, y, z, w=0.62, t=0.52, h=1.6):
    """One of the tall tower's, slender and drawn in towards its head on all four sides."""
    low, high = (rect(x - w / 2 * k, y - t / 2 * k, x + w / 2 * k, y + t / 2 * k, z + u) for k, u in ((1, 0), (0.72, h * 0.8)))
    band(m, part, "slim", low, high)
    for k in range(4):
        m.add(part, "slim head", [high[k], high[(k + 1) % 4], (x, y, z + h)])


def patch(m, part, role, o, u, w, h, n, out=0.07):
    """A door or window with the stone round it, just before a wall: o the middle of its foot, u the way along, n the way out."""
    at = lambda a, b: tuple(o[i] + u[i] * a + n[i] * out + (b if i == 2 else 0) for i in range(3))
    m.add(part, role, [at(-w / 2, 0), at(w / 2, 0), at(w / 2, h), at(-w / 2, h)])


def pierced(m, part, role, at, half, foot, spring, r, outer, d, sides=(True, True)):
    """A wall with a round-headed way through it. at(u, z, d): u along the wall, d 0 or `d` through it; outer: its outline from the
    spring at the right over the top to the left, as many points as the arch has."""
    n = len(outer) - 1
    arc = [(r * math.cos(math.pi * k / n), spring + r * math.sin(math.pi * k / n)) for k in range(n + 1)]
    for e, turn in ((0, False), (d, True)):
        def face(pts):
            pts = [at(u, z, e) for u, z in pts]
            m.add(part, role, pts[::-1] if turn else pts)
        face([(r, foot), (half, foot), outer[0], arc[0]])
        face([(-half, foot), (-r, foot), arc[-1], outer[-1]])
        for k in range(n):
            face([arc[k], outer[k], outer[k + 1], arc[k + 1]])
    for i, ((u, v), (q, w)) in enumerate(zip([(r, foot)] + arc, arc + [(-r, foot)])):
        if 0 < i <= n and abs((i - 0.5) / n - 0.5) < 1 / 6:        # its top looks down too steeply for any camera
            continue
        m.add(part, "reveal", [at(u, v, 0), at(q, w, 0), at(q, w, d), at(u, v, d)])
    return arc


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

    def within(z, radius, x0, y0, x1, y1):
        """The sides with both corners inside an outline: nobody sees them."""
        ins = [x0 <= x <= x1 and y0 <= y <= y1 for x, y, _ in ring(at, radius, z)]
        return [k for k in range(SIDES) if ins[k] and ins[(k + 1) % SIDES]]
    tower = (t["x"][0], t["y"][0], t["x"][1], t["y"][1])
    inside, tall = within(0, r["head"], -X, -Y, X, Y), within(0, r["head"], *tower)         # tall: of the one at the foot of the tall tower
    foot, roof, top = ring(at, wide(0), 0), ring(at, wide(ROOF), ROOF), ring(at, r["head"], r["top"])
    both = [k for k in range(SIDES) if k not in inside and k not in tall]                   # in one piece from the ground to the dome
    band(m, part, "shaft", foot, top, [k for k in range(SIDES) if k not in both], tag)
    band(m, part, "shaft", foot, roof, [k for k in range(SIDES) if k in inside or k in both], tag)
    door = [round(math.atan2(-cy, -cx) / (2 * math.pi) * SIDES - 1) % SIDES] if cx < 0 else []          # on to the roof, at the stair's side
    band(m, part, "head", roof, top, tall + both + door, tag)
    band(m, part, "head door", roof, top, [k for k in range(SIDES) if k not in door], tag)
    for (a, z0), (b, z1) in zip(r["dome"], r["dome"][1:]):
        low, high, tag = ring(at, a, z0), ring(at, b, z1), ("dome", cx, cy)
        if a == r["dome"][0][0]:
            skip = [k for k in within(z0, a, *tower) if k in within(z1, b, *tower)]
            band(m, part, "dome", low, high, skip, tag)
            continue
        n = SIDES // 2                                             # from here up half the sides: each corner over the middle of every second one
        if b:
            high = ring(at, b, z1, n)
            tris = [t for k in range(n) for t in ((low[2 * k], low[2 * k + 1], high[k]), (low[2 * k + 1], low[(2 * k + 2) % SIDES], high[(k + 1) % n]), (low[2 * k + 1], high[(k + 1) % n], high[k]))]
        else:
            low = ring(at, a, z0, n)
            tris = [(low[k], low[(k + 1) % n], (*at, z1)) for k in range(n)]
        for t in tris:
            if not all(tower[0] <= x <= tower[2] and tower[1] <= y <= tower[3] for x, y, _ in t):
                m.add(part, "dome", t, smooth=tag)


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
    w, v = ROUND["head"] + 0.1, VAULT
    battlements(m, "battlements", (-X + w, -Y + q), (BELL["x"] - BELL["half"] - 0.05, -Y + q), PARAPET, 3)
    battlements(m, "battlements", (X - q, WALK["y"]), (X - q, Y - w), PARAPET, 6)
    battlements(m, "battlements", (X - w, Y - q), (v["x"][1], Y - q), PARAPET, 7)
    battlements(m, "battlements", (v["x"][0], Y - q), (-X + w, Y - q), PARAPET, 1)
    battlements(m, "battlements", (-X + q, Y - w), (-X + q, -Y + w), PARAPET, 9)
    side = ((0, -1, 0), (-1, 0, 0))
    patch(m, p, "entry", (-X, -5.65, FLOOR), side[0], *ENTRY, side[1])
    patch(m, p, "window", (X, -6.1, 10.2), (0, 1, 0), 1.15, 2.35, (1, 0, 0))


def tall_tower(m):
    p, t, g = "tall tower", TALL, WALK
    (x0, x1), (y0, y1), o = t["x"], t["y"], t["out"]
    e = 0.06                                # before the keep's own front, so that the two are not in one plane
    low, mid, top = (rect(x0, y0 - e, x1, y1, z) for z in (CORNICE, t["band"], t["top"]))
    m.add(p, "tower", [low[0], low[1], top[1], top[0]])
    m.add(p, "tower", [low[1], low[2], top[2], top[1]])
    m.add(p, "tower foot", [(x1, y1, ROOF), (x0, y1, ROOF), mid[3], mid[2]])
    m.add(p, "tower", [mid[2], mid[3], top[3], top[2]])
    m.add(p, "tower", [(x0, y1, ROOF), (x0, y0 - e, ROOF), top[0], top[3]])
    # the parapet, open behind the arch of the front and at the head of the wooden stair
    a, b = rect(x0 - o, y0 - e - o, x1 + o, y1 + o, t["top"]), rect(x0 - o, y0 - e - o, x1 + o, y1 + o, t["parapet"])
    w, h = THICK, HOOD
    c, d = (rect(x0 - o + w, y0 - e - o + w, x1 + o - w, y1 + o - w, z) for z in (t["parapet"], t["top"] + 0.1))
    gaps = {0: (h["x"] - h["half"], h["x"] + h["half"]), 2: (GAP[1], GAP[0])}
    for k in range(4):
        j = (k + 1) % 4
        runs = [(None, None)] if k not in gaps else [(None, gaps[k][0]), (gaps[k][1], None)]
        for u, v in runs:
            at = lambda q, u_: q if u_ is None else (u_, q[1], q[2])
            m.add(p, "tower rim", [at(a[k], u), at(a[j], v), at(b[j], v), at(b[k], u)])
            m.add(p, "ledge", [at(b[k], u), at(b[j], v), at(c[j], v), at(c[k], u)])
            m.add(p, "inside", [at(d[j], v), at(d[k], u), at(c[k], u), at(c[j], v)])
    for x, s in ((GAP[0], 1), (GAP[1], -1)):
        q = [(x, c[2][1], d[0][2]), (x, b[2][1], d[0][2]), (x, b[2][1], t["parapet"]), (x, c[2][1], t["parapet"])]
        m.add(p, "reveal", q if s > 0 else q[::-1])
    m.add(p, "roof", d)
    for (u, v), y, y_ in ((GAP, c[2][1], b[2][1]), ((h["x"] - h["hole"][0], h["x"] + h["hole"][0]), b[0][1], c[0][1])):
        m.add(p, "boards", rect(u, y, v, y_, d[0][2]))
    q, r = w / 2, t["parapet"]
    cx, cy = (x0 - o + q, x1 + o - q), (y0 - e - o + q, y1 + o - q)
    for k in range(5):
        u = k / 5
        slim(m, p, cx[1], cy[0] + (cy[1] - cy[0]) * u, r)
        slim(m, p, cx[0], cy[1] + (cy[0] - cy[1]) * u, r)
        slim(m, p, cx[1] + (cx[0] - cx[1]) * (0, 0.17, 0.34, 0.615, 0.81)[k], cy[1], r)
        if k in (0, 1, 4):
            slim(m, p, cx[0] + (cx[1] - cx[0]) * (0, 0.22, 0, 0, 0.8)[k], cy[0], r)
    west, back, far = ((0, -1, 0), (-1, 0, 0)), ((-1, 0, 0), (0, 1, 0)), ((0, 1, 0), (1, 0, 0))
    patch(m, p, "door", (x0, -8.1, WOOD["z"][0] - 0.05), west[0], 1.5, 2.9, west[1])
    patch(m, p, "door", (x1, -7.1, t["band"] + 0.1), far[0], 1.5, 2.9, far[1])
    patch(m, p, "window", (x1, -6.6, 15.1), far[0], 1.15, 2.35, far[1])
    patch(m, p, "door", (8.1, y1, ROOF), back[0], 1.5, 2.9, back[1], 0.07)
    # the arch over the top balcony
    n, (hole, spring), y = 4, h["hole"], y0 - e - o
    rise = h["top"] - spring
    outer = [(h["half"] * math.cos(math.pi * k / n), spring + rise * math.sin(math.pi * k / n)) for k in range(n + 1)]
    pierced(m, p, "hood", lambda u, z, q_: (h["x"] + u, y + q_, z), h["half"], d[0][2], spring, hole, outer, w)
    line = [(h["half"], r)] + outer + [(-h["half"], r)]
    for (u, v), (q_, z) in zip(line, line[1:]):
        m.add(p, "hood side", [(h["x"] + u, y, v), (h["x"] + u, y + w, v), (h["x"] + q_, y + w, z), (h["x"] + q_, y, z)], smooth=("hood",) if abs(u - q_) > 0.01 else None)


def gallery(m):
    """Behind the tall tower: its wing wall, the wooden gallery from there to the roof stair, the plaster at the foot of the walls."""
    p, t, g, r = "gallery", TALL, WALK, RAMP
    x0, x1, y0, y1 = g["wing"], t["x"][1], t["y"][1], g["y"]
    m.add(p, "wing", [(x1, y0, CORNICE), (x1, y1, CORNICE), (x1, y1, g["high"]), (x1, y0, g["high"])])
    m.add(p, "wing", [(x1, y1, CORNICE), (x0, y1, CORNICE), (x0, y1, g["high"]), (x1, y1, g["high"])])
    m.add(p, "wing", [(x0, y1, ROOF), (x0, y0, ROOF), (x0, y0, g["high"]), (x0, y1, g["high"])])
    m.add(p, "ledge", rect(x0, y0, x1, y1, g["high"]))
    a = r["x"][1] - r["wall"]
    m.add(p, "boards", rect(a, y0, x0, y1, g["z"]))
    m.add(p, "rail", [(x0, y1, g["z"] - 0.45), (r["x"][1], y1, g["z"] - 0.45), (r["x"][1], y1, g["z"] + 1.15), (x0, y1, g["z"] + 1.15)], two=True)
    z0, z1, e = ROOF, ROOF + 0.9, 0.04
    (x0_, x1_), (ya, yb) = r["x"], r["y"]
    m.add(p, "skirting", [(x0, y0 + e, z0), (x1_, y0 + e, z0), (x1_, y0 + e, z1), (x0, y0 + e, z1)])
    m.add(p, "skirting", [(x1_ + e, y0, z0), (x1_ + e, yb - 0.1, z0), (x1_ + e, yb - 0.1, z1), (x1_ + e, y0, z1)])
    m.add(p, "skirting", [(x0_ - e, yb - 0.1, z0), (x0_ - e, ya, z0), (x0_ - e, ya, z1), (x0_ - e, yb - 0.1, z1)])


def vault(m):
    """The vaulted room: its end is one with the back wall and breaks the battlements, of stone like it, with plaster under the arch; and
    the low wall with a round head from it to the parapet."""
    p, v = "vaulted room", VAULT
    (x0, x1), (y0, y1), c, n = v["x"], v["y"], (v["x"][0] + v["x"][1]) / 2, 6
    half, rise, eave = (x1 - x0) / 2, v["top"] - v["wall"], v["eave"]
    roof, foot = [(c + (half + eave) * math.cos(math.pi * k / n), v["wall"] + rise * math.sin(math.pi * k / n)) for k in range(n + 1)], CORNICE + 0.2
    m.add(p, "vault end", [(x0, y0, ROOF), (x1, y0, ROOF), (x1, y0, v["wall"]), (x0, y0, v["wall"])])
    m.add(p, "vault arch", [(x, y0, z) for x, z in roof])
    m.add(p, "vault back", [(x1, y1, foot), (x0, y1, foot), (x0, y1, v["wall"]), (x1, y1, v["wall"])])
    m.add(p, "vault arch", [(x, y1, z) for x, z in roof[::-1]])
    for x, s in ((x1, 1), (x0, -1)):
        q = [(x, y0, ROOF), (x, Y - 0.2, ROOF), (x, y1, foot), (x, y1, v["wall"]), (x, y0, v["wall"])]
        m.add(p, "vault wall", q if s > 0 else q[::-1])
    for (a, z), (b, w) in zip(roof, roof[1:]):
        m.add(p, "vault", [(a, y0, z), (a, y1, z), (b, y1, w), (b, y0, w)], smooth=("vault",))
    patch(m, p, "door", (x1, 5.0, ROOF), (0, 1, 0), 1.5, 2.9, (1, 0, 0))
    patch(m, p, "door", (x0, 6.2, ROOF), (0, -1, 0), 1.5, 2.9, (-1, 0, 0))
    patch(m, p, "window", (c, y1, 15.0), (-1, 0, 0), 1.15, 2.35, (0, 1, 0))
    x, a, b, z = -X + THICK, y0 + 0.6, y0 + 1.3, PARAPET - 0.1
    line = [(a, z), ((a + b) / 2, z + 0.3), (b, z)]
    m.add(p, "low wall", [(x, a, ROOF), (x0, a, ROOF), (x0, a, z), (x, a, z)])
    m.add(p, "low wall", [(x0, b, ROOF), (x, b, ROOF), (x, b, z), (x0, b, z)])
    for (u, h), (q, k) in zip(line, line[1:]):
        m.add(p, "coping", [(x, u, h), (x0, u, h), (x0, q, k), (x, q, k)], smooth=("low wall",))


def ramp(m):
    """The walled stair on the roof, up to the gallery; its wall towards -X goes on beside the tall tower and carries the wooden stair."""
    p, r, g = "roof stair", RAMP, WALK
    (x0, x1), (ya, yb), w, yf, lo = r["x"], r["y"], r["wall"], r["flat"], r["low"]
    hi, fl, yt, y1 = g["high"], g["z"], g["y"], TALL["y"][1]
    a, b = x0 + w, x1 - w
    m.add(p, "ramp wall", [(x0, yb, ROOF), (x0, ya, ROOF), (x0, ya, hi), (x0, yf, hi), (x0, yb, lo)])
    m.add(p, "ramp wall", [(a, y1, fl), (a, yf, fl), (a, yb, ROOF), (a, yb, lo), (a, yf, hi), (a, y1, hi)], [(0, 2, 3), (0, 3, 4), (0, 4, 5)])     # the rest lies under the stair
    m.add(p, "ramp wall", [(x1, y1, ROOF), (x1, yb, ROOF), (x1, yb, lo), (x1, yf, hi), (x1, yt, hi), (x1, yt, fl), (x1, y1, fl)], [(0, 1, 2), (0, 2, 5), (0, 5, 6), (5, 2, 3), (5, 3, 4)])
    m.add(p, "ramp wall", [(b, yb, ROOF), (b, yf, fl), (b, yt, fl), (b, yt, hi), (b, yf, hi), (b, yb, lo)], [(0, 1, 5), (1, 4, 5), (1, 2, 3), (1, 3, 4)])
    for u, v, s in ((x0, a, y1 + 0.2), (b, x1, yt)):
        m.add(p, "ledge", [(u, s, hi), (v, s, hi), (v, yf, hi), (u, yf, hi)])
        m.add(p, "ledge", [(u, yf, hi), (v, yf, hi), (v, yb, lo), (u, yb, lo)])
        m.add(p, "ramp wall", [(v, yb, ROOF), (u, yb, ROOF), (u, yb, lo), (v, yb, lo)])
    m.add(p, "ramp wall", [(TALL["x"][0], y1 + 0.01, fl), (a, y1 + 0.01, fl), (a, y1 + 0.01, hi), (TALL["x"][0], y1 + 0.01, hi)])
    m.add(p, "ramp wall", [(b, yt, fl), (x1, yt, fl), (x1, yt, hi), (b, yt, hi)])
    m.add(p, "roof", rect(a, y1, b, yf, fl))
    for k in range(3):
        (u, i), (v, j) = ((yb + (yf - yb) * q / 3, ROOF + (fl - ROOF) * q / 3) for q in (k, k + 1))
        m.add(p, "stairs", [(a, v, j), (b, v, j), (b, u, i), (a, u, i)])
    t, yp, z = TALL["x"][0], y1 + 0.2, WOOD["z"][1] - 0.02         # the pier under the landing at the corner
    m.add(p, "ramp wall", [(x0, ya, ROOF), (t, ya, ROOF), (t, ya, hi), (x0, ya, hi)])
    m.add(p, "pier", [(x0, ya, hi), (t, ya, hi), (t, ya, z), (x0, ya, z)])
    m.add(p, "pier", [(x0, yp, hi), (x0, ya, hi), (x0, ya, z), (x0, yp, z)])
    m.add(p, "pier", [(t + 0.3, yp, hi), (x0, yp, hi), (x0, yp, z), (t + 0.3, yp, z)])
    m.add(p, "pier", [(t + 0.3, y1, hi), (t + 0.3, yp, hi), (t + 0.3, yp, z), (t + 0.3, y1, z)])


def bell(m):
    """Over the middle of the front: a blind arch, and in it a gate to the balcony with two pinnacles and a little belfry."""
    p, b = "bell gable", BELL
    c, h, g, n, y0, y1, foot = b["x"], b["half"], b["gable"], 8, -Y - 0.05, -Y + 0.7, PARAPET - 0.5
    for s in (-1, 1):
        edge = math.acos(g / h)
        line = [(c + s * h * math.cos(edge * k / 3), foot + (b["arch"] - foot) * math.sin(edge * k / 3)) for k in range(4)]
        whole = [(c + s * g, foot)] + line
        front = whole if s > 0 else whole[::-1]
        m.add(p, "gable", [(x, y0, z) for x, z in front])
        m.add(p, "gable", [(x, y1, z) for x, z in front[::-1]])
        for (a, z), (e, w) in zip(line, line[1:]):
            q = [(a, y0, z), (a, y1, z), (e, y1, w), (e, y0, w)]
            m.add(p, "ledge", q if s > 0 else q[::-1])
    r, spring = b["hole"]
    y0, y1, t = y0 - 0.1, y1 + 0.1, b["top"]
    pierced(m, p, "portal", lambda u, z, d: (c + u, y0 + d, z), g, PARAPET, spring, r, [(g, spring), (g, t), (-g, t), (-g, spring)], y1 - y0)
    for s in (1, -1):
        q = [(c + s * g, y0, PARAPET), (c + s * g, y1, PARAPET), (c + s * g, y1, t), (c + s * g, y0, t)]
        m.add(p, "portal side", q if s > 0 else q[::-1])
        slim(m, p, c + s * (g - 0.24), (y0 + y1) / 2, t, 0.46, 0.5, 1.25)
    m.add(p, "ledge", rect(c - g, y0, c + g, y1, t))
    top = [(-0.56, 0.0), (0.56, 0.0), (0.56, 0.95), (0.36, 1.35), (-0.36, 1.35), (-0.56, 0.95)]
    ya, yb = y0 + 0.2, y1 - 0.2
    m.add(p, "bell", [(c + u, ya, t + z) for u, z in top])
    m.add(p, "bell", [(c + u, yb, t + z) for u, z in top[::-1]])
    for (a, z), (e, w) in zip(top[1:], top[2:] + top[:1]):
        m.add(p, "bell side", [(c + a, ya, t + z), (c + a, yb, t + z), (c + e, yb, t + w), (c + e, ya, t + w)])


def balcony(m, wall, at, half, z, out=1.15, high=1.15, ends=(True, True)):
    """A wooden balcony: its floor and its open rail over the heads of its beams; `at` along the wall, whose outside is at the right
    hand of the way along it (front +X, far +Y, back -X, stair -Y)."""
    (ox, oy), (dx, dy) = wall
    nx, ny = dy, -dx
    pt = lambda a, b, h: (ox + dx * a + nx * b, oy + dy * a + ny * b, h)
    a, b, p, low = at - half, at + half, "balconies", z - 0.45
    m.add(p, "boards", [pt(a, 0, z), pt(a, out, z), pt(b, out, z), pt(b, 0, z)])
    m.add(p, "rail", [pt(a, out, low), pt(b, out, low), pt(b, out, z + high), pt(a, out, z + high)], two=True)
    for e, on in zip((a, b), ends):
        if on:
            m.add(p, "rail", [pt(e, 0, low), pt(e, out, low), pt(e, out, z + high), pt(e, 0, z + high)], two=True)


WALLS = {"front": ((0, -Y), (1, 0)), "far": ((X, 0), (0, 1)), "back": ((0, Y), (-1, 0)), "stair": ((-X, 0), (0, -1))}


def balconies(m):
    w, t = ROUND["foot"] - 0.25, TALL
    for side in ("front", "back"):          # from tower to tower, before the doors of the first floor
        balcony(m, WALLS[side], 0, X - w, FLOOR, ends=(False, False))
    balcony(m, WALLS["front"], BELL["x"], 2.3, CORNICE, out=1.25)
    balcony(m, ((0, t["y"][0] - 0.06), (1, 0)), HOOD["x"], 1.5, t["band"])
    balcony(m, ((0, t["y"][0] - 0.06 - t["out"]), (1, 0)), HOOD["x"], 1.2, t["top"] + 0.05, high=0.95)
    for y, half in ((5.3, 1.6), (-0.2, 1.2)):
        balcony(m, WALLS["stair"], -y, half, FLOOR)
        balcony(m, WALLS["far"], y, half, FLOOR)


def wooden_stair(m):
    """Outside the tall tower: a landing at the door of its side to -X, a flight up to the corner, and from the landing there a steeper one
    along its back to the way out on the top, in the middle of the wall."""
    p, t, s = "wooden stair", TALL, WOOD
    x, y1, w, (z0, zm, z1), (ya, yb), yc, (xa, xb) = t["x"][0], t["y"][1], s["wide"], s["z"], s["door"], s["turn"], s["land"]
    yd, xs = y1 + w, x + 0.2
    m.add(p, "boards", rect(x - w, ya, x, yb, z0))
    m.add(p, "flight", [(x - w, yb, z0), (x, yb, z0), (x, yc, zm), (x - w, yc, zm)], two=True)
    m.add(p, "boards", rect(x - w, yc, x, yd, zm))
    m.add(p, "boards", rect(x, y1, xs, yd, zm))
    m.add(p, "flight", [(xs, yd, zm), (xs, y1, zm), (xa, y1, z1), (xa, yd, z1)][::-1], two=True)
    m.add(p, "boards", rect(xa, y1, xb, yd, z1))

    def rail(role, a, b, za, zb):           # from a to b on the ground, at two heights
        m.add(p, role, [(*a, za - 0.35), (*b, zb - 0.35), (*b, zb + 1.15), (*a, za + 1.15)], two=True)
    o = x - w
    rail("cross", (x, ya), (o, ya), z0, z0)
    rail("cross", (o, yb), (o, ya), z0, z0)
    rail("rail", (o, yc), (o, yb), zm, z0)
    rail("cross", (o, yd), (o, yc), zm, zm)
    rail("cross", (xs, yd), (o, yd), zm, zm)
    rail("rail", (xa, yd), (xs, yd), z1, zm)
    rail("cross", (xb, yd), (xa, yd), z1, z1)
    rail("cross", (xb, y1), (xb, yd), z1, z1)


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
            x0, x1, h = cuts[i + 1], cuts[i], tops[i]            # its head is round
            head = [(u, h), ((u + v) / 2, h + 0.3), (v, h)]
            for (c, e), (d, f) in zip(head, head[1:]):
                m.add(p, "coping", [(x0, c, e), (x1, c, e), (x1, d, f), (x0, d, f)], smooth=("coping", u, i))
            if i == 1:                                             # the gate stands over this end
                continue
            m.add(p, "gate side", [(x0, c, e) for c, e in head])
            z = tops[i + 1] if i < 3 else 0.0
            m.add(p, "stair wall", [(cuts[i + 1], v, z), (cuts[i + 1], u, z), (cuts[i + 1], u, tops[i]), (cuts[i + 1], v, tops[i])])
    gate(m, xa - run * 0.46, y0 - 0.07, a + 0.07, b - 0.07, y1 + 0.07, tops[2] - 0.05)


def gate(m, x, y0, a, b, y1, z):
    """The arch over the steps, on the two walls: a plain wall with a round coping along its top."""
    p, d, top = "stone stair", 0.5, 3.55
    c, r, half = (a + b) / 2, (b - a) / 2, (y1 - y0) / 2
    spring = z + 1.35
    at = lambda u, h, q: (x - d + q, c - u, h)
    h = z + top
    pierced(m, p, "gate", at, half, z, spring, r, [(half, spring), (half, h), (0.0, h), (-half, h), (-half, spring)], 2 * d)
    for y, s in ((y0, 1), (y1, -1)):
        q = [(x - d, y, z), (x + d, y, z), (x + d, y, h), (x - d, y, h)]
        m.add(p, "gate side", q if s > 0 else q[::-1])
    line = [(d, h), (0.0, h + 0.38), (-d, h)]
    for (u, v), (q, w) in zip(line, line[1:]):
        m.add(p, "coping", [(x + u, y0, v), (x + u, y1, v), (x + q, y1, w), (x + q, y0, w)], smooth=("gate",))
    m.add(p, "gate side", [(x + u, y0, v) for u, v in line])
    m.add(p, "gate side", [(x - u, y1, v) for u, v in line])


def block(m):
    """The low room beside the stair."""
    b = BLOCK
    box(m, "stair room", "block", -X - b["x"], b["y"][0], -X, b["y"][1], 0, b["top"], skip=(0, 1), top="roof")


def pole(m):
    """On the tall tower."""
    (x, y), z = POLE["at"], TALL["top"]
    for (r, a), (q, b) in (((0.11, z), (0.07, POLE["top"])),):
        c = lambda r, h: ring((x, y), r, h, 3)
        band(m, "flag pole", "iron", c(r, a), c(q, b))
    for k in range(3):
        t = c(0.07, POLE["top"])
        m.add("flag pole", "iron", [t[k], t[(k + 1) % 3], (x, y, POLE["top"] + 0.35)])


SHIFT = (-(-X - STAIR["far"] - 0.25) - (X + ROUND["foot"])) / 2      # the whole in the middle of its ground


def castle():
    m = Model()
    keep(m)
    for cx, cy in CORNERS:
        round_tower(m, cx, cy)
    for part in (tall_tower, gallery, vault, ramp, bell, balconies, wooden_stair, stone_stair, block, pole):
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
