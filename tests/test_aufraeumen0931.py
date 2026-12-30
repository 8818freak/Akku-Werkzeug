# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1 (Aufräumversion): Tests zu den Sichtungs-Befunden.
#   1. Zentrales Protokoll (protokoll.py): Datei im angegebenen Ordner, im Testlauf keine echte Datei, Wiederholungen
#      gedrosselt.
#   2. Die fünf Fehler: Vorgang geht nicht still verloren (akkudb.vorgang_eintragen + Nachtrag); Sicherung vor dem
#      Datenbankumbau mißlingt → (29.12.) Umbau in einer Transaktion, zweiter Sicherungsort, Rückfrage in der App bzw.
#      transaktionsgeschützter Umbau im Dienst, Sperre höchstens eine Minute; Protokollort des Pi; Pi-Dienst verbindet nach „Verbindung verloren“ nicht
#      mehr ohne Pause neu; Einstellungsdatei atomar geschrieben; einrichtung._belegt nimmt bei Fehlern „belegt“ an.
#   4. API mit ?lang=en: verschachtelte Felder (etikett.grund, druck.meldung) und die bisher deutschen Meldungen.
#   5. Kosmetik: Kachel ohne „– ·“, Lotse „Fill up“, Kurvenlegende kürzt sich.
#   6. Einfach-Seite: Plan-Konflikt (409 code plan_konflikt) mit Rückfrage und plan_konflikt_bestaetigt.
# Eigenes HOME (Scratch), nichts wirkt nach außen (PYALC7T_TEST=1).
# 0.9.3.1 (clean-up release): tests for the review findings (log, five fixes, API English, cosmetics, simple page).
import json, logging, os, sys, tempfile, threading, time, types, unittest, unittest.mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from pyalc7t.alccore import *


# ------------------------------------------------------------------------------------------------ 1. Protokoll
class Protokoll(unittest.TestCase):

   def tearDown(self):
      from pyalc7t import protokoll as P
      P.einrichten(erzwingen=True)           # wieder ohne Datei (Testlauf) / back to no file (test run)

   def test_datei_im_ordner(self):
      from pyalc7t import protokoll as P
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      pfad = P.einrichten("dienst", ordner=d, erzwingen=True)
      self.assertEqual(pfad, os.path.join(d, "Akku-Werkzeug-Dienst.log"))
      logging.getLogger("pyalc7t.akkudb").warning("Probe %s", 42)
      try:
         raise ValueError("kaputt")
      except ValueError:
         logging.getLogger("pyalc7t.lotse").exception("mit Stapel")
      logging.getLogger("pyalc7t.zustand").debug("leise")            # Stufe INFO / level INFO
      for h in logging.getLogger("pyalc7t").handlers:
         h.flush()
      with open(pfad, encoding="utf-8") as f:
         inhalt = f.read()
      self.assertIn("pyalc7t.akkudb: Probe 42", inhalt)
      self.assertIn("ValueError: kaputt", inhalt)
      self.assertNotIn("leise", inhalt)

   def test_testlauf_ohne_echte_datei(self):
      from pyalc7t import protokoll as P, plattform
      self.assertTrue(plattform.testlauf())
      self.assertIsNone(P.einrichten("programm", erzwingen=True))
      self.assertIsNone(P.pfad())
      self.assertFalse(os.path.exists(os.path.join(plattform.log_ordner(), "Akku-Werkzeug.log")))

   def test_groesse_begrenzt(self):
      from pyalc7t import protokoll as P
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      P.einrichten("programm", ordner=d, groesse=2000, anzahl=2, erzwingen=True)
      lg = logging.getLogger("pyalc7t.probe")
      for i in range(400):
         lg.info("Zeile %d %s", i, "x" * 40)
      namen = sorted(os.listdir(d))
      self.assertEqual(namen, ["Akku-Werkzeug.log", "Akku-Werkzeug.log.1", "Akku-Werkzeug.log.2"])
      self.assertTrue(all(os.path.getsize(os.path.join(d, n)) < 2500 for n in namen))

   def test_wiederholungen_gedrosselt(self):
      from pyalc7t import protokoll as P
      uhr = [100.0]
      f = P.Wiederholfilter(60, uhr=lambda: uhr[0])
      rec = lambda: logging.LogRecord("pyalc7t.x", logging.WARNING, "x.py", 7, "Fehler %s", ("A",), None)
      self.assertTrue(f.filter(rec()))
      self.assertFalse(f.filter(rec()))
      self.assertFalse(f.filter(rec()))
      uhr[0] += 61
      r = rec()
      self.assertTrue(f.filter(r))
      self.assertIn("2× unterdrückt", r.getMessage())
      d = P.Drossel(60, uhr=lambda: uhr[0])
      self.assertTrue(d.erlaubt("a")); self.assertFalse(d.erlaubt("a")); self.assertTrue(d.erlaubt("b"))
      self.assertEqual(d.wiederholungen("a"), 1)



# ------------------------------------------------------------------- 2b. Datenbankumbau ohne Dauer-Sperre (29.12.)
class Umbau(unittest.TestCase):
   """Umbau in EINER Transaktion, zweiter Sicherungsort, Rückfrage bzw. Dienstweg, Sperre höchstens eine Minute.
   upgrade in ONE transaction, second backup place, question or service path, block for one minute at most."""
   NEU = {"logbuch": {"geraet": "INTEGER DEFAULT 1", "neu0931a": "TEXT"},
          "vorgaenge": {"geraet": "INTEGER DEFAULT 1", "energie_wh": "REAL", "energie_entl_wh": "REAL",
                        "temp_max": "REAL", "neu0931b": "REAL"}}

   def setUp(self):
      from pyalc7t import akkudb as A, plattform
      self.alt = A.DBPFAD
      A.DBPFAD = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "umbau0931.sqlite")
      self.leeren()
      A.db().close()                              # alte Fassung anlegen / create the old version
      self.leeren()
      del plattform.TEST_AUSGANG[:]

   def tearDown(self):
      from pyalc7t import akkudb as A
      A.DBPFAD = self.alt
      self.leeren()

   def leeren(self):
      from pyalc7t import akkudb as A
      for m in (A._GEPRUEFT, A._SCHEMA_OK, A._UMBAU_SPERRE, A._UMBAU_GEMELDET, A._UMBAU_VERWEIGERT,
                A._RUECKFRAGE_OFFEN, A._ABGEGLICHEN):
         m.clear()

   def spalten(self, tabelle):
      from pyalc7t import akkudb as A
      c = A.sqlite3.connect(A.DBPFAD)
      try:
         return {r[1] for r in c.execute("PRAGMA table_info(%s)" % tabelle)}
      finally:
         c.close()

   def mitteilungen(self):
      from pyalc7t import plattform
      return [x for x in plattform.TEST_AUSGANG if x[0] == "mitteilung"]

   def test_anweisungen_ganz(self):
      from pyalc7t import akkudb as A
      t = A._anweisungen(A._AUSLOESER)
      self.assertEqual(len(t), 3)
      self.assertTrue(all(x.startswith("CREATE TRIGGER") and x.endswith("END;") for x in t))
      self.assertTrue(all(A.sqlite3.complete_statement(x) for x in A._anweisungen(A._TABELLEN)))

   def test_rollback_bei_fehler_mittendrin(self):
      """Erste neue Spalte angelegt, zweite scheitert (Platte voll) → alles zurück, Meldung mit Grund + Rat, Sperre
      eine Minute, danach gelingt der Umbau. / first column added, second fails → all rolled back, one-minute block."""
      from pyalc7t import akkudb as A, sicherung
      echt, aufrufe = A._spalten, []

      def kaputt(c, tabelle, sp):
         aufrufe.append(tabelle)
         echt(c, tabelle, sp)
         if tabelle == "vorgaenge":
            raise A.sqlite3.OperationalError("database or disk is full")
      with unittest.mock.patch.dict(A._SPALTEN, self.NEU), \
            unittest.mock.patch.object(sicherung, "vor_migration", lambda f: "/x/sicherung.sqlite"), \
            unittest.mock.patch.object(A, "_spalten", kaputt), self.assertLogs("pyalc7t.akkudb", "ERROR") as lg:
         with self.assertRaises(A.UmbauGesperrt) as e:
            A.db()
         self.assertIn("vorgaenge", aufrufe)
         self.assertNotIn("neu0931a", self.spalten("logbuch"))        # zurückgenommen / rolled back
         self.assertNotIn("neu0931b", self.spalten("vorgaenge"))
         self.assertIn("database or disk is full", str(e.exception))
         self.assertIn("Platz schaffen", str(e.exception))
         self.assertTrue(any("zurückgenommen" in x for x in lg.output))
         n = len(aufrufe)
         with self.assertRaises(A.UmbauGesperrt):                     # gesperrt, kein Versuch / blocked, no attempt
            A.db()
         self.assertEqual(len(aufrufe), n)
      self.assertEqual(len(self.mitteilungen()), 1, self.mitteilungen())
      # eine Minute später gelingt der Umbau / one minute later the upgrade succeeds
      zeit, text = A._UMBAU_SPERRE[A.DBPFAD]
      A._UMBAU_SPERRE[A.DBPFAD] = (zeit - A.SPERRE_S - 1, text)
      with unittest.mock.patch.dict(A._SPALTEN, self.NEU), \
            unittest.mock.patch.object(sicherung, "vor_migration", lambda f: "/x/sicherung.sqlite"):
         c = A.db()
         c.close()
      self.assertIn("neu0931a", self.spalten("logbuch"))
      self.assertIn("neu0931b", self.spalten("vorgaenge"))
      self.assertNotIn(A.DBPFAD, A._UMBAU_SPERRE)

   def test_umbau_tun(self):
      from pyalc7t import akkudb as A
      E = A.sqlite3.OperationalError
      self.assertEqual(A._umbau_tun(E("database is locked")), "aufr0931.umbau_tun_belegt")
      self.assertEqual(A._umbau_tun(E("attempt to write a readonly database")), "aufr0931.umbau_tun_schreibschutz")
      self.assertEqual(A._umbau_tun(E("disk I/O error")), "aufr0931.umbau_tun_sonst")

   def test_zweiter_sicherungsort(self):
      """Erster Ort ohne Platz (nicht versucht), zweiter nicht beschreibbar, dritter (Ersatz) gelingt + Mitteilung.
      first place lacks space (not tried), second unwritable, third (fallback) works + notification."""
      from pyalc7t import sicherung
      basis = tempfile.mkdtemp(dir=os.environ["HOME"])
      voll, gut = os.path.join(basis, "voll"), os.path.join(basis, "gut")
      os.makedirs(voll)
      datei = os.path.join(basis, "datei")
      open(datei, "w").close()
      kaputt = os.path.join(datei, "unmoeglich")                   # unter einer Datei / below a file
      echt = sicherung.shutil.disk_usage

      def platz(p):
         if os.path.realpath(p).startswith(os.path.realpath(voll)):
            return types.SimpleNamespace(total=1, used=1, free=0)
         return echt(p)
      with unittest.mock.patch.object(sicherung, "_migrations_orte", lambda: [(voll, False), (kaputt, False),
                                                                             (gut, True)]), \
            unittest.mock.patch.object(sicherung.shutil, "disk_usage", platz), \
            self.assertLogs("pyalc7t.sicherung", "WARNING") as lg:
         p = sicherung.vor_migration(["logbuch.neu"])
      self.assertEqual(os.path.dirname(p), gut)
      self.assertTrue(os.path.exists(p) and os.path.exists(p + ".txt"))
      self.assertEqual(os.listdir(voll), [])
      self.assertTrue(any("zu wenig Platz" in x for x in lg.output))
      self.assertTrue(any("ersatzweise" in x[2] for x in self.mitteilungen()), self.mitteilungen())
      # Ersatzorte: Protokoll- und Temp-Ordner kommen zuletzt / fallback places come last
      orte = sicherung._migrations_orte()
      self.assertEqual([e for _, e in orte][-2:], [True, True])
      self.assertTrue(orte[-1][0].startswith(tempfile.gettempdir()))

   def test_dienstweg_ohne_rueckfrage(self):
      """Keine Sicherung möglich, keine Rückfrage (Testlauf/Dienst) → transaktionsgeschützt umbauen und melden.
      no backup possible, no question (test/service) → upgrade protected by the transaction and report."""
      from pyalc7t import akkudb as A, sicherung
      self.assertIsNone(A._umbau_rueckfrage(A.DBPFAD, ["x"]))       # Testlauf → keine Rückfrage / no question
      with unittest.mock.patch.dict(A._SPALTEN, self.NEU), \
            unittest.mock.patch.object(sicherung, "vor_migration", lambda f: None), \
            self.assertLogs("pyalc7t.akkudb", "ERROR") as lg:
         A.db().close()
         A.db().close()
      self.assertIn("neu0931b", self.spalten("vorgaenge"))
      self.assertTrue(any("KEINE Sicherung" in x for x in lg.output))
      m = self.mitteilungen()
      self.assertEqual(len(m), 1, m)
      self.assertIn("ohne Sicherung umgebaut", m[0][1])

   def test_rueckfrage_nur_im_hauptthread(self):
      from pyalc7t import akkudb as A, plattform
      erg = []
      with unittest.mock.patch.object(plattform, "testlauf", lambda: False), \
            unittest.mock.patch.dict(os.environ, {"AKKUWERKZEUG_OHNE_QT": "0"}):
         t = threading.Thread(target=lambda: erg.append(A._umbau_rueckfrage(A.DBPFAD, ["x"])))
         t.start(); t.join(10)
      self.assertEqual(erg, [None])
      with unittest.mock.patch.dict(os.environ, {"AKKUWERKZEUG_OHNE_QT": "1"}):
         self.assertIsNone(A._umbau_rueckfrage(A.DBPFAD, ["x"]))

   def test_rueckfrage_nein_dann_nicht_benutzt(self):
      from pyalc7t import akkudb as A, sicherung
      waehrend = []

      def nein(pfad, fehlt):
         with self.assertRaises(A.UmbauGesperrt) as e:            # Rückfrage offen → kein Zugriff / no access
            A.db()
         waehrend.append(str(e.exception))
         return False
      with unittest.mock.patch.dict(A._SPALTEN, self.NEU), \
            unittest.mock.patch.object(sicherung, "vor_migration", lambda f: None), \
            unittest.mock.patch.object(A, "_umbau_rueckfrage", nein), self.assertLogs("pyalc7t.akkudb", "ERROR"):
         with self.assertRaises(A.UmbauGesperrt):
            A.db()
         with self.assertRaises(A.UmbauGesperrt) as e:
            A.db()
      self.assertIn("wartet", waehrend[0])
      self.assertIn("nicht benutzt", str(e.exception))
      self.assertNotIn("neu0931b", self.spalten("vorgaenge"))

   def test_rueckfrage_ja_baut_um(self):
      from pyalc7t import akkudb as A, sicherung
      with unittest.mock.patch.dict(A._SPALTEN, self.NEU), \
            unittest.mock.patch.object(sicherung, "vor_migration", lambda f: None), \
            unittest.mock.patch.object(A, "_umbau_rueckfrage", lambda p, f: True):
         A.db().close()
      self.assertIn("neu0931a", self.spalten("logbuch"))
      self.assertEqual(self.mitteilungen(), [])

   def test_sicherung_ohne_qt_importierbar(self):
      """Pi-Dienst ohne PySide6: sicherung muß importierbar sein (sonst scheitert jede Sicherung vor dem Umbau).
      Pi service without PySide6: sicherung must be importable."""
      import subprocess
      src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
      code = ("import sys; sys.modules['PySide6'] = None; sys.path.insert(0, %r); "
              "from pyalc7t import sicherung; print('ok', sicherung.vor_migration.__name__)" % src)
      env = dict(os.environ, AKKUWERKZEUG_OHNE_QT="1")
      r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
      self.assertIn("ok vor_migration", r.stdout, r.stderr)


# ----------------------------------------------------------------------- 1b. Protokollort per Umgebungsvariable
class ProtokollOrt(unittest.TestCase):

   def test_pi_folgt_umgebungsvariable(self):
      from pyalc7t import plattform
      basis = tempfile.mkdtemp(dir=os.environ["HOME"])
      ziel = os.path.join(basis, "usb", "protokoll")
      with unittest.mock.patch.object(plattform, "ist_mac", lambda: False), \
            unittest.mock.patch.object(plattform, "ist_windows", lambda: False), \
            unittest.mock.patch.dict(os.environ, {"AKKUWERKZEUG_PROTOKOLL_ORDNER": ziel,
                                                  "XDG_STATE_HOME": os.path.join(basis, "zustand")}):
         self.assertEqual(plattform.log_ordner(), ziel)
         self.assertTrue(os.path.isdir(ziel))
         # nicht anlegbar → bisheriger Ort / cannot be created → previous place
         datei = os.path.join(basis, "datei")
         open(datei, "w").close()
         os.environ["AKKUWERKZEUG_PROTOKOLL_ORDNER"] = os.path.join(datei, "x")
         self.assertEqual(plattform.log_ordner(), os.path.join(basis, "zustand", plattform.PROGNAME))
         del os.environ["AKKUWERKZEUG_PROTOKOLL_ORDNER"]
         self.assertEqual(plattform.log_ordner(), os.path.join(basis, "zustand", plattform.PROGNAME))

   def test_mac_unveraendert(self):
      from pyalc7t import plattform
      with unittest.mock.patch.object(plattform, "ist_mac", lambda: True), \
            unittest.mock.patch.dict(os.environ, {"AKKUWERKZEUG_PROTOKOLL_ORDNER": "/nirgends"}):
         self.assertEqual(plattform.log_ordner(), os.path.expanduser("~/Library/Logs"))

   def test_dienst_schalter_setzt_ort(self):
      """Wrapper akkuwerkzeug-dienst: USB → Ablage, SD-Schonung → RAM, alles aus → SD (--orte, Attrappen).
      wrapper: USB → storage, SD protection → RAM, all off → SD."""
      import subprocess
      w = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pi", "deb", "paket", "usr", "bin",
                       "akkuwerkzeug-dienst")
      basis = tempfile.mkdtemp(dir=os.environ["HOME"])
      ram = os.path.join(basis, "ram")
      os.makedirs(ram)

      def ort(konf, eingehaengt):
         with open(os.path.join(basis, "pi.conf"), "w") as f:
            f.write(konf)
         env = {k: v for k, v in os.environ.items() if k not in ("AKKUWERKZEUG_PROTOKOLL_ORDNER", "XDG_DATA_HOME")}
         env.update(AKKUWERKZEUG_PI_CONF=os.path.join(basis, "pi.conf"), AKKUWERKZEUG_BASIS=os.path.join(basis, "b"),
                    AKKUWERKZEUG_RAM=ram, AKKUWERKZEUG_TEST_EINGEHAENGT=eingehaengt,
                    XDG_STATE_HOME=os.path.join(basis, "z"))
         r = subprocess.run(["sh", w, "--orte"], env=env, capture_output=True, text=True, timeout=30)
         return dict(z.split("=", 1) for z in r.stdout.split()).get("protokoll")
      self.assertEqual(ort("ABLAGE=sd\nSD_SCHONEN=aus\n", "0"), os.path.join(basis, "z", "pyalc7t"))
      self.assertEqual(ort("ABLAGE=usb\n", "1"), os.path.join(basis, "b", "ablage", "protokoll"))
      self.assertEqual(ort("ABLAGE=sd\nSD_SCHONEN=an\n", "0"), os.path.join(ram, "protokoll"))
      self.assertEqual(ort("ABLAGE=usb\nSD_SCHONEN=an\n", "0"), os.path.join(ram, "protokoll"))

# ------------------------------------------------------------------------------------------------ 2. Fehler
class Datenbank(unittest.TestCase):

   @classmethod
   def setUpClass(cls):
      from pyalc7t import akkudb as A
      cls.alt = A.DBPFAD
      A.DBPFAD = os.path.join(os.environ["HOME"], "aufraeumen0931.sqlite")
      for p in (A.DBPFAD, A.vorgang_nachtrag_pfad()):
         if os.path.exists(p):
            os.remove(p)
      A._GEPRUEFT.clear()
      A.db().close()

   @classmethod
   def tearDownClass(cls):
      from pyalc7t import akkudb as A
      A.DBPFAD = cls.alt
      A._GEPRUEFT.clear()

   def setUp(self):
      from pyalc7t import plattform
      del plattform.TEST_AUSGANG[:]

   def zeile(self, nr):
      return (nr, 1, "Laden", "2026-12-29 10:00", "2026-12-29 11:00", 1.0, 0.0, 1.45, 1.2, 0.0, "fertig", "", 1,
              None, None, None)

   def anzahl(self, nr):
      from pyalc7t import akkudb as A
      with A.db() as c:
         return c.execute("SELECT COUNT(*) FROM vorgaenge WHERE nummer=?", (nr,)).fetchone()[0]

   def test_vorgang_nicht_verloren(self):
      from pyalc7t import akkudb as A, plattform
      echt = A.db

      def kaputt():
         raise A.sqlite3.OperationalError("database is locked")
      with unittest.mock.patch.object(A, "db", kaputt), self.assertLogs("pyalc7t.akkudb", "ERROR") as lg:
         self.assertFalse(A.vorgang_eintragen(self.zeile("V1"), pause=0))
      self.assertTrue(any("nicht in der Datenbank" in x for x in lg.output))
      self.assertTrue(os.path.exists(A.vorgang_nachtrag_pfad()))
      self.assertTrue(any(x[0] == "mitteilung" and "V1" in x[2] for x in plattform.TEST_AUSGANG), plattform.TEST_AUSGANG)
      self.assertEqual(self.anzahl("V1"), 0)
      # nächster gelungener Eintrag trägt nach / the next successful insert adds the queued row
      self.assertIs(A.db, echt)
      self.assertTrue(A.vorgang_eintragen(self.zeile("V2"), pause=0))
      self.assertEqual((self.anzahl("V1"), self.anzahl("V2")), (1, 1))
      self.assertFalse(os.path.exists(A.vorgang_nachtrag_pfad()))

   def test_zweiter_versuch_gelingt(self):
      from pyalc7t import akkudb as A
      echt, n = A.db, [0]

      def einmal_kaputt():
         n[0] += 1
         if n[0] == 1:
            raise A.sqlite3.OperationalError("database is locked")
         return echt()
      with unittest.mock.patch.object(A, "db", einmal_kaputt):
         self.assertTrue(A.vorgang_eintragen(self.zeile("V3"), pause=0))
      self.assertEqual(self.anzahl("V3"), 1)
      self.assertFalse(os.path.exists(A.vorgang_nachtrag_pfad()))

   def test_logbuch_fehler_protokolliert(self):
      from pyalc7t import akkudb as A

      def kaputt():
         raise A.sqlite3.OperationalError("disk I/O error")
      with unittest.mock.patch.object(A, "db", kaputt), self.assertLogs("pyalc7t.akkudb", "ERROR") as lg:
         A.ereignis("L1", 1, "info", "Probe")
      self.assertIn("Logbucheintrag Akku L1", lg.output[0])


class DienstSchleife(unittest.TestCase):

   def test_lesefehler_mit_pause_und_gedrosselt(self):
      """Verbinden gelingt, jedes Lesen scheitert: höchstens ein paar Verbindungsversuche je Sekunde, Meldung einmal.
      connecting works, every read fails: only a few connection attempts per second, the message once."""
      from pyalc7t import dienst as D
      meld, verb = [], [0]
      co = types.SimpleNamespace(verbinden=lambda: {"kennung": "X", "kanaele": 1}, b=types.SimpleNamespace(
         kann=lambda f: False, kanaele=1), close=lambda: None)

      def oeffnen(modell, port):
         verb[0] += 1
         return co
      f = D.Geraetefaden(1, {"name": "G", "modell": "alc7000", "port": "x"},
                         {"intervall_s": 0.05, "ordner": os.environ["HOME"]}, meld.append, oeffnen)
      f._merken = lambda: None

      def lesen(k):
         raise OSError("Lesefehler")
      f._kanal_lesen = lesen
      f.start()
      time.sleep(1.2)
      f.lauf = False
      f.join(5)
      self.assertFalse(f.is_alive())
      self.assertEqual(verb[0], 1, "vor 0.9.3.1 hunderte Versuche / hundreds of attempts before 0.9.3.1")
      self.assertEqual(len([m for m in meld if "Verbindung verloren" in m]), 1, meld)

   def test_wartezeit_zurueck_erst_nach_gelungener_runde(self):
      from pyalc7t import dienst as D
      import inspect
      q = inspect.getsource(D.Geraetefaden.run)
      self.assertLess(q.index("self._pause(warten)"), q.index("warten = 2                    # Leserunde gelungen"))
      self.assertEqual(q.count("warten = 2"), 2)        # Anfang + nach der Leserunde / start + after the round


class Einstellungsdatei(unittest.TestCase):

   def neu(self):
      from pyalc7t.userconfig import cls_userconfig
      u = cls_userconfig("pyalc7t_test0931", "pyalc7t_test0931", "1.0", "")
      return u

   def test_atomar(self):
      from pyalc7t.userconfig import ConfigError
      u = self.neu()
      u.read({"a": 1})
      u.write({"a": 2})
      pfad = u.__configfile__

      def lesen():
         with open(pfad) as f:
            return json.load(f)
      self.assertEqual(lesen(), {"a": 2})
      self.assertFalse(os.path.exists(pfad + ".tmp"))
      # nicht umwandelbar → Fehler, alte Datei bleibt / not convertible → error, old file stays
      with self.assertRaises(ConfigError) as e:
         u.write({"a": object()})
      self.assertEqual(str(e.exception.msg), "Kann Konfiguration nicht in JSON umwandeln")
      self.assertEqual(lesen(), {"a": 2})
      # Ersetzen scheitert → Fehler, alte Datei bleibt, keine .tmp / replace fails → old file stays, no .tmp
      with unittest.mock.patch("os.replace", side_effect=OSError(28, "No space left on device")):
         with self.assertRaises(ConfigError):
            u.write({"a": 3})
      self.assertEqual(lesen(), {"a": 2})
      self.assertFalse(os.path.exists(pfad + ".tmp"))


class Belegt(unittest.TestCase):

   def test_fehler_gilt_als_belegt(self):
      from pyalc7t import einrichtung as EI
      e = EI.Einrichtung.__new__(EI.Einrichtung)

      def kaputt():
         raise RuntimeError("Zustand nicht lesbar")
      e.belegt = kaputt
      with self.assertLogs("pyalc7t.einrichtung", "ERROR"):
         self.assertEqual(e._belegt(), ["?"])
      e.belegt = lambda: []
      self.assertEqual(e._belegt(), [])
      e.belegt = None
      self.assertEqual(e._belegt(), [])


# ------------------------------------------------------------------------------------------------ 4. API englisch
TOKEN = "testtoken-aufraeumen0931-abc"


class ApiEnglisch(unittest.TestCase):

   def test_verschachtelt(self):
      from pyalc7t import api_texte as AT, akku_anlegen as AN
      d = dict(ok=True, meldung="Akku 5 angelegt", etikett=AN.etikett_info(True, False),
               druck=dict(ok=False, meldung="Recht „Etiketten drucken“ fehlt"))
      e = AT.antwort_en(d)
      self.assertEqual(e["etikett"]["grund"],
                       "Printing via the interface is switched off (Interfaces → HTTP: “Allow printing”)")
      self.assertEqual(e["druck"]["meldung"], "Permission “print labels” missing")   # 0.9.3.1: Begriff Recht = permission
      self.assertEqual(set(e), set(d))
      self.assertEqual(set(e["etikett"]), set(d["etikett"]))
      self.assertTrue(d["etikett"]["grund"].startswith("Drucken über"))       # Original unverändert / unchanged

   def test_meldungen(self):
      from pyalc7t import api_texte as AT, kopplung, texte as T
      self.assertEqual(AT.en(T.KText("aufr0931.api_typ_angelegt")), "Battery type created")
      self.assertEqual(AT.en("Akkutyp angelegt"), "Battery type created")
      self.assertEqual(AT.en(str(T.KText("aufr0931.api_gekoppelt_als", benutzer="max"))), "Paired as user “max”")
      ok, grund = kopplung.verfuegbar({"an": False})
      self.assertEqual(str(grund), "Die HTTP-Schnittstelle ist aus (Schnittstellen → HTTP / Webseite).")
      self.assertEqual(AT.en(grund), "The HTTP interface is off (Interfaces → HTTP / web page).")
      ok, grund = kopplung.verfuegbar({"an": True})
      self.assertTrue(AT.en(grund).startswith("“Also reachable from the home network” is off"))
      for k in ("api_stoppen_fehlgeschlagen", "api_neue_ca", "api_neues_zertifikat", "api_recht_akkus",
                "api_kopplung_hinweis", "kopplung_code_unbekannt"):
         de = str(T.KText("aufr0931." + k))
         self.assertNotEqual(AT.en(de), de, k)

   def test_auswahl_ueber_http(self):
      from PySide6 import QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import httpdienst as H, zustand as Z
      import urllib.request
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=False, drucken=False, akkus=True))
      srv.starten(); self.addCleanup(srv.stoppen)
      r = urllib.request.Request("http://127.0.0.1:%d/api/v1/akkus/auswahl?lang=en" % srv.port())
      r.add_header("Authorization", "Bearer " + TOKEN)
      with urllib.request.urlopen(r, timeout=15) as a:
         d = json.loads(a.read())
      self.assertIn("Printing via the interface is switched off", d["etikett"]["grund"])


# ------------------------------------------------------------------------------------------------ 5. Kosmetik
class Kosmetik(unittest.TestCase):

   def test_kachel_ohne_namen(self):
      from pyalc7t import akkudb as A
      alt = A.DBPFAD
      A.DBPFAD = os.path.join(os.environ["HOME"], "kosmetik0931.sqlite")
      self.addCleanup(setattr, A, "DBPFAD", alt)
      A._GEPRUEFT.clear()
      with A.db() as c:
         v = c.execute("INSERT INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl) VALUES('NiMH AA K',3,1,2.0,0.5,0.2)"
                       ).lastrowid
         c.execute("INSERT OR REPLACE INTO akkus(nummer,vorlage_id,datum,bezeichnung) VALUES('K1',?,'2026-12-29','')", (v,))
         c.execute("INSERT OR REPLACE INTO akkus(nummer,vorlage_id,datum,bezeichnung) VALUES('K2',?,'2026-12-29','Rot')",
                   (v,))
      A._cache.clear()
      self.assertEqual(A.kachel_info("K1")["bezeichnung"], "NiMH AA K")
      self.assertEqual(A.kachel_info("K2")["bezeichnung"], "Rot · NiMH AA K")

   def test_lotse_fill_up(self):
      from pyalc7t import lotse as L, texte as T
      self.assertEqual(L.ZWECKE["voll"][1], T.t("app_lotse.voll_machen", "en"))

   def test_legende_schmal(self):
      from PySide6 import QtWidgets, QtGui
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import kachel
      k = kachel.MiniKurve()
      k.setze([(i * 60.0, 1.2 + i * 0.001, 0.5) for i in range(50)])
      gezeichnet = []
      echt = QtGui.QPainter.drawText

      def merken(self_, *a):
         gezeichnet.append(a[-1])
         return echt(self_, *a)
      for breite in (420, 170):
         del gezeichnet[:]
         k.resize(breite, 112)
         bild = QtGui.QPixmap(breite, 112)
         with unittest.mock.patch.object(QtGui.QPainter, "drawText", merken):
            k.render(bild)
         if breite == 420:
            self.assertIn(kachel._u("Spannung (links)"), gezeichnet)
         else:
            self.assertNotIn(kachel._u("Spannung (links)"), gezeichnet)


# ------------------------------------------------------------------------------------------------ 6. Einfach-Seite
from test_api0931 import Basis as _Basis, kanal as _kanal, setze as _setze, geraet as _geraet, PLAN64 as _PLAN64, \
   plaene_setzen as _plaene_setzen


class EinfachPlanKonflikt(_Basis):

   def test_einfach_start_fragt_und_startet_nach_bestaetigung(self):
      from pyalc7t import lotse_quelle as LQ
      kan = {k: _kanal(k) for k in (1, 2, 3, 4)}
      _setze(kan[3], False, AKSTAT_AKKU_ANG)
      g = _geraet(kan)
      ablauf = self.programm_patchen()
      _plaene_setzen([dict(_PLAN64, kanal=3)])
      q = LQ.AppQuelle(types.SimpleNamespace(geraete=[g]), lambda fn: fn())
      srv = self.server(q)
      auftrag = dict(akku="A65", geraet="g1", kanal=3)
      code, d = self.post(srv, "einfach/start", auftrag)
      self.assertEqual(code, 409, d)
      self.assertEqual(d["code"], "plan_konflikt")
      self.assertIn("Trotzdem starten?", d["rueckfrage"])
      self.assertEqual(ablauf, [])
      code, d = self.post(srv, "einfach/start", auftrag, "?lang=en")
      self.assertEqual(code, 409)
      self.assertIn("Start anyway?", d["rueckfrage"])
      code, d = self.post(srv, "einfach/start", dict(auftrag, plan_konflikt_bestaetigt=True))
      self.assertEqual(code, 200, d)
      self.assertEqual(ablauf, [("start", 3)])

   def test_einfach_seite_fragt_nach(self):
      from pyalc7t import webseiten
      import inspect
      quelle = inspect.getsource(webseiten)
      i = quelle.index('api("einfach/start", auftrag)')
      teil = quelle[i:i + 600]
      self.assertIn('x.daten.code === "plan_konflikt"', teil)
      self.assertIn("confirm(x.daten.rueckfrage", teil)
      self.assertIn('api("einfach/start", Object.assign({}, auftrag, {plan_konflikt_bestaetigt: true}))', teil)


if __name__ == "__main__":
   unittest.main()
