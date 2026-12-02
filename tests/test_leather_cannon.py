# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of tools/make_leather_cannon.py that need no game: the texture's regions, the lathe,
the straps, the barrel, carriage C, mount D and the renderer's handedness.

    venv\\Scripts\\python -I tests\\test_leather_cannon.py
"""
import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import make_leather_cannon as lc  # noqa: E402


def edges(p):
    """Each undirected edge of a part's triangles with how many triangles use it, corners welded."""
    key, vid = {}, []
    for q in np.round(p["positions"], 6):
        vid.append(key.setdefault(tuple(q), len(key)))
    count = {}
    for t in p["triangles"]:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            e = tuple(sorted((vid[a], vid[b])))
            count[e] = count.get(e, 0) + 1
    return count


def faces_out(p, centre_axis=True):
    """The share of triangles whose winding agrees with their corners' normals."""
    pos, n, t = p["positions"], p["normals"], p["triangles"]
    f = np.cross(pos[t[:, 1]] - pos[t[:, 0]], pos[t[:, 2]] - pos[t[:, 0]])
    return float((np.einsum("ij,ij->i", f, n[t].sum(1)) > 0).mean())


class Texture(unittest.TestCase):
    def test_the_regions_fit_and_do_not_overlap(self):
        taken = np.zeros((lc.SIZE, lc.SIZE), int)
        for name, (x, y, w, h) in lc.REGIONS.items():
            self.assertTrue(0 <= x and 0 <= y and x + w <= lc.SIZE and y + h <= lc.SIZE, name)
            taken[y:y + h, x:x + w] += 1
        self.assertLessEqual(int(taken.max()), 1)
        self.assertEqual(set(lc.REGIONS), set(lc.PAINTERS))

    def test_the_atlas_is_rgba_and_wraps_round_the_body(self):
        img = lc.atlas()
        self.assertEqual(img.shape, (lc.SIZE, lc.SIZE, 4))
        x, y, w, h = lc.REGIONS["body"]
        body = img[y:y + h, x:x + w, :3].astype(float)
        # the seam round the barrel: the first and last columns as alike as two neighbours inside
        seam = np.abs(body[:, 0] - body[:, -1]).mean()
        inside = np.abs(body[:, w // 2] - body[:, w // 2 + 1]).mean()
        self.assertLess(seam, 3.0 * inside + 2.0)
        # the cloth, and only the cloth, shows the player colour
        alpha = img[..., 3]
        self.assertTrue((alpha[y:y + h, x:x + w] == 0).any())
        others = np.ones(alpha.shape, bool)
        others[y:y + h, x:x + w] = False
        self.assertTrue((alpha[others] == 255).all())

    def test_the_same_seed_paints_the_same_texture(self):
        np.testing.assert_array_equal(lc.atlas(3), lc.atlas(3))


class Geometry(unittest.TestCase):
    def check(self, p, closed=True):
        self.assertEqual(p["positions"].shape[1], 3)
        uv = p["uvs"]
        self.assertTrue(((uv >= 0) & (uv <= 1)).all())
        self.assertGreater(faces_out(p), 0.999)
        if closed:
            self.assertTrue(all(c == 2 for c in edges(p).values()), "an open or doubled edge")

    def test_a_lathe_is_closed_and_faces_out(self):
        prof = [(0.0, 0.0), (0.0, 1.0), (2.0, 1.0), (2.0, 0.0)]
        p = lc.lathe(prof, [("disc", "breech", 0.0, 1.0), ("wrap", "body", 0.0, 1.0), ("disc", "face", 1.0, 0.0)], 8)
        self.check(p)
        self.assertEqual(len(p["triangles"]), 8 + 16 + 8)
        side = np.abs(p["positions"][:, 2] - 1.0) < 0.5
        self.assertTrue((np.linalg.norm(p["positions"][side, :2], axis=1) > 0.99).all())

    def test_the_barrel_has_its_measured_size(self):
        for detail, sides in (("low", 10), ("high", 10), ("game", 8), ("game", 6)):
            p = lc.barrel(handles=False, detail=detail, sides=sides)
            # closed where it is turned (the low and game barrels are only that; the high one adds
            # loose ends and knots, open pieces lying on it)
            self.check(p, closed=detail != "high")
            z = p["positions"][:, 2]
            self.assertAlmostEqual(float(z.max()), lc.LENGTH, places=6)
            self.assertAlmostEqual(float(z.min()), 0.0, places=6)
            # the bore: 70 mm across at the muzzle
            face = np.abs(z - lc.LENGTH) < 1e-9
            r = np.linalg.norm(p["positions"][face, :2], axis=1)
            self.assertAlmostEqual(float(r.min()), lc.BORE / 2, places=6)

    def test_the_turns_step_out_where_each_lies_on_the_one_before(self):
        p = lc.barrel(handles=False, lumps=False, detail="high")
        pos = p["positions"]
        r = np.hypot(pos[:, 0], pos[:, 1])
        for a, b in zip(lc.STRIPS[:-1], lc.STRIPS[1:]):
            at = np.abs(pos[:, 2] - b["z0"]) < 1e-9
            # at the line between two turns, the new turn's edge stands proud of the old turn's end
            self.assertGreater(float(r[at].max() - r[at].min()), 0.6 * lc.STRIP_T)
        self.assertEqual(len(lc.STRIPS), 10)
        self.assertGreater(len(lc.barrel(detail="high")["triangles"]), len(lc.barrel(detail="low")["triangles"]))

    def test_the_games_build_is_small_and_shaded_smooth(self):
        for sides, most in ((8, 260), (6, 200)):
            p = lc.barrel(detail="game", sides=sides)
            self.assertLessEqual(len(p["triangles"]), most)
            mount, _bf = lc.mount_c("game")
            self.assertLessEqual(len(mount["triangles"]) + len(p["triangles"]), most + 260)
        # shade smooth: where two bands of the turned body meet, one normal for both
        p = lc.barrel(handles=False, lumps=False, detail="game", sides=8)
        normals = {}
        for q, n in zip(np.round(p["positions"], 6), p["normals"]):
            if np.hypot(q[0], q[1]) > 1e-4:          # a cone's tip keeps a normal per side
                normals.setdefault(tuple(q), []).append(n)
        for ns in normals.values():
            self.assertLess(float(np.ptp(np.array(ns), axis=0).max()), 1e-6)

    def test_the_handles_stand_over_the_top(self):
        b = lc.barrel(handles=False)
        p = lc.barrel()
        self.assertGreater(len(p["triangles"]), len(b["triangles"]))
        self.assertGreater(float(p["positions"][:, 1].max()), float(b["positions"][:, 1].max()) + 0.05)
        self.check(lc.handle(*lc.HANDLES[0]), closed=False)

    def test_a_strap_has_four_faces_and_its_thickness(self):
        pts = np.array([[0.0, 0.0, 0.0], [0.0, 0.1, 0.1], [0.0, 0.0, 0.2]])
        s = lc.ribbon(pts, np.tile([1.0, 0.0, 0.0], (3, 1)), 0.04, "strap", np.tile([0.0, 1.0, 0.0], (3, 1)),
                      thickness=0.01)
        self.assertEqual(len(s["triangles"]), 4 * 2 * 2)
        self.assertAlmostEqual(float(np.ptp(s["positions"][:, 0])), 0.04, places=6)
        self.check(s, closed=False)

    def test_carriage_c_stands_on_the_ground_and_holds_the_barrel(self):
        mount, bf = lc.mount_c()
        self.check(mount, closed=False)
        y = mount["positions"][:, 1]
        self.assertAlmostEqual(float(y.min()), 0.0, delta=0.006)        # wheels and trail on the ground
        barrel = lc.moved(lc.barrel(), bf)
        self.assertGreater(float(barrel["positions"][:, 1].min()), 0.15)  # carried, not on the ground
        # under each lashing a cradle hollowed to the barrel: the bottom of its hollow is the barrel's
        # underside there (pressed in a little), and the barrel never goes through its foot
        p = lc.moved(mount, np.linalg.inv(bf))["positions"]          # in the barrel's frame
        for z in [(a + b) / 2 for a, b in lc.LASHINGS]:
            under = -lc.radius_at(z)
            at = np.r_[0.0, 0.0, z]
            hollow = (np.abs(p[:, 2] - at[2]) < 0.06) & (np.abs(p[:, 0]) < 1e-6) & (np.abs(p[:, 1] - under) < 0.02)
            self.assertTrue(hollow.any())
            self.assertLess(abs(float(p[hollow, 1].max()) - under), 0.01)
            foot = (np.abs(p[:, 2] - at[2]) < 0.06) & (np.abs(p[:, 0]) < 1e-6) & (p[:, 1] < under - 0.02)
            self.assertTrue(foot.any())
            self.assertLess(float(p[foot, 1].max()), under - lc.BED_C)
        # each cradle is strapped: a strap's ends go down past the cradle's ends
        self.assertGreater(float(np.abs(p[:, 0]).max()), lc.CRADLE_W)

    def test_makeshift_wooden_wheels_and_protruding_axle(self):
        parts = lc.mount_c_parts("game")
        axle = parts["axle"]
        self.check(axle, closed=True)
        # wooden axle protrudes clearly past both flat wooden board wheels (outer wheel face at C_TRACK + 0.03)
        self.assertGreater(float(np.abs(axle["positions"][:, 0]).max()), lc.C_TRACK + 0.07)
        # wheel face and tread are bare brown wood (warm red > blue), no metallic grey steel cover
        img = lc.atlas(style="strips")
        for region in ("wheelface", "tyre"):
            x, y, w, h = lc.REGIONS[region]
            rgb = img[y:y + h, x:x + w, :3].astype(float)
            self.assertGreater(float(rgb[..., 0].mean()), float(rgb[..., 2].mean()) + 15.0, region)

    def test_mount_d_lays_it_on_two_blocks(self):
        mount, bf = lc.mount_d()
        self.assertEqual(len(mount["triangles"]), 24)
        barrel = lc.moved(lc.barrel(handles=False), bf)
        self.assertAlmostEqual(float(barrel["positions"][:, 1].min()), 0.10, delta=0.015)  # its lumps press in a little


class UnitParts(unittest.TestCase):
    def test_rammer_fits_inside_bore_and_handspike_is_closed(self):
        import leather_cannon_unit as u
        ram = u.rammer_part()
        pos = ram["positions"]
        # rammer head lies above RAMMER_POLE along +y; its radius must fit inside the scaled bore radius
        bore_r = (lc.BORE / 2.0) * lc.GAME_SCALE
        head_pts = pos[pos[:, 1] >= u.RAMMER_POLE - 0.05]
        self.assertGreater(len(head_pts), 0)
        head_r = float(np.hypot(head_pts[:, 0], head_pts[:, 2]).max())
        self.assertLess(head_r, bore_r)
        self.assertGreater(faces_out(ram), 0.999)
        sp = u.spike_part((0.0, 0.2, -1.5))
        self.assertGreater(faces_out(sp), 0.999)
        self.assertEqual(u.HAUL_DURATION["unlimber"], 3.5)
        self.assertEqual(u.HAUL_DURATION["limber"], 4.5)
        self.assertGreater(u.RELOAD_PAD, 0.0)

    def test_outfits_build_valid_hats(self):
        import leather_cannon_unit as u
        for key, o in u.OUTFITS.items():
            hm = u.hat_mesh(o["hat"], u.HAT_RADIUS)
            self.assertGreater(faces_out(hm), 0.999, key)
            tex = u.hat_texture(o["hat"])
            self.assertEqual(tex.shape, (u.HAT_TEX, u.HAT_TEX, 4), key)

    def test_anim_file_removes_all_linksections_and_unifies_component(self):
        import leather_cannon_unit as u
        sample = (
            "<animfile>"
            "<component>falconet<linksection><linkcomponent>horse</linkcomponent></linksection>"
            "<logic type='LowPoly'><normal/></logic></component>"
            "<component>falconet Stripped<linksection><linkcomponent>falconet</linkcomponent>"
            "<linkconstraint>1</linkconstraint></linksection>"
            "<logic type='LowPoly'><normal/></logic></component>"
            "<anim>Bombard_walk<assetreference type='GrannyAnim'>"
            "<file>units\\artillery\\falconet\\falconet_bombard_walk</file></assetreference>"
            "<component>falconet Stripped</component></anim>"
            "<anim>Bombard_limber<assetreference type='GrannyAnim'>"
            "<file>units\\artillery\\falconet\\falconet_limber</file></assetreference>"
            "<component>falconet</component></anim>"
            "</animfile>"
        ).encode("utf-8")
        out = u.anim_file(sample)
        self.assertNotIn("<linksection>", out)
        self.assertNotIn("<component>falconet Stripped</component>", out)
        self.assertIn("<component>falconet</component>", out)


class Drawing(unittest.TestCase):
    def test_the_units_right_is_on_the_screens_left_from_the_front(self):
        # a red box on the unit's right (+x), seen from the front (azimuth 0): left half of the picture
        box = lc.box((0.5, 0.5, 0.0), (0.2, 0.2, 0.2))
        items = [(box["positions"], box["normals"], None, box["triangles"], None, (220, 30, 30))]
        img = lc.render(items, 120, 100, 0.0, 10.0, 3.0, (0.0, 0.5, 0.0), ground=False, ss=1).astype(int)
        red = (img[..., 0] > 120) & (img[..., 1] < 60)
        cols = np.nonzero(red.any(0))[0]
        self.assertTrue(len(cols) > 0)
        self.assertLess(cols.mean(), 60)

    def test_a_still_has_the_size_asked(self):
        p = lc.barrel()
        img = lc.render(lc.items_of(p, lc.atlas()), 64, 48, -40.0, 20.0, 1.6, (0.0, 0.1, 0.6), ss=1)
        self.assertEqual(img.shape, (48, 64, 3))


if __name__ == "__main__":
    unittest.main()
