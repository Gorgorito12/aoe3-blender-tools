# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws command button icons (the buttons of the unit command panel): uncompressed BGRA, one level.

    venv\\Scripts\\python -I tools/make_command_icon.py --glyph autoscout --button <command_repair.ddt> --all <folder>
        [--png <sheet.png>] [--check]
    venv\\Scripts\\python -I tools/make_command_icon.py --glyph fattened --out <file.ddt>

Glyphs (the file names `--all` gives the states):
- `autoscout` (`uhc_autoscout_start.ddt`, `uhc_autoscout_stop.ddt`): a unit that explores on its own: a brass compass
  seen from above that stands out over the border, 64x32 as the game's own command row, so that it is as sharp. The "off" button has
  the panel tinted red and a red "no" sign, as the game's own "stop repairing" button. The border and the panel are
  those of the game's buttons: they are read from `--button`, the game's `art\\ui\\command\\command_repair.ddt`
  (64x32; `tools/bar.py` extracts it from the Art archives), whose hammer is painted over with the panel beside it.
- `fattened` (`uhc_select_fattened.ddt`, 64x64, one state): select the livestock that has reached its maximum
  food: a fat sheep over a food bar filled to the end. Its default frame is `wood` (a dark tile with a gold edge and
  corners, as the resource panel's rows), for a button beside that panel; `--frame blue` gives it a mottled blue one
  with a light inner edge.

The pictures are computed (no pixel of them comes from a game): shapes are sampled 4x4 per texel (8x8 for the compass) and averaged, the blue
frame's mottling comes from a fixed pseudo-random sequence, so the output is the same on every run. `--check` exits
with code 1 if a file on disk differs from what would be written. Test: `tests/test_command_icons.py`.
"""
import argparse
import math
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aoe3_blender_tools"))
from aoe3game import ddt  # noqa: E402

SIZE = 64
SS = 4
FRAME = 5  # texels of frame on each side (outer blue 0..2, mid 2, light 3, black 4)

NAVY = np.array([0, 12, 57], float)
NAVY_LIGHT = np.array([30, 60, 130], float)
MID = np.array([94, 113, 156], float)
LIGHT = np.array([189, 215, 255], float)
BLACK = np.array([8, 8, 8], float)

BRASS = np.array([206, 156, 58], float)
BRASS_LIGHT = np.array([255, 226, 140], float)
BRASS_DARK = np.array([84, 54, 14], float)
DIAL = np.array([240, 226, 194], float)
DIAL_DARK = np.array([188, 164, 122], float)
INK = np.array([92, 68, 42], float)
INK_LIGHT = np.array([150, 118, 78], float)
OUTLINE = np.array([20, 14, 8], float)
RED = np.array([226, 20, 16], float)
RED_DARK = np.array([150, 10, 10], float)
STEEL = np.array([250, 250, 244], float)
STEEL_DARK = np.array([150, 152, 158], float)

WOOL = np.array([238, 232, 216], float)
WOOL_SHADE = np.array([176, 164, 140], float)
HEAD = np.array([46, 40, 36], float)
HEAD_LIGHT = np.array([92, 82, 72], float)
MEAT = np.array([196, 34, 30], float)
MEAT_LIGHT = np.array([240, 110, 90], float)
BAR_EMPTY = np.array([40, 14, 12], float)
SLATE_TOP = np.array([58, 48, 44], float)
SLATE_BOTTOM = np.array([26, 22, 22], float)
GOLD = np.array([170, 132, 62], float)
GOLD_DARK = np.array([96, 70, 30], float)

FILES = {("autoscout", "on"): "uhc_autoscout_start.ddt", ("autoscout", "off"): "uhc_autoscout_stop.ddt",
         ("fattened", "on"): "uhc_select_fattened.ddt"}
# The drawn frame a square glyph gets by default: "blue" or "wood" (a dark tile with a gold edge, as the resource
# panel's rows and corners). `autoscout` has none: its border is the game's own (`blank_button`).
FRAMES = {"fattened": "wood"}


def samples():
    """Sample coordinates (u, v) in texels, SS x SS per texel: arrays of shape (SIZE*SS, SIZE*SS)."""
    c = (np.arange(SIZE * SS) + 0.5) / SS
    return np.meshgrid(c, c)  # u = x, v = y (top row first)


def seg_dist(u, v, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = np.clip(((u - ax) * dx + (v - ay) * dy) / (dx * dx + dy * dy), 0.0, 1.0)
    return np.hypot(u - (ax + t * dx), v - (ay + t * dy))


def noise(seed, n):
    """A fixed pseudo-random sequence in [0, 1) (a linear congruential generator)."""
    out = np.empty(n)
    x = seed
    for i in range(n):
        x = (x * 1103515245 + 12345) & 0x7FFFFFFF
        out[i] = x / 0x80000000
    return out


class Canvas:
    def __init__(self):
        self.rgb = np.zeros((SIZE * SS, SIZE * SS, 3), float)

    def paint(self, mask, colour):
        self.rgb[mask] = colour

    def texels(self):
        return self.rgb.reshape(SIZE, SS, SIZE, SS, 3).mean(axis=(1, 3))


def blank_button(data):
    """The game's empty command button (32, 64, 3), from its repair button (.ddt bytes, 64x32): the panel's shading
    does not change along a row, so the columns under the hammer take the clean ones to its right."""
    img = np.asarray(ddt.decode(data))[..., :3].astype(float)
    if img.shape != (32, 64, 3):
        raise ValueError(f"--button: a 64x32 command button is needed, not {img.shape[1]}x{img.shape[0]}")
    img[3:29, 10:50] = img[3:29, 51:52]
    return img


def picture_compass(rgb, u, v):
    """A brass compass seen from straight above, over the middle of the button and part of its border. It is drawn for
    a disc 29 texels wide: few and bold shapes, or they blur into each other."""
    x, y = u - 32.0, v - 16.0
    r = np.hypot(x, y)

    def mix(a, b, t):
        t = np.clip(t, 0.0, 1.0)[..., None]
        return a * (1 - t) + b * t

    def paint(mask, colour):
        rgb[mask] = colour[mask] if np.ndim(colour) > 1 else colour

    rgb *= (0.4 + 0.6 * np.clip((np.hypot(x - 1, y - 1) - 13.5) / 3.0, 0.0, 1.0))[..., None]  # its shadow
    paint(r < 14.6, OUTLINE)
    light = -(x + y) / np.maximum(r, 1e-6) / math.sqrt(2)  # lit from the top left
    paint(r < 13.8, np.where(light[..., None] > 0, mix(BRASS, BRASS_LIGHT, light), mix(BRASS, BRASS_DARK, -light * 0.7)))
    paint(r < 11.2, OUTLINE)
    paint(r < 10.4, mix(DIAL, DIAL_DARK, (x + y + 6) / 24))

    def kite(turn, length, width):
        """Inside a point from the centre towards `turn` (0 up, clockwise), and which half of it."""
        along = x * math.sin(turn) - y * math.cos(turn)
        across = x * math.cos(turn) + y * math.sin(turn)
        return (along > 0) & (np.abs(across) < width * (1 - along / length)), across < 0

    # a mark at each of the eight winds, and the four points of the rose
    angle = np.arctan2(x, -y)
    off = np.abs(np.mod(angle + math.pi / 8, math.pi / 4) - math.pi / 8) * r
    paint((r > 8.0) & (r < 10.4) & (off < 0.5), INK)
    for i in range(4):
        paint(kite(i * math.pi / 2, 7.5, 1.9)[0], INK_LIGHT)
    # the needle: red to the north, steel to the south
    north = math.radians(38)
    paint(kite(north, 12.0, 3.9)[0] | kite(north + math.pi, 12.0, 3.9)[0], OUTLINE)
    for turn, bright, dark in ((north, RED, RED_DARK), (north + math.pi, STEEL_DARK, STEEL)):
        inside, left = kite(turn, 9.8, 2.8)
        paint(inside, dark)
        paint(inside & left, bright)
    paint(r < 2.0, OUTLINE)
    paint(r < 1.3, BRASS_LIGHT)


def no_sign(rgb, u, v):
    """The red ring with a bar across, as on the game's own "stop" buttons."""
    d = np.hypot(u - 32, v - 16)
    along = np.abs((u - 32) - (v - 16)) / math.sqrt(2)
    rgb[(np.abs(d - 12.6) < 2.3) | ((along < 2.2) & (d < 13))] = OUTLINE
    rgb[(np.abs(d - 12.6) < 1.6) | ((along < 1.5) & (d < 13))] = RED


def draw_autoscout(state, button):
    rgb = blank_button(button)
    if state == "off":
        panel = rgb[4:28, 5:59]
        grey = panel.mean(axis=2, keepdims=True)
        rgb[4:28, 5:59] = grey * np.array([1.5, 0.45, 0.45]) + np.array([30, 0, 0]) * np.clip(grey / 24, 0, 1)
    h, w = rgb.shape[:2]
    ss = 8
    rgb = np.repeat(np.repeat(rgb, ss, axis=0), ss, axis=1)
    u, v = np.meshgrid((np.arange(w * ss) + 0.5) / ss, (np.arange(h * ss) + 0.5) / ss)
    picture_compass(rgb, u, v)
    if state == "off":
        no_sign(rgb, u, v)
    return rgb.reshape(h, ss, w, ss, 3).mean(axis=(1, 3))


def picture_fattened(c, u, v):
    """A fat sheep, seen from the side and facing left, over a food bar filled to the end: livestock that has
    reached its maximum food."""
    inside = (u >= FRAME) & (u < SIZE - FRAME) & (v >= FRAME) & (v < SIZE - FRAME)
    t = np.clip((v - FRAME) / (SIZE - 2 * FRAME), 0.0, 1.0)[..., None]
    c.rgb[inside] = (SLATE_TOP * (1 - t) + SLATE_BOTTOM * t)[inside]
    # legs (behind the wool): four short dark posts
    legs = np.zeros_like(u, bool)
    for x0 in (23.0, 29.0, 39.0, 45.0):
        legs |= (np.abs(u - x0) < 1.4) & (v > 36) & (v < 47.5)
    c.paint(inside & (np.abs(u[..., None] - np.array([23.0, 29.0, 39.0, 45.0])).min(axis=-1) < 2.5) & (v > 35)
            & (v < 48.6), OUTLINE)
    c.paint(inside & legs, HEAD)
    # the wool: a round cloud of overlapping puffs, lighter at the top
    puffs = [(34, 30, 12.5), (24, 30, 8.5), (44, 30, 8.5), (29, 22, 8.0), (40, 22, 8.0), (28, 37, 7.5),
             (40, 37, 7.5), (34, 38, 7.5), (49, 26, 5.5)]
    wool = np.zeros_like(u, bool)
    for px, py, r in puffs:
        wool |= np.hypot(u - px, v - py) < r
    ring = np.zeros_like(u, bool)
    for px, py, r in puffs:
        ring |= np.hypot(u - px, v - py) < r + 1.2
    c.paint(inside & ring & ~wool, OUTLINE)
    shade = np.clip((v - 18) / 24.0, 0.0, 1.0)[..., None]
    c.rgb[inside & wool] = (WOOL * (1 - shade) + WOOL_SHADE * shade)[inside & wool]
    shine = wool & (np.hypot((u - 31) / 1.4, v - 21) < 5.0)
    c.rgb[shine] = np.minimum(c.rgb[shine] + 14, 255)
    # the head: a dark oval to the left, with an ear and an eye
    hx, hy = 15.5, 27.0
    head = np.hypot((u - hx) / 5.6, (v - hy) / 6.6) < 1.0
    ear = np.hypot((u - 20.5) / 3.6, (v - 21.5) / 1.8) < 1.0
    snout = np.hypot((u - 12.0) / 3.4, (v - 31.5) / 3.0) < 1.0
    shape = head | ear | snout
    grown = (np.hypot((u - hx) / 6.8, (v - hy) / 7.8) < 1.0) | (np.hypot((u - 20.5) / 4.8, (v - 21.5) / 3.0) < 1.0) \
        | (np.hypot((u - 12.0) / 4.6, (v - 31.5) / 4.2) < 1.0)
    c.paint(inside & grown & ~shape & ~wool, OUTLINE)
    c.paint(inside & shape, HEAD)
    c.paint(inside & head & (np.hypot(u - 16.5, v - 24.0) < 2.2), HEAD_LIGHT)
    c.paint(inside & (np.hypot(u - 14.0, v - 25.5) < 1.1), np.array([235, 225, 200], float))
    # the food bar: filled to the end
    bar = inside & (u > 11) & (u < 53) & (v > 51) & (v < 56.5)
    c.paint(inside & (u > 9.8) & (u < 54.2) & (v > 49.8) & (v < 57.7), OUTLINE)
    c.paint(bar, MEAT)
    c.paint(bar & (v < 52.8), MEAT_LIGHT)


def frame_wood(c, u, v):
    x, y = np.floor(u).astype(int), np.floor(v).astype(int)
    ring = np.minimum(np.minimum(x, y), np.minimum(SIZE - 1 - x, SIZE - 1 - y))
    c.paint(ring == 0, BLACK)
    t = np.clip(v / SIZE, 0.0, 1.0)[..., None]
    gold = (ring >= 1) & (ring <= 2)
    c.rgb[gold] = (GOLD * (1 - t) + GOLD_DARK * t)[gold]
    c.paint(ring == 3, BLACK)
    c.paint(ring == 4, np.array([70, 58, 52], float))
    # gold corner brackets, as the resource panel's corners
    corner = ((x < 12) | (x > SIZE - 13)) & ((y < 12) | (y > SIZE - 13)) & (ring <= 4)
    c.paint(corner & (ring >= 1) & (ring <= 3), np.minimum(GOLD + 50, 255))


def frame(c, u, v):
    x, y = np.floor(u).astype(int), np.floor(v).astype(int)
    ring = np.minimum(np.minimum(x, y), np.minimum(SIZE - 1 - x, SIZE - 1 - y))
    mottle = noise(64064, SIZE * SIZE).reshape(SIZE, SIZE)
    m = mottle[np.clip(y, 0, SIZE - 1), np.clip(x, 0, SIZE - 1)][..., None]
    outer = ring <= 1
    c.rgb[outer] = (NAVY * (1 - m) + NAVY_LIGHT * m)[outer]
    c.paint(ring == 2, MID)
    c.paint(ring == 3, LIGHT)
    c.paint(ring == 4, BLACK)


def draw(glyph, state, frame_style=None, button=None):
    if (glyph, state) not in FILES:
        raise ValueError((glyph, state))
    if glyph == "autoscout":
        if button is None:
            raise ValueError("autoscout needs the game's repair button")
        img = draw_autoscout(state, button)
    else:
        u, v = samples()
        c = Canvas()
        picture_fattened(c, u, v)
        (frame_wood if (frame_style or FRAMES[glyph]) == "wood" else frame)(c, u, v)
        img = c.texels()
    return np.clip(np.rint(img), 0, 255).astype(np.uint8)


def encode(glyph, state, frame_style=None, button=None):
    return ddt.write_bgra(draw(glyph, state, frame_style, button), alpha=0, usage=0, mips=False)


def preview(images):
    big = [np.repeat(np.repeat(i, 4, axis=0), 4, axis=1) for i in images]
    gap = np.full((big[0].shape[0], 8, 3), 60, np.uint8)
    row = [big[0]]
    for b in big[1:]:
        row += [gap, b]
    return np.concatenate(row, axis=1)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--glyph", default="autoscout", choices=sorted({g for g, _ in FILES}))
    ap.add_argument("--state", choices=("on", "off"), default="on")
    ap.add_argument("--frame", choices=("blue", "wood"), help="fattened: the frame (default: wood)")
    ap.add_argument("--button", metavar="DDT", help="autoscout: the game's command_repair.ddt, for the border and panel")
    ap.add_argument("--out")
    ap.add_argument("--all", metavar="FOLDER", help="write every state of the glyph into this folder")
    ap.add_argument("--png", help="also write a 4x enlarged preview of what is written")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.glyph == "autoscout" and not a.button:
        ap.error("--glyph autoscout needs --button, the game's command_repair.ddt")
    button = pathlib.Path(a.button).read_bytes() if a.button else None
    if a.all:
        jobs = [(s, pathlib.Path(a.all) / FILES[(a.glyph, s)]) for s in ("on", "off") if (a.glyph, s) in FILES]
    elif a.out:
        jobs = [(a.state, pathlib.Path(a.out))]
    else:
        ap.error("give --out or --all")
    status = 0
    images = []
    for state, out in jobs:
        data = encode(a.glyph, state, a.frame, button)
        images.append(draw(a.glyph, state, a.frame, button))
        if a.check:
            same = out.exists() and out.read_bytes() == data
            print(f"{out}: {'same' if same else 'differs'}")
            status |= 0 if same else 1
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        print(f"{out}: {len(data)} bytes, {ddt.read_header(data).describe()}")
    if a.png and not a.check:
        from core.pngio import encode_png
        pathlib.Path(a.png).write_bytes(encode_png(preview(images)))
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
