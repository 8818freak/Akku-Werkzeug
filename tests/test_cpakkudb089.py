# -*- coding: utf-8 -*-
# Mac-App 0.8.9: Tests für den Import der ChargeProfessional-Akkudatenbank (cp_akkudb, cp_akkudb_dialog).
# Mac app 0.8.9: tests for the import of the ChargeProfessional battery database.
#
# Ausführen / run:
#   cd <Projektordner/project folder> && HOME=<scratch> QT_QPA_PLATFORM=offscreen \
#      venv/bin/python3 -m unittest tests/test_cpakkudb089.py
#
# tests/daten/cp_accu.alc wurde mit der ECHTEN Klasse Communication.AccuStatic aus ChargeProfessional 3.0.1 per
# ObjectOutputStream geschrieben (Erzeuger: tests/daten/cp_accu_Gen.java.txt). Für Grenzfälle erzeugt
# _schreiben() hier denselben Strom in Python.
# tests/daten/cp_accu.alc was written by the REAL class from ChargeProfessional 3.0.1 via ObjectOutputStream;
# _schreiben() produces the same stream in Python for edge cases.
import os
import struct
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import cp_akkudb as CP          # noqa: E402

DATEI = os.path.join(HIER, "daten", "cp_accu.alc")

# Feldreihenfolge im Strom wie von Java geschrieben (primitive nach Namen, dann Objektfelder)
# field order in the stream as written by Java (primitives by name, then object fields)
_FELDER = [("I", "alcNr"), ("I", "breakLoadUnload"), ("I", "capacity"), ("I", "cells"), ("I", "chargeCurrent"),
           ("I", "dischargeCurrent"), ("I", "flags"), ("I", "internalNr"), ("I", "loadFactor"), ("I", "type"),
           ("Z", "update"), ("L", "name")]


def _utf(s):
   b = s.encode("utf-8")
   return struct.pack(">H", len(b)) + b


def _schreiben(eintraege, suid=1, klasse="Communication.AccuStatic", flags=0x02, felder=_FELDER, anzahl=None):
   """Kleiner Java-Serialisierungsschreiber (nur für Tests) / small Java serialisation writer (tests only).
   eintraege: Liste von dict (Feldname → Wert) oder None."""
   handles = []
   out = bytearray(b"\xac\xed\x00\x05")
   out += b"\x75\x72" + _utf("[LCommunication.AccuStatic;") + struct.pack(">q", -0x306eab3d01fcf0c2) + b"\x02\x00\x00"
   out += b"\x78\x70"
   handles.append("arraydesc")
   handles.append("array")
   out += struct.pack(">i", len(eintraege) if anzahl is None else anzahl)
   desc = None
   strings = {}
   for e in eintraege:
      if e is None:
         out += b"\x70"
         continue
      out += b"\x73"
      if desc is None:
         out += b"\x72" + _utf(klasse) + struct.pack(">q", suid) + bytes([flags]) + struct.pack(">H", len(felder))
         desc = len(handles); handles.append("desc")
         for t, n in felder:
            out += t.encode() + _utf(n)
            if t == "L":
               if "Ljava/lang/String;" in strings:
                  out += b"\x71" + struct.pack(">i", 0x7E0000 + strings["Ljava/lang/String;"])
               else:
                  out += b"\x74" + _utf("Ljava/lang/String;")
                  strings["Ljava/lang/String;"] = len(handles); handles.append("s")
         out += b"\x78\x70"
      else:
         out += b"\x71" + struct.pack(">i", 0x7E0000 + desc)
      handles.append("obj")
      for t, n in felder:
         v = e.get(n, 0)
         if t == "I":
            out += struct.pack(">i", v)
         elif t == "Z":
            out += b"\x01" if v else b"\x00"
         else:
            if v is None:
               out += b"\x70"
            elif v in strings:
               out += b"\x71" + struct.pack(">i", 0x7E0000 + strings[v])
            else:
               out += b"\x74" + _utf(v)
               strings[v] = len(handles); handles.append("s")
   return bytes(out)


def _platz(i, name, typ, zellen, entl, lad, kap, pause=0, flags=0, faktor=250):
   """Werte in CP-Einheiten (0,1 mA, 0,0001 mAh) / values in CP units."""
   return dict(alcNr=i, internalNr=i, name=name, type=typ, cells=zellen, dischargeCurrent=entl, chargeCurrent=lad,
               capacity=kap, breakLoadUnload=pause, flags=flags, loadFactor=faktor, update=False)


def _leer(i):
   return _platz(i, "", 255, 0, 0, 0, 0)


class Leser(unittest.TestCase):
   def test_echte_datei(self):
      db = CP.lesen(DATEI)
      self.assertEqual(len(db.eintraege), 40)
      self.assertEqual(db.hinweise, [])
      belegt = {e.platz: e for e in db.belegte()}
      self.assertEqual(sorted(belegt), [1, 2, 3, 6, 8, 11, 12, 13, 14, 40])
      e = belegt[1]
      self.assertEqual((e.name, e.typname, e.akkutyp, e.zellen, e.kap_mah, e.lad_ma, e.entl_ma, e.pause_min),
                       ("Eneloop", "NiMH", 3, 4, 1900.0, 2000.0, 1000.0, 5))
      self.assertFalse(e.ladefaktor_aktiv)
      e = belegt[2]
      self.assertTrue(e.aktivator)
      self.assertEqual((e.typname, e.ladefaktor_text), ("Pb", "140 %"))
      self.assertEqual(belegt[6].name, "Akku ßüö")
      self.assertEqual(belegt[40].kap_mah, 200000.0)
      self.assertTrue(db.eintraege[3].leer)      # Platz 4: Typ 255

   def test_python_schreiber_gleich_java(self):
      """Unser Testschreiber erzeugt dasselbe Format wie Java (gleiche Werte) / same as Java."""
      d = _schreiben([_platz(0, "X", 1, 2, 100, 200, 10000000)] + [_leer(i) for i in range(1, 40)])
      db = CP.lesen_bytes(d)
      self.assertEqual(len(db.belegte()), 1)
      self.assertEqual(db.belegte()[0].kap_mah, 1000.0)

   def test_feldreihenfolge_egal(self):
      felder = list(reversed(_FELDER))
      d = _schreiben([_platz(0, "Rueck", 0, 3, 500, 1000, 7000000)], felder=felder)
      e = CP.lesen_bytes(d).eintraege[0]
      self.assertEqual((e.name, e.zellen, e.lad_ma, e.entl_ma, e.kap_mah), ("Rueck", 3, 100.0, 50.0, 700.0))

   def test_null_elemente_und_null_name(self):
      d = _schreiben([None, _platz(1, None, 1, 1, 100, 100, 10000000)])
      db = CP.lesen_bytes(d)
      self.assertTrue(db.eintraege[0].leer)
      self.assertEqual(db.eintraege[1].name, "")
      self.assertFalse(db.eintraege[1].leer)
      self.assertTrue(any("40" in h for h in db.hinweise))

   def test_defekte_dateien(self):
      gut = _schreiben([_platz(0, "A", 1, 1, 100, 100, 10000000)])
      faelle = {
         "leer": b"",
         "magie": b"PK\x03\x04" + gut[4:],
         "abgeschnitten": gut[:-5],
         "fremde_klasse": _schreiben([_platz(0, "A", 1, 1, 1, 1, 1)], klasse="java.util.HashMap"),
         "writeobject": _schreiben([_platz(0, "A", 1, 1, 1, 1, 1)], flags=0x03),
         "anzahl": _schreiben([], anzahl=100000),
         "pflichtfeld": _schreiben([_platz(0, "A", 1, 1, 1, 1, 1)], felder=[f for f in _FELDER if f[1] != "capacity"]),
         "kein_array": b"\xac\xed\x00\x05\x74" + _utf("hallo"),
         "verweis": gut[:4] + b"\x71\x00\x7e\x00\x09",
      }
      for name, d in faelle.items():
         with self.subTest(name):
            with self.assertRaises(CP.CPFehler):
               CP.lesen_bytes(d)

   def test_groesse_und_unbekannte_elemente(self):
      with self.assertRaises(CP.CPFehler):
         CP.lesen_bytes(b"\xac\xed\x00\x05" + b"\x00" * (CP.MAX_GROESSE + 1))
      # TC_BLOCKDATA statt Klassenbeschreibung / block data instead of a class description
      with self.assertRaises(CP.CPFehler):
         CP.lesen_bytes(b"\xac\xed\x00\x05\x75\x77\x01\x00")

   def test_suid_hinweis_und_rest(self):
      d = _schreiben([_platz(0, "A", 1, 1, 100, 100, 10000000)], suid=7) + b"\x00\x00"
      db = CP.lesen_bytes(d)
      self.assertTrue(any("serialVersionUID 7" in h for h in db.hinweise))
      self.assertTrue(any("2 Byte" in h for h in db.hinweise))

   def test_datei_fehlt(self):
      with self.assertRaises(CP.CPFehler):
         CP.lesen(os.path.join(os.environ["HOME"], "gibt-es-nicht.alc"))


class Zuordnung(unittest.TestCase):
   def _e(self, **kw):
      d = dict(platz=1, name="T", cp_typ=1, zellen=4, kap_mah=2000.0, lad_ma=500.0, entl_ma=400.0, leer=False)
      d.update(kw)
      return CP.CPEintrag(**d)

   def test_typen(self):
      erwartet = {0: 2, 1: 3, 2: 4, 3: 5, 4: 1, 5: 6, 6: 7, 7: 8, 8: 9}
      for cp, app in erwartet.items():
         w, _ = CP.akkutyp_werte(self._e(cp_typ=cp))
         self.assertEqual(w["akkutyp"], app)
      w, h = CP.akkutyp_werte(self._e(cp_typ=42))
      self.assertIsNone(w)

   def test_nie_groesser(self):
      w, h = CP.akkutyp_werte(self._e(kap_mah=800.9999, lad_ma=9999.9, entl_ma=123.9))
      self.assertEqual(w["cnenn"], 0.8)          # abgerundet / rounded down
      self.assertEqual(w["ientl"], 0.123)
      self.assertEqual(w["ilad"], 1.6)           # 2 C von 0,8 Ah
      self.assertLessEqual(w["ilad"] * 1000, 9999.9)
      w, h = CP.akkutyp_werte(self._e(kap_mah=20000.0, lad_ma=6000.0))
      self.assertEqual(w["ilad"], 5.0)           # CP-Grenze 5 A
      w, h = CP.akkutyp_werte(self._e(lad_ma=0.0))
      self.assertEqual(w["ilad"], 0.2)           # 0,1 C, mit Hinweis
      self.assertTrue(any("0,1 C" in x for x in h))

   def test_grenzen(self):
      self.assertIsNone(CP.akkutyp_werte(self._e(kap_mah=5.0))[0])
      self.assertIsNone(CP.akkutyp_werte(self._e(zellen=41))[0])
      w, h = CP.akkutyp_werte(self._e(zellen=0))
      self.assertEqual(w["zellen"], 1)
      w, _ = CP.akkutyp_werte(self._e(name="", platz=7))
      self.assertEqual(w["name"], "CP-Platz 7")
      w, _ = CP.akkutyp_werte(self._e(name="Gast:abcd"))
      self.assertEqual(w["name"], "CP Gast:abcd")
      w, _ = CP.akkutyp_werte(self._e(cp_typ=4, flags=1, ladefaktor=130, pause_min=9))
      self.assertIn("Aktivator", w["notiz"]); self.assertIn("130 %", w["notiz"]); self.assertIn("9 min", w["notiz"])
      self.assertEqual(w["profil"], "schonend")


class Datenbank(unittest.TestCase):
   """Vorschau, Doppelprüfung und Übernahme in eine Test-Datenbank im Scratch-HOME."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import akkudb
      cls.A = akkudb
      assert akkudb.DBPFAD.startswith(os.environ["HOME"])
      cls._alt = akkudb.DBPFAD

   def setUp(self):
      self.A.DBPFAD = os.path.join(os.environ["HOME"], "cpakkudb_test_%s.sqlite" % self._testMethodName)
      if os.path.exists(self.A.DBPFAD):
         os.remove(self.A.DBPFAD)

   @classmethod
   def tearDownClass(cls):
      cls.A.DBPFAD = cls._alt

   def _typ(self, name, akkutyp, zellen, cnenn):
      with self.A.db() as c:
         c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl) VALUES(?,?,?,?,?,?)",
                   (name, akkutyp, zellen, cnenn, 0.1, 0.1))

   def test_vorschau_doppelpruefung(self):
      self._typ("Eneloop", 3, 4, 1.9)           # gleich → vorhanden
      self._typ("LiIo 18650", 5, 2, 2.5)        # gleicher Name, andere Kapazität → umbenannt
      with self.A.db() as c:
         c.execute("INSERT INTO akkus(nummer,bezeichnung) VALUES('7','NiCd-Pack')")
      zeilen = CP.vorschau(CP.lesen(DATEI))
      z = {r["eintrag"].platz: r for r in zeilen}
      self.assertEqual(z[1]["status"], CP.ST_VORHANDEN)
      self.assertEqual(z[1]["aktion"], CP.AKTION_NICHTS)
      self.assertEqual(z[11]["status"], CP.ST_VORHANDEN)      # zweites Eneloop
      self.assertEqual(z[3]["status"], CP.ST_UMBENANNT)
      self.assertEqual(z[3]["werte"]["name"], "LiIo 18650 (CP)")
      self.assertEqual(z[8]["akku_vorhanden"], "7")
      self.assertEqual(z[13]["status"], CP.ST_UNGUELTIG)      # Typcode 9
      self.assertFalse(z[13]["waehlbar"])
      self.assertEqual(z[4]["status"], CP.ST_LEER)
      self.assertEqual(z[2]["status"], CP.ST_NEU)
      self.assertEqual(z[12]["werte"]["ilad"], 0.25)          # Strom fehlt → 0,1 C von 2,5 Ah
      self.assertEqual(z[14]["werte"]["cnenn"], 0.8)          # 800,9999 mAh abgerundet
      self.assertEqual(z[14]["werte"]["ientl"], 0.123)

   def test_doppelt_in_datei_ohne_bestand(self):
      zeilen = CP.vorschau(CP.lesen(DATEI))
      z = {r["eintrag"].platz: r for r in zeilen}
      self.assertEqual(z[1]["status"], CP.ST_NEU)
      self.assertEqual(z[11]["status"], CP.ST_DOPPELT)

   def test_uebernahme(self):
      zeilen = CP.vorschau(CP.lesen(DATEI))
      z = {r["eintrag"].platz: r for r in zeilen}
      z[1]["aktion"] = CP.AKTION_TYP_AKKU
      z[11]["aktion"] = CP.AKTION_TYP_AKKU     # doppelt: kein zweiter Typ, aber ein zweiter Akku
      z[40]["aktion"] = CP.AKTION_NICHTS
      b = CP.uebernehmen(zeilen, sichern=True)
      self.assertEqual(b["fehler"], [])
      self.assertTrue(b["sicherung"] and os.path.exists(b["sicherung"]))
      self.assertTrue(b["sicherung"].startswith(os.environ["HOME"]))
      self.assertIn("Eneloop", b["typen"])
      self.assertNotIn("Letzter", b["typen"])
      self.assertEqual(len(b["akkus"]), 2)
      with self.A.db() as c:
         self.assertEqual(c.execute("SELECT COUNT(*) FROM vorlagen WHERE name='Eneloop'").fetchone()[0], 1)
         v = c.execute("SELECT * FROM vorlagen WHERE name='Bleigel'").fetchone()
         self.assertEqual((v["akkutyp"], v["zellen"], v["cnenn"], v["ilad"], v["ientl"]), (1, 6, 7.2, 0.7, 0.5))
         self.assertIn("Aktivator", v["notiz"])
         a = c.execute("SELECT * FROM akkus WHERE nummer=?", (b["akkus"][0],)).fetchone()
         self.assertEqual(a["bezeichnung"], "Eneloop")
         self.assertIn("ChargeProfessional", a["herkunft"])
      # zweiter Lauf: alles schon vorhanden / second run: everything exists
      zeilen2 = CP.vorschau(CP.lesen(DATEI))
      neu = [r for r in zeilen2 if r["status"] in (CP.ST_NEU, CP.ST_UMBENANNT)]
      self.assertEqual([r["eintrag"].platz for r in neu], [40])
      b2 = CP.uebernehmen([r for r in zeilen2 if r["status"] == CP.ST_VORHANDEN], sichern=False)
      self.assertEqual(b2["typen"], [])

   def test_dialog_offscreen(self):
      from pyalc7t import cp_akkudb_dialog as D
      d = D.CPAkkuDBDialog(None, DATEI, stumm=True)
      self.assertEqual(d.tabelle.rowCount(), 10)
      d.leere.setChecked(True)
      self.assertEqual(d.tabelle.rowCount(), 40)
      d.leere.setChecked(False)
      self.assertTrue(d.knopf_ueb.isEnabled())
      d._alle(False)
      self.assertIsNone(d.uebernehmen(sichern=False))
      self.assertIn("nichts", d.meldung)
      # Haken bei Platz 2 (Zeile 1) setzen → Aktion „als Akkutyp“ / tick row → action "as type"
      it = d.tabelle.item(1, 0)
      it.setCheckState(D.QtCore.Qt.Checked)
      z2 = next(z for z in d.zeilen if z["eintrag"].platz == 2)
      self.assertEqual(z2["aktion"], CP.AKTION_TYP)
      kombi = d.tabelle.cellWidget(1, D._SP_AKTION)
      kombi.setCurrentIndex(kombi.findData(CP.AKTION_TYP_AKKU))
      self.assertEqual(z2["aktion"], CP.AKTION_TYP_AKKU)
      b = d.uebernehmen(sichern=False)
      self.assertEqual(b["typen"], ["Bleigel"])
      self.assertEqual(len(b["akkus"]), 1)
      z2 = next(z for z in d.zeilen if z["eintrag"].platz == 2)
      self.assertEqual(z2["status"], CP.ST_VORHANDEN)
      # defekte Datei / broken file
      kaputt = os.path.join(os.environ["HOME"], "kaputt.alc")
      with open(kaputt, "wb") as f:
         f.write(b"kein java")
      self.assertFalse(d.laden(kaputt))
      self.assertEqual(d.tabelle.rowCount(), 0)
      self.assertFalse(d.knopf_ueb.isEnabled())
      d.deleteLater()

   def test_menue(self):
      from PySide6 import QtWidgets
      from pyalc7t import cp_akkudb_dialog as D

      class Alc:
         ui = None
      m = QtWidgets.QMenu()
      alc = Alc()
      a = D.einrichten(alc, m)
      self.assertEqual(a.text(), D.TEXTE["menue"])
      self.assertIs(alc.cp_akkudb_aktion, a)


if __name__ == "__main__":
   unittest.main()
