# SPDX-License-Identifier: GPL-3.0-or-later
"""The Cuban tent buildings (stable, barracks and the house in three looks) from nothing: their pictures, grounds, building
stage, damaged and collapsing models, .dmg, anim files and collision boxes.

    python -I tools/make_cuban_tents.py --game <WoL copy> --out <folder> [--only big|houses] [--check] [--work <folder>]
                                           [--helper <granny_recompress.exe>]

The game copy is only read: the canvas, wood and earth come from the game's own tents, so nothing of the game is in this
repository. --out gets `art` and `data`, laid out as the game's folders. The result is the same byte for byte each time:
--check compares it with the files of the published pack (made.json, their SHA-256).
Some of the game's models need the Granny helper to be opened (docs: tools/README.md, granny_recompress.c).

The parts are in tools/cuban_tents (what each one does: its README.md). They run as separate programs, in this order:
the picture, the ground and the burnt picture; which cloths need their other side once torn; the files."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(HERE, "cuban_tents")
SHELTER = "buildings\\field_hospital\\west_shelter_age2"        # its materials, vertex layout and tag files are the pattern

# Steps that run one after another; those in one list do not depend on each other.
BIG = [["paint8 s", "paint8 b"], ["paint9 s", "paint9 b"], ["paint10"], ["decal7"], ["decal9", "decal10", "damage11 paint sb"],
       ["damage11 inner s", "damage11 inner b"], ["build11 s", "build11 b"]]
HOUSES = [["paint_h"], ["damage_h paint", "decal_h a", "decal_h b", "decal_h c"],
          ["damage_h inner a", "damage_h inner b", "damage_h inner c"], ["build_h abc", "sel_h"]]


def steps(only):
    """The houses are cut and burnt with the tools of the two big tents, whose pictures those load: they come after them,
    and then beside the rest."""
    big, houses = ([] if only == "houses" else BIG[3:]), ([] if only == "big" else HOUSES)
    return BIG[:3] + [a + b for a, b in zip_longest(big, houses, fillvalue=[])]


def digests(folder):
    """{path in the folder: SHA-256} of all its files."""
    found = {}
    for d, _s, files in os.walk(folder):
        for f in files:
            with open(os.path.join(d, f), "rb") as fh:
                found[os.path.relpath(os.path.join(d, f), folder).replace("\\", "/")] = hashlib.sha256(fh.read()).hexdigest()
    return found


def differences(made, known, only=None):
    """What differs between the files made and those of made.json, in words."""
    if only:
        known = {f: h for f, h in known.items() if ("tent_house" in f) == (only == "houses")}
    return ([f"missing: {f}" for f in known if f not in made] + [f"not known: {f}" for f in made if f not in known] +
            [f"different: {f}" for f in made if f in known and made[f] != known[f]])


def refuse(game, out, work):
    """A folder of the installed game is never written; the work folder starts empty, or a half-made part would be used."""
    for path in (out, work):
        p = os.path.realpath(path).lower().replace("\\", "/") + "/"
        if "/steamapps/" in p or p.startswith(os.path.realpath(game).lower().replace("\\", "/") + "/"):
            raise SystemExit(f"{path}: not inside the game's folder")
    if os.path.isdir(work) and os.listdir(work):
        raise SystemExit(f"{work}: the work folder must be empty")


def patterns(game, work, helper):
    """The game's shelter, opened, and its tag files, where the writers look for them."""
    sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools")]
    import hc_scene
    copy = hc_scene.Copy(game, os.path.join(work, "cache"), helper)
    folder = os.path.join(work, "cache", "gr2")
    os.makedirs(folder)
    os.makedirs(os.path.join(work, "houses"))
    files = {"x_west_shelter_age2.gr2": copy.expanded(SHELTER + ".gr2")}
    for part in ("_damaged", "_con1", "_deathanim"):
        files[f"west_shelter_age2{part}.gr2.precomp"] = copy.art.read(f"{SHELTER}{part}.gr2.precomp")
    for name, data in files.items():
        if data is None:
            raise SystemExit(f"{game}: the game has no {name}")
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(data)


def run(step, work, env):
    name, *args = step.split()
    r = subprocess.run([sys.executable, os.path.join(PARTS, name + ".py"), *args], cwd=work, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit(f"{step} failed:\n{r.stdout[-1500:]}\n{r.stderr[-3000:]}")
    print("done:", step, flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", required=True, help="a copy of the game with the mod, without this pack in it")
    ap.add_argument("--out", required=True)
    ap.add_argument("--check", action="store_true", help="say whether the files are those of the published pack")
    ap.add_argument("--work", help="where the pictures and checks stay (default: a temporary folder)")
    ap.add_argument("--only", choices=("big", "houses"))
    ap.add_argument("--helper", help="granny_recompress.exe, if it is not in tools/")
    a = ap.parse_args(argv)
    own = None if a.work else tempfile.mkdtemp(prefix="tents_")
    work = os.path.abspath(a.work or own)
    refuse(a.game, a.out, work)
    try:
        os.makedirs(work, exist_ok=True)
        patterns(a.game, work, a.helper)
        env = dict(os.environ, TENTS_WORK=work.replace("\\", "/"), TENTS_GAME=a.game, TENTS_HELPER=a.helper or "",
                   OMP_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
        with ThreadPoolExecutor(4) as pool:
            for group in steps(a.only):
                list(pool.map(lambda s: run(s, work, env), group))
        made = {}
        for part in ("pack", "houses/pack"):
            if os.path.isdir(os.path.join(work, part)):
                made.update(digests(os.path.join(work, part)))
                shutil.copytree(os.path.join(work, part), a.out, dirs_exist_ok=True)
        print(f"{a.out}: {len(made)} files")
        if a.check:
            with open(os.path.join(PARTS, "made.json"), encoding="utf-8") as fh:
                wrong = differences(made, json.load(fh), a.only)
            print("\n".join(wrong) or "the same as the published ones")
            return 1 if wrong else 0
    finally:
        if own:
            shutil.rmtree(own, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
