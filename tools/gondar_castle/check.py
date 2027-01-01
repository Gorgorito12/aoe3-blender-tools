# SPDX-License-Identifier: GPL-3.0-or-later
"""Looks for what the game would show wrong in the castle: the back of a face where a camera should see a front (a hole), two faces
in one place, parts that hang in the air, faces nobody ever sees, anything out of its 14 x 11 m, too many triangles.

    venv\\Scripts\\python tools\\gondar_castle\\check.py"""
import math
import os
import sys

import bpy  # noqa: F401  (mathutils comes with it)
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model as M  # noqa: E402

PITCHES = (47, 30, 65)                      # the game's own, and what its zoom and a tilted camera reach


def triangles(m):
    out = []
    for i, (part, role, pts, tris, _uv, tag) in enumerate(m.faces):
        for t in tris:
            p = [Vector(pts[k]) for k in t]
            n = (p[1] - p[0]).cross(p[2] - p[0])
            out.append((i, part, role, tag, p, n.normalized(), n.length / 2))
    return out


def tree(tris):
    pts = [p for t in tris for p in t[4]]
    return BVHTree.FromPolygons(pts, [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(tris))])


def views(tris, step=0.16, turn=20):
    """From every side: what the first face met is, front or back."""
    bvh = tree(tris)
    seen, backs = [0] * len(tris), {}
    both = {i for i, t in enumerate(tris) if t[3] in ("both", "back")}
    for pitch in PITCHES:
        for az in range(0, 360, turn):
            r, e = math.radians(az), math.radians(pitch)
            to = Vector((math.sin(r) * math.cos(e), -math.cos(r) * math.cos(e), math.sin(e)))
            right = Vector((math.cos(r), math.sin(r), 0))
            up = to.cross(right)
            n = int(21 / step)
            for a in range(-n, n + 1):
                for b in range(-n, n + 1):
                    o = Vector((0, 0, 10)) + right * (a * step) + up * (b * step) + to * 60
                    _p, _n, i, _d = bvh.ray_cast(o, -to)
                    if i is None or _p.z < 0.01:
                        continue
                    if i in both:
                        seen[i] += 1
                    elif tris[i][5].dot(to) > 0:
                        seen[i] += 1
                    elif abs(tris[i][5].dot(to)) > 0.02 and not edge(bvh, tris, both, o, to, right, up):
                        backs.setdefault((tris[i][1], tris[i][2]), []).append((az, pitch, tuple(round(c, 2) for c in _p)))
    return seen, backs


def edge(bvh, tris, both, o, to, right, up, off=0.006):
    """A ray that slips between two faces along their common edge is no hole: one beside it meets a front."""
    for a, b in ((off, 0), (-off, 0), (0, off), (0, -off)):
        i = bvh.ray_cast(o + right * a + up * b, -to)[2]
        if i is None or i in both or tris[i][5].dot(to) > 0:
            return True
    return False


def flag(tris):
    """What the flag would cut into, whichever way the wind blows: the parts over its lower edge and within its length."""
    x, y = (M.POLE["at"][0] + M.SHIFT) * M.S, M.POLE["at"][1] * M.S
    top, (long, high) = M.POLE["top"] * M.S, (v / M.UPM for v in M.POLE["flag"])
    near = []
    for t in tris:
        if t[1] != "flag pole" and max(p.z for p in t[4]) > top - high - 0.3:
            near.append((min(math.hypot(p.x - x, p.y - y) for p in t[4]), t[1]))
    return min(near, default=(99, "nothing")), long + 0.3


def same_place(tris, gap=0.012):
    """Pairs of faces in one plane that look the same way and cover each other."""
    found = []
    for i, a in enumerate(tris):
        if a[3] == "back":
            continue
        for j in range(i + 1, len(tris)):
            b = tris[j]
            if a[0] == b[0] or b[3] == "back" or a[5].dot(b[5]) < 0.999:
                continue
            if abs((b[4][0] - a[4][0]).dot(a[5])) > gap or max(abs((q - a[4][0]).dot(a[5])) for q in b[4]) > gap:
                continue
            s = overlap(a[4], b[4], a[5])
            if s > 0.004:
                found.append((round(s, 3), a[1], a[2], b[1], b[2], tuple(round(c, 2) for c in (sum(b[4], Vector()) / 3))))
    return sorted(found, reverse=True)


def overlap(p, q, n):
    """The area two triangles of one plane share."""
    u = n.orthogonal().normalized()
    v = n.cross(u)
    flat = lambda t: [(x.dot(u), x.dot(v)) for x in t]
    poly, clip = flat(p), flat(q)
    for (ax, ay), (bx, by) in zip(clip, clip[1:] + clip[:1]):
        side = lambda x: (bx - ax) * (x[1] - ay) - (by - ay) * (x[0] - ax)
        new = []
        for a, b in zip(poly, poly[1:] + poly[:1]):
            s, t = side(a), side(b)
            if s >= 0:
                new.append(a)
            if (s > 0) != (t > 0) and abs(s - t) > 1e-12:
                k = s / (s - t)
                new.append((a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k))
        poly = new
        if len(poly) < 3:
            return 0.0
    return abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def loose(tris, near=0.2):
    """Pieces that touch nothing: each face belongs with those it shares a corner with or crosses; the ground holds what stands on it."""
    root = list(range(len(tris)))

    def find(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i

    at = {}
    for i, t in enumerate(tris):
        for p in t[4]:
            k = tuple(round(c / 0.02) for c in p)
            root[find(i)] = find(at.setdefault(k, i))
    bvh = tree(tris)
    for i, j in bvh.overlap(bvh):
        root[find(i)] = find(j)
    for i, t in enumerate(tris):
        for p in t[4]:
            for _p, _n, j, _d in bvh.find_nearest_range(p, near):
                root[find(i)] = find(j)
    groups = {}
    for i in range(len(tris)):
        groups.setdefault(find(i), []).append(i)
    return [g for g in groups.values() if min(p.z for i in g for p in tris[i][4]) > 0.01]


def small_things(copy, m):
    """What stands round the castle: none in a wall or in each other, each on the ground or on the one under it, a cannon out of its tower."""
    import props
    castle, wrong, trees = tree(triangles(m)), [], []
    for name, p, t, *_ in props.place(copy):
        p = [Vector(v) for v in p]
        bvh, low = BVHTree.FromPolygons(p, [tuple(map(int, f)) for f in t]), min(v.z for v in p)
        if name == "cannon":
            far = min(max(math.hypot(v.x - (cx + M.SHIFT) * M.S, v.y - cy * M.S) for v in p) for cx, cy in M.CORNERS)
            if not castle.overlap(bvh) or far < (M.ROUND["foot"] + 1) * M.S:
                wrong.append((name, "not out of its tower"))
        else:
            if castle.overlap(bvh):
                wrong.append((name, "in a wall"))
            if not -props.DEEP.get(name, 0) - .01 < low < .01 and not any(low - .05 < top < low + .05 for _b, _n, top in trees):
                wrong.append((name, f"in the air, at {low:.2f}"))
            if any(abs(v.x) > M.HALF[0] or abs(v.y) > M.HALF[1] for v in p):
                wrong.append((name, "outside the room of the castle"))
        wrong += [(name, "in the " + n) for b, n, _top in trees if b.overlap(bvh) and n != "crate"]
        trees.append((bvh, name, max(v.z for v in p)))
    return wrong


def left_out(copy, m, n=14, turn=6):
    """The triangles of props.HIDDEN that a camera would see after all, or see through where they were: (name, which, from where)."""
    import props
    have = [(name, [[Vector(p[k]) for k in f] for f in t]) for name, p, t, *_ in props.place(copy, whole=True)]
    gone = [(i, k) for i, ks in props.HIDDEN.items() for k in ks]
    rails = {i for i, t in enumerate(m.faces) if t[1] in ("rail", "cross")}              # one sees through those
    tris = [t[4] for t in triangles(m) if t[0] not in rails] + [q for i, (_n, t) in enumerate(have) for k, q in enumerate(t) if (i, k) not in gone]
    bvh = BVHTree.FromPolygons([p for q in tris for p in q], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(tris))])
    out = []
    for i, k in gone:
        a, b, c = have[i][1][k]
        spots = [a + (b - a) * ((u + 1 / 3) / n) + (c - a) * ((v + 1 / 3) / n) for u in range(n) for v in range(n - u)]
        worst = (0, ())
        for pitch in range(25, 80, 5):
            for az in range(0, 360, turn):
                r, e = math.radians(az), math.radians(pitch)
                to = Vector((math.sin(r) * math.cos(e), -math.cos(r) * math.cos(e), math.sin(e)))
                free = sum(bvh.ray_cast(p + to * .002, to, 80)[2] is None for p in spots) / len(spots)
                free *= abs((b - a).cross(c - a).dot(to)) / 2 * 26 ** 2                   # in points of the screen, at the game's distance
                worst = max(worst, (free, (az, pitch)))
        if worst[0] > .5:
            out.append((have[i][0], i, k, round(worst[0], 1), worst[1]))
    return out


def main(copy=None):
    m = M.castle()
    tris = triangles(m)
    wrong = 0
    n = m.count()
    print(f"triangles: {n} of {M.LIMIT};", ", ".join(f"{p} {m.count(p)}" for p in m.parts()))
    import props
    print(f"with what stands round it: {n + props.count()}")
    wrong += n + props.count() > M.LIMIT
    if copy:
        bad = small_things(copy, m)
        print("what stands round it:", bad or "well placed")
        out = left_out(copy, m)
        print("left out of it and seen:", out or "nothing")
        wrong += len(bad) + len(out)
    lo = [min(p[k] for t in tris for p in t[4]) for k in range(3)]
    hi = [max(p[k] for t in tris for p in t[4]) for k in range(3)]
    print("box:", [round(c, 2) for c in lo], [round(c, 2) for c in hi], f"room {M.HALF[0]:.2f} x {M.HALF[1]:.2f}")
    wrong += max(-lo[0], hi[0]) > M.HALF[0] + 0.005 or max(-lo[1], hi[1]) > M.HALF[1] + 0.005
    thin = [t for t in tris if t[6] < 1e-4]
    print("faces without area:", len(thin), {(t[1], t[2]) for t in thin})
    wrong += len(thin)
    pairs = same_place(tris)
    print("two faces in one place:", len(pairs))
    for p in pairs[:20]:
        print("   ", p)
    wrong += len(pairs)
    hang = loose(tris)
    print("pieces in the air:", len(hang), [(tris[g[0]][1], tris[g[0]][2], len(g), tuple(round(c, 1) for c in tris[g[0]][4][0])) for g in hang])
    wrong += len(hang)
    seen, backs = views(tris)
    print("backs of faces a camera sees:", sum(len(v) for v in backs.values()))
    for k, v in sorted(backs.items(), key=lambda x: -len(x[1])):
        spots = {}
        for az, pitch, p in v:
            spots.setdefault(tuple(round(c) for c in p), []).append((az, pitch))
        big = sorted(spots.items(), key=lambda s: -len(s[1]))[:5]
        print("   ", k, len(v), [(s, len(w), w[0]) for s, w in big])
    wrong += sum(len(v) for v in backs.values()) > 0
    (d, what), long = flag(tris)
    print(f"the flag reaches {long:.1f} from the pole; the nearest thing at its height is the {what}, at {d:.1f}")
    wrong += d < long
    whole = {}
    for i, t in enumerate(tris):
        whole.setdefault(t[0], []).append(i)
    unseen = [tris[g[0]] for g in whole.values() if not any(seen[i] for i in g)]
    n = sum(len(m.faces[t[0]][3]) for t in unseen)
    print("faces no camera sees:", len(unseen), "with", n, "triangles")
    for t in unseen:
        print("   ", t[1], t[2], t[3] or "", tuple(round(c, 1) for c in sum((Vector(p) for p in m.faces[t[0]][2]), Vector()) / len(m.faces[t[0]][2])))
    print("nothing wrong" if not wrong else "LOOK AT THE ABOVE")
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
