# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Befunde des Windows-Tests 0.9.3 (VM-Zwilling) und Nachtests auf dem Mac:
#   B2  englische Oberfläche: Titel von Meldungsfenstern (QMessageBox hat ein eigenes setWindowTitle), „Serien-Nr.“
#       im Fenster „Neues Ladegerät“, weitere deutsche Reste (Meßwertfenster, Paarung, Energie-Summe, Intervalle);
#       alle QDialog-Klassen, die sich ohne Sonderargumente öffnen lassen, werden auf Englisch nach Resten im Titel
#       abgesucht.
#   B3  Akku-Tabelle bei 944 px: Status, Gesundheit und Akkutyp ungekürzt, mit Zuschlag für den Randstrich des
#       Windows-11-Stils.
#   Mitteilungen: „Probe-Mitteilung“ nur einmal (fester tag, „erlauben“ zeigt die Probe nur beim ersten Einschalten),
#       im echten Webseiten-Skript mit jsc und nachgebildeter Notification-API.
#   Ampel der Einfach-Seite: echter Start über HTTP am Emulator ALC 7000 (aus → 403 mit Hinweis, an → „laeuft“).
#   Adreßliste: „kopieren“ (Zwischenablage offscreen) und „im Browser öffnen“ (nachgebildet) auf Englisch und mit HTTPS.
# Eigenes HOME, offscreen, Emulator nur über Pseudo-Terminal, HTTP nur 127.0.0.1 auf freiem Port, nichts geöffnet.
# Mac app 0.9.3: findings of the Windows test 0.9.3 and retests on the Mac (English titles, battery table at 944 px,
# test notification once, simple page light with a real start via HTTP, address list buttons).
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json, os, re, shutil, subprocess, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
SRC = os.path.join(WURZEL, "src")
sys.path.insert(0, SRC)
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"

_DEUTSCH = re.compile(r"[äöüßÄÖÜ]|\b(der|die|das|und|nicht|noch|seit|mit|für|von|bei|Akku|Akkus|Kanal|Gerät|"
                      r"Geräte|Kapazität|Laden|Entladen|Neues|Ladegerät|Messwerte|Serien-Nr|Gruppe|Vorgänge|"
                      r"Gesamt|Standard|Zellchemie|Kapazitätstest)\b")
APP = "Mathias Akku-Werkzeug"

EN_SKRIPT = r'''
import json, os, sys, inspect, importlib, pkgutil
sys.path.insert(0, %r)
from PySide6 import QtWidgets, QtCore, QtGui
app = QtWidgets.QApplication([])
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
ALCCONFIG.put("pyalc7t", "workdir", os.environ["HOME"]); ALCCONFIG.save()
from pyalc7t import texte, qt_sprache
texte.sprache_setzen("en"); qt_sprache.einrichten(app, "en")
QtWidgets.QDialog.exec = lambda self, *a: 0
for n in ("critical", "warning", "information", "question"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: QtWidgets.QMessageBox.No))
for n in ("getOpenFileName", "getSaveFileName", "getOpenFileNames"):
   setattr(QtWidgets.QFileDialog, n, staticmethod(lambda *a, **k: ("", "")))
QtWidgets.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
QtGui.QDesktopServices.openUrl = staticmethod(lambda *a: True)
from pyalc7t import plattform
plattform.oeffnen = lambda *a, **k: None
erg = {}
# B2: Titel eines Meldungsfensters / message box title
b = QtWidgets.QMessageBox(); b.setWindowTitle("Neues Ladegerät"); erg["box_titel"] = b.windowTitle()
# macOS ignoriert den Titel von Meldungsfenstern (leer); geprüft wird dann, daß setWindowTitle umhüllt ist
# macOS ignores message box titles (empty); then check that setWindowTitle is wrapped
erg["box_umhuellt"] = bool(getattr(QtWidgets.QMessageBox.setWindowTitle, "_uebersetzt", False))
erg["box_en"] = texte.en("Neues Ladegerät")
from pyalc7t import geraetemerker_dialog as GD
class G: version = "FW h2.08, Serien-Nr. VC00000001"
G.version_anzeige = __import__("pyalc7t.geraet", fromlist=["x"]).Geraet.version_anzeige
erg["version"] = GD._version(G())
# weitere Reste / further remnants
from pyalc7t import erinnerung as ERI
d = ERI.IntervalleDialog(None, vorlage_id=None)
erg["intervalle"] = [l.text() for l in d.findChildren(QtWidgets.QLabel)]
l = QtWidgets.QLabel(); l.setText("%%d Akkus mit gemessener Kapazität, %%d Gruppe(n) gefunden." %% (3, 1)); erg["paarung"] = l.text()
l.setText("<b>Gesamt:</b> %%d Vorgänge · geladen %%s Wh · aus dem Netz %%s kWh · entladen %%s Wh · <b>%%s €</b>%%s"
          %% (0, "0,0", "0,000", "0,0", "0,00", "")); erg["energie"] = l.text()
w = QtWidgets.QDialog(); w.setWindowTitle("Messwerte Kanal " + str(2)); erg["messwerte"] = w.windowTitle()
# alle QDialog-Klassen ohne Sonderargumente: Titel / all QDialog classes without special arguments: titles
pkg = importlib.import_module("pyalc7t")
titel = {}
for mi in pkgutil.iter_modules(pkg.__path__):
   if mi.name in ("emulator", "emulator_skyrc", "dienst", "pyalc7tmain"):
      continue
   try:
      mod = importlib.import_module("pyalc7t." + mi.name)
   except Exception:
      continue
   for n, c in inspect.getmembers(mod, inspect.isclass):
      if c.__module__ != mod.__name__ or not issubclass(c, QtWidgets.QDialog):
         continue
      for args in ((None,), ()):
         try:
            x = c(*args)
         except Exception:
            continue
         titel[mi.name + "." + n] = x.windowTitle()
         x.deleteLater()
         break
erg["titel"] = titel
with open(os.path.join(os.environ["HOME"], "en.json"), "w", encoding="utf-8") as f:
   json.dump(erg, f, ensure_ascii=False)
os._exit(0)
'''


def _en_lauf():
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
      return json.load(f)


class B2_Englisch(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      cls.erg = _en_lauf()

   def test_meldungsfenster_titel_und_seriennummer(self):
      self.assertTrue(self.erg["box_umhuellt"])
      self.assertEqual(self.erg["box_en"], "New charger")
      if self.erg["box_titel"]:                       # Windows/Linux zeigen den Titel / show the title
         self.assertEqual(self.erg["box_titel"], "New charger")
      self.assertIn("serial no. VC00000001", self.erg["version"])
      self.assertNotIn("Serien-Nr.", self.erg["version"])

   def test_weitere_reste(self):
      self.assertEqual(self.erg["paarung"], "3 batteries with measured capacity, 1 group(s) found.")
      self.assertTrue(self.erg["energie"].startswith("<b>Total:</b> 0 processes"), self.erg["energie"])
      self.assertEqual(self.erg["messwerte"], "Readings channel 2")
      kopf = self.erg["intervalle"][0]
      self.assertIn("cell chemistry default", kopf)
      self.assertIn("Capacity test:", self.erg["intervalle"])

   def test_alle_dialogtitel_englisch(self):
      self.assertGreater(len(self.erg["titel"]), 20)
      reste = {k: v for k, v in self.erg["titel"].items() if v and _DEUTSCH.search(v.replace(APP, ""))}
      self.assertEqual(reste, {})


class B3_Tabelle(unittest.TestCase):
   def test_spalten_bei_944_px_ungekuerzt(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      except Exception:
         pass
      from pyalc7t import akku_anlegen as AN, akkudb
      vid = AN.typ_anlegen(dict(name="9-V-Block NiMH 8,4 V (7 Zellen) 250 mAh", akkutyp=3, zellen=7, cnenn=0.25,
                                bauform="9 V (E-Block)", flachkopf=True))["id"]
      AN.akku_anlegen(dict(vorlage_id=vid, nummer="1"))
      d = akkudb.AkkusDialog(None)
      d.resize(944, 560); d.show()
      for _ in range(30):
         app.processEvents()
      d._spalten_mindestens()
      t = d.tab
      t.selectRow(0)
      fm = t.fontMetrics()
      self.assertGreaterEqual(d._spalten_reserve(), 16)
      for c in (3, 5, 9):
         it = t.item(0, c)
         self.assertTrue(it.text(), c)
         # Text + Innenabstand + Zuschlag passen in die Spalte (kein „…“) / text + padding + allowance fit
         self.assertGreaterEqual(t.columnWidth(c), fm.horizontalAdvance(it.text()) + 16, (c, it.text(), t.columnWidth(c)))
      self.assertIn("in Gebrauch", t.item(0, 5).text())
      d.close()


class Mitteilungen(unittest.TestCase):
   def test_probe_nur_einmal(self):
      if not os.path.exists(JSC):
         self.skipTest("jsc fehlt / jsc missing")
      from pyalc7t import webseiten as W
      js = r"""
var gezeigt = [], speicher = {};
var window = {isSecureContext: true, focus: function(){}};
var localStorage = {getItem: function(k){ return k in speicher ? speicher[k] : null; },
                    setItem: function(k, v){ speicher[k] = String(v); }, removeItem: function(k){ delete speicher[k]; }};
function Notification(titel, o){ gezeigt.push({titel: titel, tag: o.tag, renotify: o.renotify}); }
Notification.permission = "granted";
Notification.requestPermission = async function(){ return "granted"; };
window.Notification = Notification;
var document = {getElementById: function(){ return null; }, querySelectorAll: function(){ return []; }};
function setInterval(){ return 1; } function setTimeout(){ return 1; } function clearInterval(){}
function t(k){ return k; } function schluessel(){ return "x"; } async function api(){ throw new Error("kein Netz"); }
function zeige(){} function esc(s){ return s; } function datum(s){ return s; }
""" + W.MITTEILUNGEN_JS.replace('("Notification" in window)', '(typeof Notification !== "undefined")') + "\n" + \
         W.B10_JS.replace('("Notification" in window)', '(typeof Notification !== "undefined")') + r"""
async function lauf(){
  await mittErlauben();                // erstes Einschalten → eine Probe / first switch-on → one test
  await mittErlauben();                // noch einmal → keine weitere / again → none
  mittProbe();                         // Probe-Knopf → ersetzt (gleicher tag) / test button → replaces (same tag)
  print(JSON.stringify(gezeigt));
}
lauf();
"""
      tmp = tempfile.mkdtemp(dir=os.environ["HOME"])
      p = os.path.join(tmp, "mitt.js")
      with open(p, "w", encoding="utf-8") as f:
         f.write(js)
      r = subprocess.run([JSC, p], capture_output=True, text=True, timeout=60)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
      gezeigt = json.loads(r.stdout.strip().splitlines()[-1])
      self.assertEqual(len(gezeigt), 2, gezeigt)
      self.assertEqual({g["tag"] for g in gezeigt}, {"akku-probe"})      # im System genau eine / one in the system
      self.assertTrue(all(g["renotify"] for g in gezeigt))

   def test_ereignis_tag_je_kennung(self):
      from pyalc7t import webseiten as W
      self.assertIn('tag || ("akku-" + lauf + "-" + e.id)', W.MITTEILUNGEN_JS)


class Ampel(unittest.TestCase):
   def test_start_ueber_http_ampel_laeuft(self):
      home = tempfile.mkdtemp(dir=os.environ["HOME"])
      env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen", PYTHONPATH=SRC)
      p = subprocess.run([sys.executable, "-u", os.path.join(HIER, "hilfe_ampel093.py")], env=env,
                         capture_output=True, text=True, timeout=240)
      zeile = [z for z in p.stdout.splitlines() if z.startswith("ERGEBNIS ")]
      self.assertTrue(zeile, p.stdout[-2000:] + p.stderr[-2000:])
      e = json.loads(zeile[0][9:])
      self.assertEqual(e["stand_vorher"][0], "frei")
      self.assertIn("ausgeschaltet", e["steuern_hinweis"])
      self.assertEqual(e["start_aus"][0], 403)
      self.assertEqual(e["start_an"][0], 200, e)
      k = e["stand_nachher"][e["kanal"] - 1]
      self.assertEqual(k[1], "laeuft", e)
      self.assertTrue(k[2].startswith("Läuft"), k)


class Adressliste(unittest.TestCase):
   def test_kopieren_und_oeffnen_mit_https(self):
      from PySide6 import QtGui, QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import schnittstellendialog as SD

      class Schn(object):
         verwaltung = None
         def text(self): return "aus"
         def starten(self, c): return []

      class Alc(object):
         schnittstellen = Schn(); geraete = []; kanaele = {}
      geoeffnet = []
      alt = QtGui.QDesktopServices.openUrl
      QtGui.QDesktopServices.openUrl = staticmethod(lambda u: geoeffnet.append(u.toString()))
      self.addCleanup(lambda: setattr(QtGui.QDesktopServices, "openUrl", staticmethod(alt)))
      d = SD.SchnittstellenDialog(Alc())
      d.cfg["http"].update(an=True, heimnetz=True, port=8657, https=True, https_port=8658)
      d._adressen_zeigen(["192.168.102.128"])
      self.assertEqual(d.adressen[0], "https://192.168.102.128:8658/")
      self.assertEqual(geoeffnet, [])
      d.adressknoepfe("adr_oeffnen")[0].click()
      self.assertEqual(geoeffnet, ["https://192.168.102.128:8658/"])
      d.adressknoepfe("adr_kopieren")[0].click()
      self.assertEqual(QtWidgets.QApplication.clipboard().text(), "https://192.168.102.128:8658/")
      d.close()


if __name__ == "__main__":
   unittest.main()
