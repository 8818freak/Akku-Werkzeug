@echo off
rem Mathias Akku-Werkzeug - "Auf Pi-Karte kopieren" (Windows, Weg A). Doppelklick; ohne Python, ohne Verwalterrechte.
rem Mathias Akku-Werkzeug - "copy to Pi card" (Windows, way A). Double-click; no Python, no admin rights.
rem
rem Der eigentliche Ablauf steht unten als PowerShell-Teil (PowerShell 5.1 ist in Windows 10/11 enthalten) und tut
rem dasselbe wie "Auf Pi-Karte kopieren.command" am Mac:
rem   1. Laufwerk "bootfs" suchen (oder Pfad als erstes Argument), pruefen (cmdline.txt, config.txt, cloud-init-
rem      Fassung, kein firstrun.sh), genug Platz.
rem   2. Ordner akkuwerkzeug\ auf die Karte kopieren, Pruefsummen (SHA256SUMS) pruefen.
rem   3. user-data: Imager-Anpassung bleibt erhalten (Sicherung user-data.vor-akkuwerkzeug), nur der Aufruf von
rem      erststart.sh kommt in "runcmd" (und hostname: akkuwerkzeug, falls keiner gesetzt ist). Ohne Anpassung wird
rem      akkuwerkzeug\user-data.akkuwerkzeug genommen, mit deutlicher Warnung.
rem The PowerShell part below does the same as the Mac starter: find/check bootfs, copy akkuwerkzeug\, verify
rem SHA256SUMS, keep the Imager user-data and only add the erststart.sh call (backup user-data.vor-akkuwerkzeug).
rem
rem Aufruf / usage:  "Auf Pi-Karte kopieren.bat" [LAUFWERK-ODER-PFAD]     (AKKU_OHNE_PAUSE=1: ohne Pause / no pause)
rem Rueckgabe / exit code: 0 = fertig (auch mit Warnung), 1 = Fehler.
rem Lizenz / licence: GPL v2 oder spaeter / GPL v2 or later.
setlocal
chcp 65001 >nul
set "AKKU_SKRIPT=%~f0"
set "AKKU_QUELLE=%~dp0akkuwerkzeug"
set "AKKU_ZIEL=%~1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:AKKU_SKRIPT,[Text.Encoding]::UTF8); $m='#'+'POWERSHELL-TEIL'+'#'; $global:AkkuRC=1; Invoke-Expression $t.Substring($t.IndexOf($m)+$m.Length); exit $global:AkkuRC"
set "AKKU_RC=%ERRORLEVEL%"
if not defined AKKU_OHNE_PAUSE pause
exit /b %AKKU_RC%

#POWERSHELL-TEIL#
# Ab hier PowerShell (wird von der Zeile oben gelesen und ausgefuehrt; cmd liest nicht bis hierher).
# From here PowerShell (read and run by the line above; cmd never gets this far).
$ErrorActionPreference = 'Stop'
$global:AkkuRC = 1
$Aufruf = '[ bash, /boot/firmware/akkuwerkzeug/erststart.sh ]'
$Quelle = $env:AKKU_QUELLE
$Utf8 = New-Object System.Text.UTF8Encoding $false

function Fehler([string]$de, [string]$en) { throw ("FEHLER: " + $de + "`nERROR:  " + $en) }
function IstBootfs([string]$p) {
   return ((Test-Path -LiteralPath (Join-Path $p 'cmdline.txt')) -and (Test-Path -LiteralPath (Join-Path $p 'config.txt')))
}
function OrdnerKB([string]$p) {
   if (-not (Test-Path -LiteralPath $p)) { return 0 }
   $s = (Get-ChildItem -LiteralPath $p -Recurse -File -Force | Measure-Object -Property Length -Sum).Sum
   if ($null -eq $s) { $s = 0 }
   return [int64][math]::Ceiling($s / 1024)
}

try {
   Write-Host "Mathias Akku-Werkzeug – Auf Pi-Karte kopieren / copy to Pi card"
   Write-Host "================================================================"
   if (-not ((Test-Path -LiteralPath (Join-Path $Quelle 'SHA256SUMS')) -and (Test-Path -LiteralPath (Join-Path $Quelle 'erststart.sh')))) {
      Fehler 'Der Ordner „akkuwerkzeug“ fehlt neben diesem Starter. Das Zip bitte ganz auspacken (nicht im Zip-Fenster starten).' `
             'The folder "akkuwerkzeug" is missing next to this starter. Please unpack the whole zip (do not run it inside the zip window).'
   }

   # 1. Karte finden / find the card
   $Ziel = $env:AKKU_ZIEL
   if ($Ziel) {
      if ($Ziel -match '^[A-Za-z]:?$') { $Ziel = $Ziel.Substring(0, 1) + ':\' }
   } else {
      $treffer = @()
      foreach ($d in [IO.DriveInfo]::GetDrives()) {
         if ($d.IsReady -and (IstBootfs $d.RootDirectory.FullName)) { $treffer += $d.RootDirectory.FullName }
      }
      if ($treffer.Count -gt 1) { Fehler 'Mehrere Pi-Karten (bootfs) gefunden. Bitte nur eine Karte einstecken.' 'Several Pi cards (bootfs) found. Please insert only one card.' }
      if ($treffer.Count -eq 0) { Fehler 'Keine Pi-Karte (Laufwerk „bootfs“) gefunden. Karte nach dem Schreiben mit dem Imager wieder einstecken.' 'No Pi card (drive "bootfs") found. Re-insert the card after writing it with the Imager.' }
      $Ziel = $treffer[0]
   }
   if (-not (IstBootfs $Ziel)) { Fehler "$Ziel ist keine Pi-Karte (cmdline.txt/config.txt fehlen)." "$Ziel is not a Pi card (cmdline.txt/config.txt missing)." }
   $Ziel = (Resolve-Path -LiteralPath $Ziel).ProviderPath
   Write-Host "Karte / card: $Ziel"
   $UD = Join-Path $Ziel 'user-data'
   if ((Test-Path -LiteralPath (Join-Path $Ziel 'firstrun.sh')) -or
       (-not (Test-Path -LiteralPath $UD) -and -not (Test-Path -LiteralPath (Join-Path $Ziel 'meta-data')))) {
      Fehler 'Auf der Karte ist eine ältere Fassung von Raspberry Pi OS (ohne cloud-init). Bitte im Imager das aktuelle „Raspberry Pi OS Lite (64-bit)“ wählen und neu schreiben.' `
             'The card holds an older Raspberry Pi OS (without cloud-init). Please choose the current "Raspberry Pi OS Lite (64-bit)" in the Imager and write again.'
   }

   # Platz / space
   $noetig = (OrdnerKB $Quelle) + 1024
   $ZielOrdner = Join-Path $Ziel 'akkuwerkzeug'
   $frei = [int64]((New-Object IO.DriveInfo ([IO.Path]::GetPathRoot((Resolve-Path -LiteralPath $Ziel).ProviderPath))).AvailableFreeSpace / 1024)
   $frei += (OrdnerKB $ZielOrdner)
   if ($frei -lt $noetig) { Fehler "Zu wenig Platz auf der Karte: nötig $noetig KB, frei $frei KB." "Not enough space on the card: needed $noetig KB, free $frei KB." }

   # 2. Kopieren und prüfen / copy and verify
   Write-Host "Kopiere / copying akkuwerkzeug\ ($noetig KB) …"
   if (Test-Path -LiteralPath $ZielOrdner) { Remove-Item -LiteralPath $ZielOrdner -Recurse -Force }
   Copy-Item -LiteralPath $Quelle -Destination $ZielOrdner -Recurse -Force
   $falsch = 0; $anzahl = 0
   foreach ($zeile in [IO.File]::ReadAllLines((Join-Path $ZielOrdner 'SHA256SUMS'))) {
      if ($zeile -notmatch '^([0-9a-fA-F]{64}) [ *](.+)$') { continue }
      $anzahl++
      $datei = Join-Path $ZielOrdner ($Matches[2] -replace '/', '\')
      if (-not (Test-Path -LiteralPath $datei) -or
          (Get-FileHash -LiteralPath $datei -Algorithm SHA256).Hash -ne $Matches[1].ToUpper()) { $falsch++ }
   }
   if ($anzahl -eq 0 -or $falsch -gt 0) {
      Fehler 'Prüfsummen auf der Karte falsch. Karte neu schreiben oder andere Karte nehmen.' 'Checksums on the card are wrong. Write the card again or use another card.'
   }
   Write-Host "Prüfsummen OK / checksums OK ($anzahl)"

   # 3. user-data
   $Warnung = $false
   $Sicherung = Join-Path $Ziel 'user-data.vor-akkuwerkzeug'
   $text = ''
   if (Test-Path -LiteralPath $UD) { $text = [IO.File]::ReadAllText($UD) }
   $zeilen = @($text -replace "`r", '' -split "`n")
   if ($text.Length -gt 0 -and $zeilen[$zeilen.Count - 1] -eq '') { $zeilen = @($zeilen[0..($zeilen.Count - 2)]) }
   $inhalt = @($zeilen | Where-Object { $_ -notmatch '^\s*#' -and $_ -match '\S' })
   if ($text -match 'akkuwerkzeug/erststart\.sh') {
      Write-Host 'user-data: Akku-Werkzeug ist schon eingetragen / already entered'
   } elseif ($inhalt.Count -eq 0) {
      if ((Test-Path -LiteralPath $UD) -and -not (Test-Path -LiteralPath $Sicherung)) { Copy-Item -LiteralPath $UD -Destination $Sicherung }
      Copy-Item -LiteralPath (Join-Path $Quelle 'user-data.akkuwerkzeug') -Destination $UD -Force
      $Warnung = $true
      Write-Host 'user-data: keine Imager-Anpassung gefunden, Vorgabe des Akku-Werkzeugs eingesetzt'
      Write-Host '           no Imager customisation found, Akku-Werkzeug default used'
   } else {
      $hatRuncmd = @($zeilen | Where-Object { $_ -match '^runcmd:' }).Count -gt 0
      $start = -1
      for ($i = 0; $i -lt $zeilen.Count; $i++) { if ($zeilen[$i] -match '^runcmd:[ \t]*(#.*)?$') { $start = $i; break } }
      if ($hatRuncmd -and $start -lt 0) {
         Fehler 'user-data hat „runcmd“ in einer Form, die der Starter nicht zusammenführen kann. Bitte von Hand ergänzen (Einrichtungshandbuch, Abschnitt „Von Hand“).' `
                'user-data has "runcmd" in a form the starter cannot merge. Please add it by hand (setup manual, section "By hand").'
      }
      if (-not (Test-Path -LiteralPath $Sicherung)) { Copy-Item -LiteralPath $UD -Destination $Sicherung }
      $neu = New-Object System.Collections.Generic.List[string]
      if ($start -ge 0) {
         # Ende des runcmd-Blocks / end of the runcmd block
         $ende = $zeilen.Count
         for ($j = $start + 1; $j -lt $zeilen.Count; $j++) {
            $z = $zeilen[$j]
            if ($z -match '^[ \t]*$' -or $z -match '^[ \t]' -or $z -match '^-' -or $z -match '^#') { continue }
            $ende = $j; break
         }
         $einzug = '  '
         for ($j = $start + 1; $j -lt $ende; $j++) { if ($zeilen[$j] -match '^([ \t]*)-') { $einzug = $Matches[1]; break } }
         $letzte = $start
         for ($j = $start + 1; $j -lt $ende; $j++) { if ($zeilen[$j] -notmatch '^[ \t]*$' -and $zeilen[$j] -notmatch '^[ \t]*#') { $letzte = $j } }
         for ($i = 0; $i -lt $zeilen.Count; $i++) {
            $neu.Add($zeilen[$i])
            if ($i -eq $letzte) { $neu.Add($einzug + '- ' + $Aufruf) }
         }
      } else {
         foreach ($z in $zeilen) { $neu.Add($z) }
         $neu.Add(''); $neu.Add('# Mathias Akku-Werkzeug: Ersteinrichtung / first-boot setup'); $neu.Add('runcmd:'); $neu.Add('  - ' + $Aufruf)
      }
      if (@($zeilen | Where-Object { $_ -match '^hostname:' }).Count -eq 0) {
         $neu.Add(''); $neu.Add('hostname: akkuwerkzeug'); $neu.Add('manage_etc_hosts: true')
      }
      # UTF-8 ohne BOM und LF – sonst erkennt cloud-init „#cloud-config“ nicht / UTF-8 without BOM, LF line ends
      [IO.File]::WriteAllText($UD, (($neu -join "`n") + "`n"), $Utf8)
      Write-Host 'user-data: Imager-Anpassung übernommen, Aufruf von erststart.sh ergänzt (Sicherung: user-data.vor-akkuwerkzeug)'
      Write-Host '           Imager customisation kept, erststart.sh call added (backup: user-data.vor-akkuwerkzeug)'
   }
   if (-not ([IO.File]::ReadAllText($UD) -match 'akkuwerkzeug/erststart\.sh')) { Fehler 'user-data ließ sich nicht schreiben.' 'Could not write user-data.' }

   $name = 'akkuwerkzeug'
   foreach ($z in [IO.File]::ReadAllLines($UD)) {
      if ($z -match '^hostname:\s*(.+)$') { $name = ($Matches[1] -replace '["''\s]', ''); break }
   }
   Write-Host ''
   Write-Host 'FERTIG: Die Karte ist vorbereitet. / DONE: the card is prepared.' -ForegroundColor Green
   if ($Warnung) {
      Write-Host ''
      Write-Host 'WARNUNG: Ohne Imager-Anpassung legt der Pi keinen Benutzer an. Raspberry Pi OS fragt beim ersten Start am' -ForegroundColor Yellow
      Write-Host '         Bildschirm danach (Bildschirm und Tastatur nötig). Empfohlen: Karte im Imager mit Anpassungen' -ForegroundColor Yellow
      Write-Host '         (mindestens Benutzer und Kennwort) neu schreiben und diesen Starter noch einmal ausführen.' -ForegroundColor Yellow
      Write-Host 'WARNING: without Imager customisation the Pi creates no user. Raspberry Pi OS asks for one on screen at first' -ForegroundColor Yellow
      Write-Host '         boot (screen and keyboard needed). Recommended: write the card again in the Imager with customisation' -ForegroundColor Yellow
      Write-Host '         (at least user and password) and run this starter again.' -ForegroundColor Yellow
   }
   Write-Host 'Karte über „Hardware sicher entfernen“ auswerfen, dann in den Pi stecken.'
   Write-Host 'Eject the card via "Safely Remove Hardware", then insert it into the Pi.'
   Write-Host "Dann: LAN-Kabel, Strom, fünf bis zehn Minuten warten, im Browser http://$name.local:8657/ öffnen."
   Write-Host "Then: LAN cable, power, wait five to ten minutes, open http://$name.local:8657/ in the browser."
   $global:AkkuRC = 0
} catch {
   Write-Host ''
   Write-Host $_.Exception.Message -ForegroundColor Red
   $global:AkkuRC = 1
}
