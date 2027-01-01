#!/usr/bin/python3
# -*- coding: utf-8 -*-
# pyalc7t 1.0.0
#
# Steuerprogramm und Datenlogger für das Ladegerät ALC 7000 von ELV-Elektronik
# Das Kommunikationsprotokoll und die Messwertverarbeitung wurden aus dem
# Programm alc7t.bas von Frank Steinberg (www.FrankSteinberg.de) entnommen.
# (c) Frank Steinberg 2006
# (c) Joachim Siebold 2017
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA  02111-1307, USA.
#
# Hauptprogramm -----------------------------------------------------------
#
# Changelog
# 06.02.17
# - erste Version
# 22.04.2017 jsi
# - Fehlermeldungen verbessert
# 14.05.2017 jsi
# - Fehlermeldungen eingedeutscht
# 28.05.2017 jsi
# - Diagrammgröße konfigurierbar
# 21.06.2017 jsi
# - negative Fensterpositionen werden auf 0 gesetzt
# 30.6.2017 jsi
# - minimale Fensterposition (50,50)
# 06.11.2018 jsi
# - Konfigurationsparameter delay eingeführt
# 30.11.2022 jsi
# - PySide6 Migration
# 05.02.2024 jsi
# - removed deprecation warnings
#
# Mathias Akku-Werkzeug: Hauptprogramm – Haupt-Objekt mit Gerätefäden, Menübefehlen (Einstellungen, Über,
# Hilfe, Anleitungen), Aufräumen beim Beenden und main() mit Sprache, Datei-/Link-Öffnen (macOS) und Ereignisschleife.
# Mathias Akku-Werkzeug: main program – main object with device threads, menu commands (settings, about,
# help, manuals), clean-up on quit and main() with language, file/link opening (macOS) and the event loop.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import sys
import argparse
import signal
import traceback
import re
import datetime
from .alccore import *
if QTBINDINGS=="PySide6":
   from PySide6 import QtCore, QtWidgets
if QTBINDINGS=="PyQt5":
   from PyQt5 import QtCore, QtWidgets

from .alcrs232 import cls_rs232, Rs232Error
from .alcconfig import AlcConfigError, ALCCONFIG
from . import fenster
from .alckanal import cls_kanal
from .alcthread import cls_AlcThread
from .alcwidgets import cls_ui, cls_AboutWindow, cls_HelpWindow, HelpError,cls_AlcConfigWindow

#
# Haupt-Objekt ALC7000 -----------------------------------------------------------
#

# Mac-App 0.9.0: Handbücher (Ordner unter Manual, PDF-Titel) und Sprache der Hilfe
# 0.9.0: manuals (folder below Manual, PDF title) and language of the help
HANDBUCH_VERSION = MAC_VERSION       # 0.9.2: Vorgabe = Programmfassung / default = program version
HANDBUCH_NAME = "Mathias Akku-Werkzeug"      # Dateiname-Anfang wie handbuecher_pdf.sh / file name start as in the script
HANDBUCH_TITEL = {"bedienung": T.kennung("Bedienungsanleitung"), "einrichtung": T.kennung("Einrichtung und Verwaltung"),
                  "schnittstellen": T.kennung("Schnittstellen und Treiber"),
                  "lexikon": T.kennung("Ladelexikon")}      # Mac-App 0.9.3: Ladelexikon / 0.9.3: charging lexicon


def hilfe_sprache():
   """Sprache der Hilfe: "en" bei englischer Oberfläche, sonst "de". / help language: "en" for an English UI, else "de"."""
   try:
      from . import texte
      return "en" if texte.sprache() == "en" else "de"
   except Exception:
      _plog.debug("hilfe_sprache: Sprachabfrage", exc_info=True)
      return "de"


def hilfe_datei(ordner="bedienung"):
   """HTML-Datei eines Handbuchs in der Programmsprache. / HTML file of a manual in the program language."""
   return "%s.%s.html" % (ordner, hilfe_sprache())


def _fassung_schluessel(text):
   """Fassung „0.9.10“ als Zahlentupel zum Sortieren. / version "0.9.10" as a number tuple for sorting."""
   return tuple(int(x) for x in re.findall(r"\d+", text))


def handbuch_pdf(ordner, sprache=None, basis=None):
   """Pfad (relativ zu Manual) der PDF eines Handbuchs; Namensschema wie werkzeuge/handbuecher_pdf.sh:
   „Mathias Akku-Werkzeug <Titel> V <Fassung>[ [EN]] <JJJJ-MM>.pdf“ (Titel immer deutsch). Mac-App 0.9.2: gesucht
   wird die vorhandene Datei mit der höchsten Fassung bzw. dem jüngsten Monat; fehlt sie, der Name für die
   Programmfassung (dann meldet das Menü „nicht enthalten“).
   path (relative to Manual) of a manual's PDF; naming as in werkzeuge/handbuecher_pdf.sh:
   "Mathias Akku-Werkzeug <title> V <version>[ [EN]] <YYYY-MM>.pdf" (title always German). Mac app 0.9.2: the
   existing file with the highest version or newest month is used; if missing, the name for the program version."""
   sprache = sprache or hilfe_sprache()
   if basis is None:
      import pyalc7t
      basis = os.path.join(os.path.dirname(pyalc7t.__file__), "Manual")
   en = " [EN]" if sprache == "en" else ""
   muster = re.compile(r"^%s %s V (\d+(?:\.\d+)*)%s (\d{4}-\d{2})\.pdf$" % (
      re.escape(HANDBUCH_NAME), re.escape(HANDBUCH_TITEL[ordner]), re.escape(en)))
   treffer = []
   try:
      for n in os.listdir(os.path.join(basis, ordner)):
         m = muster.match(n)
         if m:
            treffer.append(((_fassung_schluessel(m.group(1)), m.group(2)), n))
   except OSError:
      pass
   if treffer:
      return "%s/%s" % (ordner, max(treffer)[1])
   return "%s/%s %s V %s%s %s.pdf" % (ordner, HANDBUCH_NAME, HANDBUCH_TITEL[ordner], HANDBUCH_VERSION, en,
                                      datetime.date.today().strftime("%Y-%m"))


# DE: 0.9.2: (Menütext, Ordner, Sprache) – der Pfad wird erst beim Anklicken gesucht; der Menütext (in der
#     Programmsprache) ist zugleich der Titel des Hinweises, falls die PDF fehlt.
# EN: 0.9.2: (menu text, folder, language) – the path is looked up only when clicked; the menu text (in the program
#     language) is also the title of the notice if the PDF is missing.
HANDBUECHER_MENUE = ((T.KText("c_pyalc7tmain.hb_bedienung"), "bedienung", "de"),
                     (T.t("c_pyalc7tmain.hb_bedienung_en", "en"), "bedienung", "en"),
                     (T.KText("c_pyalc7tmain.hb_einrichtung"), "einrichtung", "de"),
                     (T.t("c_pyalc7tmain.hb_einrichtung_en", "en"), "einrichtung", "en"),
                     (T.KText("c_pyalc7tmain.hb_schnittstellen"), "schnittstellen", "de"),
                     (T.t("c_pyalc7tmain.hb_schnittstellen_en", "en"), "schnittstellen", "en"),
                     (T.KText("c_pyalc7tmain.hb_lexikon"), "lexikon", "de"),                  # Mac-App 0.9.3 / 0.9.3
                     (T.t("c_pyalc7tmain.hb_lexikon_en", "en"), "lexikon", "en"))


class cls_alc7t(QtCore.QObject):
   """Haupt-Objekt des Programms: hält Fenster, Geräte und deren Fäden und bedient die Menübefehle.
   main object of the program: holds the window, the devices and their threads and handles the menu commands."""

   if QTBINDINGS=="PySide6":
      sig_show_message=QtCore.Signal(str)
      sig_crash=QtCore.Signal()
      sig_quit=QtCore.Signal()
   if QTBINDINGS=="PyQt5":
      sig_show_message=QtCore.pyqtSignal(str)
      sig_crash=QtCore.pyqtSignal()
      sig_quit=QtCore.pyqtSignal()


   def __init__(self,args):
      """Einstellungen laden, Fenster und Geräte anlegen; args.instance nur alphanumerisch (Name der Einstellungsdatei).
      load the settings, create the window and devices; args.instance only alphanumeric (name of the settings file)."""

      super().__init__()
      self.name= "pyalc7t"
      self.instance=""
      if args.instance:
         if args.instance.isalnum():
            self.instance=args.instance
      self._status= STAT_DISABLED
      self.kennung= "ALC 7000"
      self.version= ""
      self.geraete= []      # Mac-App 3.0: angeschlossene Ladegeräte / connected chargers
      self.helpwin= None
      self.aboutwin=None
      self.kanaele={ }
      self.message=""
      self.msgTimer= QtCore.QTimer()
      self.msgTimer.timeout.connect(self.show_refresh_message) 

#
#     Initialize Main Window, connect callbacks
#
      self.ui= cls_ui(self,VERSION)
      self.ui.actionConfig.triggered.connect(self.do_alc7tConfig)
      self.ui.actionReconnect.triggered.connect(self.do_Reconnect)
      self.ui.actionExit.triggered.connect(self.do_Exit)
      # Mac-App: „Neu starten“ im Datei-Menü
      self.actionNeustart= QtGui.QAction(T.t("c_pyalc7tmain.neu_starten", name=APP_NAME), self.ui)
      self.actionNeustart.setMenuRole(QtGui.QAction.NoRole)
      self.actionNeustart.setShortcut(QtGui.QKeySequence("Ctrl+Alt+R"))
      self.actionNeustart.triggered.connect(self.do_Neustart)
      self.ui.menuFile.insertAction(self.ui.actionExit, self.actionNeustart)
      self.ui.actionAbout.triggered.connect(self.do_About)
      self.ui.actionHelp.triggered.connect(self.do_Help)
      self.ui.actionPdf.triggered.connect(self.do_Pdf)
      # Mac-App 0.9.0: drei Handbücher je deutsch und englisch (PDF) im Hilfe-Menü
      # 0.9.0: three manuals, German and English each (PDF), in the help menu
      for _t, _o, _s in HANDBUECHER_MENUE:
         _a= self.ui.menuHelp.addAction(_t)
         _a.setMenuRole(QtGui.QAction.NoRole)
         _a.triggered.connect(lambda checked=False, o=_o, s=_s, t=_t: self.do_Handbuch(o, s, t))

#
#     queued signal to show a status message. This is the only update of
#     the user interface that is issued by the thread process and must
#     be issued as a queued connection
#
      self.sig_show_message.connect(self.show_message, QtCore.Qt.QueuedConnection)
      self.sig_crash.connect(self.do_crash_cleanup, QtCore.Qt.QueuedConnection)
      self.sig_quit.connect(self.do_Exit, QtCore.Qt.QueuedConnection)
      # Mac-App 3.2.2: JEDER Weg zum Programmende (Menü, ⌘Q, Dock, AppleEvent „quit“, Fenster schließen,
      # Abmelden) läuft über aboutToQuit – dort werden die Gerätethreads sauber beendet. Vorher endete die App
      # über ⌘Q/AppleEvent, bevor das (wartende) do_Exit lief → „QThread: Destroyed while thread is still running“.
      # every way to quit passes aboutToQuit – there the device threads are stopped cleanly.
      self._aufgeraeumt= False
      self.threads_offen= False
      self.hart_beenden= False      # setzt main(): nach dem Aufräumen ohne Python-/Qt-Abbau enden
      QtWidgets.QApplication.instance().aboutToQuit.connect(self._beenden)

#
#     Default Konfiguration
#
      try:
         ALCCONFIG.open(self.name,CONFIG_VERSION,self.instance)
         ALCCONFIG.get(self.name,"tty","")
         ALCCONFIG.get(self.name,"workdir", os.path.expanduser('~'))
         ALCCONFIG.get(self.name,"gnuplot", "")
         ALCCONFIG.get(self.name,"plotsize", 400)
         ALCCONFIG.get(self.name,"version","0.0.0")
         ALCCONFIG.get(self.name,"position","")
         ALCCONFIG.get(self.name,"helpposition","")
         ALCCONFIG.get(self.name,"delay",2)
         from .geraet import geraeteliste
         geraeteliste()     # Mac-App 3.0: Geräteliste anlegen bzw. aus „tty“ übernehmen
         ALCCONFIG.save()
      except AlcConfigError as e:
         reply=QtWidgets.QMessageBox.critical(self.ui,T.t("c_pyalc7tmain.fehler"),e.msg+': '+e.add_msg,
                                              QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
         QtWidgets.QApplication.quit()
#
#     ermitteln ob wir eine Version von alc7t erstmalig ausführen
#
      oldversion=encode_version(ALCCONFIG.get(self.name,"version"))
      thisversion=encode_version(VERSION)
      ALCCONFIG.put(self.name,"version",VERSION)
#
#     Kanäle erzeugen
#
      # Mac-App 3.0: je Gerät eine Tab-Seite (Tab-Leiste nur bei mehreren Geräten sichtbar)
      # Mac app 3.0: one tab page per device (tab bar only visible with several devices)
      self.tabs= QtWidgets.QTabWidget()
      self.tabs.setTabBarAutoHide(True)
      self.tabs.setDocumentMode(True)
      self.ui.vbox.addWidget(self.tabs)
      self.geraete_aufbauen()
#     Mac-App: Akku-Datenbank und Schnellstart
      from . import akkudb
      self.schnellstart= akkudb.Schnellstart(self)
      akkudb._ALC[0]= self
      self.ui.vbox.insertWidget(0, self.schnellstart)
      self.menuAkkus= QtWidgets.QMenu(T.t("c_pyalc7tmain.akkus"), self.ui.menubar)
      self.ui.menubar.insertMenu(self.ui.menuHelp.menuAction(), self.menuAkkus)
      a= self.menuAkkus.addAction(T.t("c_pyalc7tmain.akkus_2")); a.setShortcut(QtGui.QKeySequence("Ctrl+L"))
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(lambda: fenster.zeigen("akkus", lambda: akkudb.AkkusDialog(self.ui), self.schnellstart.info))
      a= self.menuAkkus.addAction(T.t("c_pyalc7tmain.akkutypen_vorlagen")); a.setShortcut(QtGui.QKeySequence("Ctrl+T"))
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(lambda: fenster.zeigen("vorlagen", lambda: akkudb.VorlagenDialog(self.ui), self.schnellstart.info))
      # Mac-App 0.6.0: Fensteranordnung zurücksetzen (Hilfe-Menü) / reset window layout
      a= self.ui.menuFile.addAction(T.t("c_pyalc7tmain.programmsperre"))
      a.setMenuRole(QtGui.QAction.NoRole)
      from . import programmsperre
      a.triggered.connect(lambda: programmsperre.einstellen(self.ui))
      # Mac-App 0.9.3: Ladelexikon (HTML im Hilfefenster) / 0.9.3: charging lexicon (HTML in the help window)
      from . import texte as _T
      a= self.ui.menuHelp.addAction(_T.t("lexikon093.menue"))
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(lambda: self.show_Help("lexikon", hilfe_datei("lexikon")))
      self.actionLexikon= a
      # Mac-App 0.8.10: GPL-Text im Hilfemenü / GPL text in the help menu
      from . import texte as _T
      a= self.ui.menuHelp.addAction(_T.t("allgemein.lizenz") + " …")
      a.setMenuRole(QtGui.QAction.NoRole)
      from .alcwidgets import lizenz_zeigen
      a.triggered.connect(lambda: lizenz_zeigen(self.ui))
      # Mac-App 0.9.2: Updateprüfung (ab Werk aus, nur mit Einwilligung) + verzögerte Automatik beim Start
      # 0.9.2: update check (off by default, consent required) + delayed automatic check at start
      from . import updatepruefung_dialog as _UD
      a= self.ui.menuHelp.addAction(_T.t("aktualisierung.menue"))
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(lambda: _UD.zeigen(self.ui))
      self.update_automatik= _UD.Automatik(self.ui)
      a= self.ui.menuHelp.addAction(T.t("c_pyalc7tmain.fensteranordnung_zuruecksetzen"))
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(self._fenster_zuruecksetzen)
      a= self.menuAkkus.addAction(T.t("c_pyalc7tmain.schnellstart_akku_nummer_eingeben")); a.setShortcut(QtGui.QKeySequence("Ctrl+N"))
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(lambda: (self.schnellstart.nummer.setFocus(), self.schnellstart.nummer.selectAll()))
      # Mac-App 0.7.0: Ladelotse / charging pilot
      try:
         from . import lotse_dialog
         lotse_dialog.einrichten(self, self.menuAkkus)
      except Exception as e:
         print(T.t("c_pyalc7tmain.lotse_fehlt") % e, file=sys.stderr)
#     Mac-App: Ladeerinnerung (Menüpunkte, Prüfung beim Start und alle 6 Stunden)
      from . import erinnerung
      erinnerung.einrichten(self, self.menuAkkus)
#     Mac-App: LSD-Prüfungen und Sicherung/Export/Import der Akku-Datenbank
      from . import lsd, sicherung
      lsd.einrichten(self, self.menuAkkus)
      sicherung.einrichten(self, self.menuAkkus)
      # Mac-App 3.0: weitere Auswertungen (jedes Modul legt seine Menüpunkte selbst an)
      # Mac app 3.0: further features (each module adds its own menu items)
      self.menuAkkus.addSeparator()
      import importlib
      for modname in ("akkukatalog", "einsatz", "lebenslauf", "verlauf", "vergleich", "paarung", "selbstentladung", "energie",
                      # Mac-App 0.8.9: cp_akkudb_dialog = Import der ChargeProfessional-Akkudatenbank (accu.alc)
                      # Mac app 0.8.9: import of the ChargeProfessional battery database
                      "bericht", "etiketten", "gast_dialog", "importdialog", "cp_akkudb_dialog", "sammlungen",
                      "auswertung_dialog",
                      "datenmonitor_dialog"):
         try:
            importlib.import_module("." + modname, __package__).einrichten(self, self.menuAkkus)
         except Exception as e:
            import sys
            print(T.t("c_pyalc7tmain.modul_fehlt") % (modname, e), file=sys.stderr)
      # Mac-App 0.8.6: Gemerkte Ladegeräte (Datei-Menü) / remembered chargers (File menu)
      try:
         from . import geraetemerker_dialog
         geraetemerker_dialog.einrichten(self)
      except Exception as e:
         print(T.t("c_pyalc7tmain.gemerkte_fehlt") % e, file=sys.stderr)
      # Mac-App 0.4.0: lokale Schnittstellen (ab Werk aus) / local interfaces (off by default)
      try:
         from . import schnittstellendialog
         schnittstellendialog.einrichten(self)
      except Exception as e:
         import sys
         print(T.t("c_pyalc7tmain.schnittstellen_fehlt") % e, file=sys.stderr)
      # Mac-App 0.9.4: auf dem Raspberry Pi Stromversorgung in der Statuszeile und USB-Laufwerke sicher auswerfen
      # 0.9.4: on the Raspberry Pi power supply in the status bar and safely ejecting USB drives
      try:
         from . import pi_dialog
         pi_dialog.einrichten(self)
      except Exception:
         _logging.getLogger(__name__).warning("pi_dialog", exc_info=True)
      # Mac-App 0.9.4 (Schritt 7): Etiketten-Hinweise in der Statuszeile und im Akkus-Menü (auch Druck von außen)
      # 0.9.4 (step 7): label notes in the status bar and the batteries menu (also prints from outside)
      try:
         from . import etiketten_hinweise_dialog
         etiketten_hinweise_dialog.einrichten(self, self.menuAkkus)
      except Exception:
         _logging.getLogger(__name__).warning("etiketten_hinweise_dialog", exc_info=True)
      # Mac-App: Qt verschiebt sonst Menüpunkte nach Textähnlichkeit ins App-Menü
      # (z. B. „Beenden“ eines Kanals als App-Beenden) – nur die drei gewollten behalten ihre Rolle
      gewollt= (self.ui.actionExit, self.ui.actionConfig, self.ui.actionAbout)
      for menu in self.ui.menubar.findChildren(QtWidgets.QMenu):
         for act in menu.actions():
            if act not in gewollt:
               act.setMenuRole(QtGui.QAction.NoRole)
#
#     Fenster an die letze gespeicherte Position verschieben
#
      # Mac-App 0.6.1: die alte Einzelangabe „position“ (auf ≥ 50 begrenzt – ein Bildschirm links oder oberhalb
      # landete so immer auf dem Hauptbildschirm) nur noch nehmen, solange es keinen Stand des Fenstergedächtnisses
      # gibt; sonst stellt fenster.py Lage, Größe und Bildschirm beim Zeigen wieder her.
      # 0.6.1: use the old clamped "position" only while the window memory has no state for the main window.
      position=ALCCONFIG.get(self.name,"position")
      if position !="" and not fenster.gemerkt("cls_ui"):
         self.ui.move(QtCore.QPoint(position[0],position[1]))
      # Mac-App 0.6.2: Das Hauptfenster war schon vor dem Öffnen der Einstellungen sichtbar (cls_ui zeigt sich im
      # Konstruktor) – seinen gemerkten Stand deshalb jetzt ausdrücklich anwenden.
      # 0.6.2: the main window was already visible before the settings were opened – apply its state now.
      fenster._hauptfenster[0]= self.ui
      try:
         fenster.wiederherstellen(self.ui)
      except Exception as e:
         print(T.t("c_pyalc7tmain.fensterlage_fehler") % e, file=sys.stderr)
#
#     GUI anzeigen
#
      self.ui.show()
      self.ui.raise_()
      # DE: Mac-App 0.9.3 (N5/N6): ohne brauchbaren gemerkten Stand eine Startgröße, bei der die Kacheln ganz zu
      #     sehen sind (höchstens 90 % des Schirms) – bisher nur die Wunschgröße des Rollbereichs (702×292).
      #     Erst nach show() und einem Ereignisdurchlauf: vorher sind die Kacheln noch nicht sichtbar im Layout.
      # EN: Mac app 0.9.3 (N5/N6): without a usable stored state a start size showing the tiles completely (at most
      #     90 % of the screen) – so far only the scroll area's size hint (702×292). Only after show() and one
      #     event round: before that the tiles are not yet visible in the layout.
      if not fenster.lage_gemerkt("cls_ui"):
         QtCore.QTimer.singleShot(0, self._startgroesse)

#
#     Gerät aktivieren
#
      self.enable()
      self.msgTimer.start(500)
#
#     wenn wir alc7t das allererste Mal ausführen, dann zeige Einführungsinfo an
#
      if ALCCONFIG.get(self.name,"position")=="":
         self.show_StartupInfo()
      else:
#
#     wenn wir eine neue Version von alc7t erstmalig ausführenn, dann zeige Releasenotes an
#
         if thisversion > oldversion:
            self.show_ReleaseInfo(VERSION)

#
#  Mac-App 3.0: Geräte anlegen / create devices
#
   def geraete_aufbauen(self):
      from .geraet import Geraet, geraeteliste
      # Mac-App 0.8.6: übriggebliebene Leih-/Testgeräte (z. B. nach einem Absturz) zuerst vergessen
      # 0.8.6: forget leftover loan/test devices first (e.g. after a crash)
      try:
         from . import geraetemerker_dialog
         geraetemerker_dialog.beim_beenden()
      except Exception as e:
         print(T.t("c_pyalc7tmain.leihgeraete_fehler") % e, file=sys.stderr)
      liste= geraeteliste()
      for e in liste:
         g= Geraet(self, e, einzeln=(len(liste) == 1))
         self.geraete.append(g)
         self.tabs.addTab(g.ui, g.name)
      # Mac-App 0.9.2: eigene Namen in Reitern, Kopf und Kacheln / own names in tabs, header and tiles
      try:
         from . import geraetemerker_dialog as _GD092
         _GD092.anzeige_auffrischen(self)
      except Exception as e:
         print(T.t("c_pyalc7tmain.geraetenamen_fehler") % e, file=sys.stderr)
      self.kanaele.clear()
      for g in self.geraete:
         for kan in g.kanaele.values():
            self.kanaele[kan.schluessel]= kan
      if self.geraete:
         self.kennung= self.geraete[0].kennung

   @property
   def status(self):
      return STAT_ENABLED if any(g.status == STAT_ENABLED for g in self.geraete) else STAT_DISABLED

   def geraet(self, nr):
      """Gerät mit der Nummer nr oder None. / the device with the number nr, or None."""
      for g in self.geraete:
         if g.nr == nr:
            return g
      return None

#
#  alc7t enablen 
#
   def enable(self):
      """Arbeitsverzeichnis setzen, Schnittstellen öffnen und die Gerätefäden starten (nur einmal).
      set the working directory, open the ports and start the device threads (only once)."""
      if self.status== STAT_ENABLED:
         return
#
#     Arbeitsverzeichnis setzen
#
      try:
         os.chdir(ALCCONFIG.get(self.name,"workdir"))
      except EnvironmentError as e:
         reply=QtWidgets.QMessageBox.critical(self.ui,T.t("c_pyalc7tmain.fehler"),
                                              T.t("c_pyalc7tmain.kann_arbeitsverzeichnis_wechseln"),QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
         return
      except TypeError as e:
         reply=QtWidgets.QMessageBox.critical(self.ui,T.t("c_pyalc7tmain.fehler"),
                                              T.t("c_pyalc7tmain.kann_arbeitsverzeichnis_wechseln_2"),QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
         return
#
#     Mac-App 3.0: jedes Gerät baut seine Verbindung und seinen Thread selbst auf
#     each device opens its own connection and thread
#
      for g in self.geraete:
         g.enable()
#
#   alc7t disablen
#
   def disable(self):
      for g in self.geraete:
         g.disable()
#
#     pause/resume thread (alle Geräte / all devices)
#
   def pause_commthread(self):
      for g in self.geraete:
         g.pause_commthread()

   def resume_commthread(self):
      for g in self.geraete:
         g.resume_commthread()
#
#     clean up from crash
#
   def do_crash_cleanup(self):
      for g in self.geraete:
         g.do_crash_cleanup()
#
#     Status Meldung anzeigen
#
   def show_message(self,message):
      """Meldung in der Statuszeile; bei nur einem Gerät mit dessen Kennung und Version davor.
      message in the status bar; with a single device prefixed with its name and version."""
      # Mac-App 0.9.2: Meldung VOR dem Voranstellen von Kennung/Version übersetzen (z. B. „Lese Messwerte für Kanal 1“)
      # Mac app 0.9.2: translate the message BEFORE prefixing name/version (e.g. "Lese Messwerte für Kanal 1")
      try:
         from . import texte as _T
         message = _T.uebersetzen(message)
      except Exception:
         _plog.debug("cls_alc7t.show_message: Übersetzung", exc_info=True)
      if len(self.geraete) == 1:
         g= self.geraete[0]
         # DE: Mac-App 0.9.3 (N3): Firmware/Seriennummer in der Programmsprache („Serien-Nr.“ → „serial no.“)
         # EN: Mac app 0.9.3 (N3): firmware/serial in the program language ("Serien-Nr." → "serial no.")
         ver= g.version_anzeige() if hasattr(g, "version_anzeige") else g.version
         self.message=g.kennung+' '+ver+': '+message
      else:
         self.message=message
      self.ui.statusbar.showMessage(self.message)
#
#     Status Meldung aktualisieren
#
   def show_refresh_message(self):
      self.ui.statusbar.showMessage(self.message)
#
#     callback alc7t Konfiguration
#
   def do_alc7tConfig(self):
      """Einstellungsdialog; ändern sich Geräte oder Modelle, ist ein Neustart nötig.
      settings dialog; if devices or models change, a restart is needed."""
      from .geraet import geraeteliste
      vorher= geraeteliste()
      if cls_AlcConfigWindow.getAlcConfig(self):
         nachher= geraeteliste()
         if [(e["modell"], e["name"]) for e in vorher] != [(e["modell"], e["name"]) for e in nachher]:
            # Mac-App 3.0: andere Geräte/Modelle -> Fenster neu aufbauen geht nur per Neustart
            # different devices/models -> rebuilding the window needs a restart
            try:
               ALCCONFIG.save()
            except AlcConfigError:
               pass
            if QtWidgets.QMessageBox.question(self.ui, T.t("c_pyalc7tmain.geraete_geaendert"),
                  T.t("c_pyalc7tmain.geraeteliste_neustart")) == QtWidgets.QMessageBox.Yes:
               self.do_Neustart()
               return
         else:
            for g, e in zip(self.geraete, nachher):
               g.port= e["port"]
               g.kopf_zeigen()
         self.disable()
         try:
            ALCCONFIG.save()
         except AlcConfigError as e:
            reply=QtWidgets.QMessageBox.critical(self.ui,T.t("c_pyalc7tmain.fehler"),e.msg+": "+e.add_msg,
                                                 QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
            return
         self.enable()
#
#      callback reconnect
#
   def do_Reconnect(self):
      self.disable()
      self.enable()
#
#      callback exit
#
   def do_Neustart(self):
      # Mac-App: Mac .app per „open -n“ nach 3 s (wie bisher), Windows/Linux beim Beenden neu starten
      # Mac app: Mac .app via "open -n" after 3 s (as before), Windows/Linux restart at quit
      from . import plattform
      plattform.neu_starten_vormerken()
      self.do_Exit()

   def do_Exit(self):
      # Mac-App 0.7.0: Warnung, wenn noch gesammelte Etiketten warten (sie bleiben gespeichert)
      # 0.7.0: warn if collected labels are still waiting (they stay stored)
      try:
         from . import etiketten_wahl
         n= etiketten_wahl.anzahl()
      except Exception:
         _plog.debug("cls_alc7t.do_Exit: Etikettensammlung zählen beim Beenden", exc_info=True)
         n= 0
      if n:
         box= QtWidgets.QMessageBox(self.ui)
         box.setWindowTitle(T.t("c_pyalc7tmain.etiketten"))
         box.setText(T.t("c_pyalc7tmain.warteschlange_offen") % n)
         jetzt= box.addButton(T.t("app_anlegen.jetzt_drucken"), QtWidgets.QMessageBox.ActionRole)
         box.addButton(T.t("c_pyalc7tmain.beenden"), QtWidgets.QMessageBox.AcceptRole)
         box.exec()
         if box.clickedButton() is jetzt:
            from . import etiketten_bauform_dialog
            d= etiketten_bauform_dialog.BauformDialog(self.ui)
            d.warteschlange_drucken()
      self._beenden()
      QtWidgets.QApplication.quit()

   def _beenden(self, rc=0):
      """Mac-App 3.2.2: aufräumen und – im echten Programm – sofort enden. macOS beendet eine App nach dem
      quit-AppleEvent (⌘Q, Dock, osascript, Abmelden) mit exit(); der Abbau von PySide/Qt danach stürzte
      ab (laufender QThread, Widgets). Alles Wichtige ist hier schon erledigt (Threads gestoppt, Ports zu,
      Meßdateien geschlossen, Einstellungen gespeichert, Datenbank schreibt ohnehin sofort), daher os._exit.
      clean up and – in the real program – end at once; PySide/Qt teardown after macOS' exit() crashed."""
      self._aufraeumen()
      if not self.hart_beenden:
         return
      # Mac-App 0.6.1: unmittelbar vor os._exit Fensterstände und Einstellungen sicher schreiben (os._exit
      # überspringt jedes spätere Aufräumen) / store window states and settings right before os._exit
      try:
         fenster.alle_merken(speichern=True)
      except Exception as e:
         print(T.t("c_pyalc7tmain.fenster_merken_fehler") % e, file=sys.stderr)
      try:
         ALCCONFIG.save()
      except Exception as e:
         print(T.t("c_pyalc7tmain.einstellungen_fehler") % e, file=sys.stderr)
      from . import plattform
      plattform.beim_beenden()
      if self.threads_offen:
         print("%s / %s" % T.beide("c_pyalc7tmain.thread_offen"), file=sys.stderr)
      try:
         sys.stdout.flush(); sys.stderr.flush()
      except Exception:
         pass
      # DE: Mac-App 0.9.3 (B1): unter Windows endet os._exit über ExitProcess – das ruft noch die statischen
      #     Destruktoren aller DLLs (Qt6Core, Qt6Widgets …), während QApplication und alle Fenster bewußt nicht
      #     abgebaut sind. Das war der Weg zum Absturz beim Schließen (0xc0000005 in Qt6Widgets.dll, etwa jedes fünfte
      #     Mal). TerminateProcess beendet ohne diesen Abbau; alles Wichtige ist oben schon gespeichert.
      # EN: 0.9.3 (B1): on Windows os._exit ends via ExitProcess, which still runs the static destructors of all DLLs
      #     while QApplication and the windows are deliberately not torn down – the path to the crash at close.
      #     TerminateProcess ends without that teardown; everything important is saved above.
      # Mac-App 0.9.3: sauberes Ende vermerken (Sitzungsdatei des Absturzprotokolls löschen)
      # 0.9.3: record the clean exit (delete the crash log's run file)
      try:
         from . import speicherbereinigung
         speicherbereinigung.absturzprotokoll_beenden()
      except Exception:
         pass
      plattform.hart_beenden(rc)
      os._exit(rc)

   def _startgroesse(self):
      """Mac-App 0.9.3 (N5): Startgröße des Hauptfensters ohne gemerkten Stand (siehe fenster.startgroesse).
      0.9.3 (N5): start size of the main window without a stored state (see fenster.startgroesse)."""
      try:
         if not fenster.lage_gemerkt("cls_ui") and not self.ui.isMaximized():
            fenster.startgroesse(self.ui)
      except Exception as e:
         print(T.t("c_pyalc7tmain.startgroesse_fehler") % e, file=sys.stderr)

   def _fenster_zuruecksetzen(self):
      """Alle gemerkten Fensterstände löschen. / delete all stored window states."""
      fenster.zuruecksetzen()
      QtWidgets.QMessageBox.information(self.ui, T.t("c_pyalc7tmain.fensteranordnung"),
         T.t("c_pyalc7tmain.fensteranordnung_geloescht"))

   def _aufraeumen(self):
      """Einmalig: Threads beenden, Ports schließen, Einstellungen speichern.
      only once: stop the threads, close the ports, save the settings."""
      if self._aufgeraeumt:
         return
      self._aufgeraeumt= True
      # Mac-App 0.5.0: offene Fenster zuerst schließen (Treibertest: „Bericht speichern?“, setzt die Abfrage fort)
      # close open windows first (driver test asks to save and resumes polling)
      try:
         fenster.alle_merken()        # Mac-App 0.6.0: Fensterstände sichern / store window states
      except Exception as e:
         print(T.t("c_pyalc7tmain.fenster_merken_fehler") % e, file=sys.stderr)
      try:
         fenster.alle_schliessen()
      except Exception as e:
         print(T.t("c_pyalc7tmain.fenster_schliessen_fehler") % e, file=sys.stderr)
      # Mac-App 0.4.0: Schnittstellen zuerst beenden (MQTT meldet „offline“) / stop interfaces first
      try:
         if getattr(self, "schnittstellen", None):
            self.schnittstellen.stoppen()
      except Exception as e:
         print(T.t("c_pyalc7tmain.schnittstellen_beenden_fehler") % e, file=sys.stderr)
      offen= False
      for g in self.geraete:
         try:
            if not g.disable(beenden=True):
               offen= True
         except Exception as e:
            print(T.t("c_pyalc7tmain.beenden_fehler") % (getattr(g, "name", "?"), e), file=sys.stderr)
      self.threads_offen= offen
      pos_x=self.ui.pos().x()
      pos_y=self.ui.pos().y()
      if pos_x < 50:
         pos_x=50
      if pos_y < 50:
         pos_y=50
      
      position=[pos_x, pos_y]
      ALCCONFIG.put(self.name,"position",position)
      # Mac-App 0.8.6: Leih- und Testgeräte beim Beenden vergessen / forget loan and test devices at quit
      try:
         from . import geraetemerker_dialog
         geraetemerker_dialog.beim_beenden(self)
      except Exception as e:
         print(T.t("c_pyalc7tmain.leihgeraete_fehler") % e, file=sys.stderr)
      if self.helpwin!= None:
         helpposition=[self.helpwin.pos().x(),self.helpwin.pos().y(),self.helpwin.width(),self.helpwin.height()]
         ALCCONFIG.put(self.name,"helpposition",helpposition)
      try:
         ALCCONFIG.save()
      except AlcConfigError as e:
         print(T.t("c_pyalc7tmain.einstellungen_fehler2") % (e.msg, e.add_msg), file=sys.stderr)
      self._abbau_ordnen()

   def _abbau_ordnen(self):
      """Mac-App 0.9.3 (B1, Windows-Test): geordneter Abbau vor dem harten Ausstieg – Zeitgeber anhalten, das
      Hilfefenster und alle übrigen offenen Fenster (nicht modale Rückfragen wie „Neues Ladegerät“, Vorschlagslisten,
      Über-Fenster) schließen bzw. ausblenden, bevor das Programm endet. Vorher lief der 500-ms-Zeitgeber weiter und
      Hilfefenster samt Rückfrage blieben sichtbar, während Windows den Prozeß abbaute (Absturz 0xc0000005 in
      Qt6Widgets.dll, Vorschlagsliste des Schnellstarts). Ausblenden statt close(): keine Rückfragen mehr beim Ende.
      0.9.3 (B1, Windows test): ordered teardown before the hard exit – stop timers, close the help window and hide all
      other open windows (non-modal questions, completer popups, about window) before the program ends."""
      from PySide6 import QtCore as _QC
      app= QtWidgets.QApplication.instance()
      try:
         self.msgTimer.stop()
      except RuntimeError:
         pass
      if app is None:
         return
      # DE: Zeitgeber aller Fenster anhalten (Kacheln, Kurven, Etiketten …) / EN: stop the timers of all windows
      for w in list(app.topLevelWidgets()):
         try:
            for z in w.findChildren(_QC.QTimer):
               z.stop()
         except RuntimeError:
            pass
      try:
         if self.helpwin is not None:
            self.helpwin.hide()
      except RuntimeError:
         pass
      for w in list(app.topLevelWidgets()):
         try:
            if w is not self.ui and w.isVisible():
               w.hide()
         except RuntimeError:
            pass
      # DE: ausstehende Ereignisse (Ausblenden, Fokuswechsel, Barrierefreiheit) jetzt abarbeiten, nicht im Abbau
      # EN: process pending events (hide, focus change, accessibility) now, not during teardown
      try:
         app.sendPostedEvents()
      except RuntimeError:
         pass
#
#     callback show about window
#
   def do_About(self):
      """Über-Fenster zeigen (wird nur einmal angelegt). / show the about window (created only once)."""
      if self.aboutwin== None:
         self.aboutwin= cls_AboutWindow(VERSION)
      self.aboutwin.show()
      self.aboutwin.raise_()
#
#     callback show help window
#
   def do_Help(self):
      self.show_Help("bedienung", hilfe_datei())
#
#  show release information window
#
   # Mac-App 0.8.7: Erste Schritte und „Neu in dieser Fassung“ zeigen die aktuelle deutsche Anleitung, nicht mehr
   # Reste des pyILPER/pyalc7t-Vorgängerhandbuchs (Windows-Test des VM-Zwillings, Befund B2). Seit 0.8.9 ist das alte
   # englische Handbuch samt startup.html/releasenotes.html ganz entfernt.
   # 0.8.7: first steps and "new in this version" show the current German manual, no longer leftovers of the
   # pyILPER/pyalc7t predecessor manual (finding B2). Since 0.8.9 the old English manual is removed completely.
   HILFE_NEU = "uebersicht"      # 0.9.0: Anker in der Bedienungsanleitung / anchor in the user manual

   def show_ReleaseInfo(self, version):
      self.show_Help("bedienung", hilfe_datei() + "#" + self.HILFE_NEU)
#
#  show startup info
#
   def show_StartupInfo(self):
      self.show_Help("bedienung", hilfe_datei())
#
#  show help windows for a certain document
#
   def do_Pdf(self):
      """PDF-Bedienungsanleitung im Standardprogramm öffnen, wenn sie in dieser Fassung enthalten ist.
      open the PDF manual in the default viewer if it is included in this build."""
      import pyalc7t
      pdf= os.path.join(os.path.dirname(pyalc7t.__file__), "Manual", *handbuch_pdf("bedienung").split("/"))
      if os.path.exists(pdf):
         from . import plattform
         plattform.oeffnen(pdf)   # Mac-App: Mac „open“, sonst Standard-PDF-Programm / else default PDF viewer
      else:
         QtWidgets.QMessageBox.information(self.ui, T.t("c_pyalc7tmain.anleitung"),
                                           T.t("c_pyalc7tmain.pdf_anleitung_dieser_fassung"))

   def do_Handbuch(self, ordner, sprache, titel):
      """Mac-App 0.9.2: PDF eines Handbuchs öffnen; fehlt es, Hinweis mit dem Titel dieses Handbuchs.
      Liefert den Pfad bzw. None. / Mac app 0.9.2: open a manual's PDF; if missing, a notice with this manual's
      title. Returns the path or None."""
      import pyalc7t
      pdf= os.path.join(os.path.dirname(pyalc7t.__file__), "Manual", *handbuch_pdf(ordner, sprache).split("/"))
      if os.path.exists(pdf):
         from . import plattform
         plattform.oeffnen(pdf)
         return pdf
      from . import texte as _T
      titel= _T.uebersetzen(titel)
      QtWidgets.QMessageBox.information(self.ui, titel,
                                        _T.uebersetzen(T.KText("c_pyalc7tmain.dieser_fassung_enthalten")) % titel)
      return None

   def do_Treiberanleitung(self, name):
      import pyalc7t
      if "/" in name:      # Mac-App 0.4.0: Unterordner von Manual angegeben / subfolder of Manual given
         pdf= os.path.join(os.path.dirname(pyalc7t.__file__), "Manual", *name.split("/"))
      else:
         pdf= os.path.join(os.path.dirname(pyalc7t.__file__), "Manual", "treiber", name)
      if os.path.exists(pdf):
         from . import plattform
         plattform.oeffnen(pdf)
      else:
         QtWidgets.QMessageBox.information(self.ui, T.t("c_pyalc7tmain.treiberanleitung"),
                                           T.t("c_pyalc7tmain.treiberanleitung_dieser_fassung_enthalte"))

   def show_Help(self,path,document):
      """Hilfefenster (einmal angelegt) mit dem Dokument zeigen; Warnung, wenn es nicht geladen werden kann.
      show the help window (created once) with the document; warning if it cannot be loaded."""
      if self.helpwin != None:
         self.helpwin.loadDocument(path,document)
      if self.helpwin == None:
         try:
            self.helpwin= cls_HelpWindow()
            self.helpwin.loadDocument(path,document)
         except HelpError as e:
            reply=QtWidgets.QMessageBox.warning(self.ui,T.t("c_pyalc7tmain.warnung"),e.value,QtWidgets.QMessageBox.Ok,
                                                QtWidgets.QMessageBox.Ok)
            return
         helpposition=ALCCONFIG.get(self.name,"helpposition")
         if helpposition!= "":
            self.helpwin.move(QtCore.QPoint(helpposition[0],helpposition[1]))
            self.helpwin.resize(helpposition[2],helpposition[3])
         else:
            self.helpwin.resize(720,700)
      self.helpwin.show()
      self.helpwin.raise_()
#
# dump stack if signalled externally (for debugging)
#
def dumpstacks(signal, frame):
  """Fehlersuche: bei SIGQUIT die Stapel aller Threads ausgeben. / debugging: print the stacks of all threads on SIGQUIT."""
  for threadId, stack in sys._current_frames().items():
    print(T.t("c_pyalc7tmain.thread_id", id="%x" % threadId))
    traceback.print_stack(f=stack)


#
# Hauptprogramm ---------------------------------------------------------------------
#
def main():
   """Programmstart: Befehlszeile, QApplication, Sprache, Haupt-Objekt, Datei-/Link-Öffnen, Ereignisschleife.
   program start: command line, QApplication, language, main object, file/link opening, event loop."""
   parser=argparse.ArgumentParser(description=T.t("c_pyalc7tmain.arg_beschreibung"))
   parser.add_argument('--instance', '-instance', default="", help=T.t("c_pyalc7tmain.arg_instanz"))
   args=parser.parse_args()
   # Mac-App 0.9.3.1: zentrales Programmprotokoll so früh wie möglich (protokoll.py) / central log as early as possible
   from . import protokoll as _protokoll
   _protokoll.einrichten("programm")

   if not isWINDOWS():
      signal.signal(signal.SIGQUIT, dumpstacks)

   app = QtWidgets.QApplication(sys.argv)
   # DE: Mac-App 0.9.3 (B4): Speicherbereinigung nur im GUI-Faden, damit Qt-Objekte nie in einem Faden des
   #     Webservers abgebaut werden (Heap-Fehler unter Windows) – siehe speicherbereinigung.py
   # EN: 0.9.3 (B4): garbage collection only in the GUI thread, so Qt objects are never destroyed in a web server
   #     thread (heap corruption on Windows) – see speicherbereinigung.py
   from . import speicherbereinigung
   speicherbereinigung.einrichten(app)
   speicherbereinigung.absturzprotokoll_einrichten()
   # Mac-App 0.8.10: Sprache der Oberfläche (Einstellung, Vorgabe Systemsprache). Englisch übersetzt nur Anzeige-
   # Texte aus dem gemeinsamen Textkatalog (qt_sprache.py); Deutsch bleibt genau wie bisher.
   # 0.8.10: UI language (setting, default system language). English only translates display texts from the shared
   # catalogue; German stays exactly as before.
   from . import texte as _texte
   try:
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, args.instance)
   except Exception:
      pass
   # 0.9.3.1 (Windows-Test Nr. 165): die Befehlszeilentexte oben haben die Sprache schon VOR dem Lesen der
   # Einstellungen bestimmt (= Systemsprache) – hier neu bestimmen, sonst wird eine eingestellte Sprache ignoriert.
   # 0.9.3.1: the command line texts above fixed the language BEFORE the settings were read – determine it again.
   _texte.sprache_setzen(None)
   _englisch = _texte.sprache() == "en"
   # Mac-App: deutsche Systemtexte (App-Menü: Einstellungen, Ausblenden, Beenden …) – nur bei Deutsch
   # German system texts (app menu) – German only
   _tr = QtCore.QTranslator(app)
   if not _englisch and _tr.load("qtbase_de", QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.TranslationsPath)):
      app.installTranslator(_tr)
   # Mac-App 0.9.3: Zahlen in Eingabefeldern nach der Oberflächensprache (Englisch mit Punkt) / numbers in input
   # fields after the UI language (English with a point)
   # Mac-App 0.9.3 (neunter Windows-Test): modale Meldungen über sich selbst löschenden Fenstern absichern
   # 0.9.3 (ninth Windows test): guard modal message boxes over self-deleting windows
   from . import boxwache as _bw
   _bw.einrichten()
   from . import qt_sprache as _qs
   _qs.zahlformat_setzen(_texte.sprache())
   if _englisch:
      from . import qt_sprache
      qt_sprache.einrichten(app, "en")
   # Mac-App: Windows/Linux – Fenstersymbol, Infobereich, Mitteilungen (Mac: nichts)
   # Mac app: Windows/Linux – window icon, tray, notifications (Mac: nothing)
   from . import plattform
   plattform.einrichten(app)
   # Mac-App 3.0: gescannte QR-Kennung akkuwerkzeug://akku/<nr> (seit 3.4; ältere alc:// und
   # de.mathias.alc7000:// weiter) – macOS schickt sie als FileOpen-Ereignis. Mac-App 3.4: ebenso
   # .akkuvorlage/.ladetreiber per Doppelklick → Vorschau mit Übernahme.
   # scanned QR id (macOS delivers it as a FileOpen event); 3.4: also .akkuvorlage/.ladetreiber files.
   offen= []
   class _UrlFilter(QtCore.QObject):
      def eventFilter(self, obj, ev):
         if ev.type() == QtCore.QEvent.FileOpen:
            from . import etiketten, austausch
            datei= ev.file()
            if datei and datei.lower().endswith(austausch.ENDUNGEN):
               offen.append(("datei", datei))
               QtCore.QTimer.singleShot(0, _url_oeffnen)
               return True
            url= ev.url().toString() if not ev.url().isEmpty() else datei
            if etiketten.ist_kennung_url(url):
               offen.append(("url", url))
               QtCore.QTimer.singleShot(0, _url_oeffnen)
               return True
         return False
   def _url_oeffnen():
      """Gesammelte Dateien/Links abarbeiten, sobald das Haupt-Objekt existiert (macOS meldet sie evtl. vorher).
      process the collected files/links once the main object exists (macOS may deliver them earlier)."""
      while offen and alc7t_ref:
         art, u= offen.pop(0)
         try:
            if art == "datei":
               from . import austausch
               austausch.oeffnen(alc7t_ref[0].ui, u)
            else:
               from . import etiketten
               etiketten.oeffne_kennung(alc7t_ref[0], u)
         except Exception as e:
            print(T.t("c_pyalc7tmain.nicht_geoeffnet") % (u, e), file=sys.stderr)
   alc7t_ref= []
   _filter= _UrlFilter(app)
   app.installEventFilter(_filter)
   # Mac-App 0.6.0: Fenstergedächtnis für alle Fenster / window memory for all windows
   try:
      fenster.einrichten(app)
   except Exception as e:
      print(T.t("c_pyalc7tmain.fenstergedaechtnis_fehler") % e, file=sys.stderr)
   # Mac-App 0.6.0: optionale Programmsperre (ab Werk aus) vor dem Hauptfenster / optional program lock
   try:
      from . import programmsperre
      if not programmsperre.abfragen():
         return 0
   except Exception as e:
      print(T.t("c_pyalc7tmain.programmsperre_fehler") % e, file=sys.stderr)
   alc7t= cls_alc7t(args)
   fenster._hauptfenster[0]= alc7t.ui
   alc7t.hart_beenden= True
   alc7t_ref.append(alc7t)
   try:
      from . import austausch
      austausch.ziehen_einrichten(alc7t.ui)
   except Exception as e:
      print(T.t("c_pyalc7tmain.hineinziehen_fehler") % e, file=sys.stderr)
   _url_oeffnen()
   rc= app.exec()
   # Mac-App 3.2.2: Sicherheitsnetz, falls aboutToQuit nicht kam / safety net if aboutToQuit did not come
   alc7t._beenden(rc)

if __name__ == "__main__":
   main()
