#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Verweise in den Handbuch-PDFs richtigstellen und prüfen.
# Mac app 0.9.4: fix and check the links in the manual PDFs.
#
# Chrome schreibt jeden Verweis, der nicht auf einen Anker derselben Druckdatei zeigt, als absoluten
# „file:///…“-Verweis auf den Bau-Rechner in das PDF (bei Anwendern ins Leere, dazu Benutzer- und Ordnername in
# der Datei). Dieses Werkzeug ersetzt nach dem Bau
#   – Verweise auf dasselbe Handbuch durch PDF-interne Sprünge (/Dest auf das benannte Ziel),
#   – Verweise auf ein anderes Handbuch durch einen relativen Sprung in dessen PDF gleicher Sprache
#     (/GoToR mit „../<ordner>/<Dateiname>.pdf“ und benanntem Ziel, wie im Programmpaket unter Manual/),
# und prüft danach jede PDF: keine file://-Verweise, keine absoluten Pfade (/Users/, /private/, C:\ …), jedes interne
# und jedes fremde Sprungziel vorhanden. Webverweise (http/https/mailto) bleiben, wie sie sind.
# Chrome writes every link that does not point to an anchor of the same print file as an absolute "file:///…"
# link to the build machine. This tool replaces, after the build, links to the same manual with PDF-internal jumps
# (/Dest to the named destination) and links to another manual with a relative jump into its PDF of the same
# language (/GoToR with "../<folder>/<file name>.pdf" and a named destination, as in the program package under
# Manual/), then checks every PDF: no file:// links, no absolute paths, every internal and remote destination
# present. Web links (http/https/mailto) stay as they are.
#
# Mac-App 0.9.4: Weitergabe-Kopien (Archiv/Webserver und GitHub, je ein flacher Ordner ohne Manual/-Unterordner):
# dort gingen die /GoToR-Sprünge ins Leere. „--weitergabe“ erzeugt umbenannte Kopien, in denen jeder Sprung in ein
# anderes Handbuch auf den Downloadbereich im Netz zeigt (/URI, DOWNLOAD_URL, bleibt über alle Fassungen gleich);
# interne Sprünge und Webverweise bleiben. Die Prüfung verlangt dort: kein /GoToR, kein file://, kein absoluter Pfad.
# Mac app 0.9.4: hand-out copies (archive/web server and GitHub, each a flat folder without Manual/ sub-folders):
# there the /GoToR jumps led nowhere. "--weitergabe" makes renamed copies in which every jump into another manual
# points to the download area on the web (/URI, DOWNLOAD_URL, stays the same across versions); internal jumps and web
# links stay. The check requires there: no /GoToR, no file://, no absolute path.
#
# Werkzeug: qpdf (JSON-Ausgabe und --update-from-json), kein zusätzliches Python-Paket.
# Tool: qpdf (JSON output and --update-from-json), no additional Python package.
#
# Aufruf / usage:
#   pdf_verweise.py <Manual-Ordner>            alle Handbuch-PDFs richtigstellen und prüfen / fix and check all
#   pdf_verweise.py <Manual-Ordner> --nur lexikon   nur diese Ordner / only these folders
#   pdf_verweise.py --pruefen <PDF> [<PDF> …]  nur prüfen / check only
#   pdf_verweise.py --weitergabe <Manual-Ordner> <Archiv-Ordner> [<GitHub-Ordner>]
#        Weitergabe-Kopien „Mathias Akku-Werkzeug Ver. <x> <Titel>[ EN] <JJJJ-MM>-#00-00#.pdf“ bzw.
#        „Akku-Werkzeug-<x>-<Titel>-DE|EN.pdf“ erzeugen und prüfen / make and check the hand-out copies
# Rückgabe 0 = in Ordnung, 1 = Fehler (Bau scheitert). / exit 0 = fine, 1 = error (build fails).
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

NAME = "Mathias Akku-Werkzeug"
# DE: Mac-App 0.9.4: Downloadbereich für handbuchübergreifende Verweise in den Weitergabe-Kopien (einzige Stelle;
#     die Dateipfade darin ändern sich je Fassung, der Bereich bleibt).
# EN: Mac app 0.9.4: download area for cross-manual links in the hand-out copies (only place; the file paths in it
#     change with every version, the area stays).
DOWNLOAD_URL = "https://www.telefonanleitungen.de/downloads/Verschiedenes/Mathias%20Akku-Werkzeug"
# DE: Handbuch-Ordner → Titel im Dateinamen (wie pyalc7tmain.HANDBUCH_TITEL, Test hält beides gleich)
# EN: manual folder → title in the file name (as pyalc7tmain.HANDBUCH_TITEL, a test keeps both equal)
TITEL = {"bedienung": "Bedienungsanleitung", "einrichtung": "Einrichtung und Verwaltung",
         "schnittstellen": "Schnittstellen und Treiber", "lexikon": "Ladelexikon"}
# DE: HTML-Quelle eines Handbuchs (auch die Druckkopien .pdfdruck_/.pdfvorlage_) / EN: HTML source of a manual
QUELLE = re.compile(r"^(?:\.pdf(?:druck|vorlage)_)?(?P<o>[a-z]+)\.(?P<s>de|en)\.html$")
# DE: „file:/…“-Verweis (nicht das Wort „file:“ im Text, z. B. „Stand-alone file: …“) / EN: a "file:/…" link
DATEI_URL = re.compile(r"file:/", re.I)
WEB = ("http://", "https://", "mailto:")
# DE: absolute lokale Pfade, die in keiner PDF stehen dürfen / EN: absolute local paths not allowed in any PDF
ABSOLUT = re.compile(r"/Users/|^/(?:private|tmp|var|home|Volumes|Applications)/|^[A-Za-z]:[\\/]|^\\\\", re.I)


def pdf_muster(ordner, sprache):
   """Dateinamen-Muster „<Name> <Titel> V <Fassung>[ [EN]] <JJJJ-MM>.pdf“. / file name pattern."""
   return re.compile(r"^%s %s V (\d+(?:\.\d+)*)%s (\d{4}-\d{2})\.pdf$" % (
      re.escape(NAME), re.escape(TITEL[ordner]), re.escape(" [EN]" if sprache == "en" else "")))


def handbuch_pdfs(manual):
   """{(ordner, sprache): Pfad} der jüngsten Handbuch-PDFs unter <Manual>/<ordner>/.
   newest manual PDF per (folder, language)."""
   aus = {}
   for o in TITEL:
      d = os.path.join(manual, o)
      if not os.path.isdir(d):
         continue
      for sp in ("de", "en"):
         m = pdf_muster(o, sp)
         treffer = []
         for n in os.listdir(d):
            t = m.match(n)
            if t:
               treffer.append(((tuple(int(x) for x in t.group(1).split(".")), t.group(2)), n))
         if treffer:
            aus[(o, sp)] = os.path.join(d, max(treffer)[1])
   return aus


def _qpdf():
   """Pfad zu qpdf (PATH, /usr/local, /opt/homebrew); fehlt es, wird abgebrochen.
   path to qpdf (PATH, /usr/local, /opt/homebrew); exits if it is missing."""
   q = shutil.which("qpdf") or ("/usr/local/bin/qpdf" if os.path.exists("/usr/local/bin/qpdf") else None)
   if not q and os.path.exists("/opt/homebrew/bin/qpdf"):
      q = "/opt/homebrew/bin/qpdf"
   if not q:
      raise SystemExit("qpdf fehlt / qpdf missing (brew install qpdf)")
   return q


def lesen(pfad):
   """Alle Objekte der PDF als qpdf-JSON (Version 2). / all objects of the PDF as qpdf JSON (version 2)."""
   r = subprocess.run([_qpdf(), "--json=2", "--json-key=qpdf", "--", pfad], capture_output=True, text=True)
   if r.returncode not in (0, 3):
      raise RuntimeError("qpdf %s: %s" % (pfad, r.stderr.strip()))
   return json.loads(r.stdout)["qpdf"][1]


def _text(v):
   """qpdf-JSON-Zeichenkette → Text („u:…“ Unicode, „b:…“ Bytes hex), sonst unverändert.
   qpdf JSON string → text, else as is."""
   if isinstance(v, str):
      if v.startswith("u:"):
         return v[2:]
      if v.startswith("b:"):
         try:
            return bytes.fromhex(v[2:]).decode("latin-1")
         except ValueError:
            return v
   return v


def _wert(objekte, v):
   """Einen indirekten Verweis „n 0 R“ auflösen, sonst den Wert selbst.
   resolve an indirect reference, else the value itself."""
   if isinstance(v, str) and re.match(r"^\d+ \d+ R$", v):
      return objekte.get("obj:" + v, {}).get("value")
   return v


def ziele(objekte):
   """Benannte Ziele der PDF (/Dests im Katalog und /Names /Dests-Baum). / named destinations of the PDF."""
   aus = set()
   for v in objekte.values():
      w = v.get("value")
      if not (isinstance(w, dict) and w.get("/Type") == "/Catalog"):
         continue
      d = _wert(objekte, w.get("/Dests"))
      if isinstance(d, dict):
         aus.update(k[1:] for k in d if k.startswith("/"))
      namen = _wert(objekte, w.get("/Names"))
      if isinstance(namen, dict):
         stapel = [_wert(objekte, namen.get("/Dests"))]
         while stapel:
            k = stapel.pop()
            if not isinstance(k, dict):
               continue
            n = k.get("/Names") or []
            aus.update(_text(n[i]) for i in range(0, len(n), 2))
            stapel.extend(_wert(objekte, x) for x in k.get("/Kids") or [])
   return aus


def _name_aus(anker):
   """Anker aus der URL (Prozent-Kodierung aufgelöst). / anchor from the URL (percent-decoded)."""
   return urllib.parse.unquote(anker)


def _pdf_name(s):
   """Text als qpdf-JSON-Name (Sonderzeichen als #xx). / text as qpdf JSON name (special characters as #xx)."""
   return "/" + "".join(c if (c.isascii() and (c.isalnum() or c in "-_.")) else
                        "".join("#%02X" % b for b in c.encode("utf-8")) for c in s)


def umschreiben(pfad, ordner, sprache, pdfs):
   """file://-Verweise einer Handbuch-PDF ersetzen; gibt (intern, andere_pdf, web, fehler) zurück.
   replace the file:// links of a manual PDF; returns (internal, other_pdf, web, errors)."""
   objekte = lesen(pfad)
   neu, fehler = {}, []
   intern = fremd = web = 0
   for k, v in objekte.items():
      w = v.get("value")
      if not (isinstance(w, dict) and w.get("/Subtype") == "/Link"):
         continue
      a = _wert(objekte, w.get("/A"))
      if not (isinstance(a, dict) and a.get("/S") == "/URI"):
         continue
      uri = _text(a.get("/URI"))
      if uri.lower().startswith(WEB):
         web += 1
         continue
      if not DATEI_URL.match(uri):
         fehler.append("%s: unbekannter Verweis / unknown link %s" % (os.path.basename(pfad), uri))
         continue
      teile = urllib.parse.urlsplit(uri)
      datei = os.path.basename(urllib.parse.unquote(teile.path))
      m = QUELLE.match(datei)
      if not m or m.group("o") not in TITEL:
         fehler.append("%s: file://-Verweis ohne Handbuch-Ziel / file:// link without manual target: %s"
                       % (os.path.basename(pfad), datei))
         continue
      o, sp, anker = m.group("o"), m.group("s"), _name_aus(teile.fragment)
      w2 = {x: y for x, y in w.items() if x not in ("/A", "/Dest")}
      if (o, sp) == (ordner, sprache):
         # DE: dasselbe Handbuch → interner Sprung (ohne Anker: erste Seite) / EN: same manual → internal jump
         if anker:
            w2["/Dest"] = _pdf_name(anker)
         else:
            seiten = _erste_seite(objekte)
            w2["/Dest"] = [seiten, "/Fit"]
         intern += 1
      else:
         ziel = pdfs.get((o, sp))
         if not ziel:
            fehler.append("%s: PDF für / PDF for %s.%s fehlt / missing" % (os.path.basename(pfad), o, sp))
            continue
         rel = "../%s/%s" % (o, os.path.basename(ziel))
         w2["/A"] = {"/S": "/GoToR", "/Type": "/Action", "/NewWindow": False,
                     "/F": {"/Type": "/Filespec", "/F": "u:" + rel, "/UF": "u:" + rel},
                     "/D": _pdf_name(anker) if anker else [0, "/Fit"]}
         fremd += 1
      neu[k] = {"value": w2}
   if neu and not fehler:
      _schreiben(pfad, neu)
   return intern, fremd, web, fehler


def weitergabe_namen(ordner, sprache, fassung, datum):
   """(Archivname, GitHub-Name) einer Weitergabe-Kopie. / (archive name, GitHub name) of a hand-out copy."""
   t = TITEL[ordner]
   archiv = "%s Ver. %s %s%s %s-#00-00#.pdf" % (NAME, fassung, t, " EN" if sprache == "en" else "", datum)
   github = "Akku-Werkzeug-%s-%s-%s.pdf" % (fassung, t.replace(" ", "-"), sprache.upper())
   return archiv, github


def fuer_weitergabe(quelle, ziel):
   """Kopie einer (schon richtiggestellten) Handbuch-PDF mit /GoToR → /URI DOWNLOAD_URL schreiben.
   Gibt (umgeschrieben, fehler) zurück; file://-Verweise in der Quelle sind ein Fehler (erst richtigstellen).
   write a copy of an (already fixed) manual PDF with /GoToR → /URI DOWNLOAD_URL; returns (rewritten, errors)."""
   objekte = lesen(quelle)
   neu, fehler = {}, []
   b = os.path.basename(quelle)
   for k, v in objekte.items():
      w = v.get("value")
      if not (isinstance(w, dict) and w.get("/Subtype") == "/Link"):
         continue
      a = _wert(objekte, w.get("/A"))
      if not isinstance(a, dict):
         continue
      if a.get("/S") == "/URI" and DATEI_URL.match(_text(a.get("/URI")) or ""):
         fehler.append("%s: file://-Verweis, erst richtigstellen / file:// link, fix first" % b)
      elif a.get("/S") == "/GoToR":
         w2 = {x: y for x, y in w.items() if x not in ("/A", "/Dest")}
         w2["/A"] = {"/S": "/URI", "/Type": "/Action", "/URI": "u:" + DOWNLOAD_URL}
         neu[k] = {"value": w2}
   if not fehler:
      if neu:
         _schreiben(quelle, neu, ziel)
      else:
         shutil.copyfile(quelle, ziel)
   return len(neu), fehler


def _erste_seite(objekte):
   """Verweis auf die erste Seite. / reference to the first page."""
   for v in objekte.values():
      w = v.get("value")
      if isinstance(w, dict) and w.get("/Type") == "/Catalog":
         p = _wert(objekte, w.get("/Pages"))
         while isinstance(p, dict) and p.get("/Kids"):
            erst = p["/Kids"][0]
            q = _wert(objekte, erst)
            if isinstance(q, dict) and q.get("/Type") == "/Page":
               return erst
            p = q
   raise RuntimeError("keine Seite / no page")


def _schreiben(pfad, neu, ziel=None):
   """Geänderte Objekte mit qpdf --update-from-json übernehmen (Datei wird ersetzt, oder Kopie nach ziel).
   apply changed objects (the file is replaced, or a copy written to ziel)."""
   with tempfile.TemporaryDirectory(prefix="pdf_verweise_") as t:
      j = os.path.join(t, "neu.json")
      aus = os.path.join(t, "aus.pdf")
      with open(j, "w", encoding="utf-8") as fh:
         json.dump({"qpdf": [{"jsonversion": 2, "pushedinheritedpageresources": False,
                              "calledgetallpages": False, "maxobjectid": 0}, neu]}, fh)
      r = subprocess.run([_qpdf(), pfad, "--update-from-json=" + j, "--object-streams=generate", aus],
                         capture_output=True, text=True)
      if r.returncode not in (0, 3):
         raise RuntimeError("qpdf --update-from-json %s: %s" % (pfad, r.stderr.strip()))
      shutil.copyfile(aus, ziel or pfad)


def _zeichenketten(x):
   """Alle Zeichenketten eines qpdf-JSON-Werts (ohne Datenströme). / all strings of a qpdf JSON value."""
   if isinstance(x, dict):
      for y in x.values():
         yield from _zeichenketten(y)
   elif isinstance(x, list):
      for y in x:
         yield from _zeichenketten(y)
   elif isinstance(x, str) and x[:2] in ("u:", "b:"):
      yield _text(x)


def pruefen(pfad, fremde_ziele=None, weitergabe=False):
   """Eine PDF prüfen; gibt (zahlen, fehler) zurück. fremde_ziele: Funktion Pfad → benannte Ziele (für GoToR).
   weitergabe: Weitergabe-Kopie – jedes /GoToR ist ein Fehler, „download“ zählt die Verweise auf DOWNLOAD_URL.
   check one PDF; returns (counts, errors). fremde_ziele: function path → named destinations (for GoToR).
   weitergabe: hand-out copy – every /GoToR is an error, "download" counts the links to DOWNLOAD_URL."""
   objekte = lesen(pfad)
   eigene = ziele(objekte)
   b = os.path.basename(pfad)
   fehler = []
   zahl = {"intern": 0, "andere_pdf": 0, "web": 0, "file": 0, "download": 0}
   # DE: keine Zeichenkette (Verweise, Dateiangaben, Metadaten …) mit file: oder absolutem Pfad
   # EN: no string (links, file specs, metadata …) with file: or an absolute path
   for k, v in objekte.items():
      w = v.get("value")
      for s in _zeichenketten(w):
         if DATEI_URL.search(s):
            zahl["file"] += 1
            fehler.append("%s %s: file://-Verweis / file:// link: %s" % (b, k, s))
         elif ABSOLUT.search(s):
            fehler.append("%s %s: absoluter Pfad / absolute path: %s" % (b, k, s))
      if not (isinstance(w, dict) and w.get("/Subtype") == "/Link"):
         continue
      d = w.get("/Dest")
      a = _wert(objekte, w.get("/A"))
      if isinstance(a, dict) and a.get("/S") == "/GoTo":
         d = a.get("/D")
      if d is not None:
         zahl["intern"] += 1
         n = d if isinstance(d, str) else None
         if n and (n.startswith("/") or n[:2] in ("u:", "b:")):
            n = n[1:] if n.startswith("/") else _text(n)
            if _entname(n) not in eigene and n not in eigene:
               fehler.append("%s: internes Ziel fehlt / internal destination missing: %s" % (b, n))
         continue
      if not isinstance(a, dict):
         continue
      if a.get("/S") == "/URI":
         u = _text(a.get("/URI"))
         if u == DOWNLOAD_URL:
            zahl["download"] += 1
         elif u.lower().startswith(WEB):
            zahl["web"] += 1
         else:
            fehler.append("%s: Verweis ist kein Webverweis / link is not a web link: %s" % (b, u))
      elif a.get("/S") == "/GoToR":
         zahl["andere_pdf"] += 1
         if weitergabe:
            fehler.append("%s: GoToR in Weitergabe-Kopie / GoToR in hand-out copy" % b)
            continue
         f = _wert(objekte, a.get("/F"))
         rel = _text(f.get("/UF") or f.get("/F")) if isinstance(f, dict) else _text(f)
         if not rel or os.path.isabs(rel) or re.match(r"^[A-Za-z]:", rel):
            fehler.append("%s: GoToR ohne relativen Dateinamen / without relative file name: %s" % (b, rel))
            continue
         ziel = os.path.normpath(os.path.join(os.path.dirname(pfad), rel))
         if not os.path.isfile(ziel):
            fehler.append("%s: Ziel-PDF fehlt / target PDF missing: %s" % (b, rel))
            continue
         dd = a.get("/D")
         if isinstance(dd, str) and fremde_ziele is not None:
            n = dd[1:] if dd.startswith("/") else _text(dd)
            fz = fremde_ziele(ziel)
            if _entname(n) not in fz and n not in fz:
               fehler.append("%s: Ziel fehlt in / destination missing in %s: %s" % (b, os.path.basename(ziel), n))
   return zahl, fehler


def _entname(n):
   """Die #xx-Kodierung eines PDF-Namens auflösen. / decode the #xx encoding of a PDF name."""
   try:
      return re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]),
                    n.encode("latin-1", "surrogatepass")).decode("utf-8")
   except (UnicodeError, ValueError):
      return n


def _ziel_speicher():
   """Liefert hole(pfad): Sprungziele eines PDFs, je Datei nur einmal gelesen.
   returns hole(pfad): the destinations of a PDF, read only once per file."""
   cache = {}

   def hole(p):
      """Sprungziele des PDFs aus dem Zwischenspeicher. / destinations of the PDF from the cache."""
      if p not in cache:
         cache[p] = ziele(lesen(p))
      return cache[p]
   return hole


def alle(manual, nur=None):
   """Alle Handbuch-PDFs unter <Manual> richtigstellen und prüfen; nur: Ordnernamen (z. B. ["lexikon"]).
   fix and check all manual PDFs under <Manual>; nur: folder names (e.g. ["lexikon"])."""
   pdfs = handbuch_pdfs(manual)
   eigene = {k: p for k, p in pdfs.items() if nur is None or k[0] in nur}
   if not eigene:
      print("FEHLER / ERROR: keine Handbuch-PDFs / no manual PDFs in", manual)
      return 1
   fehler = []
   for (o, sp), p in sorted(eigene.items()):
      i, f, w, e = umschreiben(p, o, sp, pdfs)
      fehler += e
      print("umgeschrieben / rewritten: %s (intern %d, andere PDF / other PDF %d, Web %d)"
            % (os.path.basename(p), i, f, w))
   return _bericht(sorted(eigene.values()), fehler)


def _bericht(pfade, fehler=()):
   """Prüft die PDFs, druckt Fehler und Summen je Verweisart; 1 = Fehler.
   checks the PDFs, prints errors and totals per link kind; 1 = errors."""
   fehler = list(fehler)
   hole = _ziel_speicher()
   summe = {"intern": 0, "andere_pdf": 0, "web": 0, "file": 0, "download": 0}
   for p in pfade:
      z, e = pruefen(p, hole)
      fehler += e
      for k in summe:
         summe[k] += z[k]
   for x in fehler:
      print("FEHLER / ERROR:", x)
   print("Verweise geprüft / links checked: %d PDF, intern %d, andere PDF / other PDF %d, Web %d, "
         "Download-Bereich / download area %d, file:// %d" % (len(pfade), summe["intern"], summe["andere_pdf"],
                                                             summe["web"], summe["download"], summe["file"]))
   return 1 if fehler else 0


def weitergabe(manual, archiv, github=None):
   """Weitergabe-Kopien aller Handbuch-PDFs unter <Manual> nach <archiv> (und <github>) schreiben und prüfen.
   Die Quellen bleiben unverändert. / write and check the hand-out copies; the sources stay unchanged."""
   pdfs = handbuch_pdfs(manual)
   if not pdfs:
      print("FEHLER / ERROR: keine Handbuch-PDFs / no manual PDFs in", manual)
      return 1
   fehler, aus = [], []
   for (o, sp), p in sorted(pdfs.items()):
      m = pdf_muster(o, sp).match(os.path.basename(p))
      quell_zahl = pruefen(p)[0]
      a_name, g_name = weitergabe_namen(o, sp, m.group(1), m.group(2))
      os.makedirs(archiv, exist_ok=True)
      a = os.path.join(archiv, a_name)
      n, e = fuer_weitergabe(p, a)
      fehler += e
      if e:
         continue
      # DE: Kopie prüfen: keine GoToR mehr, jeder fremde Sprung = DOWNLOAD_URL, Web und intern unverändert
      # EN: check the copy: no GoToR left, every foreign jump = DOWNLOAD_URL, web and internal unchanged
      z, e = pruefen(a, weitergabe=True)
      fehler += e
      soll = quell_zahl["download"] + quell_zahl["andere_pdf"]
      if (z["download"], z["web"], z["intern"]) != (soll, quell_zahl["web"], quell_zahl["intern"]):
         fehler.append("%s: Verweiszahl weicht ab / link count differs: %s statt / instead of %s"
                       % (a_name, z, quell_zahl))
      aus.append(a)
      print("Weitergabe / hand-out: %s (Download-Bereich / download area %d, intern %d, Web %d)"
            % (a_name, n, z["intern"], z["web"]))
      if github:
         os.makedirs(github, exist_ok=True)
         shutil.copyfile(a, os.path.join(github, g_name))
         aus.append(os.path.join(github, g_name))
   for x in fehler:
      print("FEHLER / ERROR:", x)
   print("Weitergabe-Kopien / hand-out copies: %d, Fehler / errors %d" % (len(aus), len(fehler)))
   return 1 if fehler else 0


def main(argv):
   """Befehlszeile: Ordner, --nur, --pruefen oder --weitergabe; 2 = falscher Aufruf.
   command line: folder, --nur, --pruefen or --weitergabe; 2 = wrong usage."""
   if len(argv) >= 2 and argv[0] == "--pruefen":
      return _bericht(argv[1:])
   if len(argv) in (3, 4) and argv[0] == "--weitergabe" and os.path.isdir(argv[1]):
      return weitergabe(*argv[1:])
   if len(argv) == 1 and os.path.isdir(argv[0]):
      return alle(argv[0])
   if len(argv) == 3 and argv[1] == "--nur" and os.path.isdir(argv[0]):
      return alle(argv[0], argv[2].split(","))
   print("pdf_verweise.py <Manual-Ordner> [--nur ordner,…] | --pruefen <PDF> … | "
         "--weitergabe <Manual-Ordner> <Archiv-Ordner> [<GitHub-Ordner>]")
   return 2


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
