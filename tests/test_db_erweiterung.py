# -*- coding: utf-8 -*-
# Tests für die Datenbank-Erweiterung: Migration mit Sicherung, Fälligkeiten, Ausmusterungs-Vorschlag,
# Energie aus .amw, Einsatz-Verlauf, Meßdateien mehrerer Geräte.
# Tests for the database extension: migration with backup, due tasks, retirement suggestion, energy from
# .amw, usage history, measurement files of several devices.
#
# Ausführen / run:
#   cd <Projektordner/project folder> && HOME=<scratch> QT_QPA_PLATFORM=offscreen \
#      ./venv/bin/python -m unittest tests.test_db_erweiterung -v
# Die Tests weigern sich, wenn HOME das echte Home ist (echte Datenbank!).
# The tests refuse to run when HOME is the real home folder (real database!).
import datetime
import json
import os
import pwd
import sqlite3
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))


def _home_pruefen():
   """Nur mit Scratch-HOME laufen. / run only with a scratch HOME."""
   home = os.path.realpath(os.environ.get("HOME", ""))
   echt = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
   if not home or home == echt or not home.startswith(("/private/tmp", "/tmp")):
      raise RuntimeError("HOME=%r ist kein Scratch-Ordner – Test verweigert, damit die echte Datenbank "
                         "unberührt bleibt. / refusing: HOME is not a scratch folder." % home)


_home_pruefen()

from PySide6 import QtWidgets                    # noqa: E402
from pyalc7t import akkudb as A                  # noqa: E402
from pyalc7t import gesundheit as GES            # noqa: E402
from pyalc7t import erinnerung as ERI            # noqa: E402
from pyalc7t import lebenslauf as LL             # noqa: E402
from pyalc7t import einsatz as EIN               # noqa: E402
from pyalc7t import energie as EN                # noqa: E402
from pyalc7t import sicherung as SI              # noqa: E402
from pyalc7t import kachel                       # noqa: E402
from pyalc7t.alcconfig import ALCCONFIG          # noqa: E402

MITTEILUNGEN = []
kachel.mitteilung = lambda titel, text, art="info": MITTEILUNGEN.append((titel, text))   # keine echten Mitteilungen

# Schema vor dieser Erweiterung / schema before this extension
ALT_SCHEMA = """
   CREATE TABLE vorlagen(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, akkutyp INTEGER NOT NULL,
      zellen INTEGER NOT NULL, cnenn REAL NOT NULL, ilad REAL NOT NULL, ientl REAL NOT NULL, notiz TEXT DEFAULT '',
      hersteller TEXT DEFAULT '', typbez TEXT DEFAULT '', bauform TEXT DEFAULT '', chemie TEXT DEFAULT '',
      profil TEXT DEFAULT 'normal', lsd INTEGER DEFAULT 0);
   CREATE TABLE akkus(nummer TEXT PRIMARY KEY, bezeichnung TEXT DEFAULT '', vorlage_id INTEGER,
      herkunft TEXT DEFAULT '', notiz TEXT DEFAULT '', datum TEXT DEFAULT '', ausgemustert INTEGER DEFAULT 0,
      ausgemustert_seit TEXT DEFAULT '', ausgemustert_grund TEXT DEFAULT '', erinnerung TEXT DEFAULT 'auto',
      erinnert_bis TEXT DEFAULT '', geladen_nachtrag TEXT DEFAULT '');
   CREATE TABLE vorgaenge(id INTEGER PRIMARY KEY, nummer TEXT, kanal INTEGER, programm TEXT,
      start TEXT, ende TEXT, geladen REAL, entladen REAL, umax REAL, umin REAL,
      deltapeak REAL, ergebnis TEXT, messdatei TEXT);
   CREATE TABLE logbuch(id INTEGER PRIMARY KEY, nummer TEXT, zeit TEXT, kanal INTEGER, art TEXT, text TEXT);
   CREATE TABLE lsd_pruefung(id INTEGER PRIMARY KEY, nummer TEXT NOT NULL, phase TEXT NOT NULL, gestartet TEXT,
      wartetage INTEGER, referenz_prog TEXT DEFAULT '', referenz_ah REAL, geladen_am TEXT DEFAULT '',
      faellig_am TEXT DEFAULT '', rest_ah REAL, teil_ah REAL DEFAULT 0, tage REAL, prozent REAL,
      ergebnis TEXT DEFAULT '', bewertung TEXT DEFAULT '', kalender INTEGER DEFAULT 0,
      kalender_uid TEXT DEFAULT '', kalender_art TEXT DEFAULT '', aktiv INTEGER DEFAULT 1,
      beendet TEXT DEFAULT '', gefragt INTEGER DEFAULT 0, letzter_vorgang INTEGER DEFAULT 0);
"""

JETZT = datetime.datetime(2026, 12, 25, 12, 0)


def _t(tage):
   """Zeitpunkt vor <tage> Tagen als DB-Text. / timestamp <tage> days ago as DB text."""
   return (JETZT - datetime.timedelta(days=tage)).strftime("%Y-%m-%d %H:%M")


def amw_schreiben(pfad, programm="Entl./Laden", kanal=1, geraet=None, start=None, temperatur=True):
   """Synthetische Meßdatei: 1 h Entladen 0,5 A bei 4,8 V, dann 30 min Laden 1 A bei 5,0 V (alle 60 s).
   Synthetic file: 1 h discharge 0.5 A at 4.8 V, then 30 min charge 1 A at 5.0 V (every 60 s)."""
   start = start or JETZT - datetime.timedelta(days=1)
   z = ["# Messdatendatei des Programms pyalc7t angelegt %s" % start.strftime("%d-%m-%Y %H:%M:%S"), "#"]
   if geraet:
      z.append("# Gerät: %d ALC 8500 Expert" % geraet)
   z += ["# Kanal:         %6d         Programm:     %s" % (kanal, programm),
         "# Zellenzahl:         4         Akkutyp:      NiCd/NiMH",
         "# Nennspannung:    4.80 V     Ladestrom:    1.000 A",
         "# Nennkapazität:  2.000 Ah    Entladestrom: 0.500 A", "#", "# Messwerte",
         "# Zeit [Sek] Spannung [V] Strom [A]"]
   for t in range(0, 3600, 60):
      z.append("  %06d        4.800      0.500" % t)
      if temperatur and t == 600:
         z.append("# Temperatur: 000600 Akku 25.5 Trafo - Kühlkörper 30,1")
   if programm != "Entladen":
      z.append("# 003600 Messwert beim Umschalten: 4.600 V 1.000 A")
      z.append("# 003600 Umgeschaltet auf Laden - entladene Kapazität  0.500 Ah")
      for t in range(3660, 5460, 60):
         z.append("  %06d        5.000      1.000" % t)
         if temperatur and t == 4200:
            z.append("# Temperatur: 004200 Akku 31.0 °C Trafo 40.0 °C Kühlkörper 35.0 °C")
   z += ["#", "# Programmende", "# Zuletzt geladen:      0.500 Ah", "# Zuletzt entladen:     0.500 Ah"]
   with open(pfad, "w", encoding="utf-8") as f:
      f.write("\n".join(z) + "\n")
   return pfad


class Basis(unittest.TestCase):
   def setUp(self):
      self.tmp = tempfile.mkdtemp(prefix="dberw_", dir=os.path.expanduser("~"))
      self.sich = os.path.join(self.tmp, "Sicherungen")
      ALCCONFIG.put("pyalc7t", "sicherung_ordner", self.sich)
      ALCCONFIG.put("pyalc7t", "workdir", self.tmp)
      A.DBPFAD = os.path.join(self.tmp, "akkus.sqlite")
      A._GEPRUEFT.clear(); A._cache.clear(); GES._cache.clear()
      A._ALC[0] = None
      self.alt_cwd = os.getcwd()
      os.chdir(self.tmp)
      MITTEILUNGEN.clear()

   def tearDown(self):
      os.chdir(self.alt_cwd)

   def vorlage(self, name="NiMH AA", akkutyp=0, chemie="NiMH", zellen=1, cnenn=2.0, intervalle=""):
      with A.db() as c:
         return c.execute("""INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,chemie,intervalle)
                             VALUES(?,?,?,?,?,?,?,?)""", (name, akkutyp, zellen, cnenn, 0.5, 0.5, chemie, intervalle)).lastrowid

   def akku(self, nr, vid, **kw):
      sp = dict(nummer=nr, bezeichnung="Akku " + nr, vorlage_id=vid)
      sp.update(kw)
      with A.db() as c:
         c.execute("INSERT INTO akkus(%s) VALUES(%s)" % (",".join(sp), ",".join("?" * len(sp))), list(sp.values()))

   def vorgang(self, nr, programm, tage, entladen=0.0, geladen=1.0, ergebnis="Akku voll", messdatei=""):
      with A.db() as c:
         return c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis,messdatei)
                             VALUES(?,?,?,?,?,?,?,?,?)""", (nr, 1, programm, _t(tage + 0.1), _t(tage), geladen, entladen,
                                                            ergebnis, messdatei)).lastrowid


# --------------------------------------------------------------------------- Migration
class TestMigration(Basis):
   def alte_db(self):
      c = sqlite3.connect(A.DBPFAD)
      c.executescript(ALT_SCHEMA)
      c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl) VALUES('Typ',0,4,2.0,1,0.5)")
      c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id,erinnerung) VALUES('7','alt',1,'5')")
      c.execute("INSERT INTO vorgaenge(nummer,kanal,programm,ende,geladen,entladen) VALUES('7',2,'Test','2025-01-01 10:00',1.9,1.8)")
      c.execute("INSERT INTO logbuch(nummer,zeit,kanal,art,text) VALUES('7','2025-01-01 10:00:00',2,'ende','fertig')")
      c.commit(); c.close()

   def test_migration_mit_sicherung(self):
      self.alte_db()
      with A.db() as c:
         fehlt = A.schema_fehlt(c)
         self.assertEqual(fehlt, [])
         for t, sp in (("vorgaenge", ("geraet", "energie_wh", "energie_entl_wh", "temp_max")), ("logbuch", ("geraet",)),
                       ("akkus", ("kaufdatum", "haendler", "preis", "einsatzort", "intervalle")),
                       ("vorlagen", ("intervalle",))):
            da = {r[1] for r in c.execute("PRAGMA table_info(%s)" % t)}
            for s in sp:
               self.assertIn(s, da, "%s.%s" % (t, s))
         tabellen = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
         self.assertTrue({"einsatzgeraete", "einsatz"} <= tabellen)
         a = c.execute("SELECT * FROM akkus WHERE nummer='7'").fetchone()
         self.assertEqual((a["bezeichnung"], a["erinnerung"]), ("alt", "5"))
         v = c.execute("SELECT * FROM vorgaenge").fetchone()
         self.assertEqual((v["entladen"], v["geraet"], v["kanal"]), (1.8, 1, 2))
         self.assertEqual(c.execute("SELECT geraet FROM logbuch").fetchone()[0], 1)
      sicherungen = [f for f in os.listdir(self.sich) if f.endswith("vor-migration.sqlite")]
      self.assertEqual(len(sicherungen), 1, os.listdir(self.sich))
      with open(os.path.join(self.sich, sicherungen[0] + ".txt"), encoding="utf-8") as f:
         txt = f.read()
      self.assertIn("einsatzgeraete", txt); self.assertIn("vorgaenge.geraet", txt)
      # Sicherung enthält den alten Stand / backup holds the old state
      c = sqlite3.connect(os.path.join(self.sich, sicherungen[0]))
      self.assertNotIn("geraet", {r[1] for r in c.execute("PRAGMA table_info(vorgaenge)")})
      c.close()
      # zweiter Lauf: keine weitere Sicherung / second run: no further backup
      A._GEPRUEFT.clear()
      A.db().close()
      self.assertEqual(len([f for f in os.listdir(self.sich) if f.endswith("vor-migration.sqlite")]), 1)

   def test_import_pruefung(self):
      self.alte_db()
      info = SI.vorbereiten(A.DBPFAD)
      try:
         c = sqlite3.connect(info["db"])
         tabellen = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
         self.assertTrue({"einsatzgeraete", "einsatz"} <= tabellen)
         self.assertIn("geraet", {r[1] for r in c.execute("PRAGMA table_info(vorgaenge)")})
         c.close()
      finally:
         SI.aufraeumen_import(info)

   def test_neue_db_keine_sicherung(self):
      A.db().close()
      self.assertFalse(os.path.isdir(self.sich) and os.listdir(self.sich))

   def test_ereignis_schluessel(self):
      vid = self.vorlage(); self.akku("1", vid)
      A.ereignis("1", 21, "info", "Gerät 2 Kanal 1")
      A.ereignis("1", 3, "info", "Gerät 1 Kanal 3")
      A.ereignis("1", 2, "info", "Gerät 3 Kanal 2", 3)
      with A.db() as c:
         rows = [(r["kanal"], r["geraet"]) for r in c.execute("SELECT kanal, geraet FROM logbuch ORDER BY id")]
      self.assertEqual(rows, [(1, 2), (3, 1), (2, 3)])
      self.assertEqual(A.kanal_text(1, 2), "1 (Gerät 2)")
      self.assertEqual(A.kanal_text(3, 1), "3")


# --------------------------------------------------------------------------- Fälligkeiten
class TestFaellig(Basis):
   def setUp(self):
      super().setUp()
      self.ni = self.vorlage("NiMH AA", 0, "NiMH")
      self.li = self.vorlage("Li-Ion 18650", 4, "Li-Ion", cnenn=3.0)
      self.akku("1", self.ni)                         # Laden vor 150 Tagen, nie gemessen
      self.vorgang("1", "Laden", 150)
      self.akku("2", self.ni, datum="2026-12-01")     # neu, ohne Vorgänge
      self.akku("3", self.li)                         # Test vor 30 Tagen
      self.vorgang("3", "Test", 30, entladen=2.9)
      self.akku("4", self.ni, ausgemustert=1)         # ausgemustert
      self.vorgang("4", "Laden", 400)

   def finde(self, liste, nr, aufgabe):
      return next((f for f in liste if f["nummer"] == nr and f["aufgabe"] == aufgabe), None)

   def test_familien(self):
      self.assertEqual(ERI.familie(A.akku("3")), "liion")
      self.assertEqual(ERI.familie(A.akku("1")), "nimh")
      self.assertEqual(ERI.STANDARD_INTERVALLE["nicd"]["pflege"], 1)
      self.assertEqual(ERI.STANDARD_INTERVALLE["liion"]["pflege"], 0)

   def test_faellige(self):
      f = ERI.faellige(JETZT)
      self.assertTrue(f)
      self.assertNotIn("4", {x["nummer"] for x in f})               # ausgemustert ausgeblendet
      lager = self.finde(f, "1", "lager")
      self.assertIsNotNone(lager); self.assertEqual(lager["art"], "faellig")
      self.assertEqual(self.finde(f, "1", "pflege")["art"], "faellig")
      self.assertEqual(self.finde(f, "1", "kaptest")["grund"], "noch nie vollständig gemessen")
      form = self.finde(f, "2", "formierung")
      self.assertIsNotNone(form); self.assertEqual(form["art"], "faellig")
      self.assertIsNone(self.finde(f, "2", "kaptest"))              # Formierung deckt die Messung ab
      self.assertIsNone(self.finde(f, "3", "pflege"))                # Lithium: keine Pflegezyklen
      self.assertIsNone(self.finde(f, "3", "kaptest"))               # Test vor 30 Tagen, 12 Monate
      # sortiert: erst alle fälligen, innerhalb nach Datum / sorted: due first, then by date
      arten = [x["art"] for x in f]
      self.assertEqual(arten, sorted(arten, key=lambda a: {"faellig": 0, "bald": 1}[a]))
      fa = [x["faellig"] for x in f if x["art"] == "faellig"]
      self.assertEqual(fa, sorted(fa))
      # alle Aufgaben: Lithium-Lagerladung nach 6 Monaten ab Test / all tasks: Li storage 6 months after test
      alle = ERI.aufgaben(JETZT)
      self.assertEqual(self.finde(alle, "3", "lager")["art"], "ok")
      self.assertEqual(self.finde(alle, "3", "kaptest")["art"], "ok")

   def test_intervalle_ueberschreiben(self):
      ERI.intervalle_setzen({"pflege": 0}, nummer="1")
      ERI.intervalle_setzen({"kaptest": 1}, vorlage_id=self.li)
      self.assertEqual(ERI.intervalle_lesen(nummer="1"), {"pflege": 0})
      f = ERI.faellige(JETZT)
      self.assertIsNone(self.finde(f, "1", "pflege"))
      self.assertIn(self.finde(f, "3", "kaptest")["art"], ("faellig", "bald"))
      iv = ERI.intervalle(A.akku("3"))
      self.assertEqual(iv["kaptest"], (1, "typ"))
      self.assertEqual(iv["pflege"], (0, "standard"))
      # Lagerladung je Akku aus / storage charge off per battery
      ERI.intervalle_setzen({"lager": 0}, nummer="1")
      self.assertEqual(ERI.status("1", JETZT)["art"], "aus")
      ERI.intervalle_setzen({"lager": None, "pflege": None}, nummer="1")
      self.assertEqual(ERI.intervalle_lesen(nummer="1"), {})
      self.assertEqual(ERI.status("1", JETZT)["art"], "faellig")

   def test_spaeter_und_mitteilung(self):
      ERI.spaeter_aufgabe("1", "pflege", JETZT)
      self.assertEqual(self.finde(ERI.faellige(JETZT), "1", "pflege")["art"], "bald")
      ALCCONFIG.put("pyalc7t", "aufgaben_mitgeteilt", "")
      ERI.mitteilung_setzen("kaptest", False)
      erg = ERI.pruefen_aufgaben(True, JETZT)
      self.assertIn("formierung", erg); self.assertNotIn("kaptest", erg)
      self.assertEqual(len(MITTEILUNGEN), 1)
      self.assertIn("Formierung: 2", MITTEILUNGEN[0][1])
      ERI.pruefen_aufgaben(True, JETZT)                      # gleicher Tag: keine zweite Mitteilung
      self.assertEqual(len(MITTEILUNGEN), 1)
      ERI.mitteilung_setzen("kaptest", True)


# --------------------------------------------------------------------------- Ausmusterung
class TestLebenslauf(Basis):
   def test_vorschlag(self):
      vid = self.vorlage(cnenn=2.0)
      self.akku("1", vid)
      self.vorgang("1", "Entladen/Laden", 10, entladen=1.8)
      self.assertIsNone(LL.vorschlag("1", JETZT))
      self.vorgang("1", "Entladen/Laden", 5, entladen=1.2)
      self.assertIn("Kapazität nur 60 %", LL.vorschlag("1", JETZT))
      # Alter / age
      self.akku("2", vid, kaufdatum="2019-06-01")
      self.assertIn("Jahre alt", LL.vorschlag("2", JETZT))
      self.akku("3", vid, datum="2024-01-01")
      self.assertIsNone(LL.vorschlag("3", JETZT))
      # Innenwiderstand / internal resistance
      alt = LL._widerstaende
      try:
         LL._widerstaende = lambda nr: [("d", 1, 0.10, ""), ("d", 1, 0.12, ""), ("d", 1, 0.18, ""), ("d", 1, 0.17, "")]
         self.assertIn("Innenwiderstand", LL.vorschlag("3", JETZT))
         LL._widerstaende = lambda nr: [("d", 1, 0.10, ""), ("d", 1, 0.12, "")]
         self.assertIsNone(LL.vorschlag("3", JETZT))
      finally:
         LL._widerstaende = alt
      ALCCONFIG.put("pyalc7t", "ausmuster_kap", 50)
      try:
         self.assertIsNone(LL.vorschlag("1", JETZT))
      finally:
         ALCCONFIG.put("pyalc7t", "ausmuster_kap", 70)
      self.assertIn("Lebenslauf", LL.html("1", JETZT))
      self.assertEqual([x[0] for x in LL.alle_vorschlaege(JETZT)], ["1", "2"])


# --------------------------------------------------------------------------- Energie
class TestEnergie(Basis):
   def test_amw(self):
      p = amw_schreiben(os.path.join(self.tmp, "e.amw"))
      e = EN.aus_amw(p)
      self.assertAlmostEqual(e["entl_wh"], 4.8 * 0.5 * 3540 / 3600, places=3)
      self.assertAlmostEqual(e["lade_wh"], 5.0 * 1.0 * 1740 / 3600, places=3)
      self.assertEqual(e["temp_max"], 31.0)
      self.assertEqual(EN.temperaturen(p), [(600, 25.5, None, 30.1), (4200, 31.0, 40.0, 35.0)])
      self.assertAlmostEqual(EN.netz_wh(7.5, 75), 10.0)
      self.assertAlmostEqual(EN.kosten_eur(1000, 35), 0.35)

   def test_amw_lesen_fehler(self):
      p = amw_schreiben(os.path.join(self.tmp, "u.amw"))
      d = GES.amw_lesen(p)
      self.assertEqual(len(d["umschaltungen"]), 1)
      self.assertEqual(d["umschaltungen"][0]["beim"], (3600, 4.6, 1.0))     # zum richtigen Wechsel
      p2 = amw_schreiben(os.path.join(self.tmp, "nur_e.amw"), programm="Entladen", temperatur=False)
      self.assertEqual({x[3] for x in GES.amw_lesen(p2)["punkte"]}, {"E"})
      self.assertEqual(A.messdatei_lesen(p2)["programm"], "Entladen")
      self.assertEqual(A.messdatei_lesen(p)["programm"], "Entladen/Laden")
      self.assertEqual(EN.aus_amw(p2)["lade_wh"], 0.0)

   def test_vorgang_und_summen(self):
      vid = self.vorlage(); self.akku("1", vid); self.akku("2", vid)
      d = A.messdatei_lesen(amw_schreiben(os.path.join(self.tmp, "1_kanal1.amw")))
      A.messung_zuordnen(d, "1")
      with A.db() as c:
         v = c.execute("SELECT * FROM vorgaenge WHERE nummer='1'").fetchone()
      self.assertAlmostEqual(v["energie_wh"], 5.0 * 1740 / 3600, places=3)
      self.assertEqual(v["temp_max"], 31.0)
      self.assertEqual(v["geraet"], 1)
      # alter Vorgang ohne Energie → faul nachberechnen / old run without energy → computed lazily
      p = amw_schreiben(os.path.join(self.tmp, "alt.amw"))
      self.vorgang("2", "Entladen/Laden", 3, messdatei=p)
      self.vorgang("2", "Laden", 2, messdatei=os.path.join(self.tmp, "fehlt.amw"))
      self.assertEqual(EN.nachberechnen(), 1)
      self.assertEqual(EN.nachberechnen(), 0)
      zeilen, ges = EN.summen(None, None, "akku", preis=35, wg=75)
      self.assertEqual([z["schluessel"] for z in zeilen], ["1", "2"])
      self.assertEqual(ges["vorgaenge"], 3); self.assertEqual(ges["ohne"], 1)
      lade = 2 * 5.0 * 1740 / 3600
      self.assertAlmostEqual(ges["lade_wh"], lade, places=2)
      self.assertAlmostEqual(ges["kosten"], lade / 0.75 / 1000 * 0.35, places=5)
      zeilen, ges = EN.summen(*EN.zeitraum("vorjahr", JETZT), gliederung="monat")
      self.assertEqual(ges["vorgaenge"], 0)
      self.assertEqual(EN.zeitraum("monat", JETZT), ("2026-12-01", "2027-01-01"))


# --------------------------------------------------------------------------- Einsatz
class TestEinsatz(Basis):
   def test_verlauf(self):
      vid = self.vorlage()
      for n in ("1", "2", "3"):
         self.akku(n, vid)
      g1 = EIN.geraet_anlegen("Funkgerät", "Funkgerät", "Küche")
      g2 = EIN.geraet_anlegen("Lampe", "Taschenlampe", "Auto")
      self.assertTrue(EIN.zuordnen("1", g1, von=JETZT - datetime.timedelta(days=10)))
      self.assertFalse(EIN.zuordnen("1", g1))                       # schon drin
      EIN.zuordnen("1", g2, von=JETZT)
      v = EIN.verlauf("1")
      self.assertEqual(len(v), 2)
      self.assertEqual(EIN.aktuell("1")["geraet_id"], g2)
      self.assertEqual(sum(1 for r in v if not r["bis"]), 1)        # höchstens ein offenes Intervall
      self.assertIn("Steckt in:</b> Lampe", EIN.html("1"))
      self.assertTrue(EIN.entnehmen("1"))
      self.assertIsNone(EIN.aktuell("1"))
      self.assertFalse(EIN.entnehmen("1"))
      self.assertEqual(len(EIN.verlauf("1")), 2)
      gs = EIN.satz_anlegen("Satz 1", ["2", "3"], standort="Regal")
      self.assertEqual({r["nummer"] for r in EIN.inhalt(gs)}, {"2", "3"})
      self.assertEqual(EIN.satz("2"), ["3"])
      self.assertEqual(EIN.geraet(gs)["typ"], "Satz")
      self.assertEqual(len(EIN.uebersicht()), 2)
      with A.db() as c:
         self.assertGreaterEqual(c.execute("SELECT COUNT(*) FROM logbuch WHERE nummer='1'").fetchone()[0], 3)
      EIN.geraet_loeschen(gs)
      self.assertIsNone(EIN.aktuell("2"))


# --------------------------------------------------------------------------- Meßdateien
class TestMessdateien(Basis):
   def test_mehrere_geraete(self):
      amw_schreiben(os.path.join(self.tmp, "0_kanal21.amw"), kanal=1, geraet=2)
      amw_schreiben(os.path.join(self.tmp, "1_kanal3.amw"), kanal=3, start=JETZT - datetime.timedelta(days=2))
      amw_schreiben(os.path.join(self.tmp, "0_kanal34.amw"), kanal=4, start=JETZT - datetime.timedelta(days=3))
      amw_schreiben(os.path.join(self.tmp, "0_kanal2.amw.bak"), kanal=2)
      liste = A.messdateien()
      self.assertEqual([(d["schluessel"], d["geraet"], d["kanal"]) for d in liste], [(21, 2, 1), (3, 1, 3), (34, 3, 4)])
      self.assertEqual(liste[0]["geraet_name"], "ALC 8500 Expert")
      vid = self.vorlage(); self.akku("9", vid)
      A.messung_zuordnen(liste[0], "9")
      self.assertEqual(A.zugeordnet_an(liste[0]), "9")
      d = dict(liste[0]); d["geraet"] = 1
      self.assertIsNone(A.zugeordnet_an(d))                        # gleicher Kanal, anderes Gerät
      with A.db() as c:
         v = c.execute("SELECT * FROM vorgaenge WHERE nummer='9'").fetchone()
      self.assertEqual((v["kanal"], v["geraet"]), (1, 2))
      self.assertIn("Gerät 2", os.path.basename(v["messdatei"]))


# --------------------------------------------------------------------------- Oberfläche (Rauchtest)
class TestDialoge(Basis):
   @classmethod
   def setUpClass(cls):
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def test_dialoge_oeffnen(self):
      vid = self.vorlage(); self.akku("1", vid, kaufdatum="2020-01-01", preis=3.5, haendler="Händler")
      self.vorgang("1", "Test", 20, entladen=1.0)
      for d in (ERI.FaelligDialog(), ERI.IntervalleDialog(nummer="1"), ERI.IntervalleDialog(vorlage_id=vid),
                EIN.EinsatzDialog(), EN.EnergieDialog(), LL.AusmusterDialog(), A.AkkuBearbeiten(None, "1"),
                A.AkkusDialog(auswahl="1"), A.VorlagenDialog()):
         d.close()
      b = A.AkkuBearbeiten(None, "1")
      self.assertEqual(b.haendler.text(), "Händler")
      self.assertAlmostEqual(b.preis.value(), 3.5)
      b.einsatzort.setText("Kamera"); b.speichern()
      self.assertEqual(A.akku("1")["einsatzort"], "Kamera")
      self.assertEqual(A.akku("1")["kaufdatum"], "2020-01-01")
      # Menü-Anbindung / menu wiring
      class Alc(object):
         ui = None
      menu = QtWidgets.QMenu()
      alc = Alc()
      for m in (LL, EIN, EN):
         a = m.einrichten(alc, menu)
         self.assertEqual(a.menuRole(), a.MenuRole.NoRole)
      self.assertEqual(len(menu.actions()), 3)


if __name__ == "__main__":
   unittest.main()
