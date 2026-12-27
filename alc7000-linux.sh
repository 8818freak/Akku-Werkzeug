#!/bin/sh
# ALC 7000 unter Linux ohne PyInstaller starten (legt beim ersten Mal ./venv-linux an).
# Run ALC 7000 on Linux without PyInstaller (creates ./venv-linux on first run).
# Aufruf / usage:  ./alc7000-linux.sh            Desktop-Eintrag / desktop entry:  ./alc7000-linux.sh --desktop
set -e
HIER="$(cd "$(dirname "$0")" && pwd)"
VENV="$HIER/venv-linux"
if [ ! -x "$VENV/bin/python" ]; then
   python3 -m venv "$VENV"
   "$VENV/bin/pip" install --upgrade pip
   "$VENV/bin/pip" install PySide6_Essentials==6.12.1 PySide6_Addons==6.12.1 shiboken6==6.12.1 pyserial==3.5
fi
if [ "$1" = "--desktop" ]; then
   # Startmenü-Eintrag anlegen / create start menu entry
   ZIEL="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
   mkdir -p "$ZIEL"
   cat > "$ZIEL/alc7000.desktop" <<EOD
[Desktop Entry]
Type=Application
Name=Mathias Akku-Werkzeug
GenericName=Ladegerät-Steuerung
Comment=Steuerung, Datenlogger und Akkuverwaltung für ELV-Ladegeräte (ALC 7000, ALC 8500 …)
Exec="$HIER/alc7000-linux.sh"
Icon=$HIER/src/pyalc7t/icons/programmsymbol.png
Terminal=false
Categories=Utility;Electronics;Qt;
EOD
   echo "Eingetragen / created: $ZIEL/alc7000.desktop"
   exit 0
fi
exec "$VENV/bin/python" "$HIER/src/start.py" "$@"
