#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.3.1 (vierter Windows-Test, Nr. 177): Stopp über die Schnittstelle kurz nach dem Start
# (Startauftrag läuft noch) wird vorgemerkt und direkt danach ausgeführt; Start auf beschäftigtem Kanal → klare
# Antwort ohne Wartefenster; Bauskript prüft die Kopie mit SHA-256 und legt bei fehlerhafter Kurzprobe kein ZIP ab.
# 0.9.3.1 (fourth Windows test): a stop via the interface right after the start is queued and runs right after it.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import os
import sys
import types
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))


class TestStoppVormerken0931(unittest.TestCase):

   def _kanal(self, busy, status):
      from pyalc7t.alccore import KSTAT_INAKTIV
      k = types.SimpleNamespace(busy=busy, KanStatus=status, gestoppt=0, gestartet=0)
      k.do_stop = lambda *a, **kw: setattr(k, "gestoppt", k.gestoppt + 1)
      k.do_start = lambda *a, **kw: setattr(k, "gestartet", k.gestartet + 1)
      return k

   def test_stopp_waehrend_start_wird_vorgemerkt(self):
      from pyalc7t import zustand
      from pyalc7t.alccore import KSTAT_INAKTIV
      k = self._kanal(True, KSTAT_INAKTIV)
      ok, _text = zustand.start_stopp(k, "stopp")
      self.assertTrue(ok)
      self.assertTrue(k._stopp_vorgemerkt)
      self.assertEqual(k.gestoppt, 0)
      # nach dem Auftrag / after the job
      from pyalc7t import alckanal
      alckanal.cls_kanal._vorgemerkten_stopp_ausfuehren(k)
      self.assertEqual(k.gestoppt, 1)
      self.assertFalse(k._stopp_vorgemerkt)
      alckanal.cls_kanal._vorgemerkten_stopp_ausfuehren(k)
      self.assertEqual(k.gestoppt, 1)

   def test_stopp_ohne_lauf_unveraendert(self):
      from pyalc7t import zustand
      from pyalc7t.alccore import KSTAT_INAKTIV
      k = self._kanal(False, KSTAT_INAKTIV)
      ok, _text = zustand.start_stopp(k, "stopp")
      self.assertTrue(ok)
      self.assertFalse(getattr(k, "_stopp_vorgemerkt", False))
      self.assertEqual(k.gestoppt, 0)

   def test_start_auf_beschaeftigtem_kanal(self):
      from pyalc7t import zustand
      from pyalc7t.alccore import KSTAT_INAKTIV
      k = self._kanal(True, KSTAT_INAKTIV)
      ok, _text = zustand.start_stopp(k, "start")
      self.assertFalse(ok)
      self.assertEqual(k.gestartet, 0)

   def test_partnerstopp_mit_vorgemerktem_stopp_startet_nicht(self):
      """Sechster Windows-Test: Stopp, während der Lotse den fertigen Partner beendet → Zielkanal startet nicht."""
      from pyalc7t import zustand, lotse_quelle
      from pyalc7t.alccore import KSTAT_INAKTIV
      ziel = self._kanal(False, KSTAT_INAKTIV)
      partner = types.SimpleNamespace()
      rueckruf = []
      partner.do_stop = lambda nach: rueckruf.append(nach) or True
      weiter = []
      gemeldet = []
      alt = lotse_quelle.L.melden, lotse_quelle._entnehmen_melden
      lotse_quelle.L.melden = lambda *a, **kw: gemeldet.append(a)
      lotse_quelle._entnehmen_melden = lambda *a, **kw: None
      try:
         self.assertTrue(lotse_quelle.partner_stoppen_dann(partner, "P", "", 5, weiter.append, ziel=ziel))
         self.assertTrue(ziel._start_steht_bevor)
         ok, _t = zustand.start_stopp(ziel, "stopp")
         self.assertTrue(ok and ziel._stopp_vorgemerkt)
         rueckruf[0](True)
      finally:
         lotse_quelle.L.melden, lotse_quelle._entnehmen_melden = alt
      self.assertEqual(weiter, [])
      self.assertFalse(ziel._start_steht_bevor)
      self.assertFalse(ziel._stopp_vorgemerkt)
      self.assertTrue(gemeldet)

   def test_partnerstopp_ohne_stopp_geht_weiter(self):
      from pyalc7t import lotse_quelle
      from pyalc7t.alccore import KSTAT_INAKTIV
      ziel = self._kanal(False, KSTAT_INAKTIV)
      partner = types.SimpleNamespace()
      rueckruf = []
      partner.do_stop = lambda nach: rueckruf.append(nach) or True
      weiter = []
      alt = lotse_quelle._entnehmen_melden
      lotse_quelle._entnehmen_melden = lambda *a, **kw: None
      try:
         lotse_quelle.partner_stoppen_dann(partner, "P", "", 5, weiter.append, ziel=ziel)
         rueckruf[0](True)
      finally:
         lotse_quelle._entnehmen_melden = alt
      self.assertEqual(weiter, [True])
      self.assertFalse(ziel._start_steht_bevor)

   def test_auftrag_fuehrt_vorgemerkten_stopp_aus(self):
      with open(os.path.join(WURZEL, "src", "pyalc7t", "alckanal.py"), encoding="utf-8") as f:
         s = f.read()
      self.assertGreaterEqual(s.count("self._vorgemerkten_stopp_ausfuehren()"), 2)

   def test_bauskript_prueft_kopie_und_probe(self):
      with open(os.path.join(WURZEL, "windows", "bauen.ps1"), encoding="utf-8-sig") as f:
         s = f.read()
      self.assertIn("Get-FileHash", s)
      self.assertIn("$Probe -ne 'in Ordnung'", s)
      self.assertLess(s.index("$Probe -ne 'in Ordnung'"), s.index("Abschnitt 'Ergebnis ablegen'"))


if __name__ == "__main__":
   unittest.main()
