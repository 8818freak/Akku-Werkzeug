#!/bin/bash
# Ersteinrichtung des Akku-Werkzeug-Abbilds (Stufe 0.9) – läuft einmal als root über cloud-init „runcmd“.
# First-boot setup of the Akku-Werkzeug image (stage 0.9) – runs once as root via cloud-init "runcmd".
#
# 1. Dienste abschalten, die ohne Einwilligung ins Internet gehen (rpi-connect-lite entfernen,
#    apt-Updateprüfung aus). Zeitabgleich (systemd-timesyncd) bleibt an.
#                                            1. switch off services that go online without consent
#                                               (remove rpi-connect-lite, apt update timers off); NTP stays on
# 2. SSH nur im internen Testabbild einschalten (Schalterdatei ssh-einschalten, legt abbild_bauen.sh an). Auf der mit
#    dem Raspberry Pi Imager geschriebenen Karte (Weg A, 0.9.3.1) entscheidet die Imager-Anpassung über SSH.
#                                            2. enable SSH only in the internal test image (marker file
#                                               ssh-einschalten); on a card written with the Imager (way A) the
#                                               Imager customisation decides about SSH
# 3. OHNE Internet installieren: python3-serial + akkuwerkzeug_*.deb liegen auf der Boot-Partition
#    (Prüfsummen in SHA256SUMS, beim Bau gegen das signierte Debian-Archiv geprüft), dpkg -i.
#    Nur wenn das scheitert: Rückfall über das Internet (apt-get).
#                                            3. install WITHOUT internet from the boot partition (dpkg -i);
#                                               internet (apt-get) only as fallback
# 4. Dienst prüfen, Ergebnis + Adressen nach /boot/firmware/akkuwerkzeug/ERGEBNIS.txt
#                                            4. check service, result + addresses to ERGEBNIS.txt
# Keine Updateprüfung, kein „apt upgrade“, das Programm selbst geht nie ins Internet.
# No update check, no "apt upgrade"; the program itself never goes online.

# Pfade nur für die Probe auf dem Mac überschreibbar (pi/test/erststart_probe.sh)
# paths overridable only for the Mac probe
ORDNER=${AKKU_ORDNER:-/boot/firmware/akkuwerkzeug}
LOG=${AKKU_LOG:-/var/log/akkuwerkzeug-erststart.log}
exec > >(tee -a "$LOG" "$ORDNER/erststart.log") 2>&1
set -u
echo "=== Ersteinrichtung Akku-Werkzeug $(date '+%F %T') ==="
WEG="?"
ABGESCHALTET=""

ergebnis() {
    {
        echo "Ergebnis der Ersteinrichtung: $1"
        echo "Zeit: $(date '+%F %T')"
        echo "Installiert: $WEG"
        echo "Abgeschaltet (gehen sonst ungefragt ins Internet): ${ABGESCHALTET:-nichts}"
        echo "Rechner: $(hostname)  Adressen: $(hostname -I 2>/dev/null)"
        echo "Webseite: http://$(hostname).local:8657/   oder   http://<Adresse>:8657/"
        echo "Protokoll: $ORDNER/erststart.log  bzw. /var/log/akkuwerkzeug-erststart.log"
        echo "Dienst: $(systemctl is-active akkuwerkzeug.service 2>/dev/null)"
    } > "$ORDNER/ERGEBNIS.txt"
    cat "$ORDNER/ERGEBNIS.txt"
    sync
}

export DEBIAN_FRONTEND=noninteractive
DPKG_OPT=(--force-confdef --force-confold)

# 1. Ungefragte Netzzugriffe abschalten / switch off unsolicited network access -------------------------------
# rpi-connect-lite: Fernzugang über Server von Raspberry Pi Ltd. – paßt nicht zu „nie ungefragt ins Internet“.
# Entfernen geht ohne Internet. Zusätzlich maskiert, falls es später wieder installiert wird.
# rpi-connect-lite: remote access via Raspberry Pi Ltd. servers – removed (works offline) and masked.
if dpkg -s rpi-connect-lite >/dev/null 2>&1; then
    if apt-get -o DPkg::Lock::Timeout=300 purge -y rpi-connect-lite || dpkg --purge rpi-connect-lite; then
        echo "rpi-connect-lite entfernt"
    else
        echo "WARNUNG: rpi-connect-lite ließ sich nicht entfernen (nur maskiert)"
    fi
fi
systemctl --global mask rpi-connect.service rpi-connect-signin.service rpi-connect-signin.path >/dev/null 2>&1 || true
rm -f /home/*/.config/systemd/user/default.target.wants/rpi-connect.service \
      /home/*/.config/systemd/user/rpi-connect.service.wants/rpi-connect-signin.path 2>/dev/null
ABGESCHALTET="rpi-connect-lite (entfernt+maskiert)"

# apt-daily: holt zweimal täglich die Paketlisten (Updateprüfung) – aus. Updates nur von Hand.
# apt-daily fetches package lists twice a day (update check) – off. Updates only by hand.
systemctl disable --now apt-daily.timer apt-daily-upgrade.timer >/dev/null 2>&1 || true
systemctl mask apt-daily.timer apt-daily-upgrade.timer apt-daily.service apt-daily-upgrade.service \
    >/dev/null 2>&1 || true
ABGESCHALTET="$ABGESCHALTET, apt-daily/apt-daily-upgrade (maskiert)"
echo "Abgeschaltet: $ABGESCHALTET (Zeitabgleich systemd-timesyncd bleibt an)"

# 2. SSH nur im internen Testabbild / SSH only in the internal test image ----------------------------------------
# Mac-App 0.9.3.1 (Weg A): sonst bleibt SSH so, wie die Imager-Anpassung es eingestellt hat.
# 0.9.3.1 (way A): otherwise SSH stays as set by the Imager customisation.
if [ -f "$ORDNER/ssh-einschalten" ]; then
    systemctl enable --now ssh || echo "WARNUNG: ssh nicht eingeschaltet"
else
    echo "SSH: unverändert (Einstellung aus dem Raspberry Pi Imager)"
fi

# 3. Pakete von der Boot-Partition prüfen / verify packages from the boot partition -----------------------------
DEB=$(ls "$ORDNER"/akkuwerkzeug_*_all.deb 2>/dev/null | tail -n1)
if [ -z "$DEB" ]; then
    ergebnis "FEHLER – kein akkuwerkzeug_*.deb in $ORDNER"
    exit 1
fi
if ( cd "$ORDNER" && sha256sum -c SHA256SUMS ); then
    echo "Prüfsummen ok"
else
    ergebnis "FEHLER – Prüfsumme der Pakete auf der Boot-Partition falsch (Karte neu schreiben)"
    exit 1
fi
# Kopie nach /var/cache (apt liest als Benutzer _apt) / copy to /var/cache (apt reads as user _apt)
CACHE=${AKKU_CACHE:-/var/cache/akkuwerkzeug}
mkdir -p "$CACHE"
rm -f "$CACHE"/*.deb
cp "$DEB" "$ORDNER"/pakete/*.deb "$CACHE"/ 2>/dev/null || cp "$DEB" "$CACHE"/
chmod 644 "$CACHE"/*.deb
DEB=$CACHE/$(basename "$DEB")
ZUSATZ=()
for d in "$CACHE"/*.deb; do [ "$d" = "$DEB" ] || ZUSATZ+=("$d"); done

# 3a. Ohne Internet: dpkg -i (alle übrigen Abhängigkeiten sind im Grundabbild)
#     Offline: dpkg -i (all other dependencies are in the base image)
ok=0
if dpkg "${DPKG_OPT[@]}" -i "${ZUSATZ[@]}" "$DEB"; then
    ok=1
    WEG="ohne Internet (von der Boot-Partition: $(cd "$CACHE" && echo *.deb))"
    # Zusatzpakete als automatisch markieren (werden mit dem Akku-Werkzeug wieder entfernbar)
    # mark extra packages as automatic (removable together with Akku-Werkzeug)
    for d in "${ZUSATZ[@]}"; do apt-mark auto "$(dpkg-deb -f "$d" Package)" >/dev/null 2>&1 || true; done
else
    echo "Offline-Installation ging nicht – Rückfall über das Internet"
    dpkg --configure -a || true
fi

# 3b. Rückfall: Internet (apt-get). Check-Date=false: der Pi hat keine Uhr, bis NTP die Zeit setzt.
#     Fallback: internet (apt-get). Check-Date=false: no RTC until NTP has set the time.
if [ "$ok" != 1 ]; then
    for i in $(seq 1 90); do
        if getent hosts deb.debian.org >/dev/null 2>&1; then
            echo "Netz da nach $((i * 10)) s (Adressen: $(hostname -I))"
            break
        fi
        [ "$i" = 1 ] && echo "Warte auf Netz …"
        sleep 10
    done
    APT=(apt-get -o Acquire::Check-Date=false -o DPkg::Lock::Timeout=300
         -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
    for versuch in 1 2 3; do
        if "${APT[@]}" update && "${APT[@]}" install -y --no-install-recommends "$DEB"; then
            ok=1; WEG="über das Internet (Rückfall, apt-get)"; break
        fi
        echo "apt-Versuch $versuch fehlgeschlagen, neuer Versuch in 30 s"
        sleep 30
    done
fi
if [ "$ok" != 1 ]; then
    ergebnis "FEHLER – Installation ging nicht (offline und über das Internet). Als root ausführen: bash $ORDNER/erststart.sh"
    exit 1
fi

# 4. Prüfen; für ERGEBNIS.txt bis 2 min auf eine Adresse warten / check; wait up to 2 min for an address
for i in $(seq 1 24); do
    [ -n "$(hostname -I 2>/dev/null | tr -d ' ')" ] && break
    sleep 5
done
sleep 8
if python3 - <<'EOP'
import urllib.request, sys
try:
    with urllib.request.urlopen("http://127.0.0.1:8657/", timeout=10) as r:
        sys.exit(0 if r.status == 200 else 1)
except Exception as e:
    print("Webseite nicht erreichbar:", e)
    sys.exit(1)
EOP
then
    ergebnis "OK – Akku-Werkzeug läuft, Einrichtung im Browser"
else
    journalctl -u akkuwerkzeug.service -n 40 --no-pager
    ergebnis "FEHLER – Dienst installiert, Webseite antwortet nicht (journalctl -u akkuwerkzeug)"
    exit 1
fi
