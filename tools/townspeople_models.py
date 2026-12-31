# SPDX-License-Identifier: GPL-3.0-or-later
"""The figures of make_townspeople.py: parts of the game's own townspeople put together on one skeleton, with a new hat.

A figure is a dict: P the corners in the file's space, U their texture coordinates (v up), T the triangles, B and W four bones and
weights for each corner, names the bones that B counts, rest the bones' places at rest, basis the file's axes. The shapes are written
in the scene's space (to_scene): metres of the picture, x to the right, the front towards -y, z up."""
import numpy as np

from aoe3game import gr2, gr2_skin

UNITS = "homecity\\homecity_units\\"
MUSKETEER = "units\\infantry_ranged\\musketeer\\"
UPPER_MAN = UNITS + "upper_class_male\\upper_class_male.gr2"
POLICEMAN = UNITS + "middle_class_policeman\\middleclass_policeman.gr2"
PREACHER = UNITS + "middle_class_preacher\\middle_class_preacher.gr2"
LADY = UNITS + "middle_class_female\\middle_class_female.gr2"
CHILD = UNITS + "peasant_class_child_male\\peasant_class_child_male.gr2"
TECH_MAN = UNITS + "tech_guy\\techguy.gr2"
GUARD = MUSKETEER + "musketeer_4age.gr2"
TEXELS = 128                                                # the side of every figure's texture


# ---- parts of figures

def load(copy, key, mesh=None):
    """The largest mesh of a model of the copy, or the largest of that name."""
    model = copy.model(key)
    skeleton = gr2_skin.skeletons(gr2.load(copy.expanded(key)).root())[0]
    q = max((m for m in model["meshes"] if mesh in (None, m["name"])), key=lambda m: len(m["positions"]))
    if q.get("vertex_bones4") is None:
        n = len(q["file_positions"])
        B, W = np.zeros((n, 4), int), np.zeros((n, 4))
        W[:, 0] = 1
    else:
        B, W = np.asarray(q["vertex_bones4"]).astype(int), np.asarray(q["vertex_weights4"], float)
    return dict(P=np.array(q["file_positions"], float), U=np.array(q["uvs"], float), B=B, W=W, names=list(q["skin_names"]),
                T=np.reshape(q["triangles"], (-1, 3)).astype(int), basis=model["basis"],
                rest={b["name"]: np.asarray(b["world"]) for b in skeleton["bones"]})


def low(name):
    return name.lower().replace("bone_", "")


def to_scene(f):
    c, k = gr2_skin.basis_matrix(*f["basis"])
    return f["P"] @ c.T * k


def to_file(f, S):
    c, k = gr2_skin.basis_matrix(*f["basis"])
    return np.asarray(S) / k @ np.linalg.inv(c.T)


def texels(f):
    """The texture coordinates in texels, y down."""
    return f["U"] * [TEXELS, -TEXELS] + [0, TEXELS]


def keep(f, triangles):
    u, i = np.unique(f["T"][triangles], return_inverse=True)
    return dict(f, P=f["P"][u], U=f["U"][u], B=f["B"][u], W=f["W"][u], T=i.reshape(-1, 3))


def without(f, triangles):
    return keep(f, np.setdiff1d(np.arange(len(f["T"])), triangles))


def onto(part, body):
    """The part on the body's skeleton: every corner goes with its bones from one rest pose to the other."""
    at = {low(n): i for i, n in enumerate(body["names"])}
    there = {low(n): m for n, m in body["rest"].items()}
    here = {low(n): m for n, m in part["rest"].items()}
    names, index = list(body["names"]), []
    for n in map(low, part["names"]):
        if n not in at:
            names.append(next(b for b in body["rest"] if low(b) == n))
            at[n] = len(names) - 1
        index.append(at[n])
    P = np.zeros_like(part["P"])
    for b, n in enumerate(map(low, part["names"])):
        m = there[n] @ np.linalg.inv(here[n])
        for k in range(4):
            s = (part["B"][:, k] == b) & (part["W"][:, k] > 0)
            P[s] += part["W"][s, k, None] * (part["P"][s] @ m[:3, :3].T + m[:3, 3])
    return dict(body, P=P, U=part["U"], T=part["T"], W=part["W"], B=np.array(index)[part["B"]], names=names)


def join(body, *parts):
    f = dict(body)
    for p in parts:
        f = dict(f, T=np.r_[f["T"], p["T"] + len(f["P"])], names=max(f["names"], p["names"], key=len),
                 **{k: np.r_[f[k], p[k]] for k in "PUBW"})
    return f


def pieces(S, T):
    """The triangles of each piece that hangs together; corners at one place count as one."""
    group = np.unique(S.round(4), axis=0, return_inverse=True)[1].ravel()
    up = list(range(group.max() + 1))

    def top(x):
        while up[x] != x:
            x = up[x]
        return x
    for a, b, c in group[T]:
        a, b, c = top(a), top(b), top(c)
        up[b] = a
        up[top(c)] = a
    root = np.array([top(x) for x in group[T[:, 0]]])
    return [np.flatnonzero(root == k) for k in np.unique(root)]


def of_size(parts, *sizes):
    return np.concatenate([c for c in parts if len(c) in sizes])


def normals(S, T):
    return np.cross(S[T[:, 1]] - S[T[:, 0]], S[T[:, 2]] - S[T[:, 0]])


def turned_out(S, T, centre):
    """The triangles wound so that they face away from the centre."""
    T = np.array(T)
    bad = (normals(S, T) * (S[T].sum(1) / 3 - centre)).sum(1) < 0
    T[bad] = T[bad][:, ::-1]
    return T


def on_head(f, S, U, T):
    """A new part that hangs from the head alone."""
    B, W = np.zeros((len(S), 4), int), np.zeros((len(S), 4))
    B[:, 0], W[:, 0] = next(i for i, n in enumerate(f["names"]) if low(n) == "bip01 head"), 1
    return dict(f, P=to_file(f, S), U=np.asarray(U, float), T=np.asarray(T, int), B=B, W=W)


def shared(f, corners):
    """The bones of a new corner from [(corner, share)...]: four at most."""
    m = {}
    for i, share in corners:
        for b, w in zip(f["B"][i], f["W"][i]):
            if w * share > 0:
                m[b] = m.get(b, 0) + w * share
    m = sorted(m.items(), key=lambda x: -x[1])[:4]
    s = sum(w for _b, w in m)
    m += [(0, 0)] * (4 - len(m))
    return [b for b, _w in m], [w / s for _b, w in m]


def inside(f):
    """The back of the head lies on the right border of the texture, where the filter mixes in the other side: one texel in."""
    U = f["U"].copy()
    U[:, 0] = np.minimum(U[:, 0], 1 - 1 / TEXELS)
    return dict(f, U=U)


# ---- hats, before they are fitted

def angles(n):
    return np.arange(n) * 2 * np.pi / n - np.pi / 2 + np.pi / n


def oval(c, a, rx, ry, z):
    return np.c_[c[0] + rx * np.cos(a), c[1] + ry * np.sin(a), np.broadcast_to(z, len(a))]


def brimmed_hat(f, c, crown, brim, h, curl, drop, n=7, tilt=0., base=3.30, side=(.30, .58, .47, .675), top=(.392, .505, .70, .985), taper=.86):
    """The crown's sides and top, and a brim seen from both sides. c: its middle (x, y); crown and brim: half-widths (x, y)."""
    a = angles(n)
    A, B, C = oval(c, a, *crown, base), oval(c, a, crown[0] * taper, crown[1] * taper, base + h), oval(c, a, *brim, base)
    C[:, 2] += curl * np.abs(np.cos(a)) ** 2 - drop * np.abs(np.sin(a))
    for r in (A, B, C):
        r[:, 2] += -tilt * (r[:, 1] - c[1])
    seam = np.argsort(np.mod(a - np.pi / 2, 2 * np.pi))      # at the back
    S, U, T = [], [], []
    for k in range(n + 1):
        u = side[0] + (side[1] - side[0]) * k / n
        S += [A[seam[k % n]], B[seam[k % n]]]
        U += [(u, side[2]), (u, side[3])]
    for k in range(0, 2 * n, 2):
        T += [(k, k + 1, k + 2), (k + 1, k + 3, k + 2)]

    def flat(r):
        return np.c_[top[0] + (top[1] - top[0]) * np.abs(r[:, 0] - c[0]) / brim[0],
                     top[2] + (top[3] - top[2]) * (r[:, 1] - c[1] + brim[1]) / (2 * brim[1])]
    m = len(S)
    T += [(m, m + i, m + i + 1) for i in range(1, n - 1)]
    b = m + n
    S, U = np.array([*S, *B, *A, *C]), np.array([*U, *flat(B), *flat(A), *flat(C)])
    up = []
    for i in range(n):
        j = (i + 1) % n
        up += [(b + i, b + n + i, b + j), (b + n + i, b + n + j, b + j)]
    up = np.array(up)
    T = turned_out(S, T, np.array([c[0], c[1], base - .1]))
    under = normals(S, up)[:, 2] < 0
    up[under] = up[under][:, ::-1]
    return on_head(f, S, U, np.r_[T, up, up[:, ::-1]])


def bearskin(f, c=(0, .075), n=7):
    a = angles(n)
    rings = [oval(c, a, rx, ry, z - t * np.sin(a)) for rx, ry, z, t in ((.215, .275, 3.17, .05), (.275, .315, 3.42, .02), (.215, .25, 3.70, 0))]
    u0, u1, v0, v1 = .385, .615, .775, .995
    S, U, T, q = [], [], [], n + 1
    for r, v in zip(rings, (v0, v0 + .6 * (v1 - v0), v1)):
        for k in range(q):
            S.append(r[k % n])
            U.append((u0 + (u1 - u0) * k / n, v))
    for b in [j * q + k for j in range(2) for k in range(n)]:
        T += [(b, b + 1, b + q), (b + 1, b + q + 1, b + q)]
    m, um, vm = len(S), (u0 + u1) / 2, (v0 + v1) / 2
    S = np.array([*S, *rings[2], [c[0], c[1], 3.80]])
    U += [(um + .09 * np.cos(x), vm + .09 * np.sin(x)) for x in a] + [(um, vm)]
    T += [(m + k, m + (k + 1) % n, m + n) for k in range(n)]
    return on_head(f, S, U, turned_out(S, T, np.array([c[0], c[1], 3.4])))


def mortarboard(f, c=(0, .03), n=6):
    """The skull part, the board seen from both sides, and the tassel."""
    a = np.arange(n) * 2 * np.pi / n
    A, B = oval(c, a, .205, .27, 3.15), oval(c, a, .19, .245, 3.34)
    A[:, 2] -= .10 * np.sin(a)
    h, z = .36, 3.35
    board = np.c_[np.array([[0, -h * 1.15], [h * 1.08, 0], [0, h * 1.15], [-h * 1.08, 0]]) + c, np.full(4, z)]
    board[:, 2] -= .10 * (board[:, 1] - c[1])
    S = np.array([*A, *B, *board, *board, (0, c[1], z + .02), (.33, c[1] - .10, z + .01), (.35, c[1] - .12, z - .27), (.30, c[1] - .06, z - .27)], float)
    square = [(.394, .74), (.498, .74), (.498, .96), (.394, .96)]
    U = [(.33 + .24 * (k / (n - 1)), v) for v in (.48, .66) for k in range(n)] + square + square + [(.02, .985)] * 4
    T = []
    for k in range(n):
        j = (k + 1) % n
        T += [(k, j, n + k), (j, n + j, n + k)]
    b = 2 * n
    flat = [(b, b + 1, b + 2), (b, b + 2, b + 3), (b + 4, b + 6, b + 5), (b + 4, b + 7, b + 6)]
    if normals(S, np.array(flat[:1]))[0, 2] <= 0:
        flat = [t[::-1] for t in flat]
    tassel = [(b + 9, b + 10, b + 11), (b + 11, b + 10, b + 9)]
    return on_head(f, S, U, np.r_[turned_out(S, T, np.array([c[0], c[1], 3.3])), flat, tassel])


def flat_cap(f, top, middle, n=6, cloth=(.40, .50)):
    """top: the height of the head's top; middle: the head's middle (x, y); cloth: the middle of its cloth in the texture."""
    a = np.arange(n) * 2 * np.pi / n
    A = oval((0, .03), a, .205, .26, 3.24 - .10 * np.sin(a))
    B = oval((0, .05), a, .27, .31, 3.36 - .12 * np.sin(a))
    peak = [[-.155, -.175, 3.335], [.155, -.175, 3.335], [.12, -.42, 3.285], [-.12, -.42, 3.285]]
    S = np.array([*A, *B, [0, .01, 3.45], *peak]) + (middle[0], middle[1] - .03, top - 3.36)
    T = []
    for k in range(n):
        j = (k + 1) % n
        T += [(k, j, n + k), (j, n + j, n + k), (n + k, n + j, 2 * n)]
    m = 2 * n + 1
    T = np.r_[turned_out(S, T, np.array([middle[0], middle[1], 3.2])), [(m, m + 1, m + 2), (m, m + 2, m + 3), (m, m + 2, m + 1), (m, m + 3, m + 2)]]
    rim = [(.40 + .055 * np.cos(x), .50 + .05 * np.sin(x)) for x in a]
    U = [*rim, *[((u - .4) * .8 + .4, (v - .50) * .8 + .50) for u, v in rim], (.40, .50), (.36, .47), (.44, .47), (.44, .53), (.36, .53)]
    return on_head(f, S, np.array(U) + cloth - (.40, .50), T)


# ---- the figures

def policeman_head(copy, body):
    p = load(copy, POLICEMAN)
    c = next(c for c in pieces(to_scene(p), p["T"]) if len(c) == 48)
    u = p["U"][p["T"][c]].mean(1)
    return onto(keep(p, c[(u[:, 1] > .64) & (u[:, 0] < .40)]), body)


def under_hat(f, base, c, crown, tilt, gap):
    """Without the triangles of the head that a hat covers whole."""
    S = to_scene(f)
    hidden = (S[:, 2] > base - tilt * (S[:, 1] - c[1]) + gap) & (((S[:, 0] - c[0]) / crown[0]) ** 2 + ((S[:, 1] - c[1]) / crown[1]) ** 2 < 1)
    return keep(f, np.flatnonzero(~hidden[f["T"]].all(1)))


def man_bare(copy):
    """The upper class man without the tails of his coat and with the policeman's head."""
    f = load(copy, UPPER_MAN)
    S, T = to_scene(f), f["T"]
    u = f["U"][T].mean(1)
    tails = (u[:, 0] > .70) & (S[T][:, :, 2].min(1) < .5) & (u[:, 1] < .40) & (u[:, 1] > .2)
    tails[of_size(pieces(S, T), 56)] = True                 # and his own head
    f = keep(f, np.flatnonzero(~tails))
    S = to_scene(f)
    hem = (f["U"][:, 0] > .70) & (S[:, 2] > 1.0) & (S[:, 2] < 1.12) & (f["U"][:, 1] > .2)
    S[hem, 2] = .93 + .10 * np.clip(-S[hem, 1] / .2, 0, 1)
    S[hem & (S[:, 1] < -.1), 1] += .05
    f = dict(f, P=to_file(f, S))
    # the top of the shoulders wears the coat's cloth, not the shirt's
    q = f["U"][f["T"]]
    top = np.flatnonzero((np.abs(q - (.609, .992)).max(-1) < .004).any(1) & (q[..., 0].max(1) > .73))
    corners, n, T = f["T"][top].reshape(-1), len(f["P"]), f["T"].copy()
    T[top] = np.arange(n, n + len(corners)).reshape(-1, 3)
    f = dict(f, P=np.r_[f["P"], f["P"][corners]], U=np.r_[f["U"], np.tile([(.765, .35), (.80, .35), (.78, .42)], (len(top), 1))],
             B=np.r_[f["B"], f["B"][corners]], W=np.r_[f["W"], f["W"][corners]], T=T)
    return join(f, policeman_head(copy, f))


def man(copy):
    """In a homburg."""
    f = man_bare(copy)
    return join(f, brimmed_hat(f, (0, .035), (.212, .272), (.325, .40), .235, .06, .025, tilt=.19, base=3.245, taper=.80))


def driver(copy):
    """The man in a cap with a peak: he drives a tram."""
    f = man_bare(copy)
    head = to_scene(f)[policeman_corners(f)]
    return join(f, flat_cap(f, head[:, 2].max(), (head.min(0) + head.max(0))[:2] / 2, cloth=(.39, .60)))


def coachman(copy):
    """The man in a top hat: he drives a carriage."""
    f = man_bare(copy)
    return join(f, brimmed_hat(f, (0, .030), (.205, .262), (.300, .372), .46, .045, .02, tilt=.17, base=3.245, taper=.93))


def policeman_corners(f):
    S = to_scene(f)
    return np.unique(f["T"][of_size([c for c in pieces(S, f["T"]) if S[f["T"][c]][..., 2].max() > S[:, 2].max() - .1], 29)])


def guard(copy):
    """The Imperial musketeer without his pack, with his coat closed; a bearskin."""
    f = load(copy, GUARD)
    f = without(f, of_size(pieces(to_scene(f), f["T"]), 22))
    S = to_scene(f)
    vee = (np.abs(S[f["T"]] - (0, -.1, 1.57)).max(-1) < .03).any(1) & (np.abs(f["U"][f["T"]].mean(1) * TEXELS - (102, 39.7)).max(-1) < 3)
    f = keep(f, np.flatnonzero(~vee))
    S = to_scene(f)
    c = [int(np.argmin(np.abs(S - p).sum(1))) for p in ((-.17, -.18, 1.83), (.17, -.18, 1.83), (-.30, -.22, 1.30), (.30, -.22, 1.30))]
    P = np.r_[S[c], [[0, -.275, 1.27]]]
    P[:2, 1] -= .012
    B, W = np.zeros((5, 4), int), np.zeros((5, 4))
    B[:4], W[:4] = f["B"][c], f["W"][c]
    B[4], W[4] = shared(f, [(c[3], .5), (c[2], .5)])         # the middle of the hem goes half with each side
    U = np.array([(94, 84), (110, 84), (88, 108), (114, 108), (101.5, 108)]) / TEXELS * (1, -1) + (0, 1)
    front = dict(f, P=to_file(f, P), U=U, B=B, W=W, T=turned_out(P, [(0, 1, 4), (0, 4, 2), (1, 3, 4)], np.array([0, .4, 1.5])))
    return join(f, front, bearskin(f))


def kid(copy):
    """The game's boy with wide trouser legs down to the shoe; a round hat worn at the back."""
    f = load(copy, CHILD)
    f = without(f, of_size(pieces(to_scene(f), f["T"]), 8))
    S = to_scene(f)
    u, q = f["U"][f["T"]].mean(1), S[f["T"]][:, :, 2]
    hem = (f["U"][:, 0] > .5) & (f["U"][:, 1] < .5) & (S[:, 2] < .64)
    shins = (u[:, 0] < .36) & (u[:, 1] < .29) & (q.max(1) > .42) & (q.min(1) > .12)
    for s in (-1, 1):
        foot = S[(np.sign(S[:, 0]) == s) & (S[:, 2] < .35) & (S[:, 2] > .12) & (f["U"][:, 0] < .36)][:, :2].mean(0)
        leg = hem & (np.sign(S[:, 0]) == s)
        p = S[leg]
        c = p[:, :2].mean(0)
        S[leg] = np.c_[(c + foot) / 2 + (p[:, :2] - c) * 1.12, .13 + (p[:, 2] - p[:, 2].min()) * .3]
    f = keep(dict(f, P=to_file(f, S)), np.flatnonzero(~shins))
    f = under_hat(f, 2.44, (0, .09), (.30, .34), .34, -.03)
    cloth = (.40, .48, .10, .60)
    return join(f, brimmed_hat(f, (0, .09), (.175, .225), (.33, .375), .135, .03, .02, n=6, tilt=.34, base=2.44, taper=.92, side=cloth, top=cloth))


# where the lady's hair stood out over the brim: its top, its sides and the point of the bun, and where they go
HAIR = [((0, .105, 3.178), (0, .045, 3.095)), ((0, -.045, 3.363), (0, -.105, 3.195)),
        ((.205, -.074, 3.234), (.198, -.085, 3.185)), ((-.207, -.074, 3.234), (-.200, -.085, 3.185))]


def lady(copy):
    """The middle class lady without her cuffs and the floor of her skirt; a straw hat."""
    f = load(copy, LADY)
    S = to_scene(f)
    u, n = f["U"][f["T"]].mean(1), normals(S, f["T"])
    cuffs = (u[:, 1] < .19) & (u[:, 0] < .41)
    floor = (S[f["T"]][:, :, 2].max(1) < .30) & (np.abs(n[:, 2]) > .75 * np.linalg.norm(n, axis=1))
    f = keep(f, np.flatnonzero(~cuffs & ~floor))
    cloth = (.02, .36, .03, .16)
    f = join(f, brimmed_hat(f, (0, -.02), (.165, .205), (.31, .35), .13, .03, .05, n=6, tilt=.16, base=3.265, side=cloth, top=cloth))
    S = to_scene(f)
    middle = np.r_[(S.min(0) + S.max(0))[:2] / 2, 0]
    P = f["P"].copy()
    for old, new in HAIR:
        P[np.abs(S - middle - old).max(1) < .004] = to_file(f, new + middle)
    f = inside(dict(f, P=P))
    # a corner of the throat read the collar: it reads the skin above it
    t, head = texels(f), np.zeros(len(P), bool)
    head[f["T"][to_scene(f)[f["T"]][..., 2].min(1) > 2.8]] = True
    U = f["U"].copy()
    U[head & (t[:, 0] < 30) & (t[:, 1] > 41) & (t[:, 1] < 50), 1] = 1 - 40.6 / TEXELS
    return dict(f, U=U)


def scholar(copy):
    """The upper class man's coat as an open gown over a cassock, on the skeleton of the man with the books; a mortarboard."""
    body = load(copy, TECH_MAN, "middle class Male")
    f = load(copy, UPPER_MAN)
    f = without(f, of_size(pieces(to_scene(f), f["T"]), 56))
    S, U = to_scene(f), f["U"]
    side, coat = np.sign(S[:, 0]), U[:, 0] > .685
    edge = coat & (U[:, 0] < .735) & (S[:, 2] < 1.25) & (S[:, 1] < 0)
    S[edge, 0] = side[edge] * np.where(S[edge, 2] < .6, .17, .19)
    S[edge, 1] = np.where(S[edge, 2] < .6, -.36, -.33)
    S[coat & (S[:, 2] < .6) & ~edge, :2] *= 1.12
    S[coat & (S[:, 2] < .6), 2] -= .12
    # wide sleeves: the ring at the wrist opens downwards and back
    ring = (U[:, 0] < .285) & (U[:, 1] > .25) & (U[:, 1] < .66)
    gusset = (U[:, 0] > .68) & (U[:, 0] < .8) & (U[:, 1] < .16) & (U[:, 1] > .03)
    for part, below in ((ring, 2.02), (gusset, np.inf)):
        for s in (-1, 1):
            w = part & (side == s) & (S[:, 2] < below)
            m = S[w].mean(0)
            S[w] = m + (S[w] - m) * (1.5, 1.65, 1.0) - (0, 0, .05)
    f = dict(f, P=to_file(f, S))
    u = U[f["T"]].mean(1)
    f = keep(f, np.flatnonzero(~((u[:, 0] > .34) & (u[:, 0] < .68) & (u[:, 1] < .46) & (S[f["T"]][:, :, 2].min(1) > .62))))      # trousers
    S = to_scene(f)
    front = (f["U"][:, 0] > .685) & (f["U"][:, 0] < .735) & (S[:, 1] < 0)
    # the cassock, one pleated piece between the coat's two edges: each corner shares the bones of both sides by its place
    P, V, B, W = [], [], [], []
    for (lo, hi), v, depth in (((0, .6), .03, 1.), ((.6, 1.3), .24, .8), ((1.5, 1.8), .44, .25)):
        a, b = (min(np.flatnonzero(front & (np.sign(S[:, 0]) == s) & (S[:, 2] >= lo) & (S[:, 2] < hi)), key=lambda i: S[i, 1]) for s in (-1, 1))
        for x, fold in ((0, .018), (.27, .035 * depth), (.5, -.095 * depth), (.73, .035 * depth), (1, .018)):
            p = S[a] * (1 - x) + S[b] * x + (0, fold, 0)
            P.append(p * (.74, 1, 1) + (0, .035, .13) if lo == 1.5 else p)                   # the top goes up under the waistcoat
            V.append((.40 + .24 * x, v))
            bones, weights = shared(f, [(a, 1 - x), (b, x)])
            B.append(bones)
            W.append(weights)
    T = [t for q in (0, 1, 2, 3, 5, 6, 7, 8) for t in ((q, q + 1, q + 5), (q + 1, q + 6, q + 5))]
    P = np.array(P)
    cassock = dict(f, P=to_file(f, P), U=np.array(V), B=np.array(B), W=np.array(W), T=turned_out(P, T, np.array([0, .6, 1.0])))
    f = onto(join(f, cassock), body)
    head = under_hat(policeman_head(copy, body), 3.30, (0, .03), (.19, .25), .10, .03)
    index = np.array([next(i for i, x in enumerate(f["names"]) if low(x) == low(n)) for n in head["names"]])
    f = join(f, dict(head, names=f["names"], B=index[head["B"]]))
    return join(f, mortarboard(f))


def worker(copy):
    """The preacher without his hat and tails, his hair shorter; a flat cap."""
    f = load(copy, PREACHER, "middle_class_preacher")
    S, parts, t = to_scene(f), pieces(to_scene(f), f["T"]), texels(f)
    head = np.unique(f["T"][of_size(parts, 26)])
    middle, top, c = (S[head].min(0) + S[head].max(0)) / 2, S[head][:, 2].max(), S[head].mean(0)
    old = S[head].copy()
    for at, rise, narrow in (((37.4, 40.4), .09, .90), ((45.8, 34.3), .05, .96)):          # the lower corners of the hair: up and in
        for p in {tuple(S[i].round(4)) for i in head if np.abs(t[i] - at).max() < .6}:
            S[head[np.abs(old - p).max(1) < .002]] = [c[0] + (p[0] - c[0]) * narrow, c[1] + (p[1] - c[1]) * narrow, p[2] + rise]
    S[[i for i in head if np.abs(t[i] - (67, 87)).max() < 1.2 and S[i, 2] < 2.95], 2] += .13        # or the neck's open top shows below it
    f = without(dict(f, P=to_file(f, S)), of_size(parts, 20, 8))
    return inside(join(f, flat_cap(f, top, middle)))


# ---- the hats sit on the heads

# hairline, temple, temple, nose: texels, y down
FACES = dict(policeman=[(12, 13), (1, 17), (23, 17), (12, 26.5)], preacher=[(11.7, 13.6), (0, 15.4), (23.4, 15.4), (11.8, 25.6)],
             boy=[(12, 7), (0, 14), (24, 14), (12, 26)], woman=[(12, 9), (0, 13), (24, 13), (12, 25)],
             musketeer=[(114.2, 7.4), (124, 7.4), (105.4, 7.4), (114.2, 17.4)])


class Hat:
    def __init__(self, make, kind, corners, head, face, row, slope, cloth, turns=False):
        """head: triangles of the head's piece; row: the texel row of the forehead where the hat passes; slope: how much lower it goes
        for each metre towards the back; cloth: a texel of the hat for its closed underside; turns: the head looks to one side."""
        self.make, self.kind, self.n, self.head, self.face = make, kind, corners, head, np.array(FACES[face], float)
        self.row, self.slope, self.cloth, self.turns = row, slope, cloth, turns


HATS = {"man": Hat(man, "brim", 7, 29, "policeman", 18.2, .19, (.46, .60)),
        "driver": Hat(driver, "cap", 6, 29, "policeman", 17.4, .19, (.39, .60)),
        "coachman": Hat(coachman, "brim", 7, 29, "policeman", 18.2, .17, (.46, .60)),
        "guard": Hat(guard, "bearskin", 7, 24, "musketeer", None, .10, (.50, .80)),
        "scholar": Hat(scholar, "board", 6, 29, "policeman", 17.0, .13, (.42, .52), True),
        "kid": Hat(kid, "brim", 6, 34, "boy", 16.2, .17, (.44, .35)),
        "lady": Hat(lady, "brim", 6, 34, "woman", 13.6, .13, (.19, .05)),
        "worker": Hat(worker, "cap", 6, 26, "preacher", 17.0, .20, (.40, .50), True)}
CORNERS = dict(brim=lambda n: 5 * n + 2, bearskin=lambda n: 4 * n + 4, board=lambda n: 2 * n + 12, cap=lambda n: 2 * n + 5)
INSIDE = .020                                               # how far the head goes on inside the hat
GAP = .004                                                  # between the head and the hat


def on_face(S, T, t, texel, nose):
    """The place of a texel on the face: the triangles that meet at the tip of the nose."""
    best = None
    for q in T:
        m = np.c_[t[q], np.ones(3)].T
        if np.abs(t[q] - nose).max(1).min() < .3 and abs(np.linalg.det(m)) >= 1e-6:
            w = np.linalg.solve(m, [*texel, 1.])
            if w.min() > -.02 and (best is None or w.min() > best[0]):
                best = w.min(), w @ S[q]
    return best[1]


def cut_head(f, S, head, depth):
    """The head without what lies above depth 0. A triangle that crosses it is cut there, and its texture and bones with it."""
    made, new = {}, dict(S=[], U=[], B=[], W=[])

    def middle(a, b):
        a, b = min(a, b), max(a, b)
        if (a, b) not in made:
            made[a, b] = len(S) + len(new["S"])
            w = depth[a] / (depth[a] - depth[b])
            new["S"].append(S[a] + (S[b] - S[a]) * w)
            new["U"].append(f["U"][a] + (f["U"][b] - f["U"][a]) * w)
            bones, weights = shared(f, [(a, 1 - w), (b, w)])
            new["B"].append(bones)
            new["W"].append(weights)
        return made[a, b]
    T = []
    for t in f["T"][head]:
        q = []
        for a, b in zip(map(int, t), map(int, np.roll(t, -1))):
            if depth[a] <= 0:
                q.append(a)
            if (depth[a] <= 0) != (depth[b] <= 0):
                q.append(middle(a, b))
        T += [(q[0], q[i], q[i + 1]) for i in range(1, len(q) - 1)]
    return np.array(T), {k: np.array(v) for k, v in new.items()}


def section(S, T, depth):
    """The line where the surface crosses depth 0, as pairs of points (x, y)."""
    out = []
    for t in T:
        p = [S[a] + (S[b] - S[a]) * (depth[a] / (depth[a] - depth[b])) for a, b in zip(t, np.roll(t, -1)) if (depth[a] <= 0) != (depth[b] <= 0)]
        if len(p) == 2:
            out.append(p)
    return np.array(out)[..., :2]


def turn(a, b):
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def tight_ring(points, angle, both_sides_alike):
    """The smallest polygon round the points, counterclockwise, with as many corners as angles. The corners may slide."""
    n, D = len(angle), np.c_[np.cos(angle), np.sin(angle)]
    twin = np.array([int(np.argmin(np.abs(D - d * [-1, 1]).sum(1))) for d in D])
    centre = np.abs(D[:, 0]) <= 1e-6
    p = np.r_[points, points * [-1, 1]] if both_sides_alike else points

    def edges(R):
        e = np.roll(R, -1, 0) - R
        return e, np.c_[e[:, 1], -e[:, 0]]

    def fix(R):
        if both_sides_alike:
            R = (R + R[twin] * [-1, 1]) / 2
            R[centre, 0] = 0
        e, N = edges(R)
        h = (N * R).sum(1)
        if (h <= 1e-5).any() or (np.linalg.norm(e, axis=1) < .06).any() or (turn(e, np.roll(e, -1, 0)) < -1e-9).any():
            return None
        return R * ((p @ N.T) / h).max()

    def area(R):
        return .5 * turn(R, np.roll(R, -1, 0)).sum()
    found = []
    for seed in range(3):
        rng = np.random.default_rng(seed)
        R = fix(D * np.abs(points).max(0) * 1.2)
        a = area(R)
        for q in range(14000):
            Z = fix(R + rng.normal(0, .05 * .9995 ** q + .0006, (n, 2)) * (rng.random((n, 1)) < .5))
            if Z is not None and area(Z) < a:
                R, a = Z, area(Z)
        found.append((a, R))
    R = min(found, key=lambda x: x[0])[1]
    N = edges(R)[1]
    N /= np.linalg.norm(N, axis=1)[:, None]
    h = (N * R).sum(1) + GAP
    return np.array([np.linalg.solve(np.array([N[i - 1], N[i]]), [h[i - 1], h[i]]) for i in range(n)])


def widest_space(R, line):
    """Between a ring and the head's line, along the ring."""
    a = np.concatenate([p + (q - p) * np.linspace(0, 1, 24)[:, None] for p, q in zip(R, np.roll(R, -1, 0))])
    p, e = line[:, 0], line[:, 1] - line[:, 0]
    w = np.clip(((a[:, None] - p) * e).sum(2) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
    return np.linalg.norm(a[:, None] - (p + w[..., None] * e), axis=2).min(1).max()


def figure(copy, name):
    """The figure with its hat fitted: the head is cut just inside the hat, the hat's lower ring goes round that cut and touches it,
    the hat is closed underneath and hangs from the bone that carries the head. Also {what was measured}."""
    hat = HATS[name]
    f, k = hat.make(copy), hat.n
    S, T, t = to_scene(f), f["T"], texels(f)
    h0 = len(S) - CORNERS[hat.kind](k)                      # the hat's corners are the last ones
    of_hat = (T >= h0).all(1)
    head, = [c for c in pieces(S, T) if len(c) == hat.head and not of_hat[c].any() and S[T[c]][..., 2].max() > S[:, 2].max() - .7]
    # the ring's plane: z = z0 - slope * y
    brow = np.array([0, -.20, 3.215]) if hat.row is None else on_face(S, T, t, (hat.face[0, 0], hat.row), hat.face[3])
    z0, slope = brow[2] + hat.slope * brow[1], hat.slope
    depth = S[:, 2] - (z0 - slope * S[:, 1])
    line, line_in = section(S, T[head], depth), section(S, T[head], depth - INSIDE)
    points = np.concatenate([*line, *line_in])
    c = (points.min(0) + points.max(0)) / 2
    yaw = 0.
    if hat.turns:                                           # the way the head looks: its temples
        v = np.subtract(*(on_face(S, T, t, hat.face[i], hat.face[3])[:2] for i in (1, 2)))
        v *= np.sign(v[0])
        yaw = float(np.arctan2(v[1], v[0]))
    Q = np.array([[np.cos(yaw), -np.sin(yaw)], [np.sin(yaw), np.cos(yaw)]])
    points = (points - c) @ Q
    c2 = (points.min(0) + points.max(0)) / 2
    H = S[h0:]
    A = H[-2 * k:-k] if hat.kind == "brim" else H[:k]       # its lower ring as it was drawn
    ca = A[:, :2].mean(0)
    angle = np.arctan2(*((A[:, :2] - ca) / np.ptp(A[:, :2], axis=0)).T[::-1])
    tries = []
    for more in (0, np.pi / k) if hat.kind in ("brim", "board") else (0,):
        R = (tight_ring(points - c2, angle + more, not hat.turns) + c2) @ Q.T + c
        tries.append((widest_space(R, line), R))
    space, R = min(tries, key=lambda x: x[0])
    ring = np.c_[R, z0 - slope * R[:, 1]]
    new = fit_hat(hat, H, A, ring, slope, z0, Q)
    faces, cut = cut_head(f, S, head, depth - INSIDE)
    skull = [i for i in np.unique(T[head]) if S[i, 2] > S[T[head]][..., 2].max() - .45][0]
    B, W = f["B"].copy(), f["W"].copy()
    B[h0:], W[h0:] = f["B"][skull], f["W"][skull]
    n = len(S) + len(cut["S"])
    lid = np.array([(n, n + i, n + i + 1) for i in range(1, k - 1)])
    S2 = np.r_[S[:h0], new, cut["S"], ring]
    keep_ = np.ones(len(T), bool)
    keep_[head] = False
    out = dict(f, P=to_file(f, S2), U=np.r_[f["U"], cut["U"], np.tile([hat.cloth], (k, 1))], T=np.r_[T[keep_], faces, lid],
               B=np.r_[B, cut["B"], np.tile(f["B"][skull], (k, 1))], W=np.r_[W, cut["W"], np.tile(f["W"][skull], (k, 1))])
    face_out(out["T"], S2, h0, len(S), len(lid), np.r_[ring, new[:k] if hat.kind != "brim" else new[:0]].mean(0) + [0, 0, .05],
             np.sign((normals(S, T[head]) * (S[T[head]].mean(1) - S[np.unique(T[head])].mean(0))).sum()))
    ends = np.unique(np.concatenate(line).round(3), axis=0, return_counts=True)[1]
    return keep(out, np.arange(len(out["T"]))), dict(space=space, open_ends=int((ends % 2).sum()))


def fit_hat(hat, H, A, ring, slope, z0, Q):
    """The hat's corners once its lower ring A is the new ring: the rest keeps its distances from it."""
    k, new, ca, cr = hat.n, H.copy(), A[:, :2].mean(0), ring[:, :2].mean(0)
    old_slope = -np.linalg.lstsq(np.c_[A[:, 1], np.ones(k)], A[:, 2], rcond=None)[0][0]

    def follow(source):
        for i in range(k):
            away, there = A[i, :2] - ca, ring[i, :2] - cr
            d = source[i] - A[i]
            b = there / np.linalg.norm(there) * (d[:2] @ (away / np.linalg.norm(away)))
            new[np.abs(H - source[i]).max(1) < 1e-5] = ring[i] + np.r_[b, d[2] + (old_slope * d[1] - slope * b[1])]
    follow(A)                                               # all there is to do for a bearskin: only its lower edge comes in to the head
    if hat.kind == "brim":
        follow(H[2 * (k + 1):2 * (k + 1) + k])
        follow(H[-k:])
    elif hat.kind == "board":                               # the skull part ends all round in the plane of the board
        up = .17
        new[k:2 * k, :2] = cr + (ring[:, :2] - cr) * .94
        new[k:2 * k, 2] = z0 - slope * new[k:2 * k, 1] + up
        X = H[2 * k:] - H[2 * k:2 * k + 4].mean(0)
        tilt = np.linalg.lstsq(np.c_[X[:4, 1], np.ones(4)], X[:4, 2], rcond=None)[0][0]
        xy = cr + X[:, :2] @ Q.T
        new[2 * k:] = np.c_[xy, z0 - slope * xy[:, 1] + up + .002 + X[:, 2] - tilt * X[:, 1]]
    elif hat.kind == "cap":
        follow(H[k:2 * k])
        new[2 * k] = np.r_[new[k:2 * k, :2].mean(0), H[2 * k, 2] - A[:, 2].mean() + ring[:, 2].mean()]
        # the peak begins inside the cap, over the brow, and stands out from it
        at = (new[:k, :2] - cr) @ Q
        first = int(np.argmin(at[:, 1]))
        sides = sorted(((first - 1) % k, (first + 1) % k), key=lambda i: at[i, 0])
        second = min(sides, key=lambda i: at[i, 1])
        flat = at[second, 1] - at[first, 1] < .03           # an edge of the cap in front, or a corner
        ends = sorted((first, second), key=lambda i: at[i, 0]) if flat else sides
        middle = (new[first] + new[second]) / 2 if flat else new[first]
        left, right = (middle + (new[i] - middle) * (.92 if flat else .72) for i in ends)
        for i, start, x, y, z in ((-4, left, .012, 0, .014), (-3, right, -.012, 0, .014), (-2, middle, .105, -.145, -.030), (-1, middle, -.105, -.145, -.030)):
            new[i] = start + np.r_[Q @ [x, y], z]
    return new


def face_out(T, S, h0, h1, lid, centre, way):
    """Every face of the hat with one side looks out, and the lid (the last faces) looks down. way: 1 or -1, as the head is wound."""
    place = [tuple(sorted(map(tuple, S[t].round(4)))) for t in T]
    n = normals(S, T)
    for i in np.flatnonzero((T >= h0).all(1) & (T < h1).all(1)):
        if place.count(place[i]) == 1 and n[i] @ (S[T[i]].mean(0) - centre) * way < 0:
            T[i] = T[i][::-1]
    for i in range(len(T) - lid, len(T)):
        if n[i, 2] * way > 0:
            T[i] = T[i][::-1]
