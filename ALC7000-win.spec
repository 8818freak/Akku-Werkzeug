# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Bauvorschrift: „Mathias Akku-Werkzeug“ für Windows 10/11 (x64).
# PyInstaller build spec: "Mathias Akku-Werkzeug" for Windows 10/11 (x64).
#
# Ergebnis / result:  dist\Mathias Akku-Werkzeug\
#    Mathias Akku-Werkzeug.exe   Programm ohne Konsolenfenster / program without console window
#    Akku-Werkzeug-Konsole.exe           dasselbe Programm MIT Konsolenfenster (zeigt Fehlermeldungen); mit
#                                        „--dienst“ läuft der Dienst ohne Bildschirm (für die Aufgabenplanung)
#                                        same program WITH console window (shows error messages); with "--dienst"
#                                        it runs the headless service (for the Task Scheduler)
#
# Bauen / build:  windows\bauen.bat (Doppelklick, siehe windows\LIESMICH.md)
#    oder von Hand / or by hand:  pyinstaller --noconfirm ALC7000-win.spec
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
# Stand 0.8.5 (Stufe 0.85): Die eigenen Module werden nicht mehr von Hand aufgezählt, sondern aus src/pyalc7t/*.py
# gelesen – so fehlt nach neuen Modulen nichts mehr. Datendateien wie in der Mac-Spec (ALC7000.spec).
# As of 0.8.5 (stage 0.85): own modules are no longer listed by hand but read from src/pyalc7t/*.py – so nothing is
# missing after new modules. Data files as in the Mac spec (ALC7000.spec).
# Abgleich mit der Mac-Spec / check against the Mac spec:  venv/bin/python3 windows/spec_abgleich.py
import glob
import os
import re
import sys

try:
    BASIS = os.path.abspath(SPECPATH)          # von PyInstaller gesetzt / set by PyInstaller
except NameError:                              # Prüfskript / check script
    BASIS = os.path.abspath(os.path.dirname(globals().get('__file__', 'ALC7000-win.spec')))
SRC = os.path.join(BASIS, 'src')
PAKET = os.path.join(SRC, 'pyalc7t')
NAME = 'Mathias Akku-Werkzeug'
NAME_KONSOLE = 'Akku-Werkzeug-Konsole'


def _version():
    """Programmversion aus alccore.MAC_VERSION (ohne Import, damit kein Qt geladen wird).
    Program version from alccore.MAC_VERSION (without import, so Qt is not loaded)."""
    with open(os.path.join(PAKET, 'alccore.py'), encoding='utf-8') as f:
        m = re.search(r'^MAC_VERSION\s*=\s*"([0-9.]+)"', f.read(), re.M)
    return m.group(1) if m else '0.0.0'


VERSION = _version()

# Datendateien: Hilfe/Handbücher (Manual, auch Webseite /hilfe), Programmsymbol, Treiber, Akkuvorlagen.
# Data files: help/manuals (Manual, also web page /hilfe), program icon, drivers, battery templates.
DATEN = [(os.path.join(PAKET, d), 'pyalc7t/' + d) for d in ('Manual', 'icons', 'treiber', 'akkuvorlagen', 'texte')]
# 0.8.10: gemeinsame Gestaltungswerte und GPL-Text / shared design values and GPL text
DATEN += [(os.path.join(PAKET, 'gestaltung.toml'), 'pyalc7t'), (os.path.join(os.path.dirname(PAKET), 'LICENSE'), 'pyalc7t')]

# Alle eigenen Module (viele werden erst bei Bedarf importiert). / All own modules (many are imported lazily).
EIGENE_MODULE = sorted('pyalc7t.' + os.path.splitext(os.path.basename(p))[0]
                       for p in glob.glob(os.path.join(PAKET, '*.py'))
                       if os.path.basename(p) != '__init__.py')

# Fremdmodule und Standardbibliothek, die nur bei Bedarf geladen werden; dazu die Windows-Teile.
# Third-party and standard-library modules loaded only on demand; plus the Windows parts.
WEITERE = [
    'tomllib', 'hashlib', 'http.server', 'ssl', 'sqlite3', 'winreg',
    # 0.9.3: HTTPS-Zertifikate und Signaturprüfung / HTTPS certificates and signature checks
    'cryptography', 'cryptography.x509', 'cryptography.hazmat.primitives.asymmetric.ec', 'cryptography.hazmat.primitives.asymmetric.ed25519',
    'PySide6.QtCharts', 'PySide6.QtSvg', 'PySide6.QtPrintSupport',
    'serial', 'serial.tools.list_ports', 'serial.tools.list_ports_windows',
    # SkyRC MC3000: USB-HID (hidapi) / USB HID (hidapi)
    'hid',
    # SkyRC MC3000: Bluetooth LE über WinRT / Bluetooth LE via WinRT
    'bleak', 'bleak.backends.winrt.client', 'bleak.backends.winrt.scanner', 'bleak.backends.winrt.adapter',
    'bleak.backends.winrt.util',
    'winrt.system', 'winrt.windows.devices.bluetooth', 'winrt.windows.devices.bluetooth.advertisement',
    'winrt.windows.devices.bluetooth.genericattributeprofile', 'winrt.windows.devices.enumeration',
    'winrt.windows.devices.radios', 'winrt.windows.foundation', 'winrt.windows.foundation.collections',
    'winrt.windows.storage.streams',
]

AUSSCHLUSS = ['PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineCore', 'PySide6.QtQuick', 'PySide6.QtQml',
              'PySide6.Qt3DCore', 'PySide6.QtMultimedia', 'PyQt5', 'tkinter',
              # Mac-/Linux-Teile von bleak / Mac/Linux parts of bleak
              'bleak.backends.corebluetooth', 'bleak.backends.bluezdbus', 'bleak.backends.p4android',
              'bleak.backends.android', 'objc', 'CoreBluetooth', 'libdispatch']


def _versionsangaben():
    """Windows-Versionsangaben (Eigenschaften → Details), aus VERSION erzeugt.
    Windows version resource (Properties → Details), generated from VERSION."""
    from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable,
                                                     StringStruct, VarFileInfo, VarStruct)
    teile = tuple((list(int(x) for x in VERSION.split('.')) + [0, 0, 0, 0])[:4])
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=teile, prodvers=teile, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                          subtype=0x0, date=(0, 0)),
        kids=[StringFileInfo([StringTable('040704B0', [
                  StringStruct('CompanyName', 'Mathias'),
                  StringStruct('FileDescription', NAME),
                  StringStruct('FileVersion', VERSION),
                  StringStruct('InternalName', NAME),
                  StringStruct('LegalCopyright', 'pyALC7T © Joachim Siebold, Alc7t © Frank Steinberg – GPLv2 oder später'),
                  StringStruct('OriginalFilename', NAME + '.exe'),
                  StringStruct('ProductName', NAME),
                  StringStruct('ProductVersion', VERSION)])]),
              VarFileInfo([VarStruct('Translation', [0x0407, 1200])])])


a = Analysis([os.path.join(SRC, 'start.py')], pathex=[SRC],
             datas=DATEN,
             hiddenimports=EIGENE_MODULE + WEITERE,
             excludes=AUSSCHLUSS)
pyz = PYZ(a.pure)
# Python im UTF-8-Modus (-X utf8): open() ohne encoding liest/schreibt dann UTF-8 wie auf dem Mac (sonst cp1252, und
# Zeichen wie „→“ in Akkunamen oder Meßdateien vom Mac gingen schief); Konsolenausgabe ebenso. Ohne Quelltextänderung.
# Python in UTF-8 mode (-X utf8): open() without encoding then reads/writes UTF-8 as on the Mac (otherwise cp1252, and
# characters like "→" in battery names or measurement files from the Mac would break); console output likewise.
# No source change needed.
OPTIONEN = [('X utf8', None, 'OPTION')]
SYMBOL = os.path.join(BASIS, 'build_icon', 'Programmsymbol.ico')
# Symbol und Versionsangaben nur beim echten Windows-Bau; auf dem Mac läßt sich die Spec so probeweise durchlaufen.
# Icon and version resource only for the real Windows build; on the Mac the spec can thus be test-run.
if sys.platform == 'win32':
    SYMBOL_ARG, VERSION_ARG = SYMBOL, _versionsangaben()
else:
    SYMBOL_ARG, VERSION_ARG = None, None
# Programm ohne Konsole / program without console
exe = EXE(pyz, a.scripts, OPTIONEN, exclude_binaries=True, name=NAME, console=False,
          icon=SYMBOL_ARG, version=VERSION_ARG)
# Gleiches Programm mit Konsole (Fehlersuche, Dienst), Ausgabe ungepuffert (-u)
# same program with console (diagnostics, service), unbuffered output (-u)
exe_konsole = EXE(pyz, a.scripts, OPTIONEN + [('u', None, 'OPTION')], exclude_binaries=True, name=NAME_KONSOLE, console=True,
                  icon=SYMBOL_ARG, version=VERSION_ARG)
coll = COLLECT(exe, exe_konsole, a.binaries, a.datas, name=NAME)
