# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (elfter Windows-Test):
#   A) Antworttexte von Dienst, Webseite und App auf Englisch: Quelltext-Scan aller Antwortpfade (meldung/fehler/
#      hinweis, (ok, Text)-Rückgaben, Fehler der Einrichtung), api_texte.en() mit Rückgriff auf den Katalog,
#      Startprüfung mit „; “, einheitlich „process cancelled“.
#   B) Verbindungsverlust: Emulator angehalten (liest nicht mehr, Puffer voll) → Meldung binnen 30 s, „Neu verbinden“
#      ohne Gerät mit klarer Fehlermeldung und ohne Blockieren; Verbindungswache bei hängendem Lesen; Pi-Dienst.
#   Nur Emulator (Pseudo-Terminal), nie eine echte Schnittstelle; eigenes HOME im Scratch-Ordner.
# 0.9.3 (eleventh Windows test): A) English answers of service, web page and app; B) lost connection reported within
# 30 s, reconnect without a device with a clear error and without blocking, watchdog, Pi service. Emulator only.
import ast, os, re, sys, threading, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import api_texte as AT, texte as T
from pyalc7t import emulator as E
from pyalc7t.alccore import *

SRC = os.path.join(os.path.dirname(__file__), "..", "src", "pyalc7t")
PL = re.compile(r"%(?:\([a-z_]+\))?[-+0#]*\d*(?:\.\d+)?[sdifrgxX]|%%")
ANTWORT_DATEIEN = ("dienst.py", "zustand.py", "httpdienst.py", "einrichtung.py", "lotse_quelle.py", "drucken.py",
                   "konto.py", "akku_anlegen.py", "piaktualisierung.py", "zugriffe.py", "scan.py")
DEUTSCH = re.compile(r"(?<![A-Za-z])(Kanal|Akku|Ladestrom|größer|gesendet|läuft|nicht|unbekannt|bitte|Bitte|"
                     r"Nennkapazität|außerhalb|Startprüfung|abgebrochen)(?![A-Za-z])|[äöüß]")


def _lesen(f):
   """Quelltext einer Datei lesen. / read a source file."""
   with open(os.path.join(SRC, f), encoding="utf-8") as d:
      return d.read()


_KATALOG = {"t", "_t", "tt", "KText"}
# Mac-App 0.9.3.1: Katalogschlüssel, die in der Sprache des Anfragenden abgerufen werden (T.t(k, self._sp)) oder als
# KText gespeichert sind – die brauchen keine Rückwärtssuche, nur einen eigenen englischen Katalogeintrag.
# 0.9.3.1: catalogue keys fetched in the requester's language or kept as KText – they need no reverse lookup, only an
# English catalogue entry of their own.
SCHLUESSEL = {}


def _katalog(n):
   """Deutscher Katalogwert von T.t(k, "de") (gespeicherter deutscher Text, braucht die Rückwärtssuche) oder
   "schluessel:k" für sprachabhängige Abrufe/KText. / German catalogue value or "schluessel:k"."""
   if not (isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant)
           and isinstance(n.args[0].value, str)):
      return None
   f = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
   k = n.args[0].value
   if f not in _KATALOG or not T.hat(k):
      return None
   de = len(n.args) > 1 and isinstance(n.args[1], ast.Constant) and n.args[1].value == "de"
   if f != "KText" and de and not n.keywords:
      return T.t(k, "de")
   return "schluessel:" + k


def _literal(n):
   """Vorlagentext eines Ausdrucks oder None. / template text of an expression or None."""
   if isinstance(n, ast.Constant) and isinstance(n.value, str):
      return n.value
   if isinstance(n, ast.Call):
      return _katalog(n)
   if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
      return _literal(n.left)
   if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
      a, b = _literal(n.left), _literal(n.right)
      if a is None and b is None:
         return None
      return (a if a is not None else "%s") + (b if b is not None else "%s")
   return None


def antworttexte():
   """{Text: Fundstelle} aller Antworttexte, die bei Webseite/App ankommen können. / all answer texts."""
   funde = {}
   for f in ANTWORT_DATEIEN:
      baum = ast.parse(_lesen(f))
      for n in ast.walk(baum):
         werte = []
         if isinstance(n, ast.Dict):
            werte += [v for k, v in zip(n.keys, n.values)
                      if isinstance(k, ast.Constant) and k.value in ("meldung", "fehler", "hinweis")]
         if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "dict":
            werte += [kw.value for kw in n.keywords if kw.arg in ("meldung", "fehler", "hinweis")]
         if (isinstance(n, ast.Return) and isinstance(n.value, ast.Tuple) and len(n.value.elts) == 2
               and isinstance(n.value.elts[0], ast.Constant) and isinstance(n.value.elts[0].value, bool)):
            werte.append(n.value.elts[1])
         if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and n.exc.args:
            werte.append(n.exc.args[0])
         for v in werte:
            for v2 in ([v.body, v.orelse] if isinstance(v, ast.IfExp) else [v]):
               s = _literal(v2)
               if s and re.search(r"[a-zäöüß]{3}", s):
                  funde.setdefault(s, "%s:%d" % (f, n.lineno))
   return funde


def _probe(s):
   """Vorlage mit Beispielwerten füllen. / fill a template with sample values."""
   return PL.sub(lambda m: "%" if m.group(0) == "%%" else ("7" if m.group(0)[-1] in "dixX" else "Kanal 1"), s)


class A_Antworten(unittest.TestCase):
   def test_scan_alle_antworttexte(self):
      funde = antworttexte()
      self.assertGreater(len(funde), 150)
      offen = []
      en = T.roh("en")
      for s, wo in funde.items():
         if s.startswith("schluessel:"):                     # Mac-App 0.9.3.1: Abruf über Schlüssel / by key
            if s[11:] not in en:
               offen.append("%s %r (kein englischer Katalogeintrag / no English entry)" % (wo, s))
            continue
         # schon englisch, zweisprachig oder Katalogschlüssel / already English, bilingual or catalogue key
         if " / " in s or re.fullmatch(r"[a-z_]+\.[a-z_]+", s) or s.startswith("Battery "):
            continue
         if s == "Vorgang abgebrochen%s":                   # Werte: „“ oder „ – Kanal gestoppt“
            continue
         p = _probe(s)
         if AT.en(p) == p:
            offen.append("%s %r" % (wo, s))
      self.assertEqual(offen, [])

   def test_beispiele(self):
      self.assertEqual(AT.en("Startprüfung: Ladestrom größer 1A.; Nennkapazität außerhalb 0,1–20 Ah."),
                       "Start check: Charge current greater than 1 A.; Nominal capacity outside 0.1–20 Ah.")
      self.assertEqual(AT.en("Stopp gesendet"), "Stop sent")
      self.assertEqual(AT.en("Start gesendet (Laden)"), "Start sent (Charge)")
      self.assertEqual(AT.en("Kanal 3 unbekannt"), "Channel 3 unknown")
      self.assertEqual(AT.en("Keine Antwort von A7: Kann nicht von serieller Schnittstelle lesen"),
                       "No response from A7: Cannot read from the serial port")
      self.assertEqual(AT.en("Ladelotse ist ausgeschaltet"), "Charging pilot is switched off")
      self.assertEqual(AT.en("Irgendwas Unbekanntes"), "Irgendwas Unbekanntes")          # bleibt / stays

   def test_einheitlich_cancelled(self):
      for de in ("Ladelotse: Akku 2 – Vorgang abgebrochen",):
         self.assertEqual(AT.en(de), T.uebersetzen(de, "en"))
         self.assertIn("process cancelled", AT.en(de))
      self.assertEqual(AT.en("Vorgang abgebrochen – Kanal gestoppt"), "Process cancelled – channel stopped")
      self.assertNotIn("aborted", AT.en("Ladelotse: Akku 2 – Vorgang abgebrochen (Kanal gestoppt)"))

   def test_startpruefung_verbunden_mit_semikolon(self):
      for f in ("dienst.py", "zustand.py", "lotse_quelle.py"):
         q = _lesen(f)
         self.assertNotIn('"Startprüfung: " + m.strip().replace("\\n", " ")', q, f)


# ------------------------------------------------------------------------------------------------ B: Verbindung
def _anhalten(emu, port):
   """Emulator „anhalten“: liest nicht mehr, Ausgabepuffer der Schnittstelle voll – Schreiben blockiert dann (wie
   ein angehaltenes Gegenüber am Nullmodem). Liefert das Freigabe-Ereignis.
   "stop" the emulator: no more reading, output buffer full – writing then blocks. Returns the release event."""
   frei = threading.Event()
   orig = emu.antwort
   emu.antwort = lambda d: (frei.wait(), b"")[1] if not frei.is_set() else orig(d)
   time.sleep(2.5)                                       # der Lesefaden des Emulators steckt jetzt fest / stuck
   fd = os.open(port, os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY)
   try:
      while True:
         os.write(fd, b"x" * 64)
   except BlockingIOError:
      pass
   finally:
      os.close(fd)
   return frei


class B_Dienst(unittest.TestCase):
   def test_dienst_verlust_und_startpruefung(self):
      """Pi-Dienst: Startprüfung englisch mit „; “; nach dem Anhalten binnen 30 s „Verbindung verloren“, danach
      Wiederverbinden mit klarer Fehlermeldung (Schreiben hat eine Frist). / Pi service: loss within 30 s."""
      from pyalc7t import dienst as D
      emu = E.Alc7000Emulator(zeitraffer=1)
      for i in range(4):
         emu.kan[i]["akku"].vorhanden = True; emu.kan[i]["akku"].zellen = 4; emu.kan[i]["akku"].soc = 0.5
         emu.kan[i].update(u=4, s=1)
      emu.kan[2].update(f=PROG_LADEN, i=1300, e=400, k=2000, a=0, s=1)        # Kanal 3: zu viel Strom / too much
      port, _ = E.pty_starten(emu, verzoegerung=0.002)
      meld = []
      ordner = os.path.join(os.environ["HOME"], "dienst11")
      g = D.Geraetefaden(1, dict(modell="alc7000", port=port, name="A7"), dict(intervall_s=1, ordner=ordner),
                         lambda t: meld.append((time.monotonic(), t)))
      g.start()
      try:
         ende = time.monotonic() + 20
         while time.monotonic() < ende and not (g.verbunden and g.kanaele.get(3) is not None
                                                and g.kanaele[3].CNenn):
            time.sleep(0.1)
         self.assertTrue(g.verbunden)
         ok, text = g.befehl(3, "start", frist=20)
         self.assertFalse(ok)
         self.assertTrue(text.startswith("Startprüfung: "), text)
         en = AT.en(text)
         self.assertTrue(en.startswith("Start check: "), en)
         self.assertNotRegex(en, DEUTSCH)
         t0 = time.monotonic()
         frei = _anhalten(emu, port)
         ende = t0 + 40
         while time.monotonic() < ende and g.verbunden:
            time.sleep(0.2)
         self.assertFalse(g.verbunden)
         self.assertLess(time.monotonic() - t0, 32)
         self.assertTrue(any("Verbindung verloren" in t for _, t in meld), meld)
         # Wiederverbinden ohne Gerät: klare Meldung, kein endloses Hängen / reconnect without device: clear message
         ende = time.monotonic() + 40
         while time.monotonic() < ende and not any("keine Verbindung" in t for _, t in meld):
            time.sleep(0.2)
         self.assertTrue(any("keine Verbindung" in t for _, t in meld), meld)
         frei.set()
      finally:
         g.lauf = False
         g.join(30)


class C_Programm(unittest.TestCase):
   """Programmfenster mit Emulator (offscreen). / program window with emulator (offscreen)."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      from pyalc7t import plattform, alckanal
      cls.ereignisse = []
      plattform.mitteilung = lambda *a, **k: cls.ereignisse.append(("mitteilung",) + tuple(a[:2]))
      work = os.path.join(os.environ["HOME"], "work11")
      os.makedirs(work, exist_ok=True)
      cls.emu = E.Alc7000Emulator(zeitraffer=1)
      for i in range(4):
         cls.emu.kan[i]["akku"].vorhanden = True; cls.emu.kan[i]["akku"].zellen = 4
         cls.emu.kan[i].update(u=4, s=1)
      cls.port, _ = E.pty_starten(cls.emu, verzoegerung=0.002)
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      for k, v in dict(workdir=work, position=[60, 60], version=VERSION, delay=0,
                       geraete=[dict(modell="alc7000", port=cls.port, name="A7")]).items():
         ALCCONFIG.put("pyalc7t", k, v)
      ALCCONFIG.save()
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
      for n in ("critical", "warning", "information"):
         setattr(QtWidgets.QMessageBox, n, staticmethod(
            lambda *a, **k: (cls.ereignisse.append(("box",) + tuple(a[1:3])), QtWidgets.QMessageBox.Ok)[1]))
      for n in ("_akku_fragen", "_uebernahme_fragen", "_abweichung_melden"):
         setattr(alckanal.cls_kanal, n, lambda self, *a, **k: None)
      from pyalc7t.pyalc7tmain import cls_alc7t

      class A:
         instance = ""
      cls.alc = cls_alc7t(A())
      cls.g = cls.alc.geraete[0]

   @classmethod
   def tearDownClass(cls):
      try:
         cls.alc.do_Exit()
      except Exception:
         pass

   def warte(self, bed, frist):
      from PySide6 import QtWidgets
      ende = time.monotonic() + frist
      while time.monotonic() < ende:
         QtWidgets.QApplication.processEvents()
         if bed():
            return True
         time.sleep(0.05)
      return False

   def verbunden(self):
      return self.warte(lambda: self.g.status == STAT_ENABLED and all(
         k.status == STAT_ENABLED for k in self.alc.kanaele.values()), 30)

   def kachel_text(self):
      k = self.alc.kanaele[1]
      for _ in range(3):
         self.warte(lambda: False, 0.2)
      return k.kwidget.zustand.text() if hasattr(k.kwidget, "zustand") else ""

   def test_1_angehalten_und_neu_verbinden(self):
      """Gerät angehalten: Meldung binnen 30 s, Kacheln „nicht verbunden“; Neu verbinden ohne Gerät kehrt sofort
      zurück und meldet binnen 15 s klar; mit Gerät wieder verbunden. / stopped device; reconnect."""
      self.assertTrue(self.verbunden())
      self.ereignisse.clear()
      t0 = time.monotonic()
      frei = _anhalten(self.emu, self.port)
      self.assertTrue(self.warte(lambda: any(e[0] == "mitteilung" and "Verbindung verloren" in e[1]
                                             for e in self.ereignisse), 32), self.ereignisse)
      self.assertLess(time.monotonic() - t0, 32)
      self.assertTrue(self.warte(lambda: self.g.status == STAT_DISABLED, 5))
      self.assertEqual(self.kachel_text(), "nicht verbunden")
      self.ereignisse.clear()
      a = time.monotonic()
      self.alc.do_Reconnect()
      self.assertLess(time.monotonic() - a, 5)                       # blockiert nicht / does not block
      self.assertTrue(self.warte(lambda: any(e[0] == "box" for e in self.ereignisse), 15), self.ereignisse)
      box = [e for e in self.ereignisse if e[0] == "box"][0]
      self.assertIn("Keine Antwort von A7", box[2])
      self.assertTrue(self.warte(lambda: self.g.commthread is None or self.g.commthread.isFinished(), 5))
      frei.set()
      self.alc.do_Reconnect()
      self.assertTrue(self.verbunden())

   def test_2_wache_bei_haengendem_lesen(self):
      """Lesen hängt ohne Frist (z. B. Treiber): die Wache meldet nach WACHE_S und trennt, ohne zu blockieren.
      a read hangs without a deadline: the watchdog reports after WACHE_S and disconnects without blocking."""
      from pyalc7t import geraet
      self.assertTrue(self.verbunden())
      alt = (geraet.Geraet.WACHE_S, geraet.Geraet.WACHE_TAKT_MS)
      geraet.Geraet.WACHE_S, geraet.Geraet.WACHE_TAKT_MS = 3, 300
      try:
         self.g._wache.setInterval(300)
         ser = self.g.commobject.__ser__.ser
         zu = threading.Event()
         les, schl = ser.read, ser.close
         ser.read = lambda n=1: (zu.wait(), b"")[1]
         ser.close = lambda: (zu.set(), schl())
         self.ereignisse.clear()
         t0 = time.monotonic()
         self.assertTrue(self.warte(lambda: any(e[0] == "mitteilung" and "keine Antwort seit 3 s" in e[2]
                                                for e in self.ereignisse), 15), self.ereignisse)
         self.assertTrue(self.warte(lambda: self.g.status == STAT_DISABLED, 10))
         self.assertLess(time.monotonic() - t0, 15)
         self.assertEqual(self.kachel_text(), "nicht verbunden")
         self.assertTrue(self.warte(lambda: self.g.commthread is None or self.g.commthread.isFinished(), 20))
      finally:
         geraet.Geraet.WACHE_S, geraet.Geraet.WACHE_TAKT_MS = alt
      self.alc.do_Reconnect()
      self.assertTrue(self.verbunden())
      self.g._wache.setInterval(geraet.Geraet.WACHE_TAKT_MS)


if __name__ == "__main__":
   unittest.main()
