# -*- coding: utf-8 -*-
# Mac-App 0.9.1: Schreibsperre bis Gerätetest für ALC 8500-2, ALC 8500, ALC 3000, ALC 5000 und Voltcraft ALC 8500 –
# Lesen geht, Schreiben/Starten erst nach Freigabe je Gerät (Treibertest) bzw. später per Treiberdatei-Status.
# Mac app 0.9.1: write lock until device test for five drivers – reading works, writing/starting only after the
# per-device unlock (driver test) or later via the driver file status.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t.alcrs232 import Rs232Error                                                       # noqa: E402
from pyalc7t import treiberdatei as T, sammlungen as S, treiber_alc8xxx as A8, emulator as E    # noqa: E402
from pyalc7t import zustand as Z, texte as TX                                                   # noqa: E402

GESPERRT = ("alc8500-2", "alc8500", "alc3000", "alc5000", "voltcraft-alc8500")
SPERRE_DE = "Schreiben gesperrt bis Gerätetest – Lesen geht"


class Schreibsperre(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_fuenf_treiber_gesperrt_alc7000_nicht(self):
      for k in GESPERRT:
         b = T.beschreibung(k)
         self.assertTrue(b.ungeprueft, k)
         self.assertEqual(b.herkunft, "eingebaut", k)
         self.assertFalse(S.schreiben_freigegeben(b, "IRGENDEIN-GERAET"), k)
         self.assertIn(SPERRE_DE, S.sperrtext(b), k)
      self.assertFalse(T.beschreibung("alc7000").ungeprueft)
      self.assertTrue(S.schreiben_freigegeben(T.beschreibung("alc7000"), ""))

   def test_lesen_geht_schreiben_nicht(self):
      emu = E.Alc8xxxEmulator(kennung="h2.08     ", seriennr="SPERRE0001", kanaele=4, zeitraffer=600)
      t = A8.Alc8xxxTreiber("emulator", "alc8500-2", seriell=E.FakeSeriell(emu))
      t.verbinden()
      self.assertEqual(t.seriennummer, "SPERRE0001")
      t.anfrage(b"u")                                     # Lesen / read
      with self.assertRaises(Rs232Error) as cm:
         t.anfrage(b"P" + b"\x00" * 4)                    # Schreiben / write
      self.assertIn(SPERRE_DE, str(cm.exception))
      self.assertIn("writing locked until device test – reading works", TX.uebersetzen(cm.exception.args[0], "en"))
      # Freigabe je Gerät nach dem Treibertest / per-device unlock after the driver test
      S.freigeben(t.b, t.seriennummer, True)
      try:
         self.assertTrue(S.schreiben_freigegeben(t.b, t.seriennummer))
         self.assertFalse(S.schreiben_freigegeben(t.b, "ANDERES"))
      finally:
         S.freigeben(t.b, t.seriennummer, False)

   def test_start_ueber_schnittstelle_abgelehnt(self):
      bild = {"geraete": [dict(id="g1", nr=1, name="Testgerät", modell="ALC 8500-2 Expert", treiber="alc8500-2",
                               verbunden=True, schreiben_freigegeben=False, kanaele=[Z.kanal_leer(1)])]}
      z = Z.Zustand()
      z.bild = lambda: bild
      ok, meldung = z.ausfuehren("g1", 1, "start", erlaubt=True)
      self.assertFalse(ok)
      self.assertIn(SPERRE_DE, str(meldung))
      self.assertIn("Start refused", TX.uebersetzen(str(meldung), "en"))

   def test_katalogtexte(self):
      self.assertEqual(TX.t("treiber.schreibsperre", "de"), SPERRE_DE)
      self.assertEqual(TX.t("treiber.schreibsperre", "en"), "Writing locked until device test – reading works")


if __name__ == "__main__":
   unittest.main()
