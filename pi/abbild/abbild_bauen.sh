#!/bin/bash
# INTERN, NICHT FÜR NUTZER. / INTERNAL, NOT FOR USERS.
# Seit 0.9.3.1 („Weg A“) schreiben Nutzer die Karte mit dem offiziellen Raspberry Pi Imager und kopieren den Ordner
# „Akku-Werkzeug-Pi“ (pi/karte/ordner_bauen.py) auf „bootfs“. Dieses Skript baut nur noch das interne Testabbild
# (SSH an, Zufallskennwort); fertige Abbilder werden nicht veröffentlicht.
# Since 0.9.3.1 ("way A") users write the card with the official Raspberry Pi Imager and copy the folder
# "Akku-Werkzeug-Pi" to "bootfs". This script only builds the internal test image; images are never published.
#
# Baut auf dem Mac das Testabbild „akkuwerkzeug-0.9-test.img“ für den Raspberry Pi (Stufe 0.9) – ohne root.
# Builds the test image for the Raspberry Pi on the Mac – without root.
#
# Weg / approach:
#   1. Raspberry Pi OS Lite (trixie, arm64) .img.xz prüfen (sha256) und entpacken (xz)
#   2. .deb bauen (pi/deb/bauen.py), Fassung aus MAC_VERSION
#   2b. Zusatzpakete (python3-serial …) holen und prüfen (pakete_holen.py: InRelease-Signatur → Packages → .deb),
#       damit der erste Start KEIN Internet braucht / fetch + verify extra packages so first boot needs no internet
#   3. Abbild als Datei einhängen (hdiutil attach, CRawDiskImage) – macOS hängt die FAT-Boot-Partition
#      „bootfs“ ohne root ein; das Linux-Dateisystem wird nicht angefaßt
#   4. Ersteinrichtung hineinlegen: user-data (cloud-init), userconf.txt (Benutzer akku), ssh, akkuwerkzeug/
#      (Paket, pakete/, SHA256SUMS, erststart.sh)
#   5. macOS-Spuren entfernen, aushängen, sha256 bilden
# Die SD-Karte wird hier NIE beschrieben (das macht Mathias mit sudo dd, siehe pi/KARTE_SCHREIBEN.md).
# The SD card is NEVER written here.
#
# Aufruf / usage:  bash pi/abbild/abbild_bauen.sh [ARBEITSORDNER]   (Vorgabe pi/abbild/arbeit im Projekt / default pi/abbild/arbeit in the project)
#   ABBILD_NAME=… (Vorgabe akkuwerkzeug-0.9-test), ZUGANG_DATEI=… (Vorgabe pi/ZUGANG_TEST_0.9.txt).
#   Ältere Abbilder und ihre Zugangsdateien werden nie überschrieben, solange der Name anders ist.
#   Older images and their access files are never overwritten as long as the name differs.

set -euo pipefail
HIER=$(cd "$(dirname "$0")" && pwd)
PI=$(dirname "$HIER")
PROJEKT=$(dirname "$PI")
ARBEIT=${1:-$HIER/arbeit}
XZ=$(ls "$ARBEIT"/download/*-raspios-trixie-arm64-lite.img.xz | tail -n1)
NAME=${ABBILD_NAME:-akkuwerkzeug-0.9-test}
ZIEL=$ARBEIT/$NAME.img
ZUGANG=${ZUGANG_DATEI:-$PI/ZUGANG_TEST_0.9.txt}
INFO=${XZ%.img.xz}.info
PAKETE=$ARBEIT/download/pakete

echo "== 1. Grundabbild prüfen: $(basename "$XZ")"
( cd "$(dirname "$XZ")" && shasum -a 256 -c "$(basename "$XZ").sha256" )
SOLL=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['extract_sha256'])" "${XZ%.img.xz}.os.json")
echo "   entpacken nach $ZIEL …"
xz -dc "$XZ" > "$ZIEL.teil"
IST=$(shasum -a 256 "$ZIEL.teil" | cut -d' ' -f1)
[ "$IST" = "$SOLL" ] || { echo "Prüfsumme entpackt falsch: $IST"; exit 1; }
mv "$ZIEL.teil" "$ZIEL"

echo "== 2. Debian-Paket bauen"
python3 "$PI/deb/bauen.py"
# Fassung wie bauen.py aus MAC_VERSION / version like bauen.py from MAC_VERSION
FASSUNG=$(sed -n 's/^MAC_VERSION *= *"\([^"]*\)".*/\1/p' "$PROJEKT/src/pyalc7t/alccore.py")
DEB="$PI/deb/ausgabe/akkuwerkzeug_${FASSUNG}-1_all.deb"
[ -f "$DEB" ] || { echo "Paket $DEB fehlt"; exit 1; }

echo "== 2b. Zusatzpakete für den Offline-Erststart holen und prüfen"
ABH=$(sed -n 's/^Depends: //p' "$PI/deb/paket/DEBIAN/control.in")
python3 -I "$HIER/pakete_holen.py" "$PAKETE" "$INFO" "$ABH"
( cd "$PAKETE" && shasum -a 256 -c SHA256SUMS )

echo "== 3. Testkennwort für Benutzer akku"
KENNWORT=$(python3 -c "import secrets,string;a=[c for c in string.ascii_letters+string.digits if c not in 'lI1O0o'];print(''.join(secrets.choice(a) for _ in range(16)))")
HASH=$(printf '%s' "$KENNWORT" | openssl passwd -6 -stdin)
case "$HASH" in \$6\$*) ;; *) echo "openssl passwd -6 lieferte keinen SHA-512-Hash"; exit 1 ;; esac

echo "== 4. Boot-Partition einhängen (nur die Abbild-Datei)"
AUS=$(hdiutil attach -nobrowse -noverify -imagekey diskimage-class=CRawDiskImage "$ZIEL")
echo "$AUS"
GERAET=$(echo "$AUS" | awk 'NR==1{print $1}')
MP=$(echo "$AUS" | awk -F'\t' '/Windows_FAT_32/{gsub(/^[ \t]+|[ \t]+$/,"",$NF); print $NF}')
# Sicherheitsnetz: nur das Gerät, das zu unserer Abbild-Datei gehört / safety net: only our image's device
hdiutil info | grep -A20 "image-path *: $ZIEL" | grep -q "^$GERAET" || { echo "Gerät $GERAET gehört nicht zum Abbild"; exit 1; }
[ -n "$MP" ] && [ -f "$MP/cmdline.txt" ] || { echo "Boot-Partition nicht eingehängt"; hdiutil detach "$GERAET"; exit 1; }
echo "   $GERAET, Boot-Partition unter $MP"

cp -X "$MP/user-data" "$PI/abbild/boot/user-data.original" 2>/dev/null || true
cp -X "$HIER/boot/user-data" "$MP/user-data"
printf 'akku:%s\n' "$HASH" > "$MP/userconf.txt"
: > "$MP/ssh"
mkdir -p "$MP/akkuwerkzeug"
cp -X "$DEB" "$HIER/boot/erststart.sh" "$MP/akkuwerkzeug/"
# 0.9.3.1: Testabbild schaltet SSH über die Schalterdatei ein (Weg A läßt SSH dem Imager) / test image enables SSH
: > "$MP/akkuwerkzeug/ssh-einschalten"
mkdir -p "$MP/akkuwerkzeug/pakete"
cp -X "$PAKETE"/*.deb "$PAKETE/HERKUNFT.txt" "$MP/akkuwerkzeug/pakete/"
# Prüfsummen für sha256sum -c auf dem Pi (Pfade relativ zu akkuwerkzeug/) / checksums for the Pi
( cd "$MP/akkuwerkzeug" && shasum -a 256 "$(basename "$DEB")" pakete/*.deb > SHA256SUMS )
cat > "$MP/akkuwerkzeug/LIESMICH.txt" <<EOT
Mathias Akku-Werkzeug – Testabbild Stufe 0.9 ($(date +%F))
Beim ersten Start installiert erststart.sh das Paket $(basename "$DEB") OHNE Internet
(fehlende Zusatzpakete wie python3-serial/python3-cryptography liegen in pakete/, Prüfsummen in SHA256SUMS). rpi-connect-lite wird entfernt,
die apt-Updateprüfung abgeschaltet. LAN ist trotzdem nötig, damit Mac und Handy den Pi finden.
Danach: http://akkuwerkzeug.local:8657/ – Ergebnis steht in ERGEBNIS.txt, Protokoll in erststart.log.
EOT

echo "== 5. macOS-Spuren entfernen, aushängen"
rm -rf "$MP/.fseventsd" "$MP/.Spotlight-V100" "$MP/.Trashes" "$MP/.TemporaryItems" "$MP/.DS_Store"
find "$MP" -name '._*' -delete 2>/dev/null || true
sync
hdiutil detach "$GERAET"

# Kontrolle schreibgeschützt / read-only check
AUS=$(hdiutil attach -readonly -nobrowse -noverify -imagekey diskimage-class=CRawDiskImage "$ZIEL")
GERAET=$(echo "$AUS" | awk 'NR==1{print $1}')
MP=$(echo "$AUS" | awk -F'\t' '/Windows_FAT_32/{gsub(/^[ \t]+|[ \t]+$/,"",$NF); print $NF}')
echo "   Inhalt der Boot-Partition (neu bzw. versteckt):"
ls -la "$MP" | grep -E "user-data|userconf|ssh|akkuwerkzeug| \.[^.]" || true
ls -la "$MP/akkuwerkzeug" "$MP/akkuwerkzeug/pakete"
( cd "$MP/akkuwerkzeug" && shasum -a 256 -c SHA256SUMS ) || { hdiutil detach "$GERAET"; echo "Prüfsummen im Abbild falsch"; exit 1; }
hdiutil detach "$GERAET" >/dev/null

SHA=$(shasum -a 256 "$ZIEL" | cut -d' ' -f1)
echo "$SHA  $(basename "$ZIEL")" > "$ZIEL.sha256"
GROESSE=$(stat -f %z "$ZIEL")

cat > "$ZUGANG" <<EOT
Zugang zum Testabbild „$NAME.img“ (Stufe 0.9, gebaut $(date '+%F %H:%M'))
=========================================================================

SSH:        ssh akku@akkuwerkzeug.local      (oder ssh akku@<IP-Adresse>)
Benutzer:   akku
Kennwort:   $KENNWORT

Der Benutzer akku darf sudo (wie der erste Benutzer bei Raspberry Pi OS üblich, ohne Kennwortabfrage).

VOR PRODUKTIVBETRIEB ÄNDERN:  passwd   (und SSH ggf. ausschalten: sudo systemctl disable --now ssh)

Die Webseite des Akku-Werkzeugs (http://akkuwerkzeug.local:8657/) hat davon unabhängig ein eigenes
Paßwort, das beim ersten Aufruf im Browser festgelegt wird.

Abbild:     $ZIEL
Größe:      $GROESSE Byte
sha256:     $SHA
Paket:      $(basename "$DEB")
Zusatz:     $(cd "$PAKETE" && echo *.deb) (offline auf der Boot-Partition)
EOT
chmod 600 "$ZUGANG"
echo
echo "FERTIG: $ZIEL ($GROESSE Byte)"
echo "sha256: $SHA"
echo "Zugang: $ZUGANG"
