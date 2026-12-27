#!/bin/sh
# Kern-Tests am Mac (ohne Android) / core tests on the Mac (no Android)
# DE: Übersetzt die Kern-Klassen und die Tests mit javac und prüft die DataMatrix-Erkennung an test/dm_matrizen.txt.
# EN: compiles the core classes and the tests with javac and checks the DataMatrix decoding against test/dm_matrizen.txt.
set -e
cd "$(dirname "$0")/.."
rm -rf build/kerntest && mkdir -p build/kerntest
javac --release 11 -d build/kerntest $(find src/de/herbers/akkuwerkzeug/kern test/java -name '*.java')
java -cp build/kerntest de.herbers.akkuwerkzeug.kern.KernTest test/dm_matrizen.txt
