# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Befunde des Windows-Tests 0.9.1 – Kacheln bei kleinen Fenstern (1280×800, 1366×768, 1324×995) ohne
# gequetschte oder überlappende Werte-Tabelle (Rollbereich, schmale Anordnung), Einstellungsdialog mit vollständigem
# Modell-Hinweis, Spalten der „Gemerkten Ladegeräte“ breit genug, englische Fenstertitel/Statuszeile und
# unbeschnittene englische Beschriftungen. Offscreen mit eigenem Bildschirm (configfile), eigenes HOME; jede Sprache
# in einem eigenen Prozeß (qt_sprache umhüllt Qt-Klassen prozeßweit). Kein Gerät, keine Schnittstelle.
# Mac app 0.9.2: findings of the Windows test 0.9.1 – tiles in small windows without a squeezed or overlapping value
# table (scroll area, narrow layout), settings dialog with the complete model note, columns of the remembered
# chargers wide enough, English window titles/status bar and uncut English labels. Offscreen with an own screen
# (configfile), own HOME; each language in its own process. No device, no port.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json, os, subprocess, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

GROESSEN = ((1280, 800), (1366, 768), (1324, 995))

SKRIPT = r'''
import json, os, sys, time
sys.path.insert(0, %r)
from PySide6 import QtWidgets, QtCore
app = QtWidgets.QApplication([])
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
sp, tmp = sys.argv[1], sys.argv[2]
ALCCONFIG.put("pyalc7t", "workdir", tmp); ALCCONFIG.put("pyalc7t", "position", [0, 0])
from pyalc7t import texte, qt_sprache
texte.sprache_setzen(sp)
qt_sprache.einrichten(app, sp)
for n in ("critical", "warning", "information"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
def pumpen(s):
   e = time.monotonic() + s
   while time.monotonic() < e:
      app.processEvents(); time.sleep(0.01)
from pyalc7t import pyalc7tmain
class _Arg: instance = ""
m = pyalc7tmain.cls_alc7t(_Arg())
pumpen(0.5)
for tl in app.topLevelWidgets():
   if tl.isVisible() and tl is not m.ui:
      tl.hide()
erg = dict(groessen={}, status=m.ui.statusbar.currentMessage())
def pruefen(kw):
   p = []
   labs = [l for l in kw.findChildren(QtWidgets.QLabel) if l.isVisible() and l.text() and "<" not in l.text()]
   for l in labs:
      fm = l.fontMetrics()
      if l.height() < fm.height() - 1:
         p.append("hoch %%r %%d<%%d" %% (l.text(), l.height(), fm.height()))
      if not l.wordWrap() and fm.horizontalAdvance(l.text()) > l.width() + 1:
         p.append("breit %%r %%d>%%d" %% (l.text(), fm.horizontalAdvance(l.text()), l.width()))
   r = [(l.text(), QtCore.QRect(l.mapTo(kw, QtCore.QPoint(0, 0)), l.size())) for l in labs]
   for i in range(len(r)):
      for j in range(i + 1, len(r)):
         if r[i][1].intersects(r[j][1]):
            p.append("ueberlapp %%r / %%r" %% (r[i][0], r[j][0]))
   return p
for bw, bh in %r:
   m.ui.resize(bw, bh); pumpen(0.4)
   probleme = []
   for k in m.kanaele.values():
      probleme += pruefen(k.kwidget)
   erg["groessen"]["%%dx%%d" %% (bw, bh)] = dict(probleme=probleme[:10], schmal=[k.kwidget._schmal for k in m.kanaele.values()])
erg["namen"] = [l.text() for l in m.kanaele[sorted(m.kanaele)[0]].kwidget._nl]
# Einstellungsdialog / settings dialog
from pyalc7t.alcwidgets import cls_AlcConfigWindow
d = cls_AlcConfigWindow(m)
d.show(); pumpen(0.3)
d._geraet_neu(); d._modellinfo(); pumpen(0.4)
lm = d.lblmodell; tab = d.tab_geraete
erg["einst"] = dict(titel=d.windowTitle(), text=lm.text(), hoehe=lm.height(), noetig=lm.heightForWidth(lm.width()),
                    lbl_oben=lm.mapTo(d, QtCore.QPoint(0, 0)).y(), tab_unten=tab.mapTo(d, QtCore.QPoint(0, tab.height())).y(),
                    groesse=[d.width(), d.height()], schirm=[d.screen().availableGeometry().width(), d.screen().availableGeometry().height()])
d.hide()
# Gemerkte Ladegeräte / remembered chargers
from pyalc7t.geraetemerker_dialog import GeraeteListe
gl = GeraeteListe(m, m.ui); gl.show(); pumpen(0.4)
t = gl.tab; zu = []
for c in range(t.columnCount()):
   h = t.horizontalHeaderItem(c).text()
   if t.horizontalHeader().fontMetrics().horizontalAdvance(h) + 8 > t.columnWidth(c):
      zu.append(h)
   for r in range(t.rowCount()):
      it = t.item(r, c)
      if it and t.fontMetrics().horizontalAdvance(it.text()) + 8 > t.columnWidth(c):
         zu.append(it.text())
erg["gemerkt"] = dict(zu_schmal=zu, zeilen=t.rowCount(), titel=gl.windowTitle())
gl.hide()
erg["hilfe_titel"] = texte.uebersetzen(APP_NAME + " – Hilfe")
with open(os.path.join(tmp, "ergebnis.json"), "w", encoding="utf-8") as f:
   json.dump(erg, f)
os._exit(0)
'''


def _lauf(sprache, home):
   os.makedirs(home, exist_ok=True)
   tmp = os.path.join(home, "arbeit")
   os.makedirs(tmp, exist_ok=True)
   datei = os.path.join(tmp, "ergebnis.json")
   if os.path.exists(datei):
      os.remove(datei)
   schirm = os.path.join(home, "schirm.json")
   with open(schirm, "w") as f:
      json.dump({"screens": [{"name": "s1", "x": 0, "y": 0, "width": 1366, "height": 995, "logicalDpi": 96,
                              "logicalBaseDpi": 96, "dpr": 1}]}, f)
   env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen:configfile=" + schirm)
   env.pop("AKKUWERKZEUG_OHNE_QT", None)
   r = subprocess.run([sys.executable, "-c", SKRIPT % (os.path.join(WURZEL, "src"), GROESSEN), sprache, tmp], env=env,
                      capture_output=True, text=True, timeout=300)
   if not os.path.isfile(datei):
      raise AssertionError("kein Ergebnis / no result:\n" + r.stdout[-2000:] + r.stderr[-3000:])
   with open(datei, encoding="utf-8") as f:
      return json.load(f)


class Oberflaeche092(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      basis = os.environ["HOME"]
      cls.de = _lauf("de", os.path.join(basis, "o092_de"))
      cls.en = _lauf("en", os.path.join(basis, "o092_en"))

   def test_kacheln_nicht_gequetscht(self):
      """Befund 2: keine zu niedrige, abgeschnittene oder überlappende Beschriftung in den Kacheln.
      finding 2: no too low, cut or overlapping label on the tiles."""
      for sp, e in (("de", self.de), ("en", self.en)):
         for g, w in e["groessen"].items():
            self.assertEqual(w["probleme"], [], "%s %s" % (sp, g))

   def test_englische_namen_vollstaendig(self):
      """Befund 4: englische Beschriftungen in voller Länge. / finding 4: English labels at full length."""
      self.assertIn("Nominal capacity", self.en["namen"])
      self.assertIn("Discharge current", self.en["namen"])
      self.assertIn("Nennkapazität", self.de["namen"])

   def test_titel_und_statuszeile_englisch(self):
      """Befund 4: Fenstertitel und Statuszeile je Sprache; der Programmname bleibt deutsch.
      finding 4: window titles and status bar per language; the program name stays German."""
      self.assertEqual(self.en["einst"]["titel"], "Mathias Akku-Werkzeug – Settings")
      self.assertEqual(self.de["einst"]["titel"], "Mathias Akku-Werkzeug – Einstellungen")
      self.assertEqual(self.en["hilfe_titel"], "Mathias Akku-Werkzeug – Help")
      self.assertEqual(self.de["hilfe_titel"], "Mathias Akku-Werkzeug – Hilfe")
      self.assertNotIn("Schnittstelle", self.en["status"])
      self.assertIn("no interface set", self.en["status"])
      self.assertIn("keine Schnittstelle eingestellt", self.de["status"])
      self.assertEqual(self.en["gemerkt"]["titel"], "Remembered chargers")

   def test_einstellungen_hinweis_ganz(self):
      """Befund 3: Modell-Hinweis so hoch wie sein Text, unter der Tabelle, Dialog paßt auf den Schirm.
      finding 3: model note as high as its text, below the table, dialog fits the screen."""
      for sp, e in (("de", self.de), ("en", self.en)):
         ei = e["einst"]
         self.assertGreaterEqual(ei["hoehe"], ei["noetig"], sp)
         self.assertGreaterEqual(ei["lbl_oben"], ei["tab_unten"], sp)
         self.assertLessEqual(ei["groesse"][1], ei["schirm"][1], sp)
         self.assertLessEqual(ei["groesse"][0], ei["schirm"][0], sp)
      self.assertIn("channels", self.en["einst"]["text"])

   def test_gemerkte_spalten_breit_genug(self):
      """Befund 5: Spalten der gemerkten Ladegeräte nach Inhalt und Überschrift. / columns fit content and header."""
      for sp, e in (("de", self.de), ("en", self.en)):
         self.assertEqual(e["gemerkt"]["zu_schmal"], [], sp)


if __name__ == "__main__":
   unittest.main()
