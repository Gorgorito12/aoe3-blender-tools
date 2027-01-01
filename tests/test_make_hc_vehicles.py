# SPDX-License-Identifier: GPL-3.0-or-later
"""The trams and carriages of make_hc_vehicles.py: their size, triangles, units and clips; with a copy of the game's folder, their sheets."""
import contextlib
import io
import os
import sys
import tempfile
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "aoe3_blender_tools")]
import hc_vehicle_models as M  # noqa: E402
import hc_vehicle_paint as P  # noqa: E402
import make_hc_vehicles as V  # noqa: E402
import make_townspeople as T  # noqa: E402
from aoe3game import ddt, gr2, gr2_anim as ga, gr2_scene  # noqa: E402


UPRIGHT = ("side", "side_low", "side_high", "end", "dash", "ves_low", "ves_high", "front_low", "front_high", "clear_side", "gable", "back", "front", "panel", "glass", "rail", "lamp")


def lying(v, p, uv, tri):
    """The parts whose picture lies on its side or is a mirror image on a standing face."""
    bad, size = set(), np.array(v.atlas)
    for a, b, c in tri:
        e = np.array([p[b] - p[a], p[c] - p[a]])
        n = np.cross(*e) / np.linalg.norm(np.cross(*e))
        if abs(n[2]) > .75:
            continue
        up = np.array([0, 0, 1.]) - n * n[2]
        up /= np.linalg.norm(up)
        to = lambda d: np.linalg.lstsq(e.T, d, rcond=None)[0] @ (np.array([uv[b] - uv[a], uv[c] - uv[a]]) * size)  # noqa: E731,B023
        u, r = to(up), to(np.cross(up, n))
        at = uv[[a, b, c]].mean(0) * size
        outside = n[:2] @ p[[a, b, c]].mean(0)[:2] > 0          # a thin panel has an inner side, a mirror image of the outer one
        name = next(k for k, (x, y, w, h) in v.regions.items() if x <= at[0] <= x + w and y <= at[1] <= y + h)
        if name in UPRIGHT and (-u[1] < .8 * np.hypot(*u) or name in ("side_low", "dash", "front_low") and outside and r[0] <= 0):
            bad.add(name)
    return bad


def broken(v, p, uv):
    """The walls of several strips whose picture does not run on from one to the next: higher on the wall, higher in the picture."""
    bad, size = set(), np.array(v.atlas)
    for name in ("back", "panel"):
        if name in v.regions:
            x, y, w, h = v.regions[name]
            q = uv * size
            on = (q[:, 0] >= x) & (q[:, 0] <= x + w) & (q[:, 1] >= y) & (q[:, 1] <= y + h)
            z, at = p[on, 2].round(3), q[on, 1].round(1)
            row = [set(at[z == k]) for k in np.unique(z)]
            if any(len(r) > 1 for r in row) or np.any(np.diff([min(r) for r in row]) >= 0):
                bad.add(name)
    return bad


def shapes():
    for name, make in V.VEHICLES.items():
        v = make()
        p, uv, tri, bone, part = v.mesh()
        assert np.isfinite(p).all() and np.isfinite(uv).all(), name
        assert uv.min() >= -1e-6 and uv.max() <= 1 + 1e-6, f"{name}: a corner outside its sheet"
        assert 0 <= tri.min() and tri.max() < len(p), name
        area = np.linalg.norm(np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]]), axis=1) / 2
        assert (area > 1e-6).all(), f"{name}: {(area <= 1e-6).sum()} triangles with no surface"
        assert len(tri) - part.count("traces") < V.LIMIT, f"{name}: {len(tri)} triangles"
        assert abs(p[:, 2].min()) < .02, f"{name}: its lowest point is at {p[:, 2].min():.3f}"
        assert set(bone) <= set(v.bones), name
        assert not broken(v, p, uv), f"{name}: the picture starts again on {sorted(broken(v, p, uv))}"
        assert not lying(v, p, uv, tri), f"{name}: the picture is not upright on {sorted(lying(v, p, uv, tri))}"
        box = [(k, x, y, x + w, y + h) for k, (x, y, w, h) in v.regions.items()]
        for i, (k, a, b, c, d) in enumerate(box):
            assert 0 <= a < c <= v.atlas[0] and 0 <= b < d <= v.atlas[1], (name, k)
            for q, e, f, g, h in box[i + 1:]:
                assert c <= e or g <= a or d <= f or h <= b, f"{name}: {k} and {q} share pixels"


def units():
    """Every triangle is in the unit's file; its parts turn about the right bones; and a clip takes it where it is told."""
    for name, make in V.VEHICLES.items():
        data, n = M.model(name, "a.ddt", "b.ddt")
        assert gr2.crc_ok(data) and n == len(make().mesh()[2]), f"{name}: {n} triangles in its file"
        rig = ga.Rig.of(gr2.load(data).root())
        rest = dict(zip(rig.names, rig.rest_worlds()))
        # a coachman looks where his own model does, ahead: a turn of the bone would seat him sideways
        assert np.allclose(rest["bone_attach_driver"][:3, :3], np.eye(3), atol=1e-5) if "bone_attach_driver" in rest else name == "tram_electric", name
        text = M.anim_file(name, "western", data, clips=[("Idle", "a"), ("Go1", "b")])
        ET.fromstring(text.split("?>", 1)[1])
        assert "<file>b</file>" in text
        assert "Bip01" not in text, name                        # hung by it he sits a quarter of a turn to the side
        for bone in rig.names:
            assert ("attach" in bone) == (f'tobone="{bone}"' in text), (name, bone)
        # a quarter of a turn to the left, 20 metres on, the horses 30 degrees more; the wheels go half a turn
        t = np.linspace(0, 2, 41)
        a, more = np.radians(90) * t / 2, np.radians(30) * t / 2

        def frame(a, x, y):
            m = np.repeat(np.eye(4)[None], len(a), 0)
            m[:, 0, 0], m[:, 0, 1], m[:, 1, 0], m[:, 1, 1], m[:, 0, 3], m[:, 1, 3] = np.cos(a), -np.sin(a), np.sin(a), np.cos(a), x, y
            return m
        body = frame(a, 10 * t, 0 * t)
        team = None
        if name in M.HINGE:
            pin = np.eye(4)
            pin[1, 3] = M.HINGE[name][1]
            team = body @ pin @ frame(more, 0 * t, 0 * t) @ np.linalg.inv(pin)
        clip = ga.Animation.load(M.travel(name, data, "x", t, body, team, {b: np.pi * t / 2 for b in M.wheels(name)}))
        assert abs(clip.duration - 2) < 1e-4, name
        end = dict(zip(rig.names, rig.pose(clip, 2.0)))
        for bone, (q, _turn) in M.pieces(name)[1].items():
            if bone not in rest:
                continue
            want = (team if team is not None and M.turns_with(name, bone) else body)[-1] @ np.r_[q, 1]
            assert np.abs(end[bone][:3, 3] - gr2_scene.to_file([want[:3]], M.UNITS)[0]).max() < .01, (name, bone)
        for bone in M.wheels(name):
            assert end[bone][1, 1] < -.95, f"{name}: {bone} has not gone half a turn"
        t = np.linspace(0, 4, 81)                                # it stops at 2 s: the key before the last one is there to hold it
        clip = ga.Animation.load(M.travel(name, data, "x", t, frame(0 * t, 10 * np.minimum(t, 2), 0 * t)))
        for bone, track in clip.tracks.items():
            k, p = track.position.knots, track.position.controls
            if len(k) > 1:
                assert k[-1] - k[-2] < .051 and np.abs(p[-1] - p[-2]).max() < 1e-4, (name, bone, k[-3:])
    for n in (1, 2):                                         # a track of one or two keys stays as it is
        assert len(M.thin(np.arange(n) * .05, np.eye(n, 3), np.tile([0, 0, 0, 1.], (n, 1)))[0]) == n
    lone = {b for b in M.pieces("brougham")[1] if M.turns_with("brougham", b)}
    assert lone == {"bone_front", "bone_attach_horse_a", "bone_wheel_01", "bone_wheel_02"}, lone


def straps():
    """The reins: flat, from over each saddle to the hand; they add a mesh and leave the bones as they were; and in a bend
    their front end goes with the horse and their back end stays in the hand."""
    from aoe3game import gr2_mesh, gr2_skin
    assert all(sum(w for _b, w in held) == 255 for _q, held, _up, _in in M.HORSE_REIN)
    assert set(M.REINS) == {"brougham", "hansom", "tram_horse"}
    for name in ("brougham", "hansom", "tram_horse"):
        text = M.anim_file(name, "western", M.model(name, "a.ddt", "b.ddt")[0])
        assert f"<include>western\\{M.REINED}.xml" in text, name
    for name in M.REINS:
        plain, _n = M.model(name, "a.ddt", "b.ddt")
        data, more = M.with_reins(name, plain, plain)       # any model will do for the leather
        assert gr2.crc_ok(data) and more <= 24, f"{name}: {more} triangles in its reins"
        was, rig = (ga.Rig.of(gr2.load(d).root()) for d in (plain, data))
        assert was.names == rig.names and np.allclose(was.rest_worlds(), rig.rest_worlds()), name
        mesh = gr2_mesh.read(data)["meshes"]
        assert [m["name"] for m in mesh].count("reins") == 1 and len(mesh) == len(gr2_mesh.read(plain)["meshes"]) + 1, name
        mesh = next(m for m in mesh if m["name"] == "reins")
        assert len(np.reshape(mesh["triangles"], (-1, 3))) == more, name
        paths = M.rein_paths(name)
        assert len(paths) == (4 if name == "tram_horse" else 2), name
        rest = dict(zip(rig.names, rig.rest_worlds()))
        bones = dict(rest)
        hinge = M.HINGE.get(name, (None,))[0]
        turn = np.eye(4)
        if hinge:
            c, w = np.cos(.6), np.sin(.6)
            pin = rest[hinge]
            spin = np.eye(4)
            spin[:3, :3] = [[c, 0, -w], [0, 1, 0], [w, 0, c]]
            turn = pin @ spin @ np.linalg.inv(pin)
            bones[hinge] = turn @ pin
        skeleton = gr2_skin.skeletons(gr2.load(data).root())[0]
        p = gr2_skin.deform(mesh["file_positions"], mesh["vertex_bones4"], mesh["vertex_weights4"], mesh["skin_names"], skeleton, bones)
        near = lambda q: np.linalg.norm(p - q[:3], axis=1).min()  # noqa: B023,E731
        for path in paths:
            front, hand = (np.r_[gr2_scene.to_file([path[k][0]], M.UNITS)[0], 1] for k in (0, -1))
            assert near(turn @ front) < .03 and near(hand) < .03, f"{name}: a strap has let go of the horse or of the hand in a bend"


def sheets(game):
    with tempfile.TemporaryDirectory() as out, contextlib.redirect_stdout(io.StringIO()):
        P.paint(game, out, "TRAM")
        for name, make in V.VEHICLES.items():
            for look in M.LOOKS.get(name, ("",)):
                f = os.path.join(out, name + ("_" + look if look else ""))
                with Image.open(f + ".png") as im:
                    assert im.mode == "RGBA" and im.size == tuple(make().atlas), (name, look, im.size)
                    assert np.asarray(im)[..., :3].std() > 15, f"{name} {look}: an empty sheet"
                if look == M.LOOKS.get(name, ("",))[0]:
                    with Image.open(f + "_sheen.png") as im:
                        a = np.asarray(im)
                        assert a.max() - a.min() > 60, f"{name}: everything shines the same"


def people(game):
    """The coachman's whip is a part of him, with bones of its own; on the tram his feet and his left hand stay where they are while he cracks it; and the
    horse's straps leave its bones as the game's clips want them."""
    import hc_scene
    from aoe3game import gr2_mesh
    count = lambda data, name: next(len(np.reshape(m["triangles"], (-1, 3))) for m in gr2_mesh.read(data)["meshes"] if m["name"] == name)  # noqa: E731
    with tempfile.TemporaryDirectory() as cache:
        copy = hc_scene.Copy(game, cache)
        files, armed = M.coachman(copy)
        drivers = [T.model_file(copy, T.P.figure(copy, who)[0], who, "homecity\\western", alone=True) for who in ("driver", "coachman")]
        child = T.model_file(copy, T.P.figure(copy, T.FILES["sailor_kid"][0])[0], "sailor_kid", "homecity\\western", alone=True)
        sits = M.bound_clip("child", child, copy.expanded(M.SEATED["talkb"] + ".gr2"), kneels=.42)
        horse = copy.expanded(M.STOCK_HORSE + ".gr2")
        shine = ddt.decode(copy.art.read("units\\trade\\stagecoach_horse_b.ddt"))
    man = files[M.COACHMAN + ".gr2"]
    rig = ga.Rig.of(gr2.load(man).root())
    assert count(man, "whip") <= 92 and [b for b in rig.names if "whip" in b] == [b for b, _along in M.WHIP_BONES]
    for name, long in (("_drive", 1), ("_whip", M.ROUND), ("_standing", 1), ("_standing_whip", M.ROUND)):
        clip = ga.Animation.load(files[M.COACHMAN + name + ".gr2"])
        assert abs(clip.duration - long) < 1e-3, name
        poses = [rig.by_name(rig.pose(clip, t)) for t in np.linspace(0, long, 25 if long == 1 else 4 * long + 1)]
        for bone in ("bip01 l hand", "bip01 l foot", "bip01 r foot") if "standing" in name else ("bip01 l foot",):
            assert np.ptp([p[bone][:3, 3] for p in poses], 0).max() < .02, (name, bone)
        held = gr2_scene.to_file([M.HAND["tram_horse" if "standing" in name else ""]], M.UNITS)[0]
        assert all(np.linalg.norm(p["bip01 l hand"][:3, 3] - held) < .12 * M.UNITS for p in poses), f"{name}: the reins end beside his hand"
        if long == M.ROUND:                                 # his right hand leaves its place in the seconds of the cracks, and in no other
            hand = np.array([p["bip01 r hand"][:3, 3] for p in poses])
            off = np.linalg.norm(hand - np.median(hand, 0), axis=1) > .1
            starts = M.CRACKS["standing" if "standing" in name else "seated"]
            inside = np.array([any(c < t < c + M.CRACK for c in starts) for t in np.linspace(0, long, len(off))])
            assert all(off[4 * c:4 * c + 9].any() for c in starts) and not (off & ~inside).any(), name
    whip = lambda data: next(m for m in gr2_mesh.read(data)["meshes"] if m["name"] == "whip")  # noqa: E731
    for dressed in map(armed, drivers):                     # who drives has the same whip in the same hand
        assert np.allclose(whip(dressed)["positions"], whip(man)["positions"], atol=1e-3) and len(gr2_mesh.read(dressed)["meshes"]) == 2
    small = ga.Rig.of(gr2.load(child).root())               # a child sits with the bones of a child
    long = lambda q: [np.linalg.norm(q[k][:3, 3] - q[p][:3, 3]) for k, p in enumerate(small.parents) if p > 0]  # noqa: E731
    clip = ga.Animation.load(sits)
    assert all(np.allclose(long(small.pose(clip, t)), long(small.rest_worlds()), atol=1e-2) for t in (0, clip.duration / 2))
    dull = M.dull_shine(shine)                              # a coat without shine, buckles with a little, the same relief
    assert np.median(dull[..., 0]) == 0 and 20 < dull[..., 0].max() <= M.DULL[2] and np.array_equal(dull[..., 1:], np.asarray(shine)[..., 1:])
    paths = [t.get("FromFileName") for t in gr2.load(M.with_bump(horse, "own_b.ddt")).root().get("Textures")]
    assert "own_b.ddt" in paths and not any(p.lower().endswith("horse_b.ddt") for p in paths), paths
    reined = M.horse_with_reins(horse)
    a, b = (ga.Rig.of(gr2.load(d).root()) for d in (horse, reined))
    assert count(reined, "reins") <= 16 and a.names == b.names and np.array_equal(a.rest_worlds(), b.rest_worlds())


def main(argv):
    shapes()
    units()
    straps()
    if argv:
        sheets(argv[0])
        people(argv[0])
    print("test_make_hc_vehicles: ok" + ("" if argv else " (the sheets need a copy of the game: give its folder)"))


if __name__ == "__main__":
    main(sys.argv[1:])
