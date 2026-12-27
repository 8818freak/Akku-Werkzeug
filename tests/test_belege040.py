# -*- coding: utf-8 -*-
# Mac-App 0.4.0: neue Belege in den Treibern (ALM-Mindeststrom, ALM 9010, Li-Ion-Sperre ALM 7010, Tonbits 8500-2,
# robbe-Treiber) – nur mit Emulatoren. / new evidence in the drivers – emulators only.
import os, sys, unittest, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t.alccore import *
from pyalc7t import treiberdatei as T, treiber_alm as M, treiber_alc8xxx as A8, emulator as E, sammlungen as S
from pyalc7t.alcrs232 import Rs232Error


class Belege(unittest.TestCase):
   def test_alm_mindeststrom_10ma(self):
      for k in ("alm7004", "alm7006", "alm7010", "alm9010"):
         self.assertTrue(all(abs(x - 0.010) < 1e-9 for x in T.beschreibung(k).daten["kanaele"]["strom_min"]), k)

   def test_alm9010(self):
      b = T.beschreibung("alm9010")
      self.assertEqual(b.daten["kanaele"]["kapazitaet"][0], [0.1, 599.9])
      self.assertEqual(b.endstufen.get(1), 2)
      ids = [p["id"] for p in b.daten.get("pruefpunkte", [])]
      self.assertNotIn("kanaele", ids); self.assertIn("praefix-20v", ids)

   def test_alm7010_li_ion_gesperrt(self):
      b = T.beschreibung("alm7010")
      emu = E.aus_beschreibung(b, 600)
      t = M.AlmTreiber("emulator", "alm7010", seriell=E.FakeSeriell(emu), beschreibung=b)
      t.verbinden(); S.freigeben(b, "", True)
      with self.assertRaises(Rs232Error):
         t.write_AKTyp(1, AKKU_TYP_LIPO)
      k = types.SimpleNamespace(kanalnummer=1, AKTyp=AKKU_TYP_LIPO, AnzZellen=2, UMess=7.4, CNenn=2.0, ILad=1.0,
                                IEntl=0.5, UNenn=7.2)
      self.assertIn("gesperrt", t.start_pruefen(k))
      t.write_AKTyp(1, AKKU_TYP_NIMH)                    # NiMH weiter erlaubt / NiMH still allowed
      self.assertIn("li-stufen", [p["id"] for p in b.daten["pruefpunkte"]])

   def test_tonbits_8500_2_geklaert(self):
      ids = [p["id"] for p in T.beschreibung("alc8500-2").daten["pruefpunkte"]]
      self.assertNotIn("tonbits", ids)

   def test_robbe(self):
      b = T.beschreibung("robbe-alc8500-2")
      self.assertEqual(b.gegenprueft, "nein"); self.assertEqual(b.kanaele, 4)
      emu = E.aus_beschreibung(b, 600)
      t = A8.Alc8xxxTreiber("emulator", "robbe-alc8500-2", seriell=E.FakeSeriell(emu), beschreibung=b)
      self.assertIn("8500", t.verbinden()["kennung"])
      self.assertFalse(S.schreiben_freigegeben(b, t.seriennummer))      # ungeprüft: erst nach Freigabe

   def test_gegenprueft(self):
      self.assertEqual(T.beschreibung("alc8500").gegenprueft, "quellen-3")
      self.assertEqual(T.beschreibung("alc8000").gegenprueft, "nein")


if __name__ == "__main__":
   unittest.main()
