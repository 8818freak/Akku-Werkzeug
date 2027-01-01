#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Mathias Akku-Werkzeug 0.9.3.1 („Weg A“): baut den Ordner „Akku-Werkzeug-Pi“ und daraus das Zip für das Release.
# Nutzer schreiben die Karte mit dem offiziellen Raspberry Pi Imager (Raspberry Pi OS Lite) und kopieren diesen
# Ordner per Starter (ohne Python) auf das Laufwerk „bootfs“. Es wird KEIN Abbild gebaut und nichts veröffentlicht.
# Mathias Akku-Werkzeug 0.9.3.1 ("way A"): builds the folder "Akku-Werkzeug-Pi" and from it the release zip.
# Users write the card with the official Raspberry Pi Imager and copy this folder to "bootfs" with a starter
# (no Python). NO image is built and nothing is published.
#
# Inhalt / content:
#   Akku-Werkzeug-Pi/
#     LIESMICH.txt                        Anleitung DE/EN (auch der Weg von Hand)
#     Auf Pi-Karte kopieren.command       Starter Mac (bash, ausführbar)
#     Auf Pi-Karte kopieren.bat           Starter Windows (cmd + PowerShell 5.1, CRLF)
#     akkuwerkzeug/                       kommt auf „bootfs“ / goes to "bootfs"
#       akkuwerkzeug_<Fassung>-1_all.deb  aus pi/deb/bauen.py
#       erststart.sh                      aus pi/abbild/boot/
#       user-data.akkuwerkzeug            Vorgabe ohne Imager-Anpassung (pi/karte/user-data)
#       LIESMICH.txt                      kurz, auf der Karte
#       pakete/*.deb, pakete/HERKUNFT.txt Offline-Zusatzpakete (pi/abbild/pakete_holen.py, geprüft)
#       SHA256SUMS                        alle Dateien in akkuwerkzeug/ (für Starter und erststart.sh)
#
# Offline-Zusatzpakete werden hier NIE geladen. Fehlen sie oder decken sie die Abhängigkeiten nicht ab, wird der
# Ordner trotzdem gebaut (zum Prüfen), aber KEIN Zip; die Meldung nennt den Befehl zum Holen (braucht Internet).
# Offline extra packages are NEVER downloaded here. If missing/incomplete, the folder is built (for checks) but NO
# zip; the message names the command to fetch them (needs internet).
#
# Aufruf / usage:
#   python3 pi/karte/ordner_bauen.py [--ohne-deb-bau] [--pakete ORDNER] [--info GRUNDABBILD.info] [--ausgabe ORDNER]
#   Vorgaben / defaults: --pakete pi/abbild/arbeit/download/pakete, --info neueste pi/abbild/arbeit/download/*.info,
#                        --ausgabe pi/karte/ausgabe (gitignored)
# Rückgabe / exit code: 0 = Ordner + Zip fertig, 3 = Ordner ohne Zip (Pakete unvollständig), 1 = Fehler.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import argparse
import glob
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import zipfile

HIER = os.path.dirname(os.path.abspath(__file__))
PI = os.path.dirname(HIER)
PROJEKT = os.path.dirname(PI)
ORDNERNAME = "Akku-Werkzeug-Pi"
STARTER_MAC = "Auf Pi-Karte kopieren.command"
STARTER_WIN = "Auf Pi-Karte kopieren.bat"
# Gemessen am Grundabbild 2026-12-24 (raspios trixie arm64 lite): bootfs 512 MiB FAT32, davon frei 439 269 KiB.
# measured on the base image 2026-12-24: bootfs 512 MiB FAT32, 439 269 KiB free.
BOOTFS_FREI_KIB = 439269


def fassung():
   """MAC_VERSION aus alccore.py (wie pi/deb/bauen.py). / version from alccore.py."""
   with open(os.path.join(PROJEKT, "src", "pyalc7t", "alccore.py"), encoding="utf-8") as f:
      m = re.search(r'^MAC_VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
   if not m:
      sys.exit("MAC_VERSION nicht gefunden / not found")
   return m.group(1)


def sha256_datei(pfad):
   """SHA-256-Prüfsumme einer Datei (blockweise gelesen). / SHA-256 checksum of a file (read in blocks)."""
   h = hashlib.sha256()
   with open(pfad, "rb") as f:
      for block in iter(lambda: f.read(1 << 20), b""):
         h.update(block)
   return h.hexdigest()


def abhaengigkeiten():
   """Depends-Gruppen aus control.in → [[name, alternative …], …]. / dependency groups of the package."""
   with open(os.path.join(PI, "deb", "paket", "DEBIAN", "control.in"), encoding="utf-8") as f:
      feld = next(z.split(":", 1)[1] for z in f if z.startswith("Depends:"))
   return [[re.sub(r"\s*\(.*?\)", "", a).strip() for a in g.split("|")] for g in feld.split(",") if g.strip()]


def pakete_pruefen(pakete, info):
   """Offline-Zusatzpakete prüfen (ohne Netz). → (Liste der .deb, Liste fehlender Abhängigkeiten, Meldungen).
   check offline extra packages (no network) → (debs, missing dependencies, messages)."""
   meldungen, fehlend = [], []
   debs = sorted(glob.glob(os.path.join(pakete, "*.deb"))) if os.path.isdir(pakete) else []
   summen = os.path.join(pakete, "SHA256SUMS")
   if debs and os.path.isfile(summen):
      soll = {}
      with open(summen, encoding="utf-8") as f:
         for z in f:
            if z.strip():
               h, n = z.split(None, 1)
               soll[n.strip().lstrip("*")] = h
      for d in debs:
         if soll.get(os.path.basename(d)) != sha256_datei(d):
            sys.exit("Prüfsumme falsch / checksum mismatch: %s" % d)
      meldungen.append("Zusatzpakete geprüft / extra packages verified: %s"
                       % ", ".join(os.path.basename(d) for d in debs))
   elif debs:
      sys.exit("SHA256SUMS fehlt in / missing in %s" % pakete)
   geholt = {os.path.basename(d).split("_")[0] for d in debs}
   grund = set()
   if info and os.path.isfile(info):
      with open(info, encoding="utf-8") as f:
         grund = {z.split()[1].split(":")[0] for z in f if z.startswith("ii ")}
      meldungen.append("Grundabbild-Paketliste / base image package list: %s" % os.path.basename(info))
   else:
      meldungen.append("WARNUNG: keine Grundabbild-Paketliste (.info) – nur die Zusatzpakete zählen")
   herkunft = os.path.join(pakete, "HERKUNFT.txt")
   if os.path.isfile(herkunft):
      with open(herkunft, encoding="utf-8") as f:
         for z in f:
            m = re.match(r"\s*akkuwerkzeug → (.+): im Grundabbild", z)
            if m:
               grund.update(a.strip() for a in m.group(1).split("|"))
   for gruppe in abhaengigkeiten():
      if not any(a in geholt or a in grund for a in gruppe):
         fehlend.append(" | ".join(gruppe))
   return debs, fehlend, meldungen


def main():
   """Baut den Kartenordner (deb, Starter, Pakete, SHA256SUMS) und das Zip; 3 = Zusatzpakete fehlen, kein Zip.
   builds the card folder (deb, starters, packages, SHA256SUMS) and the zip; 3 = extra packages missing, no zip."""
   ap = argparse.ArgumentParser(description="Ordner Akku-Werkzeug-Pi + Zip bauen / build folder + zip")
   ap.add_argument("--ohne-deb-bau", action="store_true", help="vorhandenes .deb nehmen / use existing .deb")
   ap.add_argument("--pakete", default=os.path.join(PI, "abbild", "arbeit", "download", "pakete"))
   ap.add_argument("--info", default=None)
   ap.add_argument("--ausgabe", default=os.path.join(HIER, "ausgabe"))
   a = ap.parse_args()
   if a.info is None:
      infos = sorted(glob.glob(os.path.join(PI, "abbild", "arbeit", "download", "*.info")))
      a.info = infos[-1] if infos else ""

   v = fassung()
   if not a.ohne_deb_bau:
      subprocess.run([sys.executable, os.path.join(PI, "deb", "bauen.py")], check=True)
   deb = os.path.join(PI, "deb", "ausgabe", "akkuwerkzeug_%s-1_all.deb" % v)
   if not os.path.isfile(deb):
      sys.exit("Paket fehlt / package missing: %s (python3 pi/deb/bauen.py)" % deb)

   debs, fehlend, meldungen = pakete_pruefen(a.pakete, a.info)
   for m in meldungen:
      print(m)

   # Ordner bauen / build folder
   os.makedirs(a.ausgabe, exist_ok=True)
   wurzel = os.path.join(a.ausgabe, ORDNERNAME)
   if os.path.isdir(wurzel):
      shutil.rmtree(wurzel)
   karte = os.path.join(wurzel, "akkuwerkzeug")
   os.makedirs(os.path.join(karte, "pakete"))
   shutil.copyfile(os.path.join(HIER, "LIESMICH.txt"), os.path.join(wurzel, "LIESMICH.txt"))
   shutil.copyfile(os.path.join(HIER, STARTER_MAC), os.path.join(wurzel, STARTER_MAC))
   os.chmod(os.path.join(wurzel, STARTER_MAC), 0o755)
   # .bat mit CRLF (cmd verlangt es für Sprungmarken und lange Zeilen) / .bat with CRLF
   with open(os.path.join(HIER, STARTER_WIN), "rb") as f:
      bat = f.read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
   with open(os.path.join(wurzel, STARTER_WIN), "wb") as f:
      f.write(bat)
   shutil.copyfile(deb, os.path.join(karte, os.path.basename(deb)))
   shutil.copyfile(os.path.join(PI, "abbild", "boot", "erststart.sh"), os.path.join(karte, "erststart.sh"))
   os.chmod(os.path.join(karte, "erststart.sh"), 0o755)
   shutil.copyfile(os.path.join(HIER, "user-data"), os.path.join(karte, "user-data.akkuwerkzeug"))
   shutil.copyfile(os.path.join(HIER, "LIESMICH-Karte.txt"), os.path.join(karte, "LIESMICH.txt"))
   for d in debs:
      shutil.copyfile(d, os.path.join(karte, "pakete", os.path.basename(d)))
   if os.path.isfile(os.path.join(a.pakete, "HERKUNFT.txt")):
      shutil.copyfile(os.path.join(a.pakete, "HERKUNFT.txt"), os.path.join(karte, "pakete", "HERKUNFT.txt"))

   # SHA256SUMS über alle Dateien in akkuwerkzeug/ / over all files in akkuwerkzeug/
   dateien = []
   for w, _, ds in os.walk(karte):
      for d in ds:
         rel = os.path.relpath(os.path.join(w, d), karte).replace(os.sep, "/")
         if rel != "SHA256SUMS":
            dateien.append(rel)
   with open(os.path.join(karte, "SHA256SUMS"), "w", encoding="utf-8", newline="\n") as f:
      for rel in sorted(dateien):
         f.write("%s  %s\n" % (sha256_datei(os.path.join(karte, rel)), rel))

   groesse = sum(os.path.getsize(os.path.join(w, d)) for w, _, ds in os.walk(karte) for d in ds)
   print("Ordner / folder: %s" % wurzel)
   print("akkuwerkzeug/ (kommt auf bootfs / goes to bootfs): %d Byte = %.1f MiB, %.1f %% des freien Platzes auf "
         "bootfs (%d KiB frei im Grundabbild) / of free bootfs space"
         % (groesse, groesse / 1048576, 100.0 * groesse / 1024 / BOOTFS_FREI_KIB, BOOTFS_FREI_KIB))
   if groesse / 1024 > BOOTFS_FREI_KIB * 0.8:
      print("WARNUNG: knapp auf bootfs / tight on bootfs")

   if fehlend:
      print()
      print("KEIN ZIP: Offline-Zusatzpakete fehlen für / NO ZIP: offline extra packages missing for: %s"
            % ", ".join(fehlend))
      print("Holen (braucht Internet, nur beim Bau) / fetch (needs internet, build time only):")
      print("  python3 -I pi/abbild/pakete_holen.py %s %s \"%s\""
            % (a.pakete, a.info or "<GRUNDABBILD.info>",
               ", ".join(" | ".join(g) for g in abhaengigkeiten())))
      return 3

   zipname = os.path.join(a.ausgabe, "Akku-Werkzeug-%s-Pi-Karte.zip" % v)
   if os.path.exists(zipname):
      os.remove(zipname)
   with zipfile.ZipFile(zipname, "w", zipfile.ZIP_DEFLATED) as z:
      for w, ordner, ds in os.walk(wurzel):
         ordner.sort()
         for d in sorted(ds):
            p = os.path.join(w, d)
            rel = os.path.join(ORDNERNAME, os.path.relpath(p, wurzel)).replace(os.sep, "/")
            zi = zipfile.ZipInfo.from_file(p, rel)
            zi.external_attr = ((0o100755 if os.stat(p).st_mode & stat.S_IXUSR else 0o100644) << 16)
            zi.compress_type = zipfile.ZIP_DEFLATED
            with open(p, "rb") as f:
               z.writestr(zi, f.read())
   print("Zip: %s (%d Byte, sha256 %s)" % (zipname, os.path.getsize(zipname), sha256_datei(zipname)))
   return 0


if __name__ == "__main__":
   sys.exit(main())
