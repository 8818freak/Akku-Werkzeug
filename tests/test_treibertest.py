# -*- coding: utf-8 -*-
# Mac-App 3.9: Treibertestmodus – nur mit Emulatoren (ALC 7000, ALC 8xxx, ALM), nie eine echte Schnittstelle.
# driver test mode – emulators only, never a real port.
import os, sys, tomllib, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *
from pyalc7t import (treiberdatei as T, treiber as TR, treiber_alc8xxx as A8, treiber_alm as M, emulator as E,
                     sammlungen as S, treibertest as TT)


def mk(key, freigeben=True):
   b = T.beschreibung(key)
   emu = E.aus_beschreibung(b, 3000)
   if b.protokoll == "elv-alm":
      t = M.AlmTreiber("emulator", key, seriell=E.FakeSeriell(emu), beschreibung=b)
      S.freigeben(b, "", freigeben)
   elif b.protokoll == "alc7000":
      t = TR.Alc7000Treiber("emulator", key, beschreibung=b)
      setattr(t, "__ser__", E.FakeSeriell(emu))
   else:
      t = A8.Alc8xxxTreiber("emulator", key, seriell=E.FakeSeriell(emu), beschreibung=b)
   t.verbinden()
   return emu, t


def lesetest(t):
   sn = getattr(t, "seriennummer", "") or ""
   return [TT.schritt_ausfuehren(t, s, sn) for s in TT.lese_schritte(t)], sn


class Lesen(unittest.TestCase):
   def test_alle_familien(self):
      for key in ("alc7000", "alc8500-2", "alc5000", "alc3000", "alm7004", "alm7010", "alm9010"):
         emu, t = mk(key)
         erg, sn = lesetest(t)
         self.assertEqual([e["fehler"] for e in erg if e["fehler"]], [], key)
         self.assertGreater(sum(len(e["felder"]) for e in erg), 8, key)
         self.assertTrue(erg[0]["rx"], key)                       # Rohdaten mitgeschnitten / raw data captured

   def test_uhr_und_transponder_im_lesetest(self):
      emu, t = mk("alc5000")
      self.assertIn("uhr", [s["id"] for s in TT.lese_schritte(t)])
      emu, t = mk("alc3000")
      self.assertIn("aktiv", [s["id"] for s in TT.lese_schritte(t)])

   def test_hexascii(self):
      self.assertEqual(TT.hexascii(b"\x02u\x03"), "02 75 03  |.u.|")


class Schreiben(unittest.TestCase):
   def test_harmlos_und_zurueckgestellt(self):
      for key, art in (("alc8500-2", "kontrast:j"), ("alc7000", "cnenn"), ("alm7010", "alm-anzeige")):
         emu, t = mk(key)
         a, txt = TT.schreibtest_moeglich(t, getattr(t, "seriennummer", ""))
         self.assertEqual(a, art, key)
         r = TT.schreibtest(t, a, getattr(t, "seriennummer", ""))
         self.assertTrue(r["ok"], (key, r["schritte"]))
         self.assertEqual(len(r["schritte"]), 3)
         self.assertTrue(r["tx"])

   def test_ohne_freigabe_kein_schreibtest(self):
      emu, t = mk("alm7004", freigeben=False)
      a, txt = TT.schreibtest_moeglich(t, "")
      self.assertIsNone(a); self.assertIn("freigegeben", txt)
      erg, sn = lesetest(t)                                       # Lesen geht trotzdem / reading still works
      self.assertFalse([e for e in erg if e["fehler"]])
      self.assertFalse(any(x.startswith(("S", "F", "P", "I", "T", "A")) for x in emu.log))

   def test_kurztest(self):
      emu, t = mk("alc8500-2")
      i = TT.kurztest_starten(t, 2, AKKU_TYP_NIMH, 4, 2.0)
      self.assertAlmostEqual(i, 0.05)
      st, m = TT.kurztest_messen(t, 2)
      self.assertEqual(st, KSTAT_AKTIV)
      self.assertNotEqual(TT.kurztest_stoppen(t, 2), KSTAT_AKTIV)
      TT.kurztest_starten(t, 2, AKKU_TYP_NIMH, 4, 2.0)
      with self.assertRaises(Exception):                       # läuft schon / already running
         TT.kurztest_starten(t, 2, AKKU_TYP_NIMH, 4, 2.0)
      TT.kurztest_stoppen(t, 2)


class Bericht(unittest.TestCase):
   def test_ohne_seriennummer_und_lokal_bestaetigt(self):
      emu, t = mk("alc8500-2")
      erg, sn = lesetest(t)
      self.assertTrue(sn)
      urteile = {f[0]: ("ok", "") for e in erg for f in e["felder"]}
      urteile["K1.spannung"] = ("falsch", "Display zeigt 1,21 V")
      r = TT.schreibtest(t, "kontrast:j", sn)
      d = TT.bericht(t, erg, urteile, r, None, {"tonbits": ("Bit 3 Alarm", "")}, True, sn)
      text = TT.bericht_text(d)
      self.assertNotIn(sn, text)
      self.assertEqual(TT.bericht_pruefen(text), [])
      dd = tomllib.loads(text)
      self.assertEqual(dd["geraet"]["seriennummer_hash"], TT.sn_hash(sn))
      self.assertTrue(dd["mitschnitt"])
      self.assertEqual(dd["pruefpunkt"][0]["id"], "tonbits")
      h = S.treiber_hash(t.b)
      n = TT.bestaetigungen_speichern(dd)
      self.assertGreater(n, 50)
      self.assertEqual(S.treiber_hash(T.beschreibung("alc8500-2")), h)          # Treiber unverändert
      bb = TT.bestaetigungen("alc8500-2")
      self.assertEqual(bb["K1.spannung"]["urteil"], "falsch")
      self.assertEqual(bb["pruefpunkt.tonbits"]["antwort"], "Bit 3 Alarm")
      self.assertIn("falsch", TT.bestaetigt_text("alc8500-2"))

   def test_bericht_pruefen_fehler(self):
      self.assertTrue(TT.bericht_pruefen("format = 'x'"))
      self.assertTrue(any("seriennummer" in f for f in TT.bericht_pruefen(
         'format = "akku-werkzeug-treibertest"\n[treiber]\nschluessel = "a"\n[geraet]\nseriennummer = "X"\n')))


class Pruefpunkte(unittest.TestCase):
   def test_aus_treiber(self):
      self.assertEqual(len(TT.pruefpunkte(T.beschreibung("alc8500-2"))), 8)       # 0.4.0: Tonbits geklärt
      self.assertEqual(len(TT.pruefpunkte(T.beschreibung("voltcraft-alc8500"))), 8)     # geerbt
      self.assertTrue(TT.pruefpunkte(T.beschreibung("alm9010")))
      lesen = {s["id"] for s in TT.lese_schritte(mk("alc8500-2")[1])}
      for p in TT.pruefpunkte(T.beschreibung("alc8500-2")):
         if p.get("lesen"):
            self.assertIn(p["lesen"], lesen, p["id"])

   def test_pruefen(self):
      d = dict(T.beschreibung("alc3000").daten)
      d["pruefpunkte"] = [{"id": "a", "frage": "x"}, {"id": "a", "frage": "y"}, {"frage": "z"}]
      f = T.pruefen(d)
      self.assertTrue(any("doppelt" in x for x in f)); self.assertTrue(any("Pflicht" in x for x in f))


class Versionsschema(unittest.TestCase):
   def test_alt_gleich_neu(self):
      from pyalc7t.alccore import version_vergleich as V, MAC_VERSION
      self.assertTrue(MAC_VERSION.startswith("0."))
      self.assertEqual(V("3.9", "0.3.9"), 0)
      self.assertEqual(V("3.5.1", "0.3.5.1"), 0)
      self.assertEqual(V("0.4.0", "3.9"), 1)
      self.assertEqual(V("3.8", "0.3.9"), -1)
      self.assertEqual(V("0.3.10", "0.3.9"), 1)


if __name__ == "__main__":
   unittest.main()
