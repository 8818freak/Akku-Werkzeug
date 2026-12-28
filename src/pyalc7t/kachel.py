# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2): Kanal-Kachel fürs Hauptfenster.
# Farbiger Zustand, Füllstand (gemessene vs. Nennkapazität), Akkugesundheit,
# Mini-Kurve und Bedienknöpfe direkt in der Kanalspalte.
#
import subprocess
import datetime

from .alccore import *
from PySide6 import QtCore, QtWidgets

# Mac-App 0.8.10: aus den gemeinsamen Gestaltungswerten (gestaltung.toml, gleiche Werte wie bisher)
# 0.8.10: from the shared design values (gestaltung.toml, same values as before)
from . import gestaltung as _GESTALTUNG
FARBEN = _GESTALTUNG.kachel_farben()  # Hintergrund (halbtransparent, paßt zu hell und dunkel), Rand


def mitteilung(titel, text, art="info"):
   """Mitteilung (nicht blockierend): Mac Mitteilungszentrale, Windows/Linux Infobereich bzw. notify-send.
   art: fertig | fehler | erinnerung | info (je Art abschaltbar, hinweise.py).
   Notification (non-blocking): Mac Notification Center, Windows/Linux tray or notify-send (plattform.py)."""
   from . import plattform
   # DE: Mac-App 0.9.3 (zwölfter Windows-Test): Titel und Text in die Programmsprache (Katalog; Zahlen im Englischen
   #     mit Dezimalpunkt). Schon übersetzte Texte bleiben, wie sie sind.
   # EN: 0.9.3 (twelfth Windows test): title and text into the program language (catalogue; numbers with a decimal
   #     point in English). Already translated texts stay as they are.
   try:
      from . import texte as _T
      titel, text = _T.uebersetzen(titel), _T.uebersetzen(text)
   except Exception:
      pass
   plattform.mitteilung(titel, text, art)


def zahl(x, nk=3):
   """Zahl mit Dezimalkomma – für gespeicherte Texte (Logbuch, Ereignisse), daher immer deutsch.
   number with decimal comma – for stored texts (log book, events), therefore always German."""
   return ("%.*f" % (nk, x)).replace(".", ",")


def zahl_anzeige(x, nk=3):
   """Mac-App 0.9.2: Zahl für die ANZEIGE in der Kachel mit dem Dezimalzeichen der Programmsprache
   (texte/<code>/sprache.toml, Feld dezimal: Deutsch Komma, Englisch Punkt).
   Mac app 0.9.2: number for DISPLAY on the tile with the decimal sign of the program language
   (texte/<code>/sprache.toml, field dezimal: German comma, English point)."""
   T = _T()
   return T.Zahl(x, nk).text(T.sprache())


def _dezimal():
   """Mac-App 0.9.2: Dezimalzeichen der Programmsprache. / decimal sign of the program language."""
   T = _T()
   return T._sprachwert(T.sprache(), "dezimal", ".")


def _T():
   from . import texte as T
   return T


def _u(text):
   """Mac-App 0.9.1: Anzeige-Text in die Programmsprache (deutsche Vorlage bleibt im Code; Englisch über die
   Übersetzungstabelle). Für gezeichnete Texte und zusammengesetzte Zeilen, die qt_sprache nicht als Ganzes kennt.
   Mac app 0.9.1: display text into the program language (German template stays in the code; English via the
   translation table). For painted texts and composed lines that qt_sprache does not know as a whole."""
   from . import texte as T
   return T.uebersetzen(text)


# ---------------------------------------------------------------- Füllstandsbalken
class Fuellbalken(QtWidgets.QWidget):
   """Balken mit dem geschätzten Akkuinhalt im Verhältnis zur Nennkapazität.
   bar with the estimated battery content relative to the rated capacity."""
   def __init__(self):
      """Leerer Balken ohne Werte. / empty bar without values."""
      super().__init__()
      self.setFixedHeight(34)
      self.inhalt = None      # Ah im Akku (Schätzung) oder None
      self.nenn = 0.0         # Nennkapazität
      self.gemessen = None    # zuletzt gemessene Kapazität
      self.farbe = QtGui.QColor("#888")

   def setze(self, inhalt, nenn, gemessen, farbe):
      self.inhalt, self.nenn, self.gemessen, self.farbe = inhalt, nenn, gemessen, QtGui.QColor(farbe)
      self.update()

   def paintEvent(self, ev):
      """Zeichnet Rahmen, Füllung und die Beschriftung darunter. / draws frame, fill and the label below."""
      p = QtGui.QPainter(self)
      p.setRenderHint(QtGui.QPainter.Antialiasing)
      r = self.rect().adjusted(1, 1, -1, -14)
      pal = self.palette()
      p.setPen(QtGui.QPen(pal.color(QtGui.QPalette.Mid), 1))
      p.setBrush(pal.color(QtGui.QPalette.Base))
      p.drawRoundedRect(r, 4, 4)
      skala = max(self.nenn or 0, self.gemessen or 0, self.inhalt or 0) * 1.08
      if skala <= 0:
         return
      def x(ah):
         return r.left() + r.width() * min(ah / skala, 1.0)
      if self.inhalt is not None:
         f = QtCore.QRectF(r.left(), r.top(), x(self.inhalt) - r.left(), r.height())
         p.setPen(QtCore.Qt.NoPen)
         p.setBrush(self.farbe)
         p.drawRoundedRect(f, 4, 4)
      klein = QtGui.QFont(); klein.setPointSize(9); p.setFont(klein)
      # Mac-App 0.9.1: art = interner Schlüssel, text = Anzeige in der Programmsprache / key and display text
      for ah, art, farbe in ((self.nenn, "Nenn", pal.color(QtGui.QPalette.Text)),
                            (self.gemessen, "gemessen", QtGui.QColor("#d22"))):
         if not ah:
            continue
         text = _u(art)
         xx = x(ah)
         p.setPen(QtGui.QPen(farbe, 2, QtCore.Qt.DashLine if art == "gemessen" else QtCore.Qt.SolidLine))
         p.drawLine(QtCore.QPointF(xx, r.top() - 1), QtCore.QPointF(xx, r.bottom() + 1))
         p.setPen(farbe)
         br = p.fontMetrics().horizontalAdvance(text)
         tx = min(max(xx - br / 2, 0), self.width() - br)
         if art == "gemessen" and self.nenn and abs(x(self.nenn) - xx) < br + 4:
            tx = max(xx - br - 2, 0)
         p.drawText(QtCore.QPointF(tx, self.height() - 2), text)


# ---------------------------------------------------------------- Mini-Kurve
class MiniKurve(QtWidgets.QWidget):
   """Mac-App: kleiner Verlauf in der Kachel – links Spannungsskala (blau), rechts Stromskala (grün),
   unten Zeit seit Start. / Small plot in the tile with voltage axis (left), current axis (right), time (bottom)."""
   BLAU, GRUEN = "#3a7bd5", "#2e8b3d"

   def __init__(self):
      """Leere Kurve mit erklärendem Tooltip. / empty curve with an explanatory tooltip."""
      super().__init__()
      self.setFixedHeight(112)
      self.werte = []
      self.setToolTip("Verlauf seit Programmstart – blau mit Skala links: Spannung, grün mit Skala rechts: Strom, "
                      "unten die Zeit. Der Knopf „Kurven …“ zeigt beide Kurven groß mit Tabelle.")

   def setze(self, messwerte):
      self.werte = messwerte
      self.update()

   @staticmethod
   def _skala(lo, hi, mindest):
      """Gerundete Grenzen mit etwas Rand; mindest = kleinste Spanne. / Rounded limits with margin."""
      if hi - lo < mindest:
         m = (hi + lo) / 2; lo, hi = m - mindest / 2, m + mindest / 2
      rand = (hi - lo) * 0.08
      return lo - rand, hi + rand

   @staticmethod
   def _zeit(sek):
      """Sekunden als „h:mm h“ oder „n min“ für die Zeitachse. / seconds as "h:mm h" or "n min" for the time axis."""
      sek = int(round(sek))
      if sek >= 3600:
         return "%d:%02d h" % (sek // 3600, sek % 3600 // 60)
      return "%d min" % (sek // 60)

   def paintEvent(self, ev):
      """Zeichnet Spannung (blau, Skala links) und Strom (grün, Skala rechts) über der Zeit.
      draws voltage (blue, left scale) and current (green, right scale) over time."""
      p = QtGui.QPainter(self)
      p.setRenderHint(QtGui.QPainter.Antialiasing)
      pal = self.palette()
      f = QtGui.QFont(); f.setPointSize(10); p.setFont(f)
      fm = QtGui.QFontMetrics(f)
      pts = []
      from .restzeit import ausduennen         # Mac-App 0.4.0: höchstens ~2 Punkte je Bildpunkt / thin
      for w in ausduennen(self.werte, max(50, 2 * self.width())):
         try:
            pts.append((float(w[0]), float(w[1]), float(w[2])))
         except Exception:
            pass
      # Mac-App 0.9.2: Skalen vorab rechnen, Randbreite aus den wirklichen Beschriftungen (vorher wurde „-0,03 A“
      #   rechts abgeschnitten); Strom, der nie negativ ist, bekommt keine Achse unter 0.
      # 0.9.2: compute the scales first, margin width from the real labels (before, "-0.03 A" was clipped on the
      #   right); a current that is never negative gets no axis below 0.
      skalen = {}
      if len(pts) >= 2:
         for idx, mindest in ((2, 0.05), (1, 0.02)):
            vals = [q[idx] for q in pts]
            lo, hi = self._skala(min(vals), max(vals), mindest)
            if idx == 2 and min(vals) >= 0 and lo < 0:
               lo, hi = 0.0, max(hi, mindest)
            skalen[idx] = (lo, hi)

      def stellen(idx):
         lo, hi = skalen[idx]
         n = 2 if hi - lo < 1 or idx == 2 else 1
         return 3 if idx == 1 and hi - lo < 0.1 else n

      def beschriftung(idx, einheit):
         if idx not in skalen:
            return []
         lo, hi = skalen[idx]
         return ["%s %s" % (zahl_anzeige(lo + (hi - lo) * a_, stellen(idx)), einheit) for a_ in (0.0, 0.5, 1.0)]
      lbreite = max([fm.horizontalAdvance(x) for x in beschriftung(1, "V")] + [fm.horizontalAdvance("00,00 V")]) + 4
      rbreite = max([fm.horizontalAdvance(x) for x in beschriftung(2, "A")] + [fm.horizontalAdvance("0,00 A")]) + 6
      r = QtCore.QRectF(lbreite + 2, fm.height() + 4, self.width() - lbreite - rbreite - 4, self.height() - 2 * fm.height() - 8)
      p.setPen(QtGui.QPen(pal.color(QtGui.QPalette.Mid), 1))
      p.drawRect(r)
      if len(pts) < 2:
         p.setPen(pal.color(QtGui.QPalette.PlaceholderText))
         p.drawText(r, QtCore.Qt.AlignCenter, _u("noch keine Kurve"))
         return
      t0, t1 = pts[0][0], pts[-1][0]
      dt = max(t1 - t0, 1)
      gitter = QtGui.QColor(pal.color(QtGui.QPalette.Mid)); gitter.setAlpha(110)
      # Hilfslinien (Viertel) / grid lines (quarters)
      p.setPen(QtGui.QPen(gitter, 1, QtCore.Qt.DotLine))
      for k in (1, 2, 3):
         y = r.top() + r.height() * k / 4
         p.drawLine(QtCore.QPointF(r.left(), y), QtCore.QPointF(r.right(), y))
         x = r.left() + r.width() * k / 4
         p.drawLine(QtCore.QPointF(x, r.top()), QtCore.QPointF(x, r.bottom()))
      for idx, farbe in ((2, self.GRUEN), (1, self.BLAU)):
         lo, hi = skalen[idx]
         pfad = QtGui.QPainterPath()
         for i, q in enumerate(pts):
            xx = r.left() + r.width() * (q[0] - t0) / dt
            yy = r.bottom() - r.height() * (q[idx] - lo) / (hi - lo)
            (pfad.moveTo if i == 0 else pfad.lineTo)(xx, yy)
         p.setPen(QtGui.QPen(QtGui.QColor(farbe), 1.6))
         p.drawPath(pfad)
      # Skalen: oben, Mitte, unten / scales: top, middle, bottom
      def z(x, n):
         # Mac-App 0.9.2: Dezimalzeichen je Sprache / decimal sign per language
         return zahl_anzeige(x, n)
      for idx, farbe, einheit, links in ((1, self.BLAU, "V", True), (2, self.GRUEN, "A", False)):
         lo, hi = skalen[idx]
         n = stellen(idx)
         p.setPen(QtGui.QColor(farbe))
         for anteil in (0.0, 0.5, 1.0):
            wert = lo + (hi - lo) * anteil
            y = r.bottom() - r.height() * anteil
            text = "%s %s" % (z(wert, n), einheit)
            if links:
               box = QtCore.QRectF(0, y - fm.height() / 2, lbreite - 2, fm.height())
               p.drawText(box, QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, text)
               p.drawLine(QtCore.QPointF(r.left() - 3, y), QtCore.QPointF(r.left(), y))
            else:
               box = QtCore.QRectF(r.right() + 4, y - fm.height() / 2, rbreite, fm.height())
               p.drawText(box, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
               p.drawLine(QtCore.QPointF(r.right(), y), QtCore.QPointF(r.right() + 3, y))
      # Zeitachse / time axis
      p.setPen(pal.color(QtGui.QPalette.WindowText))
      yb = r.bottom() + 2
      for anteil, ausr in ((0.0, QtCore.Qt.AlignLeft), (0.5, QtCore.Qt.AlignHCenter), (1.0, QtCore.Qt.AlignRight)):
         x = r.left() + r.width() * anteil
         w = 80
         bx = x if anteil == 0 else (x - w / 2 if anteil == 0.5 else x - w)
         p.drawText(QtCore.QRectF(bx, yb, w, fm.height()), ausr | QtCore.Qt.AlignTop, self._zeit((t1 - t0) * anteil))
      # Legende oben / legend on top
      f2 = QtGui.QFont(f); f2.setBold(True); p.setFont(f2); fm2 = QtGui.QFontMetrics(f2)
      x = r.left()
      for text, farbe in ((_u("Spannung (links)"), self.BLAU), (_u("Strom (rechts)"), self.GRUEN)):
         ym = fm.height() / 2 + 1
         p.setPen(QtGui.QPen(QtGui.QColor(farbe), 3)); p.drawLine(QtCore.QPointF(x, ym), QtCore.QPointF(x + 14, ym))
         x += 18
         p.setPen(QtGui.QColor(farbe))
         p.drawText(QtCore.QRectF(x, 0, fm2.horizontalAdvance(text) + 2, fm.height() + 2), QtCore.Qt.AlignVCenter, text)
         x += fm2.horizontalAdvance(text) + 14


# ---------------------------------------------------------------- Kachel
class Kachel(QtWidgets.QFrame):
   """Kachel eines Kanals: Zustand, Meßwerte, Programmwahl, Akku, Restzeit und Knöpfe.
   tile of one channel: state, readings, program choice, battery, remaining time and buttons."""
   def __init__(self, kanal):
      """Baut alle Bedienelemente der Kachel auf. / builds all controls of the tile."""
      super().__init__()
      self.kanal = kanal
      self.setObjectName("kachel")
      self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
      v = QtWidgets.QVBoxLayout(self)
      v.setSpacing(6)

      # Mac-App: Farbe nur im Kopfband und am Rand, Inhalt bleibt klar
      self.kopfband = QtWidgets.QFrame(); self.kopfband.setObjectName("kopfband")
      kopf = QtWidgets.QHBoxLayout(self.kopfband); kopf.setContentsMargins(10, 6, 10, 6)
      self.titel = QtWidgets.QLabel("Kanal %d" % kanal.kanalnummer)
      f = QtGui.QFont(); f.setPointSize(f.pointSize() + 4); f.setBold(True)
      self.titel.setFont(f)
      self.zustand = QtWidgets.QLabel("–")
      self.zustand.setMinimumWidth(QtGui.QFontMetrics(QtGui.QFont()).horizontalAdvance("nicht verbunden") + 16)
      self.zustand.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
      fz = QtGui.QFont(); fz.setBold(True); self.zustand.setFont(fz)
      kopf.addWidget(self.titel); kopf.addStretch(1); kopf.addWidget(self.zustand)
      v.addWidget(self.kopfband)

      self.akku = QtWidgets.QLabel("kein Akku zugeordnet")
      self.akku.setWordWrap(True)
      self.akku.setFixedHeight(self.akku.fontMetrics().lineSpacing() * 2 + 4)
      self.akku.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
      self.akku.setTextInteractionFlags(QtCore.Qt.LinksAccessibleByMouse)
      self.akku.linkActivated.connect(self.akku_info)
      v.addWidget(self.akku)

      self.warnung = QtWidgets.QLabel("")
      self.warnung.setWordWrap(True)
      self.warnung.setStyleSheet("color: #f55; font-weight: bold")
      self.warnung.setFixedHeight(self.warnung.fontMetrics().lineSpacing() * 2 + 4)
      v.addWidget(self.warnung)

      gross = QtWidgets.QHBoxLayout()
      fg = QtGui.QFont(); fg.setPointSize(fg.pointSize() + 8); fg.setBold(True)
      leer = "–%s–––" % _dezimal()       # Mac-App 0.9.2: Platzhalter je Sprache / placeholder per language
      self.u = QtWidgets.QLabel(leer + " V"); self.u.setFont(fg)
      self.i = QtWidgets.QLabel(leer + " A"); self.i.setFont(fg)
      self.i.setAlignment(QtCore.Qt.AlignRight)
      gross.addWidget(self.u); gross.addStretch(1); gross.addWidget(self.i)
      v.addLayout(gross)
      self.dauer = QtWidgets.QLabel("")
      self.dauer.setFixedHeight(self.dauer.fontMetrics().lineSpacing() + 2)
      v.addWidget(self.dauer)
      # Mac-App: Restlaufzeit (Schritt, gesamt, Endzeit) – zwei kurze Zeilen, feste Höhe
      self.restzeit = QtWidgets.QLabel("")
      fr = QtGui.QFont(); fr.setPointSize(fr.pointSize() - 1); self.restzeit.setFont(fr)
      self.restzeit.setWordWrap(True)
      self.restzeit.setFixedHeight(QtGui.QFontMetrics(fr).lineSpacing() * 2 + 4)
      self.restzeit.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
      v.addWidget(self.restzeit)
      from .restzeit import Glaetter
      self._glaetter = Glaetter()

      self.balken = Fuellbalken()
      v.addWidget(self.balken)
      self.fuelltext = QtWidgets.QLabel("")
      self.fuelltext.setWordWrap(True)
      self.fuelltext.setFixedHeight(self.fuelltext.fontMetrics().lineSpacing() * 2 + 4)
      self.fuelltext.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
      v.addWidget(self.fuelltext)
      self.gesundheit = QtWidgets.QLabel("")
      self.gesundheit.setWordWrap(True)
      self.gesundheit.setFixedHeight(self.gesundheit.fontMetrics().lineSpacing() * 2 + 4)
      self.gesundheit.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
      v.addWidget(self.gesundheit)

      self.kurve = MiniKurve()
      v.addWidget(self.kurve)

      # Mac-App: Werte als Raster, links eingestellt, rechts gemessen
      # DE: Mac-App 0.9.2: Ist die Kachel zu schmal für vier Spalten, steht „Gemessen“ unter „Eingestellt“
      #     (_anordnen); die Namen behalten ihre volle (übersetzte) Breite, nichts wird abgeschnitten.
      # EN: Mac app 0.9.2: if the tile is too narrow for four columns, "Measured" goes below "Set" (_anordnen);
      #     the names keep their full (translated) width, nothing is cut off.
      raster = QtWidgets.QGridLayout()
      raster.setHorizontalSpacing(8); raster.setVerticalSpacing(2)
      self.raster = raster
      fk = QtGui.QFont(); fk.setPointSize(fk.pointSize() - 1)
      fb = QtGui.QFont(fk); fb.setBold(True)
      self._titel_raster = []
      for titel in ("Eingestellt", "Gemessen"):
         t = QtWidgets.QLabel(titel); t.setFont(fb); self._titel_raster.append(t)
      links = ("Programm", "Akkutyp", "Zellen", "Nennspannung", "Nennkapazität", "Ladestrom", "Entladestrom")
      rechts = ("Spannung", "U max", "U min", "Delta-Peak", "Strom", "Geladen", "Entladen")
      self.wl = []; self.wr = []
      self._nl = []; self._nr = []
      fm = QtGui.QFontMetrics(fk)
      # Breite nach dem längsten möglichen Wert, damit nichts abgeschnitten wird
      breit_l = max(fm.horizontalAdvance(t) for t in ("Entl./Laden", "Auffrischen", "NiCd/NiMH", "99,999 Ah", "88,8 V")) + 6
      breit_r = max(fm.horizontalAdvance(t) for t in ("↓ 8,888 A", "88,888 V", "88,888 Ah")) + 6
      for z in range(7):
         for spalte, namen, ziel, nziel in ((0, links, self.wl, self._nl), (2, rechts, self.wr, self._nr)):
            # DE: 0.9.2: keine feste Mindestbreite nach dem deutschen Wort – die Beschriftung richtet sich nach
            #     ihrem (übersetzten) Text („Nominal capacity“ statt „Nominal capaci“).
            # EN: 0.9.2: no fixed minimum width from the German word – the label follows its (translated) text.
            n = QtWidgets.QLabel(namen[z]); n.setFont(fk); n.setStyleSheet("color: gray")
            n.setSizePolicy(QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Fixed)
            w = QtWidgets.QLabel("–"); w.setFont(fk); w.setAlignment(QtCore.Qt.AlignRight)
            w.setMinimumWidth(breit_l if spalte == 0 else breit_r)
            ziel.append(w); nziel.append(n)
      v.addLayout(raster)

      # Bedienknöpfe
      zeile1 = QtWidgets.QGridLayout()          # 0.9.2: Raster für die schmale Anordnung / grid for the narrow layout
      zeile1.setHorizontalSpacing(6); zeile1.setVerticalSpacing(4)
      self._zeile1 = zeile1
      self.programm = QtWidgets.QComboBox()
      self.programm.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
      for p, n in ((PROG_LADEN, "Laden"), (PROG_ENTLADEN_LADEN, "Entladen/Laden"), (PROG_ENTLADEN, "Entladen"),
                   (PROG_TEST, "Test"), (PROG_REFRESH, "Auffrischen"), (PROG_ZYKLISCH, "Zyklisch")):
         self.programm.addItem(n, p)
      # Mac-App 0.5.1: Auswahl des Nutzers ist ein Bearbeitungszustand, den die Abfrage nie überschreibt
      # the user's choice is an edit state that polling never overwrites
      self._wahl = None            # gewähltes, noch nicht gestartetes Programm / chosen, not yet started
      self._wahl_basis = None      # Geräteprogramm beim Wählen / device program when chosen
      self.programm.activated.connect(self._gewaehlt)
      self.start = QtWidgets.QPushButton("Start")
      self.start.clicked.connect(self.do_start)
      self.stopp = QtWidgets.QPushButton("Stopp")
      self.stopp.clicked.connect(lambda: self.kanal.do_stop())
      v.addLayout(zeile1)
      zeile_w = QtWidgets.QHBoxLayout()
      self.wahl_hinweis = QtWidgets.QLabel("")
      self.wahl_hinweis.setWordWrap(True)
      self.verwerfen = QtWidgets.QPushButton("Verwerfen")
      self.verwerfen.setToolTip("Auswahl zurücknehmen – es gilt wieder das Programm im Gerät")
      self.verwerfen.clicked.connect(lambda: self.wahl_verwerfen())
      self.verwerfen.hide(); self.wahl_hinweis.hide()
      zeile_w.addWidget(self.wahl_hinweis, 1); zeile_w.addWidget(self.verwerfen)
      v.addLayout(zeile_w)
      zeile2 = QtWidgets.QGridLayout()          # 0.9.2: Raster für die schmale Anordnung / grid for the narrow layout
      zeile2.setHorizontalSpacing(6); zeile2.setVerticalSpacing(4)
      self._zeile2 = zeile2
      self.konfig = QtWidgets.QPushButton("Konfigurieren …")
      self.konfig.clicked.connect(lambda: self.kanal.do_config_kanal())
      self.kurven = QtWidgets.QPushButton("Kurven …")
      self.kurven.clicked.connect(lambda: self.kanal.do_messwerte())
      self.akkuknopf = QtWidgets.QPushButton("Akku …")
      self.akkuknopf.setToolTip("Diesem Kanal (auch einer laufenden Ladung) einen Akku aus der Datenbank zuordnen")
      self.akkuknopf.clicked.connect(self.akku_zuordnen)
      v.addLayout(zeile2)
      v.addStretch(1)
      self._art = None
      self._schmal = None
      self._anordnen(False)

   # --- Mac-App 0.9.2: Anordnung je nach Breite / layout depending on the width
   def _anordnen(self, schmal):
      """Werte-Raster und Knopfzeilen breit (vier Spalten, Knöpfe nebeneinander) oder schmal (Gemessen unter
      Eingestellt, Programmwahl und „Konfigurieren …“ je auf eigener Zeile) anordnen.
      Arranges value grid and button rows wide (four columns, buttons side by side) or narrow (Measured below Set,
      program choice and "Konfigurieren …" each on its own line)."""
      if schmal == self._schmal:
         return
      self._schmal = schmal
      r = self.raster
      alle = self._titel_raster + self._nl + self.wl + self._nr + self.wr
      for w in alle:
         r.removeWidget(w)
      ein, gem = self._titel_raster
      if schmal:
         r.addWidget(ein, 0, 0, 1, 2)
         for z in range(7):
            r.addWidget(self._nl[z], z + 1, 0); r.addWidget(self.wl[z], z + 1, 1)
         r.addWidget(gem, 8, 0, 1, 2)
         for z in range(7):
            r.addWidget(self._nr[z], z + 9, 0); r.addWidget(self.wr[z], z + 9, 1)
         r.setColumnStretch(1, 1); r.setColumnStretch(3, 0); r.setColumnMinimumWidth(2, 0)
         r.setRowMinimumHeight(8, gem.sizeHint().height() + 6)
      else:
         r.addWidget(ein, 0, 0, 1, 2); r.addWidget(gem, 0, 2, 1, 2)
         for z in range(7):
            r.addWidget(self._nl[z], z + 1, 0); r.addWidget(self.wl[z], z + 1, 1)
            r.addWidget(self._nr[z], z + 1, 2); r.addWidget(self.wr[z], z + 1, 3)
         r.setColumnStretch(1, 1); r.setColumnStretch(3, 1); r.setColumnMinimumWidth(2, 70)
         r.setRowMinimumHeight(8, 0)
      for zl, (a, b, c) in ((self._zeile1, (self.programm, self.start, self.stopp)),
                            (self._zeile2, (self.konfig, self.akkuknopf, self.kurven))):
         for w in (a, b, c):
            zl.removeWidget(w)
         if schmal:
            zl.addWidget(a, 0, 0, 1, 2); zl.addWidget(b, 1, 0); zl.addWidget(c, 1, 1)
            zl.setColumnStretch(0, 1); zl.setColumnStretch(1, 1); zl.setColumnStretch(2, 0)
         else:
            zl.addWidget(a, 0, 0); zl.addWidget(b, 0, 1); zl.addWidget(c, 0, 2)
            zl.setColumnStretch(0, 1 if zl is self._zeile1 else 0); zl.setColumnStretch(1, 0); zl.setColumnStretch(2, 0)

   def _breiten(self):
      """Nötige Innenbreite (ohne Rand) für die breite und die schmale Anordnung, aus den aktuellen (übersetzten)
      Texten. / required inner width (without margins) for the wide and the narrow layout, from the current texts."""
      mw = lambda w: max(w.minimumSizeHint().width(), w.minimumWidth())
      hs = self.raster.horizontalSpacing()
      sp1, sp2 = self._zeile1.horizontalSpacing(), self._zeile2.horizontalSpacing()
      nl = max(mw(n) for n in self._nl); nr = max(mw(n) for n in self._nr)
      wl = max(mw(w) for w in self.wl); wr = max(mw(w) for w in self.wr)
      ein, gem = (mw(t) for t in self._titel_raster)
      breit = max(nl + hs + wl, ein) + hs + max(max(nr, 70) + hs + wr, gem)
      breit = max(breit, mw(self.programm) + mw(self.start) + mw(self.stopp) + 2 * sp1,
                  mw(self.konfig) + mw(self.akkuknopf) + mw(self.kurven) + 2 * sp2)
      schmal = max(max(nl, nr) + hs + max(wl, wr), ein, gem, mw(self.programm), mw(self.start) + mw(self.stopp) + sp1,
                   mw(self.konfig), mw(self.akkuknopf) + mw(self.kurven) + sp2, mw(self.kopfband),
                   self.u.minimumSizeHint().width() + self.i.minimumSizeHint().width() + 12)
      return breit, schmal

   def _rand(self):
      """Breite von Rahmen und Innenrand der Kachel. / width of frame and inner margin of the tile."""
      m = self.layout().contentsMargins()
      return (self.width() - self.contentsRect().width()) + m.left() + m.right()

   def _breite_pruefen(self):
      """Mindestbreite = schmale Anordnung; breite Anordnung nur, wenn sie ganz hineinpaßt.
      minimum width = narrow layout; wide layout only if it fits completely."""
      try:
         breit, schmal = self._breiten()
      except Exception:
         return
      rand = self._rand()
      if self.minimumWidth() != schmal + rand:
         self.setMinimumWidth(schmal + rand)
      self._anordnen(self.width() - rand < breit)

   def resizeEvent(self, ev):
      super().resizeEvent(ev)
      self._breite_pruefen()

   def showEvent(self, ev):
      super().showEvent(ev)
      self._breite_pruefen()

   # --- Schnittstelle wie cls_KanalWidget
   def reset(self):
      self.refresh()

   def display_conf(self, *a):
      self.refresh()

   def display_mess(self, *a):
      self.refresh()

   # --- Mac-App 0.5.1: Bearbeitungszustand / edit state
   def _gewaehlt(self, i):
      """Programm in der Auswahl geändert: als offene Wahl merken; dasselbe wie am Gerät verwirft die Wahl.
      program changed in the box: kept as pending choice; the same as on the device drops the choice."""
      p = self.programm.itemData(i)
      k = self.kanal
      if p is None or p == k.Progr:
         self.wahl_verwerfen()
         return
      self._wahl, self._wahl_basis = p, k.Progr
      self._wahl_zeigen()

   def _wahl_zeigen(self, warnung=""):
      """Hinweis zur offenen Programmwahl bzw. eine Warnung in Rot zeigen. / shows the pending choice hint or a red warning."""
      if warnung:
         self.wahl_hinweis.setText(warnung)
         self.wahl_hinweis.setStyleSheet("color:#c0392b; font-weight:bold")
         self.wahl_hinweis.show(); self.verwerfen.hide()
         self.programm.setStyleSheet("")
         return
      if self._wahl is None:
         self.wahl_hinweis.hide(); self.verwerfen.hide(); self.programm.setStyleSheet("")
         return
      self.wahl_hinweis.setText(_u("✎ %s gewählt – geändert, noch nicht gestartet (im Gerät: %s)") % (
         _u(dict_programme.get(self._wahl, "?")), _u(dict_programme.get(self.kanal.Progr, "?"))))
      self.wahl_hinweis.setStyleSheet("color:#9a6700; font-weight:bold")
      self.programm.setStyleSheet("QComboBox{background:#fff3b0; color:#000; border:2px solid #d4a000; border-radius:4px}")
      self.wahl_hinweis.show(); self.verwerfen.show()

   def wahl_offen(self):
      return self._wahl is not None

   def wahl_verwerfen(self, warnung=""):
      """Offene Programmwahl verwerfen und wieder den Gerätezustand zeigen. / drops the pending choice and shows the device state again."""
      self._wahl = self._wahl_basis = None
      self._wahl_zeigen(warnung)
      self.refresh()

   def erlaubte(self):
      """Programme, die Gerät und Akkutyp erlauben (Treiberdatei), oder None = alle. / allowed programs or None."""
      k = self.kanal
      b = getattr(getattr(k.alc7t, "commobject", None), "b", None)
      if b is None or getattr(k, "AKTyp", None) is None:
         return None
      try:
         return set(b.erlaubte_programme(k.AKTyp) or []) or None
      except Exception:
         return None

   def _erlaubte_markieren(self):
      # Mac-App 0.5.1: nicht erlaubte Programme in der Liste ausgrauen (wie im Kanalmenü) / grey out like the menu
      erl = self.erlaubte()
      m = self.programm.model()
      for i in range(self.programm.count()):
         it = m.item(i) if hasattr(m, "item") else None
         if it is not None:
            it.setEnabled(erl is None or self.programm.itemData(i) in erl)

   def _programm_zeigen(self, p):
      """Programm des Geräts in der Auswahl zeigen; am Gerät gewählte Sonderprogramme werden ergänzt.
      shows the device's program in the box; special programs chosen on the device are added."""
      i = self.programm.findData(p)
      if i < 0 and p in dict_programme and p != PROG_UNKNOWN:
         self.programm.addItem(dict_programme[p], p)       # z. B. Formieren/Wartung am Gerät eingestellt
         i = self.programm.findData(p)
      if i >= 0 and self.programm.currentIndex() != i:
         self.programm.setCurrentIndex(i)

   # --- Aktionen
   def do_start(self):
      k = self.kanal
      # Mac-App 0.5.1: gestartet wird die gemerkte Auswahl, nie der (evtl. zurückgesetzte) Anzeigewert
      # start the remembered choice, never the (possibly reset) displayed value
      prog = self._wahl if self._wahl is not None else k.Progr
      # Mac-App 0.9.2: nie ohne Akku starten – zugeordneter oder eindeutig zuletzt gezeigter Akku, sonst wählen lassen
      # 0.9.2: never start without a battery – assigned or unambiguously last shown battery, else let the user choose
      hatte = bool(k.akku_nr)
      nr = k.akku_vor_start() if hasattr(k, "akku_vor_start") else (k.akku_nr or "x")
      if not nr:
         self.akku_zuordnen()
         nr = k.akku_nr
         hatte = True                      # akku_zuordnen schreibt selbst ins Logbuch / writes its own log entry
      if not nr:
         QtWidgets.QMessageBox.information(self, _u("Start"), _u(
            "Kein Akku zugeordnet – Start abgebrochen. Ohne Akku würde die Messung nirgends gespeichert."))
         return
      def fertig(ok):
         if ok:
            self.wahl_verwerfen()
            if not hatte:
               try:
                  from . import akkudb
                  akkudb.ereignis(nr, k.schluessel, "start", "%s über die Kachel gestartet (Akku %s zuletzt auf "
                                  "diesem Kanal)" % (dict_programme.get(prog, "Programm"), nr))
               except Exception:
                  pass
      if prog != k.Progr:
         k.do_config_program(prog, lambda ok: ok and k.do_start(fertig, soll_progr=prog))
      else:
         k.do_start(fertig, soll_progr=prog)

   # --- Anzeige
   @staticmethod
   def _flachkopf_hinweis(k, verbunden, aktiv, ak, abgel):
      """Mac-App 0.9.3: Kontakt-Hinweis, wenn der Kanal „kein Akku“ meldet bzw. abgelehnt hat und der Akku als
      Flachkopf markiert ist; sonst "". / 0.9.3: contact hint for "no battery" with a flat-top battery, else ""."""
      fk = getattr(k, "flachkopf_hinweis", "") or ""
      if fk:
         return fk
      if not verbunden or not (abgel or (aktiv and ak == AKSTAT_KEIN_AKKU)):
         return ""
      try:
         from . import flachkopf as FK
         return FK.kanal_hinweis(getattr(k, "akku_nr", "") or getattr(k, "akku_anzeige", ""), True)
      except Exception:
         return ""

   def _setze_farbe(self, art):
      """Kachelfarbe nach Zustand setzen, nur bei Änderung (Stylesheets sind teuer).
      sets the tile colour by state, only on change (style sheets are costly)."""
      if art == self._art:
         return
      self._art = art
      bg, rand = FARBEN[art]
      text = "#000" if art in ("voll", "laden", "entladen") else "#fff"
      # Mac-App 0.9.3: Randstärke und Ecken aus gestaltung.toml [rahmen] (dieselben Werte wie die Web-Kacheln)
      # 0.9.3: border width and corners from gestaltung.toml [rahmen] (same values as the web tiles)
      r = _GESTALTUNG.werte().get("rahmen", {})
      self.setStyleSheet(
         "QFrame#kachel { border: %dpx solid %s; border-radius: %dpx; }"
         "QFrame#kopfband { background: %s; border-radius: %dpx; }"
         "QFrame#kopfband QLabel { color: %s; background: transparent; }"
         % (r.get("kachel_rand", 3), rand, r.get("kachel_ecke", 10), rand, r.get("band_ecke", 6), text))

   def refresh(self):
      """Anzeige auffrischen; ein noch nicht fertiger Kanal wird still übergangen.
      refreshes the display; a channel that is not fully set up yet is silently skipped."""
      try:
         self._refresh()
      except AttributeError:
         pass   # Kanal noch nicht vollständig initialisiert / channel not fully initialised yet

   def _refresh(self):
      """Alle Felder der Kachel aus dem Kanalzustand neu setzen (Farbe, Werte, Knöpfe, Warnungen).
      sets all fields of the tile from the channel state (colour, values, buttons, warnings)."""
      # Mac-App 0.9.2: alle Kachelwerte mit dem Dezimalzeichen der Programmsprache (Englisch: Punkt)
      # Mac app 0.9.2: all tile values with the decimal sign of the program language (English: point)
      zahl = zahl_anzeige
      k = self.kanal
      verbunden = k.status == STAT_ENABLED
      aktiv = k.KanStatus == KSTAT_AKTIV
      ak = k.AkStatus
      warn = ""
      if getattr(k, "CGrFlag", False):
         warn = "Abbruch: Kapazitätsgrenze (%s Ah) überschritten" % zahl(k.CLadGr)
      elif getattr(k, "IGrFlag", False):
         a = getattr(k, "abbruch_info", None)
         warn = (_u("Abbruch: %s %s A statt max. %s A") % (_u(a["richtung"]), zahl(a["imess"]), zahl(a["grenze"]))) if a else "Abbruch: Strom zu hoch"
      elif verbunden and k.AnzZellen and k.UMess > dict_akku_uzelle_max.get(k.AKTyp, 1.6) * k.AnzZellen:
         warn = "Akkuspannung zu hoch für %d Zelle(n)" % k.AnzZellen

      # Zustand + Farbe
      if not verbunden:
         art, text = "aus", "nicht verbunden"
      elif warn:
         art, text = "warnung", "Warnung"
      elif ak == AKSTAT_KEIN_AKKU and aktiv:
         # Gerät meldet „kein Akku“, der Kanal läuft aber: trotzdem als aktiv zeigen, mit Hinweis
         art = "entladen" if k.IRichtg == STRR_ENTLADEN else "laden"
         text = "aktiv (?)"
      elif ak == AKSTAT_KEIN_AKKU:
         art, text = "aus", "kein Akku"
      elif ak == AKSTAT_AKKU_VOLL:
         art, text = "voll", "voll"
      elif ak == AKSTAT_AKKU_LEER:
         art, text = "leer", "leer"
      elif aktiv and k.IRichtg == STRR_LADEN:
         art, text = "laden", "lädt"
      elif aktiv and k.IRichtg == STRR_ENTLADEN:
         art, text = "entladen", "entlädt"
      elif aktiv:
         art, text = "laden", "aktiv"
      else:
         art, text = "aus", "bereit"
         # Mac-App 0.9.3: Ergebnis des letzten Vorgangs (auch nach Neustart), bis Akku entnommen / neuer Vorgang
         # 0.9.3: result of the last run (also after a restart) until the battery is removed / a new run starts
         try:
            from . import letztes_ergebnis as _LE
            a = _LE.anzeige(_LE.kanal_schluessel(getattr(k.alc7t, "nr", 1), k.kanalnummer), k.KanStatus, ak)
            if a:
               art, text = a[1], a[3]
         except Exception:
            pass
      if k.busy:
         text = "arbeitet …"
      self._setze_farbe(art)
      self.zustand.setText(text)
      self.warnung.setText(warn)
      self.warnung.setToolTip(k.abbruch_text() if getattr(k, "IGrFlag", False) and hasattr(k, "abbruch_text") else "")
      try:
         from .pflege import text_fuer_kachel
         ptext = text_fuer_kachel(k.schluessel)
      except Exception:
         ptext = ""
      abgel = getattr(k, "start_abgelehnt", "")
      if not warn and abgel and not aktiv:
         self.warnung.setText("<span style='color:#c60'>Gerät hat selbst beendet – kein Akku erkannt (Maus drauf: Einzelheiten)</span>")
         self.warnung.setToolTip(abgel)
      elif not warn and ptext:
         self.warnung.setText("<span style='color:#36c'>%s</span>" % ptext)
      elif not warn and k.Aufz and getattr(k, "am_geraet", False):
         self.warnung.setText("<span style='color:gray'>am Gerät gestartet – Einstellungen vom Gerät gelesen</span>")
      if not warn and verbunden and aktiv and (ak == AKSTAT_KEIN_AKKU or getattr(k, "akku_vermutet", False)):
         self.warnung.setText("<span style='color:#c60'>Gerät meldet „kein Akku“, der Kanal läuft aber. Kontakt prüfen?</span>")
      # Mac-App 0.9.3: Flachkopf-Akku und „kein Akku“ → Kontakt-Hinweis (Magnet/Messing-Aufsatz); sonst wie bisher
      # 0.9.3: flat-top battery and "no battery" → contact hint (magnet/brass cap); otherwise unchanged
      fk = self._flachkopf_hinweis(k, verbunden, aktiv, ak, abgel)
      if not warn and fk:
         self.warnung.setText("<span style='color:#c60'>%s</span>" % _T().t("flachkopf.hinweis_kurz"))
         self.warnung.setToolTip(abgel if abgel and fk in abgel else "\n\n".join(x for x in (abgel, fk) if x))
      # Kanal 1 und 2 teilen sich eine Endstufe (Relais RE 200): das Gerät bedient sie nacheinander
      # Mac-App 3.0: welches Kanalpaar sich eine Endstufe teilt, weiß der Treiber (nur ALC 7000)
      paar = getattr(k.alc7t.commobject, "endstufen_paar", lambda x: None)(k.kanalnummer) if verbunden else None
      if not warn and verbunden and aktiv and paar:
         try:
            andere = k.alc7t.kanaele[paar]
            if (andere.KanStatus == KSTAT_AKTIV and abs(andere.IMess) > 0.02
                  and abs(k.IMess) < 0.005):
               self.warnung.setText("<span style='color:#36c'>wartet – Kanal %d ist dran (Kanal 1 und 2 arbeiten nacheinander)</span>" % andere.kanalnummer)
               self.zustand.setText("wartet")
               self.warnung.setToolTip("Kanal 1 und 2 teilen sich im ALC 7000 eine Leistungsendstufe; ein Relais schaltet sie um. "
                                       "Laufen beide, bedient das Gerät sie nacheinander – dieser Kanal bekommt solange keinen Strom.")
         except Exception:
            pass

      # Akku
      info = self._akkuinfo()
      if info:
         self.akku.setText("<a href='info' style='text-decoration:none'><b>%s</b> %s <span style='font-size:small'>ⓘ %s</span></a>" % (
            _T().t("nachtrag091.akku_nr", nr=info["nummer"]), ("– " + info["bezeichnung"]) if info["bezeichnung"] else "", _u("Infos")))
         self.akku.setToolTip("Klicken: Gesundheit, Verlauf und Logbuch dieses Akkus zeigen")
         # Mac-App 0.9.2: nur noch angezeigt (letzter Akku), nicht zugeordnet – ein Lauf würde ihm nicht gutgeschrieben
         # 0.9.2: only shown (last battery), not assigned – a run would not be credited to it
         if not getattr(k, "akku_nr", "") and k.Aufz:
            self.akku.setText(self.akku.text() + " <span style='color:#c60;font-size:small'>%s</span>" % _u("nicht zugeordnet"))
            self.akku.setToolTip(_u("Dieser Akku wird nur angezeigt; der laufende Vorgang ist keinem Akku zugeordnet. "
                                    "Knopf „Akku …“ ordnet ihn zu."))
      elif k.Beschreibung:
         self.akku.setText(k.Beschreibung)
      else:
         self.akku.setText("<span style='color:gray'>kein Akku zugeordnet</span>")
      if not info:
         self.akku.setToolTip("")

      # Meßwerte
      if verbunden and (ak != AKSTAT_KEIN_AKKU or aktiv):
         self.u.setText(zahl(k.UMess) + " V")
         pfeil = {STRR_LADEN: "↑ ", STRR_ENTLADEN: "↓ "}.get(k.IRichtg, "")
         self.i.setText(pfeil + zahl(k.IMess) + " A")
      else:
         leer = "–%s–––" % _dezimal()       # Mac-App 0.9.2: Platzhalter je Sprache / placeholder per language
         self.u.setText(leer + " V"); self.i.setText(leer + " A")
      if k.Aufz and k.DeltaTime is not None:
         s = int(k.DeltaTime.total_seconds())
         t = _u("Laufzeit %d:%02d:%02d") % (s // 3600, s % 3600 // 60, s % 60)
         # Mac-App 3.2.1: bei mehrteiligen Programmen zusätzlich die Dauer des laufenden Schritts
         # for multi-step programs also the duration of the current step
         if getattr(k, "ph_start", None) and k.TStart and (k.ph_start - k.TStart).total_seconds() > 30:
            ss = int((datetime.datetime.now() - k.ph_start).total_seconds())
            t += _u(" · Schritt %d:%02d:%02d") % (ss // 3600, ss % 3600 // 60, ss % 60)
         self.dauer.setText(t)
      else:
         self.dauer.setText("")
      self._restzeit_zeigen()

      # Füllstand / Gesundheit
      nenn = (info["cnenn"] if info and info["cnenn"] else 0) or k.CNenn   # Akku aus der Datenbank geht vor
      gemessen = info["gemessen"] if info else None
      ref = gemessen or nenn
      inhalt = None; ftext = ""
      if verbunden and ref:
         if ak == AKSTAT_AKKU_VOLL:
            inhalt = ref; ftext = _u("voll (≈ %s Ah)") % zahl(ref, 2)
         elif ak == AKSTAT_AKKU_LEER:
            inhalt = 0; ftext = "leer"
         elif k.Aufz and k.IRichtg == STRR_LADEN:
            inhalt = min(k.CLad, ref * 1.2)
            ftext = _u("eingeladen %s Ah (≈ %d %% von %s Ah)") % (zahl(k.CLad, 2), round(100 * k.CLad / ref), zahl(ref, 2))
         elif k.Aufz and k.IRichtg == STRR_ENTLADEN:
            inhalt = max(ref - k.CEntl, 0)
            ftext = _u("entnommen %s Ah (≈ %d %% Rest)") % (zahl(k.CEntl, 2), max(0, round(100 * (ref - k.CEntl) / ref)))
      if not ftext and ref:
         ftext = _u("Bezug: %s Ah (%s)") % (zahl(ref, 2), _u("gemessen") if gemessen else _u("Nennkapazität"))
      self.balken.setze(inhalt, nenn, gemessen, FARBEN[art][1])
      self.fuelltext.setText(ftext)
      if gemessen and nenn:
         g = 100 * gemessen / nenn
         farbe = "#2a4" if g >= 80 else ("#db0" if g >= 60 else "#d22")
         self.gesundheit.setText(_u("Gesundheit: <b style='color:%s'>%d %%</b> (%s von %s Ah%s)") % (
            farbe, round(g), zahl(gemessen, 2), zahl(nenn, 2), ", " + info["gemessen_am"] if info.get("gemessen_am") else "")
            + ((" · <b style='color:%s'>%s</b>" % (info["bewertung"][2], _u(info["bewertung"][1]))) if info.get("bewertung") and info["bewertung"][0] >= 2 else ""))
      elif info and info.get("bewertung") and info["bewertung"][0] >= 2:
         self.gesundheit.setText(_u("Gesundheit: <b style='color:%s'>%s</b> – Einzelheiten unter Akkus → Gesundheit") % (
            info["bewertung"][2], _u(info["bewertung"][1])))
      elif info:
         self.gesundheit.setText("<span style='color:gray'>Gesundheit: noch nicht gemessen (Entladen oder Test)</span>")
      else:
         self.gesundheit.setText("")
      # Mac-App 3.3: Alterungswarnung in der Kachel / ageing warning on the tile
      alt = info.get("alterung") if info else None
      if alt:
         self.gesundheit.setText(self.gesundheit.text() + " · <b style='color:#d22'>⚠ %s</b>" % _u("gealtert"))
         self.gesundheit.setToolTip(_u(alt))
      else:
         self.gesundheit.setToolTip("")

      self.kurve.setze(k.messwerte)
      ohne = not verbunden or (ak == AKSTAT_KEIN_AKKU and not aktiv)
      if ohne:
         self.balken.setze(None, 0, None, "#888"); self.fuelltext.setText("")

      if verbunden and k.Progr != PROG_UNKNOWN:
         werte_l = (_u(dict_programme.get(k.Progr, "?").replace("í", "i")), _u(dict_akku_typ.get(k.AKTyp, "?")), str(k.AnzZellen),
                    zahl(k.UNenn, 1) + " V", zahl(k.CNenn) + " Ah", zahl(k.ILad) + " A", zahl(k.IEntl) + " A")
         akku_da = ak != AKSTAT_KEIN_AKKU or aktiv
         werte_r = (zahl(k.UMess) + " V" if akku_da else "–", zahl(k.UMax) + " V" if k.UMax else "–",
                    "–" if k.UMin == UMIN_INIT else zahl(k.UMin) + " V", zahl(k.DP) + " V",
                    ({STRR_LADEN: "↑ ", STRR_ENTLADEN: "↓ "}.get(k.IRichtg, "") + zahl(k.IMess) + " A") if akku_da else "–",
                    zahl(k.CLad) + " Ah", zahl(k.CEntl) + " Ah")
         for w, t in zip(self.wl, werte_l): w.setText(t)
         for w, t in zip(self.wr, werte_r): w.setText(t)
         # Mac-App 0.5.1: offene Auswahl nie überschreiben; ändert sich das Programm am Gerät, deutlicher Hinweis
         # never overwrite an open choice; if the device program changes, show a clear hint
         if self._wahl is not None:
            if aktiv or (k.Progr != self._wahl_basis and k.Progr != PROG_UNKNOWN):
               alt = self._wahl
               self._wahl = self._wahl_basis = None
               self._wahl_zeigen(_u("⚠ Programm im Gerät ist jetzt %s – Ihre Auswahl „%s“ wurde nicht übernommen. "
                                    "Bitte neu wählen.") % (_u(dict_programme.get(k.Progr, "?")), _u(dict_programme.get(alt, "?"))))
               self._programm_zeigen(k.Progr)
            else:
               self._programm_zeigen(self._wahl)
         elif not self.programm.view().isVisible():
            self._programm_zeigen(k.Progr)
         self._erlaubte_markieren()
      else:
         for w in self.wl + self.wr: w.setText("–")

      frei = verbunden and not k.busy
      self.start.setEnabled(frei and not aktiv)
      self.programm.setEnabled(frei and not aktiv)
      self.stopp.setEnabled(frei and aktiv)
      self.konfig.setEnabled(frei and not aktiv)

   def _restzeit_zeigen(self):
      """Restlaufzeit schätzen (restzeit.py) und geglättet anzeigen.
      estimates the remaining time (restzeit.py) and shows it smoothed."""
      import time, datetime
      from . import restzeit
      try:
         e = restzeit.fuer_kanal(self.kanal)
      except Exception:
         # Mac-App 3.2.1: Fehler nicht mehr stillschweigend schlucken (so ging die Restzeit in 3.1 unbemerkt verloren)
         # do not swallow errors silently any more (that is how the remaining time got lost unnoticed in 3.1)
         import traceback, sys
         if not getattr(self, "_restzeit_fehler", False):
            self._restzeit_fehler = True
            traceback.print_exc(file=sys.stderr)
         e = None
      if not e or not e.get("zustand"):
         self._glaetter.schluessel = None
         # Mac-App 3.2.1: ruhender, eingestellter Kanal – geschätzte Gesamtlaufzeit „falls jetzt gestartet“
         # idle configured channel – estimated total runtime “if started now”
         try:
            v = restzeit.fuer_kanal_vorab(self.kanal)
         except Exception:
            v = None
         if v and v.get("zustand") == "laeuft":
            self.restzeit.setText("<span style='color:gray'>⏱ Programm dauert %s</span>" % restzeit.vorab_text(v))
            self.restzeit.setToolTip(v["tooltip"])
         else:
            self.restzeit.setText(""); self.restzeit.setToolTip("")
         return
      if e["zustand"] == "erhaltung":
         self.restzeit.setText("<span style='color:#2a4'>%s</span>" % e["zeile1"])
         self.restzeit.setToolTip(e["tooltip"]); self._glaetter.schluessel = None
         return
      jetzt = time.time()
      schl = (self.kanal.Progr, e["schritt"], e["pos"], bool(self.kanal.Aufz))
      geaendert, (s_schritt, s_gesamt) = self._glaetter.glaetten(schl, e["s_schritt"], e["s_gesamt"], jetzt)
      # immer aus den zuletzt „gezeigten“ Endzeiten rechnen: zählt ruhig herunter, springt nicht
      z1, z2 = restzeit.texte(e["meta"], s_schritt, s_gesamt, datetime.datetime.fromtimestamp(jetzt))
      # Kachel ist schmal: jede Zeile muß in eine Zeile passen – sonst kürzen (Rest steht im Tooltip)
      fm = QtGui.QFontMetrics(self.restzeit.font())
      breite = max(self.restzeit.width(), 200) - 6
      z1 = "⏱ " + z1
      for alt, neu in (("noch ", ""), ("ca. ", "≈"), (" · gesamt ", " · ges. ")):
         if fm.horizontalAdvance(z1) > breite:
            z1 = z1.replace(alt, neu)
      while fm.horizontalAdvance(z2) > breite and " · " in z2:
         z2 = z2.rsplit(" · ", 1)[0]
      self.restzeit.setText("%s<br><span style='color:gray'>%s</span>" % (z1, z2))
      self.restzeit.setToolTip(e["tooltip"])

   def akku_info(self, *a):
      """Akkuliste mit dem Akku dieses Kanals öffnen. / opens the battery list with this channel's battery."""
      nr = getattr(self.kanal, "akku_nr", "") or getattr(self.kanal, "akku_anzeige", "")
      if not nr:
         return
      from .akkudb import AkkusDialog
      AkkusDialog(self.window(), auswahl=nr).exec()

   def akku_zuordnen(self):
      """Akku dem Kanal zuordnen (bei laufender Messung für die ganze Messung, sonst für die nächste).
      assigns a battery to the channel (for the whole running measurement, else for the next one)."""
      from . import akkudb
      k = self.kanal
      nr = akkudb.akku_waehlen(self, "Kanal %d: Akku zuordnen" % k.kanalnummer,
                               "Akku für Kanal %d%s:" % (k.kanalnummer, " (läuft gerade – gilt für die ganze laufende Messung)" if k.Aufz else
                                                         " (gilt für die nächste Messung)"), k.akku_nr)
      if nr is None:
         return
      alt = k.akku_nr
      if nr:
         a = akkudb.akku(nr)
         if a["zellen"] and k.AnzZellen and a["zellen"] != k.AnzZellen and QtWidgets.QMessageBox.question(self, "Akku zuordnen",
               "Akku %s hat laut Akkutyp %d Zelle(n), der Kanal ist auf %d eingestellt. Trotzdem zuordnen?" % (nr, a["zellen"], k.AnzZellen)) != QtWidgets.QMessageBox.Yes:
            return
      k.akku_nr = nr; k.akku_anzeige = nr
      k.Beschreibung = ("Akku %s" % nr) if nr else ""
      if nr and nr != alt:
         seit = (" seit %s" % k.TStart.strftime("%d.%m. %H:%M")) if (k.Aufz and k.TStart) else ""
         akkudb.ereignis(nr, k.schluessel, "start", "Kanal %d zugeordnet%s (%s)" % (
            k.kanalnummer, ("; laufende Messung" + seit) if k.Aufz else "; für die nächste Messung",
            dict_programme.get(k.Progr, "?")))
      if alt and alt != nr:
         akkudb.ereignis(alt, k.schluessel, "info", "Zuordnung zu Kanal %d aufgehoben" % k.kanalnummer)
      if k.Aufz:
         k._laufend_sichern()
      self.refresh()

   def _akkuinfo(self):
      """Datensatz des zugeordneten Akkus oder None. / record of the assigned battery or None."""
      nr = getattr(self.kanal, "akku_nr", "") or getattr(self.kanal, "akku_anzeige", "")
      if not nr:
         return None
      try:
         from . import akkudb
         return akkudb.kachel_info(nr)
      except Exception:
         return None
