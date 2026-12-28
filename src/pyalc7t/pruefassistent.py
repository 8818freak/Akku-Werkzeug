# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später), Version 3.1:
# Prüfassistent „Genauigkeit prüfen“. Führt Schritt für Schritt durch den Vergleich der Gerätemeßwerte
# (Spannung, Nullpunkt, Lade- und Entladestrom je Kanal) mit einem Referenzmeßgerät und schreibt ein
# Prüfprotokoll als PDF. Die Schritte und Toleranzen stehen in der Treiberdatei ([pruefung]).
# WICHTIG: Der Assistent liest nur Meßwerte (m/w-Befehl, Kanalstatus). Er löst KEINEN Abgleich aus und
# schreibt keine Abgleichwerte – abgleichen kann man nur im Abgleichmenü des Geräts.
#
# Mac app extension to pyalc7t (GPLv2 or later), version 3.1:
# Accuracy check assistant. Guides step by step through comparing the device readings (voltage, zero
# point, charge and discharge current per channel) with a reference meter and writes a test record PDF.
# Steps and tolerances come from the driver file ([pruefung]).
# IMPORTANT: the assistant only reads measurements. It does NOT start a calibration and writes no
# calibration values – calibration is only possible in the device's own calibration menu.
#
import datetime
import re
import html as _html
import os
import time

from .alccore import KSTAT_AKTIV, APP_NAME, MAC_VERSION

ARTEN_TEXT = {"spannung": "Spannung", "nullstrom": "Nullpunkt Strom", "laden": "Ladestrom", "entladen": "Entladestrom"}


def _T():
   from . import texte as T
   return T


def _z(x, n=3, sp=None):
   """Mac-App 0.9.2: Zahl mit dem Dezimalzeichen der Sprache (Vorgabe: Programmsprache; Deutsch Komma).
   Mac app 0.9.2: number with the decimal sign of the language (default: program language; German comma)."""
   T = _T()
   return T.Zahl(x, n).text(sp or T.sprache())


def _u(text, sp=None):
   """Mac-App 0.9.2: Anzeige-Text in die Sprache (Deutsch bleibt; sonst Übersetzungstabelle).
   Mac app 0.9.2: display text into the language (German stays; otherwise translation table)."""
   return _T().uebersetzen(text, sp)


# Mac-App 0.9.2: Ströme über diesem Wert in „A“ sind fast sicher als mA gemeint → Rückfrage statt stiller Umrechnung.
# Mac app 0.9.2: currents above this value in "A" are almost surely meant as mA → ask instead of converting silently.
STROM_ZWEIFEL_A = 20.0


def referenz_strom(wert, einheit, schritt=None):
   """Mac-App 0.9.2: Referenzstrom aus Eingabe und GEWÄHLTER Einheit („A“ oder „mA“) in Ampere umrechnen.
   Nichts wird mehr still geraten: liefert (ampere, zweifel). zweifel=True, wenn der Wert in der gewählten Einheit
   unplausibel ist (in A über 20 A bzw. weit über dem Prüfbereich, in mA unter einem Tausendstel des Prüfbereichs) –
   dann fragt der Dialog nach, statt umzurechnen.
   Mac app 0.9.2: convert the reference current from input and the CHOSEN unit ("A" or "mA") to amperes. Nothing is
   guessed silently any more: returns (amperes, doubt). doubt=True if the value is implausible in the chosen unit
   (in A above 20 A or far above the test range, in mA far below it) – then the dialog asks instead of converting."""
   if wert is None:
      return None, False
   a = wert / 1000.0 if einheit == "mA" else float(wert)
   st = schritt or {}
   hi = float(st.get("strom_max", 0) or 0)
   lo = float(st.get("strom_min", 0) or 0)
   zweifel = False
   if einheit != "mA":
      zweifel = a > STROM_ZWEIFEL_A or (hi > 0 and a > hi * 5)
   elif lo > 0:
      zweifel = 0 < a < lo / 50.0
   return a, zweifel


def zahl(text):
   """„1,234“ / „1.234“ → float, sonst None. / parse a number with comma or dot."""
   try:
      return float(str(text).strip().replace(",", "."))
   except ValueError:
      return None


def schritte_fuer(b):
   """Prüfschritte aus der Treiberdatei, nach Kanal geordnet: Liste dict(kanal, **schritt).
   Check steps from the driver file, ordered by channel."""
   erg = []
   roh = b.daten.get("pruefung", {}).get("schritte", []) if b is not None else []
   kanaele = sorted({int(k) for st in roh for k in st.get("kanaele", [])})
   for k in kanaele:
      for st in roh:
         if k in [int(x) for x in st.get("kanaele", [])]:
            d = dict(st); d.pop("kanaele", None); d["kanal"] = k
            erg.append(d)
   return erg


def messen(co, kanal, anzahl=5, pause=0.6):
   """Gerätewerte lesen (nur lesen!): Mittelwert aus mehreren Messungen.
   Liefert dict(u V, i A, aktiv bool, einzeln [(u, i)]).
   Read device values (read only!): mean of several readings."""
   werte = []
   for n in range(anzahl):
      m = co.read_Mess(kanal)
      werte.append((m[0] / 1000.0, abs(m[1]) / 1000.0))
      if n + 1 < anzahl:
         time.sleep(pause)
   try:
      aktiv = co.read_KanStatus(kanal) == KSTAT_AKTIV
   except Exception:
      aktiv = None
   return dict(u=sum(w[0] for w in werte) / len(werte), i=sum(w[1] for w in werte) / len(werte),
               aktiv=aktiv, einzeln=werte)


def bewerten(schritt, messung, referenz):
   """Einen Schritt bewerten. referenz in V bzw. A (bei „nullstrom“ ohne Bedeutung).
   Liefert dict(geraet, referenz, abweichung, toleranz, ergebnis "bestanden"/"nicht bestanden"/"nicht prüfbar", hinweis).
   Evaluate one step. Result is passed / failed / not checkable."""
   art = schritt["art"]; tol = float(schritt["toleranz"])
   e = dict(kanal=schritt["kanal"], art=art, titel=schritt.get("titel", ARTEN_TEXT.get(art, art)), toleranz=tol,
            einheit="V" if art == "spannung" else "A", hinweis="")
   if art == "spannung":
      wert = messung["u"]
   else:
      wert = messung["i"]
   if art == "nullstrom":
      referenz = 0.0
      if messung.get("aktiv"):
         e.update(geraet=wert, referenz=None, abweichung=None, ergebnis="nicht prüfbar",
                  hinweis="Kanal läuft noch – für den Nullpunkt muß er stehen.")
         return e
   e["geraet"] = wert
   e["referenz"] = referenz
   if referenz is None:
      e.update(abweichung=None, ergebnis="nicht prüfbar", hinweis="Kein Referenzwert eingegeben.")
      return e
   if art in ("laden", "entladen"):
      if messung.get("aktiv") is False:
         e.update(abweichung=None, ergebnis="nicht prüfbar", hinweis="Kanal läuft nicht – bitte zuerst starten.")
         return e
      lo, hi = float(schritt.get("strom_min", 0)), float(schritt.get("strom_max", 1e9))
      if not (lo - 1e-9 <= referenz <= hi + 1e-9):
         e.update(abweichung=wert - referenz, ergebnis="nicht prüfbar",
                  hinweis="Strom außerhalb des Prüfbereichs %s–%s A." % (_z(lo), _z(hi)))
         return e
   e["abweichung"] = wert - referenz
   e["ergebnis"] = "bestanden" if abs(e["abweichung"]) <= tol + 1e-9 else "nicht bestanden"
   return e


def gesamtergebnis(ergebnisse):
   """Gesamturteil: ein Fehlschlag reicht für „nicht bestanden“; Übersprungenes macht es „unvollständig“.
      Overall verdict: one failure means "not passed"; skipped steps make it "incomplete"."""
   if not ergebnisse:
      return "keine Prüfung"
   if any(e["ergebnis"] == "nicht bestanden" for e in ergebnisse):
      return "nicht bestanden"
   if any(e["ergebnis"] == "nicht prüfbar" for e in ergebnisse):
      return "bestanden, aber unvollständig"
   return "bestanden"


def _geraetetext(text, sp=None):
   """Mac-App 0.9.2: Gerätename/Firmwarezeile in die Sprache: bekannte Zusätze wie „(ungetestet – bitte
   Rückmeldung)“ und „Serien-Nr.“ werden übersetzt, der Rest bleibt. / Mac app 0.9.2: device name/firmware line into
   the language: known additions such as "(ungetestet – bitte Rückmeldung)" and "Serien-Nr." are translated."""
   T = _T()
   sp = sp or T.sprache()
   text = str(text or "")
   if sp == "de" or not text:
      return text
   w = T.uebersetzen(text, sp)
   if w != text:
      return w
   for de in ("(ungetestet – bitte Rückmeldung)", "Serien-Nr."):
      if de in text:
         text = text.replace(de, T.uebersetzen(de, sp))
   return text


def protokoll_html(kopf, ergebnisse, sprache=None):
   """Prüfprotokoll als HTML. kopf: dict(geraet, seriennummer, firmware, schnittstelle, referenz, pruefer_hinweis,
   datum, quelle, hinweis). Mac-App 0.9.2: sprache (Vorgabe Programmsprache) für Beschriftungen, Ergebnisse und
   Dezimalzeichen; Texte aus der Treiberdatei werden übersetzt, soweit die Tabelle sie kennt.
   test record as HTML. Mac app 0.9.2: sprache (default program language) for labels, results and decimal sign;
   texts from the driver file are translated where the table knows them."""
   sp = sprache or _T().sprache()
   u = lambda x: _u(x, sp)                                                  # noqa: E731
   e_ = lambda x: _html.escape(str(x if x is not None else "–"))           # noqa: E731
   z = ["<h2>%s</h2>" % e_(u("Prüfprotokoll Meßgenauigkeit")),
        "<table cellspacing='0' cellpadding='3'>"]
   for t, k in (("Gerät", "geraet"), ("Seriennummer", "seriennummer"), ("Firmware", "firmware"),
                ("Schnittstelle", "schnittstelle"), ("Datum", "datum"), ("Referenzmeßgerät", "referenz"),
                ("Bemerkung", "bemerkung")):
      if kopf.get(k):
         w = kopf[k]
         # DE: 0.9.2: Datum (datetime) und Gerätetexte in der Sprache des Protokolls
         # EN: 0.9.2: date (datetime) and device texts in the language of the record
         if isinstance(w, datetime.datetime):
            w = "%s %s" % (_T().Datum(w).text(sp), w.strftime("%H:%M"))
         elif k in ("geraet", "firmware"):
            # DE: Mac-App 0.9.3: die Firmwarezeile mancher Treiber enthält „, Serien-Nr. …“ – steht die Seriennummer
            #     schon in ihrer eigenen Zeile, fällt der Zusatz weg (im englischen Protokoll stand sie doppelt).
            # EN: 0.9.3: some drivers append ", Serien-Nr. …" to the firmware line – dropped when the serial number
            #     has its own row (the English record showed it twice).
            if k == "firmware" and kopf.get("seriennummer"):
               w = re.sub(r",?\s*Serien-Nr\.\s*\S*\s*$", "", str(w)) or w
            w = _geraetetext(w, sp)
         z.append("<tr><td><b>%s</b></td><td>%s</td></tr>" % (e_(u(t)), e_(w)))
   g = gesamtergebnis(ergebnisse)
   farbe = "#080" if g == "bestanden" else ("#c00" if g == "nicht bestanden" else "#c60")
   z.append("<tr><td><b>%s</b></td><td><b style='color:%s'>%s</b></td></tr></table>" % (e_(u("Gesamtergebnis")), farbe, e_(u(g))))
   z.append("<p></p><table border='1' cellspacing='0' cellpadding='3' width='100%'><tr>"
            + "".join("<th>%s</th>" % e_(u(t)) for t in ("Kanal", "Prüfung", "Gerät", "Referenz", "Abweichung",
                                                          "Toleranz", "Ergebnis"))
            + "</tr>")
   for e in ergebnisse:
      st = 3
      f = lambda v: "–" if v is None else "%s %s" % (_z(v, st, sp), e["einheit"])                       # noqa: E731
      fa = lambda v: "–" if v is None else "%s%s %s" % ("+" if v > 0 else "", _z(v, st, sp), e["einheit"])  # noqa: E731
      fb = "#080" if e["ergebnis"] == "bestanden" else ("#c00" if e["ergebnis"] == "nicht bestanden" else "#c60")
      z.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>± %s</td><td style='color:%s'>%s%s</td></tr>" % (
         e["kanal"], e_(u(e["titel"])), f(e.get("geraet")), f(e.get("referenz")), fa(e.get("abweichung")),
         "%s %s" % (_z(e["toleranz"], 4 if e["toleranz"] < 0.01 else 3, sp), e["einheit"]), fb, e_(u(e["ergebnis"])),
         ("<br><small>%s</small>" % e_(u(e["hinweis"]))) if e.get("hinweis") else ""))
   z.append("</table>")
   z.append("<p><small>%s</small></p>" % e_(u("Gerätewerte: Mittel aus mehreren Messungen über die Schnittstelle. "
                                             "Toleranzen und Prüfpunkte: %s.") % u(kopf.get("quelle") or "Treiberdatei")))
   z.append("<p><small>%s</small></p>" % e_(u("Diese Prüfung vergleicht nur. Es wurde kein Abgleich ausgelöst und kein "
                                             "Abgleichwert geschrieben. %s") % u(kopf.get("hinweis") or "")))
   return "".join(z)


def protokoll_pdf(kopf, ergebnisse, ziel, sprache=None):
   """Prüfprotokoll als PDF (Mac-App 0.9.2: in der Sprache). / test record as PDF (Mac app 0.9.2: in the language)."""
   from . import bericht
   return bericht.html_als_pdf(protokoll_html(kopf, ergebnisse, sprache), {}, ziel,
                               "%s %s" % (_u("Prüfprotokoll", sprache), kopf.get("geraet", "")))


# ------------------------------------------------------------------------------------------ Oberfläche / UI
def dialog(geraet):
   """Öffnet den Assistenten für das Gerät, wenn die Treiberdatei Prüfschritte hat.
      Opens the assistant for the device if the driver file has test steps."""
   from PySide6 import QtWidgets
   co = geraet.commobject
   b = getattr(co, "b", None) or getattr(geraet.info, "beschreibung", None)
   if not schritte_fuer(b):
      QtWidgets.QMessageBox.information(geraet.ui, "Genauigkeit prüfen",
                                        "Für dieses Gerät beschreibt die Treiberdatei keine Prüfschritte.")
      return
   # Mac-App 0.5.0: nicht-modal, je Gerät ein Fenster / non-modal, one window per device
   from . import fenster
   fenster.zeigen("pruef:%s" % geraet.name, lambda: PruefDialog(geraet, b))


def _dialog_klasse():
   """Baut die Dialogklasse erst bei Bedarf, damit das Modul ohne Qt importierbar bleibt (Dienst, Tests).
      Builds the dialog class only on demand so the module stays importable without Qt (service, tests)."""
   from PySide6 import QtCore, QtWidgets

   class _PruefDialog(QtWidgets.QDialog):
      """Schritt-für-Schritt-Assistent. / step by step assistant."""

      def __init__(self, geraet, b):
         """Baut Startseite (Referenzgerät), Schrittseite, Ergebnisliste und Knöpfe.
            Builds the start page (reference meter), the step page, the result list and the buttons."""
         super().__init__(geraet.ui)
         self.geraet, self.b = geraet, b
         self.co = geraet.commobject
         self.schritte = schritte_fuer(b)
         self.pruefung = b.daten.get("pruefung", {})
         self.ergebnisse = {}
         self.messung = None
         self.pos = -1
         self.setWindowTitle("Genauigkeit prüfen – %s" % geraet.name)
         lay = QtWidgets.QVBoxLayout(self)
         self.kopf = QtWidgets.QLabel(); self.kopf.setWordWrap(True); lay.addWidget(self.kopf)
         self.text = QtWidgets.QLabel(); self.text.setWordWrap(True); self.text.setMinimumHeight(90)
         # DE: Mac-App 0.9.3 (N2): immer als HTML anzeigen – die Texte sind maskiert (html.escape); ohne Tag hielt Qt
         #     sie für Klartext und zeigte „device&#x27;s“ im Schlußfenster.
         # EN: Mac app 0.9.3 (N2): always show as HTML – the texts are escaped (html.escape); without a tag Qt took
         #     them for plain text and showed "device&#x27;s" on the final page.
         for _l in (self.kopf, self.text):
            _l.setTextFormat(QtCore.Qt.RichText)
         lay.addWidget(self.text)
         # Seite 0: Referenzmeßgerät / page 0: reference meter
         self.form = QtWidgets.QFormLayout()
         self.ref = QtWidgets.QLineEdit(); self.ref.setPlaceholderText("z. B. Fluke 87V, Seriennr. …, kalibriert 2026")
         self.bem = QtWidgets.QLineEdit()
         self.form.addRow("Referenzmeßgerät:", self.ref)
         self.form.addRow("Bemerkung:", self.bem)
         self.wform = QtWidgets.QWidget(); self.wform.setLayout(self.form); lay.addWidget(self.wform)
         # Schrittseite / step page
         self.zeile = QtWidgets.QHBoxLayout()
         self.lesen = QtWidgets.QPushButton("Gerätewert lesen"); self.lesen.clicked.connect(self._lesen)
         self.wert = QtWidgets.QLabel("–")
         self.eingabe = QtWidgets.QLineEdit(); self.eingabe.setPlaceholderText("Referenzwert")
         self.einheit = QtWidgets.QLabel()
         # Mac-App 0.9.2: Einheit des Referenzstroms ausdrücklich wählen (A oder mA) statt „über 20 = mA“ zu raten
         # Mac app 0.9.2: choose the unit of the reference current explicitly (A or mA) instead of guessing
         self.einheit_i = QtWidgets.QComboBox()
         self.einheit_i.addItem("A", "A"); self.einheit_i.addItem("mA", "mA")
         self.einheit_i.setToolTip("Einheit, in der das Referenzmeßgerät den Strom anzeigt")
         for w in (self.lesen, self.wert, QtWidgets.QLabel("Referenz:"), self.eingabe, self.einheit, self.einheit_i):
            self.zeile.addWidget(w)
         self.wschritt = QtWidgets.QWidget(); self.wschritt.setLayout(self.zeile); lay.addWidget(self.wschritt)
         self.ergebnis = QtWidgets.QLabel(); self.ergebnis.setWordWrap(True); lay.addWidget(self.ergebnis)
         self.liste = QtWidgets.QTextBrowser(); lay.addWidget(self.liste)
         bb = QtWidgets.QHBoxLayout()
         self.zurueck = QtWidgets.QPushButton("Zurück"); self.zurueck.clicked.connect(lambda: self._gehe(self.pos - 1))
         self.ueber = QtWidgets.QPushButton("Überspringen"); self.ueber.clicked.connect(self._ueberspringen)
         self.weiter = QtWidgets.QPushButton("Weiter"); self.weiter.clicked.connect(self._weiter)
         self.pdf = QtWidgets.QPushButton("Prüfprotokoll als PDF …"); self.pdf.clicked.connect(self._pdf)
         schl = QtWidgets.QPushButton("Schließen"); schl.clicked.connect(self.reject)
         for w in (self.zurueck, self.ueber, self.weiter):
            bb.addWidget(w)
         bb.addStretch(1); bb.addWidget(self.pdf); bb.addWidget(schl)
         lay.addLayout(bb)
         self.resize(720, 560)
         self._gehe(-1)

      def _kopfdaten(self):
         """Kopfdaten für das Protokoll (Gerät, Seriennummer, Firmware, Referenz …).
            Header data for the record (device, serial number, firmware, reference …)."""
         co = self.co
         return dict(geraet=self.geraet.info.anzeigename(), seriennummer=getattr(co, "seriennummer", "") or "",
                     firmware=getattr(self.geraet, "version", "") or "", schnittstelle=self.geraet.port,
                     datum=datetime.datetime.now().replace(second=0, microsecond=0), referenz=self.ref.text().strip(),
                     bemerkung=self.bem.text().strip(), quelle=self.pruefung.get("quelle", ""),
                     hinweis=self.pruefung.get("hinweis", ""))

      def _gehe(self, pos):
         """Zu Schritt pos wechseln (-1 = Startseite, len = Abschluß) und die Seite passend aufbauen.
            Go to step pos (-1 = start page, len = summary) and lay out the page accordingly."""
         self.pos = max(-1, min(pos, len(self.schritte)))
         self.messung = None
         self.wert.setText("–"); self.eingabe.clear(); self.ergebnis.clear()
         erste = self.pos == -1; ende = self.pos == len(self.schritte)
         self.wform.setVisible(erste); self.wschritt.setVisible(not erste and not ende)
         self.zurueck.setEnabled(not erste); self.ueber.setVisible(not erste and not ende)
         self.weiter.setVisible(not ende)
         self.pdf.setEnabled(bool(self.ergebnisse))
         hinweis = self.pruefung.get("hinweis", "")
         if erste:
            # DE: 0.9.2: Rahmentexte und (soweit bekannt) Treibertexte in der Programmsprache
            # EN: 0.9.2: frame texts and (where known) driver texts in the program language
            self.kopf.setText("<b>%s</b> – %s" % (_u("Genauigkeit prüfen"),
                                                   _html.escape(_geraetetext(self.geraet.info.anzeigename()))))
            self.text.setText(_u("Der Assistent vergleicht die Meßwerte des Geräts mit einem Referenzmeßgerät "
                                 "(Multimeter, Amperemeter) und schreibt ein Prüfprotokoll. <b>Er gleicht nichts ab</b> und "
                                 "schreibt keine Abgleichwerte. %s<br><br>Benötigt: Multimeter, ein zu etwa 50 %% geladener "
                                 "Akkupack (2 bis 4 Zellen NiMH), Meßleitungen. Laufende Ladungen vorher beenden.<br>"
                                 "Quelle der Prüfpunkte: %s") % (_html.escape(_u(hinweis)),
                                                                 _html.escape(_u(self.pruefung.get("quelle", "")))))
            self.weiter.setText("Prüfung beginnen")
         elif ende:
            self.kopf.setText("<b>%s</b> – %s: %s" % (_u("Fertig"), _u("Gesamtergebnis"), _u(gesamtergebnis(self._liste()))))
            self.text.setText(_u("Das Prüfprotokoll kann jetzt als PDF gespeichert werden. Bei Abweichungen außerhalb der "
                                 "Toleranz hilft nur der Abgleich im Gerät (siehe Abgleichanleitung). ") + _html.escape(_u(hinweis)))
         else:
            st = self.schritte[self.pos]
            self.kopf.setText(_u("<b>Schritt %d von %d · Kanal %d · %s</b>") % (self.pos + 1, len(self.schritte), st["kanal"],
                                                                         _html.escape(_u(st.get("titel", "")))))
            t = _html.escape(st.get("anleitung", ""))
            if st.get("vorschlag") is not None:
               t += "<br>Vorgeschlagener Strom: <b>%s A</b> (Prüfbereich %s–%s A)." % (
                  _z(st["vorschlag"]), _z(st.get("strom_min", 0)), _z(st.get("strom_max", 0)))
            t += "<br>Toleranz: ± %s %s." % (_z(st["toleranz"], 4 if st["toleranz"] < 0.01 else 3), "V" if st["art"] == "spannung" else "A")
            if st["art"] == "nullstrom":
               t += "<br>Hier ist keine Referenz nötig – „Gerätewert lesen“ und „Weiter“."
            # Mac-App 0.9.2: zusammengesetzt → Teile einzeln übersetzen / composed → translate the parts
            self.text.setText("<br>".join(_u(x) for x in t.split("<br>")))
            strom = st["art"] in ("laden", "entladen")
            self.einheit.setText("V" if st["art"] == "spannung" else "A")
            self.einheit.setVisible(not strom)
            self.einheit_i.setVisible(strom)
            self.einheit_i.setCurrentIndex(0)                  # jeder Schritt beginnt mit A / each step starts with A
            self.eingabe.setEnabled(st["art"] != "nullstrom")
            self.weiter.setText("Übernehmen und weiter")
         self._liste_zeigen()

      def _liste(self):
         return [self.ergebnisse[i] for i in sorted(self.ergebnisse)]

      def _liste_zeigen(self):
         """Zeigt die bisherigen Ergebnisse als Protokoll-Vorschau. / shows the results so far as a record preview."""
         if not self.ergebnisse:
            self.liste.setHtml("<i>%s</i>" % _u("Noch keine Ergebnisse.")); return
         self.liste.setHtml(protokoll_html(self._kopfdaten(), self._liste()))

      def _lesen(self):
         """Gerätewert im Hintergrund lesen (nur Meßbefehle); der Knopf wird nach 20 s sicherheitshalber wieder frei,
            auch wenn keine Antwort kommt.
            Read the device value in the background (measurement commands only); the button is re-enabled after
            20 s as a safeguard, even if no answer arrives."""
         from . import geraetefunktionen as GF
         st = self.schritte[self.pos]
         self.lesen.setEnabled(False); self.wert.setText("lese …")

         def fertig(m):
            """Meßwert übernehmen und anzeigen. / take over and show the reading."""
            self.lesen.setEnabled(True)
            self.messung = m
            w = m["u"] if st["art"] == "spannung" else m["i"]
            self.wert.setText("Gerät: <b>%s %s</b>%s" % (_z(w), "V" if st["art"] == "spannung" else "A",
                                                       "" if m.get("aktiv") is None else _u(" (Kanal läuft)" if m["aktiv"] else " (Kanal steht)")))
         GF._job(self.geraet, "Prüfassistent: lese Kanal %d" % st["kanal"], lambda: messen(self.co, st["kanal"]), fertig, self)
         QtCore.QTimer.singleShot(20000, lambda: self.lesen.setEnabled(True))

      def _ueberspringen(self):
         """Schritt als „nicht prüfbar / übersprungen“ vermerken und weitergehen.
            Record the step as "not testable / skipped" and move on."""
         st = self.schritte[self.pos]
         self.ergebnisse[self.pos] = dict(kanal=st["kanal"], art=st["art"], titel=st.get("titel", ""), toleranz=st["toleranz"],
                                          einheit="V" if st["art"] == "spannung" else "A", geraet=None, referenz=None,
                                          abweichung=None, ergebnis="nicht prüfbar", hinweis="übersprungen")
         self._gehe(self.pos + 1)

      def _weiter(self):
         """Schritt bewerten und weiter. Mac-App 0.9.2: Ströme in der gewählten Einheit (A/mA); ist der Wert darin
            unplausibel, wird nachgefragt (nichts wird still umgerechnet).
            Rate the step and continue. Mac app 0.9.2: currents in the chosen unit (A/mA); if the value is
            implausible in it, the user is asked (nothing is converted silently)."""
         if self.pos == -1:
            self._gehe(0); return
         st = self.schritte[self.pos]
         if self.messung is None:
            QtWidgets.QMessageBox.information(self, "Genauigkeit prüfen", "Bitte zuerst „Gerätewert lesen“."); return
         ref = None
         if st["art"] != "nullstrom":
            ref = zahl(self.eingabe.text())
            if ref is None:
               QtWidgets.QMessageBox.information(self, "Genauigkeit prüfen", "Bitte den Wert des Referenzmeßgeräts eingeben."); return
            if st["art"] != "spannung":
               eingabe, einheit = ref, self.einheit_i.currentData() or "A"
               ref, zweifel = referenz_strom(eingabe, einheit, st)
               if zweifel:
                  ref = self._strom_rueckfrage(eingabe, einheit)
                  if ref is None:
                     return
         e = bewerten(st, self.messung, ref)
         self.ergebnisse[self.pos] = e
         if e["ergebnis"] == "nicht prüfbar" and e.get("hinweis"):
            if QtWidgets.QMessageBox.question(self, "Genauigkeit prüfen",
                                              _u(e["hinweis"]) + _u("\n\nTrotzdem weiter?")) != QtWidgets.QMessageBox.Yes:
               return
         self._gehe(self.pos + 1)

      def _strom_rueckfrage(self, eingabe, einheit):
         """Mac-App 0.9.2: unplausibler Referenzstrom → ausdrücklich nachfragen, ob A oder mA gemeint ist.
            Vorgabe ist „Abbrechen“ (im Zweifel vorsichtig). Liefert Ampere oder None.
            Mac app 0.9.2: implausible reference current → ask explicitly whether A or mA was meant. Default is
            "cancel" (cautious when in doubt). Returns amperes or None."""
         z = _z(eingabe, 3).rstrip("0").rstrip(",.") or "0"
         mb = QtWidgets.QMessageBox(self)
         mb.setIcon(QtWidgets.QMessageBox.Question)
         mb.setWindowTitle("Genauigkeit prüfen")
         mb.setText(_u("Der Referenzstrom „%s %s“ paßt nicht zum Prüfbereich. Welche Einheit zeigt das "
                       "Referenzmeßgerät?") % (z, einheit))
         b_ma = mb.addButton(_u("%s mA (= %s A)") % (z, _z(eingabe / 1000.0, 4)), QtWidgets.QMessageBox.AcceptRole)
         b_a = mb.addButton("%s A" % z, QtWidgets.QMessageBox.AcceptRole)
         b_nein = mb.addButton(_u("Abbrechen"), QtWidgets.QMessageBox.RejectRole)
         mb.setDefaultButton(b_nein)
         mb.exec()
         if mb.clickedButton() is b_ma:
            self.einheit_i.setCurrentIndex(1)
            return eingabe / 1000.0
         if mb.clickedButton() is b_a:
            return float(eingabe)
         return None

      def _pdf(self):
         """Prüfprotokoll als PDF speichern (und auf Wunsch öffnen). / save the test record as PDF (and open it
            if wanted)."""
         name = "%s %s %s.pdf" % (_u("Prüfprotokoll"), self.geraet.name.replace("/", "-"), datetime.date.today().isoformat())
         start = os.path.join(os.path.expanduser("~/Documents"), name)
         # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ / two buttons
         from .speichern import speichern_unter, oeffnen_falls
         ziel, oeffnen = speichern_unter(self, "Prüfprotokoll speichern", start, "PDF (*.pdf)", "pdf")
         if not ziel:
            return
         try:
            protokoll_pdf(self._kopfdaten(), self._liste(), ziel)
         except Exception as ex:
            QtWidgets.QMessageBox.critical(self, "Prüfprotokoll", "Kann PDF nicht schreiben: %s" % ex); return
         if not oeffnen_falls(ziel, oeffnen):
            QtWidgets.QMessageBox.information(self, "Prüfprotokoll", "Gespeichert:\n%s" % ziel)

   return _PruefDialog


def PruefDialog(geraet, b):
   return _dialog_klasse()(geraet, b)
