#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.3.1: Funde aus dem Test am echten Pi (Einrichtungsseite) – Gerätesuche in der Sprache
# der Seite, Bluetooth-Suchzeile ohne Modell-Vorauswahl, API-Token verdeckt mit Anzeigen/Kopieren.
# Mathias Akku-Werkzeug 0.9.3.1: findings of the test on the real Pi (setup page) – device search in the page's
# language, Bluetooth search row without model preselection, API token masked with show/copy.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import os
import sys
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))

from pyalc7t import texte as T          # noqa: E402


class TestPiEinrichtung0931(unittest.TestCase):

   def test_suche_in_seitensprache(self):
      # DE: Bluetooth-Zeile folgt der übergebenen Sprache, nicht der Programmsprache
      # EN: the Bluetooth row follows the given language, not the program language
      from pyalc7t import geraetesuche
      T.sprache_setzen("en")
      try:
         de = [p for p in geraetesuche.schnittstellen(hidliste=[], sprache_="de") if p["port"] == "ble:auto"]
         en = [p for p in geraetesuche.schnittstellen(hidliste=[], sprache_="en") if p["port"] == "ble:auto"]
      finally:
         T.sprache_setzen(None)
      if not de:
         self.skipTest("kein Treiber mit Bluetooth-Erkennung / no driver with Bluetooth detection")
      self.assertIn("sucht beim Verbinden", de[0]["beschreibung"])
      self.assertIn("searches when connecting", en[0]["beschreibung"])

   def test_einrichtung_suche_nimmt_sprache(self):
      import inspect
      from pyalc7t import einrichtung, httpdienst
      self.assertIn("sp", inspect.signature(einrichtung.Einrichtung.suche).parameters)
      with open(httpdienst.__file__, encoding="utf-8") as f:
         self.assertIn("e.suche(self._sp)", f.read())

   def test_webseite_ble_ohne_vorauswahl_und_token_verdeckt(self):
      from pyalc7t import webseiten as W
      h = W.EINRICHTUNG
      self.assertIn('p.port.startsWith("ble:") ? [] : p.vorschlag', h)
      self.assertIn('w_einr.modell_waehlen', h)
      self.assertIn('w_einr.modell_fehlt', h)
      self.assertIn('<input id="tok" type="password" readonly', h)
      self.assertIn('function tokKopieren()', h)
      self.assertNotIn('<code id="tok">', h)

   def test_neue_texte_in_beiden_sprachen(self):
      for k in ("modell_waehlen", "modell_fehlt", "token_anzeigen", "token_verbergen", "token_kopieren",
                "token_kopiert"):
         de, en = T.t("w_einr." + k, "de"), T.t("w_einr." + k, "en")
         self.assertNotEqual(de, "w_einr." + k)
         self.assertNotEqual(en, "w_einr." + k)
         self.assertNotEqual(de, en)


if __name__ == "__main__":
   unittest.main()
