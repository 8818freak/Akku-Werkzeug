# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später): alles, was je Betriebssystem anders ist,
# an einer Stelle. Auf dem Mac verhalten sich alle Funktionen genau wie bisher.
# Mac app extension to pyalc7t (GPLv2 or later): everything that differs per operating system,
# in one place. On the Mac every function behaves exactly as before.
#
# Die Abfrage des Systems geschieht bei jedem Aufruf (sys.platform), damit Tests sie umstellen können.
# The system is checked on every call (sys.platform) so tests can switch it.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import glob
import os
import shutil
import subprocess
import sys

PROGNAME = "pyalc7t"


# --------------------------------------------------------------------------- System / system
def ist_mac():
   return sys.platform == "darwin"


def ist_windows():
   return sys.platform == "win32"


def ist_linux():
   return sys.platform.startswith("linux") or not (ist_mac() or ist_windows())


def systemname():
   """„macOS“ / „Windows“ / „Linux“ – für Texte. / For UI texts."""
   return "macOS" if ist_mac() else ("Windows" if ist_windows() else "Linux")


# --------------------------------------------------------------------------- Ordner / folders
# DE: Mac-App 0.9.3.1 (Mitteilungszentrale 28.12.2026): Testläufe schickten echte Mitteilungen („A7 – FEHLER Kanal 3“,
#     Testakkus B51-1 …). Im Testlauf wirkt nichts nach außen: keine Mitteilung/kein Ton/kein Öffnen/kein Kalender/
#     keine Mail/kein Neustart – Mitteilungen werden nur gesammelt (TEST_AUSGANG) und ausgegeben. Und der echte
#     Datenordner des Benutzers ist im Testlauf gesperrt. Testlauf = Umgebungsvariable PYALC7T_TEST=1 (setzt
#     werkzeuge/alle_tests.sh) oder unittest geladen und HOME in einem Scratch-Ordner (so starten alle Tests).
# EN: 0.9.3.1 (notification centre): test runs sent real notifications. In a test run nothing acts outwards: no
#     notification/sound/opening/calendar/mail/restart – notifications are only collected (TEST_AUSGANG) and printed.
#     The user's real data folder is locked in a test run. Test run = PYALC7T_TEST=1 or unittest loaded with HOME in
#     a scratch folder (that is how every test starts).
TEST_AUSGANG = []
_SCRATCH = ("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")


def testlauf():
   """DE: True in einem Testlauf (siehe oben). / EN: True in a test run (see above)."""
   if os.environ.get("PYALC7T_TEST") == "1":
      return True
   return "unittest" in sys.modules and os.environ.get("HOME", "").startswith(_SCRATCH)


def nach_aussen(art, *werte):
   """DE: Im Testlauf: Aufruf sammeln und False (nicht ausführen); sonst True. / EN: in a test run collect the call and
   return False (do not run it); otherwise True."""
   if not testlauf():
      return True
   TEST_AUSGANG.append((art,) + tuple(werte))
   print("%s / %s:" % T.beide("c_plattform.testlauf_nicht_raus"), art, *werte)
   return False


def _echtes_home():
   """Heimordner laut Benutzerdatenbank (nicht $HOME), sonst None.
   home folder from the user database (not $HOME), else None."""
   try:
      import pwd
      return pwd.getpwuid(os.getuid()).pw_dir
   except Exception:
      _plog.debug("_echtes_home: Heimordner", exc_info=True)
      return None


def daten_ordner():
   """Datenbank, Zustandsdateien, Kalenderdateien. / Database, state files, calendar files.
   Mac: ~/Library/Application Support/pyalc7t (wie bisher / as before);
   Windows: %APPDATA%\\pyalc7t (wie die pyalc7t-Konfiguration / same as the pyalc7t config);
   Linux: $XDG_DATA_HOME/pyalc7t bzw. / or ~/.local/share/pyalc7t."""
   if ist_mac():
      p = os.path.expanduser("~/Library/Application Support/pyalc7t")
      eh = _echtes_home()
      if testlauf() and eh and os.path.realpath(p).startswith(os.path.realpath(eh) + os.sep):
         raise RuntimeError("%s / %s: %%s" % T.beide("c_plattform.testlauf_echter_ordner") % p)
      return p
   if ist_windows():
      return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming"), PROGNAME)
   basis = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
   return os.path.join(basis, PROGNAME)


def log_ordner():
   """Diagnose-Protokolle. / Diagnostic logs.
   Mac: ~/Library/Logs (wie bisher / as before); Windows: %LOCALAPPDATA%\\pyalc7t\\Logs;
   Linux: $XDG_STATE_HOME/pyalc7t bzw. / or ~/.local/state/pyalc7t."""
   if ist_mac():
      return os.path.expanduser("~/Library/Logs")
   if ist_windows():
      basis = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
      o = os.path.join(basis, PROGNAME, "Logs")
   else:
      # DE: Mac-App 0.9.3.1 (Pi): AKKUWERKZEUG_PROTOKOLL_ORDNER setzt /usr/bin/akkuwerkzeug-dienst je nach Datenort –
      #     externes USB-Laufwerk (Protokoll wandert mit), RAM bei SD-Schonung/RAM-Puffer (/run/akkuwerkzeug/protokoll).
      #     Läßt sich der Ordner nicht anlegen, gilt der bisherige Ort. Mac/Windows unverändert.
      # EN: 0.9.3.1 (Pi): AKKUWERKZEUG_PROTOKOLL_ORDNER is set by /usr/bin/akkuwerkzeug-dienst according to the data
      #     location – external USB drive (log moves along), RAM with SD protection/RAM buffer. If the folder cannot
      #     be created, the previous place applies. Mac/Windows unchanged.
      gewuenscht = os.environ.get("AKKUWERKZEUG_PROTOKOLL_ORDNER")
      if gewuenscht:
         try:
            os.makedirs(gewuenscht, exist_ok=True)
            if os.access(gewuenscht, os.W_OK):
               return gewuenscht
         except OSError:
            _plog.debug("log_ordner: %s nicht nutzbar / not usable", gewuenscht, exc_info=True)
      o = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), PROGNAME)
   try:
      os.makedirs(o, exist_ok=True)
   except OSError:
      pass
   return o


def heim_ordner():
   """Mac-App 0.9.2: Benutzerordner aus der Umgebung (folgt einer Umlenkung, z. B. in Tests oder einer
   Testmaschine): Windows USERPROFILE, sonst HOME, sonst Path.home(); Mac/Linux HOME bzw. Path.home().
   Mac app 0.9.2: user folder from the environment (follows a redirection, e.g. in tests or on a test machine):
   Windows USERPROFILE, then HOME, then Path.home(); Mac/Linux HOME or Path.home()."""
   from pathlib import Path
   namen = ("USERPROFILE", "HOME") if ist_windows() else ("HOME",)
   for n in namen:
      w = os.environ.get(n)
      if w:
         return os.path.normpath(w)
   return str(Path.home())


def _unter(pfad, basis):
   """Liegt pfad in basis (oder ist es)? Groß-/Kleinschreibung wie das System. / is pfad inside (or equal to) basis?"""
   try:
      p = os.path.normcase(os.path.abspath(pfad)); b = os.path.normcase(os.path.abspath(basis))
      return os.path.commonpath([p, b]) == b
   except ValueError:                  # anderes Laufwerk / other drive
      return False


def dokumente_ordner():
   """Dokumente-Ordner des Benutzers. / The user's documents folder.
   Mac: <HOME>/Documents (wie bisher / as before). Windows/Linux (Mac-App 0.9.2): der Dokumente-Ordner des Systems
   (Windows auch mit OneDrive-Umleitung, Linux XDG „Dokumente“) nur, wenn er im Benutzerordner aus der Umgebung
   (heim_ordner) liegt; sonst <Benutzerordner>/Documents. So folgt der Ordner einer Umlenkung von USERPROFILE/HOME,
   statt über die Shell-API den echten Ordner zu treffen.
   Windows/Linux (Mac app 0.9.2): the system's documents folder (Windows incl. OneDrive redirection, Linux XDG) only
   if it lies inside the user folder from the environment (heim_ordner); otherwise <user folder>/Documents. So the
   folder follows a redirection of USERPROFILE/HOME instead of hitting the real folder via the shell API."""
   heim = heim_ordner()
   if ist_mac():
      return os.path.join(heim, "Documents")
   try:
      from PySide6 import QtCore
      p = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DocumentsLocation)
      if p and _unter(p, heim) and os.path.normcase(os.path.abspath(p)) != os.path.normcase(os.path.abspath(heim)):
         return os.path.normpath(p)
   except Exception:
      _plog.debug("dokumente_ordner: Qt-Standardpfad, Rückfall", exc_info=True)
   return os.path.join(heim, "Documents")


def fehlendes_laufwerk(pfad):
   """Name des Wechsel-/Netzlaufwerks, wenn der Pfad darauf liegt und es nicht eingehängt ist, sonst None.
   Name of the removable/network drive if the path is on it and it is not mounted, else None.
   Mac: /Volumes/<Name> (wie bisher / as before); Linux: /media/<Benutzer>/<Name>, /run/media/<Benutzer>/<Name>,
   /mnt/<Name>; Windows: Laufwerksbuchstabe ohne Laufwerk / drive letter without drive."""
   p = os.path.abspath(os.path.expanduser(pfad or os.sep))
   if ist_windows():
      lw, _ = os.path.splitdrive(p)
      if len(lw) == 2 and lw[1] == ":" and not os.path.exists(lw + "\\"):
         return lw
      return None
   teile = p.split(os.sep)
   if ist_mac():
      if len(teile) > 2 and teile[1] == "Volumes" and not os.path.ismount(os.sep.join(teile[:3])):
         return teile[2]
      return None
   for tiefe, kopf in ((4, ["", "media"]), (5, ["", "run", "media"]), (3, ["", "mnt"])):
      if len(teile) >= tiefe and teile[:len(kopf)] == kopf:
         wurzel = os.sep.join(teile[:tiefe])
         if not os.path.ismount(wurzel):
            return teile[tiefe - 1]
         return None
   return None


def dateiname_teil(text):
   """Text als Teil eines Datei-/Ordnernamens: „/“ → „-“ (Mac wie bisher); Windows zusätzlich \\ : * ? " < > |.
   Text as part of a file/folder name: "/" → "-" (Mac as before); Windows also \\ : * ? " < > |."""
   t = text.replace("/", "-")
   if ist_windows():
      for z in '\\:*?"<>|':
         t = t.replace(z, "-")
      t = t.rstrip(" .") or "-"
   return t


# --------------------------------------------------------------------------- Öffnen / open
def oeffnen(pfad):
   """Datei/Ordner mit dem Standardprogramm öffnen (nicht blockierend). True bei Erfolg.
   Open file/folder with the default application (non-blocking). True on success.
   Mac: „open“ wie bisher / as before; sonst / otherwise QDesktopServices."""
   if not nach_aussen("oeffnen", pfad):
      return True
   if ist_mac():
      try:
         subprocess.Popen(["open", pfad], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
         return True
      except Exception:
         return False
   try:
      from PySide6 import QtCore, QtGui
      return bool(QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(os.path.abspath(pfad))))
   except Exception:
      return False


def url_oeffnen(url):
   """Internetadresse im Standard-Browser öffnen. / Open a URL in the default browser."""
   if not nach_aussen("url", url):
      return True
   from PySide6 import QtCore, QtGui
   return bool(QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)))


def im_dateimanager_zeigen(pfad):
   """Datei im Finder/Explorer/Dateimanager markiert zeigen. / Reveal file in Finder/Explorer/file manager.
   Mac: „open -R“ wie bisher / as before; Windows: explorer /select; Linux: übergeordneten Ordner öffnen
   (über D-Bus FileManager1, sonst xdg-open) / open the parent folder (via D-Bus FileManager1, else xdg-open)."""
   if ist_mac():
      from PySide6 import QtCore
      QtCore.QProcess.startDetached("open", ["-R", pfad])
      return
   p = os.path.abspath(pfad)
   if ist_windows():
      from PySide6 import QtCore
      if QtCore.QProcess.startDetached("explorer", ["/select,", os.path.normpath(p)]):
         return
   elif shutil.which("dbus-send"):
      try:
         from PySide6 import QtCore
         uri = QtCore.QUrl.fromLocalFile(p).toString()
         r = subprocess.run(["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
                             "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                             "array:string:" + uri, "string:"], capture_output=True, timeout=5)
         if r.returncode == 0:
            return
      except Exception:
         pass
   oeffnen(p if os.path.isdir(p) else os.path.dirname(p))


def dateimanager():
   """„Finder“ / „Explorer“ / „Dateimanager“ – für Knopftexte. / For button texts."""
   return "Finder" if ist_mac() else ("Explorer" if ist_windows() else T.KText("c_plattform.dateimanager"))


def taste(text):
   """Mac-Tastenkürzel in Texten für Windows/Linux umschreiben: ⌘ → Strg+, ⌥ → Alt+, ⇧ → Umschalt+.
   Rewrite Mac shortcuts in texts for Windows/Linux. Auf dem Mac unverändert / unchanged on the Mac."""
   if ist_mac():
      return text
   return text.replace("⌥⌘", "Strg+Alt+").replace("⇧⌘", "Strg+Umschalt+").replace("⌘", "Strg+")


# --------------------------------------------------------------------------- Mitteilungen / notifications
_BOTE = [None]      # QObject im GUI-Thread / QObject living in the GUI thread
_TRAY = [None]


def _symbol():
   """Programmsymbol (Windows/Linux) aus pyalc7t/icons. / Program icon (Windows/Linux) from pyalc7t/icons."""
   from PySide6 import QtGui
   p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons", "programmsymbol.png")
   return QtGui.QIcon(p) if os.path.exists(p) else QtGui.QIcon()


def einrichten(app):
   """Beim Start im GUI-Thread aufrufen (nach QApplication). Mac: nichts.
   Call at startup in the GUI thread (after QApplication). Mac: nothing.
   Windows/Linux: Fenstersymbol, Bote für Mitteilungen aus Hintergrund-Threads, Symbol im Infobereich.
   Windows/Linux: window icon, messenger for notifications from background threads, tray icon."""
   if ist_mac():
      return
   from PySide6 import QtCore, QtWidgets
   sym = _symbol()
   if not sym.isNull():
      app.setWindowIcon(sym)

   class _Bote(QtCore.QObject):
      sig = QtCore.Signal(str, str)

   b = _Bote(app)
   b.sig.connect(_tray_zeigen)      # Signal aus anderem Thread → läuft im GUI-Thread / queued into GUI thread
   _BOTE[0] = b
   if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
      t = QtWidgets.QSystemTrayIcon(sym, app)
      t.setToolTip("Mathias Akku-Werkzeug")

      def aktiviert(grund):
         """Klick auf das Symbol holt das sichtbare Hauptfenster nach vorn.
         a click on the icon brings the visible main window to the front."""
         for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMainWindow) and w.isVisible():
               w.showNormal(); w.raise_(); w.activateWindow()
               break
      t.activated.connect(aktiviert)
      t.show()
      _TRAY[0] = t


def _tray_zeigen(titel, text):
   """Mitteilung über das Symbol der Leiste; ohne sichtbares Symbol auf die Konsole.
   notification via the tray icon; without a visible icon to the console."""
   t = _TRAY[0]
   if t is not None and t.isVisible():
      from PySide6 import QtWidgets
      t.showMessage(titel, text, QtWidgets.QSystemTrayIcon.Information, 15000)
   else:
      print("%s / %s:" % T.beide("c_plattform.mitteilung"), titel, "–", text)


def mitteilung(titel, text, art="info"):
   """Mitteilung (nicht blockierend, aus jedem Thread). / Notification (non-blocking, from any thread).
   art: fertig | fehler | erinnerung | info – Mac-App 3.3: je Art abschaltbar, Ton wählbar (hinweise.py).
   Mac: Mitteilungszentrale über osascript wie bisher / Notification Center via osascript as before;
   Linux: notify-send, falls vorhanden / if available, sonst / otherwise Infobereich (tray);
   Windows: Infobereich / tray (QSystemTrayIcon.showMessage → Windows-Benachrichtigung / toast)."""
   if not nach_aussen("mitteilung", titel, text, art):
      return
   try:
      from . import hinweise
      if not hinweise.art_an(art):
         print("%s / %s:" % T.beide("c_plattform.mitteilung_aus"), titel, "–", text)
         return
      ton = hinweise.ton()
   except Exception:
      _plog.debug("mitteilung: Ton-Einstellung, Rückfall", exc_info=True)
      ton = T.kennung("Glass")
   if ist_mac():
      def q(s):
         return s.replace("\\", "\\\\").replace('"', '\\"')
      try:
         skript = 'display notification "%s" with title "%s"' % (q(text), q(titel))
         if ton:
            skript += T.kennung(' sound name "%s"') % q(ton)
         subprocess.Popen(["osascript", "-e", skript],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
      except Exception:
         pass
      return
   if ist_linux() and shutil.which("notify-send"):
      try:
         subprocess.Popen(["notify-send", "-a", "Mathias Akku-Werkzeug", "-i", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "icons", "programmsymbol.png"), titel, text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
         return
      except Exception:
         pass
   b = _BOTE[0]
   if b is not None:
      b.sig.emit(titel, text)
   else:
      print("%s / %s:" % T.beide("c_plattform.mitteilung"), titel, "–", text)


# --------------------------------------------------------------------------- Kalender / calendar
def kalender_direkt():
   """Kann die App Termine direkt eintragen (und später löschen)? Nur Mac (Programm „Kalender“ über AppleScript).
   Can the app add (and later delete) events directly? Mac only (Calendar app via AppleScript).
   Sonst / otherwise: .ics-Datei an das Standard-Kalenderprogramm übergeben / hand .ics file to the default calendar app."""
   return ist_mac()


def kalender_programm():
   """Beschreibung des Kalenderprogramms für Texte. / Description of the calendar program for texts."""
   if ist_mac():
      return T.KText("c_plattform.kalender_mac")
   if ist_windows():
      return T.KText("c_plattform.kalender_windows")
   return T.KText("c_plattform.kalender_linux")


# --------------------------------------------------------------------------- Schnittstellen / serial ports
def serielle_ports():
   """Liste möglicher serieller Schnittstellen. / List of candidate serial ports.
   Mac: /dev/cu.* ohne Bluetooth/debug-console (wie bisher / as before);
   Windows: COMx aus der Registry (wie pyalc7t) plus pyserial; Linux: ttyUSB*/ttyACM* + pyserial (ttyS* nur echte)."""
   if ist_mac():
      return [d for d in sorted(glob.glob("/dev/cu.*")) if "Bluetooth" not in d and "debug-console" not in d]
   ports = []
   if ist_windows():
      try:
         import winreg
         with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"Hardware\DeviceMap\SerialComm", 0,
                             winreg.KEY_QUERY_VALUE | winreg.KEY_ENUMERATE_SUB_KEYS) as key:
            for i in range(0, winreg.QueryInfoKey(key)[1]):
               ports.append(winreg.EnumValue(key, i)[1])
      except Exception:
         pass
   else:
      ports += sorted(glob.glob("/dev/ttyUSB*")) + sorted(glob.glob("/dev/ttyACM*"))
   try:
      from serial.tools import list_ports
      for p in list_ports.comports():
         if p.device not in ports:
            ports.append(p.device)
   except Exception:
      pass
   if ist_windows():
      def nr(p):
         z = "".join(c for c in p if c.isdigit())
         return int(z) if z else 0
      ports.sort(key=nr)
   return ports


def port_beschreibungen():
   """{Gerät: Beschreibung} von pyserial (z. B. „USB-Serial Controller (COM3)“), leer wenn nicht verfügbar.
   {device: description} from pyserial, empty if unavailable."""
   try:
      from serial.tools import list_ports
      return {p.device: (p.description or "") for p in list_ports.comports()}
   except Exception:
      return {}


# --------------------------------------------------------------------------- Neu starten / restart
def neu_starten_vormerken():
   """Programm nach dem Beenden neu starten. / Restart the program after quitting.
   Mac: .app-Bündel nach 3 s mit „open -n“ (wie bisher / as before); Windows/Linux: beim Beenden
   (aboutToQuit, Einstellungen sind dann gespeichert, Schnittstelle geschlossen) neu starten /
   at quit (aboutToQuit, settings saved, port closed) start again."""
   if not nach_aussen("neustart"):
      return
   if ist_mac():
      app = os.path.abspath(sys.executable)
      while app != "/" and not app.endswith(".app"):
         app = os.path.dirname(app)
      if app.endswith(".app"):
         subprocess.Popen(["/bin/sh", "-c", 'sleep 3; open -n "$0"', app], start_new_session=True)
      return
   from PySide6 import QtCore, QtWidgets
   if getattr(sys, "frozen", False):
      prog, args = sys.executable, sys.argv[1:]
   else:
      prog, args = sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:]
   # Mac-App 3.2.2: nicht mehr per aboutToQuit (das Programm endet dort hart), sondern über beim_beenden()
   # no longer via aboutToQuit (the program exits hard there) but via beim_beenden()
   _BEIM_BEENDEN.append(lambda: QtCore.QProcess.startDetached(prog, args))


_BEIM_BEENDEN = []


def hart_beenden(rc=0):
   """Mac-App 0.9.3 (B1): Windows – Prozeß per TerminateProcess beenden (ohne die statischen Destruktoren der DLLs,
   die ExitProcess/os._exit noch ausführen würde, während Qt-Fenster und QApplication absichtlich nicht abgebaut
   sind). Mac/Linux: nichts tun (dort endet der Aufrufer mit os._exit wie bisher).
   0.9.3 (B1): Windows – end the process via TerminateProcess (without the DLLs' static destructors that
   ExitProcess/os._exit would still run while the Qt windows and QApplication are deliberately not torn down).
   Mac/Linux: do nothing (the caller ends with os._exit as before)."""
   if not ist_windows():
      return
   try:
      import ctypes
      k32 = ctypes.windll.kernel32
      k32.GetCurrentProcess.restype = ctypes.c_void_p
      k32.TerminateProcess.argtypes = (ctypes.c_void_p, ctypes.c_uint)
      k32.TerminateProcess(k32.GetCurrentProcess(), int(rc) & 0xFFFFFFFF)
   except Exception as e:
      print("TerminateProcess: %s" % e, file=sys.stderr)

def beim_beenden():
   """Vorgemerkte Aufgaben zum Programmende ausführen (z. B. Neustart). / run tasks queued for program end."""
   while _BEIM_BEENDEN:
      fn = _BEIM_BEENDEN.pop(0)
      try:
         fn()
      except Exception as e:
         print(T.t("c_plattform.beim_beenden") % e, file=sys.stderr)
