# SPDX-License-Identifier: GPL-3.0-or-later
"""make_townspeople: the fitting of a hat on a made-up head, the anim files, the comparison; with a copy of the game's folder, every figure.

    python -I tests/test_make_townspeople.py [<game copy>]"""
import json
import os
import sys
import tempfile
import xml.etree.ElementTree as ET

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "aoe3_blender_tools")]
import hc_scene  # noqa: E402
import make_townspeople as M  # noqa: E402
import townspeople_models as P  # noqa: E402


def refused(fn):
    try:
        fn()
    except SystemExit as exc:
        return bool(exc.code)
    return False


def cloth():
    """The hole under the man's arm is filled with cloth; the driver's coat is blue, with his face and his hands as they were."""
    sheet = np.full((128, 128, 3), 110.)
    sheet[8:30, 99:106] = 0
    sheet[8:40, 5:40] = (220, 160, 110)
    whole = M.mended(sheet)
    assert whole[8:30, 94:112].min() > 100 and np.array_equal(whole[40:], sheet[40:])
    blue = M.livery(whole)
    assert np.array_equal(blue[10:40, 6:40], sheet[10:40, 6:40]) and (blue[60:100, 92:120, 2] > blue[60:100, 92:120, 0] + 15).all()


def rings():
    """A ring holds every point, touches them within the gap, and is the same on both sides when asked."""
    a = np.linspace(0, 2 * np.pi, 40, endpoint=False)
    points = np.c_[.2 * np.cos(a), .26 * np.sin(a)]
    R = P.tight_ring(points, P.angles(6), True)
    e = np.roll(R, -1, 0) - R
    n = np.c_[e[:, 1], -e[:, 0]] / np.linalg.norm(e, axis=1)[:, None]
    room = (n * R).sum(1) - (points @ n.T).max(0)
    assert np.all(room > P.GAP - 1e-6), room                # outside every point
    assert P.widest_space(R, np.stack([points, np.roll(points, -1, 0)], 1)) < .05
    assert all(np.abs(R - q * [-1, 1]).max(1).min() < 1e-6 for q in R), "one side differs from the other"


def cuts():
    """A box cut half way up: nothing above the cut, a closed line of its outline, corners shared by its bones."""
    S = np.array([(x, y, z) for z in (0., 1.) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))], float)
    T = np.array([t for i in range(4) for j in [(i + 1) % 4] for t in ((i, j, i + 4), (j, j + 4, i + 4))])
    f = dict(T=T, U=S[:, :2], B=np.array([[int(z), 0, 0, 0] for z in S[:, 2]]), W=np.tile([1., 0, 0, 0], (8, 1)))
    depth = S[:, 2] - .5
    faces, new = P.cut_head(f, S, np.arange(len(T)), depth)
    all_ = np.r_[S, new["S"]]
    assert all_[faces][..., 2].max() <= .5 + 1e-9
    assert np.allclose(new["W"][:, :2], .5) and np.allclose(new["W"].sum(1), 1)
    line = P.section(S, T, depth)
    assert (np.unique(np.concatenate(line).round(3), axis=0, return_counts=True)[1] % 2 == 0).all()
    assert abs(np.linalg.norm(line[:, 1] - line[:, 0], axis=1).sum() - 8) < 1e-9


def anim_files():
    for name in M.CLIPS:
        x = ET.fromstring(M.anim_file(name, "homecity\\western").split("?>", 1)[1])
        states = [a.text.strip() for a in x.findall("anim")]
        assert {"Idle", "Bored", "Walk"} <= set(states) and len(states) == len(set(states)), (name, states)
        assert (x.find("attachment") is not None) == (name == "coldstream")
        assert x.find("component/assetreference/file").text == f"homecity\\western\\western_{name}"


def comparison():
    with open(M.KNOWN, encoding="utf-8") as fh:
        known = json.load(fh)
    assert {k.split(".")[0][8:] for k in known} == set(M.FILES)
    with tempfile.TemporaryDirectory() as d:
        bad = M.differences(d, known)
        assert bad and all(b.startswith("missing") for b in bad) and not any(b.endswith(".ddt") for b in bad)
        with open(os.path.join(d, "western_lady.xml"), "wb") as fh:
            fh.write(b"x")
        assert "different: western_lady.xml" in M.differences(d, known)
        assert "different: western_lady.xml" not in M.differences(d, {"western_lady.xml": M.fingerprint("western_lady.xml", b"x")})


def with_copy(game):
    """Every figure: under 300 triangles, a closed cut under its hat, the hat on its head, and the published files."""
    with tempfile.TemporaryDirectory() as d:
        report = M.make(hc_scene.Copy(game, d), d, "homecity\\WoL\\western")
        for name, r in report.items():
            assert r["triangles"] < 300 and r["open_ends"] == 0 and r["space"] < .04, (name, r["triangles"], r["open_ends"], r["space"])
        with open(M.KNOWN, encoding="utf-8") as fh:
            bad = M.differences(os.path.join(d, "art", "homecity", "WoL", "western"), json.load(fh))
        assert not bad, bad


if __name__ == "__main__":
    cloth()
    rings()
    cuts()
    anim_files()
    comparison()
    assert refused(lambda: M.main(["--game", "x", "--out", "C:\\Steam\\steamapps\\common\\x"]))
    if sys.argv[1:]:
        with_copy(sys.argv[1])
    print("ok" + ("" if sys.argv[1:] else " (without a game copy: the figures were not made)"))
