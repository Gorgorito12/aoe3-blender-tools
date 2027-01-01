# SPDX-License-Identifier: GPL-3.0-or-later
"""What stands round the castle: the Agra Fort's cannon, and the crates, jar, basket and spears of the Indian barracks. They are read from
the copy of the game that is given and never kept here. Each keeps its size and its place on the game's own texture, so the castle needs
none for them: the finished model names the two of SOURCES.

Needs numpy; `copy` is hc_scene.Copy."""
import math

import model as M

SOURCES = {             # the building, and its texture of small things
    "fort": ("buildings\\wonders\\agra_fort\\agra_fort_age4.gr2", "buildings\\wonders\\agra_fort\\agra_fort_accessories.ddt"),
    "barracks": ("buildings\\asian_civs\\barracks\\india\\age_2\\india_barracks_age2.gr2", "buildings\\asian_civs\\town_center\\indian_accessories01.ddt"),
}
# name: the building, which of its loose pieces with that texture (in the order of their first triangle), how many triangles they have
PIECES = {"cannon": ("fort", (3,), 24), "crate": ("barracks", (16,), 10), "small crate": ("barracks", (15,), 10), "jar": ("barracks", (11,), 40),
          "basket": ("barracks", (13,), 18), "spear": ("barracks", (5, 10), 9)}
DEEP = {"spear": 0.45}                      # units that stay under the ground, as in the barracks

# Where they stand, in metres of the castle like model.py: (piece, x, y, z, turn in degrees). z is what it stands on.
CRATE = 0.68 / M.S                          # the height of a crate
PLACES = [
    # the front
    ("crate", 2.3, -11.05, 0.0, 30), ("small crate", 2.45, -11.0, CRATE, 62), ("jar", 4.5, -11.1, 0.0, 0),
    ("spear", -3.75, -10.49, 0.0, -90), ("spear", -2.95, -10.49, 0.0, -84),
    # by the stone stair
    ("crate", -12.6, 0.75, 0.0, 12), ("basket", -14.9, 0.5, 0.0, 0),
]
HIDDEN = {0: (2, 3), 1: (2, 3), 2: (34, 35), 5: (4, 5)}     # of each place: the triangles that look at the wall, where nobody sees them
PORT = dict(z=10.6, wide=0.85, high=1.5, out=1.5, down=9)          # a tower's port for its cannon: the lower of its windows that look away


def guns():
    """One cannon in each round tower, out of the window that looks away from the keep: (x, y, z, turn) of its port."""
    r, out = M.ROUND, []
    z = PORT["z"] + PORT["high"] * 0.48
    face = (r["foot"] + (r["head"] - r["foot"]) * z / r["top"]) * math.cos(math.pi / M.SIDES)
    for cx, cy in M.CORNERS:
        k = round(math.atan2(cy, cx) / (2 * math.pi) * M.SIDES - 1)
        a = (k + 1) / M.SIDES * 2 * math.pi
        out.append((cx + math.cos(a) * face, cy + math.sin(a) * face, z, math.degrees(a)))
    return out


def count():
    return sum(PIECES[p[0]][2] for p in PLACES) - sum(map(len, HIDDEN.values())) + len(M.CORNERS) * PIECES["cannon"][2]


def loose(copy, source):
    """A building's mesh and its loose pieces with the texture of small things: points, corners on the texture, [triangles of each]."""
    import numpy as np
    path, texture = SOURCES[source]
    model = copy.model(path)
    mesh = model["meshes"][0]
    small = next(i for i, t in enumerate(model["textures"]) if t.lower().replace("/", "\\").endswith(texture.rsplit("\\", 1)[1]))
    P, U = np.asarray(mesh["positions"], float), np.asarray(mesh["uvs"], float)[:, :2]
    T, which = np.asarray(mesh["triangles"]).reshape(-1, 3), np.asarray(mesh["face_textures"])
    T = T[which == small]
    key, root = [tuple(p) for p in np.round(P, 3)], {}

    def find(a):
        while root.setdefault(a, a) != a:
            root[a] = root[root[a]]
            a = root[a]
        return a
    for t in T:
        for j in t[1:]:
            root[find(key[j])] = find(key[t[0]])
    groups = {}
    for t in T:
        groups.setdefault(find(key[t[0]]), []).append(t)
    return P, U, list(groups.values())


def pieces(copy):
    """Each piece on its own: points (its middle over 0, 0, standing on 0; the cannon along +X from its middle), triangles, and the
    corners' places on its texture, from the top left."""
    import numpy as np
    have, out = {s: loose(copy, s) for s in SOURCES}, {}
    for name, (source, which, n) in PIECES.items():
        P, U, groups = have[source]
        t = np.array([t for i in which for t in groups[i]])
        if len(t) != n:
            raise SystemExit(f"{SOURCES[source][0]}: its pieces {which} have {len(t)} triangles, not the {n} of {name}: another version of the game?")
        ids, inv = np.unique(t.ravel(), return_inverse=True)
        p, uv = P[ids], U[ids]
        if name == "cannon":                # its length to +X, the muzzle, its wider end, ahead
            q = p - p.mean(0)
            axis = np.linalg.eigh(np.cov(q.T))[1][:, 2]
            along = q @ axis
            wide = lambda s: np.linalg.norm(q[s] - np.outer(along[s], axis), axis=1).mean()  # noqa: E731
            if wide(along < along.min() + .1) > wide(along > along.max() - .1):
                axis = -axis
            side = np.cross((0, 0, 1), axis)
            side /= np.linalg.norm(side)
            p = np.stack([q @ axis, q @ side, q @ np.cross(axis, side)], 1)
            p[:, 0] -= (p[:, 0].min() + p[:, 0].max()) / 2
        else:
            p = p - [(p[:, 0].min() + p[:, 0].max()) / 2, (p[:, 1].min() + p[:, 1].max()) / 2, p[:, 2].min() + DEEP.get(name, 0)]
        out[name] = p, inv.reshape(-1, 3), np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
    return out


def place(copy, whole=False):
    """All of them where they stand, in the units and the axes of the finished castle: [(name, points, triangles, corners, texture)];
    whole: with the triangles of HIDDEN too."""
    import numpy as np
    have, out = pieces(copy), []
    at = lambda x, y, z: np.array([(x + M.SHIFT) * M.S, y * M.S, z * M.S])  # noqa: E731
    of = lambda name: SOURCES[PIECES[name][0]][1]  # noqa: E731

    def turned(p, turn, down=0.0):
        a, b = math.radians(turn), math.radians(down)
        p = p @ np.array([(math.cos(b), 0, -math.sin(b)), (0, 1, 0), (math.sin(b), 0, math.cos(b))])
        return p @ np.array([(math.cos(a), math.sin(a), 0), (-math.sin(a), math.cos(a), 0), (0, 0, 1)])
    for i, (name, x, y, z, turn) in enumerate(PLACES):
        p, t, uv = have[name]
        if not whole:
            t = np.delete(t, HIDDEN.get(i, ()), 0)
        out.append((name, turned(p, turn) + at(x, y, z), t, uv, of(name)))
    p, t, uv = have["cannon"]
    for x, y, z, turn in guns():
        q = p + [PORT["out"] * M.S - p[:, 0].max(), 0, 0]                          # its muzzle this far from the tower
        out.append(("cannon", turned(q, turn, PORT["down"]) + at(x, y, z), t, uv, of("cannon")))
    return out


def obj(things):
    """Wavefront text; a material is called like its texture, without the extension."""
    out, n = ["# what stands round Fasilides' Castle; Z is up; textures: " + ", ".join(t for _m, t in SOURCES.values())], 1
    for i, (name, p, t, uv, texture) in enumerate(things):
        out.append(f"g {name.replace(' ', '_')}_{i}\nusemtl " + texture.rsplit("\\", 1)[1][:-4])
        out += ["v " + " ".join(f"{c:.4f}" for c in v) for v in p] + [f"vt {u:.5f} {1 - v:.5f}" for u, v in uv]
        out += ["f " + " ".join(f"{n + j}/{n + j}" for j in f) for f in t]
        n += len(p)
    return "\n".join(out) + "\n"
