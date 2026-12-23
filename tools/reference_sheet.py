# SPDX-License-Identifier: GPL-3.0-or-later
"""A model beside its reference pictures, seen from straight ahead, from the side and from behind, at the
same height, with the differences in numbers: the "compare with the reference at every stop" of
docs/animation-rules.md, for a model's proportions.

    venv\\Scripts\\python -I tools\\reference_sheet.py --model <model.gr2|.obj|.glb> --out <sheet.png>
        [--front <picture>] [--side <picture>] [--back <picture>] [--side-from right|left]
        [--texture <.ddt|.png>] [--anim <clip.gr2> [--time <s>]] [--tolerance 30]

For each picture, a row: the reference, the model, and the two outlines laid on each other (blue: only
the reference, orange: only the model, grey: both). Printed: how much wider or narrower the model is for
its height, the heights where the two differ most, and the share of the outlines they have in common.

A picture is a drawing or a photograph (PNG, JPEG) of the whole object and nothing else, taken level, from
far enough away that near parts do not look bigger. It needs a transparent or a plain background: a
photograph in front of a busy one must be cut out first (it is refused, not guessed).
--side-from: the side the picture was taken from, the model's own right (default) or left.
--anim, --time: a .gr2 model held as it stands in a clip, when the reference is not in its rest pose.

A .gr2 must be uncompressed (tools/uncompress_models.py). Exit status: 0 done, 2 something cannot be read.
"""
import argparse
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import retarget_anims as ra  # noqa: E402
from aoe3game import anim_check as ac  # noqa: E402
from aoe3game import ddt, gr2  # noqa: E402
from aoe3game.gr2_skin import deform  # noqa: E402
from core import meshprep  # noqa: E402
from core.objio import MeshError  # noqa: E402

TALL, MARGIN = 360, 30                 # the figure's height in a tile, and the space round it (pixels)
PAPER = 236
CLAY = (150, 120, 90)
ONLY_REFERENCE, ONLY_MODEL, BOTH = (60, 110, 200), (235, 140, 30), (165, 165, 165)
BANDS = 20                             # the heights compared
BUSY = 20.0                            # a border whose colours stray more than this is not a plain background


class Unreadable(ValueError):
    """A file or a picture that cannot be compared, and why."""


def picture(path, tolerance):
    """(RGB, mask) of the object in a picture, cut to its outline."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise Unreadable("reading a picture needs Pillow (pip install pillow)") from None
    with Image.open(path) as im:
        a = np.asarray(ImageOps.exif_transpose(im).convert("RGBA")).astype(np.float64)
    if (a[..., 3] < 250).mean() > 0.01:
        mask = a[..., 3] > 127
    else:
        border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])[:, :3]
        ground = np.median(border, axis=0)
        if np.abs(border - ground).mean() > BUSY:
            raise Unreadable(f"{path}: the background is not plain: cut the object out first (a transparent PNG)")
        mask = np.abs(a[..., :3] - ground).max(axis=2) > tolerance
    few = max(1, int(0.004 * max(mask.shape)))             # specks of dust and noise do not set the outline
    rows, cols = np.flatnonzero(mask.sum(1) > few), np.flatnonzero(mask.sum(0) > few)
    if len(rows) < 8 or len(cols) < 2:
        raise Unreadable(f"{path}: no object found against the background (--tolerance)")
    cut = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
    if rows[0] == 0 or rows[-1] == len(mask) - 1:
        print(f"note: {os.path.basename(path)}: the object touches the picture's top or bottom: is all of it there?")
    return a[cut][..., :3], mask[cut]


def sized(img, height):
    """`img` (any number of channels, floats) at `height` rows, its shape kept: area averages."""
    img = np.asarray(img, np.float64)
    flat = img[..., None] if img.ndim == 2 else img
    width = max(1, int(round(img.shape[1] * height / img.shape[0])))
    k = max(-(-height // img.shape[0]), -(-width // img.shape[1]))
    if k > 1:                                              # a small picture: its pixels repeated first
        flat = flat.repeat(k, axis=0).repeat(k, axis=1)
    out = ddt.area_resize(flat, height, width)
    return out[..., 0] if img.ndim == 2 else out


def model_items(path, texture=None, anim=None, time=0.0):
    """[(points, triangles, uvs, texture, colour)] for retarget_anims.draw: x the model's right, y up, z ahead."""
    low = path.lower()
    if low.endswith(".gr2"):
        model = ac.Model.load(path)
        if not model.meshes:
            raise Unreadable(f"{path}: no mesh this reader knows")
        axes, scale = model.basis.to(ac.METRES)
        frames = None
        if anim:
            if model.skeleton is None:
                raise Unreadable(f"{path}: --anim needs a model with a skeleton")
            clip = ac.Clip.load(anim)
            frames = dict(zip(model.names, ac.pose(model, clip, min(max(time, 0.0), clip.duration))))
        out = []
        for m in model.meshes:
            p = np.asarray(m["file_positions"], np.float64)
            if frames is not None:
                p = deform(p, m["vertex_bones4"], m["vertex_weights4"], m["skin_names"], model.skeleton, frames)
            out.append((scale * (p @ axes.T), np.asarray(m["triangles"], np.int64), m["uvs"], texture, CLAY))
        return out
    if anim:
        raise Unreadable("--anim goes with a .gr2 model")
    prep = meshprep.prepare(meshprep.load(path))
    p = np.asarray(prep["positions"])
    return [(np.c_[-p[:, 0], p[:, 2], -p[:, 1]], np.asarray(prep["triangles"], np.int64), np.asarray(prep["uvs"]),
             texture, CLAY)]


def seen(items, azimuth):
    """(RGB, mask) of the model seen level from `azimuth`, cut to its outline, TALL pixels high."""
    used = np.concatenate([p[np.unique(t)] for p, t, *_ in items if len(t)])
    lo, hi = used.min(0), used.max(0)
    if hi[1] - lo[1] <= 1e-6:
        raise Unreadable("the model has no height")
    times = 2                                              # drawn larger, then averaged down
    k = TALL * times / (hi[1] - lo[1])
    height = TALL * times + 8
    width = int(np.ceil(max(hi[0] - lo[0], hi[2] - lo[2]) * k)) + 8
    args = dict(width=width, height=height, azimuth=azimuth, elevation=0.0, span=height / k, centre=(lo + hi) / 2)
    rgb = ra.draw(items, **args).astype(np.float64)
    plain = [(p, t, None, None, (0, 0, 0)) for p, t, *_ in items]
    mask = ra.draw(plain, **args)[..., 0] < 128
    rows, cols = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    cut = (slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1))
    return rgb[cut], mask[cut]


def spans(mask):
    """The outline's width at each of BANDS heights, from the top, as a share of its height."""
    edges = np.linspace(0, len(mask), BANDS + 1).astype(int)
    out = []
    for a, b in zip(edges, edges[1:]):
        wide = [c[-1] - c[0] + 1 for c in (np.flatnonzero(r) for r in mask[a:b]) if len(c)]
        out.append(np.mean(wide) / len(mask) if wide else 0.0)
    return np.array(out)


def compare(reference, model):
    """{"width": how much wider the model is for its height (0.1: a tenth), "bands": [(height from the
    ground 0..1, the same there, as a share of the reference's whole width)], "shared": 0..1} of two masks."""
    ratio = (model.shape[1] / model.shape[0]) / (reference.shape[1] / reference.shape[0])
    whole = reference.shape[1] / reference.shape[0]
    diff = (spans(model) - spans(reference)) / whole
    a, b = laid(reference, model)
    return {"width": ratio - 1, "bands": [(1 - (i + 0.5) / BANDS, float(d)) for i, d in enumerate(diff)],
            "shared": float((a & b).sum() / max((a | b).sum(), 1))}


def laid(reference, model):
    """The two masks at TALL pixels high, middle on middle, in one frame."""
    a, b = (sized(m.astype(np.float64), TALL) > 0.5 for m in (reference, model))
    w = max(a.shape[1], b.shape[1])
    out = []
    for m in (a, b):
        left = (w - m.shape[1]) // 2
        out.append(np.pad(m, ((0, 0), (left, w - m.shape[1] - left))))
    return out


def tile(rgb, width):
    """A picture TALL pixels high on paper, `width` pixels wide."""
    out = np.full((TALL + 2 * MARGIN, width, 3), float(PAPER))
    left = (width - rgb.shape[1]) // 2
    out[MARGIN:MARGIN + TALL, left:left + rgb.shape[1]] = rgb
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def on_paper(rgb, mask):
    a = sized(mask.astype(np.float64), TALL)[..., None]
    paint = sized(np.where(mask[..., None], rgb, 0.0), TALL)
    return paint + PAPER * (1 - a)


def said(view, r):
    """The comparison in words."""
    wider = r["width"]
    lines = [f"{view}: the model is {abs(wider):.1%} {'wider' if wider > 0 else 'narrower'} for its height; "
             f"{r['shared']:.0%} of the outlines in common"]
    for at, d in sorted(r["bands"], key=lambda b: -abs(b[1]))[:3]:
        if abs(d) >= 0.05:
            lines.append(f"  at {at:.0%} of the height: {abs(d):.0%} of the width {'too wide' if d > 0 else 'too narrow'}")
    return lines


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", required=True, help="the model: .gr2 (uncompressed), .obj, .glb or .gltf")
    ap.add_argument("--out", required=True, help="the sheet to write (PNG)")
    ap.add_argument("--front", help="the reference picture from the front")
    ap.add_argument("--side", help="the reference picture from the side")
    ap.add_argument("--back", help="the reference picture from behind")
    ap.add_argument("--side-from", choices=("right", "left"), default="right", help="the side --side was taken from")
    ap.add_argument("--texture", help="the model's texture (.ddt or .png)")
    ap.add_argument("--anim", help="hold a .gr2 model as in this clip")
    ap.add_argument("--time", type=float, default=0.0, help="the clip's moment, in seconds")
    ap.add_argument("--tolerance", type=float, default=30.0, help="how far from the background a colour must be (0-255)")
    args = ap.parse_args(argv)
    views = [(v, getattr(args, v), az) for v, az in (
        ("front", 0.0), ("side", 90.0 if args.side_from == "right" else -90.0), ("back", 180.0)) if getattr(args, v)]
    if not views:
        ap.error("give at least one of --front, --side, --back")
    try:
        texture = None
        if args.texture:
            with open(args.texture, "rb") as f:
                data = f.read()
            if data[:4] == ddt.MAGIC:
                texture = np.asarray(ddt.decode(data))
            else:
                texture = meshprep.texture_rgba({"picture": data})
        items = model_items(args.model, texture, args.anim, args.time)
        rows = []
        for view, path, azimuth in views:
            ref_rgb, ref = picture(path, args.tolerance)
            rgb, mask = seen(items, azimuth)
            for line in said(view, compare(ref, mask)):
                print(line)
            a, b = laid(ref, mask)
            over = np.full(a.shape + (3,), float(PAPER))
            over[a & ~b], over[b & ~a], over[a & b] = ONLY_REFERENCE, ONLY_MODEL, BOTH
            rows.append((view, [on_paper(ref_rgb, ref), on_paper(rgb, mask), over]))
    except (Unreadable, MeshError, ac.JobError, gr2.Gr2Error, ddt.DdtError, OSError) as exc:
        print(f"reference_sheet: {exc}", file=sys.stderr)
        return 2
    width = max(max(p.shape[1] for _, ps in rows for p in ps) + 2 * MARGIN, 230)
    names = ("REFERENCE", "MODEL", "BLUE: REFERENCE ORANGE: MODEL")
    sheet = np.concatenate([np.concatenate([ra.label(tile(p, width), f"{view.upper()} {name}")
                                            for p, name in zip(ps, names)], axis=1) for view, ps in rows])
    ra.save_png(args.out, sheet)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
