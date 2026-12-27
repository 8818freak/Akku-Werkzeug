# Hilfsprogramm für tests/test_fenster061.py und test_fenster062.py: echtes main() mit Emulatoren (pty), Szenario per argv[1]:
#   verschieben – Hauptfenster verschieben, 2 s warten, dann HART beenden (SIGKILL, kein Aufräumen)
#   quit        – verschieben und sofort QApplication.quit() (wie ⌘Q / AppleEvent, endet mit os._exit)
#   aevent      – nur PID ausgeben, der Test schickt ein quit-AppleEvent (nur echte Cocoa-Plattform)
#   lage        – nur die Lage des Hauptfensters beim Start ausgeben, dann quit
# helper for tests/test_fenster061.py: real main() with pty emulators; scenario in argv[1].
import os, sys, time, signal, json
import pwd
# Nie mit dem echten Home-Ordner laufen / never run with the real home folder
assert os.path.realpath(os.environ["HOME"]) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
szen = sys.argv[1]
ZIEL = tuple(int(x) for x in os.environ.get("AKKU_TEST_ZIEL", "300,200").split(","))
from PySide6 import QtWidgets, QtCore
from pyalc7t import emulator as E
from pyalc7t.alccore import *
e7 = E.Alc7000Emulator(zeitraffer=600)
p7, _ = E.pty_starten(e7, verzoegerung=0.005)
from pyalc7t.alcconfig import ALCCONFIG
os.makedirs(os.path.join(os.environ["HOME"], "work"), exist_ok=True)
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
ALCCONFIG.put("pyalc7t", "workdir", os.path.join(os.environ["HOME"], "work"))
ALCCONFIG.put("pyalc7t", "position", [60, 60])      # alte Einzelangabe / old single setting
ALCCONFIG.put("pyalc7t", "version", VERSION)
ALCCONFIG.put("pyalc7t", "delay", 0)
ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=p7, name="")])
ALCCONFIG.save()
# 0.6.2: wie beim echten Start – die Einstellungen sind beim Erzeugen des Hauptfensters noch NICHT geöffnet
# 0.6.2: as in a real start – the settings are NOT open yet when the main window is created
ALCCONFIG.__init__()
for n in ("critical", "warning", "information"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: print("BOX", a[1:3])))
from pyalc7t import plattform, pyalc7tmain, fenster
DATEI = os.path.join(os.environ["HOME"], "Library", "Application Support", "pyalc7t", "pyalc7t1")


def haupt():
   return fenster._hauptfenster[0]


def auf_platte():
   with open(DATEI) as f:
      return "pyalc7t_fenster_cls_ui" in json.load(f)


alt_einr = plattform.einrichten
def einr(app):
   alt_einr(app)
   def los():
      h = haupt()
      print("LAGE", h.pos().x(), h.pos().y(), flush=True)
      if szen == "lage":
         QtWidgets.QApplication.quit(); return
      if szen == "lage_spaet":
         # nach dem Wiederherstellen etwas warten (Fenstersystem), dann Lage, Größe, Schirm und gespeicherten Stand
         # wait a little after restoring, then report position, size, screen and stored state
         def spaet():
            print("SPAET", h.pos().x(), h.pos().y(), h.width(), h.height(), h.screen().name(), flush=True)
            QtWidgets.QApplication.quit()
         QtCore.QTimer.singleShot(4500, spaet); return
      if szen == "links":
         # 0.6.2: auf einen Bildschirm mit anderer Skalierung bzw. negativen Koordinaten (links vom Hauptschirm)
         # 0.6.2: onto a screen with a different scale or negative coordinates (left of the main screen)
         from PySide6 import QtGui
         s = sorted(QtGui.QGuiApplication.screens(), key=lambda x: x.geometry().x())[0]
         g = s.availableGeometry()
         h.windowHandle().setScreen(s)
         h.setGeometry(g.x() + 38, g.y() + 366, min(1500, g.width() - 80), min(900, g.height() - 420))
         def melden2():
            print("NACH", h.pos().x(), h.pos().y(), h.width(), h.height(), h.screen().name(), flush=True)
            print("PID", os.getpid(), flush=True)
         QtCore.QTimer.singleShot(2500, melden2); return
      if szen == "aevent":
         # so, daß das Fenster ganz auf den Bildschirm paßt (restoreGeometry rückt sonst zurecht)
         # so that the window fits on the screen completely (restoreGeometry would shift it otherwise)
         g = h.screen().availableGeometry()
         h.move(g.x() + 30, g.y() + 30)
         def melden():
            # das System darf die Lage anpassen (Menüleiste, Bildschirmrand) / the OS may adjust the position
            print("NACH", h.pos().x(), h.pos().y(), flush=True)
            print("PID", os.getpid(), flush=True)
         QtCore.QTimer.singleShot(1500, melden); return
      h.move(*ZIEL)
      # Verschieben im Test ist kein „spontanes“ Ereignis des Fenstersystems – wie eine Nutzerbewegung vormerken
      # a move in the test is not a spontaneous window-system event – queue it like a user move
      fenster._vormerken(h)
      if szen == "quit":
         QtWidgets.QApplication.quit(); return
      def spaeter():
         print("AUF_PLATTE", auf_platte(), flush=True)
         os.kill(os.getpid(), signal.SIGKILL)      # wie „Sofort beenden“ / like force quit
      QtCore.QTimer.singleShot(2000, spaeter)
   QtCore.QTimer.singleShot(6000, los)
plattform.einrichten = einr
sys.argv = [sys.argv[0]]
pyalc7tmain.main()
