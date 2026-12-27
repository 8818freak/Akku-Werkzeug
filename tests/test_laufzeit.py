# -*- coding: utf-8 -*-
# Mac-App 3.2.1: Rest- und Gesamtlaufzeit je Kanal (restzeit.py). Sichert ab, daß die Kachel wieder beide Zeiten
# bekommt (3.1 hatte einen NameError in lage_aus_kanal → keine Restzeit/Gesamtzeit mehr), und prüft die Schätzung
# vor dem Start für alle Programme und Akkutypen. Nie eine echte Schnittstelle.
# Remaining and total runtime per channel. Guards the 3.1 regression and checks the pre-start estimate.
import os, sys, datetime, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t.alccore import *
from pyalc7t import restzeit as R


class _Co:
   def endstufen_paar(self, k):
      return None


class _Geraet:
   commobject = _Co()
   kanaele = {}


def kanal(prog=PROG_ENTLADEN_LADEN, typ=AKKU_TYP_NIMH, aktiv=True, richtung=STRR_ENTLADEN):
   k = type("K", (), {})()
   jetzt = datetime.datetime.now()
   k.status = STAT_ENABLED; k.KanStatus = KSTAT_AKTIV if aktiv else KSTAT_INAKTIV; k.AkStatus = AKSTAT_AKKU_ANG
   k.akku_nr = ""; k.akku_anzeige = ""; k.AKTyp = typ; k.Progr = prog; k.AnzZellen = 4
   k.ILad = 1.0; k.IEntl = 0.5; k.CNenn = 2.0; k.Aufz = aktiv; k.IMess = 0.5 if aktiv else 0.0
   k.IRichtg = richtung; k.UMess = 4.9; k.CLad = 0.0; k.CEntl = 0.3; k.ph_liste = []; k.ph_u0 = None
   k.TStart = jetzt - datetime.timedelta(minutes=40); k.ph_start = k.TStart
   k.messwerte = []; k.schluessel = "k1"; k.kanalnummer = 1; k.alc7t = _Geraet()
   return k


class Laufzeit(unittest.TestCase):
   def test_regression_31_gesamtzeit_wieder_da(self):
      """3.1: NameError AKKU_TYPEN_BLEI in lage_aus_kanal → Kachel ohne Rest-/Gesamtzeit."""
      e = R.fuer_kanal(kanal())
      self.assertEqual(e["zustand"], "laeuft")
      self.assertIn("gesamt", e["zeile1"])            # Schritt UND Gesamtprogramm / step AND whole program
      self.assertIn("fertig", e["zeile2"])
      self.assertGreater(e["s_gesamt"][1], e["s_schritt"][1])
      e = R.fuer_kanal(kanal(typ=AKKU_TYP_AGM))       # Blei-Familie über AKKU_TYPEN_BLEI
      self.assertEqual(e["zustand"], "laeuft")

   def test_alle_programme_und_typen_vorab(self):
      for prog in (PROG_LADEN, PROG_ENTLADEN, PROG_ENTLADEN_LADEN, PROG_TEST, PROG_ZYKLISCH, PROG_REFRESH,
                   PROG_WARTUNG, PROG_FORMIEREN):
         for typ in (AKKU_TYP_NICD_NIMH, AKKU_TYP_BLEI, AKKU_TYP_NICD, AKKU_TYP_NIMH, AKKU_TYP_LIION, AKKU_TYP_LIPO,
                     AKKU_TYP_LIFEPO4, AKKU_TYP_LI435, AKKU_TYP_NIZN, AKKU_TYP_AGM):
            e = R.vorab(prog, typ, 4, 2.0, 1.0, 0.5, iform=0.2, pause_min=5)
            self.assertEqual(e["zustand"], "laeuft", (prog, typ))
            lo, typ_, hi = e["s_gesamt"]
            self.assertTrue(0 <= lo <= typ_ <= hi, (prog, typ, e["s_gesamt"]))
            self.assertTrue(e["schritte"], (prog, typ))
            self.assertTrue(R.vorab_text(e).startswith("ca. "))

   def test_kombiniert_laenger_als_einzeln(self):
      laden = R.vorab(PROG_LADEN, AKKU_TYP_NIMH, 4, 2.0, 1.0, 0.5)["s_gesamt"][1]
      el = R.vorab(PROG_ENTLADEN_LADEN, AKKU_TYP_NIMH, 4, 2.0, 1.0, 0.5)["s_gesamt"][1]
      zyk = R.vorab(PROG_ZYKLISCH, AKKU_TYP_NIMH, 4, 2.0, 1.0, 0.5)["s_gesamt"][1]
      self.assertLess(laden, el); self.assertLess(el, zyk)
      # Gerätepause (ALC 8xxx) verlängert mehrteilige Programme / device pause lengthens multi-step programs
      mit = R.vorab(PROG_ENTLADEN_LADEN, AKKU_TYP_NIMH, 4, 2.0, 1.0, 0.5, pause_min=30)["s_gesamt"][1]
      self.assertGreater(mit, el + 20 * 60)

   def test_formieren_und_wartung(self):
      f = R.vorab(PROG_FORMIEREN, AKKU_TYP_NICD, 4, 2.0, 1.0, 0.5, iform=0.2)
      self.assertIn("Formierladung", [n for n, _ in f["schritte"]])
      w = R.vorab(PROG_WARTUNG, AKKU_TYP_LIION, 2, 2.0, 1.0, 0.5)
      self.assertEqual([n for n, _ in w["schritte"]], ["Lagerspannung"])
      w = R.vorab(PROG_WARTUNG, AKKU_TYP_NIMH, 4, 2.0, 1.0, 0.5)
      self.assertIn("bis zur Entnahme", w["tooltip"])

   def test_lithium_cccv(self):
      self.assertEqual(R.chemie_art(AKKU_TYP_LIPO), "lipo")
      self.assertEqual(R.ladefaktor("liion", 0.5), 1.02)
      # leerer 2-Ah-Li-Akku mit 1 A: Konstantstrom ~1,7 h + Konstantspannung → typisch 2–3 h
      # empty 2 Ah Li battery at 1 A: CC ~1.7 h + CV → typically 2–3 h
      li = R.vorab(PROG_LADEN, AKKU_TYP_LIION, 2, 2.0, 1.0, 0.5, soc=(0, 0, 0))
      self.assertTrue(2 * 3600 <= li["s_gesamt"][1] <= 3 * 3600, li["s_gesamt"])

   def test_ruhender_kanal_vorab(self):
      k = kanal(aktiv=False)
      self.assertIsNone(R.fuer_kanal(k))
      e = R.fuer_kanal_vorab(k)
      self.assertEqual(e["zustand"], "laeuft")
      self.assertIn("Entladen", " ".join(n for n, _ in e["schritte"]))


if __name__ == "__main__":
   unittest.main()
