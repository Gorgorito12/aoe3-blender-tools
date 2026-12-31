# SPDX-License-Identifier: GPL-3.0-or-later
"""A shot's flame and smoke along its barrel: attached on the gun's muzzle instead of a `Particles` tag, or turned aside.

The game puts the set of a `Particles` tag on its bone but blows it the way the unit faces, level: a raised tube shoots
its smoke out under its line, and a gun turned on its carriage sideways. A particle system attached on the bone in the
shot's anim leaves the way the bone looks when the clip starts, so the bone must be aimed from the clip's first frame.

    venv\\Scripts\\python -I tools/muzzle_fx.py --game <mod folder> --anim <gun.xml> --shot Bombard_ranged_attack
        --clip <shot.gr2> --folder WoL\\units\\my_gun --out <folder> [--bone bone_launchpoint] [--prefix muzzle_]

Takes the tag out of the anim named by --shot and writes to --out the anim file and a copy of each particle of the tag's
set: the game's file with only its `initialdormancy` moved to the tag's second of the clip. --clip is read uncompressed
(or give --length, its seconds). Nothing in the game's folder is written.

What is attached plays in every clip of the anim. When the clips of one anim fire to different sides, as a wagon's, keep the
tags and give each side a set of particles turned about the vertical instead (degrees, + to the unit's right):

    venv\\Scripts\\python -I tools/muzzle_fx.py --game <mod folder> --turn 90 --particles effects\\weapon_fire\\pistol_fire_A,...
        --out <folder> [--prefix right_]

writes the copies, each with only its direction changed. Their set, with the muzzle's bone, is for you to add.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

import make_dismount as md  # noqa: E402
import make_zamburak as mz  # noqa: E402
import xmbedit  # noqa: E402
from aoe3game import gr2, gr2_anim  # noqa: E402

LISTS = ("particlesets", "particlesets_xpack", "particlesets_ypack", "particlesets_wol")


def set_files(texts, name):
    """The particle files (no extension) of the particle set `name`, from the first of `texts` that has it."""
    for text in texts:
        m = re.search(rf'<particleset\s+name\s*=\s*"{re.escape(name)}"\s*>(.*?)</particleset>', text, re.S | re.I)
        if m:
            found = re.findall(r'<particle\s[^>]*?filename\s*=\s*"([^"]+)"', re.sub(r"<!--.*?-->", "", m[1], flags=re.S), re.I)
            return [f[:-9] if f.lower().endswith(".particle") else f for f in found]
    raise ValueError(f"no particle set {name}")


def shot_block(text, shot):
    found = [m for m in re.finditer(r"[ \t]*<anim>\s*([^\s<]+).*?</anim>", text, re.S) if m[1].lower() == shot.lower()]
    if len(found) != 1:
        raise ValueError(f"the anim file has {len(found)} anims named {shot}")
    return found[0]


def tag_of(text, shot):
    """(the tag's line, its set, its place in the clip from 0 to 1) of the shot's one Particles tag."""
    tags = list(re.finditer(r'[ \t]*<tag\s[^>]*type="Particles"[^>]*particlename="([^"]+)"[^>]*>\s*([\d.]+)\s*</tag>[ \t]*\r?\n?',
                            shot_block(text, shot)[0], re.I))
    if len(tags) != 1:
        raise ValueError(f"{shot} has {len(tags)} Particles tags")
    return tags[0][0], tags[0][1], float(tags[0][2])


def attach(text, shot, names, folder, bone):
    """The anim file with the shot's tag gone and the particle systems `names` attached on `bone` in that anim."""
    newline = "\r\n" if "\r\n" in text else "\n"
    block = shot_block(text, shot)
    body = block[0].replace(tag_of(text, shot)[0], "", 1)
    end = body.rfind("</anim>")
    head = body[:end].rstrip(" \t")
    lines = "".join(f'  <attach a="{n}" frombone="{bone}" tobone="{bone}" syncanims="0"/>{newline}' for n in names)
    body = head + ("" if head.endswith("\n") else newline) + lines + " " + body[end:]
    text = text[:block.start()] + body + text[block.end():]
    if not re.search(rf"<definebone>\s*{re.escape(bone)}\s*</definebone>", text, re.I):
        head = re.search(r"<animfile>[ \t]*\r?\n", text)
        text = text[:head.end()] + f" <definebone>{bone}</definebone>{newline}" + text[head.end():]
    first = re.search(r"[ \t]*<(?:attachment|component)>", text)      # an attachment has a <component> of its own
    systems = "".join(f' <attachment>{n}{newline}  <component>{n}<assetreference type="ParticleSystem"><file>{folder}\\{n}.particle'
                      f"</file></assetreference></component>{newline}  <anim>None<component>{n}</component></anim>{newline}"
                      f" </attachment>{newline}" for n in names)
    return text[:first.start()] + systems + text[first.start():]


def set_lists(game):
    """The game's particle set lists as text, the last read first: a mod's own list wins."""
    out = []
    for name in reversed(LISTS):
        for ext in (".xml", ".xml.xmb"):
            try:
                raw = game.raw("effects\\" + name + ext, ext)
            except FileNotFoundError:
                continue
            out.append(raw.decode("utf-8-sig", "replace") if ext == ".xml" else xmbedit.to_xml(*xmbedit.parse(xmbedit.decode(raw))))
            break
    return out


def there(game, stock):
    try:
        game.raw(stock, ".particle.xmb")
        return True
    except FileNotFoundError:          # the Asian Dynasties' smallCannonMuzzle names a seventh file that no archive has
        print(f"{stock}: no such particle, left out")
        return False


AHEAD = -90        # the <offplane> of a system that aims with <usespreader> 1 and leaves the way the unit faces


def turned(raw, stock, prefix, degrees):
    """{file name: text} of copies of the particles `stock` that leave `degrees` to the right of where the game's do."""
    table = []
    for s in stock:
        text = xmbedit.to_xml(*xmbedit.parse(xmbedit.decode(raw(s))))
        fields = {"offplane": ("+", degrees)}
        if field(text, "usespreader") == 0:       # <offplane> is then how wide a cone opens ahead, and nothing there aims it
            cone = abs(field(text, "offplane"))
            fields = {"usespreader": 1, "offaxis": 90, "offaxisspread": cone, "offplane": AHEAD + degrees, "offplanespread": cone}
        table.append((prefix + os.path.basename(s.replace("\\", "/")), s, fields))
    return {name: text.replace("<usespreader>1.000<", "<usespreader>1<") for name, text in mz.fuse_particles(lambda rel: raw(rel[:-len(".particle.xmb")]), table).items()}


def field(text, name):
    return float(re.search(rf"<{name}>([^<]*)<", text)[1])


def write(folder, files):
    os.makedirs(folder, exist_ok=True)
    for file, body in files.items():
        with open(os.path.join(folder, file), "w", encoding="utf-8", newline="\r\n") as fh:
            fh.write(body)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("game", "out"):
        ap.add_argument("--" + name, required=True)
    for name in ("anim", "shot", "folder", "particles"):
        ap.add_argument("--" + name)
    ap.add_argument("--turn", type=float)
    ap.add_argument("--clip")
    ap.add_argument("--length", type=float)
    ap.add_argument("--bone", default="bone_launchpoint")
    ap.add_argument("--prefix", default="muzzle_")
    a = ap.parse_args(argv)
    if a.turn is not None:
        if not a.particles:
            ap.error("--turn needs --particles")
        game = md.Game(a.game, None, None)
        stock = [s.strip() for s in a.particles.split(",") if s.strip()]
        write(a.out, turned(lambda s: game.raw(s, ".particle.xmb"), stock, a.prefix, a.turn))
        print(f"{len(stock)} particles turned {a.turn:g} degrees")
        return 0
    if not (a.anim and a.shot and a.folder):
        ap.error("give --anim, --shot and --folder, or --turn and --particles")
    if (a.clip is None) == (a.length is None):
        ap.error("give --clip or --length")
    if a.clip:
        with open(a.clip, "rb") as fh:
            a.length = gr2_anim.Animation.load(fh.read()).duration
    with open(a.anim, "rb") as fh:
        raw = fh.read()
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    text = raw[len(bom):].decode("utf-8")
    _line, name, at = tag_of(text, a.shot)
    game = md.Game(a.game, None, None)
    stock = [s for s in set_files(set_lists(game), name) if there(game, s)]
    common = os.path.commonprefix([os.path.basename(s.replace("\\", "/")) for s in stock]) if len(stock) > 1 else ""
    ours = [a.prefix + os.path.basename(s.replace("\\", "/"))[len(common):] for s in stock]
    files = mz.fuse_particles(lambda rel: game.raw(rel, ".particle.xmb"),
                              [(n, s, {"initialdormancy": ("+", at * a.length)}) for n, s in zip(ours, stock)])
    write(a.out, files)
    with open(os.path.join(a.out, os.path.basename(a.anim)), "wb") as fh:
        fh.write(bom + attach(text, a.shot, ours, a.folder, a.bone).encode("utf-8"))
    print(f"{name}: {len(ours)} particles on {a.bone}, {at * a.length:.3f} s into {a.shot}: {', '.join(ours)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
