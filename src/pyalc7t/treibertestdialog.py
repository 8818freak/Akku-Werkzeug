# -*- coding: utf-8 -*-
# Mac-App 3.9: Oberfläche des Treibertestmodus (Ablauf: treibertest.py). Alle Gerätezugriffe laufen als Auftrag im
# Gerätethread; die laufende Meßwertabfrage ist während des Tests angehalten.
# Mac app 3.9: UI of the driver test mode (logic: treibertest.py). All device accesses run as jobs in the device
# thread; the regular measurement polling is paused during the test.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import os

from PySide6 import QtCore, QtGui, QtWidgets

from .alccore import *
from . import treibertest as TT
from . import praxistest as PT          # Mac-App 0.9.2: geführter Praxistest / guided practical test
from . import texte as _T

# Mac-App 0.9.3.1: Anzeigetexte aus dem Katalog, Werte bleiben Kennungen / display texts from the catalogue, values stay ids
URTEIL_WAHL = [("c_treibertestdialog.w_offen", ""), ("c_treibertestdialog.w_stimmt", "ok"),
               ("c_treibertestdialog.w_falsch", "falsch"), ("c_treibertestdialog.w_unklar", "unklar")]


def titel(geraet, treiber):
   """Mac-App 0.9.4 (Mac-Bedientest): Fenstertitel; den Treibernamen in Klammern nur, wenn er sich vom Gerätenamen
   unterscheidet (sonst „ALC 7000 Expert (ALC 7000 Expert)“). / 0.9.4: window title; the driver name in brackets only
   if it differs from the device name."""
   if (treiber or "").strip().casefold() in ("", (geraet or "").strip().casefold()):
      return _T.t("c_treibertestdialog.titel_einfach", geraet=geraet)
   return _T.t("c_treibertestdialog.titel", geraet=geraet, treiber=treiber)


ROH_BREITE = 300                     # Mac-App 0.9.4: höchste Breite der Spalte „Rohdaten“ / max width of the raw column


class TreibertestDialog(QtWidgets.QDialog):
   """Treibertest mit vier Reitern: Lesetest, Schreibtest/Kurztest, Prüfpunkte, Mitschnitt.
      Driver test with four tabs: read test, write/short test, check points, trace."""

   def __init__(self, geraet):
      """Baut die Reiter, hält die normale Abfrage an und schaltet den Mitschnitt ein.
         Builds the tabs, pauses the regular polling and switches the trace on."""
      super().__init__(geraet.ui)
      self.geraet = geraet
      self.co = geraet.commobject
      self.sn = getattr(self.co, "seriennummer", "") or ""
      self.ergebnisse = []
      self.zeilen = []              # (feld_id, combobox, bemerkung)
      self.schreib = None
      self.kurz = None
      self.setWindowTitle(titel(geraet.name, self.co.b.name))
      self.resize(1000, 700)
      lay = QtWidgets.QVBoxLayout(self)
      kopf = QtWidgets.QLabel(_T.t("c_treibertestdialog.kopf"))
      kopf.setWordWrap(True)
      # Mac-App 0.4.1: angeschlossenes Gerät groß oben (Treiber, Anschluß; nach dem Lesetest Kennung/Firmware)
      # connected device shown prominently at the top
      self.geraet_kopf = QtWidgets.QLabel(); self.geraet_kopf.setWordWrap(True)
      self.geraet_kopf.setStyleSheet("font-size: 15pt; font-weight: bold; padding: 4px")
      self._geraet_kopf_setzen()
      lay.addWidget(self.geraet_kopf)
      lay.addWidget(kopf)
      bt = TT.bestaetigt_text(self.co.b.schluessel)
      if bt:
         l = QtWidgets.QLabel(_T.t("c_treibertestdialog.bisher", text=_T.uebersetzen(bt))); l.setStyleSheet("color: gray"); lay.addWidget(l)
      self.reiter = QtWidgets.QTabWidget(); lay.addWidget(self.reiter, 1)
      self._reiter_lesen(); self._reiter_schreiben(); self._reiter_punkte(); self._reiter_mitschnitt()
      self._reiter_praxis()
      kn = QtWidgets.QHBoxLayout()
      # Mac-App 0.9.3: speichern() ohne das Häkchen-Argument von clicked / without the checked argument of clicked
      for text, fn in (("k_speichern", lambda: self.speichern()), ("k_teilen", lambda: self.weitergeben("teilen")),
                       ("k_mail", lambda: self.weitergeben("mail")), ("k_einreichen", self.einreichen),
                       ("k_kopieren", self.kopieren)):
         b = QtWidgets.QPushButton(_T.t("c_treibertestdialog." + text)); b.clicked.connect(fn); kn.addWidget(b)
      kn.addStretch(1)
      zu = QtWidgets.QPushButton(_T.t("knopf.schliessen")); zu.clicked.connect(self.accept); kn.addWidget(zu)
      lay.addLayout(kn)
      # Mac-App 0.4.1: was „Bericht speichern“ umfaßt / what the report contains
      hw = QtWidgets.QLabel(_T.t("c_treibertestdialog.hinweis_speichern"))
      hw.setWordWrap(True); hw.setStyleSheet("color: gray; font-size: 11px"); lay.addWidget(hw)
      self.status = QtWidgets.QLabel(); self.status.setStyleSheet("color: gray"); lay.addWidget(self.status)
      self.pfad = ""
      self._beendet = False
      geraet.pause_commthread()
      # Mac-App 0.5.0: Hauptfenster zeigt „Abfrage pausiert – Treibertest läuft“, Start/Stopp an diesem Gerät gesperrt
      # main window shows the pause, start/stop at this device locked
      geraet.treibertest = self
      try:
         geraet.kopf_zeigen()
         geraet.show_message(_T.KText("c_treibertestdialog.pausiert"))
      except Exception:
         pass
      TT.mitschnitt_an(self.co)

   def done(self, r):
      """Schließen (nur einmal ausgeführt): Bericht anbieten, laufenden Kurztest stoppen, Abfrage fortsetzen.
         Close (runs only once): offer the report, stop a running short test, resume polling."""
      if self._beendet:
         return super().done(r)
      self._beendet = True
      # Qt 6 schließt beim Beenden zuerst alle Fenster – daher die Frage hier (einmal)
      # Qt 6 closes all windows first when quitting – so ask here (once)
      try:
         self.beim_beenden()
      except Exception:
         pass
      try:
         if self.kurz and self.kurz.get("laeuft"):
            self._kurz_stopp()
         # Mac-App 0.9.2: laufenden Praxistest-Schritt beenden (von uns gestarteten Kanal stoppen)
         # 0.9.2: end a running practical test step (stop a channel we started)
         self._praxis_abbrechen(still=True)
      finally:
         # Mac-App 0.9.4 (VM-Test 0.9.4-2 B3): Mitschnitt-Hülle entfernen, sonst bleibt sie bis zum Trennen um die
         # Schnittstelle und sammelt weiter
         # 0.9.4 (VM test B3): remove the capture wrapper, otherwise it stays around the port until disconnecting
         try:
            TT.mitschnitt_aus(self.co)
         except Exception:
            _plog.warning("TreibertestDialog.done: Mitschnitt aus", exc_info=True)
         self.geraet.resume_commthread()
         self.geraet.treibertest = None
         try:
            self.geraet.kopf_zeigen()
            self.geraet.show_message(_T.KText("c_treibertestdialog.laeuft_wieder"))
         except Exception:
            pass
      super().done(r)

   def closeEvent(self, e):
      self.done(0)
      e.accept()

   def beim_beenden(self):
      """Mac-App 0.5.0: beim Programmende – ungespeicherten Bericht anbieten (Ja/Nein, ohne Abbrechen); nur einmal.
      At program end – offer to save an unsaved report (yes/no, no cancel); asked only once."""
      if getattr(self, "_gefragt", False):
         return
      self._gefragt = True
      if self.ergebnisse and not self.pfad:
         # Mac-App 0.9.4 (Mac-Bedientest): Rückfrage fest am Treibertest (Mac: als Blatt am Dialog) statt losgelöst
         # oben rechts auf dem Bildschirm / 0.9.4: question attached to the driver test (Mac: as a sheet) instead
         # of detached at the top right of the screen
         mb = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question, _T.t("vm093g.dlg_treibertest"),
                                    _T.t("c_treibertestdialog.frage_speichern"),
                                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, self)
         mb.setDefaultButton(QtWidgets.QMessageBox.Yes)
         mb.setWindowModality(QtCore.Qt.WindowModal)
         if self.isVisible():
            self.raise_(); self.activateWindow()
         if mb.exec() == QtWidgets.QMessageBox.Yes:
            self.speichern(ohne_frage=True)

   def _job(self, text, arbeit, fertig):
      from .geraetefunktionen import _job
      _job(self.geraet, text, arbeit, fertig, self)

   # ------------------------------------------------------------------ Lesetest
   def _reiter_lesen(self):
      """Reiter „Lesetest“: Knöpfe, Kanalwahl und Ergebnistabelle mit Urteil je Feld.
         Tab "read test": buttons, channel choice and the result table with a verdict per field."""
      w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
      k = QtWidgets.QHBoxLayout()
      self.lese_knopf = QtWidgets.QPushButton(_T.t("c_treibertestdialog.alle_lesen")); self.lese_knopf.clicked.connect(self.lesen)
      k.addWidget(self.lese_knopf)
      alle = QtWidgets.QPushButton(_T.t("c_treibertestdialog.alle_stimmt")); alle.clicked.connect(lambda: self._alle("ok")); k.addWidget(alle)
      # Mac-App 0.4.1: alle Felder eines Kanals auf einmal bestätigen / confirm all fields of one channel at once
      k.addSpacing(16)
      self.kanal_wahl = QtWidgets.QComboBox()
      for n in range(1, max(1, int(getattr(self.co.b, "kanaele", 1) or 1)) + 1):
         self.kanal_wahl.addItem(_T.t("c_treibertestdialog.kanal_n", n=n), n)
      k.addWidget(self.kanal_wahl)
      ueb = QtWidgets.QPushButton(_T.t("c_treibertestdialog.display_stimmt"))
      ueb.setToolTip(_T.t("c_treibertestdialog.display_tip"))
      ueb.clicked.connect(lambda: self.kanal_bestaetigen(self.kanal_wahl.currentData()))
      k.addWidget(ueb)
      k.addStretch(1); l.addLayout(k)
      self.tab = QtWidgets.QTableWidget(0, 6)
      self.tab.setHorizontalHeaderLabels([_T.t("c_treibertestdialog." + s) for s in
                                          ("s_befehl", "s_feld", "s_deutung", "s_roh", "s_urteil", "s_bemerkung")])
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      l.addWidget(self.tab)
      self.reiter.addTab(w, _T.t("c_treibertestdialog.r_lesen"))

   def lesen(self):
      """Alle Lesebefehle nacheinander als Aufträge im Gerätethread abfragen (der nächste erst nach der Antwort).
         Query all read commands one after another as jobs in the device thread (the next one only after the answer)."""
      schritte = TT.lese_schritte(self.co)
      self.ergebnisse = []; self.zeilen = []; self.tab.setRowCount(0)
      self.lese_knopf.setEnabled(False)

      def naechster(i):
         """Schritt i starten; nach dem letzten wird die Zusammenfassung gezeigt.
            Start step i; after the last one the summary is shown."""
         if i >= len(schritte):
            self.lese_knopf.setEnabled(True)
            self._geraet_kopf_setzen()
            self.status.setText(_T.t("c_treibertestdialog.lesen_fertig", befehle=len(self.ergebnisse), felder=len(self.zeilen)))
            self._mitschnitt_zeigen()
            return
         self._job(_T.t("c_treibertestdialog.job", "de") % schritte[i]["titel"], lambda: TT.schritt_ausfuehren(self.co, schritte[i], self.sn),
                   lambda e: (self._zeigen(e), self._mitschnitt_zeigen(), naechster(i + 1)))
      naechster(0)

   def _zeigen(self, e):
      """Ergebnis eines Lesebefehls als Tabellenzeilen (je Feld) mit Rohdaten und früherem Urteil.
         Result of one read command as table rows (one per field) with raw data and the earlier verdict."""
      self.ergebnisse.append(e)
      roh = "%s → %s" % (TT.hexascii(e["tx"]) or "–", TT.hexascii(e["rx"]) or _T.t("c_treibertestdialog.aus_vorher"))
      felder = list(e["felder"]) or [(e["id"], e["titel"], "")]
      bisher = TT.bestaetigungen(self.co.b.schluessel)
      for fid, name, deut in felder:
         r = self.tab.rowCount(); self.tab.insertRow(r)
         self.tab.setItem(r, 0, QtWidgets.QTableWidgetItem(e["befehl"]))
         it = QtWidgets.QTableWidgetItem(name); it.setToolTip(_T.t("c_treibertestdialog.vergleichen", was=e.get("vergleich") or _T.t("c_treibertestdialog.geraeteanzeige")))
         self.tab.setItem(r, 1, it)
         self.tab.setItem(r, 2, QtWidgets.QTableWidgetItem((_T.t("c_treibertestdialog.fehler") + e["fehler"]) if e["fehler"] else str(deut)))
         ri = QtWidgets.QTableWidgetItem(roh[:80] + ("…" if len(roh) > 80 else "")); ri.setToolTip(roh)
         self.tab.setItem(r, 3, ri)
         cb = QtWidgets.QComboBox()
         for t, v in URTEIL_WAHL:
            cb.addItem(_T.t(t), v)
         if fid in bisher:
            cb.setToolTip(_T.t("c_treibertestdialog.frueher", urteil=TT.URTEILE.get(bisher[fid]["urteil"], bisher[fid]["urteil"]), datum=bisher[fid].get("datum", "")))
         self.tab.setCellWidget(r, 4, cb)
         bem = QtWidgets.QLineEdit(); self.tab.setCellWidget(r, 5, bem)
         self.zeilen.append((fid, cb, bem))
      self.tab.resizeColumnsToContents()
      # Mac-App 0.9.4 (Mac-Bedientest): Rohdaten begrenzt (voller Inhalt im Tooltip), damit Urteil und Bemerkung
      # sichtbar bleiben / raw data limited (full content in the tooltip) so verdict and remark stay visible
      if self.tab.columnWidth(3) > ROH_BREITE:
         self.tab.setColumnWidth(3, ROH_BREITE)

   def _alle(self, wert):
      """Alle noch offenen Urteile auf den Wert setzen. / set all still open verdicts to the value."""
      for fid, cb, bem in self.zeilen:
         if not cb.currentData():
            cb.setCurrentIndex(cb.findData(wert))

   def kanal_bestaetigen(self, kanal):
      """Alle Felder „K<kanal>.…“ auf „stimmt“, „falsch“ bleibt stehen. Gibt die Zahl gesetzter Felder zurück.
      set all fields of a channel to "ok", keeping "wrong"."""
      n = 0
      for fid, cb, bem in self.zeilen:
         if fid.startswith("K%d." % kanal) and cb.currentData() != "falsch":
            cb.setCurrentIndex(cb.findData("ok")); n += 1
      self.status.setText(_T.t("c_treibertestdialog.kanal_gesetzt", kanal=kanal, n=n))
      return n

   def _geraet_kopf_setzen(self):
      """Kopfzeile: Treiber, gemeldete Kennung/Firmware, Kanalzahl und Anschluß.
         Header line: driver, reported id/firmware, number of channels and port."""
      b = self.co.b
      # DE: Mac-App 0.9.3: jedes Teilstück in der Programmsprache / EN: 0.9.3: every piece in the program language
      u = _T.uebersetzen
      teile = [u(_T.KText("vm093b.angeschlossen") % b.name)]
      kenn = fw = ""
      for e in self.ergebnisse:
         for f in e.get("felder") or []:
            if f[0] == "kennung": kenn = f[2]
            if f[0] == "version": fw = f[2]
      if kenn or fw:
         teile.append(_T.t("vm093b.meldet_sich") % (kenn or "?") + ((_T.t("vm093b.firmware") % fw) if fw else ""))
      port = getattr(self.co, "port", "") or getattr(self.geraet, "port", "") or ""
      n = int(getattr(b, "kanaele", 1) or 1)
      zeile2 = _T.t("vm093b.treiber_kanaele_eins" if n == 1 else "vm093b.treiber_kanaele_mehr") % (b.schluessel, n) + (
         _T.t("vm093b.anschluss") % port if isinstance(port, str) and port else "")
      self.geraet_kopf.setText("%s<br><span style='font-size: 11pt; font-weight: normal'>%s</span>" % (" – ".join(teile), zeile2))

   def urteile(self):
      return {fid: (cb.currentData() or "", bem.text().strip()) for fid, cb, bem in self.zeilen}

   # ------------------------------------------------------------------ Schreibtest
   def _reiter_schreiben(self):
      """Reiter „Schreibtest“: harmloser Schreibtest und Kurztest, beide nur, wenn der Treiber es erlaubt.
         Tab "write test": harmless write test and short charge test, both only if the driver allows it."""
      w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
      self.schreib_art, txt = TT.schreibtest_moeglich(self.co, self.sn)
      # DE: Mac-App 0.9.3.1 (erster Windows-Test): treibertest.py liefert den Text deutsch (Bericht) – hier in der
      #     Programmsprache, sonst blieb er im Satz mit dem englischen Zusatz deutsch stehen.
      # EN: 0.9.3.1 (first Windows test): treibertest.py returns German (report) – shown here in the program language.
      txt = _T.uebersetzen(txt)
      l.addWidget(QtWidgets.QLabel(_T.t("c_treibertestdialog.r_harmlos")))
      info = QtWidgets.QLabel(txt + ("" if not self.schreib_art else
                                     _T.t("c_treibertestdialog.sicherung_vorher")))
      info.setWordWrap(True); l.addWidget(info)
      self.schreib_knopf = QtWidgets.QPushButton(_T.t("c_treibertestdialog.schreib_knopf"))
      self.schreib_knopf.setEnabled(bool(self.schreib_art)); self.schreib_knopf.clicked.connect(self.schreiben)
      l.addWidget(self.schreib_knopf, 0, QtCore.Qt.AlignLeft)
      self.schreib_text = QtWidgets.QPlainTextEdit(); self.schreib_text.setReadOnly(True); self.schreib_text.setMaximumHeight(150)
      l.addWidget(self.schreib_text)
      # Kurztest – nur ausdrücklich / short charge test – only on explicit request
      g = QtWidgets.QGroupBox(_T.t("c_treibertestdialog.kurz_gruppe"))
      f = QtWidgets.QFormLayout(g)
      self.kurz_ja = QtWidgets.QCheckBox(_T.t("c_treibertestdialog.kurz_ja"))
      f.addRow(self.kurz_ja)
      self.kurz_kanal = QtWidgets.QSpinBox(); self.kurz_kanal.setRange(1, max(1, int(self.co.b.kanaele))); f.addRow(_T.t("c_treibertestdialog.f_kanal"), self.kurz_kanal)
      self.kurz_typ = QtWidgets.QComboBox()
      for t in self.co.b.akkutypen:
         from .treiberdatei import AKKUTYP_APP
         self.kurz_typ.addItem(t["name"], AKKUTYP_APP.get(t.get("app")))
      f.addRow(_T.t("c_treibertestdialog.f_akkutyp"), self.kurz_typ)
      self.kurz_zellen = QtWidgets.QSpinBox(); self.kurz_zellen.setRange(1, 24); self.kurz_zellen.setValue(1); f.addRow(_T.t("c_treibertestdialog.f_zellen"), self.kurz_zellen)
      self.kurz_kap = QtWidgets.QDoubleSpinBox(); self.kurz_kap.setRange(0.1, 50); self.kurz_kap.setValue(1.0); self.kurz_kap.setSuffix(" Ah")
      f.addRow(_T.t("c_treibertestdialog.f_kapazitaet"), self.kurz_kap)
      self.kurz_sek = QtWidgets.QSpinBox(); self.kurz_sek.setRange(10, 120); self.kurz_sek.setValue(60); self.kurz_sek.setSuffix(" s")
      f.addRow(_T.t("c_treibertestdialog.f_dauer"), self.kurz_sek)
      self.kurz_knopf = QtWidgets.QPushButton(_T.t("c_treibertestdialog.kurz_knopf")); self.kurz_knopf.clicked.connect(self.kurz_start)
      self.kurz_knopf.setEnabled(bool(self.schreib_art))
      f.addRow(self.kurz_knopf)
      self.kurz_text = QtWidgets.QLabel(); self.kurz_text.setWordWrap(True); f.addRow(self.kurz_text)
      l.addWidget(g)
      l.addStretch(1)
      self.reiter.addTab(w, _T.t("c_treibertestdialog.r_schreiben"))

   def schreiben(self):
      """Nach Rückfrage: erst Gerätesicherung (falls möglich), dann Schreibtest im Gerätethread.
         After confirmation: first a device backup (if supported), then the write test in the device thread."""
      if QtWidgets.QMessageBox.question(self, _T.t("c_treibertestdialog.schreibtest"), _T.uebersetzen(TT.schreibtest_moeglich(self.co, self.sn)[1]) +
                                        _T.t("c_treibertestdialog.jetzt")) != QtWidgets.QMessageBox.Yes:
         return
      co = self.co
      ziel = os.path.join(self._ordner(), "%s Sicherung vor Treibertest %s.json" % (
         self.geraet.name.replace("/", "-"), datetime.datetime.now().strftime("%Y-%m-%d %H%M%S")))

      def arbeit():
         """Läuft im Gerätethread, nicht in der Oberfläche. / runs in the device thread, not in the UI."""
         t = []
         if co.b.kann("sicherung"):
            from . import geraetesicherung as GS
            s = GS.auslesen(co, sorted(self.geraet.kanaele))
            GS.speichern(s, ziel)
            t.append(_T.t("c_treibertestdialog.sicherung", pfad=ziel))
         else:
            t.append(_T.t("c_treibertestdialog.sicherung_nicht"))
         return t, TT.schreibtest(co, self.schreib_art, self.sn)

      def fertig(e):
         """Ergebnis der Schritte zeigen (✓/✗). / show the result of the steps (✓/✗)."""
         t, r = e
         self.schreib = r
         z = t + ["%s  %s" % ("✓" if ok else "✗", txt) for txt, ok in r["schritte"]]
         z.append(_T.t("c_treibertestdialog.ergebnis", text=_T.t("c_treibertestdialog.bestanden") if r["ok"] else _T.t("c_treibertestdialog.nicht_bestanden_gross")))
         self.schreib_text.setPlainText("\n".join(z))
         self._mitschnitt_zeigen()
      self._job(_T.t("c_treibertestdialog.job_schreiben", "de"), arbeit, fertig)

   def kurz_start(self):
      """Kurztest starten: nur mit Haken, bekanntem Akkutyp und Rückfrage; danach alle 2 s messen.
         Start the short test: only with the tick, a known battery type and confirmation; then measure every 2 s."""
      if not self.kurz_ja.isChecked():
         QtWidgets.QMessageBox.information(self, _T.t("c_treibertestdialog.kurztest"), _T.t("c_treibertestdialog.erst_haken")); return
      k = self.kurz_kanal.value(); typ = self.kurz_typ.currentData()
      if typ is None:
         QtWidgets.QMessageBox.warning(self, _T.t("c_treibertestdialog.kurztest"), _T.t("c_treibertestdialog.typ_ohne")); return
      i = TT.kurztest_strom(self.co, k, self.kurz_kap.value())
      if QtWidgets.QMessageBox.question(self, _T.t("c_treibertestdialog.kurztest"), _T.t("c_treibertestdialog.kurz_frage", kanal=k, sek=self.kurz_sek.value(), strom=TT._z(i), typ=self.kurz_typ.currentText(), zellen=self.kurz_zellen.value(), kap=TT._z(self.kurz_kap.value()))) != QtWidgets.QMessageBox.Yes:
         return
      # Mac-App 0.5.0: MC3000 über USB startet alle bereiten Schächte – eigene Rückfrage
      # MC3000 via USB starts all ready slots – separate question
      if hasattr(self.co, "start_rueckfrage"):
         t = self.co.start_rueckfrage(k, True)
         if t:
            if QtWidgets.QMessageBox.question(self, _T.t("c_treibertestdialog.kurztest"), t) != QtWidgets.QMessageBox.Yes:
               return
            self.co.usb_bestaetigen()
      self.kurz = dict(kanal=k, strom=i, sekunden=self.kurz_sek.value(), messungen=[], laeuft=False)

      def gestartet(strom):
         """Start bestätigt: die Zeit merken, erste Messung in 2 s. / start confirmed: note the time, first reading in 2 s."""
         self.kurz.update(laeuft=True, start=datetime.datetime.now())
         self.kurz_text.setText(_T.t("c_treibertestdialog.laeuft_mit", strom=TT._z(strom)))
         QtCore.QTimer.singleShot(2000, self._kurz_messen)
      self._job(_T.t("c_treibertestdialog.job_kurz_start", "de"),
                lambda: TT.kurztest_starten(self.co, k, typ, self.kurz_zellen.value(), self.kurz_kap.value()), gestartet)

   def _kurz_messen(self):
      """Eine Messung des Kurztests; stoppt nach Ablauf der Dauer oder wenn der Kanal nicht mehr aktiv ist.
         One short-test reading; stops when the time is up or the channel is no longer active."""
      if not self.kurz or not self.kurz.get("laeuft"):
         return

      def fertig(e):
         """Meßwert anhängen und anzeigen, dann weiter oder stoppen. / append and show the reading, then go on or stop."""
         st, m = e
         sek = (datetime.datetime.now() - self.kurz["start"]).total_seconds()
         self.kurz["messungen"].append([round(sek, 1), m[0], m[1], m[2]])
         self.kurz_text.setText("%d s: %s V, %s A%s" % (sek, TT._z(m[0] / 1000.0), TT._z(m[1] / 1000.0),
                                                       "" if st == KSTAT_AKTIV else _T.t("c_treibertestdialog.nicht_aktiv")))
         if sek >= self.kurz["sekunden"] or st != KSTAT_AKTIV:
            self._kurz_stopp()
         else:
            QtCore.QTimer.singleShot(2000, self._kurz_messen)
      self._job(_T.t("c_treibertestdialog.job_kurz_messen", "de"), lambda: TT.kurztest_messen(self.co, self.kurz["kanal"]), fertig)

   def _kurz_stopp(self):
      """Kurztest stoppen und prüfen, ob der Kanal wirklich steht (sonst deutliche Warnung).
         Stop the short test and check that the channel really stopped (otherwise a clear warning)."""
      self.kurz["laeuft"] = False

      def fertig(st):
         """Das Stopp-Ergebnis anzeigen. / show the stop result."""
         self.kurz["gestoppt"] = st != KSTAT_AKTIV
         self.kurz_text.setText(self.kurz_text.text() + (_T.t("c_treibertestdialog.gestoppt") if st != KSTAT_AKTIV else
                                                          _T.t("c_treibertestdialog.achtung")))
         self._mitschnitt_zeigen()
      self._job(_T.t("c_treibertestdialog.job_kurz_stopp", "de"), lambda: TT.kurztest_stoppen(self.co, self.kurz["kanal"]), fertig)

   # ------------------------------------------------------------------ Prüfpunkte
   def _reiter_punkte(self):
      """Reiter „Prüfpunkte“: offene Fragen aus der Treiberdatei mit Eingabefeld für die Antwort.
         Tab "check points": open questions from the driver file with an input field for the answer."""
      w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
      self.punkte = TT.pruefpunkte(self.co.b)
      info = QtWidgets.QLabel(_T.t("c_treibertestdialog.punkte_info") if self.punkte else _T.t("c_treibertestdialog.keine_punkte"))
      info.setWordWrap(True); l.addWidget(info)
      self.ptab = QtWidgets.QTableWidget(len(self.punkte), 4)
      self.ptab.setHorizontalHeaderLabels([_T.t("c_treibertestdialog." + s) for s in ("p_frage", "p_quellen", "p_app", "p_antwort")])
      self.ptab.verticalHeader().setVisible(False)
      self.ptab.horizontalHeader().setStretchLastSection(True)
      self.pfelder = {}
      # DE: Mac-App 0.9.3.1 (erster Windows-Test): Frage, Quellen und App-Wert stehen deutsch in der Treiberdatei;
      #     angezeigt in der Programmsprache (texte/<sprache>/uebersetzung_treiber0931.toml).
      # EN: 0.9.3.1 (first Windows test): question, sources and app value are German in the driver file; shown in
      #     the program language.
      u = _T.uebersetzen
      for r, p in enumerate(self.punkte):
         it = QtWidgets.QTableWidgetItem(u(p["frage"])); it.setToolTip(u(p["frage"])); self.ptab.setItem(r, 0, it)
         self.ptab.setItem(r, 1, QtWidgets.QTableWidgetItem(u(p.get("quellen", ""))))
         self.ptab.setItem(r, 2, QtWidgets.QTableWidgetItem(u(p.get("app", ""))))
         e = QtWidgets.QLineEdit(); self.ptab.setCellWidget(r, 3, e); self.pfelder[p["id"]] = e
      # Mac-App 0.9.4 (Mac-Bedientest): Spalte „Quellen“ breit genug, Text bricht um (war „Summenprüf…“)
      # 0.9.4: "sources" column wide enough, text wraps (was cut off)
      self.ptab.setColumnWidth(0, 360); self.ptab.setColumnWidth(1, 260); self.ptab.setColumnWidth(2, 160)
      self.ptab.setTextElideMode(QtCore.Qt.ElideNone)
      self.ptab.setWordWrap(True); self.ptab.resizeRowsToContents()
      l.addWidget(self.ptab)
      self.reiter.addTab(w, _T.t("c_treibertestdialog.r_punkte", n=len(self.punkte)))

   def antworten(self):
      return {i: (e.text().strip(), "") for i, e in self.pfelder.items()}

   # ------------------------------------------------------------------ Praxistest (Mac-App 0.9.2)
   def _reiter_praxis(self):
      """Reiter „Praxistest“: geführte Schritte mit „✋ Am Ladegerät: …“, je Schritt Start, automatische Prüfung der
      Rückmeldung, Beenden; jeder Schritt überspringbar; gesperrter Treiber → nur beobachten.
      tab "practical test": guided steps with "at the charger" lines; locked driver → observe only."""
      w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
      self.praxis_schreiben = PT.darf_schreiben(self.co, self.sn)
      info = QtWidgets.QLabel(_T.t("praxistest.erklaerung") if self.praxis_schreiben else
                              _T.t("praxistest.erklaerung_gesperrt"))
      info.setWordWrap(True); l.addWidget(info)
      f = QtWidgets.QFormLayout()
      self.p_kanal = QtWidgets.QSpinBox(); self.p_kanal.setRange(1, max(1, int(self.co.b.kanaele or 1)))
      f.addRow(_T.t("praxistest.kanal") + ":", self.p_kanal)
      self.p_typ = QtWidgets.QComboBox()
      from .treiberdatei import AKKUTYP_APP
      for t in self.co.b.akkutypen:
         code = AKKUTYP_APP.get(t.get("app"))
         if code is not None:
            self.p_typ.addItem(t["name"], code)
      f.addRow(_T.t("praxistest.akkutyp") + ":", self.p_typ)
      self.p_zellen = QtWidgets.QSpinBox(); self.p_zellen.setRange(1, 24); self.p_zellen.setValue(1)
      f.addRow(_T.t("praxistest.zellen") + ":", self.p_zellen)
      self.p_kap = QtWidgets.QDoubleSpinBox(); self.p_kap.setRange(0.1, 50); self.p_kap.setValue(1.0)
      self.p_kap.setSuffix(" Ah"); f.addRow(_T.t("praxistest.kapazitaet") + ":", self.p_kap)
      self.p_abziehen = QtWidgets.QCheckBox(_T.t("praxistest.abziehen"))
      self.p_abziehen.setEnabled(self.praxis_schreiben); f.addRow(self.p_abziehen)
      self.p_ja = QtWidgets.QCheckBox(_T.t("praxistest.bestaetigen")); f.addRow(self.p_ja)
      l.addLayout(f)
      self.p_anweisung = QtWidgets.QLabel(); self.p_anweisung.setWordWrap(True)
      self.p_anweisung.setStyleSheet("font-size: 14pt; font-weight: bold; padding: 4px")
      l.addWidget(self.p_anweisung)
      self.p_tab = QtWidgets.QTableWidget(0, 3)
      self.p_tab.setHorizontalHeaderLabels([_T.t("praxistest.spalte_schritt"), _T.t("praxistest.spalte_ergebnis"), ""])
      self.p_tab.verticalHeader().setVisible(False); self.p_tab.horizontalHeader().setStretchLastSection(True)
      l.addWidget(self.p_tab, 1)
      kn = QtWidgets.QHBoxLayout()
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      self.p_start = QtWidgets.QPushButton(_T.t("praxistest.knopf_starten")); self.p_start.clicked.connect(lambda *_: self.praxis_start())
      self.p_erledigt = QtWidgets.QPushButton(_T.t("praxistest.knopf_erledigt")); self.p_erledigt.clicked.connect(self.praxis_erledigt)
      self.p_ueber = QtWidgets.QPushButton(_T.t("praxistest.knopf_ueberspringen")); self.p_ueber.clicked.connect(self.praxis_ueberspringen)
      self.p_ab = QtWidgets.QPushButton(_T.t("praxistest.knopf_abbrechen")); self.p_ab.clicked.connect(lambda: self._praxis_abbrechen())
      for b in (self.p_start, self.p_erledigt, self.p_ueber, self.p_ab):
         kn.addWidget(b)
      kn.addStretch(1); l.addLayout(kn)
      self.p_status = QtWidgets.QLabel(); self.p_status.setWordWrap(True); l.addWidget(self.p_status)
      self.praxis_schritte, self.praxis_idx, self.praxis_lauf, self.praxis_laeufe = None, 0, None, []
      self.praxis_arbeit = False
      self.praxis_uhr = QtCore.QTimer(self); self.praxis_uhr.setInterval(1000)
      self.praxis_uhr.timeout.connect(self._praxis_tick)
      self._praxis_knoepfe()
      self.reiter.addTab(w, _T.t("praxistest.reiter"))

   def _praxis_knoepfe(self):
      """Knöpfe je nach Zustand freigeben. / enable the buttons depending on the state."""
      laeuft = self.praxis_lauf is not None and self.praxis_lauf.phase != "fertig"
      vorb = laeuft and self.praxis_lauf.s["art"] == "vorbereiten"
      fertig = self.praxis_schritte is not None and self.praxis_idx >= len(self.praxis_schritte)
      self.p_start.setEnabled(not laeuft and not fertig)
      self.p_erledigt.setEnabled(vorb)
      self.p_ueber.setEnabled(not fertig and self.praxis_schritte is not None)
      self.p_ab.setEnabled(laeuft)

   def _praxis_zeile(self, i, lauf=None, ergebnis=None):
      """Tabellenzeile i (Schritt, Ergebnis, Befunde) setzen. / set table row i."""
      s = self.praxis_schritte[i]
      erg = ergebnis or (lauf.ergebnis if lauf else "offen")
      self.p_tab.setItem(i, 0, QtWidgets.QTableWidgetItem(s["titel"]))
      self.p_tab.setItem(i, 1, QtWidgets.QTableWidgetItem(_T.t("praxistest.e_" + erg)))
      d = QtWidgets.QTableWidgetItem("; ".join(lauf.zeilen) if lauf else ""); d.setToolTip("\n".join(lauf.zeilen) if lauf else "")
      self.p_tab.setItem(i, 2, d)
      self.p_tab.resizeColumnsToContents()

   def _praxis_vorbereiten(self):
      """Beim ersten Start: Bestätigung prüfen, Schrittliste aufbauen. / first start: check confirmation, build steps."""
      if self.praxis_schritte is not None:
         return True
      if not self.p_ja.isChecked():
         self.p_status.setText(_T.t("praxistest.bitte_bestaetigen"))
         return False
      self.praxis_schritte = PT.schritte(self.co, self.sn, self.p_abziehen.isChecked())
      self.praxis_idx, self.praxis_laeufe = 0, []
      self.p_tab.setRowCount(len(self.praxis_schritte))
      for i in range(len(self.praxis_schritte)):
         self._praxis_zeile(i)
      for w in (self.p_kanal, self.p_typ, self.p_zellen, self.p_kap, self.p_abziehen):
         w.setEnabled(False)                           # Akku bleibt für alle Schritte gleich / same battery for all steps
      return True

   def praxis_start(self, ohne_frage=False):
      """Nächsten Schritt starten (schreibende Schritte nach Rückfrage mit den Werten). / start the next step."""
      if not self._praxis_vorbereiten() or self.praxis_idx >= len(self.praxis_schritte):
         self._praxis_knoepfe(); return
      s = self.praxis_schritte[self.praxis_idx]
      typ = self.p_typ.currentData()
      if typ is None:
         return
      lauf = PT.Lauf(s, self.p_kanal.value(), typ, self.p_zellen.value(), self.p_kap.value())
      if s["art"] in ("programm", "geraet_stopp", "abziehen") and not ohne_frage:
         i = PT.strom(self.co, self.p_kanal.value(), self.p_kap.value())
         frage = _T.t("praxistest.rueckfrage", kanal=self.p_kanal.value(), programm=PT.programmname(s["programm"]),
                      strom=PT._z(i), akkutyp=self.p_typ.currentText(), zellen=self.p_zellen.value(),
                      kapazitaet=PT._z(self.p_kap.value()))
         if QtWidgets.QMessageBox.question(self, _T.t("praxistest.titel"), frage) != QtWidgets.QMessageBox.Yes:
            return
         # MC3000 über USB startet alle bereiten Schächte – eigene Rückfrage / MC3000 via USB: separate question
         if hasattr(self.co, "start_rueckfrage"):
            t = self.co.start_rueckfrage(self.p_kanal.value(), True)
            if t:
               if QtWidgets.QMessageBox.question(self, _T.t("praxistest.titel"), t) != QtWidgets.QMessageBox.Yes:
                  return
               self.co.usb_bestaetigen()
      self.praxis_lauf = lauf
      self._praxis_anzeigen()
      if s["art"] != "vorbereiten":
         self.praxis_uhr.start()
         self._praxis_tick()                            # gleich der erste Schritt / first step right away
      self._praxis_knoepfe()

   def _praxis_anzeigen(self):
      """„✋ Am Ladegerät: …“ und die Tabellenzeile des laufenden Schritts auffrischen. / refresh the instruction."""
      l = self.praxis_lauf
      if l is None:
         self.p_anweisung.setText(""); return
      a = l.anweisung()
      self.p_anweisung.setText(_T.t("praxistest.am_geraet", text=a) if a else "")
      self._praxis_zeile(self.praxis_idx, l, None if l.phase == "fertig" else "laeuft")

   def _praxis_tick(self):
      """Taktgeber: einen kurzen Geräteschritt im Gerätethread, nie zwei gleichzeitig. / one short device step."""
      if self.praxis_arbeit or self.praxis_lauf is None:
         return
      lauf = self.praxis_lauf
      self.praxis_arbeit = True

      def arbeit():
         """Läuft im Gerätethread; Fehler kommen als Text zurück. / runs in the device thread."""
         try:
            return lauf.tick(self.co), ""
         except Exception as e:
            text = getattr(e, "value", None) or str(e)
            try:
               lauf.abbrechen(self.co)
            except Exception:
               # Mac-App 0.9.3.1: Sicherheitsabbruch mißlungen – Kanal könnte weiterlaufen: protokollieren und sagen
               # 0.9.3.1: safety stop failed – the channel may keep running: log it and say so
               _plog.exception("Praxistest: Sicherheitsabbruch mißlungen / safety stop failed")
               text = _T.t("aufr0931.praxis_abbruch_pruefen", text=text)
            return True, text

      def fertig(e):
         """Ergebnis übernehmen; fertiger Schritt → nächster wartet auf „Schritt starten“. / take the result."""
         self.praxis_arbeit = False
         ende, fehler = e
         if fehler:
            lauf.zeilen.append(_T.t("praxistest.d_fehler", text=fehler)); lauf.ergebnis = "fehler"; lauf.phase = "fertig"
         self._praxis_anzeigen()
         if ende:
            self._praxis_schritt_fertig()
      self._job(_T.t("praxistest.titel"), arbeit, fertig)

   def _praxis_schritt_fertig(self):
      """Schritt abschließen, zum nächsten weiterschalten, am Ende die Zusammenfassung. / finish the step."""
      self.praxis_uhr.stop()
      if self.praxis_lauf is not None:
         self.praxis_laeufe.append(self.praxis_lauf)
         self._praxis_zeile(self.praxis_idx, self.praxis_lauf)
      self.praxis_lauf = None
      self.praxis_idx += 1
      if self.praxis_idx >= len(self.praxis_schritte):
         self.p_anweisung.setText("")
         self.p_status.setText(PT.zusammenfassung(self.praxis_laeufe))
      else:
         self.p_status.setText("%s: %s" % (_T.t("praxistest.spalte_schritt"), self.praxis_schritte[self.praxis_idx]["titel"]))
      self._mitschnitt_zeigen()
      self._praxis_knoepfe()

   def praxis_erledigt(self):
      """„Erledigt“ beim Schritt Vorbereiten. / "done" for the prepare step."""
      if self.praxis_lauf is not None and self.praxis_lauf.erledigt():
         self._praxis_schritt_fertig()

   def praxis_ueberspringen(self):
      """Laufenden bzw. nächsten Schritt überspringen (von uns gestarteten Kanal vorher stoppen). / skip a step."""
      if not self._praxis_vorbereiten() or self.praxis_idx >= len(self.praxis_schritte):
         return
      lauf = self.praxis_lauf or PT.Lauf(self.praxis_schritte[self.praxis_idx], self.p_kanal.value(),
                                         self.p_typ.currentData(), self.p_zellen.value(), self.p_kap.value())
      self.praxis_lauf = lauf
      if lauf.gestartet:
         self.praxis_uhr.stop()
         self._job(_T.t("praxistest.titel"), lambda: lauf.ueberspringen(self.co),
                   lambda e: (self._praxis_anzeigen(), self._praxis_schritt_fertig()))
      else:
         lauf.ueberspringen()
         self._praxis_schritt_fertig()

   def _praxis_abbrechen(self, still=False):
      """Laufenden Schritt sofort abbrechen; ein von uns gestarteter Kanal wird gestoppt. / cancel the running step."""
      lauf = getattr(self, "praxis_lauf", None)
      if lauf is None:
         return
      try:
         self.praxis_uhr.stop()
      except (RuntimeError, AttributeError):
         pass
      if lauf.gestartet:
         self._job(_T.t("praxistest.titel"), lambda: lauf.abbrechen(self.co),
                   (lambda e: None) if still else (lambda e: (self._praxis_anzeigen(), self._praxis_schritt_fertig())))
      else:
         lauf.abbrechen(self.co)
         if not still:
            self._praxis_schritt_fertig()

   def _praxis_bericht(self):
      """Abschnitt „praxistest“ für den Bericht (nur, wenn mindestens ein Schritt gelaufen ist). / report section."""
      laeufe = list(getattr(self, "praxis_laeufe", []) or [])
      if not laeufe:
         return None
      i = PT.strom(self.co, self.p_kanal.value(), self.p_kap.value())
      return PT.bericht(self.p_kanal.value(), self.p_typ.currentData() or 0, self.p_zellen.value(), self.p_kap.value(),
                        i, self.praxis_schreiben, laeufe)

   # ------------------------------------------------------------------ Mitschnitt
   def _reiter_mitschnitt(self):
      """Reiter „Mitschnitt“: Rohverkehr mit dem Gerät in fester Schrift. / tab "trace": raw traffic with the
         device in a fixed-width font."""
      w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
      self.mtext = QtWidgets.QPlainTextEdit(); self.mtext.setReadOnly(True)
      f = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont); self.mtext.setFont(f)
      # Mac-App 0.9.4 (Mac-Bedientest): leer nicht ohne Erklärung / not empty without an explanation
      self.mtext.setPlaceholderText(_T.t("c_treibertestdialog.mitschnitt_leer"))
      l.addWidget(self.mtext)
      self.reiter.addTab(w, _T.t("c_treibertestdialog.r_mitschnitt"))
      # beim Öffnen des Reiters auffrischen / refresh when the tab is opened
      self.reiter.currentChanged.connect(lambda i, w=w: self._mitschnitt_zeigen() if self.reiter.widget(i) is w else None)

   def _mitschnitt_zeigen(self):
      """Letzte 3000 Mitschnitt-Einträge zeigen; die Seriennummer wird dabei geschwärzt.
         Show the last 3000 trace entries; the serial number is blacked out."""
      # Mac-App 0.9.4: nach dem Schließen (späte Rückmeldung eines Auftrags) die Hülle nicht wieder anlegen
      # 0.9.4: after closing (late callback of a job) do not put the wrapper back
      if getattr(self, "_beendet", False):
         return
      m = TT.mitschnitt_an(self.co)
      if m is None:
         self.mtext.setPlaceholderText(_T.t("c_treibertestdialog.mitschnitt_nicht_moeglich"))
      elif m.eintraege:
         self.mtext.setPlainText("\n".join("%s %s %s" % (datetime.datetime.fromtimestamp(z).strftime("%H:%M:%S.%f")[:-3], r,
                                                          TT.hexascii(TT.schwaerzen(x, self.sn))) for z, r, x in m.eintraege[-3000:]))

   # ------------------------------------------------------------------ Bericht
   def _ordner(self):
      """Ordner „Treibertests“ im Datenordner (wird angelegt). / folder "Treibertests" in the data folder (created)."""
      from . import plattform
      o = os.path.join(plattform.daten_ordner(), "Treibertests")
      os.makedirs(o, exist_ok=True)
      return o

   def _bericht(self):
      """Bericht aus allen Reitern zusammenstellen (Seriennummer geschwärzt). / build the report from all tabs
         (serial number blacked out)."""
      return TT.bericht(self.co, self.ergebnisse, self.urteile(), self.schreib, self.kurz and {
         k: v for k, v in self.kurz.items() if k in ("kanal", "strom", "sekunden", "messungen", "gestoppt")},
                        self.antworten(), True, self.sn, praxis=self._praxis_bericht())

   def speichern(self, ohne_frage=False):
      """Bericht speichern und die Urteile lokal vermerken (der Treiber bleibt unverändert); liefert den Pfad.
         Save the report and note the verdicts locally (the driver stays unchanged); returns the path."""
      if not self.ergebnisse:
         QtWidgets.QMessageBox.information(self, _T.t("vm093g.dlg_treibertest"), _T.t("c_treibertestdialog.erst_lesen")); return ""
      d = self._bericht()
      vorschlag = os.path.join(self._ordner(), "%s %s%s" % (self.co.b.schluessel, d["datum"], TT.ENDUNG))
      # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ / two buttons
      from .speichern import speichern_unter, oeffnen_falls
      pfad, oeffnen = (vorschlag, False) if ohne_frage else speichern_unter(
         self, _T.t("vm093g.dlg_treibertest_speichern"), vorschlag, _T.t("c_treibertestdialog.filter", endung=TT.ENDUNG), TT.ENDUNG)
      if not pfad:
         return ""
      with open(pfad, "w", encoding="utf-8") as f:
         f.write(TT.bericht_text(d))
      n = TT.bestaetigungen_speichern(d)
      self.pfad = pfad
      self.status.setText(_T.t("c_treibertestdialog.gespeichert", pfad=pfad, n=n))
      oeffnen_falls(pfad, oeffnen)
      return pfad

   def weitergeben(self, wie):
      """Gespeicherten Bericht teilen oder per Mail weitergeben. / share the saved report or pass it on by mail."""
      pfad = self.pfad or self.speichern(True)
      if pfad:
         from . import einreichen
         einreichen.teilen_oder_mailen(self, self, "treibertest", [pfad], wie)

   def kopieren(self):
      """Mac-App 0.9.2: Ergebnis als ein Text (ohne persönliche Daten) in die Zwischenablage – für vergleichbare
         Rückmeldungen in Forum, Issue oder Mail. / 0.9.2: result as one text (no personal data) to the clipboard."""
      text = TT.kurzmeldung(self._bericht())
      QtWidgets.QApplication.clipboard().setText(text)
      self.status.setText(_T.t("c_treibertestdialog.zwischenablage"))
      return text

   def einreichen(self):
      """Bericht prüfen und nach Rückfrage das vorausgefüllte GitHub-Formular öffnen; hochgeladen wird nichts.
         Check the report and, after confirmation, open the prefilled GitHub form; nothing is uploaded."""
      pfad = self.pfad or self.speichern(True)
      if not pfad:
         return
      from . import einreichen
      text = open(pfad, encoding="utf-8").read()
      fehler = TT.bericht_pruefen(text)
      if fehler:
         QtWidgets.QMessageBox.warning(self, _T.t("c_treibertestdialog.einreichen"), "\n".join(fehler)); return
      d = self._bericht()
      u = [v for v, _ in self.urteile().values()]
      zus = _T.t("c_treibertestdialog.zus", "de") % (u.count("ok"), u.count("falsch"), u.count("unklar"), u.count(""))
      if self.schreib:
         zus += _T.t("c_treibertestdialog.zus_schreib", "de") % (_T.t("c_treibertestdialog.bestanden", "de") if self.schreib["ok"] else _T.t("praxistest.e_fehler", "de"))
      zus += _T.t("c_treibertestdialog.zus_punkte", "de") % sum(1 for a, _ in self.antworten().values() if a)
      url, zu_lang, _ = einreichen.issue_url("treibertest", _T.t("c_treibertestdialog.issue_titel", "de") % (self.co.b.name, d["geraet"]["firmware"]),
                                             dict(geraet="%s (%s)" % (self.co.b.name, self.co.b.schluessel),
                                                  firmware=d["geraet"]["firmware"], zusammenfassung=zus, datei=text))
      t = _T.t("c_treibertestdialog.einreichen_frage")
      if zu_lang:
         QtWidgets.QApplication.clipboard().setText(text)
         t += _T.t("c_treibertestdialog.zu_gross")
      if QtWidgets.QMessageBox.question(self, _T.t("c_treibertestdialog.einreichen"), t) == QtWidgets.QMessageBox.Yes:
         QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromEncoded(url.encode("ascii")))


def dialog(geraet):
   """Mac-App 0.5.0: nicht-modal; je Gerät ein Treibertest. / non-modal; one driver test per device."""
   from . import fenster
   return fenster.zeigen("treibertest:%s" % geraet.name, lambda: TreibertestDialog(geraet))
