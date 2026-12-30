#!/bin/bash
# Alle Prüfungen der Pi-Stufe auf dem Mac (ohne Pi, ohne root, nie die echte Schnittstelle, Port nicht 8657).
# All Pi-stage checks on the Mac (no Pi, no root, never the real serial port, port not 8657).
set -u
cd "$(dirname "$0")/../.."
fehler=0
echo "== Syntax der Shell-Skripte"
for f in pi/deb/paket/usr/sbin/* pi/deb/paket/usr/bin/* pi/deb/paket/DEBIAN/preinst pi/deb/paket/DEBIAN/postinst pi/deb/paket/DEBIAN/prerm \
         pi/deb/paket/DEBIAN/postrm pi/deb/paket/usr/lib/akkuwerkzeug/pi-gemeinsam.sh pi/abbild/boot/erststart.sh \
         pi/abbild/abbild_bauen.sh pi/test/pruefen.sh pi/test/erststart_probe.sh "pi/karte/Auf Pi-Karte kopieren.command"; do
    if bash -n "$f"; then echo "ok   $f"; else echo "FEHL $f"; fehler=1; fi
done
if command -v shellcheck >/dev/null; then shellcheck -S warning pi/deb/paket/usr/sbin/* pi/abbild/boot/erststart.sh || fehler=1
else echo "(shellcheck nicht vorhanden – übersprungen)"; fi
echo "== Python"
python3 -m py_compile pi/deb/bauen.py pi/deb/paket/usr/lib/akkuwerkzeug/ram_abgleich.py pi/test/dienst_pi_probe.py \
    pi/deb/paket/usr/lib/akkuwerkzeug/aktualisieren \
    pi/abbild/pakete_holen.py pi/karte/ordner_bauen.py && echo "ok   py_compile" || fehler=1
echo "== Paket bauen"
python3 pi/deb/bauen.py || fehler=1
DEB=$(ls -t pi/deb/ausgabe/akkuwerkzeug_*_all.deb | head -n1)
ar t "$DEB"
echo "== Dienstprobe (ohne PySide6, Emulator)"
S=$(mktemp -d /private/tmp/akkuwerkzeug-pi-probe.XXXXXX)
venv/bin/python3 pi/test/dienst_pi_probe.py "$DEB" "$S" 18671 || fehler=1
echo "== Protokollort folgt dem Datenort (akkuwerkzeug-dienst --orte, Attrappen-Ordner)"
# 0.9.3.1: sd → SD wie bisher; usb eingehängt → Ablage; SD-Schonung/RAM-Puffer → RAM; usb fehlt → RAM bzw. SD
# 0.9.3.1: log location follows the data location (wrapper with dummy folders)
S3=$(mktemp -d /private/tmp/akkuwerkzeug-orte.XXXXXX)
orte() {   # $1=pi.conf-Inhalt $2=eingehängt 0/1 $3=RAM-Puffer-Marke 0/1 → Protokollordner
    printf '%b' "$1" > "$S3/pi.conf"; mkdir -p "$S3/ram"; rm -f "$S3/ram/ram-puffer-aktiv"
    [ "$3" = 1 ] && touch "$S3/ram/ram-puffer-aktiv"
    env -u AKKUWERKZEUG_PROTOKOLL_ORDNER -u XDG_DATA_HOME AKKUWERKZEUG_PI_CONF="$S3/pi.conf" AKKUWERKZEUG_BASIS="$S3/basis" \
        AKKUWERKZEUG_RAM="$S3/ram" AKKUWERKZEUG_TEST_EINGEHAENGT="$2" XDG_STATE_HOME="$S3/zustand" \
        sh pi/deb/paket/usr/bin/akkuwerkzeug-dienst --orte | sed -n 's/^protokoll=//p'
}
ort_pruefen() {   # $1=erwartet $2=Beschreibung $3..=orte-Argumente
    e=$1; b=$2; shift 2; w=$(orte "$@")
    if [ "$w" = "$e" ]; then echo "ok   $b"; else echo "FEHL $b: $w statt $e"; fehler=1; fi
}
ort_pruefen "$S3/zustand/pyalc7t" "Protokoll auf der SD-Karte (alles aus)" 'ABLAGE=sd\nSD_SCHONEN=aus\n' 0 0
ort_pruefen "$S3/basis/ablage/protokoll" "Protokoll auf dem USB-Laufwerk" 'ABLAGE=usb\nSD_SCHONEN=an\n' 1 1
ort_pruefen "$S3/ram/protokoll" "USB fehlt, SD-Schonung an → RAM" 'ABLAGE=usb\nSD_SCHONEN=an\n' 0 1
ort_pruefen "$S3/ram/protokoll" "SD-Schonung ohne Ablage → RAM" 'ABLAGE=sd\nSD_SCHONEN=an\n' 0 1
ort_pruefen "$S3/ram/protokoll" "Netzlaufwerk (RAM-Puffer) → RAM" 'ABLAGE=smb\nSD_SCHONEN=aus\n' 1 1
mkdir -p "$S3/basis/ablage/protokoll"; chmod 555 "$S3/basis/ablage/protokoll"
ort_pruefen "$S3/zustand/pyalc7t" "USB-Ablage nicht beschreibbar → SD wie bisher" 'ABLAGE=usb\n' 1 0
chmod 755 "$S3/basis/ablage/protokoll" 2>/dev/null
w=$(AKKUWERKZEUG_PROTOKOLL_ORDNER=/vorgabe AKKUWERKZEUG_PI_CONF="$S3/pi.conf" AKKUWERKZEUG_BASIS="$S3/basis" \
    AKKUWERKZEUG_RAM="$S3/ram" AKKUWERKZEUG_TEST_EINGEHAENGT=1 sh pi/deb/paket/usr/bin/akkuwerkzeug-dienst --orte | sed -n 's/^protokoll=//p')
[ "$w" = /vorgabe ] && echo "ok   von außen gesetzter Protokollort hat Vorrang" || { echo "FEHL Vorrang: $w"; fehler=1; }
rm -rf "$S3"
echo "== Datenort USB/smb/nfs: Abgleich SD/Ablage, Notablage, Rückweg sd (ram_abgleich.py, Attrappen-Ordner)"
# 0.9.3.1: USB-Ablage ohne RAM-Puffer arbeitet auf dem USB-Laufwerk; neuerer Stand gewinnt, älterer wird weggelegt.
# 0.9.3.1: USB storage without RAM buffer works on the USB drive; newer state wins, older one is put aside.
S4=$(mktemp -d /private/tmp/akkuwerkzeug-datenort.XXXXXX)
mkdir -p "$S4/bin"; printf '#!/bin/sh\nexit 0\n' > "$S4/bin/logger"; chmod +x "$S4/bin/logger"   # Mac-Protokoll schonen
RA=pi/deb/paket/usr/lib/akkuwerkzeug/ram_abgleich.py
WR=pi/deb/paket/usr/bin/akkuwerkzeug-dienst
B="$S4/basis"; SI="$S4/basis-ablagesicherung"
db() {   # $1=Datenordner $2=jüngster Logbucheintrag → Datenbank wie im Programm (nur die nötigen Tabellen)
    mkdir -p "$1/pyalc7t"; python3 - "$1/pyalc7t/akkus.sqlite" "$2" <<'EOP'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
c.executescript("CREATE TABLE IF NOT EXISTS logbuch(id INTEGER PRIMARY KEY, nummer TEXT, zeit TEXT, kanal INTEGER,"
                " art TEXT, text TEXT); CREATE TABLE IF NOT EXISTS vorgaenge(id INTEGER PRIMARY KEY, nummer TEXT,"
                " start TEXT, ende TEXT); CREATE TABLE IF NOT EXISTS papierkorb(id INTEGER PRIMARY KEY, zeit TEXT);")
c.execute("INSERT INTO logbuch(nummer, zeit, text) VALUES('A1', ?, 'Probe')", (sys.argv[2],))
c.commit(); c.close()
EOP
}
juengster() {   # $1=Datenordner → jüngster Logbucheintrag
    python3 -c 'import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute("SELECT max(zeit) FROM logbuch").fetchone()[0])' \
        "$1/pyalc7t/akkus.sqlite" 2>/dev/null
}
ra() {   # $1=eingehängt 0/1 $2..=Aufruf von ram_abgleich.py
    e=$1; shift
    env PATH="$S4/bin:$PATH" AKKUWERKZEUG_PI_CONF="$S4/pi.conf" AKKUWERKZEUG_BASIS="$B" AKKUWERKZEUG_RAM="$S4/ram" \
        AKKUWERKZEUG_ABLAGESICHERUNG="$SI" AKKUWERKZEUG_TEST_EINGEHAENGT="$e" python3 "$RA" "$@" >>"$S4/ausgabe.txt" 2>&1
}
daten_ort() {   # $1=eingehängt 0/1 → daten= des Wrappers (ohne RAM-Puffer)
    env -u XDG_DATA_HOME -u AKKUWERKZEUG_PROTOKOLL_ORDNER PATH="$S4/bin:$PATH" AKKUWERKZEUG_PI_CONF="$S4/pi.conf" \
        AKKUWERKZEUG_BASIS="$B" AKKUWERKZEUG_RAM="$S4/ram" AKKUWERKZEUG_TEST_EINGEHAENGT="$1" XDG_STATE_HOME="$S4/zustand" \
        dash "$WR" --orte 2>/dev/null | sed -n 's/^daten=//p'
}
neu() { rm -rf "$B" "$SI" "$S4/ram"; mkdir -p "$B/ablage" "$S4/ram"; printf 'ABLAGE=usb\nRAM_PUFFER=aus\n' > "$S4/pi.conf"; }
ok() { if eval "$1"; then echo "ok   $2"; else echo "FEHL $2"; fehler=1; fi; }
MK="$B/ablage/.akkuwerkzeug-uebergang-0.9.3.1"
# Fall 1: USB neuer (z. B. RAM-Puffer hat dorthin gesichert) / USB newer
neu; db "$B/daten" "2026-12-01 10:00:00"; db "$B/ablage/daten" "2026-12-20 10:00:00"
ra 1 vorbereiten; ok '[ $? = 0 ] && [ -f "$MK" ]' "USB neuer: Abgleich mit Merker"
ok '[ "$(juengster "$B/ablage/daten")" = "2026-12-20 10:00:00" ] && [ ! -e "$B/daten" ]' "USB neuer: USB bleibt, SD-Stand nicht mehr aktiv"
ok '[ "$(juengster "$(ls -d "$SI"/*-sd-daten | head -n1)")" = "2026-12-01 10:00:00" ]' "USB neuer: SD-Stand mit Zeitstempel weggelegt (nicht gelöscht)"
ok '[ "$(daten_ort 1)" = "$B/ablage/daten" ]' "Dienst arbeitet auf dem USB-Laufwerk (ohne RAM-Puffer)"
# Fall 2: SD neuer (alter Fehler: Dienst lief auf der SD-Karte) / SD newer (old bug)
neu; db "$B/daten" "2026-12-20 10:00:00"; db "$B/ablage/daten" "2026-12-01 10:00:00"
aus=$(env PATH="$S4/bin:$PATH" AKKUWERKZEUG_PI_CONF="$S4/pi.conf" AKKUWERKZEUG_BASIS="$B" AKKUWERKZEUG_RAM="$S4/ram" \
      AKKUWERKZEUG_TEST_EINGEHAENGT=1 dash "$WR" 2>&1); rc=$?
ok '[ "$rc" = 1 ] && echo "$aus" | grep -q "noch nicht gemacht"' "Ohne Abgleich-Merker startet der Dienst nicht auf USB (Sicherheitsnetz)"
ra 1 vorbereiten; ok '[ $? = 0 ] && [ -f "$MK" ]' "SD neuer: Abgleich mit Merker"
ok '[ "$(juengster "$B/ablage/daten")" = "2026-12-20 10:00:00" ]' "SD neuer: neuerer SD-Stand ist jetzt auf dem USB-Laufwerk"
ok '[ "$(juengster "$(ls -d "$B"/ablage/ablagesicherung/*-usb-daten | head -n1)")" = "2026-12-01 10:00:00" ]' "SD neuer: alter USB-Stand weggelegt"
ok '[ "$(juengster "$(ls -d "$SI"/*-sd-daten | head -n1)")" = "2026-12-20 10:00:00" ] && [ -s "$SI/Protokoll.txt" ]' "SD neuer: SD-Stand weggelegt, Protokoll geschrieben"
db "$B/daten" "2026-12-28 10:00:00"; ra 1 vorbereiten
ok '[ "$(juengster "$B/ablage/daten")" = "2026-12-20 10:00:00" ]' "Abgleich nur einmal (Merker)"
rm -rf "$B/daten"
# Gleichstand im Inhalt: Änderungszeit inkl. -wal entscheidet / tie in content: modification time incl. -wal decides
neu; db "$B/daten" "2026-12-20 10:00:00"; db "$B/ablage/daten" "2026-12-20 10:00:00"
touch -t 202612010000 "$B/daten/pyalc7t/akkus.sqlite" "$B/ablage/daten/pyalc7t/akkus.sqlite"
touch -t 202612250000 "$B/daten/pyalc7t/akkus.sqlite-wal"
ra 1 vorbereiten
ok '[ -n "$(ls -d "$B"/ablage/ablagesicherung/*-usb-daten 2>/dev/null)" ]' "Gleicher Inhalt, SD-Datenbank (-wal) jünger → SD gewinnt"
# Fall 3: USB fehlt → Notablage, deutlich gemeldet; Rückkehr: neuerer Stand gewinnt / USB missing → fallback
neu; db "$B/ablage/daten" "2026-12-10 10:00:00"; ra 1 vorbereiten; : > "$S4/ausgabe.txt"
ra 0 vorbereiten; ok '[ $? = 0 ] && grep -q "WARNUNG: Ablage" "$S4/ausgabe.txt"' "USB fehlt: Warnung im Protokoll"
ok '[ "$(daten_ort 0)" = "$B/notablage" ]' "USB fehlt: Dienst arbeitet in der Notablage (nicht still auf den SD-Daten)"
db "$B/notablage" "2026-12-15 10:00:00"
ra 1 vorbereiten
ok '[ "$(juengster "$B/ablage/daten")" = "2026-12-15 10:00:00" ] && [ ! -e "$B/notablage" ]' "USB zurück: neuere Notablage übernommen"
ok '[ -n "$(ls -d "$B"/ablage/ablagesicherung/*-daten-vor-notablage 2>/dev/null)" ] && [ -n "$(ls -d "$SI"/*-notablage 2>/dev/null)" ]' "USB zurück: beide Vorstände weggelegt"
# Fall 4: Rückweg „netzablage sd“ / way back to SD
neu; db "$B/ablage/daten" "2026-12-20 10:00:00"; : > "$MK"; db "$B/daten" "2026-12-01 10:00:00"
ra 1 rueckweg; ok '[ $? = 0 ] && [ "$(juengster "$B/daten")" = "2026-12-20 10:00:00" ]' "Rückweg: USB neuer → zurückkopiert"
ok '[ "$(juengster "$(ls -d "$SI"/*-sd-daten-vor-rueckweg | head -n1)")" = "2026-12-01 10:00:00" ]' "Rückweg: SD-Stand vorher weggelegt"
neu; db "$B/ablage/daten" "2026-12-01 10:00:00"; : > "$MK"; db "$B/daten" "2026-12-20 10:00:00"
ra 1 rueckweg; rc=$?
ok '[ "$rc" = 3 ] && [ "$(juengster "$B/daten")" = "2026-12-20 10:00:00" ] && [ -z "$(ls -d "$SI"/*-sd-daten* 2>/dev/null)" ]' "Rückweg: SD neuer → Abbruch (3), nichts verändert"
ra 1 rueckweg --trotzdem
ok '[ $? = 0 ] && [ "$(juengster "$B/daten")" = "2026-12-01 10:00:00" ] && [ -n "$(ls -d "$SI"/*-sd-daten-vor-rueckweg)" ]' "Rückweg --trotzdem: überschreibt, SD-Stand gesichert"
ra 0 rueckweg; ok '[ $? = 4 ]' "Rückweg: Ablage nicht eingehängt → Abbruch (4)"
# Fall 5 (0.9.3.1): smb/nfs ohne RAM-Puffer (Daten > 25 % RAM) – bisher arbeitete der Dienst auf der veralteten
# SD-Karte; jetzt direkt auf dem Netzlaufwerk mit Warnung, Übergang wie bei USB.
# Case 5: smb/nfs without RAM buffer – formerly the service worked on the stale SD card; now directly on the share.
neu_netz() { neu; printf 'ABLAGE=%s\nRAM_PUFFER=an\n' "${1:-smb}" > "$S4/pi.conf"; }
orte_netz() {   # $1=eingehängt 0/1 → ganze --orte-Ausgabe samt Warnungen (ohne RAM-Puffer-Marke)
    env -u XDG_DATA_HOME -u AKKUWERKZEUG_PROTOKOLL_ORDNER PATH="$S4/bin:$PATH" AKKUWERKZEUG_PI_CONF="$S4/pi.conf" \
        AKKUWERKZEUG_BASIS="$B" AKKUWERKZEUG_RAM="$S4/ram" AKKUWERKZEUG_TEST_EINGEHAENGT="$1" XDG_STATE_HOME="$S4/zustand" \
        dash "$WR" --orte 2>&1
}
neu_netz smb; db "$B/daten" "2026-12-20 10:00:00"; db "$B/ablage/daten" "2026-12-01 10:00:00"
aus=$(orte_netz 1)
ok 'echo "$aus" | grep -q "noch nicht gemacht"' "smb ohne RAM-Puffer, ohne Abgleich-Merker: Sicherheitsnetz greift"
: > "$S4/ausgabe.txt"; ra 1 vorbereiten
ok '[ $? = 0 ] && [ -f "$MK" ] && grep -q "Netzlaufwerk (smb)" "$S4/ausgabe.txt"' "smb: Übergang beim ersten Start mit Merker"
ok '[ "$(juengster "$B/ablage/daten")" = "2026-12-20 10:00:00" ] && [ ! -e "$B/daten" ]' "smb: neuerer SD-Stand auf das Netzlaufwerk, SD nicht mehr aktiv"
ok '[ "$(juengster "$(ls -d "$B"/ablage/ablagesicherung/*-netz-daten | head -n1)")" = "2026-12-01 10:00:00" ]' "smb: alter Netz-Stand weggelegt (nicht gelöscht)"
ok '[ "$(juengster "$(ls -d "$SI"/*-sd-daten | head -n1)")" = "2026-12-20 10:00:00" ]' "smb: SD-Stand weggelegt (nicht gelöscht)"
aus=$(orte_netz 1)
ok 'echo "$aus" | grep -q "^daten=$B/ablage/daten$"' "smb ohne RAM-Puffer: Dienst arbeitet direkt auf dem Netzlaufwerk"
ok 'echo "$aus" | grep -q "WARNUNG: Daten zu groß für den RAM-Puffer" && echo "$aus" | grep -q "^hinweis=direkt"' "smb direkt: deutliche Warnung (hängendes Netzlaufwerk)"
ok 'echo "$aus" | grep -q "^protokoll=$B/ablage/protokoll$"' "smb direkt: Protokoll auf dem Netzlaufwerk"
aus=$(orte_netz 0)
ok 'echo "$aus" | grep -q "^daten=$B/notablage$" && echo "$aus" | grep -q "WARNUNG: Netzlaufwerk (smb)"' "smb fehlt: Notablage mit Warnung (nicht still auf der SD-Karte)"
touch "$S4/ram/ram-puffer-aktiv"
ok '[ "$(daten_ort 1)" = "$S4/ram/daten" ]' "smb mit RAM-Puffer: unverändert im RAM"
rm -f "$S4/ram/ram-puffer-aktiv"
# holen bei zu großen Daten: Warnung nennt das Netzlaufwerk, Marke weg / holen with too much data
touch "$S4/ram/ram-puffer-aktiv"; : > "$S4/ausgabe.txt"
env PATH="$S4/bin:$PATH" AKKUWERKZEUG_PI_CONF="$S4/pi.conf" AKKUWERKZEUG_BASIS="$B" AKKUWERKZEUG_RAM="$S4/ram" \
    AKKUWERKZEUG_TEST_EINGEHAENGT=1 python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import ram_abgleich as r; r.RAM_ANTEIL = 0; sys.exit(r.holen())' \
    "$(dirname "$RA")" >>"$S4/ausgabe.txt" 2>&1
ok '[ $? = 0 ] && [ ! -e "$S4/ram/ram-puffer-aktiv" ] && grep -q "DIREKT auf dem Netzlaufwerk" "$S4/ausgabe.txt"' "holen: zu groß → Puffer aus, Warnung „direkt auf dem Netzlaufwerk“"
# Rückkehr aus der Notablage auch bei nfs; Übergang bei leerer SD / return from fallback folder with nfs
neu_netz nfs; db "$B/ablage/daten" "2026-12-10 10:00:00"; ra 1 vorbereiten
ok '[ -f "$MK" ] && [ "$(juengster "$B/ablage/daten")" = "2026-12-10 10:00:00" ]' "nfs, SD leer: Netz-Stand bleibt, Merker gesetzt"
db "$B/notablage" "2026-12-15 10:00:00"; ra 1 vorbereiten
ok '[ "$(juengster "$B/ablage/daten")" = "2026-12-15 10:00:00" ] && [ ! -e "$B/notablage" ]' "nfs zurück: neuere Notablage übernommen"
# Statusausgabe von „netzablage pruefen“ (ablage_betrieb aus pi-gemeinsam.sh) / status output
betrieb() { AKKUWERKZEUG_PI_CONF="$S4/pi.conf" dash -c '. "$1"; ablage_betrieb "$2" "$3" "$4"' x \
    pi/deb/paket/usr/lib/akkuwerkzeug/pi-gemeinsam.sh "$@"; }
ok 'betrieb smb "$B" "$S4/ram" | grep -q "WARNUNG: Dienst arbeitet DIREKT auf dem Netzlaufwerk"' "pruefen: Warnung bei smb ohne RAM-Puffer"
touch "$S4/ram/ram-puffer-aktiv"
ok 'betrieb nfs "$B" "$S4/ram" | grep -q "RAM-Puffer aktiv" && ! betrieb nfs "$B" "$S4/ram" | grep -q DIREKT' "pruefen: RAM-Puffer ohne Direkt-Warnung"
rm -f "$S4/ram/ram-puffer-aktiv" "$MK"; mkdir -p "$B/notablage"; : > "$B/notablage/x"
ok 'betrieb usb "$B" "$S4/ram" | grep -q "Notablage" && betrieb usb "$B" "$S4/ram" | grep -q "noch nicht gemacht"' "pruefen: Notablage und offener Abgleich gemeldet"
ok '[ -z "$(betrieb sd "$B" "$S4/ram")" ]' "pruefen: bei sd keine Betriebsmeldung"
grep -q 'ram_abgleich.py uebergang "$1"' pi/deb/paket/usr/sbin/akkuwerkzeug-netzablage && grep -q 'daten_hinueber smb' pi/deb/paket/usr/sbin/akkuwerkzeug-netzablage \
    && grep -q 'daten_hinueber nfs' pi/deb/paket/usr/sbin/akkuwerkzeug-netzablage && grep -q 'ablage_betrieb' pi/deb/paket/usr/sbin/akkuwerkzeug-netzablage \
    && echo "ok   netzablage smb/nfs: Abgleich beim Einrichten, Betriebsart in pruefen" || { echo "FEHL netzablage smb/nfs"; fehler=1; }
grep -q 'AKKUWERKZEUG_DB_NETZLAUFWERK=1' "$WR" && echo "ok   Wrapper meldet der Datenbank das Netzlaufwerk" || { echo "FEHL AKKUWERKZEUG_DB_NETZLAUFWERK"; fehler=1; }
grep -q '"$rc" = 3 ] && \[ -t 0 \]' pi/deb/paket/usr/sbin/akkuwerkzeug-netzablage && grep -q 'rueckweg --trotzdem' pi/deb/paket/usr/sbin/akkuwerkzeug-netzablage \
    && echo "ok   netzablage sd: Rückfrage interaktiv bzw. --trotzdem" || { echo "FEHL netzablage sd ohne Rückfrage"; fehler=1; }
grep -q '^ExecStartPre=+/usr/bin/python3 /usr/lib/akkuwerkzeug/ram_abgleich.py vorbereiten$' pi/deb/paket/usr/lib/systemd/system/akkuwerkzeug.service \
    && echo "ok   Dienst-Einheit ruft den Abgleich vor dem Start" || { echo "FEHL ExecStartPre vorbereiten fehlt"; fehler=1; }
for f in "$WR" pi/deb/paket/usr/lib/akkuwerkzeug/pi-gemeinsam.sh; do
    if command -v dash >/dev/null; then dash -n "$f" && echo "ok   POSIX (dash) $f" || { echo "FEHL dash $f"; fehler=1; }; fi
done
[ "$fehler" = 0 ] || sed 's/^/     | /' "$S4/ausgabe.txt"
rm -rf "$S4"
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
IMG=${ABBILD:-$(cd "$(dirname "$0")/.." && pwd)/abbild/arbeit/akkuwerkzeug-0.9-test.img}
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
