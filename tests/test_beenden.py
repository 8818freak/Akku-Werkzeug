# Mac-App 3.2.2: Programmende ohne Absturz („QThread: Destroyed while thread is still running“).
# quit without crash. Läuft das echte main() in einem eigenen Prozeß mit Emulatoren (nie echte Schnittstelle).
import os, subprocess, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HIER), "src")


def lauf(szenario):
   with tempfile.TemporaryDirectory() as home:
      env = dict(os.environ, HOME=home, PYTHONPATH=SRC, QT_QPA_PLATFORM="offscreen")
      p = subprocess.run([sys.executable, "-u", os.path.join(HIER, "hilfe_beenden.py"), szenario],
                         env=env, capture_output=True, text=True, timeout=90)
      return p.returncode, p.stdout + p.stderr


class Beenden(unittest.TestCase):

   def pruefe(self, szenario):
      rc, aus = lauf(szenario)
      self.assertEqual(rc, 0, aus[-2000:])
      self.assertNotIn("QThread: Destroyed", aus)
      self.assertIn("Fenster", aus)
      return aus

   def test_quit_wie_befehl_q_und_appleevent(self):
      self.pruefe("quit")

   def test_fenster_schliessen(self):
      self.pruefe("close")

   def test_haengender_thread_harter_ausstieg(self):
      aus = self.pruefe("haengt")
      self.assertIn("harter Ausstieg", aus)


if __name__ == "__main__":
   unittest.main()
