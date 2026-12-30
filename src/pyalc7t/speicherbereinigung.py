# -*- coding: utf-8 -*-
"""
speicherbereinigung.py – Mac-App 0.9.3 (B4, Windows-Test): Pythons zyklische Speicherbereinigung nur im GUI-Faden.
speicherbereinigung.py – Mac app 0.9.3 (B4, Windows test): Python's cyclic garbage collection in the GUI thread only.

DE: Die automatische Speicherbereinigung von Python läuft in dem Faden, der gerade Speicher anfordert – im Programm
    also oft in einem Faden des Webservers (TLS-Handschlag, JSON …). Hängen in einem Kreis noch Qt-Objekte ohne Eltern
    (Modelle, Zeitgeber, Vorschlagslisten eines geschlossenen Fensters), baut Python sie dann in diesem fremden Faden
    ab – Qt erlaubt das nicht; unter Windows endet so etwas als Heap-Fehler (0xc0000374) in ntdll, zufällig und kaum
    nachstellbar. Deshalb: automatische Bereinigung aus, ein Zeitgeber im GUI-Faden prüft alle 500 ms die Zähler
    und bereinigt mit denselben Schwellen wie Python selbst. So werden Qt-Objekte nur noch im GUI-Faden abgebaut.
EN: Python's automatic garbage collection runs in whichever thread happens to allocate – in the program often a web
    server thread. If cycles still hold parentless Qt objects (models, timers, completers of a closed window), Python
    destroys them in that foreign thread, which Qt does not allow; on Windows this ends as heap corruption (0xc0000374)
    in ntdll, at random. Therefore: automatic collection off, a GUI-thread timer checks the counters every 500 ms and
    collects with Python's own thresholds. Qt objects are then only destroyed in the GUI thread.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import gc

from PySide6 import QtCore

INTERVALL_MS = 500

_aktiv = None


class GuiSpeicherbereinigung(QtCore.QObject):
   """Zeitgeber im GUI-Faden, der gc.collect() mit Pythons Schwellen aufruft.
   timer in the GUI thread that calls gc.collect() with Python's thresholds."""

   def __init__(self, parent=None, intervall_ms=INTERVALL_MS):
      """Schaltet die automatische Bereinigung ab und startet den Zeitgeber.
      switches automatic garbage collection off and starts the timer."""
      super().__init__(parent)
      self.schwellen = gc.get_threshold()
      self.laeufe = 0
      gc.disable()
      self.zeitgeber = QtCore.QTimer(self)
      self.zeitgeber.timeout.connect(self.pruefen)
      self.zeitgeber.start(intervall_ms)

   def pruefen(self):
      """Wie Pythons eigene Regel: Generation 0, bei Bedarf auch 1 und 2.
      like Python's own rule: generation 0, if needed also 1 and 2."""
      z0, z1, z2 = gc.get_count()
      s0, s1, s2 = self.schwellen
      if z0 > s0:
         gen = 0
         if z1 > s1:
            gen = 1
            if z2 > s2:
               gen = 2
         gc.collect(gen)
         self.laeufe += 1

   def beenden(self):
      """Zeitgeber anhalten und die automatische Bereinigung wieder einschalten.
      stop the timer and switch automatic garbage collection back on."""
      self.zeitgeber.stop()
      gc.enable()


def einrichten(app):
   """Einmal nach dem Anlegen der QApplication im GUI-Faden aufrufen; liefert die Bereinigung.
   call once in the GUI thread after creating the QApplication; returns the collector."""
   global _aktiv
   if _aktiv is None:
      _aktiv = GuiSpeicherbereinigung(app)
   return _aktiv


ABSTURZ_DATEI = "Akku-Werkzeug-absturz.log"
# DE: Mac-App 0.9.3 (fünfter Windows-Test): faulthandler schreibt unter Windows auch ABGEFANGENE, nicht tödliche
#     Ausnahmen mit (z. B. 0x8001010d RPC_E_CANTCALLOUT_ININPUTSYNCCALL, sobald ein Bildschirmleser oder ein anderes
#     UI-Automation-Programm das Fenster abfragt) – die Datei täuschte Abstürze vor. Python bietet keinen Schalter,
#     der den Windows-Ausnahmebehandler weglässt. Darum jetzt: faulthandler schreibt in eine Sitzungsdatei
#     „Akku-Werkzeug-absturz.<Prozeßnummer>.laufend“. Endet das Programm sauber (Beenden-Weg in pyalc7tmain bzw.
#     atexit), wird sie gelöscht. Beim nächsten Start wird eine liegengebliebene Sitzungsdatei eines nicht mehr
#     laufenden Prozesses ausgewertet: Blöcke bekannter harmloser Codes (HARMLOS) fallen weg; bleibt etwas übrig,
#     kommt es mit Kopfzeile ans Ende von ABSTURZ_DATEI. So steht dort nur, was zu einem wirklich beendeten Lauf
#     gehört, und nie ein abgefangener COM-Fehler.
# EN: 0.9.3 (fifth Windows test): on Windows faulthandler also logs CAUGHT, non-fatal exceptions (e.g. 0x8001010d when
#     a screen reader or another UI Automation client queries the window) – the file pretended crashes. Python has
#     no switch to leave out the Windows exception handler. So now faulthandler writes to a per-run file
#     "Akku-Werkzeug-absturz.<pid>.laufend", deleted on a clean exit (quit path in pyalc7tmain or atexit). On the
#     next start a leftover run file of a process no longer running is evaluated: blocks of known harmless codes
#     (HARMLOS) are dropped; anything left is appended with a header to ABSTURZ_DATEI. So it only ever holds what
#     belongs to a run that really died, never a caught COM error.
LAUF_ENDUNG = ".laufend"
HARMLOS = ("0x8001010d", "0x406d1388", "0x40010006", "0x4001000a", "0x000006ba", "0x6ba")
_absturz_datei = None
_absturz_lauf = None


def _prozess_lebt(pid):
   """Läuft der Prozeß noch? (Windows: OpenProcess/GetExitCodeProcess, sonst kill(pid, 0) – nie ein Signal.)
   is the process still running? (Windows: OpenProcess/GetExitCodeProcess, else kill(pid, 0) – never a signal.)"""
   import os
   if pid == os.getpid():
      return True
   if os.name == "nt":
      try:
         import ctypes
         from ctypes import wintypes
         k32 = ctypes.WinDLL("kernel32", use_last_error=True)
         k32.OpenProcess.restype = wintypes.HANDLE
         h = k32.OpenProcess(0x1000, False, int(pid))          # PROCESS_QUERY_LIMITED_INFORMATION
         if not h:
            return False
         try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
               return True
            return code.value == 259                           # STILL_ACTIVE
         finally:
            k32.CloseHandle(h)
      except Exception:
         return True                                          # im Zweifel: liegen lassen / if unsure: leave it
   try:
      os.kill(int(pid), 0)
   except ProcessLookupError:
      return False
   except Exception:
      return True
   return True


def absturz_filtern(text):
   """Blöcke bekannter harmloser Windows-Ausnahmen (HARMLOS) aus einem faulthandler-Text entfernen; ein Block beginnt
   mit „Windows fatal exception“ bzw. „Fatal Python error“ und reicht bis zum nächsten. Liefert den Rest (ggf. leer).
   remove blocks of known harmless Windows exceptions (HARMLOS) from faulthandler text; returns the rest (maybe empty)."""
   import re
   bloecke = re.split(r"(?m)^(?=Windows fatal exception|Fatal Python error)", text or "")
   rest = []
   for b in bloecke:
      if not b.strip():
         continue
      kopf = b.splitlines()[0].lower()
      if kopf.startswith("windows fatal exception") and any(c in kopf for c in HARMLOS):
         continue
      rest.append(b)
   return "".join(rest)


def _alte_laeufe_auswerten(ordner):
   """Liegengebliebene Sitzungsdateien toter Prozesse auswerten (siehe oben) und löschen.
   evaluate and delete leftover run files of dead processes (see above)."""
   import datetime, os, re
   for name in sorted(os.listdir(ordner)):
      m = re.match(re.escape(ABSTURZ_DATEI[:-4]) + r"\.(\d+)" + re.escape(LAUF_ENDUNG) + "$", name)
      if not m or _prozess_lebt(int(m.group(1))):
         continue
      pfad = os.path.join(ordner, name)
      try:
         with open(pfad, encoding="utf-8", errors="replace") as f:
            rest = absturz_filtern(f.read())
         if rest.strip():
            zeit = datetime.datetime.fromtimestamp(os.path.getmtime(pfad)).strftime("%Y-%m-%d %H:%M:%S")
            with open(os.path.join(ordner, ABSTURZ_DATEI), "a", encoding="utf-8") as f:
               # Mac-App 0.9.3.1: zweisprachige Zeile aus dem Katalog / bilingual line from the catalogue
               from . import texte as T
               f.write("=== %s / %s ===\n" % tuple(T.t("c_speicherbereinigung.lauf_ohne_ende", sp, lauf=m.group(1),
                                                         zeit=zeit) for sp in ("de", "en")))
               f.write(rest if rest.endswith("\n") else rest + "\n")
         os.remove(pfad)
      except OSError:
         pass


def absturzprotokoll_einrichten(ordner=None):
   """Mac-App 0.9.3 (B4): faulthandler schreibt bei einem harten Absturz (unter Windows z. B. Heap-Fehler 0xc0000374)
   die Python-Stapel ALLER Fäden – zuerst in die Sitzungsdatei, beim nächsten Start (nur wenn der Lauf nicht sauber
   endete und nach dem Filtern etwas übrig ist) nach ABSTURZ_DATEI im Protokollordner (plattform.log_ordner). Nur
   lokal, nichts wird gesendet. Liefert den Pfad von ABSTURZ_DATEI oder None.
   0.9.3 (B4): on a hard crash faulthandler writes the Python stacks of ALL threads – first to the run file, on the
   next start (only if the run did not end cleanly and something is left after filtering) to ABSTURZ_DATEI in the
   log folder. Local only, nothing is sent. Returns the path of ABSTURZ_DATEI or None."""
   global _absturz_datei, _absturz_lauf
   import atexit, faulthandler, os
   try:
      if ordner is None:
         from . import plattform
         ordner = plattform.log_ordner()
      os.makedirs(ordner, exist_ok=True)
      _alte_laeufe_auswerten(ordner)
      if _absturz_datei is None or _absturz_datei.closed:
         _absturz_lauf = os.path.join(ordner, "%s.%d%s" % (ABSTURZ_DATEI[:-4], os.getpid(), LAUF_ENDUNG))
         _absturz_datei = open(_absturz_lauf, "w", encoding="utf-8")
         atexit.register(absturzprotokoll_beenden)
      faulthandler.enable(file=_absturz_datei, all_threads=True)
      return os.path.join(ordner, ABSTURZ_DATEI)
   except Exception:
      _plog.warning("absturzprotokoll_einrichten: Absturzprotokoll wird nicht eingerichtet, ohne", exc_info=True)
      return None


def absturzprotokoll_beenden():
   """Sauberes Ende: faulthandler aus, Sitzungsdatei schließen und löschen (auch vor os._exit aufrufen).
   clean exit: faulthandler off, close and delete the run file (call before os._exit too)."""
   global _absturz_datei, _absturz_lauf
   import faulthandler, os
   try:
      faulthandler.disable()
   except Exception:
      pass
   try:
      if _absturz_datei is not None and not _absturz_datei.closed:
         _absturz_datei.close()
      if _absturz_lauf and os.path.exists(_absturz_lauf):
         os.remove(_absturz_lauf)
   except OSError:
      pass
   _absturz_datei = _absturz_lauf = None
