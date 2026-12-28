# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (B1 aus dem Windows-Test): Hilfsprogramm für tests/test_beenden093.py – echtes main(), ERSTER Start
# (ohne gemerkte Lage → Hilfefenster öffnet sich von selbst), Emulator ALC 7000 über ein Pseudo-Terminal; nach
# einigen Sekunden wird das Hauptfenster normal geschlossen (wie WM_CLOSE unter Windows). Szenario per argv[1]:
#   schliessen – Hauptfenster schließen, Hilfefenster bleibt offen
#   vorschlag  – vorher das Vorschlagsfeld des Schnellstarts mit Fokus und offener Vorschlagsliste
# Gibt „ABBAU …“-Zeilen aus, die der Test prüft (Hilfefenster geschlossen, Zeitgeber gestoppt).
# Mac app 0.9.3 (B1 from the Windows test): helper for tests/test_beenden093.py – real main(), FIRST start (no stored
# position → the help window opens by itself), ALC 7000 emulator via a pseudo terminal; after a few seconds the main
# window is closed normally (like WM_CLOSE on Windows). Prints "ABBAU …" lines checked by the test.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os, sys, time
# Nie mit dem echten Home-Ordner laufen / never run with the real home folder
import pwd
assert os.path.realpath(os.environ["HOME"]) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
szen = sys.argv[1] if len(sys.argv) > 1 else "schliessen"
from PySide6 import QtWidgets, QtCore
from pyalc7t import emulator as E
from pyalc7t.alccore import *
e7 = E.Alc7000Emulator(zeitraffer=600)
p7, _ = E.pty_starten(e7, verzoegerung=0.005)
from pyalc7t.alcconfig import ALCCONFIG
os.makedirs(os.path.join(os.environ["HOME"], "work"), exist_ok=True)
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
ALCCONFIG.put("pyalc7t", "workdir", os.path.join(os.environ["HOME"], "work"))
ALCCONFIG.put("pyalc7t", "delay", 0)
ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=p7, name="")])
ALCCONFIG.save()
for n in ("critical", "warning", "information"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: print("BOX", a[1:3])))
from pyalc7t import plattform, pyalc7tmain
alt_einr = plattform.einrichten


def einr(app):
   alt_einr(app)

   def los():
      app_ = QtWidgets.QApplication.instance()
      fenster_ = [w for w in app_.topLevelWidgets() if w.isWindow() and w.isVisible() and w.windowTitle()]
      print("Fenster", [w.windowTitle() for w in fenster_], flush=True)
      haupt = [w for w in fenster_ if isinstance(w, QtWidgets.QMainWindow)]
      if szen == "vorschlag":
         for w in app_.allWidgets():
            if isinstance(w, QtWidgets.QLineEdit) and w.completer() is not None and w.window() in haupt:
               w.setFocus(); w.setText("1"); w.completer().complete()
               print("VORSCHLAG offen", w.completer().popup().isVisible(), flush=True)
               break
      # Hauptfenster normal schließen (closeEvent → sig_quit → do_Exit) / close the main window normally
      QtCore.QTimer.singleShot(50, lambda: [w.close() for w in haupt])
   QtCore.QTimer.singleShot(6000, los)


plattform.einrichten = einr
# Abbau beobachten: was ist beim harten Ausstieg noch sichtbar bzw. aktiv? / observe teardown before the hard exit
_alt_beenden = pyalc7tmain.cls_alc7t._beenden


def _beenden(self, rc=0):
   if self.hart_beenden and not getattr(self, "_test_gemeldet", False):
      self._test_gemeldet = True
      self._aufraeumen()
      app_ = QtWidgets.QApplication.instance()
      sichtbar = [w.windowTitle() or type(w).__name__ for w in app_.topLevelWidgets() if w.isVisible()]
      print("ABBAU sichtbar", sichtbar, flush=True)
      print("ABBAU hilfe", "zu" if (self.helpwin is None or not self.helpwin.isVisible()) else "offen", flush=True)
      print("ABBAU zeitgeber", "aktiv" if self.msgTimer.isActive() else "gestoppt", flush=True)
   return _alt_beenden(self, rc)


pyalc7tmain.cls_alc7t._beenden = _beenden
t0 = time.time()
sys.argv = [sys.argv[0]]
pyalc7tmain.main()
print("ENDE ohne harten Ausstieg / end without hard exit", flush=True)
