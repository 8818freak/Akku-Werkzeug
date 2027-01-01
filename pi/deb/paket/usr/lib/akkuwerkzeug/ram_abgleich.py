#!/usr/bin/python3
# -*- coding: utf-8 -*-
# Akku-Werkzeug (Raspberry Pi): RAM-Puffer der Daten – ab Werk AUS, eingeschaltet mit
# „akkuwerkzeug-sd-schonen ram-an“ bzw. „an“.
# Akku-Werkzeug (Raspberry Pi): RAM buffer of the data – OFF by default.
#
#   ram_abgleich.py holen     dauerhafte Ablage → /run/akkuwerkzeug/daten (vor dem Dienststart, als root)
#   ram_abgleich.py sichern   /run/akkuwerkzeug/daten → dauerhafte Ablage (Zeitgeber und nach dem Dienstende)
#   ram_abgleich.py vorbereiten  vor jedem Dienststart (root): einmaliger Abgleich SD/Ablage, Notablage zurückführen
#   ram_abgleich.py uebergang [usb|smb|nfs]  Abgleich SD/Ablage sofort (akkuwerkzeug-netzablage usb|smb|nfs)
#   ram_abgleich.py rueckweg [--trotzdem]  USB → SD nur, wenn USB neuer ist (akkuwerkzeug-netzablage sd)
#   ram_abgleich.py stand ORDNER          Stand eines Datenordners ausgeben / print the state of a data folder
#
# Dauerhafte Ablage: /var/lib/akkuwerkzeug/daten (SD) oder /var/lib/akkuwerkzeug/ablage/daten (Netz/USB).
# SQLite-Dateien werden nie roh kopiert, sondern über die SQLite-Backup-API (auch bei laufendem Dienst stimmig).
# Ist das Netzlaufwerk weg, wird einmalig auf die SD-Karte ausgewichen (/var/lib/akkuwerkzeug/notablage) und
# deutlich gemeldet. Sind die Daten größer als 25 % des RAM, bleibt der RAM-Puffer aus (Dienst arbeitet direkt in der
# Ablage – bei smb/nfs auf dem Netzlaufwerk, mit Warnung; 0.9.3.1, vorher fälschlich auf der veralteten SD-Karte).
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
   """0.9.3.1: True nur, wenn dort wirklich ein Laufwerk eingehängt ist. Mit x-systemd.automount ist der Punkt immer
      ein „autofs“-Einhängepunkt – auch ohne Laufwerk; deshalb erst zugreifen (löst das Einhängen aus), dann in
      /proc/mounts nach einem Eintrag suchen, der nicht autofs ist. AKKUWERKZEUG_TEST_EINGEHAENGT=0/1 nur für Prüfungen.
      0.9.3.1: True only if a drive is really mounted there. With x-systemd.automount the point is always an autofs
      mount, even without a drive; so touch it first (triggers the mount), then look for a non-autofs entry."""
   test = os.environ.get("AKKUWERKZEUG_TEST_EINGEHAENGT")
   if test:
      return test == "1"
   try:
      os.listdir(pfad)
   except OSError:
      pass
   ziel = os.path.realpath(pfad)
   try:
      with open("/proc/mounts", encoding="utf-8", errors="replace") as f:
         for z in f:
            t = z.split()
            if len(t) >= 3 and t[1].replace("\\040", " ") == ziel and t[2] != "autofs":
               return True
      return False
   except OSError:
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
      # 0.9.3.1: sagen, wo der Dienst dann arbeitet (akkuwerkzeug-dienst); bei smb/nfs direkt auf dem Netzlaufwerk
      # 0.9.3.1: say where the service then works; with smb/nfs directly on the share
      if konf().get("ABLAGE", "sd") in ("smb", "nfs") and quelle == dauerhaft():
         melden("WARNUNG: Daten größer als %d %% des RAM – RAM-Puffer bleibt aus, der Dienst arbeitet DIREKT auf dem "
                "Netzlaufwerk (%s). Ein hängendes Netzlaufwerk kann den Dienst ausbremsen. Abhilfe: Daten verkleinern "
                "oder USB-Ablage." % (round(RAM_ANTEIL * 100), quelle))
      else:
         melden("WARNUNG: Daten größer als %d %% des RAM – RAM-Puffer bleibt aus, Dienst arbeitet direkt in %s"
                % (round(RAM_ANTEIL * 100), quelle))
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


def protokoll_sichern(ziel):
   """0.9.3.1: Fehlerprotokoll des Dienstes aus dem RAM (RAM/protokoll, siehe akkuwerkzeug-dienst) neben die Daten in
      der eingehängten Ablage kopieren (smb/nfs; bei USB schreibt der Dienst direkt dorthin). Nie auf die SD-Karte oder
      die Notablage. Fehler werden nur gemeldet – das Protokoll darf die Datensicherung nicht scheitern lassen.
      0.9.3.1: copy the service's error log from RAM next to the data on the mounted storage (smb/nfs; with USB the
      service writes there directly). Never to the SD card or the fallback folder. Errors are only reported."""
   quelle = os.path.join(RAM, "protokoll")
   ablage = os.path.join(BASIS, "ablage")
   if not os.path.isdir(quelle) or not ziel.startswith(ablage) or not eingehaengt(ablage):
      return False
   try:
      kopieren(quelle, os.path.join(ablage, "protokoll"))
   except OSError as e:
      melden("WARNUNG: Protokoll nicht auf die Ablage kopiert: %s" % e)
      return False
   return True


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
   protokoll_sichern(ziel)
   jetzt = datetime.datetime.now().replace(microsecond=0).isoformat()
   with open(os.path.join(RAM, "letzter-abgleich"), "w") as f:
      f.write("%s → %s\n" % (jetzt, ziel))
   return 0


# --------------------------------------------------------------------------- 0.9.3.1: Datenort-Wechsel / data location
# Ablage auf USB arbeitet jetzt wirklich auf dem USB-Laufwerk (auch ohne RAM-Puffer, siehe akkuwerkzeug-dienst),
# ebenso smb/nfs ohne RAM-Puffer (Daten > 25 % RAM) direkt auf dem Netzlaufwerk. Früher lief der Dienst dann weiter auf
# der SD-Karte, die Kopie in der Ablage veraltete. Darum: Stände vergleichen, der neuere gewinnt, der ältere wird mit
# Zeitstempel weggelegt – NIE gelöscht.
# USB storage now really works on the USB drive (also without RAM buffer), likewise smb/nfs without RAM buffer directly
# on the share. Before, the service kept working on the SD card and the copy in the storage went stale. So: compare
# both states, the newer one wins, the older one is put aside with a time stamp – NEVER deleted.

MERKER = ".akkuwerkzeug-uebergang-0.9.3.1"     # auf dem Laufwerk / on the drive
DB_NAME = os.path.join("pyalc7t", "akkus.sqlite")
# Spalten mit Zeitangaben „JJJJ-MM-TT HH:MM[:SS]“ / columns holding times
ZEIT_SQL = ("SELECT max(zeit) FROM logbuch", "SELECT max(start) FROM vorgaenge", "SELECT max(ende) FROM vorgaenge",
            "SELECT max(zeit) FROM papierkorb")


def sicherungsordner_sd():
   """Ordner für weggelegte Stände auf der SD-Karte (außerhalb von /var/lib/akkuwerkzeug, damit das Zurückspielen
      einer Update-Sicherung sie nicht berührt). / folder for set-aside states on the SD card."""
   return os.environ.get("AKKUWERKZEUG_ABLAGESICHERUNG") or (BASIS.rstrip("/") + "-ablagesicherung")


def zeitstempel():
   return datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")


def protokollieren(text):
   """melden() und zusätzlich in Protokoll.txt im Sicherungsordner der SD-Karte (dauerhafte Spur des Wechsels).
      melden() plus Protokoll.txt in the SD backup folder (permanent trace of the change)."""
   melden(text)
   try:
      o = sicherungsordner_sd()
      os.makedirs(o, mode=0o750, exist_ok=True)
      with open(os.path.join(o, "Protokoll.txt"), "a", encoding="utf-8") as f:
         f.write("%s  %s\n" % (datetime.datetime.now().replace(microsecond=0).isoformat(), text))
   except OSError:
      pass


def _zeit_norm(v):
   """„JJJJ-MM-TT HH:MM[:SS]“ vergleichbar machen; sonst "". / make comparable; otherwise ""."""
   v = str(v or "").strip().replace("T", " ")[:19]
   if len(v) >= 10 and v[:4].isdigit() and v[4] == "-" and v[7] == "-":
      return v
   return ""


def stand(ordner):
   """Stand eines Datenordners (XDG_DATA_HOME): jüngster Eintrag in der Datenbank (Logbuch, Vorgänge, Papierkorb),
      Zahl der Einträge, Änderungszeit der Datenbank samt -wal und jüngste Datei im ganzen Ordner.
      State of a data folder: newest entry in the database, number of entries, modification time of the database
      incl. -wal and newest file in the whole folder."""
   s = dict(ordner=ordner, da=os.path.isdir(ordner), db=False, inhalt="", eintraege=0, dbzeit=0.0, datei=0.0,
            dateien=0, fehler="")
   if not s["da"]:
      return s
   db = os.path.join(ordner, DB_NAME)
   for n in (db, db + "-wal"):
      try:
         s["dbzeit"] = max(s["dbzeit"], os.stat(n).st_mtime)
      except OSError:
         pass
   if os.path.isfile(db):
      s["db"] = True
      try:
         con = sqlite3.connect("file:%s?mode=ro" % db.replace("?", "%3f").replace("#", "%23"), uri=True, timeout=10)
         try:
            for sql in ZEIT_SQL:
               try:
                  z = _zeit_norm(con.execute(sql).fetchone()[0])
               except sqlite3.Error:
                  continue
               s["inhalt"] = max(s["inhalt"], z)
            for t in ("logbuch", "vorgaenge"):
               try:
                  s["eintraege"] += con.execute("SELECT count(*) FROM %s" % t).fetchone()[0]
               except sqlite3.Error:
                  pass
         finally:
            con.close()
      except sqlite3.Error as e:
         s["fehler"] = str(e)
   for wurzel, ordner_, dateien in os.walk(ordner):
      ordner_[:] = [o for o in ordner_ if o not in GEHEIM_ORDNER]
      for n in dateien:
         if n.endswith(".neu"):
            continue
         try:
            s["datei"] = max(s["datei"], os.stat(os.path.join(wurzel, n)).st_mtime)
            s["dateien"] += 1
         except OSError:
            pass
   return s


def stand_text(s):
   """Kurzbeschreibung eines Stands fürs Protokoll. / short description for the log."""
   if not s["da"]:
      return "%s: nicht vorhanden" % s["ordner"]
   def z(t):
      return datetime.datetime.fromtimestamp(t).replace(microsecond=0).isoformat(" ") if t else "-"
   return ("%s: jüngster Eintrag %s, %d Einträge (Logbuch+Vorgänge), Datenbank geändert %s, jüngste Datei %s, "
           "%d Dateien%s" % (s["ordner"], s["inhalt"] or "-", s["eintraege"], z(s["dbzeit"]), z(s["datei"]),
                            s["dateien"], (", Datenbank NICHT lesbar: " + s["fehler"]) if s["fehler"] else ""))


def vergleichen(a, b):
   """Welcher Stand ist neuer? Erst der jüngste Eintrag in der Datenbank, bei Gleichstand die jüngste Änderung
      (Datenbank inkl. -wal oder andere Datei, z. B. Einstellungen). Rückgabe ("a"|"b"|"gleich", Grund).
      Which state is newer? First the newest database entry, on a tie the newest change. Returns (winner, reason)."""
   if a["inhalt"] != b["inhalt"]:
      return ("a" if a["inhalt"] > b["inhalt"] else "b"), "jüngster Eintrag in der Datenbank"
   ta, tb = max(a["dbzeit"], a["datei"]), max(b["dbzeit"], b["datei"])
   if abs(ta - tb) > 2:
      return ("a" if ta > tb else "b"), "jüngste Änderung (Datenbank samt -wal bzw. Datei)"
   return "gleich", "gleicher Stand"


def hat_daten(ordner):
   """True, wenn der Ordner mindestens einen Eintrag hat (Lesefehler = False).
   True if the folder has at least one entry (read error = False)."""
   try:
      return any(True for _ in os.scandir(ordner))
   except OSError:
      return False


def weglegen(ordner, zielordner, name):
   """Ordner per Umbenennen (gleiches Laufwerk) nach zielordner/<Zeitstempel>-name legen. Nie löschen. Rückgabe Ziel.
      Move the folder by renaming (same drive) to zielordner/<time stamp>-name. Never delete. Returns the target."""
   os.makedirs(zielordner, mode=0o750, exist_ok=True)
   ziel = os.path.join(zielordner, "%s-%s" % (zeitstempel(), name))
   i = 2
   while os.path.lexists(ziel):
      ziel = os.path.join(zielordner, "%s-%s-%d" % (zeitstempel(), name, i))
      i += 1
   try:
      os.rename(ordner, ziel)
   except OSError:
      # anderes Laufwerk: daneben umbenennen (immer gleiches Laufwerk) / other drive: rename next to it
      ziel = "%s.sicherung-%s" % (ordner.rstrip("/"), zeitstempel())
      os.rename(ordner, ziel)
   protokollieren("Weggelegt (nicht gelöscht): %s → %s" % (ordner, ziel))
   return ziel


def ablage_ordner():
   return os.path.join(BASIS, "ablage")


def ablage_name(art=None):
   """Anzeigename der Ablage fürs Protokoll / display name of the storage for the log."""
   art = art or konf().get("ABLAGE", "sd")
   return "USB-Ablage" if art == "usb" else "Netzlaufwerk (%s)" % art


def uebergang(grund="erster Start nach dem Update", art=None):
   """Einmaliger Abgleich SD-Karte ↔ Ablage (USB, 0.9.3.1 auch smb/nfs; siehe oben). Der neuere Stand wird der
      Datenort in der Ablage (<Ablage>/daten); der ältere wird weggelegt. Danach Merker auf dem Laufwerk. art: usb,
      smb oder nfs (Vorgabe: ABLAGE aus pi.conf; beim Einrichten steht sie dort noch nicht). Rückgabe 0 = gut, 1 = Fehler.
      One-time comparison SD card ↔ storage (USB, 0.9.3.1 also smb/nfs). The newer state becomes the data location in
      the storage; the older one is put aside. Then a marker on the drive. Returns 0 = ok, 1 = error."""
   ablage = ablage_ordner()
   art = art or konf().get("ABLAGE", "sd")
   name = ablage_name(art)
   if not eingehaengt(ablage):
      protokollieren("FEHLER: %s %s nicht eingehängt – Abgleich SD/Ablage nicht möglich" % (name, ablage))
      return 1
   sd = os.path.join(BASIS, "daten")
   usb = os.path.join(ablage, "daten")
   try:
      protokollieren("Abgleich SD-Karte/%s (%s)" % (name, grund))
      a, b = stand(sd), stand(usb)
      protokollieren("  SD-Karte:    " + stand_text(a))
      protokollieren("  %-12s " % (name.split(" ")[0] + ":") + stand_text(b))
      if not hat_daten(sd):
         sieger, warum = "b", "keine Daten auf der SD-Karte"
      elif not hat_daten(usb):
         sieger, warum = "a", "keine Daten in der Ablage"
      else:
         sieger, warum = vergleichen(a, b)
      if sieger == "a":
         protokollieren("  → SD-Karte ist neuer (%s): wird der Datenort in der Ablage (%s)" % (warum, usb))
         if hat_daten(usb):
            weglegen(usb, os.path.join(ablage, "ablagesicherung"), "usb-daten" if art == "usb" else "netz-daten")
         zertifikate_herausnehmen(sd)
         kopieren(sd, usb)
         n = stand(usb)
         if n["inhalt"] != a["inhalt"] or (a["db"] and not n["db"]):
            raise OSError("Kopie in der Ablage weicht ab (%s)" % stand_text(n))
      else:
         protokollieren("  → %s bleibt der Datenort (%s)" % (name, "gleicher Stand" if sieger == "gleich" else
                                                              "neuer: " + warum))
      os.makedirs(usb, exist_ok=True)
      besitzer(usb)
      if hat_daten(sd):
         weglegen(sd, sicherungsordner_sd(), "sd-daten")
      with open(os.path.join(ablage, MERKER), "w", encoding="utf-8") as f:
         f.write("Abgleich SD-Karte/%s am %s (%s)\nSD-Karte: %s\nAblage:   %s\nErgebnis: %s (%s)\n"
                 "Weggelegte Stände: %s und %s\n"
                 % (name, datetime.datetime.now().replace(microsecond=0).isoformat(" "), grund, stand_text(a),
                    stand_text(b), {"a": "SD-Karte", "b": name, "gleich": "gleich"}[sieger], warum,
                    sicherungsordner_sd(), os.path.join(ablage, "ablagesicherung")))
      protokollieren("Abgleich SD-Karte/%s fertig – Datenort ist %s (bei smb/nfs mit RAM-Puffer dessen Quelle)"
                     % (name, usb))
      return 0
   except (OSError, sqlite3.Error) as e:
      protokollieren("FEHLER beim Abgleich SD-Karte/%s: %s – nichts gelöscht; Dienst startet nicht, bis das "
                     "behoben ist (Protokoll: %s)" % (name, e, os.path.join(sicherungsordner_sd(), "Protokoll.txt")))
      return 1


def notablage_zurueckfuehren():
   """Hat der Dienst bzw. der RAM-Puffer wegen fehlender Ablage in der Notablage auf der SD-Karte gearbeitet und ist
      die Ablage wieder da: neueren Stand nehmen, älteren weglegen (nie löschen). Rückgabe 0 = gut, 1 = Fehler.
      If the service / RAM buffer worked in the SD fallback folder and the storage is back: take the newer state,
      put the older one aside (never delete). Returns 0 = ok, 1 = error."""
   not_ = os.path.join(BASIS, "notablage")
   if not hat_daten(not_):
      return 0
   ablage = ablage_ordner()
   ziel = os.path.join(ablage, "daten")
   try:
      a, b = stand(not_), stand(ziel)
      protokollieren("Ablage wieder erreichbar – Notablage vorhanden, vergleiche:")
      protokollieren("  Notablage (SD):  " + stand_text(a))
      protokollieren("  Ablage:          " + stand_text(b))
      sieger, warum = ("a", "Ablage leer") if not hat_daten(ziel) else vergleichen(a, b)
      if sieger == "a":
         protokollieren("  → Notablage ist neuer (%s): wird in die Ablage übernommen" % warum)
         if hat_daten(ziel):
            weglegen(ziel, os.path.join(ablage, "ablagesicherung"), "daten-vor-notablage")
         kopieren(not_, ziel)
         besitzer(ziel)
      else:
         protokollieren("  → Ablage bleibt (%s)" % ("gleicher Stand" if sieger == "gleich" else "neuer: " + warum))
      weglegen(not_, sicherungsordner_sd(), "notablage")
      return 0
   except (OSError, sqlite3.Error) as e:
      protokollieren("FEHLER beim Zurückführen der Notablage: %s – nichts gelöscht" % e)
      return 1


def vorbereiten():
   """Vor jedem Dienststart (als root, ExecStartPre=+; läuft vor „holen“ des RAM-Puffers): bei ABLAGE=usb/smb/nfs
      einmalig der Abgleich SD/Ablage (Merker auf dem Laufwerk; smb/nfs seit 0.9.3.1, weil der Dienst ohne RAM-Puffer
      bisher auf der veralteten SD-Karte arbeitete); danach die Notablage zurückführen, wenn die Ablage wieder da ist.
      Fehlt die Ablage, wird das deutlich gemeldet (der Dienst arbeitet dann in der Notablage, siehe akkuwerkzeug-dienst).
      Before every service start (as root, before "holen"): with ABLAGE=usb/smb/nfs the one-time comparison SD/storage;
      then the fallback folder is brought back once the storage is there again. A missing storage is reported."""
   art = konf().get("ABLAGE", "sd")
   if art not in ("usb", "smb", "nfs"):
      return 0
   ablage = ablage_ordner()
   if not eingehaengt(ablage):
      melden("WARNUNG: Ablage (%s) nicht eingehängt – der Dienst arbeitet ersatzweise in der Notablage %s auf der "
             "SD-Karte. Wenn das Laufwerk wieder da ist, den Dienst neu starten (sudo systemctl restart "
             "akkuwerkzeug); dann wird der neuere Stand übernommen, der ältere weggelegt."
             % (ablage, os.path.join(BASIS, "notablage")))
      return 0
   if not os.path.exists(os.path.join(ablage, MERKER)):
      if uebergang(art=art) != 0:
         return 1
   return notablage_zurueckfuehren()


def rueckweg(trotzdem=False):
   """„akkuwerkzeug-netzablage sd“: USB-Daten auf die SD-Karte zurück – nur, wenn sie wirklich neuer (oder gleich)
      sind; sonst Rückgabe 3 (außer trotzdem). Vorher wird der SD-Stand immer weggelegt. 4 = Ablage nicht
      eingehängt, 1 = Fehler, 0 = gut.
      Copy USB data back to the SD card – only if it is really newer (or equal); otherwise return 3 (unless forced).
      The SD state is always put aside first. 4 = storage not mounted, 1 = error, 0 = ok."""
   ablage = ablage_ordner()
   if not eingehaengt(ablage):
      melden("Ablage %s nicht eingehängt – ihre Daten können nicht zurückkopiert werden." % ablage)
      return 4
   usb = os.path.join(ablage, "daten")
   sd = os.path.join(BASIS, "daten")
   a, b = stand(usb), stand(sd)
   protokollieren("Rückweg auf die SD-Karte – vergleiche:")
   protokollieren("  Ablage:      " + stand_text(a))
   protokollieren("  SD-Karte:    " + stand_text(b))
   if hat_daten(sd) and hat_daten(usb):
      sieger, warum = vergleichen(a, b)
      if sieger == "b":
         if not trotzdem:
            protokollieren("ABGEBROCHEN: Die Daten auf der SD-Karte sind neuer als die in der Ablage (%s). "
                           "Ein Zurückkopieren würde neuere Daten überschreiben." % warum)
            return 3
         protokollieren("SD-Karte ist neuer (%s) – trotzdem zurückkopieren (ausdrücklich verlangt)" % warum)
   if not hat_daten(usb):
      protokollieren("Keine Daten in der Ablage – auf der SD-Karte bleibt alles, wie es ist.")
      return 0
   try:
      if hat_daten(sd):
         weglegen(sd, sicherungsordner_sd(), "sd-daten-vor-rueckweg")
      kopieren(usb, sd)
      besitzer(sd)
   except (OSError, sqlite3.Error) as e:
      protokollieren("FEHLER beim Zurückkopieren: %s – nichts gelöscht" % e)
      return 1
   protokollieren("Daten der Ablage auf die SD-Karte zurückkopiert (%s)" % sd)
   return 0


if __name__ == "__main__":
   art = sys.argv[1] if len(sys.argv) > 1 else ""
   if art == "holen":
      sys.exit(holen())
   if art == "sichern":
      sys.exit(sichern())
   if art == "vorbereiten":
      sys.exit(vorbereiten())
   if art == "uebergang":
      neu_art = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in ("usb", "smb", "nfs") else None
      sys.exit(uebergang("Ablage neu eingerichtet (%s)" % (neu_art or konf().get("ABLAGE", "?")), art=neu_art))
   if art == "rueckweg":
      sys.exit(rueckweg("--trotzdem" in sys.argv[2:]))
   if art == "stand" and len(sys.argv) > 2:
      print(stand_text(stand(sys.argv[2])))
      sys.exit(0)
   print("Aufruf: ram_abgleich.py holen|sichern|vorbereiten|uebergang [usb|smb|nfs]|rueckweg [--trotzdem]|stand ORDNER")
   sys.exit(1)
