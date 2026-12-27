# -*- coding: utf-8 -*-
# Tests der Treiberschicht mit Emulatoren (nie eine echte Schnittstelle).
# Tests of the driver layer with emulators (never a real port).
import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *
from pyalc7t import treiber, treiber_alc8xxx as A8, emulator as E


def treiber8(kennung="h2.08     ", neu=True, modell="alc8500-2", kanaele=4, raffer=3000):
   emu = E.Alc8xxxEmulator(kennung=kennung, neu=neu, kanaele=kanaele, zeitraffer=raffer)
   t = A8.Alc8xxxTreiber("emulator", modell, seriell=E.FakeSeriell(emu))
   return emu, t


class Rahmen(unittest.TestCase):
   def test_escape_rundlauf(self):
      for nutz in (b"p\x00", bytes(range(256)), b"\x02\x03\x05"):
         r = A8.kodieren(nutz)
         self.assertEqual(r[0], 2); self.assertEqual(r[-1], 3)
         self.assertNotIn(2, r[1:-1]); self.assertNotIn(3, r[1:-1])
         self.assertEqual(A8.dekodieren(r[1:-1]), nutz)
      self.assertEqual(A8.kodieren(b"\x02"), b"\x02\x05\x12\x03")

   def test_temperatur(self):
      self.assertIsNone(A8.temperatur(0xABE0))
      self.assertAlmostEqual(A8.temperatur(2534), 25.34)
      self.assertAlmostEqual(A8.temperatur(0x9C40 + 550), -5.5)

   def test_stufen(self):
      for s, art in ((0, "leerlauf"), (0x0B, "pause"), (0x30, "entladen"), (0x40, "laden"), (0x80, "erhaltung"),
                     (0xB0, "entl_ende"), (0xD0, "notaus")):
         self.assertEqual(A8.stufe_art(s), art)

   def test_kanalparameter_alt_und_neu(self):
      p = A8.KanalParameter(kanal=1, akkunr=0x29, typ=1, zellen=4, ientl=5000, ilad=10000, kap=20000000, prog=3,
                            iform=2000, pause=60, flags=0, vollfaktor=120)
      neu = p.als_befehl(True); alt = p.als_befehl(False)
      self.assertEqual(len(neu), 19); self.assertEqual(len(alt), 18)
      q = A8.KanalParameter.aus_antwort(alt + b"\x00\x05")        # FW < 2: Anzahl Blocks
      self.assertEqual((q.ilad, q.kap, q.prog, q.messende, q.vollfaktor), (10000, 20000000, 3, 5, None))
      q = A8.KanalParameter.aus_antwort(alt + b"\x01\x00\x78\x40")  # FW ≥ 2 mit zusätzlicher Ladestufe
      self.assertEqual((q.messende, q.vollfaktor), (256, 120))


class Treiber8xxx(unittest.TestCase):
   def test_verbinden_neu_alt(self):
      _, t = treiber8()
      i = t.verbinden(); self.assertEqual(i["kanaele"], 4); self.assertTrue(t.neu); self.assertEqual(i["hinweis"], "")
      _, t = treiber8("b1.62    ", False, "alc8500")
      i = t.verbinden(); self.assertFalse(t.neu); self.assertIn("b1.62", i["version"])
      _, t = treiber8("h2.08     ", True, "alc8500")
      self.assertIn("passende Modell", t.verbinden()["hinweis"])

   def test_programmieren_starten_messen_stoppen(self):
      emu, t = treiber8()
      t.verbinden()
      t.write_AKTyp(1, AKKU_TYP_NIMH); t.write_AnzZellen(1, 6); t.write_CNenn(1, 2.5); t.write_ILad(1, 1.2); t.write_IEntl(1, 0.6)
      t.write_Progr(1, PROG_TEST)
      # genau EIN P-Befehl mit allen Werten / exactly ONE P command with all values
      ps = [c for c in emu.log if c[:1] == b"P"]
      self.assertEqual(len(ps), 1)
      self.assertEqual(t.read_Progr(1), PROG_TEST); self.assertEqual(t.read_AnzZellen(1), 6)
      self.assertAlmostEqual(t.read_ILad(1), 1.2); self.assertAlmostEqual(t.read_CNenn(1), 2.5)
      self.assertEqual(ps[0][2], 0x28)            # kein Datenbankplatz / no database slot
      t.write_KanAktivieren(1, True)
      self.assertEqual(t.read_KanStatus(1), KSTAT_AKTIV)
      u, i, c = t.read_Mess(1)
      self.assertGreater(u, 1000); self.assertGreater(i, 0)
      t.write_KanAktivieren(1, False)
      self.assertEqual(t.read_KanStatus(1), KSTAT_INAKTIV)

   def test_korrektur_wird_gemeldet(self):
      emu, t = treiber8(); t.verbinden()
      emu.korrigiere_strom = 0.8
      t.write_ILad(2, 2.0); t.write_Progr(2, PROG_LADEN)
      self.assertIn("Ladestrom", t.korrektur_text(2))
      self.assertEqual(t.korrektur_text(2), "")

   def test_zu_viele_zellen(self):
      _, t = treiber8(); t.verbinden()
      t.write_AnzZellen(1, 30)
      with self.assertRaises(A8.Rs232Error):
         t.write_Progr(1, PROG_LADEN)

   def test_laufender_kanal_wird_nicht_umprogrammiert(self):
      _, t = treiber8(raffer=1); t.verbinden()
      t.write_Progr(1, PROG_LADEN); t.write_KanAktivieren(1, True)
      with self.assertRaises(A8.Rs232Error):
         t.write_Progr(1, PROG_ENTLADEN)

   def test_nak(self):
      _, t = treiber8(); t.verbinden()
      with self.assertRaises(A8.Rs232Error):
         t.anfrage(b"p\x09", versuche=1)

   def test_datenbank_parameter_temperatur(self):
      _, t = treiber8(); t.verbinden()
      e = A8.DatenbankEintrag(platz=7, name="Gigaset", typ=1, zellen=2, kap=8000000, ientl=1000, ilad=2000, pause=60, flags=1)
      self.assertEqual(t.db_schreiben(e).name, "Gigaset")
      d = t.db_lesen(7)
      self.assertEqual((d.name, d.zellen, d.kap, d.ilad, d.flags), ("Gigaset", 2, 8000000, 2000, 1))
      g = t.parameter_lesen("g"); self.assertEqual(g["ue_nimh"], 1000)
      g["ue_nimh"] = 900
      self.assertEqual(t.parameter_schreiben("g", g)["ue_nimh"], 900)
      self.assertIn("kontrast", t.parameter_lesen("j"))
      tt = t.temperaturen(frisch=True)
      self.assertIsNone(tt["akku"]); self.assertAlmostEqual(tt["trafo"], 30.0)

   def test_alt_protokoll_ohne_hj(self):
      _, t = treiber8("b1.62    ", False, "alc8500"); t.verbinden()
      with self.assertRaises(A8.Rs232Error):
         t.parameter_lesen("h")
      d = A8.DatenbankEintrag(platz=1, name="Alt", typ=0, zellen=1, kap=1, ientl=1, ilad=1, pause=0, flags=0)
      self.assertEqual(len(d.als_befehl(False)), 23)
      self.assertEqual(len(d.als_befehl(True)), 25)

   def test_logger(self):
      for kenn, neu, mod in (("h2.08     ", True, "alc8500-2"), ("b1.62    ", False, "alc8500")):
         emu, t = treiber8(kenn, neu, mod); t.verbinden()
         t.write_ILad(2, 1.0); t.write_Progr(2, PROG_LADEN); t.write_KanAktivieren(2, True)
         for _ in range(4):
            t.read_Mess(2); time.sleep(0.15)
         pkt = t.logger_lesen(2)
         self.assertGreater(len(pkt), 10, kenn)
         self.assertEqual(pkt[1][0] - pkt[0][0], 5)
         self.assertAlmostEqual(pkt[0][2], 1.0)
         self.assertTrue(3.0 < pkt[0][1] < 8.0)

   def test_grenzen(self):
      _, t = treiber8()
      self.assertAlmostEqual(t.kanalgrenze(1, 4.8), 5.0)
      self.assertAlmostEqual(t.kanalgrenze(1, 24.0), 40 / 24.0)
      self.assertEqual(t.nachbar(3), (4, 1.0)); self.assertIsNone(t.nachbar(1))
      _, t = treiber8("i2.06     ", True, "alc8000", 3)
      self.assertEqual(t.nachbar(2), (3, 1.0))


class Verzeichnis(unittest.TestCase):
   def test_modelle(self):
      ms = treiber.modelle()
      self.assertEqual(ms[0].schluessel, "alc7000"); self.assertTrue(ms[0].getestet)
      for m in ms[1:]:
         self.assertFalse(m.getestet)
         self.assertIn("ungetestet", m.anzeigename())
         self.assertTrue(m.quelle)
      self.assertIn(AKKU_TYP_LIFEPO4, treiber.modell("alc8500-2").akkutypen)
      self.assertNotIn(AKKU_TYP_LIFEPO4, treiber.modell("alc8500").akkutypen)
      self.assertIn(PROG_FORMIEREN, treiber.modell("alc8500-2").programme)
      self.assertNotIn(PROG_FORMIEREN, treiber.modell("alc7000").programme)

   def test_alc7000_ueber_pty(self):
      emu = E.Alc7000Emulator(zeitraffer=600)
      name, (m, s) = E.pty_starten(emu)
      t = treiber.oeffnen("alc7000", name)
      t.open()
      try:
         i = t.verbinden()
         self.assertEqual(i["kennung"], "ALC7000")
         t.write_AKTyp(1, AKKU_TYP_NIMH)          # wird auf NiCd/NiMH abgebildet / mapped
         self.assertEqual(t.read_AKTyp(1), AKKU_TYP_NICD_NIMH)
         self.assertEqual(t.kanalgrenze(1, 24.0), 1.2)
         self.assertEqual(t.endstufen_paar(2), 1)
      finally:
         t.close(); os.close(s)   # Master bleibt offen (Lesethread blockiert sonst beim Schließen unter macOS)


class Empfehlung(unittest.TestCase):
   def test_schluessel(self):
      from pyalc7t import geraet
      self.assertEqual(geraet.schluessel(1, 3), 3); self.assertEqual(geraet.schluessel(2, 1), 21)
      self.assertEqual(geraet.aus_schluessel(23), (2, 3)); self.assertEqual(geraet.aus_schluessel(4), (1, 4))

   def test_grenzen_je_geraet(self):
      from pyalc7t import empfehlung as EMP

      class G: pass

      class K:
         def __init__(s, g, k):
            s.alc7t = g; s.kanalnummer = k; s.titel = "K%d" % k
            s.KanStatus = KSTAT_INAKTIV; s.AkStatus = AKSTAT_KEIN_AKKU; s.ILad = s.IEntl = 0

      g7 = G(); g7.commobject = treiber.oeffnen("alc7000", ""); g7.info = treiber.modell("alc7000")
      g8 = G(); g8.commobject = treiber.oeffnen("alc8500-2", ""); g8.info = treiber.modell("alc8500-2")
      g7.kanaele = {k: K(g7, k) for k in range(1, 5)}; g8.kanaele = {k: K(g8, k) for k in range(1, 5)}
      haupt = G(); haupt.kanaele = dict(g7.kanaele); haupt.kanaele.update({20 + k: v for k, v in g8.kanaele.items()})
      v = dict(akkutyp=AKKU_TYP_NIMH, zellen=4, cnenn=10.0, ilad=1, ientl=1, profil="maximal", chemie="NiMH")
      self.assertAlmostEqual(EMP.empfehlen(v, 1, haupt)["ilad"], 3.5)
      self.assertAlmostEqual(EMP.empfehlen(v, 21, haupt)["ilad"], 5.0)
      vli = dict(v, akkutyp=AKKU_TYP_LIION, zellen=2, chemie="Li-Ion")
      self.assertTrue(str(EMP.bester_kanal(vli, haupt)).startswith("2"))   # nur das ALC 8500-2 kann Li-Ion


if __name__ == "__main__":
   unittest.main()
