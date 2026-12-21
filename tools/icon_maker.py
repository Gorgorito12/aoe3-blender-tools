# SPDX-License-Identifier: GPL-3.0-or-later
"""Icons and portraits in the original game's hand: several tries of each subject drawn with a LoRA
of the game's icons (tools/lora_dataset.py --icons, tools/train_lora.py), each brought to the game's
size, sharpened and given a real frame of the game, then a page to pick the best of each.

    venv\\Scripts\\python -I tools\\icon_maker.py <the game's bin folder> --out <folder>
        --subjects "a spy in a long coat; a canoe" [--kind icon|portrait|tech] [--frame gold] [--ground dark]
        [--colours "brown and orange"] [--tries 4] [--lora aoe3ui_v2.safetensors]
        [--lora-strength 0.8] [--seed 1] [--crisp 1] [--url http://127.0.0.1:8189]
        [--pick] [--port 8191] [--no-open]

--kind: portrait (128 px, olive frame), tech (an upgrade, 64 px) or icon (64 px, the default).
--frame: gold, silver, blue or green at 64 px, olive at 128; none keeps the frame as drawn. The
frame pasted is that of a real icon of the installed game, the one closest to what most icons of
that colour and size share; nothing of the game is stored here. --ground: dark, black or none.

Writes <out>/<subject>_<try>.png. --pick then opens a page (127.0.0.1 only) with the tries of each
subject side by side: a click copies the chosen one to <out>/chosen/<subject>.png. --pick without
--subjects picks among what <out> already holds (the game folder is then not needed).

Say what each icon shows in plain words ("a horseman in a fur hat with a sabre"), not a unit's name:
SDXL draws what it knows, and that, more than retraining, is what made the subjects read.

Why tries and a pick: in a blind test, icons drawn once were told from the game's by their drawing
(an eye, a hand, a subject that does not read) at 62.5 %; the best of four, picked by eye, were not
(58.3 %). A second pass at 1024 px changed nothing that shows at 64 or 128 px.
"""
import html
import os
import re
import shutil
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import lora_dataset  # noqa: E402
import stock_textures as stock  # noqa: E402
from core import airepaint, comfy  # noqa: E402
from core.pngio import encode_png, read_png  # noqa: E402

TRIGGER = "aoe3ui"
SIZES = {"portrait": 128, "tech": 64, "icon": 64}
FRAMES = {64: ("gold", "silver", "blue", "green"), 128: ("olive",)}
NEGATIVE = airepaint.NEGATIVE


def caption(subject, kind="icon", frame="gold", ground="dark", colours=""):
    """The words the LoRA was trained with (lora_dataset.icon_caption), for a subject of one's own."""
    name = {"portrait": "portrait icon", "tech": "upgrade icon"}.get(kind, "icon")
    words = [TRIGGER, f"painted game {name} of {subject}"]
    if frame and frame != "none":
        words.append(f"{frame} frame")
    if ground and ground != "none":
        words.append(f"{ground} background")
    if colours:
        words.append(f"{colours} colours")
    return ", ".join(words)


def slug(subject):
    """A file name for a subject: at most 60 characters, so that a long description stays within
    Windows' 260 for the whole path."""
    return re.sub(r"\W+", "_", subject.lower())[:60].strip("_") or "icon"


def ring(side):
    """The width of the game's frames: 5 px at 64, 10 at 128."""
    return max(1, round(side * 5 / 64))


def typical(pictures):
    """Of pictures of one size and frame, the one whose frame is closest to their median: a real
    frame, sharp, and the one most of them share."""
    side = pictures[0].shape[0]
    mask = np.ones((side, side), bool)
    w = ring(side)
    mask[w:-w, w:-w] = False
    stack = np.stack([p[:, :, :3].astype(np.float32) for p in pictures])
    median = np.median(stack, 0)
    return pictures[int(np.argmin([np.abs(s - median)[mask].mean() for s in stack]))][:, :, :3]


def frames(game, wanted):
    """{(side, colour): the game's icon whose frame is typical}, for the (side, colour) asked."""
    groups = {}
    for record in stock.icons(game):
        rgba = stock.pixels(record)
        key = (record["w"], lora_dataset.frame(rgba))
        if key in wanted:
            groups.setdefault(key, []).append(rgba)
    return {key: typical(pics) for key, pics in groups.items()}


def framed(rgb, frame_from):
    """`rgb` with the frame of `frame_from` (the same size) pasted on its border, and half of it on
    the next pixel in, so that the seam does not show."""
    side = rgb.shape[0]
    w = ring(side)
    keep = np.zeros((side, side), np.float32)
    keep[w:-w, w:-w] = 0.5
    keep[w + 1:-w - 1, w + 1:-w - 1] = 1.0
    out = rgb[:, :, :3] * keep[:, :, None] + frame_from[:, :, :3] * (1 - keep[:, :, None])
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def draw(client, subject, out, *, kind="icon", frame="gold", ground="dark", colours="", tries=4,
         seed=1, lora="aoe3ui_v2.safetensors", lora_strength=0.8, crisp=1.0, frame_from=None):
    """The tries of one subject, written as <out>/<subject>_<try>.png. Returns their paths."""
    side, words, made = SIZES[kind], caption(subject, kind, frame, ground, colours), []
    for t in range(tries):
        png = client.run(comfy.texture_workflow(prompt=words, negative=NEGATIVE, seed=seed + 101 * t,
                                                width=512, height=512, lora=lora or None,
                                                lora_strength=lora_strength))
        rgb = read_png(png)[:, :, :3]
        rgb = np.clip(airepaint.resize(rgb, side, side) + 0.5, 0, 255).astype(np.uint8)
        rgb = airepaint.crisp(rgb, crisp)
        if frame_from is not None:
            rgb = framed(rgb, frame_from)
        made.append(os.path.join(out, f"{slug(subject)}_{t + 1}.png"))
        with open(made[-1], "wb") as fh:
            fh.write(encode_png(rgb))
    return made


def tries_in(out):
    """{subject: [file names of its tries]} in a folder this tool wrote."""
    found = {}
    for f in sorted(os.listdir(out)):
        m = re.fullmatch(r"(.+)_(\d+)\.png", f)
        if m:
            found.setdefault(m.group(1), []).append(f)
    return found


PAGE = """<!doctype html><meta charset=utf-8><title>Icons</title><style>body{{background:#222;color:#eee;
font:16px sans-serif}}form{{display:inline}}button{{background:none;border:3px solid #444;margin:4px;padding:0}}
button.on{{border-color:#fc3}}img{{width:192px;height:192px;image-rendering:pixelated;display:block}}
</style><p>Click the best try of each. Chosen ones go to {chosen}.</p>{rows}"""


def _bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


def page(out):
    chosen = os.path.join(out, "chosen")
    rows = []
    for subject, files in tries_in(out).items():
        picked = os.path.join(chosen, subject + ".png")
        mine = None
        if os.path.exists(picked):
            data = _bytes(picked)
            mine = next((f for f in files if _bytes(os.path.join(out, f)) == data), None)
        cells = "".join(f"<form method=post action=/c><input type=hidden name=f value='{html.escape(f)}'>"
                        f"<button class={'on' if f == mine else 'off'}><img src='/i/{quote(f)}'></button></form>"
                        for f in files)
        rows.append(f"<h3>{html.escape(subject)}</h3>{cells}")
    return PAGE.format(chosen=html.escape(chosen), rows="".join(rows)).encode("utf-8")


def choose(out, name):
    """Copies a try to <out>/chosen/<subject>.png. False when the name is not one of the tries."""
    for subject, files in tries_in(out).items():
        if name in files:
            os.makedirs(os.path.join(out, "chosen"), exist_ok=True)
            shutil.copyfile(os.path.join(out, name), os.path.join(out, "chosen", subject + ".png"))
            return True
    return False


def handler(out):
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
            if path == "/":
                return self.send(200, page(out))
            name = unquote(path[3:]) if path.startswith("/i/") else ""
            if any(name in files for files in tries_in(out).values()):
                return self.send(200, _bytes(os.path.join(out, name)), "image/png")
            self.send(404, b"")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            q = parse_qs(body.decode("utf-8", "replace"))
            choose(out, q.get("f", [""])[0])
            self.send(303, b"", Location="/")
    return H


def main(argv):
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    out, subjects = opt("--out"), [s.strip() for s in (opt("--subjects") or "").split(";") if s.strip()]
    game = next((a for a in argv if os.path.isdir(os.path.join(a, "art"))), None)
    if not out or not (subjects and game) and "--pick" not in argv:
        print(__doc__)
        return 2
    os.makedirs(out, exist_ok=True)
    if subjects:
        kind = opt("--kind", "icon")
        if kind not in SIZES:
            raise SystemExit(f"--kind is one of {', '.join(SIZES)}")
        side = SIZES[kind]
        frame = opt("--frame", "olive" if side == 128 else "gold")
        if frame != "none" and frame not in FRAMES[side]:
            raise SystemExit(f"at {side} px the frames are {', '.join(FRAMES[side])} or none")
        frame_from = None
        if frame != "none":
            try:
                frame_from = frames(game, {(side, frame)}).get((side, frame))
            except stock.NotTheOriginal as exc:
                print(f"REFUSED: {exc}")
                return 1
        client = comfy.Client(opt("--url", "http://127.0.0.1:8189"), timeout=600)
        for i, subject in enumerate(subjects):
            made = draw(client, subject, out, kind=kind, frame=frame, ground=opt("--ground", "dark"),
                        colours=opt("--colours", ""), tries=int(opt("--tries", "4")),
                        seed=int(opt("--seed", "1")) + 1000 * i, lora=opt("--lora", "aoe3ui_v2.safetensors"),
                        lora_strength=float(opt("--lora-strength", "0.8")), crisp=float(opt("--crisp", "1")),
                        frame_from=frame_from)
            print(f"{subject}: {len(made)} tries", flush=True)
    if "--pick" in argv:
        server = ThreadingHTTPServer(("127.0.0.1", int(opt("--port", "8191"))), handler(out))
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"pick at {url} (Ctrl+C ends it)", flush=True)
        if "--no-open" not in argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
