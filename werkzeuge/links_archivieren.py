#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Bau-Werkzeug „Links prüfen und archivieren“ für die Firmware-Daten der Treiberdateien (Abschnitt
# [firmware], Felder url/archiv/erreichbar). NUR für den Bau – das Programm selbst fragt nie das Netz ab.
# Mac app 0.9.2: build tool "check and archive links" for the firmware data in the driver files. Build use ONLY –
# the program itself never accesses the network.
#
# Was es tut / what it does:
#   1. HEAD-Abfrage je Link (kurzer Timeout, neutraler User-Agent ohne persönliche Daten) → erreichbar ja/nein.
#      HEAD request per link (short timeout, neutral user agent without personal data) → reachable yes/no.
#   2. Wayback-Schnappschuß suchen (https://archive.org/wayback/available?url=…).
#      look for a Wayback snapshot.
#   3. Mit --sichern: fehlt ein Schnappschuß, „Save Page Now“ anstoßen (https://web.archive.org/save/<URL>),
#      anonym, höchstens eine Anfrage je 15 s. Es wird NIE etwas hochgeladen, nur eine öffentliche Adresse gemeldet.
#      with --sichern: if no snapshot exists, trigger "Save Page Now", anonymously, at most one request per 15 s.
#      Nothing is ever uploaded, only a public address is submitted.
#   Ergebnis als Tabelle (und mit --json als Datei); die Werte trägt man von Hand in die Treiberdateien ein
#   (erreichbar = false → Anzeige „beim Hersteller nicht mehr erhältlich“; archiv = Wayback-Adresse).
#   result as a table (and with --json as a file); enter the values into the driver files by hand.
#
# Aufruf / usage:
#   venv/bin/python3 werkzeuge/links_archivieren.py                 # alle Links aus den Treiberdateien prüfen
#   venv/bin/python3 werkzeuge/links_archivieren.py --sichern       # dazu fehlende Schnappschüsse anlegen lassen
#   venv/bin/python3 werkzeuge/links_archivieren.py URL [URL …]     # einzelne Adressen (z. B. aus Handbüchern)
#   Mac-App 0.9.2 (Nachtrag): Liste aus Datei, Fortsetzung nach Abbruch, Zeitgrenze
#   0.9.2 (addendum): list from a file, resume after an abort, time limit
#   venv/bin/python3 werkzeuge/links_archivieren.py --datei liste.tsv --json erg.json --fortsetzen [--sichern] [--bis 7200]
#   (Zeilen der Liste: „URL“ oder „Datei<TAB>Feld<TAB>URL“; # = Kommentar. Erst werden ALLE Adressen geprüft,
#   danach – mit --sichern – nur die fehlenden gesichert. Das JSON wird nach jeder Adresse fortgeschrieben.)
#   (list lines: "URL" or "file<TAB>field<TAB>URL"; # = comment. First ALL addresses are checked, then – with
#   --sichern – only the missing ones are saved. The JSON is updated after every address.)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import argparse
import glob
import json
import os
import ssl
import sys
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
TREIBER = os.path.join(HIER, "..", "src", "pyalc7t", "treiber")
UA = "Mozilla/5.0 (compatible; Linkpruefung)"     # neutral, ohne persönliche Daten / neutral, no personal data
TIMEOUT = 12
PAUSE_SICHERN = 15.0
# Nur Herstellerseiten aus den Treiberdateien / only manufacturer sites from the driver files
HERSTELLER = ("elv.com", "elv.de", "elv-downloads.de", "eq-3.de", "skyrc.com", "conrad.com", "conrad.de")
DATEIENDUNGEN = (".zip", ".pdf", ".exe", ".enc", ".txt", ".7z", ".rar", ".bin", ".hex", ".tar.gz", ".gz", ".msi")
DATEI_MUSTER = ("/file_stream/", "getfile.php", "/datasheets/", "/download/", "/media10/add/")   # 0.9.2: Dateien ohne Endung


def links_aus_treibern():
   """Liefert [(Datei, Feld, URL)] aller Links im Abschnitt [firmware] der Treiberdateien.
   returns [(file, field, URL)] of all links in the [firmware] section of the driver files."""
   erg = []
   for p in sorted(glob.glob(os.path.join(TREIBER, "*.toml"))):
      with open(p, "rb") as fh:
         d = tomllib.load(fh)
      fw = d.get("firmware") or {}
      teile = [("", fw)] + [("varianten[%d]." % i, v) for i, v in enumerate(fw.get("varianten") or [])]
      for vor, t in teile:
         for feld in ("bezug", "werkzeug", "anleitung"):
            u = (t.get(feld) or {}).get("url") if isinstance(t.get(feld), dict) else None
            if u:
               erg.append((os.path.basename(p), vor + feld, u))
   return erg


def _hersteller(url):
   """Gehört die Adresse zu einer Herstellerseite? / does the address belong to a manufacturer site?"""
   h = (urllib.parse.urlsplit(url).hostname or "").lower()
   return any(h == x or h.endswith("." + x) for x in HERSTELLER)


def _kontext():
   """TLS-Kontext; Python aus python.org kennt die macOS-Zertifikate nicht → Systemdatei nehmen.
   TLS context; python.org builds lack the macOS certificates → use the system file."""
   for f in ("/etc/ssl/cert.pem", "/private/etc/ssl/cert.pem"):
      if os.path.exists(f):
         return ssl.create_default_context(cafile=f)
   return ssl.create_default_context()


_KONTEXT = _kontext()


def _anfrage(url, methode="GET", timeout=TIMEOUT):
   """Anfrage mit neutralem User-Agent und kurzem Timeout. / request with neutral user agent and short timeout."""
   r = urllib.request.Request(url, method=methode, headers={"User-Agent": UA})
   return urllib.request.urlopen(r, timeout=timeout, context=_KONTEXT)


def pruefen(url):
   """(HTTP-Status oder Fehlertext, erreichbar) per HEAD. / (status or error, reachable) via HEAD."""
   try:
      with _anfrage(url, "HEAD") as a:
         return str(a.status), 200 <= a.status < 400
   except urllib.error.HTTPError as e:
      return str(e.code), False
   except Exception as e:
      return type(e).__name__, False


def ist_datei(url):
   """Zeigt die Adresse auf eine Datei (dann Wayback-id_-Form)? / does the address point to a file?"""
   p = urllib.parse.urlsplit(url).path.lower()
   # Mac-App 0.9.2: auch Herunterlade-Adressen ohne Endung (z. B. …/file_stream/…, getfile.php?id=…)
   # 0.9.2: also download addresses without an extension
   return p.endswith(DATEIENDUNGEN) or any(x in p for x in DATEI_MUSTER)


def archivadresse(zeitstempel, url):
   """Wayback-Adresse; bei Dateien die id_-Form (Originalbytes). / Wayback address; id_ form for files."""
   return "https://web.archive.org/web/%s%s/%s" % (zeitstempel, "id_" if ist_datei(url) else "", url)


def schnappschuss(url):
   """Zeitstempel des nächsten Wayback-Schnappschusses oder "". / timestamp of the closest snapshot or ""."""
   try:
      with _anfrage("https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe="")) as a:
         d = json.loads(a.read(200000).decode("utf-8", "replace"))
      s = (d.get("archived_snapshots") or {}).get("closest") or {}
      # Mac-App 0.9.2: nur Schnappschüsse mit Status 200 zählen, sonst im CDX-Verzeichnis nachsehen
      # (die available-Schnittstelle meldet manchmal nichts oder eine Fehlerseite)
      # 0.9.2: only snapshots with status 200 count, otherwise look in the CDX index
      if s.get("available") and str(s.get("status", "200")) == "200":
         return s.get("timestamp", "")
   except Exception:
      pass
   return schnappschuss_cdx(url)


def schnappschuss_cdx(url):
   """Mac-App 0.9.2: jüngster Schnappschuß mit Status 200 aus dem CDX-Verzeichnis oder "" (kleine JSON-Antwort).
   0.9.2: latest snapshot with status 200 from the CDX index or "" (small JSON answer)."""
   try:
      time.sleep(1.0)
      with _anfrage("https://web.archive.org/cdx/search/cdx?output=json&limit=-1&filter=statuscode:200&fl=timestamp"
                    "&url=" + urllib.parse.quote(url, safe="")) as a:
         d = json.loads(a.read(200000).decode("utf-8", "replace") or "[]")
      return str(d[-1][0]) if len(d) > 1 and d[-1] and str(d[-1][0]).isdigit() else ""
   except Exception:
      return ""


def sichern(url):
   """„Save Page Now“ anstoßen; liefert den Zeitstempel oder "" bei einem Fehlschlag.
   triggers Save Page Now; returns the timestamp or "" on failure."""
   try:
      # Mac-App 0.9.2: „Save Page Now“ braucht oft eine Minute – längerer Timeout, nur die Kopfzeilen werden gelesen
      # 0.9.2: Save Page Now often takes a minute – longer timeout, only the headers are read
      with _anfrage("https://web.archive.org/save/" + url, timeout=150) as a:
         ort = a.headers.get("Content-Location", "") or a.geturl()
      teile = ort.split("/web/", 1)
      if len(teile) == 2:
         z = teile[1].split("/", 1)[0].removesuffix("id_")
         # gemeldeten Schnappschuß gegenprüfen (26.12.2026: einmal gemeldet, aber 404)
         # cross-check the reported snapshot (once reported but 404)
         if z.isdigit() and pruefen(archivadresse(z, url))[1]:
            return z
   except Exception:
      pass
   time.sleep(20)
   z = schnappschuss(url)
   # auch einen nachträglich gefundenen Schnappschuß gegenprüfen / cross-check a snapshot found afterwards too
   return z if z and pruefen(archivadresse(z, url))[1] else ""


def liste_aus_datei(pfad):
   """Mac-App 0.9.2: [(Datei, Feld, URL)] aus einer Liste („URL“ oder „Datei<TAB>Feld<TAB>URL“, # = Kommentar).
   0.9.2: [(file, field, URL)] from a list ("URL" or "file<TAB>field<TAB>URL", # = comment)."""
   erg = []
   with open(pfad, encoding="utf-8") as fh:
      for zeile in fh:
         zeile = zeile.strip()
         if not zeile or zeile.startswith("#"):
            continue
         t = zeile.split("\t")
         erg.append((t[0], t[1], t[2]) if len(t) >= 3 else ("(Liste)", "-", t[-1]))
   return erg


def _json_schreiben(pfad, erg):
   """Ergebnis-JSON atomar fortschreiben (Fortsetzung nach Abbruch). / write the result JSON atomically (resume)."""
   if not pfad:
      return
   tmp = pfad + ".tmp"
   with open(tmp, "w", encoding="utf-8") as fh:
      json.dump(erg, fh, ensure_ascii=False, indent=1)
   os.replace(tmp, pfad)


def lauf(liste, json_pfad=None, sichern_an=False, fortsetzen=False, pause=1.5, bis=0.0, kopf=True):
   """Mac-App 0.9.2: zweistufiger Lauf – erst alle Adressen prüfen (HEAD + Schnappschuß, Pause dazwischen), dann
   mit sichern_an nur die fehlenden sichern (höchstens eine Anfrage je PAUSE_SICHERN s). bis = Zeitgrenze in s.
   Liefert die Ergebnisliste (eine Zeile je Fundstelle).
   0.9.2: two-stage run – first check all addresses, then (sichern_an) save only the missing ones. bis = time limit."""
   start = time.time()
   je_url = {}
   if fortsetzen and json_pfad and os.path.exists(json_pfad):
      with open(json_pfad, encoding="utf-8") as fh:
         for e in json.load(fh):
            je_url.setdefault(e["url"], e)
   reihe = []
   for _d, _f, u in liste:
      if u not in reihe:
         reihe.append(u)

   def ausgeben():
      """Ergebnisliste je Fundstelle bilden und ins JSON schreiben; liefert die Liste.
      builds the result list per occurrence and writes it to the JSON; returns the list."""
      erg = []
      for datei, feld, u in liste:
         if u in je_url:
            erg.append(dict(je_url[u], datei=datei, feld=feld))
      _json_schreiben(json_pfad, erg)
      return erg

   def zeit_um():
      return bis and time.time() - start > bis

   # Stufe 1: prüfen / stage 1: check
   for i, u in enumerate(reihe):
      if u in je_url and je_url[u].get("geprueft"):
         continue
      if zeit_um():
         break
      status, ok = pruefen(u)
      z = schnappschuss(u)
      je_url[u] = dict(url=u, status=status, erreichbar=ok, zeitstempel=z, archiv=archivadresse(z, u) if z else "",
                       neu_gesichert=False, sicherung_versucht=False, fehlschlag=False,
                       geprueft=time.strftime("%Y-%m-%d"))
      ausgeben()
      if kopf:
         print("[%d/%d] %-6s %-5s %s  %s" % (i + 1, len(reihe), status, "ja" if ok else "NEIN", z or "FEHLT", u),
               flush=True)
      time.sleep(pause)
   # Stufe 2: fehlende sichern / stage 2: save missing ones
   if sichern_an:
      zuletzt = 0.0
      fehlend = [u for u in reihe if u in je_url and not je_url[u]["zeitstempel"]
                 and not je_url[u].get("sicherung_versucht")]
      for i, u in enumerate(fehlend):
         if zeit_um():
            break
         warte = PAUSE_SICHERN - (time.time() - zuletzt)
         if warte > 0:
            time.sleep(warte)
         zuletzt = time.time()
         z = sichern(u)
         e = je_url[u]
         e.update(sicherung_versucht=True, zeitstempel=z, archiv=archivadresse(z, u) if z else "",
                  neu_gesichert=bool(z), fehlschlag=not z, gesichert_am=time.strftime("%Y-%m-%d %H:%M"))
         ausgeben()
         if kopf:
            print("SICHERN [%d/%d] %s  %s" % (i + 1, len(fehlend), z or "FEHLSCHLAG", u), flush=True)
   return ausgeben()


def main():
   """Befehlszeile auswerten, die Links prüfen, bei Bedarf sichern und die Tabelle ausgeben.
   parses the command line, checks the links, saves them if wanted and prints the table."""
   ap = argparse.ArgumentParser(description="Links prüfen und archivieren / check and archive links")
   ap.add_argument("urls", nargs="*", help="einzelne Adressen statt der Treiberdateien / single addresses")
   ap.add_argument("--sichern", action="store_true", help="fehlende Schnappschüsse anlegen lassen / save missing")
   ap.add_argument("--json", help="Ergebnis zusätzlich als JSON-Datei / result also as a JSON file")
   # Mac-App 0.9.2: Liste, Fortsetzung, Pause, Zeitgrenze / list, resume, pause, time limit
   ap.add_argument("--datei", help="Adressliste (URL oder Datei<TAB>Feld<TAB>URL) / address list")
   ap.add_argument("--fortsetzen", action="store_true", help="vorhandenes JSON fortsetzen / resume existing JSON")
   ap.add_argument("--pause", type=float, default=1.5, help="Pause zwischen Prüfungen in s / pause between checks")
   ap.add_argument("--bis", type=float, default=0.0, help="Zeitgrenze in s (0 = keine) / time limit in s")
   a = ap.parse_args()
   if a.datei:
      lauf(liste_aus_datei(a.datei), a.json, a.sichern, a.fortsetzen, a.pause, a.bis)
      return 0
   if a.urls:
      liste = [("(Argument)", "-", u) for u in a.urls]
   else:
      liste = [x for x in links_aus_treibern() if _hersteller(x[2])]
   erg, zuletzt = [], 0.0
   gesehen = {}
   for datei, feld, url in liste:
      if url in gesehen:
         erg.append(dict(gesehen[url], datei=datei, feld=feld))
         continue
      status, ok = pruefen(url)
      z = schnappschuss(url)
      neu = False
      if not z and a.sichern:
         warte = PAUSE_SICHERN - (time.time() - zuletzt)
         if warte > 0:
            time.sleep(warte)
         z = sichern(url)
         zuletzt = time.time()
         neu = bool(z)
      e = dict(datei=datei, feld=feld, url=url, status=status, erreichbar=ok, zeitstempel=z,
               archiv=archivadresse(z, url) if z else "", neu_gesichert=neu,
               fehlschlag=bool(a.sichern and not z), geprueft=time.strftime("%Y-%m-%d"))
      gesehen[url] = e
      erg.append(e)
      print("%-24s %-22s %-6s %-5s %s\n   %s" % (datei, feld, status, "ja" if ok else "NEIN",
                                               z or ("FEHLT" if not a.sichern else "FEHLSCHLAG"), url))
   if a.json:
      with open(a.json, "w", encoding="utf-8") as fh:
         json.dump(erg, fh, ensure_ascii=False, indent=1)
   return 0


if __name__ == "__main__":
   sys.exit(main())
