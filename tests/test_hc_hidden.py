# SPDX-License-Identifier: GPL-3.0-or-later
"""hc_hidden.seen: what a figure never shows is told from what it shows. Plain numpy."""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import hc_hidden as H  # noqa: E402


def wall(x, facing, size=1.0, centre=(0.0, 0.0)):
    """Two triangles across the x axis, `size` from the middle to a side, that look to +x or -x."""
    y, z = centre
    a, b, c, d = ((x, y - size, z - size), (x, y + size, z - size), (x, y + size, z + size), (x, y - size, z + size))
    return np.array([(a, b, c), (a, c, d)] if facing > 0 else [(a, c, b), (a, d, c)], float)


def box(lo, hi):
    """The twelve triangles of a box, looking out."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    out = []
    for a, b, c, d in (((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)), ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)),
                       ((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)), ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)),
                       ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)), ((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0))):
        out += [(a, b, c), (a, c, d)]
    return np.array(out, float)


def main():
    d = H.directions()
    assert np.allclose(np.linalg.norm(d, axis=1), 1) and d[:, 2].min() < 0 < d[:, 2].max() and len(d) > 100, "the eyes go all round, from under the horizon up"

    figure = wall(0, 1)
    assert H.seen([figure]).all(), "a figure alone is seen whole"
    inside = H.seen([figure], around=box((-2, -2, -2), (2, 2, 2)))
    assert not inside.any(), "in a closed box nothing is seen"

    before = wall(.5, 1, 9000)
    assert not H.seen([figure], around=before).any(), "a wall right before it, too wide to look past, hides it"
    assert H.seen([figure], around=wall(.5, -1, 9000)).all(), "the same wall seen from behind is not drawn, so it hides nothing"

    away = figure + (3, 0, 0)
    assert H.seen([figure, away], around=before).all(), "one moment in sight is enough"

    both = np.concatenate([wall(0, 1, .5), wall(0, 1, .5, (0, 60))])
    mask = H.seen([both], around=box((-2, -2, -2), (2, 2, 2)))
    assert not mask[:2].any() and mask[2:].all(), "each triangle by itself"

    uv = np.array([((0, 1), (1, 1), (1, 0)), ((0, 1), (1, 0), (0, 0))], float)
    solid, cut = np.full((8, 8), 255, np.uint8), np.zeros((8, 8), np.uint8)
    assert not H.seen([figure], around=before, uvs=uv, alpha=solid).any(), "a solid texture hides"
    assert H.seen([figure], around=before, uvs=uv, alpha=cut).all(), "one cut out does not"
    print("hc_hidden: all tests passed")


if __name__ == "__main__":
    main()
