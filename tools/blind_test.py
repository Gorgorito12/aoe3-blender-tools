# SPDX-License-Identifier: GPL-3.0-or-later
"""A blind test of generated textures against the original game's: one picture at a time, and the
person says "original" or "made". Runs on this PC only (127.0.0.1), in the browser.

    venv\\Scripts\\python -I tools\\blind_test.py <the game's bin folder> --made <folder of PNGs>
        --out <answers.json> [--pattern text_] [--only buildings|units|icons] [--count 60]
        [--crisp 1] [--seed 1] [--port 8190] [--no-open]

Half the pictures are the reserved originals of tools/lora_benchmark.json (cut in pieces, so that
there are enough), half are cut the same way from --made (a folder of tools/lora_eval.py); all go
through the same DXT1 the game stores its textures in, at the same size. The page never says which
is which, and its addresses do not either.

--only icons takes the 24 icons of tools/lora_benchmark_icons.json and a folder of `lora_eval.py
--icons`: whole pictures, not pieces, each original and made one brought to the original's own size
(64 or 128) and then to 128 the same way, one made picture of each; so 48 at most.

--crisp sharpens the made ones as tools/lora_eval.py does (0: as they were drawn).

For a person who is not at this PC: --sheet <picture.png> writes the same pictures numbered, 20 to a
sheet, instead of the page, and --originals 1,4,9 (the numbers the person took for originals, with the
same other options) counts the answers.

The result is how many were right. Under 60 % of 60 answers is no better than guessing can give:
it does not prove the pictures are alike, only that they were not told apart.
"""
import html
import json
import math
import os
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import stock_textures as stock  # noqa: E402
from aoe3game import ddt  # noqa: E402
from core import airepaint  # noqa: E402
from core.pngio import encode_png, read_png  # noqa: E402

SIDE = 128


def same_road(rgb):
    """A picture as the game would show it: written to DXT1 and read back."""
    rgba = np.dstack([rgb[:, :, :3], np.full(rgb.shape[:2], 255, np.uint8)])
    return ddt.decode(ddt.write(rgba, ddt.DXT1, alpha=0, usage=0, mips=False), 0)[:, :, :3]


def game_size(rgba):
    """A texture's upper square at the size the pictures of lora_eval.py have."""
    own = min(rgba.shape[:2])
    img = rgba[:own, :own, :3]
    if own == 2 * SIDE:
        return img
    return np.clip(airepaint.resize(img, 2 * SIDE, 2 * SIDE) + 0.5, 0, 255).astype(np.uint8)


def as_icon(rgb, own):
    """An icon at the game's own size (`own`, 64 or 128), then at SIDE: the original and the made
    one go the same road, so that neither is told by its sharpness."""
    def to(img, side):
        if img.shape[0] == side:
            return img
        return np.clip(airepaint.resize(img[:, :, :3], side, side) + 0.5, 0, 255).astype(np.uint8)
    return to(to(rgb[:, :, :3], own), SIDE)


def cuts(images, rng):
    """Quarters of the pictures, the drawn ones, in a random order but with every picture used
    before any gives a second quarter."""
    each = []
    for img in images:
        spots = [(y, x) for y in (0, SIDE) for x in (0, SIDE)
                 if img.shape[0] >= y + SIDE and img.shape[1] >= x + SIDE]
        rng.shuffle(spots)
        parts = [img[y:y + SIDE, x:x + SIDE] for y, x in spots]
        each.append([p for p in parts if stock.drawn(p)])
    rng.shuffle(each)
    return [e[i] for i in range(4) for e in each if len(e) > i]


def deck(originals, made, count, seed, whole=False):
    """[(picture, is it original)] in a random order, half and half; `whole` pictures (icons) are
    not cut."""
    rng = np.random.default_rng(seed)
    def take(images):
        return [images[i] for i in rng.permutation(len(images))] if whole else cuts(images, rng)
    ours, theirs = take(originals), take(made)
    half = min(count // 2, len(ours), len(theirs))
    if not half:
        raise SystemExit("there are not enough pictures")
    cards = [(same_road(p), True) for p in ours[:half]]
    cards += [(same_road(p), False) for p in theirs[:half]]
    return [cards[i] for i in rng.permutation(len(cards))]


def chance(right, total):
    """The probability of `right` or more hits by guessing."""
    return sum(math.comb(total, k) for k in range(right, total + 1)) / 2 ** total


def verdict(answers):
    right, total = sum(a["right"] for a in answers), len(answers)
    part = right / max(total, 1)
    return {"right": right, "total": total, "percent": round(100 * part, 1),
            "by_chance": round(chance(right, total), 4),
            "originals_taken_for_made": sum(a["original"] and not a["right"] for a in answers),
            "made_taken_for_originals": sum(not a["original"] and not a["right"] for a in answers),
            "told_apart": part >= 0.6}


GLYPHS = {"0": "75557", "1": "26227", "2": "71747", "3": "71717", "4": "55711",
          "5": "74717", "6": "74757", "7": "71111", "8": "75757", "9": "75717"}


def number(n, size=5):
    """A number as white squares on dark grey: (5 * size) x (4 * size a digit)."""
    rows = np.hstack([np.array([[int(row) >> b & 1 for b in (2, 1, 0)] + [0] for row in GLYPHS[d]]) for d in str(n)])
    big = rows.repeat(size, 0).repeat(size, 1)[:, :, None]
    return np.where(big, 255, 34).astype(np.uint8).repeat(3, 2)


def sheets(cards, path, cols=4, per=20):
    """The cards numbered, `per` to a sheet, at twice their size. Returns the files."""
    made, cell, top = [], 2 * SIDE + 12, 37
    for s in range(0, len(cards), per):
        part = cards[s:s + per]
        sheet = np.full((-(-len(part) // cols) * (cell + top), cols * cell, 3), 34, np.uint8)
        for i, (picture, _) in enumerate(part):
            y, x = (i // cols) * (cell + top), (i % cols) * cell
            label = number(s + i + 1)
            sheet[y + 8:y + 8 + label.shape[0], x + 6:x + 6 + label.shape[1]] = label
            sheet[y + top:y + top + 2 * SIDE, x + 6:x + 6 + 2 * SIDE] = picture.repeat(2, 0).repeat(2, 1)
        made.append(f"{os.path.splitext(path)[0]}_{s // per + 1}.png")
        with open(made[-1], "wb") as fh:
            fh.write(encode_png(sheet))
    return made


PAGE = """<!doctype html><meta charset=utf-8><title>Original?</title><style>body{{background:#222;color:#eee;
font:18px sans-serif;text-align:center}}img{{width:512px;height:512px;image-rendering:auto;margin:20px}}
button{{font-size:20px;padding:12px 30px;margin:0 12px}}</style>{body}
<script>onkeydown=e=>{{let b=document.getElementById({{o:'o',h:'m'}}[e.key.toLowerCase()]);if(b)b.click()}}</script>"""


class Test:
    def __init__(self, cards, out):
        self.cards, self.out, self.answers = cards, out, []
        self.names = [secrets.token_hex(8) for _ in cards]

    def page(self):
        n = len(self.answers)
        if n >= len(self.cards):
            v = verdict(self.answers)
            return (f"<h1>{v['right']} de {v['total']} ({v['percent']} %)</h1><p>" + html.escape(
                "Se distinguen." if v["told_apart"] else "No se distinguen mejor que al azar.")
                + "</p><p>Ya puedes cerrar esta página.</p>")
        return (f"<p>{n + 1} / {len(self.cards)}: ¿es del juego original o está hecha ahora?</p>"
                f"<img src='/i/{self.names[n]}.png'>"
                f"<form method=post action=/a><input type=hidden name=n value={n}>"
                "<button id=o name=v value=o>Original (O)</button>"
                "<button id=m name=v value=m>Hecha (H)</button></form>")

    def answer(self, n, said_original):
        if n != len(self.answers) or n >= len(self.cards):
            return                                          # a page sent twice counts once
        original = self.cards[n][1]
        self.answers.append({"original": original, "right": said_original == original})
        with open(self.out, "w", encoding="utf-8") as fh:
            json.dump({"verdict": verdict(self.answers), "answers": self.answers}, fh, indent=1)


def handler(test):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, data, kind="text/html; charset=utf-8", **headers):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlparse(self.path).path
            name = path[3:-4] if path.startswith("/i/") else ""
            if name in test.names:
                picture = test.cards[test.names.index(name)][0]
                return self.send(200, encode_png(np.ascontiguousarray(picture)), "image/png")
            if path != "/":
                return self.send(404, b"")
            self.send(200, PAGE.format(body=test.page()).encode("utf-8"))

        def do_POST(self):
            q = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("ascii", "replace"))
            if q.get("n", [""])[0].isdigit() and q.get("v", [""])[0] in ("o", "m"):
                test.answer(int(q["n"][0]), q["v"][0] == "o")
            self.send(303, b"", Location="/")
    return H


def main(argv):
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    game = next((a for a in argv if os.path.isdir(os.path.join(a, "art"))), None)
    if not game or not opt("--made") or not opt("--out"):
        print(__doc__)
        return 2
    only, sharp = opt("--only", "buildings"), float(opt("--crisp", "1"))
    icons = only == "icons"
    bench = "lora_benchmark_icons.json" if icons else "lora_benchmark.json"
    with open(os.path.join(HERE, bench), encoding="utf-8") as fh:
        names = [r["path"] for r in json.load(fh)["reserved"]
                 if icons or only == ("units" if r["path"].startswith("units") else "buildings")]
    try:
        records = {r["path"]: r for r in (stock.icons(game, only=set(names)) if icons else
                                          stock.paintings(game, stock.CATEGORIES + ("units",), only=set(names)))}
    except stock.NotTheOriginal as exc:
        print(f"REFUSED: {exc}")
        return 1
    if icons:
        originals = [as_icon(stock.pixels(records[n]), records[n]["w"]) for n in names]
    else:
        originals = [game_size(stock.pixels(records[n])) for n in names]
    made, seen = [], set()
    for f in sorted(os.listdir(opt("--made"))):
        if f.startswith(opt("--pattern", "text_")) and f.endswith(".png"):
            i = int(f.split("_")[1])
            if icons and (i in seen or i >= len(names)):
                continue                                    # one of each icon, as there is one original
            if not icons and (i >= 24) != (only == "units"):
                continue                                    # the benchmark's units come after its 24 buildings
            seen.add(i)
            with open(os.path.join(opt("--made"), f), "rb") as fh:
                rgb = airepaint.crisp(read_png(fh.read())[:, :, :3], sharp)
            made.append(as_icon(rgb, records[names[i]]["w"]) if icons else rgb)
    test = Test(deck(originals, made, int(opt("--count", "60")), int(opt("--seed", "1")), whole=icons), opt("--out"))
    if opt("--sheet"):
        print(f"{len(test.cards)} pictures in " + ", ".join(sheets(test.cards, opt("--sheet"))))
        return 0
    if opt("--originals") is not None:
        said = {int(x) for x in opt("--originals").replace(" ", ",").split(",") if x}
        if said - set(range(1, len(test.cards) + 1)):
            raise SystemExit(f"there are only {len(test.cards)} pictures: {sorted(said)}")
        for n in range(len(test.cards)):
            test.answer(n, n + 1 in said)
        print(json.dumps(verdict(test.answers)))
        return 0
    server = ThreadingHTTPServer(("127.0.0.1", int(opt("--port", "8190"))), handler(test))
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"{len(test.cards)} pictures at {url} (Ctrl+C ends it); answers in {opt('--out')}", flush=True)
    if "--no-open" not in argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
