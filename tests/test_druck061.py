# Mac-App 0.6.1: Etikettendialog druckt Rollen/Bänder per lp (exaktes PDF, PPD-Seite) statt über den Qt-Druckdialog.
# Nur mit lp-Attrappe – nie echt drucken. / only with an lp stand-in – never real printing.
import os, re, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
import pwd
assert os.path.realpath(os.environ.get("HOME", "")) != os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir), \
   "Bitte mit eigenem HOME starten / please run with your own HOME"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class LpAttrappe(object):
   """Ersetzt drucken.ausfuehren; merkt Befehle und die Seitengröße des gesendeten PDFs.
   replaces drucken.ausfuehren; records commands and the page size of the sent PDF."""

   def __init__(self):
      self.befehle, self.mediabox = [], None

   def __call__(self, befehl):
      self.befehle.append(list(befehl))
      if befehl[:2] == ["lpstat", "-e"]:
         return 0, "DYMO_LabelWriter_320\nBuero_Laser\n"
      if befehl[:2] == ["lpstat", "-d"]:
         return 0, "system default destination: Buero_Laser\n"
      if befehl[0] == "lpoptions":
         return 0, "PageSize/Media Size: *w72h72 w54h144 w72h154 w79h252.2\nPrintQuality/Print Quality: *Text Graphics\n"
      if befehl[0] == "lp":
         with open(befehl[-1], "rb") as f:
            roh = f.read()
         m = re.search(rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", roh)
         self.mediabox = tuple(float(x) for x in m.groups()) if m else None
         return 0, "request id is DYMO_LabelWriter_320-7 (1 file(s))\n"
      return 1, "unbekannt"


class LpDruck(unittest.TestCase):

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def setUp(self):
      from pyalc7t import drucken
      self.attrappe = LpAttrappe()
      self._alt = drucken.ausfuehren
      drucken.ausfuehren = self.attrappe

   def tearDown(self):
      from pyalc7t import drucken
      drucken.ausfuehren = self._alt

   def dialog(self, medium):
      from pyalc7t import etiketten_bauform_dialog as D
      d = D.BauformDialog(None, ["12", "13", "14"])
      d.medium.setCurrentIndex(d.medium.findData(medium))
      return d

   def test_dymo_11353_per_lp_mit_ppd_seite(self):
      d = self.dialog("dymo11353")
      self.assertTrue(d._ueber_lp())
      erg = d.lp_drucken(d._liste(), "DYMO_LabelWriter_320")
      self.assertTrue(erg["ok"], erg)
      lp = [b for b in self.attrappe.befehle if b[0] == "lp"][0]
      self.assertIn("PageSize=w72h72", lp)
      self.assertIn("fit-to-page=false", lp)
      self.assertFalse(any("Custom" in x for x in lp), lp)
      self.assertEqual(lp[lp.index("-d") + 1], "DYMO_LabelWriter_320")
      # PDF exakt 72 × 72 pt / PDF exactly 72 × 72 pt
      self.assertIsNotNone(self.attrappe.mediabox)
      self.assertAlmostEqual(self.attrappe.mediabox[2] - self.attrappe.mediabox[0], 72.0, delta=0.6)
      self.assertAlmostEqual(self.attrappe.mediabox[3] - self.attrappe.mediabox[1], 72.0, delta=0.6)

   def test_bogen_bleibt_beim_druckdialog(self):
      d = self.dialog("bogen:L4730")
      self.assertFalse(d._ueber_lp())

   def test_druckdialog_waehlt_dymo_vor(self):
      from pyalc7t import etiketten_bauform_dialog as D
      d = self.dialog("dymo11353")
      w = D.LpDruckDialog(d, d.bild.pixmap(), d.cfg(), 3)
      self.assertEqual(w.drucker.currentData(), "DYMO_LabelWriter_320")
      self.assertTrue(w.ok.isEnabled())

   def test_unbekannter_drucker_abgelehnt(self):
      from pyalc7t import drucken
      erg = drucken.pdf_drucken("/nicht/da.pdf", "Fremd", {"medium": "dymo11353"})
      self.assertFalse(erg["ok"])
      self.assertFalse(any(b[0] == "lp" for b in self.attrappe.befehle))


if __name__ == "__main__":
   unittest.main()
