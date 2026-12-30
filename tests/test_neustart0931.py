#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.3.1 (zweiter und dritter Windows-Test): Stop und sofortiger Neustart, Dateifehler.
#   1. Die Meßdatei wird nur noch im Gerätefaden angefaßt: reset_vars schließt nichts mehr; do_start,
#      kanal_programmieren und do_config_program schließen eine offene Aufzeichnung erst im Auftrag, do_stop gleich nach
#      dem bestätigten Stopp (vorher lief close_log im Bedienfaden mitten in messung() → AttributeError → alle Kanäle
#      „nicht verbunden“).
#   2. Ein Fehler EINES Kanals (Meßdatei oder Programmfehler) beendet nie die Abfrage der übrigen; Schnittstellenfehler
#      gelten weiter als Verbindungsverlust. Nach einem Dateifehler wird im Speicher weitergemessen und die Datei
#      später samt fehlender Meßwerte wieder geöffnet; der Vorgang wird auch ohne Datei gespeichert.
#   3. Archivdateien sind sekundengenau und eindeutig, nie überschrieben.
#   4. Stop → sofort Start: der Akku bleibt zugeordnet (wie bei längerem Abstand).
# Nur Emulator (Pseudo-Terminal), nie eine echte Schnittstelle; eigenes HOME im Scratch-Ordner.
# 0.9.3.1 (second and third Windows test): stop and immediate restart, file errors.
#   1. The measurement file is only touched in the device thread. 2. An error of ONE channel never ends polling of
#   the others; port errors still mean a lost connection; after a file error measuring continues in memory and the
#   file is reopened later with the missing readings; the run is stored even without a file. 3. Archive files are
#   unique to the second, never overwritten. 4. Stop → start at once: the battery stays assigned.
# Emulator only (pseudo terminal), never a real port; own HOME in the scratch folder.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import os
import sys
import tempfile
import threading
import time
import types
import unittest

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets                      # noqa: E402
from pyalc7t.alccore import *                      # noqa: E402,F401
from pyalc7t import alckanal                       # noqa: E402
from pyalc7t.alccore import KanalError, KanalDateiError   # noqa: E402

WORK = os.path.join(os.environ["HOME"], "work")


def warte(bed, frist=20.0):
   ende = time.monotonic() + frist
   while time.monotonic() < ende:
      if QtWidgets.QApplication.instance():
         QtWidgets.QApplication.processEvents()
      try:
         if bed():
            return True
      except Exception:
         pass
      time.sleep(0.02)
   return False


class Kaputt(object):
   """Datei, deren Schreiben scheitert (wie eine von außen gesperrte Datei). / file whose writing fails."""
   closed = False

   def write(self, s):
      raise PermissionError(13, "gesperrt")

   def flush(self):
      raise PermissionError(13, "gesperrt")

   def close(self):
      self.closed = True


def _kanal_stub(ordner):
   """cls_kanal ohne Oberfläche für die Datei-Logik. / cls_kanal without UI for the file logic."""
   k = alckanal.cls_kanal.__new__(alckanal.cls_kanal)
   k.kanalnummer = 3; k.schluessel = 3
   k.logfilename = os.path.join(ordner, "0_kanal3.amw")
   k.logfile = None
   k.ui = types.SimpleNamespace(meldungen=[], emit_message=lambda s: k.ui.meldungen.append(s))
   k.alc7t = types.SimpleNamespace(nr=1, name="ALC 7000", info=None, commobject=types.SimpleNamespace(
      temperaturen=lambda: None))
   k.Progr = PROG_LADEN; k.AnzZellen = 4; k.AKTyp = AKKU_TYP_NIMH; k.UNenn = 4.8; k.ILad = 0.5; k.IEntl = 0.2
   k.CNenn = 2.0
   alckanal.cls_kanal.reset_vars(k)
   k.Aufz = True
   k.DeltaTime = datetime.timedelta(seconds=10)
   k._temp_zeit = 10 ** 9                      # keine Temperaturzeile / no temperature line
   k.UMess = 5.1; k.IMess = 0.5
   return k


class A_Faden(unittest.TestCase):
   """Fund 1: keine Dateizugriffe im Bedienfaden. / finding 1: no file access in the GUI thread."""

   def test_reset_vars_fasst_keine_datei_an(self):
      datei = Kaputt()
      k = types.SimpleNamespace(Aufz=True, logfile=datei)
      k.close_log = lambda: self.fail("reset_vars darf close_log nicht aufrufen")
      alckanal.cls_kanal.reset_vars(k)
      self.assertIs(k.logfile, datei)
      self.assertFalse(datei.closed)

   def _befehl(self, name, *args):
      """Ruft einen Befehl im „Bedienfaden“ auf; der Auftrag wird nur eingesammelt. Liefert (kanal, auftrag).
      calls a command in the "GUI thread"; the job is only collected."""
      k = alckanal.cls_kanal.__new__(alckanal.cls_kanal)
      gesehen = []
      k.Aufz = True; k.logfile = Kaputt(); k.kanalnummer = 1; k._akku_nr = "7"
      k.Progr = PROG_LADEN; k.AKTyp = 1; k.AnzZellen = 4; k.CNenn = 2.0; k.ILad = 0.5; k.IEntl = 0.2
      k.alc7t = types.SimpleNamespace(commobject=types.SimpleNamespace(start_pruefen=lambda kk: ""))
      k._schreibsperre_grund = lambda: ""
      k._sammel_rueckfrage = lambda s: True
      k._erststart_rueckfrage = lambda: True
      k.reset_vars = lambda: gesehen.append("reset")
      k._vorige_aufzeichnung_abschliessen = lambda *a: gesehen.append("abschliessen")
      auftrag = []
      k._auftrag = lambda text, arbeit, fertig=None, fehlertext=None: auftrag.append(arbeit) or True
      getattr(alckanal.cls_kanal, name)(k, *args)
      self.assertEqual(gesehen, [], name)            # im Bedienfaden nichts / nothing in the GUI thread
      self.assertTrue(k.Aufz)
      self.assertIsInstance(k.logfile, Kaputt)
      self.assertEqual(len(auftrag), 1)
      return k, gesehen

   def test_befehle_schliessen_erst_im_auftrag(self):
      for name, args in (("do_start", ()), ("do_config_program", (PROG_ENTLADEN,)),
                         ("kanal_programmieren", (dict(AKTyp=1, AnzZellen=4, CNenn=2.0, ILad=0.5, IEntl=0.2),))):
         self._befehl(name, *args)

   def test_schreiben_ohne_datei_wirft_nicht(self):
      """Abfrage läuft, Datei ist (von wem auch immer) weg → kein AttributeError. / no AttributeError without file."""
      with tempfile.TemporaryDirectory() as d:
         k = _kanal_stub(d)
         k.logfile = None
         k._datei_versuch = time.monotonic()
         k.write_log_msg("Test")
         k._datei_notiz("Test")
         k.write_log_mess()
         self.assertEqual(len(k.messwerte), 1)
         self.assertIsNone(k.logfile)

   def test_wettlauf_abschliessen_gegen_messen(self):
      """Ein Faden schreibt Meßwerte, ein anderer schließt die Datei wie früher reset_vars – es darf keine Ausnahme
      aus dem Schreiben kommen (lokale Referenz, None geprüft). / one thread writes, another closes the file."""
      with tempfile.TemporaryDirectory() as d:
         k = _kanal_stub(d)
         k.open_log()
         fehler = []
         stopp = threading.Event()

         def messen():
            try:
               while not stopp.is_set():
                  k.write_log_mess()
                  k.write_log_msg("Zwischenruf")
            except Exception as e:      # noqa: BLE001
               fehler.append(e)
         t = threading.Thread(target=messen)
         t.start()
         for _ in range(200):
            l = k.logfile
            k.logfile = None
            if l is not None:
               l.close()
            k.logfile = open(k.logfilename, "a")
            time.sleep(0.0005)
         stopp.set(); t.join(5)
         if k.logfile:
            k.logfile.close()
         self.assertEqual(fehler, [])


class B_Dateifehler(unittest.TestCase):
   """Fund 2, Kanalseite: Dateifehler → im Speicher weiter, einmal melden, später wieder öffnen.
   finding 2, channel side: file error → keep measuring in memory, report once, reopen later."""

   def test_schreibfehler_einmal_gemeldet_und_nachgetragen(self):
      with tempfile.TemporaryDirectory() as d:
         k = _kanal_stub(d)
         k.open_log()
         k.write_log_mess()
         echt = k.logfile
         k.logfile = Kaputt()                     # Datei wird gesperrt / file gets locked
         echt.close()
         k._datei_meldung = None
         k.write_log_mess()
         self.assertIsNone(k.logfile)
         self.assertIsInstance(k._datei_meldung, KanalDateiError)
         self.assertTrue(k._datei_gestoert)
         k._datei_meldung = None
         for _ in range(3):                       # weiter im Speicher, keine neue Meldung / no new report
            k.DeltaTime += datetime.timedelta(seconds=10)
            k.write_log_mess()
            k.write_log_msg("weiter")
         self.assertIsNone(k._datei_meldung)
         self.assertEqual(len(k.messwerte), 5)
         self.assertFalse(k._datei_neu_versuchen())          # Frist noch nicht um / interval not yet over
         self.assertTrue(k._datei_neu_versuchen(sofort=True))
         self.assertIsNone(k._datei_gestoert)
         self.assertTrue(k.ui.meldungen)                     # „wieder in Ordnung“ / "fine again"
         k.logfile.close(); k.logfile = None
         with open(k.logfilename) as f:
            zeilen = [z.split() for z in f if not z.startswith("#")]
         self.assertEqual([z[0] for z in zeilen], [m[0] for m in k.messwerte])

   def test_oeffnen_scheitert_dann_neu(self):
      """Probe A: 0_kanal3.amw nicht zu öffnen (hier: ein Ordner dieses Namens). / file cannot be opened."""
      with tempfile.TemporaryDirectory() as d:
         k = _kanal_stub(d)
         os.makedirs(k.logfilename)
         with self.assertRaises(EnvironmentError):
            k.open_log()
         self.assertIsNone(k.logfile)
         k._datei_fehler(OSError(21, "ist ein Ordner"), "c_alckanal2.logdatei_oeffnen")
         k.write_log_mess()
         self.assertFalse(k._datei_neu_versuchen(sofort=True))   # noch gesperrt / still blocked
         os.rmdir(k.logfilename)
         self.assertTrue(k._datei_neu_versuchen(sofort=True))
         self.assertTrue(k._datei_eigen)
         k.logfile.close(); k.logfile = None
         with open(k.logfilename) as f:
            text = f.read()
         self.assertIn("Messdatendatei", text)
         self.assertIn(k.messwerte[0][0], text)

   def test_vorgang_ohne_eigene_datei_archiviert_keine_fremde(self):
      from pyalc7t import akkudb
      # Mac-App 0.9.3.1: absoluter Dateiname, kein chdir (der Gerätefaden des Emulatortests nutzt das Arbeitsverzeichnis)
      # absolute file name, no chdir (the device thread of the emulator test uses the working directory)
      ordner = tempfile.mkdtemp(dir=os.environ["HOME"])
      quelle = os.path.join(ordner, "0_kanal1.amw")
      with open(quelle, "w") as f:
         f.write("# alter Lauf\n  000010        5.000      0.500\n")
      k = types.SimpleNamespace(akku_nr="X1", TStart=datetime.datetime.now(), kanalnummer=1,
                                alc7t=types.SimpleNamespace(nr=1), logfilename=quelle, Progr=PROG_LADEN,
                                UMax=5.6, UMin=4.6, DP=0.005, CLad=0.1, CEntl=0.0, letzte_entnahme=None, CNenn=2.0,
                                _datei_eigen=False)
      akkudb.vorgang_speichern(k, "von Hand beendet")
      with akkudb.db() as c:
         r = c.execute("SELECT messdatei FROM vorgaenge WHERE nummer='X1'").fetchall()
      self.assertEqual(len(r), 1)
      self.assertEqual(r[0]["messdatei"], "")               # Vorgang da, keine fremde Kurve / run kept, no foreign curve


class C_Faden_Isolation(unittest.TestCase):
   """Fund 2, Fadenseite: ein Kanal reißt die anderen nicht mit. / one channel never takes the others down."""

   def _lauf(self, verhalten, runden=40):
      from pyalc7t import alcthread, plattform
      plattform.mitteilung = lambda *a, **k: None
      eltern = types.SimpleNamespace(meldungen=[], verloren=[], name="ALC 7000")
      eltern.emit_message = lambda s: eltern.meldungen.append(str(s))
      eltern.emit_crash = lambda: eltern.verloren.append("crash")
      eltern.emit_verloren = lambda g: eltern.verloren.append(g)
      geraet = types.SimpleNamespace(commobject=types.SimpleNamespace(verbinden=lambda: {}), name="ALC 7000")
      zaehler = {n: 0 for n in verhalten}
      th = alcthread.cls_AlcThread.__new__(alcthread.cls_AlcThread)
      alcthread.QtCore.QThread.__init__(th)
      th.parent = eltern; th.pause = False; th.running = True; th.auftraege = __import__("collections").deque()
      th.lebenszeit = time.monotonic(); th.ident = None
      th.RUNDE_MIN_S = 0.0
      th._temperaturen = lambda g: None
      th._transponder = lambda g: None
      kanaele = {}
      for n, fn in verhalten.items():
         def messung(n=n, fn=fn):
            zaehler[n] += 1
            if sum(zaehler.values()) >= runden:
               th.running = False
            fn(zaehler[n])
         kanaele[n] = types.SimpleNamespace(alc7t=geraet, kanalnummer=n, geraetename="ALC 7000", logfile=None,
                                            enable=lambda: None, messung=messung)
      th.kanaele = kanaele
      th.run()
      return eltern, zaehler

   def test_programmfehler_und_dateifehler_isoliert(self):
      def kaputt(n):
         raise AttributeError("'NoneType' object has no attribute 'write'")

      def datei(n):
         if n < 3:
            raise KanalDateiError("Kann Logdatei nicht öffnen", "gesperrt")
      eltern, z = self._lauf({1: kaputt, 2: datei, 3: lambda n: None})
      self.assertEqual(eltern.verloren, [])
      self.assertGreaterEqual(z[3], 10)                     # Kanal 3 wurde weiter abgefragt / still polled
      self.assertGreaterEqual(z[1], 10)                     # Kanal 1 auch (vielleicht fängt er sich) / also polled
      fehler1 = [m for m in eltern.meldungen if "AttributeError" in m]
      self.assertEqual(len(fehler1), 1)                     # einmal gemeldet, keine Flut / reported once
      datei2 = [m for m in eltern.meldungen if "gesperrt" in m]
      self.assertEqual(len(datei2), 1)

   def test_schnittstellenfehler_bleibt_verbindungsverlust(self):
      from pyalc7t.alcrs232 import Rs232Error

      def weg(n):
         raise KanalError("Kann Messwerte nicht lesen", "Zeitüberschreitung")

      def rs(n):
         raise Rs232Error("Zeitüberschreitung")
      eltern, z = self._lauf({1: lambda n: None, 2: weg})
      self.assertEqual(len(eltern.verloren), 1)
      eltern, z = self._lauf({1: lambda n: None, 2: rs})
      self.assertEqual(len(eltern.verloren), 1)


class D_Archivname(unittest.TestCase):
   """Fund 3: nie überschreiben. / finding 3: never overwrite."""

   def test_eindeutig(self):
      from pyalc7t import akkudb
      with tempfile.TemporaryDirectory() as d:
         a = akkudb.archivname_frei(d, "2026-12-29 18-00-01 Laden Kanal 1.amw")
         b = akkudb.archivname_frei(d, "2026-12-29 18-00-01 Laden Kanal 1.amw")
         c = akkudb.archivname_frei(d, "2026-12-29 18-00-01 Laden Kanal 1.amw")
         self.assertEqual(len({a, b, c}), 3)
         self.assertTrue(b.endswith(" (2).amw") and c.endswith(" (3).amw"))

   def test_zwei_laeufe_selbe_sekunde(self):
      from pyalc7t import akkudb
      ordner = tempfile.mkdtemp(dir=os.environ["HOME"])
      quelle = os.path.join(ordner, "0_kanal2.amw")
      for inhalt in ("erster", "zweiter"):
         with open(quelle, "w") as f:
            f.write("# %s\n  000010        5.000      0.500\n" % inhalt)
         k = types.SimpleNamespace(akku_nr="Z9", TStart=datetime.datetime.now(), kanalnummer=2,
                                   alc7t=types.SimpleNamespace(nr=1), logfilename=quelle,
                                   Progr=PROG_LADEN, UMax=5.6, UMin=4.6, DP=0.005, CLad=0.1, CEntl=0.0,
                                   letzte_entnahme=None, CNenn=2.0)
         akkudb.vorgang_speichern(k, "von Hand beendet")
      with akkudb.db() as c:
         dateien = [r["messdatei"] for r in c.execute("SELECT messdatei FROM vorgaenge WHERE nummer='Z9'")]
      self.assertEqual(len(dateien), 2)
      self.assertEqual(len(set(dateien)), 2)
      inhalte = []
      for p in dateien:
         with open(p) as f:
            inhalte.append(f.readline().strip())
      self.assertEqual(sorted(inhalte), ["# erster", "# zweiter"])


# --------------------------------------------------------------------------- mit Emulator / with the emulator
APP = None; ALC = None; EMU = None


def setUpModule():
   global APP, ALC, EMU
   from pyalc7t import emulator as E, plattform, akku_anlegen as AN
   plattform.mitteilung = lambda *a, **k: None                    # nie osascript / never osascript
   os.makedirs(WORK, exist_ok=True)
   # Probe A: 0_kanal3.amw läßt sich nicht anlegen (Ordner dieses Namens) / cannot be created (folder of that name)
   os.makedirs(os.path.join(WORK, "0_kanal3.amw"), exist_ok=True)
   EMU = E.Alc7000Emulator(zeitraffer=1)
   for i in range(4):
      EMU.kan[i].update(f=PROG_LADEN, u=1, i=300, e=200, k=200, a=0, s=1, t=0)
      EMU.kan[i]["akku"].zellen = 1; EMU.kan[i]["akku"].soc = 0.2; EMU.kan[i]["akku"].vorhanden = True
   port, _ = E.pty_starten(EMU, verzoegerung=0.002)
   assert port.startswith("/dev/ttys"), port
   from pyalc7t.alcconfig import ALCCONFIG
   ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
   ALCCONFIG.put("pyalc7t", "workdir", WORK); ALCCONFIG.put("pyalc7t", "position", [60, 60])
   ALCCONFIG.put("pyalc7t", "version", VERSION); ALCCONFIG.put("pyalc7t", "delay", 0)
   ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=port, name="A7")])
   ALCCONFIG.save()
   APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
   for n in ("critical", "warning", "information"):
      setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
   QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
   alckanal.cls_kanal._akku_fragen = lambda self, text: None
   alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: None
   alckanal.cls_kanal._abweichung_melden = lambda self, liste: None
   alckanal.cls_kanal.DATEI_NEUVERSUCH_S = 0.5
   typ = AN.typ_anlegen(dict(name="Neustart AA NiMH", akkutyp=AKKU_TYP_NIMH, zellen=1, cnenn=2.0, bauform="AA"))
   for s in (1, 2, 3, 4):
      AN.akku_anlegen(dict(nummer="N%d" % s, vorlage_id=typ["id"], bezeichnung="", kaufdatum="2024-03-01"))
   from pyalc7t.pyalc7tmain import cls_alc7t

   class A:
      instance = ""
   ALC = cls_alc7t(A())
   assert warte(lambda: all(ALC.kanaele.get(s) is not None and ALC.kanaele[s].status == STAT_ENABLED
                            and ALC.kanaele[s].Progr != PROG_UNKNOWN for s in (1, 2, 3, 4)), 40)
   from pyalc7t import sammlungen as SA
   co = ALC.kanaele[1].alc7t.commobject
   SA.erststart_merken(co.b, getattr(co, "seriennummer", "") or "")
   co.start_pruefen = lambda k: ""


def tearDownModule():
   if ALC is not None and hasattr(ALC, "do_Exit"):
      ALC.do_Exit()


def _verbunden():
   k = ALC.kanaele[1]
   t = k.alc7t.commthread
   return t is not None and not t.isFinished() and all(ALC.kanaele[s].status == STAT_ENABLED for s in (1, 2, 3, 4))


def _vorgaenge(nr):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      return [dict(r) for r in c.execute("SELECT * FROM vorgaenge WHERE nummer=? ORDER BY id", (nr,))]


def _starten(s):
   """Wie die Kachel: Akku über akku_vor_start, dann do_start. / as the tile: battery via akku_vor_start, then start."""
   k = ALC.kanaele[s]
   assert warte(lambda: not k.busy, 10)
   nr = k.akku_vor_start()
   assert nr == "N%d" % s, (s, nr, k.akku_nr, k.akku_anzeige)
   assert k.do_start()


class E_Emulator(unittest.TestCase):

   def test_1_alle_laufen_trotz_dateifehler(self):
      for s in (1, 2, 3, 4):
         k = ALC.kanaele[s]
         k.akku_nr = "N%d" % s; k.akku_anzeige = "N%d" % s
         _starten(s)
      self.assertTrue(warte(lambda: all(ALC.kanaele[s].Aufz for s in (1, 2, 3, 4)), 30))
      k3 = ALC.kanaele[3]
      self.assertTrue(warte(lambda: k3._datei_gestoert is not None, 10))
      time.sleep(2.0)
      self.assertTrue(_verbunden())
      self.assertGreater(len(k3.messwerte), 0)               # Kanal 3 mißt im Speicher / measures in memory
      # Datei wieder frei → Kanal 3 fängt sich ohne Neustart / file free again → recovers without restart
      os.rmdir(os.path.join(WORK, "0_kanal3.amw"))
      self.assertTrue(warte(lambda: k3.logfile is not None and k3._datei_gestoert is None, 15))
      self.assertTrue(_verbunden())

   def test_2_stop_und_sofort_neustart_mehrere_kanaele(self):
      vorher = {s: len(_vorgaenge("N%d" % s)) for s in (1, 2)}
      runden = 3
      for r in range(runden):
         for s in (1, 2):
            k = ALC.kanaele[s]
            self.assertTrue(warte(lambda: k.Aufz and not k.busy, 20), (r, s))
            k.do_stop()
            self.assertTrue(warte(lambda: not k.busy, 20))
            self.assertFalse(k.Aufz)                         # gleich im Auftrag abgeschlossen / closed in the job
            _starten(s)                                      # sofort / at once
         self.assertTrue(_verbunden(), r)
      self.assertTrue(warte(lambda: all(ALC.kanaele[s].Aufz for s in (1, 2, 3, 4)), 30))
      self.assertTrue(_verbunden())
      for s in (1, 2):
         v = _vorgaenge("N%d" % s)[vorher[s]:]
         self.assertEqual(len(v), runden, v)
         self.assertEqual({x["ergebnis"] for x in v}, {"von Hand beendet"})
         dateien = [x["messdatei"] for x in v]
         self.assertTrue(all(dateien), dateien)
         self.assertEqual(len(set(dateien)), runden)          # nie überschrieben / never overwritten
         self.assertTrue(all(os.path.isfile(p) for p in dateien))
         self.assertEqual(ALC.kanaele[s].akku_nr, "N%d" % s)   # Akku bleibt / battery stays

   def test_3_am_geraet_beendet_dann_sofort_start(self):
      k = ALC.kanaele[4]
      self.assertTrue(warte(lambda: k.Aufz and not k.busy, 20))
      vorher = len(_vorgaenge("N4"))
      EMU.am_geraet_beenden(4, s=1)
      _starten(4)                                            # vor oder nach der nächsten Abfrage / before or after the poll
      self.assertTrue(warte(lambda: not k.busy, 20))
      self.assertTrue(warte(lambda: k.Aufz and len(_vorgaenge("N4")) == vorher + 1, 20))
      self.assertEqual(k.akku_nr, "N4")
      self.assertEqual(_vorgaenge("N4")[-1]["ergebnis"], "vom Gerät beendet")
      self.assertTrue(_verbunden())

   def test_4_gestoerter_kanal_wird_gespeichert(self):
      """Kanal 3 hatte die Datei erst später – sein Lauf steht vollständig in Datenbank und Archiv.
      channel 3 got its file only later – its run is complete in database and archive."""
      k = ALC.kanaele[3]
      self.assertTrue(warte(lambda: not k.busy, 10))
      n = len(k.messwerte)
      k.do_stop()
      self.assertTrue(warte(lambda: not k.busy and not k.Aufz, 20))
      v = _vorgaenge("N3")
      self.assertEqual(len(v), 1)
      with open(v[0]["messdatei"]) as f:
         werte = [z for z in f if not z.startswith("#") and z.strip()]
      self.assertGreaterEqual(len(werte), n)
      self.assertTrue(_verbunden())


if __name__ == "__main__":
   unittest.main()
