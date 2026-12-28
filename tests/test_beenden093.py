# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (B1 aus dem Windows-Test): Absturz beim normalen Schließen (etwa jedes fünfte Mal, erster Start mit
# offenem Hilfefenster). Prüft: (1) 20 echte Programmläufe in je eigenem Prozeß (erster Start → Hilfefenster offen,
# Schnellstart-Vorschläge mit Fokus, dann Hauptfenster schließen) enden mit Rückgabe 0 ohne Signal, und vor dem harten
# Ausstieg ist kein Fenster mehr sichtbar, der Zeitgeber steht; (2) plattform.hart_beenden ruft unter Windows
# TerminateProcess (nachgebildet), sonst nichts; (3) das Modell der Akkunummer-Vorschläge gehört dem Vorschlagsobjekt.
# Emulator über ein Pseudo-Terminal, nie eine echte Schnittstelle; eigenes HOME; offscreen.
# Mac app 0.9.3 (B1 from the Windows test): crash at normal close. Checks 20 real runs in own processes (rc 0, no
# signal, no visible window and stopped timer before the hard exit), TerminateProcess on (simulated) Windows, and the
# completer model's owner.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os, subprocess, sys, tempfile, types, unittest
from concurrent.futures import ThreadPoolExecutor

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HIER), "src")
sys.path.insert(0, SRC)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DURCHLAEUFE = 20


def lauf(szenario):
   """Ein echter Programmlauf in eigenem Prozeß mit eigenem HOME. / one real program run in an own process."""
   basis = os.environ["HOME"]
   with tempfile.TemporaryDirectory(dir=basis) as home:
      env = dict(os.environ, HOME=home, PYTHONPATH=SRC, QT_QPA_PLATFORM="offscreen")
      p = subprocess.run([sys.executable, "-u", os.path.join(HIER, "hilfe_beenden093.py"), szenario],
                         env=env, capture_output=True, text=True, timeout=120)
      return p.returncode, p.stdout + p.stderr


class Beenden093(unittest.TestCase):

   def test_zwanzig_mal_schliessen_mit_hilfefenster(self):
      szen = ["vorschlag" if i % 2 else "schliessen" for i in range(DURCHLAEUFE)]
      with ThreadPoolExecutor(4) as ex:
         erg = list(ex.map(lauf, szen))
      for i, (rc, aus) in enumerate(erg):
         with self.subTest(lauf=i, szenario=szen[i]):
            # rc < 0 = Signal (SIGSEGV, SIGILL, SIGABRT …) / rc < 0 = signal
            self.assertEqual(rc, 0, aus[-2500:])
            self.assertIn("Hilfe", aus.split("Fenster", 1)[1].splitlines()[0], aus[-1500:])   # Hilfefenster war offen
            self.assertIn("ABBAU sichtbar []", aus)
            self.assertIn("ABBAU hilfe zu", aus)
            self.assertIn("ABBAU zeitgeber gestoppt", aus)
            self.assertNotIn("QThread: Destroyed", aus)
            self.assertNotIn("ENDE ohne harten Ausstieg", aus)

   def test_hart_beenden_windows_terminateprocess(self):
      from pyalc7t import plattform
      aufrufe = []
      k32 = types.SimpleNamespace()
      k32.GetCurrentProcess = type("F", (), {"restype": None, "__call__": lambda self: 4711})()
      k32.TerminateProcess = type("F", (), {"argtypes": None,
                                            "__call__": lambda self, h, rc: aufrufe.append((h, rc))})()
      import ctypes
      alt_win, alt_dll = plattform.ist_windows, getattr(ctypes, "windll", None)
      try:
         plattform.ist_windows = lambda: True
         ctypes.windll = types.SimpleNamespace(kernel32=k32)
         plattform.hart_beenden(3)
      finally:
         plattform.ist_windows = alt_win
         if alt_dll is None:
            del ctypes.windll
         else:
            ctypes.windll = alt_dll
      self.assertEqual(aufrufe, [(4711, 3)])
      # Mac/Linux: nichts / nothing
      plattform.hart_beenden(0)

   def test_vorschlagsmodell_hat_eltern(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import akkudb
      alt = akkudb._akkuliste
      akkudb._akkuliste = lambda: []
      try:
         feld = QtWidgets.QLineEdit()
         comp = akkudb.akku_vervollstaendiger(feld)
         self.assertIs(comp.model().parent(), comp)
         self.assertIs(feld.completer(), comp)
      finally:
         akkudb._akkuliste = alt


if __name__ == "__main__":
   unittest.main()
