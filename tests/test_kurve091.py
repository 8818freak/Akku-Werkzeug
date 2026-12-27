# -*- coding: utf-8 -*-
# Mac-App 0.9.1: Nachbesserungen aus dem Handytest 0.9.0 – Kurvenachse und Umax ohne Leerlauf-/Abklemmspitzen,
# Ri-Trend als Befund, Hinweis „vorzeitig voll – Innenwiderstand hoch“, Erinnerungstitel ohne ISO-Datum,
# „1 Zelle“ in der Akkutyp-Auswahl der App, Englisch „needs attention“ statt „conspicuous“.
# Eigenes HOME (Scratch), keine echte Schnittstelle, kein Netz.
# Mac app 0.9.1: fixes from the 0.9.0 phone test – curve axis and Umax without no-load spikes, Ri trend finding,
# hint "full early – internal resistance high", reminder title without ISO date, "1 cell", "needs attention".
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *                                     # noqa: E402,F401,F403
from pyalc7t import kurvenachse as KA, gesundheit as GES, texte as TX     # noqa: E402


def amw_schreiben(pfad, punkte, programm="Laden", ilad=0.3):
   """Kleine Meßdatei im .amw-Format: Kopf mit #, dann „Zeit U I“. / small measurement file."""
   with open(pfad, "w", encoding="utf-8") as f:
      f.write("# Programm:           %s\n# Ladestrom:          %.3f A\n# Entladestrom:       0.000 A\n"
              "# Nennkapazität:      0.600 Ah\n# Zellenzahl:         1\n# Maximalspannung:    17.900 V\n"
              "# Zeit [s]  Spannung [V]  Strom [A]\n" % (programm, ilad))
      for t, u, i in punkte:
         f.write("   %6d   %7.3f   %7.3f\n" % (t, u, i))
   return pfad


def ladekurve_mit_spitze():
   """Akku 53 nachgestellt: ~1,2–1,45 V unter 0,3 A, am Anfang stromlos 1,2 V, am Ende Abklemmspitze 17,9 V bei 0 A.
   battery 53 re-created: load curve ~1.2–1.45 V, no-load start, 17.9 V disconnect spike at 0 A at the end."""
   p = [(0, 1.20, 0.0)]                                    # stromlos vor dem Einschalten / no-load before switch-on
   for k in range(1, 120):
      p.append((k * 10, 1.50 - 0.25 * (1 - k / 120.0) ** 2, 0.300))
   p.append((1200, 17.900, 0.0))                           # Abklemmspitze / disconnect spike
   p.append((1210, 17.900, 0.0))
   return p


class Achse(unittest.TestCase):
   def test_umax_ohne_leerlaufspitze(self):
      p = [[t, u, i] for t, u, i in ladekurve_mit_spitze()]
      a = KA.achse(p, 0.3)
      self.assertLess(a["umax"], 1.6)
      self.assertGreater(a["umax"], 1.4)
      self.assertLess(a["u_max"], 1.8, a)                  # Achse nicht bis 19 V / axis not up to 19 V
      self.assertGreater(a["u_min"], 1.0, a)
      self.assertEqual(a["n_leerlauf"], 3)
      self.assertEqual(a["i_min"], 0.0)

   def test_ohne_lastpunkte_alle_punkte(self):
      k = KA.kennwerte([1.30, 1.31, 1.32], [0.0, 0.0, 0.0])
      self.assertEqual((k["umax"], k["n_last"]), (1.32, 0))
      lo, hi = KA.bereich([1.30, 1.31, 1.32], [0.0, 0.0, 0.0])
      self.assertLess(lo, 1.30); self.assertGreater(hi, 1.32)
      self.assertGreaterEqual(hi - lo, KA.MINDEST_SPANNE)

   def test_einzelner_ausreisser_unter_last_wird_abgeschnitten(self):
      us = [1.3 + 0.001 * k for k in range(300)] + [9.0]
      is_ = [0.5] * 301
      lo, hi = KA.bereich(us, is_)
      self.assertLess(hi, 2.0)
      us2 = us[:-1] + [1.62]                              # knapp über dem Perzentil: bleibt sichtbar / stays visible
      lo2, hi2 = KA.bereich(us2, is_)
      self.assertGreater(hi2, 1.62)

   def test_schwelle(self):
      self.assertAlmostEqual(KA.schwelle([0.0, 2.0]), 0.01)
      self.assertAlmostEqual(KA.schwelle([0.0, 0.05]), 0.001)
      self.assertAlmostEqual(KA.schwelle([0.0], inenn=1.0), 0.005)


class RiTrend(unittest.TestCase):
   def test_steigt(self):
      tr = GES.ri_trend([0.05, 0.05, 0.06, 0.10, 0.11, 0.12])
      self.assertEqual(tr["stufe"], 2)
      self.assertEqual(tr["anzahl"], 6)
      tr = GES.ri_trend([0.10, 0.10, 0.10, 0.13, 0.14, 0.14])
      self.assertEqual(tr["stufe"], 1)

   def test_steigt_nicht(self):
      self.assertEqual(GES.ri_trend([0.10, 0.11, 0.10, 0.11, 0.10, 0.11])["stufe"], 0)
      self.assertEqual(GES.ri_trend([0.20, 0.18, 0.15, 0.12, 0.10, 0.09])["stufe"], 0)    # fällt / falls
      self.assertEqual(GES.ri_trend([0.010, 0.012, 0.020, 0.022])["stufe"], 0)            # zu klein / too small
      self.assertIsNone(GES.ri_trend([0.05, 0.10, 0.20]))                                 # zu wenige / too few

   def test_befundtext_de_en(self):
      t = TX.KText("befund.ri_steigt", alt=TX.Zahl(0.05, 2), neu=TX.Zahl(0.11, 2), prozent=120, anzahl=6)
      self.assertIn("Innenwiderstand steigt", str(t))
      self.assertIn("0,05", str(t))
      self.assertIn("Internal resistance rising", t.text("en"))
      self.assertIn("0.11", t.text("en"))


class VorzeitigVoll(unittest.TestCase):
   def zeile(self, id_, geladen, ergebnis="Akku voll"):
      return dict(id=id_, geladen=geladen, ergebnis=ergebnis)

   def test_hinweis(self):
      rows = [self.zeile(1, 0.231), self.zeile(2, 0.55), self.zeile(3, 0.2, "Abbruch"), self.zeile(4, 0.25)]
      h = GES.vorzeitig_voll_hinweise(rows, {1: 1.0, 4: 0.05}, 0.05, 0.6, True)
      self.assertEqual(set(h), {1})                        # 2: 92 %; 3: kein „voll“; 4: Ri klein
      self.assertIn("Vorzeitig voll", str(h[1]))
      self.assertIn("39 %", str(h[1]))
      self.assertIn("Full early", h[1].text("en"))

   def test_ohne_eigenen_ri_aktueller_wert_und_grenze_je_chemie(self):
      rows = [self.zeile(1, 0.2)]
      self.assertEqual(set(GES.vorzeitig_voll_hinweise(rows, {}, 0.2, 0.6, True)), {1})
      self.assertEqual(GES.vorzeitig_voll_hinweise(rows, {}, 0.2, 0.6, False), {})    # Li/Pb: erst ab 0,3 Ω
      self.assertEqual(GES.vorzeitig_voll_hinweise(rows, {}, None, 0.6, True), {})
      self.assertEqual(GES.vorzeitig_voll_hinweise(rows, {}, 1.0, 0, True), {})


class MitDatenbank(unittest.TestCase):
   """Akku 53 durch Detail/Kurve: Umax 1,45 V statt 17,9 V, Achse, Hinweis „vorzeitig voll“. / end to end."""

   @classmethod
   def setUpClass(cls):
      from pyalc7t import akkudb, plattform
      cls.ordner = os.path.join(plattform.daten_ordner(), "test091")
      os.makedirs(cls.ordner, exist_ok=True)
      pfad = amw_schreiben(os.path.join(cls.ordner, "53_kanal1.amw"), ladekurve_mit_spitze())
      with akkudb.db() as c:
         c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,bauform,hersteller) "
                   "VALUES(?,?,?,?,?,?,?,?)", ("Test091 AAA 600", AKKU_TYP_NIMH, 1, 0.6, 0.3, 0.12, "AAA", "Test"))
         vid = c.execute("SELECT id FROM vorlagen WHERE name=?", ("Test091 AAA 600",)).fetchone()[0]
         c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum, bezeichnung) VALUES(?,?,date('now'),?)",
                   ("53", vid, "Test 53"))
         c.execute("DELETE FROM vorgaenge WHERE nummer='53'")
         cls.vg = c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,umax,umin,
                               ergebnis,messdatei) VALUES('53',1,'Laden','2026-12-26 18:00','2026-12-26 18:20',
                               0.231,0,17.9,1.2,'Akku voll',?)""", (pfad,)).lastrowid

   def test_detail_umax_und_hinweis(self):
      from pyalc7t import akkuliste as AL
      d = AL.detail("53")
      v = d["vorgaenge"][0]
      self.assertLess(v["umax_v"], 1.6, v)
      self.assertIn("Vorzeitig voll", v.get("hinweis", ""))
      self.assertEqual(v["hinweis_kurz"], "vorzeitig voll – Innenwiderstand hoch")
      e = AL.detail("53", sprache="en")["vorgaenge"][0]
      self.assertIn("Full early", e.get("hinweis", ""))
      from pyalc7t import akkudb
      with akkudb.db() as c:                               # Rohdaten unverändert / raw data unchanged
         self.assertEqual(c.execute("SELECT umax FROM vorgaenge WHERE id=?", (self.vg,)).fetchone()[0], 17.9)

   def test_kurve_mit_achse(self):
      from pyalc7t import akkuliste as AL
      pkt, a = AL.kurve(self.vg, mit_achse=True)
      self.assertTrue(pkt)
      self.assertLess(a["u_max"], 1.8)
      self.assertLess(a["umax"], 1.6)
      self.assertEqual(max(p[1] for p in pkt), 17.9)      # Punkte selbst unverändert / points unchanged
      self.assertIsInstance(AL.kurve(self.vg), list)       # alter Aufruf unverändert / old call unchanged

   def test_desktop_kurvenfenster_und_vorgangszeile(self):
      from PySide6 import QtWidgets, QtCharts
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])    # noqa: F841 – offscreen
      from pyalc7t import akkudb, akkuliste as AL
      AL.detail("53")                                      # rechnet die Bewertung / runs the evaluation
      with akkudb.db() as c:
         r = c.execute("SELECT * FROM vorgaenge WHERE id=?", (self.vg,)).fetchone()
      self.assertIn("vorzeitig voll – Innenwiderstand hoch", akkudb._vorgang_ergebnis(r))
      dlg = akkudb.KurveDialog(r["messdatei"])            # nicht gezeigt / not shown
      ansichten = [w for w in dlg.findChildren(QtCharts.QChartView)]
      ay = [a for a in ansichten[0].chart().axes() if a.alignment() == akkudb.QtCore.Qt.AlignLeft][0]
      self.assertLess(ay.max(), 1.8)
      self.assertIn("Umax 1,500 V", " ".join(l.text() for l in dlg.findChildren(QtWidgets.QLabel)))
      dlg.deleteLater()

   def test_auswertung_statistik_ohne_spitze(self):
      from pyalc7t import auswertung as AW
      with __import__("pyalc7t.akkudb").akkudb.db() as c:
         pfad = c.execute("SELECT messdatei FROM vorgaenge WHERE id=?", (self.vg,)).fetchone()[0]
      st = AW.statistik(AW.lauf_lesen(pfad))
      self.assertLess(st["u_max"], 1.6)
      self.assertEqual(AW.statistik(AW.lauf_lesen(pfad), dict(u_max=5.0))["verletzungen"], [])

   def test_kennwerte_datei_zwischenspeicher(self):
      from pyalc7t import akkudb
      with akkudb.db() as c:
         pfad = c.execute("SELECT messdatei FROM vorgaenge WHERE id=?", (self.vg,)).fetchone()[0]
      k1 = KA.kennwerte_datei(pfad)
      self.assertIs(KA.kennwerte_datei(pfad), k1)
      self.assertEqual(k1["n_leerlauf"], 3)
      self.assertIsNone(KA.kennwerte_datei(os.path.join(self.ordner, "fehlt.amw")))


class Quelltext(unittest.TestCase):
   """Anzeige-Stellen in App und Webseite (Java/JS werden hier nur am Quelltext geprüft). / display sites."""

   def lesen(self, *teile):
      with open(os.path.join(WURZEL, *teile), encoding="utf-8") as f:
         return f.read()

   def test_erinnerungstitel_ohne_iso_datum(self):
      java = self.lesen("android", "src", "de", "herbers", "akkuwerkzeug", "AkkuActivity.java")
      self.assertNotIn('Json.str(x, "name") + (Json.str(x, "faellig")', java)
      self.assertIn('Ui.text(this, Json.str(x, "name"))', java)
      web = self.lesen("src", "pyalc7t", "webseiten.py")
      self.assertIn('(e.text ? "" : esc(zeit(e.faellig)))', web)

   def test_eine_zelle_in_der_typauswahl(self):
      java = self.lesen("android", "src", "de", "herbers", "akkuwerkzeug", "MainActivity.java")
      self.assertIn('T.zellen(Json.str(t, "zellen"))', java)
      self.assertNotIn('.append(T.k("app_anlegen.zellen"))', java)

   def test_kurven_nutzen_die_achse(self):
      self.assertIn("d.achse", self.lesen("src", "pyalc7t", "webseiten.py"))
      self.assertIn("KurvenAchse", self.lesen("android", "src", "de", "herbers", "akkuwerkzeug", "KurveView.java"))

   def test_needs_attention_statt_conspicuous(self):
      self.assertEqual(TX.t("gesundheit.g3", "en"), "needs attention")
      for teil in (("src", "pyalc7t", "texte", "en"), ("src", "pyalc7t", "Manual", "bedienung")):
         ordner = os.path.join(WURZEL, *teil)
         for n in os.listdir(ordner):
            if n.endswith((".toml", ".en.html")):
               self.assertNotIn("conspicuous", self.lesen(*teil, n).lower(), n)


if __name__ == "__main__":
   unittest.main()
