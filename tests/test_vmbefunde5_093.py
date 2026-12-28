# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (fünfter Windows-Test):
#   1. Absturzprotokoll: abgefangene, nicht tödliche Windows-Ausnahmen (0x8001010d durch UI-Automation-Programme wie
#      Bildschirmleser) täuschten Abstürze vor. Jetzt Sitzungsdatei je Prozeß, beim sauberen Ende gelöscht; beim
#      nächsten Start nur Reste toter Prozesse, gefiltert, ins Absturzprotokoll.
#   2. Englische Oberfläche mit GEFÜLLTEN Daten: Akkus-Fenster (Gesundheit/Pflege, Spalte Kapazität, Logbuch),
#      Auswertung (Laufliste, Laufdaten mit Dezimalpunkt), Etikettvorschau (Beispieldaten), Kanaldialog (Punkt),
#      LSD-Kalenderzeile mit sichtbarem „&“.
#   3. Restzeit auf der Einfach-Seite: in den ersten 30 s auch dann „wird ermittelt“, wenn die Aufzeichnung noch nicht
#      begonnen hat (Kanal schon „aktiv, Akku angeschlossen“) – Prüfung über die Schnittstelle einfach/stand.
# 0.9.3 (fifth Windows test): crash log without false entries, English UI with populated data, remaining time on the
#   simple page during the first 30 s even before recording starts (checked via the einfach/stand API).
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import datetime, json, os, subprocess, sys, tempfile, types, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HIER, "..", "src")
sys.path.insert(0, SRC)
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *            # noqa: E402,F401


# =========================================================================== 1. Absturzprotokoll / crash log
WIN_HARMLOS = ("Windows fatal exception: code 0x8001010d\n\nThread 0x00001a2c (most recent call first):\n"
               "  File \"alckanal.py\", line 1, in messung\n\nCurrent thread 0x00002b3c (most recent call first):\n"
               "  File \"pyalc7tmain.py\", line 939 in main\n")
WIN_ECHT = ("Windows fatal exception: code 0xc0000374\n\nCurrent thread 0x00002b3c (most recent call first):\n"
            "  File \"pyalc7tmain.py\", line 939 in main\n")


def _python(code, ordner):
   """Kurzes Python im eigenen Prozeß (ohne Qt). / short Python in its own process (no Qt)."""
   return subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\n" % os.path.abspath(SRC) + code],
                         capture_output=True, text=True, timeout=60, cwd=ordner,
                         env=dict(os.environ, AKKUWERKZEUG_OHNE_QT="1"))


class A_Absturzprotokoll(unittest.TestCase):
   def setUp(self):
      self.ordner = tempfile.mkdtemp(prefix="abs5", dir=os.environ["HOME"])
      from pyalc7t import speicherbereinigung as SB
      self.SB = SB
      self.ziel = os.path.join(self.ordner, SB.ABSTURZ_DATEI)

   def _lauf(self, pid, text):
      p = os.path.join(self.ordner, "%s.%d%s" % (self.SB.ABSTURZ_DATEI[:-4], pid, self.SB.LAUF_ENDUNG))
      with open(p, "w", encoding="utf-8") as f:
         f.write(text)
      return p

   def _toter_pid(self):
      """Prozeßnummer eines sicher beendeten Prozesses. / pid of a process that has certainly ended."""
      p = subprocess.Popen([sys.executable, "-c", "pass"])
      p.wait()
      return p.pid

   def test_filter(self):
      """0x8001010d fällt weg, ein echter Fehler bleibt. / 0x8001010d is dropped, a real error stays."""
      self.assertEqual(self.SB.absturz_filtern(WIN_HARMLOS).strip(), "")
      rest = self.SB.absturz_filtern(WIN_HARMLOS + WIN_HARMLOS + WIN_ECHT)
      self.assertIn("0xc0000374", rest)
      self.assertNotIn("0x8001010d", rest)
      self.assertIn("Fatal Python error", self.SB.absturz_filtern("Fatal Python error: Segmentation fault\n\nx\n"))

   def test_sauberes_ende_loescht_sitzungsdatei(self):
      """Start legt die Sitzungsdatei an, sauberes Ende löscht sie; kein Absturzprotokoll. / clean exit deletes it."""
      p = _python("import os\nfrom pyalc7t import speicherbereinigung as SB\n"
                  "print(SB.absturzprotokoll_einrichten(%r))\n"
                  "print(sorted(os.listdir(%r)))\n"
                  "SB.absturzprotokoll_beenden()\n"
                  "print(sorted(os.listdir(%r)))\n" % (self.ordner, self.ordner, self.ordner), self.ordner)
      self.assertEqual(p.returncode, 0, p.stderr)
      zeilen = p.stdout.strip().splitlines()
      self.assertEqual(zeilen[0], self.ziel)
      self.assertIn(self.SB.LAUF_ENDUNG, zeilen[1])
      self.assertEqual(zeilen[2], "[]")

   def test_atexit_loescht_ebenfalls(self):
      p = _python("from pyalc7t import speicherbereinigung as SB\nSB.absturzprotokoll_einrichten(%r)\n" % self.ordner,
                  self.ordner)
      self.assertEqual(p.returncode, 0, p.stderr)
      self.assertEqual(os.listdir(self.ordner), [])

   def test_nur_harmlose_eintraege_kein_protokoll(self):
      """Toter Lauf mit nur 0x8001010d → nichts im Absturzprotokoll, Sitzungsdatei weg. / nothing logged."""
      alt = self._lauf(self._toter_pid(), WIN_HARMLOS * 3)
      self.SB._alte_laeufe_auswerten(self.ordner)
      self.assertFalse(os.path.exists(alt))
      self.assertFalse(os.path.exists(self.ziel))

   def test_echter_absturz_wird_uebernommen(self):
      alt = self._lauf(self._toter_pid(), WIN_HARMLOS + WIN_ECHT)
      self.SB._alte_laeufe_auswerten(self.ordner)
      self.assertFalse(os.path.exists(alt))
      with open(self.ziel, encoding="utf-8") as f:
         inhalt = f.read()
      self.assertIn("0xc0000374", inhalt)
      self.assertNotIn("0x8001010d", inhalt)
      self.assertIn("ohne sauberes Ende", inhalt)

   def test_laufender_prozess_bleibt_unberuehrt(self):
      """Sitzungsdatei eines noch laufenden Prozesses (zweites Fenster) wird nicht angefaßt. / left alone."""
      p = self._lauf(os.getppid(), WIN_ECHT)
      self.SB._alte_laeufe_auswerten(self.ordner)
      self.assertTrue(os.path.exists(p))
      self.assertFalse(os.path.exists(self.ziel))

   def test_beenden_im_programm(self):
      """pyalc7tmain vermerkt das saubere Ende vor dem harten Ausstieg. / clean exit recorded before hard exit."""
      with open(os.path.join(SRC, "pyalc7t", "pyalc7tmain.py"), encoding="utf-8") as f:
         q = f.read()
      self.assertIn("speicherbereinigung.absturzprotokoll_beenden()", q)
      self.assertLess(q.index("speicherbereinigung.absturzprotokoll_beenden()"), q.index("plattform.hart_beenden(rc)"))


# =========================================================================== 2. Englisch mit Daten / English with data
class B_EnglischGefuellt(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      import test_vmbefunde3_093 as V3
      cls.V3 = V3
      cls.d = V3._scan()
      cls.alle = {dlg: " | ".join(t for _q, t in l) for dlg, l in cls.d["ergebnis"].items()}

   def test_keine_deutschen_reste(self):
      b = {k: v for k, v in self.V3.befunde(self.d).items() if k.startswith("gefuellt")}
      self.assertEqual(b, {}, json.dumps(b, ensure_ascii=False, indent=1)[:6000])

   def test_akkus_fenster(self):
      a = self.alle["gefuellt.AkkusDialog"]
      self.assertIn("0.027 Ah charged", a)                                  # Spalte Kapazität / capacity column
      self.assertIn("Charge finished: Battery full · charged 0.027 Ah · total duration 0:01 h", a)
      self.assertIn("measured capacity 1.900 Ah (95 % of nominal capacity)", a)
      self.assertIn("Charge phase: 2.300 Ah charged in", a)
      self.assertIn("(charge during the gap estimated)", a)
      self.assertIn("Battery created", a)
      self.assertIn("Care: ", a); self.assertIn("Reason: ", a)
      for de in ("Pflege:", "Grund:", "Memory-Effekt", "eingeladen", "Gesamtdauer", "Lücke"):
         self.assertNotIn(de, a)

   def test_auswertung(self):
      w = self.alle["gefuellt.AuswertungDialog"]
      self.assertEqual(self.d["ergebnis"]["gefuellt.AuswertungDialog.laufzahl"][0][1], "2")
      self.assertRegex(w, r"\d{4}-\d\d-\d\d \d\d:\d\d · Charge")
      self.assertIn("mean", w); self.assertIn("Charged / discharged", w)
      self.assertNotRegex(w.replace(".amw", ""), r"\d,\d")                  # kein Dezimalkomma / no decimal comma
      for de in ("Spannung", "höchstens", "Mittel", "Geladen"):
         self.assertNotIn(de, w)

   def test_etikettvorschau(self):
      v = self.alle["gefuellt.Etikettvorschau"]
      self.assertIn("Sample battery", v)
      self.assertIn("meas. 1920 mAh", v)
      self.assertIn("bought", v)
      self.assertIn("1.92 Ah", v)
      for de in ("Beispiel-Akku", "gem. ", "Kauf ", "1,92"):
         self.assertNotIn(de, v)

   def test_kanaldialog_punkt(self):
      k = self.d["ergebnis"]["gefuellt.KanalConfigWindow"]
      werte = [t for q, t in k if q.endswith(" wert")]
      self.assertIn("2.000", werte); self.assertIn("1.000", werte); self.assertIn("0.400", werte)
      self.assertFalse([t for t in werte if "," in t], werte)
      tip = " | ".join(t for q, t in k if q.endswith(" tip"))
      self.assertIn("Remaining time – estimate", tip)
      self.assertNotIn("Restzeit", tip)


class C_EinzelneStellen(unittest.TestCase):
   def setUp(self):
      from pyalc7t import texte as T
      self.T = T
      alt = T.sprache()
      self.addCleanup(T.sprache_setzen, alt)

   def test_zeile_stueckweise(self):
      T = self.T
      self.assertEqual(T.ueber("Laden beendet: Akku voll · eingeladen 0,027 Ah · Gesamtdauer 0:01 h", "en"),
                       "Charge finished: Battery full · charged 0.027 Ah · total duration 0:01 h")
      # unbekannte Stücke bleiben / unknown pieces stay
      self.assertEqual(T.ueber("eneloop BK-3 · eingeladen 1,000 Ah", "en"), "eneloop BK-3 · charged 1.000 Ah")
      self.assertIsNone(T.ueber("Xyzzy · Plugh", "en"))
      self.assertEqual(T.ueber("Entladen → Laden", "en"), "Discharge → Charge")

   def test_deutsch_unveraendert(self):
      T = self.T
      T.sprache_setzen("de")
      z = "Laden beendet: Akku voll · eingeladen 0,027 Ah · Gesamtdauer 0:01 h"
      self.assertEqual(T.uebersetzen(z), z)
      from pyalc7t import alcwidgets as AW
      self.assertEqual(AW.zahl_feld(2.0), "2,000")
      self.assertEqual(AW.zahl_feld(4.8, 1), "4,8")
      T.sprache_setzen("en")
      self.assertEqual(AW.zahl_feld(2.0), "2.000")

   def test_lsd_kalender_kaufmanns_und(self):
      """„&“ als Qt-Kürzel verschluckt → „&&“. / "&" swallowed as a Qt mnemonic → "&&"."""
      with open(os.path.join(SRC, "pyalc7t", "lsd.py"), encoding="utf-8") as f:
         self.assertIn("Thunderbird && Co.", f.read())
      self.assertEqual(self.T.ueber(".ics-Datei für Outlook, Thunderbird && Co.", "en"),
                       ".ics file for Outlook, Thunderbird && co.")
      from PySide6 import QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      c = QtWidgets.QCheckBox("Outlook, Thunderbird && co.")
      self.assertIn("&", c.text().replace("&&", "&"))

   def test_etikett_daten_je_sprache(self):
      from pyalc7t import etiketten_bauform as EB
      d = dict(name="X", cnenn=12.5, gemessen=1.92, gemessen_am="12/26", kaufdatum="03/2024")
      self.T.sprache_setzen("de")
      self.assertEqual(dict(EB.werte("1", ["kapazitaet", "gemessen", "kaufdatum"], d)),
                       {"kapazitaet": "12,5 Ah", "gemessen": "gem. 1920 mAh 12/26", "kaufdatum": "Kauf 03/2024"})
      self.T.sprache_setzen("en")
      self.assertEqual(dict(EB.werte("1", ["kapazitaet", "gemessen", "kaufdatum"], d)),
                       {"kapazitaet": "12.5 Ah", "gemessen": "meas. 1920 mAh 12/26", "kaufdatum": "bought 03/2024"})

   def test_restzeit_hinweis_deutsch_unveraendert(self):
      from pyalc7t import restzeit as R
      import test_vmbefunde3_093 as V3
      self.T.sprache_setzen("de")
      tip = R.schaetzen(V3._lage(schritt_s=300, lauf_s=300))["tooltip"]
      self.assertIn("<b>Restzeit – Schätzung</b>", tip)
      self.T.sprache_setzen("en")
      tip = R.schaetzen(V3._lage(schritt_s=300, lauf_s=300))["tooltip"]
      self.assertIn("<b>Remaining time – estimate</b>", tip)
      self.assertIn("Capacity: nominal capacity 2.00 Ah (never measured)", tip)


# =========================================================================== 3. Restzeit Einfach-Seite / simple page
def _kanal(**mehr):
   """Kanal wie im Programmfenster, aktiv mit Akku, Aufzeichnung noch nicht begonnen. / channel, not yet recording."""
   from pyalc7t import restzeit as R
   k = types.SimpleNamespace(status=STAT_ENABLED, KanStatus=KSTAT_AKTIV, AkStatus=AKSTAT_AKKU_ANG, akku_nr="",
                             akku_anzeige="", AKTyp=AKKU_TYP_NIMH, Progr=R.P_LADEN, AnzZellen=4, ILad=1.0, IEntl=0.4,
                             CNenn=2.0, Aufz=False, IMess=0.0, IRichtg=STRR_LADEN, ph_liste=[], UMess=5.1, CLad=0.0,
                             CEntl=0.0, CMess=0.0, ph_u0=None, TStart=None, ph_start=None, messwerte=[], kanalnummer=1)
   for n, v in mehr.items():
      setattr(k, n, v)
   return k


def _alc(k):
   b = types.SimpleNamespace(name="ALC 7000", schluessel="alc7000")
   g = types.SimpleNamespace(commobject=types.SimpleNamespace(b=b, seriennummer=""), status=STAT_ENABLED,
                             commthread=object(), nr=1, name="ALC 7000", kennung="", temperatur={}, kanaele={1: k},
                             modell="alc7000", port="")
   return types.SimpleNamespace(geraete=[g])


class D_RestzeitEinfachSeite(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      import test_einfach093 as TE
      from pyalc7t import zustand as Z
      cls.TE, cls.Z = TE, Z
      cls.z = Z.Zustand()
      cls.k = _kanal()
      cls.z.setzen(*Z.aus_app(_alc(cls.k)))
      cls.srv = TE.server(TE.neues_konto(), cls.z)
      cls.anna = TE.anmelden(cls.srv, "anna")

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()

   def _stand(self):
      self.z.setzen(*self.Z.aus_app(_alc(self.k)))
      c, st = self.TE.hole(self.srv, "/api/v1/einfach/stand", schl=self.anna)
      self.assertEqual(c, 200, st)
      return st["kacheln"][0]

   def test_1_vor_der_aufzeichnung_keine_zahl(self):
      """Windows-Test: 7–10 s nach dem Start „noch etwa 1:18 h“ (Aufzeichnung lief noch nicht). / no number yet."""
      from pyalc7t import texte as T
      self.k._rz_ohne_aufz_seit = None
      t = self._stand()
      self.assertEqual(t["ampel"], "laeuft")
      self.assertIsNone(t["restzeit_s"])
      self.assertEqual(t["text"], T.t("einfach.ampel_laeuft_ermitteln", "de"))
      # 25 s später immer noch keine Zahl / still no number 25 s later
      self.k._rz_ohne_aufz_seit = datetime.datetime.now() - datetime.timedelta(seconds=25)
      self.assertIsNone(self._stand()["restzeit_s"])

   def test_2_nach_30_sekunden_zahl(self):
      self.k._rz_ohne_aufz_seit = datetime.datetime.now() - datetime.timedelta(seconds=31)
      t = self._stand()
      self.assertTrue(t["restzeit_s"])
      self.assertTrue(t["text"].startswith("Läuft – noch etwa"), t["text"])

   def test_3_aufzeichnung_beginnt_neuer_schritt(self):
      """Aufzeichnung beginnt → Schritt jünger als 30 s → wieder „wird ermittelt“. / step younger than 30 s."""
      jetzt = datetime.datetime.now()
      k = self.k
      k.Aufz, k.TStart, k.ph_start, k.IMess, k.CLad = True, jetzt - datetime.timedelta(seconds=40), \
         jetzt - datetime.timedelta(seconds=9), 1.0, 0.003
      k.messwerte = [["%06d" % s, "5.100", "1.000"] for s in (32, 34, 36, 38)]
      try:
         t = self._stand()
         self.assertIsNone(t["restzeit_s"])
         self.assertIsNone(getattr(k, "_rz_ohne_aufz_seit", None))
      finally:
         k.Aufz, k.TStart, k.ph_start, k.IMess, k.CLad, k.messwerte = False, None, None, 0.0, 0.0, []

   def test_4_neuer_start_beginnt_von_vorn(self):
      """Kanal inaktiv → Sperre zurückgesetzt; neuer Start → wieder 30 s. / inactive resets the hold."""
      self.k._rz_ohne_aufz_seit = datetime.datetime.now() - datetime.timedelta(seconds=600)
      self.k.KanStatus = KSTAT_INAKTIV
      try:
         self._stand()
         self.assertIsNone(getattr(self.k, "_rz_ohne_aufz_seit", None))
      finally:
         self.k.KanStatus = KSTAT_AKTIV
      self.assertIsNone(self._stand()["restzeit_s"])
      # länger nicht angesehen (z. B. Fenster zu) → Zählung beginnt neu / not looked at for long → count restarts
      jetzt = datetime.datetime.now()
      self.k._rz_ohne_aufz_seit = jetzt - datetime.timedelta(seconds=600)
      self.k._rz_ohne_aufz_zuletzt = jetzt - datetime.timedelta(seconds=60)
      self.assertIsNone(self._stand()["restzeit_s"])


if __name__ == "__main__":
   unittest.main()
