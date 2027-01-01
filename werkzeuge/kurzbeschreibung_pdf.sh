#!/bin/zsh
# Kurzbeschreibung DE/EN als PDF (Chrome ohne Fenster, mit Lesezeichen) im Archiv-Namensschema.
# Short description DE/EN as PDF (headless Chrome, with bookmarks) in the archive naming scheme.
# Mac-App 0.9.2: auf jeder Seite unten „Seite X von Y · … Ver. <Fassung> · Stand <Datum>“ (werkzeuge/pdf_fusszeile.py).
# 0.9.2: footer "Page X of Y · … Ver. <version> · as of <date>" on every page.
# Aufruf / usage: werkzeuge/kurzbeschreibung_pdf.sh <Fassung/version> <Zielordner/target> <Scratch> [JJJJ-MM] [JJJJ-MM-TT]
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
V=${1:?Fassung}; Z=${2:?Zielordner}; S=${3:?Scratch}; D=${4:-$(date +%Y-%m)}; T=${5:-$(date +%Y-%m-%d)}
W=${0:A:h}
Q=${W:h}/veroeffentlichung
PY=${W:h}/venv/bin/python3
C="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
N="Mathias Akku-Werkzeug Ver. $V Kurzbeschreibung"
mkdir -p $S/chromeprof "$Z"
# DE: 0.9.4: Fassung und Stand wie bei den Handbüchern beim Bau setzen (<span class="fassung">/<span class="stand">)
# EN: 0.9.4: set version and date at build time like the manuals (<span class="fassung">/<span class="stand">)
$PY $W/handbuch_fassung.py ${W:h}/src $V $T || exit 1
for l in de en; do
  # DE: Deutsch ohne Sprachzusatz, Englisch mit „EN“ vor dem Datum / EN: German without, English with "EN" before the date
  [ $l = de ] && o="$Z/$N $D-#00-00#.pdf" || o="$Z/$N EN $D-#00-00#.pdf"
  k="$Q/.pdfdruck_kurzbeschreibung.$l.html"
  $PY $W/pdf_fusszeile.py "$Q/kurzbeschreibung.$l.html" "$k" $l $V $T || exit 1
  rm -f "$o"
  "$C" --headless=new --disable-gpu --no-pdf-header-footer --user-data-dir=$S/chromeprof --no-first-run \
    --generate-pdf-document-outline --run-all-compositor-stages-before-draw --virtual-time-budget=10000 \
    --print-to-pdf="$o" "file://$k" >/dev/null 2>&1
  rm -f "$k"; [ -s "$o" ] || exit 1; xattr -c "$o"; ls -la "$o"
  # DE: 0.9.4: keine file://-Verweise oder absoluten Pfade im PDF / EN: 0.9.4: no file:// links or absolute paths
  $PY $W/pdf_verweise.py --pruefen "$o" || exit 1
done
