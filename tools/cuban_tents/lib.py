# SPDX-License-Identifier: GPL-3.0-or-later
"""What every part of the tents shares: the game's folder, read only, and the work folder. tools/make_cuban_tents.py sets both."""
import os
import sys

SRC_ = os.path.dirname(os.path.abspath(__file__))
R = os.path.dirname(os.path.dirname(SRC_))
sys.path[:0] = [R + "/tools", R + "/aoe3_blender_tools", R]
import hc_scene

try:
    B, GAME = os.environ["TENTS_WORK"], os.environ["TENTS_GAME"]
except KeyError as e:
    raise SystemExit(f"{e.args[0]} is not set: run tools/make_cuban_tents.py")
copy = hc_scene.Copy(GAME, B + "/cache", os.environ.get("TENTS_HELPER") or None)
