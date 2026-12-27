# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Etikettendruck vom Handy (POST /api/v1/etikett) wie am Desktop. Fehlerbild 27.12.2026: drei
# Etiketten vom Handy mit „sammeln, bis die Seite voll ist“ – gedruckt wurden drei einzelne 11355-Seiten (w54h144)
# auf die eingelegte 11353-Rolle: Text über den Rand, oben abgeschnitten, Nachbaretikett leer.
# Geprüft: eingelegtes Etikett aus der Warteschlangen-Voreinstellung, Sammeln über Aufrufe und Bauformen hinweg,
# „sofort“, Antwort „1 von 2 gesammelt“, Desktop- und API-PDF bytegleich für alle Etiketten mit fester Seite, Text
# nie über den Rand. Nur mit lp-Attrappe – nie echt drucken; eigenes HOME; offscreen.
# 0.9.2: label printing from the phone like on the desktop. Checked: loaded label from the queue default, collecting
# across calls and cell sizes, "sofort", answer "1 of 2 collected", desktop and API PDF byte-identical for all labels
# with a fixed page, text never over the edge. Only with an lp dummy – never print for real.
import os, re, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_etiketten070 import LpAttrappe, akku_anlegen      # noqa: E402

LANG = "Panasonic HHR-110AAOC5FT eneloop pro Rechargeable"


def ohne_datum(roh):
   """PDF ohne Erzeugungszeit (sonst bytegleich zu vergleichen). / PDF without creation time."""
   return re.sub(rb"/CreationDate \(D:\d+\)", b"", roh)


class Handy092(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      for nr, bf in (("56", "AA"), ("57", "AA"), ("58", "AA"), ("70", "AAA")):
         akku_anlegen(nr, bf, 1.1)

   def setUp(self):
      from pyalc7t import drucken
      from pyalc7t import etiketten_wahl as EW
      self.EW, self.DR = EW, drucken
      self._alt = drucken.ausfuehren
      self.attrappe = LpAttrappe()
      drucken.ausfuehren = self.attrappe
      EW.vorhandene_setzen([]); EW.immer_setzen(""); EW.leeren(); EW.ungerade_setzen("doppelt")

   def tearDown(self):
      self.DR.ausfuehren = self._alt
      self.EW.leeren()

   def lp(self):
      return [b for b in self.attrappe.befehle if b[0] == "lp"]

   def test_handy_drei_etiketten_sammeln(self):
      """Fehlerbild nachgestellt: nichts angehakt, Einstellung „doppelt“, Handy schickt je Akku „sammeln“.
      replay of the fault: nothing ticked, setting "doppelt", phone sends "sammeln" per battery."""
      erg = self.DR.etikett_drucken(["56"], "DYMO_LabelWriter_320", ungerade="sammeln")
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(self.lp(), [])                                       # noch nichts gedruckt / nothing yet
      self.assertEqual(erg["stand"], [dict(medium="dymo11353", wartend=1, plaetze=2)])
      self.assertIn("1 von 2 gesammelt", erg["meldung"])
      erg = self.DR.etikett_drucken(["57"], "DYMO_LabelWriter_320", ungerade="sammeln")
      self.assertEqual(self.attrappe.seiten, [1])                           # 56 + 57 auf EINER Seite / one page
      self.assertIn("PageSize=w72h72", self.lp()[0])                       # nie w54h144 (11355) / never 11355
      self.assertEqual(self.EW.anzahl(), 0)
      erg = self.DR.etikett_drucken(["58"], "DYMO_LabelWriter_320", ungerade="sammeln")
      self.assertEqual((erg["gesammelt"], self.EW.anzahl()), (1, 1))
      # sofort erzwingen: 58 + zweites 58 / force now: 58 + a second 58
      erg = self.DR.etikett_drucken(["58"], "DYMO_LabelWriter_320", ungerade="sammeln", sofort=True)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual((self.attrappe.seiten, self.EW.anzahl()), ([1, 1], 0))

   def test_bauformen_teilen_eine_seite(self):
      """AA und AAA auf derselben 11353-Seite. / AA and AAA on the same 11353 page."""
      self.DR.etikett_drucken(["56"], "DYMO_LabelWriter_320", ungerade="sammeln")
      erg = self.DR.etikett_drucken(["70"], "DYMO_LabelWriter_320", ungerade="sammeln")
      self.assertEqual((self.attrappe.seiten, self.EW.anzahl(), erg["gesammelt"]), ([1], 0, 0))
      erg = self.DR.etikett_drucken(["56", "70", "57"], "DYMO_LabelWriter_320", ungerade="leer")
      self.assertEqual(self.attrappe.seiten, [1, 2])

   def test_desktop_und_api_gleich(self):
      """Desktop-Dialog und API erzeugen für jedes Etikett mit fester Seite dasselbe PDF (eine Funktion).
      desktop dialog and API create the same PDF for every label with a fixed page (one function)."""
      from pyalc7t import etiketten_bauform as EB
      from pyalc7t import etiketten_bauform_dialog as D
      from pyalc7t import etiketten_pdf as P
      info = dict(name="DYMO_LabelWriter_320", dymo=True, profil="dymo320")
      d = D.BauformDialog(None, ["56", "57"])
      d.felder["kaufdatum"].setChecked(True)                                # Desktop-Einstellung / desktop setting
      d._merken()
      geprueft = 0
      for med in [k for k, m in EB.MEDIEN.items() if m.get("seite") and not k.startswith("ppd:")]:
         d.medium.setCurrentIndex(d.medium.findData(med))
         d.bauform.setCurrentIndex(d.bauform.findData("AA"))
         desk = ohne_datum(P.pdf_bytes(["56", "57"], d.cfg(), 0, 1, False)[0])
         cfg = self.DR.vorlage_fuer("56", info, med)
         self.assertEqual(cfg["felder"], d.cfg()["felder"])
         api = ohne_datum(P.pdf_bytes(["56", "57"], dict(cfg, art=d.cfg()["art"]), 0, 1, False)[0])
         self.assertEqual(desk, api, med)
         geprueft += 1
      self.assertGreaterEqual(geprueft, 6)

   def test_text_nie_ueber_den_rand(self):
      """Jede Textzeile paßt nach Verkleinern/Kürzen in ihr Feld; Feld liegt im Etikett (alle Etiketten, Bauformen).
      every text line fits its box after shrinking/eliding; the box lies inside the label."""
      from pyalc7t import etiketten_bauform as EB
      from pyalc7t import etiketten_pdf as P
      daten = dict(name=LANG, cnenn=2.1, gemessen=2.05, gemessen_am="12/26", kaufdatum="12/2026", typ="NiMH LSD",
                   einsatzort="Taschenlampe Werkstatt hinten links")
      for med in [k for k in EB.MEDIEN if k not in ("bogen:frei",) and not k.startswith("ppd:")]:
         for bf in EB.BAUFORMEN:
            for art in EB.arten(bf):
               cfg = dict(EB.STANDARD, medium=med, bauform=bf, art=art, felder=[k for k, _ in EB.FELDER])
               lay = EB.anordnen("G-123456", cfg, daten)
               for it in lay["items"]:
                  if it["art"] != "text":
                     continue
                  g, text = P._passend(it)
                  self.assertLessEqual(P.breite(text, it["fett"], g), it["b"] + 1e-6, (med, bf, art, it))
                  # Ober-/Unterkante der Schrift im Feld / top and bottom of the glyphs inside the box
                  basis = it["h"] / 2.0 + (P.ASCENT - P.DESCENT) / 2.0 * g
                  self.assertGreaterEqual(basis - P.ASCENT * g, -1e-6, (med, bf, art, it))
                  self.assertLessEqual(basis + P.DESCENT * g, it["h"] + 1e-6, (med, bf, art, it))
                  # Feld im Etikett / box inside the label
                  if it["rot"] == 90:
                     x0, y0, x1, y1 = it["x"], it["y"] - it["b"], it["x"] + it["h"], it["y"]
                  else:
                     x0, y0, x1, y1 = it["x"], it["y"], it["x"] + it["b"], it["y"] + it["h"]
                  self.assertTrue(x0 >= -1e-6 and y0 >= -1e-6 and x1 <= lay["b"] + 1e-6 and y1 <= lay["h"] + 1e-6,
                                  (med, bf, art, it, lay["b"], lay["h"]))


if __name__ == "__main__":
   unittest.main()
