# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (siebter Windows-Test):
#   1. Dateidialoge englisch: Titel und Dateifilter aller QFileDialog-Aufrufe (statisch, Konstruktor in
#      speichern.dialog, setNameFilter(s)) – vorher blieb „Meßdateien“ in der Auswertung deutsch.
#   2. Fenstertitel vorn groß: „charging pilot“ (Fachwortliste klein) → „Charging pilot“, auch hinter „Programmname – “.
#   3. Auswertung „Datei hinzufügen …“: der neue Lauf wird sofort mitgezeichnet (vorher erst nach dem Abwählen des
#      anderen – addItem mit schon gesetztem Häkchen löst kein itemChanged aus).
# 0.9.3 (seventh Windows test): file dialogs in English, window titles capitalised, analysis redraws after "Add file".
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import ast, os, re, shutil, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "..", "src")
sys.path.insert(0, SRC)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtWidgets    # noqa: E402
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from pyalc7t.alccore import *            # noqa: E402,F401
from pyalc7t import texte as T, qt_sprache as QS   # noqa: E402

AMW = os.path.join(HIER, "daten", "alt_kanal2.amw")
_DEUTSCH = re.compile(r"[äöüßÄÖÜ]|\b(Datei|Dateien|Alle|wählen|exportieren|importieren|sichern|laden|Meß\w*|"
                      r"Zertifikat|Kanalkonfiguration|Akkuvorlagen|Treibertest|Ordner|speichern|Diagramm|Lauf|als|Etiketten?|Bericht)\b")


def _dialogtexte():
   """Titel und Filter aller QFileDialog-Aufrufe im Quelltext (AST): [(Datei, Art, Text)]. / all captions and filters."""
   namen = {"getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"}
   erg = []
   ordner = os.path.join(SRC, "pyalc7t")
   for f in sorted(os.listdir(ordner)):
      if not f.endswith(".py"):
         continue
      with open(os.path.join(ordner, f), encoding="utf-8") as q:
         baum = ast.parse(q.read())
      for n in ast.walk(baum):
         if isinstance(n, ast.Call) and isinstance(n.func, (ast.Attribute, ast.Name)):
            a = n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
            if a in namen or a in ("speichern_unter", "dialog"):
               for i, art in ((1, "titel"), (3, "filter")):
                  if i < len(n.args):
                     w = _wert(n.args[i])
                     if w is not None:
                        erg.append((f, art, w))
            if a in ("setNameFilters", "setNameFilter"):
               for c in ast.walk(n):
                  w = _wert(c) if isinstance(c, ast.Call) else None
                  if w is None and isinstance(c, ast.Constant) and isinstance(c.value, str):
                     w = c.value
                  if w is not None:
                     erg.append((f, "filter", w))
         # Filter in Variablen/Wörterbüchern / filters kept in variables or dicts
         if isinstance(n, ast.Constant) and isinstance(n.value, str) and "\n" not in n.value \
               and re.search(r"^[^(]{1,60} \(\*[^)]*\)", n.value):
            erg.append((f, "filter", n.value))
   # Mac-App 0.9.3.1: Filter stehen jetzt im Katalog (deutscher Wert) / filters now live in the catalogue (German value)
   for k, v in sorted(T.roh("de").items()):
      if isinstance(v, str) and "\n" not in v and re.search(r"^[^(]{1,60} \(\*[^)]*\)", v):
         erg.append(("katalog:" + k, "filter", v))
   return erg


_KATALOG = {"t", "_t", "tt", "KText"}


def _wert(knoten):
   """Zeichenkette eines Arguments: Literal oder deutscher Katalogwert von t("schluessel")/KText("schluessel").
   string of an argument: literal or German catalogue value of t("key")/KText("key") (Mac-App 0.9.3.1)."""
   if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
      return knoten.value
   if isinstance(knoten, ast.Call) and knoten.args and isinstance(knoten.args[0], ast.Constant) \
         and isinstance(knoten.args[0].value, str):
      f = knoten.func.attr if isinstance(knoten.func, ast.Attribute) else getattr(knoten.func, "id", "")
      if f in _KATALOG and T.hat(knoten.args[0].value):
         return T.t(knoten.args[0].value, "de")
   return None


class _En(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      cls.alt = T.sprache()
      T.sprache_setzen("en")
      QS.einrichten(APP, "en")

   @classmethod
   def tearDownClass(cls):
      T.sprache_setzen(cls.alt)


class A_Dateidialoge(_En):
   def test_alle_titel_und_filter_englisch(self):
      texte = _dialogtexte()
      self.assertGreater(len(texte), 25)
      reste = []
      for f, art, t in texte:
         w = QS._titel(t) if art == "titel" else QS._filter(t)
         if _DEUTSCH.search(w.replace("%s", "")):
            reste.append((f, art, t, w))
      self.assertEqual(reste, [])

   def test_auswertung_meszdateien(self):
      self.assertEqual(QS._filter("Meßdateien (*.amw);;Alle Dateien (*)"), "Measurement files (*.amw);;All files (*)")
      self.assertEqual(QS._titel("Meßdateien wählen"), "Choose measurement files")
      self.assertEqual(QS._titel("Meßdateien"), "Measurement files")

   def test_statischer_aufruf_uebersetzt(self):
      # das Original wird ersetzt und muß die übersetzten Argumente bekommen / the original receives translated args
      gesehen = []
      orig = QS._huelle_statisch
      class K(object):
         @staticmethod
         def getOpenFileNames(*a, **k):
            gesehen.append((a, k)); return ([], "")
      orig(K, "getOpenFileNames", 1, 3, wandler={1: QS._titel, 3: QS._filter}, namen={"caption": 1, "filter": 3})
      K.getOpenFileNames(None, "Meßdateien wählen", "/", "Meßdateien (*.amw);;Alle Dateien (*)")
      K.getOpenFileNames(None, caption="Meßdateien wählen", filter="Alle Dateien (*)")
      self.assertEqual(gesehen[0][0][1:], ("Choose measurement files", "/", "Measurement files (*.amw);;All files (*)"))
      self.assertEqual(gesehen[1][1], {"caption": "Choose measurement files", "filter": "All files (*)"})

   def test_speichern_dialog(self):
      from pyalc7t import speichern as S
      dlg, _z = S.dialog(None, "Diagramm sichern", "/tmp/x.png", "PNG (*.png);;PDF (*.pdf)")
      self.assertEqual(dlg.windowTitle(), "Save chart")
      dlg, _z = S.dialog(None, "Treibertest speichern", "/tmp/x.akkutest", "Treibertest (*.akkutest)")
      self.assertEqual(dlg.nameFilters(), ["Driver test (*.akkutest)"])

   def test_deutsch_unveraendert(self):
      T.sprache_setzen("de")
      try:
         # bei Deutsch ist nichts umhüllt bzw. der Katalog liefert nichts / German: nothing changes
         self.assertEqual(T.uebersetzen("Meßdateien (*.amw);;Alle Dateien (*)", "de"),
                          "Meßdateien (*.amw);;Alle Dateien (*)")
      finally:
         T.sprache_setzen("en")


class B_Fenstertitel(_En):
   def test_ladelotse_gross(self):
      w = QtWidgets.QWidget()
      w.setWindowTitle("Ladelotse")
      self.assertEqual(w.windowTitle(), "Charging pilot")
      w.setWindowTitle(T.PROGRAMMNAME + " – Ladelotse")
      self.assertEqual(w.windowTitle(), T.PROGRAMMNAME + " – Charging pilot")

   def test_lotsefenster(self):
      from pyalc7t import lotse_dialog as LD
      import inspect
      self.assertIn("setWindowTitle(L.NAME)", inspect.getsource(LD))
      self.assertEqual(QS._titel("Ladelotse"), "Charging pilot")

   def test_alle_fenstertitel_vorn_gross(self):
      """Alle literalen setWindowTitle-Texte im Quelltext beginnen auf Englisch groß. / all start upper case."""
      klein = []
      ordner = os.path.join(SRC, "pyalc7t")
      for f in sorted(os.listdir(ordner)):
         if not f.endswith(".py"):
            continue
         with open(os.path.join(ordner, f), encoding="utf-8") as q:
            baum = ast.parse(q.read())
         for n in ast.walk(baum):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "setWindowTitle" \
                  and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
               w = QS._titel(n.args[0].value)
               if w[:1].islower():
                  klein.append((f, n.args[0].value, w))
      self.assertEqual(klein, [])


class C_AuswertungNeuzeichnen(unittest.TestCase):
   def test_hinzugefuegter_lauf_wird_gezeichnet(self):
      from pyalc7t import auswertung_dialog as AD
      tmp = tempfile.mkdtemp(dir=os.environ["HOME"])
      zweite = os.path.join(tmp, "zweiter.amw")
      shutil.copy(AMW, zweite)
      d = AD.AuswertungDialog(None, "")
      d.datei_aufnehmen(AMW)
      n1 = len([s for s in d.diagramm.chart_.series() if not s.name().startswith("Marke")])
      d.datei_aufnehmen(zweite)
      namen = [s.name() for s in d.diagramm.chart_.series()]
      self.assertEqual(n1, 1)
      self.assertIn("zweiter.amw", namen)
      self.assertEqual(len([x for x in namen if not x.startswith("Marke")]), 2)
      d.close()


if __name__ == "__main__":
   unittest.main()
