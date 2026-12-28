# -*- coding: utf-8 -*-
# Mac-App 0.9.1: Sprachdateien je Sprache (texte/<code>/), Rückfall en → de, dynamische Sprachliste, Prüfwerkzeug.
# Mac app 0.9.1: language files per language (texte/<code>/), fallback en → de, dynamic language list, checking tool.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
sys.path.insert(0, os.path.join(WURZEL, "werkzeuge"))

from pyalc7t import texte as T            # noqa: E402


class Grundaufbau(unittest.TestCase):
   def test_ordner_je_sprache(self):
      for code in ("de", "en"):
         p = os.path.join(T.ORDNER, code)
         self.assertTrue(os.path.isfile(os.path.join(p, "sprache.toml")), code)
         self.assertTrue(os.path.isfile(os.path.join(p, "katalog.toml")), code)
      # keine alten Paar-Dateien mehr direkt in texte/ / no old pair files directly in texte/
      self.assertEqual([n for n in os.listdir(T.ORDNER) if n.endswith(".toml")], [])

   def test_sprachen_und_pruefung(self):
      T.neu_laden()
      self.assertEqual(T.sprachen()[:2], ["de", "en"])
      self.assertNotIn("_vorlage", T.sprachen())
      self.assertEqual(T.pruefen(nur_keyed=False), [])

   def test_vorlage_aktuell(self):
      import sprachen_pruefen
      self.assertEqual(sprachen_pruefen.vorlage_schreiben(pruefen=True), [])

   def test_deutsche_reste_in_en(self):
      """Mac-App 0.9.2: keine deutschen Reste in EN-Ausgaben von Ladelotse, Restzeit und API-Programmnamen.
      0.9.2: no German remnants in English output of charging pilot, remaining time and API program names."""
      import sprachen_pruefen
      self.assertEqual(sprachen_pruefen.deutsche_reste(), [])
      # der Prüfer selbst erkennt Reste / the checker itself detects remnants
      self.assertTrue(sprachen_pruefen._RE_DEUTSCH.search("dauert etwa 1 h länger"))
      self.assertTrue(sprachen_pruefen._RE_DEUTSCH.search("total 3,5–9 h"))

   def test_pruefwerkzeug(self):
      r = subprocess.run([sys.executable, os.path.join(WURZEL, "werkzeuge", "sprachen_pruefen.py")],
                         capture_output=True, text=True, timeout=120)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
      self.assertIn("In Ordnung", r.stdout)


class WeitereSprache(unittest.TestCase):
   """Eine dritte Sprache „fr“ in einem Ersatzordner. / a third language "fr" in a temporary folder."""

   def setUp(self):
      self.alt = T.ORDNER
      self.tmp = tempfile.mkdtemp()
      neu = os.path.join(self.tmp, "texte")
      shutil.copytree(self.alt, neu, ignore=shutil.ignore_patterns("_vorlage"))
      fr = os.path.join(neu, "fr")
      os.makedirs(fr)
      with open(os.path.join(fr, "sprache.toml"), "w", encoding="utf-8") as f:
         f.write('[sprache]\ncode = "fr"\nname = "Français"\nname_de = "Französisch"\nname_en = "French"\n'
                 'dezimal = ","\ndatum = "%d/%m/%Y"\n')
      with open(os.path.join(fr, "katalog.toml"), "w", encoding="utf-8") as f:
         f.write('[nav]\nakkus = "Batteries (fr)"\n[begriffe]\nakkus = "batteries"\n'
                 '[konto]\nsprache_eigen = "Langue"\n')                    # Mac-App 0.9.3
      with open(os.path.join(fr, "uebersetzung_api.toml"), "w", encoding="utf-8") as f:
         f.write('[uebersetzung]\n"Lagerladung" = "Charge de stockage"\n')
      T.ORDNER = neu
      T.neu_laden()

   def tearDown(self):
      T.ORDNER = self.alt
      T.neu_laden()
      T.sprache_setzen(None)
      shutil.rmtree(self.tmp, ignore_errors=True)

   def test_sprachwahl_beschriftung093(self):
      """Mac-App 0.9.3: „Sprache / Language“ in de/en, bei Französisch mit „/ Langue“; Liste nur mit Eigennamen.
      0.9.3: "Sprache / Language" in de/en, with "/ Langue" for French; list with native names only."""
      self.assertEqual(T.t("konto.sprache", "de"), "Sprache / Language")
      self.assertEqual(T.t("konto.sprache", "en"), "Sprache / Language")
      self.assertEqual(T.t("konto.sprache", "fr"), "Sprache / Language / Langue")
      for anzeige in ("de", "en", "fr"):
         self.assertEqual(dict(T.sprachen_liste(anzeige)), {"de": "Deutsch", "en": "English", "fr": "Français"})
      self.assertEqual(T.sprachwahl_beschriftung(""), "Sprache / Language")
      self.assertEqual(T.sprachwahl_beschriftung("Language"), "Sprache / Language")

   def test_liste_und_rueckfall(self):
      self.assertEqual(T.sprachen(), ["de", "en", "fr"])
      self.assertIn(("fr", "Français"), T.sprachen_liste("de"))        # 0.9.3: nur Eigenname / native name only
      self.assertEqual(T.t("nav.akkus", "fr"), "Batteries (fr)")
      # fehlt im Französischen → Englisch / missing in French → English
      self.assertEqual(T.t("nav.lotse", "fr"), T.t("nav.lotse", "en"))
      self.assertEqual(T.uebersetzen("Lagerladung", "fr"), "Charge de stockage")
      self.assertEqual(T.uebersetzen("Kapazitätstest", "fr"), "Capacity test")
      self.assertEqual(T.Zahl(1.25, 2).text("fr"), "1,25")
      self.assertEqual(T.sprache_pruefen("fr-CA"), "fr")
      self.assertEqual(T.sprache_pruefen("French"), "fr")
      self.assertEqual(T.sprache_pruefen("it"), "de")
      self.assertEqual(T.pruefen(), [])                       # fehlende fr-Schlüssel sind kein Fehler
      b = T.sprachbericht()["fr"]
      self.assertGreater(len(b["fehlend"]), 100)
      self.assertEqual(b["ueberzaehlig"], [])
      k = T.katalog_json()
      self.assertIn("fr", k)
      self.assertEqual([s["code"] for s in k["sprachen"]], ["de", "en", "fr"])
      self.assertEqual(k["fr"], {"nav.akkus": "Batteries (fr)", "begriffe.akkus": "batteries",
                                "konto.sprache_eigen": "Langue",                       # Mac-App 0.9.3
                                "konto.sprache": "Sprache / Language / Langue"})

   def test_fehler_ueberzaehlig_und_platzhalter(self):
      with open(os.path.join(T.ORDNER, "fr", "web.toml"), "w", encoding="utf-8") as f:
         f.write('[gibtsnicht]\nx = "y"\n[konto]\nsprache_gespeichert = "ok {falsch}"\n')
      T.neu_laden()
      f = T.pruefen()
      self.assertTrue(any("überzählig in fr" in x for x in f), f)
      self.assertTrue(any("Platzhalter ungleich (fr): konto.sprache_gespeichert" in x for x in f), f)

   def test_api_sprache(self):
      from pyalc7t import api_texte as AT
      self.assertEqual(AT.sprache("fr-FR,fr;q=0.9,en;q=0.5"), "fr")
      self.assertEqual(AT.sprache("it-IT,en;q=0.5"), "en")
      self.assertEqual(AT.sprache("", "fr"), "fr")
      self.assertEqual(AT.sprache("", "xx"), "de")


if __name__ == "__main__":
   unittest.main()
