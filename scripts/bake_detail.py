# SPDX-License-Identifier: GPL-3.0-or-later
"""The colour and the relief of a detailed model (a scan of a real object, a sculpture) laid on a clean
low-poly mesh of ours, as its texture and its bump map. Runs Blender's `bpy` module; no window.

    venv\\Scripts\\python scripts\\bake_detail.py --low <ours.obj|glb> --high <detailed.obj|glb> --out <folder>
        --name <name> [--size 512] [--reach 0.05] [--turn 0|90|180|270] [--as-placed] [--keep-light]
        [--samples 16] [--format DXT1|DXT3|BGRA] [--sheet <before-after.png>]

The low mesh is only read: not one corner or texture coordinate of it changes. It needs texture
coordinates inside 0..1 with no two faces on the same pixels.

--high: its pictures may be PNG or JPEG, and several materials are fine.
--reach: how far the two surfaces may be apart, as a share of the low mesh's largest side.
By default the detailed model is moved and scaled (the same on every axis) onto the low one: largest side,
middle, ground. --turn turns it first. --as-placed leaves it where its file puts it against the low mesh.
--keep-light: do not even out the light of the photographs (core/detail.py says how it is found).

Writes <name>.png and <name>_normal.png (for scripts/mesh_to_game.py: --texture-png, --normal-png),
<name>.ddt and <name>_b.ddt, and, where the detailed model was out of reach, <name>-gaps.png with those
places in red: they are filled from their surroundings and must be looked at.

Exit status: 0 done, 1 refused (with the reason; also when more than a fifth of the surface is out of
reach), 2 usage.
"""
import argparse
import os
import sys

import bpy  # noqa: I001  (bpy first: it makes mathutils importable)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))

import numpy as np  # noqa: E402
from mathutils import Matrix  # noqa: E402

from aoe3game import ddt  # noqa: E402
from core import detail, meshprep, pngio, softrender  # noqa: E402
from core.objio import MeshError  # noqa: E402

MOST_GAPS = 0.20           # more of the surface than this without detail: the two models do not match
EDGE_GAPS = 0.002          # less than this is the pixels on an edge: filled, not worth a word


def low_mesh(path):
    """(meshprep's prepared mesh, where its middle and ground stood in the file)."""
    raw = meshprep.load(path)
    prep = meshprep.prepare(raw, up="y")
    p = np.asarray(raw["positions"], np.float64)
    p = np.c_[p[:, 0], -p[:, 2], p[:, 1]]
    uv = np.asarray(prep["uvs"])
    if uv.min() < -0.001 or uv.max() > 1.001:
        raise MeshError("the low mesh has texture coordinates outside 0..1: pack them first")
    return prep, np.r_[(p[:, :2].min(0) + p[:, :2].max(0)) / 2, p[:, 2].min()]


def low_object(prep):
    me = bpy.data.meshes.new("low")
    me.from_pydata(prep["positions"], [], prep["triangles"])
    corners_of = np.asarray(prep["triangles"]).ravel()
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.asarray(prep["uvs"], np.float32)[corners_of].ravel())
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.normals_split_custom_set_from_vertices(prep["normals"])
    ob = bpy.data.objects.new("low", me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(bpy.data.materials.new("low"))
    return ob


def high_objects(path):
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".obj":
        bpy.ops.wm.obj_import(filepath=os.path.abspath(path))      # Y up to Z up, as meshprep does
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=os.path.abspath(path))
    else:
        raise MeshError("--high: only .obj, .glb and .gltf are read")
    obs = [o for o in bpy.data.objects if o not in before and o.type == "MESH" and len(o.data.polygons)]
    if not obs:
        raise MeshError("--high: the file holds no surface")
    bpy.context.view_layer.update()
    for o in obs:                                           # the file's own hierarchy, flattened
        world = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = world
    bpy.context.view_layer.update()
    return obs


def corners(obs):
    """The bounding box of the objects' vertices, in the scene."""
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for o in obs:
        p = np.empty(len(o.data.vertices) * 3, np.float32)
        o.data.vertices.foreach_get("co", p)
        m = np.array(o.matrix_world)
        p = p.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
        lo, hi = np.minimum(lo, p.min(0)), np.maximum(hi, p.max(0))
    return lo, hi


def moved(obs, by):
    for o in obs:
        o.matrix_world = by @ o.matrix_world
    bpy.context.view_layer.update()


def place(obs, prep, origin, turn, as_placed):
    """Moves the detailed model onto the low one; returns what is worth saying."""
    if as_placed:
        moved(obs, Matrix.Translation([-float(v) for v in origin]) @ Matrix.Rotation(np.radians(turn), 4, "Z"))
        return []
    p = np.asarray(prep["positions"])
    lo, hi = p.min(0), p.max(0)
    moved(obs, Matrix.Rotation(np.radians(turn), 4, "Z"))
    a, b = corners(obs)
    if (b - a).max() <= 0:
        raise MeshError("--high: the model has no size")
    k = float((hi - lo).max() / (b - a).max())
    base = np.r_[(a[:2] + b[:2]) / 2, a[2]] * k
    to = np.r_[(lo[:2] + hi[:2]) / 2, lo[2]]
    moved(obs, Matrix.Translation([float(v) for v in to - base]) @ Matrix.Scale(k, 4))
    said = [f"the detailed model scaled {k:.4g} times onto the low one"]
    for axis, mine, its in zip(("wide", "deep", "tall"), hi - lo, (b - a) * k):
        if abs(mine - its) > 0.05 * (hi - lo).max():
            said.append(f"WARNING the two differ: {its:.2f} m {axis} against {mine:.2f} m for the low mesh")
    return said


def emit(obs, white):
    """Every material of the objects shows its base colour (or plain white) as light of its own."""
    for o in obs:
        if not o.data.materials:
            o.data.materials.append(bpy.data.materials.new("plain"))
    for mat in {m for o in obs for m in o.data.materials if m}:
        mat.use_nodes = True
        tree = mat.node_tree
        out = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) \
            or tree.nodes.new("ShaderNodeOutputMaterial")
        glow = tree.nodes.get("bake glow") or tree.nodes.new("ShaderNodeEmission")
        glow.name = "bake glow"
        for link in list(glow.inputs[0].links):
            tree.links.remove(link)
        glow.inputs[0].default_value = (1, 1, 1, 1)
        shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if shader is not None and not white:
            base = shader.inputs["Base Color"]
            glow.inputs[0].default_value = base.default_value
            if base.is_linked:
                tree.links.new(base.links[0].from_socket, glow.inputs[0])
        tree.links.new(glow.outputs[0], out.inputs["Surface"])


def bake(low, obs, kind, size, reach, samples):
    """One pass, size x size x 4 floats, top row first."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.seed = 0
    img = bpy.data.images.new("bake", size, size, alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    img.generated_color = (0, 0, 0, 0)
    mat = low.data.materials[0]
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    mat.node_tree.nodes.active = node
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=reach, max_ray_distance=2 * reach,
                        margin=0, use_clear=True, normal_space="TANGENT")
    out = np.empty(size * size * 4, np.float32)
    img.pixels.foreach_get(out)
    mat.node_tree.nodes.remove(node)
    bpy.data.images.remove(img)
    return out.reshape(size, size, 4)[::-1].copy()


def srgb(linear):
    v = np.clip(linear, 0, 1)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055) * 255


def sheet(prep, rgba):
    """The low mesh plain and with its new colour, from the front and from behind."""
    grey = np.full_like(rgba, 255)
    grey[..., :3] = 150
    tiles = [softrender.render_rgba(prep["positions"], prep["normals"], prep["uvs"], prep["triangles"], tex,
                                    size=400, azimuth=az) for az in (-35.0, 145.0) for tex in (grey, rgba)]
    out = np.concatenate(tiles, axis=1).astype(np.float64)
    a = out[..., 3:] / 255
    return np.dstack([(out[..., :3] * a + 236 * (1 - a)).astype(np.uint8), np.full(out.shape[:2], 255, np.uint8)])


def run(args):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    prep, origin = low_mesh(args.low)
    obs = high_objects(args.high)
    faces = sum(len(o.data.polygons) for o in obs)
    print(f"low: {len(prep['triangles'])} triangles; detailed: {faces} faces in {len(obs)} part(s)")
    for line in place(obs, prep, origin, args.turn, args.as_placed):
        print(line)
    low = low_object(prep)
    p = np.asarray(prep["positions"])
    reach = args.reach * float((p.max(0) - p.min(0)).max())
    worn, facing = detail.texels(prep["uvs"], prep["normals"], prep["triangles"], args.size)
    if not worn.any():
        raise MeshError("the low mesh's faces cover no pixel of the texture")

    emit(obs, white=True)
    hit = bake(low, obs, "EMIT", args.size, reach, args.samples)[..., 0]
    emit(obs, white=False)
    colour = bake(low, obs, "EMIT", args.size, reach, args.samples)[..., :3]
    normal = bake(low, obs, "NORMAL", args.size, reach, args.samples)[..., :3]
    seen = worn & (hit > 0.5)
    gaps = worn & ~seen
    share = gaps.sum() / worn.sum()
    if share > MOST_GAPS:
        raise MeshError(f"{share:.0%} of the surface is more than {reach:.3f} m from the detailed model: check "
                        "--turn, or raise --reach")
    rgb = np.clip(srgb(colour / np.maximum(hit, 0.5)[..., None]) + 0.5, 0, 255).astype(np.uint8)
    slope, ratio = detail.light(rgb, facing, seen)
    if args.keep_light:
        print(f"light: the brightest side is {ratio:.2f} times the darkest; kept, as asked")
    else:
        rgb = detail.even(rgb, facing, seen, slope)
        print(f"light: the brightest side was {ratio:.2f} times the darkest; evened (--keep-light keeps it)")
    rgb = detail.spread(rgb, seen)

    n = normal * 2 - 1
    n[~seen] = (0, 0, 1)
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6)
    lean = np.degrees(np.arccos(np.clip(n[seen][:, 2], -1, 1))).mean()
    print(f"relief: the surface leans {lean:.1f} degrees on average")
    normals = np.clip(np.round(n * 127.5 + 127.5), 0, 255).astype(np.uint8)

    os.makedirs(args.out, exist_ok=True)
    base = os.path.join(args.out, args.name)
    opaque = np.full(rgb.shape[:2], 255, np.uint8)
    rgba = np.dstack([rgb, opaque])
    files = {
        base + ".png": pngio.encode_png(rgba),
        base + "_normal.png": pngio.encode_png(np.dstack([normals, opaque])),
        base + ".ddt": ddt.write(rgba, {"DXT1": ddt.DXT1, "DXT3": ddt.DXT3, "BGRA": ddt.BGRA}[args.format]),
        base + "_b.ddt": ddt.write_normal_map(ddt.pack_normals(normals))}
    marked = base + "-gaps.png"
    if share > EDGE_GAPS:
        shown = rgba.copy()
        shown[gaps] = (255, 0, 0, 255)
        files[marked] = pngio.encode_png(shown)
        print(f"WARNING {share:.1%} of the surface found no detail within {reach:.3f} m: filled from around it; "
              f"red in {marked}")
    elif os.path.exists(marked):
        os.remove(marked)                                  # of an earlier run
    if args.sheet:
        files[args.sheet] = pngio.encode_png(sheet(prep, rgba))
    for path, data in files.items():
        with open(path, "wb") as f:
            f.write(data)
        print("  ", path)
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--low", required=True, help="our clean mesh (.obj, .glb, .gltf), with texture coordinates")
    ap.add_argument("--high", required=True, help="the detailed model (.obj, .glb, .gltf)")
    ap.add_argument("--out", required=True, help="the folder to write to")
    ap.add_argument("--name", required=True, help="the files' name: letters, digits and _")
    ap.add_argument("--size", type=int, default=512, choices=(128, 256, 512, 1024, 2048), help="the texture's side")
    ap.add_argument("--reach", type=float, default=0.05, help="how far apart the surfaces may be (share of the size)")
    ap.add_argument("--turn", type=int, default=0, choices=(0, 90, 180, 270), help="turn the detailed model first")
    ap.add_argument("--as-placed", action="store_true", help="do not fit the detailed model onto the low one")
    ap.add_argument("--keep-light", action="store_true", help="keep the light of the photographs")
    ap.add_argument("--samples", type=int, default=16, help="samples a pixel")
    ap.add_argument("--format", default="DXT3", choices=("DXT1", "DXT3", "BGRA"), help="the .ddt's format")
    ap.add_argument("--sheet", help="also draw the low mesh, plain and with the new colour, to this PNG")
    args = ap.parse_args(argv)
    if not args.name.replace("_", "").isalnum():
        ap.error("--name: letters, digits and _ only")
    if not 0 < args.reach <= 0.5:
        ap.error("--reach: a share of the size, above 0 and at most 0.5")
    try:
        return run(args)
    except (MeshError, OSError, RuntimeError, ValueError) as exc:
        print(f"refused: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
