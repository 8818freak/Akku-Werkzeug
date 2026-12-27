# -*- coding: utf-8 -*-
# Tests für pyalc7t.importe (Import fremder Meßreihen → .amw).
# Tests for pyalc7t.importe (import of foreign measurement series → .amw).
#
# Ausführen / run:
#   cd <Projektordner/project folder> && QT_QPA_PLATFORM=offscreen HOME=<scratch> \
#      ./venv/bin/python -m unittest tests.test_importe -v
# HOME muß auf einen Scratch-Ordner zeigen, damit akkudb keine echten Daten berührt.
# HOME must point to a scratch folder so that akkudb does not touch real data.
import datetime
import os
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
DATEN = os.path.join(HIER, "daten")


def _tmp_ordner():
   """Ordner für Testdateien: $IMP_TMP, sonst $HOME/imp_tmp (HOME = Scratch-Ordner).
   Folder for test files: $IMP_TMP, else $HOME/imp_tmp (HOME = scratch folder)."""
   d = os.environ.get("IMP_TMP") or os.path.join(os.path.expanduser("~"), "imp_tmp")
   os.makedirs(d, exist_ok=True)
   return d

from pyalc7t import importe as IMP          # noqa: E402
from pyalc7t import gesundheit as GES       # noqa: E402


def _akkudb():
   """akkudb erst bei Bedarf laden (lädt Qt) / load akkudb only when needed (loads Qt)."""
   if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
      raise unittest.SkipTest("HOME zeigt nicht auf einen Scratch-Ordner – akkudb-Test übersprungen")
   from pyalc7t import akkudb
   return akkudb


def _phasenfolge(d):
   folge = []
   for p in d["punkte"]:
      if not folge or folge[-1] != p[3]:
         folge.append(p[3])
   return "".join(folge)


class Basis(unittest.TestCase):
   def setUp(self):
      self.tmp = tempfile.mkdtemp(prefix="imp_", dir=_tmp_ordner())

   def nahe(self, ist, soll, rel=0.02):
      self.assertIsNotNone(ist)
      self.assertLessEqual(abs(ist - soll), rel * soll, "%r nicht ±%d %% von %r" % (ist, rel * 100, soll))

   def rundlauf(self, reihe, name, **kw):
      """als_amw → akkudb.messdatei_lesen + gesundheit.amw_lesen / write and read back."""
      ziel = os.path.join(self.tmp, name)
      IMP.als_amw(reihe, ziel, **kw)
      d_db = _akkudb().messdatei_lesen(ziel)
      d_ges = GES.amw_lesen(ziel)
      d_eig = IMP.amw_zusammenfassung(ziel)
      return ziel, d_db, d_ges, d_eig


class TestErkennen(unittest.TestCase):
   def test_formate(self):
      erw = {"cp_deutsch.csv": ("chargeprofessional", ","), "cp_englisch.csv": ("chargeprofessional", "."),
             "logview.csv": ("logview", ","), "allgemein.csv": ("csv", "."), "alt_kanal2.amw": ("amw", ".")}
      for name, (fmt, dez) in erw.items():
         e = IMP.erkennen(os.path.join(DATEN, name))
         self.assertEqual(e["format"], fmt, name)
         self.assertEqual(e["dezimal"], dez, name)
         self.assertTrue(e["beispiel"], name)
      e = IMP.erkennen(os.path.join(DATEN, "allgemein.csv"))
      self.assertEqual(e["trenner"], ",")
      self.assertEqual(e["kopfzeile"], 1)
      self.assertEqual(e["spalten"][1], "Spannung_mV")

   def test_encoding_cp1252(self):
      pfad = os.path.join(tempfile.mkdtemp(dir=_tmp_ordner()), "w.csv")
      with open(pfad, "w", encoding="cp1252") as f:
         f.write("Zeit [s];Spannung [V];Strom [A];Ladung [mAh]\nMessung Gerät ä\n0;1,2;0,5;0\n10;1,3;0,5;1,4\n")
      e = IMP.erkennen(pfad)
      self.assertEqual(e["encoding"], "cp1252")
      self.assertEqual(e["format"], "logview")

   def test_zahlen(self):
      self.assertEqual(IMP._zahl("1.234,5", ","), 1234.5)
      self.assertEqual(IMP._zahl("4.000", ","), 4000.0)
      self.assertEqual(IMP._zahl("1,5", ","), 1.5)
      self.assertEqual(IMP._zahl("1,234.5", "."), 1234.5)
      self.assertEqual(IMP._zahl("-0.25", "."), -0.25)
      self.assertIsNone(IMP._zahl("abc", "."))
      self.assertEqual(IMP._zeit_hms("01:02:03"), 3723)


class TestChargeProfessional(Basis):
   def test_deutsch_auto(self):
      r = IMP.lesen_chargeprofessional(os.path.join(DATEN, "cp_deutsch.csv"),
                                       start=datetime.datetime(2026, 12, 1, 8, 0, 0))
      self.assertEqual(r.programm, "Entladen/Laden")
      self.assertEqual("".join(IMP._phasenfolge(r.punkte)), "EL")
      self.assertEqual(r.punkte[1][0], 5)
      z = IMP.zusammenfassung(r)
      self.nahe(z["entladen"], 1.0)
      self.nahe(z["geladen"], 1.2)
      self.nahe(z["umax"], 5.8, 0.001)
      self.nahe(z["dp"], 0.03, 0.05)
      self.assertEqual(z["n"], 397)
      self.assertTrue(any("65535" in h for h in r.hinweise))
      ziel, d, g, e = self.rundlauf(r, "cp.amw", kanal=3, zellen=4, cnenn=1.1, ilad=4.0, ientl=4.0)
      self.assertEqual(d["programm"], "Entladen/Laden")
      self.assertEqual(d["kanal"], 3)
      self.assertEqual(d["start"], datetime.datetime(2026, 12, 1, 8, 0, 0))
      self.assertEqual(d["ergebnis"], "beendet")
      self.nahe(d["entladen"], 1.0)
      self.nahe(d["geladen"], 1.2)
      self.assertEqual(d["zellen"], 4)
      self.assertEqual(d["cnenn"], 1.1)
      self.assertEqual(d["n"], 396)                 # Umschaltpunkt wie alckanal nicht als Datenzeile
      self.assertEqual(_phasenfolge(g), "EL")
      self.assertEqual(len(g["umschaltungen"]), 1)
      self.assertEqual(g["ilad"], 4.0)
      self.assertEqual(g["zellen"], 4)
      self.assertEqual(e["entladen"], d["entladen"])
      self.assertIn("# Importiert aus ChargeProfessional-CSV cp_deutsch.csv", open(ziel, encoding="utf-8").read())

   def test_englisch_fest(self):
      pfad = os.path.join(DATEN, "cp_englisch.csv")
      r = IMP.lesen_chargeprofessional(pfad)
      self.assertEqual(r.programm, "Laden")
      self.assertEqual(r.start, IMP._dateizeit(pfad))       # ohne Start: Dateizeit
      self.nahe(IMP.zusammenfassung(r)["geladen"], 1.5 * 595 / 3600)
      r2 = IMP.lesen_chargeprofessional(pfad, richtung="entladen")
      self.assertEqual(r2.programm, "Entladen")
      ziel, d, g, e = self.rundlauf(r, "cp_en.amw")
      self.assertEqual(d["programm"], "Laden")
      self.assertEqual(_phasenfolge(g), "L")
      self.nahe(d["geladen"], 1.5 * 595 / 3600)


class TestLogview(Basis):
   def test_vorzeichen(self):
      r = IMP.lesen_logview(os.path.join(DATEN, "logview.csv"))
      self.assertEqual(r.programm, "Test")
      self.assertEqual("".join(IMP._phasenfolge(r.punkte)), "LEL")
      z = IMP.zusammenfassung(r)
      self.nahe(z["entladen"], 0.5)
      self.nahe(z["geladen"], 1200 / 3600)
      self.assertEqual(z["dauer"], 2720)
      ziel, d, g, e = self.rundlauf(r, "lv.amw")
      self.assertEqual(d["programm"], "Test")
      self.nahe(d["entladen"], 0.5)
      self.nahe(d["geladen"], 1200 / 3600)
      self.assertEqual(_phasenfolge(g), "LEL")
      self.assertEqual(len(g["umschaltungen"]), 2)


class TestAllgemein(Basis):
   ZUO = dict(zeit=0, zeit_art="hh:mm:ss", spannung=1, spannung_faktor=0.001, strom=2, strom_faktor=0.001,
              strom_vorzeichen="ohne", richtung=3, kopfzeilen=2, trenner=",", dezimal=".")

   def test_mv_ma_mitternacht(self):
      r = IMP.lesen_csv(os.path.join(DATEN, "allgemein.csv"), self.ZUO)
      self.assertEqual(r.programm, "Entladen/Laden")
      z = IMP.zusammenfassung(r)
      self.assertEqual(z["dauer"], 241 * 30)                # über Mitternacht fortlaufend
      self.nahe(z["entladen"], 0.5)
      self.nahe(z["geladen"], 0.8)
      self.nahe(z["umax"], 7.0, 0.001)
      ziel, d, g, e = self.rundlauf(r, "csv.amw", kanal=1, zellen=5)
      self.assertEqual(d["programm"], "Entladen/Laden")
      self.nahe(d["entladen"], 0.5)
      self.nahe(d["geladen"], 0.8)
      self.assertEqual(_phasenfolge(g), "EL")

   def test_ohne_richtungsspalte_auto(self):
      zo = dict(self.ZUO, richtung=None)
      r = IMP.lesen_csv(os.path.join(DATEN, "allgemein.csv"), zo)
      # ohne Kapazitätsspalte kein Abschnittswechsel erkennbar → eine Phase (Hinweis)
      self.assertEqual(len(IMP._phasenfolge(r.punkte)), 1)
      self.assertTrue(any("geschätzt" in h for h in r.hinweise))

   def test_vorzeichen(self):
      pfad = os.path.join(self.tmp, "vz.csv")
      with open(pfad, "w") as f:
         f.write("t;U;I\n")
         for k in range(50):
            f.write("%d;%s;%s\n" % (k * 60, ("%.3f" % (1.3 - 0.004 * k)).replace(".", ","), "-1,0"))
         for k in range(50, 100):
            f.write("%d;%s;%s\n" % (k * 60, ("%.3f" % (1.2 + 0.004 * (k - 50))).replace(".", ","), "0,5"))
      r = IMP.lesen_csv(pfad, dict(zeit=0, spannung=1, strom=2, kopfzeilen=1))
      self.assertEqual(r.programm, "Entladen/Laden")
      z = IMP.zusammenfassung(r)
      self.nahe(z["entladen"], 49 * 60 / 3600)
      self.nahe(z["geladen"], 0.5 * 49 * 60 / 3600)


class TestAmw(Basis):
   def test_alt_unveraendert(self):
      pfad = os.path.join(DATEN, "alt_kanal2.amw")
      r = IMP.lesen_amw(pfad)
      self.assertEqual(r.programm, "Entladen/Laden")
      self.assertEqual(r.start, datetime.datetime(2025, 2, 1, 10, 0, 0))
      self.assertEqual("".join(IMP._phasenfolge(r.punkte)), "EL")
      self.assertEqual(r.meta["kanal"], 2)
      self.assertEqual(r.meta["ilad"], 1.0)
      z = IMP.zusammenfassung(r)
      self.nahe(z["entladen"], 0.075)
      ziel = os.path.join(self.tmp, "kopie.amw")
      IMP.als_amw(r, ziel)
      with open(ziel, "rb") as a, open(pfad, "rb") as b:
         self.assertEqual(a.read(), b.read())
      d = _akkudb().messdatei_lesen(ziel)
      e = IMP.amw_zusammenfassung(ziel)
      for k in ("start", "kanal", "programm", "zellen", "cnenn", "dauer", "geladen", "entladen", "umax", "umin", "dp", "ergebnis", "n"):
         self.assertEqual(d[k], e[k], k)

   def test_lesen_dispatch(self):
      self.assertEqual(IMP.lesen(os.path.join(DATEN, "cp_englisch.csv")).programm, "Laden")
      with self.assertRaises(ValueError):
         IMP.lesen(os.path.join(DATEN, "allgemein.csv"))


class TestProgramm(unittest.TestCase):
   def test_folgen(self):
      def pk(f):
         return [(k, 1.0, 1.0, r) for k, r in enumerate(f)]
      for f, p in (("L", "Laden"), ("E", "Entladen"), ("EL", "Entladen/Laden"), ("LEL", "Test"),
                   ("LE", "Test"), ("ELEL", "Zyklisch"), ("LELEL", "Zyklisch"), ("", "Laden")):
         self.assertEqual(IMP.programm_ableiten(pk(f)), p, f)


if __name__ == "__main__":
   unittest.main()
