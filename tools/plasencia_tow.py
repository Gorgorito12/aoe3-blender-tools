# SPDX-License-Identifier: GPL-3.0-or-later
"""The Plasencia gun in tow bends at the hitch when it turns, as the stock falconet does.

The game does it from the animation file, with the `<linksection>`s of a component
(docs/game-formats.md, "Towed pieces"): the meshes of a section turn about the unit's own position,
late. So the tow model needs two things, both made here:
- the hitch at the unit's position: the tow's clips are set back until the gun's tow eye is at z 0;
- meshes with names of their own. The game keeps the sections of the first component the unit shows
  and looks each mesh up by its name, whatever model is on: with the names of the deployed gun, that
  one would bend too.

Used by tools/plasencia_unit.py --mule; the sections of the animation file are printed there.
"""
import numpy as np

PREFIX = "towed_"
GUN = ("maston_carriage", "stripe", "wheel_R", "wheel_R_spokes", "wheel_L", "wheel_L_spokes", "plasencia_tube",
       "breech_handle", "breech_grip", "tow_eye", "muzzle_sight_detail")
TUBE = ("plasencia_tube", "muzzle_sight_detail")          # hung from the muzzle's bone, so that a clip can raise it
MUZZLE = "bone_launchpoint"
PLANTED = 0.135             # an ankle lower than this is a foot on the ground
SWING = (0.52, 1.52)        # when the gun goes round in pm_limber, and is set back with it (seconds of 2.0)


def renamed(data):
    """An uncompressed model with every mesh's name behind PREFIX, and the list of the new names."""
    from aoe3game import gr2, gr2_edit, gr2_parts
    doc = gr2.load(data)
    root = gr2_edit.copy_tree(doc)
    names = []
    for m in root.values["Meshes"]:
        m.values["Name"] = PREFIX + m.values["Name"]
        names.append(m.values["Name"])
    return gr2_parts.gr2_write_serialize(root, doc), names


def hung_from_the_muzzle(data):
    """An uncompressed model with the gun's tube on the muzzle's bone instead of the carriage's: the
    block and the point the shot leaves from have bones of their own already, the tube had none."""
    from aoe3game import gr2, gr2_edit, gr2_parts
    doc = gr2.load(data)
    root = gr2_edit.copy_tree(doc)
    done = 0
    for m in root.values["Meshes"]:
        if m.values["Name"].removeprefix(PREFIX) in TUBE:
            for b in m.values["BoneBindings"]:
                b.values["BoneName"] = MUZZLE
            done += 1
    if done != len(TUBE):
        raise ValueError(f"{done} of the tube's {len(TUBE)} meshes in the model")
    return gr2_parts.gr2_write_serialize(root, doc)


def eye(data, pose):
    """The z of the middle of the gun's tow eye in a pose of the tow model."""
    from aoe3game import gr2, gr2_anim as ga, gr2_parts
    from plasencia_mule import bind_frames
    part = next(p for p in gr2_parts.mesh_parts(data) if p["name"].endswith("tow_eye"))
    names = [n.lower() for n in ga.Rig.of(gr2.load(data).root()).names]
    bone = part["skin_names"][0].lower()
    m = np.asarray(pose[names.index(bone)]) @ np.linalg.inv(bind_frames(data)[bone])
    z = (m @ np.c_[part["positions"], np.ones(len(part["positions"]))].T)[2]
    return float((z.min() + z.max()) / 2)


def held(heights, weights):
    """The share of the way each key of a foot has made: the body's own (`weights`) in the air, and
    while it is on the ground the one it came down with, so that it does not slide."""
    down = [h < PLANTED for h in heights]
    out = list(weights)
    k, n = 0, len(out)
    spans = []
    while k < n:
        if down[k]:
            e = k
            while e + 1 < n and down[e + 1]:
                e += 1
            at = 0.0 if k == 0 else 1.0 if e == n - 1 else 0.5 * (weights[k] + weights[e])
            spans.append((k, e, at))
            k = e
        k += 1
    for a, e, at in spans:
        out[a:e + 1] = [at] * (e + 1 - a)
    for (_a, e, at), (b, _e, to) in zip(spans, spans[1:]):      # in the air: from one print to the next
        for i in range(e + 1, b):
            u = (i - e) / (b - e)
            out[i] = at + (to - at) * u * u * (3 - 2 * u)
    return out


def set_back(poses, by):
    """A clip in tow with everything moved back by `by`."""
    for pose in poses:
        for i in range(1, len(pose)):
            pose[i] = np.array(pose[i])
            pose[i][2, 3] -= by
    return poses


def set_back_changing(body, times, poses, by, reverse):
    """A change of mode that starts (reverse: ends) at the deployed gun's place and ends in a tow set
    back by `by`: gun and gunner go back while the gun is swung round, his planted feet stay where
    they come down, and the mule walks the same path that much further back."""
    from plasencia_moves import LEGS, at
    from plasencia_unit import FIRST_ANIMAL, smooth
    end = float(times[-1])
    a, b = SWING
    way = [smooth(((end - t if reverse else t) - a) / (b - a)) for t in times]
    feet = {s: [at(p, LEGS[s][2]) for p in poses] for s in LEGS}
    share = {}
    for s in LEGS:
        h = [f[1] for f in feet[s]]
        share[s] = held(h[::-1], way[::-1])[::-1] if reverse else held(h, way)
    for k, pose in enumerate(poses):
        for i in range(1, len(pose)):
            pose[i] = np.array(pose[i])
            pose[i][2, 3] -= by * (1.0 if i >= FIRST_ANIMAL else way[k])
        for s, chain in LEGS.items():
            if abs(share[s][k] - way[k]) > 1e-6:
                body.reach(pose, chain, feet[s][k] - np.array([0.0, 0.0, by * share[s][k]]))
    return poses


def sections(names, z_wheels, by):
    """The <linksection>s of the animation file: the mule and the man lead, the gun follows.

    Every section with constraint 1 brings the one late heading of the unit 3 % nearer, each frame. The
    falconet has three (its gunner, its screw, its gun); this one has the gun alone, so it stays three times
    as far behind: near a right angle when the unit turns back on itself, at 60 frames a second.
    """
    gun = [PREFIX + n for n in GUN]
    lead = [n for n in names if n not in gun]

    def one(offset, meshes, constraint):
        return (f"  <linksection><linkoffset>{offset:g}</linkoffset>"
                + "".join(f"<linkcomponent>{m}</linkcomponent>" for m in meshes)
                + f"<linkconstraint>{constraint}</linkconstraint></linksection>")
    wheels = round(z_wheels - by, 2)
    return "\n".join([one(0.1, lead, 0), one(wheels, gun, 1)])
