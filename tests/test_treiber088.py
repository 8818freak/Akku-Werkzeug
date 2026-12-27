# -*- coding: utf-8 -*-
# Mac-App 0.8.8: Treiberposten aus Doku/Recherche_offene_Treiberpunkte_2026-12-26.md und
# Doku/Recherche_weitere_Fremdprogramme_2026-12-26.md. Nie eine echte Schnittstelle – nur Emulatoren.
# 0.8.8: driver items from both research documents. Never a real port – emulators only.
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *
from pyalc7t.alcrs232 import Rs232Error
from pyalc7t import treiberdatei as T, sammlungen, treiber_alc8xxx as A8, emulator as E
from pyalc7t import treiber_skyrc as S, emulator_skyrc as ES


# ---------------------------------------------------------------------------- Hilfen / helpers
def mc3000(art="usb", fw=(1, 15), einheit=0, **quirks):
   b = T.beschreibung("skyrc-mc3000")
   emu = ES.Mc3000Emulator(fw=fw, zeitraffer=1.0, t_einheit=einheit)
   for k, v in quirks.items():
      setattr(emu, k, v)
   tr = emu.transport(art)
   t = S.Mc3000Treiber("emulator:" + art, "skyrc-mc3000", transport=tr, beschreibung=b)
   t.verbinden()
   sammlungen.freigeben(b, t.seriennummer, True)
   return t, emu, tr


def a8(schluessel, **emu_attr):
   b = T.beschreibung(schluessel)
   emu = E.aus_beschreibung(b, 3000)
   for k, v in emu_attr.items():
      setattr(emu, k, v)
   t = A8.Alc8xxxTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   info = t.verbinden()
   return emu, t, info


def kanal(**w):
   k = type("K", (), {})()
   d = dict(kanalnummer=1, AKTyp=AKKU_TYP_NIMH, AnzZellen=1, CNenn=2.0, ILad=0.5, IEntl=0.5, UMess=1.25, UNenn=1.2)
   d.update(w)
   for n, v in d.items():
      setattr(k, n, v)
   return k


def nimh_schreiben(t, k=1, ilad=0.5):
   t.write_AKTyp(k, AKKU_TYP_NIMH); t.write_CNenn(k, 2.0); t.write_ILad(k, ilad); t.write_IEntl(k, 0.5)
   t.write_Progr(k, PROG_LADEN)


# ---------------------------------------------------------------------------- MC3000
class Mc3000Rueckvergleich(unittest.TestCase):
   """M1/M2 (Fremdprogramme Nr. 1/2): zurücklesen, vergleichen, Startsperre."""

   def test_still_zurueckgesetzt_sperrt(self):
      t, emu, _ = mc3000(still_zuruecksetzen=True)
      with self.assertRaises(Rs232Error) as cm:
         nimh_schreiben(t)
      self.assertIn("nicht übernommen", str(cm.exception))
      self.assertIn("Li-Ion", str(cm.exception))
      self.assertTrue(t.startsperre(1))
      t.usb_bestaetigen()
      with self.assertRaises(Rs232Error):
         t.write_KanAktivieren(1, 1)
      self.assertIn("nicht übernommen", t.start_pruefen(kanal()))
      self.assertEqual(emu.schaechte[0].zustand, 0)          # nichts gestartet / nothing started
      # Gerät verhält sich wieder → neues Schreiben hebt die Sperre auf / device behaves → lock lifted
      emu.still_zuruecksetzen = False
      nimh_schreiben(t)
      self.assertEqual(t.startsperre(1), "")

   def test_zeitueberschreitung_trotzdem_zurueckgelesen(self):
      t, emu, tr = mc3000()
      alt = tr.austausch

      def stumm_nach_11(rahmen, befehl, antwort=True, pause_s=0.0):
         r = alt(rahmen, befehl, antwort, pause_s)
         if befehl == S.PROGRAMM_SCHREIBEN:
            raise Rs232Error("Keine Antwort vom MC3000 (USB, Befehl 0x11)")
         return r
      tr.austausch = stumm_nach_11
      nimh_schreiben(t)                     # Programm steht trotzdem → kein Fehler / program stored anyway
      self.assertEqual(t.startsperre(1), "")

   def test_start_vergleicht_alle_bereiten(self):
      t, emu, _ = mc3000()
      nimh_schreiben(t, 1); nimh_schreiben(t, 2)
      # Schacht 2 am Gerät verstellt (z. B. Tasten) / slot 2 changed at the device
      emu.schaechte[1].prog["u_lade"] = 4200
      t.usb_bestaetigen()
      with self.assertRaises(Rs232Error) as cm:
         t.write_KanAktivieren(1, 1)
      self.assertIn("Schacht 2", str(cm.exception))
      self.assertEqual([s.zustand for s in emu.schaechte], [0, 0, 0, 0])

   def test_fremdes_programm_in_rueckfrage(self):
      t, emu, _ = mc3000()
      nimh_schreiben(t, 1)
      txt = t.start_rueckfrage(1, True)
      self.assertIn("fremdes Programm", txt)               # Schacht 2 (Akku, nicht von der App) / slot 2
      self.assertIn("Schacht 4", txt)

   def test_usb_stumm_bei_ble(self):
      t, emu, _ = mc3000()
      emu.ble_verbunden = True
      with self.assertRaises(Rs232Error) as cm:
         t.messung(1, frisch=True)
      self.assertIn("Bluetooth", str(cm.exception))
      self.assertIn("SkyRC-App", str(cm.exception))


class Mc3000Verhalten(unittest.TestCase):
   def test_leerschacht_usb(self):
      t, emu, _ = mc3000(usb_leer_mv=1000)
      self.assertTrue(t.leer_unsicher(3))
      self.assertFalse(t.leer_unsicher(1))
      self.assertIn("möglicherweise leer", t.start_rueckfrage(1, True))
      b, emub, _ = mc3000("ble", usb_leer_mv=1000)
      self.assertFalse(b.leer_unsicher(3))                 # BLE meldet 0 V / BLE reports 0 V

   def test_ruhe_nach_usb_start(self):
      t, emu, tr = mc3000()
      nimh_schreiben(t, 1)
      tr.ruhe_nach_start_s = 0.4
      t.usb_bestaetigen(); t.write_KanAktivieren(1, 1)
      t0 = time.monotonic()
      t.messung(1, frisch=True)
      self.assertGreaterEqual(time.monotonic() - t0, 0.3)

   def test_anlauf_zeitueberschreitung_still(self):
      t, emu, tr = mc3000()
      nimh_schreiben(t, 1)
      t.messung(1, frisch=True)
      t.usb_bestaetigen(); t.write_KanAktivieren(1, 1)
      t.messung(1, frisch=True)
      emu.ble_verbunden = True              # Antworten bleiben aus / replies missing
      self.assertIsNotNone(t.messung(1, frisch=True))     # im Anlauf: alter Wert / during run-up: cached

   def test_ble_start_nach_fertig(self):
      t, emu, _ = mc3000("ble")
      emu.schaechte[0].zustand = 4
      with self.assertRaises(Rs232Error) as cm:
         t.write_KanAktivieren(1, 1)
      self.assertIn("erst stoppen", str(cm.exception))
      emu.schaechte[0].zustand = 137
      with self.assertRaises(Rs232Error):
         t.write_KanAktivieren(1, 1)

   def test_alle_stoppen_ble(self):
      t, emu, _ = mc3000("ble")
      for s in emu.schaechte:
         if s.akku:
            s.zustand = 1
      self.assertEqual(t.alle_stoppen(), [])
      self.assertTrue(all(s.zustand == 0 for s in emu.schaechte))
      self.assertIn(("ble", S.STOPPEN), [(a, b) for a, b, _ in emu.log])

   def test_schacht_echo(self):
      t, emu, _ = mc3000(falsches_echo=1)
      self.assertEqual(t.messung(1, frisch=True)["schacht"], 0)      # einmal wiederholt / retried once
      emu.falsches_echo = 5
      with self.assertRaises(Rs232Error):
         t.messung(2, frisch=True)

   def test_produkttext(self):
      b = T.beschreibung("skyrc-mc3000")
      self.assertEqual(b.erkennung["produkttext"], "STM32 Custm HID")
      emu = ES.Mc3000Emulator()
      tr = emu.transport("usb"); tr.produkt = "Irgendwas"
      t = S.Mc3000Treiber("emulator:usb", "skyrc-mc3000", transport=tr, beschreibung=b)
      self.assertIn("Produkttext", t.verbinden()["hinweis"])


class Mc3000Grenzen(unittest.TestCase):
   def test_spannungsgrenzen(self):
      t, emu, _ = mc3000()
      ty = t._typ(3)
      self.assertEqual(S.spannung_grenzen_fehler(ty, dict(u_lade=1650, u_entl=1000)), "")
      self.assertIn("Ladeschluß", S.spannung_grenzen_fehler(ty, dict(u_lade=4200, u_entl=1000)))
      self.assertIn("Entladeschluß", S.spannung_grenzen_fehler(ty, dict(u_lade=1650, u_entl=500)))

   def test_start_pruefen_programm_im_geraet(self):
      t, emu, _ = mc3000()
      nimh_schreiben(t, 1)
      self.assertEqual(t.start_pruefen(kanal()), "")
      emu.schaechte[0].prog.update(typ=0, u_lade=4200)       # am Gerät verstellt / changed at the device
      m = t.start_pruefen(kanal())
      self.assertIn("LiIon", m)

   def test_ruhespannung(self):
      t, emu, _ = mc3000("ble")
      emu.schaechte[0].u = 3700.0                            # Li-Akku im NiMH-Schacht / Li cell, NiMH program
      self.assertIn("paßt nicht", t.ruhe_warnung(1))
      self.assertIn("Trotzdem starten", t.start_rueckfrage(1, True))
      emu.schaechte[3].u = 1100.0                            # Li-Typ mit 1,1 V / Li type at 1.1 V
      self.assertIn("unter 2,0 V", t.ruhe_warnung(4))
      emu.schaechte[0].u = 1250.0; t._mess.clear()
      self.assertEqual(t.start_rueckfrage(1, True), "")

   def test_ladeleistung_gesamt(self):
      t, emu, _ = mc3000()
      # Schacht 1–3 laden schon mit je 4,2 V × 3 A / slots 1–3 already charge at 4.2 V × 3 A
      for k in (1, 2, 3):
         t._mess[k] = (time.monotonic(), dict(zustand=1, u=4200, i=3000))
      m = t.start_pruefen(kanal(kanalnummer=4, AKTyp=AKKU_TYP_LIION, ILad=3.0, UMess=3.7, CNenn=3.0))
      self.assertIn("aller Schächte zusammen", m)

   def test_zustaende(self):
      t, emu, _ = mc3000()
      emu.schaechte[0].zustand = 140; t._mess.clear()
      self.assertIn("Innenwiderstand", t.zustand_text(1))
      emu.schaechte[0].zustand = 150; t._mess.clear()
      self.assertIn("unbekannter Fehler", t.zustand_text(1))

   def test_naion_erst_ab_125(self):
      t, emu, _ = mc3000(fw=(1, 15))
      with self.assertRaises(Rs232Error):
         t.write_AKTyp(1, AKKU_TYP_NAION)
      t2, emu2, _ = mc3000(fw=(1, 25))
      t2.write_AKTyp(1, AKKU_TYP_NAION); t2.write_CNenn(1, 1.5); t2.write_ILad(1, 0.5); t2.write_IEntl(1, 0.5)
      t2.write_Progr(1, PROG_LADEN)
      self.assertEqual(emu2.schaechte[0].prog["typ"], 9)
      self.assertLessEqual(emu2.schaechte[0].prog["u_lade"], 4000)

   def test_ble_schreiben_bleibt_gesperrt(self):
      b = T.beschreibung("skyrc-mc3000")
      self.assertEqual(b.daten["ble"]["schreiben"], "ungeprüft")
      self.assertEqual(b.daten["ble"]["ble_programm_ab_fw"], "1.23")
      ids = [p["id"] for p in b.daten["pruefpunkte"]]
      self.assertNotIn("usb-einzelstart", ids); self.assertNotIn("zustand-140", ids)
      self.assertIn("usb-rueckvergleich", ids)


# ---------------------------------------------------------------------------- ELV
class Elv(unittest.TestCase):
   def test_alc8000_kanalindex(self):
      emu, t, info = a8("alc8000")
      self.assertEqual(t._k(1), 1)
      self.assertEqual(sorted(emu.kan), [1, 2, 3])
      self.assertEqual(t.index_hinweis, "")                 # Index 0 → NAK erwartet / expected NAK
      self.assertTrue(t.b.ungeprueft)                        # Schreiben gesperrt bis zur Freigabe / writes locked
      with self.assertRaises(Rs232Error):
         t.anfrage(b"A\x01\x00", erwartet="a")
      self.assertGreater(t.read_Mess(1)[0], 0)              # Lesen geht / reading works

   def test_db_name(self):
      self.assertEqual(A8.db_name("Akku_Äpfel!"), "Akku-äpfe")
      self.assertEqual(A8.db_name("AA 2,5 Ah"), "AA 2.5 Ah")
      e = A8.DatenbankEintrag(platz=1, name="x@y#z", typ=1, zellen=4, kap=0, ientl=0, ilad=0, pause=0, flags=0,
                              vollfaktor=250)
      self.assertIn(b"xyz", e.als_befehl(True, T.beschreibung("alc8500-2")))

   def test_vollfaktor_null_ist_aus(self):
      emu, t, _ = a8("alc8500-2")
      emu.kan[0]["vollfaktor"] = 0
      self.assertEqual(t.kanalparameter(1).vollfaktor, 250)
      emu.kan[0]["vollfaktor"] = 0xFA
      self.assertEqual(t.kanalparameter(1).vollfaktor, 250)

   def test_fuehlerbit_nur_mit_messung(self):
      emu, t, _ = a8("alc8500-2")
      t.write_AKTyp(1, AKKU_TYP_NIMH); t.write_AnzZellen(1, 4); t.write_CNenn(1, 2.0); t.write_ILad(1, 1.0)
      t.write_Zusatz(1, fuehler=True); t.write_Progr(1, PROG_LADEN)
      self.assertEqual(t.kanalparameter(1).flags & 2, 0)
      self.assertIn("ABE0h", t.korrektur_text(1))

   def test_querpruefung(self):
      self.assertEqual(A8.querpruefung(dict(ue_lipo=3100, uh_lipo=4150, ul_lipo=4200, lager_li42=3700)), [])
      self.assertTrue(A8.querpruefung(dict(uh_lipo=4250, ul_lipo=4200)))
      self.assertTrue(A8.querpruefung(dict(ue_pb=2300, uh_pb=2260)))
      self.assertTrue(A8.querpruefung(dict(lager_li42=4180, uh_lipo=4150)))
      self.assertEqual(A8.querpruefung(dict(lager_nizn=1730, uh_nizn=1650, ul_nizn=1900)), [])   # Werkswerte

   def test_querpruefung_beim_schreiben(self):
      emu, t, _ = a8("alc8500-2")
      h = t.parameter_lesen("h")
      h["uh_lipo"] = h["ul_lipo"] + 10
      with self.assertRaises(Rs232Error) as cm:
         t.parameter_schreiben("h", h)
      self.assertIn("passen nicht", str(cm.exception))

   def test_lifepo4_vorgabe(self):
      b = T.beschreibung("alc8500-2")
      f = [f for f in b.parameter_saetze["j"].felder if f.name == "ul_lifepo"][0]
      self.assertAlmostEqual(float(f.vorgabe), 3.60)

   def test_usb_kennungen(self):
      self.assertIn("18EF:E00E", T.beschreibung("alc3000").erkennung["usb"])
      self.assertIn("18EF:E003", T.beschreibung("alc5000").erkennung["usb"])
      self.assertIn("0403:FB5B", T.beschreibung("alc5000").erkennung["usb"])

   def test_satzlaengen_erste_generation(self):
      emu, t, info = a8("alc8500")
      self.assertTrue(t.satz_hinweis.startswith("Lesesätze wie belegt"), t.satz_hinweis)

   def test_neue_pruefpunkte(self):
      for s, ids in (("alc3000", ("startcodes", "tonbits", "entlade-c")),
                     ("alc5000", ("startcodes", "tonbits", "entlade-c", "k1-entladen-w")),
                     ("alc8500", ("satzlaengen",))):
         vorhanden = [p["id"] for p in T.beschreibung(s).daten["pruefpunkte"]]
         for i in ids:
            self.assertIn(i, vorhanden, (s, i))

   def test_alc7000_ein_c(self):
      from pyalc7t import treiber as TR
      t = TR.Alc7000Treiber.__new__(TR.Alc7000Treiber)
      t.b = T.beschreibung("alc7000")
      k = kanal(AKTyp=AKKU_TYP_NICD_NIMH, AnzZellen=4, CNenn=1.0, ILad=1.5, IEntl=0.2, UMess=5.0, UNenn=4.8)
      self.assertIn("1 C", t.start_pruefen(k))
      k.ILad = 1.0
      self.assertNotIn("1 C", t.start_pruefen(k))


if __name__ == "__main__":
   unittest.main()
