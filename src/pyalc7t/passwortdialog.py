# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Paßwortfeld mit sichtbaren Regeln (Fehlerbehebung): Die gültige Paßwortrichtlinie steht VOR der
# Eingabe im Fenster, beim Tippen erscheint ein Live-Hinweis, eine Ablehnung nennt immer den Grund und das Fenster
# bleibt mit der Eingabe offen. Ab Werk ist die Richtlinie nur eine Empfehlung: dann kommt die Rückfrage
# „trotzdem verwenden?“ statt einer Sperre. Dazu der Dialog „Paßwortregeln …“ für den Verwalter.
# Mac app 0.9.3: password field with visible rules (bug fix): the current password policy is shown BEFORE input, a
# live hint appears while typing, a refusal always names the reason and the window stays open with the input. By
# default the policy is only a recommendation: then a question "use anyway?" instead of a block. Plus the dialog
# "Password rules …" for the administrator.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

from PySide6 import QtWidgets

from . import konto as K, texte as T


def _sp():
   return T.sprache()


class PasswortDialog(QtWidgets.QDialog):
   """Neues Paßwort zweimal eingeben; Regeln oben, Live-Hinweis darunter. Ergebnis: passwort, trotzdem.
      Enter a new password twice; rules on top, live hint below. Result: passwort, trotzdem."""

   def __init__(self, parent, titel, richtlinie=None, hinweis=""):
      """Baut das Fenster mit Regeltext, zwei Feldern und Live-Hinweis. / builds the window."""
      super().__init__(parent)
      self.setObjectName("passwort_dialog")
      self.setWindowTitle(titel)
      self.titel = titel
      self.r = K.richtlinie_normal(richtlinie)
      self.passwort = ""
      self.trotzdem = False
      v = QtWidgets.QVBoxLayout(self)
      if hinweis:
         h = QtWidgets.QLabel(hinweis); h.setWordWrap(True); v.addWidget(h)
      self.regeln = QtWidgets.QLabel(K.regeln_text(self.r, _sp()))
      self.regeln.setObjectName("pw_regeln"); self.regeln.setWordWrap(True)
      v.addWidget(self.regeln)
      f = QtWidgets.QFormLayout()
      self.pw1 = QtWidgets.QLineEdit(); self.pw1.setEchoMode(QtWidgets.QLineEdit.Password)
      self.pw2 = QtWidgets.QLineEdit(); self.pw2.setEchoMode(QtWidgets.QLineEdit.Password)
      f.addRow(T.t("pw.neues") + ":", self.pw1)
      f.addRow(T.t("pw.wiederholen") + ":", self.pw2)
      v.addLayout(f)
      self.live = QtWidgets.QLabel(""); self.live.setObjectName("pw_live"); self.live.setWordWrap(True)
      v.addWidget(self.live)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.pruefen_und_annehmen); bb.rejected.connect(self.reject)
      v.addWidget(bb)
      self.pw1.textChanged.connect(self._live); self.pw2.textChanged.connect(self._live)
      self.setMinimumWidth(420)
      self._live()

   def _live(self):
      """Live-Hinweis beim Tippen (textChanged): Gründe bzw. „erfüllt die Regeln“, Abweichung der Wiederholung.
      live hint while typing: reasons or "meets the rules", mismatch of the repetition."""
      a, b = self.pw1.text(), self.pw2.text()
      if not a:
         self.live.setText(""); return
      v, rand = K.passwort_pruefen(a, self.r)
      teile = []
      if v or rand:
         g = K.gruende_text(v + rand, self.r, _sp())
         teile.append(T.t("pw.live_hart" if (v and self.r["hart"]) else "pw.live_warnung", gruende=g))
      else:
         teile.append(T.t("pw.live_ok"))
      if b and a != b:
         teile.append(T.t("pw.verschieden"))
      self.live.setText(" · ".join(teile))

   def pruefen_und_annehmen(self):
      """OK: nie still abbrechen – Ablehnung mit Grund (Fenster bleibt offen), Warnung mit Rückfrage.
      OK: never abort silently – refusal with reason (window stays open), warning with a question."""
      a, b = self.pw1.text(), self.pw2.text()
      if a != b:
         QtWidgets.QMessageBox.warning(self, self.titel, T.t("pw.verschieden"))
         return False
      try:
         K.passwort_kontrolle(a, self.r, False)
      except K.PasswortRegel as x:
         if x.hart:
            QtWidgets.QMessageBox.warning(self, self.titel, x.text(_sp()))
            return False
         if QtWidgets.QMessageBox.question(self, self.titel, x.text(_sp())) != QtWidgets.QMessageBox.Yes:
            return False
         self.trotzdem = True
      self.passwort = a
      self.accept()
      return True


def fragen(parent, titel, richtlinie=None, hinweis=""):
   """Paßwort abfragen → (passwort, trotzdem) oder None bei Abbruch. / ask for a password → tuple or None."""
   d = PasswortDialog(parent, titel, richtlinie, hinweis)
   if d.exec() != QtWidgets.QDialog.Accepted:
      return None
   return d.passwort, d.trotzdem


class RichtlinienDialog(QtWidgets.QDialog):
   """„Paßwortregeln …“: Mindestlänge ab 1, Zusatzregeln, Schalter „hart durchsetzen“ (ab Werk aus = Empfehlung).
   "Password rules …": minimum length from 1, extra rules, switch "enforce strictly" (default off = recommendation)."""

   def __init__(self, parent, richtlinie=None):
      """Formular mit den Werten der aktuellen Richtlinie. / form with the current policy values."""
      super().__init__(parent)
      self.setObjectName("richtlinien_dialog")
      self.setWindowTitle(T.t("pw.regeln_titel"))
      r = K.richtlinie_normal(richtlinie)
      v = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(T.t("pw.regeln_erklaerung")); t.setWordWrap(True); v.addWidget(t)
      f = QtWidgets.QFormLayout()
      self.laenge = QtWidgets.QSpinBox(); self.laenge.setRange(1, K.LAENGE_MAX); self.laenge.setValue(r["laenge"])
      f.addRow(T.t("pw.mindestlaenge") + ":", self.laenge)
      self.ziffer = QtWidgets.QCheckBox(T.t("pw.verlangt_ziffer")); self.ziffer.setChecked(r["ziffer"])
      self.sonder = QtWidgets.QCheckBox(T.t("pw.verlangt_sonderzeichen")); self.sonder.setChecked(r["sonderzeichen"])
      self.gk = QtWidgets.QCheckBox(T.t("pw.verlangt_gross_klein")); self.gk.setChecked(r["gross_klein"])
      self.hart = QtWidgets.QCheckBox(T.t("pw.hart")); self.hart.setChecked(r["hart"])
      for x in (self.ziffer, self.sonder, self.gk, self.hart):
         f.addRow(x)
      v.addLayout(f)
      self.vorschau = QtWidgets.QLabel(""); self.vorschau.setWordWrap(True); v.addWidget(self.vorschau)
      for x in (self.ziffer, self.sonder, self.gk, self.hart):
         x.toggled.connect(self._vorschau)
      self.laenge.valueChanged.connect(self._vorschau)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
      v.addWidget(bb)
      self._vorschau()

   def werte(self):
      """Formularwerte als Richtlinie. / form values as a policy."""
      return K.richtlinie_normal(dict(laenge=self.laenge.value(), ziffer=self.ziffer.isChecked(),
                                      sonderzeichen=self.sonder.isChecked(), gross_klein=self.gk.isChecked(),
                                      hart=self.hart.isChecked()))

   def _vorschau(self):
      self.vorschau.setText(T.t("pw.so_steht_es") + " " + K.regeln_text(self.werte(), _sp()))


def richtlinie_einstellen(parent, konto_obj):
   """Dialog zeigen und die Richtlinie im Konto speichern; liefert die neue Richtlinie oder None.
   show the dialog and store the policy in the account; returns the new policy or None."""
   d = RichtlinienDialog(parent, konto_obj.richtlinie())
   if d.exec() != QtWidgets.QDialog.Accepted:
      return None
   return konto_obj.richtlinie_setzen(d.werte())
