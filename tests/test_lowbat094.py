# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Sicherheitssperre schreibbar_wenn_roh – LowBat-Grenze (u_eingang_min) von ALC 3000/5000 nur änderbar,
# wenn das Gerät einen Rohwert 100–122 meldet; sonst unverändert zurückschreiben. Nie eine echte Schnittstelle.
# 0.9.4: safety lock schreibbar_wenn_roh – LowBat limit of ALC 3000/5000 only changeable if the device reports a raw
# value 100–122; otherwise written back unchanged. Never a real port – emulators only.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *                                                            # noqa: E402,F401,F403
from pyalc7t.alcrs232 import Rs232Error                                                  # noqa: E402
from pyalc7t import treiberdatei as T, treiber_alc8xxx as A8, emulator as E            # noqa: E402
from pyalc7t import geraetesicherung as GS, texte as TX                                 # noqa: E402

GERAETE = ("alc3000", "alc5000")


def treiber_aus(schluessel, roh):
   """Emulator mit u_eingang_min = roh (None: Antwort ohne dieses Feld). / emulator with the given raw value."""
   b = T.beschreibung(schluessel)
   emu = E.aus_beschreibung(b, 3000)
   t = A8.Alc8xxxTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   t.verbinden()
   satz = b.parameter_saetze["h"]
   w = satz.lesen(emu.h)
   if roh is None:
      emu.h = satz.schreiben(w)[:-2]           # Antwort zu kurz: Feld fehlt / reply too short: field missing
   else:
      w["u_eingang_min"] = roh
      emu.h = satz.schreiben(w)
   return emu, t


def geraet_roh(emu, t):
   return t.b.parameter_saetze["h"].lesen(emu.h).get("u_eingang_min")


class Feld(unittest.TestCase):
   def test_treiber(self):
      for n in GERAETE:
         f = T.beschreibung(n).parameter_saetze["h"].feld("u_eingang_min")
         self.assertEqual(f.schreibbar_wenn_roh, [100, 122])
         self.assertTrue(f.schreibbar)
      f = T.beschreibung("alc8500-2").parameter_saetze["h"].feld("u_eingang_min")
      self.assertIsNone(f.schreibbar_wenn_roh)

   def test_grenzen(self):
      f = T.beschreibung("alc5000").parameter_saetze["h"].feld("u_eingang_min")
      for roh in (100, 120, 122):
         self.assertTrue(f.roh_freigegeben(roh), roh)
      for roh in (99, 123, 11000, None, "120", True):
         self.assertFalse(f.roh_freigegeben(roh), roh)
      # ohne Attribut immer frei / always free without the attribute
      self.assertTrue(T.Feld(dict(name="x")).roh_freigegeben(None))


class Pruefung(unittest.TestCase):
   def _meldungen(self, **feld):
      d = copy.deepcopy(T.beschreibung("alc5000").daten)
      for fd in d["parameter"]["h"]["felder"]:
         if fd["name"] == "u_eingang_min":
            fd.update(feld)
            for k, v in list(fd.items()):
               if v is None:
                  del fd[k]
      return [m for m in T.pruefen(d) if "schreibbar_wenn_roh" in m]

   def test_gueltig(self):
      self.assertEqual(self._meldungen(), [])

   def test_unsinn(self):
      for sw in ([122, 100], [100], [100, 122, 130], ["100", "122"], [100.0, 122], [-1, 122], [100, 70000],
                 [True, 122], "100-122", {"von": 100}):
         self.assertTrue(self._meldungen(schreibbar_wenn_roh=sw), sw)
      # min/max außerhalb des Rohbereichs / min/max outside the raw range
      self.assertTrue(self._meldungen(schreibbar_wenn_roh=[100, 120]))
      self.assertTrue(self._meldungen(schreibbar_wenn_roh=[110, 122]))
      self.assertEqual(self._meldungen(schreibbar_wenn_roh=[100, 122], min=None, max=None), [])
      # nur Zahlen / numbers only
      self.assertTrue(self._meldungen(art="auswahl", werte={"0": "aus"}))

   def test_texte(self):
      for s in ("de", "en"):
         for k in ("unerwartet", "ungelesen", "fe_ungelesen", "fe_bereich"):
            self.assertNotEqual(TX.t("c_rohsperre." + k, s), "c_rohsperre." + k)
      self.assertIn("Rohwert 11000", TX.t("c_rohsperre.unerwartet", "de") % 11000)
      self.assertIn("raw value 11000", TX.t("c_rohsperre.unerwartet", "en") % 11000)


class Schreiben(unittest.TestCase):
   def test_120_schreibbar(self):
      for n in GERAETE:
         emu, t = treiber_aus(n, 120)
         h = t.parameter_lesen("h")
         self.assertEqual(h["u_eingang_min"], 120)
         t.parameter_schreiben("h", dict(h, u_eingang_min=110))
         self.assertEqual(geraet_roh(emu, t), 110, n)

   def test_grenzen_ok(self):
      for alt in (100, 122):
         emu, t = treiber_aus("alc5000", alt)
         h = t.parameter_lesen("h")
         t.parameter_schreiben("h", dict(h, u_eingang_min=115))
         self.assertEqual(geraet_roh(emu, t), 115, alt)
         t.parameter_schreiben("h", dict(h, u_eingang_min=alt))
         self.assertEqual(geraet_roh(emu, t), alt)

   def test_unerwartet_bleibt(self):
      for n in GERAETE:
         for alt in (99, 123, 11000):
            emu, t = treiber_aus(n, alt)
            h = t.parameter_lesen("h")
            # auch ein „passender“ Wert des Aufrufers wird nicht geschrieben / even a sensible caller value stays out
            t.parameter_schreiben("h", dict(h, u_eingang_min=120, ul_lipo=4150))
            self.assertEqual(geraet_roh(emu, t), alt, (n, alt))
            self.assertEqual(t.b.parameter_saetze["h"].lesen(emu.h)["ul_lipo"], 4150)   # der Rest wird geschrieben

   def test_fehlender_wert_nicht_vorgabe(self):
      emu, t = treiber_aus("alc3000", 11000)
      h = t.parameter_lesen("h")
      h.pop("u_eingang_min")                        # ohne Angabe → sonst Vorgabe 120 / otherwise default 120
      t.parameter_schreiben("h", h)
      self.assertEqual(geraet_roh(emu, t), 11000)
      emu, t = treiber_aus("alc3000", 115)
      h = t.parameter_lesen("h"); h.pop("u_eingang_min")
      t.parameter_schreiben("h", h)
      self.assertEqual(geraet_roh(emu, t), 115)

   def test_nichts_gelesen(self):
      emu, t = treiber_aus("alc5000", None)
      self.assertNotIn("u_eingang_min", t.parameter_lesen("h"))
      vorher = bytes(emu.h)
      with self.assertRaises(Rs232Error):
         t.parameter_schreiben("h", dict(u_eingang_min=120))
      self.assertEqual(bytes(emu.h), vorher)

   def test_neuer_wert_ausserhalb(self):
      emu, t = treiber_aus("alc5000", 120)
      h = t.parameter_lesen("h")
      for neu in (99, 123, 11000):
         with self.assertRaises(Rs232Error) as cm:
            t.parameter_schreiben("h", dict(h, u_eingang_min=neu))
         self.assertIn("100", str(cm.exception))
         self.assertEqual(geraet_roh(emu, t), 120)

   def test_geraetesicherung(self):
      # Wiederherstellen einer Sicherung mit 120, Gerät meldet 11000 → bleibt 11000
      # restoring a backup with 120 while the device reports 11000 → stays 11000
      emu, t = treiber_aus("alc5000", 120)
      s = GS.auslesen(t, [])
      emu2, t2 = treiber_aus("alc5000", 11000)
      fehler = GS.wiederherstellen(t2, s, ["parameter"])
      self.assertEqual(geraet_roh(emu2, t2), 11000)
      self.assertFalse([f for f in fehler if "h" in f.split(":")[0]], fehler)


class Dialog(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def _dialog(self, roh):
      from pyalc7t import geraetefunktionen as GF
      emu, t = treiber_aus("alc5000", roh)
      g = type("G", (), {})()
      g.ui = None; g.name = "ALC 5000"; g.commobject = t; g.commthread = None; g.status = STAT_ENABLED; g.kanaele = {}
      return GF.ParameterDialog(g), t

   def test_vor_dem_lesen_gesperrt(self):
      d, t = self._dialog(120)
      sp, f = d.felder[("h", "u_eingang_min")]
      self.assertFalse(sp.isEnabled())
      self.assertFalse(d.rohsperre[("h", "u_eingang_min")][0].isHidden())

   def test_120_frei(self):
      d, t = self._dialog(120)
      d._anzeigen("h", t.parameter_lesen("h"))
      sp, f = d.felder[("h", "u_eingang_min")]
      self.assertTrue(sp.isEnabled())
      self.assertTrue(d.rohsperre[("h", "u_eingang_min")][0].isHidden())
      sp.setValue(11.0)
      self.assertEqual(d._werte("h")["u_eingang_min"], 110)

   def test_unerwartet_gesperrt(self):
      for roh in (99, 123, 11000):
         d, t = self._dialog(roh)
         w = t.parameter_lesen("h")
         d._anzeigen("h", w)
         sp, f = d.felder[("h", "u_eingang_min")]
         h = d.rohsperre[("h", "u_eingang_min")][0]
         self.assertFalse(sp.isEnabled(), roh)
         self.assertFalse(h.isHidden())
         self.assertIn(str(roh), h.text())
         self.assertEqual(d._werte("h")["u_eingang_min"], roh)      # Zurückschreiben unverändert / unchanged


if __name__ == "__main__":
   unittest.main()
