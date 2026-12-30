# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (zehnter Windows-Test): Quelltext-Scan aller Fehlertexte, die aus Treibern und Ausnahmen beim Nutzer
# ankommen können (raise …Error("…"), Startprüfungs-Meldungen, Abweichungslisten), und aller Ladelotse-Meldungen
# (melden/ereignis/ende); jeder Text muß auf Englisch übersetzbar sein. Dazu mehrzeilige Meldungen und die Funde
# aus dem Test. Logdateien bleiben deutsch – übersetzt wird erst bei der Anzeige.
# 0.9.3 (tenth Windows test): source scan of every error text that can reach the user from drivers and exceptions,
# and of every charging pilot note; each must translate into English. Plus multi-line messages and the findings.
import ast, itertools, os, re, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t import texte as T

SRC = os.path.join(os.path.dirname(__file__), "..", "src", "pyalc7t")
PL = re.compile(r"%(?:\([a-z_]+\))?[-+0#]*\d*(?:\.\d+)?[sdifrgxX]|%%")
# Ausnahmen, die nie beim Nutzer ankommen oder schon zweisprachig sind / never shown to the user or bilingual already
AUSGENOMMEN = {"No Qt bindings found", "hidapi fehlt (pip install hidapi) / hidapi missing"}
FEHLER_DATEIEN = ("alcrs232.py", "alckanal.py", "alcconfig.py", "userconfig.py", "sammlungen.py")


_KATALOG = {"t", "_t", "tt", "KText"}
_DATEI = [None]          # gerade gelesene Datei (für _de("k") = c_<modul>.k) / file being read


def _katalog(n):
   """Mac-App 0.9.3.1: deutscher Katalogwert eines Aufrufs t("k", "de") / KText("k") / _de("k") oder None.
   0.9.3.1: German catalogue value of a call t("k", "de") / KText("k") / _de("k") or None."""
   if not (isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant)):
      return None
   f = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
   k = n.args[0].value
   if f == "_j" and isinstance(k, int):           # treiber_skyrc: _j(n) = vm093j.fe_<n>
      k = "vm093j.fe_%03d" % k
   elif not isinstance(k, str):
      return None
   elif f == "_de" and _DATEI[0]:
      k = "c_%s.%s" % (_DATEI[0][:-3], k)
   elif f not in _KATALOG:
      return None
   return T.t(k, "de") if T.hat(k) else None


def _literal(n):
   """Deutscher Vorlagentext eines Ausdrucks („…“ % x, „…“ + x, Katalogabruf) oder None. / template text."""
   if isinstance(n, ast.Constant) and isinstance(n.value, str):
      return n.value
   if isinstance(n, ast.Call):
      return _katalog(n)
   if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
      return _literal(n.left)
   if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
      links, rechts = _literal(n.left), _literal(n.right)
      if links is None and rechts is None:
         return None
      return (links if links is not None else "%s") + (rechts if rechts is not None else "%s")
   return None


def fehlertexte():
   """{Text: Fundstelle} aller Fehlertexte der Treiber und Ausnahmen. / all error texts of drivers and exceptions."""
   funde = {}
   dateien = [f for f in os.listdir(SRC) if f.endswith(".py") and (f.startswith("treiber") or f in FEHLER_DATEIEN)]
   for f in sorted(dateien):
      baum = ast.parse(open(os.path.join(SRC, f), encoding="utf-8").read())
      _DATEI[0] = f
      for n in ast.walk(baum):
         werte = []
         if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
            werte = n.exc.args[:1]
         elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and "meld" in n.target.id.lower():
            werte = [n.value]
         elif (isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "append"
               and isinstance(n.func.value, ast.Name) and n.func.value.id in ("meldungen", "fehler", "aus", "m")):
            werte = n.args[:1]
         for w in werte:
            s = _literal(w)
            if s and re.search(r"[A-Za-zÄÖÜäöüß]{3}", s) and s.strip() not in AUSGENOMMEN:
               funde.setdefault(s.strip(), "%s:%d" % (f, n.lineno))
   return funde


def _proben(s, werte=("7", "Kanal 1")):
   """Vorlage mit Beispielwerten füllen (alle Kombinationen für %s). / fill a template with sample values."""
   stellen = [m for m in PL.finditer(s) if m.group(0) != "%%"]
   s_stellen = [m for m in stellen if m.group(0)[-1] in "sr"]
   for wahl in itertools.product(werte, repeat=min(len(s_stellen), 4)):
      it = iter(wahl)
      def ers(m):
         g = m.group(0)
         if g == "%%":
            return "%"
         if g[-1] in "sr":
            return next(it, "7")
         return "1,5" if g[-1] in "fg" else "7"
      yield PL.sub(ers, s)


def uebersetzbar(s, praefix=""):
   """True, wenn eine gefüllte Fassung auf Englisch übersetzt wird. / True if a filled form translates."""
   for p in _proben(s):
      if T.ueber((praefix + p).strip(), "en") is not None:
         return True
   return False


class A_Fehlertexte(unittest.TestCase):
   def test_alle_uebersetzt(self):
      funde = fehlertexte()
      self.assertGreater(len(funde), 100)                  # Scan greift / the scan works
      offen = {s: wo for s, wo in funde.items() if not uebersetzbar(s)}
      self.assertEqual(offen, {})

   def test_funde_aus_dem_test(self):
      T.sprache_setzen("en")
      try:
         self.assertEqual(T.uebersetzen("Ladestrom größer 1A.\n", "en"), "Charge current greater than 1 A.\n")
         self.assertEqual(T.uebersetzen("Keine Antwort von ALC 7000 Expert: Kann nicht von serieller Schnittstelle "
                                        "lesen", "en"), "No response from ALC 7000 Expert: Cannot read from the serial port")
         # mehrzeilige Startprüfung (Detailtext der Box) / multi-line start check (detail text of the box)
         m = "Ladestrom größer 1A.\nNennkapazität außerhalb 0,1–20 Ah.\n"
         self.assertEqual(T.uebersetzen(m, "en"),
                          "Charge current greater than 1 A.\nNominal capacity outside 0.1–20 Ah.\n")
         # unbekannte Zeilen bleiben, bekannte werden übersetzt / unknown lines stay, known ones are translated
         self.assertEqual(T.uebersetzen("Xyz 12\nAkkuspannung zu hoch.", "en"), "Xyz 12\nBattery voltage too high.")
         self.assertEqual(T.uebersetzen("Fehler bei der Prüfung", "en"), "Error during check")
         # Querprüfung „Fund; Fund“ / cross-check "finding; finding"
         self.assertEqual(T.uebersetzen("Nicht geschrieben – Spannungen passen nicht zusammen: Li: Erhaltespannung "
                                        "4,3 V über der Ladespannung 4,2 V; Li: Lagerspannung 4,3 V über der "
                                        "Erhaltespannung 4,2 V", "en"),
                          "Not written – voltages do not fit together: Li: trickle voltage 4.3 V above the charge "
                          "voltage 4.2 V; Li: storage voltage 4.3 V above the trickle voltage 4.2 V")
         self.assertEqual(T.uebersetzen("Ladestrom größer 1A.", "de"), "Ladestrom größer 1A.")   # Deutsch bleibt
      finally:
         T.sprache_setzen("de")

   def test_treiberpruefung_echt(self):
      """Startprüfung des ALC-7000-Treibers liefert deutsche Zeilen, die Anzeige übersetzt sie alle.
      start check of the ALC 7000 driver returns German lines; the display translates all of them."""
      quelle = open(os.path.join(SRC, "treiber.py"), encoding="utf-8").read()
      # Mac-App 0.9.3.1: Zeile aus dem Katalog, deutsch gespeichert / line from the catalogue, stored in German
      self.assertIn('_T.t("vm093j.fe_080", "de") + "\\n"', quelle)
      self.assertEqual(T.t("vm093j.fe_080", "de"), "Ladestrom größer 1A.")
      zeilen = ["Ladestrom größer 1A.", "Entladestrom größer 1 A.", "Ladestrom höher als doppelte Nennkapazität.",
                "Höchstens 6 Zellen NiMH an Kanal 3.", "Ladestrom größer 3,50 A.", "Akkuspannung zu hoch."]
      en = T.uebersetzen("\n".join(zeilen) + "\n", "en")
      self.assertNotRegex(en, r"[äöüß]|Ladestrom|Zellen|Kanal|größer")


class B_LotseMeldungen(unittest.TestCase):
   def test_alle_meldungen(self):
      """Alle %-Vorlagen in melden/ereignis/ende und den Meldungstexten des Lotsen sind übersetzbar.
      all %-templates of the pilot's notes translate."""
      offen = []
      for f in ("lotse.py", "lotse_dialog.py", "lotse_quelle.py"):
         baum = ast.parse(open(os.path.join(SRC, f), encoding="utf-8").read())
         _DATEI[0] = f
         for n in ast.walk(baum):
            if not (isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) in
                    ("melden", "ereignis", "ende")):
               continue
            for a in n.args:
               s = _literal(a)
               # nur Meldungstexte, keine Arten („start“, „lotse“) / only note texts, not kinds ("start", "lotse")
               if not s or " " not in s.strip() or s.strip() in ("%s: %s",):
                  continue
               # „%s: …“ beginnt mit dem Namen des Lotsen / "%s: …" starts with the pilot's name
               praefix, rest = ("Ladelotse: ", s[4:]) if s.startswith("%s: ") else ("", s)
               if not uebersetzbar(rest, praefix):
                  offen.append("%s:%d %r" % (f, n.lineno, s))
      self.assertEqual(offen, [])

   def test_plan_beendet(self):
      self.assertEqual(T.uebersetzen("Ladelotse: Akku 2 – Vorgang abgebrochen", "en"),
                       "Charging pilot: battery 2 – process cancelled")
      self.assertEqual(T.uebersetzen("2026-12-28 01:00 · Ladelotse: Akku 2 – Vorgang abgebrochen", "en"),
                       "2026-12-28 01:00 · Charging pilot: battery 2 – process cancelled")
      self.assertEqual(T.uebersetzen("Ladelotse: ALC 7000 Expert · Kanal 1 wird programmiert und gestartet "
                                     "(Laden, Laden 1,000 A, Entladen 0,400 A)", "en"),
                       "Charging pilot: ALC 7000 Expert · channel 1 is being programmed and started "
                       "(Charge, charge 1.000 A, discharge 0.400 A)")


if __name__ == "__main__":
   unittest.main()
