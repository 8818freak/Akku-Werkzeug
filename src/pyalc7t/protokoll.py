# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1 (Aufräumversion): zentrales Programmprotokoll mit Python-logging.
# Mac app 0.9.3.1 (clean-up release): central program log with Python logging.
#
# DE: Bisher gab es kein Protokoll: verschluckte Fehler (except Exception: pass) hinterließen keine Spur, unter Windows
#     (Fenster-exe) ging print ins Leere. Jetzt schreibt jedes Modul über log = protokoll.log(__name__) bzw.
#     logging.getLogger("pyalc7t.<modul>") in EINE rotierende Datei im Protokollordner des Systems
#     (plattform.log_ordner(): Mac ~/Library/Logs, Windows %LOCALAPPDATA%\pyalc7t\Logs, Linux/Pi
#     ~/.local/state/pyalc7t; der Pi-Dienst folgt dem Datenort: USB-Laufwerk bzw. RAM bei SD-Schonung, über
#     AKKUWERKZEUG_PROTOKOLL_ORDNER aus akkuwerkzeug-dienst). Programm und Pi-Dienst haben je eine eigene Datei (zwei Vorgänge, die in dieselbe
#     rotierende Datei schreiben, zerreißen sie). Größe maßvoll (Vorgabe 1 MB × 3, schont die SD-Karte des Pi).
#     Stufe INFO; DEBUG nur mit Umgebungsvariable PYALC7T_DEBUG=1. Im Testlauf (plattform.testlauf(), z. B.
#     PYALC7T_TEST=1) wird NICHT in die echte Datei geschrieben – Warnungen gehen dann nur nach stderr.
#     Protokolltexte sind Entwicklerausgaben und stehen deshalb nicht im Textkatalog.
# EN: There was no log so far: swallowed errors (except Exception: pass) left no trace, on Windows (windowed exe) print
#     went nowhere. Now every module writes via log = protokoll.log(__name__) or logging.getLogger("pyalc7t.<module>")
#     into ONE rotating file in the system's log folder (plattform.log_ordner(); the Pi service follows the data
#     location – USB drive or RAM with SD protection – via AKKUWERKZEUG_PROTOKOLL_ORDNER). Program and Pi service each have
#     their own file (two processes writing one rotating file tear it apart). Moderate size (default 1 MB × 3, spares
#     the Pi's SD card). Level INFO; DEBUG only with PYALC7T_DEBUG=1. In a test run (plattform.testlauf(), e.g.
#     PYALC7T_TEST=1) nothing is written to the real file – warnings then only go to stderr.
#     Log texts are developer output and therefore not in the text catalogue.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging
import logging.handlers
import os
import sys
import threading
import time

WURZEL = "pyalc7t"                         # Name des Wurzel-Loggers / name of the root logger
DATEIEN = {"programm": "Akku-Werkzeug.log", "dienst": "Akku-Werkzeug-Dienst.log"}
GROESSE = 1000000                          # Bytes je Datei / bytes per file
ANZAHL = 3                                 # alte Dateien zusätzlich / old files in addition
FORMAT = "%(asctime)s %(levelname)-7s %(threadName)s %(name)s: %(message)s"

_LOCK = threading.Lock()
_HANDLER = [None]                          # eingerichteter Handler / installed handler
_PFAD = [None]                             # Pfad der Protokolldatei oder None / log file path or None


class Wiederholfilter(logging.Filter):
   """Dieselbe Stelle mit derselben Meldung (Logger, Zeile, Text) höchstens einmal je abstand Sekunden – viele
   Stellen liegen im Meßtakt (sekündlich); ein Dauerfehler soll die Datei nicht füllen. Die Zahl der unterdrückten
   Wiederholungen wird beim nächsten Durchlassen angehängt.
   the same place with the same message (logger, line, text) at most once per abstand seconds – many places run in
   the measuring cycle (every second); a permanent error must not fill the file. The number of suppressed
   repetitions is appended when the next one passes."""

   def __init__(self, abstand=60.0, uhr=None):
      """Der Abstand in Sekunden und die Uhr, die sich für Tests ersetzen läßt.
      the interval in seconds and the clock, which can be replaced for tests."""
      super().__init__()
      self.drossel = Drossel(abstand, uhr)

   def filter(self, record):
      """True: der Eintrag wird ausgegeben; False: er ist eine Wiederholung und wird unterdrückt.
      True: the record is output; False: it is a repetition and is suppressed."""
      try:
         schluessel = "%s:%s:%s" % (record.name, record.lineno, record.getMessage())
      except Exception:             # noqa: BLE001 – kaputte Formatierung trotzdem ausgeben / output anyway
         return True
      if not self.drossel.erlaubt(schluessel):
         return False
      n = self.drossel.wiederholungen(schluessel)
      if n:
         from . import texte as T         # Mac-App 0.9.3.1: zweisprachig aus dem Katalog / bilingual from the catalogue
         record.msg = "%s [%d× %s / %s]" % ((record.getMessage(), n) + T.beide("c_protokoll.unterdrueckt"))
         record.args = None
      return True


def log(name=None):
   """Der Logger eines Moduls („pyalc7t.akkudb“ …) unter dem Wurzel-Logger.
   the logger of a module ("pyalc7t.akkudb" …) under the root logger."""
   if not name:
      return logging.getLogger(WURZEL)
   if name == WURZEL or name.startswith(WURZEL + "."):
      return logging.getLogger(name)
   return logging.getLogger(WURZEL + "." + name.rsplit(".", 1)[-1])


def pfad():
   """Pfad der aktuellen Protokolldatei oder None (Testlauf / nicht eingerichtet).
   path of the current log file or None (test run / not set up)."""
   return _PFAD[0]


def einrichten(art="programm", ordner=None, groesse=GROESSE, anzahl=ANZAHL, erzwingen=False):
   """Protokoll einmal je Vorgang einrichten (weitere Aufrufe tun nichts). art: „programm“ oder „dienst“.
   ordner: Vorgabe plattform.log_ordner(). Im Testlauf ohne Datei, außer ein ordner wird ausdrücklich genannt
   (Tests). erzwingen=True richtet neu ein (Tests). Liefert den Dateipfad oder None. Wirft nie.
   set up the log once per process (further calls do nothing). art: "programm" or "dienst". ordner: default
   plattform.log_ordner(). In a test run no file unless a folder is given explicitly (tests). erzwingen=True sets up
   again (tests). Returns the file path or None. Never raises."""
   with _LOCK:
      if _HANDLER[0] is not None and not erzwingen:
         return _PFAD[0]
      wurzel = logging.getLogger(WURZEL)
      if _HANDLER[0] is not None:
         wurzel.removeHandler(_HANDLER[0])
         try:
            _HANDLER[0].close()
         except Exception:          # noqa: BLE001 – Schließen darf nie stören / closing must never disturb
            pass
         _HANDLER[0] = None
         _PFAD[0] = None
      wurzel.setLevel(logging.DEBUG if os.environ.get("PYALC7T_DEBUG") == "1" else logging.INFO)
      wurzel.propagate = False
      handler = None
      datei = None
      try:
         from . import plattform
         test = plattform.testlauf()
      except Exception:             # noqa: BLE001
         test = os.environ.get("PYALC7T_TEST") == "1"
      if ordner is not None or not test:
         try:
            if ordner is None:
               from . import plattform
               ordner = plattform.log_ordner()
            os.makedirs(ordner, exist_ok=True)
            datei = os.path.join(ordner, DATEIEN.get(art, DATEIEN["programm"]))
            handler = logging.handlers.RotatingFileHandler(datei, maxBytes=groesse, backupCount=anzahl,
                                                           encoding="utf-8", delay=True)
         except Exception as e:     # noqa: BLE001 – ohne Datei weiter (stderr) / continue without a file
            from . import texte as T
            print("%s / %s:" % T.beide("c_protokoll.datei_nicht_moeglich"), e, file=sys.stderr)
            handler, datei = None, None
      if handler is None:
         # Testlauf oder Datei unmöglich: nur Warnungen nach stderr / test run or no file: warnings to stderr only
         handler = logging.StreamHandler(sys.stderr)
         handler.setLevel(logging.WARNING)
      handler.setFormatter(logging.Formatter(FORMAT))
      handler.addFilter(Wiederholfilter())
      wurzel.addHandler(handler)
      _HANDLER[0] = handler
      _PFAD[0] = datei
   if datei:
      log().info("Protokoll begonnen (%s, pid %d) / log started", art, os.getpid())
   return datei


# --------------------------------------------------------------------------- Drosseln / throttling
class Drossel(object):
   """Gleiche Meldung höchstens einmal je abstand Sekunden (Dauerfehler im Takt füllen sonst Protokoll und Konsole).
   erlaubt(text) → True, wenn die Meldung jetzt ausgegeben werden darf; unterdrückte Wiederholungen werden gezählt
   und beim nächsten erlaubten Mal mit angegeben (zusatz()).
   the same message at most once per abstand seconds (permanent errors in the cycle would flood log and console).
   erlaubt(text) → True if the message may be output now; suppressed repetitions are counted and reported the next
   time (zusatz())."""

   def __init__(self, abstand=60.0, uhr=None):
      """Der Abstand in Sekunden und die Uhr, die sich für Tests ersetzen läßt.
      the interval in seconds and the clock, which can be replaced for tests."""
      self.abstand = float(abstand)
      self.uhr = uhr or time.monotonic
      self._zuletzt = {}
      self._unterdrueckt = {}
      self._lock = threading.Lock()

   def erlaubt(self, text):
      """True, wenn text jetzt ausgegeben werden darf (sonst gezählt).
      True if text may be output now (else counted)."""
      with self._lock:
         jetzt = self.uhr()
         z = self._zuletzt.get(text)
         if z is not None and jetzt - z < self.abstand:
            self._unterdrueckt[text] = self._unterdrueckt.get(text, 0) + 1
            return False
         self._zuletzt[text] = jetzt
         if len(self._zuletzt) > 500:          # nicht endlos wachsen / do not grow forever
            alt = jetzt - self.abstand
            for k in [k for k, v in self._zuletzt.items() if v < alt]:
               self._zuletzt.pop(k, None)
               self._unterdrueckt.pop(k, None)
         return True

   def wiederholungen(self, text):
      """Zahl der seit der letzten Ausgabe unterdrückten Wiederholungen (und zurücksetzen).
      number of repetitions suppressed since the last output (and reset)."""
      with self._lock:
         return self._unterdrueckt.pop(text, 0)
