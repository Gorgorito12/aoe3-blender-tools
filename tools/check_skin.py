# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a model's skin and skeleton before it goes to the game (aoe3game/skin_check.py): vertices
with no weight, more than four bones a vertex, byte weights that do not add up to 255, the bone count
against the measured models of its kind, one root, bones with no length. Each rule is ok, found
(ERROR, WARNING or INFO) or not checked, with the reason: a compressed file, or weights in a layout
this reader does not know, are never called ok.

    python -I tools/check_skin.py <model.gr2|folder> [...] [--kind units] [--profile <models.json>]
        [--json <report.json>] [--quiet]

A folder is read with its subfolders; files with neither a mesh nor a skeleton (animations) are left
out. --kind names the group of profiles/models.json the bone count is held to (units, buildings,
other...); --profile another models profile (a survey's --profile-out). --quiet prints only what was
found and the totals. Models must be uncompressed (tools/uncompress_models.py) to be checked.

Exit status: 0 nothing at ERROR, 1 an ERROR was found, 2 no file could be read.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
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
    args = ap.parse_args(argv)
    bones = budget(args.profile, args.kind)
    report, read, worst = [], 0, None
    totals = {r: {sc.FOUND: 0, sc.NOT_CHECKED: 0, sc.OK: 0} for r in sc.RULES}
    for path in files_of(args.paths):
        try:
            found, model = check_file(path, bones, args.kind)
        except (OSError, gr2.Gr2Error, ValueError) as exc:
            print(f"{path}: not read ({exc})")
            continue
        if not model:
            continue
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
    for r in sc.RULES:
        t = totals[r]
        print(f"  {r:12s} {t[sc.FOUND]} found, {t[sc.NOT_CHECKED]} not checked, {t[sc.OK]} ok")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"kind": args.kind, "bones": bones, "files": report, "totals": totals}, f, indent=1)
    return 1 if worst == sc.ERROR else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
