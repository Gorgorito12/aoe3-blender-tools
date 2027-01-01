# SPDX-License-Identifier: GPL-3.0-or-later
"""The street vehicles of make_hc_vehicles.py as files of the game: models, wheels that turn, textures and anim files.

A vehicle is one unit. What the horses pull bends: the tram's pole (`bone_team`) and the brougham's front carriage (`bone_front`)
turn about their own bone, with the horses on them. A home city's script can only send a unit straight from point to point, which
shows, so the vehicles go along a street in clips of their own, written by `travel` from the place of the vehicle at each
moment, which belongs to each city. The horses are the game's own models with its own clips, named by the
anim files, with reins. The coachmen, the trams' drivers and the passengers are the figures of make_townspeople.py; who drives horses has a whip."""
import math
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools")]

import hc_hidden
import make_hc_vehicles as V
import reduce_mesh
from aoe3game import ddt, gr2, gr2_anim as ga, gr2_mesh, gr2_parts, gr2_scene, gr2_skin
from aoe3game.gr2_types import schema
from aoe3game.gr2_write import STOCK_BASIS, W

UNITS = STOCK_BASIS["units_per_meter"]
SPEED, TROT = 2.95, 3.2                                     # units a second at which the hooves of the game's trot do not slide, and its length
SPOKES = 12
FPS = 30
RELIEF = 3.5                                                # how deep the bump map cuts what the picture shows
REINED, COACHMAN = "western_horse_reins", "western_coachman"
_TOWN = "homecity\\homecity_units\\"
SEATED = {"drive": "units\\trade\\trade_stagecoach_driver_idle", **{k: "animation_library\\igc\\old_coot\\sitting_" + k for k in ("idle", "talka", "talkb", "talkc")}}
# the townspeople of make_townspeople.py on the tram's upper deck, by bone: (figure, the clip they sit with)
PASSENGERS = {1: ("gentleman_seated", "talka"), 2: ("lady", "idle"), 4: ("workman", "talkb"), 6: ("lady_green", "talkb")}
# those inside the electric tram, by bone; only what shows at the windows is left of them, in this many triangles at most
RIDERS = [("gentleman_seated", "talka"), ("lady_green", "talkb"), ("workman", "talkc"), ("lady", "idle"), ("scholar", "idle"), ("sailor_kid", "talkb")]
SAME_BONES = {"lady_green": "lady", "gentleman_seated": "gentleman"}                         # who sits with whose clips
RIDER, MOTORMAN, SHOWN = "western_rider_", "western_motorman", 160
# the people of the horse tram, seen whole from every side: at 185 their sleeves and hands begin to look wrong
ABOARD, TRAM_COACHMAN = 200, COACHMAN + "_tram"
ON_BOX = 260                                                # the triangles of a carriage's coachman, all of him in sight
# what turns: (bone, where it is along the vehicle, the parts it carries)
HINGE = {"tram_horse": ("bone_team", -4.9, ("traces",)), "brougham": ("bone_front", -1.65, ("front",))}
GO, STAND = [f"Go{i}" for i in range(1, 25)], [f"Stand{i}" for i in range(1, 25)]        # the names of a street's clips
LOOKS = {"brougham": ("red", "black", "green", "wood")}


def pieces(name):
    """The parts: ([(bone, positions, uvs, triangles)], {bone: (place, turn in degrees)}), metres."""
    v = V.VEHICLES[name]()
    p, uv, tri, bone, part = v.mesh()
    hinge, at, carried = HINGE.get(name, (None, 0, ()))
    bone = [hinge if q in carried and b == "bone_master" else b for b, q in zip(bone, part)]
    out = []
    for b in dict.fromkeys(bone):
        t = tri[[i for i in range(len(tri)) if bone[i] == b]]
        used = np.unique(t)
        new = np.zeros(len(p), int)
        new[used] = np.arange(len(used))
        out.append((b, p[used], uv[used], new[t]))
    places = {b: (np.array(q, float), v.turns.get(b, 0.0)) for b, q in v.bones.items()}
    if hinge:
        places[hinge] = (np.array([0.0, at, 0.0]), 0.0)
    return out, places


def turns_with(name, bone):
    """Whether the hinge carries a bone: the horses, and the wheels before it."""
    hinge, at, _parts = HINGE.get(name, (None, 0, ()))
    return hinge is not None and (bone == hinge or "horse" in bone or "wheel" in bone and pieces(name)[1][bone][0][1] <= at + .1)


def material(name, texture, bump):
    S = schema()

    def map_of(path):
        t = W(S["Texture"], FromFileName=path, TextureType=0, Width=0, Height=0, Encoding=1, SubFormat=0,
              Layout=W(S["PixelLayout"], BytesPerPixel=4, ShiftForComponent=(0, 8, 16, 24), BitsForComponent=(8, 8, 8, 8)), Images=[])
        return t, W(S["Material"], Name="Map " + os.path.basename(path), Maps=[], Texture=t)
    (t1, m1), (t2, m2) = map_of(texture), map_of(bump)
    top = W(S["Material"], Name=name, Maps=[W(S["MaterialMap"], Usage="Diffuse Color", Map=m1), W(S["MaterialMap"], Usage="Opacity", Map=m1), W(S["MaterialMap"], Usage="Bump", Map=m2)],
            ExtendedData=W(S["ShaderParams"], ESEffectName="bumpspec_mask_alphatest", ESEffectParamName1="lighting", ESEffectParamValue1="lighting\\specpower16", ESEffectParamLookup1=0))
    return [t1, t2], [m1, m2, top]


def model(name, texture, bump, still=None):
    """The bytes of a unit's .gr2: a mesh for each bone that moves. still: instead of a vehicle's parts, what stands on the ground as
    it is, a mesh for each iron: [(positions, normals, uvs, triangles, (texture, bump))], scene metres."""
    from aoe3game.gr2_write import EXPORTER, IDENTITY_TRANSFORM, Flat, serialize
    import struct
    S = schema()
    parts, places = pieces(name) if still is None else ([("bone_master", q[0], q[2], q[3]) for q in still], {"bone_master": (np.zeros(3), 0.0)})
    textures, mats = [], []
    for k, look in enumerate([(texture, bump)] if still is None else [q[4] for q in still]):
        more = material(name + (f"_{k}" if k else ""), *look)
        textures, mats = textures + more[0], mats + more[1]
    empty = W(S["UserProperties"], UserDefinedProperties="")
    root = name + "_root"
    rows = [(root, -1, np.eye(4)), ("bone_master", 0, np.eye(4))]
    for b, (q, turn) in places.items():
        if b == "bone_master":
            continue
        m = np.eye(4)
        m[:3, 3] = gr2_scene.to_file([q], UNITS)[0]
        if turn:                                            # counterclockwise from above; the file's axes are a mirror of it twice over
            c, w = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            m[:3, :3] = [[c, 0, -w], [0, 1, 0], [w, 0, c]]
        rows.append((b, 1 if "wheel" not in b else 0, m))
    bones = []
    for b, parent, world in rows:
        local = world if parent < 0 else np.linalg.inv(rows[parent][2]) @ world
        bones.append(W(S["Bone"], Name=b, ParentIndex=parent, Transform=gr2_parts._transform(local), InverseWorldTransform=gr2_parts._iwt(world), ExtendedData=empty))
    skeleton = W(S["Skeleton"], Name=root, Bones=bones)
    meshes, vds, topos, count = [], [], [], 0
    for k, (b, p, uv, t) in enumerate(parts):
        if still is None:
            at, n, t = gr2_scene.corner_normals(p, t, 40.0)     # corners split where two walls meet
            p, uv = p[at], uv[at]
        else:
            n = still[k][1]
        flip = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)        # V up, for the tangents
        tan = gr2_scene.to_file(gr2_scene.tangents(p, n, flip, t))
        P, N = gr2_scene.to_file(p, UNITS), gr2_scene.to_file(n)
        raw = np.concatenate([P, N, tan, uv], 1).astype("<f4").tobytes()
        flat = t[:, ::-1].astype("<u2").ravel()             # the axes are a mirror
        vd = W(S["VertexData"], Vertices=Flat(gr2_parts._pntt(), raw, len(P)), VertexAnnotationSets=[])
        tt = W(S["TriTopology"], Groups=Flat(S["TriMaterialGroup"], struct.pack("<3i", 0, 0, len(t)), 1), Indices=[], Indices16=Flat(S["Int16"], flat.tobytes(), len(flat)))
        world = next(w for q, _p, w in rows if q == b)
        local = P - world[:3, 3]
        meshes.append(W(S["Mesh"], Name=f"{name}_{b if still is None else k}", PrimaryVertexData=vd, MorphTargets=[], PrimaryTopology=tt, MaterialBindings=[W(S["MaterialBinding"], Material=mats[-1 if still is None else 3 * k + 2])],
                        BoneBindings=[W(S["BoneBinding"], BoneName=b, OBBMin=tuple(map(float, local.min(0))), OBBMax=tuple(map(float, local.max(0))), TriangleIndices=[])], ExtendedData=empty))
        vds.append(vd)
        topos.append(tt)
        count += len(t)
    b = STOCK_BASIS
    whole = W(S["Model"], Name=root, Skeleton=skeleton, InitialPlacement=IDENTITY_TRANSFORM, MeshBindings=[W(S["ModelMeshBinding"], Mesh=m) for m in meshes])
    data = serialize(W(S["FileInfo"],
                       ArtToolInfo=W(S["ArtToolInfo"], FromArtToolName=b["name"], ArtToolMajorRevision=b["major"], ArtToolMinorRevision=b["minor"], UnitsPerMeter=UNITS, Origin=(0.0, 0.0, 0.0),
                                     RightVector=b["right"], UpVector=b["up"], BackVector=b["back"]),
                       ExporterInfo=W(S["ExporterInfo"], ExporterName=EXPORTER, ExporterMajorRevision=2, ExporterMinorRevision=5, ExporterCustomization=0, ExporterBuildNumber=1),
                       FromFileName=name, Textures=textures, Materials=mats, Skeletons=[skeleton], VertexDatas=vds, TriTopologies=topos, Meshes=meshes, Models=[whole], TrackGroups=[], Animations=[]),
                     type_tag=gr2_scene.TYPE_TAG)
    return data, count


def wheels(name):
    """{bone: (its radius, its place)}, metres."""
    return {b: (float(q[2]), q) for b, (q, _t) in pieces(name)[1].items() if "wheel" in b}


MIRROR = np.array([[-1.0, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]])        # the scene's axes to a file's


def thin(times, pos, quats, far=.001, turn=.0008):
    """The keys that a straight line between two others does not already give, to far units and turn radians.

    The game plays a clip as a loop: after the last key but one it goes toward the FIRST key, not the last (measured
    2026-12-31). So a clip that ends elsewhere than it begins keeps the key before its last one, or a vehicle that
    stands at the end of its clip slides and sinks toward where the clip began."""
    q = quats.copy()
    for i in range(1, len(q)):
        if q[i] @ q[i - 1] < 0:
            q[i] = -q[i]

    def holds(i, j):
        f = ((times[i + 1:j] - times[i]) / (times[j] - times[i]))[:, None]
        if np.abs(pos[i] * (1 - f) + pos[j] * f - pos[i + 1:j]).max() > far:
            return False
        m = q[i] * (1 - f) + q[j] * f
        m /= np.linalg.norm(m, axis=1)[:, None]
        return np.linalg.norm(m - q[i + 1:j], axis=1).max() * 2 < turn
    keep, i, n = [0], 0, len(times)
    while i < n - 1:
        good, step = i + 1, 2
        while i + step < n and holds(i, i + step):
            good, step = i + step, step * 2
        low, high = good, min(i + step, n)
        while high - low > 1:
            mid = (low + high) // 2
            low, high = (mid, high) if holds(i, mid) else (low, mid)
        keep.append(low)
        i = low
    if n > 2 and keep[-2] < n - 2 and (np.abs(pos[-1] - pos[0]).max() > far or np.linalg.norm(q[-1] - q[0]) * 2 > turn):
        keep.insert(-1, n - 2)
    return times[keep], pos[keep], q[keep]


def travel(name, data, clip_name, times, body, team=None, turned=None, rock=None):
    """A clip that takes a vehicle along a street. body, team: n x 4 x 4, where the vehicle and what its hinge carries are (scene,
    metres, the vehicle's own axes: it looks to -Y); turned: {wheel: n angles}; rock: n x 4 x 4 on the springs, wheels left out.
    A home city's unit made at 0, 0, 0 looking to 0, 0, 1 then shows it where the scene has it."""
    rig = ga.Rig.of(gr2.load(data).root())
    rest = rig.rest_worlds()
    scale = np.diag([UNITS, UNITS, UNITS, 1.0])
    into = scale @ MIRROR
    back = np.linalg.inv(into)
    worlds = []
    for b, world in zip(rig.names, rest):
        if b == rig.names[0]:
            worlds.append(np.repeat(np.eye(4)[None], len(times), 0))
            continue
        frame = team if team is not None and turns_with(name, b) else body
        if rock is not None and "wheel" not in b and frame is body:
            frame = body @ rock
        w = into @ frame @ back @ world
        if "wheel" in b and turned is not None:
            a = np.asarray(turned[b])
            r = np.repeat(np.eye(4)[None], len(times), 0)
            r[:, 1, 1], r[:, 1, 2], r[:, 2, 1], r[:, 2, 2] = np.cos(a), -np.sin(a), np.sin(a), np.cos(a)
            w = w @ r
        worlds.append(w)
    tracks = []
    for k, (b, parent) in enumerate(zip(rig.names, rig.parents)):
        local = worlds[k] if parent < 0 else np.linalg.inv(worlds[parent]) @ worlds[k]
        pq = [ga.split(m) for m in local]
        tracks.append((b, *thin(times, np.array([x[0] for x in pq]), np.array([x[1] for x in pq]))))
    out = ga.animation_file(clip_name, float(times[-1]), rig.names[0], tracks, basis=rig.basis, timestep=float(times[1] - times[0]))
    read = ga.Animation.load(out)
    some = range(0, len(times), max(1, len(times) // 40))
    worst = max(np.abs(np.array(rig.pose(read, times[i])) - np.array([w[i] for w in worlds])).max() for i in some)
    if not gr2.crc_ok(out) or worst > 8e-3:                  # what thin leaves out, on a part some metres from its bone: about a centimetre
        raise RuntimeError(f"{clip_name}: read back {worst:.4f} from what was written")
    return out


def clip(name, data, moving):
    """The vehicle in its place: standing, or with the wheels going round as at the horse's trot, for a tool that looks at it."""
    times = np.linspace(0, TROT, int(TROT * FPS) + 1) if moving else np.array([0.0, 1.0])
    still = np.repeat(np.eye(4)[None], len(times), 0)
    t = times / TROT * (1 if moving else 0)
    turned = {b: 2 * math.pi * round(SPEED * TROT / UNITS / (2 * math.pi * r) * SPOKES) / SPOKES * t for b, (r, _q) in wheels(name).items()}
    return travel(name, data, name + ("_walk" if moving else "_idle"), times, still, still if name in HINGE else None, turned)


def attached(name, model_file, clips):
    """The anim file of a horse or a coachman hung from a vehicle. A name has one clip, or several with their weights: the game
    draws one of them when the vehicle's own clip begins, and repeats it until that one ends."""
    rows = ""
    for k, c in clips:
        rows += f"\n  <anim>{k}"
        for file, weight in ([(c, None)] if isinstance(c, str) else c):
            rows += f"""
    <assetreference type="GrannyAnim">
      <file>{file}</file>{f"{chr(10)}      <weight>{weight}</weight>" if weight else ""}
    </assetreference>"""
        rows += f"\n    <component>{name}</component>\n  </anim>"
    return f"""<?xml version="1.0" encoding="utf-8"?>

<animfile>
  <component>{name}
    <assetreference type="GrannyModel">
      <file>{model_file}</file>
    </assetreference>
  </component>{rows}
</animfile>
"""


def gait(clip):
    """What the horse does in a clip: it trots, or stands as the game's own horses do, still or with a move of its head or of a
    leg. All of these begin and end in the same pose; the `generic` ones hardly move, and one of them never stops nodding."""
    gaits = "animation_library\\cavalry\\horse_"
    if clip == "Walk" or clip in GO:
        return gaits + "trot"
    return [(gaits + "idle_" + k, w) for k, w in (("a", 20), ("c", 15), ("d", 30), ("f", 15), ("h", 20))]


def anim_file(name, art, data, swap=None, clips=None):
    """A vehicle's anim file. What hangs from it does so by its root: by `Bip01`, the game seats a coachman a quarter of a turn to
    the side. swap: (texture, the one in its place); clips: [(name of the anim, file)], its own two if none."""
    names = [b for b in ga.Rig.of(gr2.load(data).root()).names if "attach" in b]
    who = lambda b: REINED if "horse" in b else "western_passenger_" + b[-1] if "passenger" in b else RIDER + b[-1] if "rider" in b else MOTORMAN if "motorman" in b else COACHMAN if name != "tram_horse" else COACHMAN + "_standing"
    hung = [(b, who(b)) for b in names]
    out = '<?xml version="1.0" encoding="utf-8"?>\n\n<animfile>\n'
    out += "".join(f"  <definebone>{b}</definebone>\n" for b in names)
    for what in dict.fromkeys(w for _b, w in hung):
        out += f"  <attachment>{what}\n    <component>{what}</component>\n    <include>{art}\\{what}.xml</include>\n  </attachment>\n"
    new = "" if not swap else f"\n      <replacetexture>\n        <from>{art}\\{swap[0]}</from>\n        <to>{art}\\{swap[1]}</to>\n      </replacetexture>"
    out += f"""  <component>{name}
    <assetreference type="GrannyModel">
      <file>{art}\\{name}</file>{new}
    </assetreference>
  </component>
"""
    for k, c in clips or [("Idle", f"{art}\\{name}_idle"), ("Bored", f"{art}\\{name}_idle"), ("Walk", f"{art}\\{name}_walk")]:
        out += f'  <anim>{k}\n    <assetreference type="GrannyAnim">\n      <file>{c}</file>\n    </assetreference>\n    <component>{name}</component>\n'
        out += "".join(f'    <attach a="{w}" frombone="" tobone="{b}" syncanims="1"/>\n' for b, w in hung) + "  </anim>\n"
    return out + "</animfile>\n"


def bound_clip(name, model, data, kneels=None):
    """A clip put on another model's skeleton. The game plays only the track group named after the model, and the seated clips are
    for figures named Bip01 while the townspeople are named bone_master (aoe3game/gr2_retarget.py). kneels: metres that a child
    is over the seat, to look out of the window; he keeps the length of his bones and only turns them as the clip does."""
    rig, anim = ga.Rig.of(gr2.load(model).root()), ga.Animation.load(data)
    times = np.linspace(0, anim.duration, max(2, round(anim.duration * FPS) + 1))
    poses = [rig.pose(anim, t) for t in times]
    if kneels is not None:
        axes, metre = gr2_skin.basis_matrix(*gr2_mesh.read(model)["basis"])
        for p in poses:
            turns = _locals(rig.parents, p)
            up = np.linalg.solve(p[0][:3, :3], axes.T @ (0, 0, kneels / metre))
            for k, parent in enumerate(rig.parents):
                if parent > 0:
                    turns[k] = np.vstack([np.c_[turns[k][:3, :3], ga.frame(*rig.rest[k])[:3, 3]], (0, 0, 0, 1)])
                elif parent == 0:
                    turns[k] = turns[k].copy()
                    turns[k][:3, 3] += up
                p[k] = turns[k] if parent < 0 else p[parent] @ turns[k]
    tracks = []
    for k, (b, parent) in enumerate(zip(rig.names, rig.parents)):
        pq = [ga.split(p[k] if parent < 0 else np.linalg.inv(p[parent]) @ p[k]) for p in poses]
        tracks.append((b, times, np.array([x[0] for x in pq]), np.array([x[1] for x in pq])))
    out = ga.animation_file(name, times[-1], rig.names[0], tracks, basis=rig.basis, timestep=float(times[1]))
    back = ga.Animation.load(out)
    worst = max(np.abs(np.array(rig.pose(back, t)) - np.array(p)).max() for t, p in zip(times, poses))
    if not gr2.crc_ok(out) or worst > 5e-3:
        raise RuntimeError(f"{name}: read back {worst:.4f} from what was written")
    return out


# The coachman's whip. It is a mesh and bones of his own model, and its motion a part of his clips: the game draws one clip of a list by
# chance, and a whip hung as a unit of its own would draw another. Points in the file's units (a man is 2 of them tall): x to his right,
# y up, z ahead; along the whip, y from its butt.
WHIP_BONES = [("bone_whip", 0.0), ("bone_whip_stick", .80), ("bone_whip_lash1", 1.50), ("bone_whip_lash2", 1.68), ("bone_whip_lash3", 1.86), ("bone_whip_lash4", 2.04)]
# rings: (along, radius, corners, the picture's column in the texture of the game's own whip): stick, silver collar, thong
WHIP_RINGS = [(.05, .024, 4, 33), (.09, .028, 4, 36), (.34, .027, 4, 40), (.341, .032, 4, 64), (.40, .032, 4, 68), (.401, .022, 4, 40), (.80, .020, 4, 46), (1.15, .017, 4, 50), (1.50, .014, 4, 54),
              (1.50, .015, 3, 54), (1.68, .015, 3, 56), (1.86, .014, 3, 57), (2.04, .012, 3, 58), (2.24, .005, 3, 59)]
WHIP_ROWS = (117, 126)                                      # and its rows, of 128 pixels each way
# how far each bone hangs from the one before it, degrees; how fast it follows it, radians a second; how soon it comes to rest
HANGS, FOLLOWS, SETTLES = (0, 2, 62, 40, 24, 14), (0, 75, 22, 17, 14, 12), (0, .8, .5, .5, .5, .55)
CRACK = 2.0                                                 # seconds: two of his driving clip, which goes on below his waist
# Seconds of the clip he has while the horse trots, and those when a crack begins in it. The game draws among several clips of a name only
# once, when the vehicle sets off (seen in the game), and a stretch of street lasts up to a minute and a half: a crack of its own was hardly
# ever drawn. A vehicle crosses the picture in 7 to 15 seconds.
# When it begins is chosen for Madrid: the tram's while it passes the gate, a carriage's while it is seen from the side.
ROUND, CRACKS = 8, {"seated": (6,), "standing": (3,)}
STROKE = [                                                  # (second, his right hand, the side his elbow keeps to, his wrist ahead and his forearm out, degrees)
    (.00, (.26, .22, .45), (.27, .32, .16), 0, 0), (.36, (.36, .60, .44), (.40, .40, .22), 8, 14), (.62, (.35, .98, .20), (.40, .66, .34), 14, 19),
    (.80, (.34, 1.01, .16), (.40, .68, .34), 13, 19), (.90, (.32, .90, .46), (.38, .62, .44), 25, 11), (1.00, (.34, .58, .66), (.34, .52, .44), 52, 14),
    (1.12, (.34, .48, .67), (.34, .46, .40), 62, 16), (1.45, (.30, .31, .53), (.29, .32, .24), 24, 8), (1.80, (.26, .22, .45), (.27, .32, .16), 0, 0), (2.0, (.26, .22, .45), (.27, .32, .16), 0, 0)]
# the same on his feet, from his hips, and the last two: how high the stick points and how far to his right, degrees
STANDING_STROKE = [
    (.00, (.273, .170, .363), (.32, .27, .10), 66, 12), (.36, (.315, .360, .455), (.37, .32, .15), 70, 20), (.62, (.345, .430, .450), (.41, .36, .15), 72, 32), (.80, (.345, .440, .445), (.41, .36, .15), 72, 32),
    (.90, (.320, .400, .480), (.38, .34, .18), 52, 14), (1.00, (.295, .320, .500), (.35, .30, .18), 28, 0), (1.12, (.285, .270, .500), (.33, .28, .17), 16, -4), (1.45, (.280, .200, .410), (.32, .27, .12), 50, 6),
    (1.80, (.273, .170, .363), (.32, .27, .10), 66, 12), (CRACK, (.273, .170, .363), (.32, .27, .10), 66, 12)]
ON_THE_STAIRS = (-.375, .140, .290), (-.36, .24, .02)       # his left hand, and the side of its elbow
LEANS = .30                                                 # how much of the game's own stroke (a rider's) his back takes, and the second of it that he is in:
STROKE_BACK = [(0, 0), (.12, 0), (.66, .28), (.78, .30), (1.02, .50), (1.16, .53), (CRACK, .53)]
STROKE_IN = [(0, 0), (.10, 0), (.34, 1), (1.40, 1), (1.80, 0), (CRACK, 0)]                # the stroke in, over his driving
STROKE_TAUT = [(0, 0), (.55, 0), (.85, .75), (1.0, 1), (1.22, .9), (1.75, 0), (CRACK, 0)]     # the lash pulled straight
STROKE_OUT = [(0, 1), (.12, 0), (1.45, 0), (1.93, 1), (CRACK, 1)]                         # the lash back in its driving loop


def _between(keys, t):
    for (a, p), (b, q) in zip(keys, keys[1:]):
        if t <= b:
            u = max(0.0, (t - a) / (b - a))
            return p + (q - p) * u * u * (3 - 2 * u)
    return keys[-1][1]


def _path(keys, t):
    """Every column of the keys at t, by a cubic that never goes past a key (Fritsch and Carlson's)."""
    x, y = keys[:, 0], keys[:, 1:]
    h = np.diff(x)[:, None]
    d, m = np.diff(y, axis=0) / h, np.zeros_like(y)
    for i in range(1, len(x) - 1):
        a, b, w1, w2 = d[i - 1], d[i], 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
        same = a * b > 0
        m[i] = np.where(same, (w1 + w2) / (w1 / np.where(same, a, 1) + w2 / np.where(same, b, 1)), 0)
    i = int(np.clip(np.searchsorted(x, t, side="right") - 1, 0, len(x) - 2))
    k = h[i, 0]
    u = (t - x[i]) / k
    return (2 * u**3 - 3 * u * u + 1) * y[i] + (u**3 - 2 * u * u + u) * k * m[i] + (3 * u * u - 2 * u**3) * y[i + 1] + (u**3 - u * u) * k * m[i + 1]


def _unit(v):
    return v / np.linalg.norm(v)


def _about(axis, degrees):
    return ga.quat_matrix(ga.axis_quat(axis, degrees))


def _onto(a, b):
    """The shortest turn from one direction to another."""
    a, b = _unit(a), _unit(b)
    v = np.cross(a, b)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k / (1 + a @ b)


def _mix(a, b, u):
    return ga.quat_matrix(ga.slerp(ga.matrix_quat(a), ga.matrix_quat(b), u))


def _aim(high, right):
    """The direction that points so high and so far to the right, degrees."""
    a, b = math.radians(high), math.radians(right)
    return np.array([math.cos(a) * math.sin(b), math.sin(a), math.cos(a) * math.cos(b)])


def _locals(parents, worlds):
    return [worlds[i] if p < 0 else np.linalg.inv(worlds[p]) @ worlds[i] for i, p in enumerate(parents)]


def with_mesh(data, name, P, N, along, uv, T, on, rest, source=None):
    """A model with one more mesh, that bends with its bones. on: for each corner [(bone, its share of 255)], four at most;
    rest: {bone: its place at rest}; source: the model whose first texture and shader it takes, or its own."""
    import struct
    from aoe3game import gr2_edit
    from aoe3game.gr2_types import Spec
    from aoe3game.gr2_write import Flat, serialize
    S = schema()
    names = [b for b in rest if any(b == q for h in on for q, _w in h)]
    v = np.zeros(len(P), np.dtype([(field, kind, n) for field, _t, kind, n in gr2_parts.PLAIN]))
    v["Position"], v["Normal"], v["Tangent"], v["TextureCoordinates0"] = P, N, along, uv
    for i, h in enumerate(on):
        for k, (b, w) in enumerate(h):
            v["BoneIndices"][i, k], v["BoneWeights"][i, k] = names.index(b), w
    doc = gr2.load(data)
    root = gr2_edit.copy_tree(doc)
    more = {"VertexDatas": [], "TriTopologies": [], "Meshes": []}
    if source is None:
        skin = root.values["Meshes"][0].values["MaterialBindings"][0].values["Material"]
    else:
        cache = {"materials": {}, "textures": {}, "copiers": {}}
        skin = gr2_parts._material(S, gr2.load(source).root().get("Meshes")[0].get("MaterialBindings")[0].get("Material"), cache)
        maps = [m.values["Map"] for m in skin.values["Maps"] if m.values.get("Map") is not None]
        more.update(Textures=list(cache["textures"].values()), Materials=[m for i, m in enumerate(maps) if all(m is not o for o in maps[:i])] + [skin])
    # of the file's own kind: some of the game's figures have one member more, and a list holds a single kind
    vd = W(root.values["VertexDatas"][0].spec, Vertices=Flat(Spec("VertexPWNTT", [(t, field, None, n) for field, t, _k, n in gr2_parts.PLAIN]), v.tobytes(), len(v)), VertexAnnotationSets=[])
    topo = W(S["TriTopology"], Groups=Flat(S["TriMaterialGroup"], struct.pack("<3i", 0, 0, len(T)), 1), Indices=[], Indices16=Flat(S["Int16"], np.asarray(T).astype("<u2").tobytes(), np.size(T)))
    holds = []
    for b in names:
        to = np.linalg.inv(rest[b])
        q = np.array([to[:3, :3] @ P[i] + to[:3, 3] for i, h in enumerate(on) if any(b == c and w for c, w in h)])
        holds.append(W(S["BoneBinding"], BoneName=b, OBBMin=tuple(q.min(0).tolist()), OBBMax=tuple(q.max(0).tolist()), TriangleIndices=[]))
    mesh = W(S["Mesh"], Name=name, PrimaryVertexData=vd, MorphTargets=[], PrimaryTopology=topo, MaterialBindings=[W(S["MaterialBinding"], Material=skin)], BoneBindings=holds,
             ExtendedData=W(S["UserProperties"], UserDefinedProperties=""))
    more.update(VertexDatas=[vd], TriTopologies=[topo], Meshes=[mesh])
    for field, new in more.items():
        root.values[field] = [*root.values[field], *new]
    whole = root.values["Models"][0]
    whole.values["MeshBindings"] = [*whole.values["MeshBindings"], W(S["ModelMeshBinding"], Mesh=mesh)]
    out = serialize(root, type_tag=doc.c.type_tag)
    gr2_edit.copy_tree(gr2.load(out))                       # every object of the new file is read back
    return out


def with_whip(model, source, grip):
    """The coachman's model with a whip in his right hand. model, source: uncompressed .gr2 bytes, his and that of a whip of the game,
    whose texture and shader it takes; grip: 4 x 4, the whip in his hand's frame, as the game's riders hold theirs."""
    frames = [np.eye(4) for _b in WHIP_BONES]
    for m, (_b, along) in zip(frames, WHIP_BONES):
        m[1, 3] = along
    hung = lambda i: grip if i == 0 else np.linalg.inv(frames[i - 1]) @ frames[i]
    data = gr2_parts.add_bones(model, [(b, WHIP_BONES[i - 1][0] if i else "Bip01 R Hand", hung(i), frames[i]) for i, (b, _a) in enumerate(WHIP_BONES)])
    P, uv, on, T = [], [], [], []
    at = [a for _b, a in WHIP_BONES]
    for k, (along, r, n, column) in enumerate(WHIP_RINGS):
        first = len(P)
        i = max(j for j, a in enumerate(at) if a <= along)
        halves = i > 0 and abs(along - at[i]) < 1e-6        # at a joint both sides hold it
        for j in range(n + 1):
            a = 2 * math.pi * j / n
            P.append((r * math.cos(a), along, r * math.sin(a)))
            uv.append(((column + .5) / 128, (WHIP_ROWS[0] + (WHIP_ROWS[1] - WHIP_ROWS[0]) * j / n) / 128))
            on.append((i, i - 1, 128) if halves else (i, 0, 0))
        if k and WHIP_RINGS[k - 1][2] == n:
            for j in range(n):
                a, b = first - n - 1 + j, first + j
                T += [(a, b, a + 1), (a + 1, b, b + 1)]
    last = len(P)
    P.append((0, WHIP_RINGS[0][0], 0))                      # the butt, which rests on his thigh while he drives
    uv.append(uv[0])
    on.append((0, 0, 0))
    T += [(last, j, j + 1) for j in range(WHIP_RINGS[0][2])]
    P, uv, T = np.array(P, float), np.array(uv), np.array(T)
    N = np.stack([P[:, 0], np.zeros(len(P)), P[:, 2]], 1)
    N[last] = (0, -1, 0)
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
    if gr2_parts.face_normals_ok(P, N, T) < .99:
        raise RuntimeError("the whip is inside out")
    names = [b for b, _a in WHIP_BONES]
    return with_mesh(data, "whip", P, N, (0, 1, 0), uv, T, [[(names[a], 255 - w), (names[b], w)] for a, b, w in on], dict(zip(names, frames)), source)


class Coachman:
    """The clips of the coachman with his whip: the one he drives in, and a crack, which begins and ends in it. Seated he is the driver of
    the game's stagecoach: his seat, his legs and his left hand stay that driver's, and his back follows the stroke the game gives a
    rider with a whip. His arm does not: that rider's goes a metre behind his back, where a brougham has its cabin. stands: the tram's
    driver, on his feet as the townsman, without that one's sway: his left hand holds the edge of the stairs beside him, and the
    whip stays before the deck over his head."""

    def __init__(self, model, drive, stroke, stands=None):
        root = gr2.load(model).root()
        self.rig, self.drive, self.stroke = ga.Rig.of(root), ga.Animation.load(drive), ga.Animation.load(stroke)
        self.at = self.rig.index
        self.whip = [self.at[b] for b, _a in WHIP_BONES]
        self.keys = np.array([[t, *hand, *elbow, a, b] for t, hand, elbow, a, b in (STANDING_STROKE if stands else STROKE)])
        self.upright = self.rig.pose(self.stroke, 0)[self.at["bip01 spine1"]][:3, :3]
        self.feet = None
        if stands:                                          # our clips have no scale, so that of his root goes into his height
            self.feet = _locals(self.rig.parents, self.rig.pose(ga.Animation.load(stands), 0))
            self.feet[self.at["bip01"]] = self.feet[self.at["bip01"]].copy()
            self.feet[self.at["bip01"]][:3, 3] *= root.get("Models")[0].get("Skeleton").get("Bones")[0].get("Transform")["scale_shear"][0]

    def bend(self, out, as_in, side, hand, elbow):
        """Puts a hand of the pose out at a place, with the elbow to a side; the arm is that of the pose as_in, bent and turned."""
        u, f, g = (self.at[f"bip01 {side} {b}"] for b in ("upperarm", "forearm", "hand"))
        shoulder = out[u][:3, 3]
        upper, fore = as_in[f][:3, 3] - as_in[u][:3, 3], as_in[g][:3, 3] - as_in[f][:3, 3]
        a, b, d = np.linalg.norm(upper), np.linalg.norm(fore), np.linalg.norm(hand - shoulder)
        if d > (a + b) * .995:
            raise RuntimeError(f"his {side} hand is out of his reach: {d:.3f} of {a + b:.3f}")
        way, along = (hand - shoulder) / d, (a * a - b * b + d * d) / (2 * d)
        aside = _unit((elbow - shoulder) - way * ((elbow - shoulder) @ way))
        elbow = shoulder + way * along + aside * math.sqrt(a * a - along * along)
        axes = lambda x, y: np.stack([_unit(x), _unit(np.cross(x, y)), np.cross(_unit(x), _unit(np.cross(x, y)))], 1)
        bent, was = (elbow - shoulder, hand - elbow), (upper, fore)
        for bone, k in ((u, 0), (f, 1)):                    # both keep the elbow's hinge where it is in the arm
            hinge = lambda x, h: np.stack([_unit(x), h, np.cross(_unit(x), h)], 1)
            out[bone][:3, :3] = hinge(bent[k], axes(*bent)[:, 1]) @ hinge(was[k], axes(*was)[:, 1]).T @ as_in[bone][:3, :3]
        out[f][:3, 3], out[g][:3, 3] = elbow, hand
        out[g][:3, :3] = out[f][:3, :3] @ as_in[f][:3, :3].T @ as_in[g][:3, :3]
        return bent[1]

    def rest(self, t):
        """His bones at second t when he only drives."""
        sat = self.rig.pose(self.drive, t % self.drive.duration)
        if self.feet is None:
            return sat
        out = []
        for i, (name, p) in enumerate(zip(self.rig.names, self.rig.parents)):
            m = self.feet[i].copy() if p < 0 else out[p] @ self.feet[i]
            if name.lower().endswith(("upperarm", "forearm", "hand")):
                m[:3, :3] = sat[i][:3, :3]
            out.append(m)
        hips = out[self.at["bip01"]][:3, 3]
        self.bend(out, [m.copy() for m in out], "l", hips + ON_THE_STAIRS[0], hips + ON_THE_STAIRS[1])
        g = self.at["bip01 r hand"]
        out[g][:3, :3] = _onto(out[g][:3, :3] @ self.feet[self.whip[0]][:3, 1], _aim(*self.keys[0, 7:])) @ out[g][:3, :3]
        for i in self.whip:
            out[i] = out[self.rig.parents[i]] @ self.feet[i]
        return out

    def body(self, t, cracks):
        """His bones at second t, the whip's still at rest in his hand."""
        rig, at = self.rig, self.at
        sat = self.rest(t)
        w = _between(STROKE_IN, t) if cracks else 0
        if w == 0:
            return sat
        own, out = _locals(rig.parents, sat), []
        lean = _mix(np.eye(3), rig.pose(self.stroke, _between(STROKE_BACK, t))[at["bip01 spine1"]][:3, :3] @ self.upright.T, LEANS * w / 2)
        for i, (name, p) in enumerate(zip(rig.names, rig.parents)):
            m = own[i].copy() if p < 0 else out[p] @ own[i]
            if name in ("Bip01 Spine", "Bip01 Spine1"):
                m[:3, :3] = lean @ m[:3, :3]
            if name.endswith("Thigh"):                      # which hang from his back, not from his hips
                m = sat[i].copy()
            if name == "Bip01 Head":                        # he keeps looking at the horse
                m[:3, :3] = _mix(m[:3, :3], sat[i][:3, :3], .8)
            out.append(m)
        key, hips = _path(self.keys, t), 0 if self.feet is None else sat[at["bip01"]][:3, 3]
        for side in "lr":
            hand, elbow = sat[at[f"bip01 {side} hand"]][:3, 3], sat[at[f"bip01 {side} forearm"]][:3, 3]
            if side == "r":
                hand, elbow = hand * (1 - w) + (hips + key[:3]) * w, elbow * (1 - w) + (hips + key[3:6]) * w
            fore = self.bend(out, sat, side, hand, elbow)
            g = at[f"bip01 {side} hand"]
            if side == "l":
                out[g][:3, :3] = sat[g][:3, :3]
                continue
            stick = own[self.whip[0]][:3, 1]
            if self.feet is None:
                m = _about(_unit(fore), -key[7] * w) @ out[at["bip01 r forearm"]][:3, :3] @ _locals(rig.parents, sat)[g][:3, :3]
                out[g][:3, :3] = _about(_unit(np.cross(m @ stick, fore)), key[6] * w) @ m
            else:
                out[g][:3, :3] = _onto(out[g][:3, :3] @ stick, _unit(sat[g][:3, :3] @ stick * (1 - w) + _aim(*key[6:8]) * w)) @ out[g][:3, :3]
        for i in self.whip:
            out[i] = out[rig.parents[i]] @ own[i]
        return out

    def lashed(self, times, cracks):
        """[bones] at times, evenly spaced: the body, and the whip, each of whose bones follows the one before it as on a spring."""
        poses, step, tries = [self.body(t, cracks and t >= 0) for t in times], times[1] - times[0], 8
        down, state, before = np.array([0, -1.0, 0]), None, poses[0][self.whip[0]][:3, 1]
        for t, pose in zip(times, poses):
            taut, now = _between(STROKE_TAUT, t) if cracks and t >= 0 else 0, pose[self.whip[0]][:3, 1]
            for k in range(tries):
                ahead, new = _unit(before + (now - before) * (k + 1) / tries), []
                for i in range(1, len(self.whip)):
                    axis, left = np.cross(ahead, down), math.acos(np.clip(ahead @ down, -1, 1))
                    to = ahead if np.linalg.norm(axis) < 1e-6 else _about(_unit(axis), min(HANGS[i] * (1 - taut), math.degrees(left))) @ ahead
                    if state is None:
                        x, v = to, np.zeros(3)
                    else:
                        (x, v), f, dt = state[i - 1], FOLLOWS[i] * (1 + .6 * taut), step / tries
                        v = v + dt * (f * f * (to - x) - 2 * SETTLES[i] * f * v)
                        x = _unit(x + dt * v)
                        v = v - x * (v @ x)
                    new.append((x, v))
                    ahead = x
                state = new
            before = now
            for i, (x, _v) in zip(self.whip[1:], state):
                m = pose[self.rig.parents[i]] @ ga.frame(*self.rig.rest[i])
                m[:3, :3] = _onto(m[:3, 1], x) @ m[:3, :3]
                pose[i] = m
        return poses

    def poses(self, cracks):
        """(times, [bones]) of a clip. The driving is taken after some seconds, when the lash swings the same in every loop."""
        long = self.drive.duration
        n = round(long * FPS)
        loop = self.lashed(np.arange(-8 * n, n + 1) / FPS, False)[8 * n:]
        if not cracks:
            return np.arange(n + 1) / FPS, loop
        times = np.arange(-4 * n, round(CRACK * FPS) + 1) / FPS
        out = self.lashed(times, True)[4 * n:]
        for k, pose in enumerate(out):
            w, calm = _between(STROKE_OUT, k / FPS), _locals(self.rig.parents, loop[k % n])
            mine = _locals(self.rig.parents, pose)
            for i in self.whip[1:]:
                m = mine[i].copy()
                m[:3, :3] = _mix(m[:3, :3], calm[i][:3, :3], w)
                pose[i] = pose[self.rig.parents[i]] @ m
        whole = [loop[k % n] for k in range(ROUND * FPS + 1)]
        for start in CRACKS["seated" if self.feet is None else "standing"]:                                # each begins and ends in the driving
            whole[start * FPS:start * FPS + len(out)] = out
        return np.arange(len(whole)) / FPS, whole

    def clip(self, name, cracks=False):
        """The bytes of a clip of his, for his model alone: he drives, or he drives and cracks his whip now and then."""
        times, poses = self.poses(cracks)
        tracks = []
        for i, b in enumerate(self.rig.names):
            pq = [ga.split(_locals(self.rig.parents, p)[i]) for p in poses]
            tracks.append((b, *thin(times, np.array([x[0] for x in pq]), np.array([x[1] for x in pq]), .0005, .002)))
        out = ga.animation_file(name, float(times[-1]), self.rig.names[0], tracks, basis=self.rig.basis, timestep=1 / FPS)
        back = ga.Animation.load(out)
        worst = max(np.abs(np.array(self.rig.pose(back, t)) - np.array(p)).max() for t, p in zip(times, poses))
        if not gr2.crc_ok(out) or worst > .02:
            raise RuntimeError(f"{name}: read back {worst:.4f} from what was written")
        return out


def coachman(copy):
    """{file: bytes}: the coachman with his whip and his clips, two seated and two on his feet, from the game's files (*_whip: with the
    cracks); and what gives another figure with his bones the same whip."""
    cav, riders = "animation_library\\cavalry\\", "units\\cavalry\\oprichnik\\oprichnik_1age_rider.gr2"
    stroke = copy.expanded(cav + "rider_attack_whip_a.gr2")
    rider = ga.Rig.of(gr2.load(copy.expanded(riders)).root())
    held = rider.by_name(rider.pose(ga.Animation.load(stroke), 0))
    man, whip = copy.expanded(_TOWN + "upper_class_male\\upper_class_male.gr2"), copy.expanded(_TOWN + "russian_cops\\russian_cop_1_whip.gr2")
    grip = np.linalg.inv(held["bip01 r hand"]) @ held["bip01 prop1"]
    model = with_whip(man, whip, grip)
    out = {COACHMAN + ".gr2": model}
    for name, stands in ((COACHMAN + "_drive", None), (COACHMAN + "_standing", copy.expanded("animation_library\\homecity\\2_leg_idle\\human_idle_homecity_male_a.gr2"))):
        he = Coachman(model, copy.expanded(SEATED["drive"] + ".gr2"), stroke, stands)
        crack = COACHMAN + ("_standing_whip" if stands else "_whip")
        out.update({name + ".gr2": he.clip(name), crack + ".gr2": he.clip(crack, True)})
    return out, lambda other: with_whip(other, whip, grip)


def rider(data, clips, name, bone, holes, count, spans=None, moments=16):
    """A figure (its file) as it rides at a bone of a vehicle: without the triangles that nobody sees there in any moment of its
    clips, or that would come through the wall, and the rest made fewer, its head, its hat and its hands left as they are. holes: the alpha
    of the vehicle's texture. name, holes: also several, for one who drives any of them. spans: (first second, seconds) to look at in each clip, all of it if not given. The whip of a coachman is
    left as it is. (bytes, triangles before, triangles after)"""
    vehicles = {name: holes} if isinstance(name, str) else dict(zip(name, holes))
    model, root = gr2_mesh.read(data), gr2.load(data).root()
    q = next(m for m in model["meshes"] if m["name"] != "whip")
    rig, anims, skeleton = ga.Rig.of(root), [ga.Animation.load(c) for c in clips], gr2_skin.skeletons(root)[0]
    axes, metre = gr2_skin.basis_matrix(*model["basis"])
    worlds = [dict(zip(rig.names, rig.pose(anim, t))) for anim, (first, long) in zip(anims, spans or [(0, a.duration) for a in anims])
              for t in first + np.arange(moments) / moments * long]
    mask = False
    for vehicle, clear in vehicles.items():                 # seen on any of them
        v = V.VEHICLES[vehicle]()
        p, uv, tri, _bone, _part = v.mesh()
        a = math.radians(v.turns.get(bone, 0.0))
        turn = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
        poses = np.array([gr2_skin.deform(q["file_positions"], q["vertex_bones4"], q["vertex_weights4"], q["skin_names"], skeleton, w) @ axes.T * metre @ turn + v.bones[bone] for w in worlds])
        corners = poses[:, np.asarray(q["triangles"]).reshape(-1, 3)]
        mask = mask | hc_hidden.seen(corners, p[tri], uv[tri], clear)
    low = corners[..., 2].min((0, 2))
    loose = low < np.sort(low)[12] - .3                     # the maid's skirt has corners bound to the root: seated, a spike hangs from it
    if loose.sum() < 12:
        mask &= ~loose
    weights, bones = np.asarray(q["vertex_weights4"], float), np.asarray(q["vertex_bones4"])
    fine = [i for i, b in enumerate(q["skin_names"]) if any(k in b.lower() for k in ("head", "hand", "finger", "ponytail"))]
    share = (weights * np.isin(bones, fine)).sum(1) > .5 * weights.sum(1)
    if name == "tram_electric":                             # a skirt that hardly comes over the floor is a loose rag; a hand is not
        top = corners[..., 2].max((0, 2))
        mask &= (top > V.SILL + .2) | (top > V.SILL) & share[np.asarray(q["triangles"]).reshape(-1, 3)].any(1)
        mask &= ~(np.abs(corners[..., 0]) > V.WALL).any((0, 2))
    part = next(m for m in gr2_parts.mesh_parts(data) if m["name"] == q["name"])
    place = np.unique(np.asarray(part["positions"], float).round(4), axis=0, return_inverse=True)[1].ravel()
    out, _n, left = reduce_mesh.reduce_mesh(gr2_parts.cut_triangles(data, q["name"], mask), q["name"], count, poses[::2] / metre, set(place[share].tolist()))
    return out, len(mask), left


def drives(clip, rests, cracks):
    """What the coachman does in a clip: he drives, and while the horse trots he also cracks his whip over its back now and then."""
    return cracks if clip == "Walk" or clip in GO else rests


# ---------------------------------------------------------------- the reins: a flat strap at each side of a horse, from the bit to his left hand
# On the horse, which lowers and turns its head: from the bit along its neck to a point over its saddle that stays still. From there on
# they are the vehicle's, to the hand. Both have the leather of the horse's own harness. A city's cameras look down 6 to 24 degrees and
# along any street, so the straps face outwards and up: neither from the side nor from the front are they seen by their edge.
STRAP, FACES = .09, 25                                      # metres wide; degrees that they look up
LEATHER = ((.566, .746), (.1143, .1436))                    # a strap of the harness in the horse's texture: along it and across it
STOCK_HORSE = "units\\trade\\trade_stagecoach_horse"
# The horse's own shine (the red of its bump map) is made for the light of a match. Under a city's sun its coat, 24 of 255, looks like
# metal: here the coat has none, the leather hardly any and the buckles a third.
HORSE_BUMP, DULL = "western_horse_b", (35, .45, 45)         # taken off, what is left of the rest, and the most there is
# (right of the middle, up, ahead) in the file's units; the bones beside it, whose shares make 255; how much it looks up there; and whether
# the piece from there on has its inner side too: along the neck, which hides it, it has not
HORSE_REIN = [((.155, 2.141, 1.345), (("Head", 255),), 7, False), ((.203, 2.116, 1.156), (("Head", 219), ("Neck Upper", 36)), 7, False),
              ((.276, 2.066, .791), (("Neck Lower", 141), ("Chest", 114)), 7, True), ((.194, 1.985, .200), (("Master", 255),), FACES, True)]
# his left palm, metres from the bone that he hangs from: his seated clip moves it 2 cm, and the one on his feet not at all
HAND = {"tram_horse": (.596, -.55, 2.01), "": (.398, -.832, .374)}
# where the straps of each vehicle go between the saddle and the hand, (side, y, z) metres, and how much each piece hangs in its middle
REINS = {"tram_horse": ((), (0,)), "brougham": ((), (.09,)), "hansom": (((.27, -.74, 4.50),), (.09, 0))}


def _straps(paths, width, up=None, inner=None):
    """A flat strap along each of two paths in the file's axes, the right one and the left one: (corners, normals, directions, uvs,
    triangles, the (path, point) of each corner). up: how much it looks up at each point; inner: whether each piece has an inner side."""
    P, N, D, uv, T, at = [], [], [], [], [], []
    us, vs = LEATHER
    for w, path in enumerate(paths):
        path = np.asarray(path, float)
        step = np.diff(path, axis=0)
        step /= np.linalg.norm(step, axis=1)[:, None]
        for face in (1, -1):
            has = [face > 0 or inner is None or inner[k] for k in range(len(step))]
            for k, p in enumerate(path):
                if not any(has[max(k - 1, 0):k + 1]):
                    continue
                a = math.radians(up[k] if up else FACES)
                d = _unit(step[max(k - 1, 0)] + step[min(k, len(step) - 1)])
                n = np.array([math.cos(a) * (1, -1)[w], math.sin(a), 0])
                n = _unit(n - d * (n @ d))
                for j, side in enumerate((-1, 1)):
                    P.append(p + np.cross(n, d) * side * width / 2)
                    N.append(n * face)
                    D.append(d)
                    uv.append((us[k % 2], vs[j]))
                    at.append((w, k))
                if k and has[k - 1]:
                    q = len(P) - 4
                    T += [(q, q + 1, q + 2), (q + 1, q + 3, q + 2)] if face > 0 else [(q, q + 2, q + 1), (q + 1, q + 2, q + 3)]
    P, N, D, uv, T = (np.array(x) for x in (P, N, D, uv, T))
    if gr2_parts.face_normals_ok(P, N, T) < .5:
        T = T[:, ::-1]
    if gr2_parts.face_normals_ok(P, N, T) < .99:
        raise RuntimeError("a strap is inside out")
    return P, N, D, uv, T, at


def dull_shine(bump):
    """The horse's bump map (H x W x 4, as the game packs it) with the shine of a real coat."""
    off, share, most = DULL
    out = np.array(bump)
    out[..., 0] = np.clip((out[..., 0].astype(float) - off) * share, 0, most).round()
    return out


def with_bump(model, path):
    """A model with every bump map changed for that one."""
    from aoe3game import gr2_edit
    doc = gr2.load(model)
    root = gr2_edit.copy_tree(doc)
    found = [t for t in root.values["Textures"] if t.values["FromFileName"].lower().endswith("_b.ddt")]
    if not found:
        raise ValueError("the horse's model has no bump map")
    for t in found:
        t.values["FromFileName"] = path
    return gr2_parts.gr2_write_serialize(root, doc)


def horse_with_reins(model):
    """The horse's model (uncompressed bytes) with the straps from its bit to over its saddle. Its bones stay as they are, so the game's
    clips play on it."""
    P, N, D, uv, T, at = _straps([[np.array(q) * (s, 1, 1) for q, *_r in HORSE_REIN] for s in (1, -1)], STRAP * UNITS, [q[2] for q in HORSE_REIN], [q[3] for q in HORSE_REIN])
    rig = ga.Rig.of(gr2.load(model).root())
    name = {b.lower(): b for b in rig.names}
    return with_mesh(model, "reins", P, N, D, uv, T, [[(name["hs bone " + b.lower()], w) for b, w in HORSE_REIN[k][1]] for _s, k in at], dict(zip(rig.names, rig.rest_worlds())))


def rein_paths(name):
    """The straps of a vehicle, right and left of each horse: [[(place, metres; the share of it that goes with the driver's seat, the rest goes with the horse)]]."""
    places = pieces(name)[1]
    via, sag = REINS[name]
    x, up, ahead = HORSE_REIN[-1][0]                        # from a little ahead of where the horse's end, which is 10 cm further back when it stands
    out = []
    for horse, s in ((b, s) for b in places if "horse" in b for s in (-1, 1)):      # metres have his right at -x
        hand = places["bone_attach_driver"][0] + HAND.get(name, HAND[""]) + (s * .02, 0, 0)
        stops = [places[horse][0] + (s * x / UNITS, -(ahead + .04) / UNITS, up / UNITS), *(np.array((s * q[0], *q[1:])) for q in via), hand]
        path = [stops[0]]
        for a, b, low in zip(stops, stops[1:], sag):
            path += [(a + b) / 2 - (0, 0, low), b] if low else [b]
        far = np.linalg.norm(hand - path[0])
        out.append([(p, min(1.0, np.linalg.norm(p - path[0]) / far) ** 6) for p in path])      # the hinge is by the hand: with even shares they would bow in a bend
    return out


def with_reins(name, data, horse):
    """A vehicle's model with the straps from over each horse's saddle to the coachman's left hand. horse: the horse's model, whose leather they are."""
    paths = rein_paths(name)
    body, team = "bone_master", HINGE.get(name, ("bone_master",))[0]
    P, N, D, uv, T, at = [], [], [], [], [], []
    for i in range(0, len(paths), 2):
        *new, tri, where = _straps([gr2_scene.to_file([p for p, _s in path], UNITS) for path in paths[i:i + 2]], STRAP * UNITS)
        T.append(tri + sum(map(len, P)))
        at += [(i + t, k) for t, k in where]
        for all_of, some in zip((P, N, D, uv), new):
            all_of.append(some)
    P, N, D, uv, T = map(np.concatenate, (P, N, D, uv, T))
    on = []
    for t, k in at:
        w = round(255 * paths[t][k][1])
        on.append([(body, 255)] if body == team or w == 255 else [(team, 255 - w), (body, w)] if w else [(team, 255)])
    rig = ga.Rig.of(gr2.load(data).root())
    return with_mesh(data, "reins", P, N, D, uv, T, on, dict(zip(rig.names, rig.rest_worlds())), horse), len(T)


def write(sheets, out, art, game, textures=None):
    """All the files, into out (which stands for the folder art below the game's art). textures: a folder with the townspeople's."""
    os.makedirs(out, exist_ok=True)

    def save(f, data):
        with open(os.path.join(out, f), "wb") as fh:
            fh.write(data if isinstance(data, bytes) else data.replace("\n", "\r\n").encode("utf-8"))

    first = {v: v + "".join("_" + k for k in LOOKS.get(v, ())[:1]) for v in V.VEHICLES}
    for v, t in first.items():
        for k in LOOKS.get(v, ("",)):
            f = v + ("_" + k if k else "")
            a = np.asarray(Image.open(os.path.join(sheets, f + ".png")).convert("RGBA"))
            save(f + ".ddt", ddt.write_dxt(a, ddt.DXT5, alpha=1, refine=True))
            if f == t:                                      # the looks share the relief and the shine
                bump = ddt.normal_from_texture(a, strength=RELIEF)
                bump[..., 0] = np.asarray(Image.open(os.path.join(sheets, f + "_sheen.png")))
                save(f + "_b.ddt", ddt.write_normal_map(bump, mips=True))
    import tempfile

    import hc_scene
    import make_townspeople as town
    if textures:
        for who in dict.fromkeys(who for who, _how in [*PASSENGERS.values(), *RIDERS] if who != "gentleman_seated"):
            with open(os.path.join(textures, f"western_{who}.ddt"), "rb") as fh:
                save(f"western_{who}.ddt", fh.read())
        with open(os.path.join(textures, "western_gentleman.ddt"), "rb") as fh:
            man = town.mended(np.asarray(ddt.decode(fh.read()))[..., :3])
        for who, sheet in (("gentleman_seated", man), ("driver", town.livery(man)), ("coachman", town.coachman(man))):
            save(f"western_{who}.ddt", ddt.write_dxt(np.dstack([sheet.round(), np.full((128, 128), 255)]).astype(np.uint8), ddt.DXT1, refine=True))
    with tempfile.TemporaryDirectory(prefix="hcv_") as cache:
        copy = hc_scene.Copy(game, cache)
        every = [*PASSENGERS.values(), *RIDERS]
        figures = {who: town.model_file(copy, town.P.figure(copy, town.ABOARD.get(who, town.FILES.get(who))[0])[0], who, art, alone=True)
                   for who in dict.fromkeys(["driver", "coachman", *(SAME_BONES.get(who, who) for who, _how in every), *(who for who, _how in every)])}
        sitting = {}
        for who, how in dict.fromkeys((SAME_BONES.get(who, who), how) for who, how in every):
            name = f"western_{who}_{how}"
            sitting[who, how] = bound_clip(name, figures[who], copy.expanded(SEATED[how] + ".gr2"), kneels=.42 if who == "sailor_kid" else None)
            save(name + ".gr2", sitting[who, how])
        driving, armed = coachman(copy)
        for f, data in driving.items():
            save(f, data)
        save(MOTORMAN + "_drive.gr2", bound_clip(MOTORMAN + "_drive", figures["driver"], driving[COACHMAN + "_standing.gr2"]))
        holes = {t: np.asarray(Image.open(os.path.join(sheets, t + ".png")).convert("RGBA"))[..., 3] for t in ("tram_electric", "tram_horse", first["brougham"], "hansom")}
        seat = lambda who, how: (figures[who], [sitting[SAME_BONES.get(who, who), how]])
        stands = [driving[COACHMAN + k] for k in ("_standing.gr2", "_standing_whip.gr2")]
        people = [("tram_electric", f"{RIDER}{i + 1}", *seat(*q), f"bone_attach_rider_{i + 1}", SHOWN) for i, q in enumerate(RIDERS)]
        people += [("tram_electric", MOTORMAN, figures["driver"], stands[:1], "bone_attach_motorman", SHOWN)]
        people += [("tram_horse", f"western_passenger_{i}", *seat(*q), f"bone_attach_passenger_{i}", ABOARD) for i, q in PASSENGERS.items()]
        people += [("tram_horse", TRAM_COACHMAN, armed(figures["driver"]), stands, "bone_attach_driver", ABOARD)]
        carriages = ("brougham", "hansom")
        people += [(carriages, COACHMAN, armed(figures["coachman"]), [driving[COACHMAN + k] for k in ("_drive.gr2", "_whip.gr2")], "bone_attach_driver", ON_BOX)]
        for tram, f, body, clips, bone, count in people:
            sheet = holes[tram] if isinstance(tram, str) else [holes[first[t]] for t in tram]
            whip = {TRAM_COACHMAN: "standing", COACHMAN: "seated"}.get(f)
            data, before, left = rider(body, clips, tram, bone, sheet, count, [(0, 1), (CRACKS[whip][0], CRACK)] if whip else None)
            save(f + ".gr2", data)
            print(f"{f}: {left} triangles of {before}")
        shine = dull_shine(ddt.decode(copy.art.read("units\\trade\\stagecoach_horse_b.ddt")))
        save(HORSE_BUMP + ".ddt", ddt.write_normal_map(shine, mips=True))
        horse = with_bump(copy.expanded(STOCK_HORSE + ".gr2"), f"{art}\\{HORSE_BUMP}.ddt")
        save(REINED + ".gr2", horse_with_reins(horse))
    for name in V.VEHICLES:
        v = name
        data, n = model(name, f"{art}\\{first[v]}.ddt", f"{art}\\{first[v]}_b.ddt")
        if name in REINS:
            data, more = with_reins(name, data, horse)
            n += more
        save(name + ".gr2", data)
        save(name + "_idle.gr2", clip(name, data, False))
        save(name + "_walk.gr2", clip(name, data, True))
        for k in LOOKS.get(v, ("",)):
            save(name + ("_" + k if k else "") + ".xml", anim_file(name, art, data, (first[v], f"{v}_{k}") if k and f"{v}_{k}" != first[v] else None))
        print(f"{name}: {n} triangles, {len(data)} bytes")
    always = lambda c: [(k, c) for k in ("Idle", "Bored", "Walk", *GO, *STAND)]
    save(REINED + ".xml", attached(REINED, f"{art}\\{REINED}", [(k, gait(k)) for k, _c in always("")]))
    he = f"{art}\\{COACHMAN}"
    for name, body, rests, cracks in ((COACHMAN, he, "_drive", "_whip"), (COACHMAN + "_standing", f"{art}\\{TRAM_COACHMAN}", "_standing", "_standing_whip")):
        save(name + ".xml", attached(name, body, [(k, drives(k, he + rests, he + cracks)) for k, _c in always("")]))
    for i, (who, how) in PASSENGERS.items():
        f = f"western_passenger_{i}"
        save(f + ".xml", attached(f, f"{art}\\{f}", always(f"{art}\\western_{SAME_BONES.get(who, who)}_{how}")))
    for i, (who, how) in enumerate(RIDERS):
        save(f"{RIDER}{i + 1}.xml", attached(f"{RIDER}{i + 1}", f"{art}\\{RIDER}{i + 1}", always(f"{art}\\western_{SAME_BONES.get(who, who)}_{how}")))
    save(MOTORMAN + ".xml", attached(MOTORMAN, f"{art}\\{MOTORMAN}", always(f"{art}\\{MOTORMAN}_drive")))
