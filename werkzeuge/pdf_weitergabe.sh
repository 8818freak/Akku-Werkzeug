#!/bin/zsh
# Mac-App 0.9.4: Weitergabe-Kopien der Handbuch-PDFs (bisher von Hand umbenannt) aus <Manual>/<ordner>/…pdf:
#   <Zielordner>/Mathias Akku-Werkzeug Ver. <x> <Titel>[ EN] <JJJJ-MM>-#00-00#.pdf   (Archiv/Webserver, flach)
#   <Zielordner>/_github/assets/Akku-Werkzeug-<x>-<Titel>-DE|EN.pdf                    (GitHub-Release)
# Sprünge in ein anderes Handbuch zeigen darin auf den Downloadbereich (pdf_verweise.DOWNLOAD_URL) statt /GoToR,
# die Kopien werden geprüft (kein /GoToR, kein file://, kein absoluter Pfad); die Quellen bleiben unverändert.
# Mac app 0.9.4: hand-out copies of the manual PDFs (so far renamed by hand) from <Manual>/<folder>/…pdf; jumps into
# another manual point to the download area (pdf_verweise.DOWNLOAD_URL) instead of /GoToR, the copies are checked
# (no /GoToR, no file://, no absolute path); the sources stay unchanged.
# Aufruf / usage: werkzeuge/pdf_weitergabe.sh <Manual-Ordner, z. B./e.g. …app/Contents/Resources/pyalc7t/Manual> <Zielordner>
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
M=${1:?Manual-Ordner angeben / give Manual folder}
Z=${2:?Zielordner angeben / give target folder}
W=${0:A:h}
PY=${W:h}/venv/bin/python3
[ -x $PY ] || PY=python3
$PY $W/pdf_verweise.py --weitergabe "$M" "$Z" "$Z/_github/assets" || exit 1
