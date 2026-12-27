# -*- coding: utf-8 -*-
"""
handbuch_fassung.py – Mac-App 0.9.2: Fassungsangabe in den Handbüchern automatisch aus der Programmfassung setzen.
handbuch_fassung.py – Mac app 0.9.2: set the version shown in the manuals automatically from the program version.

DE: Jede Fassungsangabe in den Handbüchern steht in <span class="fassung">…</span>. Dieses Werkzeug liest
    MAC_VERSION aus src/pyalc7t/alccore.py (ohne Import, also ohne Qt) und schreibt sie in alle diese Stellen.
    Aufgerufen von werkzeuge/handbuecher_pdf.sh, werkzeuge/mac_bauen.sh und windows/bauen.ps1 – so kann ein
    Handbuch nie mehr eine alte Fassung tragen (Befund des Windows-Tests 0.9.1: „Fassung 0.9.0“).
    Mit --pruefen wird nur geprüft (Rückgabe 1 bei Abweichung), nichts geschrieben.
EN: every version mention in the manuals sits in <span class="fassung">…</span>. This tool reads MAC_VERSION
    from src/pyalc7t/alccore.py (without importing, so without Qt) and writes it into all these places.
    Called by werkzeuge/handbuecher_pdf.sh, werkzeuge/mac_bauen.sh and windows/bauen.ps1 – so a manual can never
    again carry an old version (finding of the Windows test 0.9.1: "Fassung 0.9.0").
    With --pruefen it only checks (exit 1 on mismatch) and writes nothing.

Aufruf / usage:  python3 werkzeuge/handbuch_fassung.py [--pruefen] [<src-Ordner>] [<Fassung>]
                 <src-Ordner> = Ordner mit pyalc7t/ (Vorgabe: ../src neben diesem Skript)
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import glob
import os
import re
import sys

# DE: Muster der Fassungsstelle im HTML. / EN: pattern of the version spot in the HTML.
SPAN = re.compile(r'(<span class="fassung">)([^<]*)(</span>)')


def programmfassung(src):
   """Liest die Fassung MAC_VERSION aus der Datei alccore.py. / reads the version MAC_VERSION from the file alccore.py."""
   with open(os.path.join(src, "pyalc7t", "alccore.py"), encoding="utf-8") as f:
      m = re.search(r'^MAC_VERSION\s*=\s*"([^"]+)"', f.read(), re.M)
   if not m:
      raise SystemExit("MAC_VERSION nicht gefunden / not found")
   return m.group(1)


def handbuecher(src):
   """Liefert die Liste aller Handbuch-Dateien (HTML). / returns the list of all manual files (HTML)."""
   return sorted(glob.glob(os.path.join(src, "pyalc7t", "Manual", "*", "*.html")))


def abweichungen(src, fassung):
   """Liste (Datei, gefundene Fassung) mit falscher Angabe. / list of (file, found version) that are wrong."""
   aus = []
   for p in handbuecher(src):
      with open(p, encoding="utf-8") as f:
         for m in SPAN.finditer(f.read()):
            if m.group(2) != fassung:
               aus.append((p, m.group(2)))
   return aus


def setzen(src, fassung):
   """Schreibt die Fassung in alle Stellen; Rückgabe: Zahl geänderter Dateien. / writes the version; returns count."""
   n = 0
   for p in handbuecher(src):
      with open(p, encoding="utf-8") as f:
         alt = f.read()
      neu = SPAN.sub(lambda m: m.group(1) + fassung + m.group(3), alt)
      if neu != alt:
         # DE: atomar ersetzen, damit nie ein halbes Handbuch liegt. / EN: replace atomically, never half a manual.
         tmp = p + ".tmp"
         with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(neu)
         os.replace(tmp, p)
         n += 1
   return n


def main(argv):
   """Einstieg; 0 = in Ordnung, 1 = Abweichung (nur bei --pruefen). / entry point; returns 0 if ok, 1 on a mismatch (only with --pruefen)."""
   nur_pruefen = "--pruefen" in argv
   rest = [a for a in argv if a != "--pruefen"]
   src = rest[0] if rest else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")
   fassung = rest[1] if len(rest) > 1 else programmfassung(src)
   if nur_pruefen:
      falsch = abweichungen(src, fassung)
      for p, f in falsch:
         print("FALSCHE FASSUNG / WRONG VERSION  %s: %s statt/instead of %s" % (p, f, fassung))
      return 1 if falsch else 0
   n = setzen(src, fassung)
   print("Handbuch-Fassung / manual version %s: %d Datei(en) angepaßt / file(s) updated" % (fassung, n))
   return 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
