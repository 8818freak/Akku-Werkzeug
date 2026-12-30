# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (zwölfter Windows-Test):
#   A) Statuszeile: verkettete Fehlertexte „Fehler: Meldung: Ursache“ vollständig übersetzt (alle KanalError-Texte
#      mit den Schnittstellenfehlern).
#   B) Verbindungsverlust einheitlich: Lesefehler im Faden (Emulator angehalten bzw. beendet) und Wache melden genau
#      eine Mitteilung und die Statuszeile „nicht verbunden – Grund“, in der Programmsprache.
#   C) Schnittstelle ohne Sprachangabe antwortet in der Programmsprache; Accept-Language/lang gehen weiter vor.
#   D) Desktop-Mitteilungen: Quelltext-Scan aller mitteilung()-Aufrufe gegen den Katalog; Titel und Text englisch,
#      Zahlen mit Dezimalpunkt.
#   Nur Emulator (Pseudo-Terminal), nie eine echte Schnittstelle; eigenes HOME im Scratch-Ordner.
# 0.9.3 (twelfth Windows test): A) chained error texts in the status bar; B) one notification + status line for every
# lost connection; C) API without a language uses the program language; D) desktop notifications via the catalogue.
import ast, itertools, json, os, re, sys, threading, time, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import api_texte as AT, texte as T
from pyalc7t import emulator as E
from pyalc7t.alccore import *

SRC = os.path.join(os.path.dirname(__file__), "..", "src", "pyalc7t")
PL = re.compile(r"%(?:\([a-z_]+\))?[-+0#]*\d*(?:\.\d+)?[sdifrgxX]|%%")
DEUTSCH = re.compile(r"(?<![A-Za-z])(Kanal|Akku|Fehler|geladen|entladen|beendet|fertig|nicht|Verbindung|verloren|"
                     r"keine|Kann|Lesen|Schnittstelle|Sicherung|Pflege|abgebrochen|WARNUNG|FEHLER)(?![A-Za-z])|[äöüß]")


def _lesen(f):
   """Quelltext einer Datei lesen. / read a source file."""
   with open(os.path.join(SRC, f), encoding="utf-8") as d:
      return d.read()


def _literal(n):
   """Vorlagentext eines Ausdrucks („…“ % x, x + „…“, _T.uebersetzen(„…“)) oder None. / template of an expression."""
   if isinstance(n, ast.Constant) and isinstance(n.value, str):
      return n.value
   if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
      return _literal(n.left)
   if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
      links, rechts = _literal(n.left), _literal(n.right)
      if links is None and rechts is None:
         return None
      return (links if links is not None else "%s") + (rechts if rechts is not None else "%s")
   if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "uebersetzen" and n.args:
      return _literal(n.args[0])
   if isinstance(n, ast.Call):
      return _katalog(n)
   return None


_KATALOG = {"t", "_t", "tt", "KText"}
_DATEI = [None]          # gerade gelesene Datei (für _de("k") = c_<modul>.k) / file being read


def _katalog(n):
   """Mac-App 0.9.3.1: Katalogabruf. T.t(k, "de") und _de(k) (deutsch gespeichert, Anzeige übersetzt über die
   Rückwärtssuche) → deutscher Katalogwert; T.t(k, sprache)/KText(k) → "schluessel:k" (braucht nur einen englischen
   Eintrag). / catalogue access: stored German → German value; by language/KText → "schluessel:k"."""
   if not (isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant)
           and isinstance(n.args[0].value, str)):
      return None
   f = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
   k = n.args[0].value
   if f == "_de" and _DATEI[0]:
      k = "c_%s.%s" % (_DATEI[0][:-3], k)
      return T.t(k, "de") if T.hat(k) else None
   if f not in _KATALOG or not T.hat(k):
      return None
   if f != "KText" and len(n.args) > 1 and isinstance(n.args[1], ast.Constant) and n.args[1].value == "de" \
         and not n.keywords:
      return T.t(k, "de")
   return "schluessel:" + k


def mitteilungsvorlagen():
   """{Vorlage: Fundstelle} aller Titel/Texte von mitteilung()/_mitteilung(). / templates of all notification calls."""
   funde = {}
   for f in sorted(os.listdir(SRC)):
      if not f.endswith(".py"):
         continue
      _DATEI[0] = f
      for n in ast.walk(ast.parse(_lesen(f))):
         if isinstance(n, ast.Call) and (getattr(n.func, "id", "") in ("mitteilung", "_mitteilung")
                                         or getattr(n.func, "attr", "") == "mitteilung"):
            for a in n.args[:2]:
               s = _literal(a)
               if s is not None and re.search(r"[A-Za-zÄÖÜäöüß]{3}", s):
                  funde.setdefault(s, "%s:%d" % (f, n.lineno))
   return funde


class A_Statuszeile(unittest.TestCase):
   def test_verkettete_fehler(self):
      """Das Beispiel aus dem Test und die Statuszeile „nicht verbunden – …“. / the example from the test."""
      self.assertEqual(T.uebersetzen("Fehler: Kann Messwerte nicht lesen: Timeout beim Lesen von serieller "
                                     "Schnittstelle", "en"),
                       "Error: Cannot read the measurements: Timeout reading from the serial port")
      self.assertEqual(T.uebersetzen("nicht verbunden – Kann Messwerte nicht lesen: Timeout beim Lesen von "
                                     "serieller Schnittstelle", "en"),
                       "not connected – Cannot read the measurements: Timeout reading from the serial port")
      # unbekanntes Stück → Text bleibt unverändert (kein halbes Übersetzen) / unknown piece → unchanged
      self.assertIsNone(T.ueber("Kann Messwerte nicht lesen: Xyzzy unbekannt", "en"))

   def test_alle_kanalfehler_mit_schnittstellenfehlern(self):
      """Jeder KanalError-Text der Kanäle × Lese-/Schreibfehler der Schnittstelle: vollständig englisch.
      every KanalError text × read/write errors of the port: fully English."""
      kanal = set()
      for n in ast.walk(ast.parse(_lesen("alckanal.py"))):
         if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("KanalError", "KanalDateiError") and n.args:
            # Mac-App 0.9.3.1: Text aus dem Katalog, deutsch gespeichert / text from the catalogue, stored in German
            w = _literal(n.args[0])
            if w is not None and not w.startswith("schluessel:"):
               kanal.add(w)
      # Mac-App 0.9.3.1 (dritter Windows-Test): Dateifehler entstehen jetzt in cls_kanal._datei_fehler aus dem Schlüssel
      # 0.9.3.1 (third Windows test): file errors are now built in cls_kanal._datei_fehler from the key
      for s in ("logdatei_oeffnen", "logdatei_schreiben", "logdatei_abschliessen"):
         kanal.add(T.t("c_alckanal2." + s, "de"))
      self.assertGreaterEqual(len(kanal), 6)
      ursachen = ("Timeout beim Lesen von serieller Schnittstelle", "Kann nicht auf serielle Schnittstelle schreiben")
      for k in sorted(kanal):
         for u in ursachen:
            for vor in ("Fehler: ", "nicht verbunden – "):
               w = T.uebersetzen("%s%s: %s" % (vor, k, u), "en")
               self.assertNotRegex(w, DEUTSCH, (k, u, w))


class C_Sprache(unittest.TestCase):
   def test_sprache_vorgabe(self):
      """api_texte.sprache: ohne Angabe die Vorgabe, Angaben gehen vor. / without a language the default."""
      self.assertEqual(AT.sprache("", "", "en"), "en")
      self.assertEqual(AT.sprache("", ""), "de")
      self.assertEqual(AT.sprache("de-DE,de;q=0.9", "", "en"), "de")
      self.assertEqual(AT.sprache("", "de", "en"), "de")
      self.assertEqual(AT.sprache("en-GB", "", "de"), "en")
      self.assertEqual(AT.sprache("", "", "xx"), "de")

   def test_dienst_ohne_sprachangabe(self):
      """Schnittstelle ohne Accept-Language/lang: Programmsprache; mit Angabe wie bisher (Webseite, App).
      API without a language: the program language; with a language as before (web page, app)."""
      from PySide6 import QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token="testtoken-0930-12-abcdef", steuern=False, webseite=True,
                             drucken=False), None)
      srv.starten()
      self.addCleanup(srv.stoppen)
      alt = T._SPRACHE
      self.addCleanup(setattr, T, "_SPRACHE", alt)

      def hole(pfad, kopf=None):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer falsch-falsch-falsch")
         for k, v in (kopf or {}).items():
            r.add_header(k, v)
         try:
            with urllib.request.urlopen(r, timeout=10) as a:
               return json.loads(a.read())
         except urllib.error.HTTPError as x:
            return json.loads(x.read() or b"{}")
      T._SPRACHE = "en"
      self.assertEqual(hole("/api/v1/status")["fehler"], "Token missing or wrong")
      self.assertEqual(hole("/api/v1/status?lang=de")["fehler"], "Token fehlt oder falsch")
      self.assertEqual(hole("/api/v1/status", {"Accept-Language": "de-DE,de;q=0.9"})["fehler"],
                       "Token fehlt oder falsch")
      T._SPRACHE = "de"
      self.assertEqual(hole("/api/v1/status")["fehler"], "Token fehlt oder falsch")
      self.assertEqual(hole("/api/v1/status?lang=en")["fehler"], "Token missing or wrong")

   def test_android_schickt_immer_sprache(self):
      """Die Android-App schickt bei jedem API-Aufruf lang= und Accept-Language – ihr Verhalten bleibt gleich.
      the Android app sends lang= and Accept-Language with every API call – its behaviour stays the same."""
      p = os.path.join(os.path.dirname(__file__), "..", "android", "src", "de", "herbers", "akkuwerkzeug", "kern",
                       "Api.java")
      if not os.path.exists(p):
         self.skipTest("Android-Quelltext fehlt / Android source missing")
      q = open(p, encoding="utf-8").read()
      self.assertEqual(q.count('new URL(basis + "/api/v1/" + mitSprache(pfad))'), 2)
      self.assertGreaterEqual(q.count('setRequestProperty("Accept-Language", sprache)'), 2)


class D_Mitteilungen(unittest.TestCase):
   def test_scan_alle_mitteilungen(self):
      """Jede Titel-/Textvorlage eines mitteilung()-Aufrufs steht im Katalog (genau, nicht über ein allgemeines
      Muster wie „Akku %s“). / every notification template is a catalogue entry (exactly)."""
      T._laden()
      u = T._UE["en"]
      funde = mitteilungsvorlagen()
      self.assertGreaterEqual(len(funde), 25, funde)
      from pyalc7t import lsd
      fehlt = []
      en = T.roh("en")
      for s, wo in sorted(funde.items()):
         if s in u:
            continue
         if s.startswith("schluessel:"):                     # Mac-App 0.9.3.1: Abruf über Schlüssel / by key
            if s[11:] not in en:
               fehlt.append((s, wo))
            continue
         # lsd: Name der Prüfung + „ fertig“/„ abgebrochen“ / name of the test + suffix
         if wo.startswith("lsd.py") and s.startswith("%s ") and all(
               (n + s[2:]) in u for n in set(lsd.ARTNAME.values()) | {"LSD-Prüfung"}):
            continue
         fehlt.append((s, wo))
      self.assertEqual(fehlt, [])

   def test_nur_ueber_kachel(self):
      """Kein Aufruf geht an kachel.mitteilung (Übersetzung) vorbei. / no call bypasses kachel.mitteilung."""
      for f in sorted(os.listdir(SRC)):
         if f.endswith(".py") and f not in ("kachel.py", "plattform.py"):
            self.assertNotIn("plattform.mitteilung(", _lesen(f), f)

   def test_kachel_uebersetzt(self):
      """Das Beispiel aus dem Test: Titel und Text englisch, Zahlen mit Punkt. / the example from the test."""
      from pyalc7t import kachel, plattform
      erhalten = []
      alt_m, alt_s = plattform.mitteilung, T._SPRACHE
      plattform.mitteilung = lambda t, x, art="info": erhalten.append((t, x, art))
      try:
         T._SPRACHE = "en"
         kachel.mitteilung("ALC 7000 Expert – Kanal 1 fertig",
                           "Akku 1: von Hand beendet · geladen 0,12 Ah · entladen 0,00 Ah", "fertig")
         kachel.mitteilung("ALC 7000 Expert – Verbindung verloren", "ALC 7000 Expert: keine Antwort seit 30 s. "
                           "Laufende Ladungen gehen im Gerät weiter; mit Datei → Neu verbinden wieder aufnehmen.",
                           "fehler")
         kachel.mitteilung("Pflege abgebrochen", "Akku 3 (ALC 7000 Expert · Kanal 1): von Hand beendet bei Laden")
         T._SPRACHE = "de"
         kachel.mitteilung("ALC 7000 Expert – Kanal 1 fertig", "Akku 1: geladen 0,12 Ah", "fertig")
      finally:
         plattform.mitteilung, T._SPRACHE = alt_m, alt_s
      self.assertEqual(erhalten[0], ("ALC 7000 Expert – channel 1 finished",
                                     "Battery 1: stopped by hand · charged 0.12 Ah · discharged 0.00 Ah", "fertig"))
      self.assertEqual(erhalten[1][0], "ALC 7000 Expert – connection lost")
      self.assertNotRegex(erhalten[1][1], DEUTSCH)
      self.assertEqual(erhalten[2][0], "Care cancelled")
      self.assertNotRegex(erhalten[2][1], DEUTSCH)
      self.assertEqual(erhalten[3][:2], ("ALC 7000 Expert – Kanal 1 fertig", "Akku 1: geladen 0,12 Ah"))

   def test_beispieltexte(self):
      """Weitere Texte, die die Kanäle in Mitteilungen setzen. / further texts the channels put into notifications."""
      for s in ("Akku 1 (Kanal 1): Abbruch – Kapazitätsgrenze 1,500 Ah überschritten",
                "Akku 1: Das Gerät hat Laden nach 0:12 min selbst beendet – keine Akkuspannung (0,00 V, 0 mA). "
                "Kontakt prüfen; ist der Akku tiefentladen (unter 0,3 V je Zelle), nimmt das Gerät nur "
                "„Auffrischen“ an.",
                "Akku 1: Das Gerät hat Auffrischen nach 1:05 min selbst beendet – Akkuspannung zu niedrig, 0,10 V je "
                "Zelle (0,40 V, 0 mA). Auch Auffrischen konnte den Akku nicht beleben: tiefentladen bzw. "
                "Zellenschluß – oder kein Kontakt.",
                "Kanal 2: Laden beendet, bevor eine Aufzeichnung begann (Gerät meldet „voll“, 1,40 V, 0 mA) · kein "
                "Vorgang gespeichert",
                "Das Ladegerät antwortet nicht: Timeout beim Lesen von serieller Schnittstelle",
                "Sicherungsordner nicht erreichbar (/Volumes/x) – gesichert in /Users/x/y",
                "Bitte den Kalendereintrag für Akku 3 am 05.01.2027 von Hand löschen."):
         w = T.uebersetzen(s, "en")
         self.assertNotRegex(w, DEUTSCH, w)
         self.assertNotRegex(w, r"\d,\d", w)


# ------------------------------------------------------------------------------------------------ B: Verbindung
def _anhalten(emu, port):
   """Emulator „anhalten“: liest nicht mehr, Ausgabepuffer voll. Liefert das Freigabe-Ereignis.
   "stop" the emulator: no more reading, output buffer full. Returns the release event."""
   frei = threading.Event()
   orig = emu.antwort
   emu.antwort = lambda d: (frei.wait(), b"")[1] if not frei.is_set() else orig(d)
   time.sleep(2.5)
   fd = os.open(port, os.O_WRONLY | os.O_NONBLOCK | os.O_NOCTTY)
   try:
      while True:
         os.write(fd, b"x" * 64)
   except BlockingIOError:
      pass
   finally:
      os.close(fd)
   return frei


def _neuer_emulator():
   """Emulator an einem neuen Pseudo-Terminal. / emulator on a new pseudo terminal."""
   emu = E.Alc7000Emulator(zeitraffer=1)
   for i in range(4):
      emu.kan[i]["akku"].vorhanden = True; emu.kan[i]["akku"].zellen = 4
      emu.kan[i].update(u=4, s=1)
   port, fds = E.pty_starten(emu, verzoegerung=0.002)
   return emu, port, fds


class B_Verlust(unittest.TestCase):
   """Programmfenster (offscreen, Programmsprache Englisch) mit Emulator. / program window (offscreen, English)."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      from pyalc7t import plattform, alckanal, geraet
      cls.alt_sprache = T._SPRACHE
      T._SPRACHE = "en"
      cls.ereignisse = []
      cls.alt_mitteilung = plattform.mitteilung
      plattform.mitteilung = lambda *a, **k: cls.ereignisse.append(("mitteilung",) + tuple(a[:2]))
      cls.alt_wache = (geraet.Geraet.WACHE_S, geraet.Geraet.WACHE_TAKT_MS)
      geraet.Geraet.WACHE_S, geraet.Geraet.WACHE_TAKT_MS = 30, 300
      work = os.path.join(os.environ["HOME"], "work12")
      os.makedirs(work, exist_ok=True)
      cls.emu, cls.port, cls.fds = _neuer_emulator()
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
      sb = cls.alc.ui.statusbar
      orig = sb.showMessage
      sb.showMessage = lambda m, *a: (cls.ereignisse.append(("status", m)), orig(m, *a))[1]

   @classmethod
   def tearDownClass(cls):
      from pyalc7t import plattform, geraet
      try:
         cls.alc.do_Exit()
      except Exception:
         pass
      plattform.mitteilung = cls.alt_mitteilung
      geraet.Geraet.WACHE_S, geraet.Geraet.WACHE_TAKT_MS = cls.alt_wache
      T._SPRACHE = cls.alt_sprache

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

   def verlust_pruefen(self, grund_rx, frist):
      """Genau eine Mitteilung „connection lost“ und die Statuszeile „not connected – …“, beides englisch; auch
      einige Sekunden danach keine zweite. / exactly one notification and the status line, both English."""
      verl = lambda: [e for e in self.ereignisse if e[0] == "mitteilung" and "connection lost" in e[1]]
      self.assertTrue(self.warte(lambda: verl(), frist), self.ereignisse)
      self.assertTrue(self.warte(lambda: any(e[0] == "status" and "not connected – " in e[1]
                                             for e in self.ereignisse), 10), self.ereignisse)
      self.assertTrue(self.warte(lambda: self.g.status == STAT_DISABLED, 10))
      self.warte(lambda: False, 4)                                  # Wache läuft weiter? / watchdog still on?
      self.assertEqual(len(verl()), 1, self.ereignisse)
      self.assertEqual(len([e for e in self.ereignisse if e[0] == "mitteilung"]), 1, self.ereignisse)
      st = [e[1] for e in self.ereignisse if e[0] == "status" and "not connected – " in e[1]][-1]
      self.assertRegex(st, grund_rx)
      self.assertNotRegex(st, DEUTSCH)
      self.assertNotRegex(verl()[0][2], DEUTSCH)
      self.assertTrue(self.warte(lambda: self.g.commthread is None or self.g.commthread.isFinished(), 20))
      return st

   def neu_verbinden(self, port):
      self.g.port = port
      self.alc.do_Reconnect()
      self.assertTrue(self.verbunden())

   def test_1_wache(self):
      """Lesen hängt ohne Frist: die Wache meldet. / a read hangs without a deadline: the watchdog reports."""
      from pyalc7t import geraet
      self.assertTrue(self.verbunden())
      geraet.Geraet.WACHE_S = 3
      try:
         ser = self.g.commobject.__ser__.ser
         zu = threading.Event()
         schl = ser.close
         ser.read = lambda n=1: (zu.wait(), b"")[1]
         ser.close = lambda: (zu.set(), schl())
         self.ereignisse.clear()
         self.verlust_pruefen(r"not connected – no answer for 3 s", 15)
      finally:
         geraet.Geraet.WACHE_S = 30
      self.neu_verbinden(self.port)

   def test_2_angehalten(self):
      """Emulator angehalten: der Lesefehler im Faden meldet (dieselbe Mitteilung, dieselbe Statuszeile).
      emulator stopped: the read error in the thread reports (same notification, same status line)."""
      self.assertTrue(self.verbunden())
      self.ereignisse.clear()
      frei = _anhalten(self.emu, self.port)
      try:
         self.verlust_pruefen(r"not connected – Cannot .*: Timeout reading from the serial port", 32)
      finally:
         frei.set()
      self.neu_verbinden(self.port)

   def test_3_beendet(self):
      """Emulator beendet (Gegenstelle geschlossen): ebenso genau eine Mitteilung und die Statuszeile.
      emulator ended (peer closed): likewise exactly one notification and the status line."""
      self.assertTrue(self.verbunden())
      self.ereignisse.clear()
      self.emu.antwort = lambda d: (time.sleep(3600), b"")[1]     # Emulator antwortet nie mehr / never answers
      os.close(self.fds[0])
      self.verlust_pruefen(r"not connected – ", 32)
      emu, port, fds = _neuer_emulator()
      type(self).emu, type(self).port, type(self).fds = emu, port, fds
      self.neu_verbinden(port)


if __name__ == "__main__":
   unittest.main()
