# SPDX-License-Identifier: GPL-3.0-or-later
"""The original game's LoRA tools on a small invented "game" (no GPU, no game): only the installed
archives are read, what judges a LoRA never trains it, the trainer keeps every version, and the
evaluation and the blind test count what they should.

    venv\\Scripts\\python -I tests\\test_lora.py
"""
import contextlib
import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "aoe3_blender_tools"))
import blind_test  # noqa: E402
import icon_maker  # noqa: E402
import lora_dataset  # noqa: E402
import lora_eval  # noqa: E402
import stock_textures as stock  # noqa: E402
import train_lora  # noqa: E402
from aoe3game import ddt  # noqa: E402
from fake_comfy import FakeComfy  # noqa: E402

HOUSE = "buildings\\house\\west\\age_2\\west_house_age2"
SAVES = ("s=p['save']\nfor n in range(s['save_every'],p['train']['steps'],s['save_every']):\n"
         "    open(os.path.join(d,'own_%09d.safetensors'%n),'w').write('x')\n"
         "open(os.path.join(d,'own.safetensors'),'w').write('x')\n")


def picture(seed, side=256, tint=(1.0, 0.8, 0.6)):
    """Blocks of different brightness with grain: a layout of its own for every seed."""
    rng = np.random.default_rng(seed)
    blocks = rng.integers(30, 225, (8, 8)).repeat(side // 8, 0).repeat(side // 8, 1)
    rgb = blocks[:, :, None] * np.array(tint) + rng.integers(-12, 13, (side, side, 3))
    return np.dstack([np.clip(rgb, 0, 255), np.full((side, side), 255)]).astype(np.uint8)


def archive(path, files):
    """A .bar as tools/bar.py reads it."""
    body, table = bytearray(b"ESPN" + bytes(0x120)), []
    for name, data in files:
        table.append((name, len(body), len(data)))
        body += data
    struct.pack_into("<II", body, 0x118, len(files), len(body))
    root = "Art\\"
    body += struct.pack("<I", len(root)) + root.encode("utf-16-le") + struct.pack("<I", len(files))
    for name, offset, size in table:
        body += struct.pack("<III", offset, size, size) + bytes(16) + struct.pack("<I", len(name))
        body += name.encode("utf-16-le")
    with open(path, "wb") as fh:
        fh.write(body)


def texture(rgba):
    return ddt.write(rgba, ddt.BGRA, alpha=1, usage=0, mips=False)


def airepaint_model():
    """A stand-in model of one region over the whole of a texture, as someone else's mesh gets."""
    from core import meshtex
    tex = picture(40)
    model = meshtex.model_for([("wall", 0.0, 0.0, 1.0, 1.0)], 256, prompts={"wall": "stone"})
    model.texture = tex
    return model


class Lora(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.game = os.path.join(cls.tmp.name, "bin")
        os.makedirs(os.path.join(cls.game, "art", "buildings"))
        files = {HOUSE + ".ddt": picture(1),
                 HOUSE + "_con.ddt": picture(2),
                 "buildings\\market\\red_copy_of_it.ddt": picture(1, tint=(1.0, 0.5, 0.4)),
                 "buildings\\fort\\west_fort.ddt": picture(4),
                 "buildings\\fort\\west_fort_con.ddt": picture(5),
                 "buildings\\mill\\med_mill.ddt": picture(6, 512),
                 "buildings\\mill\\med_mill_bumpmap.ddt": picture(7),
                 "buildings\\mill\\small.ddt": picture(8, 128),
                 "buildings\\mill\\broken.ddt": b"nothing",
                 "units\\a\\musketeer.ddt": picture(9),
                 "homecity\\aztec\\sign.ddt": picture(10)}
        path = os.path.join(cls.game, "art", "Art1.bar")
        archive(path, [(n, d if isinstance(d, bytes) else texture(d)) for n, d in files.items()])
        with open(path, "rb") as fh:
            cls.expected = {"art1.bar": hashlib.sha256(fh.read()).hexdigest()[:16]}
        # what a mod would leave in the same folder
        archive(os.path.join(cls.game, "art", "Mod.bar"), [("buildings\\mod\\mod_house.ddt", texture(picture(20)))])
        with open(os.path.join(cls.game, "art", "buildings", "loose.ddt"), "wb") as fh:
            fh.write(texture(picture(21)))
        cls.notes = {"leave_out": ["homecity\\aztec\\sign"],
                     "materials": {"red clay tiles": ["buildings\\fort\\west_fort", "buildings\\mill\\med_mill"]}}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def names(self, **kw):
        return [r["path"].split("\\")[-1] for r in stock.paintings(self.game, expected=self.expected, **kw)]

    # -- the icons --
    def test_icons_are_a_set_of_their_own(self):
        def icon(seed, side, ring):
            rgba = picture(seed, side)
            edge = side // 16
            rgba[:edge, :, :3] = rgba[-edge:, :, :3] = rgba[:, :edge, :3] = rgba[:, -edge:, :3] = ring
            return texture(rgba)

        gold, silver, olive = (200, 155, 70), (170, 170, 195), (95, 90, 65)
        files = {"ui\\techs\\hc_spice_trade\\hc_spice_trade": icon(31, 64, gold),
                 "ui\\techs\\words\\words_64x64": icon(32, 64, gold),
                 "units\\a\\steppe_rider_icon_64x64": icon(33, 64, silver),
                 "units\\a\\steppe_rider_portrait": icon(33, 128, olive),
                 "units\\a\\war_dog_portrait": icon(34, 128, olive),
                 "units\\a\\big_icon": icon(35, 256, gold), "buildings\\a\\a_wall": texture(picture(36))}
        with tempfile.TemporaryDirectory() as tmp:
            game, out = os.path.join(tmp, "bin"), os.path.join(tmp, "out")
            os.makedirs(os.path.join(game, "art"))
            path = os.path.join(game, "art", "Art1.bar")
            archive(path, [(n + ".ddt", d) for n, d in files.items()])
            with open(path, "rb") as fh:
                expected = {"art1.bar": hashlib.sha256(fh.read()).hexdigest()[:16]}
            notes = {"leave_out": ["ui\\techs\\words\\words_64x64"], "materials": {}}
            n, used, pool, enlarged = lora_dataset.build_stock(
                game, out, ["icons"], trigger="own", notes=notes, held=["units\\a\\war_dog_portrait"],
                expected=expected)
            with open(os.path.join(out, "dataset.json"), encoding="utf-8") as fh:
                made = {r["path"].split("\\")[-1]: r["caption"] for r in json.load(fh)}
        self.assertEqual((n, enlarged), (len(made), n))
        self.assertEqual(pool, 5)                           # not the wall, nor the 256 px one
        self.assertIn("painted game upgrade icon of spice trade, gold frame", made["hc_spice_trade"])
        self.assertNotIn("words_64x64", made)               # left out by name
        self.assertNotIn("war_dog_portrait", made)          # held back for the test
        both = [made.get("steppe_rider_icon_64x64", ""), made.get("steppe_rider_portrait", "")]
        self.assertTrue(any("of steppe rider, silver frame" in t or "of steppe rider, olive frame" in t for t in both))

    def test_a_caption_says_whether_the_surface_is_rough_or_smooth(self):
        rng = np.random.default_rng(1)
        smooth = np.full((256, 256, 3), (150, 120, 90), np.float32)
        spots = rng.normal(0, 40, (128, 128, 1)).repeat(2, 0).repeat(2, 1)       # worn at two scales
        rough = np.clip(smooth + spots + rng.normal(0, 40, (256, 256, 1)), 0, 255)
        grey = 128 + rng.normal(0, 2, (256, 256, 1)).repeat(3, 2)                 # no colour at all
        self.assertEqual(lora_dataset.state(smooth.astype(np.uint8)), ["smooth surface"])
        self.assertIn("rough weathered surface", lora_dataset.state(rough.astype(np.uint8)))
        self.assertIn("muted colours", lora_dataset.state(grey.astype(np.uint8)))
        self.assertEqual(lora_dataset.state(np.zeros((256, 256, 3), np.uint8)), [])   # all unused ground

    def test_an_icon_can_say_what_a_person_saw(self):
        rec = {"path": "ui\\techs\\hackapell_icon_64", "kind": "tech"}
        rgba = np.zeros((64, 64, 4), np.uint8)
        self.assertIn("icon of hackapell,", lora_dataset.icon_caption(rec, "aoe3ui", rgba) + ",")
        said = {rec["path"]: "a horseman in a fur hat with a sabre"}
        self.assertIn("icon of a horseman in a fur hat with a sabre",
                      lora_dataset.icon_caption(rec, "aoe3ui", rgba, said))

    def test_an_icon_says_what_is_behind_it(self):
        for light, said in ((0, "black background"), (50, "dark background"), (200, "")):
            icon = np.full((64, 64, 4), light, np.uint8)
            icon[24:56, 20:44] = 220                                            # the drawing, in the middle
            self.assertEqual(lora_dataset.ground(icon), said)

    def test_the_icons_kept_for_the_test_are_not_left_out(self):
        with open(os.path.join(ROOT, "tools", "lora_stock.json"), encoding="utf-8") as fh:
            out = set(json.load(fh)["leave_out"])
        with open(os.path.join(ROOT, "tools", "lora_benchmark_icons.json"), encoding="utf-8") as fh:
            bench = json.load(fh)
        self.assertEqual(len({r["path"] for r in bench["reserved"]}), 24)
        self.assertFalse({r["path"] for r in bench["reserved"]} & out)
        self.assertLessEqual({r["what"] for r in bench["reserved"]}, set(lora_eval.ICON))

    # -- the originals --
    def test_only_paintings_of_the_installed_archives_are_read(self):
        self.assertEqual(sorted(self.names(unique=False)),
                         ["med_mill", "red_copy_of_it", "sign", "west_fort", "west_fort_con",
                          "west_house_age2", "west_house_age2_con"])

    def test_of_two_alike_one_stays(self):
        self.assertEqual(sorted(self.names()), ["med_mill", "sign", "west_fort", "west_fort_con",
                                                "west_house_age2", "west_house_age2_con"])

    def test_an_archive_that_is_not_the_originals_stops_it(self):
        for wrong in ({"art1.bar": "0" * 16}, {**self.expected, "art2.bar": "0" * 16}):
            with self.assertRaises(stock.NotTheOriginal):
                stock.archives(self.game, wrong)
        out = os.path.join(self.tmp.name, "no")
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = lora_dataset.main(["--origin", "stock", self.game, "--out", out])
        self.assertEqual(code, 1)
        self.assertIn("REFUSED", said.getvalue())
        self.assertFalse(os.path.exists(out))

    # -- the dataset --
    def test_nothing_like_a_reserved_texture_is_trained_on(self):
        records = stock.paintings(self.game, expected=self.expected, unique=False)
        out = {p.split("\\")[-1] for p in lora_dataset.reserved(records, [HOUSE])}
        self.assertEqual(out, {"west_house_age2", "west_house_age2_con", "red_copy_of_it"})

    def build(self, name, held=(HOUSE,), **kw):
        out = os.path.join(self.tmp.name, name)
        counts = lora_dataset.build_stock(self.game, out, stock.CATEGORIES, notes=self.notes, held=list(held),
                                          expected=self.expected, **kw)
        with open(os.path.join(out, "dataset.json"), encoding="utf-8") as fh:
            return out, counts, json.load(fh)

    def test_the_dataset_says_what_each_piece_is(self):
        out, (n, used, pool, grown), rows = self.build("set")
        by = {r["path"].split("\\")[-1]: r for r in rows}
        self.assertEqual(set(by), {"west_fort", "west_fort_con", "med_mill"})   # no sign, no house
        self.assertEqual((n, used, pool, grown), (3, 3, 6, 2))
        self.assertTrue(by["west_fort"]["caption"].startswith("aoe3bt, texture of a western european fort"))
        self.assertIn("red clay tiles", by["west_fort"]["caption"])
        self.assertTrue(by["west_fort"]["caption"].endswith("low resolution"))
        self.assertNotIn("low resolution", by["med_mill"]["caption"])           # 512 px: not enlarged
        self.assertIn("unfinished", by["west_fort_con"]["caption"])
        for r in rows:
            self.assertEqual(lora_eval.load(os.path.join(out, f"{r['n']:05d}.png")).shape, (512, 512, 3))
            with open(os.path.join(out, f"{r['n']:05d}.txt"), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), r["caption"])
        inside = [f for _, _, files in os.walk(out) for f in files if f.endswith(".png")]
        self.assertEqual(len(inside), n)                    # the sheets are beside it: every picture inside trains
        self.assertEqual(os.listdir(out + "_sheets"), ["sheet_01.png"])

    def test_units_are_taken_only_when_asked_for(self):
        got = {r["path"].split("\\")[-1]: r for r in
               stock.paintings(self.game, stock.CATEGORIES + ("units",), expected=self.expected)}
        self.assertIn("musketeer", got)
        said = lora_dataset.stock_caption(got["musketeer"], "aoe3bt", {}, stock.pixels(got["musketeer"]))
        self.assertTrue(said.startswith("aoe3bt, texture of a person for a strategy game"), said)

    def test_building_sites_are_held_to_their_share(self):
        self.assertFalse(any(r["work"] for r in self.build("sites", work=0)[2]))

    def test_a_reserved_name_that_is_not_in_the_game_is_an_error(self):
        with self.assertRaises(SystemExit):
            self.build("missing", held=["buildings\\nothing"])

    def test_the_benchmark_and_the_notes_agree(self):
        with open(os.path.join(ROOT, "tools", "lora_benchmark.json"), encoding="utf-8") as fh:
            bench = json.load(fh)
        with open(os.path.join(ROOT, "tools", "lora_stock.json"), encoding="utf-8") as fh:
            notes = json.load(fh)
        self.assertEqual((len(bench["reserved"]), len(bench["seeds"])), (36, 3))
        paths = [p for ps in notes["materials"].values() for p in ps]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertFalse(set(paths) & set(notes["leave_out"]))
        self.assertLessEqual({r["path"] for r in bench["reserved"]}, set(paths))
        self.assertTrue(all(p.split("\\")[0] in stock.CATEGORIES + ("units",) for p in paths))

    # -- the trainer --
    def train(self, body, *more, out=None, src=None):
        """train_lora.py with an ai-toolkit of a few lines, run by this Python."""
        root = tempfile.mkdtemp(dir=self.tmp.name)
        out, src = out or tempfile.mkdtemp(dir=self.tmp.name), src or tempfile.mkdtemp(dir=self.tmp.name)
        with open(os.path.join(root, "run.py"), "w", encoding="utf-8") as fh:
            fh.write("import json,sys,os,time\nj=json.load(open(sys.argv[1]))['config']\np=j['process'][0]\n"
                     "d=os.path.join(p['training_folder'],j['name'])\n" + body)
        for place in (("Scripts", "python.exe"), ("bin", "python")):
            os.makedirs(os.path.join(root, "venv", place[0]))
            open(os.path.join(root, "venv", *place), "w").close()
        model = os.path.join(root, "model.safetensors")
        open(model, "w").close()
        real = train_lora.subprocess.Popen

        def popen(command, **kw):
            return real([sys.executable] + command[1:], **kw)
        with mock.patch.object(train_lora.subprocess, "Popen", popen), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            code = train_lora.main([src, "--trainer", root, "--model", model, "--out", out,
                                    "--name", "own", "--steps", "30", "--save-every", "10", *more])
        return code, said.getvalue(), out

    def test_the_trainer_keeps_every_version_and_copies_them(self):
        loras = os.path.join(self.tmp.name, "loras")
        code, said, out = self.train(SAVES, "--loras", loras)
        self.assertEqual(code, 0, said)
        self.assertEqual(sorted(os.listdir(loras)),
                         ["own.safetensors", "own_000000010.safetensors", "own_000000020.safetensors"])
        with open(os.path.join(out, "own", "job.json"), encoding="utf-8") as fh:
            p = json.load(fh)["config"]["process"][0]
        self.assertGreaterEqual(p["save"]["max_step_saves_to_keep"], 3)
        self.assertEqual((p["model"]["arch"], p["network"]["linear"]), ("sdxl", 16))
        with self.assertRaises(SystemExit):                          # never over a training that is there
            self.train(SAVES, out=out)
        self.assertEqual(self.train(SAVES, "--resume", out=out)[0], 0)

    def test_a_picture_with_no_caption_is_refused(self):
        with tempfile.TemporaryDirectory() as src:
            os.makedirs(os.path.join(src, "sheets"))
            lora_eval.save(os.path.join(src, "sheets", "sheet_01.png"), picture(1)[:, :, :3])
            with self.assertRaises(SystemExit) as said:
                self.train(SAVES, src=src)
        self.assertIn("no caption", str(said.exception))

    def test_the_whole_repaint_takes_the_size_and_the_sharpening(self):
        airepaint, asked = lora_eval.airepaint, []
        model = airepaint_model()

        def region(src, client, *, long, **kw):
            asked.append(long)
            return src.copy()
        with mock.patch.object(airepaint, "repaint_region", region):
            plain, _ = airepaint.repaint(model.texture, model, None, prompt="stone")
            sharp, _ = airepaint.repaint(model.texture, model, None, prompt="stone", long=512, sharpen=1)
        self.assertEqual(set(asked), {512, airepaint.SD_LONG})
        self.assertTrue((plain == model.texture).all())                 # as before, when not asked for
        self.assertGreater(sharp[:, :, :3].std(), plain[:, :, :3].std())

    def test_weathered_roughens_and_dulls_and_nothing_else(self):
        wall = np.full((64, 64, 3), (180, 90, 60), np.uint8)
        ap = lora_eval.airepaint
        self.assertTrue((ap.weathered(wall) == wall).all())
        self.assertTrue((ap.weathered(wall, 0.15, seed=3) == ap.weathered(wall, 0.15, seed=3)).all())
        self.assertGreater(ap.weathered(wall, 0.15).astype(float).std((0, 1)).mean(), 5)
        dull = ap.weathered(wall, muted=0.5).astype(int)
        self.assertLess(dull[0, 0, 0] - dull[0, 0, 2], 120 - 50)               # half the colour gone
        self.assertAlmostEqual(dull.mean(), wall.mean(), delta=12)

    def test_an_icon_on_a_dark_ground_is_measured_not_taken_for_a_match(self):
        rng = np.random.default_rng(5)
        icon = np.zeros((64, 64, 3), np.uint8)
        icon[16:48, 16:48] = rng.integers(60, 200, (32, 32, 3))          # a figure on black
        flat = icon.copy()
        flat[16:48, 16:48] = 128                                          # the same, without its detail
        self.assertEqual(lora_eval.measure(flat, icon)["score"], 0.0)     # the old way saw nothing in either
        self.assertGreater(lora_eval.measure(flat, icon, icon=True)["score"], 0.5)
        self.assertEqual(lora_eval.measure(icon, icon, icon=True)["score"], 0.0)

    def test_crisp_sharpens_and_nothing_else(self):
        flat, rough = np.full((32, 32, 3), 90, np.uint8), picture(5)[:, :, :3]
        self.assertTrue((lora_eval.airepaint.crisp(flat) == flat).all())
        self.assertTrue((lora_eval.airepaint.crisp(rough, 0) == rough).all())
        self.assertGreater(lora_eval.airepaint.crisp(rough).std(), rough.std())

    def test_a_trainer_that_fails_is_told(self):
        code, said, _ = self.train("sys.exit(3)\n")
        self.assertEqual(code, 1)
        self.assertIn("code 3", said)

    def test_a_trainer_that_eats_the_memory_is_stopped(self):
        real = train_lora.Watchdog
        with mock.patch.object(train_lora, "Watchdog", lambda job, limit: real(job, limit, lambda: 1.0, 0.05)):
            code, said, _ = self.train("time.sleep(60)\n")
        self.assertEqual(code, 1)
        self.assertIn("free memory fell", said)

    # -- the judges --
    def test_a_repaint_is_drawn_at_the_size_asked_for(self):
        sent = []

        class Client:
            def upload(self, png, name):
                sent.append(lora_eval.read_png(png).shape[:2])
                return name

            def run(self, workflow):
                return lora_eval.encode_png(np.zeros(sent[-1] + (3,), np.uint8))

        for long in (512, 1024):
            new = lora_eval.airepaint.repaint_region(picture(3)[:, :, :3], Client(), prompt="", strength=0.5, seed=1,
                                                     long=long)
            self.assertEqual((max(sent[-1]), new.shape), (long, (256, 256, 3)))

    def test_the_measures_know_the_same_from_the_flat(self):
        true = picture(30)[:, :, :3]
        same, flat = lora_eval.measure(true, true), lora_eval.measure(lora_eval.simplified(true), true)
        self.assertEqual((same["score"], same["grain"], same["colour"]), (0.0, 1.0, 0.0))
        self.assertGreater(flat["score"], 0.1)
        self.assertLess(flat["grain"], 1.0)

    def test_the_evaluation_draws_once_and_measures_with_and_without(self):
        records = stock.paintings(self.game, expected=self.expected)
        bench = {"seeds": [1, 2],
                 "reserved": [{"path": r["path"], "what": "a house", "prompt": "stone"} for r in records[:2]]}
        dataset, out = self.build("for_eval")[0], os.path.join(self.tmp.name, "eval")
        real = json.load

        def benchmark(fh):
            return bench if "lora_benchmark" in getattr(fh, "name", "") else real(fh)
        with FakeComfy() as fake, \
                mock.patch.object(stock, "paintings", lambda *a, **k: records), \
                mock.patch.object(lora_eval.json, "load", benchmark), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            args = [self.game, "--out", out, "--dataset", dataset, "--loras", "own_hand.safetensors",
                    "--url", fake.url]
            self.assertEqual(lora_eval.main(args), 0)
            first = len(fake.prompts)
            self.assertEqual(lora_eval.main(args), 0)
            self.assertEqual((first, len(fake.prompts)), (2 * 2 * 3, first))      # nothing drawn again
            self.assertEqual(lora_eval.main(args + ["--only-report"]), 0)
        self.assertIn("own_hand_s0.8", said.getvalue())
        with open(os.path.join(out, "report.json"), encoding="utf-8") as fh:
            rows = json.load(fh)
        self.assertEqual({r["lora"] for r in rows}, {"none_g512", "own_hand_s0.8_g512", "(before the repaint)"})
        self.assertTrue(os.path.exists(os.path.join(out, "compare_repaint_1.png")))

    def test_the_blind_test_tells_nothing_and_counts_right(self):
        cards = blind_test.deck([picture(i)[:, :, :3] for i in range(6)],
                                [picture(i + 50)[:, :, :3] for i in range(6)], 20, 1)
        self.assertEqual((len(cards), sum(c[1] for c in cards)), (20, 10))
        self.assertEqual(cards[0][0].shape, (blind_test.SIDE, blind_test.SIDE, 3))
        test = blind_test.Test(cards, os.path.join(self.tmp.name, "answers.json"))
        server = blind_test.ThreadingHTTPServer(("127.0.0.1", 0), blind_test.handler(test))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        try:
            with urllib.request.urlopen(url) as r:
                self.assertIn(test.names[0], r.read().decode("utf-8"))
            with urllib.request.urlopen(f"{url}/i/{test.names[0]}.png") as r:
                self.assertEqual(r.read(8)[1:4], b"PNG")
            urllib.request.urlopen(url + "/a", data=b"n=0&v=o").close()
            urllib.request.urlopen(url + "/a", data=b"n=0&v=m").close()         # the same page again
            self.assertEqual(len(test.answers), 1)
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(url + "/i/other.png")
        finally:
            server.shutdown()
            server.server_close()
        for n in range(1, 20):
            test.answer(n, cards[n][1])
        with open(test.out, encoding="utf-8") as fh:
            v = json.load(fh)["verdict"]
        self.assertEqual((v["total"], v["right"]), (20, 19 + cards[0][1]))
        self.assertTrue(v["told_apart"])
        self.assertAlmostEqual(blind_test.chance(10, 20), 0.588, 2)

    def test_icons_go_whole_and_at_their_own_size_first(self):
        icons = [np.full((128, 128, 3), 40 * i, np.uint8) for i in range(1, 5)]
        cards = blind_test.deck(icons, icons, 60, 1, whole=True)
        self.assertEqual(len(cards), 8)                                   # four of each, none cut
        self.assertEqual(cards[0][0].shape, (blind_test.SIDE, blind_test.SIDE, 3))
        sharp = np.indices((128, 128)).sum(0) % 2 * 255
        small = blind_test.as_icon(np.dstack([sharp] * 3).astype(np.uint8), 64)
        self.assertEqual(small.shape, (blind_test.SIDE, blind_test.SIDE, 3))
        self.assertLess(small.std(), 40)                  # a 64 px icon cannot keep a one-pixel pattern of 128

    def test_the_icon_maker_speaks_the_lora_s_words(self):
        self.assertEqual(icon_maker.caption("arsonist", "portrait", "olive", "dark", "brown and orange"),
                         "aoe3ui, painted game portrait icon of arsonist, olive frame, dark background, "
                         "brown and orange colours")
        self.assertEqual(icon_maker.caption("canoe", "tech", "none", "none"),
                         "aoe3ui, painted game upgrade icon of canoe")
        self.assertEqual(icon_maker.slug("Crossbow buckets!"), "crossbow_buckets")
        self.assertLessEqual(len(icon_maker.slug("a mexican rural guard with a thick moustache " * 5)), 60)

    def test_the_frame_is_a_real_one_and_only_the_border_changes(self):
        rng = np.random.default_rng(4)
        frames = [np.full((64, 64, 3), 200, np.uint8) for _ in range(5)]
        for f in frames:
            f[5:-5, 5:-5] = rng.integers(0, 255, (54, 54, 3))           # inside: anything
        frames[2][:5] = 10                                                # one frame unlike the rest
        best = icon_maker.typical(frames)
        self.assertEqual(int(best[0, 0, 0]), 200)
        drawn = np.full((64, 64, 3), 30, np.uint8)
        out = icon_maker.framed(drawn, best)
        self.assertTrue((out[:5] == 200).all() and (out[:, -5:] == 200).all())
        self.assertTrue((out[6:-6, 6:-6] == 30).all())
        self.assertEqual(int(out[5, 32, 0]), int(15 + best[5, 32, 0] / 2 + 0.5))  # half and half on the seam

    def test_the_icon_maker_draws_its_tries_and_the_page_picks_one(self):
        out = os.path.join(self.tmp.name, "icons")
        os.makedirs(out)
        frame = np.full((128, 128, 3), 90, np.uint8)
        with FakeComfy() as fake:
            made = icon_maker.draw(icon_maker.comfy.Client(fake.url), "Spy", out, kind="portrait", frame="olive",
                                   tries=3, frame_from=frame)
        self.assertEqual([os.path.basename(m) for m in made], ["spy_1.png", "spy_2.png", "spy_3.png"])
        with open(made[0], "rb") as fh:
            rgb = icon_maker.read_png(fh.read())
        self.assertEqual(rgb.shape[:2], (128, 128))
        self.assertTrue((rgb[:10, :, :3] == 90).all())
        server = blind_test.ThreadingHTTPServer(("127.0.0.1", 0), icon_maker.handler(out))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            self.assertIn(b"spy_2.png", urllib.request.urlopen(url + "/").read())
            urllib.request.urlopen(url + "/c", data=b"f=spy_2.png").read()
            urllib.request.urlopen(url + "/c", data=b"f=..%2Fsecret.png").read()      # not a try: nothing
            with open(made[1], "rb") as a, open(os.path.join(out, "chosen", "spy.png"), "rb") as b:
                self.assertEqual(a.read(), b.read())
            self.assertEqual(os.listdir(os.path.join(out, "chosen")), ["spy.png"])
            self.assertIn(b"class=on", urllib.request.urlopen(url + "/").read())
        finally:
            server.shutdown()

    def test_the_blind_test_goes_on_numbered_sheets_too(self):
        records = stock.paintings(self.game, expected=self.expected)
        bench = {"reserved": [{"path": r["path"]} for r in records if not r["path"].startswith("units")]}
        made, out = os.path.join(self.tmp.name, "made"), os.path.join(self.tmp.name, "sheet")
        os.makedirs(made)
        for i in range(6):
            lora_eval.save(os.path.join(made, f"text_{i:02d}_1.png"), picture(i + 60)[:, :, :3])
        args = [self.game, "--made", made, "--out", out + ".json", "--count", "24"]
        real = json.load
        with mock.patch.object(stock, "paintings", lambda *a, **k: records), \
                mock.patch.object(blind_test.json, "load",
                                  lambda fh: bench if "lora_benchmark" in getattr(fh, "name", "") else real(fh)), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(blind_test.main(args + ["--sheet", out + ".png"]), 0)
            self.assertFalse(os.path.exists(out + ".json"))                     # a sheet answers nothing
            self.assertEqual(blind_test.main(args + ["--originals", "1, 2,3"]), 0)
            with self.assertRaises(SystemExit):
                blind_test.main(args + ["--originals", "25"])
        self.assertTrue(os.path.exists(out + "_1.png") and os.path.exists(out + "_2.png"), said.getvalue())
        with open(out + ".json", encoding="utf-8") as fh:
            answers = json.load(fh)["answers"]
        self.assertEqual([a["right"] for a in answers],
                         [a["original"] == (n < 3) for n, a in enumerate(answers)])
        self.assertEqual(blind_test.number(17).shape, (25, 40, 3))


if __name__ == "__main__":
    unittest.main(verbosity=2)
