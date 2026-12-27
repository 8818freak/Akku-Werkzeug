# -*- coding: utf-8 -*-
# Mac-App 0.8.9: Etikettendruck unter Windows (QPrinterInfo-Liste, QPrinter-Direktdruck, ZPL roh über winspool) –
# auf dem Mac simuliert: Plattform-Weiche gepatcht, QPrinterInfo als Attrappe, gedruckt wird NUR in PDF-Dateien
# (QPrinter.PdfFormat) bzw. in eine Rohdruck-Attrappe. Nie echt drucken; eigenes HOME; offscreen.
# 0.8.9: label printing on Windows – simulated on the Mac: platform switch patched, QPrinterInfo stand-in, output
# ONLY into PDF files or a raw stand-in. Never real printing; own HOME; offscreen.
import os, re, sys, tempfile, threading, time, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
import pwd
assert os.path.realpath(os.environ.get("HOME", "")) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir), \
   "Bitte mit eigenem HOME starten / please run with your own HOME"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DATEN = {n: dict(name="Test %s" % n, cnenn=2.0, gemessen=1.9, gemessen_am="12/26", typ="NiMH") for n in
         ("12", "13", "14", "15")}


def _pt(mm):
   return mm * 72.0 / 25.4


class InfoAttrappe(object):
   """Ein Drucker wie QPrinterInfo.printerInfo() ihn liefert. / one printer like QPrinterInfo.printerInfo()."""

   def __init__(self, name, modell="", groessen=None):
      self.name, self.modell, self.groessen = name, modell, groessen or []

   def isNull(self):
      return not self.name

   def printerName(self):
      return self.name

   def makeAndModel(self):
      return self.modell

   def supportedPageSizes(self):
      from PySide6 import QtCore, QtGui
      return [g if isinstance(g, QtGui.QPageSize) else
              QtGui.QPageSize(QtCore.QSizeF(*g), QtGui.QPageSize.Millimeter, "", QtGui.QPageSize.ExactMatch)
              for g in self.groessen]


def printerinfo_attrappe(drucker, standard=""):
   """Ersetzt die Klasse QPrinterInfo (statische Aufrufe). / replaces the QPrinterInfo class (static calls)."""
   tab = {d.name: d for d in drucker}

   class P(object):
      @staticmethod
      def availablePrinterNames():
         return list(tab)

      @staticmethod
      def defaultPrinterName():
         return standard

      @staticmethod
      def printerInfo(name):
         return tab.get(name) or InfoAttrappe("")
   return P


def lp_verboten(befehl):
   raise AssertionError("unter Windows darf kein CUPS-Befehl laufen: %r" % (befehl,))


class WinDruck(unittest.TestCase):

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def setUp(self):
      from pyalc7t import drucken as DR
      from PySide6 import QtGui
      self.DR = DR
      self.ordner = tempfile.mkdtemp(prefix="druckwin-")
      self.ausgaben = []
      self.alt = (DR._ist_windows, DR.qprinterinfo, DR.ausgabe_einrichten, DR.ausfuehren, DR.roh_senden)
      DR._ist_windows = lambda: True
      DR.ausfuehren = lp_verboten
      DR.qprinterinfo = printerinfo_attrappe([
         InfoAttrappe("Buero-Laser", "HP LaserJet", [QtGui.QPageSize(QtGui.QPageSize.A4)]),
         InfoAttrappe("Etiketten", "DYMO LabelWriter 450", [(25.4, 54.3), (32.3, 57.2), (25.4, 25.4)]),
         InfoAttrappe("ZDesigner GK420d", "Zebra GK420d", [(51.0, 25.0)]),
      ], standard="Buero-Laser")

      def nach_pdf(pr, name):
         # NIE echt drucken: nur in eine PDF-Datei / NEVER real printing: only into a PDF file
         pfad = os.path.join(self.ordner, "%d.pdf" % len(self.ausgaben))
         pr.setOutputFormat(pr.OutputFormat.PdfFormat)
         pr.setOutputFileName(pfad)
         from PySide6 import QtCore
         self.ausgaben.append(dict(pfad=pfad, name=name, drucker=pr,
                                   gui=QtCore.QThread.currentThread() is self.app.thread()))
      DR.ausgabe_einrichten = nach_pdf
      self.roh = []
      DR.roh_senden = lambda drucker, daten: (self.roh.append((drucker, daten)) or (True, "An %s gesendet" % drucker))

   def tearDown(self):
      DR = self.DR
      DR._ist_windows, DR.qprinterinfo, DR.ausgabe_einrichten, DR.ausfuehren, DR.roh_senden = self.alt
      for a in self.ausgaben:
         self.assertEqual(a["drucker"].outputFormat(), a["drucker"].OutputFormat.PdfFormat)

   def pdf_seiten(self, pfad):
      with open(pfad, "rb") as f:
         roh = f.read()
      boxen = [tuple(float(x) for x in m.groups()) for m in
               re.finditer(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", roh)]
      return boxen

   # ------------------------------------------------------------------ Liste / list
   def test_liste_aus_qprinterinfo(self):
      liste = self.DR.drucker_liste()
      d = {x["name"]: x for x in liste}
      self.assertEqual(set(d), {"Buero-Laser", "Etiketten", "ZDesigner GK420d"})
      self.assertTrue(d["Buero-Laser"]["standard"])
      self.assertFalse(d["Etiketten"]["standard"])
      self.assertTrue(d["Etiketten"]["dymo"])
      self.assertEqual(d["Etiketten"]["profil"], "dymo4xx")          # aus Hersteller/Modell / from make+model
      self.assertEqual(d["ZDesigner GK420d"]["profil"], "zebra203")
      self.assertEqual(d["Buero-Laser"]["profil"], "")

   def test_keine_drucker(self):
      self.DR.qprinterinfo = printerinfo_attrappe([])
      self.assertEqual(self.DR.drucker_liste(), [])
      erg = self.DR.win_etiketten_drucken(["12"], "Etiketten", dict(medium="dymo11352", bauform="AA", art="wickel"),
                                          daten=DATEN)
      self.assertFalse(erg["ok"])
      self.assertIn("keinen", erg["meldung"])
      self.assertEqual(self.ausgaben, [])

   def test_papierformate_wie_ppd(self):
      self.assertEqual(self.DR.ppd_seiten("Buero-Laser"), ["A4"])
      self.assertEqual(self.DR.ppd_seiten("Etiketten"), ["25.4x54.3mm", "32.3x57.2mm", "25.4x25.4mm"])
      self.assertEqual(self.DR.ppd_seiten("Gibtsnicht"), [])

   # ------------------------------------------------------------------ Druck / printing
   def test_druck_seitengroesse_und_seitenzahl(self):
      cfg = dict(medium="dymo11352", bauform="AA", art="wickel")
      erg = self.DR.win_etiketten_drucken(["12", "13"], "Etiketten", cfg, 0, 2, False, DATEN)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(erg["seiten"], 4)
      self.assertEqual(len(self.ausgaben), 1)
      self.assertEqual(self.ausgaben[0]["name"], "Etiketten")
      boxen = self.pdf_seiten(self.ausgaben[0]["pfad"])
      self.assertEqual(len(boxen), 4)
      for b in boxen:
         self.assertAlmostEqual(b[2], _pt(25.4), delta=1.0)
         self.assertAlmostEqual(b[3], _pt(54.3), delta=1.0)
      pr = self.ausgaben[0]["drucker"]
      self.assertTrue(pr.fullPage())
      self.assertIsNotNone(pr.treffer)                         # Treiberformat getroffen / driver size matched

   def test_quer_auf_treiberformat_abgebildet(self):
      # Etikett 57 × 32 mm, Treiber kennt nur 32,3 × 57,2 hochkant → quer / driver only portrait → landscape
      cfg = dict(medium="dymo11354", bauform="AA", art="wickel")
      erg = self.DR.win_etiketten_drucken(["14"], "Etiketten", cfg, daten=DATEN)
      self.assertTrue(erg["ok"], erg)
      pr = self.ausgaben[0]["drucker"]
      self.assertTrue(pr.quer)
      from PySide6 import QtGui
      self.assertEqual(pr.pageLayout().orientation(), QtGui.QPageLayout.Landscape)
      (b,) = self.pdf_seiten(self.ausgaben[0]["pfad"])
      self.assertAlmostEqual(b[2], _pt(57.2), delta=1.0)
      self.assertAlmostEqual(b[3], _pt(32.3), delta=1.0)

   def test_ohne_treffer_eigene_groesse(self):
      cfg = dict(medium="zebra57x32", bauform="AA", art="wickel")
      erg = self.DR.win_etiketten_drucken(["12"], "Buero-Laser", cfg, daten=DATEN)
      self.assertTrue(erg["ok"], erg)
      self.assertIsNone(self.ausgaben[0]["drucker"].treffer)
      from pyalc7t import etiketten_bauform as EB
      gb, gh = EB.groesse(dict(EB.STANDARD, **cfg))[:2]
      (b,) = self.pdf_seiten(self.ausgaben[0]["pfad"])
      self.assertAlmostEqual(b[2], _pt(gb), delta=1.0)
      self.assertAlmostEqual(b[3], _pt(gh), delta=1.0)

   def test_unbekannter_drucker(self):
      erg = self.DR.win_etiketten_drucken(["12"], "Gibtsnicht", dict(medium="dymo11352"), daten=DATEN)
      self.assertFalse(erg["ok"])
      self.assertIn("Gibtsnicht", erg["meldung"])
      self.assertIn("Etiketten", erg["meldung"])
      self.assertEqual(self.ausgaben, [])
      erg = self.DR.etikett_drucken(["12"], "Gibtsnicht", daten=DATEN)
      self.assertFalse(erg["ok"])
      self.assertNotIn("lpstat", erg["meldung"])
      self.assertFalse(self.DR.pdf_drucken("/gibts/nicht.pdf", "Etiketten", dict(medium="dymo11352"))["ok"])

   def test_aus_anderem_faden_im_gui_faden(self):
      # Dienst/Webseite: Auftrag aus dem HTTP-Faden läuft im GUI-Faden / job from the HTTP thread runs in the GUI thread
      erg = {}
      t = threading.Thread(target=lambda: erg.update(self.DR.win_etiketten_drucken(
         ["12"], "Etiketten", dict(medium="dymo11352", bauform="AA", art="wickel"), daten=DATEN)))
      t.start()
      ende = time.monotonic() + 30
      while t.is_alive() and time.monotonic() < ende:
         self.app.processEvents(); time.sleep(0.01)
      t.join(1)
      self.assertTrue(erg.get("ok"), erg)
      self.assertTrue(self.ausgaben[0]["gui"])

   def test_etikett_drucken_grafik_und_zebra_roh(self):
      erg = self.DR.etikett_drucken(["12", "13"], "Etiketten", dict(medium="dymo11352", bauform="AA", art="wickel"),
                                    daten=DATEN)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(erg["seiten"], 2)
      self.assertEqual(len(self.pdf_seiten(self.ausgaben[0]["pfad"])), 2)
      erg = self.DR.etikett_drucken(["14"], "ZDesigner GK420d", daten=DATEN)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(len(self.roh), 1)
      self.assertEqual(self.roh[0][0], "ZDesigner GK420d")
      self.assertIn(b"^XA", self.roh[0][1])
      self.assertEqual(len(self.ausgaben), 1)                  # Zebra nicht als Grafik / zebra not as graphics

   def test_zebra_roh_fehler(self):
      self.DR.roh_senden = lambda d, b: (False, "Zugriff verweigert")
      erg = self.DR.etikett_drucken(["14"], "ZDesigner GK420d", daten=DATEN)
      self.assertFalse(erg["ok"])
      self.assertIn("Zugriff verweigert", erg["meldung"])

   # ------------------------------------------------------------------ Dialog
   def test_dialog_windows_liste_und_direktdruck(self):
      from pyalc7t import etiketten_bauform_dialog as D
      d = D.BauformDialog(None, ["12"])
      d.medium.setCurrentIndex(d.medium.findData("dymo11352"))
      self.assertTrue(d._ueber_lp())
      lp = D.LpDruckDialog(d, None, d.cfg(), 1)
      namen = [lp.drucker.itemData(i) for i in range(lp.drucker.count())]
      self.assertEqual(set(namen), {"Buero-Laser", "Etiketten", "ZDesigner GK420d"})
      self.assertIn(D.TXT_WIN_SYSTEMDIALOG, [b.text() for b in lp.findChildren(D.QtWidgets.QPushButton)])
      erg = d.lp_drucken(["12"], "Etiketten", kopien=1)
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(len(self.ausgaben), 1)
      d.medium.setCurrentIndex(d.medium.findData("bogen:3666"))
      self.assertFalse(d._ueber_lp())                          # A4 → Systemdruckdialog / A4 → system dialog
      ws = D.LpDruckDialog(d, None, d.cfg(), 1, systemdialog=False)
      self.assertNotIn(D.TXT_WIN_SYSTEMDIALOG, [b.text() for b in ws.findChildren(D.QtWidgets.QPushButton)])

   def test_dialog_ohne_drucker(self):
      from pyalc7t import etiketten_bauform_dialog as D
      self.DR.qprinterinfo = printerinfo_attrappe([])
      d = D.BauformDialog(None, ["12"])
      lp = D.LpDruckDialog(d, None, d.cfg(), 1)
      self.assertFalse(lp.ok.isEnabled())

   # ------------------------------------------------------------------ Mac unverändert / Mac unchanged
   def test_mac_weg_unveraendert(self):
      self.DR._ist_windows = lambda: False
      befehle = []

      def lp(befehl):
         befehle.append(befehl)
         if befehl[:2] == ["lpstat", "-e"]:
            return 0, "DYMO_LabelWriter_320\n"
         if befehl[:2] == ["lpstat", "-d"]:
            return 0, "system default destination: DYMO_LabelWriter_320\n"
         return 1, ""
      self.DR.ausfuehren = lp
      self.DR.qprinterinfo = lambda: (_ for _ in ()).throw(AssertionError("Qt-Liste auf dem Mac"))
      liste = self.DR.drucker_liste()
      self.assertEqual([x["name"] for x in liste], ["DYMO_LabelWriter_320"])
      self.assertEqual(befehle[0], ["lpstat", "-e"])


if __name__ == "__main__":
   unittest.main()
