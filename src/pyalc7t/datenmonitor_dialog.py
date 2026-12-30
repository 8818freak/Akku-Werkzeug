# -*- coding: utf-8 -*-
# Mac-App 0.8.0: Fenster „Datenmonitor“ – zeigt die Gerätekommunikation live (gesendete/empfangene Bytes je Befehl)
# und sendet nur Lesebefehle aus der Positivliste des Treibers, ausgeführt im Gerätefaden (keine Konkurrenz um die
# Schnittstelle). Freie Bytes, Schreibbefehle, MC3000 0x88/0x66 gibt es hier nicht.
# Mac app 0.8.0: window "data monitor" – live device traffic; sends only allow-listed read commands in the device
# thread. No free bytes, no write commands, no MC3000 0x88/0x66.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import datenmonitor as DM
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue


class _Bote(QtCore.QObject):
   # DE: Signal bringt Zeilen aus dem Gerätefaden sicher in den GUI-Thread.
   # EN: the signal carries lines from the device thread safely into the GUI thread.
   zeile = QtCore.Signal(str)


class DatenmonitorDialog(QtWidgets.QDialog):
   """Fenster „Datenmonitor“: Mitschnitt der Gerätekommunikation und erlaubte Lesebefehle.
   EN: the "data monitor" window: trace of the device traffic and allowed read commands."""

   def __init__(self, alc, parent=None):
      """Oberfläche aufbauen und Mitschnitt anmelden. / builds the UI and registers the trace."""
      super().__init__(parent)
      self.alc = alc
      self.setObjectName("datenmonitor")
      self.setWindowTitle(_T.t("c_datenmonitor_dialog.titel"))
      self.resize(900, 560)
      self.mit = DM.Mitschnitt()
      self.bote = _Bote()
      self.bote.zeile.connect(self._zeile, QtCore.Qt.QueuedConnection)
      self.mit.rueckruf = self.bote.zeile.emit
      lay = QtWidgets.QVBoxLayout(self)
      hinweis = QtWidgets.QLabel(_T.t("c_datenmonitor_dialog.hinweis"))
      hinweis.setWordWrap(True)
      lay.addWidget(hinweis)
      z = QtWidgets.QHBoxLayout()
      z.addWidget(QtWidgets.QLabel(_T.t("c_datenmonitor_dialog.filter")))
      self.filter = QtWidgets.QLineEdit(); self.filter.setPlaceholderText(_T.t("c_datenmonitor_dialog.filter_tip"))
      self.filter.textChanged.connect(self._neu_zeigen)
      z.addWidget(self.filter, 1)
      self.halt = QtWidgets.QCheckBox("anhalten"); self.halt.toggled.connect(self._halt)
      z.addWidget(self.halt)
      b = QtWidgets.QPushButton(_T.t("c_datenmonitor_dialog.leeren_knopf")); b.clicked.connect(self.leeren); z.addWidget(b)
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      b = QtWidgets.QPushButton(_T.t("c_datenmonitor_dialog.sichern_knopf")); b.clicked.connect(lambda *_: self.sichern()); z.addWidget(b)
      lay.addLayout(z)
      self.text = QtWidgets.QPlainTextEdit(); self.text.setReadOnly(True)
      self.text.setMaximumBlockCount(5000)
      f = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont); self.text.setFont(f)
      lay.addWidget(self.text, 1)
      s = QtWidgets.QHBoxLayout()
      s.addWidget(QtWidgets.QLabel(_T.t("c_datenmonitor_dialog.geraet")))
      self.geraet = QtWidgets.QComboBox()
      for g in getattr(alc, "geraete", []) or []:
         self.geraet.addItem(g.name, g.nr)
      self.geraet.currentIndexChanged.connect(self._befehle_fuellen)
      s.addWidget(self.geraet)
      s.addWidget(QtWidgets.QLabel(_T.t("c_datenmonitor_dialog.lesebefehl")))
      self.befehl = QtWidgets.QComboBox(); self.befehl.setMinimumWidth(220)
      self.befehl.currentIndexChanged.connect(self._kanal_an)
      s.addWidget(self.befehl)
      s.addWidget(QtWidgets.QLabel(_T.t("c_datenmonitor_dialog.kanal")))
      self.kanal = QtWidgets.QSpinBox(); self.kanal.setRange(1, 4)
      s.addWidget(self.kanal)
      self.senden_knopf = QtWidgets.QPushButton(_T.t("c_datenmonitor_dialog.senden_knopf")); self.senden_knopf.clicked.connect(self.senden)
      s.addWidget(self.senden_knopf)
      s.addStretch(1)
      lay.addLayout(s)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self._befehle_fuellen()
      self.mit.starten()

   def _g(self):
      nr = self.geraet.currentData()
      return next((g for g in getattr(self.alc, "geraete", []) or [] if g.nr == nr), None)

   def _befehle_fuellen(self, *a):
      """Auswahl mit den Lesebefehlen der Positivliste des gewählten Geräts füllen.
      EN: fills the choice with the read commands of the allow list of the selected device."""
      self.befehl.clear()
      g = self._g()
      if g is None:
         self.senden_knopf.setEnabled(False)
         return
      for n, t, k in DM.befehle(g.commobject):
         self.befehl.addItem("%s (%s)" % (t, n), (n, k))
      self.kanal.setRange(1, max(1, int(getattr(g.info, "kanaele", 4) or 4)))
      self._kanal_an()

   def _kanal_an(self, *a):
      """Kanalfeld nur für Befehle mit Kanal; Senden nur mit laufendem Gerätefaden.
      EN: the channel field only for commands with a channel; sending only with a running device thread."""
      d = self.befehl.currentData()
      self.kanal.setEnabled(bool(d and d[1]))
      g = self._g()
      self.senden_knopf.setEnabled(bool(d) and g is not None and getattr(g, "commthread", None) is not None)

   def senden(self):
      """Gewählten Lesebefehl im Gerätefaden ausführen; vorher nochmals gegen die Positivliste prüfen.
      EN: runs the selected read command in the device thread; checks it against the allow list once more."""
      g = self._g()
      d = self.befehl.currentData()
      if g is None or not d:
         return False
      name, mit_kanal = d
      # DE: Sicherheitsprüfung – nie etwas senden, das nicht ausdrücklich erlaubt ist.
      # EN: safety check – never send anything that is not explicitly allowed.
      if not DM.erlaubt(name):
         return False
      kanal = self.kanal.value() if mit_kanal else None
      th = getattr(g, "commthread", None)
      if th is None:
         self.mit.eintrag(_T.t("c_datenmonitor_dialog.nicht_verbunden", name=g.name))
         return False

      def auftrag():
         ok, text = DM.ausfuehren(g.commobject, name, kanal)
         self.mit.eintrag("— %s: %s" % (g.name, text))
      th.auftrag(auftrag, "")
      return True

   def _zeile(self, z):
      """Neue Mitschnittzeile anhängen, wenn sie zum Filter paßt. / appends a new trace line if it matches the filter."""
      f = self.filter.text().strip().lower()
      if not f or f in z.lower():
         self.text.appendPlainText(z)

   def _neu_zeigen(self, *a):
      self.text.setPlainText(self.mit.text(self.filter.text()))
      self.text.moveCursor(QtGui.QTextCursor.End)

   def _halt(self, an):
      self.mit.angehalten = bool(an)

   def leeren(self):
      """Mitschnitt und Anzeige leeren. / clears the trace and the display."""
      with self.mit.lock:
         self.mit.zeilen.clear()
      self.text.clear()

   def sichern(self, pfad=None):
      """Mitschnitt als Textdatei speichern (ohne pfad mit Dateidialog). / saves the trace as a text file."""
      if pfad is None:
         from . import plattform
         # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ / two buttons
         from .speichern import speichern_unter, oeffnen_falls
         # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
         # 0.9.3 (eighth Windows test): suggested file name in the program language
         from . import texte as _TXT
         pfad, oeffnen = speichern_unter(self, _T.t("c_datenmonitor_dialog.sichern_titel"), os.path.join(
            plattform.dokumente_ordner(), _TXT.t("dateiname.datenmonitor")), "Text (*.txt)", "txt")
         if not pfad:
            return None
      else:
         oeffnen = False
      with open(pfad, "w", encoding="utf-8") as f:
         f.write(self.mit.text() + "\n")
      if oeffnen:
         oeffnen_falls(pfad, True)
      return pfad

   def done(self, r):
      self.mit.stoppen()
      super().done(r)


def oeffnen(alc):
   """Fenster öffnen (nur einmal; ohne Fensterverwaltung als modaler Dialog). / opens the window (only once)."""
   from . import fenster
   try:
      return fenster.zeigen("datenmonitor", lambda: DatenmonitorDialog(alc, getattr(alc, "ui", None)))
   except Exception:
      return DatenmonitorDialog(alc, getattr(alc, "ui", None)).exec()


def einrichten(alc, menu):
   """Menüpunkt „Datenmonitor“ anlegen. / adds the menu item for the data monitor."""
   a = menu.addAction(_T.t("c_datenmonitor_dialog.menue"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: oeffnen(alc))
   alc.datenmonitor_aktion = a
   return a
