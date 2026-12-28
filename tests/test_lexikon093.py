# -*- coding: utf-8 -*-
"""
test_lexikon093.py – Mac-App 0.9.3: Ladelexikon (Quelle, Hilfeseiten, CMS-Selbsttest, Glossar-Verweise).
test_lexikon093.py – Mac app 0.9.3: charging lexicon (source, help pages, CMS self-check, glossary links).

Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import re
import sys
import unittest

P = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(P, "werkzeuge"))
import lexikon_erzeugen as L  # noqa: E402

MANUAL = os.path.join(P, "src", "pyalc7t", "Manual")


def _anker(pfad):
   """Alle id-Anker einer HTML-Datei. / all id anchors of an HTML file."""
   with open(pfad, encoding="utf-8") as f:
      return set(re.findall(r'\sid="([^"]+)"', f.read()))


class Lexikon(unittest.TestCase):
   """Quelle und Ausgaben des Ladelexikons. / source and outputs of the charging lexicon."""

   @classmethod
   def setUpClass(cls):
      cls.d = L.laden()

   def test_quelle_fehlerfrei(self):
      """Die Verweise, die Pflichtfelder und die alte Rechtschreibung der Quelle stimmen.
      the references, the required fields and the old spelling of the source are correct."""
      fehler, _ = L.pruefen(self.d)
      self.assertEqual(fehler, [])
      self.assertTrue(80 <= len(self.d["begriff"]) <= 120, len(self.d["begriff"]))
      self.assertEqual(set(b["kat"] for b in self.d["begriff"]), set(self.d["kategorien"]))

   def test_rechtschreibpruefung_greift(self):
      """Die Prüfung erkennt neue Rechtschreibung. / the check detects reformed spelling."""
      d = {"kategorien": {"k": {}}, "quellen": {}, "begriff": [
         {"id": "x", "kat": "k", "de": {"name": "X", "kurz": "Er muss.", "text": "Kurzschluss, dass"},
          "en": {"name": "X", "kurz": "k", "text": "t"}}]}
      fehler, _ = L.pruefen(d)
      self.assertEqual(len([f for f in fehler if "Rechtschreibung" in f]), 3)

   def test_cms_selbsttest(self):
      """Die beiden CMS-Seiten bestehen den Selbsttest, und der Selbsttest findet eingebaute Fehler.
      both CMS pages pass the self-check, and the self-check finds the planted faults."""
      for sp in ("de", "en"):
         self.assertEqual(L.cms_pruefen(L.cms_seite(self.d, sp, "9.9.9", "2026-12-27")), [])
      schlecht = '<p class="x">−ΔU → </p><img src="a.png" width="10">'
      f = " ".join(L.cms_pruefen(schlecht))
      for teil in ("<p>", "class", "U+2212", "U+2192", "cp1252", "max-width"):
         self.assertIn(teil, f)

   def test_hilfeseiten_anker(self):
      """Hilfeseiten DE/EN: jeder interne Verweis hat ein Ziel, jeder Begriff einen Anker. / every link has a target."""
      for sp in ("de", "en"):
         h = L.html_seite(self.d, sp, "9.9.9", "2026-12-27")
         ids = set(re.findall(r'\sid="([^"]+)"', h))
         for ziel in re.findall(r'href="#([^"]+)"', h):
            self.assertIn(ziel, ids, (sp, ziel))
         for b in self.d["begriff"]:
            self.assertIn(b["id"], ids)
         self.assertIn('<span class="fassung">9.9.9</span>', h)
         self.assertTrue(os.path.exists(os.path.join(MANUAL, "lexikon", "lexikon.%s.html" % sp)))

   def test_glossar_verweist_aufs_lexikon(self):
      """Die Verweise aus dem Glossar der Bedienungsanleitung in das Lexikon treffen vorhandene Anker.
      the links from the user manual glossary into the lexicon hit existing anchors."""
      for sp in ("de", "en"):
         with open(os.path.join(MANUAL, "bedienung", "bedienung.%s.html" % sp), encoding="utf-8") as f:
            text = f.read()
         ziele = re.findall(r'href="\.\./lexikon/lexikon\.%s\.html(?:#([^"]*))?"' % sp, text)
         self.assertGreaterEqual(len(ziele), 9, sp)
         ids = _anker(os.path.join(MANUAL, "lexikon", "lexikon.%s.html" % sp))
         for z in ziele:
            if z:
               self.assertIn(z, ids, (sp, z))

   def test_dateinamen(self):
      """PDF-Namen wie Handbücher bzw. Archiv. / PDF names like the manuals and the archive."""
      self.assertEqual(L.pdf_name("0.9.3", "2026-12", "en"), "Mathias Akku-Werkzeug Ladelexikon V 0.9.3 [EN] 2026-12.pdf")
      self.assertEqual(L.archiv_name("0.9.3", "2026-12", "de"),
                       "Mathias Akku-Werkzeug Ver. 0.9.3 Ladelexikon 2026-12-#00-00#.pdf")


class Einbindung093(unittest.TestCase):
   """Mac-App 0.9.3: Ladelexikon im Hilfemenü (HTML + zwei PDFs) und Weiterleitung /hilfe/lexikon im Webserver.
   0.9.3: charging lexicon in the help menu (HTML + two PDFs) and /hilfe/lexikon redirect in the web server."""
   def test_menue_und_titel(self):
      sys.path.insert(0, os.path.join(P, "src"))
      from pyalc7t import pyalc7tmain as M
      self.assertEqual(M.HANDBUCH_TITEL["lexikon"], "Ladelexikon")
      self.assertIn(("Ladelexikon (PDF)", "lexikon", "de"), M.HANDBUECHER_MENUE)
      self.assertIn(("Charging lexicon (PDF, English)", "lexikon", "en"), M.HANDBUECHER_MENUE)
      self.assertEqual(M.hilfe_datei("lexikon").split(".")[0], "lexikon")
      for sp in ("de", "en"):
         self.assertTrue(os.path.exists(os.path.join(P, "src", "pyalc7t", "Manual", "lexikon", "lexikon.%s.html" % sp)))

   def test_weiterleitung(self):
      with open(os.path.join(P, "src", "pyalc7t", "httpdienst.py"), encoding="utf-8") as f:
         self.assertIn('("lexikon",): "/hilfe/lexikon/lexikon.%s.html" % sp', f.read())


if __name__ == "__main__":
   unittest.main()
