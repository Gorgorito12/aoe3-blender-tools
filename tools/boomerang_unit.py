# SPDX-License-Identifier: GPL-3.0-or-later
"""A thrown weapon that comes back to the hand: the clips of a boomerang thrower whose weapon is an
attachment of one bone, for a game DLL that throws a second projectile back to the thrower.

The body's clips stay as they are. The projectile's model and three small clips of the weapon's own bone
are written:

- `<name>_projectile.gr2`: the weapon's model with its mesh centred on the origin and laid flat;
- `<name>_spin.gr2`: that model turning about its own centre (a loop);
- `<name>_throw.gr2`: the weapon in the hand during the throw, as long as the body's throw clip: in
  the hand until the release, then scaled away (it is the projectile from then on);
- `<name>_catch.gr2`: the same during the reload, as long as the body's reload clip: scaled away
  until the catch, then in the hand.

and `<name>_projectile.xml`, the projectile's anim file, with `job.json`, the job of
tools/check_anim.py (the release and the catch are its `allow_jumps`: the weapon leaves the hand as
the projectile and comes back as it), and with --stop0 a sketch of the key moments.

    venv\\Scripts\\python -I tools/boomerang_unit.py --src <folder> --out <folder> --release 0.574
        --catch 0.5 [--name boomerang] [--turn 0.3] [--tilt 0] [--side left] [--stop0]
        [--art-path WoL\\units\\infantry\\boomerang]

--src holds, uncompressed: the body model (`--body`, default `body.gr2`), the weapon's model
(`--weapon`, default `<name>.gr2`), the body's throw clip (`--throw-clip`, default `throw.gr2`) and
its reload clip (`--reload-clip`, default `reload.gr2`). Its outputs hold a game's models' sizes:
keep them out of the repository.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "aoe3_blender_tools"))

GONE = 0.001          # a scale of zero makes a matrix the runtime cannot invert; this is out of sight
FRAME = 1.0 / 30.0
SWITCH = 0.001        # seconds the weapon takes to leave or reach the hand: with a whole frame of the clip it was
                      # seen in the hand and in the air at once, half a metre apart (in Wars of Liberty, 2026-12-23)
LEAD = 0.015          # seconds before --catch that the hand's clip shows the weapon: the DLL takes the flying one in the
                      # update before it would reach the hand, with the clip that near its catch (0.49 of 0.50 s)
SPIN_KEYS = 16


def load(path):
    from aoe3game import gr2
    with open(path, "rb") as fh:
        return gr2.load(fh.read()).root()


def weapon_shape(root):
    """(centre, thin axis) of the weapon's mesh in its file's space: the middle of its bounding box and
    the axis it is thinnest along (a boomerang's flat side)."""
    from aoe3game import gr2_mesh, gr2
    data = gr2.serialize(root) if not isinstance(root, (bytes, bytearray)) else root
    pts = np.concatenate([np.asarray(m["file_positions"], np.float64) for m in gr2_mesh.read(data)["meshes"]])
    lo, hi = pts.min(0), pts.max(0)
    return (lo + hi) / 2, int(np.argmin(hi - lo))


def lay_flat(thin, up):
    """3 x 3 turn that lays the weapon flat: its thin axis (0, 1 or 2 in the file's space) along `up`."""
    from aoe3game import gr2_anim as ga
    from aoe3game.gr2_skin import quat_matrix
    axis = np.zeros(3)
    axis[thin] = 1.0
    up = np.asarray(up, np.float64) / np.linalg.norm(up)
    cross = np.cross(axis, up)
    s = float(np.linalg.norm(cross))
    if s <= 1e-9:
        return np.eye(3)
    return quat_matrix(ga.axis_quat(cross / s, math.degrees(math.atan2(s, float(axis @ up)))))[:3, :3]


def projectile_model(weapon_data, centre, thin, up):
    """Bytes of the projectile's model: the weapon's own model with its mesh moved so that its centre is on
    the origin and laid flat. The spin then only turns the root bone, as the stock thrown knife's clip does:
    a clip that moves the root of a projectile's model makes the game draw nothing (seen in Wars of Liberty
    on 2026-12-19, with and without accumulation flags), so the offset has to be in the mesh."""
    from aoe3game import gr2, gr2_edit
    from aoe3game.gr2_write import Flat, serialize
    doc = gr2.load(weapon_data)
    root = gr2_edit.copy_tree(doc)
    turn = lay_flat(thin, up)
    for mesh, read in zip(root.values["Meshes"], doc.root().get("Meshes")):
        names = [m.name for m in read.get("PrimaryVertexData").get("Vertices").type.members]
        if names[:2] != ["Position", "Normal"]:
            raise ValueError(f"{read.get('Name')}: vertices of {names}; this tool needs Position, Normal first")
        data = mesh.values["PrimaryVertexData"]
        flat = data.values["Vertices"]
        n = flat.count
        v = np.frombuffer(flat.raw, "<f4").reshape(n, -1).astype(np.float64).copy()
        v[:, 0:3] = (v[:, 0:3] - centre) @ turn.T
        v[:, 3:6] = v[:, 3:6] @ turn.T
        data.values["Vertices"] = Flat(flat.spec, v.astype("<f4").tobytes(), n)
        for binding in mesh.values.get("BoneBindings") or []:
            binding.values["OBBMin"] = tuple(float(x) for x in v[:, 0:3].min(0))
            binding.values["OBBMax"] = tuple(float(x) for x in v[:, 0:3].max(0))
    return serialize(root)


def quat_times(a, b):
    """The turn b followed by the turn a, as a quaternion (x, y, z, w)."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])


def spin_clip(name, bone, turn, tilt=0.0, side=1):
    """Bytes of the projectile's loop: one turn in `turn` seconds about the weapon's flat side, for the model
    of `projectile_model`. For a flight that curves to the thrower's left (`side` 1) it turns
    counterclockwise seen from above and its flat side leans `tilt` degrees to the left, as a banking
    aeroplane; `side` -1 is the mirror image (0: level, 90: upright like a wheel). The last key is the first
    pose again; the track only turns the bone.

    The clip is always in the game's own axes (gr2_anim.STOCK, Y up), whatever the model's are: the game turns
    a model to its axes and does not turn a clip. A clip written in 3ds Max's axes (Z up) passed every
    preview, and in the game the boomerang rolled about its line of flight like a screw (seen in Wars of
    Liberty on 2026-12-23)."""
    from aoe3game import gr2_anim as ga
    basis = ga.STOCK
    times = [turn * i / SPIN_KEYS for i in range(SPIN_KEYS + 1)]
    # A projectile flies towards its model's back axis (+Z), so its left is the model's right axis (-X).
    lean = ga.axis_quat(np.asarray(basis.back, np.float64), side * tilt)
    quat = np.array([quat_times(lean, ga.axis_quat(np.asarray(basis.up, np.float64), -side * 360.0 * i / SPIN_KEYS))
                     for i in range(SPIN_KEYS + 1)])
    return ga.animation_file(name, turn, bone, [(bone, times, np.zeros((len(times), 3)), quat)], basis=basis,
                             timestep=FRAME)


def shown_scales(times, shown):
    """9 floats a key: the identity while `shown(t)`, scaled away otherwise."""
    return np.array([np.eye(3).ravel() * (1.0 if shown(t) else GONE) for t in times])


def hand_clip(name, bone, basis, duration, change, shown_before):
    """Bytes of the weapon's clip in the hand: at rest on its bone, in sight before `change` seconds
    (`shown_before`) or after it, the switch made at once (`SWITCH`)."""
    from aoe3game import gr2_anim as ga
    if not 0.0 < change < duration:
        raise ValueError(f"{name}: the change at {change} s is outside the clip (0 to {duration:.3f} s)")
    before = max(change - SWITCH, 0.0)
    times = sorted({0.0, before, change, float(duration)})
    pos = np.zeros((len(times), 3))
    quat = np.tile([0.0, 0.0, 0.0, 1.0], (len(times), 1))
    scales = shown_scales(times, lambda t: (t < change) == shown_before)
    return ga.animation_file(name, duration, bone, [(bone, times, pos, quat)], basis=basis, timestep=FRAME,
                             scales={bone.lower(): scales})


def projectile_animfile(model, anim):
    """The projectile's anim file, as the stock thrown knife's."""
    lines = ["<animfile>", "\t<component>", "\t\tModelComp", '\t\t<assetreference type="GrannyModel">',
             f"\t\t\t<file>{model}</file>", "\t\t</assetreference>", "\t</component>", "\t<anim>", "\t\tIdle",
             '\t\t<assetreference type="GrannyAnim">', f"\t\t\t<file>{anim}</file>", "\t\t</assetreference>",
             "\t\t<component>ModelComp</component>", "\t</anim>", "</animfile>", ""]
    return "\r\n".join(lines)


# The limits raised for the body's own clips, and why (docs/animation-rules.md, B): this tool does not
# change them. The stock tomahawk throw swings the arm at 3755 deg/s, turns the head 82 degrees while
# the shoulders wind up, and turns the head at 1183 deg/s and carries the weapon at 69 m/s in the hand.
STOCK_LIMITS = {"angular_speed": 4500.0, "look_yaw": 100.0, "prop_speed": 80.0}
STOCK_REASON = "the body's stock clip, unchanged: a fast overarm throw"


def on_frame(t, fps=30.0):
    """The time of the first frame at or after t: where the checks see the weapon's switch."""
    return math.ceil(t * fps - 1e-6) / fps


def write_job(a, out, durations):
    """check_anim's job: the body with the weapon on its hand bone, the two clips, and the weapon as a
    prop that may leave the hand at the release and come back at the catch."""
    weapon = {"model": os.path.abspath(os.path.join(a.src, a.weapon)),
              "attach": {"to": "unit", "bone": a.hand_bone}}
    job = {"fps": 30, "ground": 0.0,
           "actors": {"unit": {"model": os.path.abspath(os.path.join(a.src, a.body)), "rig": "human"},
                      "weapon": weapon},
           "props": {"weapon": {"bone": "weapon:" + a.weapon_bone, "size": 0.3}},
           "clips": {
               "throw": {"anims": {"unit": os.path.abspath(os.path.join(a.src, a.throw_clip)),
                                   "weapon": f"{a.name}_throw.gr2"},
                         "duration": round(durations[0], 4), "loop": False, "limits": dict(STOCK_LIMITS),
                         "allow_jumps": [{"prop": "weapon", "time": on_frame(a.release)}]},
               "catch": {"anims": {"unit": os.path.abspath(os.path.join(a.src, a.reload_clip)),
                                   "weapon": f"{a.name}_catch.gr2"},
                         "duration": round(durations[1], 4), "loop": False, "limits": dict(STOCK_LIMITS),
                         "allow_jumps": [{"prop": "weapon", "time": on_frame(a.catch)}]}},
           "speed_limits": {"bip01 head": 1300.0, "bip01 neck": 1300.0},
           "notes": {"limits": STOCK_REASON,
                     "allow_jumps": "the weapon leaves the hand as the projectile and comes back as it"},
           "removed": {}}
    path = os.path.join(out, "job.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(job, fh, indent=1)
    return path


def stop0(job_path, out, moments, size=300, azimuth=305.0, elevation=24.0):
    """The Stop 0 sketch: one row a clip, the moments given left to right, one three-quarter view."""
    import check_anim as ca
    import make_dismount as md
    from aoe3game import anim_check as ac
    with open(job_path, encoding="utf-8") as fh:
        job = ac.Job(json.load(fh), os.path.dirname(job_path))
    tiles = []
    for name in ("throw", "catch"):
        s = ac.sample(job, name)
        centre, span = ca.bounds(job, s, range(len(s.times)))
        for t in moments[name]:
            k = int(np.argmin(np.abs(np.asarray(s.times) - t)))
            tiles.append(ca.caption(ca.render(job, s, k, azimuth, elevation, size, centre, span),
                                    f"{name} {s.times[k]:.2f}S"))
    path = os.path.join(out, "stop0.png")
    md.save_png(path, md.sheet(tiles, len(moments["throw"])))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", required=True, help="the uncompressed body, weapon and the two body clips")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="boomerang", help="the start of the written files' names")
    ap.add_argument("--body", default="body.gr2")
    ap.add_argument("--weapon", default="", help="the weapon's model (default <name>.gr2)")
    ap.add_argument("--throw-clip", default="throw.gr2")
    ap.add_argument("--reload-clip", default="reload.gr2")
    ap.add_argument("--hand-bone", default="Bip01 Prop1", help="the body's bone the weapon hangs on")
    ap.add_argument("--release", type=float, required=True, help="seconds into the throw clip when it leaves the hand")
    ap.add_argument("--catch", type=float, required=True, help="seconds into the reload clip when it is caught")
    ap.add_argument("--turn", type=float, default=0.3, help="seconds one turn of the projectile takes")
    ap.add_argument("--tilt", type=float, default=0.0,
                    help="degrees the spinning weapon leans to one side of its flight (0 level, 90 upright)")
    ap.add_argument("--side", choices=("left", "right"), default="left",
                    help="the side it comes back on, seen by the thrower: it turns and leans that way")
    ap.add_argument("--art-path", default="", help="the game folder the files go in, for the anim file's names")
    ap.add_argument("--stop0", action="store_true", help="a sketch of the key moments")
    a = ap.parse_args(argv)
    from aoe3game import gr2, gr2_anim as ga
    a.weapon = a.weapon or a.name + ".gr2"
    with open(os.path.join(a.src, a.weapon), "rb") as fh:
        weapon_data = fh.read()
    root = gr2.load(weapon_data).root()
    rig = ga.Rig.of(root)
    if len(rig.names) != 1:
        raise SystemExit(f"{a.weapon}: {len(rig.names)} bones; this tool is for a weapon of one bone")
    a.weapon_bone = rig.names[0]
    durations = [ga.Animation.load(open(os.path.join(a.src, f), "rb").read()).duration
                 for f in (a.throw_clip, a.reload_clip)]
    centre, thin = weapon_shape(weapon_data)
    os.makedirs(a.out, exist_ok=True)
    model = projectile_model(weapon_data, centre, thin, rig.basis.up)
    with open(os.path.join(a.out, f"{a.name}_projectile.gr2"), "wb") as fh:
        fh.write(model)
    print(f"{a.name}_projectile.gr2: the weapon's mesh centred and laid flat")
    made = {f"{a.name}_spin.gr2": spin_clip(a.name + "_spin", a.weapon_bone, a.turn, a.tilt,
                                                      1 if a.side == "left" else -1),
            f"{a.name}_throw.gr2": hand_clip(a.name + "_throw", a.weapon_bone, rig.basis, durations[0], a.release,
                                             True),
            f"{a.name}_catch.gr2": hand_clip(a.name + "_catch", a.weapon_bone, rig.basis, durations[1], a.catch - LEAD,
                                             False)}
    for name, buf in made.items():
        if not gr2.crc_ok(buf):
            raise RuntimeError(f"{name}: the written file fails its CRC")
        with open(os.path.join(a.out, name), "wb") as fh:
            fh.write(buf)
        print(f"{name}: {ga.Animation.load(buf).duration:.3f} s")
    prefix = a.art_path.rstrip("\\/") + "\\" if a.art_path else ""
    with open(os.path.join(a.out, f"{a.name}_projectile.xml"), "w", encoding="utf-8", newline="") as fh:
        fh.write(projectile_animfile(prefix + a.name + "_projectile", prefix + a.name + "_spin"))
    print(f"{a.name}_projectile.xml")
    print(f"throw {durations[0]:.3f} s, release at {a.release:.3f} s; reload {durations[1]:.3f} s, catch at "
          f"{a.catch:.3f} s. In the game the reload ends when the next shot is due, so the catch is "
          f"(rate of fire) - {durations[1]:.3f} + {a.catch:.3f} - {a.release:.3f} s after the release")
    job = write_job(a, a.out, durations)
    print(job)
    if a.stop0:
        print(stop0(job, a.out, {"throw": [0.0, max(a.release - 0.12, 0.0), a.release + FRAME, durations[0]],
                                 "catch": [0.0, max(a.catch - FRAME * 2, 0.0), a.catch + FRAME, durations[1]]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
