# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Pi-Umzug): Desktop-Programm auf dem Raspberry Pi – Anzeige der Stromversorgung in der Statuszeile
# (alle 30 s, Unterspannung rot mit Hinweis) und Dialog „USB-Laufwerke sicher auswerfen …“ im Datei-Menü.
# Auf anderen Systemen richtet einrichten() nichts ein. Die Logik steht in pisystem.py (ohne Qt).
# Mac app 0.9.4 (Pi move): desktop program on the Raspberry Pi – power supply in the status bar (every 30 s,
# under-voltage in red with a hint) and the dialog "safely eject USB drives …" in the File menu. On other systems
# einrichten() sets up nothing. The logic lives in pisystem.py (no Qt).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging
import threading

from PySide6 import QtCore, QtGui, QtWidgets

from . import pisystem as PS
from . import texte as T

_plog = logging.getLogger(__name__)


class _Bote(QtCore.QObject):
   """Bringt den gelesenen Zustand in den GUI-Faden. / carries the state read into the GUI thread."""
   neu = QtCore.Signal(dict)


class Statusanzeige(object):
   """Dauerhafte Anzeige rechts in der Statuszeile; Lesen im Hintergrundfaden (vcgencmd darf die Oberfläche nicht
   aufhalten). / permanent indicator in the status bar; reading in a background thread."""

   def __init__(self, ui):
      """Legt das Etikett an, startet den Zeitgeber (30 s) und liest sofort einmal. / creates the label, starts the timer
      and reads once right away."""
      self.etikett = QtWidgets.QLabel()
      self.etikett.setObjectName("pi094_status")
      ui.statusbar.addPermanentWidget(self.etikett)
      self.bote = _Bote()
      self.bote.neu.connect(self.zeigen)
      self.zeit = QtCore.QTimer()
      self.zeit.setInterval(int(PS.ABSTAND_S * 1000))
      self.zeit.timeout.connect(self.lesen)
      self.zeit.start()
      self._laeuft = False
      self.lesen()

   def lesen(self):
      """Holt den Zustand im Hintergrund (höchstens ein Lauf gleichzeitig). / fetches the state in the background (at most
      one run at a time)."""
      if self._laeuft:
         return
      self._laeuft = True

      def lauf():
         """Liest im Faden und schickt das Ergebnis an die Oberfläche. / reads in the thread and sends the result to the UI."""
         try:
            d = PS.tick() or {}
         except Exception:                      # noqa: BLE001
            _plog.debug("pi_dialog: tick", exc_info=True)
            d = {}
         self._laeuft = False
         self.bote.neu.emit(d)

      threading.Thread(target=lauf, name="pi094", daemon=True).start()

   def zeigen(self, d):
      """Setzt Text, Farbe und Tooltip der Anzeige. / sets the text, colour and tooltip of the indicator."""
      kurz, hinweis, stufe = PS.anzeige(d, T.sprache())
      self.etikett.setText(kurz + ((" – " + hinweis) if stufe == "fehler" and hinweis else ""))
      self.etikett.setToolTip(hinweis or T.t("pi094.kachel_titel"))
      self.etikett.setStyleSheet("color:#c0392b;font-weight:bold" if stufe == "fehler" else "")


class AuswerfenDialog(QtWidgets.QDialog):
   """Liste der USB-Laufwerke mit „Sicher auswerfen“ (Rückfrage, Ergebnis). / list of USB drives with safe eject."""

   def __init__(self, parent=None):
      """Baut die Tabelle und die Knöpfe auf und liest die Liste. / builds the table and the buttons and reads the list."""
      super().__init__(parent)
      self.setWindowTitle(T.t("pi094.dialog_titel"))
      lay = QtWidgets.QVBoxLayout(self)
      self.tab = QtWidgets.QTableWidget(0, 3)
      self.tab.setHorizontalHeaderLabels([T.t("pi094.spalte_laufwerk"), T.t("pi094.spalte_groesse"),
                                          T.t("pi094.spalte_zustand")])
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.itemSelectionChanged.connect(self._wahl)
      lay.addWidget(self.tab)
      self.leer = QtWidgets.QLabel(T.t("pi094.keine_laufwerke"))
      lay.addWidget(self.leer)
      zeile = QtWidgets.QHBoxLayout()
      self.knopf = QtWidgets.QPushButton(T.t("pi094.knopf_auswerfen"))
      self.knopf.clicked.connect(self.auswerfen)
      neu = QtWidgets.QPushButton(T.t("pi094.knopf_neu_lesen"))
      neu.clicked.connect(self.laden)
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen"))
      zu.clicked.connect(self.accept)
      for k in (self.knopf, neu):
         zeile.addWidget(k)
      zeile.addStretch(1)
      zeile.addWidget(zu)
      lay.addLayout(zeile)
      self.liste = []
      self.resize(640, 300)
      self.laden()

   def laden(self):
      """Liest die Laufwerke neu ein und füllt die Tabelle. / reads the drives again and fills the table."""
      self.liste = PS.laufwerke(T.sprache())
      self.tab.setRowCount(len(self.liste))
      for i, d in enumerate(self.liste):
         punkte = ", ".join(t["punkt"] for t in d["eingehaengt"])
         zustand = d["hinweis"] or (T.t("pi094.eingehaengt_unter", punkte=punkte) if punkte
                                    else T.t("pi094.nicht_eingehaengt"))
         for s, w in enumerate(("%s (%s)" % (d["bezeichnung"], d["geraet"]), d["groesse"], zustand)):
            self.tab.setItem(i, s, QtWidgets.QTableWidgetItem(w))
      self.leer.setVisible(not self.liste)
      self.tab.setVisible(bool(self.liste))
      self._wahl()

   def _gewaehlt(self):
      """Gewähltes Laufwerk oder None. / selected drive or None."""
      z = self.tab.currentRow()
      return self.liste[z] if 0 <= z < len(self.liste) and self.tab.selectedItems() else None

   def _wahl(self):
      """Knopf nur für auswerfbare Laufwerke. / button only for ejectable drives."""
      d = self._gewaehlt()
      self.knopf.setEnabled(bool(d and d["auswerfbar"]))

   def auswerfen(self):
      """Fragt nach, wirft aus, zeigt das Ergebnis und liest die Liste neu. / asks first, ejects, shows the result and reads
      the list again."""
      d = self._gewaehlt()
      if not d or not d["auswerfbar"]:
         return
      if QtWidgets.QMessageBox.question(self, T.t("pi094.dialog_titel"), T.t("pi094.rueckfrage", name=d["bezeichnung"])) \
            != QtWidgets.QMessageBox.Yes:
         return
      QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
      try:
         e = PS.auswerfen(d["geraet"], T.sprache())
      finally:
         QtWidgets.QApplication.restoreOverrideCursor()
      (QtWidgets.QMessageBox.information if e.get("ok") else QtWidgets.QMessageBox.warning)(
         self, T.t("pi094.dialog_titel"), e.get("meldung") or "")
      self.laden()


def einrichten(alc, pi=None):
   """Nur auf dem Raspberry Pi: Statusanzeige und Menüpunkt im Datei-Menü; True, wenn eingerichtet. / only on the Pi:
   indicator and menu item in the File menu; True if set up."""
   if not (PS.ist_pi() if pi is None else pi):
      return False
   alc.pi094_status = Statusanzeige(alc.ui)
   a = QtGui.QAction(T.t("pi094.menue"), alc.ui)
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: AuswerfenDialog(alc.ui).exec())
   alc.ui.menuFile.insertAction(alc.ui.actionExit, a)
   return True
