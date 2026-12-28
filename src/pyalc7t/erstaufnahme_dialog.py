# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Erstaufnahme im Akkufenster – gespeicherte Erstaufnahme zeigen (auffällig → Reklamationshinweis),
# mit dem Ladelotsen messen oder Werte von Hand eintragen; danach „Etikett drucken?“.
# Mac app 0.7.0: first check-in in the battery window – show the stored result (needs attention → claim hint), measure
# with the charging pilot or enter values by hand; then "print label?".
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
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
      self.setWindowTitle("Erstaufnahme – Akku %s" % nummer)
      lay = QtWidgets.QVBoxLayout(self)
      self.anzeige = QtWidgets.QTextBrowser(); self.anzeige.setMaximumHeight(130)
      lay.addWidget(self.anzeige)
      erkl = QtWidgets.QLabel(
         "Die Erstaufnahme hält den Zustand eines neuen Akkus als Ausgangswert für die Alterung fest. Am einfachsten "
         "mißt sie der %s (schonendes Meßprogramm je Akkutyp; bei Lithium danach Lagerspannung). Liegt die gemessene "
         "Kapazität unter 80 %% der Nennkapazität, gilt der Akku als auffällig – bei neuen Akkus reklamieren." % L.NAME)
      erkl.setWordWrap(True)
      lay.addWidget(erkl)
      # Mac-App 0.9.3: Flachkopf-Zelle → Kontakt-Hinweis schon vor dem Messen / flat-top cell → contact hint up front
      from . import flachkopf as FK
      if self.a is not None and FK.von_zeile(self.a):
         fk = QtWidgets.QLabel(FK.hinweis()); fk.setWordWrap(True); fk.setObjectName("flachkopf_hinweis")
         fk.setStyleSheet("color: #c60")
         lay.addWidget(fk)
      k = QtWidgets.QPushButton("Mit dem %s messen …" % L.NAME)
      k.clicked.connect(self.lotse)
      lay.addWidget(k)
      box = QtWidgets.QGroupBox("Werte von Hand eintragen")
      form = QtWidgets.QFormLayout(box)
      self.ah = QtWidgets.QDoubleSpinBox(); self.ah.setRange(0, 500); self.ah.setDecimals(3); self.ah.setSuffix(" Ah")
      self.ri = QtWidgets.QDoubleSpinBox(); self.ri.setRange(0, 100000); self.ri.setDecimals(0); self.ri.setSuffix(" mΩ")
      self.u = QtWidgets.QDoubleSpinBox(); self.u.setRange(0, 100); self.u.setDecimals(3); self.u.setSuffix(" V")
      for w in (self.ah, self.ri, self.u):
         w.setSpecialValueText("–")
         w.valueChanged.connect(self._vorschau)
      form.addRow("Gemessene Kapazität:", self.ah)
      form.addRow("Innenwiderstand:", self.ri)
      form.addRow("Leerlaufspannung:", self.u)
      self.urteil = QtWidgets.QLabel(""); self.urteil.setWordWrap(True)
      form.addRow(self.urteil)
      lay.addWidget(box)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
      self.speichern_k = bb.addButton("Speichern", QtWidgets.QDialogButtonBox.AcceptRole)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self._anzeigen()
      self._vorschau()

   def _anzeigen(self):
      h = L.erstaufnahme_html(self.nummer)
      self.anzeige.setHtml(h or "<p style='color:gray'>Für diesen Akku ist noch keine Erstaufnahme gespeichert.</p>")

   def werte(self):
      return (self.ah.value() or None, self.ri.value() or None, self.u.value() or None)

   def _vorschau(self, *a):
      """Bewertet die eingetragenen Werte sofort und zeigt das Urteil.
         Rates the entered values at once and shows the verdict."""
      ah, ri, u = self.werte()
      self.speichern_k.setEnabled(any(x for x in (ah, ri, u)) and self.a is not None)
      if self.a is None:
         self.urteil.setText("Akku unbekannt."); return
      e = L.erstaufnahme_bewerten(self.a, ah, ri, u)
      if e["auffaellig"]:
         self.urteil.setText("<b style='color:#d22'>auffällig: %s</b>" % e["text"])
      elif e["prozent"] is not None:
         self.urteil.setText("<b>%s</b> – %s" % (e["urteil"], e["text"]))
      else:
         self.urteil.setText("<span style='color:gray'>Ohne Kapazität kein Vergleich mit der Nennkapazität.</span>")

   def speichern(self):
      """Speichert die Erstaufnahme, meldet Auffälliges und bietet danach den Etikettendruck an.
         Stores the check-in, reports anomalies and then offers to print a label."""
      ah, ri, u = self.werte()
      w = L.erstaufnahme_speichern(self.nummer, L.erstaufnahme_bewerten(self.a, ah, ri, u))
      if w.get("auffaellig"):
         L.melden("%s: Akku %s – Erstaufnahme AUFFÄLLIG: %s." % (L.NAME, self.nummer, w.get("text")), self.nummer)
      self._anzeigen()
      try:
         from . import etiketten_bauform_dialog
         etiketten_bauform_dialog.nach_anlegen(self, self.nummer)
      except Exception:
         pass
      self.accept()

   def lotse(self):
      """Startet statt Handeingabe die Messung mit dem Ladelotsen. / starts a measurement with the charging pilot instead."""
      from . import lotse_dialog
      from .akkudb import _ALC
      lotse_dialog.oeffnen(_ALC[0], self.nummer, "erstaufnahme", self.parent())
      self.reject()
