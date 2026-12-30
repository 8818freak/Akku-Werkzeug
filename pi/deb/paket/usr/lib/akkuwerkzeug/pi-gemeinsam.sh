# Gemeinsame Hilfen der Pi-Skripte (wird mit „.“ eingelesen) / shared helpers of the Pi scripts (sourced)
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

KONF=${AKKUWERKZEUG_PI_CONF:-/etc/akkuwerkzeug/pi.conf}
DATEN=/var/lib/akkuwerkzeug
ABLAGE_PUNKT=$DATEN/ablage          # Einhängepunkt Netzlaufwerk/USB / mount point network/USB
RAM_ORDNER=/run/akkuwerkzeug        # RAM-Puffer / RAM buffer
DROPIN=/etc/systemd/system/akkuwerkzeug.service.d

# Schalter lesen (ohne die Datei als Shell auszuführen) / read a switch (without executing the file)
wert() {
    sed -n "s/^$1=//p" "$KONF" 2>/dev/null | tail -n1
}

# Schalter setzen / set a switch
setzen() {
    if grep -q "^$1=" "$KONF" 2>/dev/null; then
        tmp=$(mktemp)
        awk -v k="$1" -v v="$2" 'BEGIN{FS=OFS="="} $1==k{print k"="v; next} {print}' "$KONF" > "$tmp"
        cat "$tmp" > "$KONF"; rm -f "$tmp"
    else
        printf '%s=%s\n' "$1" "$2" >> "$KONF"
    fi
}

nur_root() {
    if [ "$(id -u)" -ne 0 ]; then
        echo "Bitte mit sudo aufrufen. / Please run with sudo." >&2
        exit 1
    fi
}

melden() {
    echo "$*"
    logger -t akkuwerkzeug "$*" 2>/dev/null || true
}

# 0.9.3.1: Wirklich eingehängt? Mit x-systemd.automount ist der Punkt auch ohne Laufwerk ein autofs-Einhängepunkt
# (mountpoint -q sagt dann trotzdem ja) – erst zugreifen, dann einen Eintrag ohne autofs in /proc/mounts suchen.
# 0.9.3.1: really mounted? With x-systemd.automount the point is an autofs mount even without a drive.
eingehaengt() {
    if [ -n "${AKKUWERKZEUG_TEST_EINGEHAENGT:-}" ]; then [ "$AKKUWERKZEUG_TEST_EINGEHAENGT" = 1 ]; return; fi
    ls "$1/" >/dev/null 2>&1
    if [ -r /proc/mounts ]; then
        awk -v p="$1" '$2 == p && $3 != "autofs" { f = 1 } END { exit !f }' /proc/mounts
    else
        mountpoint -q "$1" 2>/dev/null
    fi
}

# 0.9.3.1: Betriebsart der Ablage in Worten (für „akkuwerkzeug-netzablage pruefen“). $1=ABLAGE $2=Datenordner (BASIS)
# $3=RAM-Ordner. Prüft nicht das Einhängen (das macht der Aufrufer), sondern RAM-Puffer, Notablage und Abgleich-Merker.
# 0.9.3.1: operating mode of the storage in words. $1=ABLAGE $2=data folder $3=RAM folder.
ablage_betrieb() {
    case "$1" in usb|smb|nfs) ;; *) return 0 ;; esac
    if [ -f "$3/ram-puffer-aktiv" ]; then
        echo "Betrieb: RAM-Puffer aktiv – Datenbank im RAM, Abgleich mit der Ablage per Zeitgeber und beim Beenden."
    elif [ "$1" = usb ]; then
        echo "Betrieb: Dienst arbeitet direkt auf dem USB-Laufwerk ($2/ablage/daten)."
    else
        echo "WARNUNG: Dienst arbeitet DIREKT auf dem Netzlaufwerk ($2/ablage/daten) – RAM-Puffer aus (Daten größer" \
             "als 25 % des RAM). Hängt oder fehlt das Netzlaufwerk, kann der Dienst langsam werden oder stehenbleiben." \
             "Abhilfe: Daten verkleinern oder USB-Ablage. / WARNING: working directly on the network share."
    fi
    if [ -n "$(ls -A "$2/notablage" 2>/dev/null)" ]; then
        echo "WARNUNG: Notablage $2/notablage enthält Daten (Ablage war nicht erreichbar). Ist sie wieder da:" \
             "sudo systemctl restart akkuwerkzeug – der neuere Stand wird übernommen, der ältere weggelegt."
    fi
    if [ -d "$2/ablage/daten" ] && [ ! -e "$2/ablage/.akkuwerkzeug-uebergang-0.9.3.1" ]; then
        echo "Hinweis: Abgleich SD-Karte/Ablage noch nicht gemacht – geschieht beim nächsten Dienststart" \
             "(sudo systemctl restart akkuwerkzeug)."
    fi
}
