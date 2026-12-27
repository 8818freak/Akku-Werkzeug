# -*- coding: utf-8 -*-
# Tests für verlauf, paarung, bericht, etiketten und importdialog.
# Tests for verlauf, paarung, bericht, etiketten and importdialog.
#
# Ausführen / run:
#   cd <Projektordner/project folder> && HOME=<scratch> QT_QPA_PLATFORM=offscreen \
#      ./venv/bin/python -m unittest tests.test_auswertung -v
# HOME muß auf einen Scratch-Ordner zeigen (unter /tmp bzw. /private/tmp); sonst verweigern die Tests.
# HOME must point to a scratch folder (below /tmp or /private/tmp); otherwise the tests refuse to run.
# Es wird nie eine serielle Schnittstelle geöffnet.  No serial port is ever opened.
import base64
import datetime
import os
import pwd
import re
import shutil
import subprocess
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
DATEN = os.path.join(HIER, "daten")
SWIFT_SKRIPT = os.path.join(HIER, "qr_dekodieren.swift")


def _scratch_pruefen():
   """Nur mit Scratch-HOME laufen / only run with a scratch HOME."""
   home = os.environ.get("HOME", "")
   echt = pwd.getpwuid(os.getuid()).pw_dir
   if not home.startswith(("/private/tmp/", "/tmp/")) or os.path.realpath(home) == os.path.realpath(echt):
      raise RuntimeError("HOME=%r ist kein Scratch-Ordner – Tests verweigert / tests refused" % home)


_scratch_pruefen()

from PySide6 import QtWidgets                 # noqa: E402
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from pyalc7t import importe as IMP            # noqa: E402
from pyalc7t import akkudb                    # noqa: E402
from pyalc7t import verlauf as VER            # noqa: E402
from pyalc7t import paarung as PAA            # noqa: E402
from pyalc7t import etiketten as ETI          # noqa: E402
from pyalc7t import bericht as BER            # noqa: E402
from pyalc7t import importdialog as IMD       # noqa: E402

ARBEIT = os.path.join(os.path.expanduser("~"), "auswertung_arbeit")


def _db_frisch():
   """Test-Datenbank im Scratch-HOME neu anlegen und Arbeitsordner wechseln.
   Create a fresh test database in the scratch HOME and change into the work folder."""
   _scratch_pruefen()
   assert akkudb.DBPFAD.startswith(os.path.expanduser("~")), akkudb.DBPFAD
   for p in (akkudb.DBPFAD, akkudb.DBPFAD + "-wal", akkudb.DBPFAD + "-shm"):
      if os.path.exists(p):
         os.remove(p)
   if os.path.isdir(ARBEIT):
      shutil.rmtree(ARBEIT)
   os.makedirs(ARBEIT)
   os.chdir(ARBEIT)            # messung_zuordnen kopiert nach <cwd>/Akkus
   akkudb._cache.clear()
   try:
      from pyalc7t import gesundheit
      gesundheit._cache.clear()
   except Exception:
      pass


def _vorlage(c, name="NiMH AA 2000", zellen=1, cnenn=2.0, chemie="NiMH"):
   cur = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,chemie) VALUES(?,?,?,?,?,?,?)",
                   (name, 0, zellen, cnenn, 1.0, 1.0, chemie))
   return cur.lastrowid


def _akku(c, nummer, vid, bez=""):
   c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id,datum) VALUES(?,?,?,?)", (nummer, bez, vid, "2026-01-01"))


def _vorgang(c, nummer, ende, entladen, geladen=2.0, messdatei="", programm="Entladen/Laden"):
   c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,umax,umin,deltapeak,ergebnis,messdatei)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
             (nummer, 1, programm, ende, ende, geladen, entladen, 1.45, 1.0, 0.005, "Akku voll", messdatei))


def _amw_mit_ri(pfad, start, r_ohm, zellen=1):
   """Synthetische .amw: Entladen 1 A, dann Laden 1 A mit Spannungssprung 2·R (→ Ri = R).
   Synthetic .amw: discharge 1 A, then charge 1 A with a voltage jump of 2·R (→ Ri = R)."""
   pk = []
   for k in range(61):
      pk.append((k * 60, (1.25 - 0.002 * k) * zellen, 1.0, "E"))
   u0 = pk[-1][1]
   for k in range(61, 122):
      pk.append((k * 60, u0 + 2 * r_ohm + 0.002 * (k - 61) * zellen, 1.0, "L"))
   reihe = IMP.Messreihe(start=start, punkte=pk, programm="Entladen/Laden", quelle="Test")
   IMP.als_amw(reihe, pfad, kanal=1, zellen=zellen, cnenn=2.0, ilad=1.0, ientl=1.0)
   return pfad


# --------------------------------------------------------------------------- rein / pure
class TestPaarung(unittest.TestCase):
   def test_gruppen_toleranz_und_streuung(self):
      d = [dict(nummer="1", kap=2.00, ri=0.050, schluessel="nimh"),
           dict(nummer="2", kap=2.02, ri=0.052, schluessel="nimh"),
           dict(nummer="3", kap=1.99, ri=0.049, schluessel="nimh"),
           dict(nummer="4", kap=2.01, ri=0.051, schluessel="nimh"),
           dict(nummer="5", kap=1.60, ri=0.050, schluessel="nimh"),     # Kapazität zu klein
           dict(nummer="6", kap=2.00, ri=0.120, schluessel="nimh"),     # Ri zu hoch
           dict(nummer="7", kap=2.00, ri=0.050, schluessel="nicd"),     # andere Chemie
           dict(nummer="8", kap=None, ri=0.050, schluessel="nimh")]     # nie gemessen
      g = PAA.gruppen(d, 4, 3.0, 15.0)
      self.assertEqual(len(g), 1)
      self.assertEqual(sorted(g[0]["nummern"]), ["1", "2", "3", "4"])
      self.assertLessEqual(g[0]["streuung_kap"], 3.0)
      self.assertLessEqual(g[0]["streuung_ri"], 15.0)
      # Paare: nach Streuung sortiert, disjunkt / pairs: sorted by spread, disjoint
      g2 = PAA.gruppen(d, 2, 3.0, 15.0)
      alle = [n for x in g2 for n in x["nummern"]]
      self.assertEqual(len(alle), len(set(alle)))
      self.assertEqual([x["streuung"] for x in g2], sorted(x["streuung"] for x in g2))
      self.assertNotIn("5", alle); self.assertNotIn("7", alle); self.assertNotIn("8", alle)

   def test_ohne_ri(self):
      d = [dict(nummer=str(i), kap=2.0 + 0.01 * i, ri=None) for i in range(6)]
      self.assertEqual(PAA.gruppen(d, 3, 3.0, 15.0), [])            # ohne Ri-Werte nichts
      g = PAA.gruppen(d, 3, 3.0, None)
      self.assertEqual(len(g), 2)
      self.assertIsNone(g[0]["streuung_ri"])

   def test_enge_toleranz(self):
      d = [dict(nummer="a", kap=2.0, ri=0.05), dict(nummer="b", kap=2.1, ri=0.05)]
      self.assertEqual(PAA.gruppen(d, 2, 2.0, 15.0), [])            # ±2,4 % Abweichung > 2 %
      self.assertEqual(len(PAA.gruppen(d, 2, 3.0, 15.0)), 1)
      with self.assertRaises(ValueError):
         PAA.gruppen(d, 1)


class TestKennung(unittest.TestCase):
   def test_parsen(self):
      f = ETI.kennung_parsen
      self.assertEqual(f("alc://akku/12"), "12")
      self.assertEqual(f("ALC://AKKU/0815"), "0815")
      self.assertEqual(f("  alc://akku/12\n"), "12")
      self.assertEqual(f("alc://akku/A%2F7%20x"), "A/7 x")
      self.assertEqual(f("alc://akku/12/"), "12")
      self.assertEqual(f("alc://akku/12?x=1"), "12")
      self.assertEqual(f("alcÖ--akku-12"), "12")          # US-Scanner an deutscher Tastatur
      self.assertEqual(f("12"), "12")
      self.assertEqual(f("Akku-7b"), "Akku-7b")
      self.assertIsNone(f(""))
      self.assertIsNone(f(None))
      self.assertIsNone(f("alc://akku/"))
      self.assertIsNone(f("http://example.org/12"))
      self.assertIsNone(f("alc://geraet/3"))

   def test_rundlauf_kennung(self):
      for nr in ("1", "0815", "A/7 x", "Zelle ä#3"):
         self.assertEqual(ETI.kennung_parsen(ETI.kennung(nr)), nr)
      self.assertEqual(ETI.kennung("A/7"), "akkuwerkzeug://akku/A%2F7")


class TestEtikettenPdf(unittest.TestCase):
   def setUp(self):
      self.ordner = os.path.join(os.path.expanduser("~"), "auswertung_pdf")
      os.makedirs(self.ordner, exist_ok=True)

   def test_alle_formate(self):
      for schl in ETI.FORMATE:
         ziel = os.path.join(self.ordner, "etiketten_%s.pdf" % schl.replace(" ", "_"))
         _, seiten = ETI.etiketten_pdf([("1", "Eneloop AA"), ("22", ""), ("A/7", "Satz Kamera")], ziel, schl,
                                       start=2, kopien=2)
         with open(ziel, "rb") as f:
            self.assertEqual(f.read(4), b"%PDF", schl)
         erwartet = 6 if ETI.FORMATE[schl]["papier"] is None else 1
         self.assertEqual(seiten, erwartet, schl)

   def test_bogenwechsel_und_frei(self):
      fmt = ETI.format_frei(40, 20, ETI.A4, 2, 2, 10, 10, 5, 5)
      self.assertEqual(ETI.je_seite(fmt), 4)
      ziel = os.path.join(self.ordner, "frei.pdf")
      _, seiten = ETI.etiketten_pdf(["%d" % i for i in range(7)], ziel, fmt, start=3)   # 1 + 4 + 2
      self.assertEqual(seiten, 3)

   def test_ecc_wahl(self):
      m, ecc_klein, modul = ETI.qr_waehlen(ETI.kennung("12"), 8.4)    # L4730: ~8,4 mm Kante
      self.assertIn(ecc_klein, "LM")
      m, ecc_gross, modul = ETI.qr_waehlen(ETI.kennung("12"), 33.0)   # 3474
      self.assertEqual(ecc_gross, "H")
      self.assertGreaterEqual(modul, ETI.MIN_MODUL_MM)


@unittest.skipUnless(shutil.which("swift"), "swift fehlt / swift missing")
class TestEtikettQr(unittest.TestCase):
   def test_dekodieren(self):
      ordner = os.path.join(os.path.expanduser("~"), "auswertung_pdf")
      os.makedirs(ordner, exist_ok=True)
      for nr, fmt in (("12", "L4730"), ("A/7 ä", "3667"), ("0815", "DK-11204")):
         img = ETI.etikett_bild(nr, "Testakku", fmt, dpi=600)
         self.assertFalse(img.isNull())
         pfad = os.path.join(ordner, "qr_%s.png" % fmt)
         self.assertTrue(img.save(pfad, "PNG"))
         env = dict(os.environ)
         env.setdefault("CLANG_MODULE_CACHE_PATH", os.path.join(os.path.expanduser("~"), "swift_cache"))
         # Mac-App 0.6.0: Bogen-Etiketten tragen ab Werk DataMatrix „AW:<Nummer>“ / DataMatrix "AW:<number>" by default
         p = subprocess.run(["swift", SWIFT_SKRIPT, pfad, "datamatrix"], capture_output=True, timeout=300, env=env)
         gelesen = [base64.b64decode(b).decode("utf-8")
                    for b in re.findall(r"QR:([A-Za-z0-9+/=]+)", p.stdout.decode("utf-8", "replace"))]
         self.assertIn("AW:" + nr, gelesen, "%s %s: %r %r" % (nr, fmt, p.stdout[-300:], p.stderr[-300:]))
         self.assertEqual(ETI.kennung_parsen(gelesen[0]), nr)


# --------------------------------------------------------------------------- mit Datenbank / with database
class TestMitDatenbank(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      _db_frisch()
      cls.mess = os.path.join(ARBEIT, "mess")
      os.makedirs(cls.mess)
      with akkudb.db() as c:
         vid = _vorlage(c)
         vid2 = _vorlage(c, "NiCd Sub-C", 1, 2.0, "NiCd")
         # T1: Kapazität gesunken auf 70 % / capacity dropped to 70 %
         _akku(c, "T1", vid, "alter Akku")
         for i, ah in enumerate((1.95, 1.8, 1.6, 1.4)):
            _vorgang(c, "T1", "2026-0%d-01 12:00" % (i + 1), ah)
         # T2: gesund / healthy
         _akku(c, "T2", vid, "guter Akku")
         for i, ah in enumerate((1.98, 1.97)):
            _vorgang(c, "T2", "2026-0%d-02 12:00" % (i + 1), ah)
         # T3: Kapazität gut, Innenwiderstand verdoppelt / capacity fine, internal resistance doubled
         _akku(c, "T3", vid, "Ri steigt")
         for i, r in enumerate((0.040, 0.042, 0.080, 0.085)):
            p = _amw_mit_ri(os.path.join(cls.mess, "t3_%d.amw" % i), datetime.datetime(2026, i + 1, 3, 10, 0), r)
            _vorgang(c, "T3", "2026-0%d-03 12:00" % (i + 1), 1.9, messdatei=p)
         # Temperaturzeilen (Format wie von energie.temperaturen gelesen) / temperature lines
         with open(p, "a", encoding="utf-8") as f:
            for k in range(0, 7200, 600):
               f.write("# %06d Temperatur: Akku %.1f °C Trafo %.1f °C Kühlkörper %.1f °C\n" % (k, 22 + k / 600, 30 + k / 900, 27 + k / 800))
         cls.temp_datei = p
         # Paarungs-Kandidaten / matching candidates
         for nr, ah in (("P1", 1.90), ("P2", 1.91), ("P3", 1.89), ("P4", 1.50)):
            _akku(c, nr, vid)
            _vorgang(c, nr, "2026-05-01 12:00", ah)
         _akku(c, "I1", vid, "Import")
         _akku(c, "N1", vid2)
         _vorgang(c, "N1", "2026-05-01 12:00", 1.90)

   def test_warnung_kapazitaet(self):
      w = VER.warnung("T1")
      self.assertIsNotNone(w)
      self.assertIn("70 %", w)
      self.assertIsNone(VER.warnung("T2"))
      self.assertIsNone(VER.warnung("T1", schwelle_kap=60))
      self.assertIsNone(VER.warnung("gibtsnicht"))

   def test_warnung_innenwiderstand(self):
      d = VER.daten("T3")
      self.assertEqual(len(d["ri"]), 4)
      self.assertAlmostEqual(d["ri"][0][1], 0.040, delta=0.005)
      w = VER.warnung("T3")
      self.assertIsNotNone(w)
      self.assertIn("Innenwiderstand", w)
      self.assertIsNone(VER.warnung("T3", schwelle_ri=150))
      self.assertIn("Innenwiderstand", VER.html("T3"))

   def test_bild(self):
      img = VER.bild("T3", 400, 200, 1.0)
      self.assertFalse(img.isNull())
      self.assertEqual((img.width(), img.height()), (400, 200))
      self.assertFalse(VER.bild("T2", 300, 150, 1.0).isNull())
      self.assertIsNone(VER.temperaturbild(os.path.join(self.mess, "gibtsnicht.amw")))
      try:
         from pyalc7t import energie   # noqa: F401
      except ImportError:
         self.skipTest("energie-Modul fehlt")
      self.assertEqual(len(VER.temperaturen(self.temp_datei)), 12)
      t = VER.temperaturbild(self.temp_datei, 300, 150, 1.0)
      self.assertIsNotNone(t)
      self.assertFalse(t.isNull())

   def test_paarung_kandidaten(self):
      d = PAA.kandidaten()
      nr = {x["nummer"] for x in d}
      self.assertTrue({"P1", "P2", "P3", "P4", "N1"} <= nr)
      g = PAA.gruppen(d, 3, 3.0, None)
      self.assertTrue(any(sorted(x["nummern"]) == ["P1", "P2", "P3"] for x in g)
                      or any(set(x["nummern"]) <= {"P1", "P2", "P3", "T3", "T2"} for x in g))
      for x in g:
         self.assertNotIn("N1", x["nummern"])        # NiCd nicht mit NiMH
      self.assertEqual({x["nummer"] for x in PAA.kandidaten("NiCd")}, {"N1"})

   def test_bericht_pdf(self):
      ziel = os.path.join(ARBEIT, "bericht_einzel.pdf")
      _, seiten = BER.erzeugen(["T3"], ziel)
      with open(ziel, "rb") as f:
         self.assertEqual(f.read(4), b"%PDF")
      self.assertGreaterEqual(seiten, 1)
      ziel = os.path.join(ARBEIT, "bericht_satz.pdf")
      _, seiten = BER.erzeugen(["T1", "T2", "T3"], ziel)
      with open(ziel, "rb") as f:
         self.assertEqual(f.read(4), b"%PDF")
      self.assertGreaterEqual(seiten, 3)
      html, bilder = BER.bericht_html(["T1"])
      self.assertIn("Stammdaten", html)
      self.assertIn("Alterung", html)
      html, bilder = BER.bericht_html(["T3"])
      self.assertTrue(any(k.startswith("verlauf_") for k in bilder))
      try:
         from pyalc7t import energie   # noqa: F401
         self.assertTrue(any(k.startswith("temp_") for k in bilder))
      except ImportError:
         pass

   def test_etiketten_aus_db(self):
      ziel = os.path.join(ARBEIT, "etiketten_db.pdf")
      ETI.erzeugen(["T1", "T2"], ziel, "3474")
      with open(ziel, "rb") as f:
         self.assertEqual(f.read(4), b"%PDF")

   def test_import_rundlauf(self):
      # Arbeitsordner fest setzen (andere Tests im selben Lauf ändern ihn) / pin the working folder
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.put("pyalc7t", "workdir", ARBEIT)
      except Exception:
         pass
      zuo = dict(zeit=0, zeit_art="hh:mm:ss", spannung=1, spannung_faktor=0.001, strom=2, strom_faktor=0.001,
                 strom_vorzeichen="ohne", richtung=3, kopfzeilen=2, trenner=",", dezimal=".")
      with akkudb.db() as c:
         vorher = c.execute("SELECT COUNT(*) FROM vorgaenge WHERE nummer='I1'").fetchone()[0]
      erg = IMD.importieren(os.path.join(DATEN, "allgemein.csv"), "i1",
                            dict(format="csv", zuordnung=zuo, start=datetime.datetime(2026, 7, 1, 23, 30), zellen=5))
      self.assertIsNone(erg["doppelt"])
      self.assertEqual(erg["nummer"], "I1")
      self.assertTrue(erg["ziel"].startswith(os.path.join(ARBEIT, "Importe")))
      self.assertAlmostEqual(erg["d"]["entladen"], 0.5, delta=0.01)
      with akkudb.db() as c:
         rows = c.execute("SELECT * FROM vorgaenge WHERE nummer='I1' ORDER BY id").fetchall()
      self.assertEqual(len(rows), vorher + 1)
      self.assertEqual(rows[-1]["programm"], "Entladen/Laden")
      self.assertAlmostEqual(rows[-1]["entladen"], 0.5, delta=0.01)
      self.assertTrue(os.path.exists(rows[-1]["messdatei"]))
      # dieselbe Messung noch einmal → als doppelt erkannt, nichts eingetragen
      erg2 = IMD.importieren(os.path.join(DATEN, "allgemein.csv"), "I1",
                             dict(format="csv", zuordnung=zuo, start=datetime.datetime(2026, 7, 1, 23, 30)))
      self.assertEqual(erg2["doppelt"], "I1")
      with akkudb.db() as c:
         self.assertEqual(c.execute("SELECT COUNT(*) FROM vorgaenge WHERE nummer='I1'").fetchone()[0], vorher + 1)
      # ChargeProfessional mit automatischer Erkennung / with automatic detection
      erg3 = IMD.importieren(os.path.join(DATEN, "cp_deutsch.csv"), "I1", dict(start=datetime.datetime(2026, 8, 1, 9, 0)))
      self.assertEqual(erg3["format"], "chargeprofessional")
      self.assertIsNone(erg3["doppelt"])
      # .amw wird unverändert übernommen / .amw is taken over unchanged
      erg4 = IMD.importieren(os.path.join(DATEN, "alt_kanal2.amw"), "I1")
      self.assertEqual(erg4["format"], "amw")
      with open(erg4["ziel"], "rb") as a, open(os.path.join(DATEN, "alt_kanal2.amw"), "rb") as b:
         self.assertEqual(a.read(), b.read())
      with self.assertRaises(ValueError):
         IMD.importieren(os.path.join(DATEN, "allgemein.csv"), "gibtsnicht", dict(format="csv", zuordnung=zuo))
      with self.assertRaises(ValueError):
         IMD.importieren(os.path.join(DATEN, "allgemein.csv"), "I1", dict(format="csv"))   # ohne Zuordnung


   def test_dialoge(self):
      """Dialoge lassen sich offscreen aufbauen (ohne exec) / dialogs can be built offscreen (without exec)."""
      v = VER.VerlaufDialog(None, "T3")
      self.assertGreater(v.vorgang.count(), 0)
      p = PAA.PaarungDialog(None)
      self.assertIn("Akkus mit gemessener Kapazität", p.status.text())
      e = ETI.EtikettenDialog(None, ["T1"])
      e.format.setCurrentIndex(e.format.findData("frei"))
      self.assertIn("AW:T1", e.info.text())                 # 0.6.0: DataMatrix-Kurzinhalt
      BER.BerichtDialog(None, ["T1", "T2"])
      ETI.KennungDialog(None)
      i = IMD.ImportDialog(None, "T2", [os.path.join(DATEN, "cp_deutsch.csv"), os.path.join(DATEN, "allgemein.csv")])
      self.assertEqual(i.optionen()["format"], "chargeprofessional")
      self.assertEqual(i.zellen.value(), 1)
      i.liste.setCurrentRow(1)
      o = i.optionen()
      self.assertEqual(o["format"], "csv")
      self.assertEqual(o["zuordnung"]["spannung"], 1)
      self.assertEqual(o["zuordnung"]["spannung_faktor"], 0.001)
      self.assertEqual(o["zuordnung"]["kopfzeilen"], 2)
      i.probe()
      self.assertIn("allgemein.csv", i.ergebnis.toPlainText())


class TestEinrichten(unittest.TestCase):
   """Menüpunkte lassen sich ohne Hauptprogramm einhängen / menu items can be added without the main program."""

   def test_menues(self):
      class Alc:
         pass
      alc = Alc()
      alc.ui = QtWidgets.QMainWindow()
      menu = QtWidgets.QMenu("Akkus")
      for mod in (VER, PAA, BER, ETI, IMD):
         mod.einrichten(alc, menu)
      texte = [a.text() for a in menu.actions()]
      for t in ("Verlauf und Alterung …", "Zellen-Paarung …", "Bericht als PDF …", "Akku-Etiketten drucken …",
                "Akku-Kennung öffnen …", "Messungen importieren …"):
         self.assertIn(t, texte)
      self.assertTrue(all(a.menuRole() == a.MenuRole.NoRole for a in menu.actions()))


if __name__ == "__main__":
   unittest.main()
