# -*- coding: utf-8 -*-
"""
hilfe_upgrade092.py – Hilfsprogramm für tests/test_upgrade092.py: echtes main() der neuen Fassung auf einem
übernommenen alten Datenstand starten (offscreen), einige Sekunden laufen lassen, regulär beenden.
helper for tests/test_upgrade092.py: start the real main() of the new version on an old data state (offscreen),
let it run a few seconds, then quit normally.
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import pwd
import sys

# DE: Nie mit dem echten Home-Ordner laufen. / EN: never run with the real home folder.
assert os.path.realpath(os.environ["HOME"]) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
from PySide6 import QtWidgets, QtCore  # noqa: E402

# DE: Meldungsfenster nur ausgeben statt anzeigen (kein Warten auf Klicks). / EN: print message boxes, never wait.
for n in ("critical", "warning", "information"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: print("BOX", a[1:3], flush=True)))
setattr(QtWidgets.QMessageBox, "question",
        staticmethod(lambda *a, **k: (print("FRAGE", a[1:3], flush=True), QtWidgets.QMessageBox.No)[1]))
from pyalc7t import plattform, pyalc7tmain  # noqa: E402

alt_einr = plattform.einrichten


def einr(app):
   """Nach dem Einrichten die Anwendung nach 6 s regulär beenden. / quit the application normally after 6 s."""
   alt_einr(app)

   def ende():
      """Offene Dialoge schließen, dann beenden. / close the open dialogs, then quit the app."""
      for w in QtWidgets.QApplication.topLevelWidgets():
         if isinstance(w, QtWidgets.QDialog) and w.isVisible():
            print("DIALOG", w.windowTitle(), flush=True)
            w.reject()
      print("GESTARTET", flush=True)
      QtWidgets.QApplication.quit()
   QtCore.QTimer.singleShot(6000, ende)


plattform.einrichten = einr
sys.argv = [sys.argv[0]]
pyalc7tmain.main()
