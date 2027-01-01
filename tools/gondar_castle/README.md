# Fasilides' Castle

The parts of `tools/make_gondar_castle.py`: run that, not these. So far there are the model and its texture; the ground, the building
stages, the broken pieces and the simpler model for far away come later.

| Part | What it does |
|---|---|
| `model` | The geometry as plain data, no Blender, written in metres of the real castle; `S` is how many of the game's units a metre takes. `LIMIT` is the most triangles it may have, `HALF` the half sides of its 18 x 14 m |
| `check` | Holes (the back of a face where a camera should see a front), two faces in one place, loose parts, the limits, the flag's way, faces no camera sees |
| `draw` | Pictures with Cycles, in clay or with the texture, on the processor and at low priority; faces are culled as in the game |
| `atlas` | Where each face lies on the texture: `REGIONS` of one 512 x 512 sheet, with as many points to a unit as the game's forts |
| `paint` | The texture: `base` lays it out at twice its size from pieces of the game's own forts (`SOURCES`); `repaint` has a LoRA paint over the whole sheet at once, through ComfyUI; `merge` gives the broad colours back; `finish` makes the game's size and the alpha |
| `made.json` | The SHA-256 of the files, for `--check` |

What to know before changing it:

- The sizes come from the elevations and plans published by the [Zamani Project](https://www.zamaniproject.org/site-ethiopia-gondar-fasil-ghebbi.html)
  and from photographs, measured by hand. Their 3D model is not copied, and no photograph is in the texture.
- It is the castle alone, as it is since its restoration: no ruins, long wall, annexe or stables round it.
- The side with the long balcony looks to -Y and the stone stair to -X: those two are what the game's first view shows. The other two sides
  use the same pictures.
- The owner's colour is on the flag and on the balconies' cloths. The stone never takes it.
- Nothing is drawn on top of the LoRA's paint: what looks wrong is changed in the layout, under it. `KEEP` says how much of the layout
  stays where the sheet is too small for a LoRA (rails, battlements, doors).
- `sheet.png`, what the LoRA gave back, is what to keep (outside this repository, as every picture made from the game's): with `--sheet`
  the same texture comes out again byte for byte.
- After a change on purpose, run `--check`, look at `--draw`, and write `made.json` again.
