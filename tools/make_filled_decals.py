# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes the filled version of the game's selection pictures (the circle, oval, star... under a selected unit).

    python -I tools/make_filled_decals.py <art folder> <list> --out <folder> [--level 0.7] [--sheet <out.png>]
    python -I tools/make_filled_decals.py <art folder> <list> --out <folder> --check    exit code 1 if a file differs

<art folder> is the `art` folder of the game or of a mod: a picture is read from its loose .ddt or, without one, from
the folder's .bar archives. <list> is a text file with one picture per line, as an anim file names it in
<SelectedTexture> (a path under art, with \\ and no extension), and after it, when the picture is not to be filled
whole:

    centre    only the hole in the middle of the drawing is filled (a star inside a ring: the star)

`#` starts a comment; names may have spaces, so the word is separated by a tab. Each picture gives <name>_filled.ddt
under --out, with the size, format, alpha mode, usage and mip levels of the original, and the same line: only the holes
of the drawing get --level of opacity, in white, which the game multiplies by the player's colour. A drawing whose
outline is open (its middle is reached from outside) is closed first, as if its line were a few pixels thicker.

--sheet writes a picture of every design, empty and filled, on grass and on snow (needs Pillow).
Needs numpy."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "aoe3_blender_tools")]
import numpy as np  # noqa: E402

import bar  # noqa: E402
from aoe3game import ddt  # noqa: E402

LINE = 96        # alpha from which a pixel belongs to the line
MAX_CLOSE = 5    # pixels a line is thickened by, at most, to close an open outline
SUFFIX = "_filled"


def spread(mask):
    out = mask.copy()
    out[1:] |= mask[:-1]
    out[:-1] |= mask[1:]
    out[:, 1:] |= mask[:, :-1]
    out[:, :-1] |= mask[:, 1:]
    return out


def thicker(mask, times):
    for _ in range(times):
        mask = spread(mask)
    return mask


def grown(seed, free):
    """The pixels of `free` reached from `seed`, by the four sides."""
    seed = seed & free
    while True:
        more = spread(seed) & free
        if (more == seed).all():
            return seed
        seed = more


def enclosed(line):
    """What a line encloses, itself included: all that is not reached from the picture's border."""
    border = np.zeros_like(line)
    border[0] = border[-1] = border[:, 0] = border[:, -1] = True
    return ~grown(border, ~line)


def interior(line):
    """What the drawing encloses. An outline open in the middle is closed by thickening it, one pixel at a time."""
    h, w = line.shape
    whole = enclosed(line)
    for r in range(MAX_CLOSE + 1):
        shape = ~thicker(~enclosed(thicker(line, r)), r) if r else whole
        if shape[h // 2, w // 2]:
            return shape | whole
    return whole


def middle_hole(line):
    """The hole of the drawing that has the picture's middle, or None."""
    h, w = line.shape
    seed = np.zeros_like(line)
    seed[h // 2, w // 2] = True
    hole = grown(seed, enclosed(line) & ~line)
    return hole if hole.any() else None


def filled(rgba, level, centre=False):
    """The picture with its holes at `level` of opacity (0..1), or only the one in the middle."""
    alpha = rgba[..., 3].astype(int)
    line = alpha >= LINE
    hole = middle_hole(line) if centre else None
    where = interior(line) if hole is None else thicker(hole, 1)
    want = np.where(where, np.maximum(alpha, round(level * 255)), alpha)
    keep = (alpha / np.maximum(want, 1))[..., None]  # the line's own share of a pixel that gets the fill
    out = rgba.copy()
    out[..., :3] = np.where((want > alpha)[..., None], np.rint(rgba[..., :3] * keep + 255 * (1 - keep)), rgba[..., :3])
    out[..., 3] = want
    return out


def read_list(path):
    rows = []
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].rstrip()
        if line.strip():
            name, _, word = line.partition("\t")
            if word.strip() not in ("", "centre"):
                raise SystemExit(f"make_filled_decals: {name}: unknown word {word.strip()!r}")
            rows.append((name.strip(), word.strip() == "centre"))
    return rows


class Art:
    """The .ddt files of an art folder, loose or in its archives."""

    def __init__(self, folder):
        self.folder = pathlib.Path(folder)
        self.packed = {}
        for archive in sorted(self.folder.glob("*.bar")):
            for name, offset, size in bar.read_entries(str(archive)):
                name = name.lower().replace("/", "\\")
                self.packed[name[4:] if name.startswith("art\\") else name] = (archive, offset, size)

    def read(self, name):
        loose = self.folder / (name.replace("\\", "/") + ".ddt")
        if loose.is_file():
            return loose.read_bytes()
        entry = self.packed.get(name.lower() + ".ddt")
        if entry is None:  # the game also finds a file that a mod left beside the art folder
            beside = self.folder.parent / (name.replace("\\", "/") + ".ddt")
            return beside.read_bytes() if beside.is_file() else None
        with open(entry[0], "rb") as f:
            f.seek(entry[1])
            return f.read(entry[2])


def make(raw, level, centre):
    """The .ddt bytes of the filled picture, and both pictures as RGBA."""
    head, rgba = ddt.read_header(raw), ddt.decode(raw, 0)
    out = filled(rgba, level, centre)
    if head.format == ddt.DXT5:
        data = ddt.write_dxt(out, ddt.DXT5, alpha=head.alpha, usage=head.usage, mips=head.mips > 1)
    else:
        data = ddt.write(out, head.format, alpha=head.alpha, usage=head.usage, mips=head.mips > 1)
    return data, rgba, ddt.decode(data, 0)


def sheet(rows, path):
    from PIL import Image, ImageDraw
    cell, columns = 132, 3
    colours = ((45, 45, 245), (210, 40, 40))
    grounds = ((96, 110, 60), (228, 232, 238))
    width = columns * (4 * cell + 12)
    height = -(-len(rows) // columns) * (cell + 18)
    image = Image.new("RGB", (width, height), (28, 24, 22))
    draw = ImageDraw.Draw(image)
    for i, (name, empty, full) in enumerate(rows):
        x0, y0 = i % columns * (4 * cell + 12), i // columns * (cell + 18)
        draw.text((x0 + 4, y0 + 3), name[-70:], fill=(235, 225, 200))
        for j in range(4):
            colour, ground = colours[j // 2], grounds[j // 2]
            picture = (empty if j % 2 == 0 else full).astype(float)
            picture[..., :3] *= np.array(colour) / 255
            picture = Image.fromarray(picture.astype(np.uint8))
            scale = (cell - 10) / max(picture.size)
            picture = picture.resize((max(1, int(picture.width * scale)), max(1, int(picture.height * scale))), Image.LANCZOS)
            x, y = x0 + j * cell, y0 + 18
            image.paste(ground, (x, y, x + cell - 2, y + cell - 2))
            image.paste(picture, (x + (cell - picture.width) // 2, y + (cell - picture.height) // 2), picture)
    image.save(path)


def main(argv):
    options = {"--out": None, "--level": "0.7", "--sheet": None}
    plain, check, i = [], False, 0
    while i < len(argv):
        if argv[i] in options:
            options[argv[i]] = argv[i + 1]
            i += 1
        elif argv[i] == "--check":
            check = True
        else:
            plain.append(argv[i])
        i += 1
    if len(plain) != 2 or options["--out"] is None:
        raise SystemExit(__doc__)
    art, out, level = Art(plain[0]), pathlib.Path(options["--out"]), float(options["--level"])
    if not 0 < level <= 1:
        raise SystemExit("make_filled_decals: --level goes from 0 to 1")
    rows, bad = [], 0
    for name, centre in read_list(plain[1]):
        raw = art.read(name)
        if raw is None:
            print(f"make_filled_decals: {name}: no such picture in {plain[0]}")
            bad += 1
            continue
        data, empty, full = make(raw, level, centre)
        path = out / (name.replace("\\", "/") + SUFFIX + ".ddt")
        if check:
            if not path.is_file() or path.read_bytes() != data:
                print(f"make_filled_decals: {path} differs")
                bad += 1
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        rows.append((name, empty, full))
    if options["--sheet"] and rows:
        sheet(rows, options["--sheet"])
    print(f"make_filled_decals: {len(rows)} pictures {'checked' if check else 'written'}, {bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
