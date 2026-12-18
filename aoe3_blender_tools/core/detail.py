# SPDX-License-Identifier: GPL-3.0-or-later
"""What a detailed model leaves on a clean one, as pictures: the parts of scripts/bake_detail.py that
need no Blender. Pure Python with numpy. Pictures are top row first, as PNG files are.

- `texels`: which pixels of a texture a mesh wears, and the direction its surface faces there.
- `light`, `even`: a photographed model carries the light of the day it was photographed: its faces are
  brighter on one side. `light` fits the brightness of the pixels to the direction their surface faces
  (logarithm of the luminance, one slope per axis); `even` divides that slope out, so the game's own sun
  is the only one. A material that only exists on one side (moss, snow, a pale roof) looks the same to
  it: the caller says how much was evened, and can keep the picture as it was.
- `spread`: the pixels no face wears, filled from the nearest one that is (a mipmap reads past the edge).
"""
import numpy as np

EVEN_MOST = 2.0            # a pixel is never made brighter or darker than this many times


def texels(uvs, normals, triangles, side):
    """(worn, facing): side x side of bool, and x 3 of unit normals (0 where no face is). `uvs` and
    `normals` per vertex, V up."""
    worn = np.zeros((side, side), bool)
    facing = np.zeros((side, side, 3))
    uv = np.asarray(uvs, np.float64) * side
    uv[:, 1] = side - uv[:, 1]
    nrm = np.asarray(normals, np.float64)
    for tri in np.asarray(triangles, np.int64):
        a, b, c = uv[tri]
        lo = np.maximum(np.floor(np.minimum(np.minimum(a, b), c)).astype(int), 0)
        hi = np.minimum(np.ceil(np.maximum(np.maximum(a, b), c)).astype(int), side)
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if (hi <= lo).any() or abs(area) < 1e-12:
            continue
        x, y = np.meshgrid(np.arange(lo[0], hi[0]) + 0.5, np.arange(lo[1], hi[1]) + 0.5)
        wb = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
        wc = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
        wa = 1 - wb - wc
        inside = (wa >= -1e-9) & (wb >= -1e-9) & (wc >= -1e-9)
        n = (wa[..., None] * nrm[tri[0]] + wb[..., None] * nrm[tri[1]] + wc[..., None] * nrm[tri[2]])[inside]
        box = (slice(lo[1], hi[1]), slice(lo[0], hi[0]))
        worn[box] |= inside
        facing[box][inside] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return worn, facing


def light(rgb, facing, use):
    """(slopes x y z, ratio): how the log of the luminance grows with the direction faced, over the
    pixels `use`, and how many times brighter the brightest direction is than the darkest. (0, 0, 0)
    and 1.0 when the surface hardly turns: a flat panel says nothing about the light."""
    lum = np.asarray(rgb, np.float64)[..., :3][use] @ (0.299, 0.587, 0.114)
    n = facing[use]
    keep = lum > 4
    if keep.sum() < 64:
        return np.zeros(3), 1.0
    lum, n = np.log(lum[keep]), n[keep]
    centred = n - n.mean(axis=0)
    values, axes = np.linalg.eigh(centred.T @ centred / len(n))
    told = values > 0.02                                   # only along directions the surface turns through
    slope = axes[:, told] @ ((axes[:, told].T @ (centred.T @ (lum - lum.mean())) / len(n)) / values[told])
    along = n @ slope
    return slope, float(np.exp(np.percentile(along, 98) - np.percentile(along, 2)))


def even(rgb, facing, use, slope):
    """`rgb` with that slope divided out of the pixels `use`, their mean brightness kept."""
    out = np.asarray(rgb, np.float64).copy()
    along = facing[use] @ slope
    factor = np.clip(np.exp(along.mean() - along), 1 / EVEN_MOST, EVEN_MOST)
    block = out[use]
    before = block[:, :3].mean()
    block[:, :3] *= factor[:, None]
    block[:, :3] *= before / max(block[:, :3].mean(), 1e-9)
    out[use] = block
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def spread(image, known):
    """`image` with every pixel not `known` taken from a known neighbour, ring after ring."""
    out, known = np.array(image), np.array(known, bool)
    if not known.any():
        return out
    while not known.all():
        before, source = known.copy(), out.copy()
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.roll(before, step, axis)
            edge = [slice(None)] * 2
            edge[axis] = 0 if step == 1 else -1
            near[tuple(edge)] = False                      # the picture does not wrap
            take = near & ~known
            out[take] = np.roll(source, step, axis)[take]
            known |= take
    return out
