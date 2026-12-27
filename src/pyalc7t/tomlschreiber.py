# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Kleiner TOML-Schreiber (Python bringt nur einen Leser mit): Tabellen, Tabellenlisten, verschachtelt.
# Small TOML writer (Python only ships a reader): tables, arrays of tables, nested.
#
import datetime
import re


def wert(w):
   """Einzelwert als TOML-Text. / single value as TOML text."""
   if isinstance(w, bool):
      return "true" if w else "false"
   if isinstance(w, int):
      return str(w)
   if isinstance(w, float):
      t = repr(w)
      if t in ("inf", "-inf", "nan"):
         return t
      return t if ("." in t or "e" in t) else t + ".0"
   if isinstance(w, (datetime.date, datetime.datetime, datetime.time)):
      return w.isoformat()
   if isinstance(w, (list, tuple)):
      return "[" + ", ".join(wert(x) for x in w) + "]"
   if isinstance(w, dict):
      return "{ " + ", ".join("%s = %s" % (schluessel(k), wert(x)) for k, x in w.items()) + " }"
   s = str(w).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
   s = "".join(ch if ord(ch) >= 32 and ord(ch) != 127 else "\\u%04x" % ord(ch) for ch in s)
   return '"%s"' % s


def schluessel(k):
   return k if re.match(r"^[A-Za-z0-9_-]+$", str(k)) else wert(str(k))


def _tabellenliste(v):
   return isinstance(v, list) and len(v) > 0 and all(isinstance(x, dict) for x in v)


def _block(d, pfad, zeilen):
   """Schreibt eine Tabelle: erst einfache Werte, dann Untertabellen und Tabellenlisten (TOML verlangt diese Reihenfolge).
      Writes one table: plain values first, then sub-tables and arrays of tables (TOML requires this order)."""
   einfach, tabellen, listen = [], [], []
   for k, v in d.items():
      if isinstance(v, dict):
         tabellen.append((k, v))
      elif _tabellenliste(v):
         listen.append((k, v))
      else:
         einfach.append((k, v))
   for k, v in einfach:
      zeilen.append("%s = %s" % (schluessel(k), wert(v)))
   for k, v in tabellen:
      p = pfad + [schluessel(k)]
      zeilen += ["", "[%s]" % ".".join(p)]
      _block(v, p, zeilen)
   for k, v in listen:
      p = pfad + [schluessel(k)]
      for eintrag in v:
         zeilen += ["", "[[%s]]" % ".".join(p)]
         _block(eintrag, p, zeilen)


def dumps(d, kopf=None):
   """dict als TOML-Text; kopf = Kommentarzeilen am Anfang. / dict as TOML text; kopf = leading comments."""
   zeilen = ["# " + z if z else "#" for z in (kopf or [])]
   if zeilen:
      zeilen.append("")
   _block(d, [], zeilen)
   while zeilen and zeilen[0] == "":
      zeilen.pop(0)
   return "\n".join(zeilen) + "\n"
