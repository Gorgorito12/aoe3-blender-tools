# SPDX-License-Identifier: GPL-3.0-or-later
"""A board over an opening of a model's front: the hole a removed gun leaves in a wagon's wall.

    python -I tools/cover_opening.py --model <model.gr2> --mesh <mesh> --bone <bone> --name <new mesh>
        --at "x0 x1 y0 y1 z; ..." --out <out.gr2> [--margin 0.03] [--thick 0.03]

--model is uncompressed. Each --at is one opening: its sides, bottom and top, and the depth of the
wall it is cut in, in the model's own axes (Y up, front at +z). The board covers it with --margin to
spare on every side and stands --thick in front of the wall. Its texture is the wall's own, carried
on from the four corners of the opening, so the planks go across it. The boards are one new mesh of
10 triangles each, bound whole to --bone; without --name they go into --mesh itself, as they must when
the anim file moves that mesh by its name (<linkcomponent>). Nothing else changes.
"""
import argparse
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

from copy_rigid_part import Refused, with_mesh  # noqa: E402
from aoe3game import gr2, gr2_parts  # noqa: E402

NEAR = 0.02     # how far a corner may be from the numbers given, in the file's units


def wall_uv(part, corners):
    """(the 3 x 2 matrix that gives the wall's texture coordinates from x, y, 1; its material)."""
    p, t = part["positions"], part["triangles"]
    q = p[t]
    n = np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0])
    wall = n[:, 2] > 0.95 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    wall &= np.abs(q[:, :, 2] - corners[0][2]).max(1) < NEAR
    on = np.unique(t[wall])                         # the wall's own corners, not the opening's inner sides
    if not len(on):
        raise Refused(f"no wall facing the front at z {corners[0][2]:g}")
    found = []
    for c in corners:
        d = np.linalg.norm(p[on] - c, axis=1)
        if d.min() > NEAR:
            raise Refused(f"the wall has no corner at {tuple(np.round(c, 3).tolist())}")
        found.append(on[int(d.argmin())])
    at = np.c_[p[found][:, :2], np.ones(4)]
    fit, *_ = np.linalg.lstsq(at, part["uvs"][found], rcond=None)
    if np.abs(at @ fit - part["uvs"][found]).max() > 0.02:
        raise Refused("the wall's texture bends round the opening: its corners do not share one mapping")
    kinds, count = np.unique(part["tri_material"][wall & np.isin(t, found).any(1)], return_counts=True)
    return fit, int(kinds[count.argmax()])          # the wall's; a painted band may touch a corner too


def board(x0, x1, y0, y1, z, thick):
    """Positions, normals, tangents and triangles of a board without its back; the front first."""
    f, b = z + thick, z
    faces = [([(x0, y0, f), (x1, y0, f), (x1, y1, f), (x0, y1, f)], (0, 0, 1), (1, 0, 0)),
             ([(x1, y0, f), (x1, y0, b), (x1, y1, b), (x1, y1, f)], (1, 0, 0), (0, 0, -1)),
             ([(x0, y0, b), (x0, y0, f), (x0, y1, f), (x0, y1, b)], (-1, 0, 0), (0, 0, 1)),
             ([(x0, y1, f), (x1, y1, f), (x1, y1, b), (x0, y1, b)], (0, 1, 0), (1, 0, 0)),
             ([(x0, y0, b), (x1, y0, b), (x1, y0, f), (x0, y0, f)], (0, -1, 0), (1, 0, 0))]
    P = np.array([v for q, _n, _t in faces for v in q], float)
    N = np.array([n for _q, n, _t in faces for _ in range(4)], float)
    T = np.array([t for _q, _n, t in faces for _ in range(4)], float)
    F = np.array([(4 * k + a, 4 * k + b_, 4 * k + c) for k in range(5) for a, b_, c in ((0, 1, 2), (2, 3, 0))])
    return P, N, T, F


def covered(data, mesh, bone, name, places, margin=0.03, thick=0.03):
    """The new model's bytes. places: [(x0, x1, y0, y1, z)]."""
    part = next((p for p in gr2_parts.mesh_parts(data) if p["name"] == mesh), None)
    if part is None:
        raise Refused(f"no mesh {mesh!r}")
    out, materials = [[], [], [], [], []], set()
    for x0, x1, y0, y1, z in places:
        fit, material = wall_uv(part, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)])
        materials.add(material)
        P, N, T, F = board(x0 - margin, x1 + margin, y0 - margin, y1 + margin, z, thick)
        # a side takes the strip of texture beside its edge, as wide as the board is thick
        flat = P[:, :2] - N[:, :2] * (z + thick - P[:, 2:3])
        for k, a in enumerate((P, N, T, np.c_[flat, np.ones(len(P))] @ fit, F + sum(map(len, out[0])))):
            out[k].append(a)
    if len(materials) != 1:
        raise Refused("the openings are in walls of different materials")
    return with_mesh(data, mesh, materials.pop(), bone, name, [np.concatenate(a) for a in out])


def parse_openings(text):
    out = [tuple(map(float, e.split())) for e in text.split(";") if e.strip()]
    for e in out:
        if len(e) != 5 or e[0] >= e[1] or e[2] >= e[3]:
            raise ValueError(f"{e}: x0 x1 y0 y1 z, the smaller of each pair first")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for a in ("--model", "--mesh", "--bone", "--at", "--out"):
        ap.add_argument(a, required=True)
    ap.add_argument("--name", help="the new mesh; without it the boards go into --mesh itself")
    ap.add_argument("--margin", type=float, default=0.03)
    ap.add_argument("--thick", type=float, default=0.03)
    a = ap.parse_args(argv)
    if os.path.abspath(a.out) == os.path.abspath(a.model):
        ap.error("--out is the model itself: name another file")
    try:
        with open(a.model, "rb") as f:
            data = f.read()
        places = parse_openings(a.at)
        out = covered(data, a.mesh, a.bone, a.name, places, a.margin, a.thick)
    except (gr2.Compressed, gr2.Gr2Error, KeyError, ValueError, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    with open(a.out, "wb") as f:
        f.write(out)
    print(f"{a.name or 'in the same mesh'}: {len(places)} boards of 10 triangles on {a.bone} -> {a.out} ({len(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
