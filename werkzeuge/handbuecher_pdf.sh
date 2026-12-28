#!/bin/zsh
# Handbuch-PDFs mit Chrome ohne Fenster (eigenes Profil, PDF-Lesezeichen aus den Überschriften).
# Manual PDFs with headless Chrome (own profile, PDF bookmarks from the headings).
# Mac-App 0.9.2: auf jeder Seite unten „Seite X von Y · … Ver. <Fassung> · Stand <Datum>“ (werkzeuge/pdf_fusszeile.py).
# 0.9.2: footer "Page X of Y · … Ver. <version> · as of <date>" on every page.
# Aufruf / usage: werkzeuge/handbuecher_pdf.sh <Fassung/version> <Scratch-Ordner> [JJJJ-MM] [JJJJ-MM-TT Stand/as of]
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
V=${1:?Fassung angeben / give version}
S=${2:?Scratch-Ordner angeben / give scratch folder}
D=${3:-$(date +%Y-%m)}
T=${4:-$(date +%Y-%m-%d)}
W=${0:A:h}
M=${W:h}/src/pyalc7t/Manual
PY=${W:h}/venv/bin/python3
C="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
N="Mathias Akku-Werkzeug"
mkdir -p $S/chromeprof
# DE: Fassungsangabe in allen Handbüchern auf <Fassung> setzen / EN: set the version in all manuals to <version>
$PY $W/handbuch_fassung.py ${W:h}/src $V || exit 1
# DE: ein PDF erzeugen (nur Datei, kein Fenster) aus einer Druckkopie mit Fußzeile neben dem Original
# EN: make one PDF (file only, no window) from a print copy with footer next to the original
mk() { local k="${1:h}/.pdfdruck_${1:t}"
  $PY $W/pdf_fusszeile.py "$1" "$k" $3 $V $T || return 1
  rm -f "$2"; "$C" --headless=new --disable-gpu --no-pdf-header-footer --user-data-dir=$S/chromeprof --no-first-run \
  --generate-pdf-document-outline --run-all-compositor-stages-before-draw --virtual-time-budget=10000 \
  --print-to-pdf="$2" "file://$k" >/dev/null 2>&1; rm -f "$k"; xattr -c "$2"; ls -la "$2"; }
for d in bedienung:Bedienungsanleitung einrichtung:"Einrichtung und Verwaltung" schnittstellen:"Schnittstellen und Treiber"; do
  o=${d%%:*}; t=${d#*:}
  mk "$M/$o/$o.de.html" "$M/$o/$N $t V $V $D.pdf" de
  mk "$M/$o/$o.en.html" "$M/$o/$N $t V $V [EN] $D.pdf" en
done
# DE: 0.9.3: Ladelexikon aus lexikon.toml (Hilfeseiten, CMS-Seiten, PDFs DE/EN im selben Ordnerschema)
# EN: 0.9.3: charging lexicon from lexikon.toml (help pages, CMS pages, PDFs DE/EN in the same folder scheme)
$PY $W/lexikon_erzeugen.py --fassung $V --stand $T --pdf || exit 1
ls -la "$M/lexikon/"*.pdf
