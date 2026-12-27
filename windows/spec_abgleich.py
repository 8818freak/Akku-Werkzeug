# -*- coding: utf-8 -*-
"""Abgleich der PyInstaller-Specs (Windows, Linux) mit der Mac-Spec und dem Quelltext – ohne PyInstaller zu starten.
Check the PyInstaller specs (Windows, Linux) against the Mac spec and the source – without running PyInstaller.

Aufruf / usage (im Projektordner / in the project folder):  venv/bin/python3 windows/spec_abgleich.py
Ergebnis 0 = vollständig, 1 = etwas fehlt. / Exit 0 = complete, 1 = something is missing.

Geprüft wird / checked:
  1. Jedes Modul src/pyalc7t/*.py steht in den hiddenimports von Windows- und Linux-Spec.
     Every module src/pyalc7t/*.py is in the hiddenimports of the Windows and Linux spec.
  2. Jeder Eintrag der Mac-Spec (eigene Module, Standard-/Fremdmodule) hat ein Gegenstück; reine Mac-Teile
     (CoreBluetooth, libdispatch, bleak.backends.corebluetooth) werden durch die Windows-/Linux-Teile ersetzt.
     Every Mac spec entry has a counterpart; Mac-only parts are replaced by the Windows/Linux parts.
  3. Datendateien (datas) gleich wie in der Mac-Spec, und jede Nicht-.py-Datei im Paket ist abgedeckt.
     Data files equal to the Mac spec, and every non-.py file in the package is covered.
  4. Fremdmodule, die der Quelltext importiert, sind installiert oder in der Spec genannt.
     Third-party modules imported by the source are installed or named in the spec.
"""
import ast
import os
import sys
import types

HIER = os.path.dirname(os.path.abspath(__file__))
PROJEKT = os.path.dirname(HIER)
PAKET = os.path.join(PROJEKT, 'src', 'pyalc7t')

# Reine Mac-Teile und ihr Ersatz je System / Mac-only parts and their replacement per system
MAC_ERSATZ = {
    'bleak.backends.corebluetooth.client': {'win': 'bleak.backends.winrt.client', 'linux': 'bleak.backends.bluezdbus.client'},
    'bleak.backends.corebluetooth.scanner': {'win': 'bleak.backends.winrt.scanner', 'linux': 'bleak.backends.bluezdbus.scanner'},
    'CoreBluetooth': {'win': None, 'linux': None},
    'libdispatch': {'win': None, 'linux': None},
}


def spec_lesen(datei):
    """Spec mit Attrappen für Analysis/PYZ/EXE/COLLECT/BUNDLE ausführen; liefert (hiddenimports, datas, excludes, exes).
    Run the spec with stand-ins for Analysis/PYZ/EXE/COLLECT/BUNDLE; returns (hiddenimports, datas, excludes, exes)."""
    erg = {'exe': []}

    def Analysis(skripte, **k):
        erg['analysis'] = k
        return types.SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

    def EXE(*a, **k):
        erg['exe'].append(k)

    ns = {'SPECPATH': PROJEKT, '__file__': datei, 'Analysis': Analysis, 'PYZ': lambda *a, **k: None, 'EXE': EXE,
          'COLLECT': lambda *a, **k: None, 'BUNDLE': lambda *a, **k: None}
    alt = os.getcwd()
    os.chdir(PROJEKT)          # Mac-Spec nutzt relative Pfade / Mac spec uses relative paths
    try:
        with open(datei, encoding='utf-8') as f:
            exec(compile(f.read(), datei, 'exec'), ns)
    finally:
        os.chdir(alt)
    a = erg['analysis']
    datas = sorted((os.path.relpath(os.path.join(PROJEKT, q), PROJEKT).replace(os.sep, '/'), z.replace('\\', '/'))
                   for q, z in a.get('datas', []))
    return list(a.get('hiddenimports', [])), datas, list(a.get('excludes', [])), erg['exe']


def quelltext_module():
    return sorted('pyalc7t.' + n[:-3] for n in os.listdir(PAKET) if n.endswith('.py') and n != '__init__.py')


def fremde_importe():
    """Oberste Modulnamen aller Importe im Paket (ohne Standardbibliothek und pyalc7t).
    Top-level module names of all imports in the package (without stdlib and pyalc7t)."""
    namen = set()
    for n in os.listdir(PAKET):
        if not n.endswith('.py'):
            continue
        with open(os.path.join(PAKET, n), encoding='utf-8') as f:
            baum = ast.parse(f.read(), n)
        for k in ast.walk(baum):
            if isinstance(k, ast.Import):
                namen.update(x.name.split('.')[0] for x in k.names)
            elif isinstance(k, ast.ImportFrom) and k.level == 0 and k.module:
                namen.add(k.module.split('.')[0])
    std = set(sys.stdlib_module_names)
    return sorted(x for x in namen if x not in std and x != 'pyalc7t')


def main():
    """Alle Prüfungen aus dem Dateikopf ausführen und das Ergebnis ausgeben; Rückgabe 0 = vollständig.
    run all checks from the file header and print the result; returns 0 if complete."""
    fehler = []
    hinweise = []
    mac_h, mac_d, _, _ = spec_lesen(os.path.join(PROJEKT, 'ALC7000.spec'))
    specs = {'win': spec_lesen(os.path.join(PROJEKT, 'ALC7000-win.spec')),
             'linux': spec_lesen(os.path.join(PROJEKT, 'ALC7000-linux.spec'))}
    module = quelltext_module()
    print('Module im Quelltext / modules in source: %d' % len(module))
    print('Mac-Spec hiddenimports: %d' % len(mac_h))

    # Mac-Spec selbst (nur Hinweis – sie wird von Hand gepflegt) / Mac spec itself (notice only – maintained by hand)
    fehlt_mac = [m for m in module if m not in mac_h]
    if fehlt_mac:
        hinweise.append('Nicht in der Mac-Spec (dort werden sie über Importe gefunden oder fehlen): ' + ', '.join(fehlt_mac))

    for sys_, (h, d, ex, exes) in specs.items():
        print('%s-Spec hiddenimports: %d, datas: %d, Programme: %s' % (
            sys_, len(h), len(d), ', '.join('%s (console=%s)' % (e.get('name'), e.get('console')) for e in exes)))
        # 1. eigene Module / own modules
        for m in module:
            if m not in h:
                fehler.append('%s: Modul fehlt / module missing: %s' % (sys_, m))
        # 2. Mac-Einträge / Mac entries
        for m in mac_h:
            if m in MAC_ERSATZ:
                ersatz = MAC_ERSATZ[m][sys_]
                if ersatz and ersatz not in h:
                    fehler.append('%s: Ersatz für %s fehlt / replacement missing: %s' % (sys_, m, ersatz))
                if m in h:
                    fehler.append('%s: reiner Mac-Teil eingetragen / Mac-only part listed: %s' % (sys_, m))
                continue
            if m not in h:
                fehler.append('%s: Mac-Eintrag fehlt / Mac entry missing: %s' % (sys_, m))
        # Ausschluß darf nichts Benötigtes treffen / excludes must not hit anything needed
        for m in h:
            for x in ex:
                if m == x or m.startswith(x + '.'):
                    fehler.append('%s: %s steht in hiddenimports UND excludes' % (sys_, m))
        # 3. Daten / data
        if d != mac_d:
            fehler.append('%s: datas weichen von der Mac-Spec ab:\n    Mac: %s\n    %s: %s' % (sys_, mac_d, sys_, d))
        quellen = [q for q, _ in d]
        for wurzel, ordner, dateien in os.walk(PAKET):
            ordner[:] = [o for o in ordner if o != '__pycache__']
            for n in dateien:
                if n.endswith('.py') or '.vor-' in n or n == '.DS_Store' or n.endswith('.pyc'):
                    continue
                rel = os.path.relpath(os.path.join(wurzel, n), PROJEKT).replace(os.sep, '/')
                if not any(rel.startswith(q + '/') or rel == q for q in quellen):
                    fehler.append('%s: Datei nicht in datas / file not in datas: %s' % (sys_, rel))
        # Programmname / program name
        if not exes or exes[0].get('name') != 'Mathias Akku-Werkzeug':
            fehler.append('%s: Programmname stimmt nicht / program name wrong' % sys_)

    # 4. Fremdmodule / third-party modules
    fremd = fremde_importe()
    print('Fremdmodule im Quelltext / third-party imports: %s' % ', '.join(fremd))
    for x in fremd:
        if x in ('PyQt5',):          # nur Rückfall, bewußt ausgeschlossen / fallback only, excluded on purpose
            continue
        for sys_, (h, _, ex, _) in specs.items():
            if x in ex:
                fehler.append('%s: benötigtes Fremdmodul ausgeschlossen / needed module excluded: %s' % (sys_, x))
            elif x not in ('PySide6', 'serial') and not any(m == x or m.startswith(x + '.') for m in h):
                hinweise.append('%s: %s nicht ausdrücklich genannt (wird über Importe gefunden)' % (sys_, x))

    # Windows-Spezifisches / Windows specifics
    h_win = specs['win'][0]
    for m in ('serial.tools.list_ports_windows', 'winreg', 'bleak.backends.winrt.client', 'hid'):
        if m not in h_win:
            fehler.append('win: %s fehlt' % m)
    namen_win = [e.get('name') for e in specs['win'][3]]
    if 'Akku-Werkzeug-Konsole' not in namen_win:
        fehler.append('win: Konsolenprogramm fehlt / console program missing')

    print()
    for x in hinweise:
        print('HINWEIS:', x)
    for x in fehler:
        print('FEHLER:', x)
    if not fehler:
        print('Alles vollständig. / Everything complete.')
    return 1 if fehler else 0


if __name__ == '__main__':
    sys.exit(main())
