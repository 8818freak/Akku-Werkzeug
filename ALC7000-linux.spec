# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Bauvorschrift: „Mathias Akku-Werkzeug“ für Linux (x86_64/arm64).
# PyInstaller build spec: "Mathias Akku-Werkzeug" for Linux (x86_64/arm64).
#
# Ergebnis / result:  dist/Mathias Akku-Werkzeug/Mathias Akku-Werkzeug
#    (mit „--dienst“ läuft der Dienst ohne Bildschirm / with "--dienst" the headless service runs)
# Bauen / build (in der venv, siehe Doku/BAUEN.md):  pyinstaller --noconfirm ALC7000-linux.spec
# Alternativ ohne PyInstaller / alternatively without PyInstaller:  ./alc7000-linux.sh
#
# Stand 0.9.1: keine neuen Module; Textkatalog je Sprache in texte/<code>/ (Ordner texte/ wird ganz eingesammelt,
# auch texte/_vorlage/), Version aus MAC_VERSION.
# As of 0.9.1: no new modules; text catalogue per language in texte/<code>/ (the whole texte/ folder is collected,
# including texte/_vorlage/), version from MAC_VERSION.
# Stand 0.9.0: keine neuen Module; Handbücher neu gegliedert (Manual/bedienung, einrichtung, schnittstellen,
# gemeinsam), Version aus MAC_VERSION.
# As of 0.9.0: no new modules; manuals restructured (Manual/bedienung, einrichtung, schnittstellen, gemeinsam),
# version from MAC_VERSION.
# Stand 0.8.10: neu texte, gestaltung, akkuliste, typsuche, typsuche_dialog, qt_sprache; datas texte/, gestaltung.toml,
# LICENSE (alle Module werden eingesammelt); Version aus MAC_VERSION.
# As of 0.8.10: new texte, gestaltung, akkuliste, typsuche, typsuche_dialog, qt_sprache; datas texte/, gestaltung.toml,
# LICENSE (all modules are collected); version from MAC_VERSION.
# Stand 0.8.5 (Stufe 0.85): eigene Module aus src/pyalc7t/*.py gelesen, Datendateien wie in der Mac-Spec.
# As of 0.8.5 (stage 0.85): own modules read from src/pyalc7t/*.py, data files as in the Mac spec.
# Abgleich mit der Mac-Spec / check against the Mac spec:  venv/bin/python3 windows/spec_abgleich.py
import glob
import os

try:
    BASIS = os.path.abspath(SPECPATH)          # von PyInstaller gesetzt / set by PyInstaller
except NameError:                              # Prüfskript / check script
    BASIS = os.path.abspath(os.path.dirname(globals().get('__file__', 'ALC7000-linux.spec')))
SRC = os.path.join(BASIS, 'src')
PAKET = os.path.join(SRC, 'pyalc7t')
NAME = 'Mathias Akku-Werkzeug'

# Datendateien: Hilfe/Handbücher (Manual, auch Webseite /hilfe), Programmsymbol, Treiber, Akkuvorlagen.
# Data files: help/manuals (Manual, also web page /hilfe), program icon, drivers, battery templates.
DATEN = [(os.path.join(PAKET, d), 'pyalc7t/' + d) for d in ('Manual', 'icons', 'treiber', 'akkuvorlagen', 'texte')]
# 0.8.10: gemeinsame Gestaltungswerte und GPL-Text / shared design values and GPL text
DATEN += [(os.path.join(PAKET, 'gestaltung.toml'), 'pyalc7t'), (os.path.join(os.path.dirname(PAKET), 'LICENSE'), 'pyalc7t')]

# Alle eigenen Module (viele werden erst bei Bedarf importiert). / All own modules (many are imported lazily).
EIGENE_MODULE = sorted('pyalc7t.' + os.path.splitext(os.path.basename(p))[0]
                       for p in glob.glob(os.path.join(PAKET, '*.py'))
                       if os.path.basename(p) != '__init__.py')

# Fremdmodule und Standardbibliothek, die nur bei Bedarf geladen werden; dazu die Linux-Teile.
# Third-party and standard-library modules loaded only on demand; plus the Linux parts.
WEITERE = [
    'tomllib', 'hashlib', 'http.server', 'ssl', 'sqlite3',
    # 0.9.3: HTTPS-Zertifikate und Signaturprüfung / HTTPS certificates and signature checks
    'cryptography', 'cryptography.x509', 'cryptography.hazmat.primitives.asymmetric.ec', 'cryptography.hazmat.primitives.asymmetric.ed25519',
    'PySide6.QtCharts', 'PySide6.QtSvg', 'PySide6.QtPrintSupport',
    'serial', 'serial.tools.list_ports', 'serial.tools.list_ports_linux',
    'hid',
    # SkyRC MC3000: Bluetooth LE über BlueZ/D-Bus (dbus-fast) / Bluetooth LE via BlueZ/D-Bus (dbus-fast)
    'bleak', 'bleak.backends.bluezdbus.client', 'bleak.backends.bluezdbus.scanner',
    'bleak.backends.bluezdbus.adapter', 'bleak.backends.bluezdbus.manager',
]

AUSSCHLUSS = ['PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineCore', 'PySide6.QtQuick', 'PySide6.QtQml',
              'PySide6.Qt3DCore', 'PySide6.QtMultimedia', 'PyQt5', 'tkinter',
              # Mac-/Windows-Teile von bleak / Mac/Windows parts of bleak
              'bleak.backends.corebluetooth', 'bleak.backends.winrt', 'bleak.backends.p4android',
              'bleak.backends.android', 'objc', 'CoreBluetooth', 'libdispatch', 'winrt']

a = Analysis([os.path.join(SRC, 'start.py')], pathex=[SRC],
             datas=DATEN,
             hiddenimports=EIGENE_MODULE + WEITERE,
             excludes=AUSSCHLUSS)
pyz = PYZ(a.pure)
# UTF-8-Modus (-X utf8) wie unter Windows: Dateien immer UTF-8, auch bei Systemsprache „C“/POSIX (Pi, Dienst).
# UTF-8 mode (-X utf8) as on Windows: files always UTF-8, even with locale "C"/POSIX (Pi, service).
exe = EXE(pyz, a.scripts, [('X utf8', None, 'OPTION')], exclude_binaries=True, name=NAME, console=False)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME)
