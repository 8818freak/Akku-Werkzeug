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
