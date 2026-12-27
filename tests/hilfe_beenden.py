# Hilfsprogramm für tests/test_beenden.py: echtes main(), Emulatoren über pty, Szenario per argv[1]: quit | close | haengt | aevent
# helper for tests/test_beenden.py: real main(), pty emulators, scenario in argv[1]
import os, sys, time
# Nie mit dem echten Home-Ordner laufen / never run with the real home folder
import pwd
assert os.path.realpath(os.environ["HOME"]) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
szen = sys.argv[1]
from PySide6 import QtWidgets, QtCore
from pyalc7t import emulator as E
from pyalc7t.alccore import *
e7 = E.Alc7000Emulator(zeitraffer=600); e8 = E.Alc8xxxEmulator(zeitraffer=600)
p7, _ = E.pty_starten(e7, verzoegerung=0.005); p8, _ = E.pty_starten(e8, verzoegerung=0.005)
from pyalc7t.alcconfig import ALCCONFIG
os.makedirs(os.path.join(os.environ["HOME"], "work"), exist_ok=True)
ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
ALCCONFIG.put("pyalc7t", "workdir", os.path.join(os.environ["HOME"], "work"))
ALCCONFIG.put("pyalc7t", "position", [60, 60])
ALCCONFIG.put("pyalc7t", "version", VERSION)
ALCCONFIG.put("pyalc7t", "delay", 0)
ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=p7, name=""), dict(modell="alc8500-2", port=p8, name="Werkbank")])
ALCCONFIG.save()
for n in ("critical", "warning", "information"):
   setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: print("BOX", a[1:3])))
from pyalc7t import plattform, pyalc7tmain
if szen == "haengt":
   # Gerätethread hängt 60 s in einer Messung (wie ein blockierter Lesevorgang)
   from pyalc7t import alckanal
   alt = alckanal.cls_kanal.messung
   def lang(self):
      if getattr(self.alc7t, "name", "") == "Werkbank": time.sleep(60)
      return alt(self)
   alckanal.cls_kanal.messung = lang
alt_einr = plattform.einrichten
def einr(app):
   alt_einr(app)
   def los():
      app_ = QtWidgets.QApplication.instance()
      ui = [w for w in app_.topLevelWidgets() if w.isWindow() and w.isVisible() and w.windowTitle()]
      print("Fenster", [w.windowTitle() for w in ui], flush=True)
      if szen in ("quit", "haengt"):
         QtWidgets.QApplication.quit()       # wie ⌘Q / AppleEvent: kein do_Exit vorher
      elif szen == "close":
         for w in ui: w.close()
      elif szen == "aevent":
         print("PID", os.getpid(), flush=True)  # Test schickt quit-AppleEvent an diese PID
   QtCore.QTimer.singleShot(9000, los)
plattform.einrichten = einr
t0 = time.time()
import atexit; atexit.register(lambda: print("ENDE nach %.1f s" % (time.time()-t0), flush=True))
sys.argv = [sys.argv[0]]
pyalc7tmain.main()
