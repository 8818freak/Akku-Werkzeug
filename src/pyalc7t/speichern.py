# -*- coding: utf-8 -*-
# Mac-App 0.8.8: gemeinsamer Speichern-Dialog mit zwei Knöpfen – „Speichern“ (Standard, Return) und „Speichern und
# öffnen“ (Ziffernblock-Enter bzw. ⌘/Strg+Return). Ab Werk wird nichts mehr automatisch geöffnet (Mathias'
# Wunsch: PDFs ploppten nach dem Erzeugen ungefragt auf).
# Mac app 0.8.8: shared save dialog with two buttons – "Speichern" (default, Return) and "Speichern und öffnen"
# (keypad Enter or Cmd/Ctrl+Return). Nothing opens automatically any more.
#
# Der Dialog ist der Qt-eigene (nicht der systemeigene), weil sich nur dort ein zweiter Knopf ergänzen läßt.
# The dialog is Qt's own (not the native one) because only there a second button can be added.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os

from PySide6 import QtCore, QtGui, QtWidgets
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

KNOPF_SPEICHERN = T.KText("knopf.speichern")
KNOPF_OEFFNEN = T.KText("c_speichern.speichern_oeffnen_knopf")
TASTE_TEXT = T.KText("c_speichern.taste_text") % ("⌘" if QtCore.QSysInfo.productType() == "macos" else
                                                 T.t("c_speichern.strg", "de"))


def _taste_text():
   """Mac-App 0.9.3.1: Tastenhinweis in der Desktop-Sprache. / key hint in the desktop language."""
   return T.t("c_speichern.taste_text") % ("⌘" if QtCore.QSysInfo.productType() == "macos" else T.t("c_speichern.strg"))


def dialog(parent, titel, vorschlag, filter_="", endung=""):
   """Baut den Dialog (ohne ihn zu zeigen) und liefert (dlg, zustand); zustand["oeffnen"] wird True, wenn
   „Speichern und öffnen“ gewählt wurde. Für Tests getrennt. / builds the dialog; for tests."""
   dlg = QtWidgets.QFileDialog(parent, titel, os.path.dirname(vorschlag) or "", filter_)
   # Mac-App 0.9.3 (siebter Windows-Test): Titel und Filter über die Setter, damit die englische Oberfläche sie
   # übersetzt (der Konstruktor geht an der Übersetzung vorbei).
   # 0.9.3 (seventh Windows test): title and filter via the setters so the English UI translates them (the
   # constructor bypasses the translation).
   dlg.setWindowTitle(titel)
   if filter_:
      dlg.setNameFilter(filter_)
   dlg.setOption(QtWidgets.QFileDialog.DontUseNativeDialog, True)
   dlg.setAcceptMode(QtWidgets.QFileDialog.AcceptSave)
   dlg.setFileMode(QtWidgets.QFileDialog.AnyFile)
   dlg.setLabelText(QtWidgets.QFileDialog.Accept, KNOPF_SPEICHERN)
   dlg.setLabelText(QtWidgets.QFileDialog.Reject, T.t("knopf.abbrechen"))
   if endung:
      dlg.setDefaultSuffix(endung.lstrip("."))
   dlg.selectFile(os.path.basename(vorschlag))
   zustand = {"oeffnen": False}
   box = dlg.findChild(QtWidgets.QDialogButtonBox)
   knopf = QtWidgets.QPushButton(KNOPF_OEFFNEN)
   knopf.setAutoDefault(False)
   knopf.setToolTip(T.t("c_speichern.oeffnen_tip") % _taste_text())
   if box is not None:
      box.addButton(knopf, QtWidgets.QDialogButtonBox.ActionRole)
      s = box.button(QtWidgets.QDialogButtonBox.Save) or box.button(QtWidgets.QDialogButtonBox.Open)
      if s is not None:
         s.setToolTip(T.t("c_speichern.speichern_tip") % (T.t("c_speichern.speichern_oeffnen_knopf"), _taste_text()))

   def und_oeffnen():
      """Merkt „öffnen“ vor und speichert wie der normale Knopf. / marks "open" and saves like the normal button."""
      zustand["oeffnen"] = True
      dlg.accept()                       # prüft Namen/Überschreiben wie „Speichern“ / validates like "save"
      if dlg.result() != QtWidgets.QDialog.Accepted:
         zustand["oeffnen"] = False      # z. B. Überschreiben abgelehnt / e.g. overwrite declined

   knopf.clicked.connect(und_oeffnen)
   for taste in (QtGui.QKeySequence(QtCore.Qt.KeypadModifier | QtCore.Qt.Key_Enter),
                 QtGui.QKeySequence(QtCore.Qt.ControlModifier | QtCore.Qt.Key_Return)):
      k = QtGui.QShortcut(taste, dlg)
      k.setContext(QtCore.Qt.WindowShortcut)
      k.activated.connect(und_oeffnen)
   dlg._und_oeffnen = und_oeffnen        # für Tests / for tests
   dlg._knopf_oeffnen = knopf
   return dlg, zustand


def speichern_unter(parent, titel, vorschlag, filter_="", endung=""):
   """Speichern-Dialog mit zwei Knöpfen. Liefert (pfad, oeffnen); pfad "" bei Abbruch. Die Endung wird ergänzt.
   save dialog with two buttons; returns (path, open?); "" on cancel."""
   dlg, zustand = dialog(parent, titel, vorschlag, filter_, endung)
   if dlg.exec() != QtWidgets.QDialog.Accepted or not dlg.selectedFiles():
      return "", False
   pfad = dlg.selectedFiles()[0]
   if endung and not pfad.lower().endswith("." + endung.lower().lstrip(".")):
      pfad += "." + endung.lstrip(".")
   return pfad, bool(zustand["oeffnen"])


def oeffnen_falls(pfad, oeffnen):
   """Öffnet die Datei nur, wenn „Speichern und öffnen“ gewählt wurde. / opens only when asked."""
   if not oeffnen or not pfad:
      return False
   try:
      from . import plattform
      plattform.oeffnen(pfad)
      return True
   except Exception:
      return False
