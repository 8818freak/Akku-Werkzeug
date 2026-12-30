# -*- coding: utf-8 -*-
# Mac-App 3.1: Diagramm-Hilfen – Zoom per Rechteck (Rechtsklick = zurück) und Gradient dU/dt
# Mac app 3.1: chart helpers – rectangle zoom (right click = back) and gradient dU/dt
#
from PySide6 import QtCore, QtGui, QtWidgets, QtCharts
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue


def x_achse_setzen(ax, lo, hi):
   """Mac-App 0.9.3: Zahlenachse mit runder Teilung und passenden Nachkommastellen (keine doppelten Beschriftungen).
   0.9.3: numeric axis with a nice division and matching decimals (no duplicate labels)."""
   from .kurvenachse import teilung
   von, bis, anzahl, stellen = teilung(lo, hi)
   ax.setRange(von, bis); ax.setTickCount(anzahl); ax.setLabelFormat("%%.%df" % stellen)


class ZoomAnsicht(QtCharts.QChartView):
   """QChartView mit Rechteck-Zoom (linke Maustaste ziehen) und Rechtsklick zurück zur Gesamtansicht.
   QChartView with rectangle zoom (drag with left button), right click back to the full view."""

   def __init__(self, chart, parent=None):
      """Ansicht mit Gummiband-Zoom und Kantenglättung anlegen. / creates the view with rubber band zoom and antialiasing."""
      super().__init__(chart, parent)
      self.setRubberBand(QtCharts.QChartView.RectangleRubberBand)
      self.setRenderHint(QtGui.QPainter.Antialiasing)
      self._stufen = 0
      self.setToolTip(T.t("c_diagramm.zoom_tip"))

   def gezoomt(self):
      return self._stufen > 0

   def mouseReleaseEvent(self, ev):
      """Rechtsklick setzt den Zoom zurück; jedes aufgezogene Rechteck zählt eine Zoomstufe.
      EN: a right click resets the zoom; each dragged rectangle counts as one zoom level."""
      if ev.button() == QtCore.Qt.RightButton:
         if self._stufen > 0:
            self.chart().zoomReset(); self._stufen = 0
         ev.accept()
         return
      if ev.button() == QtCore.Qt.LeftButton and self.rubberBand() != QtCharts.QChartView.NoRubberBand:
         self._stufen += 1
      super().mouseReleaseEvent(ev)


def gradient(werte, fenster_s=120.0):
   """werte: Liste (t in s, U in V) → Liste (t in s, dU/dt in mV/min), gleitend über fenster_s
   geglättet (Differenz über das Fenster statt Punkt zu Punkt).
   values: (t s, U V) → (t s, dU/dt mV/min), smoothed over the window."""
   erg = []
   if len(werte) < 3:
      return erg
   j = 0
   for i, (t, u) in enumerate(werte):
      while j < i and t - werte[j][0] > fenster_s:
         j += 1
      t0, u0 = werte[j]
      if t - t0 >= fenster_s * 0.5:
         erg.append(((t + t0) / 2.0, (u - u0) * 1000.0 / ((t - t0) / 60.0)))
   return erg


def gradient_chart(werte_min):
   """werte_min: (t in min, U in V) → QChart mit dU/dt in mV/min. / chart with dU/dt."""
   g = gradient([(t * 60.0, u) for t, u in werte_min])
   chart = QtCharts.QChart(); chart.legend().hide(); chart.setTitle(T.t("c_diagramm.gradient_titel"))
   tf = QtGui.QFont(); tf.setPointSize(13); tf.setBold(True); chart.setTitleFont(tf)
   chart.setTitleBrush(QtGui.QBrush(QtGui.QColor("#b5532c")))
   s = QtCharts.QLineSeries(); pen = QtGui.QPen(QtGui.QColor("#b5532c")); pen.setWidth(2); s.setPen(pen)
   s.replace([QtCore.QPointF(t / 60.0, v) for t, v in g])
   chart.addSeries(s)
   ax = QtCharts.QValueAxis(); ax.setTitleText(T.t("c_diagramm.minuten")); ax.setLabelFormat("%.0f")
   ay = QtCharts.QValueAxis(); ay.setLabelFormat("%.1f")
   chart.addAxis(ax, QtCore.Qt.AlignBottom); chart.addAxis(ay, QtCore.Qt.AlignLeft)
   s.attachAxis(ax); s.attachAxis(ay)
   if g:
      ys = [v for _, v in g]; lo, hi = min(ys), max(ys); rand = (hi - lo) * 0.05 or 1.0
      x_achse_setzen(ax, g[0][0] / 60.0, max(g[-1][0] / 60.0, g[0][0] / 60.0 + 1)); ay.setRange(lo - rand, hi + rand)
   return chart
