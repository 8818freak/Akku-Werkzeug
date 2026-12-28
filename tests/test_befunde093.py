# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Befunde des Windows-Tests 0.9.2-3 (M1, N2–N7 und zwei neue) – englisches Gerätemenü ohne deutsche
# Reste, Schlußfenster des Prüfassistenten ohne „&#x27;“, „Serien-Nr.“ und Dezimalkomma in der englischen Status-
# bzw. Gerätezeile, „(nur gelesen)“ in der Protokollquelle, Voltcraft-Name statt „ALC 8500-2 Expert“, Startgröße des
# Hauptfensters ohne (oder mit kaputtem) gemerkten Stand, Etikett-Bauform aus dem Akku, lesbare Spalten der
# Akku-Tabelle und die Umlenkung der Kurzprobe in windows/bauen.ps1.
# Offscreen mit eigenem Bildschirm (configfile 1324×995 wie die VM mit 200 %), eigenes HOME, Voltcraft-Treiber am
# Emulator (Pseudo-Terminal, nie eine echte Schnittstelle); jede Sprache in einem eigenen Prozeß (qt_sprache umhüllt
# Qt-Klassen prozeßweit). Nichts wird gedruckt oder geöffnet.
# Mac app 0.9.3: findings of the Windows test 0.9.2-3 – English device menu without German remnants, final page of
# the check assistant without "&#x27;", "Serien-Nr." and decimal comma in the English status/device line, "(nur
# gelesen)" in the protocol source, Voltcraft name instead of "ALC 8500-2 Expert", start size of the main window
# without (or with a broken) stored state, label cell size from the battery, readable columns of the battery table
# and the redirection of the quick check in windows/bauen.ps1.
# Offscreen with an own screen, own HOME, Voltcraft driver on the emulator (pseudo terminal, never a real port); each
# language in its own process. Nothing is printed or opened.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json, os, re, shutil, subprocess, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(WURZEL, "werkzeuge"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# deutsche Reste im Englischen (wie test_englisch091, ergänzt) / German remnants in English (as test_englisch091)
_DEUTSCH = re.compile(r"[äöüßÄÖÜ]|\b(der|die|das|und|nicht|noch|seit|mit|für|von|bei|Akku|Akkus|Kanal|Gerät|"
                      r"Geräte|Kapazität|Laden|Entladen|gemessen|neu|starten|beenden|Gemerkte|Schnittstellen|"
                      r"Bedienungsanleitung|Einrichtung|Verwaltung|Treiber|Bericht|Datenbank|Einstellungen|"
                      r"sichern|wiederherstellen|auslesen|löschen|prüfen|freischalten|Hinweise|Serien-Nr|"
                      r"gelesen|Kühlkörper|Lagerspannung|Datenlogger)\b")
APP = "Mathias Akku-Werkzeug"          # Programmname bleibt deutsch / program name stays German

SKRIPT = r'''
import json, os, sys, time
sys.path.insert(0, %r)
sys.path.insert(0, %r)
from PySide6 import QtWidgets, QtCore
app = QtWidgets.QApplication([])
sp, tmp, modus = sys.argv[1], sys.argv[2], sys.argv[3]
import freigabe_hilfe
freigabe_hilfe.emulator_freigeben()
from pyalc7t import emulator as E
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
port = ""
if modus == "geraet":
   emu = E.Alc8xxxEmulator(kennung="h2.08     ", seriennr="WEQ0000001", zeitraffer=60)
   port, _ = E.pty_starten(emu, verzoegerung=0.002)
   assert port.startswith("/dev/ttys"), port               # nur Pseudo-Terminals / pseudo terminals only
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="voltcraft-alc8500", port=port, name="")])
elif modus == "kaputt":
   # N6: gemerkter Stand „maximiert“ mit kaputtem Rahmen / stored state "maximised" with a broken frame
   ALCCONFIG.put("pyalc7t", "fenster_cls_ui", {"rahmen": [0, -28, -1, -1], "kopf": 28, "max": True})
for k, v in (("workdir", tmp), ("position", [0, 0]), ("version", VERSION), ("delay", 0)):
   ALCCONFIG.put("pyalc7t", k, v)
ALCCONFIG.save()
from pyalc7t import texte, qt_sprache, fenster
texte.sprache_setzen(sp)
qt_sprache.einrichten(app, sp)
for n in ("critical", "warning", "information"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
def pumpen(s):
   e = time.monotonic() + s
   while time.monotonic() < e:
      app.processEvents(); time.sleep(0.01)
def warte(f, s):
   e = time.monotonic() + s
   while time.monotonic() < e:
      app.processEvents(); time.sleep(0.02)
      if f():
         return True
   return False
fenster.einrichten(app)
from pyalc7t import pyalc7tmain
class _Arg: instance = ""
m = pyalc7tmain.cls_alc7t(_Arg())
fenster._hauptfenster[0] = m.ui
pumpen(0.8)
for tl in app.topLevelWidgets():
   if tl.isVisible() and tl is not m.ui:
      tl.hide()
g_ = m.ui.screen().availableGeometry()
erg = dict(fenster=[m.ui.width(), m.ui.height()], max=m.ui.isMaximized(), schirm=[g_.width(), g_.height()],
           gemerkt=fenster.lage_gemerkt("cls_ui"))
if modus == "geraet":
   g = m.geraete[0]
   erg["verbunden"] = warte(lambda: bool(g.version), 30)
   pumpen(0.5)
   erg["kennung"] = g.kennung
   m.show_message("Verbindung hergestellt")
   erg["status"] = m.ui.statusbar.currentMessage()
   g.temperatur = {"kuehler": 35.0, "trafo": 30.5, "akku": None}
   g.kopf_zeigen()
   erg["kopf"] = g.ui.kopf.text()
   # Menüs ohne Zeigen (wie das native Mac-Menü) / menus without showing (like the native Mac menu)
   menue = []
   def _menu(mn, pfad):
      for a in mn.actions():
         if a.menu():
            menue.append(pfad + " > " + a.text()); _menu(a.menu(), pfad + " > " + a.text())
         elif a.text():
            menue.append(pfad + " > " + a.text())
   for a in m.ui.menubar.actions():
      menue.append(a.text())
      if a.menu():
         _menu(a.menu(), a.text())
   erg["menue"] = menue
   # Prüfassistent: Schlußseite / check assistant: final page
   from pyalc7t import pruefassistent as P
   b = g.commobject.b
   d = P.PruefDialog(g, b)
   d._gehe(len(d.schritte))
   erg["pruef_ende"] = dict(text=d.text.text(), format=int(d.text.textFormat().value if hasattr(d.text.textFormat(), "value") else d.text.textFormat()),
                            richtext=d.text.textFormat() == QtCore.Qt.RichText, kopf_richtext=d.kopf.textFormat() == QtCore.Qt.RichText)
   d.hide()
   # Einstellungsdialog: Modellinfo mit Protokollquelle / settings dialog: model info with protocol source
   from pyalc7t.alcwidgets import cls_AlcConfigWindow
   cw = cls_AlcConfigWindow(m)
   cw.show(); pumpen(0.3); cw._modellinfo(); pumpen(0.2)
   erg["modellinfo"] = cw.lblmodell.text()
   cw.hide()
with open(os.path.join(tmp, "ergebnis.json"), "w", encoding="utf-8") as f:
   json.dump(erg, f)
try:
   m.do_Exit()
except Exception:
   pass
os._exit(0)
'''


def _lauf(sprache, home, modus="geraet"):
   """Einen Prozeß mit eigenem HOME und Bildschirm 1324×995 laufen lassen. / run one process with own HOME and screen."""
   shutil.rmtree(home, ignore_errors=True)
   os.makedirs(home, exist_ok=True)
   tmp = os.path.join(home, "arbeit")
   os.makedirs(tmp, exist_ok=True)
   datei = os.path.join(tmp, "ergebnis.json")
   schirm = os.path.join(home, "schirm.json")
   with open(schirm, "w") as f:
      json.dump({"screens": [{"name": "s1", "x": 0, "y": 0, "width": 1324, "height": 995, "logicalDpi": 96,
                              "logicalBaseDpi": 96, "dpr": 1}]}, f)
   env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen:configfile=" + schirm)
   env.pop("AKKUWERKZEUG_OHNE_QT", None)
   r = subprocess.run([sys.executable, "-c", SKRIPT % (os.path.join(WURZEL, "src"), HIER), sprache, tmp, modus],
                      env=env, capture_output=True, text=True, timeout=300)
   if not os.path.isfile(datei):
      raise AssertionError("kein Ergebnis / no result:\n" + r.stdout[-2000:] + r.stderr[-3000:])
   with open(datei, encoding="utf-8") as f:
      return json.load(f)


def _rest(text):
   return _DEUTSCH.findall(re.sub(r"<[^>]+>", " ", (text or "").replace(APP, "")))


class Oberflaeche093(unittest.TestCase):
   """M1, N2–N6 und die zwei neuen Befunde im laufenden Programm. / M1, N2–N6 and the two new findings in the app."""

   @classmethod
   def setUpClass(cls):
      basis = os.environ["HOME"]
      cls.de = _lauf("de", os.path.join(basis, "b093_de"))
      cls.en = _lauf("en", os.path.join(basis, "b093_en"))

   def test_verbunden(self):
      self.assertTrue(self.de["verbunden"]); self.assertTrue(self.en["verbunden"])

   def test_m1_geraetemenue_englisch(self):
      """M1: das englische Menü „Device“ (und alle anderen Menüs) ohne deutsche Reste.
      M1: the English "Device" menu (and all other menus) without German remnants."""
      e = self.en["menue"]
      for erwartet in ("Battery database in the device …", "Battery type parameters and settings …",
                       "Storage voltage: check and unlock …", "Read data logger …", "Clear data logger …",
                       "Back up device settings …", "Restore device settings …", "Device info and temperatures …",
                       "Firmware – notes …"):
         self.assertTrue(any(x.endswith("> " + erwartet) for x in e), (erwartet, e))
      reste = ["%s %s" % (x, _rest(x)) for x in e if _rest(x)]
      self.assertEqual(reste, [])
      # Deutsch unverändert / German unchanged
      d = self.de["menue"]
      for erwartet in ("Akku-Datenbank im Gerät …", "Akku-Typ-Parameter und Einstellungen …",
                       "Lagerspannung prüfen und freischalten …", "Datenlogger auslesen …", "Datenlogger löschen …",
                       "Geräteeinstellungen sichern …", "Geräteeinstellungen wiederherstellen …",
                       "Geräteinfo und Temperaturen …", "Firmware – Hinweise …"):
         self.assertTrue(any(x.endswith("> " + erwartet) for x in d), (erwartet, d))

   def test_n2_pruefassistent_ohne_maskierung(self):
      """N2: Schlußseite als HTML; kein sichtbares „&#x27;“. / N2: final page as HTML; no visible "&#x27;"."""
      p = self.en["pruef_ende"]
      self.assertTrue(p["richtext"]); self.assertTrue(p["kopf_richtext"])
      self.assertIn("device&#x27;s", p["text"])        # maskiert, aber als HTML angezeigt / escaped, shown as HTML
      from PySide6 import QtGui
      doc = QtGui.QTextDocument(); doc.setHtml(p["text"])
      sichtbar = doc.toPlainText()
      self.assertIn("device's", sichtbar)
      self.assertNotIn("&#x27;", sichtbar)

   def test_n3_statuszeile_englisch(self):
      """N3: „serial no.“ statt „Serien-Nr.“ in der englischen Statuszeile (deutsch bleibt).
      N3: "serial no." instead of "Serien-Nr." in the English status bar (German stays)."""
      self.assertNotIn("Serien-Nr.", self.en["status"])
      self.assertIn("serial no.", self.en["status"])
      self.assertIn("Serien-Nr.", self.de["status"])
      self.assertTrue(self.en["status"].endswith(": Connected"), self.en["status"])

   def test_n4_voltcraft_name(self):
      """N4: Statuszeile und Kennung nennen den Voltcraft-Treiber, nicht „ALC 8500-2 Expert“.
      N4: status bar and identification name the Voltcraft driver, not "ALC 8500-2 Expert"."""
      for e in (self.de, self.en):
         self.assertEqual(e["kennung"], "Voltcraft ALC 8500 Expert")
         self.assertTrue(e["status"].startswith("Voltcraft ALC 8500 Expert FW h2.08"), e["status"])

   def test_temperatur_und_quelle(self):
      """Neu: Temperaturen mit Punkt im Englischen, Komma im Deutschen; „(nur gelesen)“ übersetzt.
      new: temperatures with point in English, comma in German; "(nur gelesen)" translated."""
      self.assertIn("Heat sink 35.0 °C", self.en["kopf"])
      self.assertIn("Kühlkörper 35,0 °C", self.de["kopf"])
      self.assertNotIn("35,0", self.en["kopf"])
      self.assertIn("(read only, not run)", self.en["kopf"]); self.assertNotIn("nur gelesen", self.en["kopf"])
      self.assertIn("(nur gelesen)", self.de["kopf"])
      self.assertNotIn("Serien-Nr.", self.en["kopf"])
      self.assertIn("(read only, not run)", self.en["modellinfo"]); self.assertNotIn("nur gelesen", self.en["modellinfo"])

   def test_n5_startgroesse(self):
      """N5: ohne gemerkten Stand größer als 702×292, höchstens 90 % des Schirms (1324×995).
      N5: without a stored state larger than 702×292, at most 90 % of the screen."""
      for e in (self.de, self.en):
         self.assertFalse(e["gemerkt"])
         b, h = e["fenster"]
         self.assertGreater(b, 850, e); self.assertGreater(h, 600, e)
         self.assertLessEqual(b, int(e["schirm"][0] * 0.9)); self.assertLessEqual(h, int(e["schirm"][1] * 0.9))


class Katalog093(unittest.TestCase):
   """Alle neuen Texte haben Englisch ohne deutsche Reste (auch Uhr/Transponder, die der Voltcraft nicht hat).
   all new texts have English without German remnants (also clock/transponder, which the Voltcraft lacks)."""

   def test_englisch(self):
      from pyalc7t import texte as T
      import sprachen_pruefen
      schl = [k for k in T.alle("en") if k.startswith("desktop093.")] if isinstance(T.alle("en"), dict) else []
      self.assertGreaterEqual(len(schl), 13, schl)
      for k in schl:
         w = T.t(k, "en", titel="Storage voltage")
         self.assertFalse(sprachen_pruefen._RE_DEUTSCH.search(w), (k, w))
         self.assertFalse(_rest(w), (k, w))
         self.assertNotEqual(w, T.t(k, "de", titel="Lagerspannung"), k)
      self.assertEqual(T.uebersetzen("Uhr des Geräts …", "en"), "Device clock …")
      self.assertEqual(T.uebersetzen("Lagerspannung", "en"), "Storage voltage")


class Fenster093(unittest.TestCase):
   """N6: kaputter gemerkter Rahmen mit „max“ → nicht klein-maximiert, sondern Startgröße.
   N6: broken stored frame with "max" → not small-maximised but the start size."""

   def test_kaputter_rahmen(self):
      e = _lauf("de", os.path.join(os.environ["HOME"], "b093_kaputt"), "kaputt")
      self.assertFalse(e["gemerkt"])
      self.assertFalse(e["max"])
      self.assertGreater(e["fenster"][0], 700); self.assertGreater(e["fenster"][1], 400)

   def test_rahmen_pruefung(self):
      from PySide6 import QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import fenster as F
      self.assertTrue(F.rahmen_kaputt({"rahmen": [0, -28, -1, -1], "max": True}))
      self.assertTrue(F.rahmen_kaputt({"rahmen": [10, 10, 50, 40]}))
      self.assertFalse(F.rahmen_kaputt({"rahmen": [10, 10, 900, 700]}))
      self.assertFalse(F.rahmen_kaputt({}))

   def test_zustand_holen_ohne_normalgeometrie(self):
      """Maximiertes Fenster mit leerer normalGeometry() merkt die aktuelle Fläche statt [0,-28,-1,-1].
      a maximised window with an empty normalGeometry() stores the current area instead of [0,-28,-1,-1]."""
      from PySide6 import QtWidgets, QtCore
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import fenster as F
      w = QtWidgets.QWidget(); w.resize(800, 600)
      w.isMaximized = lambda: True
      w.normalGeometry = lambda: QtCore.QRect(0, 0, -1, -1)
      z = F.zustand_holen(w)
      self.assertFalse(F.rahmen_kaputt(z), z)
      self.assertEqual(z["rahmen"][2:], [800, 600])


class Voltcraft093(unittest.TestCase):
   """N4 ohne Oberfläche: Name je Treiber nach dem Verbinden. / N4 without UI: name per driver after connecting."""

   def _verbinden(self, schluessel, kennung="h2.08     "):
      from pyalc7t import emulator as E, treiberdatei as TD, treiber_alc8xxx as A8
      b = TD.beschreibung(schluessel)
      emu = E.Alc8xxxEmulator(kennung=kennung, seriennr="WEQ0000001", zeitraffer=60)
      t = A8.Alc8xxxTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
      return t.verbinden(), t

   def test_namen(self):
      v, _ = self._verbinden("voltcraft-alc8500")
      self.assertEqual(v["kennung"], "Voltcraft ALC 8500 Expert")
      v, _ = self._verbinden("robbe-alc8500-2")
      self.assertEqual(v["kennung"], "robbe ALC 8500-2 Expert")
      v, _ = self._verbinden("alc8500-2")
      self.assertEqual(v["kennung"], "ALC 8500-2 Expert")
      # fremder Kennbuchstabe: Name des gemeldeten Geräts + Hinweis / foreign letter: reported device + notice
      v, _ = self._verbinden("voltcraft-alc8500", kennung="i2.08     ")
      self.assertEqual(v["kennung"], "ALC 8000")
      self.assertIn("Kennung i", v["hinweis"])


class Bauform093(unittest.TestCase):
   """N7: Bauform des Etiketts aus dem Akku. / N7: label cell size from the battery."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      from pyalc7t import akkudb as A
      A.DBPFAD = os.path.join(os.environ["HOME"], "bauform093.sqlite")
      if os.path.exists(A.DBPFAD):
         os.remove(A.DBPFAD)
      A._GEPRUEFT.clear()
      with A.db() as c:
         for nr, name, bf in (("B1", "9-V-Block NiMH 8,4 V (7 Zellen) 250 mAh", "9V-Block"),
                              ("B2", "AAA eneloop", "AAA (Micro)"), ("B3", "Baby NiMH", "C (Baby)"),
                              ("B4", "Mono 10 Ah", "D (Mono)"), ("B5", "E-Block alt", ""),
                              ("B6", "Werkzeugakku", "Akkupack"), ("B7", "Irgendwas", ""),
                              ("B8", "Lady", "Lady (N)")):
            v = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,bauform) VALUES(?,3,1,1.0,0.1,0.1,?)",
                          (name, bf)).lastrowid
            c.execute("INSERT INTO akkus(nummer,vorlage_id,datum) VALUES(?,?,'2026-12-27')", (nr, v))

   def test_vorschlag(self):
      from pyalc7t import etiketten_bauform as EB
      erw = {"B1": "9V", "B2": "AAA", "B3": "C", "B4": "D", "B5": "9V", "B6": "Pack", "B7": None, "B8": None}
      self.assertEqual({nr: EB.bauform_vorschlag(nr) for nr in erw}, erw)

   def test_dialog_9v(self):
      """Der Etikettendialog wählt für den 9-V-Block „9 V (E-Block)“ vor (auch mit gespeicherter Einstellung AA).
      the label dialog preselects "9 V (E-Block)" for the 9 V block (also with a stored AA setting)."""
      from pyalc7t import drucken
      from pyalc7t.alcconfig import ALCCONFIG
      from pyalc7t import etiketten_bauform_dialog as D
      ALCCONFIG.put("pyalc7t", "etikett_bauform", json.dumps({"bauform": "AA", "art": "wickel", "medium": "ptouch12"}))
      try:
         with unittest.mock.patch.object(drucken, "drucker_liste", lambda *a, **k: []):
            d = D.BauformDialog(None, ["B1"])
         self.assertEqual(d.bauform.currentData(), "9V")
         d.hide()
         with unittest.mock.patch.object(drucken, "drucker_liste", lambda *a, **k: []):
            d = D.BauformDialog(None, ["B7"])
         self.assertEqual(d.bauform.currentData(), "AA")        # unbekannt → AA / unknown → AA
         d.hide()
      finally:
         ALCCONFIG.put("pyalc7t", "etikett_bauform", "")


class AkkuTabelle093(unittest.TestCase):
   """Akku-Tabelle: Spalten Status/Gesundheit lesbar, auch nach gemerkten (zu schmalen) Spaltenbreiten.
   battery table: status/health columns readable, also after stored (too narrow) column widths."""

   def test_spalten(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      from pyalc7t import akkudb as A
      A.DBPFAD = os.path.join(os.environ["HOME"], "tabelle093.sqlite")
      if os.path.exists(A.DBPFAD):
         os.remove(A.DBPFAD)
      A._GEPRUEFT.clear()
      with A.db() as c:
         v = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,bauform) VALUES("
                       "'9-V-Block NiMH 8,4 V (7 Zellen) 250 mAh',3,7,0.25,0.025,0.025,'9V-Block')").lastrowid
         c.execute("INSERT INTO akkus(nummer,vorlage_id,datum) VALUES('1',?,'2026-12-27')", (v,))
      d = A.AkkusDialog(None)
      d.resize(1180, 560)
      # zu schmal gemerkte Spalten nachstellen / simulate too narrow stored columns
      for c in range(d.tab.columnCount()):
         d.tab.setColumnWidth(c, 30)
      d.show()
      import time
      e = time.monotonic() + 0.8
      while time.monotonic() < e:
         app.processEvents(); time.sleep(0.01)
      fm = d.tab.fontMetrics()
      for c in (5, 9):
         it = d.tab.item(0, c)
         self.assertTrue(it.text())
         self.assertGreaterEqual(d.tab.columnWidth(c), fm.horizontalAdvance(it.text()), (c, it.text()))
         self.assertEqual(it.toolTip(), it.text())
      d.hide()


class Bauskript093(unittest.TestCase):
   """N1: die Kurzprobe in windows/bauen.ps1 lenkt auch USERPROFILE/HOME um und räumt auf.
   N1: the quick check in windows/bauen.ps1 also redirects USERPROFILE/HOME and cleans up."""

   def test_umlenkung(self):
      with open(os.path.join(WURZEL, "windows", "bauen.ps1"), encoding="utf-8-sig") as f:
         s = f.read()
      for v in ("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME", "APPDATA", "LOCALAPPDATA"):
         self.assertRegex(s, r"\$env:%s\s*=" % v, v)
      # nach der Probe wieder hergestellt / restored after the check
      self.assertRegex(s, r"\$env:USERPROFILE\s*=\s*\$alt")
      self.assertIn("Remove-Item", s)


import unittest.mock          # noqa: E402

if __name__ == "__main__":
   unittest.main()
