#!/usr/bin/python3
# -*- coding: utf-8 -*-
# Akku-Werkzeug (Raspberry Pi): RAM-Puffer der Daten – ab Werk AUS, eingeschaltet mit
# „akkuwerkzeug-sd-schonen ram-an“ bzw. „an“.
# Akku-Werkzeug (Raspberry Pi): RAM buffer of the data – OFF by default.
#
#   ram_abgleich.py holen     dauerhafte Ablage → /run/akkuwerkzeug/daten (vor dem Dienststart, als root)
#   ram_abgleich.py sichern   /run/akkuwerkzeug/daten → dauerhafte Ablage (Zeitgeber und nach dem Dienstende)
#
# Dauerhafte Ablage: /var/lib/akkuwerkzeug/daten (SD) oder /var/lib/akkuwerkzeug/ablage/daten (Netz/USB).
# SQLite-Dateien werden nie roh kopiert, sondern über die SQLite-Backup-API (auch bei laufendem Dienst stimmig).
# Ist das Netzlaufwerk weg, wird einmalig auf die SD-Karte ausgewichen (/var/lib/akkuwerkzeug/notablage) und
# deutlich gemeldet. Sind die Daten größer als 25 % des RAM, bleibt der RAM-Puffer aus (Dienst arbeitet direkt).
# SQLite files are copied via the backup API; if the network share is gone, fall back to the SD card once.
# 0.9.3: HTTPS-Zertifikate (privater CA-Schlüssel, Ordner pyalc7t/Zertifikate, *.key) werden nie abgeglichen: Sie
# liegen dauerhaft lokal auf der SD-Karte (/var/lib/akkuwerkzeug/zertifikate). Alte Kopien in einer Ablage werden
# beim Holen/Sichern dorthin übernommen (falls dort noch keine sind) und in der Ablage gelöscht.
# 0.9.3: HTTPS certificates (private CA key) are never synced: they stay locally on the SD card. Old copies in a
# storage are taken over there (if none yet) and deleted from the storage.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
# Stand 0.87: vorbereitet, nur auf dem Mac in Scratch-Ordnern getestet. / prepared, tested only in scratch folders.

import datetime
import os
import pwd
import shutil
import sqlite3
import subprocess
import sys

KONF = os.environ.get("AKKUWERKZEUG_PI_CONF", "/etc/akkuwerkzeug/pi.conf")
BASIS = os.environ.get("AKKUWERKZEUG_BASIS", "/var/lib/akkuwerkzeug")
RAM = os.environ.get("AKKUWERKZEUG_RAM", "/run/akkuwerkzeug")
BENUTZER = "akkuwerkzeug"
SQLITE_ENDUNGEN = (".db", ".sqlite", ".sqlite3")
RAM_ANTEIL = 0.25
# 0.9.3: nie abgleichen / never sync
ZERT_LOKAL = os.environ.get("AKKUWERKZEUG_ZERTIFIKATE_ORDNER") or os.path.join(BASIS, "zertifikate")
GEHEIM_ORDNER = ("Zertifikate",)
GEHEIM_ENDUNGEN = (".key",)


def konf():
   """Liest pi.conf (Zeilen SCHLÜSSEL=Wert, # = Kommentar); fehlt die Datei, gibt es {}.
      Reads pi.conf (lines KEY=value, # = comment); if the file is missing it returns {}."""
   d = {}
   try:
      with open(KONF, encoding="utf-8") as f:
         for z in f:
            z = z.strip()
            if z and not z.startswith("#") and "=" in z:
               k, v = z.split("=", 1)
               d[k.strip()] = v.strip()
   except OSError:
      pass
   return d


def melden(text):
   """Meldung auf die Konsole und ins Systemprotokoll (logger); Fehler beim Protokollieren werden ignoriert.
      Message to the console and to the system log (logger); logging errors are ignored."""
   print(text, flush=True)
   try:
      subprocess.run(["logger", "-t", "akkuwerkzeug", text], timeout=5)
   except Exception:
      pass


def eingehaengt(pfad):
   return os.path.ismount(pfad)


def dauerhaft():
   """Ordner der dauerhaften Ablage (SD oder eingehängtes Netz-/USB-Laufwerk). / persistent storage folder
      (SD or a mounted network/USB drive)."""
   if konf().get("ABLAGE", "sd") in ("smb", "nfs", "usb"):
      return os.path.join(BASIS, "ablage", "daten")
   return os.path.join(BASIS, "daten")


def groesse(ordner):
   """Gesamtgröße aller Dateien in dem Ordner in Byte. / total size of all files in the folder in bytes."""
   s = 0
   for wurzel, _, dateien in os.walk(ordner):
      for n in dateien:
         try:
            s += os.path.getsize(os.path.join(wurzel, n))
         except OSError:
            pass
   return s


def ram_gesamt():
   """Arbeitsspeicher laut /proc/meminfo in Byte; ohne Linux wird 1 GiB angenommen.
      RAM size from /proc/meminfo in bytes; without Linux 1 GiB is assumed."""
   try:
      with open("/proc/meminfo") as f:
         for z in f:
            if z.startswith("MemTotal:"):
               return int(z.split()[1]) * 1024
   except OSError:
      pass
   return 1 << 30


def kopieren(quelle, ziel):
   """Ordner abgleichen: SQLite per Backup-API, sonst nur geänderte Dateien (Größe + Zeit), jeweils über „.neu“
      atomar ersetzt. Im Ziel überzählige Dateien bleiben liegen.
      Sync folder: SQLite via the backup API, otherwise only changed files (size + time), each replaced atomically
      via ".neu". Extra files in the target are not removed."""
   for wurzel, ordner, dateien in os.walk(quelle):
      ordner[:] = [o for o in ordner if o not in GEHEIM_ORDNER]     # 0.9.3: Zertifikate bleiben lokal / stay local
      rel = os.path.relpath(wurzel, quelle)
      zo = os.path.normpath(os.path.join(ziel, rel))
      os.makedirs(zo, exist_ok=True)
      for n in dateien:
         if n.endswith(("-wal", "-shm", "-journal")):
            continue                      # gehören zur Datenbank, die Backup-API nimmt sie mit
         if n.endswith(GEHEIM_ENDUNGEN):
            continue                      # 0.9.3: private Schlüssel nie kopieren / never copy private keys
         q = os.path.join(wurzel, n)
         z = os.path.join(zo, n)
         if n.endswith(SQLITE_ENDUNGEN):
            neu = z + ".neu"
            src = sqlite3.connect("file:%s?mode=ro" % q, uri=True, timeout=30)
            dst = sqlite3.connect(neu)
            with dst:
               src.backup(dst)
            src.close(); dst.close()
            os.replace(neu, z)
            continue
         try:
            sq = os.stat(q)
            if os.path.exists(z):
               sz = os.stat(z)
               if sz.st_size == sq.st_size and int(sz.st_mtime) == int(sq.st_mtime):
                  continue
            shutil.copy2(q, z + ".neu")
            os.replace(z + ".neu", z)
         except FileNotFoundError:
            pass


def besitzer(ordner):
   """Gibt den Ordnerbaum dem Dienstbenutzer (holen läuft als root). / hands the folder tree to the service user
   (holen runs as root)."""
   try:
      pw = pwd.getpwnam(BENUTZER)
   except KeyError:
      return
   for wurzel, ordner_, dateien in os.walk(ordner):
      for n in [wurzel] + [os.path.join(wurzel, d) for d in dateien]:
         try:
            os.chown(n, pw.pw_uid, pw.pw_gid)
         except OSError:
            pass


def zertifikate_herausnehmen(daten):
   """0.9.3: Zertifikate aus einer Ablage (daten/pyalc7t/Zertifikate) an den lokalen Ort auf der SD-Karte übernehmen,
      falls dort noch keine CA liegt, und in der Ablage löschen. True, wenn etwas entfernt wurde.
      0.9.3: take certificates from a storage over to the local place on the SD card (if no CA is there yet) and
      delete them from the storage. True if something was removed."""
   alt = os.path.join(daten, "pyalc7t", "Zertifikate")
   if not os.path.isdir(alt) or os.path.realpath(alt) == os.path.realpath(ZERT_LOKAL):
      return False
   if not os.path.isfile(os.path.join(ZERT_LOKAL, "ca.key")) and os.path.isfile(os.path.join(alt, "ca.key")):
      os.makedirs(ZERT_LOKAL, mode=0o700, exist_ok=True)
      os.chmod(ZERT_LOKAL, 0o700)
      for n in sorted(os.listdir(alt)):
         q = os.path.join(alt, n)
         if os.path.isfile(q) and not n.endswith(".neu"):
            z = os.path.join(ZERT_LOKAL, n)
            shutil.copy2(q, z)
            os.chmod(z, 0o600 if n.endswith(GEHEIM_ENDUNGEN) else 0o644)
      besitzer(ZERT_LOKAL)
      melden("HTTPS-Zertifikate nach %s übernommen (bleiben auf der SD-Karte)" % ZERT_LOKAL)
   shutil.rmtree(alt, ignore_errors=True)
   melden("HTTPS-Zertifikate aus %s entfernt – sie werden nicht mehr abgeglichen" % alt)
   return True


def holen():
   """Vor dem Dienststart: dauerhafte Ablage in den RAM laden und die Marke „ram-puffer-aktiv“ setzen; bei zu
      großen Daten bleibt der Puffer aus (Marke wird entfernt).
      Before service start: load persistent storage into RAM and set the "ram-puffer-aktiv" marker; if the data
      is too large the buffer stays off (marker is removed)."""
   quelle = dauerhaft()
   ziel = os.path.join(RAM, "daten")
   marke = os.path.join(RAM, "ram-puffer-aktiv")
   os.makedirs(RAM, exist_ok=True)
   if quelle.startswith(os.path.join(BASIS, "ablage")) and not eingehaengt(os.path.join(BASIS, "ablage")):
      # Netzlaufwerk fehlt: zuletzt gesicherten Stand von der SD-Notablage nehmen / share missing
      not_ = os.path.join(BASIS, "notablage")
      melden("WARNUNG: Netzlaufwerk nicht eingehängt – nehme %s" % (not_ if os.path.isdir(not_) else "leeren Stand"))
      quelle = not_
   if os.path.isdir(quelle) and groesse(quelle) > RAM_ANTEIL * ram_gesamt():
      # Mac-App 0.9.2: Anteil formatiert ausgeben (bisher stand „25 %%“ wörtlich da) / print the share formatted
      melden("WARNUNG: Daten größer als %d %% des RAM – RAM-Puffer bleibt aus, Dienst arbeitet direkt"
             % round(RAM_ANTEIL * 100))
      if os.path.exists(marke):
         os.unlink(marke)
      return 0
   if os.path.isdir(quelle):
      zertifikate_herausnehmen(quelle)
      kopieren(quelle, ziel)
   os.makedirs(ziel, exist_ok=True)
   besitzer(RAM)
   with open(marke, "w") as f:
      f.write(quelle + "\n")
   melden("RAM-Puffer geladen aus %s" % quelle)
   return 0


def sichern():
   """RAM-Stand in die dauerhafte Ablage schreiben (nur bei aktivem Puffer); fehlt das Netzlaufwerk, auf die
      SD-Notablage. Rückgabe 0 = gut, 1 = Fehler.
      Write the RAM state to persistent storage (only with an active buffer); if the share is missing, to the SD
      fallback folder. Returns 0 = ok, 1 = error."""
   quelle = os.path.join(RAM, "daten")
   if not os.path.exists(os.path.join(RAM, "ram-puffer-aktiv")) or not os.path.isdir(quelle):
      return 0
   ziel = dauerhaft()
   if ziel.startswith(os.path.join(BASIS, "ablage")) and not eingehaengt(os.path.join(BASIS, "ablage")):
      ziel = os.path.join(BASIS, "notablage")
      melden("WARNUNG: Netzlaufwerk nicht erreichbar – sichere ersatzweise auf die SD-Karte (%s). "
             "Bitte Netzlaufwerk prüfen (akkuwerkzeug-netzablage pruefen)." % ziel)
   try:
      kopieren(quelle, ziel)
      zertifikate_herausnehmen(ziel)
   except (OSError, sqlite3.Error) as e:
      melden("FEHLER beim Sichern nach %s: %s" % (ziel, e))
      return 1
   jetzt = datetime.datetime.now().replace(microsecond=0).isoformat()
   with open(os.path.join(RAM, "letzter-abgleich"), "w") as f:
      f.write("%s → %s\n" % (jetzt, ziel))
   return 0


if __name__ == "__main__":
   art = sys.argv[1] if len(sys.argv) > 1 else ""
   if art == "holen":
      sys.exit(holen())
   if art == "sichern":
      sys.exit(sichern())
   print("Aufruf: ram_abgleich.py holen|sichern")
   sys.exit(1)
