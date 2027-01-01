# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Erstaufnahme im Akkufenster – gespeicherte Erstaufnahme zeigen (auffällig → Reklamationshinweis),
# mit dem Ladelotsen messen oder Werte von Hand eintragen; danach „Etikett drucken?“.
# Mac app 0.7.0: first check-in in the battery window – show the stored result (needs attention → claim hint), measure
# with the charging pilot or enter values by hand; then "print label?".
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from PySide6 import QtCore, QtWidgets

from . import lotse as L


class ErstaufnahmeDialog(QtWidgets.QDialog):
   """Dialog für die Erstaufnahme eines Akkus. / dialog for the first check-in of a battery."""

   def __init__(self, parent, nummer):
      """Baut Anzeige der gespeicherten Erstaufnahme und Eingabefelder (Ah, Ri, U).
         Builds the view of the stored check-in and the input fields (Ah, Ri, U)."""
      super().__init__(parent)
      from .akkudb import akku
      self.setObjectName("erstaufnahme")
      self.nummer = nummer
      self.a = akku(nummer)
      self.setWindowTitle(T.t("c_erstaufnahme_dialog.titel") % nummer)
      lay = QtWidgets.QVBoxLayout(self)
      self.anzeige = QtWidgets.QTextBrowser(); self.anzeige.setMaximumHeight(130)
      lay.addWidget(self.anzeige)
      erkl = QtWidgets.QLabel(
         T.t("c_erstaufnahme_dialog.erklaerung") % L.NAME)
      erkl.setWordWrap(True)
      lay.addWidget(erkl)
      # Mac-App 0.9.3: Flachkopf-Zelle → Kontakt-Hinweis schon vor dem Messen / flat-top cell → contact hint up front
      from . import flachkopf as FK
      if self.a is not None and FK.von_zeile(self.a):
         fk = QtWidgets.QLabel(FK.hinweis()); fk.setWordWrap(True); fk.setObjectName("flachkopf_hinweis")
         fk.setStyleSheet("color: #c60")
         lay.addWidget(fk)
      k = QtWidgets.QPushButton(T.t("c_erstaufnahme_dialog.messen_knopf") % L.NAME)
      k.clicked.connect(self.lotse)
      lay.addWidget(k)
      box = QtWidgets.QGroupBox(T.t("c_erstaufnahme_dialog.von_hand"))
      form = QtWidgets.QFormLayout(box)
      self.ah = QtWidgets.QDoubleSpinBox(); self.ah.setRange(0, 500); self.ah.setDecimals(3); self.ah.setSuffix(" Ah")
      # Mac-App 0.9.4: eine Nachkommastelle; gespeichert als Vorgang „Innenwiderstand gemessen“ (von Hand, Vierleiter)
      # 0.9.4: one decimal; stored as an "internal resistance measured" run (by hand, four-wire)
      self.ri = QtWidgets.QDoubleSpinBox(); self.ri.setRange(0, 100000); self.ri.setDecimals(1); self.ri.setSuffix(" mΩ")
      self.ri.setToolTip(T.t("c_hand094.erst_ri_tip"))
      self.u = QtWidgets.QDoubleSpinBox(); self.u.setRange(0, 100); self.u.setDecimals(3); self.u.setSuffix(" V")
      for w in (self.ah, self.ri, self.u):
         w.setSpecialValueText("–")
         w.valueChanged.connect(self._vorschau)
      form.addRow(T.t("c_erstaufnahme_dialog.gemessene_kapazitaet"), self.ah)
      form.addRow(T.t("c_erstaufnahme_dialog.innenwiderstand"), self.ri)
      form.addRow(T.t("c_erstaufnahme_dialog.leerlaufspannung"), self.u)
      self.urteil = QtWidgets.QLabel(""); self.urteil.setWordWrap(True)
      form.addRow(self.urteil)
      lay.addWidget(box)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
      self.speichern_k = bb.addButton(T.t("knopf.speichern"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self._anzeigen()
      self._vorschau()

   def _anzeigen(self):
      h = L.erstaufnahme_html(self.nummer)
      self.anzeige.setHtml(h or T.t("c_erstaufnahme_dialog.keine_erstaufnahme"))

   def werte(self):
      return (self.ah.value() or None, self.ri.value() or None, self.u.value() or None)

   def _vorschau(self, *a):
      """Bewertet die eingetragenen Werte sofort und zeigt das Urteil.
         Rates the entered values at once and shows the verdict."""
      ah, ri, u = self.werte()
      self.speichern_k.setEnabled(any(x for x in (ah, ri, u)) and self.a is not None)
      if self.a is None:
         self.urteil.setText(T.t("c_erstaufnahme_dialog.akku_unbekannt")); return
      e = L.erstaufnahme_bewerten(self.a, ah, ri, u)
      if e["auffaellig"]:
         self.urteil.setText(T.t("c_erstaufnahme_dialog.auffaellig") % e["text"])
      elif e["prozent"] is not None:
         self.urteil.setText("<b>%s</b> – %s" % (e["urteil"], e["text"]))
      else:
         self.urteil.setText(T.t("c_erstaufnahme_dialog.ohne_kapazitaet"))

   def speichern(self):
      """Speichert die Erstaufnahme, meldet Auffälliges und bietet danach den Etikettendruck an.
         Stores the check-in, reports anomalies and then offers to print a label."""
      ah, ri, u = self.werte()
      w = L.erstaufnahme_speichern(self.nummer, L.erstaufnahme_bewerten(self.a, ah, ri, u))
      if ri:
         # Mac-App 0.9.4: Ri als eigener Vorgang (Verlauf/Alterung/Paarung getrennt von den Schätzwerten)
         # 0.9.4: Ri as its own run (history/ageing/pairing separate from the estimates)
         try:
            from . import handeingabe as H
            H.erstaufnahme_ri(self.nummer, ri)
         except Exception:
            _plog.exception("ErstaufnahmeDialog.speichern: Ri-Vorgang nicht gespeichert / Ri run not stored")
      if w.get("auffaellig"):
         L.melden(T.KText("c_erstaufnahme_dialog.melden_auffaellig") % (L.NAME, self.nummer, w.get("text")),
                  self.nummer)
      self._anzeigen()
      try:
         from . import etiketten_bauform_dialog
         etiketten_bauform_dialog.nach_anlegen(self, self.nummer)
      except Exception:
         _plog.debug("ErstaufnahmeDialog.speichern: Etikettangebot nach dem Anlegen (GUI)", exc_info=True)
      self.accept()

   def lotse(self):
      """Startet statt Handeingabe die Messung mit dem Ladelotsen. / starts a measurement with the charging pilot instead."""
      from . import lotse_dialog
      from .akkudb import _ALC
      lotse_dialog.oeffnen(_ALC[0], self.nummer, "erstaufnahme", self.parent())
      self.reject()
