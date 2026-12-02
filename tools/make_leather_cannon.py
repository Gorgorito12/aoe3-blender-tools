# SPDX-License-Identifier: GPL-3.0-or-later
"""A leather cannon (a wooden bore wrapped in rawhide strips, as the Cuban insurgents built them in
1868-1878) as preview pictures to decide its look before it becomes a unit: the barrel made here from
the record of a surviving piece (117 cm long, a 70 mm bore: its outer size and its straps read from
photographs), its own texture drawn here, and four mounts to compare:

- A: the stock falconet's carriage with this barrel in place of its bronze one;
- B: the same carriage with a mod's rustic texture (`--rustic`, default a mod's "artisanal cannon",
  which is the falconet's carriage retextured);
- C: a light carriage made here: two cheeks that are also the trail, two small wheels, the barrel
  lashed with rawhide to two bolsters;
- D: no carriage: the barrel on two wooden blocks, carried by its two leather handles.

    venv\\Scripts\\python -I tools/make_leather_cannon.py --game <game copy> --out <folder>
        [--granny-helper <exe>] [--rustic <model>] [--scale <units a metre>] [--detail high|low|game]
        [--sides <n>] [--style patches|strips] [--no-gifs] [--no-viewer]

What it writes in --out (nothing of the game: it only reads the copy):
- `barrel.png`: the barrel alone from four sides, close on the muzzle, the breech and the straps;
- `variants.png`: A to D from the front 3/4, the left, the back 3/4 and the game's camera, with the
  player colour in blue and the triangles of each;
- `sizes.png`: the real size (1.17 m against a man of 1.75 m) and the game's size (`--scale`, units a
  metre, default 1.5; the falconet's barrel would be 1.96), beside the falconet and its gunner;
- `texture.png`: the texture drawn here, its regions named;
- `turn-<A..D>.gif`: each variant turning;
- `viewer.html`: a page that shows the four in 3D (three.js inlined; turn with a finger or the mouse);
- `report.txt`: sizes and triangle counts.

Its outputs A and B and the viewer hold a game's models: keep them out of the repository. Nothing here
is a game file yet: the approved variant becomes a unit afterwards (as tools/make_zamburak.py made
its cannon: one rigid part per bone, aoe3game/gr2_parts.rigid_model).
"""
import argparse
import base64
import io
import json
import math
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

# --------------------------------------------------------------------------------------------------
# The piece (metres). Measured: length and bore (the museum's record); read from photographs, to
# verify: the outer diameter (about 20 cm at the breech, tapering all along to about 12 cm at the
# muzzle: the owner's reading of the photographs, 2026-12-01), the two handles, the binding rings.

LENGTH = 1.17
BORE = 0.070
# the barrel's profile, breech centre first, along z (metres from the breech) with its radius; each
# band between two points says how it is textured
PROFILE = [
    (0.000, 0.000),
    (0.015, 0.084),     # the breech cap, strips wound to a knot
    (0.045, 0.099),
    (0.120, 0.099),     # the breech band, woven
    (0.135, 0.095),
    (1.000, 0.058),     # the body, wrapped in strips, narrowing all along
    (1.012, 0.061),
    (1.155, 0.059),     # the muzzle's roll, a little proud of the body
    (1.170, 0.049),     # the lip, the strips turned over it
    (1.170, BORE / 2),  # the face
    (1.070, BORE / 2),  # the bore
    (1.070, 0.000),
]
BODY = (0.135, 1.000)
MUZZLE_R = PROFILE[7][1]
BREECH_R = max(r for _z, r in PROFILE)
HANDLES = [(0.30, 0.48), (0.64, 0.82)]         # each handle's two ties along the barrel
CLOTH = (0.535, 0.585)                         # a cloth tied round it: the player colour
LASHINGS = [(0.200, 0.250), (0.900, 0.950)]    # where a carriage lashes it (C, A, B)
VENT = 0.17
MAN = 1.75                                      # a man's height in metres
SIDES = 10             # round the barrel and its lashings (--sides; a modder: 8 or even 6, 2026-12-01)
SMOOTH = 179.9         # the barrel's normals smooth across every band ("shade smooth", the same modder)
DETAILS = ("high", "low", "game")
STRIP_T = 0.011        # how far a turn's upper edge stands proud of the turn it lies on (metres)


def make_strips(seed=5, count=10):
    """The turns of the wrapping along the body, each a wide strip (about 9 cm): z0 its upper edge
    (toward the breech, lying over the turn before), z1 its lower one; each swells, leans and is
    toned its own way (the owner, 2026-12-01: many pieces of leather joined, lumpy, imperfect)."""
    rng = np.random.default_rng(seed)
    w = rng.uniform(0.75, 1.25, count)
    edges = BODY[0] + np.r_[0.0, np.cumsum(w)] / w.sum() * (BODY[1] - BODY[0])
    return [{"z0": float(edges[i]), "z1": float(edges[i + 1]), "swell": float(rng.uniform(-0.03, 0.04)),
             "tilt": float(rng.uniform(0.004, 0.011)), "phase": float(rng.uniform(0, 2 * math.pi)),
             "tone": int(rng.integers(0, 4))} for i in range(count)]


STRIPS = make_strips()


def base_radius(z):
    """The body's radius under its wrapping turns, narrowing from the breech to the muzzle."""
    (z0, r0), (z1, r1) = PROFILE[4], PROFILE[5]
    return r0 + (r1 - r0) * (np.asarray(z, np.float64) - z0) / (z1 - z0)

# the falconet's gunner is 2.10 units tall: a man of MAN metres
UNITS_PER_METRE = 2.10 / MAN
# the game's size, units a metre: the whole cannon a little larger than life (the falconet's barrel
# would be 1.96; the owner asked for it smaller, 2026-12-01). --scale changes it
GAME_SCALE = 1.5

FALCONET = "units\\artillery\\falconet\\falconet_stripped model"
RUSTIC = "WoL\\units\\artillery\\Artisanal_Cannon\\artisanal_cannon"
PLAYER = np.array([40.0, 90.0, 230.0])

# --------------------------------------------------------------------------------------------------
# The texture: one 512 x 512 atlas, drawn with numpy (nothing taken from a game or a photograph)

SIZE = 512
REGIONS = {                       # x, y, w, h in pixels (y down, as stored: Granny's V)
    "body": (0, 0, 256, 512),     # the wrapped body: around (x) by along (y, breech at the top)
    "weave": (256, 0, 128, 128),  # the woven bands (breech band, muzzle ring)
    "face": (384, 0, 128, 128),   # the muzzle's face, a disc: strips turned into the bore
    "breech": (384, 128, 128, 128),  # the breech cap, a disc: strips wound to a knot
    "strap": (256, 128, 32, 256),  # a handle's strap, along y
    "dark": (288, 128, 32, 32),   # the bore
    "iron": (288, 160, 32, 32),
    "lash": (320, 128, 64, 64),   # rawhide cord wound round (the carriage's lashings)
    "end": (320, 192, 64, 64),    # end grain
    "tyre": (288, 256, 96, 32),   # an iron tyre's tread
    "wood": (384, 256, 128, 256),  # rough planks, grain along y
    "wheelface": (256, 384, 128, 128),  # a small wheel's side, spokes painted
}


def _smooth(f):
    return f * f * (3.0 - 2.0 * f)


def noise(h, w, cy, cx, rng):
    """Value noise, periodic both ways (cy x cx cells over h x w pixels), 0..1."""
    g = rng.random((cy, cx))
    ys = np.arange(h) * cy / h
    xs = np.arange(w) * cx / w
    y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
    fy, fx = _smooth(ys - y0)[:, None], _smooth(xs - x0)[None, :]
    y1, x1 = (y0 + 1) % cy, (x0 + 1) % cx
    y0, x0 = y0 % cy, x0 % cx
    a = g[y0][:, x0] * (1 - fx) + g[y0][:, x1] * fx
    b = g[y1][:, x0] * (1 - fx) + g[y1][:, x1] * fx
    return a * (1 - fy) + b * fy


def fbm(h, w, cy, cx, rng, octaves=4):
    out, amp, tot = np.zeros((h, w)), 1.0, 0.0
    for _ in range(octaves):
        out += amp * noise(h, w, cy, cx, rng)
        tot += amp
        amp *= 0.5
        cy, cx = cy * 2, cx * 2
    return out / tot


def bump(f, edge=0.12):
    """A strip's cross shading: 0 in the gap at its edges, 1 on its crown."""
    f = np.clip(f, 0.0, 1.0)
    return np.clip(np.minimum(f, 1.0 - f) / edge, 0.0, 1.0) ** 0.6


# The leather: a warm ochre, as hand-painted game art has it (the owner's reference, 2026-12-01:
# strips wound unevenly and laid over each other, lighter straps crossing them, worn crowns and dark
# gaps), darkened by long use (the owner, 2026-12-01: a darker tone, it has seen much use).
OCHRE = np.array([132.0, 86.0, 42.0])           # a strip's crown
OCHRE_LIGHT = np.array([164.0, 114.0, 60.0])    # the crossing straps, the ties, the handles
BROWN = np.array([92.0, 58.0, 30.0])
LEATHER = OCHRE
LEATHER_DARK = BROWN * 0.7
RAWHIDE = OCHRE_LIGHT
GAP = np.array([24.0, 15.0, 8.0])
WOOD = np.array([112.0, 72.0, 42.0])
STEEL = np.array([150.0, 150.0, 154.0])


def _rgb(base, shade):
    return np.clip(base[None, None, :] * shade[..., None], 0, 255)


class Hide:
    """Leather built as pieces laid one over another: each piece writes its colour (albedo) and its
    height, a raised crown, a curled lip at its upper edge, lumps of its own, creases pressed in; a
    piece laid on others sits a little above them, so its edge is a step. `finish` lights the height
    (a soft light from above, the hollows darkened), which gives the bulges, the ridges and the dark
    gaps. Periodic round x when `wrap` (the barrel's body)."""

    def __init__(self, h, w, rng, crease_cells=(28, 40), wrap=True):
        self.h, self.w, self.rng, self.wrap = h, w, rng, wrap
        self.y, self.x = np.mgrid[0:h, 0:w].astype(np.float64)
        self.alb = np.zeros((h, w, 3)) + GAP
        self.H = np.full((h, w), -0.6)
        self.creases = fbm(h, w, crease_cells[0], crease_cells[1], rng, octaves=2)
        self.lumps = fbm(h, w, max(2, h // 40), max(2, w // 40), rng, octaves=3)
        self.fine = fbm(h, w, max(4, h // 6), max(4, w // 6), rng, octaves=2)
        self.grain = fbm(h, w, 48, 48, rng, octaves=3)
        self.wear = fbm(h, w, 24, 24, rng, octaves=2)
        self.dirt = fbm(h, w, 6, 6, rng)

    def tone(self, colour, spread=0.08):
        """A piece's own colour: the leather's, a little lighter or darker, warmer or greener."""
        r = self.rng
        c = colour * (1.0 + r.normal(0.0, spread))
        return c * np.array([1.0 + r.normal(0, 0.03), 1.0 + r.normal(0, 0.04), 1.0 + r.normal(0, 0.06)])

    def lay(self, dist, inside, width, colour, thick=1.0, lip=0.35, lump=0.45, creases=None, on_top=0.4):
        """One piece: `dist` the signed distance across it in pixels (negative toward its upper edge,
        the one that lies over the piece before), `inside` where it runs, `width` in pixels."""
        f = dist / width + 0.5
        on = inside & (f >= 0) & (f <= 1)
        if not on.any():
            return on
        fc = f[on]
        crown = np.sin(np.pi * fc) ** 0.6
        cr = (self.creases if creases is None else creases)[on]
        h = thick * (0.30 + 0.70 * crown)
        h += lip * thick * np.clip((0.20 - fc) / 0.20, 0, 1) ** 1.5          # its upper edge curls up
        h += lump * thick * (self.lumps[on] - 0.5) * 2.0                     # its own bulges
        h += 0.12 * thick * (self.fine[on] - 0.5) * 2.0
        h -= np.where(cr < 0.30, 0.22 * thick, 0.0)                         # creases pressed in
        self.H[on] = np.maximum(self.H[on], -0.2) * on_top + h
        a = np.broadcast_to(self.tone(colour), (len(fc), 3)) * (0.88 + 0.24 * self.grain[on])[:, None]
        a = a * np.where(cr < 0.30, 0.86, 1.0)[:, None]
        worn = np.clip((self.wear[on] - 0.62) / 0.1, 0, 1) * np.clip((crown - 0.6) / 0.3, 0, 1)
        a = a * (1.0 + 0.16 * worn)[:, None] * (0.80 + 0.30 * self.dirt[on])[:, None]
        self.alb[on] = np.clip(a, 0, 255)
        return on

    def ring(self, y0, width, colour, pieces=None, amp=None, **kw):
        """A turn of strips round the barrel, its centre wavering about row y0, in `pieces` pieces
        (1 to 3) each a little different, their ends cut unevenly and lying over the one before."""
        rng = self.rng
        amp = rng.uniform(0.5, 0.15 * width) if amp is None else amp
        p1, p2 = rng.uniform(0, 2 * math.pi, 2)
        yc = y0 + amp * np.sin(2 * math.pi * self.x / self.w + p1) + 0.4 * amp * np.sin(4 * math.pi * self.x / self.w + p2)
        dist = self.y - yc
        n = int(rng.integers(1, 4)) if pieces is None else pieces
        start = rng.uniform(0, self.w)
        cuts = start + np.sort(rng.uniform(0, self.w, n - 1)) if n > 1 else np.array([])
        bounds = np.r_[start, cuts, start + self.w]
        laid = np.zeros((self.h, self.w), bool)
        for i in range(n):
            a0, a1 = bounds[i], bounds[i + 1] + rng.uniform(6, 14)          # overlaps the next one's start
            ragged = 3.0 * np.sin(dist * 0.7 + rng.uniform(0, 6)) + 2.0 * (self.fine - 0.5)
            s = (self.x - a0 + ragged) % self.w
            inside = s <= (a1 - a0) % self.w if n > 1 else np.ones_like(s, bool)
            w_i = width * rng.uniform(0.88, 1.12)
            on = self.lay(dist + rng.uniform(-1.5, 1.5), inside, w_i, colour, **kw)
            if n > 1:
                # the piece's end, lying on the next: a raised fold and a dark cut
                end = on & (s < 3.0)
                self.H[end] += 0.35
                cut = on & (s < 1.2)
                self.alb[cut] *= 0.45
            laid |= on
        return laid

    def helix(self, y0, slope, a0, a1, width, colour, **kw):
        """A strap wound as a helix (rows per column `slope`) from column a0 to a1, its ends cut
        square."""
        best = np.full((self.h, self.w), np.inf)
        bdist = np.zeros((self.h, self.w))
        balong = np.zeros((self.h, self.w))
        c = math.cos(math.atan(slope))
        for k in range(-3, 4):
            along = self.x + k * self.w
            dist = (self.y - (y0 + slope * along)) * c
            ok = (along >= a0) & (along <= a1) & (np.abs(dist) < best)
            best = np.where(ok, np.abs(dist), best)
            bdist = np.where(ok, dist, bdist)
            balong = np.where(ok, along, balong)
        on = self.lay(bdist, np.isfinite(best), width, colour, **kw)
        for end in (a0, a1):
            line = on & (np.abs(balong - end) < 1.5)
            self.alb[line] *= 0.5
        return on

    def patch(self, cx, cy, rx, ry, colour, stitches=True, thick=1.1):
        """A patch of another leather sewn over the wrapping: an uneven blob, domed, its edge raised a
        little, a row of stitch holes round it with the thong between them."""
        rng = self.rng
        dx = (self.x - cx + self.w / 2) % self.w - self.w / 2 if self.wrap else self.x - cx
        dy = self.y - cy
        ang = np.arctan2(dy / ry, dx / rx)
        wob = 1.0 + sum(rng.uniform(0.04, 0.13) * np.sin(k * ang + rng.uniform(0, 6)) for k in (2, 3, 5))
        d = np.hypot(dx / rx, dy / ry) / wob
        on = d < 1.0
        if not on.any():
            return on
        dome = np.sqrt(np.clip(1.0 - d[on] ** 2, 0, 1))
        h = thick * (0.35 + 0.55 * dome) + 0.3 * thick * np.clip((d[on] - 0.80) / 0.2, 0, 1)
        h += 0.35 * thick * (self.lumps[on] - 0.5) * 2.0
        self.H[on] = np.maximum(self.H[on], -0.2) * 0.4 + h
        a = np.broadcast_to(self.tone(colour, 0.1), (int(on.sum()), 3)) * (0.86 + 0.28 * self.grain[on])[:, None]
        self.alb[on] = np.clip(a * (0.82 + 0.28 * self.dirt[on])[:, None], 0, 255)
        rim = on & (d > 0.90)
        self.alb[rim] *= 0.72
        if stitches:
            n = max(8, int(2 * math.pi * (rx + ry) / 2 / 5.0))
            t = (ang / (2 * math.pi) + 0.5) * n
            near = np.abs(d - 0.80) < 0.07
            hole = near & (np.abs(t - np.round(t)) < 0.16)
            thong = near & ~hole & (np.abs(d - 0.80) < 0.045)
            self.alb[thong] = np.clip(RAWHIDE * 0.95, 0, 255)
            self.H[thong] += 0.25
            self.alb[hole] = GAP
            self.H[hole] -= 0.5
        return on

    def knot(self, cx, cy, r, colour):
        """A knot of thong: a raised lump with a twist in it."""
        dx = (self.x - cx + self.w / 2) % self.w - self.w / 2 if self.wrap else self.x - cx
        d = np.hypot(dx, (self.y - cy) * 1.2) / r
        on = d < 1.0
        twist = np.sin(np.arctan2(self.y - cy, dx) * 3 + d * 6)
        self.H[on] = np.maximum(self.H[on], 0) * 0.4 + 1.6 * np.sqrt(1 - d[on] ** 2) + 0.2 * twist[on]
        self.alb[on] = np.clip(colour * (0.85 + 0.2 * twist[on, None]), 0, 255)
        return on

    def thong(self, x0, y0, length, slope, width=3.2, colour=None):
        """A short stitch of thong across a seam."""
        return self.helix(y0 - slope * x0, slope, x0, x0 + length, width, RAWHIDE if colour is None else colour,
                          thick=0.7, lip=0.0, lump=0.1, on_top=0.8)

    def mark(self, rng, n_scratch=40, n_crack=30):
        """Wear: light scratches and dark cracks on the crowns."""
        for kind, n in (("scratch", n_scratch), ("crack", n_crack)):
            for _ in range(n):
                x0, y0 = rng.uniform(0, self.w), rng.uniform(0, self.h)
                ln = rng.uniform(5, 18 if kind == "scratch" else 9)
                a = rng.uniform(0, math.pi)
                dx = (self.x - x0 + self.w / 2) % self.w - self.w / 2 if self.wrap else self.x - x0
                dy = self.y - y0
                along = dx * math.cos(a) + dy * math.sin(a)
                across = -dx * math.sin(a) + dy * math.cos(a) + 1.2 * np.sin(along * 0.5)
                line = (np.abs(along) < ln / 2) & (np.abs(across) < (0.7 if kind == "scratch" else 0.55)) & (self.H > 0.4)
                if kind == "scratch":
                    self.alb[line] = np.clip(self.alb[line] * 1.25 + 10, 0, 255)
                else:
                    self.alb[line] *= 0.55
                    self.H[line] -= 0.3

    def finish(self, strength=6.0, light=(-0.35, -0.55, 0.76)):
        """The pieces lit by their own height: a soft light from above, hollows darkened."""
        H = self.H

        def dx_(a):
            if self.wrap:
                return (np.roll(a, -1, 1) - np.roll(a, 1, 1)) / 2.0
            return np.gradient(a, axis=1)

        gx, gy = dx_(H), np.gradient(H, axis=0)
        n = np.dstack([-strength * gx, -strength * gy, np.ones_like(H)])
        n /= np.linalg.norm(n, axis=2, keepdims=True)
        L = np.asarray(light, np.float64)
        L /= np.linalg.norm(L)
        diff = np.clip(n @ L, 0.0, 1.0)
        # hollows: the height against its neighbourhood's (a box blur, round in x)
        blur = H.copy()
        for axis, r in ((1, 5), (0, 5)):
            acc = np.zeros_like(blur)
            for k in range(-r, r + 1):
                if axis == 1 and self.wrap:
                    acc += np.roll(blur, k, 1)
                else:
                    acc += np.roll(blur, k, axis) if axis == 1 else np.take(blur, np.clip(np.arange(self.h) + k, 0, self.h - 1), 0)
            blur = acc / (2 * r + 1)
        ao = np.clip(1.0 - 0.45 * (blur - H), 0.42, 1.08)
        shade = (0.42 + 0.72 * diff) * ao
        spec = 26.0 * diff ** 10 * np.clip(H, 0, 1.5)
        return np.clip(self.alb * shade[..., None] + spec[..., None], 0, 255)


def paint_body(h, w, rng, style="patches"):
    """The wrapped body as many pieces of leather: turns of strips each made of two or three pieces
    of their own tone, overlapping and cut unevenly; over them either patches sewn on (`style`
    patches) or strips running along the barrel woven through the turns, over one and under the
    next (strips: as the surviving piece's photographs show it); thong stitches across the seams;
    straps crossing under each handle; tight ties with a knot at each handle's end; worn and
    cracked; the cloth (alpha 0); the vent."""
    span = BODY[1] - BODY[0]
    px = h / span
    hide = Hide(h, w, rng)
    tones = (OCHRE, BROWN * 1.18, OCHRE * np.array([0.92, 0.86, 0.78]), OCHRE * np.array([1.08, 1.02, 0.95]))

    def row(z):
        return (z - BODY[0]) * px

    # one turn per strip of the geometry, its upper edge where the model's step is; each turn two or
    # three pieces of its own tone
    for st in STRIPS:
        y0, y1 = row(st["z0"]), row(st["z1"])
        hide.ring((y0 + y1) / 2, (y1 - y0) * 1.02, tones[st["tone"]], amp=0.0, thick=1.4, lip=0.5, lump=0.6)

    if style == "patches":
        # patches of other leather sewn over the wrapping, away from the handles' ties and the cloth
        busy = [row(z) for hd in HANDLES for z in hd] + [row(CLOTH[0]), row(CLOTH[1])]
        for _ in range(14):
            cy = rng.uniform(0.04, 0.96) * h
            if min(abs(cy - b) for b in busy) < 20:
                continue
            colour = rng.choice([0, 1, 2])
            colour = (BROWN * 1.0, OCHRE * 0.88, np.array([138.0, 98.0, 48.0]))[colour]
            hide.patch(rng.uniform(0, w), cy, rng.uniform(18, 34), rng.uniform(14, 24), colour, thick=1.6)
    else:
        # strips along the barrel, woven through the turns: each shows over one turn and dives under
        # the next, the next strip round the other way (a basket weave), its ends tucked in
        along_creases = fbm(h, w, 60, 8, rng, octaves=2)
        n = 9
        xs = (np.arange(n) + rng.uniform(-0.18, 0.18, n)) * w / n
        for j, xc in enumerate(xs):
            d = (hide.x - xc + w / 2) % w - w / 2
            width = w / n * rng.uniform(0.55, 0.72)
            tone = (OCHRE * 1.06, BROWN * 1.22, OCHRE * np.array([0.98, 0.9, 0.8]))[j % 3]
            for i, st in enumerate(STRIPS):
                if (i + j) % 2:
                    continue
                y0, y1 = row(st["z0"]), row(st["z1"])
                inside = (hide.y >= y0 + 1.0) & (hide.y <= y1 - 1.0)
                on = hide.lay(d + rng.uniform(-1.0, 1.0), inside, width, tone, thick=1.7, lip=0.0, lump=0.3,
                              creases=along_creases, on_top=0.7)
                # where it goes under the turns either side: it sinks and darkens
                end = np.minimum(hide.y - y0, y1 - hide.y)
                tuck = on & (end < 6.0)
                k = (end[tuck] / 6.0) ** 0.7
                hide.H[tuck] *= k
                hide.alb[tuck] *= (0.55 + 0.45 * k)[:, None]
    # seams sewn across with thong: runs of stitches over the joint of two turns
    for st in STRIPS[:-1]:
        for _ in range(int(rng.integers(1, 3))):
            x0 = rng.uniform(0, w)
            for k in range(int(rng.integers(4, 8))):
                hide.thong(x0 + 6.5 * k, row(st["z1"]) - 6.0, 3.0, 3.6, width=3.2)
    # crossing straps: a pair under each handle, wound once round in opposite ways (an X on top)
    for zc in [(a + b) / 2 for a, b in HANDLES]:
        for slope in (0.42, -0.42):
            a0 = rng.uniform(-0.1, 0.1) * w
            yc = row(zc) - slope * (a0 + 0.5 * w)
            hide.helix(yc, slope, a0, a0 + 1.0 * w, 0.026 * px, OCHRE * 1.12, thick=1.3)
    # the ties at each handle's ends: two tight turns of a narrow strip, and a knot on the side
    for a, b in HANDLES:
        for z in (a, b):
            for dz in (-0.006, 0.006):
                hide.ring(row(z + dz), 0.011 * px, OCHRE_LIGHT, pieces=1, amp=0.8, thick=1.2, lump=0.2)
            hide.knot(w * rng.uniform(0.30, 0.38), row(z), 5.5, OCHRE_LIGHT * 0.95)
    hide.mark(rng)
    rgb = hide.finish(strength=8.0)
    alpha = np.full((h, w), 255.0)
    # the cloth: player colour (alpha 0), its folds in the grey, its edges and a knot
    r0, r1 = row(CLOTH[0]), row(CLOTH[1])
    y, x = hide.y, hide.x
    band = (y >= r0) & (y < r1)
    fold = 0.78 + 0.22 * np.sin(x / w * 2 * math.pi * 7 + 3.0 * noise(h, w, 4, 8, rng))
    fy = (y - r0) / (r1 - r0)
    fold *= 0.75 + 0.35 * np.sin(np.pi * np.clip(fy, 0, 1)) ** 0.5
    rgb[band] = (206.0 * fold[band])[:, None]
    alpha[band] = 0.0
    for edge in (r0, r1):
        near = (np.abs(y - edge) < 4.0) & ~band
        rgb[near] *= (0.5 + 0.5 * np.abs(y[near] - edge) / 4.0)[:, None]
    knot = band & (np.hypot((x - w * 0.62) * 1.2, y - (r0 + r1) / 2) < (r1 - r0) * 0.75)
    rgb[knot] = (170.0 * (0.8 + 0.3 * noise(h, w, 8, 8, rng)[knot]))[:, None]
    # the vent, on top (u = 0.5): an iron plate with its hole
    vy, vx = row(VENT), w * 0.5
    d = np.hypot(y - vy, (x - vx) * 0.85)
    rgb[d < 6.5] = np.clip(rgb[d < 6.5] * 0.6, 0, 255)
    plate = d < 5.0
    rgb[plate] = STEEL * 0.42 * (0.9 + 0.25 * (5.0 - d[plate, None]) / 5.0)
    rgb[d < 2.2] = np.array([12.0, 9.0, 6.0])
    return rgb, alpha


def paint_weave(h, w, rng):
    """The muzzle roll and the breech band: tabs of leather turned lengthwise over the end, and thick
    rolls of pieces wound round over them, with gaps where the tabs show."""
    hide = Hide(h, w, rng, crease_cells=(16, 8))
    across_creases = fbm(h, w, 24, 4, rng)
    n = 11
    xs = (np.arange(n) + rng.uniform(-0.2, 0.2, n)) * w / n
    for xc in xs:
        d = (hide.x - xc + w / 2) % w - w / 2
        hide.lay(d, np.ones((h, w), bool), w / n * 1.05, BROWN * 1.25, creases=across_creases, thick=0.8)
    y0 = 12.0
    while y0 < h + 20:
        hide.ring(y0, 24.0, OCHRE * rng.uniform(0.95, 1.08), amp=2.0, thick=1.4)
        y0 += 32.0
    hide.mark(rng, 12, 8)
    return hide.finish(strength=4.0), np.full((h, w), 255.0)


def _polar(h, w):
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    r = np.hypot(x - cx, y - cy) / (w / 2.0)
    a = np.arctan2(y - cy, x - cx)
    return r, a


def paint_face(h, w, rng):
    """The muzzle's face: tabs turned over the lip and into the bore, a roll round the lip, the bore
    dark."""
    r, a = _polar(h, w)
    hide = Hide(h, w, rng, crease_cells=(12, 12), wrap=False)
    radial = fbm(h, w, 24, 24, rng)
    inner = BORE / 2 / MUZZLE_R
    n = 16
    for i in rng.permutation(n):
        th = (i + rng.uniform(-0.25, 0.25)) * 2 * math.pi / n
        da = (a - th + math.pi) % (2 * math.pi) - math.pi
        dist = da * np.maximum(r, 0.05) * (w / 2)
        tab_w = (2 * math.pi / n) * 0.62 * (w / 2) * rng.uniform(1.1, 1.5)
        hide.lay(dist, (r > inner * 0.8) & (np.abs(da) < 1.0), tab_w, OCHRE * rng.uniform(0.85, 1.1),
                 creases=radial, thick=1.0)
    roll = (r - 0.92) * (w / 2)
    hide.lay(roll, r > 0.6, 0.17 * (w / 2), OCHRE * 1.05, thick=1.4)
    rgb = hide.finish(strength=3.0)
    ao = np.clip((r - inner) / 0.35, 0.0, 1.0)
    rgb *= (0.45 + 0.55 * ao)[..., None]
    hole = r < inner
    rgb[hole] = np.array([16.0, 11.0, 7.0]) * (0.5 + 0.5 * r[hole, None] / inner)
    return rgb, np.full((h, w), 255.0)


def paint_breech(h, w, rng, style="patches"):
    """The breech cap: one strip wound in a spiral from the rim in to a knot, each turn on the one
    outside it, a wobble in every turn; with `style` patches, a patch or two sewn on."""
    r, a = _polar(h, w)
    hide = Hide(h, w, rng, crease_cells=(16, 16), wrap=False)
    rad = r * (w / 2)
    pitch = 11.0
    wob = 1.2 * np.sin(a * 3 + rng.uniform(0, 6)) + 0.8 * np.sin(a * 5 + rng.uniform(0, 6))
    t = (rad + wob - (a / (2 * math.pi) + 0.5) * pitch) / pitch
    turn = np.floor(t)
    for k in sorted(set(turn[rad < 66].astype(int).ravel()), reverse=True):
        dist = -((t - k) - 0.5) * pitch
        hide.lay(dist, (turn == k) | (np.abs(t - k - 0.5) < 0.9), pitch * 1.05, OCHRE * rng.uniform(0.9, 1.08))
    for _ in range(2 if style == "patches" else 0):
        ang, rr = rng.uniform(0, 2 * math.pi), rng.uniform(20, 42)
        hide.patch(w / 2 + rr * math.cos(ang), h / 2 + rr * math.sin(ang), rng.uniform(9, 14), rng.uniform(7, 11),
                   BROWN * 1.1)
    hide.knot(w / 2, h / 2, 12.0, BROWN * 1.3)
    hide.mark(rng, 10, 8)
    return hide.finish(strength=4.0), np.full((h, w), 255.0)


def paint_strap(h, w, rng):
    """A handle's strap, along y: light ochre, lumpy, its edges rounded down, creases across it."""
    hide = Hide(h, w, rng, crease_cells=(40, 2), wrap=False)
    hide.lay(hide.x - (w - 1) / 2, np.ones((h, w), bool), w * 0.98, OCHRE_LIGHT * 0.92, lip=0.0, thick=1.2)
    hide.mark(rng, 6, 6)
    return hide.finish(strength=4.0), np.full((h, w), 255.0)


def paint_plain(h, w, rng, base, var=0.25):
    sh = 1.0 - var / 2 + var * fbm(h, w, 4, 4, rng)
    return _rgb(base, sh), np.full((h, w), 255.0)


def paint_lash(h, w, rng):
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    t = (x * 0.35 + y) / 6.0
    f = t - np.floor(t)
    sh = (0.6 + 0.4 * bump(f, 0.25)) * (0.85 + 0.3 * fbm(h, w, 4, 4, rng))
    return _rgb(RAWHIDE, sh), np.full((h, w), 255.0)


def paint_end(h, w, rng):
    r, a = _polar(h, w)
    rings = np.sin(r * 38.0 + 1.5 * fbm(h, w, 4, 4, rng))
    sh = 0.82 + 0.08 * rings + 0.15 * (fbm(h, w, 8, 8, rng) - 0.5)
    sh *= np.where(np.abs(np.sin(a * 2 + r * 3)) > 0.995, 0.6, 1.0)       # checks
    return _rgb(WOOD * 0.95, sh), np.full((h, w), 255.0)


def paint_wood(h, w, rng):
    """Rough-hewn planks: grain along y, a few knots, weathering."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    warp = 6.0 * (fbm(h, w, 8, 2, rng) - 0.5)
    grain = np.sin((x + warp * 4) * 0.55) * 0.5 + 0.5
    fine = fbm(h, w, 96, 12, rng)
    streak = fbm(h, w, 6, 40, rng, octaves=2)                     # long dark lines along the grain
    sh = 0.80 + 0.18 * grain + 0.20 * (fine - 0.5) + 0.2 * (fbm(h, w, 6, 3, rng) - 0.5)
    sh *= np.where(streak < 0.32, 0.72, 1.0)
    for _ in range(5):
        ky, kx = rng.uniform(10, h - 10), rng.uniform(8, w - 8)
        d = np.hypot((y - ky) / 2.2, x - kx)
        sh = np.where(d < 3.0, sh * (0.55 + 0.1 * d), sh)
        sh = np.where((d >= 3.0) & (d < 7.0), sh * (0.92 + 0.02 * d), sh)
    return _rgb(WOOD, sh), np.full((h, w), 255.0)


def paint_tyre(h, w, rng):
    """Bare rough wooden wheel tread: weathered wood and dirt wear, no metal tyre."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    grain = fbm(h, w, 4, 24, rng)
    rough = fbm(h, w, 12, 8, rng)
    sh = 0.62 + 0.28 * grain + 0.14 * (rough - 0.5)
    # subtle dark plank-seam lines running across the tread
    seam = (np.abs((x % 24) - 12) < 0.9)
    sh *= np.where(seam, 0.68, 1.0)
    # darker mud/ground wear toward the edges of the wooden tread
    edge = np.minimum(y, h - 1 - y)
    sh *= np.where(edge < 3, 0.72, 1.0)
    return _rgb(WOOD * 0.84, sh), np.full((h, w), 255.0)


def paint_wheelface(h, w, rng):
    """A makeshift flat circular wooden board wheel: rough parallel planks joined side by side,
    dark plank seams, wooden pegs, worn wooden rim and central axle hole; no spokes, no metal."""
    r, a = _polar(h, w)
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    # four parallel wooden boards cut into a circle, each with its own grain shift and tone
    n_planks = 4
    u = x / float(w)
    plank_id = np.clip((u * n_planks).astype(int), 0, n_planks - 1)
    base_wood = paint_wood(h, w, rng)[0]
    tones = np.array([0.92, 1.04, 0.96, 1.08])
    shifts = [0, 37, 81, 113]
    rgb = np.zeros((h, w, 3), np.float64)
    for k in range(n_planks):
        m = plank_id == k
        rolled = np.roll(base_wood, shifts[k], axis=0)
        rgb[m] = rolled[m] * tones[k]
    # slight cross-weathering and hand-cut imperfections
    wear = 0.88 + 0.22 * fbm(h, w, 8, 8, rng)
    rgb *= wear[..., None]
    # dark bevelled seams between the boards
    seam_dist = np.abs(u * n_planks - np.round(u * n_planks)) * (w / n_planks)
    seam = (seam_dist < 1.35) & (u > 0.05) & (u < 0.95)
    rgb = np.where(seam[..., None], rgb * 0.42, rgb)
    # subtle wooden pegs holding the boards together (two rows across the planks)
    for py in (0.30, 0.70):
        for px in (0.15, 0.38, 0.62, 0.85):
            d_peg = np.hypot((x / w - px) * w, (y / h - py) * h)
            rgb = np.where((d_peg < 2.6)[..., None], rgb * 0.58, rgb)
            rgb = np.where((d_peg < 1.5)[..., None], _rgb(WOOD * 0.75, np.ones((h, w))) * 0.85, rgb)
    # worn darkened bare wood near the outer circumference (no metallic rim)
    rim_shade = 1.0 - 0.30 * np.clip((r - 0.84) / 0.16, 0.0, 1.0)
    rgb *= rim_shade[..., None]
    # slight scuff ring around the wooden axle hole and dark recess for the axle
    wear_ring = (r > 0.14) & (r <= 0.24)
    rgb = np.where(wear_ring[..., None], rgb * (0.82 + 0.18 * (r[..., None] - 0.14) / 0.10), rgb)
    hole = r <= 0.145
    rgb = np.where(hole[..., None], np.array([28.0, 19.0, 12.0]), rgb)
    return np.clip(rgb, 0, 255), np.full((h, w), 255.0)


PAINTERS = {
    "body": paint_body, "weave": paint_weave, "face": paint_face, "breech": paint_breech,
    "strap": paint_strap, "dark": lambda h, w, rng: paint_plain(h, w, rng, np.array([24.0, 18.0, 12.0]), 0.3),
    "iron": lambda h, w, rng: paint_plain(h, w, rng, STEEL * 0.85),
    "lash": paint_lash, "end": paint_end, "tyre": paint_tyre, "wood": paint_wood, "wheelface": paint_wheelface,
}


STYLES = ("patches", "strips")


def atlas(seed=7, style="patches"):
    """The 512 x 512 RGBA texture (uint8, rows top first) with every region painted; `style` what
    lies over the wrapping's turns: sewn patches, or strips woven along the barrel."""
    rng = np.random.default_rng(seed)
    img = np.zeros((SIZE, SIZE, 4), np.float64)
    img[..., :3] = 128.0
    img[..., 3] = 255.0
    for name, (x, y, w, h) in REGIONS.items():
        if name in ("body", "breech"):
            rgb, alpha = PAINTERS[name](h, w, rng, style=style)
        else:
            rgb, alpha = PAINTERS[name](h, w, rng)
        img[y:y + h, x:x + w, :3] = rgb
        img[y:y + h, x:x + w, 3] = alpha
    return np.clip(np.round(img), 0, 255).astype(np.uint8)


def region_uv(name, fx, fy):
    """Atlas UV (stored convention: v down the image) of a point at fractions (fx, fy) of a region."""
    x, y, w, h = REGIONS[name]
    # half a texel inside, so sampling never bleeds into a neighbour
    fx = np.clip(fx, 0.5 / w, 1 - 0.5 / w)
    fy = np.clip(fy, 0.5 / h, 1 - 0.5 / h)
    return np.stack([(x + fx * w) / SIZE, (y + fy * h) / SIZE], -1)


# --------------------------------------------------------------------------------------------------
# Geometry (metres; the barrel's frame: the breech's centre at the origin, +z to the muzzle, +y up,
# +x the unit's right). A part: positions, normals, uvs (stored convention), triangles


def part(pos, nrm, uvs, tris):
    return {"positions": np.asarray(pos, np.float64).reshape(-1, 3),
            "normals": np.asarray(nrm, np.float64).reshape(-1, 3),
            "uvs": np.asarray(uvs, np.float64).reshape(-1, 2),
            "triangles": np.asarray(tris, np.int64).reshape(-1, 3)}


def outward(p):
    """Each triangle wound counter-clockwise seen from where its corners' normals point."""
    pos, n, t = p["positions"], p["normals"], p["triangles"].copy()
    f = np.cross(pos[t[:, 1]] - pos[t[:, 0]], pos[t[:, 2]] - pos[t[:, 0]])
    flip = np.einsum("ij,ij->i", f, n[t].sum(1)) < 0
    t[flip] = t[flip][:, ::-1]
    p["triangles"] = t
    return p


def merge(parts):
    pos, nrm, uvs, tris, base = [], [], [], [], 0
    for p in parts:
        pos.append(p["positions"])
        nrm.append(p["normals"])
        uvs.append(p["uvs"])
        tris.append(p["triangles"] + base)
        base += len(p["positions"])
    return part(np.concatenate(pos), np.concatenate(nrm), np.concatenate(uvs), np.concatenate(tris))


def moved(p, m):
    """A part moved by a 4 x 4 frame (rotation, uniform scale, translation)."""
    q = dict(p)
    q["positions"] = p["positions"] @ m[:3, :3].T + m[:3, 3]
    n = p["normals"] @ m[:3, :3].T
    q["normals"] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return q


def frame(origin=(0, 0, 0), x=(1, 0, 0), y=(0, 1, 0), z=(0, 0, 1), scale=1.0):
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2] = np.asarray(x, float), np.asarray(y, float), np.asarray(z, float)
    m[:3, :3] *= scale
    m[:3, 3] = origin
    return m


def rot_x(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    m = np.eye(4)
    m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c
    return m


def rot_y(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    m = np.eye(4)
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c
    return m


def lathe(profile, bands, sides=None, smooth_deg=40.0):
    """A solid of revolution about +z: `profile` [(z, r)], one band between each two points:
    ("wrap", region, v0, v1) (u around, v along the region from v0 to v1), ("disc", region, f0, f1)
    (a disc region, the radius from f0 to f1 of its own) or ("flat", region). Angle 0 at the bottom
    (-y), so u = 0.5 is the top. `sides` round (default SIDES). Normals smooth across two bands that
    meet within smooth_deg (SMOOTH: across all of them, Blender's "shade smooth")."""
    sides = SIDES if sides is None else sides
    prof = np.asarray(profile, np.float64)
    seg = prof[1:] - prof[:-1]
    seg_len = np.linalg.norm(seg, axis=1)
    tz, tr = seg[:, 0] / np.maximum(seg_len, 1e-12), seg[:, 1] / np.maximum(seg_len, 1e-12)
    n2 = np.stack([-tr, tz], 1)                      # (n_z, n_r) outward of each band
    cos_lim = math.cos(math.radians(smooth_deg))

    def end_normal(i, at_start):
        j = i - 1 if at_start else i + 1
        if 0 <= j < len(n2) and n2[i] @ n2[j] > cos_lim:
            v = n2[i] + n2[j]
            return v / np.linalg.norm(v)
        return n2[i]

    th = 2 * math.pi * np.arange(sides + 1) / sides
    d = np.stack([np.sin(th), -np.cos(th), np.zeros_like(th)], 1)
    parts = []
    for i, band in enumerate(bands):
        if seg_len[i] < 1e-9:
            continue
        kind, region = band[0], band[1]
        pos, nrm, uvs, tris = [], [], [], []
        for end, s in ((0, 0.0), (1, 1.0)):
            z, r = prof[i + end]
            nz, nr = end_normal(i, end == 0)
            for k in range(sides + 1):
                pos.append(r * d[k] + np.array([0.0, 0.0, z]))
                nrm.append(nr * d[k] + np.array([0.0, 0.0, nz]))
                u = k / sides
                if kind == "wrap":
                    v0, v1 = band[2], band[3]
                    uvs.append(region_uv(region, u, v0 + (v1 - v0) * s))
                elif kind == "disc":
                    f0, f1 = band[2], band[3]
                    rf = f0 + (f1 - f0) * s
                    uvs.append(region_uv(region, 0.5 + 0.5 * rf * math.cos(th[k]), 0.5 + 0.5 * rf * math.sin(th[k])))
                else:
                    uvs.append(region_uv(region, 0.5, 0.5))
        n = sides + 1
        r0, r1 = prof[i][1], prof[i + 1][1]
        for k in range(sides):
            a, b, c, e = k, k + 1, n + k, n + k + 1
            if r0 < 1e-9:
                tris.append((a, e, c))
            elif r1 < 1e-9:
                tris.append((a, b, c))
            else:
                tris += [(a, b, e), (a, e, c)]
        parts.append(outward(part(pos, nrm, uvs, tris)))
    return merge(parts)


def ribbon(points, sides, width, region, up, thickness=0.008, edges=True, inner=True):
    """A strap along `points` (n x 3): `sides` (n x 3) the direction across it, `up` (n x 3) roughly
    where its outer face looks. Its outer and (with `inner`) inner faces `thickness` apart and, with
    `edges`, its two edges; u across, v along (the edges take the region's outermost texels)."""
    P, S, U = (np.asarray(a, np.float64) for a in (points, sides, up))
    S = S / np.linalg.norm(S, axis=1, keepdims=True)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    S = S - np.einsum("ij,ij->i", S, T)[:, None] * T          # across, square to the strap
    S /= np.linalg.norm(S, axis=1, keepdims=True)
    N = np.cross(T, S)
    N *= np.sign(np.einsum("ij,ij->i", N, U))[:, None]
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    L = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    v = L / L[-1]
    # (centre line, normal, direction across, size across, u range) of each face
    faces = [(P, N, S, width, (0.0, 1.0))] + ([(P - thickness * N, -N, S, width, (0.0, 1.0))] if inner else [])
    if edges:
        mid = P - thickness / 2 * N
        faces += [(mid + S * width / 2, S, N, thickness, (0.95, 1.0)),
                  (mid - S * width / 2, -S, N, thickness, (0.0, 0.05))]
    parts = []
    for centre, n_dir, across, size, (u0, u1) in faces:
        pos, nrm, uvs = [], [], []
        for i in range(len(P)):
            for side in (-0.5, 0.5):
                pos.append(centre[i] + side * size * across[i])
                nrm.append(n_dir[i])
                uvs.append(region_uv(region, u0 + (side + 0.5) * (u1 - u0), v[i]))
        tris = []
        for i in range(len(P) - 1):
            a, b, c, e = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
            tris += [(a, b, e), (a, e, c)]
        parts.append(outward(part(pos, nrm, uvs, tris)))
    return merge(parts)


def box(centre, half, axes=np.eye(3), long_region="wood", end_region="end", ref=(0.45, 1.8), seed=0):
    """A box: `axes` rows its three axes (the third the long one, the grain), `half` its half sizes.
    The long faces take `long_region` at a fixed texel density (ref: the region's width and length in
    metres), at an offset of their own; the two ends `end_region`."""
    rng = np.random.default_rng(seed)
    c = np.asarray(centre, np.float64)
    ax = np.asarray(axes, np.float64)
    ax = ax / np.linalg.norm(ax, axis=1, keepdims=True)
    pos, nrm, uvs, tris = [], [], [], []
    for i in range(3):
        for sign in (-1.0, 1.0):
            n = sign * ax[i]
            j, k = [a for a in range(3) if a != i]
            if i == 2:
                fu, fv = 1.0, 1.0
                ou = ov = 0.0
                reg = end_region
            else:
                # j across (u), k along (v): k is the long axis here
                fu = min(1.0, 2 * half[j] / ref[0])
                fv = min(1.0, 2 * half[k] / ref[1])
                ou, ov = rng.uniform(0, 1 - fu), rng.uniform(0, 1 - fv)
                reg = long_region
            f = c + n * half[i]
            base = len(pos)
            for du, dv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                pos.append(f + du * half[j] * ax[j] + dv * half[k] * ax[k])
                nrm.append(n)
                uvs.append(region_uv(reg, ou + (du + 1) / 2 * fu, ov + (dv + 1) / 2 * fv))
            tris += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
    return outward(part(pos, nrm, uvs, tris))


def beam(p0, p1, width, height, seed=0):
    """A box from p0 to p1 (centres of its two ends), `width` across (horizontal), `height` up."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    along = p1 - p0
    length = np.linalg.norm(along)
    z = along / length
    x = np.cross(np.array([0.0, 1.0, 0.0]), z)
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    return box((p0 + p1) / 2, (width / 2, height / 2, length / 2), np.array([x, y, z]), seed=seed)


# --------------------------------------------------------------------------------------------------
# The barrel


BODY_RINGS = 7          # the body in this many rings, so its lumps show in its outline
LUMP = 0.10             # the lumps' height, a share of the radius


def lump(theta, z):
    """How far the wrapping bulges out (a share of the radius) at angle theta round and z along: a
    few uneven swellings, strongest mid-body, pulled in by the handles' ties; periodic round."""
    b = (0.55 * np.sin(2 * theta + 1.3) * np.sin(2 * math.pi * z / 0.31 + 0.4)
         + 0.45 * np.sin(3 * theta + 4.1) * np.sin(2 * math.pi * z / 0.23 + 2.2)
         + 0.35 * np.sin(5 * theta + 0.7) * np.sin(2 * math.pi * z / 0.17 + 5.0)
         + 0.40 * np.sin(2 * math.pi * z / 0.13 + 1.1)
         + 0.30 * np.sin(theta + 2.6) * np.sin(2 * math.pi * z / 0.47))
    env = np.clip((z - 0.03) / 0.10, 0, 1) * np.clip((1.165 - z) / 0.08, 0, 1)
    for a, c in HANDLES:
        for t in (a, c):
            env = env * (1.0 - 0.75 * np.exp(-((z - t) / 0.018) ** 2))
    return LUMP * env * b / 1.6


def lumpy(p):
    """The barrel's outer wrapping pushed out by `lump`, its normals tilted to match (the bore, the
    face and the breech's centre left as they are)."""
    pos, n = p["positions"].copy(), p["normals"].copy()
    x, y, z = pos[:, 0], pos[:, 1], pos[:, 2]
    r = np.hypot(x, y)
    th = np.arctan2(x, -y)
    move = (r > BORE / 2 + 1e-4) & (z < LENGTH - 1e-4) & (z > 1e-4)
    b = lump(th, z)
    # each turn: its own swelling, and leaning (its edges wander along the barrel round it); a ring
    # on the line between two turns is the lower turn's when it is low, the upper's lip when high
    z0s = np.array([st["z0"] for st in STRIPS])
    idx = np.searchsorted(z0s, z + 1e-9, side="right") - 1
    body = (z >= BODY[0] - 1e-9) & (z <= BODY[1] + 1e-9) & (idx >= 0)
    low = r < base_radius(z) + 0.6 * STRIP_T
    edge = body & (idx > 0) & (np.abs(z - z0s[np.clip(idx, 0, None)]) < 1e-9) & low
    idx = np.where(edge, idx - 1, idx)
    idx = np.clip(idx, 0, len(STRIPS) - 1)
    swell = np.array([st["swell"] for st in STRIPS])[idx]
    # each line between two turns wanders along the barrel round it (both turns follow it, so a step
    # never folds over); the first and the last stay where the bands beside them are
    tilt = np.array([0.0] + [st["tilt"] for st in STRIPS[1:]] + [0.0])
    phase = np.array([0.0] + [st["phase"] for st in STRIPS[1:]] + [0.0])
    z0 = z0s[idx]
    z1 = np.array([st["z1"] for st in STRIPS])[idx]
    t = np.clip((z - z0) / (z1 - z0), 0.0, 1.0)
    lean = ((1 - t) * tilt[idx] * np.sin(th + phase[idx]) + t * tilt[idx + 1] * np.sin(th + phase[idx + 1]))
    b = b + np.where(body, swell, 0.0)
    pos[:, 2] = pos[:, 2] + np.where(body & move, lean, 0.0)
    e = 1e-3
    db_dth = (lump(th + e, z) - lump(th - e, z)) / (2 * e)
    db_dz = (lump(th, z + e) - lump(th, z - e)) / (2 * e)
    radial = np.stack([np.sin(th), -np.cos(th), np.zeros_like(th)], 1)
    tangent = np.stack([np.cos(th), np.sin(th), np.zeros_like(th)], 1)
    k = move.astype(float)[:, None]
    pos = pos + k * (b * r)[:, None] * radial
    tilt = -(db_dth / (1.0 + b))[:, None] * tangent - (db_dz * r)[:, None] * np.array([0.0, 0.0, 1.0])
    n = n + k * np.einsum("ij,ij->i", n, radial)[:, None] * tilt
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    q = dict(p)
    q["positions"], q["normals"] = pos, n
    return q


GAME_RINGS = 4         # the body's rings in the game's build


def barrel(handles=True, lumps=True, detail="high", sides=None):
    """The barrel in its frame (metres). `detail` high: the body as the wrapping's turns (STRIPS),
    each standing proud of the one under it (a step in the outline), swelling and leaning its own
    way, loose ends lifting off and a knot of thong at each handle; low: the body in BODY_RINGS
    smooth rings, lumpy; game: as few triangles as reads at the game's distance (GAME_RINGS rings,
    the breech a cone, the lip and face one disc, the bore a dark cone, thin handles). The two
    leather handles on top; every band shaded smooth into the next."""
    body_v = lambda zz: (zz - BODY[0]) / (BODY[1] - BODY[0])   # noqa: E731
    rmax = PROFILE[7][1]
    if detail == "game":
        (z0, r0), (z1, r1) = PROFILE[4], PROFILE[5]
        inner = [(z0 + (z1 - z0) * i / GAME_RINGS, r0 + (r1 - r0) * i / GAME_RINGS) for i in range(1, GAME_RINGS)]
        bore_end = (PROFILE[10][0], 0.0)
        prof = [PROFILE[0]] + PROFILE[2:5] + inner + PROFILE[5:8] + [PROFILE[9], bore_end]
        zs = [PROFILE[4][0]] + [q[0] for q in inner] + [PROFILE[5][0]]
        bands = ([("disc", "breech", 0.0, 0.92),                      # cap, a low cone
                  ("wrap", "weave", 0.0, 1.0),                        # breech band
                  ("wrap", "weave", 0.9, 1.0)]                        # its step to the body
                 + [("wrap", "body", body_v(a), body_v(c)) for a, c in zip(zs[:-1], zs[1:])]
                 + [("wrap", "weave", 0.0, 0.1),                      # step up to the muzzle ring
                    ("wrap", "weave", 0.0, 1.0),                      # the muzzle ring
                    ("disc", "face", 1.0, PROFILE[9][1] / rmax),      # the lip and the face
                    ("wrap", "dark", 0.0, 1.0)])                      # the bore, a dark cone
        body = lathe(prof, bands, sides, smooth_deg=SMOOTH)
        parts = [lumpy(body) if lumps else body]
        if handles:
            parts += [handle(a, b, i, lite=True) for i, (a, b) in enumerate(HANDLES)]
        return merge(parts)
    if detail == "high":
        pts, body_bands = [], []
        for i, st in enumerate(STRIPS):
            pts += [(st["z0"], float(base_radius(st["z0"])) + STRIP_T),
                    (st["z1"], float(base_radius(st["z1"])) + 0.25 * STRIP_T)]
            body_bands.append(("wrap", "body", body_v(st["z0"]), body_v(st["z1"])))      # the turn
            if i < len(STRIPS) - 1:                                                      # the step up to the next
                body_bands.append(("wrap", "body", body_v(st["z1"]), body_v(st["z1"]) + 0.008))
        prof = PROFILE[:4] + pts + PROFILE[6:]
    else:
        (z0, r0), (z1, r1) = PROFILE[4], PROFILE[5]
        inner = [(z0 + (z1 - z0) * i / BODY_RINGS, r0 + (r1 - r0) * i / BODY_RINGS) for i in range(1, BODY_RINGS)]
        prof = PROFILE[:5] + inner + PROFILE[5:]
        zs = [q[0] for q in prof[4:5 + BODY_RINGS]]
        body_bands = [("wrap", "body", body_v(a), body_v(c)) for a, c in zip(zs[:-1], zs[1:])]
    bands = ([("disc", "breech", 0.0, 0.92),                       # cap
              ("wrap", "weave", 0.0, 0.35),                        # the cap's edge up to the band
              ("wrap", "weave", 0.0, 1.0),                         # breech band
              ("wrap", "weave", 0.9, 1.0)]                         # its step to the body
             + body_bands
             + [("wrap", "weave", 0.0, 0.1),                       # step up to the muzzle ring
                ("wrap", "weave", 0.0, 1.0),                       # the muzzle ring
                ("disc", "face", 1.0, PROFILE[8][1] / rmax),       # the lip
                ("disc", "face", PROFILE[8][1] / rmax, PROFILE[9][1] / rmax),  # the face
                ("wrap", "dark", 0.0, 1.0),                        # the bore
                ("flat", "dark")])                                 # its bottom
    body = lathe(prof, bands, sides, smooth_deg=SMOOTH)
    parts = [lumpy(body) if lumps else body]
    if detail == "high":
        parts += loose_ends() + [knot(a, i) for i, (a, _b) in enumerate(HANDLES)]
    if handles:
        parts += [handle(a, b, i) for i, (a, b) in enumerate(HANDLES)]
    return merge(parts)


def on_surface(theta, z, lift=0.0):
    """A point on the wrapping (a turn's crown) at angle theta round and z along, `lift` above it,
    as lumpy() moves the barrel's own vertices; and the outward direction there."""
    r = float(base_radius(z)) + 0.6 * STRIP_T
    out = np.array([math.sin(theta), -math.cos(theta), 0.0])
    q = part([out * r + [0.0, 0.0, z]], [out], [[0.5, 0.5]], np.zeros((0, 3)))
    q = lumpy(q)
    return q["positions"][0] + out * lift, out


LOOSE = [(1, 2.2), (3, 4.6), (4, 0.9), (6, 3.5), (7, 5.6), (9, 1.6)]   # (turn, angle): its end lifting off


def loose_ends():
    """The ends of some turns lifting off the barrel: a short flap of leather peeling up from the
    turn's upper edge and curling back over the turn before."""
    out = []
    for i, th in LOOSE:
        z = STRIPS[i]["z0"]
        a, _o = on_surface(th, z + 0.016, 0.0)
        b, _o = on_surface(th + 0.04, z - 0.006, 0.010)
        c, o = on_surface(th + 0.10, z - 0.030, 0.026)
        side = np.array([math.cos(th), math.sin(th), 0.0])
        out.append(ribbon(np.array([a, b, c]), np.tile(side, (3, 1)), 0.045, "strap", np.tile(o, (3, 1)),
                          thickness=0.003, edges=False))
    return out


def knot(z, seed=0):
    """A knot of thong on the side of a handle's first tie, its two ends hanging down the barrel."""
    th = 1.85 if seed % 2 == 0 else -1.85
    c, o = on_surface(th, z, 0.0)
    prof = [(0.0, 0.0), (0.0, 0.017), (0.012, 0.021), (0.024, 0.013), (0.028, 0.0)]
    k = lathe(prof, [("flat", "lash"), ("wrap", "lash", 0.0, 0.5), ("wrap", "lash", 0.5, 1.0),
                     ("disc", "lash", 0.6, 0.0)], 6)
    side = np.array([math.cos(th), math.sin(th), 0.0])
    k = moved(k, frame(c - o * 0.004, x=side, y=np.cross(o, side), z=o))
    parts = [k]
    for d in (-1.0, 1.0):
        pts, outs = [], []
        for dth, dz in ((0.0, 0.0), (0.22, 0.012 * d), (0.45, 0.02 * d), (0.62, 0.03 * d)):
            q, oo = on_surface(th + np.sign(th) * dth, z + dz, 0.004)
            pts.append(q)
            outs.append(oo)
        parts.append(ribbon(np.array(pts), np.tile([0.0, 0.0, 1.0], (4, 1)), 0.012, "lash", np.array(outs),
                            thickness=0.002, edges=False))
    return merge(parts)


def radius_at(zz):
    """The barrel's outer radius at z (over the wrapping's turns), without the lumps."""
    if BODY[0] <= zz <= BODY[1]:
        return float(base_radius(zz)) + 0.6 * STRIP_T
    for (z0, r0), (z1, r1) in zip(PROFILE[3:6], PROFILE[4:7]):
        if z0 <= zz <= z1:
            return r0 + (r1 - r0) * (zz - z0) / max(z1 - z0, 1e-9)
    return PROFILE[5][1]


def handle(z0, z1, seed=0, lite=False):
    """A leather handle: tied round the barrel at z0 and z1, standing as an arch over its top, and
    the strap's loose end hanging down the barrel's side from the second tie. `lite`: fewer points
    and no edges (the game's build)."""
    n = 5 if lite else 6
    zz = np.linspace(z0, z1, n)
    lift = 0.085 * np.sin(np.linspace(0, math.pi, n)) ** 0.7
    r = np.array([radius_at(q) for q in zz]) + 0.009
    pts = np.stack([np.zeros(n), r + lift, zz], 1)
    side = np.tile([1.0, 0.0, 0.0], (n, 1))
    up = np.tile([0.0, 1.0, 0.0], (n, 1))
    arch = ribbon(pts, side, 0.034, "strap", up, thickness=0.009, edges=not lite)
    # the loose end: from the tie a hand's length down the side, flat on it (two faces)
    m = 2 if lite else 3
    ang = np.linspace(math.radians(15), math.radians(80), m) * (1 if seed % 2 == 0 else -1)
    zt = z1 + 0.014 + np.linspace(0.0, 0.07, m)
    rt = np.array([radius_at(min(q, BODY[1])) for q in zt]) + 0.004
    out = np.stack([np.sin(ang), np.cos(ang), np.zeros(m)], 1)       # the barrel's surface normal there
    tail = out * rt[:, None] + np.c_[np.zeros(m), np.zeros(m), zt]
    hang = ribbon(tail, np.tile([0.0, 0.0, 1.0], (m, 1)), 0.026, "strap", out, thickness=0.003, edges=False)
    return merge([arch, hang])


def lash_ring(z0, z1, extra=0.012, sides=None, lite=False):
    """A rawhide lashing round the barrel between z0 and z1, a little proud of it; `lite`: only its
    outside, a band (its ends hidden against the barrel)."""
    r0, r1 = radius_at(z0) + extra, radius_at(z1) + extra
    if lite:
        return lathe([(z0, r0), (z1, r1)], [("wrap", "lash", 0.0, 1.0)], sides, smooth_deg=SMOOTH)
    prof = [(z0, r0 * 0.9), (z0, r0), (z1, r1), (z1, r1 * 0.9)]
    return lathe(prof, [("wrap", "lash", 0.0, 0.1), ("wrap", "lash", 0.0, 1.0), ("wrap", "lash", 0.9, 1.0)], sides,
                 smooth_deg=SMOOTH)


# --------------------------------------------------------------------------------------------------
# Mounts made here (metres; the carriage's frame: ground y = 0, +z the muzzle's way)


def wheel(centre, radius, width, sides=12):
    """A solid wheel as the game's small guns have it: a disc with its spokes painted on both
    faces and an iron tyre."""
    prof = [(-width / 2, 0.0), (-width / 2, radius), (width / 2, radius), (width / 2, 0.0)]
    w = lathe(prof, [("disc", "wheelface", 0.0, 1.0), ("wrap", "tyre", 0.0, 1.0), ("disc", "wheelface", 1.0, 0.0)],
              sides, smooth_deg=10.0)
    # the lathe's axis is z: turn it to x, then place it
    return moved(w, frame(centre, x=(0, 0, -1), y=(0, 1, 0), z=(1, 0, 0)))


BED_C = 0.015          # carriage C: the cradles' wood under the barrel, over the cheeks (metres)
CRADLE_W = 0.17        # a cradle's half length across the carriage
CRADLE_T = 0.09        # its thickness along the barrel


def cradle(zc, arc=4, seed=0):
    """A cradle in the barrel's frame at zc along it: a block across the carriage whose top is hollowed
    to the barrel's underside (the barrel lies in it, a little pressed in), its foot BED_C under the
    barrel and as deep again into the cheeks it is housed in."""
    rng = np.random.default_rng(seed)
    r = radius_at(zc) * 0.97
    yt = -0.45 * r                                   # the flats each side of the hollow
    a = math.sqrt(r * r - yt * yt)
    yb = -r - 2 * BED_C
    phis = np.linspace(-math.asin(a / r), math.asin(a / r), arc + 1)
    xs = np.r_[-CRADLE_W, r * np.sin(phis), CRADLE_W]
    ys = np.r_[yt, -r * np.cos(phis), yt]
    hollow = np.r_[False, np.ones(arc + 1, bool), False]
    u0, v0 = rng.uniform(0, 0.5), rng.uniform(0, 0.8)
    uv = lambda x, y: region_uv("wood", u0 + 0.5 * (x + CRADLE_W) / (2 * CRADLE_W), v0 + (y - yb) / 0.9)  # noqa: E731
    pos, nrm, uvs, tris = [], [], [], []

    def quad(corners, normals):
        base = len(pos)
        for c, n in zip(corners, normals):
            pos.append(c)
            nrm.append(n)
            uvs.append(uv(c[0], c[1] if abs(n[2]) > 0.5 else c[2] + c[0]))
        tris.extend([(base, base + 1, base + 2), (base, base + 2, base + 3)])

    for zf, nz in ((zc + CRADLE_T / 2, 1.0), (zc - CRADLE_T / 2, -1.0)):   # its two faces across the barrel
        n = [0.0, 0.0, nz]
        for i in range(len(xs) - 1):
            quad([(xs[i], yb, zf), (xs[i + 1], yb, zf), (xs[i + 1], ys[i + 1], zf), (xs[i], ys[i], zf)], [n] * 4)
    for i in range(len(xs) - 1):                                         # its top: the flats and the hollow
        if hollow[i] and hollow[i + 1]:
            ns = [(-xs[j] / r, -ys[j] / r, 0.0) for j in (i, i + 1)]
        else:
            ns = [(0.0, 1.0, 0.0)] * 2
        quad([(xs[i], ys[i], zc - CRADLE_T / 2), (xs[i + 1], ys[i + 1], zc - CRADLE_T / 2),
              (xs[i + 1], ys[i + 1], zc + CRADLE_T / 2), (xs[i], ys[i], zc + CRADLE_T / 2)],
             [ns[0], ns[1], ns[1], ns[0]])
    for x, nx in ((-CRADLE_W, -1.0), (CRADLE_W, 1.0)):                   # its two ends
        quad([(x, yb, zc - CRADLE_T / 2), (x, yt, zc - CRADLE_T / 2), (x, yt, zc + CRADLE_T / 2),
              (x, yb, zc + CRADLE_T / 2)], [(nx, 0.0, 0.0)] * 4)
    return outward(part(pos, nrm, uvs, tris))


def tie_down(zc, arc=5):
    """A rawhide strap in the barrel's frame at zc: over the barrel's top, down both ends of its
    cradle and under it into the cheeks, holding the two together."""
    r = radius_at(zc)
    yt = -0.45 * r * 0.97
    yb = -r * 0.97 - 2 * BED_C
    x_end = CRADLE_W + 0.004
    # where the strap leaves the barrel toward the cradle's top corner: the tangent from the corner
    p = np.array([x_end, yt + 0.004])
    ang = math.atan2(p[1], p[0]) + math.acos(min(r / np.linalg.norm(p), 1.0))
    P, up = [(-x_end, yb + 0.01, zc), (-x_end, yt + 0.004, zc)], [(-1.0, 0.0, 0.0), (-1.0, 1.0, 0.0)]
    for t in np.linspace(math.pi - ang, ang, arc + 1):       # over the top, left to right, on its lumps
        q, o = on_surface(math.atan2(math.cos(t), -math.sin(t)), zc, 0.005)
        P.append((q[0], q[1], zc))
        up.append(tuple(o))
    P += [(x_end, yt + 0.004, zc), (x_end, yb + 0.01, zc)]
    up += [(1.0, 1.0, 0.0), (1.0, 0.0, 0.0)]
    return ribbon(np.array(P), np.tile([0.0, 0.0, 1.0], (len(P), 1)), 0.04, "lash", np.array(up), thickness=0.004,
                  edges=False, inner=False)


C_WHEEL_R, C_AXLE_Z, C_TRACK = 0.30, 0.22, 0.40   # wheels 60 cm across (the owner: smaller, 2026-12-01)
C_TRAIL_END = np.array([0.0, 0.0, -1.08])          # where C's trail rests on the ground


def mount_c(detail="high"):
    """Carriage C: two cheeks that run down to the ground as the trail, an axle tree, two small
    wheels, two cradles the barrel lies in, strapped to them; returns (parts, the barrel's frame in
    it). `detail` game: 10-sided wheels, the cradles' hollows and the straps in fewer pieces."""
    p = mount_c_parts(detail)
    return merge([p["body"], p["axle"], p["wheel_l"], p["wheel_r"]]), p["frame"]


def mount_c_parts(detail="high"):
    """Carriage C as the pieces that move apart in an animation: "body" (the cheeks and trail, the
    cradles and their straps), "axle" (the axle tree), "wheel_l" and "wheel_r" (-x and +x: the
    unit's left and right), with "frame" (the barrel's frame in the carriage) and "axle_centre"."""
    lite = detail == "game"
    wr, wz, track = C_WHEEL_R, C_AXLE_Z, C_TRACK
    front = np.array([0.0, wr + 0.11, 0.70])
    rear = np.array([0.0, 0.05, -1.05])
    parts = []
    for s in (-1.0, 1.0):
        parts.append(beam(front + [s * 0.12, 0, 0], rear + [s * 0.09, 0, 0], 0.07, 0.09, seed=int(3 + s)))
    across = np.array([[0, 0, 1], [0, 1, 0], [1, 0, 0]])           # a box's long axis across the carriage
    # rough wooden axle tree protruding clearly past both flat wooden board wheels
    axle_half = track + 0.095
    axle_r = 0.042
    axle_prof = [(-axle_half, 0.0), (-axle_half, axle_r * 0.86), (-axle_half + 0.015, axle_r),
                 (axle_half - 0.015, axle_r), (axle_half, axle_r * 0.86), (axle_half, 0.0)]
    axle_bands = [("disc", "end", 0.0, 1.0), ("wrap", "wood", 0.0, 0.08), ("wrap", "wood", 0.08, 0.92),
                  ("wrap", "wood", 0.92, 1.0), ("disc", "end", 1.0, 0.0)]
    axle = moved(lathe(axle_prof, axle_bands, sides=6 if lite else 8, smooth_deg=35.0),
                 frame((0, wr, wz), x=(0, 0, -1), y=(0, 1, 0), z=(1, 0, 0)))
    parts.append(box((0, 0.075, -0.97), (0.05, 0.03, 0.11), across, seed=6))
    wheels = {name: wheel((s * track, wr, wz), wr, 0.06, sides=10 if lite else 12)
              for name, s in (("wheel_l", -1.0), ("wheel_r", 1.0))}

    def beam_top(z):
        t = (z - rear[2]) / (front[2] - rear[2])
        return rear[1] + t * (front[1] - rear[1]) + 0.045

    # the barrel lies low, in two cradles housed in the cheeks, BED_C of wood under it, and strapped
    # down to them (a modder, 2026-12-01: it floated over the carriage; the owner: seated and tied,
    # not passing through the wood): it follows the cheeks' slope, the muzzle up; its breech at z_b
    zb = -0.40
    loc = [(a + b) / 2 for a, b in LASHINGS]
    lz = [zb + q for q in loc]
    y = [beam_top(z) + BED_C + 0.97 * radius_at(q) for z, q in zip(lz, loc)]
    elev = math.degrees(math.atan2(y[1] - y[0], loc[1] - loc[0]))
    e = math.radians(elev)
    breech = np.array([0.0, y[0], lz[0]]) - loc[0] * np.array([0.0, math.sin(e), math.cos(e)])
    bf = frame(breech) @ rot_x(-elev)
    held = [cradle(q, arc=4 if lite else 6, seed=7 + i) for i, q in enumerate(loc)]
    held += [tie_down(q, arc=4 if lite else 6) for q in loc]
    return {"body": merge(parts + [moved(h, bf) for h in held]), "axle": axle, **wheels, "frame": bf,
            "axle_centre": np.array([0.0, wr, wz])}


def mount_d():
    """D: the barrel on two wooden blocks, as it is kept today."""
    parts, zb = [], -0.585
    axis_y = 0.10 + radius_at(0.25) * (1 + 0.6 * LUMP)   # the rear block 10 cm high, the front one up to the taper
    for z_at, seed in ((0.25, 9), (0.92, 10)):
        h = axis_y - radius_at(z_at)
        parts.append(box((0, h / 2, zb + z_at), (0.05, h / 2, 0.15), np.array([[0, 0, 1], [0, 1, 0], [1, 0, 0]]),
                         seed=seed))
    bf = frame((0.0, axis_y, zb))
    return merge(parts), bf


# --------------------------------------------------------------------------------------------------
# The falconet's carriage (A, B): its triangles but the barrel's, turned to face +z


class Donor:
    """A carriage of the game: its mesh's triangles but those of its barrel bone, in its file units,
    turned 180 degrees so the muzzle points +z; and the frame of its barrel (breech at the origin,
    +z out of the muzzle), from the barrel's own triangles (the falconet's)."""

    def __init__(self, game, rel, axis_from=None, mesh="falconet", barrel_bone="bone_cannon"):
        from aoe3game import gr2_mesh, gr2_parts
        data = game.granny(rel)
        parts = gr2_parts.mesh_parts(data)
        p = next(q for q in parts if q["name"] == mesh)
        bones = np.array([(b or "").lower() for b in gr2_parts.triangle_bones(p)], dtype=object)
        keep = p["triangles"][bones != barrel_bone]
        turn = np.diag([-1.0, 1.0, -1.0])
        self.part = part(p["positions"] @ turn, p["normals"] @ turn, p["uvs"], keep)
        tex_name = next(n for n in gr2_mesh.read(data)["textures"] if n and "_b." not in n.lower())
        self.texture = game.texture(tex_name)
        self.tris = len(keep)
        if axis_from is None:
            bar = p["triangles"][bones == barrel_bone]
            self.barrel_points = p["positions"][np.unique(bar)] @ turn
        else:
            self.barrel_points = axis_from.barrel_points
        q = self.barrel_points
        ax0 = q[np.argmax(q[:, 2])] - q[np.argmin(q[:, 2])]
        ax0 /= np.linalg.norm(ax0)
        t = (q - q.mean(0)) @ ax0
        span = t.max() - t.min()
        lo, hi = q[t < t.min() + 0.03 * span], q[t > t.max() - 0.03 * span]
        breech, muzzle = 0.5 * (lo.min(0) + lo.max(0)), 0.5 * (hi.min(0) + hi.max(0))
        self.length = float(np.linalg.norm(muzzle - breech))
        z = (muzzle - breech) / self.length
        x = np.cross(np.array([0.0, 1.0, 0.0]), z)
        x /= np.linalg.norm(x)
        y = np.cross(z, x)
        self.radius = float(np.max(np.linalg.norm(np.cross(q - breech, z), axis=1)))
        self.barrel_frame = frame(breech, x, y, z)


# --------------------------------------------------------------------------------------------------
# Drawing: a small software renderer (smooth normals, bilinear texture, the player colour, a cast
# shadow on the ground, supersampled). Axes of the game's files: y up, +z the unit's front, +x its
# right; drawn as the game draws them (seen from the front, the unit's right is on the screen's left,
# docs/animation-rules.md)


def _sample(tex, uv):
    th, tw = tex.shape[:2]
    x = np.mod(uv[..., 0], 1.0) * tw - 0.5
    y = np.mod(uv[..., 1], 1.0) * th - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    x0m, x1m = x0 % tw, (x0 + 1) % tw
    y0m, y1m = y0 % th, (y0 + 1) % th
    t = tex.astype(np.float64)
    a = t[y0m, x0m] * (1 - fx) + t[y0m, x1m] * fx
    b = t[y1m, x0m] * (1 - fx) + t[y1m, x1m] * fx
    return a * (1 - fy) + b * fy


class Camera:
    def __init__(self, width, height, azimuth, elevation, span, centre, ss=2):
        self.w, self.h, self.ss = width * ss, height * ss, ss
        az, el = math.radians(-azimuth), math.radians(elevation)
        self.flip = np.array([-1.0, 1.0, 1.0])
        self.view = np.array([math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)])
        self.right = np.cross([0.0, 1.0, 0.0], self.view)
        self.right /= np.linalg.norm(self.right)
        self.up = np.cross(self.view, self.right)
        self.scale = self.h / span
        self.c = np.asarray(centre, np.float64) * self.flip

    def project(self, pts):
        d = np.asarray(pts, np.float64) * self.flip - self.c
        return (np.stack([self.w / 2 + (d @ self.right) * self.scale, self.h / 2 - (d @ self.up) * self.scale], 1),
                -(d @ self.view))


def _raster(cam, buf, zbuf, pts2, depth, tris, shade_fn):
    """Fill `buf` (h x w, or h x w x 3) with each triangle: with `depth`, z-tested against `zbuf` and
    coloured by shade_fn(triangle index, its corners, barycentric weights of the pixels won); without,
    set to 1 (a mask)."""
    h, w = buf.shape[:2]
    for t, tri in enumerate(tris):
        a, b, c = pts2[tri]
        x0, x1 = max(0, int(math.floor(min(a[0], b[0], c[0])))), min(w - 1, int(math.ceil(max(a[0], b[0], c[0]))))
        y0, y1 = max(0, int(math.floor(min(a[1], b[1], c[1])))), min(h - 1, int(math.ceil(max(a[1], b[1], c[1]))))
        if x0 > x1 or y0 > y1:
            continue
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        l0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        l1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        l2 = 1 - l0 - l1
        inside = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        if not inside.any():
            continue
        if depth is None:
            buf[y0:y1 + 1, x0:x1 + 1][inside] = 1.0
            continue
        z = l0 * depth[tri[0]] + l1 * depth[tri[1]] + l2 * depth[tri[2]]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        win = inside & (z < sub)
        if not win.any():
            continue
        sub[win] = z[win]
        lam = np.stack([l0[win], l1[win], l2[win]], 1)
        buf[y0:y1 + 1, x0:x1 + 1][win] = shade_fn(t, tri, lam)


def render(items, width=360, height=300, azimuth=-40.0, elevation=24.0, span=4.0, centre=(0.0, 0.8, 0.0),
           ground=True, ss=2, player=PLAYER, background=(58, 58, 60)):
    """`items`: [(positions, normals, uvs, triangles, texture RGBA or None, colour)] in the game's file
    axes. Returns an RGB uint8 image."""
    cam = Camera(width, height, azimuth, elevation, span, centre, ss)
    img = np.zeros((cam.h, cam.w, 3)) + np.asarray(background, np.float64)
    zbuf = np.full((cam.h, cam.w), np.inf)
    sun = np.array([0.45, 0.80, 0.40]) * cam.flip
    sun /= np.linalg.norm(sun)
    if ground:
        g = np.array([[-40, 0.0, -40], [40, 0.0, -40], [40, 0.0, 40], [-40, 0.0, 40]], np.float64)
        pts2, depth = cam.project(g)
        gcol = np.array([92.0, 92.0, 94.0])
        _raster(cam, img, zbuf, pts2, depth, np.array([[0, 1, 2], [0, 2, 3]]), lambda t, tri, lam: gcol)
        # the cast shadow: every item flattened on the ground along the sun
        mask = np.zeros((cam.h, cam.w))
        s = sun * cam.flip
        for pos, _n, _uv, tris, _tex, _col in items:
            p = np.asarray(pos, np.float64)
            flat = p - np.outer(p[:, 1] / s[1], s)
            fp2, _d = cam.project(flat + [0.0, 0.001, 0.0])
            _raster(cam, mask, None, fp2, None, tris, None)
        img = np.where((mask > 0)[..., None] & np.isfinite(zbuf)[..., None], img * 0.55, img)
    for pos, nrm, uv, tris, tex, col in items:
        pos = np.asarray(pos, np.float64)
        pts2, depth = cam.project(pos)
        if nrm is None:
            nrm = np.zeros_like(pos)
        n = np.asarray(nrm, np.float64) * cam.flip
        face = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]]) * cam.flip
        face /= np.maximum(np.linalg.norm(face, axis=1, keepdims=True), 1e-12)
        has_n = np.linalg.norm(n, axis=1) > 0.5
        colour = np.asarray(col, np.float64)

        def shade(t, tri, lam, n=n, face=face, uv=uv, tex=tex, colour=colour, has_n=has_n):
            if has_n[tri].all():
                nn = lam @ n[tri]
                nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
            else:
                nn = np.tile(face[t], (len(lam), 1))
            facing = nn @ cam.view
            nn = np.where((facing < 0)[:, None], -nn, nn)
            diff = np.clip(nn @ sun, 0.0, 1.0)
            rim = np.clip(nn @ cam.view, 0.0, 1.0)
            sh = 0.36 + 0.78 * diff + 0.10 * rim
            half = sun + cam.view
            half /= np.linalg.norm(half)
            spec = 38.0 * np.clip(nn @ half, 0.0, 1.0) ** 18          # a little sheen
            if tex is not None and uv is not None:
                c = _sample(tex, lam @ np.asarray(uv)[tri])
                rgb = c[:, :3]
                if c.shape[1] > 3:
                    a = (c[:, 3:4] / 255.0)
                    rgb = rgb * a + (player * (rgb / 206.0)) * (1 - a)
            else:
                rgb = np.tile(colour, (len(lam), 1))
            return np.clip(rgb * sh[:, None] + spec[:, None], 0, 255)

        _raster(cam, img, zbuf, pts2, depth, tris, shade)
    small = img.reshape(height, ss, width, ss, 3).mean((1, 3))
    return np.clip(np.round(small), 0, 255).astype(np.uint8)


def items_of(p, texture, m=np.eye(4), colour=(150, 120, 90)):
    q = moved(p, m)
    return [(q["positions"], q["normals"], q["uvs"], q["triangles"], texture, colour)]


def bounds(items):
    p = np.concatenate([np.asarray(it[0]) for it in items])
    return p.min(0), p.max(0)


def centred(items):
    """The items moved on the ground so the middle of their footprint is at the origin."""
    lo, hi = bounds(items)
    shift = np.array([(lo[0] + hi[0]) / 2, 0.0, (lo[2] + hi[2]) / 2])
    return [(np.asarray(pos) - shift,) + tuple(rest) for pos, *rest in items]


def shifted(items, d):
    return [(np.asarray(pos) + np.asarray(d, np.float64),) + tuple(rest) for pos, *rest in items]


# --------------------------------------------------------------------------------------------------
# The variants


class Build:
    def __init__(self, game=None, rustic=RUSTIC, scale=GAME_SCALE, detail="high", style="patches", sides=None):
        self.tex = atlas(style=style)
        self.detail, self.sides = detail, (SIDES if sides is None else sides)
        self.barrel = barrel(detail=detail, sides=self.sides)
        self.barrel_tris = len(self.barrel["triangles"])
        self.c_mount, self.c_frame = mount_c(detail)
        self.d_mount, self.d_frame = mount_d()
        self.falconet = self.rustic = self.gunner = None
        self.game = game
        if game is not None:
            self.falconet = Donor(game, FALCONET)
            try:
                self.rustic = Donor(game, rustic, axis_from=self.falconet)
            except (FileNotFoundError, StopIteration, KeyError, ValueError):
                self.rustic = None
            self.gunner = Gunner(game)
        # the falconet's carriage holds a barrel as long as its own: at another size the carriage is
        # scaled with it, so every mount has the same barrel
        self.falconet_scale = (self.falconet.length / LENGTH) if self.falconet else 2.0
        self.game_scale = scale
        self.real_scale = UNITS_PER_METRE

    def lash_on(self, donor, k):
        """The barrel lashed into a game carriage: its breech where the falconet's is."""
        m = donor.barrel_frame @ frame(scale=k)
        lash = merge([lash_ring(a, b, sides=self.sides, lite=self.detail == "game") for a, b in LASHINGS])
        return m, lash

    def variant(self, key, scale=None):
        """(items, triangles, title) of variant A, B, C or D, in game units, its footprint centred."""
        got = self._variant(key, scale)
        return None if got is None else (centred(got[0]), got[1], got[2])

    def _variant(self, key, scale=None):
        k = self.game_scale if scale is None else scale
        if key in ("A", "B"):
            donor = self.falconet if key == "A" else self.rustic
            if donor is None:
                return None
            f = k / self.falconet_scale
            m, lash = self.lash_on(donor, self.falconet_scale)
            m = frame(scale=f) @ m
            items = [(donor.part["positions"] * f, donor.part["normals"], donor.part["uvs"], donor.part["triangles"],
                      donor.texture, (150, 120, 90))]
            items += items_of(self.barrel, self.tex, m) + items_of(lash, self.tex, m)
            tris = donor.tris + self.barrel_tris + len(lash["triangles"])
            name = "THE FALCONET'S CARRIAGE" if key == "A" else "THE FALCONET'S CARRIAGE, RUSTIC TEXTURE"
            return items, tris, name
        s = frame(scale=k)
        if key == "C":
            items = items_of(self.c_mount, self.tex, s) + items_of(self.barrel, self.tex, s @ self.c_frame)
            return items, len(self.c_mount["triangles"]) + self.barrel_tris, "A LIGHT CARRIAGE MADE FOR IT"
        items = items_of(self.d_mount, self.tex, s) + items_of(self.barrel, self.tex, s @ self.d_frame)
        return items, len(self.d_mount["triangles"]) + self.barrel_tris, "NO CARRIAGE: ON BLOCKS, CARRIED BY HAND"


class Gunner:
    """The falconet's gunner (a man for scale), standing at the origin."""

    def __init__(self, game):
        from aoe3game import gr2_mesh, gr2_parts
        data = game.granny(FALCONET)
        p = next(q for q in gr2_parts.mesh_parts(data) if q["name"] == "gunner")
        names = gr2_mesh.read(data)["textures"]
        tex_name = next((n for n in names if n and "gunner" in n.lower() and "_b." not in n.lower()), None)
        if tex_name is None:
            mats = p["materials"]
            tex_name = next(n for n in names if n and "_b." not in n.lower())
            _ = mats
        self.texture = game.texture(tex_name)
        pos = p["positions"]
        centre = np.array([pos[:, 0].mean(), 0.0, pos[:, 2].mean()])
        self.part = part(pos - centre, p["normals"], p["uvs"], p["triangles"])
        self.height = float(pos[:, 1].max())

    def items(self, at, turn=0.0):
        return items_of(self.part, self.texture, frame(at) @ rot_y(turn))


# --------------------------------------------------------------------------------------------------
# Sheets


def _font():
    import make_gun_camel as mgc
    return mgc


def tile(items, az, el, text, w=360, h=300, span=4.6, centre=(0.0, 0.9, 0.0)):
    mgc = _font()
    return mgc.caption(render(items, w, h, az, el, span, centre), text)


def sheet(path, rows, width, head):
    from PIL import Image
    mgc = _font()
    out = [mgc.title(width, head, back=(70, 40, 20))]
    for text, tiles in rows:
        out.append(mgc.title(width, text, scale=1, back=(30, 30, 30)))
        out.append(mgc.grid(tiles, 4))
    Image.fromarray(np.concatenate(out, 0)).save(path)


def barrel_sheet(path, b):
    """The barrel alone, at its real size (metres as units), lying on the ground."""
    p = b.barrel
    it = items_of(p, b.tex, frame((0, BREECH_R, -LENGTH / 2)))
    full = dict(span=1.05, centre=(0.0, 0.12, 0.0))
    y = BREECH_R
    rows = [("THE BARREL: 1.17 M, BORE 70 MM, WRAPPED IN STRIPS; TWO LEATHER HANDLES; THE CLOTH IS THE PLAYER'S COLOUR",
             [tile(it, az, el, f"{name}", **full) for name, az, el in
              (("FRONT 3/4", -40, 22), ("LEFT", -90, 4), ("BACK 3/4", -140, 22), ("GAME CAMERA", -35, 55))]),
            ("CLOSE: THE MUZZLE, THE BREECH, A HANDLE, THE VENT AND THE BREECH BAND",
             [tile(it, 15, 12, "MUZZLE", span=0.42, centre=(0.0, y, LENGTH / 2)),
              tile(it, 165, 12, "BREECH", span=0.42, centre=(0.0, y, -LENGTH / 2)),
              tile(it, -75, 22, "HANDLE", span=0.46, centre=(0.0, y + 0.06, (HANDLES[0][0] + HANDLES[0][1]) / 2
                                                                          - LENGTH / 2)),
              tile(it, -100, 55, "VENT AND BREECH BAND", span=0.46, centre=(0.0, y, VENT - LENGTH / 2))])]
    sheet(path, rows, 4 * 360, f"LEATHER CANNON - THE BARREL ({b.barrel_tris} TRIANGLES)")


VIEWS = (("FRONT 3/4", -40, 22), ("LEFT", -90, 6), ("BACK 3/4", -140, 22), ("GAME CAMERA", -35, 55))
FRAMING = dict(span=2.9, centre=(0.0, 0.45, 0.0))


def variants_sheet(path, b):
    rows = []
    for key in "ABCD":
        got = b.variant(key)
        if got is None:
            continue
        items, tris, name = got
        rows.append((f"{key}: {name} - {tris} TRIANGLES",
                     [tile(items, az, el, f"{key} {view}", **FRAMING) for view, az, el in VIEWS]))
    sheet(path, rows, 4 * 360, f"LEATHER CANNON - FOUR MOUNTS AT THE GAME'S SIZE (X{b.game_scale:.2f}, A AND B: "
                               f"THE FALCONET'S CARRIAGE AT X{b.game_scale / b.falconet_scale:.2f})")


def falconet_items(b):
    """The stock falconet with its gunner, as the game draws its model (turned to face +z)."""
    import make_gun_camel as mgc
    turn = np.diag([-1.0, 1.0, -1.0])
    fig = mgc.Figure(b.game, b.game.granny(FALCONET))
    # gr2_mesh.read's uvs are flipped: back to the stored convention
    return [(np.asarray(pos) @ turn, None, np.stack([uv[:, 0], 1 - uv[:, 1]], 1) if uv is not None else None,
             tris, tex, col) for pos, tris, uv, tex, col in fig.items()]


def sizes_sheet(path, b):
    """Real size against game size, from the side and from the front 3/4, with the falconet's gunner
    (2.10 units, a man of 1.75 m) standing in front of the muzzle."""
    g = b.gunner
    side = dict(span=4.2, centre=(0.0, 1.05, 0.5))
    rows = []

    def with_man(items):
        if g is None:
            return items
        lo, hi = bounds(items)
        return items + g.items((-0.35, 0.0, hi[2] + 0.55), 180.0)

    for key in "CD":
        tiles = []
        for label, k in (("REAL SIZE", b.real_scale), ("GAME SIZE", b.game_scale)):
            items = with_man(b.variant(key, k)[0])
            tiles.append(tile(items, -90, 4, f"{key} {label} (X{k:.2f}) - SIDE", **side))
        for label, k in (("REAL SIZE", b.real_scale), ("GAME SIZE", b.game_scale)):
            items = with_man(b.variant(key, k)[0])
            tiles.append(tile(items, -40, 18, f"{key} {label} - FRONT 3/4", **side))
        rows.append((f"{key}: REAL SIZE (1.17 M AGAINST A MAN OF 1.75 M) OR GAME SIZE (X{b.game_scale:.2f}, "
                     f"THE FALCONET'S BARREL WOULD BE X{b.falconet_scale:.2f})",
                     tiles))
    if b.falconet is not None:
        ref = centred(falconet_items(b))
        a = with_man(b.variant("A")[0])
        rows.append(("FOR COMPARISON: THE STOCK FALCONET WITH ITS GUNNER, AND A AT THE GAME'S SIZE",
                     [tile(ref, -90, 4, "FALCONET - SIDE", **side), tile(a, -90, 4, "A - SIDE", **side),
                      tile(ref, -40, 18, "FALCONET - FRONT 3/4", **side), tile(a, -40, 18, "A - FRONT 3/4", **side)]))
    sheet(path, rows, 4 * 360, "LEATHER CANNON - SIZES")


def texture_sheet(path, b):
    from PIL import Image
    mgc = _font()
    img = b.tex[..., :3].astype(np.float64)
    a = b.tex[..., 3:4] / 255.0
    img = img * a + PLAYER * (img / 206.0) * (1 - a)
    img = np.clip(img, 0, 255).astype(np.uint8)
    big = np.repeat(np.repeat(img, 2, 0), 2, 1)
    import bitfont
    for name, (x, y, w, h) in REGIONS.items():
        bitfont.draw(big, name.upper(), 2 * x + 4, 2 * y + 4, (255, 255, 255), scale=1, shadow=(0, 0, 0))
    out = np.concatenate([mgc.title(big.shape[1], "LEATHER CANNON - TEXTURE 512 X 512 (SHOWN AT 2X)", back=(70, 40, 20)),
                          big], 0)
    Image.fromarray(out).save(path)


def turn_gif(path, items, frames=36, w=400, h=320, el=24.0, span=3.2, centre=(0.0, 0.55, 0.0)):
    from PIL import Image
    pics = [Image.fromarray(render(items, w, h, -40 + i * 360.0 / frames, el, span, centre, ss=2))
            for i in range(frames)]
    pics[0].save(path, save_all=True, append_images=pics[1:], duration=90, loop=0, optimize=True)


# --------------------------------------------------------------------------------------------------
# A page to turn them in 3D


def _png_b64(rgba):
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(rgba).save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def viewer(path, b, vendor):
    """viewer.html: the four variants at the game's size, three.js inlined (MIT), a turn by drag."""
    textures, models = {}, {}

    def tex_id(t):
        key = id(t)
        if key not in textures:
            textures[key] = ("t%d" % len(textures), _png_b64(t if t.shape[2] == 4 else
                                                              np.dstack([t, np.full(t.shape[:2], 255, np.uint8)])))
        return textures[key][0]

    for key in "ABCD":
        got = b.variant(key)
        if got is None:
            continue
        items, tris, name = got
        meshes = []
        for pos, nrm, uv, tri, tex, _col in items:
            pos = np.asarray(pos)
            nrm = np.zeros_like(pos) if nrm is None else np.asarray(nrm)
            meshes.append({"p": np.round(pos * np.array([-1, 1, 1]), 4).ravel().tolist(),
                           "n": np.round(nrm * np.array([-1, 1, 1]), 3).ravel().tolist(),
                           "uv": np.round(np.asarray(uv), 5).ravel().tolist(),
                           "i": np.asarray(tri)[:, ::-1].ravel().tolist(), "t": tex_id(tex)})
        models[key] = {"name": f"{key}: {name.capitalize()} ({tris} triangles)", "meshes": meshes}
    with open(os.path.join(vendor, "three.module.min.js"), encoding="utf-8") as f:
        three = f.read()
    with open(os.path.join(vendor, "OrbitControls.js"), encoding="utf-8") as f:
        orbit = f.read()
    with open(os.path.join(vendor, "LICENSE-three.txt"), encoding="utf-8") as f:
        licence = f.read()
    data = {"models": models, "textures": {v[0]: v[1] for v in textures.values()},
            "player": PLAYER.tolist()}
    page = VIEWER.replace("__DATA__", json.dumps(data)).replace("__LICENCE__", licence.replace("--", "- -"))
    page = page.replace("__THREE__", three.replace("</script", "<\\/script"))
    page = page.replace("__ORBIT__", orbit.replace("</script", "<\\/script"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)


VIEWER = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Leather cannon - preview</title>
<!-- three.js 0.160.0 and its OrbitControls, inlined: __LICENCE__ -->
<style>
 html,body{margin:0;height:100%;background:#3a3a3c;font:15px system-ui,sans-serif;color:#222}
 #bar{position:fixed;top:0;left:0;right:0;display:flex;flex-wrap:wrap;gap:6px;padding:8px;background:#2a2016ee}
 #bar button{flex:1 1 0;min-width:44px;padding:10px 6px;border:0;border-radius:6px;background:#5b4630;color:#fff;font-size:16px}
 #bar button.on{background:#c98f3c;color:#1b1208}
 #name{position:fixed;bottom:0;left:0;right:0;padding:8px 10px;background:#2a2016dd;color:#fff;text-align:center}
 canvas{display:block}
</style></head><body>
<div id="bar"></div><div id="name"></div>
<script type="text/plain" id="three-src">__THREE__</script>
<script type="text/plain" id="orbit-src">__ORBIT__</script>
<script type="application/json" id="data">__DATA__</script>
<script type="module">
const src = id => document.getElementById(id).textContent;
const threeUrl = URL.createObjectURL(new Blob([src('three-src')], {type: 'text/javascript'}));
const THREE = await import(threeUrl);
// the addon imports three by its file name ('./three.module.min.js', or 'three'): point it at the blob
const orbitCode = src('orbit-src').replace(/from\s+['"](?:three|\.\/three\.module(?:\.min)?\.js)['"]/g,
                                           `from '${threeUrl}'`);
const {OrbitControls} = await import(URL.createObjectURL(new Blob([orbitCode], {type: 'text/javascript'})));
const data = JSON.parse(src('data'));
const renderer = new THREE.WebGLRenderer({antialias: true});
renderer.setPixelRatio(window.devicePixelRatio);
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x3a3a3c);
const camera = new THREE.PerspectiveCamera(30, 1, 0.05, 100);
camera.position.set(4.5, 3.4, 5.5);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 0.8, 0);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8060, 1.4));
const sun = new THREE.DirectionalLight(0xffffff, 2.2);
sun.position.set(-4.5, 8, 4);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, {left: -4, right: 4, top: 4, bottom: -4});
scene.add(sun);
const ground = new THREE.Mesh(new THREE.CircleGeometry(12, 48), new THREE.MeshLambertMaterial({color: 0x5c5c5e}));
ground.rotation.x = -Math.PI / 2;
ground.receiveShadow = true;
scene.add(ground);
// the shader works in linear colour: the player colour and the mask's grey (206) linearised
const player = new THREE.Vector3(...data.player.map(v => Math.pow(v / 255, 2.2)));
const loader = new THREE.TextureLoader();
const mats = {};
for (const [id, b64] of Object.entries(data.textures)) {
  const tex = loader.load('data:image/png;base64,' + b64);
  tex.flipY = false;
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  const m = new THREE.MeshLambertMaterial({map: tex});
  m.onBeforeCompile = s => {
    s.uniforms.uPlayer = {value: player};
    s.fragmentShader = 'uniform vec3 uPlayer;\n' + s.fragmentShader.replace('#include <map_fragment>',
      `vec4 texel = texture2D(map, vMapUv);
       vec3 rgb = mix(uPlayer * (texel.rgb / 0.625), texel.rgb, texel.a);
       diffuseColor.rgb *= rgb;`);
  };
  mats[id] = m;
}
const groups = {};
for (const [key, model] of Object.entries(data.models)) {
  const g = new THREE.Group();
  for (const m of model.meshes) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(m.p, 3));
    geo.setAttribute('normal', new THREE.Float32BufferAttribute(m.n, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(m.uv, 2));
    geo.setIndex(m.i);
    const mesh = new THREE.Mesh(geo, mats[m.t]);
    mesh.castShadow = true;
    g.add(mesh);
  }
  g.visible = false;
  scene.add(g);
  groups[key] = g;
}
const bar = document.getElementById('bar');
const show = key => {
  for (const [k, g] of Object.entries(groups)) g.visible = (k === key);
  for (const b of bar.children) b.classList.toggle('on', b.dataset.k === key);
  document.getElementById('name').textContent = data.models[key].name;
};
for (const key of Object.keys(groups)) {
  const b = document.createElement('button');
  b.textContent = key;
  b.dataset.k = key;
  b.onclick = () => show(key);
  bar.appendChild(b);
}
show(Object.keys(groups)[0]);
const resize = () => {
  renderer.setSize(window.innerWidth, window.innerHeight);
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
};
window.addEventListener('resize', resize);
resize();
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
</script></body></html>
"""


# --------------------------------------------------------------------------------------------------


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True, help="a game copy to read (the falconet; a mod's rustic carriage)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--granny-helper", default=os.path.join(HERE, "granny_recompress.exe"))
    ap.add_argument("--rustic", default=RUSTIC, help="the model of variant B's carriage")
    ap.add_argument("--style", choices=STYLES, default="patches",
                    help="over the turns: patches sewn on, or strips woven along the barrel")
    ap.add_argument("--detail", choices=DETAILS, default="high",
                    help="high: the turns stepped in the outline, loose ends, knots; low: smooth lumpy rings; "
                         "game: as few triangles as reads at the game's distance")
    ap.add_argument("--sides", type=int, default=SIDES, help=f"round the barrel (default {SIDES}; 8 or 6 for the game)")
    ap.add_argument("--scale", type=float, default=GAME_SCALE,
                    help=f"the game's size, units a metre (default {GAME_SCALE}; real {UNITS_PER_METRE:.2f})")
    ap.add_argument("--no-gifs", action="store_true")
    ap.add_argument("--no-viewer", action="store_true")
    a = ap.parse_args(argv)
    from aoe3game.deploy import RefusedPath, refuse_steam
    try:
        refuse_steam(a.out)
    except RefusedPath as e:
        sys.exit(f"make_leather_cannon: {e}")
    os.makedirs(a.out, exist_ok=True)
    import make_gun_camel as mgc
    game = mgc.Game(a.game, a.granny_helper, tempfile.mkdtemp(prefix="leathercannon-"))
    if a.sides < 5:
        sys.exit("make_leather_cannon: --sides must be 5 or more")
    b = Build(game, a.rustic, a.scale, a.detail, a.style, a.sides)
    texture_sheet(os.path.join(a.out, "texture.png"), b)
    barrel_sheet(os.path.join(a.out, "barrel.png"), b)
    variants_sheet(os.path.join(a.out, "variants.png"), b)
    sizes_sheet(os.path.join(a.out, "sizes.png"), b)
    lines = [f"barrel: {b.barrel_tris} triangles, {LENGTH} m, bore {BORE * 1000:.0f} mm, {b.sides} sides, "
             f"detail {b.detail}, shaded smooth",
             f"real size: x{b.real_scale:.3f} units a metre (a man of {MAN} m is 2.10 units)",
             f"game size: x{b.game_scale:.3f} (the falconet's barrel, {b.falconet.length:.2f} units, would be "
             f"x{b.falconet_scale:.3f}; A and B: its carriage at x{b.game_scale / b.falconet_scale:.3f})"
             if b.falconet else "game size: no falconet read"]
    for key in "ABCD":
        got = b.variant(key)
        if got is not None:
            lines.append(f"{key}: {got[1]} triangles - {got[2].lower()}")
            if not a.no_gifs:
                turn_gif(os.path.join(a.out, f"turn-{key}.gif"), got[0])
    if not a.no_viewer:
        viewer(os.path.join(a.out, "viewer.html"), b, os.path.join(os.path.dirname(HERE), "studio", "web", "vendor"))
    with open(os.path.join(a.out, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
