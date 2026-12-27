# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): Desktop – englische Oberfläche (qt_sprache), Filter in der Akkuliste, Akkutyp-Suche,
# „Wo steckt …?“, Einsatzort aufs Etikett, GPL-Text erreichbar. Offscreen, eigenes HOME; Englisch läuft in einem
# eigenen Prozeß, weil qt_sprache Qt-Klassen für den ganzen Prozeß umhüllt.
# 0.8.10: desktop – English UI, list filters, type search, "where is …?", place of use on label, GPL text.
# Offscreen, own HOME; English runs in its own process because qt_sprache wraps Qt classes process-wide.
import json, os, subprocess, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SKRIPT = r'''
import json, os, sys
sys.path.insert(0, %r)
from PySide6 import QtWidgets
app = QtWidgets.QApplication([])
from pyalc7t.alccore import *
from pyalc7t.alcconfig import ALCCONFIG
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
from pyalc7t import texte, qt_sprache
sprache = sys.argv[1]
texte.sprache_setzen(sprache)
aktiv = qt_sprache.einrichten(app, sprache)
from pyalc7t import akkudb, typsuche_dialog, alcwidgets
with akkudb.db() as c:
   c.execute("INSERT INTO vorlagen(name, akkutyp, zellen, cnenn, ilad, ientl, hersteller, bauform) "
             "VALUES('T810d AA', 0, 1, 2.0, 1.0, 0.5, 'Panasonic', 'AA')")
   v = c.execute("SELECT id FROM vorlagen WHERE name='T810d AA'").fetchone()[0]
   for nr, bez, ort in (("T1", "Fernbedienung", "Fernbedienung Rolladen 1 Wohnzimmer"), ("T2", "Lampe", "")):
      c.execute("INSERT INTO akkus(nummer, vorlage_id, bezeichnung, einsatzort, gast, datum) VALUES(?,?,?,?,0,?)",
                (nr, v, bez, ort, "2024-01-01"))
d = akkudb.AkkusDialog(); d.show(); app.processEvents()
kopf = [d.tab.horizontalHeaderItem(i).text() for i in range(d.tab.columnCount())]
knoepfe = [b.text() for b in d.findChildren(QtWidgets.QPushButton)]
alle = d.tab.rowCount()
d.f_einsatzort.setEditText("Wohnzimmer"); app.processEvents()
gefiltert = d.tab.rowCount()
ort = d.tab.item(0, 11).text() if gefiltert else ""
d.f_einsatzort.setEditText(""); app.processEvents()
t = typsuche_dialog.TypsucheDialog(); t.show(); app.processEvents()
t.felder["kapazitaet_von"].setText("1900"); t.bauform.setEditText("AA"); t.suchen()
erste = t.tab.item(0, 0).text() if t.tab.rowCount() else ""
a = alcwidgets.cls_AboutWindow("x"); a.show(); app.processEvents()
print(json.dumps(dict(aktiv=aktiv, titel=d.windowTitle(), kopf=kopf, knoepfe=knoepfe, alle=alle, gefiltert=gefiltert,
                      ort=ort, typ_titel=t.windowTitle(), erste=erste, lizenz=a.lizenzknopf.text(),
                      lizenz_pfad=alcwidgets.lizenz_pfad())))
'''


def _lauf(sprache, home):
   os.makedirs(home, exist_ok=True)
   env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen")
   r = subprocess.run([sys.executable, "-c", SKRIPT % os.path.join(WURZEL, "src"), sprache], env=env,
                      capture_output=True, text=True, timeout=180)
   zeilen = [z for z in r.stdout.splitlines() if z.startswith("{")]
   if not zeilen:
      raise AssertionError(r.stdout[-2000:] + r.stderr[-3000:])
   return json.loads(zeilen[-1])


class Desktop(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      basis = os.environ["HOME"]
      cls.de = _lauf("de", os.path.join(basis, "de"))
      cls.en = _lauf("en", os.path.join(basis, "en"))

   def test_deutsch_unveraendert(self):
      self.assertFalse(self.de["aktiv"])
      self.assertEqual(self.de["titel"], "Akkus")
      self.assertEqual(self.de["kopf"][:3], ["Nummer", "Bezeichnung", "Hersteller"])
      self.assertIn("Einsatzort", self.de["kopf"])
      self.assertIn("Neu …", self.de["knoepfe"])

   def test_englisch(self):
      self.assertTrue(self.en["aktiv"])
      self.assertEqual(self.en["titel"], "Batteries")
      self.assertEqual(self.en["kopf"][:3], ["Number", "Description", "Manufacturer"])
      self.assertIn("Place of use", self.en["kopf"])
      self.assertIn("New …", self.en["knoepfe"])
      self.assertIn("Find battery type …", self.en["knoepfe"])
      self.assertTrue(self.en["lizenz"].startswith("Licence"))

   def test_filter_einsatzort(self):
      for r in (self.de, self.en):
         self.assertEqual(r["alle"], 2)
         self.assertEqual(r["gefiltert"], 1)
         self.assertIn("Wohnzimmer", r["ort"])

   def test_typsuche_und_lizenz(self):
      for r in (self.de, self.en):
         self.assertTrue(r["erste"].startswith("100"), r["erste"])
         self.assertTrue(os.path.isfile(r["lizenz_pfad"]))
         with open(r["lizenz_pfad"], encoding="utf-8") as f:
            self.assertIn("GNU GENERAL PUBLIC LICENSE", f.read(400))

   def test_etikett_einsatzort(self):
      from pyalc7t import etiketten_bauform as EB
      self.assertIn("einsatzort", dict(EB.FELDER))
      self.assertNotIn("einsatzort", EB.STD_FELDER)
      w = EB.werte("9", ["nummer", "einsatzort"], dict(einsatzort="Küche Uhr"))
      self.assertEqual(w, [("nummer", "9"), ("einsatzort", "Küche Uhr")])


if __name__ == "__main__":
   unittest.main()
