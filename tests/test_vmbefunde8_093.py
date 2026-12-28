# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (achter Windows-Test):
#   1. Ladelotse-Fenster, Liste „Laufende und wartende Pläne“: Zeilen in der Sprache der Oberfläche (vorher immer
#      deutsch: „Akku 1 · Voll machen · läuft auf …“) – alle Planzustände; der EN-Scan zeigt das Fenster mit Plänen
#      in jedem Zustand.
#   2. Die Planliste füllt ihre Gruppe (vorher höchstens 130 px, mittig mit Leerraum darüber und darunter).
#   3. Knöpfe/Menüpunkte (clicked/triggered) an Methoden mit optionalem ersten Parameter: das Häkchen-Argument
#      (False) landete darin – „Lauf als CSV …“ öffnete keinen Dateidialog, „Zugang entziehen“ fragte nicht nach.
#   4. Vorgeschlagene Dateinamen in Speichern-Dialogen in der Programmsprache („Analysis 2026-12-27.png“).
# 0.9.3 (eighth Windows test): plan list of the charging pilot window in the UI language; the list fills its group.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import datetime, os, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "..", "src")
sys.path.insert(0, SRC)
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets            # noqa: E402
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
from pyalc7t.alccore import *            # noqa: E402,F401
from pyalc7t.alcconfig import ALCCONFIG  # noqa: E402
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
from pyalc7t import lotse as L, lotse_dialog as LD, texte as T   # noqa: E402

ZUSTAENDE = ("laeuft", "wartet", "wartet_verbindung", "frei_gemeldet", "naechster", "schritt_fertig", "fehler")


def _plaene_setzen(liste):
   with L._LOCK:
      d = L._lesen(); d["plaene"] = liste; L._schreiben(d)


def _plaene():
   jetzt = datetime.datetime.now().replace(microsecond=0).isoformat()
   return [dict(nummer="P%d" % i, zweck="voll", schritte=["voll", "lagern"], schritt=1 if z == "naechster" else 0,
                gid="g1", kanal=1, zustand=z, start=jetzt) for i, z in enumerate(ZUSTAENDE, 1)]


class A_Planliste(unittest.TestCase):
   def setUp(self):
      L._NAMEN["g1"] = "ALC 7000 Expert"
      _plaene_setzen(_plaene())
      self.alt = T.sprache()

   def tearDown(self):
      _plaene_setzen([])
      T.sprache_setzen(self.alt)

   def _zeilen(self, sprache):
      T.sprache_setzen(sprache)
      d = LD.LotseDialog(None)
      d.plaene_laden()
      z = [d.planliste.item(i).text().split("\n")[0] for i in range(d.planliste.count())]
      d.deleteLater()
      return z

   def test_englisch_alle_zustaende(self):
      z = self._zeilen("en")
      self.assertEqual(len(z), len(ZUSTAENDE))
      self.assertEqual(z[0], "Battery P1 · Fill up · running on ALC 7000 Expert · channel 1")
      self.assertIn("waiting until ALC 7000 Expert · channel 1 is free", z[1])
      self.assertIn("next step Storage", z[4])
      for zeile in z:
         for de in ("Akku", "Voll machen", "läuft", "wartet", "Kanal", "Schritt", "Fehler", "frei ist"):
            self.assertNotIn(de, zeile)

   def test_deutsch_unveraendert(self):
      z = self._zeilen("de")
      self.assertEqual(z[0], "Akku P1 · Voll machen · läuft auf ALC 7000 Expert · Kanal 1")
      self.assertIn("wartet, bis ALC 7000 Expert · Kanal 1 frei ist", z[1])


class B_Layout(unittest.TestCase):
   def test_liste_fuellt_gruppe(self):
      d = LD.LotseDialog(None)
      d.resize(700, 1400); d.show(); APP.processEvents()
      g, l = d.plan_box, d.planliste
      self.assertGreater(l.height(), 130)                       # nicht mehr auf 130 px begrenzt / no 130 px cap
      knopf = d.k_plan_weg
      # Liste schließt oben an den Gruppentitel und unten an den Knopf an / list adjoins title and button
      self.assertLess(l.geometry().top(), 45)
      self.assertLess(knopf.geometry().top() - l.geometry().bottom(), 25)
      self.assertLess(g.height() - knopf.geometry().bottom(), 30)
      d.close()


class C_ScanMitPlaenen(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      import test_vmbefunde3_093 as V3
      cls.V3 = V3
      cls.d = V3._scan()

   def test_lotsefenster_mit_plaenen_ohne_deutsch(self):
      e = self.d["ergebnis"]
      self.assertEqual(dict(e["gefuellt.LotseDialog.plaene"])["anzahl"], "9")
      self.assertEqual(dict(e["gefuellt.LotseDialog.plaene"])["titel"], "Running and waiting plans (9)")
      b = {k: v for k, v in self.V3.befunde(self.d).items() if k.startswith(("gefuellt", "lotse"))}
      self.assertEqual(b, {})
      alle = " | ".join(t for _q, t in e["gefuellt.LotseDialog"])
      for en in ("running on ALC 7000 Expert · channel 1", "waiting until", "insert the battery",
                 "next step Storage", "step finished", "ended with an error"):
         self.assertIn(en, alle)


class D_KlickArgument(unittest.TestCase):
   def test_keine_methode_mit_optionalem_parameter(self):
      """Quelltext-Scan: clicked/triggered nie direkt an self.methode(x=…) (auch nicht über Knopf-Tupel).
      source scan: clicked/triggered never directly to self.method(x=…) (also not via button tuples)."""
      import ast
      ordner = os.path.join(SRC, "pyalc7t")
      funde = []
      for f in sorted(os.listdir(ordner)):
         if not f.endswith(".py"):
            continue
         with open(os.path.join(ordner, f), encoding="utf-8") as q:
            baum = ast.parse(q.read())
         eltern = {c: n for n in ast.walk(baum) for c in ast.iter_child_nodes(n)}
         meth = {}
         for kl in [n for n in ast.walk(baum) if isinstance(n, ast.ClassDef)]:
            for m in kl.body:
               if isinstance(m, ast.FunctionDef) and len(m.args.args) > 1 and m.args.defaults:
                  meth[m.name] = True

         def ohne_lambda(knoten):
            # alle Knoten außerhalb von lambda-Ausdrücken / all nodes outside lambda expressions
            stapel = [knoten]
            while stapel:
               k = stapel.pop()
               if isinstance(k, ast.Lambda):
                  continue
               yield k
               stapel.extend(ast.iter_child_nodes(k))

         for n in ast.walk(baum):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "connect"
                    and isinstance(n.func.value, ast.Attribute) and n.func.value.attr in ("clicked", "triggered")
                    and n.args):
               continue
            ziele = [n.args[0]]
            if isinstance(n.args[0], ast.Name):
               p = eltern.get(n)
               while p is not None and not isinstance(p, (ast.For, ast.FunctionDef)):
                  p = eltern.get(p)
               if isinstance(p, ast.For):
                  ziele = list(ohne_lambda(p.iter))
            for z in ziele:
               if isinstance(z, ast.Attribute) and isinstance(z.value, ast.Name) and z.value.id == "self" \
                     and z.attr in meth:
                  funde.append((f, n.lineno, z.attr))
      self.assertEqual(funde, [])

   def test_csv_knopf_oeffnet_dialog(self):
      from pyalc7t import auswertung_dialog as AD, speichern as SP
      aufrufe = []
      alt = SP.speichern_unter
      SP.speichern_unter = lambda *a, **k: (aufrufe.append(a) or ("", False))
      try:
         d = AD.AuswertungDialog(None, "")
         d.datei_aufnehmen(os.path.join(HIER, "daten", "alt_kanal2.amw"))
         knopf = [b for b in d.findChildren(QtWidgets.QPushButton) if b.text().startswith(("Lauf als CSV", "Run as CSV"))][0]
         knopf.click()
         self.assertEqual(len(aufrufe), 1)
         d.close()
      finally:
         SP.speichern_unter = alt


class E_Dateinamen(unittest.TestCase):
   def _vorschlag(self, sprache):
      from pyalc7t import auswertung_dialog as AD, speichern as SP
      aufrufe = []
      alt, alt_s = SP.speichern_unter, T.sprache()
      SP.speichern_unter = lambda *a, **k: (aufrufe.append(a) or ("", False))
      try:
         T.sprache_setzen(sprache)
         d = AD.AuswertungDialog(None, "")
         d.bild_sichern()
         d.close()
      finally:
         SP.speichern_unter = alt
         T.sprache_setzen(alt_s)
      return os.path.basename(aufrufe[0][2])

   def test_auswertung_je_sprache(self):
      heute = datetime.date.today().isoformat()
      self.assertEqual(self._vorschlag("en"), "Analysis %s.png" % heute)
      self.assertEqual(self._vorschlag("de"), "Auswertung %s.png" % heute)

   def test_katalog(self):
      for k in ("auswertung", "akkubericht", "etiketten", "etiketten_bauform", "datenbank", "geraeteeinstellungen",
                "alc_datenbank", "datenmonitor", "akkuvorlagen"):
         en = T.t("dateiname." + k, "en")
         self.assertNotRegex(en, r"[äöüß]|Auswertung|Akku-Etiketten|Geräte|Datenmonitor|Akkuvorlagen|Akkubericht")
      self.assertEqual(T.t("dateiname.datenbank", "en", datum="2026-12-27"), "Akku-Werkzeug batteries 2026-12-27.zip")


if __name__ == "__main__":
   unittest.main()
