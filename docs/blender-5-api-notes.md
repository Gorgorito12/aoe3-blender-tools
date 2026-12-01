# Blender 5 API notes

What changed in Blender's Python API from 4.x to 5.2, for code and agents whose memory or tutorials
are older: this repository runs on the `bpy` 5.2.3 module and on the installed Blender 5.2.

**Source.** The tables and the patterns below are taken, trimmed to what holds for 5.2.3, from
[el4cteo/blender-skills](https://github.com/el4cteo/blender-skills) (`skills/blender-core/references/api-changes-5x.md`
and `bpy-patterns.md`), MIT, Copyright (c) 2026 EL4CTEO: the licence is in
[`LICENSES/MIT-blender-skills.txt`](../LICENSES/MIT-blender-skills.txt). Their 5.3 section is left out
(5.3 is not our version). The idea of three of our checks comes from the same repository too: the
loop seam's speed (`anim_check.py`, `loop`), the skin and skeleton check (`tools/check_skin.py`) and the
mesh checks of a model made elsewhere (`core/checks.surface`); their code is our own.

`tests/run_tests.py` (`the_blender_5_notes_run`) runs every Python block of this page, each in a fresh
factory scene, on the `bpy` module and in the installed Blender: a block that stops working on our
version fails the suite.

Our own rules still apply over these: `import bpy` before `bmesh` or `mathutils`; no file named like a
standard module beside a script that imports `bpy`; the add-on uses numpy and the standard library only.

## Changes 4.x to 5.2 (old -> new, the version that changed it)

### Core and properties

| Old | New |
|---|---|
| `scene["cycles"]`, dict access to `bpy.props` values | attribute access only; ID properties and RNA properties are separate (5.0) |
| `bpy.props` `get` without `set` for read-only | `options={'READ_ONLY'}`; `set` without `get` is an error (5.0) |
| `get_transform` / `set_transform` | new property callbacks that keep the default storage (5.0) |
| user site-packages loaded automatically | no longer loaded by default (5.1) |
| Python 3.11 | Python 3.13 (5.1) |
| none | `bpy.data.all_ids` iterates over every ID (5.2) |
| none | `gpu.init()` needed for `gpu` in `--background` (5.2) |
| IDProperty nesting unlimited | capped at 1024 levels (5.2) |
| mathutils float64 buffers | float32 buffers; numpy views are not contiguous (5.0) |

### Mesh and modelling

| Old | New |
|---|---|
| `mesh.use_auto_smooth`, `auto_smooth_angle` | removed (4.1): `bpy.ops.object.shade_smooth_by_angle(angle=...)` or the "Smooth by Angle" modifier asset (`shade_auto_smooth`) |
| `mesh.calc_normals_split()`, `loop.normal` | `mesh.corner_normals` (read only), `mesh.normals_domain` (4.1) |
| custom normals need auto smooth | they work directly: `mesh.normals_split_custom_set(...)` (4.1) |
| face maps | removed: a boolean face attribute (4.0) |
| Boolean solver `FAST` | `FLOAT`; solvers `EXACT` (default), `FLOAT`, `MANIFOLD` (4.5+) (5.0) |
| per-UV-map selection, `BMLoopUV.select*` | shared `.uv_select_*` attributes; `bm.uv_select_flush()` and the like (5.0) |
| UV pin creates its attribute | use the `*_ensure()` functions (5.0) |
| `brush.sculpt_tool` | `brush.sculpt_brush_type` (5.0); brushes are assets (4.3) |
| `tool_settings.unified_paint_settings` | `tool_settings.sculpt.unified_paint_settings`, per mode (5.0) |
| radial symmetry on the tool settings | `mesh.radial_symmetry` (5.0) |
| `brush.use_airbrush`, `use_anchor`, `use_space`... | the `brush.stroke_method` enum (5.1) |
| `brush.use_automasking_*`, `automasking_*` | `brush.mesh_automasking_settings.*` (5.2) |

### Nodes

| Old | New |
|---|---|
| `ng.inputs.new()` / `ng.outputs.new()` | `ng.interface.new_socket(name, in_out='INPUT', socket_type='NodeSocketFloat')` (4.0) |
| `mod["Socket_2"] = 1.0`, `mod["Socket_2_use_attribute"]` | `mod.properties.inputs.Socket_2.value = 1.0`; `.type = "ATTRIBUTE"`; `.attribute_name` (5.2); `getattr(mod.properties.inputs, sock.identifier)` |
| Compare / Random Value socket identifiers | changed (5.2): look them up by name, not identifier |
| `scene.node_tree`, `scene.use_nodes = True` | `scene.compositing_node_group = bpy.data.node_groups.new(n, "CompositorNodeTree")` (5.0) |
| `material.use_nodes = True` | deprecated (5.0): a new material already has a Principled BSDF and an output; the same for `world.use_nodes` |
| File Output `base_path`, `file_slots`, `layer_slots` | `directory`, `file_name`, `file_output_items` (5.0) |
| `CompositorNodeGamma`, `...MixRGB` and others | the shader nodes (`ShaderNodeGamma`, `ShaderNodeMix`) (5.0) |
| colour node output "RGBA" | "Color" (5.0) |
| Principled `Subsurface`, `Specular`, `Transmission`, `Coat`/`Clearcoat`, `Sheen`, `Emission` | `Subsurface Weight`, `Specular IOR Level`, `Transmission Weight`, `Coat Weight`, `Sheen Weight`, `Emission Color` (4.0) |
| none | Principled `Thin Wall` input (5.2); `Diffuse Roughness`, `Thin Film Thickness/IOR` (4.2 to 4.3) |
| `SpaceNodeEditor.geometry_nodes_type` | `node_tree_sub_type` (5.0) |
| Point Density texture node | removed (5.0) |

### Materials and rendering

| Old | New |
|---|---|
| engine `BLENDER_EEVEE_NEXT` (4.2 to 4.5) | `BLENDER_EEVEE` (5.0) |
| `material.blend_method`, `shadow_method` | `material.surface_render_method` = `DITHERED` / `BLENDED`; `shadow_method` removed (4.2): `visible_shadow` on the object. In 5.2.3 `blend_method` is still there, marked deprecated (checked below) |
| `scene.eevee.use_gtao`, `gtao_distance` | removed; `view_layer.eevee.ambient_occlusion_distance` (5.0) |
| render pass names `DiffCol`, `Z`... | `Diffuse Color`, `Depth`... (5.0) |
| `image_settings.file_format = "FFMPEG"` alone | set `image_settings.media_type` (`IMAGE`, `MULTI_LAYER_IMAGE`, `VIDEO`) **before** `file_format` (5.0) |
| Filmic by default | AgX by default (4.0); views Standard, AgX, Khronos PBR Neutral, ACES 1.3/2.0, Filmic... |
| none | Cycles texture cache: `scene.render.use_texture_cache`, `use_auto_generate_texture_cache` (.tx) (5.2) |
| `bgl`, `Image.bindcode`, GLSL-source shaders | the `gpu` module, `gpu.texture.from_image()` (5.0) |

### Animation and rigging

| Old | New |
|---|---|
| `action.fcurves`, `action.groups`, `action.id_root` | slotted, layered actions: `cb = anim_utils.action_ensure_channelbag_for_slot(action, slot)`, then `cb.fcurves.new/ensure/find`, `cb.groups`; `slot.target_id_type` (removed in 5.0; slots since 4.4) |
| `fcurves.new(path, index, action_group)` | `cb.fcurves.new(path, index=0, group_name="")` |
| assigning `animation_data.action` was enough | also set or check `animation_data.action_slot` (picked on assignment when one suits) |
| `ANIM_OT_convert_legacy_action` | removed: every action is layered (5.1) |
| `armature.layers`, `bone.layers`, bone groups | bone collections: `arm.collections.new("FK")`, `bcoll.assign(bone)`, `bone.color.palette`, `pose_bone.color` (4.0) |
| `bone.select`, `select_head` / `select_tail` | removed from Bone: `pose_bone.select` / `edit_bone.select*` (5.0) |
| `context.space_data.action` | removed (5.0) |

### Add-ons, interface and the rest

| Old | New |
|---|---|
| `bl_info` dict add-on | an extension with `blender_manifest.toml` (4.2); legacy add-ons still load (this add-on has both) |
| `UILayout.template_list(columns=)` | no effect (deprecated in 5.1) |
| `UIList.layout_type = "GRID"` | removed (5.0) |
| `AssetHandle`, `context.active_file` (asset shelf) | `AssetRepresentation`, `context.asset` (5.0) |
| `GPencilStroke`, `scene.grease_pencil` (annotations) | `AnnotationStroke`, `scene.annotation` (5.0) |
| `GreasePencilv3`, `bpy.data.grease_pencils_v3` | `GreasePencil`, `bpy.data.grease_pencils` (5.0) |
| VSE `frame_final_start/end/duration` | `left_handle`, `right_handle`, `duration` (5.1; the old names deprecated) |
| VSE uses `context.scene` | `context.sequencer_scene` (5.0) |
| USD export `export_textures`, `visible_objects_only` | removed (5.0) |
| `PreferencesFilePaths.active_asset_library` index equals the `asset_libraries` index | offset: the list starts with "All Libraries", "Essentials" (5.2) |
| log output format | changed (5.0): do not parse the render progress with a regular expression |

When something is missing, `dir(obj)`, `T.bl_rna.properties.keys()`, `T.bl_rna.functions.keys()` or
`op.get_rna_type().properties` show what is there faster than the documentation.

## Checked here

A few rows of the tables, asserted on our version (our own block):

```python
import bpy
assert bpy.app.version[:2] == (5, 2), bpy.app.version
assert hasattr(bpy.data, "all_ids")
me = bpy.data.meshes.new("Notes")
me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
assert not hasattr(me, "use_auto_smooth") and len(me.corner_normals) == 3
assert "BLENDER_EEVEE" in {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
mat = bpy.data.materials.new("Notes")
assert any(n.type == "BSDF_PRINCIPLED" for n in mat.node_tree.nodes)
assert "Emission Color" in next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs
props = mat.bl_rna.properties
assert "surface_render_method" in props and "shadow_method" not in props
assert "Deprecated" in props["blend_method"].description         # still there in 5.2.3, deprecated
assert "fcurves" not in bpy.types.Action.bl_rna.properties.keys()
assert "collections" in bpy.types.Armature.bl_rna.properties.keys()
assert "select" not in bpy.types.Bone.bl_rna.properties.keys()
```

## Patterns (each block runs on its own)

### A mesh from data (the fastest, no operators)

```python
import bpy
verts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
me = bpy.data.meshes.new("Quad")
me.from_pydata(verts, [], [(0, 1, 2, 3)])
me.validate(); me.update()
ob = bpy.data.objects.new("Quad", me)
bpy.context.scene.collection.objects.link(ob)
```

### A bmesh edit in object mode, written back

```python
import bpy, bmesh
me = bpy.data.meshes.new("BM"); ob = bpy.data.objects.new("BM", me)
bpy.context.scene.collection.objects.link(ob)
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.05, segments=2, affect="EDGES", profile=0.5)
bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
bm.to_mesh(me); bm.free()
```

In edit mode use `bm = bmesh.from_edit_mesh(me)` ... `bmesh.update_edit_mesh(me)` and do not free it.

### numpy bulk read and write (far faster than Python loops)

```python
import bpy, numpy as np
me = bpy.data.meshes.new("NP"); me.from_pydata([(0,0,0),(1,0,0),(0,1,0)], [], [(0,1,2)])
co = np.empty(len(me.vertices) * 3, dtype=np.float32)
me.vertices.foreach_get("co", co)
co = co.reshape(-1, 3); co[:, 2] += 0.5
me.vertices.foreach_set("co", co.ravel()); me.update()
```

### Generic attributes (float, int, bool, colour on any domain)

```python
import bpy
me = bpy.data.meshes.new("Attr"); me.from_pydata([(0,0,0),(1,0,0),(0,1,0)], [], [(0,1,2)])
a = me.attributes.get("mask") or me.attributes.new("mask", "FLOAT", "POINT")
a.data.foreach_set("value", [0.0, 0.5, 1.0])
col = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
me.color_attributes.active_color = col
```

### An operator with a context override (works headless)

```python
import bpy
me = bpy.data.meshes.new("Ov"); me.from_pydata([(0,0,0),(1,0,0),(0,1,0)], [], [(0,1,2)])
ob = bpy.data.objects.new("Ov", me); bpy.context.scene.collection.objects.link(ob)
ob.modifiers.new("Weld", "WELD")
with bpy.context.temp_override(object=ob, active_object=ob, selected_objects=[ob],
                               selected_editable_objects=[ob]):
    assert bpy.ops.object.modifier_apply(modifier="Weld") == {"FINISHED"}
```

### The evaluated mesh (modifiers applied) without changing the object

```python
import bpy
me = bpy.data.meshes.new("Ev"); me.from_pydata([(0,0,0),(1,0,0),(0,1,0)], [], [(0,1,2)])
ob = bpy.data.objects.new("Ev", me); bpy.context.scene.collection.objects.link(ob)
ob.modifiers.new("Sub", "SUBSURF").levels = 2
dg = bpy.context.evaluated_depsgraph_get()
eo = ob.evaluated_get(dg); tmp = eo.to_mesh()
n_faces = len(tmp.polygons)
eo.to_mesh_clear()
baked = bpy.data.meshes.new_from_object(eo)  # a lasting copy, if one is needed
```

### Materials: nodes found by type, a texture linked

```python
import bpy
mat = bpy.data.materials.new("M")            # already has a Principled BSDF and an output (5.0+)
nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.new("Base", 64, 64)
tex.image.colorspace_settings.name = "sRGB"   # data maps: "Non-Color"
nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.6
```

### Geometry Nodes modifier inputs (the 5.2 RNA API)

```python
import bpy
ng = bpy.data.node_groups.new("GN", "GeometryNodeTree")
ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
sock = ng.interface.new_socket("Scale", in_out="INPUT", socket_type="NodeSocketFloat")
gi, go = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
ng.links.new(gi.outputs["Geometry"], go.inputs["Geometry"])
me = bpy.data.meshes.new("G"); ob = bpy.data.objects.new("G", me)
bpy.context.scene.collection.objects.link(ob)
mod = ob.modifiers.new("GN", "NODES"); mod.node_group = ng
getattr(mod.properties.inputs, sock.identifier).value = 2.0
```

### Keyframes with slotted actions (5.0+)

```python
import bpy
from bpy_extras import anim_utils
ob = bpy.data.objects.new("Anim", None); bpy.context.scene.collection.objects.link(ob)
act = bpy.data.actions.new("Anim_Move")
ob.animation_data_create(); ob.animation_data.action = act
slot = ob.animation_data.action_slot or act.slots.new(id_type="OBJECT", name=ob.name)
ob.animation_data.action_slot = slot
cb = anim_utils.action_ensure_channelbag_for_slot(act, slot)
for i in range(3):
    fc = cb.fcurves.ensure("location", index=i, group_name="Object Transforms")
    fc.keyframe_points.insert(1, 0.0); fc.keyframe_points.insert(24, 2.0 if i == 0 else 0.0)
```

The simple way works too: `ob.keyframe_insert("location", frame=1)` makes the action and its slot.

### Drivers

```python
import bpy
ob = bpy.data.objects.new("Drv", None); bpy.context.scene.collection.objects.link(ob)
ctl = bpy.data.objects.new("Ctl", None); bpy.context.scene.collection.objects.link(ctl)
fc = ob.driver_add("location", 2)
d = fc.driver; d.type = "SCRIPTED"
v = d.variables.new(); v.name = "x"; v.type = "TRANSFORMS"
v.targets[0].id = ctl; v.targets[0].transform_type = "LOC_X"; v.targets[0].transform_space = "LOCAL_SPACE"
d.expression = "x * 0.5"
```

Prefer simple expressions (`var`, `x*0.5`, `max(a,b)`), which run without Python auto-execution; use
`d.type = "SUM"` or `"AVERAGE"` when they will do.

### Append or link from another .blend

```python
import bpy, os, tempfile
src = os.path.join(tempfile.gettempdir(), "bas_lib.blend")
bpy.data.materials.new("LibMat").use_fake_user = True
bpy.data.libraries.write(src, {bpy.data.materials["LibMat"]}, fake_user=True)
with bpy.data.libraries.load(src, link=False) as (data_from, data_to):  # link=True to link
    data_to.materials = [n for n in data_from.materials if n == "LibMat"]
```

A linked object needs a library override to be edited: `ob.override_hierarchy_create(scene, view_layer)`.

### Collections and safe names

```python
import bpy
def ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    parent = parent or bpy.context.scene.collection
    if col.name not in parent.children:
        parent.children.link(col)
    return col
ob = bpy.data.objects.new("SM_Crate", None)
ensure_collection("Export").objects.link(ob)
```

### Transforms applied without juggling the selection

```python
import bpy
from mathutils import Matrix
me = bpy.data.meshes.new("T"); me.from_pydata([(0,0,0),(1,0,0),(0,1,0)], [], [(0,1,2)])
ob = bpy.data.objects.new("T", me); bpy.context.scene.collection.objects.link(ob)
ob.scale = (2, 2, 2); ob.rotation_euler = (0, 0, 1.0)
bpy.context.view_layer.update()
loc, rot, sca = ob.matrix_basis.decompose()
ob.data.transform(Matrix.LocRotScale(None, rot, sca))   # rotation and scale baked into the mesh
ob.matrix_basis = Matrix.Translation(loc)
```

For mesh data with several users, call `ob.data = ob.data.copy()` first, or every user is transformed.

### Handlers and timers (live sessions, add-ons)

```python
import bpy
def on_frame(scene, depsgraph=None):
    pass
bpy.app.handlers.frame_change_post.append(on_frame)
bpy.app.handlers.frame_change_post.remove(on_frame)
bpy.app.timers.register(lambda: None, first_interval=0.5)  # return a float to repeat, None to stop
```

### A still rendered headless

```python
import bpy, os, tempfile
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x = sc.render.resolution_y = 64
sc.render.image_settings.media_type = "IMAGE"; sc.render.image_settings.file_format = "PNG"
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam)
cam.location = (0, -5, 0); cam.rotation_euler = (1.5708, 0, 0); sc.camera = cam
sc.render.filepath = os.path.join(tempfile.gettempdir(), "bas_still.png")
bpy.ops.render.render(write_still=True)
```
