#!/bin/bash
# Mathias Akku-Werkzeug – „Auf Pi-Karte kopieren“ (Mac, Weg A). Doppelklick im Finder; ohne Python, ohne root.
# Mathias Akku-Werkzeug – "copy to Pi card" (Mac, way A). Double-click in Finder; no Python, no root.
#
# Vorher: Karte mit dem offiziellen Raspberry Pi Imager schreiben (Raspberry Pi OS Lite 64 Bit, Anpassungen mit
# Benutzer und Kennwort empfohlen), Karte wieder einstecken → Laufwerk „bootfs“ erscheint.
# Before: write the card with the official Raspberry Pi Imager, re-insert it → drive "bootfs" appears.
#
# Was der Starter tut / what the starter does:
#   1. „bootfs“ suchen (oder Pfad als erstes Argument), prüfen: cmdline.txt + config.txt, cloud-init-Fassung
#      (user-data oder meta-data, kein firstrun.sh), genug Platz.
#   2. Ordner akkuwerkzeug/ auf die Karte kopieren (ohne macOS-Zusatzdateien), Prüfsummen (SHA256SUMS) prüfen.
#   3. user-data: Imager-Anpassung bleibt erhalten (Sicherung user-data.vor-akkuwerkzeug); eingefügt wird nur der
#      Aufruf von erststart.sh in „runcmd“ (und hostname: akkuwerkzeug, falls keiner gesetzt ist). Ohne Anpassung
#      wird akkuwerkzeug/user-data.akkuwerkzeug genommen, mit deutlicher Warnung. Schon eingetragen → nichts doppelt.
#   4. Karte auswerfen (nur unter /Volumes, nicht mit AKKU_NICHT_AUSWERFEN=1).
#   1. find "bootfs" (or path as first argument), check it, enough space. 2. copy akkuwerkzeug/, verify SHA256SUMS.
#   3. user-data: keep the Imager customisation (backup user-data.vor-akkuwerkzeug), only add the erststart.sh call
#      to "runcmd" (and hostname if none). Without customisation use user-data.akkuwerkzeug with a clear warning.
#   4. eject the card (only below /Volumes, not with AKKU_NICHT_AUSWERFEN=1).
#
# Aufruf / usage:  „Auf Pi-Karte kopieren.command“ [BOOTFS-PFAD]
# Rückgabe / exit code: 0 = fertig (auch mit Warnung), 1 = Fehler, nichts oder nur akkuwerkzeug/ geändert.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

set -u
HIER=$(cd "$(dirname "$0")" && pwd)
QUELLE=$HIER/akkuwerkzeug
AUFRUF='[ bash, /boot/firmware/akkuwerkzeug/erststart.sh ]'

ende() {
    echo
    if [ -t 0 ]; then read -r -p "Eingabetaste schließt / press Return to close … " _; fi
    exit "$1"
}
fehler() {   # $1 = deutsch, $2 = english
    echo
    echo "FEHLER: $1"
    echo "ERROR:  $2"
    ende 1
}
ist_bootfs() { [ -f "$1/cmdline.txt" ] && [ -f "$1/config.txt" ]; }

echo "Mathias Akku-Werkzeug – Auf Pi-Karte kopieren / copy to Pi card"
echo "================================================================"
[ -f "$QUELLE/SHA256SUMS" ] && [ -f "$QUELLE/erststart.sh" ] || \
    fehler "Der Ordner „akkuwerkzeug“ fehlt neben diesem Starter. Das Zip bitte ganz auspacken." \
           "The folder \"akkuwerkzeug\" is missing next to this starter. Please unpack the whole zip."

# 1. Karte finden / find the card ------------------------------------------------------------------------------------
if [ $# -ge 1 ]; then
    ZIEL=${1%/}
else
    ZIEL=""; anzahl=0
    for v in /Volumes/*; do
        if ist_bootfs "$v"; then ZIEL=$v; anzahl=$((anzahl + 1)); fi
    done
    [ "$anzahl" -gt 1 ] && fehler "Mehrere Pi-Karten (bootfs) gefunden. Bitte nur eine Karte einstecken." \
                                  "Several Pi cards (bootfs) found. Please insert only one card."
    [ "$anzahl" -eq 0 ] && fehler "Keine Pi-Karte (Laufwerk „bootfs“) gefunden. Karte nach dem Schreiben mit dem Imager wieder einstecken." \
                                  "No Pi card (drive \"bootfs\") found. Re-insert the card after writing it with the Imager."
fi
ist_bootfs "$ZIEL" || fehler "$ZIEL ist keine Pi-Karte (cmdline.txt/config.txt fehlen)." \
                             "$ZIEL is not a Pi card (cmdline.txt/config.txt missing)."
echo "Karte / card: $ZIEL"
if [ -f "$ZIEL/firstrun.sh" ] || { [ ! -f "$ZIEL/user-data" ] && [ ! -f "$ZIEL/meta-data" ]; }; then
    fehler "Auf der Karte ist eine ältere Fassung von Raspberry Pi OS (ohne cloud-init). Bitte im Imager das aktuelle „Raspberry Pi OS Lite (64-bit)“ wählen und neu schreiben." \
           "The card holds an older Raspberry Pi OS (without cloud-init). Please choose the current \"Raspberry Pi OS Lite (64-bit)\" in the Imager and write again."
fi

# Platz: Ordnergröße + 1 MB Reserve; ein schon vorhandener akkuwerkzeug/-Ordner wird ersetzt
# space: folder size + 1 MB reserve; an existing akkuwerkzeug/ folder is replaced
noetig=$(( $(du -sk "$QUELLE" | cut -f1) + 1024 ))
frei=$(df -k "$ZIEL" | awk 'NR==2{print $4}')
alt=0; [ -d "$ZIEL/akkuwerkzeug" ] && alt=$(du -sk "$ZIEL/akkuwerkzeug" | cut -f1)
[ $((frei + alt)) -ge "$noetig" ] || \
    fehler "Zu wenig Platz auf der Karte: nötig $noetig KB, frei $((frei + alt)) KB." \
           "Not enough space on the card: needed $noetig KB, free $((frei + alt)) KB."

# 2. Kopieren und prüfen / copy and verify -----------------------------------------------------------------------------
echo "Kopiere / copying akkuwerkzeug/ ($noetig KB) …"
rm -rf "$ZIEL/akkuwerkzeug"
cp -R -X "$QUELLE" "$ZIEL/akkuwerkzeug" || fehler "Kopieren ging nicht." "Copying failed."
find "$ZIEL/akkuwerkzeug" -name '._*' -delete 2>/dev/null
sync
if ( cd "$ZIEL/akkuwerkzeug" && shasum -a 256 -c SHA256SUMS > /dev/null 2>&1 ); then
    echo "Prüfsummen OK / checksums OK"
else
    fehler "Prüfsummen auf der Karte falsch. Karte neu schreiben oder andere Karte nehmen." \
           "Checksums on the card are wrong. Write the card again or use another card."
fi

# 3. user-data ------------------------------------------------------------------------------------------------------------
UD=$ZIEL/user-data
WARNUNG=""
sichern() { [ -f "$UD" ] && [ ! -f "$ZIEL/user-data.vor-akkuwerkzeug" ] && cp -X "$UD" "$ZIEL/user-data.vor-akkuwerkzeug"; true; }
if [ -f "$UD" ] && grep -q 'akkuwerkzeug/erststart.sh' "$UD"; then
    echo "user-data: Akku-Werkzeug ist schon eingetragen / already entered"
elif [ ! -f "$UD" ] || ! grep -v '^[[:space:]]*#' "$UD" | grep -q '[^[:space:]]'; then
    # Nur die Vorlage aus dem Abbild (nur Kommentare): keine Imager-Anpassung / template only: no customisation
    sichern
    cp -X "$QUELLE/user-data.akkuwerkzeug" "$UD" || fehler "user-data ließ sich nicht schreiben." "Could not write user-data."
    WARNUNG="keine"
    echo "user-data: keine Imager-Anpassung gefunden, Vorgabe des Akku-Werkzeugs eingesetzt"
    echo "           no Imager customisation found, Akku-Werkzeug default used"
else
    if grep -q '^runcmd:' "$UD" && ! grep -qE '^runcmd:[[:space:]]*(#.*)?$' "$UD"; then
        fehler "user-data hat „runcmd“ in einer Form, die der Starter nicht zusammenführen kann. Bitte von Hand ergänzen (Einrichtungshandbuch, Abschnitt „Von Hand“)." \
               "user-data has \"runcmd\" in a form the starter cannot merge. Please add it by hand (setup manual, section \"By hand\")."
    fi
    sichern
    HN=0; grep -q '^hostname:' "$UD" || HN=1
    NEU=$(mktemp "${TMPDIR:-/tmp}/akku-user-data.XXXXXX")
    awk -v aufruf="$AUFRUF" -v hn="$HN" '
        { sub(/\r$/, ""); z[++n] = $0 }
        END {
            start = 0
            for (i = 1; i <= n; i++) if (z[i] ~ /^runcmd:[ \t]*(#.*)?$/) { start = i; break }
            if (start) {
                # Ende des runcmd-Blocks: erste Zeile ab Spalte 1, die kein Listeneintrag/Kommentar ist
                # end of the runcmd block: first line at column 1 that is no list item/comment
                ende = n + 1
                for (j = start + 1; j <= n; j++) {
                    if (z[j] ~ /^[ \t]*$/ || z[j] ~ /^[ \t]/ || z[j] ~ /^-/ || z[j] ~ /^#/) continue
                    ende = j; break
                }
                einzug = "  "
                for (j = start + 1; j < ende; j++) if (z[j] ~ /^[ \t]*-/) { match(z[j], /^[ \t]*/); einzug = substr(z[j], 1, RLENGTH); break }
                letzte = start
                for (j = start + 1; j < ende; j++) if (z[j] !~ /^[ \t]*$/ && z[j] !~ /^[ \t]*#/) letzte = j
                for (i = 1; i <= n; i++) { print z[i]; if (i == letzte) print einzug "- " aufruf }
            } else {
                for (i = 1; i <= n; i++) print z[i]
                print ""
                print "# Mathias Akku-Werkzeug: Ersteinrichtung / first-boot setup"
                print "runcmd:"
                print "  - " aufruf
            }
            if (hn == "1") { print ""; print "hostname: akkuwerkzeug"; print "manage_etc_hosts: true" }
        }' "$UD" > "$NEU" || fehler "user-data ließ sich nicht zusammenführen." "Could not merge user-data."
    grep -q 'akkuwerkzeug/erststart.sh' "$NEU" && cp "$NEU" "$UD" || \
        fehler "user-data ließ sich nicht schreiben." "Could not write user-data."
    rm -f "$NEU"
    echo "user-data: Imager-Anpassung übernommen, Aufruf von erststart.sh ergänzt (Sicherung: user-data.vor-akkuwerkzeug)"
    echo "           Imager customisation kept, erststart.sh call added (backup: user-data.vor-akkuwerkzeug)"
fi
rm -f "$ZIEL/._user-data" "$ZIEL/._user-data.vor-akkuwerkzeug" 2>/dev/null
sync
# Rechnername für die Adresse im Browser / host name for the browser address
NAME=$(sed -n 's/^hostname:[[:space:]]*//p' "$UD" | head -n1 | tr -d "\r\"' ")
NAME=${NAME:-akkuwerkzeug}

# 4. Fertig / done ----------------------------------------------------------------------------------------------------------
echo
echo "FERTIG: Die Karte ist vorbereitet. / DONE: the card is prepared."
if [ -n "$WARNUNG" ]; then
    echo
    echo "WARNUNG: Ohne Imager-Anpassung legt der Pi keinen Benutzer an. Raspberry Pi OS fragt beim ersten Start am"
    echo "         Bildschirm danach (Bildschirm und Tastatur nötig). Empfohlen: Karte im Imager mit Anpassungen"
    echo "         (mindestens Benutzer und Kennwort) neu schreiben und diesen Starter noch einmal ausführen."
    echo "WARNING: without Imager customisation the Pi creates no user. Raspberry Pi OS asks for one on screen at first"
    echo "         boot (screen and keyboard needed). Recommended: write the card again in the Imager with customisation"
    echo "         (at least user and password) and run this starter again."
fi
case $ZIEL in
    /Volumes/*)
        if [ -z "${AKKU_NICHT_AUSWERFEN:-}" ]; then
            if diskutil eject "$ZIEL" > /dev/null 2>&1; then
                echo "Karte ausgeworfen – jetzt in den Pi stecken. / Card ejected – now insert it into the Pi."
            else
                echo "Bitte die Karte im Finder auswerfen. / Please eject the card in Finder."
            fi
        fi ;;
esac
echo "Dann: LAN-Kabel, Strom, fünf bis zehn Minuten warten, im Browser http://$NAME.local:8657/ öffnen."
echo "Then: LAN cable, power, wait five to ten minutes, open http://$NAME.local:8657/ in the browser."
ende 0
