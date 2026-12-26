# SPDX-License-Identifier: GPL-3.0-or-later
"""Paints the monuments of core/monuments.py: the drawing of every part first (joints, frames, doors,
stains, the shade under a cornice), then, with --lora, the paint over it by the local ComfyUI.

    venv\\Scripts\\python tools\\make_hc_monuments.py <gate|chapel|station> --out <folder> [--size 512]
        [--plaster cream|ochre|rose|white] [--lora <file> --url http://127.0.0.1:8189 [--strength 0.45]]

Writes <name>_base.png (the drawing, at twice --size), <name>_ai.png (the paint, if asked) and
<name>.png (the texture at --size). Every line is drawn here from the buildings' published elevations; no
photograph is used as a texture.
"""
import argparse
import math
import os
import sys
import types

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
from core import airepaint, comfy, monuments  # noqa: E402

GRANITE, LIME, GREY = (171, 167, 155), (212, 203, 180), (150, 143, 129)
BRICK, WHITE = (146, 66, 46), (212, 205, 188)
LEAD, TILE, MAROON, IRON = (124, 127, 128), (138, 82, 56), (104, 40, 30), (30, 32, 36)
PLASTER = {"cream": (208, 192, 154), "ochre": (201, 146, 74), "rose": (196, 132, 104), "white": (208, 200, 180)}


class Board:
    """One region of the atlas as a picture: metres, u right, v up, in float colour."""

    def __init__(self, region, density, colour, rng):
        self.w, self.h, self.d, self.rng = region.w, region.h, density, rng
        self.W, self.H = region.world_w, region.world_h
        self.a = np.ones((self.h, self.w, 3), np.float32) * np.asarray(colour, np.float32)
        self.dirt = np.ones((self.h, self.w, 3), np.float32)      # rain, soot and shade, laid over the paint

    # masks -----------------------------------------------------------------------------------------
    def P(self, u, v):
        return u * self.w / self.W, self.h - v * self.h / self.H

    def _mask(self, draw):
        im = Image.new("L", (self.w * 2, self.h * 2), 0)
        draw(ImageDraw.Draw(im), lambda u, v: tuple(2 * c for c in self.P(u, v)))
        return np.asarray(im.resize((self.w, self.h), Image.BOX), np.float32) / 255

    def rect(self, u0, v0, u1, v1):
        return self._mask(lambda d, P: d.rectangle((*P(u0, v1), *P(u1, v0)), fill=255))

    def poly(self, pts):
        return self._mask(lambda d, P: d.polygon([P(*p) for p in pts], fill=255))

    def oval(self, u, v, ru, rv):
        return self._mask(lambda d, P: d.ellipse((*P(u - ru, v + rv), *P(u + ru, v - rv)), fill=255))

    def line(self, pts, width):
        return self._mask(lambda d, P: d.line([P(*p) for p in pts], fill=255, width=max(1, round(2 * width * self.d)), joint="curve"))

    def arch(self, cu, half, v0, spring, n=24):
        return self.poly([(cu - half, v0)] + [(cu - half * math.cos(math.pi * i / n), spring + half * math.sin(math.pi * i / n)) for i in range(n + 1)] + [(cu + half, v0)])

    def text(self, lines, u, v, size, gap):
        f = ImageFont.truetype(os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts", "timesbd.ttf"), max(6, round(2 * size * self.d * self.w / (self.W * self.d))))

        def draw(d, P):
            for i, s in enumerate(lines):
                x, y = P(u, v - i * gap)
                d.text((x, y), s, font=f, fill=255, anchor="mm")
        return self._mask(draw)

    # paint -----------------------------------------------------------------------------------------
    def mul(self, m, k):
        k = np.asarray(k, np.float32)
        self.a *= 1 + m[:, :, None] * (k - 1)

    def ink(self, m, k=0.25):
        """Letters and other lines a repaint would blur: they go on the dirt's layer, over the paint."""
        self.dirt *= 1 - m[:, :, None] * (1 - np.asarray(k, np.float32))

    def mix(self, m, colour, amount=1.0):
        m = (m * amount)[:, :, None]
        self.a = self.a * (1 - m) + np.asarray(colour, np.float32) * m

    def blur(self, m, metres):
        im = Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8))
        return np.asarray(im.filter(ImageFilter.GaussianBlur(max(0.3, metres * self.d))), np.float32) / 255

    def lift(self, m, width=0.05, k=0.35, shadow=0.35, drop=0.1):
        """A shape standing proud of the wall: light on its upper left edge, dark on the lower right, and
        its shadow on what lies below."""
        if shadow:
            s = np.roll(self.blur(m, drop * 0.5), (round(drop * self.d), round(drop * 0.5 * self.d)), (0, 1)) * (1 - m)
            self.mul(s, 1 - shadow)
        b = self.blur(m, width)
        gy, gx = np.gradient(b)
        e = np.clip((gy + 0.6 * gx) * width * self.d * 2.2, -1, 1) * m
        self.a *= (1 + k * e)[:, :, None]

    def sink(self, m, width=0.06, k=0.4):
        """A shape cut into the wall: dark under its upper edge, light on its sill."""
        b = self.blur(m, width)
        gy, gx = np.gradient(b)
        e = np.clip((gy + 0.6 * gx) * width * self.d * 2.2, -1, 1)
        self.a *= (1 - k * e * m)[:, :, None]

    def noise(self, cu, cv=None, seed=None):
        """Smooth noise -1..1, blobs cu x cv metres."""
        cv = cv or cu
        ny, nx = max(2, int(self.H / cv) + 2), max(2, int(self.W / cu) + 2)
        g = self.rng.uniform(-1, 1, (ny, nx)).astype(np.float32)
        im = Image.fromarray(g, "F").resize((max(1, round(nx * cu * self.d)), max(1, round(ny * cv * self.d))), Image.BICUBIC)
        a = np.asarray(im, np.float32)
        a = np.pad(a, ((0, max(0, self.h - a.shape[0])), (0, max(0, self.w - a.shape[1]))), mode="edge")
        return a[:self.h, :self.w]

    def rows(self):
        return (self.h - 0.5 - np.arange(self.h, dtype=np.float32))[:, None] * self.H / self.h

    def cols(self):
        return (np.arange(self.w, dtype=np.float32) + 0.5)[None, :] * self.W / self.w

    def weather(self, k=0.10, warm=0.35):
        """The life of an old wall: broad clouds, finer ones, grain; what is darker is browner."""
        n = 0.55 * self.noise(1.6) + 0.45 * self.noise(0.5) + 0.35 * self.noise(0.14)
        g = self.rng.normal(0, 1, (self.h, self.w)).astype(np.float32)
        f = 1 + k * n + 0.25 * k * g
        d = np.clip(-n, 0, 1) * k * warm * 2
        self.a *= np.stack([f, f * (1 - 0.35 * d), f * (1 - d)], 2)

    def streaks(self, top, length, k=0.25, u0=0.0, u1=None, colour=(0.80, 0.76, 0.68)):
        """Rain stains running down from the height `top`."""
        u1 = self.W if u1 is None else u1
        v, u = self.rows(), self.cols()
        n = np.clip(self.noise(0.16, 3.0) * 0.8 + self.noise(0.45, 2.0) * 0.6, 0, 1)
        fall = np.clip(1 - (top - v) / (length * (0.5 + 0.7 * n)), 0, 1) * (v <= top) * (u >= u0) * (u <= u1)
        m = (fall ** 1.3) * (0.35 + 0.65 * n)
        self.dirt *= 1 - (k * m)[:, :, None] * (1 - np.asarray(colour, np.float32)) * 3.2

    def grime(self, bottom, height, k=0.4, colour=(0.62, 0.55, 0.45)):
        """Splashed earth and damp rising from the ground, with a torn upper edge."""
        v = self.rows()
        n = 0.6 * self.noise(0.5) + 0.5 * self.noise(0.17)
        m = np.clip(1 - (v - bottom) / (height * (0.75 + 0.6 * n)), 0, 1) * (v >= bottom - 1e-3)
        self.dirt *= 1 - (k * m ** 1.2)[:, :, None] * (1 - np.asarray(colour, np.float32)) * 1.8

    def shade(self, top, height, k=0.5):
        """The soft shadow under something that overhangs at `top` (part of the dirt)."""
        v = self.rows()
        m = np.clip(1 - (top - v) / height, 0, 1) * (v <= top)
        self.dirt *= (1 - k * m ** 1.4)[:, :, None]

    def blocks(self, u0, v0, u1, v1, course, length, joint=0.035, k=0.09, dark=0.42, offset=True):
        """Dressed stone in courses: every block its own tone, a sunk joint, a lit upper edge."""
        n = max(1, round((v1 - v0) / course))
        c = (v1 - v0) / n
        for j in range(n):
            a, b = v0 + j * c, v0 + (j + 1) * c
            u = u0 - (length * (0.5 if offset and j % 2 else 0.0)) * (0.9 + 0.2 * self.rng.random())
            while u < u1:
                L = length * self.rng.uniform(0.82, 1.18)
                x0, x1 = max(u0, u), min(u1, u + L)
                if x1 - x0 > 0.06:
                    self.block([(x0, a), (x1, a), (x1, b), (x0, b)], joint, k, dark)
                u += L

    def block(self, pts, joint=0.035, k=0.09, dark=0.42):
        m = self.poly(pts)
        x0, x1 = max(0, int(min(self.P(*p)[0] for p in pts)) - 4), int(max(self.P(*p)[0] for p in pts)) + 5
        y0, y1 = max(0, int(min(self.P(*p)[1] for p in pts)) - 4), int(max(self.P(*p)[1] for p in pts)) + 5
        m = m[y0:y1, x0:x1]
        if m.size == 0 or min(m.shape) < 2:
            return
        t = self.rng.normal(0, 1)
        warm = self.rng.normal(0, 0.35)
        im = Image.fromarray((m * 255).astype(np.uint8))
        r = max(1, round(joint * self.d))
        inner = np.asarray(im.filter(ImageFilter.MinFilter(2 * (r // 2) + 1)).filter(ImageFilter.GaussianBlur(r * 0.4)), np.float32) / 255
        soft = np.asarray(im.filter(ImageFilter.GaussianBlur(r * 1.6)), np.float32) / 255
        gy, gx = np.gradient(soft)
        e = np.clip((gy + 0.5 * gx) * r * 3.0, -1, 1) * inner
        f = (1 + k * t) * (1 + 0.30 * e)
        col = np.stack([f * (1 + 0.03 * warm), f, f * (1 - 0.05 * warm)], 2)
        part = self.a[y0:y1, x0:x1]
        shown = part * col * inner[:, :, None] + part * (1 - dark) * (1 - inner[:, :, None])
        part[:] = part * (1 - m[:, :, None]) + shown * m[:, :, None]


# --------------------------------------------------------------------------------------------------
# details used on both

def window(b, u0, v0, u1, v1, frame=GREY, w=0.2, sill=True, bars=(4, 5), arch=0.0, glass=(46, 54, 62)):
    """A window with a stone frame: panes, iron bars before them, the light on the sill."""
    if w:
        o = b.rect(u0 - w, v0 - w * (0.9 if sill else 0), u1 + w, v1 + w)
        b.mix(o, frame, 0.92)
        b.lift(o, 0.04, 0.35, 0.4, 0.1)
        b.mul(b.line([(u0 - w, v0), (u0 - 0.0, v0)], 0.02) + b.line([(u1, v0), (u1 + w, v0)], 0.02), 0.7)
    i = b.rect(u0, v0, u1, v1) if not arch else b.poly(
        [(u0, v0)] + [(u0 + (u1 - u0) * t / 8, v1 - arch + arch * math.sin(math.pi * t / 8)) for t in range(9)] + [(u1, v0)])
    b.mix(i, glass)
    v = b.rows()
    sky = np.clip((v - v0) / (v1 - v0), 0, 1) * np.ones((1, b.w), np.float32)
    b.a *= (1 + i * (0.55 * (1 - sky) - 0.15))[:, :, None]
    pane = np.zeros_like(i)
    nx, ny = bars
    for k in range(1, nx):
        pane = np.maximum(pane, b.line([(u0 + (u1 - u0) * k / nx, v0), (u0 + (u1 - u0) * k / nx, v1)], 0.035))
    for k in range(1, ny):
        pane = np.maximum(pane, b.line([(u0, v0 + (v1 - v0) * k / ny), (u1, v0 + (v1 - v0) * k / ny)], 0.035))
    b.mix(pane * i, (84, 76, 66), 0.9)
    b.shade_box(i, v1, 0.45, 0.6)
    b.sink(i, 0.05, 0.5)


def _shade_box(self, m, top, height, k):
    v = self.rows()
    s = np.clip(1 - (top - v) / height, 0, 1) * (v <= top)
    self.a *= (1 - k * s * m)[:, :, None]


Board.shade_box = _shade_box


def door(b, u0, v0, u1, v1, colour=MAROON, leaves=2, panels=(0.42, 0.42)):
    m = b.rect(u0, v0, u1, v1)
    b.mix(m, colour)
    g = b.noise(0.05, 1.2)
    b.a *= (1 + 0.12 * g * m)[:, :, None]
    W = (u1 - u0) / leaves
    for i in range(leaves):
        a = u0 + i * W
        lo = v0 + 0.12
        for h in panels:
            hh = (v1 - v0 - 0.24) * h / sum(panels) - 0.08
            q = b.rect(a + W * 0.17, lo + 0.05, a + W * 0.83, lo + hh)
            b.sink(q, 0.03, 0.55)
            q2 = b.rect(a + W * 0.30, lo + 0.16, a + W * 0.70, lo + hh - 0.11)
            b.lift(q2, 0.03, 0.5, 0.25, 0.03)
            lo += hh + 0.08
        if i:
            b.mul(b.line([(a, v0), (a, v1)], 0.035), 0.35)
    b.mix(b.oval(u0 + W * (leaves - 1) + 0.09, v0 + (v1 - v0) * 0.44, 0.035, 0.035), (190, 160, 90))
    b.grime(v0, 0.35, 0.5)
    b.shade_box(m, v1, 0.6, 0.55)
    b.sink(m, 0.05, 0.4)


def mouldings(b, bands):
    """Horizontal mouldings: [(v0, v1, colour or None, kind)], kind: flat | round | cove | corona."""
    v = b.rows() * np.ones((1, b.w), np.float32)
    for v0, v1, colour, kind in bands:
        m = ((v >= v0) & (v < v1)).astype(np.float32)
        if colour is not None:
            b.mix(m, colour)
        t = np.clip((v - v0) / max(v1 - v0, 1e-6), 0, 1)
        f = {"flat": 1 + 0.10 * (t > 0.8) - 0.18 * (t < 0.12), "round": 0.72 + 0.5 * np.sin(np.pi * np.clip(t * 0.85 + 0.15, 0, 1)),
             "cove": 0.52 + 0.45 * t, "corona": 1.08 - 0.30 * (t < 0.15) + 0.12 * (t > 0.75)}[kind]
        b.a *= (1 + m * (f - 1))[:, :, None]


# --------------------------------------------------------------------------------------------------
# the gate

def castle(b, cu, v0, k):
    """A metope's round tower: a flared foot, courses, a corbelled ring, battlements, a turret."""
    P = lambda pts: b.poly([(cu + x * k, v0 + y * k) for x, y in pts])  # noqa: E731
    body = P([(-0.36, 0.0), (0.36, 0.0), (0.24, 0.30), (0.22, 0.62), (-0.22, 0.62), (-0.24, 0.30)])
    b.mul(body, 1.10)
    b.lift(body, 0.09, 0.8, 0.5, 0.07)
    for y in (0.10, 0.22, 0.34, 0.46):
        b.mul(b.line([(cu - 0.30 * k, v0 + y * k), (cu + 0.30 * k, v0 + y * k)], 0.022) * body, 0.62)
    top = P([(-0.27, 0.62), (0.27, 0.62), (0.29, 0.76), (-0.29, 0.76)])
    b.mul(top, 1.16)
    b.lift(top, 0.04, 0.8, 0.5, 0.05)
    for x in (-0.24, -0.08, 0.08, 0.24):
        m = P([(x - 0.05, 0.76), (x + 0.05, 0.76), (x + 0.05, 0.86), (x - 0.05, 0.86)])
        b.mul(m, 1.14)
        b.lift(m, 0.02, 0.7, 0.4, 0.03)
    m = P([(-0.13, 0.84), (0.13, 0.84), (0.13, 1.02), (-0.13, 1.02)])
    b.mul(m, 1.1)
    b.lift(m, 0.04, 0.7, 0.4, 0.04)


def shield_trophy(b, cu, cv, k):
    """A metope's trophy: a round shield with its boss over crossed weapons."""
    for a in (0.8, 2.34, 3.94, 5.48):
        x, y = math.cos(a), math.sin(a)
        q = b.line([(cu, cv), (cu + 0.58 * k * x, cv + 0.58 * k * y)], 0.13 * k)
        b.mul(q, 1.14 if x * y > 0 else 1.34)      # the light runs along these two, and hides them
        b.lift(q, 0.04, 0.8, 0.5, 0.05)
        q = b.oval(cu + 0.52 * k * x, cv + 0.52 * k * y, 0.11 * k, 0.11 * k)
        b.mul(q, 1.12)
        b.lift(q, 0.04, 0.8, 0.45, 0.04)
    for rad, f in ((0.38, 1.12), (0.27, 0.9), (0.13, 1.18)):
        o = b.oval(cu, cv, rad * k, rad * k)
        b.mul(o, f)
        b.lift(o, 0.05, 0.9, 0.5, 0.05)


def triglyph(b, cu, v0, v1, w):
    """Three upright bands between two glyphs, a cap over them and the drops under the fillet."""
    t = b.rect(cu - w / 2, v0, cu + w / 2, v1)
    b.mul(t, 1.10)
    b.lift(t, 0.04, 0.6, 0.45, 0.06)
    for q in (-0.5, -0.17, 0.17, 0.5):
        half = 0.035 if abs(q) == 0.5 else 0.055
        b.mul(b.rect(cu + q * w - half, v0 + 0.02, cu + q * w + half, v1 - 0.16), 0.42)
    b.lift(b.rect(cu - w / 2 - 0.02, v1 - 0.13, cu + w / 2 + 0.02, v1), 0.03, 0.6, 0.35, 0.04)
    for i in range(6):
        x = cu - w / 2 + w * (i + 0.5) / 6
        q = b.poly([(x - 0.025, v0 - 0.13), (x + 0.025, v0 - 0.13), (x + 0.04, v0 - 0.25), (x - 0.04, v0 - 0.25)])
        b.mul(q, 1.1)
        b.lift(q, 0.015, 0.6, 0.45, 0.03)


def stain(b, u, v, width, length, k=0.35, colour=(0.52, 0.48, 0.42)):
    """One dark run of rain and lichen below a joint or a ledge."""
    y, x = b.rows(), b.cols()
    w = width * (1 + 0.5 * b.noise(0.4, 0.8))
    m = np.clip(1 - np.abs(x - u) / np.maximum(w, 1e-3), 0, 1) ** 0.7 * np.clip(1 - (v - y) / (length * (0.7 + 0.5 * b.noise(0.12, 3.0))), 0, 1) * (y <= v)
    self_ = np.clip(m, 0, 1)[:, :, None]
    b.dirt *= 1 - k * self_ * (1 - np.asarray(colour, np.float32)) * 2


def courses(b, u0, u1, v0, v1, n, joint, k, dark):
    c = (v1 - v0) / n
    for j in range(n):
        b.block([(u0, v0 + j * c), (u1, v0 + j * c), (u1, v0 + (j + 1) * c), (u0, v0 + (j + 1) * c)], joint, k, dark)


def seam(b, pts, k=0.55, w=0.02):
    """A fine joint between two dressed stones. It lies on the dirt's layer: a repaint would take it for
    the edge of a block, and thicken it."""
    b.ink(b.line(pts, w), k)


def beds(b, u0, u1, v0, v1, n, k=0.62, w=0.016, ends=()):
    """Smooth ashlar: the hair lines of its beds, and an upright joint in every other course at `ends`."""
    c = (v1 - v0) / n
    for j in range(1, n):
        seam(b, [(u0, v0 + j * c), (u1, v0 + j * c)], k, w)
    for j in range(n):
        for i, u in enumerate(ends):
            if (i + j) % 2:
                seam(b, [(u, v0 + j * c), (u, v0 + (j + 1) * c)], k, w)


def paint_gate(name, b, opt):
    S = LIME
    if name == "front":
        # smooth stone; only the wall beside the arch is cut in long courses, their fine joints bending
        # towards the arch over its spring
        X, AH, SP, H, E = 5.4, 2.2, 6.95, 10.45, 4.75
        r0, r1 = AH + 0.6, AH + 1.5
        b.weather(0.06)
        for s in (-1, 1):
            u = lambda x: X + s * x  # noqa: E731,B023
            c = SP / 11
            for j in range(1, 12):
                seam(b, [(u(r0), j * c), (u(E), j * c)], 0.38, 0.024)
            seam(b, [(u(r0), 0), (u(r0), SP - 0.4)], 0.5, 0.024)       # the plain jamb under the impost
            seam(b, [(u(E), 0), (u(E), H)], 0.5, 0.024)
            for v in (2.45, 9.05, 9.3):         # the plain strip beyond the columns: its base, a string course
                seam(b, [(u(E), v), (u(X), v)], 0.55, 0.024)
            for a in (math.radians(q) for q in (12, 24, 36, 48, 60, 72, 83.5)):
                p = (u(r0 * math.cos(a)), SP + r0 * math.sin(a))
                if SP + r1 * math.sin(a) < H - 0.6:
                    q = (u(r1 * math.cos(a)), SP + r1 * math.sin(a))
                    seam(b, [p, q, (u(E), q[1])], 0.38, 0.026)
                else:
                    seam(b, [p, (u((H - SP) / math.tan(a)), H)], 0.38, 0.026)
        b.shade(H, 1.4, 0.45)
        b.streaks(H, 3.5, 0.13)
        for x in (1.1, 4.4, 6.5, 9.8):
            stain(b, x, H, 0.25, 2.2, 0.18)
        b.grime(0.0, 0.9, 0.28)
    elif name == "side":
        b.weather(0.06)
        beds(b, 0, b.W, 2.45, 9.05, 6, 0.72)
        for v in (2.45, 9.05, 9.3):
            seam(b, [(0, v), (b.W, v)], 0.5, 0.03)
        b.shade(10.45, 1.3, 0.42)
        b.streaks(10.45, 4, 0.15)
        stain(b, 0.8, 10.45, 0.3, 3.5, 0.2)
        b.grime(0.0, 1.0, 0.3)
    elif name == "pillar":
        # a smooth pilaster over a plain base, between two narrow strips cut by fine joints
        w = 2.25
        b.weather(0.06)
        beds(b, 0.40, w - 0.40, 0.95, 6.85, 6, 0.70)
        for x0, x1 in ((0, 0.40), (w - 0.40, b.W)):
            for k in range(1, 11):
                seam(b, [(x0, 0.95 + k * 0.536), (x1, 0.95 + k * 0.536)], 0.38, 0.024)
        for x in (0.40, w - 0.40):
            seam(b, [(x, 0.95), (x, 6.85)], 0.45, 0.026)
        seam(b, [(0, 0.95), (b.W, 0.95)], 0.5, 0.024)
        b.shade(6.85, 0.8, 0.42)
        b.streaks(6.85, 2.6, 0.15)
        stain(b, 0.7, 6.85, 0.3, 2.4, 0.2)
        b.grime(0.0, 0.8, 0.3)
    elif name == "lintel":
        W = 3.3
        b.weather(0.07)
        for x in (0.5, 1.05, 2.25, 2.8):        # a flat arch, its joints leaning towards the key
            seam(b, [(x - 0.42 * (x - W / 2) / (W / 2), 0), (x, 1.05)], 0.45, 0.024)
        b.shade(1.05, 0.4, 0.35)
        for x in (0.5, 1.4, 2.6):
            stain(b, x, 1.05, 0.22, 0.85, 0.26, (0.62, 0.50, 0.36))
    elif name == "soffit":
        b.weather(0.06)
        beds(b, 0, b.W, 0, b.H, 9)
        b.mul(np.ones((b.h, b.w), np.float32), 0.80)
        b.grime(0.0, 0.9, 0.25)
    elif name == "plinth":
        b.weather(0.06)
        seam(b, [(0, 0.55), (b.W, 0.55)], 0.55, 0.022)
        b.streaks(b.H, 1.4, 0.14)
        b.grime(0.0, 0.6, 0.32)
    elif name == "column":
        v = b.rows() * np.ones((1, b.w), np.float32)
        beds(b, 0, b.W, 0.62, 7.24, 4, 0.74)
        for v0, v1, f in ((0, 0.22, 0.95), (0.22, 0.45, 1.08), (0.45, 0.62, 0.80), (7.24, 7.32, 0.62), (7.32, 7.5, 1.05), (7.5, 7.79, 1.15)):
            b.a *= (1 + ((v >= v0) & (v < v1)) * (f - 1))[:, :, None]
        b.weather(0.05)
        b.shade(7.3, 0.9, 0.34)
        b.streaks(7.2, 3.0, 0.11)
        for x in (0.5, 1.7, 2.9):
            stain(b, x, 7.2, 0.22, 2.0, 0.12)
        b.grime(0.0, 0.7, 0.2)
    elif name == "frieze":
        X = b.W / 2
        for u in (1.6, 9.2):
            seam(b, [(u, 0), (u, 0.5)])
        field = b.rect(0, 0.68, b.W, 1.96)
        b.mix(b.rect(0, 0.60, b.W, 2.0), S)          # only the band of figures is limestone
        b.mix(field, tuple(c * 0.80 for c in S))
        for s in (-1, 1):
            castle(b, X + s * 3.68, 0.70, 1.15)
            shield_trophy(b, X + s * 2.22, 1.30, 0.86)
            for u in (2.95, 4.42):
                triglyph(b, X + s * u, 0.68, 1.94, 0.62)
            triglyph(b, X + s * 5.08, 0.68, 1.94, 0.5)
        b.weather(0.09)
        b.shade(2.0, 0.55, 0.55)
        b.streaks(1.95, 1.4, 0.18)
        b.shade(0.55, 0.12, 0.45)
    elif name == "tablet":
        b.lift(b.rect(0.05, 0.36, b.W - 0.05, b.H - 0.05), 0.05, 0.7, 0.4, 0.05)
        i = b.rect(0.17, 0.48, b.W - 0.17, b.H - 0.16)
        b.mix(i, tuple(min(255, c * 1.08) for c in S))
        b.sink(i, 0.045, 0.8)
        g = b.rect(0.95, 0.05, b.W - 0.95, 0.30)            # the carved garland under it
        b.mul(g, 1.08)
        b.lift(g, 0.05, 0.8, 0.5, 0.05)
        for n in range(11):
            q = b.oval(1.06 + n * 0.138, 0.175, 0.06, 0.09)
            b.lift(q, 0.025, 0.9, 0.5, 0.03)
        b.weather(0.05)
        b.ink(b.text(["CAROLVS III APERTA VIA PORTA STRVCTA", "COMMODITATI AC ORNAMENTO PVBLICO", "CONSVLTVM VOLVIT ANNO MDCCLXXV"], b.W / 2, 1.20, 0.138, 0.26), (0.24, 0.22, 0.20))
        b.shade(b.H, 0.30, 0.35)
        b.shade(0.36, 0.14, 0.5)
    elif name == "mask":
        # a bearded head with a band over its brow
        cu, cv = b.W / 2, 0.56
        b.mul(b.oval(cu, cv - 0.04, 0.40, 0.50), 0.72)
        for i in range(17):
            a = 2 * math.pi * i / 17
            q = b.oval(cu + 0.27 * math.cos(a), cv + 0.02 + 0.36 * math.sin(a), 0.085, 0.10)
            b.mul(q, 1.06)
            b.lift(q, 0.03, 0.9, 0.45, 0.03)
        for x, y, h in ((-0.16, -0.30, 0.16), (-0.08, -0.36, 0.18), (0.0, -0.39, 0.19), (0.08, -0.36, 0.18), (0.16, -0.30, 0.16)):
            q = b.oval(cu + x, cv + y, 0.055, h)
            b.mul(q, 1.08)
            b.lift(q, 0.03, 0.9, 0.45, 0.03)
        face = b.oval(cu, cv + 0.04, 0.21, 0.29)
        b.mul(face, 1.22)
        b.lift(face, 0.07, 0.7, 0.4, 0.04)
        band = b.line([(cu - 0.24, cv + 0.24), (cu, cv + 0.29), (cu + 0.24, cv + 0.24)], 0.07)
        b.lift(band, 0.02, 0.8, 0.4, 0.03)
        for s in (-1, 1):
            b.mul(b.oval(cu + s * 0.095, cv + 0.10, 0.055, 0.032), 0.34)
            b.lift(b.line([(cu + s * 0.03, cv + 0.14), (cu + s * 0.17, cv + 0.17)], 0.045), 0.02, 0.9, 0.35, 0.03)
            b.lift(b.oval(cu + s * 0.12, cv - 0.02, 0.06, 0.055), 0.04, 0.6, 0.0)
            b.lift(b.line([(cu + s * 0.01, cv - 0.10), (cu + s * 0.15, cv - 0.15)], 0.05), 0.02, 0.9, 0.35, 0.03)
        b.lift(b.poly([(cu - 0.03, cv + 0.14), (cu + 0.03, cv + 0.14), (cu + 0.065, cv - 0.05), (cu - 0.065, cv - 0.05)]), 0.03, 0.9, 0.5, 0.03)
        b.mul(b.oval(cu, cv - 0.15, 0.075, 0.03), 0.3)
        b.weather(0.08)
    elif name == "tympanum":
        # a smooth field inside two raised frames
        X, H = b.W / 2, b.H
        b.weather(0.06)
        for m, k in ((0.0, 0.0), (0.62, 0.035)):
            q = b.poly([(1.30 + m * 1.9, 0.22 + m * 0.22), (b.W - 1.30 - m * 1.9, 0.22 + m * 0.22), (X, H * 0.84 - m * 0.42)])
            b.mul(q, 0.96)
            b.sink(q, 0.045, 0.8)
        seam(b, [(X - 1.2, 0.72), (X + 1.2, 0.72)], 0.62, 0.016)
        b.shade(H, 1.4, 0.34)
        b.streaks(H, 1.5, 0.12)
        b.grime(0.0, 0.4, 0.22)
    elif name == "entab":
        mouldings(b, [(0, 0.19, None, "round"), (0.19, 0.71, None, "cove"), (0.71, 0.91, None, "corona"), (0.91, 1.05, None, "round")])
        u = 0.25
        while u < b.W:                      # mutules under the corona
            m = b.rect(u, 0.34, u + 0.52, 0.64)
            b.mul(m, 1.12)
            b.lift(m, 0.035, 0.5, 0.4, 0.04)
            u += 0.8
        for k in range(int(b.W / 1.9) + 1):
            b.mul(b.line([(k * 1.9 + 0.4, 0.71), (k * 1.9 + 0.4, 1.05)], 0.025), 0.55)
        b.mul(np.ones((b.h, b.w), np.float32), 0.88)
        b.weather(0.10)
        for k in range(int(b.W / 0.7)):     # black lichen on its upper edge
            stain(b, k * 0.7 + b.rng.uniform(0, 0.5), 1.05, b.rng.uniform(0.15, 0.4), b.rng.uniform(0.2, 0.6), 0.35)
    elif name == "stone":
        mouldings(b, [(0, 0.10, None, "flat"), (0.10, 0.24, None, "round"), (0.24, 0.40, None, "cove"), (0.40, 0.56, None, "round"), (0.56, b.H, None, "flat")])
        b.mul(np.ones((b.h, b.w), np.float32), 0.93)
        b.weather(0.08)
        for v in (0.10, 0.40, 0.56):
            seam(b, [(0, v), (b.W, v)], 0.5, 0.022)
        for k in range(8):
            stain(b, k * 0.5 + b.rng.uniform(0, 0.4), b.H, b.rng.uniform(0.1, 0.3), b.rng.uniform(0.3, 0.9), 0.24)
    elif name == "roof":
        b.weather(0.10)
        beds(b, 0, b.W, 0, b.H, 6, 0.5, 0.022, [b.W * k / 4 for k in range(1, 4)])
        b.streaks(b.H, 6, 0.2)
    elif name == "cloth":
        v, u = b.rows(), b.cols()
        ph = (u * 1.0 + 0.10 * np.sin(v * 2.4)) * 15.0 + 1.1 * b.noise(0.9)
        f = np.sin(ph) + 0.45 * np.sin(2.1 * ph + 1.0)
        b.a *= (1 + 0.15 * f + 0.10 * b.noise(0.3, 1.0))[:, :, None]
        b.weather(0.08)
        b.shade(b.H, 0.4, 0.3)
        b.grime(0.0, 0.5, 0.4)
    elif name == "arms":
        # an oval shield with a raised rim and a boss on a cross of straps
        cu, cv = b.W / 2, b.H / 2
        b.mul(np.ones((b.h, b.w), np.float32), 0.92)
        q = b.oval(cu, cv, 0.62, 0.80)
        b.mix(q, tuple(min(255, c * 1.02) for c in S))
        b.lift(q, 0.05, 0.8, 0.4, 0.05)
        i = b.oval(cu, cv, 0.51, 0.68)
        b.sink(i, 0.05, 0.9)
        b.mul(i, 0.92)
        for q in (b.rect(cu - 0.07, cv - 0.66, cu + 0.07, cv + 0.66) * i, b.rect(cu - 0.5, cv - 0.07, cu + 0.5, cv + 0.07) * i, b.oval(cu, cv, 0.19, 0.22), b.oval(cu, cv, 0.09, 0.11)):
            b.mul(q, 1.10)
            b.lift(q, 0.035, 0.8, 0.5, 0.045)
        b.weather(0.10)
        b.streaks(cv + 0.6, 0.9, 0.2)
    elif name == "carved":
        # a cuirass: breast and belly plates, straps, a skirt of lames
        v, u = b.rows(), b.cols()
        b.a *= (1 + 0.22 * np.sin(u * math.pi * 2 / 0.25) * (v < 0.55))[:, :, None]
        for y, f in ((0.55, 0.5), (0.95, 0.72), (1.55, 0.6), (1.78, 0.6)):
            b.mul(b.line([(0, y), (b.W, y)], 0.045), f)
        for s in (0.25, 0.75, 1.25, 1.75):
            q = b.oval(s, 1.24, 0.19, 0.24)
            b.mul(q, 1.06)
            b.lift(q, 0.08, 0.8, 0.35, 0.05)
        for s in range(9):
            q = b.oval(0.11 + s * 0.222, 1.67, 0.05, 0.05)
            b.lift(q, 0.02, 0.9, 0.5, 0.03)
        b.weather(0.11)
        b.grime(0.0, 0.35, 0.45)
    elif name == "barrel":
        mouldings(b, [(0, 0.2, None, "round"), (0.2, 0.75, None, "flat"), (0.75, 0.9, None, "round"), (0.9, 1.35, None, "flat"), (1.35, b.H, None, "round")])
        b.weather(0.1)


GATE_COLOURS = {n: LIME for n in ("tablet", "mask", "cloth", "arms", "carved", "barrel")}


# --------------------------------------------------------------------------------------------------
# the chapel

def quoins(b, u0, u1, v0, v1, course=0.45, flip=False):
    n = round((v1 - v0) / course)
    c = (v1 - v0) / n
    for j in range(n):
        w = (u1 - u0) * (1.0 if j % 2 else 0.68)
        a, z = (u1 - w, u1) if flip else (u0, u0 + w)
        m = b.rect(a, v0 + j * c, z, v0 + (j + 1) * c)
        b.mix(m, GREY)
        b.lift(m, 0.03, 0.3, 0.3, 0.05)
        b.block([(a, v0 + j * c), (z, v0 + j * c), (z, v0 + (j + 1) * c), (a, v0 + (j + 1) * c)], 0.03, 0.10)


def base_course(b, h, u0=0.0, u1=None):
    u1 = b.W if u1 is None else u1
    b.mix(b.rect(u0, 0, u1, h), GREY)
    b.blocks(u0, 0, u1, h - 0.16, h - 0.16, 1.3, 0.03, 0.08)
    b.lift(b.rect(u0, h - 0.16, u1, h), 0.04, 0.4, 0.0)


def pilaster(b, u0, u1, top):
    m = b.rect(u0, 0, u1, top)
    b.mul(m, 1.04)
    b.lift(m, 0.06, 0.30, 0.35, 0.14)
    base_course(b, 1.25, u0, u1)
    for v0, v1 in ((1.25, 1.42), (1.42, 1.55)):
        q = b.rect(u0 - 0.03, v0, u1 + 0.03, v1)
        b.mix(q, LIME, 0.8)
        b.lift(q, 0.03, 0.4, 0.25, 0.04)
    for v0, v1, e in ((top - 0.95, top - 0.86, 0.02), (top - 0.62, top - 0.45, 0.04), (top - 0.45, top - 0.2, 0.08)):
        q = b.rect(u0 - e, v0, u1 + e, v1)
        b.mix(q, LIME, 0.75)
        b.lift(q, 0.03, 0.4, 0.3, 0.05)


def paint_chapel(name, b, opt):
    C = PLASTER[opt.plaster]
    if name == "front":
        A, H = 3.9, 10.0
        b.weather(0.10)
        base_course(b, 1.25)
        for s in (-1, 1):
            lo, hi = sorted((A + s * (A - 1.35), A + s * (A + 0.2)))
            pilaster(b, lo, hi, H)
            lo, hi = sorted((A + s * (A - 2.35), A + s * (A - 1.55)))
            pilaster(b, lo, hi, H)
        # the door's stone frame, its lintel on two brackets, the plain band over it
        f = b.rect(A - 1.42, 0, A + 1.42, 3.8)
        b.mix(f, LIME)
        b.lift(f, 0.05, 0.4, 0.4, 0.1)
        i = b.rect(A - 1.16, 0, A + 1.16, 3.52)
        b.mul(i, 0.9)
        b.lift(b.rect(A - 1.16, 0, A - 1.0, 3.52), 0.03, 0.4, 0.0)
        b.lift(b.rect(A + 1.0, 0, A + 1.16, 3.52), 0.03, 0.4, 0.0)
        for s in (-1, 1):
            q = b.rect(A + s * 1.29 - 0.11, 2.95, A + s * 1.29 + 0.11, 3.65)
            b.mul(q, 1.1)
            b.lift(q, 0.04, 0.7, 0.45, 0.06)
        door(b, A - 1.0, 0.0, A + 1.0, 3.35)
        # the window: a pale marble frame with a cap
        q = b.rect(A - 1.15, 8.15, A + 1.15, 8.38)
        b.mix(q, LIME)
        b.lift(q, 0.04, 0.5, 0.45, 0.1)
        window(b, A - 0.65, 5.7, A + 0.65, 7.9, tuple(min(255, c * 1.08) for c in LIME), 0.24, bars=(4, 6))
        q = b.rect(A - 0.98, 5.32, A + 0.98, 5.5)
        b.mix(q, LIME)
        b.lift(q, 0.04, 0.5, 0.4, 0.08)
        b.shade(H, 1.5, 0.45)
        b.streaks(H, 4.0, 0.20)
        b.streaks(5.3, 1.0, 0.18, A - 1.0, A + 1.0)
        b.grime(0.0, 1.1, 0.40)
    elif name in ("wing_front", "wing_side"):
        H = 4.5
        b.weather(0.12)
        base_course(b, 0.62)
        if name == "wing_front":
            quoins(b, b.W - 0.95, b.W, 0.0, 4.25, flip=True)
            f = b.rect(1.35 - 0.2, 0, 2.45 + 0.2, 2.7)
            b.mix(f, GREY)
            b.lift(f, 0.04, 0.35, 0.4, 0.08)
            door(b, 1.35, 0.0, 2.45, 2.5, (92, 44, 32), 1, (0.5, 0.35))
            o = b.oval(1.9, 3.35, 0.36, 0.36)
            b.mix(o, GREY)
            b.lift(o, 0.04, 0.4, 0.35, 0.06)
            o = b.oval(1.9, 3.35, 0.23, 0.23)
            b.mix(o, IRON)
            b.sink(o, 0.04, 0.6)
            window(b, 4.6, 1.0, 5.7, 3.2, GREY, 0.2)
        else:
            quoins(b, 0.0, 0.9, 0.0, 4.25)
            for i in range(5):
                window(b, 1.2 + 2.6 * i, 1.0, 2.3 + 2.6 * i, 3.2, GREY, 0.18)
        b.shade(H - 0.1, 0.8, 0.5)
        b.streaks(H - 0.2, 2.2, 0.22)
        b.grime(0.0, 1.0, 0.45)
    elif name == "body":
        b.weather(0.12)
        for u in (0.0, b.W - 0.6):
            m = b.rect(u, 0, u + 0.6, b.H)
            b.mul(m, 1.04)
            b.lift(m, 0.05, 0.25, 0.25, 0.08)
        window(b, 3.55, 1.6, 5.05, 4.3, tuple(c * 1.02 for c in C), 0.16, bars=(4, 6), arch=0.3, glass=(40, 40, 40))
        b.shade(b.H, 1.2, 0.5)
        b.streaks(b.H, 3.0, 0.24)
        b.grime(0.0, 0.7, 0.3)
    elif name == "entab":
        mouldings(b, [(0, 0.11, GREY, "round"), (0.11, 0.8, None, "flat"), (0.8, 1.42, GREY, "cove"), (1.42, 1.6, GREY, "corona"), (1.6, b.H, LEAD, "round")])
        for k in range(int(b.W / 1.5) + 1):
            b.mul(b.line([(k * 1.5 + 0.3, 0.8), (k * 1.5 + 0.3, 1.6)], 0.025), 0.62)
        b.weather(0.11)
        b.shade(0.8, 0.45, 0.45)
        b.streaks(1.5, 0.6, 0.2)
    elif name == "stone":
        mouldings(b, [(0, 0.12, None, "flat"), (0.12, 0.34, None, "flat"), (0.34, 0.5, None, "round"), (0.5, b.H, None, "flat")])
        b.weather(0.11)
        b.streaks(b.H, 0.9, 0.18)
    elif name == "hood":
        b.weather(0.08)
        arc = [(3.1 * i / 12, 0.75 * math.sin(math.pi * i / 12)) for i in range(13)]
        rim = b.line(arc, 0.30)
        b.mix(rim, LIME)
        b.lift(rim, 0.04, 0.5, 0.45, 0.06)
        m = b.rect(0, 0, 3.1, 0.13)
        b.mix(m, LIME)
        b.lift(m, 0.03, 0.4, 0.3, 0.04)
    elif name == "tympanum":
        b.weather(0.10)
        w = b.W * 0.985 / 1.17
        t = b.poly([(1.1, 0.16), (w - 1.1, 0.16), (w / 2, 1.05)])
        b.mix(t, C)
        b.sink(t, 0.05, 0.5)
        b.shade(b.H, 0.8, 0.3)
        b.streaks(b.H, 1.0, 0.15)
    elif name == "tiles":
        v, u = b.rows(), b.cols()
        P, R = 0.27, 0.42
        row = np.floor((b.H - v) / R)
        jit = 0.02 * b.noise(0.5)
        x = (u / P + jit) % 1.0
        ridge = np.sin(np.pi * x)
        y = ((b.H - v) / R) % 1.0
        n = np.floor(u / P).astype(int)
        tone = b.rng.normal(0, 1, (int(b.H / R) + 2, int(b.W / P) + 2)).astype(np.float32)
        tt = tone[np.clip(row.astype(int), 0, tone.shape[0] - 1), np.clip(n, 0, tone.shape[1] - 1)]
        f = (0.50 + 0.72 * ridge ** 0.8) * (0.86 + 0.24 * y) * (1 + 0.11 * tt)
        f = np.where(y > 0.88, f * 0.62, f)
        b.a *= np.stack([f, f * (1 - 0.05 * np.clip(-tt, 0, 2)), f * (1 - 0.03 * tt)], 2)
        pale = np.clip(b.noise(1.2) * 0.8 + b.noise(0.35) * 0.6 - 0.25, 0, 1)
        b.mix(pale * (ridge > 0.35), (176, 128, 88), 0.38)
        moss = np.clip(b.noise(0.9) * 0.9 + b.noise(0.25) * 0.7 - 0.45, 0, 1)
        b.mix(moss, (92, 84, 52), 0.45)
        b.weather(0.10)
        b.shade(b.H, 0.7, 0.35)
    elif name in ("lead", "leadroof", "cap"):
        v, u = b.rows(), b.cols()
        step = {"lead": b.W / 4, "leadroof": 0.7, "cap": b.W / 2}[name]
        x = (u / step) % 1.0
        rib = np.exp(-((x - 0.5) / 0.07) ** 2)
        b.a *= (1 + 0.30 * np.roll(rib, -max(1, round(0.02 * b.d)), 1) - 0.34 * np.roll(rib, max(1, round(0.05 * b.d)), 1))[:, :, None]
        for j in range(1, int(b.H / 1.3) + 1):
            b.mul(b.line([(0, j * 1.3), (b.W, j * 1.3)], 0.025), 0.72)
        b.weather(0.13, -0.2)
        pale = np.clip(b.noise(0.2, 1.8) * 0.8 + b.noise(0.6) * 0.5 - 0.1, 0, 1)
        b.mix(pale, (168, 172, 172), 0.35)
        rust = np.clip(b.noise(0.5, 1.4) - 0.35, 0, 1)
        b.mix(rust, (120, 104, 84), 0.35)
        if name == "leadroof":
            b.shade(b.H, 0.9, 0.35)
    elif name == "drum":
        b.weather(0.10)
        mouldings(b, [(0, 0.14, GREY, "round"), (0.92, b.H, GREY, "corona")])
        b.shade(0.92, 0.4, 0.45)
        b.streaks(0.9, 0.7, 0.22)
        b.grime(0.12, 0.3, 0.35)
    elif name == "lantern":
        cu = b.W / 2
        b.weather(0.08)
        k = 1.08 / 1.4                      # the shaft is narrower than the cornice the width was taken from
        mouldings(b, [(0, 0.27, LEAD, "flat"), (2.3, 2.7, LIME, "round")])
        for s in (-1, 1):
            q = b.rect(cu + s * 0.42 - 0.1, 0.4, cu + s * 0.42 + 0.1, 2.3)
            b.mul(q, 1.08)
            b.lift(q, 0.03, 0.5, 0.4, 0.04)
        o = b.arch(cu, 0.27 * k / 0.77, 0.5, 1.85)
        b.mix(o, (44, 42, 42))
        b.sink(o, 0.04, 0.6)
        b.mix(b.line([(cu, 0.5), (cu, 2.1)], 0.03) * o, (96, 86, 70))
        b.shade(2.3, 0.4, 0.4)
    elif name == "turret":
        cu = b.W / 2
        b.weather(0.10)
        f = b.arch(cu, 0.45, 0.35, 1.45)
        b.mix(f, LIME, 0.8)
        b.lift(f, 0.03, 0.4, 0.35, 0.05)
        o = b.arch(cu, 0.33, 0.4, 1.42)
        b.mix(o, (38, 36, 36))
        b.sink(o, 0.05, 0.6)
        bell = b.poly([(cu - 0.2, 0.72), (cu - 0.13, 0.95), (cu - 0.1, 1.2), (cu + 0.1, 1.2), (cu + 0.13, 0.95), (cu + 0.2, 0.72)])
        b.mix(bell, (120, 96, 52))
        b.lift(bell, 0.05, 0.9, 0.0)
        b.mix(b.line([(cu - 0.32, 1.3), (cu + 0.32, 1.3)], 0.06), (86, 62, 40))
        b.shade(b.H, 0.6, 0.45)
        b.streaks(b.H, 1.4, 0.25)
        b.grime(0.0, 0.4, 0.35)
    elif name == "reveal":
        b.weather(0.10)
        b.mul(np.ones((b.h, b.w), np.float32), 0.72)


# --------------------------------------------------------------------------------------------------
# the station

CREAM, OLIVE, SLATE, ZINC, RUST, MARBLE, FRAME = (204, 192, 164), (146, 146, 126), (88, 84, 80), (152, 154, 152), (112, 70, 48), (142, 88, 70), (196, 190, 172)


def glazing(b, u0, v0, u1, v1, nx, ny, glass=(44, 50, 54), bar=(150, 144, 130), w=0.045, arch=False):
    """Glass in a grid of thin iron bars, darker under its head, with the sky low in it."""
    half = (u1 - u0) / 2
    m = b.arch((u0 + u1) / 2, half, v0, v1 - half) if arch else b.rect(u0, v0, u1, v1)
    b.mix(m, glass)
    pn = b.rng.normal(0, 1, (ny + 1, nx + 1))
    for i in range(nx):
        for j in range(ny):
            c = b.rect(u0 + (u1 - u0) * i / nx, v0 + (v1 - v0) * j / ny, u0 + (u1 - u0) * (i + 1) / nx, v0 + (v1 - v0) * (j + 1) / ny)
            b.mul(c * m, 1 + 0.16 * pn[j, i] + 0.35 * (1 - (j + 0.5) / ny))
    g = np.zeros_like(m)
    for i in range(1, nx):
        x = u0 + (u1 - u0) * i / nx
        g = np.maximum(g, b.line([(x, v0), (x, v1)], w))
    for j in range(1, ny):
        y = v0 + (v1 - v0) * j / ny
        g = np.maximum(g, b.line([(u0, y), (u1, y)], w))
    b.mix(g * m, bar, 0.85)
    b.shade_box(m, v1, 0.5, 0.6)
    b.sink(m, 0.06, 0.6)


def paint_station(name, b, opt):
    U, H = b.W, b.H
    if name in ("bay", "middle", "pier", "tower"):
        # below, green grey stone in courses; a belt; cream stone above
        b.mix(b.rect(0, 0, U, 4.45), OLIVE)
        for v in np.linspace(0.9, 4.45, 8)[1:-1]:
            seam(b, [(0, v), (U, v)], 0.42, 0.028)
        courses(b, 0, U, 0.0, 0.9, 1, 0.05, 0.03, 0.4)
        b.lift(b.rect(-0.1, 0.78, U + 0.1, 0.92), 0.03, 0.6, 0.3, 0.04)
        beds(b, 0, U, 5.15, H, 9, 0.70)
        belt = b.rect(-0.1, 4.45, U + 0.1, 5.15)
        b.mul(belt, 1.05)
        b.lift(belt, 0.05, 0.5, 0.5, 0.10)
        b.mul(b.line([(0, 4.72), (U, 4.72)], 0.03), 0.6)
        b.mul(b.line([(0, 5.0), (U, 5.0)], 0.03), 0.7)
    if name == "bay":
        f = b.rect(0.38, 0, U - 0.38, 4.0)
        b.mix(f, FRAME)
        b.lift(f, 0.05, 0.4, 0.4, 0.08)
        glazing(b, 0.55, 2.75, U - 0.55, 3.82, 6, 2, bar=FRAME, w=0.06)
        for i in range(3):
            x0 = 0.55 + i * (U - 1.1) / 3
            x1 = x0 + (U - 1.1) / 3 - 0.08
            glazing(b, x0 + 0.05, 1.0, x1, 2.6, 2, 3, bar=FRAME, w=0.05)
            q = b.rect(x0 + 0.08, 0.12, x1 - 0.03, 0.86)
            b.mul(q, 0.9)
            b.sink(q, 0.03, 0.7)
        f = b.rect(0.45, 5.25, U - 0.45, 9.95)
        b.mul(f, 1.07)
        b.lift(f, 0.05, 0.5, 0.4, 0.08)
        w = (U - 1.3 - 2 * 0.42) / 3
        for i in range(3):
            x0 = 0.65 + i * (w + 0.42)
            glazing(b, x0, 5.4, x0 + w, 9.72, 3 if i == 1 else 2, 6)
        for i in range(2):
            x = 0.65 + w + i * (w + 0.42)
            q = b.rect(x + 0.04, 5.4, x + 0.38, 9.72)
            b.mul(q, 1.10)
            b.lift(q, 0.05, 0.6, 0.2, 0.05)
            for v in (5.62, 9.45):
                b.lift(b.rect(x - 0.02, v, x + 0.44, v + 0.16), 0.03, 0.7, 0.4, 0.05)
    elif name == "middle":
        X = U / 2
        for c in (-2.5, 0.0, 2.5):
            f = b.rect(X + c - 0.92, 0, X + c + 0.92, 3.85)
            b.mix(f, FRAME)
            b.lift(f, 0.05, 0.4, 0.4, 0.08)
            glazing(b, X + c - 0.74, 2.7, X + c + 0.74, 3.65, 4, 2, bar=FRAME, w=0.05)
            for s in (0, 1):
                x0 = X + c - 0.74 + s * 0.76
                glazing(b, x0, 1.0, x0 + 0.72, 2.58, 2, 3, bar=FRAME, w=0.05)
                q = b.rect(x0 + 0.04, 0.12, x0 + 0.68, 0.86)
                b.sink(q, 0.03, 0.7)
            f = b.arch(X + c, 0.92, 5.2, 8.35)
            b.mul(f, 1.08)
            b.lift(f, 0.05, 0.6, 0.4, 0.07)
            glazing(b, X + c - 0.74, 5.35, X + c + 0.74, 9.09, 4, 6, arch=True)
        band = b.rect(-0.1, 9.62, U + 0.1, 10.5)
        b.lift(band, 0.04, 0.5, 0.35, 0.06)
        b.ink(b.text(["ESTACION DEL NORTE"], X, 10.05, 0.50, 0.5), (0.24, 0.22, 0.20))
    elif name == "pier":
        q = b.rect(0.28, 5.7, U - 0.28, 9.8)
        b.lift(q, 0.05, 0.7, 0.0)
        q = b.rect(0.38, 5.82, U - 0.38, 9.68)
        b.sink(q, 0.05, 0.6)
        b.mul(b.rect(0, 9.95, U, 10.1), 1.12)
    elif name == "tower":
        X = U / 2
        for i in (-1, 0, 1):
            c = X + i * 0.82
            f = b.rect(c - 0.36, 1.25, c + 0.36, 3.85)
            b.mix(f, FRAME)
            b.lift(f, 0.03, 0.4, 0.35, 0.05)
            glazing(b, c - 0.27, 1.4, c + 0.27, 3.7, 2, 4)
        for u in (0.0, U - 0.34):
            q = b.rect(u, 5.15, u + 0.34, H)
            b.mul(q, 1.05)
            b.lift(q, 0.05, 0.4, 0.35, 0.07)
        f = b.arch(X, 1.22, 5.25, 8.45)
        b.mul(f, 1.08)
        b.lift(f, 0.07, 0.7, 0.45, 0.08)
        o = b.arch(X, 1.02, 5.4, 8.45)
        b.mix(o, tuple(0.86 * c for c in CREAM))
        b.sink(o, 0.05, 0.6)
        for i in (-1, 0, 1):
            c = X + i * 0.68
            glazing(b, c - 0.25, 5.5, c + 0.25, 7.0, 2, 3)
            top = 9.25 if i == 0 else 8.95
            glazing(b, c - 0.25, 7.62, c + 0.25, top, 2, 3)
        q = b.rect(X - 1.06, 7.06, X + 1.06, 7.55)         # the balustrade between them
        b.mul(q, 1.12)
        b.lift(q, 0.04, 0.6, 0.4, 0.05)
        for i in range(11):
            b.mul(b.rect(X - 0.95 + i * 0.185, 7.14, X - 0.87 + i * 0.185, 7.44), 0.5)
    if name in ("bay", "middle", "pier", "tower"):
        b.weather(0.075)
        b.shade(H, 0.9, 0.5)
        b.streaks(H, 3.0, 0.18)
        b.shade(4.45, 0.5, 0.45)
        b.streaks(4.45, 1.8, 0.2)
        for x in np.arange(0.2, U, 0.9):
            stain(b, x + b.rng.uniform(-0.2, 0.3), b.rng.choice((4.45, 5.15, H)), 0.16, b.rng.uniform(0.8, 2.2), 0.25)
        b.grime(0.0, 0.9, 0.5)
    elif name == "entab":
        mouldings(b, [(0, 0.12, None, "round"), (0.12, 0.62, None, "flat"), (0.62, 1.05, None, "cove"), (1.05, 1.3, None, "corona"), (1.3, H, None, "round")])
        u = 0.1
        while u < U:                        # the brackets under the cornice
            m = b.rect(u, 0.60, u + 0.22, 1.02)
            b.mul(m, 1.25)
            b.lift(m, 0.035, 0.8, 0.55, 0.06)
            u += 0.5
        b.weather(0.11)
        for k in range(int(U / 0.6)):
            stain(b, k * 0.6 + b.rng.uniform(0, 0.5), H, b.rng.uniform(0.12, 0.3), b.rng.uniform(0.3, 0.7), 0.35)
    elif name == "parapet":
        q = b.rect(0.3, 0.22, U - 0.3, H - 0.3)
        b.sink(q, 0.04, 0.6)
        b.lift(b.rect(-0.1, H - 0.2, U + 0.1, H), 0.04, 0.6, 0.4, 0.05)
        b.weather(0.10)
        b.streaks(H - 0.2, 0.9, 0.28)
        b.grime(0.0, 0.35, 0.4)
    elif name == "block":
        mouldings(b, [(0, 0.3, None, "flat"), (1.5, 1.72, None, "round"), (1.72, 2.1, None, "corona"), (2.1, H, None, "round")])
        q = b.rect(0.25, 0.45, U - 0.25, 1.4)
        b.sink(q, 0.04, 0.6)
        b.weather(0.10)
        b.streaks(H, 1.6, 0.25)
    elif name == "lunette":
        X = U / 2
        m = b.arch(X, X, 0.0, 0.001)
        b.mix(m, (44, 50, 54))
        n = b.noise(0.5)
        b.a *= (1 + m * (0.18 * n + 0.35 * (1 - b.rows() / H)))[:, :, None]
        for i in range(1, 16):
            b.mix(b.line([(i * U / 16, 0), (i * U / 16, H)], 0.04) * m, (150, 144, 130), 0.8)
        for j in range(1, 7):
            b.mix(b.line([(0, j * H / 7), (U, j * H / 7)], 0.04) * m, (150, 144, 130), 0.8)
        for s in (-1, 1):                   # two broad stone mullions
            q = b.rect(X + s * 1.28 - 0.22, 0, X + s * 1.28 + 0.22, H)
            b.mix(q, CREAM)
            b.lift(q, 0.05, 0.6, 0.5, 0.08)
        q = b.rect(X - 1.1, 0, X + 1.1, 2.35)
        b.mix(q, CREAM)
        b.lift(q, 0.05, 0.4, 0.0)
        b.weather(0.08)
        b.shade(H, 1.2, 0.4)
    elif name == "clock":
        c = U / 2
        b.weather(0.05)
        b.lift(b.oval(c, c, 0.88, 0.88), 0.06, 0.8, 0.0)
        f = b.oval(c, c, 0.68, 0.68)
        b.mix(f, (226, 220, 200))
        b.sink(f, 0.05, 0.8)
        for i in range(12):
            a = math.pi * i / 6
            b.ink(b.line([(c + 0.48 * math.cos(a), c + 0.48 * math.sin(a)), (c + 0.62 * math.cos(a), c + 0.62 * math.sin(a))], 0.07), 0.15)
        for a, L, w in ((math.radians(150), 0.34, 0.09), (math.radians(90), 0.50, 0.06)):
            b.ink(b.line([(c, c), (c + L * math.cos(a), c + L * math.sin(a))], w), 0.12)
    elif name == "arch":
        mouldings(b, [(0, 0.16, None, "round"), (0.16, 0.55, None, "flat"), (0.55, H, None, "corona")])
        for i in range(17):
            b.mul(b.line([(i * U / 16, 0.14), (i * U / 16, 0.56)], 0.03), 0.62)
        for i in range(32):
            q = b.rect(i * 0.25 + 0.04, 0.55, i * 0.25 + 0.17, 0.66)
            b.lift(q, 0.02, 0.8, 0.5, 0.04)
        b.weather(0.10)
        b.streaks(H, 0.7, 0.22)
    elif name == "stone":
        mouldings(b, [(0, 0.12, None, "flat"), (0.12, 0.34, None, "flat"), (0.34, 0.5, None, "round"), (0.5, H, None, "flat")])
        b.weather(0.10)
        b.streaks(H, 0.9, 0.18)
    elif name == "shield":
        c = U / 2
        q = b.poly([(c - 0.34, 1.12), (c + 0.34, 1.12), (c + 0.34, 0.6), (c, 0.16), (c - 0.34, 0.6)])
        b.mul(q, 1.12)
        b.lift(q, 0.06, 0.9, 0.5, 0.05)
        b.mul(b.line([(c, 0.2), (c, 1.1)], 0.035) + b.line([(c - 0.32, 0.7), (c + 0.32, 0.7)], 0.035), 0.6)
        b.weather(0.08)
    elif name == "slate":
        b.blocks(0, 0, U, H, 0.42, 0.55, 0.045, 0.11, 0.5)
        b.weather(0.16)
        moss = np.clip(b.noise(1.1) * 0.8 + b.noise(0.3) * 0.6 - 0.45, 0, 1)
        b.mix(moss, (104, 98, 74), 0.4)
        b.streaks(H, 4, 0.2)
    elif name in ("zinc", "cap"):
        v, u = b.rows(), b.cols()
        step = U / (6 if name == "zinc" else 2)
        rib = np.exp(-(((u / step) % 1.0 - 0.5) / 0.09) ** 2)
        b.a *= (1 + 0.30 * np.roll(rib, -1, 1) - 0.36 * np.roll(rib, max(1, round(0.05 * b.d)), 1))[:, :, None]
        for j in range(1, int(H / 0.9) + 1):
            b.mul(b.line([(0, j * 0.9), (U, j * 0.9)], 0.025), 0.74)
        b.weather(0.12, -0.2)
        pale = np.clip(b.noise(0.2, 1.6) * 0.8 + b.noise(0.6) * 0.5 - 0.1, 0, 1)
        b.mix(pale, (192, 194, 190), 0.35)
        if name == "cap":
            q = b.rect(U * 0.2, 0.15, U * 0.8, 0.8)
            b.mix(q, (50, 50, 50), 0.7)
            b.sink(q, 0.04, 0.6)
    elif name in ("drum_a", "drum_b"):
        X = U / 2
        beds(b, 0, U, 0.35, H, 7, 0.70)
        b.lift(b.rect(-0.1, 0, U + 0.1, 0.35), 0.04, 0.6, 0.3, 0.05)
        if name == "drum_a":
            for i in (-1, 0, 1):
                glazing(b, X + i * 0.58 - 0.2, 0.75, X + i * 0.58 + 0.2, 3.25, 2, 5)
            for i in (-1.5, -0.5, 0.5, 1.5):
                q = b.rect(X + i * 0.58 - 0.09, 0.6, X + i * 0.58 + 0.09, 3.45)
                b.mul(q, 1.12)
                b.lift(q, 0.03, 0.7, 0.3, 0.04)
            b.lift(b.rect(X - 1.05, 3.4, X + 1.05, 3.6), 0.03, 0.7, 0.4, 0.06)
        else:
            q = b.arch(X, 0.86, 0.6, 2.75)
            b.mul(q, 1.06)
            b.lift(q, 0.05, 0.6, 0.4, 0.06)
            q = b.arch(X, 0.72, 0.65, 2.75)
            b.sink(q, 0.05, 0.6)
            q = b.arch(X, 0.42, 1.0, 2.2)
            b.mul(q, 1.1)
            b.lift(q, 0.04, 0.6, 0.35, 0.04)
            glazing(b, X - 0.3, 1.1, X + 0.3, 2.5, 2, 4, arch=True)
        b.weather(0.08)
        b.shade(H, 0.7, 0.5)
        b.streaks(H, 2.2, 0.22)
        b.grime(0.35, 0.4, 0.3)
    elif name == "canopy":
        b.mix(b.rect(0, 0, U, H), (96, 92, 80))
        b.a *= (1 + 0.25 * b.noise(0.4))[:, :, None]
        for i in range(14):
            q = b.line([(i * U / 13, 0), (i * U / 13, H)], 0.07)
            b.mix(q, RUST, 0.95)
            b.lift(q, 0.02, 0.5, 0.4, 0.04)
        for j in range(5):
            b.mix(b.line([(0, 0.04 + j * (H - 0.08) / 4), (U, 0.04 + j * (H - 0.08) / 4)], 0.09), RUST, 0.95)
        b.weather(0.14)
    elif name in ("rust", "marble"):
        b.weather(0.14)
        if name == "marble":
            b.a *= (1 + 0.10 * np.sin(b.rows() * 9 + 3 * b.noise(0.4)))[:, :, None]
            b.mix(b.rect(0, 4.1, U, H), CREAM)
            b.shade(4.1, 0.5, 0.4)
    elif name == "reveal":
        b.weather(0.10)
        b.mul(np.ones((b.h, b.w), np.float32), 0.7)


def paint_side(name, b, opt):
    U, H = b.W, b.H
    W = WHITE
    if name == "bay":
        X = U / 2
        b.mix(b.rect(0, 0, U, 0.6), GREY)
        seam(b, [(0, 0.6), (U, 0.6)], 0.5, 0.03)
        for half, spring, v0 in ((1.10, 2.95, 0.6), (0.84, 2.95, 0.0)):      # the arch and its white frame
            m = b.arch(X, half, v0, spring)
            if half > 1:
                b.mix(m, W)
                b.lift(m, 0.06, 0.6, 0.5, 0.08)
            else:
                b.mix(m, FRAME)
                b.sink(m, 0.08, 0.8)
        glazing(b, X - 0.72, 2.35, X + 0.72, 3.66, 4, 3, arch=True, bar=FRAME, w=0.05)
        for s in (0, 1):
            glazing(b, X - 0.72 + s * 0.75, 0.75, X - 0.03 + s * 0.75, 2.2, 2, 3, bar=FRAME, w=0.05)
        belt = b.rect(-0.1, 4.22, U + 0.1, 4.66)
        b.mix(belt, W)
        b.lift(belt, 0.05, 0.6, 0.5, 0.09)
        seam(b, [(0, 4.44), (U, 4.44)], 0.6, 0.025)
        band = b.rect(-0.1, 6.98, U + 0.1, 7.16)
        b.mix(band, W)
        b.lift(band, 0.03, 0.5, 0.35, 0.05)
        f = b.rect(X - 0.92, 4.66, X + 0.92, 7.62)            # the window's white panel, its lintel on two brackets
        b.mix(f, W)
        b.lift(f, 0.05, 0.6, 0.45, 0.08)
        q = b.rect(X - 1.08, 7.42, X + 1.08, 7.66)
        b.mix(q, W)
        b.lift(q, 0.05, 0.8, 0.55, 0.08)
        for s in (-1, 1):
            q = b.rect(X + s * 0.86 - 0.11, 7.02, X + s * 0.86 + 0.11, 7.42)
            b.lift(q, 0.04, 0.8, 0.5, 0.05)
        o = b.rect(X - 0.60, 5.08, X + 0.60, 6.92)
        b.sink(o, 0.05, 0.7)
        glazing(b, X - 0.50, 5.18, X + 0.50, 6.82, 2, 4, bar=FRAME, w=0.05)
        b.weather(0.07)
        b.shade(H, 0.7, 0.5)
        b.shade(4.22, 0.45, 0.4)
        b.streaks(H, 2.4, 0.16)
        b.streaks(4.22, 1.4, 0.16)
        for x in (0.25, 1.5, 2.6):
            stain(b, x, b.rng.choice((4.22, H)), 0.18, b.rng.uniform(0.8, 1.8), 0.22)
        b.grime(0.0, 0.8, 0.42)
    elif name == "pilaster":
        for k in range(12):                 # white courses with sunk joints
            seam(b, [(0, 0.6 + k * 0.56), (U, 0.6 + k * 0.56)], 0.42, 0.04)
        b.mix(b.rect(0, 0, U, 0.6), GREY)
        for v0, v1 in ((4.22, 4.66), (7.05, 7.5)):
            q = b.rect(-0.1, v0, U + 0.1, v1)
            b.lift(q, 0.05, 0.7, 0.5, 0.08)
        b.weather(0.08)
        b.shade(H, 0.7, 0.4)
        b.streaks(H, 2.5, 0.2)
        b.grime(0.0, 0.8, 0.45)
    elif name == "crest":
        X = U / 2
        b.weather(0.06)
        q = b.rect(X - 3.6, 0.22, X + 3.6, 0.98)
        b.sink(q, 0.03, 0.5)
        b.ink(b.text(["ESTACION DEL NORTE"], X, 0.60, 0.52, 0.5), (0.30, 0.27, 0.24))
        b.lift(b.rect(-0.1, 1.05, U + 0.1, 1.2), 0.04, 0.6, 0.4, 0.06)
        for s in (-1, 1):
            for c in (1.35, 1.85):          # two slim pilasters beside the clock, a scroll at their foot
                q = b.rect(X + s * c - 0.14, 1.35, X + s * c + 0.14, 3.0)
                b.lift(q, 0.05, 0.8, 0.45, 0.06)
            q = b.oval(X + s * 2.55, 1.55, 0.36, 0.30)
            b.lift(q, 0.06, 0.9, 0.5, 0.06)
            b.sink(b.oval(X + s * 2.55, 1.55, 0.16, 0.13), 0.04, 0.8)
        b.lift(b.rect(X - 2.3, 3.02, X + 2.3, 3.2), 0.05, 0.8, 0.5, 0.07)
        b.lift(b.oval(X, 2.15, 0.92, 0.92), 0.06, 0.8, 0.4, 0.05)
        f = b.oval(X, 2.15, 0.70, 0.70)
        b.mix(f, (232, 226, 206))
        b.sink(f, 0.05, 0.8)
        for i in range(12):
            a = math.pi * i / 6
            b.ink(b.line([(X + 0.48 * math.cos(a), 2.15 + 0.48 * math.sin(a)), (X + 0.62 * math.cos(a), 2.15 + 0.62 * math.sin(a))], 0.07), 0.15)
        for a, L, w in ((math.radians(150), 0.34, 0.09), (math.radians(90), 0.50, 0.06)):
            b.ink(b.line([(X, 2.15), (X + L * math.cos(a), 2.15 + L * math.sin(a))], w), 0.12)
        q = b.oval(X, 3.95, 0.52, 0.62)     # the coat of arms under its crown
        b.lift(q, 0.08, 1.0, 0.5, 0.07)
        b.mul(b.line([(X, 3.4), (X, 4.4)], 0.04) + b.line([(X - 0.45, 3.95), (X + 0.45, 3.95)], 0.04), 0.7)
        for k in range(-2, 3):
            b.lift(b.oval(X + k * 0.2, 4.68, 0.09, 0.12), 0.03, 0.9, 0.4, 0.04)
        b.streaks(3.0, 1.6, 0.15)
        b.shade(1.05, 0.3, 0.35)
    elif name == "entab":
        mouldings(b, [(0, 0.12, None, "round"), (0.12, 0.55, None, "flat"), (0.55, 0.9, None, "cove"), (0.9, 1.1, None, "corona"), (1.1, H, None, "round")])
        b.weather(0.09)
        for k in range(int(U / 0.6)):
            stain(b, k * 0.6 + b.rng.uniform(0, 0.5), H, b.rng.uniform(0.12, 0.3), b.rng.uniform(0.3, 0.6), 0.28)
    elif name == "attic":
        b.lift(b.rect(-0.1, H - 0.2, U + 0.1, H), 0.04, 0.6, 0.4, 0.05)
        b.weather(0.09)
        b.streaks(H - 0.2, 0.6, 0.22)
    elif name == "dormer":
        X = U / 2
        b.weather(0.06)
        b.lift(b.arch(X, 0.62, 0.0, 1.25), 0.05, 0.7, 0.4, 0.06)
        o = b.arch(X, 0.40, 0.25, 1.15)
        b.sink(o, 0.05, 0.8)
        glazing(b, X - 0.34, 0.30, X + 0.34, 1.47, 2, 3, arch=True, bar=FRAME, w=0.05)
    elif name == "tiles":
        paint_chapel("tiles", b, opt)
    elif name == "canopy":
        paint_station("canopy", b, opt)
    elif name == "stone":
        mouldings(b, [(0, 0.12, None, "flat"), (0.12, 0.34, None, "flat"), (0.34, 0.5, None, "round"), (0.5, H, None, "flat")])
        b.weather(0.09)
        b.streaks(H, 0.8, 0.16)
    elif name == "zinc":
        b.weather(0.12)


STATION_COLOURS = {"slate": SLATE, "zinc": ZINC, "cap": ZINC, "rust": RUST, "marble": MARBLE, "canopy": RUST}

CHAPEL_COLOURS = {"stone": GREY, "tympanum": GREY, "tiles": TILE, "lead": LEAD, "leadroof": LEAD, "cap": LEAD, "reveal": GREY}

SIDE_COLOURS = {"bay": BRICK, "tiles": TILE, "zinc": (92, 92, 90), "canopy": RUST}

BUILDINGS = {"gate": (monuments.gate, paint_gate), "chapel": (monuments.chapel, paint_chapel),
             "station": (lambda size: monuments.station(size, bay=3.2), paint_station), "station_side": (monuments.station_side, paint_side)}
COLOURS = {"gate": (GATE_COLOURS, GRANITE), "chapel": (CHAPEL_COLOURS, None), "station": (STATION_COLOURS, CREAM), "station_side": (SIDE_COLOURS, WHITE)}


def draw(which, size, opt, seed=7, over=4):
    """(model, the drawing at `over` times `size`, the dirt that goes over it): every region painted, its edges
    spread over the gaps."""
    build, paint = BUILDINGS[which]
    model = build(size)                 # laid out for the final size: the shape's own UVs
    n = over * size
    k = n // model.atlas.size
    out, dirt = np.zeros((n, n, 3), np.float32), np.ones((n, n, 3), np.float32)
    full = np.zeros((n, n), bool)
    own, rest = COLOURS[which]
    for i, (name, q) in enumerate(model.atlas.regions.items()):
        r = types.SimpleNamespace(x=q.x * k, y=q.y * k, w=q.w * k, h=q.h * k, world_w=q.world_w, world_h=q.world_h)
        b = Board(r, model.atlas.density * k, own.get(name, rest or PLASTER[opt.plaster]), np.random.default_rng(seed + i))
        paint(name, b, opt)
        at = (slice(r.y, r.y + r.h), slice(r.x, r.x + r.w))
        out[at], dirt[at], full[at] = np.clip(b.a, 0, 255), np.clip(b.dirt, 0.05, 1), True
    return model, bleed(out, full.copy()), bleed(dirt, full.copy())


# --------------------------------------------------------------------------------------------------
# the paint over the drawing: a LoRA of the original game's hand (docs/texture-maker.md)

SHEETS = {
    "gate": "a western european monument for a strategy game, smooth plain pale grey stone walls, carved cream stone reliefs, grey and cream colours",
    "chapel": "a mediterranean church for a strategy game, stained cream plaster facade with a dark red door and barred windows, terracotta roof "
              "tiles, grey lead roof, cream and brown and grey colours",
    "station": "a western european building for a strategy game, smooth plain cream stone facade with tall barred windows, grey slate roof, grey metal dome, "
               "cream and grey colours",
    "station_side": "a western european building for a strategy game, red plaster facade with white stone arches and barred windows, white stone trim, "
                    "terracotta roof tiles, red and white and orange colours"}
# parts whose shapes are lost at the sheet's scale: painted again by themselves, enlarged
FINE = {"gate": {"frieze": "carved cream stone frieze, castle towers and round shields in relief between grooved blocks",
                 "mask": "carved stone face of an old bearded man with curly hair",
                 "arms": "carved cream stone oval shield with a round boss", "carved": "carved cream stone armour",
                 "column": "smooth plain pale grey stone column"},
        "chapel": {"turret": "cream plaster bell tower with a bronze bell in an arch", "hood": "cream plaster and carved stone moulding"},
        "station": {"shield": "carved cream stone shield"},
        "station_side": {"crest": "carved white stone gable with a round clock"}}


AVOID = {"gate": "stone blocks, bricks, masonry, tiles, thick black lines, cracks, ", "station": "bricks, irregular stone blocks, cracks, ", "station_side": "bricks, stone blocks, cracks, "}
CONTRAST = {"gate": 1.25, "station": 1.4, "station_side": 1.45}                    # smooth ashlar: more would turn its hair lines into gaps


def lora_paint(which, model, rgb, a, log=print):
    """The clean drawing painted over by the LoRA, the whole sheet at once: it was trained on whole
    textures, and does them better and faster than one part at a time. Every part then gets the drawing's
    own colour back, and the reliefs are painted once more by themselves."""
    client = comfy.Client(a.url)
    client.check()
    args = {"lora": a.lora, "lora_strength": a.lora_strength}
    say = lambda what: f"aoe3bt, texture of {what}, flat even lighting"  # noqa: E731

    def one(src, prompt, strength, seed, name, h, w):
        up = np.clip(airepaint.resize(src, h, w) + 0.5, 0, 255).astype(np.uint8)
        stored = client.upload(airepaint.encode_png(up), f"aoe3bt_{name}.png")
        wf = comfy.repaint_workflow(stored, prompt=prompt, negative=AVOID.get(which, "") + airepaint.NEGATIVE, denoise=strength, seed=seed, **args)
        return airepaint.resize(airepaint.read_png(client.run(wf))[:, :, :3], *src.shape[:2])

    n = rgb.shape[0]
    sheet = one(rgb, say(SHEETS[which]), a.strength, a.seed, which, n, n)
    log(f"  the sheet: painted at {a.strength:.2f}, edges moved {airepaint.edge_shift(rgb, sheet)}")
    out = rgb.astype(np.float32)
    k = n / model.atlas.size
    for i, (name, r) in enumerate(model.atlas.regions.items()):
        x0, y0, x1, y1 = (round(v * k) for v in (r.x, r.y, r.x + r.w, r.y + r.h))
        g = 4                                       # the gap's bleed goes with its part
        x0, y0, x1, y1 = max(0, x0 - g), max(0, y0 - g), min(n, x1 + g), min(n, y1 + g)
        src, new = rgb[y0:y1, x0:x1].astype(np.float32), sheet[y0:y1, x0:x1].astype(np.float32)
        if name in FINE[which]:
            s = min(6.0, 1024 / max(src.shape[:2]))
            h, w = (max(256, round(q * s / 64) * 64) for q in src.shape[:2])
            new = one(rgb[y0:y1, x0:x1], say(SHEETS[which].split(",")[0] + ", " + FINE[which][name]), a.strength * 0.85, a.seed + i, f"{which}_{name}", h, w).astype(np.float32)
            log(f"  {name}: painted again at {w} x {h}")
        # the drawing's own colours back, broadly: which wall is green, which column red
        soft = lambda a: np.asarray(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(n / 64)), np.float32)  # noqa: E731,B023
        new += (soft(src) - soft(new)) * 0.8
        out[y0:y1, x0:x1] = new
    return np.clip(out, 0, 255)


def finish(rgb, size, seed=1, contrast=1.7):
    """Down to the game's size. The game's own city textures are quiet in the open and strong at every
    joint and frame (deviation in 16 px squares, quartiles 12 / 20 / 26): local contrast, a sharp edge and
    very little grain come closest."""
    small = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((size, size), Image.BOX))
    a = small.astype(np.float32)
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    low = np.asarray(Image.fromarray(lum.astype(np.uint8)).filter(ImageFilter.GaussianBlur(4 * size / 512)), np.float32)
    k = np.clip((low + contrast * (lum - low)) / np.maximum(lum, 4), 0.2, 2.2)
    a = np.clip(a * k[:, :, None], 0, 255).astype(np.uint8)
    return airepaint.weathered(airepaint.crisp(a, 0.8), 0.04, 0.04, seed=seed)


def bleed(a, full, reach=16):
    for _ in range(reach):
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            new = np.roll(full, step, axis) & ~full
            a[new] = np.roll(a, step, axis)[new]
            full |= new
    return a


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("which", choices=sorted(BUILDINGS))
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=512)
    ap.add_argument("--plaster", choices=sorted(PLASTER), default="cream")
    ap.add_argument("--lora", help="a file of ComfyUI's models/loras: paint over the drawing with it")
    ap.add_argument("--url", default="http://127.0.0.1:8189")
    ap.add_argument("--strength", type=float, default=0.6)
    ap.add_argument("--lora-strength", type=float, default=0.8)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="", help="added to the file names, to compare several")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    model, big, dirt = draw(a.which, a.size, a)              # drawn at four times the size, painted at twice
    name = os.path.join(a.out, a.which + a.tag)
    n = 2 * a.size
    clean = np.asarray(Image.fromarray(big.astype(np.uint8)).resize((n, n), Image.BOX))
    dirt = dirt.reshape(n, 2, n, 2, 3).mean((1, 3))
    Image.fromarray(np.clip(clean * dirt, 0, 255).astype(np.uint8)).save(name + "_base.png")
    painted = clean.astype(np.float32)
    if a.lora:
        painted = lora_paint(a.which, model, clean, a)
        Image.fromarray(painted.astype(np.uint8)).save(name + "_ai.png")
    Image.fromarray(finish(painted * dirt, a.size, contrast=CONTRAST.get(a.which, 1.7))).save(name + ".png")
    print(f"{a.which}: {a.size} px, {model.atlas.density * a.size / model.atlas.size:.1f} px per metre")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
