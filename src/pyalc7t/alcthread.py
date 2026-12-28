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
from .alccore import *
if QTBINDINGS=="PySide6":
   from PySide6 import QtCore, QtWidgets
if QTBINDINGS=="PyQt5":
   from PyQt5 import QtCore, QtWidgets

from .alckanal import KanalError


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
      self.parent.emit_message("Verbinde …")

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
         mitteilung("%s – keine Verbindung" % name, "Das Ladegerät antwortet nicht: " + msg, "fehler")
         ui_call(lambda: QtWidgets.QMessageBox.critical(self.parent,'Fehler',"Keine Antwort von %s: %s" % (name, msg)))
         self.parent.emit_message('nicht verbunden')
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
      try:
         for k in reihenfolge:
            if not self.running:
               return
            self.kanaele[k].enable()
         self.parent.emit_message("Verbindung hergestellt")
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
            self.kanaele[reihenfolge[i]].messung()
            i= (i + 1) % len(reihenfolge)
            if i == 0:
               self._temperaturen(alc7t)
               self._transponder(alc7t)
               self._runde_warten(runde_start)
      except KanalError as e:
         if not self.running:          # Mac-App 0.9.3: gewolltes Trennen / intended disconnect
            self.parent.emit_message('nicht verbunden')
            return
         # DE: Mac-App 0.9.3 (zwölfter Windows-Test): Verbindungsverlust einheitlich über das Gerät melden (genau eine
         #     Mitteilung + Statuszeile „nicht verbunden – Grund“, übersetzt, im GUI-Faden) – derselbe Weg wie die Wache.
         # EN: 0.9.3 (twelfth Windows test): report the lost connection uniformly through the device (exactly one
         #     notification + status "nicht verbunden – reason", translated, in the GUI thread) – same path as the watchdog.
         grund= "%s: %s" % (e.msg, e.add_msg) if str(e.add_msg or "").strip() else str(e.msg)
         if hasattr(self.parent, "emit_verloren"):
            self.parent.emit_verloren(grund)
         else:
            self.parent.emit_message('Fehler: '+grund)
            self.parent.emit_crash()
      else:
         self.parent.emit_message('nicht verbunden')
