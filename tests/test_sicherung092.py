# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Sicherungsordner – die Vorgabe liegt unter dem Benutzerordner aus der Umgebung (HOME bzw. unter
# Windows USERPROFILE), folgt also einer Umlenkung; ein in der Konfiguration gesetzter Ordner hat Vorrang.
# Kein Fenster, keine echte Schnittstelle, eigenes HOME im Scratch-Ordner; es wird nichts außerhalb davon geschrieben.
# Mac app 0.9.2: backup folder – the default lies below the user folder from the environment (HOME or on Windows
# USERPROFILE), so it follows a redirection; a folder set in the configuration takes precedence.
# No window, no real port, scratch HOME; nothing is written outside of it.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os, sys, unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _unter(pfad, basis):
   """pfad liegt in basis? / pfad inside basis?"""
   p, b = os.path.realpath(pfad), os.path.realpath(basis)
   return os.path.commonpath([p, b]) == b


class Sicherungsordner092(unittest.TestCase):
   def setUp(self):
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      self.heim = os.path.join(os.environ["HOME"], "umgelenkt092")
      os.makedirs(self.heim, exist_ok=True)

   def test_vorgabe_unter_umgelenktem_home(self):
      """Vorgabeordner liegt unter dem (umgelenkten) HOME. / default folder lies below the (redirected) HOME."""
      from pyalc7t import sicherung, plattform
      with mock.patch.dict(os.environ, {"HOME": self.heim}):
         self.assertEqual(os.path.realpath(plattform.heim_ordner()), os.path.realpath(self.heim))
         std = sicherung.standard_ordner()
         self.assertTrue(_unter(std, self.heim), std)
         self.assertTrue(os.path.basename(std) in ("Akku-Werkzeug Sicherungen", "ALC 7000 Sicherungen"), std)

   def test_vorgabe_windows_userprofile(self):
      """Windows: USERPROFILE gewinnt vor HOME; Qt-Dokumente außerhalb davon werden nicht benutzt.
      Windows: USERPROFILE wins over HOME; Qt documents outside of it are not used."""
      from pyalc7t import sicherung, plattform
      anders = os.path.join(os.environ["HOME"], "anderes092")
      with mock.patch.dict(os.environ, {"USERPROFILE": self.heim, "HOME": anders}), \
           mock.patch.object(plattform.sys, "platform", "win32"):
         self.assertTrue(plattform.ist_windows())
         self.assertEqual(os.path.realpath(plattform.heim_ordner()), os.path.realpath(self.heim))
         self.assertTrue(_unter(plattform.dokumente_ordner(), self.heim), plattform.dokumente_ordner())
         self.assertTrue(_unter(sicherung.standard_ordner(), self.heim), sicherung.standard_ordner())

   def test_vorgabe_linux_xdg_nur_unter_home(self):
      """Linux: der System-Dokumentenordner zählt nur, wenn er unter HOME liegt. / only if it lies below HOME."""
      from pyalc7t import plattform
      from PySide6 import QtCore
      draussen = "/private/tmp/nicht-unter-home-092/Dokumente"
      with mock.patch.dict(os.environ, {"HOME": self.heim}), mock.patch.object(plattform.sys, "platform", "linux"), \
           mock.patch.object(QtCore.QStandardPaths, "writableLocation", lambda *a: draussen):
         self.assertEqual(plattform.dokumente_ordner(), os.path.join(os.path.normpath(self.heim), "Documents"))
      drinnen = os.path.join(self.heim, "Dokumente")
      with mock.patch.dict(os.environ, {"HOME": self.heim}), mock.patch.object(plattform.sys, "platform", "linux"), \
           mock.patch.object(QtCore.QStandardPaths, "writableLocation", lambda *a: drinnen):
         self.assertEqual(plattform.dokumente_ordner(), drinnen)

   def test_konfigurierter_ordner_gewinnt(self):
      """Ein in der Konfiguration gesetzter (erreichbarer) Ordner hat Vorrang. / a configured folder takes precedence."""
      from pyalc7t import sicherung
      from pyalc7t.alcconfig import ALCCONFIG
      eigen = os.path.join(os.environ["HOME"], "eigene Ablage 092")
      os.makedirs(eigen, exist_ok=True)
      alt = ALCCONFIG.get("pyalc7t", "sicherung_ordner", "")
      try:
         with mock.patch.dict(os.environ, {"HOME": self.heim}):
            ALCCONFIG.put("pyalc7t", "sicherung_ordner", eigen)
            self.assertEqual(sicherung.einstellungen()["ordner"], eigen)
            ordner, ersatz = sicherung.ziel_ordner(melden=False)
            self.assertEqual(os.path.realpath(ordner), os.path.realpath(eigen))
            self.assertFalse(ersatz)
            ALCCONFIG.put("pyalc7t", "sicherung_ordner", "")
            self.assertTrue(_unter(sicherung.einstellungen()["ordner"], self.heim))
      finally:
         ALCCONFIG.put("pyalc7t", "sicherung_ordner", alt)


if __name__ == "__main__":
   unittest.main()
