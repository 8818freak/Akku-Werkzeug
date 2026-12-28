#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Baut das Debian-Paket „akkuwerkzeug“ (Architecture: all) aus dem Quelltext – ohne dpkg-deb, nur mit Python.
# Läuft auf dem Mac und auf dem Pi. Das .deb ist ein ar-Archiv aus debian-binary, control.tar.xz und data.tar.xz
# (Aufbau laut deb(5)); alle Dateien gehören root:root, Zeitstempel einheitlich (SOURCE_DATE_EPOCH).
# Builds the Debian package "akkuwerkzeug" (Architecture: all) from source – without dpkg-deb, Python only.
# Runs on the Mac and on the Pi. The .deb is an ar archive of debian-binary, control.tar.xz, data.tar.xz (deb(5)).
#
# Aufruf / usage:   python3 pi/deb/bauen.py [--ausgabe ORDNER] [--revision 1]
# Ergebnis / result: pi/deb/ausgabe/akkuwerkzeug_<Fassung>-<Revision>_all.deb
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import argparse
import hashlib
import io
import os
import re
import stat
import sys
import tarfile

HIER = os.path.dirname(os.path.abspath(__file__))
PROJEKT = os.path.dirname(os.path.dirname(HIER))
QUELLE = os.path.join(PROJEKT, "src")
PAKET = os.path.join(HIER, "paket")
ZIEL_LIB = "usr/lib/akkuwerkzeug"

# Was nicht ins Paket gehört / what does not belong into the package
AUSLASSEN_ORDNER = {"__pycache__", ".git", ".pytest_cache"}
AUSLASSEN_MUSTER = re.compile(r"(\.vor-[^/]*|\.bak[^/]*|\.pyc|\.pyo|\.orig|~|\.DS_Store|\.swp)$")
# 0.9.3: auch der Aktualisierungshelfer / 0.9.3: also the update helper
AUSFUEHRBAR = re.compile(r"^(usr/bin/|usr/sbin/|usr/lib/akkuwerkzeug/ram_abgleich\.py$|usr/lib/akkuwerkzeug/start\.py$|"
                         r"usr/lib/akkuwerkzeug/aktualisieren$)")

COPYRIGHT = """Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Mathias Akku-Werkzeug (beruht auf pyalc7t)

Files: *
Copyright: pyalc7t (c) Joachim Siebold; Protokoll nach alc7t.bas (c) Frank Steinberg;
 Mac-/Pi-Erweiterungen (c) 2026 Mathias
License: GPL-2+
 This program is free software; you can redistribute it and/or modify it under the terms of the
 GNU General Public License as published by the Free Software Foundation; either version 2 of the
 License, or (at your option) any later version.
 .
 On Debian systems, the full text of the GNU General Public License version 2 can be found in
 the file `/usr/share/common-licenses/GPL-2'.
"""


def fassung():
   """MAC_VERSION aus alccore.py lesen (ohne Import, damit kein Qt geladen wird).
   read MAC_VERSION from alccore.py (no import, so that Qt is not loaded)."""
   with open(os.path.join(QUELLE, "pyalc7t", "alccore.py"), encoding="utf-8") as f:
      m = re.search(r'^MAC_VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
   if not m:
      sys.exit("MAC_VERSION nicht gefunden")
   return m.group(1)


def sammeln():
   """Liste (paketpfad, quelldatei oder bytes). / list of (package path, source file or bytes)."""
   eintraege = {}

   def baum(wurzel, ziel):
      """Ordner rekursiv (sortiert, ohne ausgelassene Ordner/Dateien) unter ziel ins Paket aufnehmen.
      add a folder recursively (sorted, without excluded folders/files) below ziel to the package."""
      for w, ordner, dateien in os.walk(wurzel):
         ordner[:] = sorted(o for o in ordner if o not in AUSLASSEN_ORDNER)
         for n in sorted(dateien):
            if AUSLASSEN_MUSTER.search(n):
               continue
            q = os.path.join(w, n)
            rel = os.path.relpath(q, wurzel).replace(os.sep, "/")
            eintraege[(ziel + "/" + rel).lstrip("/")] = q

   # statische Dateien (ohne DEBIAN) / static files (without DEBIAN)
   for w, ordner, dateien in os.walk(PAKET):
      ordner[:] = sorted(o for o in ordner if o != "DEBIAN")
      for n in sorted(dateien):
         if AUSLASSEN_MUSTER.search(n):
            continue
         q = os.path.join(w, n)
         eintraege[os.path.relpath(q, PAKET).replace(os.sep, "/")] = q
   # Programm / program
   eintraege[ZIEL_LIB + "/start.py"] = os.path.join(QUELLE, "start.py")
   baum(os.path.join(QUELLE, "pyalc7t"), ZIEL_LIB + "/pyalc7t")
   # Doku / documentation
   eintraege["usr/share/doc/akkuwerkzeug/copyright"] = COPYRIGHT.encode("utf-8")
   # 0.9.3: pi/LIESMICH.md sind interne Notizen und kommen nicht mehr ins Paket; die öffentliche Kurzanleitung
   # (DE + EN) liegt als statische Datei paket/usr/share/doc/akkuwerkzeug/README bei.
   # 0.9.3: pi/LIESMICH.md is internal and no longer packaged; the public short guide (DE + EN) is the static file
   # paket/usr/share/doc/akkuwerkzeug/README.
   return dict(sorted(eintraege.items()))


def inhalt(q):
   """Bytes direkt oder den Inhalt der Datei q. / the bytes directly or the content of the file q."""
   if isinstance(q, bytes):
      return q
   with open(q, "rb") as f:
      return f.read()


def tar_bauen(dateien, zeit, stufe=6):
   """tar.xz mit ./-Pfaden, root:root, Ordnereinträgen; stufe = xz-Stufe (0.9.3: Tests nehmen 0, schneller).
   tar.xz with ./ paths, root:root, directory entries; stufe = xz preset (0.9.3: tests use 0, faster)."""
   puffer = io.BytesIO()
   ordner_gesehen = set()
   with tarfile.open(fileobj=puffer, mode="w:xz", format=tarfile.GNU_FORMAT, preset=stufe) as t:
      def ordner_eintrag(pfad):
         """Fehlende Ordnereinträge (0755, root) für alle Elternordner von pfad anlegen – nur einmal je Ordner.
         add missing directory entries (0755, root) for all parents of pfad – once per directory."""
         teile = pfad.split("/")
         for i in range(1, len(teile) + 1):
            o = "/".join(teile[:i])
            if o and o not in ordner_gesehen:
               ordner_gesehen.add(o)
               ti = tarfile.TarInfo("./" + o + "/")
               ti.type = tarfile.DIRTYPE; ti.mode = 0o755; ti.mtime = zeit
               ti.uid = ti.gid = 0; ti.uname = ti.gname = "root"
               t.addfile(ti)
      root = tarfile.TarInfo("./"); root.type = tarfile.DIRTYPE; root.mode = 0o755; root.mtime = zeit
      root.uname = root.gname = "root"
      t.addfile(root)
      for pfad, (daten, modus) in dateien.items():
         ordner_eintrag(os.path.dirname(pfad))
         ti = tarfile.TarInfo("./" + pfad)
         ti.size = len(daten); ti.mode = modus; ti.mtime = zeit
         ti.uid = ti.gid = 0; ti.uname = ti.gname = "root"
         t.addfile(ti, io.BytesIO(daten))
   return puffer.getvalue()


def ar_bauen(teile, zeit):
   """Gemeinsames ar-Format (wie dpkg-deb): Namen ≤ 15 Zeichen ohne Schrägstrich, 60-Byte-Kopf, auf 2 Byte aufgefüllt.
   common ar format (like dpkg-deb): names ≤ 15 characters, 60-byte header, padded to 2 bytes."""
   aus = [b"!<arch>\n"]
   for name, daten in teile:
      kopf = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, zeit, 0, 0, "100644", len(daten))
      assert len(kopf) == 60
      aus.append(kopf.encode("ascii"))
      aus.append(daten)
      if len(daten) % 2:
         aus.append(b"\n")
   return b"".join(aus)


def main():
   """Befehlszeile lesen, Quellen sammeln, control/data bauen und das .deb schreiben.
   read the command line, collect the sources, build control/data and write the .deb."""
   ap = argparse.ArgumentParser(description="Debian-Paket akkuwerkzeug bauen / build Debian package")
   ap.add_argument("--ausgabe", default=os.path.join(HIER, "ausgabe"))
   ap.add_argument("--revision", default="1")
   # 0.9.3: schwächere Kompression für Tests / weaker compression for tests
   ap.add_argument("--xz-stufe", type=int, default=6, choices=range(0, 10))
   a = ap.parse_args()
   version = "%s-%s" % (fassung(), a.revision)
   quellen = sammeln()
   # reproduzierbar: Zeit = jüngste Quelldatei (oder SOURCE_DATE_EPOCH) / reproducible: newest source file
   zeit = int(os.environ.get("SOURCE_DATE_EPOCH") or max(
      [os.path.getmtime(q) for q in quellen.values() if isinstance(q, str)] +
      [os.path.getmtime(os.path.join(PAKET, "DEBIAN", n)) for n in os.listdir(os.path.join(PAKET, "DEBIAN"))]))

   daten = {}
   for pfad, q in quellen.items():
      modus = 0o755 if AUSFUEHRBAR.search(pfad) else 0o644
      daten[pfad] = (inhalt(q), modus)
   groesse_kib = sum((len(d) + 1023) // 1024 for d, _ in daten.values())

   with open(os.path.join(PAKET, "DEBIAN", "control.in"), encoding="utf-8") as f:
      control = f.read().replace("@VERSION@", version).replace("@GROESSE@", str(groesse_kib))
   md5 = "".join("%s  %s\n" % (hashlib.md5(d).hexdigest(), p) for p, (d, _) in daten.items())
   steuer = {"control": (control.encode("utf-8"), 0o644), "md5sums": (md5.encode("utf-8"), 0o644)}
   for n in ("conffiles", "preinst", "postinst", "prerm", "postrm"):
      q = os.path.join(PAKET, "DEBIAN", n)
      if os.path.exists(q):
         steuer[n] = (inhalt(q), 0o644 if n == "conffiles" else 0o755)
   # conffiles müssen im Paket stehen / conffiles must exist in the package
   with open(os.path.join(PAKET, "DEBIAN", "conffiles"), encoding="utf-8") as f:
      for z in f.read().split():
         if z.lstrip("/") not in daten:
            sys.exit("conffile fehlt im Paket: %s" % z)

   deb = ar_bauen([("debian-binary", b"2.0\n"),
                   ("control.tar.xz", tar_bauen(steuer, zeit, a.xz_stufe)),
                   ("data.tar.xz", tar_bauen(daten, zeit, a.xz_stufe))], zeit)
   os.makedirs(a.ausgabe, exist_ok=True)
   ziel = os.path.join(a.ausgabe, "akkuwerkzeug_%s_all.deb" % version)
   with open(ziel, "wb") as f:
      f.write(deb)
   print("Gebaut: %s (%d Dateien, %d KiB installiert, %.1f MB Paket)" % (ziel, len(daten), groesse_kib, len(deb) / 1e6))
   print("sha256: %s" % hashlib.sha256(deb).hexdigest())
   return 0


if __name__ == "__main__":
   sys.exit(main())
