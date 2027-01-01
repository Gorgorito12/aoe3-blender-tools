# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/muzzle_fx.py on texts written here.

    venv\\Scripts\\python -I tests\\test_muzzle_fx.py
"""
import os
import re
import sys
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import muzzle_fx  # noqa: E402
import xmbedit  # noqa: E402

GUN = """<animfile>
 <definebone>bone_launchpoint</definebone>
 <component>gun<assetreference type="GrannyModel"><file>mod\\gun</file></assetreference></component>
 <anim>Shoot
  <assetreference type="GrannyAnim"><file>mod\\shoot</file>
   <tag type="Attack">0.25</tag>
   <tag type="Particles" particlename="bang">0.25</tag>
  </assetreference><component>gun</component>
 </anim>
 <anim>Shoot_again
  <assetreference type="GrannyAnim"><file>mod\\shoot</file>
   <tag type="Particles" particlename="bang">0.5</tag>
  </assetreference><component>gun</component>
 </anim>
</animfile>
"""


class MuzzleFx(unittest.TestCase):
    def test_the_first_list_with_the_set_is_read_without_its_comments(self):
        old = '<particlesetdef><particleset name="Bang"><particle filename="a\\old.particle" bone="x"/></particleset></particlesetdef>'
        new = ('<particlesetdef><particleset name="other"><particle filename="a\\no"/></particleset><particleset name="bang">'
               '<particle filename="a\\fire.particle" bone="x"/><!-- <particle filename="a\\out.particle"/> -->'
               '<particle bone="x" filename="a\\smoke"/></particleset></particlesetdef>')
        self.assertEqual(muzzle_fx.set_files([new, old], "bang"), ["a\\fire", "a\\smoke"])
        self.assertEqual(muzzle_fx.set_files(["", old], "bang"), ["a\\old"])
        self.assertRaises(ValueError, muzzle_fx.set_files, [new, old], "boom")

    def test_the_tag_goes_and_the_systems_are_attached_in_that_anim_only(self):
        for text in (GUN, GUN.replace("\n", "\r\n")):
            out = muzzle_fx.attach(text, "shoot", ["m_fire", "m_smoke"], "mod", "bone_launchpoint")
            root = ET.fromstring(out)
            shot, again = root.findall("anim")
            self.assertEqual([(a.get("a"), a.get("frombone"), a.get("tobone")) for a in shot.findall("attach")],
                             [(n, "bone_launchpoint", "bone_launchpoint") for n in ("m_fire", "m_smoke")])
            self.assertEqual([t.get("type") for t in shot.iter("tag")], ["Attack"])
            self.assertEqual(([t.get("type") for t in again.iter("tag")], again.findall("attach")), (["Particles"], []))
            self.assertEqual([f.text for a in root.findall("attachment") for f in a.iter("file")],
                             ["mod\\m_fire.particle", "mod\\m_smoke.particle"])
            self.assertEqual("\r\n" in text, not re.search(r"(?<!\r)\n", out))
            kept = [line for line in text.splitlines() if 'particlename="bang">0.25' not in line]
            rest = iter(out.splitlines())
            self.assertTrue(all(line in rest for line in kept))          # every other line, in its order

    def test_beside_another_attachment_and_with_a_bone_of_its_own(self):
        old = ('<attachment>dust\n <component>dust<assetreference type="ParticleSystem"><file>dust.particle</file></assetreference></component>\n'
               ' <anim>Idle<component>dust</component></anim></attachment>\n <component>gun')
        out = ET.fromstring(muzzle_fx.attach(GUN.replace("<component>gun", old, 1), "shoot", ["m_fire"], "mod", "bone_muzzle"))
        self.assertEqual([a.text.strip() for a in out.findall("attachment")], ["m_fire", "dust"])      # not one inside the other
        self.assertEqual([b.text for b in out.findall("definebone")], ["bone_muzzle", "bone_launchpoint"])

    def test_the_turned_copies_leave_to_the_side(self):
        aims = "<usespreader>1</usespreader><offaxis>90.000</offaxis><offaxisspread>5.000</offaxisspread><offplane>-90.000</offplane><offplanespread>5.000</offplanespread>"
        cone = "<usespreader>0</usespreader><offaxis>-90.000</offaxis><offaxisspread>90.000</offaxisspread><offplane>7.000</offplane><offplanespread>0.000</offplanespread>"
        raw = {"fx\\smoke": aims, "fx\\fire": cone}
        with mock.patch.object(xmbedit, "decode", lambda x: x), mock.patch.object(xmbedit, "parse", lambda x: (x,)), mock.patch.object(xmbedit, "to_xml", lambda x: x):
            out = muzzle_fx.turned(raw.__getitem__, list(raw), "left_", -90)
        self.assertEqual(out["left_smoke.particle"].strip(), aims.replace("-90.000", "-180.000"))
        self.assertEqual(out["left_fire.particle"].strip(), "<usespreader>1</usespreader><offaxis>90.000</offaxis><offaxisspread>7.000</offaxisspread>"
                         "<offplane>-180.000</offplane><offplanespread>7.000</offplanespread>")

    def test_an_anim_without_the_tag_is_refused(self):
        self.assertRaises(ValueError, muzzle_fx.tag_of, GUN, "Idle")
        self.assertRaises(ValueError, muzzle_fx.tag_of, GUN.replace("Particles", "Sound"), "Shoot")
        self.assertEqual(muzzle_fx.tag_of(GUN, "Shoot_again")[1:], ("bang", 0.5))


if __name__ == "__main__":
    unittest.main()
