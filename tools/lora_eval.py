# SPDX-License-Identifier: GPL-3.0-or-later
"""Measures how close a LoRA of the original game's hand brings Stable Diffusion to the original
textures, on the fixed benchmark of tools/lora_benchmark.json: the same words and seeds, with each
LoRA and with none.

    venv\\Scripts\\python -I tools\\lora_eval.py <the game's bin folder> --out <folder>
        --dataset <the training folder> [--loras a.safetensors,b.safetensors] [--strength 0.8]
        [--denoise 0.7] [--only buildings|units] [--side 256]
        [--icons] [--size 512] [--crisp 1] [--url http://127.0.0.1:8188] [--only-report]

Two tests, over the original textures that were kept out of the training (24 of buildings, cities
and objects; 12 of units), told apart in the summary:

1. text: a texture from the words alone, three seeds each;
2. repaint: the reserved texture flattened to a few colours, as the add-on paints, then repainted
   over its edges as the add-on does, and compared with the true one.

Every result is brought to the size the game uses and its surfaces are measured, square by square,
as ratios of the original's (1 is the same): the detail at three scales (grain, middle, broad),
the contrast and the saturation; also the colour distance, how far edges moved, and how like the
nearest training picture it is (over 0.9 would be a copy). `score` is the mean of what is wrong
with the five ratios: the lower, the closer. The measures say how alike the surfaces
are, not whether a person is fooled: tools/blind_test.py asks that.

--icons uses tools/lora_benchmark_icons.json instead (24 icons and portraits, at 128 px).
--size is the size a picture is drawn at before it is brought to --side: a LoRA trained at 512 px
on textures of 256 draws its detail at the game's scale at 512. Pictures already in --out are not
drawn again. --crisp is how much every result is sharpened before it is measured: the original's
textures were, after they were reduced (0 for none; the pictures in --out stay as drawn). It writes
report.json, summary.txt and compare_*.png. They show the game's art: keep them out of any
repository.
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import lora_dataset  # noqa: E402
import stock_textures as stock  # noqa: E402
import texture_survey as ts  # noqa: E402
from core import airepaint, comfy, texmaker  # noqa: E402
from core.pngio import encode_png, read_png  # noqa: E402

LUM = np.array([0.299, 0.587, 0.114], np.float32)
WORDS = "texture of {what} for a strategy game, {prompt}"
ICON = {"portrait": "painted game portrait icon of {prompt}, olive frame",
        "icon": "painted game icon of {prompt}, bronze frame",
        "tech": "painted game upgrade icon of {prompt}, gold frame"}
NEGATIVE = airepaint.NEGATIVE


def load(path):
    with open(path, "rb") as fh:
        return read_png(fh.read())[:, :, :3]


def save(path, rgb):
    with open(path, "wb") as fh:
        fh.write(encode_png(np.ascontiguousarray(rgb)))


def shrink(rgb, side):
    return np.clip(airepaint.resize(rgb, side, side) + 0.5, 0, 255).astype(np.uint8)


def simplified(rgb, levels=8):
    """The texture as a generator would paint it: broad areas of flat colour with their lines, and
    none of the surface's own grain. What the repaint starts from."""
    a = rgb[:, :, :3].astype(np.float32)
    for spread in (70.0, 50.0, 40.0, 30.0):         # averages inside the areas, not across strong edges
        for step in (1, 2):
            near = [np.roll(a, (dy * step, dx * step), (0, 1)) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
            weight = [np.exp(-(np.abs(n - a).mean(2, keepdims=True) / spread) ** 2) for n in near]
            a = sum(n * w for n, w in zip(near, weight)) / sum(weight)
    lum = np.maximum(a @ LUM, 1.0)[:, :, None]
    step = 255.0 / (levels - 1)                     # few steps of light; the hue stays as it is
    return np.clip(a * np.maximum(np.round(lum / step) * step, 10.0) / lum, 0, 255).astype(np.uint8)


def measure(new, true, icon=False):
    """How far `new` is from `true`, both at the game's size. See the module's text. icon: both are
    measured at 128 px inside the frame, in 16 px squares, dark ground and all: 32 px squares
    without the ground left a 64 px icon on a dark ground with nothing to measure, and that read as
    a perfect match."""
    if icon:
        new, true = (shrink(x[:, :, :3], 128)[10:-10, 10:-10] for x in (new, true))
        a, b = (np.maximum(lora_dataset.surface(x, 16, ground=False), 1e-3) for x in (new, true))
    else:
        a, b = np.maximum(lora_dataset.surface(new), 1e-3), np.maximum(lora_dataset.surface(true), 1e-3)
    ratio = a / b
    out = {k: round(float(v), 3) for k, v in zip(("grain", "middle", "broad", "contrast", "saturation"), ratio)}
    out["colour"] = round(float(np.linalg.norm(new[:, :, :3].reshape(-1, 3).mean(0)
                                               - true[:, :, :3].reshape(-1, 3).mean(0))), 1)
    out["score"] = round(float(np.minimum(np.abs(np.log(ratio)), 2.0).mean()), 3)
    return out


def nearest(rgb, sigs):
    return round(float((sigs @ stock.signature(rgb)).max()), 3) if len(sigs) else 0.0


def table(rows):
    """One line per LoRA and test: the medians of every measure."""
    keys = ("score", "grain", "middle", "broad", "contrast", "saturation", "colour", "nearest", "shift")
    out = [f"{'LoRA':28} {'of':9} {'test':8} {'n':>4} " + " ".join(f"{k:>10}" for k in keys)]
    for of, test, name in sorted({(r["of"], r["test"], r["lora"]) for r in rows}):
        rs = [r for r in rows if (r["of"], r["test"], r["lora"]) == (of, test, name)]
        med = {k: np.median([r[k] for r in rs]) for k in keys[:-1]}
        moved = sum(tuple(r["shift"]) != (0, 0) for r in rs) if test == "repaint" else 0
        out.append(f"{name:28} {of:9} {test:8} {len(rs):4} " + " ".join(f"{med[k]:10.3f}" for k in keys[:-1])
                   + f" {moved:10}")
    return "\n".join(out)


def main(argv):
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    game = next((a for a in argv if os.path.isdir(os.path.join(a, "art"))), None)
    out, dataset = opt("--out"), opt("--dataset")
    if not game or not out or not dataset:
        print(__doc__)
        return 2
    icons = "--icons" in argv
    fixed = "lora_benchmark_icons.json" if icons else "lora_benchmark.json"
    with open(os.path.join(HERE, fixed), encoding="utf-8") as fh:
        bench = json.load(fh)
    side = int(opt("--side", "128" if icons else "256"))
    strength, denoise = float(opt("--strength", "0.8")), float(opt("--denoise", "0.7"))
    size, sharp = int(opt("--size", "512")), float(opt("--crisp", "1"))
    loras = [None] + [x for x in (opt("--loras") or "").split(",") if x]
    client = comfy.Client(opt("--url", comfy.DEFAULT_URL), timeout=120)
    if "--only-report" not in argv:
        problems = client.check() if client.alive() else [f"ComfyUI does not answer at {client.url}"]
        problems += [f"{x} is not in ComfyUI's loras" for x in loras[1:] if not problems and x not in client.loras()]
        if problems:
            raise SystemExit("; ".join(problems))
    os.makedirs(out, exist_ok=True)
    try:
        names = {r["path"] for r in bench["reserved"]}
        records = {r["path"]: r for r in (stock.icons(game, only=names) if icons else
                                          stock.paintings(game, stock.CATEGORIES + ("units",), only=names))}
    except stock.NotTheOriginal as exc:
        print(f"REFUSED: {exc}")
        return 1
    truth, sigs = [], []
    for item in bench["reserved"]:
        rgba = stock.pixels(records[item["path"]])
        own = min(rgba.shape[:2])
        truth.append(shrink(rgba[:own, :own, :3], side))
    for f in sorted(os.listdir(dataset)):
        if f.endswith(".png"):
            sigs.append(stock.signature(load(os.path.join(dataset, f))))
    sigs = np.array(sigs, np.float32)
    kinds = ["icons" if icons else "units" if r["path"].startswith("units") else "buildings" for r in bench["reserved"]]
    wanted = [i for i, k in enumerate(kinds) if opt("--only", k) == k]

    rows, t0, drew = [], time.time(), 0
    for lora in loras:
        name = os.path.splitext(lora)[0] if lora else "none"
        tag = (f"{name}_s{strength:g}" if lora else name) + ("" if size == 1024 else f"_g{size}")
        os.makedirs(os.path.join(out, tag), exist_ok=True)
        args = {"lora": lora, "lora_strength": strength} if lora else {}
        for i in wanted:
            item = bench["reserved"][i]
            words = (ICON[item["what"]] if icons else WORDS).format(**item)
            # what the captions say of the picture itself, said as in the training
            said = [lora_dataset.ground(truth[i])] if icons else lora_dataset.state(truth[i])
            words = ", ".join([words] + [w for w in said if w])
            words = f"{bench.get('trigger', texmaker.TRIGGER)}, {words}" if lora else words
            for seed in bench["seeds"]:
                path = os.path.join(out, tag, f"text_{i:02d}_{seed}.png")
                if not os.path.exists(path):
                    if "--only-report" in argv:
                        continue
                    png = client.run(comfy.texture_workflow(prompt=words, negative=NEGATIVE, seed=seed, width=size,
                                                            height=size, **args))
                    save(path, shrink(read_png(png)[:, :, :3], side))
                    drew += 1
                new = airepaint.crisp(load(path), sharp)
                rows.append({"lora": tag, "of": kinds[i], "test": "text", "item": i, "seed": seed, "shift": (0, 0),
                             "nearest": nearest(new, sigs), **measure(new, truth[i], icons)})
            seed = bench["seeds"][0]
            path = os.path.join(out, tag, f"repaint_{i:02d}_{denoise:g}.png")
            if not os.path.exists(path):
                if "--only-report" in argv:
                    continue
                plain = simplified(truth[i])
                new = airepaint.repaint_region(plain, client, prompt=words, negative=NEGATIVE, strength=denoise,
                                               seed=seed, name=f"bench{i}", workflow_args=args, long=size)
                save(path, np.asarray(new)[:, :, :3].astype(np.uint8))
                drew += 1
            new = airepaint.crisp(load(path), sharp)
            rows.append({"lora": tag, "of": kinds[i], "test": "repaint", "item": i, "seed": seed,
                         "shift": airepaint.edge_shift(truth[i], new), "nearest": nearest(new, sigs),
                         **measure(new, truth[i], icons)})
        print(f"{tag}: {drew} pictures drawn so far, {time.time() - t0:.0f} s", flush=True)

    for i in wanted:                                # what the repaint starts from, as the floor
        rows.append({"lora": "(before the repaint)", "of": kinds[i], "test": "repaint", "item": i, "seed": 0,
                     "shift": (0, 0), "nearest": 0.0, **measure(simplified(truth[i]), truth[i], icons)})
    text = table(rows)
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=0)
    with open(os.path.join(out, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    tags = list(dict.fromkeys(r["lora"] for r in rows if not r["lora"].startswith("(")))
    cell = 192
    for test in ("text", "repaint"):
        for part in range(0, len(wanted), 8):
            sheet = np.full((8 * cell, (len(tags) + 1 + (test == "repaint")) * cell, 3), 40, np.uint8)
            for y, i in enumerate(wanted[part:part + 8]):
                line = [truth[i]] + ([simplified(truth[i])] if test == "repaint" else [])
                for tag in tags:
                    end = bench["seeds"][0] if test == "text" else f"{denoise:g}"
                    f = os.path.join(out, tag, f"{test}_{i:02d}_{end}.png")
                    line.append(airepaint.crisp(load(f), sharp) if os.path.exists(f)
                                else np.zeros((side, side, 3), np.uint8))
                for x, img in enumerate(line):
                    sheet[y * cell:(y + 1) * cell - 4, x * cell:(x + 1) * cell - 4] = ts._thumb(img, cell - 4)
            save(os.path.join(out, f"compare_{test}_{part // 8 + 1}.png"), sheet)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
