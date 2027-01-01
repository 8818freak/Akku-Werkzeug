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

DE: Mac-App 0.9.4 (Mac-Bedientest: Hilfe zeigte „Stand: 27.12.2026“ bei einer neueren Fassung): das Stand-Datum
    steht in <span class="stand">…</span> und wird beim Setzen mitgeschrieben – Vorgabe heute, deutsch
    „31.12.2026“, englisch „31 Dec 2026“ (Dateiname *.en.html). --pruefen prüft nur, daß jede Stelle ein Datum
    trägt (sonst schlüge die Prüfung jeden Tag fehl).
EN: 0.9.4 (Mac operating test: the help showed an old date): the date sits in <span class="stand">…</span> and is
    written along when setting – default today, German "31.12.2026", English "31 Dec 2026" (file name *.en.html).
    --pruefen only checks that every spot carries a date (otherwise the check would fail every day).

Aufruf / usage:  python3 werkzeuge/handbuch_fassung.py [--pruefen] [<src-Ordner>] [<Fassung>] [<Datum JJJJ-MM-TT>]
                 <src-Ordner> = Ordner mit pyalc7t/ (Vorgabe: ../src neben diesem Skript)
                 <Datum> = Stand-Datum (Vorgabe: heute) / date of the manuals (default: today)
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import datetime
import glob
import os
import re
import sys

# DE: Muster der Fassungsstelle im HTML. / EN: pattern of the version spot in the HTML.
SPAN = re.compile(r'(<span class="fassung">)([^<]*)(</span>)')
# DE: Muster der Stand-Stelle (Mac-App 0.9.4). / EN: pattern of the date spot (0.9.4).
STAND = re.compile(r'(<span class="stand">)([^<]*)(</span>)')
STAND_GUELTIG = re.compile(r'^(\d\d\.\d\d\.\d{4}|\d{1,2} [A-Z][a-z]{2} \d{4})$')
_MONATE_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def stand_text(datum, pfad):
   """Stand-Datum in der Sprache der Datei: *.en.html „31 Dec 2026“, sonst „31.12.2026“.
   date in the file's language: *.en.html "31 Dec 2026", otherwise "31.12.2026"."""
   if pfad.endswith(".en.html"):
      return "%d %s %d" % (datum.day, _MONATE_EN[datum.month - 1], datum.year)
   return datum.strftime("%d.%m.%Y")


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


def weitere(src):
   """Mac-App 0.9.4: weitere Dateien mit Fassungs-/Stand-Stellen – die Kurzbeschreibung DE/EN in veroeffentlichung/
   neben src/ (fehlt der Ordner, z. B. im Windows-Bau, ist die Liste leer). Nicht Teil von handbuecher().
   0.9.4: further files with version/date spots – the short description DE/EN in veroeffentlichung/ next to src/
   (empty if the folder is missing, e.g. in the Windows build). Not part of handbuecher()."""
   return sorted(glob.glob(os.path.join(src, "..", "veroeffentlichung", "kurzbeschreibung.*.html")))


def abweichungen(src, fassung):
   """Liste (Datei, gefundene Fassung) mit falscher Angabe. / list of (file, found version) that are wrong."""
   aus = []
   for p in handbuecher(src) + weitere(src):
      with open(p, encoding="utf-8") as f:
         for m in SPAN.finditer(f.read()):
            if m.group(2) != fassung:
               aus.append((p, m.group(2)))
   return aus


def stand_fehler(src):
   """Mac-App 0.9.4: Liste (Datei, Inhalt) der Stand-Stellen ohne gültiges Datum. / date spots without a valid date."""
   aus = []
   for p in handbuecher(src) + weitere(src):
      with open(p, encoding="utf-8") as f:
         for m in STAND.finditer(f.read()):
            if not STAND_GUELTIG.match(m.group(2)):
               aus.append((p, m.group(2)))
   return aus


def setzen(src, fassung, datum=None):
   """Schreibt die Fassung (und seit 0.9.4 das Stand-Datum, Vorgabe heute) in alle Stellen; Rückgabe: Zahl geänderter
   Dateien. / writes the version (and since 0.9.4 the date, default today) into all spots; returns the count."""
   datum = datum or datetime.date.today()
   n = 0
   for p in handbuecher(src) + weitere(src):   # 0.9.4: dazu Kurzbeschreibung / plus short description
      with open(p, encoding="utf-8", newline="") as f:
         alt = f.read()
      neu = SPAN.sub(lambda m: m.group(1) + fassung + m.group(3), alt)
      neu = STAND.sub(lambda m, t=stand_text(datum, p): m.group(1) + t + m.group(3), neu)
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
   datum = datetime.datetime.strptime(rest[2], "%Y-%m-%d").date() if len(rest) > 2 else datetime.date.today()
   if nur_pruefen:
      falsch = abweichungen(src, fassung)
      for p, f in falsch:
         print("FALSCHE FASSUNG / WRONG VERSION  %s: %s statt/instead of %s" % (p, f, fassung))
      kaputt = stand_fehler(src)
      for p, f in kaputt:
         print("STAND OHNE DATUM / DATE MISSING  %s: %s" % (p, f))
      return 1 if falsch or kaputt else 0
   n = setzen(src, fassung, datum)
   print("Handbuch-Fassung / manual version %s, Stand / date %s: %d Datei(en) angepaßt / file(s) updated"
         % (fassung, datum.isoformat(), n))
   return 0


if __name__ == "__main__":
   sys.exit(main(sys.argv[1:]))
