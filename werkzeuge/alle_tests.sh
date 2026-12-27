#!/bin/zsh
# Gesamttest: alle tests/test_*.py offscreen, je Modul ein eigenes frisches HOME im Scratch-Ordner.
# Full test run: every tests/test_*.py offscreen, each module with its own fresh HOME in a scratch folder.
# Aufruf / usage: werkzeuge/alle_tests.sh <Scratch-Ordner unter /private/tmp oder /tmp>
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
P=${0:A:h:h}
S=${1:?Scratch-Ordner angeben / give a scratch folder}
case $S in /private/tmp/*|/tmp/*|/private/var/folders/*|/var/folders/*) ;; *) echo "nur Scratch / scratch only"; exit 2;; esac
cd $P || exit 2
ok=0; bad=()
for f in tests/test_*.py; do
  m=${f:t:r}
  H=$S/home_$m; rm -rf $H; mkdir -p $H
  if HOME=$H QT_QPA_PLATFORM=offscreen venv/bin/python3 -m unittest $f > $S/log_$m.txt 2>&1; then ok=$((ok+1)); else bad+=$m; fi
  tail -1 $S/log_$m.txt | tr -d '\n'; echo "  $m"
done
# Mac-App 0.9.2: Java-Kern der Android-App (javac, ohne Android) gehört dazu / Java core of the Android app included
if command -v javac >/dev/null 2>&1; then
  if sh android/test/kern_test.sh > $S/log_kern_test.txt 2>&1; then ok=$((ok+1)); else bad+=kern_test; fi
  tail -1 $S/log_kern_test.txt | tr -d '\n'; echo "  kern_test (android)"
else
  echo "javac fehlt – kern_test übersprungen / javac missing – kern_test skipped"; bad+=kern_test_ohne_javac
fi
echo "OK: $ok  FEHLER / FAILED: ${bad[@]}"
grep -h "^Ran " $S/log_test_*.txt | awk '{s+=$2} END {print "Tests:", s}'
[ ${#bad[@]} -eq 0 ]
