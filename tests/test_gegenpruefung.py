# -*- coding: utf-8 -*-
# Mac-App 3.6: Korrekturen aus der Gegenprüfung der Treiber (Doku/Gegenpruefung_Treiber.md,
# Doku/Protokolle_PMess4Win_ALMWIN.md). Nie eine echte Schnittstelle – nur Emulatoren.
# corrections from the driver cross-check. Never a real port – emulators only.
import os, sys, datetime, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *
from pyalc7t import treiberdatei as T, treiber, treiber_alc8xxx as A8, emulator as E, restzeit as R


def treiber_aus(schluessel, kennung=None):
   b = T.beschreibung(schluessel)
   emu = E.aus_beschreibung(b, 3000)
   if kennung:
      emu.kennung = kennung
   t = A8.Alc8xxxTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   t.verbinden()
   return emu, t


def kanal(**w):
   k = type("K", (), {})()
   k.AKTyp = AKKU_TYP_NIMH; k.AnzZellen = 2; k.UMess = 2.5; k.CNenn = 2.0; k.ILad = 0.5; k.IEntl = 0.5
   k.kanalnummer = 1; k.UNenn = 2.4
   for n, v in w.items():
      setattr(k, n, v)
   return k


class EntladeC(unittest.TestCase):
   def test_werte_alle_treiber(self):
      soll = {0: 25, 1: 15, 2: 2, 3: 20, 4: 1, 5: 20, 6: 20, 7: 10, 8: 1}
      for n in ("alc3000", "alc5000", "alc8000", "alc8500", "alc8500-2", "voltcraft-alc8500"):
         for t in T.beschreibung(n).akkutypen:
            self.assertEqual(float(t["entlade_c_max"]), soll[int(t["code"])], (n, t["name"]))
      agm = T.beschreibung("alc8500-2").typ_nach_code(8)
      self.assertEqual(float(agm["lade_c_max"]), 1.0)

   def test_liion_ueber_0_2_c_nicht_gesperrt(self):
      emu, t = treiber_aus("alc8500-2")
      k = kanal(AKTyp=AKKU_TYP_LIION, AnzZellen=2, UMess=7.4, CNenn=2.0, ILad=1.0, IEntl=2.0)
      self.assertNotIn("Entladestrom über", t.start_pruefen(k))        # 1 C (früher über 0,2 C gesperrt)
      k.IEntl = 4.5
      self.assertIn("Entladestrom über 2 C", t.start_pruefen(k))

   def test_lipo_vor_2_08(self):
      k = kanal(AKTyp=AKKU_TYP_LIPO, AnzZellen=2, UMess=7.4, CNenn=1.0, ILad=0.5, IEntl=3.0)
      emu, t = treiber_aus("alc8500-2")                                   # h2.08
      self.assertNotIn("Entladestrom über", t.start_pruefen(k))
      emu, t = treiber_aus("alc8500-2", kennung="h2.07     ")
      self.assertIn("Entladestrom über 2 C", t.start_pruefen(k))
      emu, t = treiber_aus("alc3000")                                     # g2.01: kein 2.08
      self.assertIn("Entladestrom über 2 C", t.start_pruefen(k))


class Geraete(unittest.TestCase):
   def test_alc3000(self):
      b = T.beschreibung("alc3000")
      self.assertEqual([t["zellen_max"] for t in b.akkutypen], [[14], [14], [5], [5], [8], [6]])
      self.assertEqual(b.aktivator_kanaele, []); self.assertFalse(b.kann("aktivator"))
      self.assertTrue(b.kann("transponder"))
      self.assertEqual(b.parameter_saetze["h"].feld("ul_pb").max, 2.45)        # 3.8: vorsichtiger Wert bis bestätigt

   def test_alc5000(self):
      b = T.beschreibung("alc5000")
      self.assertEqual(b.aktivator_kanaele, [1]); self.assertTrue(b.kann("aktivator"))
      self.assertEqual(b.grenzen[1]["w_entladen"], 60.0)
      self.assertEqual(b.typ_nach_code(1)["zellen_max"], [20, 6])   # 0.8.7 (E1): vorher 7
      emu, t = treiber_aus("alc5000")
      self.assertIn("Höchstens 6 Zellen", t.start_pruefen(kanal(kanalnummer=2, AnzZellen=8, UMess=9.6)))   # 0.8.7
      self.assertIn("Nennkapazität", t.start_pruefen(kanal(CNenn=0.2)))     # Kanal 1 ab 400 mAh

   def test_alc8000(self):
      b = T.beschreibung("alc8000")
      self.assertEqual(b.typ_nach_code(0)["zellen_max"], [20, 10, 10])
      self.assertEqual(b.daten["kanaele"]["strom_min"], [0.04, 0.010, 0.010])   # 0.8.7 (G35b): vorher 8 mA
      self.assertEqual(b.gegenprueft, "nein")

   def test_lowbat(self):
      for n in ("alc3000", "alc5000"):
         f = T.beschreibung(n).parameter_saetze["h"].feld("u_eingang_min")
         self.assertEqual((f.teiler, f.einheit, f.min, f.max, f.vorgabe), (10.0, "V", 10.0, 12.2, 12.0))
         self.assertEqual(f.anzeige(120), 12.0)
      f = T.beschreibung("alc8500-2").parameter_saetze["h"].feld("u_eingang_min")
      self.assertFalse(f.schreibbar); self.assertIn("nicht abgefragt", f.titel)


class Zusatzbefehle(unittest.TestCase):
   def test_uhr_5000(self):
      emu, t = treiber_aus("alc5000")
      z = datetime.datetime(2026, 12, 25, 14, 30, 5)
      t.uhr_stellen(z)
      self.assertEqual(t.uhr_lesen(), z)
      emu, t = treiber_aus("alc8500-2")
      with self.assertRaises(Exception):
         t.uhr_lesen()

   def test_transponder_3000(self):
      emu, t = treiber_aus("alc3000")
      t.aktiven_akku_setzen(5)
      self.assertEqual(t.aktiver_akku_lesen(), 5)
      t.transponder(5, True)
      self.assertEqual(emu.transponder[5], 1)
      emu, t = treiber_aus("alc8500-2")
      with self.assertRaises(Exception):
         t.aktiver_akku_lesen()


class Format(unittest.TestCase):
   def test_gegenprueft(self):
      self.assertEqual(T.beschreibung("alc8500-2").gegenprueft, "quellen-3")
      self.assertEqual(T.beschreibung("voltcraft-alc8500").gegenprueft, "quellen-3")
      self.assertEqual(T.beschreibung("alc7000").gegenprueft, "quellen-3")
      d = T.zusammenfuehren(T._roh_lesen(os.path.join(os.path.dirname(T.__file__), "treiber", "alc8500-2.toml")), {})
      d["gegenprueft"] = "vielleicht"
      self.assertTrue(any("gegenprueft" in f for f in T.pruefen(d)))

   def test_leistung_gemeinsam(self):
      b = T.beschreibung("alc8500-2")
      self.assertEqual(b.leistungsgruppe(2), dict(kanaele=[1, 2], va=40.0))
      self.assertIsNone(T.beschreibung("alc3000").leistungsgruppe(1))
      d = T.zusammenfuehren(T._roh_lesen(os.path.join(os.path.dirname(T.__file__), "treiber", "alc8500-2.toml")), {})
      d["kanaele"]["leistung_gemeinsam"] = [{"kanaele": [1, 9], "va": 0}]
      f = T.pruefen(d)
      self.assertTrue(any("Kanal 9" in x for x in f)); self.assertTrue(any("va" in x for x in f))

   def test_leistung_in_restzeit(self):
      b = T.beschreibung("alc8500-2")
      co = type("C", (), {"b": b})()
      geraet = type("G", (), {})(); geraet.commobject = co
      k1 = kanal(kanalnummer=1, KanStatus=1, IRichtg=STRR_LADEN, UMess=14.0, IMess=2.5)   # 35 VA
      k2 = kanal(kanalnummer=2, KanStatus=0, UMess=12.0, UNenn=12.0, ILad=3.0)
      geraet.kanaele = {1: k1, 2: k2}
      k1.alc7t = geraet; k2.alc7t = geraet
      frei, g = R.leistung_frei(k2)
      self.assertAlmostEqual(frei, 5.0)
      lage = dict(ilad=3.0)
      R._leistung_kappen(k2, lage)
      self.assertAlmostEqual(lage["ilad"], 5.0 / 12.0, places=3)
      self.assertIn("40 VA", lage["leistung_hinweis"])


class Alc7000(unittest.TestCase):
   def k7(self, **w):
      k = kanal(**w)
      k.alc7t = type("G", (), {})(); k.alc7t.kanaele = {3: kanal(kanalnummer=3, ILad=0, IEntl=0), 4: kanal(kanalnummer=4, ILad=0, IEntl=0)}
      return k

   def test_grenzen_verschaerft(self):
      t = treiber.Alc7000Treiber("emulator", "alc7000")
      self.assertAlmostEqual(t.kanalgrenze(1, 7.2), 3.5)
      self.assertAlmostEqual(t.kanalgrenze(1, 9.6), 2.4)         # früher 3,0 A (28,8 W)
      self.assertAlmostEqual(t.kanalgrenze(1, 14.4), 1.2)        # früher 2,0 A
      self.assertAlmostEqual(t.kanalgrenze(1, 4.8), 3.5)
      self.assertAlmostEqual(t.kanalgrenze(3, 4.8), 1.0)
      m = t.start_pruefen(self.k7(kanalnummer=3, AnzZellen=11, UMess=13.0, UNenn=13.2, ILad=0.2, IEntl=0.2))
      self.assertIn("Höchstens 10 Zellen", m)
      m = t.start_pruefen(self.k7(kanalnummer=1, AnzZellen=8, UMess=9.6, UNenn=9.6, ILad=3.0, IEntl=1.0))
      self.assertIn("Ladestrom größer 2,40 A", m)   # 0.9.4: Dezimalkomma / decimal comma
      self.assertIn("Mindeststrom", t.start_pruefen(self.k7(ILad=0.005)))
      self.assertIn("Nennkapazität", t.start_pruefen(self.k7(CNenn=120.0, ILad=1.0)))
      # Unveränderte Fälle bleiben ohne Meldung / unchanged cases stay silent
      self.assertEqual(t.start_pruefen(self.k7(kanalnummer=1, AnzZellen=4, UMess=5.0, UNenn=4.8, ILad=1.0, IEntl=0.5)), "")


if __name__ == "__main__":
   unittest.main()
