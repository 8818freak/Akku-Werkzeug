# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Oberfläche der Etiketten-Einstellungen – Tabelle je Bauform („Anpassen …“, mit Vorschau in echter
# Größe; was nicht paßt, erscheint grau), Rollen je Drucker (auch mehrere gleiche Drucker, Drucker mit zwei Rollen),
# Wechselfrage „Bitte Rolle X in Drucker Y einlegen“ und Vorschaubild mit grau markierten Feldern.
# 0.9.4: UI of the label settings – table per cell size ("customise …", real-size preview; what does not fit is shown
# grey), rolls per printer (also several identical printers, printers with two rolls), the roll change question and
# the preview image with greyed fields.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import copy
import logging as _logging

from PySide6 import QtCore, QtGui, QtWidgets

from . import etiketten_bauform as EB
from . import etiketten_einstellung as ES
from . import etiketten_verteilen as EV
from . import texte as T

_plog = _logging.getLogger(__name__)
BEISPIEL_NR = "123"


def beispieldaten():
   """Beispieldaten für die Vorschau ohne Akku (Programmsprache). / sample data for the preview without a battery."""
   return dict(name=EB._wort("Beispiel-Akku"), cnenn=2.0, gemessen=1.92, gemessen_am="12/26", kaufdatum="03/2024",
               typ="NiMH LSD")


def mm_pixel(widget=None):
   """Logische Bildschirmpunkte je mm für eine Vorschau in echter Größe (Rückfall 96 dpi).
   logical screen pixels per mm for a real-size preview (fallback 96 dpi)."""
   try:
      scr = (widget.screen() if widget is not None else None) or QtGui.QGuiApplication.primaryScreen()
      dpi = scr.physicalDotsPerInch() / max(1.0, scr.devicePixelRatio())
      if 50 <= dpi <= 400:
         return dpi / 25.4
   except Exception:
      _plog.debug("mm_pixel", exc_info=True)
   return 96.0 / 25.4


def vorschau_bild(nummer, cfg, daten=None, k=300 / 25.4, dpr=1.0):
   """Etikett als QImage (k Pixel je mm, gezeichnet von etiketten_bauform.bild) und darunter grau die Felder, die nicht
   passen (statt still wegzufallen). Liefert (QImage, lay, status).
   label as QImage (drawn by etiketten_bauform.bild) plus the fields that do not fit in grey below it."""
   cfg = dict(EB.STANDARD, **(cfg or {}))
   etikett, lay = EB.bild(nummer, cfg, dpi=k * dpr * 25.4, daten=daten, rahmen=True)
   status = EB.felder_status(nummer, cfg, daten)
   namen = dict(EB.FELDER)
   weg = [T.uebersetzen(namen.get(f, f)) for f, w in status.items() if w == "weg" and f != "code"]
   if status.get("code") == "weg":
      weg.insert(0, T.t("e094.code"))
   if not weg:
      etikett.setDevicePixelRatio(dpr)
      return etikett, lay, status
   kk = k * dpr
   bw, bh = etikett.width(), etikett.height()
   zeile = int(max(12 * dpr, 2.6 * kk))
   text = T.t("e094.passt_nicht", felder=", ".join(weg))
   f = QtGui.QFont("Helvetica"); f.setPixelSize(max(9, int(zeile * 0.7))); f.setStrikeOut(True)
   tb = int(QtGui.QFontMetricsF(f).horizontalAdvance(text)) + 4
   img = QtGui.QImage(max(bw, tb), bh + zeile, QtGui.QImage.Format_ARGB32)
   img.fill(QtGui.QColor(0, 0, 0, 0))
   p = QtGui.QPainter(img)
   p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
   p.drawImage(0, 0, etikett)
   p.setFont(f); p.setPen(QtGui.QColor(140, 140, 140))
   p.drawText(QtCore.QRectF(0, bh, max(bw, tb), zeile), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
   p.end()
   img.setDevicePixelRatio(dpr)
   return img, lay, status


def wechsel_fragen(parent, q):
   """„Bitte Rolle X in Drucker Y einlegen (vermutlich eingelegt: Z)“ – [Gewechselt] [Ignorieren] [Abbrechen].
   Liefert "gewechselt" | "ignorieren" | "abbrechen". / the roll change question; returns the decision."""
   box = QtWidgets.QMessageBox(parent)
   box.setIcon(QtWidgets.QMessageBox.Question)
   box.setWindowTitle(T.t("e094.frage_titel"))
   box.setText(q["text"])
   box.setInformativeText(T.t("e094.frage_akkus", akkus=", ".join(q.get("akkus") or [])) + "\n"
                          + T.t("e094.frage_erklaerung"))
   gew = box.addButton(T.t("e094.knopf_gewechselt"), QtWidgets.QMessageBox.AcceptRole)
   ign = box.addButton(T.t("e094.knopf_ignorieren"), QtWidgets.QMessageBox.ActionRole)
   box.addButton(T.t("e094.knopf_abbrechen"), QtWidgets.QMessageBox.RejectRole)
   box.setDefaultButton(gew)
   box.exec()
   k = box.clickedButton()
   return "gewechselt" if k is gew else ("ignorieren" if k is ign else "abbrechen")


def _medien_combo(wahl, leer=None, nur=None):
   """Auswahl der Etiketten (ohne reine PPD-Seiten); leer = (Text, "") am Anfang. / label choice."""
   c = QtWidgets.QComboBox()
   if leer is not None:
      c.addItem(leer, "")
   for k, m in EB.MEDIEN.items():
      if k.startswith("ppd:") or (nur and k not in nur and k != wahl):
         continue
      c.addItem(T.uebersetzen(m["name"]), k)
   c.setCurrentIndex(max(0, c.findData(wahl or "")))
   return c


class DruckerRollen(QtWidgets.QTableWidget):
   """Tabelle „Drucker und eingelegte Rollen“: je eingerichtetem Drucker Rolle 1 (leer = CUPS-Vorgabe) und Rolle 2
   (Drucker mit zwei Rollen). Mehrere gleiche Drucker = mehrere Zeilen. / table "printers and loaded rolls"."""

   def __init__(self, d, parent=None):
      """Baut die Tabelle: eingerichtete und gemerkte Drucker, je Zeile Auswahl für Rolle 1 und 2.
      builds the table: set-up and remembered printers, one row each with a choice for roll 1 and 2."""
      super().__init__(0, 3, parent)
      self.setHorizontalHeaderLabels([T.t("e094.sp_drucker"), T.t("e094.sp_rolle1"), T.t("e094.sp_rolle2")])
      self.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
      self.horizontalHeader().setStretchLastSection(True)
      self.verticalHeader().setVisible(False)
      try:
         from . import drucken
         liste = drucken.drucker_liste()
      except Exception:
         _plog.debug("DruckerRollen: Druckerliste", exc_info=True)
         liste = []
      namen = [x["name"] for x in liste] + [n for n in d["drucker"] if n not in [x["name"] for x in liste]]
      infos = {x["name"]: x for x in liste}
      for name in namen:
         r = self.rowCount(); self.insertRow(r)
         it = QtWidgets.QTableWidgetItem(name); it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
         if name not in infos:
            it.setForeground(QtGui.QColor("gray")); it.setToolTip(T.t("e094.nicht_eingerichtet"))
         self.setItem(r, 0, it)
         rollen = (d["drucker"].get(name) or {}).get("rollen") or []
         try:
            from . import drucken
            cups = drucken.medium_geladen(infos.get(name) or {"name": name}) if name in infos else None
         except Exception:
            cups = None
         leer1 = T.t("e094.cups_vorgabe", medium=EV.medium_name(cups))
         self.setCellWidget(r, 1, _medien_combo(rollen[0] if rollen else "", leer1))
         self.setCellWidget(r, 2, _medien_combo(rollen[1] if len(rollen) > 1 else "", T.t("e094.keine_zweite")))
      self.setMinimumHeight(90)

   def uebernehmen(self, d):
      """Rollen aus der Tabelle in die Einstellung d schreiben. / write the rolls into the setting d."""
      for r in range(self.rowCount()):
         name = self.item(r, 0).text()
         rollen = [self.cellWidget(r, c).currentData() for c in (1, 2)]
         alt = (d["drucker"].get(name) or {}).get("faecher") or []
         ES.drucker_setzen(d, name, [x for x in rollen if x], alt)
      return d


class RollenDialog(QtWidgets.QDialog):
   """Mac-App 0.9.4: „Rollen …“ aus dem Druckdialog – eingelegte Rollen kurz ändern. / change loaded rolls quickly."""

   def __init__(self, parent=None):
      """Baut den Dialog mit der Rollentabelle und OK/Abbrechen.
      builds the dialog with the rolls table and OK/Cancel."""
      super().__init__(parent)
      self.setWindowTitle(T.t("e094.drucker_rollen"))
      self.d = ES.laden()
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("e094.rollen_erklaerung")); t.setWordWrap(True); lay.addWidget(t)
      self.tabelle = DruckerRollen(self.d, self); lay.addWidget(self.tabelle, 1)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject); lay.addWidget(bb)
      self.resize(620, 260)

   def speichern(self):
      ES.speichern(self.tabelle.uebernehmen(ES.laden()))
      self.accept()


class TabelleDialog(QtWidgets.QDialog):
   """Mac-App 0.9.4: „Anpassen …“ – je Bauform Etikett, Anbringung, Felder (Häkchen + Reihenfolge) und Code ja/nein,
   mit Vorschau in echter Größe; Felder, die nicht passen, erscheinen grau. Mit d (Einstellung des Aufrufers) wird
   nur d geändert, ohne d speichert der Dialog selbst.
   0.9.4: "customise …" – per cell size label, attachment, fields (ticks + order) and code yes/no, with a real-size
   preview; fields that do not fit are grey. With d only d is changed, without d the dialog stores itself."""

   SPALTEN = ("sp_bauform", "sp_etikett", "sp_anbringung", "sp_code", "sp_felder", "sp_gedruckt")

   def __init__(self, parent=None, d=None, bauform=None):
      """Baut Tabelle je Bauform, Feldliste mit Reihenfolge und Vorschau; lädt die Einstellung.
      builds the table per cell size, the field list with order and the preview; loads the settings."""
      super().__init__(parent)
      self.setObjectName("etiketten_tabelle")
      self.setWindowTitle(T.t("e094.je_bauform"))
      self.selbst = d is None
      self.d = ES.laden() if d is None else d
      self._laden = True
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("e094.tabelle_erklaerung")); t.setWordWrap(True); lay.addWidget(t)
      self.tab = QtWidgets.QTableWidget(len(EB.BAUFORMEN), len(self.SPALTEN))
      self.tab.setHorizontalHeaderLabels([T.t("e094." + s) for s in self.SPALTEN])
      self.tab.verticalHeader().setVisible(False)
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.bauformen = list(EB.BAUFORMEN)
      for r, bf in enumerate(self.bauformen):
         self._zeile(r, bf)
      self.tab.resizeColumnsToContents()
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.currentCellChanged.connect(lambda *_: self._gewaehlt())
      lay.addWidget(self.tab, 2)
      unten = QtWidgets.QHBoxLayout()
      fb = QtWidgets.QVBoxLayout()
      fb.addWidget(QtWidgets.QLabel(T.t("e094.felder_reihenfolge")))
      self.felder = QtWidgets.QListWidget()
      self.felder.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
      self.felder.itemChanged.connect(lambda *_: self._felder_geaendert())
      self.felder.model().rowsMoved.connect(lambda *_: self._felder_geaendert())
      fb.addWidget(self.felder, 1)
      kn = QtWidgets.QHBoxLayout()
      for txt, schritt in ((T.t("e094.hoch"), -1), (T.t("e094.runter"), 1)):
         b = QtWidgets.QPushButton(txt); b.clicked.connect(lambda *_, s=schritt: self._schieben(s)); kn.addWidget(b)
      self.vorgabe = QtWidgets.QPushButton(T.t("e094.vorgabe_knopf")); self.vorgabe.clicked.connect(self._vorgabe)
      kn.addWidget(self.vorgabe)
      fb.addLayout(kn)
      unten.addLayout(fb, 1)
      vb = QtWidgets.QVBoxLayout()
      vb.addWidget(QtWidgets.QLabel(T.t("e094.vorschau_echt")))
      self.bild = QtWidgets.QLabel(); self.bild.setAlignment(QtCore.Qt.AlignCenter); self.bild.setMinimumSize(260, 160)
      self.bild.setStyleSheet("background: #ddd")
      vb.addWidget(self.bild, 1)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True); self.info.setStyleSheet("color: gray")
      vb.addWidget(self.info)
      unten.addLayout(vb, 2)
      lay.addLayout(unten, 2)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject); lay.addWidget(bb)
      self.resize(900, 720)
      self._laden = False
      r = self.bauformen.index(bauform) if bauform in self.bauformen else 0
      self.tab.selectRow(r); self.tab.setCurrentCell(r, 0)
      self._gewaehlt()

   # ------------------------------------------------------------------ Tabelle / table
   def _zeile(self, r, bf):
      """Eine Tabellenzeile (Bauform) aus der Einstellung aufbauen. / build one table row from the setting."""
      e = ES.eintrag(bf, self.d)
      it = QtWidgets.QTableWidgetItem(T.uebersetzen(EB.BAUFORMEN[bf]["name"]))
      it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable); it.setData(QtCore.Qt.UserRole, bf)
      self.tab.setItem(r, 0, it)
      m = _medien_combo(e["medium"])
      m.currentIndexChanged.connect(lambda *_, b=bf: self._wert(b, "medium"))
      self.tab.setCellWidget(r, 1, m)
      a = QtWidgets.QComboBox()
      namen = dict(EB.ARTEN)
      for k in EB.arten(bf):
         a.addItem(T.uebersetzen(namen[k]), k)
      a.setCurrentIndex(max(0, a.findData(e["art"])))
      a.currentIndexChanged.connect(lambda *_, b=bf: self._wert(b, "art"))
      self.tab.setCellWidget(r, 2, a)
      c = QtWidgets.QCheckBox(); c.setChecked(e["code"] != "kein")
      c.toggled.connect(lambda *_, b=bf: self._wert(b, "code"))
      w = QtWidgets.QWidget(); hl = QtWidgets.QHBoxLayout(w); hl.setContentsMargins(6, 0, 0, 0); hl.addWidget(c)
      self.tab.setCellWidget(r, 3, w)
      self._texte(r, bf)

   def _haken(self, r):
      return self.tab.cellWidget(r, 3).findChild(QtWidgets.QCheckBox)

   def _cfg(self, bf):
      """Etiketten-Einstellung, mit der diese Bauform gedruckt wird (gewünschte Rolle, sonst Tabelle).
      the label setting this cell size prints with (wanted roll, else the table)."""
      m = ES.soll(bf, self.d)[0] or ES.eintrag(bf, self.d)["medium"]
      return ES.cfg_fuer(bf, m, self.d)

   def _texte(self, r, bf):
      """Spalten „Felder“ (grau = paßt nicht) und „gedruckt auf“ auffrischen. / refresh the text columns."""
      cfg = self._cfg(bf)
      st = EB.felder_status(BEISPIEL_NR, cfg, beispieldaten())
      namen = dict(EB.FELDER)
      teile = []
      for f in cfg["felder"]:
         n = T.uebersetzen(namen.get(f, f))
         teile.append(n if st.get(f) != "weg" else "(" + n + ")")
      it = QtWidgets.QTableWidgetItem(", ".join(teile))
      it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
      if any(v == "weg" for v in st.values()):
         it.setForeground(QtGui.QColor("gray")); it.setToolTip(T.t("e094.grau_erklaerung"))
      self.tab.setItem(r, 4, it)
      g = QtWidgets.QTableWidgetItem(EV.medium_name(cfg["medium"]))
      g.setFlags(g.flags() & ~QtCore.Qt.ItemIsEditable)
      self.tab.setItem(r, 5, g)

   def _bf(self):
      r = max(0, self.tab.currentRow())
      return r, self.bauformen[r]

   def _wert(self, bf, schluessel):
      """Geänderte Zelle in die Einstellung übernehmen. / apply a changed cell to the setting."""
      if self._laden:
         return
      r = self.bauformen.index(bf)
      if schluessel == "medium":
         ES.eintrag_setzen(self.d, bf, medium=self.tab.cellWidget(r, 1).currentData())
      elif schluessel == "art":
         ES.eintrag_setzen(self.d, bf, art=self.tab.cellWidget(r, 2).currentData())
      else:
         alt = ES.eintrag(bf, self.d)["code"]
         ES.eintrag_setzen(self.d, bf, code=("auto" if alt == "kein" else alt) if self._haken(r).isChecked() else "kein")
      self._texte(r, bf)
      if r == self.tab.currentRow():
         self._gewaehlt()

   # ------------------------------------------------------------------ Felder / fields
   def _gewaehlt(self):
      """Felder-Liste und Vorschau der gewählten Bauform zeigen. / show fields and preview of the chosen cell size."""
      if self._laden:
         return
      r, bf = self._bf()
      cfg = self._cfg(bf)
      namen = dict(EB.FELDER)
      self._laden = True
      self.felder.clear()
      reihe = list(cfg["felder"]) + [f for f, _n in EB.FELDER if f not in cfg["felder"]]
      for f in reihe:
         it = QtWidgets.QListWidgetItem(T.uebersetzen(namen[f]))
         it.setData(QtCore.Qt.UserRole, f)
         it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable | QtCore.Qt.ItemIsDragEnabled)
         it.setCheckState(QtCore.Qt.Checked if f in cfg["felder"] else QtCore.Qt.Unchecked)
         self.felder.addItem(it)
      self._laden = False
      self._vorschau(bf, cfg)

   def _felder_geaendert(self):
      """Häkchen/Reihenfolge der Felder übernehmen, Zeile und Vorschau auffrischen.
      take over the ticked fields and their order, refresh the row and the preview."""
      if self._laden:
         return
      r, bf = self._bf()
      gewaehlt = [self.felder.item(i).data(QtCore.Qt.UserRole) for i in range(self.felder.count())
                  if self.felder.item(i).checkState() == QtCore.Qt.Checked]
      ES.eintrag_setzen(self.d, bf, felder=gewaehlt)
      self._texte(r, bf)
      self._vorschau(bf, self._cfg(bf))

   def _schieben(self, schritt):
      """Gewähltes Feld um schritt verschieben (-1 hoch, +1 runter) und übernehmen.
      move the selected field by schritt (-1 up, +1 down) and take it over."""
      i = self.felder.currentRow()
      j = i + schritt
      if i < 0 or not 0 <= j < self.felder.count():
         return
      it = self.felder.takeItem(i)
      self.felder.insertItem(j, it)
      self.felder.setCurrentRow(j)
      self._felder_geaendert()

   def _vorgabe(self):
      """Zeile auf die Werksvorgabe zurücksetzen. / reset the row to the factory default."""
      r, bf = self._bf()
      self.d["bauformen"].pop(bf, None)
      self._laden = True
      self._zeile(r, bf)
      self._laden = False
      self._gewaehlt()

   def _vorschau(self, bf, cfg):
      """Vorschau in echter Größe; Felder, die nicht passen, grau darunter. / real-size preview, misfits in grey."""
      try:
         k = mm_pixel(self)
         dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
         img, lay, st = vorschau_bild(BEISPIEL_NR, cfg, beispieldaten(), k, max(1.0, dpr) * 2)
      except Exception as e:
         _plog.debug("TabelleDialog._vorschau", exc_info=True)
         self.info.setText(str(e)); return
      self.bild.setPixmap(QtGui.QPixmap.fromImage(img))
      self.info.setText(" ".join(T.uebersetzen(h) for h in lay["hinweise"])
                        or T.t("e094.alles_passt", medium=EV.medium_name(cfg["medium"])))

   def speichern(self):
      """Ohne d des Aufrufers selbst speichern, dann schließen.
      store it itself when the caller gave no d, then close."""
      if self.selbst:
         self.d = ES.speichern(self.d)
      self.accept()


def tabelle_oeffnen(parent=None, d=None, bauform=None):
   """„Anpassen …“ öffnen; liefert True nach OK. / open "customise …"; True after OK."""
   return TabelleDialog(parent, d, bauform).exec() == QtWidgets.QDialog.Accepted


def kopie(d):
   return copy.deepcopy(d)
