#!/bin/sh
# Logiktest gegen einen lokal gestarteten Desktop-Dienst mit Emulatoren (eigenes HOME im Scratch, freier Port).
# logic test against a locally started desktop service with emulators (own scratch HOME, free port).
# Aufruf / usage: test/api_test.sh <scratch-ordner>
set -e
cd "$(dirname "$0")/.."
SCRATCH="${1:?Scratch-Ordner angeben / give a scratch folder}"
case "$SCRATCH" in /private/tmp/*|/tmp/*) ;; *) echo "Nur unter /tmp bzw. /private/tmp"; exit 1;; esac
rm -rf "$SCRATCH/home" && mkdir -p "$SCRATCH/home"
PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
( cd .. && HOME="$SCRATCH/home" QT_QPA_PLATFORM=offscreen venv/bin/python3 android/test/dienst_testlauf.py "$PORT" 200 \
   > "$SCRATCH/dienst.log" 2>&1 ) &
DPID=$!
for i in $(seq 1 30); do grep -q BEREIT "$SCRATCH/dienst.log" 2>/dev/null && break; sleep 1; done
rm -rf build/kerntest && mkdir -p build/kerntest
javac --release 11 -d build/kerntest $(find src/de/herbers/akkuwerkzeug/kern test/java -name '*.java')
set +e
java -cp build/kerntest de.herbers.akkuwerkzeug.kern.ApiTest "127.0.0.1:$PORT" test/dm_matrizen.txt testtoken-android-0123
RC=$?
kill $DPID 2>/dev/null
pkill -f "dienst_testlauf.py $PORT" 2>/dev/null
exit $RC
