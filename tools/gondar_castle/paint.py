# SPDX-License-Identifier: GPL-3.0-or-later
"""The castle's texture, laid out from pieces of the original game's own textures (needs numpy and Pillow, not Blender).

`base` cuts rubble stone, plaster, planks, doors and bricks out of the textures named in SOURCES, which it reads from the copy of the
game that it is given, and lays them on the sheet of atlas.py at twice its size. The castle is shown in its prime, as it is since its
restoration: light cream rubble with cream mortar, smooth domes, arches of reddish brick, dark wooden doors and balconies. No ruin, no
moss, no fallen stone. `finish` takes the sheet (painted over by a LoRA or not) down to the game's size and sets the alpha: 0 where the
owner's colour shows, on the cloths alone. Nothing of the game is kept in the repository."""
import math

import numpy as np
from PIL import Image, ImageFilter

import atlas as A
import model as M

K = 2                                       # the sheet is laid out, and painted, at K times its size
B = "buildings\\"
SOURCES = {"fort": B + r"fort\med_fort.ddt", "brick": B + r"fort\east_fort.ddt", "small": B + r"town_center\med\age_3\med_tc_age3.ddt", "slabs": B + r"wonders\agra_fort\agra_fort.ddt"}
RUBBLE = [(112, 110, 332, 152), (100, 256, 126, 440), (28, 256, 62, 420), (134, 250, 158, 440)]                # the Mediterranean fort's stone walls
PLASTER = [(222, 322, 322, 364), (360, 334, 464, 366), (262, 186, 318, 236)]
PLANKS = (206, 436, 510, 508)
DOOR = (183, 234, 219, 294)
SLABS = (160, 4, 216, 74)                                          # the Agra Fort's paving
BRICK = (222, 300, 272, 500)                                       # of the Russian fort's tower
STONE, MORTAR, PLAIN, TRIM = (203, 181, 152), (191, 172, 143), (216, 199, 170), (222, 208, 182)
BRICKS, WOOD, DARK, FLOOR = (160, 97, 70), (98, 67, 46), (70, 46, 33), (176, 157, 127)
STEP = (190, 173, 145)
IRON, CLOTH, GOLD = (70, 72, 78), (186, 186, 186), (212, 178, 96)
SHADE = np.array((38, 31, 27), np.float32)
KEEP = {"iron": .9, "window": .5, "entry": .5, "portal": .45, "hood": .45, "merlon": .5, "coping": .55, "door": .5, "cloth": .9, "steps": .7, "bell": .5, "boards": .5, "flight": .6, "stairs": .65, "drain": .8}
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
        self.keep = np.full((self.h, self.w), KEEP.get(name, .28), np.float32)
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

def rubble(c, colour=STONE, force=.74, scale=1.6):
    """The Mediterranean fort's stone wall, cleaned: its dark joints filled with cream mortar, its stones a little apart in tone."""
    a = quilt(c.rng, "fort", RUBBLE, c.w, c.h, scale, (34, 62))
    l = lum(a)
    wide = blur(l / 255, 14) * 255                                 # the patches' large changes of light, away
    a *= (np.median(l) / np.maximum(wide, 1))[..., None] ** .85
    l = lum(a)
    mid = np.median(l)
    lift = np.where(l < mid, mid - (mid - l) * .66, mid + (l - mid) * .55)                        # mortar in the joints
    a *= (lift / np.maximum(l, 1))[..., None]
    a = toned(a, colour, .45, force)
    joint = 1 - smooth(lift, mid * .52, mid * .86)
    a = a * (1 - joint[..., None] * .35) + np.array(MORTAR, np.float32) * .86 * joint[..., None] * .35
    c.put(a)
    c.shade(1 + cloud(c.rng, c.w, c.h, 70, 50) * .045 + cloud(c.rng, c.w, c.h, 22, 26) * .035)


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


def opening(c, x, foot_, w, h, kind):
    """A door or window: pale dressed stone beside it, bricks over it, what is in it."""
    door = kind == "door"
    jamb = .26 if door else .16
    d = arched(c, x, foot_, w, h)
    v = c.Y - foot_
    m = smooth(d, -jamb - .03, -jamb + .02) * (1 - smooth(d, -.02, .03)) * smooth(v, -.02, .03) * (v < h - w / 2)
    block = (np.floor(v / .42) + (c.X > x)) % 2
    c.put(np.array(TRIM, np.float32) * (.95 + .07 * block)[..., None], m * .9)
    c.shade(.80, m * (np.abs((v / .42) % 1 - .5) > .44))
    voussoirs(c, x, foot_, w, h, .44 if door else .28)
    (leaf if door else glass)(c, x, foot_, w, h)
    if not door or foot_ > 1:                                      # a sill
        s = c.box(x - w / 2 - jamb, foot_ - .16, x + w / 2 + jamb, foot_ + .02, .02)
        c.put(np.array(TRIM, np.float32), s * .9)
        under(c, foot_ - .16, .25, .2) if False else c.shade(.80, c.box(x - w / 2 - jamb, foot_ - .34, x + w / 2 + jamb, foot_ - .17, .05))
    c.keep = np.maximum(c.keep, smooth(d, -.5, -.35) * .5)


# ------------------------------------------------------------------------------------------------------------------ the regions

def wall(c):
    """The front or the side of the stair: what OPENINGS says, the courses at the two floors, the shade of the balconies."""
    rubble(c)
    foot(c)
    here = [(at, z, w, h, k) for n, at, z, w, h, k in M.OPENINGS if n == c.name and z < M.CORNICE]
    at_ = (lambda a: a + M.X - M.IN) if c.name == "front" else (lambda a: M.Y - M.IN - a)
    course(c, M.FLOOR - .1, .30)
    course(c, M.CORNICE, .36)
    c.shade(1.05, c.box(-1, M.CORNICE + .2, 99, 99))
    if c.name == "front":
        under(c, M.FLOOR - .25, .42, .95)                          # the long balcony's shade
    for at, z, w, h, kind in here:
        if c.name == "stair" and z == 7.5:          # a small balcony's
            d = M.FLOOR - .3 - c.Y
            c.shade(1 - .42 * np.exp(-np.maximum(d, 0) / .8) * (d > 0), c.box(at_(at) - 1.7, 0, at_(at) + 1.7, 99, .2))
    for at, z, w, h, kind in here:
        opening(c, at_(at), z, w, h, kind)
    corners(c)
    c.shade(.90, c.box(-9, 15.4, 99, 99, .02))


def round_(c):
    rubble(c)
    foot(c)
    course(c, 7.3, .34)
    course(c, 14.7, .34)
    course(c, 18.85, .36)
    for slot, z, h in ((0, 15.6, 1.9), (0, 8.9, 1.8), (4, 15.6, 1.9)):
        opening(c, (slot + 1.5) * A.FACET, z, .55, h, "window")
    n = round(.8 * c.kx)                                           # the last side goes on into the first
    k = np.linspace(0, 1, n, dtype=np.float32)[None, :, None]
    c.a[:, -n:] = c.a[:, -n:] * (1 - k) + c.a[:, :n][:, ::-1] * k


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
    c.shade(.68, smooth(r, .88, 1.0))
    c.shade(1 + cloud(c.rng, c.w, c.h, 26) * .06)


def tall(c):
    rubble(c)
    base = M.CORNICE if c.name == "tall_a" else M.ROOF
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
    c.shade(1 - .36 * np.exp(-np.maximum(d, 0) / .9))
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
    foot(c)
    course(c, c.high - .15, .26)
    opening(c, c.wide / 2, 0, 1.2, 2.8, "door")


def door(c):
    """A door of the towers and of the vaulted room, with the stone round it."""
    rubble(c)
    opening(c, .75, 0, .95, 2.45, "door")


def window(c):
    rubble(c)
    opening(c, c.wide / 2, .2, .62, 1.75, "window")


def entry(c):
    """The door at the head of the stone stair."""
    rubble(c)
    opening(c, c.wide / 2, .12, 1.8, 4.2, "door")


def cloth(c):
    """A hanging in the owner's colour: light and shade alone, with a pale border and the cross of Gondar's kings in its middle."""
    x, y = c.X - c.wide / 2, c.Y - c.high / 2 + .05
    fold = 1 + .13 * np.sin(c.X * 7.3 + .5) + .05 * np.sin(c.X * 17)
    c.put(np.array(CLOTH, np.float32) * fold[..., None])
    c.shade(.82 + .22 * c.Y / c.high)
    c.gold = np.zeros_like(c.X)
    c.gold = np.maximum(c.gold, 1 - c.box(.16, .18, c.wide - .16, 9, .02))
    arm = np.maximum((np.abs(x) < .09 + .13 * np.abs(y)) & (np.abs(y) < .56), (np.abs(y) < .09 + .13 * np.abs(x)) & (np.abs(x) < .50))
    c.gold = np.maximum(c.gold, blur(arm.astype(np.float32), .7))
    c.put(np.array(GOLD, np.float32) * fold[..., None], c.gold)


def drain(c):
    """A channel down the wall for the rain: dark and damp in the middle, with its two edges of stone."""
    plaster(c, TRIM)
    d = np.abs(c.X - c.wide / 2) / (c.wide / 2)
    c.put(np.array((118, 103, 84), np.float32) * (1 + cloud(c.rng, c.w, c.h, 5, 60) * .16)[..., None], 1 - smooth(d, .52, .72))
    c.shade(1 - .35 * smooth(c.X, c.wide * .2, c.wide * .45) * (1 - smooth(c.X, c.wide * .45, c.wide * .6)))


def iron(c):
    c.put(np.array(IRON, np.float32) * (1 + cloud(c.rng, c.w, c.h, 8) * .1)[..., None])


PAINT = {"front": wall, "stair": wall, "round": round_, "dome": dome, "tall_a": tall, "tall_b": tall, "rim": rim, "roof": roof, "rubble": stone, "vault": vault, "vault_end": vault_end,
         "gable": gable, "portal": portal, "bell": bell, "hood": hood, "merlon": merlon, "coping": coping, "boards": boards, "flight": flight, "steps": steps, "stairs": stairs, "gate": gate, "block": block,
         "door": door, "window": window, "entry": entry, "cloth": cloth, "iron": iron, "drain": drain}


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
    """The whole sheet at K times its size: its colour, how much of the layout stays under a LoRA's paint, and where the owner's colour goes."""
    load(copy)
    n = A.SHEET * K
    rgb, keep, full, own = np.zeros((n, n, 3), np.float32), np.ones((n, n), np.float32), np.zeros((n, n), bool), np.zeros((n, n), np.float32)
    for name, (x, y, w, h) in A.REGIONS.items():
        c = Canvas(name)
        PAINT[name](c)
        s = np.s_[y * K:(y + h) * K, x * K:(x + w) * K]
        rgb[s], keep[s], full[s] = np.clip(c.a, 0, 255), c.keep, True
        if name == "cloth":
            own[s] = 1 - c.gold
    return bleed(rgb, full), keep, own


WORDS = ("aoe3bt, texture of a royal stone castle in its prime for a strategy game, clean light cream rubble stone walls with cream mortar, pale stone string courses, round arches of reddish "
         "brick over dark brown wooden doors, smooth cream plaster domes, dark wooden balustrades, hand painted highlights and shading, well kept, flat even lighting")
AVOID = "ruin, moss, ivy, cracks, dirt, stains, roof tiles, thick black lines, photo, photograph, 3d render, text, watermark, signature, blurry, people"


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


def finish(rgb, own, contrast=1.32, sharp=.55, light=.96):
    """Down to the game's size (H x W x 4): alpha 0 where the owner's colour shows, which there multiplies a neutral grey."""
    n = A.SHEET
    small, own = rgb.reshape(n, K, n, K, 3).mean((1, 3)), own.reshape(n, K, n, K).mean((1, 3))
    l = lum(small)
    low = blur(l / 255, 4) * 255
    small = light * small * np.clip((low + contrast * (l - low)) / np.maximum(l, 4), .3, 2)[..., None]
    fine = np.stack([blur(small[..., i] / 255, .8) * 255 for i in range(3)], -1)
    small = small + sharp * (small - fine)
    small = small * (1 - own[..., None]) + lum(small)[..., None] * own[..., None]
    return np.concatenate([np.clip(small, 0, 255), 255 * (1 - .9 * own[..., None])], 2).round().astype(np.uint8)


def shown(sheet, colour):
    """The sheet as the game shows it to an owner of this colour (0 to 255): the shader multiplies by it where alpha is 0."""
    a = sheet[..., 3:].astype(np.float32) / 255
    return np.clip(sheet[..., :3] * (np.asarray(colour, np.float32) / 255 * (1 - a) + a), 0, 255).round().astype(np.uint8)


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
