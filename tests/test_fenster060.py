# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Fenstergedächtnis (fenster.py) – offscreen, mit Ersatz-Einstellungsspeicher und Bildschirm-Attrappe
# window memory – offscreen, with a fake settings store and a screen dummy
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from PySide6 import QtCore, QtGui, QtWidgets   # noqa: E402

from pyalc7t import fenster                     # noqa: E402


class Speicher:
   def __init__(self):
      self.d = {}
   def get(self, name, param, default=None):
      return self.d.get(name + "_" + param, default)
   def put(self, name, param, wert):
      self.d[name + "_" + param] = wert
   def getkeys(self):
      return self.d.keys()
   def remove(self, k):
      self.d.pop(k, None)
   def save(self):
      pass


class Probe(QtWidgets.QDialog):
   def __init__(self):
      super().__init__()
      self.setObjectName("probe")
      v = QtWidgets.QVBoxLayout(self)
      self.reiter = QtWidgets.QTabWidget()
      for t in ("A", "B", "C"):
         self.reiter.addTab(QtWidgets.QWidget(), t)
      self.teiler = QtWidgets.QSplitter()
      self.teiler.addWidget(QtWidgets.QLabel("links")); self.teiler.addWidget(QtWidgets.QLabel("rechts"))
      self.tab = QtWidgets.QTableWidget(3, 3)
      for z in range(3):
         for s in range(3):
            self.tab.setItem(z, s, QtWidgets.QTableWidgetItem(str((z * 7 + s) % 5)))
      self.tab.setSortingEnabled(True)
      self.auf = QtWidgets.QToolButton(); self.auf.setCheckable(True); self.auf.setProperty("merken_aufgeklappt", True)
      for w in (self.reiter, self.teiler, self.tab, self.auf):
         v.addWidget(w)


class Fenster(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      cls.sp = Speicher()
      fenster._speicher = lambda: cls.sp
      cls.haupt = QtWidgets.QMainWindow(); cls.haupt.setObjectName("haupt")
      fenster.einrichten(cls.app, cls.haupt)
      cls.haupt.resize(400, 300); cls.haupt.show()

   def _warte(self):
      for _ in range(5):
         self.app.processEvents()

   def test_merken_und_wiederherstellen(self):
      d = Probe(); d.show(); self._warte()
      d.resize(520, 410); d.move(60, 70)
      d.reiter.setCurrentIndex(2)
      d.teiler.setSizes([30, 170])
      d.tab.horizontalHeader().resizeSection(1, 133)
      d.tab.sortByColumn(2, QtCore.Qt.DescendingOrder)
      d.auf.setChecked(True)
      self._warte(); d.close(); self._warte()
      self.assertIn("pyalc7t_fenster_probe", self.sp.d)
      e = Probe(); e.show(); self._warte()
      self.assertEqual((e.width(), e.height()), (520, 410))
      self.assertEqual(e.reiter.currentIndex(), 2)
      self.assertEqual(e.tab.horizontalHeader().sectionSize(1), 133)
      self.assertEqual(e.tab.horizontalHeader().sortIndicatorSection(), 2)
      self.assertEqual(e.tab.horizontalHeader().sortIndicatorOrder(), QtCore.Qt.DescendingOrder)
      self.assertTrue(e.auf.isChecked())
      self.assertEqual(e.teiler.sizes()[0] < e.teiler.sizes()[1], True)
      e.close(); self._warte()

   def test_ausserhalb_wird_geholt(self):
      # Bildschirm-Attrappe: Fenster stand auf einem inzwischen abgesteckten Monitor weit rechts
      # screen dummy: the window was on a monitor that is now unplugged
      d = Probe(); d.show(); self._warte(); d.close(); self._warte()
      z = self.sp.d["pyalc7t_fenster_probe"]
      w = Probe(); w.setGeometry(9000, 9000, 300, 200)
      z["geo"] = fenster._b64(w.saveGeometry()); w.deleteLater()
      e = Probe(); e.show(); self._warte()
      self.assertTrue(fenster._sichtbar_auf_schirm(e), e.frameGeometry())
      e.close(); self._warte()

   def test_auslassen_und_zuruecksetzen(self):
      m = QtWidgets.QMessageBox(); m.setObjectName("frage"); m.show(); self._warte(); m.close(); self._warte()
      self.assertNotIn("pyalc7t_fenster_frage", self.sp.d)
      d = Probe(); d.show(); self._warte(); d.close(); self._warte()
      self.assertIn("pyalc7t_fenster_probe", self.sp.d)
      e = Probe(); e.show(); self._warte()
      fenster.zuruecksetzen()
      self.assertFalse(any(k.startswith("pyalc7t_fenster_") for k in self.sp.d))
      e.close(); self._warte()
      self.assertNotIn("pyalc7t_fenster_probe", self.sp.d)   # nach Zurücksetzen nicht neu geschrieben
      self.sp.d.clear()

   def test_neues_fenster_auf_hauptschirm(self):
      self.sp.d.pop("pyalc7t_fenster_probe", None)
      d = Probe(); d.setGeometry(-5000, -5000, 300, 200); d.show(); self._warte()
      self.assertTrue(fenster._sichtbar_auf_schirm(d))
      self.assertIs(d.screen(), self.haupt.screen())
      d.close(); self._warte()


class Programmsperre(unittest.TestCase):
   """Mac-App 0.6.0: optionale Programmsperre (ab Werk aus), nur Hash, Notweg = Datei löschen."""
   def test_ein_aus(self):
      if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
         self.skipTest("nur mit Scratch-HOME / scratch HOME only")
      from pyalc7t import programmsperre as P
      if os.path.exists(P.pfad()):
         os.remove(P.pfad())
      self.assertFalse(P.aktiv()); self.assertTrue(P.abfragen())          # ab Werk aus → frei
      with self.assertRaises(ValueError):
         P.einschalten("kurz")
      P.einschalten("sperre-sperre-1")
      self.assertNotIn("sperre-sperre-1", open(P.pfad()).read())
      self.assertEqual(os.stat(P.pfad()).st_mode & 0o777, 0o600)
      self.assertFalse(P.pruefen("falsch")); self.assertTrue(P.pruefen("sperre-sperre-1"))
      with self.assertRaises(ValueError):
         P.ausschalten("falsch")
      os.remove(P.pfad())                                                  # Notweg / emergency path
      self.assertFalse(P.aktiv())


if __name__ == "__main__":
   unittest.main()
