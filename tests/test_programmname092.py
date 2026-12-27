# -*- coding: utf-8 -*-
"""
test_programmname092.py – Mac-App 0.9.2: Das Programm heißt „Mathias Akku-Werkzeug“ (EN „Mathias Akku-Werkzeug
(Mathias' battery tool)“). Der frühere Name darf in keiner ausgelieferten Datei mehr stehen – einzige Ausnahme: je
ein Hinweis „früher …“ im 0.9.2-Eintrag von CHANGELOG.md und CHANGELOG.en.md.
test_programmname092.py – Mac app 0.9.2: the program is called "Mathias Akku-Werkzeug". The former name must not
appear in any shipped file – only exception: one "formerly …" note each in the 0.9.2 entry of the changelogs.
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import re
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# DE: Nicht ausgeliefert: interne Doku, Sicherungen, Bauergebnisse, Fremdquellen. / EN: not shipped: internal etc.
AUSGENOMMEN = {"Doku", "Sicherungen", "dist", "build", "venv", "venv-win", "venv-linux", "Fremdquellen", "__pycache__",
               ".git", ".gradle", "Ergebnis", "ausgabe"}
BINAER = (".png", ".jpg", ".jpeg", ".gif", ".pdf", ".sqlite", ".apk", ".jar", ".class", ".dex", ".zip", ".icns",
          ".ico", ".dmg", ".pyc", ".ttf", ".otf", ".p12", ".img", ".deb", ".tgz", ".gz", ".amw", ".alc", ".so")
ALT = re.compile(r"kleines[\s_%20-]*Akku-Werkzeug|little\s+battery\s+tool", re.I)


class Programmname(unittest.TestCase):
   """Früherer Programmname in ausgelieferten Dateien. / former program name in shipped files."""

   def test_kein_alter_name(self):
      """Kein Vorkommen außer je einem Hinweis in den Changelogs. / no occurrence except one note per changelog."""
      funde = []
      for wurzel, ordner, dateien in os.walk(WURZEL):
         ordner[:] = [o for o in ordner if o not in AUSGENOMMEN]
         for d in dateien:
            if d.lower().endswith(BINAER) or d == os.path.basename(__file__):
               continue
            p = os.path.join(wurzel, d)
            try:
               with open(p, encoding="utf-8") as f:
                  text = f.read()
            except (UnicodeDecodeError, OSError):
               continue
            n = len(ALT.findall(text)) + (1 if ALT.search(d) else 0)
            rel = os.path.relpath(p, WURZEL)
            erlaubt = 1 if rel in ("CHANGELOG.md", "CHANGELOG.en.md") else 0
            if n > erlaubt:
               funde.append("%s (%d)" % (rel, n))
      self.assertEqual(funde, [])

   def test_changelog_hinweis_im_0_9_2_eintrag(self):
      """Der Hinweis auf den früheren Namen steht im 0.9.2-Eintrag. / the note is inside the 0.9.2 entry."""
      for n in ("CHANGELOG.md", "CHANGELOG.en.md"):
         with open(os.path.join(WURZEL, n), encoding="utf-8") as f:
            text = f.read()
         eintrag = text.split("## 0.9.2", 1)[1].split("\n## ", 1)[0]
         self.assertRegex(eintrag, ALT, n)
         self.assertTrue(text.startswith("# Mathias Akku-Werkzeug"), n)


if __name__ == "__main__":
   unittest.main()
