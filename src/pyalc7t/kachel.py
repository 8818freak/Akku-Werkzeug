# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2): Kanal-Kachel fürs Hauptfenster.
# Farbiger Zustand, Füllstand (gemessene vs. Nennkapazität), Akkugesundheit,
# Mini-Kurve und Bedienknöpfe direkt in der Kanalspalte.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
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
      _plog.debug("mitteilung: Übersetzung", exc_info=True)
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


# Mac-App 0.9.4: Rolle mit „Neutraler Name (am Gerät: …)“ für die aufgeklappte Programmliste der Kachel
# 0.9.4: role holding "neutral name (on the device: …)" for the opened program list of the tile
ROLLE_PROGRAMM_ANZEIGE = QtCore.Qt.UserRole + 94


class _ProgrammDelegat(QtWidgets.QStyledItemDelegate):
   """Mac-App 0.9.4: Die aufgeklappte Liste zeigt „Neutraler Name (am Gerät: …)“, das geschlossene Feld bleibt kurz
   (nur der neutrale Name), damit die Kachel nicht breiter wird.
   0.9.4: the opened list shows "neutral name (on the device: …)", the closed box stays short (neutral name only)."""

   def initStyleOption(self, option, index):
      """Zeigt in der Liste den langen Anzeigetext statt des kurzen Namens.
      shows the long display text in the list instead of the short name."""
      super().initStyleOption(option, index)
      t = index.data(ROLLE_PROGRAMM_ANZEIGE)
      if t:
         option.text = t


class _KurzLabel(QtWidgets.QLabel):
   """Mac-App 0.9.4 (nach der Testfassung): Wertfeld, das nie breiter wird als seine Mindestbreite und zu lange Texte
   am ENDE mit „…“ kürzt (der volle Text steht im Tooltip). Vorher drückte „Entladen und laden“ das Raster in die
   schmale Anordnung (Knöpfe unter dem Fensterrand) bzw. wurde vorn abgeschnitten („aden und laden“).
   0.9.4 (after the test build): value field that never grows beyond its minimum width and elides too long texts at the
   END (full text in the tooltip). Before, long names pushed the grid into the narrow layout or were cut at the start."""

   def __init__(self, text=""):
      """Merkt den vollen Text und den Tooltip-Text. / remembers the full text and the tooltip text."""
      super().__init__(text)
      self._voll = text
      self._lang = ""

   def setText(self, text, lang=""):
      """text = angezeigter (kurzer) Text, lang = voller Name für den Tooltip. / shown text, full name for tooltip."""
      self._voll = text or ""
      self._lang = lang or ""
      super().setText(self._voll)
      self._tipp()
      self.update()

   def _tipp(self):
      """Tooltip: langer Name, sonst der volle Text, falls gekürzt.
      tooltip: the long name, else the full text if it is cut."""
      gekuerzt = self.fontMetrics().horizontalAdvance(self._voll) > self.contentsRect().width()
      lang = self._lang if self._lang and self._lang != self._voll else ""
      self.setToolTip(lang or (self._voll if gekuerzt else ""))

   def minimumSizeHint(self):
      s = super().minimumSizeHint()
      return QtCore.QSize(self.minimumWidth(), s.height())

   def sizeHint(self):
      s = super().sizeHint()
      return QtCore.QSize(self.minimumWidth(), s.height())

   def paintEvent(self, ev):
      """Zeichnet den Text, am Ende mit „…“ gekürzt. / draws the text, cut at the end with "…"."""
      p = QtGui.QPainter(self)
      r = self.contentsRect()
      p.setPen(self.palette().color(self.foregroundRole()))
      p.setFont(self.font())
      p.drawText(r, int(self.alignment()), self.fontMetrics().elidedText(self._voll, QtCore.Qt.ElideRight, r.width()))

   def resizeEvent(self, ev):
      super().resizeEvent(ev)
      self._tipp()


def _pn094_kurz(p):
   """Mac-App 0.9.4: kurzer Programmname für Kanalfeld und Auswahl der Kachel. / short program name for the tile."""
   from . import programmnamen as _PN094
   return _PN094.kurzname(p) if p in dict_programme and p != PROG_UNKNOWN else "?"


def _pn094_neutral(p):
   """Mac-App 0.9.4: herstellerneutraler Programmname in der Programmsprache („?“ unbekannt). / neutral name."""
   from . import programmnamen as _PN094
   return _PN094.neutral(p) if p in dict_programme and p != PROG_UNKNOWN else "?"


def _PN094_meldung(kanal, p, ersatz="?"):
   """Mac-App 0.9.4: Programmname für Logbuch und Meldungen (neutral, mit Gerätebezeichnung, Deutsch).
   0.9.4: program name for the log and messages (neutral, with the device's name, German)."""
   from . import programmnamen as _PN094
   return _PN094.meldungsname(_PN094.kanal_geraet(kanal), p, ersatz)


def _kt(schluessel):
   """Mac-App 0.9.3.1: Katalogtext [c_kachel] in der Programmsprache. / catalogue text [c_kachel] in the program
   language."""
   from . import texte as T
   return T.t("c_kachel." + schluessel)


def _kanalname(k):
   """Mac-App 0.9.3.1: Titel des Kanals in der Programmsprache, sonst „Kanal N“ (c_alckanal.kanal_n).
   0.9.3.1: channel title in the program language, else "channel N"."""
   from . import texte as T
   return _u(getattr(k, "titel", None) or T.t("c_alckanal.kanal_n", "de") % k.kanalnummer)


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
      for ah, art, schl, farbe in ((self.nenn, "nenn", "nenn", pal.color(QtGui.QPalette.Text)),
                                  (self.gemessen, "gemessen", "gemessen", QtGui.QColor("#d22"))):
         if not ah:
            continue
         text = _kt(schl)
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
      self.setToolTip(_kt("kurve_tip"))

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
         except (ValueError, TypeError, IndexError):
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
         """Nachkommastellen der Skalenbeschriftung je nach Spanne.
         decimals of the scale labels depending on the range."""
         lo, hi = skalen[idx]
         n = 2 if hi - lo < 1 or idx == 2 else 1
         return 3 if idx == 1 and hi - lo < 0.1 else n

      def beschriftung(idx, einheit):
         """Drei Beschriftungen (unten, Mitte, oben) einer Skala mit Einheit.
         three labels (bottom, middle, top) of a scale with unit."""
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
         p.drawText(r, QtCore.Qt.AlignCenter, _kt("keine_kurve"))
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
      # DE: Mac-App 0.9.3.1: Paßt die Legende nicht in die Breite (Windows mit 125/150 %, schmale Kachel: „Curre“),
      #     die kurze Fassung „Spannung“/„Strom“ nehmen; reicht auch die nicht, wird der Text mit „…“ gekürzt.
      # EN: 0.9.3.1: if the legend does not fit the width (Windows at 125/150 %, narrow tile: "Curre"), use the short
      #     form "Voltage"/"Current"; if even that does not fit, the text is elided with "…".
      lang = ((_kt("spannung_links"), self.BLAU), (_kt("strom_rechts"), self.GRUEN))
      kurz = ((_kt("spannung"), self.BLAU), (_kt("strom"), self.GRUEN))
      verfuegbar = self.width() - x - 2

      def bedarf(eintraege):
         return sum(18 + fm2.horizontalAdvance(t_) + 14 for t_, _f in eintraege) - 14
      eintraege = lang if bedarf(lang) <= verfuegbar else kurz
      for text, farbe in eintraege:
         ym = fm.height() / 2 + 1
         p.setPen(QtGui.QPen(QtGui.QColor(farbe), 3)); p.drawLine(QtCore.QPointF(x, ym), QtCore.QPointF(x + 14, ym))
         x += 18
         rest = max(0, self.width() - x - 2)
         if fm2.horizontalAdvance(text) > rest:
            text = fm2.elidedText(text, QtCore.Qt.ElideRight, int(rest))
         p.setPen(QtGui.QColor(farbe))
         p.drawText(QtCore.QRectF(x, 0, fm2.horizontalAdvance(text) + 2, fm.height() + 2), QtCore.Qt.AlignVCenter, text)
         x += fm2.horizontalAdvance(text) + 14


# ---------------------------------------------------------------- Kachel
def endstufe_warten(k):
   """DE: Mac-App 0.9.3.1: Wartet der aktive Kanal k auf den Partner mit gemeinsamer Endstufe (Gerätebeschreibung
   endstufen_paare)? (Partner, "wartet") solange der Partner wirklich lädt; (Partner, "vergeblich"), wenn der
   Partner fertig ist (Erhaltungsladung – k rückt dann nicht nach, am Gerät bestätigt); sonst (None, None).
   EN: 0.9.3.1: is the active channel k waiting for the partner sharing the output stage? (partner, "wartet") while
   the partner really charges; (partner, "vergeblich") if the partner has finished (trickle charge – k does then not
   move up, confirmed at the device); else (None, None)."""
   from . import empfehlung as _EMP
   if getattr(k, "KanStatus", 0) != KSTAT_AKTIV or abs(getattr(k, "IMess", 0) or 0) >= 0.005:
      return None, None
   andere = _EMP.ladeteil_partner(k)
   if andere is None or getattr(andere, "KanStatus", 0) != KSTAT_AKTIV:
      return None, None
   if _EMP.fertig(andere):
      return andere, "vergeblich"
   if abs(getattr(andere, "IMess", 0) or 0) > 0.02:
      return andere, "wartet"
   return None, None


class _HinweisZeile(QtWidgets.QLabel):
   """Mac-App 0.9.3.1 (Windows-Test Nr. 165): Hinweiszeile der Kachel – zwei Zeilen hoch, wächst aber bis vier
   Zeilen, wenn der Text (z. B. mit Verweis „Kanal 1 beenden …“) sonst abgeschnitten würde.
   Mac-App 0.9.3.1 (zweiter Windows-Test): auch für die Restzeit-Zeile. Mit nur_wachsen=True wird sie beim Takt nur
   höher, nie niedriger – kleiner wird sie erst, wenn die Art der Anzeige wechselt (art=…), der Text leer wird oder
   sich die Breite ändert. So springt die Kachel nicht, wenn eine Zahl im Text eine Zeile mal braucht und mal nicht.
   the tile's note line – two lines high, but grows up to four lines if the text (e.g. with a link) would be cut.
   0.9.3.1 (second Windows test): also for the remaining-time line. With nur_wachsen=True it only grows on a tick,
   never shrinks – it shrinks only when the kind of display changes (art=…), the text becomes empty or the width
   changes. So the tile does not jump when a number in the text sometimes needs one more line and sometimes not."""

   def __init__(self, text="", nur_wachsen=False):
      """nur_wachsen: Höhe sinkt nicht bei jedem neuen Text, nur bei Artwechsel.
      nur_wachsen: the height does not drop with every new text, only when the kind changes."""
      super().__init__(text)
      self._nur_wachsen = nur_wachsen
      self._art = None

   def _zeilen(self, n):
      return self.fontMetrics().lineSpacing() * n + 4

   def _anpassen(self, schrumpfen=True):
      w = self.width()
      noetig = 0
      if self.text() and w > 0:
         # DE: heightForWidth rechnet die gesetzte Mindesthöhe mit ein – ohne das kurz Aufheben wurde die Zeile nach
         #     einem langen Text nie wieder niedriger (zweiter Windows-Test).
         # EN: heightForWidth includes the set minimum height – without lifting it briefly the line never got lower
         #     again after a long text (second Windows test).
         alt_min = self.minimumHeight()
         self.setMinimumHeight(0)
         noetig = self.heightForWidth(w)
         self.setMinimumHeight(alt_min)
      h = min(max(self._zeilen(2), noetig), self._zeilen(4))
      if self._nur_wachsen and not schrumpfen and self.text():
         h = max(h, min(self.minimumHeight(), self._zeilen(4)))
      if self.height() != h or self.minimumHeight() != h:
         self.setFixedHeight(h)

   def setText(self, text, art=None):
      """Text setzen; art kennzeichnet die Art der Anzeige (Wechsel erlaubt Schrumpfen).
      set the text; art marks the kind of display (a change allows shrinking)."""
      super().setText(text)
      neue_art = art is not None and art != self._art
      if art is not None:
         self._art = art
      self._anpassen(schrumpfen=neue_art or not self._nur_wachsen)

   def resizeEvent(self, ev):
      """Bei geänderter Breite die Höhe neu anpassen. / adjust the height again when the width changes."""
      super().resizeEvent(ev)
      if ev.oldSize().width() != ev.size().width():
         self._anpassen()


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
      self.titel = QtWidgets.QLabel(_T().t("c_alckanal.kanal_n") % kanal.kanalnummer)
      f = QtGui.QFont(); f.setPointSize(f.pointSize() + 4); f.setBold(True)
      self.titel.setFont(f)
      self.zustand = QtWidgets.QLabel("–")
      self.zustand.setMinimumWidth(QtGui.QFontMetrics(QtGui.QFont()).horizontalAdvance(_kt("nicht_verbunden")) + 16)
      self.zustand.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
      fz = QtGui.QFont(); fz.setBold(True); self.zustand.setFont(fz)
      kopf.addWidget(self.titel); kopf.addStretch(1); kopf.addWidget(self.zustand)
      v.addWidget(self.kopfband)

      self.akku = QtWidgets.QLabel(_kt("kein_akku_zugeordnet"))
      self.akku.setWordWrap(True)
      self.akku.setFixedHeight(self.akku.fontMetrics().lineSpacing() * 2 + 4)
      self.akku.setAlignment(QtCore.Qt.AlignTop | QtCore.Qt.AlignLeft)
      self.akku.setTextInteractionFlags(QtCore.Qt.LinksAccessibleByMouse)
      self.akku.linkActivated.connect(self.akku_info)
      v.addWidget(self.akku)

      self.warnung = _HinweisZeile("")
      self.warnung.setWordWrap(True)
      # Mac-App 0.9.3.1: Verweis „Partner beenden …“ bei gemeinsamer Endstufe / link "end partner …"
      self.warnung.setTextInteractionFlags(QtCore.Qt.LinksAccessibleByMouse)
      self.warnung.linkActivated.connect(self._warnung_link)
      self._wartet_auf = None
      self._lief = False           # Mac-App 0.9.3.1: für „Akku entnehmen“ / for "remove the battery"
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
      # Mac-App: Restlaufzeit (Schritt, gesamt, Endzeit) – zwei kurze Zeilen; 0.9.3.1 (zweiter Windows-Test): längere
      # Texte („Programm dauert ca. … (höchstens …, Ladezustand unbekannt)“) wachsen bis vier Zeilen statt abgeschnitten
      # remaining time – two short lines; 0.9.3.1: longer texts grow up to four lines instead of being cut off
      self.restzeit = _HinweisZeile("", nur_wachsen=True)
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
      for titel in (_kt("eingestellt"), _kt("gemessen_titel")):
         t = QtWidgets.QLabel(titel); t.setFont(fb); self._titel_raster.append(t)
      links = tuple(_kt(x) for x in ("programm", "akkutyp", "zellen", "nennspannung", "nennkapazitaet", "ladestrom",
                                     "entladestrom"))
      rechts = (_kt("spannung"), "U max", "U min", "Delta-Peak", _kt("strom"), _kt("geladen"), _kt("entladen"))
      self.wl = []; self.wr = []
      self._nl = []; self._nr = []
      fm = QtGui.QFontMetrics(fk)
      # Breite nach dem längsten möglichen Wert, damit nichts abgeschnitten wird
      # Mac-App 0.9.4 (nach der Testfassung): Programmspalte nach den KURZnamen (programmnamen.kurzname); längere Texte
      # kürzt das Wertfeld mit „…“ (_KurzLabel), die Spalten werden dadurch nie untereinander gestapelt.
      # 0.9.4: program column from the SHORT names; longer texts are elided by the value field, columns never stack.
      from . import programmnamen as _PN094k
      breit_l = max(fm.horizontalAdvance(t) for t in tuple(_PN094k.kurzname(s) for s in _PN094k.REIHENFOLGE) + (
         _kt("prog_auffrischen"), "NiCd/NiMH", "99,999 Ah", "88,8 V")) + 6
      breit_r = max(fm.horizontalAdvance(t) for t in ("↓ 8,888 A", "88,888 V", "88,888 Ah")) + 6
      for z in range(7):
         for spalte, namen, ziel, nziel in ((0, links, self.wl, self._nl), (2, rechts, self.wr, self._nr)):
            # DE: 0.9.2: keine feste Mindestbreite nach dem deutschen Wort – die Beschriftung richtet sich nach
            #     ihrem (übersetzten) Text („Nominal capacity“ statt „Nominal capaci“).
            # EN: 0.9.2: no fixed minimum width from the German word – the label follows its (translated) text.
            n = QtWidgets.QLabel(namen[z]); n.setFont(fk); n.setStyleSheet("color: gray")
            n.setSizePolicy(QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Fixed)
            w = (_KurzLabel("–") if spalte == 0 else QtWidgets.QLabel("–")); w.setFont(fk)
            w.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            w.setMinimumWidth(breit_l if spalte == 0 else breit_r)
            ziel.append(w); nziel.append(n)
      v.addLayout(raster)

      # Bedienknöpfe
      zeile1 = QtWidgets.QGridLayout()          # 0.9.2: Raster für die schmale Anordnung / grid for the narrow layout
      zeile1.setHorizontalSpacing(6); zeile1.setVerticalSpacing(4)
      self._zeile1 = zeile1
      self.programm = QtWidgets.QComboBox()
      self.programm.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
      # Mac-App 0.9.4: herstellerneutrale Namen; Bezeichnung am Gerät in der Liste und im Tooltip
      # 0.9.4: manufacturer-neutral names; the device's name in the list and in the tooltip
      from . import programmnamen as _PN094
      for p in (PROG_LADEN, PROG_ENTLADEN_LADEN, PROG_ENTLADEN, PROG_TEST, PROG_REFRESH, PROG_ZYKLISCH):
         self.programm.addItem(_PN094.kurzname(p), p)      # 0.9.4: geschlossen kurz / closed box short
      self.programm.setItemDelegate(_ProgrammDelegat(self.programm))
      self.programm.currentIndexChanged.connect(
         lambda i: self.programm.setToolTip(self.programm.itemData(i, QtCore.Qt.ToolTipRole) or ""))
      self._prog_geraet = False    # Treiber, für den die Gerätenamen gesetzt sind (False = noch keiner) / driver set for
      # Mac-App 0.5.1: Auswahl des Nutzers ist ein Bearbeitungszustand, den die Abfrage nie überschreibt
      # the user's choice is an edit state that polling never overwrites
      self._wahl = None            # gewähltes, noch nicht gestartetes Programm / chosen, not yet started
      self._wahl_basis = None      # Geräteprogramm beim Wählen / device program when chosen
      self.programm.activated.connect(self._gewaehlt)
      self.start = QtWidgets.QPushButton(_T().t("knopf.start"))
      self.start.clicked.connect(self.do_start)
      self.stopp = QtWidgets.QPushButton(_T().t("knopf.stopp"))
      self.stopp.clicked.connect(lambda: self.kanal.do_stop())
      v.addLayout(zeile1)
      zeile_w = QtWidgets.QHBoxLayout()
      self.wahl_hinweis = QtWidgets.QLabel("")
      self.wahl_hinweis.setWordWrap(True)
      self.verwerfen = QtWidgets.QPushButton(_kt("verwerfen_knopf"))
      self.verwerfen.setToolTip(_kt("verwerfen_tip"))
      self.verwerfen.clicked.connect(lambda: self.wahl_verwerfen())
      self.verwerfen.hide(); self.wahl_hinweis.hide()
      zeile_w.addWidget(self.wahl_hinweis, 1); zeile_w.addWidget(self.verwerfen)
      v.addLayout(zeile_w)
      zeile2 = QtWidgets.QGridLayout()          # 0.9.2: Raster für die schmale Anordnung / grid for the narrow layout
      zeile2.setHorizontalSpacing(6); zeile2.setVerticalSpacing(4)
      self._zeile2 = zeile2
      self.konfig = QtWidgets.QPushButton(_kt("konfigurieren_knopf"))
      self.konfig.clicked.connect(lambda: self.kanal.do_config_kanal())
      self.kurven = QtWidgets.QPushButton(_kt("kurven_knopf"))
      self.kurven.clicked.connect(lambda: self.kanal.do_messwerte())
      self.akkuknopf = QtWidgets.QPushButton(_kt("akku_knopf"))
      self.akkuknopf.setToolTip(_kt("akku_knopf_tip"))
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
      self.wahl_hinweis.setText(_kt("wahl_geaendert") % (
         _pn094_neutral(self._wahl), _pn094_neutral(self.kanal.Progr)))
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
         _plog.debug("Kachel.erlaubte: Programmliste unbekannt (keine Einschränkung)", exc_info=True)
         return None

   def _erlaubte_markieren(self):
      # Mac-App 0.5.1: nicht erlaubte Programme in der Liste ausgrauen (wie im Kanalmenü) / grey out like the menu
      erl = self.erlaubte()
      m = self.programm.model()
      for i in range(self.programm.count()):
         it = m.item(i) if hasattr(m, "item") else None
         if it is not None:
            it.setEnabled(erl is None or self.programm.itemData(i) in erl)

   def _programmnamen_setzen(self):
      """Mac-App 0.9.4: Bezeichnung am Gerät und Beschreibung aus dem Treiber an die Einträge der Programmliste
      hängen (Liste: „Neutral (am Gerät: …)“, Tooltip: Beschreibung). Nur bei einem anderen Treiber neu.
      0.9.4: attach the device's name and description from the driver to the program list entries."""
      b = getattr(getattr(getattr(self.kanal, "alc7t", None), "commobject", None), "b", None)
      if b is self._prog_geraet:
         return
      self._prog_geraet = b
      from . import programmnamen as _PN094
      for i in range(self.programm.count()):
         p = self.programm.itemData(i)
         self.programm.setItemText(i, _PN094.kurzname(p))
         self.programm.setItemData(i, _PN094.anzeige(b, p), ROLLE_PROGRAMM_ANZEIGE)
         self.programm.setItemData(i, _PN094.tipp(b, p), QtCore.Qt.ToolTipRole)
      try:
         fm = self.programm.fontMetrics()
         breit = max([fm.horizontalAdvance(self.programm.itemData(i, ROLLE_PROGRAMM_ANZEIGE) or "")
                      for i in range(self.programm.count())] or [0])
         self.programm.view().setMinimumWidth(breit + 40)
      except Exception:
         _plog.debug("Kachel._programmnamen_setzen: Listenbreite", exc_info=True)
      i = self.programm.currentIndex()
      self.programm.setToolTip(self.programm.itemData(i, QtCore.Qt.ToolTipRole) or "" if i >= 0 else "")

   def _programm_zeigen(self, p):
      """Programm des Geräts in der Auswahl zeigen; am Gerät gewählte Sonderprogramme werden ergänzt.
      shows the device's program in the box; special programs chosen on the device are added."""
      i = self.programm.findData(p)
      if i < 0 and p in dict_programme and p != PROG_UNKNOWN:
         from . import programmnamen as _PN094
         self.programm.addItem(_PN094.kurzname(p), p)      # z. B. Formieren/Wartung am Gerät eingestellt
         i = self.programm.findData(p)
         self._prog_geraet = False                          # Gerätenamen neu setzen / set device names again
      if i >= 0 and self.programm.currentIndex() != i:
         self.programm.setCurrentIndex(i)

   # --- Aktionen
   def _warnung_link(self, ziel):
      """DE: Mac-App 0.9.3.1: Verweis im Hinweis – „partner_beenden“: der Partner mit gemeinsamer Endstufe ist fertig
      (Erhaltungsladung), dieser Kanal wartet vergeblich → Rückfrage, dann den Partner beenden; das Gerät bedient
      danach diesen Kanal. EN: 0.9.3.1: link in the note – "partner_beenden": the partner sharing the output stage
      has finished (trickle charge), this channel waits in vain → ask, then end the partner; the device then serves
      this channel."""
      if ziel == "plan_auffrischen":
         # Mac-App 0.9.3.1: wartenden Plan dieses Kanals auf Auffrischen umstellen (wie im Fenster des Ladelotsen)
         # 0.9.3.1: switch the waiting plan of this channel to refresh (as in the pilot window)
         try:
            from . import lotse as _L
            kp = _L.kanal_plan("g%d" % int(getattr(self.kanal.alc7t, "nr", 1) or 1), self.kanal.kanalnummer)
            if kp is not None:
               _L.plan_zweck_aendern(kp.get("nummer"), "auffrischen")
         except Exception:
            _plog.warning("Kachel._warnung_link: Plan umstellen", exc_info=True)
         self.refresh()
         return
      if ziel == "entnahme_ok":
         # Mac-App 0.9.3.1: Entnahmehinweis quittiert → wie eine Entnahme / note acknowledged → like a removal
         self._lief = False
         try:
            self.kanal.neuer_akku()
         except Exception:
            _plog.warning("Kachel._warnung_link: Hinweis quittieren", exc_info=True)
         self.refresh()
         return
      andere = self._wartet_auf
      if ziel != "partner_beenden" or andere is None:
         return
      k = self.kanal
      T = _T()
      werte = dict(titel=_kanalname(k), partner=_kanalname(andere))
      if QtWidgets.QMessageBox.question(self, T.t("knopf.start"), T.t("kachel0931.beenden_frage", **werte)) \
            != QtWidgets.QMessageBox.Yes:
         return
      andere.do_stop()

   @staticmethod
   def _plan_hinweis(kplan, en=False):
      """DE: Mac-App 0.9.3.1: Zeile zum wartenden Plan dieses Kanals – Kontakt-/Tiefentlade-Hinweis (lotse.
      _partner_fertig_starten, Feld spannung_hinweis) mit Auffrischen-Alternative bzw. „Akku N einlegen“, sonst "".
      EN: 0.9.3.1: line for the waiting plan of this channel – contact/deep-discharge note with the refresh
      alternative or "insert battery N", else ""."""
      from . import lotse as _L
      hinweis = kplan.get("spannung_hinweis") or ""
      if not hinweis:
         return ""
      T = _T()
      if hinweis == "einlegen":
         return T.t("lotse_geraet.einlegen",
                    geraet=_L._geraet_anzeige(kplan.get("gid"), kplan.get("geraet_name"), en),
                    akku=str(kplan.get("nummer", "")), kanal=str(int(kplan.get("kanal", 0) or 0)))
      alt = kplan.get("auffrischen_alternative") or ""
      if en:
         pa = _L.plan_api(kplan)
         hinweis = pa.get("spannung_hinweis_en") or hinweis
         alt = pa.get("auffrischen_alternative_en") or alt
      return hinweis + ((" " + alt) if alt else "")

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
         QtWidgets.QMessageBox.information(self, _T().t("knopf.start"), _kt("start_ohne_akku"))
         return
      def fertig(ok):
         if ok:
            self.wahl_verwerfen()
            if not hatte:
               try:
                  from . import akkudb
                  T = _T()
                  akkudb.ereignis(nr, k.schluessel, "start", T.t("c_kachel.kachel_gestartet", "de") % (
                     _PN094_meldung(k, prog, T.t("c_kachel.programm", "de")), nr))
               except Exception:
                  _plog.exception("Kachel.do_start.fertig: Logbucheintrag zum Kachelstart geht verloren")
      def los(ok=True):
         """Starten (auch als Rückruf nach dem Partner-Stopp; ok=False → nichts); ggf. erst Programm einstellen.
         start (also as callback after the partner stop; ok=False → nothing); set the program first if needed."""
         if not ok:
            return
         if prog != k.Progr:
            k.do_config_program(prog, lambda ok: ok and k.do_start(fertig, soll_progr=prog))
         else:
            k.do_start(fertig, soll_progr=prog)
      # DE: Mac-App 0.9.3.1: gemeinsame Endstufe – lädt der Partner, startet der Kanal und wartet (das Gerät bedient
      #     ihn danach von selbst, Kachel „wartet“). Ist der Partner fertig (Erhaltungsladung), rückt der Kanal nie
      #     nach → Rückfrage „Erhaltungsladung auf Kanal X beenden und Kanal Y starten?“, Partner beenden, starten.
      # EN: 0.9.3.1: shared output stage – if the partner charges, the channel starts and waits (the device serves it
      #     afterwards by itself, tile "waiting"). If the partner has finished (trickle charge), the channel never
      #     moves up → question, end the partner, start.
      # Mac-App 0.9.3.1: offener Plan eines anderen Akkus auf diesem Kanal/Partner → Rückfrage / plan conflict
      from . import lotse_dialog as _LD
      if not _LD.plan_konflikt_fragen(self, k, nr):
         return
      from . import empfehlung as _EMP
      partner, art = _EMP.ladeteil_lage(k)
      if art == "fertig":
         werte = dict(titel=_kanalname(k), partner=_kanalname(partner))
         schl = "lotse_dlg.partner_frage" if partner.AkStatus == AKSTAT_AKKU_VOLL else "lotse_dlg.partner_frage_aktiv"
         if QtWidgets.QMessageBox.question(self, _T().t("knopf.start"), _T().t(schl, **werte)) != QtWidgets.QMessageBox.Yes:
            return
         partner.do_stop(los)        # danach Kachel des Partners: „Akku entnehmen“ / then the partner tile: "remove"
         return
      los()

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
         _plog.exception("Kachel._flachkopf_hinweis: Flachkopf-Hinweis entfällt still (sicherheitsrelevant)")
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
         warn = _kt("abbruch_kapazitaet") % zahl(k.CLadGr)
      elif getattr(k, "IGrFlag", False):
         a = getattr(k, "abbruch_info", None)
         warn = (_kt("abbruch_strom") % (_u(a["richtung"]), zahl(a["imess"]), zahl(a["grenze"]))) if a \
            else _kt("abbruch_strom_hoch")
      elif verbunden and k.AnzZellen and k.UMess > dict_akku_uzelle_max.get(k.AKTyp, 1.6) * k.AnzZellen:
         warn = _kt("spannung_zu_hoch") % k.AnzZellen

      # Zustand + Farbe
      if not verbunden:
         art, text = "aus", _kt("nicht_verbunden")
      elif warn:
         art, text = "warnung", _kt("warnung")
      elif ak == AKSTAT_KEIN_AKKU and aktiv:
         # Gerät meldet „kein Akku“, der Kanal läuft aber: trotzdem als aktiv zeigen, mit Hinweis
         art = "entladen" if k.IRichtg == STRR_ENTLADEN else "laden"
         text = _kt("aktiv_frage")
      elif ak == AKSTAT_KEIN_AKKU:
         art, text = "aus", _kt("kein_akku")
      elif ak == AKSTAT_AKKU_VOLL:
         art, text = "voll", "voll"
      elif ak == AKSTAT_AKKU_LEER:
         art, text = "leer", "leer"
      elif aktiv:
         # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026): „lädt/entlädt/Pause“ aus demselben Zahlcode wie Schnittstelle,
         #     Webseite und App (zustand.kanal_code) – vorher sagte die Kachel „lädt“, die Schnittstelle „Pause“.
         # EN: 0.9.3.1 (device test): "charging/discharging/pause" from the same code as interface, web page and app
         #     (zustand.kanal_code) – before, the tile said "charging" and the interface "pause".
         from . import zustand as _Z
         code = _Z.kanal_code(k, verbunden)
         if code == 3:
            art, text = "entladen", _kt("entlaedt")
         elif code == 4:
            art, text = ("entladen" if k.IRichtg == STRR_ENTLADEN else "laden"), _T().t("kachel0931.pause")
         elif k.IRichtg == STRR_LADEN:
            art, text = "laden", _kt("laedt")
         else:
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
            _plog.debug("Kachel._refresh: Entnahme-Hinweis", exc_info=True)
      if k.busy:
         text = _kt("arbeitet")
      self._setze_farbe(art)
      self.zustand.setText(text)
      self.warnung.setText(warn)
      self.warnung.setToolTip(_u(k.abbruch_text()) if getattr(k, "IGrFlag", False) and hasattr(k, "abbruch_text") else "")
      try:
         from .pflege import text_fuer_kachel
         ptext = text_fuer_kachel(k.schluessel)
      except Exception:
         _plog.debug("Kachel._refresh: Pflegetext, im Takt", exc_info=True)
         ptext = ""
      abgel = getattr(k, "start_abgelehnt", "")
      if not warn and abgel and not aktiv:
         self.warnung.setText("<span style='color:#c60'>%s</span>" % _kt("selbst_beendet"))
         self.warnung.setToolTip(abgel)
      elif not warn and ptext:
         self.warnung.setText("<span style='color:#36c'>%s</span>" % ptext)
      elif not warn and k.Aufz and getattr(k, "am_geraet", False):
         self.warnung.setText("<span style='color:gray'>%s</span>" % _kt("am_geraet_gestartet"))
      if not warn and verbunden and aktiv and (ak == AKSTAT_KEIN_AKKU or getattr(k, "akku_vermutet", False)):
         self.warnung.setText("<span style='color:#c60'>%s</span>" % _kt("kein_akku_kontakt"))
      # Mac-App 0.9.3: Flachkopf-Akku und „kein Akku“ → Kontakt-Hinweis (Magnet/Messing-Aufsatz); sonst wie bisher
      # 0.9.3: flat-top battery and "no battery" → contact hint (magnet/brass cap); otherwise unchanged
      fk = self._flachkopf_hinweis(k, verbunden, aktiv, ak, abgel)
      if not warn and fk:
         self.warnung.setText("<span style='color:#c60'>%s</span>" % _T().t("flachkopf.hinweis_kurz"))
         self.warnung.setToolTip(abgel if abgel and fk in abgel else "\n\n".join(x for x in (abgel, fk) if x))
      # Kanal 1 und 2 teilen sich eine Endstufe (Relais RE 200): das Gerät bedient sie nacheinander
      # Mac-App 3.0: welches Kanalpaar sich eine Endstufe teilt, weiß der Treiber (Gerätebeschreibung endstufen_paare)
      # Mac-App 0.9.3.1: „wartet“ nur, solange der Partner wirklich lädt (deutlicher Text). Ist der Partner fertig
      #   (Erhaltungsladung), rückt dieser Kanal nicht nach (am Gerät bestätigt) → Hinweis mit Verweis „beenden …“.
      # 0.9.3.1: "waiting" only while the partner really charges (clearer text). If the partner has finished (trickle
      #   charge) this channel does not move up (confirmed at the device) → note with the link "end …".
      self._wartet_auf = None
      if not warn and verbunden and aktiv:
         try:
            andere, w_art = endstufe_warten(k)
            if w_art is not None:
               T = _T()
               werte = dict(titel=_kanalname(k), partner=_kanalname(andere))
               if w_art == "vergeblich":
                  self._wartet_auf = andere
               farbe = "#c60" if w_art == "vergeblich" else "#36c"
               self.warnung.setText("<span style='color:%s'>%s</span>" % (farbe, T.t("kachel0931.%s_text" % w_art,
                                                                                      **werte)))
               self.zustand.setText(T.t("kachel0931.wartet"))
               self.warnung.setToolTip(T.t("kachel0931.%s_tip" % w_art, **werte))
         except Exception:
            _plog.debug("Kachel._refresh: Endstufe wartet", exc_info=True)
      # Mac-App 0.9.3.1: lief der Kanal in dieser Sitzung (auch Erhaltungsladung)? Vergessen bei „kein Akku“.
      # 0.9.3.1: did the channel run in this session (also trickle charge)? Forgotten on "no battery".
      if verbunden and aktiv:
         self._lief = True
      elif verbunden and (ak == AKSTAT_KEIN_AKKU or getattr(k, "_entnommen", False)):
         self._lief = False      # Mac-App 0.9.3.1: auch nach erkannter Entnahme/neuem Akku / also after removal
      # Mac-App 0.9.3.1: Vorgang beendet, Akku steckt noch (letztes Ergebnis gemerkt, bis „kein Akku“ oder neuer
      #   Vorgang) → deutlicher Hinweis „Akku aus Kanal X entnehmen“. / 0.9.3.1: run ended, battery still inserted
      #   (last result remembered until "no battery" or a new run) → clear note "remove the battery from channel X".
      # Mac-App 0.9.3.1 (Gerätetest 28.12.): der Hinweis gehört zum alten Akku – er verschwindet bei erkannter
      #   Entnahme (Spannung ~0, alckanal._entnahme_pruefen), bei neuer Zuordnung, per Klick („erledigt“) und wenn
      #   ein Lotse-Plan einen anderen Akku für diesen Kanal vorsieht (dann steht dieser Plan da).
      # 0.9.3.1 (device test): the note belongs to the old battery – it disappears on detected removal (voltage ~0),
      #   on a new assignment, by click ("done") and when a pilot plan reserves the channel for another battery.
      kplan = None
      if verbunden and not aktiv and not warn and not k.Aufz:
         try:
            from . import lotse as _L
            kplan = _L.kanal_plan("g%d" % int(getattr(k.alc7t, "nr", 1) or 1), k.kanalnummer)
         except Exception:
            _plog.debug("Kachel._refresh: Kein-Akku-Hinweis", exc_info=True)
            kplan = None
      akku_jetzt = str(getattr(k, "akku_nr", "") or getattr(k, "akku_anzeige", "") or "")
      if verbunden and aktiv:
         self._lief_akku = akku_jetzt
      fremd = bool(self._lief and akku_jetzt and getattr(self, "_lief_akku", akku_jetzt) != akku_jetzt)
      if kplan is not None and str(kplan.get("nummer", "")) == akku_jetzt:
         kplan_fremd = False
      else:
         kplan_fremd = kplan is not None
      if (not warn and verbunden and not aktiv and ak != AKSTAT_KEIN_AKKU and not abgel and not fk and not ptext
            and not k.Aufz and not getattr(k, "_entnommen", False) and not fremd
            and not kplan_fremd):
         try:
            from . import letztes_ergebnis as _LE
            if self._lief or _LE.holen(_LE.kanal_schluessel(getattr(k.alc7t, "nr", 1), k.kanalnummer)):
               T = _T()
               tt = _kanalname(k)
               self.warnung.setText("<span style='color:#c60'>%s – <a href='entnahme_ok'>%s</a></span>" % (
                  T.t("kachel0931.entnehmen", titel=tt), T.t("kachel0931.entnommen_link")))
               self.warnung.setToolTip(T.t("kachel0931.entnehmen_tip", titel=tt) + "\n\n" +
                                       T.t("kachel0931.entnommen_tip"))
         except Exception:
            _plog.debug("Kachel._refresh: Entnahme-Hinweis", exc_info=True)
      if kplan is not None and not ptext and not abgel and not fk and not warn:
         try:
            from . import lotse as _L
            T = _T()
            en = T.sprache() != "de"
            zn = _L.ZWECKE.get(kplan.get("zweck"), (kplan.get("zweck"),) * 2)[1 if en else 0]
            html = "<span style='color:#36c'>%s</span>" % T.t(
               "kachel0931.plan_vorgesehen", akku=kplan.get("nummer", "?"), zweck=zn)
            # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026): Kontakt-/Tiefentlade-Hinweis des wartenden Plans und die
            #     Auffrischen-Alternative auch hier, nicht nur im Fenster des Ladelotsen (sonst stand nur „vorgesehen“).
            # EN: 0.9.3.1 (device test): contact/deep-discharge note of the waiting plan and the refresh alternative
            #     here too, not only in the pilot window (before, only "reserved" was shown).
            zeile = self._plan_hinweis(kplan, en)
            tip = _L.plan_status(kplan, en)
            if zeile:
               import html as _html
               html += "<br><span style='color:#c60'>%s</span>" % _html.escape(zeile)
               if kplan.get("vorschlag_zweck") == "auffrischen":
                  html += " – <a href='plan_auffrischen'>%s</a>" % _html.escape(T.t("lotse_dlg.auf_auffrischen"))
               tip += "\n\n" + zeile
            self.warnung.setText(html)
            self.warnung.setToolTip(tip)
         except Exception:
            _plog.debug("Kachel._refresh: Kein-Akku-Hinweis", exc_info=True)

      # Akku
      info = self._akkuinfo()
      if info:
         self.akku.setText("<a href='info' style='text-decoration:none'><b>%s</b> %s <span style='font-size:small'>ⓘ %s</span></a>" % (
            _T().t("nachtrag091.akku_nr", nr=info["nummer"]), ("– " + info["bezeichnung"]) if info["bezeichnung"] else "", _kt("infos")))
         self.akku.setToolTip(_kt("akku_tip"))
         # Mac-App 0.9.2: nur noch angezeigt (letzter Akku), nicht zugeordnet – ein Lauf würde ihm nicht gutgeschrieben
         # 0.9.2: only shown (last battery), not assigned – a run would not be credited to it
         if not getattr(k, "akku_nr", "") and k.Aufz:
            self.akku.setText(self.akku.text() + " <span style='color:#c60;font-size:small'>%s</span>" % _kt("nicht_zugeordnet"))
            self.akku.setToolTip(_kt("nur_angezeigt_tip"))
      elif k.Beschreibung:
         self.akku.setText(k.Beschreibung)
      else:
         self.akku.setText("<span style='color:gray'>%s</span>" % _kt("kein_akku_zugeordnet"))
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
         t = _kt("laufzeit") % (s // 3600, s % 3600 // 60, s % 60)
         # Mac-App 3.2.1: bei mehrteiligen Programmen zusätzlich die Dauer des laufenden Schritts
         # for multi-step programs also the duration of the current step
         if getattr(k, "ph_start", None) and k.TStart and (k.ph_start - k.TStart).total_seconds() > 30:
            ss = int((datetime.datetime.now() - k.ph_start).total_seconds())
            t += _kt("schritt_dauer") % (ss // 3600, ss % 3600 // 60, ss % 60)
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
            inhalt = ref; ftext = _kt("voll_ah") % zahl(ref, 2)
         elif ak == AKSTAT_AKKU_LEER:
            inhalt = 0; ftext = "leer"
         elif k.Aufz and k.IRichtg == STRR_LADEN:
            inhalt = min(k.CLad, ref * 1.2)
            ftext = _kt("eingeladen") % (zahl(k.CLad, 2), round(100 * k.CLad / ref), zahl(ref, 2))
         elif k.Aufz and k.IRichtg == STRR_ENTLADEN:
            inhalt = max(ref - k.CEntl, 0)
            ftext = _kt("entnommen") % (zahl(k.CEntl, 2), max(0, round(100 * (ref - k.CEntl) / ref)))
      if not ftext and ref:
         ftext = _kt("bezug") % (zahl(ref, 2), _kt("gemessen") if gemessen else _kt("nennkapazitaet"))
      self.balken.setze(inhalt, nenn, gemessen, FARBEN[art][1])
      self.fuelltext.setText(ftext)
      if gemessen and nenn:
         g = 100 * gemessen / nenn
         farbe = "#2a4" if g >= 80 else ("#db0" if g >= 60 else "#d22")
         self.gesundheit.setText(_kt("gesundheit_prozent") % (
            farbe, round(g), zahl(gemessen, 2), zahl(nenn, 2), ", " + info["gemessen_am"] if info.get("gemessen_am") else "")
            + ((" · <b style='color:%s'>%s</b>" % (info["bewertung"][2], _u(info["bewertung"][1]))) if info.get("bewertung") and info["bewertung"][0] >= 2 else ""))
      elif info and info.get("bewertung") and info["bewertung"][0] >= 2:
         self.gesundheit.setText(_kt("gesundheit_bewertung") % (
            info["bewertung"][2], _u(info["bewertung"][1])))
      elif info:
         self.gesundheit.setText("<span style='color:gray'>%s</span>" % _kt("gesundheit_nicht_gemessen"))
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
         from . import programmnamen as _PN094
         self._programmnamen_setzen()
         # 0.9.4 (nach der Testfassung): Kurzname im Feld, voller neutraler Name im Tooltip / short name, full in tooltip
         werte_l = (_pn094_kurz(k.Progr) if k.Progr in dict_programme else "?", _u(dict_akku_typ.get(k.AKTyp, "?")), str(k.AnzZellen),
                    zahl(k.UNenn, 1) + " V", zahl(k.CNenn) + " Ah", zahl(k.ILad) + " A", zahl(k.IEntl) + " A")
         akku_da = ak != AKSTAT_KEIN_AKKU or aktiv
         werte_r = (zahl(k.UMess) + " V" if akku_da else "–", zahl(k.UMax) + " V" if k.UMax else "–",
                    "–" if k.UMin == UMIN_INIT else zahl(k.UMin) + " V", zahl(k.DP) + " V",
                    ({STRR_LADEN: "↑ ", STRR_ENTLADEN: "↓ "}.get(k.IRichtg, "") + zahl(k.IMess) + " A") if akku_da else "–",
                    zahl(k.CLad) + " Ah", zahl(k.CEntl) + " Ah")
         for w, t in zip(self.wl, werte_l): w.setText(t)
         if k.Progr in dict_programme:
            self.wl[0].setText(werte_l[0], _PN094.neutral(k.Progr))
         for w, t in zip(self.wr, werte_r): w.setText(t)
         # Mac-App 0.5.1: offene Auswahl nie überschreiben; ändert sich das Programm am Gerät, deutlicher Hinweis
         # never overwrite an open choice; if the device program changes, show a clear hint
         if self._wahl is not None:
            if aktiv or (k.Progr != self._wahl_basis and k.Progr != PROG_UNKNOWN):
               alt = self._wahl
               self._wahl = self._wahl_basis = None
               self._wahl_zeigen(_kt("programm_geaendert") % (_pn094_neutral(k.Progr), _pn094_neutral(alt)))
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
            _plog.debug("Kachel._restzeit_zeigen: Vorab-Restzeit", exc_info=True)
            v = None
         if v and v.get("zustand") == "laeuft":
            self.restzeit.setText("<span style='color:gray'>%s</span>" % (_kt("programm_dauert") % restzeit.vorab_text(v)),
                                  art="vorab")
            self.restzeit.setToolTip(v["tooltip"])
         else:
            self.restzeit.setText("", art="leer"); self.restzeit.setToolTip("")
         return
      if e["zustand"] == "erhaltung":
         self.restzeit.setText("<span style='color:#2a4'>%s</span>" % e["zeile1"], art="erhaltung")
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
      for alt, neu in ((_kt("kurz_noch"), ""), (_kt("kurz_ca"), "≈"), (_kt("kurz_gesamt"), _kt("kurz_ges"))):
         if fm.horizontalAdvance(z1) > breite:
            z1 = z1.replace(alt, neu)
      while fm.horizontalAdvance(z2) > breite and " · " in z2:
         z2 = z2.rsplit(" · ", 1)[0]
      self.restzeit.setText("%s<br><span style='color:gray'>%s</span>" % (z1, z2), art="laeuft")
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
      nr = akkudb.akku_waehlen(self, _kt("zuordnen_titel") % k.kanalnummer,
                               _kt("zuordnen_frage_laeuft" if k.Aufz else "zuordnen_frage_naechste") % k.kanalnummer,
                               k.akku_nr)
      if nr is None:
         return
      alt = k.akku_nr
      if nr:
         a = akkudb.akku(nr)
         if a["zellen"] and k.AnzZellen and a["zellen"] != k.AnzZellen and QtWidgets.QMessageBox.question(self, _kt("akku_zuordnen_titel"),
               _kt("zellen_frage") % (nr, a["zellen"], k.AnzZellen)) != QtWidgets.QMessageBox.Yes:
            return
      k.akku_nr = nr; k.akku_anzeige = nr
      k.Beschreibung = (_T().t("c_lotse_quelle.akku_n", "de") % nr) if nr else ""
      if nr and nr != alt:
         T = _T()
         prog = _PN094_meldung(k, k.Progr)               # Mac-App 0.9.4: neutraler Name / neutral name
         if k.Aufz and k.TStart:
            text = T.t("c_kachel.zugeordnet_laufend_seit", "de") % (k.kanalnummer, k.TStart.strftime("%d.%m. %H:%M"),
                                                                      prog)
         elif k.Aufz:
            text = T.t("c_kachel.zugeordnet_laufend", "de") % (k.kanalnummer, prog)
         else:
            text = T.t("c_kachel.zugeordnet_naechste", "de") % (k.kanalnummer, prog)
         akkudb.ereignis(nr, k.schluessel, "start", text)
      if alt and alt != nr:
         akkudb.ereignis(alt, k.schluessel, "info", _T().t("c_kachel.zuordnung_aufgehoben", "de") % k.kanalnummer)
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
         _plog.debug("Kachel._akkuinfo: Kachelinfo, leer bei Fehler", exc_info=True)
         return None
