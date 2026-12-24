# SPDX-License-Identifier: GPL-3.0-or-later
"""The Armoured Cannon (Fahrpanzer): its barrel recoils into the turret and its carriage bends as it is towed.

The model comes as one welded mesh, with its wheels as attachments. This tool makes two models of it (`gun`, standing
to fire, and `tow`, with the front axle), with the barrel and the wheels as meshes on bones of their own, and the clips
that play on them: the Great Bombard's, which the unit already borrows, and a shot of its own. In tow the gun follows
the horse late (`sections`: the `<linksection>`s of docs/game-formats.md, "Towed pieces").

--game reads everything from a copy of the game with the mod; --out gets the models, the clips, the animation file and
two jobs for tools/check_anim.py. Its outputs hold a game's models' sizes: keep them out of the repository."""
import argparse
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (HERE, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools")) if p not in sys.path]

import numpy as np  # noqa: E402

from aoe3game import gr2, gr2_anim as ga, gr2_parts, gr2_pose as gp  # noqa: E402

INCH = 1.0 / 64.0                                           # game units an inch: the model says 1000 a metre, and is in inches
TO_STOCK = np.array([[-1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])     # its axes (Z up) to the game's (Y up)
BACK = 0.25                                                 # the share of the barrel that shows which goes into the turret
FLASH = 0.40                                                # seconds into the clip: the shot
IN, HELD, OUT, END = 0.50, 0.60, 1.90, 2.333                # all the way in; starts back; in its place; the clip's end


class Cannon:
    """The welded model in pieces, in the frame of its body's bone (stock axes, game units)."""

    def __init__(self, data):
        self.part = gr2_parts.mesh_parts(data)[0]
        rest = [b for b in self.part["doc"].root().get("Skeletons")[0].get("Bones") if b.get("Name") == "bone_body"][0]
        at = np.asarray(rest.get("Transform")["position"], float)
        self.pos = INCH * ((self.part["positions"] - at) @ TO_STOCK.T)
        self.tris = self.part["triangles"][:, ::-1]         # the change of axes mirrors, so the winding turns too
        self.piece = gr2_parts.components(self.part["positions"], self.tris, 2)
        self.barrel = self._barrel()
        self.shows = self._shows()
        tube = self.pos[np.unique(self.tris[self.piece == self.barrel])]
        end = tube[tube[:, 2] < tube[:, 2].min() + 0.02]
        self.muzzle = (end.min(0) + end.max(0)) / 2

    def _barrel(self):
        """The number of the barrel's piece: the long closed one that sticks out furthest to the rear."""
        def far(k):
            return self.pos[np.unique(self.tris[self.piece == k]), 2].min()
        return min(range(self.piece.max() + 1), key=far)

    def _shows(self):
        """Game units of the barrel outside the turret, along it."""
        tube = self.pos[np.unique(self.tris[self.piece == self.barrel])]
        rest = self.pos[np.unique(self.tris[self.piece != self.barrel])]
        high = rest[np.abs(rest[:, 1] - tube[:, 1].mean()) < 0.35]
        return high[:, 2].min() - tube[:, 2].min()

    def split(self):
        """(triangles of the barrel, triangles of the rest)."""
        on = self.piece == self.barrel
        return self.tris[on], self.tris[~on]


def recoil(t):
    """How far in the barrel is at a time of the shot clip: 0 its place, 1 all the way in."""
    if t <= FLASH or t >= OUT:
        return 0.0
    if t < IN:
        return math.sin((t - FLASH) / (IN - FLASH) * math.pi / 2)       # at once, and stops
    if t <= HELD:
        return 1.0
    w = (t - HELD) / (OUT - HELD)
    return 1.0 - (3 * w ** 2 - 2 * w ** 3) ** 0.85                       # slow, and softer at the end


# --------------------------------------------------------------------------------------------------
# The two models: as it stands to fire, and in tow

SPUN = 3.8                                                   # seconds of the stock limber clip that are good
ROOT, BODY, GUN, REAR, FRONT, HORSE, POINT = ("Bone_master", "bone_body", "bone_gun", "bone_axle_rear", "bone_axle_front",
                                              "Bone_horse", "Bone_launchpoint")
PREFIX = "towed_"                                           # the meshes in tow need names of their own (plasencia_tow.py)
HITCH = np.array([0.006, 0.604, -0.018])                    # the front axle, at the unit's own position
WHEELS = {REAR: (0.478, 0.478, 0.478), FRONT: (0.356, 0.296, 0.296)}        # the size of the wheels' model at each axle
REAR_AT = np.array([0.0, -0.002, 0.0])                      # the rear axle, from the body's bone


def frame(r, p):
    out = np.eye(4)
    out[:3, :3], out[:3, 3] = r, p
    return out


def meshes(cannon, wheels, worlds, towed):
    """The parts for gr2_parts.rigid_model, in the frames of `worlds` (bone name -> 4 x 4)."""
    p = cannon.part
    nrm = p["normals"] @ TO_STOCK.T
    out = []
    for name, bone, on in (("turret", BODY, cannon.piece != cannon.barrel), ("gun", GUN, cannon.piece == cannon.barrel)):
        sel = np.where(on)[0]
        used, tris = np.unique(cannon.tris[sel], return_inverse=True)
        m = worlds[bone]
        out.append({"name": name, "bone": bone, "positions": cannon.pos[used] @ m[:3, :3].T + m[:3, 3],
                    "normals": nrm[used] @ m[:3, :3].T, "uvs": p["uvs"][used], "triangles": tris.reshape(-1, 3),
                    "materials": [p["materials"][p["tri_material"][i]] for i in sel]})
    w = gr2_parts.mesh_parts(wheels)[0]
    for name, bone in (("wheels", REAR), ("front_wheels", FRONT))[:2 if towed else 1]:
        size, m = np.array(WHEELS[bone]), worlds[bone]
        n = w["normals"] / size
        out.append({"name": name, "bone": bone, "positions": (w["positions"] * size) @ m[:3, :3].T + m[:3, 3],
                    "normals": n / np.linalg.norm(n, axis=1, keepdims=True) @ m[:3, :3].T, "tangents": w["tangents"] @ m[:3, :3].T,
                    "uvs": w["uvs"], "triangles": w["triangles"], "materials": [w["materials"][i] for i in w["tri_material"]]})
    for m in out:
        m["name"] = (PREFIX if towed else "") + m["name"]
    return out


class Moves:
    """The clips the cannon borrows from the Great Bombard, on its own bones."""

    def __init__(self, cannon, model, rotating, clips):
        self.cannon = cannon
        self.rig = ga.Rig.of(gr2.load(model).root())
        self.wheel = ga.Rig.of(gr2.load(rotating).root())
        self.clips = {k: ga.Animation.load(v) for k, v in clips.items()}
        self.tilt = self.body("combatidle", 0.0)[:3, :3]

    def seconds(self, clip):
        return self.clips[clip].duration

    def body(self, clip, t):
        a = self.clips[clip]
        at = lambda c, x: self.rig.by_name(self.rig.pose(c, x, ga.STOCK))      # noqa: E731
        if clip == "limber" and t > SPUN:                # its last keys spin the gun once more in 0.07 s
            w = min(1.0, (t - SPUN) / (a.duration - SPUN))
            return gp.blend(self.rig, at(a, SPUN), at(self.clips["walk"], 0.0), gp.smooth(w))["bone_body"]
        return at(a, min(t, a.duration - 1e-3))["bone_body"]

    def spin(self, clip, t):
        """The turn the wheels' own model has in a clip."""
        a = self.clips[clip]
        return self.wheel.by_name(self.wheel.pose(a, min(t, a.duration - 1e-3), ga.STOCK))["bone_wheelr"][:3, :3]

    def pose(self, body, inwards=0.0, rear=None, front=None):
        """{bone: frame}: the body, the gun that much of its way in, and the axles as they roll."""
        rear = np.eye(3) if rear is None else rear
        gun = body @ frame(np.eye(3), [0.0, 0.0, self.cannon.shows * BACK * inwards])
        muzzle = body @ frame(np.eye(3), self.cannon.muzzle)
        back = frame(np.stack([[-1.0, 0, 0], [0, 1.0, 0], [0, 0, -1.0]], 1), np.zeros(3))      # it looks out of the barrel
        return {ROOT: np.eye(4), HORSE: frame(np.eye(3), [0.0, 0.005, 2.33]), POINT: muzzle @ back, BODY: body, GUN: gun,
                REAR: body @ frame(rear, REAR_AT), FRONT: frame(np.eye(3) if front is None else front, HITCH)}

    def stands(self, t=0.0):
        return self.pose(self.body("combatidle", t))

    def shot(self, t):
        return self.pose(self.body("combatidle", t), recoil(t))

    def tow(self, clip, t, turns=2):
        """Walking or waiting. The rear wheels turn once in the clip, and stay on the ground as the body rocks;
        the front ones are smaller and turn twice."""
        a = 360.0 * t / self.seconds(clip) if clip == "walk" else 0.0
        q = self.pose(self.body(clip, t), 0.0, None, gp.axis_matrix((1.0, 0, 0), a * turns))
        hub = q[REAR][:3, 3].copy()
        hub[1] = self.body("walk", 0.0)[1, 3] + REAR_AT[1]
        q[REAR] = frame(gp.axis_matrix((1.0, 0, 0), a), hub)
        return q

    def turned(self, clip, t):
        """Going from one mode to the other: the whole gun goes round on its wheels."""
        return self.pose(self.body(clip, t), 0.0, self.spin(clip, t))

    def falls(self, t):
        return self.pose(self.body("death", t), 0.0, self.spin("death", t))

    def falls_in_tow(self, t):
        """The same fall, from the place and heading it has in tow."""
        first, now, at = self.body("death", 0.0), self.body("death", t), self.body("walk", 0.0)
        turn = gp.axis_matrix((0, 1.0, 0), 180.0)
        body = frame(turn @ now[:3, :3] @ first[:3, :3].T @ turn.T @ at[:3, :3], at[:3, 3] + turn @ (now[:3, 3] - first[:3, 3]))
        spin = self.spin("death", t)
        return self.pose(body, 0.0, spin, spin)


BONES = ((ROOT, None), (POINT, ROOT), (HORSE, ROOT), (BODY, ROOT), (GUN, BODY), (REAR, BODY), (FRONT, ROOT))


def unit_model(cannon, wheels, moves, towed):
    """The bytes of a model: standing to fire, or in tow (the same with the front axle)."""
    worlds = moves.tow("walk", 0.0) if towed else moves.stands()
    names = [b for b, _ in BONES]
    bones = [(b, -1 if up is None else names.index(up), worlds[b]) for b, up in BONES]
    return gr2_parts.rigid_model(wheels, "armoured_cannon", bones, meshes(cannon, wheels, worlds, towed))


CLIPS = {"ready": ("gun", "combatidle", Moves.stands), "shot": ("gun", "combatidle", Moves.shot),
         "limber": ("gun", "limber", lambda m, t: m.turned("limber", t)),
         "unlimber": ("gun", "unlimber", lambda m, t: m.turned("unlimber", t)), "death": ("gun", "death", Moves.falls),
         "tow_walk": ("tow", "walk", lambda m, t: m.tow("walk", t)), "tow_idle": ("tow", "idle", lambda m, t: m.tow("idle", t)),
         "tow_death": ("tow", "death", Moves.falls_in_tow)}
LOOPS = ("ready", "tow_walk", "tow_idle")


def sample(moves, clip, fps=30.0):
    """(times, frames) of a clip."""
    _model, like, f = CLIPS[clip]
    n = int(round(moves.seconds(like) * fps)) + 1
    times = np.linspace(0.0, moves.seconds(like), n)
    frames = [f(moves, float(t)) for t in times]
    if clip in LOOPS:
        frames[-1] = frames[0]
    return times, frames


def write_clip(model, name, times, frames):
    from plasencia_unit import write_clip as write
    rig = ga.Rig.of(gr2.load(model).root())
    return write(rig, name, times, [[q[n] for n in rig.names] for q in frames])


def sections():
    """The <linksection>s of the animation file: the horse's axle leads and the gun follows, bent at the hitch."""
    def one(offset, names, constraint):
        return (f"<linksection><linkoffset>{offset:g}</linkoffset>"
                + "".join(f"<linkcomponent>{PREFIX}{n}</linkcomponent>" for n in names)
                + f"<linkconstraint>{constraint}</linkconstraint></linksection>")
    return [one(0.1, ["front_wheels"], 0), one(-1.74, ["turret", "gun", "wheels"], 1)]


def write_job(moves, out):
    """check_anim's jobs, one a model, for the clips (docs/animation-rules.md)."""
    borrowed = "the Great Bombard's own clip, which the unit has always used"
    paths = []
    for model in ("gun", "tow"):
        clips, notes = {}, {}
        for c, (its, like, _f) in CLIPS.items():
            if its != model:
                continue
            clips[c] = {"anims": {model: c + ".gr2"}, "duration": round(moves.seconds(like), 4), "loop": c in LOOPS}
            if c.endswith("death"):
                clips[c]["death"] = True
                notes[c] = borrowed + ": the carriage breaks and drops, and its wheels go into the ground"
            elif c.endswith("limber"):
                notes[c] = borrowed
        paths.append(os.path.join(out, f"job_{model}.json"))
        with open(paths[-1], "w", encoding="utf-8") as fh:
            json.dump({"fps": 30, "ground": 0.0, "actors": {model: {"model": model + ".gr2"}}, "clips": clips,
                       "notes": notes, "removed": {}}, fh, indent=1)
    return paths


# --------------------------------------------------------------------------------------------------
# The game's animation file

HORSE_XML = "units\\artillery\\Fahrpanzer\\horse.xml"
ANIMS = (("Walk", "tow_walk"), ("Jog", "tow_walk"), ("Run", "tow_walk"), ("Idle", "tow_idle"), ("Bored", "tow_idle"),
         ("Cheer", "tow_idle"), ("Death_by_melee", "tow_death"), ("Death_by_range", "tow_death"), ("Limber", "limber"),
         ("Unlimber", "unlimber"), ("Bombard_ranged_idle", "ready"), ("Bombard_ranged_attack", "shot"), ("Bombard_reload", "ready"),
         ("Bombard_aim", "ready"), ("Bombard_ranged_bored", "ready"), ("Bombard_melee_idle", "ready"),
         ("Bombard_melee_attack", "shot"), ("Bombard_walk", "ready"), ("Bombard_jog", "ready"), ("Bombard_run", "ready"),
         ("Bombard_limber", "limber"), ("Bombard_unlimber", "unlimber"), ("Bombard_death", "death"))
LEADS = ("tow_walk", "tow_idle", "tow_death", "limber", "unlimber")             # the clips with the horse


def anim_file(folder):
    """The text of the unit's animation file. folder: the art folder of its new files."""
    sound = '<tag type="SpecificSoundSet" checkvisible="1" set="{}">{:g}</tag>'
    fall = [("BuildingPartImpact", 0.03), ("BuildingPartImpact", 0.15), ("Thud", 0.15), ("RagdollImpact", 0.42)]
    tags = {"shot": ['<tag type="Attack">0.2</tag>', sound.format("CannonShoot", 0.17),
                     '<tag type="Particles" particlename="smallcannonmuzzle">0.17</tag>'],
            "death": [sound.format(*s) for s in fall],
            "tow_death": [sound.format(*s) for s in fall + [("RagdollImpact", 0.5), ("AmbienceHorse", 0.09), ("CartBreak", 0.41)]]}
    decal = ("  <decal><effecttype>default</effecttype><texture isfakeshadow=\"1\">shadows_selections\\shadow_circle_128x128</texture>"
             "<selectedtexture>shadows_selections\\selection_square_128x128</selectedtexture><width>4.00</width><height>6.00</height></decal>")
    splash = ("  <watersplash><texture>units\\artillery\\cannon\\wheel_B</texture><width>1.75</width><height>2.00</height>"
              "</watersplash>")
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<animfile>", " <definebone>Bone_launchpoint</definebone>",
           " <definebone>Bone_horse</definebone>", f" <attachment>horse<include>{HORSE_XML}</include></attachment>"]
    for part in ("tow", "gun"):
        out += [f" <component>{part}"] + ["  " + s for s in sections()]
        out += [f'  <assetreference type="GrannyModel"><file>{folder}\\armoured_{part}</file></assetreference>', decal, splash,
                " </component>"]
    for name, clip in ANIMS:
        out += [f" <anim>{name}", f'  <assetreference type="GrannyAnim"><file>{folder}\\armoured_{clip}</file>']
        out += ["   " + t for t in tags.get(clip, [])] + ["  </assetreference>", f"  <component>{CLIPS[clip][0]}</component>"]
        if clip in LEADS:
            out.append('  <attach a="horse" frombone="" tobone="Bone_horse" syncanims="1"/>')
        out.append(" </anim>")
    return "\r\n".join(out + ["</animfile>", ""])


# --------------------------------------------------------------------------------------------------
# Run

FOLDER = "units/artillery/Fahrpanzer"
BOMBARD = "units/artillery/great_bombard/great_bombard_"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--game", required=True, help="a game copy with the mod (never the Steam folder): its art is read")
    ap.add_argument("--out", required=True)
    ap.add_argument("--granny-helper", default=os.path.join(HERE, "granny_recompress.exe"))
    a = ap.parse_args(argv)
    import make_gun_camel as mgc
    game = mgc.Game(a.game, a.granny_helper, tempfile.mkdtemp(prefix="armoured-"))
    welded, wheels = game.granny(FOLDER + "/Fahrpanzer"), game.granny(FOLDER + "/wheels")
    cannon = Cannon(welded)
    moves = Moves(cannon, welded, game.granny(FOLDER + "/Rotatingbone for cannons"),
                  {c: game.granny(BOMBARD + c) for c in ("walk", "idle", "combatidle", "limber", "unlimber", "death")})
    os.makedirs(a.out, exist_ok=True)
    models = {k: unit_model(cannon, wheels, moves, k == "tow") for k in ("gun", "tow")}
    for k, data in models.items():
        with open(os.path.join(a.out, k + ".gr2"), "wb") as fh:
            fh.write(data)
    print(f"the barrel shows {cannon.shows:.3f} and goes in {cannon.shows * BACK:.3f}")
    for clip, (model, _like, _f) in CLIPS.items():
        times, frames = sample(moves, clip)
        with open(os.path.join(a.out, clip + ".gr2"), "wb") as fh:
            fh.write(write_clip(models[model], "armoured_" + clip, times, frames))
        print(f"{clip}: {times[-1]:.3f} s, {len(times)} keys, {model}")
    with open(os.path.join(a.out, "Fahrpanzer.xml"), "w", encoding="utf-8", newline="") as fh:
        fh.write(anim_file(FOLDER.replace("/", "\\")))
    print("\n".join(write_job(moves, a.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
