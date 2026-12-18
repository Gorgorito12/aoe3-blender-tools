# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a model's skin and skeleton before it goes to the game (aoe3game/skin_check.py): vertices
with no weight, more than four bones a vertex, byte weights that do not add up to 255, the bone count
against the measured models of its kind, one root, bones with no length. Each rule is ok, found
(ERROR, WARNING or INFO) or not checked, with the reason: a compressed file, or weights in a layout
this reader does not know, are never called ok.

    python -I tools/check_skin.py <model.gr2|folder> [...] [--kind units] [--profile <models.json>]
        [--json <report.json>] [--quiet] [--poses [--sheet <png>]]

A folder is read with its subfolders; files with neither a mesh nor a skeleton (animations) are left
out. --kind names the group of profiles/models.json the bone count is held to (units, buildings,
other...); --profile another models profile (a survey's --profile-out). --quiet prints only what was
found and the totals. --poses also holds each human figure (Bip01 names) in eight test poses, before it
has a clip of its own, and says which piece of skin is torn from the rest (a vertex on the wrong bone;
aoe3game/skin_stretch.py): a WARNING, since a few of the game's own units have one. Any other skeleton is
"not checked". --sheet draws the worst poses found, the two ends marked. Models must be uncompressed (tools/uncompress_models.py) to be checked.

Exit status: 0 nothing at ERROR, 1 an ERROR was found, 2 no file could be read.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
from aoe3game import anim_check as ac  # noqa: E402
from aoe3game import gr2  # noqa: E402
from aoe3game import skin_check as sc  # noqa: E402

PROFILE = os.path.join(ROOT, "aoe3_blender_tools", "profiles", "models.json")


def budget(profile_path, kind):
    """The bone quartiles of the profile's group for `kind`: the mod's own art first, then the
    original game's; None when neither was measured."""
    try:
        with open(profile_path, encoding="utf-8") as f:
            groups = json.load(f).get("groups", [])
    except (OSError, ValueError):
        return None
    for origin in ("own", "stock"):
        for g in groups:
            if g.get("origin") == origin and g.get("category") == kind and g.get("bones") and g.get("count", 0) >= 8:
                return tuple(g["bones"])
    return None


def files_of(paths):
    for p in paths:
        if os.path.isdir(p):
            for base, _dirs, names in os.walk(p):
                for n in sorted(names):
                    if n.lower().endswith(".gr2"):
                        yield os.path.join(base, n)
        else:
            yield p


def check_poses(path):
    """(finding, (job, sampled, result) or None) of a model held in the test poses."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        job, s, r = ac.pose_test(ac.Model.of_root(gr2.load(data).root(), data, os.path.basename(path)))
    except (ac.JobError, gr2.Gr2Error) as exc:
        return sc.finding("poses", sc.NOT_CHECKED, str(exc)), None
    if r.status == ac.FAIL:
        return sc.finding("poses", sc.FOUND, f"{s.labels[r.frame]}: {r.detail} (limit {r.limit:g} m)", 1,
                          sc.WARNING), (job, s, r)
    return sc.finding("poses", sc.OK, f"no piece of skin torn away (worst {r.value:.2f} m, limit {r.limit:g} m)"), None


def pose_sheet(torn, path, most=12, size=300):
    """The worst pose of each model of `torn` [(file, (job, sampled, result))] from two sides."""
    import check_anim as ca
    import make_dismount as md
    tiles = []
    for name, (job, s, r) in sorted(torn, key=lambda t: -t[1][2].value)[:most]:
        centre, span = ca.bounds(job, s, [r.frame])
        points = r.risks[0][4]
        for azimuth in (-30.0, 60.0):
            img = ca.render(job, s, r.frame, azimuth, 12.0, size, centre, span, marks=points, pairs=[tuple(points)])
            tiles.append(ca.caption(img, f"{name[:22]} {r.value:.2f}M {s.labels[r.frame]}"))
    md.save_png(path, md.sheet(tiles, 4))


def check_file(path, bones, kind):
    """(findings, is a model) of one file."""
    with open(path, "rb") as f:
        data = f.read()
    try:
        root = gr2.load(data).root()
    except gr2.Compressed:
        return sc.check_bytes(data, bones, kind), True
    if not root.get("Meshes") and not root.get("Skeletons"):
        return [], False
    return sc.check_root(root, bones, kind), True


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="+", help="models (.gr2, uncompressed) or folders of them")
    ap.add_argument("--kind", default="units", help="the group of the models profile the bones are held to")
    ap.add_argument("--profile", default=PROFILE, help="the models profile (profiles/models.json)")
    ap.add_argument("--json", help="write every finding as JSON")
    ap.add_argument("--quiet", action="store_true", help="print only what was found, and the totals")
    ap.add_argument("--poses", action="store_true", help="hold each human figure in the test poses")
    ap.add_argument("--sheet", help="with --poses: draw the worst poses found to this PNG")
    args = ap.parse_args(argv)
    if args.sheet and not args.poses:
        ap.error("--sheet goes with --poses")
    bones = budget(args.profile, args.kind)
    report, read, worst = [], 0, None
    rules = sc.RULES + ("poses",) if args.poses else sc.RULES
    totals = {r: {sc.FOUND: 0, sc.NOT_CHECKED: 0, sc.OK: 0} for r in rules}
    torn = []
    for path in files_of(args.paths):
        try:
            found, model = check_file(path, bones, args.kind)
        except (OSError, gr2.Gr2Error, ValueError) as exc:
            print(f"{path}: not read ({exc})")
            continue
        if not model:
            continue
        if args.poses:
            f, held = check_poses(path)
            found = list(found) + [f]
            if held:
                torn.append((os.path.basename(path), held))
        read += 1
        report.append({"file": path, "findings": found})
        for f in found:
            totals[f["rule"]][f["status"]] += 1
        lv = sc.worst_level(found)
        if lv == sc.ERROR or (lv == sc.WARNING and worst != sc.ERROR):
            worst = lv
        shown = [f for f in found if not args.quiet or f["status"] == sc.FOUND]
        if shown:
            print(path)
            for f in shown:
                tag = f["level"] if f["status"] == sc.FOUND else f["status"].upper()
                print(f"  {tag:11s} {f['rule']:12s} {f['message']}")
    if not read:
        print("check_skin: no model read")
        return 2
    print(f"{read} model(s); bones held to the measured {args.kind}"
          + (f" ({bones[0]:g} to {bones[2]:g}, median {bones[1]:g})" if bones else " (no measured budget)"))
    for r in rules:
        t = totals[r]
        print(f"  {r:12s} {t[sc.FOUND]} found, {t[sc.NOT_CHECKED]} not checked, {t[sc.OK]} ok")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"kind": args.kind, "bones": bones, "files": report, "totals": totals}, f, indent=1)
    if args.sheet and torn:
        pose_sheet(torn, args.sheet)
        print(f"test poses: {args.sheet}")
    return 1 if worst == sc.ERROR else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
