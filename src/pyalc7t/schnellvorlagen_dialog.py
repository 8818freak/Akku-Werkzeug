# -*- coding: utf-8 -*-
"""
schnellvorlagen_dialog.py – Mac-App 0.9.2: Auswahlfenster „Akkutyp schnell anlegen“ (Daten: schnellvorlagen.py).
schnellvorlagen_dialog.py – Mac app 0.9.2: picker window "create battery type quickly" (data: schnellvorlagen.py).

Lizenz / licence: GPL v2 oder später / GPL v2 or later.

DE: Suche (alle Wörter), Gruppe und Chemie filtern die Liste; gesperrte Vorlagen sind grau und lassen sich nicht
    übernehmen. „Ins Formular übernehmen“ füllt nur das Akkutyp-Formular vor – gespeichert wird dort.
EN: search (all words), group and chemistry filter the list; locked templates are grey and cannot be taken.
    "Fill in the form" only prefills the battery type form – saving happens there.
"""
try:
   from PySide6 import QtCore, QtWidgets
except ImportError:                     # ohne Qt (Dienst) / without Qt (service)
   from .qtersatz import QtCore, QtWidgets

from . import schnellvorlagen as SV
from . import texte as T


class SchnellvorlagenDialog(QtWidgets.QDialog):
   """Liste der Vorlagen mit Suche, Gruppen- und Chemiefilter; self.gewaehlt = gewählter Eintrag (dict) oder None.
   list of templates with search, group and chemistry filter; self.gewaehlt = chosen entry (dict) or None."""

   def __init__(self, parent=None, treiber=None):
      """Baut das Fenster; treiber = Treiberschlüssel der bekannten Geräte (für die Sperren).
      builds the window; treiber = driver keys of the known devices (for the locks)."""
      super().__init__(parent)
      self.setWindowTitle(T.t("schnellvorlage.titel"))
      self.resize(760, 560)
      self.gewaehlt = None
      self.eintraege = SV.liste(None, treiber)
      lay = QtWidgets.QVBoxLayout(self)
      zeile = QtWidgets.QHBoxLayout()
      self.suche = QtWidgets.QLineEdit(); self.suche.setPlaceholderText(T.t("schnellvorlage.suchen"))
      self.suche.setClearButtonEnabled(True)
      self.gruppe = QtWidgets.QComboBox(); self.gruppe.addItem(T.t("schnellvorlage.alle_gruppen"), "")
      for g, text in SV.gruppen():
         self.gruppe.addItem(text, g)
      self.familie = QtWidgets.QComboBox(); self.familie.addItem(T.t("schnellvorlage.alle_familien"), "")
      for f in SV.FAMILIEN:
         self.familie.addItem(T.t("schnellvorlage.f_" + f), f)
      zeile.addWidget(self.suche, 2); zeile.addWidget(self.gruppe, 1); zeile.addWidget(self.familie, 1)
      lay.addLayout(zeile)
      self.liste = QtWidgets.QListWidget()
      lay.addWidget(self.liste, 1)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True)
      lay.addWidget(self.info)
      kn = QtWidgets.QDialogButtonBox()
      self.ok = kn.addButton(T.t("schnellvorlage.uebernehmen"), QtWidgets.QDialogButtonBox.AcceptRole)
      kn.addButton(QtWidgets.QDialogButtonBox.Cancel)
      kn.accepted.connect(self._uebernehmen); kn.rejected.connect(self.reject)
      lay.addWidget(kn)
      self.suche.textChanged.connect(self.filtern)
      self.gruppe.currentIndexChanged.connect(self.filtern)
      self.familie.currentIndexChanged.connect(self.filtern)
      self.liste.currentRowChanged.connect(self._zeigen)
      self.liste.itemDoubleClicked.connect(lambda *_: self._uebernehmen())
      self.filtern()

   def filtern(self, *a):
      """Liste nach Suche, Gruppe und Chemie neu füllen (mit Gruppenkopf). / refill by search, group, chemistry."""
      self.sichtbar = SV.filtern(self.eintraege, self.suche.text(), self.gruppe.currentData() or "",
                                 self.familie.currentData() or "")
      self.liste.blockSignals(True)
      self.liste.clear()
      self.zeilen = []
      alt = None
      for e in self.sichtbar:
         if e["gruppe"] != alt:
            kopf = QtWidgets.QListWidgetItem(e["gruppe_text"])
            f = kopf.font(); f.setBold(True); kopf.setFont(f); kopf.setFlags(QtCore.Qt.NoItemFlags)
            self.liste.addItem(kopf); self.zeilen.append(None); alt = e["gruppe"]
         it = QtWidgets.QListWidgetItem("   " + e["name"] + ((" – " + T.t("schnellvorlage.gesperrt")) if e["gesperrt"] else ""))
         if e["gesperrt"]:
            it.setForeground(QtCore.Qt.gray)
         self.liste.addItem(it); self.zeilen.append(e)
      self.liste.blockSignals(False)
      self.info.setText(T.t("schnellvorlage.treffer", anzahl=len(self.sichtbar)) + " · " +
                        T.t("schnellvorlage.hinweis_allgemein"))
      self.ok.setEnabled(False)

   def aktueller(self):
      """Eintrag der gewählten Zeile oder None. / entry of the selected row or None."""
      r = self.liste.currentRow()
      return self.zeilen[r] if 0 <= r < len(self.zeilen) else None

   def _zeigen(self, *a):
      """Werte, Hinweise und ggf. den Sperrgrund der gewählten Vorlage zeigen. / show values, notes and lock reason."""
      e = self.aktueller()
      if not e:
         self.ok.setEnabled(False); return
      z = lambda x: ("%g" % x).replace(".", T._sprachwert(None, "dezimal", "."))
      teile = [T.t("schnellvorlage.werte", akkutyp=e["chemie_text"], zellen=e["zellen"], spannung=z(e["u_nenn_v"]),
                   kapazitaet=SV.kapazitaet_text(int(round(e["cnenn"] * 1000))), laden=z(e["ilad"]),
                   entladen=z(e["ientl"]))]
      if e["gesperrt"]:
         teile.append("<b>%s</b>" % e["sperrgrund"])
      teile += e["hinweise"]
      self.info.setText("<br>".join(teile))
      self.ok.setEnabled(not e["gesperrt"])

   def _uebernehmen(self):
      """Nur eine nicht gesperrte Vorlage übernehmen. / take only a template that is not locked."""
      e = self.aktueller()
      if e and not e["gesperrt"]:
         self.gewaehlt = e
         self.accept()


def in_formular(dlg, e):
   """Werte einer Vorlage ins Akkutyp-Formular (akkudb.VorlagenDialog) eintragen – nicht speichern.
   put the values of a template into the battery type form – without saving."""
   w = SV.formular(e)
   dlg.neu()
   dlg.name.setText(w["name"])
   i = dlg.typ.findData(w["akkutyp"])
   if i >= 0:
      dlg.typ.setCurrentIndex(i)
   dlg.zellen.setValue(int(w["zellen"]))
   dlg.cnenn.setValue(float(w["cnenn"]))
   dlg.ilad.setValue(float(w["ilad"]))
   dlg.ientl.setValue(float(w["ientl"]))
   dlg.bauform.setCurrentText(w["bauform"])
   dlg.chemie.setCurrentText(w["chemie"])
   dlg.lsd.setChecked(bool(w["lsd"]))
   if hasattr(dlg, "flachkopf"):                  # Mac-App 0.9.3: Flachkopf-Variante / flat-top variant
      dlg.flachkopf.setChecked(bool(w.get("flachkopf")))
   dlg.notiz.setPlainText(w["notiz"])
   i = dlg.profil.findData(w["profil"])           # feste, vorsichtige Werte / fixed, cautious values
   if i >= 0:
      dlg.profil.setCurrentIndex(i)
   return w
