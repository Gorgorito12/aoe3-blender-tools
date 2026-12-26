# SPDX-License-Identifier: GPL-3.0-or-later
"""Monuments for a home city's scene, on the parts kit (core/kit.py): the Puerta de San Vicente
(Madrid, 1775) the Ermita de San Antonio de la Florida (Madrid, 1798) and the Estacion del Norte (Madrid, 1928), at their real sizes in
metres, Z up, the front facing -Y, the origin on the ground at the middle of the front.

    model = gate()          # kit.Model: faces, atlas
    model = chapel()

The sizes come from their published elevations and plans (the gate's from Sabatini's drawing, scaled
to 24 m wide; the chapel's heights as printed on its elevation: 17.87, 15.16, 14.01, 10.7 m). Only
what a home city's cameras can show is modelled with care: the backs are plain walls, and
tools/hc_scene.py drops the faces no camera sees.
"""
import math

from . import kit
from .atlas import Atlas
from .kit import Builder, Face


def _mul(a, k):
    return tuple(c * k for c in a)


def _add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


class Tight(Atlas):
    """The atlas packed into every gap it leaves (largest free rectangles) instead of on shelves: about an
    eighth more detail for the same texture. The other styles keep the shelves, which their goldens hold."""

    ORDERS = (lambda r: -r.world_h, lambda r: -r.world_w, lambda r: -r.world_w * r.world_h, lambda r: -(r.world_w + r.world_h))

    def _try(self, density):
        return any(self._place(sorted(self.regions.values(), key=k), density) for k in self.ORDERS)

    def _place(self, order, density):
        pad, free, put = self.PAD, [(0, 0, self.size + self.PAD, self.size + self.PAD)], []
        for r in order:
            w, h = max(8, int(r.world_w * density)) + pad, max(8, int(r.world_h * density)) + pad
            fits = [(min(fw - w, fh - h), max(fw - w, fh - h), y, x) for x, y, fw, fh in free if w <= fw and h <= fh]
            if not fits:
                return False
            _short, _long, y, x = min(fits)
            put.append((r, x, y, w - pad, h - pad))
            cut = []
            for fx, fy, fw, fh in free:
                if x >= fx + fw or x + w <= fx or y >= fy + fh or y + h <= fy:
                    cut.append((fx, fy, fw, fh))
                    continue
                if x > fx:
                    cut.append((fx, fy, x - fx, fh))
                if x + w < fx + fw:
                    cut.append((x + w, fy, fx + fw - x - w, fh))
                if y > fy:
                    cut.append((fx, fy, fw, y - fy))
                if y + h < fy + fh:
                    cut.append((fx, y + h, fw, fy + fh - y - h))
            cut = sorted(set(cut))
            free = [a for a in cut if not any(b != a and b[0] <= a[0] and b[1] <= a[1] and b[0] + b[2] >= a[0] + a[2]
                                              and b[1] + b[3] >= a[1] + a[3] for b in cut)]
        for r, x, y, w, h in put:
            r.x, r.y, r.w, r.h = x, y, w, h
        return True


class Mason(Builder):
    """The kit plus the pieces classical architecture needs: mouldings swept round a plan, arches,
    pediments, turned pieces."""

    def pack(self):
        self.atlas = Tight(2 * self.texture_size, self.regions)
        return self.atlas

    def sweep(self, plan, profile, region, closed=True, caps=False, smooth=False):
        """A moulding: `profile` [(outward, z), ...] from the bottom up, carried round `plan` [(x, y),
        ...] (counter-clockwise from above, the outside on the right of each step) with mitred
        corners. u runs along each side, v up the profile."""
        n = len(plan)
        count = n if closed else n - 1
        dirs = []
        for i in range(count):
            a, b = plan[i], plan[(i + 1) % n]
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            dirs.append(((b[0] - a[0]) / length, (b[1] - a[1]) / length, length))

        def corner(i, out):
            prev = dirs[(i - 1) % count] if closed or i > 0 else dirs[0]
            nxt = dirs[i % count] if closed or i < count else dirs[-1]
            n0, n1 = (prev[1], -prev[0]), (nxt[1], -nxt[0])
            k = 1.0 + n0[0] * n1[0] + n0[1] * n1[1]
            m = ((n0[0] + n1[0]) / k, (n0[1] + n1[1]) / k)
            return plan[i % n][0] + m[0] * out, plan[i % n][1] + m[1] * out

        reg = self.atlas[region]
        run = [0.0]
        for (o0, z0), (o1, z1) in zip(profile, profile[1:]):
            run.append(run[-1] + math.hypot(o1 - o0, z1 - z0))
        kv = min(1.0, reg.world_h / run[-1])
        for i in range(count):
            dx, dy, length = dirs[i]
            for j, ((o0, z0), (o1, z1)) in enumerate(zip(profile, profile[1:])):
                a, b = corner(i, o0), corner(i + 1, o0)
                c, d = corner(i + 1, o1), corner(i, o1)
                pts = [(a[0], a[1], z0), (b[0], b[1], z0), (c[0], c[1], z1), (d[0], d[1], z1)]
                us = [(p[0] - plan[i][0]) * dx + (p[1] - plan[i][1]) * dy + 1.0 for p in (a, b, c, d)]
                ku = min(1.0, reg.world_w / max(max(us), 1e-6))
                vs = (run[j], run[j], run[j + 1], run[j + 1])
                uv = [(max(0.0, u) * ku, v * kv) for u, v in zip(us, vs)]
                keep = [k for k in range(4) if k == 0 or pts[k] != pts[k - 1]]
                if len(keep) > 2:
                    self.faces.append(Face([pts[k] for k in keep], region, [uv[k] for k in keep], smooth))
        if caps and not closed:
            for i in (0, n - 1):
                pts = [(*corner(i, o), z) for o, z in profile] + [(plan[i][0], plan[i][1], profile[-1][1]),
                                                                (plan[i][0], plan[i][1], profile[0][1])]
                d = dirs[0] if i == 0 else dirs[-1]
                s = -1.0 if i == 0 else 1.0
                self.face_out([p for k, p in enumerate(pts) if p not in pts[:k]], region, (d[0] * s, d[1] * s, 0.0))

    def arch_wall(self, origin, ua, length, height, region, centre, half, spring, depth, segments, soffit, back=None):
        """A wall with an arched opening right through it: the front around the arch, the jambs and
        the vault's underside, and with `back` (a region) the far side."""
        out = kit._cross(ua, (0.0, 0.0, 1.0))
        inn = (-out[0], -out[1], 0.0)

        def P(u, v, d=0.0):
            return (origin[0] + ua[0] * u + inn[0] * d, origin[1] + ua[1] * u + inn[1] * d, origin[2] + v)

        arc = [(centre - half * math.cos(math.pi * i / segments), spring + half * math.sin(math.pi * i / segments))
               for i in range(segments + 1)]
        edge = [(centre - half, 0.0)] + arc + [(centre + half, 0.0)]
        tris = [[(0.0, 0.0), (centre - half, 0.0), (centre - half, spring), (0.0, spring)],
                [(centre + half, 0.0), (length, 0.0), (length, spring), (centre + half, spring)]]
        mid = segments // 2
        tris += [[(0.0, height), (0.0, spring), arc[0]], [(length, spring), (length, height), arc[-1]]]
        tris += [[(0.0, height), arc[i], arc[i + 1]] for i in range(mid)]
        tris += [[(length, height), arc[i], arc[i + 1]] for i in range(mid, segments)]
        tris.append([(0.0, height), arc[mid], (length, height)])
        for t in tris:
            self.facing([P(u, v) for u, v in t], [(u, v) for u, v in t], region, out)
            if back:
                self.facing([P(u, v, depth) for u, v in t], [(u, v) for u, v in t], back, inn)
        reg = self.atlas[soffit]
        v = 0.0
        for (u0, v0), (u1, v1) in zip(edge, edge[1:]):
            step = math.hypot(u1 - u0, v1 - v0)
            v2 = v if v + step <= reg.world_h else 0.0
            nrm = ((centre - (u0 + u1) / 2), min(0.0, spring - (v0 + v1) / 2))
            normal = (ua[0] * nrm[0], ua[1] * nrm[0], nrm[1])
            dd = min(depth, reg.world_w)
            self.facing([P(u0, v0), P(u0, v0, depth), P(u1, v1, depth), P(u1, v1)],
                        [(0, v2), (dd, v2), (dd, min(v2 + step, reg.world_h)), (0, min(v2 + step, reg.world_h))], soffit, normal)
            v = v2 + step

    def archivolt(self, origin, ua, centre, half, spring, width, proud, segments, region):
        """The raised band round an arch: its face and its outer edge."""
        out = kit._cross(ua, (0.0, 0.0, 1.0))

        def P(r, a, d):
            u, v = centre - r * math.cos(a), spring + r * math.sin(a)
            return (origin[0] + ua[0] * u + out[0] * d, origin[1] + ua[1] * u + out[1] * d, origin[2] + v)

        reg = self.atlas[region]
        for i in range(segments):
            a0, a1 = math.pi * i / segments, math.pi * (i + 1) / segments
            s = min((half + width) * (a1 - a0), reg.world_w)
            w = min(width, reg.world_h)
            self.facing([P(half, a0, proud), P(half, a1, proud), P(half + width, a1, proud), P(half + width, a0, proud)],
                        [(0, 0), (s, 0), (s, w), (0, w)], region, out)
            am = (a0 + a1) / 2
            nrm = (-ua[0] * math.cos(am), -ua[1] * math.cos(am), math.sin(am))
            self.facing([P(half + width, a0, proud), P(half + width, a1, proud), P(half + width, a1, 0), P(half + width, a0, 0)],
                        [(0, 0), (s, 0), (s, proud), (0, proud)], region, nrm)

    def turned(self, cx, cy, profile, sides, region, phase=0.0, smooth=True, t0=0.0, t1=2 * math.pi, repeat=0):
        """A turned piece: `profile` [(radius, z), ...] from the bottom up, round (cx, cy). `repeat`: the
        region holds that many sides and is used again and again round the piece (ribs, windows)."""
        reg = self.atlas[region]
        run = [0.0]
        for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
            run.append(run[-1] + math.hypot(r1 - r0, z1 - z0))
        rmax = max(r for r, _z in profile)
        seg = 2 * rmax * math.sin((t1 - t0) / sides / 2)
        ku, kv = min(1.0, reg.world_w / (seg * sides)), min(1.0, reg.world_h / run[-1])
        if repeat:
            ku = reg.world_w / (seg * repeat)
        for i in range(sides):
            a0, a1 = phase + t0 + (t1 - t0) * i / sides, phase + t0 + (t1 - t0) * (i + 1) / sides
            am = (a0 + a1) / 2
            for j, ((r0, z0), (r1, z1)) in enumerate(zip(profile, profile[1:])):
                pts = [(cx + r0 * math.cos(a0), cy + r0 * math.sin(a0), z0), (cx + r0 * math.cos(a1), cy + r0 * math.sin(a1), z0),
                       (cx + r1 * math.cos(a1), cy + r1 * math.sin(a1), z1), (cx + r1 * math.cos(a0), cy + r1 * math.sin(a0), z1)]
                k = i % repeat if repeat else i
                uv = [(k * seg * ku, run[j] * kv), ((k + 1) * seg * ku, run[j] * kv),
                      ((k + 1) * seg * ku, run[j + 1] * kv), (k * seg * ku, run[j + 1] * kv)]
                if r0 < 1e-6:
                    pts, uv = pts[1:], uv[1:]
                elif r1 < 1e-6:
                    pts, uv = pts[:3], uv[:3]
                slope = (z1 - z0, r0 - r1)
                self.facing(pts, uv, region, (math.cos(am) * slope[0], math.sin(am) * slope[0], slope[1]), smooth)

    def pediment(self, x0, x1, y0, y1, z, rise, region, trim, roof, proud=0.45, thick=0.45, back=True):
        """A pediment over x0..x1, front at y0, on a cornice whose top is at z: the tympanum set back,
        the two raking cornices and the roof behind them down to y1."""
        cx = (x0 + x1) / 2
        yt = y0 + proud
        slope = rise / (cx - x0)
        self.face_out([(x0 + thick / slope, yt, z), (x1 - thick / slope, yt, z), (cx, yt, z + rise - thick)], region, (0.0, -1.0, 0.0))
        for s in (-1, 1):
            xe = x0 if s < 0 else x1
            lo, hi = (xe, z), (cx, z + rise)
            lo2, hi2 = (xe - s * thick / slope, z), (cx, z + rise - thick)
            self.face_out([(lo[0], y0, lo[1]), (lo2[0], y0, lo2[1]), (hi2[0], y0, hi2[1]), (hi[0], y0, hi[1])], trim, (0.0, -1.0, 0.0))
            self.face_out([(lo2[0], y0, lo2[1]), (lo2[0], yt, lo2[1]), (hi2[0], yt, hi2[1]), (hi2[0], y0, hi2[1])], trim, (-s * 1.0, 0.0, -1.0))
            self.face_out([(lo[0], y0, lo[1]), (lo[0], y1, lo[1]), (hi[0], y1, hi[1]), (hi[0], y0, hi[1])], roof, (s * slope, 0.0, 1.0))
        if back:
            self.face_out([(x0, y1, z), (x1, y1, z), (cx, y1, z + rise)], region, (0.0, 1.0, 0.0))

    def roof_ring(self, hx, hy, insets, z, rise, region, counts):
        """The roofs of a block round its court: `insets` from the outer walls +-hx, +-hy are the outer
        eaves, the ridge and the court's eaves. `counts`: pieces along the X sides and along the Y sides."""
        rect = lambda d: [(-hx + d, -hy + d), (hx - d, -hy + d), (hx - d, hy - d), (-hx + d, hy - d)]  # noqa: E731
        eave, ridge, court = (rect(d) for d in insets)
        at = lambda p, q, f, h: (p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, h)  # noqa: E731
        for i in range(4):
            j, n = (i + 1) % 4, counts[i % 2]
            for a0, a1, b0, b1 in ((eave[i], eave[j], ridge[i], ridge[j]), (court[j], court[i], ridge[j], ridge[i])):
                nrm = (a1[1] - a0[1], a0[0] - a1[0])
                for k in range(n):
                    f, g = k / n, (k + 1) / n
                    self.face_out([at(a0, a1, f, z), at(a0, a1, g, z), at(b0, b1, g, z + rise), at(b0, b1, f, z + rise)], region,
                                  (nrm[0], nrm[1], math.hypot(*nrm)))

    # -- the carved groups: flags, shields, barrels, a helmet; few faces, their relief painted ------------

    def flag(self, foot, tip, wide, hang, region, thick=0.06):
        """A furled flag leaning from `foot` to `tip`: its cloth hangs from the upper half of the
        pole in two folds, seen from both sides."""
        d = (tip[0] - foot[0], tip[1] - foot[1], tip[2] - foot[2])
        a = _add(foot, d, 0.35)
        b = _add(foot, d, 0.92)
        s = 1.0 if tip[0] >= foot[0] else -1.0
        c = (b[0] + s * wide * 0.55, b[1] - 0.12, b[2] - hang * 0.55)
        e = (a[0] + s * wide, a[1] - 0.2, a[2] - hang * 0.25)
        f = _add(a, (s * wide * 0.35, -0.32, -hang * 0.1))
        for tri in ([a, f, b], [f, c, b], [f, e, c]):
            self.face_out(tri, region, (0.0, -1.0, 0.25))
            self.face_out(tri, region, (0.0, 1.0, -0.25))
        w = thick
        for off, nrm in (((w, 0, 0), (0.0, -1.0, 0.2)), ((0, w, 0), (s, 0.0, 0.4))):
            self.face_out([_add(foot, off, -1), _add(foot, off), _add(tip, off), _add(tip, off, -1)], region, nrm)

    def shield(self, c, w, h, region, bulge=0.22, sides=8):
        """An oval shield facing -Y, its middle raised."""
        rim = [(c[0] + w / 2 * math.cos(2 * math.pi * i / sides), c[1], c[2] + h / 2 * math.sin(2 * math.pi * i / sides)) for i in range(sides)]
        top = (c[0], c[1] - bulge, c[2])
        reg = self.atlas[region]
        uv = lambda p: (min(reg.world_w, max(0.0, p[0] - c[0] + w / 2)), min(reg.world_h, max(0.0, p[2] - c[2] + h / 2)))  # noqa: E731
        for i in range(sides):
            t = [rim[i], rim[(i + 1) % sides], top]
            self.facing(t, [uv(p) for p in t], region, (0.0, -1.0, 0.0), True)

    def barrel(self, a, b, r, region, sides=6):
        """A gun barrel lying from `a` (breech) to `b` (muzzle), with a dark mouth painted by the region."""
        d = kit._norm((b[0] - a[0], b[1] - a[1], b[2] - a[2]))
        u = kit._norm(kit._cross(d, (0.0, 0.0, 1.0)))
        v = kit._cross(u, d)
        ring = lambda c, rr: [tuple(c[k] + rr * (u[k] * math.cos(t) + v[k] * math.sin(t)) for k in range(3))  # noqa: E731
                              for t in (2 * math.pi * i / sides for i in range(sides))]
        ra, rb = ring(a, r), ring(b, r * 0.8)
        for i in range(sides):
            j = (i + 1) % sides
            m = tuple(sum(p[k] for p in (ra[i], ra[j], rb[i], rb[j])) / 4 - (a[k] + b[k]) / 2 for k in range(3))
            self.face_out([ra[i], ra[j], rb[j], rb[i]], region, m, smooth=True)
        self.face_out(rb, region, d)

    def draped(self, foot, tip, end, region, folds=5, deep=0.16, thick=0.06):
        """A flag on a leaning pole, its cloth falling in folds from the pole to the line foot-`end`,
        seen from both sides; the pole ends in a spear point."""
        d = (tip[0] - foot[0], tip[1] - foot[1], tip[2] - foot[2])
        low = (end[0] - foot[0], end[1] - foot[1], end[2] - foot[2])
        out = 1.0 if tip[0] >= foot[0] else -1.0
        top, mid, hem = [], [], []
        for i in range(folds + 1):
            s, w = i / folds, deep * (1 if i % 2 else -1)
            a, c = _add(foot, d, 0.22 + 0.64 * s), _add(foot, low, 0.10 + 0.90 * s)
            top.append(_add(a, (0.0, w * 0.35, 0.0)))
            mid.append((0.5 * (a[0] + c[0]) + 0.10 * out * math.sin(math.pi * s), 0.5 * (a[1] + c[1]) - w - 0.08, 0.5 * (a[2] + c[2])))
            hem.append(_add(c, (0.0, w * 1.2 - 0.10, 0.06 * (i % 2))))
        reg = self.atlas[region]
        for upper, lower, v1, v0 in ((top, mid, 1.0, 0.5), (mid, hem, 0.5, 0.0)):
            for i in range(folds):
                u0, u1 = reg.world_w * i / folds, reg.world_w * (i + 1) / folds
                quad = [lower[i], lower[i + 1], upper[i + 1], upper[i]]
                uv = [(u0, v0 * reg.world_h), (u1, v0 * reg.world_h), (u1, v1 * reg.world_h), (u0, v1 * reg.world_h)]
                self.facing(quad, uv, region, (0.0, -1.0, 0.2))
                self.facing(quad, uv, region, (0.0, 1.0, -0.2))
        n = kit._norm(d)
        side = kit._norm(kit._cross(n, (0.0, 1.0, 0.0)))
        neck = _add(tip, n, -0.42)
        for off, nrm in ((side, (0.0, -1.0, 0.1)), ((0.0, 1.0, 0.0), tuple(out * abs(c) if k == 0 else c for k, c in enumerate(side)))):
            self.face_out([_add(foot, off, -thick), _add(foot, off, thick), _add(neck, off, thick), _add(neck, off, -thick)], region, nrm)
            self.face_out([neck, _add(neck, _add(_mul(off, 0.11), n, 0.13)), tip, _add(neck, _add(_mul(off, -0.11), n, 0.13))], region, nrm)

    def furled(self, foot, tip, r, region, sides=5):
        """A flag furled round its pole: the cloth swells and gathers in folds, a spear point ends it."""
        d = (tip[0] - foot[0], tip[1] - foot[1], tip[2] - foot[2])
        n = kit._norm(d)
        u = kit._norm(kit._cross(n, (0.0, 1.0, 0.0)))
        v = kit._cross(u, n)
        rings = []
        for t, k in ((0.0, 0.8), (0.34, 1.0), (0.80, 0.42), (0.88, 0.13)):
            c = _add(foot, d, t)
            rings.append([tuple(c[q] + r * k * (u[q] * math.cos(a) + v[q] * math.sin(a)) for q in range(3)) for a in (2 * math.pi * i / sides for i in range(sides))])
        for lo, hi in zip(rings, rings[1:]):
            for i in range(sides):
                j = (i + 1) % sides
                a = 2 * math.pi * (i + 0.5) / sides
                self.face_out([lo[i], lo[j], hi[j], hi[i]], region, tuple(u[q] * math.cos(a) + v[q] * math.sin(a) for q in range(3)), smooth=True)
        for i in range(sides):
            a = 2 * math.pi * (i + 0.5) / sides
            self.face_out([rings[-1][i], rings[-1][(i + 1) % sides], tip], region, tuple(u[q] * math.cos(a) + v[q] * math.sin(a) for q in range(3)))


# --------------------------------------------------------------------------------------------------
# Puerta de San Vicente

GATE_W = 24.0


def gate(texture=512, segments=12, column=12):
    b = Mason(texture)
    b.region("front", 10.8, 10.45)        # the central wall with its rusticated arch
    b.region("side", 3.0, 12.6)           # the central body's flanks
    b.region("frieze", 10.8, 2.0)         # triglyphs, castle towers and round shields
    b.region("tablet", 3.5, 1.55)
    b.region("mask", 0.84, 1.05)          # the bearded head on the arch's key
    b.region("tympanum", 9.6, 2.1)
    b.region("entab", 12.0, 1.05)         # the main cornice's profile, unrolled
    b.region("stone", 4.0, 1.2)           # small mouldings
    b.region("pillar", 2.3, 7.0)
    b.region("lintel", 3.6, 1.05)
    b.region("column", 3.6, 8.0)
    b.region("plinth", 3.2, 2.5)
    b.region("soffit", 3.0, 7.0)
    b.region("roof", 5.2, 7.0)
    b.region("cloth", 1.6, 2.2)
    b.region("arms", 1.35, 1.7)
    b.region("carved", 2.0, 2.0)          # the armour, the drums
    b.region("barrel", 0.9, 1.6)
    b.pack()

    X, Y0, Y1 = 5.4, -1.3, 1.7            # the central body
    AH, CX, F = 2.2, 3.75, 4.75           # half the arch, a column's axis, half the front that stands over them
    # the central wall, its arch and its flanks
    b.arch_wall((-X, Y0, 0.0), (1.0, 0.0, 0.0), 2 * X, 10.45, "front", X, AH, 6.95, Y1 - Y0, segments, "soffit", back="front")
    b.archivolt((-X, Y0, 0.0), (1.0, 0.0, 0.0), X, AH, 6.95, 0.6, 0.12, segments, "stone")
    for s in (-1, 1):
        b.face_out([(s * X, Y0, 0), (s * X, Y1, 0), (s * X, Y1, 10.45), (s * X, Y0, 10.45)], "side", (float(s), 0.0, 0.0))
        # impost blocks beside the arch
        b.box(min(s * (AH - 0.1), s * (AH + 0.55)), max(s * (AH - 0.1), s * (AH + 0.55)), Y0 - 0.14, Y0 + 0.4, 6.55, 6.95, "stone", "stone", skip=("+y",))
        # pedestals and columns
        cx = s * CX
        b.box(cx - 0.95, cx + 0.95, Y0 - 1.55, Y0, 0.0, 2.45, "plinth", "plinth", skip=("+y",))
        b.sweep([(cx - 0.95, Y0), (cx - 0.95, Y0 - 1.55), (cx + 0.95, Y0 - 1.55), (cx + 0.95, Y0)],
                [(0.0, 2.3), (0.1, 2.36), (0.1, 2.5), (0.0, 2.5)], "stone", closed=False)
        yc = Y0 - 0.8
        b.turned(cx, yc, [(0.76, 2.45), (0.76, 2.65), (0.6, 2.8), (0.6, 5.2), (0.52, 9.75), (0.62, 9.85), (0.74, 10.1)], column, "column",
                 phase=math.pi / column)
        b.box(cx - 0.8, cx + 0.8, yc - 0.8, Y0, 10.1, 10.45, "stone", "stone", skip=("+y", "top"))
    # the head over the arch's key
    b.turned(0.0, Y0, [(0.10, 9.25), (0.30, 9.5), (0.38, 9.9), (0.30, 10.25), (0.12, 10.42)], 6, "mask", t0=math.pi, t1=2 * math.pi)
    # frieze: the body's, brought forward over the columns
    plan = [(-X, Y1), (-X, Y0), (-F, Y0), (-F, Y0 - 1.5), (F, Y0 - 1.5), (F, Y0), (X, Y0), (X, Y1)]
    z0, z1 = 10.45, 12.45
    for (ax, ay), (bx, by) in zip(plan, plan[1:]):
        L = math.hypot(bx - ax, by - ay)
        nrm = (by - ay, ax - bx, 0.0)
        u0 = ax + X if abs(by - ay) < 1e-9 else 0.4
        b.facing([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], [(u0, 0), (u0 + L, 0), (u0 + L, z1 - z0), (u0, z1 - z0)], "frieze", nrm)
    b.face_out([(-X, Y1, z0), (X, Y1, z0), (X, Y1, z1), (-X, Y1, z1)], "frieze", (0.0, 1.0, 0.0))
    b.face_out([(-F, Y0 - 1.5, z0), (F, Y0 - 1.5, z0), (F, Y0, z0), (-F, Y0, z0)], "stone", (0.0, 0.0, -1.0))
    b.sweep(plan, [(0.0, 11.0), (0.09, 11.0), (0.09, 11.12), (0.0, 11.12)], "stone", closed=False)
    # the inscription's tablet
    b.box(-1.75, 1.75, Y0 - 1.64, Y0 - 1.5, 10.85, 12.4, "tablet", "stone", skip=("+y", "top"))
    # the main cornice, straight across the steps, and the pediment
    box = [(-X, Y1), (-X, Y0 - 1.5), (X, Y0 - 1.5), (X, Y1)]
    b.sweep(box, [(0.0, 12.45), (0.18, 12.5), (0.62, 12.78), (0.62, 12.98), (0.72, 13.05)], "entab", closed=False)
    b.face_out([(-X, Y0 - 1.5, 12.45), (X, Y0 - 1.5, 12.45), (X, Y0, 12.45), (-X, Y0, 12.45)], "stone", (0.0, 0.0, -1.0))
    b.pediment(-X - 0.72, X + 0.72, Y0 - 1.5 - 0.72, Y1 + 0.3, 13.05, 2.55, "tympanum", "stone", "roof", proud=0.75, thick=0.5)
    # the side passages: end pillar, lintel, inner pier
    for s in (-1, 1):
        def bx(a, c, *rest, **kw):
            b.box(min(s * a, s * c), max(s * a, s * c), *rest, **kw)
        inner, outer = ("+x" if s > 0 else "-x"), ("-x" if s > 0 else "+x")
        bx(9.75, 12.0, -1.0, 1.0, 0.0, 6.85, "pillar", "pillar", skip=("top",))
        bx(X, 6.45, -0.75, 0.75, 0.0, 6.85, "pillar", "pillar", skip=("top", outer))
        bx(6.45, 9.75, -0.75, 0.75, 5.85, 6.85, "lintel", "lintel", skip=("top", inner, outer))
        b.face_out([(s * 6.45, -0.75, 5.85), (s * 9.75, -0.75, 5.85), (s * 9.75, 0.75, 5.85), (s * 6.45, 0.75, 5.85)], "lintel", (0.0, 0.0, -1.0))
        bx(7.8, 8.4, -0.88, -0.75, 5.8, 6.85, "stone", "stone", skip=("+y", "top"))
        p = [(s * X, -0.75), (s * 9.75, -0.75), (s * 9.75, -1.0), (s * 12.0, -1.0), (s * 12.0, 1.0), (s * 9.75, 1.0), (s * 9.75, 0.75), (s * X, 0.75)]
        b.sweep(p if s > 0 else p[::-1], [(0.0, 6.85), (0.3, 7.12), (0.3, 7.3), (0.0, 7.36)], "stone", closed=False)
        bx(X, 10.0, -0.7, 0.7, 7.3, 7.75, "plinth", "stone", skip=(outer, inner))
        bx(10.0, 11.9, -0.9, 0.9, 7.3, 8.5, "plinth", "stone")
        # the concave shoulder that joins the passage to the body
        ro = 1.55
        cur = [(X + ro - ro * math.cos(math.pi / 2 * i / 3), 7.75 + ro - ro * math.sin(math.pi / 2 * i / 3)) for i in range(4)]
        for y in (-0.6, 0.6):
            for (xa, za), (xb, zb) in zip(cur, cur[1:]):
                b.face_out([(s * X, y, 7.75), (s * xa, y, za), (s * xb, y, zb)], "plinth", (0.0, y, 0.0))
        for (xa, za), (xb, zb) in zip(cur, cur[1:]):
            b.face_out([(s * xa, -0.6, za), (s * xb, -0.6, zb), (s * xb, 0.6, zb), (s * xa, 0.6, za)], "stone", (s * 1.0, 0.0, 1.0))
        trophy(b, s * 10.9, 0.0, 8.5, 1.2, float(s))
    # the central group on its own pedestal, astride the ridge
    b.box(-1.6, 1.6, -2.7, -0.5, 14.2, 15.35, "plinth", "stone")
    crown(b, 0.0, -1.6, 15.35)
    return fitted(b.finish(None, {}, {}, []))


def helmet(b, x, y, z, k, sides, turn=-1.0):
    """A closed helmet looking to one side: a round skull, a pointed visor, a crest along its top."""
    b.turned(x, y, [(0.20 * k, z), (0.30 * k, z + 0.22 * k), (0.31 * k, z + 0.52 * k), (0.18 * k, z + 0.78 * k), (0.0, z + 0.84 * k)], sides, "carved")
    s = turn
    beak, chin, brow = (x + s * 0.60 * k, y, z + 0.36 * k), (x + s * 0.26 * k, y, z + 0.08 * k), (x + s * 0.20 * k, y, z + 0.70 * k)
    for w in (-1, 1):
        cheek = (x + s * 0.10 * k, y + w * 0.31 * k, z + 0.38 * k)
        b.face_out([chin, beak, cheek], "carved", (s * 0.4, float(w), -0.4))
        b.face_out([beak, brow, cheek], "carved", (s * 0.4, float(w), 0.5))
        crest = [(-0.30, 0.68), (-0.10, 0.80), (0.16, 0.78), (0.36, 0.52), (0.44, 0.80), (0.16, 1.06), (-0.16, 1.02)]
        b.face_out([(x - s * a * k, y + w * 0.06 * k, z + h * k) for a, h in crest], "cloth", (0.0, float(w), 0.0))
    b.face_out([(x + s * 0.30 * k, y - 0.06 * k, z + 0.68 * k), (x + s * 0.30 * k, y + 0.06 * k, z + 0.68 * k), (x + s * 0.16 * k, y + 0.06 * k, z + 1.02 * k), (x + s * 0.16 * k, y - 0.06 * k, z + 1.02 * k)], "cloth", (s, 0.0, 0.4))
    b.face_out([(x + s * 0.16 * k, y - 0.06 * k, z + 1.02 * k), (x + s * 0.16 * k, y + 0.06 * k, z + 1.02 * k), (x - s * 0.44 * k, y + 0.06 * k, z + 0.80 * k), (x - s * 0.44 * k, y - 0.06 * k, z + 0.80 * k)], "cloth", (0.0, 0.0, 1.0))


def trophy(b, x, y, z, k, s):
    """A side pillar's trophy: a leaning oval shield before three furled flags of different heights, a
    helmet and a gun at its feet. `s`: the side of the gate it stands on; the two mirror each other."""
    for foot, lean, up, back, reach in ((-0.10, -1.05, 1.85, 0.10, -1.0), (0.0, 0.42, 2.45, 0.38, 0.8), (0.10, 1.15, 1.80, 0.10, 1.05)):
        b.draped((x + s * foot * k, y + (0.1 + back) * k, z + 0.1 * k), (x + s * lean * k, y + back * k, z + up * k), (x + s * reach * k, y + (back - 0.1) * k, z + 0.25 * k), "cloth", deep=0.13 * k)
    b.box(x - 0.70 * k, x + 0.70 * k, y - 0.40 * k, y + 0.60 * k, z, z + 0.30 * k, "cloth", "cloth")
    b.shield((x - s * 0.12 * k, y - 0.46 * k, z + 0.70 * k), 0.98 * k, 1.22 * k, "arms", bulge=0.16, sides=10)
    helmet(b, x + s * 0.62 * k, y - 0.42 * k, z + 0.10 * k, 0.62 * k, 6, turn=s)
    b.barrel((x - s * 0.35 * k, y - 0.40 * k, z + 0.20 * k), (x - s * 1.05 * k, y - 0.62 * k, z + 0.12 * k), 0.16 * k, "barrel")


def crown(b, x, y, z):
    """The central group: a cuirass with broad shoulders under a helmet in profile, the shield before it,
    furled flags fanned low to both sides, drums and guns below."""
    b.turned(x, y, [(0.86, z), (0.80, z + 0.55), (0.84, z + 1.0), (0.66, z + 1.36), (0.22, z + 1.56)], 8, "carved")
    for t in (-1, 1):                       # the shoulder pieces and the cloth that falls from them
        b.furled((x + t * 0.62, y + 0.05, z + 1.52), (x + t * 1.30, y - 0.1, z + 0.15), 0.42, "cloth")
    helmet(b, x, y, z + 1.42, 1.12, 8)
    b.shield((x, y - 0.92, z + 0.60), 1.0, 1.2, "arms", bulge=0.2, sides=10)
    for t in (-1, 1):
        for lean, up, back, reach, low in ((2.95, 1.75, 0.0, 2.35, 0.25), (2.05, 2.75, 0.4, 1.75, 0.95)):
            b.draped((x + t * 0.35, y + 0.1 + back, z + 0.30), (x + t * lean, y + back, z + up), (x + t * reach, y + back - 0.1, z + low), "cloth")
        b.barrel((x + t * 0.5, y - 0.65, z + 0.22), (x + t * 2.05, y - 0.85, z + 0.22), 0.22, "barrel")
        b.barrel((x + t * 1.35, y - 0.05, z + 0.38), (x + t * 1.35, y - 0.95, z + 0.38), 0.38, "barrel", 8)


# --------------------------------------------------------------------------------------------------
# Ermita de San Antonio de la Florida

def chapel(texture=512, dome=16):
    b = Mason(texture)
    b.region("front", 7.8, 10.0)          # the giant pilasters, the door and the window over it
    b.region("wing_front", 8.2, 4.5)      # a door with its oculus, a window, the corner's quoins
    b.region("wing_side", 13.6, 4.5)      # five windows
    b.region("body", 8.8, 5.6)            # the tall body above the low roofs, an arched window
    b.region("entab", 9.0, 1.8)           # the main cornice's profile, unrolled
    b.region("stone", 4.0, 1.1)           # small mouldings
    b.region("hood", 3.1, 0.75)           # the curved hood over the door
    b.region("tympanum", 8.2, 1.4)
    b.region("tiles", 13.8, 6.8)
    b.region("lead", 3.13, 4.0)           # two ribs of the dome
    b.region("leadroof", 7.0, 4.0)
    b.region("drum", 3.13, 1.1)
    b.region("lantern", 1.08, 2.7)        # one of its eight sides
    b.region("cap", 1.6, 2.1)
    b.region("turret", 1.5, 2.3)
    b.region("reveal", 0.6, 3.4)
    b.pack()

    A, YB = 3.9, 2.6                      # the front arm: half its width, where the body starts
    EZ, CZ = 10.0, 10.7                   # under and over the main cornice
    # the front, its door and window recessed
    b.wall((-A, 0.0, 0.0), (1.0, 0.0, 0.0), 2 * A, EZ, "front", [(A - 1.0, 0.0, A + 1.0, 3.35), (A - 0.65, 5.7, A + 0.65, 7.9)], depth=0.35)
    for s in (-1, 1):
        b.face_out([(s * A, 0.0, 0.0), (s * A, YB, 0.0), (s * A, YB, EZ), (s * A, 0.0, EZ)], "front", (float(s), 0.0, 0.0))
        for x0, x1 in ((A - 1.35, A + 0.12), (A - 2.35, A - 1.55)):      # giant pilasters, a hand proud
            a, c = sorted((s * x0, s * x1))
            b.box(a, c, -0.14, 0.0, 0.0, EZ, "front", "stone", skip=("+y", "top"))
    b.box(-1.55, 1.55, -0.55, 0.0, 0.0, 0.18, "stone", "stone", skip=("+y",))
    # the segmental hood over the door
    hood = [(-1.55 + 3.1 * i / 6, 3.75 + 0.75 * math.sin(math.pi * i / 6)) for i in range(7)]
    b.face_out([(x, -0.3, z) for x, z in hood], "hood", (0.0, -1.0, 0.0))
    for (x0, zz0), (x1, zz1) in zip(hood, hood[1:]):
        b.face_out([(x0, -0.3, zz0), (x1, -0.3, zz1), (x1, 0.0, zz1), (x0, 0.0, zz0)], "stone", (0.0, 0.0, 1.0))
    b.face_out([(-1.55, -0.3, 3.75), (1.55, -0.3, 3.75), (1.55, 0.0, 3.75), (-1.55, 0.0, 3.75)], "stone", (0.0, 0.0, -1.0))
    # the tall body, its corners cut
    B, YE, c = 6.7, 14.2, 1.5
    plan = [(A, YB), (B - c, YB), (B, YB + c), (B, YE - c), (B - c, YE), (-B + c, YE), (-B, YE - c), (-B, YB + c), (-B + c, YB), (-A, YB)]
    for (ax, ay), (bx, by) in zip(plan, plan[1:]):
        L = math.hypot(bx - ax, by - ay)
        b.facing([(ax, ay, 4.4), (bx, by, 4.4), (bx, by, EZ), (ax, ay, EZ)], [(0, 0), (min(L, 8.8), 0), (min(L, 8.8), EZ - 4.4), (0, EZ - 4.4)], "body",
                 (by - ay, ax - bx, 0.0))
    # one cornice round everything
    ring = [(-A, 0.0), (A, 0.0)] + plan[0:]
    b.sweep(ring, [(0.0, EZ - 0.75), (0.1, EZ - 0.7), (0.1, EZ), (0.5, EZ + 0.38), (0.5, EZ + 0.56), (0.58, CZ)], "entab")
    b.pediment(-A - 0.58, A + 0.58, -0.58, YB + 2.6, CZ, 1.75, "tympanum", "stone", "leadroof", proud=0.6, thick=0.38, back=False)
    # the lead roof up to the drum
    dc = (0.0, 8.2)
    R, zr = 3.95, 11.9
    rim = [(x * 1.075, dc[1] + (y - dc[1]) * 1.1) for x, y in plan]
    hub = []
    for x, y in rim:
        a = math.atan2(y - dc[1], x - dc[0])
        hub.append((dc[0] + R * math.cos(a), dc[1] + R * math.sin(a)))
    for i in range(len(rim)):
        j = (i + 1) % len(rim)
        b.face_out([(*rim[i], CZ), (*rim[j], CZ), (*hub[j], zr), (*hub[i], zr)], "leadroof", (rim[i][0] + rim[j][0], rim[i][1] + rim[j][1] - 2 * dc[1], 6.0))
    # drum, dome, lantern, ball and cross
    ph = math.pi / dome
    b.turned(*dc, [(3.75, 11.2), (3.75, 12.1), (4.0, 12.25)], dome, "drum", phase=ph, repeat=2)
    b.turned(*dc, [(4.0, 12.25), (3.75, 13.2), (3.0, 14.25), (1.9, 14.95), (1.25, 15.16)], dome, "lead", phase=ph, repeat=2)
    b.turned(*dc, [(1.35, 15.1), (1.35, 15.35), (1.08, 15.4), (1.08, 17.4), (1.4, 17.65), (1.4, 17.87)], 8, "lantern", phase=math.pi / 8, smooth=False, repeat=1)
    b.turned(*dc, [(1.4, 17.87), (0.95, 18.5), (0.2, 18.95), (0.2, 19.1), (0.32, 19.3), (0.0, 19.55)], 8, "cap", phase=math.pi / 8, repeat=2)
    b.box(dc[0] - 0.05, dc[0] + 0.05, dc[1] - 0.05, dc[1] + 0.05, 19.45, 20.8, "cap", "cap")
    b.box(dc[0] - 0.4, dc[0] + 0.4, dc[1] - 0.05, dc[1] + 0.05, 20.2, 20.32, "cap", "cap")
    # the bell turrets
    for s in (-1, 1):
        x, y = s * 5.4, 9.6
        b.box(x - 0.75, x + 0.75, y - 0.65, y + 0.65, 10.9, 13.2, "turret", "turret", skip=("top",))
        b.sweep([(x - 0.75, y - 0.65), (x + 0.75, y - 0.65), (x + 0.75, y + 0.65), (x - 0.75, y + 0.65)],
                [(0.0, 13.1), (0.18, 13.25), (0.18, 13.38), (0.0, 13.4)], "stone")
        b.pyramid(x - 0.75, x + 0.75, y - 0.65, y + 0.65, 13.4, 0.35, "leadroof")
        b.turned(x, y, [(0.14, 13.6), (0.2, 13.85), (0.0, 14.2)], 5, "stone")
    # the low wings: front, flanks, back, and one tiled roof leaning on the body
    WX, WY0, WY1, W = 12.1, 1.6, 15.2, 4.5
    for s in (-1, 1):
        o = (A, WY0, 0.0) if s > 0 else (-WX, WY0, 0.0)
        L = WX - A
        if s > 0:
            holes = [(1.35, 0.0, 2.45, 2.5), (4.6, 1.0, 5.7, 3.2)]
        else:
            holes = [(L - 2.45, 0.0, L - 1.35, 2.5), (L - 5.7, 1.0, L - 4.6, 3.2)]
        at = len(b.faces)
        b.wall(o, (1.0, 0.0, 0.0), L, W, "wing_front", holes, depth=0.3)
        if s < 0:                          # one drawing for both: the left wing wears it mirrored
            for f in b.faces[at:]:
                if f.region == "wing_front":
                    f.uvs = [(L - u, v) for u, v in f.uvs]
        D = WY1 - WY0
        side = [(1.2 + 2.6 * i, 1.0, 2.3 + 2.6 * i, 3.2) for i in range(5)]
        if s > 0:
            b.wall((WX, WY0, 0.0), (0.0, 1.0, 0.0), D, W, "wing_side", side, depth=0.3)
        else:
            b.wall((-WX, WY1, 0.0), (0.0, -1.0, 0.0), D, W, "wing_side", side, depth=0.3)
    for x in (WX, 0.0):
        b.flat_wall((x, WY1, 0.0), (-1.0, 0.0, 0.0), WX, W, "wing_side")
    eave = [(-A, WY0), (-WX, WY0), (-WX, WY1), (WX, WY1), (WX, WY0), (A, WY0)][::-1]
    b.sweep(eave, [(0.0, W - 0.3), (0.12, W - 0.25), (0.42, W - 0.02), (0.42, W + 0.1)], "stone", closed=False)
    ex, y0, y1, ze = WX + 0.42, WY0 - 0.42, WY1 + 0.42, W + 0.1
    pitch = 0.6
    up = lambda d: ze + pitch * d  # noqa: E731
    d = ex - B
    for s in (-1, 1):
        b.face_out([(s * A, y0, ze), (s * ex, y0, ze), (s * B, y0 + d, up(d)), (s * B, YB + c, up(YB + c - y0)), (s * (B - c), YB, up(YB - y0)), (s * A, YB, up(YB - y0))],
                   "tiles", (0.0, -pitch, 1.0), anchor=(min(s * A, s * ex), y0, ze))
        b.face_out([(s * ex, y0, ze), (s * ex, y1, ze), (s * B, y1 - d, up(d)), (s * B, y0 + d, up(d))], "tiles", (s * pitch, 0.0, 1.0),
                   anchor=(s * ex, y0 if s > 0 else y1, ze))
    b.face_out([(-ex, y1, ze), (ex, y1, ze), (B, y1 - d, up(d)), (B - c, YE, up(y1 - YE)), (-B + c, YE, up(y1 - YE)), (-B, y1 - d, up(d))], "tiles", (0.0, pitch, 1.0))
    return fitted(b.finish(None, {}, {}, []))


# --------------------------------------------------------------------------------------------------
# Estacion del Norte (Principe Pio), its front of 1926-28

def station(texture=512, arch=12, dome=12, bay=4.4):
    """The station's front, drawn in along its length: one group of windows between each tower and the
    middle entrance instead of two."""
    b = Mason(texture)
    CW, BAY, TX, TA, TY = 5.3, bay, 8.2 + bay, 3.9, 2.4     # half the middle, a bay, a tower's axis, apothem, depth
    side = 2 * TA * math.tan(math.pi / 8)
    ua, us = 2.65, 2 * 2.65 * math.tan(math.pi / 8)
    b.region("bay", BAY, 10.6)            # the ground floor's gate, the three tall windows
    b.region("middle", 7.9, 10.6)         # three doors, three arched windows, the name
    b.region("pier", 1.4, 10.6)
    b.region("tower", side, 10.6)
    b.region("entab", 8.0, 1.75)          # frieze and cornice, unrolled
    b.region("parapet", 4.4, 1.1)
    b.region("block", 1.4, 2.6)           # the piers' heads above the cornice
    b.region("lunette", 6.4, 3.2)        # the glass under the great arch
    b.region("clock", 1.8, 1.8)
    b.region("arch", 8.0, 0.85)           # the great arch's face, unrolled twice
    b.region("stone", 4.0, 1.2)
    b.region("shield", 1.0, 1.3)
    b.region("slate", 6.9, 6.4)
    b.region("zinc", 2.6, 4.2)           # two ribs of the domes
    b.region("drum_a", us, 4.4)           # three windows
    b.region("drum_b", us, 4.4)           # one arched window
    b.region("cap", 1.2, 1.6)
    b.region("canopy", 3.9, 2.0)
    b.region("rust", 2.0, 0.4)
    b.region("marble", 0.7, 4.6)
    b.region("reveal", 0.5, 4.6)
    b.pack()
    Z0, Z1, ZP = 10.6, 11.95, 12.95       # under and over the cornice, the parapet's top

    for s in (-1, 1):
        # a bay: the gate below, the windows above
        o = (CW, 0.0, 0.0) if s > 0 else (-CW - BAY, 0.0, 0.0)
        b.wall(o, (1.0, 0.0, 0.0), BAY, Z0, "bay", [(0.5, 0.0, BAY - 0.5, 3.9), (0.65, 5.35, BAY - 0.65, 9.75)], depth=0.35)
        # the piers of the middle, a hand proud, and their heads
        x0, x1 = sorted((s * (CW - 1.35), s * CW))
        b.box(x0, x1, -0.5, 0.1, 0.0, Z0, "pier", "stone", skip=("+y", "top"))
        b.box(x0 + 0.05, x1 - 0.05, -0.45, 0.75, ZP - 1.0, 14.35, "block", "stone")
        b.sweep([(x0 + 0.05, -0.45), (x1 - 0.05, -0.45), (x1 - 0.05, 0.75), (x0 + 0.05, 0.75)], [(0.0, 13.75), (0.14, 13.85), (0.14, 14.05), (0.0, 14.15)], "stone")
        # parapet over the bay
        x0, x1 = sorted((s * CW, s * (CW + BAY)))
        b.box(x0, x1, 0.05, 0.4, Z1, ZP - 0.02, "parapet", "stone", skip=("-x", "+x"))   # a hair under the towers' tops, which it runs into
        # the cornice's top before it, open from a high camera; a hair under its neighbours', which it meets
        b.face_out([(x0, -0.6, Z1 - 0.02), (x1, -0.6, Z1 - 0.02), (x1, 0.1, Z1 - 0.02), (x0, 0.1, Z1 - 0.02)], "stone", (0.0, 0.0, 1.0))
    # the middle
    M = CW - 1.35
    b.wall((-M, -0.1, 0.0), (1.0, 0.0, 0.0), 2 * M, Z0, "middle",
           [(M + c - 0.8, 0.0, M + c + 0.8, 3.7) for c in (-2.5, 0.0, 2.5)], depth=0.35)
    for x in (-3.68, -1.46, -1.04, 1.04, 1.46, 3.68):       # the red marble columns
        b.turned(x, -0.1, [(0.21, 5.2), (0.18, 9.3), (0.27, 9.55)], 4, "marble", t0=math.pi, t1=2 * math.pi)
    # frieze and cornice, from tower to tower
    plan = [(-CW - BAY, 0.0), (-CW, 0.0), (-CW, -0.5), (CW, -0.5), (CW, 0.0), (CW + BAY, 0.0)]
    prof = [(0.0, Z0), (0.1, Z0 + 0.06), (0.1, Z0 + 0.62), (0.5, Z0 + 0.92), (0.5, Z0 + 1.15), (0.6, Z1)]
    b.sweep(plan, prof, "entab", closed=False)
    b.face_out([(-CW, -0.5, Z0), (CW, -0.5, Z0), (CW, 0.0, Z0), (-CW, 0.0, Z0)], "stone", (0.0, 0.0, -1.0))
    b.face_out([(-CW - 0.6, -1.1, Z1), (CW + 0.6, -1.1, Z1), (CW + 0.6, 0.4, Z1), (-CW - 0.6, 0.4, Z1)], "stone", (0.0, 0.0, 1.0))
    # the great arch: its face, its inside, its back running into the roof, the glass and the clock
    RO, RI, ZC, YF = 4.0, 3.2, 12.35, -0.55
    b.box(-RO, RO, YF, 0.4, Z1, ZC, "parapet", "stone", skip=("+y", "top"))
    P = lambda r, i, y: (-r * math.cos(math.pi * i / arch), y, ZC + r * math.sin(math.pi * i / arch))  # noqa: E731
    for i in range(arch):
        k = i % (arch // 2)
        w = b.atlas["arch"].world_w / (arch // 2)
        uv = [(k * w, 0.0), ((k + 1) * w, 0.0), ((k + 1) * w, RO - RI), (k * w, RO - RI)]
        am = math.pi * (i + 0.5) / arch
        out = (-math.cos(am), 0.0, math.sin(am))
        b.facing([P(RI, i, YF), P(RI, i + 1, YF), P(RO, i + 1, YF), P(RO, i, YF)], uv, "arch", (0.0, -1.0, 0.0))
        b.face_out([P(RO, i, YF), P(RO, i + 1, YF), P(RO, i + 1, 3.6), P(RO, i, 3.6)], "stone", out)
        b.face_out([P(RI, i, YF), P(RI, i + 1, YF), P(RI, i + 1, -0.05), P(RI, i, -0.05)], "stone", (-out[0], 0.0, -out[2]))
        tri = [(0.0, -0.05, ZC), P(RI, i, -0.05), P(RI, i + 1, -0.05)]
        b.facing(tri, [(q[0] + RI, q[2] - ZC) for q in tri], "lunette", (0.0, -1.0, 0.0))
    cz = ZC + 1.35
    ring = [(0.9 * math.cos(math.pi * i / 5), -0.45, cz + 0.9 * math.sin(math.pi * i / 5)) for i in range(10)]
    b.facing(ring, [(q[0] + 0.9, q[2] - cz + 0.9) for q in ring], "clock", (0.0, -1.0, 0.0))
    for p, q in zip(ring, ring[1:] + ring[:1]):
        b.face_out([p, q, (q[0], -0.05, q[2]), (p[0], -0.05, p[2])], "stone", ((p[0] + q[0]) / 2, 0.0, (p[2] + q[2]) / 2 - cz))
    b.box(-0.5, 0.5, YF - 0.25, 0.3, 15.8, 17.0, "shield", "stone", skip=("+y",))
    b.box(-0.05, 0.05, 0.0, 0.1, 16.9, 20.4, "rust", "rust")
    # canopies of iron and glass, seen from both sides
    for x0, x1, d in ((-CW - BAY + 0.3, -CW - 0.3, 1.9), (-3.85, 0.0, 2.1), (0.0, 3.85, 2.1), (CW + 0.3, CW + BAY - 0.3, 1.9)):
        y0 = -0.1 if abs(x0 + x1) < 9 else 0.0
        q = [(x0, y0 - d, 4.75), (x1, y0 - d, 4.75), (x1, y0, 4.45), (x0, y0, 4.45)]
        b.face_out(q, "canopy", (0.0, 0.0, 1.0))
        b.face_out(q, "canopy", (0.0, 0.0, -1.0))
        b.face_out([(x0, y0 - d, 4.6), (x1, y0 - d, 4.6), (x1, y0 - d, 4.95), (x0, y0 - d, 4.95)], "rust", (0.0, -1.0, 0.0))
    # the roof: a slate vault between the towers
    vault = [(0.4, 12.6), (1.4, 14.2), (2.9, 15.5), (4.9, 16.1), (6.9, 15.5), (8.4, 14.2), (9.4, 12.0)]
    XR = CW + BAY + 0.6
    steps = [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(vault, vault[1:])]
    for j, ((ya, za), (yb, zb)) in enumerate(zip(vault, vault[1:])):
        va, vb = (sum(steps[:j]), sum(steps[:j + 1])) if j < 3 else (sum(steps[j:]), sum(steps[j + 1:]))
        for i in range(3):
            x0, x1 = -XR + i * 2 * XR / 3, -XR + (i + 1) * 2 * XR / 3
            b.facing([(x0, ya, za), (x1, ya, za), (x1, yb, zb), (x0, yb, zb)], [(0, va), (x1 - x0, va), (x1 - x0, vb), (0, vb)], "slate", (0.0, za - zb, yb - ya), True)
    for s in (-1, 1):
        b.face_out([(s * XR, y, z) for y, z in vault], "slate", (float(s), 0.0, 0.0))
        for i in range(2):
            b.flat_wall((s * (i + 1) * (CW + BAY) / 2 if s > 0 else -i * (CW + BAY) / 2, 9.4, 0.0), (-1.0, 0.0, 0.0), BAY, Z0, "bay")
    # the towers
    R, RU = TA / math.cos(math.pi / 8), ua / math.cos(math.pi / 8)
    oct_ = lambda cx, cy, r: [(cx + r * math.cos(math.pi / 8 + math.pi * i / 4), cy + r * math.sin(math.pi / 8 + math.pi * i / 4)) for i in range(8)]  # noqa: E731
    for s in (-1, 1):
        cx, cy = s * TX, TY
        b.ring(cx, cy, R, 0.0, Z0, 8, "tower", per_face=True, phase=math.pi / 8)
        b.sweep(oct_(cx, cy, R), [prof[0], prof[1], prof[2], prof[3], prof[5]], "entab")
        b.disc(cx, cy, R + 0.6 / math.cos(math.pi / 8), Z1, 8, "stone", phase=math.pi / 8)      # the cornice's top, seen from above
        b.ring(cx, cy, R - 0.1, Z1, ZP, 8, "parapet", per_face=True, phase=math.pi / 8)
        b.disc(cx, cy, R - 0.1, ZP, 8, "stone", phase=math.pi / 8)
        top = oct_(cx, cy, RU)
        for i in range(8):
            (ax, ay), (bx, by) = top[i], top[(i + 1) % 8]
            name = "drum_a" if i % 2 else "drum_b"
            nrm = (by - ay, ax - bx, 0.0)
            b.facing([(ax, ay, ZP), (bx, by, ZP), (bx, by, 17.2), (ax, ay, 17.2)], [(0, 0), (us, 0), (us, 4.25), (0, 4.25)], name, nrm)
            if i % 2:                                       # a small pediment over the three windows
                n = kit._norm(nrm)
                e = [(ax + n[0] * 0.38, ay + n[1] * 0.38), (bx + n[0] * 0.38, by + n[1] * 0.38)]
                mx, my = (e[0][0] + e[1][0]) / 2, (e[0][1] + e[1][1]) / 2
                b.face_out([(*e[0], 17.65), (*e[1], 17.65), (mx, my, 18.4)], "stone", nrm)
                for q in e:
                    back = [(x - n[0] * 0.9, y - n[1] * 0.9) for x, y in ((mx, my), q)]
                    b.face_out([(*q, 17.65), (mx, my, 18.4), (*back[0], 18.4), (*back[1], 17.65)], "stone", ((q[0] - mx) * 0.4, (q[1] - my) * 0.4, 1.0))
            else:
                px, py = (ax + bx) / 2, (ay + by) / 2
                b.turned(cx + (px - cx) * 1.02, cy + (py - cy) * 1.02, [(0.26, 17.6), (0.3, 18.1), (0.0, 18.75)], 4, "stone")
        b.sweep(top, [(0.0, 17.1), (0.4, 17.4), (0.4, 17.6), (-0.1, 17.75)], "stone")
        b.disc(cx, cy, RU - 0.05, 17.74, 8, "stone", phase=math.pi / 8)      # the floor round the dome, seen from the higher cameras
        b.turned(cx, cy, [(2.42, 17.7), (2.4, 18.4), (2.05, 19.6), (1.36, 20.5), (0.6, 20.9)], dome, "zinc", phase=math.pi / dome, repeat=2)
        b.turned(cx, cy, [(0.58, 20.85), (0.58, 21.7), (0.76, 21.8), (0.0, 22.35)], 6, "cap", repeat=2)
        b.box(cx - 0.05, cx + 0.05, cy - 0.05, cy + 0.05, 22.1, 23.4, "rust", "rust")
    return fitted(b.finish(None, {}, {}, []))


def station_side(texture=512, links=2, span=7):
    """The station's long side, drawn in: the red middle with its clock between two short lower wings of
    `links` bays; the middle has `span` of them. It faces -Y, its middle at the origin; `dims["length"]` is what it takes along X."""
    b = Mason(texture)
    BAY, PIL, H, HL = 2.85, 0.85, 8.2, 7.4             # a bay, a pilaster, the walls of the middle and the wings
    b.region("bay", BAY, H)
    b.region("pilaster", PIL, H)
    b.region("crest", 7.8, 5.0)           # the clock, its scrolls and the name
    b.region("entab", 6.0, 1.4)
    b.region("attic", 4.0, 0.8)
    b.region("dormer", 1.6, 2.1)
    b.region("tiles", 6.0, 4.4)
    b.region("stone", 4.0, 1.0)
    b.region("zinc", 3.0, 0.4)
    b.region("canopy", 2.85, 1.6)
    b.pack()
    M = span / 2 * BAY + 2 * PIL          # half the middle
    D, DL = 8.6, 7.6                      # depths
    L = M + links * BAY

    def bays(x, n, y, height, way=1.0):
        for i in range(n):
            b.facing([(x + way * i * BAY, y, 0.0), (x + way * (i + 1) * BAY, y, 0.0), (x + way * (i + 1) * BAY, y, height), (x + way * i * BAY, y, height)],
                     [(0, 0), (BAY, 0), (BAY, height), (0, height)], "bay", (0.0, -way, 0.0))

    # the middle: a bay between two pilasters at each end, five between them
    bays(-(span / 2 - 1) * BAY, span - 2, 0.0, H)
    for s in (-1, 1):
        bays(s * ((span - 1) / 2 * BAY + PIL) - BAY / 2, 1, 0.0, H)
        for c in ((span / 2 - 1) * BAY + PIL / 2, M - PIL / 2):
            b.box(s * c - PIL / 2, s * c + PIL / 2, -0.18, 0.05, 0.0, H, "pilaster", "stone", skip=("+y", "top"))
        # its flank over the lower wing, and the whole of it behind
        if links:
            b.face_out([(s * M, 0.0, HL), (s * M, D, HL), (s * M, D, H), (s * M, 0.0, H)], "stone", (float(s), 0.0, 0.0))
            continue
        for i in range(2):                  # with no wing, two bays between two pilasters
            y = D / 2 + (i - 1) * BAY
            b.facing([(s * M, y, 0.0), (s * M, y + BAY, 0.0), (s * M, y + BAY, H), (s * M, y, H)],
                     [(0, 0), (BAY, 0), (BAY, H), (0, H)] if s > 0 else [(BAY, 0), (0, 0), (0, H), (BAY, H)], "bay", (float(s), 0.0, 0.0))
        for y0, y1 in ((-0.18, D / 2 - BAY), (D / 2 + BAY, D)):
            b.box(min(s * M, s * (M + 0.12)), max(s * M, s * (M + 0.12)), y0, y1, 0.0, H, "pilaster", "stone", skip=("top", "-x" if s > 0 else "+x"))
    bays(span / 2 * BAY, span, D, H, -1.0)
    ring = [(-M, -0.18), (M, -0.18), (M, D), (-M, D)]
    b.sweep(ring, [(0.0, H), (0.1, H + 0.1), (0.1, H + 0.55), (0.42, H + 0.85), (0.42, H + 1.05), (0.5, H + 1.3)], "entab")
    Z = H + 1.3
    b.sweep(ring, [(0.5, Z), (0.0, Z), (0.0, Z + 0.7), (-0.35, Z + 0.7)], "attic")
    # the steep roof and its low top
    foot, brow, ridge = Z + 0.35, Z + 2.75, Z + 3.7
    a = [(-M + 0.3, 0.2), (M - 0.3, 0.2), (M - 0.3, D - 0.3), (-M + 0.3, D - 0.3)]
    c = [(-M + 1.15, 1.05), (M - 1.15, 1.05), (M - 1.15, D - 1.15), (-M + 1.15, D - 1.15)]
    for i in range(4):
        j = (i + 1) % 4
        n = ((a[j][1] - a[i][1]), (a[i][0] - a[j][0]), 1.0)
        steps = 4 if i % 2 == 0 else 1
        for q in range(steps):
            f, g = q / steps, (q + 1) / steps
            at = lambda p, k, z: (p[i][0] + (p[j][0] - p[i][0]) * k, p[i][1] + (p[j][1] - p[i][1]) * k, z)  # noqa: E731,B023
            b.face_out([at(a, f, foot), at(a, g, foot), at(c, g, brow), at(c, f, brow)], "tiles", n)
    b.sweep(c, [(-0.05, brow - 0.12), (0.16, brow - 0.05), (0.12, brow + 0.14), (-0.1, brow + 0.16)], "zinc")
    mid, X0 = D / 2, M - 1.15 - (D / 2 - 1.05)
    for s in (-1, 1):
        for q in range(3):
            x0, x1 = -M + 1.15 + (2 * M - 2.3) * q / 3, -M + 1.15 + (2 * M - 2.3) * (q + 1) / 3
            t0, t1 = max(-X0, min(X0, x0)), max(-X0, min(X0, x1))
            y = 1.05 if s < 0 else D - 1.15
            b.face_out([(x0, y, brow + 0.1), (x1, y, brow + 0.1), (t1, mid, ridge), (t0, mid, ridge)], "tiles", (0.0, float(s), 1.5))
        x = s * (M - 1.15)
        b.face_out([(x, 1.05, brow + 0.1), (x, D - 1.15, brow + 0.1), (s * X0, mid, ridge)], "tiles", (float(s), 0.0, 1.5))
    # dormers on each side of the clock, as many as there is room for
    front = [(-0.72, 0.0), (0.72, 0.0), (0.72, 1.25), (0.5, 1.75), (0.0, 1.98), (-0.5, 1.75), (-0.72, 1.25)]
    for x in (-M + 2.2, M - 2.2) if span < 7 else (-M + 2.2, -2.0 * BAY, 2.0 * BAY, M - 2.2):
        z = Z + 0.6
        b.facing([(x + u, 0.15, z + v) for u, v in front], [(u + 0.8, v) for u, v in front], "dormer", (0.0, -1.0, 0.0))
        for (u0, v0), (u1, v1) in zip(front[1:], front[2:] + front[:1]):
            b.face_out([(x + u0, 0.15, z + v0), (x + u1, 0.15, z + v1), (x + u1, 1.3, z + v1), (x + u0, 1.3, z + v0)], "stone", (v1 - v0, 0.0, u0 - u1))
    # the clock's crest
    half = [(3.8, 0.0), (3.8, 1.15), (3.1, 1.15), (2.95, 1.55), (2.35, 1.75), (2.2, 3.05), (2.45, 3.15), (1.7, 3.75), (0.75, 4.0), (0.6, 4.65)]
    line = [*half, (0.0, 4.9), *[(-u, v) for u, v in reversed(half)]]
    b.facing([(u, -0.36, Z + v) for u, v in line], [(u + 3.9, v) for u, v in line], "crest", (0.0, -1.0, 0.0))
    for (u0, v0), (u1, v1) in zip(line, line[1:]):
        b.face_out([(u0, -0.36, Z + v0), (u1, -0.36, Z + v1), (u1, 0.75, Z + v1), (u0, 0.75, Z + v0)], "stone", (v1 - v0, 0.0, u0 - u1))
    # the lower wings: their walls, eaves, iron canopy and tiled roofs
    for s in (-1, 1) if links else ():
        x0, x1 = sorted((s * M, s * L))
        bays(x0, links, 0.35, HL)
        bays(x1, links, DL, HL, -1.0)
        for i in range(2):                  # the end
            y = (DL + 0.35) / 2 + (i - 1) * BAY
            b.facing([(s * L, y, 0.0), (s * L, y + BAY, 0.0), (s * L, y + BAY, HL), (s * L, y, HL)],
                     [(0, 0), (BAY, 0), (BAY, HL), (0, HL)] if s > 0 else [(BAY, 0), (0, 0), (0, HL), (BAY, HL)], "bay", (float(s), 0.0, 0.0))
        for y0, y1 in ((0.35, (DL + 0.35) / 2 - BAY), ((DL + 0.35) / 2 + BAY, DL)):
            b.box(min(s * L, s * (L + 0.12)), max(s * L, s * (L + 0.12)), y0 - 0.12, y1, 0.0, HL, "pilaster", "stone", skip=("top", "-x" if s > 0 else "+x"))
        plan = [(s * M, 0.35), (s * L, 0.35), (s * L, DL), (s * M, DL)]
        if s < 0:
            plan.reverse()
        b.sweep(plan, [(0.0, HL), (0.1, HL + 0.08), (0.1, HL + 0.5), (0.42, HL + 0.85), (0.5, HL + 1.2), (0.0, HL + 1.25)], "entab", closed=False)
        e, top, my = HL + 1.2, HL + 2.75, (DL + 0.35) / 2
        xi, xo = s * (M - 0.1), s * (L + 0.45)
        xr = s * (L - 2.9)
        for y, n in ((-0.1, -1.0), (DL + 0.45, 1.0)):
            b.face_out([(xi, y, e), (xo, y, e), (xr, my, top), (xi, my, top)], "tiles", (0.0, n, 2.0))
        b.face_out([(xo, -0.1, e), (xo, DL + 0.45, e), (xr, my, top)], "tiles", (float(s), 0.0, 1.0))
        for i in range(links):
            q = [(x0 + i * BAY + 0.05, -1.35, 4.35), (x0 + (i + 1) * BAY - 0.05, -1.35, 4.35), (x0 + (i + 1) * BAY - 0.05, 0.35, 4.05), (x0 + i * BAY + 0.05, 0.35, 4.05)]
            b.face_out(q, "canopy", (0.0, 0.0, 1.0))
            b.face_out(q, "canopy", (0.0, 0.0, -1.0))
            b.face_out([(q[0][0], -1.35, 4.2), (q[1][0], -1.35, 4.2), (q[1][0], -1.35, 4.5), (q[0][0], -1.35, 4.5)], "zinc", (0.0, -1.0, 0.0))
    return fitted(b.finish(None, {}, {"length": 2 * L}, []))


# --------------------------------------------------------------------------------------------------
# Palacio Real, compact, and the stairs of its terrace

# half the outline of the royal arms, metres from the middle and up: the scrolls, a waist, the flags, the crown
ARMS = [(3.3, 0.0), (3.3, 0.5), (2.8, 0.9), (2.3, 1.45), (2.6, 2.5), (1.95, 3.0), (1.5, 3.4), (0.85, 3.4), (0.7, 3.85)]


def palace(texture=512, dome=12, wings=(4, 2)):
    """The Royal Palace drawn in: a block round its court without the parade ground. The river front faces
    -Y, the main front with the clock +X, the chapel's dome stands over the -X side. Corner blocks of two
    bays and a middle of three come forward in every front, `wings` bays between them; every bay keeps its
    size, there are only fewer. The plain back (+Y) is a wall."""
    b = Mason(texture)
    BAY, M, P = 4.0, 0.9, 0.9             # a bay, the margin of a block, how far the blocks come forward
    Z1, Z2, Z3 = 9.0, 18.4, 20.2          # the ledge the columns stand on, their top, the entablature's
    TOP, ROOF = Z3 + 1.6, Z3 + 0.1
    b.region("low", 2 * BAY, Z1)          # two bays, weathered each in its way, below the ledge and over it
    b.region("high", 2 * BAY, Z2 - Z1)
    b.region("portal", BAY, Z1)
    b.region("edge", M, Z2)
    b.region("column", 2.1, Z2 - Z1)
    b.region("entab", 9.0, 2.5)
    b.region("rail", 14.0, 1.6)
    b.region("arms", 7.0, 4.2)
    b.region("clock", 8.2, 4.8)
    b.region("slate", 8.0, 5.2)
    b.region("drum", 4.4, 4.0)
    b.region("ribs", 4.6, 7.4)
    b.region("lantern", 5.6, 2.6)
    b.region("stone", 4.0, 1.2)
    b.pack()
    PAV, MID = 2 * BAY + 2 * M, 3 * BAY + 2 * M
    half = [PAV + n * BAY + MID / 2 for n in wings]                    # half the river front, half the depth
    hx, hy = half
    ring = []

    def which(t):
        """Which of the two bays stands at `t` from the middle of a front: the same on both sides of it."""
        return BAY * "ABABBABA".index("B") * ("ABABBABA"[round(abs(t) / BAY) % 8] == "B")

    def front(mid, ua, h, n, crest):
        out = (ua[1], -ua[0])

        def pt(t, d, z):
            return mid[0] + ua[0] * t - out[0] * d, mid[1] + ua[1] * t - out[1] * d, z

        def strip(t0, t1, d, z0, z1, region, u0=0.0, v0=0.0):
            b.facing([pt(t0, d, z0), pt(t1, d, z0), pt(t1, d, z1), pt(t0, d, z1)],
                     [(u0, v0), (u0 + t1 - t0, v0), (u0 + t1 - t0, v0 + z1 - z0), (u0, v0 + z1 - z0)], region, (*out, 0.0))

        def flat(t0, t1, d0, d1, z, up=1.0):
            b.face_out([pt(t0, d0, z), pt(t1, d0, z), pt(t1, d1, z), pt(t0, d1, z)], "stone", (0.0, 0.0, up))

        blocks = [(-h, 2), (-MID / 2, 3), (h - PAV, 2)]
        for start, count in blocks:                       # the blocks: storey, ledge, soffit, their two flanks
            end = start + count * BAY + 2 * M
            strip(start, start + M, 0.0, 0.0, Z1, "edge")
            strip(end - M, end, 0.0, 0.0, Z1, "edge")
            for i in range(count):
                door = count == 3 and (crest == "clock" or i == 1)
                t = start + M + i * BAY
                strip(t, t + BAY, 0.0, 0.0, Z1, "portal" if door else "low", 0.0 if door else which(t + BAY / 2))
                flat(start + M + i * BAY - (M if i == 0 else 0), start + M + (i + 1) * BAY + (M if i == count - 1 else 0), 0.0, P, Z1)
                strip(t, t + BAY, P, Z1, Z2, "high", which(t + BAY / 2))
            flat(start, end, 0.0, P, Z2, -1.0)
            for t, way in ((start, -1.0), (end, 1.0)):
                if abs(t) < h - 0.01:
                    b.facing([pt(t, 0.0, 0.0), pt(t, P, 0.0), pt(t, P, Z1), pt(t, 0.0, Z1)], [(0, 0), (P, 0), (P, Z1), (0, Z1)], "edge",
                             (ua[0] * way, ua[1] * way, 0.0))
                    strip(*sorted((t, t - way * M)), P, Z1, Z2, "edge", 0.0, Z1)
            for i in range(count + 1):                    # the giant columns
                t = start + M + i * BAY
                x, y, _z = pt(t, 0.52, 0.0)
                b.box(x - 0.62, x + 0.62, y - 0.62, y + 0.62, Z1, Z1 + 0.8, "stone", "stone")
                a = math.atan2(out[1], out[0])
                b.turned(x, y, [(0.52, Z1 + 0.8), (0.46, Z2 - 1.15), (0.68, Z2)], 5, "column", t0=a - 0.66 * math.pi, t1=a + 0.66 * math.pi)
                if i in (0, count):                       # a vase on the balustrade over it
                    b.turned(x, y, [(0.30, TOP), (0.52, TOP + 0.95), (0.16, TOP + 1.3), (0.0, TOP + 1.9)], 4, "column", phase=math.pi / 4)
            strip(start, end, 0.05, Z3, TOP, "rail", 1.1)
            flat(start, end, 0.05, 0.55, TOP)
        for s in (-1, 1):
            t0, t1 = sorted((s * MID / 2, s * (h - PAV)))
            for i in range(n):
                t = t0 + i * BAY
                strip(t, t + BAY, P, 0.0, Z1, "low", which(t + BAY / 2))
                strip(t, t + BAY, P, Z1, Z2, "high", which(t + BAY / 2))
            for i in range(0, n, 2):
                strip(t0 + i * BAY, t0 + (i + 2) * BAY, P + 0.05, Z3, TOP, "rail", 2.0)
            flat(t0, t1, P + 0.05, P + 0.55, TOP)
            for t, way in ((t0, 1.0), (t1, -1.0)):
                b.face_out([pt(t, 0.05, Z3), pt(t, P + 0.05, Z3), pt(t, P + 0.05, TOP), pt(t, 0.05, TOP)], "stone", (ua[0] * way, ua[1] * way, 0.0))
        for t0, t1, d in ((-h, -h + PAV, 0.0), (-h + PAV, -MID / 2, P), (-MID / 2, MID / 2, 0.0), (MID / 2, h - PAV, P), (h - PAV, h, 0.0)):
            ring.extend([pt(t0, d, 0)[:2], pt((t0 + t1) / 2, d, 0)[:2]] + ([pt(t1, d, 0)[:2]] if t1 < h else []))
        w, top, rows = {"arms": (3.5, 4.1, ARMS),
                        "clock": (4.1, 4.7, [(3.95, 0.0), (3.95, 2.3), (2.75, 2.6), (2.5, 3.6), (1.35, 3.95), (1.0, 4.5)])}[crest]
        line = [*rows, (0.0, top), *[(-u, v) for u, v in reversed(rows)]]
        z = TOP - 0.05
        b.facing([pt(u, -0.05, z + v) for u, v in line], [(u + w, v) for u, v in line], crest, (*out, 0.0))
        b.facing([pt(u, 1.0, z + v) for u, v in line], [(u + w, v) for u, v in line], crest, (-out[0], -out[1], 0.0))
        for (u0, v0), (u1, v1) in zip(line, line[1:]):
            b.face_out([pt(u0, -0.05, z + v0), pt(u1, -0.05, z + v1), pt(u1, 1.0, z + v1), pt(u0, 1.0, z + v0)], "stone",
                       (ua[0] * (v1 - v0), ua[1] * (v1 - v0), u0 - u1))

    front((0.0, -hy), (1.0, 0.0), hx, wings[0], "arms")
    front((hx, 0.0), (0.0, 1.0), hy, wings[1], "clock")
    for i in range(8):                                    # the back: nobody sees it, it only closes the block
        x0, x1 = hx - 2 * hx * i / 8, hx - 2 * hx * (i + 1) / 8
        ring.append((x0, hy))
        for z0, z1, r in ((0.0, Z1, "low"), (Z1, Z2, "high")):
            b.facing([(x0, hy, z0), (x1, hy, z0), (x1, hy, z1), (x0, hy, z1)], [(0, 0), (2 * BAY, 0), (2 * BAY, z1 - z0), (0, z1 - z0)], r, (0.0, 1.0, 0.0))
        b.facing([(x0, hy, Z3), (x1, hy, Z3), (x1, hy, TOP), (x0, hy, TOP)], [(2, 0), (2 + x0 - x1, 0), (2 + x0 - x1, 1.6), (2, 1.6)], "rail", (0.0, 1.0, 0.0))
    front((-hx, 0.0), (0.0, -1.0), hy, wings[1], "arms")
    b.sweep(ring, [(0.0, Z2), (0.0, Z2 + 0.85), (0.16, Z2 + 1.0), (0.6, Z2 + 1.4), (0.68, Z3), (-0.1, Z3)], "entab")

    # the roofs round the court, and the court's walls
    rect = lambda d: [(-hx + d, -hy + d), (hx - d, -hy + d), (hx - d, hy - d), (-hx + d, hy - d)]  # noqa: E731
    wall, eave, court = rect(0.6), rect(2.0), rect(10.4)
    b.roof_ring(hx, hy, (2.0, 6.2, 10.4), ROOF, 2.6, "slate", (8, 6))
    for i in range(4):
        j = (i + 1) % 4
        b.face_out([(*wall[i], ROOF), (*wall[j], ROOF), (*eave[j], ROOF), (*eave[i], ROOF)], "stone", (0.0, 0.0, 1.0))
        L = math.dist(court[i], court[j])
        m = round(L / BAY)
        for k in range(m):
            p, q = ((court[i][0] + (court[j][0] - court[i][0]) * f / m, court[i][1] + (court[j][1] - court[i][1]) * f / m) for f in (k, k + 1))
            for z0, z1, r, v in ((0.0, Z1, "low", Z1), (Z1, ROOF, "high", Z2 - Z1)):
                u = BAY * (k % 2)
                b.facing([(*p, z0), (*q, z0), (*q, z1), (*p, z1)], [(u, 0), (u + BAY, 0), (u + BAY, v), (u, v)], r,
                         (court[i][1] - court[j][1], court[j][0] - court[i][0], 0.0))
    for x, y in [(sx * q, sy * (hy - 6.2)) for q in (8.0, 20.0) for sx in (-1, 1) for sy in (-1, 1)] + [(hx - 6.2, s * 9.0) for s in (-1, 1)]:
        b.box(x - 0.5, x + 0.5, y - 0.5, y + 0.5, ROOF + 2.2, ROOF + 4.3, "stone", "stone")

    # the chapel's dome
    cx, R = -hx + 6.2, 4.2
    b.box(cx - 4.9, cx + 4.9, -4.9, 4.9, ROOF, ROOF + 2.4, "stone", "stone")
    z = ROOF + 2.4
    b.turned(cx, 0.0, [(R, z), (R, z + 3.3)], dome, "drum", smooth=False, repeat=2)
    b.turned(cx, 0.0, [(R, z + 3.3), (R + 0.5, z + 3.6), (R + 0.5, z + 4.0), (R + 0.1, z + 4.1)], dome, "entab", smooth=False)
    z += 4.1
    arc = [((R + 0.1) * math.cos(a), z + 4.9 * math.sin(a)) for a in (math.radians(v) for v in (0, 20, 40, 58, 76))]
    b.turned(cx, 0.0, arc, dome, "ribs", repeat=2)
    r, z = arc[-1]
    b.turned(cx, 0.0, [(r, z), (r, z + 0.3), (0.72, z + 0.35), (0.72, z + 1.7), (1.0, z + 1.9), (0.5, z + 2.5), (0.14, z + 2.9), (0.0, z + 4.6)], 8, "lantern")
    b.attach["river"] = (0.0, -hy, 0.0)
    return fitted(b.finish({"style": "monument", "monument": "palace"}, {}, {"bays": wings}))


def palace_stairs(texture=512, modules=8, height=9.16, back=17.0, ends=(True, True), walls=()):
    """The palace's terrace wall with its two double stairs, a prop: the wall runs along X, the river is at
    -Y. In each half a flight cut into the terrace comes down to a landing over an arched door, and two
    flights go down from it along the wall, one to each side. `modules` of 4.625 m are half the wall;
    attach["wall"] is the middle of the wall's foot. `ends`: which end turns back into the hill. `walls`: more
    walls with their balustrades, each a line of (x, y, foot, top) and the side it faces (1 the right of the
    line, -1 the left): what a street that climbs beside the terrace needs. The terrace's own floor is
    the street's: dims["cuts"] says where the flights open it, dims["run"] how far back."""
    b = Mason(texture)
    U, W, R = 4.625, 3.0, 1.1             # a module, how wide a flight is, the balustrade
    H, L = height, height / 2
    HALF = modules * U
    b.region("grille", U, H)
    b.region("oval", U, H)
    b.region("portal", 2 * U, H)
    b.region("door", U, L)
    b.region("plain", 8.0, H)
    b.region("rail", 2 * U, R)
    b.region("step", U, 1.2)
    b.region("cope", 4.625, 0.5)
    b.region("paving", U, W)
    b.pack()
    CX = [(modules // 2 + 0.5) * s * U for s in (-1, 1)]
    N, RUN = 11, 7.6                      # the steps of a flight, its length
    T = 0.36                              # the balustrade's thickness

    def quad(p, uv, region, n):
        b.facing(p, uv, region, n)

    def upright(x0, x1, y, z0, z1, region, way=-1.0, u0=0.0, v0=0.0):
        w = abs(x1 - x0)
        quad([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], [(u0, v0), (u0 + w, v0), (u0 + w, v0 + z1 - z0), (u0, v0 + z1 - z0)], region, (0.0, way, 0.0))

    def rail(p, q, zp, zq, out):
        """A balustrade from p to q on a line that may slope, its outer face, its inner one and its coping."""
        d = (q[0] - p[0], q[1] - p[1])
        w = math.hypot(*d)
        inn = (-out[0] * T, -out[1] * T)
        for off, n in (((0.0, 0.0), out), (inn, (-out[0], -out[1]))):
            a, c = (p[0] + off[0], p[1] + off[1]), (q[0] + off[0], q[1] + off[1])
            quad([(*a, zp), (*c, zq), (*c, zq + R), (*a, zp + R)], [(0, 0), (w, 0), (w, R), (0, R)], "rail", (*n, 0.0))
        b.face_out([(*p, zp + R), (*q, zq + R), (q[0] + inn[0], q[1] + inn[1], zq + R), (p[0] + inn[0], p[1] + inn[1], zp + R)], "cope", (0.0, 0.0, 1.0))

    def newel(x, y, z0, z1):
        b.box(x - 0.36, x + 0.36, y - 0.36, y + 0.36, z0, z1, "cope", "cope", ("top",))
        b.face_out([(x - 0.44, y - 0.44, z1), (x + 0.44, y - 0.44, z1), (x + 0.44, y + 0.44, z1), (x - 0.44, y + 0.44, z1)], "cope", (0.0, 0.0, 1.0))

    # the wall, one module after another, mirrored
    upright(-U, U, 0.0, 0.0, H, "portal")
    middle = modules // 2
    for s in (-1, 1):
        for k in range(1, modules):
            x0, x1 = sorted((s * k * U, s * (k + 1) * U))
            if k == middle:
                continue                  # the landing and the cut stand here
            upright(x0, x1, 0.0, 0.0, H, "oval" if abs(k - middle) == 1 else "grille")
        # the end's return into the hill
        if not ends[(s + 1) // 2]:
            continue
        x = s * HALF
        for y0, y1 in ((0.0, back / 2), (back / 2, back)):
            quad([(x, y0, 0.0), (x, y1, 0.0), (x, y1, H), (x, y0, H)], [(0, 0), (min(8.0, y1 - y0), 0), (min(8.0, y1 - y0), H), (0, H)], "plain", (float(s), 0.0, 0.0))
        rail((x, 0.0), (x, back), H, H, (float(s), 0.0))
        newel(x - s * 0.2, 0.2, H, H + R + 0.15)
    for line, side in walls:
        for p, q in zip(line, line[1:]):
            w = math.hypot(q[0] - p[0], q[1] - p[1])
            out = ((q[1] - p[1]) / w * side, (p[0] - q[0]) / w * side)
            n = max(1, math.ceil(w / 8.0 - 0.02))
            for i in range(n):
                a, c = (tuple(p[k] + (q[k] - p[k]) * (i + t) / n for k in range(4)) for t in (0, 1))
                quad([(a[0], a[1], a[2]), (c[0], c[1], c[2]), (c[0], c[1], c[3]), (a[0], a[1], a[3])],
                     [(0, a[2]), (w / n, c[2]), (w / n, c[3]), (0, a[3])], "plain", (*out, 0.0))
                rail(a[:2], c[:2], a[3], c[3], out)
        for x, y, z0, z1 in line:
            newel(x, y, z1 - 0.3, z1 + R + 0.15)
    # the balustrade between the stairs, in modules
    cuts = [CX[0] - U / 2, CX[0] + U / 2, CX[1] - U / 2, CX[1] + U / 2]
    for x0, x1 in ((-HALF, cuts[0]), (cuts[1], cuts[2]), (cuts[3], HALF)):
        n = max(1, round((x1 - x0) / (2 * U)))
        for i in range(n):
            rail((x0 + (x1 - x0) * i / n, 0.0), (x0 + (x1 - x0) * (i + 1) / n, 0.0), H, H, (0.0, -1.0))
    for cx in CX:
        a, c = cx - U / 2, cx + U / 2
        rise, tread = L / N, RUN / N
        # the flight cut into the terrace, its cheeks and their balustrades
        for i in range(N):
            y, z = i * tread, L + i * rise
            quad([(a, y, z), (c, y, z), (c, y, z + rise), (a, y, z + rise)], [(0, 0), (U, 0), (U, rise), (0, rise)], "step", (0.0, -1.0, 0.0))
            quad([(a, y, z + rise), (c, y, z + rise), (c, y + tread, z + rise), (a, y + tread, z + rise)], [(0, 0.45), (U, 0.45), (U, 0.45 + tread), (0, 0.45 + tread)], "step", (0.0, 0.0, 1.0))
        for x, way in ((a, 1.0), (c, -1.0)):
            quad([(x, 0.0, L), (x, RUN, H), (x, 0.0, H)], [(0, L), (RUN, H), (0, H)], "plain", (way, 0.0, 0.0))
            rail((x, 0.0), (x, RUN), H, H, (way, 0.0))
            newel(x, 0.2, H, H + R + 0.15)
            newel(x, RUN, H, H + R + 0.15)
        # the landing over its door
        b.face_out([(a, -W, L), (c, -W, L), (c, 0.0, L), (a, 0.0, L)], "paving", (0.0, 0.0, 1.0))
        upright(a, c, -W, 0.0, L, "door")
        rail((a, -W), (c, -W), L, L, (0.0, -1.0))
        for s in (-1, 1):
            x0 = cx + s * U / 2
            for i in range(N):
                x, z = x0 + s * i * tread, L - (i + 1) * rise
                x2 = x + s * tread
                quad([(x, -W, z), (x, 0.0, z), (x, 0.0, z + rise), (x, -W, z + rise)], [(0, 0), (W, 0), (W, rise), (0, rise)], "step", (float(s), 0.0, 0.0))
                quad([(x, -W, z), (x, 0.0, z), (x2, 0.0, z), (x2, -W, z)], [(0, 0.45), (W, 0.45), (W, 0.45 + tread), (0, 0.45 + tread)], "step", (0.0, 0.0, 1.0))
            end = x0 + s * RUN
            quad([(x0, -W, 0.0), (end, -W, 0.0), (x0, -W, L)], [(0, 0), (RUN, 0), (0, L)], "plain", (0.0, -1.0, 0.0))
            rail((x0, -W), (end, -W), L, 0.0, (0.0, -1.0))
            newel(x0, -W + 0.18, L, L + R + 0.15)
            newel(end + s * 0.2, -W + 0.18, 0.0, R + 0.3)
    b.attach["wall"] = (0.0, 0.0, 0.0)
    return fitted(b.finish({"style": "monument", "monument": "palace_stairs"}, {}, {"height_wall": H, "half": HALF, "cuts": cuts, "run": RUN}))


def chapitel(kind="needle", stage=True, texture=512):
    """A chapitel madrileno: the slate top of a square tower, after the ones of Madrid's 17th century. "needle": a
    roof that curves in to a small slate drum and a tall needle; "lantern": a lower roof, a lantern with shutters and a short cap.
    Both end in a gilt ball and an iron cross. With `stage` it stands on a storey of brick of 5 m a side (a bell's
    arch, or two windows with toothed stone frames); without it, on a tower that is there. attach["eave"] is
    the middle of the eave, dims["half"] how far that comes out. The region "slate" also covers the roofs of
    the houses round it: it is as wide and high as the tile of the original houses."""
    b = Mason(texture)
    HT = 5.6                              # the brick storey
    b.region("slate", 9.0, 4.06)
    b.region("bell", 5.0, HT)
    b.region("windows", 5.0, HT)
    b.region("cornice", 6.4, 1.2)
    b.region("lead", 4.0, 0.5)
    b.region("drum", 1.7, 2.0)
    b.region("lantern", 1.9, 2.7)
    b.region("dormer", 0.9, 1.35)
    b.region("gold", 1.2, 0.8)
    b.region("iron", 1.2, 0.3)
    b.pack()

    def turn(p, k):
        for _ in range(k):
            p = (-p[1], p[0], *p[2:])
        return p

    def ring(h0, z0, h1, z1, region, v0=0.0):
        """Four sides from a square of half `h0` at z0 to one of `h1` at z1."""
        g = b.atlas[region]
        run = math.hypot(h0 - h1, z1 - z0)
        v0 = v0 if v0 + run <= g.world_h + 1e-6 else 0.0
        k = min(1.0, g.world_h / run)
        c = g.world_w / 2
        for q in range(4):
            pts, uv = [(-h0, -h0, z0), (h0, -h0, z0), (h1, -h1, z1), (-h1, -h1, z1)], [(c - h0, v0), (c + h0, v0), (c + h1, v0 + run * k), (c - h1, v0 + run * k)]
            if h1 < 1e-6:
                pts, uv = pts[:3], uv[:3]
            b.facing([turn(p, q) for p in pts], uv, region, turn((0.0, -(z1 - z0), h0 - h1), q))
        return v0 + run

    def roof(line, z):
        v = 0.0
        for (h0, z0), (h1, z1) in zip(line, line[1:]):
            v = ring(h0, z + z0, h1, z + z1, "slate", v)

    def square(h):
        return [(-h, -h), (h, -h), (h, h), (-h, h)]

    z = 0.0
    if stage:
        for q in range(4):
            b.facing([turn(p, q) for p in ((-2.5, -2.5, 0.0), (2.5, -2.5, 0.0), (2.5, -2.5, HT), (-2.5, -2.5, HT))], [(0, 0), (5.0, 0), (5.0, HT), (0, HT)],
                     "bell" if kind == "needle" else "windows", turn((0.0, -1.0, 0.0), q))
        z = HT
    b.sweep(square(2.5), [(0.0, z), (0.12, z + 0.12), (0.12, z + 0.34), (0.32, z + 0.5), (0.32, z + 0.68), (0.55, z + 0.86)], "cornice")
    z += 0.86
    eave = z
    if kind == "needle":
        low, neck, tall = [(3.1, 0.0), (2.3, 0.6), (1.65, 1.6), (1.02, 3.1)], 0.82, 1.9
        top = [(1.25, 0.0), (0.70, 0.8), (0.40, 2.4), (0.0, 5.0)]
    else:
        low, neck, tall = [(3.1, 0.0), (2.25, 0.55), (0.98, 2.5)], 0.92, 2.6
        top = [(1.28, 0.0), (0.85, 0.5), (0.0, 2.9)]
    roof(low, z)
    # a dormer on each slope of the lower roof
    y0, y1, w, zd, h = 2.12, 1.45, 0.36, z + 0.75, 0.8
    for q in range(4):
        P = lambda x, y, zz: turn((x, -y, zz), q)  # noqa: E731,B023
        b.facing([P(-w, y0, zd), P(w, y0, zd), P(w, y0, zd + h), P(0.0, y0, zd + h + 0.4), P(-w, y0, zd + h)], [(0.09, 0), (0.81, 0), (0.81, h), (0.45, h + 0.4), (0.09, h)], "dormer", turn((0.0, -1.0, 0.0), q))
        for s in (-1, 1):
            b.face_out([P(s * w * 1.2, y0 + 0.08, zd + h - 0.08), P(0.0, y0 + 0.08, zd + h + 0.44), P(0.0, y1 - 0.45, zd + h + 0.44), P(s * w * 1.2, y1 - 0.3, zd + h - 0.08)], "lead", turn((s * 0.8, 0.0, 1.0), q))
            b.face_out([P(s * w, y0, zd), P(s * w, y0, zd + h), P(s * w, y1, zd + h)], "lead", turn((float(s), 0.0, 0.0), q))
    z += low[-1][1]
    b.sweep(square(neck), [(low[-1][0] - neck, z - 0.02), (0.30, z + 0.08), (0.30, z + 0.22), (0.0, z + 0.3)], "lead")
    z += 0.3
    ring(neck, z, neck, z + tall, "drum" if kind == "needle" else "lantern")
    z += tall
    b.sweep(square(neck), [(0.0, z), (0.12, z + 0.12), (0.18, z + 0.3), (top[0][0] - neck, z + 0.42)], "lead")
    z += 0.42
    roof(top, z)
    z += top[-1][1]
    r = 0.36 if kind == "needle" else 0.26
    b.turned(0.0, 0.0, [(0.0, z - 0.1), (r * 0.87, z - 0.1 + r * 0.5), (r * 0.87, z - 0.1 + r * 1.5), (0.0, z - 0.1 + r * 2)], 6, "gold")
    z += 2 * r - 0.14
    t, tip = 0.05, 2.6 if kind == "needle" else 1.7
    b.box(-t, t, -t, t, z, z + tip, "iron", "iron", ("top",))
    for half, up in ((0.62, 0.72), (0.34, 0.45)):
        b.box(-half * tip / 2.6, half * tip / 2.6, -t, t, z + tip * up - t, z + tip * up + t, "iron", "iron", ("+x", "-x"))
    b.attach["eave"] = (0.0, 0.0, eave)
    return b.finish(None, {}, {"half": 3.1}, [])


def barracks(texture=512):
    """The Cuartel de la Montana drawn in: three storeys of dark brick round one court. The main front with
    the gate faces -Y. At every corner three bays stand between bands of granite over a granite ground
    storey; the bays between are brick. `quoin` paints the corners and the bands."""
    b = Mason(texture)
    BAY, Q, S = 3.4, 1.3, 1.0             # a bay, the corner's granite, a band of it
    Z1, Z3 = 5.2, 14.8                    # the first belt, the cornice's foot
    PAR, ROOF = 17.0, 15.9                # the parapet's top, the eaves behind it
    P, E = 0.7, 0.16                      # how far the gate's middle comes forward, how far a band does
    b.region("wall", 2 * BAY, Z3)         # two bays, each weathered in its way
    b.region("corner", BAY, Z3)
    b.region("quoin", Q, Z3)
    b.region("gate", BAY, Z1)
    b.region("attic", 8.6, 3.3)
    b.region("tiles", 8.0, 5.4)
    b.region("arms", 7.0, 4.2)
    b.region("flag", 3.2, 2.0)
    b.region("brick", 3.0, 3.0)
    b.region("stone", 3.0, 0.8)
    b.pack()
    CORNER = [("quoin", Q), ("corner", BAY), ("quoin", S), ("corner", BAY), ("quoin", S), ("corner", BAY), ("quoin", S)]
    GATE = [("quoin", S), ("corner", BAY), ("gate", BAY), ("corner", BAY), ("quoin", S)]
    length = lambda row: sum(w for _r, w in row)  # noqa: E731
    ring = []

    def front(mid, ua, row, forward=()):
        """One front, `row` from its left end; the pieces whose place is in `forward` come out by P."""
        out = (ua[1], -ua[0])
        h = length(row) / 2
        t, bays, last = -h, 0, 0.0
        n = sum(r == "wall" for r, _w in row)

        def pt(t, d, z):
            return mid[0] + ua[0] * t + out[0] * d, mid[1] + ua[1] * t + out[1] * d, z

        def strip(t0, t1, d, z0, z1, region, u0=0.0):
            b.facing([pt(t0, d, z0), pt(t1, d, z0), pt(t1, d, z1), pt(t0, d, z1)],
                     [(u0, z0), (u0 + t1 - t0, z0), (u0 + t1 - t0, z1), (u0, z1)], region, (*out, 0.0))

        def side(t, d0, d1, way):
            b.facing([pt(t, d0, 0.0), pt(t, d1, 0.0), pt(t, d1, Z3), pt(t, d0, Z3)], [(0, 0), (d1 - d0, 0), (d1 - d0, Z3), (0, Z3)], "quoin",
                     (ua[0] * way, ua[1] * way, 0.0))

        for i, (r, w) in enumerate(row):
            d = P if i in forward else 0.0
            if d != last:
                side(t, 0.0, P + E, -1.0 if d else 1.0)
            if r == "quoin":
                strip(t - E * (i == 0), t + w + E * (i == len(row) - 1), d + E, 0.0, Z3, r)
                for e, way in ((t, -1.0), (t + w, 1.0)):
                    if abs(e) < h - 0.01:
                        side(e, d, d + E, way)
            elif r == "gate":
                strip(t, t + w, d, 0.0, Z1, r)
                strip(t, t + w, d, Z1, Z3, "corner")
            elif r == "wall":
                strip(t, t + w, d, 0.0, Z3, r, BAY * (min(bays, n - 1 - bays) % 2))
                bays += 1
            else:
                strip(t, t + w, d, 0.0, Z3, r)
            t, last = t + w, d
        c, m = length(CORNER), length(row) - 2 * length(CORNER)
        stops = [(-h, 0.0), (-h + c / 2, 0.0)]
        if forward:
            g = length(GATE) / 2
            stops += [(-h + c, 0.0), (-g, 0.0), (-g, P), (0.0, P), (g, P), (g, 0.0), (h - c, 0.0)]
        else:
            stops += [(-h + c, 0.0), (0.0, 0.0), (h - c, 0.0)] if m > 9 else [(-h + c, 0.0), (h - c, 0.0)]
        ring.extend(pt(t, d + E, 0.0)[:2] for t, d in [*stops, (h - c / 2, 0.0)])

    face = CORNER + [("wall", BAY)] + GATE + [("wall", BAY)] + CORNER[::-1]
    flank = CORNER + [("wall", BAY)] * 3 + CORNER[::-1]
    hx, hy = length(face) / 2, length(flank) / 2
    k = len(CORNER) + 1
    front((0.0, -hy), (1.0, 0.0), face, range(k, k + len(GATE)))
    front((hx, 0.0), (0.0, 1.0), flank)
    front((0.0, hy), (-1.0, 0.0), CORNER + [("wall", BAY)] * 5 + [("quoin", S)] * 2 + CORNER[::-1])
    front((-hx, 0.0), (0.0, -1.0), flank)
    b.sweep(ring, [(-E, Z3), (0.0, Z3 + 0.2), (0.42, Z3 + 0.7), (0.42, Z3 + 0.95), (-E, Z3 + 1.0), (-E, PAR), (-E - 0.4, PAR)], "attic")

    # the roofs, the stepped fire walls across them, the court
    OUT, TOP, IN = 0.9, 5.2, 9.6
    b.roof_ring(hx, hy, (OUT, TOP, IN), ROOF, 3.0, "tiles", (6, 5))

    def fire_wall(mid, ua, t):
        """Across a wing at `t` along its front, in three steps up to the ridge and three down."""
        out = (ua[1], -ua[0])
        n, w = 6, (IN - 0.5) / 6
        tops = [ROOF + v for v in (1.55, 2.6, 3.6, 3.6, 2.6, 1.5)]
        at = lambda d, z, e: (mid[0] + ua[0] * (t + e) - out[0] * d, mid[1] + ua[1] * (t + e) - out[1] * d, z)  # noqa: E731
        for i in range(n):
            d0, d1, z = 0.5 + i * w, 0.5 + (i + 1) * w, tops[i]
            for e in (-0.3, 0.3):
                b.face_out([at(d0, ROOF - 0.1, e), at(d1, ROOF - 0.1, e), at(d1, z, e), at(d0, z, e)], "brick", (ua[0] * e, ua[1] * e, 0.0))
            b.face_out([at(d0, z, -0.3), at(d1, z, -0.3), at(d1, z, 0.3), at(d0, z, 0.3)], "stone", (0.0, 0.0, 1.0))
            for d, near, way in ((d0, tops[i - 1] if i else ROOF, 1.0), (d1, tops[i + 1] if i < n - 1 else ROOF, -1.0)):
                if near < z:
                    b.face_out([at(d, near, -0.3), at(d, near, 0.3), at(d, z, 0.3), at(d, z, -0.3)], "brick", (out[0] * way, out[1] * way, 0.0))

    c = length(CORNER)
    for s in (-1, 1):
        fire_wall((0.0, -hy), (1.0, 0.0), s * (hx - c))
        fire_wall((-hx, 0.0), (0.0, -1.0), s * (hy - c))
        fire_wall((hx, 0.0), (0.0, 1.0), s * (hy - c))
        for x, y in ((s * (hx - TOP), 0.0), (s * 4.2, -hy + TOP), (s * (hx - 9.0), hy - TOP)):
            b.box(x - 0.55, x + 0.55, y - 0.4, y + 0.4, ROOF + 2.4, ROOF + 4.5, "brick", "stone")
    court = [(-hx + IN, -hy + IN), (hx - IN, -hy + IN), (hx - IN, hy - IN), (-hx + IN, hy - IN)]
    for i in range(4):
        p, q = court[i], court[(i + 1) % 4]
        m = round(math.dist(p, q) / (2 * BAY))
        for g in range(m):
            e, f = ((p[0] + (q[0] - p[0]) * v / m, p[1] + (q[1] - p[1]) * v / m) for v in (g, g + 1))
            b.facing([(*e, 0.0), (*f, 0.0), (*f, ROOF), (*e, ROOF)], [(0, 0), (2 * BAY, 0), (2 * BAY, Z3), (0, Z3)], "wall", (p[1] - q[1], q[0] - p[0], 0.0))

    # the arms over the gate, and the flag's pole
    y, w = -hy - P - E, 3.5
    rows = ARMS
    line = [*rows, (0.0, 4.1), *[(-u, v) for u, v in reversed(rows)]]
    K = 0.85
    for d, way in ((0.0, -1.0), (0.8, 1.0)):
        b.facing([(u * K, y + d, PAR - 0.05 + v * K) for u, v in line], [(u + w, v) for u, v in line], "arms", (0.0, way, 0.0))
    for (u0, v0), (u1, v1) in zip(line, line[1:]):
        b.face_out([(u0 * K, y, PAR - 0.05 + v0 * K), (u1 * K, y, PAR - 0.05 + v1 * K), (u1 * K, y + 0.8, PAR - 0.05 + v1 * K), (u0 * K, y + 0.8, PAR - 0.05 + v0 * K)],
                   "stone", (v1 - v0, 0.0, u0 - u1))
    b.turned(0.0, y + 1.5, [(0.13, ROOF), (0.08, PAR + 9.0), (0.2, PAR + 9.1), (0.0, PAR + 9.45)], 4, "stone")
    b.attach["bone_flag_civ"] = (0.0, y + 1.5, PAR + 8.9)       # the game hangs the player's flag there
    b.attach["front"] = (0.0, -hy, 0.0)
    return fitted(b.finish({"style": "monument", "monument": "barracks"}, {}, {"size": (2 * hx, 2 * hy)}))


def triangles(model):
    """(positions, normals, uvs, triangles, region of each) of a kit.Model: the fans of its faces, a
    vertex for every corner. Smooth faces share their normals where they meet at less than 75 degrees, so
    that a dome or a furled flag is shaded round."""
    P, N, T, I, R = [], [], [], [], []
    size = model.atlas.size
    key = lambda p: tuple(round(c, 3) for c in p)  # noqa: E731
    at_point = {}
    for f in model.faces:
        if f.smooth:
            a = kit.newell(f.pts)
            for p in f.pts:
                at_point.setdefault(key(p), []).append(kit._norm(a))

    def corner(f, p, n):
        if not f.smooth:
            return n
        near = [q for q in at_point[key(p)] if kit._dot(q, n) > 0.26]
        return kit._norm(tuple(sum(q[k] for q in near) for k in range(3)))

    for f in model.faces:
        n = kit._norm(kit.newell(f.pts))
        r = model.atlas[f.region]
        at = len(P)
        for p, (u, v) in zip(f.pts, f.uvs):
            P.append(p)
            N.append(corner(f, p, n))
            T.append(((r.x + u / r.world_w * r.w) / size, 1.0 - (r.y + r.h - v / r.world_h * r.h) / size))
        tris = kit._ear_clip([(kit._dot(q, _axes(n)[0]), kit._dot(q, _axes(n)[1])) for q in f.pts]) if len(f.pts) > 4 else None
        fan = [(0, k, k + 1) for k in range(1, len(f.pts) - 1)] if tris is None else tris
        for t in fan:
            I.append(tuple(at + k for k in t))
            R.append(f.region)
    return P, N, T, I, R


def fitted(model):
    """The model with no face reaching beyond its region (a sill longer than the reveal's drawing)."""
    for f in model.faces:
        r = model.atlas[f.region]
        for k, size in ((0, r.world_w), (1, r.world_h)):
            top = max(q[k] for q in f.uvs)
            if top > size:
                f.uvs = [tuple(v * size / top if i == k else v for i, v in enumerate(q)) for q in f.uvs]
    return model


def _axes(n):
    a = (0.0, 0.0, 1.0) if abs(n[2]) < 0.9 else (0.0, 1.0, 0.0)
    ua = kit._norm(kit._cross(a, n))
    return ua, kit._cross(n, ua)
