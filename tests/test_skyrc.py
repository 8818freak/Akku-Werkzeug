# -*- coding: utf-8 -*-
# Mac-App 0.5.0: Tests für den SkyRC-MC3000-Treiber – nur mit Emulator, nie mit echtem USB/Bluetooth
# tests for the SkyRC MC3000 driver – emulator only, never real USB/Bluetooth
import os
import sys
import tempfile
import time
import tomllib
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ.setdefault("HOME", tempfile.mkdtemp())

from pyalc7t.alccore import *
from pyalc7t.alcrs232 import Rs232Error
from pyalc7t import treiber_skyrc as S, emulator_skyrc as ES, treiberdatei as T, sammlungen


def treiber(art="usb", fw=(1, 15), frei=True):
   b = T.beschreibung("skyrc-mc3000")
   emu = ES.Mc3000Emulator(fw=fw, zeitraffer=1.0)
   t = S.Mc3000Treiber("emulator:" + art, "skyrc-mc3000", transport=emu.transport(art), beschreibung=b)
   t.verbinden()
   sammlungen.freigeben(b, t.seriennummer, frei)
   return t, emu


class Kanal(object):
   def __init__(self, **k):
      self.kanalnummer = 1; self.AKTyp = AKKU_TYP_NIMH; self.AnzZellen = 1; self.UMess = 1.25
      self.CNenn = 2.0; self.ILad = 1.0; self.IEntl = 0.5; self.UNenn = 1.2
      self.__dict__.update(k)


class Rahmen(unittest.TestCase):
   def test_usb_beispiele(self):
      # Beispiele aus der Protokolldoku (✔3 S, D, J) / examples from the protocol document
      self.assertEqual(S.usb_rahmen(0x05)[:7], bytes.fromhex("0F 03 05 00 05 FF FF"))
      self.assertEqual(S.usb_rahmen(0xFE)[:7], bytes.fromhex("0F 03 FE 00 FE FF FF"))
      self.assertEqual(S.usb_rahmen(0x5F, b"\x02")[:8], bytes.fromhex("0F 04 5F 00 02 61 FF FF"))
      self.assertEqual(len(S.usb_rahmen(0x55, b"\x00")), 64)

   def test_sperrliste(self):
      with self.assertRaises(S.BefehlGesperrt):
         S.usb_rahmen(0x88)                              # Firmware-Update-Modus / firmware update mode
      with self.assertRaises(S.BefehlGesperrt):
         S.ble_rahmen(0x66)                              # Kalibrier-Reset / calibration reset
      with self.assertRaises(S.BefehlGesperrt):
         S.ble_rahmen(0x65)                              # Werksreset ohne Rückfrage / factory reset unconfirmed
      self.assertEqual(S.ble_rahmen(0x65, bestaetigt=True)[1], 0x65)
      with self.assertRaises(S.BefehlGesperrt):
         S.usb_rahmen(0x57)                              # unbekannt für USB / unknown for USB
      with self.assertRaises(S.BefehlGesperrt):
         S.ble_rahmen(0x5F)                              # Programm lesen gibt es per BLE nicht / no BLE program read
      # auch über den Treiber nicht / not through the driver either
      t, emu = treiber()
      with self.assertRaises(S.BefehlGesperrt):
         t._austausch(0x88)
      self.assertEqual(emu.verboten, [])
      self.assertFalse(any(b == 0x88 for _, b, _ in emu.log))

   def test_ble_summe_mit_startbyte(self):
      r = S.ble_rahmen(0x55, b"\x01")
      self.assertEqual(len(r), 20)
      self.assertEqual(r[19], sum(r[:19]) & 0xFF)
      self.assertEqual(r[19], (0x0F + 0x55 + 1) & 0xFF)

   def test_programmsatz_je_firmware(self):
      t, _ = treiber()
      p = t.programmsatz(1, PROG_LADEN, dict(typ=3, nenn=2000, ilad=1000, ientl=500))
      neu = S.usb_rahmen(0x11, S.usb_programm(p, (1, 12)))
      alt = S.usb_rahmen(0x11, S.usb_programm(p, (1, 11)))
      self.assertEqual(neu[1], 0x20)                     # 32 → Daten Byte 4…32
      self.assertEqual(alt[1], 0x1D)                     # 29 → Daten Byte 4…29
      self.assertEqual(neu[33], sum(neu[2:33]) & 0xFF)
      self.assertEqual(neu[34:36], b"\xff\xff")
      self.assertEqual(alt[6], 2400 // 100)              # Kapazität / 100 in einem Byte
      p["kap"] = 30000
      with self.assertRaises(Rs232Error):
         S.usb_programm(p, (1, 11))

   def test_ble_programm_zwei_rahmen(self):
      t, _ = treiber("ble")
      p = t.programmsatz(2, PROG_LADEN, dict(typ=0, nenn=3000, ilad=1500, ientl=500))
      r1, r2 = S.ble_programm(p, 0b0010)
      self.assertEqual((len(r1), len(r2)), (20, 20))
      self.assertEqual((r1[0], r1[1], r1[2], r1[3], r1[4]), (0x0F, 0x11, 2, 0, 0))
      self.assertEqual((r1[11] << 8) | r1[12], 4200)     # TARGET vor CUT (A) / target before cut
      self.assertEqual((r1[13] << 8) | r1[14], 3000)
      self.assertEqual(r2[19], sum(r1 + r2[:19]) & 0xFF)


class Treiber(unittest.TestCase):
   def test_lesen(self):
      for art in ("usb", "ble"):
         t, _ = treiber(art)
         self.assertEqual(t.version, "FW 1.15, HW 2.2")
         self.assertEqual(t.read_Mess(1), [1250, 0, 0])
         self.assertEqual(t.read_AkStatus(3), AKSTAT_KEIN_AKKU)
         self.assertEqual(t.read_AKTyp(4), AKKU_TYP_LIION)
         self.assertEqual(t.read_AnzZellen(1), 1)

   def test_kein_selbststart_nach_programm(self):
      for art in ("usb", "ble"):
         t, emu = treiber(art)
         t.write_AKTyp(1, AKKU_TYP_ENELOOP); t.write_CNenn(1, 2.0); t.write_ILad(1, 1.0); t.write_IEntl(1, 0.5)
         t.write_Progr(1, PROG_LADEN)
         self.assertEqual(emu.schaechte[0].prog["typ"], 6)
         self.assertEqual([s.zustand for s in emu.schaechte], [0, 0, 0, 0], art)
         self.assertNotIn(0x05, [b for _, b, _ in emu.log], art)
         if art == "ble":
            befehle = [b for _, b, _ in emu.log]
            self.assertLess(befehle.index(0xFE), befehle.index(0x11))   # erst Stopp der Maske / stop first

   def test_usb_start_nur_mit_rueckfrage(self):
      t, emu = treiber()
      text = t.start_rueckfrage(1, True)
      self.assertIn("ALLE", text)
      self.assertIn("Schacht 2", text); self.assertIn("Schacht 4", text); self.assertNotIn("Schacht 3", text)
      with self.assertRaises(Rs232Error):
         t.write_KanAktivieren(1, 1)
      self.assertEqual([s.zustand for s in emu.schaechte], [0, 0, 0, 0])
      t.usb_bestaetigen()
      t.write_KanAktivieren(1, 1)
      self.assertEqual([s.zustand for s in emu.schaechte], [1, 1, 0, 1])   # alle bereiten / all ready slots
      with self.assertRaises(Rs232Error):
         t.write_KanAktivieren(1, 1)                     # Bestätigung gilt einmal / confirmation used once
      t.write_KanAktivieren(1, 0)                        # Stopp immer erlaubt / stop always allowed
      self.assertEqual([s.zustand for s in emu.schaechte], [0, 0, 0, 0])

   def test_ble_einzelstart(self):
      t, emu = treiber("ble")
      self.assertEqual(t.start_rueckfrage(2, True), "")
      t.write_KanAktivieren(2, 1)
      self.assertEqual([s.zustand for s in emu.schaechte], [0, 1, 0, 0])

   def test_ohne_freigabe_gesperrt(self):
      t, emu = treiber(frei=False)
      with self.assertRaises(Rs232Error):
         t.write_ILad(1, 1.0)
      t.usb_bestaetigen()
      with self.assertRaises(Rs232Error):
         t._austausch(0x05, antwort=False)
      self.assertNotIn(0x05, [b for _, b, _ in emu.log])

   def test_grenzen(self):
      t, _ = treiber()
      self.assertEqual(t.kanalgrenze(1, 1.2, False), 1.0)
      self.assertEqual(t.kanalgrenze(1, 1.2, True), 3.0)
      self.assertIn("Entladestrom größer 1 A", t.start_pruefen(Kanal(IEntl=1.5)))
      self.assertIn("einen Akku je Schacht", t.start_pruefen(Kanal(AnzZellen=4)))
      self.assertIn("über 5,0 V", t.start_pruefen(Kanal(UMess=6.0)))
      self.assertEqual(t.start_pruefen(Kanal()), "")
      p = t.programmsatz(1, PROG_LADEN, dict(typ=3, nenn=2000, ilad=1000, trickle=200))
      self.assertEqual(p["trickle"], 50)                 # höchstens 50 mA / at most 50 mA
      with self.assertRaises(Rs232Error):
         t.programmsatz(1, PROG_LADEN, dict(typ=5, nenn=2000, ilad=1000, trickle=20))   # NiZn ohne Erhaltung

   def test_betriebsart_je_typ_und_lagern(self):
      t, _ = treiber()
      self.assertEqual(t.programmsatz(1, PROG_ENTLADEN, dict(typ=5, ientl=500))["modus"], 2)   # NiZn
      self.assertEqual(t.programmsatz(1, PROG_ENTLADEN, dict(typ=3, ientl=500))["modus"], 3)   # NiMH
      p = t.programmsatz(1, PROG_LAGERN, dict(typ=0, nenn=3000, ilad=1000, ientl=500))
      self.assertEqual((p["modus"], p["u_lade"]), (2, 3800))
      with self.assertRaises(Rs232Error):
         t.programmsatz(1, PROG_LAGERN, dict(typ=3, nenn=2000, ilad=500))                     # nur Li
      self.assertEqual(t.programmsatz(1, PROG_FORMIEREN, dict(typ=3, nenn=2000, ilad=200))["zeit_ab"], 0)

   def test_zustaende(self):
      t, emu = treiber()
      emu.schaechte[0].zustand = 138
      t._mess.clear()
      self.assertEqual(t.zustand_text(1), "Kurzschluß")   # Mac-App 0.8.8 (S27)
      self.assertEqual(t.read_AkStatus(1), AKSTAT_FEHLER)
      emu.schaechte[0].zustand = 140; t._mess.clear()
      self.assertEqual(t.zustand_text(1), "Akku zu schlecht (hoher Innenwiderstand)")   # 0.8.8 (S27)

   def test_system_ble_ab_114(self):
      t, _ = treiber("ble", fw=(1, 13))
      with self.assertRaises(Rs232Error):
         t.grunddaten()
      t, emu = treiber("ble", fw=(1, 15))
      self.assertEqual(t.grunddaten()["u_eingang_min"], 11000)
      with self.assertRaises(S.BefehlGesperrt):
         t.werksreset()
      self.assertNotIn(0x65, [b for _, b, _ in emu.log])
      self.assertTrue(t.werksreset(bestaetigt=True))

   def test_temperatur_unplausibel(self):
      r = bytearray(64); r[0] = 0x55; r[14:16] = (0x7F, 0xFF)
      self.assertIsNone(S.messung_usb(bytes(r))["t_akku"])
      # Mac-App 0.8.7: Bit 15 = Minus (Firmware 1.25/1.27), vorher maskiert / bit 15 = minus, before masked
      r[14:16] = (0x80, 52)
      self.assertAlmostEqual(S.messung_usb(bytes(r))["t_akku"], -5.2)
      r[14:16] = (0x00, 253)
      self.assertAlmostEqual(S.messung_usb(bytes(r))["t_akku"], 25.3)


class Treiberdatei(unittest.TestCase):
   def test_typen(self):
      b = T.beschreibung("skyrc-mc3000")
      apps = [t["app"] for t in b.akkutypen]
      self.assertIn("eneloop", apps); self.assertIn("ram", apps)
      # Mac-App 0.8.8 (S17): Na-Ion (Code 9) nur ab Firmware 1.25 / sodium-ion only from firmware 1.25
      na = [t for t in b.akkutypen if t["code"] == 9]
      self.assertEqual(len(na), 1); self.assertEqual(na[0]["ab_firmware"], "1.25")
      self.assertLessEqual(na[0]["u_lade_max"], 4.00)
      self.assertTrue(b.ungeprueft)
      with open(b.datei, "rb") as f:
         d = tomllib.load(f)
      self.assertEqual(T.pruefen(d), [])
      d["akkutypen"][0]["code"] = 9            # ohne ab_firmware 1.25 abgelehnt / rejected without ab_firmware
      self.assertTrue(any("Na-Ion" in x for x in T.pruefen(d)))
      self.assertFalse(d["ble"]["selbststart_nach_programm"])

   def test_suche_und_treibertest(self):
      from pyalc7t import geraetesuche, treibertest as TT
      z = geraetesuche.schnittstellen(comports=lambda: [], hidliste=[dict(pfad="DevSrvsID:4711", produkt="")])
      self.assertEqual(z[0]["port"], "hid:DevSrvsID:4711")
      self.assertEqual(z[0]["vorschlag"], ["skyrc-mc3000"])
      t, emu = treiber()
      TT.mitschnitt_an(t)
      erg = [TT.schritt_ausfuehren(t, s, t.seriennummer) for s in TT.lese_schritte(t)]
      self.assertEqual([e["fehler"] for e in erg if e["fehler"]], [])
      self.assertTrue(any(e["id"] == "K1.mc3000" for e in erg))
      self.assertNotIn(bytes.fromhex(t.seriennummer), b"".join(e["rx"] for e in erg))   # Kennung geschwärzt
      self.assertIsNone(TT.schreibtest_moeglich(t, t.seriennummer)[0])
      self.assertEqual(emu.verboten, [])


if __name__ == "__main__":
   unittest.main()
