# -*- coding: utf-8 -*-
# Mac-App 3.0: ein angeschlossenes Ladegerät (eigener Port, eigener Hintergrund-Thread, eigene Kanäle)
# Mac app 3.0: one connected charger (own port, own background thread, own channels)
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Ein Geraet bildet für die Kanäle die Schnittstelle nach, die früher das Hauptobjekt cls_alc7t
# hatte (ui, commobject, commthread, kanaele, status, kennung, version). So bleibt cls_kanal fast
# unverändert. Die Kanäle eines Geräts sind lokal 1..n numeriert; der geräteübergreifende
# Schlüssel ist bei Gerät 1 gleich der Kanalnummer (alte Dateinamen bleiben gültig), sonst 10·nr+k.
# A Geraet offers the channels the interface the main object cls_alc7t used to have. Channels are
# numbered 1..n per device; the cross-device key equals the channel number for device 1 (old file
# names stay valid), otherwise 10·nr+k.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import sys

from .alccore import *
from PySide6 import QtCore, QtGui, QtWidgets

from .alcrs232 import Rs232Error
from . import treiber
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue


def schluessel(geraet_nr, kanal):
   return kanal if geraet_nr == 1 else 10 * geraet_nr + kanal


def aus_schluessel(s):
   """Schlüssel -> (Gerät, lokaler Kanal). / key -> (device, local channel)"""
   return (1, s) if s < 10 else (s // 10, s % 10)


def geraeteliste():
   """Einstellung „geraete“ lesen; beim ersten Mal aus der alten Einstellung „tty“ übernehmen.
   Read the "geraete" setting; on first use migrate from the old "tty" setting."""
   from .alcconfig import ALCCONFIG
   liste = ALCCONFIG.get("pyalc7t", "geraete", "")
   if not isinstance(liste, list) or not liste:
      liste = [dict(id=1, modell="alc7000", port=ALCCONFIG.get("pyalc7t", "tty", "") or "", name="")]
      ALCCONFIG.put("pyalc7t", "geraete", liste)
   erg = []
   for i, e in enumerate(liste):
      if not isinstance(e, dict):
         continue
      erg.append(dict(id=i + 1, modell=e.get("modell") or "alc7000", port=e.get("port") or "", name=e.get("name") or ""))
   return erg[:9]


def geraeteliste_speichern(liste):
   from .alcconfig import ALCCONFIG
   liste = [dict(id=i + 1, modell=e["modell"], port=e["port"], name=e.get("name", "")) for i, e in enumerate(liste)]
   ALCCONFIG.put("pyalc7t", "geraete", liste)
   # alte Einstellung „tty“ bleibt mit Gerät 1 im Gleichlauf / old "tty" setting follows device 1
   if liste:
      ALCCONFIG.put("pyalc7t", "tty", liste[0]["port"])
   else:
      ALCCONFIG.put("pyalc7t", "tty", "")     # Mac-App 0.8.6: sonst käme Gerät 1 zurück / else device 1 returns


class GeraetSeite(QtWidgets.QWidget):
   """Tab-Seite eines Geräts: Kacheln der Kanäle, dazu emit_message/emit_crash und kmenus
   (so wie früher das Hauptfenster). Taugt als Eltern-Widget für Dialoge.
   Tab page of one device; offers emit_message/emit_crash/kmenus as the main window did."""

   def __init__(self, geraet):
      """Baut Kopfzeile und die waagrechte Reihe für die Kanal-Kacheln auf.
      builds the header line and the horizontal row for the channel tiles."""
      super().__init__()
      self.geraet = geraet
      self.kmenus = {}
      self.vbox = QtWidgets.QVBoxLayout(self)
      self.vbox.setContentsMargins(0, 4, 0, 0)
      self.kopf = QtWidgets.QLabel()
      self.kopf.setStyleSheet("color: gray")
      self.kopf.setWordWrap(True)
      self.kopf.setOpenExternalLinks(True)       # Mac-App 0.9.2: Links im Firmware-Hinweis / links in the firmware notice
      self.vbox.addWidget(self.kopf)
      # DE: Mac-App 0.9.2: Kacheln in einem Rollbereich – ist das Fenster niedriger als die Kacheln (kleiner
      #     Bildschirm, 1366×768, Windows mit 200 %), wird gerollt statt die Werte-Tabelle zu quetschen.
      # EN: Mac app 0.9.2: tiles inside a scroll area – if the window is lower than the tiles (small screen,
      #     1366×768, Windows at 200 %), it scrolls instead of squeezing the value table.
      self.rollbereich = QtWidgets.QScrollArea()
      self.rollbereich.setWidgetResizable(True)
      self.rollbereich.setFrameShape(QtWidgets.QFrame.NoFrame)
      self.rollbereich.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
      innen = QtWidgets.QWidget()
      innen.setAutoFillBackground(False)
      self.hbox = QtWidgets.QHBoxLayout(innen)
      self.hbox.setContentsMargins(0, 0, 0, 0)
      self.hbox.setAlignment(QtCore.Qt.AlignLeft)
      self.rollbereich.setWidget(innen)
      self.rollbereich.viewport().setAutoFillBackground(False)
      self.vbox.addWidget(self.rollbereich, 1)

   def emit_message(self, s):
      self.geraet.sig_show_message.emit(s)

   def emit_crash(self):
      self.geraet.sig_crash.emit()

   def emit_verloren(self, grund):
      """Mac-App 0.9.3: Verbindungsverlust aus dem Abfragefaden melden (läuft im GUI-Faden weiter).
      0.9.3: report a lost connection from the polling thread (continues in the GUI thread)."""
      self.geraet.sig_verloren.emit(grund)


class Geraet(QtCore.QObject):
   """Ein angeschlossenes Ladegerät: Treiberobjekt, Abfrage-Thread, Kanäle und seine Tab-Seite.
   one connected charger: driver object, polling thread, channels and its tab page."""

   sig_show_message = QtCore.Signal(str)
   sig_crash = QtCore.Signal()
   sig_verloren = QtCore.Signal(str)     # Mac-App 0.9.3: Grund des Verbindungsverlusts / reason of the lost connection
   sig_kopf = QtCore.Signal()

   def __init__(self, app, eintrag, einzeln):
      """Gerät aus einem Eintrag der Geräteliste anlegen (noch nicht verbunden).
      creates the device from an entry of the device list (not yet connected)."""
      super().__init__()
      from .alckanal import cls_kanal
      self.app = app
      self.nr = eintrag["id"]
      self.modell = eintrag["modell"]
      self.port = eintrag["port"]
      self.info = treiber.modell(self.modell)
      self.name = eintrag.get("name") or (self.info.name if einzeln or self.nr == 1 else "%s (%d)" % (self.info.name, self.nr))
      self.einzeln = einzeln
      self.kennung = self.info.name
      self.version = ""
      self.hinweis = ""
      self.status = STAT_DISABLED
      # Treiberobjekt sofort anlegen (noch nicht geöffnet): Grenzen/Nachbarn sind auch ohne Verbindung abfragbar
      # create the driver object right away (not opened): limits are available without a connection
      self.commobject = treiber.oeffnen(self.modell, self.port)
      self.commthread = None
      self.treibertest = None          # Mac-App 0.5.0: offener Treibertest (Abfrage pausiert) / open driver test
      self.kanaele = {}
      self.message = ""
      self.ui = GeraetSeite(self)
      self.sig_show_message.connect(self.show_message, QtCore.Qt.QueuedConnection)
      self.sig_crash.connect(self.do_crash_cleanup, QtCore.Qt.QueuedConnection)
      self.sig_verloren.connect(lambda g_: self.verbindung_verloren(g_, faden_endet=True), QtCore.Qt.QueuedConnection)
      self.sig_kopf.connect(self.kopf_zeigen, QtCore.Qt.QueuedConnection)
      # Menüs: ein Gerät -> „Kanal 1…n“ wie bisher; mehrere -> ein Menü je Gerät mit Untermenüs
      # menus: one device -> "Kanal 1…n" as before; several -> one menu per device with submenus
      mb = app.ui.menubar
      vor = app.ui.menuHelp.menuAction()
      self.menus = []
      if einzeln:
         for k in range(1, self.info.kanaele + 1):
            m = QtWidgets.QMenu(_T.t("c_geraet.kanal_n", n=k), mb)
            mb.insertMenu(vor, m)
            self.ui.kmenus[k] = m; self.menus.append(m)
      else:
         self.hauptmenu = QtWidgets.QMenu(self.name, mb)
         mb.insertMenu(vor, self.hauptmenu); self.menus.append(self.hauptmenu)
         a = self.hauptmenu.addAction(_T.t("c_geraet.neu_verbinden"))
         a.setMenuRole(QtGui.QAction.NoRole)
         a.triggered.connect(self.do_Reconnect)
         self.hauptmenu.addSeparator()
         for k in range(1, self.info.kanaele + 1):
            self.ui.kmenus[k] = self.hauptmenu.addMenu(_T.t("c_geraet.kanal_n", n=k))
      self._geraetemenu()
      for k in range(1, self.info.kanaele + 1):
         kan = cls_kanal(self, k)
         kan.schluessel = schluessel(self.nr, k)
         # Mac-App 0.8.7: „Gerätename · Kanal n“ statt „… Kn“ / device name and channel instead of "… Kn"
         kan.titel = (_T.KText("c_geraet.kanal_n", n=k) if einzeln else
                      _T.KText("c_geraet.geraet_kanal", geraet=self.name, n=k))
         self.kanaele[k] = kan
      self.kopf_zeigen()

   def _geraetemenu(self):
      """Gerätefunktionen der ALC-8xxx-Familie (Datenbank im Gerät, Parameter, Datenlogger).
      Device functions of the ALC 8xxx family."""
      from . import geraetefunktionen as GF
      b = getattr(self.commobject, "b", None)
      if b is not None and getattr(b, "ungeprueft", False):
         # Mac-App 3.4: ungeprüfter heruntergeladener Treiber – Freigabe je Gerät / unverified driver unlock
         from . import sammlungen
         if self.einzeln:
            mf = QtWidgets.QMenu(_T.t("c_geraet.menue_geraet"), self.app.ui.menubar)
            self.app.ui.menubar.insertMenu(self.app.ui.menuHelp.menuAction(), mf)
            self.menus.append(mf)
            self._geraet_menu = mf
         else:
            self.hauptmenu.addSeparator()
            mf = self.hauptmenu
         a = mf.addAction(_T.t("c_geraet.freigeben"))
         a.setMenuRole(QtGui.QAction.NoRole)
         a.triggered.connect(lambda: sammlungen.freigabe_dialog(self))
      if not hasattr(self.commobject, "db_lesen"):
         # Mac-App 3.1: ALC 7000 u. ä. – nur der Prüfassistent, wenn die Treiberdatei Prüfschritte hat
         # ALC 7000 etc.: only the accuracy check assistant if the driver file has check steps
         # Mac-App 3.9: Treibertest für alle Treiber mit Treiberdatei / driver test for every driver with a file
         if b is None:
            return
         from . import pruefassistent, treibertestdialog
         if self.einzeln and getattr(self, "_geraet_menu", None) is not None:
            m = self._geraet_menu
         elif self.einzeln:
            m = QtWidgets.QMenu(_T.t("c_geraet.menue_geraet"), self.app.ui.menubar)
            self.app.ui.menubar.insertMenu(self.app.ui.menuHelp.menuAction(), m)
            self.menus.append(m)
         else:
            self.hauptmenu.addSeparator()
            m = self.hauptmenu
         if b.daten.get("pruefung", {}).get("schritte"):
            a = m.addAction(_T.t("c_geraet.pruefassistent"))
            a.setMenuRole(QtGui.QAction.NoRole)
            a.triggered.connect(lambda: pruefassistent.dialog(self))
         a = m.addAction(_T.t("c_geraet.treibertest"))
         a.setMenuRole(QtGui.QAction.NoRole)
         a.triggered.connect(lambda: treibertestdialog.dialog(self))
         return
      if self.einzeln and getattr(self, "_geraet_menu", None) is not None:
         m = self._geraet_menu
         m.addSeparator()
      elif self.einzeln:
         m = QtWidgets.QMenu(_T.t("c_geraet.menue_geraet"), self.app.ui.menubar)
         self.app.ui.menubar.insertMenu(self.app.ui.menuHelp.menuAction(), m)
         self.menus.append(m)
      else:
         self.hauptmenu.addSeparator()
         m = self.hauptmenu
      GF.menue(self, m)

   # ------------------------------------------------------------------ Anzeige / display
   def _firmware_hinweis_html(self):
      """Mac-App 0.9.2: Firmware-Hinweis für den Gerätekopf als HTML ("" = keiner). Links: Archivkopie zuerst.
         0.9.2: firmware notice for the device header as HTML ("" = none). Links: archive copy first."""
      if not self.version:
         return ""
      import html as _html
      from . import firmware as _FW
      from . import texte as _T
      b = getattr(self.commobject, "b", None) or getattr(self.info, "beschreibung", None)
      h = _FW.hinweis(b, self.version, _T.sprache())
      # Mac-App 0.9.4 (nach der Testfassung): Warnhinweis, wenn die gemeldete Firmware nicht in „abgedeckt“ des
      # Treibers liegt – nur ein Hinweis, nichts wird gesperrt. / warning if the reported firmware is not covered by
      # the driver – notice only, nothing is blocked.
      ab = _FW.abdeckung(b, self.version, _T.sprache())
      warn = ("<br><span style='color:#c60'><b>%s:</b> %s</span>" % (
         _html.escape(_T.t("c_fmt094.fw_titel")), _html.escape(ab["text"]))) if ab else ""
      if not h:
         return warn
      e_ = _html.escape
      z = [e_(h["text"])]
      if h["art"] != "neuer":
         z += [e_(x) for x in (h["aenderungen"], h.get("empfehlung"), h["treiber_text"]) if x]
      z.append(e_(h["update_text"]))
      for k in ("bezug", "werkzeug", "anleitung"):
         e = h.get(k)
         if not e:
            continue
         s = "%s: %s" % (e_(_T.t("firmware_hinweis." + k)), e_(e["name"]))
         if e.get("link"):
            s += " – <a href='%s'>%s</a>" % (e_(e["link"]), e_(e["link"]))
            if e.get("archiv") and e.get("url"):
               s += " (%s: %s)" % (e_(_T.t("firmware_hinweis.original")), e_(e["url"]))
         if e.get("hinweis"):
            s += " – " + e_(e["hinweis"])
         z.append(s)
      if h.get("warnungen"):
         z.append("%s: %s" % (e_(_T.t("firmware_hinweis.warnungen")), " · ".join(e_(x) for x in h["warnungen"])))
      if h.get("rat"):
         z.append(e_(h["rat"]))
      return "<br><span style='color:#36c'><b>%s:</b> %s</span>" % (e_(_T.t("firmware_hinweis.titel")), "<br>".join(z)) + warn

   def version_anzeige(self):
      """Mac-App 0.9.3: Firmware/Seriennummer des Geräts für Kopf und Statuszeile in der Programmsprache
      („FW h2.08, Serien-Nr. …“ → „FW h2.08, serial no. …“). / firmware/serial of the device for header and
      status bar in the program language."""
      from . import texte as _T
      v = self.version or ""
      return v.replace("Serien-Nr.", _T.uebersetzen("Serien-Nr.")) if "Serien-Nr." in v else v

   def kopf_zeigen(self):
      # Mac-App 0.9.1: Kopfzeile in der Programmsprache / header line in the program language
      from . import texte as _T
      _u = _T.uebersetzen
      t = _T.t("geraet.kopf_an", name=_u(self.info.anzeigename()), port=self.port or _T.t("c_geraet.keine_schnittstelle"))
      if self.version:
         # DE: 0.9.2: „Serien-Nr.“ aus der Treiber-Kennung in der Programmsprache / EN: 0.9.2: in the program language
         t += " · " + self.version_anzeige()
      # Mac-App 0.9.2: eigener Name · Aufstellort als Zeile ÜBER den Gerätedaten (die bleiben immer sichtbar)
      # Mac app 0.9.2: own name · location as a line ABOVE the device data (which always stay visible)
      try:
         from . import geraetemerker as _GM092
         _e = _GM092.finden(self.modell, self.port, getattr(self.commobject, "seriennummer", "") or "")
         if _e and (_e.get("anzeigename") or _e.get("ort")):
            import html as _html
            t = "<b>%s</b><br>%s" % (_html.escape(_GM092.anzeige_zeilen(_e)[0]), t)
      except Exception:
         _plog.debug("Geraet.kopf_zeigen: Kopfzeile ohne gemerkten Namen", exc_info=True)
      # Mac-App 0.9.2: Firmware-Hinweis (neuere Fassung bekannt bzw. neuer als bekannt) – nur Hinweis + Links,
      # das Programm spielt nie etwas ein. / firmware notice – notice and links only, never flashes anything.
      try:
         t += self._firmware_hinweis_html()
      except Exception as _e:
         print("Firmware-Hinweis: %s" % _e, file=sys.stderr)
      tm = getattr(self, "temperatur", None)
      if tm and any(v is not None for v in tm.values()):
         # Mac-App 3.1: Temperaturen live (Kühlkörper besonders) / live temperatures
         # DE: Mac-App 0.9.3: Dezimalzeichen je Sprache (wie die Kacheln) – vorher immer Komma
         # EN: Mac app 0.9.3: decimal sign per language (like the tiles) – before always a comma
         f = lambda v: "–" if v is None else "%s °C" % _T.Zahl(v, 1).text(_T.sprache())
         t += "<br>" + _T.t("c_geraet.temperaturen", kuehler=f(tm.get("kuehler")), trafo=f(tm.get("trafo")), akku=f(tm.get("akku")))
      if getattr(self, "treibertest", None) is not None:
         t += "<br><b style='color:#c00'>%s</b>" % _T.t("c_geraet.treibertest_pause")
      if self.hinweis:
         t += "<br><span style='color:#c60'>%s</span>" % self.hinweis
      # Mac-App 0.9.1: Schreibsperre klar zeigen / show the write lock clearly
      b = getattr(self.commobject, "b", None) or getattr(self.info, "beschreibung", None)
      if b is not None and getattr(b, "ungeprueft", False):
         from . import sammlungen
         from . import texte as T
         if not sammlungen.schreiben_freigegeben(b, getattr(self.commobject, "seriennummer", "") or ""):
            t += "<br><b style='color:#c60'>%s</b>" % T.t("treiber.schreibsperre")
      if not self.info.getestet:
         t += "<br>" + _T.t("c_geraet.quelle", quelle=treiber.quelle_text(self.info.quelle))
      # Mac-App 0.8.6: Geräte merken – beim ersten Verbinden fragen, Status im Kopf
      # 0.8.6: remember devices – ask at the first connection, status in the header
      try:
         t += self._merken_pruefen()
      except Exception as e:
         print(_T.t("c_geraet.merken_fehler", fehler=e), file=sys.stderr)
      self.ui.kopf.setText(t)

   def _merken_pruefen(self):
      """Mac-App 0.8.6: Beim ersten Verbinden (Kennung gelesen) in der Merkliste eintragen; ist noch nicht
      entschieden, einmal je Sitzung nachfragen (nicht modal). Liefert den Zusatz für die Kopfzeile.
      0.8.6: at the first connection record the device; if undecided, ask once per session (non-modal)."""
      from . import texte as _T091                 # Mac-App 0.9.1: Programmsprache / program language
      from . import geraetemerker as GM
      verbunden = self.status == STAT_ENABLED and self.commthread is not None and bool(self.kennung)
      sn = getattr(self.commobject, "seriennummer", "") or ""
      if verbunden and not getattr(self, "_merk_erfasst", False):
         self._merk_erfasst = True
         kan, typen, fuehler = GM.faehigkeiten(self.commobject)
         g = GM.verbunden(self.modell, self.port, sn, name=self.name, modellname=self.info.name,
                          kennung=self.kennung, version=self.version, kanaele=len(self.kanaele) or kan,
                          akkutypen=typen, fuehler=fuehler)
         if g.get("merken") is None and not getattr(self, "_merk_gefragt", False):
            self._merk_gefragt = True
            QtCore.QTimer.singleShot(0, lambda mid=g["id"]: self._merken_fragen(mid))
      merken, mid = GM.status(self.modell, self.port, sn)
      if mid is None:
         return ""
      if merken == GM.EIGEN:
         return "<br><span style='color:#2a4'>%s</span>" % _T091.t("c_geraet.eigen_gemerkt")   # Mac-App 0.9.1
      # DE: Mac-App 0.9.2: auch diese beiden Zeilen in der Programmsprache
      # EN: Mac app 0.9.2: these two lines in the program language too
      if merken == GM.LEIH:
         return "<br><span style='color:#c60'>%s</span>" % _T091.t("c_geraet.leihgeraet")
      return "<br><span style='color:#c60'>%s</span>" % _T091.t("c_geraet.neues_geraet")

   def _merken_fragen(self, mid):
      """Fragt nach, ob ein neues Gerät gemerkt werden soll; Fehler nur ins Protokoll, nie ein Absturz.
      asks whether a new device should be remembered; errors only go to the log, never a crash."""
      try:
         from . import geraetemerker_dialog
         geraetemerker_dialog.fragen(self, mid)
      except Exception as e:
         print(_T.t("c_geraet.merken_frage_fehler", fehler=e), file=sys.stderr)

   def show_message(self, message):
      # Mac-App 0.9.2: Statusmeldung VOR dem Gerätenamen übersetzen (sonst kennt die Tabelle die Zeile nicht)
      # Mac app 0.9.2: translate the status message BEFORE the device name prefix (else the table misses the line)
      try:
         from . import texte as _T
         message = _T.uebersetzen(message)
      except Exception:
         _plog.debug("Geraet.show_message: Übersetzung", exc_info=True)
      self.message = message
      self.app.show_message(message if self.einzeln else "%s: %s" % (self.name, message))

   # ------------------------------------------------------------------ Verbindung / connection
   def enable(self):
      """Verbindung öffnen und den Abfrage-Thread starten; ohne Schnittstelle nur ein Hinweis.
      opens the connection and starts the polling thread; without a port only a hint is shown."""
      if self.status == STAT_ENABLED:
         return
      from .alcthread import cls_AlcThread
      if not self.port:
         self.show_message(_T.KText("c_geraet.keine_schnittstelle_status"))
         return
      try:
         self.commobject = treiber.oeffnen(self.modell, self.port)
         self.commobject.open()
      except Rs232Error as e:
         QtWidgets.QMessageBox.critical(self.app.ui, _T.t("c_geraet.fehler_titel"),
                                        _T.t("c_geraet.fehler_geraet", name=self.name, fehler=_T.uebersetzen(e.value)))
         return
      self.commthread = cls_AlcThread(self.ui, self.kanaele)
      self.commthread.start()
      self.status = STAT_ENABLED
      self._wache_starten()

   # DE: Mac-App 0.9.3 (elfter Windows-Test): Verbindungswache. Nach dem Anhalten des Emulators hing der Abfragefaden
   #     beim Neu-Verbinden im Schreiben, ohne jede Meldung. Die Wache prüft alle fünf Sekunden: Ist der Faden seit
   #     WACHE_S Sekunden nicht weitergekommen (kein Schnittstellenaufruf zurück) oder unerwartet beendet, meldet sie
   #     den Verbindungsverlust (Mitteilung, Statuszeile, Kacheln „nicht verbunden“) und trennt.
   # EN: 0.9.3 (eleventh Windows test): connection watchdog. After stopping the emulator the polling thread hung in
   #     a write on reconnect, without any message. Every five seconds the watchdog checks: if the thread has not
   #     advanced for WACHE_S seconds (no port call returned) or ended unexpectedly, it reports the lost connection
   #     (notification, status bar, tiles "not connected") and disconnects.
   WACHE_S = 30
   WACHE_TAKT_MS = 5000      # Prüfabstand / check interval

   def _wache_starten(self):
      """Startet (einmal) den Wach-Zeitgeber im GUI-Faden. / starts the watchdog timer (once) in the GUI thread."""
      self._wache_gemeldet = False
      if getattr(self, "_wache", None) is None:
         self._wache = QtCore.QTimer(self)
         self._wache.setInterval(self.WACHE_TAKT_MS)
         self._wache.timeout.connect(self._wache_pruefen)
      self._wache.start()

   def _wache_pruefen(self):
      """Ein Wachgang: hängender oder still beendeter Faden → Verbindungsverlust melden und trennen.
      one watchdog pass: hanging or silently ended thread → report the lost connection and disconnect."""
      t = self.commthread
      if self.status != STAT_ENABLED or t is None or self._wache_gemeldet:
         return
      still_beendet = t.isFinished() and t.running
      if not still_beendet and not t.haengt(self.WACHE_S):
         return
      from . import texte as _T
      grund = (_T.t("vm093k.da_066") if still_beendet else
               _T.t("vm093k.da_067") % self.WACHE_S)
      self.verbindung_verloren(grund)

   def verbindung_verloren(self, grund, faden_endet=False):
      """Mac-App 0.9.3: der eine Weg für jeden Verbindungsverlust (Lesefehler im Faden oder Wache): genau eine
      Mitteilung und die Statuszeile „nicht verbunden – Grund“, beides in der Programmsprache; dann trennen.
      faden_endet=True: der Abfragefaden meldet selbst und endet gleich (wie bisher do_crash_cleanup).
      0.9.3: the single path for every lost connection (read error in the thread or watchdog): exactly one
      notification and the status "nicht verbunden – reason", both in the program language; then disconnect."""
      if getattr(self, "_wache_gemeldet", False):
         return
      self._wache_gemeldet = True
      from .kachel import mitteilung
      from . import texte as _T
      grund = _T.uebersetzen(str(grund or ""))
      mitteilung(_T.t("vm093k.da_068") % self.name, _T.t("vm093k.da_069") % (self.name, grund), "fehler")
      if faden_endet:
         self.commthread = None
      self.disable()
      self.show_message(_T.t("vm093k.da_070", "de") % grund)

   def disable(self, beenden=False):
      """Verbindung trennen. beenden=True beim Programmende: kürzere Frist, kein terminate().
      Liefert True, wenn kein Thread mehr läuft. / disconnect; returns True if no thread is left running."""
      if self.status == STAT_DISABLED:
         return self.commthread is None or self.commthread.isFinished()
      fertig = True
      if getattr(self, "_wache", None) is not None:
         self._wache.stop()
      t = self.commthread
      if t is not None and not t.isFinished():
         # DE: Mac-App 0.9.3: erst kurz warten; hängt der Faden (z. B. im Lesen/Schreiben an einem angehaltenen
         #     Gegenüber), die Schnittstelle schließen – das bricht den Aufruf ab, der Faden endet still (running ist
         #     schon False) –, dann die übrige Frist. So blockiert „Neu verbinden“ nicht.
         # EN: 0.9.3: wait briefly first; if the thread hangs (e.g. reading/writing to a stopped peer), close the
         #     port – this aborts the call and the thread ends quietly (running is already False) – then the rest.
         fertig = t.finish(frist=2, beenden=beenden, hart=False)
         if not fertig:
            try:
               self.commobject.close()
            except Exception:
               pass
            fertig = t.finish(frist=(6 if beenden else 18), beenden=beenden)
      for k in self.kanaele.values():
         try:
            k.disable()            # schließt Meßdateien / closes measurement files
         except Exception:
            pass
      try:
         self.commobject.close()
      except Exception:
         pass
      self.status = STAT_DISABLED
      return fertig

   def do_Reconnect(self):
      self.disable()
      self.enable()

   def pause_commthread(self):
      if self.commthread:
         self.commthread.halt()

   def resume_commthread(self):
      if self.commthread:
         self.commthread.resume()

   def do_crash_cleanup(self):
      self.commthread = None
      self.disable()

   def aufraeumen(self):
      """Menüs und Seite entfernen (vor dem Neuaufbau). / Remove menus and page."""
      for m in self.menus:
         self.app.ui.menubar.removeAction(m.menuAction())
         m.deleteLater()
      self.menus = []
      self.ui.deleteLater()
