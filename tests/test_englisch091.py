# -*- coding: utf-8 -*-
# Mac-App 0.9.1: Rest-Englisch – Menüs (auch fertige QAction/QMenu-Objekte, ohne daß ein Menü gezeigt wurde), Kachel
# (Beschriftungen und gezeichnete Texte), Bericht als PDF (Programmsprache bzw. Sprache des Aufrufers) und die
# Mitteilungen der Ladeerinnerung. Deutsch bleibt unverändert. Offscreen, eigenes HOME; jede Sprache läuft in einem
# eigenen Prozeß, weil qt_sprache Qt-Klassen für den ganzen Prozeß umhüllt. Das PDF entsteht nur im Scratch-Ordner
# und wird nie gedruckt; Mitteilungen werden abgefangen (kein osascript).
# Mac app 0.9.1: remaining English – menus (also ready QAction/QMenu objects, without a menu ever being shown), tile
# (labels and painted texts), report as PDF (program language or the caller's language) and the charge reminder
# notifications. German stays unchanged. Offscreen, own HOME; each language runs in its own process because
# qt_sprache wraps Qt classes process-wide. The PDF is only created in the scratch folder and never printed;
# notifications are intercepted (no osascript).
import json, os, re, subprocess, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# deutsche Reste im Englischen (Prüfliste) / German leftovers in English (check list)
_DEUTSCH = re.compile(r"[äöüßÄÖÜ]|\b(der|die|das|und|nicht|noch|seit|mit|für|von|bei|Akku|Akkus|Kanal|Gerät|"
                      r"Kapazität|Laden|Entladen|Laufzeit|gemessen|Nenn|neu|starten|beenden|Gemerkte|Schnittstellen|"
                      r"Bedienungsanleitung|Einrichtung|Verwaltung|Treiber|Erstellt|Seite|Bericht|Lebenslauf|"
                      r"sollte|sollten|Fällige|Ladeerinnerung|Zustand|Verlauf)\b")
APP = "Mathias Akku-Werkzeug"          # Programmname bleibt deutsch / program name stays German


def _rest(text):
   return _DEUTSCH.findall((text or "").replace(APP, ""))


SKRIPT = r'''
import datetime, json, os, sys
sys.path.insert(0, %r)
from PySide6 import QtWidgets, QtGui
app = QtWidgets.QApplication([])
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
sp, tmp = sys.argv[1], sys.argv[2]
ALCCONFIG.put("pyalc7t", "workdir", tmp)
from pyalc7t import texte, qt_sprache
texte.sprache_setzen(sp)
aktiv = qt_sprache.einrichten(app, sp)
from pyalc7t import akkudb as A, gesundheit as GES
A.DBPFAD = os.path.join(tmp, "akkus.sqlite")
A._GEPRUEFT.clear(); A._cache.clear(); GES._cache.clear()
with A.db() as c:
   v = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl) VALUES('E091 AA',3,1,2.0,0.5,0.5)").lastrowid
   c.execute("INSERT INTO akkus(nummer,vorlage_id,datum,haendler,preis) VALUES('E1',?,'2024-01-01','Diehn',4.5)", (v,))
   c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis)
                VALUES('E1',1,'Test','2026-11-01 10:00','2026-11-01 14:00',2.0,1.0,'Akku voll')""")
   c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis)
                VALUES('E1',2,'Entladen/Laden','2026-11-05 10:00','2026-11-05 16:00',2.0,1.1,'Akku voll')""")
erg = dict(aktiv=aktiv)
# 1) Menüs, ohne ein Menü zu zeigen (wie das native Mac-Menü) / menus without showing any (like the native Mac menu)
from pyalc7t import pyalc7tmain
class _Arg: instance = ""
m = pyalc7tmain.cls_alc7t(_Arg())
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
# 2) Kachel: laufende Ladung nachstellen, gezeichnete Texte mitschreiben / tile: simulate a running charge
gemalt = []
_dt = QtGui.QPainter.drawText
def _mal(self, *a):
   gemalt.extend(x for x in a if isinstance(x, str))
   return _dt(self, *a)
QtGui.QPainter.drawText = _mal
kan = sorted(m.kanaele.values(), key=lambda k: k.schluessel)[0]
kw = kan.kwidget
kan.status = STAT_ENABLED; kan.KanStatus = KSTAT_AKTIV; kan.IRichtg = STRR_LADEN; kan.Aufz = True
kan.TStart = datetime.datetime.now() - datetime.timedelta(hours=1); kan.DeltaTime = datetime.timedelta(seconds=3725)
kan.CNenn = 2.0; kan.CLad = 0.5; kan.UMess = 1.3; kan.IMess = 0.5; kan.Progr = PROG_LADEN
kw.refresh()
kw.balken.setze(1.0, 2.0, 1.8, "#888")
kw.resize(400, 900); kw.balken.resize(380, 34); kw.kurve.resize(380, 112)
kw.balken.grab(); kw.kurve.grab()
erg["kachel"] = [w.text() for w in kw.findChildren(QtWidgets.QLabel)] + [b.text() for b in kw.findChildren(QtWidgets.QPushButton)]
erg["kachel_gemalt"] = list(gemalt)
# 3) Bericht als PDF (Programmsprache) und HTML in der Gegensprache (API) / report (program language), HTML other lang
from pyalc7t import bericht
del gemalt[:]
pfad, seiten = bericht.erzeugen(["E1"], os.path.join(tmp, "bericht.pdf"))
erg["pdf"] = dict(seiten=seiten, groesse=os.path.getsize(pfad), fuss=list(gemalt))
erg["html"] = bericht.bericht_html(["E1"])[0]
erg["html_api"] = bericht.bericht_html(["E1"], sprache="de" if sp == "en" else "en")[0]
QtGui.QPainter.drawText = _dt
# 4) Mitteilungen der Ladeerinnerung abfangen / intercept the charge reminder notifications
from pyalc7t import kachel, erinnerung as ERI, meldungen
mitt, meld = [], []
kachel.mitteilung = lambda titel, text, art="info": mitt.append([titel, text])
meldungen.melden = lambda art, text, **k: meld.append([text, k.get("text_en")])
ERI.einschalten(True)
spaet = datetime.datetime(2031, 6, 1, 12, 0)
erg["faellig"] = ERI.pruefen(True, spaet)
ERI.pruefen_aufgaben(True, spaet)
erg["mitteilungen"], erg["meldungen"] = mitt, meld
# das Hauptfenster lenkt stdout um – Ergebnis als Datei / the main window redirects stdout – result as a file
with open(os.path.join(tmp, "ergebnis.json"), "w", encoding="utf-8") as f:
   json.dump(erg, f)
os._exit(0)
'''


def _lauf(sprache, home):
   os.makedirs(home, exist_ok=True)
   tmp = os.path.join(home, "arbeit")
   os.makedirs(tmp, exist_ok=True)
   if os.path.exists(os.path.join(tmp, "ergebnis.json")):
      os.remove(os.path.join(tmp, "ergebnis.json"))
   env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen")
   env.pop("AKKUWERKZEUG_OHNE_QT", None)
   r = subprocess.run([sys.executable, "-c", SKRIPT % os.path.join(WURZEL, "src"), sprache, tmp], env=env,
                      capture_output=True, text=True, timeout=300)
   datei = os.path.join(tmp, "ergebnis.json")
   if not os.path.isfile(datei):
      raise AssertionError("kein Ergebnis / no result:\n" + r.stdout[-2000:] + r.stderr[-3000:])
   with open(datei, encoding="utf-8") as f:
      return json.load(f)


def _sichtbar(html):
   """Sichtbarer Text eines HTML-Stücks. / visible text of an HTML snippet."""
   return re.sub(r"<[^>]+>", " ", html)


class Englisch091(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      basis = os.environ["HOME"]
      cls.en = _lauf("en", os.path.join(basis, "e091_en"))
      cls.de = _lauf("de", os.path.join(basis, "e091_de"))

   def test_menues_englisch(self):
      self.assertTrue(self.en["aktiv"])
      reste = [(t, _rest(t)) for t in self.en["menue"] if _rest(t)]
      self.assertEqual(reste, [])
      for t in ("File > Remembered chargers …", "File > Interfaces (HTTP, MQTT, Home Assistant, AGFEO) …",
                "File > Restart " + APP, "File > Quit " + APP, "Help > User manual (PDF, German)"):
         self.assertIn(t, self.en["menue"])
      self.assertIn("Batteries", self.en["menue"])

   def test_menues_deutsch_unveraendert(self):
      self.assertFalse(self.de["aktiv"])
      for t in ("Datei > Gemerkte Ladegeräte …", "Datei > Schnittstellen (HTTP, MQTT, Home Assistant, AGFEO) …",
                "Datei > %s neu starten" % APP, "Hilfe > Bedienungsanleitung (PDF)"):
         self.assertIn(t, self.de["menue"])
      self.assertIn("Akkus", self.de["menue"])

   def test_kachel(self):
      self.assertIn("Runtime 1:02:05", self.en["kachel"])
      # Mac-App 0.9.2: Kachelwerte im Englischen mit Dezimalpunkt / tile values in English with decimal point
      self.assertTrue(any(t.startswith("charged 0.50 Ah") for t in self.en["kachel"]), self.en["kachel"])
      self.assertEqual([t for t in self.en["kachel"] if _rest(t)], [])
      self.assertIn("measured", self.en["kachel_gemalt"])
      self.assertIn("Nom.", self.en["kachel_gemalt"])
      self.assertIn("no curve yet", self.en["kachel_gemalt"])
      self.assertEqual([t for t in self.en["kachel_gemalt"] if _rest(t)], [])
      self.assertIn("Laufzeit 1:02:05", self.de["kachel"])
      self.assertIn("gemessen", self.de["kachel_gemalt"])
      self.assertIn("noch keine Kurve", self.de["kachel_gemalt"])

   def test_bericht_pdf(self):
      for r in (self.en, self.de):
         self.assertGreaterEqual(r["pdf"]["seiten"], 1)
         self.assertGreater(r["pdf"]["groesse"], 1000)
      self.assertIn("Page 1 of %d" % self.en["pdf"]["seiten"], self.en["pdf"]["fuss"])
      self.assertTrue(any(t.startswith("Created on ") for t in self.en["pdf"]["fuss"]))
      self.assertIn("Seite 1 von %d" % self.de["pdf"]["seiten"], self.de["pdf"]["fuss"])
      h = _sichtbar(self.en["html"])
      for t in ("Battery report", "Battery E1", "Basic data", "Life cycle", "Latest measurements", "Created on"):
         self.assertIn(t, h)
      self.assertEqual(_rest(h), [], h)
      d = _sichtbar(self.de["html"])
      for t in ("Akkubericht", "Akku E1", "Stammdaten", "Lebenslauf", "Letzte Messungen", "Erstellt am", "Entladen/Laden"):
         self.assertIn(t, d)

   def test_bericht_sprache_des_aufrufers(self):
      # Programm englisch, API-Aufruf deutsch und umgekehrt / program English, API call German and vice versa
      self.assertIn("Akkubericht", _sichtbar(self.en["html_api"]))
      api_en = _sichtbar(self.de["html_api"])
      self.assertIn("Battery report", api_en)
      self.assertEqual(_rest(api_en), [], api_en)

   def test_mitteilungen_ladeerinnerung(self):
      self.assertEqual(self.en["faellig"], ["E1"])
      titel, text = self.en["mitteilungen"][0]
      self.assertEqual(titel, "Charge reminder")
      self.assertEqual(text, "Battery E1 should be charged.")
      for t, x in self.en["mitteilungen"]:
         self.assertEqual(_rest(t) + _rest(x), [], (t, x))
      # Zustellung immer deutsch + fertiges Englisch / delivery always German + ready English
      self.assertEqual(self.en["meldungen"][0], ["Akku E1 sollte geladen werden.", "Battery E1 should be charged."])
      self.assertEqual(self.de["mitteilungen"][0], ["Ladeerinnerung", "Akku E1 sollte geladen werden."])
      if len(self.de["mitteilungen"]) > 1:
         self.assertEqual(self.de["mitteilungen"][1][0], "Fällige Akku-Aufgaben")
         self.assertEqual(self.en["mitteilungen"][1][0], "Due battery tasks")
         self.assertTrue(self.en["meldungen"][1][1].startswith("Due battery tasks: "))

   def test_katalog(self):
      from pyalc7t import texte as T
      T.neu_laden()
      self.assertEqual(T.pruefen(nur_keyed=False), [])
      self.assertEqual(T.t("nachtrag091.akku_nr", "en", nr="7"), "Battery 7")
      self.assertEqual(T.t("nachtrag091.akku_nr", "de", nr="7"), "Akku 7")


if __name__ == "__main__":
   unittest.main()
