#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.3.1: kosmetische Funde des zweiten Windows-Tests (VM-Test_0.9.3.1-2.md) – Vorlagenkatalog
# (Kennungen und Dezimalzeichen), Beispieltexte in Eingabefeldern, „Channel unsuitable: …“, „Blei“ in der Schnittstelle,
# Restzeit-Zeile der Kachel, Größe und Datum in der Sicherungsliste.
# Mathias Akku-Werkzeug 0.9.3.1: cosmetic findings of the second Windows test.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import os
import sys
import types
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))

from pyalc7t import texte as T          # noqa: E402


class _Englisch(unittest.TestCase):
   """Jeder Test läuft auf Englisch und stellt danach die Sprache zurück. / each test runs in English."""

   def setUp(self):
      T.sprache_setzen("en")

   def tearDown(self):
      T.sprache_setzen(None)


class TestVorlagenkatalog(_Englisch):

   def _vorlage(self):
      from pyalc7t import akkukatalog as K
      v = K.vorlage("yuasa-ytz10s-pb-9100")
      if v is None:
         self.skipTest("Vorlage fehlt / template missing")
      return K, v

   def test_englisch_ohne_kennungen_und_komma(self):
      K, v = self._vorlage()
      h = K.html(v)
      zellen = [z for z in h.split("<tr>") if "<td" in z]
      werte = " | ".join(zellen)
      # DE: gespeicherte Kennungen erscheinen nicht mehr roh als Wert / stored identifiers no longer shown raw
      self.assertNotIn("<td>agm</td>", werte)
      self.assertNotIn("<td>datenblatt</td>", werte)
      self.assertIn("<td>0.9 A</td>", werte)
      self.assertIn("<td>14.4 V</td>", werte)
      self.assertNotIn("0,9 A", werte)

   def test_deutsch_mit_komma(self):
      K, v = self._vorlage()
      T.sprache_setzen("de")
      werte = K.html(v)
      self.assertIn("<td>0,9 A</td>", werte)
      self.assertIn("<td>14,4 V</td>", werte)
      self.assertNotIn("<td>agm</td>", werte)

   def test_fz_ab_werk_deutsch(self):
      # DE: gespeicherte deutsche Hinweise rufen _fz ohne Sprache auf – bleibt Komma
      # EN: stored German notes call _fz without a language – stays a comma
      from pyalc7t import akkukatalog as K
      self.assertEqual(K._fz(0.9), "0,9")
      self.assertEqual(K._fz(0.9, "en"), "0.9")


class TestBeispieltexte(_Englisch):

   def test_katalog(self):
      self.assertEqual(T.t("kosm0931b.beispiel_anlage", "en"), "e.g. 192.168.1.2")
      self.assertTrue(T.t("kosm0931b.beispiel_hersteller", "en").startswith("e.g. "))
      self.assertTrue(T.t("kosm0931b.beispiel_anlage", "de").startswith("z. B. "))

   def test_nicht_mehr_im_code(self):
      for datei in ("schnittstellendialog.py", "akkudb.py"):
         with open(os.path.join(WURZEL, "src", "pyalc7t", datei), encoding="utf-8") as f:
            self.assertNotIn('setPlaceholderText("z. B.', f.read(), datei)


class TestSchnittstelle(_Englisch):

   def test_ungeeignet_grund_englisch(self):
      from pyalc7t import api_texte as AT
      de = T.t("vm093i.u_ungeeignet", "de") % T.t("vm093i.u_nicht_verb", "de")
      e = AT.en(de)
      self.assertEqual(e, T.t("vm093i.u_ungeeignet", "en") % T.t("vm093i.u_nicht_verb", "en"))
      self.assertNotIn("Gerät", e)

   def test_schnellvorlage_akkutyp_name(self):
      from pyalc7t import schnellvorlagen as SV
      v = next((x for x in SV.laden() if x.get("akkutyp") == "blei"), None)
      if v is None:
         self.skipTest("keine Blei-Vorlage / no lead-acid template")
      self.assertEqual(SV.eintrag(v, "en")["akkutyp_name"], T.uebersetzen("Blei", "en"))
      self.assertNotEqual(SV.eintrag(v, "en")["akkutyp_name"], "Blei")
      self.assertEqual(SV.eintrag(v, "de")["akkutyp_name"], "Blei")
      self.assertEqual(SV.eintrag(v, "en")["akkutyp"], SV.eintrag(v, "de")["akkutyp"])

   def test_geraete_akkutypen(self):
      from pyalc7t import geraetemerker as GM
      alt = GM.liste
      eintrag = dict(id="m1", modell="alc7000", modellname="ALC 7000 Expert", port="COM6", merken="eigen",
                     akkutypen=["NiCd", "NiMH", "Blei"], kanaele=4)
      GM.liste = lambda: [dict(eintrag)]
      try:
         en = GM.api_liste([], True)
         de = GM.api_liste([], False)
      finally:
         GM.liste = alt
      self.assertNotIn("Blei", en[0]["akkutypen"])
      self.assertIn(T.uebersetzen("Blei", "en"), en[0]["akkutypen"])
      self.assertEqual(de[0]["akkutypen"], ["NiCd", "NiMH", "Blei"])


class TestSicherungsliste(_Englisch):

   def test_groesse_und_datum(self):
      from pyalc7t import sicherung as SI
      self.assertEqual(SI._groesse(4813), "4.7 KB")
      self.assertEqual(SI._groesse(4813, "de"), "4,7 KB")
      z = datetime.datetime(2026, 12, 29, 14, 5)
      self.assertEqual(SI._zeit_text(z), "2026-12-29 14:05")
      self.assertEqual(SI._zeit_text(z, "de"), "29.12.2026 14:05")


class TestRestzeitZeile(unittest.TestCase):
   """Restzeit-Zeile wächst bis vier Zeilen statt abzuschneiden und springt beim Takt nicht zurück.
   remaining-time line grows up to four lines instead of cutting off and does not jump back on a tick."""

   @classmethod
   def setUpClass(cls):
      os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def test_wachsen_ohne_springen(self):
      from pyalc7t import kachel as KA
      z = KA._HinweisZeile("", nur_wachsen=True)
      z.setWordWrap(True)
      z.resize(150, z.height())
      z.setFixedWidth(150)
      zwei = z._zeilen(2)
      z.setText("kurz", art="vorab")
      self.assertEqual(z.height(), zwei)
      lang = "Programm dauert ca. 1:20 h (höchstens 2:25 h, Ladezustand unbekannt)"
      z.setText(lang, art="vorab")
      self.assertGreater(z.height(), zwei)
      self.assertLessEqual(z.height(), z._zeilen(4))
      hoch = z.height()
      # DE: gleiche Art, kürzerer Text: bleibt hoch (kein Springen) / same kind, shorter text: stays high
      z.setText("kurz", art="vorab")
      self.assertEqual(z.height(), hoch)
      # DE: andere Art: darf wieder schrumpfen / other kind: may shrink again
      z.setText("kurz", art="laeuft")
      self.assertEqual(z.height(), zwei)

   def test_hinweis_ohne_nur_wachsen_unveraendert(self):
      from pyalc7t import kachel as KA
      z = KA._HinweisZeile("")
      z.setWordWrap(True)
      z.setFixedWidth(150)
      z.setText("Kanal 2 wartet vergeblich: Kanal 1 ist in Erhaltungsladung und gibt die Endstufe nicht frei")
      hoch = z.height()
      self.assertGreater(hoch, z._zeilen(2))
      z.setText("kurz")
      self.assertEqual(z.height(), z._zeilen(2))


if __name__ == "__main__":
   unittest.main()
