# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (sechster Windows-Test):
#   1. Logbuch im Akkus-Fenster (Englisch): die Einträge des Ladelotsen und der übrigen Logbuch-Erzeuger (Pflege,
#      Einsatzort, Erinnerungen, Gastakkus, LSD-Prüfung, Erstaufnahme …) werden deutsch gespeichert und beim Anzeigen
#      übersetzt – auch ältere Einträge. Dazu die Meldungsliste im Ladelotse-Fenster und der Erstaufnahme-Kasten.
#      Der EN-Scan enthält jetzt einen Ladelotse-Lauf über die echten Programmwege.
#   2. Auswertung: x-Achse mit runder Teilung – keine doppelten Beschriftungen („0, 0, 1, 1, 1“) bei kurzen Läufen.
# 0.9.3 (sixth Windows test): log entries of the charging pilot and the other log writers translated when shown
#   (older entries too), pilot note list and first check-in box; analysis x axis without duplicate labels.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os, sys, types, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "..", "src")
sys.path.insert(0, SRC)
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *            # noqa: E402,F401
from pyalc7t import texte as T           # noqa: E402

# Gespeicherte Logbuchzeilen (deutsch) → erwartete englische Anzeige
# stored log lines (German) → expected English display
ERWARTET = [
   ("Ladelotse: Voll machen gestartet (ALC 7000 Expert · Kanal 1)",
    "Charging pilot: Fill up started (ALC 7000 Expert · channel 1)"),
   ("Ladelotse: ALC 7000 Expert · Kanal 1: Laden für Akku 1 gestartet.",
    "Charging pilot: ALC 7000 Expert · channel 1: Charge started for battery 1."),
   ("Ladelotse: Akku 1 – Voll machen fertig.", "Charging pilot: battery 1 – Fill up finished."),
   ("Ladelotse: Kanal 1: Start abgelehnt oder fehlgeschlagen.", "Charging pilot: channel 1: start refused or failed."),
   ("Ladelotse: Akku 1 – nächster Schritt Kapazität messen. Bitte umstecken nach ALC 7000 Expert · Kanal 2 "
    "(Entladen/Laden, ca. 3 h 05 min).",
    "Charging pilot: battery 1 – next step Measure capacity. Please move it to ALC 7000 Expert · channel 2 "
    "(Discharge/charge, approx. 3 h 05 min)."),
   ("Ladelotse: Akku 1 – nächster Schritt Lagern. Im selben Kanal bleiben (ALC 7000 Expert · Kanal 1) und „Leg los“.",
    "Charging pilot: battery 1 – next step Storage. Stay in the same channel (ALC 7000 Expert · channel 1) and "
    "press “Go”."),
   ("Ladelotse: ALC 7000 Expert · Kanal 1 ist frei – Akku 1 kann jetzt eingelegt werden.",
    "Charging pilot: ALC 7000 Expert · channel 1 is free – battery 1 can be inserted now."),
   ("Ladelotse: Akku 1 – Erstaufnahme gespeichert: in Ordnung (93,5 % der Nennkapazität).",
    "Charging pilot: battery 1 – first check-in saved: OK (93.5 % of the nominal capacity)."),
   ("Erstaufnahme: nur 40,0 % der Nennkapazität – bei einem neuen Akku reklamieren",
    "First check-in: only 40.0 % of the nominal capacity – make a complaint if the battery is new"),
   ("Pflege begonnen auf ALC 7000 Expert · Kanal 1: Entladen → Laden (Kapazität vorher 1,900 Ah)",
    "Care started on ALC 7000 Expert · channel 1: Discharge → Charge (capacity before 1.900 Ah)"),
   ("Pflege Schritt 1/2: Entladen beendet (Programm beendet)", "Care step 1/2: Discharge finished (Program finished)"),
   ("Pflege beendet: Entladen → Laden · Kapazität jetzt 2,000 Ah",
    "Care finished: Discharge → Charge · capacity now 2.000 Ah"),
   ("Einsatzort: Remote (web)", "Place of use: Remote (web)"),
   ("Ladeerinnerung verschoben bis 05.01.2027 10:00", "Charging reminder postponed until 05.01.2027 10:00"),
   ("Gastakku angelegt (Besitzer: Tobi)", "Guest battery created (owner: Tobi)"),
   ("Ausgemustert seit 05.12.2026", "Retired since 05.12.2026"),
   ("Programm am Gerät umgestellt: Laden → Entladen", "Program changed on the device: Charge → Discharge"),
   ("LSD-Prüfung: Wartezeit vorbei – jetzt Restkapazität messen (Entladen)",
    "LSD check: waiting time over – now measure the remaining capacity (discharge)"),
   ("LSD-Prüfung fertig: Rest 1,700 von 2,000 Ah = 85 % nach 28 Tagen → geringe Selbstentladung (LSD) "
    "(85 % Restladung nach 28 Tagen – Grenzen nach 28 Tagen: LSD ab 70 %, keine LSD bis 50 %)",
    "LSD check finished: remaining 1.700 of 2.000 Ah = 85 % after 28 days → low self-discharge (LSD) "
    "(85 % remaining charge after 28 days – limits after 28 days: LSD from 70 %, no LSD up to 50 %)"),
]


# =========================================================================== 1. Logbuch / log
class A_LogbuchEnglisch(unittest.TestCase):
   def test_eintraege_englisch(self):
      for de, en in ERWARTET:
         self.assertEqual(T.uebersetzen(de, "en"), en)

   def test_deutsch_unveraendert(self):
      for de, _en in ERWARTET:
         self.assertEqual(T.uebersetzen(de, "de"), de)

   def test_prozent_verschiebt_keine_werte(self):
      # „%%“ in einer Vorlage mit %d-Platzhaltern und Textwerten verbraucht keinen Wert mehr
      # "%%" in a template with %d placeholders and text values no longer uses up a value
      w = T.uebersetzen("Rest 1,700 von 2,000 Ah = 85 % nach 28 Tagen → gut", "en")
      self.assertIn("= 85 % after 28 days", w)

   def test_erstaufnahme_kasten(self):
      from pyalc7t import lotse as L
      alt, T_alt = L.erstaufnahme_von, T.sprache()
      try:
         L.erstaufnahme_von = lambda nr: dict(zeit="2026-12-27T10:00:00", urteil="in Ordnung", prozent=93.5,
                                               gemessen_ah=1.87, u_leer=5.2)
         T.sprache_setzen("en")
         h = L.erstaufnahme_html("1")
         self.assertIn("First check-in (2026-12-27): OK", h)
         self.assertIn("measured 1.87 Ah", h); self.assertIn("93.5 % of the nominal capacity", h)
         L.erstaufnahme_von = lambda nr: dict(zeit="2026-12-27", urteil="auffällig", prozent=40.0, auffaellig=True)
         h = L.erstaufnahme_html("1")
         self.assertIn("NEEDS ATTENTION", h); self.assertNotIn("reklamieren", h)
         T.sprache_setzen("de")
         self.assertIn("Erstaufnahme AUFFÄLLIG (2026-12-27)", L.erstaufnahme_html("1"))
      finally:
         L.erstaufnahme_von = alt
         T.sprache_setzen(T_alt)

   def test_lotsefenster_meldungen_uebersetzt(self):
      with open(os.path.join(SRC, "pyalc7t", "lotse_dialog.py"), encoding="utf-8") as f:
         self.assertIn('_TX.uebersetzen(x.get("text", ""))', f.read())


class B_ScanMitLadelotse(unittest.TestCase):
   """Der EN-Scan legt einen Ladelotse-Lauf über die echten Programmwege an (Plan, Start, fertig, nächster Schritt,
   Erstaufnahme, Warten) und dazu Einsatzort und Erinnerungen; das Akkus-Fenster zeigt alles englisch.
   the EN scan creates a charging pilot run via the real code paths; the Akkus window shows everything in English."""
   @classmethod
   def setUpClass(cls):
      import test_vmbefunde3_093 as V3
      cls.V3 = V3
      cls.d = V3._scan()
      cls.alle = {dlg: " | ".join(t for _q, t in l) for dlg, l in cls.d["ergebnis"].items()}

   def test_keine_deutschen_reste(self):
      b = {k: v for k, v in self.V3.befunde(self.d).items() if k.startswith(("gefuellt", "lotse"))}
      self.assertEqual(b, {})

   def test_ladelotse_im_logbuch(self):
      a = self.alle["gefuellt.AkkusDialog"]
      for en in ("Charging pilot: Fill up started (ALC 7000 Expert · channel 1)",
                 "Charging pilot: ALC 7000 Expert · channel 1: Charge started for battery S1.",
                 "Charging pilot: battery S1 – Fill up finished.",
                 "Charging pilot: battery S1 – next step",
                 "Charging pilot: battery S1 is waiting until ALC 7000 Expert · channel 1 is free",
                 "please switch on and connect ALC 7000 Expert.",
                 "First check-in", "Place of use: Remote (web)", "Charging reminder postponed until"):
         self.assertIn(en, a)
      for de in ("Ladelotse", "gestartet", "fertig.", "nächster Schritt", "Erstaufnahme", "Einsatzort",
                 "verschoben"):
         self.assertNotIn(de, a)


# =========================================================================== 2. Achse / axis
class C_Achsteilung(unittest.TestCase):
   def test_teilung_eindeutig(self):
      import random
      from pyalc7t.kurvenachse import teilung
      r = random.Random(6)
      for _ in range(3000):
         lo = r.uniform(-5, 500); hi = lo + r.choice((r.uniform(0.001, 2), r.uniform(1, 5000)))
         von, bis, n, st = teilung(lo, hi)
         schritt = (bis - von) / (n - 1)
         beschr = ["%.*f" % (st, von + i * schritt) for i in range(n)]
         self.assertEqual(len(set(beschr)), n, (lo, hi, beschr))
         self.assertLessEqual(von, lo + 1e-6); self.assertGreaterEqual(bis, hi - 1e-6)
      self.assertEqual(teilung(0, 1), (0.0, 1.0, 5, 2))
      self.assertEqual(teilung(0, 190)[:3], (0.0, 200.0, 5))

   def test_auswertung_kurzer_lauf(self):
      """Diagramm der Auswertung für einen Lauf von einer Minute: keine doppelten x-Beschriftungen.
      analysis chart for a one-minute run: no duplicate x labels."""
      from PySide6 import QtCore, QtWidgets, QtCharts
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import auswertung_dialog as AWD, auswertung as AW
      alt = AW.reihe
      try:
         AW.reihe = lambda l, x, y, je_zelle=False: [(i / 60.0, 1.3 + i / 1000.0) for i in range(61)]
         combo = lambda wert: types.SimpleNamespace(currentData=lambda: wert)
         ansicht = types.SimpleNamespace(setChart=lambda ch: None)
         fake = types.SimpleNamespace(x=combo("zeit"), y=combo("u"), rechts=combo(""),
                                      je_zelle=types.SimpleNamespace(isChecked=lambda: False),
                                      marken={"A": None, "B": None}, diagramm=ansicht,
                                      gewaehlte=lambda: [("Lauf", {"punkte": []})],
                                      messung_zeigen=lambda: None, statistik_zeigen=lambda: None)
         AWD.AuswertungDialog.zeichnen(fake)
         ax = [a for a in fake.diagramm.chart_.axes() if isinstance(a, QtCharts.QValueAxis)
               and a.alignment() == QtCore.Qt.AlignBottom][0]
         n = ax.tickCount(); schritt = (ax.max() - ax.min()) / (n - 1)
         fmt = ax.labelFormat()
         beschr = [fmt % (ax.min() + i * schritt) for i in range(n)]
         self.assertEqual(len(set(beschr)), n, beschr)
         self.assertNotEqual(fmt, "%.0f")
      finally:
         AW.reihe = alt
      del app

   def test_alle_minutenachsen(self):
      for datei, stelle in (("auswertung_dialog.py", "x_achse_setzen(ax, min(xs)"),
                            ("akkudb.py", "x_achse_setzen(ax, werte[0][0]"),
                            ("diagramm.py", "x_achse_setzen(ax, g[0][0] / 60.0")):
         with open(os.path.join(SRC, "pyalc7t", datei), encoding="utf-8") as f:
            self.assertIn(stelle, f.read(), datei)


if __name__ == "__main__":
   unittest.main()
