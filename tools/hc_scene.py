# SPDX-License-Identifier: GPL-3.0-or-later
"""A home city as the game puts it together, outside the game: its pieces placed, its cameras read,
pictures from each camera, and the faces of a new building no camera ever sees.

    python tools\\hc_scene.py list  --game <copy> --civ <civ> --cache <folder>
    python tools\\hc_scene.py view  --game <copy> --civ <civ> --cache <folder> --out <folder>
        [--camera <part of a name> ...] [--size 1920x1080] [--samples 24] [--light <lightset>]

`list` prints every piece (name, model, triangles, box) and every camera. `view` draws the city
from its own cameras with Blender (Cycles), lit by its light set's sun. Nothing in the copy is written:
compressed models are expanded through the game's own Granny runtime into --cache
(tools/granny_recompress.c; `recompress_models.py --build-helper` builds the host once).

What is read: data\\homecity<civ>.xml (its <visual>, <watervisual>, <backgroundvisual>, buildings
with their bone, cameras and light set), the anim files they name (loose before archived) and
their attachments (`frombone` laid on `tobone`). Particles, people and unlockable props are left
out. The pieces are in Blender's space: metres (one is 0.615 of the game's units), Z up.
"""
import argparse
import hashlib
import math
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))
import hc_survey as hs  # noqa: E402
import recompress_models as rm  # noqa: E402
from aoe3game import animxml, cam, ddt, gr2, gr2_mesh  # noqa: E402
from core import monuments  # noqa: E402

UPM = gr2_mesh.STOCK_UPM


class Copy:
    """A game copy, read only: its art and data files, models expanded into a cache."""

    def __init__(self, game, cache, helper=None):
        self.game, self.cache = game, cache
        self.art = hs.Art(os.path.join(game, "art"))
        self.helper = helper or os.path.join(HERE, "granny_recompress.exe")
        self._models, self._images = {}, {}

    def text(self, key):
        for k, _where in self.art.anim_variants(key):
            return hs.decode_text(self.art.read(k))
        raise FileNotFoundError(f"no anim file {key} in the copy")

    def expanded(self, key):
        data = self.art.read(key)
        if data is None:
            raise FileNotFoundError(f"no model {key} in the copy")
        if gr2.header_facts(data).get("raw"):
            return data
        folder = os.path.join(self.cache, "raw")
        out = os.path.join(folder, hashlib.md5(data).hexdigest() + ".gr2")
        if not os.path.exists(out):
            os.makedirs(folder, exist_ok=True)
            # its own folder: the runtime's temporary file has one fixed name, so two at once in one folder break each other
            with tempfile.TemporaryDirectory(dir=folder) as own:
                try:
                    flat = rm.Runtime(self.helper, os.path.join(self.game, "granny2.dll"), own).recompress(data, 0, 0)
                except rm.Refused as exc:
                    raise OSError(f"{key}: the Granny runtime refused it: {exc}") from exc
                flat = rm.put_root_type(flat, data[0x34:0x3C])        # the runtime writes the root type as 0:0
                done = os.path.join(own, "done.gr2")
                with open(done, "wb") as fh:
                    fh.write(flat)
                try:
                    os.rename(done, out)
                except (FileExistsError, PermissionError):    # another program has just written the same one
                    if not os.path.exists(out):
                        raise
            return flat
        with open(out, "rb") as fh:
            return fh.read()

    def model(self, key):
        if key not in self._models:
            self._models[key] = gr2_mesh.read(self.expanded(key))
        return self._models[key]

    def texture_key(self, stored, model):
        """The .ddt a model's stored texture name means: after \\art\\, then beside the model,
        then the only one of that name anywhere."""
        name = (stored or "").replace("/", "\\").lower()
        if not name:
            return None
        stem = os.path.splitext(name.split("\\")[-1])[0]
        cut = name.rfind("\\art\\")
        tries = [hs.norm(os.path.splitext(name[cut + 5:])[0] + ".ddt")] if cut >= 0 else []
        tries.append(os.path.dirname(model) + "\\" + stem + ".ddt")
        for k in tries:
            if self.art.exists(k):
                return k
        same = self.art.by_stem.get(stem) or []
        return same[0] if same else None

    def image(self, key):
        """RGBA float rows from the top, or None."""
        if key not in self._images:
            data = self.art.read(key) if key else None
            try:
                self._images[key] = None if data is None else np.asarray(ddt.decode(data))
            except ValueError:
                self._images[key] = None
        return self._images[key]


def _hc_key(copy, ref):
    """An art key for a home city's file reference: below art\\homecity, else below art."""
    for base in ("homecity", ""):
        k = hs.join_key(base, ref)
        if k and (copy.art.exists(k) or copy.art.exists(k + ".xmb")):
            return k
    raise FileNotFoundError(f"{ref}: not in the copy")


def _swap(copy, stored_key, swaps):
    """The texture a <replacetexture> puts in the place of `stored_key`."""
    if stored_key is None:
        return None
    for a, b in swaps:
        if hs.norm(a) + ".ddt" == stored_key:
            k = hs.norm(b) + ".ddt"
            return k if copy.art.exists(k) else stored_key
    return stored_key


def hang(body, part, frombone, tobone):
    """gr2_mesh.attach, but a bone the ground does not have (ATTACHPOINT) is the scene's origin: those
    pieces are modelled in place (measured: they land where the game shows them)."""
    if animxml.find_bone(list(body["bind"]), tobone) is None:
        return part["meshes"]
    return gr2_mesh.attach(body, part, frombone, tobone)


def _piece(copy, name, key, model, meshes, swaps, role):
    tex = [_swap(copy, copy.texture_key(t, key), swaps) for t in model["textures"]]
    return {"name": name, "model": key, "role": role, "textures": tex, "meshes": meshes}


def scene(copy, civ, homecity=None):
    """{"pieces": [...], "bones": {name: (x, y, z)}, "cameras": {name: cam.read(...)}, "light"}.
    homecity: another home city file than data\\homecity<civ>.xml."""
    path = homecity or os.path.join(copy.game, "data", f"homecity{civ.lower()}.xml")
    with open(path, "rb") as fh:
        root = ET.fromstring(hs.decode_text(fh.read()).encode("utf-8"))
    get = lambda el, tag: (el.findtext(tag) or "").strip()  # noqa: E731
    pieces = []

    def single(ref, role):
        key = _hc_key(copy, ref)
        el = ET.fromstring(copy.text(key).encode("utf-8"))
        model, swaps = next(iter(animxml.idle_assets(el)))
        mk = hs.model_key(model)
        return el, mk, copy.model(mk), swaps

    el, mk, ground, swaps = single(get(root, "visual"), "ground")
    pieces.append(_piece(copy, "ground", mk, ground, ground["meshes"], swaps, "ground"))
    for at in animxml.idle_attachments(el):
        if not at["model"] or ".particle" in at["model"].lower():
            continue
        k = hs.model_key(at["model"])
        part = copy.model(k)
        if part["meshes"]:
            pieces.append(_piece(copy, at["name"], k, part,
                                 hang(ground, part, at["frombone"], at["tobone"]), at["swaps"], "scene"))
    for tag, role in (("watervisual", "water"), ("backgroundvisual", "background")):
        if get(root, tag):
            _el, k, m, sw = single(get(root, tag), role)
            pieces.append(_piece(copy, role, k, m, m["meshes"], sw, role))
    cameras = {}

    def camera(owner, el):
        for tag, wide in (("camera", ""), ("widescreencamera", " wide")):
            if get(el, tag):
                cameras[owner + wide] = cam.read(copy.art.read(_hc_key(copy, get(el, tag))))

    camera("main", root)
    for b in root.iter("building"):
        name = get(b, "name")
        if b.find("camera") is not None and name != "Customization":
            camera(name.lower(), b)
        v = b.find("visual")
        if v is not None and get(v, "file"):
            if animxml.find_bone(list(ground["bind"]), get(v, "bone")) is None:
                continue                 # the game draws no building whose bone the ground lacks (an estate)
            _el, k, m, sw = single(get(v, "file"), "building")
            meshes = hang(ground, m, "", get(v, "bone")) if m["meshes"] else []
            pieces.append(_piece(copy, name.lower(), k, m, meshes, sw, "building"))
    c = gr2_mesh._to_blender_matrix(ground["basis"])
    bones = {n: tuple(float(x) for x in (np.append(w[3, :3], 1.0) @ c)[:3]) for n, w in ground["bind"].items()}
    return {"pieces": pieces, "bones": bones, "cameras": cameras, "light": get(root, "lightset"),
            "basis": ground["basis"]}


def to_scene(point, basis, is_point=True):
    """A point (or a direction) of the game's axes in the scene's space."""
    m = gr2_mesh._to_blender_matrix(basis)
    v = np.asarray(point, np.float64) @ m[:3, :3]
    return v if is_point else v / np.linalg.norm(v)


def sun(copy, name):
    """The light set's (direction the light travels in the game's axes, sun colour, ambient) or None."""
    path = os.path.join(copy.game, "art", "lightsets", name + ".lgt")
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        t = hs.decode_text(fh.read())
    num = lambda tag: [float(x) for x in re.search(rf"<{tag}>([^<]+)<", t).group(1).split()]  # noqa: E731
    inc, rot = math.radians(num("suninclination")[0]), math.radians(num("sunrotation")[0])
    d = (-math.cos(inc) * math.sin(rot), -math.sin(inc), -math.cos(inc) * math.cos(rot))
    return d, num("suncolor"), num("ambient")


def new_piece(name, model, at, scale=1.0, turn=0.0, tones=None, texture=None):
    """A piece made here (a kit.Model of core/monuments.py) as the scene's own: `at` its origin in the
    scene's metres, `turn` degrees counter-clockwise from above (0: it faces -Y). `tones` {region:
    colour} paints each region flat, to judge the shape before there is a texture; `texture`: a .png."""
    P, N, T, tri, regions = monuments.triangles(model)
    a = math.radians(turn)
    m = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
    names = sorted(set(regions))
    default = (0.55, 0.53, 0.5)
    textures = [texture] * len(names) if texture else [("plain", (tones or {}).get(n, default)) for n in names]
    mesh = {"name": name, "positions": np.asarray(P) * scale @ m + np.asarray(at, float), "uvs": np.asarray(T),
            "normals": np.asarray(N) @ m, "triangles": np.asarray(tri), "face_textures": np.asarray([names.index(r) for r in regions])}
    return {"name": name, "role": "new", "model": "core/monuments.py", "textures": textures, "meshes": [mesh]}


def loose(mesh):
    """The mesh's separate parts (triangles that touch), as arrays of triangle numbers, left to right:
    the rocks of one stock model, to place some of them elsewhere."""
    tri = np.asarray(mesh["triangles"]).reshape(-1, 3)
    _u, at = np.unique(np.asarray(mesh["positions"]).round(2), axis=0, return_inverse=True)
    at = at.ravel()
    up = list(range(int(at.max()) + 1))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i

    for a, b, c in at[tri]:
        for u, v in ((a, b), (b, c)):
            up[root(u)] = root(v)
    owner = np.array([root(a) for a in at[tri[:, 0]]])
    parts = [np.flatnonzero(owner == o) for o in np.unique(owner)]
    P = np.asarray(mesh["positions"])
    return sorted(parts, key=lambda q: float(P[tri[q]][..., 0].mean()))


def moved(mesh, at, scale=1.0, turn=0.0, only=None, about=(0.0, 0.0, 0.0)):
    """A copy of a stock mesh with its point `about` put at `at`, turned (degrees, counter-clockwise from
    above) and scaled; `only`: the triangles to keep."""
    a = math.radians(turn)
    m = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
    out = dict(mesh)
    tri, face = np.asarray(mesh["triangles"]).reshape(-1, 3), np.asarray(mesh["face_textures"])
    if only is not None:
        tri, face = tri[only], face[only]
    keep, new = np.unique(tri, return_inverse=True)
    out["positions"] = (np.asarray(mesh["positions"])[keep] - np.asarray(about, float)) * scale @ m + np.asarray(at, float)
    out["uvs"] = None if mesh["uvs"] is None else np.asarray(mesh["uvs"])[keep]
    out["normals"] = None if mesh.get("normals") is None else np.asarray(mesh["normals"])[keep] @ m
    out["triangles"], out["face_textures"] = new.reshape(-1, 3), face
    return out


def triangles(piece):
    return sum(len(m["triangles"]) for m in piece["meshes"])


def box(piece):
    p = np.concatenate([m["positions"] for m in piece["meshes"]])
    return p.min(0), p.max(0)


# --------------------------------------------------------------------------------------------------
# Blender

def _water():
    import bpy
    m = bpy.data.materials.new("water")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.02, 0.045, 0.06, 1)
    bsdf.inputs["Roughness"].default_value = 0.03
    bsdf.inputs["IOR"].default_value = 1.8
    noise, bump = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
    noise.inputs["Scale"].default_value = 0.35
    noise.inputs["Detail"].default_value = 3
    bump.inputs["Strength"].default_value = 0.25
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _picture(path):
    from PIL import Image
    return np.asarray(Image.open(path).convert("RGBA"))


def build(copy, sc, skip=()):
    """The pieces as Blender objects with their colour textures; {name: [objects]}."""
    import bpy
    out, mats = {}, {}

    def material(key):
        if key in mats:
            return mats[key]
        m = bpy.data.materials.new(key[-60:] if isinstance(key, str) else "plain")
        m.use_nodes = True
        nt = m.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = 0.85
        px = None
        if isinstance(key, str):
            px = _picture(key) if key.lower().endswith(".png") else copy.image(key)
        if px is not None:
            h, w = px.shape[:2]
            img = bpy.data.images.new(m.name, w, h, alpha=True)
            img.alpha_mode = "CHANNEL_PACKED"      # else a texture whose alpha is 0 is drawn black
            f = np.asarray(px, np.float32)
            if px.dtype == np.uint8:
                f = f / 255.0
            img.pixels.foreach_set(f[::-1].ravel())
            img.pack()
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            # an alpha that is 0 everywhere is a texture that does not use it (measured: a house's walls)
            if float(f[..., 3].min()) < 0.5 and float(f[..., 3].mean()) > 0.02:
                nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        else:
            bsdf.inputs["Base Color"].default_value = (*(key[1] if key else (0.5, 0.5, 0.5)), 1)
        mats[key] = m
        return m

    for i, piece in enumerate(sc["pieces"]):
        if piece["name"] in skip:
            continue
        for j, mesh in enumerate(piece["meshes"]):
            if mesh["name"] in skip:
                continue
            me = bpy.data.meshes.new(f"{piece['name']}_{j}")
            tri = np.asarray(mesh["triangles"], np.int64)
            me.from_pydata([tuple(map(float, p)) for p in mesh["positions"]], [], tri.tolist())
            keys = sorted(set(int(t) for t in mesh["face_textures"]))
            slot = {}
            for t in keys:
                slot[t] = len(me.materials)
                me.materials.append(_water() if piece["role"] == "water" else
                                    material(piece["textures"][t] if 0 <= t < len(piece["textures"]) else None))
            if len(me.polygons) == len(tri):
                me.polygons.foreach_set("material_index", [slot[int(t)] for t in mesh["face_textures"]])
            if mesh["uvs"] is not None:
                uv = me.uv_layers.new(name="UVMap")
                uv.data.foreach_set("uv", np.asarray(mesh["uvs"], np.float32)[tri.ravel()].ravel())
            me.update()
            if mesh.get("normals") is not None and len(me.polygons) == len(tri):
                me.normals_split_custom_set_from_vertices(np.asarray(mesh["normals"], np.float32).tolist())
            ob = bpy.data.objects.new(f"{piece['name']}#{i}_{j}", me)
            bpy.context.scene.collection.objects.link(ob)
            out.setdefault(piece["name"], []).append(ob)
    return out


def place_camera(sc, c, size):
    import bpy
    from mathutils import Matrix, Vector
    cd = bpy.data.cameras.new("cam")
    cd.sensor_fit = "VERTICAL"
    cd.angle_y = c["fov"]
    cd.clip_end = 2000
    ob = bpy.data.objects.new("cam", cd)
    look = Vector(to_scene(c["look"], sc["basis"], False))
    up = Vector(to_scene(c["up"], sc["basis"], False))
    right = look.cross(up)
    ob.matrix_world = Matrix((right, up, -look)).transposed().to_4x4()
    ob.location = Vector(to_scene(c["eye"], sc["basis"]))
    s = bpy.context.scene
    s.collection.objects.link(ob)
    s.camera = ob
    s.render.resolution_x, s.render.resolution_y = size
    s.render.resolution_percentage = 100
    return ob


def light(copy, sc, name=None):
    import bpy
    from mathutils import Vector
    s = bpy.context.scene
    got = sun(copy, name or sc["light"])
    w = bpy.data.worlds.new("sky")
    w.use_nodes = True
    s.world = w
    bg = w.node_tree.nodes["Background"]
    if got is None:
        bg.inputs[0].default_value = (0.7, 0.7, 0.7, 1)
        return
    d, colour, ambient = got
    bg.inputs[0].default_value = tuple(max(0.25, c / 255) for c in ambient) + (1,)
    bg.inputs[1].default_value = 0.9
    ld = bpy.data.lights.new("sun", "SUN")
    ld.energy = 4.0
    ld.angle = 0.01
    ld.color = tuple(c / max(colour) for c in colour)
    ob = bpy.data.objects.new("sun", ld)
    ob.rotation_euler = Vector(to_scene(d, sc["basis"], False)).to_track_quat("-Z", "Y").to_euler()
    s.collection.objects.link(ob)


def render(path, samples=24):
    import bpy
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = samples
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 3
    s.cycles.transparent_max_bounces = 16
    s.view_settings.view_transform = "Standard"
    s.render.image_settings.file_format = "PNG"
    s.render.filepath = path
    bpy.ops.render.render(write_still=True)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("list", "view"))
    ap.add_argument("--game", required=True)
    ap.add_argument("--civ", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--out")
    ap.add_argument("--camera", action="append", default=[])
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--light")
    ap.add_argument("--skip", action="append", default=[], help="a piece, or one mesh of a piece, to leave out")
    a = ap.parse_args(argv)
    copy = Copy(a.game, a.cache)
    sc = scene(copy, a.civ)
    if a.what == "list":
        for p in sc["pieces"]:
            lo, hi = box(p)
            print(f"{p['role']:10} {p['name']:28} {triangles(p):6} tris  "
                  f"x {lo[0]:7.1f} {hi[0]:7.1f}  y {lo[1]:7.1f} {hi[1]:7.1f}  z {lo[2]:6.1f} {hi[2]:6.1f}  {p['model']}")
        for n, c in sc["cameras"].items():
            print(f"camera     {n:28} eye {tuple(round(v, 1) for v in to_scene(c['eye'], sc['basis']))} "
                  f"look {tuple(round(float(v), 2) for v in to_scene(c['look'], sc['basis'], False))} fov {math.degrees(c['fov']):.1f}")
        return 0
    if not a.out:
        ap.error("view needs --out")
    import bpy
    os.makedirs(a.out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build(copy, sc, a.skip)
    light(copy, sc, a.light)
    size = tuple(int(v) for v in a.size.split("x"))
    for n, c in sc["cameras"].items():
        if a.camera and not any(w == n or w in n for w in a.camera):
            continue
        place_camera(sc, c, size)
        render(os.path.join(a.out, n.replace(" ", "_") + ".png"), a.samples)
        print("wrote", n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
