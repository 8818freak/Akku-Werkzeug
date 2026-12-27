# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Tests zu den vor der Veröffentlichung behobenen Logikfehlern (ohne Fenster, ohne echte Schnittstelle,
# eigenes HOME im Scratch-Ordner).
# Mac app 0.9.2: tests for the logic errors fixed before the release (no window, no real port, scratch HOME).
import ast, json, os, socket, stat, sys, threading, time, types, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Sicherung(unittest.TestCase):
   """Nr. 1: gescheiterte Sicherung → Leeren von sicherung_letzte wird gespeichert. / failed backup → cleared and saved."""

   def test_fehlschlag_speichert(self):
      from pyalc7t import sicherung, kachel
      from pyalc7t.alcconfig import ALCCONFIG
      gespeichert = []
      with mock.patch.object(sicherung, "einstellungen", return_value={"auto": True}), \
           mock.patch.object(sicherung, "sichern", side_effect=OSError("kaputt")), \
           mock.patch.object(kachel, "mitteilung", lambda *a, **k: None), \
           mock.patch.object(ALCCONFIG, "save", lambda: gespeichert.append(ALCCONFIG.get("pyalc7t", "sicherung_letzte", "?"))):
         ALCCONFIG.put("pyalc7t", "sicherung_letzte", "")
         erg = []
         self.assertTrue(sicherung.automatisch(warten=True, fertig=lambda p, f: erg.append(f)))
      self.assertEqual(erg, ["kaputt"])
      self.assertEqual(ALCCONFIG.get("pyalc7t", "sicherung_letzte", "?"), "")
      self.assertEqual(gespeichert[-1], "")       # zuletzt gespeicherter Stand: geleert / last saved state: cleared


class Lotse(unittest.TestCase):
   """Nr. 2: nur der fertige Plan rückt vor. / only the finished plan advances."""

   def test_nur_fertiger_plan(self):
      from pyalc7t import lotse as L
      a = dict(nummer="F92", zweck="voll", schritte=["voll", "lagern"], schritt=0, gid="g1", kanal=1,
               zustand="schritt_fertig", start="2026-12-26T10:00:00")
      b = dict(nummer="F92", zweck="voll", schritte=["voll", "lagern"], schritt=0, gid="g2", kanal=2,
               zustand="naechster", start="2026-12-25T09:00:00")
      with L._LOCK:
         d = L._lesen(); d["plaene"] = [dict(a), dict(b)]; L._schreiben(d)
      with mock.patch.object(L, "melden", lambda *x, **k: None):
         L._folgeschritt(dict(a), None)
      with L._LOCK:      # roh lesen (plaene() räumt Doppelte auf) / read raw (plaene() removes duplicates)
         pl = {p["gid"]: p for p in L._lesen()["plaene"] if p.get("nummer") == "F92"}
      self.assertEqual((pl["g1"]["schritt"], pl["g1"]["zustand"]), (1, "naechster"))
      self.assertEqual((pl["g2"]["schritt"], pl["g2"]["zustand"]), (0, "naechster"))
      L.plan_entfernen("F92")


class ImGui(unittest.TestCase):
   """Nr. 3: nach Zeitüberschreitung startet die GUI-Funktion nicht mehr. / no late start after timeout."""

   def test_abgesagt(self):
      from pyalc7t import lotse_quelle as LQ
      liegen = []
      q = LQ.AppQuelle(None, liegen.append)
      gelaufen = []
      with self.assertRaises(RuntimeError):
         q._im_gui(lambda: gelaufen.append(1), frist=0.1)
      liegen[0]()                      # GUI-Thread kommt zu spät dran / GUI thread comes too late
      self.assertEqual(gelaufen, [])

   def test_normal(self):
      from pyalc7t import lotse_quelle as LQ
      q = LQ.AppQuelle(None, lambda fn: fn())
      self.assertEqual(q._im_gui(lambda: 42, frist=1), 42)


class Mqtt(unittest.TestCase):
   """Nr. 6: Paket, dessen Rest erst nach >1 s kommt, wird vollständig gelesen. / slow packet read completely."""

   def test_langsames_paket(self):
      from pyalc7t import mqttdienst as M
      a, b = socket.socketpair()
      try:
         a.settimeout(1.0)
         pk = M.paket(3, 0, b"\x00\x03a/b" + b"x" * 20)
         b.sendall(pk[:4])
         threading.Timer(1.4, lambda: b.sendall(pk[4:])).start()
         p = M.lese_paket(a)
         self.assertEqual(p[0], 3)
         self.assertEqual(p[2], b"\x00\x03a/b" + b"x" * 20)
         self.assertEqual(a.gettimeout(), 1.0)      # Frist danach wieder kurz / short timeout restored
      finally:
         a.close(); b.close()


class Kopplung(unittest.TestCase):
   """Nr. 7: .neu-Datei ist schon vor os.replace 0600. / .neu file is 0600 before os.replace."""

   def test_rechte_vorher(self):
      from pyalc7t import kopplung
      ziel = os.path.join(os.environ["HOME"], "kopplung092", "kopplung.json")
      modi = []
      echt = os.replace

      def ersetzen(q, z):
         modi.append(stat.S_IMODE(os.stat(q).st_mode))
         echt(q, z)
      with mock.patch.object(kopplung, "_pfad", lambda: ziel), mock.patch.object(kopplung.os, "replace", ersetzen):
         kopplung._speichern({"geraete": []})
      self.assertEqual(modi, [0o600])
      self.assertEqual(stat.S_IMODE(os.stat(ziel).st_mode), 0o600)


class Treibertest(unittest.TestCase):
   """Nr. 8: Kurzteststrom = kleinerer Wert aus 50 mA und C/10, nicht unter dem Kanal-Mindeststrom; Befehl je Protokoll."""

   def _co(self, smin, protokoll="alc8xxx"):
      b = types.SimpleNamespace(daten={"kanaele": {"strom_min": [smin]}}, protokoll=protokoll, kanaele=1,
                                kann=lambda x: False)
      return types.SimpleNamespace(b=b, verbinden=lambda: {}, read_Mess=lambda k: [0, 0, 0])

   def test_strom(self):
      from pyalc7t import treibertest as TT
      self.assertEqual(TT.kurztest_strom(self._co(0.01), 1, 2.0), 0.05)
      self.assertEqual(TT.kurztest_strom(self._co(0.01), 1, 0.2), 0.02)
      self.assertEqual(TT.kurztest_strom(self._co(0.1), 1, 2.0), 0.1)

   def test_befehl(self):
      from pyalc7t import treibertest as TT
      for prot, bef in (("alc8xxx", "m"), ("alc7000", "w"), ("elv-alm", "w")):
         s = [x for x in TT.lese_schritte(self._co(0.01, prot)) if x["id"] == "K1.mess"][0]
         self.assertEqual(s["befehl"], bef, prot)


class Agfeo(unittest.TestCase):
   """Nr. 9: jeder Sende-Thread sendet seinen eigenen Sensor. / each send thread sends its own sensor."""

   def test_bindung(self):
      from pyalc7t import agfeo
      m = agfeo.HttpMelder(None, dict(sensor_fertig=11, sensor_fehler=12, sensor_laeuft=13))

      def senden(cfg, s, w, oe):
         time.sleep(0.05)
         return True, "ok"
      with mock.patch.object(agfeo, "senden", senden):
         m._aktualisiert(dict(geraete=[dict(kanaele=[dict(fertig=True, fehler=True, laeuft=True)])]))
         ende = time.time() + 3
         while len(m.protokoll) < 3 and time.time() < ende:
            time.sleep(0.02)
      self.assertEqual(sorted(x[0] for x in m.protokoll), [11, 12, 13])


class WarteAuf(unittest.TestCase):
   """Nr. 10: Rückleseschleife wartet zwischen den Versuchen. / read-back loop pauses between attempts."""

   def test_pause(self):
      from pyalc7t import alckanal
      werte = iter([0, 0, 1])
      t0 = time.monotonic()
      alckanal.cls_kanal._warte_auf(types.SimpleNamespace(kanalnummer=1), lambda k: next(werte), 1)
      self.assertGreaterEqual(time.monotonic() - t0, 0.18)


class Rs232(unittest.TestCase):
   """Nr. 11: Fehlermeldung nennt den Port. / error message names the port."""

   def test_port_in_meldung(self):
      from pyalc7t.alcrs232 import cls_rs232, Rs232Error
      port = os.path.join(os.environ["HOME"], "gibt-es-nicht-092")
      with self.assertRaises(Rs232Error) as e:
         cls_rs232(port).open()
      self.assertIn(port, str(e.exception.value))


class AkkuDb(unittest.TestCase):
   """Nr. 12: messung_zuordnen legt die Kopie im Arbeitsordner aus der Einstellung ab. / copy goes to the set folder."""

   def test_ordner(self):
      import datetime
      from pyalc7t import akkudb
      from pyalc7t.alcconfig import ALCCONFIG
      arbeit = os.path.join(os.environ["HOME"], "arbeit092")
      os.makedirs(arbeit, exist_ok=True)
      quelle = os.path.join(arbeit, "0_kanal1.amw")
      with open(quelle, "w") as f:
         f.write("# leer\n")
      alt = ALCCONFIG.get("pyalc7t", "workdir", "")
      ALCCONFIG.put("pyalc7t", "workdir", arbeit)
      d = dict(start=datetime.datetime(2026, 12, 1, 10, 0), dauer=3600, kanal=1, programm="Laden", geraet=1,
               pfad=quelle, ergebnis="ok", geladen=1.0, entladen=0.0, umax=1.5, umin=1.2, dp=0, cnenn=2.0)
      try:
         akkudb.messung_zuordnen(d, "Z92")
      finally:
         ALCCONFIG.put("pyalc7t", "workdir", alt)
      self.assertTrue(os.path.isdir(os.path.join(arbeit, "Akkus", "Z92")))


class Emulator(unittest.TestCase):
   """Nr. 15: ETX vor dem ersten STX wirft nicht mehr. / ETX before the first STX no longer raises."""

   def test_etx_vorweg(self):
      from pyalc7t import emulator as E
      emu = types.SimpleNamespace(antwort=lambda d: b"\x02OK\x03")
      f = E.FakeSeriell(emu)
      f.write(bytes([E.ETX, 0x41, E.STX, 0x76]))     # ETX vorweg, Rahmen noch offen / ETX first, frame open
      f.write(bytes([0x41, E.ETX]))
      self.assertEqual(bytes(f.aus), b"\x02OK\x03")
      self.assertEqual(bytes(f.ein), b"")


class Auswertung(unittest.TestCase):
   """Nr. 16: gleichzeitiges Speichern verliert keine Vorlage. / concurrent saves lose no preset."""

   def test_gleichzeitig(self):
      from pyalc7t import auswertung as A
      th = [threading.Thread(target=A.vorlage_speichern, args=("V%d" % i, {})) for i in range(12)]
      [t.start() for t in th]; [t.join() for t in th]
      v = A.vorlagen()
      self.assertTrue(all("V%d" % i in v for i in range(12)), sorted(v))
      for i in range(12):
         A.vorlage_loeschen("V%d" % i)


class IsiTw(unittest.TestCase):
   """Nr. 17: tw() maskiert Steuerzeichen (gültiges TOML). / tw() escapes control characters (valid TOML)."""

   def test_tw(self):
      import tomllib
      with open(os.path.join(WURZEL, "werkzeuge", "isi_erzeugen.py"), encoding="utf-8") as f:
         quelle = f.read()
      fn = next(n for n in ast.parse(quelle).body if isinstance(n, ast.FunctionDef) and n.name == "tw")
      ns = {}
      exec(compile(ast.Module(body=[fn], type_ignores=[]), "isi_tw", "exec"), ns)
      text = 'a"b\\c\nzwei\tdrei\x01'
      self.assertEqual(tomllib.loads("x = " + ns["tw"](text))["x"], text)


class Treiber(unittest.TestCase):
   """Nr. 18: unbekannter Schlüssel → erstes Modell, aber mit Warnung. / unknown key → first model with a warning."""

   def test_warnung(self):
      import io
      from pyalc7t import treiber
      puffer = io.StringIO()
      with mock.patch.object(sys, "stderr", puffer):
         m = treiber.modell("gibt-es-nicht-092")
      self.assertIs(m, treiber.modelle()[0])
      self.assertIn("unbekannt", puffer.getvalue())


class Freischaltung(unittest.TestCase):
   """Nr. 20: entziehen schreibt über _speichern. / entziehen writes via _speichern."""

   def test_entziehen(self):
      from pyalc7t import freischaltung as F
      with mock.patch.object(F, "_speichern", wraps=F._speichern) as sp:
         os.makedirs(os.path.dirname(F._datei()), exist_ok=True)
         with open(F._datei(), "w", encoding="utf-8") as f:
            json.dump({F._schluessel("m", "S1", "a"): {"x": 1}}, f)
         F.entziehen("m", "S1", "a")
      self.assertEqual(sp.call_count, 1)
      self.assertEqual(F._laden(), {})


class Restzeit(unittest.TestCase):
   """Nr. 21: NiCd bei 1 C 1,20 (vorsichtiger), NiMH unverändert. / NiCd 1.20 at 1 C, NiMH unchanged."""

   def test_ladefaktor(self):
      from pyalc7t import restzeit as R
      self.assertEqual(R.ladefaktor("nicd", 1.0), 1.20)
      self.assertEqual(R.ladefaktor("nimh", 1.0), 1.15)
      self.assertEqual(R.ladefaktor("nicd", 0.1), 1.40)


if __name__ == "__main__":
   unittest.main()
