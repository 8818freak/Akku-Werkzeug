# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Verlauf von Kapazität und Innenwiderstand je Akku, Alterungswarnung, Diagramme (auch als Bild für den PDF-Bericht).
# Mac app extension to pyalc7t (GPLv2 or later):
# history of capacity and internal resistance per battery, ageing warning, charts (also as image for the PDF report).
#
# Datengrundlage: gesundheit.bewerten (Kapazitätsmessungen aus der Datenbank, Innenwiderstands-Schätzungen aus
# den Meßdateien).  warnung()/daten() brauchen kein Qt-Fenster; bild()/temperaturbild() brauchen eine
# QApplication (wird bei Bedarf angelegt).
# Data basis: gesundheit.bewerten (capacity measurements from the database, internal resistance estimates from
# the measurement files).  warnung()/daten() need no Qt window; bild()/temperaturbild() need a QApplication
# (created on demand).
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
import datetime

from PySide6 import QtCore, QtGui, QtWidgets

from . import gesundheit as GES

NAME = "pyalc7t"                 # Schlüssel-Präfix in ALCCONFIG / key prefix in ALCCONFIG
STD_KAP = 80                     # Std.-Schwelle: Kapazität unter X % der Nennkapazität / default threshold
STD_RI = 50                      # Std.-Schwelle: Ri-Anstieg über Y % / default threshold

FARBE_KAP = "#1f5fbf"
FARBE_RI = "#c0392b"
FARBE_SCHWELLE = "#d80"
FARBE_RI_HAND = "#7d3c98"        # Mac-App 0.9.4: Ri von Hand (Vierleiter) / manual Ri (four-wire)


# --------------------------------------------------------------------------- Einstellungen / settings
def schwellen():
   """(Kapazitätsschwelle %, Ri-Anstiegsschwelle %) aus ALCCONFIG.
   (capacity threshold %, Ri increase threshold %) from ALCCONFIG."""
   try:
      from .alcconfig import ALCCONFIG
      k = float(ALCCONFIG.get(NAME, "alterung_kap", STD_KAP))
      r = float(ALCCONFIG.get(NAME, "alterung_ri", STD_RI))
      return k, r
   except Exception:
      return float(STD_KAP), float(STD_RI)


def schwellen_setzen(kap, ri):
   """Schwellen für die Alterungswarnung (Kapazität, Innenwiderstand) speichern.
   stores the thresholds for the ageing warning (capacity, internal resistance)."""
   from .alcconfig import ALCCONFIG
   ALCCONFIG.put(NAME, "alterung_kap", int(round(kap)))
   ALCCONFIG.put(NAME, "alterung_ri", int(round(ri)))
   try:
      ALCCONFIG.save()
   except (_AlcConfigError, AttributeError):
      _plog.debug("schwellen_setzen", exc_info=True)


# --------------------------------------------------------------------------- Daten / data
def _zeit(s):
   """Datumstext in mehreren Formaten → datetime oder None. / date text in several formats → datetime or None."""
   for f in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
      try:
         return datetime.datetime.strptime((s or "").strip(), f)
      except ValueError:
         pass
   return None


def _median(werte):
   """Median der Werte, None bei leerer Liste. / median of the values, None for an empty list."""
   w = sorted(werte)
   n = len(w)
   if not n:
      return None
   return w[n // 2] if n % 2 else (w[n // 2 - 1] + w[n // 2]) / 2.0


def daten(nummer, bewertung=None):
   """Verlaufsdaten eines Akkus.
   History data of a battery.

   Liefert dict(nummer, cnenn, zellen, kap=[(datetime, Ah, % Nenn oder None)],
   ri=[(datetime, Ohm je Zelle)] (Median je Vorgang), bewertung) oder None, wenn der Akku fehlt.
   Returns dict(...) or None if the battery does not exist."""
   from .akkudb import akku
   a = akku(nummer)
   if a is None:
      return None
   e = bewertung or GES.bewerten(nummer)
   cnenn = a["cnenn"] or 0
   zellen = max(a["zellen"] or 1, 1)
   kap = []
   for d, ah in e.get("kapazitaeten", []):
      t = _zeit(d)
      if t is not None:
         kap.append((t, ah, (100.0 * ah / cnenn) if cnenn else None))
   # zeitlich ordnen (nachträglich importierte ältere Messungen stehen in der Datenbank weiter hinten)
   # sort by time (older measurements imported later come last in the database)
   kap.sort(key=lambda x: x[0])
   je = {}
   for d, _k, r, _w in e.get("widerstaende", []):
      t = _zeit(d)
      if t is not None:
         je.setdefault(t, []).append(r / zellen)
   ri = [(t, _median(v)) for t, v in sorted(je.items())]
   # Mac-App 0.9.4: Innenwiderstand von Hand (Vierleiter) als EIGENE Reihe – andere Meßart, nie mit den Schätzwerten
   # aus Stromsprüngen gemischt. [(datetime, Ω je Zelle, Ladezustand)]
   # 0.9.4: internal resistance by hand (four-wire) as a SEPARATE series – never mixed with the estimates.
   try:
      from . import handeingabe as H
      ri_hand = [(t, m / 1000.0, lz) for t, m, lz in H.ri_verlauf(nummer)]
   except Exception:
      _plog.debug("daten: Ri von Hand fehlt", exc_info=True)
      ri_hand = []
   return dict(nummer=nummer, cnenn=cnenn, zellen=zellen, kap=kap, ri=ri, ri_hand=ri_hand, bewertung=e)


def _ri_anstieg(ri):
   """Ri-Anstieg in % gegenüber der Anfangszeit (Median der ersten bis zu 2 Werte gegen Median der letzten
   bis zu 3 Werte); None bei weniger als 2 Werten.
   Ri increase in % against the beginning (median of first up to 2 values vs. median of last up to 3);
   None with fewer than 2 values."""
   if len(ri) < 2:
      return None, None, None
   n_anf = 1 if len(ri) < 4 else 2
   anf = _median([r for _, r in ri[:n_anf]])
   jetzt = _median([r for _, r in ri[n_anf:][-3:]])
   if not anf:
      return None, None, None
   return 100.0 * (jetzt - anf) / anf, anf, jetzt


def _ri_hand_anstieg(d):
   """Mac-App 0.9.4: (erster, aktueller, %) des Ri von Hand in Ω je Zelle (handeingabe.ri_anstieg) oder None.
   0.9.4: (first, current, %) of the manual Ri in Ω per cell, or None."""
   w = d.get("ri_hand") or []
   if not w:
      return None
   from . import handeingabe as H
   r = H.ri_anstieg(None, werte=w)
   return (r[0], r[1], r[2]) if r else None


def _sp_werkzeuge(sprache):
   """Mac-App 0.9.1: (Sprachcode, Übersetzer, Zahl, Datum) für Anzeige-Texte; Deutsch bleibt wie bisher.
   (language code, translator, number, date) for display texts; German stays as before."""
   from . import texte as T
   sp = T.sprache_pruefen(sprache) if sprache else T.sprache()
   if sp == "de":
      return sp, (lambda x: x), GES.zahl, (lambda t: t.strftime("%d.%m.%Y"))
   return (sp, (lambda x: T.uebersetzen(x, sp)), (lambda x, st=3: T.Zahl(x, st).text(sp)),
           (lambda t: T.Datum(t).text(sp)))


def warnung(nummer, schwelle_kap=None, schwelle_ri=None, d=None, sprache="de"):
   """Alterungswarnung als Text oder None (ohne Qt-Fenster nutzbar). sprache (Mac-App 0.9.1): Vorgabe Deutsch
   (gespeicherte/verglichene Texte), Anzeige-Aufrufer geben ihre Sprache an.
   Ageing warning as text or None. sprache: default German (stored/compared texts), display callers pass theirs.
   Ageing warning as text or None (usable without a Qt window).

   Warnt, wenn die zuletzt gemessene Kapazität unter schwelle_kap % der Nennkapazität liegt oder der
   Innenwiderstand je Zelle seit Beginn der Aufzeichnung um mehr als schwelle_ri % gestiegen ist.
   Ohne Angabe gelten die Schwellen aus ALCCONFIG (Std. 80 % bzw. 50 %).
   Warns when the last measured capacity is below schwelle_kap % of nominal or the internal resistance per
   cell has risen by more than schwelle_ri % since the start of recording.  Defaults from ALCCONFIG."""
   sk, sr = schwellen()
   sk = sk if schwelle_kap is None else float(schwelle_kap)
   sr = sr if schwelle_ri is None else float(schwelle_ri)
   d = d or daten(nummer)
   if d is None:
      return None
   _sp, u, zahl, tag = _sp_werkzeuge(sprache)
   teile = []
   if d["kap"] and d["kap"][-1][2] is not None and d["kap"][-1][2] < sk:
      t, ah, p = d["kap"][-1]
      teile.append(u(T.KText("c_verlauf.kapazitaet_ah_nennkapazitaet_schwelle")) % (
         zahl(ah), round(p), round(sk), tag(t)))
   anstieg, anf, jetzt = _ri_anstieg(d["ri"])
   if anstieg is not None and anstieg > sr:
      teile.append(u(T.KText("c_verlauf.innenwiderstand_m_je_zelle")) % (
         zahl(anf * 1000, 0), zahl(jetzt * 1000, 0), round(anstieg), round(sr)))
   # Mac-App 0.9.4: Ri von Hand getrennt bewertet (gleicher Ladezustand) / manual Ri rated separately (same state)
   rh = _ri_hand_anstieg(d)
   if rh is not None and rh[2] > sr:
      teile.append(T.t("c_hand094.warnung_ri_hand", _sp, erster=zahl(rh[0] * 1000, 1), aktuell=zahl(rh[1] * 1000, 1),
                       prozent=round(rh[2]), schwelle=round(sr)))
   if not teile:
      return None
   return u(T.KText("c_verlauf.alterung")) + " ".join(teile)


def html(nummer, d=None, ueberschrift=True, mit_warnung=True, sprache=None):
   """HTML-Baustein: Alterungswarnung und Kurzverlauf (für Akku-Ansicht und Bericht). sprache (Mac-App 0.9.1):
   Vorgabe Programmsprache. / HTML snippet: ageing warning and short history (for battery view and report).
   sprache: default program language."""
   d = d or daten(nummer)
   if d is None:
      return ""
   sp, u, zahl, tag = _sp_werkzeuge(sprache)
   z = ["<p style='margin:6px 0 2px 0'><b>%s</b></p>" % u(T.KText("c_verlauf.verlauf"))] if ueberschrift else []
   w = warnung(nummer, d=d, sprache=sp) if mit_warnung else None
   if w:
      z.append("<p style='color:#d22;margin:2px 0'>▲ %s</p>" % w)
   if d["kap"]:
      t0, a0, p0 = d["kap"][0]
      t1, a1, p1 = d["kap"][-1]
      if len(d["kap"]) == 1:
         z.append("<p style='margin:2px 0'>%s</p>" % (u(T.KText("c_verlauf.kapazitaet_messung_ah")) % (
            tag(t1), zahl(a1), (" = %d %%" % round(p1)) if p1 is not None else "")))
      else:
         z.append("<p style='margin:2px 0'>%s</p>" % (u(T.KText("c_verlauf.kapazitaet_messungen_ah_ah")) % (
            len(d["kap"]), zahl(a0), (" = %d %%" % round(p0)) if p0 is not None else "", tag(t0),
            zahl(a1), (" = %d %%" % round(p1)) if p1 is not None else "", tag(t1))))
   else:
      z.append("<p style='margin:2px 0;color:gray'>%s</p>" % u(T.KText("c_verlauf.keine_vollstaendige_kapazitaetsmessung")))
   anstieg, anf, jetzt = _ri_anstieg(d["ri"])
   if anstieg is not None:
      z.append("<p style='margin:2px 0'>%s</p>" % (u(T.KText("c_verlauf.innenwiderstand_schaetzungen_m_je")) % (
         len(d["ri"]), zahl(anf * 1000, 0), zahl(jetzt * 1000, 0), round(anstieg))))
   elif d["ri"]:
      z.append("<p style='margin:2px 0'>%s</p>" % (u(T.KText("c_verlauf.innenwiderstand_m_je_zelle_2")) %
                                                    zahl(d["ri"][-1][1] * 1000, 0)))
   # Mac-App 0.9.4: Ri von Hand (Vierleiter) eigene Zeile / manual Ri own line
   if d.get("ri_hand"):
      rh = _ri_hand_anstieg(d)
      if rh is not None:
         z.append("<p style='margin:2px 0'>%s</p>" % T.t("c_hand094.verlauf_ri_hand_anstieg", sp,
                                                          anzahl=len(d["ri_hand"]), erster=zahl(rh[0] * 1000, 1),
                                                          aktuell=zahl(rh[1] * 1000, 1), prozent=round(rh[2])))
      else:
         z.append("<p style='margin:2px 0'>%s</p>" % T.t("c_hand094.verlauf_ri_hand", sp,
                                                          wert=zahl(d["ri_hand"][-1][1] * 1000, 1)))
   return "".join(z)


# --------------------------------------------------------------------------- Diagramme / charts
def _app():
   """QApplication sicherstellen, weil QtCharts Widgets braucht (auch im Dienst ohne Fenster).
   makes sure a QApplication exists, because QtCharts needs widgets (also in the headless service)."""
   app = QtWidgets.QApplication.instance()
   if app is None:
      app = QtWidgets.QApplication([])
   return app


def _ms(t):
   return float(QtCore.QDateTime(t).toMSecsSinceEpoch())


def diagramm(d, schwelle_kap=None, sprache=None):
   """QChart mit Kapazität (links, % Nenn bzw. Ah) und Innenwiderstand (rechts, mΩ je Zelle) über der Zeit.
   sprache (Mac-App 0.9.1): Beschriftung, Vorgabe Programmsprache.
   QChart with capacity (left, % nominal or Ah) and internal resistance (right, mΩ per cell) over time.
   sprache: labels, default program language."""
   from PySide6 import QtCharts
   sp, u, _zahl, _tag = _sp_werkzeuge(sprache)
   chart = QtCharts.QChart()
   chart.setTitle(u(T.KText("c_verlauf.akku_kapazitaet_innenwiderstand")) % d["nummer"])
   chart.legend().setAlignment(QtCore.Qt.AlignBottom)
   chart.setBackgroundRoundness(0)
   if schwelle_kap is None:
      schwelle_kap = schwellen()[0]
   prozent = bool(d["cnenn"])
   zeiten = [t for t, *_ in d["kap"]] + [t for t, _ in d["ri"]] + [t for t, *_ in d.get("ri_hand") or []]
   ax = QtCharts.QDateTimeAxis()
   ax.setFormat("dd.MM.yy" if sp == "de" else "yyyy-MM-dd")
   ax.setTitleText(u(T.KText("c_verlauf.datum")))
   if zeiten:
      t0, t1 = min(zeiten), max(zeiten)
      if (t1 - t0).total_seconds() < 86400:
         t0 -= datetime.timedelta(days=1); t1 += datetime.timedelta(days=1)
      rand = (t1 - t0) * 0.04
      ax.setRange(QtCore.QDateTime(t0 - rand), QtCore.QDateTime(t1 + rand))
   else:
      jetzt = datetime.datetime.now()
      ax.setRange(QtCore.QDateTime(jetzt - datetime.timedelta(days=30)), QtCore.QDateTime(jetzt))
   ax.setTickCount(5)
   chart.addAxis(ax, QtCore.Qt.AlignBottom)

   ay = QtCharts.QValueAxis()
   ay.setTitleText(u(T.KText("c_verlauf.kapazitaet")) if prozent else u(T.KText("w_neu.kapazitaet_ah")))
   ay.setLabelFormat("%.0f" if prozent else "%.2f")
   ay.setTitleBrush(QtGui.QBrush(QtGui.QColor(FARBE_KAP)))
   chart.addAxis(ay, QtCore.Qt.AlignLeft)
   werte = [(p if prozent else a) for _, a, p in d["kap"]]
   if prozent:
      oben = max(werte + [100.0, float(schwelle_kap)]) * 1.08
      unten = max(0.0, min(werte + [float(schwelle_kap)]) - 15)
      ay.setRange(unten, oben)
   elif werte:
      ay.setRange(0, max(werte) * 1.15)
   else:
      ay.setRange(0, 1)
   ay.applyNiceNumbers()

   if d["kap"]:
      linie = QtCharts.QLineSeries(); linie.setName(u(T.KText("c_verlauf.kapazitaet_2")))
      pen = QtGui.QPen(QtGui.QColor(FARBE_KAP)); pen.setWidthF(2.2); linie.setPen(pen)
      punkte = QtCharts.QScatterSeries(); punkte.setMarkerSize(8)
      punkte.setColor(QtGui.QColor(FARBE_KAP)); punkte.setBorderColor(QtGui.QColor(FARBE_KAP))
      for (t, _a, _p), w in zip(d["kap"], werte):
         linie.append(_ms(t), w); punkte.append(_ms(t), w)
      for s in (linie, punkte):
         chart.addSeries(s); s.attachAxis(ax); s.attachAxis(ay)
      chart.legend().markers(punkte)[0].setVisible(False)
      if prozent:
         sw = QtCharts.QLineSeries(); sw.setName(u(T.KText("c_verlauf.schwelle")) % round(schwelle_kap))
         pen = QtGui.QPen(QtGui.QColor(FARBE_SCHWELLE)); pen.setStyle(QtCore.Qt.DashLine); pen.setWidthF(1.4)
         sw.setPen(pen)
         a, b = ax.min(), ax.max()
         sw.append(float(a.toMSecsSinceEpoch()), schwelle_kap); sw.append(float(b.toMSecsSinceEpoch()), schwelle_kap)
         chart.addSeries(sw); sw.attachAxis(ax); sw.attachAxis(ay)

   ri_hand = d.get("ri_hand") or []
   if d["ri"] or ri_hand:
      ar = QtCharts.QValueAxis()
      ar.setTitleText(u(T.KText("c_verlauf.ri_m_zelle")))
      ar.setLabelFormat("%.0f")
      ar.setTitleBrush(QtGui.QBrush(QtGui.QColor(FARBE_RI)))
      chart.addAxis(ar, QtCore.Qt.AlignRight)
      rw = [r * 1000 for _, r in d["ri"]]
      hw = [r * 1000 for _, r, _lz in ri_hand]
      ar.setRange(0, max(rw + hw) * 1.25)
      ar.applyNiceNumbers()
      linie = QtCharts.QLineSeries(); linie.setName(u(T.KText("c_verlauf.innenwiderstand"))[:1].upper() + u(T.KText("c_verlauf.innenwiderstand"))[1:])
      pen = QtGui.QPen(QtGui.QColor(FARBE_RI)); pen.setWidthF(2.0); pen.setStyle(QtCore.Qt.DotLine); linie.setPen(pen)
      punkte = QtCharts.QScatterSeries(); punkte.setMarkerSize(7)
      punkte.setMarkerShape(QtCharts.QScatterSeries.MarkerShapeRectangle)
      punkte.setColor(QtGui.QColor(FARBE_RI)); punkte.setBorderColor(QtGui.QColor(FARBE_RI))
      for (t, _r), w in zip(d["ri"], rw):
         linie.append(_ms(t), w); punkte.append(_ms(t), w)
      for s in ((linie, punkte) if d["ri"] else ()):
         chart.addSeries(s); s.attachAxis(ax); s.attachAxis(ar)
      if d["ri"]:
         chart.legend().markers(punkte)[0].setVisible(False)
      # Mac-App 0.9.4: Ri von Hand als eigene Reihe (Rauten, eigene Legende) / manual Ri as own series
      if ri_hand:
         hp = QtCharts.QScatterSeries(); hp.setMarkerSize(10); hp.setName(u(T.KText("c_hand094.reihe_ri_hand")))
         hp.setMarkerShape(QtCharts.QScatterSeries.MarkerShapeStar if hasattr(QtCharts.QScatterSeries,
                                                                              "MarkerShapeStar")
                           else QtCharts.QScatterSeries.MarkerShapeCircle)
         hp.setColor(QtGui.QColor(FARBE_RI_HAND)); hp.setBorderColor(QtGui.QColor(FARBE_RI_HAND))
         for (t, _r, _lz), w in zip(ri_hand, hw):
            hp.append(_ms(t), w)
         chart.addSeries(hp); hp.attachAxis(ax); hp.attachAxis(ar)
   return chart


def _rendern(chart, breite, hoehe, skala=2.0):
   """QChart in ein QImage zeichnen (breite×hoehe logische Punkte, skala-fach aufgelöst).
   Render a QChart into a QImage (width×height logical points, scale-times resolution)."""
   app = _app()
   szene = QtWidgets.QGraphicsScene()
   szene.addItem(chart)
   chart.setGeometry(QtCore.QRectF(0, 0, breite, hoehe))
   szene.setSceneRect(QtCore.QRectF(0, 0, breite, hoehe))
   app.processEvents()
   img = QtGui.QImage(int(breite * skala), int(hoehe * skala), QtGui.QImage.Format_ARGB32_Premultiplied)
   img.fill(QtGui.QColor("white"))
   p = QtGui.QPainter(img)
   p.setRenderHint(QtGui.QPainter.Antialiasing)
   p.setRenderHint(QtGui.QPainter.TextAntialiasing)
   szene.render(p, QtCore.QRectF(0, 0, img.width(), img.height()), QtCore.QRectF(0, 0, breite, hoehe))
   p.end()
   szene.removeItem(chart)
   return img


def _leerbild(breite, hoehe, text, skala=2.0):
   """Weißes Bild mit einem Hinweistext, wenn keine Daten für ein Diagramm da sind.
   white image with a hint text when there are no data for a chart."""
   _app()
   img = QtGui.QImage(int(breite * skala), int(hoehe * skala), QtGui.QImage.Format_ARGB32_Premultiplied)
   img.fill(QtGui.QColor("white"))
   p = QtGui.QPainter(img)
   p.scale(skala, skala)
   p.setPen(QtGui.QColor("gray"))
   p.drawRect(QtCore.QRectF(0.5, 0.5, breite - 1, hoehe - 1))
   p.drawText(QtCore.QRectF(0, 0, breite, hoehe), QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, text)
   p.end()
   return img


def bild(nummer, breite=640, hoehe=320, skala=2.0, d=None, sprache=None):
   """Verlaufsdiagramm als QImage (für den PDF-Bericht).  Größe in logischen Punkten, Bild skala-fach.
   sprache (Mac-App 0.9.1): Beschriftung, Vorgabe Programmsprache.
   History chart as QImage (for the PDF report).  Size in logical points, image scale-times larger."""
   _sp, u, _zahl, _tag = _sp_werkzeuge(sprache)
   d = d or daten(nummer)
   if d is None:
      return _leerbild(breite, hoehe, u(T.KText("c_verlauf.akku_erfasst")) % nummer, skala)
   if not d["kap"] and not d["ri"]:
      return _leerbild(breite, hoehe, u(T.KText("c_verlauf.akku_keine_kapazitaetsmessung_keine")) % nummer, skala)
   _app()
   return _rendern(diagramm(d, sprache=_sp), breite, hoehe, skala)


def temperaturen(pfad):
   """energie.temperaturen(pfad), falls vorhanden; sonst []. / energie.temperaturen if available, else []."""
   try:
      from . import energie
      werte = energie.temperaturen(pfad, mit_fuehler=True) or []     # 0.9.0: mit Fühler / with sensor
   except TypeError:                                                    # ältere Form / older signature
      werte = energie.temperaturen(pfad) or []
   except (ImportError, AttributeError):
      return []
   except Exception:
      _plog.debug("temperaturen: Temperaturen fehlen", exc_info=True)
      return []
   return [w for w in werte if w and len(w) >= 2 and w[0] is not None]


def temperaturbild(pfad, breite=640, hoehe=260, skala=2.0, sprache=None):
   """Temperaturverlauf eines Vorgangs (Akku/Trafo/Kühler über Minuten) als QImage, oder None ohne Daten.
   sprache (Mac-App 0.9.1): Beschriftung, Vorgabe Programmsprache.
   Temperature curve of one run (battery/transformer/heat sink over minutes) as QImage, or None without data."""
   werte = temperaturen(pfad)
   if not werte:
      return None
   _app()
   from PySide6 import QtCharts
   _sp, u, _zahl, _tag = _sp_werkzeuge(sprache)
   chart = QtCharts.QChart()
   chart.setTitle(u(T.KText("c_verlauf.temperaturverlauf")))
   chart.legend().setAlignment(QtCore.Qt.AlignBottom)
   chart.setBackgroundRoundness(0)
   ax = QtCharts.QValueAxis(); ax.setTitleText(u(T.KText("c_verlauf.minuten"))); ax.setLabelFormat("%.0f")
   ay = QtCharts.QValueAxis(); ay.setTitleText("°C"); ay.setLabelFormat("%.0f")
   chart.addAxis(ax, QtCore.Qt.AlignBottom); chart.addAxis(ay, QtCore.Qt.AlignLeft)
   alle = []
   for spalte, name, farbe in ((1, T.KText("c_verlauf.akku"), "#c0392b"), (2, T.KText("c_verlauf.trafo"), "#8e44ad"), (3, T.KText("c_verlauf.kuehler"), "#16a085"),
                               (4, T.KText("c_verlauf.fuehler"),
                                "#d35400")):            # 0.9.0: externer Fühler / external sensor
      pts = [(w[0] / 60.0, w[spalte]) for w in werte if len(w) > spalte and w[spalte] is not None]
      if not pts:
         continue
      s = QtCharts.QLineSeries(); s.setName(u(name))
      pen = QtGui.QPen(QtGui.QColor(farbe)); pen.setWidthF(2.0); s.setPen(pen)
      for x, y in pts:
         s.append(float(x), float(y))
      chart.addSeries(s); s.attachAxis(ax); s.attachAxis(ay)
      alle += pts
   if not alle:
      return None
   xs = [x for x, _ in alle]; ys = [y for _, y in alle]
   ax.setRange(min(xs), max(max(xs), min(xs) + 1))
   ay.setRange(min(ys) - 2, max(ys) + 2)
   ax.applyNiceNumbers(); ay.applyNiceNumbers()
   return _rendern(chart, breite, hoehe, skala)


# --------------------------------------------------------------------------- Dialog
class VerlaufDialog(QtWidgets.QDialog):
   """Verlaufsdiagramm, Alterungswarnung und Schwellen-Einstellung eines Akkus.
   History chart, ageing warning and threshold setting of a battery."""

   def __init__(self, parent, nummer):
      """Fenster mit Verlaufsdiagramm, Kennwerten und Temperaturbild eines Akkus aufbauen.
      builds the window with history chart, figures and temperature image of a battery."""
      super().__init__(parent)
      from PySide6 import QtCharts
      self.nummer = nummer
      self.setWindowTitle(T.t("c_verlauf.verlauf_akku") % nummer)
      self.resize(860, 640)
      lay = QtWidgets.QVBoxLayout(self)
      self.tabs = QtWidgets.QTabWidget()
      self.view = QtCharts.QChartView()
      self.view.setRenderHint(QtGui.QPainter.Antialiasing)
      self.tabs.addTab(self.view, T.t("c_verlauf.kapazitaet_innenwiderstand"))
      # Temperatur je Vorgang (nur wenn energie.temperaturen Daten liefert)
      # temperature per run (only if energie.temperaturen delivers data)
      tseite = QtWidgets.QWidget(); tl = QtWidgets.QVBoxLayout(tseite); tl.setContentsMargins(0, 6, 0, 0)
      self.vorgang = QtWidgets.QComboBox(); self.vorgang.currentIndexChanged.connect(self._temperatur)
      tl.addWidget(self.vorgang)
      self.tbild = QtWidgets.QLabel(); self.tbild.setAlignment(QtCore.Qt.AlignCenter)
      self.tbild.setMinimumHeight(260)
      tl.addWidget(self.tbild, 1)
      self.ttab = self.tabs.addTab(tseite, T.t("c_verlauf.temperatur"))
      lay.addWidget(self.tabs, 1)
      self.info = QtWidgets.QTextBrowser(); self.info.setMaximumHeight(140)
      lay.addWidget(self.info)
      unten = QtWidgets.QHBoxLayout()
      unten.addWidget(QtWidgets.QLabel(T.t("c_verlauf.warnen_kapazitaet_unter")))
      sk, sr = schwellen()
      self.sk = QtWidgets.QSpinBox(); self.sk.setRange(10, 100); self.sk.setSuffix(" %"); self.sk.setValue(int(sk))
      unten.addWidget(self.sk)
      unten.addWidget(QtWidgets.QLabel(T.t("c_verlauf.nennkapazitaet_innenwiderstand_anstieg_u")))
      self.sr = QtWidgets.QSpinBox(); self.sr.setRange(5, 500); self.sr.setSuffix(" %"); self.sr.setValue(int(sr))
      unten.addWidget(self.sr)
      b = QtWidgets.QPushButton(T.t("knopf.uebernehmen")); b.clicked.connect(self._schwellen)
      unten.addWidget(b); unten.addStretch(1)
      try:
         from .akkudb import hilfeknopf
         unten.addWidget(hilfeknopf(self, "verlauf"))
      except Exception:
         _plog.debug("VerlaufDialog.__init__: nur Hilfeknopf", exc_info=True)
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen")); zu.clicked.connect(self.accept)
      unten.addWidget(zu)
      lay.addLayout(unten)
      self._laden()

   def _laden(self):
      """Daten des Akkus neu holen und Diagramm sowie Kennwerte zeigen. / reloads the data and shows chart and figures."""
      self.d = daten(self.nummer)
      if self.d is None:
         self.info.setHtml(T.t("c_verlauf.akku_erfasst") % self.nummer); return
      self.view.setChart(diagramm(self.d, self.sk.value()))
      self.info.setHtml(html(self.nummer, d=self.d))
      from .akkudb import db
      self.vorgang.blockSignals(True)
      self.vorgang.clear()
      with db() as c:
         rows = c.execute("SELECT ende, programm, messdatei FROM vorgaenge WHERE nummer=? AND COALESCE(messdatei,'')<>'' "
                          "ORDER BY id DESC LIMIT 50", (self.nummer,)).fetchall()
      for r in rows:
         from . import programmnamen as _PN094     # Mac-App 0.9.4: neutraler Name / neutral name
         self.vorgang.addItem("%s · %s" % (r["ende"] or "?", _PN094.gespeichert_anzeige(r["programm"]) or "?"),
                              r["messdatei"])
      self.vorgang.blockSignals(False)
      self._temperatur()

   def _temperatur(self, *a):
      """Temperaturbild des gewählten Vorgangs zeigen, sonst einen Hinweis. / shows the temperature image of the chosen run, else a hint."""
      pfad = self.vorgang.currentData()
      img = temperaturbild(pfad, 760, 300, 1.0) if pfad else None
      if img is None:
         self.tbild.setPixmap(QtGui.QPixmap())
         self.tbild.setText(T.t("c_verlauf.diesen_vorgang_liegen_keine"))
      else:
         self.tbild.setPixmap(QtGui.QPixmap.fromImage(img))

   def _schwellen(self):
      schwellen_setzen(self.sk.value(), self.sr.value())
      self._laden()


def verlauf_zeigen(parent, nummer=None):
   """Zeigt den Verlauf eines Akkus; ohne Nummer wird erst nach dem Akku gefragt.
   Show history of a battery; without number let the user pick one first."""
   if not nummer:
      from .akkudb import akku_waehlen
      nummer = akku_waehlen(parent, T.t("c_verlauf.verlauf"), T.t("c_verlauf.welcher_akku"))
      if not nummer:
         return
   VerlaufDialog(parent, nummer).exec()


def einrichten(alc, menu):
   """Menüpunkt „Verlauf und Alterung …“ im Akkus-Menü / menu item in the batteries menu."""
   a = menu.addAction(T.t("c_verlauf.verlauf_alterung"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: verlauf_zeigen(alc.ui))
   alc.verlauf_aktion = a
   return a
