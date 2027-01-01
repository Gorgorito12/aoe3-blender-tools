# Game formats

What `aoe3_blender_tools/aoe3game/` reads and writes, and how each fact was established. Facts
are marked **measured** (on the game's and a mod's files, or by the Granny runtime the game
loads), **in game** (seen in the game), or **to verify**.

## Models (.gr2)

Granny 2, file versions 6 and 7 (**measured**: both ship; the runtime is 2.5.0.10).

| Offset | Content |
|---|---|
| 0x00 | magic, 16 bytes `b867b0caf86db10f84728c7e5e19001e` |
| 0x10 | u32 end of the section array |
| 0x14 | u32 header format (0), 8 bytes reserved |
| 0x20 | file header: version, total size, CRC, section array offset (relative to 0x20), section count, root type (section, offset), root object (section, offset), type tag, 4 extra tags; version 7 adds 4 words (header 0x38 or 0x48 bytes) |
| then | 44-byte section records: compression (0 none, 1 Oodle0, 2 Oodle1), data offset, data size, expanded size, alignment, first 16-bit stop, first 8-bit stop, relocation offset and count, marshalling offset and count |

- The CRC is zlib's CRC-32 of every byte from 0x20 + header size to the end (**measured**).
- Pointers are 32-bit and exist only as relocations: (offset in the section, target section,
  target offset), 12 bytes each. A slot without one is null.
- The data tree describes its own types: 32-byte member records (kind, name, referenced type,
  array width, 3 extra words, 1 ignored word) ended by kind 0. Kinds: 1 inline, 2 reference,
  3 reference to array, 4 array of references, 5 variant reference, 7 reference to variant
  array, 8 string, 9 transform (68 bytes), 10 real32, 11 to 20 integers.
- Almost every model stores Oodle1-compressed sections. The reader refuses them; the survey
  reads them after an external tool that loads the game's own Granny runtime has rewritten them
  uncompressed (that runtime is never shipped or called by this repository).

**The reader is proven**: its tree dump is identical, line for line, to the dump the Granny
runtime makes of the same file, on 31 models (14 stock, 17 from a mod; versions 6 and 7).

**The writer** (`gr2_write.static_model`) produces a version 6 file with one uncompressed
section, laid out like the game's own single-section building models: header, relocations,
then 32-bit data, 16-bit arrays and 8-bit data (strings), whose starts are the first16 and
first8 fields. Checks passed (**measured**):

1. the Granny runtime reads it, its own CRC check says valid, and its tree dump equals ours;
2. every path of its tree exists in the game's and the mod's models;
3. the runtime's rebuild of it reports it identical;
4. **in game**: the scenario editor loads and draws it, and in a skirmish it stands in the world
   at the right size, lit like the stock objects, textured the right way up, with the
   civilization flag on its `bone_flag_civ` bone; the player colour, the construction stages and
   the rubble work too (see game-test.md).

What a static building model holds (as the stock files):

- `ArtToolInfo`: the stock buildings' basis, "ESPostExport": 0.615157485 units per metre,
  right (-1, 0, 0), up (0, 1, 0), back (0, 0, 1). A Blender point (x, y, z) in metres is stored
  as (-x, z, -y) x 0.615157485.
- One vertex array of 32 bytes: Position f3, Normal f3, TextureCoordinates0 f2 (886 of the
  measured building models; 1,398 add a Tangent, 44 bytes).
- Indices16 when the mesh has at most 65,535 vertices, else Indices (32-bit; 124 of 621
  measured building models use them).
- Triangles counter-clockwise around their normal in the stored coordinates (754 of 754 on a
  stock house); the writer orders each triangle that way.
- Texture coordinates: V counts from the top row of the texture (**measured**: on a stock house,
  102 roof corners land on the roof drawing as stored, 0 if V were flipped). Blender's V counts
  from the bottom, so the writer stores 1 - V.
- Skeleton "bone_main" with the mesh's bone and one bone per attach point (`bone_flag_civ` for
  the flag, `bone_chimney` for smoke), children of the root.
- Materials as the mod's shortest working ones: a diffuse map, a bump map (the stock flat normal
  texture), and the shader `bumpspec_mask_alphatest` with `lighting\specpower16`, or
  `bumpspec_mask_pixelxform` with `pixelxformColor = playerColor` for player colour.
- Texture names: the model stores a full path; the engine uses the part after `\art\`.

**Scale** (**measured**, confirmed in game 2026-11-04): the survey measured 657 building models. 507
in the stock basis and 70 in 3ds Max inches have a size that agrees with their obstruction once
their declared units are applied. The 27 that declare 1,000 units per metre would be about 0.5 m
wide by that rule, and they are not: in game they stand at full size, their stored coordinates
scaled as if they were inches (x 0.015625: 1,280 stored units are 20 game units). A survey must not
trust that declaration. The writer uses the stock basis, so no conversion is involved.

**Bone scale** (**measured**): a bone's world frame is its parent's world frame times its local
transform, local = translate(Position) x rotate(Orientation, a quaternion x y z w) x ScaleShear (a
3 x 3, used only when bit 4 of the transform's flags is set; bit 1 position, bit 2 orientation). The
stored InverseWorldTransform is the inverse of that frame in row-vector form (translation in the
last row): their product is the identity to 1e-6 on stock and mod buildings. **Units too**
(**measured** 2026-11-19, correcting an earlier note that said otherwise, which had not followed
the parents' rotations): with the rotations followed, a skinned unit's rest pose is its bind pose
to 1e-3 in 313 of 323 skinned models drawn at random from a Wars of Liberty copy (96.9 %; 125 of
129 in a second draw). `aoe3game/gr2_skin.py` composes the frames and says per skeleton whether it
holds (`matches`); a vertex has up to four bones (`BoneIndices`, `BoneWeights` as bytes adding up
to 255; the packed stream two), and the game's animations find their bones by name. Skinning a
unit at its rest pose (world x inverse bind, weighted) gives its stored vertices back (2e-7 on the
Musketeer).

- Stock buildings: the impact bones (`boneimpactNN`) and attach bones have world axes of length 1;
  some helper bones are 0.918, and across all stock models helper bones from 0.24 to 4 are common.
- Some mods export in centimetres: the root `bone_main` carries ScaleShear 100 (flags 7) and every
  other bone a unit local scale, so every bone's world axes are 100 long. Meshes bound to these
  bones draw right (their inverse takes the 100 out again).
- The game hangs an impact effect whose particle set names an `.xml` visual (the stock
  `cannon.impacteffect`'s `<wood>`) on the impact point's bone with the bone's whole world frame,
  scale included; a plain particle set name is placed at the hit point and does not read the bone.
  On a bone of axes 100 the visual is drawn 100 times too big (**in game**).
- `tools/fix_bone_scale.py` gives such bones a local ScaleShear of 1/100 (flag bit 4 set), so their
  world axes are 1 while their world position and direction stay, and scales their inverse to
  match; mesh-bound bones are never changed. The Granny runtime reads a file patched this way and
  its CRC check passes (**measured**). **In game** (2026-11-13): a mod building of this kind, its
  damage template set to `wood`, threw the visual across the whole view when hit by cannon; with its
  models fixed by the tool the splinters, smoke and fire stay on its walls, and it stands, burns and
  collapses as before. The construction and collapse models had no bone to change.
- Measured on a large mod: 341 of 18,501 Granny files have such bones (2,558 bones: 2,307 at 100,
  140 at 60, the rest between 0.026 and 41); 74 more have one the tool must leave (a scaled root
  over its debris meshes, or a bone scaled unevenly). In the stock archives only 4 of about 12,300
  models have one (wheel links at 0.1 on a mortar, a bone at 0.012 on the low-poly war dogs), none
  of them an impact or flag bone: run the tool on a mod's own folders.

### Packed vertices

More than half of the unit models (and some props) store a mesh's vertices in a packed stream of
the game's own instead of Granny's typed vertices: the vertex array's type has a single one-byte
member named `FD`, so Granny sees a byte array. **Measured** on 3,857 such arrays (every one in a
survey cache of a mod copy with the base game's archives): all follow this layout, the triangle
indices of their meshes stay below the vertex count, and their triangles are as compact as those
of plain meshes. `gr2_mesh.packed` reads it.

| Offset | Content |
|---|---|
| 0x00 | 16 words: magic `0xFDABCD01`; size of the stream after its first 12 bytes; a value that changes from file to file (a hash?); vertex count N; rigid group count G; group table size in bytes (8 G, or 8 G + 8 in 1,791 of the 3,857); rigid block count B; rigid bytes (112 B); skinned vertex count S; skinned bytes (32 S); rigid vertex count R = 4 B; a bone count; then zeros to 0x40 |
| 0x40 | the group table: per group u16 block count, u16 first vertex, u32 bone (an index into the mesh's bone bindings: **measured**, below). The groups cover the R rigid vertices in order |
| then | B blocks of four rigid vertices, 112 bytes each: x[4], y[4], z[4] (float32), four 4-byte words (normals, **to verify**), four 4-byte words (tangents, **to verify**), then u, v (float32) of each vertex |
| then | S skinned vertices, 32 bytes each: x, y, z (float32); 4 bytes, two weights then two bone indices (u8; the weights add up to 255: **measured**, below); a 4-byte normal and a 4-byte tangent (**to verify**); u, v (float32) |

- N = R + S: the rigid vertices come first, the skinned ones after, and the triangles index the
  whole range, the padding of a group's last block included (it is not used).
- The positions are in model space, like a plain `Position` (**measured**: a point on a seam
  between a rigid and a skinned part has the same coordinates in both sections, and the
  triangles join them without moving them to a bone). The UVs follow Granny's usual convention.
- The reader takes the positions, the UVs and the skin (the normals are left to Blender):
  `gr2_mesh.packed_skin` gives each vertex two bone indices and their weights. **Measured** on a
  rider of WoL (39 bones): each rigid group's bone index names, in the mesh's bone bindings, the bone
  whose height matches its vertices (pelvis at the hips, calves at the shins, the head on top), so
  the group table's bone **is** an index into the bindings; the skinned vertices' two weights add up
  to 255 and their indices name neighbouring bones (thigh and calf, upper arm and forearm).
- Plain meshes give the same from their `BoneIndices` and `BoneWeights` (the two heaviest).
- The packed normals and tangents are three bytes x, y, z biased by 64 out of 127 and a fourth byte 255
  (**measured** on the stock Gatling gun: they agree with the faces; `gr2_parts.packed_normals`).
- **The stream must start 16-byte aligned** (**seen in game**, 2026-11-23: a model written with it at a
  4-byte offset was not drawn; the stock files give it a section of its own aligned to 16).
  `gr2_write.serialize` aligns it and its section.
- **A stream whose contents were changed is not drawn** (**seen in game**, 2026-12-27: a wagon with 64
  triangles added to its packed mesh showed only its horse, also with a CRC-32 of the stream in the header's
  third word). That word probably checks the contents; how is not known. `gr2_parts.add_to_mesh` writes such
  a mesh in the plain skinned layout instead (Position, BoneWeights, BoneIndices, Normal, Tangent,
  TextureCoordinates0), which the game draws the same.
- A plain unit mesh without tangents drew far too bright under the bump shaders (seen in game):
  `gr2_parts.rigid_model` writes the source's tangents (VertexPNTT, as the stock Gatling's magazine).

### Attachments at rest

A hat, a poncho or a weapon is a model of its own that the anim file hangs on a bone of the unit
(`<attach a="hat" frombone="bone_hat" tobone="HEAD"/>`). `gr2_mesh.attach` places one as the game
shows it standing; what it does was checked against the game (2026-11-14, three hats and a
lance on four WoL units, seen in game in a test copy):

- each bone's rest matrix is the inverse of its `InverseWorldTransform`;
- both files are first brought to one space by their own `ArtToolInfo` (axes and units per metre):
  hats written in inches with Z up sit on units written in game units with Y up;
- `tobone` is matched as the game's names are written: `HEAD` is `Bip01 Head`, `SPINE1` is
  `Bip01 Spine1` (any case, last words);
- most accessories have a single bone and no `frombone` (`bone_hat` is not in them): that bone
  is laid on the body's, **without its scale** (a hat whose only bone is scaled by 0.095 shows at
  its own size in game: inferred from where WoL's marine hats sit, not measured in the engine);
- **to verify:** a file whose units per metre disagree with its numbers (one hat says 1000 with
  numbers like the inch-written ones) would come out a hundredth of its size; how the engine
  treats it is not known, so such accessories were avoided.

### Winding

Every file winds its closed parts counter-clockwise seen from outside **in its own axes**, whatever
its basis (**measured** 2026-12-01 on a mod's copy, the stock archives included: in 2,184 raw 3ds
Max exports, 12,410 closed parts face out that way and 699 do not; in 12,146 `ESPostExport` files,
55,403 and 792; the ones that do not are faults of 364 single files). Only two bases occur:
`ESPostExport` (right -X, up +Y, back +Z, 0.615 units a metre) and the raw `3D Studio MAX` one
(right +X, up +Z, back -Y, inches).

How the game keeps it (**measured**: age3y.exe and granny2.dll 2.5.0.10 disassembled): after
loading a model, the game compares `ArtToolInfo.FromArtToolName` with `ESPostExport` (0x46D8DC,
and 0x43B81A on a second load path); any other file is converted to the stock axes
(`GrannyComputeBasisConversion` with right (-1, 0, 0), up (0, 1, 0), back (0, 0, 1)) and
`GrannyTransformFile` with flags 2 (the call at 0x46E8B7). In granny2.dll that flag
(`GrannyReorderTriangleIndices`, tested at 0x5000BB24) turns every triangle of a mesh over when
the conversion's determinant is negative, which it is from a raw Max export. Run through
granny2.dll (the bridge's `rebake --convert`), a mod's castle, the stock shelter and a stock
cuirassier rider came out with every triangle turned over and every closed part still facing
out. So the game draws both bases facing out.

`gr2_mesh.read` therefore turns the triangles over only when the change to Blender's axes mirrors
(`gr2_mesh.mirrors`: the stock basis does, a raw Max export does not). Until 2026-12-01 it turned
every file over, and raw Max exports (over a third of a mod's own models, the stock game's riders,
hats and a few buildings) came into Blender and the studio's viewer inside out. Pictures drawn
without culling (Workbench, the numpy previews) looked the same either way.

### A model's own texture path

A unit copy usually shows its new texture through `<replacetexture>` in its anim file. **Observed**
(WoL's Laguna, 2026-11-14): a copy of a WoL rider kept the original's texture in that scenario,
while the same copy showed its new texture on a test map and in another mission; the cause is not
known (a guess: the original texture already bound in that scenario). What works there: a copy of
the model (uncompressed) whose stored texture paths (`Textures[].FromFileName`) name the new
texture, at the same length so nothing else in the file moves, with the CRC recomputed
(`retexture.py --own-texture`). The game resolves the stored path below `art\` (the artist's
drive and folders before it are ignored).

### The pieces of a home city (`aoe3game/gr2_scene.py`)

- **A city is a ground model whose bones carry everything else.** The `<visual>` of `data\homecity<civ>.xml` is an anim
  file: its component is the ground, and each `<attach>` hangs a model, a particle system or a boat from a bone of
  it. The buildings the player can open are apart: each `<building>` names its visual, its two cameras (4:3 and
  widescreen) and stands on `bone_market`, `bone_academy`, `bone_cathedral`, `bone_plant` or `bone_dock`. A prop of
  type `Object` on a building's `bone_prop` is switched on and off by itself, so a second look of a building can be
  a shell laid over it.
- **The vertex** is position, normal, tangent, a colour and one UV (48 bytes). The colour's alpha is the light that
  reaches the vertex, baked, for the shaders whose names end in `_ambientocclusion`.
- **The 16-bit indices are signed**: over 32,767 the runtime reads them as negative. `gr2_scene` starts another mesh.
- **The game keeps the vertices of a model in one drawer, all its meshes together** (0x46CF8F; the table was read in
  the memory of a running game, 2026-12-26). It takes the smallest that holds them, and there is a fixed number of each:

  | Drawer | Vertices it holds | How many |
  |---|---|---|
  | 512 KB | 10,922 | 8 |
  | 256 KB | 5,461 | 16 |
  | 128 KB | 2,730 | 40 |
  | 64 KB | 1,365 | 64 |
  | 32 KB | 682 | 128 |
  | 16 KB | 341 | 60 |

  - **A model over 10,922 vertices is not drawn**, with no message in the log (seen with 17,998 and 48,579).
  - **More models on screen than drawers of their size and they put each other out**, so each one is converted and
    copied again on every frame. A city with ten models of about 8,000 vertices ran at 3 frames a second; the same
    triangles spread as 4, 8 and 14 models of the three largest sizes ran at 680 to 750.
  - `gr2_scene.spread(parts, large, middle)` cuts a scene into files that way, and `gr2_scene.drawers(counts)` says
    which size is short. Test: `tests/test_gr2_scene.py`.
- **A map's tree brings its own cut-out only on a map.** `tree_madrones` has an opaque effect (`bumpspec_mask`) in its
  model, so in a city its leaves are solid squares: give its material `alphatest`, two-sided, as `tree_oak` has.
- **Two flat pieces at one height flicker** when they cross (pavements' edges): 2 cm between them is enough.
- **People walk on the mesh of `<pathdata>`**, which must be one connected piece with every waypoint's bone on it.
  The units of a shipment appear at `bone_shipment_start` and walk to `bone_shipment_end`.
- **A building's looks are variations of its anim file.** A prop of type `ReplaceVisual` with a `<variation>` picks
  `<variationidN>`, whose component may swap textures (`<replacetexture>`, the bump map needs its own) and hang its own
  `<attach>`es, such as street lamps, so a look needs no other model. Props in one `<exclusivegroup>` put each
  other out. A number the file does not have draws nothing, so give the numbers a saved city may have on a look too.
- **A saved city keeps the props it had on.** They come back even when the building's list no longer offers them, and hang from
  the bones of the same names in the new model. Name new bones apart, and keep the old names far below the ground.
- **The shine of a roof is the red channel of its bump map** (`specpower16`, any `bumpspec_mask` effect). On a flat roof that
  faces the sun about 70 is already white: slate wants near 20, a metal dome near 60, gold 120. A unit's own map is made for
  the light of a match: the stagecoach's horse (coat 24, buckles 140) has a white stripe down its neck in a city, and none with
  the coat at 0 and the buckles at 45 (`make_hc_vehicles.py`).
- **A person can stand guard:** an anim file with a unit's model, its hat and its weapon as attachments and one idle clip
  works as a prop. A city shows no player colour, so the uniform needs a texture without that alpha.
- **The cards cover the bottom of the picture during a match**, and the Customize screen its bottom half: a
  building's camera has to look below it.

### Units of a home city that a script moves (`tools/make_hc_vehicles.py`)

**In game** (2026-12-29, trams and carriages in a mod's home city):

- **A city has one script, and it can command any unit.** `<xsai>` in `data\homecity<civ>.xml` names it, and a loose
  `data\homecity\<name>.xs` is read. It commands the units it makes with `hcUnitCreateUsingPos` from then on.
- **Moved by orders, a vehicle looks wrong.** `hcUnitMoveToPos` goes straight to its point and turns at once: along a bend that is
  a row of straight lines, and two units that follow each other slide sideways. What looks right is a clip that carries the
  vehicle along the street, bend, pole and wheels included (`travel` in `tools/hc_vehicle_models.py`). The unit is made at 0, 0, 0
  looking to 0, 0, 1 and never moves. It is drawn wherever its clip has it, also with 0, 0, 0 out of the picture.
- **`hcUnitPlayAnim` plays any name that the unit's anim file has** (`Go1`, `Stand1`), and a clip may be a minute long.
- **What hangs from the unit follows its clips only with `syncanims="1"` in the `<attach>`.** It then plays the clip of the same
  name in its own file, at its own length: a horse with the trot in `Go1` and a gesture in `Stand1` trots and stands with the
  vehicle. Without the flag it stays still in its first pose, and nothing says so.
- **`xsGetTime` stands still in a home city, and `hcUnitSetVisible` empties the unit's queue** (its last argument is `queue`): the
  unit goes on with the clip it has. So a timetable in the queue is lost as soon as a prop shows or hides its unit. What keeps the
  time is a unit that only waits: after `hcUnitWait(unit, seconds, false)`, `hcUnitGetActionType(unit)` is 13 until the time is up.
  A `highFrequency` rule looks at it and starts the next clip (`queue` = false). Each step loses a frame or two, so every vehicle
  begins its round again by a second such unit, at a moment when it is out of sight.
- **A clip can take its vehicle out of sight**, under the ground, and bring it back somewhere else: the change of clip is a
  crossfade of a quarter of a second, so both ends have to be under the ground.
- **A clip that ends where its vehicle stands needs a key right before its last one.** The game plays it as a loop: after the last
  key but one a curve goes toward its first key, not to its last. A pose held for the last two seconds, with a key at each end, is
  therefore not held: in the crossfade to the next clip a carriage slid back some metres and sank, its body twice as far as its
  wheels, because their keys ended at different times (2026-12-31). `thin` keeps that key.
- **What the scripts' language refuses here:** any `xsArray*` call closes the game; `return(a == b)` with a call or a constant in
  it does not compile; `cActionIdle` exists only in the units' own scripts. A script that does not compile leaves the city with
  nobody in it and says nothing on the screen. Lists have to be functions full of `if`, and variables.
- **A clip plays only on a model whose root has the name of the clip's track group**, without an error. The townspeople's root is
  `bone_master`; the seated and riding clips are for `Bip01`. Renaming the group makes the figure disappear; writing the clip
  again on the townsperson's skeleton works (`bound_clip` in `tools/hc_vehicle_models.py`).
- **Hang a townsperson by its root: `<attach a="..." frombone="" tobone="...">`.** It then sits where the bone is and looks where the
  bone looks. By `frombone="Bip01"` a model that this repo wrote sits a quarter of a turn to the side, because the turn that `Bip01`
  has in its own skeleton is not taken off; the game's own `upper_class_male`, with the same skeleton, does not (seen in the game;
  the reason is not known).
- **A `Unit` prop** (`<type>Unit</type>` in `homecityprops.xml`, and the unit `<locked/>` in `homecityprotounits.xml`) makes its unit
  when the player turns it on. `hcGetNumberUnitsWithAI("<its script>")` tells the city's script.
- **An `<anim>` with several clips and their weights** (`<assetreference type="GrannyAnim">` with `<file>` and `<weight>`, one after
  another) plays one of them. In what hangs from a unit by `syncanims="1"` it is drawn **once, when the unit's own clip begins**, and
  repeated until that one ends (seen with two clips of the same weight: in a stretch of street the second never came). So a gesture
  that has to be seen now and then goes inside the clip, at a second of its own (`ROUND` and `CRACKS` in `tools/hc_vehicle_models.py`).
- **An anim file needs Windows line endings.** With `\n` alone, the name that a line break follows (`<component>name`, `<anim>Go1`)
  takes the break in: the figure is not drawn, and nothing says so. A horse of the trams was lost that way.
- **Units of a home city do not avoid each other:** what must not collide needs a timetable. The townspeople cross the vehicles
  unless the city's script moves them. It can: `hcGetNumberUnitsWithAI("citizen")`, `hcGetUnitWithAI("citizen", i)` and
  `hcUnitGetPosition` give who is where, and `hcUnitMoveToPos` sends them to a side of the lane, after which their own script goes on.
  Where a vehicle is, the script has to know by the clock, because a unit moved by its clip never leaves 0, 0, 0. Leave alone the
  units whose queue ends in a flag or in a freed place (performers, `vendor`, `preacher`, `thug`, `nicelady`): an order with `queue`
  = false throws that away. Move their places instead: the bones of the ground's model that `<waypoint>` marks `<performancearea>`
  or `<vendorarea>`.
- **`hcUnitMoveToPos` keeps its unit on the walkable mesh:** one made below the ground comes up to it, and it goes round what is in
  the way. So a unit that walks cannot serve as a clock; one that waits can.

### Moving a home city's models (`tools/hc_move.py`)

**In game** (2026-11-17, a mod's home city of 32 models and the one that shares four of them,
before and after, from the same six views; the screenshots differ by 0.1 to 0.6 levels out of 255
on average where the move works, by 50 to 190 where it does not):

- **A stored texture name drops only its last extension.** `...\art\x\name.jpg`,
  `...\art\x\name.tga` and `...\art\x\name.ddt` all reach `art\x\name.ddt`, and a model whose stored
  names follow its moved textures draws as before. A name written `name.(0,4,8,8).tga` (the
  `(usage,alpha,format,mips)` suffix of a source texture's file name) makes the game look for
  `name.(0,4,8,8).ddt`: the models drew black until copies of their textures with that name were
  added. So a suffix in a model's stored name needs the `.ddt` renamed with it.
- **A home city's `<visual>` may climb out of `art\homecity\`** with `..\` (a path relative to
  `art\homecity\` such as `..\Mod\homecity\Name\x.xml` loads), and a path under `art\homecity\`
  works as well.
- **A suffix in the name and on the file works.** With the `.ddt` renamed `name.(0,4,8,8).ddt`
  (its own header's digits, the file unchanged) and the stored name `name.(0,4,8,8).tga`, the models
  draw as before (2026-11-17, every home city of a mod: 22 home cities, 161 models, 240 textures).
- **Of a loose plain anim file and its loose compiled twin, the newer one is read.** A home city
  whose plain `x.xml` (2019) named one model and whose `x.xml.xmb` (2015) another drew the plain
  file's model; once both were copied to a new folder, the twin was a few milliseconds newer and
  the game drew the twin's model. A move must carry only the twin the game reads.
- **A raw 3ds Max export converted to the stock basis** (`rebake --convert`: inches to 0.615 units
  per metre, Z up to Y up, every value checked to the units ratio offline) **does not draw as the
  original in a home city.** **In game:** with the converted files still named `3D Studio MAX` in
  `ArtToolInfo.FromArtToolName`, the buildings and background stood misplaced and out of scale and
  the camera saw the wrong scene; renamed `ESPostExport` (nothing else changed), the camera and the
  layout came back, but the converted buildings and background were drawn as stretched, broken
  polygons and the sky was missing. The converted vertex positions are the originals through
  (x, y, z) -> (-x, z, -y) / 64 exactly, and the bones' rotations and scales are conjugated as
  expected. So the game picks how it reads a file by its art tool's name (it ignores the declared
  units: a file declaring 1,000 per metre is drawn as if in inches), and something else in a
  converted file (the bones' inverse world transforms or the meshes' bindings: **to verify**) is
  not read the way the conversion writes it. Until that is known, keep raw exports as they are:
  the game draws them right.
- Rebuilt models compressed again with `recompress_models.py` (each section in the original's
  format where the rebuild kept the sections' sizes, else Oodle1) drew as before, at the
  originals' total size, **except** models of type tag `0x80000010`: their recompressed copies
  pass the CRC check but the Granny runtime cannot open them (an access violation in
  `GrannyGetFileInfo`), and the game exits (code 0) as soon as it meets one. `hc_move.py` opens
  every recompressed model through the runtime and ships it uncompressed when it fails.

### Uncompressed copies

- **Why** (**measured** by sampling the stack of the game's main thread): the
  game reads a model or an animation the first time it meets one, on its main thread, and most of
  that time is the Oodle1 decoder of the compressed sections. A section stored uncompressed is read
  straight into its buffer; fixups and the byte order are separate steps, the same for any format,
  so an uncompressed file skips only the decoder.
- **Loose files override the archives** (**measured**): a `.gr2` under `art\` with the stored name
  of an archived one is the one the game opens, and the game reads it like any other.
- **The stock archives** (`Art1.bar`, `Art4.bar`, `Art5.bar`): 12,319 `.gr2` names (13,086 entries, 551 MB); 105
  names are stored in two archives with different bytes (which one the game reads is not
  measured, so the tool leaves them out), 1,776 have no compressed section, and 10,438 have one. In
  a copy of Wars of Liberty 17 of those are the mod's own loose models; the other 10,421 are 397 MB
  as stored and 1,041 MB uncompressed (2.6 times).
- **The root type reference.** The runtime's own `GrannyRecompressFile` keeps the sections, their
  bytes and their fixups, but writes the root object's type reference (header words 5 and 6, at
  0x34) as 0:0. A model whose type tag is older than the runtime's is then read with the wrong
  type, and the game exits at its main menu (exit code 0, no message). Copying the two words back
  from the original and recomputing the CRC fixes it. The bridge's `rebake --noop` rebuilds the
  file as bytes and keeps them (0 of 10,421 needed the fix), and the tool checks them anyway.
- **What `tools/uncompress_models.py` checks** before it writes a copy: the bridge reads the
  original and the copy back through the runtime and refuses any difference in their data trees,
  and the runtime says the copy's CRC is valid; then the tool compares the containers itself: the
  same header but for the total size and the CRC, every section uncompressed and stored at its
  expanded size, the same section records (expanded size, alignment, stops, fixup counts), the
  relocation and marshalling tables byte for byte, the sections the original stored uncompressed
  byte for byte, and the CRC. After writing it reads the file back (SHA-256).
- **Cost** (**measured**, 16 logical cores, the bridge run in 8 processes at a time): 10,421 models in 252 s
  (about 41 per second), 1,041 MB written. `--check` of the whole set: 4 s with the files cached.
- **In game** (**measured**, a saved late game replayed for 150 s, runs with and without the copies
  in turns): stock game, frames over 50 ms 2 → 0, longest frame 92–98 → 42 ms, load 1.1–1.9 s
  shorter; Wars of Liberty (its own cfg, three pairs), load 11.6 → 9.5 s in every pair, and the one
  frame per run that loaded a new model (72–80 ms) gone; the mod's other slow frames are not model
  loads and stay. FPS does not change. With the copies installed, 14 of 14 new game
  processes loaded that save, played and closed cleanly (a cache that served the same bytes from
  a DLL at runtime had hung the load in 11 of 22). `--only-used` with one session's file list kept
  1,263 copies, 177 MB.
- **The manifest** `uncompressed-models.jsonl` at the root of the copy is append-only while the
  tool runs (a folder is recorded before it is created, a file before it is renamed into place
  from `<name>.uncompressing`), so an interrupted run leaves nothing `--undo` cannot find; it is
  rewritten compactly at the end. A copy whose content changed since it was written is no longer
  the tool's: it is left in place and forgotten.
- Tests: `python -I tests/test_uncompress_models.py` (synthetic archives and models, a fake bridge).

### Recompressed copies

`tools/recompress_models.py` goes the other way, for a model a tool wrote uncompressed (a bone fix, a
texture path) that should ship at the size of the original.

- **The call** (**measured**): `GrannyRecompressFile(src, dst, n, map)` of the game's `granny2.dll`
  stores every section whose stored format is k (0 none, 1 Oodle0, 2 Oodle1) in format `map[k]`; it
  keeps the sections' order, records (expanded size, alignment, Oodle stops) and fixup tables. With
  the map "everything to 2" an uncompressed file comes out Oodle1; with the identity map a stock
  compressed model keeps its size. It writes the file packed (per section: pointer fixups,
  marshalling fixups, data, no padding; the bridge's rebuild pads an uncompressed section's data to
  its alignment, and both read the same) and the root type reference as 0:0, which the tool puts
  back (see above).
- **Its temporary file** (**measured**): two calls at once with the same `%TEMP%` fail (it returns
  false); the tool gives each call its own `TEMP` and folder.
- **32 bits**: the DLL is x86, so `tools/granny_recompress.c`, a small x86 program, hosts it
  (`recompress` and `crc`, `GrannyFileCRCIsValid`). `--build-helper` compiles it with Visual Studio's
  x86 compiler (found by `vswhere`) or `zig cc -target x86-windows-gnu`.
- **Which format**: with `--like <original>` each section gets the original's; else Oodle1, except a
  section whose compressed bytes would not be fewer than its expanded size (the stock exports keep
  such a section uncompressed: a section of 17,880 bytes of vertex data came out of Oodle1 at
  18,065).
- **Checks** before a file is written: the header is the input's but for the total size and the
  CRC; every section has its target format, its record and its fixups; an uncompressed section its
  bytes; the CRC is valid by the bytes and by the runtime; and the runtime expands the result back to
  exactly the bytes it expands the input to.
- **On 107 building models of Wars of Liberty** whose bones `fix_bone_scale.py` fixed (**measured**,
  2026-11-17): 16,543,100 bytes uncompressed → 6,963,269 bytes, against 6,959,543 for the mod's
  originals (+0.05 %); the formats chosen without `--like` were the originals' in all 107 (one model
  keeps one of its eight sections uncompressed, as the original does). The Oodle1 bytes are not the
  originals' (0 of 107 identical) but expand to the same data. 2.7 s with 8 calls at a time. Each
  result expanded again by the bridge (`rebake --noop`, as `uncompress_models.py` does) was the fixed
  uncompressed file byte for byte (107 of 107), and the runtime found every CRC valid.
- **In game** (**measured**, a copy of Wars of Liberty, 42 of them as loose files: the Persian
  Mahalla, Temple, Royal Court, Madrasah and Forge): the game opened 23 of them in a skirmish
  (each read at its recompressed size, by the file log of the engine-extension DLL), drew the
  buildings standing and, damaged by trigger to 60 % of their hit points, their damage models, with the Royal Court's
  flag and the Forge's smoke and flag where the uncompressed set puts them.
- Tests: `python -I tests/test_recompress_models.py` (synthetic models, a fake runtime with zlib in
  place of Oodle).

### A whole model written again (`aoe3game/gr2_edit.py`)

The start of a unit transplant: a model's whole tree (skeleton, materials, meshes, everything)
copied into the writer's terms with every type as the file declares it, then written again.
**Measured** (2026-11-19) on the 16,294 uncompressed models of a Wars of Liberty copy's cache
(15,030 of version 6, 1,264 of version 7): every one written again has a valid CRC and the same
`gr2.dump_tree` as the original. Two things it needed: an object reached from two places stays
one object; and some `ExtendedData` types name two members alike (a material's
`ESEffectName`), so the writer takes a value by member index where a name repeats (24 files
failed or differed before).

**The game's runtime as the judge** (`tools/gr2_check.py`, the helper's `info` verb): the game's
granny2.dll (2.5.0.10) loads a model as the game does (`GrannyReadEntireFile`,
`GrannyGetFileInfo`) and lists its meshes (vertices, indices, triangles, bone bindings) and
skeletons (bones, parents); the helper finds each member by name in the runtime's own type
tables, so nothing about the structures' layout is assumed (each export such as
`GrannyFileInfoType` holds a pointer to its table; `GrannyGetTotalTypeSize` measures the table,
32 bytes a record, not an object). **Measured** on 400 models of the cache: what the runtime reads
equals what `gr2.load` reads in all 400, and each one written again reads alike in the runtime with
a valid CRC. Whether the game draws and animates a written unit as the original is **to verify**
in game (test T0 in `docs/game-test.md`).

### Animations read and written (`aoe3game/gr2_anim.py`, `tools/make_dismount.py`)

- **Curves** (**measured**, granny2.dll 2.5.0.10 disassembled, 2026-11-21): the game's animation
  files keep every track as the old curve type `{Degree, Knots, Controls}`, control i belonging to
  knot i. `GrannySampleBSpline1x1` on the span k[i-1] <= t <= k[i] is (1 - u) P[i-1] + u P[i];
  `2x1` weighs P[i-2], P[i-1], P[i] with the de Boor weights of k[i-2] .. k[i+1]: a standard
  B-spline whose control m is P[m + 1]. The stock exports use degree 0 (one knot) for what never
  moves and degree 2 with sparse knots for the rest, a knot a hair after the first. The ends are
  clamped (the runtime's own padding of the ends, `GrannyConstructBSplineBuffers`, is not read).
- **Bases**: each file states its own (the stock animation library mixes `ESPostExport` files,
  right -x, up +y, back +z, 0.615 units a metre, with raw 3ds Max ones, right +x, up +z, back -y,
  inches), and the game converts every file on loading: a rider's raw Max animation plays on an
  `ESPostExport` rider. Converting is a similarity (positions scaled and turned, frames conjugated,
  a mirror between the two allowed).
- **Rigs differ**: Wars of Liberty's rider models are bipeds rooted at `Bip01 Root` whose thighs
  hang from the spine and whose props hang from the root; the stock infantry's rig roots at `Bip01`
  with the thighs on the pelvis and the props in the hands. A track sets its bone's frame relative
  to the model's own parent, so an infantry animation played on a rider as it is folds him up; put
  on by place (each rider bone on the world frame of its namesake) it shows the same pose.
- **Track order** (**measured**): the stock files keep a group's tracks sorted by name byte by byte (HS Bone Tail_03
  before one attachpoint), and the runtime looks a bone's track up by binary search: written in
  skeleton order, an animation bound only some bones in game (a rider half in its rest pose, a
  transition that seemed not to play); sorted, every bone moved.
- **Written** animations: one track group named after the model's root, every track as degree-1
  curves on 30 frames a second (degree 0 when it never moves), empty scale curves, as the stock
  files. Whether the game plays them is in "In game" below.
- **A rider hung on a horse** (`attach ... syncanims="1"`): every animation name of the unit is
  played by the horse's anim file and by the rider's; the tags (attack, sound, particles) are read
  from the horse's, the base model. The rider's origin follows the horse's `bone attachpoint`, so
  a rider standing beside the horse is written in that bone's frame at each moment of the horse
  animation played with it (`make_dismount.py` does), and each pair of animations has one length
  (it writes a horse clip when the rider's is not a whole number of the horse's).
- **A model per animation** (**measured** in the stock anim files): an `<anim>` names the
  `<component>` it shows, and a file may define several. The cannon, culverin, falconet, great
  bombard and rocket switch to a stripped model for their Bombard animations, the ships to a
  death model, the surgeon and the explorer to a heal model; an `<anim>` may also carry its own
  `<attach>` lines (the villager's hammer, the musketeer's torch). Stock models with a skeleton
  and no meshes exist (`buildings\native_settlement\blankmaster`,
  `units\animals\swan\swan_family_model`, which carries its swans as attachments).
  **Measured** in game (2026-11-22, Wars of Liberty's Chasseur): a second component named by the
  animations on foot, with the horse's skeleton without meshes (granny2.dll read it as 0 meshes,
  35 bones), with degenerate triangles, or even with the horse's own model, showed nothing on that
  component, the hung rider included (or only his hats, on the ground): a rider hung with
  `syncanims="1"` does not follow a switch of the base model's component. Not used.
- **A horse hidden by its animation** (`make_dismount.py --horse hide`, **measured** in game
  2026-11-22): the horse clips of the animations on foot put every bone the horse's meshes are
  skinned to 30 m under the ground and keep the others (the root, `bone attachpoint`, the hit point
  bar, the launch point) where they were. The rider, written in his bone's frame, stands on the unit's
  centre on foot (on the selection decal, under the hit point bar: measured on screenshots within a
  few pixels); the dismount ends with a 1 s step from the horse's side to the centre once the horse
  is under the ground, and the mount starts with the step back.
  The horse is gone from the end of the dismount to the start of the mount, the rider fires, fights,
  throws torches, heals, builds and dies on foot, and a game saved so loads so.
- **A heal and a construction play fixed anim names** (**measured**, 2026-11-22): with an action's
  `<anim>` set to another name, the unit healed and built in its idle; with anim blocks named
  `Heal` and `Build` (the four Build names the stock explorer has: Build, BuildLifting, BuildSaw,
  BuildStaking) the animations played. A copy of the Heal action under another name healed nothing.

### Animations from key poses (`aoe3game/gr2_pose.py`, `tools/make_pray.py`)

- **The villagers** (**measured**, Wars of Liberty 1.0.15c, 2026-11-23): the anim file
  `art\WoL\units\villagers\settler\villager.xml` has 30 submodels (European, Mediterranean,
  native, Aztec, Japanese, Indian and other villagers, male and female); the male ones play
  `animation_library\villager\villager_male_*`, the female ones `villager_female_*`. The European
  models `units\villagers\we_villager_male` (23 bones) and `we_villager_female` (25: two ponytail
  bones more) are named `Bip01` and in the `ESPostExport` basis (0.615 units a metre); the female's
  bones are 1.6 cm lower, the rest alike. Both meshes are low poly (366 and 279 vertices), a hand a
  flat plate of 6 to 16 vertices on its bone; `Bip01 Head` hangs from `Bip01 Spine1`, as `Bip01 Neck`
  does. Facing +z, the right side +x.
- **Built from channels**: a pose is the idle's first frame changed by channels (the root's place
  and pitch, the spine, neck and head bends, each foot's toe point, heel lift and heading, each
  hand's palm centre, finger and palm directions and elbow pole, the hands in the idle's frame of
  the chest), the legs and arms solved by two-bone IK (each bone keeps its twist about its length:
  its hinge is the limb's plane normal, so the channels of the idle give the idle back exactly). A
  kneeling key puts each knee on the ground in front of its foot (the shin from the ankle) and the
  hips on the thigh's angle above it; the knee's height is measured on the skinned mesh. A foot
  rising on its toes turns about its toe tip; a step lifts the toe before it travels.
- **The female's skirt** (**measured**): its hem is a ring of radius 0.3 around each calf, bound to
  the calf alone, and one front vertex is bound to `Bip01`; so on a kneeling female the hem goes up
  to 0.64 under the ground and its inside shows behind her. The stock `jesuit_villagerFemale_idle*`
  kneeling animations, drawn on her, do the same. Under the terrain it is hidden in game
  (**inferred**, not yet seen).
- Whether the game plays an entry and an exit clip around a gather loop is **not yet known**
  (`pray-anims.xml` proposes `PrayIn`, `Pray`, `PrayOut`).

### A unit's animations on another model (`aoe3game/gr2_retarget.py`, `tools/retarget_anims.py`)

- **An animation plays only on the model it is named for** (**measured** in the code of the
  game's exe, The Asian Dynasties, 2026-11-23): both places that start an animation on a model
  (the calls at 0x426A5F and 0x4B6F1F) first call `GrannyFindTrackGroupForModel(animation, the
  model's name)`, the name of `GrannyGetSourceModel(instance)`, and skip the animation when it
  finds no track group of that name. A Granny animation holds a track group per model, named after
  the model; in the game's files a model is named after its skeleton's root.
- **The Aztec Macehualtin** (`units\natives\aztec\macehuatlin\macehuatlin_01`, its low-detail
  model and its sling) is named `bone_master`: a master bone at the origin above the standard biped,
  with the hit point bar and a `bone_launchpoint` on it. Its animations
  (`animation_library\natives\macehuatlin\*`, raw 3ds Max files: inches, Z up) hold one track group
  `bone_master`. Every standard infantry model compared (Wars of Liberty's skirmisher and
  `redolero_2age`, the game's native rifleman and Holcan spearman) is named `Bip01`, its biped
  the root. So on any of them the slinger's animations are not bound (inferred from the code: the
  model shows its bind pose; not yet seen in game). The rigs are otherwise the same biped: the same
  bone names, axes and lengths (rest positions within 1.6 cm, rotations equal), the Macehualtin's
  extra toe and ponytail bones aside.
- **The sling** is an attachment with an anim file of its own
  (`macehuatlin_sling01.xml`, `attach a="sling" frombone="bone_sling" tobone="PROP1"
  syncanims="1"`): its model is also named `bone_master` and its clips
  (`animation_library\natives\macehuatlin\sling\*`, the same names as the body's) bind to it on
  any body, following the hand's `Bip01 Prop1`. It needs no change.
- **Tag files**: each Macehualtin clip has a `.gr2.precomp` with the usual bone tags and a
  `LAUNCHPOINT` (where the stone leaves: constant, 2.5 units ahead of the unit at 1.45 up in the
  attack). A retargeted clip gets its own, the bone tags sampled on the target, `MASTER`,
  `LAUNCHPOINT` and the rotations kept.
- **Retargeting** (`gr2_retarget.Retarget`): each target bone takes the source bone's change of
  world rotation from its rest pose; its position follows its parent and its own rest offset; the
  biped root moves as the source's, scaled by the ratio of the two roots' heights; the props
  (`Bip01 Prop1`, `Prop2`) keep the source's frame in the hand, so the sling hangs as on the
  Macehualtin; the hit point bar keeps the source's place. Written in one track group named after
  the target model, 60 samples a second, degree-1 curves (at 30 a second the fastest melee swing
  drifted up to 0.14 in a frame entry from the source; at 60, 0.04).
- **Checked** (2026-11-23): the 35 clips on two targets (70 files) compressed to Oodle1 by the
  game's granny2.dll and expanded back (CRC, `info`, round trip as `recompress_models.py` checks),
  and posed on the target from the runtime's copy, equal to the retarget's own frames within 0.04.
  Whether the game plays them, the sling and the stone from the hand, is **to verify** in game.

## Textures (.ddt)

| Offset | Content |
|---|---|
| 0 | `RTS3` |
| 4 | u8 usage: 1 alpha test, 2 low detail, 4 bump (6 = bump normal map) |
| 5 | u8 alpha: 0 none, 1 player colour, 4 transparent, 8 blend |
| 6 | u8 format: 1 BGRA, 4 DXT1, 7 grey, 8 DXT3, 9 DXT5 |
| 7 | u8 mip levels |
| 8 | u32 width, u32 height |
| 16 | (u32 offset, u32 size) per level, largest first; then the data |

The code meanings come from community documentation; the sizes and headers of 22,264 textures
agree with them (**measured**). Uncompressed BGRA with one level is common (1,125 textures of
512 x 512 in the mod). Rows are stored top first. Alpha: with the `alphatest` shaders a low
alpha cuts a hole (cresting, arches); with `pixelxform` it shows the player colour; textures
keep 255 where they show (88 to 100 % of the surface of the measured player-colour textures).
The writer makes DXT3 by default (the game's usual building format, a quarter of the size of
BGRA), DXT1 without alpha, or BGRA, each with mip levels down to 4 x 4. Its DXT encoder fits the
inset bounding box of each 4 x 4 block and picks the nearest of the four palette colours; on a
mod's 1024 x 1024 texture the decoded result differs from the source by 1.7 levels out of 255 on
average, and the file has the size of the game's own (**measured**).

**The closer encoder** (`refine=True` on `compress`, `compress_dxt5`, `write_dxt`, `encode_level`;
the default stays the fast one, so existing output does not change): it also starts from the ends
of each block's principal colour axis, solves the endpoints by least squares for the chosen
indices (twice), tries one 565 step either way on each channel of each endpoint, and keeps per
block whichever is closest. On a decoded DXT texture it finds the original blocks again: on a
mod's 1024 x 1024 textures, 1.9 and 0.75 levels of difference with the fast encoder against 0.00
(**measured**, about 5 s a 1024 x 1024 level). Other helpers: `chain_length(w, h, smallest)`,
`mip_chain(..., bump=True)` (each level's normals made unit length again; `write_normal_map` with
`mips=True` uses it), `area_resize`/`halve` (area average, the 2 x 2 box at exactly half),
`colour_blocks_as_dxt1` (DXT3/DXT5 colour blocks as DXT1 blocks that decode the same: endpoints
in the wrong order swapped with their indices, a one-colour block given index 0, as DXT1 reads
c0 == c1 as the 3-colour mode whose index 3 is transparent black), `level_blocks`,
`alpha_blocks`, `pack`. `fitted()` halves until the **longer** side fits (it looked at the height
only, so a 2:1 texture was never reduced).

**The game's own home-city building textures** (**measured**, `tools/reencode_textures.py tad`:
the home-city files in `Data*.bar`, each `<building><visual>`, its anim files and models, the
`.ddt` each model stores, people standing in for buildings left out): 215 textures of 98 models,
mean 454 x 395; 152 are 512 x 512, 53 are 512 x 256, 43 are 256 x 256, none is above 512. Colour
textures are DXT3 (`0,1,8,x` and `0,4,8,x`) or DXT1 with alpha 0 (`0,0,4,x`; no DXT1 declares an
alpha); bump maps are DXT5 (`6,0,9,x`, `6,4,9,x`). Their chains stop at 4 px on the short side
(512 x 512: 8 levels) or at 8 (7 levels); 32 bump maps have one level.

### Re-encoding (`tools/reencode_textures.py`)

Rules (the header's alpha value is always kept): a bump map (usage bit 4) becomes DXT5; alpha 0
becomes DXT1, or DXT3 when its alpha channel is not opaque everywhere (an `alphatest` shader may
cut holes with it); alpha 1, 4 or 8 becomes DXT3; BGRA follows the same rule; grey is kept. A side
above twice the game's mean (above) halves both sides until both fit; the chain goes down to 4 px
on the short side (a longer existing chain is kept). A level whose size does not change keeps its
blocks when they can be carried over (DXT3/DXT5 to DXT1 exactly; a DXT3/DXT5 alpha re-quantised
from its decoded values); a halved texture's level is either the original's own level of that
size or a new encoding of the area average, whichever is closer. The check compares the new top
level with the original's (area averaged when halved): the mean absolute difference per channel
must stay at or below 6 and the worst 4 x 4 block's mean at or below 32 (0-255); a sound DXT1
encoding of a detailed texture (roof tiles, thatch, stone) **measured** 2 to 6 and up to 21.
`hc_move.py --reencoded` ships the re-encoded copy of every moved texture and writes the new header
into its suffix.

**Textures re-encoded under their own name** (**in game**, 2026-11-17, a mod's 22 home cities opened
one after the other in one session): ten building textures that stay in their folders (eight of a
statue, among them two uncompressed one-level textures of 133 x 108 and 166 x 357, and two shared
roof textures) were re-encoded in place. Home cities opened later in the same session then lost
their `<replacetexture>` swaps, in scenes that never draw those textures: a room lost its wallpaper
and floor, a market its roof tiles and its grass, a background its sky. Opened first in a fresh
session, the same cities drew right; each group alone passed a short sequence; with the ten put
back, all 22 drew as before in one session, with the textures that move under a new name
re-encoded. The cause is **to verify** (a size or format the game keeps per name, the sides that
are not powers of two, or the session's texture memory). Until then: `hc_move.py --reencoded`
ships re-encoded only the textures that move, and `reencode_textures.py` keeps any texture whose
sides are not powers of two (the stock game has none: all 215 measured are).

**Player colour** (**measured** on the stock textures that use the `pixelxform` shader): about 2 %
of their pixels, in thin bands (trim strips under the windows), have alpha below 128, and those
pixels are light and nearly grey (the shader tints them). The generator's player-colour option
does the same: the string courses between storeys and the shutters are painted light grey and
get alpha 0 (about 1 % of the White House's texture). The bundle then switches the model to the
`pixelxform` shader by itself, whenever the texture's alpha drops below 255.

## Variants

Beside the main model the export writes, as the stock buildings have them:

- `<name>_lp.gr2` and its own texture `<name>_lp.ddt`: the generator's LOW detail (about 350
  triangles for the White House against 1,235), under the `lowpoly` branch of a `LowPoly` logic;
- `<name>_damaged.gr2`: the same mesh with a damaged texture (soot above some windows, slates
  missing, cracks; the alpha mask kept), under `p1` of a `Destruction` logic, the intact model
  under `p99`.

## Icons and portraits

The stock house has a 64 x 64 icon and a 128 x 128 portrait, both DXT1: the building in three
quarters view on a dark, warm background inside a bevelled frame. The export renders the
building the same way (Blender's Workbench, textured, transparent background, composed onto that
background and frame) and writes both as DXT1; the files have the stock ones' sizes (2,072 and
10,984 bytes).

## Anim files

The XML a proto names in `<AnimFile>`, relative to the art folder. The base game ships them
compiled (`.xml.xmb`, plain `X1`, inside the art archives); mods ship plain XML.

- Paths: backslashes, any case, relative to `art\`; models and textures **without** extension;
  particle, XML and damage template files with theirs.
- Line endings: CRLF. **In game** (2026-12-01, Wars of Liberty): the same anim file saved with LF
  only drew none of its models (only the ground decal), and the building died straight into rubble;
  saved with CRLF it drew and died as written.
- A building (the stock houses and the mod's buildings): `definebone` for the bones used;
  submodels for construction stages 1 to 3 that reuse the stock models
  `buildings\constructions\<NxN>_stage<k>` (N from 2 to 6) with the stock construction decal;
  a submodel for the finished building (its model, a ground decal sized in game units, its
  `Idle` anim, optionally `Death` and a `Destruction` logic for damage); and a root component
  with `logic type="Variation"` > `logic type="BuildingCompletion"` choosing the submodel by
  build progress (`p0`, `p33`, `p66`, `p100`).
- Logic types measured in the mod: LowPoly, Tech, BuildingCompletion, Destruction, Variation,
  Civ, Culture.
- **The model a unit shows standing** (`animxml.idle_model`, used by `tools/named_models.py`):
  the components the top-level `Idle` anim names (or, without one, the components in order),
  then in each logic the full-detail branch of LowPoly, the highest `pN` of Destruction and
  BuildingCompletion (intact, finished), and the first branch of the others (the first age of
  Tech, the first Variation, Civ or Culture), following `submodelref` into submodels.
  Attachments (weapons, riders, effects) are separate models placed on bones by the anims.
  A branch can be asked for by name (a culture, a civ, `colonialize`...). When the model a
  branch names is missing, the next finished, intact, full-detail model of the other branches
  is taken (measured in Wars of Liberty: an artillery depot's Iroquois age-1 model names a
  folder that is not there).
- `<replacetexture><from>` / `<to>` inside a model's `assetreference` (art paths, no extension):
  the model drawn with another texture in place of one it names; mods reskin stock models this
  way.
- **Towed pieces**: a component may hold `<linksection>`s, each with a `<linkoffset>` (metres along the
  unit, for the slope of the ground), `<linkcomponent>`s and a `<linkconstraint>`. Read from the game's
  code and seen in game (2026-12-22, the stock falconet and a gun of our own): a `linkcomponent` is the
  **name of a mesh** of the model; the meshes of a section with constraint 1 follow the unit's heading late,
  0 at once, all turning about the **unit's own position**, so the hitch must be at the model's origin
  (the falconet's wheels are at -1.6). Each section with constraint 1 brings that late heading 3 % nearer at
  every frame, one after the other: the falconet has three, and with a single one a gun stays three times as
  far behind. Judge the angle at a normal frame rate: at 1000 frames a second it hardly bends. The game keeps the sections of the component the unit is
  **created** with (the first of ours) and never those of the one an anim switches to: put them there, and
  give the meshes names no other model of the unit has, or that one bends too.
  A piece added to such a model in a mesh of another name does **not** follow (seen in game 2026-12-27: a
  wagon's side guns stayed behind in every turn and lay beside the wreck): put it in the linked mesh itself.
- **Effects at a bone**: the game places a muzzle flash with the bone's own axes, and its weapon particles
  leave along the bone's **y**, starting at the `initialdistance` of their `.particle` file (seen in game
  2026-12-27: 1.15 to 1.5 m for the musket's, 0 to 0.3 m for the pistol's). With y up, the flame goes up.
- A **prop** (measured on `nuggets\bear_campsite`, `objects\el_dorado`, `nuggets\abandoned_cabin`):
  no construction stages, no submodel, no BuildingCompletion; one component with the model and
  a decal (a ground texture or the selection square), one `Idle` anim; a death model and a `Death`
  anim with the collapse smoke when it can be destroyed. `animxml.prop` writes it.
- A **prop set** (measured on `buildings\props_colony\props_colony.xml` and 525 anim files with a
  Variation): one component holding `logic type="Variation"` with a `<data>` per model, and an
  `Idle` anim with an empty `<assetreference type="GrannyAnim"/>`. A set holds 5 / 9 / 20 models.
  `animxml.prop_set` writes it; `bundle.write_set` writes the models (`<name>_<n>.gr2`) on one
  texture.

## Groupings

What a map script or the scenario editor places as one: a settlement, a camp, a ruin.
`RM*/groupings/<name>.xml` of the game folder; read and written by `aoe3game/grouping.py`.
Measured on 2026-11-10 over every grouping of the original game (577 files) and of a mod's copy
(1,483): all are well-formed XML, and both read and write back to the same units, flags and tiles.

```xml
<grouping>
	<width>19</width>
	<height>12</height>
	<ignoreplacementrules>1</ignoreplacementrules>
	<selectassingleunit>0</selectassingleunit>
	<units>
		<unit variation ="109" posx ="7.7374" posz ="-7.9860" orientx ="0.7071" orienty ="0.0000" orientz ="-0.7071">PropsColony</unit>
	</units>
	<tiles>
		<tileGroup type ="NonPassableLand" subtype ="terrain\texas\river1_tex">
			<block startX ="-6" startZ ="0" endX ="-6" endZ ="0"></block>
		</tileGroup>
	</tiles>
</grouping>
```

| | | |
|---|---|---|
| Spelling | **measured** | lower case (`posx`, `variation`, `ignoreplacementrules`) in 68,571 units of 1,339 files; camel case (`posX`, `Variation`, `ignorePlacementRules`) in 4,228 of 140. Both are read; lower case is written |
| `posx`, `posz` | **measured** | game units from the grouping's centre |
| `orientx/y/z` | **measured** | a direction on the ground: `orienty` is 0 in 99.9 % of the units |
| `variation` | **measured** | 0 to 255: picks a model of a prop set |
| `tiles` | **measured** | terrain and passability under the grouping (`tileGroup` of `block`s, and `heights`): read and written back unchanged, never generated. 4 files have none |
| Which way `posx`/`posz` run against Blender's axes, which way an orientation turns | **to verify** | `grouping.axes_grouping` writes an asymmetric test: units along +x, each turned a quarter more, one alone at +z |
| A `variation` above a set's model count | **to verify** | |
| Which `RM*` folders the mod's map scripts read | **to verify** | `tools/game_deploy.py --grouping` copies into every one of the test copy |

## Animation tags (.gr2.precomp)

Next to a Granny animation `x.gr2` the game keeps `x.gr2.precomp`: the positions of a few named
bones of the model, sampled over the animation. These are the animation's **tags**. The anim
file does not hold them: its `<tag type="Attack">` and the like are timed events, a separate
thing. Reader and writer: `aoe3game/precomp.py` (layout in its docstring).

- **Measured:** the base game's archives hold 6,211 `.gr2.precomp` files; every one parses and
  re-encodes byte for byte. The names seen are bones such as `MASTER`, `HEAD`, `NECK`, `PELVIS`,
  `ATTACHPOINT` and `HITPOINTBAR`; 2,278 files have `HITPOINTBAR`. A track holds one position
  (3 floats, model space) and one rotation per key, with the keys spread evenly over the
  animation. 6,175 files hold one block of tags, sampled on one model whose path ends the file;
  36 hold up to 10.
- **Engine:** the game's reader of the "MS" block fills the tag table of the animation (names,
  position tracks, duration), and the floating health bar is placed on the `HITPOINTBAR` track of
  the animation the unit plays, interpolated at the animation's clock. When that animation has
  no `HITPOINTBAR`, the bar goes to a height of the game's own, usually lower (inside a rider).
  So a unit whose animations do not all have the tag sees its bar jump at every change of
  animation, several times a minute when it stands, since idles are picked at random among
  variants.
- **The base game has the bug too:** its horse idles `animation_library\cavalry\horse_idle_a` to
  `_g` lack the tag while `_h`, `_i`, the walks, gallops and attacks have it (4.15 model units
  up), so every cavalry unit that uses them shows it; so do many villager and stance animations.
- **Seen in game (2026-11-13):** a loose `art\<path>.gr2.precomp` wins over the one in the
  archives (put there before the game starts). With the tag added at the idle's height to the animations
  of three units that lacked it (a light cavalry unit, an explorer, a line infantry unit), their
  bars stayed at one height through idles, a charge and a melee fight; without it, the light
  cavalry bars dropped by 12 to 14 pixels (at the default close zoom) at each change of idle,
  about once every two seconds.
- **To verify:** an animation with no `.gr2.precomp` at all (common in mods, whose own `.gr2`
  files come without one) must get its tags from the `.gr2` itself, which needs a
  `HITPOINTBAR` bone; not traced. Which block a file with several blocks gives to a given
  model is not known either.

`tools/fix_hitpointbar_tags.py` adds the missing tag: for each anim file, the median height of
the tag over the unit's Idle animations (or over all of its animations), as a constant track
with the file's number of keys; nothing else of the file changes. An animation shared by units
of different heights gets the height most of their anim files use. Its dry run over a large mod
(2,443 anim files of the units of its proto file): 533 anim files have animations without the
tag, 243 tag files to fix, 214 fixable, 29 refused (16 ties between heights, 12 files with no
tracks to take the number of keys from, 1 sampled on several models), and 390 uses of animations
with no tag file at all (367 of a loose `.gr2`, 23 of a missing one).

### Particle sets: where a muzzle flash is drawn

- An anim file's `<tag type="Particles" particlename="X">` (a fraction of the clip) names a
  **particle set**, not a bone. The sets are in `art\effects\particlesets*.xml` and the files
  `art\effects\particleSetFileList.xml` lists (a mod adds its own file there). Each
  `<particle filename="..." bone="B"/>` of a set names the bone the particle is drawn on. The tags
  of the game and of one large mod have no other form: no bone or offset on the tag itself.
- The bone names in the sets mostly follow the tag files' names without `Bip01`: the stock
  `musketshot` and `rifleshot` draw on `R Hand`; cannons on `launchpoint`; a horse unit on
  `HS Bone Head`.
- **Seen in game (2026-11-26, a mod's explorers, `tools/make_fanning.py`):** a pistol held by its grip
  in a clip whose tags named `musketshot` showed its flash at the hand, beside the grip, 0.87 m
  (check space) from the barrel's tip. A set of the same four particles on `Prop2`, with the
  clip keying `Bip01 Prop2` on the pistol's muzzle, showed every flash ahead of the muzzle on the
  line of the shot, on two models (one of the mod's explorers and an older model). So a set's bone
  name reaches a model bone the clip keys. It is read from the posed skeleton, not from the tag file's
  track (a track moved 1.5 m did not move the smoke, below).
- In its first drawn frame a flash is already about half a pistol's length ahead of the muzzle
  (seen; inferred to be the particles' own speed, 8 m/s in `musket_fire_A.particle`).
- `tools/check_anim.py`'s `flash` check (job `flashes`) measures the set's bone against the
  weapon's muzzle at each Particles tag.
- **A tag's set is placed on its bone but blown the way the unit faces, level (seen in game, a mod's camel gun
  2026-11-27, and measured 2026-12-31 on a mountain gun).** A tube raised 18 degrees at the shot, on a bone that turns with
  it, sent its flame and smoke out level, under its line. Nothing in the clip's tag file or in the model's rest pose
  changes that: with the `LAUNCHPOINT` of the `.gr2.precomp` 1.5 m higher the projectile started higher and the smoke
  stayed, and a model whose tube rests raised gave the same smoke (9 shots each, against the aim). A particle system
  **attached** on the bone in the shot's anim (`<attach a="..." frombone="bone_launchpoint" tobone="bone_launchpoint"/>`)
  leaves along the tube. It takes the bone's direction when the clip starts, so the bone must be aimed from its first
  frame, and starts with the clip, so its `initialdormancy` holds it until the shot. `tools/muzzle_fx.py` turns a tag
  into that. Declare each `<attachment>` beside the ones the file has: inside another one it is ignored, with no error
  (seen in game: a shot with no flame at all).
- **A particle's direction is in its `<shape>`** (seen in game 2026-12-31 on a wagon that fires from its sides). With
  `<usespreader>` 1, `offaxis` 90 is level and `offplane` the heading: -90 ahead of the unit, 0 to its right, -180 to its
  left, each with its own spread. With `<usespreader>` 0 (`pistol_fire_A`, `pistol_flair_A`) `offplane` is how wide a cone
  opens ahead, and nothing aims it: at 97 the flame came out as half a disc along the wagon's wall. An `<attach>` belongs
  to the whole anim, so an anim whose clips fire to different sides keeps its tags and gives each side a set of turned
  copies (`tools/muzzle_fx.py --turn`).

## Collision

A building's hitbox is three things, none of them its visible mesh:

- **Obstruction**, in the proto: `ObstructionRadiusX` and `Z`, half-sides of a rectangle. With the
  flag `SelectWithObstruction` it is also what a click selects. The stock fort's is 12 x 12 while its
  model reaches 7.3 from the centre: real models stand past their obstruction.
- **Collision shape**: `shape="<name>"` on a model reference in the anim file names
  `Data\\PHYSICS\\<name>.shp`. A plain Havok XML file (CRLF, sdk 20300): an `hkListShape` of
  `hkTransformShape`s, each around an `hkBoxShape`, in the model file's coordinates. The stock fort
  has 16 boxes. `aoe3game/collision.py` writes them, into `data\\physics\\` of the copy.
- **Physics body**: the proto's `PhysicsInfo` names `Data\\PHYSICS\\<name>.physics.xmb`, whose blueprint
  gives mass, friction and a shape of its own. Generated buildings inherit `house` from the template.

A generated building without boxes of its own points at the stock outpost's shape, 2 boxes
3.3 x 4.3 x 8.85, because it borrows that building's damage system (`bundle.DAMAGE_SKELETON`).

Seen in game (2026-11-04) with a generated shape of 17 boxes: the game loads it from
`data\\physics\\`, the building takes cannon fire, and it collapses and clears normally. What a shape
does to a shot aimed past a building is still unclear: four cannons firing at a target behind a
wing did no damage to either with these boxes; with the outpost's shape the building lost 2,000 hit
points and the target none. One run each, with the cannons in different places: repeat it before
relying on it.

## Damage

Large buildings do not change with their hit points: they break where they are hit. Measured on the
stock fort; a test building made this way worked in game.

- The anim file's `Idle` has a `<simskeleton>` with the `_damaged` model and a `<damagetemplate>`, and a
  `Destruction` logic swaps models (`p1` the damaged one, `p99` the intact one).
- The template is XML (`.dmg`, plain text or compiled `.dmg.xmb`): `<model name=...>`, then
  `<impactpoint name bone impacttype motionstopfadetime motionstopfadedelay splasheffect>` holding
  `<part mesh bone halfextents effect blueprint>`. The stock fort has 6 impact points and 24 parts.
- The damaged model is the body plus one mesh per part, each bound whole to its own bone
  (`debris_1a` to `bone_debris_1a`), its vertices in the model's coordinates, plus `boneimpactNN` bones.
- A hit near an impact point throws its parts off for good, so the building loses pieces under fire.
  Hand attacks and torches did not show it on the houses tried.
- On a moving unit (**in game**, 2026-12-28, a cart, with 3 points of one part and with 6 of several): the damaged model shows from the first hit
  point lost and goes at full health, with every part back. One part falls per loss of (half the hit points / impact
  points); the point is drawn at random. `mode="linked"` drops all the parts of a point at once;
  `disableafterdestruction="1"` leaves a point out once it is empty, even after a full heal; with `"0"` a healed unit loses
  its parts again, but an empty point may be drawn and then nothing falls. Where the anim turns part of the model with a
  `<linksection>`, the debris meshes must be listed in it, and a death model must not reuse a listed mesh name.
- A part flies with the direction and force of the shot. When the unit dies with no attacker there is none: the parts hang where
  they were for about 1.3 s, then `motionstopfadedelay` and `motionstopfadetime` run. No data changed that. In an empty scene at
  over 1,000 fps a part may also stop in mid air: judge it at an ordinary frame rate.
- A part thrown off lies face up in the sun: a gloss that is right on a wall can blaze white on the ground.

Cost: the stock fort goes from 1,589 triangles to 4,179. Our test cut a palace with boxes (faces clipped
with their UVs, 22 parts) and went from 1,610 to 3,214. It was dropped for that cost. Two things to solve
if it comes back: a hollow building shows the ground through its holes, so it needs a dark core inside;
and a part that rests on another one stays in the air when the lower one goes. Check that every part a
template names exists in its model: real mods ship templates whose models are empty, and nothing breaks.

### A building's death (measured 2026-12-01, read only from a game copy's archives)

How the stock buildings die, as `scripts/destruction.py` makes it:
- **Its own model.** The anim file gives the finished building a second component, the death model
  (`<name>_deathModel`, with the low-poly model as its LowPoly branch), and an `<anim>Death` that
  names the death animation (`<name>_deathAnim`, a GrannyAnim), shows that component and attaches the
  collapse smoke and the base smoke (particle sets on `ATTACHPOINT`). The intact model and its damage
  are separate: the Idle anim's `<simskeleton>` names the `_damaged` model and the `.dmg` template,
  and a `Destruction` logic swaps `_damaged` (p1) and the intact model (p99). Seen in the blockhouse
  (`buildings\blockhouse\blockhouse.xml`, one death model and animation per age) and the houses of
  `buildings\asian_civs\house_indian\house_indian.xml` (the Mediterranean house models: per type,
  `med_house_age2a_deathModel` and `_deathAnim`).
- **The death model** (blockhouse age 1: 77 bones, 38 meshes, 1,666 triangles; Indian house age 1:
  35 bones, 32 meshes, 1,049 triangles against the intact model's 334): root `bone_main` (or
  `BONE_MAIN`), every other bone one level under it; one mesh per piece, bound whole to a bone of its
  own (`bone_Object12` holds `Object12`), beside the helper bones (hit point bar, garrison flag).
  The `bone_debris_*` names belong to the `_damaged` model of the damage template, not to the
  death model.
- **The death animation** (blockhouse age 1): 3.33 s, keys at 60 a second, one track group named
  `bone_main`, a track per piece bone. Every piece goes down through the ground: of its 38 meshes,
  33 are still above the ground at 2.0 s, 16 at 2.5 s, none at 3.0 s; at the end the highest point is
  2.9 m under the ground, and the rubble of the proto replaces the building.
- **In game** (2026-12-01, Wars of Liberty, `prototypes/destruction_b1_ingame.py`): a generated
  house given a death model of 24 pieces from `scripts/destruction.py` (base band staying, the rest
  sinking) in this layout, written with this repository's writer, killed by a trigger beside a stock
  House. The intact model gives way to the death model without a jump; the collapse smoke and the
  base smoke stand on the house; the pieces sink out of sight and none comes back; the base stays
  standing until the rubble (`BuildingRubble2x2`) takes the place about 11 s after the kill, the
  base fading out as the smaller rubble fades in (the stock house leaves nothing above the ground,
  so its change shows nothing). The base's inside faces first showed light grey-blue: the darkest
  spot of the texture they were drawn from was a window's glass painted on the back wall (RGB 46,
  54, 60 in the game's .ddt as in Blender; same material, no flag of its own), bright on a flat,
  sunlit face. Drawn from the darkest even, warm or grey patch instead (the door's wood, RGB 84,
  58, 37), they show dark brown in game.

### Borrowed templates and animations (`tools/fit_borrowed.py`)

A mod building often keeps a stock building's `.dmg` template and death animation (the anim file names
them) on models rebuilt from the stock ones. Two things then fail without any message (**in game**,
2026-11-20, on a mod's three factory buildings made from the stock Mediterranean arsenal):

- **Debris meshes renamed on export.** A template part finds its mesh by name. Fourteen of the 35
  debris meshes of each age 1-2 damage model were named `debris_1a.001` and the like (Blender's
  duplicate suffix): those parts are not found and never break off. `--dmg <template>` gives such a mesh
  the part's name when it is bound to the part's bone alone and no other mesh has the name; the suffix
  is cut where the name is stored (a NUL over its dot), so the file keeps its size and layout.
- **Other rest frames.** A Granny animation sets each bone's local transform by name, as made on its
  model. The age 3 death model had the arsenal's bones at the same places but exported with other rest
  orientations (180 degrees about (1, -1, 0) / sqrt(2), scale 1, against the arsenal's 180 degrees about X
  with a mirroring scale/shear (1.109, -1.109, 1.109)). Its meshes, stored in model space and drawn
  through world x inverse, were turned about their bones from the first frame of the collapse: pipes
  lying sideways, crates and walls floating. `--rest-from <reference>` copies the reference's local
  transform and inverse world transform onto each bone with the same name, parent and world position;
  a bone left alone under a changed parent keeps its world frame (its local transform recomputed, the
  orientation folded into its scale/shear matrix). At rest nothing moves (world x inverse stays the
  identity). **In game**: with the fitted models the same animation brings the building down upright,
  as the arsenal's.
- The damage model of the same age had the same frames; it was given the arsenal damage model's
  (the template's physics boxes are sized in each part bone's frame).
- Measured on those models: the game's runtime reads every fitted model alike (`tools/gr2_check.py`),
  and `tools/recompress_models.py --like` brings them back to the originals' size.

## Impact effects

What a hit plays (particles, sounds) by the impact type of the surface it lands on. Measured on the
stock files (2026-11-13).

- **Files:** `art\effects\impacts\<weapon>.impacteffect`, compiled to `<weapon>.impacteffect.xmb`.
  The base game ships 14 of them, only compiled, plain `X1` (no `l33t` zlib), inside `Art1.bar`
  (arrow, cannon, dynamite, grenade, gun, hoop, melee, mortar, torch) and `Art5.bar` (chakram,
  crow, melee_no_weapon, sabotage, shuriken).
- **Layout:** a root `<impacteffect metercount=... meterlength=...>`, then one element per impact
  type (`wood`, `stone`, `flesh`, `rooftile`, `terraingrass`, `exitbuilding`, ...), each holding
  `particleset` and `soundset` children (several of each; `weight` and `fireexisttime` occur as
  attributes). The impact type of a surface comes from `impacttype` in a damage template (`.dmg`),
  a proto's `<ImpactType>` or a terrain type.
- **A loose file:** a compiled `.xmb` in the game's `art\effects\impacts\` is read instead of the
  archive's (seen in game with an edited `cannon.impacteffect.xmb`). An edited XML without its
  compiled twin is not enough: compile it.
- **Compile and decompile:** `python -I tools/xmbedit.py from-xml cannon.impacteffect` writes
  `cannon.impacteffect.xmb` next to it (a source saved as `cannon.impacteffect.xml` gives the same
  name); `python -I tools/xmbedit.py to-xml cannon.impacteffect.xmb` writes `cannon.impacteffect`.
  `to-xml` puts each element on the source line stored in the file, so the stored line numbers
  survive the text: for all 14 stock impact effects, `to-xml` then `from-xml` gives the original
  `.xmb` byte for byte, and `xmbedit.py check` proves it for any file.
- **Tested in game (2026-11-13):** the stock `cannon` impact effect, decompiled with `to-xml`, one
  element of an impact type of its own added (a water splash particle set, a metal sound), compiled
  with `from-xml` and put loose in `art\effects\impacts\`; a building whose `.dmg` names that type,
  hit by cannons: each hit threw the splash off its walls. A type outside the game's 15 needs the
  engine to know its name; with one of the 15 (`metal` is one no stock file uses), the data alone
  is enough.
- **Coverage of the text round trip:** over every `.xmb` in the base game's archives and the
  compiled protos and tech tree (about 6,000 files), all but 48 come back byte for byte. Of those, 47
  are anim and terrain files whose stored text keeps tabs after an element's text, before its
  children, which the XML text drops, and one repeats an attribute, which XML forbids. `check`
  reports such a file; its binary round trip still holds.

## Fonts

`FONTS\fonts3.xml` (UTF-16 with its byte order mark) names each interface font and its typeface
(`aoe3game/uifonts.py`); the typefaces are TrueType files of `FONTS\Fonts.bar` or Windows fonts
(Arial, Courier New).

**Measured** by the Wars of Liberty fonts fix (WoL 1.2.0e, at 1920 x 1080 and 1024 x 768, 2026-11-18):
- for each font of fonts3.xml the engine also makes a fallback in Arial Unicode MS: a letter the
  font lacks is drawn from the fallback (in Arial's style), and one the fallback lacks too as "?"
  (Ș ș Ț ț, which Arial Unicode MS lacks);
- a loose `.ttf` in `FONTS\` is loaded as those of `Fonts.bar` are (the menus, tooltips and titles
  were drawn with fonts that were in no archive and not installed in Windows);
- a font extended under a new family name (`tools/extend_font.py`, every existing glyph and its
  hinting kept) leaves every text without a new letter pixel for pixel as it was.

What that copy's fonts lack (`tools/game_fonts.py survey`): Formal436 BT 112 letters of Latin
Extended-A and Ș ș Ț ț (108 can be built from its parts; ĸ Ŋ ŋ ſ have shapes of their own), Franklin
Gothic Medium and Monotype Corsiva only Ș ș Ț ț. **To verify**: which file wins when one family is
both loose and in `Fonts.bar` (new family names avoid the question). Text with accents inside an XS
string literal fails for another reason: the script tokenizer cuts a string at any byte above 0x7F
(use the string table).

## Protos and strings

- `data\protoy.xml`: `<Unit id=... name=...>` blocks (both quote styles occur), CRLF line ends.
  A mod may ship it without the compiled twin; the engine prefers a `.xmb` that is newer than
  the XML, so a stale one would hide every edit (the deployment refuses to run then).
- New units: id = DBID, a number used by neither (the deployment takes the lowest free one from
  25,000). The entry is a copy of a template unit (the stock `House` by default) with the name,
  numbers, anim file, obstruction, rubble, placement rule and string numbers replaced, and its
  train, tech and command buttons removed.
- `data\stringtabley.xml`: UTF-16 with a byte order mark, `<String _locID='N'>`. New strings go
  before the comment block that closes the language.
- Sizes in game units: ObstructionRadiusX/Z are half sides; decals are full sides. The stock
  house: radius 2.0, decal 6.0, model 4.76 units wide.

## Calibration profile

`tools/art_survey.py --proto ... --profile-out ...` joins every unit with the Building type to
its anim file and finished model, measures the model, and groups the buildings by obstruction
footprint. `aoe3_blender_tools/profiles/buildings.json` is the profile of the target mod
(measurements and stock names only). Its largest class, 8 x 8 units (205 buildings): median
1,102 triangles, 90th percentile 2,221; obstruction 0.91 of the half side; decal 1.12 times the
side; construction stages 4x4; rubble `BuildingRubble4x4`.
