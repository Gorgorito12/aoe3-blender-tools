# The texture maker: a tileable texture from a photograph or a sentence

Making textures is what takes the time. This is the part of the toolkit that makes one: a small
square of material — stone, planks, corrugated iron, thatch — that **repeats without a join**,
from a picture you give it or from the material described in words. The result is an ordinary PNG
in a folder, usable in any program; the add-on can also lay it under its own painting in place of
one of the swatches it ships with.

It is the opposite job to the [AI repaint](ai-textures.md), which must keep every window of a
model's atlas where the geometry put it. A swatch has no geometry to respect, so it may be
redrawn freely — it only has to tile.

## How it is made

`aoe3_blender_tools/core/texmaker.py`, four steps:

1. **An image.** The picture you gave (cropped square), or that picture repainted by Stable
   Diffusion at the strength you choose, or — with no picture — a texture drawn from the prompt
   alone (`comfy.texture_workflow`: an empty latent, no ControlNet).
2. **Tile it** (`wrap_blend`). The image is rolled by half, so its borders become two rows (and
   two columns) that were *neighbours* in the original: it already repeats, with no step at all.
   The old border lands in the middle, and the band across it is blended with its own mirror, so
   the two sides meet exactly. What this leaves is a ghost **in the middle**, never at the border.
3. **Hide the ghost** (`heal`, only with ComfyUI). The texture is repainted, and only the cross
   through the middle is kept. The borders are not touched, so **whatever the AI draws, the
   texture still tiles**. The two ends of each arm of the cross are left as they were, one band's
   length from the border.
4. **De-light and shrink.** The broad light and shade are divided out — a photograph carries the
   light of the day it was taken — and the image is resampled to the swatch size with a wrapping
   resampler, so the join survives the shrink. De-lighting comes *after* the tiling: the broad
   light is measured by a resampler that wraps, and on an image whose two sides do not meet it
   reads that step as light and leaves it in.

## What it costs, measured

On this PC (an RTX 4090, SDXL base, ComfyUI local), at 256 px: **24 to 31 s** from a prompt alone,
**38 s** from a photograph with a prompt (one more pass), **about a second** with `--no-ai`. The
joins measured on those runs: 1.17 and 1.24 from a prompt, 1.13 from a photograph — against 3.97
and 19.32 before the tiling.

## The join, measured

`texmaker.seam(image)` is the step across the wrap over the image's own mean step between
neighbours:

- **about 1.0** — the join is as ordinary as any other pair of pixels. This is what the maker
  produces.
- **above 1.5** (`SEAM_OK`) — it reads as a line; the report says so and suggests another seed or
  a wider band.
- a photograph straight from a camera measures 10 to 40.

Read the number, then look at `<name>_x3.png`: the texture tiled 3 by 3. The metric cannot see a
**landmark that repeats** — one bright stone, one knot in the wood that the eye picks out in every
tile. If you see one, make it again with another seed, or take a flatter part of the photograph.

## In Blender

3D Viewport > Sidebar (N) > AoE3 > **Texture Maker**:

- **Reference**: a picture (JPEG, PNG, anything Blender reads), or empty to work from the words
  alone. With one, **x**, **y** and **part** take a square out of it — *the roof of this factory*
  is a small part somewhere in the picture, not the middle of it.

  **Take a patch of material, not a scene.** A crop that holds a whole building comes back as a
  texture that tiles a whole building: it repeats without a seam, and it is useless. Zoom in until
  the crop is nothing but the stuff — tiles, planks, rust, grass.
- **Material**: the words. With a reference they say what to make of it; without one they are all
  there is, and ComfyUI must be running.
- **Name** and **Licence**. The licence is required and is written beside the texture: a
  photograph carries the rights of whoever took it, and six months later nobody remembers.
- **Size** (128 / 256 / 512), **Metres a tile** (how much of a building one tile covers when the
  painter lays it), **Strength** (how far the AI takes a reference away from the photograph),
  **Seed**.
- **Take the light out** and **Hide the blend**: steps 4 and 3 above.
- **Style** and **Role** (`COLONIAL` + `roof`, `AFRICAN` + `wall`...): with both, the texture is
  laid under the painting in place of that style's own swatch as soon as it is made. **Use the
  Library** does the same for every texture in the library, and puts the add-on's own swatches
  back when pressed again. The style's colour and the grain it expects are kept, so the building
  keeps its colours.
- **Library**: where the textures are kept.

The maker runs in a thread, so Blender stays responsive, and the result is also left as a Blender
image under its own name.

## From the command line

```
venv\Scripts\python -I tools\make_texture.py --name factory_roof --licence "my own photograph" ^
    --image photos\factory.jpg --crop 0.3,0.8,0.25 --prompt "rusted corrugated iron roof" ^
    --size 256 --tile-m 2.0 --style COLONIAL --role roof
venv\Scripts\python -I tools\make_texture.py --name thatch --licence "generated locally" ^
    --prompt "dry golden grass thatch in overlapping courses"
venv\Scripts\python -I tools\make_texture.py --list
```

`--no-ai` never asks ComfyUI: a picture is then only tiled and de-lit, which needs no GPU and no
model. `--crop` is `cx,cy,part` (0..1 of the picture's width and height, and how much of its
shorter side to take).

## The library

```
~/Documents/aoe3-blender-tools/textures/<name>.png      the texture, tileable
                                        <name>.json     what it was made from
                                        <name>_x3.png   it tiled 3 by 3
```

Outside the repository, on purpose: the swatches that ship with the add-on
(`aoe3_blender_tools/materials/`) are CC0 photographs fetched by `tools/fetch_materials.py`, and
nothing generated or photographed belongs there. The sidecar keeps the name, size, metres a tile,
style and role, the mode (`photo`, `photo+ai`, `prompt`), the prompt, seed and strength, the file
the reference came from, the measured join, the licence and the date.

## What the painter takes from it, and what you take from it

Two different things, and it matters:

- **In your own model** the texture is what it looks like: a colour map, tileable, use it in
  Blender or anywhere else.
- **Under the add-on's painting** only its **grain** is used. `core/materials.py` turns a swatch
  into a brightness map around 1.0 (`normalise`), fitted to a contrast measured on the game's own
  textures, and multiplies the colour the style chose by it. So a texture installed as
  `COLONIAL roof` does not make the roof look like that material - it gives the drawn tiles its
  grain, and the colours and every drawn window, course and tile row stay exactly where they
  were. Seen on the colonial house, 2026-11-10: the drawing is untouched, the roof is mottled
  differently.

That is on purpose - the whole point of the atlas is that the drawing lines up with the geometry
([texture-plan.md](texture-plan.md), "The rule") - but it means a swatch is chosen for its
**grain**, not for its picture.

## Against the mod's own textures

Every texture is measured the way the survey measured the mod's (`texmaker.measures`: grain,
saturation and luminance at half size) and compared with the mod's own textures of its **Of**
(wood, stone, roof...) and **For** (buildings, units, nuggets, objects) — or, when the mod has
fewer than eight of that material, of that category, then the original game's. The report and the
sidecar say how far it is, in widths of the middle half of those textures: 0 is their median, 0.5
a quartile, beyond 1 well outside what the mod does.

**Fit to the mod** (on by default; `--no-fit`) then brings the grain and the saturation to their
median: the fine detail is scaled, never the broad shapes or the mean colour, and every step is
per pixel or a blur that wraps, so the texture still tiles. It matters most for a generated
texture: Stable Diffusion's thatch measured 0.69 of saturation where the mod's building textures
sit at 0.37 — 1.4 widths out — and 0.41 after the fit.

## A LoRA of the mod's own hand

The words of a prompt can only say so much. `tools/lora_dataset.py` cuts 512 px pieces out of the
textures the mod itself made and its models wear — never the original game's — and
`tools/train_lora.py` trains a LoRA on them with ComfyUI's own training nodes (0.43 and later; no
custom pack). The LoRA lands in ComfyUI's `models/loras`; **LoRA** in the AI panel, or `--lora
<file>`, draws with it (its trigger word is added to the prompt).

It is the mod's art in another form: the dataset and the LoRA stay on the PC that made them,
outside every repository, and are the team's to share or not. Whether it helps is measured, not
assumed — the same prompts and seeds with and without it, by the distance above
([art-findings.md](art-findings.md)).

Status, 2026-11-10: the dataset is built (900 pieces from 512 of the mod's own textures) and the
whole chain ran on a 20-step trial (a LoRA trained, saved and moved into place in 45 s; 1.5 s a
step at 512 px, two pictures a step, on an RTX 4090). The full training of 1,200 steps and the
comparison are **still to do**: nothing here says yet that the LoRA helps.

Memory is what stops it. The first full run was stopped at step 674: ComfyUI held 15.4 GB and the
PC had 1.5 GB left. A second trial, at batch 1 with two accumulation steps, never reached its
first step: the free memory fell to nothing **while ComfyUI loaded the model and the dataset**,
before any training, and the watchdog stopped it. The batch does not help there: the peak is the
loading. `tools/train_lora.py` therefore trains in resumable chunks (`--chunks`, `--resume`) and
watches the free memory (`--min-free`, 2.5 GB by default), so a run that is stopped loses one
chunk and never freezes the PC. Run it with about 20 GB free (the game, the browser and other
large programs closed).

## A LoRA of the original game's hand

`tools/lora_dataset.py --origin stock` does the same with the **original game's** textures, so that
new ones look as if its studio had painted them (the owner's decision, 2026-12-19). The dataset is
the publisher's art: it is made from the installed game on your own PC and never goes into a
repository or a release; nor do the contact sheets, the benchmark's pictures or the LoRA. What the
LoRA paints is new art and may be used like any other generated texture.

| Step | Tool | What it does |
|---|---|---|
| Look | `stock_textures.py <bin> --sheets <dir>` | Reads only `Art1.bar` to `Art5.bar`, and only if their bytes are the installed ones: a mod in the same folder is never opened. Leaves out relief maps, skies, samples and near copies |
| Dataset | `lora_dataset.py --origin stock <bin> --out <dir>` | 256 px and up (nearly every building is 256), enlarged to 512 with "low resolution" in the caption. Materials from `lora_stock.json`, written by a person |
| Train | `train_lora.py <dir> --trainer <ai-toolkit> --model <sdxl> --out <dir>` | [ai-toolkit](https://github.com/ostris/ai-toolkit) (MIT) instead of ComfyUI's nodes, which ran out of memory. Every version is kept |
| Measure | `lora_eval.py <bin> --out <dir> --dataset <dir> --loras <a,b>` | 24 textures of buildings and 12 of units kept out of the training with everything like them (`lora_benchmark.json`): the same words and seeds with each LoRA and with none |
| Judge | `blind_test.py <bin> --made <dir> --out <json>` | One picture at a time, original or made. Under 60 % of 60 answers is no better than guessing. `--only units` or `--only icons` (48 whole icons, each first at its own size) |
| Icons | `icon_maker.py <bin> --out <dir> --subjects "spy; canoe" --pick` | Several tries of each, the game's real frame pasted on, a page to pick the best. Picked by eye, the best of four passed for the game's own |

**Icons and portraits** are a LoRA of their own (trigger `aoe3ui`), since a framed picture and a flat
surface teach opposite things: `lora_dataset.py --origin stock --categories icons --trigger aoe3ui
--max 2000 --folder-max 400`, then `lora_eval.py --icons` (24 of them kept apart in
`lora_benchmark_icons.json`). The caption takes the subject from the file's name and the colour of
the frame from its pixels. The game's placeholders (words instead of a drawing) are in `leave_out`.
The originals are 64 and 128 px, so paint at 512 and reduce to that: it is no source for large art.

**What it gave** (2026-12-20; SDXL base 1.0, rank 16, 1e-4, 512 px, batch 1, strength 0.8, drawn at
512, reduced to the game's size and sharpened with `--crisp 1`). Score is the distance to the
originals kept apart, 0 being the same:

| Trained on | Best version | From words | SDXL alone | Repaint | SDXL alone |
|---|---|---|---|---|---|
| 911 pieces, 182 of them units: buildings | 1,500 steps of 3,000 | 0.300 | 0.398 | 0.433 | 0.213 |
| The same: units | 1,500 steps | 0.466 | 0.495 | 0.283 | 0.315 |

- **Read the pictures, not only the score.** SDXL alone wins the repaint of buildings because its
  black cartoon outlines count as detail; side by side it is the one that looks wrong. At 1024 px
  it does better than here: 512 is the size the LoRA was trained at.
- The last version is not the best: after 1,500 steps the paint gets flatter.
- Adding the units did not spoil the buildings (0.328 before, with a set of 730 pieces).
- **The captions say what the surface is like** (round 3, the same 911 pieces): `rough weathered
  surface` or `smooth surface`, `vivid colours` or `muted colours`, measured on the piece at the
  game's size (`lora_dataset.state`), in place of "flat even lighting" on every one. The units got
  closer (repaint 0.244 against 0.298, words 0.350 against 0.419) and the buildings did not
  (words 0.348 against 0.298): use round 2 for buildings, round 3 for units. Shown 60 pieces of units,
  half original and half repainted by round 3, the owner could not say which were which and gave
  no answer: no percentage, but no tell either. Asking a round-2
  LoRA for "weathered" in words alone did not help: it had never seen the word.
- **In the game the repaint of a building barely shows** at the camera's distance (the add-on's
  Timber Inn at strength 0.45, beside a stock house): its base paint, not the LoRA, decides how it
  looks there. A LoRA tells most where it paints from words or on units and icons.
- **What it does badly:** cleaner than the originals, with fewer and larger zones, and 11 % more
  saturated. From words it draws a unit as a whole figure, not as the pieces a model needs: for
  units, repaint. It loses faces: keep the original's and mask it out.
- No picture is a copy: the nearest training piece is 0.33 alike on average and 0.64 at most (0.9
  would be one).
- **A person still tells them apart:** 41 of 60 right (68 %) in the blind test, against 60 % for
  "no better than guessing". The ones caught were mostly clean, smooth and bright.

**Icons** (1,606 pieces, 3,000 steps; the last version is the best here):

| | LoRA | SDXL alone |
|---|---|---|
| From words | 0.398 | 0.566 |
| Repaint | 0.228 | 0.293 |
| Dark ground painted where the original has one | 22 of 45 | 0 of 45 |

Icons are measured at 128 px inside the frame, in 16 px squares, dark ground and all (`measure(icon=True)`).
The first measure, in 32 px squares without the dark ground, left most icons with nothing to measure
and called that a match: it gave 0.255 and 0.285 above, and favoured a LoRA that paints dark grounds.

The captions say what is behind the drawing (`black background`, `dark background`, from the
corners inside the frame): without it the LoRA painted the dark ground 7 times in 45, and asking
for it in words alone did not help, since it had never seen them. From words it draws what the
words say, which is not always the original's subject ("campfire" gave a ring of fire): for a
given composition, repaint a sketch or a render. The frame is painted too and varies a little.

Blind test of the icons (48 the owner had not seen: 24 of the game picked at random, 24 drawn from
the captions of others, none of the same subject as an original): the six the owner took for made
were all made, for a drawn arm holding a staff the wrong way, a subject that could not be read or a
poorer design; the other 18 made ones passed for originals. 30 of 48 right (62.5 %), which guessing
gives 6 times in 100: at the line. What tells them is the drawing (hands, what the thing is), not
the paint. Show the sheets to someone who has never seen the pictures: an earlier set, made of the
icons shown in the comparisons, was known by heart.

Second round, on pictures the owner had not seen either:

- **Icons, the best of four tries** (the one whose subject reads and whose hands and faces are right,
  picked by eye): 28 of 48 right (58.3 %, 16 in 100 by guessing), so no longer told apart; two of the
  eight taken for made were the game's own.
- **Buildings, half of the made ones with `--wear 0.15`** (`airepaint.weathered`: a fine grain and 15 %
  of the colour taken away, fitted on half the benchmark and checked on the other half, score 0.325 to
  0.267): 36 of 60 right (60 %, at the line). No original was taken for made; 1 of 15 with wear was
  caught (the grain shows as specks on white) against 5 of 15 without. Few pictures, so a sign, not a
  proof. Soft stains at 8 to 32 px were tried too and dropped: they look like the shade of trees.

Third round of icons, with `icon_maker.py`: the best of six tries and the game's real frame pasted on,
against 24 more unseen originals. The owner marked only three as made (all three were, for a subject
that did not read or a poorer drawing); the other 21 passed for the game's own. 27 of 48 right
(56.2 %, 24 in 100 by guessing). The three rounds: 62.5 %, 58.3 %, 56.2 %.

Captions from what a person saw (`lora_dataset.py --descriptions`, 1,630 icons described in plain
words, the same 1,606 pieces in the same order): drawn from those plain words, the 24 benchmark icons
came out nearly the same with the LoRA trained on file names and with the one trained on the words
(score 0.402 and 0.381 at 2,500 steps; a cavalry helmet, a covered wagon and an anchor in ice read
better). What made the subjects read was the prompt, not the training: SDXL knows "a red torii gate
on green grass" and not "hackapell". So in `icon_maker.py --subjects`, say what the icon shows.

**Irregular under the paint, never over it.** A roof or a wall drawn as an even grid stays an even grid after the
LoRA: at a strength of 0.5 to 0.6 it paints the surface and keeps the layout. The original game's tiles lean, slip
and change colour one by one, with channels that are nearly black. So draw that in the sheet first
(`make_hc_monuments.py`, `pantiles`, `Carving`), then paint, then measure mean colour and contrast beside a texture
of the original game of the same material.

## Sizes

A swatch is a **material at a distance**, not a close-up. The game shows about 21 pixels per unit
at 1080p, 29 at 1440p and 43 at 4K, and the painter tiles a 256 px swatch over 1.5 to 3 metres of
wall: fine detail under about 5 cm is gone whatever the size. 256 is what the add-on's own
swatches are and what the zip budget expects; 512 is for a material seen close, and 128 for a
plain one.

## What it does not do

- It does not repaint a model's texture — that is [AI repaint](ai-textures.md), and it keeps the
  atlas aligned.
- It makes a **colour** map only. The bump map is still made from the finished building texture
  at export, so the grain of a swatch reaches the relief through the painting.
- It has no idea whether a prompt infringes anyone's rights. SDXL's own licence has use
  restrictions and its model card says "research purposes only"
  ([ai-textures.md](ai-textures.md)): review before publishing anything made with it, and write
  what you know into the licence field.
