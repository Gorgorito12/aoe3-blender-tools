# SPDX-License-Identifier: GPL-3.0-or-later
"""Paints the monuments of core/monuments.py: the drawing of every part first (joints, frames, doors,
stains, the shade under a cornice), then, with --lora, the paint over it by the local ComfyUI.

    venv\\Scripts\\python tools\\make_hc_monuments.py <gate|chapel|chapel_puerto|chapel_isidro|station> --out <folder> [--size 512]
        [--plaster cream|ochre|rose|white] [--lora <file> --url http://127.0.0.1:8189 [--strength 0.45]]

Writes <name>_base.png (the drawing, at twice --size), <name>_ai.png (the paint, if asked) and
<name>.png (the texture at --size). Every line is drawn here from the buildings' published elevations; no
photograph is used as a texture.
"""
import argparse
import contextlib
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

    relief = 1.0                    # how hard the edges of its shapes are lit
    tiles = 1.0                     # how hard the light is on the tiles
    age = 0.0                       # how far rain, soot and moss go beyond what each part asks for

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
        k *= self.relief
        if shadow:
            s = np.roll(self.blur(m, drop * 0.5), (round(drop * self.d), round(drop * 0.5 * self.d)), (0, 1)) * (1 - m)
            self.mul(s, 1 - shadow)
        b = self.blur(m, width)
        gy, gx = np.gradient(b)
        e = np.clip((gy + 0.6 * gx) * width * self.d * 2.2, -1, 1) * m
        self.a *= (1 + k * e)[:, :, None]

    def sink(self, m, width=0.06, k=0.4):
        """A shape cut into the wall: dark under its upper edge, light on its sill."""
        k *= self.relief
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
        if self.age:
            self.clouds(self.age)

    def clouds(self, k):
        """Wide clouds of light and shade, and others from ochre to cold grey."""
        n = 0.6 * self.noise(2.4, 3.2) + 0.5 * self.noise(0.9) + 0.3 * self.noise(0.3)
        self.a *= 1 + k * n[:, :, None] * np.array([0.13, 0.12, 0.10], np.float32)
        w = 0.7 * self.noise(1.9) + 0.5 * self.noise(0.6)
        self.a *= 1 + k * w[:, :, None] * np.array([0.03, 0.0, -0.06], np.float32)

    def streaks(self, top, length, k=0.25, u0=0.0, u1=None, colour=(0.80, 0.76, 0.68)):
        """Rain stains running down from the height `top`."""
        u1 = self.W if u1 is None else u1
        if self.age:
            k, colour = k * (1 + 0.8 * self.age), SOOT
        v, u = self.rows(), self.cols()
        n = np.clip(self.noise(0.16, 3.0) * 0.8 + self.noise(0.45, 2.0) * 0.6, 0, 1)
        fall = np.clip(1 - (top - v) / (length * (0.5 + 0.7 * n)), 0, 1) * (v <= top) * (u >= u0) * (u <= u1)
        m = (fall ** 1.3) * (0.35 + 0.65 * n)
        self.dirt *= 1 - (k * m)[:, :, None] * (1 - np.asarray(colour, np.float32)) * 3.2

    def grime(self, bottom, height, k=0.4, colour=(0.62, 0.55, 0.45)):
        """Splashed earth and damp rising from the ground, with a torn upper edge."""
        if self.age:
            k, colour = k * (1 + 0.5 * self.age), MOSS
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
    """A fine joint between two dressed stones, that fades and comes back: never a ruled line. It lies on
    the dirt's layer: a repaint would take it for the edge of a block, and thicken it."""
    keep = np.clip(0.70 + 0.65 * b.noise(0.8) + 0.25 * b.noise(0.2), 0.2, 1.0)
    b.ink(b.line(pts, w) * keep, k)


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
    C, RED = getattr(opt, "wall", None) or PLASTER[opt.plaster], getattr(opt, "door", MAROON)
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
        door(b, A - 1.0, 0.0, A + 1.0, 3.35, RED)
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
        pantiles(b)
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


def glazing(b, u0, v0, u1, v1, nx, ny, glass=(46, 58, 68), bar=(150, 144, 130), w=0.045, arch=False):
    """Glass in a grid of thin iron bars, darker under its head, with the sky low in it."""
    half = (u1 - u0) / 2
    m = b.arch((u0 + u1) / 2, half, v0, v1 - half) if arch else b.rect(u0, v0, u1, v1)
    b.mix(m, glass)
    pn = b.rng.normal(0, 1, (ny + 1, nx + 1))
    for i in range(nx):
        for j in range(ny):
            c = b.rect(u0 + (u1 - u0) * i / nx, v0 + (v1 - v0) * j / ny, u0 + (u1 - u0) * (i + 1) / nx, v0 + (v1 - v0) * (j + 1) / ny)
            b.mul(c * m, 1 + 0.16 * pn[j, i] + 0.35 * (1 - (j + 0.5) / ny))
    v, u = b.rows(), b.cols()
    q = (u - u0) / (u1 - u0) + 0.45 * (v - v0) / (v1 - v0)
    b.mix(m * (np.clip(1 - np.abs(q - 0.62) / 0.16, 0, 1) + 0.6 * np.clip(1 - np.abs(q - 1.05) / 0.08, 0, 1)), (122, 142, 156), 0.42)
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
        b.ink(b.text([STATION_NAME], X, 10.05, 0.50, 0.5), (0.24, 0.22, 0.20))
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
        b.ink(b.text([STATION_NAME], X, 0.60, 0.52, 0.5), (0.30, 0.27, 0.24))
        b.lift(b.rect(-0.1, 1.05, U + 0.1, 1.2), 0.04, 0.6, 0.4, 0.06)
        c = Carving(b)
        for s in (-1, 1):                    # leaves and scrolls that carry the clock
            c.scroll(X + s * 1.95, 1.62, 0.40, s, 1.6, 90)
            c.leaf(X + s * 1.15, 1.34, 1.75, 66 if s > 0 else 114, 0.36, -s * 0.6, 5)
            c.leaf(X + s * 2.20, 1.40, 1.20, 2 if s > 0 else 178, 0.26, s * 0.5, 4)
            c.leaf(X + s * 0.50, 3.45, 1.45, 24 if s > 0 else 156, 0.32, -s * 0.7, 5)
            c.scroll(X + s * 1.86, 3.50, 0.26, -s, 1.4, 90)
        c.shield(X, 3.38, 0.42, 0.84)
        c.crown(X, 4.22, 0.33)
        c.light()
        b.lift(b.rect(X - 2.15, 3.04, X + 2.15, 3.2), 0.05, 0.8, 0.5, 0.07)
        b.lift(b.oval(X, 2.15, 0.92, 0.92), 0.06, 0.8, 0.4, 0.05)
        f = b.oval(X, 2.15, 0.70, 0.70)
        b.mix(f, (232, 226, 206))
        b.sink(f, 0.05, 0.8)
        for i in range(12):
            a = math.pi * i / 6
            b.ink(b.line([(X + 0.48 * math.cos(a), 2.15 + 0.48 * math.sin(a)), (X + 0.62 * math.cos(a), 2.15 + 0.62 * math.sin(a))], 0.07), 0.15)
        for a, L, w in ((math.radians(150), 0.34, 0.09), (math.radians(90), 0.50, 0.06)):
            b.ink(b.line([(X, 2.15), (X + L * math.cos(a), 2.15 + L * math.sin(a))], w), 0.12)
        b.streaks(H, 2.4, 0.15)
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

# --------------------------------------------------------------------------------------------------
# the palace: grey granite below, white limestone for its order and its frames

# Warm, as the original game paints its stone: grey only beside it.
LIMESTONE, PALE = (192, 184, 162), (218, 210, 189)
STONE = (164, 157, 139)
IRON = (46, 44, 42)
GLASS, MOSS, SOOT, RUSTY = (74, 92, 116), (0.52, 0.56, 0.38), (0.50, 0.45, 0.38), (0.72, 0.56, 0.38)


def aged(b, ledges=(), foot=None, stones=(0.55, 1.3), k=1.0):
    """An old stone wall as the original game paints one: every stone its own tint, wide clouds from ochre
    to grey, long dark runs of rain below each of `ledges` (height, length), damp and moss from `foot` up."""
    if stones:
        course, length = stones
        for j in range(int(b.H / course) + 1):
            u = -length * b.rng.random()
            while u < b.W:
                L = length * b.rng.uniform(0.7, 1.3)
                t, w = float(np.clip(b.rng.normal(), -2, 2)), float(np.clip(b.rng.normal(), -2, 2))
                b.mul(b.rect(u, j * course, u + L, (j + 1) * course), 1 + k * np.array([0.05 * t + 0.010 * w, 0.05 * t, 0.05 * t - 0.018 * w]))
                u += L
    b.clouds(k)
    for top, run in ledges:
        b.streaks(top, run, 0.26 * k, colour=SOOT)
        for _ in range(max(1, round(b.W * 0.9))):
            stain(b, b.rng.uniform(0, b.W), top, b.rng.uniform(0.10, 0.34), run * b.rng.uniform(0.4, 1.15), 0.24 * k,
                  (MOSS, SOOT, RUSTY)[int(b.rng.integers(0, 3))])
    if foot is not None:
        b.grime(foot, 1.9, 0.42 * k, MOSS)
        b.grime(foot, 0.8, 0.50 * k, SOOT)


def brushed(b, k=1.0, cracks=True):
    """Plain stone and plaster as the original game's cities paint them (its western and eastern academies):
    no joint, yet never empty. Short upright strokes of the brush, light and dark, strips of wall each of its
    own grey or ochre, chips with a lit edge, a hair crack here and there. Only on what is pale and grey."""
    if min(b.W, b.H) < 0.5:
        return
    hi, lo = b.a.max(2), b.a.min(2)
    m = np.clip((lo - 78) / 30, 0, 1) * np.clip((0.46 - (hi - lo) / np.maximum(hi, 1)) / 0.12, 0, 1)
    red = np.clip((b.a[:, :, 0] - 95) / 25, 0, 1) * (b.a[:, :, 0] > 2.0 * b.a[:, :, 1])            # and red plaster
    m = np.maximum(m, red)
    if m.mean() < 0.05:
        return
    m = b.blur(m, 0.03) * m
    fine, broad = b.noise(0.055, 0.22), b.noise(0.12, 0.5)
    where = np.clip(0.65 + 0.8 * b.noise(1.2), 0.2, 1.3)
    stroke = (np.clip(fine - 0.30, 0, 1) - 1.15 * np.clip(-fine - 0.30, 0, 1)) * 0.20 * where + 0.035 * broad
    # strips of the wall painted on another day
    u = b.cols() * np.ones((b.h, 1), np.float32) + 0.05 * b.noise(0.5)
    v = b.rows() * np.ones((1, b.w), np.float32) + 0.08 * b.noise(0.6)
    cu, cv = int(b.W / 0.95) + 3, int(b.H / 2.3) + 3
    row = np.clip((v / 2.3).astype(int), 0, cv - 1)
    col = np.clip((u / 0.95 + b.rng.random(cv).astype(np.float32)[row]).astype(int), 0, cu - 1)
    tone, warm = (np.clip(b.rng.normal(0, 1, (cv, cu)), -1.8, 1.8).astype(np.float32)[row, col] for _ in range(2))
    tone, warm = 0.026 * tone + 0.04 * b.noise(2.2), 0.012 * warm + 0.016 * b.noise(1.5)
    f = np.stack([1 + stroke + tone + warm, 1 + stroke + tone + 0.15 * warm, 1 + stroke * 0.95 + tone - 1.25 * warm], 2)
    # chips: dark, with light under them
    chip = (np.clip(b.noise(0.16, 0.12) - 0.70, 0, 1) * 2.6 * np.clip(0.4 + 1.2 * b.noise(1.6), 0, 1)).clip(0, 1)
    f *= (1 - 0.34 * chip + 0.24 * np.roll(chip, max(1, round(0.05 * b.d)), 0) * (1 - chip))[:, :, None]
    b.a *= 1 + (f - 1) * k * m[:, :, None]
    b.dirt *= (1 + 0.45 * k * stroke * m)[:, :, None]                  # the repaint calms the strokes: half of them again
    if not cracks or b.W < 2 or b.H < 2:
        return
    for _ in range(max(1, round(b.W * b.H / 45))):
        x, y, a = b.rng.uniform(0, b.W), b.rng.uniform(0.35, 1.0) * b.H, b.rng.uniform(-2.3, -0.9)
        pts = [(x, y)]
        for _ in range(int(b.rng.integers(5, 12))):
            a += b.rng.normal(0, 0.45)
            a = float(np.clip(a, -2.7, -0.45))
            x, y = x + 0.24 * math.cos(a), y + 0.24 * math.sin(a)
            pts.append((x, y))
        line = b.line(pts, 0.026) * m
        b.mul(line * 0.7, 0.62)
        b.dirt *= (1 - 0.16 * k * line)[:, :, None]


def _clear(b, m):
    """Takes the wall's joints away from under a frame or a door."""
    b.dirt += (1 - b.dirt) * m[:, :, None]


def _framed(b, X, half, v0, v1, w=0.22, hood=None, bars=(2, 4), inside=None):
    """A window in its stone frame, a flat hood or a pediment over it. `inside`: None, "curtains" drawn
    to the sides, "shutters" closed, "half" one leaf of them open."""
    f = b.rect(X - half - w, v0 - w * 0.8, X + half + w, v1 + w)
    _clear(b, f)
    b.mix(f, PALE, 0.8)
    b.lift(f, 0.05, 0.6, 0.6, 0.12)
    glazing(b, X - half, v0, X + half, v1, *bars, glass=GLASS, bar=(150, 134, 104), w=0.07)
    sky = np.clip((b.rows() - v0) / (v1 - v0), 0, 1) * np.ones((1, b.w), np.float32)
    g = b.rect(X - half, v0, X + half, v1)
    b.a *= 1 + (g * (0.5 * (1 - sky) - 0.1))[:, :, None] * np.array([0.8, 0.95, 1.2], np.float32)
    if inside == "curtains":
        for s in (-1, 1):
            q = b.poly([(X + s * half, v0), (X + s * half * 0.66, v0), (X + s * half * 0.45, v0 + (v1 - v0) * 0.55), (X + s * half * 0.2, v1), (X + s * half, v1)])
            b.mix(q, (188, 176, 148), 0.72)
    elif inside in ("shutters", "half"):
        for s in (-1, 1):
            if inside == "half" and s > 0:
                continue
            q = b.rect(X + min(0, s * half), v0, X + max(0, s * half), v1)
            b.mix(q, (150, 138, 108), 0.92)
            n = max(5, round((v1 - v0) / 0.16))
            for i in range(n):
                b.mul(b.rect(X + min(0, s * half) + 0.07, v0 + (v1 - v0) * i / n, X + max(0, s * half) - 0.07, v0 + (v1 - v0) * (i + 0.45) / n), 0.72)
            b.mul(b.line([(X, v0), (X, v1)], 0.05), 0.5)
        b.shade_box(g, v1, 0.5, 0.45)
    if hood == "flat":
        q = b.rect(X - half - w - 0.14, v1 + w + 0.05, X + half + w + 0.14, v1 + w + 0.3)
        _clear(b, q)
        b.mix(q, PALE, 0.85)
        b.lift(q, 0.06, 0.9, 0.8, 0.16)
    elif hood == "pediment":
        y = v1 + w + 0.08
        k = half + w + 0.22
        q = b.poly([(X - k, y), (X + k, y), (X + k, y + 0.14), (X, y + 0.86), (X - k, y + 0.14)])
        b.mix(q, PALE, 0.85)
        b.lift(q, 0.07, 0.9, 0.8, 0.16)
        b.sink(b.poly([(X - k + 0.42, y + 0.16), (X + k - 0.42, y + 0.16), (X, y + 0.6)]), 0.05, 0.6)
    for s in (-1, 1):                                           # two short runs from the sill's ends
        stain(b, X + s * (half + w * 0.6), v0 - w * 0.8, 0.13, b.rng.uniform(0.5, 1.3), 0.3, SOOT)


def _balusters(b, u0, u1, v0, v1, step=0.3, dark=0.30):
    """Turned balusters before the dark: a belly, a neck and the gap between two."""
    n = max(1, round((u1 - u0) / step))
    s, h = (u1 - u0) / n, v1 - v0
    b.mul(b.rect(u0, v0, u1, v1), dark)
    for i in range(n):
        x = u0 + (i + 0.5) * s
        q = b.poly([(x - s * 0.20, v0), (x + s * 0.20, v0), (x + s * 0.34, v0 + h * 0.36), (x + s * 0.13, v0 + h * 0.74), (x + s * 0.24, v1),
                    (x - s * 0.24, v1), (x - s * 0.13, v0 + h * 0.74), (x - s * 0.34, v0 + h * 0.36)])
        b.mix(q, PALE)
        b.lift(q, 0.05, 0.7, 0.5, 0.04)


def _rustic(b, v0, v1, n=10):
    """The ground storey's bands: a deep level joint between two courses, hardly any upright one."""
    c = (v1 - v0) / n
    for j in range(n + 1):
        seam(b, [(-0.1, v0 + j * c), (b.W + 0.1, v0 + j * c)], 0.46, 0.055)
        b.mul(b.rect(-0.1, v0 + (j + 1) * c - 0.12, b.W + 0.1, v0 + (j + 1) * c - 0.03), 1.07)


def _storeys(b):
    """What every strip of the front shares up to the ledge: the granite foot, two belts, the bands."""
    U = b.W
    b.mix(b.rect(-0.1, 0.0, U + 0.1, 9.0), STONE)
    beds(b, 0, U, 0.75, 3.1, 4, 0.74, 0.02)
    b.mix(b.rect(-0.1, 0, U + 0.1, 0.75), LIMESTONE, 0.5)
    seam(b, [(0, 0.75), (U, 0.75)], 0.55, 0.03)
    _rustic(b, 3.5, 8.45)
    for v0, v1 in ((3.1, 3.5), (8.45, 9.0)):
        q = b.rect(-0.1, v0, U + 0.1, v1)
        b.mix(q, PALE, 0.75)
        b.lift(q, 0.06, 0.8, 0.8, 0.18)
        seam(b, [(0, (v0 + v1) / 2), (U, (v0 + v1) / 2)], 0.66, 0.025)


def _order(b, x, foot, top):
    """A flat pilaster of the noble floor, its middle at `x`: base, shaft and leafy capital."""
    q = b.rect(x - 0.5, foot, x + 0.5, top - 1.1)
    b.mix(q, PALE, 0.8)
    b.lift(q, 0.07, 0.8, 0.7, 0.18)
    for y0, y1, k in ((foot, foot + 0.35, 0.62), (foot + 0.35, foot + 0.6, 0.56), (top - 1.15, top - 0.95, 0.56)):
        q = b.rect(x - k, y0, x + k, y1)
        b.mix(q, PALE, 0.8)
        b.lift(q, 0.04, 0.8, 0.5, 0.06)
    q = b.poly([(x - 0.48, top - 0.95), (x + 0.48, top - 0.95), (x + 0.68, top), (x - 0.68, top)])
    b.mix(q, PALE, 0.8)
    b.lift(q, 0.06, 0.9, 0.55, 0.06)
    for i in range(-2, 3):
        for y in (top - 0.78, top - 0.42):
            b.lift(b.oval(x + i * 0.2 + (0.1 if y > top - 0.5 else 0), y, 0.09, 0.17), 0.03, 1.2, 0.8, 0.04)


def paint_palace(name, b, opt):
    U, H = b.W, b.H
    X = U / 2
    if name == "low":
        _storeys(b)
        aged(b, ((8.45, 2.6), (3.1, 1.6)), 0.0)
        for X, inner, small in ((2.0, "curtains", None), (6.0, "half", "shutters")):
            q = b.rect(X - 0.42, 1.35, X + 0.42, 2.25)            # the cellar's barred window
            _clear(b, q)
            b.mix(q, IRON)
            b.sink(q, 0.05, 0.9)
            for i in range(1, 4):
                b.mix(b.line([(X - 0.42 + i * 0.21, 1.35), (X - 0.42 + i * 0.21, 2.25)], 0.05), (96, 84, 66), 0.8)
            stain(b, X, 1.35, 0.4, 0.9, 0.3, SOOT)
            _framed(b, X, 0.55, 4.1, 6.3, 0.24, "flat", inside=inner)
            _framed(b, X, 0.36, 7.35, 7.95, 0.12, None, (2, 1), small)
        b.shade(8.45, 0.7, 0.5)
        b.shade(3.1, 0.4, 0.4)
    elif name == "high":
        aged(b, ((H, 3.6), (5.6, 1.4)), 0.0, (0.62, 1.5))
        for X, noble, small, top in ((2.0, "shutters", None, "curtains"), (6.0, "curtains", "shutters", "half")):
            _framed(b, X, 0.58, 0.35, 3.0, 0.24, "pediment", inside=noble)
            _framed(b, X, 0.42, 4.75, 5.35, 0.13, None, (2, 1), small)
            _framed(b, X, 0.50, 6.55, 7.95, 0.18, None, (2, 3), top)
            m = b.rect(X - 0.95, 0.12, X + 0.95, 1.0)             # its iron balcony
            for i in range(12):
                b.mix(b.line([(X - 0.92 + i * 0.167, 0.12), (X - 0.92 + i * 0.167, 1.0)], 0.045) * m, IRON, 0.85)
            for y in (0.16, 0.98):
                b.mix(b.line([(X - 0.95, y), (X + 0.95, y)], 0.07), IRON, 0.85)
        for x in (0.0, U / 2, U):
            _order(b, x, 0.0, H)
            for _ in range(3):
                stain(b, x + b.rng.uniform(-0.45, 0.45), H - 1.1, 0.12, b.rng.uniform(1.0, 5.0), 0.24, (SOOT, MOSS)[int(b.rng.integers(0, 2))])
        b.shade(H, 1.1, 0.6)
    elif name == "portal":
        _storeys(b)
        aged(b, ((8.45, 2.6), (3.1, 1.6)), 0.0)
        m = b.arch(X, 1.45, 0.0, 4.9)
        _clear(b, m)
        b.mix(m, PALE)
        b.lift(m, 0.08, 0.8, 0.6, 0.1)
        o = b.arch(X, 1.02, 0.0, 4.9)
        b.mix(o, (66, 50, 38))
        b.sink(o, 0.1, 0.9)
        door(b, X - 1.0, 0.0, X + 1.0, 4.7, (84, 60, 42), 2, (0.4, 0.32, 0.28))
        glazing(b, X - 0.98, 4.85, X + 0.98, 5.88, 6, 2, arch=False, w=0.05)
        q = b.poly([(X - 0.24, 5.85), (X + 0.24, 5.85), (X + 0.36, 6.75), (X - 0.36, 6.75)])
        _clear(b, q)
        b.mix(q, PALE)
        b.lift(q, 0.08, 0.9, 0.6, 0.08)
        _framed(b, X, 0.4, 7.3, 7.95, 0.13, None, (2, 1), "shutters")
        b.shade(8.45, 0.5, 0.4)
        b.streaks(8.45, 1.8, 0.16)
        b.grime(0.0, 0.8, 0.42)
    elif name == "edge":
        _storeys(b)
        aged(b, ((8.45, 2.6), (3.1, 1.6)), 0.0)
        b.shade(H, 0.8, 0.5)
        b.shade(8.45, 0.5, 0.4)
        b.streaks(H, 3.0, 0.16)
        b.grime(0.0, 0.9, 0.4)
    elif name == "column":
        n = 12
        for i in range(n):                                       # flutes
            x = U * (i + 0.5) / n
            b.mul(b.rect(x - U / n * 0.26, 0.9, x + U / n * 0.26, H - 1.35), 0.80)
        for y0, y1 in ((0.0, 0.22), (0.3, 0.48), (H - 1.3, H - 1.15)):
            q = b.rect(-0.1, y0, U + 0.1, y1)
            b.lift(q, 0.05, 0.9, 0.5, 0.06)
        for r, y in enumerate((H - 0.92, H - 0.52)):              # two rows of leaves, the scrolls and the abacus
            for i in range(8):
                x = U * (i + 0.5 * (r + 1)) / 8
                q = b.poly([(x - 0.12, y - 0.22), (x + 0.12, y - 0.22), (x + 0.14, y + 0.1), (x, y + 0.24), (x - 0.14, y + 0.1)])
                b.lift(q, 0.05, 0.9, 0.6, 0.05)
        b.lift(b.rect(-0.1, H - 0.2, U + 0.1, H), 0.05, 0.9, 0.5, 0.06)
        aged(b, ((H - 1.15, 4.0),), 0.0, None)
        b.shade(H, 1.2, 0.45)
    elif name == "entab":
        mouldings(b, [(0, 0.28, None, "flat"), (0.28, 0.55, None, "flat"), (0.55, 0.9, None, "flat"), (0.9, 1.1, None, "round"),
                      (1.1, 1.6, None, "cove"), (1.6, 2.1, None, "corona"), (2.1, H, None, "flat")])
        for i in range(int(U / 0.36)):
            b.lift(b.rect(i * 0.36 + 0.07, 1.2, i * 0.36 + 0.27, 1.5), 0.05, 0.8, 0.6, 0.06)
        aged(b, ((2.1, 1.2), (0.9, 0.9)), None, (0.55, 1.6))
        for k in range(int(U / 0.5)):
            stain(b, k * 0.5 + b.rng.uniform(0, 0.4), 2.1, b.rng.uniform(0.1, 0.3), b.rng.uniform(0.4, 1.1), 0.26)
    elif name == "rail":
        for i in range(4):
            x = 1.0 + 4.0 * i
            if x < U:
                _balusters(b, x + 0.42, min(U, x + 3.58), 0.34, 1.24)
        _balusters(b, 0.0, 0.58, 0.34, 1.24)
        for v0, v1 in ((0.0, 0.3), (1.26, H)):
            b.lift(b.rect(-0.1, v0, U + 0.1, v1), 0.05, 0.8, 0.5, 0.06)
        for i in range(4):                                       # a pier over every column
            q = b.rect(1.0 + 4.0 * i - 0.42, 0.3, 1.0 + 4.0 * i + 0.42, 1.26)
            b.lift(q, 0.05, 0.7, 0.45, 0.06)
        aged(b, ((1.26, 1.1),), None, None, 0.7)
    elif name == "arms":
        b.mul(b.rect(0, 0, U, H), 0.78)
        b.lift(b.rect(-0.1, 0.0, U + 0.1, 0.42), 0.06, 0.8, 0.5, 0.08)
        royal_arms(b, X, 0.55 * H / 4.2, 0.86 * H / 4.2)
        aged(b, ((H, 2.2),), 0.0, None)
    elif name == "clock":
        beds(b, 0, U, 0.4, 2.2, 3, 0.7, 0.02)
        for s in (-1, 1):
            for c in (1.55, 3.55):                               # pilasters beside the clock, a relief between two
                q = b.rect(X + s * c - 0.2, 0.3, X + s * c + 0.2, 2.1)
                b.lift(q, 0.06, 0.8, 0.5, 0.08)
            b.sink(b.rect(X + s * 2.55 - 0.75, 0.45, X + s * 2.55 + 0.75, 1.95), 0.05, 0.6)
        for y0, y1 in ((0.0, 0.26), (2.1, 2.36)):
            b.lift(b.rect(-0.1, y0, U + 0.1, y1), 0.05, 0.8, 0.5, 0.08)
        b.lift(b.oval(X, 1.2, 1.02, 0.88), 0.08, 0.9, 0.5, 0.08)
        f = b.oval(X, 1.2, 0.74, 0.74)
        b.mix(f, (236, 230, 212))
        b.sink(f, 0.05, 0.8)
        for i in range(12):
            a = math.pi * i / 6
            b.ink(b.line([(X + 0.50 * math.cos(a), 1.2 + 0.50 * math.sin(a)), (X + 0.66 * math.cos(a), 1.2 + 0.66 * math.sin(a))], 0.07), 0.15)
        for a, L, w in ((150, 0.36, 0.09), (90, 0.54, 0.06)):
            b.ink(b.line([(X, 1.2), (X + L * math.cos(math.radians(a)), 1.2 + L * math.sin(math.radians(a)))], w), 0.12)
        c = Carving(b)
        for s in (-1, 1):
            c.scroll(X + s * 2.32, 1.35, 0.38, -s, 1.6, 90)
            c.leaf(X + s * 2.05, 0.75, 1.15, 25 if s > 0 else 155, 0.24, s * 1.0, 4)
            c.scroll(X + s * 2.05, 2.86, 0.36, s, 1.5, 90)
        c.light()
        royal_arms(b, X, 2.32, 0.6)
        aged(b, ((2.1, 1.6), (H, 1.6)), 0.0, None)
    elif name == "slate":
        n = 16
        for i in range(n + 1):                                   # sheets of lead with their raised seams
            x = U * i / n
            q = b.rect(x - 0.05, 0, x + 0.05, H)
            b.mul(q, 1.18)
            b.lift(q, 0.05, 0.8, 0.5, 0.05)
        for i in range(n):
            b.mul(b.rect(U * i / n, 0, U * (i + 1) / n, H), 1 + 0.05 * b.rng.normal())
            y = b.rng.uniform(0.6, H - 0.6)
            seam(b, [(U * i / n, y), (U * (i + 1) / n, y)], 0.5, 0.03)
        aged(b, ((H, 4.5),), 0.0, None, 1.2)
    elif name == "drum":
        for i in range(2):
            x = U * (i + 0.5) / 2
            m = b.arch(x, 0.72, 0.55, 2.3)
            b.mix(m, PALE)
            b.lift(m, 0.06, 0.8, 0.5, 0.08)
            glazing(b, x - 0.48, 0.7, x + 0.48, 2.85, 2, 4, arch=True, bar=(196, 192, 178), w=0.06)
        for i in range(3):
            q = b.rect(U * i / 2 - 0.22, 0.2, U * i / 2 + 0.22, H - 0.3)
            b.mix(q, PALE)
            b.lift(q, 0.06, 0.8, 0.5, 0.08)
        aged(b, ((H, 2.4),), 0.0, (0.5, 1.0))
        b.shade(H, 0.7, 0.5)
    elif name == "ribs":
        for i in range(3):
            q = b.rect(U * i / 2 - 0.16, 0, U * i / 2 + 0.16, H)
            b.mul(q, 1.3)
            b.lift(q, 0.07, 0.9, 0.55, 0.08)
        n = 15
        for j in range(n):                                       # courses of slates
            seam(b, [(0, H * j / n), (U, H * j / n)], 0.55, 0.035)
            for i in range(9):
                x = U * (i + 0.5 * (j % 2)) / 9
                seam(b, [(x, H * j / n), (x, H * (j + 1) / n)], 0.7, 0.025)
        aged(b, ((H, 5.0),), 0.0, None, 1.2)
    elif name == "lantern":
        for i in range(8):
            x = U * (i + 0.5) / 8
            m = b.arch(x, 0.2, 0.35, 0.95)
            b.mix(m, IRON)
            b.sink(m, 0.05, 0.7)
        aged(b, ((H, 1.6),), None, None)
    elif name == "stone":
        mouldings(b, [(0, 0.18, None, "flat"), (0.18, 0.4, None, "flat"), (0.4, 0.6, None, "round"), (0.6, H, None, "flat")])
        aged(b, ((H, 0.9),), None, (0.6, 1.4))


def paint_palace_stairs(name, b, opt):
    U, H = b.W, b.H
    X = U / 2
    if name in ("grille", "oval", "plain", "portal"):
        b.mix(b.rect(-0.1, 0, U + 0.1, 1.0), LIMESTONE, 0.35)
        n = 14
        c = (H - 0.6) / n
        for j in range(n + 1):                                   # big granite blocks, their joints hair-thin
            seam(b, [(0, j * c), (U, j * c)], 0.6, 0.026)
            k = max(2, round(U / 1.55))
            for i in range(k):
                u = U * (i + 0.5 * (j % 2)) / k
                seam(b, [(u, j * c), (u, (j + 1) * c)], 0.66, 0.022)
                q = b.rect(u, j * c, u + U / k, (j + 1) * c)
                g, w = float(np.clip(b.rng.normal(), -2, 2)), float(np.clip(b.rng.normal(), -2, 2))
                b.mul(q, 1 + np.array([0.075 * g + 0.012 * w, 0.075 * g, 0.075 * g - 0.022 * w]))
        q = b.rect(-0.1, H - 0.6, U + 0.1, H)
        b.mix(q, PALE)
        b.lift(q, 0.07, 0.9, 0.6, 0.12)
        seam(b, [(0, H - 0.3), (U, H - 0.3)], 0.6, 0.03)
        if name == "grille":
            f = b.rect(X - 0.78, 5.5, X + 0.78, 7.6)
            _clear(b, f)
            b.mix(f, LIMESTONE)
            b.lift(f, 0.07, 0.8, 0.5, 0.08)
            o = b.rect(X - 0.5, 5.8, X + 0.5, 7.3)
        elif name == "oval":
            f = b.oval(X, 6.5, 0.92, 1.12)
            _clear(b, f)
            b.mix(f, LIMESTONE)
            b.lift(f, 0.07, 0.8, 0.5, 0.08)
            o = b.oval(X, 6.5, 0.58, 0.78)
        elif name == "portal":                                   # the arched door in its heavy frame
            f = b.poly([(X - 2.2, 0), (X + 2.2, 0), (X + 2.2, 4.4), (X + 1.6, 5.5), (X + 1.0, 6.2), (X - 1.0, 6.2), (X - 1.6, 5.5), (X - 2.2, 4.4)])
            _clear(b, f)
            b.mix(f, PALE)
            b.lift(f, 0.1, 0.9, 0.6, 0.14)
            for j in range(1, 8):
                for s in (-1, 1):
                    seam(b, [(X + s * 1.45, j * 0.6), (X + s * 2.2, j * 0.6)], 0.6, 0.03)
            o = b.arch(X, 1.35, 0.0, 3.75)
            door(b, X - 1.35, 0.0, X + 1.35, 3.6, (92, 66, 44), 2, (0.5, 0.5))
            for s in (-1, 1):                                    # a barred window at each side
                g = b.rect(X + s * 3.4 - 0.62, 5.5, X + s * 3.4 + 0.62, 7.5)
                _clear(b, g)
                b.mix(g, LIMESTONE)
                b.lift(g, 0.07, 0.8, 0.5, 0.08)
                g = b.rect(X + s * 3.4 - 0.4, 5.75, X + s * 3.4 + 0.4, 7.25)
                b.mix(g, IRON)
                b.sink(g, 0.07, 0.8)
                for k in range(1, 4):
                    b.mix(b.line([(X + s * 3.4 - 0.4 + k * 0.2, 5.75), (X + s * 3.4 - 0.4 + k * 0.2, 7.25)], 0.05), (96, 94, 88), 0.8)
        if name in ("grille", "oval"):
            b.mix(o, IRON)
            b.sink(o, 0.07, 0.9)
            for k in range(-2, 3):
                b.mix(b.line([(X + k * 0.2, 5.6), (X + k * 0.2, 7.4)], 0.05) * o, (104, 101, 94), 0.85)
                b.mix(b.line([(X - 0.6, 6.55 + k * 0.32), (X + 0.6, 6.55 + k * 0.32)], 0.045) * o, (104, 101, 94), 0.7)
        elif name == "portal":
            f = b.arch(X, 1.35, 3.75, 3.75)
            b.mix(f, IRON)
            for k in range(-2, 3):
                b.mix(b.line([(X, 3.75), (X + 1.4 * math.cos(math.radians(90 + k * 30)), 3.75 + 1.4 * math.sin(math.radians(90 + k * 30)))], 0.06) * f, (110, 106, 98), 0.85)
            b.sink(o, 0.09, 0.8)
        aged(b, ((H - 0.6, 5.5),), 0.0, None, 1.15)
        b.shade(H - 0.6, 0.9, 0.5)
    elif name == "door":
        beds(b, 0, U, 0.0, H, 7, 0.6, 0.026, (0.6, U - 0.6))
        m = b.arch(X, 1.35, 0.0, 2.6)
        _clear(b, m)
        b.mix(m, PALE)
        b.lift(m, 0.08, 0.9, 0.6, 0.1)
        o = b.arch(X, 0.98, 0.0, 2.6)
        b.mix(o, (34, 30, 27))
        door(b, X - 0.98, 0.0, X + 0.98, 2.5, (78, 56, 40), 2, (0.5, 0.5))
        b.sink(o, 0.1, 0.9)
        q = b.rect(-0.1, H - 0.32, U + 0.1, H)
        b.mix(q, PALE)
        b.lift(q, 0.07, 0.9, 0.6, 0.12)
        aged(b, ((H - 0.3, 2.6),), 0.0, (0.66, 1.4))
    elif name == "rail":
        for i in range(2):
            _balusters(b, i * U / 2 + 0.3, (i + 1) * U / 2 - 0.3, 0.2, 0.86, 0.27)
        for v0, v1 in ((0.0, 0.17), (0.88, H)):
            b.lift(b.rect(-0.1, v0, U + 0.1, v1), 0.05, 0.8, 0.5, 0.05)
        for i in range(3):
            q = b.rect(i * U / 2 - 0.3, 0.17, i * U / 2 + 0.3, 0.88)
            b.lift(q, 0.05, 0.7, 0.45, 0.05)
        aged(b, ((0.88, 0.8),), None, None, 0.7)
    elif name == "step":
        b.mul(b.rect(0, 0, U, 0.42), 0.74)                       # the riser in the shade of its tread
        b.mul(b.rect(0, 0.34, U, 0.45), 0.62)
        b.mul(b.rect(0, 0.45, U, 0.56), 1.14)
        aged(b, (), None, None)
        b.mul(b.rect(0, 1.0, U, H), 0.82)
    elif name == "cope":
        aged(b, (), None, None)
        b.mul(b.rect(0, 0, U, 0.08), 0.78)
        b.mul(b.rect(0, H - 0.08, U, H), 0.86)
    elif name == "paving":
        n, k = 5, 3
        for i in range(n):
            for j in range(k):
                b.mul(b.rect(U * i / n, H * j / k, U * (i + 1) / n, H * (j + 1) / k), 1 + 0.05 * float(np.clip(b.rng.normal(), -2, 2)))
            seam(b, [(U * i / n, 0), (U * i / n, H)], 0.62, 0.035)
        for j in range(k):
            seam(b, [(0, H * j / k), (U, H * j / k)], 0.62, 0.035)
        aged(b, (), None, None)


PALACE_COLOURS = {"slate": (106, 112, 110), "ribs": (84, 96, 106), "lantern": (150, 144, 128), "high": LIMESTONE, "rail": PALE, "column": PALE, "arms": PALE, "clock": PALE, "entab": PALE}

STAIR_COLOURS = {"rail": PALE, "cope": PALE, "step": (172, 164, 144), "paving": (150, 143, 126)}

# --------------------------------------------------------------------------------------------------
# the barracks: dark brick, granite at the corners, white marble round the windows

DARK_BRICK, MARBLE_WHITE, GRAY = (106, 68, 54), (201, 194, 174), (148, 142, 128)


def bricks(b, m=None, course=0.20, length=0.44, tint=0.095, mortar=1.36, worn=0.75):
    """Old brick as the original game's cities paint it (measured on five of its walls): courses that wander,
    bricks of every length, the pale mortar lost for metres at a time, every brick its own red, orange, brown
    or violet, and over it wide patches of soot, moss and lime. The bricks go UNDER the paint, for the LoRA to
    paint them; only a broken trace of the mortar is laid over it again."""
    n1, n2 = b.noise(1.7), b.noise(0.5)
    v = b.rows() * np.ones((1, b.w), np.float32) + 0.030 * n1 + 0.014 * n2
    u = b.cols() * np.ones((b.h, 1), np.float32) + 0.020 * b.noise(0.35)
    y = v / course
    j = np.floor(y).astype(int)
    rows = int(b.H / course) + 4
    j = np.clip(j + 1, 0, rows - 1)
    # every course with its own cuts
    cols = int(b.W / (length * 0.6)) + 6
    cut = np.cumsum(b.rng.uniform(0.6, 1.4, (rows, cols)) * length, 1) - length * b.rng.uniform(1.0, 2.0, (rows, 1))
    i, edge = np.zeros_like(j), np.full(j.shape, 9.0, np.float32)
    for r in range(rows):
        at = j == r
        if at.any():
            k = np.searchsorted(cut[r], u[at])
            i[at] = np.clip(k, 0, cols - 1)
            edge[at] = u[at] - cut[r][np.clip(k - 1, 0, cols - 1)]
    pick = lambda g: g[j, i].astype(np.float32)  # noqa: E731
    tone, warm = pick(np.clip(b.rng.normal(0, 1, (rows, cols)), -2.2, 2.2)), pick(np.clip(b.rng.normal(0, 1, (rows, cols)), -2, 2))
    burnt = pick(b.rng.random((rows, cols))) < np.clip(0.05 + 0.16 * b.noise(1.1), 0.01, 0.30)
    f = np.stack([1 + tint * tone + 0.04 * warm, 1 + tint * 1.2 * tone - 0.03 * warm, 1 + tint * 1.3 * tone - 0.09 * warm], 2)
    f = np.where(burnt[:, :, None], f * np.array([0.60, 0.56, 0.62], np.float32), f)
    line = np.maximum(np.clip(1.4 - np.abs((y % 1.0) - 0.06) * course / 0.020, 0, 1), np.clip(1.4 - np.abs(edge - 0.02) / 0.020, 0, 1))
    keep = np.clip(0.55 + 0.9 * b.noise(1.3) + 0.5 * b.noise(0.4), 0.0, 1.0)            # where the mortar still shows
    pale = np.array([mortar, mortar * 1.22, mortar * 1.34], np.float32)
    under = f * (1 - (line * keep)[:, :, None]) + pale * (line * keep)[:, :, None]
    under *= (1 - 0.30 * line * (1 - keep))[:, :, None]                                 # and where it fell out
    # the wall as a whole: soot, moss and lime in patches metres wide
    c1, c2, c3 = (np.clip(1.5 * b.noise(w) + 0.6 * b.noise(0.6) + z, 0, 1) for w, z in ((2.6, -0.25), (2.0, -0.45), (1.8, -0.5)))
    for c, col in ((c1, (0.62, 0.56, 0.54)), (c2, (0.80, 0.94, 0.72)), (c3, (1.10, 1.16, 1.12))):
        under *= 1 + worn * c[:, :, None] * (np.array(col, np.float32) - 1)
    m3 = 1.0 if m is None else m[:, :, None]
    b.a *= 1 + (under - 1) * m3
    trace = (line * np.clip(keep - 0.45, 0, 1) * 0.55)[:, :, None]
    b.dirt *= 1 + (np.array([1.22, 1.30, 1.34], np.float32) - 1) * trace * m3


def _marble(b, q, k=0.85, width=0.05, drop=0.12):
    _clear(b, q)
    b.mix(q, MARBLE_WHITE, k)
    b.lift(q, width, 0.8, 0.7, drop)


def _ashlar(b, m, v0, v1, course, length):
    """Blocks of granite: hair joints, each block its own grey."""
    n = max(1, round((v1 - v0) / course))
    c = (v1 - v0) / n
    for j in range(n):
        u = -length * (0.5 if j % 2 else 0.0)
        while u < b.W:
            g, w = float(np.clip(b.rng.normal(), -2, 2)), float(np.clip(b.rng.normal(), -2, 2))
            q = b.rect(u, v0 + j * c, u + length, v0 + (j + 1) * c) * m
            b.mul(q, 1 + np.array([0.075 * g + 0.014 * w, 0.075 * g, 0.075 * g - 0.02 * w]))
            if u > 0:
                seam(b, [(u, v0 + j * c), (u, v0 + (j + 1) * c)], 0.58, 0.026)
            u += length
        seam(b, [(0, v0 + j * c), (b.W, v0 + j * c)], 0.58, 0.026)


def _barrack_bays(b, granite, inside):
    """Bays of 3.4 m, three storeys high; `inside`: what each one's three windows show, from the ground up."""
    U, H, B = b.W, b.H, 3.4
    low = b.rect(-0.1, 0.0, U + 0.1, 5.0 if granite else 0.9)
    wall = 1 - low
    aged(b, ((H - 0.5, 3.6), (9.8, 2.6), (5.0, 2.4)), None, None, 1.25)
    bricks(b, wall)
    b.mix(low, GRAY, 0.94)
    n = b.noise(0.8) * 0.10 + b.noise(0.3) * 0.05
    b.a *= 1 + (low * n)[:, :, None]
    if granite:
        _ashlar(b, low, 0.0, 5.0, 0.62, 1.7)
        for _ in range(3):
            stain(b, b.rng.uniform(0, U), 5.0, 0.3, b.rng.uniform(1.0, 3.2), 0.3, (SOOT, MOSS)[int(b.rng.integers(0, 2))])
    else:
        _ashlar(b, low, 0.0, 0.9, 0.9, 1.7)
    for v0, v1 in ((5.0, 5.32), (9.8, 10.06), (H - 0.5, H + 0.1)):
        _marble(b, b.rect(-0.1, v0, U + 0.1, v1), 0.92, 0.05, 0.16)
    for i, rooms in enumerate(inside):
        X = B * (i + 0.5)
        for (v0, v1), room in zip(((1.55, 3.95), (6.3, 8.6), (10.95, 13.25)), rooms):
            _framed(b, X, 0.55, v0, v1, 0.23, None, (2, 4), room)
        for v0, v1 in ((9.02, 9.5), (4.32, 4.7)):                # the marble blocks between two storeys' windows
            _marble(b, b.rect(X - 0.6, v0, X + 0.6, v1), 0.9)
            stain(b, X + b.rng.uniform(-0.5, 0.5), v0, 0.16, b.rng.uniform(0.3, 0.7), 0.3, SOOT)
    b.grime(0.0, 1.5, 0.42, MOSS)
    b.grime(0.0, 0.7, 0.45, SOOT)
    b.shade(H - 0.5, 0.8, 0.5)
    b.shade(9.8, 0.45, 0.45)
    b.shade(5.0, 0.45, 0.45)


def paint_barracks(name, b, opt):
    U, H = b.W, b.H
    X = U / 2
    if name == "wall":
        _barrack_bays(b, False, (("half", "curtains", "shutters"), ("curtains", "half", "curtains")))
    elif name == "corner":
        _barrack_bays(b, True, (("shutters", "curtains", "half"),))
    elif name == "quoin":
        _ashlar(b, np.ones((b.h, b.w), np.float32), 0.0, H, 0.62, 1.3)
        aged(b, ((H - 0.5, 4.0), (9.8, 2.0), (5.0, 2.4)), 0.0, None, 0.9)
        for v0, v1 in ((5.0, 5.32), (9.8, 10.06), (H - 0.5, H + 0.1)):
            _marble(b, b.rect(-0.1, v0, U + 0.1, v1), 0.92, 0.05, 0.16)
        b.shade(H - 0.5, 0.8, 0.5)
    elif name == "gate":
        full = np.ones((b.h, b.w), np.float32)
        _ashlar(b, full, 0.0, 5.0, 0.62, 1.7)
        aged(b, ((5.0, 2.2),), 0.0, None, 0.9)
        for half, c, k in ((1.45, MARBLE_WHITE, 0.8), (1.12, (74, 48, 32), 1.0)):
            m = b.arch(X, half, 0.0, 2.75)
            _clear(b, m)
            b.mix(m, c, k)
            b.lift(m, 0.06, 0.8, 0.7, 0.14) if half > 1.3 else b.sink(m, 0.12, 0.9)
        for a in range(1, 8):                                     # the arch's stones
            t = math.pi * a / 8
            seam(b, [(X + 1.12 * math.cos(t), 2.75 + 1.12 * math.sin(t)), (X + 1.45 * math.cos(t), 2.75 + 1.45 * math.sin(t))], 0.6, 0.026)
        _marble(b, b.poly([(X - 0.2, 3.75), (X + 0.2, 3.75), (X + 0.3, 4.6), (X - 0.3, 4.6)]), 0.9)
        m = b.arch(X, 1.06, 0.0, 2.75)
        for x in np.arange(-1.0, 1.05, 0.25):                      # two leaves of planks, their studs and straps
            b.mul(b.line([(X + x, 0.0), (X + x, 3.8)], 0.03) * m, 0.6)
        for v in (0.5, 1.5, 2.6):
            b.mul(b.rect(X - 1.06, v, X + 1.06, v + 0.14) * m, 0.62)
            for x in np.arange(-0.9, 1.0, 0.3):
                b.mul(b.oval(X + x, v + 0.07, 0.035, 0.035), 1.9)
        b.mul(b.line([(X, 0.0), (X, 3.8)], 0.07) * m, 0.4)
        b.shade_box(m, 3.85, 1.0, 0.5)
        _marble(b, b.rect(-0.1, 5.0, U + 0.1, H + 0.1), 0.75, 0.05, 0.16)
    elif name == "attic":
        b.mix(b.rect(-0.1, 0.0, U + 0.1, 1.72), MARBLE_WHITE, 0.9)
        wall = b.rect(-0.1, 1.72, U + 0.1, 2.72)
        aged(b, ((1.72, 1.2), (2.7, 0.9)), None, None)
        bricks(b, wall)
        for v0, v1 in ((0.0, 0.3), (0.92, 1.22), (1.22, 1.62)):
            q = b.rect(-0.1, v0, U + 0.1, v1)
            b.lift(q, 0.06, 0.8, 0.8, 0.14)
        for x in np.arange(0.2, U, 0.62):                          # small blocks under the cornice
            b.lift(b.rect(x, 0.42, x + 0.3, 0.84), 0.05, 0.9, 0.7, 0.1)
        for x in np.arange(1.0, U + 0.1, 3.4):                     # the parapet's posts
            _marble(b, b.rect(x - 0.19, 1.72, x + 0.19, 2.72), 0.8)
        _marble(b, b.rect(-0.1, 2.66, U + 0.1, H + 0.1), 0.8, 0.04, 0.08)
        for _ in range(9):
            stain(b, b.rng.uniform(0, U), 2.66, 0.2, b.rng.uniform(0.4, 1.0), 0.34, SOOT)
    elif name == "tiles":
        paint_chapel("tiles", b, opt)
        for _ in range(7):
            stain(b, b.rng.uniform(0, U), H, 0.5, b.rng.uniform(1.5, 5.0), 0.26, (SOOT, MOSS)[int(b.rng.integers(0, 2))])
    elif name == "arms":
        paint_palace("arms", b, opt)
    elif name == "flag":
        u, v = b.cols() * np.ones((b.h, 1), np.float32), b.rows() * np.ones((1, b.w), np.float32)
        for v0, v1, c in ((-0.1, 0.5, (150, 34, 26)), (0.5, 1.5, (214, 160, 44)), (1.5, 2.1, (150, 34, 26))):
            b.mix(b.rect(-0.1, v0, U + 0.1, v1), c)
        b.mix(b.oval(1.0, 1.0, 0.26, 0.34), (132, 52, 34), 0.8)
        b.a *= (1 + 0.24 * np.sin(u * 4.6 + 0.8 * np.sin(v * 1.6)) + 0.08 * b.noise(0.5))[:, :, None]
        b.shade(H, 0.4, 0.2)
    elif name == "brick":
        aged(b, ((H, 2.0),), None, None)
        bricks(b)
    elif name == "stone":
        aged(b, ((H, 0.8),), None, None)
        seam(b, [(1.5, 0), (1.5, H)], 0.6, 0.026)


BARRACK_COLOURS = {"wall": DARK_BRICK, "corner": DARK_BRICK, "brick": DARK_BRICK, "attic": DARK_BRICK, "tiles": TILE, "quoin": GRAY, "gate": GRAY, "arms": MARBLE_WHITE,
                   "stone": MARBLE_WHITE, "flag": (214, 160, 44)}

class Carving:
    """A relief kept as heights and lit only at the end, so that every shape catches the same light: scrolls,
    leaves, flags, a shield and its crown."""

    def __init__(self, b):
        self.b, self.z = b, np.zeros((b.h, b.w), np.float32)

    def add(self, m, height, soft):
        """A rounded body over what is already there."""
        q = sum(self.b.blur(m, soft * k) for k in (0.3, 0.7, 1.3)) / 3
        dome = np.clip((q - 0.42) / 0.58, 0, 1) ** 0.65
        self.z = self.z * (1 - 0.75 * m) + m * (0.75 * np.minimum(self.z, 0.1) + height * (0.30 + 0.70 * dome))

    def cut(self, m, depth, soft=0.02):
        self.z -= depth * self.b.blur(m, soft)

    def stroke(self, pts, widths):
        """The mask of a band of changing width along a path."""
        def draw(d, P):
            k = self.b.d
            q = [P(*p) for p in pts]
            for (x, y), w in zip(q, widths):
                d.ellipse((x - w * k, y - w * k, x + w * k, y + w * k), fill=255)
            for (x0, y0), (x1, y1), w in zip(q, q[1:], widths):
                d.line((x0, y0, x1, y1), fill=255, width=max(1, round(2 * w * k)))
        return self.b._mask(draw)

    def scroll(self, u, v, r, side=1, turns=1.6, start=90.0, height=0.12):
        """A volute that winds inward, with a groove along its middle and an eye."""
        t = np.linspace(0, 1, 60)
        a = np.radians(start) - side * t * turns * 2 * math.pi
        rad = r * (1 - 0.86 * t ** 0.85)
        pts = np.c_[u + rad * np.cos(a), v + rad * np.sin(a)]
        w = r * (0.21 - 0.12 * t)
        self.add(self.stroke(pts, w), height, r * 0.16)
        self.cut(self.stroke(pts, w * 0.20), height * 0.30, 0.008)
        self.add(self.b.oval(u, v, r * 0.2, r * 0.2), height * 1.15, r * 0.14)

    def leaf(self, u, v, length, angle, wide, bend=0.0, lobes=4, height=0.10):
        """An acanthus leaf: lobes at both sides, a rib, veins, its tip turned over."""
        t = np.linspace(0, 1, 44)
        a = math.radians(angle) + bend * t
        du = np.cumsum(np.cos(a)) / len(t) * length
        dv = np.cumsum(np.sin(a)) / len(t) * length
        sp = np.c_[u + du, v + dv]
        n = np.c_[-np.sin(a), np.cos(a)]
        half = wide * np.sin(np.pi * np.clip(0.10 + 0.88 * t, 0, 1)) ** 0.8 * (0.62 + 0.38 * np.abs(np.sin(np.pi * lobes * t)) ** 0.6)
        self.add(self.b.poly([tuple(p) for p in sp + n * half[:, None]] + [tuple(p) for p in (sp - n * half[:, None])[::-1]]), height, wide * 0.55)
        self.cut(self.stroke(sp, np.full(len(t), wide * 0.07)), height * 0.45, 0.006)
        for k in range(1, lobes + 1):
            i = min(len(t) - 1, int((k - 0.55) / lobes * len(t)))
            for q in (-1, 1):
                d = sp[i] + (n[i] * q + 0.8 * np.array([math.cos(a[i]), math.sin(a[i])])) * half[i] * 0.72
                self.cut(self.stroke([tuple(sp[i]), tuple(d)], [wide * 0.05] * 2), height * 0.35, 0.006)
        self.add(self.b.oval(*sp[-1], wide * 0.20, wide * 0.17), height * 1.1, wide * 0.12)

    def swag(self, u0, v0, u1, v1, sag, thick, height=0.10):
        """A garland of fruit and leaves hung from two points."""
        n = max(5, int(math.hypot(u1 - u0, sag) * 2.0 / thick))
        for i in range(n):
            t = (i + 0.5) / n
            r = thick * (0.38 + 0.34 * math.sin(math.pi * t)) * self.b.rng.uniform(0.85, 1.2)
            u, v = u0 + (u1 - u0) * t, v0 + (v1 - v0) * t - sag * 4 * t * (1 - t)
            self.add(self.b.oval(u, v + self.b.rng.uniform(-0.25, 0.25) * thick, r, r * 0.92), height * self.b.rng.uniform(0.8, 1.1), r * 0.7)

    def flag(self, u, v, length, angle, cloth, side, height=0.07):
        """A staff with its tip and a cloth that falls in folds."""
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        end = (u + length * c, v + length * s)
        top, low = (u + 0.93 * length * c, v + 0.93 * length * s), (u + 0.45 * length * c, v + 0.45 * length * s)
        out = [(low[0] + side * cloth * 0.75, low[1] - cloth * 0.42), (low[0] + side * cloth * 1.02, low[1] + cloth * 0.05), (top[0] + side * cloth * 0.80, top[1] - cloth * 0.32)]
        self.add(self.b.poly([top, low] + out), height, cloth * 0.22)
        for t in (0.25, 0.5, 0.75):
            a = (top[0] * (1 - t) + low[0] * t, top[1] * (1 - t) + low[1] * t)
            e = (out[2][0] * (1 - t) + out[0][0] * t, out[2][1] * (1 - t) + out[0][1] * t)
            self.cut(self.stroke([a, e], [0.02, 0.045]), height * 0.7, 0.02)
        self.add(self.stroke([(u, v), end], [0.035, 0.035]), height * 1.5, 0.03)
        self.add(self.b.oval(end[0], end[1], 0.075, 0.075), height * 1.6, 0.05)

    def beads(self, pts, r, height=0.08):
        for u, v in pts:
            self.add(self.b.oval(u, v, r, r), height, r * 0.7)

    def crown(self, u, v, w, height=0.13):
        """The royal crown: a jewelled band, leaves, five hoops with their pearls, the orb and its cross."""
        self.add(self.b.oval(u, v + w * 0.42, w * 0.86, w * 0.46), height * 0.6, w * 0.3)
        for x in (-0.80, -0.42, 0.0, 0.42, 0.80):
            t = np.linspace(0, 1, 14)
            pts = np.c_[u + w * (x + (0.0 - x) * t ** 2.2 + 0.24 * x * np.sin(np.pi * t)), v + w * (0.16 + 0.78 * np.sin(np.pi / 2 * t))]
            self.add(self.stroke(pts, np.full(14, w * 0.062)), height, w * 0.05)
            self.beads([tuple(p) for p in pts[2::3]], w * 0.05, height * 1.2)
        self.add(self.b.rect(u - w * 0.92, v - w * 0.10, u + w * 0.92, v + w * 0.18), height * 1.15, w * 0.09)
        self.beads([(u + w * k * 0.23, v + w * 0.04) for k in range(-3, 4)], w * 0.075, height * 1.45)
        for x in (-0.86, -0.43, 0.0, 0.43, 0.86):
            self.add(self.b.poly([(u + w * (x - 0.13), v + w * 0.16), (u + w * (x + 0.13), v + w * 0.16), (u + w * (x + 0.17), v + w * 0.36), (u + w * x, v + w * 0.46), (u + w * (x - 0.17), v + w * 0.36)]), height * 1.2, w * 0.08)
        self.add(self.b.oval(u, v + w * 1.05, w * 0.15, w * 0.15), height * 1.2, w * 0.1)
        self.add(np.maximum(self.b.rect(u - w * 0.035, v + w * 1.15, u + w * 0.035, v + w * 1.44), self.b.rect(u - w * 0.11, v + w * 1.28, u + w * 0.11, v + w * 1.35)), height, 0.02)

    def shield(self, u, v, w, h, height=0.13):
        """The quartered arms on a shield with a rolled frame, inside the collar of an order."""
        def form(k):
            return [(u + w * x * k, v + h * (0.5 + (y - 0.5) * k)) for x, y in ((-0.88, 1.0), (0, 0.94), (0.88, 1.0), (1.0, 0.80), (0.92, 0.50), (0.94, 0.30), (0.70, 0.10), (0.28, 0.03), (0, -0.06), (-0.28, 0.03), (-0.70, 0.10), (-0.94, 0.30), (-0.92, 0.50), (-1.0, 0.80))]
        a = np.linspace(math.radians(200), math.radians(340), 19)
        self.beads(np.c_[u + w * 1.22 * np.cos(a), v + h * 0.52 + h * 0.70 * np.sin(a)], w * 0.085, height * 0.7)
        self.add(self.b.oval(u, v - h * 0.27, w * 0.13, h * 0.09), height * 0.8, w * 0.07)
        self.add(self.b.poly(form(1.0)), height, w * 0.12)
        inner = self.b.poly(form(0.80))
        self.cut(inner, height * 0.55, 0.025)
        self.cut(np.maximum(self.b.line([(u, v + h * 0.10), (u, v + h * 0.90)], 0.03), self.b.line([(u - w * 0.74, v + h * 0.52), (u + w * 0.74, v + h * 0.52)], 0.03)) * inner, height * 0.35, 0.008)
        for sx, sy in ((-1, 1), (1, -1)):                          # castles
            x, y = u + sx * w * 0.37, v + h * (0.52 + sy * 0.20)
            for dx, w2, h2 in ((-0.17, 0.08, 0.20), (0.17, 0.08, 0.20), (0, 0.11, 0.27)):
                self.add(self.b.rect(x + w * (dx - w2), y - h * 0.13, x + w * (dx + w2), y - h * 0.13 + h * h2), height * 0.95, w * 0.05)
        for sx, sy in ((1, 1), (-1, -1)):                          # lions
            x, y = u + sx * w * 0.37, v + h * (0.52 + sy * 0.20)
            for pts, r in (((( -0.10, -0.12), (0.02, 0.0), (0.03, 0.10)), 0.085), (((0.0, 0.04), (0.16, 0.09)), 0.035), (((0.0, -0.02), (0.17, -0.02)), 0.035), (((-0.09, -0.12), (0.10, -0.14)), 0.04), (((-0.12, -0.1), (-0.2, 0.02), (-0.14, 0.13)), 0.025)):
                self.add(self.stroke([(x + w * a_, y + h * b_) for a_, b_ in pts], [w * r] * len(pts)), height * 0.95, w * 0.05)
            self.add(self.b.oval(x + w * 0.05, y + h * 0.13, w * 0.10, h * 0.055), height, w * 0.06)
        self.add(self.b.oval(u, v + h * 0.52, w * 0.17, h * 0.11), height * 1.05, w * 0.08)

    def light(self, k=1.0, gain=1.10):
        """The daylight on it: from above and a little from the left, dark in every hollow, a shadow below."""
        b, z = self.b, self.z
        gy, gx = np.gradient(z * b.d)
        n = np.sqrt(1 + gx ** 2 + gy ** 2)
        lit = (0.63 + 0.66 * gy + 0.34 * gx) / n
        soft = lambda a, r: b.blur(np.clip(a / 0.4, 0, 1), r) * 0.4  # noqa: E731
        hollow = np.clip(soft(z, 0.10) - z, 0, 1) * 5.0 + np.clip(soft(z, 0.26) - z, 0, 1) * 3.4
        cast = np.clip(np.roll(z, (round(0.10 * b.d), round(0.05 * b.d)), (0, 1)) - z - 0.03, 0, 1) * 4.5
        f = (0.36 + 1.02 * np.clip(lit, 0, 1.15)) * np.exp(-np.clip(hollow, 0, 1.1)) * (1 - np.clip(cast, 0, 0.48))
        f = 1 + k * (f * (1 + 0.5 * np.clip(z, 0, 0.3)) - 1)
        b.a *= (f * (1 + (gain - 1) * np.clip(z / 0.04, 0, 1)))[:, :, None]
        b.dirt *= (1 - 0.30 * np.clip(hollow, 0, 0.8))[:, :, None]


def royal_arms(b, X, base, k=1.0):
    """The royal arms over a cornice: flags, palms and rolling leaves at both sides of the crowned shield."""
    c = Carving(b)
    for s in (-1, 1):
        for a, n, w in ((66, 2.75, 0.80), (45, 2.70, 0.78)):
            c.flag(X + s * 0.45 * k, base + 0.75 * k, n * k, a if s > 0 else 180 - a, w * k, s)
        c.leaf(X + s * 0.85 * k, base + 0.95 * k, 1.75 * k, 12 if s > 0 else 168, 0.26 * k, -s * 0.55, 5)
        c.scroll(X + s * 2.72 * k, base + 0.48 * k, 0.42 * k, -s, 1.6, 90)
        c.leaf(X + s * 2.35 * k, base + 0.72 * k, 0.75 * k, 152 if s < 0 else 28, 0.17 * k, s * 0.9, 3)
        c.scroll(X + s * 1.62 * k, base + 0.55 * k, 0.50 * k, s, 1.6, 90)
        c.leaf(X + s * 1.15 * k, base + 0.35 * k, 0.95 * k, 160 if s < 0 else 20, 0.20 * k, s * 0.7, 4)
    c.shield(X, base + 0.52 * k, 1.02 * k, 2.05 * k)
    for s in (-1, 1):
        c.scroll(X + s * 1.02 * k, base + 2.42 * k, 0.26 * k, s, 1.4, 90)
    c.crown(X, base + 2.72 * k, 0.78 * k)
    c.light()


def pantiles(b, wide=0.27, course=0.42, moss=0.55):
    """Old curved tiles, each one shaped by hand: columns that lean, every tile of its own clay, some slipped,
    chipped or changed for a new one, soot in the channels, moss and lichen where the water stands."""
    v = b.H - b.rows() * np.ones((1, b.w), np.float32) + 0.05 * b.noise(1.7) + 0.02 * b.noise(0.4)
    u = b.cols() * np.ones((b.h, 1), np.float32) + 0.045 * b.noise(1.6, 2.6) + 0.018 * b.noise(0.35)
    x = u / wide
    i = np.floor(x).astype(int) + 2
    x = x - np.floor(x)
    cols, rows = int(b.W / wide) + 8, int(b.H / course) + 6
    i = np.clip(i, 0, cols - 1)
    y = v / course + (0.34 * b.rng.random(cols))[i] + 0.16 * (2 * x - 1) ** 2
    j = np.clip(np.floor(y).astype(int) + 1, 0, rows - 1)
    y = y - np.floor(y)
    at = lambda g: g[j, i].astype(np.float32)  # noqa: E731
    r = b.rng.random((rows, cols))
    tone = at(np.clip(b.rng.normal(0, 1, (rows, cols)), -2, 2))
    slip = at(b.rng.random((rows, cols)) < 0.09)
    clay = np.array((134, 68, 45), np.float32) * np.ones((rows, cols, 3), np.float32)
    for lo, hi, colour in ((0.0, 0.22, (152, 74, 46)), (0.22, 0.42, (112, 52, 36)), (0.42, 0.48, (166, 116, 84)), (0.48, 0.58, (84, 46, 38)), (0.58, 0.74, (140, 62, 40))):
        clay[(r >= lo) & (r < hi)] = colour
    mine = clay[j, i] / np.array(TILE, np.float32)
    half = 0.335 + 0.085 * y                                        # every tile is wider at its lower end
    q = np.clip(1 - np.abs(x - 0.5) / half, 0, 1)
    over = np.clip(q * 6, 0, 1)
    f = 0.60 + 0.62 * np.sin(np.pi / 2 * np.clip(q * 1.25, 0, 1)) - 0.20 * (x - 0.5) / half
    f = f * (0.74 + 0.40 * y) * (1 + 0.10 * tone)
    f = np.where(y < 0.15, f * (0.42 + 3.0 * y), f)                 # the shadow of the one above
    f = np.where(y > 0.91, f * 1.16, f) * (1 - 0.30 * slip * (y < 0.42))
    channel = 0.30 + 0.10 * y
    f, channel = 0.80 + b.tiles * (f - 0.80), 0.80 + b.tiles * (channel - 0.80)
    b.a *= (over[:, :, None] * f[:, :, None] * (1 + 0.85 * (mine - 1)) + (1 - over[:, :, None]) * channel[:, :, None])
    chip = np.clip(b.noise(0.10) * 1.4 + b.noise(0.22) - 1.0, 0, 1) * (y > 0.7)
    b.mul(chip * over, 0.62)
    pale = np.clip(b.noise(0.9) * 0.8 + b.noise(0.16) * 0.8 - 0.55, 0, 1) * over
    b.mix(pale, (184, 160, 124), 0.55)
    green = np.clip(b.noise(1.5) * 1.1 + b.noise(0.3) * 0.7 - 0.55, 0, 1)
    b.mix(green * (0.45 + 0.55 * (1 - over)), (74, 78, 46), moss)
    n = 0.7 * b.noise(2.6) + 0.5 * b.noise(1.0)
    b.a *= (1 + 0.24 * n)[:, :, None]
    b.dirt *= ((1 - 0.24 * (1 - over)) * np.where(y < 0.12, 0.80, 1.0))[:, :, None]
    b.shade(b.H, 0.7, 0.35)


def slates(b, course=0.27, wide=0.24, k=0.16, moss=0.55):
    """Old slate: courses that wander, slates of uneven width, some slipped or missing a corner, blue, grey,
    violet and brown side by side, moss in patches. Under the paint; only the courses' lower edge goes over it."""
    n1 = b.noise(1.4)
    v = b.rows() * np.ones((1, b.w), np.float32) + 0.035 * n1 + 0.018 * b.noise(0.4)
    u = b.cols() * np.ones((b.h, 1), np.float32) + 0.03 * b.noise(0.3)
    j = np.clip(np.floor(v / course).astype(int) + 1, 0, int(b.H / course) + 3)
    rows, cols = int(b.H / course) + 4, int(b.W / wide) + 6
    x = u / wide + 0.5 * (j % 2) + (0.35 * b.rng.random(rows))[j]
    i = np.clip(np.floor(x).astype(int) + 1, 0, cols - 1)
    at = lambda g: g[j, i].astype(np.float32)  # noqa: E731
    tone, warm = at(np.clip(b.rng.normal(0, 1, (rows, cols)), -2.2, 2.2)), at(np.clip(b.rng.normal(0, 1, (rows, cols)), -2, 2))
    slip = at(b.rng.random((rows, cols)) < 0.12) * 0.22
    y = np.clip((v / course) % 1.0 + slip, 0, 1)
    k = max(k, 0.13)
    b.a *= np.stack([1 + k * tone + 0.09 * warm, 1 + k * tone + 0.02 * warm, 1 + k * tone - 0.07 * warm], 2)
    low, side = np.clip(1 - y / 0.24, 0, 1), ((x % 1.0) < 0.030 / wide)
    keep = np.clip(0.8 + 0.7 * b.noise(0.9), 0.25, 1.0)
    b.a *= ((1 - 0.50 * low * keep) * (1 + 0.16 * np.clip((y - 0.72) / 0.28, 0, 1) * keep) * np.where(side, 1 - 0.32 * keep, 1.0))[:, :, None]
    green, rust = np.clip(1.4 * b.noise(1.9) + 0.5 * b.noise(0.5) - 0.35, 0, 1), np.clip(1.3 * b.noise(1.5) - 0.45, 0, 1)
    b.a *= 1 + moss * green[:, :, None] * (np.array([0.80, 0.92, 0.62], np.float32) - 1) + 0.6 * rust[:, :, None] * (np.array([1.16, 1.02, 0.86], np.float32) - 1)
    b.dirt *= (1 - 0.18 * low * keep)[:, :, None]


def paint_chapitel(name, b, opt):
    U, H = b.W, b.H
    X = U / 2
    if name == "slate":
        slates(b)
        aged(b, ((H, 2.6),), None, None, 1.1)
        for _ in range(9):
            stain(b, b.rng.uniform(0, U), H, 0.4, b.rng.uniform(1.0, 3.6), 0.28, (SOOT, MOSS)[int(b.rng.integers(0, 2))])
    elif name in ("bell", "windows"):
        full = np.ones((b.h, b.w), np.float32)
        aged(b, ((H, 2.4), (0.8, 0.8)), None, None, 1.2)
        bricks(b, full)
        for k, v in enumerate(np.arange(0.0, H, 0.48)):              # toothed corner stones
            w = 0.62 if k % 2 else 0.40
            for u0, u1 in ((-0.1, w), (U - w, U + 0.1)):
                _marble(b, b.rect(u0, v + 0.02, u1, v + 0.46), 0.85, 0.04, 0.07)
        _marble(b, b.rect(-0.1, 0.0, U + 0.1, 0.36), 0.85, 0.05, 0.1)
        if name == "bell":
            for half, c, k in ((1.02, MARBLE_WHITE, 0.55), (0.78, (30, 28, 30), 1.0)):
                m = b.arch(X, half, 1.15, 3.2)
                _clear(b, m)
                b.mix(m, c, k)
                b.lift(m, 0.05, 0.7, 0.6, 0.1) if half > 1 else b.sink(m, 0.12, 0.9)
            m = b.arch(X, 0.78, 1.15, 3.2)
            bell = b.poly([(X - 0.46, 1.95), (X + 0.46, 1.95), (X + 0.32, 2.35), (X + 0.27, 2.85), (X + 0.12, 3.1), (X - 0.12, 3.1), (X - 0.27, 2.85), (X - 0.32, 2.35)])
            b.mix(bell, (128, 98, 52))
            b.lift(bell, 0.12, 1.2, 0.0)
            b.mix(b.rect(X - 0.78, 3.12, X + 0.78, 3.3) * m, (84, 60, 40))
            for x in np.arange(-0.6, 0.7, 0.24):                     # the grille
                b.ink(b.line([(X + x, 1.15), (X + x, 4.0)], 0.035) * m, 0.45)
            _marble(b, b.rect(X - 1.15, 0.95, X + 1.15, 1.17), 0.85, 0.05, 0.1)
        else:
            for x in (X - 1.05, X + 1.05):
                for k, v in enumerate(np.arange(1.1, 4.2, 0.44)):
                    w = 0.80 if k % 2 else 0.62
                    _marble(b, b.rect(x - w, v + 0.02, x + w, v + 0.42), 0.85, 0.04, 0.07)
                _marble(b, b.poly([(x - 0.62, 4.15), (x + 0.62, 4.15), (x + 0.86, 4.85), (x - 0.86, 4.85)]), 0.85, 0.04, 0.08)
                m = b.rect(x - 0.42, 1.1, x + 0.42, 4.15)
                _clear(b, m)
                b.mix(m, (92, 88, 78))
                b.sink(m, 0.1, 0.9)
                for v in np.arange(1.2, 4.1, 0.2):                    # shutters
                    b.ink(b.rect(x - 0.38, v, x + 0.38, v + 0.05) * m, 0.5)
                b.ink(b.rect(x - 0.02, 1.1, x + 0.02, 4.15), 0.4)
        b.shade(H, 0.7, 0.5)
        b.grime(0.0, 0.9, 0.3, SOOT)
    elif name == "cornice":
        aged(b, ((H, 0.8),), None, None)
        bricks(b)
        for v0, v1 in ((0.0, 0.2), (0.42, 0.62), (0.80, 1.2)):
            b.lift(b.rect(-0.1, v0, U + 0.1, v1), 0.06, 0.9, 0.9, 0.12)
        for x in np.arange(0.1, U, 0.34):
            b.ink(b.rect(x, 0.22, x + 0.14, 0.42), 0.55)
    elif name in ("drum", "lantern"):
        slates(b, 0.24, 0.22) if name == "drum" else aged(b, ((H, 1.0),), None, None)
        if name == "drum":
            aged(b, ((H, 1.0),), None, None)
        inner = b.rect(0.30, 0.22, U - 0.30, H - 0.22)
        if name == "lantern":
            _clear(b, inner)
            b.mix(inner, (92, 96, 94))
            for v in np.arange(0.3, H - 0.3, 0.17):
                b.ink(b.rect(0.34, v, U - 0.34, v + 0.05), 0.5)
            b.ink(b.rect(X - 0.03, 0.22, X + 0.03, H - 0.22), 0.4)
        b.sink(inner, 0.08, 0.9)
        for u0, u1 in ((-0.1, 0.16), (U - 0.16, U + 0.1)):
            b.lift(b.rect(u0, -0.1, u1, H + 0.1), 0.05, 0.9, 0.5, 0.08)
        b.shade(H, 0.4, 0.45)
    elif name == "lead":
        aged(b, ((H, 0.4),), None, None)
        b.lift(b.rect(-0.1, 0.12, U + 0.1, 0.36), 0.07, 1.0, 0.5, 0.08)
    elif name == "dormer":
        aged(b, ((H, 0.5),), None, None)
        m = b.rect(0.25, 0.14, 0.65, 0.76)
        b.mix(m, (26, 28, 34))
        b.sink(m, 0.06, 0.9)
        b.ink(b.rect(0.43, 0.14, 0.47, 0.76), 1.7)
    elif name == "gold":
        v = b.rows() / H
        b.a *= (0.62 + 0.75 * np.exp(-((v - 0.68) / 0.2) ** 2))[:, :, None] * np.ones((1, b.w, 1), np.float32)
        b.weather(0.08)
    elif name == "iron":
        b.weather(0.1)


MADRID_BRICK, SLATE_BLUE = (158, 104, 74), (88, 95, 102)
CHAPITEL_COLOURS = {"slate": SLATE_BLUE, "bell": MADRID_BRICK, "windows": MADRID_BRICK, "cornice": MADRID_BRICK, "lead": (112, 116, 116), "drum": SLATE_BLUE,
                    "lantern": (124, 120, 108), "dormer": (120, 116, 106), "gold": (196, 148, 52), "iron": (44, 42, 42)}
PUERTO_COLOURS = {**CHAPEL_COLOURS, **{k: (80, 83, 88) for k in ("tiles", "lead", "leadroof", "cap")},
                  **{k: MADRID_BRICK for k in ("front", "wing_front", "wing_side", "body", "turret", "tympanum", "drum", "reveal")}}
ISIDRO_COLOURS = {**CHAPEL_COLOURS, **{k: (206, 201, 186) for k in ("front", "wing_front", "wing_side", "body", "turret", "tympanum", "drum", "reveal", "hood", "lantern", "entab")},
                  "leadroof": TILE, "lead": (98, 101, 105), "cap": (98, 101, 105)}


def _bare(name, b, opt):
    """Where a wall of the hermitage shows nothing but itself: painted on black, what stays black."""
    k = Board(types.SimpleNamespace(w=b.w, h=b.h, world_w=b.W, world_h=b.H), b.d, (0, 0, 0), np.random.default_rng(1))
    paint_chapel(name, k, opt)
    return (k.a.max(2) < 3).astype(np.float32)


def _domes(b, name):
    """Slate laid between the ribs of a dome."""
    step = {"lead": b.W / 4, "cap": b.W / 2}[name]
    slates(b, 0.27, 0.26, 0.07, moss=0.22)
    for u in np.arange(0.0, b.W + 0.1, step):
        b.lift(b.rect(u - 0.06, -0.1, u + 0.06, b.H + 0.1), 0.04, 0.6, 0.5, 0.05)
    aged(b, ((b.H, 1.6),), None, None, 0.9)


def paint_puerto(name, b, opt):
    """The hermitage in the manner of the Virgen del Puerto: bare brick, pale stone frames, dark slate."""
    look = types.SimpleNamespace(plaster="cream", wall=MADRID_BRICK, door=(112, 34, 26))
    if name in ("tiles", "leadroof"):
        b.a *= np.array([0.80, 0.80, 0.86], np.float32)               # JTMaston asked for a darker roof
        slates(b, k=0.09, moss=0.22)
        aged(b, ((b.H, 2.2),), None, None, 1.0)
        b.shade(b.H, 0.7, 0.35)
    elif name in ("lead", "cap"):
        _domes(b, name)
    else:
        wall = _bare(name, b, look) if PUERTO_COLOURS.get(name) == MADRID_BRICK else None
        paint_chapel(name, b, look)
        if wall is not None:
            bricks(b, wall)


def paint_isidro(name, b, opt):
    """The hermitage in the manner of San Isidro: whitewash, Spanish tiles, slate on the dome."""
    look = types.SimpleNamespace(plaster="white", wall=(206, 201, 186), door=(70, 46, 34))
    if name == "leadroof":
        paint_chapel("tiles", b, look)
    elif name in ("lead", "cap"):
        _domes(b, name)
    else:
        paint_chapel(name, b, look)


# --------------------------------------------------------------------------------------------------
# other looks of the station and the barracks: the same shapes, another sheet

STATION_NAME = "ESTACION DEL NORTE"
ORANGE, ROUGE, BROWN, DARK_ZINC, DARK_SLATE = (186, 116, 70), (150, 78, 54), (92, 60, 42), (86, 88, 90), (84, 82, 79)
OLD_BRICK, WHITISH, GRANITE_GREY = (178, 122, 98), (190, 183, 164), (168, 163, 150)


@contextlib.contextmanager
def _dressed(**colours):
    """The painters of a building with some of this module's colours (or its name) changed for a while."""
    old = {k: globals()[k] for k in colours}
    globals().update(colours)
    try:
        yield
    finally:
        globals().update(old)


def _blocks_on(b, m, *how):
    """`_ashlar` on `m` alone: its joints stop at the windows."""
    a, dirt = b.a.copy(), b.dirt.copy()
    _ashlar(b, np.ones_like(m), *how)
    b.a, b.dirt = a + (b.a - a) * m[:, :, None], dirt + (b.dirt - dirt) * m[:, :, None]


def _tint(b, m, old, new):
    """`m` from one colour to another, its light and shade kept."""
    b.mul(m, np.array(new, np.float32) / np.array(old, np.float32))


def _piping(b, u, v0, v1, w, wall, colour):
    """A thick round moulding that goes down the wall like a column, with its foot, collars and head."""
    m = b.rect(u - w / 2, v0, u + w / 2, v1)
    _clear(b, m)
    b.mix(m, colour)
    x = np.clip((b.cols() - u) / (w / 2), -1, 1)
    b.a *= (1 + m * (0.42 * np.sqrt(np.clip(1 - (x + 0.35) ** 2 / 1.9, 0, 1)) - 0.26 - 0.16 * np.clip(x, 0, 1)))[:, :, None]
    b.lift(m, 0.04, 0.5, 0.5, 0.10)
    for v, h in ((v0 + 0.25, 0.5), (4.45, 0.22), (5.15, 0.22), (v1 - 0.2, 0.4)):
        if v0 < v < v1:
            q = b.rect(u - w * 0.68, v - h / 2, u + w * 0.68, v + h / 2)
            _clear(b, q)
            b.mix(q, tuple(1.12 * c for c in colour))
            b.lift(q, 0.04, 0.7, 0.5, 0.08)


def _zinc_sheets(b, wide=0.62, long=1.7):
    """Dark zinc in sheets: standing seams down the slope, a lap here and there, rain and a pale bloom."""
    u, v = b.cols() * np.ones((b.h, 1), np.float32), b.rows() * np.ones((1, b.w), np.float32)
    n = max(1, round(b.W / wide))
    x = u / (b.W / n)
    i = np.clip(np.floor(x).astype(int), 0, n - 1)
    x = x - np.floor(x)
    y = v / long + b.rng.random(n).astype(np.float32)[i]
    j = np.floor(y).astype(int)
    tone = np.clip(b.rng.normal(0, 1, (int(b.H / long) + 4, n)), -2, 2).astype(np.float32)
    b.a *= (1 + 0.07 * tone[np.clip(j, 0, tone.shape[0] - 1), i])[:, :, None]
    seam_, lap = np.exp(-(((x + 0.5) % 1.0 - 0.5) * (b.W / n) / 0.045) ** 2), np.exp(-((y - j) * long / 0.03) ** 2)
    b.a *= (1 + 0.42 * np.roll(seam_, -1, 1) - 0.46 * np.roll(seam_, max(1, round(0.05 * b.d)), 1) - 0.24 * lap)[:, :, None]
    b.weather(0.12, -0.2)
    b.mix(np.clip(b.noise(0.3, 1.8) * 0.8 + b.noise(0.7) * 0.5 - 0.35, 0, 1), (138, 142, 144), 0.35)
    aged(b, ((b.H, 2.2),), None, None, 0.8)


def _station_look(which, name, b, opt):
    """The station as another of Madrid's: "mediodia", maroon and orange brick under dark zinc, or "delicias",
    orange blocks between brown piping under dark slate."""
    south = which == "mediodia"
    wall, trim, frame = (ROUGE, ORANGE, (176, 150, 116)) if south else (ORANGE, BROWN, BROWN)
    U, H = b.W, b.H
    if name in ("slate", "zinc", "cap"):
        _zinc_sheets(b) if south or name != "slate" else slates(b, 0.27, 0.26, 0.09, moss=0.25)
        if not south and name == "slate":
            aged(b, ((H, 2.4),), None, None, 0.9)
        return
    colours = dict(CREAM=trim, FRAME=frame, STATION_NAME="ESTACION DEL MEDIODIA" if south else "ESTACION DE DELICIAS")
    walls = name in ("bay", "middle", "pier", "tower")
    if walls:
        k = Board(types.SimpleNamespace(w=b.w, h=b.h, world_w=b.W, world_h=b.H), b.d, (0, 0, 0), np.random.default_rng(1))
        with _dressed(**{**colours, "OLIVE": (0, 0, 0)}):
            paint_station(name, k, opt)
        bare = (k.a.max(2) < 3).astype(np.float32)
        X = U / 2
        raised = [b.rect(-0.1, 4.45, U + 0.1, 5.15)]                  # what stands proud of the wall, in the other colour
        if name == "bay":
            raised.append(b.rect(0.45, 5.25, U - 0.45, 9.95))
        elif name == "middle":
            raised += [b.arch(X + c, 0.92, 5.2, 8.35) for c in (-2.5, 0.0, 2.5)] + [b.rect(-0.1, 9.62, U + 0.1, 10.5)]
        elif name == "tower":
            raised.append(b.arch(X, 1.22, 5.25, 8.45))
        else:
            raised.append(b.rect(0.28, 5.7, U - 0.28, 9.8))
        raised = np.clip(sum(raised), 0, 1) * bare
        with _dressed(**{**colours, "OLIVE": trim if south else wall}):
            paint_station(name, b, opt)
        low = b.rect(-0.1, -0.1, U + 0.1, 4.45) * bare
        up = bare * (1 - np.clip(low + raised, 0, 1))
        _tint(b, raised, wall, trim)
        if south:
            _blocks_on(b, low, 0.0, 4.45, 0.62, 1.25)
            bricks(b, up)
            for u in ((0.0, U) if name in ("tower", "pier") else ()):       # orange blocks at the corners
                for j in range(int((H - 5.15) / 0.45)):
                    w = 0.62 if j % 2 else 0.42
                    q = b.rect(u - w, 5.15 + j * 0.45, u + w, 5.6 + j * 0.45 - 0.03) * bare
                    b.mix(q, trim, 0.85)
                    b.lift(q, 0.03, 0.5, 0.25, 0.04)
        else:
            _blocks_on(b, np.clip(low + up, 0, 1), 0.0, H, 0.46, 0.95)
            for u, w in {"bay": ((0.17, 0.34), (U - 0.17, 0.34)), "pier": ((X, 0.72),), "tower": ((0.2, 0.4), (U - 0.2, 0.4)),
                         "middle": ((0.22, 0.44), (X - 1.25, 0.36), (X + 1.25, 0.36), (U - 0.22, 0.44))}[name]:
                _piping(b, u, 0.0, 9.55, w, bare, BROWN)
        aged(b, ((H, 3.0), (4.45, 2.0)), 0.0, None, 0.9)
        return
    with _dressed(**colours):
        paint_station(name, b, opt)
    if south and name in ("parapet", "drum_a", "drum_b"):
        bricks(b, (np.abs(b.a[:, :, 0] - b.a[:, :, 2] - (wall[0] - wall[2])) < 60).astype(np.float32), tint=0.07)


def _side_look(which, name, b, opt):
    """The station's low wing in the same two manners."""
    south = which == "mediodia"
    wall, trim, frame = (ROUGE, ORANGE, (176, 150, 116)) if south else (ORANGE, BROWN, BROWN)
    if name in ("tiles", "zinc"):
        _zinc_sheets(b) if south else slates(b, 0.27, 0.26, 0.09, moss=0.25)
        aged(b, ((b.H, 2.0),), None, None, 0.8)
        return
    colours = dict(WHITE=trim, FRAME=frame, GREY=tuple(0.8 * c for c in trim), STATION_NAME="ESTACION DEL MEDIODIA" if south else "ESTACION DE DELICIAS")
    if name == "bay":
        k = Board(types.SimpleNamespace(w=b.w, h=b.h, world_w=b.W, world_h=b.H), b.d, (0, 0, 0), np.random.default_rng(1))
        with _dressed(**colours):
            paint_side(name, k, opt)
            paint_side(name, b, opt)
        bare = (k.a.max(2) < 3).astype(np.float32)
        bricks(b, bare) if south else _blocks_on(b, bare, 0.6, b.H, 0.46, 0.95)
        aged(b, ((b.H, 2.4), (4.22, 1.6)), 0.0, None, 0.8)
        return
    with _dressed(**colours):
        paint_side(name, b, opt)
    if name == "pilaster" and not south:
        _piping(b, b.W / 2, 0.0, b.H, b.W * 0.8, None, BROWN)


def paint_mediodia(name, b, opt):
    _station_look("mediodia", name, b, opt)


def paint_delicias(name, b, opt):
    _station_look("delicias", name, b, opt)


def paint_side_mediodia(name, b, opt):
    _side_look("mediodia", name, b, opt)


def paint_side_delicias(name, b, opt):
    _side_look("delicias", name, b, opt)


def _brick_relief(b, m, k=1.10, drop=0.07):
    """A band, a frame or a pilaster of the wall's own bricks, standing proud of it."""
    b.mul(m, k)
    b.lift(m, 0.05, 0.8, 0.7, drop)


def paint_monteleon(name, b, opt):
    """The barracks in the manner of the palace of Monteleon: worn bare brick with its reliefs in the same
    brick, on a base of whitish blocks; a doorway of carved granite; old tiles."""
    U, H = b.W, b.H
    X = U / 2
    if name in ("wall", "corner"):
        low = b.rect(-0.1, 0.0, U + 0.1, 1.35)
        aged(b, ((H - 0.5, 3.6), (9.8, 2.6), (5.0, 2.4)), None, None, 1.25)
        bricks(b, 1 - low, tint=0.08, mortar=1.18, worn=0.9)
        b.mix(np.clip(b.noise(1.5) * 0.9 + b.noise(0.4) * 0.6 - 0.62, 0, 1) * (1 - low), (196, 170, 138), 0.55)      # what is left of a wash of lime
        b.mix(low, WHITISH, 0.95)
        _blocks_on(b, low, 0.0, 1.35, 0.45, 0.85)
        b.lift(low, 0.05, 0.6, 0.0)
        bays = max(1, round(U / 3.4))
        for i in range(bays + 1):                                  # flat pilasters between the bays
            _brick_relief(b, b.rect(i * 3.4 - 0.26, 1.35, i * 3.4 + 0.26, H - 0.5), 1.08)
        for v0, v1 in ((4.95, 5.12), (5.12, 5.36), (9.75, 9.90), (9.90, 10.1), (H - 0.62, H - 0.4), (H - 0.4, H + 0.1)):
            _brick_relief(b, b.rect(-0.1, v0, U + 0.1, v1), 1.06)
        rooms = (("half", "curtains", "shutters"), ("curtains", "half", "curtains")) if name == "wall" else (("shutters", "curtains", "half"),)
        for i, inside in enumerate(rooms):
            c = 3.4 * (i + 0.5)
            for (v0, v1), room in zip(((1.75, 3.95), (6.3, 8.6), (10.95, 13.25)), inside):
                _brick_relief(b, b.rect(c - 0.92, v0 - 0.30, c + 0.92, v1 + 0.62), 1.08)
                with _dressed(PALE=(182, 128, 98)):
                    _framed(b, c, 0.55, v0, v1, 0.15, None, (2, 4), room)
                for a in np.arange(-0.86, 0.87, 0.145):               # the flat arch of bricks on end
                    seam(b, [(c + a, v1 + 0.17), (c + a * 1.12, v1 + 0.58)], 0.62, 0.022)
                b.lift(b.rect(c - 1.0, v0 - 0.36, c + 1.0, v0 - 0.16), 0.04, 0.8, 0.7, 0.1)
        b.grime(0.0, 1.2, 0.42, MOSS)
        b.shade(H - 0.5, 0.7, 0.32)
        b.shade(9.8, 0.35, 0.2)
        b.shade(5.0, 0.35, 0.2)
    elif name == "quoin":
        aged(b, ((H - 0.5, 4.0), (9.8, 2.0), (5.0, 2.4)), 0.0, None, 1.0)
        bricks(b, 1 - b.rect(-0.1, 0, U + 0.1, 1.35), tint=0.08, mortar=1.18, worn=0.9)
        low = b.rect(-0.1, 0.0, U + 0.1, 1.35)
        b.mix(low, WHITISH, 0.95)
        _blocks_on(b, low, 0.0, 1.35, 0.45, 0.85)
        for j in range(int((H - 1.35) / 0.9)):                      # toothed corners of brick
            _brick_relief(b, b.rect(-0.1 if j % 2 else 0.22, 1.35 + j * 0.9, U + 0.1 if j % 2 else U - 0.22, 2.2 + j * 0.9), 1.09, 0.08)
        b.shade(H - 0.5, 0.8, 0.5)
    elif name == "gate":
        aged(b, ((5.0, 2.2),), 0.0, (0.5, 0.9), 0.9)
        door = b.rect(X - 0.98, 0.0, X + 0.98, 3.25)
        for j in range(8):                                        # jambs of blocks, one long, one short
            for s in (-1, 1):
                w = 0.62 if j % 2 == 0 else 0.46
                q = b.rect(X + s * 0.98 - (w if s < 0 else 0), j * 0.41, X + s * 0.98 + (w if s > 0 else 0), j * 0.41 + 0.37)
                b.mul(q, 1.08)
                b.lift(q, 0.06, 1.0, 0.7, 0.08)
        for a in np.arange(-4, 5):                                 # the lintel's wedges
            q = b.poly([(X + a * 0.33 - 0.15, 3.28), (X + a * 0.33 + 0.15, 3.28), (X + a * 0.37 + 0.165, 3.86), (X + a * 0.37 - 0.165, 3.86)])
            b.mul(q, 1.06)
            b.lift(q, 0.05, 0.9, 0.6, 0.06)
        _clear(b, door)
        b.mix(door, (102, 40, 32))
        for s in (0, 1):
            for v0, v1 in ((0.2, 0.95), (1.08, 1.95), (2.08, 3.05)):
                q = b.rect(X - 0.9 + s * 0.93, v0, X - 0.03 + s * 0.93, v1)
                b.lift(q, 0.05, 0.9, 0.5, 0.05)
                b.sink(b.rect(X - 0.8 + s * 0.93, v0 + 0.1, X - 0.13 + s * 0.93, v1 - 0.1), 0.04, 0.7)
        b.mul(b.line([(X, 0.0), (X, 3.25)], 0.05), 0.4)
        b.shade_box(door, 3.25, 0.8, 0.55)
        b.sink(door, 0.10, 0.9)
        c = Carving(b)
        for s in (-1, 1):
            c.scroll(X + s * 1.30, 4.32, 0.27, -s, 1.5, 90)
            c.leaf(X + s * 1.32, 4.05, 0.62, 262 if s > 0 else 278, 0.17, s * 0.3, 3)
            c.scroll(X + s * 0.62, 4.24, 0.22, s, 1.5, 90)
            c.leaf(X + s * 0.32, 4.02, 0.55, 40 if s > 0 else 140, 0.15, -s * 0.5, 3)
        c.add(b.oval(X, 4.12, 0.22, 0.30), 0.15, 0.12)                # the mask on the key
        c.light()
        for v0, v1 in ((4.62, 4.80), (4.80, 5.05), (5.05, H + 0.1)):
            q = b.rect(-0.1, v0, U + 0.1, v1)
            b.mul(q, 1.08)
            b.lift(q, 0.05, 0.9, 0.7, 0.12)
    elif name == "attic":
        aged(b, ((1.72, 1.2), (2.7, 0.9)), None, None)
        bricks(b, None, tint=0.08, mortar=1.18, worn=0.9)
        for v0, v1 in ((0.0, 0.3), (0.92, 1.22), (1.22, 1.62), (2.66, H + 0.1)):
            _brick_relief(b, b.rect(-0.1, v0, U + 0.1, v1), 1.10)
        for x in np.arange(0.2, U, 0.46):                          # a row of bricks set as teeth
            _brick_relief(b, b.rect(x, 0.44, x + 0.23, 0.84), 1.12, 0.08)
        for x in np.arange(1.0, U + 0.1, 3.4):
            _brick_relief(b, b.rect(x - 0.24, 1.66, x + 0.24, 2.72), 1.08)
    elif name == "tiles":
        pantiles(b, moss=0.8)
        b.mix(np.clip(b.noise(1.2) + 0.7 * b.noise(0.3) - 0.45, 0, 1), (164, 138, 106), 0.35)
        aged(b, ((H, 3.0),), None, None, 1.2)
    elif name == "brick":
        aged(b, ((H, 2.0),), None, None)
        bricks(b, tint=0.08, mortar=1.18, worn=0.9)
    elif name == "arms":
        with _dressed(PALE=GRANITE_GREY):
            paint_palace("arms", b, opt)
    else:
        paint_barracks(name, b, opt)


MEDIODIA_COLOURS = {**{k: ORANGE for k in ("entab", "block", "arch", "stone", "shield", "lunette", "clock", "reveal")},
                    **{k: ROUGE for k in ("bay", "middle", "pier", "tower", "parapet", "drum_a", "drum_b")}, **{k: DARK_ZINC for k in ("slate", "zinc", "cap")}, "rust": RUST, "marble": MARBLE, "canopy": RUST}
DELICIAS_COLOURS = {**{k: BROWN for k in ("entab", "block", "arch", "stone", "shield", "reveal", "clock", "lunette")},
                    **{k: ORANGE for k in ("bay", "middle", "pier", "tower", "parapet", "drum_a", "drum_b")}, **{k: DARK_SLATE for k in ("slate", "zinc", "cap")}, "rust": BROWN, "marble": BROWN, "canopy": BROWN}
MEDIODIA_SIDE = {"bay": ROUGE, "attic": ROUGE, "tiles": DARK_ZINC, "zinc": DARK_ZINC, "canopy": RUST}
DELICIAS_SIDE = {"bay": ORANGE, "crest": ORANGE, "dormer": ORANGE, "attic": ORANGE, "tiles": DARK_SLATE, "zinc": DARK_SLATE, "canopy": BROWN}
MONTELEON_COLOURS = {**{k: OLD_BRICK for k in ("wall", "corner", "quoin", "brick", "attic")}, "tiles": TILE, "gate": GRANITE_GREY, "arms": GRANITE_GREY, "stone": GRANITE_GREY, "flag": (214, 160, 44)}


BUILDINGS = {"chapel_puerto": (monuments.chapel, paint_puerto), "chapel_isidro": (monuments.chapel, paint_isidro),
             "chapitel": (monuments.chapitel, paint_chapitel), "barracks": (monuments.barracks, paint_barracks), "gate": (monuments.gate, paint_gate), "chapel": (monuments.chapel, paint_chapel),
             "station": (lambda size: monuments.station(size, bay=3.2), paint_station), "station_side": (monuments.station_side, paint_side),
             "station_mediodia": (lambda size: monuments.station(size, bay=3.2), paint_mediodia), "station_delicias": (lambda size: monuments.station(size, bay=3.2), paint_delicias),
             "side_mediodia": (monuments.station_side, paint_side_mediodia), "side_delicias": (monuments.station_side, paint_side_delicias),
             "barracks_monteleon": (monuments.barracks, paint_monteleon),
             "palace": (monuments.palace, paint_palace), "palace_stairs": (monuments.palace_stairs, paint_palace_stairs)}
COLOURS = {"chapel_puerto": (PUERTO_COLOURS, MADRID_BRICK), "chapel_isidro": (ISIDRO_COLOURS, (206, 201, 186)), "chapitel": (CHAPITEL_COLOURS, None), "gate": (GATE_COLOURS, (176, 167, 145)), "chapel": (CHAPEL_COLOURS, None), "station": (STATION_COLOURS, CREAM), "station_side": (SIDE_COLOURS, WHITE),
           "palace": (PALACE_COLOURS, LIMESTONE), "palace_stairs": (STAIR_COLOURS, STONE), "barracks": (BARRACK_COLOURS, None),
           "station_mediodia": (MEDIODIA_COLOURS, ORANGE), "station_delicias": (DELICIAS_COLOURS, BROWN), "side_mediodia": (MEDIODIA_SIDE, ORANGE), "side_delicias": (DELICIAS_SIDE, BROWN),
           "barracks_monteleon": (MONTELEON_COLOURS, OLD_BRICK)}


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
        b.relief, b.age, b.tiles = RELIEF.get(which, 1.0), AGE.get(which, 0.0), TILES.get(which, 0.95)
        paint(name, b, opt)
        if which in BRUSHED and name not in SMOOTH:
            brushed(b, BRUSHED[which])
        at = (slice(r.y, r.y + r.h), slice(r.x, r.x + r.w))
        out[at], dirt[at], full[at] = np.clip(b.a, 0, 255), np.clip(b.dirt, 0.05, 1.6), True
    return model, bleed(out, full.copy()), bleed(dirt, full.copy())


# --------------------------------------------------------------------------------------------------
# the paint over the drawing: a LoRA of the original game's hand (docs/texture-maker.md)

SHEETS = {
    "gate": "a western european monument for a strategy game, old weathered smooth plain stone walls with rain stains, carved cream stone reliefs, cream and grey and brown colours",
    "chapel": "a mediterranean church for a strategy game, stained cream plaster facade with a dark red door and barred windows, terracotta roof "
              "tiles, grey lead roof, cream and brown and grey colours",
    "station": "a western european building for a strategy game, old weathered smooth plain cream stone facade with rain stains, tall barred windows, grey slate roof, grey metal dome, "
               "cream and grey colours",
    "station_side": "a western european building for a strategy game, old weathered red plaster facade with rain stains, white stone arches and barred windows, white stone trim, "
                    "terracotta roof tiles, red and white and orange colours",
    "palace": "a mediterranean palace for a strategy game, old weathered cream stone facade with rain stains, tall pilasters and framed windows with blue glass, "
              "grey lead roof, cream and brown and grey colours",
    "palace_stairs": "a mediterranean stone wall for a strategy game, old weathered stone block wall with rain stains and moss, barred windows, cream stone balustrade, "
                     "cream and brown and grey colours",
    "barracks": "a western european barracks for a strategy game, old dark brown brick wall with white stone window frames and grey stone corner blocks, rain stains, "
                "terracotta roof tiles, brown and white and grey and orange colours"}
SHEETS["chapel_puerto"] = ("a mediterranean church for a strategy game, old weathered brown brick walls with cream stone window frames, a dark red door and barred windows, "
                           "dark blue grey slate roof tiles, rain stains, brown and cream and blue grey colours")
SHEETS["chapel_isidro"] = ("a mediterranean church for a strategy game, stained white plaster facade with a dark brown door and barred windows, terracotta roof tiles, "
                           "grey slate dome, white and orange and grey colours")
# parts whose shapes are lost at the sheet's scale: painted again by themselves, enlarged
SHEETS["chapitel"] = ("a western european tower for a strategy game, old dark blue grey slate roof tiles with rain stains and moss, weathered brown brick wall with white stone corner blocks, "
                      "grey lead trim, blue grey and brown and white colours")
ROYAL = "carved cream stone royal coat of arms in deep relief, a crown over a quartered shield, flags and acanthus scrolls at its sides"
FINE = {"chapitel": {"bell": "brown brick bell tower with a bronze bell in an arch, white stone corner blocks"}, "gate": {"frieze": "carved cream stone frieze, castle towers and round shields in relief between grooved blocks",
                 "mask": "carved stone face of an old bearded man with curly hair",
                 "arms": "carved cream stone oval shield with a round boss", "carved": "carved cream stone armour",
                 "column": "smooth plain pale grey stone column"},
        "chapel_puerto": {"turret": "brown brick bell tower with a bronze bell in an arch"}, "chapel_isidro": {"turret": "white plaster bell tower with a bronze bell in an arch"},
        "chapel": {"turret": "cream plaster bell tower with a bronze bell in an arch", "hood": "cream plaster and carved stone moulding"},
        "station": {"shield": "carved cream stone shield"},
        "station_side": {"crest": "carved white stone gable with a round clock, a crowned shield and acanthus leaves in deep relief"},
        "palace": {"arms": ROYAL, "clock": "carved cream stone gable with a round clock, a crowned shield and acanthus scrolls in deep relief",
                   "rail": "white stone balustrade with turned balusters"},
        "palace_stairs": {"rail": "white stone balustrade with turned balusters"},
        "barracks": {"arms": ROYAL}}


AVOID = {"chapel_puerto": "cracks, ", "chapel_isidro": "bricks, cracks, ", "chapitel": "cracks, ", "gate": "stone blocks, bricks, masonry, tiles, thick black lines, cracks, ", "station": "bricks, irregular stone blocks, cracks, ", "station_side": "bricks, stone blocks, cracks, ",
         "palace": "bricks, irregular stone blocks, cracks, ", "palace_stairs": "bricks, cracks, ", "barracks": "cracks, "}
CONTRAST = {"chapel": 1.4, "chapel_puerto": 1.05, "chapel_isidro": 1.25, "chapitel": 1.05, "gate": 1.1, "station": 1.05, "station_side": 1.05, "palace": 1.05, "palace_stairs": 1.05, "barracks": 1.05}
RELIEF = {"chapel_puerto": 0.7, "chapel_isidro": 0.8, "chapitel": 0.55, "palace": 0.45, "palace_stairs": 0.5, "barracks": 0.5, "gate": 0.75, "station": 0.5, "station_side": 0.5}                    # smooth ashlar: more would turn its hair lines into gaps
TILES = {"chapel": 0.72, "chapel_isidro": 0.74}                    # their sheets get more contrast at the end
AGE = {"gate": 1.0, "station": 0.9, "station_side": 0.9}         # the ones drawn before `aged`


BRUSHED = {"gate": 1.0, "palace": 0.7, "palace_stairs": 0.7, "station": 0.8, "station_side": 0.8, "barracks": 0.7, "chapel": 0.8, "chapel_isidro": 0.8, "chapel_puerto": 0.7, "chapitel": 0.7}
SMOOTH = {"arms", "mask", "clock", "crest", "shield", "tablet", "rail", "flag", "cloth", "frieze", "carved",
          "lead", "leadroof", "cap", "zinc", "metal", "slate", "slates", "tiles", "roof", "dome", "glass", "shed", "door", "canopy"}         # carved or written: strokes would eat them


SHEETS.update(
    station_mediodia="a western european building for a strategy game, old weathered maroon brick facade with orange terracotta stone blocks around tall barred windows, rain stains, "
                     "dark grey zinc roof with seams, maroon and orange and dark grey colours",
    station_delicias="a western european building for a strategy game, old weathered orange terracotta block wall with thick dark brown columns between tall windows with brown frames, "
                     "rain stains, dark grey slate roof, orange and brown and dark grey colours",
    side_mediodia="a western european building for a strategy game, old weathered maroon brick facade with orange terracotta arches and window frames, rain stains, "
                  "dark grey zinc roof with seams, maroon and orange and dark grey colours",
    side_delicias="a western european building for a strategy game, old weathered orange terracotta block wall with dark brown arches and window frames, rain stains, "
                  "dark grey slate roof, orange and brown and dark grey colours",
    barracks_monteleon="a mediterranean palace for a strategy game, old worn pinkish brown brick wall with brick window frames in relief, a base of whitish stone blocks, a dark red wooden door "
                       "in a carved grey granite doorway, old worn terracotta roof tiles, rain stains, brown and grey and orange colours")
FINE.update(station_mediodia={}, station_delicias={},
            side_mediodia={"crest": "carved orange terracotta gable with a round clock, a crowned shield and acanthus leaves in deep relief"},
            side_delicias={"crest": "carved dark brown gable with a round clock, a crowned shield and acanthus leaves in deep relief"},
            barracks_monteleon={"arms": ROYAL.replace("cream stone", "grey granite"), "gate": "dark red panelled wooden door in a carved grey granite baroque doorway, block jambs, scrolls and a cornice"})
for _k in ("station_mediodia", "station_delicias", "side_mediodia", "side_delicias", "barracks_monteleon"):
    AVOID[_k], CONTRAST[_k], RELIEF[_k], BRUSHED[_k] = "cracks, ", 1.05, 0.55, 0.6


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


# How much each region shines, 0 to 255: the red channel of the game's bump map. A flat roof that faces the sun turns
# white at about 70 in the game, so slate stays near 20 and the zinc of a dome near 60.
_STATION = dict(slate=22, zinc=62, cap=62)
_CHAPEL = dict(lead=56, leadroof=36, cap=56)
SHEEN = dict(station=_STATION, station_mediodia=dict(slate=36, zinc=62, cap=62), station_delicias=_STATION,
             station_side=dict(tiles=22, zinc=62), side_mediodia=dict(tiles=36, zinc=62),
             side_delicias=dict(tiles=22, zinc=62), palace=dict(slate=26, ribs=52), chapel=_CHAPEL,
             chapel_puerto=_CHAPEL, chapel_isidro=_CHAPEL, chapitel=dict(slate=20, lead=60, gold=120, iron=50))
# The LoRA paints brick too orange: how much of its colour the stone and the brick of a look keep.
TONE = dict(station_mediodia=(.52, .74), side_mediodia=(.52, .74), station_delicias=(.60, .66),
            side_delicias=(.60, .66), barracks_monteleon=(.62, .62))


def sheen(which, rgb):
    """The red channel for the bump map of a finished sheet: the level of each region, livelier where it is light."""
    a = np.asarray(rgb)[..., :3].astype(float).mean(2)
    out, k = np.zeros(a.shape), a.shape[0] / 2048
    regions = BUILDINGS[which][0](1024).atlas.regions if which in SHEEN else {}
    for name, level in SHEEN.get(which, {}).items():
        r = regions.get(name)
        if r is None:
            continue
        s = np.s_[int(r.y * k):int(np.ceil((r.y + r.h) * k)), int(r.x * k):int(np.ceil((r.x + r.w) * k))]
        out[s] = level * np.clip(a[s] / max(a[s].mean(), 1), .45, 1.5)
    return np.clip(out, 0, 200).round().astype(np.uint8)


def toned(which, rgb):
    """A finished sheet's brick brought to the game's own pinkish red, and its stone to cream."""
    if which not in TONE:
        return rgb
    stone, brick = TONE[which]
    step = lambda x, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((x - lo) / (hi - lo), 0, 1))  # noqa: E731
    a = np.asarray(rgb)[..., :3].astype(float)
    lum = a @ [.3, .59, .11]
    warm, light = step(a[..., 0] - a[..., 2], 18, 50), step(lum, 95, 140)
    keep = 1 - warm * (1 - (brick + (stone - brick) * light))
    out = lum[..., None] + (a - lum[..., None]) * keep[..., None]
    if which == "barracks_monteleon":
        out *= (1 + .10 * warm)[..., None]
    else:
        out = out * (1 + .12 * warm * light)[..., None] + (warm * (1 - light))[..., None] * np.array([4, -3, 3])
    return np.clip(out, 0, 255).astype(np.uint8)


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
    sheet = toned(a.which, finish(painted * dirt, a.size, contrast=CONTRAST.get(a.which, 1.7)))
    Image.fromarray(sheet).save(name + ".png")
    if a.which in SHEEN:
        Image.fromarray(sheen(a.which, sheet)).save(name + "_sheen.png")
    print(f"{a.which}: {a.size} px, {model.atlas.density * a.size / model.atlas.size:.1f} px per metre")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
