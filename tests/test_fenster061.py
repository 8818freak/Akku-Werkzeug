# Mac-App 0.6.1: Fenstergedächtnis am echten Beenden-Weg (main() mit Emulator, eigenes HOME, nie echte Schnittstelle).
# 0.6.1: window memory on the real quit path (real main() with emulator, own HOME, never a real port).
import os, re, subprocess, sys, tempfile, time, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HIER), "src")


def lauf(home, szenario, cocoa=False):
   env = dict(os.environ, HOME=home, PYTHONPATH=SRC)
   if not cocoa:
      # großer Offscreen-Bildschirm: das Hauptfenster ist größer als die üblichen 800×800
      # large offscreen screen: the main window is larger than the default 800×800
      env["QT_QPA_PLATFORM"] = "offscreen:configfile=" + os.path.join(HIER, "daten", "offscreen_gross.json")
   p = subprocess.run([sys.executable, "-u", os.path.join(HIER, "hilfe_fenster061.py"), szenario],
                      env=env, capture_output=True, text=True, timeout=90)
   return p.returncode, p.stdout + p.stderr


def lage(aus):
   m = re.search(r"LAGE (-?\d+) (-?\d+)", aus)
   return (int(m.group(1)), int(m.group(2))) if m else None


class Fenstergedaechtnis(unittest.TestCase):

   def test_gedrosselt_gespeichert_auch_ohne_beenden(self):
      """Verschieben → nach 1 s auf der Platte, auch wenn das Programm danach hart endet; Neustart stellt her."""
      with tempfile.TemporaryDirectory() as home:
         rc, aus = lauf(home, "verschieben")
         self.assertIn("AUF_PLATTE True", aus, aus[-1500:])
         rc, aus = lauf(home, "lage")
         self.assertEqual(lage(aus), (300, 200), aus[-1500:])

   def test_quit_wie_befehl_q(self):
      """quit (⌘Q/AppleEvent-Weg mit os._exit) sofort nach dem Verschieben: Lage bleibt; alte „position“ stört nicht."""
      with tempfile.TemporaryDirectory() as home:
         rc, aus = lauf(home, "quit")
         self.assertEqual(rc, 0, aus[-1500:])
         rc, aus = lauf(home, "lage")
         self.assertEqual(lage(aus), (300, 200), aus[-1500:])

   # Mac-App 0.6.2: Test mit echter Cocoa-Plattform und AppleEvent entfernt – Tests nie sichtbar (nur offscreen)
   # 0.6.2: real-Cocoa/AppleEvent test removed – tests never visible (offscreen only)
