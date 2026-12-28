#!/bin/bash
# Alle Prüfungen der Pi-Stufe auf dem Mac (ohne Pi, ohne root, nie die echte Schnittstelle, Port nicht 8657).
# All Pi-stage checks on the Mac (no Pi, no root, never the real serial port, port not 8657).
set -u
cd "$(dirname "$0")/../.."
fehler=0
echo "== Syntax der Shell-Skripte"
for f in pi/deb/paket/usr/sbin/* pi/deb/paket/usr/bin/* pi/deb/paket/DEBIAN/preinst pi/deb/paket/DEBIAN/postinst pi/deb/paket/DEBIAN/prerm \
         pi/deb/paket/DEBIAN/postrm pi/deb/paket/usr/lib/akkuwerkzeug/pi-gemeinsam.sh pi/abbild/boot/erststart.sh \
         pi/abbild/abbild_bauen.sh pi/test/pruefen.sh pi/test/erststart_probe.sh; do
    if bash -n "$f"; then echo "ok   $f"; else echo "FEHL $f"; fehler=1; fi
done
if command -v shellcheck >/dev/null; then shellcheck -S warning pi/deb/paket/usr/sbin/* pi/abbild/boot/erststart.sh || fehler=1
else echo "(shellcheck nicht vorhanden – übersprungen)"; fi
echo "== Python"
python3 -m py_compile pi/deb/bauen.py pi/deb/paket/usr/lib/akkuwerkzeug/ram_abgleich.py pi/test/dienst_pi_probe.py \
    pi/deb/paket/usr/lib/akkuwerkzeug/aktualisieren \
    pi/abbild/pakete_holen.py && echo "ok   py_compile" || fehler=1
echo "== Paket bauen"
python3 pi/deb/bauen.py || fehler=1
DEB=$(ls -t pi/deb/ausgabe/akkuwerkzeug_*_all.deb | head -n1)
ar t "$DEB"
echo "== Dienstprobe (ohne PySide6, Emulator)"
S=$(mktemp -d /private/tmp/akkuwerkzeug-pi-probe.XXXXXX)
venv/bin/python3 pi/test/dienst_pi_probe.py "$DEB" "$S" 18671 || fehler=1
echo "== Offline-Erststart (erststart.sh mit Attrappen: offline / Rückfall Internet / Prüfsumme falsch)"
S2=$(mktemp -d /private/tmp/akkuwerkzeug-erststart.XXXXXX)
bash pi/test/erststart_probe.sh "$S2" || fehler=1
echo "== Keine rpi-connect-Spuren, keine ungefragten Netzzugriffe im Paket"
# Paket darf rpi-connect weder enthalten noch erwähnen; erststart.sh muß es entfernen und maskieren.
# the package must not contain or mention rpi-connect; erststart.sh must remove and mask it.
if grep -rIl "rpi-connect" pi/deb/paket >/dev/null; then echo "FEHL rpi-connect im Paket"; fehler=1; else echo "ok   Paket ohne rpi-connect"; fi
if ar p "$DEB" data.tar.xz | tar -tJf - | grep -q rpi-connect; then echo "FEHL rpi-connect im .deb"; fehler=1; else echo "ok   .deb ohne rpi-connect"; fi
grep -q "purge -y rpi-connect-lite" pi/abbild/boot/erststart.sh && grep -q "global mask rpi-connect.service" pi/abbild/boot/erststart.sh \
    && echo "ok   erststart.sh entfernt + maskiert rpi-connect-lite" || { echo "FEHL erststart.sh ohne rpi-connect-Abschaltung"; fehler=1; }
# Offline zuerst: dpkg -i steht vor der ersten Netzwartezeile / offline first: dpkg -i before the first network wait
a=$(grep -n 'dpkg "${DPKG_OPT\[@\]}" -i' pi/abbild/boot/erststart.sh | head -n1 | cut -d: -f1)
b=$(grep -n 'getent hosts deb.debian.org' pi/abbild/boot/erststart.sh | head -n1 | cut -d: -f1)
[ -n "$a" ] && [ -n "$b" ] && [ "$a" -lt "$b" ] && echo "ok   Offline-Installation vor dem Internet-Rückfall" || { echo "FEHL Reihenfolge offline/Internet"; fehler=1; }
if grep -qE "apt-get .*(upgrade|dist-upgrade)|unattended" pi/abbild/boot/erststart.sh; then echo "FEHL Updates im Erststart"; fehler=1; else echo "ok   kein upgrade im Erststart"; fi
echo "== Fertiges Abbild (falls gebaut, nur lesend eingehängt)"
IMG=${ABBILD:-$HOME/Downloads/Arbeit/Pi-Abbild/akkuwerkzeug-0.9-test.img}
if [ -f "$IMG" ]; then
    AUS=$(hdiutil attach -readonly -nobrowse -noverify -imagekey diskimage-class=CRawDiskImage "$IMG")
    G=$(echo "$AUS" | awk 'NR==1{print $1}')
    MP=$(echo "$AUS" | awk -F'\t' '/Windows_FAT_32/{gsub(/^[ \t]+|[ \t]+$/,"",$NF); print $NF}')
    if [ -n "$MP" ] && ( cd "$MP/akkuwerkzeug" && shasum -a 256 -c SHA256SUMS >/dev/null ); then echo "ok   Prüfsummen im Abbild"; else echo "FEHL Prüfsummen im Abbild"; fehler=1; fi
    ls "$MP"/akkuwerkzeug/pakete/python3-serial_*_all.deb >/dev/null 2>&1 && echo "ok   python3-serial im Abbild" || { echo "FEHL python3-serial fehlt im Abbild"; fehler=1; }
    # 0.9.3: python3-cryptography liegt bei oder ist schon im Grundabbild / is included or already in the base image
    if ls "$MP"/akkuwerkzeug/pakete/python3-cryptography_*.deb >/dev/null 2>&1 || \
       grep -q "python3-cryptography: im Grundabbild" "$MP/akkuwerkzeug/pakete/HERKUNFT.txt" 2>/dev/null; then
        echo "ok   python3-cryptography im Abbild"
    else
        echo "FEHL python3-cryptography fehlt im Abbild"; fehler=1
    fi
    cmp -s "$MP/akkuwerkzeug/erststart.sh" pi/abbild/boot/erststart.sh && echo "ok   erststart.sh im Abbild = Quelle" || { echo "FEHL erststart.sh im Abbild veraltet"; fehler=1; }
    hdiutil detach "$G" >/dev/null
else
    echo "(kein Abbild $IMG – übersprungen)"
fi
[ "$fehler" = 0 ] && echo "ALLE PRÜFUNGEN OK" || echo "PRÜFUNGEN MIT FEHLERN"
exit $fehler
