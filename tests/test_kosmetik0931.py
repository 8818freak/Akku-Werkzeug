#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.3.1: kosmetische Funde des ersten Windows-Tests (VM-Test_0.9.3.1-1.md) – deutsche Reste
# bei English: Vorlagenkatalog, Vergleich, Treibertest (Schreibtest, Prüfpunkte), Treiberdateien, Sicherung,
# AGFEO-Liste, Schnittstelle (Lotse-Pläne); dazu Fenstertitel „Kanal-Konfiguration“ und Pi-Karten-LIESMICH.
# Mathias Akku-Werkzeug 0.9.3.1: cosmetic findings of the first Windows test – German leftovers with English.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import glob
import os
import sys
import tomllib
import types
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))

from pyalc7t import texte as T          # noqa: E402

# Prüfpunkt-Texte, die in beiden Sprachen gleich lauten / check point texts identical in both languages
GLEICH = {"ELVjournal", "10 mA", "8 mA · 10 mA", "ALMWIN, PMess4Win", "ChargeProfessional, ELVjournal 3/2009"}


class _Sprache(unittest.TestCase):
   """Jeder Test läuft auf Englisch und stellt danach die Sprache zurück. / each test runs in English."""

   def setUp(self):
      T.sprache_setzen("en")

   def tearDown(self):
      T.sprache_setzen(None)


class TestKosmetik0931(_Sprache):

   def test_pruefpunkte_uebersetzt(self):
      # DE: jede Frage/Quelle/App-Angabe der Prüfpunkte hat eine englische Fassung
      # EN: every question/source/app value of the check points has an English version
      fehlt = []
      for f in sorted(glob.glob(os.path.join(WURZEL, "src", "pyalc7t", "treiber", "*.toml"))):
         with open(f, "rb") as fh:
            d = tomllib.load(fh)
         for p in d.get("pruefpunkte", []):
            for k in ("frage", "quellen", "app"):
               v = p.get(k)
               if v and v not in GLEICH and T.uebersetzen(v, "en") == v:
                  fehlt.append("%s %s: %s" % (os.path.basename(f), k, v))
      self.assertEqual(fehlt, [])

   def test_schreibtest_text(self):
      self.assertTrue(T.uebersetzen(T.t("c_treibertest.st_cnenn", "de")).startswith("Change the nominal capacity"))
      self.assertEqual(T.uebersetzen(T.t("c_treiberdatei.gp_nein", "de")), "not cross-checked")

   def test_vorlagenkatalog_englisch(self):
      from pyalc7t import akkukatalog as K
      v = None
      for kid in ("yuasa-ytz10s-pb-9100", "yuasa-np17-12i-pb-17000"):
         v = K.vorlage(kid)
         if v:
            break
      self.assertIsNotNone(v)
      h = K.html(v)
      for wort in ("Kennung", "Hersteller", "Nennspannung", "Mitgelieferte Akkuvorlagen", "Sammlung:", "Blei-Technik"):
         self.assertNotIn(wort, h)
      self.assertIn("Supplied battery templates", h)
      # Deutsch unverändert / German unchanged
      T.sprache_setzen("de")
      h = K.html(v)
      self.assertIn("Hersteller", h)
      self.assertIn("Mitgelieferte Akkuvorlagen", h)

   def test_vergleich_zahl_und_hinweis(self):
      from pyalc7t import vergleich as V
      self.assertEqual(V._z(1.25, 1), "1.2" if "%.1f" % 1.25 == "1.2" else "1.3")
      self.assertEqual(T.uebersetzen(T.KText("c_vergleich.keine_messung")), T.t("c_vergleich.keine_messung", "en"))
      T.sprache_setzen("de")
      self.assertIn(",", V._z(1.5, 1))

   def test_sicherung_art(self):
      from pyalc7t import sicherung as SI
      self.assertEqual(str(SI.ZUSATZ_NAMEN[""]), "automatisch")             # gespeicherter Wert / stored value
      self.assertEqual(T.uebersetzen(SI.ZUSATZ_NAMEN[""]), T.t("vm093c.automatisch", "en"))

   def test_agfeo_liste(self):
      from pyalc7t import mqttdienst as M
      bild = dict(geraete=[dict(id="g1", name="ALC 7000", modell="ALC 7000", kanaele=[dict(nr=1)])])
      de = M.agfeo_text(M.agfeo_tabelle(bild))
      en = M.agfeo_text(M.agfeo_tabelle(bild, sprache_="en"), sprache_="en")
      self.assertIn(T.t("c_mqttdienst.datenpunkttyp", "de"), de)            # Vorgabe Deutsch / default German
      self.assertIn(T.t("c_mqttdienst.datenpunkttyp", "en"), en)
      self.assertNotIn(T.t("c_mqttdienst.datenpunkttyp", "de"), en)

   def test_plan_sprache(self):
      from pyalc7t import httpdienst as H
      x = dict(status_text="wartet", status_text_en="waiting", kanal_text="Kanal 1", kanal_text_en="channel 1",
               zweck_name="Voll machen", zweck_name_en="Fill up")
      H._Handler._plan_sprache(types.SimpleNamespace(_en=True), x)
      self.assertEqual((x["status_text"], x["kanal_text"], x["zweck_name"]), ("waiting", "channel 1", "Fill up"))
      self.assertEqual(x["status_text_en"], "waiting")                       # Felder bleiben / fields stay
      y = dict(status_text="wartet", status_text_en="waiting")
      H._Handler._plan_sprache(types.SimpleNamespace(_en=False), y)
      self.assertEqual(y["status_text"], "wartet")

   def test_kanal_konfiguration(self):
      self.assertEqual(T.t("c_alcwidgets.kanal_konfiguration", "de"), "Kanal-Konfiguration")
      self.assertEqual(T.uebersetzen("Kanal-Konfiguration", "en"), "Channel configuration")


if __name__ == "__main__":
   unittest.main()
