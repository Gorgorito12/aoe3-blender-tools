# SPDX-License-Identifier: GPL-3.0-or-later
"""Wear for the Plasencia gun's textures: metal that shines less, with a little rust, grime and
damage, so that it does not look new.

    venv/bin/python -I tools/plasencia_wear.py --src <folder of the unit's textures> --out <folder>
        [--shine 0.5] [--rust 1.0] [--grime 1.0] [--damage 1.0]

--shine multiplies the metal's specular (1 keeps it); the other three are amounts (0: none).
Judge the shine in the game, not in a render: at 0.55 the barrel still looked like chrome there; 0.25 is
the pack's.
Reads and writes plas500xx_cannon.ddt and p500_steel.ddt with their bump maps (`_b`), in the format
of the originals. What is metal is read from the bump map: its red channel is the specular, high on
steel and iron and low on wood. The player-colour stripe (the alpha) is never touched. Run it on the
clean textures, not on its own result: the wear would add up.
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "aoe3_blender_tools"))
from aoe3game import ddt  # noqa: E402

NAMES = ("plas500xx_cannon", "p500_steel")
RUST = np.array([[66.0, 45.0, 34.0], [108.0, 74.0, 52.0]])     # deep and dry rust
GRIME = np.array([48.0, 41.0, 33.0])


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def noise(rng, size, cells):
    """Smooth noise 0..1 that repeats at the edges, `cells` bumps to a side."""
    g = rng.random((cells, cells))
    x = np.arange(size) * cells / size
    i = x.astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    j = (i + 1) % cells
    top = g[i][:, i] * (1 - f) + g[i][:, j] * f
    low = g[j][:, i] * (1 - f) + g[j][:, j] * f
    return top * (1 - f[:, None]) + low * f[:, None]


def fractal(rng, size, cells):
    """Four octaves of `noise`, spread to 0..1."""
    total = sum(noise(rng, size, min(size, cells * 2 ** k)) * 0.5 ** k for k in range(4))
    lo, hi = np.percentile(total, (1, 99))
    return np.clip((total - lo) / (hi - lo), 0, 1)


def blur(a, r):
    """A box blur of radius r, twice."""
    for _ in range(2):
        for axis in (0, 1):
            p = np.concatenate([np.take(a, range(-r, 0), axis), a, np.take(a, range(r), axis)], axis)
            c = np.cumsum(np.insert(p, 0, 0, axis), axis)
            n = a.shape[axis]
            a = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), axis) - np.take(c, range(n), axis)) / (2 * r + 1)
    return a


def worn(colour, bump, shine=0.5, rust=1.0, grime=1.0, damage=1.0, seed=7):
    """(colour, bump) with the wear, both H x W x 4 uint8 of the same size (or bump of another:
    it is read and written at its own)."""
    rng = np.random.default_rng(seed)
    size = colour.shape[0]
    rgb = colour[..., :3].astype(float)
    spec = bump[..., 0].astype(float)
    k = size / 512.0
    metal = smooth(spec, 45.0, 85.0) if spec.max() > 45 else np.ones_like(spec)
    light = rgb.mean(axis=2)
    r = max(1, round(5 * k))
    sunk = smooth(blur(light, r) - light, 3.0, 16.0)           # joints, the foot of rivets and bands
    big, fine, dirt = fractal(rng, size, 9), fractal(rng, size, 48), fractal(rng, size, 5)

    patch = smooth(0.42 * big + 0.58 * fine + 0.25 * sunk, 0.50, 0.92)
    red = np.clip(patch, 0, 1) * metal * 0.70 * rust
    # A thin stain on the wood round the iron.
    near = smooth(blur(metal, max(1, round(3 * k))), 0.04, 0.5) * (1 - metal)
    red = np.clip(np.maximum(red, near * (0.25 + 0.5 * fine) * 0.45 * rust), 0, 0.9)
    soil = np.clip((0.40 * smooth(dirt, 0.35, 0.9) + 0.45 * sunk) * (0.55 + 0.45 * fine), 0, 1) * 0.6 * grime

    tone = RUST[0] + (RUST[1] - RUST[0]) * fine[..., None]
    out = rgb * (1 - soil[..., None]) + GRIME * soil[..., None]
    out = out * (1 - red[..., None]) + tone * red[..., None]

    # Dents and scratches, on the metal: a dark mark with a light lip.
    mark, lip = np.zeros((size, size)), np.zeros((size, size))
    yy, xx = np.mgrid[0:size, 0:size]
    spots = np.argwhere(metal > 0.95)
    for _ in range(round(46 * damage)):
        y, x = spots[rng.integers(len(spots))]
        a, long, thick = rng.uniform(0, np.pi), rng.uniform(1.6, 9.0) * k, rng.uniform(0.7, 1.5) * k
        u = (xx - x) * np.cos(a) + (yy - y) * np.sin(a)
        v = -(xx - x) * np.sin(a) + (yy - y) * np.cos(a)
        mark = np.maximum(mark, np.exp(-(u / long) ** 4 - (v / thick) ** 2))
        lip = np.maximum(lip, np.exp(-(u / long) ** 4 - ((v + 1.7 * thick) / thick) ** 2))
    mark, lip = mark * metal, lip * metal
    out = out * (1 - 0.38 * mark[..., None]) + 26.0 * lip[..., None]

    new = colour.copy()
    paint = colour[..., 3] > 250                               # the player-colour stripe stays
    new[..., :3] = np.where(paint[..., None], np.clip(out + 0.5, 0, 255), rgb).astype(np.uint8)
    relief = bump.copy()
    s = spec * (1 - metal * (1 - shine)) * (1 - 0.8 * red / 0.9) * (1 - 0.45 * soil) * (1 - 0.5 * mark)
    s += 22.0 * lip * shine
    relief[..., 0] = np.clip(np.where(paint, s, spec) + 0.5, 0, 255).astype(np.uint8)
    return new, relief


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--src", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--shine", type=float, default=0.5)
    p.add_argument("--rust", type=float, default=1.0)
    p.add_argument("--grime", type=float, default=1.0)
    p.add_argument("--damage", type=float, default=1.0)
    a = p.parse_args(argv)
    if os.path.abspath(a.src) == os.path.abspath(a.out):
        p.error("--out must be another folder: the clean textures are the source")
    os.makedirs(a.out, exist_ok=True)
    for i, name in enumerate(NAMES):
        raw = [open(os.path.join(a.src, name + end), "rb").read() for end in (".ddt", "_b.ddt")]
        done = worn(*[np.asarray(ddt.decode(b)) for b in raw], a.shine, a.rust, a.grime, a.damage, seed=7 + i)
        for end, old, new in zip((".ddt", "_b.ddt"), raw, done):
            with open(os.path.join(a.out, name + end), "wb") as f:
                f.write(ddt.write_like(old, new)[0])
        print(f"{name}: specular {np.asarray(ddt.decode(raw[1]))[..., 0].mean():.0f} -> {done[1][..., 0].mean():.0f}")


if __name__ == "__main__":
    main()
