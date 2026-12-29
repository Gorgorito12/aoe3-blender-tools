# The Cuban tents

The parts of `tools/make_cuban_tents.py`, which runs them in order: run that, not these. They were written round by round with the
people who asked for the tents, and each round builds on the one before (`tents10` changes `tents9`, which changes `tents8`), so
the numbers are rounds, not versions to choose from.

`s` is the stable, `b` the barracks, `a`, `b`, `c` the three houses. Lengths are in the units of the drawings; `gr2out.UPM` takes
them to the game's.

| Part | What it does |
|---|---|
| `lib`, `parts`, `draw7` | The game copy, a model split in its pieces, and a drawing of a model from the game's camera |
| `compose`, `compose2`, `compose3`, `compose4`, `compose6` | Posts, rails, crates, fires and other pieces, most of them of the game's own buildings |
| `paint7`, `paint8`, `paint9`, `paint10` | The canvas: folds, wear, lacings and ropes, each cloth with its own piece of the picture |
| `tents8`, `tents9`, `tents10` | The stable and the barracks: cloth, then guy ropes and pegs, then what stands inside and the open way in |
| `decal7`, `decal9`, `decal10` | Their grounds |
| `damage11`, `back10` | The burnt picture, the holes and the loose pieces; which cloths a camera sees from behind |
| `stages11`, `consteps` | The building stage and the fall; the building steps of the anim file |
| `gr2out`, `build11` | The model, clip and tag files; everything of the stable and the barracks written out |
| `paint_h`, `tents_h`, `decal_h`, `damage_h`, `stage_h`, `build_h`, `sel_h` | The same for the houses, and their selection square |
| `made.json` | The SHA-256 of each file of the published pack, for `--check` |

`damage_h` and `stage_h` take functions of `damage11`, `stages11` and `back10` out of their source by name: a function renamed
there must be renamed here.

After a change on purpose, `--check` names the files that differ. Look at them in the game, publish them and write `made.json` again.
