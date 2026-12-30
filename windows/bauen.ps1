# -*- coding: utf-8 -*-
# Baut „Mathias Akku-Werkzeug“ für Windows (Stufe 0.85). Wird von bauen.bat gestartet (Doppelklick).
# Builds "Mathias Akku-Werkzeug" for Windows (stage 0.85). Started by bauen.bat (double-click).
#
# Ablauf / steps:
#   1. Projekt und Python prüfen (3.12 oder 3.13, 64 Bit) / check project and Python (3.12 or 3.13, 64-bit)
#   2. Quelltext in einen lokalen Arbeitsordner kopieren (Standard C:\Akku-Werkzeug-Bau) – nie auf der Freigabe bauen
#      copy the sources into a local work folder (default C:\Akku-Werkzeug-Bau) – never build on the share
#   3. Eigene Python-Umgebung (venv) mit festen Paketfassungen aus requirements-win.txt
#      own Python environment (venv) with pinned package versions from requirements-win.txt
#   4. PyInstaller mit ALC7000-win.spec / PyInstaller with ALC7000-win.spec
#   5. Kurzprobe des fertigen Programms (eigener leerer Datenordner, unsichtbar) / quick test of the result
#      (own empty data folder, invisible)
#   6. Ergebnis + ZIP + Bauprotokoll in „Ergebnis <Version>“, Protokoll und ZIP zusätzlich nach windows\Ergebnis
#      result + ZIP + build log in "Ergebnis <version>", log and ZIP also copied to windows\Ergebnis
#
# Das Programm selbst geht nie ungefragt ins Internet. Nur dieses Bauskript lädt die Pakete von pypi.org.
# The program itself never goes online unasked. Only this build script downloads the packages from pypi.org.
#
# Diese Datei ist UTF-8 MIT BOM gespeichert – nötig, damit Windows PowerShell 5.1 die Umlaute richtig liest.
# This file is saved as UTF-8 WITH BOM – needed so that Windows PowerShell 5.1 reads the umlauts correctly.

param(
    [string]$Arbeitsordner = 'C:\Akku-Werkzeug-Bau',   # lokaler Bauordner / local build folder
    [switch]$OhneProbe,                                # Kurzprobe auslassen / skip the quick test
    [switch]$NeueUmgebung                              # venv immer neu anlegen / always recreate the venv
)

$ErrorActionPreference = 'Stop'
# Ausgaben von Python/pip/PyInstaller als UTF-8 lesen. / Read output of Python/pip/PyInstaller as UTF-8.
try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$script:ZipPfad = $null
$script:WarnPfad = $null
$NAME = 'Mathias Akku-Werkzeug'
$NAME_KONSOLE = 'Akku-Werkzeug-Konsole'
$script:Log = $null
$script:LogPfad = $null
$script:Schritt = ''

# --------------------------------------------------------------------------- Ausgabe / output
function Schreibe([string]$Text, [string]$Farbe = '') {
    # Auf den Bildschirm und ins Protokoll. / To the screen and into the log.
    if ($Farbe) { Write-Host $Text -ForegroundColor $Farbe } else { Write-Host $Text }
    if ($script:Log) { $script:Log.WriteLine($Text) }
}

function Abschnitt([string]$Text) {
    $script:Schritt = $Text
    Schreibe ''
    Schreibe ('=== ' + $Text + ' ===') 'Cyan'
}

function Abbruch([string]$Was, [string[]]$Hinweise) {
    # Verständliche Fehlermeldung, dann Ende mit Fehlercode 1. / Clear error message, then exit with code 1.
    Schreibe ''
    Schreibe '##############################################################' 'Red'
    Schreibe ('FEHLER beim Schritt: ' + $script:Schritt) 'Red'
    Schreibe ('  ' + $Was) 'Red'
    Schreibe ''
    Schreibe 'Was Du tun kannst:' 'Yellow'
    foreach ($h in $Hinweise) { Schreibe ('  - ' + $h) 'Yellow' }
    if ($script:LogPfad) {
        Schreibe ''
        Schreibe 'Bitte diese Datei an Claude geben (das Bauprotokoll):' 'Yellow'
        Schreibe ('  ' + $script:LogPfad) 'Yellow'
        Schreibe ('  (eine Kopie kommt, wenn möglich, auch nach ' + (Join-Path $PSScriptRoot 'Ergebnis') + ')') 'Yellow'
    }
    Schreibe '##############################################################' 'Red'
    # Protokoll erst schließen, dann kopieren (offene Datei ließe sich nicht kopieren).
    # Close the log first, then copy (an open file could not be copied).
    if ($script:Log) { $script:Log.Close(); $script:Log = $null }
    Kopiere-Zurueck
    exit 1
}

function Starte([string]$Programm, [string[]]$Argumente) {
    # Fremdprogramm starten, Ausgabe auf den Bildschirm und ins Protokoll; Rückgabe: Exit-Code.
    # Run an external program, output to screen and log; returns the exit code.
    # In PowerShell 5.1 werden Zeilen auf stderr sonst zu Fehlern – deshalb hier „Continue“.
    # In PowerShell 5.1 stderr lines would otherwise become errors – hence "Continue" here.
    Schreibe ('> ' + $Programm + ' ' + ($Argumente -join ' ')) 'DarkGray'
    $alt = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $script:Ausgabe = New-Object System.Collections.Generic.List[string]
    & $Programm @Argumente 2>&1 | ForEach-Object {
        $z = "$_"
        $script:Ausgabe.Add($z)
        Write-Host $z
        if ($script:Log) { $script:Log.WriteLine($z) }
    }
    $rc = $LASTEXITCODE
    $ErrorActionPreference = $alt
    return $rc
}

function Ausgabe-Enthaelt([string]$Muster) {
    foreach ($z in $script:Ausgabe) { if ($z -match $Muster) { return $true } }
    return $false
}

function Netz-Hinweise {
    return @(
        'Die Windows-VM hat vermutlich gerade kein Internet (das kommt bei dieser VM manchmal vor).',
        'Die VM ganz neu starten (Start-Menü > Ein/Aus > "Restart" = Neu starten).',
        'Danach bauen.bat noch einmal doppelklicken. Fertig Geladenes wird wiederverwendet.'
    )
}

function Kopiere-Zurueck {
    # Protokoll (und Warnliste, ZIP, falls vorhanden) zusätzlich in den Projektordner, Unterordner windows\Ergebnis.
    # Nur aufrufen, wenn das Protokoll geschlossen ist.
    # Copy log (and warning list, ZIP if present) also into the project folder, subfolder windows\Ergebnis.
    # Only call when the log is closed.
    try {
        $ziel = Join-Path $PSScriptRoot 'Ergebnis'
        if (-not (Test-Path -LiteralPath $ziel)) { New-Item -ItemType Directory -Path $ziel -Force | Out-Null }
        foreach ($d in @($script:LogPfad, $script:WarnPfad, $script:ZipPfad)) {
            if ($d -and (Test-Path -LiteralPath $d)) { Copy-Item -LiteralPath $d -Destination $ziel -Force }
        }
        Write-Host ('Kopie abgelegt in: ' + $ziel) -ForegroundColor Yellow
    } catch {
        Write-Host ('(Kopie in den Projektordner ging nicht: ' + $_.Exception.Message + ')') -ForegroundColor DarkGray
        Write-Host 'Dann bitte das Bauprotokoll von Hand aus dem Ergebnis-Ordner holen.' -ForegroundColor DarkGray
    }
}

# Unerwartete Fehler freundlich melden statt roter PowerShell-Meldung.
# Report unexpected errors in a friendly way instead of a red PowerShell message.
trap {
    Abbruch ('Unerwarteter Fehler: ' + $_.Exception.Message + '  (Zeile ' + $_.InvocationInfo.ScriptLineNumber + ')') @(
        'bauen.bat noch einmal starten.',
        'Kommt der Fehler wieder: das Bauprotokoll an Claude geben.')
}

# --------------------------------------------------------------------------- 1. Projekt / project
$script:Schritt = 'Projekt prüfen'
$Projekt = Split-Path -Parent $PSScriptRoot
$fehlt = @()
foreach ($f in @('src\start.py', 'src\pyalc7t\alccore.py', 'ALC7000-win.spec', 'build_icon\Programmsymbol.ico',
                 'windows\requirements-win.txt')) {
    if (-not (Test-Path -LiteralPath (Join-Path $Projekt $f))) { $fehlt += $f }
}
if ($fehlt.Count -gt 0) {
    Abbruch ('Im Projektordner fehlt: ' + ($fehlt -join ', ') + '  (Projektordner: ' + $Projekt + ')') @(
        'Der Ordner "windows" muß IM Projektordner "ALC7000-Mac" liegen, zusammen mit "src" und "build_icon".',
        'Bitte den ganzen Projektordner freigeben bzw. kopieren, nicht nur den Ordner "windows".')
}
$alccore = Get-Content -LiteralPath (Join-Path $Projekt 'src\pyalc7t\alccore.py') -Encoding UTF8 -Raw
if ($alccore -match '(?m)^MAC_VERSION\s*=\s*"([0-9.]+)"') { $Version = $Matches[1] } else { $Version = '0.0.0' }

# Arbeitsordner und Protokoll anlegen / create work folder and log
try {
    New-Item -ItemType Directory -Path $Arbeitsordner -Force | Out-Null
    $Ergebnis = Join-Path $Arbeitsordner ('Ergebnis ' + $Version)
    New-Item -ItemType Directory -Path $Ergebnis -Force | Out-Null
} catch {
    Abbruch ('Der Arbeitsordner ' + $Arbeitsordner + ' ließ sich nicht anlegen: ' + $_.Exception.Message) @(
        'Prüfen, ob Laufwerk C: voll ist.',
        'Sonst Claude fragen; das Skript kann auch einen anderen Ordner nehmen.')
}
$stempel = Get-Date -Format 'yyyy-MM-dd HH-mm'
$script:LogPfad = Join-Path $Ergebnis ('Bauprotokoll ' + $Version + ' ' + $stempel + '.txt')
$script:Log = New-Object System.IO.StreamWriter($script:LogPfad, $false, (New-Object System.Text.UTF8Encoding($true)))
$script:Log.AutoFlush = $true

Schreibe ('Bauprotokoll ' + $NAME + ' ' + $Version + ' für Windows') 'Green'
Schreibe ('Datum: ' + (Get-Date -Format 'dd.MM.yyyy HH:mm:ss'))
Schreibe ('Projektordner: ' + $Projekt)
Schreibe ('Arbeitsordner: ' + $Arbeitsordner)
try {
    $os = Get-CimInstance Win32_OperatingSystem
    Schreibe ('Windows: ' + $os.Caption + ' ' + $os.Version + ' (' + $os.OSArchitecture + ')')
} catch { Schreibe 'Windows: (unbekannt)' }
Schreibe ('PowerShell: ' + $PSVersionTable.PSVersion)

# Platz auf dem Laufwerk / free disk space
try {
    $lw = (Split-Path -Qualifier $Arbeitsordner).TrimEnd(':')
    $frei = [math]::Round((Get-PSDrive -Name $lw).Free / 1GB, 1)
    Schreibe ('Freier Platz auf ' + $lw + ': ' + $frei + ' GB')
    if ($frei -lt 4) {
        Abbruch ('Zu wenig Platz auf Laufwerk ' + $lw + ': (' + $frei + ' GB frei, nötig sind etwa 4 GB).') @(
            'In der VM Platz schaffen (z. B. Papierkorb leeren, "Disk Cleanup" = Datenträgerbereinigung).',
            'Oder die virtuelle Festplatte der VM vergrößern.')
    }
} catch { Schreibe '(Freier Platz nicht ermittelt)' }

# --------------------------------------------------------------------------- 2. Python
Abschnitt 'Python suchen'
$Python = $null
$PyArgs = @()
$kandidaten = @(@('py', '-3.12'), @('py', '-3.13'), @('python'))
# Ohne Anführungszeichen im Python-Text: PowerShell 5.1 gibt sie an Programme nicht sauber weiter.
# No quotes inside the Python text: PowerShell 5.1 does not pass them cleanly to programs.
$probe = 'import sys,platform;print(sys.version_info[0], sys.version_info[1], 64 if sys.maxsize > 2**32 else 32, platform.machine(), sys.version.split()[0])'
$gefunden = @()
foreach ($k in $kandidaten) {
    $prog = $k[0]
    $extra = @()
    if ($k.Count -gt 1) { $extra = @($k[1..($k.Count - 1)]) }
    if (-not (Get-Command $prog -ErrorAction SilentlyContinue)) { continue }
    $alt = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $aus = & $prog @extra -c $probe 2>$null
    $ErrorActionPreference = $alt
    if ($LASTEXITCODE -ne 0 -or -not $aus) { continue }
    $t = ("$aus").Trim().Split(' ')
    if ($t.Count -lt 5) { continue }
    $gefunden += ($prog + ' ' + ($extra -join ' ') + ' -> Python ' + $t[4] + ', ' + $t[2] + ' Bit, ' + $t[3])
    if ([int]$t[0] -eq 3 -and ([int]$t[1] -eq 12 -or [int]$t[1] -eq 13) -and [int]$t[2] -eq 64) {
        $Python = $prog; $PyArgs = @($extra); $PyVersion = $t[4]
        break
    }
}
foreach ($g in $gefunden) { Schreibe ('  gefunden: ' + $g) }
if (-not $Python) {
    Abbruch 'Kein passendes Python gefunden. Nötig ist Python 3.12 (oder 3.13), 64 Bit.' @(
        'Python 3.12.10 von python.org installieren: Datei "Windows installer (64-bit)" (siehe LIESMICH.md, Schritt 2).',
        'Beim Installieren unten den Haken "Add python.exe to PATH" setzen (= Python überall auffindbar machen).',
        'Danach dieses Fenster schließen und bauen.bat noch einmal doppelklicken.',
        'Öffnet sich statt dessen der Microsoft Store: das ist nur ein Platzhalter von Windows, nicht das echte Python.')
}
Schreibe ('Verwende: ' + $Python + ' ' + ($PyArgs -join ' ') + '  (Python ' + $PyVersion + ')') 'Green'

# --------------------------------------------------------------------------- 3. Quelltext kopieren / copy sources
Abschnitt 'Quelltext in den Arbeitsordner kopieren'
$Quelle = Join-Path $Arbeitsordner 'quelle'
New-Item -ItemType Directory -Path $Quelle -Force | Out-Null
# robocopy: Exit-Code unter 8 bedeutet Erfolg. / robocopy: exit code below 8 means success.
$rc = Starte 'robocopy' @((Join-Path $Projekt 'src'), (Join-Path $Quelle 'src'), '/MIR', '/NFL', '/NDL', '/NP', '/NJH',
                          '/XD', '__pycache__', 'debian', 'hatchling', '/XF', '*.vor-*', '.DS_Store', '._*', '*.pyc')
if ($rc -ge 8) {
    Abbruch ('Kopieren des Ordners src ging nicht (robocopy Code ' + $rc + ').') @(
        'Prüfen, ob die Freigabe noch verbunden ist (im Explorer den Projektordner öffnen).',
        'Dann bauen.bat noch einmal starten.')
}
$rc = Starte 'robocopy' @((Join-Path $Projekt 'build_icon'), (Join-Path $Quelle 'build_icon'), 'Programmsymbol.ico',
                          '/NFL', '/NDL', '/NP', '/NJH')
if ($rc -ge 8) { Abbruch ('Kopieren des Programmsymbols ging nicht (robocopy Code ' + $rc + ').') @('bauen.bat noch einmal starten.') }
Copy-Item -LiteralPath (Join-Path $Projekt 'ALC7000-win.spec') -Destination $Quelle -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'requirements-win.txt') -Destination $Quelle -Force
# Paketprüfung (gegen fremde/interne Dateien) mitnehmen / take the package check (foreign/internal files) along
Copy-Item -LiteralPath (Join-Path $Projekt 'werkzeuge\paket_pruefen.py') -Destination $Quelle -Force
Copy-Item -LiteralPath (Join-Path $Projekt 'werkzeuge\handbuch_fassung.py') -Destination $Quelle -Force
$global:LASTEXITCODE = 0

# Mac-App 0.9.3.1 (vierter Windows-Test): Kopie über die Freigabe Datei für Datei mit SHA-256 gegenprüfen. Frisch
# geänderte Dateien kamen schon mit Nullbytes am Ende an (gleiche Größe und Zeit) – dann einmal neu kopieren, sonst Abbruch.
# 0.9.3.1 (fourth Windows test): verify the copy over the share file by file with SHA-256. Freshly changed files arrived
# with trailing zero bytes (same size and time) – then copy once more, otherwise stop.
$srcProjekt = Join-Path $Projekt 'src'
$srcQuelle = Join-Path $Quelle 'src'
$abweichend = @()
foreach ($f in Get-ChildItem -LiteralPath $srcQuelle -Recurse -File) {
    $rel = $f.FullName.Substring($srcQuelle.Length).TrimStart('\')
    $orig = Join-Path $srcProjekt $rel
    if (-not (Test-Path -LiteralPath $orig)) { continue }
    if ((Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $orig -Algorithm SHA256).Hash) {
        Start-Sleep -Seconds 2
        Copy-Item -LiteralPath $orig -Destination $f.FullName -Force
        if ((Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $orig -Algorithm SHA256).Hash) {
            $abweichend += $rel
        } else {
            Schreibe ('Neu kopiert (Prüfsumme stimmte erst nicht): ' + $rel) 'Yellow'
        }
    }
}
if ($abweichend.Count -gt 0) {
    Abbruch ('Kopie über die Freigabe fehlerhaft (Prüfsumme weicht ab): ' + ($abweichend -join ', ')) @(
        'Ein paar Sekunden warten (die Dateien wurden eben erst geändert), dann bauen.bat noch einmal starten.')
}
Schreibe 'Kopie der Quellen mit SHA-256 gegengeprüft: in Ordnung.' 'Green'

# --------------------------------------------------------------------------- 4. venv + Pakete / packages
Abschnitt 'Python-Umgebung (venv) und Pakete'
$Venv = Join-Path $Arbeitsordner 'venv'
$VPy = Join-Path $Venv 'Scripts\python.exe'
$Stand = Join-Path $Venv 'akkuwerkzeug-stand.txt'
$soll = 'Python ' + $PyVersion + "`n" + (Get-Content -LiteralPath (Join-Path $Quelle 'requirements-win.txt') -Raw)
$ist = ''
if (Test-Path -LiteralPath $Stand) { $ist = Get-Content -LiteralPath $Stand -Raw }
if ($NeueUmgebung -or -not (Test-Path -LiteralPath $VPy) -or ($ist -ne $soll)) {
    if (Test-Path -LiteralPath $Venv) {
        Schreibe 'Alte Umgebung paßt nicht mehr – wird neu angelegt.'
        Remove-Item -LiteralPath $Venv -Recurse -Force
    }
    $rc = Starte $Python ($PyArgs + @('-m', 'venv', $Venv))
    if ($rc -ne 0 -or -not (Test-Path -LiteralPath $VPy)) {
        Abbruch 'Die Python-Umgebung (venv) ließ sich nicht anlegen.' @(
            'Python 3.12 neu installieren, mit allen Standard-Haken (auch "pip" und "venv").',
            'Dann bauen.bat noch einmal starten.')
    }
    $rc = Starte $VPy @('-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', '--progress-bar', 'off',
                        '--only-binary=:all:', '--no-deps', '-r', (Join-Path $Quelle 'requirements-win.txt'))
    if ($rc -ne 0) {
        if (Ausgabe-Enthaelt 'getaddrinfo|NewConnectionError|Max retries|timed out|ConnectTimeout|Temporary failure|SSLError|ProxyError') {
            Abbruch 'Die Pakete ließen sich nicht aus dem Internet laden (keine Verbindung zu pypi.org).' (Netz-Hinweise)
        }
        Abbruch ('pip konnte die Pakete nicht installieren (Code ' + $rc + ').') @(
            'Bitte das Bauprotokoll an Claude geben – Claude sieht darin, welches Paket fehlt.')
    }
    Set-Content -LiteralPath $Stand -Value $soll -NoNewline -Encoding UTF8
} else {
    Schreibe 'Vorhandene Umgebung paßt (gleiches Python, gleiche Paketliste) – wird wiederverwendet.'
}
# Vollständigkeit prüfen (nur Hinweis) / check completeness (notice only)
$rc = Starte $VPy @('-m', 'pip', 'check', '--disable-pip-version-check')
if ($rc -ne 0) { Schreibe 'HINWEIS: "pip check" meldet etwas (siehe oben). Der Bau geht trotzdem weiter.' 'Yellow' }
$null = Starte $VPy @('-m', 'pip', 'freeze', '--disable-pip-version-check')

# Handbuch-Fassung in der Arbeitskopie aus MAC_VERSION setzen (das Projekt selbst bleibt unverändert).
# Set the manual version in the working copy from MAC_VERSION (the project itself stays unchanged).
$rc = Starte $VPy @('-X', 'utf8', (Join-Path $Quelle 'handbuch_fassung.py'), (Join-Path $Quelle 'src'))
if ($rc -ne 0) { Abbruch ('Die Handbuch-Fassung ließ sich nicht setzen (Code ' + $rc + ').') @('Bitte das Bauprotokoll an Claude geben.') }

# --------------------------------------------------------------------------- 5. PyInstaller
Abschnitt 'Programm bauen (PyInstaller, dauert einige Minuten)'
$Dist = Join-Path $Arbeitsordner 'dist'
$Work = Join-Path $Arbeitsordner 'build'
$rc = Starte $VPy @('-m', 'PyInstaller', '--noconfirm', '--clean', '--log-level', 'WARN',
                    '--distpath', $Dist, '--workpath', $Work, (Join-Path $Quelle 'ALC7000-win.spec'))
$Fertig = Join-Path $Dist $NAME
$Exe = Join-Path $Fertig ($NAME + '.exe')
$ExeK = Join-Path $Fertig ($NAME_KONSOLE + '.exe')
if ($rc -ne 0 -or -not (Test-Path -LiteralPath $Exe)) {
    $h = @('Bitte das Bauprotokoll an Claude geben.')
    if (Ausgabe-Enthaelt 'PermissionError|Access is denied|Zugriff verweigert') {
        $h = @('Eine Datei war gesperrt – oft durch den Virenschutz oder ein noch offenes Akku-Werkzeug.',
               'Offene Akku-Werkzeug-Fenster in der VM schließen, dann bauen.bat noch einmal starten.') + $h
    }
    Abbruch ('PyInstaller ist nicht fertig geworden (Code ' + $rc + ').') $h
}
# Inhalt prüfen / check contents
$fehlt = @()
foreach ($f in @($ExeK, (Join-Path $Fertig '_internal\pyalc7t\Manual\bedienung\bedienung.de.html'),
                 (Join-Path $Fertig '_internal\pyalc7t\icons\programmsymbol.png'),
                 (Join-Path $Fertig '_internal\pyalc7t\treiber\alc7000.toml'),
                 (Join-Path $Fertig '_internal\pyalc7t\akkuvorlagen\mitgeliefert.toml'))) {
    if (-not (Test-Path -LiteralPath $f)) { $fehlt += $f }
}
if ($fehlt.Count -gt 0) {
    Abbruch ('Im fertigen Programm fehlen Dateien: ' + ($fehlt -join ', ')) @('Bitte das Bauprotokoll an Claude geben.')
}
# Paketprüfung: keine fremden oder internen Dateien im Ergebnis (Firmware, Fremd-PDFs, Schlüssel, Notizen …).
# Package check: no foreign or internal files in the result (firmware, foreign PDFs, keys, notes …).
$rc = Starte $VPy @('-X', 'utf8', (Join-Path $Quelle 'paket_pruefen.py'), $Fertig)
if ($rc -ne 0) {
    Abbruch ('Die Paketprüfung hat fremde oder interne Dateien im fertigen Programm gefunden (Code ' + $rc + ').') @(
        'Die Funde stehen oben im Protokoll (Zeilen mit FUND / FINDING).',
        'Bitte das Bauprotokoll an Claude geben – es wird nichts weitergegeben.')
}
Schreibe 'Paketprüfung: sauber.' 'Green'
# PyInstallers Liste fehlender Module (meist harmlos) neben das Protokoll legen.
# Put PyInstaller's list of missing modules (mostly harmless) next to the log.
$warn = Join-Path $Work 'ALC7000-win\warn-ALC7000-win.txt'
if (Test-Path -LiteralPath $warn) {
    $script:WarnPfad = Join-Path $Ergebnis ('PyInstaller-Warnliste ' + $Version + '.txt')
    Copy-Item -LiteralPath $warn -Destination $script:WarnPfad -Force
}
$groesse = [math]::Round(((Get-ChildItem -LiteralPath $Fertig -Recurse -File | Measure-Object -Property Length -Sum).Sum) / 1MB, 0)
Schreibe ('Gebaut: ' + $Fertig + '  (' + $groesse + ' MB)') 'Green'

# --------------------------------------------------------------------------- 6. Kurzprobe / quick test
$Probe = 'nicht gemacht'
if (-not $OhneProbe) {
    Abschnitt 'Kurzprobe des fertigen Programms (unsichtbar, eigener leerer Datenordner)'
    $ProbeOrdner = Join-Path $Arbeitsordner 'probe'
    if (Test-Path -LiteralPath $ProbeOrdner) { Remove-Item -LiteralPath $ProbeOrdner -Recurse -Force }
    New-Item -ItemType Directory -Path $ProbeOrdner -Force | Out-Null
    # Datenordner auf den Probeordner umlenken – die echten Einstellungen bleiben unberührt.
    # Redirect the data folder to the test folder – the real settings stay untouched.
    $altAppData = $env:APPDATA; $altLocal = $env:LOCALAPPDATA; $altQpa = $env:QT_QPA_PLATFORM
    $env:APPDATA = Join-Path $ProbeOrdner 'Roaming'
    $env:LOCALAPPDATA = Join-Path $ProbeOrdner 'Local'
    New-Item -ItemType Directory -Path $env:APPDATA, $env:LOCALAPPDATA -Force | Out-Null
    # Mac-App 0.9.3 (N1): auch den Benutzerordner umlenken (USERPROFILE, HOMEDRIVE/HOMEPATH, HOME) – sonst legte
    # die Probe ihre Sicherung im echten Dokumente-Ordner an. Danach wird alles zurückgesetzt und der Wegwerf-Ordner
    # gelöscht. Ein vorher fehlendes HOME wird mit $null wieder entfernt.
    # 0.9.3 (N1): also redirect the user folder (USERPROFILE, HOMEDRIVE/HOMEPATH, HOME) – otherwise the check put its
    # backup into the real Documents folder. Afterwards everything is restored and the throw-away folder deleted.
    # A HOME that was missing before is removed again with $null.
    $altUserProfile = $env:USERPROFILE; $altHomeDrive = $env:HOMEDRIVE; $altHomePath = $env:HOMEPATH; $altHome = $env:HOME
    $ProbeHeim = Join-Path $ProbeOrdner 'Heim'
    New-Item -ItemType Directory -Path (Join-Path $ProbeHeim 'Documents') -Force | Out-Null
    $ProbeHeimVoll = (Resolve-Path -LiteralPath $ProbeHeim).ProviderPath
    $env:USERPROFILE = $ProbeHeimVoll
    $env:HOMEDRIVE = [System.IO.Path]::GetPathRoot($ProbeHeimVoll).TrimEnd('\')
    $env:HOMEPATH = $ProbeHeimVoll.Substring($env:HOMEDRIVE.Length)
    $env:HOME = $ProbeHeimVoll
    $probeOk = $true
    try {
        # a) Dienst ohne Bildschirm: Beispiel schreiben und prüfen / headless service: write example and check
        $toml = Join-Path $ProbeOrdner 'Dienst.toml'
        $rc = Starte $ExeK @('--dienst', '--beispiel', $toml)
        $rc2 = Starte $ExeK @('--dienst', '--pruefen', '--config', $toml)
        if ($rc -eq 0 -and $rc2 -eq 0 -and (Ausgabe-Enthaelt 'Konfiguration in Ordnung')) {
            Schreibe 'Probe Dienst: in Ordnung.' 'Green'
        } else {
            Schreibe ('Probe Dienst: NICHT in Ordnung (Codes ' + $rc + '/' + $rc2 + ').') 'Red'
            $probeOk = $false
        }
        # b) Programmfenster unsichtbar starten, 25 s laufen lassen, dann beenden
        #    start the program window invisibly, let it run 25 s, then end it
        $env:QT_QPA_PLATFORM = 'offscreen'
        $aus = Join-Path $ProbeOrdner 'fenster-ausgabe.txt'
        $err = Join-Path $ProbeOrdner 'fenster-fehler.txt'
        $p = Start-Process -FilePath $ExeK -PassThru -WindowStyle Hidden -RedirectStandardOutput $aus -RedirectStandardError $err
        Start-Sleep -Seconds 25
        $lief = -not $p.HasExited
        if ($lief) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2 }
        Schreibe '--- Ausgabe des Programms bei der Probe / program output during the test ---' 'DarkGray'
        $text = ''
        foreach ($d in @($aus, $err)) {
            if (Test-Path -LiteralPath $d) {
                $t = Get-Content -LiteralPath $d -Raw -Encoding UTF8
                if ($t) { Schreibe $t; $text += $t }
            }
        }
        Schreibe '--- Ende der Ausgabe ---' 'DarkGray'
        if ($text -match 'Could not find the Qt platform plugin|could not load the Qt platform plugin') {
            Schreibe 'Probe Fenster: ging nicht unsichtbar (Qt-Baustein "offscreen" fehlt) – kein Fehler des Programms.' 'Yellow'
        } elseif ($lief -and ($text -notmatch 'Traceback')) {
            Schreibe 'Probe Fenster: Programm startete und lief 25 Sekunden ohne Absturz.' 'Green'
        } else {
            Schreibe ('Probe Fenster: NICHT in Ordnung (Programm lief: ' + $lief + ').') 'Red'
            $probeOk = $false
        }
    } catch {
        Schreibe ('Probe ging nicht: ' + $_.Exception.Message) 'Yellow'
        $probeOk = $false
    } finally {
        $env:APPDATA = $altAppData; $env:LOCALAPPDATA = $altLocal; $env:QT_QPA_PLATFORM = $altQpa
        $env:USERPROFILE = $altUserProfile; $env:HOMEDRIVE = $altHomeDrive; $env:HOMEPATH = $altHomePath
        $env:HOME = $altHome
        # Wegwerf-Benutzerordner der Probe löschen (Ausgabedateien im Probeordner bleiben zum Nachlesen)
        # delete the check's throw-away user folder (output files in the test folder stay for reading)
        if (Test-Path -LiteralPath $ProbeHeim) {
            Remove-Item -LiteralPath $ProbeHeim -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    if ($probeOk) { $Probe = 'in Ordnung' } else { $Probe = 'MIT FEHLERN (siehe oben)' }
}

# Mac-App 0.9.3.1 (vierter Windows-Test): mit fehlerhafter Kurzprobe kein Ergebnis und kein ZIP ablegen
# 0.9.3.1 (fourth Windows test): with a failed quick test, store no result and no ZIP
if (-not $OhneProbe -and $Probe -ne 'in Ordnung') {
    Abbruch ('Kurzprobe nicht in Ordnung – kein Ergebnis und kein ZIP abgelegt.') @(
        'Die Meldungen der Kurzprobe oben lesen (Probeordner: ' + (Join-Path $Arbeitsordner 'probe') + ').',
        'Nach der Behebung bauen.bat noch einmal starten.')
}

# --------------------------------------------------------------------------- 7. Ergebnis / result
Abschnitt 'Ergebnis ablegen'
$ZielProg = Join-Path $Ergebnis $NAME
if (Test-Path -LiteralPath $ZielProg) { Remove-Item -LiteralPath $ZielProg -Recurse -Force }
Copy-Item -LiteralPath $Fertig -Destination $ZielProg -Recurse
$script:ZipPfad = Join-Path $Ergebnis ($NAME + ' Ver. ' + $Version + ' Win.zip')
if (Test-Path -LiteralPath $script:ZipPfad) { Remove-Item -LiteralPath $script:ZipPfad -Force }
try {
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory($ZielProg, $script:ZipPfad,
        [System.IO.Compression.CompressionLevel]::Optimal, $true)
    Schreibe ('ZIP: ' + $script:ZipPfad)
} catch {
    Schreibe ('ZIP ging nicht: ' + $_.Exception.Message) 'Yellow'
    $script:ZipPfad = $null
}

# Serielle Schnittstellen und USB-Seriell-Adapter auflisten (nur lesen) / list serial ports and adapters (read only)
Abschnitt 'Serielle Schnittstellen in dieser VM (nur zur Info)'
try {
    $ports = @(Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match '\(COM\d+\)' -or $_.PNPDeviceID -match 'VID_067B' })
    if ($ports.Count -eq 0) {
        Schreibe 'Keine COM-Schnittstelle gefunden. (Normal, wenn der USB-Adapter am Mac hängt und nicht an der VM.)'
    }
    foreach ($q in $ports) {
        Schreibe ('  ' + $q.Name + '  [' + $q.PNPDeviceID + ']  Status: ' + $q.Status + ', Fehlercode: ' + $q.ConfigManagerErrorCode)
        if ($q.PNPDeviceID -match 'VID_067B' -and $q.ConfigManagerErrorCode -ne 0) {
            Schreibe '  HINWEIS Prolific PL2303: Der Treiber läuft nicht (Fehlercode oben). Siehe LIESMICH.md, Abschnitt "Prolific".' 'Yellow'
        }
    }
} catch { Schreibe '(Schnittstellen nicht ermittelt)' }

Schreibe ''
Schreibe '##############################################################' 'Green'
Schreibe ('FERTIG: ' + $NAME + ' ' + $Version + ' für Windows ist gebaut.') 'Green'
if ($Probe -eq 'in Ordnung') { Schreibe ('Kurzprobe: ' + $Probe) 'Green' } else { Schreibe ('Kurzprobe: ' + $Probe) 'Yellow' }
Schreibe ''
Schreibe 'Das Programm liegt hier (den ganzen Ordner zusammen lassen!):'
Schreibe ('  ' + $ZielProg)
Schreibe ('  Starten mit: ' + $NAME + '.exe')
if ($script:ZipPfad) { Schreibe ('ZIP zum Weitergeben: ' + $script:ZipPfad) }
Schreibe ''
Schreibe 'Bitte diese Datei an Claude geben (das Bauprotokoll):' 'Yellow'
Schreibe ('  ' + $script:LogPfad) 'Yellow'
Schreibe ('(eine Kopie von Protokoll und ZIP kommt, wenn möglich, auch nach ' + (Join-Path $PSScriptRoot 'Ergebnis') + ')') 'Yellow'
Schreibe '##############################################################' 'Green'
$script:Log.Close(); $script:Log = $null
Kopiere-Zurueck
try { Start-Process explorer.exe -ArgumentList ('"' + $Ergebnis + '"') } catch { }
exit 0
