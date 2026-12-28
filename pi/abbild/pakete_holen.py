#!/usr/bin/env python3
# Holt beim BAU (auf dem Mac) die Debian-Pakete, die das Akku-Werkzeug auf dem Pi zusätzlich braucht
# (python3-serial, ab 0.9.3 python3-cryptography, und alle Abhängigkeiten, die im Grundabbild fehlen), und prüft sie
# lückenlos:
#   InRelease (gpgv gegen den Debian-Archivschlüssel aus dem Grundabbild) → Packages.xz (sha256 laut InRelease)
#   → .deb (sha256 + Größe laut Packages).
# Ergebnis: ZIEL/*.deb, ZIEL/SHA256SUMS (für sha256sum -c auf dem Pi), ZIEL/HERKUNFT.txt.
# Damit installiert erststart.sh ohne Internet. Das Akku-Werkzeug selbst lädt nie etwas (nur dieses Bauskript).
#
# Fetches at BUILD time (on the Mac) the Debian packages the Pi additionally needs (python3-serial, from 0.9.3
# python3-cryptography, plus every
# dependency missing from the base image) and verifies the full chain: InRelease (gpgv against the Debian
# archive key taken from the base image) → Packages.xz (sha256 from InRelease) → .deb (sha256 + size).
# Output: TARGET/*.deb, TARGET/SHA256SUMS (for sha256sum -c on the Pi), TARGET/HERKUNFT.txt.
#
# Aufruf / usage:  python3 pakete_holen.py ZIEL GRUNDABBILD.info [ABHÄNGIGKEIT ...]   (Vorgabe: python3-serial python3-cryptography)
#   ABHÄNGIGKEIT darf wie im Depends-Feld aussehen ("python3 (>= 3.11)", "a | b"); was das Grundabbild schon hat,
#   wird übersprungen. / may look like a Depends entry; whatever the base image has is skipped.

import hashlib
import lzma
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
SCHLUESSEL = os.path.join(HIER, "schluessel", "debian-archive-keyring.pgp")
ARCH = "arm64"
# Reihenfolge = Vorrang: Sicherheitsupdates, dann Punktupdates, dann trixie selbst.
# order = precedence: security, then updates, then trixie itself.
QUELLEN = [
   ("http://deb.debian.org/debian-security", "trixie-security"),
   ("http://deb.debian.org/debian", "trixie-updates"),
   ("http://deb.debian.org/debian", "trixie"),
]


def holen(url):
   """URL laden (nur beim Bau). / fetch URL (build time only)."""
   req = urllib.request.Request(url, headers={"User-Agent": "akkuwerkzeug-bau/1"})
   with urllib.request.urlopen(req, timeout=60) as r:
      return r.read()


def sha256(daten):
   return hashlib.sha256(daten).hexdigest()


def inrelease_pruefen(daten):
   """Signatur mit gpgv prüfen, signierten Text zurückgeben. / verify with gpgv, return signed text."""
   with tempfile.TemporaryDirectory() as t:
      p = os.path.join(t, "InRelease")
      with open(p, "wb") as f:
         f.write(daten)
      r = subprocess.run(["gpgv", "--keyring", SCHLUESSEL, p], capture_output=True, text=True)
      if r.returncode != 0:
         sys.exit("InRelease-Signatur ungültig / invalid signature:\n" + r.stderr)
   # Klartext selbst herauslösen (gpgv --output schreibt bei mehreren Signaturen nichts), RFC 4880 §7.1:
   # Kopfzeilen bis Leerzeile überspringen, bis zur Signatur lesen, „- “-Maskierung entfernen.
   # extract the cleartext ourselves (gpgv --output writes nothing with several signatures), RFC 4880 §7.1.
   zeilen = daten.decode("utf-8").split("\n")
   if not zeilen or zeilen[0].strip() != "-----BEGIN PGP SIGNED MESSAGE-----":
      sys.exit("InRelease ist nicht klarsigniert / not clearsigned")
   i = zeilen.index("") + 1
   ende = zeilen.index("-----BEGIN PGP SIGNATURE-----")
   return "\n".join(z[2:] if z.startswith("- ") else z for z in zeilen[i:ende]) + "\n"


def packages_laden(basis, suite):
   """Packages von main/binary-arm64 einer Suite, geprüft. / verified Packages of one suite."""
   text = inrelease_pruefen(holen("%s/dists/%s/InRelease" % (basis, suite)))
   pfad = "main/binary-%s/Packages.xz" % ARCH
   m = re.search(r"^SHA256:\n((?: .*\n)+)", text, re.M)
   soll = None
   for zeile in (m.group(1).splitlines() if m else []):
      teile = zeile.split()
      if len(teile) == 3 and teile[2] == pfad:
         soll = (teile[0], int(teile[1]))
   if not soll:
      return {}, text
   xz = holen("%s/dists/%s/%s" % (basis, suite, pfad))
   if (sha256(xz), len(xz)) != soll:
      sys.exit("Packages.xz von %s: Prüfsumme falsch / checksum mismatch" % suite)
   pakete = {}
   for absatz in lzma.decompress(xz).decode("utf-8").split("\n\n"):
      felder = {}
      for zeile in absatz.splitlines():
         if zeile[:1] not in (" ", "\t") and ":" in zeile:
            k, v = zeile.split(":", 1)
            felder[k] = v.strip()
      if "Package" in felder:
         felder["_basis"] = basis
         felder["_suite"] = suite
         pakete.setdefault(felder["Package"], felder)
   return pakete, text


def grundabbild_pakete(info):
   """Namen der im Grundabbild installierten Pakete (aus der .info von downloads.raspberrypi.com).
   Names of packages installed in the base image (from the .info file)."""
   namen = set()
   with open(info, encoding="utf-8") as f:
      for zeile in f:
         if zeile.startswith("ii "):
            namen.add(zeile.split()[1].split(":")[0])
   return namen


def abhaengigkeiten(feld):
   """'a (>= 1), b | c, d:any' → [[a], [b, c], [d]] (Versionsgrenzen werden nur angezeigt)."""
   gruppen = []
   for teil in filter(None, (t.strip() for t in feld.split(","))):
      gruppen.append([re.sub(r"\s*\(.*?\)|\s*\[.*?\]|:any|:native", "", a).strip() for a in teil.split("|")])
   return gruppen


def aufloesen(wunsch, index, vorhanden):
   """Abhängigkeiten auflösen, nur was im Grundabbild fehlt → (nötige Pakete, Notizen). 0.9.3: auch virtuelle
   Pakete (Provides, z. B. python3-cffi-backend-api-min von python3-cryptography) werden über ihren Anbieter gefunden.
   resolve dependencies, only what the base image lacks → (needed packages, notes). 0.9.3: virtual packages
   (Provides) are resolved to their provider."""
   anbieter = {}
   for name in sorted(index):
      for gruppe in abhaengigkeiten(index[name].get("Provides", "")):
         for v in gruppe:
            anbieter.setdefault(v, name)

   def echt(a):
      """Echter Paketname zu a (a selbst oder sein Anbieter) oder None. / real package name for a or None."""
      if a in index:
         return a
      return anbieter.get(a)

   def da(a):
      """Ist a (oder sein Anbieter) im Grundabbild? / is a (or its provider) in the base image?"""
      return a in vorhanden or (anbieter.get(a) in vorhanden if anbieter.get(a) else False)

   noetig, offen, notizen = [], [], []
   for gruppe in abhaengigkeiten(",".join(wunsch)):
      if any(da(a) for a in gruppe):
         notizen.append("akkuwerkzeug → %s: im Grundabbild" % " | ".join(gruppe))
      else:
         offen.append(next((echt(a) for a in gruppe if echt(a)), gruppe[0]))
   while offen:
      name = offen.pop(0)
      if name in [n["Package"] for n in noetig]:
         continue
      if name not in index:
         sys.exit("Paket %s nicht im Archiv / not in archive" % name)
      felder = index[name]
      noetig.append(felder)
      for gruppe in abhaengigkeiten(felder.get("Pre-Depends", "") + "," + felder.get("Depends", "")):
         if any(da(a) for a in gruppe):
            notizen.append("%s → %s: im Grundabbild" % (name, " | ".join(gruppe)))
            continue
         offen.append(next((echt(a) for a in gruppe if echt(a)), gruppe[0]))
   return noetig, notizen


def main():
   """Holt die gewünschten Pakete samt fehlender Abhängigkeiten in den Zielordner.
      Fetches the requested packages plus missing dependencies into the target folder."""
   if len(sys.argv) < 3:
      sys.exit(__doc__ or "Aufruf: pakete_holen.py ZIEL GRUNDABBILD.info [PAKET ...]")
   ziel, info = sys.argv[1], sys.argv[2]
   # 0.9.3: python3-cryptography (HTTPS-Zertifikate, Signaturprüfung) / (HTTPS certificates, signature check)
   wunsch = sys.argv[3:] or ["python3-serial", "python3-cryptography"]
   os.makedirs(ziel, exist_ok=True)
   vorhanden = grundabbild_pakete(info)

   # Indexe aller Suiten (Vorrang wie QUELLEN) / indexes of all suites (precedence as QUELLEN)
   index = {}
   for basis, suite in QUELLEN:
      p, _ = packages_laden(basis, suite)
      print("  %s: %d Pakete (Signatur ok)" % (suite, len(p)))
      for name, felder in p.items():
         index.setdefault(name, felder)

   noetig, notizen = aufloesen(wunsch, index, vorhanden)

   # Laden und prüfen (vorhandene, richtige Dateien werden wiederverwendet)
   # download and verify (existing correct files are reused)
   for alt in os.listdir(ziel):
      if alt.endswith(".deb") and alt not in [os.path.basename(f["Filename"]) for f in noetig]:
         os.remove(os.path.join(ziel, alt))
   summen, herkunft = [], []
   for f in noetig:
      datei = os.path.basename(f["Filename"])
      pfad = os.path.join(ziel, datei)
      daten = open(pfad, "rb").read() if os.path.exists(pfad) else b""
      if sha256(daten) != f["SHA256"]:
         daten = holen("%s/%s" % (f["_basis"], f["Filename"]))
      if sha256(daten) != f["SHA256"] or len(daten) != int(f["Size"]):
         sys.exit("%s: Prüfsumme/Größe falsch / checksum or size mismatch" % datei)
      with open(pfad, "wb") as g:
         g.write(daten)
      summen.append("%s  %s" % (f["SHA256"], datei))
      herkunft.append("%s %s (%s) aus %s/%s, sha256 %s, %s Byte" % (
         f["Package"], f["Version"], f["Architecture"], f["_basis"], f["Filename"], f["SHA256"], f["Size"]))
      print("  %s %s ok (sha256 %s…)" % (f["Package"], f["Version"], f["SHA256"][:12]))

   with open(os.path.join(ziel, "SHA256SUMS"), "w") as g:
      g.write("\n".join(summen) + "\n")
   with open(os.path.join(ziel, "HERKUNFT.txt"), "w") as g:
      g.write("Zusatzpakete für den Offline-Erststart (geprüft: InRelease-Signatur → Packages.xz → .deb)\n"
              "Additional packages for the offline first boot (verified chain)\n\n")
      g.write("\n".join(herkunft) + "\n\nAbhängigkeiten aus dem Grundabbild / satisfied by base image:\n")
      g.write("\n".join("  " + n for n in notizen) + "\n")


if __name__ == "__main__":
   main()
