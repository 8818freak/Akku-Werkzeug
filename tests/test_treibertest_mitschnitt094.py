# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (VM-Test 0.9.4-2 B3): Mitschnitt des Treibertests und Rohdaten. Die Mitschnitt-Hülle reicht gesetzte
# Attribute (tx/rx von alcrs232) an die innere Schnittstelle durch, damit Datenmonitor und Rohdaten-Log auch während
# des Treibertests gefüllt werden; done() entfernt die Hülle; der Mitschnitt-Reiter bleibt gefüllt; Einträge begrenzt.
# 0.9.4 (VM test B3): driver test capture and raw data. The wrapper passes set attributes (tx/rx of alcrs232) to the
# inner port so the data monitor and the raw log keep filling during the driver test; done() removes the wrapper;
# the capture tab stays filled; entries are limited.
import os, re, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
P = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(P, "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from PySide6 import QtWidgets                                  # noqa: E402
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from pyalc7t import alcrs232 as RS, treibertest as TT          # noqa: E402

ROH = re.compile(r"\[tx ([0-9a-f ]*) \| rx ([0-9a-f ]*)\]")


class MitschnittRohdaten094(unittest.TestCase):

   def setUp(self):
      from test_treibertest import mk
      self.emu, self.t = mk("alc7000")
      # wie im Programm: alcrs232 hält seine eigene Mitschnitt-Schicht / as in the program: own capture layer
      self.innen = RS._Mitschnitt(getattr(self.t, "__ser__"))
      setattr(self.t, "__ser__", self.innen)
      self.zeilen = []
      RS.MITHOERER.append(self.zeilen.append)

   def tearDown(self):
      RS.MITHOERER.remove(self.zeilen.append)

   def _roh_voll(self):
      """Alle Rohzeilen seit dem letzten Aufruf haben gesendete und empfangene Bytes. / all raw lines have bytes."""
      z, self.zeilen[:] = list(self.zeilen), []
      self.assertTrue(z)
      for s in z:
         m = ROH.search(s)
         self.assertTrue(m and m.group(1).strip() and m.group(2).strip(), s)

   def _dialog(self):
      from pyalc7t.alccore import STAT_ENABLED
      from pyalc7t import treibertestdialog as TD
      t = self.t

      class Faden(object):
         def auftrag(self, job, text=""):
            job()

      class Geraet(object):
         ui = None; name = "ALC 7000 Expert"; commobject = t; commthread = Faden(); status = STAT_ENABLED
         kanaele = {1: None, 2: None, 3: None, 4: None}; treibertest = None

         def pause_commthread(self): pass
         def resume_commthread(self): pass
         def kopf_zeigen(self): pass
         def show_message(self, m): pass

      return TD.TreibertestDialog(Geraet())

   def test_tx_rx_an_innere_schnittstelle(self):
      m = TT.mitschnitt_an(self.t)
      self.assertIsInstance(getattr(self.t, "__ser__"), TT.Mitschnitt)
      m.tx = bytearray(b"x")
      self.assertEqual(self.innen.tx, bytearray(b"x"))            # durchgereicht / passed through
      self.assertNotIn("tx", vars(m))
      m.marke = 0                                                 # eigenes Attribut bleibt / own attribute stays
      self.assertIn("marke", vars(m))
      TT.mitschnitt_aus(self.t)
      self.assertIs(getattr(self.t, "__ser__"), self.innen)

   def test_dialog_rohdaten_und_aufraeumen(self):
      self.t.read_Progr(1)                                          # vorher: Rohdaten da / before: raw data present
      self._roh_voll()
      d = self._dialog()
      self.assertIsInstance(getattr(self.t, "__ser__"), TT.Mitschnitt)
      d.lesen()
      self.assertTrue(d.mtext.toPlainText())                      # Mitschnitt-Reiter gefüllt / capture tab filled
      self._roh_voll()                                            # während des Tests / during the test
      d.ergebnisse = []
      d.done(0)
      self.assertIs(getattr(self.t, "__ser__"), self.innen)       # Hülle entfernt / wrapper removed
      self.t.read_Progr(1)
      self._roh_voll()                                            # danach / afterwards
      d._mitschnitt_zeigen()                                      # späte Rückmeldung legt keine Hülle an
      self.assertIs(getattr(self.t, "__ser__"), self.innen)

   def test_eintraege_begrenzt(self):
      m = TT.Mitschnitt(self.innen)
      alt, TT.Mitschnitt.MAX_EINTRAEGE = TT.Mitschnitt.MAX_EINTRAEGE, 5
      try:
         for i in range(3):
            m.write(b"%d" % i)
         m.seit_marke()
         self.assertEqual(m.marke, 3)
         for i in range(4):
            m.write(b"%d" % (i + 3))
         self.assertEqual(len(m.eintraege), 5)
         self.assertEqual(m.marke, 1)
         self.assertEqual(m.seit_marke()[0], b"3456")
      finally:
         TT.Mitschnitt.MAX_EINTRAEGE = alt


if __name__ == "__main__":
   unittest.main()
