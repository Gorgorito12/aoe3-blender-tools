# SPDX-License-Identifier: GPL-3.0-or-later
"""Paints the ground of a home city's new squares, in the original game's way: a paving that repeats in both
directions, and a sheet of strips that repeats along its length (the pavement's slabs, its kerb, the
dirt at its foot, a flush band of granite). The drawing first; with --lora, the paint over it.

    venv\\Scripts\\python tools\\make_hc_ground.py <paving|strips> --out <folder> [--lora <file>] [--strength 0.5] [--tag _a]

Writes <name>.png, `paving` 512 x 512 for PAVING metres a side, `strips` 512 x 256 for PAVING x PAVING / 2 metres.
STRIPS gives each strip's place in metres from the top."""
import argparse
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
from core import airepaint, comfy  # noqa: E402

PAVING = 19.2                    # metres a tile: 26.7 px a metre at 512, as the original cobbles
STRIPS = {"slabs": (0.1, 3.0), "kerb": (3.15, 3.6), "face": (3.6, 3.9), "dirt": (4.1, 6.5), "band": (6.7, 7.6), "setts": (7.8, 9.5)}
STONE, SETT, EARTHY = np.array((158, 149, 128), np.float32), np.array((116, 107, 92), np.float32), np.array((58, 47, 36), np.float32)
SHEETS = {"paving": "a paved town square seen from above for a strategy game, old weathered grey granite slabs in a grid with small brown grey cobblestones between them, dirt and moss in the joints, grey and brown colours",
          "strips": "a stone pavement seen from above for a strategy game, old weathered grey granite slabs and kerb stones, dirt and moss in the joints, grey and brown colours"}


def noise(rng, h, w, px):
    """Smooth noise, deviation 1, blobs of about `px`, that repeats over the edges."""
    f = np.fft.rfft2(rng.normal(0, 1, (h, w)))
    ky, kx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None, :]
    a = np.fft.irfft2(f * np.exp(-2 * (np.pi * px / 2.2) ** 2 * (kx ** 2 + ky ** 2)), (h, w))
    return (a / a.std()).astype(np.float32)


def stones(rng, y, x, height, length, tint, wide, d, cells_y, cells_x, half=True):
    """(factor, joint) of courses of stones: each its own tone; `wide` the joint in metres."""
    j = np.floor(y / height).astype(int)
    q = x / length + (0.5 * (j % 2) if half else 0.0)
    i = np.floor(q).astype(int)
    tone = rng.normal(0, 1, (cells_y, cells_x, 3)).clip(-2, 2)
    t = tone[j % cells_y, i % cells_x]
    f = 1 + tint * t[..., :1] + tint * 0.25 * t[..., 1:2] * np.array([1.0, 0.1, -1.0])
    a, b = (y / height) % 1.0 * height, (q % 1.0) * length
    edge = np.minimum(np.minimum(a, height - a), np.minimum(b, length - b))
    return f.astype(np.float32), (edge < wide / 2), np.clip(edge / 0.09, 0, 1).astype(np.float32)


def paving(rng, n):
    """Slabs of granite in a grid of 4.8 m, small stones between them. Returns the drawing and its dirt."""
    m = PAVING / n
    y, x = (np.arange(n, dtype=np.float32)[:, None] + 0.5) * m * np.ones((1, n), np.float32), (np.arange(n, dtype=np.float32)[None, :] + 0.5) * m * np.ones((n, 1), np.float32)
    C, w = 4.8, 0.86
    u, v = (x + w / 2) % C, (y + w / 2) % C
    band = (u < w) | (v < w)
    small, gap, dome = stones(rng, y, x, 0.32, 0.40, 0.13, 0.05, 1, 60, 48)
    a = SETT * small
    ink = np.where(gap, 0.60, 0.88 + 0.2 * dome)
    # the slabs: along each band, and one square at each crossing
    for lay, along in (((v < w), x), ((u < w) & (v >= w), y)):
        k = (along + w / 2) % C
        i = np.floor((k - w) / ((C - w) / 3)).astype(int) + 1
        cell = np.floor((along + w / 2) / C).astype(int) % 4
        other = np.floor(((y if along is x else x) + w / 2) / C).astype(int) % 4
        tone = rng.normal(0, 1, (4, 4, 6, 2)).clip(-2, 2)[cell, other, np.clip(i, 0, 5)]
        s = STONE * (1 + 0.075 * tone[..., :1] + 0.03 * tone[..., 1:] * np.array([1.0, 0.1, -1.0]))
        a = np.where(lay[..., None], s, a)
        r = (k - w) % ((C - w) / 3)
        cut = ((np.minimum(r, (C - w) / 3 - r) < 0.025) & (k > w - 0.03)) | (abs(k - w) < 0.025)
        ink = np.where(lay, np.where(cut, 0.55, 1.0), ink)
    side = np.minimum(np.minimum(abs(u - w), np.minimum(u, C - u)), 9) * 0 + np.where(band, 9, np.minimum(np.minimum(u - w, C - u), np.minimum(v - w, C - v)))
    ink = np.where((side > 0) & (side < 0.05), 0.5, ink)
    ink = ink * np.where((side >= 0.05) & (side < 0.55), 0.80 + 0.36 * (side - 0.05), 1.0)      # dirt gathers beside the slabs
    return a.astype(np.float32), wear(rng, ink, n, n, m)


def wear(rng, ink, h, w, m):
    """Soot, earth and moss over it, in clouds that repeat."""
    px = 1 / m
    n = 0.6 * noise(rng, h, w, 3.2 * px) + 0.5 * noise(rng, h, w, 1.1 * px) + 0.3 * noise(rng, h, w, 0.35 * px)
    f = ink[..., None] * (1 + 0.11 * n[..., None]) * np.array([1.0, 1.0, 1.0], np.float32)
    moss = np.clip(0.7 * noise(rng, h, w, 1.3 * px) + 0.7 * noise(rng, h, w, 0.18 * px) - 1.05, 0, 0.8)[..., None]
    soot = np.clip(0.7 * noise(rng, h, w, 2.0 * px) + 0.6 * noise(rng, h, w, 0.3 * px) - 0.8, 0, 0.7)[..., None]
    f = f * (1 - moss * (1 - np.array([0.74, 0.76, 0.56]))) * (1 - soot * (1 - np.array([0.66, 0.61, 0.55])))
    return (f * (1 + 0.035 * rng.normal(0, 1, (h, w, 1)))).astype(np.float32)


def strips(rng, n):
    h, w, m = n // 2, n, PAVING / n
    y, x = (np.arange(h, dtype=np.float32)[:, None] + 0.5) * m * np.ones((1, w), np.float32), (np.arange(w, dtype=np.float32)[None, :] + 0.5) * m * np.ones((h, 1), np.float32)
    a, ink, alpha = np.ones((h, w, 3), np.float32) * EARTHY, np.ones((h, w), np.float32), np.ones((h, w), np.float32)
    for name, (lo, hi) in STRIPS.items():
        q = (y >= lo - 0.08) & (y < hi + 0.08)
        t = np.clip(y - lo, 0, hi - lo - 1e-3)
        if name in ("slabs", "band", "kerb", "face"):
            rows, length = {"slabs": (3, 1.6), "band": (1, 1.2), "kerb": (1, 1.92), "face": (1, 1.92)}[name]
            f, gap, _dome = stones(rng, t, x, (hi - lo) / rows, length, 0.08, 0.05, 1, 4, round(PAVING / length), rows > 1)
            s = STONE * {"slabs": 0.92, "band": 1.0, "kerb": 1.12, "face": 0.62}[name] * f
            j = np.where(gap & ((name == "slabs") | (np.minimum(t, hi - lo - t) > 0.04)), 0.56, 1.0)
            if name == "kerb":
                j = j * np.where(t < 0.06, 0.6, np.where(t > hi - lo - 0.10, 1.12, 1.0))
            if name == "slabs":
                j = j * np.where(t < 0.4, 0.72 + 0.7 * t, 1.0)          # the shade at the wall's foot
            a, ink = np.where(q[..., None], s, a), np.where(q, j, ink)
        elif name == "setts":
            f, gap, dome = stones(rng, t, x, 0.34, 0.40, 0.12, 0.05, 1, 6, 48)
            a, ink = np.where(q[..., None], SETT * f, a), np.where(q, np.where(gap, 0.6, 0.88 + 0.2 * dome), ink)
        else:
            z = t / (hi - lo)
            edge = np.clip(1.0 - z * 1.15 + 0.16 * noise(rng, h, w, 1.0 / m) + 0.10 * noise(rng, h, w, 0.3 / m), 0, 1) * np.clip((1 - z) * 5, 0, 1)
            alpha = np.where(q, np.clip(edge, 0, 1) ** 1.3 * 0.86, alpha)
    return a.astype(np.float32), wear(rng, ink, h, w, m), alpha


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("which", choices=("paving", "strips"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--lora")
    ap.add_argument("--lora-strength", type=float, default=0.8)
    ap.add_argument("--url", default="http://127.0.0.1:8189")
    ap.add_argument("--strength", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tag", default="")
    a = ap.parse_args(argv)
    n = 1024
    got = (paving if a.which == "paving" else strips)(np.random.default_rng(a.seed), n)
    clean, dirt = got[0], got[1]
    if a.lora:
        client = comfy.Client(a.url)
        client.check()

        def paint(src, k):
            stored = client.upload(airepaint.encode_png(np.clip(src, 0, 255).astype(np.uint8)), f"aoe3bt_ground{k}.png")
            wf = comfy.repaint_workflow(stored, prompt=f"aoe3bt, texture of {SHEETS[a.which]}, flat even lighting", negative="grass, plants, objects, people, walls, windows, " + airepaint.NEGATIVE,
                                        denoise=a.strength, seed=a.seed, lora=a.lora, lora_strength=a.lora_strength)
            return airepaint.resize(airepaint.read_png(client.run(wf))[:, :, :3], *src.shape[:2]).astype(np.float32)
        # painted twice, the second time from its middle: where one has its edge the other has none
        src = np.clip(clean * np.clip(dirt, 0.4, 1.3) ** 0.5, 0, 255)
        h, w = src.shape[:2]
        by = (h // 2 if a.which == "paving" else 0, w // 2)
        one, two = paint(src, 0), np.roll(paint(np.roll(src, by, (0, 1)), 1), (-by[0], -by[1]), (0, 1))
        far = lambda k: np.minimum(np.arange(k), k - 1 - np.arange(k)) / k  # noqa: E731
        mask = np.clip((far(w)[None, :] - 0.06) / 0.12, 0, 1) * (np.clip((far(h)[:, None] - 0.06) / 0.12, 0, 1) if by[0] else 1.0)
        new = one * mask[..., None] + two * (1 - mask[..., None])
        soft = lambda p: np.asarray(Image.fromarray(np.clip(np.tile(p, (3, 3, 1)), 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14)), np.float32)[h:2 * h, w:2 * w]  # noqa: E731
        clean = new + (soft(clean) - soft(new)) * 0.8
    out = np.clip(clean * dirt, 0, 255).astype(np.uint8)
    h, w = out.shape[:2]
    out = np.asarray(Image.fromarray(np.tile(out, (3, 3, 1))).resize((w * 3 // 2, h * 3 // 2), Image.BOX).filter(ImageFilter.UnsharpMask(1.0, 60, 0)))[h // 2:h, w // 2:w]
    if len(got) > 2:
        al = np.asarray(Image.fromarray((got[2] * 255).astype(np.uint8)).resize((w // 2, h // 2), Image.BOX))
        out = np.dstack([out, al])
    p = os.path.join(a.out, a.which + a.tag + ".png")
    Image.fromarray(out).save(p)
    print(p, out.shape)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
