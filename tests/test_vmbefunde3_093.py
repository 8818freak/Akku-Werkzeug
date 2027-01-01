# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (vierter Windows-Test, englische Oberfläche und Restzeit):
#   1. Durchsicht ALLER Fenster unter Englisch (Hilfsprogramm hilfe_en_scan093.py): kein deutsches Wort (Wortschatz
#      aus dem Textkatalog: Wörter, die nur in deutschen Texten vorkommen), keine Umlaute, kein Dezimalkomma in
#      Zahlenfeldern; kleine Ausnahmeliste für Eigennamen und Ordnernamen.
#   2. Gemeldete Reste: „V/Zelle“, Etikettendialog („ab“, „hoch“, „Eigene Nummer“, „Name/Bezeichnung“), Typenliste
#      „– Akkupack“, „Feste Werte (unten eingetragen)“, Transponder, Uhr „Stellen:“, „Mac-Uhr“ nur auf macOS.
#   3. Zahlenformat der Eingabefelder nach der Oberflächensprache.
#   4. Restzeit: in den ersten 30 s eines Schritts keine Zahl („wird ermittelt“).
# 0.9.3 (fourth Windows test, English UI and remaining time): scan of all windows, reported leftovers, number format
#   of input fields per UI language, no remaining-time number during the first 30 s of a step.
import datetime, json, os, re, subprocess, sys, html, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "..", "src")
sys.path.insert(0, SRC)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Eigennamen, Ordnernamen und Zitate aus Fremdprogrammen, die deutsch bleiben dürfen
# proper names, folder names and quotes from third-party programs that may stay German
ERLAUBT = ["Akku-Werkzeug Sicherungen", "Mathias Akku-Werkzeug", "Akku-Werkzeug", "ELVjournal", "ChargeProfessional", "Voltcraft", "Conrad",
           "SkyRC", "Robbe", "AGFEO", "Telekom", "Home Assistant", "Avery Zweckform", "Akku-Datenbank → Speichern",
           "„Kalender“", "Akkus folder", "(beschnitten).amw", "for Mac or Windows",
           # Mac-App 0.9.4: Programmname auf dem Display des ALC 9000 (Eigenname am Gerät, nicht übersetzbar)
           # 0.9.4: program name on the ALC 9000 display (proper name on the device, not translatable)
           "Kapazitäts-Test",
           # Mac-App 0.9.4: Produktname des ELV-Geräts (Gerätebeschreibung ohne Protokoll, Eigenname)
           # 0.9.4: product name of the ELV device (description without protocol, proper name)
           "Akku-Kapazitäts-Meßgerät"]
WEISS = {"Lady", "Mono", "Baby", "Micro", "Mignon"}
_WORT = re.compile(r"[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß]+")


def _scan(windows=False):
   """Hilfsprogramm in eigenem Prozeß; windows=True stellt plattform auf Windows. / helper in its own process."""
   home = tempfile.mkdtemp(prefix="enscan", dir=os.environ["HOME"])
   env = dict(os.environ, HOME=home, QT_QPA_PLATFORM="offscreen", AKKU_SCAN_WINDOWS="1" if windows else "0")
   p = subprocess.run([sys.executable, os.path.join(HIER, "hilfe_en_scan093.py"), os.path.abspath(SRC), HIER],
                      env=env, capture_output=True, text=True, timeout=600, cwd=home)
   pfad = os.path.join(home, "en_scan.json")
   if not os.path.exists(pfad):
      raise AssertionError(p.stdout[-2000:] + p.stderr[-4000:])
   with open(pfad, encoding="utf-8") as f:
      return json.load(f)


def befunde(d):
   """Fundstellen {Fenster: [(Quelle, Wörter, Text)]}. / findings per window."""
   nur = set(d["nur_de"]) - WEISS
   erg = {}
   for dlg, liste in d["ergebnis"].items():
      if dlg == "typenliste":
         continue
      for q, t in liste:
         roh = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace(d["home"], " ")   # Testordner / test folder
         for e in ERLAUBT:
            roh = roh.replace(e, "")
         woerter = [w for w in _WORT.findall(roh) if w in nur]
         if q == "FEHLER" or "KOMMA" in q or woerter or re.search("[äöüßÄÖÜ]", roh) \
               or (not d["ist_mac"] and "Mac" in roh):
            erg.setdefault(dlg, []).append((q, woerter[:4], t[:160]))
   return erg


class Englisch(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      cls.d = _scan()

   def test_viele_fenster_durchgesehen(self):
      self.assertGreater(len(self.d["ergebnis"]), 35)
      for n in ("geraet.ParameterDialog.alc8500-2", "geraet.UhrDialog.alc5000", "geraet.TransponderDialog.alc3000",
                "etiketten_bauform_dialog.BauformDialog", "akkudb.VorlagenDialog", "etiketten.EtikettenDialog"):
         self.assertIn(n, self.d["ergebnis"])
         self.assertGreater(len(self.d["ergebnis"][n]), 3, n)
      self.assertIn("Akkupack", self.d["nur_de"])          # Wortschatz greift / vocabulary works

   def test_keine_deutschen_reste(self):
      b = befunde(self.d)
      self.assertEqual(b, {}, json.dumps(b, ensure_ascii=False, indent=1)[:6000])

   def test_gemeldete_reste(self):
      alle = {dlg: " | ".join(t for _q, t in l) for dlg, l in self.d["ergebnis"].items()}
      p = alle["geraet.ParameterDialog.alc8500-2"]
      self.assertIn("V/cell", p); self.assertNotIn("V/Zelle", p)
      self.assertIn("Default: ", p); self.assertIn("Range: ", p)
      e = alle["etiketten_bauform_dialog.BauformDialog"]
      for en in ("from", "high", "Own number", "Name/designation"):
         self.assertIn(en, [t for _q, t in self.d["ergebnis"]["etiketten_bauform_dialog.BauformDialog"]], en)
      self.assertNotIn("Eigene Nummer", e)
      v = alle["akkudb.VorlagenDialog"]
      self.assertIn("Fixed values (entered below)", v)
      tl = " | ".join(t for _q, t in self.d["ergebnis"]["typenliste"])
      self.assertIn("Battery pack", tl); self.assertNotIn("Akkupack", tl)
      tr = alle["geraet.TransponderDialog.alc3000"]
      self.assertIn("Learning, deleting and setting: Driver", tr)
      self.assertIn("(not assigned to a battery)", tr)
      u = alle["geraet.UhrDialog.alc5000"]
      self.assertIn("Setting: Driver", u)
      if self.d["ist_mac"]:
         self.assertIn("Set from Mac clock …", u)
      else:
         self.assertIn("Set from computer clock …", u)
         self.assertNotIn("Mac", u)
      self.assertRegex(u, r"clock: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d")      # englische Datumsform / English date

   def test_kein_dezimalkomma(self):
      komma = [(dlg, t) for dlg, l in self.d["ergebnis"].items() for q, t in l if "KOMMA" in q]
      self.assertEqual(komma, [])


class EnglischWindows(unittest.TestCase):
   """Dieselbe Durchsicht mit plattform = Windows: kein „Mac“ (außer „for Mac or Windows“), „computer clock“.
   the same scan with plattform = Windows: no "Mac" (except "for Mac or Windows"), "computer clock"."""

   def test_ohne_mac(self):
      d = _scan(windows=True)
      self.assertFalse(d["ist_mac"])
      b = befunde(d)
      self.assertEqual(b, {}, json.dumps(b, ensure_ascii=False, indent=1)[:6000])
      u = " | ".join(t for _q, t in d["ergebnis"]["geraet.UhrDialog.alc5000"])
      self.assertIn("Set from computer clock …", u)
      self.assertIn("Computer clock: ", u)
      a = " | ".join(t for _q, t in d["ergebnis"]["akkudb.AkkusDialog"])
      self.assertIn("Measurement file in Explorer", a)


class Uhr(unittest.TestCase):
   def test_rechneruhr_je_system(self):
      from pyalc7t import zusatzfunktionen as Z, texte as T
      alt = T.sprache()
      self.addCleanup(T.sprache_setzen, alt)
      T.sprache_setzen("en")
      self.assertEqual(Z.uhr_vorlage("knopf", mac=True), "Set from Mac clock …")
      self.assertEqual(Z.uhr_vorlage("knopf", mac=False), "Set from computer clock …")
      self.assertEqual(Z.uhr_vorlage("abweichung", mac=False) % ("x", "+", 2), "Computer clock: x · deviation +2 s")
      self.assertIn("(computer clock)", Z.uhr_vorlage("frage", mac=False))
      T.sprache_setzen("de")
      self.assertEqual(Z.uhr_vorlage("knopf", mac=False), "Mit Rechneruhr stellen …")
      self.assertEqual(Z.uhr_vorlage("zeile", mac=True) % "x", "Mac-Uhr: x")
      self.assertEqual(Z.uhr_text(datetime.datetime(2026, 12, 26, 9, 30, 15)), "26.12.2026 09:30:15")
      T.sprache_setzen("en")
      self.assertEqual(Z.uhr_text(datetime.datetime(2026, 12, 26, 9, 30, 15)), "2026-12-26 09:30:15")


class Zahlenformat(unittest.TestCase):
   def test_eingabefelder_je_sprache(self):
      from PySide6 import QtCore, QtWidgets
      from pyalc7t import qt_sprache
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      alt = QtCore.QLocale()
      self.addCleanup(QtCore.QLocale.setDefault, alt)
      qt_sprache.zahlformat_setzen("en")
      s = QtWidgets.QDoubleSpinBox(); s.setDecimals(2); s.setRange(0, 5000); s.setValue(1234.5)
      self.assertEqual(s.lineEdit().text(), "1234.50")
      self.assertEqual(s.valueFromText("2.25"), 2.25)
      qt_sprache.zahlformat_setzen("de")
      s2 = QtWidgets.QDoubleSpinBox(); s2.setDecimals(2); s2.setValue(1.5)
      self.assertEqual(s2.lineEdit().text(), "1,50")

   def test_beim_start(self):
      with open(os.path.join(SRC, "pyalc7t", "pyalc7tmain.py"), encoding="utf-8") as f:
         q = f.read()
      self.assertIn("_qs.zahlformat_setzen(_texte.sprache())", q)
      self.assertLess(q.index("_qs.zahlformat_setzen("), q.index('qt_sprache.einrichten(app, "en")'))


def _lage(**mehr):
   """Stabiler Ladeschritt (4×AA NiMH 2000 mAh, 1 A). / stable charging step."""
   from pyalc7t import restzeit as R
   d = dict(prog=R.P_LADEN, chemie="nimh", zellen=4, ilad=1.0, ientl=0.4, cnenn=2.0, richtung="L", imess=1.0,
            umess=5.1, clad=0.003, centl=0.0, phasen=[], u_ladebeginn=5.1,
            verlauf=[(2, 5.1, 1.0), (4, 5.1, 1.0), (6, 5.1, 1.0)], kalib={})
   d.update(mehr)
   return d


class Restzeit(unittest.TestCase):
   def test_erste_30_sekunden_ohne_zahl(self):
      """Windows-Test: 6–10 s nach dem Start kurz „noch etwa 1:18 h“. / briefly a number 6–10 s after start."""
      from pyalc7t import restzeit as R
      self.assertEqual(R.ANLAUF_S, 30)
      for s in (0, 6, 10, 29):
         e = R.schaetzen(_lage(schritt_s=s, lauf_s=s))
         self.assertTrue(e["ermitteln"], s)
         self.assertEqual(e["zeile2"], "")
      e = R.schaetzen(_lage(schritt_s=31, lauf_s=31))
      self.assertFalse(e["ermitteln"])
      self.assertTrue(e["s_gesamt"])

   def test_neuer_schritt_im_langen_lauf(self):
      from pyalc7t import restzeit as R
      self.assertTrue(R.schaetzen(_lage(schritt_s=5, lauf_s=7200))["ermitteln"])
      self.assertFalse(R.schaetzen(_lage(schritt_s=300, lauf_s=7200))["ermitteln"])

   def test_ohne_richtung_am_anfang(self):
      from pyalc7t import restzeit as R
      self.assertTrue(R.schaetzen(_lage(richtung=None, imess=0.0, schritt_s=8, lauf_s=8))["ermitteln"])
      self.assertFalse(R.schaetzen(_lage(richtung=None, imess=0.0, schritt_s=900, lauf_s=900))["ermitteln"])

   def test_ohne_zeitangabe_wie_bisher(self):
      from pyalc7t import restzeit as R
      self.assertFalse(R.schaetzen(_lage())["ermitteln"])

   def test_lage_aus_kanal_setzt_alter(self):
      from pyalc7t import restzeit as R
      from pyalc7t.alccore import (STAT_ENABLED, KSTAT_AKTIV, AKSTAT_AKKU_ANG, AKKU_TYP_NIMH, STRR_LADEN)
      jetzt = datetime.datetime.now()
      k = type("K", (), {})()
      for n, v in dict(status=STAT_ENABLED, KanStatus=KSTAT_AKTIV, AkStatus=AKSTAT_AKKU_ANG, akku_nr="", akku_anzeige="",
                       AKTyp=AKKU_TYP_NIMH, Progr=R.P_LADEN, AnzZellen=4, ILad=1.0, IEntl=0.4, CNenn=2.0, Aufz=True,
                       IMess=1.0, IRichtg=STRR_LADEN, ph_liste=[], UMess=5.1, CLad=0.002, CEntl=0.0, ph_u0=5.1,
                       TStart=jetzt - datetime.timedelta(seconds=600), ph_start=jetzt - datetime.timedelta(seconds=8),
                       messwerte=[], kanalnummer=1).items():
         setattr(k, n, v)
      lage = R.lage_aus_kanal(k)
      self.assertAlmostEqual(lage["lauf_s"], 600, delta=5)
      self.assertAlmostEqual(lage["schritt_s"], 8, delta=5)
      self.assertTrue(R.schaetzen(lage)["ermitteln"])


if __name__ == "__main__":
   unittest.main()
