# SPDX-License-Identifier: GPL-3.0-or-later
"""Street vehicles for the home cities: a horse tram, an electric tram, a brougham and a hansom cab.

    python -I tools/make_hc_vehicles.py --game <game copy> --out <folder> [--art homecity\\western] [--sign "WoL Trams Co."]
        [--townspeople <folder of their textures>]

Their shapes are here; hc_vehicle_paint.py puts their textures together from pieces of the original game's own, read from the
copy, and hc_vehicle_models.py writes the files of the game. --out gets sheets\\ (the PNGs) and art\\. The horses are the game's own
models and the people aboard the figures of make_townspeople.py, hung from the bones `bone_attach_*`; they are not counted. Metres (a man is 3.4 tall),
Z up, the front towards -Y, as the game's stagecoach."""
import argparse
import math
import os
import sys

import numpy as np

WALL = 1.66                                                 # half its width inside
SILL = 2.87                                                 # the electric tram's floor that shows: under its windows' sills
LIMIT = 400                                                 # triangles of a tram: car and wheels


class Vehicle:
    def __init__(self, name, atlas, regions):
        self.name, self.atlas, self.regions = name, atlas, regions
        self.faces, self.bones, self.turns, self.part = [], {"bone_master": (0.0, 0.0, 0.0)}, {}, "body"

    def bone(self, name, at, turn=0):
        """turn: degrees that what hangs from it looks away from the front, counterclockwise seen from above."""
        self.bones[name], self.turns[name] = tuple(float(v) for v in at), float(turn)

    def poly(self, points, uvs, bone="bone_master", both=False):
        """A flat face, counterclockwise from outside. uvs: 0 to 1 over the region, v down: (region, [(u, v)...])."""
        region, uv = uvs
        x, y, w, h = self.regions[region]
        W, H = self.atlas
        t = [((x + .5 + u * (w - 1)) / W, (y + .5 + v * (h - 1)) / H) for u, v in uv]
        p = np.array(points, float)
        n = sum(np.cross(p[i] - p[0], p[i + 1] - p[0]) for i in range(1, len(p) - 1)) if both else np.zeros(3)
        n = n / (np.linalg.norm(n) or 1) * .006              # the two sides a hair apart
        self.faces.append(([tuple(q) for q in p + n], t, bone, self.part))
        if both:
            self.faces.append(([tuple(q) for q in (p - n)[::-1]], t[::-1], bone, self.part))

    def quad(self, region, a, b, c, d, bone="bone_master", both=False, u=(0, 1), v=(0, 1)):
        """a bottom left, b bottom right, c top right, d top left, seen from outside."""
        self.poly((a, b, c, d), (region, [(u[0], v[1]), (u[1], v[1]), (u[1], v[0]), (u[0], v[0])]), bone, both)

    def box(self, region, lo, hi, bone="bone_master", skip="", regions=None):
        """An upright box; skip: the letters of the faces left out (x X y Y z Z: small and capital, the low and the high side)."""
        (x, y, z), (X, Y, Z) = lo, hi
        r = lambda k: (regions or {}).get(k, region)
        F = {"y": ((x, y, z), (X, y, z), (X, y, Z), (x, y, Z)), "Y": ((X, Y, z), (x, Y, z), (x, Y, Z), (X, Y, Z)),
             "X": ((X, y, z), (X, Y, z), (X, Y, Z), (X, y, Z)), "x": ((x, Y, z), (x, y, z), (x, y, Z), (x, Y, Z)),
             "Z": ((x, y, Z), (X, y, Z), (X, Y, Z), (x, Y, Z)), "z": ((x, Y, z), (X, Y, z), (X, y, z), (x, y, z))}
        for k, q in F.items():
            if k not in skip:
                self.quad(r(k), *q, bone=bone)

    def profile(self, region, outline, half, box, bone="bone_master", rim=None, skip=()):
        """A body cut from the side: outline [(y, z)...], counterclockwise seen from +X, x from -half to half. box: (y0, z0, y1, z1)
        that the region covers. rim: the region of each strip between the two sides, by index or one for all; skip: strips left out."""
        y0, z0, y1, z1 = box
        uv = [((y - y0) / (y1 - y0), (z1 - z) / (z1 - z0)) for y, z in outline]
        h = half if callable(half) else (lambda y, z: half)
        R = [(h(y, z), y, z) for y, z in outline]
        L = [(-h(y, z), y, z) for y, z in outline]
        self.poly(R, (region, uv), bone)
        self.poly(L[::-1], (region, uv[::-1]), bone)
        n = len(outline)
        for i in range(n):
            j = (i + 1) % n
            if i in skip:
                continue
            own = isinstance(rim, dict) and i in rim
            r = rim[i] if own else rim["all"] if isinstance(rim, dict) else rim
            first, last = i, i                              # the strips in a row with the same picture share it, one wall
            while own and rim.get(first - 1) == r and first - 1 not in skip:
                first -= 1
            while own and rim.get(last + 1) == r and last + 1 not in skip:
                last += 1
            step = [math.dist(outline[q], outline[(q + 1) % n]) for q in range(first, last + 1)]
            s0, s1 = sum(step[:i - first]) / sum(step), sum(step[:i - first + 1]) / sum(step)
            if outline[(last + 1) % n][1] >= outline[first][1]:         # the outline climbs here: the back, seen from behind
                self.quad(r, R[i], L[i], L[j], R[j], bone=bone, v=(1 - s1, 1 - s0))
            else:                                                       # it goes down: the front
                self.quad(r, L[j], R[j], R[i], L[i], bone=bone, v=(s0, s1))

    def wheel(self, region, rim, at, radius, bone, *, sides=10, width=.12, out=1, card_both=True):
        """A wheel that turns about X: its face cut out by the texture, and its tyre."""
        self.bone(bone, at)
        x, y, z = at
        k = radius
        f = [(x + out * width / 2, y - k * out, z - k), (x + out * width / 2, y + k * out, z - k), (x + out * width / 2, y + k * out, z + k), (x + out * width / 2, y - k * out, z + k)]
        self.quad(region, *f, bone=bone, both=card_both)
        if sides:
            p = [(y + radius * math.cos(2 * math.pi * i / sides), z + radius * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
            for i in range(sides):
                a, b = p[i], p[(i + 1) % sides]
                self.quad(rim, (x + width / 2, *a), (x + width / 2, *b), (x - width / 2, *b), (x - width / 2, *a), bone=bone)

    def mesh(self):
        """positions, uvs, triangles, bone of each triangle, part of each triangle."""
        P, T, tri, bone, part = [], [], [], [], []
        for p, t, b, k in self.faces:
            n = len(P)
            P += p
            T += t
            for a, c, d in ears(p):
                tri.append((n + a, n + c, n + d))
                bone.append(b)
                part.append(k)
        return np.array(P), np.array(T), np.array(tri), bone, part


def ears(points):
    """Triangles of a flat outline, which may be hollow."""
    p = np.array(points, float)
    normal = sum(np.cross(p[i] - p[0], p[(i + 1) % len(p)] - p[0]) for i in range(1, len(p) - 1))
    left, out = list(range(len(p))), []
    while len(left) > 3:
        for k in range(len(left)):
            a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
            n = np.cross(p[b] - p[a], p[c] - p[b])
            if n @ normal <= 1e-9:
                continue
            inside = False
            for q in left:
                if q in (a, b, c):
                    continue
                s = [np.cross(p[j] - p[i], p[q] - p[i]) @ normal for i, j in ((a, b), (b, c), (c, a))]
                inside |= min(s) > 1e-9
            if not inside:
                out.append((a, b, c))
                left.pop(k)
                break
        else:
            raise ValueError("an outline that crosses itself")
    return out + [tuple(left)]


# ---------------------------------------------------------------- the horse tram
def tram_horse():
    R = {"side_low": (0, 0, 256, 72), "side_high": (0, 72, 256, 88), "end": (256, 0, 96, 160), "dash": (352, 0, 128, 64), "floor": (352, 64, 64, 64),
         "deck": (416, 64, 64, 64), "edge": (0, 160, 256, 14), "rail": (0, 174, 256, 58), "rail_end": (256, 160, 96, 58), "stair": (352, 128, 128, 60), "tread": (352, 188, 128, 24),
         "wheel": (256, 218, 38, 38), "truck": (294, 218, 58, 38), "bench": (0, 232, 128, 24),
         "iron": (490, 212, 20, 20)}
    v = Vehicle("tram_horse", (512, 256), R)
    HW, HB, S, F = 1.72, 1.5, 3.15, 1.3                     # half width at the belt and at the floor, half length of the saloon, floor
    v.part = "saloon"
    for s in (1, -1):
        y0, y1 = (-S, S) if s > 0 else (S, -S)
        v.quad("side_low", (s * HB, y0, F - .1), (s * HB, y1, F - .1), (s * HW, y1, 2.75), (s * HW, y0, 2.75))
        v.quad("side_high", (s * HW, y0, 2.75), (s * HW, y1, 2.75), (s * (HW - .04), y1, 5.0), (s * (HW - .04), y0, 5.0))
        x0, x1 = (-1, 1) if s > 0 else (1, -1)              # the two ends: door and windows
        y = -S * s
        v.quad("end", (x0 * HW, y, F), (x1 * HW, y, F), (x1 * HW, y, 5.0), (x0 * HW, y, 5.0))
    v.part = "platforms"
    for s in (1, -1):                                       # s 1: the front (-Y)
        o = [(1.5, S), (1.5, 4.35), (.85, 5.0), (-.85, 5.0), (-1.5, 4.35), (-1.5, S)]
        o = [(x * s, -y * s) for x, y in o]                 # clockwise from above
        top = [(x, y, F) for x, y in o]
        v.poly(top[::-1], ("floor", [(.5 + p[0] / 3, (abs(p[1]) - S) / 1.9) for p in top[::-1]]))
        for i in range(5):
            (ax, ay), (bx, by) = o[i + 1], o[i]             # seen from outside, left to right
            v.quad("edge", (ax, ay, F - .3), (bx, by, F - .3), (bx, by, F), (ax, ay, F), u=(0, .3))
            if 1 <= i <= 3:
                k = {1: (.68, 1), 2: (.3, .7), 3: (0, .32)}[i]
                v.quad("dash", (ax, ay, F), (bx, by, F), (bx * 1.03, by * 1.01, 2.85), (ax * 1.03, ay * 1.01, 2.85), both=True, u=k)
    v.part = "deck"
    Z = 5.0
    o = [(1.82, -4.25), (1.82, 4.25), (.95, 5.05), (-.95, 5.05), (-1.82, 4.25), (-1.82, -4.25), (-.95, -5.05), (.95, -5.05)]
    uv = [(.5 + x / 3.7, .5 + y / 10.2) for x, y in o]
    v.poly([(x, y, Z + .2) for x, y in o], ("deck", uv))
    for s in (1, -1):                                       # under the deck only its two ends are seen
        e = [(1.82 * s, 3.1 * s), (-1.82 * s, 3.1 * s), (-1.82 * s, 4.25 * s), (-.95 * s, 5.05 * s), (.95 * s, 5.05 * s), (1.82 * s, 4.25 * s)]
        v.poly([(x, y, Z) for x, y in e], ("deck", [(.5 + x / 3.7, .5 + y / 10.2) for x, y in e]))
    for i in range(8):
        (ax, ay), (bx, by) = o[i], o[(i + 1) % 8]
        long = i in (0, 4)
        v.quad("edge", (ax, ay, Z), (bx, by, Z), (bx, by, Z + .2), (ax, ay, Z + .2), u=(0, 1) if long else (0, .15))
        k = (0, 1) if long else (.7, 1) if i in (1, 5) else (.3, .7) if i in (2, 6) else (0, .3)
        v.quad("rail" if long else "rail_end", (ax, ay, Z + .2), (bx, by, Z + .2), (bx * 1.02, by * 1.01, Z + 1.6), (ax * 1.02, ay * 1.01, Z + 1.6), both=True, u=k)
    v.part = "stairs"
    for s in (1, -1):                                       # up from the step at one side, round the dash, to the deck
        path = [(1.55, 3.75, .75), (1.75, 4.55, 2.1), (.95, 5.35, 3.5), (-.25, 5.45, 5.1)]
        path = [(x * s, -y * s, z) for x, y, z in path]
        inner = [(x * .62, y * .9, z) for x, y, z in path]
        for i in range(3):
            a, b, ia, ib = path[i], path[i + 1], inner[i], inner[i + 1]
            v.quad("tread", ia, a, b, ib, both=True, u=(i / 3, (i + 1) / 3))
            up = lambda p, h: (p[0], p[1], p[2] + h)
            v.quad("stair", up(b, -.18), up(a, -.18), up(a, 1.25), up(b, 1.25), both=True, u=(1 - (i + 1) / 3, 1 - i / 3))
    v.part = "truck"
    v.box("truck", (-1.15, -2.3, .35), (1.15, 2.3, 1.2), skip="Zz")
    for i, (x, y) in enumerate(((1, -1.45), (-1, -1.45), (1, 1.45), (-1, 1.45))):
        v.wheel("wheel", "iron", (x * 1.2, y, .72), .72, f"bone_wheel_0{i + 1}", sides=0, out=x, card_both=False)
    v.part = "passengers"
    v.quad("bench", (0, -3.4, Z + .2), (0, 3.4, Z + .2), (0, 3.4, Z + 1.75), (0, -3.4, Z + 1.75), both=True)
    for s in (1, -1):
        v.quad("bench", (s * .8, -3.4 * s, Z + .82), (s * .8, 3.4 * s, Z + .82), (0, 3.4 * s, Z + .82), (0, -3.4 * s, Z + .82), v=(.75, 1))
        v.quad("bench", (s * .74, -3.4 * s, Z + .2), (s * .74, 3.4 * s, Z + .2), (s * .8, 3.4 * s, Z + .82), (s * .8, -3.4 * s, Z + .82), v=(.3, .75))
    # the passengers sit as its old man on a barrel does: his soles are .68 over his feet's bone
    # each as far from the back of the bench as his coat or her skirt needs, or a corner of it comes out at the other side
    for i, (x, y) in {1: (.42, -2.6), 2: (.53, -.9), 4: (-.48, -1.9), 6: (-.62, 2.5)}.items():
        v.bone(f"bone_attach_passenger_{i}", (x, y, Z + .2 - .68), 90 if x > 0 else -90)
    v.bone("bone_attach_driver", (0, -4.2, F))
    v.bone("bone_attach_horse_a", (-.95, -8.1, 0))
    v.bone("bone_attach_horse_b", (.95, -8.1, 0))
    v.part = "traces"
    v.quad("iron", (-1.6, -5.75, .82), (1.6, -5.75, .82), (1.6, -5.75, .97), (-1.6, -5.75, .97), both=True)
    v.quad("iron", (-.06, -8.6, 1.35), (.06, -8.6, 1.35), (.06, -4.9, 1.0), (-.06, -4.9, 1.0), both=True)
    return v


# ---------------------------------------------------------------- the electric tram
def tram_electric():
    R = {"side_low": (0, 0, 256, 60), "side_high": (0, 60, 256, 76), "ves_low": (256, 0, 64, 60), "ves_high": (256, 60, 64, 76), "front_low": (320, 0, 128, 60), "front_high": (320, 60, 128, 76),
         "roof": (0, 136, 256, 40), "roof_end": (256, 136, 64, 40), "clear_side": (0, 176, 256, 22), "clear_top": (0, 198, 256, 26), "gable": (256, 176, 64, 32), "truck": (0, 224, 192, 32),
         "wheel": (320, 136, 40, 40), "iron": (360, 136, 32, 32), "lamp": (392, 136, 32, 32), "guard": (320, 176, 128, 28), "step": (192, 224, 64, 32), "bumper": (256, 208, 64, 16)}
    v = Vehicle("tram_electric", (512, 256), R)
    F, B, T = 1.15, 2.85, 4.85
    o = [(1.72, -3.45), (1.72, 3.45), (1.6, 4.6), (.85, 5.25), (-.85, 5.25), (-1.6, 4.6), (-1.72, 3.45), (-1.72, -3.45), (-1.6, -4.6), (-.85, -5.25), (.85, -5.25), (1.6, -4.6)]
    kind = ["side", "ves", "c", "front", "c2", "ves2", "side", "ves", "c", "front", "c2", "ves2"]
    U = {"side": (0, 1), "ves": (0, 1), "ves2": (1, 0), "c": (.72, 1), "front": (.28, .72), "c2": (0, .28)}
    v.part = "body"
    for i in range(12):
        (ax, ay), (bx, by), k = o[i], o[(i + 1) % 12], kind[i]
        r = "side" if k == "side" else "ves" if k[:3] == "ves" else "front"
        sk = .93
        v.quad(r + "_low", (ax * sk, ay * .99, F), (bx * sk, by * .99, F), (bx, by, B), (ax, ay, B), u=U[k])
        v.quad(r + "_high", (ax, ay, B), (bx, by, B), (bx, by, T), (ax, ay, T), u=U[k])
    # its glass is cut out by the texture: the walls' inner side, a ceiling, and a dark floor just under the sills, which hides
    # that nobody in it has legs
    v.part = "inside"
    for i in range(12):
        (ax, ay), (bx, by), k = o[i], o[(i + 1) % 12], kind[i]
        r = "side" if k == "side" else "ves" if k[:3] == "ves" else "front"
        q = [(x * .982, y * .994) for x, y in ((ax, ay), (bx, by))]
        v.quad(r + "_high", (*q[1], B), (*q[0], B), (*q[0], T), (*q[1], T), u=U[k][::-1])
    inside = [(x * .966, y * .987) for x, y in o]
    v.poly([(x, y, SILL) for x, y in inside], ("iron", [(.5 + x / 4, .5 + y / 10) for x, y in inside]))
    v.quad("step", (1.6, -4.9, T - .06), (-1.6, -4.9, T - .06), (-1.6, 4.9, T - .06), (1.6, 4.9, T - .06))
    v.part = "roof"
    out = [(x * 1.09, y * 1.03) for x, y in o]
    inn = [(x * .68, y * .93) for x, y in o]
    for i in range(12):
        j = (i + 1) % 12
        long = kind[i] == "side"
        v.quad("roof" if long else "roof_end", (*out[i], T - .02), (*out[j], T - .02), (*inn[j], T + .42), (*inn[i], T + .42))
    v.poly([(x, y, T + .42) for x, y in inn], ("roof", [(.5 + y / 10, .2 + .1 * x) for x, y in inn]))
    x, y, z0, z1 = .72, 3.7, T + .42, T + .86
    for s in (1, -1):
        v.quad("clear_side", (s * x, -y * s, z0), (s * x, y * s, z0), (s * x, y * s, z1), (s * x, -y * s, z1))
        v.quad("clear_top", (s * (x + .1), -(y + .15) * s, z1 - .03), (s * (x + .1), (y + .15) * s, z1 - .03), (0, (y + .15) * s, z1 + .2), (0, -(y + .15) * s, z1 + .2))
        a = -y * s
        v.poly([(-x * s, a, z0), (x * s, a, z0), (x * s, a, z1), (0, a, z1 + .18), (-x * s, a, z1)], ("gable", [(0, 1), (1, 1), (1, .3), (.5, 0), (0, .3)]))
    v.part = "ends"
    for s in (1, -1):
        p = [(1.55, 4.62), (.9, 5.5), (-.9, 5.5), (-1.55, 4.62)]
        p = [(a * s, b * s) for a, b in p]
        for i in range(3):
            v.quad("bumper", (*p[i], F - .25), (*p[i + 1], F - .25), (*p[i + 1], F + .05), (*p[i], F + .05))
        v.poly([(a, b, F + .05) for a, b in p], ("bumper", [(0, 1), (.3, 0), (.7, 0), (1, 1)]))
        v.quad("guard", (1.3 * s, 5.0 * s, .18), (-1.3 * s, 5.0 * s, .18), (-1.3 * s, 5.2 * s, F - .2), (1.3 * s, 5.2 * s, F - .2), both=True)
        n, cz, r = 6, 2.5, .25                              # the headlamp
        c = [(r * math.cos(2 * math.pi * i / n), cz + r * math.sin(2 * math.pi * i / n)) for i in range(n)]
        for i in range(n):
            a, b = c[i], c[(i + 1) % n]
            v.quad("iron", (a[0] * -s, 5.2 * s, a[1]), (a[0] * -s, 5.55 * s, a[1]), (b[0] * -s, 5.55 * s, b[1]), (b[0] * -s, 5.2 * s, b[1])) if s < 0 else \
                v.quad("iron", (a[0] * -s, 5.55 * s, a[1]), (a[0] * -s, 5.2 * s, a[1]), (b[0] * -s, 5.2 * s, b[1]), (b[0] * -s, 5.55 * s, b[1])[:3])
        f = [(a[0] * -s, 5.55 * s, a[1]) for a in c]
        t = [(.5 - .5 * a[0] / r, .5 - .5 * (a[1] - cz) / r) for a in c]
        v.poly(f, ("lamp", t))
        for q in (1, -1):                                   # a step below each door of the platform
            y0, y1 = sorted((3.6 * s, 4.45 * s))
            v.box("step", (min(q * 1.3, q * 1.75), y0, .62), (max(q * 1.3, q * 1.75), y1, .7), skip="zyY" + ("x" if q > 0 else "X"))
    v.part = "truck"
    v.box("iron", (-1.0, -2.6, .4), (1.0, 2.6, F), skip="Zz")
    for s in (1, -1):
        v.quad("truck", (s * 1.33, -2.75 * s, .28), (s * 1.33, 2.75 * s, .28), (s * 1.33, 2.75 * s, F + .02), (s * 1.33, -2.75 * s, F + .02), both=False)
    for i, (a, b) in enumerate(((1, -1.6), (-1, -1.6), (1, 1.6), (-1, 1.6))):
        v.wheel("wheel", "iron", (a * 1.18, b, .7), .7, f"bone_wheel_0{i + 1}", sides=0, out=a, card_both=False)
    # the passengers sit half a metre higher than on a seat, to show at the windows, and the driver's hat has to clear the ceiling
    for i, (x, y) in enumerate(((1.0, -2.95), (-1.0, -1.90), (1.0, -1.01), (-1.0, .04), (1.0, .93), (-1.0, 1.98))):
        v.bone(f"bone_attach_rider_{i + 1}", (x, y + .15, F + .05 - .68 + .5))
    v.bone("bone_attach_motorman", (0, -4.2, F + .05 - .3))
    v.part = "trolley"
    v.box("iron", (-.28, -.45, z1 + .15), (.28, .45, z1 + .42), skip="z")
    a, b, w = np.array((0, .0, z1 + .4)), np.array((0, 5.3, z1 + 2.75)), .05
    ring = [np.array((w * math.cos(t), 0, w * math.sin(t))) for t in (math.pi / 2, math.pi / 2 + 2.0944, math.pi / 2 + 4.18879)]
    for i in range(3):
        p, q = ring[i], ring[(i + 1) % 3]
        v.quad("iron", b + p, a + p, a + q, b + q)
    v.quad("iron", b + (0, -.16, -.05), b + (0, .16, .02), b + (0, .12, .3), b + (0, -.2, .23), both=True)
    return v


# ---------------------------------------------------------------- the brougham
def carriage_regions():
    return {"side": (0, 0, 150, 160), "boot": (150, 0, 106, 72), "roof": (150, 72, 53, 60), "back": (203, 72, 53, 60), "front": (150, 132, 53, 60), "under": (203, 132, 53, 30),
            "wheel": (0, 160, 96, 96), "iron": (203, 162, 20, 20), "tyre": (223, 162, 33, 10), "seat": (223, 172, 33, 20), "gear": (96, 192, 118, 40), "shaft": (96, 232, 118, 12),
            "lamp": (214, 192, 20, 34), "dash": (234, 192, 22, 34), "board": (96, 244, 118, 12), "glass": (214, 226, 42, 30), "panel": (96, 160, 54, 32)}


def shafts(v, y0, y1, z0, z1, x=.62):
    for s in (1, -1):
        a = [(s * x - .05, y0, z0), (s * x + .05, y0, z0)]
        b = [(s * x * .9 - .05, y1, z1), (s * x * .9 + .05, y1, z1)]
        up = lambda p, h: (p[0], p[1], p[2] + h)
        v.quad("shaft", up(b[1], -.1), up(a[1], -.1), a[1], b[1])
        v.quad("shaft", up(a[0], -.1), up(b[0], -.1), b[0], a[0])
        v.quad("shaft", a[0], b[0], b[1], a[1])


def brougham():
    v = Vehicle("brougham", (256, 256), carriage_regions())
    v.part = "cabin"
    # seen from +X with the front (-Y) at the left
    o = [(-.42, 1.62), (-.2, 1.38), (1.15, 1.42), (1.82, 1.95), (2.05, 2.75), (1.98, 4.18), (1.75, 4.36), (-.3, 4.46), (-.5, 4.36), (-.5, 2.75)]
    half = lambda y, z: 1.12 if z > 2.5 else 1.12 - .13 * min(1, (2.5 - z) / 1.0)
    v.profile("side", o, half, (-.75, 1.3, 2.25, 4.5), rim={"all": "under", 3: "back", 4: "back", 5: "roof", 6: "roof", 7: "roof", 8: "front", 9: "panel"})
    v.part = "box"
    b = [(-.5, 1.62), (-.5, 3.1), (-1.3, 3.1), (-1.5, 2.2), (-2.3, 1.98), (-2.66, 2.4), (-2.74, 2.3), (-2.4, 1.74), (-1.45, 1.78), (-.95, 1.55)][::-1]
    v.profile("boot", b, .72, (-2.8, 1.5, -.45, 3.15), rim={"all": "board"}, skip=(9,))
    v.box("seat", (-.85, -1.4, 3.1), (.85, -.56, 3.32), skip="z")
    v.quad("dash", (-.75, -2.7, 2.3), (.75, -2.7, 2.3), (.78, -2.84, 3.0), (-.78, -2.84, 3.0), both=True)
    v.part = "lamps"
    for s in (1, -1):
        v.box("lamp", (s * 1.28 - .14, -.62, 2.85), (s * 1.28 + .14, -.34, 3.6), skip="z", regions={"Z": "iron"})
    cut = -.72                                              # where the front carriage, which turns under the driver, ends
    for part, y0, y1 in (("gear", cut, 2.3), ("front", -2.3, cut)):
        v.part = part
        for s in (1, -1):
            a, b = (y0, y1) if s > 0 else (y1, y0)
            u = [(a * s + 2.3) / 4.6, (b * s + 2.3) / 4.6] if s > 0 else [(a + 2.3) / 4.6, (b + 2.3) / 4.6]
            v.quad("gear", (s * .98, a, .75), (s * .98, b, .75), (s * .98, b, 1.95), (s * .98, a, 1.95), both=True, u=u)
    for part, y, z in (("front", -1.65, .92), ("gear", 1.45, 1.14)):
        v.part = part
        v.box("iron", (-1.3, y - .07, z - .07), (1.3, y + .07, z + .07), skip="xX")
    v.part = "front"
    shafts(v, -2.3, -6.2, 1.35, 2.15)
    for i, (s, y, r) in enumerate(((1, -1.65, .92), (-1, -1.65, .92), (1, 1.45, 1.14), (-1, 1.45, 1.14))):
        v.part = "front" if y < 0 else "wheels"
        v.wheel("wheel", "tyre", (s * 1.38, y, r), r, f"bone_wheel_0{i + 1}", out=s)
    v.bone("bone_attach_driver", (0, -1.0, 3.42))
    v.bone("bone_attach_horse_a", (0, -4.85, 0))
    return v


# ---------------------------------------------------------------- the hansom cab
def hansom():
    v = Vehicle("hansom", (256, 256), carriage_regions())
    v.part = "cabin"
    # the hood and the back, then the low front with its apron
    o = [(-2.15, 1.05), (-.2, 1.0), (.62, 1.35), (1.12, 2.3), (1.42, 3.0), (1.5, 4.2), (1.25, 4.36), (-.55, 4.42), (-.78, 4.28), (-.62, 3.4), (-.72, 2.75), (-1.15, 2.6), (-1.3, 1.35), (-2.1, 1.25)]
    v.profile("side", o, lambda y, z: 1.0 if z > 1.4 else .92, (-2.2, .95, 1.6, 4.5),
              rim={"all": "under", 2: "back", 3: "back", 4: "back", 5: "roof", 6: "roof", 7: "roof", 8: "front", 9: "glass", 10: "panel", 11: "panel", 12: "board"})
    v.quad("dash", (-.9, -2.12, 1.1), (.9, -2.12, 1.1), (.95, -2.32, 2.5), (-.95, -2.32, 2.5), both=True)
    v.part = "driver's seat"
    s = [(1.3, 2.3), (2.05, 2.2), (2.35, 2.45), (2.35, 3.7), (2.85, 3.8), (2.85, 3.95), (2.1, 3.95), (2.05, 2.45), (1.36, 2.45)]
    v.profile("boot", s, .55, (1.25, 2.15, 2.9, 4.0), rim={"all": "board", 5: "seat"}, skip=(8,))
    v.quad("dash", (.55, 2.86, 3.9), (-.55, 2.86, 3.9), (-.6, 2.98, 4.6), (.6, 2.98, 4.6), both=True)
    v.part = "lamps"
    for q in (1, -1):
        v.box("lamp", (q * 1.16 - .13, -.62, 3.2), (q * 1.16 + .13, -.36, 3.85), skip="z", regions={"Z": "iron"})
    v.part = "gear"
    v.box("iron", (-1.3, .23, 1.28), (1.3, .37, 1.42), skip="xX")
    shafts(v, -.9, -5.9, 1.75, 2.2, .72)
    v.part = "wheels"
    for i, q in enumerate((1, -1)):
        v.wheel("wheel", "tyre", (q * 1.36, .3, 1.35), 1.35, f"bone_wheel_0{i + 1}", sides=12, out=q)
    v.bone("bone_attach_driver", (0, 2.4, 4.08))
    v.bone("bone_attach_horse_a", (0, -4.7, 0))
    return v


VEHICLES = {"tram_horse": tram_horse, "tram_electric": tram_electric, "brougham": brougham, "hansom": hansom}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", required=True, help="a copy of the game: its textures are the paint")
    ap.add_argument("--out", required=True)
    ap.add_argument("--art", default="homecity\\western", help="the folder below art that the files name")
    ap.add_argument("--townspeople", help="a folder with the textures of the people aboard, western_<figure>.ddt (make_townspeople.py)")
    ap.add_argument("--sign", default="WoL Trams Co.", help="the words on the trams' sides")
    a = ap.parse_args(argv)
    if "/steamapps/" in os.path.realpath(a.out).lower().replace("\\", "/") + "/":
        raise SystemExit(f"{a.out}: not inside the game's folder")
    for name, make in VEHICLES.items():
        p, _uv, tri, _bone, part = make().mesh()
        n = {k: part.count(k) for k in dict.fromkeys(part)}
        print(f"{name}: {len(tri)} triangles {n}, size {np.round(p.max(0) - p.min(0), 2).tolist()}")
        if name.startswith("tram") and len(tri) - n.get("traces", 0) >= LIMIT:
            raise SystemExit(f"{name} has {len(tri)} triangles, and {LIMIT} is the limit")
    import hc_vehicle_models
    import hc_vehicle_paint
    sheets = os.path.join(a.out, "sheets")
    hc_vehicle_paint.paint(a.game, sheets, a.sign)
    hc_vehicle_models.write(sheets, os.path.join(a.out, "art"), a.art, a.game, a.townspeople)


if __name__ == "__main__":
    sys.path[:0] = [os.path.dirname(os.path.abspath(__file__))]
    main()
