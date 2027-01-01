# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the unpainted palace with Blender (Cycles, on the processor, at low priority): clay, a soft sun, the parts that take the
owner's colour in blue, and the square of the fort's obstruction on the ground."""
import ctypes
import math
import os

import bpy
from mathutils import Matrix, Vector

SUN = (-0.50, -0.42, 0.80)                  # the way to the sun, as the game's from its first view
CLAY, OWNER, GROUND, LINE = (0.60, 0.565, 0.51), (0.055, 0.15, 0.55), (0.40, 0.42, 0.345), (0.85, 0.20, 0.05)


def low_priority():
    if os.name == "nt":
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)      # below normal


def material(name, colour, rough=0.9, glow=False, culled=False, picture=None, repeats=False):
    """picture: a PIL image with its alpha cut out; repeats: it goes on beyond its edges."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    n.inputs["Base Color"].default_value = (*colour, 1)
    n.inputs["Roughness"].default_value = rough
    n.inputs["Specular IOR Level"].default_value = 0.15
    if glow:
        n.inputs["Emission Color"].default_value = (*colour, 1)
        n.inputs["Emission Strength"].default_value = 0.6
    if picture:
        t = m.node_tree
        im = bpy.data.images.new(name, *picture.size, alpha=True)
        im.pixels.foreach_set([c / 255 for c in picture.transpose(1).tobytes()])                 # 1: the first row is the lowest
        im.update()
        node = t.nodes.new("ShaderNodeTexImage")
        node.image, node.extension = im, "REPEAT" if repeats else "EXTEND"
        t.links.new(node.outputs["Color"], n.inputs["Base Color"])
        t.links.new(node.outputs["Alpha"], n.inputs["Alpha"])
    if culled:                                                     # as the game: nothing is drawn of a face seen from behind
        t = m.node_tree
        mix, clear, geo = (t.nodes.new(k) for k in ("ShaderNodeMixShader", "ShaderNodeBsdfTransparent", "ShaderNodeNewGeometry"))
        out = next(x for x in t.nodes if x.type == "OUTPUT_MATERIAL")
        t.links.new(geo.outputs["Backfacing"], mix.inputs[0])
        t.links.new(n.outputs[0], mix.inputs[1])
        t.links.new(clear.outputs[0], mix.inputs[2])
        t.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def thing(name, points, faces, mats, slots=None, smooth=None, at=(0, 0, 0), turn=0.0, uv=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, p)) for p in points], [], [tuple(map(int, f)) for f in faces])
    for m in mats:
        me.materials.append(m)
    if slots:
        me.polygons.foreach_set("material_index", slots)
    if smooth:
        me.polygons.foreach_set("use_smooth", smooth)
    if uv:
        me.uv_layers.new(name="uv").data.foreach_set("uv", [c for p in uv for c in p])
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.location = at
    ob.rotation_euler = (0, 0, math.radians(turn))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def put_model(model, at=(0, 0, 0), turn=0.0, culled=False, colours=None, lines=None):
    """The palace; faces of a turned piece share their points, so they are lit as one surface. lines: the picture of a face's own,
    from its part, role and uv (see lines.py)."""
    colours = colours or {}
    names = list(dict.fromkeys((f[1], f[5] == "both") for f in model.faces))
    mats = [material(n, colours.get(n, OWNER if n == "pc" else CLAY), culled=culled and not both) for n, both in names]
    points, faces, slots, smooth, seen, uvs = [], [], [], [], {}, []
    for part, role, pts, tris, uv, tag in model.faces:
        if tag == "back":                                          # two faces in one place would spoil each other's light
            continue
        slot = names.index((role, tag == "both"))
        picture = lines(part, role, uv) if lines else None
        if picture:
            mats.append(material(f"{role} {len(mats)}", CLAY, culled=culled and tag != "both", picture=picture))
            slot = len(mats) - 1
        size = [max(c[i] for c in uv) or 1.0 for i in (0, 1)]
        tag = None if tag == "both" else tag
        ids = []
        for p in pts:
            key = (tag, role, tuple(round(c, 4) for c in p)) if tag else None
            if key is None or key not in seen:
                points.append(p)
                if key:
                    seen[key] = len(points) - 1
                ids.append(len(points) - 1)
            else:
                ids.append(seen[key])
        for t in tris:
            faces.append([ids[i] for i in t])
            slots.append(slot)
            smooth.append(bool(tag))
            uvs += [(uv[i][0] / size[0], uv[i][1] / size[1]) for i in t]
    return thing("palace", points, faces, mats, slots, smooth, at, turn, uvs)


def put_things(things, pictures):
    """What props.place gives, with the game's own textures: {its path: the array that Copy.image gives}."""
    import numpy as np
    from PIL import Image
    mats = {}
    for k, a in pictures.items():
        a = (a[..., :3] * (1 if a.dtype == np.uint8 else 255)).round().clip(0, 255).astype(np.uint8)
        mats[k] = material(k, CLAY, culled=True, picture=Image.fromarray(np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])), rough=.8, repeats=True)
    for name, points, faces, corners, k in things:
        thing(name, points, faces, [mats[k]], uv=[(corners[i][0], 1 - corners[i][1]) for f in faces for i in f])


def put_painted(model, places, pictures, cut=(), at=(0, 0, 0), turn=0.0, culled=True):
    """The castle with its textures: places from atlas.place, pictures two PIL ones, the sheet and that of the roles in `cut`, whose
    alpha is a hole. Culled as the game does, but for the faces drawn from both sides; culled=False shows the undersides, for a view
    from lower than the game's."""
    mats = [material(f"castle {k}", CLAY, culled=culled and k == 0, picture=pictures[k == 2], rough=.8, repeats=True) for k in range(3)]
    points, faces, slots, smooth, seen, uvs = [], [], [], [], {}, []
    for (part, role, pts, tris, _uv, tag), corners in zip(model.faces, places):
        if tag == "back":
            continue
        soft, kind = isinstance(tag, tuple), 2 if role in cut else int(tag == "both")
        w, h = pictures[kind == 2].size
        ids = []
        for p in pts:
            key = (tag, tuple(round(c, 4) for c in p)) if soft else len(points)
            if key not in seen:
                seen[key] = len(points)
                points.append(p)
            ids.append(seen[key])
        for t in tris:
            faces.append([ids[i] for i in t])
            slots.append(kind)
            smooth.append(soft)
            uvs += [(corners[i][0] / w, 1 - corners[i][1] / h) for i in t]
    return thing("castle", points, faces, mats, slots, smooth, at, turn, uvs)


def put_square(half, at=(0, 0, 0), w=0.09):
    """The obstruction on the ground; half: its half sides."""
    m = material("line", LINE, glow=True)
    p, f, (h, v) = [], [], half
    for a, b in (((-h, -v), (h, -v)), ((h, -v), (h, v)), ((h, v), (-h, v)), ((-h, v), (-h, -v))):
        x0, x1, y0, y1 = min(a[0], b[0]) - w, max(a[0], b[0]) + w, min(a[1], b[1]) - w, max(a[1], b[1]) + w
        n = len(p)
        p += [(x0, y0, 0.015), (x1, y0, 0.015), (x1, y1, 0.015), (x0, y1, 0.015)]
        f.append((n, n + 1, n + 2, n + 3))
    return thing("square", p, f, [m], at=at)


def put_flat(picture, half, z=0.02):
    """A picture with alpha lying on the ground, north up, `half` units to each side of the middle."""
    p = [(-half, -half, z), (half, -half, z), (half, half, z), (-half, half, z)]
    return thing("flat", p, [(0, 1, 2), (0, 2, 3)], [material("flat", CLAY, 1.0, picture=picture)], uv=[(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)])


def put_ground(z=0.0, size=400, colour=GROUND):
    return thing("ground", [(-size, -size, z), (size, -size, z), (size, size, z), (-size, size, z)], [(0, 1, 2, 3)],
                 [material("ground", colour, 1.0)])


def light(sun=3.1, sky=0.62, soft=3.0, towards=SUN):
    s = bpy.context.scene
    w = bpy.data.worlds.new("sky")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.80, 0.88, 1.0, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = sky
    s.world = w
    d = bpy.data.lights.new("sun", "SUN")
    d.energy, d.angle, d.color = sun, math.radians(soft), (1.0, 0.95, 0.86)
    ob = bpy.data.objects.new("sun", d)
    ob.rotation_euler = (-Vector(towards)).to_track_quat("-Z", "Y").to_euler()
    s.collection.objects.link(ob)


def camera(eye, look, size, scale=None, lens=None):
    """scale: units across a flat view; lens: degrees across a view with perspective."""
    s = bpy.context.scene
    d = bpy.data.cameras.new("cam")
    d.clip_end = 2000
    if scale:
        d.type, d.ortho_scale = "ORTHO", scale
        d.sensor_fit = "HORIZONTAL"
    else:
        d.sensor_fit = "HORIZONTAL"
        d.angle = math.radians(lens)
    ob = bpy.data.objects.new("cam", d)
    ob.location = eye
    ob.rotation_euler = (Vector(look) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    s.collection.objects.link(ob)
    s.camera = ob
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = *size, 100
    return ob


def game_camera(size, scale, az=-40, pitch=47, look=(0, 0, 5)):
    """The game's camera: 47 degrees down; az -40 is how a building is first seen."""
    r, e = math.radians(az), math.radians(pitch)
    v = Vector((math.sin(r) * math.cos(e), -math.cos(r) * math.cos(e), math.sin(e)))
    return camera(Vector(look) + v * 200, look, size, scale=scale)


def render(path, samples=48, threads=10):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.render.threads_mode, s.render.threads = "FIXED", threads
    s.cycles.samples = samples
    s.cycles.use_denoising = True
    s.cycles.max_bounces, s.cycles.diffuse_bounces, s.cycles.transparent_max_bounces = 4, 3, 16
    s.cycles.seed = 1
    s.view_settings.view_transform = "Standard"
    s.render.image_settings.file_format = "PNG"
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)
