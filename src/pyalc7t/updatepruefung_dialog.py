# -*- coding: utf-8 -*-
"""
updatepruefung_dialog.py – Mac-App 0.9.2: Fenster „Nach Aktualisierungen suchen …“ (Hilfe-Menü) und die
automatische Prüfung beim Programmstart.
updatepruefung_dialog.py – Mac app 0.9.2: window "Check for updates …" (help menu) and the automatic check at
program start.

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Die Logik steckt in updatepruefung.py (ohne Qt). Dieses Fenster holt die Einwilligung (eigene Rückfrage vor der
    ersten Netzanfrage), stellt Automatik und Teile ein (Programm, App, jedes PDF je Sprache), zeigt das Ergebnis und
    lädt Ausgewähltes erst nach Bestätigung und Ordnerwahl. Netzanfragen laufen in einem Hintergrund-Thread, damit
    die Oberfläche nicht hängt.
EN: The logic lives in updatepruefung.py (no Qt). This window asks for consent (own question before the first
    network request), sets automatic mode and parts, shows the result and downloads selected files only after
    confirmation and choosing a folder. Network requests run in a background thread so the UI never freezes.
"""
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import threading

from PySide6 import QtCore, QtWidgets

from . import texte as T
from . import updatepruefung as U


class _Bote(QtCore.QObject):
   """Bringt Ergebnisse aus dem Hintergrund-Thread in den GUI-Thread (Signal, queued).
      carries results from the background thread into the GUI thread (queued signal)."""
   fertig = QtCore.Signal(object)


def _sprache():
   """Sprachcode der Oberfläche (de/en/…). / UI language code."""
   return T.sprache()


def einwilligung_erfragen(parent):
   """Fragt die Einwilligung ab und speichert sie bei „Ja“. Liefert True, wenn sie (jetzt) vorliegt.
      asks for consent and stores it on "yes". Returns True if consent is (now) given."""
   if U.lesen().get("einwilligung"):
      return True
   box = QtWidgets.QMessageBox(parent)
   box.setWindowTitle(T.t("aktualisierung.einwilligung_titel"))
   box.setIcon(QtWidgets.QMessageBox.Question)
   box.setText(T.t("aktualisierung.einwilligung_text"))
   ja = box.addButton(T.t("aktualisierung.einwilligung_ja"), QtWidgets.QMessageBox.AcceptRole)
   box.addButton(QtWidgets.QMessageBox.Cancel)
   box.exec()
   if box.clickedButton() is ja:
      U.einwilligen(True)
      return True
   return False


class UpdateDialog(QtWidgets.QDialog):
   """Einstellungen und Ergebnis der Updateprüfung. / settings and result of the update check."""

   def __init__(self, parent=None):
      """Baut das Fenster aus dem gespeicherten Stand auf. / builds the window from the stored state."""
      super().__init__(parent)
      self.setObjectName("updatepruefung")
      self.setWindowTitle(T.t("aktualisierung.titel"))
      self._bote = _Bote()
      self._bote.fertig.connect(self._ergebnis_zeigen, QtCore.Qt.QueuedConnection)
      v = QtWidgets.QVBoxLayout(self)
      erkl = QtWidgets.QLabel(T.t("aktualisierung.erklaerung"))
      erkl.setWordWrap(True)
      v.addWidget(erkl)
      # Einwilligung / consent
      zeile = QtWidgets.QHBoxLayout()
      self.einw_text = QtWidgets.QLabel()
      self.einw_text.setWordWrap(True)
      zeile.addWidget(self.einw_text, 1)
      self.einw_knopf = QtWidgets.QPushButton()
      self.einw_knopf.clicked.connect(self._einwilligung_umschalten)
      zeile.addWidget(self.einw_knopf)
      v.addLayout(zeile)
      self.auto = QtWidgets.QCheckBox(T.t("aktualisierung.automatisch"))
      self.auto.toggled.connect(self._auto_geaendert)
      v.addWidget(self.auto)
      # Teile / parts (Programm, App, jedes PDF je Sprache)
      g = QtWidgets.QGroupBox(T.t("aktualisierung.was"))
      gl = QtWidgets.QGridLayout(g)
      self.teile = {}
      sp = _sprache()
      for i, k in enumerate(U.SCHLUESSEL):
         cb = QtWidgets.QCheckBox(U.text(k, "de" if sp == "de" else "en"))
         cb.setObjectName("teil_" + k)
         cb.toggled.connect(lambda an, k=k: U.einstellen(teile={k: an}))
         self.teile[k] = cb
         gl.addWidget(cb, i if i < 2 else 2 + (i - 2) // 2, 0 if i < 2 else (i - 2) % 2)
      v.addWidget(g)
      # Ergebnis / result
      self.stand = QtWidgets.QLabel()
      self.stand.setWordWrap(True)
      v.addWidget(self.stand)
      self.liste = QtWidgets.QListWidget()
      self.liste.setMinimumHeight(90)
      v.addWidget(self.liste, 1)
      hinweis = QtWidgets.QLabel(T.t("aktualisierung.hinweis_installation"))
      hinweis.setWordWrap(True)
      hinweis.setStyleSheet("color: gray")
      v.addWidget(hinweis)
      kn = QtWidgets.QHBoxLayout()
      self.jetzt = QtWidgets.QPushButton(T.t("aktualisierung.jetzt"))
      self.jetzt.clicked.connect(self._jetzt_pruefen)
      self.laden = QtWidgets.QPushButton(T.t("aktualisierung.laden"))
      self.laden.clicked.connect(self._laden)
      self.seite = QtWidgets.QPushButton(T.t("aktualisierung.seite"))
      self.seite.clicked.connect(self._seite)
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen"))
      zu.clicked.connect(self.accept)
      for b in (self.jetzt, self.laden, self.seite):
         kn.addWidget(b)
      kn.addStretch(1)
      kn.addWidget(zu)
      v.addLayout(kn)
      self.resize(620, 560)
      self._auffrischen()

   # ------------------------------------------------------------------ Anzeige / display
   def _auffrischen(self):
      """Schalter und Ergebnis aus der Datei zeigen. / shows switches and result from the file."""
      d = U.lesen()
      e = d.get("einwilligung")
      self.einw_text.setText(T.t("aktualisierung.einwilligung_seit", datum=e[:10]) if e
                             else T.t("aktualisierung.einwilligung_keine"))
      self.einw_knopf.setText(T.t("aktualisierung.einwilligung_zuruecknehmen") if e
                              else T.t("aktualisierung.einwilligung_ja"))
      self.auto.blockSignals(True)
      self.auto.setChecked(bool(d.get("automatisch")))
      self.auto.setEnabled(bool(e))
      self.auto.blockSignals(False)
      for k, cb in self.teile.items():
         cb.blockSignals(True)
         cb.setChecked(bool(d["teile"].get(k)))
         cb.blockSignals(False)
      self._ergebnis_zeigen(d.get("ergebnis"), speichern=False)

   def _ergebnis_zeigen(self, erg, speichern=True):
      """Ergebnis einer Prüfung in Text und Liste umsetzen. / turns a check result into text and list."""
      self.jetzt.setEnabled(True)
      self.liste.clear()
      self._erg = erg or {}
      if not erg:
         self.stand.setText(T.t("aktualisierung.nie"))
      elif not erg.get("ok"):
         self.stand.setText(T.t("aktualisierung.fehler", text=erg.get("fehler") or "?"))
      elif not erg.get("neu"):
         self.stand.setText(T.t("aktualisierung.aktuell", fassung=erg.get("eigene") or "")
                            + "  " + T.t("aktualisierung.letzte", zeit=(erg.get("geprueft") or "").replace("T", " ")))
      else:
         schl = "aktualisierung.neu_vorab" if erg.get("vorabversion") else "aktualisierung.neu"
         self.stand.setText(T.t(schl, fassung=erg.get("neueste")) + "  " +
                            T.t("aktualisierung.letzte", zeit=(erg.get("geprueft") or "").replace("T", " ")))
         if not erg.get("teile"):
            self.liste.addItem(T.t("aktualisierung.nichts_gewaehlt"))
         for t in erg.get("teile") or []:
            groesse = " (%.1f MB)" % (t["groesse"] / 1e6) if t.get("groesse") else ""
            it = QtWidgets.QListWidgetItem("%s – %s%s" % (U.text(t["teil"], "de" if _sprache() == "de" else "en"),
                                                          t.get("name") or t.get("url"), groesse))
            it.setData(QtCore.Qt.UserRole, t)
            if t.get("name"):
               it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
               it.setCheckState(QtCore.Qt.Checked)
            self.liste.addItem(it)
      self.laden.setEnabled(bool(erg and erg.get("neu") and erg.get("teile")))
      self.seite.setEnabled(bool(erg and erg.get("seite")))

   # ------------------------------------------------------------------ Aktionen / actions
   def _einwilligung_umschalten(self):
      """Einwilligung geben (mit Rückfrage) oder zurücknehmen. / give consent (with question) or withdraw it."""
      if U.lesen().get("einwilligung"):
         U.einwilligen(False)
      else:
         einwilligung_erfragen(self)
      self._auffrischen()

   def _auto_geaendert(self, an):
      """Automatik speichern (nur mit Einwilligung möglich). / stores automatic mode (requires consent)."""
      try:
         U.einstellen(automatisch=an)
      except ValueError:
         self._auffrischen()

   def _jetzt_pruefen(self):
      """Prüfung im Hintergrund starten; ohne Einwilligung vorher fragen.
         starts a check in the background; asks for consent first if missing."""
      if not einwilligung_erfragen(self):
         return
      self._auffrischen()
      self.jetzt.setEnabled(False)
      self.stand.setText(T.t("allgemein.laden"))
      threading.Thread(target=lambda: self._bote.fertig.emit(U.pruefen()), daemon=True).start()

   def _laden(self):
      """Angehakte Einträge nach Ordnerwahl herunterladen (Vorgabe: Downloads-Ordner).
         downloads the ticked entries after choosing a folder (default: Downloads folder)."""
      gewaehlt = []
      for i in range(self.liste.count()):
         it = self.liste.item(i)
         t = it.data(QtCore.Qt.UserRole)
         if t and t.get("name") and it.checkState() == QtCore.Qt.Checked:
            gewaehlt.append(t)
      if not gewaehlt:
         return
      ordner = QtWidgets.QFileDialog.getExistingDirectory(self, T.t("aktualisierung.ordner_waehlen"),
                                                          os.path.expanduser("~/Downloads"))
      if not ordner:
         return
      meldungen = []
      QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
      try:
         for t in gewaehlt:
            try:
               meldungen.append(T.t("aktualisierung.geladen", pfad=U.herunterladen(t, ordner)))
            except Exception as e:          # noqa: BLE001 – Fehler anzeigen statt abstürzen / show, never crash
               meldungen.append(T.t("aktualisierung.laden_fehler", text=str(e)[:200]))
      finally:
         QtWidgets.QApplication.restoreOverrideCursor()
      QtWidgets.QMessageBox.information(self, T.t("aktualisierung.titel"), "\n".join(meldungen))

   def _seite(self):
      """Release-Seite im Browser öffnen (nur auf Klick). / opens the release page in the browser (on click only)."""
      from PySide6 import QtGui
      QtGui.QDesktopServices.openUrl(QtCore.QUrl((self._erg or {}).get("seite") or U.SEITE_URL))


def zeigen(parent=None):
   """Fenster öffnen (über fenster.py, damit Lage gemerkt wird). / opens the window (via fenster.py for its position)."""
   from . import fenster
   return fenster.zeigen("updatepruefung", lambda: UpdateDialog(parent))


class Automatik(QtCore.QObject):
   """Prüft beim Programmstart (verzögert), wenn fällig, und meldet eine neue Fassung in der Statuszeile und mit
      einem Hinweisfenster. Ohne Einwilligung/Automatik passiert nichts.
      checks at program start (delayed) if due and reports a new version in the status bar and with a notice.
      Without consent/automatic mode nothing happens."""
   neu = QtCore.Signal(object)

   def __init__(self, hauptfenster, verzoegerung_ms=20000):
      """Startet den Zeitgeber für die einmalige Prüfung. / starts the timer for the one-off check."""
      super().__init__(hauptfenster)
      self.hf = hauptfenster
      self.neu.connect(self._melden, QtCore.Qt.QueuedConnection)
      QtCore.QTimer.singleShot(verzoegerung_ms, self._vielleicht)

   def _vielleicht(self):
      """Nur wenn fällig: Prüfung im Hintergrund. / only if due: check in the background."""
      if not U.faellig():
         return
      threading.Thread(target=lambda: self.neu.emit(U.pruefen()), daemon=True).start()

   def _melden(self, erg):
      """Neue Fassung melden (nie laden, nie installieren). / reports a new version (never downloads/installs)."""
      if not (erg and erg.get("ok") and erg.get("neu") and erg.get("teile")):
         return
      text = T.t("aktualisierung.meldung_neu", fassung=erg.get("neueste"))
      try:
         self.hf.statusBar().showMessage(text, 60000)
      except (RuntimeError, AttributeError):      # noqa: BLE001 – Statuszeile fehlt (Tests) / no status bar (tests)
         pass
      box = QtWidgets.QMessageBox(self.hf)
      box.setWindowTitle(T.t("aktualisierung.titel"))
      box.setText(text)
      zeigen_k = box.addButton(T.t("aktualisierung.titel") + " …", QtWidgets.QMessageBox.AcceptRole)
      box.addButton(QtWidgets.QMessageBox.Close)
      box.buttonClicked.connect(lambda b: zeigen(self.hf) if b is zeigen_k else None)
      box.open()
