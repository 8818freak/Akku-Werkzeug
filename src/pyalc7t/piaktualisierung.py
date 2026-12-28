# -*- coding: utf-8 -*-
"""
piaktualisierung.py – Mac-App 0.9.3: sichere Aktualisierung des Raspberry-Pi-Pakets über die Einrichtungsseite.
piaktualisierung.py – Mac app 0.9.3: safe update of the Raspberry Pi package through the setup page.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Zwei Seiten, eine Datei:
    1. Der Dienst (Benutzer „akkuwerkzeug“, ohne Rechte) nimmt eine .akkuupdate-Datei an (Upload oder Download nach
       Rückfrage), prüft Signatur, Prüfsumme, Paketname und Fassung und legt sie in den Eingangsordner
       (/var/lib/akkuwerkzeug/aktualisierung). Einspielen oder „Zurück auf vorige Fassung“ schreibt dort nur einen
       Auftrag (auftrag.json) – mehr kann der Dienst nicht.
    2. Der Helfer /usr/lib/akkuwerkzeug/aktualisieren läuft als root (systemd-Pfadeinheit, startet nur bei einem
       Auftrag). Er traut dem Eingangsordner NICHT: kopiert die Datei in seine eigene Ablage
       (/var/lib/akkuwerkzeug-aktualisierung, gehört root), prüft Signatur und Prüfsumme selbst noch einmal, prüft
       Paketname und Fassung im .deb, sichert Daten + Einstellungen + /etc mit Zeitstempel, legt das bisherige Paket
       zurück, spielt ein (dpkg, conffiles bleiben), wartet auf den Dienst (Gesundheitsprüfung über die Webseite)
       und stellt bei einem Fehler selbsttätig die vorige Fassung samt Sicherung wieder her. Jeder Schritt steht
       im Protokoll (Protokoll.txt) und im Stand (stand.json), den die Einrichtungsseite anzeigt.
    Alle Module, die der Helfer braucht, werden am Dateianfang geladen: dpkg ersetzt während des Laufs die Dateien
    unter /usr/lib/akkuwerkzeug, der laufende Helfer arbeitet mit dem schon geladenen Code weiter.
    Daten werden nie gelöscht, nur bei „purge“ des Pakets (postrm).
EN: Two sides, one file:
    1. The service (user "akkuwerkzeug", unprivileged) accepts an .akkuupdate file (upload or download after asking),
       checks signature, checksum, package name and version and puts it into the inbox. Installing or "back to the
       previous version" only writes an order (auftrag.json) there.
    2. The helper runs as root (systemd path unit, starts only for an order). It does NOT trust the inbox: copies the
       file into its own root-owned store, verifies signature and checksum again, checks package name and version
       inside the .deb, backs up data + settings + /etc with a time stamp, keeps the previous package, installs
       (dpkg, conffiles stay), waits for the service (health check via the web page) and automatically restores the
       previous version plus backup on failure. Every step goes to the protocol and to stand.json.
    All modules the helper needs are imported at the top: dpkg replaces the files below /usr/lib/akkuwerkzeug while
    the helper runs; the helper keeps working with the code already loaded. Data is only deleted on "purge".

Aufbau einer .akkuupdate-Datei (signatur.py) / layout of an .akkuupdate file:
    b"AWU1" + Ed25519-Signatur + Länge + Kopf (JSON) + Nutzlast. Für das Pi-Paket ist die Nutzlast das .deb selbst.
    Kopf / header: {"format": 1, "paket": "akkuwerkzeug", "version": "0.9.3", "deb_version": "0.9.3-1",
                    "plattform": "pi", "nutzlast": "deb", "datei": "akkuwerkzeug_0.9.3-1_all.deb",
                    "mindestens": "0.9.0", "erstellt": "…", "sha256": "…", "groesse": …}
"""
import datetime
import hashlib
import io
import json
import lzma
import gzip
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.request

from . import signatur

PAKET = "akkuwerkzeug"
FORMAT = 1
# DE: Erwarteter Name des Pi-Pakets im GitHub-Release (Leerzeichen macht GitHub zu Punkten; das Suchmuster paßt auf
#     beide Schreibweisen). / EN: expected name of the Pi asset in the GitHub release (GitHub turns spaces into dots).
ASSET_NAME = "Mathias Akku-Werkzeug Ver. %s Pi.akkuupdate"
ASSET_MUSTER = r"Pi\.akkuupdate$"
BEHALTEN = 5                         # so viele Sicherungen bleiben liegen / number of backups kept
GESUNDHEIT_S = 150                   # so lange darf der neue Dienst zum Hochkommen brauchen / start-up allowance
DATEINAME = re.compile(r"^[A-Za-z0-9._-]{1,120}\.akkuupdate$")
SICHERUNG_ID = re.compile(r"^[0-9]{8}-[0-9]{6}[A-Za-z0-9._-]{0,80}$")


# =========================================================================== Orte / locations
class Orte(object):
   """Alle Pfade an einer Stelle; wurzel="" ist das echte System, Tests geben einen Scratch-Ordner.
   all paths in one place; wurzel="" is the real system, tests pass a scratch folder."""

   def __init__(self, wurzel=None):
      w = os.environ.get("AKKUWERKZEUG_WURZEL", "") if wurzel is None else wurzel
      self.wurzel = w
      self.daten = w + "/var/lib/akkuwerkzeug"                 # Dienst-Daten / service data
      umgebung = os.environ.get("AKKUWERKZEUG_AKTUALISIERUNG_ORDNER") if wurzel is None else None
      self.eingang = umgebung or (self.daten + "/aktualisierung")
      self.ablage = w + "/var/lib/akkuwerkzeug-aktualisierung"   # gehört root / root-owned
      self.ram = w + "/run/akkuwerkzeug/daten"
      self.etc = w + "/etc/akkuwerkzeug"
      self.systemd_etc = w + "/etc/systemd/system"
      self.dpkg = w + "/var/lib/dpkg"
      self.cache = [w + "/var/cache/akkuwerkzeug", w + "/var/cache/apt/archives"]
      self.mounts = "/proc/mounts" if not w else w + "/proc/mounts"

   @property
   def sicherungen(self):
      return os.path.join(self.ablage, "sicherungen")

   @property
   def pakete(self):
      return os.path.join(self.ablage, "pakete")

   @property
   def stand(self):
      return os.path.join(self.ablage, "stand.json")

   @property
   def protokoll(self):
      return os.path.join(self.ablage, "Protokoll.txt")


def helfer_pfad():
   """Pfad des root-Helfers (Tests können ihn umbiegen). / path of the root helper (tests may redirect it)."""
   return os.environ.get("AKKUWERKZEUG_AKTUALISIEREN") or "/usr/lib/akkuwerkzeug/aktualisieren"


def helfer_da():
   """True, wenn das Paket den Aktualisierungshelfer mitbringt (Raspberry-Pi-Paket ab 0.9.3).
   True if the package ships the update helper (Raspberry Pi package from 0.9.3)."""
   return os.path.exists(helfer_pfad())


def _jetzt():
   """Jetzt als ISO-Text ohne Sekundenbruchteile. / now as ISO text without fractions."""
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def _json_schreiben(pfad, d, modus=0o640):
   """Schreibt JSON atomar (erst .neu, dann umbenennen). / writes JSON atomically (.neu first, then rename)."""
   os.makedirs(os.path.dirname(pfad), exist_ok=True)
   neu = pfad + ".neu"
   fd = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modus)
   with os.fdopen(fd, "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(neu, pfad)


def _json_lesen(pfad, vorgabe=None):
   """JSON lesen; fehlt oder kaputt → vorgabe. / read JSON; missing or broken → default."""
   try:
      with open(pfad, encoding="utf-8") as f:
         return json.load(f)
   except (OSError, ValueError):
      return vorgabe


def upstream(v):
   """Debian-Fassung ohne Revision („0.9.0-1“ → „0.9.0“). / Debian version without revision."""
   return str(v or "").split("-")[0]


def neuer(a, b):
   """True, wenn Fassung a neuer als b ist. / True if version a is newer than b."""
   return signatur.version_tupel(upstream(a)) > signatur.version_tupel(upstream(b))


# =========================================================================== .deb lesen / read a .deb
def _ar_teile(f):
   """Liefert {name: (lage, länge)} der Mitglieder eines ar-Archivs. / members of an ar archive."""
   f.seek(0)
   if f.read(8) != b"!<arch>\n":
      raise ValueError("kein Debian-Paket (ar-Kopf fehlt) / not a Debian package")
   teile = {}
   while True:
      kopf = f.read(60)
      if len(kopf) < 60:
         break
      name = kopf[:16].decode("ascii", "replace").strip().rstrip("/")
      laenge = int(kopf[48:58].decode("ascii").strip() or 0)
      teile[name] = (f.tell(), laenge)
      f.seek(laenge + (laenge % 2), 1)
   return teile


def _entpacken(name, roh):
   """control/data-Archiv entpacken (xz, gz oder ohne). / unpack a control/data member (xz, gz or plain)."""
   if name.endswith(".xz"):
      return lzma.decompress(roh)
   if name.endswith(".gz"):
      return gzip.decompress(roh)
   if name.endswith(".tar"):
      return roh
   raise ValueError("Kompression %s wird nicht unterstützt / compression not supported" % name)


def deb_lesen(pfad, mit_daten=False):
   """Liest Steuerdaten (Felder, Betreuerskripte, conffiles) und auf Wunsch das data-Archiv eines .deb.
   reads the control data (fields, maintainer scripts, conffiles) and optionally the data archive of a .deb."""
   with open(pfad, "rb") as f:
      teile = _ar_teile(f)
      steuer = next((n for n in teile if n.startswith("control.tar")), None)
      daten = next((n for n in teile if n.startswith("data.tar")), None)
      if not steuer or not daten:
         raise ValueError("Debian-Paket unvollständig / Debian package incomplete")
      f.seek(teile[steuer][0])
      roh = _entpacken(steuer, f.read(teile[steuer][1]))
      daten_roh = None
      if mit_daten:
         f.seek(teile[daten][0])
         daten_roh = _entpacken(daten, f.read(teile[daten][1]))
   felder, skripte, conffiles = {}, {}, []
   with tarfile.open(fileobj=io.BytesIO(roh)) as t:
      for m in t.getmembers():
         n = m.name.lstrip("./")
         if not m.isfile():
            continue
         inhalt = t.extractfile(m).read()
         if n == "control":
            felder = _felder(inhalt.decode("utf-8", "replace"))
         elif n == "conffiles":
            conffiles = [z.strip() for z in inhalt.decode("utf-8").splitlines() if z.strip()]
         else:
            skripte[n] = inhalt
   return dict(felder=felder, skripte=skripte, conffiles=conffiles, daten=daten_roh)


def _felder(text):
   """Debian-Steuerdatei → dict (Folgezeilen werden angehängt). / Debian control file → dict."""
   d, k = {}, None
   for z in text.splitlines():
      if z[:1] in (" ", "\t") and k:
         d[k] += "\n" + z
      elif ":" in z:
         k, v = z.split(":", 1)
         d[k.strip()] = v.strip()
   return d


# =========================================================================== .akkuupdate bauen / build
def akkuupdate_bauen(deb_pfad, geheim, ziel_ordner, mindestens="0.9.0"):
   """Baut aus einem .deb die signierte .akkuupdate-Datei (nur beim Herausgeber). Liefert (pfad, kopf).
   builds the signed .akkuupdate file from a .deb (publisher only). Returns (path, header)."""
   info = deb_lesen(deb_pfad)
   f = info["felder"]
   if f.get("Package") != PAKET:
      raise ValueError("falsches Paket %r / wrong package" % f.get("Package"))
   with open(deb_pfad, "rb") as d:
      nutzlast = d.read()
   v = upstream(f.get("Version"))
   kopf = dict(format=FORMAT, paket=PAKET, version=v, deb_version=f.get("Version"), plattform="pi",
               nutzlast="deb", datei=os.path.basename(deb_pfad), mindestens=mindestens, erstellt=_jetzt())
   roh = signatur.paket_bauen(geheim, kopf, nutzlast)
   os.makedirs(ziel_ordner, exist_ok=True)
   ziel = os.path.join(ziel_ordner, ASSET_NAME % v)
   with open(ziel, "wb") as a:
      a.write(roh)
   kopf, _lage = signatur.paket_datei_pruefen(ziel, signatur.oeffentlich(geheim))
   return ziel, kopf


def kopf_pruefen(kopf, laufend, streng=True):
   """Prüft Kopffelder einer .akkuupdate gegen die laufende Fassung; ValueError mit Grund.
   streng=True (Pi mit Helfer): muß ein Pi-Paket „akkuwerkzeug“ mit .deb-Nutzlast sein.
   checks the header fields against the running version; streng=True requires a Pi package with a .deb payload."""
   v = str(kopf.get("version") or "")
   if not v:
      raise ValueError("Kopf ohne Fassung / header without version")
   if streng:
      if kopf.get("paket") != PAKET or kopf.get("nutzlast") != "deb" or \
            not str(kopf.get("plattform") or "").startswith("pi"):
         raise ValueError("Diese Datei ist kein Raspberry-Pi-Paket des Akku-Werkzeugs (paket=%s, plattform=%s) / "
                          "not a Raspberry Pi package" % (kopf.get("paket"), kopf.get("plattform")))
   if not neuer(v, laufend):
      raise ValueError("Fassung %s ist nicht neuer als die laufende %s / version is not newer" % (v, laufend))
   mind = kopf.get("mindestens")
   if mind and neuer(mind, laufend):
      raise ValueError("Diese Aktualisierung setzt mindestens Fassung %s voraus (läuft: %s) / requires at least %s"
                       % (mind, laufend, mind))
   return v


# =========================================================================== Dienst-Seite / service side
def wurzel_nur_lesen(orte=None):
   """True, wenn „SD-Karte schonen“ (Overlay) aktiv ist: Paketänderungen wären nach dem Neustart weg.
   True if "protect the SD card" (overlay) is active: package changes would vanish after a reboot."""
   orte = orte or Orte()
   try:
      with open(orte.mounts, encoding="utf-8") as f:
         for z in f:
            t = z.split()
            if len(t) >= 3 and t[1] == "/" and t[2] == "overlay":
               return True
   except OSError:
      pass
   return False


def eingang_bereit(orte):
   """Bereitgelegte Datei (bereit.json im Eingang) oder None. / staged file (bereit.json in the inbox) or None."""
   b = _json_lesen(os.path.join(orte.eingang, "bereit.json"))
   if isinstance(b, dict) and b.get("datei") and os.path.isfile(b["datei"]):
      return b
   return None


def stand_lesen(orte=None, zeilen=60):
   """Gesamtstand für die Einrichtungsseite: bereitgelegt, Auftrag, letzter Lauf, Sicherungen, Protokollende.
   overall state for the setup page: staged file, order, last run, backups, end of the protocol."""
   orte = orte or Orte()
   st = _json_lesen(orte.stand, {}) or {}
   sich = []
   try:
      namen = sorted(os.listdir(orte.sicherungen), reverse=True)
   except OSError:
      namen = []
   for n in namen:
      if n.endswith(".json"):
         m = _json_lesen(os.path.join(orte.sicherungen, n))
         if isinstance(m, dict):
            sich.append({k: m.get(k) for k in ("id", "zeit", "fassung", "grund", "nach", "paket_da", "groesse")})
   prot = []
   try:
      with open(orte.protokoll, encoding="utf-8", errors="replace") as f:
         prot = f.read()[-20000:].splitlines()[-zeilen:]
   except OSError:
      pass
   auftrag = os.path.exists(os.path.join(orte.eingang, "auftrag.json"))
   return dict(helfer=helfer_da(), bereit=eingang_bereit(orte), auftrag_wartet=auftrag, lauf=st,
               sicherungen=sich, protokoll=prot, nur_lesen=wurzel_nur_lesen(orte))


def auftrag_schreiben(orte, art, **werte):
   """Legt einen Auftrag für den root-Helfer in den Eingang (mehr darf der Dienst nicht).
   puts an order for the root helper into the inbox (that is all the service may do)."""
   if art not in ("einspielen", "zurueck"):
      raise ValueError("unbekannter Auftrag / unknown order")
   if not helfer_da():
      raise ValueError("Kein Aktualisierungshelfer installiert – bitte von Hand einspielen / no update helper")
   if wurzel_nur_lesen(orte):
      raise ValueError("„SD-Karte schonen“ ist an: Die Wurzel ist nur lesbar, ein Update wäre nach dem Neustart "
                       "weg. Bitte zuerst „akkuwerkzeug-sd-schonen aus“ und neu starten. / SD protection is on")
   pfad = os.path.join(orte.eingang, "auftrag.json")
   if os.path.exists(pfad):
      raise ValueError("Es wartet schon ein Auftrag / an order is already waiting")
   st = _json_lesen(orte.stand, {}) or {}
   if st.get("laeuft"):
      raise ValueError("Eine Aktualisierung läuft gerade / an update is running")
   d = dict(werte, art=art, zeit=_jetzt())
   _json_schreiben(pfad, d, 0o660)
   return d


# =========================================================================== root-Helfer / root helper
def _echt_ausfuehren(befehl, umgebung=None, zeit=900):
   """Führt einen Befehl aus; (Rückgabecode, Ausgabe). / runs a command; (exit code, output)."""
   try:
      r = subprocess.run(befehl, capture_output=True, text=True, timeout=zeit,
                         env=dict(os.environ, **(umgebung or {})))
      return r.returncode, (r.stdout or "") + (r.stderr or "")
   except FileNotFoundError:
      return 127, "%s fehlt / missing" % befehl[0]
   except subprocess.TimeoutExpired:
      return 124, "Zeitüberschreitung / timeout: %s" % " ".join(befehl)


def _http_stand(port):
   """GET /api/v1/einrichtung/stand am eigenen Dienst (127.0.0.1); dict oder None.
   GET /api/v1/einrichtung/stand of the own service (127.0.0.1); dict or None."""
   try:
      with urllib.request.urlopen("http://127.0.0.1:%d/api/v1/einrichtung/stand" % port, timeout=4) as a:
         return json.loads(a.read(65536).decode("utf-8"))
   except Exception:                       # noqa: BLE001 – jeder Fehler heißt „noch nicht da“ / not up yet
      return None


class Helfer(object):
   """Der root-Helfer: arbeitet einen Auftrag aus dem Eingang ab. Befehle und Wartezeiten sind für Tests ersetzbar.
   the root helper: processes one order from the inbox. Commands and timings are replaceable for tests."""

   def __init__(self, orte=None, ausfuehren=None, http_stand=None, schluessel=None, gesundheit_s=GESUNDHEIT_S,
                schlafen=None, dienst="akkuwerkzeug.service"):
      self.orte = orte or Orte()
      self.aus = ausfuehren or _echt_ausfuehren
      self.http_stand = http_stand or _http_stand
      self.schluessel = schluessel                       # None = eingebauter Prüfschlüssel / built-in key
      self.gesundheit_s = gesundheit_s
      self.schlafen = schlafen or time.sleep
      self.dienst = dienst
      self.st = {}

   # ------------------------------------------------------------------ Protokoll / protocol
   def log(self, text):
      """Eine Zeile ins Protokoll (und auf stdout → Journal). / one line into the protocol (and stdout → journal)."""
      z = "%s  %s" % (_jetzt(), text)
      print(z, flush=True)
      os.makedirs(self.orte.ablage, exist_ok=True)
      with open(self.orte.protokoll, "a", encoding="utf-8") as f:
         f.write(z + "\n")

   def stand(self, **werte):
      """Stand ergänzen und schreiben (die Einrichtungsseite liest ihn). / update and write the state."""
      self.st.update(werte, aktualisiert=_jetzt())
      _json_schreiben(self.orte.stand, self.st, 0o644)

   # ------------------------------------------------------------------ Paketverwaltung / package management
   def installiert(self):
      """Installierte Paketfassung laut dpkg ("" wenn nicht installiert). / installed version per dpkg."""
      rc, aus = self.aus(["dpkg-query", "--admindir", self.orte.dpkg, "-W", "-f", "${Version}", PAKET])
      return aus.strip().splitlines()[-1].strip() if rc == 0 and aus.strip() else ""

   def dpkg_i(self, deb):
      """dpkg -i mit „alte conffiles behalten“ (geänderte Einstellungen in /etc bleiben). / keep old conffiles."""
      rc, aus = self.aus(["dpkg", "--admindir", self.orte.dpkg, "--force-confdef", "--force-confold", "-i", deb],
                         {"AKKUWERKZEUG_SICHERUNG_GEMACHT": "1", "DEBIAN_FRONTEND": "noninteractive"})
      for z in aus.strip().splitlines()[-15:]:
         self.log("   dpkg: " + z)
      return rc == 0

   def systemctl(self, *argumente):
      """systemctl-Aufruf; True bei Erfolg. / systemctl call; True on success."""
      rc, _aus = self.aus(["systemctl"] + list(argumente), zeit=180)
      return rc == 0

   def _deb_kandidaten(self, fassung):
      """Mögliche Ablageorte des .deb einer Fassung (eigene Ablage, Abbild-Cache, apt-Cache).
      possible places of a version's .deb (own store, image cache, apt cache)."""
      name = "%s_%s_all.deb" % (PAKET, fassung)
      return [os.path.join(o, name) for o in [self.orte.pakete] + self.orte.cache]

   def altes_paket(self, fassung):
      """Legt das .deb der installierten Fassung in die Ablage (aus einem Cache oder aus den installierten Dateien
      nachgebaut) und liefert den Pfad, sonst None. / stores the installed version's .deb (from a cache or rebuilt
      from the installed files) and returns its path, else None."""
      os.makedirs(self.orte.pakete, exist_ok=True)
      ziel = os.path.join(self.orte.pakete, "%s_%s_all.deb" % (PAKET, fassung))
      for k in self._deb_kandidaten(fassung):
         try:
            if os.path.isfile(k) and deb_lesen(k)["felder"].get("Version") == fassung:
               if os.path.abspath(k) != os.path.abspath(ziel):
                  shutil.copy2(k, ziel)
                  os.chmod(ziel, 0o644)
               self.log("Bisheriges Paket %s gesichert (aus %s)" % (fassung, os.path.dirname(k)))
               return ziel
         except (OSError, ValueError) as x:
            self.log("   %s nicht brauchbar: %s" % (k, x))
      try:
         nachbauen(self.orte, ziel)
         if deb_lesen(ziel)["felder"].get("Version") == fassung:
            self.log("Bisheriges Paket %s aus den installierten Dateien nachgebaut" % fassung)
            return ziel
      except (OSError, ValueError, KeyError) as x:
         self.log("Nachbau des bisherigen Pakets fehlgeschlagen: %s" % x)
      return None

   # ------------------------------------------------------------------ Sicherung / backup
   def _bereiche(self):
      """(Name im Archiv, Ordner) aller gesicherten Bereiche. / (archive name, folder) of all backed-up areas."""
      b = [("daten", self.orte.daten), ("ram", self.orte.ram), ("etc", self.orte.etc)]
      try:
         for n in sorted(os.listdir(self.orte.systemd_etc)):
            if n.startswith("akkuwerkzeug"):
               b.append(("systemd/" + n, os.path.join(self.orte.systemd_etc, n)))
      except OSError:
         pass
      return b

   def sichern(self, fassung, grund, nach="", paket=None):
      """Sichert Daten (ohne Eingang), RAM-Puffer, /etc/akkuwerkzeug und systemd-Ergänzungen als tar.gz mit
      Zeitstempel; schreibt daneben eine JSON-Beschreibung. Liefert die Beschreibung.
      backs up data (without inbox), RAM buffer, /etc/akkuwerkzeug and systemd drop-ins as a time-stamped tar.gz
      plus a JSON description. Returns the description."""
      os.makedirs(self.orte.sicherungen, exist_ok=True)
      sid = time.strftime("%Y%m%d-%H%M%S") + "_" + re.sub(r"[^0-9A-Za-z.]", "_", fassung or "unbekannt")
      while os.path.exists(os.path.join(self.orte.sicherungen, sid + ".tar.gz")):
         sid += "_"
      tgz = os.path.join(self.orte.sicherungen, sid + ".tar.gz")
      eingang = os.path.realpath(self.orte.eingang)
      dateien = 0

      def filter_(ti):
         """Eingang (große Pakete) und Sockets auslassen. / skip the inbox (large packages) and sockets."""
         nonlocal dateien
         if ti.isfile():
            dateien += 1
         return ti

      fd = os.open(tgz + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
      with os.fdopen(fd, "wb") as roh, tarfile.open(fileobj=roh, mode="w:gz", compresslevel=6) as t:
         for name, ordner in self._bereiche():
            if not os.path.lexists(ordner):
               continue
            if name == "daten":
               t.add(ordner, arcname=name, recursive=False)
               for n in sorted(os.listdir(ordner)):
                  p = os.path.join(ordner, n)
                  if os.path.realpath(p) == eingang:
                     continue
                  t.add(p, arcname=name + "/" + n, filter=filter_)
            else:
               t.add(ordner, arcname=name, filter=filter_)
      os.replace(tgz + ".neu", tgz)
      m = dict(id=sid, zeit=_jetzt(), fassung=fassung, grund=grund, nach=nach, archiv=os.path.basename(tgz),
               paket=os.path.basename(paket) if paket else "", paket_da=bool(paket and os.path.isfile(paket)),
               groesse=os.path.getsize(tgz), dateien=dateien,
               sha256=_sha256_datei(tgz), bereiche=[n for n, o in self._bereiche() if os.path.lexists(o)])
      _json_schreiben(os.path.join(self.orte.sicherungen, sid + ".json"), m, 0o640)
      self.log("Sicherung %s angelegt (%d Dateien, %.1f MB, Bereiche: %s)" % (
         sid, dateien, m["groesse"] / 1e6, ", ".join(m["bereiche"])))
      return m

   def wiederherstellen(self, m):
      """Spielt eine Sicherung zurück: erst auspacken, dann die bisherigen Inhalte beiseite legen und tauschen; der
      Eingang bleibt. / restores a backup: unpack first, then move the current contents aside and swap."""
      tgz = os.path.join(self.orte.sicherungen, m["archiv"])
      if _sha256_datei(tgz) != m.get("sha256"):
         raise ValueError("Sicherung %s beschädigt (Prüfsumme) / backup damaged" % m["id"])
      arbeit = os.path.join(self.orte.ablage, "arbeit", m["id"])
      shutil.rmtree(arbeit, ignore_errors=True)
      os.makedirs(arbeit)
      with tarfile.open(tgz, "r:gz") as t:
         t.extractall(arbeit, filter="tar")
      if m.get("aufbau") == "wurzel":
         # DE: Sicherung aus preinst (Update von Hand): Pfade wie im System / EN: preinst backup: system paths
         # (erst unter Zwischennamen, weil „etc“ selbst schon ein Ordner des Archivs ist)
         # (first under temporary names, because "etc" is itself a folder of the archive)
         paare = (("daten", "var/lib/akkuwerkzeug"), ("ram", "run/akkuwerkzeug/daten"), ("etc", "etc/akkuwerkzeug"))
         for name, rel in paare:
            if os.path.lexists(os.path.join(arbeit, rel)):
               shutil.move(os.path.join(arbeit, rel), os.path.join(arbeit, "__" + name))
         for oben in ("var", "run", "etc"):
            shutil.rmtree(os.path.join(arbeit, oben), ignore_errors=True)
         for name, _rel in paare:
            if os.path.lexists(os.path.join(arbeit, "__" + name)):
               os.rename(os.path.join(arbeit, "__" + name), os.path.join(arbeit, name))
      weg = arbeit + "-vorher"
      shutil.rmtree(weg, ignore_errors=True)
      os.makedirs(weg)
      eingang = os.path.realpath(self.orte.eingang)
      ziele = dict(self._bereiche())
      for name in m.get("bereiche") or []:
         if name.startswith("systemd/"):
            ziele.setdefault(name, os.path.join(self.orte.systemd_etc, name.split("/", 1)[1]))
      for name, ordner in ziele.items():
         quelle = os.path.join(arbeit, name)
         if not os.path.lexists(quelle):
            continue
         if os.path.isdir(quelle) and not os.path.islink(quelle):
            os.makedirs(ordner, exist_ok=True)
            for n in os.listdir(ordner):
               p = os.path.join(ordner, n)
               if os.path.realpath(p) == eingang:
                  continue
               shutil.move(p, os.path.join(weg, name.replace("/", "_") + "__" + n))
            for n in os.listdir(quelle):
               shutil.move(os.path.join(quelle, n), os.path.join(ordner, n))
         else:
            if os.path.lexists(ordner):
               shutil.move(ordner, os.path.join(weg, name.replace("/", "_")))
            shutil.move(quelle, ordner)
      shutil.rmtree(arbeit, ignore_errors=True)
      shutil.rmtree(weg, ignore_errors=True)
      self.log("Sicherung %s zurückgespielt" % m["id"])

   def aufraeumen(self):
      """Behält die neuesten BEHALTEN Sicherungen und die Pakete, die sie brauchen (plus das installierte).
      keeps the newest BEHALTEN backups and the packages they need (plus the installed one)."""
      try:
         js = sorted(n for n in os.listdir(self.orte.sicherungen) if n.endswith(".json"))
      except OSError:
         return
      for n in js[:-BEHALTEN]:
         m = _json_lesen(os.path.join(self.orte.sicherungen, n), {}) or {}
         for x in (n, m.get("archiv") or ""):
            if x:
               try:
                  os.unlink(os.path.join(self.orte.sicherungen, x))
               except OSError:
                  pass
         self.log("Alte Sicherung %s entfernt (es bleiben %d)" % (n[:-5], BEHALTEN))
      noetig = {(_json_lesen(os.path.join(self.orte.sicherungen, n), {}) or {}).get("paket") for n in js[-BEHALTEN:]}
      noetig.add("%s_%s_all.deb" % (PAKET, self.installiert()))
      try:
         for n in os.listdir(self.orte.pakete):
            if n.endswith(".deb") and n not in noetig:
               os.unlink(os.path.join(self.orte.pakete, n))
      except OSError:
         pass

   # ------------------------------------------------------------------ Datenstand / data state (Migration)
   def datenstand(self):
      """Kurzer Fingerabdruck der Datenformate (SQLite: user_version, Tabellen und Spaltenzahl; sonst Größe) –
      vorher/nachher verglichen ergibt das Migrationsprotokoll. / short fingerprint of the data formats."""
      erg = {}
      for basis in (self.orte.daten, self.orte.ram):
         for w, ordner, dateien in os.walk(basis):
            if os.path.realpath(w).startswith(os.path.realpath(self.orte.eingang)):
               ordner[:] = []
               continue
            for n in dateien:
               p = os.path.join(w, n)
               rel = os.path.relpath(p, basis)
               if n.endswith((".sqlite", ".db")):
                  try:
                     c = sqlite3.connect("file:%s?mode=ro" % p, uri=True)
                     try:
                        uv = c.execute("PRAGMA user_version").fetchone()[0]
                        tab = {t: len(c.execute('PRAGMA table_info("%s")' % t.replace('"', '')).fetchall())
                               for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                     finally:
                        c.close()
                     erg[rel] = dict(art="sqlite", user_version=uv, tabellen=tab)
                  except sqlite3.Error as x:
                     erg[rel] = dict(art="sqlite", fehler=str(x))
               elif n.endswith((".json", ".toml")) or "." not in n:
                  try:
                     erg[rel] = dict(art="datei", groesse=os.path.getsize(p))
                  except OSError:
                     pass
      return erg

   def migration_protokollieren(self, vorher, nachher):
      """Schreibt die Formatwandlungen (neue Tabellen/Spalten, neue/geänderte Dateien) ins Protokoll.
      writes the format changes (new tables/columns, new/changed files) to the protocol."""
      n = 0
      for rel in sorted(set(vorher) | set(nachher)):
         a, b = vorher.get(rel), nachher.get(rel)
         if a == b:
            continue
         if a is None:
            self.log("Migration: neu angelegt %s" % rel); n += 1
         elif b is None:
            self.log("Migration: nicht mehr vorhanden %s (liegt in der Sicherung)" % rel); n += 1
         elif a.get("art") == "sqlite" and b.get("art") == "sqlite":
            ta, tb = a.get("tabellen") or {}, b.get("tabellen") or {}
            for t in sorted(set(tb) - set(ta)):
               self.log("Migration: %s neue Tabelle %s" % (rel, t)); n += 1
            for t in sorted(set(ta) & set(tb)):
               if ta[t] != tb[t]:
                  self.log("Migration: %s Tabelle %s Spalten %d → %d" % (rel, t, ta[t], tb[t])); n += 1
            if a.get("user_version") != b.get("user_version"):
               self.log("Migration: %s Schema %s → %s" % (rel, a.get("user_version"), b.get("user_version"))); n += 1
         elif a.get("groesse") != b.get("groesse"):
            self.log("Migration: %s umgeschrieben (%s → %s Byte)" % (rel, a.get("groesse"), b.get("groesse"))); n += 1
      if not n:
         self.log("Migration: keine Formatänderung an den Daten festgestellt")
      return n

   # ------------------------------------------------------------------ Gesundheit / health
   def _port(self):
      """HTTP-Port und „an“ aus Dienst.toml (RAM-Puffer bevorzugt). / HTTP port and "an" from Dienst.toml."""
      for basis in (self.orte.ram, self.orte.daten + "/daten"):
         p = os.path.join(basis, "pyalc7t", "Dienst.toml")
         try:
            with open(p, "rb") as f:
               h = (tomllib.load(f).get("http") or {})
            return int(h.get("port", 8657)), bool(h.get("an", True))
         except (OSError, ValueError, tomllib.TOMLDecodeError):
            continue
      return 8657, True

   def gesund(self, fassung):
      """Wartet, bis der Dienst aktiv ist und seine Einrichtungsseite die erwartete Fassung meldet (höchstens
      gesundheit_s Sekunden). / waits until the service is active and reports the expected version."""
      port, an = self._port()
      ende = time.monotonic() + self.gesundheit_s
      zuletzt = ""
      while time.monotonic() < ende:
         if self.systemctl("is-active", "--quiet", self.dienst):
            if not an:
               self.schlafen(10)
               if self.systemctl("is-active", "--quiet", self.dienst):
                  return True, "aktiv (Webseite abgeschaltet)"
            st = self.http_stand(port)
            if isinstance(st, dict):
               if upstream(st.get("version")) == upstream(fassung):
                  return True, "Webseite meldet Fassung %s" % st.get("version")
               zuletzt = "Webseite meldet Fassung %s statt %s" % (st.get("version"), fassung)
            else:
               zuletzt = "Webseite (Port %d) antwortet nicht" % port
         else:
            zuletzt = "Dienst nicht aktiv"
         self.schlafen(2)
      return False, zuletzt or "keine Antwort"

   # ------------------------------------------------------------------ Aufträge / orders
   def auftrag_holen(self):
      """Liest und entfernt den Auftrag aus dem Eingang (untrusted: nur bekannte Felder). / reads and removes the
      order from the inbox (untrusted: known fields only)."""
      p = os.path.join(self.orte.eingang, "auftrag.json")
      if os.path.islink(self.orte.eingang):
         self.log("Eingang ist ein Verweis – Auftrag abgelehnt / inbox is a symlink, order refused")
         return None
      try:
         fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
      except OSError:
         return None
      try:
         with os.fdopen(fd, "rb") as f:
            roh = f.read(65536)
      finally:
         try:
            os.unlink(p)
         except OSError:
            pass
      try:
         d = json.loads(roh.decode("utf-8"))
      except ValueError:
         self.log("Auftrag unlesbar – verworfen")
         return None
      return d if isinstance(d, dict) else None

   def _kopieren_aus_eingang(self, name):
      """Kopiert die Datei aus dem (vom Dienst beschreibbaren) Eingang in die root-Ablage; nur reguläre Dateien,
      keine Verweise. / copies the file from the (service-writable) inbox into the root store; regular files only."""
      if not DATEINAME.match(name or ""):
         raise ValueError("ungültiger Dateiname / invalid file name")
      fd = os.open(os.path.join(self.orte.eingang, name), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
      with os.fdopen(fd, "rb") as q:
         if not stat.S_ISREG(os.fstat(q.fileno()).st_mode):
            raise ValueError("keine reguläre Datei / not a regular file")
         ziel_o = os.path.join(self.orte.ablage, "eingang")
         os.makedirs(ziel_o, exist_ok=True)
         os.chmod(ziel_o, 0o700)
         ziel = os.path.join(ziel_o, name)
         with open(ziel, "wb") as z:
            shutil.copyfileobj(q, z, 1 << 20)
      return ziel

   def einspielen(self, auftrag):
      """Prüfen → bisheriges Paket + Sicherung → einspielen → Gesundheitsprüfung → bei Fehler Rückweg.
      verify → previous package + backup → install → health check → roll back on failure."""
      laufend_deb = self.installiert()
      self.stand(laeuft=True, art="einspielen", schritt="pruefen", ergebnis="", von=laufend_deb, nach="",
                 meldung="", sicherung="", beginn=_jetzt())
      self.log("=== Aktualisierung angefordert von %s (installiert: %s)" % (
         str(auftrag.get("wer") or "?")[:60], laufend_deb or "–"))
      kopie = self._kopieren_aus_eingang(str(auftrag.get("datei") or ""))
      try:
         kopf, lage = signatur.paket_datei_pruefen(kopie, self.schluessel)
         neu = kopf_pruefen(kopf, laufend_deb or "0", streng=True)
         self.log("Datei geprüft: Signatur und Prüfsumme in Ordnung, Fassung %s, sha256 %s…" % (
            neu, str(kopf.get("sha256"))[:16]))
         deb = os.path.join(self.orte.pakete, "%s_%s_all.deb" % (PAKET, re.sub(r"[^0-9A-Za-z.+~-]", "_",
                                                                               str(kopf.get("deb_version") or neu))))
         os.makedirs(self.orte.pakete, exist_ok=True)
         with open(kopie, "rb") as q, open(deb + ".neu", "wb") as z:
            q.seek(lage)
            shutil.copyfileobj(q, z, 1 << 20)
         if _sha256_datei(deb + ".neu") != kopf.get("sha256"):
            raise ValueError("Prüfsumme des ausgepackten Pakets stimmt nicht / checksum mismatch")
         os.replace(deb + ".neu", deb)
         os.chmod(deb, 0o644)
         f = deb_lesen(deb)["felder"]
         if f.get("Package") != PAKET or upstream(f.get("Version")) != neu:
            raise ValueError("Paket im Inneren paßt nicht zum Kopf (%s %s) / inner package mismatch" % (
               f.get("Package"), f.get("Version")))
      finally:
         try:
            os.unlink(kopie)
         except OSError:
            pass
      self.stand(nach=f.get("Version"), schritt="sichern")
      alt_deb = self.altes_paket(laufend_deb) if laufend_deb else None
      if laufend_deb and not alt_deb:
         self.log("WARNUNG: bisheriges Paket nicht verfügbar – Rückweg nur für die Daten möglich")
      self.log("Dienst wird angehalten")
      self.systemctl("stop", self.dienst)
      vorher = self.datenstand()
      m = self.sichern(laufend_deb, "vor Aktualisierung", nach=f.get("Version"), paket=alt_deb)
      self.stand(sicherung=m["id"], schritt="einspielen")
      self.log("Spiele %s ein" % os.path.basename(deb))
      ok = self.dpkg_i(deb)
      if ok:
         self.systemctl("daemon-reload")
         self.systemctl("start", self.dienst)
         self.stand(schritt="gesundheit")
         ok, grund = self.gesund(f.get("Version"))
         self.log("Gesundheitsprüfung: %s – %s" % ("in Ordnung" if ok else "FEHLGESCHLAGEN", grund))
      else:
         grund = "dpkg meldet einen Fehler"
         self.log("Einspielen fehlgeschlagen: " + grund)
      if ok:
         self.migration_protokollieren(vorher, self.datenstand())
         self._eingang_leeren(auftrag.get("datei"))
         self.aufraeumen()
         self.log("=== Fertig: Fassung %s läuft (Sicherung %s)" % (f.get("Version"), m["id"]))
         self.stand(laeuft=False, schritt="fertig", ergebnis="ok", ende=_jetzt(),
                    meldung="ok")
         return True
      # DE: Rückweg: vorige Fassung + Sicherung / EN: way back: previous version + backup
      self.log("Rückweg: stelle Fassung %s mit Sicherung %s wieder her" % (laufend_deb, m["id"]))
      self.stand(schritt="zurueck")
      wieder = self._zurueckstellen(m, alt_deb, laufend_deb)
      self.stand(laeuft=False, schritt="fertig", ergebnis="zurueckgestellt" if wieder else "fehler",
                 ende=_jetzt(), meldung=grund)
      self.log("=== Ende: %s" % ("vorige Fassung läuft wieder" if wieder else
                                  "RÜCKWEG UNVOLLSTÄNDIG – bitte Protokoll lesen"))
      return False

   def _zurueckstellen(self, m, alt_deb, fassung):
      """Hält den Dienst an, spielt das alte Paket und die Sicherung zurück, startet und prüft.
      stops the service, reinstalls the old package and the backup, starts and checks."""
      self.systemctl("stop", self.dienst)
      ok = True
      if alt_deb and os.path.isfile(alt_deb):
         ok = self.dpkg_i(alt_deb)
         self.log("Altes Paket %s: %s" % (os.path.basename(alt_deb), "eingespielt" if ok else "FEHLER"))
      try:
         self.wiederherstellen(m)
      except (OSError, ValueError, tarfile.TarError) as x:
         self.log("Zurückspielen der Sicherung fehlgeschlagen: %s" % x)
         ok = False
      self.systemctl("daemon-reload")
      self.systemctl("start", self.dienst)
      if fassung:
         g, grund = self.gesund(fassung)
         self.log("Gesundheitsprüfung nach dem Rückweg: %s – %s" % ("in Ordnung" if g else "FEHLGESCHLAGEN", grund))
         ok = ok and g
      return ok

   def zurueck(self, auftrag):
      """„Zurück auf vorige Fassung“ von der Einrichtungsseite: vorher den jetzigen Stand sichern, dann Paket und
      Daten der gewählten Sicherung zurück. / "back to the previous version": back up the current state first."""
      sid = str(auftrag.get("sicherung") or "")
      if not SICHERUNG_ID.match(sid):
         raise ValueError("ungültige Sicherung / invalid backup")
      m = _json_lesen(os.path.join(self.orte.sicherungen, sid + ".json"))
      if not isinstance(m, dict) or m.get("id") != sid:
         raise ValueError("Sicherung %s nicht gefunden / backup not found" % sid)
      jetzt = self.installiert()
      self.stand(laeuft=True, art="zurueck", schritt="sichern", ergebnis="", von=jetzt, nach=m.get("fassung"),
                 meldung="", sicherung=sid, beginn=_jetzt())
      self.log("=== Zurück auf Fassung %s (Sicherung %s) angefordert von %s" % (
         m.get("fassung"), sid, str(auftrag.get("wer") or "?")[:60]))
      alt_deb = os.path.join(self.orte.pakete, m.get("paket") or "-")
      if not m.get("paket") or not os.path.isfile(alt_deb):
         alt_deb = None
         self.log("WARNUNG: Paket der Fassung %s fehlt – nur die Daten werden zurückgespielt" % m.get("fassung"))
      jetzt_deb = self.altes_paket(jetzt) if jetzt else None
      self.systemctl("stop", self.dienst)
      self.sichern(jetzt, "vor Rückweg", nach=m.get("fassung"), paket=jetzt_deb)
      self.stand(schritt="zurueck")
      ok = self._zurueckstellen(m, alt_deb, m.get("fassung") if alt_deb else jetzt)
      self.aufraeumen()
      self.stand(laeuft=False, schritt="fertig", ergebnis="ok" if ok else "fehler", ende=_jetzt(),
                 meldung="" if ok else "Rückweg unvollständig")
      self.log("=== Ende: %s" % ("Fassung %s läuft" % m.get("fassung") if ok else "RÜCKWEG UNVOLLSTÄNDIG"))
      return ok

   def _eingang_leeren(self, name):
      """Entfernt die eingespielte Datei und bereit.json aus dem Eingang. / removes the installed file from the inbox."""
      for n in (name, "bereit.json"):
         if n and (n == "bereit.json" or DATEINAME.match(n)):
            try:
               os.unlink(os.path.join(self.orte.eingang, n))
            except OSError:
               pass

   def ausfuehren(self):
      """Einen Auftrag abarbeiten (Einstieg des Helfers). Rückgabe 0 = ok/nichts zu tun, 1 = Fehler.
      process one order (helper entry point). Exit 0 = ok/nothing to do, 1 = failure."""
      os.makedirs(self.orte.ablage, exist_ok=True)
      self.st = _json_lesen(self.orte.stand, {}) or {}
      a = self.auftrag_holen()
      if not a:
         return 0
      try:
         if a.get("art") == "einspielen":
            return 0 if self.einspielen(a) else 1
         if a.get("art") == "zurueck":
            return 0 if self.zurueck(a) else 1
         raise ValueError("unbekannter Auftrag / unknown order")
      except Exception as x:                  # noqa: BLE001 – jeder Fehler muß im Stand landen / must be reported
         self.log("Abgebrochen: %s" % x)
         self.stand(laeuft=False, schritt="fertig", ergebnis="abgelehnt", ende=_jetzt(), meldung=str(x)[:300])
         # DE: Wurde der Dienst schon angehalten, wieder starten (es wurde noch nichts eingespielt)
         # EN: if the service was stopped already, start it again (nothing has been installed yet)
         if not self.systemctl("is-active", "--quiet", self.dienst):
            self.systemctl("start", self.dienst)
         return 1


def _sha256_datei(pfad):
   """sha256 einer Datei blockweise. / sha256 of a file block by block."""
   h = hashlib.sha256()
   with open(pfad, "rb") as f:
      for b in iter(lambda: f.read(1 << 20), b""):
         h.update(b)
   return h.hexdigest()


# =========================================================================== Nachbau / rebuild (dpkg-repack)
def _ar(teile):
   """ar-Archiv wie dpkg-deb (60-Byte-Köpfe, auf 2 Byte aufgefüllt). / ar archive like dpkg-deb."""
   aus = [b"!<arch>\n"]
   zeit = int(time.time())
   for name, daten in teile:
      aus.append(("%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, zeit, 0, 0, "100644", len(daten))).encode("ascii"))
      aus.append(daten)
      if len(daten) % 2:
         aus.append(b"\n")
   return b"".join(aus)


def nachbauen(orte, ziel):
   """Baut das .deb der installierten Fassung aus der dpkg-Datenbank und den installierten Dateien nach (wie
   dpkg-repack) – für den Rückweg, wenn das ursprüngliche .deb nicht mehr da ist.
   rebuilds the installed version's .deb from the dpkg database and installed files (like dpkg-repack)."""
   info = os.path.join(orte.dpkg, "info")
   with open(os.path.join(orte.dpkg, "status"), encoding="utf-8") as f:
      bloecke = f.read().split("\n\n")
   felder = None
   for b in bloecke:
      d = _felder(b)
      if d.get("Package") == PAKET and "installed" in d.get("Status", ""):
         felder = d
   if not felder:
      raise ValueError("Paket nicht installiert / package not installed")
   steuer_text = "".join("%s: %s\n" % (k, v) for k, v in felder.items()
                         if k not in ("Status", "Conffiles", "Config-Version"))
   steuer = io.BytesIO()
   with tarfile.open(fileobj=steuer, mode="w:xz", preset=1) as t:
      def dazu(name, daten, modus):
         """Datei in control.tar aufnehmen. / add a file to control.tar."""
         ti = tarfile.TarInfo("./" + name); ti.size = len(daten); ti.mode = modus
         ti.uname = ti.gname = "root"
         t.addfile(ti, io.BytesIO(daten))
      dazu("control", steuer_text.encode("utf-8"), 0o644)
      for n in ("conffiles", "md5sums", "preinst", "postinst", "prerm", "postrm"):
         p = os.path.join(info, "%s.%s" % (PAKET, n))
         if os.path.isfile(p):
            with open(p, "rb") as q:
               dazu(n, q.read(), 0o644 if n in ("conffiles", "md5sums") else 0o755)
   daten = io.BytesIO()
   with open(os.path.join(info, PAKET + ".list"), encoding="utf-8") as f:
      liste = [z.rstrip("\n") for z in f if z.strip()]
   with tarfile.open(fileobj=daten, mode="w:xz", preset=1) as t:
      for pfad in liste:
         echt = orte.wurzel + pfad
         if pfad in ("/.",) or not os.path.lexists(echt):
            continue
         ti = t.gettarinfo(echt, arcname="." + pfad)
         ti.uid = ti.gid = 0; ti.uname = ti.gname = "root"
         if ti.isfile():
            with open(echt, "rb") as q:
               t.addfile(ti, q)
         elif ti.isdir() or ti.issym():
            t.addfile(ti)
   roh = _ar([("debian-binary", b"2.0\n"), ("control.tar.xz", steuer.getvalue()),
              ("data.tar.xz", daten.getvalue())])
   with open(ziel + ".neu", "wb") as f:
      f.write(roh)
   os.replace(ziel + ".neu", ziel)
   os.chmod(ziel, 0o644)
   return ziel


def main(argv=None):
   """Einstieg für /usr/lib/akkuwerkzeug/aktualisieren (root, von systemd gestartet).
   entry point for /usr/lib/akkuwerkzeug/aktualisieren (root, started by systemd)."""
   argv = list(sys.argv[1:] if argv is None else argv)
   if hasattr(os, "geteuid") and os.geteuid() != 0 and not os.environ.get("AKKUWERKZEUG_WURZEL"):
      print("Nur als root (systemd-Einheit akkuwerkzeug-aktualisieren) / root only")
      return 2
   os.umask(0o027)
   return Helfer().ausfuehren()
