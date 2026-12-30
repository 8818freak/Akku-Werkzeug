# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Oberfläche für Gastakkus – Liste, schnell anlegen, in den eigenen Bestand übernehmen, entfernen
# (Papierkorb mit Wiederherstellen), Bericht für den Besitzer, Etikett, Ladelotse; Nachfrage „noch behalten?“ beim
# Programmstart für lange nicht benutzte Gastakkus.
# Mac app 0.7.0: user interface for guest batteries – list, quick create, take over, remove (recycle bin with
# restore), report for the owner, label, charging pilot; "keep?" question at program start.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
import datetime

from PySide6 import QtCore, QtGui, QtWidgets

from .alccore import *
from . import gast as G


class GastAnlegen(QtWidgets.QDialog):
   """Schnellfenster „Gastakku anlegen“: Vorlage ODER Typ/Zellen/Kapazität, Besitzer, Notiz.
   quick window: template OR type/cells/capacity, owner, note."""

   def __init__(self, parent=None):
      """Baut das Formular auf. / builds the form."""
      super().__init__(parent)
      self.setObjectName("gast_anlegen")
      self.setWindowTitle(T.t("c_gast_dialog.anlegen_titel"))
      self.nummer = None
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("c_gast_dialog.naechste_nummer")
                           % G.naechste_nummer())
      t.setWordWrap(True)
      lay.addWidget(t)
      form = QtWidgets.QFormLayout()
      self.aus_vorlage = QtWidgets.QRadioButton(T.t("c_gast_dialog.aus_akkutyp_vorlage"))
      self.von_hand = QtWidgets.QRadioButton(T.t("c_gast_dialog.typ_zellen_kapazitaet_angeben"))
      self.vorlage = QtWidgets.QComboBox()
      from .akkudb import vorlagen
      for v in vorlagen():
         self.vorlage.addItem(v["name"], v["id"])
      self.vorlage.setEditable(True)
      self.vorlage.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
      try:
         self.vorlage.completer().setFilterMode(QtCore.Qt.MatchContains)
         self.vorlage.completer().setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
      except Exception:
         pass
      self.typ = QtWidgets.QComboBox()
      for k, n in dict_akku_typ.items():
         self.typ.addItem(n, k)
      self.zellen = QtWidgets.QSpinBox(); self.zellen.setRange(1, 40); self.zellen.setValue(1)
      self.cnenn = QtWidgets.QDoubleSpinBox(); self.cnenn.setRange(0.01, 500); self.cnenn.setDecimals(3)
      self.cnenn.setValue(2.0); self.cnenn.setSuffix(" Ah")
      form.addRow(self.aus_vorlage)
      form.addRow(T.t("c_gast_dialog.akkutyp"), self.vorlage)
      form.addRow(self.von_hand)
      hz = QtWidgets.QHBoxLayout()
      hz.addWidget(self.typ); hz.addWidget(QtWidgets.QLabel(T.t("detail.zellen"))); hz.addWidget(self.zellen)
      hz.addWidget(QtWidgets.QLabel(T.t("c_gast_dialog.kapazitaet"))); hz.addWidget(self.cnenn)
      form.addRow("", hz)
      self.bez = QtWidgets.QLineEdit(); self.bez.setPlaceholderText(T.t("c_gast_dialog.optional_z_b_akku"))
      self.besitzer = QtWidgets.QLineEdit(); self.besitzer.setPlaceholderText("optional")
      self.notiz = QtWidgets.QLineEdit(); self.notiz.setPlaceholderText("optional")
      form.addRow(T.t("c_gast_dialog.bezeichnung"), self.bez)
      form.addRow(T.t("c_gast_dialog.besitzer"), self.besitzer)
      form.addRow(T.t("c_gast_dialog.notiz"), self.notiz)
      lay.addLayout(form)
      (self.aus_vorlage if self.vorlage.count() else self.von_hand).setChecked(True)
      self.aus_vorlage.setEnabled(self.vorlage.count() > 0)
      for r in (self.aus_vorlage, self.von_hand):
         r.toggled.connect(self._umschalten)
      self._umschalten()
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      bb.addButton(T.t("app_anlegen.anlegen"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.accepted.connect(self.anlegen); bb.rejected.connect(self.reject)
      lay.addWidget(bb)

   def _umschalten(self, *a):
      """Schaltet zwischen Vorlage und Handangabe um. / switches between template and manual entry."""
      v = self.aus_vorlage.isChecked()
      self.vorlage.setEnabled(v)
      for w in (self.typ, self.zellen, self.cnenn):
         w.setEnabled(not v)

   def anlegen(self):
      """Legt den Gastakku an und merkt die neue Nummer. / creates the guest battery and keeps the new number."""
      try:
         if self.aus_vorlage.isChecked():
            i = self.vorlage.findText(self.vorlage.currentText())
            vid = self.vorlage.itemData(i if i >= 0 else self.vorlage.currentIndex())
            self.nummer = G.anlegen(vorlage_id=vid, besitzer=self.besitzer.text().strip(),
                                    notiz=self.notiz.text().strip(), bezeichnung=self.bez.text().strip())
         else:
            self.nummer = G.anlegen(akkutyp=self.typ.currentData(), zellen=self.zellen.value(),
                                    cnenn=self.cnenn.value(), besitzer=self.besitzer.text().strip(),
                                    notiz=self.notiz.text().strip(), bezeichnung=self.bez.text().strip())
      except ValueError as e:
         QtWidgets.QMessageBox.warning(self, T.t("c_gast_dialog.gastakku"), str(e)); return
      self.accept()


class PapierkorbDialog(QtWidgets.QDialog):
   """Entfernte Gastakkus wiederherstellen oder endgültig löschen. / restore or finally delete removed guests."""

   def __init__(self, parent=None):
      """Baut die Liste mit den Knöpfen auf. / builds the list with its buttons."""
      super().__init__(parent)
      self.setObjectName("gast_papierkorb")
      self.setWindowTitle(T.t("c_gast_dialog.papierkorb_entfernte_gastakkus"))
      lay = QtWidgets.QVBoxLayout(self)
      self.liste = QtWidgets.QListWidget()
      lay.addWidget(self.liste)
      z = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton(T.t("c_gast_dialog.wiederherstellen")); b.clicked.connect(self.wiederherstellen); z.addWidget(b)
      b = QtWidgets.QPushButton(T.t("c_gast_dialog.endgueltig_loeschen")); b.clicked.connect(self.loeschen); z.addWidget(b)
      z.addStretch(1)
      b = QtWidgets.QPushButton(T.t("knopf.schliessen")); b.clicked.connect(self.accept); z.addWidget(b)
      lay.addLayout(z)
      self.resize(460, 320)
      self.laden()

   def laden(self):
      """Füllt die Liste mit dem Papierkorb-Inhalt. / fills the list with the recycle bin content."""
      self.liste.clear()
      for e in G.papierkorb():
         it = QtWidgets.QListWidgetItem(T.t("c_gast_dialog.entfernt") % (e["nummer"], e["zeit"].replace("T", " ")[:16]))
         it.setData(QtCore.Qt.UserRole, e["id"])
         self.liste.addItem(it)

   def _id(self):
      it = self.liste.currentItem()
      return it.data(QtCore.Qt.UserRole) if it is not None else None

   def wiederherstellen(self):
      """Holt den gewählten Eintrag zurück. / restores the selected entry."""
      i = self._id()
      if i is None:
         return
      try:
         nr = G.wiederherstellen(i)
      except ValueError as e:
         QtWidgets.QMessageBox.warning(self, T.t("c_gast_dialog.papierkorb"), str(e)); return
      QtWidgets.QMessageBox.information(self, T.t("c_gast_dialog.papierkorb"),
                                        T.t("c_gast_dialog.gastakku_wieder_da") % nr)
      self.laden()

   def loeschen(self):
      """Löscht den gewählten Eintrag nach Rückfrage endgültig. / deletes the selected entry for good after asking."""
      i = self._id()
      if i is None:
         return
      if QtWidgets.QMessageBox.question(self, T.t("c_gast_dialog.papierkorb"),
                                        T.t("c_gast_dialog.endgueltig_loeschen_laesst_sich")) == QtWidgets.QMessageBox.Yes:
         G.papierkorb_leeren(i)
         self.laden()


class GastDialog(QtWidgets.QDialog):
   """Liste der Gastakkus mit allen Aktionen. / list of guest batteries with all actions."""

   def __init__(self, parent=None, alc=None):
      """Baut Tabelle, Knopfzeilen und Nachfragefrist auf. / builds the table, button rows and the ask period."""
      super().__init__(parent)
      self.setObjectName("gaeste")
      self.alc = alc
      self.setWindowTitle(T.t("app_gast.gastakkus"))
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("c_gast_dialog.erklaerung"))
      t.setWordWrap(True)
      lay.addWidget(t)
      self.tab = QtWidgets.QTableWidget(0, 5)
      self.tab.setHorizontalHeaderLabels([T.t("liste.nummer"), T.t("detail.besitzer"), T.t("c_gast_dialog.akkutyp_2"),
                                          T.t("c_gast_dialog.gast_seit"), T.t("c_gast_dialog.zuletzt_benutzt")])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.doubleClicked.connect(self.akku_zeigen)
      lay.addWidget(self.tab, 1)
      z1 = QtWidgets.QHBoxLayout()
      for text, fn in ((T.t("c_gast_dialog.neu"), self.neu), (T.t("c_gast_dialog.ladelotse"), self.lotse), (T.t("c_gast_dialog.etikett"), self.etikett),
                       (T.t("c_gast_dialog.bericht_besitzer"), self.bericht), (T.t("c_gast_dialog.akkufenster_zeigen"),
                                                                               self.akku_zeigen)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); z1.addWidget(b)
      z1.addStretch(1)
      lay.addLayout(z1)
      z2 = QtWidgets.QHBoxLayout()
      for text, fn in ((T.t("c_gast_dialog.eigenen_bestand_uebernehmen"), self.uebernehmen), (T.t("c_gast_dialog.entfernen_papierkorb"), self.entfernen),
                       (T.t("c_gast_dialog.papierkorb_2"), self.papierkorb)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); z2.addWidget(b)
      z2.addStretch(1)
      z2.addWidget(QtWidgets.QLabel(T.t("c_gast_dialog.nachfragen_nach")))
      self.tage = QtWidgets.QSpinBox(); self.tage.setRange(0, 365); self.tage.setSpecialValueText(T.t("vm093c.ew_nie"))
      self.tage.setSuffix(T.t("c_gast_dialog.tagen_ohne_nutzung"))
      try:
         from .alcconfig import ALCCONFIG
         self.tage.setValue(int(ALCCONFIG.get("pyalc7t", "gast_nachfrage_tage", 30) or 0))
      except Exception:
         self.tage.setValue(30)
      self.tage.valueChanged.connect(self._tage_merken)
      z2.addWidget(self.tage)
      b = QtWidgets.QPushButton(T.t("knopf.schliessen")); b.clicked.connect(self.accept); z2.addWidget(b)
      lay.addLayout(z2)
      self.resize(820, 420)
      self.laden()

   def _tage_merken(self, v):
      """Speichert die Nachfragefrist in der Konfiguration. / stores the ask period in the configuration."""
      try:
         from .alcconfig import ALCCONFIG
         ALCCONFIG.put("pyalc7t", "gast_nachfrage_tage", int(v))
         ALCCONFIG.save()
      except Exception:
         pass

   def laden(self, waehle=None):
      """Füllt die Tabelle neu, wählt optional eine Nummer. / refills the table, optionally selects a number."""
      zeilen = G.liste()
      self.tab.setRowCount(len(zeilen))
      for i, g in enumerate(zeilen):
         for j, w in enumerate((g["nummer"], g["besitzer"], g["vname"], g["gast_seit"], g["zuletzt"] or "–")):
            self.tab.setItem(i, j, QtWidgets.QTableWidgetItem(w))
         if g["nummer"] == waehle:
            self.tab.selectRow(i)
      self.tab.resizeColumnsToContents()

   def gewaehlt(self, frage=True):
      """Nummer der gewählten Zeile oder None (mit Hinweis). / number of the selected row or None (with a hint)."""
      r = self.tab.currentRow()
      if r < 0 or not self.tab.selectedItems():
         if frage:
            QtWidgets.QMessageBox.information(self, T.t("app_gast.gastakkus"),
                                              T.t("c_gast_dialog.zuerst_gastakku_waehlen"))
         return None
      return self.tab.item(r, 0).text()

   def neu(self):
      """Neuen Gastakku anlegen, danach Etikett anbieten. / create a new guest, then offer a label."""
      d = GastAnlegen(self)
      if d.exec() and d.nummer:
         self.laden(d.nummer)
         try:
            from . import etiketten_bauform_dialog
            etiketten_bauform_dialog.nach_anlegen(self, d.nummer)
         except Exception:
            _plog.debug("GastDialog.neu: Etikettangebot nach dem Anlegen", exc_info=True)
      return d.nummer

   def lotse(self):
      """Öffnet den Ladelotsen für den gewählten Gast. / opens the charging pilot for the selected guest."""
      nr = self.gewaehlt()
      if nr:
         from . import lotse_dialog
         from .akkudb import _ALC
         lotse_dialog.oeffnen(self.alc or _ALC[0], nr, None, self)

   def etikett(self):
      """Öffnet den Etikettendruck für den Gast. / opens label printing for the guest."""
      nr = self.gewaehlt()
      if nr:
         from . import etiketten_bauform_dialog
         etiketten_bauform_dialog.oeffnen(self, [nr])

   def bericht(self):
      """Bericht für den Besitzer (ohne eigene Daten). / report for the owner (without own data)."""
      nr = self.gewaehlt()
      if nr:
         from . import bericht
         bericht.bericht_dialog(self, [nr], gast=True)

   def akku_zeigen(self, *a):
      """Zeigt den Gast im Akkufenster (Gäste dort einblenden). / shows the guest in the battery window."""
      nr = self.gewaehlt()
      if nr:
         from . import akkudb
         try:
            from .alcconfig import ALCCONFIG
            ALCCONFIG.put("pyalc7t", "gaeste_zeigen", True)
         except Exception:
            pass
         akkudb.AkkusDialog(self, auswahl=nr).exec()
         self.laden(nr)

   def uebernehmen(self):
      """Übernimmt den Gast mit neuer Nummer in den eigenen Bestand. / takes the guest over with a new number."""
      nr = self.gewaehlt()
      if not nr:
         return
      from .akkudb import naechste_freie
      neu, ok = QtWidgets.QInputDialog.getText(self, T.t("knopf.uebernehmen"), T.t("c_gast_dialog.gastakku_eigenen_bestand_uebernehmen") % nr,
                                               QtWidgets.QLineEdit.Normal, naechste_freie())
      if not ok:
         return
      try:
         neu = G.uebernehmen(nr, neu.strip() or None)
      except ValueError as e:
         QtWidgets.QMessageBox.warning(self, T.t("knopf.uebernehmen"), str(e)); return
      QtWidgets.QMessageBox.information(self, T.t("knopf.uebernehmen"), T.t("c_gast_dialog.jetzt_eigener_akku") % neu)
      self.laden()

   def entfernen(self):
      """Legt den Gast nach Rückfrage in den Papierkorb. / moves the guest to the recycle bin after asking."""
      nr = self.gewaehlt()
      if not nr:
         return
      if QtWidgets.QMessageBox.question(self, T.t("c_gast_dialog.entfernen"),
                                        T.t("c_gast_dialog.gastakku_samt_geschichte_papierkorb") % nr) != QtWidgets.QMessageBox.Yes:
         return
      G.entfernen(nr)
      self.laden()

   def papierkorb(self):
      PapierkorbDialog(self).exec()
      self.laden()


class NachfrageDialog(QtWidgets.QDialog):
   """„Noch behalten?“ für lange nicht benutzte Gastakkus (nicht modal, beim Programmstart).
   "keep?" for guest batteries unused for long (non-modal, at program start)."""

   def __init__(self, parent, faellige, alc=None):
      """Liste der fälligen Gäste zum Abhaken. / list of due guests to tick."""
      super().__init__(parent)
      self.setObjectName("gast_nachfrage")
      self.alc = alc
      self.setWindowTitle(T.t("c_gast_dialog.gastakkus_behalten"))
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("c_gast_dialog.diese_gastakkus_wurden_lange"))
      t.setWordWrap(True)
      lay.addWidget(t)
      self.liste = QtWidgets.QListWidget()
      for g in faellige:
         it = QtWidgets.QListWidgetItem(T.t("c_gast_dialog.zuletzt") % (g["nummer"], (" (%s)" % g["besitzer"]) if g["besitzer"]
                                                                   else "", g["vname"], g["zuletzt"] or g["gast_seit"]))
         it.setData(QtCore.Qt.UserRole, g["nummer"])
         it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
         it.setCheckState(QtCore.Qt.Unchecked)
         self.liste.addItem(it)
      lay.addWidget(self.liste)
      hinweis = QtWidgets.QLabel(T.t("c_gast_dialog.angehakte_kommen_papierkorb_wiederherste"))
      hinweis.setWordWrap(True); hinweis.setStyleSheet("color: gray")
      lay.addWidget(hinweis)
      bb = QtWidgets.QDialogButtonBox()
      bb.addButton(T.t("c_gast_dialog.angehakte_entfernen"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.addButton(T.t("c_gast_dialog.alle_behalten"), QtWidgets.QDialogButtonBox.RejectRole)
      g = bb.addButton(T.t("app_akkus.gastakkus"), QtWidgets.QDialogButtonBox.ActionRole)
      g.clicked.connect(self._liste)
      bb.accepted.connect(self.entfernen); bb.rejected.connect(self.behalten)
      lay.addWidget(bb)

   def _merken(self):
      # Nachfrage erst nach Ablauf der Frist wiederholen: Nutzungsdatum gilt als „heute“ (Logbuch-Eintrag)
      # ask again only after the period: log an entry so "last used" becomes today
      from .akkudb import ereignis
      for i in range(self.liste.count()):
         it = self.liste.item(i)
         if it.checkState() != QtCore.Qt.Checked:
            try:
               ereignis(it.data(QtCore.Qt.UserRole), None, "info", T.KText("vm093f.lb_gast_behalten"))
            except Exception:
               _plog.exception("NachfrageDialog._merken: Logbucheintrag geht verloren")

   def entfernen(self):
      """Angehakte in den Papierkorb, die übrigen als behalten merken. / bin the ticked ones, keep the rest."""
      for i in range(self.liste.count()):
         it = self.liste.item(i)
         if it.checkState() == QtCore.Qt.Checked:
            try:
               G.entfernen(it.data(QtCore.Qt.UserRole))
            except ValueError:
               pass
      self._merken()
      self.accept()

   def behalten(self):
      self._merken()
      self.reject()

   def _liste(self):
      self.behalten()
      oeffnen(self.alc, self.parent())


def oeffnen(alc, parent=None):
   """Öffnet die Gastakku-Liste (nicht modal, sonst modal). / opens the guest list (non-modal, else modal)."""
   from . import fenster
   parent = parent or getattr(alc, "ui", None)
   try:
      return fenster.zeigen("gaeste", lambda: GastDialog(parent, alc))
   except Exception:
      return GastDialog(parent, alc).exec()


def nachfrage_beim_start(alc):
   """Einmal je Tag beim Programmstart: lange nicht benutzte Gastakkus nachfragen (nicht modal).
   once a day at program start: ask about guest batteries unused for long (non-modal)."""
   try:
      from .alcconfig import ALCCONFIG
      heute = datetime.date.today().isoformat()
      if ALCCONFIG.get("pyalc7t", "gast_nachfrage_zuletzt", "") == heute:
         return None
      faellig = G.nachfrage_faellig()
      if not faellig:
         return None
      ALCCONFIG.put("pyalc7t", "gast_nachfrage_zuletzt", heute)
      # Mac-App 0.9.2: gleich speichern (bisher erst beim Beenden – nach Absturz/Abschuß kam die Nachfrage erneut)
      # Mac app 0.9.2: save at once (so far only on quit – after a crash/kill the question came again)
      try:
         ALCCONFIG.save()
      except (_AlcConfigError, AttributeError):
         _plog.debug("nachfrage_beim_start", exc_info=True)
   except Exception:
      _plog.exception("nachfrage_beim_start: Gast-Nachfrage fällt still aus")
      return None
   d = NachfrageDialog(getattr(alc, "ui", None), faellig, alc)
   d.setAttribute(QtCore.Qt.WA_DeleteOnClose)
   d.show()
   return d


def einrichten(alc, menu):
   """Menüpunkte „Gastakkus …“ und „Gastakku anlegen …“; Nachfrage 20 s nach dem Start.
   menu items and the start question 20 s after start."""
   a = menu.addAction(T.t("app_akkus.gastakkus"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: oeffnen(alc))
   b = menu.addAction(T.t("c_gast_dialog.anlegen_menue"))
   b.setMenuRole(QtGui.QAction.NoRole)
   b.setShortcut(QtGui.QKeySequence("Ctrl+Shift+G"))

   def _neu():
      """Gastakku anlegen per Kurzbefehl, danach Etikett anbieten. / create via shortcut, then offer a label."""
      d = GastAnlegen(getattr(alc, "ui", None))
      if d.exec() and d.nummer:
         try:
            from . import etiketten_bauform_dialog
            etiketten_bauform_dialog.nach_anlegen(getattr(alc, "ui", None), d.nummer)
         except Exception:
            _plog.debug("einrichten._neu: Etikettangebot nach dem Anlegen", exc_info=True)
   b.triggered.connect(_neu)
   QtCore.QTimer.singleShot(20000, lambda: nachfrage_beim_start(alc))
   alc.gast_aktionen = (a, b)
   return a, b
