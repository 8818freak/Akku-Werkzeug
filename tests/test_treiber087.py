# -*- coding: utf-8 -*-
# Mac-App 0.8.7: Sicherheitskorrekturen aus Doku/Pruefung_Treiberanalysen_eingeflossen_2026-12-26.md
# (S10 MC3000-Temperatureinheit, P12 ALM-7010-Stromstufe, G11 Aktivator nur Blei, E1/G40 ALC 5000 Kanal 2,
# G35b/G5/V3 Mindeststrom ALC 8000). Nie eine echte Schnittstelle – nur Emulatoren.
# 0.8.7: safety corrections from the driver analysis check. Never a real port – emulators only.
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t.alccore import *
from pyalc7t.alcrs232 import Rs232Error
from pyalc7t import treiberdatei as T, sammlungen, treiber_alc8xxx as A8, emulator as E
from pyalc7t import treiber_skyrc as S, emulator_skyrc as ES, treiber_alm as M


# ---------------------------------------------------------------------------- Hilfen / helpers
def mc3000(art="usb", fw=(1, 15), einheit=0):
   b = T.beschreibung("skyrc-mc3000")
   emu = ES.Mc3000Emulator(fw=fw, zeitraffer=1.0, t_einheit=einheit)
   t = S.Mc3000Treiber("emulator:" + art, "skyrc-mc3000", transport=emu.transport(art), beschreibung=b)
   info = t.verbinden()
   sammlungen.freigeben(b, t.seriennummer, True)
   return t, emu, info


def a8(schluessel):
   b = T.beschreibung(schluessel)
   emu = E.aus_beschreibung(b, 3000)
   t = A8.Alc8xxxTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   t.verbinden()
   sammlungen.freigeben(b, t.seriennummer, True)
   return emu, t


def kanal(**w):
   k = type("K", (), {})()
   k.AKTyp = AKKU_TYP_NIMH; k.AnzZellen = 2; k.UMess = 2.5; k.CNenn = 2.0; k.ILad = 0.5; k.IEntl = 0.5
   k.kanalnummer = 1; k.UNenn = 2.4
   for n, v in w.items():
      setattr(k, n, v)
   return k


def programm_schreiben(t):
   t.write_AKTyp(1, AKKU_TYP_NIMH); t.write_CNenn(1, 2.0); t.write_ILad(1, 1.0); t.write_IEntl(1, 0.5)
   t.write_Progr(1, PROG_LADEN)


# ---------------------------------------------------------------------------- 6. S10 MC3000
class Mc3000Temperatureinheit(unittest.TestCase):
   def test_umrechnung_zur_sicheren_seite(self):
      self.assertEqual(S.c_nach_f_ab(45), 113)
      self.assertEqual(S.c_nach_f_ab(20), 68)          # untere Grenze, darunter wäre AUS / lower limit
      self.assertEqual(S.c_nach_f_ab(70), 158)
      for c in range(20, 71):                          # nie wärmer als die °C-Grenze / never warmer
         self.assertLessEqual(S.f_nach_c(S.c_nach_f_ab(c)), c + 1e-9)
      self.assertAlmostEqual(S.f_nach_c(77.0), 25.0)

   def test_celsius_unveraendert(self):
      for art in ("usb", "ble"):
         t, emu, _ = mc3000(art)
         self.assertEqual(t.t_einheit, 0, art)
         programm_schreiben(t)
         self.assertEqual(emu.schaechte[0].prog["t_ab"], 45, art)
      t, emu, _ = mc3000("usb")
      m = t.messung(1, frisch=True)
      self.assertAlmostEqual(m["t_akku"], 25.3)
      self.assertAlmostEqual(m["t_system"], 31.2)

   def test_fahrenheit_schreiben_und_anzeigen(self):
      for art in ("usb", "ble"):
         t, emu, info = mc3000(art, einheit=1)
         self.assertEqual(t.t_einheit, 1, art)
         self.assertIn("°F", info["hinweis"], art)
         programm_schreiben(t)
         self.assertEqual(emu.schaechte[0].prog["t_ab"], 113, art)     # 45 °C → 113 °F, nicht 45 °F (= AUS)
         m = t.messung(1, frisch=True)
         self.assertAlmostEqual(m["t_akku"], 25.3 if art == "usb" else 25.0, places=1, msg=art)
         # Mac-App 0.8.7: Systemtemperatur laut Firmware 1.25/1.27 ebenfalls in der Geräteeinheit → umgerechnet
         # (USB); BLE liefert keine / system temperature also in the charger's unit → converted (USB); none via BLE
         if art == "usb":
            self.assertAlmostEqual(m["t_system"], 31.2, places=1)
         else:
            self.assertIsNone(m["t_system"])
      t, emu, _ = mc3000("usb", einheit=1)
      self.assertEqual(t.programm(1, frisch=True)["t_einheit"], 1)

   def test_vorzeichen_und_ble_grenze(self):
      """Firmware 1.25/1.27: Bit 15 = Minus, 0,1 Grad; BLE-Byte ≥ 128 bei °C unplausibel. / sign bit, BLE limit."""
      from pyalc7t import treiber_skyrc as S
      self.assertAlmostEqual(S._t16(0x8000 | 52), -5.2)
      self.assertAlmostEqual(S._t16(253), 25.3)
      r = bytearray(64); r[14:16] = bytes([0x80, 52]); r[18:20] = bytes([0x01, 0x38])
      m = S.messung_usb(bytes(r), (1, 15), 0)
      self.assertAlmostEqual(m["t_akku"], -5.2); self.assertAlmostEqual(m["t_system"], 31.2)
      b = bytearray(20); b[15] = 200
      self.assertIsNone(S.messung_ble(bytes(b), 0)["t_akku"])
      self.assertIsNotNone(S.messung_ble(bytes(b), 1)["t_akku"])        # 200 °F ≈ 93 °C, plausibel

   def test_einheit_unbekannt_verweigert(self):
      # BLE unter FW 1.14: Grunddaten (0x61) gibt es nicht → Einheit unbekannt / below FW 1.14: unit unknown
      t, emu, info = mc3000("ble", fw=(1, 13), einheit=1)
      self.assertIsNone(t.t_einheit)
      self.assertIn("Temperatureinheit unbekannt", info["hinweis"])
      self.assertNotIn(0x61, [b for _, b, _ in emu.log])
      vorher = dict(emu.schaechte[0].prog)
      with self.assertRaises(Rs232Error) as cm:
         programm_schreiben(t)
      self.assertIn("Temperatureinheit des MC3000 unbekannt", str(cm.exception))
      self.assertEqual(emu.schaechte[0].prog, vorher)
      befehle = [b for _, b, _ in emu.log]
      self.assertNotIn(0x11, befehle); self.assertNotIn(0xFE, befehle)   # nicht einmal gestoppt / not even stopped
      m = t.messung(1, frisch=True)
      self.assertIsNone(m["t_akku"]); self.assertEqual(m["t_akku_roh"], 77)
      self.assertIsNone(t.temperaturen())
      # ungültiger Einheitenwert per USB ebenso / invalid unit byte via USB likewise
      t, emu, _ = mc3000("usb", einheit=7)
      self.assertIsNone(t.t_einheit)
      with self.assertRaises(Rs232Error):
         programm_schreiben(t)
      self.assertNotIn(0x11, [b for _, b, _ in emu.log])
      self.assertIsNone(t.messung(1, frisch=True)["t_akku"])

   def test_ungueltige_vorgabe(self):
      t, _, _ = mc3000("usb", einheit=1)
      t.daten = dict(t.daten, kanaele=dict(t.daten["kanaele"], temp_abschaltung_vorgabe=15))
      with self.assertRaises(Rs232Error):
         t.cut_temp_geraet()

   def test_pruefpunkt(self):
      b = T.beschreibung("skyrc-mc3000")
      self.assertIn("temperatureinheit", [p["id"] for p in b.daten["pruefpunkte"]])


# ---------------------------------------------------------------------------- 7. P12 ALM 7010
class Alm7010Stromstufe(unittest.TestCase):
   def test_schwelle_12v(self):
      b = T.beschreibung("alm7010")
      for k in (1, 2):
         self.assertEqual(b.grenzen[k]["i_stufen"], [[12.0, 3.5], [1000.0, 2.5]])
      emu = E.aus_beschreibung(b, 3000)
      t = M.AlmTreiber("emulator", "alm7010", seriell=E.FakeSeriell(emu), beschreibung=b)
      self.assertAlmostEqual(t.kanalgrenze(1, 12.0), 3.5)          # 10 Zellen NiMH / 6 Zellen Blei
      self.assertAlmostEqual(t.kanalgrenze(1, 13.2), 2.5)          # 11 Zellen NiMH – vorher 3,5 A
      self.assertAlmostEqual(t.kanalgrenze(2, 14.4), 2.5)
      k = type("K", (), {})()
      k.AKTyp = AKKU_TYP_NICD_NIMH; k.AnzZellen = 11; k.UMess = 13.5; k.CNenn = 5.0; k.ILad = 3.5; k.IEntl = 0.0
      k.kanalnummer = 1; k.UNenn = 13.2
      self.assertIn("Ladestrom größer 2,5 A", t.start_pruefen(k))
      k.UNenn = 0                                                  # ohne Nennspannung: aus Zellen / from cells
      self.assertIn("Ladestrom größer 2,5 A", t.start_pruefen(k))
      k.AnzZellen = 10; k.UMess = 12.3; k.UNenn = 12.0
      self.assertNotIn("Ladestrom größer", t.start_pruefen(k))
      pp = {p["id"]: p for p in b.daten["pruefpunkte"]}
      self.assertIn("12,0 V", pp["i-18v"]["app"])


# ---------------------------------------------------------------------------- 8. G11 Aktivator
class AktivatorNurBlei(unittest.TestCase):
   def _schreiben(self, t, typ):
      t.write_AKTyp(2, typ); t.write_AnzZellen(2, 6); t.write_CNenn(2, 7.0); t.write_ILad(2, 0.7)
      t.write_IEntl(2, 0.35); t.write_Zusatz(2, aktivator=True)
      t.write_Progr(2, PROG_LADEN)

   def test_blei_ja_agm_nein(self):
      emu, t = a8("alc8500-2")
      self._schreiben(t, AKKU_TYP_BLEI)
      self.assertEqual(emu.kan[1]["flags"] & 1, 1)
      emu, t = a8("alc8500-2")
      self._schreiben(t, AKKU_TYP_AGM)
      self.assertEqual(emu.kan[1]["flags"] & 1, 0)
      self.assertIn("nicht bei AGM", t.korrektur_text(2) if hasattr(t, "korrektur_text") else t._korrektur[2])


# ---------------------------------------------------------------------------- 9. E1/G40 ALC 5000 Kanal 2
class Alc5000Kanal2(unittest.TestCase):
   def test_zellen_und_spannung(self):
      b = T.beschreibung("alc5000")
      self.assertEqual(b.daten["kanaele"]["spannung_max"][1], 10.0)
      for t in b.akkutypen:
         zm = t["zellen_max"][1]
         umax = dict_akku_uzelle_max[T.AKKUTYP_APP[t["app"]]]
         self.assertLessEqual(zm * umax, 10.0 + 1e-9, t["name"])   # Ub − 2 V bei 12 V / supply − 2 V at 12 V
      self.assertEqual(b.typ_nach_code(0)["zellen_max"], [20, 6])
      self.assertEqual(b.typ_nach_code(1)["zellen_max"], [20, 6])
      self.assertEqual(b.typ_nach_code(5)["zellen_max"], [7, 2])
      emu, t = a8("alc5000")
      self.assertIn("Höchstens 6 Zellen", t.start_pruefen(kanal(kanalnummer=2, AnzZellen=7, UMess=8.4, CNenn=1.0)))
      self.assertIn("k2-hoechstspannung", [p["id"] for p in b.daten["pruefpunkte"]])


# ---------------------------------------------------------------------------- 10. G35b/G5/V3 Mindeststrom
class Mindeststrom8000(unittest.TestCase):
   def test_10ma_wie_8500(self):
      b = T.beschreibung("alc8000")
      self.assertEqual(b.daten["kanaele"]["strom_min"], [0.04, 0.010, 0.010])
      self.assertEqual(T.beschreibung("alc8500-2").daten["kanaele"]["strom_min"][2:], [0.010, 0.010])
      self.assertIn("strom-min-k2", [p["id"] for p in b.daten["pruefpunkte"]])
      emu, t = a8("alc8000")
      self.assertIn("Mindeststrom", t.start_pruefen(kanal(kanalnummer=2, ILad=0.009, CNenn=0.5)))
      self.assertNotIn("Mindeststrom", t.start_pruefen(kanal(kanalnummer=2, ILad=0.010, IEntl=0.010, CNenn=0.5)))


if __name__ == "__main__":
   unittest.main()
