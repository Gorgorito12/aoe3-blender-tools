# Changelog

One version for the Blender add-on and AoE3 Mod Studio: `aoe3_blender_tools/blender_manifest.toml`
says it, the add-on's `bl_info` repeats it and the studio reads it (`tests/test_studio.py` holds the
three together).

## Unreleased

- `tools/make_zamburak.py`: the reload takes 4.0 s (3.0 before). The script keeps its own times and a clock (`V2.CLOCK`) spreads
  them, slowest where he moved fastest; he loads the ball alone, once, and it is the bore's size. Test: `tests/test_make_zamburak.py`.
- `tools/camel_turn.py --stand`: the camels' turn on their feet before they lie down (the aim file's `STND` section, its
  last: `TURN`'s layout with a body and no gunner), checked at 45, 90, 135 and 180 degrees each way, and the whole arrival
  baked for the preview. Both camels lie down in 4.0 s (5.33 and 6.67 before): the way down takes 2.4 s, and the men's
  gestures overlap it (`off_at` and `length` of the gatling's `deploy`, the beat table `V2.B` of the zamburak). Tests:
  `tests/test_camel_turn.py`, `tests/test_gun_camel.py`.
- `tools/make_gun_camel.py` and `tools/make_zamburak.py`, a second look at both camels. The camel lies down and
  gets up its own way (`Camel.lie_down`, `Camel.get_up`: on its front knees first, then the rump), its hooves where
  the standing clips have them, in place of the bighorn sheep's clips; lying, its rump and thighs are on the ground
  and its tail, which was skinned to the pelvis and never moved, has its own bone and hangs from it (`hung_tail`).
  Lying, it is alive (`LIFE`): an idle of 8 s in which it chews, breathes and looks about, three bored ones (it looks
  at its gunner, lays its chin on the ground, shakes off flies) and a start at each shot. Killed lying down it falls
  on its side (`Camel.fall_over`). The gatling has a bored and a cheer clip in both variants, mounted and on foot; its gunner
  holds the gun's own crank all round the arc, so the dropped crank, the slanted shaft and the traverse bar are no
  longer made (`--handles` still builds them). The zamburak's rider moves in the bored clips, his cheers start and
  end in the idle's pose, his hands no longer cross from clip to clip, and the linstock of the dead model lies on
  the ground instead of hanging in the air. Leaning a rider no longer swings his legs, whose bones hang from his
  spine. Clips of one name go in one `<anim>`: the game keeps only the last of several, so the zamburak showed one of
  its three bored clips and one of its four cheers. Tests: `tests/test_gun_camel.py` (`LyingDown`),
  `tests/test_make_zamburak.py`.
- `tools/hc_scene.py`: a home city of the game put together in Blender and seen from its own cameras (`aoe3game/cam.py`), with
  the faces no camera sees. `tools/make_hc_monuments.py`: five buildings of Madrid for a home city (`core/monuments.py`),
  three other looks of them, and what shines on each (`_sheen.png`).
  Both are used from the command line.
- The studio is optional: a new script or operator no longer needs its form there. What the studio has stays.
- `aoe3game/gr2_scene.py`: static models of several materials with the light baked in their vertices, as the pieces of
  the game's home cities are, the clip that rocks one of them, and the split of a scene into models the game can keep
  in memory (`spread`, `drawers`; `docs/game-formats.md`, "The pieces of a home city"). `gr2_mesh` reads indices over
  32,767. Test: `tests/test_gr2_scene.py`.
- `tools/make_filled_decals.py` (a form in Art utilities): the filled version of the game's selection pictures
  (circle, oval, star), in the original's size, format and line. Test: `tests/test_filled_decals.py`.
- `check_anim`'s `stretch` (`aoe3game/skin_stretch.py`): a small piece of a human figure's skin torn away
  from the rest, as a vertex on the wrong bone is; its limit is measured on 8,311 of the original game's
  clips (`docs/animation-rules.md`, "Torn skin"). `tools/check_skin.py --poses [--sheet]` asks the same of a
  model in eight test poses, before it has a clip. Tests: `tests/test_check_anim.py`.
- `scripts/bake_detail.py` (`core/detail.py`, a form in Textures and units): the colour and the relief of a
  scan or a sculpture laid on a clean low-poly mesh, which is only read; what is out of reach is counted and
  marked, and the light of the photographs evened. `scripts/mesh_to_game.py --normal-png` takes the relief.
  `docs/external-meshes.md` has the steps from photographs to the game. Test: `tests/test_bake_detail.py`.
- `tools/reference_sheet.py` (a form in Art utilities): a model beside its reference pictures from the front,
  the side and behind, the outlines laid on each other and the differences in numbers. Test:
  `tests/test_reference_sheet.py`.
- `tools/plasencia_unit.py` (a form in Art utilities): for a field gun on a flat rig (a gunner, a mule and a
  gun whose bones all hang from the root), the stock falconet's death, bored and cheer carried onto it, each
  body kept on the ground through the death, and the change of mode written again with the mule at its full
  size. `gr2_anim.animation_file` takes a scale per key. Test: `tests/test_plasencia.py`.
- `tools/plasencia_unit.py --moves --mule`: the same gun's own clips, written as what the gunner does (the shot
  with its lanyard, the reload, the march behind the trail, start and stop, rest and cheer) and the mule that
  tows it with a trail that bends at the hitch. `tools/plasencia_wear.py` (a form in Art utilities) wears the
  metal of its textures. Tests: `tests/test_plasencia_*.py`.
- `tools/swap_rigid_part.py`: a rigid mesh of a model (a hat, a prop on one bone) replaced by another, its
  name, bone and material kept. Test: `tests/test_swap_rigid_part.py`.
- `tools/boomerang_unit.py` and `tools/boomerang_catch.py` (forms in Art utilities): for a thrown weapon that
  comes back, the projectile's centred model and its spin, the clips that empty the hand from the release to
  the catch, and a reload clip in which the thrower steps out and catches it. Test: `tests/test_boomerang.py`.
- `tools/shoulder_launcher_unit.py`: for a rocket launcher that stood on its tripod all
  the time, a gunner who carries it on his shoulder and fires it from there, its two front legs on the ground: the stock
  Abus gunner's clips put on his skeleton, with the hands and feet solved again, and a march, a rest with the tube
  upright beside him, a shot, a reload and a cheer of its own. He has one mode. Test:
  `tests/test_shoulder_launcher.py`.
- `tools/armoured_cannon_unit.py`: a cannon welded in one mesh gets a barrel that recoils
  into its turret, and a carriage cut at the front axle: the bed, the front wheels and two new shafts turn with the
  horse, and the rest follows. The horse never leaves it: to fire, it steps aside with the front axle (its own clips,
  hooves planted) and only the turret goes round. In the fall the shafts drop with the horse. Test:
  `tests/test_armoured_cannon.py`.
- `gr2_parts` reads the triangles of a model whose indices are 32-bit too, as `gr2_mesh` does.
- `tools/add_attachpoints.py`: attach points (bones no vertex is bound to) added to a copy of a game model, such as a
  wagon's muzzles for a broadside. In the studio as Add attach points. The studio forms of Icon maker have their
  help texts.
- `lora_eval.py --icons` measures icons at 128 px inside the frame, in 16 px squares with their dark ground: the old
  measure found nothing to measure in most icons and called that a match.
- `lora_dataset.py --descriptions <json>`: icons captioned with what a person saw in them, in place of the words of
  their file names.
- `tools/icon_maker.py`: icons with a LoRA of the game's icons, several tries each, a real frame of the installed
  game pasted on and a local page to pick the best. In the studio as Icon maker; Blind test takes icons.
- `airepaint.repaint(wear=)`, `ai_sweep.py --wear` and Wear in the panel's LoRA row: grain and duller colour after
  the sharpening (`weathered`); 0.15 made a LoRA of the original game's buildings pass for it more often.
  `blind_test.py --only icons`.
- A LoRA of the original game's hand: `tools/lora_dataset.py --origin stock` (256 px textures too, only
  from the five installed archives, with a fixed benchmark kept apart), `tools/train_lora.py --trainer`
  (ai-toolkit, every version kept), `tools/lora_eval.py`, `tools/blind_test.py`, the same for icons
  (`--categories icons`, `lora_eval.py --icons`),
  `tools/stock_textures.py` and `tools/ai_sweep.py --lora`, with their forms in the studio
  (`docs/texture-maker.md`). Test: `tests/test_lora.py`.
- `airepaint.repaint` takes the size its tiles are painted at and a sharpening (`long`, `sharpen`; the
  panel's LoRA row and `tools/ai_sweep.py --draw --crisp`): a LoRA trained at 512 px paints at the
  game's scale at 512, and the original's textures were sharpened after they were reduced. Without
  them the repaint is what it was.
- A LoRA's captions say what the piece itself is like, from its pixels: rough or smooth, vivid or muted
  colours (`lora_dataset.state`), and for an icon what is behind the drawing (`lora_dataset.ground`);
  `lora_eval.py` asks for the same words the original would be captioned with.
- `tools/make_leather_cannon.py` and `tools/leather_cannon_unit.py` (forms in Art utilities): a leather
  cannon (wooden bore wrapped in rawhide strips, makeshift flat wooden board wheels with a protruding wooden
  axle, lashed light carriage and rear handspike) as look-dev previews and as a complete game unit adapted
  to the falconet's skeleton (limber haul by the handspike, upright one-hand `bombard_walk` with rammer in
  the left hand, bore-aligned `reload`, `unlimber`/`limber` transitions, and breaking deaths). Test:
  `tests/test_leather_cannon.py`.
- Fix: Import a Game Model, the studio's model viewer and every tool reading a model with `gr2_mesh.read`
  brought raw 3ds Max exports (`ArtToolInfo` "3D Studio MAX": right +X, up +Z, back -Y; over a third of a mod's own
  models, and the stock game's riders, hats and a few buildings) in inside out. The reader turned every file's
  triangles over; it now does so only when the change to Blender's axes mirrors (`gr2_mesh.mirrors`), which
  is what the game does: granny2.dll's `GrannyTransformFile` with `GrannyReorderTriangleIndices`, measured in
  age3y.exe and granny2.dll (`docs/game-formats.md`, "Winding"). `ESPostExport` files read as before, and the
  numpy previews and Workbench sheets, which draw both sides, look the same. Test:
  `tests/test_game_formats.py` (a mirrored and a non-mirrored file).
- Three checks from ideas of [blender-skills](https://github.com/el4cteo/blender-skills) (MIT; reimplemented):
  `check_anim`'s `loop` also judges the seam's speed (a kink or a dip across the seam, on linear curves;
  its frames on the risk sheet); `tools/check_skin.py` (`aoe3game/skin_check.py`, a form in Art utilities)
  checks a model's skin and skeleton (unweighted vertices, more than four bones, byte weights not adding up
  to 255, the bone budget of `profiles/models.json`, one root, bones of no size; ok, found or not checked);
  a model made elsewhere (`scripts/mesh_to_game.py`, the studio's Your own model) is also checked for
  triangles back to back, closed parts inside out and faces wound against their neighbours
  (`core/checks.surface`). Tests: `tests/test_check_anim.py`, `tests/test_skin_check.py`,
  `tests/test_meshfile.py`.
- `docs/blender-5-api-notes.md`: what changed in Blender's Python API from 4.x to 5.2, from blender-skills
  (MIT, `LICENSES/MIT-blender-skills.txt`), its code blocks run on our version by `tests/run_tests.py`.
- `tools/make_ui_templates.py` (two forms in Art utilities): Photoshop templates of the in-game interface's
  textures, for artists to restyle the interface per culture, and the way back. `templates` writes one `.psd` per
  texture of 65 px or more (`--all`: the small ones too; the README lists those left out) (the original hidden and locked; one layer per piece named in plain words with its number and gadget; a
  hidden Guides group with outlines, names, unused areas hatched and stretched pieces marked; Photoshop guides at the
  pieces' edges), a reference sheet, the map as JSON and a README for artists. `build` turns the filled `.psd`, an
  exported PNG or a whole `.ddt` recoloured elsewhere into `<texture>_<suffix>.ddt` in the original's format, with checks. New: `aoe3game/uiatlas.py` (the
  interface's textures as pieces; the visibility rules `ui_preview.py` draws with, moved there unchanged),
  `aoe3game/psd.py` (a minimal PSD writer and reader, pure Python and numpy), `ddt.write_like` (new pixels in an
  original's format; `panel_rows.encode_like` uses it). Test: `tests/test_make_ui_templates.py`.
- `docs/animation-rules.md`: how a unit's animations are made and reviewed: a beat list of every clip
  approved first (where every object comes from and goes to, anything removed on its own line), automatic
  checks before any preview, a fixed preview format (4 sides x 2 heights, a close GIF, the risk frames)
  with a checklist, and the in-game frames after. `tools/check_anim.py` (`aoe3game/anim_check.py`, a form
  in Art utilities) runs the checks: head and neck turns, reversed elbows and knees, snapping bones, feet
  that slide or sink, grips, mounted parts, props that pop or end in the wrong place, interpenetration,
  lengths, loop seams, floating parts at the end of a death, and clips or motions removed without saying
  so; exits 1 when one fails. Test: `tests/test_check_anim.py`.
- `tools/make_pray.py` (`aoe3game/gr2_pose.py`, a form in Art utilities): three praying animations for the
  villagers (kneeling with joined hands, standing with the sign of the cross, bowing down to the ground),
  each an entry from the idle, a seamless loop and an exit, for the male and the female villager, made
  from key poses with two-bone IK; checked for seams, foot sliding, the ground and hands inside the body,
  and through the game's granny2.dll; review sheet and GIFs. `make_dismount.py`'s pose helpers moved to
  `gr2_pose.py`. Test: `tests/test_make_pray.py`.
- `tools/panel_rows.py` (a form in Art utilities): a resource panel's painted rows re-laid in the interface textures, with new rows that carry an icon of your own (a new resource row), from a JSON spec; only the panel's DXT blocks are encoded again. `tools/draw_praying_hands.py`: a praying hands icon as a PNG. Test: `tests/test_panel_rows.py`.
- Studio forms in Art utilities for `tools/make_type_icon.py`, `tools/import_icon.py`,
  `tools/make_command_icon.py` and `tools/dmg_bones.py`, which had none (`tests/test_studio.py` failed on
  them).
- `tools/dmg_bones.py`: the damage templates whose parts name a bone the model using them lacks, or one its
  anim file does not define with `<definebone>` (the game then reloads the model while units still draw it
  and can crash), from the loose files and the `art\*.bar` archives, buildings' `<simskeleton>` included;
  `--fix <folder>` writes copies of the anim files with the missing `<definebone>` lines (a loose `.xml`
  edited as text, an archived one as a loose `.xml.xmb`), never in the game folder. Test:
  `tests/test_dmg_bones.py`.
- `tools/fit_borrowed.py` (`aoe3game/gr2_fit.py`, a form in Art utilities): a model fitted in place to a
  borrowed damage template or animation: debris meshes renamed on export get the template part's name, and
  bones take a reference model's rest frames, so a borrowed collapse animation places every piece as on the
  reference. Test: `tests/test_gr2_fit.py`.
- `tools/make_dismount.py` (`aoe3game/gr2_anim.py`, a form in Art utilities): dismount and mount
  animations for a cavalry unit whose rider hangs on its horse, the rider's animations on foot made from
  the infantry's, the horse kept beside him or hidden under the ground with the rider on the unit's centre,
  the melee on foot only when asked, test animations for heal and build, contact and review sheets.
  `gr2_anim.py` reads, poses and writes animations (tracks sorted by name, as the runtime looks them up).
  Test: `tests/test_gr2_anim.py`.
- `tools/make_type_icon.py`: unit type icons in a painted style (two infantrymen in shakos, a winged
  arrow, a winged bullet as the alternative), 32x32 BGRA under their game paths. `tools/import_icon.py`:
  an icon drawn elsewhere (a PNG) into a game icon `.ddt`, widened for panels that squeeze square icons
  (`--aspect`), reduced by area averaging, recoloured by region (`--tint`), narrowed between its sides
  (`--sides`). `tools/make_stat_icon.py --aspect`. Tests: `tests/test_import_icon.py`,
  `tests/test_stat_icons.py`.
- `tools/make_rings.py`: veterancy rank marks as soutache knots centred on the hit point bar, or from
  drawn images (`--rank-shapes`); marker icons cut from a drawn sheet (`--icon-sheet`) with new markers
  (ship, xp, oil); range rings as flat meshes in the owner's colour (`--range-particles` keeps the
  particle rings). `tools/make_aura_rings.py` (a form in Art utilities): the game's own aura ring
  recoloured per ring colour, with anti-rings for negative effects; its output derives from the game's
  art and stays out of public repositories.
- `tools/make_rings.py`: range rings for attacks that reach only ships, `range_<metres>_ships` (the same line in 48
  dashes), and fills, `rangefill_<metres>_p<player>`: a disc under the ring on the game's `alphablend` shader, clear at
  the centre and rising to 30-38 % at the edge, one texture per player colour (that shader has no player colour).
  `--no-range-fills` and `--no-ship-rings` leave them out.
- `aoe3game.gr2_write.static_model`: `colour_effect`, the effect of a player-coloured material (the units' shader by
  default).
- `tools/make_rings.py`: range rings without the white edges, the whole line in the owner's colour like a selection
  circle, and thinner (0.5 m, +0.008 m per metre of radius). Their flat bump map had a shine of 128 in its red channel
  and a normal tilted along the ring in its alpha: the sun's shine added white and the colour looked pale. It is now
  flat with no shine (R 0, A 128, as the game's own flat bump).
- `tools/make_rings.py`: range rings at their true size. The game draws a flat particle `<scale>` metres wide in all,
  not twice that, so every `range_<metres>` ring showed half its radius (measured in game: the 12 m ring at 6 m).
  `range_scale` writes twice the old scale (the textures are unchanged); after the fix the 4, 12 and 30 m rings pass
  between markers just inside and outside their radius. The aura rings and icons, sized by eye in game, keep their
  files; their comments now call the number the particle's scale (a unit's ring is 2.2 m across).
- `tools/make_rings.py`: range rings up to 100 m (18, 22, 26, 28, 32, 36, 40, 45, 50, 60, 70, 80 and 100 added; the
  line widens a little on the large ones), and the markers' floating icons redrawn as cartoons by the new
  `tools/cartoon_icons.py` (shapes as signed distances, flat colours, a light tone per part, a thick dark outline):
  a pickaxe over a nugget for gold, an axe for wood, a leg of meat for food, and `aura_hunt`, `aura_berry`,
  `aura_farm`, `aura_fish` with a bow, berries, an ear of wheat and a fish; 128-texel BGRA so the colours stay flat.

- `tools/make_command_icon.py`: command button icons in the style of Wars of Liberty's own on / off buttons
  (64x64 BGRA, a mottled blue frame, a green tick for "on", a red tint and cross for "off"), drawn from
  code; the first glyph, `autoscout`, a map half explored with a dotted route and a spyglass, for the
  auto scout buttons. Test: `tests/test_command_icons.py`.
- **A unit's animations on another model** (`tools/retarget_anims.py`, a form in Art utilities;
  `aoe3game/gr2_retarget.py`): the game plays an animation on a model only through a track group named
  after the model (measured in its code), so the Aztec Macehualtin's slinger animations (`bone_master`)
  do nothing on a standard infantry model (`Bip01`). The tool puts each clip on the target's skeleton,
  writes it with its tag file, the anim file blocks to paste and a review sheet; recipes for a Wars of
  Liberty light infantry model and the game's native rifleman. `aoe3game/gr2_anim.py` comes from the
  dismount work (unchanged).

- **A copy's fonts** (`tools/game_fonts.py`, two forms in Art utilities): which letters each typeface of
  `fonts3.xml` lacks, and every font with a file extended at once (`extend_font.py`) under a new family
  name, with `fonts3.xml` pointed at them, ready to deploy to the test copy and undo. What the Wars of
  Liberty fonts fix did by hand, for any mod: on a WoL copy it gives the same 108 + 4 + 4 letters and 113
  changed entries. The game interface screen finds loose fonts of `FONTS\` first, so it draws with
  them; deploying a folder accepts `FONTS` beside `data` and `art`.

- `aoe3game/gr2_edit.py`: a model's whole tree copied and written again (all 16,294 models of a
  WoL copy's cache come back with the same tree and a valid CRC), the start of a unit transplant.
  `tools/gr2_check.py` (a form in Art utilities): the game's own granny2.dll reads a model and its
  rewrite, beside the studio's reader (the helper's new `info` verb); alike on 400 of 400.

- `aoe3game/gr2_skin.py`: a unit's skeleton with its rotations followed (every bone's local, world
  and bind frame), four bones and weights a vertex, skinning to a pose. The model reader places
  the bones with it (they were placed by their positions alone). Measured: a unit's rest pose is
  its bind pose in 96.9 % of the skinned models (`docs/game-formats.md` said otherwise).
- Import a Game Model (Blender): a unit comes in with an Armature (its bones where the game has
  them), a vertex group per bone with its weights and an Armature modifier, so posing a bone moves
  the mesh as the game does; each bone keeps its frame in the file (`aoe3_frame`).

- **Your own model** (`scripts/mesh_to_game.py`, a studio screen and form): a static `.obj`, `.glb`
  or `.gltf` as a game building or prop without Blender: read (`core/objio.py`, `core/glbio.py`),
  sized in metres or game units, set on the ground, checked, seen in 3D beside a person, exported
  by the same bundle writer.

- `tools/recolor_textures.py` (and its studio form, Textures and units): recolours textures in OKLCH,
  only the hues you choose, keeping each file's header, alpha and mip levels, and reports CIEDE2000 to the
  player colours before and after. Made for a terrain whose red hid player 2.

## 0.3.0 (2026-11-17)

**AoE3 Mod Studio** (`studio/`, `docs/studio.md`): every tool of the repository in one window, in
English and Spanish, for modders who use neither Blender nor a terminal.

- Buildings: a form drawn from `core/schema.py`, the model in 3D as it changes, its texture, the
  triangle budget, the technical sheet, the add-on's checks (`scripts/check.py`), prop sets, the AI
  repaint region by region, exports, deployment to a test copy and undo.
- Screens made for their task: repaint a unit by its UV islands, design a civ flag set, make
  tileable textures from photographs, compose a settlement and write its grouping, a survey's
  results as a sortable table, look inside `.ddt`, `.gr2`, `.xmb` and `.bar` files.
- Every command-line tool as a form with its live log, every option with its help in both
  languages; a trial before any change in place.
- **Game interface**: the in-game HUD of a game copy drawn as the game draws it (normal or
  minimised, any screen size, culture and moment), each gadget with everything it points to, and
  a unit of the copy to fill the panels with: what it shows, and what exists but it does not show,
  with why (the game's rows and the UHC DLL's 30 items); edited by dragging and in its properties,
  with undo, the changes, a check and saving into the work folder; design tools (arrange, snap,
  grid, colour, font and texture pickers) and a DLL row added with one click; deployed to the test
  copy and undone (`tools/game_deploy.py --files`).
- Without Blender: the checks (the same findings as Blender's on every preset), and an
  experimental game export (`scripts/game_export_noblender.py`) to be seen in game before it
  replaces Blender's.
- A program without Python (`tools/build_app.py`), which uses an installed Blender for the exports.
- The rule that every new function reaches the studio, held by its tests (`studio/coverage.py`).

The add-on:

- `core/schema.py`: every `BuildingParams` field described for forms (held to the panel).
- `core/gamemesh.py`: the game mesh without Blender (as Blender's in 100 of 102 cases).
- `scripts/generate.py` and `scripts/game_export.py --params`: any building, not only a preset;
  `game_export.py --texture-png`: a texture made elsewhere in place of the painted one.
- `tools/fix_bone_scale.py`, `fix_hitpointbar_tags.py` and `make_icons.py --install` refuse a
  Steam library.

## 0.2.0

The add-on and the tools before the studio: the generators (neoclassical, colonial, timber,
African, props), the game formats and the deployment to a test copy, the surveys, the AI repaint and
texture maker, the unit retexturing, the art utilities.
