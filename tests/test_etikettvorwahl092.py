# -*- coding: utf-8 -*-
"""
test_etikettvorwahl092.py – Mac-App 0.9.2: Der Desktop-Etikettendialog nutzt ohne gespeicherte Einstellung dieselbe
Vorauswahl wie der API-Weg (Handy/Webseite): eingelegtes Etikett aus der Voreinstellung der Druckerwarteschlange
(*w72h72 → Dymo 11353), nicht mehr P-touch 12 mm. Nur lp-Attrappe, nie echt drucken; eigenes HOME; offscreen.
test_etikettvorwahl092.py – Mac app 0.9.2: without stored settings the desktop label dialog uses the same
preselection as the API path: the label loaded per queue default (*w72h72 → Dymo 11353), no longer P-touch 12 mm.
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
from test_etiketten070 import LpAttrappe, akku_anlegen      # noqa: E402


class Vorwahl092(unittest.TestCase):
   """Vorauswahl des Desktop-Dialogs. / preselection of the desktop dialog."""

   @classmethod
   def setUpClass(cls):
      """Qt, Einstellungen, ein AA-Akku. / Qt, settings, one AA battery."""
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      cls.CFG = ALCCONFIG
      akku_anlegen("81", "AA", 2.0)

   def setUp(self):
      """lp-Attrappe statt echter Drucker, keine gespeicherte Einstellung. / lp dummy, no stored settings."""
      from pyalc7t import drucken
      from pyalc7t import etiketten_wahl as EW
      self.DR, self.EW = drucken, EW
      self._alt = drucken.ausfuehren
      drucken.ausfuehren = LpAttrappe()
      EW.vorhandene_setzen([]); EW.immer_setzen("")
      self.CFG.put("pyalc7t", "etikett_bauform", "")

   def tearDown(self):
      """Attrappe entfernen. / remove the dummy."""
      self.DR.ausfuehren = self._alt

   def test_wie_api_eingelegtes_etikett(self):
      """Ohne Einstellung: Dialog wählt das eingelegte 11353 wie die API. / dialog picks the loaded 11353 like the API."""
      from pyalc7t import etiketten_bauform_dialog as D
      d = D.BauformDialog(None, ["81"])
      api = self.DR.vorlage_fuer("81", self.DR.drucker_liste()[0])
      self.assertEqual(api["medium"], "dymo11353")
      self.assertEqual(d.cfg()["medium"], "dymo11353")
      self.assertNotEqual(d.cfg()["medium"], "ptouch12")
      d.deleteLater()

   def test_gespeicherte_einstellung_gewinnt(self):
      """Eine gespeicherte Einstellung hat weiter Vorrang. / a stored setting still wins."""
      import json
      from pyalc7t import etiketten_bauform_dialog as D
      self.CFG.put("pyalc7t", "etikett_bauform", json.dumps(dict(bauform="AA", art="wickel", medium="ptouch18",
                                                                drucker="ptouch")))
      d = D.BauformDialog(None, ["81"])
      # DE: keine Drucker-Vorauswahl, wenn gespeichert. / EN: no printer preselection when stored.
      self.assertIsNone(d._geladen)
      self.assertNotEqual(d.cfg()["medium"], "dymo11353")
      d.deleteLater()

   def test_ohne_cups_standard(self):
      """Ohne Drucker (lpstat schlägt fehl) bleibt der Dialog benutzbar. / without printers the dialog still works."""
      from pyalc7t import etiketten_bauform_dialog as D
      self.DR.ausfuehren = lambda befehl: (1, "")
      d = D.BauformDialog(None, ["81"])
      self.assertIn(d.cfg()["medium"], __import__("pyalc7t.etiketten_bauform", fromlist=["MEDIEN"]).MEDIEN)
      d.deleteLater()


if __name__ == "__main__":
   unittest.main()
