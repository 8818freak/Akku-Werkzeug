# -*- coding: utf-8 -*-
"""DE: Mac-App 0.9.3.1: Testläufe wirken nie nach außen (Mitteilung, Ton, Kalender, Mail, Öffnen, Neustart) und
benutzen nie den echten Datenordner. / EN: 0.9.3.1: test runs never act outwards and never use the real data folder.
Lizenz / licence: GPL v2 oder später / GPL v2 or later."""
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from pyalc7t import plattform as P   # noqa: E402


class Aussen(unittest.TestCase):

   def setUp(self):
      P.TEST_AUSGANG.clear()

   def test_testlauf_erkannt(self):
      self.assertTrue(P.testlauf())

   def test_nichts_nach_aussen(self):
      from pyalc7t import hinweise, lsd, einreichen, kachel
      with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("Popen im Test")), \
           mock.patch.object(subprocess, "run", side_effect=AssertionError("run im Test")):
         P.mitteilung("A7 – FEHLER Kanal 3", "Testtext", "fehler")
         kachel.mitteilung("A7", "Kanal 3 fertig", "fertig")
         hinweise.ton_probe("Glass")
         self.assertEqual(lsd._osascript('tell application "Calendar" to activate')[0], False)
         self.assertTrue(einreichen.per_mail([], "Betreff", "Text"))
         self.assertTrue(P.oeffnen("/tmp"))
         self.assertTrue(P.url_oeffnen("https://example.invalid/"))
         P.neu_starten_vormerken()
      arten = [x[0] for x in P.TEST_AUSGANG]
      for a in ("mitteilung", "ton", "kalender", "mail", "oeffnen", "url"):
         self.assertIn(a, arten)

   def test_echter_datenordner_gesperrt(self):
      import pwd
      echt = pwd.getpwuid(os.getuid()).pw_dir
      if sys.platform != "darwin":
         self.skipTest("nur Mac / Mac only")
      with mock.patch.dict(os.environ, {"HOME": echt, "PYALC7T_TEST": "1"}):
         with self.assertRaises(RuntimeError):
            P.daten_ordner()
      self.assertFalse(P.daten_ordner().startswith(echt + "/Library"))


if __name__ == "__main__":
   unittest.main()
