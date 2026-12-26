# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes a static Granny model of several materials, as the pieces of the game's home cities are.

gr2_write.static_model makes one mesh with one texture. A home city's piece has several, and its
vertices carry two things more (measured on the stock cities, docs/game-formats.md, "The pieces of
a home city"): a tangent, and a colour whose alpha is the light that reaches the vertex, baked, for the
shaders whose names end in `_ambientocclusion`. The mesh keeps one group of triangles per material.

Points come in metres in Blender's space, triangles counter-clockwise seen from outside.
"""
import numpy as np

from .gr2 import REAL32, UINT8
from .gr2_types import Spec, schema
from .gr2_write import EXPORTER, IDENTITY_TRANSFORM, STOCK_BASIS, W, Flat, serialize

LIMIT = 0x7FFF                     # vertices a mesh holds: the format's 16-bit indices are signed
SHADED = "bumpspec_mask_ambientocclusion"
CUT_OUT = "bumpspec_mask_alphatest_ambientocclusion"
TYPE_TAG = 0x80000011
# The game's store for the vertices of the models on screen (docs/game-formats.md, "The pieces of a home
# city"): bytes of a drawer: how many there are. A model takes one, all its meshes together.
DRAWERS = {256: 256, 1024: 640, 2048: 320, 4096: 480, 8192: 320, 16384: 60, 32768: 128, 65536: 64,
           131072: 40, 262144: 16, 524288: 8}
VERTEX_BYTES = 48
DRAWERS_FIT = {size: size // VERTEX_BYTES for size in DRAWERS}      # vertices each holds


def vertex_type():
    """Position, normal, tangent, colour (four bytes), UV: 48 bytes, the stock cities' own."""
    return Spec("VertexPNTCT", [(REAL32, "Position", None, 3), (REAL32, "Normal", None, 3), (REAL32, "Tangent", None, 3),
                                (UINT8, "DiffuseColor", None, 4), (REAL32, "TextureCoordinates0", None, 2)])


def corner_normals(positions, triangles, crease=40.0):
    """(positions' index per new vertex, normals, triangles): vertices split where two faces that meet
    turn more than `crease` degrees, so flat walls stay flat and round ones smooth."""
    P, T = np.asarray(positions, np.float64), np.asarray(triangles, np.int64).reshape(-1, 3)
    face = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    unit = face / np.maximum(np.linalg.norm(face, axis=1, keepdims=True), 1e-12)
    _u, spot = np.unique(P.round(3), axis=0, return_inverse=True)
    spot = spot.ravel()[T]
    at = {}
    for t, row in enumerate(spot):
        for s in row:
            at.setdefault(int(s), []).append(t)
    limit = np.cos(np.radians(crease))
    N = np.zeros((len(T), 3, 3))
    for t in range(len(T)):
        for k in range(3):
            near = np.array(at[int(spot[t, k])])
            N[t, k] = face[near[unit[near] @ unit[t] >= limit]].sum(0)
    N = N.reshape(-1, 3)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    key = np.c_[T.ravel(), (N * 500).round()].astype(np.int64)
    _k, first, new = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return T.ravel()[first], N[first], new.reshape(-1, 3)


def tangents(positions, normals, uvs, triangles):
    """Per vertex, the direction in which U grows on the surface, square to the normal."""
    P, N, U = (np.asarray(a, np.float64) for a in (positions, normals, uvs))
    T = np.asarray(triangles, np.int64).reshape(-1, 3)
    e1, e2 = P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]
    d1, d2 = U[T[:, 1]] - U[T[:, 0]], U[T[:, 2]] - U[T[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    t = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * np.where(det < 0, -1.0, 1.0)[:, None]
    out = np.zeros_like(P)
    for k in range(3):
        np.add.at(out, T[:, k], t)
    out -= N * (out * N).sum(1, keepdims=True)
    size = np.linalg.norm(out, axis=1)
    bad = size < 1e-9
    if bad.any():                                      # no UV to follow: any direction on the surface
        side = np.where(np.abs(N[bad][:, 2:3]) < 0.9, [[0.0, 0.0, 1.0]], [[1.0, 0.0, 0.0]])
        out[bad] = np.cross(side, N[bad])
        size[bad] = np.maximum(np.linalg.norm(out[bad], axis=1), 1e-9)
    return out / size[:, None]


def to_file(points, units=1.0):
    p = np.asarray(points, np.float64)
    return np.stack([-p[:, 0], p[:, 2], -p[:, 1]], axis=1) * units


def split(parts, limit=LIMIT):
    """The parts in lists that each fit one mesh; a part over the limit alone is refused."""
    out, n = [[]], 0
    for p in parts:
        k = len(p["positions"])
        if k > limit:
            raise ValueError(f"a part of {k} vertices does not fit a mesh of 16-bit indices")
        if n + k > limit:
            out.append([])
            n = 0
        out[-1].append(p)
        n += k
    return out


def drawer(vertices):
    """The size of the drawer a model of so many vertices takes; None: it fits in none, and the game does
    not draw it."""
    need = vertices * VERTEX_BYTES
    return next((size for size in DRAWERS if need <= size), None)


def drawers(counts):
    """[(size or None, wanted, there are)] for models of `counts` vertices seen at once. More wanted than
    there are: the models of that size put each other out and are copied again on every frame."""
    want = {}
    for n in counts:
        want[drawer(n)] = want.get(drawer(n), 0) + 1
    return [(size, want[size], DRAWERS.get(size, 0)) for size in sorted(want, key=lambda s: s or 1 << 40)]


def spread(parts, large=0, middle=0):
    """The parts in lists, one per model file: up to `large` models that fill a 512 KB drawer, up to `middle`
    of 256 KB and the rest of 128 KB, so that a scene does not want more drawers of one size than there
    are. A part that does not fit is cut; parts with the same texture stay together where they can."""
    small = DRAWERS_FIT[131072]
    pieces = []

    def cut(p):
        if len(p["positions"]) <= small:
            pieces.append(p)
            return
        n, k = len(p["triangles"]), -(-len(p["positions"]) // small)
        for i in range(k):
            t = np.asarray(p["triangles"])[n * i // k:n * (i + 1) // k]
            used, row = np.unique(t, return_inverse=True)
            q = dict(p, triangles=row.reshape(-1, 3))
            for name in ("positions", "normals", "uvs", "light"):
                if p.get(name) is not None:
                    q[name] = np.asarray(p[name])[used]
            cut(q)

    for p in parts:
        cut(p)
    bins = [[0, [], set(), DRAWERS_FIT[size]] for size, times in ((524288, large), (262144, middle)) for _ in range(times)]
    for p in sorted(pieces, key=lambda p: -len(p["positions"])):
        n = len(p["positions"])
        fit = [b for b in bins if b[0] + n <= b[3]]
        b = max(fit, key=lambda b: (p.get("texture") in b[2], b[0]), default=None)
        if b is None:
            b = [0, [], set(), small]
            bins.append(b)
        b[0] += n
        b[1].append(p)
        b[2].add(p.get("texture"))
    return [b[1] for b in bins if b[1]]


def bone_frames(bones, units):
    """(Transform, InverseWorldTransform) of each (name, position, 3 x 3 rotation or None): the
    rotation's rows are the bone's axes in the file's space."""
    out = []
    for _name, pos, rot in bones:
        x, y, z = to_file([pos], units)[0]
        r = np.eye(3) if rot is None else np.asarray(rot, np.float64)
        q = quaternion(r)
        tr = (3, x, y, z, *q, *IDENTITY_TRANSFORM[8:]) if rot is not None else (1, x, y, z, *IDENTITY_TRANSFORM[4:])
        i = np.eye(4)
        i[:3, :3] = r.T
        i[3, :3] = -np.array([x, y, z]) @ r.T
        out.append(((int(tr[0]), *(float(v) for v in tr[1:])), tuple(float(v) for v in i.ravel())))
    return out


def quaternion(r):
    """(x, y, z, w) of a rotation given by its rows (row vectors: p' = p @ r)."""
    m = np.asarray(r, np.float64).T                    # columns, the usual form
    t = np.trace(m)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4]
    else:
        i = int(np.argmax(np.diag(m)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = np.sqrt(max(1e-12, 1.0 + m[i, i] - m[j, j] - m[k, k])) * 2
        q = [0.0] * 4
        q[i], q[j], q[k], q[3] = s / 4, (m[j, i] + m[i, j]) / s, (m[k, i] + m[i, k]) / s, (m[k, j] - m[j, k]) / s
    q = np.array(q)
    return tuple(q / np.linalg.norm(q))


def static_scene(name, parts, *, bones=(), units=STOCK_BASIS["units_per_meter"], source=""):
    """Bytes of a .gr2. parts: dictionaries with `texture` (the stored name; None: no texture, as a
    walkable area), `bump` (or None), `effect` (a shader's name), `two_sided`, `positions`, `normals`,
    `uvs` (V up), `triangles`, and `light` (0..1 per vertex; none: 1). Parts with the same material
    become one group. bones: (name, position in metres, None or rotation in the file's axes)."""
    S = schema()
    vt = vertex_type()
    textures, tex_at, surfaces, mats = [], {}, {}, []

    def texture(path):
        if path not in tex_at:
            tex_at[path] = W(S["Texture"], FromFileName=path, TextureType=0, Width=0, Height=0, Encoding=1, SubFormat=0,
                             Layout=W(S["PixelLayout"], BytesPerPixel=4, ShiftForComponent=(0, 8, 16, 24),
                                      BitsForComponent=(8, 8, 8, 8)), Images=[])
            textures.append(tex_at[path])
        return tex_at[path]

    def key_of(p):
        return (p.get("texture"), p.get("bump"), p.get("effect") or (SHADED if p.get("bump") else "flat"), bool(p.get("two_sided")))

    def surface(key):
        if key in surfaces:
            return surfaces[key]
        tex, bump, effect, _two = key
        maps = []
        for usage, path in (("Diffuse Color", tex), ("Opacity", tex if "alphatest" in effect else None), ("Bump", bump)):
            if path:
                m = W(S["Material"], Name=f"Map #{len(mats)}", Maps=[], Texture=texture(path))
                mats.append(m)
                maps.append(W(S["MaterialMap"], Usage=usage, Map=m))
        lit = effect.startswith("bumpspec")
        params = W(S["ShaderParams"], ESEffectName=effect, ESEffectParamName1="lighting" if lit else "",
                   ESEffectParamValue1="lighting\\specpower16" if lit else "", ESEffectParamLookup1=0)
        surfaces[key] = W(S["Material"], Name=f"{name} {len(surfaces)}", Maps=maps, ExtendedData=params)
        return surfaces[key]

    by = {}
    for p in parts:
        if len(p["triangles"]):
            by.setdefault(key_of(p), []).append(p)
    ordered = [p for k in sorted(by, key=str) for p in by[k]]
    vdatas, topos, meshes = [], [], []
    for number, some in enumerate(split(ordered)):
        raw, idx, groups, slots, base, first = [], [], [], [], 0, 0
        lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
        for p in some:
            n = len(p["positions"])
            P, N = to_file(p["positions"], units), to_file(p["normals"])
            size = np.linalg.norm(N, axis=1, keepdims=True)
            N = np.where(size > 1e-6, N / np.maximum(size, 1e-12), [[0.0, 1.0, 0.0]])      # a sliver has no direction: up
            uv = np.zeros((n, 2)) if p.get("uvs") is None else np.asarray(p["uvs"], np.float64)
            tan = to_file(tangents(p["positions"], p["normals"], uv, p["triangles"]))
            light = np.ones(n) if p.get("light") is None else np.asarray(p["light"], np.float64)
            a = np.zeros(n, np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("t", "<f4", 3), ("c", "u1", 4), ("u", "<f4", 2)]))
            a["p"], a["n"], a["t"], a["c"][:, 3] = P, N, tan, np.clip(light * 255, 0, 255).round()
            a["u"] = np.stack([uv[:, 0], 1.0 - uv[:, 1]], axis=1)
            raw.append(a.tobytes())
            t = np.asarray(p["triangles"], np.int64).reshape(-1, 3)[:, ::-1] + base        # the axes are a mirror
            k = key_of(p)
            if not slots or slots[-1] != k:
                slots.append(k)
                groups.append([len(slots) - 1, first, 0])
            groups[-1][2] += len(t)
            idx.append(t)
            base, first = base + n, first + len(t)
            lo, hi = np.minimum(lo, P.min(0)), np.maximum(hi, P.max(0))
        if not raw:
            continue
        flat = np.concatenate(idx).astype("<u2").tobytes()
        vd = W(S["VertexData"], Vertices=Flat(vt, b"".join(raw), base), VertexAnnotationSets=[])
        tt = W(S["TriTopology"], Groups=Flat(S["TriMaterialGroup"], np.array(groups, "<i4").tobytes(), len(groups)),
               Indices=[], Indices16=Flat(S["Int16"], flat, len(flat) // 2))
        mname = name if number == 0 else f"{name}_{number}"
        meshes.append(W(S["Mesh"], Name=mname, PrimaryVertexData=vd, MorphTargets=[], PrimaryTopology=tt,
                        MaterialBindings=[W(S["MaterialBinding"], Material=surface(k)) for k in slots],
                        BoneBindings=[W(S["BoneBinding"], BoneName=name, OBBMin=tuple(map(float, lo)), OBBMax=tuple(map(float, hi)), TriangleIndices=[])],
                        ExtendedData=W(S["UserProperties"], UserDefinedProperties="")))
        vdatas.append(vd)
        topos.append(tt)
    still = (IDENTITY_TRANSFORM, (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1))
    rows = [("bone_main", -1, *still), (name, 0, *still)]
    rows += [(b[0], 0, *f) for b, f in zip(bones, bone_frames(bones, units))]
    skeleton = W(S["Skeleton"], Name="bone_main", Bones=[
        W(S["Bone"], Name=n, ParentIndex=par, Transform=tr, InverseWorldTransform=inv,
          ExtendedData=W(S["UserProperties"], UserDefinedProperties="")) for n, par, tr, inv in rows])
    model = W(S["Model"], Name="bone_main", Skeleton=skeleton, InitialPlacement=IDENTITY_TRANSFORM,
              MeshBindings=[W(S["ModelMeshBinding"], Mesh=m) for m in meshes])
    b = STOCK_BASIS
    return serialize(W(S["FileInfo"],
                       ArtToolInfo=W(S["ArtToolInfo"], FromArtToolName=b["name"], ArtToolMajorRevision=b["major"], ArtToolMinorRevision=b["minor"],
                                     UnitsPerMeter=units, Origin=(0.0, 0.0, 0.0), RightVector=b["right"], UpVector=b["up"], BackVector=b["back"]),
                       ExporterInfo=W(S["ExporterInfo"], ExporterName=EXPORTER, ExporterMajorRevision=2, ExporterMinorRevision=5,
                                      ExporterCustomization=0, ExporterBuildNumber=1),
                       FromFileName=source or name, Textures=textures, Materials=mats + list(surfaces.values()), Skeletons=[skeleton],
                       VertexDatas=vdatas, TriTopologies=topos, Meshes=meshes, Models=[model], TrackGroups=[], Animations=[]), type_tag=TYPE_TAG)


def move_animation(name, duration, times, positions, turns, *, units=STOCK_BASIS["units_per_meter"], source=""):
    """Bytes of a .gr2 animation that moves the one bone of a `static_scene` called `name`: at each of
    `times` (seconds) it stands at `positions` (metres, Blender's space) turned by `turns` (3 x 3
    rotations, rows, in the file's axes). End it as it began and it loops without a jump."""
    from .gr2_write import _curve
    S = schema()
    q = [np.array(quaternion(t)) for t in turns]
    for a, b in zip(q, q[1:]):
        if a @ b < 0:                                  # the short way round
            b *= -1
    track = W(S["TransformTrack"], Name=name, PositionCurve=_curve(S, 1, list(times), to_file(positions, units).ravel().tolist()),
              OrientationCurve=_curve(S, 1, list(times), np.concatenate(q).tolist()),
              ScaleShearCurve=_curve(S, 0, [0.0], [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]))
    group = W(S["TrackGroup"], Name="bone_main", VectorTracks=[], TransformTracks=[track], TransformLODErrors=[], TextTracks=[],
              InitialPlacement=IDENTITY_TRANSFORM, AccumulationFlags=0, LoopTranslation=(0.0, 0.0, 0.0))
    b = STOCK_BASIS
    return serialize(W(S["FileInfo"],
                       ArtToolInfo=W(S["ArtToolInfo"], FromArtToolName=b["name"], ArtToolMajorRevision=b["major"], ArtToolMinorRevision=b["minor"],
                                     UnitsPerMeter=units, Origin=(0.0, 0.0, 0.0), RightVector=b["right"], UpVector=b["up"], BackVector=b["back"]),
                       ExporterInfo=W(S["ExporterInfo"], ExporterName=EXPORTER, ExporterMajorRevision=2, ExporterMinorRevision=5,
                                      ExporterCustomization=0, ExporterBuildNumber=1),
                       FromFileName=source or name, Textures=[], Materials=[], Skeletons=[], VertexDatas=[], TriTopologies=[], Meshes=[], Models=[],
                       TrackGroups=[group],
                       Animations=[W(S["Animation"], Name=source or name, Duration=float(duration), TimeStep=1.0 / 30, Oversampling=0.0, TrackGroups=[group])]))
