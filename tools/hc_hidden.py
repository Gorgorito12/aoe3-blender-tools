# SPDX-License-Identifier: GPL-3.0-or-later
"""Which triangles of a figure nobody ever sees where it rides: its back against a bench, its legs below a window sill.

A triangle is seen when, at one moment of its clip and from one of many directions, one of its points has nothing before it. What
stands before it: the figure itself and the vehicle, but not what the game does not draw: a face from behind, a texture's holes."""
import math

import numpy as np

POINTS = np.array([(1, 1, 1), (4, 1, 1), (1, 4, 1), (1, 1, 4), (10, 10, 1), (1, 10, 10), (10, 1, 10), (40, 1, 1), (1, 40, 1), (1, 1, 40)], float)
POINTS /= POINTS.sum(1)[:, None]


def directions(low=-8, high=88, step=12):
    """Towards the eye: all round, from a little under the horizon to right above."""
    out = []
    for e in np.arange(low, high + 1, step):
        n = max(1, round(360 / step * math.cos(math.radians(e))))
        out += [(math.cos(math.radians(e)) * math.cos(a), math.cos(math.radians(e)) * math.sin(a), math.sin(math.radians(e))) for a in (np.arange(n) + (e % 7) / 7) * 2 * math.pi / n]
    out = np.array(out)
    return out[np.random.default_rng(1).permutation(len(out))]


def seen(moments, around=None, uvs=None, alpha=None, eyes=None, near=2e-3):
    """moments: the figure's triangles at each moment, (moments, triangles, 3, 3). around: the vehicle's triangles; uvs: theirs, v
    down; alpha: its texture's, 0 where it is cut out. Returns a mask of the figure's triangles."""
    moments = np.asarray(moments, float)
    done = np.zeros(moments.shape[1], bool)
    around = np.zeros((0, 3, 3)) if around is None else np.asarray(around, float)
    for tri in moments:
        every = np.concatenate([tri, around])
        normal = np.cross(every[:, 1] - every[:, 0], every[:, 2] - every[:, 0])
        points = np.einsum("pk,tkc->tpc", POINTS, tri)
        for d in directions() if eyes is None else eyes:
            face = normal @ d > 1e-9
            mine = np.nonzero(~done & face[:len(tri)])[0]
            if not len(mine):
                continue
            a = np.cross(d, (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0))
            a /= np.linalg.norm(a)
            axes = np.array([a, np.cross(d, a), d])
            before = np.nonzero(face)[0]
            q, p = every[before] @ axes.T, (points[mine] @ axes.T).reshape(-1, 3)
            u, v = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
            det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
            x, y = p[:, None, 0] - q[None, :, 0, 0], p[:, None, 1] - q[None, :, 0, 1]
            s, t = (x * v[:, 1] - y * v[:, 0]) / det, (y * u[:, 0] - x * u[:, 1]) / det
            hit = (s > 0) & (t > 0) & (s + t < 1) & (q[None, :, 0, 2] + s * u[:, 2] + t * v[:, 2] > p[:, None, 2] + near)
            hit &= np.repeat(mine, len(POINTS))[:, None] != before[None]
            if alpha is not None:
                i, j = np.nonzero(hit & (before >= len(tri)))
                w = uvs[before[j] - len(tri)]
                at = w[:, 0] + s[i, j, None] * (w[:, 1] - w[:, 0]) + t[i, j, None] * (w[:, 2] - w[:, 0])
                h, wide = alpha.shape
                hit[i, j] = alpha[np.clip((at[:, 1] * h).astype(int), 0, h - 1), np.clip((at[:, 0] * wide).astype(int), 0, wide - 1)] > 127
            done[mine[(~hit.any(1)).reshape(len(mine), -1).any(1)]] = True
    return done
