# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Befunde des zweiten Windows-Tests 0.9.3 (VM-Zwilling, Stand 018f9a5):
#   ETA  Einfach-Seite: vor dem Start „Dauer etwa 2:48 h“, danach „noch etwa 58:46 h“ – der Anlaufstrom (0,04 A statt
#        1,0 A) wurde als Ladestrom genommen. Jetzt „wird ermittelt …“, bis der Strom stabil ist, und nie mehr als die
#        doppelte Plandauer je Schritt.
#   B5   englische Oberfläche: Meßwertfenster (Spaltenköpfe, Diagrammtitel, Achse, „Zusatzkurve:“), Intervall-Dialog
#        („Lagerladung:“ …, „alle N Monate (Standard)“) und die übrigen „Bekannten Kleinigkeiten“ (Vorlagen-
#        Zusammenfassung, Programmname in der Restzeitzeile, Etiketten-Infozeilen, Treibertest-Kopf, Parameternamen
#        aus Treiberdateien, Hinweis im Uhr-/Transponder-Fenster, Seriennummer doppelt im Prüfprotokoll).
#   B6   Dezimalkomma unter Englisch in Paarung und Energiekosten.
# Eigenes HOME, offscreen, nichts geöffnet, kein Gerät.
# Mac app 0.9.3: findings of the second Windows test (remaining-time plausibility on the simple page, English
# leftovers, decimal separator per UI language). Own HOME, offscreen, nothing opened, no device.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import glob, json, os, re, subprocess, sys, tempfile, tomllib, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
SRC = os.path.join(WURZEL, "src")
sys.path.insert(0, SRC)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _lage(**mehr):
   """Lage wie direkt nach dem Start im Windows-Test (4×AA NiMH 2000 mAh, 1 A). / situation right after the start."""
   from pyalc7t import restzeit as R
   d = dict(prog=R.P_LADEN, chemie="nimh", zellen=4, ilad=1.0, ientl=0.4, cnenn=2.0, richtung="L", imess=0.04,
            umess=5.1, clad=0.0, centl=0.0, phasen=[], u_ladebeginn=5.1, verlauf=[], kalib={})
   d.update(mehr)
   return d


class Restzeit(unittest.TestCase):
   def test_anlauf_wird_ermittelt(self):
      from pyalc7t import restzeit as R
      e = R.schaetzen(_lage())
      self.assertTrue(e["ermitteln"])
      self.assertIn("wird ermittelt", e["zeile1"])
      self.assertEqual(e["zeile2"], "")

   def test_strom_stabil_zahl(self):
      from pyalc7t import restzeit as R
      e = R.schaetzen(_lage(imess=1.0, verlauf=[(1, 5.1, 1.0), (2, 5.1, 1.0), (3, 5.1, 1.0)]))
      self.assertFalse(e["ermitteln"])
      self.assertLess(e["s_gesamt"][1], 3 * 3600)              # Windows-Test: 2:20 h statt 58:46 h

   def test_nie_mehr_als_doppelte_plandauer(self):
      """Bleibt der Strom niedrig (nach zwei Minuten), zählt höchstens die Hälfte des eingestellten – die Schätzung
      ist also höchstens doppelt so lang wie mit dem eingestellten Strom.
      if the current stays low (after two minutes), at most half of the programmed current counts – the estimate is
      at most twice as long as with the programmed current."""
      from pyalc7t import restzeit as R
      v = [(0, 5.1, 0.04), (100, 5.1, 0.04), (200, 5.1, 0.04)]
      plan = R.schaetzen(_lage(imess=1.0, verlauf=v))["s_gesamt"]
      e = R.schaetzen(_lage(imess=0.04, verlauf=v))
      self.assertFalse(e["ermitteln"])
      for i in range(3):
         self.assertLessEqual(e["s_gesamt"][i], 2 * plan[i] + 1)
      self.assertLess(e["s_gesamt"][1], 6 * 3600)          # früher 58:46 h / formerly 58:46 h

   def test_entladen_ebenso_begrenzt(self):
      from pyalc7t import restzeit as R
      v = [(0, 5.0, 0.03), (150, 5.0, 0.03), (300, 5.0, 0.03)]
      plan = R.schaetzen(_lage(prog=R.P_ENTLADEN, richtung="E", imess=0.4, soc_start=(1.0, 1.0, 1.0),
                               verlauf=v))["s_schritt"]
      e = R.schaetzen(_lage(prog=R.P_ENTLADEN, richtung="E", imess=0.03, soc_start=(1.0, 1.0, 1.0), verlauf=v))
      self.assertLessEqual(e["s_schritt"][1], 2 * plan[1] + 1)

   def test_einfach_kachel_text(self):
      from pyalc7t import einfach as EF
      g = dict(id="g1", verbunden=True, name="A7")
      k = dict(nr=1, statuscode=2, restzeit_s=None, restzeit_ermitteln=True)
      self.assertEqual(EF.kachel(g, k)["text"], "Läuft – Restzeit wird ermittelt …")
      self.assertEqual(EF.kachel(g, k, "en")["text"], "Running – remaining time being determined …")
      k = dict(nr=1, statuscode=2, restzeit_s=8460)
      self.assertIn("2:21", EF.kachel(g, k)["text"])

   def test_bild_liefert_kennzeichen(self):
      """Zustandsbild (Desktop und Pi-Dienst) setzt „restzeit_ermitteln“ statt einer Zahl.
      snapshot (desktop and Pi service) sets "restzeit_ermitteln" instead of a number."""
      from pyalc7t import restzeit as R
      alt = R.fuer_kanal
      try:
         R.fuer_kanal = lambda k, jetzt=None: R.schaetzen(_lage())
         self.assertEqual(R.fuer_bild(object()), (None, True))
         R.fuer_kanal = lambda k, jetzt=None: R.schaetzen(_lage(imess=1.0, verlauf=[(1, 5, 1)] * 3))
         s, erm = R.fuer_bild(object())
         self.assertFalse(erm)
         self.assertGreater(s, 3600)
      finally:
         R.fuer_kanal = alt
      for d in ("zustand.py", "dienst.py"):
         with open(os.path.join(SRC, "pyalc7t", d), encoding="utf-8") as f:
            q = f.read()
         self.assertIn("restzeit.fuer_bild(", q, d)
         self.assertIn('"restzeit_ermitteln"', q, d)


class Uebersetzung(unittest.TestCase):
   """Rückwärtssuche Deutsch → Englisch für die bisher deutschen Reste. / reverse lookup for the former leftovers."""

   def test_muster_mit_eingesetzten_werten(self):
      from pyalc7t import texte as T
      for de, en in (("vererbt: alle 3 Monate (Standard)", "inherited: every 3 months (Default)"),
                     ("Lagerladung:", "Storage charge:"), ("Pflege:", "Care:"), ("Formierung:", "Forming:"),
                     ("Zusatzkurve:", "Extra curve:"), ("Zeit", "Time"), ("Spannung (V)", "Voltage (V)"),
                     ("Strom (A)", "Current (A)"), ("Minuten", "Minutes"),
                     ("Laden dauert ca. 2:48 h", "Charge takes approx. 2:48 h"),
                     ("Kanal 1: Laden <b>1,00 A</b>, Entladen <b>0,40 A</b>",
                      "Channel 1: charge <b>1.00 A</b>, discharge <b>0.40 A</b>"),
                     ("68 Etiketten je Bogen.", "68 labels per sheet."),
                     ("Angeschlossen: ALC 7000", "Connected: ALC 7000"),
                     ("Entladeschlußspannung NiCd:", "Discharge end voltage NiCd:"),
                     ("Ladespannung NiMH (nicht ändern)", "Charging voltage NiMH (do not change)"),
                     ("Dieser Befehl ist bisher nur aus keiner gegengeprüften Quelle bekannt und am Gerät noch nicht "
                      "bestätigt.", "So far this command is known only from sources that have not been cross-checked "
                                    "and has not yet been confirmed on the device.")):
         self.assertEqual(T.en(de), en, de)

   def test_alle_treiber_parameternamen(self):
      from pyalc7t import texte as T
      alle = set()

      def lauf(o):
         if isinstance(o, dict):
            for k, v in o.items():
               # Mac-App 0.9.4: Bezugsquellen tragen ihre Übersetzung selbst (titel_en) / sources carry titel_en
               if k == "titel" and isinstance(v, str) and "titel_en" not in o:
                  alle.add(v)
               lauf(v)
         elif isinstance(o, list):
            for v in o:
               lauf(v)
      for f in glob.glob(os.path.join(SRC, "pyalc7t", "treiber", "*.toml")):
         with open(f, "rb") as d:
            lauf(tomllib.load(d))
      self.assertGreater(len(alle), 50)
      self.assertEqual([v for v in sorted(alle) if T.en(v) is None], [])

   def test_zahlen_bleiben_zahlen(self):
      """Reine Zahlen in Mustern werden nicht nachgeschlagen; deutsches Komma wird unter Englisch zum Punkt.
      plain numbers in patterns are not looked up; German comma becomes a point in English."""
      from pyalc7t import texte as T
      self.assertEqual(T._gruppe("3,00", "en", 0), "3.00")
      self.assertEqual(T._gruppe("12", "en", 0), "12")
      self.assertEqual(T._gruppe("", "en", 0), "")

   def test_dezimalzeichen_je_sprache(self):
      from pyalc7t import texte as T, paarung, energie
      alt = T.sprache
      try:
         T.sprache = lambda: "en"
         self.assertEqual(paarung._zahl(3.0, 2), "3.00")
         self.assertEqual(energie._z(0.0), "0.0")
         T.sprache = lambda: "de"
         self.assertEqual(paarung._zahl(3.0, 2), "3,00")
         self.assertEqual(energie._z(1.25, 2), "1,25")
      finally:
         T.sprache = alt

   def test_pruefprotokoll_seriennummer_einmal(self):
      from pyalc7t import pruefassistent as P
      kopf = dict(geraet="ALC 8500-2 Expert", seriennummer="WEQ0000001", firmware="FW h2.08, Serien-Nr. WEQ0000001")
      for sp in ("en", "de"):
         h = P.protokoll_html(kopf, [], sp)
         self.assertEqual(h.count("WEQ0000001"), 1, sp)
         self.assertIn("FW h2.08", h)
      h = P.protokoll_html(dict(geraet="X", firmware="FW h2.08, Serien-Nr. WEQ0000001"), [], "en")
      self.assertIn("serial no. WEQ0000001", h)                 # ohne eigene Zeile bleibt sie / kept without row


EN_SKRIPT = r'''
import json, os, sys
sys.path.insert(0, %r)
from PySide6 import QtWidgets, QtCore, QtGui, QtCharts
app = QtWidgets.QApplication([])
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
ALCCONFIG.put("pyalc7t", "workdir", os.environ["HOME"]); ALCCONFIG.save()
from pyalc7t import texte, qt_sprache
texte.sprache_setzen("en"); qt_sprache.einrichten(app, "en")
QtWidgets.QDialog.exec = lambda self, *a: 0
erg = {}
# Meßwertfenster: Modellköpfe und Diagramm / readings window: model heads and chart
m = QtGui.QStandardItemModel(0, 3)
for i, t in enumerate(("Zeit", "Spannung", "Strom")):
   m.setHeaderData(i, QtCore.Qt.Horizontal, t)
erg["koepfe"] = [m.headerData(i, QtCore.Qt.Horizontal) for i in range(3)]
c = QtCharts.QChart(); c.setTitle("Spannung (V)"); erg["diagramm"] = c.title()
ax = QtCharts.QValueAxis(); ax.setTitleText("Minuten"); erg["achse"] = ax.titleText()
l = QtWidgets.QLabel(); l.setText("Zusatzkurve:"); erg["zusatz"] = l.text()
# Intervalle / intervals
from pyalc7t import erinnerung as ERI
d = ERI.IntervalleDialog(None, vorlage_id=None)
erg["intervalle"] = [x.text() for x in d.findChildren(QtWidgets.QLabel)]
# Vorlagen-Zusammenfassung / template summary
from pyalc7t import akkudb
v = akkudb.VorlagenDialog(None)
v.cnenn.setValue(2.0); v._empf()
erg["vorlagen"] = v.empf.text()
# Uhr/Transponder-Hinweis / clock/transponder note
from pyalc7t import sammlungen as SA
class B: zusatzbefehle_gegenprueft = {}
alt = SA.schreiben_freigegeben, SA.befehl_freigegeben
SA.schreiben_freigegeben = lambda b, s: True; SA.befehl_freigegeben = lambda b, s, f: False
erg["befehl"] = SA.befehl_gesperrt(B(), "1", "uhr")
SA.schreiben_freigegeben, SA.befehl_freigegeben = alt
with open(os.path.join(os.environ["HOME"], "en.json"), "w", encoding="utf-8") as f:
   json.dump(erg, f, ensure_ascii=False)
os._exit(0)
'''


class Englisch(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      home = tempfile.mkdtemp(dir=os.environ["HOME"])
      skript = os.path.join(home, "en.py")
      with open(skript, "w", encoding="utf-8") as f:
         f.write(EN_SKRIPT % SRC)
      env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen", PYTHONPATH=SRC)
      p = subprocess.run([sys.executable, "-I", skript], env=env, capture_output=True, text=True, timeout=300)
      pfad = os.path.join(home, "en.json")
      if not os.path.exists(pfad):
         raise AssertionError(p.stdout[-2000:] + p.stderr[-3000:])
      with open(pfad, encoding="utf-8") as f:
         cls.erg = json.load(f)

   def test_messwertfenster(self):
      self.assertEqual(self.erg["koepfe"], ["Time", "Voltage", "Current"])
      self.assertEqual(self.erg["diagramm"], "Voltage (V)")
      self.assertEqual(self.erg["achse"], "Minutes")
      self.assertEqual(self.erg["zusatz"], "Extra curve:")

   def test_intervalle(self):
      t = " | ".join(self.erg["intervalle"])
      for de in ("Lagerladung:", "Pflege:", "Formierung:", "alle ", "Monate", "(Standard)"):
         self.assertNotIn(de, t)
      self.assertIn("Storage charge:", t)
      self.assertIn("every ", t)

   def test_vorlagen_zusammenfassung(self):
      t = self.erg["vorlagen"]
      self.assertIn("charge <b>", t)
      self.assertNotIn("Laden <b>", t)
      self.assertNotIn("teilen sich", t)
      self.assertNotRegex(t, r"\d,\d")

   def test_uhr_transponder_hinweis(self):
      self.assertTrue(self.erg["befehl"].startswith("So far this command is known only from"), self.erg["befehl"])


class Quelltext(unittest.TestCase):
   """Die Anzeige-Stellen übersetzen Stück für Stück. / the display places translate piece by piece."""

   def lies(self, n):
      with open(os.path.join(SRC, "pyalc7t", n), encoding="utf-8") as f:
         return f.read()

   def test_stellen(self):
      # Mac-App 0.9.3.1: Texte aus dem Katalog (Schlüssel statt Literal), Übersetzung bleibt an derselben Stelle.
      # 0.9.3.1: texts from the catalogue (key instead of literal), translation stays at the same place.
      self.assertIn('u(_T.KText("vm093b.angeschlossen") % b.name)', self.lies("treibertestdialog.py"))
      self.assertIn('_T.uebersetzen(T.KText("vm093b.je_bogen") % n)', self.lies("etiketten.py"))
      self.assertIn('u(x) for x in lay["hinweise"]', self.lies("etiketten_bauform_dialog.py"))
      self.assertIn('u(T.KText("vm093b.dauert") %', self.lies("alcwidgets.py"))
      from pyalc7t import texte as _T
      for k, de, en in (("vm093b.angeschlossen", "Angeschlossen: %s", "Connected: %s"),
                        ("vm093b.je_bogen", "%d Etiketten je Bogen.", "%d labels per sheet."),
                        ("vm093b.dauert", "%s dauert %s", "%s takes %s")):
         self.assertEqual(_T.t(k, "de"), de)
         self.assertEqual(_T.t(k, "en"), en)
         self.assertEqual(_T.uebersetzen(de, "en"), en)
      self.assertIn('_T.uebersetzen(name) + ":"', self.lies("erinnerung.py"))
      q = self.lies("qt_sprache.py")
      for s in ('"setHeaderData", 2', 'C.QChart, "setTitle"', 'C.QAbstractAxis, "setTitleText"'):
         self.assertIn(s, q)


if __name__ == "__main__":
   unittest.main()
