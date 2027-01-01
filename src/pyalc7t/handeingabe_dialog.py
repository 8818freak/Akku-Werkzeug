# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Dialoge der Handeingabe – „Vorgang von Hand eintragen“ und „Innenwiderstand gemessen (Vierleiter)“.
# Logik und Prüfung in handeingabe.py (ohne Qt, auch für Webseite/Schnittstelle).
# Mac app 0.9.4: dialogs for manual entry – "enter a run by hand" and "internal resistance measured (four-wire)".
# Logic and checks in handeingabe.py (no Qt, also used by the web page / interface).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import logging as _logging
_plog = _logging.getLogger(__name__)   # Programmprotokoll (protokoll.py) / program log

from PySide6 import QtCore, QtWidgets

from . import texte as T
from . import handeingabe as H
from . import fenster as FE


def _qdt(text=None):
   """QDateTime aus „JJJJ-MM-TT HH:MM“ oder jetzt. / QDateTime from text or now."""
   if text:
      try:
         d = datetime.datetime.strptime(text[:16], H.ZEITFORMAT)
         return QtCore.QDateTime(d)
      except ValueError:
         pass
   return QtCore.QDateTime.currentDateTime()


def _txt(q):
   """QDateTime → „JJJJ-MM-TT HH:MM“. / QDateTime → text."""
   return q.toPython().strftime(H.ZEITFORMAT)


def _geraete_combo(combo, mit_anderem=False, vorwahl=""):
   """Geräteauswahl füllen: alle Geräte alphabetisch; mit „anderes Meßgerät“ (leerer Schlüssel, ganz oben) ist es die
   Ri-Auswahl und zeigt nur Geräte mit Ri-Messung. / fill the device choice: all devices alphabetically; with "other
   meter" (empty key, on top) it is the Ri choice and lists only devices that measure Ri."""
   combo.clear()
   if mit_anderem:
      combo.addItem(T.t("c_hand094.anderes_geraet"), "")
   # Mac-App 0.9.4 (Mac-Bedientest): alphabetisch, „anderes Meßgerät“ bleibt oben / alphabetical, "other" stays on top
   for b in H.geraete_sortiert():
      # Mac-App 0.9.4: Ri-Auswahl (mit_anderem) nur Geräte mit Ri-Messung im Treiber, z. B. ohne Dlyfull T5
      # 0.9.4: the Ri choice (mit_anderem) lists only devices whose driver measures Ri, e.g. not the Dlyfull T5
      if mit_anderem and not H.ri_messgeraet(b):
         continue
      combo.addItem(H.geraet_name(b), b.schluessel)
   i = combo.findData(vorwahl) if vorwahl else -1
   if i >= 0:
      combo.setCurrentIndex(i)


def _kanal_feld():
   """Mac-App 0.9.4 (Mac-Bedientest): Feld „Schacht/Kanal“ (0 = ohne) breit genug für zweistellige Kanäle bis
   KANAELE_MAX. / 0.9.4: "slot/channel" field (0 = none) wide enough for two-digit channels up to KANAELE_MAX."""
   from .treiberdatei import KANAELE_MAX
   k = QtWidgets.QSpinBox(); k.setRange(0, KANAELE_MAX)
   k.setSpecialValueText(T.t("c_hand094.kanal_ohne"))
   k.setMinimumWidth(k.fontMetrics().horizontalAdvance("8888") + 48)
   return k


class VorgangDialog(QtWidgets.QDialog):
   """„Vorgang von Hand eintragen“ mit Akku, Gerät, Schacht, Programm, Zeiten, Ergebniswerte, Bemerkung.
   "enter a run by hand"."""

   def __init__(self, parent, nummer="", treiber="", programm="", kanal=None, start=None, offen_id=None):
      """Baut das Formular; mit offen_id wird ein offener Handvorgang abgeschlossen.
      builds the form; with offen_id an open manual run is finished."""
      super().__init__(parent)
      self.setObjectName("handvorgang")
      self.offen_id = offen_id
      self.vid = None
      self.setWindowTitle(T.t("c_hand094.titel_vorgang"))
      lay = QtWidgets.QVBoxLayout(self)
      erkl = FE.label_waechst(QtWidgets.QLabel(T.t("c_hand094.erkl_vorgang")))
      lay.addWidget(erkl)
      form = QtWidgets.QFormLayout()
      self.akku = QtWidgets.QLineEdit(nummer or "")
      try:
         from .akkudb import akku_vervollstaendiger
         akku_vervollstaendiger(self.akku)
      except Exception:
         _plog.debug("VorgangDialog: Vervollständiger fehlt", exc_info=True)
      form.addRow(T.t("c_hand094.f_akku_feld"), self.akku)
      self.geraet = QtWidgets.QComboBox()
      _geraete_combo(self.geraet, vorwahl=treiber)
      form.addRow(T.t("c_hand094.f_geraet_feld"), self.geraet)
      self.hinweis = QtWidgets.QLabel(""); self.hinweis.setStyleSheet("color: #666")
      FE.label_waechst(self.hinweis)
      form.addRow(self.hinweis)
      self.kanal = _kanal_feld()
      self.kanal.setValue(int(kanal or 0))
      form.addRow(T.t("c_hand094.f_kanal_feld"), self.kanal)
      self.programm = QtWidgets.QComboBox()
      form.addRow(T.t("c_hand094.f_programm_feld"), self.programm)
      self.prog_info = QtWidgets.QLabel(""); self.prog_info.setStyleSheet("color: #666")
      # Mac-App 0.9.4 (Mac-Bedientest): mehrzeilige Programmbeschreibung wächst mit (war oben/unten abgeschnitten)
      # 0.9.4: multi-line program description grows with its content (was cut off at top and bottom)
      FE.label_waechst(self.prog_info)
      form.addRow(self.prog_info)
      self.start = QtWidgets.QDateTimeEdit(_qdt(start)); self.start.setCalendarPopup(True)
      self.start.setDisplayFormat("dd.MM.yyyy HH:mm")
      self.ohne_start = QtWidgets.QCheckBox(T.t("c_hand094.start_unbekannt"))
      zs = QtWidgets.QHBoxLayout(); zs.addWidget(self.start, 1); zs.addWidget(self.ohne_start)
      form.addRow(T.t("c_hand094.f_start_feld"), zs)
      self.ende = QtWidgets.QDateTimeEdit(_qdt()); self.ende.setCalendarPopup(True)
      self.ende.setDisplayFormat("dd.MM.yyyy HH:mm")
      form.addRow(T.t("c_hand094.f_ende_feld"), self.ende)
      self.geladen = QtWidgets.QDoubleSpinBox(); self.geladen.setRange(0, H.KAP_MAX_MAH); self.geladen.setDecimals(0)
      self.geladen.setSuffix(" mAh"); self.geladen.setSpecialValueText("–")
      self.entladen = QtWidgets.QDoubleSpinBox(); self.entladen.setRange(0, H.KAP_MAX_MAH)
      self.entladen.setDecimals(0); self.entladen.setSuffix(" mAh"); self.entladen.setSpecialValueText("–")
      form.addRow(T.t("c_hand094.f_geladen_feld"), self.geladen)
      form.addRow(T.t("c_hand094.f_entladen_feld"), self.entladen)
      self.aus_voll = QtWidgets.QCheckBox(T.t("c_hand094.aus_voll"))
      self.aus_voll.setToolTip(T.t("c_hand094.aus_voll_tip"))
      form.addRow("", self.aus_voll)
      self.spannung = QtWidgets.QDoubleSpinBox(); self.spannung.setRange(0, 100); self.spannung.setDecimals(3)
      self.spannung.setSuffix(" V"); self.spannung.setSpecialValueText("–")
      form.addRow(T.t("c_hand094.f_spannung_feld"), self.spannung)
      self.strom = QtWidgets.QDoubleSpinBox(); self.strom.setRange(0, 50); self.strom.setDecimals(3)
      self.strom.setSuffix(" A"); self.strom.setSpecialValueText("–")
      form.addRow(T.t("c_hand094.f_strom_feld"), self.strom)
      self.bemerkung = QtWidgets.QLineEdit()
      form.addRow(T.t("c_hand094.f_bemerkung_feld"), self.bemerkung)
      lay.addLayout(form)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      self.ok = bb.addButton(T.t("knopf.speichern"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self.geraet.currentIndexChanged.connect(self._geraet_gewaehlt)
      self.programm.currentIndexChanged.connect(self._programm_gewaehlt)
      self.ohne_start.toggled.connect(lambda an: self.start.setEnabled(not an))
      self._vorwahl_programm = programm
      self._geraet_gewaehlt()
      if offen_id:
         # offener Handvorgang: Akku, Gerät, Programm, Start und Schacht stehen fest / fixed for an open run
         for w in (self.akku, self.geraet, self.programm, self.start, self.ohne_start, self.kanal):
            w.setEnabled(False)

   def _geraet_gewaehlt(self, *a):
      """Programme und Hinweis des gewählten Geräts zeigen. / show programs and note of the chosen device."""
      from . import treiberdatei
      schl = self.geraet.currentData() or ""
      b = treiberdatei.beschreibung(schl) if schl else None
      FE.label_text_setzen(self.hinweis, H.geraet_hinweis(b))
      self.hinweis.setVisible(bool(self.hinweis.text()))
      self.kanal.setMaximum(int(getattr(b, "kanaele", 8) or 8))
      alt = self.programm.currentData() or self._vorwahl_programm
      self.programm.blockSignals(True)
      self.programm.clear()
      self._programme = H.programme(b)
      for p in self._programme:
         self.programm.addItem(p["anzeige"], p["schluessel"])
      if alt:
         from . import programmnamen as PN
         i = self.programm.findData(PN.schluessel(alt, b) or alt)
         if i >= 0:
            self.programm.setCurrentIndex(i)
      self.programm.blockSignals(False)
      self._programm_gewaehlt()

   def _programm_gewaehlt(self, *a):
      """Beschreibung, Endwert-Bedeutung und Vorgabe „aus vollem Akku“ zeigen. / show description, end value, default."""
      s = self.programm.currentData()
      p = next((x for x in getattr(self, "_programme", []) if x["schluessel"] == s), None)
      if p is None:
         FE.label_text_setzen(self.prog_info, ""); return
      teile = [p["beschreibung"]] if p.get("beschreibung") else []
      if p.get("endwert"):
         teile.append(T.t("c_prog094.endwert_" + p["endwert"]))
      else:
         teile.append(T.t("c_hand094.endwert_offen"))
      FE.label_text_setzen(self.prog_info, "\n".join(teile))
      v = p.get("aus_voll_vorgabe")
      self.aus_voll.setEnabled(v is not None)
      self.aus_voll.setChecked(bool(v))
      self.entladen.setEnabled(v is not None)          # Programme ohne Entladen / programs without discharge

   def werte(self):
      """Eingaben als Schlüsselwörter für handeingabe.vorgang_pruefen. / inputs as keyword arguments."""
      return dict(treiber=self.geraet.currentData() or "", programm=self.programm.currentData() or "",
                  start=None if self.ohne_start.isChecked() else _txt(self.start.dateTime()),
                  ende=_txt(self.ende.dateTime()), kanal=self.kanal.value() or None,
                  geladen_mah=self.geladen.value() or None, entladen_mah=self.entladen.value() or None,
                  aus_voll=(self.aus_voll.isChecked() if self.aus_voll.isEnabled() else None),
                  spannung_v=self.spannung.value() or None, strom_a=self.strom.value() or None,
                  bemerkung=self.bemerkung.text())

   def speichern(self):
      """Prüfen, die Warnungen bestätigen lassen, eintragen. / check, let the user confirm warnings, store."""
      try:
         if self.offen_id:
            w = self.werte()
            for k in ("treiber", "programm", "start", "kanal"):
               w.pop(k, None)
            # erst prüfen (ohne zu speichern), dann abschließen / check first, then finish
            from .akkudb import db
            with db() as c:
               r = c.execute("SELECT * FROM hand_offen WHERE id=?", (self.offen_id,)).fetchone()
            werte, warn = H.vorgang_pruefen(r["nummer"], treiber=r["treiber"], programm=r["programm"],
                                            start=r["start"], kanal=r["kanal"], **w)
         else:
            werte, warn = H.vorgang_pruefen(self.akku.text().strip(), **self.werte())
      except H.Eingabefehler as e:
         QtWidgets.QMessageBox.warning(self, self.windowTitle(), e.args[0].text() if hasattr(e.args[0], "text")
                                       else str(e))
         return
      if warn:
         t = "\n".join("• " + (x.text() if hasattr(x, "text") else str(x)) for x in warn)
         if QtWidgets.QMessageBox.question(self, self.windowTitle(), T.t("c_hand094.warnung_frage", warnungen=t)) \
               != QtWidgets.QMessageBox.Yes:
            return
      self.vid = H.vorgang_eintragen(werte)
      if self.offen_id:
         from .akkudb import db
         with db() as c:
            c.execute("DELETE FROM hand_offen WHERE id=?", (self.offen_id,))
      self.accept()


class RiDialog(QtWidgets.QDialog):
   """„Innenwiderstand gemessen“ (von Hand, Vierleiter): Akku, Gerät, mΩ (eine Nachkommastelle), Impulsstrom,
   Ladezustand, Temperatur, Bemerkung; deutliche Warnung ohne belegten Verpolschutz der Ri-Meßbuchsen.
   "internal resistance measured" (by hand, four-wire); clear warning without documented reverse-polarity protection."""

   def __init__(self, parent, nummer="", treiber=""):
      """Baut das Formular für die Ri-Messung samt Verpolschutz-Warnung.
      builds the form for the Ri measurement including the polarity warning."""
      super().__init__(parent)
      self.setObjectName("handri")
      self.rid = None
      self.setWindowTitle(T.t("c_hand094.titel_ri"))
      lay = QtWidgets.QVBoxLayout(self)
      erkl = QtWidgets.QLabel(T.t("c_hand094.erkl_ri")); erkl.setWordWrap(True)
      lay.addWidget(erkl)
      self.warnung = QtWidgets.QLabel(""); self.warnung.setWordWrap(True); self.warnung.setObjectName("ri_verpol")
      lay.addWidget(self.warnung)
      form = QtWidgets.QFormLayout()
      self.akku = QtWidgets.QLineEdit(nummer or "")
      try:
         from .akkudb import akku_vervollstaendiger
         akku_vervollstaendiger(self.akku)
      except Exception:
         _plog.debug("RiDialog: Vervollständiger fehlt", exc_info=True)
      form.addRow(T.t("c_hand094.f_akku_feld"), self.akku)
      self.geraet = QtWidgets.QComboBox()
      _geraete_combo(self.geraet, mit_anderem=True, vorwahl=treiber)
      form.addRow(T.t("c_hand094.f_messgeraet_feld"), self.geraet)
      self.mohm = QtWidgets.QDoubleSpinBox(); self.mohm.setRange(0, H.RI_MAX_MOHM); self.mohm.setDecimals(1)
      self.mohm.setSuffix(" mΩ"); self.mohm.setSpecialValueText("–")
      form.addRow(T.t("c_hand094.f_ri_feld"), self.mohm)
      self.strom = QtWidgets.QDoubleSpinBox(); self.strom.setRange(0, 50); self.strom.setDecimals(2)
      self.strom.setSuffix(" A"); self.strom.setSpecialValueText("–")
      form.addRow(T.t("c_hand094.f_impulsstrom_feld"), self.strom)
      self.lz = QtWidgets.QComboBox()
      for z in H.LADEZUSTAENDE:
         self.lz.addItem(T.t("c_hand094.lz_" + z), z)
      self.lz.setCurrentIndex(len(H.LADEZUSTAENDE) - 1)
      form.addRow(T.t("c_hand094.f_ladezustand_feld"), self.lz)
      self.temp = QtWidgets.QDoubleSpinBox(); self.temp.setRange(-41, 120); self.temp.setDecimals(1)
      self.temp.setSuffix(" °C"); self.temp.setSpecialValueText("–"); self.temp.setValue(-41)
      form.addRow(T.t("c_hand094.f_temp_feld"), self.temp)
      self.zeit = QtWidgets.QDateTimeEdit(_qdt()); self.zeit.setCalendarPopup(True)
      self.zeit.setDisplayFormat("dd.MM.yyyy HH:mm")
      form.addRow(T.t("c_hand094.f_zeit_feld"), self.zeit)
      self.bemerkung = QtWidgets.QLineEdit()
      form.addRow(T.t("c_hand094.f_bemerkung_feld"), self.bemerkung)
      lay.addLayout(form)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      self.ok = bb.addButton(T.t("knopf.speichern"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.accepted.connect(self.speichern); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self.geraet.currentIndexChanged.connect(self._warnung)
      self._warnung()

   def _warnung(self, *a):
      """Hinweis zum Verpolschutz der Ri-Meßbuchsen des gewählten Geräts. / note on the Ri sockets' protection."""
      from . import merkmale as M
      text, deutlich = M.verpol_ri_hinweis(self.geraet.currentData() or None)
      self.warnung.setText(text)
      self.warnung.setStyleSheet("color: #c00; font-weight: bold; border: 2px solid #c00; padding: 4px"
                                 if deutlich else "color: #666")
      self.deutlich = deutlich

   def speichern(self):
      """Prüfen, die Warnungen bestätigen lassen, speichern. / check, let the user confirm warnings, store."""
      try:
         werte, warn = H.ri_pruefen(self.akku.text().strip(), self.mohm.value() or None,
                                    treiber=self.geraet.currentData() or "", strom_a=self.strom.value() or None,
                                    ladezustand=self.lz.currentData(),
                                    temp_c=None if self.temp.value() <= -41 else self.temp.value(),
                                    bemerkung=self.bemerkung.text(), zeit=_txt(self.zeit.dateTime()))
      except H.Eingabefehler as e:
         QtWidgets.QMessageBox.warning(self, self.windowTitle(), e.args[0].text() if hasattr(e.args[0], "text")
                                       else str(e))
         return
      if warn:
         t = "\n".join("• " + (x.text() if hasattr(x, "text") else str(x)) for x in warn)
         if QtWidgets.QMessageBox.question(self, self.windowTitle(), T.t("c_hand094.warnung_frage", warnungen=t)) \
               != QtWidgets.QMessageBox.Yes:
            return
      self.rid = H.ri_eintragen(werte)
      self.accept()


def vorgang_eintragen(parent, nummer="", **kw):
   """Dialog „Vorgang von Hand eintragen“ öffnen; True, wenn gespeichert. / open the dialog; True if stored."""
   return bool(VorgangDialog(parent, nummer, **kw).exec())


def ri_eintragen(parent, nummer=""):
   """Dialog „Innenwiderstand gemessen“ öffnen; True, wenn gespeichert. / open the Ri dialog; True if stored."""
   return bool(RiDialog(parent, nummer).exec())


class HandLotseDialog(QtWidgets.QDialog):
   """Mac-App 0.9.4: Ladelotse für Geräte ohne Steuerung – Empfehlung „am Gerät einstellen: …“, dann „Vorgang am Gerät
   gestartet“ (offener Handvorgang mit erwartetem Ende und optionaler Erinnerung) bzw. „Ergebnis eintragen“.
   0.9.4: pilot for devices without control – "set on the device: …", then "run started on the device" / "enter
   result"."""

   def __init__(self, parent, nummer="", zweck="voll"):
      """Baut Akku, Gerät (nur eigene ohne Steuerung), Kanal, Zweck, Empfehlungstext, Knöpfe und offene Vorgänge.
      builds battery, device (own ones without control only), channel, purpose, advice text, buttons and open runs."""
      super().__init__(parent)
      from . import lotse as L
      self.setObjectName("handlotse")
      self.setWindowTitle(T.t("c_hand094.titel_lotse"))
      self.resize(620, 520)
      lay = QtWidgets.QVBoxLayout(self)
      form = QtWidgets.QFormLayout()
      self.akku = QtWidgets.QLineEdit(nummer or "")
      form.addRow(T.t("c_hand094.f_akku_feld"), self.akku)
      self.geraet = QtWidgets.QComboBox()
      _geraete_combo(self.geraet)
      # nur EIGENE Geräte, die das Programm nicht steuern kann / only OWN devices the program cannot control
      self._geraete_filtern()
      zeile = QtWidgets.QHBoxLayout(); zeile.addWidget(self.geraet, 1)
      k_eigen = QtWidgets.QPushButton(T.t("c_hand094.knopf_eigene")); k_eigen.clicked.connect(self.eigene_waehlen)
      zeile.addWidget(k_eigen)
      form.addRow(T.t("c_hand094.f_geraet_feld"), zeile)
      self.kanal = _kanal_feld()
      form.addRow(T.t("c_hand094.f_kanal_feld"), self.kanal)
      self.zweck = QtWidgets.QComboBox()
      for z in ("voll", "leer_voll", "messen", "lagern"):
         self.zweck.addItem(T.uebersetzen(L.ZWECKE[z][0]), z)
      i = self.zweck.findData(zweck)
      self.zweck.setCurrentIndex(max(i, 0))
      form.addRow(T.t("c_hand094.f_zweck_feld"), self.zweck)
      lay.addLayout(form)
      self.text = QtWidgets.QTextBrowser(); lay.addWidget(self.text, 1)
      self.erinnern = QtWidgets.QCheckBox(T.t("c_hand094.erinnern"))
      lay.addWidget(self.erinnern)
      knoepfe = QtWidgets.QHBoxLayout()
      self.k_start = QtWidgets.QPushButton(T.t("c_hand094.knopf_gestartet")); self.k_start.clicked.connect(self.gestartet)
      self.k_ende = QtWidgets.QPushButton(T.t("c_hand094.knopf_beendet")); self.k_ende.clicked.connect(self.beendet)
      knoepfe.addWidget(self.k_start); knoepfe.addWidget(self.k_ende); knoepfe.addStretch(1)
      lay.addLayout(knoepfe)
      lay.addWidget(QtWidgets.QLabel(T.t("c_hand094.offene_titel")))
      self.offen = QtWidgets.QListWidget(); self.offen.setMaximumHeight(110); lay.addWidget(self.offen)
      ok = QtWidgets.QHBoxLayout()
      self.k_offen_ende = QtWidgets.QPushButton(T.t("c_hand094.knopf_ergebnis")); self.k_offen_ende.clicked.connect(
         self.offen_beenden)
      self.k_offen_weg = QtWidgets.QPushButton(T.t("c_hand094.knopf_verwerfen")); self.k_offen_weg.clicked.connect(
         self.offen_verwerfen)
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen")); zu.clicked.connect(self.accept)
      ok.addWidget(self.k_offen_ende); ok.addWidget(self.k_offen_weg); ok.addStretch(1); ok.addWidget(zu)
      lay.addLayout(ok)
      for w in (self.geraet, self.zweck):
         w.currentIndexChanged.connect(self.zeigen)
      self.kanal.valueChanged.connect(self.zeigen)
      self.akku.editingFinished.connect(self.zeigen)
      self.v = None
      self.zeigen()
      self.offen_laden()

   def _geraete_filtern(self):
      """Auswahl auf eigene Geräte ohne Steuerung beschränken. / restrict the choice to own devices without control."""
      from . import merkmale as M
      eigen = set(H.eigene_handgeraete())
      self.geraet.blockSignals(True)
      self.geraet.clear()
      _geraete_combo(self.geraet)
      for i in range(self.geraet.count() - 1, -1, -1):
         d = self.geraet.itemData(i)
         if not d or d not in eigen or M.angebunden(d):
            self.geraet.removeItem(i)
      self.geraet.blockSignals(False)

   def eigene_waehlen(self):
      """Die eigenen Geräte ohne Schnittstelle an-/abhaken. / tick the own devices without interface."""
      from . import treiberdatei as TD
      dlg = QtWidgets.QDialog(self); dlg.setWindowTitle(T.t("c_hand094.eigene_titel"))
      lay = QtWidgets.QVBoxLayout(dlg)
      lab = QtWidgets.QLabel(T.t("c_hand094.eigene_erkl")); lab.setWordWrap(True); lay.addWidget(lab)
      eigen = set(H.eigene_handgeraete())
      kaesten = []
      for b in TD.handgeraete():
         k = QtWidgets.QCheckBox(H.geraet_name(b)); k.setChecked(b.schluessel in eigen)
         lay.addWidget(k); kaesten.append((b.schluessel, k))
      ok = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      ok.accepted.connect(dlg.accept); ok.rejected.connect(dlg.reject); lay.addWidget(ok)
      if dlg.exec():
         for s, k in kaesten:
            if k.isChecked() != (s in eigen):
               H.eigenes_setzen(s, k.isChecked())
         self._geraete_filtern()
         self.zeigen()

   def zeigen(self, *a):
      """Empfehlung neu berechnen und zeigen. / recompute and show the recommendation."""
      import html as _h
      self.v = None
      if self.geraet.count() == 0:
         self.text.setHtml("<p>%s</p>" % _h.escape(T.t("c_hand094.keine_eigenen")))
         self.k_start.setEnabled(False); self.k_ende.setEnabled(False)
         return
      try:
         self.v = H.lotse_vorschlag(self.akku.text().strip(), self.geraet.currentData() or "",
                                    self.zweck.currentData(), self.kanal.value() or None)
      except H.Eingabefehler as e:
         self.text.setHtml("<p>%s</p>" % _h.escape(e.args[0].text() if hasattr(e.args[0], "text") else str(e)))
      else:
         if not self.v["ok"]:
            self.text.setHtml("<p>%s</p>" % _h.escape(self.v["grund"] or ""))
            self.v = None
         else:
            z = ["<p><b>%s</b></p>" % _h.escape(self.v["einstellen"]),
                 "<p>%s</p>" % _h.escape(T.t("c_hand094.lotse_dauer", dauer=self.v["dauer_text"]))]
            z += ["<p style='color:#a50'>%s</p>" % _h.escape(x) for x in self.v["hinweise"]]
            self.text.setHtml("".join(z))
      self.k_start.setEnabled(self.v is not None)
      self.k_ende.setEnabled(self.v is not None)

   def gestartet(self):
      """Offenen Handvorgang anlegen (erwartetes Ende aus der geschätzten Dauer). / create an open manual run."""
      if not self.v:
         return
      d = (self.v.get("dauer_s") or 0) / 60.0 or None
      try:
         H.offen_anlegen(self.akku.text().strip(), self.geraet.currentData() or "", self.v["programm"],
                         kanal=self.kanal.value() or None, dauer_min=d, erinnern=self.erinnern.isChecked(),
                         strom_a=self.v["ilad"])
      except H.Eingabefehler as e:
         QtWidgets.QMessageBox.warning(self, self.windowTitle(), e.args[0].text())
         return
      self.offen_laden()

   def beendet(self):
      """Das Ergebnis gleich eintragen (ohne vorher „gestartet“). / enter the result directly."""
      if not self.v:
         return
      if VorgangDialog(self, self.akku.text().strip(), treiber=self.geraet.currentData() or "",
                       programm=self.v["programm"], kanal=self.kanal.value() or None).exec():
         self.offen_laden()

   def offen_laden(self):
      """Liste der offenen Handvorgänge füllen. / fill the list of open manual runs."""
      from . import programmnamen as PN
      self.offen.clear()
      for r in H.offene():
         b = H._b(r["treiber"]) if r["treiber"] else None
         t = T.t("c_hand094.offen_zeile", akku=r["nummer"], geraet=H.geraet_name(b) or "–",
                 programm=PN.neutral(r["programm"]), start=r["start"] or "–", erwartet=r["erwartet"] or "–")
         it = QtWidgets.QListWidgetItem(t); it.setData(QtCore.Qt.UserRole, r["id"])
         self.offen.addItem(it)
      da = self.offen.count() > 0
      self.k_offen_ende.setEnabled(da); self.k_offen_weg.setEnabled(da)

   def _offen_id(self):
      it = self.offen.currentItem() or (self.offen.item(0) if self.offen.count() == 1 else None)
      return it.data(QtCore.Qt.UserRole) if it is not None else None

   def offen_beenden(self):
      """Das Ergebnis eines offenen Handvorgangs eintragen. / enter the result of an open manual run."""
      oid = self._offen_id()
      if oid is None:
         return
      r = next((x for x in H.offene() if x["id"] == oid), None)
      if r is None:
         return
      if VorgangDialog(self, r["nummer"], treiber=r["treiber"], programm=r["programm"], kanal=r["kanal"],
                       start=r["start"], offen_id=oid).exec():
         self.offen_laden()

   def offen_verwerfen(self):
      """Offenen Handvorgang verwerfen (nach Rückfrage). / discard an open manual run (after asking)."""
      oid = self._offen_id()
      if oid is None:
         return
      if QtWidgets.QMessageBox.question(self, self.windowTitle(), T.t("c_hand094.verwerfen_frage")) \
            == QtWidgets.QMessageBox.Yes:
         H.offen_beenden(oid, verwerfen=True)
         self.offen_laden()


def lotse_ohne_steuerung(parent, nummer="", zweck="voll"):
   """Ladelotse für Geräte ohne Steuerung öffnen. / open the pilot for devices without control."""
   HandLotseDialog(parent, nummer, zweck).exec()
