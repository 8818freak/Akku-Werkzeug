@echo off
REM ==========================================================================================================
REM  Mathias Akku-Werkzeug - Windows-Bau starten (Doppelklick)
REM  Mathias Akku-Werkzeug - start the Windows build (double-click)
REM
REM  DE: Diese Datei startet nur bauen.ps1 (PowerShell), dort steht die eigentliche Arbeit.
REM      Diese Datei ist bewusst nur ASCII (ohne Umlaute), damit die Eingabeaufforderung sie sicher liest.
REM      Laeuft auch direkt von einer Freigabe (\\vmware-host\...): gebaut wird immer in C:\Akku-Werkzeug-Bau.
REM  EN: This file only starts bauen.ps1 (PowerShell), which does the actual work.
REM      This file is deliberately ASCII only (no umlauts) so the command prompt reads it safely.
REM      Also works directly from a share (\\vmware-host\...): the build always happens in C:\Akku-Werkzeug-Bau.
REM
REM  Weitergereichte Schalter / passed-on switches:  -OhneProbe  -NeueUmgebung  -Arbeitsordner D:\Bau
REM ==========================================================================================================
setlocal
title Akku-Werkzeug fuer Windows bauen

where powershell.exe >nul 2>nul
if errorlevel 1 (
    echo.
    echo FEHLER: Windows PowerShell wurde nicht gefunden.
    echo Das ist ungewoehnlich fuer Windows 10/11. Bitte Claude Bescheid geben.
    echo.
    pause
    exit /b 1
)

REM DE: -ExecutionPolicy Bypass gilt nur fuer diesen einen Aufruf, an Windows wird nichts dauerhaft verstellt.
REM EN: -ExecutionPolicy Bypass applies to this one call only, nothing in Windows is changed permanently.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0bauen.ps1" %*
set RC=%ERRORLEVEL%

echo.
if "%RC%"=="0" (
    echo Fertig. Das Fenster kann jetzt geschlossen werden.
) else (
    echo Es gab einen Fehler ^(Code %RC%^). Bitte die Meldung oben lesen.
    echo Das Bauprotokoll bitte an Claude geben.
)
echo.
pause
exit /b %RC%
