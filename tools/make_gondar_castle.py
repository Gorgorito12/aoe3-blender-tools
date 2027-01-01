# SPDX-License-Identifier: GPL-3.0-or-later
"""Fasilides' Castle in Gondar (Fasil Ghebbi), its main building alone: the model from nothing, and its texture.

    venv\\Scripts\\python -I tools\\make_gondar_castle.py --out <folder> [--draw]
    venv\\Scripts\\python -I tools\\make_gondar_castle.py --out <folder> --game <copy> [--lora <file> | --sheet <png>] [--draw]
    venv\\Scripts\\python -I tools\\make_gondar_castle.py --check [--game <copy>]

Writes castle.obj, one group per part, in the units of the stock models and with each face at its place on the texture, and
castle.json, its triangles per part. The result is the same byte for byte each time: --check writes nothing, compares it with
tools/gondar_castle/made.json (their SHA-256), then looks for holes, faces in one place, loose parts and anything that the flag
would touch (needs bpy, as --draw does).

Without --game no game file is read or needed. With it, the texture is laid out from pieces of that copy's own forts, which it only
reads: layout.png, the big sheet before any paint, castle.png (512 x 512, without alpha) and rails.png (128 x 128, the open rails: alpha 0 is
a hole; no LoRA touches it). --lora has a ComfyUI that is already running (--comfy) paint the whole layout over with that LoRA, and keeps what came
back as sheet.png; --sheet uses such a picture again, with no graphics card, and gives the same bytes. With --game comes props.obj too: the cannon,
crates and spears that stand round the castle, out of that copy's Agra Fort and Indian barracks, which keep the game's own textures. --draw adds pictures from the
game's camera and from the other sides: in clay, or painted for a blue owner when there is a texture.

The parts are in tools/gondar_castle (what each one does: its README.md)."""
import argparse
import hashlib
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(HERE, "gondar_castle")
sys.path.insert(0, PARTS)
import atlas as A  # noqa: E402
import model as M  # noqa: E402
import props as P  # noqa: E402

VIEWS = {"front": -40, "right": 50, "behind": 140, "left": 230}            # the turn of each; the first is how the game shows a building


def obj(m, places):
    """The model as Wavefront text; the back of a face drawn from both sides is in it too."""
    out, body, ids, uvs, last = ["# Fasilides' Castle; Z is up; castle.png and rails.png"], [], {}, {}, (None, None)
    for (part, role, pts, tris, _uv, _tag), corners in zip(m.faces, places):
        sheet, side = ("rails", A.RAIL_SHEET) if role in A.CUT else ("castle", A.SHEET)
        if part != last[0]:
            body.append(f"g {part.replace(' ', '_')}")
        if (part, sheet) != last:
            body.append("usemtl " + sheet)
            last = part, sheet
        v = []
        for p, (x, y) in zip(pts, corners):
            a = "v " + " ".join(f"{c + 0.0:.4f}".replace("-0.0000", "0.0000") for c in p)
            b = f"vt {x / side:.5f} {1 - y / side:.5f}"
            for table, text in ((ids, a), (uvs, b)):
                if text not in table:
                    table[text] = len(table) + 1
                    out.append(text)
            v.append((ids[a], uvs[b]))
        body += ["f " + " ".join(f"{v[i][0]}/{v[i][1]}" for i in t) for t in tris]
    return "\n".join(out + body) + "\n"


def files(m, places):
    counts = {"triangles": m.count(), "round it": P.count(), "limit": M.LIMIT, "parts": {p: m.count(p) for p in m.parts()}}
    return {"castle.obj": obj(m, places).encode(), "castle.json": (json.dumps(counts, indent=1) + "\n").encode()}


def digests(made): return {name: hashlib.sha256(data).hexdigest() for name, data in made.items()}


def game(o, work):
    """The copy of the game; its models are unpacked in `work`."""
    sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools")]
    import hc_scene
    return hc_scene.Copy(o.game, work)


def texture(o, copy):
    """layout.png, sheet.png when a LoRA paints, castle.png and rails.png; gives the last two."""
    import numpy as np
    from PIL import Image
    import paint
    rgb, keep = paint.base(copy)
    save = lambda a, name: Image.fromarray(a).save(os.path.join(o.out, name))  # noqa: E731
    save(np.clip(rgb, 0, 255).astype(np.uint8), "layout.png")
    if o.lora:
        from core import comfy
        rgb = np.round(np.clip(rgb, 0, 255))
        save(paint.repaint(rgb, comfy.Client(o.comfy, timeout=900), o.lora, o.strength, o.seed).astype(np.uint8), "sheet.png")
    sheet = os.path.join(o.out, "sheet.png") if o.lora else o.sheet
    if sheet:
        new = np.asarray(Image.open(sheet).convert("RGB"), np.float32)
        if new.shape != rgb.shape:
            raise SystemExit(f"{sheet}: {new.shape[1]} x {new.shape[0]}, not {rgb.shape[1]} x {rgb.shape[0]}")
        rgb = paint.merge(rgb, new, keep)
    castle = paint.finish(rgb)
    save(castle, "castle.png")
    rails = paint.rails(copy)
    save(rails, "rails.png")
    return Image.fromarray(np.dstack([castle, np.full(castle.shape[:2], 255, np.uint8)])), Image.fromarray(rails)


def draw_all(m, places, pictures, things, copy, out):
    import draw
    draw.low_priority()
    for name, turn in VIEWS.items():
        draw.clear()
        draw.light()
        draw.put_ground()
        if pictures:
            draw.put_painted(m, places, pictures, A.CUT)
            draw.put_things(things, {t: copy.image(t) for _m, t in P.SOURCES.values()})
        else:
            draw.put_model(m, culled=True)
            draw.put_square(M.HALF)
        draw.game_camera((1400, 1240), 42, turn, look=(0, 0, 9))
        draw.render(os.path.abspath(os.path.join(out, name + ".png")), 24)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--out", help="folder for the files (made if missing)")
    a.add_argument("--draw", action="store_true", help="pictures too")
    a.add_argument("--check", action="store_true", help="compare with made.json and look for faults; with --game, in what stands round it too; writes nothing")
    a.add_argument("--game", help="a copy of the game: makes the texture too, out of its own, and takes what stands round the castle from it (props.obj)")
    a.add_argument("--lora", help="with --game: the LoRA file, by its name in ComfyUI, that paints the layout over")
    a.add_argument("--comfy", default="http://127.0.0.1:8188", help="where ComfyUI answers")
    a.add_argument("--strength", type=float, default=.45, help="how far the paint may go from the layout")
    a.add_argument("--seed", type=int, default=3)
    a.add_argument("--sheet", help="with --game: a sheet.png painted before, instead of --lora")
    o = a.parse_args(argv)
    if not (o.out or o.check):
        a.error("--out or --check")
    if (o.lora or o.sheet) and not (o.game and o.out) or o.lora and o.sheet:
        a.error("--lora or --sheet, one of them, with --game and --out")
    m = M.castle()
    places = A.place(m)
    made = files(m, places)
    if o.check:
        with open(os.path.join(PARTS, "made.json"), encoding="utf-8") as f:
            known = json.load(f)
        wrong = [n for n, h in digests(made).items() if known.get(n) != h]
        for n in wrong:
            print("different:", n)
        import check
        with tempfile.TemporaryDirectory() as work:
            return 1 if check.main(game(o, work) if o.game else None) or wrong else 0
    os.makedirs(o.out, exist_ok=True)
    for name, data in made.items():
        with open(os.path.join(o.out, name), "wb") as f:
            f.write(data)
    print(m.count(), "triangles, and", P.count(), "of what stands round it, of", M.LIMIT)
    copy, pictures, things = None, None, []
    if o.game:
        copy = game(o, o.out)
        pictures, things = texture(o, copy), P.place(copy)
        with open(os.path.join(o.out, "props.obj"), "w", encoding="utf-8", newline="\n") as f:
            f.write(P.obj(things))
    if o.draw:
        draw_all(m, places, pictures, things, copy, o.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
