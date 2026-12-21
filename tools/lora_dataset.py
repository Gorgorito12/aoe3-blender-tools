# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds the pictures a LoRA is trained on: of a mod's own hand, from the texture survey's report
(pieces of the textures the mod itself made and its models wear), or of the original game's.

    venv\\Scripts\\python -I tools\\lora_dataset.py <textures.json> --out <folder>
        [--categories buildings,buildingsets,homecity,objects,nuggets,other] [--side 512]
        [--max 900] [--trigger aoe3bt] [--seed 1]
    venv\\Scripts\\python -I tools\\lora_dataset.py --origin stock <the game's bin folder> --out <folder>
        [--categories buildings,homecity,objects,nuggets[,units]] [--side 512] [--max 900] [--work 60]
        [--folder-max 24] [--trigger aoe3bt] [--seed 1] [--descriptions <said.json>]

Without --origin, only textures tagged `own` are used: never the original game's, which are its publisher's. Only
skins (role diffuse: a texture a model names), 512 pixels and up, so nothing is enlarged. A
texture larger than --side gives several pieces, taken where there is something drawn (a piece
that is mostly the flat ground between the strips is skipped).

With `--origin stock`, only the five archives the original game installs (tools/stock_textures.py
checks them), 256 pixels and up, because nearly all its buildings are that size: a smaller texture
is enlarged to --side and its caption says "low resolution", so that the words without it ask for a
sharp one. The textures of tools/lora_benchmark.json and everything like them stay out: they judge
the LoRA. Building sites and ruins are at most --work, and no folder gives more than --folder-max.
What each is made of comes from tools/lora_stock.json, written by a person looking at them. The
list of what went in is dataset.json, and sheets\\sheet_*.png show it.

--descriptions (icons): a JSON object {the icon's path in the game: what it shows, in plain words},
written by a person looking at them; an icon in it is captioned with those words, the others with
the words of their file names, which are often names SDXL does not know.

Each piece is written as <n>.png with <n>.txt beside it: the trigger word, what it is for, the
material when it is known. The folder holds the mod's or the game's art: it belongs outside any
repository, and so does the LoRA trained on it.
"""
import collections
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import stock_textures as stock  # noqa: E402
import texture_survey as ts  # noqa: E402
from aoe3game import ddt  # noqa: E402
from core import airepaint  # noqa: E402
from core.pngio import encode_png  # noqa: E402

WHAT = {"buildings": "a building", "buildingsets": "a building", "homecity": "a city building",
        "objects": "a map object", "nuggets": "a map object", "units": "a unit", "other": "a model"}


def pick(records, categories, side=512):
    """The records a dataset may use: own, worn by a model, big enough, in the categories, each
    distinct texture once."""
    out, seen = [], set()
    for r in records:
        if "error" in r or r.get("origin") != "own" or r.get("role") != "diffuse":
            continue
        if r["category"] not in categories or min(r["w"], r["h"]) < side or r["md5"] in seen:
            continue
        seen.add(r["md5"])
        out.append(r)
    return out


drawn = stock.drawn


def pieces(rgba, side=512, rng=None, per=4):
    """Up to `per` pieces of side x side out of a texture, on a grid, the drawn ones only."""
    h, w = rgba.shape[:2]
    spots = [(y, x) for y in range(0, h - side + 1, side) for x in range(0, w - side + 1, side)]
    if rng is not None:
        rng.shuffle(spots)
    out = []
    for y, x in spots:
        p = rgba[y:y + side, x:x + side]
        if drawn(p):
            out.append(p)
        if len(out) >= per:
            break
    return out


def caption(record, trigger):
    words = [trigger, f"texture of {WHAT.get(record['category'], 'a model')} for a strategy game"]
    if record.get("material"):
        words.append(record["material"])
    words.append("flat even lighting")
    return ", ".join(words)


def build(records, out, categories, side=512, limit=900, trigger="aoe3bt", seed=1):
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(seed)
    chosen = pick(records, categories, side)
    order = rng.permutation(len(chosen))
    n = used = 0
    for i in order:
        r = chosen[int(i)]
        try:
            rgba = ddt.decode(ts._read(*r["at"]), 0)
        except Exception:
            continue
        got = pieces(rgba, side, rng)
        used += bool(got)
        for p in got:
            n += 1
            with open(os.path.join(out, f"{n:05d}.png"), "wb") as fh:
                fh.write(encode_png(np.ascontiguousarray(p[:, :, :3])))
            with open(os.path.join(out, f"{n:05d}.txt"), "w", encoding="utf-8") as fh:
                fh.write(caption(r, trigger))
            if n >= limit:
                return n, used, len(chosen)
    return n, used, len(chosen)


# --------------------------------------------------------------------------------------------------
# The original game's

LIKE = 0.6                  # a texture this like a reserved one gives its layout away: kept out too
REGIONS = ((r"india|deccan|bhakti|udasi|charminar|agra|taj|karni|towerofvictory", "indian"),
           (r"china|chinese|shaolin|confucian|porcelain|summer_palace|temple_of_heaven|white_pagoda", "chinese"),
           (r"japan|dojo|shogu|torii|buddha|golden_pavil|zen|shrine|wokou", "japanese"),
           (r"asian", "asian"), (r"aztec|\\baz|_az_|chinampas|inca", "aztec"),
           (r"iroquois|iro_|longhouse|bark", "iroquois"), (r"lak|sioux|tipi|teepee|cherokee", "plains native"),
           (r"nativ|nat_|jesuit|sufi", "native"),
           (r"\\beast|east_|\\be_|\\bee_|russian", "eastern european"),
           (r"\\bmed\\b|med_|\\bm_|spanish|portug|italy|ottoman|belem|hagia", "mediterranean"),
           (r"west|british|dutch|french|german|swedish", "western european"))
KINDS = ((r"wall|stockade|gate", "wall"), (r"monastery", "monastery"), (r"church|cathedral|notre|hagia", "church"),
         (r"town_center|towncenter|_tc_", "town center"), (r"factory|plant_|cannonworks|krupp", "factory"),
         (r"dock|harbou?r|port\\b", "dock"), (r"house|quarters|hse|generic_building|mansion|estate", "house"),
         (r"fort|castle|outpost|blockhouse|tower|redoubt", "fort"), (r"market|trad|nwtc|store|consulate", "market"),
         (r"academy", "academy"), (r"barrack|war_?hut|arsenal|artillery|dojo", "barracks"),
         (r"mill|farm|paddy|plantation|livestock|corral", "farm"),
         (r"ship|junk|canoe|atakebune|fishing|caravel", "ship"), (r"statue|mural|relief", "statue"),
         (r"pavement|paving|cobble|sidewalk|stone0|dirt|grnd|grass|prairie|rocks", "ground"),
         (r"tree|shrub|bush|leaves|foliage|underbrush|kelp", "plants"), (r"tipi|teepee", "tent"))

UNITS = ((r"sails?\b|sail_", "ship's sails"),
         (r"naval|ship|boat|junk|canoe|galleon", "ship"), (r"eleph|howdah|mahout", "war elephant"),
         (r"horse|camel|learicorn", "horse"), (r"artillery|cannon", "cannon"), (r"train", "train"),
         (r"wagon|cart|stagecoach|xp_car", "wagon"), (r"animals|bird|falcon", "animal"), (r"", "person"))


def colours(rgba, most=3):
    """The names of the colours that cover most of a texture, the largest first."""
    a = rgba[::2, ::2, :3].astype(np.float32).reshape(-1, 3)
    mx, mn = a.max(1), a.min(1)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    r, g, b = a.T
    d = np.maximum(mx - mn, 1.0)
    hue = np.where(mx == r, (g - b) / d % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    names = np.full(len(a), "grey", dtype=object)
    for low, high, name in ((345, 361, "red"), (0, 16, "red"), (16, 40, "orange"), (40, 65, "yellow"),
                            (65, 165, "green"), (165, 255, "blue"), (255, 345, "purple")):
        names[(sat > 0.18) & (hue >= low) & (hue < high)] = name
    warm = (sat > 0.18) & (hue >= 10) & (hue < 55)
    names[warm & (mx < 150)] = "brown"
    names[warm & (mx >= 150) & (sat < 0.45)] = "cream"
    names[(sat <= 0.18) & (mx > 200)] = "white"
    names[(mx < 28)] = ""                               # the unused ground of the atlas
    count = collections.Counter(n for n in names if n)
    total = max(1, sum(count.values()))
    return [n for n, c in count.most_common(most) if c / total > 0.12]


def first(table, text):
    return next((name for pattern, name in table if re.search(pattern, text)), "")


LUM = np.array([0.299, 0.587, 0.114], np.float32)


def surface(rgb, side=32, ground=True):
    """What the surfaces of a texture are like, whatever its layout: the medians over its `side` px
    squares of the detail at three scales (over the square's brightness), the contrast and the
    saturation. Squares with unused ground in them (black or white) do not count, so that a sheet
    of parts and a plain wall can be compared; ground=False counts them (an icon's dark ground is
    part of its drawing)."""
    a = rgb[:, :, :3].astype(np.float32)
    lum, rows = a @ LUM, []
    for y in range(0, a.shape[0] - side + 1, side):
        for x in range(0, a.shape[1] - side + 1, side):
            part, p = lum[y:y + side, x:x + side], a[y:y + side, x:x + side]
            if ground and ((part < 8) | (part > 250)).mean() > 0.1:
                continue
            mean, detail = max(float(part.mean()), 1.0), []
            for _ in range(3):
                n = part.shape[0] // 2
                half = part.reshape(n, 2, n, 2).mean((1, 3))
                detail.append(float((part - half.repeat(2, 0).repeat(2, 1)).std()) / mean)
                part = half
            mx, mn = p.max(2), p.min(2)
            rows.append(detail + [float(lum[y:y + side, x:x + side].std()) / mean,
                                  float(np.median((mx - mn) / np.maximum(mx, 1.0)))])
    return np.median(rows, 0) if rows else np.zeros(5)


# Measured on pieces enlarged and reduced again, which lose some grain: on the game's own pixels about
# half of the round-2 set reads rough, a quarter smooth, a third vivid and a third muted.
ROUGH, VIVID = (0.244, 0.348), (0.255, 0.418)


def state(rgb):
    """What a caption says of the surface itself, from its pixels at the game's size: rough or
    smooth, vivid or muted; nothing about the middle. Without it every caption says the same of a
    worn wall and a clean one, and the LoRA paints them all clean."""
    measured = surface(rgb)
    if not measured.any():                          # no square of it is used: nothing to say
        return []
    grain, middle, _, _, colour = measured
    rough, words = grain + middle, []
    if rough >= ROUGH[1] or rough < ROUGH[0]:
        words.append("rough weathered surface" if rough >= ROUGH[1] else "smooth surface")
    if colour >= VIVID[1] or colour < VIVID[0]:
        words.append("vivid colours" if colour >= VIVID[1] else "muted colours")
    return words


def stock_caption(record, trigger, materials, rgba, enlarged=False):
    """What a caption says: the trigger, what the thing is, what it is made of, its colours, its
    state, and `low resolution` when it had to be enlarged."""
    path = record["path"]
    place, kind = first(REGIONS, path), first(UNITS if record["category"] == "units" else KINDS, path)
    what = " ".join(w for w in (place, kind or WHAT.get(record["category"], "a model").split(" ", 1)[1]) if w)
    words = [trigger, f"texture of {'an' if what[0] in 'aeiou' else 'a'} {what} for a strategy game"]
    if record["work"]:
        ruin = re.search(r"damage|destr|rubble|ruin|_death", path)
        words.append("damaged and burnt" if ruin else "unfinished, bare timber roof frame")
    elif materials.get(path):
        words.append(materials[path])
    got = colours(rgba)
    if got:
        words.append(" and ".join(got) + " colours")
    if re.search(r"snow|winter|quarters_generic", path):
        words.append("snow")
    side = min(rgba.shape[:2])                       # measured at the game's 256, as ROUGH and VIVID were
    words += state(rgba[:, :, :3] if side <= 256 else np.clip(airepaint.resize(rgba[:, :, :3], 256, 256) + 0.5, 0, 255))
    if enlarged:
        words.append("low resolution")
    return ", ".join(words)


FRAMES = {"gold": (187, 150, 70), "silver": (165, 165, 190), "bronze": (120, 80, 50), "olive": (95, 90, 65),
          "blue": (85, 105, 180), "green": (85, 160, 90)}


def frame(rgba):
    """The colour of an icon's frame, or "" when it has none of the game's."""
    n = rgba.shape[0]
    a, b = max(1, n // 64), max(3, 3 * n // 64)
    a = rgba[:, :, :3].astype(np.float32)[a:n - a + 1, a:n - a + 1]
    ring = np.concatenate([x.reshape(-1, 3) for x in (a[:b], a[-b:], a[:, :b], a[:, -b:])])
    lit = ring[ring.max(1) > 60]
    if len(lit) < len(ring) / 4:
        return ""
    mean = lit.mean(0)

    def far(k):
        want = np.array(FRAMES[k], np.float32)
        return float(np.abs(mean - want).sum() + 2 * np.abs((mean - mean.mean()) - (want - want.mean())).sum())
    return min(FRAMES, key=far)


def ground(rgba):
    """What is behind an icon's drawing: "black background", "dark background" or "" when it is a
    scene or a light one. Read in the darker of the two upper corners, since the drawing often
    covers one, and below the glint the frames have along their top."""
    n = rgba.shape[0]
    a, b = n // 8, 5 * n // 16
    strip = rgba[3 * n // 16:3 * n // 8, :, :3].astype(np.float32).max(2)
    level = min(float(np.percentile(c, 70)) for c in (strip[:, a:b], strip[:, n - b:n - a]))
    return "black background" if level < 24 else "dark background" if level < 72 else ""


def subject(path):
    """What an icon shows, from its name: `units\\x\\steppe_rider_icon_64` gives "steppe rider"."""
    parts = path.split("\\")
    for name in (parts[-1], parts[-2]):
        name = re.sub(r"\d+x\d+|[\d\W_]+", " ", name)
        name = re.sub(r"\b(icons?|portraits?|hc|igc|spc|tech|ui|nat|native|team|cm|az|ir|iro|sx|shipment|"
                      r"shared|passive|e|w|s|f|i|t|g|m|c|x|age|units?|buildings?|big|small|new|old)\b", " ", name)
        name = " ".join(name.split())
        if len(name) > 2:
            return name
    return ""


def icon_caption(record, trigger, rgba, said=None):
    """said: {path: what the icon shows}, in place of the words of its file name."""
    kind = {"portrait": "portrait icon", "tech": "upgrade icon"}.get(record["kind"], "icon")
    what = (said or {}).get(record["path"]) or subject(record["path"])
    words = [trigger, f"painted game {kind}" + (f" of {what}" if what else "")]
    if frame(rgba):
        words.append(f"{frame(rgba)} frame")
    if ground(rgba):
        words.append(ground(rgba))
    got = colours(rgba[rgba.shape[0] // 8:-rgba.shape[0] // 8, rgba.shape[1] // 8:-rgba.shape[1] // 8])
    if got:
        words.append(" and ".join(got) + " colours")
    return ", ".join(words)


def reserved(records, names):
    """The paths kept out of a training: the named textures, their other versions (age, building
    site, colour) and whatever looks like one of them."""
    kept = [r for r in records if r["path"] in names]
    families = {stock.family(r["path"]) for r in kept}
    look = "inner" if kept and "inner" in kept[0] else "sig"     # icons share their frames: only what is inside counts
    sigs = np.array([r[look] for r in kept], np.float32).reshape(len(kept), -1)
    return {r["path"] for r in records if stock.family(r["path"]) in families
            or (len(sigs) and float((sigs @ r[look]).max()) >= LIKE)}


def pick_stock(records, out_names, held, work=60, folder_max=24, rng=None):
    """The records to train on: nothing left out or held back, at most `work` building sites and
    ruins and `folder_max` textures of one folder (the two below the category)."""
    order = list(rng.permutation(len(records))) if rng is not None else range(len(records))
    per, sites, chosen = collections.Counter(), 0, []
    for i in order:
        r = records[int(i)]
        if r["path"] in out_names or r["path"] in held:
            continue
        folder = "\\".join(r["path"].split("\\")[:3][:-1] if r["path"].count("\\") < 3
                           else r["path"].split("\\")[:3])
        if per[folder] >= folder_max or (r["work"] and sites >= work):
            continue
        per[folder] += 1
        sites += r["work"]
        chosen.append(r)
    return chosen


def build_stock(game, out, categories, side=512, limit=900, trigger="aoe3bt", seed=1, work=60,
                folder_max=24, notes=None, held=None, expected=stock.ARCHIVES, said=None):
    """Writes the dataset. Returns (pieces, textures used, textures there were, enlarged pieces).
    categories ["icons"]: the icons and portraits, whole, for a LoRA of their own."""
    icons = list(categories) == ["icons"]
    with open(os.path.join(HERE, "lora_stock.json"), encoding="utf-8") as fh:
        notes = notes or json.load(fh)
    if held is None:
        with open(os.path.join(HERE, "lora_benchmark_icons.json" if icons else "lora_benchmark.json"),
                  encoding="utf-8") as fh:
            held = [r["path"] for r in json.load(fh)["reserved"]]
    made_of = {p: m for m, paths in notes["materials"].items() for p in paths}
    rng = np.random.default_rng(seed)
    records = stock.icons(game, expected) if icons else stock.paintings(game, categories, 256, expected)
    missing = {p for p in held if icons or p.split("\\")[0] in categories} - {r["path"] for r in records}
    if missing:
        raise SystemExit(f"reserved but not among the game's paintings: {sorted(missing)}")
    chosen = pick_stock(records, set(notes["leave_out"]), reserved(records, held), work, folder_max, rng)
    os.makedirs(out, exist_ok=True)
    done, thumbs = [], []
    for r in chosen:
        rgba = stock.pixels(r)
        own = min(side, r["w"], r["h"])
        for p in pieces(rgba, own, rng, per=2):
            if len(done) >= limit:
                break
            rgb = np.ascontiguousarray(p[:, :, :3])
            if own < side:
                rgb = np.clip(airepaint.resize(rgb, side, side) + 0.5, 0, 255).astype(np.uint8)
            n = len(done) + 1
            text = icon_caption(r, trigger, p, said) if icons else stock_caption(r, trigger, made_of, p, own < side)
            with open(os.path.join(out, f"{n:05d}.png"), "wb") as fh:
                fh.write(encode_png(rgb))
            with open(os.path.join(out, f"{n:05d}.txt"), "w", encoding="utf-8") as fh:
                fh.write(text)
            done.append({"n": n, "path": r["path"], "enlarged": own < side, "work": r["work"], "caption": text})
            thumbs.append(ts._thumb(rgb, 124))
    with open(os.path.join(out, "dataset.json"), "w", encoding="utf-8") as fh:
        json.dump(done, fh, indent=0)
    cols, rows = 14, 10
    for s in range(0, len(thumbs), cols * rows):
        sheet = np.full((rows * 128, cols * 128, 3), 40, np.uint8)
        for i, t in enumerate(thumbs[s:s + cols * rows]):
            y, x = divmod(i, cols)
            sheet[y * 128:y * 128 + 124, x * 128:x * 128 + 124] = t
        beside = os.path.abspath(out) + "_sheets"           # ai-toolkit trains on every picture under the folder
        os.makedirs(beside, exist_ok=True)
        with open(os.path.join(beside, f"sheet_{s // (cols * rows) + 1:02d}.png"), "wb") as fh:
            fh.write(encode_png(sheet))
    return len(done), len(chosen), len(records), sum(d["enlarged"] for d in done)


def main(argv):
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    src = next((a for a in argv if a.lower().endswith(".json")), None)
    out = opt("--out")
    if opt("--origin") == "stock":
        game = next((a for a in argv if os.path.isdir(os.path.join(a, "art"))), None)
        if not game or not out:
            print(__doc__)
            return 2
        if os.path.isdir(out) and any(f.endswith(".png") for f in os.listdir(out)):
            raise SystemExit(f"{out} already holds a dataset: choose another folder")
        said = None
        if opt("--descriptions"):
            with open(opt("--descriptions"), encoding="utf-8") as fh:
                said = json.load(fh)
        try:
            n, used, pool, grown = build_stock(
                game, out, opt("--categories", ",".join(stock.CATEGORIES)).split(","), int(opt("--side", "512")),
                int(opt("--max", "900")), opt("--trigger", "aoe3bt"), int(opt("--seed", "1")),
                int(opt("--work", "60")), int(opt("--folder-max", "24")), said=said)
        except stock.NotTheOriginal as exc:
            print(f"REFUSED: {exc}")
            return 1
        print(f"{n} pieces ({grown} enlarged) from {used} of {pool} of the original game's textures -> {out}")
        return 0
    if not src or not out:
        print(__doc__)
        return 2
    with open(src, encoding="utf-8") as fh:
        data = json.load(fh)
    records = ts.name(data["textures"])
    if opt("--models"):
        with open(opt("--models"), encoding="utf-8") as fh:
            ts.mark_use(records, json.load(fh)["models"])
    cats = opt("--categories", "buildings,buildingsets,homecity,objects,nuggets,other").split(",")
    n, used, pool = build(records, out, cats, int(opt("--side", "512")), int(opt("--max", "900")),
                          opt("--trigger", "aoe3bt"), int(opt("--seed", "1")))
    print(f"{n} pieces from {used} of {pool} of the mod's own textures -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
