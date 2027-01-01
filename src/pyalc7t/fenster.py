# -*- coding: utf-8 -*-
# Mac-App 0.5.0: Fenster nicht-modal öffnen – alle Programmfenster bleiben gleichzeitig bedienbar
# Mac app 0.5.0: open windows non-modally – all program windows stay usable at the same time
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Grundsatz: je Art höchstens ein Fenster; ein erneuter Aufruf holt es nach vorn. Nur echte Rückfragen (Ja/Nein,
# Datei wählen) bleiben modal. Beim Beenden fragt jedes Fenster mit beim_beenden() noch nach (z. B. Treibertest:
# „Bericht speichern?“) und wird dann geschlossen.
# principle: at most one window per kind; calling again raises it. Only real questions stay modal.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
_offen = {}                      # Schlüssel → Fenster / key → window


def zeigen(schluessel, fabrik, danach=None):
   """Fenster der Art schluessel zeigen (fabrik() erzeugt es beim ersten Mal); danach() beim Schließen.
   show the window of this kind (created by fabrik() the first time); danach() when it closes."""
   from PySide6 import QtCore
   d = _offen.get(schluessel)
   if d is not None:
      try:
         d.show(); d.raise_(); d.activateWindow()
         return d
      except RuntimeError:          # schon gelöscht / already deleted
         _offen.pop(schluessel, None)
   d = fabrik()
   if d is None:
      return None
   try:
      d.setModal(False)
   except (RuntimeError, AttributeError):
      pass
   d.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
   _offen[schluessel] = d

   def weg(*_a, s=schluessel, f=d):
      if _offen.get(s) is f:
         _offen.pop(s, None)
   d.destroyed.connect(weg)
   if hasattr(d, "finished"):
      d.finished.connect(weg)
      if danach is not None:
         d.finished.connect(lambda *_a: danach())
   d.show(); d.raise_(); d.activateWindow()
   return d


def offen():
   """Liste (schluessel, fenster) der offenen Fenster. / list of open windows."""
   erg = []
   for s, f in list(_offen.items()):
      try:
         f.isVisible()
         erg.append((s, f))
      except RuntimeError:
         _offen.pop(s, None)
   return erg


def alle_schliessen():
   """Beim Beenden: erst beim_beenden() (Rückfragen), dann schließen. Bricht nie ab.
   at quit: first beim_beenden() (questions), then close. Never cancels."""
   for s, f in offen():
      try:
         if hasattr(f, "beim_beenden"):
            f.beim_beenden()
      except Exception:
         pass
      try:
         f.done(0) if hasattr(f, "done") else f.close()
      except Exception:
         pass
   _offen.clear()


# =========================================================================== Fenstergedächtnis / window memory
# Mac-App 0.6.0: ALLE Fenster und Dialoge merken sich Größe, Lage, Bildschirm, Teiler (QSplitter), Spaltenbreiten,
# -reihenfolge und Sortierung (QHeaderView), den zuletzt gewählten Reiter (QTabWidget/QToolBox) und aufgeklappte
# Abschnitte (Widgets mit der Eigenschaft „merken_aufgeklappt“). Zentral über einen Ereignisfilter an der Anwendung:
# kein Fenster muß dafür etwas tun. Schlüssel = objectName, sonst Klassenname. Ein Fenster, das außerhalb aller
# Bildschirme läge (abgesteckter Monitor), wird auf den Bildschirm des Hauptfensters geholt. Neue Fenster ohne
# gespeicherten Stand öffnen auf dem Bildschirm des Hauptfensters.
# ALL windows and dialogs remember size, position, screen, splitters, header state/sort, last tab and expanded
# sections; central via an application event filter. Off-screen windows are moved to the main window's screen.
#
PRAEFIX = "fenster_"
_AUSLASSEN = ("QMessageBox", "QMenu", "QFileDialog", "QColorDialog", "QFontDialog", "QInputDialog",
              "QProgressDialog", "QTipLabel", "QComboBoxPrivateContainer", "QCompleter", "QSplashScreen")
_hauptfenster = [None]
_gedaechtnis = [None]


def _qt():
   from PySide6 import QtCore, QtGui, QtWidgets
   return QtCore, QtGui, QtWidgets


def _speicher():
   """Einstellungsspeicher, der in Tests ersetzt werden kann. / settings store, which can be replaced in tests."""
   from .alcconfig import ALCCONFIG
   return ALCCONFIG


def schluessel(w):
   """Merk-Schlüssel eines Fensters / memory key of a window."""
   return PRAEFIX + (w.objectName() or type(w).__name__)


def _pfad(kind, wurzel):
   """Stabiler Pfad eines Kind-Widgets: objectName oder Klasse[Nr. unter Geschwistern gleicher Klasse].
   stable path of a child widget."""
   teile = []
   w = kind
   while w is not None and w is not wurzel:
      eltern = w.parent()
      if w.objectName() and not w.objectName().startswith("qt_"):
         teile.append(w.objectName())
      else:
         n = 0
         if eltern is not None:
            gleiche = [c for c in eltern.children() if type(c) is type(w)]
            n = gleiche.index(w) if w in gleiche else 0
         teile.append("%s[%d]" % (type(w).__name__, n))
      w = eltern
   return "/".join(reversed(teile))


def _b64(ba):
   return bytes(ba.toBase64()).decode("ascii")


def _ba(t):
   QtCore = _qt()[0]
   return QtCore.QByteArray.fromBase64(t.encode("ascii"))


def _bildschirm_von(w):
   """Bildschirm des Fensters oder None (alte Qt-Fassungen / gelöschte Objekte). / screen of the window or None."""
   try:
      return w.screen()
   except (RuntimeError, AttributeError):
      return None


def zustand_holen(w):
   """Zustand eines Fensters als dict (JSON-fähig). / window state as a JSON-able dict."""
   QtCore, QtGui, QtWidgets = _qt()
   z = dict(geo=_b64(w.saveGeometry()))
   s = _bildschirm_von(w)
   if s is not None:
      z["schirm"] = s.name()
      # Mac-App 0.6.2: Schirm-Geometrie und normale Fenstergeometrie in logischen Punkten (Innenbereich) – damit
      # läßt sich auch bei gemischter Skalierung und negativen Koordinaten genau wiederherstellen.
      # 0.6.2: screen geometry and normal window geometry in logical points, for exact restoring.
      g = s.geometry()
      z["schirm_geo"] = [g.x(), g.y(), g.width(), g.height()]
   try:
      # rahmen = [x, y der Fensterecke (mit Titelleiste, wie pos()/move()), Breite, Höhe des Innenbereichs];
      # kopf = Abstand Fensterecke → Innenbereich (Titelleiste) / frame corner (as pos()/move()), inner size
      if w.isMaximized() or w.isFullScreen():
         n = w.normalGeometry()
         # DE: Mac-App 0.9.3 (N6): normalGeometry() ist nach hartem Beenden/Fernsteuerung manchmal leer
         #     ([0,-28,-1,-1]) – dann die aktuelle Fläche merken statt eines kaputten Rahmens.
         # EN: Mac app 0.9.3 (N6): normalGeometry() is sometimes empty after a hard quit/remote control
         #     ([0,-28,-1,-1]) – then store the current area instead of a broken frame.
         if n.width() < MIN_B or n.height() < MIN_H:
            n = w.geometry()
         z["rahmen"] = [n.x(), n.y() - TITEL_PX, n.width(), n.height()]
         z["kopf"] = TITEL_PX
      else:
         f, g = w.frameGeometry(), w.geometry()
         z["rahmen"] = [f.x(), f.y(), g.width(), g.height()]
         z["kopf"] = max(0, g.y() - f.y())
      z["max"] = bool(w.isMaximized())
   except Exception:
      pass
   teiler, koepfe, reiter, auf = {}, {}, {}, {}
   for c in w.findChildren(QtWidgets.QSplitter):
      teiler[_pfad(c, w)] = _b64(c.saveState())
   for c in w.findChildren(QtWidgets.QHeaderView):
      if c.count():
         koepfe[_pfad(c, w)] = _b64(c.saveState())
   for c in w.findChildren(QtWidgets.QTabWidget):
      reiter[_pfad(c, w)] = c.currentIndex()
   for c in w.findChildren(QtWidgets.QToolBox):
      reiter[_pfad(c, w)] = c.currentIndex()
   for c in w.findChildren(QtWidgets.QWidget):
      if c.property("merken_aufgeklappt"):
         try:
            auf[_pfad(c, w)] = bool(c.isChecked())
         except Exception:
            pass
   for k, v in (("teiler", teiler), ("koepfe", koepfe), ("reiter", reiter), ("auf", auf)):
      if v:
         z[k] = v
   return z


def _sichtbar_auf_schirm(w):
   """True, wenn das Fenster brauchbar sichtbar ist (siehe lage_brauchbar; 0.6.2: auch bei teilweisem Hinausragen
   und negativen Koordinaten richtig). / True if the window is usably visible (see lage_brauchbar)."""
   return lage_brauchbar(w.geometry())


def _auf_hauptschirm(w):
   """Fenster mittig auf den Bildschirm des Hauptfensters setzen (Größe ggf. verkleinern).
   center the window on the main window's screen (shrinking if needed)."""
   QtCore, QtGui, QtWidgets = _qt()
   h = _hauptfenster[0]
   s = None
   try:
      if h is not None and h is not w:
         s = h.screen()
   except RuntimeError:
      s = None
   s = s or QtGui.QGuiApplication.primaryScreen()
   if s is None:
      return
   g = s.availableGeometry()
   b, hh = min(w.width(), g.width() - 40), min(w.height(), g.height() - 60)
   if (b, hh) != (w.width(), w.height()):
      w.resize(max(200, b), max(150, hh))
   w.move(g.x() + (g.width() - w.width()) // 2, g.y() + (g.height() - w.height()) // 2)


# Mac-App 0.6.2: Lage robust wiederherstellen. restoreGeometry() allein legte am echten Mac (Hauptschirm Retina mit
# Skalierung 2, zweiter Schirm links mit negativen Koordinaten und Skalierung 1) das Fenster auf den falschen Schirm
# bzw. teils außerhalb. Jetzt: Zielschirm nach Name/Geometrie suchen, windowHandle().setScreen() vor dem Zeigen,
# setGeometry() in logischen Punkten, nach dem Zeigen mehrmals nachprüfen und nötigenfalls erneut setzen; vorher
# prüfen, ob die Lage brauchbar ist (Titelleiste ≥ 80 % sichtbar und ≥ 50 % des Fensters auf einem Schirm), sonst auf
# den Schirm mit der größten Überlappung einpassen (verschieben, nötigenfalls verkleinern).
# 0.6.2: robust restoring (target screen, setScreen before showing, setGeometry in logical points, re-check after
# showing); fit the window onto the screen with the largest overlap if it would not be usable.
RUHE_S = 3.0                      # nach dem Wiederherstellen nicht automatisch speichern / no autosave after restoring
TITEL_PX = 28                     # Höhe der Titelleiste (Annahme) / title bar height (assumption)
# Mac-App 0.9.3 (N6): kleinste glaubhafte Innengröße eines gemerkten Rahmens; darunter gilt er als kaputt.
# 0.9.3 (N6): smallest credible inner size of a stored frame; below that it counts as broken.
MIN_B, MIN_H = 120, 80
# Mac-App 0.9.3 (N5): Startgröße ohne gemerkten Stand höchstens dieser Anteil des verfügbaren Schirms.
# 0.9.3 (N5): start size without a stored state at most this share of the available screen.
START_ANTEIL = 0.9


def rahmen_kaputt(z):
   """Mac-App 0.9.3 (N6): Ist der gemerkte Rahmen unbrauchbar (z. B. [0,-28,-1,-1] nach hartem Beenden)?
   Ohne Rahmen zählt der ältere saveGeometry()-Stand. / is the stored frame unusable? without one the older
   saveGeometry() state counts."""
   rahmen = (z or {}).get("rahmen")
   if not rahmen and (z or {}).get("geo"):
      rk = rahmen_aus_geo(z["geo"])
      rahmen = rk[0] if rk else None
      if rahmen is None:
         return False                 # unbekanntes Format: restoreGeometry entscheidet / unknown format
   if not rahmen:
      return False
   try:
      return int(rahmen[2]) < MIN_B or int(rahmen[3]) < MIN_H
   except (TypeError, ValueError, IndexError):
      return True


def lage_gemerkt(w_oder_schluessel):
   """Mac-App 0.9.3: Gibt es einen gemerkten Stand MIT brauchbarer Lage/Größe? (Für die Startgröße des
   Hauptfensters.) / is there a stored state WITH a usable position/size? (for the main window's start size)"""
   s = w_oder_schluessel if isinstance(w_oder_schluessel, str) else None
   k = (PRAEFIX + s) if s is not None else schluessel(w_oder_schluessel)
   try:
      z = _speicher().get("pyalc7t", k, {}) or {}
   except Exception:
      _plog.debug("lage_gemerkt: Fensterspeicher lesen", exc_info=True)
      return False
   return bool(z.get("rahmen") or z.get("geo")) and not rahmen_kaputt(z)


def startgroesse(w, anteil=START_ANTEIL):
   """Mac-App 0.9.3 (N5): Startgröße für ein Fenster ohne gemerkten Stand. Rollbereiche (Kacheln) melden nur eine
   kleine Wunschgröße; deshalb wird das Fenster um so viel vergrößert, wie der Inhalt jedes Rollbereichs mehr
   braucht, als sichtbar ist – begrenzt auf „anteil“ des verfügbaren Schirms und mittig darauf gesetzt.
   Liefert die neue Größe (QSize). Nie kleiner als jetzt.
   0.9.3 (N5): start size for a window without a stored state. Scroll areas (tiles) report only a small size hint,
   so the window grows by as much as each scroll area's content needs beyond what is visible – limited to "anteil"
   of the available screen and centred on it. Returns the new size; never smaller than now."""
   QtCore, QtGui, QtWidgets = _qt()
   lay = w.layout()
   if lay is not None:
      lay.activate()
   for c in w.findChildren(QtWidgets.QWidget):
      if c.layout() is not None:
         c.layout().activate()
   plus_b = plus_h = 0
   for sa in w.findChildren(QtWidgets.QScrollArea):
      innen = sa.widget()
      if innen is None or not sa.isVisibleTo(w):
         continue
      will = innen.sizeHint().expandedTo(innen.minimumSizeHint())
      vp = sa.viewport().size()
      plus_b = max(plus_b, will.width() - vp.width())
      plus_h = max(plus_h, will.height() - vp.height())
   b = max(w.width() + max(0, plus_b), w.sizeHint().width())
   h = max(w.height() + max(0, plus_h), w.sizeHint().height())
   s = _bildschirm_von(w) or QtGui.QGuiApplication.primaryScreen()
   if s is not None:
      g = s.availableGeometry()
      # Titelleiste/Rahmen abziehen / subtract title bar and frame
      gb, gh = int(g.width() * anteil), int(g.height() * anteil) - TITEL_PX
      if b > gb or h > gh:
         # es wird gerollt: Platz für die Rollleiste lassen / it will scroll: leave room for the scroll bar
         sb = w.style().pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent)
         b = b + (sb if h > gh else 0)
      b, h = min(b, gb), min(h, gh)
      b, h = max(b, min(w.width(), gb)), max(h, min(w.height(), gh))
      w.setProperty("_fg_setze", True)
      try:
         w.resize(b, h)
         w.move(g.x() + max(0, (g.width() - b) // 2), g.y() + max(0, (g.height() - h - TITEL_PX) // 2))
      finally:
         w.setProperty("_fg_setze", False)
   else:
      w.resize(b, h)
   return QtCore.QSize(w.width(), w.height())


def _rect(l):
   QtCore = _qt()[0]
   return QtCore.QRect(int(l[0]), int(l[1]), int(l[2]), int(l[3]))


def _flaeche(r):
   return max(0, r.width()) * max(0, r.height())


def lage_brauchbar(r, schirme=None):
   """Ist das Fenster (Innenrechteck r) brauchbar sichtbar? Titelleiste zu ≥ 80 % auf (irgendwelchen) Schirmen und
   ≥ 50 % der Fläche auf EINEM Schirm. Negative Koordinaten sind normal (Schirm links/oberhalb).
   is the window usably visible? title bar ≥ 80 % on screens and ≥ 50 % of the area on ONE screen."""
   QtCore, QtGui, QtWidgets = _qt()
   schirme = schirme if schirme is not None else [s.availableGeometry() for s in QtGui.QGuiApplication.screens()]
   if not schirme or r.width() <= 0 or r.height() <= 0:
      return False
   kopf = QtCore.QRect(r.x(), r.y() - TITEL_PX, r.width(), TITEL_PX)
   sichtbar_kopf = sum(_flaeche(kopf.intersected(g)) for g in schirme)
   bester = max(_flaeche(r.intersected(g)) for g in schirme)
   return sichtbar_kopf >= 0.8 * _flaeche(kopf) and bester >= 0.5 * _flaeche(r)


def zu_gross(r, schirme=None):
   """Mac-App 0.8.7: Ist das Innenrechteck breiter oder (mit Titelleiste) höher als der verfügbare Bereich des
   Schirms mit der größten Überlappung? / is the rect wider or taller than its screen's available area?"""
   QtCore, QtGui, QtWidgets = _qt()
   schirme = schirme if schirme is not None else [s.availableGeometry() for s in QtGui.QGuiApplication.screens()]
   if not schirme or r.width() <= 0 or r.height() <= 0:
      return False
   f, i = max((_flaeche(r.intersected(g)), i) for i, g in enumerate(schirme))
   g = schirme[i]
   return r.width() > g.width() or r.height() + TITEL_PX > g.height()


def groesse_begrenzen(w):
   """Mac-App 0.8.7: Fenster (auch ohne gemerkten Stand, z. B. beim ersten Start) auf den verfügbaren Bereich seines
   Schirms verkleinern und hineinschieben, wenn es größer ist. / shrink a window to its screen if it is larger."""
   QtCore, QtGui, QtWidgets = _qt()
   try:
      if not w.isVisible() or w.isMaximized() or w.isFullScreen():
         return
      s = w.screen() or QtGui.QGuiApplication.primaryScreen()
      if s is None:
         return
      g = s.availableGeometry()
      fr = w.frameGeometry()
      if fr.width() <= g.width() and fr.height() <= g.height():
         # Mac-App 0.9.4 (Mac-Bedientest): paßt in der Größe, ragt aber hinaus (z. B. mittig über dem Hauptfenster
         # unten über den Rand) → hineinschieben / fits in size but sticks out (e.g. centred over the main window,
         # beyond the bottom edge) → move it inside
         if not g.contains(fr):
            x = min(max(fr.x(), g.x()), g.x() + g.width() - fr.width())
            y = min(max(fr.y(), g.y()), g.y() + g.height() - fr.height())
            w.setProperty("_fg_setze", True)
            try:
               w.move(x, y)
            finally:
               w.setProperty("_fg_setze", False)
         return
      kopf = max(0, w.geometry().y() - fr.y())
      rand = max(0, fr.width() - w.geometry().width())
      b, h = g.width() - rand - 20, g.height() - kopf - 20
      if w.minimumWidth() > b or w.minimumHeight() > h:
         # Mindestgröße größer als der Schirm: lockern, damit nichts abgeschnitten bleibt
         # minimum size larger than the screen: relax it so nothing stays cut off
         w.setMinimumSize(min(w.minimumWidth(), b), min(w.minimumHeight(), h))
      b, h = min(b, w.width()), min(h, w.height())
      w.setProperty("_fg_setze", True)
      try:
         w.resize(b, h)
         w.move(g.x() + max(0, (g.width() - b - rand) // 2), g.y() + 10)
      finally:
         w.setProperty("_fg_setze", False)
   except RuntimeError:
      pass


def rollbar(inhalt):
   """Mac-App 0.9.4 (Mac-Bedientest): Inhalt eines großen Dialogs in einen rahmenlosen Rollbereich legen. Damit
   schrumpft die Mindestgröße des Dialogs; groesse_begrenzen() kann ihn auf den Schirm einpassen, die Knöpfe
   (außerhalb des Rollbereichs) bleiben erreichbar und der Inhalt wird gerollt. Liefert den QScrollArea.
   0.9.4: put a large dialog's content into a frameless scroll area. The dialog's minimum size then shrinks, so
   groesse_begrenzen() can fit it onto the screen; the buttons (outside the scroll area) stay reachable and the
   content scrolls. Returns the QScrollArea."""
   QtCore, QtGui, QtWidgets = _qt()

   class _Rollbereich(QtWidgets.QScrollArea):
      """Rollbereich mit fester Wunschgröße (dem Inhalt, auf den Schirm begrenzt). / scroll area with a fixed hint."""
      will = QtCore.QSize(400, 300)

      def sizeHint(self):
         return self.will

   sa = _Rollbereich()
   sa.setWidgetResizable(True)
   sa.setFrameShape(QtWidgets.QFrame.NoFrame)
   sa.setWidget(inhalt)
   # Wunschgröße = Inhalt (sonst öffnet der Dialog winzig) / size hint = content (else the dialog opens tiny)
   will = inhalt.sizeHint().expandedTo(inhalt.minimumSizeHint())
   sb = sa.style().pixelMetric(QtWidgets.QStyle.PM_ScrollBarExtent)
   s = _bildschirm_von(inhalt) or QtGui.QGuiApplication.primaryScreen()
   g = s.availableGeometry() if s is not None else None
   b, h = will.width() + sb, will.height()
   if g is not None:
      # beim Öffnen höchstens der Schirm (Platz für Titelleiste und Knöpfe) / at most the screen when opening
      b, h = min(b, g.width() - 40), min(h, g.height() - TITEL_PX - 120)
   sa.setMinimumSize(min(b, 360), min(h, 240))
   sa.will = QtCore.QSize(b, h)
   return sa


def label_waechst(label):
   """Mac-App 0.9.4 (Mac-Bedientest): mehrzeiliges QLabel (wordWrap), dessen Text sich ändert, wächst mit dem Inhalt
   – Mindesthöhe = Höhe für die aktuelle Breite, neu bei jeder Textänderung (label_text_setzen) und Größenänderung.
   Ein QFormLayout gab solchen Zeilen sonst nur die alte Höhe (Text oben und unten abgeschnitten).
   0.9.4: a multi-line QLabel (wordWrap) whose text changes grows with its content – minimum height = height for
   the current width, renewed on every text change (label_text_setzen) and resize. A QFormLayout otherwise kept
   such rows at their old height (text cut off at top and bottom)."""
   QtCore, QtGui, QtWidgets = _qt()
   label.setWordWrap(True)
   # Höhe kommt aus der Mindesthöhe, nicht aus heightForWidth: QFormLayout setzte übergreifende Zeilen mit
   # heightForWidth falsch (Folgezeile überdeckte den Text) / height from the minimum height, not heightForWidth:
   # QFormLayout placed spanning rows with heightForWidth wrongly (the next row covered the text)
   sp = label.sizePolicy()
   sp.setHeightForWidth(False)
   label.setSizePolicy(sp)

   class _Hoehe(QtCore.QObject):
      """Ereignisfilter: bei Größenänderung Mindesthöhe nachführen. / event filter: update min height on resize."""

      def eventFilter(self, obj, ev):
         if ev.type() == QtCore.QEvent.Resize:
            _label_hoehe(obj)
         return False

   f = _Hoehe(label)
   label.installEventFilter(f)
   label.setProperty("_label_waechst", True)
   _label_hoehe(label)
   return label


def _label_hoehe(label):
   """Mindesthöhe eines Labels auf seine Höhe für die aktuelle Breite setzen. / min height = height for width."""
   if not label.text():
      h = 0
   else:
      w = label.width() if label.isVisible() and label.width() > 50 else label.sizeHint().width()
      h = max(label.heightForWidth(w), 0)
   if h != label.minimumHeight():
      label.setMinimumHeight(h)


def label_text_setzen(label, text):
   """Text eines mit label_waechst() eingerichteten Labels setzen und die Höhe sofort nachführen.
   sets the text of a label prepared with label_waechst() and updates its height at once."""
   label.setText(text)
   _label_hoehe(label)
   w = label.window()
   lay = w.layout() if w is not None else None
   if lay is not None:
      lay.activate()
   if w is not None and w.isVisible() and w.height() < w.minimumSizeHint().height():
      w.resize(w.width(), w.minimumSizeHint().height())


def einpassen(r, schirme=None, vorzug=None):
   """Rechteck auf den Schirm mit der größten Überlappung (sonst vorzug bzw. den ersten) einpassen: verkleinern auf
   die verfügbare Fläche, dann hineinschieben. Liefert ein neues QRect.
   fit the rect onto the screen with the largest overlap (else vorzug / the first): shrink, then move inside."""
   QtCore, QtGui, QtWidgets = _qt()
   schirme = schirme if schirme is not None else [s.availableGeometry() for s in QtGui.QGuiApplication.screens()]
   if not schirme:
      return QtCore.QRect(r)
   ueberlapp = [(_flaeche(r.intersected(g)), i) for i, g in enumerate(schirme)]
   f, i = max(ueberlapp)
   g = schirme[i] if f > 0 else (vorzug or schirme[0])
   b = min(r.width(), g.width() - 20)
   h = min(r.height(), g.height() - TITEL_PX - 20)
   x = min(max(r.x(), g.x() + 10), g.x() + g.width() - b - 10)
   y = min(max(r.y(), g.y() + TITEL_PX + 10), g.y() + g.height() - h - 10)
   return QtCore.QRect(x, y, max(200, b), max(150, h))


def _zielschirm(z, r):
   """Schirm nach gespeichertem Namen (und passender Geometrie), sonst der mit der größten Überlappung.
   screen by stored name (and matching geometry), else the one with the largest overlap."""
   QtCore, QtGui, QtWidgets = _qt()
   schirme = QtGui.QGuiApplication.screens()
   name, sg = z.get("schirm"), z.get("schirm_geo")
   kandidaten = [s for s in schirme if name and s.name() == name]
   if sg and len(kandidaten) > 1:
      kandidaten = [s for s in kandidaten if list(s.geometry().getRect()) == list(sg)] or kandidaten
   if kandidaten and _flaeche(r.intersected(kandidaten[0].availableGeometry())) > 0:
      return kandidaten[0]
   beste = max(schirme, key=lambda s: _flaeche(r.intersected(s.availableGeometry())), default=None)
   if beste is not None and _flaeche(r.intersected(beste.availableGeometry())) > 0:
      return beste
   return kandidaten[0] if kandidaten else None


def _hauptschirm_geo():
   """Nutzbare Fläche des Bildschirms mit dem Hauptfenster, sonst des Hauptbildschirms.
      Available area of the screen with the main window, else of the primary screen."""
   QtCore, QtGui, QtWidgets = _qt()
   h = _hauptfenster[0]
   try:
      s = h.screen() if h is not None else None
   except RuntimeError:
      s = None
   s = s or QtGui.QGuiApplication.primaryScreen()
   return s.availableGeometry() if s is not None else None


def rahmen_aus_geo(geo_b64):
   """Fensterecke und Innengröße aus einem saveGeometry()-Stand (Fassung 3, Stände aus 0.6.0/0.6.1) lesen, ohne
   restoreGeometry() – das rückt das Fenster auf den Schirm, auf dem es gerade steht. Liefert (rahmen, kopf) oder None.
   read frame corner and inner size from a saveGeometry() state without restoreGeometry()."""
   import base64, struct
   try:
      b = base64.b64decode(geo_b64)
      magie, haupt = struct.unpack(">IH", b[:6])
      if magie != 0x1D9D0CB or haupt < 1:
         return None
      fl, ft, fr, fb = struct.unpack(">iiii", b[8:24])
      nl, nt, nr, nb = struct.unpack(">iiii", b[24:40])
      return [fl, ft, nr - nl + 1, nb - nt + 1], max(0, nt - ft)
   except Exception:
      return None


def ziel_rechteck(z):
   """(Fensterecke x/y, Innengröße b/h) als QRect, eingepaßt, oder None. Geprüft wird das Innenrechteck unter der
   Titelleiste. / (frame corner, inner size) as QRect, fitted, or None."""
   QtCore = _qt()[0]
   rahmen, kopf = z.get("rahmen"), z.get("kopf", TITEL_PX)
   if not rahmen and z.get("geo"):
      rk = rahmen_aus_geo(z["geo"])
      if rk:
         rahmen, kopf = rk
   if not rahmen:
      return None
   r = _rect(rahmen)
   innen = QtCore.QRect(r.x(), r.y() + int(kopf or 0), r.width(), r.height())
   # Mac-App 0.8.7: auch einpassen, wenn das Fenster größer ist als der verfügbare Bereich seines Schirms (Windows
   # mit 200 % Skalierung: gespeichert 1386×928 auf 1324×995 → Kanal 4 und Knöpfe abgeschnitten).
   # 0.8.7: also fit if the window is larger than the available area of its screen (Windows at 200 % scaling).
   if not lage_brauchbar(innen) or zu_gross(innen):
      innen = einpassen(innen, vorzug=_hauptschirm_geo())
      r = QtCore.QRect(innen.x(), innen.y() - int(kopf or 0), innen.width(), innen.height())
   return r


def _nachpruefen(w, ziel, rest):
   """Nach dem Zeigen: Lage prüfen und nötigenfalls erneut setzen (das Fenstersystem verschiebt manchmal noch).
   after showing: check the position and set it again if the window system moved it."""
   import time
   QtCore = _qt()[0]
   try:
      if not w.isVisible() or w.isMaximized() or w.isFullScreen():
         return
      p, g = w.pos(), w.size()
      if abs(p.x() - ziel.x()) > 4 or abs(p.y() - ziel.y()) > 4 or \
            (w.minimumWidth() <= ziel.width() and abs(g.width() - ziel.width()) > 4) or \
            (w.minimumHeight() <= ziel.height() and abs(g.height() - ziel.height()) > 4):
         _schirm_setzen(w, ziel)
         _setzen(w, ziel)
         w.setProperty("_fg_ruhe_bis", time.monotonic() + RUHE_S)
   except RuntimeError:
      return
   if rest:
      QtCore.QTimer.singleShot(rest[0], lambda: _nachpruefen(w, ziel, rest[1:]))


def _schirm_setzen(w, r):
   """Fenster vorab auf den Bildschirm legen, der das Ziel-Rechteck am meisten überdeckt (sonst rückt macOS es um).
      Moves the window first to the screen that covers most of the target rectangle (else macOS shifts it)."""
   QtCore, QtGui, QtWidgets = _qt()
   try:
      wh = w.windowHandle()
      if wh is None:
         return
      s = max(QtGui.QGuiApplication.screens(), key=lambda x: _flaeche(r.intersected(x.availableGeometry())),
              default=None)
      if s is not None and wh.screen() is not s:
         wh.setScreen(s)
   except RuntimeError:
      pass


def _setzen(w, ziel):
   """Größe des Innenbereichs, dann Lage der Fensterecke (move() wie pos()). / inner size, then frame corner."""
   w.setProperty("_fg_setze", True)
   try:
      w.resize(ziel.width(), ziel.height())
      w.move(ziel.x(), ziel.y())
   finally:
      w.setProperty("_fg_setze", False)


def geometrie_setzen(w, z):
   """Lage und Größe wiederherstellen (vor dem ersten Zeigen aufgerufen, beim Show-Ereignis). Liefert True, wenn
   der neue Weg (rahmen) benutzt wurde. / restore position and size; True if the new way (rahmen) was used."""
   import time
   QtCore = _qt()[0]
   # DE: Mac-App 0.9.3 (N6): kaputter Rahmen → weder Größe noch „maximiert“ übernehmen (sonst startete das Fenster
   #     „maximiert“, aber klein); die Startgröße bleibt.
   # EN: Mac app 0.9.3 (N6): broken frame → take neither size nor "maximised" (else the window started
   #     "maximised" but small); the start size stays.
   if rahmen_kaputt(z):
      return False
   ziel = ziel_rechteck(z)
   w.setProperty("_fg_ruhe_bis", time.monotonic() + RUHE_S)
   if ziel is None:
      # älterer Stand ohne „rahmen“: restoreGeometry, dann Lage prüfen / older state: restoreGeometry, then check
      if z.get("geo"):
         w.setProperty("_fg_setze", True)
         try:
            w.restoreGeometry(_ba(z["geo"]))
            if not lage_brauchbar(w.geometry()):
               w.setGeometry(einpassen(w.geometry(), vorzug=_hauptschirm_geo()))
         finally:
            w.setProperty("_fg_setze", False)
      return False
   s = _zielschirm(z, ziel)
   try:
      if s is not None and w.windowHandle() is not None:
         w.windowHandle().setScreen(s)
   except RuntimeError:
      pass
   _setzen(w, ziel)
   if z.get("max"):
      QtCore.QTimer.singleShot(0, w.showMaximized)
   else:
      QtCore.QTimer.singleShot(0, lambda: _nachpruefen(w, ziel, [150, 400, 1000]))
   return True


def zustand_setzen(w, z, nur_kinder=False):
   """Gemerkten Zustand anwenden (Lage und Größe, dann die Kind-Elemente wie Teiler und Spalten).
   Applies the stored state (position and size, then the child widgets such as splitters and columns)."""
   QtCore, QtGui, QtWidgets = _qt()
   if not nur_kinder and (z.get("geo") or z.get("rahmen")):
      geometrie_setzen(w, z)
   pfade = {}
   for c in w.findChildren(QtWidgets.QWidget):
      pfade.setdefault(_pfad(c, w), c)
   for p, t in (z.get("teiler") or {}).items():
      c = pfade.get(p)
      if isinstance(c, QtWidgets.QSplitter):
         c.restoreState(_ba(t))
   for p, t in (z.get("koepfe") or {}).items():
      c = pfade.get(p)
      if isinstance(c, QtWidgets.QHeaderView) and c.count():
         if c.restoreState(_ba(t)):
            v = c.parent()
            try:
               if v is not None and v.isSortingEnabled() and c.isSortIndicatorShown():
                  v.sortByColumn(c.sortIndicatorSection(), c.sortIndicatorOrder())
            except Exception:
               pass
   for p, i in (z.get("reiter") or {}).items():
      c = pfade.get(p)
      if isinstance(c, (QtWidgets.QTabWidget, QtWidgets.QToolBox)) and 0 <= int(i) < c.count():
         c.setCurrentIndex(int(i))
   for p, an in (z.get("auf") or {}).items():
      c = pfade.get(p)
      if c is not None and c.property("merken_aufgeklappt"):
         try:
            c.setChecked(bool(an))
         except Exception:
            pass


GEO_SCHLUESSEL = ("geo", "rahmen", "kopf", "schirm", "schirm_geo", "max")


def _in_ruhe(w):
   """In der Ruhezeit nach dem Wiederherstellen und ohne Änderung durch Programm/Nutzer? Dann bleibt die gemerkte
   Lage unangetastet (das Fenstersystem könnte das Fenster noch verschoben haben).
   within the quiet time after restoring and without a change by program/user? then the stored position stays."""
   import time
   return time.monotonic() < float(w.property("_fg_ruhe_bis") or 0) and not w.property("_fg_geaendert")


def merken(w):
   """Zustand eines Fensters jetzt speichern; in der Ruhezeit (siehe _in_ruhe) ohne Lage/Größe.
   store a window's state now; during the quiet time without position/size."""
   if w.property("_fg_nicht_merken"):
      return
   try:
      z = zustand_holen(w)
      if _in_ruhe(w):
         alt = _laden(w)
         for k in GEO_SCHLUESSEL:
            z.pop(k, None)
            if k in alt:
               z[k] = alt[k]
      _speicher().put("pyalc7t", schluessel(w), z)
   except Exception:
      _plog.debug("merken: Fensterzustand merken", exc_info=True)


def _laden(w):
   """Gemerkten Zustand eines Fensters lesen, bei Fehlern leer. / reads the stored state of a window, empty on errors."""
   try:
      return _speicher().get("pyalc7t", schluessel(w), {}) or {}
   except Exception:
      _plog.debug("_laden: Fensterspeicher lesen", exc_info=True)
      return {}


def _passend(w):
   """Nur echte Fenster merken (keine Popups, Tooltips, ausgenommene Klassen).
      Only remember real windows (no popups, tooltips or excluded classes)."""
   QtCore, QtGui, QtWidgets = _qt()
   if not isinstance(w, QtWidgets.QWidget) or not w.isWindow():
      return False
   if w.windowType() in (QtCore.Qt.Popup, QtCore.Qt.ToolTip, QtCore.Qt.SplashScreen, QtCore.Qt.Desktop):
      return False
   if w.property("fenster_nicht_merken"):
      return False
   return not any(type(w).__name__ == n or w.inherits(n) for n in _AUSLASSEN)


def einrichten(app, hauptfenster=None):
   """Fenstergedächtnis für die ganze Anwendung einschalten (einmal beim Start).
   enable window memory for the whole application (once at start)."""
   QtCore, QtGui, QtWidgets = _qt()
   if hauptfenster is not None:
      _hauptfenster[0] = hauptfenster

   class Filter(QtCore.QObject):
      """Anwendungsweiter Ereignisfilter: Zeigen → wiederherstellen, Verbergen/Schließen/Bewegen → merken.
         Application-wide event filter: show → restore, hide/close/move → remember."""

      def eventFilter(self, obj, ev):
         """Wertet Fensterereignisse aus; gibt nie True zurück (Ereignis läuft weiter).
            Handles window events; never returns True (the event goes on)."""
         t = ev.type()
         if t == QtCore.QEvent.Show and _passend(obj) and not obj.property("_fg_gesetzt"):
            wiederherstellen(obj)
         elif t in (QtCore.QEvent.Hide, QtCore.QEvent.Close) and _passend(obj) and obj.property("_fg_gesetzt"):
            merken(obj)
         elif t in (QtCore.QEvent.Move, QtCore.QEvent.Resize) and obj.property("_fg_gesetzt") and _passend(obj):
            # Mac-App 0.6.1: auch beim Verschieben/Größenändern merken, gedrosselt (nicht nur beim Schließen).
            # 0.6.2: nur echte Bewegungen durch den Nutzer (vom Fenstersystem, „spontan“) und nicht in den ersten
            # RUHE_S Sekunden nach dem Wiederherstellen – sonst überschriebe eine falsche Lage den richtigen Stand.
            # 0.6.1: also store on move/resize, throttled. 0.6.2: only real (spontaneous) user moves, not during the
            # quiet time after restoring.
            import time
            if not ev.spontaneous() and not obj.property("_fg_setze"):
               # vom Programm verschoben (nicht beim Wiederherstellen) → gilt als gewollte Änderung
               # moved by program code (not while restoring) → counts as a wanted change
               obj.setProperty("_fg_geaendert", True)
            elif ev.spontaneous() and time.monotonic() >= float(obj.property("_fg_ruhe_bis") or 0):
               obj.setProperty("_fg_geaendert", True)
               _vormerken(obj)
         return False


   f = Filter(app)
   app.installEventFilter(f)
   _gedaechtnis[0] = f
   return f


# Mac-App 0.6.1: gedrosseltes Speichern. Bisher wurde nur beim Schließen/Beenden gemerkt; endet das Programm
# anders (Absturz, „Sofort beenden“, Stromausfall, Abmelden mit hartem Ende), war die Lage verloren. Jetzt wird
# DROSSEL_MS nach dem letzten Verschieben/Größenändern gemerkt und die Einstellungsdatei geschrieben.
# 0.6.1: throttled saving DROSSEL_MS after the last move/resize, including writing the settings file.
DROSSEL_MS = 1000
_vorgemerkt = []                 # Fenster, die gespeichert werden sollen / windows waiting to be stored
_drossel = [None]                # QTimer (einmalig angelegt) / QTimer (created once)


def _vormerken(w):
   """Fenster zum Speichern vormerken und den Drosselzeitgeber neu starten. / queue a window, restart timer."""
   QtCore = _qt()[0]
   if not any(x is w for x in _vorgemerkt):
      _vorgemerkt.append(w)
   t = _drossel[0]
   if t is None:
      t = QtCore.QTimer()
      t.setSingleShot(True)
      t.timeout.connect(jetzt_speichern)
      _drossel[0] = t
   t.start(DROSSEL_MS)


def jetzt_speichern():
   """Vorgemerkte Fenster merken und die Einstellungen sofort schreiben. / store queued windows and save now."""
   liste = list(_vorgemerkt)
   del _vorgemerkt[:]
   for w in liste:
      try:
         if w.isVisible() and w.property("_fg_gesetzt"):
            merken(w)
      except RuntimeError:          # Fenster schon gelöscht / window already deleted
         pass
   try:
      _speicher().save()
   except (_AlcConfigError, AttributeError, OSError):
      _plog.debug("jetzt_speichern", exc_info=True)


def _speicher_bereit():
   """Ist die Einstellungsdatei schon geöffnet? (Das Hauptfenster zeigt sich schon in seinem Konstruktor, VOR
   ALCCONFIG.open – damals fand der Filter keinen Stand, setzte es mittig auf den Hauptschirm und markierte es als
   erledigt; das war die Ursache des Fehlers am echten Mac in 0.6.0/0.6.1.)
   is the settings file open yet? (the main window shows itself in its constructor, BEFORE ALCCONFIG.open – the
   filter then found no state, centred it on the main screen and marked it done: the cause of the bug.)"""
   try:
      cfg = _speicher()
      return getattr(cfg, "__userconfig__", True) is not None
   except Exception:
      _plog.debug("_speicher_bereit: Prüfung Speicherbereitschaft", exc_info=True)
      return True


def _spaet(o, z):
   """Kind-Elemente verzögert setzen; Fenster kann inzwischen gelöscht sein. / sets child widgets later; the window may be gone."""
   try:
      zustand_setzen(o, z, nur_kinder=True)
   except RuntimeError:
      pass


def wiederherstellen(obj):
   """Gemerkten Stand eines Fensters anwenden (beim ersten Zeigen oder ausdrücklich, z. B. für das Hauptfenster
   nach dem Öffnen der Einstellungen). Ohne geöffnete Einstellungen geschieht nichts (später erneut aufrufen).
   apply a window's stored state (at first show or explicitly, e.g. for the main window after the settings were
   opened). Does nothing while the settings are not open yet (call again later)."""
   QtCore = _qt()[0]
   if obj.property("_fg_gesetzt") or not _passend(obj):
      return
   if not _speicher_bereit():
      return
   obj.setProperty("_fg_gesetzt", True)
   z = _laden(obj)
   try:
      if z:
         zustand_setzen(obj, z)
         # Tabellen füllen sich oft erst nach dem Zeigen / tables often fill only after showing
         QtCore.QTimer.singleShot(0, lambda o=obj, zz=z: _spaet(o, zz))
      elif obj is not _hauptfenster[0]:
         h = _hauptfenster[0]
         if h is not None and obj.screen() is not h.screen():
            _auf_hauptschirm(obj)
         elif not _sichtbar_auf_schirm(obj):
            _auf_hauptschirm(obj)
      # Mac-App 0.8.7: nie größer als der Schirm (auch ohne gemerkten Stand) / never larger than the screen
      QtCore.QTimer.singleShot(0, lambda o=obj: groesse_begrenzen(o))
      QtCore.QTimer.singleShot(1200, lambda o=obj: groesse_begrenzen(o))
   except RuntimeError:
      pass


def alle_merken(speichern=False):
   """Alle sichtbaren Fenster jetzt merken (vor dem Programmende); speichern=True schreibt auch die Datei.
   store all visible windows now (before quitting); speichern=True also writes the file."""
   QtCore, QtGui, QtWidgets = _qt()
   if _drossel[0] is not None:
      try:
         _drossel[0].stop()
      except RuntimeError:
         pass
   del _vorgemerkt[:]
   import time
   for w in QtWidgets.QApplication.topLevelWidgets():
      try:
         if w.isVisible() and _passend(w) and w.property("_fg_gesetzt"):
            merken(w)
      except RuntimeError:
         pass
   if speichern:
      try:
         _speicher().save()
      except (_AlcConfigError, AttributeError, OSError):
         _plog.debug("alle_merken", exc_info=True)


def gemerkt(w_oder_schluessel):
   """Gibt es einen gemerkten Stand? (Fenster oder Schlüssel ohne Präfix, z. B. "cls_ui")
   is there a stored state? (window or key without prefix)"""
   s = w_oder_schluessel if isinstance(w_oder_schluessel, str) else None
   k = (PRAEFIX + s) if s is not None else schluessel(w_oder_schluessel)
   try:
      return bool(_speicher().get("pyalc7t", k, {}) or {})
   except Exception:
      _plog.debug("gemerkt: Fensterspeicher lesen", exc_info=True)
      return False


def zuruecksetzen():
   """Menü „Fensteranordnung zurücksetzen“: alle gemerkten Stände löschen; offene Fenster auf den Bildschirm des
   Hauptfensters holen und in dieser Sitzung nicht mehr merken (sonst schriebe das Schließen den Stand neu).
   reset: delete all stored states; move open windows to the main screen and stop remembering them this session."""
   QtCore, QtGui, QtWidgets = _qt()
   cfg = _speicher()
   for k in list(cfg.getkeys()):
      if k.startswith("pyalc7t_" + PRAEFIX):
         cfg.remove(k)
   for w in QtWidgets.QApplication.topLevelWidgets():
      try:
         if w.isVisible() and _passend(w):
            w.setProperty("_fg_nicht_merken", True)
            if w is not _hauptfenster[0]:
               _auf_hauptschirm(w)
      except RuntimeError:
         pass
   try:
      cfg.save()
   except (_AlcConfigError, AttributeError, OSError):
      _plog.debug("zuruecksetzen", exc_info=True)
