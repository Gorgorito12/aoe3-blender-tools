# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage B0: the risk frames of a destruction clip, drawn as tools/check_anim.py draws its own (two
sides each, the measured point ringed). check_anim writes its sheet only for frames near a limit;
a collapse needs its own: the lowest point of any piece once they are let go (nothing under the
ground), the fastest turn of a piece, the moment the pieces are let go, and at the end
the piece resting highest (on others, not on the ground), its lowest point ringed.

    python -I prototypes/destruction_risk.py <job.json> <out.png>
"""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import check_anim as ca  # noqa: E402
from aoe3game import anim_check as ac  # noqa: E402


def main(argv):
    job = ac.load_job(argv[0])
    out = argv[1]
    s = ac.sample(job, "death")
    name = job.order[0]
    meshes = job.actors[name].model.meshes
    n = len(s.times)
    release = int(round(0.1 * job.fps))
    low = (np.inf, 0, None, "")
    for k in range(release + 1, n):                  # after the pieces are let go: the landings
        for m, p in zip(meshes, ac.mesh_points(job, s, name, k)):
            i = int(np.argmin(p[:, 1]))
            if p[i, 1] < low[0]:
                low = (float(p[i, 1]), k, p[i], m["name"])
    rep = ac.check(job)
    speed = next(r for r in rep.results if r.check == "speed")
    last = n - 1
    tops = []
    for m, p in zip(meshes, ac.mesh_points(job, s, name, last)):
        tops.append((float(p[:, 1].min()), m["name"], p[int(np.argmin(p[:, 1]))]))
    hi = max(tops)
    picks = [
        (low[1], [low[2]], f"lowest after release {low[0] * 100:.1f} cm {low[3]}"),
        (speed.frame, [s.worlds[name][speed.frame, job.actors[name].model.index[speed.detail.lower()], :3, 3]],
         f"fastest {speed.value:.0f} deg/s {speed.detail}"),
        (release, [], "let go"),
        (last, [hi[2]], f"highest at rest {hi[0]:.2f} m {hi[1]}"),
    ]
    import make_dismount as md
    tiles = []
    for k, pts, label in picks:
        centre, span = ca.bounds(job, s, [k])
        span *= 1.45                                 # the 3/4 views see the footprint's diagonal
        for az in (-40.0, 50.0):
            img = ca.render(job, s, k, az, 20.0, 300, centre, span, marks=pts)
            tiles.append(ca.caption(img, f"{s.times[k]:.2f}S {label}"))
    md.save_png(out, md.sheet(tiles, 4))
    print(json.dumps({"deepest_m": low[0], "deepest_time_s": float(s.times[low[1]]), "deepest_piece": low[3],
                      "fastest_deg_s": speed.value, "fastest_time_s": float(s.times[speed.frame]),
                      "highest_rest_m": hi[0], "highest_piece": hi[1], "sheet": out}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
