# -*- coding: utf-8 -*-
# Mac-App 3.7: Protokollfamilie elv-alm (ELV ALM 7004/7006/7010/9010) – nur mit dem Emulator, nie eine echte
# Schnittstelle. / protocol family elv-alm – emulator only, never a real port.
import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t.alccore import *
from pyalc7t import treiberdatei as T, treiber, treiber_alm as M, emulator as E, sammlungen as S
from pyalc7t.alcrs232 import Rs232Error


def alm(schluessel, freigegeben=True, variante=None):
   b = T.beschreibung(schluessel)
   emu = E.aus_beschreibung(b, 3000)
   if variante:
      emu.variante = variante
   t = M.AlmTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   if freigegeben:
      S.freigeben(b, "", True)
   else:
      S.freigeben(b, "", False)
   return emu, t


def kanal(**w):
   k = type("K", (), {})()
   k.AKTyp = AKKU_TYP_NICD_NIMH; k.AnzZellen = 4; k.UMess = 5.0; k.CNenn = 2.0; k.ILad = 0.2; k.IEntl = 0.2
   k.kanalnummer = 1; k.UNenn = 4.8
   for n, v in w.items():
      setattr(k, n, v)
   return k


class Rahmen(unittest.TestCase):
   def test_messwert_praefix(self):
      # Mac-App 0.4.1: feste Breite (LogView); Präfix-Sätze und abweichende Sätze werden verworfen
      # fixed width (LogView); prefixed and deviating records are rejected
      self.assertEqual(M.messwert_lesen("L05801,00200,00012"), ("L", 5801, 200, 12))
      self.assertEqual(M.messwert_lesen(" 04900,00000,00000")[0], " ")
      for falsch in ("L5801,200,12", "E:5801,200,12", "L::234,1000,5", "L:@234,1000,5", "L:2345,00100,00005",
                     "L12", "X05801,00200,00012", "L05801,00200", "L0580A,00200,00012"):
         with self.assertRaises(ValueError, msg=falsch):
            M.messwert_lesen(falsch)

   def test_stufen(self):
      self.assertEqual(M.stufen(4, 1200, 1.2), 4)
      self.assertEqual(M.stufen(6, 2000, 2.0), 6)
      self.assertEqual(M.stufen(2, 3600, 1.2), 6)        # Li-Ion in 1,2-V-Stufen

   def test_steuerzeichen_und_ack(self):
      emu, t = alm("alm7004")
      emu.antwort_02 = True                              # führendes STX wird überlesen
      self.assertEqual(t.verbinden()["kennung"], "ALM 7004")
      self.assertTrue(t.anfrage("S", "0", schreiben=True))


class Geraete(unittest.TestCase):
   def test_erkennung_alle(self):
      for key, name in (("alm7004", "ALM 7004"), ("alm7006", "ALM 7006"), ("alm7010", "ALM 7010"), ("alm9010", "ALM 9010 M")):
         emu, t = alm(key)
         v = t.verbinden()
         self.assertEqual(v["kennung"], name); self.assertEqual(v["hinweis"], "")
      emu, t = alm("alm7004", variante="1")
      self.assertIn("ALM 7010", t.verbinden()["hinweis"])

   def test_basis_nicht_waehlbar(self):
      self.assertNotIn("alm-basis", [m.schluessel for m in treiber.modelle(True)])
      self.assertIn("alm7010", [m.schluessel for m in treiber.modelle()])
      self.assertTrue(T.beschreibung("alm-basis").nur_vorlage)
      self.assertFalse(T.beschreibung("alm7004").nur_vorlage)
      self.assertIs(treiber.modell("alm7006").klasse, M.AlmTreiber)

   def test_laden_und_messen(self):
      emu, t = alm("alm7006")
      t.verbinden()
      t.write_AKTyp(1, AKKU_TYP_NICD_NIMH); t.write_AnzZellen(1, 4); t.write_CNenn(1, 2.0)
      t.write_ILad(1, 0.2); t.write_IEntl(1, 0.2)
      t.write_Progr(1, PROG_LADEN)
      self.assertEqual(t.read_Progr(1), PROG_LADEN)
      self.assertIn("P200,4", emu.log); self.assertIn("IC10", emu.log); self.assertIn("FL", emu.log)
      self.assertNotIn("TN", emu.log)                   # T nur bei mehreren Akkutypen
      t.write_KanAktivieren(1, True)
      self.assertEqual(t.read_KanStatus(1), KSTAT_AKTIV)
      u, i, c = t.read_Mess(1)
      self.assertGreater(u, 4000); self.assertEqual(i, 200)
      self.assertEqual(t.read_IRichtg(1), STRR_LADEN)
      t.write_KanAktivieren(1, False)
      self.assertEqual(t.read_KanStatus(1), KSTAT_INAKTIV)

   def test_manueller_strom_und_kanalwahl(self):
      emu, t = alm("alm7010")
      t.verbinden()
      t.write_AKTyp(2, AKKU_TYP_BLEI); t.write_AnzZellen(2, 6); t.write_CNenn(2, 7.0); t.write_ILad(2, 0.7)
      t.write_IEntl(2, 0.35)
      t.write_Progr(2, PROG_LADEN)
      self.assertIn("K2", emu.log); self.assertIn("P700,6", emu.log); self.assertIn("IC10", emu.log)
      self.assertIn("TB", emu.log)
      t.write_ILad(2, 0.333); t.write_Progr(2, PROG_LADEN)
      self.assertIn("IM333", emu.log)
      self.assertEqual(emu.k, 2)

   def test_getrennte_stroeme_9010(self):
      emu, t = alm("alm9010")
      t.verbinden()
      t.write_AKTyp(1, AKKU_TYP_NICD_NIMH); t.write_AnzZellen(1, 10); t.write_CNenn(1, 10.0)
      t.write_ILad(1, 1.0); t.write_IEntl(1, 5.0)
      t.write_Progr(1, PROG_ENTLADEN_LADEN)
      self.assertIn("IL1000", emu.log); self.assertIn("IE5000", emu.log)

   def test_lithium_stufen_7010(self):
      emu, t = alm("alm7010")
      t.verbinden()
      # Mac-App 0.4.0: Li-Ion-Schreibbefehle am 7010 bis zum Gerätetest gesperrt; Stufenrechnung mit aufgehobener
      # Sperre prüfen (wie nach einer Klärung) / Li-Ion writes locked; check the step logic with the lock lifted
      with self.assertRaises(Rs232Error):
         t.write_AKTyp(1, AKKU_TYP_LIPO)
      import copy
      t.b = copy.copy(t.b)
      t.b.akkutypen = [{k: v for k, v in typ.items() if k != "schreiben_gesperrt"} for typ in t.b.akkutypen]
      t.write_AKTyp(1, AKKU_TYP_LIPO); t.write_AnzZellen(1, 2); t.write_CNenn(1, 2.0); t.write_ILad(1, 1.0)
      t.write_Progr(1, PROG_LADEN)
      self.assertIn("P200,6", emu.log); self.assertIn("TL", emu.log)

   def test_schreibsperre_ungeprueft(self):
      emu, t = alm("alm7004", freigegeben=False)
      self.assertTrue(t.b.ungeprueft)
      t.verbinden(); t.read_Mess(1); t.read_KanStatus(1)          # Lesen geht sofort / reading works at once
      with self.assertRaises(Rs232Error):
         t.write_ILad(1, 0.1)
      with self.assertRaises(Rs232Error):
         t.anfrage("S", "1", schreiben=True)
      self.assertNotIn("S1", emu.log)
      S.freigeben(t.b, "", True)
      t.write_ILad(1, 0.1)

   def test_startpruefung(self):
      emu, t = alm("alm7004")
      self.assertEqual(t.start_pruefen(kanal()), "")
      self.assertIn("größer 0,999 A", t.start_pruefen(kanal(CNenn=5.0, ILad=1.5)))
      self.assertIn("über C/1", t.start_pruefen(kanal(CNenn=0.5, ILad=0.8)))
      self.assertIn("Höchstens 12 Zellen", t.start_pruefen(kanal(AnzZellen=13, UMess=16.0)))   # 0.4.1: 700x 12 Zellen
      self.assertIn("Nennkapazität", t.start_pruefen(kanal(CNenn=150.0, ILad=1.0)))
      self.assertIn("kennt den Akkutyp", t.start_pruefen(kanal(AKTyp=AKKU_TYP_LIPO)))
      emu, t = alm("alm7010")
      self.assertAlmostEqual(t.kanalgrenze(1, 12.0), 3.5)
      self.assertAlmostEqual(t.kanalgrenze(1, 24.0), 2.5)


class Format(unittest.TestCase):
   def test_akkutypen_ergaenzen(self):
      basis = {"akkutypen": [{"code": 1, "name": "a"}, {"code": 2, "name": "b"}], "x": 1}
      kind = {"akkutypen_ergaenzen": True, "akkutypen": [{"code": 2, "name": "B"}, {"code": 3, "name": "c"}]}
      erg = T.zusammenfuehren(basis, kind)
      self.assertEqual([t["name"] for t in erg["akkutypen"]], ["a", "B", "c"])
      self.assertNotIn("akkutypen_ergaenzen", erg)
      ohne = T.zusammenfuehren(basis, {"akkutypen": [{"code": 3, "name": "c"}]})
      self.assertEqual([t["name"] for t in ohne["akkutypen"]], ["c"])     # ohne Schalter: ersetzt

   def test_pruefen_elv_alm(self):
      d = T.zusammenfuehren(T._roh_lesen(os.path.join(os.path.dirname(T.__file__), "treiber", "alm-basis.toml")), {})
      self.assertEqual(T.pruefen(d), [])
      d["akkutypen"][0]["zeichen"] = "X"
      d["programme"][0]["code"] = 5
      d["strom"]["modi"] = ["C/3"]
      f = T.pruefen(d)
      self.assertTrue(any("zeichen" in x for x in f)); self.assertTrue(any("ASCII" in x for x in f))
      self.assertTrue(any("C/3" in x for x in f))

   def test_assistent_emulator(self):
      from pyalc7t import treiberassistent as TA
      d = TA.entwurf(T.beschreibung("alm7010"), "mein-alm", "Mein ALM", "X", "Test", "", 2, {}, None)
      ok, z = TA.emulator_test(d)
      self.assertTrue(ok, z)
      self.assertTrue(any("ALM 7010" in x for x in z))


class Suche(unittest.TestCase):
   def test_alm_abfragen(self):
      from pyalc7t import geraetesuche as SU
      alm_m = [b for b in T.alle()[0] if b.protokoll == "elv-alm" and not b.nur_vorlage]

      def oeffnen(schluessel, port):
         b = T.beschreibung(schluessel)
         emu = E.AlmEmulator(variante="2", beschreibung=b)
         t = M.AlmTreiber(port, schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
         t.open = lambda: None
         return t
      k = SU.alm_abfragen("/dev/null-test", alm_m, oeffnen)
      self.assertEqual((k["kennung"], k["schluessel"]), ("ALM 7006", "alm7006"))


if __name__ == "__main__":
   unittest.main()
