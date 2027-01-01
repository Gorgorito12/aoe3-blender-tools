# SPDX-License-Identifier: GPL-3.0-or-later
"""The castle's texture, laid out from pieces of the original game's own textures (needs numpy and Pillow, not Blender).

`base` cuts stones, plaster, planks, doors, bricks, moss and runs of water out of the textures named in SOURCES, which it reads from the
copy of the game that it is given, and lays them on the sheet of atlas.py at twice its size. The castle is whole, as it is since its
restoration: small brown stones in cream lime, the lime nearly as wide as the stones, smooth domes, arches of reddish brick, dark wooden
doors and balconies. It stands in a humid land: damp rises from the ground, the rain leaves its runs under the courses, and there is moss
in a few places. `finish` takes the sheet (painted over by a LoRA or not) down to the game's size. Nothing of the game is kept in the
repository."""
import math

import numpy as np
from PIL import Image, ImageFilter

import atlas as A
import model as M
import props as P

K = 2                                       # the sheet is laid out, and painted, at K times its size
B = "buildings\\"
SOURCES = {"fort": B + r"fort\med_fort.ddt", "brick": B + r"fort\east_fort.ddt", "small": B + r"town_center\med\age_3\med_tc_age3.ddt", "slabs": B + r"wonders\agra_fort\agra_fort.ddt",
           "moss": B + r"spc\inca_outpost\spc_inca_outpost.ddt", "damp": B + r"wall\wall_stone_gate.ddt"}
RUBBLE = [(112, 110, 332, 152), (100, 256, 126, 440), (28, 256, 62, 420), (134, 250, 158, 440)]                # the Mediterranean fort's stone walls
PLASTER = [(222, 322, 322, 364), (360, 334, 464, 366), (262, 186, 318, 236)]
PLANKS = (206, 436, 510, 508)
DOOR = (183, 234, 219, 294)
SLABS = (160, 4, 216, 74)                                          # the Agra Fort's paving
BRICK = (222, 300, 272, 500)                                       # of the Russian fort's tower
MOSSY = (16, 40, 102, 104)                                         # the mossy top of a stone of the jungle outpost
RUNS = (6, 184, 142, 246)                                          # the Agra Fort's spouts and the water's way under them
CHANNEL = (19, 106, 28, 250)                                       # the stone wall's upright slot, between its two edges
STONE, MORTAR, PLAIN, TRIM = (202, 174, 146), (217, 191, 164), (214, 190, 164), (222, 200, 177)          # the restored walls' cream, a little pink
STONES = np.array([(182, 150, 119), (165, 134, 106), (194, 164, 134), (154, 129, 108), (174, 147, 122), (186, 146, 111), (200, 173, 145)], np.float32)
DAMP, MOSS = np.array((.76, .78, .67), np.float32), np.array((99, 107, 60), np.float32)
BRICKS, WOOD, DARK, FLOOR = (152, 92, 68), (77, 53, 38), (57, 38, 28), (176, 152, 126)
STEP = (200, 175, 149)
IRON = (70, 72, 78)
SHADE = np.array((38, 31, 27), np.float32)
WALL = .40                                  # how much of the layout stays under the LoRA's paint: of the walls, whose stones are small for it
KEEP = {"iron": .9, "window": .5, "entry": .5, "portal": .45, "hood": .45, "merlon": .5, "coping": .55, "door": .5, "steps": .7, "bell": .5, "boards": .5, "flight": .6, "stairs": .65,
        "head_door": .5, "front": WALL, "back": WALL, "stair": WALL, "round": WALL, "tall_a": WALL, "tall_b": WALL, "rim": WALL, "rubble": WALL, "gate": WALL, "block": WALL}
S = {}


def load(copy):
    """The textures of SOURCES from an open copy of the game (hc_scene.Copy)."""
    for name, key in SOURCES.items():
        a = np.asarray(copy.image(key))
        S[name] = a.astype(np.float32) * (1.0 if a.dtype == np.uint8 else 255.0)


# ------------------------------------------------------------------------------------------------------------------ small tools

def lum(a): return a[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)


def size(a, w, h):
    w, h = max(1, round(w)), max(1, round(h))
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return np.asarray(im.resize((w, h), Image.BOX if w * 2 <= a.shape[1] and h * 2 <= a.shape[0] else Image.BICUBIC), np.float32)


def cut(name, x0, y0, x1, y1, k=K):
    a = S[name][y0:y1, x0:x1, :3]
    return size(a, (x1 - x0) * k, (y1 - y0) * k)


def cloud(rng, w, h, step, step_y=None):
    """Slow noise from -1 to 1."""
    n = rng.random((max(2, round(h / (step_y or step))) + 2, max(2, round(w / step)) + 2))
    return (np.asarray(Image.fromarray((n * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC), np.float32) / 255 - .5) * 2


def smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def blur(a, r):
    return np.asarray(Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255


def toned(a, colour, keep=.5, force=1.0):
    """The piece with its middle moved to `colour`; keep: how much of its own changes of colour stay, force: of its light and dark."""
    mid = np.median(a.reshape(-1, 3), 0)
    c = np.asarray(colour, np.float32)
    own, grey = a * (c / np.maximum(mid, 1)), lum(a)[..., None] / max(float(lum(mid[None])[0]), 1) * c
    out = own * keep + grey * (1 - keep)
    return c + (out - c) * force


def quilt(rng, name, boxes, w, h, k=K, big=(26, 48)):
    """w x h points filled with pieces taken here and there from the boxes, their seams ragged and soft."""
    out, full, soft, y = np.zeros((h, w, 3), np.float32), np.zeros((h, w), bool), 10, 0
    area = np.array([(x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in boxes], float)
    while y < h:
        x, row = 0, 10 ** 6
        while x < w:
            x0, y0, x1, y1 = boxes[rng.choice(len(boxes), p=area / area.sum())]
            pw, ph = min(x1 - x0, rng.integers(*big)), min(y1 - y0, rng.integers(*big))
            u, v = rng.integers(x0, x1 - pw + 1), rng.integers(y0, y1 - ph + 1)
            a = cut(name, u, v, u + pw, v + ph, k)
            if rng.random() < .5:
                a = a[:, ::-1]
            X, Y = max(0, x - soft), max(0, y - soft)
            a = a[:h - Y, :w - X]
            ah, aw = a.shape[:2]
            yy, xx = np.mgrid[0:ah, 0:aw]
            edge = np.minimum(np.where(X > 0, xx, 99), np.where(Y > 0, yy, 99)) + cloud(rng, aw, ah, 6) * 5
            m = np.where(full[Y:Y + ah, X:X + aw], smooth(edge, 1, 9), 1)[..., None]
            out[Y:Y + ah, X:X + aw] = out[Y:Y + ah, X:X + aw] * (1 - m) + a * m
            full[Y:Y + ah, X:X + aw] = True
            x, row = X + aw, min(row, Y + ah)
        y = row
    return out


class Canvas:
    """One region while it is painted, in metres from its lower left corner: its picture, and how much of it stays under the LoRA's paint."""

    def __init__(self, name):
        self.name = name
        _, _, w, h = A.REGIONS[name]
        self.w, self.h = w * K, h * K
        self.wide, self.high = A.SIZES[name]
        self.kx, self.ky = self.w / self.wide, self.h / self.high
        self.a = np.zeros((self.h, self.w, 3), np.float32)
        self.keep = np.full((self.h, self.w), KEEP.get(name.split()[0], .28), np.float32)
        self.rng = np.random.default_rng(sum(ord(c) * (i + 3) for i, c in enumerate(name)))
        yy, xx = np.mgrid[0:self.h, 0:self.w].astype(np.float32) + .5
        self.X, self.Y = xx / self.kx, self.high - yy / self.ky

    def put(self, a, m=1.0):
        m = np.broadcast_to(np.asarray(m, np.float32), self.a.shape[:2])[..., None]
        self.a = self.a * (1 - m) + np.asarray(a, np.float32) * m

    def shade(self, k, m=1.0):
        """Times k where m is 1."""
        self.a *= (1 + (np.asarray(k, np.float32) - 1) * np.asarray(m, np.float32))[..., None] if np.ndim(k) or np.ndim(m) else 1 + (k - 1) * m

    def box(self, x0, y0, x1, y1, soft=.03):
        """1 inside, metres."""
        return smooth(self.X, x0 - soft, x0 + soft) * (1 - smooth(self.X, x1 - soft, x1 + soft)) * smooth(self.Y, y0 - soft, y0 + soft) * (1 - smooth(self.Y, y1 - soft, y1 + soft))


# ------------------------------------------------------------------------------------------------------------------ materials

def rubble(c, high=.37, wide=.66, lime=.40):
    """Small field stones laid in rough rows in lime that is nearly as thick as they are. Their faces are the grain of the Mediterranean
    fort's stone wall; each has its own colour, a lit upper edge and a dark lower one. high, wide: of a stone with its lime, in metres;
    lime: how much of `high` is lime."""
    row, rng = high * 1.0, c.rng
    nx, ny = int(c.wide / wide) + 6, int(c.high / row) + 6
    at = rng.random((ny, nx, 8), np.float32)
    X = c.X + cloud(rng, c.w, c.h, 9) * .07 + cloud(rng, c.w, c.h, 5) * .03
    Y = c.Y + cloud(rng, c.w, c.h, 8) * .06 + cloud(rng, c.w, c.h, 5) * .025 + cloud(rng, c.w, c.h, 60, 40) * .12
    j0 = np.floor(Y / row).astype(int)
    best, own, lit = np.full(c.X.shape, -9, np.float32), np.zeros(c.X.shape, int), np.zeros(c.X.shape, np.float32)
    for dj in (-1, 0, 1):
        j = np.clip(j0 + dj + 2, 0, ny - 1)
        i0 = np.floor(X / wide - (j % 2) * .5 + at[j, 0, 5]).astype(int)
        for di in (-1, 0, 1):
            i = np.clip(i0 + di + 2, 0, nx - 1)
            q = at[j, i]
            x = (i - 2 + .5 + (j % 2) * .5 - at[j, 0, 5] + (q[..., 0] - .5) * .34) * wide
            y = (j - 2 + .5 + (q[..., 1] - .5) * .30) * row
            a, b = wide * (.20 + .28 * q[..., 2]), row * (1 - lime) * (.38 + .34 * q[..., 3])
            u, v = (X - x) / a, (Y - y - (q[..., 4] - .5) * .50 * (X - x)) / b
            u = u * (1 + (q[..., 6] - .5) * .5 * v)                # narrower above or below, and from nearly round to squared
            e = 1.7 + 3.2 * q[..., 7]
            d = (1 - (np.abs(u) ** e + np.abs(v) ** e) ** (1 / e)) * np.minimum(a, b)
            new = d > best
            best, own, lit = np.where(new, d, best), np.where(new, j * nx + i, own), np.where(new, v, lit)
    stone = smooth(best, -.018, .022)
    grain = lum(quilt(rng, "fort", RUBBLE, c.w, c.h, 2.2, (40, 70)))
    grain = np.clip(grain / np.maximum(blur(grain / 255, 9) * 255, 20), .6, 1.45)
    tone = np.random.default_rng(11).random((8192, 2))[own % 8192]
    face = STONES[(tone[..., 0] * len(STONES)).astype(int)] * (.86 + .30 * tone[..., 1])[..., None]
    face = face * ((1 + (grain - 1) * .55) * (1.0 + .15 * np.clip(lit, -1, 1)))[..., None]
    face = face * (1 - .20 * (1 - smooth(best, .0, .05)))[..., None]
    bed = np.array(MORTAR, np.float32) * (1 + (grain - 1) * .20 + cloud(rng, c.w, c.h, 12) * .05)[..., None]
    shade = smooth(best, -.085, -.01) * (1 - stone) * np.clip(-lit, 0, 1)                   # a stone stands out a little: its shade on the lime
    c.put(bed * (1 - .26 * shade)[..., None] * (1 - stone[..., None]) + face * stone[..., None])
    c.shade(1 + cloud(c.rng, c.w, c.h, 70, 50) * .05 + cloud(c.rng, c.w, c.h, 22, 26) * .04)


def damp(c, m):
    """Wet stone: darker and a little green."""
    c.a *= 1 - np.asarray(m, np.float32)[..., None] * (1 - DAMP)


def rising(c, high=1.5, deep=.65):
    """Damp from the ground up, its edge ragged, with a little moss in its lowest part."""
    edge = high * (1 + .55 * cloud(c.rng, c.w, c.h, 34 * K / 2, 9999))
    damp(c, deep * (1 - smooth(c.Y, edge * .35, edge)))
    moss(c, (1 - smooth(c.Y, .15, high * .55)) * .8, .46)


def runs(c, y, deep=.42, long=2.2, few=.66):
    """Where the rain comes down the wall from a course at height y: streaks of several lengths, as under the Agra Fort's spouts."""
    n = max(4, int(c.wide / .17))
    k, r = c.rng.random(n + 1), c.rng.random(n + 1)
    x = np.linspace(0, n, c.w)
    k, r = np.interp(x, np.arange(n + 1), k)[None], np.interp(x, np.arange(n + 1), r)[None]
    d = y - c.Y
    damp(c, deep * smooth(k, few, few + .22) * (d > 0) * np.exp(-np.maximum(d, 0) / (long * (.25 + r))))


def moss(c, where, much=.5):
    """Cushions of moss, the jungle outpost's own, where `where` (0 to 1) lets them; much: how much of that place they cover."""
    x0, y0, x1, y1 = MOSSY
    a = size(S["moss"][y0:y1, x0:x1, :3], (x1 - x0) * K, (y1 - y0) * K)
    a = np.tile(a, (c.h // a.shape[0] + 1, c.w // a.shape[1] + 1, 1))[:c.h, :c.w]
    l = lum(a)
    a = MOSS * (l / np.median(l))[..., None] ** .8
    n = cloud(c.rng, c.w, c.h, 16) * .55 + cloud(c.rng, c.w, c.h, 6) * .45
    m = smooth(n, .9 - 1.5 * much, 1.15 - 1.5 * much) * np.asarray(where, np.float32)
    m = np.clip(m, 0, 1)
    c.put(a * (.9 + .2 * smooth(n, .2, .8))[..., None], m * .85)
    c.keep = np.maximum(c.keep, m * .72)                           # a LoRA would wash it out


def spot(c, x, y, rx, ry):
    """1 in the middle of an oval place, 0 outside it."""
    return np.clip(1.3 * (1 - np.hypot((c.X - x) / rx, (c.Y - y) / ry)), 0, 1)


def plaster(c, colour=PLAIN, m=1.0, force=.55):
    a = quilt(c.rng, "fort", PLASTER, c.w, c.h)
    l = blur(lum(a) / 255, 9) * 255
    a *= (1 - .9 * (l / l.mean() - 1))[..., None]
    c.put(toned(a, colour, .25, force), m)


def course(c, y, high=.34, colour=TRIM, out=1.0):
    """A string course: a pale moulding, lit above, with its shade on the wall under it."""
    m = c.box(-9, y - high / 2, 99, y + high / 2, .02)
    c.put(np.array(colour, np.float32) * (1 + cloud(c.rng, c.w, c.h, 26, 8) * .06)[..., None], m * .88)
    c.shade(1.10, c.box(-9, y + high * .2, 99, y + high / 2, .02))
    c.shade(.84, c.box(-9, y - high / 2, 99, y - high * .22, .02))
    d = y - high / 2 - c.Y
    c.shade(1 - .34 * out * np.exp(-np.maximum(d, 0) / .32), d > 0)


def under(c, y, deep=.35, reach=.9):
    """The soft shade below something that stands out at height y."""
    d = y - c.Y
    c.shade(1 - deep * np.exp(-np.maximum(d, 0) / reach), (d > 0) * 1.0)


def foot(c, deep=.34, reach=1.1):
    """Darker and a little browner where the wall meets the ground."""
    k = np.exp(-c.Y / reach) * deep
    c.a *= 1 - k[..., None] * np.array((.9, 1.0, 1.12), np.float32)


def corners(c, deep=.36, reach=.9):
    """The shade where the round towers meet the wall."""
    d = np.minimum(c.X, c.wide - c.X) - .45
    c.shade(1 - deep * np.exp(-np.maximum(d, 0) / reach))


def arched(c, x, foot_, w, h, grow=0.0):
    """How far inside a round-headed opening each point is, in metres: below 0 outside. x: its middle."""
    r = w / 2 + grow
    u, v = np.abs(c.X - x), c.Y - foot_
    spring = h - w / 2
    side = np.minimum(r - u, v + grow)
    return np.where(v > spring, r - np.hypot(u, v - spring), side)


def voussoirs(c, x, foot_, w, h, ring, colour=BRICKS, legs=0.0):
    """A ring of bricks round the head of an opening, each laid towards its middle; legs: how far down the sides it goes on."""
    d = arched(c, x, foot_, w, h)
    m = smooth(d, -ring - .03, -ring + .02) * (1 - smooth(d, -.02, .03))
    v = c.Y - foot_ - (h - w / 2)
    m = m * smooth(v, -legs - .02, -legs + .02)
    a = np.arctan2(v, c.X - x)
    n = max(7, round(math.pi * (w / 2 + ring / 2) / .21))          # bricks in the half circle
    s = np.where(v > 0, a / math.pi * n, v / .21)
    i = np.floor(s)
    f = s - i
    tone = np.random.default_rng(7).random(4096)[(i.astype(int) * 7 + (c.X > x) * 131) % 4096]
    x0, y0, x1, y1 = BRICK
    src = size(S["brick"][y0:y1, x0:x1, :3], c.w, c.h)
    grain = lum(src) / max(float(np.median(lum(src))), 1)
    b = np.array(colour, np.float32) * (.86 + .28 * tone)[..., None] * (1 + (np.clip(grain, .7, 1.3) - 1) * .25)[..., None]
    joint = np.minimum(f, 1 - f) < .13
    b = np.where(joint[..., None], np.array(MORTAR, np.float32) * .92, b)
    shade = smooth(d, -ring - .22, -ring) * (1 - smooth(d, -ring, -ring + .04)) * smooth(v, -legs - .1, -legs)
    c.shade(.86, shade)
    c.put(b, m * .92)


def leaf(c, x, foot_, w, h):
    """The fort's own plank door, dark, in two leaves with a fanlight of boards over them."""
    d = arched(c, x, foot_, w, h)
    m = smooth(d, -.01, .05)
    x0, y0, x1, y1 = DOOR
    src = S["fort"][y0:y1, x0:x1, :3]
    u = np.clip((c.X - x + w / 2) / w, 0, .999)
    v = np.clip((c.Y - foot_) / h, 0, .999)
    half = np.where(u < .5, u * 2, (1 - u) * 2)
    big = size(src, 72, 240)
    a = big[((1 - v) * 239).astype(int), (half * 71).astype(int)]
    a = toned(a, DARK if h < 2.7 else WOOD, .35, .85)
    c.put(a, m)
    spring = h - w / 2
    for lo, hi in ((.10, .44), (.50, .90)):                        # a sunk panel in each leaf
        for s in (-1, 1):
            p = c.box(x + s * w * .25 - w * .16, foot_ + spring * lo, x + s * w * .25 + w * .16, foot_ + spring * hi, .03)
            q = c.box(x + s * w * .25 - w * .11, foot_ + spring * lo + .09, x + s * w * .25 + w * .11, foot_ + spring * hi - .09, .03)
            c.shade(.72, p * (1 - q))
            c.shade(1.12, q)
    c.shade(.42, c.box(x - .035, foot_, x + .035, foot_ + spring, .02) * m)
    c.shade(.55, c.box(x - w / 2, foot_ + spring - .05, x + w / 2, foot_ + spring + .05, .02) * m)
    c.shade(.50, (1 - smooth(d, .03, .17)) * m)                    # deep in the wall
    under_ = np.clip((c.Y - foot_ - h + .9) / .9, 0, 1)
    c.shade(1 - .35 * under_, m)


def glass(c, x, foot_, w, h):
    """A dark window with a wooden cross."""
    d = arched(c, x, foot_, w, h)
    m = smooth(d, -.01, .05)
    c.put(SHADE * (1.0 + .5 * np.clip((c.Y - foot_) / h, 0, 1))[..., None] + np.array((6, 8, 14), np.float32), m)
    if w > .8:
        bar = np.maximum(c.box(x - .05, foot_, x + .05, foot_ + h, .02), c.box(x - w, foot_ + h * .46, x + w, foot_ + h * .46 + .1, .02))
        c.put(np.array(WOOD, np.float32), bar * m * smooth(d, .02, .08))
    c.shade(.55, (1 - smooth(d, .03, .14)) * m)


def border(c, w, kind):
    """How wide the dressed stone beside an opening and the bricks over it are: no wider than a region that stands before a wall."""
    room = c.wide / 2 - w / 2 - .11 if c.name.split()[0] in OPENING else 9
    return tuple(min(room, v) for v in ((.26, .44) if kind == "door" else (.16, .28)))


def opening(c, x, foot_, w, h, kind):
    """A door or window: pale dressed stone beside it, bricks over it, what is in it."""
    door = kind == "door"
    jamb, ring = border(c, w, kind)
    d = arched(c, x, foot_, w, h)
    v = c.Y - foot_
    m = smooth(d, -jamb - .03, -jamb + .02) * (1 - smooth(d, -.02, .03)) * smooth(v, -.02, .03) * (v < h - w / 2)
    block = (np.floor(v / .42) + (c.X > x)) % 2
    c.put(np.array(TRIM, np.float32) * (.95 + .07 * block)[..., None], m * .9)
    c.shade(.80, m * (np.abs((v / .42) % 1 - .5) > .44))
    voussoirs(c, x, foot_, w, h, ring)
    (leaf if door else glass)(c, x, foot_, w, h)
    if not door or foot_ > 1:                                      # a sill
        s = c.box(x - w / 2 - jamb, foot_ - .16, x + w / 2 + jamb, foot_ + .02, .02)
        c.put(np.array(TRIM, np.float32), s * .9)
        under(c, foot_ - .16, .25, .2) if False else c.shade(.80, c.box(x - w / 2 - jamb, foot_ - .34, x + w / 2 + jamb, foot_ - .17, .05))
    c.keep = np.maximum(c.keep, smooth(d, -.5, -.35) * .5)


# ------------------------------------------------------------------------------------------------------------------ the regions

def wall(c):
    """A side of the keep: what OPENINGS says, the courses at the two floors, the shade of the balconies, damp and moss."""
    rubble(c)
    foot(c, .22)
    here = [(at, z, w, h, k) for n, at, z, w, h, k in M.OPENINGS if n == c.name and z < M.CORNICE]
    at_ = {"front": lambda a: a + M.X - M.IN, "back": lambda a: M.X - M.IN - a, "stair": lambda a: M.Y - M.IN - a}[c.name]
    rising(c)
    runs(c, M.FLOOR - .3)
    runs(c, M.CORNICE - .2)
    for x, y, rx, ry in {"front": ((1.2, 5.2, 2.2, 1.6), (13.9, 12.6, 2.4, 2.0)), "back": ((8.3, 12.9, 2.0, 1.6),), "stair": ((1.5, 12.9, 2.4, 1.7), (14.3, 5.0, 2.0, 2.4))}[c.name]:
        damp(c, .55 * spot(c, x, y, rx * 1.4, ry * 1.4))
        moss(c, spot(c, x, y, rx, ry), .52)
    course(c, M.FLOOR - .1, .30)
    course(c, M.CORNICE, .36)
    c.shade(1.05, c.box(-1, M.CORNICE + .2, 99, 99))
    if c.name != "stair":
        under(c, M.FLOOR - .25, .42, .95)                          # the long balcony's shade
    for at, z, w, h, kind in here:
        if c.name == "stair" and z == M.SILL:          # a small balcony's
            d = M.FLOOR - .3 - c.Y
            c.shade(1 - .42 * np.exp(-np.maximum(d, 0) / .8) * (d > 0), c.box(at_(at) - 1.7, 0, at_(at) + 1.7, 99, .2))
    if c.name == "back":
        for x in M.DRAINS:
            drain(c, at_(x))
        spout(c, at_(0.3) - 1.9)
    for at, z, w, h, kind in here:
        opening(c, at_(at), z, w, h, kind)
    corners(c)
    c.shade(.90, c.box(-9, 15.4, 99, 99, .02))


def round_(c):
    """Half of a round tower's sides, side by side; they go round it twice."""
    rubble(c)
    foot(c, .22)
    rising(c, 1.7)
    for y in (M.FLOOR - .2, M.CORNICE - .2, 18.6):
        runs(c, y)
    for x, y, rx, ry in ((2.6, 6.0, 1.7, 2.0), (6.3, 13.2, 1.5, 1.9)):
        damp(c, .55 * spot(c, x, y, rx * 1.4, ry * 1.4))
        moss(c, spot(c, x, y, rx, ry), .55)
    course(c, M.FLOOR, .34)
    course(c, M.CORNICE, .34)
    course(c, 18.85, .36)
    port = P.PORT
    for slot, z, w, h in ((0, 15.6, .55, 1.9), (0, port["z"], port["wide"], port["high"]), (4, 15.6, .55, 1.9)):
        opening(c, (slot + 1.5) * A.FACET, z, w, h, "window")


def dome(c):
    """Lime plaster laid by hand, seen from above: lighter on top, its rings just seen, a few runs of the rain, dark at its foot."""
    plaster(c, force=.8)
    x, y = c.X - c.wide / 2, c.Y - c.high / 2
    r, a = np.hypot(x, y) / A.DISC, np.arctan2(y, x)
    c.shade(1.10 - .22 * r)
    for i in range(1, 6):
        c.shade(.93, np.exp(-((r - i / 6 + .015 * np.sin(a * 5 + i * 2)) / .014) ** 2))
    lanes = np.interp((a / (2 * math.pi) % 1) * 60, np.arange(61), np.append(t := c.rng.random(60), t[0]))
    runs = np.clip((lanes - .55) * 2.2, 0, 1) * smooth(r, .25, .9)
    c.a *= 1 - runs[..., None] * np.array((.10, .13, .16), np.float32)
    wet = smooth(np.cos(a - 2.2), .1, .9) * smooth(r, .45, .9)     # the side that the sun does not dry
    damp(c, wet * .6)
    moss(c, wet, .50)
    rim = 1 - .35 / A.ARC[-1]                                      # the ring of dressed stone that it stands on
    c.shade(.68, smooth(r, rim - .10, rim))
    m = smooth(r, rim - .004, rim + .008)
    c.put(np.array(TRIM, np.float32) * (1.04 - .10 * (np.floor(a / (2 * math.pi) * 28) % 2))[..., None], m)
    c.shade(.66, m * (np.abs((a / (2 * math.pi) * 28) % 1 - .5) > .44))
    c.shade(.62, smooth(r, .985, 1.0))
    c.keep = np.maximum(c.keep, m * .75)
    c.shade(1 + cloud(c.rng, c.w, c.h, 26) * .06)


def tall(c):
    rubble(c)
    base = M.CORNICE if c.name == "tall_a" else M.ROOF
    runs(c, M.TALL["band"] - base - .2)
    runs(c, c.high - .1, few=.66)
    at = (1.3, 3.6) if c.name == "tall_a" else (4.6, 4.3)
    damp(c, .5 * spot(c, *at, 2.2, 2.4))
    moss(c, spot(c, *at, 1.6, 1.8), .52)
    course(c, M.TALL["band"] - base - .05, .30)
    under(c, c.high, .40, .6)
    if c.name == "tall_a":
        x = M.HOOD["x"] - M.TALL["x"][0]
        d = M.TALL["band"] - base - .45 - c.Y
        c.shade(1 - .42 * np.exp(-np.maximum(d, 0) / .8) * (d > 0), c.box(x - 1.6, 0, x + 1.6, 99, .2))
        opening(c, x, 15.3 - base, 1.1, 2.1, "window")
        opening(c, x, 20.5 - base, 1.2, 2.5, "door")
    else:
        foot(c, .25, .5)
    c.shade(.93, 1 - smooth(np.minimum(c.X, c.wide - c.X), .0, .25))


def rim(c):
    rubble(c)
    course(c, .12, .24)
    c.shade(1.06, c.box(-1, c.high * .55, 99, 99))


def roof(c):
    """Pale paving of square slabs, darker along the walls; x and y are measured from the roof's middle."""
    paved(c, FLOOR)
    d = np.minimum(c.wide - c.X, c.high - c.Y)
    damp(c, .55 * np.exp(-np.maximum(d, 0) / 1.1) * (.7 + .5 * cloud(c.rng, c.w, c.h, 40)))
    moss(c, np.exp(-np.maximum(d, 0) / .8), .42)
    c.shade(1 - .30 * np.exp(-np.maximum(d, 0) / .9))
    c.shade(1 + cloud(c.rng, c.w, c.h, 60) * .07 + cloud(c.rng, c.w, c.h, 18) * .05)


def stone(c):
    rubble(c)


def vault(c):
    """The plastered barrel roof, from its foot to the ridge."""
    plaster(c, PLAIN)
    c.shade(.82 + .22 * smooth(c.Y, 0, c.high * .7))
    c.shade(.78, 1 - smooth(c.Y, 0, .16))


def vault_end(c):
    plaster(c, PLAIN)
    foot(c, .3, .5)
    r = c.wide / 2
    top = M.VAULT["wall"] - M.ROOF
    d = np.where(c.Y > top, np.hypot((c.X - r) / r, (c.Y - top) / (M.VAULT["top"] - M.VAULT["wall"])), np.abs(c.X - r) / r)
    c.put(np.array(TRIM, np.float32), smooth(d, .86, .90) * (c.Y > top) * .85)
    c.shade(.78, smooth(d, .80, .86) * (1 - smooth(d, .86, .88)) * (c.Y > top))


def gable(c):
    """One half of the blind arch, from its middle outwards: plaster, with a stone moulding along its edge."""
    plaster(c, PLAIN)
    d = np.hypot((c.X + M.BELL["gable"]) / M.BELL["half"], c.Y / c.high)
    c.put(np.array(TRIM, np.float32) * 1.03, smooth(d, .86, .90) * .9)
    c.shade(.74, smooth(d, .80, .86) * (1 - smooth(d, .86, .88)))
    c.shade(.84, 1 - smooth(c.X, 0, .4))


def portal(c):
    """The gate in the middle of the front's gable, round its way through; a moulding at the foot of its arch and along its top."""
    rubble(c)
    x, (r, spring) = c.wide / 2, M.BELL["hole"]
    spring -= M.PARAPET
    d = arched(c, x, 0, 2 * r, spring + r)
    c.put(np.array(TRIM, np.float32), smooth(d, -.28, -.24) * (c.Y < spring) * .9)
    voussoirs(c, x, 0, 2 * r, spring + r, .34)
    course(c, c.high - .12, .24)
    c.put(np.array(TRIM, np.float32), c.box(x - r - .5, spring - .1, x + r + .5, spring + .08, .02) * .9)


def bell(c):
    """The little belfry, with its round hole."""
    rubble(c)
    d = .2 - np.hypot(c.X - c.wide / 2, c.Y - .72)
    c.put(np.array(TRIM, np.float32), smooth(d, -.14, -.1) * .9)
    c.put(SHADE, smooth(d, -.02, .03))
    c.shade(1.06, c.box(-1, 1.05, 9, 9))


def hood(c):
    """The arch over the top balcony, open."""
    plaster(c, PLAIN)
    r, spring = M.HOOD["hole"]
    spring -= M.TALL["top"] + .1
    x = c.wide / 2
    c.shade(.9, c.box(-1, 0, 99, .9, .1))
    voussoirs(c, x, 0, 2 * r, spring + r, .30)


def merlon(c):
    """Three of them side by side, each round-headed, its rim lit."""
    rubble(c)
    for i in range(3):
        x = (i + .5) * A.MERLON
        w = A.MERLON * .94
        top = c.high
        h = np.where(c.Y > top * .74, np.abs(c.X - x) / (w / 2) + 0, np.abs(c.X - x) / (w / 2))
        own = np.abs(c.X - x) < A.MERLON / 2
        c.shade(.86, smooth(h, .84, 1.0) * own)
    c.shade(.80 + .30 * smooth(c.Y, 0, c.high * .9))
    moss(c, (c.X < A.MERLON) * (1 - smooth(c.Y, .2, 1.1)), .58)


def coping(c):
    plaster(c, TRIM, force=.8)
    joint = np.abs((c.X / .78) % 1 - .5) > .455
    c.shade(np.where(joint, .78, 1.0))
    c.shade(1.06, smooth(c.Y, .36, .5))
    c.shade(.84, 1 - smooth(c.Y, .03, .12))


def planks(c, colour, m=1.0, across=True):
    """The fort's planks, laid along the region."""
    x0, y0, x1, y1 = PLANKS
    a = size(S["fort"][y0:y1, x0:x1, :3], (x1 - x0) * K, (y1 - y0) * K)
    a = np.rot90(a) if across else a
    n = int(np.ceil(c.h / a.shape[0])), int(np.ceil(c.w / a.shape[1]))
    a = np.tile(a, (*n, 1))
    s, t = c.rng.integers(a.shape[0] - c.h + 1), c.rng.integers(a.shape[1] - c.w + 1)
    c.put(toned(a[s:s + c.h, t:t + c.w], colour, .4, .9), m)


def boards(c):
    planks(c, WOOD)
    c.shade(1.05)


def flight(c):
    """A wooden stair from above: one tread after another."""
    planks(c, WOOD, across=False)
    f = (c.X / .27) % 1
    c.shade(.52 + .62 * smooth(f, .0, .45))


def whole(a, limit=.56, wide=3):
    """Slabs without the black holes at their corners: dark spots wider than a joint get the colour round them."""
    l = lum(a)
    dark = Image.fromarray(((l < np.median(l) * limit) * 255).astype(np.uint8))
    spot = np.asarray(dark.filter(ImageFilter.MinFilter(wide)).filter(ImageFilter.MaxFilter(wide + 4)).filter(ImageFilter.GaussianBlur(1)), np.float32)[..., None] / 255
    good = (spot[..., 0] < .1).astype(np.float32)
    near = np.stack([blur(a[..., i] / 255 * good, 10) * 255 for i in range(3)], 2) / np.maximum(blur(good, 10), .05)[..., None]
    return a * (1 - spot) + near * spot


def paved(c, colour):
    """The Agra Fort's square slabs."""
    x0, y0, x1, y1 = SLABS
    a = whole(size(S["slabs"][y0:y1, x0:x1, :3], (x1 - x0) * K, (y1 - y0) * K))
    a = np.concatenate([np.concatenate([a, a[:, ::-1]], 1), np.concatenate([a[::-1], a[::-1, ::-1]], 1)])
    a = np.tile(a, (c.h // a.shape[0] + 1, c.w // a.shape[1] + 1, 1))[:c.h, :c.w]
    l = lum(a)
    a = a * (np.median(l) / np.maximum(blur(l / 255, 20) * 255, 1))[..., None] ** .8
    c.put(toned(a, colour, .45, .85))


def steps(c):
    """A riser below, a tread above it."""
    paved(c, STEP)
    c.shade(.74, 1 - smooth(c.Y, .58, .62))
    c.shade(.80, c.box(-1, .50, 99, .60, .02))
    c.shade(1.08, c.box(-1, .62, 99, .80, .04))
    c.shade(.80, smooth(c.Y, 1.02, 1.16))
    c.shade(1 + cloud(c.rng, c.w, c.h, 24, 12) * .06)


def stairs(c):
    """The stair on the roof from above: eight treads, each with its edge lit and the shade of the next one behind it."""
    paved(c, STEP)
    f = (c.Y / (c.high / 8)) % 1
    c.shade(.60 + .52 * smooth(f, .0, .16) - .30 * smooth(f, .62, 1.0))
    c.shade(.86, 1 - smooth(np.minimum(c.X, c.wide - c.X), .0, .12))


def gate(c):
    rubble(c)
    x = c.wide / 2
    r = (M.STAIR["y"][1] - M.STAIR["y"][0] - 2 * M.STAIR["wall"] - .14) / 2
    d = arched(c, x, 0, 2 * r, 1.35 + r)
    c.put(np.array(TRIM, np.float32), smooth(d, -.34, -.30) * (c.Y < 1.35) * .6)
    voussoirs(c, x, 0, 2 * r, 1.35 + r, .42)
    course(c, c.high - .12, .24)


def block(c):
    rubble(c)
    foot(c, .22)
    rising(c, 1.3)
    course(c, c.high - .15, .26)
    opening(c, c.wide / 2, 0, 1.6, 4.3, "door")


# what is in the regions that stand before a wall: its middle, foot, width, height and kind. All round it `join` puts that wall's stone
OPENING = {"door": (.75, 0, .95, 2.45, "door"), "window": (.575, .2, .62, 1.75, "window"), "entry": (M.ENTRY[0] / 2, .12, 1.7, 3.6, "door"),
           "head_door": (A.FACET / 2, 0, .74, 2.3, "door")}


def door(c):
    """A door of the towers and of the vaulted room, with the stone round it."""
    rubble(c)
    opening(c, *OPENING["door"])


def window(c):
    rubble(c)
    opening(c, *OPENING["window"])


def head_door(c):
    """The side of a round tower with the door on to the roof."""
    rubble(c)
    runs(c, 4.3)
    course(c, M.CORNICE - M.ROOF, .34)
    course(c, 18.85 - M.ROOF, .36)
    opening(c, *OPENING["head_door"])


def entry(c):
    """The door at the head of the stone stair."""
    rubble(c)
    opening(c, *OPENING["entry"])


def drain(c, x):
    """One of the two channels down the back: sunk between two jambs of dressed stone, which stand out of the wall and throw a shade, the
    water's stain at both sides, wider towards the ground, and moss in its lower half."""
    top, half, jamb = M.CORNICE - .25, .20, .26
    u, y = c.X - x, np.clip(c.Y / top, 0, 1)
    here = (c.Y < top) * 1.0
    reach = .75 + 1.15 * (1 - y) + .35 * cloud(c.rng, c.w, c.h, 9999, 16)
    damp(c, here * .95 * (1 - smooth(np.abs(u), half + jamb * .6, half + jamb + reach)))
    moss(c, here * (1 - smooth(np.abs(u), half + jamb, half + jamb + reach * .8)) * (.35 + .65 * (1 - smooth(y, .25, .75))), .56)
    c.shade(.62, here * c.box(x + half + jamb, 0, x + half + jamb + .16, top, .05))          # the jambs' shade on the wall
    side = np.maximum(c.box(x - half - jamb, -1, x - half, top, .02), c.box(x + half, -1, x + half + jamb, top, .02))
    block = np.floor(c.Y / .62 + (u > 0) * .5)
    tone = np.random.default_rng(5).random(64)[(block.astype(int) * 2 + (u > 0)) % 64]
    c.put(np.array(TRIM, np.float32) * (.66 + .18 * tone)[..., None] * np.array((.97, 1.0, .92), np.float32), side * .95)
    c.shade(.70, side * (np.abs((c.Y / .62 + (u > 0) * .5) % 1 - .5) > .45))
    c.shade(1.10, c.box(x - half - jamb, -1, x - half - jamb + .07, top, .02))
    x0, y0, x1, y1 = CHANNEL                                       # the sunk part: the stone wall's own slot, dark
    a = lum(size(S["damp"][y0:y1, x0 + 3:x1 - 3, :3], c.w, c.h))[..., None]
    a = a / max(float(np.median(a)), 1)
    c.put(np.clip(a, .75, 1.3) * np.array((58, 54, 42), np.float32), c.box(x - half, -1, x + half, top, .02))
    c.shade(.55, c.box(x - half, -1, x - half + .12, top, .03))
    c.shade(1.45, c.box(x + half - .10, -1, x + half - .02, top, .02))
    moss(c, c.box(x - half - jamb, -1, x + half + jamb, top, .04) * (1 - smooth(y, .15, .62)), .58)
    head = c.box(x - half - jamb - .08, top - .12, x + half + jamb + .08, top + .14, .02)
    c.put(np.array(TRIM, np.float32), head * .9)
    c.shade(.60, c.box(x - half, top - .5, x + half, top - .12, .05))


def spout(c, x):
    """A small spout of the roof under the course, and what the water leaves below it: the Agra Fort's."""
    y = M.CORNICE - .2
    x0, y0, x1, y1 = RUNS
    a = lum(S["slabs"][y0:y1, x0:x1, :3]).mean(1)                  # how it pales and darkens on its way down
    k = np.interp(y - c.Y, np.linspace(0, 3.2, len(a)), a / a.max())
    damp(c, (c.Y < y) * (1 - smooth(np.abs(c.X - x), .10, .42)) * np.clip(1.5 - (y - c.Y) / 2.4, 0, 1) * k)
    c.put(SHADE, c.box(x - .11, y - .75, x + .11, y, .02))
    c.shade(1.25, c.box(x + .11, y - .75, x + .17, y, .02))


def iron(c):
    c.put(np.array(IRON, np.float32) * (1 + cloud(c.rng, c.w, c.h, 8) * .1)[..., None])


PAINT = {"front": wall, "back": wall, "stair": wall, "round": round_, "dome": dome, "tall_a": tall, "tall_b": tall, "rim": rim, "roof": roof, "rubble": stone, "vault": vault, "vault_end": vault_end,
         "gable": gable, "portal": portal, "bell": bell, "hood": hood, "merlon": merlon, "coping": coping, "boards": boards, "flight": flight, "steps": steps, "stairs": stairs, "gate": gate, "block": block,
         "door": door, "window": window, "entry": entry, "head_door": head_door, "iron": iron}


def rails(copy):
    """The sheet of the open rails (H x W x 4), its alpha 0 where one sees through: upright balusters over the heads of the floor's
    beams, the crossed panels of the landings, and the balusters over the string of a flight. Drawn at 8 times its size."""
    load(copy)
    n, k = A.RAIL_SHEET, 8
    kx = n * k / A.RAIL_WIDE
    yy, xx = np.mgrid[0:n * k, 0:n * k].astype(np.float32) + .5
    X, solid, light = xx / kx, np.zeros((n * k, n * k), np.float32), np.ones((n * k, n * k), np.float32)
    bar = lambda d, w: (np.abs(d) < w / 2).astype(np.float32)  # noqa: E731
    for name, (top, high) in A.ROWS.items():
        s = np.s_[top * k:(top + high) * k]
        x, y = X[s], A.RAIL - (yy[s] - top * k) / (high * k) * (A.RAIL + A.BEAM)        # y: 0 at the floor, RAIL on top
        up = bar(y - A.RAIL + .07, .14)
        if name == "cross":
            u, v = (x % A.CROSS) - A.CROSS / 2, (y - .5) / .84 * (A.CROSS - .1)
            post = np.maximum(bar(np.abs(u) - A.CROSS / 2, .17), 0)
            brace = np.maximum(bar(u - v, .14), bar(u + v, .14)) * (y > 0) * (y < A.RAIL)
        else:
            u = (x % A.PITCH) - A.PITCH / 2
            post = np.maximum(bar(u, .105), bar((x % (A.PITCH * 4)) - A.PITCH / 2, .17)) * (y > 0)
            brace = bar(y - .14, .09)
        low = (y < .03) * (1.0 if name != "flight rail" else (y > -.34) * 1.0)
        m = np.maximum.reduce([up, post * (y > -.02), brace, low])
        solid[s] = m
        t = 1.0 + .22 * up * (y > A.RAIL - .06) - .12 * (brace > post)
        t = t * np.where(low > 0, np.where((np.abs((x / .6) % 1 - .5) < .2) | (name == "flight rail"), .98, .66), 1)
        light[s] = t * (1 - .35 * low * (y < -.36))
    x0, y0, x1, y1 = PLANKS
    a = size(S["fort"][y0:y1, x0:x1, :3], (x1 - x0) * 3, (y1 - y0) * 3)
    a = np.tile(a, (n * k // a.shape[0] + 1, n * k // a.shape[1] + 1, 1))[:n * k, :n * k]
    a = np.clip(toned(a, WOOD, .5, .9) * light[..., None] * 1.12, 0, 255)
    less = lambda q: q.reshape(n, k, n, k, -1).mean((1, 3))  # noqa: E731
    cover = less(solid[..., None])
    rgb = less(a * solid[..., None]) / np.maximum(cover, 1e-3)
    full = cover[..., 0] > .02
    for _ in range(10):                                            # the wood's colour goes on into the holes, or their edges turn dark from afar
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            new = np.roll(full, step, axis) & ~full
            rgb[new] = np.roll(rgb, step, axis)[new]
            full |= new
    return np.concatenate([np.clip(rgb, 0, 255), np.clip((cover - .18) / .45, 0, 1) * 255], 2).round().astype(np.uint8)


def base(copy):
    """The whole sheet at K times its size: its colour, and how much of the layout stays under a LoRA's paint."""
    load(copy)
    n = A.SHEET * K
    rgb, keep, full = np.zeros((n, n, 3), np.float32), np.ones((n, n), np.float32), np.zeros((n, n), bool)
    for name, (x, y, w, h) in A.REGIONS.items():
        c = Canvas(name)
        PAINT[name.split()[0]](c)
        s = np.s_[y * K:(y + h) * K, x * K:(x + w) * K]
        rgb[s], keep[s], full[s] = np.clip(c.a, 0, 255), c.keep, True
    return bleed(join(rgb), full), keep


WORDS = ("aoe3bt, texture of a royal stone castle for a strategy game, walls of small irregular tan and warm brown field stones set apart in wide warm cream lime mortar, pale stone string "
         "courses, round arches of reddish brick over very dark brown wooden doors, smooth cream lime plaster domes, damp darker stone near the ground, rain streaks, a few patches of green "
         "moss, hand painted highlights and shading, flat even lighting")
AVOID = "ruin, collapsed wall, big stones, large blocks, ivy, hanging plants, flags, roof tiles, thick black lines, photo, photograph, 3d render, text, watermark, signature, blurry, people"


def repaint(rgb, client, lora, strength=.45, seed=1, lora_strength=.9):
    """The whole sheet painted over at once by a LoRA of the original game's hand, held by its own edges (client:
    aoe3_blender_tools.core.comfy.Client). What comes back still has to go through `merge`."""
    from core import airepaint, comfy
    n = rgb.shape[0]
    stored = client.upload(airepaint.encode_png(np.clip(rgb + .5, 0, 255).astype(np.uint8)), "gondar_castle.png")
    flow = comfy.repaint_workflow(stored, prompt=WORDS, negative=AVOID, denoise=strength, seed=seed, lora=lora, lora_strength=lora_strength)
    return airepaint.resize(airepaint.read_png(client.run(flow))[:, :, :3], n, n).astype(np.float32)


def merge(rgb, new, keep):
    """The layout under its new paint. Every region gets the broad colours of the layout back, and `keep` of the layout stays."""
    n, out = rgb.shape[0], new.copy()
    for x, y, w, h in A.REGIONS.values():
        s = np.s_[max(0, y * K - 4):(y + h) * K + 4, max(0, x * K - 4):(x + w) * K + 4]
        wide = lambda a: np.stack([blur(a[..., i] / 255, n / 64) * 255 for i in range(3)], -1)  # noqa: E731
        out[s] = new[s] + (wide(rgb[s]) - wide(new[s])) * .85
    full = np.zeros((n, n), bool)
    for x, y, w, h in A.REGIONS.values():
        full[y * K:(y + h) * K, x * K:(x + w) * K] = True
    return bleed(np.clip(out, 0, 255) * (1 - keep[..., None]) + rgb * keep[..., None], full)


def own(name):
    """Of a region that stands before a wall: 1 on its door or window, their dressed stone and bricks, 0 on the stone round them."""
    c = Canvas(name)
    x, foot_, w, h, kind = OPENING[name.split()[0]]
    jamb, ring = border(c, w, kind)
    d, head = arched(c, x, foot_, w, h), c.Y - foot_ > h - w / 2
    m = np.where(head, smooth(d, -ring - .06, -ring - .02), smooth(d, -jamb - .06, -jamb - .02))
    if kind != "door":
        m = np.maximum(m, c.box(x - w / 2 - jamb - .03, foot_ - .36, x + w / 2 + jamb + .03, foot_ + .1))
    if name == "head_door":                                        # that side of the towers has a window there
        m = np.maximum(m, c.box(x - .52, 15.0 - M.ROOF, x + .52, 17.95 - M.ROOF, .05))
    return m


def sample(rgb, x, y):
    """The colour between the points of the sheet at K times its size; x, y: in points of the finished one."""
    x, y = np.clip(x * K - .5, 0, rgb.shape[1] - 1.001), np.clip(y * K - .5, 0, rgb.shape[0] - 1.001)
    i, j = x.astype(int), y.astype(int)
    f, g = (x - i)[..., None], (y - j)[..., None]
    return (rgb[j, i] * (1 - f) + rgb[j, i + 1] * f) * (1 - g) + (rgb[j + 1, i] * (1 - f) + rgb[j + 1, i + 1] * f) * g


def tile(rgb, name, edge=0, walls={}):
    """A region and, all round it, `edge` points of what the castle shows beside it: the towers' picture goes round, a door or window
    lies in the stone of its wall, any other goes on as it ends."""
    if not walls:
        model = M.castle()
        walls.update(A.under(model, A.place(model)))
    x, y, w, h = A.REGIONS[name]
    n, a = edge * K, rgb[y * K:(y + h) * K, x * K:(x + w) * K]
    if name == "round":
        return np.pad(np.pad(a, ((0, 0), (n, n), (0, 0)), "wrap"), ((n, n), (0, 0), (0, 0)), "edge")
    a = np.pad(a, ((n, n), (n, n), (0, 0)), "edge")
    if name not in walls:
        return a
    wall, (p, q) = walls[name]
    yy, xx = (np.mgrid[-n:h * K + n, -n:w * K + n].astype(np.float32) + .5) / K
    xx, yy = xx + x, yy + y
    X, Y, W, H = A.REGIONS[wall]
    u, v = p[0] * xx + p[1] * yy + p[2], q[0] * xx + q[1] * yy + q[2]
    u = X + (u - X) % W if wall == "round" else np.clip(u, X + .5, X + W - .5)
    m = np.pad(own(name), n)[..., None]
    return sample(rgb, u, np.clip(v, Y + .5, Y + H - .5)) * (1 - m) + a * m


def join(rgb):
    """No line where two pictures meet: the towers' goes on into itself, and the stone round a door or window is that of its wall."""
    rgb = rgb.copy()
    x, y, w, h = A.REGIONS["round"]
    s = np.s_[y * K:(y + h) * K, x * K:(x + w) * K]
    a = np.roll(rgb[s], w * K // 2, 1)                             # its two ends in the middle
    half, lap, mid = round(1.15 * A.DOT_M * K), round(.8 * A.DOT_M * K), w * K // 2
    at = round(3.55 * A.FACET * A.DOT_M * K)                       # a strip with no window, laid over them
    new, old = rgb[s][:, at - half:at + half], a[:, mid - half:mid + half]
    wide = lambda q: np.stack([blur(q[..., i] / 255, 14) * 255 for i in range(3)], -1)  # noqa: E731
    new = new + wide(old) - wide(new)
    differ = blur(np.abs(lum(new) - lum(old)) / 255, 1.5)
    left, right = ragged(differ[:, :lap]), 2 * half - 1 - ragged(differ[:, ::-1][:, :lap])
    i = np.arange(2 * half)[None]
    m = (smooth(i, left[:, None] - 1.5, left[:, None] + 1.5) * (1 - smooth(i, right[:, None] - 1.5, right[:, None] + 1.5)))[..., None]
    a[:, mid - half:mid + half] = old * (1 - m) + new * m
    rgb[s] = np.clip(np.roll(a, -(w * K // 2), 1), 0, 255)
    for name in A.REGIONS:
        if name.split()[0] in OPENING:
            x, y, w, h = A.REGIONS[name]
            rgb[y * K:(y + h) * K, x * K:(x + w) * K] = tile(rgb, name)
    return rgb


def ragged(differ):
    """For each row, where two pictures that differ so much are best cut: a line from top to bottom through what is alike in both."""
    cost = differ.astype(np.float64) + .004
    for j in range(1, len(cost)):
        up = np.pad(cost[j - 1], 1, constant_values=np.inf)
        cost[j] += np.minimum(np.minimum(up[:-2], up[1:-1]), up[2:])
    at = [int(cost[-1].argmin())]
    for j in range(len(cost) - 2, -1, -1):
        lo = max(0, at[-1] - 1)
        at.append(lo + int(cost[j][lo:at[-1] + 2].argmin()))
    return np.array(at[::-1], np.float32)


def finish(rgb, contrast=1.30, sharp=.55, light=.97, edge=8):
    """Down to the game's size (H x W x 3): no alpha, for nothing on this sheet takes the owner's colour. Region by region, each with what
    the castle shows beside it, so that two pictures that meet are still alike where they do; a point of it stays round each."""
    rgb, n = join(rgb), A.SHEET
    out = rgb.reshape(n, K, n, K, 3).mean((1, 3))
    for name, (x, y, w, h) in A.REGIONS.items():
        small = tile(rgb, name, edge).reshape(h + 2 * edge, K, w + 2 * edge, K, 3).mean((1, 3))
        l = lum(small)
        low = blur(l / 255, 4) * 255
        small = light * small * np.clip((low + contrast * (l - low)) / np.maximum(l, 4), .3, 2)[..., None]
        fine = np.stack([blur(small[..., i] / 255, .8) * 255 for i in range(3)], -1)
        small = small + sharp * (small - fine)
        r, b = min(n, x + w + 1), min(n, y + h + 1)
        l, t = max(0, x - 1), max(0, y - 1)
        out[t:b, l:r] = small[t - y + edge:b - y + edge, l - x + edge:r - x + edge]
    return np.clip(out, 0, 255).round().astype(np.uint8)


def bleed(rgb, full, reach=6):
    """Each region goes on a little beyond its edge, so that nothing of its neighbour shows from afar."""
    full = full.copy()
    for _ in range(reach):
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            new = np.roll(full, step, axis) & ~full
            rgb[new] = np.roll(rgb, step, axis)[new]
            full |= new
    rgb[~full] = STONE
    return rgb
