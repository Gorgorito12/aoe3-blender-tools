# SPDX-License-Identifier: GPL-3.0-or-later
"""The original game's own painted textures, read in memory from its archives: what
tools/lora_dataset.py trains on with `--origin stock` and tools/lora_eval.py compares with.

    venv\\Scripts\\python -I tools\\stock_textures.py <the game's bin folder> --sheets <folder>
        [--categories buildings,homecity,objects,nuggets | icons] [--side 256]

Only the five archives the game installs, art\\Art1.bar to Art5.bar, and only when their bytes are
the installed ones: a loose file or another archive in the folder, which is how a mod is put in,
is never opened. Nothing is extracted or written into the game's folder.

`paintings` leaves out what is not a painting of a thing: bump, normal and specular maps (by name
and by look), skies, shader samples, test and joke models; and the near copies of one already
taken (the same house in three colours, or with snow).

--sheets writes numbered contact sheets and index.json, for a person to look at and to note what
each is made of. They are pictures of the game's art: keep them out of any repository.
"""
import hashlib
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import bar  # noqa: E402
import texture_survey as ts  # noqa: E402
from aoe3game import ddt  # noqa: E402
from core.pngio import encode_png  # noqa: E402

# the first 16 digits of each archive's SHA-256, as the game installs it
ARCHIVES = {"art1.bar": "63ed042aef7ec535", "art2.bar": "d965e284be8674d4", "art3.bar": "71eafc021dace483",
            "art4.bar": "77933717d8a9c2fd", "art5.bar": "af3a4924165cd157"}
CATEGORIES = ("buildings", "homecity", "objects", "nuggets")
SAME = 0.9                  # two pictures this alike are one, in another colour or with snow
# not a painting: maps of relief and shine, skies and backdrops, samples, stand-ins and jokes
NOT_PAINT = re.compile(r"bump|normal|spec(?=\d|\b|_)|_nrm|alphatest|shader_|shader_object|\bsky|sky_|twilight|"
                       r"backgr?oud|backdrop|stand[ _]?in|\btest|test_object|footprint|monster_truck|"
                       r"george_crushington|fluffy|map_diffuse|alpha\b|shadow")
WORK = re.compile(r"_con(?=\b|_)|construct?|scaffold|damage|destr|rubble|ruin|_death")
LUM = np.array([0.299, 0.587, 0.114], np.float32)


class NotTheOriginal(RuntimeError):
    pass


def archives(game, expected=ARCHIVES):
    """The paths of the game's art archives. Raises NotTheOriginal when one is missing or is not
    the file the game installs."""
    folder = os.path.join(game, "art")
    found = {n.lower(): os.path.join(folder, n) for n in os.listdir(folder)} if os.path.isdir(folder) else {}
    out = []
    for name, want in expected.items():
        if name not in found:
            raise NotTheOriginal(f"{name} is not in {folder}")
        h = hashlib.sha256()
        with open(found[name], "rb") as fh:
            while chunk := fh.read(1 << 24):
                h.update(chunk)
        if not h.hexdigest().startswith(want):
            raise NotTheOriginal(f"{found[name]} is not the original game's file")
        out.append(found[name])
    return out


def signature(rgba):
    """32 x 32 luminance, without its mean and at unit length: the dot of two is how alike they are."""
    lum = rgba[:, :, :3].astype(np.float32) @ LUM
    ys = np.linspace(0, lum.shape[0], 33).astype(int)
    xs = np.linspace(0, lum.shape[1], 33).astype(int)
    small = np.add.reduceat(np.add.reduceat(lum, ys[:-1], 0), xs[:-1], 1)
    small /= np.outer(np.diff(ys), np.diff(xs))
    small -= small.mean()
    return (small / max(float(np.linalg.norm(small)), 1e-6)).ravel()


def relief(rgba):
    """True for a map of relief or shine that its name does not give away."""
    mean = rgba[:, :, :3].reshape(-1, 3).mean(0)
    return bool(ddt.is_packed_normal_map(rgba)) or (mean[2] > 170 and mean[2] - mean[1] > 50)


def family(path):
    """What a texture is a version of: its folder and its name without age, state or letter."""
    folder, _, stem = path.rpartition("\\")
    stem = re.sub(r"(age)?[ _]?\d+(age)?|_con\b|construct\w*|damaged?\w*|destr\w*|diffuse|color(map)?|_[a-c]\b",
                  "", stem)
    return folder + "\\" + re.sub(r"[ _]+", "_", stem).strip("_")


def paintings(game, categories=CATEGORIES, side=256, expected=ARCHIVES, unique=True, only=None):
    """One record per painted texture: path (below art, lower case), at (file, offset, size), w, h,
    category, md5, work (a building site, a ruin), sig. Sorted by path, so it is always the same list. only: the paths
    wanted, when the rest need not be decoded."""
    out, seen = [], set()
    for archive in archives(game, expected):
        for stored, offset, size in bar.read_entries(archive):
            if not stored.lower().endswith(".ddt"):
                continue
            path = os.path.splitext(ts.norm(stored))[0]
            cat = ts.category(stored)
            if cat not in categories or ts.role_of(stored, cat) != "diffuse" or NOT_PAINT.search(path):
                continue
            if only is not None and path not in only:
                continue
            data = ts._read(archive, offset, size)
            md5 = hashlib.md5(data).hexdigest()
            if md5 in seen:
                continue
            seen.add(md5)
            try:
                head = ddt.read_header(data)
                if min(head.width, head.height) < side:
                    continue
                rgba = ddt.decode(data, 0)
            except (ddt.DdtError, ValueError):
                continue
            if relief(rgba) or not drawn(rgba):
                continue
            out.append({"path": path, "at": (archive, offset, size), "w": head.width, "h": head.height,
                        "category": cat, "md5": md5, "work": bool(WORK.search(path)), "sig": signature(rgba)})
    out.sort(key=lambda r: (r["work"], r["path"]))          # of two alike, the finished building stays
    if unique:
        kept, sigs = [], np.zeros((0, 1024), np.float32)
        for r in out:
            if len(sigs) and float((sigs @ r["sig"]).max()) >= SAME:
                continue
            kept.append(r)
            sigs = np.vstack([sigs, r["sig"]])
        out = kept
    return sorted(out, key=lambda r: r["path"])


NOT_ICON = re.compile(r"bump|normal_|_mask|alpha|\\btest|blank|empty|template|placeholder|monster_truck|"
                      r"george_crushington|fluffy|learicorn|ice_cream")


def icons(game, expected=ARCHIVES, unique=True, only=None):
    """The game's small pictures, as records like those of `paintings` with kind: "tech" (ui\\techs,
    64 px), "portrait" (a unit or a building, 128 px) or "icon" (the rest of them, 64 px)."""
    out, seen = [], set()
    for archive in archives(game, expected):
        for stored, offset, size in bar.read_entries(archive):
            path = os.path.splitext(ts.norm(stored))[0]
            if not stored.lower().endswith(".ddt") or NOT_ICON.search(path) or (only is not None and path not in only):
                continue
            kind = ("portrait" if "portrait" in path else "tech" if path.startswith("ui\\techs\\")
                    else "icon" if "icon" in path.split("\\")[-1] or path.startswith("ui\\units\\") else "")
            if not kind:
                continue
            data = ts._read(archive, offset, size)
            md5 = hashlib.md5(data).hexdigest()
            if md5 in seen:
                continue
            seen.add(md5)
            try:
                head = ddt.read_header(data)
                if head.width != head.height or head.width != (128 if kind == "portrait" else 64):
                    continue
                rgba = ddt.decode(data, 0)
            except (ddt.DdtError, ValueError):
                continue
            if relief(rgba) or not drawn(rgba, 0.6):
                continue
            out.append({"path": path, "at": (archive, offset, size), "w": head.width, "h": head.height,
                        "category": "icons", "kind": kind, "md5": md5, "work": False, "sig": signature(rgba),
                        "inner": signature(rgba[head.height // 8:-head.height // 8, head.width // 8:-head.width // 8])})
    return alone(out) if unique else sorted(out, key=lambda r: r["path"])


def alone(records):
    """The records without the ones nearly the same as an earlier one, by path."""
    kept, sigs = [], np.zeros((0, 1024), np.float32)
    for r in sorted(records, key=lambda r: r["path"]):
        if len(sigs) and float((sigs @ r["sig"]).max()) >= SAME:
            continue
        kept.append(r)
        sigs = np.vstack([sigs, r["sig"]])
    return kept


def drawn(piece, flat=0.45):
    """False for a picture that is mostly one flat colour: the unused ground of an atlas."""
    q = (piece[:, :, :3] // 8).reshape(-1, 3)
    _, counts = np.unique(q, axis=0, return_counts=True)
    return counts.max() / len(q) < flat and float(piece[:, :, :3].std()) > 12.0


def pixels(record):
    return ddt.decode(ts._read(*record["at"]), 0)


def sheets(records, folder, cell=160, cols=10, rows=8):
    """Contact sheets of all the records in order, and index.json: the path of each number."""
    os.makedirs(folder, exist_ok=True)
    per = cols * rows
    for s in range(0, len(records), per):
        sheet = np.full((rows * cell, cols * cell, 3), 40, np.uint8)
        for i, r in enumerate(records[s:s + per]):
            y, x = divmod(i, cols)
            sheet[y * cell:(y + 1) * cell - 4, x * cell:(x + 1) * cell - 4] = ts._thumb(pixels(r), cell - 4)
        with open(os.path.join(folder, f"sheet_{s // per + 1:02d}.png"), "wb") as fh:
            fh.write(encode_png(sheet))
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8") as fh:
        json.dump([{"n": i, "path": r["path"], "w": r["w"], "h": r["h"], "work": r["work"]}
                   for i, r in enumerate(records)], fh, indent=0)


def main(argv):
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    game = next((a for a in argv if os.path.isdir(a)), None)
    if not game or not opt("--sheets"):
        print(__doc__)
        return 2
    try:
        if opt("--categories") == "icons":
            records = icons(game)
        else:
            records = paintings(game, opt("--categories", ",".join(CATEGORIES)).split(","), int(opt("--side", "256")))
    except NotTheOriginal as exc:
        print(f"REFUSED: {exc}")
        return 1
    sheets(records, opt("--sheets"))
    by = {}
    for r in records:
        kind = r.get("kind", r["category"])
        by[kind] = by.get(kind, 0) + 1
    print(f"{len(records)} paintings {by}, {sum(r['work'] for r in records)} of them building sites or ruins, "
          f"{sum(min(r['w'], r['h']) >= 512 for r in records)} of 512 px or more -> {opt('--sheets')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
