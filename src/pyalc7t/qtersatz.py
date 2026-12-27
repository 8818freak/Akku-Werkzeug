# -*- coding: utf-8 -*-
# Mac-App 0.4.1: Platzhalter für PySide6 im Dienst ohne Bildschirm. Module wie akkudb enthalten neben der
# Datenbank-Logik auch Fenster-Klassen; mit diesem Ersatz lassen sie sich ohne Qt importieren, damit Datenbank,
# Kalibrierung und Restzeit auch auf einem Raspberry Pi ohne Qt arbeiten. Fenster lassen sich damit NICHT öffnen.
# Mac app 0.4.1: stand-in for PySide6 in the headless service – lets modules with window classes be imported without
# Qt so database, calibration and remaining time work; windows cannot be opened with it.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.


class _Meta(type):
   def __getattr__(cls, name):
      return _Platzhalter

   def __or__(cls, other):
      return cls

   __ror__ = __and__ = __rand__ = __or__


class _Platzhalter(metaclass=_Meta):
   """Jede Eigenschaft und jeder Aufruf liefert wieder einen Platzhalter; als Dekorator gibt er die Funktion zurück.
   every attribute and call yields a placeholder again; used as decorator it returns the function."""

   def __init__(self, *a, **k):
      pass

   def __call__(self, *a, **k):
      """Als Dekorator (eine Funktion) wird die Funktion zurückgegeben, sonst ein neuer Platzhalter.
      used as decorator (one function) it returns the function, else a new placeholder."""
      if len(a) == 1 and callable(a[0]) and not k:
         return a[0]
      return _Platzhalter()

   def __getattr__(self, name):
      return _Platzhalter()

   def __or__(self, other):
      return self

   __ror__ = __and__ = __rand__ = __add__ = __radd__ = __or__

   def __bool__(self):
      return False

   def __iter__(self):
      return iter(())


class _Modul(object):
   """Ersatz für ein Qt-Untermodul; jeder Name darin ist ein Platzhalter.
   stand-in for a Qt submodule; every name in it is a placeholder."""
   def __init__(self, name):
      self.__name__ = name

   def __getattr__(self, name):
      return _Platzhalter


QtCore = _Modul("QtCore")
QtWidgets = _Modul("QtWidgets")
QtGui = _Modul("QtGui")
QtCharts = _Modul("QtCharts")
QtPrintSupport = _Modul("QtPrintSupport")
QtSvg = _Modul("QtSvg")
