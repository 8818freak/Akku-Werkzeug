#!/bin/bash
# Probe für erststart.sh auf dem Mac: läuft mit Attrappen für dpkg/apt-get/systemctl/getent … in einem Scratch-Ordner
# und prüft drei Fälle: (1) offline – kein Netzzugriff, dpkg -i von der Boot-Partition, rpi-connect weg,
# apt-daily maskiert; (2) dpkg scheitert – Rückfall über das Internet; (3) Prüfsumme falsch – Abbruch ohne Installation.
# Nie root, nie echte Paketverwaltung, nie die echte Schnittstelle.
#
# Probe of erststart.sh on the Mac with stubs (dpkg/apt-get/systemctl/getent …) in a scratch folder; three cases:
# (1) offline – no network access, dpkg -i from the boot partition, rpi-connect gone, apt-daily masked;
# (2) dpkg fails – internet fallback; (3) bad checksum – abort without installing. Never root.
#
# Aufruf / usage:  bash pi/test/erststart_probe.sh SCRATCH
set -u
HIER=$(cd "$(dirname "$0")" && pwd)
SKRIPT=$HIER/../abbild/boot/erststart.sh
S=${1:?Scratch-Ordner fehlt}
fehler=0

attrappen() {   # $1 = Ordner, $2 = Fall (offline|dpkgfehler|summe)
    local B=$1/bin; mkdir -p "$B"
    # Jede Attrappe schreibt ihren Aufruf in $AUFRUFE / every stub logs its call
    for n in systemctl apt-mark hostname getent sleep python3 journalctl; do
        printf '#!/bin/bash\necho "%s $*" >> "$AUFRUFE"\n' "$n" > "$B/$n"
    done
    cat >> "$B/hostname" <<'E'
[ "${1:-}" = "-I" ] && echo "192.168.102.77 " || echo akkuwerkzeug
E
    echo 'exit 1' >> "$B/getent"            # kein DNS = kein Internet / no DNS = no internet
    cat > "$B/dpkg" <<'E'
#!/bin/bash
echo "dpkg $*" >> "$AUFRUFE"
case " $* " in
  *" -s rpi-connect-lite "*) exit 0 ;;
  *" -i "*) [ "$FALL" = dpkgfehler ] && exit 1 || exit 0 ;;
esac
exit 0
E
    cat > "$B/apt-get" <<'E'
#!/bin/bash
echo "apt-get $*" >> "$AUFRUFE"
exit 0
E
    cat > "$B/dpkg-deb" <<'E'
#!/bin/bash
basename "$2" | cut -d_ -f1
E
    printf '#!/bin/bash\nexec shasum -a 256 "$@"\n' > "$B/sha256sum"
    chmod +x "$B"/*
}

fall() {   # $1 = Fall
    local F=$S/$1 ORD
    rm -rf "$F"; mkdir -p "$F/boot/pakete" "$F/cache"
    ORD=$F/boot
    printf 'ar-attrappe\n' > "$ORD/akkuwerkzeug_9.9.9-1_all.deb"
    printf 'serial-attrappe\n' > "$ORD/pakete/python3-serial_3.5-2_all.deb"
    ( cd "$ORD" && shasum -a 256 akkuwerkzeug_9.9.9-1_all.deb pakete/*.deb > SHA256SUMS )
    [ "$1" = summe ] && printf 'verändert\n' >> "$ORD/pakete/python3-serial_3.5-2_all.deb"
    # 0.9.3.1: Schalterdatei des internen Testabbilds / marker file of the internal test image
    [ "$1" = sshschalter ] && : > "$ORD/ssh-einschalten"
    attrappen "$F" "$1"
    : > "$F/aufrufe"
    PATH="$F/bin:/usr/bin:/bin" FALL=$1 AUFRUFE=$F/aufrufe AKKU_ORDNER=$ORD AKKU_LOG=$F/log AKKU_CACHE=$F/cache \
        /bin/bash "$SKRIPT" > "$F/ausgabe" 2>&1
    echo $? > "$F/rc"
}

pruefe() {   # $1 = Beschreibung, $2 = Befehl
    if eval "$2"; then echo "ok   $1"; else echo "FEHL $1"; fehler=1; fi
}

# (1) offline
fall offline
F=$S/offline
pruefe "offline: Ergebnis OK"                       "grep -q '^Ergebnis der Ersteinrichtung: OK' $F/boot/ERGEBNIS.txt"
pruefe "offline: Weg = ohne Internet"               "grep -q '^Installiert: ohne Internet' $F/boot/ERGEBNIS.txt"
pruefe "offline: kein DNS/kein apt-get update"      "! grep -qE '^getent|^apt-get.* update' $F/aufrufe"
pruefe "offline: kein apt-get install (nur dpkg)"   "! grep -qE '^apt-get.* install' $F/aufrufe"
pruefe "offline: dpkg -i mit python3-serial + Paket" "grep -E '^dpkg .* -i ' $F/aufrufe | grep -q 'python3-serial_3.5-2_all.deb.*akkuwerkzeug_9.9.9-1_all.deb'"
pruefe "offline: rpi-connect-lite entfernt"         "grep -qE '^apt-get .*purge -y rpi-connect-lite' $F/aufrufe"
pruefe "offline: rpi-connect maskiert (global)"     "grep -q '^systemctl --global mask rpi-connect.service' $F/aufrufe"
pruefe "offline: apt-daily maskiert"                "grep -q '^systemctl mask apt-daily.timer apt-daily-upgrade.timer' $F/aufrufe"
pruefe "offline: python3-serial als automatisch"    "grep -q '^apt-mark auto python3-serial' $F/aufrufe"
pruefe "offline: Abschaltung vor der Installation"  "[ \$(grep -n 'global mask' $F/aufrufe | cut -d: -f1) -lt \$(grep -n '^dpkg .* -i ' $F/aufrufe | cut -d: -f1) ]"
pruefe "offline: Zeitabgleich nicht angefaßt"       "! grep -q timesyncd $F/aufrufe"
pruefe "offline: SSH ohne Schalter unverändert"    "! grep -q '^systemctl enable --now ssh' $F/aufrufe"

# (1b) 0.9.3.1: internes Testabbild mit Schalterdatei → SSH an / internal test image with marker → SSH on
fall sshschalter
F=$S/sshschalter
pruefe "Schalterdatei: SSH eingeschaltet"           "grep -q '^systemctl enable --now ssh' $F/aufrufe && grep -q '^Ergebnis der Ersteinrichtung: OK' $F/boot/ERGEBNIS.txt"

# (2) dpkg scheitert → Internet / dpkg fails → internet
fall dpkgfehler
F=$S/dpkgfehler
pruefe "Rückfall: apt-get update + install"         "grep -q '^apt-get.* update' $F/aufrufe && grep -qE '^apt-get.* install -y --no-install-recommends' $F/aufrufe"
pruefe "Rückfall: Weg = Internet"                   "grep -q '^Installiert: über das Internet' $F/boot/ERGEBNIS.txt"

# (3) Prüfsumme falsch / bad checksum
fall summe
F=$S/summe
pruefe "Prüfsumme falsch: FEHLER, rc≠0"             "grep -q 'FEHLER – Prüfsumme' $F/boot/ERGEBNIS.txt && [ \$(cat $F/rc) != 0 ]"
pruefe "Prüfsumme falsch: nichts installiert"       "! grep -qE '^dpkg .* -i |^apt-get.* install' $F/aufrufe"

exit $fehler
