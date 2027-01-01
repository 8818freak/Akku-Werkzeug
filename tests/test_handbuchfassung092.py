# -*- coding: utf-8 -*-
"""
test_handbuchfassung092.py – Mac-App 0.9.2: Handbücher tragen immer die Programmfassung (Befund Windows-Test 0.9.1).
test_handbuchfassung092.py – Mac app 0.9.2: manuals always carry the program version (finding of Windows test 0.9.1).
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import shutil
import sys
import tempfile
import unittest

P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(P, "werkzeuge"))
import handbuch_fassung as hf  # noqa: E402


class HandbuchFassung(unittest.TestCase):
   """Fassungsstellen in allen sechs Handbüchern. / version spots in all six manuals."""

   def test_alle_handbuecher_aktuell(self):
      """Jede Fassungsstelle = MAC_VERSION. / every version spot = MAC_VERSION."""
      src = os.path.join(P, "src")
      # 0.9.3: dazu das Ladelexikon DE/EN (Manual/lexikon) / plus the charging lexicon DE/EN
      self.assertEqual(len(hf.handbuecher(src)), 8)
      self.assertEqual(hf.abweichungen(src, hf.programmfassung(src)), [])

   def test_kurzbeschreibung_aktuell(self):
      """Mac-App 0.9.4: Kurzbeschreibung DE/EN trägt Fassung und Stand wie die Handbücher.
      0.9.4: the short description DE/EN carries version and date like the manuals."""
      src = os.path.join(P, "src")
      kb = hf.weitere(src)
      self.assertEqual([os.path.basename(p) for p in kb], ["kurzbeschreibung.de.html", "kurzbeschreibung.en.html"])
      for p in kb:
         with open(p, encoding="utf-8") as f:
            t = f.read()
         self.assertTrue(hf.SPAN.search(t), p)
         self.assertTrue(hf.STAND.search(t), p)
      self.assertEqual(hf.abweichungen(src, hf.programmfassung(src)), [])
      self.assertEqual(hf.stand_fehler(src), [])

   def test_setzen_in_kopie(self):
      """Setzen ändert nur die Stellen, Prüfen erkennt Abweichung. / setting changes only the spots; check detects."""
      tmp = tempfile.mkdtemp()
      try:
         d = os.path.join(tmp, "pyalc7t", "Manual", "x")
         os.makedirs(d)
         with open(os.path.join(tmp, "pyalc7t", "alccore.py"), "w", encoding="utf-8") as f:
            f.write('MAC_VERSION="1.2.3"\n')
         h = os.path.join(d, "x.de.html")
         with open(h, "w", encoding="utf-8") as f:
            f.write('<p>Fassung <span class="fassung">0.9.0</span> · seit 0.9.0</p>')
         self.assertEqual(hf.main(["--pruefen", tmp]), 1)
         self.assertEqual(hf.main([tmp]), 0)
         with open(h, encoding="utf-8") as f:
            self.assertEqual(f.read(), '<p>Fassung <span class="fassung">1.2.3</span> · seit 0.9.0</p>')
         self.assertEqual(hf.main(["--pruefen", tmp]), 0)
      finally:
         shutil.rmtree(tmp)


if __name__ == "__main__":
   unittest.main()
