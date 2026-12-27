# -*- coding: utf-8 -*-
# Tests für Version 3.3: Akkuvorlagen-Katalog (Laden, Prüfen, eigene Sammlungen, Gerätezuordnung, Datenbank-
# verweise über Text-Kennung, Feldvergleich, Import/Export TOML/CSV/accu.alc/ISI-XLSX) und die neuen
# Funktionen (Mitteilungen je Art, Lager-Tage je Chemie, Selbstentladung % je Monat, Rangliste,
# Herstellerangabe gegen Messung, Etiketten-Schema).
# Tests for version 3.3: battery template catalogue and the new functions.
#
# Ausführen / run:
#   cd <Projektordner/project folder> && HOME=<scratch> QT_QPA_PLATFORM=offscreen \
#      ./venv/bin/python -m unittest tests.test_akkukatalog -v
import io
import os
import pwd
import shutil
import sqlite3
import struct
import sys
import tempfile
import unittest
import zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))


def _home_pruefen():
   home = os.path.realpath(os.environ.get("HOME", ""))
   echt = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
   if not home or home == echt or not home.startswith(("/private/tmp", "/tmp")):
      raise RuntimeError("HOME=%r ist kein Scratch-Ordner – Test verweigert." % home)


_home_pruefen()

from PySide6 import QtWidgets                    # noqa: E402
_APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from pyalc7t import akkudb as A                  # noqa: E402
from pyalc7t import akkukatalog as K             # noqa: E402
from pyalc7t import treiberdatei as T            # noqa: E402
from pyalc7t import gesundheit as GES            # noqa: E402
from pyalc7t import plattform                    # noqa: E402
from pyalc7t.alcconfig import ALCCONFIG          # noqa: E402
from pyalc7t.alccore import *                    # noqa: E402,F403


def _eigener_ordner():
   return os.path.join(plattform.daten_ordner(), "Akkuvorlagen")


MINI = '''format = "akku-werkzeug-akkuvorlagen"
formatversion = 1
sammlung = "Test"

[[vorlage]]
id = "panasonic-eneloop-bk3mcce-aa-1900"
version = %d
hersteller = "Panasonic"
bezeichnung = "eneloop AA (eigene Fassung)"
akkutyp = "nimh"
zellen = 1
u_nenn_v = 1.2
c_min_mah = %d
quelle = "eigene Messung"
sicherheit = "nutzer"

[[vorlage]]
id = "test-eigen-aaa"
hersteller = "Test"
bezeichnung = "Test AAA"
akkutyp = "nimh"
zellen = 1
u_nenn_v = 1.2
c_typ_mah = 800
quelle = "https://example.invalid/blatt.pdf"
'''


class Basis(unittest.TestCase):
   def setUp(self):
      self.tmp = tempfile.mkdtemp(prefix="kat_", dir=os.path.expanduser("~"))
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      ALCCONFIG.put("pyalc7t", "workdir", self.tmp)
      ALCCONFIG.put("pyalc7t", "sicherung_ordner", os.path.join(self.tmp, "Sicherungen"))
      A.DBPFAD = os.path.join(self.tmp, "akkus.sqlite")
      A._GEPRUEFT.clear(); A._cache.clear(); GES._cache.clear()
      shutil.rmtree(_eigener_ordner(), ignore_errors=True)
      K.alle(neu_laden=True)

   def tearDown(self):
      shutil.rmtree(_eigener_ordner(), ignore_errors=True)
      K.alle(neu_laden=True)

   def eigene(self, text, name="test.toml"):
      os.makedirs(_eigener_ordner(), exist_ok=True)
      with open(os.path.join(_eigener_ordner(), name), "w", encoding="utf-8") as fh:
         fh.write(text)
      return K.alle(neu_laden=True)


class Katalog(Basis):
   def test_mitgelieferte_sammlung_vollstaendig(self):
      k = K.alle()
      self.assertGreaterEqual(len(k["reihe"]), 76)
      self.assertEqual(k["fehler"], [])
      s = [x for x in k["sammlungen"] if not x["eigen"] and os.path.basename(x["datei"]) == "mitgeliefert.toml"][0]
      self.assertEqual(s["kopf"]["lizenz"], "CC BY 4.0")
      self.assertEqual(s["kopf"]["namensnennung"], "Mathias Akku-Werkzeug")
      # Mac-App 3.5: ISI/TUM getrennt mit eigener Namensnennung / ISI/TUM separate with own attribution
      i = [x for x in k["sammlungen"] if os.path.basename(x["datei"]) == "isi-tum.toml"][0]
      self.assertEqual(i["kopf"]["lizenz"], "CC BY 4.0")
      self.assertIn("Steffen Link, Olaf Teichert", i["kopf"]["namensnennung"])
      for kid in k["reihe"]:
         self.assertIn(k["vorlagen"][kid]["akkutyp"], K.TYP_SCHLUESSEL)

   def test_eigene_ersetzt_und_hinweis_mitgelieferte_neuer(self):
      k = self.eigene(MINI % (1, 1850))
      v = k["vorlagen"]["panasonic-eneloop-bk3mcce-aa-1900"]
      self.assertTrue(v["_eigen"])
      self.assertEqual(v["c_min_mah"], 1850)
      self.assertIn("_ersetzt", v)
      self.assertFalse(v["_mitgeliefert_neuer"])          # beide Fassung 1
      self.assertIn("test-eigen-aaa", k["vorlagen"])
      # mitgelieferte künstlich neuer machen / make the built-in one newer
      v["_ersetzt"]["version"] = 5
      k = self.eigene(MINI % (1, 1850))
      self.assertIn("eigene Fassung", k["vorlagen"]["panasonic-eneloop-bk3mcce-aa-1900"]["bezeichnung"])

   def test_pruefung_fehler_und_hinweise(self):
      f, h = K.pruefen_vorlage(dict(id="X Y", hersteller="a", bezeichnung="b", akkutyp="lion", zellen=0,
                                    u_nenn_v=0, quelle=""))
      self.assertTrue(any("id" in x for x in f))
      self.assertTrue(any("akkutyp" in x for x in f))
      self.assertTrue(any("quelle" in x for x in f))
      f, h = K.pruefen_vorlage(dict(id="a", hersteller="a", bezeichnung="b", akkutyp="liion", zellen=1, u_nenn_v=3.6,
                                    c_typ_mah=3000, u_ladeschluss_v=4.2, quelle="x"))
      self.assertEqual(f, [])
      self.assertTrue(any("lipo" in x for x in h), h)        # 4,20 V gehört zu Li-4.2
      f, h = K.pruefen_vorlage(dict(id="a", hersteller="a", bezeichnung="b", akkutyp="nimh", zellen=1, u_nenn_v=1.2,
                                    c_typ_mah=2000, c_min_mah=2100, quelle="x"))
      self.assertTrue(any("c_min_mah" in x for x in f))
      f, h = K.pruefen_vorlage(dict(id="a", hersteller="a", bezeichnung="b", akkutyp="nimh", zellen=1, u_nenn_v=1.2,
                                    c_typ_mah=0, quelle="x"))
      self.assertTrue(any("nie 0" in x for x in f))

   def test_kaputte_datei_landet_in_fehlerliste(self):
      k = self.eigene("format = \"falsch\"\n", "kaputt.toml")
      self.assertTrue(any("kaputt.toml" in x for x in k["fehler"]))
      self.assertGreaterEqual(len(k["reihe"]), 76)


class Geraet(Basis):
   def test_zuordnung_alc7000_und_8500(self):
      b7, b8 = T.beschreibung("alc7000"), T.beschreibung("alc8500-2")
      ene = K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")
      e = K.fuer_geraet(ene, b7)
      self.assertTrue(e["unterstuetzt"]); self.assertEqual(e["typname"], "NiCd/NiMH")
      self.assertEqual(K.fuer_geraet(ene, b8)["typname"], "NiMH")
      li = K.vorlage("panasonic-ncr18650b-18650-3350")
      self.assertIsNone(K.fuer_geraet(li, b7)["code"])
      e3 = K.fuer_geraet(li, b8, 3)
      self.assertEqual(e3["typname"], "Li-4.2")
      self.assertLessEqual(e3["ilad"], 1.0)
      self.assertTrue(any("gekappt" in h for h in e3["hinweise"]))
      agm = [v for v in K.alle()["vorlagen"].values() if v["akkutyp"] == "agm"][0]
      e = K.fuer_geraet(agm, b7)
      self.assertEqual(e["typname"], "Blei")                  # AGM → Blei am ALC 7000

   def test_ni_strom_halbes_c(self):
      il, ie = K.empfohlene_stroeme(K.vorlage("panasonic-eneloop-bk3mcce-aa-1900"))
      self.assertAlmostEqual(il, 0.95); self.assertAlmostEqual(ie, 0.38)


class Datenbank(Basis):
   def test_migration_text_kennung(self):
      # alte Datenbank ohne die neuen Spalten / old database without the new columns
      c = sqlite3.connect(A.DBPFAD)
      c.executescript("""CREATE TABLE vorlagen(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, akkutyp INTEGER NOT NULL,
                         zellen INTEGER NOT NULL, cnenn REAL NOT NULL, ilad REAL NOT NULL, ientl REAL NOT NULL, notiz TEXT DEFAULT '');
                         CREATE TABLE akkus(nummer TEXT PRIMARY KEY, bezeichnung TEXT DEFAULT '', vorlage_id INTEGER,
                         herkunft TEXT DEFAULT '', notiz TEXT DEFAULT '');
                         INSERT INTO vorlagen VALUES(7,'Alt',3,1,2.0,0.5,0.5,'');
                         INSERT INTO akkus(nummer,vorlage_id) VALUES('1',7);""")
      c.commit(); c.close()
      a = A.akku("1")
      self.assertEqual(a["vkennung"], "eigen-7")
      self.assertEqual(a["vorlage_kennung"], "eigen-7")
      with A.db() as c:
         nid = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl) VALUES('Neu',3,1,1,0.1,0.1)").lastrowid
         c.execute("UPDATE akkus SET vorlage_id=? WHERE nummer='1'", (nid,))
      self.assertEqual(A.akku("1")["vorlage_kennung"], "eigen-%d" % nid)
      # vorlage_id falsch (z. B. nach Import) → aus der Kennung wiederhergestellt
      with A.db() as c:
         c.execute("DROP TRIGGER akkus_kennung_aendern")
         c.execute("UPDATE akkus SET vorlage_id=999 WHERE nummer='1'")
      c = sqlite3.connect(A.DBPFAD); c.row_factory = sqlite3.Row
      A.verweise_abgleichen(c, immer=True)
      self.assertEqual(c.execute("SELECT vorlage_id FROM akkus").fetchone()[0], nid)
      c.close()

   def test_uebernehmen_und_feldvergleich(self):
      v = K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")
      vid, neu = K.uebernehmen(v)
      self.assertTrue(neu)
      self.assertEqual(K.uebernehmen(v), (vid, False))
      with A.db() as c:
         r = c.execute("SELECT * FROM vorlagen WHERE id=?", (vid,)).fetchone()
      self.assertEqual(r["kennung"], v["id"]); self.assertEqual(r["katalog_version"], 1)
      self.assertAlmostEqual(r["cnenn"], 1.9)
      self.assertEqual(K.aenderungen(), [])
      # neuere Fassung im eigenen Ordner / newer version in the own folder
      self.eigene(MINI % (2, 1850))
      ae = K.aenderungen()
      self.assertEqual(len(ae), 1)
      felder = {f[0]: (f[2], f[3]) for f in ae[0]["felder"]}
      self.assertAlmostEqual(felder["cnenn"][1], 1.85)
      K.aenderung_uebernehmen(vid, ae[0]["vorlage"])
      with A.db() as c:
         r = c.execute("SELECT * FROM vorlagen WHERE id=?", (vid,)).fetchone()
      self.assertAlmostEqual(r["cnenn"], 1.85); self.assertEqual(r["katalog_version"], 2)
      self.assertEqual(K.aenderungen(), [])
      self.eigene(MINI % (3, 1800))
      K.aenderung_ablehnen(vid, K.aenderungen()[0]["vorlage"])
      with A.db() as c:
         r = c.execute("SELECT * FROM vorlagen WHERE id=?", (vid,)).fetchone()
      self.assertAlmostEqual(r["cnenn"], 1.85); self.assertEqual(r["katalog_version"], 3)


def _java_accu_alc(eintraege):
   """Kleine Java-Serialisierung von AccuStatic[] (wie ChargeProfessional). / small Java serialization."""
   b = io.BytesIO()
   w = lambda f, *x: b.write(struct.pack(f, *x))
   def utf(s):
      d = s.encode("utf-8"); w(">H", len(d)); b.write(d)
   w(">HH", 0xACED, 5)
   w(">B", 0x75)                                   # TC_ARRAY
   w(">B", 0x72); utf("[LCommunication.AccuStatic;"); w(">q", 1); w(">B", 0x02); w(">H", 0)
   w(">B", 0x78); w(">B", 0x70)                    # ENDBLOCK, kein super
   w(">i", len(eintraege))
   felder = [("I", "alcNr"), ("I", "breakLoadUnload"), ("J", "capacity"), ("I", "cells"), ("I", "chargeCurrent"),
             ("I", "dischargeCurrent"), ("I", "flags"), ("I", "internalNr"), ("I", "loadFactor"), ("I", "type"),
             ("Z", "update"), ("L", "name")]
   erster = True
   for e in eintraege:
      if e is None:
         w(">B", 0x70); continue
      w(">B", 0x73)
      if erster:
         w(">B", 0x72); utf("Communication.AccuStatic"); w(">q", 1); w(">B", 0x02); w(">H", len(felder))
         for t, n in felder:
            w(">B", ord(t)); utf(n)
            if t == "L":
               w(">B", 0x74); utf("Ljava/lang/String;")
         w(">B", 0x78); w(">B", 0x70)
         erster = False
      else:
         w(">B", 0x71); w(">I", 0x7E0000 + 2)        # Handle der Klassenbeschreibung (0 = Array-Klasse, 1 = Array)
      for t, n in felder:
         x = e.get(n, 0)
         if t == "I": w(">i", x)
         elif t == "J": w(">q", x)
         elif t == "Z": w(">?", bool(x))
         elif t == "L": w(">B", 0x74); utf(x)
   return b.getvalue()


class Import(Basis):
   def test_toml_export_import_rundlauf(self):
      vs = [K.vorlage("panasonic-eneloop-bk3mcce-aa-1900"), K.vorlage("panasonic-ncr18650b-18650-3350")]
      p = os.path.join(self.tmp, "aus.toml")
      K.export_toml(vs, p, "Austausch")
      with open(p, encoding="utf-8") as fh:
         text = fh.read()
      self.assertIn('lizenz = "CC BY 4.0"', text)
      self.assertIn("Mathias Akku-Werkzeug", text)
      e = K.import_toml(p)
      self.assertEqual(e["fehler"], [])
      self.assertEqual(len(e["vorlagen"]), 2)
      self.assertTrue(os.path.exists(e["pfad"]))
      self.assertTrue(K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")["_eigen"])
      self.assertEqual(K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")["temp_laden_c"], [0, 40])

   def test_csv_export_import_rundlauf(self):
      vs = [K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")]
      p = os.path.join(self.tmp, "aus.csv")
      K.export_csv(vs, p)
      self.assertTrue(os.path.exists(os.path.join(self.tmp, "aus – Lizenz.txt")))
      e = K.import_csv(p)
      self.assertEqual(e["fehler"], [], e)
      v = e["vorlagen"][0]
      self.assertEqual(v["c_min_mah"], 1900); self.assertEqual(v["temp_laden_c"], [0, 40]); self.assertIs(v["lsd"], True)

   def test_csv_ohne_id_und_fehlerzeile(self):
      p = os.path.join(self.tmp, "hand.csv")
      with open(p, "w", encoding="utf-8") as fh:
         fh.write("hersteller;bezeichnung;akkutyp;zellen;u_nenn_v;c_typ_mah;i_lad_max_a;farbe\n"
                  "Varta;Varta AA;nimh;1;1,2;2100;2,1;blau\n"
                  "Kaputt;X;nimh;1;1,2;;;\n")
      e = K.import_csv(p, speichern=False)
      self.assertEqual(len(e["vorlagen"]), 2)               # zweite ohne Kapazität: nur Hinweis
      self.assertEqual(e["vorlagen"][0]["id"], "varta-varta-aa-2100")
      self.assertAlmostEqual(e["vorlagen"][0]["i_lad_max_a"], 2.1)
      self.assertTrue(any("farbe" in h for h in e["hinweise"]))

   def test_accu_alc(self):
      daten = _java_accu_alc([
         dict(alcNr=0, name="eneloop", type=1, cells=4, capacity=19000000, chargeCurrent=9500, dischargeCurrent=3800),
         dict(alcNr=1, name="---", type=0, cells=1, capacity=2000000),
         None,
         dict(alcNr=3, name="Li 18650", type=3, cells=1, capacity=33500000, chargeCurrent=16000, dischargeCurrent=6000)])
      p = os.path.join(self.tmp, "accu.alc")
      with open(p, "wb") as fh:
         fh.write(daten)
      e = K.import_accu_alc(p, speichern=False)
      self.assertEqual(e["fehler"], [])
      self.assertEqual(len(e["vorlagen"]), 2)
      a, b = e["vorlagen"]
      self.assertEqual((a["akkutyp"], a["zellen"], a["c_typ_mah"], a["i_lad_std_a"]), ("nimh", 4, 1900.0, 0.95))
      self.assertEqual(b["akkutyp"], "lipo"); self.assertAlmostEqual(b["u_nenn_v"], 3.7)

   def test_accu_alc_kein_java(self):
      p = os.path.join(self.tmp, "x.alc")
      with open(p, "wb") as fh:
         fh.write(b"kein java")
      self.assertTrue(K.import_accu_alc(p)["fehler"])

   def _isi_xlsx(self, zeilen):
      p = os.path.join(self.tmp, "isi.xlsx")
      geteilt = []
      def zelle(x, r, s):
         ref = "%s%d" % (chr(65 + s), r)
         if isinstance(x, str):
            geteilt.append(x); return '<c r="%s" t="s"><v>%d</v></c>' % (ref, len(geteilt) - 1)
         return '<c r="%s"><v>%s</v></c>' % (ref, x)
      rows = "".join('<row r="%d">%s</row>' % (i + 1, "".join(zelle(x, i + 1, j) for j, x in enumerate(z)))
                     for i, z in enumerate(zeilen))
      ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
      with zipfile.ZipFile(p, "w") as z:
         z.writestr("xl/worksheets/sheet1.xml", '<worksheet %s><sheetData>%s</sheetData></worksheet>' % (ns, rows))
         z.writestr("xl/sharedStrings.xml", '<sst %s>%s</sst>' % (ns, "".join("<si><t>%s</t></si>" % s for s in geteilt)))
      return K.import_isi_xlsx(p, speichern=False)

   def test_isi_xlsx(self):
      # alte Tabellenform ohne OCV_Volt: im Zweifel der niedrigere Typ (Li-4.1) / without OCV: the lower type
      kopf = ["Company", "Chemistry", "Cell_Format", "Product_Number", "Capacity_Ah", "NomVoltage_V",
              "Discharge_MaxConstant_A", "Discharge_MaxConstant_C", "Weight_g", "DataSheet"]
      e = self._isi_xlsx([kopf, ["Samsung", "NCA", "Cylindrical", "INR21700-50S", 5.0, 3.6, 25, 5, 69, "https://x.invalid/50s.pdf"],
                          ["Toshiba", "LTO", "prismatic", "SCiB", 20, 2.3, 100, 5, 500, ""],
                          ["A123", "LFP", "Cylindrical", "ANR26650", 2.5, 3.3, 50, 20, 76, ""],
                          ["NaCell", "Sodium-Ion", "Cylindrical", "NA18650", 1.5, 3.1, 3, 2, 40, ""]])
      self.assertEqual(e["fehler"], [], e)
      self.assertEqual(len(e["vorlagen"]), 3)
      s = e["vorlagen"][0]
      self.assertEqual((s["akkutyp"], s["c_typ_mah"], s["i_entl_max_a"], s["bauform"]), ("liion", 5000.0, 25.0, "21700"))
      self.assertIn("vorsichtshalber Li-4.1", s["hinweis"])
      self.assertIn("CC BY 4.0", s["hinweis"])
      self.assertEqual((s["sicherheit"], s["lizenz"]), ("datenbank", "CC BY 4.0"))
      self.assertIn("Steffen Link, Olaf Teichert (Fraunhofer ISI) / TUM", s["namensnennung"])
      self.assertEqual((e["vorlagen"][1]["akkutyp"], e["vorlagen"][1]["bauform"]), ("lto", "Prismatisch"))
      self.assertEqual((e["vorlagen"][2]["akkutyp"], e["vorlagen"][2]["bauform"]), ("lifepo4", "26650"))
      self.assertTrue(any("1 Zeilen übergangen" in h for h in e["hinweise"]))

   def test_isi_xlsx_ladeschluss(self):
      """Fälle aus ISI/TUM v01: „Ni-Rich“ (224 Zellen) und OCV_Volt = Ladeschluß – 4,10-V-Zellen dürfen nicht
      „lipo“ werden (Überladung). / cases from ISI/TUM v01: Ni-Rich and OCV_Volt = end of charge."""
      kopf = ["Index", "Company", "Chemistry", "Chemistry_Detail", "Cell_Format", "Product_Number", "Capacity_Ah",
              "OCV_Volt", "NomVoltage_Volt", "CutOff_Voltage_Volt", "Diameter_mm", "Thickness_Height_mm"]
      faelle = [  # (Zeile, erwarteter Typ, Ladeschluß, Bauform)
         (["ISI-001", "Kokam", "Ni-Rich", "NMC", "Pouch", "SLPB080085270", 26, 4.2, 3.67, 2.7, "x", "x"], "lipo", 4.2, "Pouch"),
         (["A", "LG", "Ni-Rich", "NMC", "Cylindrical", "INR18650 MJ1", 3.5, 4.2, 3.635, 2.5, 18.4, 65.2], "lipo", 4.2, "18650"),
         (["B", "X", "Ni-Rich", "NCA", "Cylindrical", "Zelle B", 4.0, 4.1, 3.6, 2.5, 21.1, 70.2], "liion", 4.1, "21700"),
         (["C", "X", "Ni-Rich", "NMC", "Cylindrical", "Zelle C", 3.0, 4.15, 3.6, 2.5, 18.3, 65.0], "liion", 4.1, "18650"),
         (["D", "X", "Ni-Rich", "NMC", "Pouch", "Zelle D", 5.0, 4.25, 3.7, 3.0, "x", "x"], "lipo", 4.2, "Pouch"),
         (["E", "X", "Ni-Rich", "NMC", "Pouch", "Zelle E", 5.0, 4.35, 3.8, 3.0, "x", "x"], "li435", 4.35, "Pouch"),
         (["F", "X", "Ni-Rich", "NMC", "Pouch", "Zelle F", 5.0, 4.47, 3.87, 3.0, "x", "x"], "li435", 4.35, "Pouch"),
         (["G", "X", "LCO", "LCO", "Prismatic", "Zelle G", 2.0, 4.2, 3.7, 3.0, "x", "x"], "lipo", 4.2, "Prismatisch"),
         (["H", "X", "not defined", "not defined", "Cylindrical", "Zelle H", 2.6, 4.2, 3.6, 2.75, 18.0, 65.0], "lipo", 4.2, "18650"),
         (["I", "X", "LFP", "LFP", "Prismatic", "Zelle I", 100, 3.7, 3.2, 2.5, "x", "x"], "lifepo4", 3.65, "Prismatisch"),
         (["ISI-077a", "LECLANCHÉ", "LTO", "LTO", "Pouch", "LT 34 Ah", 34, 2.8, 2.2, 1.5, "x", "x"], "lto", 2.8, "Pouch"),
         (["ISI-174", "Yinglong", "LTO", "LTO", "Cylindrical", "LTO 9Ah", 9, 2.7, 2.3, 1.5, 33.2, 140], "lto", 2.7, "33140"),
         (["J", "X", "Ni-Rich", "NMC", "Cylindrical", "Zelle J", 1.0, 4.2, 3.6, 2.5, 25.0, 50.0], "lipo", 4.2, "Rund 25 × 50 mm"),
      ]
      e = self._isi_xlsx([kopf] + [f[0] for f in faelle])
      self.assertEqual(e["fehler"], [], e)
      self.assertEqual(len(e["vorlagen"]), len(faelle))
      for v, (zeile, typ, uls, bf) in zip(e["vorlagen"], faelle):
         self.assertEqual((v["akkutyp"], v["u_ladeschluss_v"], v["bauform"]), (typ, uls, bf), zeile[0])
         self.assertEqual(v["sicherheit"], "datenbank")
      self.assertIn("NMC", e["vorlagen"][1]["chemie"])
      self.assertIn("damit nicht überladen", e["vorlagen"][3]["hinweis"])
      self.assertIn("nach Ladeschluß als Li-Ion", e["vorlagen"][8]["hinweis"])
      # keine Vorlage darf über ihrem Tabellen-Ladeschluß liegen / never above the table's end of charge
      for v, (zeile, *_r) in zip(e["vorlagen"], faelle):
         if v["akkutyp"] != "lifepo4":
            self.assertLessEqual(v["u_ladeschluss_v"], zeile[7] + 1e-9, zeile[0])

   def test_isi_akkutyp_direkt(self):
      self.assertEqual(K.isi_akkutyp("Ni-Rich", "NMC", 4.1)[0], "liion")
      self.assertEqual(K.isi_akkutyp("Ni-Rich", "", None)[0], "liion")
      self.assertEqual(K.isi_akkutyp("LTO", "", 2.8)[:2], ("lto", 2.8))
      self.assertIsNone(K.isi_akkutyp("Sodium-Ion", "", 3.9)[0])
      self.assertIsNone(K.isi_akkutyp("Ni-Rich", "NMC", 4.8)[0])


class Funktionen(Basis):
   def test_mitteilungen_je_art_und_ton(self):
      from pyalc7t import hinweise as H
      H.setzen(True, {"fertig": False, "fehler": True, "erinnerung": True}, True, "Ping")
      self.assertFalse(H.art_an("fertig")); self.assertTrue(H.art_an("fehler")); self.assertEqual(H.ton(), "Ping")
      H.setzen(mit_ton=False); self.assertEqual(H.ton(), "")
      H.setzen(an=False); self.assertFalse(H.art_an("fehler"))
      H.setzen(True, {"fertig": True, "fehler": True, "erinnerung": True}, True, "Glass")

   def test_lager_tage_je_chemie(self):
      from pyalc7t import hinweise as H, erinnerung as ERI
      import datetime
      vid = A.db().execute("SELECT 1").fetchone() and None
      with A.db() as c:
         vid = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,chemie) VALUES('NiZn AA',8,1,1.5,0.5,0.3,'NiZn')").lastrowid
         c.execute("INSERT INTO akkus(nummer,vorlage_id) VALUES('5',?)", (vid,))
         c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis)
                      VALUES('5',1,'Laden','2026-12-01 10:00','2026-12-01 12:00',1.4,0,'Akku voll')""")
      self.assertEqual(ERI.familie(A.akku("5")), "nizn")
      H.lager_tage_setzen({"nizn": 40})
      s = ERI.status("5", jetzt=datetime.datetime(2026, 12, 20))
      self.assertEqual(s["tage"], 40)
      self.assertIn("eingestellt", s["grund"])
      H.lager_tage_setzen({})
      self.assertEqual(ERI.status("5", jetzt=datetime.datetime(2026, 12, 20))["tage"], 91)

   def test_selbstentladung_pro_monat(self):
      from pyalc7t import lsd
      self.assertAlmostEqual(lsd.pro_monat(90, 30.44), 10.0)
      k, t = lsd.bewerten_se("liion", 2.0, 60)
      self.assertEqual(k, "normal")
      self.assertEqual(lsd.bewerten_se("lsd", 9.0, 90)[0], "hoch")
      self.assertTrue(lsd.geeignet(None, "selbstentladung")[0] is False)

   def test_rangliste_und_sollist(self):
      from pyalc7t import vergleich, sollist
      vid, _ = K.uebernehmen(K.vorlage("panasonic-eneloop-bk3mcce-aa-1900"))
      with A.db() as c:
         for nr, kap in (("1", 1.95), ("2", 1.60), ("3", 1.80), ("4", None)):
            c.execute("INSERT INTO akkus(nummer,vorlage_id) VALUES(?,?)", (nr, vid))
            if kap:
               c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis)
                            VALUES(?,1,'Test','2026-12-01 10:00','2026-12-01 14:00',2.0,?,'Akku voll')""", (nr, kap))
      r = vergleich.rangliste(vid)
      self.assertEqual([x["nummer"] for x in r], ["1", "3", "2", "4"])
      self.assertTrue(r[2]["schwaechster"]); self.assertIsNone(r[3]["rang"])
      e = sollist.vergleich("2")
      kap = [z for z in e["zeilen"] if z["titel"] == "Kapazität"][0]
      self.assertAlmostEqual(kap["abw"], 100.0 * (1600 - 1900) / 1900)
      self.assertTrue(e["hinweise"])                           # neue Zelle < 85 % → Fälschungshinweis
      self.assertIn("Herstellerangabe", sollist.html("1"))
      with A.db() as c:
         c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl) VALUES('ohne',3,1,1,0.1,0.1)")
         c.execute("INSERT INTO akkus(nummer,vorlage_id) VALUES('9',(SELECT id FROM vorlagen WHERE name='ohne'))")
      self.assertIsNone(sollist.vergleich("9"))

   def test_etikett_schemata(self):
      from pyalc7t import etiketten as E
      self.assertEqual(E.kennung("12", "alc"), "alc://akku/12")
      self.assertEqual(E.kennung("12", "app"), "de.mathias.alc7000://akku/12")
      self.assertEqual(E.kennung_parsen("de.mathias.alc7000://akku/A%2017"), "A 17")
      self.assertEqual(E.kennung_parsen("alc://akku/5"), "5")
      self.assertTrue(E.ist_kennung_url("DE.MATHIAS.ALC7000://akku/1"))
      with A.db() as c:
         c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,hersteller,typbez) VALUES('T',3,1,2,0.5,0.5,'Panasonic','BK-3MCCE')")
         c.execute("INSERT INTO akkus(nummer,vorlage_id,kaufdatum) VALUES('7',1,'2024-03-05')")
      t = E.daten_text("7")
      self.assertIn("Panasonic BK-3MCCE", t); self.assertIn("Kauf 03.2024", t)
      p = os.path.join(self.tmp, "e.pdf")
      E.erzeugen(["7"], p, mit_daten=True)
      self.assertGreater(os.path.getsize(p), 500)


if __name__ == "__main__":
   unittest.main()
