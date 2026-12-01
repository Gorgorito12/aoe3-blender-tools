# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage B1, the in-game test: a game bundle (scripts/game_export.py) given the death that
scripts/destruction.py made, laid out as the game's own buildings are (docs/game-formats.md, "A
building's death"): a separate death model `<name>_deathmodel` (one mesh a piece, each bound whole to
its bone_debris_NN under bone_main, the building's own material), a death animation
`<name>_deathanim`, and the anim file's `<anim>Death` showing the death model's component with the
collapse smoke and the base smoke. The bundle's own sinking clip is dropped. Written with this
repository's .gr2 writer: the modder's pipeline is his FBX converter, which we do not have.

    venv\\Scripts\\python -I prototypes/destruction_b1_ingame.py <bundle folder> <death.blend>
"""
import json
import os
import re
import sys

import bpy  # noqa: I001

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import destruction_b0 as b0  # noqa: E402
import destruction_b1_preview as pv  # noqa: E402


def main(argv):
    bundle, blend = argv[0], argv[1]
    with open(os.path.join(bundle, "bundle.json"), encoding="utf-8") as f:
        desc = json.load(f)
    name = desc["name"]
    xml_rel = next(p for p in desc["files"] if p.lower().endswith(".xml"))
    folder = os.path.dirname(os.path.join(bundle, xml_rel))
    low = name.lower()
    with open(os.path.join(folder, f"{low}.gr2"), "rb") as f:
        source = f.read()
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(blend))
    fps = bpy.context.scene.render.fps
    _arm, death, pieces, mats = pv.scene_parts()
    duration = (mats.shape[1] - 1) / fps
    files = (f"{low}_deathmodel.gr2", f"{low}_deathanim.gr2")
    b0.game_files(folder, name, death, pieces, mats, [], fps, duration, source=source, files=files)
    # the anim file: a death model component, and the Death anim showing it
    xml_path = os.path.join(folder, f"{low}.xml")
    with open(xml_path, encoding="utf-8") as f:
        xml = f.read()
    art = re.search(r"<file>([^<]*\\" + re.escape(low) + r")</file>", xml).group(1)   # the model's art path
    base = art[: -len(low)]
    comp = (f"\t\t<component>\n\t\t\t{name}_death\n\t\t\t<logic type=\"LowPoly\">\n\t\t\t\t<normal>\n"
            f"\t\t\t\t\t<assetreference type=\"GrannyModel\">\n\t\t\t\t\t\t<file>{base}{low}_deathmodel</file>\n"
            f"\t\t\t\t\t</assetreference>\n\t\t\t\t</normal>\n\t\t\t\t<lowpoly>\n"
            f"\t\t\t\t\t<assetreference type=\"GrannyModel\">\n\t\t\t\t\t\t<file>{base}{low}_lp</file>\n"
            f"\t\t\t\t\t</assetreference>\n\t\t\t\t</lowpoly>\n\t\t\t</logic>\n\t\t</component>\n")
    idle = f"\t\t<anim>\n\t\t\tIdle\n\t\t\t<component>{name}_main</component>"
    assert xml.count(idle) == 1, "the bundle's Idle anim is not where it was expected"
    xml = xml.replace(idle, comp + idle)
    old_death = re.search(r"\t\t<anim>\n\t\t\tDeath\n.*?</anim>\n", xml, re.S).group(0)
    new_death = (f"\t\t<anim>\n\t\t\tDeath\n\t\t\t<assetreference type=\"GrannyAnim\">\n"
                 f"\t\t\t\t<file>{base}{low}_deathanim</file>\n\t\t\t</assetreference>\n"
                 f"\t\t\t<component>{name}_death</component>\n"
                 f"\t\t\t<attach a=\"collapse_smoke\" frombone=\"ATTACHPOINT\" tobone=\"ATTACHPOINT\" syncanims=\"0\"/>\n"
                 f"\t\t\t<attach a=\"base smoke\" frombone=\"ATTACHPOINT\" tobone=\"ATTACHPOINT\" syncanims=\"0\"/>\n"
                 f"\t\t</anim>\n")
    xml = xml.replace(old_death, new_death)
    # CRLF, as the generator writes it: with LF only, the game drew none of the file's models (in game)
    with open(xml_path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(xml)
    # the bundle's file list: the two new files in, the sinking clip out
    rel = os.path.relpath(folder, bundle)
    old = os.path.join(folder, f"{low}_death.gr2")
    if os.path.exists(old):
        os.remove(old)
    desc["files"] = [p for p in desc["files"] if not p.lower().endswith(f"{low}_death.gr2")]
    for fn in files:
        p = os.path.join(rel, fn)
        if p not in desc["files"]:
            desc["files"].append(p)
    desc["files"].sort()
    with open(os.path.join(bundle, "bundle.json"), "w", encoding="utf-8") as f:
        json.dump(desc, f, indent=1)
    print(f"{name}: death model {files[0]} ({len(pieces)} pieces), death animation {files[1]} "
          f"({duration:.2f} s, {fps} keys a second); anim file {xml_rel} edited")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
