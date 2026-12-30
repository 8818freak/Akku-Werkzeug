# -*- coding: utf-8 -*-
# Mac-App 0.8.9: hidapi sicher laden / load hidapi safely.
#
# hidapi (cython-hidapi 0.16) ruft beim Import hid_init() auf; unter macOS hängt das den IOHIDManager an den
# CFRunLoop des *importierenden* Threads. Beim Prozeßende ruft ein weakref.finalize hid_exit() auf, das den
# Manager von genau diesem RunLoop abmeldet. War der Importeur ein kurzlebiger Thread (z. B. ein HTTP-Anfrage-
# Thread der Gerätesuche), ist dessen RunLoop dann längst freigegeben → SIGILL (Signal 132) beim Beenden.
# Abhilfe: wird hid außerhalb des Hauptthreads zum ersten Mal geladen, wird der Abschluß-Finalizer abgemeldet;
# das Betriebssystem räumt beim Prozeßende ohnehin auf.
#
# hidapi calls hid_init() on import; on macOS that schedules the IOHIDManager on the CFRunLoop of the *importing*
# thread. At exit a weakref.finalize calls hid_exit(), which unschedules from exactly that run loop. If the importer
# was a short-lived thread (e.g. an HTTP request thread doing the device search), its run loop is long gone →
# SIGILL (signal 132) at exit. Fix: when hid is first loaded off the main thread, detach that finalizer; the OS
# cleans up at process exit anyway.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import sys
import threading
import weakref

_sperre = threading.Lock()


def hid_laden():
   """Das Modul hid oder None (nicht installiert). / The hid module or None (not installed)."""
   with _sperre:
      schon = "hid" in sys.modules
      try:
         import hid
      except (ImportError, OSError):
         return None
      if not schon and threading.current_thread() is not threading.main_thread():
         _abschluss_abmelden(hid)
      return hid


def _abschluss_abmelden(modul):
   """hid_exit-Finalizer des Moduls abmelden. / Detach the module's hid_exit finalizer."""
   try:
      for f in list(weakref.finalize._registry):
         try:
            if f.peek() is not None and f.peek()[0] is modul:
               f.detach()
         except Exception:
            pass
   except Exception:
      pass
