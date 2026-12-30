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
# Thread Klasse  -----------------------------------------------------------
#
# Changelog
# 06.02.2017 jsi
# - Ersterstellung
# 30.11.2022 jsi
# - PySide6 Migration
#
import logging as _logging
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alccore import *
if QTBINDINGS=="PySide6":
   from PySide6 import QtCore, QtWidgets
if QTBINDINGS=="PyQt5":
   from PyQt5 import QtCore, QtWidgets

from .alckanal import KanalError, KanalDateiError


import collections
import time
from .alcrs232 import Rs232Error


class cls_AlcThread(QtCore.QThread):
   """Mac-App: Hintergrund-Thread. Baut die Verbindung auf, liest reihum die Kanäle
   und arbeitet zwischendurch Aufträge (Schreiben/Starten/Stoppen) aus einer Warteschlange ab.
   Der Hauptthread wartet nie auf das Gerät.
   Mac app: background thread. Connects, polls the channels in turn and in between works off jobs
   (write/start/stop) from a queue. The main thread never waits for the device."""

   def __init__(self, parent, kanaele ):
      """Merkt Hauptfenster und Kanäle, legt die Auftragswarteschlange an.
         Stores main window and channels, creates the job queue."""
      super().__init__()
      self.parent=parent
      self.kanaele= kanaele
      self.pause= False
      self.running=True
      self.cond=QtCore.QMutex()
      self.auftraege= collections.deque()
      self.lebenszeit= time.monotonic()     # Mac-App 0.9.3: Lebenszeichen der Schleife / sign of life of the loop
      self.ident= None                      # threading-Kennung im Lauf / threading id while running
      self.parent.emit_message(_T.KText("c_alcthread.verbinde"))

   def isRunning(self):
      return(self.running)

   def haengt(self, frist):
      """DE: Mac-App 0.9.3 (elfter Windows-Test): True, wenn der Faden noch läuft, aber seit mehr als frist Sekunden
      weder seine Schleife weitergekommen noch ein Schnittstellenaufruf zurückgekehrt ist (z. B. Schreiben an ein
      angehaltenes Gegenüber). EN: 0.9.3 (eleventh Windows test): True if the thread still runs but for more than
      frist seconds neither its loop advanced nor a port call returned (e.g. writing to a stopped peer)."""
      if self.isFinished() or not self.running:
         return False
      from .alcrs232 import lebenszeichen
      letzt= max(self.lebenszeit, lebenszeichen(self.ident) if self.ident else 0.0)
      return time.monotonic() - letzt > frist

   def hat_auftraege(self):
      return len(self.auftraege) > 0

   def auftrag(self, fn, text=""):
      self.auftraege.append((fn, text))

   # halt/resume bleiben für Altaufrufer, blockieren aber nicht mehr
   # halt/resume stay for old callers but no longer block
   def halt(self):
      self.pause= True

   def resume(self):
      self.pause= False

   def finish(self, frist=20, beenden=False, hart=True):
      """Thread anhalten und warten. Liefert True, wenn er beendet ist.
      beenden=True (Programmende): kein terminate() – das kann mitten in Python/select hängenbleiben;
      läuft der Thread nach der Frist noch, entscheidet das Hauptprogramm (harter Ausstieg nach dem Aufräumen).
      stop the thread and wait; returns True if finished. At program end no terminate()."""
      self.running= False
      self.pause= True
      self.requestInterruption()       # Mac-App 3.2.2
      # nicht blockierend warten: Oberfläche bleibt bedienbar
      # wait without blocking: the user interface stays usable
      ende= time.monotonic()+frist
      while not self.isFinished() and time.monotonic() < ende:
         # Beim Programmende KEINE Ereignisse verarbeiten: sonst läuft mitten im Warten das Beenden von
         # macOS (AppleEvent/Dock) weiter, ruft exit() und zerstört den noch laufenden Thread (3.2.2).
         # at program end do NOT process events: macOS would continue its quit and call exit() meanwhile.
         if not beenden:
            QtCore.QCoreApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
         self.wait(50)
      # Mac-App 0.9.3: hart=False (erster, kurzer Versuch beim Trennen) – nie terminate() / never terminate()
      if not self.isFinished() and not beenden and hart:
         self.terminate()
         self.wait(1000)
      return self.isFinished()

   def _auftraege_abarbeiten(self):
      """Arbeitet alle wartenden Aufträge im Thread ab (bricht beim Beenden ab).
         Runs all queued jobs in this thread (stops when the thread is being finished)."""
      while self.auftraege and self.running:
         fn, text= self.auftraege.popleft()
         if text:
            self.parent.emit_message(text)
         fn()
         self.lebenszeit= time.monotonic()     # Mac-App 0.9.3 / 0.9.3

   def _temperaturen(self, alc7t):
      """Mac-App 3.1: Gerätetemperaturen (höchstens alle 30 s, im Treiber zwischengespeichert) für die
      Kopfzeile lesen. / read device temperatures for the header line (at most every 30 s, cached)."""
      co= alc7t.commobject
      b= getattr(co, "b", None)
      if b is None or not b.kann("temperaturen") or not hasattr(co, "temperaturen"):
         return
      try:
         t= co.temperaturen()
      except Exception:
         _plog.debug("cls_AlcThread._temperaturen: Temperaturen optional, im Takt", exc_info=True)
         t= None
      if t != getattr(alc7t, "temperatur", None):
         alc7t.temperatur= t
         if hasattr(alc7t, "sig_kopf"):
            alc7t.sig_kopf.emit()

   RUNDE_MIN_S= 0.5    # Mac-App 0.4.0: eine Abfragerunde dauert mindestens so lange / minimum round time

   def _runde_warten(self, start):
      """Mac-App 0.4.0: keine Abfrageschleife ohne Wartezeit – eine Runde über alle Kanäle dauert mindestens
      RUNDE_MIN_S; in der Wartezeit werden Aufträge sofort bearbeitet.
      no polling loop without a pause; jobs are still handled at once while waiting."""
      while self.running and not self.isInterruptionRequested():
         rest= self.RUNDE_MIN_S - (time.monotonic() - start)
         self.lebenszeit= time.monotonic()     # Mac-App 0.9.3 / 0.9.3
         if rest <= 0:
            break
         if self.auftraege:
            self._auftraege_abarbeiten()
         time.sleep(min(0.05, rest))

   def _transponder(self, alc7t):
      """Mac-App 3.8: aktiven Akku (ALC 3000 PC, „n“) höchstens alle 10 s lesen; bei einem Wechsel (Transponder-Akku
      eingelegt) den zugeordneten Akku im GUI-Thread vorwählen. Nur Lesen – kein Schreibbefehl.
      read the active battery at most every 10 s; on a change preselect the mapped battery. Read only."""
      co= alc7t.commobject
      b= getattr(co, "b", None)
      if b is None or not b.kann("transponder") or not hasattr(co, "aktiver_akku_lesen"):
         return
      jetzt= time.monotonic()
      if jetzt - getattr(self, "_transponder_zeit", -99.0) < 10.0:
         return
      self._transponder_zeit= jetzt
      try:
         p= co.aktiver_akku_lesen()
      except Exception:
         _plog.debug("cls_AlcThread._transponder: Transponder lesen, im Takt", exc_info=True)
         return
      if p != getattr(self, "_transponder_platz", None):
         erst= not hasattr(self, "_transponder_platz")
         self._transponder_platz= p
         from .alckanal import ui_call
         from . import zusatzfunktionen
         # beim ersten Lesen nur merken, wenn auf Kanal 1 schon ein Akku steht / first read: only remember if assigned
         k1= self.kanaele.get(1)
         if erst and k1 is not None and getattr(k1, "akku_nr", ""):
            alc7t.transponder_platz= p
         else:
            ui_call(lambda: zusatzfunktionen.akku_erkannt(alc7t, p))

   def _kanalname(self, nr, kan):
      return _T.t("c_akkudb.kanal_n", n=getattr(kan, "kanalnummer", nr))

   def _dateifehler_melden(self, nr, kan, e):
      """Mac-App 0.9.3.1: Dateifehler eines Kanals – Protokoll immer, Statuszeile und Mitteilung je Kanal einmal.
      0.9.3.1: file error of one channel – always logged, status line and notification once per channel."""
      _plog.warning("Dateifehler Kanal %s: %s %s", nr, e.msg, e.add_msg or "")
      if nr in self._dateifehler:
         return
      self._dateifehler.add(nr)
      grund= "%s: %s" % (e.msg, e.add_msg) if str(e.add_msg or "").strip() else str(e.msg)
      text= _T.t("c_alcthread.dateifehler_kanal", kanal=self._kanalname(nr, kan), grund=_T.uebersetzen(grund))
      self._melden(kan, text)

   def _kanalfehler_melden(self, nr, kan, e):
      """Mac-App 0.9.3.1 (dritter Windows-Test): unerwartete Ausnahme in messung() eines Kanals – Traceback ins
      Protokoll, Kanalzustand stimmig machen, je Kanal einmal melden; die Abfrage der übrigen Kanäle läuft weiter.
      0.9.3.1 (third Windows test): unexpected exception in a channel's messung() – traceback to the log, make the
      channel state consistent, report once per channel; polling of the other channels continues."""
      # Traceback beim ersten Mal, danach nur kurz (kein volles Protokoll) / traceback the first time, then brief
      if nr in self._kanalfehler:
         _plog.debug("Kanal %s: wieder / again %s: %s", nr, type(e).__name__, e)
      else:
         _plog.exception("Kanal %s: unerwarteter Fehler in der Abfrage / unexpected error while polling", nr)
      try:
         # eine Aufzeichnung ohne offene Datei bleibt erlaubt (Meßwerte im Speicher, neuer Versuch später); eine
         # halb geschlossene Datei aber nicht / a recording without an open file stays allowed, a half-closed one not
         l= getattr(kan, "logfile", None)
         if l is not None and getattr(l, "closed", False):
            kan.logfile= None
            if getattr(kan, "_datei_gestoert", None) is None:
               kan._datei_gestoert= str(e) or type(e).__name__
      except Exception:
         _plog.debug("cls_AlcThread._kanalfehler_melden: Zustand", exc_info=True)
      if nr in self._kanalfehler:
         return
      self._kanalfehler.add(nr)
      text= _T.t("c_alcthread.kanalfehler", kanal=self._kanalname(nr, kan), grund="%s: %s" % (type(e).__name__, e))
      self._melden(kan, text)

   def _melden(self, kan, text):
      """Statuszeile und Mitteilung (die Statuszeile allein geht unter). / status line and notification."""
      try:
         self.parent.emit_message(text)
      except Exception:
         _plog.debug("cls_AlcThread._melden: Statuszeile", exc_info=True)
      try:
         from .kachel import mitteilung
         titel= _T.t("c_alckanal2.titel_fehler") % (getattr(kan, "geraetename", "") or getattr(self.parent, "name", ""),
                                                     getattr(kan, "kanalnummer", 0))
         mitteilung(titel, text, "fehler")
      except Exception:
         _plog.debug("cls_AlcThread._melden: Mitteilung", exc_info=True)

   def run(self):
      import threading
      self.ident= threading.get_ident(); self.lebenszeit= time.monotonic()
      kanal= next(iter(self.kanaele.values()))
      alc7t= kanal.alc7t          # Mac-App 3.0: das Gerät (geraet.Geraet) / the device
      name= getattr(alc7t, "name", "ALC 7000")
      from .alckanal import ui_call
      from .kachel import mitteilung
      try:
         # Mac-App 3.0: jeder Treiber prüft die Kennung selbst / every driver checks the identification
         info= alc7t.commobject.verbinden()
      except Rs232Error as e:
         msg= e.value
         # Mac-App 0.9.3: beim gewollten Trennen (Neu verbinden, Wache) still enden – kein Aufräumen des neuen
         # Fadens / on an intended disconnect end quietly – no clean-up of the new thread
         if not self.running:
            return
         mitteilung(_T.t("vm093l.mt_005", "de") % name, _T.t("vm093l.mt_023", "de") % msg, "fehler")
         ui_call(lambda: QtWidgets.QMessageBox.critical(self.parent, _T.t("c_alcthread.fehler_titel"),
                                                        _T.t("c_alcthread.keine_antwort", name=name, grund=_T.uebersetzen(msg))))
         self.parent.emit_message(_T.KText("app_uebersicht.nicht_verbunden"))
         self.parent.emit_crash()
         return
      alc7t.kennung= info.get("kennung", "")
      alc7t.version= info.get("version", "")
      alc7t.hinweis= info.get("hinweis", "")
      if hasattr(alc7t, "sig_kopf"):
         alc7t.sig_kopf.emit()
      if alc7t.hinweis:
         h= alc7t.hinweis
         ui_call(lambda: QtWidgets.QMessageBox.warning(self.parent, name, h))
      reihenfolge= sorted(self.kanaele)
      self._dateifehler= set()     # Mac-App 0.9.3.1: Kanäle mit gemeldetem Dateifehler / channels with reported file error
      self._kanalfehler= set()     # Mac-App 0.9.3.1: Kanäle mit gemeldetem Programmfehler / channels with reported program error
      try:
         for k in reihenfolge:
            if not self.running:
               return
            self.kanaele[k].enable()
         self.parent.emit_message(_T.KText("c_alcthread.verbunden"))
         i= 0
         while self.running and not self.isInterruptionRequested():
            self._auftraege_abarbeiten()
            if not self.running or self.isInterruptionRequested():
               break
            self.lebenszeit= time.monotonic()
            if self.pause:
               time.sleep(0.1)
               continue
            if i == 0:
               runde_start= time.monotonic()
            # Mac-App 0.9.3.1 (zweiter Windows-Test): Dateifehler eines Kanals beenden nicht mehr die Abfrage ALLER
            # Kanäle; gemeldet wird je Kanal einmal, bis die Aufzeichnung wieder klappt.
            # 0.9.3.1 (second Windows test): a file error of one channel no longer ends polling of ALL channels;
            # reported once per channel until recording works again.
            # DE: Mac-App 0.9.3.1 (dritter Windows-Test): ebenso JEDE andere unerwartete Ausnahme eines Kanals
            #     (Programmfehler) – mit Traceback ins Protokoll, je Kanal einmal gemeldet, die übrigen Kanäle werden
            #     weiter überwacht. Nur Schnittstellenfehler (KanalError aus Lesen/Deaktivieren, Rs232Error) gelten
            #     weiter als Verbindungsverlust.
            # EN: 0.9.3.1 (third Windows test): likewise ANY other unexpected exception of a channel (program error) –
            #     logged with traceback, reported once per channel, the other channels stay monitored. Only port errors
            #     (KanalError from reading/deactivating, Rs232Error) still count as a lost connection.
            nr= reihenfolge[i]
            kan= self.kanaele[nr]
            try:
               kan.messung()
               self._dateifehler.discard(nr)     # Programmfehler bleiben gemeldet (keine Flut) / no flood
            except KanalDateiError as e:
               self._dateifehler_melden(nr, kan, e)
            except (KanalError, Rs232Error):
               raise
            except Exception as e:     # noqa: BLE001 – ein Kanal darf die anderen nie mitreißen / never take the others down
               self._kanalfehler_melden(nr, kan, e)
            i= (i + 1) % len(reihenfolge)
            if i == 0:
               self._temperaturen(alc7t)
               self._transponder(alc7t)
               self._runde_warten(runde_start)
      except (KanalError, Rs232Error) as e:
         if isinstance(e, Rs232Error):  # Mac-App 0.9.3.1: wie KanalError behandeln / treat like KanalError
            e= KanalError(_T.t("c_alckanal2.messwerte_fehler", "de"), e.value)
         if not self.running:          # Mac-App 0.9.3: gewolltes Trennen / intended disconnect
            self.parent.emit_message(_T.KText("app_uebersicht.nicht_verbunden"))
            return
         # DE: Mac-App 0.9.3 (zwölfter Windows-Test): Verbindungsverlust einheitlich über das Gerät melden (genau eine
         #     Mitteilung + Statuszeile „nicht verbunden – Grund“, übersetzt, im GUI-Faden) – derselbe Weg wie die Wache.
         # EN: 0.9.3 (twelfth Windows test): report the lost connection uniformly through the device (exactly one
         #     notification + status "nicht verbunden – reason", translated, in the GUI thread) – same path as the watchdog.
         grund= "%s: %s" % (e.msg, e.add_msg) if str(e.add_msg or "").strip() else str(e.msg)
         if hasattr(self.parent, "emit_verloren"):
            self.parent.emit_verloren(grund)
         else:
            self.parent.emit_message(_T.t("c_alcthread.fehler_grund", "de") % grund)
            self.parent.emit_crash()
      else:
         self.parent.emit_message(_T.KText("app_uebersicht.nicht_verbunden"))
