#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.4: prüft die Bezugsquellen ([[bezugsquellen]]) aller Treiberdateien – nur von Hand
# aufgerufen (Entwicklerwerkzeug), das Programm selbst fragt nie das Netz ab. Geprüft wird der INHALT: Dateianfang
# (%PDF, PK, MZ) bzw. Inhaltstyp, nie nur der HTTP-Status – manche Server (z. B. elv-downloads.de) liefern 200 mit
# ihrer 404-Seite (Hinweis des Zwillings Nr. 233). Ergebnis nur als Liste; die Treiberdateien ändert es nicht.
# Aufruf: python3 werkzeuge/bezugsquellen_pruefen.py --netz   (ohne --netz: nur Übersicht, kein Netzzugriff)
# 0.9.4: checks the sources of all driver files – called by hand only (developer tool), the program never accesses the
# network. The CONTENT is checked (file start or content type), never the HTTP status alone. Lists results only.
# Call: python3 werkzeuge/bezugsquellen_pruefen.py --netz   (without --netz: overview only, no network access)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os, sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))

# Dateianfänge je Dateityp / file signatures per file type
ANFAENGE = {"pdf": (b"%PDF",), "zip": (b"PK\x03\x04", b"PK\x05\x06"), "exe": (b"MZ",)}
# Wörter einer Fehlerseite (klein) / words of an error page (lower case)
FEHLERSEITE = (b"404", b"not found", b"nicht gefunden", b"seite existiert nicht", b"page not found")


def inhalt_passt(dateityp, kopf, inhaltstyp=""):
   """True, wenn der Dateianfang (bzw. bei html der Inhaltstyp) zum erwarteten Dateityp paßt und keine Fehlerseite ist;
   ohne dateityp: alles außer einer erkennbaren Fehlerseite. / True if the file start (or for html the content type)
   fits the expected type and it is no error page; without a type: anything but a recognisable error page."""
   kopf = kopf or b""
   it = (inhaltstyp or "").lower()
   if dateityp in ANFAENGE:
      return any(kopf.startswith(a) for a in ANFAENGE[dateityp])
   klein = kopf[:4096].lower()
   fehler = b"<title" in klein and any(w in klein.split(b"</title>")[0] for w in FEHLERSEITE)
   if dateityp == "html":
      return ("html" in it or klein.lstrip().startswith((b"<!doctype html", b"<html"))) and not fehler
   if any(kopf.startswith(a) for v in ANFAENGE.values() for a in v):
      return True
   return not fehler


def quellen():
   """(Treiber, Bezugsquelle) aller Treiber und Gerätebeschreibungen. / (driver, source) of all drivers."""
   from pyalc7t import treiberdatei as TD
   for b in list(TD.alle(True)[0]) + list(TD.handgeraete()):
      for e in b.daten.get("bezugsquellen") or []:
         if isinstance(e, dict) and e.get("url"):
            yield b.schluessel, e


def holen(url, n=8192):
   """Erste n Bytes und Inhaltstyp. / first n bytes and content type."""
   import urllib.request
   r = urllib.request.Request(url, headers={"User-Agent": "akku-werkzeug-bezugsquellen", "Range": "bytes=0-%d" % (n - 1)})
   with urllib.request.urlopen(r, timeout=30) as a:
      return a.read(n), a.headers.get("Content-Type", "")


def main(argv):
   """Bezugsquellen auflisten; mit --netz abrufen und den Inhalt prüfen. 1 = Fehler.
   list the sources; with --netz fetch them and check the content. 1 = errors."""
   netz = "--netz" in argv
   schlecht = 0
   for s, e in quellen():
      if not netz:
         print("%-22s %-5s %s" % (s, e.get("dateityp", "–"), e["url"]))
         continue
      try:
         kopf, it = holen(e["url"])
         ok = inhalt_passt(e.get("dateityp"), kopf, it)
      except Exception as x:
         ok, it = False, str(x)
      schlecht += not ok
      print("%s  %-22s %-5s %s (%s)" % ("OK  " if ok else "FEHL", s, e.get("dateityp", "–"), e["url"], it))
   return 1 if schlecht else 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
