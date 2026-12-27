# -*- coding: utf-8 -*-
# Mac-App 3.8: Uhr (ALC 5000), Transponder/aktiver Akku (ALC 3000), Befehlsfreigabe, gemeinsame Ladeleistung in der
# Startprüfung, vorsichtige Werte. Nie eine echte Schnittstelle – nur Emulatoren.
# clock, transponder, command unlock, shared power in the start check, cautious values. Emulators only.
import os, sys, datetime, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *
from pyalc7t import treiberdatei as T, treiber_alc8xxx as A8, emulator as E, sammlungen as S, zusatzfunktionen as Z


def treiber_aus(schluessel):
   b = T.beschreibung(schluessel)
   emu = E.aus_beschreibung(b, 3000)
   t = A8.Alc8xxxTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   t.verbinden()
   return emu, t


def kanal(**w):
   k = type("K", (), {})()
   k.AKTyp = AKKU_TYP_NIMH; k.AnzZellen = 10; k.UMess = 12.5; k.CNenn = 10.0; k.ILad = 3.0; k.IEntl = 1.0
   k.kanalnummer = 1; k.UNenn = 12.0; k.KanStatus = KSTAT_INAKTIV; k.IRichtg = 0; k.IMess = 0.0
   k.Aufz = False; k.akku_nr = ""; k.akku_anzeige = ""; k.Beschreibung = ""
   k.show_conf = lambda: None
   for n, v in w.items():
      setattr(k, n, v)
   return k


class Uhr(unittest.TestCase):
   def test_lesen_stellen_und_freigabe(self):
      emu, t = treiber_aus("alc5000")
      self.assertTrue(t.b.befehl_bestaetigt("echtzeituhr"))
      self.assertEqual(S.befehl_gesperrt(t.b, t.seriennummer, "echtzeituhr"), "")
      z = datetime.datetime(2026, 12, 26, 9, 30, 15)
      t.uhr_stellen(z)
      self.assertEqual(t.uhr_lesen(), z)
      self.assertEqual(Z.uhr_text(z), "26.12.2026 09:30:15")

   def test_andere_geraete_ohne_uhr(self):
      emu, t = treiber_aus("alc8500-2")
      self.assertFalse(t.b.kann("echtzeituhr"))
      self.assertFalse(t.b.befehl_bestaetigt("echtzeituhr"))


class Transponder(unittest.TestCase):
   def test_befehlsfreigabe(self):
      emu, t = treiber_aus("alc3000")
      sn = t.seriennummer
      self.assertFalse(t.b.befehl_bestaetigt("transponder"))
      S.befehl_freigeben(t.b, sn, "transponder", False)
      self.assertIn("einer Quelle", S.befehl_gesperrt(t.b, sn, "transponder"))
      S.befehl_freigeben(t.b, sn, "transponder", True)
      self.assertEqual(S.befehl_gesperrt(t.b, sn, "transponder"), "")
      # andere Seriennummer: eigene Freigabe nötig / other serial needs its own unlock
      self.assertNotEqual(S.befehl_gesperrt(t.b, "ANDERE", "transponder"), "")
      # allgemeine Treiberfreigabe löscht die Befehlsfreigabe nicht / driver unlock keeps command unlocks
      # Mac-App 0.9.1: ALC 3000 ist bis zum Gerätetest schreibgesperrt – ohne Treiberfreigabe greift zuerst diese Sperre
      # 0.9.1: ALC 3000 is write-locked until the device test – without driver unlock this lock applies first
      S.freigeben(t.b, sn, False)
      self.assertIn("Gerätetest", S.befehl_gesperrt(t.b, sn, "transponder"))
      S.freigeben(t.b, sn, True)
      self.assertEqual(S.befehl_gesperrt(t.b, sn, "transponder"), "")
      S.befehl_freigeben(t.b, sn, "transponder", False)

   def test_anlernen_einlegen_erkennen(self):
      emu, t = treiber_aus("alc3000")
      self.assertFalse(emu.transponder_einlegen(7))                 # nicht angelernt / not learned
      t.transponder(7, True)
      self.assertTrue(emu.transponder_einlegen(7))
      self.assertEqual(t.aktiver_akku_lesen(), 7)
      t.aktiven_akku_setzen(3)
      self.assertEqual(t.aktiver_akku_lesen(), 3)
      t.transponder(7, False)
      self.assertFalse(emu.transponder_einlegen(7))

   def test_zuordnung_und_vorwahl(self):
      emu, t = treiber_aus("alc3000")
      Z.zuordnung_setzen(t, 7, akku="A12")
      Z.zuordnung_setzen(t, 7, angelernt=True)
      self.assertEqual(Z.zuordnungen(t)[7]["akku"], "A12")
      self.assertTrue(Z.zuordnungen(t)[7]["angelernt"])
      k1 = kanal()
      g = type("G", (), {})(); g.commobject = t; g.kanaele = {1: k1}; g.name = "ALC 3000 PC"
      g.show_message = lambda m: None
      self.assertTrue(Z.akku_erkannt(g, 7))
      self.assertEqual((k1.akku_nr, k1.Beschreibung), ("A12", "Akku A12"))
      self.assertEqual(g.transponder_platz, 7)
      # laufende Aufzeichnung: nichts ändern / running recording: no change
      k1.akku_nr = "B1"; k1.Aufz = True
      self.assertFalse(Z.akku_erkannt(g, 7))
      self.assertEqual(k1.akku_nr, "B1")
      Z.zuordnung_setzen(t, 7, akku="", angelernt=False)
      self.assertNotIn(7, Z.zuordnungen(t))

   def test_abfrage_im_geraetethread(self):
      from pyalc7t import alcthread, alckanal
      emu, t = treiber_aus("alc3000")
      Z.zuordnung_setzen(t, 4, akku="T4")
      k1 = kanal()
      g = type("G", (), {})(); g.commobject = t; g.kanaele = {1: k1}; g.name = "ALC 3000 PC"
      g.show_message = lambda m: None
      th = type("Th", (), {})(); th.kanaele = {1: k1}
      th._transponder = lambda geraet: alcthread.cls_AlcThread._transponder(th, geraet)
      alt = alckanal.ui_call
      alckanal.ui_call = lambda f: f()
      try:
         emu.aktiv = 0
         th._transponder(g)                     # erstes Lesen: Platz 0, keine Zuordnung
         self.assertEqual(k1.akku_nr, "")
         t.transponder(4, True); emu.transponder_einlegen(4)
         th._transponder(g)                     # innerhalb 10 s: nicht erneut gelesen
         self.assertEqual(k1.akku_nr, "")
         th._transponder_zeit = -99
         th._transponder(g)
         self.assertEqual(k1.akku_nr, "T4")
         self.assertNotIn(b"N", [x[:1] for x in emu.log[-3:]])     # nur gelesen / read only
      finally:
         alckanal.ui_call = alt


class Leistung(unittest.TestCase):
   def test_gemeinsame_leistung_startpruefung(self):
      emu, t = treiber_aus("alc8500")
      k1 = kanal(ILad=3.0)                                      # 12 V × 3 A = 36 VA ≤ 40
      self.assertNotIn("Ladeleistung", t.start_pruefen(k1))
      k1.ILad = 4.0                                             # 48 VA
      self.assertIn("40 VA Ladeleistung", t.start_pruefen(k1))
      # Nachbar K2 lädt mit 12 V × 2 A = 24 VA → frei 16 VA / neighbour charging
      k1.ILad = 3.0
      k2 = kanal(kanalnummer=2, KanStatus=KSTAT_AKTIV, IRichtg=STRR_LADEN, UMess=12.0, IMess=2.0)
      geraet = type("G", (), {})(); geraet.kanaele = {1: k1, 2: k2}; geraet.commobject = t
      k1.alc7t = geraet; k2.alc7t = geraet
      m = t.start_pruefen(k1)
      self.assertIn("frei noch 16 VA", m); self.assertIn("1,333 A", m)
      k1.ILad = 1.3
      self.assertNotIn("Ladeleistung", t.start_pruefen(k1))

   def test_ohne_gruppe(self):
      emu, t = treiber_aus("alc3000")
      self.assertEqual(A8.leistung_pruefen(t.b, kanal(AnzZellen=4, ILad=1.0)), "")


class Werte(unittest.TestCase):
   def test_vorsichtige_werte(self):
      for n in ("alc3000", "alc5000", "alc8000", "alc8500-2", "voltcraft-alc8500"):
         f = T.beschreibung(n).parameter_saetze["h"].feld("ul_pb")
         self.assertEqual((f.max, f.vorgabe), (2.45, 2.35), n)
      self.assertEqual(T.beschreibung("alm7004").daten["kanaele"]["grenzen"][0]["i_laden"], 0.999)
      self.assertEqual(T.beschreibung("alm9010").daten["kanaele"]["spannung_max"][0], 30.0)

   def test_pruefen_zusatzbefehle(self):
      d = dict(T.beschreibung("alc3000").daten)
      d["zusatzbefehle_gegenprueft"] = {"zauberei": "quellen-5"}
      f = T.pruefen(d)
      self.assertTrue(any("zauberei" in x and "unbekannt" in x for x in f))
      self.assertTrue(any("quellen-5" in x for x in f))


if __name__ == "__main__":
   unittest.main()
