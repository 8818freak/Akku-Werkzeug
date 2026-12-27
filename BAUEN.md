# Mathias Akku-Werkzeug bauen – macOS, Windows, Linux

Quelltext: `src/pyalc7t` (Python 3.12, PySide6, pyserial). Alles, was je System anders ist
(Datenordner, Öffnen, Mitteilungen, Kalender, Schnittstellen, Neustart), steht in
`src/pyalc7t/plattform.py`. Lizenz: GPL v2 oder später (pyalc7t © Joachim Siebold,
Protokoll nach alc7t.bas © Frank Steinberg).

Gebaut wird immer **auf dem jeweiligen System** – PyInstaller kann nicht für ein anderes System bauen.

## macOS

```sh
python3.12 -m venv venv && venv/bin/pip install -r requirements.txt pyinstaller
werkzeuge/mac_bauen.sh /tmp/akku-bau ./Ablage
# Ergebnis: Ablage/Mathias Akku-Werkzeug.app und „… Ver. <Fassung> Mac.dmg“
```

Das Skript baut mit `ALC7000.spec`, prüft das Paket auf fremde oder interne Dateien (`werkzeuge/paket_pruefen.py`,
Abbruch bei Fund), signiert ohne `--options runtime` (Identität im Skript anpassen), macht einen Selbsttest ohne
Bildschirm und baut das `.dmg`. Tests: `werkzeuge/alle_tests.sh /tmp/akku-tests`.

Handbücher und Kurzbeschreibung als PDF (Chrome ohne Fenster):
`werkzeuge/handbuecher_pdf.sh 0.9.2 /tmp/akku-pdf 2026-12 2026-12-27` und
`werkzeuge/kurzbeschreibung_pdf.sh 0.9.2 <Zielordner> /tmp/akku-pdf 2026-12 2026-12-27`.
**Regel:** Jede Seite jedes erzeugten Dokuments trägt unten die Fußzeile „Seite X von Y · Mathias
Akku-Werkzeug Ver. x.y.z · Stand TT.MM.JJJJ“ (englisch „Page X of Y · … · as of …“). Beide Skripte setzen sie über
`werkzeuge/pdf_fusszeile.py` (CSS-Seitenränder in einer Druckkopie; das Original-HTML bleibt unverändert).

## Windows 10/11

**Einfachster Weg (seit 0.85):** `windows\bauen.bat` doppelklicken. Schritt für Schritt steht alles in
`windows/LIESMICH.md` (Python 3.12.10 x64 mit Häkchen „Add python.exe to PATH“, Freigabe, Rückgabe des Protokolls).
Das Skript baut immer lokal in `C:\Akku-Werkzeug-Bau`, mit festen Paketfassungen aus `windows/requirements-win.txt`,
macht eine Kurzprobe und legt Ergebnis, ZIP und Bauprotokoll in `C:\Akku-Werkzeug-Bau\Ergebnis <Version>\` ab
(Kopie von Protokoll und ZIP nach `windows\Ergebnis\` im Projektordner).

Von Hand (in der Eingabeaufforderung, Projekt lokal z. B. in `C:\ALC7000`):

```bat
cd C:\ALC7000
py -3.12 -m venv venv-win
venv-win\Scripts\python -m pip install --only-binary=:all: --no-deps -r windows\requirements-win.txt
venv-win\Scripts\python -m PyInstaller --noconfirm ALC7000-win.spec
```

Ergebnis: Ordner `dist\Mathias Akku-Werkzeug\` mit
- `Mathias Akku-Werkzeug.exe` – das Programm (ohne Konsolenfenster),
- `Akku-Werkzeug-Konsole.exe` – dasselbe mit Konsolenfenster (zeigt Fehlermeldungen; mit `--dienst` der Dienst
  ohne Bildschirm, z. B. für die Aufgabenplanung).

Den ganzen Ordner weitergeben (z. B. als ZIP). Das Symbol kommt aus `build_icon\Programmsymbol.ico`, die
Versionsangaben (Eigenschaften → Details) erzeugt die Spec aus `alccore.MAC_VERSION`. Beide Programme laufen im
UTF-8-Modus von Python (`-X utf8`), damit Dateien wie auf dem Mac in UTF-8 gelesen und geschrieben werden.

Ohne Bauen zum Ausprobieren: `set PYTHONUTF8=1` und dann `venv-win\Scripts\python src\start.py`.

Die Specs für Windows und Linux lesen die eigenen Module selbst aus `src/pyalc7t/*.py`. Abgleich mit der Mac-Spec:
`venv/bin/python3 windows/spec_abgleich.py`.

Hinweise:
- Der Windows-Defender/SmartScreen warnt bei unsignierten Programmen („Weitere Informationen →
  Trotzdem ausführen“).
- USB-Seriell-Adapter brauchen ggf. einen Treiber: FTDI (VCP-Treiber), Prolific PL2303
  (ältere Nachbauten laufen nur mit älteren Treibern), WCH CH340/CH341. Die Schnittstelle
  heißt dann `COM3`, `COM4` … (Geräte-Manager → Anschlüsse (COM & LPT)).
- Direktdruck auf Etikettendrucker geht unter Windows (noch) nicht über `lpstat`/`lp` (CUPS); dort den Druckdialog
  bzw. die PDF-Ausgabe nehmen.

## Linux (x86_64; Debian/Ubuntu/Fedora …)

Voraussetzungen (Beispiel Debian/Ubuntu):

```sh
sudo apt install python3 python3-venv libxcb-cursor0 libnotify-bin
```

`libxcb-cursor0` braucht Qt unter X11, `libnotify-bin` liefert `notify-send` für Mitteilungen
(ohne wird das Symbol im Infobereich benutzt).

**Ohne PyInstaller** (einfachste Art):

```sh
cd ALC7000-Mac
./alc7000-linux.sh             # legt beim ersten Mal venv-linux an und startet
./alc7000-linux.sh --desktop   # Eintrag im Startmenü anlegen
```

**Mit PyInstaller** (ein Ordner zum Weitergeben):

```sh
python3 -m venv venv-linux
venv-linux/bin/pip install -r requirements.txt
venv-linux/bin/pyinstaller --noconfirm ALC7000-linux.spec
# Ergebnis: dist/ALC 7000/ALC 7000
```

### Zugriff auf die serielle Schnittstelle

Normale Benutzer dürfen `/dev/ttyUSB0` usw. erst, wenn sie in der Gruppe `dialout` sind
(Arch: `uucp`):

```sh
sudo usermod -aG dialout $USER     # danach ab- und wieder anmelden
```

Feste Namen für den Adapter (wenn mehrere USB-Seriell-Adapter stecken) per udev-Regel,
z. B. `/etc/udev/rules.d/99-alc7000.rules` (Werte mit `udevadm info -a /dev/ttyUSB0` ermitteln):

```
SUBSYSTEM=="tty", ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6001", ATTRS{serial}=="A1B2C3", SYMLINK+="alc7000", GROUP="dialout", MODE="0660"
```

Danach `sudo udevadm control --reload && sudo udevadm trigger`; in der App dann `/dev/alc7000`
eingeben. Stört `brltty` (Ubuntu, CH340-Adapter verschwinden sofort wieder):
`sudo apt remove brltty`. Auch `ModemManager` kann neue Schnittstellen kurz belegen.

## Wo die Daten liegen

| | Datenbank, Zustand, .ics | Einstellungen | Protokolle | Sicherungen (Vorgabe) |
|---|---|---|---|---|
| macOS | `~/Library/Application Support/pyalc7t` | dort | `~/Library/Logs` | `~/Documents/ALC 7000 Sicherungen` |
| Windows | `%APPDATA%\pyalc7t` | dort | `%LOCALAPPDATA%\pyalc7t\Logs` | `Dokumente\ALC 7000 Sicherungen` |
| Linux | `~/.local/share/pyalc7t` | `~/.config/pyalc7t` | `~/.local/state/pyalc7t` | `~/Dokumente/ALC 7000 Sicherungen` (XDG) |

Meßkurven: Arbeitsordner (Einstellungen) → Unterordner `Akkus`.

## Stand

Was auf welchem System wie weit erprobt ist (echtes Gerät, Emulator, ungeprüft), steht in der Prüfstand-Tabelle
der `README.de.md` und im Handbuch „Schnittstellen und Treiber“.
