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
# alc7t GUI Klassen -------------------------------------------------------
#
# DE: Zweck: Fenster und Dialoge der Desktop-App – Über/Hilfe, Schnittstelle, Einstellungen mit Geräteliste,
#     Kanalanzeige, Hauptfenster und Kanalkonfiguration.
# EN: purpose: windows and dialogs of the desktop app – about/help, port, settings with device list,
#     channel display, main window and channel configuration.
#
# Changelog
# 06.02.2017 jsi
# - Ersterstellung
# 30.03.2017 jsi
# - Input Mask bei Kanalkonfiguration auf 2 Nachkommastellen begrenzt
# - Nennkapazität, Lade- und Entladestrom können nicht 0 sein
# 14.04.2017 jsi
# - Fehlermeldungen verbessert
# 14.05.2017 jsi
# - Fehlermeldungen eingedeutscht
# 20.05.2017 jsi:
# - fehlerhafter Aufruf von QMessagebox behoben
# 21.05.2017 jsi:
# - Save file dialog korrigiert, Feld Beschreibung entfernt
# 25.05.2017 jsi:
# - Bugfix Feld Beschreibung entfernt
# 21.06.2017 jsi:
# - Diagrammgröße konfigurierbar
# 06.11.2018 jsi:
# - Pause zwischen Messungen konfigurierbar
# 30.11.2022 jsi
# - PySide6 Migration
# 05.02.2024 jsi
# - removed deprecation warnings
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import glob
import sys
import re
import json
from .alcconfig import ALCCONFIG
from .alccore import *
from . import plattform   # Mac-App: Schnittstellen, Texte je System / serial ports, texts per OS
if QTBINDINGS=="PySide6":
   from PySide6 import QtCore, QtWidgets
   if HAS_WEBENGINE:
      from PySide6 import QtWebEngineWidgets
if QTBINDINGS=="PyQt5":
   from PyQt5 import QtCore, QtWidgets
   if HAS_WEBKIT:
      from PyQt5 import QtWebKitWidgets
   if HAS_WEBENGINE:
      from PyQt5 import QtWebEngineWidgets

import pyalc7t

def zahl_ah(text, grenze):
   """Mac-App: '2,3' / '2.3' / '2300' (ab grenze als mAh bzw. mA gedeutet) -> Ah bzw. A"""
   wert= float(text.strip().replace(",","."))
   if wert >= grenze:
      wert= wert/1000.0
   return wert


def zahl_feld(wert, stellen=3):
   """Mac-App 0.9.3 (fünfter Windows-Test): Zahl für ein Eingabefeld mit dem Dezimalzeichen der Programmsprache
   (Deutsch Komma, sonst Punkt); zahl_ah liest beides. / number for an input field with the decimal mark of the
   program language (German comma, otherwise point); zahl_ah reads both."""
   t= "%.*f" % (stellen, wert)
   try:
      from . import texte as _T
      if _T.sprache() != "de":
         return t
   except Exception:
      _plog.debug("zahl_feld: Zahlformat je Sprache", exc_info=True)
   return t.replace(".", ",")

#

#
# About Dialog class --------------------------------------------------------
#
def lizenz_pfad():
   """Mac-App 0.8.10: Pfad des GPL-Texts (src/LICENSE, im Paket pyalc7t/LICENSE).
   path of the GPL text (src/LICENSE, in the bundle pyalc7t/LICENSE)."""
   from . import texte as T
   return T.lizenz_pfad()


def lizenz_zeigen(parent=None):
   """GPL-Text in einem Fenster zeigen (nur lesen). / show the GPL text in a window (read-only)."""
   from . import texte as T
   d = QtWidgets.QDialog(parent)
   d.setWindowTitle(T.t("allgemein.lizenz"))
   d.resize(640, 620)
   v = QtWidgets.QVBoxLayout(d)
   v.addWidget(QtWidgets.QLabel(T.t("allgemein.lizenz_text")))
   tx = QtWidgets.QPlainTextEdit()
   tx.setReadOnly(True)
   from PySide6 import QtGui
   f = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont)
   tx.setFont(f)
   tx.setPlainText(T.lizenz_text())
   v.addWidget(tx, 1)
   b = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
   b.rejected.connect(d.reject); b.accepted.connect(d.accept)
   v.addWidget(b)
   d.exec()


class cls_AboutWindow(QtWidgets.QDialog):
   """Über-Fenster mit Version, Mitwirkenden und Lizenzknopf. / about window with version, credits and licence button."""

   def __init__(self,version):
      """Baut Text, Versionsangaben (Programm, Python, Qt) und Knöpfe auf.
      builds the text, version details (program, Python, Qt) and buttons."""
      super().__init__()
      if QTBINDINGS=="PySide6":
         self.qtversion=QtCore.__version__
      if QTBINDINGS=="PyQt5":
         self.qtversion=QtCore.QT_VERSION_STR

      self.pyversion=str(sys.version_info.major)+"."+str(sys.version_info.minor)+"."+str(sys.version_info.micro)
      from . import texte as _T0
      self.setWindowTitle(_T0.t("allgemein.ueber"))
      self.vlayout = QtWidgets.QVBoxLayout()
      self.setLayout(self.vlayout)
      self.view = QtWidgets.QLabel()
      self.view.setFixedWidth(520)
      self.view.setWordWrap(True)
      self.view.setTextFormat(QtCore.Qt.RichText)
      # Mac-App 0.9.2: Links (Ursprung) öffnen sich erst auf Klick im Browser – kein Netz ohne Zutun.
      # 0.9.2: links (origin) open in the browser only when clicked – no network without user action.
      self.view.setOpenExternalLinks(True)
      # Mac-App: Texte je System (Mac unverändert) / texts per OS (Mac unchanged)
      _sys= plattform.systemname()
      # Mac-App 0.9.2: gemeinsamer Über-Text (Dank und Ursprung mit Links, Beta, Prüfstand) aus ueber.py, in der
      # Programmsprache; der alte deutsche Funktionsüberblick unten wird nicht mehr gezeigt.
      # 0.9.2: shared about text (thanks and origin with links, beta, test status) from ueber.py in the program
      # language; the old German feature overview below is no longer shown.
      from . import ueber as _UE
      _neu = _UE.html_text(None, T.kennung("%s · pyalc7t %s · Python %s · Qt %s") % (_sys, version, self.pyversion,
                                                                          self.qtversion))
      # Mac-App 0.9.3.1: der alte, sofort überschriebene deutsche Funktionsüberblick ist entfernt (toter Text).
      # 0.9.3.1: the old German feature overview, overwritten at once, is removed (dead text).
      self.view.setText(_neu)


      self.button = QtWidgets.QPushButton('OK')
      self.button.setFixedWidth(60)
      self.button.clicked.connect(self.do_exit)
      # Mac-App 3.0: Programmsymbol über dem Text / program icon above the text
      try:
         from PySide6 import QtGui as _QtGui
         _pm = _QtGui.QPixmap(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons", "programmsymbol.png"))
         if not _pm.isNull():
            _bild = QtWidgets.QLabel()
            _bild.setPixmap(_pm.scaled(96, 96, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
            self.vlayout.addWidget(_bild, 0, QtCore.Qt.AlignHCenter)
      except Exception:
         _plog.debug("cls_AboutWindow.__init__: nur Programmsymbol im Über-Fenster", exc_info=True)
      self.vlayout.addWidget(self.view)
      self.hlayout = QtWidgets.QHBoxLayout()
      # Mac-App 0.8.10: GPL-Text erreichbar / GPL text reachable
      from . import texte as _T
      self.lizenzknopf = QtWidgets.QPushButton(_T.t("allgemein.lizenz") + " …")
      self.lizenzknopf.clicked.connect(lambda: lizenz_zeigen(self))
      self.hlayout.addWidget(self.lizenzknopf)
      self.hlayout.addStretch(1)
      self.hlayout.addWidget(self.button)
      self.vlayout.addLayout(self.hlayout)

   def do_exit(self):
      self.hide()

#
# Help Dialog class ----------------------------------------------------------
#
class HelpError(Exception):
   """Fehler beim Öffnen der Hilfe. / error when opening the help."""
   def __init__(self,value):
      self.value=value
   def __str__(self):
      return repr(self.value)

class cls_HelpWindow(QtWidgets.QDialog):
   """Hilfefenster mit HTML-Betrachter und Zurück/Vor/Inhalt. / help window with HTML viewer and back/forward/contents."""
   def __init__(self,parent=None):
      """Wählt WebKit, WebEngine oder (Mac-App) den schlanken QTextBrowser und baut die Knöpfe auf.
      picks WebKit, WebEngine or (Mac app) the lightweight QTextBrowser and builds the buttons."""
#
      super().__init__()
      self.setWindowTitle(APP_NAME+T.t("c_alcwidgets.hilfe"))

      self.vlayout = QtWidgets.QVBoxLayout()
      self.setLayout(self.vlayout)
      if HAS_WEBKIT:
         self.view = QtWebKitWidgets.QWebView()
      if HAS_WEBENGINE:
         self.view = QtWebEngineWidgets.QWebEngineView()
      if not HAS_WEBENGINE and not HAS_WEBKIT:
         # Mac-App: schlanker HTML-Betrachter statt WebEngine
         # Mac app: lightweight HTML viewer instead of WebEngine; back/load are mapped to QTextBrowser methods
         self.view = QtWidgets.QTextBrowser()
         self.view.setOpenExternalLinks(True)
         self.view.back = self.view.backward
         self.view.load = self.view.setSource
         self.setMinimumHeight(600)
      self.view.setMinimumWidth(600)
      self.vlayout.addWidget(self.view)
      self.buttonExit = QtWidgets.QPushButton(T.t("knopf.schliessen"))
      self.buttonExit.clicked.connect(self.do_exit)
      self.buttonBack = QtWidgets.QPushButton(T.t("c_alcwidgets.zurueck"))
      self.buttonForward = QtWidgets.QPushButton(T.t("c_alcwidgets.vor"))
      self.buttonInhalt = QtWidgets.QPushButton(T.t("c_alcwidgets.inhalt"))
      # 0.9.0: Inhalt = Bedienungsanleitung in der Programmsprache / contents = user manual in the program language
      self.buttonInhalt.clicked.connect(lambda: self.loadDocument("bedienung", __import__("pyalc7t.pyalc7tmain", fromlist=["x"]).hilfe_datei()))
      self.hlayout = QtWidgets.QHBoxLayout()
      self.hlayout.addWidget(self.buttonBack)
      self.hlayout.addWidget(self.buttonForward)
      self.hlayout.addWidget(self.buttonInhalt)
      self.hlayout.addStretch(1)
      self.hlayout.addWidget(self.buttonExit)
      self.vlayout.addLayout(self.hlayout)
      if True:
         self.buttonBack.clicked.connect(self.do_back)
         self.buttonForward.clicked.connect(self.do_forward)

   def do_exit(self):
      self.hide()

   def do_back(self):
      self.view.back()

   def do_forward(self):
      self.view.forward()

   def loadDocument(self,subdir,document):
      """Hilfeseite aus dem Ordner Manual laden; ein Anker „#…“ wird getrennt und angesprungen.
      loads a help page from the Manual folder; an anchor "#…" is split off and scrolled to."""
      if subdir=="":
         docpath=os.path.join(os.path.dirname(pyalc7t.__file__),"Manual",document)
      else:
         docpath=os.path.join(os.path.dirname(pyalc7t.__file__),"Manual",subdir,document)
      anker=""
      if "#" in docpath:
         docpath, anker = docpath.split("#", 1)
      docpath=re.sub("//","/",docpath,1)
      url= QtCore.QUrl.fromLocalFile(docpath)
      if anker:
         url.setFragment(anker)
      self.view.load(url)
      if anker and isinstance(self.view, QtWidgets.QTextBrowser):
         self.view.scrollToAnchor(anker)

#
#  TTy  Dialog class ----------------------------------------------------------
#
class cls_TtyWindow(QtWidgets.QDialog):
   """Dialog zur Wahl der seriellen Schnittstelle. / dialog for choosing the serial port."""

   def __init__(self, parent=None):
      """Füllt die Auswahl mit den Schnittstellen des Systems; eigene Eingabe ist möglich.
      fills the box with the system's ports; typing an own entry is possible."""
      super().__init__()

      self.setWindowTitle(T.t("c_alcwidgets.serielle_schnittstelle"))
      self.vlayout= QtWidgets.QVBoxLayout()
      self.setLayout(self.vlayout)

      self.label= QtWidgets.QLabel()
      self.label.setText(T.t("c_alcwidgets.serielle_schnittstelle_auswaehlen_eingeb"))
      self.label.setAlignment(QtCore.Qt.AlignCenter)

      self.__ComboBox__ = QtWidgets.QComboBox()
      self.__ComboBox__.setEditable(True)
      # Mac-App 0.9.0: Schnittstellennamen nie übersetzen (Text kommt über editTextChanged) / never translate ports
      self.__ComboBox__.setProperty("akku_roh", True)

#
#     Mac-App: Schnittstellen je System aus plattform.py – Mac /dev/cu.* (wie bisher), Windows COMx
#     (Registry + pyserial), Linux /dev/ttyUSB*, /dev/ttyACM*, echte /dev/ttyS*
#     Mac app: ports per OS from plattform.py – Mac /dev/cu.* (as before), Windows COMx, Linux ttyUSB/ttyACM/ttyS
#
      beschreibung= {} if plattform.ist_mac() else plattform.port_beschreibungen()
      for port in plattform.serielle_ports():
         self.__ComboBox__.addItem( port, port )
         if beschreibung.get(port):
            # Windows/Linux: Adaptername als Tooltip (z. B. „USB-Serial Controller“) / adapter name as tooltip
            self.__ComboBox__.setItemData(self.__ComboBox__.count()-1, beschreibung[port], QtCore.Qt.ToolTipRole)

      self.__ComboBox__.activated[int].connect(self.combobox_choosen)
      self.__ComboBox__.editTextChanged.connect(self.combobox_textchanged)
      self.buttonBox = QtWidgets.QDialogButtonBox()
      self.buttonBox.setStandardButtons(QtWidgets.QDialogButtonBox.Cancel|QtWidgets.QDialogButtonBox.Ok)
      self.buttonBox.setCenterButtons(True)
      self.buttonBox.accepted.connect(self.do_ok)
      self.buttonBox.rejected.connect(self.do_cancel)
      self.vlayout.addWidget(self.label)
      self.vlayout.addWidget(self.__ComboBox__)
      self.hlayout = QtWidgets.QHBoxLayout()
      self.hlayout.addWidget(self.buttonBox)
      self.vlayout.addWidget(self.buttonBox)
      self.__device__= ""

   def do_ok(self):
      """OK: ohne Auswahl den eingegebenen Text nehmen; leer bleibt der Dialog offen.
      OK: without a selection take the typed text; if empty the dialog stays open."""
      if not isinstance(self.__device__,str) or self.__device__=="":
         self.__device__= self.__ComboBox__.currentText()
         if self.__device__=="":
            return
      super().accept()

   def do_cancel(self):
      super().reject()


   def combobox_textchanged(self, device):
      self.__device__= device

   def combobox_choosen(self, index):
      # Mac-App: activated[int] liefert den Index, nicht den Namen
      # Mac app: activated[int] delivers the index, not the name
      self.__device__= self.__ComboBox__.itemText(index)

   def getDevice(self):
      return self.__device__

   @staticmethod
   def getTtyDevice(parent=None):
      """Dialog zeigen und die gewählte Schnittstelle liefern, bei Abbruch "". / shows the dialog, returns the port or ""."""
      dialog= cls_TtyWindow(parent)
      result= dialog.exec()
      if result== QtWidgets.QDialog.Accepted:
         return dialog.getDevice()
      else:
         return ""
#
# alc7t Konfigurations dialog
#
class cls_AlcConfigWindow(QtWidgets.QDialog):
   """Einstellungsdialog: Geräteliste, Arbeitsordner, gnuplot, Diagrammgröße, Pause und weitere Optionen.
   settings dialog: device list, working folder, gnuplot, plot size, pause and further options."""

   def __init__(self, parent):
      """Liest die aktuellen Einstellungen und baut alle Gruppen des Dialogs auf.
      reads the current settings and builds all groups of the dialog."""
      super().__init__()
      self.__name__=parent.name
      self.__parent__=parent
      self.__tty__= ALCCONFIG.get(self.__name__,"tty")
      self.__workdir__= ALCCONFIG.get(self.__name__,"workdir")
      self.__gnuplot__= ALCCONFIG.get(self.__name__,"gnuplot")
      self.__plotsize__= ALCCONFIG.get(self.__name__,"plotsize")
      self.__delay__= ALCCONFIG.get(self.__name__,"delay")


      self.win = QtWidgets.QWidget()
      self.setWindowTitle(APP_NAME+T.t("c_alcwidgets.einstellungen_2"))
      self.vbox0= QtWidgets.QVBoxLayout()
      # DE: Mac-App 0.9.2: Inhalt in einem Rollbereich, OK/Abbrechen bleiben darunter immer sichtbar; so paßt der
      #     Dialog auch auf kleine Bildschirme, und lange (umbrochene) Hinweise werden nicht abgeschnitten.
      # EN: Mac app 0.9.2: content inside a scroll area, OK/Cancel always visible below it; so the dialog also fits
      #     small screens and long (wrapped) notes are not cut off.
      self._aussen= QtWidgets.QVBoxLayout(self)
      self._innen= QtWidgets.QWidget()
      self._innen.setLayout(self.vbox0)
      self._roll= QtWidgets.QScrollArea()
      self._roll.setWidgetResizable(True)
      self._roll.setFrameShape(QtWidgets.QFrame.NoFrame)
      self._roll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
      self._roll.setWidget(self._innen)
      self._aussen.addWidget(self._roll, 1)
#
#     Mac-App 3.0: Ladegeräte (je Gerät Modell, Schnittstelle, Name) statt einer einzelnen Schnittstelle
#     chargers (model, port, name per device) instead of a single port
#
      from . import treiber
      from .geraet import geraeteliste
      self.gboxtty= QtWidgets.QGroupBox()
      self.gboxtty.setFlat(True)
      self.gboxtty.setTitle(T.t("c_alcwidgets.ladegeraete"))
      self.vboxgboxt= QtWidgets.QVBoxLayout()
      self.gboxtty.setLayout(self.vboxgboxt)
      self.lbltty=QtWidgets.QLabel(self.__tty__)    # bleibt für Altaufrufer, unsichtbar / kept, hidden
      self.lbltty.hide()
      self.tab_geraete= QtWidgets.QTableWidget(0, 3)
      self.tab_geraete.setHorizontalHeaderLabels([T.t("w_einr.modell"), T.t("c_alcwidgets.schnittstelle"),
                                                  T.t("c_alcwidgets.name_frei")])
      self.tab_geraete.horizontalHeader().setStretchLastSection(True)
      self.tab_geraete.verticalHeader().setVisible(True)
      self.tab_geraete.setMinimumWidth(620)
      self.tab_geraete.setMinimumHeight(120)
      self.vboxgboxt.addWidget(self.tab_geraete)
      self._modelle= treiber.modelle()
      for e in geraeteliste():
         self._geraet_zeile(e)
      self.hboxtty= QtWidgets.QHBoxLayout()
      for text, fn in ((T.KText("w_einr.geraet_dazu"), self._geraet_neu), (T.KText("c_alcwidgets.entfernen"), self._geraet_weg),
                       (T.KText("c_alcwidgets.schnittstelle_waehlen"),
                        self.do_config_Interface), (T.KText("c_alcwidgets.suchen"), self._geraet_suchen),
                       (T.KText("c_alcwidgets.treiberdateien_2"), self._treiberdateien)):
         b= QtWidgets.QPushButton(text); b.clicked.connect(fn); self.hboxtty.addWidget(b)
      self.hboxtty.addStretch(1)
      self.vboxgboxt.addLayout(self.hboxtty)
      self.lblmodell= QtWidgets.QLabel()
      self.lblmodell.setWordWrap(True)
      self.lblmodell.setStyleSheet("color: gray")
      self.vboxgboxt.addWidget(self.lblmodell)
      self.tab_geraete.currentCellChanged.connect(lambda *a: self._modellinfo())
      self.vbox0.addWidget(self.gboxtty)
#
#     Working Directory
#
      self.gboxw = QtWidgets.QGroupBox()
      self.gboxw.setFlat(True)
      self.gboxw.setTitle(T.t("c_alcwidgets.arbeitsverzeichnis"))
      self.vboxgboxw= QtWidgets.QVBoxLayout()
      self.gboxw.setLayout(self.vboxgboxw)
      self.hboxwdir= QtWidgets.QHBoxLayout()
      self.lblwdir=QtWidgets.QLabel()
      self.lblwdir.setText(self.__workdir__)
      self.hboxwdir.addWidget(self.lblwdir)
      self.hboxwdir.setAlignment(self.lblwdir,QtCore.Qt.AlignLeft)
      self.hboxwdir.addStretch(1)
      self.butwdir=QtWidgets.QPushButton()
      self.butwdir.setText(T.t("w_konto.aendern"))
      self.butwdir.pressed.connect(self.do_config_Workdir)
      self.hboxwdir.addWidget(self.butwdir)
      self.hboxwdir.setAlignment(self.butwdir,QtCore.Qt.AlignRight)
      self.vboxgboxw.addLayout(self.hboxwdir)
      self.vbox0.addWidget(self.gboxw)
#
#     Messwert delay
#
      self.gboxd = QtWidgets.QGroupBox()
      self.gboxd.setFlat(True)
      self.gboxd.setTitle(T.t("c_alcwidgets.wartezeit_zwischen_messungen"))
      self.spindelay=QtWidgets.QSpinBox()
      self.spindelay.setMinimum(0)
      self.spindelay.setMaximum(5)
      self.spindelay.setValue(self.__delay__)
      self.hboxd= QtWidgets.QHBoxLayout()
      self.hboxd.addStretch(1)
      self.hboxd.addWidget(self.spindelay)
      self.hboxd.addStretch(1)
      self.gboxd.setLayout(self.hboxd)
      self.vbox0.addWidget(self.gboxd)
#
#     Gnuplot Path
#
      self.gboxg = QtWidgets.QGroupBox()
      self.gboxg.setFlat(True)
      self.gboxg.setTitle(T.t("c_alcwidgets.gnuplot_pfad"))
      self.vboxgboxg= QtWidgets.QVBoxLayout()
      self.gboxg.setLayout(self.vboxgboxg)
      self.hboxgdir= QtWidgets.QHBoxLayout()
      self.lblgdir=QtWidgets.QLabel()
      self.lblgdir.setText(self.__gnuplot__)
      self.hboxgdir.addWidget(self.lblgdir)
      self.hboxgdir.setAlignment(self.lblwdir,QtCore.Qt.AlignLeft)
      self.hboxgdir.addStretch(1)
      self.butgdir=QtWidgets.QPushButton()
      self.butgdir.setText(T.t("w_konto.aendern"))
      self.butgdir.pressed.connect(self.do_config_Gnuplot)
      self.hboxgdir.addWidget(self.butgdir)
      self.hboxgdir.setAlignment(self.butwdir,QtCore.Qt.AlignRight)
      self.vboxgboxg.addLayout(self.hboxgdir)
      self.vbox0.addWidget(self.gboxg)
      self.gboxg.setVisible(False)   # Mac-App: Diagramm eingebaut, gnuplot entfällt
#
#     Plotsize
#
      self.gboxp = QtWidgets.QGroupBox()
      self.gboxp.setFlat(True)
      self.gboxp.setTitle(T.t("c_alcwidgets.diagrammgroesse"))
      self.spinplotsize=QtWidgets.QSpinBox()
      self.spinplotsize.setMinimum(300)
      self.spinplotsize.setMaximum(600)
      self.spinplotsize.setValue(self.__plotsize__)
      self.hboxp= QtWidgets.QHBoxLayout()
      self.hboxp.addStretch(1)
      self.hboxp.addWidget(self.spinplotsize)
      self.hboxp.addStretch(1)
      self.gboxp.setLayout(self.hboxp)
      self.vbox0.addWidget(self.gboxp)
#
#     Mac-App: Sicherung der Akku-Datenbank und LSD-Prüfung (eigener Dialog, ohne Neuverbindung)
#
      self.gboxs = QtWidgets.QGroupBox()
      self.gboxs.setFlat(True)
      self.gboxs.setTitle("Akku-Datenbank")
      self.hboxs= QtWidgets.QHBoxLayout()
      self.hboxs.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.sicherung_export_import_lsd")))
      self.hboxs.addStretch(1)
      self.butsich= QtWidgets.QPushButton(T.t("c_alcwidgets.einstellungen"))
      def _sich():
         from .sicherung import EinstellungenDialog
         EinstellungenDialog(self).exec()
      self.butsich.clicked.connect(_sich)
      self.hboxs.addWidget(self.butsich)
      self.gboxs.setLayout(self.hboxs)
      self.vbox0.addWidget(self.gboxs)
#
#     Mac-App 3.3: Mitteilungen (je Art, Ton), Lager-Erinnerung je Chemie, Alterungswarnung
#     notifications (per kind, sound), storage reminder per chemistry, ageing warning
#
      self.gboxm = QtWidgets.QGroupBox()
      self.gboxm.setFlat(True)
      self.gboxm.setTitle(T.t("c_alcwidgets.mitteilungen_erinnerungen"))
      hm = QtWidgets.QHBoxLayout()
      hm.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.mitteilungen_ton_lager_erinnerung")))
      hm.addStretch(1)
      bm = QtWidgets.QPushButton(T.t("c_alcwidgets.einstellen"))
      def _hinw():
         from . import hinweise
         hinweise.Dialog(self).exec()
      bm.clicked.connect(_hinw)
      hm.addWidget(bm)
      self.gboxm.setLayout(hm)
      self.vbox0.addWidget(self.gboxm)
#
#     Mac-App 0.8.10: Sprache der Oberfläche (Deutsch/English/wie das System), gilt nach dem Neustart
#     UI language (German/English/same as the system), applies after restart
#
      from . import texte as _T
      self.gboxspr = QtWidgets.QGroupBox()
      self.gboxspr.setFlat(True)
      self.gboxspr.setTitle("Sprache / Language")
      hs = QtWidgets.QHBoxLayout()
      self.cb_sprache = QtWidgets.QComboBox()
      self.cb_sprache.addItem("%s / %s" % T.beide("c_alcwidgets.wie_system"), "system")
      # Mac-App 0.9.1: Sprachen aus den vorhandenen Sprachordnern texte/<code>/ / languages from the language folders
      for _code, _name in _T.sprachen_liste(_T.sprache()):
         self.cb_sprache.addItem(_name, _code)
      self.cb_sprache.setCurrentIndex(max(0, self.cb_sprache.findData(_T.einstellung())))
      hs.addWidget(self.cb_sprache)
      hs.addWidget(QtWidgets.QLabel("%s / %s" % T.beide("c_alcwidgets.gilt_nach_neustart")))
      hs.addStretch(1)
      self.gboxspr.setLayout(hs)
      self.vbox0.addWidget(self.gboxspr)
#
#     Mac-App 3.4: Sammlungen aus dem Internet – Einwilligung (ab Werk aus) und Quelle
#     collections from the internet – consent (off by default) and source
#
      from . import sammlungen
      self.gboxs= QtWidgets.QGroupBox()
      self.gboxs.setTitle(T.t("c_alcwidgets.sammlungen_akkuvorlagen_ladetreiber"))
      fs= QtWidgets.QFormLayout()
      self.cb_sammlungen= QtWidgets.QCheckBox(T.t("c_alcwidgets.sammlungen_aktualisieren_darf_knopfdruck"))
      self.cb_sammlungen.setChecked(sammlungen.einwilligung())
      fs.addRow(self.cb_sammlungen)
      self.le_sammlungsquelle= QtWidgets.QLineEdit(sammlungen.quelle())
      self.le_sammlungsquelle.setToolTip(T.t("c_alcwidgets.github_archiv_zip_adresse"))
      fs.addRow(T.t("c_alcwidgets.quelle"), self.le_sammlungsquelle)
      # Mac-App 3.5.1: optionaler Basisordner des Datenblatt-Archivs (ab Werk leer, nur lesen, kein Netz)
      # optional base folder of the data sheet archive (empty by default, read only, no network)
      from . import akkukatalog
      zdb = QtWidgets.QHBoxLayout()
      self.le_datenblatt = QtWidgets.QLineEdit(akkukatalog.datenblatt_basis())
      self.le_datenblatt.setPlaceholderText(T.t("c_alcwidgets.leer_aus"))
      self.le_datenblatt.setToolTip(T.t("c_alcwidgets.datenblatt_ordner_tip",
                                        pfad=T.kennung("Ladegeräte und Akkus/_Akkus/…")))
      kdb = QtWidgets.QPushButton(T.t("c_alcwidgets.waehlen"))
      def _db_waehlen():
         """Basisordner des Datenblatt-Archivs wählen. / chooses the base folder of the data sheet archive."""
         d = QtWidgets.QFileDialog.getExistingDirectory(self, T.t("c_alcwidgets.basisordner_datenblatt_archivs"),
                                                        self.le_datenblatt.text())
         if d:
            self.le_datenblatt.setText(d)
      kdb.clicked.connect(_db_waehlen)
      zdb.addWidget(self.le_datenblatt, 1); zdb.addWidget(kdb)
      fs.addRow("Datenblatt-Archiv:", zdb)
      self.gboxs.setLayout(fs)
      self.vbox0.addWidget(self.gboxs)
#
#     ok/cancel buttons
#

      self.buttonBox = QtWidgets.QDialogButtonBox()
      self.buttonBox.setStandardButtons(QtWidgets.QDialogButtonBox.Cancel|QtWidgets.QDialogButtonBox.Ok)
      self.buttonBox.setCenterButtons(True)
      self.buttonBox.accepted.connect(self.do_ok)
      self.buttonBox.rejected.connect(self.do_cancel)
      self.hlayout = QtWidgets.QHBoxLayout()
      self.hlayout.addWidget(self.buttonBox)
      self._aussen.addLayout(self.hlayout)
      self._groesse_anpassen()

   def _groesse_anpassen(self):
      """Mac-App 0.9.2: Dialoggröße = Inhalt, höchstens 90 % des freien Bildschirms (Rest rollt).
      Mac app 0.9.2: dialog size = content, at most 90 % of the available screen (the rest scrolls)."""
      self._innen.adjustSize()
      inhalt= self._innen.sizeHint()
      rand= self._aussen.contentsMargins()
      knopf= self.hlayout.sizeHint().height() + self._aussen.spacing()
      b= inhalt.width() + rand.left() + rand.right() + self._roll.verticalScrollBar().sizeHint().width() + 4
      h= inhalt.height() + rand.top() + rand.bottom() + knopf + 4
      schirm= (self.screen() or QtWidgets.QApplication.primaryScreen()).availableGeometry()
      self.resize(min(b, int(schirm.width() * 0.9)), min(h, int(schirm.height() * 0.9)))

   # ------------------------------------------------------------------ Mac-App 3.0: Geräteliste
   def _geraet_zeile(self, e):
      """Eine Zeile der Gerätetabelle anlegen: Modellauswahl, Schnittstelle, freier Name.
      adds one row of the device table: model box, port, free name."""
      r= self.tab_geraete.rowCount()
      self.tab_geraete.insertRow(r)
      cb= QtWidgets.QComboBox()
      for m in self._modelle:
         cb.addItem(m.anzeigename(), m.schluessel)
      cb.setCurrentIndex(max(0, cb.findData(e.get("modell", "alc7000"))))
      cb.currentIndexChanged.connect(lambda *a: self._modellinfo())
      self.tab_geraete.setCellWidget(r, 0, cb)
      self.tab_geraete.setItem(r, 1, QtWidgets.QTableWidgetItem(e.get("port", "")))
      self.tab_geraete.setItem(r, 2, QtWidgets.QTableWidgetItem(e.get("name", "")))
      self.tab_geraete.resizeColumnToContents(0)

   def _geraet_neu(self):
      """Neue leere Gerätezeile anhängen (höchstens 9 Geräte). / appends a new empty device row (at most 9 devices)."""
      if self.tab_geraete.rowCount() >= 9:
         return
      self._geraet_zeile(dict(modell="alc8500-2", port="", name=""))
      self.tab_geraete.setCurrentCell(self.tab_geraete.rowCount()-1, 1)

   def _geraet_suchen(self):
      # Mac-App 3.1: Gerätesuche über USB-Kennungen / device search via USB ids
      from . import geraetesuche
      belegt= [e.get("port") for e in geraeteliste()]
      erg= geraetesuche.dialog(self, belegt)
      if not erg:
         return
      port, modell= erg
      r= self.tab_geraete.currentRow()
      if r < 0:
         self._geraet_neu(); r= self.tab_geraete.rowCount()-1
      cb= self.tab_geraete.cellWidget(r, 0)
      cb.setCurrentIndex(max(0, cb.findData(modell)))
      self.tab_geraete.setItem(r, 1, QtWidgets.QTableWidgetItem(port))
      self._modellinfo()

   def _treiberdateien(self):
      """Mac-App 3.1: zeigt die Treiberdateien, öffnet den eigenen Ordner, lädt neu und zeigt Fehler.
      shows the driver files, opens the own folder, reloads and shows errors."""
      from . import treiberdatei, treiber
      d= QtWidgets.QDialog(self); d.setWindowTitle(T.t("c_alcwidgets.treiberdateien"))
      lay= QtWidgets.QVBoxLayout(d)
      ordner= treiberdatei.eigener_ordner()
      lay.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.eigene_ladetreiber_ladetreiber_aeltere") % ordner))
      txt= QtWidgets.QTextBrowser(); lay.addWidget(txt)
      def zeigen(neu=False):
         """Liste der geladenen Treiber und Fehler zeigen; neu=True liest alle Dateien neu ein.
         shows the list of loaded drivers and errors; neu=True rereads all files."""
         bs, fehler= treiberdatei.alle(neu)
         z= [T.t("c_alcwidgets.geladen_kopf")]
         herk = {"eigen": T.t("c_alcwidgets.herkunft_eigen"), "eingebaut": T.t("c_alcwidgets.herkunft_eingebaut"),
                 "sammlung": T.t("c_alcwidgets.herkunft_sammlung")}
         for b in bs:
            # Mac-App 3.6: Stand der Gegenprüfung / cross-check level
            # DE: Mac-App 0.9.3.1 (erster Windows-Test): in der Programmsprache / EN: in the program language
            gp = T.uebersetzen(b.gegenprueft_text()) if hasattr(b, "gegenprueft_text") else ""
            z.append(T.t("c_alcwidgets.treiber_zeile") % (b.name, b.schluessel, herk.get(b.herkunft, b.herkunft),
                                                                          T.t("c_alcwidgets.ungeprueft") if b.ungeprueft else "",
                                                                          "" if b.getestet else T.t("c_alcwidgets.ungetestet"), b.kanaele,
                                                                          (", " + gp) if gp else ""))
         z.append("</ul>")
         if fehler:
            z.append(T.t("c_alcwidgets.fehler_kopf"))
            for f in fehler:
               z.append("<li><pre>%s</pre></li>" % str(f).replace("&", "&amp;").replace("<", "&lt;"))
            z.append("</ul>")
         else:
            z.append(T.t("c_alcwidgets.keine_fehler"))
         txt.setHtml("".join(z))
         if neu:
            treiber.modelle(True)
            self._modelle= treiber.modelle()
      zeigen()
      hb= QtWidgets.QHBoxLayout()
      b1= QtWidgets.QPushButton(T.t("c_alcwidgets.ordner_oeffnen"))
      def oeffnen():
         """Eigenen Treiberordner anlegen und im Finder öffnen. / creates the own driver folder and opens it in Finder."""
         os.makedirs(ordner, exist_ok=True)
         from PySide6 import QtGui as _QtGui
         _QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(ordner))
      b1.clicked.connect(oeffnen)
      b2= QtWidgets.QPushButton(T.t("c_alcwidgets.neu_laden")); b2.clicked.connect(lambda: zeigen(True))
      b3= QtWidgets.QPushButton(T.t("knopf.schliessen")); b3.clicked.connect(d.accept)
      # Mac-App 3.4: Ladetreiber exportieren/importieren / export/import drivers
      b4= QtWidgets.QPushButton(T.t("c_alcwidgets.exportieren"))
      m4= QtWidgets.QMenu(b4)
      m4.addAction(T.t("c_alcwidgets.als_datei_ladetreiber"), lambda: self._treiber_export(d, "datei"))
      m4.addAction(T.t("c_alcwidgets.teilen_airdrop_mail"), lambda: self._treiber_export(d, "teilen", b4))
      m4.addAction(T.t("c_alcwidgets.per_mail_senden"), lambda: self._treiber_export(d, "mail"))
      m4.addAction(T.t("c_alcwidgets.pruefung_einreichen"), lambda: self._treiber_export(d, "einreichen"))
      b4.setMenu(m4)
      def assistent():
         """Treiber-Assistent öffnen; nach dem Speichern die Liste neu laden. / opens the driver assistant, reloads after saving."""
         from . import treiberassistent
         if treiberassistent.Assistent(d).exec():
            zeigen(True)
      b6= QtWidgets.QPushButton("Treiber-Assistent …"); b6.clicked.connect(assistent)
      def importieren():
         """Ladetreiber-Datei wählen und über austausch.oeffnen übernehmen. / picks a driver file and imports it."""
         pfad, _f= QtWidgets.QFileDialog.getOpenFileName(d, T.t("c_alcwidgets.ladetreiber_importieren"), os.path.expanduser("~"),
                                                          T.t("c_alcwidgets.ladetreiber_ladetreiber_toml"))
         if pfad:
            from . import austausch
            if austausch.oeffnen(d, pfad):
               zeigen(True)
      b5= QtWidgets.QPushButton(T.t("c_alcwidgets.importieren")); b5.clicked.connect(importieren)
      for b in (b1, b2, b5, b4, b6): hb.addWidget(b)
      hb.addStretch(1); hb.addWidget(b3); lay.addLayout(hb)
      d.resize(620, 420)
      d.exec()

   def _treiber_export(self, parent, wie="datei", knopf=None):
      """Mac-App 3.4: einen Treiber als .ladetreiber speichern, teilen, mailen oder einreichen; basiert_auf
      erhalten oder aufgelöst. / save, share, mail or submit one driver; keep or resolve basiert_auf."""
      from . import treiberdatei
      bs= treiberdatei.alle()[0]
      d= QtWidgets.QDialog(parent)
      d.setWindowTitle({"datei": T.t("c_alcwidgets.ladetreiber_exportieren"), "teilen": T.t("c_alcwidgets.treiber_teilen"), "mail": T.t("c_alcwidgets.treiber_mail"),
                        "einreichen": T.t("c_alcwidgets.treiber_einreichen")}[wie])
      form= QtWidgets.QFormLayout(d)
      cb= QtWidgets.QComboBox()
      for b in bs:
         cb.addItem("%s (%s)" % (b.name, b.schluessel), b.schluessel)
      form.addRow(T.t("c_alcwidgets.treiber"), cb)
      r1= QtWidgets.QRadioButton(T.t("c_alcwidgets.basiert_erhalten_kleine_datei"))
      r2= QtWidgets.QRadioButton(T.t("c_alcwidgets.basiert_aufloesen_eigenstaendige_datei"))
      r1.setChecked(True)
      form.addRow(r1); form.addRow(r2)
      info= QtWidgets.QLabel(); info.setStyleSheet("color:gray"); info.setWordWrap(True); form.addRow(info)
      def gewechselt(*a):
         """Wahl „basiert_auf erhalten/auflösen“ nur bei abgeleiteten Treibern anbieten.
         offers the choice "keep/resolve basiert_auf" only for derived drivers."""
         b= treiberdatei.beschreibung(cb.currentData())
         hat= bool(b and b.daten.get("basis"))
         r1.setEnabled(hat); r2.setEnabled(hat)
         info.setText((T.t("c_alcwidgets.basiert") % b.daten["basis"]) if hat else T.t("c_alcwidgets.dieser_treiber_schon_eigenstaendig"))
      cb.currentIndexChanged.connect(gewechselt); gewechselt()
      bb= QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); form.addRow(bb)
      if d.exec() != QtWidgets.QDialog.Accepted:
         return
      b= treiberdatei.beschreibung(cb.currentData())
      aufl= r2.isChecked() and r2.isEnabled()
      if wie != "datei":
         from . import einreichen
         try:
            if wie == "einreichen":
               einreichen.einreichen_dialog(parent, "ladetreiber", treiberdatei.export_text(b, aufl), b.schluessel)
               return
            ziel= treiberdatei.exportieren(b, os.path.join(einreichen.tauschordner(), b.schluessel + treiberdatei.ENDUNG), aufl)
            einreichen.teilen_oder_mailen(parent, knopf or parent, "ladetreiber", [ziel], wie)
         except Exception as e:
            QtWidgets.QMessageBox.warning(parent, T.t("c_alcwidgets.ladetreiber"),
                                          T.t("c_alcwidgets.fehlgeschlagen") % e)
         return
      pfad, _f= QtWidgets.QFileDialog.getSaveFileName(parent, T.t("c_alcwidgets.ladetreiber_exportieren"),
                                                       os.path.join(os.path.expanduser("~"), b.schluessel + treiberdatei.ENDUNG),
                                                       T.t("c_alcwidgets.ladetreiber_ladetreiber"))
      if not pfad:
         return
      try:
         ziel= treiberdatei.exportieren(b, pfad, aufloesen=aufl)
      except Exception as e:
         QtWidgets.QMessageBox.warning(parent, T.t("c_alcwidgets.ladetreiber_exportieren"),
                                       T.t("c_alcwidgets.fehlgeschlagen") % e); return
      QtWidgets.QMessageBox.information(parent, T.t("c_alcwidgets.ladetreiber_exportieren"),
                                        T.t("c_alcwidgets.gespeichert") % ziel)

   def _geraet_weg(self):
      """Gewählte Gerätezeile entfernen; ein Gerät bleibt immer stehen. / removes the selected row; one device always stays."""
      r= self.tab_geraete.currentRow()
      if r < 0 or self.tab_geraete.rowCount() <= 1:
         return
      self.tab_geraete.removeRow(r)

   def _modellinfo(self):
      """Kurzinfo zum gewählten Modell zeigen (Kanäle, Schnittstelle, Quelle, Teststand, Gegenprüfung).
      shows a short info on the chosen model (channels, interface, source, test state, cross-check)."""
      r= max(0, self.tab_geraete.currentRow())
      cb= self.tab_geraete.cellWidget(r, 0)
      if cb is None:
         return
      from . import treiber
      m= treiber.modell(cb.currentData())
      # DE: Mac-App 0.9.2: Satzbausteine in der Programmsprache / EN: Mac app 0.9.2: phrases in the program language
      from . import texte as _T
      _ue= _T.uebersetzen
      t= _ue(T.KText("c_alcwidgets.kanaele_protokollquelle")) % (m.name, m.kanaele, _ue(m.schnittstelle),
                                                            treiber.quelle_text(m.quelle))   # 0.9.3
      if not m.getestet:
         t= "<b>%s</b> " % _ue(T.KText("c_alcwidgets.ungetestet_rueckmeldung")) + t
      if m.hinweis:
         t+= " " + _ue(m.hinweis)
      try:
         from . import treiberdatei
         gp= treiberdatei.beschreibung(cb.currentData()).gegenprueft_text()
         if gp:
            t+= _ue(T.KText("c_alcwidgets.treiberdatei")) % _ue(gp)
      except Exception:
         _plog.debug("cls_AlcConfigWindow._modellinfo: Zusatztext zur Treiberdatei", exc_info=True)
      self.lblmodell.setText(t)
      # DE: Mac-App 0.9.2: Höhe nach dem umbrochenen Text (sonst überlagert der Hinweis die Tabelle).
      # EN: Mac app 0.9.2: height from the wrapped text (otherwise the note overlaps the table).
      self._hinweis_hoehe()

   def _hinweis_hoehe(self):
      """Mindesthöhe des Modell-Hinweises nach seiner Breite setzen. / set the model note's minimum height from its width."""
      lm= self.lblmodell
      b= lm.width() if lm.isVisible() and lm.width() > 50 else max(self.tab_geraete.minimumWidth(), 400)
      h= lm.heightForWidth(b)
      if h > 0 and h != lm.minimumHeight():
         lm.setMinimumHeight(h)

   def resizeEvent(self, ev):
      """Bei neuer Breite die Höhe des Modell-Hinweises nachziehen. / adjust the model note height on a new width."""
      super().resizeEvent(ev)
      self._hinweis_hoehe()

   def geraete_aus_tabelle(self):
      """Gerätetabelle → Liste von dict(modell, port, name). / device table → list of dict(modell, port, name)."""
      liste= []
      for r in range(self.tab_geraete.rowCount()):
         cb= self.tab_geraete.cellWidget(r, 0)
         port= (self.tab_geraete.item(r, 1).text() if self.tab_geraete.item(r, 1) else "").strip()
         name= (self.tab_geraete.item(r, 2).text() if self.tab_geraete.item(r, 2) else "").strip()
         liste.append(dict(modell=cb.currentData(), port=port, name=name))
      return liste

   def do_config_Interface(self):
      """Schnittstelle für die gewählte Gerätezeile (sonst Zeile 1) über den Auswahldialog setzen.
      sets the port of the selected device row (else row 1) via the choice dialog."""
      r= self.tab_geraete.currentRow()
      if r < 0:
         r= 0
      interface= cls_TtyWindow.getTtyDevice()
      if interface == "" :
         return
      self.tab_geraete.setItem(r, 1, QtWidgets.QTableWidgetItem(interface))
      if r == 0:
         self.__tty__= interface
         self.lbltty.setText(self.__tty__)

   def getWorkDirName(self):
      """Ordnerdialog für das Arbeitsverzeichnis; liefert die Auswahl oder None.
      folder dialog for the working directory; returns the selection or None."""
      dialog=QtWidgets.QFileDialog()
      dialog.setWindowTitle(T.t("c_alcwidgets.pyalc7t_arbeitsverzeichnis_auswaehlen"))
      dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptOpen)
      dialog.setFileMode(QtWidgets.QFileDialog.Directory)
      dialog.setOptions(QtWidgets.QFileDialog.DontUseNativeDialog)
      if dialog.exec():
         return dialog.selectedFiles()

   def do_config_Workdir(self):
      """Arbeitsverzeichnis wählen und anzeigen (gespeichert wird erst mit OK).
      chooses and shows the working directory (saved only with OK)."""
      flist=self.getWorkDirName()
      if flist== None:
         return
      self.__workdir__= flist[0]
      self.lblwdir.setText(self.__workdir__)

   def getGnuplotFileName(self):
      """Dateidialog für das gnuplot-Programm; liefert die Auswahl oder None.
      file dialog for the gnuplot program; returns the selection or None."""
      dialog=QtWidgets.QFileDialog()
      dialog.setWindowTitle(T.t("c_alcwidgets.gnuplot_programm_auswaehlen"))
      dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptOpen)
      dialog.setFileMode(QtWidgets.QFileDialog.ExistingFile)
      dialog.setOptions(QtWidgets.QFileDialog.DontUseNativeDialog)
      if dialog.exec():
         return dialog.selectedFiles()

   def do_config_Gnuplot(self):
      """gnuplot-Programm wählen und anzeigen (gespeichert wird erst mit OK).
      chooses and shows the gnuplot program (saved only with OK)."""
      flist=self.getGnuplotFileName()
      if flist== None:
         return
      self.__gnuplot__= flist[0]
      self.lblgdir.setText(self.__gnuplot__)

   def do_ok(self):
      """Alle Einstellungen übernehmen und speichern. / takes over and stores all settings."""
      from .geraet import geraeteliste_speichern
      liste= self.geraete_aus_tabelle()
      geraeteliste_speichern(liste)          # setzt auch „tty“ = Gerät 1 / also sets "tty" = device 1
      self.lbltty.setText(liste[0]["port"] if liste else "")
      ALCCONFIG.put(self.__name__,"workdir",self.lblwdir.text())
      ALCCONFIG.put(self.__name__,"gnuplot",self.lblgdir.text())
      ALCCONFIG.put(self.__name__,"plotsize",self.spinplotsize.value())
      ALCCONFIG.put(self.__name__,"sprache",self.cb_sprache.currentData() or "system")   # Mac-App 0.8.10
      ALCCONFIG.put(self.__name__,"delay",self.spindelay.value())
      # Mac-App 3.4: Einwilligung Sammlungen (widerrufbar) und Quelle / consent (revocable) and source
      ALCCONFIG.put(self.__name__,"sammlungen_einwilligung",bool(self.cb_sammlungen.isChecked()))
      from . import sammlungen
      ALCCONFIG.put(self.__name__,"sammlungen_quelle",self.le_sammlungsquelle.text().strip() or sammlungen.STD_QUELLE)
      ALCCONFIG.put(self.__name__,"datenblatt_basisordner",self.le_datenblatt.text().strip())   # Mac-App 3.5.1
      super().accept()

   def do_cancel(self):
      super().reject()

   # Mac-App 0.9.2: getConfig() entfernt – lieferte das nie gesetzte self.__config__ (AttributeError) und wurde
   # nirgends aufgerufen. / getConfig() removed – it returned the never-set self.__config__ and had no callers.

   @staticmethod
   def getAlcConfig(parent):
      """Einstellungsdialog zeigen; True, wenn mit OK geschlossen. / shows the settings dialog; True if closed with OK."""
      dialog= cls_AlcConfigWindow(parent)
      result= dialog.exec()
      if result== QtWidgets.QDialog.Accepted:
         return True
      else:
         return False
#
# Kanal widget class --------------------------------------------------------
#
class cls_KanalWidget(QtWidgets.QFrame):
   """Klassische Textanzeige eines Kanals: 7 Konfigurations- und 12 Meßwertzeilen.
   classic text display of one channel: 7 configuration and 12 measurement lines."""

   def __init__(self, kanalnummer):
      """Legt Kopfzeile und alle Anzeigezeilen an. / creates the header and all display lines."""
      super().__init__()
      self.conflabels= { }
      self.messlabels= { }

      self.setFont(FONT_NORMAL)

      self.vbox= QtWidgets.QVBoxLayout()
      self.setLayout(self.vbox)
      self.vbox.setAlignment(QtCore.Qt.AlignTop)

      self.lh=QtWidgets.QLabel(T.t("c_alcwidgets.kanal")+str(kanalnummer))
      self.lh.setFont(FONT_BOLD)
      self.lh.setAlignment(QtCore.Qt.AlignRight)
      self.vbox.addWidget(self.lh)
      self.vbox.addSpacing(10)

      for i in range(7):
         self.conflabels[i]= self.lp=QtWidgets.QLabel("")
         self.conflabels[i].setAlignment(QtCore.Qt.AlignRight)
         self.vbox.addWidget(self.conflabels[i])

      self.vbox.addSpacing(10)
      self.sp=QtWidgets.QLabel(" ")
      self.sp.setFont(FONT_BOLD)
      self.sp.setAlignment(QtCore.Qt.AlignRight)
      self.vbox.addWidget(self.sp)
      self.vbox.addSpacing(10)

      for i in range(12):
         self.messlabels[i]= self.lp=QtWidgets.QLabel("")
         self.messlabels[i].setAlignment(QtCore.Qt.AlignRight)
         self.vbox.addWidget(self.messlabels[i])
#
#  Alle Anzeigen zurücksetzen
#

   def reset(self):
      self.reset_conf()
      self.reset_mess()
#
#  Konfigurationsdaten im GUI zurücksetzen
#

   def reset_conf(self):
      """Konfigurationszeilen auf Platzhalter setzen. / sets the configuration lines to placeholders."""
      self.conflabels[0].setText("-")
      self.conflabels[1].setText("-")
      self.conflabels[2].setText("-")
      self.conflabels[3].setText("-.- V")
      self.conflabels[4].setText("-.---- Ah")
      self.conflabels[5].setText("-.--- A")
      self.conflabels[6].setText("-.--- A")
#     self.conflabels[7].setText("-")
#
#  Konfiguration im GUI anzeigen
#
   def display_conf(self,progr,aktyp,anzzellen,unenn,cnenn,ilad,ientlad,beschreibung):
      """Konfiguration als fertige Texte anzeigen; die Beschreibung wird nicht mehr gezeigt.
      shows the configuration as ready-made texts; the description is no longer shown."""
      self.conflabels[0].setText(progr)
      self.conflabels[1].setText(aktyp)
      self.conflabels[2].setText(anzzellen)
      self.conflabels[3].setText(unenn)
      self.conflabels[4].setText(cnenn)
      self.conflabels[5].setText(ilad)
      self.conflabels[6].setText(ientlad)
#     self.conflabels[7].setText(beschreibung)
#
#  Messwerte im GUI zurücksetzen
#
   def reset_mess(self):
      """Meßwertzeilen auf Platzhalter setzen. / sets the measurement lines to placeholders."""
      self.messlabels[0].setText("-")
      self.messlabels[1].setText("-")
      self.messlabels[2].setText("--:--:--")
      self.messlabels[3].setText("-.--- V")
      self.messlabels[4].setText("-.--- V")
      self.messlabels[5].setText("-.--- V")
      self.messlabels[6].setText("-.--- V")
      self.messlabels[7].setText("-.--- A")
      self.messlabels[8].setText("-")
      self.messlabels[9].setText("-.--- A")
      self.messlabels[10].setText("-.--- A")
      self.messlabels[11].setText("-")
#
#  Messwerte im GUI anzeigen
#
   def display_mess(self,kanstatus,akstatus,daufz,umess,umax,umin,dp,cmess,irichtg,clad_alt, centlad_alt, mwdatei):
      """Meßwerte als fertige Texte anzeigen. / shows the measurements as ready-made texts."""
      self.messlabels[0].setText(kanstatus)
      self.messlabels[1].setText(akstatus)
      self.messlabels[2].setText(daufz)
      self.messlabels[3].setText(umess)
      self.messlabels[4].setText(umax)
      self.messlabels[5].setText(umin)
      self.messlabels[6].setText(dp)
      self.messlabels[7].setText(cmess)
      self.messlabels[8].setText(irichtg)
      self.messlabels[9].setText(clad_alt)
      self.messlabels[10].setText(centlad_alt)
      self.messlabels[11].setText(mwdatei)

#
# Main Window user interface -----------------------------------------------
#
class cls_ui(QtWidgets.QMainWindow):
   """Hauptfenster: Menüs, Signale, Geräte-Reiter und Statuszeile. / main window: menus, signals, device tabs and status bar."""

   def __init__(self,parent,version):
      """Baut Menüs und Signale des Hauptfensters auf. / builds the menus and signals of the main window."""
      super().__init__()
      self.kmenus= { }
      self.setWindowTitle(APP_NAME)
#
#     signals
#
      self.sig_crash= parent.sig_crash
      self.sig_quit= parent.sig_quit
      self.sig_show_message= parent.sig_show_message
#
#     Fonts initialisieren 
#
      FONT_NORMAL=QtGui.QFont()
      FONT_BOLD=QtGui.QFont()
      FONT_BOLD.setBold(True)
      FONT_BIG=QtGui.QFont()
      fontinfo= QtGui.QFontInfo(FONT_NORMAL)
      pointsize=fontinfo.pointSize()
      FONT_BIG.setBold(True)
      FONT_BIG.setPointSize(pointsize+4)
#
#     Menu erzeugen
#
      self.menubar = self.menuBar()
      self.menubar.setNativeMenuBar(isMACOS())   # Mac-App: echte Menüleiste
      self.menuFile= self.menubar.addMenu(T.t("c_alcwidgets.datei"))
      # Mac-App 3.0: Kanalmenüs legt jedes Gerät selbst an (geraet.py) / channel menus are created per device
      self.menuHelp= self.menubar.addMenu(T.t("nav.hilfe"))

      self.actionConfig=self.menuFile.addAction(T.t("c_alcwidgets.pyalc7t_konfiguration"))
      self.actionReconnect=self.menuFile.addAction(T.t("c_alcwidgets.neu_verbinden"))
      self.actionExit=self.menuFile.addAction(T.t("c_alcwidgets.beenden"))

      self.actionAbout=self.menuHelp.addAction(T.t("c_alcwidgets.ueber"))
      self.actionHelp=self.menuHelp.addAction(T.t("c_alcwidgets.anleitung_hilfe"))
      self.actionPdf=self.menuHelp.addAction(T.t("c_alcwidgets.anleitung_als_pdf_oeffnen"))
      # Mac-App 0.8.9: altes englisches pyILPER/pyalc7t-Handbuch entfernt (Hilfe zeigt nur die aktuelle Anleitung)
      # 0.8.9: old English pyILPER/pyalc7t manual removed (help shows the current manual only)
      # Mac-App: Einstellungen/Über/Beenden ins App-Menü, Tastenkürzel
      self.actionConfig.setText(T.t("c_alcwidgets.einstellungen"))
      self.actionConfig.setMenuRole(QtGui.QAction.PreferencesRole)
      self.actionConfig.setShortcut(QtGui.QKeySequence("Ctrl+,"))
      self.actionAbout.setText(T.t("c_alcwidgets.ueber_2")+APP_NAME)
      self.actionAbout.setMenuRole(QtGui.QAction.AboutRole)
      self.actionExit.setText(APP_NAME+" beenden")
      self.actionExit.setMenuRole(QtGui.QAction.QuitRole)
      self.actionExit.setShortcut(QtGui.QKeySequence("Ctrl+Q"))
      self.actionReconnect.setMenuRole(QtGui.QAction.NoRole)
      self.actionReconnect.setShortcut(QtGui.QKeySequence("Ctrl+R"))
      self.actionHelp.setMenuRole(QtGui.QAction.NoRole)
      self.actionHelp.setShortcut(QtGui.QKeySequence("Ctrl+?"))
      if not plattform.ist_mac():
         # Windows/Linux: zusätzlich F1 (Strg+? braucht Umschalt) / additionally F1 (Ctrl+? needs Shift)
         self.actionHelp.setShortcuts([QtGui.QKeySequence("Ctrl+?"), QtGui.QKeySequence(QtGui.QKeySequence.HelpContents)])
      self.actionPdf.setMenuRole(QtGui.QAction.NoRole)
#
#     Central widget 
#
      self.centralwidget= QtWidgets.QWidget()
      self.centralwidget.setContentsMargins(20,10,20,10)
      self.setCentralWidget(self.centralwidget)
      self.setFont(FONT_NORMAL)

      self.vbox= QtWidgets.QVBoxLayout()
      self.vbox.setAlignment(QtCore.Qt.AlignTop)
      self.centralwidget.setLayout(self.vbox)
#
#     Main Layout
#
      self.progname= QtWidgets.QLabel(APP_NAME)
      self.progname.setFont(FONT_BIG)
      self.progname.setContentsMargins(0,5,5,5)

      self.vbox.addWidget(self.progname)
      self.hbox= QtWidgets.QHBoxLayout()
      self.hbox.setAlignment( QtCore.Qt.AlignLeft)
      self.vbox.addLayout(self.hbox)
#
#     Labels Frame
#
      self.lframe=QtWidgets.QFrame()
      self.vlbox= QtWidgets.QVBoxLayout()
      self.lframe.setLayout(self.vlbox)
      self.vlbox.setAlignment(QtCore.Qt.AlignTop)
      self.lh=QtWidgets.QLabel(T.t("c_alcwidgets.einstallungen"))
      self.lh.setFont(FONT_BOLD)
      self.vlbox.addWidget(self.lh)
 
      self.vlbox.addSpacing(10)

      self.vlbox.addWidget(QtWidgets.QLabel(T.t("detail.v_programm")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.akkutyp")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("typsuche.zellen")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("detail.nennspannung")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.nennkapazitaet")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.ladestrom")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.entladestrom")))
      
      self.vlbox.addSpacing(10)
      self.mw=QtWidgets.QLabel(T.t("c_alcwidgets.messwerte"))
      self.mw.setFont(FONT_BOLD)
      self.vlbox.addWidget(self.mw)
      self.vlbox.addSpacing(10)
     
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.kanalstatus")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.akkustatus")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.dauer_aufzeichnung")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.aktuelle_spannung")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.maximalspannung")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.mininalspannung")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.delta_peak_letzten_ladens")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.aktueller_strom")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.stromrichtung")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.letzte_geladene_kapazitaet")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.letzte_entladene_kapazitaet")))
      self.vlbox.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.messwertdatei")))
      self.hbox.addWidget(self.lframe)
      # Mac-App: Kacheln statt Zahlentabelle
      self.lframe.hide()
      self.progname.hide()

#
#     Status bar
#
      self.statusbar=self.statusBar()
#
#     Size policy
#
      self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
      self.show()

#
#  queued signal emit für die Anzeige der Statusmeldung
#
   def emit_message(self,s):
      self.sig_show_message.emit(s)

#
#  queued signal emit um einen Crash anzuzeigen
#
   def emit_crash(self):
      self.sig_crash.emit()
#
#  close event abfangen
#
   def closeEvent(self,evnt):
      evnt.accept()
      self.sig_quit.emit()

#
# Kanalkonfiguration editieren
#

class cls_KanalConfigWindow(QtWidgets.QDialog):
   """Kanalkonfiguration: Akkutyp, Zellenzahl, Kapazität und Ströme eingeben, prüfen, laden, speichern, programmieren.
   channel configuration: enter, check, load, save and program battery type, cells, capacity and currents."""

   def __init__(self,kanal):
      """Übernimmt die aktuelle Kanalkonfiguration und baut die Eingabefelder auf.
      takes over the current channel configuration and builds the input fields."""

      super().__init__()
      self.kanal= kanal
      self.kanalnr= self.kanal.kanalnummer
      self.geprueft= False
      self.config= { 'AKTyp' : self.kanal.AKTyp, 'AnzZellen' : self.kanal.AnzZellen, 'CNenn' :  self.kanal.CNenn, 'ILad' : self.kanal.ILad, 'IEntl': self.kanal.IEntl, 'Beschreibung': self.kanal.Beschreibung }

      self.setWindowTitle(T.t("c_alcwidgets.kanal_konfiguration"))
      self.vLayout0= QtWidgets.QVBoxLayout()
      self.setLayout(self.vLayout0)
      self.vLayout0.setContentsMargins(20,20,20,20)
#
#     Styles
#
      self.setStyleSheet("""
         .QPushButton {
         width: 90px;
         }
         .QLineEdit {
         width: 150px;
         }
         .QSpinBox {
         width: 150px;
         }
         .QComboBox {
         width: 150px;
         }
      """)
#
#     Titel
#
      self.lbl_titel = QtWidgets.QLabel (T.t("c_alcwidgets.konfiguration_kanal")+str(self.kanalnr))
      self.lbl_titel.setFont(FONT_BOLD)
      self.vLayout0.addWidget(self.lbl_titel)
      self.vLayout0.setAlignment(self.lbl_titel,QtCore.Qt.AlignTop)
#
#     Grid mit den Konfigurationsparametern
#
      self.hLayout1=QtWidgets.QHBoxLayout()
      self.hLayout1.setContentsMargins(0,20,0,20)
      self.vLayout0.addLayout(self.hLayout1)
      self.vLayout0.setAlignment(self.vLayout0,QtCore.Qt.AlignTop)
      
      self.gridLayout2= QtWidgets.QGridLayout()
      self.hLayout1.addLayout(self.gridLayout2)
      self.gridLayout2.setSpacing(10)
      self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.akkutyp")),1,0)
      self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("typsuche.zellen")),2,0)
      self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("typsuche.spannung")),3,0)
      self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.nennkapazitaet_ah_mah")),4,0)
      self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.ladestrom_ma")),5,0)
      self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.entladestrom_ma")),6,0)

      self.comboBox_akkutyp = QtWidgets.QComboBox()
      self.gridLayout2.addWidget(self.comboBox_akkutyp,1,1)

      self.spinBox_Zellenzahl = QtWidgets.QSpinBox()
      self.gridLayout2.addWidget(self.spinBox_Zellenzahl,2,1)

      self.lineEdit_Nennspannung = QtWidgets.QLineEdit()
      self.lineEdit_Nennspannung.setEnabled(False)
      self.gridLayout2.addWidget(self.lineEdit_Nennspannung,3,1)

      self.lineEdit_Nennkapazitaet = QtWidgets.QLineEdit()
      self.gridLayout2.addWidget(self.lineEdit_Nennkapazitaet,4,1)

      self.lineEdit_Ladestrom = QtWidgets.QLineEdit()
      self.gridLayout2.addWidget(self.lineEdit_Ladestrom,5,1)

      self.lineEdit_Entladestrom = QtWidgets.QLineEdit()
      self.gridLayout2.addWidget(self.lineEdit_Entladestrom,6,1)

#     Mac-App 3.0: Zusatzwerte der ALC-8xxx-Familie (Formierstrom, Pause, Vollfaktor, Bleiakku-Aktivator)
#     additional values of the ALC 8xxx family
      self.zusatz= hasattr(self.kanal.alc7t.commobject, "write_Zusatz")
      if self.zusatz:
         self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.formierstrom_c")),7,0)
         self.spin_IForm= QtWidgets.QDoubleSpinBox(); self.spin_IForm.setDecimals(3); self.spin_IForm.setRange(0, 5)
         self.spin_IForm.setValue(self.config.get('IForm', 0.0)); self.gridLayout2.addWidget(self.spin_IForm,7,1)
         self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.pause_laden_entladen_min")),8,0)
         self.spin_Pause= QtWidgets.QSpinBox(); self.spin_Pause.setRange(0, 60)
         self.spin_Pause.setValue(self.config.get('Pause', 1)); self.gridLayout2.addWidget(self.spin_Pause,8,1)
         self.gridLayout2.addWidget(QtWidgets.QLabel(T.t("c_alcwidgets.maximale_ladung_vollfaktor")),9,0)
         self.spin_Voll= QtWidgets.QSpinBox(); self.spin_Voll.setRange(0, 150); self.spin_Voll.setSuffix(" %")
         self.spin_Voll.setSpecialValueText(T.t("c_alcwidgets.vollfaktor_aus")); self.spin_Voll.setValue(self.config.get('Vollfaktor', 0))
         self.spin_Voll.setToolTip(T.t("c_alcwidgets.nennkapazitaet_lagerladung_z_b"))
         self.gridLayout2.addWidget(self.spin_Voll,9,1)
         self.check_Aktivator= QtWidgets.QCheckBox(T.t("c_alcwidgets.bleiakku_aktivator_kanal_blei"))
         self.check_Aktivator.setChecked(bool(self.config.get('Aktivator', False)))
         self.check_Aktivator.setEnabled(self.kanalnr == 2)
         self.gridLayout2.addWidget(self.check_Aktivator,10,0,1,2)
         # Mac-App 3.1: Temperaturfühler (Flag-Bit 1, nur Kanal 1, NiCd/NiMH/LiFePO4; erlaubt bis 4 C)
         # temperature sensor (flag bit 1, channel 1 only)
         _b= getattr(self.kanal.alc7t.commobject, "b", None)
         _fk= [int(x) for x in (_b.daten.get("kanaele", {}).get("fuehler", []) if _b is not None else [])]
         self.check_Fuehler= QtWidgets.QCheckBox(T.t("c_alcwidgets.temperaturfuehler_angeschlossen_kanal_ni"))
         self.check_Fuehler.setChecked(bool(self.config.get('Fuehler', False)))
         self.check_Fuehler.setEnabled(self.kanalnr in _fk)
         self.gridLayout2.addWidget(self.check_Fuehler,11,0,1,2)

#     Mac-App 3.2.1: geschätzte Gesamtlaufzeit des eingestellten Programms (vor dem Start)
#     estimated total runtime of the selected program (before the start)
      self.lbl_laufzeit= QtWidgets.QLabel()
      self.lbl_laufzeit.setWordWrap(True)
      self.gridLayout2.addWidget(self.lbl_laufzeit,12,0,1,2)
      if getattr(self, "zusatz", False):
         self.spin_Pause.valueChanged.connect(lambda *_: self._laufzeit_zeigen())
         self.spin_IForm.valueChanged.connect(lambda *_: self._laufzeit_zeigen())
#
#     Buttown Spalte
#

      self.vLayout3= QtWidgets.QVBoxLayout()
      self.vLayout3.setContentsMargins(20,0,0,0)
      self.hLayout1.addLayout(self.vLayout3)

      self.button_Neu = QtWidgets.QPushButton(T.t("knopf.neu"))
      self.button_Neu.setAutoDefault(False)
      self.vLayout3.addWidget(self.button_Neu)

      self.button_Laden = QtWidgets.QPushButton(T.t("c_alcwidgets.laden"))
      self.button_Laden.setAutoDefault(False)
      self.vLayout3.addWidget(self.button_Laden)

      self.button_Pruefen = QtWidgets.QPushButton(T.t("c_alcwidgets.pruefen"))
      self.button_Pruefen.setAutoDefault(False)
      self.vLayout3.addWidget(self.button_Pruefen)

      self.button_Speichern = QtWidgets.QPushButton(T.t("knopf.speichern"))
      self.button_Speichern.setAutoDefault(False)
      self.vLayout3.addWidget(self.button_Speichern)

      self.button_Programmieren = QtWidgets.QPushButton(T.t("c_alcwidgets.programmieren"))
      self.button_Programmieren.setAutoDefault(False)
      self.vLayout3.addWidget(self.button_Programmieren)


      self.button_Abbruch = QtWidgets.QPushButton(T.t("detail.v_ende"))
      self.button_Abbruch.setAutoDefault(False)
      self.vLayout3.addWidget(self.button_Abbruch)

      self.button_Neu.clicked.connect(self.do_neu)
      self.button_Laden.clicked.connect(self.do_laden)
      self.button_Pruefen.clicked.connect(self.do_pruefen)
      self.button_Speichern.clicked.connect(self.do_speichern)
      self.button_Programmieren.clicked.connect(self.do_programmieren)
      self.button_Abbruch.clicked.connect(self.do_exit)
      self.spinBox_Zellenzahl.setMinimum(1)
      self.spinBox_Zellenzahl.valueChanged.connect(self.do_spinBox_changed)
#
###
      self.UNenn= dict_akku_spannung[self.config['AKTyp']]* self.config['AnzZellen']
      # Mac-App 3.0: Akkutypen, die das Gerät kann / battery types the device supports
      info= getattr(self.kanal.alc7t, "info", None)
      self.typen= list(info.akkutypen) if info is not None else [AKKU_TYP_NICD_NIMH, AKKU_TYP_BLEI]
      if self.config['AKTyp'] not in self.typen:
         self.typen.append(self.config['AKTyp'])
      for t in self.typen:
         self.comboBox_akkutyp.addItem(dict_akku_typ_lang.get(t, "?"), t)
      self.comboBox_akkutyp.activated.connect(self.do_comboBox_akkutyp)

      # Mac-App: freie Eingabe statt starrer Maske; Komma erlaubt, große Zahlen = mAh/mA
      _val= QtGui.QRegularExpressionValidator(QtCore.QRegularExpression(r"\d{0,5}([.,]\d{0,3})?"))
      self.lineEdit_Nennkapazitaet.setValidator(_val)
      self.lineEdit_Nennkapazitaet.setPlaceholderText(T.t("c_alcwidgets.z_b"))
      self.lineEdit_Nennkapazitaet.editingFinished.connect(self.do_lineEdit_Nennkapazitaet)

      self.lineEdit_Ladestrom.setValidator(_val)
      self.lineEdit_Ladestrom.editingFinished.connect(self.do_lineEdit_Ladestrom)

      self.lineEdit_Entladestrom.setValidator(_val)
      self.lineEdit_Entladestrom.editingFinished.connect(self.do_lineEdit_Entladestrom)

      self.update_gui()
#
#  Action-Script: Spin Box Anzahl Zellen geändert ---
#
   def do_spinBox_changed(self):
      """Zellenzahl geändert: übernehmen, Prüfung verfällt. / cell count changed: take it, the check is void."""
      self.geprueft= False
      self.config['AnzZellen']= int(self.spinBox_Zellenzahl.value())
      self.update_gui()

#
#  Action-Script: ComboBox Akkutyp geändert ---
#
   def do_comboBox_akkutyp(self,text):
      """Akkutyp geändert (text ist der Index): übernehmen, Prüfung verfällt.
      battery type changed (text is the index): take it, the check is void."""
      self.geprueft= False
      self.config['AKTyp']= self.comboBox_akkutyp.itemData(text)
      self.update_gui()

#
#  Action-Script: Feld Nennkapazität geändert ---
#
   def do_lineEdit_Nennkapazitaet(self):
      """Nennkapazität geändert: Zahl prüfen und übernehmen, Prüfung verfällt.
      rated capacity changed: check the number and take it, the check is void."""
      self.geprueft= False
      try:
         wert=zahl_ah(self.lineEdit_Nennkapazitaet.text(), 100)
      except ValueError:
         pass
      else:
         self.config['CNenn']=wert
      finally:
         self.update_gui()
#
#  Action-Script: Feld Ladestrom geändert ---
#
   def do_lineEdit_Ladestrom(self):
      """Ladestrom geändert: Zahl prüfen und übernehmen, Prüfung verfällt.
      charge current changed: check the number and take it, the check is void."""
      self.geprueft= False
      try:
         wert=zahl_ah(self.lineEdit_Ladestrom.text(), 10)
      except ValueError:
         pass
      else:
         self.config['ILad']=wert
      finally:
         self.update_gui()
#
#  Action-Script: Feld Entladestrom geändert ---
#
   def do_lineEdit_Entladestrom(self):
      """Entladestrom geändert: Zahl prüfen und übernehmen, Prüfung verfällt.
      discharge current changed: check the number and take it, the check is void."""
      self.geprueft= False
      try:
         wert=zahl_ah(self.lineEdit_Entladestrom.text(), 10)
      except ValueError:
         pass
      else:
         self.config['IEntl']=wert
      finally:
         self.update_gui()
#
#  Action Script: Feld Beschreibung geändert ---
#
   def do_lineEdit_Beschreibung(self):
      self.config['Beschreibung']=self.lineEdit_Beschreibung.text()
      self.update_gui()

#
# GUI-Script: Felder aktualisieren ---
#
   def update_gui(self):
      self.comboBox_akkutyp.setCurrentIndex(max(0, self.comboBox_akkutyp.findData(self.config['AKTyp'])))
      # Höchstzahl Zellen: starke Kanäle 24 V, schwache 12 V Nennspannung (ALC 7000 wie bisher 12/6 bzw. 20/10)
      # max. cells: strong channels 24 V, weak 12 V nominal
      stark= self.kanal.alc7t.commobject.kanalgrenze(self.kanalnr, 0, True) > 1.0 if hasattr(self.kanal.alc7t.commobject, "kanalgrenze") else self.kanalnr <= KANAL2
      unenn_max= 24.0 if stark else 12.0
      self.spinBox_Zellenzahl.setMaximum(max(1, int(unenn_max / dict_akku_spannung.get(self.config['AKTyp'], 1.2) + 0.01)))
      if self.config['AnzZellen']== 0:
         self.config['AnzZellen']== 1
##
      self.UNenn=dict_akku_spannung[self.config['AKTyp']]* self.config['AnzZellen']
      # Mac-App 0.9.3: Dezimalzeichen nach Programmsprache / decimal mark per program language
      self.lineEdit_Nennspannung.setText(zahl_feld(self.UNenn, 1))
      self.lineEdit_Nennkapazitaet.setText(zahl_feld(self.config['CNenn']))
      self.lineEdit_Ladestrom.setText(zahl_feld(self.config['ILad']))
      self.lineEdit_Entladestrom.setText(zahl_feld(self.config['IEntl']))
      self.spinBox_Zellenzahl.setValue(self.config['AnzZellen'])
      self.lbl_titel.setText(T.t("c_alcwidgets.konfiguration_kanal_2") % self.kanalnr)
      self.button_Programmieren.setEnabled(True)   # Mac-App: Prüfen passiert beim Programmieren automatisch
      self._laufzeit_zeigen()

   def _laufzeit_zeigen(self):
      """Mac-App 3.2.1: Schätzung der Gesamtlaufzeit (restzeit.vorab) für das am Kanal eingestellte Programm.
      estimate of the total runtime for the program set on the channel."""
      if not hasattr(self, "lbl_laufzeit"):
         return
      from . import restzeit
      try:
         prog= self.kanal.Progr if self.kanal.Progr is not None else PROG_LADEN
         zus= getattr(self, "zusatz", False)
         e= restzeit.vorab(prog, self.config['AKTyp'], self.config['AnzZellen'], self.config['CNenn'],
                           self.config['ILad'], self.config['IEntl'],
                           iform=(self.spin_IForm.value() or None) if zus else None,
                           pause_min=self.spin_Pause.value() if zus else None)
      except Exception:
         _plog.debug("cls_KanalConfigWindow._laufzeit_zeigen: Laufzeitschätzung optional", exc_info=True)
         e= None
      if not e or e.get("zustand") != "laeuft":
         self.lbl_laufzeit.setText(""); self.lbl_laufzeit.setToolTip(""); return
      # DE: Mac-App 0.9.3: Programm- und Schrittnamen in der Programmsprache (unter Englisch blieb „Laden“ stehen)
      # EN: 0.9.3: program and step names in the program language ("Laden" stayed German in English)
      from . import texte as _T
      u= _T.uebersetzen
      teile= " → ".join("%s %s" % (u(n), restzeit._kurz(t)) if t > 0 else u(n) for n, t in e.get("schritte", []))
      self.lbl_laufzeit.setText("<b>⏱ %s</b><br><span style='color:gray'>%s</span>" % (
         u(T.KText("vm093b.dauert") % (restzeit.NAME.get(prog, T.KText("detail.v_programm")),
                                       restzeit.vorab_text(e))), teile))
      self.lbl_laufzeit.setToolTip(e["tooltip"])
#
#  Action Script: Fenster schließen ---
#
   def do_exit(self):
      self.config= None
      self.close()
#
#  Action-Script: Neue Konfiguration initialisieren ---
#
   def do_neu(self):
      """Leere Konfiguration (NiCd/NiMH, 1 Zelle, Werte 0) anlegen. / creates an empty configuration (NiCd/NiMH, 1 cell, values 0)."""
      self.config= { 'AKTyp' :AKKU_TYP_NICD_NIMH, 'AnzZellen' : 1, 'CNenn' :  0, 'ILad' : 0, 'IEntl': 0, 'Beschreibung': "" }
      self.UNenn= dict_akku_spannung[self.config['AKTyp']]* self.config['AnzZellen']
      self.geprueft= False
      self.update_gui()
#
# Action-Script: Kanalkonfiguration von Datei laden ---
#
   def getKanalConfigInputFileName(self):
      """Dateidialog zum Öffnen einer Kanalkonfiguration; liefert die Auswahl oder None.
      file dialog for opening a channel configuration; returns the selection or None."""
      dialog=QtWidgets.QFileDialog()
      dialog.setWindowTitle(T.t("c_alcwidgets.pyalc7t_kanalkonfigurationsdatei"))
      dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptOpen)
      dialog.setFileMode(QtWidgets.QFileDialog.ExistingFile)
      dialog.setNameFilters([T.t("c_alcwidgets.filter_alc")])
      dialog.setOptions(QtWidgets.QFileDialog.DontUseNativeDialog)
      if dialog.exec():
         return dialog.selectedFiles()

   def do_laden(self):
      """Kanalkonfiguration aus einer JSON-Datei laden; danach muß neu geprüft werden.
      loads a channel configuration from a JSON file; it must be checked again afterwards."""
      self.geprueft= False
      flist= self.getKanalConfigInputFileName()
      if  flist == None:
         return
      s=flist[0]
      f= None
      try:
         f= open(s,"r")
         self.config= json.load(f)
      except json.JSONDecodeError as e:
         reply=QtWidgets.QMessageBox.critical(self,T.t("c_alcwidgets.fehler_2"),
                                              T.t("c_alcwidgets.kanalkonfiguration_kann_dekodiert")+e.msg,QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
      except OSError as e:
         reply=QtWidgets.QMessageBox.critical(self,T.t("c_alcwidgets.fehler_2"),
                                              T.t("c_alcwidgets.kanalkonfiguration_kann_geladen")+e.strerror,QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
      finally:
         if f is not None:
            f.close()
      self.update_gui()
#
#  Action-Script: Plausibilitätsprüfungen ---
#
   def do_pruefen(self):
      """Plausibilitätsprüfung gegen die Gerätegrenzen; unpassende Werte werden korrigiert und gemeldet.
      plausibility check against the device limits; unsuitable values are corrected and reported."""
      meldungen=""
#
#     Kapazität, Lade und Entladestrom muessen größer als 0.01 sein
#
      if self.config['ILad'] < 0.01:
         meldungen=meldungen+T.KText("c_alcwidgets.ilad_klein")
         self.config['ILad']= 0.01

      if self.config['IEntl'] < 0.01:
         meldungen=meldungen+T.KText("c_alcwidgets.ientl_klein")
         self.config['IEntl']= 0.01

      if self.config['CNenn'] < 0.01:
         meldungen=meldungen+T.KText("c_alcwidgets.cnenn_klein")
         self.config['CNenn']= 0.01
#
#     Ladestrom maximal doppelte Nennkapazität
#
      if self.config['ILad'] > self.config['CNenn']*2 :
         meldungen=meldungen+T.KText("c_alcwidgets.ilad_doppelt")
         self.config['ILad']= self.config['CNenn']*2
#
#     Zellenzahl an gemessene Spannung anpassen
#
      MaxZellenspannung= dict_akku_uzelle_max.get(self.config['AKTyp'], 1.6)
      if self.kanal.UMess > MaxZellenspannung* self.config['AnzZellen']:
         # Mac-App 3.0: früher UMess*(Max-0,4) – ergab zu viele Zellen; jetzt aufgerundet U/Umax
         self.config['AnzZellen']= max(1, int(-(-self.kanal.UMess // MaxZellenspannung)))
         meldungen=meldungen+T.KText("c_alcwidgets.zellen_korrigiert")
#
#     Mac-App 3.0: Höchstströme je Kanal liefert der Treiber (ALC 7000: K1/2 28,8 W bzw. 3,5 A, K3/4 1 A)
#     max. currents per channel come from the driver
      co= self.kanal.alc7t.commobject
      for feld, laden, name in (('ILad', True, T.KText("c_alcwidgets.ladestrom")), ('IEntl', False,
                                                                                    T.KText("c_alcwidgets.entladestrom"))):
         IMax= co.kanalgrenze(self.kanalnr, self.UNenn, laden)
         if self.config[feld] > IMax + 0.0004:
            self.config[feld]= IMax
            meldungen=meldungen+T.KText("c_alcwidgets.strom_groesser") % (name, IMax)

#
#     Meldungen anzeigen
#
      if not meldungen == "" :
         mb = cls_AlcMessageBox()
         mb.setText(T.t("c_alcwidgets.fehler_pruefung"))
         mb.setDetailedText(meldungen)
         mb.exec()
      else:
         self.geprueft= True
      self.update_gui()
#
# Action Script: Kanalkonfiguration in Datei speichern ---
#
   def getKanalConfigOutputFileName(self):
      """Dateidialog zum Speichern einer Kanalkonfiguration (Endung .alc); liefert die Auswahl oder None.
      file dialog for saving a channel configuration (suffix .alc); returns the selection or None."""
      dialog=QtWidgets.QFileDialog()
      dialog.setWindowTitle(T.t("c_alcwidgets.pyalc7t_kanalkonfigurationsdatei"))
      # Mac-App 0.9.2: Speichern-Dialog (AcceptSave) statt Öffnen-Dialog; die Überschreib-Rückfrage stellt weiter
      # do_speichern, darum DontConfirmOverwrite (sonst doppelt). / save dialog instead of open dialog; do_speichern
      # still asks before overwriting, hence DontConfirmOverwrite (otherwise twice).
      dialog.setAcceptMode(QtWidgets.QFileDialog.AcceptSave)
      dialog.setDefaultSuffix(".alc")
      dialog.setFileMode(QtWidgets.QFileDialog.AnyFile)
      dialog.setNameFilters([T.t("c_alcwidgets.filter_alc")])
      dialog.setOptions(QtWidgets.QFileDialog.DontUseNativeDialog | QtWidgets.QFileDialog.DontConfirmOverwrite)
      if dialog.exec():
         return dialog.selectedFiles()

   def do_speichern(self):
      """Kanalkonfiguration als JSON-Datei speichern. / saves the channel configuration as a JSON file."""
      flist= self.getKanalConfigOutputFileName()
      if flist== None:
         return
      s=flist[0]
      if os.access(s,os.W_OK):
         reply=QtWidgets.QMessageBox.warning(self,T.t("c_alcwidgets.warnung"),
                                             T.t("c_alcwidgets.moechten_folgende_datei_ueberschfreiben")+s,QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Cancel)
         if reply== QtWidgets.QMessageBox.Cancel:
            return
      f= None
      try:
         f= open(s,"w")
         json.dump(self.config,f,sort_keys=True,indent=3)
      except json.JSONDecodeError as e:
         reply=QtWidgets.QMessageBox.critical(self,T.t("c_alcwidgets.fehler_2"),
                                              T.t("c_alcwidgets.kanalkonfiguration_kann_json_umgewandelt")+e.msg,QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
      except OSError as e:
         reply=QtWidgets.QMessageBox.critical(self,T.t("c_alcwidgets.fehler_2"),
                                              T.t("c_alcwidgets.kanalkonfiguration_kann_gespeichert")+e.strerror,QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
      finally:
         if f is not None:
            f.close()

#
# Action-Script: Konfiguration programmieren ---
#
   def do_programmieren(self):
      """Geprüfte Konfiguration ins Gerät schreiben; ungeprüfte Werte werden erst geprüft und angezeigt.
      writes the checked configuration to the device; unchecked values are checked and shown first."""
      if not self.geprueft:
         self.do_pruefen()
         if not self.geprueft:   # Werte wurden korrigiert und angezeigt: zum Bestätigen erneut klicken
            # values were corrected and shown: click again to confirm
            return
      g=QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
      self.kanal.AKTyp= self.config['AKTyp']
      self.kanal.AnzZellen= self.config['AnzZellen']
      self.kanal.CNenn=self.config['CNenn']
      self.kanal.ILad= self.config['ILad']
      self.kanal.IEntl= self.config['IEntl']
      if getattr(self, "zusatz", False):
         v= self.spin_Voll.value()
         self.config.update(IForm=self.spin_IForm.value(), Pause=self.spin_Pause.value(),
                            Vollfaktor=(250 if v < 10 else v),
                            Aktivator=self.check_Aktivator.isChecked() and self.config['AKTyp'] in AKKU_TYPEN_BLEI,
                            Fuehler=self.check_Fuehler.isChecked() and self.config['AKTyp'] in (AKKU_TYP_NICD_NIMH, AKKU_TYP_NICD, AKKU_TYP_NIMH, AKKU_TYP_LIFEPO4))
      try:
         self.kanal.kanal_programmieren(self.config)
         g=QtWidgets.QApplication.restoreOverrideCursor()
      except KanalError as e:
         g=QtWidgets.QApplication.restoreOverrideCursor()
         reply=QtWidgets.QMessageBox.critical(self,T.t("c_alcwidgets.fehler_2"),
                                              T.t("c_alcwidgets.kanalkonfiguration_kann_eingestellt")+e.msg,QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)

   @staticmethod
   def getKanalConfig(kanal):
      """Kanalkonfiguration für einen Kanal zeigen (modal). / shows the channel configuration for one channel (modal)."""
      dialog=  cls_KanalConfigWindow(kanal)
      result= dialog.exec()
      return
#
# GUI Klasse Fehlermeldung -----------------------------------------------------------
#
class cls_AlcMessageBox(QtWidgets.QMessageBox):
   """Meldungsfenster, dessen Größe sich ändern läßt (für lange Fehlertexte).
   message box that can be resized (for long error texts)."""
   def __init__(self):
      QtWidgets.QMessageBox.__init__(self)
      self.setSizeGripEnabled(True)

   def event(self, e):
      """Workaround: QMessageBox setzt bei jedem Ereignis feste Größen; hier werden sie wieder aufgehoben.
      workaround: QMessageBox sets fixed sizes on every event; they are lifted again here."""
      result = QtWidgets.QMessageBox.event(self, e)

      self.setMinimumHeight(0)
      self.setMaximumHeight(16777215)
      self.setMinimumWidth(0)
      self.setMaximumWidth(16777215)
      self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

      textEdit = self.findChild(QtWidgets.QTextEdit)
      if textEdit != None :
         textEdit.setMinimumHeight(0)
         textEdit.setMaximumHeight(16777215)
         textEdit.setMinimumWidth(0)
         textEdit.setMaximumWidth(16777215)
         textEdit.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

      return result

