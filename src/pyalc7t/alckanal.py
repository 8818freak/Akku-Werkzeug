#!/usr/bin/python3
# -*- coding: utf-8 -*-
# pyalc7t 1.0.0
#
# Steuerprogramm und Datenlogger für das Ladegerät ALC 7000 von ELV-Elektronik
# Das Kommunikationsprotokoll und die Messwertverarbeitung wurden aus dem
# Programm alc7t.bas von Frank Steinberg (www.FrankSteinberg.de) entnommen.
# (c) Frank Steinberg 2006
# (c) Joachim Siebold (Python version) 2017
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
# Klasse für Kanäle, Messwertverarbeitung  ---------------------------------
#
# DE: Ein Objekt je Ladekanal: Menü, Kachel, Meßwerte lesen und auswerten, Aufzeichnung (.amw),
#     Sicherheitsabbruch bei zu hohem Strom, Fortsetzen nach Neustart, Akku-Zuordnung.
# EN: One object per charging channel: menu, tile, reading and evaluating measurements, recording (.amw),
#     safety stop on excessive current, resume after restart, battery assignment.
#
# Changelog
# 08.02.2017 jsi
# - Ersterstellung
# 25.03.2017 jsi
# - Fehlermeldung Abbruch wg. geladener Kapazität verbessert
# 26.03.2017 jsi
# - Fehlerbehandlung verbessert
# 31.03.2017 jsi
# - Kanalstatus wird jetzt richtig verarbeitet
# 28.05.2017 jsi
# - Update Tabelle/Plot per Signal
# 06.11.2018 jsi
# - delay bei Messung implementiert
# 24.02.2019 jsi
# - Zwangsabschaltung falls der gemessene Lade- oder Entladestrom die
#   voreingestellten Werte um mehr als 20% übersteigt. Gilt nicht
#   für das Programm "Auffrischen".
# 30.11.2022 jsi
# - PySide6 Migration
# 05.02.2024 jsi
# - removed deprecation warnings
#

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import os
import time
import json
from .alccore import *
if QTBINDINGS=="PySide6":
   from PySide6 import QtCore, QtGui, QtWidgets
if QTBINDINGS=="PyQt5":
   from PyQt5 import QtCore,  QtWidgets

from .alcwidgets import cls_KanalWidget, cls_KanalConfigWindow, cls_AlcMessageBox
from .alcconfig import ALCCONFIG
from .alcplot import cls_PlotDialog
from .alcrs232 import Rs232Error
from . import plattform   # Mac-App: Datenordner je System / per-OS data folder
from . import texte as T  # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
IUEBER_ANZAHL= 3   # Mac-App: so viele Meßwerte in Folge zu hoch, bevor abgebrochen wird
# Mac-App 0.9.2 (Gerätebefund 27.12.2026, ALC 7000 Kanal 1): ein laufender Vorgang wird auch erkannt, wenn kaum Strom
#   fließt (Auffrischen mit Pulsen, Kanal wartet auf die gemeinsame Endstufe): „aktiv“ + „Akku angeschlossen“ so viele
#   Abfragen in Folge genügen, ohne daß der Strom die Startschwelle (1/10 des kleineren Stroms) erreicht.
# 0.9.2 (device finding 2026-12-27): a running process is also detected with hardly any current (refresh pulses,
#   channel waiting for the shared power stage): "active" + "battery connected" for this many polls in a row suffice.
AKTIV_ABFRAGEN_START= 2
# Mac-App 0.9.2: so oft (Sekunden) wird während eines Laufs das Programm im Gerät nachgelesen (nur Treiber mit
#   PROGRAMM_IM_LAUF, derzeit ALC 7000), damit ein am Gerät umgestellter Vorgang erkannt wird.
# 0.9.2: how often (seconds) the device program is re-read during a run (only drivers with PROGRAMM_IM_LAUF).
PROGR_NACHLESEN_S= 60.0
# DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026, ALC 7000 Kanal 1): das Gerät hält den Akkuzustand „voll“/„leer“ nach dem
#     Ende fest, auch wenn der Akku entnommen wird – die Spannung fällt aber auf 0 (Rohdaten: 1,391 V → 0 V → 0,126 V
#     beim Einlegen von Akku 64). Unter dieser Spannung gilt ein inaktiver Kanal als leer (Akku entnommen).
# EN: 0.9.3.1 (device test): the device keeps the battery state "full"/"empty" after the end even when the battery is
#     removed – but the voltage drops to 0. Below this voltage an inactive channel counts as empty (battery removed).
ENTNAHME_U= 0.05
# Mac-App 0.9.2: Meßpunkte über (Ruhespannung-Höchstwert je Zelle × 1,25) gelten als Leerlauf-/Abklemmspitze
#   (z. B. 17,9 V Leerlauf an Kanal 3 bei einer NiMH-Zelle) und zählen nicht für Umax/Umin/Delta-Peak.
#   Die Rohdaten in der Meßdatei bleiben unverändert.
# 0.9.2: points above (max rest voltage per cell × 1.25) count as no-load/disconnect spike and are ignored for
#   Umax/Umin/delta peak. The raw data in the measurement file stay unchanged.
U_SPITZE_FAKTOR= 1.25

#
# Objektklasse für die Kanäle -----------------------------------------------------
#
# Mac-App: Funktionen aus dem Hintergrund-Thread im Hauptthread ausführen
# Run functions from the background thread in the main (GUI) thread
class _UiInvoker(QtCore.QObject):
   """Leitet Aufrufe per Signal in den Hauptthread um. / forwards calls into the main thread via a signal."""
   sig= QtCore.Signal(object)
   def __init__(self):
      super().__init__()
      self.sig.connect(self._run, QtCore.Qt.QueuedConnection)
   def _run(self, fn):
      fn()

_invoker= None

def ui_call(fn):
   """Führt fn im GUI-Thread aus (sofort, wenn schon dort). / runs fn in the GUI thread (at once if already there)."""
   global _invoker
   app= QtCore.QCoreApplication.instance()
   if QtCore.QThread.currentThread() == app.thread():
      fn()
      return
   _invoker.sig.emit(fn)

def _prog_name(kanal, progr, ersatz="?", sprache=None):
   """Mac-App 0.9.4: Programmname für Meldungen und Logbuch – herstellerneutral mit der Bezeichnung am Gerät
   („Kapazität messen (am Gerät: Refresh)“), Vorgabe Deutsch wie alle gespeicherten Meldungen (die Rückwärtssuche
   übersetzt sie beim Anzeigen); unbekanntes Programm → ersatz. Die Kopfzeile der Meßdatei behält den alten Namen
   (wird beim Einlesen ausgewertet).
   0.9.4: program name for messages and the log – manufacturer-neutral with the device's name, German by default like
   all stored messages (the reverse lookup translates them when shown); unknown program → ersatz. The header line of
   the measurement file keeps the old name (it is parsed when read)."""
   from . import programmnamen as _PN094
   return _PN094.meldungsname(_PN094.kanal_geraet(kanal), progr, ersatz, sprache or "de")


class cls_kanal(QtCore.QObject):
   """Ein Ladekanal mit Menü, Kachel, Meßwertverarbeitung und Aufzeichnung.
   One charging channel with menu, tile, measurement processing and recording."""

   if QTBINDINGS=="PySide6":
      sig_refresh= QtCore.Signal()
   if QTBINDINGS=="PyQt5":
      sig_refresh= QtCore.pyqtSignal()

   def __init__(self, alc7t, kanalnr):
      """Legt Kanalmenü, Kachel und Anfangszustand an. / creates channel menu, tile and initial state."""
      super().__init__()
      global _invoker
      if _invoker is None:
         _invoker= _UiInvoker()
      self.kanalnummer = kanalnr
      self.ui= alc7t.ui
      self.alc7t= alc7t
      # Mac-App 3.0: geräteübergreifender Schlüssel (Gerät 1: = Kanalnummer) für Dateinamen und Pflege
      # cross-device key (device 1: = channel number) for file names and care state
      nr= getattr(alc7t, "nr", 1)
      self.schluessel= kanalnr if nr == 1 else 10*nr+kanalnr
      self.titel= T.t("c_alckanal.kanal_n", "de") % kanalnr
      self.delay=0
      self.rs232=None
#
#     Menü erzeugen
#
      self.kmenu= self.ui.kmenus[self.kanalnummer]
      self.actionConfig= self.kmenu.addAction(T.t("c_alckanal2.konfigurieren"))
      self.actionConfig.triggered.connect(self.do_config_kanal)

      self.actionStart= self.kmenu.addAction(T.t("c_alckanal2.starten"))
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      self.actionStart.triggered.connect(lambda *_: self.do_start())

      self.actionStop= self.kmenu.addAction(T.t("c_alckanal2.programm_beenden"))
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      self.actionStop.triggered.connect(lambda *_: self.do_stop())
      self.kmenu.addSeparator()

      self.actionCharge= self.kmenu.addAction(T.t("c_kachel.prog_laden"))
      self.actionCharge.setCheckable(True)
      self.actionCharge.triggered.connect(lambda: self.do_config_program(PROG_LADEN))

      self.actionDischargeCharge= self.kmenu.addAction(T.t("c_kachel.prog_entl_laden_kurz"))
      self.actionDischargeCharge.setCheckable(True)
      self.actionDischargeCharge.triggered.connect(lambda: self.do_config_program(PROG_ENTLADEN_LADEN))

      self.actionDischarge= self.kmenu.addAction(T.t("c_kachel.prog_entladen"))
      self.actionDischarge.setCheckable(True)
      self.actionDischarge.triggered.connect(lambda: self.do_config_program(PROG_ENTLADEN))

      self.actionTest= self.kmenu.addAction(T.t("c_kachel.prog_test"))
      self.actionTest.setCheckable(True)
      self.actionTest.triggered.connect(lambda: self.do_config_program(PROG_TEST))
  
      self.actionRefresh= self.kmenu.addAction(T.t("c_kachel.prog_auffrischen"))
      self.actionRefresh.setCheckable(True)
      self.actionRefresh.triggered.connect(lambda:self.do_config_program(PROG_REFRESH))
  
      self.actionZyklisch= self.kmenu.addAction(T.t("c_kachel.prog_zyklisch"))
      self.actionZyklisch.setCheckable(True)
      self.actionZyklisch.triggered.connect(lambda: self.do_config_program(PROG_ZYKLISCH))
      # Mac-App 3.0: Wartung und Formieren (ALC-8xxx-Familie) / maintenance and forming (ALC 8xxx family)
      self.actionWartung= self.kmenu.addAction(T.t("c_alckanal2.prog_wartung"))
      self.actionWartung.setCheckable(True)
      self.actionWartung.triggered.connect(lambda: self.do_config_program(PROG_WARTUNG))
      self.actionFormieren= self.kmenu.addAction(T.t("c_alckanal2.prog_formieren"))
      self.actionFormieren.setCheckable(True)
      self.actionFormieren.triggered.connect(lambda: self.do_config_program(PROG_FORMIEREN))
      # Mac-App 0.5.0: Lagern (SkyRC MC3000, Li-Typen) / storage (SkyRC MC3000, Li types)
      self.actionLagern= self.kmenu.addAction(T.t("c_alckanal2.prog_lagern"))
      self.actionLagern.setCheckable(True)
      self.actionLagern.triggered.connect(lambda: self.do_config_program(PROG_LAGERN))
      self._prog_actions= {PROG_LADEN: self.actionCharge, PROG_ENTLADEN_LADEN: self.actionDischargeCharge,
                           PROG_ENTLADEN: self.actionDischarge, PROG_TEST: self.actionTest, PROG_REFRESH: self.actionRefresh,
                           PROG_ZYKLISCH: self.actionZyklisch, PROG_WARTUNG: self.actionWartung, PROG_FORMIEREN: self.actionFormieren,
                           PROG_LAGERN: self.actionLagern}
      erlaubt= getattr(getattr(alc7t, "info", None), "programme", None)
      if erlaubt is not None:
         for prog, act in self._prog_actions.items():
            act.setVisible(prog in erlaubt)
      self.kmenu.addSeparator()

      # Mac-App 3.0: Ladeprofil (Akkutyp-Vorlage) mit einem Klick auf den Kanal legen
      # apply a charge profile (battery type template) to the channel with one click
      self.menuVorlagen= self.kmenu.addMenu(T.t("c_alckanal2.vorlage_anwenden"))
      self.menuVorlagen.aboutToShow.connect(self._vorlagen_menue)
      self.kmenu.addSeparator()
      self.actionMeasurement= self.kmenu.addAction(T.t("c_alckanal2.messwerte"))
      self.actionMeasurement.triggered.connect(self.do_messwerte)
#
#     Kanalwidget erzeugen
#
      from .kachel import Kachel
      self.kwidget= Kachel(self)
      self.ui.hbox.addWidget(self.kwidget)
      self.kwidget.reset()

#
#     Kanalkonfiguration
#
      self.Progr= PROG_UNKNOWN
      self.AnzZellen=0
      self.UNenn=0.0
      self.ILad=0.0
      self.IEntl=0.0
      self.CNenn=0.0
      self.AKTyp= AKKU_TYP_NICD_NIMH
      self.Beschreibung=""
      self.busy=False
      self.akku_nr=""   # Mac-App: zugeordneter Akku aus der Akku-Datenbank
      self.akku_anzeige=""   # Mac-App: in der Kachel angezeigter Akku (bleibt nach Ende stehen)
      self.letzte_entnahme=None
#
#     Status
#
      self.status= STAT_DISABLED
      self.KanStatus= KSTAT_UNKNOWN
      self.AkStatus= AKSTAT_KEIN_AKKU
#
#     Log Datei
#    
      self.logfile= None
      self.logfilename="0_kanal%d.amw" % self.schluessel
#
#     Messwertspeicher
#
      self.messwerte = []
      self.anz_messwerte=0
#
#     Variablen initialisieren
#
      self.reset_vars()
#
#     Menü initialisieren
#
      self.config_menu()
#
#     Messwertanzeige
# 
      self.PlotDialog= None 
#
#     Kanalmenü konfigurieren
#
   def config_menu(self):
      ui_call(self._config_menu)

   def _config_menu(self):
      """Schaltet Menüpunkte passend zum Kanalzustand frei oder sperrt sie.
      Enables or disables menu entries according to the channel state."""
      # Mac-App: während eines Auftrags Kanalbefehle sperren / lock channel commands while a job runs
      if self.busy:
         for a in (self.actionConfig,self.actionStart,self.actionStop,self.actionCharge,self.actionDischargeCharge,
                   self.actionDischarge,self.actionTest,self.actionRefresh,self.actionZyklisch,self.actionWartung,self.actionFormieren):
            a.setEnabled(False)
         if hasattr(self,'kwidget'): self.kwidget.refresh()
         return
      if hasattr(self,'kwidget'): self.kwidget.refresh()
#
#     Load/Edit/Save enablen/disablen
#
      if self.status == STAT_DISABLED or self.KanStatus== KSTAT_AKTIV:
         self.actionConfig.setEnabled(False)
         pass
      else:
         self.actionConfig.setEnabled(True)
#
#     Start/Stop disablen/enablen
#
      if self.KanStatus== KSTAT_AKTIV:
         self.actionStop.setEnabled(True)
         self.actionStart.setEnabled(False)
      else:
         if self.status == STAT_DISABLED:
            self.actionStart.setEnabled(False)
         else:
            self.actionStart.setEnabled(True)
         self.actionStop.setEnabled(False)
#
#     Programm einstellen
#
      self.actionCharge.setChecked(False)
      self.actionDischargeCharge.setChecked(False)
      self.actionDischarge.setChecked(False)
      self.actionTest.setChecked(False)
      self.actionRefresh.setChecked(False)
      self.actionZyklisch.setChecked(False)
      self.actionWartung.setChecked(self.Progr == PROG_WARTUNG)
      self.actionFormieren.setChecked(self.Progr == PROG_FORMIEREN)
      self.actionLagern.setChecked(self.Progr == PROG_LAGERN)
      if self.Progr== PROG_LADEN:
         self.actionCharge.setChecked(True)
      if self.Progr== PROG_ENTLADEN_LADEN:
         self.actionDischargeCharge.setChecked(True)
      if self.Progr== PROG_ENTLADEN:
         self.actionDischarge.setChecked(True)
      if self.Progr== PROG_TEST:
         self.actionTest.setChecked(True)
      if self.Progr== PROG_ZYKLISCH:
         self.actionZyklisch.setChecked(True)
      if self.Progr== PROG_REFRESH:
         self.actionRefresh.setChecked(True)
#
#     Programmeinstellungen enablen/disablen
#
      if self.status == STAT_DISABLED or self.KanStatus == KSTAT_AKTIV:
         self.actionCharge.setEnabled(False)
         self.actionDischargeCharge.setEnabled(False)
         self.actionDischarge.setEnabled(False)
         self.actionTest.setEnabled(False)
         self.actionRefresh.setEnabled(False)
         self.actionZyklisch.setEnabled(False)
         self.actionWartung.setEnabled(False)
         self.actionFormieren.setEnabled(False)
      else:
         self.actionCharge.setEnabled(True)
         self.actionDischargeCharge.setEnabled(True)
         self.actionDischarge.setEnabled(True)
         self.actionTest.setEnabled(True)
         self.actionRefresh.setEnabled(True)
         self.actionZyklisch.setEnabled(True)
         self.actionWartung.setEnabled(True)
         self.actionFormieren.setEnabled(True)
         # Mac-App 3.1: nur Programme, die das Gerät für den eingestellten Akkutyp erlaubt (Treiberdatei)
         # only programs the device allows for the selected battery type (driver file)
         b= getattr(getattr(self.alc7t, "commobject", None), "b", None)
         if b is not None and getattr(self, "AKTyp", None) is not None:
            try:
               erl= b.erlaubte_programme(self.AKTyp)
            except Exception:
               _plog.warning("cls_kanal._config_menu: Programmfreigabe unbekannt (erl=None schränkt", exc_info=True)
               erl= None
            if erl:
               for prog, act in self._prog_actions.items():
                  if prog not in erl:
                     act.setEnabled(False)
#
#  Kanal enablen, Konfiguration lesen, wird vom thread aufgerufen
#
   def enable(self):
      """Kanal einschalten und Konfiguration vom Gerät lesen (aus dem Thread). / enable channel and read its config (from the thread)."""
      self.reset_vars()
      self._fortsetzung_geprueft= False
      self.von_app= False
      self._entnommen= False          # Mac-App 0.9.3.1: siehe _entnahme_pruefen / see _entnahme_pruefen
      # Mac-App 0.9.2: seit dem Verbinden ununterbrochen aktiv – ein solcher Vorgang heißt „vorgefunden“
      # 0.9.2: active ever since connecting – such a process is called "found running"
      self._erste_messung= True
      self._start_offen= None
      self._zuordnung_laden()
      self.delay= ALCCONFIG.get("pyalc7t","delay")
      self.ui.emit_message(T.t("c_alckanal2.lese_konfiguration", "de") % self.kanalnummer)
      self.readconfig() # throws KanalError
      self.status= STAT_ENABLED
      self.config_menu()
      self.show_conf()

   def disable(self):
      """Kanal abschalten (z. B. Verbindung getrennt). / disable the channel (e.g. connection closed)."""
      # Mac-App: läuft der Kanal noch, Aufzeichnung offen lassen und Zustand für den Neustart sichern
      # EN: if the channel is still running, keep the recording and save state for a restart
      # Mac-App 0.9.3.1 (dritter Windows-Test): auch bei gestörter Meßdatei (logfile None) den Lauf sichern
      # 0.9.3.1 (third Windows test): save the run also with a disturbed measurement file (logfile None)
      if self.Aufz and self.KanStatus == KSTAT_AKTIV:
         self._laufend_sichern()
         l= self.logfile
         self.logfile= None
         if l is not None:
            try:
               l.close()
            except (OSError, AttributeError, ValueError):
               pass
      self.reset_vars()
      self.kwidget.reset()
      try:
         self.close_log()
      except Exception:
         pass
      self.status= STAT_DISABLED
      # DE: Mac-App 0.9.3 (elfter Windows-Test): Kachel erst NACH dem Statuswechsel neu zeichnen – vorher stand nach
      #     einem Verbindungsverlust weiter „bereit“ statt „nicht verbunden“.
      # EN: 0.9.3 (eleventh Windows test): redraw the tile only AFTER the status change – before, it kept showing
      #     "ready" instead of "not connected" after a lost connection.
      try:
         self.kwidget.refresh()
      except Exception:
         _plog.debug("cls_kanal.disable: Kachel neu zeichnen", exc_info=True)
      
#
#
#  Reset des Kanals, z.B. bei Neustart ---
#
   def reset_vars(self):
      """Setzt Meßwerte, Zeiten und Ablaufmerker zurück. / resets measurements, timers and flow flags."""
      # DE: Mac-App 0.9.3.1 (dritter Windows-Test): reset_vars faßt keine Meßdatei mehr an. Es läuft nur noch im
      #     Gerätefaden (enable, Aufträge von do_start/kanal_programmieren/do_config_program) bzw. ohne laufenden Faden
      #     (Anlegen, disable). Eine noch offene Aufzeichnung schließt vorher _vorige_aufzeichnung_abschliessen() im
      #     Gerätefaden ab – das Abschließen im Bedienfaden lief mitten in messung() desselben Kanals (logfile None →
      #     AttributeError → Abfrage ALLER Kanäle beendet).
      # EN: 0.9.3.1 (third Windows test): reset_vars no longer touches the measurement file. It only runs in the device
      #     thread (enable, jobs of do_start/kanal_programmieren/do_config_program) or without a running thread
      #     (creation, disable). A still open recording is closed beforehand by _vorige_aufzeichnung_abschliessen() in
      #     the device thread – closing it in the GUI thread ran in the middle of messung() of the same channel
      #     (logfile None → AttributeError → polling of ALL channels ended).
#
#     Messwerte vom ALC 7000
#
      self.UMess=0.0
      self.IMess=0.0
      self.CMess=0.0
      self.CMessAlt=0.0
#
#     errechnete Messwerte
#
      self.UMin= UMIN_INIT
      self.UMax=0.0
      self.DPMax=0.0
      self.DP=0.0
      self.CLad=0.0
      self.CEntl=0.0
      self.CEntlAlt=0.0
#
#     Status
#
      self.IRichtg= STRR_UNDEF
      self.IRichtgAlt = STRR_UNDEF
#
#     Ablaufkontrolle
#
      self.IStart=0.009
      self.Aufz= False
      self.CFlag = False
      self.CGrFlag= False
      self.IGrFlag= False
      self.i_ueber= 0            # Mac-App: Meßwerte mit zu hohem Strom in Folge
      self.abbruch_info= None    # Mac-App: Einzelheiten zum Abbruch
      self.flachkopf_hinweis= "" # Mac-App 0.9.3: Kontakt-Hinweis bei Flachkopf-Akkus / contact hint for flat-top cells
      self._umgestellt= None     # Mac-App 0.9.2: am Gerät während des Laufs gewähltes neues Programm / new program set on the device
      self._aktiv_ang_n= 0       # Mac-App 0.9.2: Abfragen in Folge „aktiv + Akku angeschlossen“ ohne Aufzeichnung / polls in a row
#
#     Zeitmessung
#
      self.DeltaTime= None
      self.DeltaTimeAlt= None
      self.TStart= None
      self.TAlt= None
#
#     Messwertspeicher
#
      self.messwerte = []
      self.anz_messwerte=0
#
#     Mac-App 0.9.3.1 (dritter Windows-Test): Zustand der Meßdatei dieser Aufzeichnung (nur Merker, keine Datei)
#     0.9.3.1 (third Windows test): state of this recording's measurement file (flags only, no file access)
      self._datei_eigen= False     # Meßdatei dieses Laufs angelegt / file of this run created
      self._datei_n= 0             # so viele Meßwerte stehen sicher in der Datei / readings safely in the file
      self._datei_gestoert= None   # Grund eines Dateifehlers / reason of a file error
      self._datei_versuch= 0.0     # letzter Versuch, die Datei wieder zu öffnen / last attempt to reopen
      self._datei_meldung= None    # in dieser Abfrage neu aufgetretener Fehler / error that newly occurred in this poll
#
#
#  Kanalkonfiguration auslesen ---
#
   def readconfig(self):
      """Liest die Kanalkonfiguration und berechnet Grenz- und Startschwellen.
      Reads the channel configuration and computes limits and the recording start threshold."""
#
#     Kanalkonfiguration abfragen
#
      kanalnr= self.kanalnummer
      try:
         self.Progr= self.alc7t.commobject.read_Progr(kanalnr)
         self.AnzZellen= self.alc7t.commobject.read_AnzZellen(kanalnr)
         self.ILad= self.alc7t.commobject.read_ILad(kanalnr)
         self.IEntl= self.alc7t.commobject.read_IEntl(kanalnr)
         self.CNenn= self.alc7t.commobject.read_CNenn(kanalnr)
         self.AKTyp= self.alc7t.commobject.read_AKTyp(kanalnr)
      except Rs232Error as e:
         raise KanalError(T.t("c_alckanal2.konfiguration_fehler", "de"), e.value)

      self.UNenn= dict_akku_spannung[self.AKTyp]* self.AnzZellen
      self.CLadGr= self.CNenn* CGRENZ
      self.ILadGr= self.ILad* IGRENZ
      self.IEntlGr= self.IEntl* IGRENZ

#
#     Neuberechnung des Schwellenwertes, ab dem Aufzeichnung beginnt
#
      self.IStart= self.IEntl
      if self.ILad < self.IEntl:
         self.IStart= self.ILad
      self.IStart= self.IStart / 10.0
      if self.IStart == 0:
         self.IStart= 0.009
#
#  Konfiguration anzeigen
#  
   def show_conf(self):
      ui_call(self._show_conf)

   def _show_conf(self):
      self.kwidget.display_conf(dict_programme[self.Progr], dict_akku_typ[self.AKTyp],str(self.AnzZellen), "%4.1f V" % self.UNenn, "%6.3f Ah" % self.CNenn, "%5.3f A" % self.ILad, "%5.3f A" %self.IEntl, self.Beschreibung)
#
#  Messwerte anzeigen
#
   def show_mess(self):
      """Meßwerte in der Kachel anzeigen, gedrosselt. / show measurements in the tile, throttled."""
      # Mac-App 0.4.0: höchstens etwa zweimal je Sekunde neu zeichnen, Zustandswechsel sofort
      # redraw at most about twice per second per channel, state changes at once
      import time as _t
      jetzt= _t.monotonic()
      zustand= (self.KanStatus, self.AkStatus, getattr(self, T.kennung("Aufz"), False),
                getattr(self, T.kennung("Progr"), None))
      if jetzt - getattr(self, "_gezeigt_um", -9.0) < 0.5 and zustand == getattr(self, "_gezeigt_zustand", None):
         return
      self._gezeigt_um= jetzt; self._gezeigt_zustand= zustand
      ui_call(self._show_mess)

   def _show_mess(self):
      """Formatiert die Meßwerte und gibt sie an die Kachel (GUI-Thread). / formats values and passes them to the tile (GUI thread)."""

      kanalstatus= dict_kstat[self.KanStatus]
      akkustatus= dict_akku_status[self.AkStatus]
      if self.AkStatus== AKSTAT_KEIN_AKKU:
         aufzdauer="--:--:--"
         akt_spannung="-.--- V"
         maximalspannung="-.--- V"
         minimalspannung="-.--- V"
         delta_peak="-.--- V"
         akt_strom="-.--- A"
         stromrichtung="-"
         letzte_gel_kapazitaet="-.--- A"
         letzte_entl_kapazitaet="-.--- A"
         messwertdatei="-"
      else:
         akt_spannung= "%6.3f V" % self.UMess
         maximalspannung= "%6.3f V" % self.UMax
         if self.UMin== UMIN_INIT:
            minimalspannung="-.--- V"
         else:
            minimalspannung= "%6.3f V" % self.UMin
         delta_peak= "%5.3f V" % self.DP
         akt_strom= "%5.3f A" % self.IMess
         stromrichtung= dict_strr[self.IRichtg]
         letzte_gel_kapazitaet= "%5.3f A" % self.CLad
         letzte_entl_kapazitaet= "%5.3f A" % self.CEntl
         dt= self.DeltaTime        # Mac-App 0.9.3.1: lokale Referenz (Gerätefaden setzt zurück) / local reference
         if self.Aufz and dt is not None:
            messwertdatei=self.logfilename
            intervall=dt.total_seconds()
            hours, remainder = divmod(intervall, 3600)
            minutes, seconds = divmod(remainder, 60)
            aufzdauer= '%02d:%02d:%02d' % (hours, minutes, seconds)
         else:
            aufzdauer="--:--:--"
            messwertdatei="-"

      self.kwidget.display_mess(kanalstatus,akkustatus,aufzdauer,akt_spannung,maximalspannung,minimalspannung,delta_peak,akt_strom,stromrichtung,letzte_gel_kapazitaet,letzte_entl_kapazitaet,messwertdatei)
#
#  Messung pro Kanal ausführen und Verarbeiten ---
#
   # DE: Mac-App 0.9.3.1 (dritter Windows-Test): so lange nach einem Dateifehler bis zum nächsten Versuch, die Meßdatei
   #     wieder zu öffnen (Sekunden). EN: 0.9.3.1 (third Windows test): seconds after a file error until the next attempt
   #     to reopen the measurement file.
   DATEI_NEUVERSUCH_S= 30.0

   def messung(self):
      """Ein Meßzyklus (Gerätefaden). Ein Fehler an der Meßdatei unterbricht ihn nicht mehr: die Abfrage samt Strom-
      und Kapazitätsgrenzen und Ende-Erkennung läuft zu Ende, gemessen wird im Speicher weiter; erst danach wird ein NEU
      aufgetretener Dateifehler einmal als KanalDateiError gemeldet (Mac-App 0.9.3.1, dritter Windows-Test).
      One measurement cycle (device thread). A measurement file error no longer interrupts it: the poll including
      current/capacity limits and end detection completes, measuring continues in memory; only afterwards a NEWLY
      occurred file error is reported once as KanalDateiError (0.9.3.1, third Windows test)."""
      self._datei_meldung= None
      self._messung_runde()
      m= self._datei_meldung
      if m is not None:
         self._datei_meldung= None
         raise m

   def _messung_runde(self):
      """Ein Meßzyklus: Status und Werte lesen, auswerten, aufzeichnen, Grenzen prüfen.
      One measurement cycle: read state and values, evaluate, record, check limits."""
      kanalnr=self.kanalnummer
      # Mac-App: Wartezeit unterbrechbar, damit Bedienbefehle nicht bis zu 2 s warten
      # EN: the delay is interruptible so user commands do not wait up to 2 s
      ende= time.monotonic()+self.delay
      while time.monotonic() < ende:
         t= self.alc7t.commthread
         if t is not None and (t.pause or t.hat_auftraege()):
            break
         time.sleep(0.05)
      self.ui.emit_message(T.t("c_alckanal2.lese_messwerte", "de") % self.kanalnummer)
      try:    
#
#        Kanal- und Akkustatus lesen
#
         oldstatus=self.KanStatus
         self.KanStatus= self.alc7t.commobject.read_KanStatus(kanalnr)
         self._selbst_beendet= None
         if self.KanStatus == KSTAT_AKTIV and not getattr(self, "_aktiv_seit", None):
            self._aktiv_seit= datetime.datetime.now(); self.start_abgelehnt= ""; self.flachkopf_hinweis= ""
            self._eigener_stopp= False   # Mac-App 0.9.3: neuer Lauf → alte Stopp-Marke weg / new run → drop old stop mark
         if oldstatus != self.KanStatus:
            self.config_menu()
            # Mac-App: merken, wann das Gerät den Kanal aktiv geschaltet hat – und ob es ihn gleich wieder beendet
            if oldstatus == KSTAT_AKTIV and self.KanStatus != KSTAT_AKTIV and getattr(self, "_aktiv_seit", None):
               self._selbst_beendet= datetime.datetime.now() - self._aktiv_seit
               self._aktiv_seit= None
         if self.KanStatus != KSTAT_AKTIV:
            self._aktiv_seit= None
            self._erste_messung= False    # Mac-App 0.9.2: ab jetzt ist ein Start „neu“, nicht „vorgefunden“ / from now on a start is "new"
         self.AkStatus = self.alc7t.commobject.read_AkStatus(kanalnr)
         # Mac-App 0.9.3: neuer Vorgang oder Akku entnommen → gemerktes Ergebnis der Kachel vergessen
         # 0.9.3: new run or battery removed → forget the tile's remembered result
         try:
            from . import letztes_ergebnis as _LE
            _LE.pruefen(self._le_schluessel(), self.KanStatus, self.AkStatus)
         except Exception:
            _plog.debug("cls_kanal.messung: letztes Ergebnis (Zusatzanzeige), im Meßtakt", exc_info=True)
#
#        Stromrichtung lesen
#
         self.IRichtgAlt = self.IRichtg
         self.IRichtg= self.alc7t.commobject.read_IRichtg(kanalnr)
         if self.IRichtgAlt == STRR_UNDEF:
            self.IRichtgAlt= self.IRichtg
#
#        Messwerte lesen
#
         m= self.alc7t.commobject.read_Mess(kanalnr)
         self.UMess= m[0] / 1000
         self.IMess= m[1] / 1000
         self.CMess= m[2] / 100
         self._entnahme_pruefen()     # Mac-App 0.9.3.1: festgehaltenes „voll“ nach Entnahme / latched "full"
         # Mac-App: meldet das Gerät „kein Akku“, fließt aber Strom, als angeschlossen behandeln
         self.akku_vermutet= False
         self._start_abgelehnt_pruefen()
         if self.AkStatus == AKSTAT_KEIN_AKKU and self.KanStatus == KSTAT_AKTIV and self.IMess > self.IStart:
            self.AkStatus= AKSTAT_AKKU_ANG
            self.akku_vermutet= True
      except Rs232Error as e:
         raise KanalError(T.t("c_alckanal2.messwerte_fehler", "de"), e.value)
#
#     Min Max Spannung
#
      # Mac-App 0.9.2: nur Meßpunkte unter Last und ohne Leerlaufspitze zählen (Vorgang 12: 17,9 V bei 3 mA)
      # 0.9.2: only points under load and without a no-load spike count (process 12: 17.9 V at 3 mA)
      self.punkt_gueltig= self._messpunkt_gueltig()
      if self.punkt_gueltig:
         if self.UMess > 0.0 :
            if self.UMess < self.UMin:
               self.UMin= self.UMess
         if self.UMess > self.UMax:
            self.UMax = self.UMess
         if self.UMess > self.DPMax:
            self.DPMax= self.UMess
#
#     Aufzeichnung beginnen wenn Akku geladen wird und Strom fliesst
#
      if not self.Aufz and not getattr(self, "_fortsetzung_geprueft", True):
         self._fortsetzung_geprueft= True
         self._fortsetzen()
         if not self.Aufz:
            from . import pflege
            if pflege.zustand(self.schluessel):
               ui_call(lambda: pflege.nach_neustart(self))
      # Mac-App 0.9.2: offener App-Start ohne Aufzeichnung – „kein Akku“ melden, Ende ins Logbuch, wenn er erlischt
      # 0.9.2: open app start without recording – report "no battery", log an end entry when it lapses
      if not self.Aufz:
         self._start_offen_pruefen()
      if not self.Aufz and self.AkStatus== AKSTAT_AKKU_ANG and self.KanStatus== KSTAT_AKTIV:
         self._aktiv_ang_n= getattr(self, "_aktiv_ang_n", 0) + 1
      else:
         self._aktiv_ang_n= 0
      # EN: start recording when a battery is connected, the channel is active and current flows
      # Mac-App 0.9.2: … oder der Kanal mehrere Abfragen lang aktiv mit Akku ist (auch bei kaum Strom)
      # 0.9.2: … or the channel has been active with a battery for several polls (even with hardly any current)
      if not self.Aufz and self.AkStatus== AKSTAT_AKKU_ANG and self.KanStatus== KSTAT_AKTIV and (
            self.IMess > self.IStart or self._aktiv_ang_n >= AKTIV_ABFRAGEN_START):
         if self.IMess > self.IStart:
            self.IMess= self.IStart
         vorgefunden= getattr(self, "_erste_messung", False)
         # Mac-App 0.9.2: vom Programm gestartet, aber im Gerät steht inzwischen ein anderes Programm (am Gerät neu
         #   gestartet, ohne daß der Kanal dazwischen „inaktiv“ meldete) → als am Gerät gestartet behandeln
         # 0.9.2: started by the app but the device now holds another program (restarted on the device without the
         #   channel reporting "inactive" in between) → treat as started on the device
         if getattr(self, "von_app", False) and not vorgefunden:
            try:
               p_geraet= self.alc7t.commobject.read_Progr(kanalnr)
            except Rs232Error:
               p_geraet= None
            if p_geraet is not None and p_geraet != PROG_UNKNOWN and p_geraet != self.Progr:
               self.von_app= False
         # Mac-App: am Gerät gestartet? Dann gelten evtl. andere Einstellungen als beim Verbinden gelesen
         self.am_geraet= not getattr(self, "von_app", False)
         offen= getattr(self, "_start_offen", None)
         self._start_offen= None
         if self.am_geraet:
            alt_progr= self.Progr
            self.readconfig() # throws KanalError
            self.show_conf()
            from .kachel import zahl
            text= T.t("c_alckanal2.vorgefunden_gelesen" if vorgefunden else "c_alckanal2.am_geraet_gelesen", "de") % (
               _prog_name(self, self.Progr), self.AnzZellen, zahl(self.CNenn,3), zahl(self.ILad,3), zahl(self.IEntl,3))
            self.start_text= text
            if offen and self.akku_nr:
               # der vom Programm gestartete Vorgang lief nie an – sein Logbuch-Start bekommt ein Ende
               # the run started by the app never got going – its log start gets an end entry
               from .akkudb import ereignis
               ereignis(self.akku_nr, self.schluessel, "ende", T.t(
                  "c_alckanal2.nicht_angelaufen_kein_akku" if offen.get("kein_akku") else "c_alckanal2.nicht_angelaufen",
                  "de") % (_prog_name(self, offen.get("progr", alt_progr), T.t("c_kachel.programm", "de")),
                           _prog_name(self, self.Progr)))
            if self.akku_nr:
               seit= getattr(self, "_zuordnung_zeit", None)
               if seit and datetime.datetime.now() - seit > datetime.timedelta(hours=1):
                  nr= self.akku_nr
                  ui_call(lambda: self._uebernahme_fragen(nr, seit, text))
               else:
                  from .akkudb import ereignis
                  ereignis(self.akku_nr, self.schluessel, "start", text)
            elif not (vorgefunden and self._still_uebernehmen(text, self.akku_anzeige, self._zuordnung_gemerkt())):
               # Mac-App 0.9.2: beim Verbinden vorgefunden und eindeutig → still übernommen; sonst fragen
               # 0.9.2: found running on connect and unambiguous → adopted silently; otherwise ask
               ui_call(lambda: self._akku_fragen(text))
         elif not self.akku_nr:
            # Mac-App 0.9.2: vom Programm gestartet, aber ohne zugeordneten Akku (Kachel zeigte nur den letzten)
            # 0.9.2: started by the app but without an assigned battery (the tile only showed the last one)
            text= T.t("c_alckanal2.vom_programm_gestartet", "de") % _prog_name(self, self.Progr,
                                                                               T.t("c_kachel.programm", "de"))
            self.start_text= text
            ui_call(lambda: self._akku_fragen(text))
         self.TStart= datetime.datetime.now()
         self.TAlt= None
         self.DeltaTimeAlt= datetime.timedelta(hours=0)
         self.Aufz= True
         self._pflege_stopp= False   # Mac-App 0.9.3.1: gilt nur für die vorige Aufzeichnung / only for the previous one
         self._erste_messung= False
         self.letzte_entnahme= None
         self.ph_liste= []      # Mac-App: abgeschlossene Schritte dieses Programms (für die Restzeit)
         self._phase_neu()
#
#        Dateikopf schreiben 
#
         # Mac-App 0.9.3.1 (dritter Windows-Test): Datei nicht zu öffnen → im Speicher weitermessen, später neu versuchen
         # 0.9.3.1 (third Windows test): file cannot be opened → keep measuring in memory, retry later
         try:
            self.open_log()
         except EnvironmentError as e:
            self._datei_fehler(e, "c_alckanal2.logdatei_oeffnen")

      # Mac-App 0.5.1: offene Auswahl in der Kachel → Geräteprogramm alle 5 s nachlesen, damit eine Änderung am
      # Gerät selbst erkannt und deutlich gemeldet wird / re-read the device program while a choice is open
      if self.KanStatus != KSTAT_AKTIV and getattr(getattr(self, "kwidget", None), "_wahl", None) is not None \
            and time.monotonic() - getattr(self, "_progr_gelesen", 0.0) > 5.0:
         self._progr_gelesen= time.monotonic()
         try:
            self.Progr= self.alc7t.commobject.read_Progr(kanalnr)
         except Rs232Error:
            pass
         ui_call(self.kwidget.refresh)
      if not self.Aufz:
         self.show_mess()
         return
      self._datei_neu_versuchen()     # Mac-App 0.9.3.1 (dritter Windows-Test) / 0.9.3.1 (third Windows test)
      # Mac-App 0.9.2: während des Laufs das Programm im Gerät nachlesen – am Gerät umgestellt (z. B. „Auffrischen“
      #   neu gestartet, ohne daß der Kanal dazwischen „inaktiv“ meldete) → laufenden Vorgang abschließen, der neue
      #   wird bei der nächsten Abfrage als „am Gerät gestartet“ aufgenommen
      # 0.9.2: re-read the device program during the run – changed on the device → close the current process; the new
      #   one is taken over at the next poll as "started on the device"
      co= self.alc7t.commobject
      if getattr(co, "PROGRAMM_IM_LAUF", False) and self.KanStatus == KSTAT_AKTIV and \
            time.monotonic() - getattr(self, "_progr_lauf_gelesen", 0.0) > PROGR_NACHLESEN_S:
         self._progr_lauf_gelesen= time.monotonic()
         try:
            p_geraet= co.read_Progr(kanalnr)
         except Rs232Error:
            p_geraet= None
         if p_geraet is not None and p_geraet != PROG_UNKNOWN and p_geraet != self.Progr:
            self._umgestellt= p_geraet
#
#     Wenn Akku geladen wird, dann Delta-Peak berechnen
#
      if self.AkStatus == AKSTAT_AKKU_ANG and  self.IRichtg == STRR_LADEN and self.UMess <= self.DPMax and getattr(self, "punkt_gueltig", True):
         self.DP= self.DPMax - self.UMess

#
#     Laufzeit berechnen
#
      if self.KanStatus== KSTAT_AKTIV:
         self.DeltaTime= datetime.datetime.now() - self.TStart
#
#     eingeladene bzw. entladene Kapazität berechnen
#
      # DE: Kapazität = Strom × Zeit, Faktor 0,975 als Korrektur aus dem Originalprogramm.
      # EN: capacity = current × time; factor 0.975 is a correction taken from the original program.
      Intervall= self.DeltaTime.total_seconds() - self.DeltaTimeAlt.total_seconds()
      if self.IRichtg== STRR_ENTLADEN:
         self.CEntl= self.CEntl+ self.IMess* Intervall/3600 * 0.975
      if self.IRichtg== STRR_LADEN:
         self.CLad= self.CLad + self.IMess * Intervall/3600 * 0.975
      self.DeltaTimeAlt= self.DeltaTime
      self._phase_messwert()
#
#     wenn Entladekapazität vom ALC7000 gelöscht wird (bei Überhitzung), dann soll die
#     berechnete Kapazität verwendet werden
#
      if self.IRichtg == STRR_ENTLADEN:
         if self.CMess < self.CMessAlt:
            self.CFlag= True
         self.CMessAlt= self.CMess

      if self.CFlag:
         self.CMess= self.CEntl
#
#     Lade- oder Entladestrom zu hoch (mehr als IGRENZ%)
#
      if self.Progr != PROG_REFRESH:
          Laufzeit= int(self.DeltaTime.total_seconds())
          # Mac-App: nach jedem Phasenwechsel Schonfrist (das Gerät regelt den Strom erst ein),
          # Abbruch erst nach IUEBER_ANZAHL Meßwerten in Folge
          # EN: safety stop: grace period after each phase change (device still regulating the current),
          #     abort only after IUEBER_ANZAHL readings in a row above the limit
          ph_sek= (datetime.datetime.now()-self.ph_start).total_seconds() if hasattr(self,'ph_start') else Laufzeit
          laden= self.IRichtg== STRR_LADEN
          zu_hoch= (laden and self.IMess > self.ILadGr) or (self.IRichtg==STRR_ENTLADEN and self.IMess > self.IEntlGr)
          if zu_hoch and Laufzeit > TCHECKDELAY and ph_sek > TCHECKDELAY and self.IRichtg == self.IRichtgAlt:
             self.i_ueber= getattr(self,'i_ueber',0)+1
          else:
             self.i_ueber= 0
          if self.i_ueber >= IUEBER_ANZAHL:
            grenze= self.ILadGr if laden else self.IEntlGr
            eingestellt= self.ILad if laden else self.IEntl
            self.abbruch_info= dict(richtung=T.t("c_kachel.ladestrom" if laden else "c_kachel.entladestrom", "de"),
                                    imess=self.IMess,
                                    umess=self.UMess, grenze=grenze, eingestellt=eingestellt,
                                    ph_sek=int(ph_sek), anzahl=self.i_ueber, am_geraet=getattr(self,"am_geraet",False))
            self.write_log_mess()
            self.write_log_msg(T.t("c_alckanal2.log_strom_laden" if laden else "c_alckanal2.log_strom_entladen",
                                   "de") % (self.IMess, grenze, eingestellt, round((IGRENZ-1)*100), self.i_ueber, int(ph_sek)//60, int(ph_sek)%60))
            try:
               self.alc7t.commobject.write_KanAktivieren(kanalnr,KSTAT_INAKTIV)
               self.KanStatus= self.alc7t.commobject.read_KanStatus(kanalnr)

            except Rs232Error as e:
               raise KanalError(T.t("c_alckanal2.deaktivieren_fehler", "de"),e.value)

            self.IGrFlag= True
            self.AkStatus= AKSTAT_AKKU_VOLL

#
#     Kapazitätsgrenze überschritten?
#
      if self.IRichtg== STRR_LADEN and self.Progr != PROG_REFRESH and self.CLad > self.CLadGr:
         self.write_log_msg(T.t("c_alckanal2.log_kapazitaet", "de") % (self.CLad, self.CLadGr) )
         try:
            self.alc7t.commobject.write_KanAktivieren(kanalnr,KSTAT_INAKTIV)
            self.KanStatus= self.alc7t.commobject.read_KanStatus(kanalnr)

         except Rs232Error as e:
            raise KanalError(T.t("c_alckanal2.deaktivieren_fehler", "de"),e.value)

         self.CGrFlag= True
         self.AkStatus= AKSTAT_AKKU_VOLL
#
#        Änderung der Stromrichtung
#
      if self.IRichtg != self.IRichtgAlt:
         self._phase_abschluss(self.IRichtgAlt)   # Mac-App: Zusammenfassung der beendeten Phase
         self._phase_merken(self.IRichtgAlt)       # Mac-App: für die Restzeit-Schätzung
         self._datei_notiz(T.t("c_alckanal2.notiz_umschalten", "de") % (self.UMess, self.IMess))
         self._phase_neu()
         if self.IRichtgAlt== STRR_LADEN:
            self.CEntl= 0
            self.CEntlAlt=0
            self.CFlag= False
#
#           Ausgabe in Datei 
#
            self.write_log_msg(T.t("c_alckanal2.log_auf_entladen", "de") % (self.CLad, self.DP) )

         if self.IRichtgAlt== STRR_ENTLADEN:
            self.CLad=0
            self.DP=0
            self.DPMax=0
#
#           Ausgabe in Datei 
#
            self.write_log_msg(T.t("c_alckanal2.log_auf_laden", "de") % self.CMess)

      if self.IRichtg == self.IRichtgAlt and self.AkStatus == AKSTAT_AKKU_ANG:
#
#        Ausgabe in Datei
#
         self.write_log_mess()     # Dateifehler → _datei_fehler, kein Abbruch / file error → no abort
         self._laufend_sichern(sofort=False)

      self.show_mess()
      self.sig_refresh.emit()
#
#        Messprogrammende, Dateien schliessen
#
      if self.AkStatus > AKSTAT_AKKU_ANG or self.KanStatus == KSTAT_INAKTIV or getattr(self, "_umgestellt", None) is not None:
         self._aufzeichnung_beenden()

   def _aufzeichnung_beenden(self):
      """Laufende Aufzeichnung abschließen (NUR im Gerätefaden): Meßdatei mit Abschluß schließen, Vorgang speichern,
      Aufz=False – auch wenn dabei etwas scheitert. Gemeinsam für das Ende in messung(), do_stop() und
      _vorige_aufzeichnung_abschliessen() (Mac-App 0.9.3.1, dritter Windows-Test).
      Closes the running recording (device thread ONLY): file with trailer, run stored, Aufz=False – even if something
      fails. Shared by the end in messung(), do_stop() and _vorige_aufzeichnung_abschliessen() (0.9.3.1)."""
      if not self.Aufz:
         return
      umgestellt= getattr(self, "_umgestellt", None)
      nr_behalten= self.akku_nr if umgestellt is not None else ""
      try:
         if umgestellt is not None:
            self.write_log_msg(T.t("c_alckanal2.log_umgestellt", "de") % (
               _prog_name(self, self.Progr), _prog_name(self, umgestellt)))
         self.close_log()
      finally:
         # Mac-App 0.9.3.1: Zustand immer stimmig – nie Aufz=True ohne Abschluß / state always consistent
         self.Aufz= False
         l= self.logfile
         self.logfile= None
         if l is not None:
            try:
               l.close()
            except Exception:
               _plog.debug("cls_kanal._aufzeichnung_beenden: Datei schließen", exc_info=True)
         if umgestellt is not None:
            # Mac-App 0.9.2: derselbe Akku steckt noch – Zuordnung für den am Gerät gestarteten Folgevorgang behalten
            # 0.9.2: the same battery is still inserted – keep the assignment for the follow-up run started on the device
            self._umgestellt= None
            self.Progr= umgestellt
            self.von_app= False
            if nr_behalten and not self.akku_nr:
               self.akku_nr= nr_behalten

   def _akku_beim_befehl(self):
      """Mac-App 0.9.3.1: (Akkunummer, Zuordnungszeit) beim Aufruf eines Befehls (Bedienfaden) – für
      _vorige_aufzeichnung_abschliessen. / (battery number, assignment time) when a command is called (GUI thread)."""
      return (self.akku_nr, getattr(self, "_zuordnung_zeit", None))

   def _vorige_aufzeichnung_abschliessen(self, akku_befehl=None):
      """DE: Mac-App 0.9.3.1 (dritter Windows-Test), NUR im Gerätefaden (arbeit() von do_start, kanal_programmieren,
      do_config_program): ist noch eine Aufzeichnung offen (Kanal am Gerät bzw. vor der nächsten Abfrage beendet),
      Status frisch lesen und sie abschließen (Vorgang in die Datenbank – dabei wird die Zuordnung frei).
      akku_befehl (Start, Programmwahl; aus _akku_beim_befehl): war beim Befehl ein Akku zugeordnet, bleibt er es –
      derselbe Akku steckt noch, und der Befehl galt ihm. Das gilt auch, wenn die Abfrage den Lauf zwischen Befehl und
      Auftrag schon abgeschlossen hat. So verhält sich ein sofortiger Neustart wie einer nach längerem Warten (dort
      übernimmt die Kachel den zuletzt gezeigten Akku über akku_vor_start). Beim Programmieren neuer Akkudaten wird
      nichts behalten (wie im normalen Ablauf; Lotse/Pflege ordnen danach selbst zu).
      EN: 0.9.3.1 (third Windows test), device thread ONLY: if a recording is still open (channel ended on the device
      or before the next poll), read the state afresh and close it (run stored – which clears the assignment).
      akku_befehl (start, program choice): if a battery was assigned at the command it stays assigned – the same
      battery is still inserted and the command was meant for it, also if the poll already closed the run between
      command and job. So an immediate restart behaves like one after a longer wait. Not when programming new battery
      data (as in the normal flow; pilot/care assign afterwards themselves)."""
      if self.Aufz:
         co= self.alc7t.commobject
         self.KanStatus= co.read_KanStatus(self.kanalnummer)
         self.AkStatus= co.read_AkStatus(self.kanalnummer)
         try:
            self._aufzeichnung_beenden()
            self._datei_meldung_abgeben()
         except Exception:
            # Aufz ist trotzdem False (finally in _aufzeichnung_beenden); der neue Vorgang darf starten
            # Aufz is False anyway (finally in _aufzeichnung_beenden); the new run may start
            _plog.exception("cls_kanal._vorige_aufzeichnung_abschliessen: Kanal %s", self.kanalnummer)
         self.show_mess()
      nr, zeit= akku_befehl or ("", None)
      if nr and not self.akku_nr:
         # direkt gesetzt: kein neuer_akku() (derselbe Akku), alte Zuordnungszeit bleibt
         # set directly: no neuer_akku() (same battery), the old assignment time stays
         self._akku_nr= nr
         if zeit is not None:
            self._zuordnung_zeit= zeit
         self._zuordnung_sichern()
#
#  Alte Logdateien sichern, neue Datei öffnen und Header schreiben ---
#  Fehlerbehandlung in Methode messung
#
   def open_log(self):
      """Ältere Meßdateien weiterschieben, neue .amw-Datei öffnen und Kopf schreiben.
      Rotates older measurement files, opens a new .amw file and writes its header."""
      kanalnr= self.kanalnummer
      sl= self.schluessel      # Mac-App 3.0: Dateiname über den Schlüssel / file name via key
      # Mac-App: je Kanal nur die letzten zwei Meßdateien behalten (0_ und 1_)
      # EN: keep only the last two measurement files per channel (0_ and 1_)
      for alt in ("2_kanal%d.amw" % sl, "3_kanal%d.amw" % sl):
         if os.path.isfile(alt):
            os.remove(alt)
      if os.path.isfile(self.logfilename):
         j=1
         while True:
            name_old= "%d_kanal%d.amw" % (j, sl)
            name_new= "%d_kanal%d.amw" % (j-1,sl)
            if os.path.isfile(name_old):
               os.remove(name_old)
            if os.path.isfile(name_new):
               os.rename(name_new, name_old)
            j=j-1
            if j == 0 :
               break
      # Mac-App 0.9.3.1 (dritter Windows-Test): logfile erst nach geschriebenem Kopf setzen – nie eine geschlossene
      # Datei in self.logfile stehen lassen / set logfile only after the header – never leave a closed file there
      l= open(self.logfilename,"w")
      dt=datetime.datetime.now()
      time=dt.strftime("%H:%M:%S")
      date=dt.strftime("%d-%m-%Y")
      try:
         l.write("# Messdatendatei des Programms pyalc7t angelegt "+date+" "+time+"\n")
         l.write("#\n")
         l.write("# Konfiguration des Kanals\n")
         l.write("#\n")
         l.write("# Einstellungen beim Start der Aufzeichnung:\n")
         l.write("# Kanal:         %6d         Programm:     %s\n" % (kanalnr, dict_programme[self.Progr]))
         g= self.alc7t
         if getattr(g, "nr", 1) != 1 or getattr(getattr(g, "info", None), "schluessel", "alc7000") != "alc7000":
            # Mac-App 3.0: Herkunft der Messung / origin of the measurement
            l.write("# Gerät: %d %s (%s)\n" % (getattr(g, "nr", 1), getattr(g, "name", ""), getattr(g, "kennung", "")))
         l.write("# Zellenzahl:    %6d         Akkutyp:      %s\n" % (self.AnzZellen, dict_akku_typ[self.AKTyp]))
         l.write("# Nennspannung:  %6.2f V     Ladestrom:    %5.3f A\n" % (self.UNenn, self.ILad))
         l.write("# Nennkapazität: %6.3f Ah    Entladestrom: %5.3f A\n" % (self.CNenn, self.IEntl))
         l.write("#\n")
         l.write("# Messwerte\n")
         l.write("# Zeit [Sek] Spannung [V] Strom [A]\n")
         l.flush()
      except EnvironmentError:
         try:
            l.close()
         except EnvironmentError:
            pass
         raise
      self.logfile= l
      self._datei_eigen= True
      self._datei_n= 0
        
#
#  Messwerte in Logdatei schreiben und in Messwertspeicher für Messw.fenster ---
#  Fehlerbehandlung in Methode messung
#    
   def write_log_mess(self):
      """Schreibt einen Meßwert in die Datei und den Meßwertspeicher (plus Temperaturen).
      Writes one reading to the file and the in-memory list (plus temperatures)."""
      # Mac-App 0.9.3.1 (dritter Windows-Test): erst in den Speicher, dann (falls offen) in die Datei; ein Dateifehler
      # wird vermerkt (_datei_fehler) und bricht die Messung nicht ab / memory first, then the file if open; a file
      # error is noted and does not abort the measurement
      Laufzeit= int(self.DeltaTime.total_seconds())
      self.messwerte.append(["%06d" % Laufzeit, "%6.3f" % self.UMess, "%5.3f" % self.IMess])
      l=self.logfile
      if l is not None:
         try:
            l.write("  %06d        %2.3f      %1.3f\n" % ( Laufzeit, self.UMess, self.IMess ))
            l.flush()
            self._datei_n= len(self.messwerte)
         except (EnvironmentError, ValueError) as e:
            self._datei_fehler(e, "c_alckanal2.logdatei_schreiben")
            l= None
      # Mac-App 3.0: Temperaturen mitschreiben, wenn das Gerät sie liefert (höchstens alle 30 s)
      # log temperatures if the device provides them (at most every 30 s)
      if Laufzeit - getattr(self, "_temp_zeit", -99) >= 30:
         self._temp_zeit= Laufzeit
         try:
            t= self.alc7t.commobject.temperaturen()
         except Exception:
            _plog.debug("cls_kanal.write_log_mess: Temperatur optional, im Takt", exc_info=True)
            t= None
         # Mac-App 0.9.0: Wert des diesem Kanal zugeordneten externen Fühlers mitschreiben (Zuordnung „g1/k2“)
         # 0.9.0: also log the value of the external sensor mapped to this channel (mapping "g1/k2")
         from . import fuehler as FU
         try:
            fz= FU.fuer_kanal("g%d" % int(getattr(self.alc7t, "nr", 1) or 1), self.kanalnummer)
         except Exception:
            _plog.debug("cls_kanal.write_log_mess: Fühlerwert optional, im Takt", exc_info=True)
            fz= None
         zeile= FU.temperaturzeile(Laufzeit, t if isinstance(t, dict) else None, fz)
         if zeile and l is not None and self.logfile is l:
            try:
               l.write(zeile)
            except (EnvironmentError, ValueError):
               pass
         if t and any(v is not None for v in t.values()):
            self.temperatur= t
      self.anz_messwerte+=1

   # Mac-App: laufende Aufzeichnung über Beenden/Neustart der App hinweg fortsetzen
   # EN: fields saved so a running recording survives quitting/restarting the app
   _LAUFEND= ("akku_nr","akku_anzeige",T.kennung("Beschreibung"),T.kennung("Progr"),"CLad","CEntl","CEntlAlt","CMessAlt","CFlag",
              "UMin","UMax","DPMax","DP","IRichtg","ILad","IEntl","letzte_entnahme",
              "ph_usum","ph_isum","ph_n","ph_umax","ph_ulast","ph_liste","ph_u0")

   # Mac-App: Akkuzuordnung je Kanal dauerhaft merken (auch ohne laufende Aufzeichnung)
   @property
   def akku_nr(self):
      return getattr(self, "_akku_nr", "")

   # DE: Setter merkt Zeitpunkt der Zuordnung und speichert sie sofort.
   # EN: the setter records when the assignment changed and saves it at once.
   @akku_nr.setter
   def akku_nr(self, wert):
      neu= (wert or "") != getattr(self, "_akku_nr", "")
      if neu:
         self._zuordnung_zeit= datetime.datetime.now()
      self._akku_nr= wert or ""
      self._zuordnung_sichern()
      # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.): neuer Akku an einem ruhenden Kanal zugeordnet → der Fertig-Zustand
      #     des alten Vorgangs („voll“, Entnahmehinweis) gehört nicht zum neuen Akku: wie eine Entnahme behandeln.
      # EN: 0.9.3.1: a new battery assigned to an idle channel → the finished state of the old run ("full", removal
      #     note) does not belong to the new battery: treat it like a removal.
      if neu and wert and getattr(self, "_zuordnung_bereit", False) and not getattr(self, T.kennung("Aufz"), False) \
            and getattr(self, "KanStatus", KSTAT_AKTIV) != KSTAT_AKTIV:
         self.neuer_akku()

   def neuer_akku(self):
      """DE: Mac-App 0.9.3.1: alter Akku ist draußen bzw. ein anderer zugeordnet (Spannungssprung, neue Zuordnung,
      Hinweis in der Kachel quittiert): festgehaltenes „voll“/„leer“ des Geräts nicht mehr übernehmen, gemerktes
      Ergebnis vergessen. Nur für einen ruhenden Kanal; ein Start setzt es zurück.
      EN: 0.9.3.1: the old battery is out or another one is assigned (voltage jump, new assignment, note acknowledged
      on the tile): no longer take over the device's latched "full"/"empty", forget the remembered result. Only for an
      idle channel; a start resets it."""
      if getattr(self, "KanStatus", KSTAT_AKTIV) == KSTAT_AKTIV:
         return
      self._entnommen= True
      if self.AkStatus in (AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
         self.AkStatus= AKSTAT_KEIN_AKKU if self.UMess < ENTNAHME_U else AKSTAT_AKKU_ANG
      try:
         from . import letztes_ergebnis as _LE
         _LE.loeschen(self._le_schluessel())
      except Exception:
         _plog.debug("cls_kanal.neuer_akku: letztes Ergebnis/Entnahme", exc_info=True)

   @property
   def akku_anzeige(self):
      return getattr(self, "_akku_anzeige", "")

   @akku_anzeige.setter
   def akku_anzeige(self, wert):
      self._akku_anzeige= wert or ""
      self._zuordnung_sichern()

   def _uebernahme_fragen(self, nr, seit, text):
      """Mac-App (GUI-Thread): am Gerät gestarteter Vorgang – den schon länger zugeordneten Akku übernehmen?
      (GUI thread) a run was started on the device – ask whether the long-assigned battery still applies."""
      from .akkudb import ereignis
      box= QtWidgets.QMessageBox(self.kwidget.window())
      box.setIcon(QtWidgets.QMessageBox.Question)
      box.setWindowTitle(T.t("c_alckanal2.uebernehmen_titel") % self.kanalnummer)
      box.setText(T.t("c_alckanal2.uebernehmen_frage") % (
                  self.kanalnummer, _prog_name(self, self.Progr, sprache=T.sprache()), nr, seit.strftime("%d.%m. %H:%M")))
      ja= box.addButton(T.t("c_alckanal2.uebernehmen_ja") % nr, QtWidgets.QMessageBox.YesRole)
      anderer= box.addButton(T.t("c_alckanal2.anderen_akku"), QtWidgets.QMessageBox.ActionRole)
      nein= box.addButton(T.t("c_alckanal2.ohne_akku"), QtWidgets.QMessageBox.NoRole)
      box.setDefaultButton(ja)
      box.exec()
      if self.akku_nr != nr:
         return            # inzwischen anders zugeordnet
      if box.clickedButton() == ja:
         self._zuordnung_zeit= datetime.datetime.now(); self._zuordnung_sichern()
         ereignis(nr, self.schluessel, "start", text)    # Mac-App 0.9.2: als Start ins Logbuch / as start entry
         return
      self.akku_nr= ""; self.akku_anzeige= ""; self.Beschreibung= ""
      if box.clickedButton() == anderer:
         self.kwidget.akku_zuordnen()
         if self.akku_nr:
            ereignis(self.akku_nr, self.schluessel, "info", text)
      self.kwidget.refresh()

   def _zuordnung_pfad(self):
      return os.path.join(plattform.daten_ordner(),
                          "zuordnung_kanal%d.json" % self.schluessel)

   def _zuordnung_sichern(self):
      """Akku-Zuordnung des Kanals atomar (über .neu-Datei) speichern.
      Saves the channel's battery assignment atomically (via a .neu file)."""
      if not getattr(self, "_zuordnung_bereit", False):
         return
      try:
         p= self._zuordnung_pfad()
         with open(p + ".neu", "w") as f:
            json.dump({"akku_nr": self.akku_nr, "akku_anzeige": self.akku_anzeige,
                       "zeit": datetime.datetime.now().isoformat(),
                       "zugeordnet": getattr(self, "_zuordnung_zeit", datetime.datetime.now()).isoformat()}, f)
         os.replace(p + ".neu", p)
      except Exception:
         pass

   def _zuordnung_laden(self):
      """Gespeicherte Akku-Zuordnung laden (nur wenn jünger als 14 Tage).
      Loads the saved battery assignment (only if younger than 14 days)."""
      # DE: Sperre verhindert, daß die Setter beim Laden gleich wieder schreiben.
      # EN: the flag keeps the setters from writing back while loading.
      self._zuordnung_bereit= False
      self._zuordnung_datei= None
      try:
         with open(self._zuordnung_pfad()) as f:
            d= json.load(f)
         # Mac-App 0.9.2: Dateistand beim Verbinden merken (die Setter überschreiben die Datei später)
         # 0.9.2: remember the file contents at connect time (the setters overwrite the file later)
         self._zuordnung_datei= [d.get("akku_nr") or "", d.get("akku_anzeige") or ""]
         alter= datetime.datetime.now() - datetime.datetime.fromisoformat(d.get("zeit"))
         if alter < datetime.timedelta(days=14):
            if d.get("akku_nr") and not self.akku_nr:
               self._akku_nr= d["akku_nr"]
               self._zuordnung_zeit= datetime.datetime.fromisoformat(d.get("zugeordnet") or d.get("zeit"))
            if d.get("akku_anzeige") and not self.akku_anzeige:
               self._akku_anzeige= d["akku_anzeige"]
            if self.akku_anzeige and not self.Beschreibung:
               self.Beschreibung= T.t("c_lotse_quelle.akku_n", "de") % self.akku_anzeige
      except Exception:
         pass
      self._zuordnung_bereit= True

   def _laufend_pfad(self):
      return os.path.join(plattform.daten_ordner(),
                          "laufend_kanal%d.json" % self.schluessel)

   def _laufend_sichern(self, sofort=True):
      """Zustand der laufenden Aufzeichnung für einen App-Neustart sichern.
      Saves the running recording's state so it can resume after an app restart."""
      if not self.Aufz or self.TStart is None:
         return
      # Mac-App 0.4.0: während der Messung höchstens alle 10 s schreiben (viele Geräte); beim Beenden/Zuordnen sofort
      # during measuring write at most every 10 s (many devices); immediately on disable/assignment
      jetzt_m= time.monotonic()
      if not sofort and jetzt_m - getattr(self, "_laufend_zeit", -99.0) < 10.0:
         return
      self._laufend_zeit= jetzt_m
      d= {k: getattr(self, k, None) for k in self._LAUFEND}
      d["TStart"]= self.TStart.isoformat()
      d["ph_start"]= self.ph_start.isoformat() if getattr(self, "ph_start", None) else None
      d["zeit"]= datetime.datetime.now().isoformat()
      d["ordner"]= os.getcwd()
      try:
         p= self._laufend_pfad()
         with open(p + ".neu", "w") as f:
            json.dump(d, f)
         os.replace(p + ".neu", p)
      except Exception:
         pass

   def _laufend_entfernen(self):
      """Gesicherten Laufzustand der Aufzeichnung löschen. / deletes the saved running state of the recording."""
      try:
         os.remove(self._laufend_pfad())
      except OSError:
         pass

   def _fortsetzen(self):
      """Nach App-Neustart eine laufende Aufzeichnung fortsetzen und die Lücke schätzen.
      After an app restart, resume a running recording and estimate the gap."""
      try:
         with open(self._laufend_pfad()) as f:
            d= json.load(f)
      except Exception:
         return
      jetzt= datetime.datetime.now()
      try:
         gesichert= datetime.datetime.fromisoformat(d["zeit"])
         tstart= datetime.datetime.fromisoformat(d["TStart"])
      except Exception:
         self._laufend_entfernen(); return
      # nur fortsetzen, wenn dasselbe Programm noch im Gerät steht und es nicht zu alt ist
      # EN: resume only if the same program is still set on the device, not older than 7 days, same folder
      if d.get("Progr") != self.Progr or (jetzt - gesichert).days >= 7 or d.get("ordner") != os.getcwd():
         self._laufend_entfernen(); return
      for k in self._LAUFEND:
         if k in d and d[k] is not None and k not in ("ILad","IEntl"):
            setattr(self, k, d[k])
      self.letzte_entnahme= d.get("letzte_entnahme")
      self.TStart= tstart
      try:
         self.ph_start= datetime.datetime.fromisoformat(d["ph_start"]) if d.get("ph_start") else jetzt
      except (ValueError, TypeError):
         self.ph_start= jetzt
      luecke= (jetzt - gesichert).total_seconds()
      alt_richtung= d.get("IRichtg")
      # Kapazität während der Lücke schätzen (Gerät lädt/entlädt mit dem eingestellten Strom weiter)
      # EN: estimate capacity during the gap (device keeps charging/discharging at the set current)
      geschaetzt= ""
      if self.KanStatus == KSTAT_AKTIV and alt_richtung == self.IRichtg:
         if self.IRichtg == STRR_LADEN:
            self.CLad+= self.ILad * luecke/3600 * 0.975; geschaetzt= "laden"
         elif self.IRichtg == STRR_ENTLADEN:
            self.CEntl+= self.IEntl * luecke/3600 * 0.975; geschaetzt= "entladen"
      self.IRichtgAlt= alt_richtung if alt_richtung else self.IRichtg
      self.DeltaTime= jetzt - self.TStart
      self.DeltaTimeAlt= self.DeltaTime
      self.TAlt= None
      # Messdatei weiterschreiben und Kurve wieder einlesen
      self.messwerte= []
      try:
         with open(self.logfilename) as f:
            for z in f:
               t= z.split()
               if z.startswith("#") or len(t) < 3:
                  continue
               self.messwerte.append(["%06d" % int(t[0]), "%6.3f" % float(t[1]), "%5.3f" % float(t[2])])
         self.anz_messwerte= len(self.messwerte)
         self.logfile= open(self.logfilename, "a")
         self.logfile.write("# %s\n" % (T.t({"laden": "c_alckanal2.datei_luecke_laden",
                                               "entladen": "c_alckanal2.datei_luecke_entladen"}.get(
                                                  geschaetzt, "c_alckanal2.datei_luecke"), "de")
                                         % (luecke//3600, luecke%3600//60)))
         self.logfile.flush()
         self._datei_eigen= True
         self._datei_n= len(self.messwerte)
      except Exception:
         _plog.exception("cls_kanal._fortsetzen: Fortsetzen nach Neustart fehlgeschlagen, es wird eine neue Datei")
         # Mac-App 0.9.3.1 (dritter Windows-Test): halb geöffnete Datei schließen; scheitert auch die neue Datei, im
         # Speicher weitermessen (später neuer Versuch) / close a half-opened file; if the new file fails as well,
         # keep measuring in memory (retry later)
         l= self.logfile
         self.logfile= None
         if l is not None:
            try:
               l.close()
            except Exception:
               pass
         try:
            self.open_log()
            self._datei_n= len(self.messwerte)    # wie bisher: Kurve im Speicher bleibt / as before
         except EnvironmentError as e:
            self._datei_fehler(e, "c_alckanal2.logdatei_oeffnen")
      self.Aufz= True
      self._erste_messung= False
      if not self.akku_nr and self.KanStatus == KSTAT_AKTIV:
         # Mac-App 0.9.2: fortgesetzter Vorgang ohne Akku (0.9.1/0.9.2: Start über die Kachel bzw. nach mißlungenem
         #   Schnellstart, die Kachel zeigte nur den letzten Akku). Ist der gezeigte bzw. gemerkte Akku eindeutig, still
         #   übernehmen (Logbuch-Vermerk), sonst fragen.
         # 0.9.2: resumed process without a battery (started via the tile or after a failed quick start; the tile only
         #   showed the last battery). If the shown/remembered battery is unambiguous adopt it silently (log entry),
         #   otherwise ask.
         text= T.t("c_alckanal2.laeuft_fortgesetzt", "de") % (
            _prog_name(self, self.Progr, T.t("c_kachel.programm", "de")), self.TStart.strftime("%d.%m. %H:%M"))
         if not self._still_uebernehmen(text, d.get("akku_anzeige"), self._zuordnung_gemerkt()):
            ui_call(lambda: self._akku_fragen(text))
      if self.akku_nr:
         from .akkudb import ereignis
         if self.KanStatus == KSTAT_AKTIV:
            text= T.t({"laden": "c_alckanal2.neustart_fortgesetzt_laden",
                       "entladen": "c_alckanal2.neustart_fortgesetzt_entladen"}.get(
                          geschaetzt, "c_alckanal2.neustart_fortgesetzt"), "de") % (luecke//3600, luecke%3600//60)
         else:
            text= T.t("c_alckanal2.neustart_beendet", "de") % gesichert.strftime("%H:%M")
         ereignis(self.akku_nr, self.schluessel, "info", text)

   # Mac-App: Kennwerte je Lade-/Entladephase fürs Akku-Logbuch
   # EN: per charge/discharge phase figures for the battery log; this starts a new phase
   def _phase_neu(self):
      self.ph_start= datetime.datetime.now()
      self.ph_usum= 0.0; self.ph_isum= 0.0; self.ph_n= 0
      self.ph_umax= 0.0; self.ph_ulast= 0.0
      self.ph_u0= None      # Spannung beim ersten Meßwert des Schritts (Ladezustand grob schätzen)

   def _phase_merken(self, richtung):
      """Mac-App: abgeschlossenen Lade-/Entladeschritt in ph_liste eintragen (Restzeit, Zyklen zählen).
      Adds the finished charge/discharge step to ph_liste (remaining time, cycle count)."""
      if richtung not in (STRR_LADEN, STRR_ENTLADEN):
         return
      if getattr(self, "ph_liste", None) is None:
         self.ph_liste= []
      sek= int((datetime.datetime.now()-self.ph_start).total_seconds()) if getattr(self, "ph_start", None) else 0
      if richtung == STRR_LADEN:
         ah= self.CLad
      else:
         ah= self.CMess if self.CMess > 0 else self.CEntl
      self.ph_liste.append(dict(art="L" if richtung == STRR_LADEN else "E", ah=round(ah,4), sek=sek))

   def _phase_messwert(self):
      """Meßwert in die Phasensummen aufnehmen. / adds the reading to the phase totals."""
      if not hasattr(self,'ph_start') or self.AkStatus != AKSTAT_AKKU_ANG or self.IMess <= 0 or self.IRichtg != self.IRichtgAlt:
         return
      if self.ph_n == 0:
         self.ph_u0= self.UMess
      self.ph_usum+= self.UMess; self.ph_isum+= self.IMess; self.ph_n+= 1
      self.ph_umax= max(self.ph_umax, self.UMess); self.ph_ulast= self.UMess

   def _phase_abschluss(self, richtung):
      """Zusammenfassung der beendeten Phase ins Akku-Logbuch schreiben.
      Writes a summary of the finished phase to the battery log."""
      if not self.akku_nr or not hasattr(self,'ph_start') or self.ph_n < 2:
         return
      from .akkudb import ereignis
      from .kachel import zahl
      sek= int((datetime.datetime.now()-self.ph_start).total_seconds())
      dauer= "%d:%02d h" % (sek//3600, sek%3600//60)
      uschnitt= self.ph_usum/self.ph_n; ischnitt= self.ph_isum/self.ph_n
      zellen= max(self.AnzZellen,1)
      if richtung == STRR_LADEN:
         ereignis(self.akku_nr, self.schluessel, "phase",
            T.t("c_alckanal2.ladephase", "de") % (
            zahl(self.CLad,3), dauer, zahl(self.ph_umax,3), zahl(self.ph_umax/zellen,3), round(self.DP*1000), zahl(ischnitt,3)))
      elif richtung == STRR_ENTLADEN:
         entnommen= self.CMess if self.CMess > 0 else self.CEntl
         self.letzte_entnahme= entnommen
         ereignis(self.akku_nr, self.schluessel, "phase",
            T.t("c_alckanal2.entladephase", "de") % (
            zahl(entnommen,3), dauer, zahl(uschnitt,3), zahl(uschnitt/zellen,3), zahl(self.ph_ulast,3), zahl(ischnitt,3)))
      self.ph_n= 0

   def _start_abgelehnt_pruefen(self):
      """Mac-App: Gerät hat ein Programm nach kurzer Zeit selbst beendet, ohne Akku zu erkennen.
      Detects that the device ended a program by itself shortly after start without detecting a battery."""
      dauer= getattr(self, "_selbst_beendet", None)
      if dauer is None or dauer > datetime.timedelta(minutes=10) or self.AkStatus != AKSTAT_KEIN_AKKU:
         return
      if self.Aufz and (self.CLad + self.CEntl) > 0.005:
         return
      from .kachel import zahl, mitteilung
      zellen= max(self.AnzZellen, 1)
      sek= int(dauer.total_seconds())
      grund= (T.t("c_alckanal2.keine_akkuspannung", "de") if self.UMess < 0.05 else
              (T.t("c_alckanal2.spannung_niedrig", "de") % zahl(self.UMess/zellen)) if self.UMess < 0.3*zellen
              else T.t("c_alckanal2.kein_akku_erkannt", "de"))
      # DE: Mac-App 0.9.3.1: ganze Sätze aus dem Katalog (Auffrischen bzw. Kontakt-Hinweis), keine Bruchstücke.
      # EN: 0.9.3.1: whole sentences from the catalogue (refresh or contact hint), no fragments.
      schl= "selbst_beendet_auffrischen" if self.Progr == PROG_REFRESH else "selbst_beendet_kontakt"
      werte= (_prog_name(self, self.Progr, T.t("c_alckanal2.das_programm", "de")), sek//60, sek%60, grund,
              zahl(self.UMess), round(self.IMess*1000))
      text= T.t("c_alckanal2." + schl, "de") % werte
      # Mac-App 0.9.3: Flachkopf-Akku → Kontakt-Hinweis anhängen und an die Meldungsziele (sonst wie bisher)
      # 0.9.3: flat-top battery → append the contact hint and send to the notification targets (else unchanged)
      text= self._flachkopf_text(text)
      self.start_abgelehnt= text
      mitteilung(T.t("c_alckanal2.titel_beendet", "de") % (self.geraetename, self.kanalnummer),
                 self._wer_text(text, schl=schl, werte=werte), "fehler")
      if self.akku_nr:
         from .akkudb import ereignis
         ereignis(self.akku_nr, self.schluessel, "warnung", text)
      self._flachkopf_melden(self._wer_text(getattr(self, "_fk_grundtext", text), True))

   def _wer_text(self, text, mit_geraet=False, schl=None, werte=()):
      """Mac-App 0.9.3.1: Meldung mit vorangestelltem Akku (sonst Kanal), deutsch gespeichert; mit_geraet: zusätzlich
      „Gerät – Kanal N:“ davor (Flachkopf-Meldung). schl/werte: Katalogsatz des Textes – ist der Text unverändert
      (kein Flachkopf-Zusatz), gilt der ganze Satz mit Akku bzw. Kanal davor (c_alckanal2.akku_<schl>), damit die
      Rückwärtssuche ihn sicher findet.
      0.9.3.1: message prefixed with the battery (else the channel), stored in German; mit_geraet: additionally
      "device – channel N:" in front. schl/werte: catalogue sentence of the text – if unchanged (no flat-top note),
      the whole sentence with battery or channel in front is used so the reverse lookup finds it."""
      if schl and not mit_geraet and text == T.t("c_alckanal2." + schl, "de") % werte:
         if self.akku_anzeige:
            return T.t("c_alckanal2.akku_" + schl, "de") % ((self.akku_anzeige,) + tuple(werte))
         return T.t("c_alckanal2.kanal_" + schl, "de") % ((self.kanalnummer,) + tuple(werte))
      if mit_geraet:
         if self.akku_anzeige:
            return T.t("c_alckanal2.geraet_akku_text", "de") % (self.geraetename, self.kanalnummer, self.akku_anzeige,
                                                                text)
         return T.t("c_alckanal2.geraet_kanal_text", "de") % (self.geraetename, self.kanalnummer, self.kanalnummer, text)
      if self.akku_anzeige:
         return T.t("c_alckanal2.akku_text", "de") % (self.akku_anzeige, text)
      return T.t("c_alckanal2.kanal_text", "de") % (self.kanalnummer, text)

   def _flachkopf_nr(self):
      """Mac-App 0.9.3: Nummer des Akkus im Kanal (zugeordnet, sonst angezeigt) für das Merkmal Flachkopf.
      0.9.3: number of the battery in the channel (assigned, else displayed) for the flat-top attribute."""
      return getattr(self, "akku_nr", "") or getattr(self, "akku_anzeige", "") or ""

   def _flachkopf_text(self, text):
      """Mac-App 0.9.3: Text um den Flachkopf-Hinweis ergänzen (nur bei markierten Akkus; merkt den Hinweis für
      Kachel/Webseite/App). / 0.9.3: append the flat-top hint (marked batteries only; remembers it for the tile/API)."""
      from . import flachkopf as FK
      self._fk_grundtext= text
      neu= FK.text_mit_hinweis(text, self._flachkopf_nr(), "de")
      self.flachkopf_hinweis= FK.hinweis() if neu != text else ""
      return neu

   def _flachkopf_melden(self, text):
      """Mac-App 0.9.3: Meldung „fehler“ an die üblichen Ziele (meldungen.py), nur bei Flachkopf-Akkus.
      0.9.3: notification "fehler" to the usual targets, flat-top batteries only."""
      if not getattr(self, "flachkopf_hinweis", ""):
         return
      from . import flachkopf as FK
      FK.melden(text, self._flachkopf_nr(), "g%d" % int(getattr(self.alc7t, "nr", 1) or 1), self.kanalnummer)

   def _messpunkt_gueltig(self):
      """Mac-App 0.9.2: zählt der aktuelle Meßpunkt für Umax/Umin/Delta-Peak? Nein bei Leerlauf (Strom unter der
      Schwelle aus kurvenachse.py) und bei einer Leerlauf-/Abklemmspitze (über Ruhespannung-Höchstwert je Zelle
      × U_SPITZE_FAKTOR). Die Meßdatei bekommt trotzdem jeden Rohwert.
      0.9.2: does the current point count for Umax/Umin/delta peak? Not at no-load (current below the kurvenachse.py
      threshold) nor for a no-load/disconnect spike. The measurement file still gets every raw value."""
      from . import kurvenachse as KA
      if self.IRichtg == STRR_LADEN:
         inenn= self.ILad
      elif self.IRichtg == STRR_ENTLADEN:
         inenn= self.IEntl
      else:
         inenn= max(self.ILad or 0.0, self.IEntl or 0.0)
      if abs(self.IMess) < KA.schwelle((), inenn):
         return False
      zellen= max(int(self.AnzZellen or 0), 1)
      grenze= dict_akku_uzelle_max.get(self.AKTyp, 4.5) * U_SPITZE_FAKTOR * zellen
      return self.UMess <= grenze

   def _start_offen_pruefen(self):
      """Mac-App 0.9.2 (Messung, Gerätethread): ein vom Programm gestarteter Vorgang hat noch keine Aufzeichnung.
      Meldet das Gerät dabei „aktiv, kein Akku“ (so am 27.12.2026 am ALC 7000: 0,09 V, 0 mA), wird das sofort
      gemeldet; wird der Kanal inaktiv, bekommt der Logbuch-Start ein Ende – kein Start bleibt offen.
      0.9.2 (measuring, device thread): a run started by the app has no recording yet. If the device reports
      "active, no battery" this is reported at once; if the channel goes inactive the log start gets an end entry."""
      so= getattr(self, "_start_offen", None)
      if not so:
         return
      from .kachel import zahl, mitteilung
      from .akkudb import ereignis
      prog= _prog_name(self, so.get("progr", self.Progr), T.t("c_kachel.programm", "de"))
      if self.KanStatus == KSTAT_AKTIV and self.AkStatus == AKSTAT_KEIN_AKKU and not so.get("kein_akku"):
         so["kein_akku"]= True
         werte= (prog, zahl(self.UMess), round(self.IMess*1000))
         text= T.t("c_alckanal2.start_kein_akku", "de") % werte
         text= self._flachkopf_text(text)          # Mac-App 0.9.3: nur bei Flachkopf / flat top only
         self.start_abgelehnt= text
         mitteilung(T.t("c_alckanal2.titel_kein_akku", "de") % (self.geraetename, self.kanalnummer),
                    self._wer_text(text, schl="start_kein_akku", werte=werte), "fehler")
         if self.akku_nr:
            ereignis(self.akku_nr, self.schluessel, "warnung", text)
         self._flachkopf_melden(self._wer_text(self._fk_grundtext, True))
      elif self.KanStatus != KSTAT_AKTIV and self.KanStatus != KSTAT_UNKNOWN:
         self._start_offen= None
         if so.get("kein_akku") or self.AkStatus == AKSTAT_KEIN_AKKU:
            schl, werte= "vor_aufzeichnung_kein_akku", (prog, zahl(self.UMess), round(self.IMess*1000))
         else:
            schl, werte= "vor_aufzeichnung_status", (prog, dict_akku_status.get(self.AkStatus, "?"), zahl(self.UMess),
                                                     round(self.IMess*1000))
         text= T.t("c_alckanal2." + schl, "de") % werte
         if self.akku_nr:
            ereignis(self.akku_nr, self.schluessel, "ende", text)
         if not getattr(self, "_selbst_beendet", None):
            mitteilung(T.t("c_alckanal2.titel_beendet", "de") % (self.geraetename, self.kanalnummer),
                       self._wer_text(text, schl=schl, werte=werte), "fehler")

   def _zuordnung_gemerkt(self):
      """Mac-App 0.9.2: in zuordnung_kanalN.json gemerkte Akkunummern (akku_nr, akku_anzeige) als Liste.
      0.9.2: battery numbers remembered in zuordnung_kanalN.json (akku_nr, akku_anzeige) as a list."""
      if getattr(self, "_zuordnung_datei", None) is not None:
         return list(self._zuordnung_datei)        # Stand beim Verbinden / state at connect time
      try:
         with open(self._zuordnung_pfad()) as f:
            d= json.load(f)
         return [d.get("akku_nr") or "", d.get("akku_anzeige") or ""]
      except Exception:
         return []

   def _eindeutiger_akku(self, *kandidaten):
      """Mac-App 0.9.2: die eine Akkunummer, auf die alle Hinweise zeigen – nur wenn sie in der Akku-Datenbank steht,
      nicht ausgemustert ist und keinem anderen Kanal zugeordnet ist; sonst None (dann wird gefragt).
      0.9.2: the one battery number all hints point to – only if it exists in the database, is not retired and is
      not assigned to another channel; else None (then the user is asked)."""
      namen= set()
      for x in kandidaten:
         for y in (x if isinstance(x, (list, tuple)) else [x]):
            if y and str(y).strip():
               namen.add(str(y).strip())
      if len(namen) != 1:
         return None
      nr= namen.pop()
      try:
         from . import akkudb
         a= akkudb.akku(nr)
      except Exception:
         return None
      if a is None or a["ausgemustert"]:
         return None
      nr= a["nummer"]
      ordner= plattform.daten_ordner()
      eigene= (os.path.basename(self._zuordnung_pfad()), os.path.basename(self._laufend_pfad()))
      try:
         dateien= os.listdir(ordner)
      except OSError:
         dateien= []
      for f in dateien:
         if f.endswith(".json") and f.startswith(("zuordnung_kanal", "laufend_kanal")) and f not in eigene:
            try:
               with open(os.path.join(ordner, f)) as fh:
                  if str(json.load(fh).get("akku_nr") or "").strip() == nr:
                     return None
            except Exception:
               continue
      return nr

   def akku_vor_start(self):
      """Mac-App 0.9.2: vor jedem Start über Kachel/Schnittstelle: zugeordneter Akku, sonst der eindeutig zuletzt
      gezeigte (wird dann zugeordnet); "" = keiner – dann darf nicht gestartet werden (0.9.1/0.9.2 liefen so
      Vorgänge ohne Akku, deren Messung nie gespeichert wurde).
      0.9.2: before every start via tile/interface: the assigned battery, else the unambiguously last shown one (then
      assigned); "" = none – then the start must not happen (0.9.1/0.9.2 ran processes without a battery that way)."""
      if self.akku_nr:
         return self.akku_nr
      nr= self._eindeutiger_akku(self.akku_anzeige) if self.akku_anzeige else None
      if not nr:
         return ""
      self.akku_nr= nr; self.akku_anzeige= nr; self.Beschreibung= T.t("c_lotse_quelle.akku_n", "de") % nr
      return nr

   def _still_uebernehmen(self, text, *kandidaten):
      """Mac-App 0.9.2: laufenden Vorgang ohne akku_nr still dem eindeutigen Akku zuordnen (Logbuch „start“ mit
      Vermerk). Liefert True bei Erfolg. / 0.9.2: silently assign a running process without akku_nr to the
      unambiguous battery (log "start" with a note). Returns True on success."""
      nr= self._eindeutiger_akku(*kandidaten)
      if not nr:
         return False
      self.akku_nr= nr; self.akku_anzeige= nr; self.Beschreibung= T.t("c_lotse_quelle.akku_n", "de") % nr
      try:
         from .akkudb import ereignis
         if self.TStart:
            ereignis(nr, self.schluessel, "start", T.t("c_alckanal2.still_uebernommen", "de") % (
               text, nr, self.TStart.strftime("%d.%m. %H:%M")))
         else:
            ereignis(nr, self.schluessel, "start", T.t("c_alckanal2.still_uebernommen_jetzt", "de") % (text, nr))
      except Exception:
         _plog.exception("cls_kanal._still_uebernehmen: Logbucheintrag geht verloren")
      if self.Aufz:
         self._laufend_sichern()
      return True

   def _akku_fragen(self, text):
      """Mac-App 0.9.2 (GUI-Thread): laufender Vorgang ohne zugeordneten Akku („unbekannter Akku“) – zuordnen?
      Vorschlag ist der zuletzt auf diesem Kanal gezeigte Akku. Mit Zuordnung bekommt der Akku Logbuch-Start, Meßdaten
      und am Ende Vorgang und Ende-Eintrag; ohne bleibt nur die Kanal-Meßdatei (später über „Messung zuordnen“).
      0.9.2 (GUI thread): running process without an assigned battery ("unknown battery") – assign? The suggestion is
      the battery last shown on this channel. With an assignment the battery gets start, data, run and end entries."""
      if self.akku_nr or not self.Aufz:
         return
      from .akkudb import ereignis
      vorschlag= self.akku_anzeige
      if not vorschlag:
         self.Beschreibung= T.t("c_alckanal2.unbekannter_akku", "de")
         self.kwidget.refresh()
      # Mac-App 0.9.3 (neunter Windows-Test): Rückfrage in der Sprache der Oberfläche (Katalog [zuordnen])
      # 0.9.3 (ninth Windows test): question in the UI language (catalogue [zuordnen])
      from . import texte as _TXZ
      box= QtWidgets.QMessageBox(self.kwidget.window())
      box.setIcon(QtWidgets.QMessageBox.Question)
      box.setWindowTitle(_TXZ.t("zuordnen.titel", n=self.kanalnummer))
      box.setText(_TXZ.t("zuordnen.text", n=self.kanalnummer, vorgang=_TXZ.uebersetzen(text)))
      ja= box.addButton(_TXZ.t("zuordnen.zuletzt", nr=vorschlag), QtWidgets.QMessageBox.YesRole) if vorschlag else None
      anderer= box.addButton(_TXZ.t("zuordnen.waehlen"), QtWidgets.QMessageBox.ActionRole)
      box.addButton(_TXZ.t("zuordnen.unbekannt"), QtWidgets.QMessageBox.NoRole)
      box.setDefaultButton(ja or anderer)
      box.exec()
      if self.akku_nr or not self.Aufz:
         return            # inzwischen zugeordnet oder beendet / assigned or finished meanwhile
      if ja is not None and box.clickedButton() == ja:
         self.akku_nr= vorschlag; self.akku_anzeige= vorschlag
         self.Beschreibung= T.t("c_lotse_quelle.akku_n", "de") % vorschlag
         ereignis(vorschlag, self.schluessel, "start", T.t("c_alckanal2.zugeordnet_seit", "de") % (
            text, self.TStart.strftime("%d.%m. %H:%M") if self.TStart else "?"))
         self._laufend_sichern()
      elif box.clickedButton() == anderer:
         self.kwidget.akku_zuordnen()
         if self.akku_nr:
            ereignis(self.akku_nr, self.schluessel, "info", text)
      self.kwidget.refresh()

   def abbruch_text(self, kurz=False):
      """Mac-App: verständliche Beschreibung eines Strom-Abbruchs und des Fortschritts bis dahin.
      Readable description of an over-current stop and of the progress so far."""
      from .kachel import zahl
      # DE: Mac-App 0.9.3.1: ganze Sätze als Baustein (KText, str-Wert deutsch wie bisher), Zahlen je Sprache.
      # EN: 0.9.3.1: whole sentences as a building block (KText, German str value as before), numbers per language.
      a= getattr(self, "abbruch_info", None)
      if not a:
         return T.KText("c_alckanal2.strom_zu_hoch")
      laden= a["richtung"] == T.t("c_kachel.ladestrom", "de")
      werte= dict(imess=T.Zahl(a["imess"],3), grenze=T.Zahl(a["grenze"],3), eingestellt=T.Zahl(a["eingestellt"],3),
                  minuten=a["ph_sek"]//60, sekunden="%02d" % (a["ph_sek"]%60))
      if kurz:
         t= T.KText("c_alckanal2.abbruch_kurz_laden" if laden else "c_alckanal2.abbruch_kurz_entladen", **werte)
      else:
         t= T.KText("c_alckanal2.abbruch_lang_laden" if laden else "c_alckanal2.abbruch_lang_entladen",
                    umess=T.Zahl(a["umess"],3), anzahl=a["anzahl"], **werte)
      erledigt= []
      entn= getattr(self, "letzte_entnahme", None) or self.CEntl
      if entn:
         erledigt.append(T.KText("c_alckanal2.bis_entladen", ah=T.Zahl(entn,3)))
      if self.CLad:
         if self.CNenn:
            erledigt.append(T.KText("c_alckanal2.bis_geladen_prozent", ah=T.Zahl(self.CLad,3),
                                    prozent=round(100*self.CLad/self.CNenn)))
         else:
            erledigt.append(T.KText("c_alckanal2.bis_geladen", ah=T.Zahl(self.CLad,3)))
      if self.DeltaTime is not None:
         s= int(self.DeltaTime.total_seconds())
         erledigt.append(T.KText("c_alckanal2.bis_laufzeit", stunden=s//3600, minuten="%02d" % (s%3600//60)))
      if erledigt:
         t= T.KText("c_alckanal2.abbruch_bis_dahin", abbruch=t, bisher=T.KText.verbinden(erledigt, ", "))
      if a.get("am_geraet"):
         t= T.KText("c_alckanal2.abbruch_am_geraet", abbruch=t)
      return t

   def _datei_notiz(self, msg):
      # Mac-App: Kommentar nur in die Meßdatei (nicht ins Logbuch)
      # EN: comment into the measurement file only (not the battery log)
      l=self.logfile
      dt= self.DeltaTime
      if l is None or dt is None:
         return
      try:
         l.write("# %06d %s\n" % (int(dt.total_seconds()), msg))
         l.flush()
      except (EnvironmentError, ValueError) as e:      # Mac-App 0.9.3.1 / 0.9.3.1
         self._datei_fehler(e, "c_alckanal2.logdatei_schreiben")

   def write_log_msg(self,msg):
      # Mac-App: Meldungen auch ins Logbuch des Akkus
      # EN: writes a message to the measurement file and also to the battery log
      if self.akku_nr and not msg.startswith("Umgeschaltet"):
         from .akkudb import ereignis
         ereignis(self.akku_nr, self.schluessel,
                  "warnung" if ("überschritten" in msg or "Abbruch" in msg or "zu groß" in msg) else "info", msg)
      # Mac-App 0.9.3.1 (dritter Windows-Test): lokale Referenz, ohne offene Datei nur Logbuch; Dateifehler vermerken
      # statt werfen / local reference, without an open file only the log book; note file errors instead of raising
      l=self.logfile
      dt= self.DeltaTime
      if l is None or dt is None:
         return
      try:
         l.write("# %06d %s\n" % (int(dt.total_seconds()), msg))
         l.flush()
      except (EnvironmentError, ValueError) as e:
         self._datei_fehler(e, "c_alckanal2.logdatei_schreiben")

   def _datei_fehler(self, e, schluessel):
      """DE: Mac-App 0.9.3.1 (dritter Windows-Test): Fehler an der Meßdatei – Datei schließen, logfile=None, Grund
      merken. Die Aufzeichnung (Aufz, Meßwerte im Speicher, Grenzen, Ende-Erkennung) läuft weiter; _datei_neu_versuchen
      öffnet die Datei später wieder. Gemeldet wird nur der Übergang „in Ordnung → gestört“ (einmal, über messung()).
      EN: 0.9.3.1 (third Windows test): error with the measurement file – close it, logfile=None, remember the reason.
      Recording (Aufz, readings in memory, limits, end detection) continues; _datei_neu_versuchen reopens the file
      later. Only the transition "fine → disturbed" is reported (once, via messung())."""
      l= self.logfile
      self.logfile= None
      if l is not None:
         try:
            l.close()
         except Exception:
            pass
      grund= getattr(e, "strerror", None) or str(e)
      erstmals= getattr(self, "_datei_gestoert", None) is None
      self._datei_gestoert= grund
      self._datei_versuch= time.monotonic()
      _plog.warning("Kanal %s: Meßdatei %s – %s (%s)", getattr(self, "kanalnummer", "?"), self.logfilename,
                    T.t(schluessel, "de"), grund)
      if erstmals and getattr(self, "_datei_meldung", None) is None:
         self._datei_meldung= KanalDateiError(T.t(schluessel, "de"), grund)

   def _datei_meldung_abgeben(self):
      """Mac-App 0.9.3.1: Dateifehler aus einem Auftrag (außerhalb von messung()) in der Statuszeile melden.
      0.9.3.1: report a file error from a job (outside messung()) in the status line."""
      m= getattr(self, "_datei_meldung", None)
      self._datei_meldung= None
      if m is None:
         return
      try:
         grund= "%s: %s" % (m.msg, m.add_msg) if str(m.add_msg or "").strip() else str(m.msg)
         self.ui.emit_message(T.t("c_alcthread.dateifehler_kanal", kanal=T.t("c_akkudb.kanal_n", n=self.kanalnummer),
                                  grund=T.uebersetzen(grund)))
      except Exception:
         _plog.debug("cls_kanal._datei_meldung_abgeben: Statuszeile", exc_info=True)

   def _datei_neu_versuchen(self, sofort=False):
      """DE: Mac-App 0.9.3.1 (dritter Windows-Test): laufende Aufzeichnung ohne offene Meßdatei → höchstens alle
      DATEI_NEUVERSUCH_S Sekunden (sofort=True: jetzt) wieder öffnen; die fehlenden Meßwerte kommen aus dem Speicher.
      Scheitert es, still weiter im Speicher (schon gemeldet). True, wenn die Datei offen ist.
      EN: 0.9.3.1 (third Windows test): running recording without an open file → reopen at most every
      DATEI_NEUVERSUCH_S seconds (sofort=True: now); missing readings come from memory. On failure keep measuring in
      memory quietly (already reported). True if the file is open."""
      if self.logfile is not None:
         return True
      if not self.Aufz:
         return False
      if not sofort and time.monotonic() - getattr(self, "_datei_versuch", 0.0) < self.DATEI_NEUVERSUCH_S:
         return False
      self._datei_versuch= time.monotonic()
      try:
         self._datei_wiederaufnehmen()
      except (EnvironmentError, ValueError) as e:
         if getattr(self, "_datei_gestoert", None) is None:
            self._datei_fehler(e, "c_alckanal2.logdatei_oeffnen")
         else:
            _plog.info("Kanal %s: Meßdatei weiter gestört / still disturbed: %s", self.kanalnummer, e)
         return False
      war= getattr(self, "_datei_gestoert", None)
      self._datei_gestoert= None
      _plog.warning("Kanal %s: Meßdatei wieder in Ordnung / measurement file fine again (vorher / before: %s)",
                    self.kanalnummer, war)
      try:
         self.ui.emit_message(T.t("c_alcthread.datei_wieder_kanal", kanal=T.t("c_akkudb.kanal_n", n=self.kanalnummer)))
      except Exception:
         _plog.debug("cls_kanal._datei_neu_versuchen: Statuszeile", exc_info=True)
      return True

   def _datei_wiederaufnehmen(self):
      """Meßdatei nach einem Fehler wieder öffnen: die eigene Datei dieses Laufs anhängend, sonst neu (open_log), und
      alle noch nicht sicher geschriebenen Meßwerte aus dem Speicher nachtragen. Wirft EnvironmentError.
      Reopens the file after an error: this run's own file in append mode, else a new one (open_log), and writes all
      readings not yet safely written from memory. Raises EnvironmentError."""
      if getattr(self, "_datei_eigen", False) and os.path.isfile(self.logfilename):
         l= open(self.logfilename, "a")
      else:
         self.open_log()
         l= self.logfile
         self.logfile= None
      try:
         ab= min(getattr(self, "_datei_n", 0), len(self.messwerte))
         fehlend= self.messwerte[ab:]
         dt= self.DeltaTime
         l.write("# %06d %s\n" % (int(dt.total_seconds()) if dt is not None else 0,
                                   T.t("c_alckanal2.datei_wieder", "de") % len(fehlend)))
         for z in fehlend:
            l.write("  %06d        %2.3f      %1.3f\n" % (int(z[0]), float(z[1]), float(z[2])))
         l.flush()
      except (EnvironmentError, ValueError):
         try:
            l.close()
         except Exception:
            pass
         raise
      self.logfile= l
      self._datei_eigen= True
      self._datei_n= len(self.messwerte)
#
#  Log Datei schließen, Trailer schreiben ---
#  Fehlerbehandlung in Methode messung
#
   def close_log(self):
      """Meßdatei mit Abschluß schließen, Vorgang in Akku-DB vermerken, Mitteilung, Pflege/LSD weiterschalten.
      Closes the measurement file with a trailer, records the run in the battery DB, notifies, advances care/LSD."""
      # DE: Mac-App 0.9.3.1 (dritter Windows-Test): auch bei gestörter Meßdatei (logfile None) wird der Vorgang
      #     gespeichert – vorher endete close_log dann stumm, und der Lauf fehlte ganz. Ein letzter Versuch, die Datei
      #     wieder zu öffnen (fehlende Meßwerte aus dem Speicher); ein Dateifehler beim Abschluß wird vermerkt, der
      #     Vorgang trotzdem gespeichert. Ohne eigene Datei dieses Laufs wird keine fremde (ältere) Datei archiviert.
      # EN: 0.9.3.1 (third Windows test): the run is stored even with a disturbed file (logfile None) – before,
      #     close_log then ended silently and the run was missing entirely. One last attempt to reopen the file (missing
      #     readings from memory); a file error while closing is noted, the run is stored anyway. Without this run's own
      #     file no foreign (older) file is archived.
      if self.logfile is None and not self.Aufz:
         return
      if self.logfile is None:
         self._datei_neu_versuchen(sofort=True)
      if self.CGrFlag:
         self.write_log_msg(T.t("c_alckanal2.log_abbruch_kapazitaet", "de") % self.CLadGr)
      elif self.IGrFlag:
         self.write_log_msg(T.t("c_alckanal2.log_abbruch_app", "de") % self.abbruch_text())
      else:
         l= self.logfile
         if l is not None:
            try:
               l.write("#\n")
               l.write("# Programmende\n")
               l.write("# Zuletzt geladen:     %6.3f Ah\n" % self.CLad)
               l.write("# Zuletzt entladen:    %6.3f Ah\n" % self.CEntl)
               l.write("# Maximalspannung:     %6.3f V \n" % self.UMax)
               l.write("# Minimalspannung:     %6.3f V \n" % self.UMin)
               l.write("# Delta-Peak Spannung: %6.3f V \n" % self.DP)
               l.flush()
            except (EnvironmentError, ValueError) as e:
               self._datei_fehler(e, "c_alckanal2.logdatei_abschliessen")
      l= self.logfile
      self.logfile= None
      if l is not None:
         try:
            l.close()
         except (EnvironmentError, ValueError) as e:
            self._datei_fehler(e, "c_alckanal2.logdatei_abschliessen")
      self.von_app= False
      self._laufend_entfernen()
      # Mac-App: Vorgang in der Akku-Datenbank vermerken
      lsd_nr= self.akku_nr if (self.Aufz and self.akku_nr) else ""   # vorgang_speichern leert akku_nr
      # Mac-App 0.9.3 (achter Windows-Test): Endursache an einer Stelle bestimmen – „von Hand beendet“ nur nach
      # eigenem Stopp (do_stop: Fenster, Webseite, API, Lotse, Pflege), sonst „vom Gerät beendet“; für Datenbank,
      # Pflegekette, Mitteilung und die Kachel (dauerhaft gemerkt, übersteht Neustarts)
      # 0.9.3 (eighth Windows test): determine the end cause in one place – "stopped by hand" only after an own stop
      # (do_stop), otherwise "ended by the device"; for database, care chain, notification and the tile (persistent)
      ergebnis= None
      if self.Aufz:
         from . import letztes_ergebnis as _LE
         um= getattr(self, "_umgestellt", None)
         ergebnis= _LE.ende_ergebnis(self.KanStatus, self.AkStatus, getattr(self, "_eigener_stopp", False),
                                     self.CGrFlag, self.IGrFlag, (self.abbruch_info or {}).get("richtung"),
                                     _prog_name(self, um) if um is not None else None)
         self._eigener_stopp= False
         try:
            _LE.merken(self._le_schluessel(), ergebnis, self.akku_anzeige or self.akku_nr)
         except Exception:
            _plog.debug("cls_kanal.close_log: letztes Ergebnis (Zusatzanzeige)", exc_info=True)
      if self.Aufz and self.akku_nr:
         self._phase_abschluss(self.IRichtg)
         self._letztes_ergebnis= ergebnis
         from .akkudb import vorgang_speichern
         vorgang_speichern(self, ergebnis)
      # Mac-App: Mitteilung bei Programmende
      if self.Aufz:
         from .kachel import mitteilung, zahl
         if self.CGrFlag or self.IGrFlag:
            grund= (T.t("c_alckanal2.kapazitaet_ueberschritten", "de") % zahl(self.CLadGr,3)) if self.CGrFlag \
               else self.abbruch_text(kurz=True)
            if self.akku_anzeige:
               text= T.t("c_alckanal2.abbruch_akku", "de") % (self.akku_anzeige, self.kanalnummer, grund)
            else:
               text= T.t("c_alckanal2.abbruch_kanal", "de") % (self.kanalnummer, self.kanalnummer, grund)
            mitteilung(T.t("c_alckanal2.titel_warnung", "de") % self.geraetename, text, "fehler")
         else:
            werte= (ergebnis or dict_akku_status.get(self.AkStatus, T.t("c_alckanal2.beendet", "de")), zahl(self.CLad,2),
                    zahl(self.letzte_entnahme or self.CEntl,2))
            if self.akku_anzeige:
               text= T.t("c_alckanal2.fertig_akku", "de") % ((self.akku_anzeige,) + werte)
            else:
               text= T.t("c_alckanal2.fertig_kanal", "de") % ((self.kanalnummer,) + werte)
            mitteilung(T.t("c_alckanal2.titel_fertig", "de") % (self.geraetename, self.kanalnummer), text, "fertig")
      # Mac-App: Pflegekette weiterschalten
      # Mac-App 0.9.3.1 (dritter Windows-Test): nicht, wenn die Pflege selbst den Kanal für ihren (neuen) Schritt
      #   gestoppt hat – sonst brach „von Hand beendet“ die eben begonnene Kette ab
      # 0.9.3.1 (third Windows test): not when the care chain itself stopped the channel for its (new) step –
      #   otherwise "stopped by hand" aborted the chain just begun
      pflege_stopp= getattr(self, "_pflege_stopp", False)
      self._pflege_stopp= False
      if self.Aufz and not pflege_stopp:
         erg= getattr(self, "_letztes_ergebnis", None) or ergebnis or T.t("c_alckanal2.beendet", "de")
         self._letztes_ergebnis= None
         from . import pflege
         ui_call(lambda: pflege.schritt_fertig(self, erg))
      # Mac-App: LSD-Prüfung weiterschalten (Referenz gemessen / Restkapazität gemessen)
      if lsd_nr:
         from . import lsd
         ui_call(lambda: lsd.vorgang_fertig(lsd_nr, getattr(self, "_letztes_ergebnis", None)))
#  Mac-App: alle Gerätezugriffe laufen als Auftrag im Hintergrund-Thread ---
   def _vorgemerkten_stopp_ausfuehren(self):
      """Mac-App 0.9.3.1 (vierter Windows-Test): ein während eines Auftrags (z. B. Start) über die Schnittstelle
      gewünschter Stopp wird direkt danach ausgeführt – Stoppen ist immer sicher, auch wenn der Start scheiterte.
      0.9.3.1 (fourth Windows test): a stop requested via the interface during a job (e.g. start) runs right after it –
      stopping is always safe, even if the start failed."""
      if getattr(self, "_stopp_vorgemerkt", False):
         self._stopp_vorgemerkt= False
         try:
            self.do_stop()
         except Exception:
            _plog.exception("cls_kanal: vorgemerkter Stopp Kanal %s", self.kanalnummer)

   def _auftrag(self, text, arbeit, fertig=None, fehlertext=None):
      """Führt arbeit() als Auftrag im Gerätethread aus; Ergebnis/Fehler zurück im GUI-Thread.
      Runs arbeit() as a job in the device thread; result/error handled back in the GUI thread."""
      if fehlertext is None:
         fehlertext= T.t("c_alckanal2.fehler", "de")
      t= self.alc7t.commthread
      if t is None or self.alc7t.status != STAT_ENABLED:
         QtWidgets.QMessageBox.critical(self.ui, T.t("c_alckanal2.fehler"),
                                        T.t("c_alckanal2.keine_verbindung") % self.geraetename)
         return False
      if self.busy:
         QtWidgets.QMessageBox.information(self.ui, T.t("c_alckanal2.bitte_warten"),
                                           T.t("c_alckanal2.noch_beschaeftigt") % self.kanalnummer)
         return False
      self.busy= True
      self._config_menu()
      self.kwidget_busy(text)
      def job():
         """Läuft im Gerätethread und ruft arbeit() auf. / runs in the device thread and calls arbeit()."""
         try:
            ergebnis= arbeit()
         except Exception as e:
            msg= getattr(e,'value',None) or (getattr(e,'msg','')+': '+str(getattr(e,'add_msg','')))
            def f():
               """Fehler im GUI-Thread melden und Sperre lösen. / reports the error in the GUI thread and unlocks the channel."""
               self.busy= False
               self.kwidget_busy(None)
               self._config_menu()
               self._vorgemerkten_stopp_ausfuehren()
               from .kachel import mitteilung
               mitteilung(T.t("c_alckanal2.titel_fehler", "de") % (self.geraetename, self.kanalnummer),
                          T.KText.verbinden([T.Wort(fehlertext), T.Wort(str(msg))], ": "), "fehler")
               QtWidgets.QMessageBox.critical(self.ui, T.t("c_alckanal2.fehler"), T.t("c_alckanal2.fehler_kanal") % (
                  T.uebersetzen(fehlertext), self.kanalnummer, T.uebersetzen(msg)))
               if fertig: fertig(False)
            ui_call(f)
            return
         def f():
            """Erfolg im GUI-Thread abschließen und Sperre lösen. / finishes a success in the GUI thread and unlocks the channel."""
            self.busy= False
            self.kwidget_busy(None)
            self.show_conf()
            self._config_menu()
            # Mac-App 0.9.3.1 (fünfter Windows-Test): bei vorgemerktem Stopp zuerst stoppen und der Kette (Lotse:
            # programmieren → Programm → Start) „nicht weiter“ melden – sonst begann fertig(True) schon den nächsten
            # Auftrag und der Stopp wurde auf dem wieder belegten Kanal abgewiesen.
            # 0.9.3.1 (fifth Windows test): with a queued stop, stop first and tell the chain "do not continue" –
            # otherwise fertig(True) already began the next job and the stop was refused on the busy channel.
            if getattr(self, "_stopp_vorgemerkt", False):
               self._vorgemerkten_stopp_ausfuehren()
               if fertig: fertig(False)
               return
            if fertig: fertig(True)
         ui_call(f)
      t.auftrag(job, text)
      return True

   @property
   def geraetename(self):
      # Mac-App 0.9.2: eigener Name (kurz), sonst wie bisher / own name (short), otherwise as before
      return getattr(self.alc7t, "anzeige_kurz", "") or getattr(self.alc7t, "name", "ALC 7000")

   def kwidget_busy(self, text):
      """Statusmeldung zeigen und Kachel auffrischen. / shows a status message and refreshes the tile."""
      if text:
         self.ui.emit_message(text)
      if hasattr(self,'kwidget'): self.kwidget.refresh()

   def _warte_auf(self, lesen, soll):
      """Liest bis zu 30-mal zurück, bis das Gerät den Sollwert bestätigt (Takt = Antwortzeit der Schnittstelle).
      Reads back up to 30 times until the device confirms the value (pace = interface response time)."""
      # Mac-App 0.9.2: zwischen den Versuchen kurz warten (0,1 s) und höchstens 15 s insgesamt – bei schnell
      # antwortenden Schnittstellen (USB, Emulator) war die Rückleseschleife sonst nach Sekundenbruchteilen durch.
      # Mac app 0.9.2: wait briefly between attempts (0.1 s), at most 15 s in total – with fast interfaces (USB,
      # emulator) the read-back loop was otherwise over within a fraction of a second.
      ende= time.monotonic() + 15
      for i in range(30):
         if lesen(self.kanalnummer) == soll:
            return
         if time.monotonic() >= ende:
            break
         time.sleep(0.1)
      raise Rs232Error(T.t("c_alckanal2.nicht_bestaetigt", "de"))

#  Neue Konfiguration für Kanal einstellen ---
   def kanal_programmieren(self, config, fertig=None):
      """Schreibt Akkutyp, Zellen, Kapazität, Ströme (und Zusatzwerte) in den Kanal; setzt Programm „Laden“.
      Writes battery type, cells, capacity, currents (and extra values) to the channel; sets program "Laden"."""
      # DE: Mac-App 0.9.3.1 (dritter Windows-Test): offene Aufzeichnung abschließen und Zurücksetzen erst im Auftrag
      #     (Gerätefaden, zwischen zwei Abfragen) – nie im Bedienfaden mitten in messung().
      # EN: 0.9.3.1 (third Windows test): close an open recording and reset only inside the job (device thread, between
      #     two polls) – never in the GUI thread in the middle of messung().
      co= self.alc7t.commobject
      def arbeit():
         """Schreibt alle Werte in das Gerät (Gerätethread). / writes all values to the device (device thread)."""
         self._vorige_aufzeichnung_abschliessen()
         self.reset_vars()
         # Mac-App 3.2.1: Formierstrom und Pause für die Laufzeitschätzung merken / remember for the runtime estimate
         self.IForm= config.get('IForm') or None
         self.PauseMin= config.get('Pause')
         self.Progr= PROG_LADEN
         self.KanStatus=KSTAT_INAKTIV
         co.write_AKTyp(self.kanalnummer,config['AKTyp'])
         co.write_AnzZellen(self.kanalnummer,config['AnzZellen'])
         co.write_CNenn(self.kanalnummer,config['CNenn'])
         co.write_ILad(self.kanalnummer,config['ILad'])
         co.write_IEntl(self.kanalnummer,config['IEntl'])
         if hasattr(co, "write_Zusatz") and ('IForm' in config or 'Pause' in config or 'Vollfaktor' in config
                                             or 'Aktivator' in config or 'Fuehler' in config):
            # Mac-App 3.0: ALC 8xxx – Formierstrom, Pause, Vollfaktor, Aktivator / additional values
            co.write_Zusatz(self.kanalnummer, iform=config.get('IForm') or None,
                            pause=(config['Pause']*60 if 'Pause' in config else None),
                            vollfaktor=config.get('Vollfaktor'), aktivator=config.get('Aktivator'),
                            **({'fuehler': config.get('Fuehler')} if 'Fuehler' in config else {}))
         co.write_Progr(self.kanalnummer,PROG_LADEN)
         self._warte_auf(co.read_Progr, PROG_LADEN)
         self.readconfig() # throws KanalError
         self._spannung_auffrischen(co)
         self.von_app= True
         self._korrektur_melden()
      return self._auftrag(T.t("c_alckanal2.programmiere", "de") % self.kanalnummer, arbeit, fertig,
                           T.t("c_alckanal2.konfiguration_einstellen_fehler", "de"))

   def _korrektur_melden(self):
      """Mac-App 3.0: vom Gerät korrigierte Werte anzeigen (ALC 8xxx meldet sie im Echo des P-Befehls).
      Shows values corrected by the device (the ALC 8xxx reports them in the echo of the P command)."""
      try:
         t= self.alc7t.commobject.korrektur_text(self.kanalnummer)
      except Exception:
         _plog.debug("cls_kanal._korrektur_melden: Korrekturtext optional", exc_info=True)
         t= ""
      if t:
         ui_call(lambda: QtWidgets.QMessageBox.warning(self.ui, T.t("c_alckanal2.geraet_kanal") % (
            self.geraetename, self.kanalnummer), t))

   def _vorlagen_menue(self):
      """Füllt das Untermenü mit Akkutyp-Vorlagen (nur passende Chemie wählbar).
      Fills the submenu with battery type templates (only supported chemistries selectable)."""
      m= self.menuVorlagen
      m.clear()
      try:
         from . import akkudb
         vs= akkudb.vorlagen()
      except Exception:
         vs= []
      info= getattr(self.alc7t, "info", None)
      if not vs:
         a= m.addAction(T.t("c_alckanal2.keine_akkutypen")); a.setEnabled(False); return
      frei= self.status == STAT_ENABLED and self.KanStatus != KSTAT_AKTIV and not self.busy
      for v in vs:
         a= m.addAction("%s – %d × %s, %s Ah" % (v["name"], v["zellen"], dict_akku_typ.get(v["akkutyp"], "?"), T.Zahl(v["cnenn"], 3).text(T.sprache())))
         a.setMenuRole(QtGui.QAction.NoRole)
         geht= info is None or v["akkutyp"] in info.akkutypen
         a.setEnabled(frei and geht)
         if not geht:
            a.setToolTip(T.t("c_alckanal2.chemie_nicht") % self.geraetename)
         a.triggered.connect(lambda chk=False, vid=v["id"]: self.vorlage_anwenden(vid))

   def vorlage_anwenden(self, vorlage_id, fertig=None):
      """Akkutyp-Vorlage auf den Kanal legen: Typ, Zellen, Kapazität und die für Kanal und Profil
      empfohlenen Ströme (empfehlung.py) programmieren. Startet nicht.
      Apply a battery type template: program type, cells, capacity and recommended currents. Does not start."""
      from . import akkudb, empfehlung as EMP
      v= next((x for x in akkudb.vorlagen() if x["id"] == vorlage_id), None)
      if v is None:
         return False
      try:
         alc= akkudb._ALC[0]
      except (ImportError, IndexError, AttributeError):
         _plog.debug("cls_kanal.vorlage_anwenden", exc_info=True)
         alc= None
      e= EMP.empfehlen(v, self.schluessel, alc)
      config= dict(AKTyp=v["akkutyp"], AnzZellen=v["zellen"], CNenn=v["cnenn"], ILad=e["ilad"], IEntl=e["ientl"],
                   Beschreibung=v["name"])
      self.Beschreibung= v["name"]
      return self.kanal_programmieren(config, fertig)

   def _entnahme_pruefen(self):
      """DE: Mac-App 0.9.3.1: Akku-Entnahme an einem inaktiven Kanal über die Spannung erkennen. Manche Geräte (ALC
      7000) melden nach dem Ende weiter „voll“/„leer“, auch ohne Akku. Fällt die Spannung unter ENTNAHME_U, ist der
      Akku draußen: Zustand „kein Akku“, gemerktes Ergebnis und nur angezeigter (nicht zugeordneter) Akku vergessen.
      Steigt sie danach wieder, steckt ein neuer Akku: Zustand „angeschlossen“ statt des alten „voll“. Ein aktiver
      Kanal setzt das zurück. Im Meßfaden, liest nichts zusätzlich vom Gerät.
      EN: 0.9.3.1: detect battery removal on an inactive channel by its voltage. Some devices (ALC 7000) keep
      reporting "full"/"empty" after the end, even without a battery. If the voltage drops below ENTNAHME_U the
      battery is out: state "no battery", forget the remembered result and the merely shown (unassigned) battery.
      If it rises again a new battery is inserted: state "connected" instead of the old "full". An active channel
      resets this. In the measuring thread, reads nothing extra from the device."""
      if self.KanStatus == KSTAT_AKTIV:
         self._entnommen= False
         return
      if self.UMess < ENTNAHME_U and not getattr(self, "_entnommen", False):
         self._entnommen= True
         if not self.akku_nr and self.akku_anzeige:
            self.akku_anzeige= ""; self.Beschreibung= ""
         self.entnahme_quittiert= False
      if getattr(self, "_entnommen", False) and self.AkStatus in (AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
         self.AkStatus= AKSTAT_KEIN_AKKU if self.UMess < ENTNAHME_U else AKSTAT_AKKU_ANG
      if getattr(self, "_entnommen", False):
         try:
            from . import letztes_ergebnis as _LE
            _LE.pruefen(self._le_schluessel(), self.KanStatus, AKSTAT_KEIN_AKKU)
         except Exception:
            _plog.debug("cls_kanal._entnahme_pruefen: Entnahme-Hinweis", exc_info=True)

   def _spannung_auffrischen(self, co):
      """Mac-App 0.8.9: reset_vars() setzt UMess auf 0; ohne frischen Meßwert prüfte do_start() die Akkuspannung nur,
      wenn zufällig schon eine Abfrage dazwischenlag (Wettlauf – „Akkuspannung zu hoch“ mal ja, mal nein). Darum nach
      dem Programmieren die Spannung gleich neu lesen (im Arbeitsfaden, Fehler hier sind unkritisch).
      0.8.9: reset_vars() zeroes UMess; without a fresh reading do_start() only checked the battery voltage when a poll
      happened to come in between (race – "voltage too high" sometimes yes, sometimes no). So read the voltage right
      after programming (worker thread; errors here are not critical)."""
      try:
         self.UMess= co.read_Mess(self.kanalnummer)[0] / 1000
      except Exception:
         _plog.debug("cls_kanal._spannung_auffrischen: Spannung nachlesen (serielle Zugriffe:", exc_info=True)

#  Kanal konfigurieren
   def do_config_kanal(self):
      dummy= cls_KanalConfigWindow.getKanalConfig(self)

#  Neues Programm für eine Kanal einstellen, Kanal bleibt inaktiv ---
   def do_config_program(self,programm, fertig=None):
      """Programm im Gerät einstellen, Kanal bleibt inaktiv. / sets the program on the device; channel stays inactive."""
      # DE: Mac-App 0.9.3.1 (dritter Windows-Test): offene Aufzeichnung abschließen und Zurücksetzen erst im Auftrag
      #     (Gerätefaden, zwischen zwei Abfragen) – nie im Bedienfaden mitten in messung().
      # EN: 0.9.3.1 (third Windows test): close an open recording and reset only inside the job (device thread, between
      #     two polls) – never in the GUI thread in the middle of messung().
      co= self.alc7t.commobject
      akku_befehl= self._akku_beim_befehl()
      def arbeit():
         """Programm schreiben und Bestätigung abwarten. / write program and wait for confirmation."""
         self._vorige_aufzeichnung_abschliessen(akku_befehl)
         self.reset_vars()
         co.write_Progr(self.kanalnummer,programm)
         self._warte_auf(co.read_Progr, programm)
         self.Progr=programm
         self._spannung_auffrischen(co)
         self.von_app= True
         self._korrektur_melden()
      def danach(ok):
         """Nach dem Auftrag (GUI-Thread). / after the job (GUI thread)."""
         # Mac-App 0.5.1: ein eingestelltes Programm ersetzt eine offene Auswahl in der Kachel
         # a program set on the device replaces an open choice in the tile
         if ok and hasattr(self, "kwidget") and hasattr(self.kwidget, "wahl_offen") and self.kwidget.wahl_offen() \
               and self.kwidget._wahl == programm:
            self.kwidget.wahl_verwerfen()
         if fertig: fertig(ok)
      return self._auftrag(T.t("c_alckanal2.stelle_programm", "de") % self.kanalnummer, arbeit, danach,
                           T.t("c_alckanal2.programm_einstellen_fehler", "de"))

# Eingestelltes Programm des Kanals starten
   def do_start(self, fertig=None, soll_progr=None):
#     Plausibilitätsprüfungen  vor Programmstart durchführen
#     Mac-App 3.0: Prüfung je Gerät im Treiber (ALC 7000: unverändert aus pyalc7t)
#     check per device in the driver (ALC 7000: unchanged from pyalc7t)
      # DE: Mac-App 0.9.2: Schreibsperre ZUERST prüfen – sonst käme erst die Rückfrage „Jetzt programmieren und
      #     starten?“ und danach die Ablehnung (Windows-Test, Befund N10).
      # EN: Mac app 0.9.2: check the write lock FIRST – otherwise the question "program and start now?" would come
      #     first and the refusal only afterwards (Windows test, finding N10).
      sperre= self._schreibsperre_grund()
      if sperre:
         from . import texte as _T
         QtWidgets.QMessageBox.critical(self.ui, _T.t("c_alckanal2.fehler"), _T.t("c_alckanal2.fehler_kanal") % (
            _T.t("c_alckanal2.programm_starten_fehler"), self.kanalnummer, _T.uebersetzen(sperre)))
         if fertig: fertig(False)
         return False
      meldungen= self.alc7t.commobject.start_pruefen(self)
      if not meldungen == "" :
         mb = cls_AlcMessageBox()
         mb.setText(T.t("c_alckanal2.pruefung_fehler"))
         mb.setDetailedText(meldungen)
         mb.exec()
         if fertig: fertig(False)
         return False
      if not self._sammel_rueckfrage(True):
         if fertig: fertig(False)
         return False
      if not self._erststart_rueckfrage():
         if fertig: fertig(False)
         return False
      # DE: Mac-App 0.9.3.1 (dritter Windows-Test): offene Aufzeichnung abschließen und Zurücksetzen erst im Auftrag
      #     (Gerätefaden, zwischen zwei Abfragen) – nie im Bedienfaden mitten in messung().
      # EN: 0.9.3.1 (third Windows test): close an open recording and reset only inside the job (device thread, between
      #     two polls) – never in the GUI thread in the middle of messung().
      co= self.alc7t.commobject
      akku_befehl= self._akku_beim_befehl()
      # Mac-App 0.5.1: Sicherheitsnetz – das Gewollte merken, vor dem Start das Geräteprogramm prüfen und nach dem
      # Start alle Einstellungen vom Gerät zurücklesen und vergleichen
      # safety net: remember what is wanted, check the device program before start, read back and compare after
      soll= dict(Progr=self.Progr if soll_progr is None else soll_progr, AKTyp=self.AKTyp, AnzZellen=self.AnzZellen,
                 CNenn=self.CNenn, ILad=self.ILad, IEntl=self.IEntl)
      self._start_abweichung= []
      def arbeit():
         """Programm prüfen, Kanal aktivieren, Einstellungen zurücklesen und vergleichen.
         Checks the program, activates the channel, reads back and compares settings."""
         self._vorige_aufzeichnung_abschliessen(akku_befehl)
         self.reset_vars()
         vorher= co.read_Progr(self.kanalnummer)
         if vorher != soll["Progr"]:
            self.Progr= vorher
            raise Rs232Error(T.t("c_alckanal2.programm_abweichend", "de") % (
               _prog_name(self, vorher), _prog_name(self, soll["Progr"])))
         co.write_KanAktivieren(self.kanalnummer,1)
         self._warte_auf(co.read_KanStatus, 1)
         self.KanStatus=1
         # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.): die App hat gestartet – auch ohne vorheriges Programmieren (gleiches
         #     Programm, Start nach dem Beenden des Endstufen-Partners). Vorher blieb von_app nach dem letzten Ende
         #     False → die Kachel meldete „am Gerät gestartet – Einstellungen vom Gerät gelesen“.
         # EN: 0.9.3.1 (device test): the app started it – also without programming first (same program, start after
         #     ending the output-stage partner). Before, von_app stayed False after the last end → the tile said
         #     "started on the device – settings read from the device".
         self.von_app= True
         # Mac-App 0.9.2: Start merken, bis eine Aufzeichnung beginnt oder der Kanal wieder inaktiv ist
         # 0.9.2: remember the start until a recording begins or the channel is inactive again
         self._start_offen= dict(zeit=datetime.datetime.now(), progr=soll["Progr"])
         self.start_abgelehnt= ""
         self.flachkopf_hinweis= ""            # Mac-App 0.9.3 / 0.9.3
         try:
            self.readconfig()
         except KanalError as e:
            self._start_abweichung= [T.t("c_alckanal2.zuruecklesen_fehler", "de") % getattr(e, "add_msg", e)]
            return
         self._start_abweichung= start_vergleich(soll, self)
      def danach(ok):
         """Meldet die Abweichungen (GUI-Thread). / reports mismatches to the user (GUI thread)."""
         if ok and self._start_abweichung:
            self._abweichung_melden(list(self._start_abweichung))
         if fertig: fertig(ok)
      return self._auftrag(T.t("c_alckanal2.starte", "de") % self.kanalnummer, arbeit, danach,
                           T.t("c_alckanal2.programm_starten_fehler", "de"))

   def _schreibsperre_grund(self):
      """Mac-App 0.9.2: "" = Schreiben erlaubt; sonst der Sperrtext (ungeprüfter Treiber ohne Freigabe für dieses
      Gerät). / Mac app 0.9.2: "" = writing allowed; otherwise the lock text (unverified driver without unlock)."""
      co= self.alc7t.commobject
      b= getattr(co, "b", None)
      if b is None or not getattr(b, "ungeprueft", False):
         return ""
      from . import sammlungen
      sn= getattr(co, "seriennummer", "") or ""
      if sammlungen.schreiben_freigegeben(b, sn):
         return ""
      return sammlungen.sperrtext(b, sn)

   def _erststart_rueckfrage(self):
      """Mac-App 0.9.2: Vor dem ERSTEN Start mit einem nicht am echten Gerät erprobten Treiber an diesem Gerät die
         Werte (Akkutyp, Zellen, Kapazität, Ströme) zeigen und bestätigen lassen – mit „nicht unbeaufsichtigt
         lassen“. Einmal bestätigt, gilt es für Gerät und Treiberstand (sammlungen.erststart_merken).
         0.9.2: before the FIRST start with a driver not tried on a real device, show the values and ask for
         confirmation ("do not leave unattended"). Once confirmed it applies to device and driver state."""
      from . import sammlungen
      co= self.alc7t.commobject
      b= getattr(co, "b", None)
      sn= getattr(co, "seriennummer", "") or ""
      # Mac-App 0.9.2: gemeldete Firmware mitgeben – neuer als bekannt → Rückfrage auch bei erprobtem Treiber
      # 0.9.2: pass the reported firmware – newer than known → ask even with a tried driver
      fw= getattr(co, "version", "") or getattr(self.alc7t, "version", "") or ""
      if not sammlungen.erststart_noetig(b, sn, fw):
         return True
      from PySide6 import QtWidgets
      from . import texte as _T
      werte= _T.t("erststart.werte", akkutyp=dict_akku_typ.get(self.AKTyp, str(self.AKTyp)), zellen=self.AnzZellen, kapazitaet=_T.Zahl(self.CNenn or 0, 3),
                  laden=_T.Zahl(self.ILad or 0, 3), entladen=_T.Zahl(self.IEntl or 0, 3))
      text= _T.t("erststart.text", geraet=getattr(b, "name", "?"), kanal=self.kanalnummer, werte=werte)
      from . import firmware as _FW                # Mac-App 0.9.2: Firmware neuer als bekannt / newer than known
      if _FW.neuer_als_bekannt(b, fw):
         text= _T.t("firmware_hinweis.erststart_neuer", fw=_FW.zerlegen(fw)[1]) + "\n\n" + text
      a= QtWidgets.QMessageBox.warning(None, _T.t("erststart.titel"), text,
                                       QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
      if a != QtWidgets.QMessageBox.Yes:
         return False
      sammlungen.erststart_merken(b, sn, fw)
      return True

   def _abweichung_melden(self, liste):
      """Mac-App 0.5.1: Abweichung nach dem Start deutlich melden, auf Wunsch stoppen. / report the mismatch after start, offer to stop."""
      from .kachel import mitteilung
      text= T.t("c_alckanal2.abweichung_text") % "\n• ".join(T.uebersetzen(x) for x in liste)
      mitteilung(T.t("c_alckanal2.titel_abweichung", "de") % (self.geraetename, self.kanalnummer), "; ".join(liste),
                 "fehler")
      mb= QtWidgets.QMessageBox(QtWidgets.QMessageBox.Warning, T.t("c_alckanal2.geraet_kanal") % (
         self.geraetename, self.kanalnummer), text)
      stopp= mb.addButton(T.t("c_alckanal2.kanal_stoppen"), QtWidgets.QMessageBox.DestructiveRole)
      mb.addButton(T.t("c_alckanal2.weiterlaufen"), QtWidgets.QMessageBox.AcceptRole)
      mb.setDefaultButton(stopp)
      mb.exec()
      if mb.clickedButton() is stopp:
         self.do_stop()

# Mac-App 0.5.0: Geräte, deren Start/Stopp mehrere Kanäle zugleich trifft (SkyRC MC3000 über USB), fragen vorher
# devices whose start/stop affects several channels at once (SkyRC MC3000 via USB) ask first
   def _sammel_rueckfrage(self, starten):
      # Mac-App 0.5.0: während eines Treibertests ist Start/Stopp an diesem Gerät gesperrt
      # during a driver test start/stop at this device is locked
      # Mac-App 0.9.2: QtWidgets aus dem Modulkopf (PySide6 oder PyQt5) statt fest PySide6 nachzuladen
      # Mac app 0.9.2: QtWidgets from the module header (PySide6 or PyQt5) instead of hard-importing PySide6
      if getattr(self.alc7t, "treibertest", None) is not None:
         QtWidgets.QMessageBox.information(None, T.t("knopf.start" if starten else "knopf.stopp"),
                                           T.t("c_alckanal2.treibertest_gesperrt"))
         return False
      co= self.alc7t.commobject
      if not hasattr(co, "start_rueckfrage"):
         return True
      try:
         text= co.start_rueckfrage(self.kanalnummer, starten)
      except Exception as e:
         text= T.t("c_alckanal2.schaechte_fehler") % e
      if not text:
         return True
      a= QtWidgets.QMessageBox.question(None, T.t("knopf.start" if starten else "knopf.stopp"), text,
                                        QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.No)
      if a != QtWidgets.QMessageBox.Yes:
         return False
      co.usb_bestaetigen()
      return True

# laufendes Programm des Kanals stoppen ---
   def _le_schluessel(self):
      """Mac-App 0.9.3: Speicherschlüssel für das letzte Ergebnis („g1/k2“). / storage key for the last result."""
      from . import letztes_ergebnis as _LE
      return _LE.kanal_schluessel(getattr(self.alc7t, "nr", 1), self.kanalnummer)

   def do_stop(self, fertig=None):
      """Laufendes Programm des Kanals beenden. / stops the channel's running program."""
      co= self.alc7t.commobject
      if not self._sammel_rueckfrage(False):
         if fertig: fertig(False)
         return False
      # Mac-App 0.9.3: eigener Stopp → Endursache „von Hand beendet“ statt „vom Gerät beendet“
      # 0.9.3: own stop → end cause "stopped by hand" instead of "ended by the device"
      self._eigener_stopp= True
      # Mac-App 0.9.3: eigenen Stopp merken → Mitteilung „gestoppt“ statt Fehler (ereignisse.stopp_merken)
      # 0.9.3: remember the own stop → notification "stopped" instead of an error
      try:
         from . import ereignisse
         ereignisse.stopp_merken("g%d" % int(getattr(self.alc7t, "nr", 1) or 1), self.kanalnummer)
      except Exception:
         _plog.warning("cls_kanal.do_stop: Stopp-Vermerk fehlt, dadurch evtl. falsche Ereignismeldung", exc_info=True)
      def arbeit():
         """Kanal deaktivieren und Bestätigung abwarten. / deactivate channel and wait for confirmation."""
         co.write_KanAktivieren(self.kanalnummer,0)
         self._warte_auf(co.read_KanStatus, 0)
         self.KanStatus=0
         # DE: Mac-App 0.9.3.1 (dritter Windows-Test): Aufzeichnung gleich hier abschließen (Gerätefaden) – nicht erst bei
         #     der nächsten Abfrage (bis zu ~9 s später). Ein sofortiger Neustart findet so einen sauber beendeten Lauf
         #     vor, genau wie nach längerem Warten.
         # EN: 0.9.3.1 (third Windows test): close the recording right here (device thread) – not only at the next poll
         #     (up to ~9 s later). An immediate restart thus finds a cleanly finished run, just as after a longer wait.
         try:
            self._aufzeichnung_beenden()
            self._datei_meldung_abgeben()
         except Exception:
            # der Stopp selbst ist bestätigt; Aufz ist trotzdem False / the stop itself is confirmed; Aufz is False
            _plog.exception("cls_kanal.do_stop: Aufzeichnung abschließen, Kanal %s", self.kanalnummer)
         self.show_mess()
      return self._auftrag(T.t("c_alckanal2.beende", "de") % self.kanalnummer, arbeit, fertig,
                           T.t("c_alckanal2.programm_beenden_fehler", "de"))
#
#  Messwertfenster für Kanal öffnen ---
#
   def do_messwerte(self):
      """Meßwertfenster (Kurve) des Kanals öffnen. / opens the channel's measurement (plot) window."""
      if self.PlotDialog== None:
         self.PlotDialog= cls_PlotDialog(self)
      self.PlotDialog.show()
      self.sig_refresh.emit()



def start_vergleich(soll, kanal):
   """Mac-App 0.5.1: Liste lesbarer Abweichungen zwischen Gewolltem und Gerätewerten nach dem Start (leer = gleich).
   Ströme und Kapazität mit 2 mA bzw. 2 mAh Toleranz (Rundung im Gerät). / readable mismatches after start."""
   aus= []
   if soll["Progr"] != kanal.Progr:
      aus.append(T.t("c_alckanal2.abw_programm", "de") % (_prog_name(kanal, soll["Progr"]), _prog_name(kanal, kanal.Progr)))
   if soll["AKTyp"] != kanal.AKTyp:
      aus.append(T.t("c_alckanal2.abw_akkutyp", "de") % (dict_akku_typ.get(soll["AKTyp"], "?"), dict_akku_typ.get(kanal.AKTyp, "?")))
   if soll["AnzZellen"] != kanal.AnzZellen:
      aus.append(T.t("c_alckanal2.abw_zellen", "de") % (soll["AnzZellen"], kanal.AnzZellen))
   for k, schl in (("CNenn", "c_alckanal2.abw_kapazitaet"), ("ILad", "c_alckanal2.abw_ladestrom"),
                   ("IEntl", "c_alckanal2.abw_entladestrom")):
      if abs(float(soll[k] or 0) - float(getattr(kanal, k) or 0)) > 0.002:
         aus.append(T.t(schl, "de") % (soll[k], getattr(kanal, k)))
   return aus
