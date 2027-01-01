# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Schritt 7): Desktop-Anzeige der zentralen Etiketten-Hinweise (etiketten_hinweise.py): Knopf
# „Etiketten: N offen“ rechts in der Statuszeile (rot bei Rückfragen/Fehlern, unsichtbar ohne offene Hinweise), Dialog
# mit der Liste und den Knöpfen Bestätigen / Gewechselt / Ignorieren / Abbrechen, Menüpunkt „Etiketten-Hinweise …“ im
# Akkus-Menü. Kommt eine neue Rückfrage oder ein neuer Fehler von außen (Webseite, Handy, ohne Bediener, CUPS), öffnet
# sich der Dialog von selbst. Eine Antwort hier läßt den wartenden Druck im Hintergrund weiterlaufen.
# 0.9.4 (step 7): desktop display of the central label notes: button "labels: N open" in the status bar (red for
# questions/errors, invisible without open notes), dialog with the list and the buttons, menu item in the batteries
# menu. A new question or error from outside opens the dialog by itself. An answer here lets the waiting print continue
# in the background.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging
import threading

from PySide6 import QtCore, QtGui, QtWidgets

from . import etiketten_hinweise as EH
from . import texte as T

_plog = logging.getLogger(__name__)
ABSTAND_MS = 3000                         # Statuszeile neu lesen / re-read the status bar
_ANTWORTEN = (("gewechselt", "e094.knopf_gewechselt"), ("ignorieren", "e094.knopf_ignorieren"),
              ("abbrechen", "e094.knopf_abbrechen"))
_ROT = T.kennung("color:#c0392b;font-weight:bold")


def _antwort_text(a):
   namen = dict(_ANTWORTEN, ok="e094h.antwort_ok")
   return ", ".join(T.t(namen[x]) if x in namen else x for x in str(a or "").split(",") if x)


class _Bote(QtCore.QObject):
   """Ergebnis eines Hintergrunddrucks in den GUI-Faden. / result of a background print into the GUI thread."""
   fertig = QtCore.Signal(dict)


class HinweisDialog(QtWidgets.QDialog):
   """Liste der Etiketten-Hinweise mit Antworten. / list of the label notes with answers."""

   def __init__(self, parent=None):
      """Baut Tabelle, Frage, Antwortknöpfe und Schalter „erledigte zeigen“; lädt die Liste.
      builds the table, question, answer buttons and the "show done" switch; loads the list."""
      super().__init__(parent)
      self.setWindowTitle(T.t("e094h.titel"))
      self.setObjectName("e094h_dialog")
      lay = QtWidgets.QVBoxLayout(self)
      erkl = QtWidgets.QLabel(T.t("e094h.erklaerung")); erkl.setWordWrap(True)
      lay.addWidget(erkl)
      self.tab = QtWidgets.QTableWidget(0, 3)
      self.tab.horizontalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.verticalHeader().setVisible(False)
      self.tab.setWordWrap(True)
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.itemSelectionChanged.connect(self._wahl)
      lay.addWidget(self.tab, 1)
      self.leer = QtWidgets.QLabel(T.t("e094h.keine"))
      lay.addWidget(self.leer)
      self.frage = QtWidgets.QLabel(); self.frage.setWordWrap(True)
      lay.addWidget(self.frage)
      zeile = QtWidgets.QHBoxLayout()
      self.knoepfe = {}
      for a, k in _ANTWORTEN + (("ok", "e094h.knopf_bestaetigen"),):
         b = QtWidgets.QPushButton(T.t(k))
         b.clicked.connect(lambda _c=False, a=a: self.antworten(a))
         zeile.addWidget(b); self.knoepfe[a] = b
      zeile.addStretch(1)
      self.alle = QtWidgets.QPushButton(T.t("e094h.knopf_alle"))
      self.alle.clicked.connect(self.alle_bestaetigen)
      zeile.addWidget(self.alle)
      lay.addLayout(zeile)
      unten = QtWidgets.QHBoxLayout()
      self.erledigte = QtWidgets.QCheckBox(T.t("e094h.erledigte_zeigen"))
      self.erledigte.toggled.connect(self.laden)
      unten.addWidget(self.erledigte)
      self.meldung = QtWidgets.QLabel(); self.meldung.setWordWrap(True)
      unten.addWidget(self.meldung, 1)
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen"))
      zu.clicked.connect(self.close)
      unten.addWidget(zu)
      lay.addLayout(unten)
      self.bote = _Bote()
      self.bote.fertig.connect(self._druck_fertig)
      self.liste = []
      self.resize(760, 420)
      self.laden()

   def laden(self):
      """Die Liste neu lesen (neueste oben). / re-read the list (newest first)."""
      wahl = self._gewaehlt()
      l = EH.alle() if self.erledigte.isChecked() else EH.offen()
      self.liste = list(reversed(l))
      self.tab.setRowCount(len(self.liste))
      zeile_wahl = 0
      for i, h in enumerate(self.liste):
         kopf = "%s · %s" % (h["zeit"].replace("T", " ")[:16], T.t("e094h.art_" + h["art"]))
         if int(h.get("anzahl") or 1) > 1:
            kopf += " · " + T.t("e094h.mal", n=h["anzahl"])
         text = EH.text(h, T.sprache())
         if h.get("zustand") == "laeuft":
            text += "\n" + T.t("e094h.zustand_laeuft")
         elif h.get("zustand") == "erledigt":
            text += "\n" + T.t("e094h.erledigt_text", zeit=str(h.get("erledigt_zeit") or "").replace("T", " ")[:16],
                               antwort=_antwort_text(h.get("antwort")))
         werte = (kopf, h.get("drucker") or "", text)
         for s, w in enumerate(werte):
            it = QtWidgets.QTableWidgetItem(w)
            if h["art"] == "fehler" and h.get("zustand") != "erledigt":
               it.setForeground(QtGui.QBrush(QtGui.QColor(T.kennung("#c0392b"))))
            self.tab.setItem(i, s, it)
         if wahl and h["id"] == wahl["id"]:
            zeile_wahl = i
      self.tab.resizeColumnsToContents()
      self.tab.resizeRowsToContents()
      self.leer.setVisible(not self.liste)
      self.tab.setVisible(bool(self.liste))
      if self.liste:
         self.tab.selectRow(zeile_wahl)
      self._alle_pruefen()
      self._wahl()

   def _alle_pruefen(self):
      """Mac-App 0.9.4 (Mac-Bedientest): „Alle Hinweise bestätigen“ nur aktiv, wenn es JETZT offene Info-/Fehler-
      Hinweise gibt – frisch gelesen, nicht aus der angezeigten (vielleicht veralteten) Liste; Rückfragen zählen nicht.
      0.9.4: "confirm all notes" only enabled if there are open info/error notes NOW – read fresh, not from the shown
      (possibly outdated) list; questions do not count."""
      try:
         o = EH.offen()
      except Exception:                    # noqa: BLE001
         _plog.debug("Etiketten-Hinweise: offene lesen", exc_info=True)
         o = []
      self.alle.setEnabled(any(h.get("zustand") == "offen" and h.get("art") != "rueckfrage" for h in o))

   def showEvent(self, e):
      """Beim (erneuten) Zeigen frisch laden – inzwischen kann anderswo bestätigt worden sein (Webseite, Handy).
      reload when shown (again) – notes may have been confirmed elsewhere meanwhile (web page, phone)."""
      super().showEvent(e)
      self.laden()

   def _gewaehlt(self):
      z = self.tab.currentRow()
      return self.liste[z] if 0 <= z < len(self.liste) else None

   def _offene_frage(self, h):
      return next((q for q in h.get("rueckfragen") or [] if not q.get("entscheidung")), None)

   def _wahl(self):
      """Knöpfe passend zum gewählten Hinweis. / buttons matching the selected note."""
      h = self._gewaehlt()
      offen = bool(h) and h.get("zustand") == "offen"
      rf = offen and h["art"] == "rueckfrage"
      q = self._offene_frage(h) if rf else None
      for a in ("gewechselt", "ignorieren", "abbrechen"):
         self.knoepfe[a].setVisible(bool(rf)); self.knoepfe[a].setEnabled(bool(q))
      self.knoepfe["ok"].setVisible(bool(offen) and not rf)
      self.frage.setText((EH.frage_text(q, T.sprache()) + "\n" + T.t("e094.frage_erklaerung")) if q else "")
      self.frage.setVisible(bool(q))

   def antworten(self, antwort):
      """Antwort auf den gewählten Hinweis; ein wartender Druck läuft im Hintergrund.
      answer to the selected note; a waiting print runs in the background."""
      h = self._gewaehlt()
      if not h:
         return
      frage = None
      if h["art"] == "rueckfrage":
         q = self._offene_frage(h)
         if not q:
            return
         from . import etiketten_verteilen as EV
         frage = EV.schluessel(q["drucker"], q["soll"])
      for b in self.knoepfe.values():
         b.setEnabled(False)
      self.meldung.setText(T.t("e094h.zustand_laeuft") if h["art"] == "rueckfrage" else "")

      def lauf():
         """Im Hintergrund beantworten, Ergebnis über den Boten an die Oberfläche. / answer in the background, result
         via the messenger to the GUI."""
         try:
            e = EH.beantworten(h["id"], antwort, frage, "", "desktop")
         except Exception as x:          # noqa: BLE001
            _plog.warning("Etiketten-Hinweis beantworten", exc_info=True)
            e = dict(ok=False, meldung=str(x))
         self.bote.fertig.emit(e)

      threading.Thread(target=lauf, name="e094h", daemon=True).start()

   def _druck_fertig(self, e):
      """Ergebnis aus dem Hintergrund zeigen (rot bei Fehler) und die Liste neu laden.
      show the result from the background (red on failure) and reload the list."""
      m = (e.get("druck") or {}).get("meldung") or e.get("meldung") or ""
      self.meldung.setText(T.uebersetzen(m))
      self.meldung.setStyleSheet("" if e.get("ok") else _ROT)
      self.laden()

   def alle_bestaetigen(self):
      """Alle Info-/Fehler-Hinweise auf einmal bestätigen und die Anzahl melden.
      confirm all info/error notes at once and report the number."""
      n = EH.quittieren(wer="", quelle="desktop", alle_=True)
      self.meldung.setText(T.t("e094h.alle_bestaetigt", n=n)); self.meldung.setStyleSheet("")
      self.laden()


class Statusanzeige(object):
   """Knopf „Etiketten: N offen“ in der Statuszeile; öffnet bei neuen Rückfragen/Fehlern von außen den Dialog.
   button "labels: N open" in the status bar; opens the dialog for new questions/errors from outside."""

   def __init__(self, alc):
      """Knopf in die Statuszeile setzen und den Takt starten, der die offenen Hinweise liest.
      puts the button into the status bar and starts the timer that reads the open notes."""
      self.alc = alc
      self.knopf = QtWidgets.QToolButton()
      self.knopf.setObjectName("e094h_status")
      self.knopf.setAutoRaise(True)
      self.knopf.setToolTip(T.t("e094h.status_tip"))
      self.knopf.clicked.connect(self.zeigen)
      self.knopf.setVisible(False)
      alc.ui.statusbar.addPermanentWidget(self.knopf)
      self.dialog = None
      self.gesehen = 0
      self.zeit = QtCore.QTimer()
      self.zeit.setInterval(ABSTAND_MS)
      self.zeit.timeout.connect(self.lesen)
      self.zeit.start()
      self.lesen()

   def lesen(self):
      """Zähler neu lesen; neue Rückfragen/Fehler von außen → Dialog. / re-read; new questions/errors → dialog."""
      try:
         o = EH.offen()
      except Exception:                    # noqa: BLE001
         _plog.debug("Etiketten-Hinweise lesen", exc_info=True)
         return
      r = sum(1 for h in o if h["art"] == "rueckfrage")
      f = sum(1 for h in o if h["art"] == "fehler")
      self.knopf.setVisible(bool(o))
      self.knopf.setText("🏷 " + (T.t("e094h.status_rueckfrage", n=len(o), r=r) if r else T.t("e094h.status_offen", n=len(o))))
      self.knopf.setStyleSheet(_ROT if (r or f) else "")
      # Mac-App 0.9.4: offener Dialog folgt Änderungen von außen / an open dialog follows changes from outside
      stand = tuple((h["id"], h.get("zustand")) for h in o)
      if self.dialog is not None and self.dialog.isVisible() and stand != getattr(self, "_stand", None):
         self.dialog.laden()
      self._stand = stand
      neu = [h for h in o if h["id"] > self.gesehen and h["art"] in ("rueckfrage", "fehler")
             and h.get("quelle") != "desktop"]
      if o:
         self.gesehen = max(self.gesehen, max(h["id"] for h in o))
      if neu:
         self.zeigen()

   def zeigen(self):
      """Dialog zeigen (nicht modal, nur einer). / show the dialog (non-modal, only one)."""
      if self.dialog is None:
         self.dialog = HinweisDialog(self.alc.ui)
      else:
         self.dialog.laden()
      self.dialog.show(); self.dialog.raise_(); self.dialog.activateWindow()


def einrichten(alc, menue=None):
   """Statuszeilen-Knopf und Menüpunkt einrichten. / set up the status bar button and the menu item."""
   alc.e094h_status = Statusanzeige(alc)
   if menue is not None:
      a = menue.addAction(T.t("e094h.menue"))
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(alc.e094h_status.zeigen)
   return alc.e094h_status


def am_desktop_gefragt(q, antwort):
   """Rückfrage, die am Desktop direkt beantwortet wurde, zusätzlich in die Liste (gleich erledigt).
   a question answered directly on the desktop is also recorded in the list (done at once)."""
   try:
      tx = {s: EH.frage_text(q, s) for s in ("de", "en")}
      tx["schluessel"] = "e094.frage_text"
      EH.anlegen("rueckfrage", tx, q.get("akkus") or [], q.get("drucker") or "", q.get("soll") or "", "desktop",
                 rueckfragen=[dict(q, entscheidung=antwort)], erledigt=antwort)
   except Exception:                       # noqa: BLE001
      _plog.warning("Etiketten-Hinweis (Desktop)", exc_info=True)


def am_desktop_fehler(meldung, akkus=(), drucker=""):
   """Druckfehler am Desktop (schon als Meldungsfenster gezeigt) zusätzlich in die Liste (gleich erledigt).
   print error on the desktop (already shown) also recorded in the list (done at once)."""
   try:
      EH.anlegen("fehler", T.KText("e094h.druck_fehler", drucker=drucker or "", akkus=", ".join(akkus or []),
                                   meldung=meldung or ""), akkus, drucker, "", "desktop", erledigt=EH.QUITTUNG)
   except Exception:                       # noqa: BLE001
      _plog.warning("Etiketten-Hinweis (Desktop)", exc_info=True)
