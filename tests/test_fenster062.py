# Mac-App 0.6.2: Fensterlage auf einem zweiten Bildschirm links (negative Koordinaten, andere Skalierung) – mit dem
# echten Startablauf (Hauptfenster zeigt sich vor dem Öffnen der Einstellungen), Einpassen teilweise verdeckter
# Fenster, keine Automatik in der Ruhezeit. Nur Emulator, eigenes HOME.
# 0.6.2: window position on a second screen to the left (negative coordinates, other scale) with the real start
# order; fitting partly hidden windows; no autosave during the quiet time. Emulator only, own HOME.
import json, os, re, subprocess, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HIER), "src")
sys.path.insert(0, SRC)
ZWEI = "offscreen:configfile=" + os.path.join(HIER, "daten", "offscreen_zwei.json")


def lauf(home, szenario, ziel="300,200"):
   env = dict(os.environ, HOME=home, PYTHONPATH=SRC, QT_QPA_PLATFORM=ZWEI, AKKU_TEST_ZIEL=ziel)
   p = subprocess.run([sys.executable, "-u", os.path.join(HIER, "hilfe_fenster061.py"), szenario],
                      env=env, capture_output=True, text=True, timeout=90)
   return p.returncode, p.stdout + p.stderr


def lage(aus):
   m = re.search(r"LAGE (-?\d+) (-?\d+)", aus)
   return (int(m.group(1)), int(m.group(2))) if m else None


class Zweischirm(unittest.TestCase):

   def test_links_negativ_wiederhergestellt(self):
      """Hauptfenster auf den linken Schirm (x < 0), Ende wie ⌘Q, Neustart: wieder dort (echte Startreihenfolge)."""
      with tempfile.TemporaryDirectory() as home:
         rc, aus = lauf(home, "quit", "-2400,300")
         self.assertEqual(rc, 0, aus[-1500:])
         rc, aus = lauf(home, "lage")
         l = lage(aus)
         # Offscreen-Plattform: beim Schirmwechsel bis 2 px Rahmenversatz / up to 2 px frame offset offscreen
         self.assertIsNotNone(l, aus[-1500:])
         self.assertLessEqual(abs(l[0] + 2400) + abs(l[1] - 300), 4, aus[-1500:])

   def test_alter_stand_ohne_rahmen(self):
      """Stand aus 0.6.1 (nur saveGeometry) auf dem linken Schirm wird ebenfalls dort wiederhergestellt."""
      with tempfile.TemporaryDirectory() as home:
         rc, aus = lauf(home, "quit", "-2400,300")
         datei = os.path.join(home, "Library", "Application Support", "pyalc7t", "pyalc7t1")
         d = json.load(open(datei))
         z = d["pyalc7t_fenster_cls_ui"]
         d["pyalc7t_fenster_cls_ui"] = {k: v for k, v in z.items() if k in ("geo", "schirm", "reiter")}
         json.dump(d, open(datei, "w"))
         rc, aus = lauf(home, "lage")
         l = lage(aus)
         # Offscreen-Plattform: beim Schirmwechsel bis 2 px Rahmenversatz / up to 2 px frame offset offscreen
         self.assertIsNotNone(l, aus[-1500:])
         self.assertLessEqual(abs(l[0] + 2400) + abs(l[1] - 300), 4, aus[-1500:])


class Einpassen(unittest.TestCase):
   """Zahlen vom echten Mac: Retina 1792×1120 (verfügbar ab y 31), links 2560×1440 bei x −2560."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtCore
      cls.Q = QtCore
      cls.schirme = [QtCore.QRect(0, 31, 1792, 1089), QtCore.QRect(-2560, 31, 2560, 1409)]

   def test_zwei_drittel_draussen_wird_eingepasst(self):
      from pyalc7t import fenster as F
      r = self.Q.QRect(796, 525, 1500, 982)
      self.assertFalse(F.lage_brauchbar(r, self.schirme))
      n = F.einpassen(r, self.schirme)
      self.assertTrue(F.lage_brauchbar(n, self.schirme), n)
      self.assertTrue(self.schirme[0].contains(n), n)
      self.assertEqual((n.width(), n.height()), (1500, 982))

   def test_links_ist_brauchbar(self):
      from pyalc7t import fenster as F
      self.assertTrue(F.lage_brauchbar(self.Q.QRect(-2522, 397, 1500, 982), self.schirme))

   def test_zu_gross_wird_verkleinert(self):
      from pyalc7t import fenster as F
      n = F.einpassen(self.Q.QRect(100, 100, 2400, 1500), self.schirme)
      self.assertTrue(self.schirme[0].contains(n), n)
      self.assertLess(n.height(), 1089)


if __name__ == "__main__":
   unittest.main()
