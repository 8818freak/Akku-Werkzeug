# -*- coding: utf-8 -*-
# Mac-App 0.8.9: Datensatz beschneiden (Original bleibt, Startzeit korrigieren, Zurücksetzen; Desktop + API) und
# berechnete Kurven (Leistung, Energie, Ri-Schätzwert) in Auswertung, Kurvenfenster und CSV.
# Eigenes HOME, offscreen, keine echte Schnittstelle, kein Netz (HTTP nur auf 127.0.0.1 mit freiem Port).
# 0.8.9: trimming a data set and computed curves. Own HOME, offscreen, no real port, no network.
import datetime, json, os, sys, tempfile, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-0889-abcdefgh"
AMW = os.path.join(HIER, "daten", "alt_kanal2.amw")


def amw_entl_laden(pfad):
   """Entladen 0,5 A (10 min), Umschalten, Laden 1 A (10 min), mit Programmende. Spannungssprung beim Umschalten
   ergibt Ri = (5,00 − 4,55) / 1,5 = 0,3 Ω. / discharge, switch, charge; Ri step 0.3 Ohm."""
   z = ["# Messdatendatei des Programms pyalc7t angelegt 01-02-2025 10:00:00", "#",
        "# Kanal:              2         Programm:     Entl./Laden",
        "# Zellenzahl:         4         Akkutyp:      NiCd/NiMH",
        "# Nennspannung:    4.80 V     Ladestrom:    1.000 A",
        "# Nennkapazität:  2.000 Ah    Entladestrom: 0.500 A", "#", "# Messwerte",
        "# Zeit [Sek] Spannung [V] Strom [A]"]
   for k in range(11):
      z.append("  %06d        %.3f      0.500" % (k * 60, 4.80 - 0.025 * k))
   z.append("# 000630 Messwert beim Umschalten: 4.550 V 1.000 A")
   z.append("# 000630 Umgeschaltet auf Laden - entladene Kapazität  0.083 Ah")
   for k in range(11):
      z.append("  %06d        %.3f      1.000" % (660 + k * 60, 5.00 + 0.02 * k))
   z += ["#", "# Programmende", "# Zuletzt geladen:      0.167 Ah", "# Zuletzt entladen:     0.083 Ah",
         "# Maximalspannung:      5.200 V ", "# Minimalspannung:      4.550 V ", "# Delta-Peak Spannung:  0.010 V "]
   with open(pfad, "w", encoding="utf-8") as f:
      f.write("\n".join(z) + "\n")


class Basis(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      from pyalc7t import plattform
      cls.ordner = os.path.join(plattform.daten_ordner(), "t089")
      os.makedirs(cls.ordner, exist_ok=True)

   def vorgang(self, name, nummer="A89"):
      """Vorgang mit frischer Meßdatei anlegen, Rückgabe (vorgang_id, pfad). / create a run with a fresh file."""
      from pyalc7t import akkudb
      p = os.path.join(self.ordner, name + ".amw")
      amw_entl_laden(p)
      with akkudb.db() as c:
         c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,bauform) VALUES(?,?,?,?,?,?,?)",
                   ("T089", AKKU_TYP_NIMH, 4, 2.0, 1.0, 0.5, "AA"))
         tid = c.execute("SELECT id FROM vorlagen WHERE name='T089'").fetchone()[0]
         c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?, ?, date('now'))", (nummer, tid))
         cur = c.execute("INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis,messdatei) "
                         "VALUES(?,2,'Entl./Laden','2025-02-01 10:00','2025-02-01 10:21',0.167,0.083,'beendet',?)",
                         (nummer, p))
         c.commit()
         return cur.lastrowid, p


class Berechnet(Basis):
   def test_leistung_energie_ri(self):
      from pyalc7t import auswertung as AW
      p = os.path.join(self.ordner, "ber.amw"); amw_entl_laden(p)
      l = AW.lauf_lesen(p)
      ber = AW.berechnet(l)
      self.assertEqual(len(ber), len(l["punkte"]))
      self.assertAlmostEqual(ber[0][0], -4.80 * 0.5, places=3)               # Entladen: Leistung negativ
      self.assertGreater(ber[-1][0], 0)                                       # Laden: positiv
      e = [b[1] for b in ber]
      self.assertEqual(e, sorted(e))                                          # Energie steigt monoton
      # Energie ≈ ∫U·|I| dt: 10 min × ~2,3 W + 10 min × ~5,1 W ≈ 1,24 Wh (plus Sprung)
      self.assertAlmostEqual(e[-1], AW.statistik(l)["e_wh"], places=6)
      self.assertGreater(e[-1], 1.0); self.assertLess(e[-1], 1.6)
      ri = AW.ri_schaetzungen(l["punkte"])
      self.assertEqual(len(ri), 1)                                            # nur der Umschaltsprung
      self.assertAlmostEqual(ri[0][1], (5.00 - 4.55) / 1.5, places=3)
      self.assertIsNone(ber[0][2])                                            # vor dem Sprung kein Wert
      self.assertAlmostEqual(ber[-1][2], 300.0, delta=1)                       # mΩ
      s = AW.statistik(l)
      self.assertAlmostEqual(s["ri_mohm"], 300.0, delta=1); self.assertEqual(s["ri_anzahl"], 1)
      self.assertAlmostEqual(s["p_max_w"], 5.2, places=2)
      for y in ("p", "e", "ri"):
         self.assertTrue(AW.reihe(l, "zeit", y))
      self.assertEqual(len(AW.reihe(l, "zeit", "ri")), 11)                    # erst ab dem Sprung
      csv = AW.csv_text(l, mit_berechnet=True).splitlines()
      self.assertEqual(csv[0].split(";")[-3:], ["leistung_w", "energie_wh", "ri_mohm"])
      self.assertEqual(csv[-1].split(";")[-1], "300,0")
      self.assertNotIn("leistung_w", AW.csv_text(l))                          # ohne Schalter wie bisher

   def test_ri_ignoriert_allmaehliches_abklingen(self):
      from pyalc7t import auswertung as AW
      # Konstantspannung: Strom fällt langsam, Spannung bleibt → keine Schätzung
      punkte = [(k * 60, 4.2, 1.0 * (0.85 ** k), 0, None) for k in range(30)]
      self.assertEqual(AW.ri_schaetzungen(punkte), [])
      # Ende der Ladung mit Spannungssprung ohne vorherige Ruhe → nicht gezählt, mit Ruhe → gezählt
      punkte = [(0, 4.0, 1.0, 0, None), (60, 4.0, 1.0, 0, None), (120, 3.9, 0.0, 0, None)]
      self.assertAlmostEqual(AW.ri_schaetzungen(punkte)[0][1], 0.1, places=6)

   def test_vorlage_merkt_berechnet(self):
      from pyalc7t import auswertung as AW
      AW.vorlage_speichern("B89", dict(x="zeit", reihe="p", berechnet=True, rechts="u"))
      v = AW.vorlagen()["B89"]
      self.assertTrue(v["berechnet"]); self.assertEqual((v["reihe"], v["rechts"]), ("p", "u"))
      AW.vorlage_loeschen("B89")


class Beschneiden(Basis):
   def test_datei_beschneiden_original_bleibt(self):
      from pyalc7t import beschneiden as BS, auswertung as AW, gesundheit as GES
      p = os.path.join(self.ordner, "b1.amw"); amw_entl_laden(p)
      vorher = open(p, encoding="utf-8").read()
      erg = BS.beschneiden(p, 120, 1020)
      self.assertEqual(open(p, encoding="utf-8").read(), vorher)              # Original unverändert
      self.assertTrue(erg["pfad"].endswith(" (beschnitten).amw"))
      self.assertEqual(erg["start"], datetime.datetime(2025, 2, 1, 10, 2, 0))  # alte Startzeit + 120 s
      neu = open(erg["pfad"], encoding="utf-8").read()
      self.assertIn("angelegt 01-02-2025 10:02:00", neu.splitlines()[0])
      self.assertIn("# Original: " + os.path.abspath(p), neu)
      self.assertIn("# 000510 Umgeschaltet auf Laden", neu)                  # Notiz mitverschoben (630 − 120)
      self.assertNotIn("Programmende", neu)                                   # Ende gekappt
      d = GES.amw_lesen(erg["pfad"])
      self.assertEqual(d["punkte"][0][0], 0)
      self.assertEqual(d["punkte"][-1][0], 1020 - 120)
      self.assertEqual(d["start"], datetime.datetime(2025, 2, 1, 10, 2, 0))
      self.assertEqual(BS.original_von(erg["pfad"]), os.path.abspath(p))
      self.assertIsNone(BS.original_von(p))
      l = AW.lauf_lesen(erg["pfad"])
      self.assertLess(l["punkte"][0][2], 0); self.assertGreater(l["punkte"][-1][2], 0)
      # Kennzahlen im Fuß neu berechnet / footer figures recomputed
      self.assertIn("# Maximalspannung:", neu)
      self.assertAlmostEqual(erg["kennzahlen"]["umax"], 5.12, places=3)
      # zweites Beschneiden derselben Quelle → neuer Name, verweist weiter aufs Original
      erg2 = BS.beschneiden(erg["pfad"], 60, None, "2025-03-04 05:06")
      self.assertTrue(erg2["pfad"].endswith(" (beschnitten 2).amw"))
      self.assertEqual(BS.original_von(erg2["pfad"]), os.path.abspath(p))
      self.assertIn("angelegt 04-03-2025 05:06:00", open(erg2["pfad"], encoding="utf-8").readline())

   def test_nur_startzeit_und_fehler(self):
      from pyalc7t import beschneiden as BS
      p = os.path.join(self.ordner, "b2.amw"); amw_entl_laden(p)
      erg = BS.beschneiden(p, 0, None, datetime.datetime(2024, 12, 24, 18, 0, 0))
      neu = open(erg["pfad"], encoding="utf-8").read()
      self.assertIn("angelegt 24-12-2024 18:00:00", neu)
      self.assertIn("# Programmende", neu)                                    # Ende nicht gekappt
      self.assertIn("Delta-Peak Spannung:  0.010", neu)
      self.assertEqual(erg["punkte"], 22)
      for args in ((p, 600, 300), (p, -5, None), (p, 5000, 6000), (p + ".fehlt", 0, None)):
         with self.assertRaises(BS.Fehler):
            BS.beschneiden(*args)
      with self.assertRaises(BS.Fehler):
         BS.beschneiden(p, 0, None, "kein Datum")

   def test_vorgang_beschneiden_und_zuruecksetzen(self):
      from pyalc7t import beschneiden as BS, akkudb
      vid, p = self.vorgang("v1")
      erg = BS.vorgang_beschneiden(vid, 60, None, None)
      with akkudb.db() as c:
         r = c.execute("SELECT messdatei, start, geladen FROM vorgaenge WHERE id=?", (vid,)).fetchone()
      self.assertEqual(r["messdatei"], erg["pfad"])
      self.assertEqual(r["start"], "2025-02-01 10:01")
      self.assertAlmostEqual(r["geladen"], 0.167)                              # Gerätewert bleibt
      # erneut beschneiden: alte beschnittene Datei wird aufgeräumt, Original bleibt
      erg2 = BS.vorgang_beschneiden(vid, 60, None, None)
      self.assertFalse(os.path.exists(erg["pfad"]))
      self.assertTrue(os.path.exists(p))
      zur = BS.vorgang_zuruecksetzen(vid)
      with akkudb.db() as c:
         r = c.execute("SELECT messdatei, start FROM vorgaenge WHERE id=?", (vid,)).fetchone()
      self.assertEqual((r["messdatei"], r["start"]), (p, "2025-02-01 10:00"))
      self.assertFalse(os.path.exists(erg2["pfad"]))
      self.assertEqual(zur["pfad"], p)
      with self.assertRaises(BS.Fehler):
         BS.vorgang_zuruecksetzen(vid)                                        # schon das Original
      with akkudb.db() as c:
         texte = [x[0] for x in c.execute("SELECT text FROM logbuch WHERE nummer='A89'")]
      self.assertTrue(any("beschnitten" in t for t in texte))


class Oberflaeche(Basis):
   def test_dialog_berechnet_und_beschneiden(self):
      from pyalc7t import auswertung_dialog as AD, akkudb
      from PySide6 import QtCore
      vid, p = self.vorgang("d1", "A90")
      d = AD.AuswertungDialog(None, "A90")
      self.assertEqual(d.liste.count(), 1)
      self.assertEqual(d.y.findData("ri"), -1)                                # ohne Schalter nicht angeboten
      d.berechnet.setChecked(True)
      self.assertGreaterEqual(d.y.findData("ri"), 0)
      d.y.setCurrentIndex(d.y.findData("p"))
      d.rechts.setCurrentIndex(d.rechts.findData("u"))
      self.assertEqual(len(d.diagramm.chart().axes()), 3)                     # x, links, rechts
      self.assertGreaterEqual(len(d.diagramm.chart().series()), 2)
      self.assertIn("Innenwiderstand", d.stat.toHtml())
      tmp = tempfile.mkdtemp(dir=os.environ["HOME"])
      self.assertIn("ri_mohm", open(d.csv_sichern(os.path.join(tmp, "x.csv"))).readline())
      self.assertTrue(d.knopf_beschneiden.isEnabled()); self.assertFalse(d.knopf_zurueck.isEnabled())
      # Beschneiden-Dialog: Werte aus den Marken / dialog takes the marks
      d.marke_setzen("A", 2.0); d.marke_setzen("B", 15.0)
      from pyalc7t import beschneiden as BS
      bd = AD.BeschneidenDialog(d, BS.vorschau(p), d._marken_sekunden(d.aktueller()))
      self.assertAlmostEqual(bd.bis.value(), 21.0, places=2)
      bd.von.setValue(2.0); bd.bis.setValue(15.0)
      von_s, bis_s, start = bd.werte()
      self.assertEqual((von_s, bis_s, start), (120, 900, None))
      self.assertEqual(bd.start.dateTime().toPython(), datetime.datetime(2025, 2, 1, 10, 2, 0))
      bd.close()
      erg = d.beschneiden(werte=(von_s, bis_s, start))
      self.assertIsNotNone(erg)
      self.assertIn("Beschnitten", d.messung.text())
      d.liste.setCurrentRow(0); d.statistik_zeigen()
      self.assertTrue(d.knopf_zurueck.isEnabled())
      self.assertIsNotNone(d.zuruecksetzen())
      with akkudb.db() as c:
         self.assertEqual(c.execute("SELECT messdatei FROM vorgaenge WHERE id=?", (vid,)).fetchone()[0], p)
      # Datei von Hand (ohne Vorgang): neue Datei wird in die Liste aufgenommen
      it = d.datei_aufnehmen(AMW); d.liste.setCurrentItem(it)
      n = d.liste.count()
      erg = d.beschneiden(werte=(60, None, None))
      self.assertEqual(d.liste.count(), n + 1)
      os.remove(erg["pfad"])
      d.close()

   def test_kurvenfenster_zusatzkurve(self):
      from pyalc7t import alcplot
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.put("pyalc7t", "gnuplot", ""); ALCCONFIG.put("pyalc7t", "plotsize", 400)
      p = os.path.join(self.ordner, "kanal_live.amw"); amw_entl_laden(p)

      class Signal(object):
         def connect(self, *a, **k):
            pass

      class Kanal(object):
         kanalnummer = 1; schluessel = 1; Aufz = False; messwerte = []; TStart = 0
         sig_refresh = Signal(); logfilename = p
      dlg = alcplot.cls_PlotDialog(Kanal())
      self.assertFalse(dlg.zusatz_ansicht.isVisibleTo(dlg))
      dlg.zusatz_wahl.setCurrentIndex(dlg.zusatz_wahl.findData("e"))
      self.assertTrue(dlg.zusatz_ansicht.isVisibleTo(dlg))
      self.assertEqual(len(dlg.zusatz_werte), 22)
      self.assertGreater(dlg.zusatz_werte[-1][1], 1.0)
      dlg.zusatz_wahl.setCurrentIndex(dlg.zusatz_wahl.findData("ri"))
      self.assertAlmostEqual(dlg.zusatz_werte[-1][1], 300.0, delta=1)
      dlg.zusatz_wahl.setCurrentIndex(0)
      self.assertFalse(dlg.zusatz_ansicht.isVisibleTo(dlg))
      dlg.close()

   def test_api(self):
      from pyalc7t import zustand as Z, httpdienst as H
      vid, p = self.vorgang("api1", "A91")
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=False, drucken=False, akkus=False))
      srv.starten()
      basis = "http://127.0.0.1:%d" % srv.port()

      def hole(pfad, daten=None):
         r = urllib.request.Request(basis + pfad, data=json.dumps(daten).encode() if daten is not None else None,
                                    method="POST" if daten is not None else "GET")
         r.add_header("Authorization", "Bearer " + TOKEN); r.add_header("Content-Type", "application/json")
         try:
            with urllib.request.urlopen(r, timeout=5) as a:
               return a.status, a.read()
         except urllib.error.HTTPError as e:
            return e.code, e.read()
      try:
         c, d = hole("/api/v1/auswertung/lauf?vorgang=%d&y=ri" % vid)
         d = json.loads(d)
         self.assertEqual((c, d["y"]), (200, "ri"))
         self.assertAlmostEqual(d["reihe"][-1][1], 300.0, delta=1)
         self.assertAlmostEqual(d["statistik"]["ri_mohm"], 300.0, delta=1)
         self.assertFalse(d["beschnitten"])
         c, roh = hole("/api/v1/auswertung/csv?vorgang=%d&berechnet=1" % vid)
         self.assertIn(b"leistung_w;energie_wh;ri_mohm", roh.splitlines()[0])
         # Token ohne Schalter „akkus“ darf nicht beschneiden / token without switch may not trim
         self.assertEqual(hole("/api/v1/auswertung/beschneiden", {"vorgang": vid, "von_s": 60})[0], 403)
         srv.cfg["akkus"] = True
         self.assertEqual(hole("/api/v1/auswertung/beschneiden", {"vorgang": vid, "von_s": 600, "bis_s": 60})[0], 400)
         self.assertEqual(hole("/api/v1/auswertung/beschneiden", {"von_s": 60})[0], 400)
         self.assertEqual(hole("/api/v1/auswertung/beschneiden")[0], 405)
         c, d = hole("/api/v1/auswertung/beschneiden", {"vorgang": vid, "von_s": 60, "start": "2025-02-01 11:00"})
         d = json.loads(d)
         self.assertEqual(c, 200, d)
         self.assertEqual((d["punkte"], d["von_s"], d["start"]), (21, 60, "2025-02-01T11:00:00"))
         self.assertTrue(json.loads(hole("/api/v1/auswertung/lauf?vorgang=%d" % vid)[1])["beschnitten"])
         c, d = hole("/api/v1/auswertung/zuruecksetzen", {"vorgang": vid})
         self.assertEqual(c, 200, d)
         self.assertEqual(json.loads(d)["datei"], os.path.basename(p))
         self.assertEqual(hole("/api/v1/auswertung/zuruecksetzen", {"vorgang": vid})[0], 400)
      finally:
         srv.stoppen()


if __name__ == "__main__":
   unittest.main()
