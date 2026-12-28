# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (neunter Windows-Test): Wache für modale Meldungsfenster über Fenstern, die sich beim Schließen
# selbst löschen (WA_DeleteOnClose). Eine statische QMessageBox/QInputDialog-Funktion läuft in einer eigenen
# Ereignisschleife; wird das Elternfenster währenddessen geschlossen (Timer, Signal, Bedienhilfe/UIA), löscht Qt es
# samt der Box noch in dieser Schleife – unter Windows Heap-Fehler 0xc0000374 (Ladelotse, „Sobald … frei ist …“).
# Die Wache nimmt dem Fenster für die Dauer der Box WA_DeleteOnClose weg und holt das Löschen danach nach, wenn es
# inzwischen geschlossen wurde. Gilt in allen Sprachen (unabhängig von qt_sprache).
# 0.9.3 (ninth Windows test): guard for modal message boxes over windows that delete themselves on close
# (WA_DeleteOnClose). A static QMessageBox/QInputDialog function runs its own event loop; if the parent window is
# closed meanwhile (timer, signal, accessibility/UIA), Qt deletes it together with the box inside that loop – on
# Windows heap error 0xc0000374. The guard removes WA_DeleteOnClose from the window while the box is open and deletes
# the window afterwards if it was closed meanwhile. Applies in all languages (independent of qt_sprache).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

from PySide6 import QtCore, QtWidgets

_FERTIG = [False]
NAMEN = {QtWidgets.QMessageBox: ("information", "warning", "critical", "question"),
         QtWidgets.QInputDialog: ("getText", "getInt", "getDouble", "getItem", "getMultiLineText")}


def _gueltig(obj):
   """True, solange das Qt-Objekt noch besteht. / True while the Qt object still exists."""
   try:
      import shiboken6
      return obj is not None and shiboken6.isValid(obj)
   except Exception:
      return obj is not None


def _fenster(a, k):
   """Oberstes Fenster des Eltern-Arguments (erstes Argument bzw. parent=) oder None.
   top-level window of the parent argument (first argument or parent=) or None."""
   p = k.get("parent", a[0] if a else None)
   if not isinstance(p, QtWidgets.QWidget) or not _gueltig(p):
      return None
   w = p.window()
   return w if _gueltig(w) else None


def bewacht(alt):
   """Statische Funktion alt so umhüllen, daß ihr Elternfenster während der Box nicht gelöscht wird.
   wraps the static function alt so its parent window is not deleted while the box is open."""
   if getattr(alt, "_bewacht", False):
      return alt

   def neu(*a, **k):
      """Ersatz: WA_DeleteOnClose aus, Box zeigen, danach wiederherstellen bzw. das Löschen nachholen.
      replacement: WA_DeleteOnClose off, show the box, then restore it or catch up on the deletion."""
      w = _fenster(a, k)
      war = bool(w is not None and w.testAttribute(QtCore.Qt.WA_DeleteOnClose))
      if war:
         w.setAttribute(QtCore.Qt.WA_DeleteOnClose, False)
      try:
         return alt(*a, **k)
      finally:
         if war and _gueltig(w):
            if w.isVisible():
               w.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
            else:
               w.deleteLater()            # inzwischen geschlossen → jetzt sicher löschen / closed meanwhile
   neu._bewacht = True
   neu.__doc__ = getattr(alt, "__doc__", None)
   return neu


def einrichten():
   """Wache einmal für die statischen Meldungs- und Eingabefunktionen einschalten (vor qt_sprache).
   switch the guard on once for the static message and input functions (before qt_sprache)."""
   if _FERTIG[0]:
      return
   _FERTIG[0] = True
   for klasse, namen in NAMEN.items():
      for n in namen:
         alt = getattr(klasse, n, None)
         if alt is not None:
            setattr(klasse, n, staticmethod(bewacht(alt)))
