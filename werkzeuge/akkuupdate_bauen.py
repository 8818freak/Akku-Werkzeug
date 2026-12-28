#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
akkuupdate_bauen.py – Mac-App 0.9.3: aus dem gebauten Debian-Paket die signierte Aktualisierungsdatei für den
Raspberry Pi erzeugen („Mathias Akku-Werkzeug Ver. X Pi.akkuupdate“).
akkuupdate_bauen.py – Mac app 0.9.3: create the signed Raspberry Pi update file from the built Debian package.

DE: Nutzlast ist das .deb selbst; der Kopf nennt Paket, Fassung, Plattform „pi“ und die Mindestfassung; signiert wird
    mit Ed25519 (src/pyalc7t/signatur.py, ab 0.9.3 über das Paket „cryptography“). Der GEHEIME Schlüssel liegt nie
    im Projekt: Er wird als Datei übergeben (32 Byte roh oder 64 Hex-Zeichen, Rechte 0600); ohne --schluessel wird
    $AKKUWERKZEUG_SIGNATURSCHLUESSEL bzw. ~/Softwareentwicklung/Schluessel/Akku-Werkzeug/akkuupdate_signatur.key
    genommen (außerhalb des Projekts, Ordner 0700). Am Ende prüft das Werkzeug die fertige Datei mit dem im
    Quelltext eingebauten Prüfschlüssel – paßt der geheime Schlüssel nicht dazu, sagt es das deutlich (dann würde
    der Pi die Datei ablehnen).
EN: the payload is the .deb itself; the header names package, version, platform "pi" and the minimum version;
    signed with Ed25519 (from 0.9.3 via the "cryptography" package). The SECRET key never lives in the project: it is
    passed as a file (32 raw bytes or 64 hex characters, mode 0600); without --schluessel the file
    $AKKUWERKZEUG_SIGNATURSCHLUESSEL or ~/Softwareentwicklung/Schluessel/Akku-Werkzeug/akkuupdate_signatur.key is
    used (outside the project, folder 0700). Finally the tool verifies the file with the public key built into the sources and says
    clearly if the secret key does not match (the Pi would then refuse the file).

Aufruf / usage:
  venv/bin/python3 pi/deb/bauen.py                                   # erst das .deb bauen / build the .deb first
  venv/bin/python3 werkzeuge/akkuupdate_bauen.py [--schluessel DATEI] \\
                   [--deb pi/deb/ausgabe/akkuwerkzeug_0.9.3-1_all.deb] [--ausgabe "dist/Fassung 0.9.3"] \\
                   [--mindestens 0.9.0]
  venv/bin/python3 werkzeuge/akkuupdate_bauen.py --neuer-schluessel [DATEI]   # neues Schlüsselpaar / new key pair
Ohne --deb wird das neueste akkuwerkzeug_*_all.deb in pi/deb/ausgabe genommen.
Without --deb the newest akkuwerkzeug_*_all.deb in pi/deb/ausgabe is used.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import argparse
import glob
import hashlib
import os
import sys

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WURZEL, "src"))

from pyalc7t import signatur, piaktualisierung as PA      # noqa: E402

# 0.9.3: Ort des geheimen Schlüssels AUSSERHALB des Projekts (die Windows-VM sieht den Projektordner); andere Orte
# über die Umgebungsvariable / place of the secret key OUTSIDE the project (the Windows VM sees the project folder)
STANDARD_SCHLUESSEL = os.environ.get("AKKUWERKZEUG_SIGNATURSCHLUESSEL") or os.path.expanduser(
   "~/Softwareentwicklung/Schluessel/Akku-Werkzeug/akkuupdate_signatur.key")


# 0.9.3: Begleittext, den --neuer-schluessel neben den geheimen Schlüssel legt (nie überschrieben)
# companion text written next to the secret key by --neuer-schluessel (never overwritten)
LIESMICH_NAME = "LIESMICH.txt"
LIESMICH = """GEHEIMER SIGNATURSCHLÜSSEL – NIE VERÖFFENTLICHEN, NIE WEITERGEBEN
=================================================================

%(datei)s ist der geheime Ed25519-Schlüssel, mit dem die Aktualisierungsdateien für den
Raspberry Pi (*.akkuupdate) signiert werden. Der Pi nimmt nur Dateien an, die mit diesem Schlüssel
signiert sind (der passende öffentliche Schlüssel steht in src/pyalc7t/signatur.py,
OEFFENTLICHER_SCHLUESSEL, und beginnt mit %(anfang)s…).

Benutzt wird er von:
  venv/bin/python3 werkzeuge/akkuupdate_bauen.py          (nimmt diese Datei als Vorgabe:
  %(pfad)s)

Regeln
  - Nie ins git, nie in den Zweig „oeffentlich“, nie in dmg/App, Windows-ZIP, .deb, .akkuupdate,
    Übergabe-Kopien, Mails oder Chats. Er liegt bewußt AUSSERHALB des Projektordners (die Windows-VM sieht
    den Projektordner über die Freigabe).
  - Ordner 0700, Datei 0600 lassen. Anderer Ort: Umgebungsvariable AKKUWERKZEUG_SIGNATURSCHLUESSEL.
  - Sichern wie den Android-Keystore: offline, z. B. auf einem verschlüsselten USB-Stick, an einem
    zweiten Ort. Nicht in eine Cloud.

Was passiert, wenn er verloren geht?
  Mit „werkzeuge/akkuupdate_bauen.py --neuer-schluessel“ ein neues Paar erzeugen und den neuen
  öffentlichen Schlüssel in signatur.OEFFENTLICHER_SCHLUESSEL eintragen. Pis mit der alten Fassung
  lehnen die neuen .akkuupdate-Dateien dann ab: Sie brauchen EINMAL ein Update von Hand
  (sudo apt install ./akkuwerkzeug_<Fassung>_all.deb), danach geht es wieder über die Einrichtungsseite.

Was passiert, wenn er in fremde Hände gerät?
  Dann könnte jemand Aktualisierungen bauen, die der Pi annimmt. Sofort ein neues Paar erzeugen (wie oben)
  und die Pis von Hand aktualisieren.


SECRET SIGNING KEY – NEVER PUBLISH, NEVER SHARE
%(datei)s is the secret Ed25519 key that signs the Raspberry Pi update files (*.akkuupdate).
It lives outside the project folder on purpose (the Windows VM sees the project folder).
Never put it into git, the public branch, any build or package, hand-over copies, mail or chat. Keep folder
0700 / file 0600. Back it up offline like the Android keystore (e.g. encrypted USB stick). If lost or leaked:
create a new pair (--neuer-schluessel), put the new public key into signatur.py; Pis need one manual update
(apt install of the .deb), afterwards updates work again via the setup page.
"""


def liesmich_schreiben(pfad, oeffentlich_hex):
   """Legt LIESMICH.txt (DE+EN) neben die Schlüsseldatei, falls noch keine da ist; Rechte 0600. Enthält nur den
   Anfang des öffentlichen Schlüssels, nie den geheimen Teil.
   writes LIESMICH.txt (DE+EN) next to the key file unless one exists; mode 0600. Holds only the start of the
   public key, never the secret part."""
   ziel = os.path.join(os.path.dirname(os.path.abspath(pfad)), LIESMICH_NAME)
   if os.path.exists(ziel):
      return ""
   text = LIESMICH % dict(anfang=oeffentlich_hex[:8], datei=os.path.basename(pfad),
                          pfad=pfad.replace(os.path.expanduser("~"), "~", 1))
   fd = os.open(ziel, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
   with os.fdopen(fd, "w", encoding="utf-8") as f:
      f.write(text)
   return ziel


def schluessel_lesen(pfad):
   """Geheimen Schlüssel lesen (32 Byte roh oder 64 Hex-Zeichen); warnt bei zu offenen Rechten.
   reads the secret key (32 raw bytes or 64 hex characters); warns about too open permissions."""
   with open(os.path.expanduser(pfad), "rb") as f:
      roh = f.read()
   if os.name == "posix" and os.stat(os.path.expanduser(pfad)).st_mode & 0o077:
      print("WARNUNG: Schlüsseldatei ist für andere lesbar – bitte chmod 600 / key file readable by others")
   t = roh.strip()
   if len(t) == 64:
      try:
         return bytes.fromhex(t.decode("ascii"))
      except ValueError:
         pass
   if len(roh) == 32:
      return roh
   raise SystemExit("Schlüsseldatei: 32 Byte roh oder 64 Hex-Zeichen erwartet / 32 raw bytes or 64 hex chars")


def neuer_schluessel(pfad):
   """Erzeugt ein neues Schlüsselpaar (cryptography, Ed25519): geheimer Teil als Hex in pfad (Ordner 0700, Datei 0600,
   nie überschreiben), auf dem Bildschirm nur der Pfad und der öffentliche Teil.
   creates a new key pair (cryptography, Ed25519): secret part as hex in pfad (folder 0700, file 0600, never
   overwritten); only the path and the public part are printed."""
   from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
   pfad = os.path.expanduser(pfad)
   if os.path.exists(pfad):
      raise SystemExit("Datei gibt es schon – nichts überschrieben / file exists, nothing overwritten: %s" % pfad)
   ordner = os.path.dirname(os.path.abspath(pfad))
   neu_ordner = not os.path.isdir(ordner)
   os.makedirs(ordner, mode=0o700, exist_ok=True)
   if neu_ordner:
      os.chmod(ordner, 0o700)
   sk = Ed25519PrivateKey.generate().private_bytes_raw()
   fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
   with os.fdopen(fd, "w") as f:
      f.write(sk.hex() + "\n")
   os.chmod(pfad, 0o600)
   print("Geheimer Schlüssel / secret key: %s (0600, bitte zusätzlich offline sichern / back up offline)" % pfad)
   oe = signatur.oeffentlich(sk).hex()
   print("Öffentlicher Schlüssel für signatur.OEFFENTLICHER_SCHLUESSEL / public key:")
   print(oe)
   lm = liesmich_schreiben(pfad, oe)
   if lm:
      print("Begleittext / companion text: %s" % lm)
   return 0


def main():
   """Befehlszeile lesen, .akkuupdate bauen und prüfen. / read the command line, build and verify the file."""
   ap = argparse.ArgumentParser(description="Pi-Aktualisierungsdatei bauen / build the Pi update file")
   ap.add_argument("--schluessel", default=STANDARD_SCHLUESSEL,
                   help="Datei mit dem geheimen Ed25519-Schlüssel / secret key file (Vorgabe / default: %(default)s)")
   ap.add_argument("--deb", help="Debian-Paket (Vorgabe: neuestes in pi/deb/ausgabe) / Debian package")
   ap.add_argument("--ausgabe", default=os.path.join(WURZEL, "pi", "deb", "ausgabe"))
   ap.add_argument("--mindestens", default="0.9.0", help="kleinste Fassung, die das Update annimmt / minimum version")
   ap.add_argument("--neuer-schluessel", metavar="DATEI", nargs="?", const=STANDARD_SCHLUESSEL,
                   help="neues Schlüsselpaar erzeugen / create a new key pair")
   a = ap.parse_args()
   if a.neuer_schluessel:
      return neuer_schluessel(a.neuer_schluessel)
   if not os.path.isfile(os.path.expanduser(a.schluessel)):
      ap.error("Schlüsseldatei fehlt / key file missing: %s" % a.schluessel)
   deb = a.deb
   if not deb:
      liste = sorted(glob.glob(os.path.join(WURZEL, "pi", "deb", "ausgabe", "akkuwerkzeug_*_all.deb")),
                     key=os.path.getmtime)
      if not liste:
         raise SystemExit("Kein .deb gefunden – erst pi/deb/bauen.py / no .deb found")
      deb = liste[-1]
   sk = schluessel_lesen(a.schluessel)
   ziel, kopf = PA.akkuupdate_bauen(deb, sk, a.ausgabe, mindestens=a.mindestens)
   with open(ziel, "rb") as f:
      sha = hashlib.sha256(f.read()).hexdigest()
   print("Gebaut / built: %s" % ziel)
   print("  Paket %s, Fassung %s, mindestens %s, Nutzlast %.1f MB, sha256 der Datei %s" % (
      kopf["deb_version"], kopf["version"], kopf["mindestens"], kopf["groesse"] / 1e6, sha))
   print("  Release-Asset / release asset: %s" % os.path.basename(ziel))
   try:
      signatur.paket_datei_pruefen(ziel)
      print("  Prüfung mit dem eingebauten Prüfschlüssel: in Ordnung / built-in public key: OK")
      return 0
   except ValueError as x:
      print("  ACHTUNG: Mit dem eingebauten Prüfschlüssel NICHT gültig (%s) – der Pi würde die Datei ablehnen. "
            "Geheimer Schlüssel und signatur.OEFFENTLICHER_SCHLUESSEL gehören nicht zusammen.\n"
            "  WARNING: not valid with the built-in public key – the Pi would refuse it." % x)
      return 1


if __name__ == "__main__":
   sys.exit(main())
