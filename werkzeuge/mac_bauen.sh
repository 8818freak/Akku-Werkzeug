#!/bin/zsh
# Mac-Bau: PyInstaller im Scratch-Ordner, Paketprüfung (Abbruch bei Fund), Signatur ohne --options runtime,
# Prüfung der Signatur, Selbsttest ohne Bildschirm und .dmg-Abbild.
# Mac build: PyInstaller in a scratch folder, package check (abort on finding), signing without --options runtime,
# signature check, headless self test and .dmg image.
# Aufruf / usage: werkzeuge/mac_bauen.sh <Scratch-Ordner> <Zielordner/target folder>
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
set -e
P=${0:A:h:h}
S=${1:?Scratch-Ordner angeben / give scratch folder}
Z=${2:?Zielordner angeben / give target folder}
N="Mathias Akku-Werkzeug"
V=$(cd $P/src && $P/venv/bin/python3 -c "from pyalc7t.alccore import MAC_VERSION; print(MAC_VERSION)")
ID="8818freak Codesign"
mkdir -p $S $Z
cd $P
# DE: Handbuch-Fassung aus MAC_VERSION setzen / EN: set the manual version from MAC_VERSION
venv/bin/python3 werkzeuge/handbuch_fassung.py src "$V"
# DE: Bauen (Arbeits- und Ausgabeordner im Scratch) / EN: build (work and output folders in scratch)
venv/bin/python3 -m PyInstaller --noconfirm --clean --log-level WARN --workpath $S/build --distpath $S/dist ALC7000.spec
A="$S/dist/$N.app"
# DE: Paketprüfung – bricht bei Fund ab / EN: package check – aborts on finding
venv/bin/python3 werkzeuge/paket_pruefen.py "$A" || { echo "ABBRUCH / ABORT: Paketprüfung"; exit 1; }
# DE: Signieren ohne runtime (sonst lädt PySide6 nicht), dann streng prüfen / EN: sign without runtime, then verify
xattr -cr "$A"
codesign --force --deep --sign "$ID" "$A"
codesign --verify --deep --strict "$A"
# DE: Selbsttest ohne Fenster mit eigenem HOME / EN: headless self test with own HOME
H=$S/home_selbsttest; rm -rf $H; mkdir -p $H
HOME=$H QT_QPA_PLATFORM=offscreen "$A/Contents/MacOS/$N" --dienst --beispiel $H/Dienst.toml >/dev/null
HOME=$H QT_QPA_PLATFORM=offscreen "$A/Contents/MacOS/$N" --dienst --config $H/Dienst.toml --pruefen
# DE: Ablegen und .dmg bauen / EN: deposit and build the .dmg
rm -rf "$Z/$N.app"; ditto "$A" "$Z/$N.app"
D=$S/dmg; rm -rf $D; mkdir -p $D; ditto "$A" "$D/$N.app"; ln -s /Applications "$D/Programme"
rm -f "$Z/$N Ver. $V Mac.dmg"
hdiutil create -quiet -volname "$N $V" -srcfolder $D -fs HFS+ -format UDZO "$Z/$N Ver. $V Mac.dmg"
hdiutil verify -quiet "$Z/$N Ver. $V Mac.dmg"
echo "Fertig / done: $Z"
