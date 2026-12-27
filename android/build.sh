#!/bin/sh
# Mathias Akku-Werkzeug – Android-App: Bau ohne Gradle (Raw-SDK wie EdgeTab/Sucher).
# build without Gradle (raw SDK like EdgeTab/Sucher).
#
# Signiert ab Werk mit einem TEST-Schlüssel unter build/test-keystore.p12 (wird beim ersten Lauf angelegt).
# Für die echte Fassung: KEYSTORE=/pfad/zum/eigenen.p12 KS_PASS=… ./build.sh
# Signs with a TEST key in build/test-keystore.p12 by default; for a real release pass KEYSTORE and KS_PASS.
set -e
cd "$(dirname "$0")"
SDK="${ANDROID_SDK:-$HOME/Library/Android/sdk}"
BT="$SDK/build-tools/34.0.0"
AJAR="$SDK/platforms/android-34/android.jar"
KEYSTORE="${KEYSTORE:-build/test-keystore.p12}"
KS_PASS="${KS_PASS:-akkuwerkzeug-test}"
T=build/tmp
mkdir -p build
if [ ! -f "$KEYSTORE" ]; then
   echo "Lege Test-Schlüssel an / creating test key: $KEYSTORE"
   keytool -genkeypair -keystore "$KEYSTORE" -storetype PKCS12 -storepass "$KS_PASS" -alias test \
      -keyalg RSA -keysize 2048 -validity 3650 -dname "CN=Akku-Werkzeug TEST, O=nur zum Testen" >/dev/null
fi
# 0.90: gemeinsamer Textkatalog und Gestaltungswerte erzeugen (assets/texte.json, res/values/colors.xml, dimens.xml)
# 0.90: generate the shared catalogue and design values from src/pyalc7t/texte/*.toml and gestaltung.toml
PY=../venv/bin/python3
[ -x "$PY" ] || PY=python3
"$PY" ../werkzeuge/gemeinsam_erzeugen.py
rm -rf "$T" && mkdir -p "$T/gen" "$T/obj"
"$BT/aapt2" compile --dir res -o "$T/res.zip"
"$BT/aapt2" link -o "$T/base.apk" -I "$AJAR" --manifest AndroidManifest.xml \
   --java "$T/gen" -R "$T/res.zip" -A assets --auto-add-overlay --min-sdk-version 29 --target-sdk-version 34
javac --release 11 -Xlint:-options -d "$T/obj" -classpath "$AJAR" $(find src "$T/gen" -name '*.java')
"$BT/d8" --min-api 29 --lib "$AJAR" --output "$T/" $(find "$T/obj" -name '*.class')
cp "$T/base.apk" "$T/unsigned.apk"
(cd "$T" && zip -qj unsigned.apk classes*.dex)
"$BT/zipalign" -f -p 4 "$T/unsigned.apk" "$T/aligned.apk"
"$BT/apksigner" sign --ks "$KEYSTORE" --ks-type PKCS12 --ks-pass "pass:$KS_PASS" --out build/Akku-Werkzeug.apk "$T/aligned.apk"
"$BT/apksigner" verify build/Akku-Werkzeug.apk
# Mac-App 0.9.2: Paketprüfung – fremde/interne Dateien im APK brechen den Bau ab
# 0.9.2: package check – foreign/internal files in the APK abort the build
"$PY" ../werkzeuge/paket_pruefen.py build/Akku-Werkzeug.apk || { rm -f build/Akku-Werkzeug.apk; echo "ABBRUCH / ABORT: Paketprüfung"; exit 1; }
echo "Fertig / done: $(pwd)/build/Akku-Werkzeug.apk"
