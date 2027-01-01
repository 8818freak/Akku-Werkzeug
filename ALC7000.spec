# PyInstaller-Bauvorschrift: Mathias Akku-Werkzeug (früher „ALC 7000“) als Mac-App
import re as _re
# Mac-App 0.9.3.1: Version aus alccore.MAC_VERSION lesen (ohne Import, also ohne Qt) statt fest eingetragen;
# vierstellige Fassungen wie 0.9.3.1 gehen unverändert in die Info.plist.
# 0.9.3.1: read the version from alccore.MAC_VERSION (no import, so no Qt) instead of a fixed value;
# four-part versions like 0.9.3.1 go into Info.plist unchanged.
with open('src/pyalc7t/alccore.py', encoding='utf-8') as _f:
    _m = _re.search(r'^MAC_VERSION\s*=\s*"([0-9.]+)"', _f.read(), _re.M)
VERSION = _m.group(1) if _m else '0.0.0'
a = Analysis(['src/start.py'], pathex=['src'],
    datas=[('src/pyalc7t/Manual', 'pyalc7t/Manual'), ('src/pyalc7t/icons', 'pyalc7t/icons'), ('src/pyalc7t/treiber', 'pyalc7t/treiber'), ('src/pyalc7t/akkuvorlagen', 'pyalc7t/akkuvorlagen'), ('src/pyalc7t/texte', 'pyalc7t/texte'), ('src/pyalc7t/gestaltung.toml', 'pyalc7t'), ('src/LICENSE', 'pyalc7t')],
    hiddenimports=['pyalc7t.einsatz', 'pyalc7t.lebenslauf', 'pyalc7t.verlauf', 'pyalc7t.paarung', 'pyalc7t.energie', 'pyalc7t.bericht', 'pyalc7t.etiketten', 'pyalc7t.importdialog', 'pyalc7t.importe', 'pyalc7t.qrcode_mini', 'pyalc7t.geraet', 'pyalc7t.geraetefunktionen', 'pyalc7t.treiber', 'pyalc7t.treiber_alc8xxx', 'pyalc7t.treiber_alm', 'pyalc7t.zusatzfunktionen', 'pyalc7t.treibertest', 'pyalc7t.treibertestdialog', 'pyalc7t.emulator', 'pyalc7t.treiberdatei', 'pyalc7t.geraetesuche', 'pyalc7t.geraetesicherung', 'pyalc7t.diagramm', 'pyalc7t.pruefassistent', 'pyalc7t.freischaltung', 'pyalc7t.akkukatalog', 'pyalc7t.vergleich', 'pyalc7t.selbstentladung', 'pyalc7t.hinweise', 'pyalc7t.sollist', 'pyalc7t.sammlungen', 'pyalc7t.austausch', 'pyalc7t.tomlschreiber', 'pyalc7t.einreichen', 'pyalc7t.treiberassistent', 'tomllib', 'PySide6.QtCharts', 'PySide6.QtSvg', 'PySide6.QtPrintSupport', 'pyalc7t.zustand', 'pyalc7t.schnittstellen', 'pyalc7t.schnittstellendialog', 'pyalc7t.httpdienst', 'pyalc7t.mqttdienst', 'pyalc7t.agfeo', 'pyalc7t.dienst', 'pyalc7t.scan', 'pyalc7t.erinnerungen_api', 'pyalc7t.qtersatz', 'pyalc7t.datamatrix_mini', 'pyalc7t.etiketten_formate', 'pyalc7t.etiketten_bauform', 'pyalc7t.etiketten_bauform_dialog', 'pyalc7t.treiber_skyrc', 'pyalc7t.emulator_skyrc', 'pyalc7t.signatur', 'pyalc7t.konto', 'pyalc7t.einrichtung', 'pyalc7t.webseiten', 'pyalc7t.drucken', 'pyalc7t.etiketten_pdf', 'pyalc7t.etiketten_zpl', 'pyalc7t.fenster', 'pyalc7t.programmsperre', 'pyalc7t.lotse', 'pyalc7t.lotse_quelle', 'pyalc7t.lotse_dialog', 'pyalc7t.gast', 'pyalc7t.gast_dialog', 'pyalc7t.erstaufnahme_dialog', 'pyalc7t.etiketten_wahl', 'pyalc7t.auswertung', 'pyalc7t.auswertung_dialog', 'pyalc7t.datenmonitor', 'pyalc7t.datenmonitor_dialog', 'pyalc7t.meldungen', 'pyalc7t.fuehler', 'pyalc7t.api_texte', 'pyalc7t.geraetemerker', 'pyalc7t.geraetemerker_dialog', 'pyalc7t.kopplung', 'pyalc7t.akku_anlegen', 'pyalc7t.speichern', 'pyalc7t.beschneiden', 'pyalc7t.cp_akkudb', 'pyalc7t.cp_akkudb_dialog', 'pyalc7t.texte', 'pyalc7t.gestaltung', 'pyalc7t.akkuliste', 'pyalc7t.typsuche', 'pyalc7t.typsuche_dialog', 'pyalc7t.qt_sprache', 'pyalc7t.kurvenachse', 'pyalc7t.updatepruefung', 'pyalc7t.updatepruefung_dialog', 'pyalc7t.ueber', 'pyalc7t.firmware', 'pyalc7t.merkmale', 'pyalc7t.programmnamen', 'pyalc7t.archivlinks', 'pyalc7t.protokoll', 'logging.handlers','hashlib', 'hid', 'bleak', 'bleak.backends.corebluetooth.client', 'bleak.backends.corebluetooth.scanner', 'CoreBluetooth', 'libdispatch', 'http.server', 'ssl', 'pyalc7t.zertifikat', 'cryptography', 'cryptography.x509', 'cryptography.hazmat.primitives.asymmetric.ec', 'cryptography.hazmat.primitives.asymmetric.ed25519'],
    excludes=['PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineCore', 'PySide6.QtQuick',
              'PySide6.QtQml', 'PySide6.Qt3DCore', 'PySide6.QtMultimedia', 'PyQt5', 'tkinter'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Mathias Akku-Werkzeug', console=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, name='Mathias Akku-Werkzeug')
app = BUNDLE(coll, name='Mathias Akku-Werkzeug.app', icon='build_icon/Programmsymbol.icns',
    bundle_identifier='de.mathias.alc7000',
    info_plist={'CFBundleDisplayName': 'Mathias Akku-Werkzeug', 'CFBundleName': 'Mathias Akku-Werkzeug', 'CFBundleShortVersionString': VERSION, 'CFBundleVersion': VERSION,
                # Mac-App 3.0: QR-Kennung alc://akku/<nr> öffnet den Akku / QR id opens the battery
                'CFBundleURLTypes': [{'CFBundleURLName': 'de.mathias.akkuwerkzeug.akku', 'CFBundleURLSchemes': ['akkuwerkzeug', 'alc', 'de.mathias.alc7000']}],
                # Mac-App 3.4: eigene Dateitypen (Inhalt TOML) / own document types (content TOML)
                'CFBundleDocumentTypes': [
                    {'CFBundleTypeName': 'Akkuvorlage', 'CFBundleTypeRole': 'Viewer', 'LSHandlerRank': 'Owner',
                     'LSItemContentTypes': ['de.mathias.akkuwerkzeug.akkuvorlage']},
                    {'CFBundleTypeName': 'Ladetreiber', 'CFBundleTypeRole': 'Viewer', 'LSHandlerRank': 'Owner',
                     'LSItemContentTypes': ['de.mathias.akkuwerkzeug.ladetreiber']}],
                'UTExportedTypeDeclarations': [
                    {'UTTypeIdentifier': 'de.mathias.akkuwerkzeug.akkuvorlage', 'UTTypeDescription': 'Akkuvorlage',
                     'UTTypeConformsTo': ['public.plain-text', 'public.data'],
                     'UTTypeTagSpecification': {'public.filename-extension': ['akkuvorlage']}},
                    {'UTTypeIdentifier': 'de.mathias.akkuwerkzeug.ladetreiber', 'UTTypeDescription': 'Ladetreiber',
                     'UTTypeConformsTo': ['public.plain-text', 'public.data'],
                     'UTTypeTagSpecification': {'public.filename-extension': ['ladetreiber']}}],
                'NSAppleEventsUsageDescription': 'Mathias Akku-Werkzeug trägt Erinnerungen für LSD-Prüfungen in den Kalender ein.',
                # Mac-App 0.5.0: SkyRC MC3000 per Bluetooth LE – ohne diesen Schlüssel beendet macOS die App beim ersten Zugriff
                'NSBluetoothAlwaysUsageDescription': 'Mathias Akku-Werkzeug verbindet sich auf Wunsch per Bluetooth mit dem Ladegerät SkyRC MC3000.',
                'NSCalendarsUsageDescription': 'Mathias Akku-Werkzeug trägt Erinnerungen für LSD-Prüfungen in den Kalender ein.',
                'NSHighResolutionCapable': True, 'CFBundleDevelopmentRegion': 'de', 'CFBundleLocalizations': ['de', 'en'], 'LSMinimumSystemVersion': '11.0',
                'NSHumanReadableCopyright': 'pyALC7T © Joachim Siebold, Alc7t © Frank Steinberg – GPLv2'})
