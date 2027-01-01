# Fasilides' Castle

The parts of `tools/make_gondar_castle.py`: run that, not these. So far there are the model and its texture; the ground, the building
stages, the broken pieces and the simpler model for far away come later.

| Part | What it does |
|---|---|
| `model` | The geometry as plain data, no Blender, written in metres of the real castle; `S` is how many of the game's units a metre takes. `LIMIT` is the most triangles it may have, `HALF` the half sides of its 14 x 11 m |
| `check` | With `--game`, that what stands round it is on the ground and in no wall. Always: holes (the back of a face where a camera should see a front), two faces in one place, loose parts, the limits, the flag's way, faces no camera sees |
| `props` | What stands round it: a cannon of the Agra Fort in each round tower, and the crates, jar, basket and spears of the Indian barracks. `PIECES` says which loose pieces of those buildings they are and `PLACES` where they stand; they are read from the game copy (its models are packed: `granny_recompress.exe` beside the tools, see `recompress_models.py`) and keep the game's own two textures |
| `draw` | Pictures with Cycles, in clay or with the texture, on the processor and at low priority; faces are culled as in the game |
| `atlas` | Where each face lies on the texture: `REGIONS` of one 512 x 512 sheet, with a few more points to a unit than the game's forts; the roles in `CUT` lie on a second one of 128 x 128, the open rails, in its `ROWS` |
| `paint` | The texture: `base` lays it out at twice its size from pieces of the game's own forts (`SOURCES`); `repaint` has a LoRA paint over the whole sheet at once, through ComfyUI; `merge` gives the broad colours back; `finish` makes the game's size; `rails` draws the small sheet |
| `made.json` | The SHA-256 of the files, for `--check` |

What to know before changing it:

- The sizes come from the elevations and plans published by the [Zamani Project](https://www.zamaniproject.org/site-ethiopia-gondar-fasil-ghebbi.html)
  and from photographs, measured by hand. Their 3D model is not copied, and no photograph is in the texture.
- It is the castle alone, as it is since its restoration: no ruins, long wall, annexe or stables round it.
- The tall tower's wooden stair, the gallery behind it, the stair on the roof and the vaulted room, which is one with the back wall, follow
  photographs of those parts one by one. The real castle stands on a slope, its back some 7 m higher; here the ground is flat.
- The ground floor is higher than the real one (`FLOOR`, 9.1 m for 7.3) and the upper one lower, in the same total height, so that a
  soldier goes through the doors below. Move `FLOOR` and the balconies, the stone stair and the courses follow; the doors and windows
  are in `OPENINGS`, and what a region of the texture must hold is in `atlas.SIZES`.
- `LIMIT` is for the castle and what stands round it together.
- No line may show where two pictures meet. A door or window put before a wall has a region of its own, and `paint.join` lays that wall's
  stone round it, point by point (`atlas.under` says which wall and where); the towers' picture goes on into itself; all the blocks of
  the stone stair lie in one picture. `join` works after the LoRA, which paints each region as if it were alone.
- The rails have a sheet of their own because the castle's has no holes: one that is tested for them point by point would fray its edges.
- The side with the long balcony looks to -Y and the stone stair to -X: those two are what the game's first view shows. The far side
  uses the stair's picture turned over; the back has its own, with the two drains painted in it: a dark channel between two stone jambs.
- The back of the real castle has no long balcony, and its three doors open on stairs of a part that is not here. The model gives it
  the front's, so that they open on something.
- The walls are small stones in lime nearly as wide as they are (`rubble`). Damp and moss go where water does: the foot of the walls, under
  the courses, beside the drains, the shaded side of the domes. Keep the moss to a few places.
- The owner's colour is on the flag alone.
- Faces that no camera of the game's shows are left out where they are made (`within` in `round_tower`, the top of `pierced`, the gate over the
  stair; `props.HIDDEN`), and a wall is one piece whatever is painted on it. The stone rim of
  the domes is painted, their upper rings have half the sides, and the copings are two slopes: none of it changes the outline at the game's distance. Two that `check` still names, 4 triangles, are seen for an instant while it turns.
- Nothing is drawn on top of the LoRA's paint: what looks wrong is changed in the layout, under it. `KEEP` says how much of the layout
  stays where the sheet is too small for a LoRA (battlements, doors, steps).
- `sheet.png`, what the LoRA gave back, is what to keep (outside this repository, as every picture made from the game's): with `--sheet`
  the same texture comes out again byte for byte.
- After a change on purpose, run `--check`, look at `--draw`, and write `made.json` again.
