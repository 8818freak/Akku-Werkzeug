#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Bau-Werkzeug „Linkliste“ – sammelt alle externen Links aus Software und Doku, erzeugt aus dem
# Ergebnis von links_archivieren.py die Zuordnung src/pyalc7t/akkuvorlagen/archivlinks.toml (Original → Wayback)
# und die Übersicht Doku/Linkliste_<Fassung>.md. NUR für den Bau, ohne Netz (das Netz fragt links_archivieren.py).
# Mac app 0.9.2: build tool "link list" – collects all external links from software and docs, builds the mapping
# archivlinks.toml (original → Wayback) and the overview Doku/Linkliste_<version>.md from the result of
# links_archivieren.py. Build use ONLY, no network (links_archivieren.py does the network part).
#
# Aufruf / usage:
#   venv/bin/python3 werkzeuge/linkliste_erzeugen.py sammeln LISTE.tsv
#   venv/bin/python3 werkzeuge/links_archivieren.py --datei LISTE.tsv --json ERG.json --fortsetzen --sichern
#   venv/bin/python3 werkzeuge/linkliste_erzeugen.py schreiben LISTE.tsv ERG.json [--fassung 0.9.2]
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import argparse
import glob
import json
import os
import re
import sys
import time
import tomllib
import urllib.parse

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.normpath(os.path.join(HIER, ".."))
sys.path.insert(0, HIER)
import links_archivieren as LA     # noqa: E402

ZUORDNUNG = os.path.join(WURZEL, "src", "pyalc7t", "akkuvorlagen", "archivlinks.toml")

# Eigene, Beispiel-, Lizenz- und Kennungsadressen bleiben unverändert (werden nicht archiviert)
# own, example, licence and identifier addresses stay unchanged (not archived)
AUSGENOMMEN_HOSTS = ("doi.org", "creativecommons.org", "telefonanleitungen.de", "akkuwerkzeug.local", "localhost",
                     "example.org", "example.com", "w3.org", "schemas.openxmlformats.org", "gnu.org", "apple.com")
AUSGENOMMEN_PRAEFIX = ("https://github.com/8818freak/", "http://127.", "http://192.0.2.", "http://192.168.",
                       "http://10.", "https://github.com/%s")
# Händler/Distributoren (Notnagel) und Foren/Sonstiges; alles andere gilt als Hersteller
# dealers/distributors (last resort) and forums/other; everything else counts as manufacturer
HAENDLER = ("farnell.com", "rs-online.com", "digikey.com", "conrad.com", "conrad.de", "shopify.com",
            "rapidonline.com", "datasheets.com", "batteryjunction.com", "akkuman.de", "nkon.nl", "orbtronic.com",
            "elfa.nl", "gobatteries.co.uk", "moll-batterien.de", "euromoto85.com", "piekarz.pl", "akumulator.si",
            "autofix.nu", "aceongroup.com", "cloudinary.com", "mouser.com", "reichelt.de", "voelkner.de",
            "batterien24.de", "akkuteile.de", "batteryspace.com", "powerstream.com",
            "tme.eu", "pollin.de", "ebay.de", "amazon.de", "alibaba.com", "aliexpress.com", "batteryupgrade.de")
SONSTIGE = ("mikrocontroller.net", "ti.com", "hobbielektronika.hu", "jlab.org", "wikipedia.org", "github.com",
            "franksteinberg.de", "zvei.org", "archive.org")

DOKU = ["README.md", "README.de.md", "BAUEN.md", "veroeffentlichung/*.html", "src/pyalc7t/Manual/*/*.html"]
MODULE = ["src/pyalc7t/akkukatalog.py", "src/pyalc7t/texte.py", "src/pyalc7t/sammlungen.py",
          "src/pyalc7t/einrichtung.py", "src/pyalc7t/kopplung.py", "src/pyalc7t/ueber.py",
          "android/src/**/*.java"]
URL_RE = re.compile(r"https?://[^\s\"'<>)`\]\\]+")


def _host(url):
   """Rechnername der Adresse in Kleinbuchstaben. / host name of the address in lower case."""
   return (urllib.parse.urlsplit(url).hostname or "").lower()


def _passt(h, liste):
   """Gehört der Rechner zu einer der Domänen? / does the host belong to one of the domains?"""
   return any(h == x or h.endswith("." + x) for x in liste)


def ausgenommen(url):
   """Ist das eine eigene, eine Beispiel- oder Lizenzadresse oder ein Platzhalter? Die bleiben unverändert.
   is this an own, example or licence address or a placeholder? Those stay unchanged."""
   if "…" in url or "&lt;" in url or "<" in url or "[" in url or "%s" in url:
      return True
   return url.startswith(AUSGENOMMEN_PRAEFIX) or _passt(_host(url), AUSGENOMMEN_HOSTS) or not "." in _host(url)


def ist_archiv(url):
   """Ist die Adresse selbst schon eine Archivadresse? / is the address already an archive address?"""
   return _passt(_host(url), ("archive.org",))


def art(url):
   """Liefert die Art der Quelle: archiv, hersteller, haendler oder sonstige (nach dem Rechnernamen).
   returns the kind of the source: archive, manufacturer, dealer or other (by the host name)."""
   h = _host(url)
   if ist_archiv(url):
      return "archiv"
   if _passt(h, HAENDLER):
      return "haendler"
   if _passt(h, SONSTIGE):
      return "sonstige"
   return "hersteller"


def _rel(p):
   """Pfad relativ zum Projekt. / path relative to the project."""
   return os.path.relpath(p, WURZEL)


def sammeln():
   """[(Datei, Feld, URL)] aller externen Links (ohne Archivadressen, die als Ziel daneben stehen).
   [(file, field, URL)] of all external links (without archive addresses standing next to them as targets)."""
   erg = []
   # Akkuvorlagen: nur angezeigte Felder quelle/quellen / battery templates: only displayed fields
   for p in sorted(glob.glob(os.path.join(WURZEL, "src", "pyalc7t", "akkuvorlagen", "*.toml"))):
      if os.path.basename(p) == "archivlinks.toml":
         continue
      with open(p, "rb") as fh:
         d = tomllib.load(fh)
      for v in d.get("vorlage", []):
         felder = [("quelle", v.get("quelle"))] + [("quellen." + k, u) for k, u in (v.get("quellen") or {}).items()]
         for f, u in felder:
            if isinstance(u, str) and u.startswith(("http://", "https://")) and not ausgenommen(u):
               erg.append((_rel(p), "%s:%s" % (v.get("id", "?"), f), u))
   # Treiberdateien [firmware] / driver files
   for datei, feld, u in LA.links_aus_treibern():
      if not ausgenommen(u):
         erg.append(("src/pyalc7t/treiber/" + datei, feld, u))
   # Module und Doku: Freitext; Archivadressen dort sind Ziele, keine Quellen
   # modules and docs: free text; archive addresses there are targets, not sources
   for muster in MODULE + DOKU:
      for p in sorted(glob.glob(os.path.join(WURZEL, muster), recursive=True)):
         with open(p, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
         for u in URL_RE.findall(text):
            u = u.rstrip(".,;:")
            if ausgenommen(u) or ist_archiv(u):
               continue
            erg.append((_rel(p), "text", u))
   # doppelte Fundstellen je Datei zusammenfassen / merge duplicate occurrences per file
   gesehen, aus = set(), []
   for e in erg:
      if (e[0], e[1], e[2]) not in gesehen:
         gesehen.add((e[0], e[1], e[2]))
         aus.append(e)
   return aus


BIBLIOTHEK = "/Volumes/Medien-1/Bücher/Servicedinge/Ladegeräte und Akkus"
WAYBACK_RE = re.compile(r"^https?://web\.archive\.org/web/(\d{4,14})(?:id_|if_|im_)?/(https?://.+)$")


def herkunft_sammeln(basis=BIBLIOTHEK):
   """Mac-App 0.9.2: Unterlagen aller Fassungen aus den _Herkunft.txt der Bibliothek (nur lesen). Liefert
   [dict(geraet, datei, url, zeitstempel)] – url ist das Original; bei Wayback-Herkunft steht der Zeitstempel dabei.
   Zeilen ohne öffentliche Adresse (z. B. „von Mathias geliefert“) fallen weg.
   0.9.2: documents of all versions from the library's _Herkunft.txt (read only); returns the original URL and,
   for Wayback sources, the timestamp. Lines without a public address are left out."""
   erg = []
   for wurzel, _ordner, dateien in os.walk(basis):
      if "_Herkunft.txt" not in dateien:
         continue
      geraet = os.path.relpath(wurzel, basis)
      with open(os.path.join(wurzel, "_Herkunft.txt"), encoding="utf-8-sig", errors="replace") as fh:
         for n, zeile in enumerate(fh):
            t = zeile.rstrip("\n").split("\t")
            if n == 0 or len(t) < 2:
               continue
            m = URL_RE.search(t[1])
            if not m:
               continue
            u = m.group(0).rstrip(".,;:")
            w = WAYBACK_RE.match(u)
            z = ""
            if w:
               z, u = w.group(1), w.group(2)
               # auf 14 Stellen auffüllen (die Wayback Machine nimmt den nächsten) / pad to 14 digits
               z = (z + "000000")[:14] if len(z) == 8 else z
            if ausgenommen(u) and not w:
               continue
            erg.append(dict(geraet=geraet, datei=t[0].strip(), url=u, zeitstempel=z))
   erg.sort(key=lambda e: (e["geraet"].lower(), _dokart(e["datei"]), _fassung(e["datei"]), e["datei"].lower()))
   return erg


DOKARTEN = (("bau- und bedienungsanleitung", "Bauanleitung"), ("bedienungsanleitung", "Bedienungsanleitung"),
            ("bauanleitung", "Bauanleitung"), ("infosheet", "Infosheet"), ("elvjournal", "ELVjournal"),
            ("journal", "ELVjournal"), ("datenblatt", "Datenblatt"), ("firmware", "Firmware"),
            ("treiber", "Treiber"), ("driver", "Treiber"), ("software", "Software"), ("schaltplan", "Schaltplan"))


def _dokart(name):
   """Dokumentart aus dem Dateinamen (für die Sortierung je Gerät). / document kind from the file name."""
   n = name.lower()
   for k, art_ in DOKARTEN:
      if k in n:
         return art_
   if n.endswith((".zip", ".exe", ".msi", ".dmg", ".apk")):
      return "Software"
   return "Sonstiges"


def _fassung(name):
   """Datum/Fassung aus dem Dateinamen als Sortierschlüssel (JJ-MM oder JJJJ-MM, dann Vx.y), sonst "".
   date/version from the file name as a sort key, else ""."""
   m = re.search(r"(?<!\d)((?:19|20)\d\d)[-_](\d\d)(?!\d)", name) or re.search(r"\b(\d\d)-(\d\d)\b", name)
   d = ""
   if m and m.group(2) != "00":            # „00-00“ = Datum unbekannt / date unknown
      j = m.group(1)
      if len(j) == 2:
         j = ("19" if int(j) > 70 else "20") + j
      d = "%s-%s" % (j, m.group(2))
   v = re.search(r"\b[Vv](\d+(?:\.\d+)*)", name)
   return d + (" V%s" % ".".join("%04d" % int(x) for x in v.group(1).split(".")) if v else "")


# --------------------------------------------------------------------------------- ELVjournal-Fachbeiträge
# Mac-App 0.9.2: Rangfolge – (1) offizielle ELV-Adresse (Fachbeitragsseite de.elv.com/p/…-P2xxxxx, Artikel- oder
# Heft-PDF auf media.elv.com; ELV bietet alle Hefte 1979–2025 selbst frei an) samt Wayback-Kopie, (2) zusätzlich als
# weitere Archivkopie die Heftdatei im archive.org-Item „elvjournal-archiv“ (laut Beschreibung Kopie genau dieses
# offiziellen ELV-Archivs), (3) sonst nur die Heftangabe. Andere Heft-Uploads werden nicht verlinkt.
# 0.9.2: ranking – (1) official ELV address plus Wayback copy, (2) additionally the issue file in the archive.org
# item "elvjournal-archiv" (a copy of the official ELV archive), (3) otherwise the issue reference only.
ARTIKEL_PRAEFIXE = ("de.elv.com/p/akku-lade-center", "de.elv.com/p/akku-lade-mess", "de.elv.com/p/alc",
                    "de.elv.com/p/pmess", "de.elv.com/p/chargeeasy")
# Seiten-Kennung → (Geräteordner der Bibliothek, Reihe) / page slug → (device folder, series)
# DE: „ChargeEasy für das ALC 3000 PC“ (ab ELVjournal 2/2009) ist eine eigene Reihe – vor dem allgemeinen Muster.
# EN: "ChargeEasy für das ALC 3000 PC" (from ELVjournal 2/2009) is a separate series – before the general pattern.
ARTIKEL_GERAETE = ((r"chargeeasy|charge-easy", "ELV/ALC 3000 PC", "ChargeEasy"), (r"alc-?3000", "ELV/ALC 3000 PC", ""), (r"alc-7000-log", "ELV/ALC 7000 Expert", "LOG"),
                   (r"alc-?7000", "ELV/ALC 7000 Expert", ""), (r"alm-7000-win|almwin", "ELV/ALM 7010", ""),
                   (r"alc-?8000|alc-?8500", "ELV/ALC 8000 und 8500", ""), (r"alc-?9000", "ELV/ALC 9000", ""),
                   (r"alc-5000", "ELV/ALC 5000", ""), (r"alc-?100\b", "ELV/ALC 100", ""),
                   (r"alc-?1800", "ELV/ALC 1800 PC", ""), (r"alm-?7002", "ELV/ALM 7002", ""),
                   (r"alm-?7003", "ELV/ALM 7003", ""), (r"alm-?9010", "ELV/ALM 9010 M", ""),
                   (r"alm-?7000", "ELV/ALM 7000", ""), (r"pmess4win", "ELV/PMess4Win", ""))
INOFFIZIELL = ("elvjournal-archiv",)
# Mac-App 0.9.2: Heftangaben, die nicht aus Dateinamen der Bibliothek kommen – aus den Heften selbst ermittelt
# (Inhaltsverzeichnis): (Geräteordner, Reihe, Teil) → "JJJJ_HH_Seite".
# 0.9.2: issue references not derived from library file names – taken from the issues themselves (contents page).
HEFT_NACHTRAG = {
   ("ELV/ALC 3000 PC", "", 1): "2008_04_28", ("ELV/ALC 3000 PC", "", 2): "2008_05_52",
   ("ELV/ALC 3000 PC", "", 3): "2008_06_71", ("ELV/ALC 3000 PC", "", 4): "2009_01_85",
   # DE: ChargeEasy für das ALC 3000 PC, Teil 1/2 und 2/2 (Inhaltsverzeichnis der Hefte 2/2009 und 3/2009).
   # EN: ChargeEasy for the ALC 3000 PC, parts 1/2 and 2/2 (contents pages of issues 2/2009 and 3/2009).
   ("ELV/ALC 3000 PC", "ChargeEasy", 1): "2009_02_21", ("ELV/ALC 3000 PC", "ChargeEasy", 2): "2009_03_43",
}
# Mac-App 0.9.2: Zugang unklar – hat der Rechteinhaber die Datei NICHT klar frei angeboten (z. B. Kopie eines
# Drittanbieters, mögliche Zugangssperre), wird sie in der Linkliste nicht verlinkt, nur aufgeführt.
# 0.9.2: access unclear – if the rights holder did NOT clearly offer the file freely, it is listed without a link.
ZUGANG_UNKLAR = {
   "archive.org/download/manualsonline-id-": "Upload einer Kopie aus dem früheren Portal manualsonline.com; ob der "
                                             "Hersteller die Datei dort frei angeboten hat, ist nicht belegt",
}


def _ohne_link(url):
   """Adresse als Code (GitHub macht daraus keinen Link). / address as code (no autolink on GitHub)."""
   return "`%s`" % url.replace("`", "")


def zugang_unklar(url):
   """Begründung, falls die Adresse bewußt nicht verlinkt wird, sonst "". / reason if deliberately not linked."""
   return next((g for k, g in ZUGANG_UNKLAR.items() if k in url), "")


def _artikel_geraet(text):
   """(Geräteordner, Reihe) zu einer Seiten-/Dateikennung oder None. / (device folder, series) or None."""
   t = text.lower().replace("_", "-")
   for muster, g, reihe in ARTIKEL_GERAETE:
      if re.search(muster, t):
         return g, ("LOG" if "log" in t and g.endswith("7000 Expert") else reihe)
   return None


def artikel_cdx(pause=4.0):
   """Fragt das Wayback-CDX-Verzeichnis nach archivierten ELV-Fachbeitragsseiten (kleine Textantworten,
   höflich mit Pause und Wiederholung bei „Temporarily Offline“). Liefert [(Adresse, Zeitstempel)].
   asks the Wayback CDX index for archived ELV article pages (small text answers, politely with pause and
   retry). returns [(address, timestamp)]."""
   erg = {}
   for p in ARTIKEL_PRAEFIXE:
      for _versuch in range(3):
         try:
            with LA._anfrage("https://web.archive.org/cdx/search/cdx?url=%s&matchType=prefix&fl=original,timestamp"
                             "&filter=statuscode:200&collapse=urlkey&limit=400" % p, timeout=60) as a:
               roh = a.read(400000).decode("utf-8", "replace")
            if "<html" in roh.lower():
               raise ValueError("offline")
            for z in roh.splitlines():
               t = z.split()
               if len(t) == 2 and re.search(r"-P2\d{5}/$", t[0]) and t[0] not in erg:
                  erg[t[0]] = t[1]
            break
         except Exception:
            time.sleep(20)
      time.sleep(pause)
   return sorted(erg.items())


def artikel_pdfs_cdx():
   """Archivierte ELV-Artikel-PDFs (media.elv.com/file/…) aus dem CDX-Verzeichnis: [(Adresse, Zeitstempel)].
   archived ELV article PDFs from the CDX index."""
   for _versuch in range(3):
      try:
         with LA._anfrage("https://web.archive.org/cdx/search/cdx?url=media.elv.com/file/&matchType=prefix"
                          "&output=json&fl=original,timestamp,statuscode&filter=original:.*(alc|alm|akku|lade).*"
                          "&collapse=urlkey&limit=2000", timeout=110) as a:
            d = json.loads(a.read(2000000).decode("utf-8", "replace"))
         return [(r[0], r[1]) for r in d[1:] if r[2] == "200"]
      except Exception:
         time.sleep(30)
   return []


def artikel_item_cdx():
   """Heft-Dateien des Items „elvjournal-archiv“ (archive.org-Metadaten, JSON) und archivierte offizielle
   Heft-PDFs (CDX): ([Pfad], [(Adresse, Zeitstempel)]). / item files and archived official issue PDFs."""
   item, hefte = [], []
   try:
      with LA._anfrage("https://archive.org/metadata/elvjournal-archiv", timeout=60) as a:
         d = json.loads(a.read(3000000).decode("utf-8", "replace"))
      item = [f["name"] for f in d.get("files", []) if f.get("name", "").lower().endswith(".pdf")]
   except Exception:
      pass
   time.sleep(4)
   for _versuch in range(3):
      try:
         with LA._anfrage("https://web.archive.org/cdx/search/cdx?url=media.elv.com/file/elvjournal&matchType=prefix"
                          "&fl=original,timestamp&filter=statuscode:200&collapse=urlkey&limit=1000", timeout=100) as a:
            roh = a.read(400000).decode("utf-8", "replace")
         if "<html" not in roh.lower():
            hefte = [tuple(z.split()) for z in roh.splitlines() if len(z.split()) == 2]
            break
      except Exception:
         pass
      time.sleep(30)
   return item, hefte


ITEM_URL = "https://archive.org/download/elvjournal-archiv/"
ELV_HEFTARCHIV = "https://de.elv.com/elvjournal/alle-ausgaben/"
ELV_HEFTARCHIV_ZS = "20240719182643"


def artikel_sammeln(seiten, pdfs, basis=BIBLIOTHEK, herkunft=None, item=None, hefte=None):
   """Artikel je Gerät: Teile aus den Dateinamen der Bibliothek (Heftangabe), dazu die offizielle ELV-Seite und das
   ELV-Artikel-PDF mit Wayback-Zeitstempel. seiten/pdfs = [(Adresse, Zeitstempel)]. Liefert eine sortierte Liste
   von dict(geraet, reihe, teil, teile, heft, seite, seite_zs, pdf, pdf_zs).
   articles per device: parts from the library file names (issue), plus the official ELV page and the ELV article
   PDF with Wayback timestamp. returns a sorted list."""
   art = {}

   def eintrag(g, reihe, teil):
      return art.setdefault((g, reihe, teil), dict(geraet=g, reihe=reihe, teil=teil, teile=None, heft="", seite="",
                                                   seite_zs="", pdf="", pdf_zs=""))
   # 1. Bibliothek: „… Artikel Teil N … JJJJ_HH_SS“ bzw. „JJJJ-HH“ / library file names
   for wurzel, _o, dateien in os.walk(os.path.join(basis, "ELV")):
      if "Textfassungen" in wurzel:
         continue
      for d in dateien:
         if "artikel" not in d.lower() or not d.lower().endswith(".pdf") or "schaltplan" in d.lower() \
               or "usb-modul" in d.lower():
            continue
         ga = _artikel_geraet(d.replace(" ", "-")) or _artikel_geraet(os.path.relpath(wurzel, basis).replace(" ", "-"))
         if not ga:
            continue
         m = re.search(r"Teil (\d+)", d)
         e = eintrag(ga[0], ga[1], int(m.group(1)) if m else 1)
         h = re.search(r"((?:19|20)\d\d)[_-](\d\d)(?:[_-](\d+))?", d)
         if h and not e["heft"] and "download" not in d.lower():
            e["heft"] = "ELVjournal %d/%s%s" % (int(h.group(2)), h.group(1), (", S. %d ff." % int(h.group(3)))
                                                if h.group(3) else "")
            e["_datum"] = "%s_%s" % (h.group(1), h.group(2))
   # 2. offizielle Seiten / official pages: …-teil-NM-P2xxxxx/
   for u, z in seiten:
      ga = _artikel_geraet(u)
      m = re.search(r"-teil-(\d)(\d)-P(2\d{5})/$", u)
      if not ga or not m:
         continue
      e = eintrag(ga[0], ga[1], int(m.group(1)))
      e.update(teile=int(m.group(2)), seite=u, seite_zs=z, _pnr=m.group(3))
   # 3. offizielle Artikel-PDFs (media.elv.com) – über Datum, Teilnummer oder Seiten-Nummer zugeordnet
   #    official article PDFs – matched by date, part number or page number
   for u, z in pdfs:
      if any(x in u for x in INOFFIZIELL) or "platinenfolie" in u or "schaltplan" in u:
         continue
      name = u.rsplit("/", 1)[-1].lower()
      ga = _artikel_geraet(name)
      if not ga:
         continue
      ziel = None
      dm = re.match(r"((?:19|20)\d\d)_(\d\d)_", name)
      tm = re.search(r"teil(\d+)", name)
      nm = re.match(r"(2\d{5})_", name)
      for e in art.values():
         if (e["geraet"], e["reihe"]) != ga:
            continue
         if (dm and e.get("_datum") == "%s_%s" % (dm.group(1), dm.group(2))) or \
            (tm and not dm and not nm and e["teil"] == int(tm.group(1))) or (nm and e.get("_pnr") == nm.group(1)):
            ziel = e
            break
      if ziel is None and dm:
         continue
      if ziel is not None and not ziel["pdf"]:
         ziel.update(pdf=u, pdf_zs=z)
   # fehlende Teile einer bekannten Reihe als Lücke aufnehmen (nur Heftangabe/„keine offizielle Quelle“)
   # missing parts of a known series as a gap (issue reference only / "no official source")
   for e in list(art.values()):
      for n in range(1, (e["teile"] or 0) + 1):
         eintrag(e["geraet"], e["reihe"], n)["teile"] = e["teile"]
   # Heft-PDFs: offizielle ELV-Datei (media.elv.com/file/elvjournal_NN_JJJJ_komplett.pdf, falls archiviert) und
   # als weitere Archivkopie die Datei im Item „elvjournal-archiv“ (Kopie des offiziellen ELV-Archivs)
   # issue PDFs: official ELV file (if archived) and, as a further archived copy, the file in the item
   for (g, reihe, teil), h in HEFT_NACHTRAG.items():           # Nachtrag / supplement
      e = art.get((g, reihe, teil))
      if e is not None and not e["heft"]:
         j, n, s = h.split("_")
         e.update(heft="ELVjournal %d/%s, S. %d ff." % (int(n), j, int(s)), _datum="%s_%s" % (j, n))
   hefte = dict(hefte or [])
   item = set(item or [])
   for e in art.values():
      e.setdefault("heft_pdf", ""); e.setdefault("heft_pdf_zs", ""); e.setdefault("heft_item", "")
      if not e.get("_datum"):
         continue
      j, n = e["_datum"].split("_")
      u = "https://media.elv.com/file/elvjournal_%s_%s_komplett.pdf" % (n, j)
      if u in hefte:
         e.update(heft_pdf=u, heft_pdf_zs=hefte[u])
      pfad = "%sx/ELVjournal %s_%s.pdf" % (j[:3], j, n)
      if pfad in item:
         e["heft_item"] = ITEM_URL + urllib.parse.quote(pfad)
   aus = []
   for e in art.values():
      aus.append({k: v for k, v in e.items() if not k.startswith("_")})
   aus.sort(key=lambda e: (e["geraet"].lower(), e["reihe"], e["teil"]))
   return aus


def _toml_str(s):
   """TOML-Zeichenkette in Anführungszeichen. / quoted TOML string."""
   return '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')


def zuordnung_schreiben(ergebnisse, pfad=ZUORDNUNG):
   """Schreibt archivlinks.toml: [links] "Original" = "Wayback-Adresse" (bei Dateien die id_-Form).
   archivlinks.toml: [links] "original" = "Wayback address" (id_ form for files)."""
   je = {}
   for e in ergebnisse:
      if e.get("zeitstempel") and not ist_archiv(e["url"]):
         # Adresse aus dem Zeitstempel neu bilden (aktuelle id_-Regel) / rebuild from the timestamp (current id_ rule)
         je[e["url"]] = LA.archivadresse(e["zeitstempel"], e["url"])
   z = ["# Mac-App 0.9.2: Archivkopien (Internet Archive, Wayback Machine) zu den Quellen-Links der Akkuvorlagen,",
        "# Treiberdateien und Doku. Erzeugt von werkzeuge/linkliste_erzeugen.py – nicht von Hand pflegen.",
        "# Bei Dateien (PDF, ZIP …) die id_-Form (Originalbytes ohne Wayback-Rahmen).",
        "# Mac app 0.9.2: archived copies (Internet Archive, Wayback Machine) of the source links of the battery",
        "# templates, driver files and docs. Generated by werkzeuge/linkliste_erzeugen.py – do not edit by hand.",
        "# For files (PDF, ZIP …) the id_ form (original bytes without the Wayback frame).",
        "",
        "stand = %s" % _toml_str(time.strftime("%Y-%m-%d")),
        "",
        "[links]"]
   for u in sorted(je):
      z.append("%s = %s" % (_toml_str(u), _toml_str(je[u])))
   with open(pfad, "w", encoding="utf-8") as fh:
      fh.write("\n".join(z) + "\n")
   return len(je)


def _zs(z):
   """Zeitstempel lesbar / readable timestamp."""
   return "%s-%s-%s" % (z[:4], z[4:6], z[6:8]) if z and len(z) >= 8 else ""


def linkliste_schreiben(liste, ergebnisse, fassung, herkunft=None, artikel=None):
   """Schreibt Doku/Linkliste_<Fassung>.md (eine Markdown-Tabelle je Bereich, Fehlschläge gesondert).
   Doku/Linkliste_<version>.md (markdown table per area, failures separately)."""
   je = {e["url"]: e for e in ergebnisse}
   pfad = os.path.join(WURZEL, "Doku", "Linkliste_%s.md" % fassung)
   urls = []
   for _d, _f, u in liste:
      if u not in urls:
         urls.append(u)
   zahl = dict(gesamt=len(urls), alt=0, neu=0, fehl=0, offen=0, tot=0, selbst=0)
   for u in urls:
      e = je.get(u)
      if ist_archiv(u):
         zahl["selbst"] += 1
      elif not e:
         zahl["offen"] += 1
      elif e.get("neu_gesichert"):
         zahl["neu"] += 1
      elif e.get("zeitstempel"):
         zahl["alt"] += 1
      elif e.get("sicherung_versucht"):
         zahl["fehl"] += 1
      else:
         zahl["offen"] += 1
      if e and not e.get("erreichbar"):
         zahl["tot"] += 1
   z = ["# Linkliste %s – externe Links in Software und Doku" % fassung, "",
        "Erzeugt am %s mit `werkzeuge/linkliste_erzeugen.py` aus dem Lauf von `werkzeuge/links_archivieren.py`." %
        time.strftime("%d.%m.%Y"), "",
        "Rangfolge: 1. Archivkopie (archive.org, Wayback Machine), 2. Hersteller (beim Bau per „Save Page Now“ "
        "gesichert), 3. Händler nur als Notnagel (ebenso gesichert). Die Zuordnung Original → Archivkopie steht in "
        "`src/pyalc7t/akkuvorlagen/archivlinks.toml`; das Programm zeigt „Archivkopie“ neben dem Original.", "",
        "Nicht aufgeführt (bleiben unverändert): eigene und Beispieladressen (127.0.0.1, 192.0.2.x, "
        "akkuwerkzeug.local, github.com/8818freak/…, telefonanleitungen.de), Lizenzadressen (creativecommons.org, "
        "gnu.org) und doi.org-Kennungen (ISI-TUM-Datensatz, 246 Einträge).", "",
        "## Zahlen", "",
        "| | Anzahl |", "|---|---:|",
        "| verschiedene externe Adressen | %d |" % zahl["gesamt"],
        "| davon selbst schon Archivadressen | %d |" % zahl["selbst"],
        "| Schnappschuß war schon vorhanden | %d |" % zahl["alt"],
        "| neu gesichert („Save Page Now“) | %d |" % zahl["neu"],
        "| Sicherung fehlgeschlagen | %d |" % zahl["fehl"],
        "| noch nicht gesichert (Zeitgrenze) | %d |" % zahl["offen"],
        "| Original nicht erreichbar (HEAD) | %d |" % zahl["tot"], ""]

   def zeile(datei, feld, u):
      """Eine Markdown-Tabellenzeile: Datei, Feld, Adresse, erreichbar, Archivkopie, Art.
      one Markdown table row: file, field, address, reachable, archive copy, kind."""
      e = je.get(u) or {}
      if zugang_unklar(u):
         return "| %s | %s | %s | – | bewußt nicht verlinkt (Zugang unklar) | %s |" % (
            datei, feld.replace("|", "/"), _ohne_link(u), art(u))
      if ist_archiv(u):
         arch, st = u, "–"
      else:
         if e.get("zeitstempel"):
            arch = "[%s](%s)" % (_zs(e["zeitstempel"]), LA.archivadresse(e["zeitstempel"], u))
         else:
            arch = "**fehlgeschlagen**" if e.get("sicherung_versucht") else "noch nicht gesichert"
         st = ("%s %s" % ("ja" if e.get("erreichbar") else "**nein**", e.get("status", ""))) if e else "?"
      return "| %s | %s | %s | %s | %s | %s |" % (datei, feld.replace("|", "/"), u.replace("|", "%7C"), st, arch,
                                                  art(u))
   bereiche = {}
   for d, f, u in liste:
      b = ("Akkuvorlagen" if "akkuvorlagen" in d else "Treiberdateien (Firmware)" if "/treiber/" in d
           else "Doku" if d.endswith((".md", ".html")) else "Programm und App")
      bereiche.setdefault(b, []).append((d, f, u))
   kopf = ["| Datei | Feld | Original-URL | erreichbar (HEAD) | Archivkopie (Zeitstempel) | Art |",
           "|---|---|---|---|---|---|"]
   for b in ("Akkuvorlagen", "Treiberdateien (Firmware)", "Programm und App", "Doku"):
      if b in bereiche:
         z += ["## %s" % b, ""] + kopf + [zeile(*x) for x in bereiche[b]] + [""]
   # Mac-App 0.9.2: Unterlagen ALLER Fassungen und ELVjournal-Artikel je Gerät (aus den _Herkunft.txt und
   # Dateinamen der Bibliothek), sortiert nach Dokumentart und Fassung/Datum
   # 0.9.2: documents of ALL versions and ELVjournal articles per device, sorted by kind and version/date
   hz = dict(gesamt=0, wayback=0, alt=0, neu=0, fehl=0, offen=0, artikel=0, artikel_link=0, artikel_heft=0,
             artikel_item=0)
   zz = []

   def arch_zelle(u, ts, e):
      """Archivzelle der Tabelle / archive cell of the table."""
      if ist_archiv(u):
         return "(selbst Archiv)"
      if ts:
         return "[%s](%s)" % (_zs(ts), LA.archivadresse(ts, u))
      return "**fehlgeschlagen**" if e.get("sicherung_versucht") else "noch nicht gesichert"
   geraete = sorted({h["geraet"] for h in (herkunft or [])} | {a_["geraet"] for a_ in (artikel or [])},
                    key=str.lower)
   for g in geraete:
      zz += ["", "### %s" % g, ""]
      docs = [h for h in (herkunft or []) if h["geraet"] == g]
      if docs:
         zz += ["| Dokumentart | Fassung/Datum | Datei | Original-URL | erreichbar (HEAD) | Archivkopie (Zeitstempel) "
                "| Art |", "|---|---|---|---|---|---|---|"]
      for h in docs:
         u = h["url"]
         hz["gesamt"] += 1
         e = je.get(u) or {}
         if h.get("zeitstempel") or ist_archiv(u):
            hz["wayback"] += 1
         elif e.get("neu_gesichert"):
            hz["neu"] += 1
         elif e.get("zeitstempel"):
            hz["alt"] += 1
         elif e.get("sicherung_versucht"):
            hz["fehl"] += 1
         else:
            hz["offen"] += 1
         ts = h.get("zeitstempel") or e.get("zeitstempel") or ""
         if h.get("zeitstempel"):
            st = "– (Herkunft Wayback)"
         elif e.get("status"):
            st = "%s %s" % ("ja" if e.get("erreichbar") else "**nein**", e.get("status", ""))
         else:
            st = "?"
         fz = _fassung(h["datei"])
         fz = re.sub(r"V(\d+(?:\.\d+)*)", lambda m: "V" + ".".join(str(int(x)) for x in m.group(1).split(".")), fz)
         zz.append("| %s | %s | %s | %s | %s | %s | %s |" % (_dokart(h["datei"]), fz or "–",
                                                              h["datei"].replace("|", "/"),
                                                              _ohne_link(u) if zugang_unklar(u) else
                                                              u.replace("|", "%7C"), st,
                                                              "bewußt nicht verlinkt (Zugang unklar)"
                                                              if zugang_unklar(u) else arch_zelle(u, ts, e), art(u)))
      arts = [x for x in (artikel or []) if x["geraet"] == g]
      if arts:
         zz += ["", "#### Artikel (ELVjournal)", "",
                "| Reihe | Teil | Heft | offizielle ELV-Seite | Archivkopie Seite | ELV-Artikel-PDF | Archivkopie PDF "
                "| Heft-PDF (ELV / Archivkopie) | weitere Archivkopie Heft (elvjournal-archiv) |",
                "|---|---|---|---|---|---|---|---|---|"]
      for x in arts:
         hz["artikel"] += 1
         sz = x["seite_zs"] or (je.get(x["seite"]) or {}).get("zeitstempel", "")
         pz = x["pdf_zs"] or (je.get(x["pdf"]) or {}).get("zeitstempel", "")
         hp = x.get("heft_pdf", "")
         hpz = x.get("heft_pdf_zs") or (je.get(hp) or {}).get("zeitstempel", "")
         heftzelle = ("%s / %s" % (hp, ("[%s](%s)" % (_zs(hpz), LA.archivadresse(hpz, hp))) if hpz else "–")) \
            if hp else "–"
         itemzelle = ("[%s](%s)" % (urllib.parse.unquote(x["heft_item"].rsplit("/", 1)[-1]), x["heft_item"])) \
            if x.get("heft_item") else "–"
         if x.get("heft_item") or hp:
            hz["artikel_item"] += 1
         if x["seite"] or x["pdf"]:
            hz["artikel_link"] += 1
         else:
            hz["artikel_heft"] += 1
         zz.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            ("ALC 7000 LOG" if x["reihe"] == "LOG" else "ChargeEasy für das ALC 3000 PC" if x["reihe"] == "ChargeEasy"
             else g.split("/")[-1]),
            "%d/%s" % (x["teil"], x["teile"] or "?"), x["heft"] or "–",
            x["seite"] or "– (keine offizielle Quelle gefunden)",
            ("[%s](%s)" % (_zs(sz), LA.archivadresse(sz, x["seite"]))) if x["seite"] and sz else "–",
            x["pdf"] or "–", ("[%s](%s)" % (_zs(pz), LA.archivadresse(pz, x["pdf"]))) if x["pdf"] and pz else
            ("noch nicht gesichert" if x["pdf"] else "–"), heftzelle, itemzelle))
   if zz:
      z += ["## Zahlen Unterlagen und Artikel je Gerät", "", "| | Anzahl |", "|---|---:|",
            "| Unterlagen (alle Fassungen) mit öffentlicher Adresse | %d |" % hz["gesamt"],
            "| davon aus der Wayback Machine (Zeitstempel übernommen) | %d |" % hz["wayback"],
            "| Schnappschuß war schon vorhanden | %d |" % hz["alt"],
            "| neu gesichert („Save Page Now“) | %d |" % hz["neu"],
            "| Sicherung fehlgeschlagen | %d |" % hz["fehl"],
            "| noch nicht gesichert | %d |" % hz["offen"],
            "| ELVjournal-Artikelteile | %d |" % hz["artikel"],
            "| davon mit offizieller ELV-Seite oder ELV-PDF | %d |" % hz["artikel_link"],
            "| davon ohne Seite/Artikel-PDF (nur Heftangabe bzw. Heftdatei) | %d |" % hz["artikel_heft"],
            "| Artikelteile mit Heft-PDF (ELV bzw. elvjournal-archiv) | %d |" % hz["artikel_item"], "",
            "## Unterlagen und Artikel je Gerät (alle Fassungen)", "",
            "Aus den `_Herkunft.txt` und Dateinamen der Bibliothek „Servicedinge/Ladegeräte und Akkus“: ältere und "
            "neuere Bedienungs- und Bauanleitungen, Infosheets, ELVjournal-Beiträge, Firmware, Software, Treiber und "
            "Datenblätter, soweit öffentlich beim Hersteller, Händler oder im Internet Archive. Stammt eine Datei "
            "selbst aus der Wayback Machine, ist deren Zeitstempel übernommen (Original dann meist nicht mehr "
            "erreichbar, nicht erneut geprüft). Dateien ohne öffentliche Adresse (z. B. selbst geliefert) fehlen.", "",
            "Artikel: zuerst die offizielle Quelle – die Fachbeitragsseite bei ELV (de.elv.com/p/…-P2xxxxx) und das "
            "ELV-Artikel- bzw. Heft-PDF (media.elv.com) samt Archivkopie. ELV bietet alle Hefte 1979–2025 selbst "
            "frei an ([ELVjournal – alle Ausgaben](%s), [Archivkopie %s](%s)). Zusätzlich steht als weitere "
            "Archivkopie die Heftdatei im Item `elvjournal-archiv` (Kopie dieses offiziellen ELV-Archivs). Ohne "
            "Quelle steht nur die Heftangabe." % (ELV_HEFTARCHIV, _zs(ELV_HEFTARCHIV_ZS),
                                                 LA.archivadresse(ELV_HEFTARCHIV_ZS, ELV_HEFTARCHIV))] + zz + [""]
      for h in (herkunft or []):
         if h["url"] not in urls:
            urls.append(h["url"])
   fehl = [u for u in urls if not ist_archiv(u) and not (je.get(u) or {}).get("zeitstempel")]
   z += ["## Fehlschläge und noch nicht gesichert", "",
         "Für diese Adressen gibt es (noch) keine Archivkopie; das Programm zeigt nur das Original.", "",
         "| Original-URL | erreichbar (HEAD) | Zustand | Art |", "|---|---|---|---|"]
   for u in fehl:
      e = je.get(u) or {}
      z.append("| %s | %s | %s | %s |" % (u.replace("|", "%7C"),
                                          ("%s %s" % ("ja" if e.get("erreichbar") else "nein", e.get("status", "")))
                                          if e else "?",
                                          "fehlgeschlagen" if e.get("sicherung_versucht") else "noch nicht gesichert",
                                          art(u)))
   # Mac-App 0.9.2: bewußt nicht verlinkt – Rechteinhaber hat die Datei nicht klar frei angeboten
   # 0.9.2: deliberately not linked – the rights holder did not clearly offer the file freely
   unklar = sorted({u for u in urls if zugang_unklar(u)})
   z += ["", "## Bewußt nicht verlinkt (Zugang unklar)", "",
         "Kriterium je Link: Hat der Rechteinhaber die Datei klar frei öffentlich angeboten (frei zugängliche "
         "Download- oder Heftseite, kein Login, kein Kauf)? Nur dann steht hier ein Original- oder Archivlink; sonst "
         "nur die Angabe. Im Internet Archive liegt auch manches, das eigentlich hinter einer Zugangssperre lag.", "",
         "| Adresse (nicht verlinkt) | Grund |", "|---|---|"]
   z += ["| %s | %s |" % (_ohne_link(u), zugang_unklar(u)) for u in unklar] or ["| – | – |"]
   with open(pfad, "w", encoding="utf-8") as fh:
      fh.write("\n".join(z) + "\n")
   return pfad, dict(zahl, unterlagen=hz)


def main():
   """Wertet die Befehlszeile aus: sammeln oder schreiben (Zuordnung und Linkliste).
   evaluates the command line: collect or write (the mapping and the link list)."""
   ap = argparse.ArgumentParser(description="Linkliste / link list")
   ap.add_argument("was", choices=("sammeln", "herkunft", "artikel", "schreiben"))
   ap.add_argument("liste")
   ap.add_argument("ergebnis", nargs="*")
   ap.add_argument("--fassung", default="0.9.3")
   ap.add_argument("--herkunft", help="herkunft.json (aus „herkunft“) / from the 'herkunft' step")
   ap.add_argument("--artikel", help="artikel.json (aus „artikel“) / from the 'artikel' step")
   ap.add_argument("--quellen", help="artikel: schon geholte CDX-Antworten (JSON seiten/pdfs) statt Netz")
   a = ap.parse_args()
   if a.was == "sammeln":
      liste = sammeln()
      with open(a.liste, "w", encoding="utf-8") as fh:
         fh.write("# Datei\tFeld\tURL\n")
         for x in liste:
            fh.write("\t".join(x) + "\n")
      print("%d Fundstellen, %d verschiedene Adressen" % (len(liste), len({x[2] for x in liste})))
      return 0
   if a.was == "herkunft":
      # liste = Ziel-JSON; dazu LISTE.tsv daneben mit den noch zu prüfenden Originalen (ohne Wayback-Herkunft)
      # liste = target JSON; plus a .tsv next to it with the originals still to be checked
      h = herkunft_sammeln()
      with open(a.liste, "w", encoding="utf-8") as fh:
         json.dump(h, fh, ensure_ascii=False, indent=1)
      offen = sorted({e["url"] for e in h if not e["zeitstempel"] and not ist_archiv(e["url"])})
      with open(os.path.splitext(a.liste)[0] + ".tsv", "w", encoding="utf-8") as fh:
         fh.write("".join("Medien-1\t-\t%s\n" % u for u in offen))
      print("%d Unterlagen, %d mit Wayback-Herkunft, %d Originale zu prüfen" % (
         len(h), sum(1 for e in h if e["zeitstempel"]), len(offen)))
      return 0
   if a.was == "artikel":
      # liste = Ziel-JSON; Netz nur archive.org-CDX (oder --quellen ohne Netz) / network only archive.org CDX
      if a.quellen:
         with open(a.quellen, encoding="utf-8") as fh:
            q = json.load(fh)
         seiten, pdfs = [tuple(x) for x in q["seiten"]], [tuple(x) for x in q["pdfs"]]
         item, hefte = q.get("item", []), [tuple(x) for x in q.get("hefte", [])]
      else:
         seiten, pdfs = artikel_cdx(), artikel_pdfs_cdx()
         item, hefte = artikel_item_cdx()
      if a.herkunft:
         with open(a.herkunft, encoding="utf-8") as fh:
            pdfs += [(e["url"], e["zeitstempel"]) for e in json.load(fh) if "media.elv.com/file/" in e["url"]]
      art_ = artikel_sammeln(seiten, pdfs, item=item, hefte=hefte)
      with open(a.liste, "w", encoding="utf-8") as fh:
         json.dump(art_, fh, ensure_ascii=False, indent=1)
      print("%d Artikelteile, %d mit ELV-Seite, %d mit ELV-PDF" % (
         len(art_), sum(1 for e in art_ if e["seite"]), sum(1 for e in art_ if e["pdf"])))
      return 0
   liste = LA.liste_aus_datei(a.liste)
   # Mac-App 0.9.2: mehrere Läufe zusammenführen (später gewinnt, wenn er einen Schnappschuß hat)
   # 0.9.2: merge several runs (a later one wins if it has a snapshot)
   je = {}
   for p in a.ergebnis:
      with open(p, encoding="utf-8") as fh:
         for e in json.load(fh):
            if e["url"] not in je or e.get("zeitstempel") or not je[e["url"]].get("zeitstempel"):
               je[e["url"]] = e
   herkunft = None
   if a.herkunft:
      with open(a.herkunft, encoding="utf-8") as fh:
         herkunft = json.load(fh)
      # Wayback-Zeitstempel aus den _Herkunft.txt übernehmen / take over the Wayback timestamps
      for h in herkunft:
         if h.get("zeitstempel") and not (je.get(h["url"]) or {}).get("zeitstempel"):
            je[h["url"]] = dict(url=h["url"], zeitstempel=h["zeitstempel"], status="", erreichbar=None,
                                aus_herkunft=True, neu_gesichert=False, sicherung_versucht=False)
   artikel = None
   if a.artikel:
      with open(a.artikel, encoding="utf-8") as fh:
         artikel = json.load(fh)
      # ELV-Seiten und -PDFs mit Zeitstempel in die Zuordnung / ELV pages and PDFs with timestamp into the mapping
      for e in artikel:
         for u, z in ((e["seite"], e["seite_zs"]), (e["pdf"], e["pdf_zs"]),
                      (e.get("heft_pdf", ""), e.get("heft_pdf_zs", ""))):
            if u and z and not (je.get(u) or {}).get("zeitstempel"):
               je[u] = dict(url=u, zeitstempel=z, status="", erreichbar=None, aus_herkunft=True,
                            neu_gesichert=False, sicherung_versucht=False)
   erg = list(je.values())
   n = zuordnung_schreiben(erg)
   pfad, zahl = linkliste_schreiben(liste, erg, a.fassung, herkunft, artikel)
   print("Zuordnung: %d Einträge; Linkliste: %s; %s" % (n, pfad, zahl))
   return 0


if __name__ == "__main__":
   sys.exit(main())
