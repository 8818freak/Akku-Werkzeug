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
#
# GUI-Klasse Messwert-/Plotfenster ---------------------------------------------
#
# DE: Zweck: Fenster mit der Meßwerttabelle eines Kanals, dem Kurvenbild und einer berechneten Zusatzkurve.
# EN: purpose: window with the measurement table of a channel, the curve plot and a computed extra curve.
#
# Changelog
# 06.02.17 jsi
# - erste Version
# 20.03.17 jsi
# - tabellen/zellengröße verbessert
# 28.03.17 - jsi
# Layoutfehler beseitigt, Auffrischen Tabelle/Plot per Signal, Plotgröße konfigurierbar
# 30.11.22 jsi
# - PySide6 Migration
#
import os
import subprocess
import datetime

from .alccore import *
if QTBINDINGS=="PySide6":
   from PySide6 import QtCore, QtWidgets
   from PySide6 import QtCharts
if QTBINDINGS=="PyQt5":
   from PyQt5 import QtCore,  QtWidgets
from .alcconfig import ALCCONFIG
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

# Mac-App 0.8.9: Texte der Zusatzkurve (später übersetzbar) / texts of the extra curve (translatable later)
AW_TEXTE = dict(zusatz=T.KText("vm093b.zusatzkurve"), keine=T.KText("c_alcplot.keine"),
                tip=T.KText("vm093b.zusatzkurve_tip"))


#
# Table modell für Messwerttabelle
#
class TableModel(QtGui.QStandardItemModel):
    """Tabellenmodell, das sich die zuletzt gewählte Sortierrichtung merkt.
    table model that remembers the last chosen sort order."""
    _sort_order = QtCore.Qt.AscendingOrder

    def sortOrder(self):
        return self._sort_order

    def sort(self, column, order):
         self._sort_order = order
         super().sort(column, order)

#
# Messwert-/Plotfenster
#
class cls_PlotDialog(QtWidgets.QDialog):
   """Meßwert- und Kurvenfenster eines Kanals. / measurement and curve window of one channel."""

   def __init__(self,kanal):
      """Baut Tabelle, Kurvenbild, Zusatzkurve und Knöpfe auf. / builds table, plot, extra curve and buttons."""
      self.gnuplot=ALCCONFIG.get("pyalc7t","gnuplot")
      self.plotsize=ALCCONFIG.get("pyalc7t","plotsize")
      super().__init__()
      self.vlayout=QtWidgets.QVBoxLayout()
      self.vlayout.setContentsMargins(20, 20, 20, 20)
      self.vlayout.setSpacing(20)
      self.setLayout(self.vlayout)
#
#     style für PushButton
#
      self.setStyleSheet("""
         .QPushButton {
         width: 90px;
         }
      """)
#
#     Titel
#
      self.label_Titel = QtWidgets.QLabel(self)
      self.label_Titel.setFont(FONT_BIG)
      self.label_Titel.setAlignment(QtCore.Qt.AlignCenter)
      self.vlayout.addWidget(self.label_Titel)
#
#     Tabelle 
#
      self.hlayout=QtWidgets.QHBoxLayout()
      self.table = QtWidgets.QTableView(self)
      self.table.setSortingEnabled(False)
      self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
      self.rows=0
      self.columns=3
      self.table.setFocusPolicy(QtCore.Qt.NoFocus)
      self.table.setShowGrid(False)
      self.model=TableModel(self.rows, self.columns, self.table)
#
#     Header beschriften
#
      self.model.setHeaderData(0,QtCore.Qt.Horizontal,T.t("detail.zeit"))
      self.model.setHeaderData(1,QtCore.Qt.Horizontal,T.t("detail.spannung"))
      self.model.setHeaderData(2,QtCore.Qt.Horizontal,T.t("detail.strom"))
      self.table.setModel(self.model)
      self.dataFont= QtGui.QFont()
      metrics= QtGui.QFontMetrics(self.dataFont)
      item_width= metrics.boundingRect(" 00:00:0000 ").width()
      self.table.horizontalHeader().setDefaultSectionSize(item_width+2)
      self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
#
#     kein Vertical Header
#
      self.table.verticalHeader().setVisible(False)
      self.table.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Fixed)
#
#     Zeilenhöhe anpassen
#
      item_height=metrics.height()
      self.table.verticalHeader().setDefaultSectionSize(item_height+2)
      self.table.setMinimumWidth(item_width*3+30)   # Mac-App: Tabelle nicht zusammenquetschen

      self.hlayout.addWidget(self.table)
#
#     Plot window
#
      # Mac-App: eingebautes Diagramm (QtCharts) statt gnuplot
      self.chartbox = QtWidgets.QWidget(self)
      cvl = QtWidgets.QVBoxLayout(self.chartbox)
      cvl.setContentsMargins(0,0,0,0)
      self.charts = []
      for titel, farbe in ((T.KText("w_ausw.y_u"), QtGui.QColor("#1f5fbf")),
                           (T.KText("w_ausw.y_i"), QtGui.QColor("#2e8b3d"))):
         chart = QtCharts.QChart()
         chart.legend().hide()
         chart.setTitle(titel)
         # Mac-App: Titel in Kurvenfarbe, fett / title in curve colour, bold
         tf = QtGui.QFont(); tf.setPointSize(13); tf.setBold(True); chart.setTitleFont(tf); chart.setTitleBrush(QtGui.QBrush(farbe))
         chart.setMargins(QtCore.QMargins(4,4,4,4))
         serie = QtCharts.QLineSeries()
         pen = QtGui.QPen(farbe); pen.setWidth(2); serie.setPen(pen)
         chart.addSeries(serie)
         ax = QtCharts.QValueAxis(); ax.setLabelFormat("%.1f"); ax.setTitleText(T.t("c_alcplot.minuten"))
         ay = QtCharts.QValueAxis(); ay.setLabelFormat("%.2f")
         chart.addAxis(ax, QtCore.Qt.AlignBottom); chart.addAxis(ay, QtCore.Qt.AlignLeft)
         serie.attachAxis(ax); serie.attachAxis(ay)
         from .diagramm import ZoomAnsicht   # Mac-App 3.1: Rechteck-Zoom / rectangle zoom
         view = ZoomAnsicht(chart)
         view.setMinimumHeight(self.plotsize//2)
         cvl.addWidget(view)
         self.charts.append((serie, ax, ay))
         self.ansichten = getattr(self, "ansichten", []) + [view]
      # Mac-App 0.8.9: zuschaltbare berechnete Kurve (Leistung, Energie, Ri-Schätzwert) als drittes Diagramm
      # 0.8.9: optional computed curve (power, energy, Ri estimate) as a third chart
      from . import auswertung as AW
      farbe = QtGui.QColor("#8b1fbf")
      chart = QtCharts.QChart(); chart.legend().hide()
      tf = QtGui.QFont(); tf.setPointSize(13); tf.setBold(True); chart.setTitleFont(tf); chart.setTitleBrush(QtGui.QBrush(farbe))
      chart.setMargins(QtCore.QMargins(4,4,4,4))
      serie = QtCharts.QLineSeries(); pen = QtGui.QPen(farbe); pen.setWidth(2); serie.setPen(pen)
      chart.addSeries(serie)
      ax = QtCharts.QValueAxis(); ax.setLabelFormat("%.1f"); ax.setTitleText(T.t("c_alcplot.minuten"))
      ay = QtCharts.QValueAxis(); ay.setLabelFormat("%.2f")
      chart.addAxis(ax, QtCore.Qt.AlignBottom); chart.addAxis(ay, QtCore.Qt.AlignLeft)
      serie.attachAxis(ax); serie.attachAxis(ay)
      from .diagramm import ZoomAnsicht
      self.zusatz_ansicht = ZoomAnsicht(chart)
      self.zusatz_ansicht.setMinimumHeight(self.plotsize//2)
      self.zusatz_ansicht.setVisible(False)
      cvl.addWidget(self.zusatz_ansicht)
      self.zusatz = (chart, serie, ax, ay)
      self.lblPlot = QtWidgets.QLabel(T.t("c_alcplot.ab_vier_messwerten"))
      self.lblPlot.setAlignment(QtCore.Qt.AlignCenter)
      cvl.addWidget(self.lblPlot)
      self.chartbox.setFixedWidth(self.plotsize)
      self.hlayout.addWidget(self.chartbox)
      self.vlayout.addLayout(self.hlayout)

      self.hlayout2=QtWidgets.QHBoxLayout()

      self.button_Beenden = QtWidgets.QPushButton()
      self.button_Beenden.setFixedWidth(60)
      self.button_Beenden.setText("OK")

      self.hlayout2.addWidget(self.button_Beenden)
      self.hlayout2.addStretch(1)
      self.hlayout2.addWidget(QtWidgets.QLabel(AW_TEXTE["zusatz"]))
      self.zusatz_wahl = QtWidgets.QComboBox()
      self.zusatz_wahl.addItem(AW_TEXTE["keine"], "")
      for k, t in AW.BERECHNET:
         self.zusatz_wahl.addItem(t, k)
      self.zusatz_wahl.setToolTip(AW_TEXTE["tip"])
      self.zusatz_wahl.currentIndexChanged.connect(self._zusatz_umschalten)
      self.hlayout2.addWidget(self.zusatz_wahl)
      self.vlayout.addLayout(self.hlayout2)
      self.button_Beenden.clicked.connect(self.do_exit)

#
#     Variablen initialisieren
# 
      self.kanal=kanal
      self.kanalnr=kanal.kanalnummer
      self.setWindowTitle(T.t("c_alcplot.titel_kanal", nr=self.kanalnr))
      self.label_Titel.setText(T.t("c_alcplot.messwerte_fuer_kanal", nr=self.kanalnr))
      self.starttime=0
      self.anzmess=0
      self.rowcount=0
      self.fromfile= False
      self.sig_refresh= kanal.sig_refresh
      self.sig_refresh.connect(self.refresh,QtCore.Qt.QueuedConnection)
#
#     Messwertdatei: Logdatei des Kanals, plotdatei: von GNUPLOT erzeugte Grafik
#
      self.messwertdatei="0_kanal%d.amw" % getattr(kanal, "schluessel", self.kanalnr)   # Mac-App 3.0: Schlüssel
      self.plotdatei="0_kanal%d.png" % getattr(kanal, "schluessel", self.kanalnr)

#
#  Signal Routine: Messwerte anzeigen, Plot erstellen
#
   def refresh(self):
      """Meßwerte neu einlesen und Tabelle/Kurve auffrischen; unsichtbare Fenster werden übersprungen.
      rereads the measurements and refreshes table/curve; hidden windows are skipped."""
      if not self.isVisible():
         return
      entries=[ ]
      try:
#
#        alte Plotdatei löschen
#
         if os.path.isfile(self.plotdatei):
            os.remove(self.plotdatei)
#
#        wir lesen die Messwerte entweder aus der laufenden Aufzeichnung ...
#
         if self.kanal.Aufz :
            if self.fromfile:
               self.fromfile= False
            entries= self.kanal.messwerte
            l=len(entries)
            t=self.kanal.TStart
            if t == self.starttime and l == self.anzmess:
               return
            self.starttime=t
            self.anzmess=l
         else:
#
#        oder aus der Logdatei
#
            if self.fromfile:
               return
            self.fromfile= True
            entries=[ ]
            if not os.path.isfile(self.messwertdatei):
               return
            f= open(self.messwertdatei,"r")
            for line in f:
               values=line.split(None)
               if values[0] == "#" :
                  continue
               entries.append(values)
            f.close()
      except EnvironmentError as e:
         reply=QtWidgets.QMessageBox.critical(self,T.t("c_alcplot.fehler"),T.t("c_alcplot.datei_fehler")+e.strerror,
                                              QtWidgets.QMessageBox.Ok,QtWidgets.QMessageBox.Ok)
         self.do_exit()
#
#     Tabelle leeren, wenn befüllt
#
      if self.rowcount > 0:
         self.model.removeRows(0,self.rowcount)
         self.rowcount=0
#
#     Tabelle befüllen
#
      for i, row in enumerate(entries):
         for j, col in enumerate(row):
            if j == 0 :
               item=QtGui.QStandardItem(str(datetime.timedelta(seconds=int(col))))
            else:
               item=QtGui.QStandardItem(col)
            item.setFont(self.dataFont)
            item.setTextAlignment(QtCore.Qt.AlignLeft)
            self.model.setItem(i,j,item)
         self.rowcount+=1

      self.label_Titel.setText(T.t("c_alcplot.anzahl_messwerte") % (len(entries),self.kanalnr))

      if len(entries) < 4 :
         self.lblPlot.setVisible(True)
         for serie,ax,ay in self.charts:
            serie.clear()
         return
      self.lblPlot.setVisible(False)
      for spalte,(serie,ax,ay) in zip((1,2),self.charts):
         punkte=[]
         from .restzeit import ausduennen    # Mac-App 0.4.0: Kurve ausdünnen / thin the curve
         for row in ausduennen(entries, 3000):
            try:
               punkte.append(QtCore.QPointF(float(row[0])/60.0, float(row[spalte])))
            except (ValueError, IndexError):
               pass
         serie.replace(punkte)
         # Mac-App 3.1: beim Zoomen die Achsen nicht zurücksetzen / keep axes while zoomed
         if punkte and not self.ansichten[spalte-1].gezoomt():
            xs=[p.x() for p in punkte]; ys=[p.y() for p in punkte]
            ax.setRange(min(xs), max(xs) if max(xs)>min(xs) else min(xs)+1)
            lo,hi=min(ys),max(ys)
            rand=(hi-lo)*0.05 or 0.1
            ay.setRange(lo-rand, hi+rand)
            if spalte == 1:
               # Mac-App 0.9.1: Spannungsachse ohne Leerlauf-/Abklemmspitzen (Strom ≈ 0)
               # Mac app 0.9.1: voltage axis without no-load/disconnect spikes (current ≈ 0)
               from . import kurvenachse as KA
               us, is_ = [], []
               for row in ausduennen(entries, 3000):
                  try:
                     u, i = float(row[1]), float(row[2])
                  except (ValueError, IndexError):
                     continue
                  us.append(u); is_.append(i)
               b = KA.bereich(us, is_)
               if b:
                  ay.setRange(b[0], b[1])
      if self.zusatz_wahl.currentData():
         self.zusatz_zeichnen()


#
#  Mac-App 0.8.9: berechnete Zusatzkurve aus der Meßdatei (Vorzeichen des Stroms aus den Umschaltnotizen)
#  0.8.9: computed extra curve from the measurement file (current sign from the switch notes)
#
   def _zusatz_umschalten(self, *a):
      self.zusatz_ansicht.setVisible(bool(self.zusatz_wahl.currentData()))
      self.zusatz_zeichnen()

   def zusatz_zeichnen(self):
      """Zeichnet die gewählte berechnete Zusatzkurve (Leistung, Energie, Innenwiderstand) aus der Meßdatei.
      draws the chosen computed extra curve (power, energy, internal resistance) from the log file."""
      from . import auswertung as AW
      chart, serie, ax, ay = self.zusatz
      y = self.zusatz_wahl.currentData()
      if not y:
         serie.clear(); return
      chart.setTitle(dict(AW.BERECHNET)[y])
      lauf = AW.lauf_lesen(getattr(self.kanal, "logfilename", None) or self.messwertdatei)
      werte = AW.reihe(lauf, "zeit", y) if lauf else []
      if len(werte) > 3000:
         werte = werte[::len(werte)//3000 + 1] + [werte[-1]]
      serie.replace([QtCore.QPointF(a, b) for a, b in werte])
      self.zusatz_werte = werte
      if werte and not self.zusatz_ansicht.gezoomt():
         xs=[p[0] for p in werte]; ys=[p[1] for p in werte]
         ax.setRange(min(xs), max(xs) if max(xs)>min(xs) else min(xs)+1)
         rand=(max(ys)-min(ys))*0.05 or 0.1
         ay.setRange(min(ys)-rand, max(ys)+rand)

#
#  Action Script: Fenster schließen ---
#
   def do_exit(self):
      self.close()

