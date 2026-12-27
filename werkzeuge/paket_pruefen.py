# -*- coding: utf-8 -*-
"""
paket_pruefen.py – Mac-App 0.9.2: Paketprüfung vor jeder Weitergabe (fremde oder interne Dateien im Bauergebnis?).
paket_pruefen.py – Mac app 0.9.2: package check before every hand-out (foreign or internal files in the build?).

DE: Durchsucht ein Bauergebnis (Ordner, .app, .apk/.zip) nach Dingen, die nie mit ausgeliefert werden dürfen:
    Firmware-Abbilder, fremde Handbücher/PDFs, Schlüssel und Keystores, interne Unterlagen, Sicherungskopien
    (*.vor-*), Fremdquellen, persönliche Adressen. Findet es etwas, endet es mit 1 – der Bau bricht dann ab.
EN: Scans a build result (folder, .app, .apk/.zip) for things that must never be shipped: firmware images, foreign
    manuals/PDFs, keys and keystores, internal documents, backup copies (*.vor-*), foreign sources, personal
    addresses. If anything is found it exits with 1 – the build then aborts.

Aufruf / usage:  venv/bin/python3 werkzeuge/paket_pruefen.py <Pfad> [<Pfad> …]
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import os
import re
import sys
import zipfile

# DE: Eigene PDFs heißen immer so (Handbücher, Kurzbeschreibung). Jedes andere PDF gilt als fremd.
# EN: our own PDFs are always named like this. Any other PDF counts as foreign.
EIGENE_PDF = re.compile(r"^Mathias Akku-Werkzeug .+\.pdf$|^Akku-Werkzeug-[\w.\-]+\.pdf$")

# DE: Dateiendungen, die nie hinein gehören. / EN: file extensions that never belong in a package.
VERBOTENE_ENDUNGEN = (".hex", ".s19", ".srec", ".fw", ".upd", ".elv", ".jks", ".keystore", ".p12", ".pem",
                      ".key", ".md", ".amw", ".sqlite", ".db", ".docx", ".doc", ".chm")
# DE: Ausnahmen: Teile von Python/Qt/Zertifikatsbündeln, die zufällig so enden. / EN: exceptions from Python/Qt.
ERLAUBT_TEIL = ("certifi", "/cacert.pem", "PySide6", "shiboken6", "Python.framework", "/lib/python",
                "base_library.zip", "/site-packages/")

# DE: Namensteile, die auf interne oder fremde Unterlagen deuten. / EN: name parts hinting at internal/foreign docs.
VERBOTENE_NAMEN = re.compile(r"\.vor-|Fremdquellen|andrey56097|(?-i:_Auswertung)|(?-i:Recherche)|Protokoll_|UEBERGABE|"
                             r"Bericht_0\.|Handytest|ZUGANG|firmware[^/]*\.(zip|bin|hex|exe)$|keystore|\bELV\b", re.I)

# DE: Inhalte, die nie in eigenen Text-/Datendateien stehen dürfen. / EN: contents never allowed in our text files.
# DE: eine private Adresse nur als Hex-Folge (nie im Klartext im Quelltext). / EN: a private address as hex only.
VERBOTENE_INHALTE = (b"andrey56097", bytes.fromhex("74656c65666f6e6d616e6e40"), b"BEGIN PRIVATE KEY", b"BEGIN RSA PRIVATE KEY",
                     b"/Users/mathias/")
# DE: Nur diese (eigenen) Textdateien werden inhaltlich gelesen. / EN: only these own text files are read.
TEXT_ENDUNGEN = (".py", ".toml", ".html", ".json", ".txt", ".xml", ".java", ".js", ".css", ".sh", ".ini", ".cfg")


def _eigener_teil(pfad):
   """Gehört die Datei zu Python/Qt (nicht von uns)? / does the file belong to Python/Qt (not ours)?"""
   p = pfad.replace("\\", "/")
   return any(t in p for t in ERLAUBT_TEIL)


def datei_pruefen(name, lesen):
   """Prüft eine Datei (Name + Lesefunktion), liefert Liste der Gründe. / checks one file, returns list of reasons."""
   gruende = []
   # DE: Windows-ZIPs enthalten Rückstriche als Trenner. / EN: Windows ZIPs use backslashes as separators.
   name = name.replace("\\", "/")
   basis = os.path.basename(name)
   klein = basis.lower()
   fremd_ok = _eigener_teil(name)
   if klein.endswith(".pdf") and not EIGENE_PDF.match(basis):
      gruende.append("fremdes PDF / foreign PDF")
   if klein.endswith(VERBOTENE_ENDUNGEN) and not fremd_ok:
      gruende.append("verbotene Endung / forbidden extension")
   if VERBOTENE_NAMEN.search(name) and not fremd_ok:
      gruende.append("verbotener Name / forbidden name")
   if klein.endswith(TEXT_ENDUNGEN) and not fremd_ok:
      try:
         inhalt = lesen()
      except OSError:
         inhalt = b""
      for m in VERBOTENE_INHALTE:
         if m in inhalt:
            gruende.append("verbotener Inhalt / forbidden content: %s" % m.decode())
   return gruende


def pruefen(pfad):
   """Prüft Ordner/.app oder ZIP/APK, liefert [(datei, grund)]. / checks folder/.app or ZIP/APK, returns findings."""
   funde = []
   if os.path.isdir(pfad):
      for wurzel, ordner, dateien in os.walk(pfad):
         for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.islink(p):
               continue

            def lesen(p=p):
               """Liest die Datei für die Inhaltsprüfung, höchstens 20 MB. / reads the file for the content check, at most 20 MB."""
               with open(p, "rb") as f:
                  return f.read(20 * 1024 * 1024)
            for g in datei_pruefen(os.path.relpath(p, pfad), lesen):
               funde.append((os.path.relpath(p, pfad), g))
   elif zipfile.is_zipfile(pfad):
      with zipfile.ZipFile(pfad) as z:
         for info in z.infolist():
            if info.is_dir():
               continue
            for g in datei_pruefen(info.filename, lambda n=info.filename: z.read(n)[:20 * 1024 * 1024]):
               funde.append((info.filename, g))
   else:
      funde.append((pfad, "weder Ordner noch ZIP/APK / neither folder nor ZIP/APK"))
   return funde


def main(argv):
   """Alle Pfade prüfen; Rückgabe 0 = sauber, 1 = Fund. / check all paths; 0 = clean, 1 = finding."""
   if not argv:
      print(__doc__)
      return 2
   alle = []
   for p in argv:
      f = pruefen(p)
      alle += f
      print("%s: %s" % (p, "sauber / clean" if not f else "%d Fund(e) / finding(s)" % len(f)))
   for d, g in alle[:200]:
      print("  FUND / FINDING  %s  – %s" % (d, g))
   return 1 if alle else 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
