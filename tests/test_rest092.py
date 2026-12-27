# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Restpunkte vor der Veröffentlichung – Statuszeile, Importdialog, Prüfassistent und Kachelwerte auf
# Englisch (Dezimalpunkt), eindeutige Stromeinheit im Prüfassistenten, kleine Live-Kurve mit Achse ohne
# Leerlaufspitzen (?achse=1, alte Form unverändert), Ri-Schwellen als Schätzwert gekennzeichnet.
# Offscreen, eigenes HOME, nur 127.0.0.1 mit freiem Port; keine echte Schnittstelle, kein Drucken, kein Netz.
# Mac app 0.9.2: remaining items before publishing – status bar, import dialog, check assistant and tile values in
# English (decimal point), unambiguous current unit in the check assistant, small live curve with an axis without
# no-load spikes (?achse=1, old form unchanged), Ri thresholds marked as estimates.
# Offscreen, own HOME, loopback with a free port only; no real port, no printing, no network.
import json, os, sys, types, unittest, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import texte as T


class _Sprache(object):
   """Sprache für einen Block setzen und danach zurück. / set the language for a block and restore it."""
   def __init__(self, sp):
      self.sp = sp

   def __enter__(self):
      T.sprache_setzen(self.sp)

   def __exit__(self, *a):
      T.sprache_setzen(None)


class Statuszeile(unittest.TestCase):
   def test_statusmeldungen_englisch(self):
      for de, en in (("Lese Messwerte für Kanal 3", "Reading measurements for channel 3"),
                     ("Lese Konfiguration für Kanal 1", "Reading configuration for channel 1"),
                     ("Starte Kanal 2 …", "Starting channel 2 …"), ("Beende Kanal 4 …", "Stopping channel 4 …"),
                     ("Verbinde …", "Connecting …"), ("Verbindung hergestellt", "Connected"),
                     ("Prüfassistent: lese Kanal 1 …", "Check assistant: reading channel 1 …")):
         self.assertEqual(T.uebersetzen(de, "en"), en)
         self.assertEqual(T.uebersetzen(de, "de"), de)

   def test_geraet_uebersetzt_vor_dem_namen(self):
      from pyalc7t import geraet
      gezeigt = []
      ns = types.SimpleNamespace(einzeln=False, name="ALC 7000", message="",
                                 app=types.SimpleNamespace(show_message=gezeigt.append))
      with _Sprache("en"):
         geraet.Geraet.show_message(ns, "Lese Messwerte für Kanal 2")
      self.assertEqual(gezeigt[-1], "ALC 7000: Reading measurements for channel 2")
      with _Sprache("de"):
         geraet.Geraet.show_message(ns, "Lese Messwerte für Kanal 2")
      self.assertEqual(gezeigt[-1], "ALC 7000: Lese Messwerte für Kanal 2")


class Kachel(unittest.TestCase):
   def test_dezimalzeichen_je_sprache(self):
      from pyalc7t import kachel
      with _Sprache("en"):
         self.assertEqual(kachel.zahl_anzeige(1.2345), "1.234" if "%.3f" % 1.2345 == "1.234" else "1.235")
         self.assertEqual(kachel._dezimal(), ".")
      with _Sprache("de"):
         self.assertEqual(kachel.zahl_anzeige(2.5, 2), "2,50")
      # gespeicherte Texte (Logbuch) bleiben deutsch / stored texts stay German
      with _Sprache("en"):
         self.assertEqual(kachel.zahl(2.5, 2), "2,50")


class Importdialog(unittest.TestCase):
   def _reihe(self):
      import datetime
      return types.SimpleNamespace(programm="Laden", start=datetime.datetime(2026, 12, 1, 9, 30),
                                   hinweise=["Startzeit nicht in der Quelle – Dateizeit verwendet.",
                                             "12 Meßwerte mit rückläufiger Zeit ausgelassen."])

   def test_zusammenfassung_englisch(self):
      from pyalc7t import importdialog as I
      zs = dict(dauer=3 * 3600 + 5 * 60, n=420, geladen=1.2345, entladen=0.5)
      with _Sprache("en"):
         h = I.ImportDialog._zusammenfassung_html("a.csv", self._reihe(), zs)
      for teil in ("Program Charge", "start 2026-12-01 09:30", "duration 3:05 h, 420 data points", "charged 1.23",
                   "discharged 0.500 Ah", "file time used", "12 readings with time running backwards"):
         self.assertIn(teil, h)
      self.assertNotRegex(h, r"[äöüß]|Meß|geladen|Beginn")

   def test_zusammenfassung_deutsch_unveraendert(self):
      from pyalc7t import importdialog as I
      zs = dict(dauer=3600, n=10, geladen=1.5, entladen=0)
      with _Sprache("de"):
         h = I.ImportDialog._zusammenfassung_html("a.csv", self._reihe(), zs)
      self.assertIn("Programm Laden, Beginn 01.12.2026 09:30, Dauer 1:00 h, 10 Meßpunkte, geladen 1,500 Ah.", h)


SCHRITTE = [dict(art="spannung", kanaele=[1], toleranz=0.02, titel="Spannung"),
            dict(art="laden", kanaele=[1], toleranz=0.02, strom_min=0.1, strom_max=2.0, vorschlag=0.5,
                 titel="Ladestrom")]


class Pruefassistent(unittest.TestCase):
   def test_referenzstrom_eindeutig(self):
      from pyalc7t import pruefassistent as P
      st = dict(art="laden", kanal=1, toleranz=0.02, strom_min=0.1, strom_max=2.0)
      self.assertEqual(P.referenz_strom(15, "A", st), (15.0, True))           # 15 A bei 2-A-Bereich → Rückfrage
      self.assertEqual(P.referenz_strom(15, "mA", st)[0], 0.015)
      self.assertFalse(P.referenz_strom(1.5, "A", st)[1])
      self.assertFalse(P.referenz_strom(500, "mA", st)[1])
      self.assertTrue(P.referenz_strom(25, "A", {})[1])                       # über 20 A immer Rückfrage
      self.assertEqual(P.referenz_strom(None, "A", st), (None, False))

   def test_protokoll_englisch_und_deutsch(self):
      from pyalc7t import pruefassistent as P
      st = dict(art="laden", kanal=1, toleranz=0.02, strom_min=0.1, strom_max=2.0, titel="Ladestrom")
      e1 = P.bewerten(st, dict(u=5.0, i=0.512, aktiv=True), 0.5)
      e2 = P.bewerten(dict(st, art="nullstrom", titel=""), dict(u=5.0, i=0.0, aktiv=True), None)
      kopf = dict(geraet="ALC 7000", datum="01.12.2026", quelle="Treiberdatei")
      with _Sprache("en"):
         h = P.protokoll_html(kopf, [e1, e2])
      for teil in ("Test report measuring accuracy", "Overall result", "passed, but incomplete", "Charge current",
                   "0.512 A", "not checkable", "it must be stopped", "This check only compares"):
         self.assertIn(teil, h)
      self.assertNotIn("0,512", h)
      h_de = P.protokoll_html(kopf, [e1, e2], sprache="de")
      self.assertIn("Gesamtergebnis", h_de); self.assertIn("0,512 A", h_de)

   def test_dialog_fragt_statt_still_umzurechnen(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import pruefassistent as P
      b = types.SimpleNamespace(daten=dict(pruefung=dict(schritte=SCHRITTE, quelle="Test", hinweis="")))
      info = types.SimpleNamespace(anzeigename=lambda: "ALC Test")
      g = types.SimpleNamespace(ui=None, commobject=types.SimpleNamespace(), name="ALC Test", info=info, port="emu",
                                version="1.0")
      d = P.PruefDialog(g, b)
      d._gehe(1)                                                              # Ladestrom / charge current
      self.assertTrue(d.einheit_i.isVisibleTo(d)); self.assertFalse(d.einheit.isVisibleTo(d))
      d.messung = dict(u=5.0, i=0.5, aktiv=True)
      gefragt = []
      d._strom_rueckfrage = lambda w, e: gefragt.append((w, e))               # Abbrechen / cancel → None
      # nie ein modales Fenster im Test / never a modal window in the test
      alt = QtWidgets.QMessageBox.question
      QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.No)
      try:
         d.eingabe.setText("500"); d._weiter()                                # „500 A“ → Rückfrage, nichts gespeichert
         self.assertEqual(gefragt, [(500.0, "A")]); self.assertNotIn(1, d.ergebnisse)
         d.einheit_i.setCurrentIndex(1)                                       # mA
         d.eingabe.setText("500"); d._weiter()
      finally:
         QtWidgets.QMessageBox.question = alt
      self.assertAlmostEqual(d.ergebnisse[1]["referenz"], 0.5)
      self.assertEqual(d.ergebnisse[1]["ergebnis"], "bestanden")
      self.assertEqual(len(gefragt), 1)
      d.deleteLater(); app.processEvents()


class LiveKurve(unittest.TestCase):
   def setUp(self):
      from pyalc7t import zustand as Z, httpdienst as H
      self.z = Z.Zustand()
      # Ladekurve um 1,4 V, am Ende Leerlaufspitze 17,9 V ohne Strom / charge curve, open-circuit spike at the end
      punkte = [(i * 60, 1.40 + i * 0.001, 0.5) for i in range(30)] + [(1860, 17.9, 0.0)]
      self.z.setzen([], {("g1", 1): punkte})
      self.srv = H.Server(self.z, dict(port=0, token="testtoken-1234567890", steuern=False, webseite=True))
      self.srv.cfg["port"] = 0
      self.srv.starten()
      self.basis = "http://127.0.0.1:%d" % self.srv.port()

   def tearDown(self):
      self.srv.stoppen()

   def hole(self, pfad):
      r = urllib.request.Request(self.basis + pfad, headers={"Authorization": "Bearer testtoken-1234567890"})
      with urllib.request.urlopen(r, timeout=5) as a:
         return json.loads(a.read())

   def test_alte_form_bleibt(self):
      d = self.hole("/api/v1/kurve/g1/1")
      self.assertIsInstance(d, list); self.assertEqual(len(d), 31)

   def test_achse_ohne_leerlaufspitze(self):
      d = self.hole("/api/v1/kurve/g1/1?achse=1")
      self.assertEqual(len(d["punkte"]), 31)
      a = d["achse"]
      self.assertLess(a["u_max"], 2.0); self.assertLess(a["umax"], 1.5); self.assertGreater(a["u_min"], 1.2)

   def test_webseite_fragt_achse_an(self):
      from pyalc7t import httpdienst as H
      with open(H.__file__, encoding="utf-8") as f:
         quelle = f.read()
      self.assertIn('"?achse=1"', quelle)
      self.assertIn("Array.isArray(r) ? r : (r && r.punkte)", quelle)          # alte Server: Liste / old servers


class RiSchaetzwert(unittest.TestCase):
   def test_befundtexte_nennen_schaetzwert(self):
      for k in ("befund.ri_steigt", "befund.vorzeitig_voll_ri"):
         self.assertIn("Schätzwert", T.t(k, "de"))
         self.assertIn("estimate", T.t(k, "en"))


if __name__ == "__main__":
   unittest.main()
