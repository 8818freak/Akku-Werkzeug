# -*- coding: utf-8 -*-
# Mac-App 0.8.9: Dialog „ChargeProfessional-Akkudatenbank importieren …“ – Datei wählen, Vorschau mit
# Doppelprüfung (Haken und Aktion je Zeile), Übernehmen. Die Kernlogik steckt in cp_akkudb (ohne Qt).
# Mac app 0.8.9: dialog "import ChargeProfessional battery database …" – choose a file, preview with duplicate
# check (tick and action per row), import. The core logic lives in cp_akkudb (no Qt).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import cp_akkudb as CP

# Mac-App 0.8.9: sichtbare Texte an einer Stelle (für eine spätere Übersetzung).
# visible texts in one place (for a later translation).
TEXTE = {
   "menue": T.KText("c_cp_akkudb_dialog.chargeprofessional_akkudatenbank_importi"),
   "titel": T.KText("c_cp_akkudb_dialog.chargeprofessional_akkudatenbank_importi_2"),
   "erklaerung": (T.KText("c_cp_akkudb_dialog.uebernimmt_akkudatenbank_elv_chargeprofe")),
   "datei": T.KText("c_cp_akkudb_dialog.datei"),
   "datei_leer": T.KText("c_cp_akkudb_dialog.keine_datei_gewaehlt"),
   "waehlen": T.KText("c_cp_akkudb_dialog.datei_waehlen"),
   "filter": T.KText("c_cp_akkudb_dialog.chargeprofessional_akkudatenbank_alc_all"),
   "spalten": ["", T.KText("c_cp_akkudb_dialog.platz"), T.KText("web.name"), T.KText("c_cp_akkudb_dialog.typ"), T.KText("detail.zellen"), T.KText("c_cp_akkudb_dialog.kapazitaet"), T.KText("c_cp_akkudb_dialog.laden"), T.KText("c_cp_akkudb_dialog.entladen"), T.KText("kachel0931.pause"), T.KText("c_cp_akkudb_dialog.ladefaktor"),
               T.KText("c_cp_akkudb_dialog.zustand"), T.KText("c_cp_akkudb_dialog.aktion"), T.KText("c_cp_akkudb_dialog.hinweise")],
   "leere_zeigen": T.KText("c_cp_akkudb_dialog.verwendete_plaetze_zeigen"),
   "alle": T.KText("c_cp_akkudb_dialog.alle_neuen_waehlen"),
   "keine": T.KText("c_cp_akkudb_dialog.keine_waehlen"),
   "uebernehmen": T.KText("knopf.uebernehmen"),
   "schliessen": T.KText("knopf.schliessen"),
   "zusammenfassung": T.KText("c_cp_akkudb_dialog.belegte_plaetze_neu_schon"),
   "fehler_titel": T.KText("c_cp_akkudb_dialog.datei_lesbar"),
   "nichts": T.KText("c_cp_akkudb_dialog.nichts_uebernehmen_gewaehlt"),
   "fertig_titel": T.KText("c_cp_akkudb_dialog.uebernommen"),
   "fertig": T.KText("c_cp_akkudb_dialog.akkutypen_akkus_angelegt_plaetze"),
   "fertig_akkus": T.KText("c_cp_akkudb_dialog.neue_akkunummern"),
   "fertig_sicherung": T.KText("c_cp_akkudb_dialog.sicherung_vorher"),
   "fertig_fehler": T.KText("c_cp_akkudb_dialog.fehler"),
   "aktivator": T.KText("c_cp_akkudb_dialog.aktivator"),
   "min": "%d min",
   "mah": "%s mAh",
   "ma": "%s mA",
}

_SP_HAKEN, _SP_AKTION = 0, 11


def _zahl(x):
   """Zahl ohne überflüssige Nachkommastellen, mit deutschem Komma. / number without needless decimals, with a
   German decimal comma."""
   t = ("%.1f" % x).rstrip("0").rstrip(".")
   return t.replace(".", ",")


class CPAkkuDBDialog(QtWidgets.QDialog):
   """Vorschau und Übernahme einer accu.alc / preview and import of an accu.alc."""

   def __init__(self, parent=None, pfad=None, stumm=False):
      super().__init__(parent)
      self.stumm = stumm            # Tests: keine Meldungsfenster / tests: no message boxes
      self.cpdb = None
      self.zeilen = []
      self.bericht = None
      self.meldung = ""
      self.setWindowTitle(TEXTE["titel"])
      self.resize(1100, 620)
      lay = QtWidgets.QVBoxLayout(self)
      erkl = QtWidgets.QLabel(TEXTE["erklaerung"]); erkl.setWordWrap(True)
      lay.addWidget(erkl)
      z = QtWidgets.QHBoxLayout()
      z.addWidget(QtWidgets.QLabel(TEXTE["datei"]))
      self.datei = QtWidgets.QLabel(TEXTE["datei_leer"]); self.datei.setStyleSheet("color: gray")
      self.datei.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
      z.addWidget(self.datei, 1)
      b = QtWidgets.QPushButton(TEXTE["waehlen"]); b.clicked.connect(self._waehlen)
      z.addWidget(b)
      lay.addLayout(z)
      self.tabelle = QtWidgets.QTableWidget(0, len(TEXTE["spalten"]))
      self.tabelle.setHorizontalHeaderLabels(TEXTE["spalten"])
      self.tabelle.verticalHeader().setVisible(False)
      self.tabelle.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tabelle.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tabelle.horizontalHeader().setStretchLastSection(True)
      self.tabelle.itemChanged.connect(self._haken)
      lay.addWidget(self.tabelle, 1)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True)
      lay.addWidget(self.info)
      unten = QtWidgets.QHBoxLayout()
      self.leere = QtWidgets.QCheckBox(TEXTE["leere_zeigen"]); self.leere.toggled.connect(self._fuellen)
      unten.addWidget(self.leere)
      b = QtWidgets.QPushButton(TEXTE["alle"]); b.clicked.connect(lambda: self._alle(True)); unten.addWidget(b)
      b = QtWidgets.QPushButton(TEXTE["keine"]); b.clicked.connect(lambda: self._alle(False)); unten.addWidget(b)
      unten.addStretch(1)
      self.knopf_ueb = QtWidgets.QPushButton(TEXTE["uebernehmen"]); self.knopf_ueb.clicked.connect(self.uebernehmen)
      self.knopf_ueb.setEnabled(False)
      unten.addWidget(self.knopf_ueb)
      b = QtWidgets.QPushButton(TEXTE["schliessen"]); b.clicked.connect(self.reject); unten.addWidget(b)
      lay.addLayout(unten)
      if pfad:
         self.laden(pfad)

   # ------------------------------------------------------------------ Meldungen / messages
   def _melden(self, titel, text, warnung=False):
      """Meldung merken und (außer im stummen Testbetrieb) als Hinweisfenster zeigen.
         Store the message and show it as a message box (except in silent test mode)."""
      self.meldung = text
      if self.stumm:
         return
      (QtWidgets.QMessageBox.warning if warnung else QtWidgets.QMessageBox.information)(self, titel, text)

   # ------------------------------------------------------------------ Datei / file
   def _waehlen(self):
      """Dateiauswahl öffnen (im Ordner der letzten Datei) und die gewählte Datei laden.
         Open the file chooser (in the folder of the last file) and load the chosen file."""
      start = os.path.dirname(self.cpdb.pfad) if self.cpdb and self.cpdb.pfad else os.path.expanduser("~")
      pfad, _ = QtWidgets.QFileDialog.getOpenFileName(self, TEXTE["waehlen"], start, TEXTE["filter"])
      if pfad:
         self.laden(pfad)

   def laden(self, pfad):
      """Datei lesen und Vorschau aufbauen; False bei Fehler / read file and build preview."""
      try:
         self.cpdb = CP.lesen(pfad)
         self.zeilen = CP.vorschau(self.cpdb)
      except CP.CPFehler as ex:
         self.cpdb, self.zeilen = None, []
         self.datei.setText(TEXTE["datei_leer"])
         self._fuellen()
         self.info.setText(str(ex))
         self._melden(TEXTE["fehler_titel"], str(ex), warnung=True)
         return False
      self.datei.setText(pfad)
      self._fuellen()
      return True

   # ------------------------------------------------------------------ Tabelle / table
   def _sichtbare(self):
      return [z for z in self.zeilen if self.leere.isChecked() or not z["eintrag"].leer]

   def _fuellen(self, *a):
      t = self.tabelle
      t.blockSignals(True)          # Aufbau löst keine Haken-Änderungen aus / building fires no tick changes
      t.setRowCount(0)
      sichtbar = self._sichtbare()
      t.setRowCount(len(sichtbar))
      for i, z in enumerate(sichtbar):
         e = z["eintrag"]
         haken = QtWidgets.QTableWidgetItem()
         if z["waehlbar"]:
            haken.setFlags(QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsEnabled)
            haken.setCheckState(QtCore.Qt.Checked if z["aktion"] != CP.AKTION_NICHTS else QtCore.Qt.Unchecked)
         else:
            haken.setFlags(QtCore.Qt.NoItemFlags)
         haken.setData(QtCore.Qt.UserRole, self.zeilen.index(z))
         t.setItem(i, _SP_HAKEN, haken)
         if e.leer:
            werte = [str(e.platz), "", CP.TEXTE["leer"], "", "", "", "", "", ""]
         else:
            faktor = e.ladefaktor_text + (TEXTE["aktivator"] if e.aktivator else "")
            werte = [str(e.platz), e.name, e.typname, str(e.zellen), TEXTE["mah"] % _zahl(e.kap_mah),
                     TEXTE["ma"] % _zahl(e.lad_ma), TEXTE["ma"] % _zahl(e.entl_ma), TEXTE["min"] % e.pause_min, faktor]
         werte.append(z["status_text"])
         for s, w in enumerate(werte, start=1):
            it = QtWidgets.QTableWidgetItem(w)
            if s in (1, 4, 5, 6, 7, 8):
               it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            if not z["waehlbar"] or z["status"] in (CP.ST_VORHANDEN, CP.ST_DOPPELT):
               it.setForeground(QtGui.QBrush(QtGui.QColor("gray")))
            t.setItem(i, s, it)
         kombi = QtWidgets.QComboBox()
         for k, text in CP.AKTIONEN:
            kombi.addItem(text, k)
         kombi.setCurrentIndex(kombi.findData(z["aktion"]))
         kombi.setEnabled(z["waehlbar"])
         kombi.currentIndexChanged.connect(lambda _i, zz=z, kk=kombi, hh=haken: self._aktion(zz, kk, hh))
         t.setCellWidget(i, _SP_AKTION, kombi)
         hinw = QtWidgets.QTableWidgetItem("; ".join(z["hinweise"]))
         hinw.setToolTip("\n".join(z["hinweise"]))
         t.setItem(i, _SP_AKTION + 1, hinw)
      t.resizeColumnsToContents()
      t.blockSignals(False)
      belegt = [z for z in self.zeilen if not z["eintrag"].leer]
      neu = sum(1 for z in belegt if z["status"] in (CP.ST_NEU, CP.ST_UMBENANNT))
      vorh = sum(1 for z in belegt if z["status"] in (CP.ST_VORHANDEN, CP.ST_DOPPELT))
      ung = sum(1 for z in belegt if z["status"] == CP.ST_UNGUELTIG)
      text = TEXTE["zusammenfassung"] % (len(belegt), neu, vorh, ung) if self.cpdb else ""
      if self.cpdb and self.cpdb.hinweise:
         text += " " + " ".join(self.cpdb.hinweise)
      self.info.setText(text)
      self.knopf_ueb.setEnabled(any(z["waehlbar"] for z in self.zeilen))

   def _aktion(self, z, kombi, haken):
      """Aktion einer Zeile geändert: Haken passend setzen (Signale dabei sperren, sonst Rückkopplung).
         Row action changed: set the tick to match (signals blocked, otherwise a feedback loop)."""
      z["aktion"] = kombi.currentData()
      self.tabelle.blockSignals(True)
      haken.setCheckState(QtCore.Qt.Unchecked if z["aktion"] == CP.AKTION_NICHTS else QtCore.Qt.Checked)
      self.tabelle.blockSignals(False)

   def _haken(self, it):
      """Haken geändert: Aktion der Zeile anpassen (an = mindestens Akkutyp anlegen, aus = nichts).
         Tick changed: adjust the row action (on = at least create the battery type, off = nothing)."""
      if it.column() != _SP_HAKEN or not it.flags() & QtCore.Qt.ItemIsUserCheckable:
         return
      z = self.zeilen[it.data(QtCore.Qt.UserRole)]
      kombi = self.tabelle.cellWidget(it.row(), _SP_AKTION)
      if it.checkState() == QtCore.Qt.Checked:
         if z["aktion"] == CP.AKTION_NICHTS:
            z["aktion"] = CP.AKTION_TYP
      else:
         z["aktion"] = CP.AKTION_NICHTS
      if kombi is not None:
         kombi.blockSignals(True); kombi.setCurrentIndex(kombi.findData(z["aktion"])); kombi.blockSignals(False)

   def _alle(self, an):
      """„Alle neuen wählen“ / „Keine wählen“: nur neue bzw. umbenannte Zeilen werden angehakt.
         "Select all new" / "select none": only new or renamed rows get ticked."""
      for z in self.zeilen:
         if z["waehlbar"]:
            if an and z["status"] in (CP.ST_NEU, CP.ST_UMBENANNT):
               z["aktion"] = z["aktion"] if z["aktion"] != CP.AKTION_NICHTS else CP.AKTION_TYP
            elif not an:
               z["aktion"] = CP.AKTION_NICHTS
      self._fuellen()

   # ------------------------------------------------------------------ Übernehmen / import
   def uebernehmen(self, *a, sichern=True):
      """Gewählte Zeilen übernehmen; liefert den Bericht (oder None) / import the chosen rows."""
      if not any(z["aktion"] != CP.AKTION_NICHTS for z in self.zeilen):
         self._melden(TEXTE["titel"], TEXTE["nichts"])
         return None
      self.bericht = b = CP.uebernehmen(self.zeilen, sichern=sichern)
      teile = [TEXTE["fertig"] % (len(b["typen"]), len(b["akkus"]), b["uebersprungen"])]
      if b["akkus"]:
         teile.append(TEXTE["fertig_akkus"] % ", ".join(b["akkus"]))
      if b["sicherung"]:
         teile.append(TEXTE["fertig_sicherung"] % b["sicherung"])
      if b["fehler"]:
         teile.append(TEXTE["fertig_fehler"] + "\n" + "\n".join(b["fehler"]))
      try:
         from . import sicherung
         sicherung.ansichten_neu_laden()
      except Exception:
         _plog.debug("CPAkkuDBDialog.uebernehmen: Ansichten neu laden (GUI)", exc_info=True)
      # Vorschau neu aufbauen (Übernommenes erscheint jetzt als „vorhanden“) / rebuild preview
      if self.cpdb:
         self.zeilen = CP.vorschau(self.cpdb)
         self._fuellen()
      self._melden(TEXTE["fertig_titel"], "\n\n".join(teile), warnung=bool(b["fehler"]))
      return b


def dialog(parent=None, pfad=None):
   """Dialog zeigen (nicht modal, einmal je Art) / show the dialog (non-modal, once per kind)."""
   from . import fenster
   return fenster.zeigen("cp_akkudb", lambda: CPAkkuDBDialog(parent, pfad))


def einrichten(alc, menu):
   """Legt den Menüpunkt im Akkus-Menü an. / creates the menu item in the batteries menu."""
   a = menu.addAction(TEXTE["menue"])
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: dialog(alc.ui))
   alc.cp_akkudb_aktion = a
   return a
