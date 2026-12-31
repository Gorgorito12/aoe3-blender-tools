# SPDX-License-Identifier: GPL-3.0-or-later
"""Townspeople for the western home cities: a man, a lady, a scholar, a worker (also as the three men who carry a shipment), a child in a
sailor suit and a Coldstream guard. Models and anim files, from the game's own people.

    python -I tools/make_townspeople.py --game <game copy> --out <folder> [--art homecity\\WoL\\western] [--textures <folder>]
                                        [--check] [--work <folder>] [--helper <granny_recompress.exe>]

The game copy is only read: bodies, heads, skeletons and clips are the game's, so nothing of the game is in this repository.
townspeople_models.py puts each figure together and sits its hat on its head. --out gets `art`, laid out as the game's folder.
The textures are painted apart (128 x 128, made for these texture coordinates): --textures copies western_<figure>.ddt from a folder.
--check compares the result with the published files (townspeople.json): anim files and textures byte for byte, and models by what
they hold (fingerprint), as the last digit of a sum may differ from one computer to another.
Some of the game's models need the Granny helper to be opened (tools/README.md, granny_recompress.c)."""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools")]
import numpy as np  # noqa: E402

import hc_scene  # noqa: E402
import hc_vehicle_models  # noqa: E402
import townspeople_models as P  # noqa: E402
from aoe3game import gr2, gr2_edit, gr2_mesh, gr2_parts, gr2_scene, gr2_skin, skin_check  # noqa: E402

KNOWN = os.path.join(HERE, "townspeople.json")
NO_SHINE = "C:\\Age3w\\art\\homecity\\homecity_units\\homecity_units_bumpspec.ddt"
CREASE = 130.                                               # degrees: only a sharper edge than this keeps two normals
CARRIER = P.UNITS + "peasant_class_male\\"
LOADS = ("food", "wood", "gold")
# file: the figure, the model whose skeleton and extra meshes it takes, and the mesh of that model it stands for
FILES = {"gentleman": ("man", P.UPPER_MAN, "upper class Male"), "coldstream": ("guard", P.GUARD, "musketeer _4age"),
         "scholar": ("scholar", P.TECH_MAN, "middle class Male"), "sailor_kid": ("kid", P.CHILD, "peasant class Child Male"),
         "lady": ("lady", P.LADY, "middle class Female"), "workman": ("worker", P.PREACHER, "middle_class_preacher"),
         **{"carry_" + k: ("worker", CARRIER + f"peasant_class_male_{k}.gr2", "peasant class Male") for k in LOADS}}
# those who are only seen aboard a vehicle (hc_vehicle_models.py): they have no anim file of their own
ABOARD = {"lady_green": FILES["lady"], "gentleman_seated": FILES["gentleman"], "driver": ("driver", P.UPPER_MAN, "upper class Male"),
          "coachman": ("coachman", P.UPPER_MAN, "upper class Male")}

TWO = "animation_library\\homecity\\2_leg_"
BOY = "animation_library\\homecity\\peasant_class_child_male\\peasant_class_child_male_"
BOOKS = P.UNITS + "tech_guy\\techguy_"
RANGE = "animation_library\\range\\"
ADULT = [("Idle", TWO + "idle\\human_idle_homecity_male_a"), ("Bored", TWO + "bored\\human_bored_homecity_male_a"),
         ("Walk", TWO + "walk\\human_walk_homecity_male_a"), *[("Applause_" + x.upper(), TWO + "applause\\human_applause_" + x) for x in "abcde"],
         ("OpenDoor", TWO + "task\\human_opendoor_homecity_male"), ("CloseDoor", TWO + "task\\human_closedoor_homecity_male")]
CLIPS = {"gentleman": ADULT, "lady": ADULT, "workman": ADULT,
         "sailor_kid": [("Idle", BOY + "idleA"), ("Bored", BOY + "boredA"), ("Walk", BOY + "walkA"),
                        *[("Applause_" + x.upper(), TWO + "applause\\human_child_applause_" + x) for x in "abcde"]],
         "scholar": [("Idle", BOOKS + "idle"), ("Bored", BOOKS + "bored"), ("Walk", BOOKS + "walk")],
         "coldstream": [("Idle", RANGE + "volley\\volley_standing_idle"), ("Bored", RANGE + "volley\\volley_standing_boredA"),
                        ("Walk", RANGE + "march_rifleman"), ("OpenDoor", "animation_library\\shared\\doorOpen"),
                        ("CloseDoor", "animation_library\\shared\\doorClose")]}
STEPS = {"human_walk_homecity_male_a": (.30, .80), "march_rifleman": (.62, .12)}            # when each foot comes down
GUN = """  <definebone>bone_gun</definebone>
  <definebone>Bip01 Prop1</definebone>
  <attachment>gun
    <component>gun
      <assetreference type="GrannyModel">
        <file>units\\infantry_ranged\\musketeer\\musketeer_3age_gun</file>
      </assetreference>
    </component>
    <anim>Idle
      <component>gun</component>
    </anim>
  </attachment>
"""
COMPONENT = """  <component>ModelComp
    <assetreference type="GrannyModel">
      <file>{model}</file>
    </assetreference>
{hang}    <decal>
      <effecttype>default</effecttype>
      <texture isfakeshadow="1">shadows_selections\\shadow_circle_32x32</texture>
      <selectedtexture>shadows_selections\\selection_circle_32x32</selectedtexture>
      <width>1.0</width>
      <height>1.0</height>
    </decal>
  </component>
"""


def anim_file(name, art):
    """The anim file of a figure that is not a carrier."""
    gun = name == "coldstream"
    x = '<?xml version="1.0" encoding="utf-8"?>\n\n<animfile>\n' + (GUN if gun else "")
    x += COMPONENT.format(model=f"{art}\\western_{name}", hang='    <attach a="gun" frombone="bone_gun" tobone="Bip01 Prop1" syncanims="0"/>\n' if gun else "")
    for state, clip in CLIPS[name]:
        step = STEPS.get(clip.split("\\")[-1])
        x += f'  <anim>{state}\n    <assetreference type="GrannyAnim">\n      <file>{clip}</file>\n'
        if step:
            x += f'      <tag type="FootstepLeft">{step[0]:.2f}</tag>\n      <tag type="FootstepRight">{step[1]:.2f}</tag>\n'
        x += "    </assetreference>\n    <component>ModelComp</component>\n  </anim>\n"
    return x + "</animfile>\n"


def carrier_file(copy, load, art):
    """The game's own anim file of the carrier, with the new model."""
    x, old = copy.text(CARRIER + f"worker_{load}.xml").replace("\r\n", "\n"), CARRIER + f"peasant_class_male_{load}"
    if x.count(old) != 1:
        raise SystemExit(f"worker_{load}.xml names its model {x.count(old)} times, and once was expected")
    return x.replace(old, f"{art}\\western_carry_{load}")


def shares(f, bones):
    """For each corner [(bone, its share of 255)], four at most."""
    out = []
    for b, w in zip(f["B"], f["W"]):
        h = {}
        for x, y in zip(b, w):
            if y > .001:
                q = bones[P.low(f["names"][x])]
                h[q] = h.get(q, 0) + y
        h = sorted(h.items(), key=lambda x: -x[1])[:4]
        s = sum(y for _q, y in h)
        c = [[q, int(round(y / s * 255))] for q, y in h]
        c[0][1] += 255 - sum(y for _q, y in c)
        out.append([tuple(q) for q in c])
    return out


def drop(root, mesh):
    for field, thing in (("Meshes", mesh), ("VertexDatas", mesh.values["PrimaryVertexData"]), ("TriTopologies", mesh.values["PrimaryTopology"])):
        root.values[field] = [x for x in root.values[field] if x is not thing]
    model = root.values["Models"][0]
    model.values["MeshBindings"] = [x for x in model.values["MeshBindings"] if x.values["Mesh"] is not mesh]


def model_file(copy, f, name, art, alone=False):
    """The .gr2: the base model with the figure in the place of its body. What else the base has (a load, the books) stays. alone:
    for one who sits in a vehicle, with nothing else."""
    _figure, key, old = {**FILES, **ABOARD}[name]
    data = copy.expanded(key)
    rest = {b["name"]: np.asarray(b["world"]) for b in gr2_skin.skeletons(gr2.load(data).root())[0]["bones"]}
    # a copy of the base whose first mesh is the body, with the new texture and the game's own map without shine
    doc = gr2.load(data)
    r = gr2_edit.copy_tree(doc)
    r.values["Meshes"] = [m for m in r.values["Meshes"] if m.values["Name"] == old]
    for t in r.values["Textures"]:
        bump = t.values["FromFileName"].lower().endswith(("_b.ddt", "bump.ddt", "bumpspec.ddt"))
        t.values["FromFileName"] = NO_SHINE if bump else f"C:\\Age3w\\art\\{art}\\western_{'workman' if name.startswith('carry_') else name}.ddt"
    paint = gr2_parts.gr2_write_serialize(r, doc)
    i, N, T = gr2_scene.corner_normals(f["P"], f["T"][:, ::-1], CREASE)                       # the file winds them the other way round
    p, uv = f["P"][i], f["U"][i]
    along = gr2_scene.tangents(p, N, uv, T)
    on = shares(dict(f, B=f["B"][i], W=f["W"][i]), {P.low(b): b for b in rest})
    out = hc_vehicle_models.with_mesh(data, f"western_{name}", p, N, along, np.c_[uv[:, 0], 1 - uv[:, 1]], T, on, rest, source=paint)
    doc = gr2.load(out)
    r = gr2_edit.copy_tree(doc)
    for m in list(r.values["Meshes"]):
        if m.values["Name"] == old or (alone or name == "workman") and m.values["Name"] != f"western_{name}":      # the preacher's book
            drop(r, m)
    return gr2_parts.gr2_write_serialize(r, doc)


def mended(sheet):
    """The man's texture for when he sits with an arm raised: the black hole that is painted under his arm, which the arm covers on
    foot, filled in each row with the cloth beside it. RGB, 128 x 128."""
    a = np.asarray(sheet, float).copy()
    for row in range(6, 33):
        dark = np.flatnonzero(a[row, 94:110].max(-1) < 66) + 94
        if len(dark):
            fine = np.setdiff1d(np.arange(92, 112), np.r_[dark, dark - 1, dark + 1])
            for c in range(3):
                a[row, dark[0] - 1:dark[-1] + 2, c] = np.interp(np.arange(dark[0] - 1, dark[-1] + 2), fine, a[row, fine, c])
    return a


def livery(sheet, dyes=((44, 50, 70), (40, 45, 62), (38, 41, 52)), buttons=((206, 164, 74), (96, 70, 30))):
    """The driver's texture, from the man's: the same cloth and folds in the dark blue of a uniform, with brass buttons. RGB, 128 x 128.
    dyes: of the coat, its front and the trousers."""
    a = np.asarray(sheet, float).copy()
    y, x = np.mgrid[0:128, 0:128]
    light, grey = a @ (.3, .59, .11), np.ptp(a, axis=-1) < 30
    face = (x < 48) & (y >= 8) & (y < 44) & ~grey
    skin = face | (x >= 100) & (y >= 104)
    shoes = (x < 22) & (y >= 94)
    front = (x >= 68) & (x < 88) & (y >= 14) & (y < 56)
    cloth = ~skin & ~shoes & ~((y < 9) & (x >= 72) & (x < 88) & (light > 150) & grey)                   # the white of a collar, no more
    trousers = (x >= 42) & (x < 88) & (y >= 69)
    for part, dye in zip((~front & ~trousers, front, trousers), dyes):
        part = part & cloth
        level = np.clip(light / np.median(light[part & (light > 40)]), .3, 1.5) ** .8                  # each cloth by its own light
        a[part] = (level[..., None] * dye)[part]
    for row in range(26, 56, 7):
        a[row:row + 2, 81:83] = buttons[0]
        a[row + 2, 81:83] = buttons[1]
    return np.clip(a, 0, 255)


def coachman(sheet):
    """The coachman's texture: the same clothes in black, and the face of an older man, with grey hair and whiskers."""
    a = livery(sheet, ((40, 40, 43), (34, 34, 37), (46, 45, 46)), ((150, 146, 138), (66, 64, 60)))
    y, x = np.mgrid[0:128, 0:128]
    old = np.asarray(sheet, float)
    light, red, coloured = old @ (.3, .59, .11), old[..., 0] - old[..., 1], np.ptp(old, axis=-1) > 18
    hair = (x >= 25) & (x < 49) & (y >= 8) & (y < 43) & coloured & (red < 42)           # the skin is redder
    moustache = (x >= 3) & (x < 21) & (y >= 28) & (y < 34) & (old[..., 2] < 90) & (red < 75) & coloured
    cheek = np.where(x < 5, 4 - x, x - 20)                                              # how far out on the cheek: narrow above, wider below
    whiskers = (x < 25) & (y < 43) & ((cheek >= 0) & (y >= 29 - cheek + x % 2) | (y >= 37 + x % 2))
    strokes = light[np.clip(y - 13, 11, 29), 30 + x % 14]                                # they are of the hair's own, but even
    level = np.where(whiskers, 78 + .35 * (strokes - np.median(strokes[whiskers])), light)
    for part, more in ((hair, 1.25), (moustache, 1.35), (whiskers, 1.45)):
        a[part] = (np.clip(level * more, 40, 190)[..., None] * (1.02, 1., .95))[part]
    return np.clip(a, 0, 255)


def make(copy, out, art, textures=None):
    """{file name: what was measured}; writes the files below out."""
    folder = os.path.join(out, "art", *art.split("\\"))
    os.makedirs(folder, exist_ok=True)
    figures, report = {}, {}
    for name, (who, key, mesh) in FILES.items():
        if who not in figures:
            figures[who] = P.figure(copy, who)
        f, facts = figures[who]
        carrier = name.startswith("carry_")
        if carrier:
            f = P.onto(f, P.load(copy, key, mesh))
        else:
            for _state, clip in CLIPS[name]:
                copy.expanded(clip.lower() + ".gr2")         # says which clip the copy does not have
        data = model_file(copy, f, name, art)
        text = carrier_file(copy, name[6:], art) if carrier else anim_file(name, art)
        for ext, content in ((".gr2", data), (".xml", text.replace("\n", "\r\n").encode())):
            with open(os.path.join(folder, f"western_{name}{ext}"), "wb") as fh:
                fh.write(content)
        if textures and not carrier:
            shutil.copyfile(os.path.join(textures, f"western_{name}.ddt"), os.path.join(folder, f"western_{name}.ddt"))
        report[name] = dict(facts, triangles=len(f["T"]), data=data)
    return report


def fingerprint(name, data):
    """The SHA-256 of a file; of a model, that of its texture names and meshes: places and directions to a ten-thousandth, each
    corner's bones by weight and then by name, as the game does not mind the order of two that weigh the same."""
    if not name.endswith(".gr2"):
        return hashlib.sha256(data).hexdigest()
    m = gr2_mesh.read(data)
    held = [[t or "" for t in m["textures"]]]
    for q in m["meshes"]:
        held += [q["name"], np.asarray(q["triangles"]).reshape(-1).tolist()]
        held += [(np.round(np.asarray(q[k], float), 4) + 0.).tolist() for k in ("file_positions", "normals", "uvs")]
        if q.get("vertex_bones4") is not None:
            held.append([sorted(([-round(float(w), 4), q["skin_names"][int(b)]] for b, w in zip(*v) if w > 0))
                         for v in zip(q["vertex_bones4"], q["vertex_weights4"])])
    return hashlib.sha256(json.dumps(held).encode()).hexdigest()


def differences(folder, known):
    """What differs between the files made and the published ones, in words. A texture that was not asked for is no difference."""
    bad = []
    for name, digest in known.items():
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            if not name.endswith(".ddt"):
                bad.append("missing: " + name)
            continue
        with open(path, "rb") as fh:
            if fingerprint(name, fh.read()) != digest:
                bad.append("different: " + name)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", required=True, help="a copy of the game: only read")
    ap.add_argument("--out", required=True)
    ap.add_argument("--art", default="homecity\\WoL\\western", help="the folder below art that the files name")
    ap.add_argument("--textures", help="a folder with western_<figure>.ddt")
    ap.add_argument("--check", action="store_true", help="compare with the published files")
    ap.add_argument("--work", help="where the expanded models are kept (default: a temporary folder)")
    ap.add_argument("--helper", help="granny_recompress.exe (default: beside this program)")
    a = ap.parse_args(argv)
    if "/steamapps/" in os.path.realpath(a.out).lower().replace("\\", "/") + "/":
        raise SystemExit(f"{a.out}: not inside the game's folder")
    art = a.art.strip("\\/").replace("/", "\\")
    with tempfile.TemporaryDirectory() as tmp:
        report = make(hc_scene.Copy(a.game, a.work or tmp, a.helper), a.out, art, a.textures)
    for name, r in report.items():
        print(f"western_{name}: {r['triangles']} triangles, hat at most {r['space'] * 100:.1f} cm from the head")
        for x in skin_check.check_bytes(r["data"]):
            if x.get("status") not in ("ok", "pass"):
                print(f"    {x.get('rule')}: {x.get('status')}")
    if a.check:
        with open(KNOWN, encoding="utf-8") as fh:
            bad = differences(os.path.join(a.out, "art", *art.split("\\")), json.load(fh))
        print("\n".join(bad) or "the same as the published ones")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
