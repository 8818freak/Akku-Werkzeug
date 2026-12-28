# -*- coding: utf-8 -*-
# Mac-App 3.9: Oberfläche des Treibertestmodus (Ablauf: treibertest.py). Alle Gerätezugriffe laufen als Auftrag im
# Gerätethread; die laufende Meßwertabfrage ist während des Tests angehalten.
# Mac app 3.9: UI of the driver test mode (logic: treibertest.py). All device accesses run as jobs in the device
# thread; the regular measurement polling is paused during the test.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import os

from PySide6 import QtCore, QtGui, QtWidgets

from .alccore import *
from . import treibertest as TT
from . import praxistest as PT          # Mac-App 0.9.2: geführter Praxistest / guided practical test
from . import texte as _T

URTEIL_WAHL = [("offen", ""), ("stimmt", "ok"), ("falsch", "falsch"), ("weiß nicht", "unklar")]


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
      self.setWindowTitle("Treibertest – %s (%s)" % (geraet.name, self.co.b.name))
      self.resize(1000, 700)
      lay = QtWidgets.QVBoxLayout(self)
      kopf = QtWidgets.QLabel(
         "Der Treibertest fragt alle Lesebefehle des Ladetreibers ab und zeigt Rohdaten und Deutung nebeneinander. "
         "Bitte jeden Wert mit der Anzeige am Gerät vergleichen. Geschrieben wird nur im Reiter „Schreibtest“ und nur "
         "mit Freigabe; Lade- oder Entladevorgänge startet der Test nur, wenn Sie den Kurztest ausdrücklich wählen. "
         "Während des Tests ruht die normale Meßwertabfrage.")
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
         l = QtWidgets.QLabel("Bisher " + bt + "."); l.setStyleSheet("color: gray"); lay.addWidget(l)
      self.reiter = QtWidgets.QTabWidget(); lay.addWidget(self.reiter, 1)
      self._reiter_lesen(); self._reiter_schreiben(); self._reiter_punkte(); self._reiter_mitschnitt()
      self._reiter_praxis()
      kn = QtWidgets.QHBoxLayout()
      # Mac-App 0.9.3: speichern() ohne das Häkchen-Argument von clicked / without the checked argument of clicked
      for text, fn in (("Bericht speichern …", lambda: self.speichern()), ("Teilen …", lambda: self.weitergeben("teilen")),
                       ("Per Mail …", lambda: self.weitergeben("mail")), ("Einreichen …", self.einreichen),
                       ("Als Text kopieren", self.kopieren)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); kn.addWidget(b)
      kn.addStretch(1)
      zu = QtWidgets.QPushButton("Schließen"); zu.clicked.connect(self.accept); kn.addWidget(zu)
      lay.addLayout(kn)
      # Mac-App 0.4.1: was „Bericht speichern“ umfaßt / what the report contains
      hw = QtWidgets.QLabel("Gespeichert wird, was bisher gemacht wurde; nicht durchgeführte Teile (Schreibtest, "
                            "Kurztest) werden weggelassen.")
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
         geraet.show_message("Abfrage pausiert – Treibertest läuft")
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
         self.geraet.resume_commthread()
         self.geraet.treibertest = None
         try:
            self.geraet.kopf_zeigen()
            self.geraet.show_message("Abfrage läuft wieder")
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
         if QtWidgets.QMessageBox.question(self, "Treibertest", "Bericht des Treibertests speichern?",
                                           QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                                           QtWidgets.QMessageBox.Yes) == QtWidgets.QMessageBox.Yes:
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
      self.lese_knopf = QtWidgets.QPushButton("Alle Lesebefehle abfragen"); self.lese_knopf.clicked.connect(self.lesen)
      k.addWidget(self.lese_knopf)
      alle = QtWidgets.QPushButton("Alle offenen auf „stimmt“"); alle.clicked.connect(lambda: self._alle("ok")); k.addWidget(alle)
      # Mac-App 0.4.1: alle Felder eines Kanals auf einmal bestätigen / confirm all fields of one channel at once
      k.addSpacing(16)
      self.kanal_wahl = QtWidgets.QComboBox()
      for n in range(1, max(1, int(getattr(self.co.b, "kanaele", 1) or 1)) + 1):
         self.kanal_wahl.addItem("Kanal %d" % n, n)
      k.addWidget(self.kanal_wahl)
      ueb = QtWidgets.QPushButton("Alle angezeigten Werte stimmen mit dem Display überein")
      ueb.setToolTip("Setzt alle Felder des gewählten Kanals auf „stimmt“ – außer denen, die Sie schon auf „falsch“ "
                     "gestellt haben. Einzelne Felder bleiben danach änderbar.")
      ueb.clicked.connect(lambda: self.kanal_bestaetigen(self.kanal_wahl.currentData()))
      k.addWidget(ueb)
      k.addStretch(1); l.addLayout(k)
      self.tab = QtWidgets.QTableWidget(0, 6)
      self.tab.setHorizontalHeaderLabels(["Befehl", "Feld", "Deutung", "Rohdaten (gesendet → empfangen)", "Urteil", "Bemerkung"])
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      l.addWidget(self.tab)
      self.reiter.addTab(w, "1. Lesetest")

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
            self.status.setText("%d Lesebefehle abgefragt, %d Felder – bitte mit dem Gerät vergleichen." % (
               len(self.ergebnisse), len(self.zeilen)))
            self._mitschnitt_zeigen()
            return
         self._job("Treibertest: %s" % schritte[i]["titel"], lambda: TT.schritt_ausfuehren(self.co, schritte[i], self.sn),
                   lambda e: (self._zeigen(e), naechster(i + 1)))
      naechster(0)

   def _zeigen(self, e):
      """Ergebnis eines Lesebefehls als Tabellenzeilen (je Feld) mit Rohdaten und früherem Urteil.
         Result of one read command as table rows (one per field) with raw data and the earlier verdict."""
      self.ergebnisse.append(e)
      roh = "%s → %s" % (TT.hexascii(e["tx"]) or "–", TT.hexascii(e["rx"]) or "(aus vorheriger Antwort)")
      felder = list(e["felder"]) or [(e["id"], e["titel"], "")]
      bisher = TT.bestaetigungen(self.co.b.schluessel)
      for fid, name, deut in felder:
         r = self.tab.rowCount(); self.tab.insertRow(r)
         self.tab.setItem(r, 0, QtWidgets.QTableWidgetItem(e["befehl"]))
         it = QtWidgets.QTableWidgetItem(name); it.setToolTip("Vergleichen mit: %s" % (e.get("vergleich") or "Geräteanzeige"))
         self.tab.setItem(r, 1, it)
         self.tab.setItem(r, 2, QtWidgets.QTableWidgetItem(("Fehler: " + e["fehler"]) if e["fehler"] else str(deut)))
         ri = QtWidgets.QTableWidgetItem(roh[:80] + ("…" if len(roh) > 80 else "")); ri.setToolTip(roh)
         self.tab.setItem(r, 3, ri)
         cb = QtWidgets.QComboBox()
         for t, v in URTEIL_WAHL:
            cb.addItem(t, v)
         if fid in bisher:
            cb.setToolTip("Früher: %s (%s)" % (TT.URTEILE.get(bisher[fid]["urteil"], bisher[fid]["urteil"]), bisher[fid].get("datum", "")))
         self.tab.setCellWidget(r, 4, cb)
         bem = QtWidgets.QLineEdit(); self.tab.setCellWidget(r, 5, bem)
         self.zeilen.append((fid, cb, bem))
      self.tab.resizeColumnsToContents()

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
      self.status.setText("Kanal %d: %d Felder auf „stimmt“ gesetzt." % (kanal, n))
      return n

   def _geraet_kopf_setzen(self):
      """Kopfzeile: Treiber, gemeldete Kennung/Firmware, Kanalzahl und Anschluß.
         Header line: driver, reported id/firmware, number of channels and port."""
      b = self.co.b
      # DE: Mac-App 0.9.3: jedes Teilstück in der Programmsprache / EN: 0.9.3: every piece in the program language
      u = _T.uebersetzen
      teile = [u("Angeschlossen: %s" % b.name)]
      kenn = fw = ""
      for e in self.ergebnisse:
         for f in e.get("felder") or []:
            if f[0] == "kennung": kenn = f[2]
            if f[0] == "version": fw = f[2]
      if kenn or fw:
         teile.append(u("meldet sich als „%s“" % (kenn or "?")) + ((u(", Firmware %s" % fw)) if fw else ""))
      port = getattr(self.co, "port", "") or getattr(self.geraet, "port", "") or ""
      zeile2 = u("Treiber %s · %d Kanal/Kanäle" % (b.schluessel, int(getattr(b, "kanaele", 1) or 1))) + (
         u(" · Anschluß %s" % port) if isinstance(port, str) and port else "")
      self.geraet_kopf.setText("%s<br><span style='font-size: 11pt; font-weight: normal'>%s</span>" % (" – ".join(teile), zeile2))

   def urteile(self):
      return {fid: (cb.currentData() or "", bem.text().strip()) for fid, cb, bem in self.zeilen}

   # ------------------------------------------------------------------ Schreibtest
   def _reiter_schreiben(self):
      """Reiter „Schreibtest“: harmloser Schreibtest und Kurztest, beide nur, wenn der Treiber es erlaubt.
         Tab "write test": harmless write test and short charge test, both only if the driver allows it."""
      w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
      self.schreib_art, txt = TT.schreibtest_moeglich(self.co, self.sn)
      l.addWidget(QtWidgets.QLabel("<b>Harmloser Schreibtest</b>"))
      info = QtWidgets.QLabel(txt + ("" if not self.schreib_art else
                                     " Vorher wird automatisch eine Gerätesicherung angelegt, wenn das Gerät sie unterstützt."))
      info.setWordWrap(True); l.addWidget(info)
      self.schreib_knopf = QtWidgets.QPushButton("Sicherung anlegen und Schreibtest starten")
      self.schreib_knopf.setEnabled(bool(self.schreib_art)); self.schreib_knopf.clicked.connect(self.schreiben)
      l.addWidget(self.schreib_knopf, 0, QtCore.Qt.AlignLeft)
      self.schreib_text = QtWidgets.QPlainTextEdit(); self.schreib_text.setReadOnly(True); self.schreib_text.setMaximumHeight(150)
      l.addWidget(self.schreib_text)
      # Kurztest – nur ausdrücklich / short charge test – only on explicit request
      g = QtWidgets.QGroupBox("Kurzer Ladetest mit kleinem Strom (nur auf ausdrücklichen Wunsch)")
      f = QtWidgets.QFormLayout(g)
      self.kurz_ja = QtWidgets.QCheckBox("Ja, ich möchte einen kurzen Ladetest starten. Ein passender Akku ist eingelegt.")
      f.addRow(self.kurz_ja)
      self.kurz_kanal = QtWidgets.QSpinBox(); self.kurz_kanal.setRange(1, max(1, int(self.co.b.kanaele))); f.addRow("Kanal:", self.kurz_kanal)
      self.kurz_typ = QtWidgets.QComboBox()
      for t in self.co.b.akkutypen:
         from .treiberdatei import AKKUTYP_APP
         self.kurz_typ.addItem(t["name"], AKKUTYP_APP.get(t.get("app")))
      f.addRow("Akkutyp:", self.kurz_typ)
      self.kurz_zellen = QtWidgets.QSpinBox(); self.kurz_zellen.setRange(1, 24); self.kurz_zellen.setValue(1); f.addRow("Zellen:", self.kurz_zellen)
      self.kurz_kap = QtWidgets.QDoubleSpinBox(); self.kurz_kap.setRange(0.1, 50); self.kurz_kap.setValue(1.0); self.kurz_kap.setSuffix(" Ah")
      f.addRow("Nennkapazität:", self.kurz_kap)
      self.kurz_sek = QtWidgets.QSpinBox(); self.kurz_sek.setRange(10, 120); self.kurz_sek.setValue(60); self.kurz_sek.setSuffix(" s")
      f.addRow("Dauer:", self.kurz_sek)
      self.kurz_knopf = QtWidgets.QPushButton("Kurztest starten"); self.kurz_knopf.clicked.connect(self.kurz_start)
      self.kurz_knopf.setEnabled(bool(self.schreib_art))
      f.addRow(self.kurz_knopf)
      self.kurz_text = QtWidgets.QLabel(); self.kurz_text.setWordWrap(True); f.addRow(self.kurz_text)
      l.addWidget(g)
      l.addStretch(1)
      self.reiter.addTab(w, "2. Schreibtest")

   def schreiben(self):
      """Nach Rückfrage: erst Gerätesicherung (falls möglich), dann Schreibtest im Gerätethread.
         After confirmation: first a device backup (if supported), then the write test in the device thread."""
      if QtWidgets.QMessageBox.question(self, "Schreibtest", TT.schreibtest_moeglich(self.co, self.sn)[1] +
                                        "\n\nJetzt ausführen?") != QtWidgets.QMessageBox.Yes:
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
            t.append("Gerätesicherung: %s" % ziel)
         else:
            t.append("Gerätesicherung: vom Gerät nicht unterstützt (der Test stellt den Wert selbst zurück)")
         return t, TT.schreibtest(co, self.schreib_art, self.sn)

      def fertig(e):
         """Ergebnis der Schritte zeigen (✓/✗). / show the result of the steps (✓/✗)."""
         t, r = e
         self.schreib = r
         z = t + ["%s  %s" % ("✓" if ok else "✗", txt) for txt, ok in r["schritte"]]
         z.append("Ergebnis: %s" % ("bestanden" if r["ok"] else "NICHT bestanden – bitte Gerät prüfen; Sicherung siehe oben"))
         self.schreib_text.setPlainText("\n".join(z))
         self._mitschnitt_zeigen()
      self._job("Treibertest: Schreibtest", arbeit, fertig)

   def kurz_start(self):
      """Kurztest starten: nur mit Haken, bekanntem Akkutyp und Rückfrage; danach alle 2 s messen.
         Start the short test: only with the tick, a known battery type and confirmation; then measure every 2 s."""
      if not self.kurz_ja.isChecked():
         QtWidgets.QMessageBox.information(self, "Kurztest", "Bitte zuerst ausdrücklich bestätigen (Haken setzen)."); return
      k = self.kurz_kanal.value(); typ = self.kurz_typ.currentData()
      if typ is None:
         QtWidgets.QMessageBox.warning(self, "Kurztest", "Akkutyp ohne Zuordnung in der App."); return
      i = TT.kurztest_strom(self.co, k, self.kurz_kap.value())
      if QtWidgets.QMessageBox.question(self, "Kurztest", "Kanal %d %d s lang mit %s A laden (%s, %d Zelle(n), %s Ah)?" % (
            k, self.kurz_sek.value(), TT._z(i), self.kurz_typ.currentText(), self.kurz_zellen.value(),
            TT._z(self.kurz_kap.value()))) != QtWidgets.QMessageBox.Yes:
         return
      # Mac-App 0.5.0: MC3000 über USB startet alle bereiten Schächte – eigene Rückfrage
      # MC3000 via USB starts all ready slots – separate question
      if hasattr(self.co, "start_rueckfrage"):
         t = self.co.start_rueckfrage(k, True)
         if t:
            if QtWidgets.QMessageBox.question(self, "Kurztest", t) != QtWidgets.QMessageBox.Yes:
               return
            self.co.usb_bestaetigen()
      self.kurz = dict(kanal=k, strom=i, sekunden=self.kurz_sek.value(), messungen=[], laeuft=False)

      def gestartet(strom):
         """Start bestätigt: die Zeit merken, erste Messung in 2 s. / start confirmed: note the time, first reading in 2 s."""
         self.kurz.update(laeuft=True, start=datetime.datetime.now())
         self.kurz_text.setText("läuft mit %s A …" % TT._z(strom))
         QtCore.QTimer.singleShot(2000, self._kurz_messen)
      self._job("Treibertest: Kurztest starten",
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
                                                       "" if st == KSTAT_AKTIV else " – Kanal nicht mehr aktiv"))
         if sek >= self.kurz["sekunden"] or st != KSTAT_AKTIV:
            self._kurz_stopp()
         else:
            QtCore.QTimer.singleShot(2000, self._kurz_messen)
      self._job("Treibertest: Kurztest messen", lambda: TT.kurztest_messen(self.co, self.kurz["kanal"]), fertig)

   def _kurz_stopp(self):
      """Kurztest stoppen und prüfen, ob der Kanal wirklich steht (sonst deutliche Warnung).
         Stop the short test and check that the channel really stopped (otherwise a clear warning)."""
      self.kurz["laeuft"] = False

      def fertig(st):
         """Das Stopp-Ergebnis anzeigen. / show the stop result."""
         self.kurz["gestoppt"] = st != KSTAT_AKTIV
         self.kurz_text.setText(self.kurz_text.text() + ("\nGestoppt." if st != KSTAT_AKTIV else "\nACHTUNG: Kanal meldet noch aktiv – bitte am Gerät stoppen!"))
         self._mitschnitt_zeigen()
      self._job("Treibertest: Kurztest stoppen", lambda: TT.kurztest_stoppen(self.co, self.kurz["kanal"]), fertig)

   # ------------------------------------------------------------------ Prüfpunkte
   def _reiter_punkte(self):
      """Reiter „Prüfpunkte“: offene Fragen aus der Treiberdatei mit Eingabefeld für die Antwort.
         Tab "check points": open questions from the driver file with an input field for the answer."""
      w = QtWidgets.QWidget(); l = QtWidgets.QVBoxLayout(w)
      self.punkte = TT.pruefpunkte(self.co.b)
      info = QtWidgets.QLabel("Offene Punkte aus der Treiberdatei: Hier widersprechen sich die Quellen. Die App nimmt bis "
                              "zur Klärung den vorsichtigeren Wert (Spalte „App“). Bitte am Gerät prüfen und die Antwort "
                              "eintragen." if self.punkte else "Dieser Treiber nennt keine offenen Prüfpunkte.")
      info.setWordWrap(True); l.addWidget(info)
      self.ptab = QtWidgets.QTableWidget(len(self.punkte), 4)
      self.ptab.setHorizontalHeaderLabels(["Frage", "Quellen", "App", "Ihre Antwort"])
      self.ptab.verticalHeader().setVisible(False)
      self.ptab.horizontalHeader().setStretchLastSection(True)
      self.pfelder = {}
      for r, p in enumerate(self.punkte):
         it = QtWidgets.QTableWidgetItem(p["frage"]); it.setToolTip(p["frage"]); self.ptab.setItem(r, 0, it)
         self.ptab.setItem(r, 1, QtWidgets.QTableWidgetItem(p.get("quellen", "")))
         self.ptab.setItem(r, 2, QtWidgets.QTableWidgetItem(p.get("app", "")))
         e = QtWidgets.QLineEdit(); self.ptab.setCellWidget(r, 3, e); self.pfelder[p["id"]] = e
      self.ptab.setColumnWidth(0, 420); self.ptab.setWordWrap(True); self.ptab.resizeRowsToContents()
      l.addWidget(self.ptab)
      self.reiter.addTab(w, "3. Prüfpunkte (%d)" % len(self.punkte))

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
            try:
               lauf.abbrechen(self.co)
            except Exception:
               pass
            return True, getattr(e, "value", None) or str(e)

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
      except Exception:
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
      l.addWidget(self.mtext)
      self.reiter.addTab(w, "4. Mitschnitt")

   def _mitschnitt_zeigen(self):
      """Letzte 3000 Mitschnitt-Einträge zeigen; die Seriennummer wird dabei geschwärzt.
         Show the last 3000 trace entries; the serial number is blacked out."""
      m = TT.mitschnitt_an(self.co)
      if m:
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
         QtWidgets.QMessageBox.information(self, "Treibertest", "Bitte zuerst den Lesetest ausführen."); return ""
      d = self._bericht()
      vorschlag = os.path.join(self._ordner(), "%s %s%s" % (self.co.b.schluessel, d["datum"], TT.ENDUNG))
      # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ / two buttons
      from .speichern import speichern_unter, oeffnen_falls
      pfad, oeffnen = (vorschlag, False) if ohne_frage else speichern_unter(
         self, "Treibertest speichern", vorschlag, "Treibertest (*%s)" % TT.ENDUNG, TT.ENDUNG)
      if not pfad:
         return ""
      with open(pfad, "w", encoding="utf-8") as f:
         f.write(TT.bericht_text(d))
      n = TT.bestaetigungen_speichern(d)
      self.pfad = pfad
      self.status.setText("Gespeichert: %s · %d Urteile lokal vermerkt (der Treiber selbst bleibt unverändert)." % (pfad, n))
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
      self.status.setText("In der Zwischenablage: Kurzfassung des Treibertests (ohne persönliche Daten).")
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
         QtWidgets.QMessageBox.warning(self, "Einreichen", "\n".join(fehler)); return
      d = self._bericht()
      u = [v for v, _ in self.urteile().values()]
      zus = "stimmt %d · falsch %d · weiß nicht %d · offen %d" % (u.count("ok"), u.count("falsch"), u.count("unklar"), u.count(""))
      if self.schreib:
         zus += " · Schreibtest %s" % ("bestanden" if self.schreib["ok"] else "nicht bestanden")
      zus += " · Prüfpunkte beantwortet: %d" % sum(1 for a, _ in self.antworten().values() if a)
      url, zu_lang, _ = einreichen.issue_url("treibertest", "Treibertest: %s %s" % (self.co.b.name, d["geraet"]["firmware"]),
                                             dict(geraet="%s (%s)" % (self.co.b.name, self.co.b.schluessel),
                                                  firmware=d["geraet"]["firmware"], zusammenfassung=zus, datei=text))
      t = ("Das Programm lädt nichts hoch. Es öffnet nach Rückfrage das vorausgefüllte Formular „Treibertest einreichen“ "
           "im Browser; abschicken müssen Sie es selbst (GitHub-Konto nötig).\n\nJetzt öffnen?")
      if zu_lang:
         QtWidgets.QApplication.clipboard().setText(text)
         t += "\n\nDer Bericht ist zu groß für die Adresse und liegt in der Zwischenablage – im Formular einfügen oder anhängen."
      if QtWidgets.QMessageBox.question(self, "Einreichen", t) == QtWidgets.QMessageBox.Yes:
         QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromEncoded(url.encode("ascii")))


def dialog(geraet):
   """Mac-App 0.5.0: nicht-modal; je Gerät ein Treibertest. / non-modal; one driver test per device."""
   from . import fenster
   return fenster.zeigen("treibertest:%s" % geraet.name, lambda: TreibertestDialog(geraet))
