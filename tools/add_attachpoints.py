# SPDX-License-Identifier: GPL-3.0-or-later
"""Attach points added to a game model: bones no vertex is bound to, at places you give, such as a
wagon's muzzles for a broadside (bone_muzzler01.. on its right, bone_muzzlel01.. on its left).

    python -I tools/add_attachpoints.py <game> <model> --list
    python -I tools/add_attachpoints.py <game> <model> --out <file.gr2>
        --bones "bone_muzzler01 bone_Chasis 1.25 1.6 -0.6; bone_muzzlel01 bone_Chasis -1.25 1.6 -0.6"
        [--granny <helper.exe>] [--granny-install <folder>]

<game>: the game's folder (its art archives are read, never changed). <model>: an art path such as
units\\cavalry\\war_wagon\\war_wagon_age2 (loose first, then the archives), or a .gr2 file. A
compressed model is expanded by the game's own granny2.dll through the helper of
tools/recompress_models.py (`--build-helper` makes it; default tools\\granny_recompress.exe).

Each bone: its name, its parent's name, and its place at the bind pose in the model's own axes and
units (--list prints every bone's place and the bounds of each mesh, to choose them). The new bone
takes its parent's axes, so it moves with the parent in every animation (a bone the animation has no
track for keeps its place under its parent). The written model is uncompressed; nothing else in it
changes.

The game reads a model's attach points from its bones: `bone_muzzler01` is a point of the attach type
MUZZLER, as the base game's frigate shows (its tags MUZZLER at +x and MUZZLEL at -x, the bow at +z).
The animation file must name each new bone with <definebone>; a new file name for the model keeps the
game from using the tags it sampled for the old one (.gr2.precomp in the archives).
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

from aoe3game import gr2, gr2_mesh, gr2_parts  # noqa: E402


def parse_bones(text):
    """[(name, parent, (x, y, z))] from "name parent x y z; ...". Raises ValueError on a bad entry."""
    out = []
    for entry in (text or "").split(";"):
        words = entry.split()
        if not words:
            continue
        if len(words) != 5:
            raise ValueError(f"{entry.strip()!r}: expected a name, a parent and three numbers")
        out.append((words[0], words[1], tuple(float(v) for v in words[2:])))
    if not out:
        raise ValueError("no bone given")
    return out


def rest_worlds(data):
    """{bone name: 4 x 4 world frame at the bind pose, column vectors} of an uncompressed model."""
    return {name: m.T for name, m in gr2_mesh.bind_matrices(gr2.load(data).root()).items()}


def listing(data):
    """Lines: each bone with its parent and its place, then each mesh's bounds."""
    root = gr2.load(data).root()
    worlds = rest_worlds(data)
    bones = root.get("Skeletons")[0].get("Bones")
    names = [b.get("Name") for b in bones]
    lines = []
    for b in bones:
        parent = b.get("ParentIndex")
        where = worlds.get(b.get("Name"))
        place = "?" if where is None else " ".join(f"{v:.3f}" for v in where[:3, 3])
        lines.append(f"bone {b.get('Name')!r} parent {names[parent] if parent >= 0 else '-'!r} at {place}")
    for part in gr2_parts.mesh_parts(data):
        p = np.asarray(part["positions"])
        lo = " ".join(f"{v:.3f}" for v in p.min(0))
        hi = " ".join(f"{v:.3f}" for v in p.max(0))
        lines.append(f"mesh {part['name']!r}: {len(p)} vertices, from {lo} to {hi}")
    return lines


def with_points(data, bones):
    """The bytes of `data` (an uncompressed model) with the bones [(name, parent, place)] added."""
    worlds = rest_worlds(data)
    added = []
    for name, parent, place in bones:
        if parent not in worlds:
            raise ValueError(f"{name}: the model has no bone {parent!r}")
        parent_world = worlds[parent]
        world = np.array(parent_world, np.float64)
        world[:3, 3] = place
        local = np.linalg.inv(parent_world) @ world
        added.append((name, parent, local, world))
        worlds[name] = world
    return gr2_parts.add_bones(data, added)


def expanded(data, install, helper, work):
    """`data` uncompressed: as it is, or expanded by the game's runtime."""
    try:
        compressed = any(s.compression for s in gr2.read_container(data).sections)
    except gr2.Gr2Error:
        compressed = True
    if not compressed:
        return data
    from recompress_models import Runtime, put_root_type
    from uncompress_models import ROOT_TYPE
    flat = Runtime(helper, os.path.join(install, "granny2.dll"), work).recompress(data, 0, 0)
    return put_root_type(flat, data[ROOT_TYPE:ROOT_TYPE + 8])


def read_model(game, model, helper, install, work):
    if os.path.isfile(model):
        with open(model, "rb") as fh:
            data = fh.read()
    else:
        from make_dismount import Game
        data = Game(game, helper, work).raw(model)
    return expanded(data, install, helper, work)


def main(argv):
    if len(argv) < 2 or argv[0].startswith("-") or argv[1].startswith("-"):
        print(__doc__)
        return 2
    game, model = argv[0], argv[1]
    opts = {}
    i = 2
    while i < len(argv):
        if argv[i] == "--list":
            opts["list"] = True
            i += 1
        elif argv[i] in ("--out", "--bones", "--granny", "--granny-install") and i + 1 < len(argv):
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            print(f"unknown argument {argv[i]!r}\n{__doc__}")
            return 2
    if not opts.get("list") and ("--out" not in opts or "--bones" not in opts):
        print("give --list, or --out and --bones")
        return 2
    helper = opts.get("--granny") or os.path.join(HERE, "granny_recompress.exe")
    install = opts.get("--granny-install") or game
    import tempfile
    with tempfile.TemporaryDirectory() as work:
        try:
            data = read_model(game, model, helper, install, work)
        except (OSError, ValueError) as e:
            print(f"refused: {e}")
            return 1
    if opts.get("list"):
        print("\n".join(listing(data)))
        return 0
    try:
        out = with_points(data, parse_bones(opts["--bones"]))
    except ValueError as e:
        print(f"refused: {e}")
        return 1
    os.makedirs(os.path.dirname(os.path.abspath(opts["--out"])), exist_ok=True)
    with open(opts["--out"], "wb") as fh:
        fh.write(out)
    print("\n".join(line for line in listing(out) if line.startswith("bone")))
    print(f"wrote {opts['--out']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
