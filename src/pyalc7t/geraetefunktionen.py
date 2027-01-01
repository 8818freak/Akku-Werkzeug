# -*- coding: utf-8 -*-
# Mac-App 3.0: Gerätefunktionen der ALC-8xxx-Familie – Akku-Datenbank im Gerät, Akku-Typ-Parameter,
# Geräte-Einstellungen (Beleuchtung, Töne, Kontrast), Datenlogger, Geräteinfo und Temperaturen.
# Mac app 3.0: device functions of the ALC 8xxx family – device battery database, battery type
# parameters, device setup, data logger, device info and temperatures.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Alle Gerätezugriffe laufen als Auftrag im Hintergrund-Thread des Geräts (nie zwei Zugriffe
# gleichzeitig); Ergebnisse kommen über ui_call in den GUI-Thread.
# All device accesses run as jobs in the device's background thread; results come back via ui_call.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import datetime
import json
from PySide6 import QtCore, QtGui, QtWidgets

from .alccore import *
from . import texte as _T   # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
from . import treiber_alc8xxx as A8
from .treiber_alc8xxx import BELEUCHTUNG


def _job(geraet, text, arbeit, fertig, parent=None):
   """arbeit() im Gerätethread, fertig(ergebnis) bzw. Fehlermeldung im GUI-Thread; ohne Verbindung nur ein Hinweis.
   run arbeit() in the device thread, fertig(result) or an error message in the GUI thread."""
   from .alckanal import ui_call
   t = geraet.commthread
   if t is None or geraet.status != STAT_ENABLED:
      QtWidgets.QMessageBox.warning(parent or geraet.ui, geraet.name, _T.t("c_geraetefunktionen.keine_verbindung") % geraet.name)
      return

   def job():
      """Läuft im Gerätethread; Fehler werden als Meldung in den GUI-Thread gereicht.
         Runs in the device thread; errors are passed to the GUI thread as a message."""
      try:
         erg = arbeit()
      except Exception as e:
         msg = getattr(e, "value", None) or str(e)
         ui_call(lambda: QtWidgets.QMessageBox.critical(parent or geraet.ui, geraet.name, "%s: %s" % (text, msg)))
         return
      ui_call(lambda: fertig(erg))
   t.auftrag(job, text + " …")


def _fenster():
   from . import fenster
   return fenster


def menue(geraet, m):
   """Gerätemenü: nur Funktionen, die die Treiberdatei als Fähigkeit nennt. Mac-App 0.9.3: Beschriftungen aus dem
   Textkatalog (vorher blieben sie in der englischen Oberfläche teils deutsch).
   device menu: only functions the driver file names as capability. 0.9.3: labels from the text catalogue (before,
   some stayed German in the English UI)."""
   co = geraet.commobject
   b = co.b
   # Mac-App 3.1: nur Funktionen, die die Treiberdatei als Fähigkeit nennt / only capabilities of the driver file
   punkte = []
   if b.kann("datenbank"):
      punkte.append((_T.t("desktop093.menue_datenbank"), lambda: _fenster().zeigen("db:%s" % geraet.name, lambda: DatenbankDialog(geraet))))
   if b.parameter:
      punkte.append((_T.t("desktop093.menue_parameter"), lambda: _fenster().zeigen("param:%s" % geraet.name, lambda: ParameterDialog(geraet))))
   for art, g in b.parameter.items():
      if g.get("freischaltung") and g.get("nur_lesen"):
         punkte.append((_T.t("desktop093.menue_freischalten",
                             titel=_T.uebersetzen(g.get("titel", art).split(" (")[0])),
                        lambda a=art: FreischaltDialog(geraet, a).exec()))
   if b.kann("logger"):
      punkte.append((_T.t("desktop093.menue_logger_lesen"), lambda: logger_auslesen(geraet)))
   if b.kann("logger_loeschen"):
      punkte.append((_T.t("desktop093.menue_logger_loeschen"), lambda: logger_loeschen(geraet)))
   if b.kann("sicherung"):
      punkte.append((_T.t("desktop093.menue_sichern"), lambda: sicherung_anlegen(geraet)))
      punkte.append((_T.t("desktop093.menue_zurueck"), lambda: sicherung_zurueck(geraet)))
   if b.daten.get("pruefung", {}).get("schritte"):
      from . import pruefassistent
      punkte.append((_T.t("c_geraetefunktionen.genauigkeit_pruefen_pruefassiste"), lambda: pruefassistent.dialog(geraet)))
   # Mac-App 3.8: Uhr (ALC 5000) und Transponder/aktiver Akku (ALC 3000) / clock and transponder
   from . import zusatzfunktionen
   punkte.extend(zusatzfunktionen.menue_punkte(geraet))
   # Mac-App 3.9: Treibertest / driver test
   from . import treibertestdialog
   punkte.append((_T.t("c_geraetefunktionen.treibertest"), lambda: treibertestdialog.dialog(geraet)))
   punkte.append((_T.t("desktop093.menue_info"), lambda: info_zeigen(geraet)))
   punkte.append((_T.t("desktop093.menue_firmware"), lambda: firmware_hinweis(geraet)))
   # Mac-App 0.9.2: Unterlagen und Artikel je Gerät / documents and articles per device
   punkte.append((_T.t("unterlagen.knopf"), lambda: unterlagen_zeigen(geraet)))
   for text, fn in punkte:
      a = m.addAction(text)
      a.setMenuRole(QtGui.QAction.NoRole)
      a.triggered.connect(fn)


def _zahl(x, n=3):
   return ("%.*f" % (n, x)).replace(".", ",")


# ------------------------------------------------------------------------------ Geräteinfo
def info_zeigen(geraet):
   """Geräteinfo mit frisch gelesenen Temperaturen als Hinweisfenster.
      Device info with freshly read temperatures as a message box."""
   co = geraet.commobject

   def arbeit():
      return co.temperaturen(frisch=True)

   def fertig(t):
      """Text zusammenstellen und zeigen. / build and show the text."""
      z = ["<b>%s</b>" % geraet.info.anzeigename(), _T.t("c_geraetefunktionen.schnittstelle") % geraet.port,
           _T.t("c_geraetefunktionen.kennung") % (geraet.kennung, geraet.version or "?"),
           _T.t("c_geraetefunktionen.protokoll") % (_T.t("c_geraetefunktionen.ab_firmware_2_00") if getattr(co, "neu", True) else _T.t("c_geraetefunktionen.firmware_2_00_elvjournal"))]
      if t:
         f = lambda v: _T.t("c_geraetefunktionen.kein_fuehler") if v is None else _zahl(v, 1) + " °C"
         z.append(_T.t("c_geraetefunktionen.temperaturen_akku_trafo_netzteil") % (f(t["akku"]), f(t["trafo"]), f(t["kuehler"])))
      else:
         z.append(_T.t("c_geraetefunktionen.temperaturen_verfuegbar"))
      z.append(_T.t("c_geraetefunktionen.innenwiderstandsmessung_kalibrie"))
      z.append(_T.t("c_geraetefunktionen.quelle_des_protokolls") % geraet.info.quelle)
      # Mac-App 0.9.4: Programme des Geräts – neutraler Name, Bezeichnung am Gerät, Beschreibung (Treiber)
      # 0.9.4: the device's programs – neutral name, name on the device, description (driver)
      try:
         import html as _html
         from . import programmnamen as _PN094
         zeilen = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            _html.escape(p["neutral"]), _html.escape(p["geraet"]), _html.escape(p["beschreibung"]))
            for p in _PN094.geraete_liste(getattr(co, "b", None)))
         if zeilen:
            z.append("<b>%s</b><table>%s%s</table>" % (_T.t("c_prog094.geraeteinfo_titel"),
                                                      _T.t("c_prog094.geraeteinfo_kopf"), zeilen))
      except Exception:
         _plog.debug("info_zeigen: Programmliste", exc_info=True)
      QtWidgets.QMessageBox.information(geraet.ui, geraet.name, "<br>".join(z))
   _job(geraet, _T.t("c_geraetefunktionen.lese_temperaturen", "de"), arbeit, fertig)


# ------------------------------------------------------------------------------ Datenbank im Gerät
class DatenbankDialog(QtWidgets.QDialog):
   """40 Speicherplätze im Gerät lesen, bearbeiten, schreiben; als JSON sichern/laden; aus der
   Akku-Datenbank der App übernehmen. / 40 device slots: read, edit, write, save/load as JSON."""

   SPALTEN = [_T.t("c_geraetefunktionen.platz"), _T.t("c_geraetefunktionen.name"), _T.t("c_geraetefunktionen.typ"), _T.t("c_geraetefunktionen.zellen"), _T.t("c_geraetefunktionen.kapazitaet_ah"), _T.t("c_geraetefunktionen.laden_a"), _T.t("c_geraetefunktionen.entladen_a"), _T.t("c_geraetefunktionen.pause_min"), _T.t("c_geraetefunktionen.aktivator"), _T.t("c_geraetefunktionen.vollfaktor")]

   def __init__(self, geraet):
      """Tabelle mit 40 leeren Plätzen und Knöpfe; gelesen wird erst auf Knopfdruck.
         Table with 40 empty slots and buttons; reading only happens on request."""
      super().__init__(geraet.ui)
      self.geraet = geraet
      self.co = geraet.commobject
      self.setWindowTitle(_T.t("c_geraetefunktionen.akku_datenbank_geraet") % geraet.name)
      lay = QtWidgets.QVBoxLayout(self)
      lay.addWidget(QtWidgets.QLabel(_T.t("c_geraetefunktionen.t_40_speicherplaetze_des_ladegerae")))
      self.tab = QtWidgets.QTableWidget(40, len(self.SPALTEN))
      self.tab.setHorizontalHeaderLabels(self.SPALTEN)
      self.tab.verticalHeader().setVisible(False)
      for r in range(40):
         self._setzen(r, A8.DatenbankEintrag(platz=r, name="", typ=0xFF, zellen=0, kap=0, ientl=0, ilad=0, pause=0, flags=0, vollfaktor=250))
      lay.addWidget(self.tab)
      self.resize(900, 600)
      kn = QtWidgets.QHBoxLayout()
      for text, fn in ((_T.t("c_geraetefunktionen.aus_geraet_lesen"), self.lesen), (_T.t("c_geraetefunktionen.ausgewaehlte_ins_geraet_schreibe"), self.schreiben),
                       (_T.t("c_geraetefunktionen.aus_akkutyp_app"), self.aus_vorlage), (_T.t("c_geraetefunktionen.als_datei_sichern"), self.sichern),
                       (_T.t("c_geraetefunktionen.datei_laden"), self.laden)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); kn.addWidget(b)
      kn.addStretch(1)
      zu = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.schliessen")); zu.clicked.connect(self.accept); kn.addWidget(zu)
      lay.addLayout(kn)
      self.status = QtWidgets.QLabel(); self.status.setStyleSheet("color: gray"); lay.addWidget(self.status)

   def _setzen(self, r, e):
      """Eintrag in Zeile r anzeigen (Gerätewerte: Kapazität in 0,1 µAh, Ströme in 0,1 mA, Pause in s; 250 = aus).
         Show an entry in row r (device units: capacity in 0.1 µAh, currents in 0.1 mA, pause in s; 250 = off)."""
      werte = [str(e.platz + 1), e.name or "", A8.typ_name(e.typ, self.co.b), str(e.zellen or 0), _zahl((e.kap or 0) / 1e7),
               _zahl((e.ilad or 0) / 1e4), _zahl((e.ientl or 0) / 1e4), str((e.pause or 0) // 60),
               "ja" if (e.flags or 0) & 1 else "", "aus" if e.vollfaktor in (None, 250, 0) else str(e.vollfaktor)]
      for c, w in enumerate(werte):
         it = QtWidgets.QTableWidgetItem(w)
         if c == 0:
            it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
         self.tab.setItem(r, c, it)

   def _eintrag(self, r):
      """Zeile r zurück in einen Geräte-Eintrag umrechnen (Gegenstück zu _setzen). / convert row r back into a
         device entry (counterpart of _setzen)."""
      t = lambda c: (self.tab.item(r, c).text() if self.tab.item(r, c) else "").strip()
      z = lambda c: float(t(c).replace(",", ".") or 0)
      typ = {x["name"].lower(): int(x["code"]) for x in self.co.b.akkutypen}.get(t(2).lower(), 0xFF)
      vf = t(9).lower()
      return A8.DatenbankEintrag(platz=r, name=A8.db_name(t(1)), typ=typ, zellen=int(z(3)), kap=round(z(4) * 1e7),
                                 ilad=round(z(5) * 1e4), ientl=round(z(6) * 1e4), pause=int(z(7)) * 60,
                                 flags=1 if t(8).lower() in ("ja", "1", "x") else 0,
                                 vollfaktor=250 if vf in ("", "aus") else int(float(vf)), freigabe=0xFF)

   def lesen(self):
      """Alle 40 Plätze aus dem Gerät lesen. / read all 40 slots from the device."""
      co = self.co

      def arbeit():
         return [co.db_lesen(p) for p in range(40)]

      def fertig(liste):
         """Die gelesenen Plätze anzeigen. / show the slots read."""
         for e in liste:
            self._setzen(e.platz, e)
         self.status.setText(_T.t("c_geraetefunktionen.t_40_plaetze_gelesen") % datetime.datetime.now().strftime("%H:%M"))
      _job(self.geraet, _T.t("c_geraetefunktionen.lese_akku_datenbank_des", "de"), arbeit, fertig, self)

   def schreiben(self):
      """Ausgewählte Zeilen nach Rückfrage ins Gerät schreiben; angezeigt wird danach das Echo des Geräts.
         Write the selected rows to the device after confirmation; the device's echo is shown afterwards."""
      zeilen = sorted({i.row() for i in self.tab.selectedIndexes()})
      if not zeilen:
         QtWidgets.QMessageBox.information(self, _T.t("c_geraetefunktionen.datenbank"), _T.t("c_geraetefunktionen.bitte_zuerst_schreibenden_zeilen")); return
      if QtWidgets.QMessageBox.question(self, _T.t("c_geraetefunktionen.datenbank"), _T.t("c_geraetefunktionen.speicherplaetze_geraet_ueberschr") % len(zeilen)) != QtWidgets.QMessageBox.Yes:
         return
      eintraege = [self._eintrag(r) for r in zeilen]
      co = self.co

      def arbeit():
         return [co.db_schreiben(e) for e in eintraege]

      def fertig(liste):
         """Das Echo des Geräts anzeigen. / show the echo of the device."""
         for e in liste:
            self._setzen(e.platz, e)
         self.status.setText(_T.t("c_geraetefunktionen.plaetze_geschrieben_angezeigt_ec") % len(liste))
      _job(self.geraet, _T.t("c_geraetefunktionen.schreibe_akku_datenbank", "de"), arbeit, fertig, self)

   def aus_vorlage(self):
      """Akkutyp der App in die aktuelle Zeile übernehmen (noch nicht ins Gerät).
         Copy an app battery type into the current row (not yet written to the device)."""
      from . import akkudb
      vs = akkudb.vorlagen()
      if not vs:
         return
      namen = [v["name"] for v in vs]
      name, ok = QtWidgets.QInputDialog.getItem(self, _T.t("c_geraetefunktionen.aus_akkutyp"), _T.t("c_geraetefunktionen.akkutyp_app"), namen, 0, False)
      if not ok:
         return
      v = vs[namen.index(name)]
      r = max(0, self.tab.currentRow())
      typ = self.co.b.typ_nach_app(v["akkutyp"], (v["chemie"] if "chemie" in v.keys() else "") or "")
      if typ is None:
         QtWidgets.QMessageBox.warning(self, _T.t("c_geraetefunktionen.aus_akkutyp"), _T.t("c_geraetefunktionen.diesen_akkutyp_kennt_geraet")); return
      self._setzen(r, A8.DatenbankEintrag(platz=r, name=A8.db_name(name), typ=typ, zellen=v["zellen"], kap=round(v["cnenn"] * 1e7),
                                          ilad=round(v["ilad"] * 1e4), ientl=round(v["ientl"] * 1e4), pause=0, flags=0, vollfaktor=250))

   def sichern(self):
      """Alle 40 Zeilen als JSON-Datei speichern. / save all 40 rows as a JSON file."""
      import json
      # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
      # 0.9.3 (eighth Windows test): suggested file name in the program language
      from . import texte as _TXT
      pfad, _ = QtWidgets.QFileDialog.getSaveFileName(self, _T.t("c_geraetefunktionen.datenbank_sichern"), os.path.join(
         os.path.expanduser("~"), _TXT.t("dateiname.alc_datenbank")), _T.t("c_geraetefunktionen.json_json"))
      if pfad:
         with open(pfad, "w", encoding="utf-8") as f:
            json.dump([vars(self._eintrag(r)) for r in range(40)], f, ensure_ascii=False, indent=1)

   def laden(self):
      """JSON-Datei in die Tabelle laden (höchstens 40 Einträge, noch nicht ins Gerät).
         Load a JSON file into the table (at most 40 entries, not yet written to the device)."""
      import json
      pfad, _ = QtWidgets.QFileDialog.getOpenFileName(self, _T.t("c_geraetefunktionen.datenbank_laden"), os.path.expanduser("~"), _T.t("c_geraetefunktionen.json_json"))
      if pfad:
         with open(pfad, encoding="utf-8") as f:
            for d in json.load(f)[:40]:
               e = A8.DatenbankEintrag(**{k: d.get(k) for k in A8.DatenbankEintrag.FELDER})
               self._setzen(e.platz, e)


# ------------------------------------------------------------------------------ Parameter (aus der Treiberdatei)
class ParameterDialog(QtWidgets.QDialog):
   """Akku-Typ-Parameter und Geräte-Einstellungen – alle Gruppen der Treiberdatei (g, h, j, e, z …).
   Für Fortgeschrittene. / battery type parameters and device setup – all groups of the driver file."""

   def __init__(self, geraet):
      """Baut je Parametergruppe einen Reiter mit Eingabefeldern; gesperrte Gruppen nur lesbar, außer am Gerät
         freigeschaltete Felder. Liest danach sofort aus dem Gerät.
         Builds one tab per parameter group with input fields; locked groups are read-only except fields unlocked
         at the device. Reads from the device right afterwards."""
      super().__init__(geraet.ui)
      self.geraet = geraet
      self.co = geraet.commobject
      self.setWindowTitle("Akku-Typ-Parameter – %s" % geraet.name)
      lay = QtWidgets.QVBoxLayout(self)
      w = QtWidgets.QLabel(_T.t("c_geraetefunktionen.fuer_fortgeschrittene_falsche_we"))
      w.setWordWrap(True); lay.addWidget(w)
      self.felder = {}          # (art, name) -> (Widget, Feld)
      # Mac-App 0.9.4: Felder mit schreibbar_wenn_roh -> (Hinweiszeile, sonst frei?) – erst nach dem Lesen freigegeben
      # 0.9.4: fields with schreibbar_wenn_roh -> (notice line, otherwise editable?) – enabled only after reading
      self.rohsperre = {}
      self.bits = {}            # (art, name) -> [(maske, Widget)]
      tabs = QtWidgets.QTabWidget()
      self._gruppen = self.co.parameter_gruppen()
      for art, titel, satz in self._gruppen:
         seite = QtWidgets.QWidget(); form = QtWidgets.QFormLayout(seite)
         scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(seite)
         for f in satz.felder:
            if not f.schreibbar and f.art != "bits":
               continue
            if f.art == "bits":
               liste = []
               for bit in f.bits:
                  m = int(bit["maske"])
                  if m & (m - 1):            # mehrere Bits: Auswahl / several bits: choice
                     cb = QtWidgets.QComboBox()
                     # Mac-App 3.2: Klartextwerte aus der Treiberdatei (bits[].werte) / plain values from the driver file
                     if bit.get("werte"):
                        werte = {int(w["wert"]): str(w["titel"]) for w in bit["werte"]}
                     elif "beleucht" in bit.get("titel", "").lower():
                        werte = BELEUCHTUNG
                     else:
                        werte = {k: str(k) for k in range(m + 1)}
                     for k, t in werte.items():
                        cb.addItem(t, k)
                     form.addRow(bit.get("titel", "") + ":", cb)
                  else:
                     cb = QtWidgets.QCheckBox(bit.get("titel", ""))
                     form.addRow("", cb)
                  liste.append((m, cb))
               roh = QtWidgets.QLabel("–"); roh.setStyleSheet("color: gray")
               form.addRow("%s roh:" % f.titel, roh)
               if f.hinweis:
                  h = QtWidgets.QLabel(f.hinweis); h.setWordWrap(True); h.setStyleSheet("color: gray"); form.addRow(h)
               self.bits[(art, f.name)] = (liste, roh)
               continue
            sp = QtWidgets.QDoubleSpinBox()
            nachkomma = 0 if f.teiler == 1 else max(0, len(str(int(f.teiler))) - 1)
            sp.setDecimals(nachkomma)
            hoechst = ((1 << (8 * f.bytes)) - 1) / f.teiler
            sp.setRange(f.min if f.min is not None else 0, f.max if f.max is not None else hoechst)
            sp.setSuffix((" " + f.einheit) if f.einheit else "")
            # Mac-App 0.9.3 (vierter Windows-Test): Hinweiszeilen einzeln übersetzen – der mehrzeilige Gesamttext
            # steht nicht im Katalog; Einheit („V/Zelle“) ebenfalls
            # 0.9.3 (fourth Windows test): translate the tooltip lines one by one – the multi-line whole is not in
            # the catalogue; the unit ("V/Zelle") too
            _u = _T.uebersetzen
            einheit = _u(f.einheit) if f.einheit else ""
            tip = []
            if f.vorgabe is not None:
               tip.append(_u(_T.t("c_geraetefunktionen.vorgabe")) % (f.vorgabe, einheit))
            if f.min is not None or f.max is not None:
               tip.append(_u(_T.t("c_geraetefunktionen.bereich")) % (f.min if f.min is not None else 0, f.max if f.max is not None else hoechst, einheit))
            if f.hinweis:
               tip.append(_u(f.hinweis))
            sp.setToolTip("\n".join(tip))
            if self.co.b.parameter[art].get("nur_lesen") or not self.co.b.parameter[art].get("schreiben"):
               # Mac-App 3.2: nach Freischaltung am Gerät sind die bestätigten Felder änderbar
               frei = self.co.freigeschaltet(art) if hasattr(self.co, "freigeschaltet") else []
               if f.name in frei and self.co.b.parameter[art].get("schreiben"):
                  sp.setToolTip(sp.toolTip() + _u(_T.t("c_geraetefunktionen.am_geraet_bestaetigt_freigeschal")))
               else:
                  sp.setEnabled(False)
                  sp.setToolTip(sp.toolTip() + _u(_T.t("c_geraetefunktionen.nur_lesbar_schreiben_erst")))
            label = QtWidgets.QLabel(f.titel + ":")
            if f.experte:
               label.setStyleSheet("color: gray")
            form.addRow(label, sp)
            self.felder[(art, f.name)] = (sp, f)
            if f.schreibbar_wenn_roh is not None:
               # Mac-App 0.9.4: gesperrt, bis ein Gerätewert im erlaubten Rohbereich gelesen ist
               # 0.9.4: locked until a device value within the allowed raw range has been read
               h = QtWidgets.QLabel(_T.t("c_rohsperre.ungelesen")); h.setWordWrap(True)
               h.setStyleSheet("color: #b35900"); form.addRow(h)
               self.rohsperre[(art, f.name)] = (h, sp.isEnabled())
               sp.setEnabled(False)
         tabs.addTab(scroll, titel)
      lay.addWidget(tabs)
      kn = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.aus_geraet_lesen")); b.clicked.connect(self.lesen); kn.addWidget(b)
      b = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.vorgabewerte_eintragen")); b.clicked.connect(self.vorgaben); kn.addWidget(b)
      b.setToolTip(_T.t("c_geraetefunktionen.traegt_werkseinstellungen_aus_tr"))
      b = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.ins_geraet_uebernehmen")); b.clicked.connect(self.schreiben); kn.addWidget(b)
      kn.addStretch(1)
      b = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.schliessen")); b.clicked.connect(self.accept); kn.addWidget(b)
      lay.addLayout(kn)
      self.resize(620, 640)
      self._arten = [a for a, *_ in self._gruppen]
      self._roh = {}
      QtCore.QTimer.singleShot(0, self.lesen)

   def _anzeigen(self, art, werte):
      """Rohwerte einer Gruppe merken und anzeigen; bei Freischalt-Gruppen vorher Plausibilität prüfen (erkennt
         den um ein Byte verschobenen Schreibfehler von ChargeProfessional 3.0).
         Store and show the raw values of a group; for unlock groups check plausibility first (detects the
         one-byte-shift write error of ChargeProfessional 3.0)."""
      self._roh[art] = dict(werte)
      g = self.co.b.parameter.get(art, {})
      if g.get("freischaltung"):
         # Mac-App 3.2: Plausibilität (ChargeProfessional-Byteversatz) / plausibility check
         from . import freischaltung
         hinw, cp = freischaltung.plausibel(self.co.b.parameter_saetze[art], werte)
         if hinw:
            QtCore.QTimer.singleShot(0, lambda: QtWidgets.QMessageBox.warning(self, g.get("titel", art),
               _T.t("c_geraetefunktionen.unplausible_werte") + "\n".join(hinw) + (_T.t("c_geraetefunktionen.wert_vermutlich_von_chargeprofes") if cp else
               _T.t("c_geraetefunktionen.bitte_am_geraet_pruefen"))))
      for (a, n), (sp, f) in self.felder.items():
         if a == art and n in werte:
            sp.setValue(f.anzeige(werte[n]) or 0)
      # Mac-App 0.9.4: Sicherheitssperre nach dem gelesenen Rohwert setzen / set the safety lock from the read raw value
      for (a, n), (h, grund) in self.rohsperre.items():
         if a != art:
            continue
         sp, f = self.felder[(a, n)]
         ok = f.roh_freigegeben(werte.get(n))
         sp.setEnabled(grund and ok)
         h.setVisible(not ok)
         if not ok:
            h.setText(_T.t("c_rohsperre.unerwartet") % werte.get(n) if n in werte else _T.t("c_rohsperre.ungelesen"))
      for (a, n), (liste, roh) in self.bits.items():
         if a == art and n in werte:
            c = werte[n]
            for m, w in liste:
               if isinstance(w, QtWidgets.QComboBox):
                  w.setCurrentIndex(max(0, w.findData(c & m)))
               else:
                  w.setChecked(bool(c & m))
            roh.setText("%02Xh" % c)

   def _werte(self, art):
      """Rohwerte einer Gruppe aus dem Formular; gesperrte Felder und fremde Bits bleiben wie gelesen.
         Raw values of a group from the form; locked fields and other bits stay as read."""
      w = dict(self._roh.get(art, {}))
      for (a, n), (sp, f) in self.felder.items():
         if a == art and sp.isEnabled():          # gesperrte Felder: Rohwert unverändert / locked: raw unchanged
            w[n] = f.roh(sp.value())
      for (a, n), (liste, roh) in self.bits.items():
         if a == art:
            c = w.get(n, 0) or 0
            for m, x in liste:
               c &= ~m
               c |= (x.currentData() & m) if isinstance(x, QtWidgets.QComboBox) else (m if x.isChecked() else 0)
            w[n] = c
      return w

   def vorgaben(self):
      """Werkswerte der Treiberdatei in die freien Felder eintragen (noch nicht ins Gerät).
         Fill the factory values of the driver file into the editable fields (not yet written to the device)."""
      n = 0
      for (a, nm), (sp, f) in self.felder.items():
         if f.vorgabe is not None and sp.isEnabled():
            sp.setValue(float(f.vorgabe)); n += 1
      QtWidgets.QMessageBox.information(self, _T.t("c_geraetefunktionen.vorgabewerte"), (
         _T.t("c_geraetefunktionen.werkswerte_eingetragen_erst_ins") % n) if n else
         _T.t("c_geraetefunktionen.treiberdatei_enthaelt_fuer_diese"))

   def lesen(self):
      """Alle Gruppen lesen; ein Fehler in einer Gruppe hält die anderen nicht auf.
         Read all groups; an error in one group does not stop the others."""
      co = self.co; arten = self._arten

      def arbeit():
         """Läuft im Gerätethread; Fehler je Gruppe werden mitgeliefert. / runs in the device thread; errors per
            group are returned as well."""
         erg = {}
         for a in arten:
            try:
               erg[a] = co.parameter_lesen(a)
            except Exception as e:
               erg[a] = e
         return erg

      def fertig(erg):
         """Gelesenes anzeigen, die Fehler gesammelt melden. / show what was read, report errors together."""
         fehl = []
         for a, w in erg.items():
            if isinstance(w, Exception):
               fehl.append("%s: %s" % (a, getattr(w, "value", w)))
            else:
               self._anzeigen(a, w)
         if fehl:
            QtWidgets.QMessageBox.warning(self, _T.t("c_geraetefunktionen.parameter"), _T.t("c_geraetefunktionen.gelesen") + "\n".join(fehl))
      _job(self.geraet, _T.t("c_geraetefunktionen.lese_akku_typ_parameter", "de"), arbeit, fertig, self)

   def schreiben(self):
      """Geänderte, schreibbare Gruppen nach Prüfung und Vorschau ins Gerät schreiben; vorher wird der alte Stand
         als JSON gesichert (ohne Sicherung kein Schreiben). Korrekturen des Geräts werden gemeldet.
         Write changed, writable groups to the device after checks and a preview; the old state is saved as JSON
         first (no backup, no write). Corrections made by the device are reported."""
      if not self._roh:
         QtWidgets.QMessageBox.information(self, _T.t("c_geraetefunktionen.parameter"), _T.t("c_geraetefunktionen.bitte_zuerst_aus_geraet")); return
      fehler = []
      for (a, n), (sp, f) in self.felder.items():
         t = f.pruefen(sp.value()) if sp.isEnabled() else ""
         if t:
            fehler.append(t)
      if fehler:
         QtWidgets.QMessageBox.warning(self, _T.t("c_geraetefunktionen.parameter"), _T.t("c_geraetefunktionen.bitte_korrigieren") + "\n".join(fehler)); return
      aenderung = {a: self._werte(a) for a in self._arten if a in self._roh}
      frei = lambda a: (not self.co.b.parameter[a].get("nur_lesen")) or (
         hasattr(self.co, "freigeschaltet") and self.co.freigeschaltet(a))
      aenderung = {a: w for a, w in aenderung.items() if w != self._roh.get(a) and self.co.b.parameter[a].get("schreiben")
                   and frei(a)}
      if not aenderung:
         QtWidgets.QMessageBox.information(self, _T.t("c_geraetefunktionen.parameter"), _T.t("c_geraetefunktionen.nichts_geaendert")); return
      # Vorschau der Änderungen / preview
      zeilen = []
      for a, w in aenderung.items():
         satz = self.co.b.parameter_saetze[a]
         for f in satz.felder:
            if f.name in w and w[f.name] != self._roh[a].get(f.name):
               alt, neu = f.anzeige(self._roh[a].get(f.name)), f.anzeige(w[f.name])
               zeilen.append("%s: %s → %s %s" % (f.titel, alt, neu, f.einheit))
      if QtWidgets.QMessageBox.question(self, _T.t("c_geraetefunktionen.parameter"), _T.t("c_geraetefunktionen.ins_geraet_uebernehmen_2") + "\n".join(zeilen[:30]) +
            _T.t("c_geraetefunktionen.vorher_wird_jetzige_stand")) != QtWidgets.QMessageBox.Yes:
         return
      # Sicherung vorher / backup first
      try:
         from . import plattform
         ordner = os.path.join(plattform.daten_ordner(), "Gerätesicherungen")
         os.makedirs(ordner, exist_ok=True)
         with open(os.path.join(ordner, "%s Parameter vor Änderung %s.json" % (self.geraet.name.replace("/", "-"),
                   datetime.datetime.now().strftime("%Y-%m-%d %H%M%S"))), "w", encoding="utf-8") as fh:
            json.dump(dict(geraet=self.co.b.schluessel, seriennummer=getattr(self.co, "seriennummer", ""),
                           firmware=getattr(self.co, "version", ""), parameter={a: self._roh[a] for a in aenderung}),
                      fh, ensure_ascii=False, indent=1)
      except OSError as e:
         QtWidgets.QMessageBox.warning(self, _T.t("c_geraetefunktionen.parameter"), _T.t("c_geraetefunktionen.sicherung_moeglich_abgebrochen") % e); return
      co = self.co

      def arbeit():
         return {a: co.parameter_schreiben(a, w) for a, w in aenderung.items()}

      def fertig(erg):
         """Echo mit dem Gewollten vergleichen und Abweichungen zeigen. / compare the echo with the intended
            values and show differences."""
         abw = []
         for a, w in erg.items():
            for f, v in aenderung[a].items():
               if f in w and w[f] != v and f != "platzhalter":
                  abw.append("%s: %s → %s" % (f, v, w[f]))
            self._anzeigen(a, w)
         QtWidgets.QMessageBox.information(self, _T.t("c_geraetefunktionen.parameter"), _T.t("c_geraetefunktionen.uebernommen") + (
            _T.t("c_geraetefunktionen.geraet_hat_korrigiert") + "\n".join(abw) if abw else ""))
      _job(self.geraet, _T.t("c_geraetefunktionen.schreibe_akku_typ_parameter", "de"), arbeit, fertig, self)


# ------------------------------------------------------------------------------ Freischaltung (3.2)
class FreischaltDialog(QtWidgets.QDialog):
   """Mac-App 3.2: gesperrte Parametergruppe (z. B. Lagerspannung z) am Gerät prüfen und freischalten.
   Ablauf: lesen → einen Wert AM GERÄT ändern → erneut lesen → die App zeigt, welches Feld sich bewegt hat →
   Zuordnung bestätigen. Nur bestätigte Felder werden danach schreibbar (je Seriennummer gemerkt).
   check and unlock a locked parameter group at the device: read, change one value AT THE DEVICE, read again,
   the app shows which field moved, confirm. Only confirmed fields become writable (stored per serial number)."""

   def __init__(self, geraet, art):
      """Erklärung, Feldtabelle (vorher/jetzt/Status) und Knöpfe; prüft auch, ob sich die Treiberdefinition seit
         der Freischaltung geändert hat (dann gilt sie nicht mehr).
         Explanation, field table (before/now/status) and buttons; also checks whether the driver definition
         changed since unlocking (then the unlock no longer applies)."""
      super().__init__(geraet.ui)
      from . import freischaltung
      self.FS = freischaltung
      self.geraet, self.co, self.art = geraet, geraet.commobject, art
      self.g = self.co.b.parameter[art]
      self.satz = self.co.b.parameter_saetze[art]
      self.vorher = None
      self.bestaetigt = list(self.co.freigeschaltet(art)) if hasattr(self.co, "freigeschaltet") else []
      # Mac-App 3.4.1: Treiberdefinition seit der Freischaltung geändert? / definition changed since unlock?
      self.definition_geaendert = self.FS.definition_geaendert(self.co.b.schluessel, getattr(self.co, "seriennummer", ""),
                                                    self.g.get("freischaltung", art), self.FS.kennung(self.co.b, art))
      self.setWindowTitle(_T.t("c_geraetefunktionen.pruefen_freischalten") % (self.g.get("titel", art), geraet.name))
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(
         _T.t("c_geraetefunktionen.warum_zuordnung_werte_nur") % (_e(getattr(self.co, "seriennummer", "") or _T.t("c_geraetefunktionen.unbekannt_freischalten_moeglich"))))
      t.setWordWrap(True); lay.addWidget(t)
      self.tab = QtWidgets.QTableWidget(len(self.satz.felder), 4)
      self.tab.setHorizontalHeaderLabels([_T.t("c_geraetefunktionen.feld"), _T.t("c_geraetefunktionen.spalte_vorher"), _T.t("c_geraetefunktionen.spalte_jetzt"), _T.t("c_geraetefunktionen.status")])
      self.tab.horizontalHeader().setStretchLastSection(True)
      for r, f in enumerate(self.satz.felder):
         self.tab.setItem(r, 0, QtWidgets.QTableWidgetItem(f.titel))
      lay.addWidget(self.tab)
      zl = QtWidgets.QHBoxLayout()
      zl.addWidget(QtWidgets.QLabel(_T.t("c_geraetefunktionen.am_geraet_geaendert")))
      self.wahl = QtWidgets.QComboBox()
      for f in self.satz.felder:
         self.wahl.addItem(f.titel, f.name)
      zl.addWidget(self.wahl, 1); lay.addLayout(zl)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True); lay.addWidget(self.info)
      if self.definition_geaendert:
         self.info.setText(_T.t("c_geraetefunktionen.treiberdatei_oder_basistreiber_h"))
      kn = QtWidgets.QHBoxLayout()
      b1 = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.lesen")); b1.clicked.connect(lambda: self._lesen(False)); kn.addWidget(b1)
      b2 = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.erneut_lesen_vergleichen")); b2.clicked.connect(lambda: self._lesen(True)); kn.addWidget(b2)
      b3 = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.freischaltung_entziehen")); b3.clicked.connect(self._entziehen); kn.addWidget(b3)
      kn.addStretch(1)
      b4 = QtWidgets.QPushButton(_T.t("c_geraetefunktionen.schliessen")); b4.clicked.connect(self.accept); kn.addWidget(b4)
      lay.addLayout(kn)
      self.resize(640, 520)
      self._status()

   def _status(self):
      for r, f in enumerate(self.satz.felder):
         self.tab.setItem(r, 3, QtWidgets.QTableWidgetItem(_T.t("c_geraetefunktionen.bestaetigt_schreibbar") if f.name in self.bestaetigt else _T.t("c_geraetefunktionen.feld_gesperrt")))

   def _zeigen(self, spalte, werte):
      """Werte in Spalte 1 (vorher) oder 2 (jetzt) eintragen. / put values into column 1 (before) or 2 (now)."""
      for r, f in enumerate(self.satz.felder):
         a = f.anzeige(werte.get(f.name))
         self.tab.setItem(r, spalte, QtWidgets.QTableWidgetItem("–" if a is None else "%s %s" % (("%g" % a).replace(".", ","), f.einheit)))

   def _lesen(self, vergleichen):
      """Gruppe lesen; beim Vergleich muß sich genau das gewählte Feld geändert haben, sonst keine Freischaltung.
         Read the group; when comparing, exactly the chosen field must have changed, otherwise no unlock."""
      if vergleichen and self.vorher is None:
         QtWidgets.QMessageBox.information(self, _T.t("c_geraetefunktionen.freischalten"), _T.t("c_geraetefunktionen.bitte_zuerst_lesen")); return

      def fertig(w):
         """Erstes Lesen merkt den Stand; zweites vergleicht und schaltet nach Rückfrage frei.
            The first read stores the state; the second compares and unlocks after confirmation."""
         hinw, cp = self.FS.plausibel(self.satz, w)
         if not vergleichen:
            self.vorher = w
            self._zeigen(1, w)
            self.info.setText((_T.t("c_geraetefunktionen.unplausibel") % (_e("; ".join(hinw)),
               _T.t("c_geraetefunktionen.vermutlich_von_chargeprofessiona") if cp else "")
               if hinw else "") + _T.t("c_geraetefunktionen.jetzt_am_geraet_genau"))
            return
         self._zeigen(2, w)
         bewegt = self.FS.geaendert(self.vorher, w)
         erwartet = self.wahl.currentData()
         if not bewegt:
            self.info.setText(_T.t("c_geraetefunktionen.kein_wert_hat_sich")); return
         if len(bewegt) > 1:
            self.info.setText(_T.t("c_geraetefunktionen.mehrere_werte_haben_sich") % ", ".join(bewegt)); return
         if bewegt[0] != erwartet:
            self.info.setText(_T.t("c_geraetefunktionen.geaendert_hat_sich_erwartet") % (
                                 _e(self.satz.feld(bewegt[0]).titel), _e(self.wahl.currentText())))
            return
         sn = getattr(self.co, "seriennummer", "")
         if QtWidgets.QMessageBox.question(self, _T.t("c_geraetefunktionen.freischalten"), _T.t("c_geraetefunktionen.hat_sich_wie_erwartet") % (self.wahl.currentText(), self.geraet.name, sn)) != QtWidgets.QMessageBox.Yes:
            return
         try:
            self.bestaetigt = self.FS.setzen(self.co.b.schluessel, sn, self.g["freischaltung"], [erwartet],
                                             {erwartet: self.satz.felder.index(self.satz.feld(erwartet))},
                                             self.FS.kennung(self.co.b, self.art))
         except ValueError as e:
            QtWidgets.QMessageBox.warning(self, _T.t("c_geraetefunktionen.freischalten"), str(e)); return
         self.vorher = w; self._zeigen(1, w)
         self._status()
         self.info.setText(_T.t("c_geraetefunktionen.bestaetigt_fuer_weitere_felder") % ", ".join(
            self.satz.feld(n).titel for n in self.bestaetigt))
      _job(self.geraet, _T.t("c_geraetefunktionen.lese", "de") % self.g.get("titel", self.art), lambda: self.co.parameter_lesen(self.art), fertig, self)

   def _entziehen(self):
      """Freischaltung der Gruppe für dieses Gerät zurücknehmen. / revoke the unlock of the group for this device."""
      self.FS.entziehen(self.co.b.schluessel, getattr(self.co, "seriennummer", ""), self.g["freischaltung"])
      self.bestaetigt = []; self._status()
      self.info.setText(_T.t("c_geraetefunktionen.freischaltung_entzogen_gruppe_wi"))


def _e(t):
   import html
   return html.escape(str(t))


# ------------------------------------------------------------------------------ Datenlogger
def logger_loeschen(geraet):
   """Datenlogger eines Kanals nach Rückfrage löschen (erst ab Firmware 2.00 per Befehl möglich).
      Clear the data logger of one channel after confirmation (only possible by command from firmware 2.00)."""
   if not getattr(geraet.commobject, "neu", True):
      QtWidgets.QMessageBox.information(geraet.ui, _T.t("c_geraetefunktionen.datenlogger"), _T.t("c_geraetefunktionen.bei_firmware_2_00")); return
   kanaele = [_T.t("c_geraetefunktionen.kanal") % k for k in sorted(geraet.kanaele)]
   wahl, ok = QtWidgets.QInputDialog.getItem(geraet.ui, _T.t("c_geraetefunktionen.datenlogger_loeschen"), _T.t("c_geraetefunktionen.welcher_kanal"), kanaele, 0, False)
   if not ok:
      return
   k = sorted(geraet.kanaele)[kanaele.index(wahl)]
   if QtWidgets.QMessageBox.question(geraet.ui, _T.t("c_geraetefunktionen.datenlogger_loeschen"),
         _T.t("c_geraetefunktionen.alle_gespeicherten_vorgaenge_von") % k) != QtWidgets.QMessageBox.Yes:
      return
   _job(geraet, _T.t("c_geraetefunktionen.loesche_datenlogger_kanal", "de") % k, lambda: geraet.commobject.logger_loeschen(k),
        lambda _: QtWidgets.QMessageBox.information(geraet.ui, _T.t("c_geraetefunktionen.datenlogger"), _T.t("c_geraetefunktionen.datenlogger_von_kanal_geloescht") % k))


def logger_auslesen(geraet):
   """Mac-App 3.1: Vorgang aus dem Datenlogger wählen (bis zu 10 je Kanal, mit Datum und Akku) und als
   .amw speichern (danach optional einem Akku zuordnen), wahlweise zusätzlich als CSV wie ChargeProfessional.
   Choose a run from the data logger (up to 10 per channel) and save as .amw, optionally also as CSV."""
   kanaele = [_T.t("c_geraetefunktionen.kanal") % k for k in sorted(geraet.kanaele)]
   wahl, ok = QtWidgets.QInputDialog.getItem(geraet.ui, _T.t("c_geraetefunktionen.datenlogger"), _T.t("c_geraetefunktionen.welcher_kanal"), kanaele, 0, False)
   if not ok:
      return
   k = sorted(geraet.kanaele)[kanaele.index(wahl)]
   co = geraet.commobject

   def liste():
      return co.logger_vorgaenge(k)
   _job(geraet, _T.t("c_geraetefunktionen.lese_datenlogger_verzeichnis_kan", "de") % k, liste, lambda v: _logger_waehlen(geraet, k, v))


def _vorgang_text(co, v):
   """Eine Zeile je Logger-Vorgang: Datum, Programm, Akku, Datenbankplatz, Dauer (5 s je Meßwert).
      One line per logger run: date, program, battery, database slot, duration (5 s per reading)."""
   kopf = v.get("kopf") or {}
   teile = []
   if kopf.get("zeit"):
      teile.append(kopf["zeit"].strftime("%d.%m.%Y %H:%M"))
   if kopf.get("prog") is not None:
      teile.append((co.b.prog_nach_code(kopf["prog"]) or {}).get("name", _T.t("c_geraetefunktionen.programm") % kopf["prog"]))
   if kopf.get("typ") is not None:
      teile.append(_T.t("c_geraetefunktionen.zellen_ah") % (A8.typ_name(kopf["typ"], co.b), kopf.get("zellen") or 0,
                                              _zahl((kopf.get("kap") or 0) / 1e7, 2)))
   if kopf.get("akkunr") is not None and kopf["akkunr"] < 40:
      teile.append(_T.t("c_geraetefunktionen.datenbankplatz") % (kopf["akkunr"] + 1))
   dauer = v.get("anzahl", 0) * 5
   teile.append(_T.t("c_geraetefunktionen.t_02d_h_messwerte") % (dauer // 3600, dauer % 3600 // 60, v.get("anzahl", 0)))
   return " · ".join(teile)


def _logger_waehlen(geraet, k, vorgaenge):
   """Vorgang wählen, mit Fortschrittsanzeige auslesen, als .amw (und auf Wunsch CSV) speichern, danach einem
      Akku zuordnen. / Choose a run, read it with a progress bar, save it as .amw (and optionally CSV), then
      assign it to a battery."""
   co = geraet.commobject
   if not vorgaenge:
      QtWidgets.QMessageBox.information(geraet.ui, _T.t("c_geraetefunktionen.datenlogger"), _T.t("c_geraetefunktionen.datenlogger_von_kanal_stehen") % k); return
   d = QtWidgets.QDialog(geraet.ui); d.setWindowTitle(_T.t("c_geraetefunktionen.datenlogger_kanal") % (geraet.name, k))
   lay = QtWidgets.QVBoxLayout(d)
   lay.addWidget(QtWidgets.QLabel(_T.t("c_geraetefunktionen.gespeicherte_vorgaenge_neuester")))
   lst = QtWidgets.QListWidget()
   for v in vorgaenge:
      lst.addItem(_vorgang_text(co, v))
   lst.setCurrentRow(0); lay.addWidget(lst)
   csv = QtWidgets.QCheckBox("Zusätzlich als CSV speichern (Format wie ChargeProfessional: Nr;U in V;I in mA;C in mAh)")
   lay.addWidget(csv)
   bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
   bb.button(QtWidgets.QDialogButtonBox.Ok).setText(_T.t("c_geraetefunktionen.auslesen"))
   bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); lay.addWidget(bb)
   d.resize(640, 360)
   if not d.exec() or lst.currentRow() < 0:
      return
   v = vorgaenge[lst.currentRow()]
   mit_csv = csv.isChecked()
   kan = geraet.kanaele[k]
   fort = QtWidgets.QProgressDialog(_T.t("c_geraetefunktionen.lese_datenlogger"), _T.t("c_geraetefunktionen.abbrechen"), 0, 100, geraet.ui)
   fort.setWindowModality(QtCore.Qt.WindowModal)
   fort.show()
   from .alckanal import ui_call

   def arbeit():
      """Kanalparameter und Meßpunkte lesen (Fortschritt über ui_call). / read channel parameters and points
         (progress via ui_call)."""
      p = co.kanalparameter(k)
      punkte = co.logger_lesen(k, lambda i, n: ui_call(lambda: (fort.setMaximum(max(n, 1)), fort.setValue(i))),
                               vorgang=v, mit_kapazitaet=True)
      return p, punkte

   def fertig(erg):
      """Kopfdaten des Vorgangs gehen vor den aktuellen Kanalparametern; ohne Kopfzeit wird der Start
         geschätzt. Gespeichert wird im Ordner „Importe“ unter dem Arbeitsordner (Einstellung).
         Header data of the run take priority over the current channel parameters; without a header time the
         start is estimated. Saved in the folder "Importe" below the working folder (setting)."""
      fort.close()
      p, punkte = erg
      if not punkte:
         QtWidgets.QMessageBox.information(geraet.ui, _T.t("c_geraetefunktionen.datenlogger"), _T.t("c_geraetefunktionen.vorgang_enthaelt_keine_messwerte")); return
      kopf = v.get("kopf") or {}
      typ = kopf.get("typ", p.typ); zellen = kopf.get("zellen", p.zellen); kap = kopf.get("kap", p.kap)
      ilad = kopf.get("ilad", p.ilad); ientl = kopf.get("ientl", p.ientl)
      prog = kopf.get("prog", p.prog)
      from . import importe
      start = kopf.get("zeit") or (datetime.datetime.now() - datetime.timedelta(seconds=punkte[-1][0]))
      reihe = importe.Messreihe(start=start, punkte=[(t[0], t[1], t[2], "") for t in punkte],
                                programm=(co.b.prog_nach_code(prog) or {}).get("name", ""),
                                quelle=_T.t("c_geraetefunktionen.datenlogger_kanal_2", "de") % (geraet.name, k))
      if not kopf.get("zeit"):
         try:
            reihe.hinweise.append(_T.t("c_geraetefunktionen.startzeit_geschaetzt_keine_kopfd", "de"))
         except Exception:
            _plog.debug("_logger_waehlen.fertig: Hinweistext anhängen", exc_info=True)
      # Mac-App 0.9.2: Importordner im Arbeitsordner aus der Einstellung (wie „Messung importieren“), nicht im
      # aktuellen Verzeichnis – das ist in der .app unter Umständen „/“.
      # Mac app 0.9.2: import folder in the working folder from the settings (as "import measurement"), not in the
      # current directory – inside the .app that may be "/".
      try:
         from . import importdialog
         ordner = importdialog.import_ordner()
      except Exception:
         _plog.debug("_logger_waehlen.fertig: Ordner-Rückfall", exc_info=True)
         ordner = os.path.join(os.getcwd(), "Importe")
      os.makedirs(ordner, exist_ok=True)
      basis = os.path.join(ordner, "%s Logger %s K%d" % (start.strftime("%Y-%m-%d %H-%M"), geraet.name.replace("/", "-"), k))
      ziel = basis + ".amw"
      try:
         importe.als_amw(reihe, ziel, kanal=k, zellen=zellen, cnenn=(kap or 0) / 1e7, ilad=(ilad or 0) / 1e4,
                         ientl=(ientl or 0) / 1e4, akkutyp_text=A8.typ_name(typ, co.b))
         if mit_csv:
            csv_schreiben(basis + ".csv", punkte)
      except Exception as e:
         QtWidgets.QMessageBox.critical(geraet.ui, _T.t("c_geraetefunktionen.datenlogger"), _T.t("c_geraetefunktionen.kann_datei_schreiben") % e); return
      from . import akkudb
      if QtWidgets.QMessageBox.question(geraet.ui, _T.t("c_geraetefunktionen.datenlogger"), _T.t("c_geraetefunktionen.messwerte_gelesen_gespeichert_ei") % (
            len(punkte), ziel, ("\n" + basis + ".csv") if mit_csv else "")) == QtWidgets.QMessageBox.Yes:
         nr = akkudb.akku_waehlen(geraet.ui, _T.t("c_geraetefunktionen.datenlogger_zuordnen"), "Akku-Nummer:", getattr(kan, "akku_nr", ""))
         if nr:
            dd = akkudb.messdatei_lesen(ziel)
            if dd and dd.get("start"):
               akkudb.messung_zuordnen(dd, nr)
   _job(geraet, _T.t("c_geraetefunktionen.lese_datenlogger_kanal", "de") % k, arbeit, fertig)


def csv_schreiben(pfad, punkte):
   """CSV wie der Export von ChargeProfessional: „Nr;U in V;I in mA;C in mAh“, Dezimalkomma.
   CSV like the export of ChargeProfessional: decimal comma, CRLF line ends."""
   with open(pfad, "w", encoding="utf-8", newline="") as f:
      f.write("Nr;U in V;I in mA;C in mAh\r\n")
      for n, t in enumerate(punkte, 1):
         c = t[3] if len(t) > 3 else 0.0
         f.write("%d;%s;%s;%s\r\n" % (n, ("%.3f" % t[1]).replace(".", ","), ("%.1f" % (t[2] * 1000)).replace(".", ","),
                                       ("%.2f" % c).replace(".", ",")))


# ------------------------------------------------------------------------------ Gerätesicherung (3.1)
def _sicherung_lesen(geraet, fertig, parent=None):
   """Alle Geräteeinstellungen mit abbrechbarer Fortschrittsanzeige lesen, dann fertig(sicherung).
      Read all device settings with a cancellable progress bar, then call fertig(backup)."""
   from . import geraetesicherung as GS
   from .alckanal import ui_call
   fort = QtWidgets.QProgressDialog(_T.t("c_geraetefunktionen.lese_geraeteeinstellungen"), _T.t("c_geraetefunktionen.abbrechen"), 0, 100, parent or geraet.ui)
   fort.setWindowModality(QtCore.Qt.WindowModal); fort.setMinimumDuration(0); fort.show()
   abbruch = []
   fort.canceled.connect(lambda: abbruch.append(1))
   co = geraet.commobject

   def arbeit():
      """Im Gerätethread lesen; Abbruch wird über die Liste „abbruch“ abgefragt.
         Read in the device thread; cancelling is polled via the list "abbruch"."""
      return GS.auslesen(co, sorted(geraet.kanaele),
                         lambda i, n, t: ui_call(lambda: (fort.setMaximum(n), fort.setValue(i), fort.setLabelText(t))),
                         lambda: bool(abbruch))

   def ende(s):
      """Fortschritt schließen und weiterreichen. / close the progress bar and pass on."""
      fort.close(); fertig(s)
   _job(geraet, _T.t("c_geraetefunktionen.lese_geraeteeinstellungen_2", "de"), arbeit, ende, parent)


def sicherung_anlegen(geraet):
   """Geräteeinstellungen lesen und als JSON-Datei speichern. / read the device settings and save them as JSON."""
   from . import geraetesicherung as GS

   def fertig(s):
      """Speicherort fragen, speichern und Zusammenfassung zeigen. / ask for a location, save, show a summary."""
      # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
      # 0.9.3 (eighth Windows test): suggested file name in the program language
      from . import texte as _TXT
      vorschlag = os.path.join(os.path.expanduser("~/Documents"), _TXT.t(
         "dateiname.geraeteeinstellungen", geraet=geraet.name.replace("/", "-"),
         zeit=datetime.datetime.now().strftime("%Y-%m-%d %H%M")))
      pfad, _ = QtWidgets.QFileDialog.getSaveFileName(geraet.ui, _T.t("c_geraetefunktionen.geraeteeinstellungen_sichern"), vorschlag, _T.t("c_geraetefunktionen.json_json"))
      if not pfad:
         return
      GS.speichern(s, pfad)
      t = _T.t("c_geraetefunktionen.gesichert_parametergruppen_daten") % (
         len(s["parameter"]), len(s["datenbank"]), len(s["kanaele"]), pfad)
      if s["fehler"]:
         t += _T.t("c_geraetefunktionen.gelesen_2") + "\n".join(s["fehler"][:12])
      QtWidgets.QMessageBox.information(geraet.ui, _T.t("c_geraetefunktionen.geraeteeinstellungen"), t)
   _sicherung_lesen(geraet, fertig)


class WiederherstellenDialog(QtWidgets.QDialog):
   """Vorschau: die Unterschiede Gerät ↔ Sicherung, Teile wählbar. / preview of the differences device ↔ backup,
   with selectable parts."""

   def __init__(self, geraet, sicherung, jetzt, hinweise):
      """Kopf, Unterschiedstabelle und ein Haken je Teil (Kanaleinstellungen ab Werk nicht angehakt).
         Header, table of differences and one tick per part (channel settings not ticked by default)."""
      from . import geraetesicherung as GS
      super().__init__(geraet.ui)
      self.setWindowTitle(_T.t("c_geraetefunktionen.geraeteeinstellungen_wiederherst") % geraet.name)
      lay = QtWidgets.QVBoxLayout(self)
      g = sicherung.get("geraet", {})
      kopf = QtWidgets.QLabel(_T.t("c_geraetefunktionen.sicherung_vom_serien_nr") % (
         sicherung.get("datum", "?").replace("T", " "), g.get("name"), g.get("firmware") or "?", g.get("seriennummer") or "?"))
      kopf.setWordWrap(True); lay.addWidget(kopf)
      if hinweise:
         h = QtWidgets.QLabel("\n".join(hinweise)); h.setWordWrap(True); h.setStyleSheet("color:#b33"); lay.addWidget(h)
      self.diff = GS.vergleichen(sicherung, jetzt)
      tab = QtWidgets.QTableWidget(len(self.diff), 3)
      tab.setHorizontalHeaderLabels([_T.t("c_geraetefunktionen.wert"), _T.t("c_geraetefunktionen.jetzt_geraet"), _T.t("c_geraetefunktionen.aus_sicherung")])
      tab.horizontalHeader().setStretchLastSection(True)
      for r, (teil, stelle, ist, soll) in enumerate(self.diff):
         for c, t in enumerate((stelle, ist, soll)):
            tab.setItem(r, c, QtWidgets.QTableWidgetItem(t))
      tab.resizeColumnsToContents()
      lay.addWidget(QtWidgets.QLabel(_T.t("c_geraetefunktionen.unterschiede") % len(self.diff) if self.diff else _T.t("c_geraetefunktionen.geraet_sicherung_stimmen_ueberei")))
      lay.addWidget(tab)
      self.haken = {}
      for teil, text in GS.TEILE:
         n = sum(1 for d in self.diff if d[0] == teil)
         cb = QtWidgets.QCheckBox(_T.t("c_geraetefunktionen.unterschiede_2") % (text.text(), n))
         cb.setChecked(n > 0 and teil != "kanaele"); cb.setEnabled(n > 0)
         self.haken[teil] = cb; lay.addWidget(cb)
      bb = QtWidgets.QDialogButtonBox()
      self.los = bb.addButton(_T.t("c_geraetefunktionen.ausgewaehlte_teile_ins_geraet"), QtWidgets.QDialogButtonBox.AcceptRole)
      bb.addButton(QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self.resize(760, 560)

   def teile(self):
      return [t for t, cb in self.haken.items() if cb.isChecked()]


def sicherung_zurueck(geraet):
   """Sicherung laden, auf Passung zum Gerät prüfen, Unterschiede zeigen, den jetzigen Stand automatisch sichern
      und erst dann die gewählten Teile schreiben.
      Load a backup, check that it fits the device, show the differences, save the current state automatically
      and only then write the chosen parts."""
   from . import geraetesicherung as GS
   pfad, _ = QtWidgets.QFileDialog.getOpenFileName(geraet.ui, _T.t("c_geraetefunktionen.geraeteeinstellungen_wiederherst_2"),
                                                   os.path.expanduser("~/Documents"), _T.t("c_geraetefunktionen.json_json"))
   if not pfad:
      return
   try:
      s = GS.laden(pfad)
   except Exception as e:
      QtWidgets.QMessageBox.critical(geraet.ui, _T.t("c_geraetefunktionen.geraeteeinstellungen"), _T.t("c_geraetefunktionen.datei_lesbar") % e); return
   ok, hinweise = GS.passt(s, geraet.commobject)
   if not ok:
      QtWidgets.QMessageBox.critical(geraet.ui, _T.t("c_geraetefunktionen.geraeteeinstellungen"), _T.t("c_geraetefunktionen.sicherung_passt_diesem_geraet") +
                                     "\n".join(hinweise)); return

   def fertig(jetzt):
      """Mit dem gelesenen jetzigen Stand die Vorschau zeigen und schreiben. / show the preview with the current
         state read and write."""
      d = WiederherstellenDialog(geraet, s, jetzt, hinweise)
      if not d.exec() or not d.teile():
         return
      teile = d.teile()
      if QtWidgets.QMessageBox.question(geraet.ui, _T.t("c_geraetefunktionen.geraeteeinstellungen"), _T.t("c_geraetefunktionen.wirklich_ins_geraet_schreiben") % ", ".join(dict(GS.TEILE)[t].text() for t in teile)) != QtWidgets.QMessageBox.Yes:
         return
      from . import plattform
      ordner = os.path.join(plattform.daten_ordner(), "Gerätesicherungen")
      os.makedirs(ordner, exist_ok=True)
      GS.speichern(jetzt, os.path.join(ordner, "%s vor Wiederherstellen %s.json" % (
         geraet.name.replace("/", "-"), datetime.datetime.now().strftime("%Y-%m-%d %H%M%S"))))
      co = geraet.commobject

      def arbeit():
         return GS.wiederherstellen(co, s, teile)

      def ende(fehler):
         """Ergebnis und Ablageort der vorherigen Sicherung melden. / report the result and where the previous
            backup is stored."""
         QtWidgets.QMessageBox.information(geraet.ui, _T.t("c_geraetefunktionen.geraeteeinstellungen"), _T.t("c_geraetefunktionen.wiederhergestellt") + (
            _T.t("c_geraetefunktionen.geschrieben") + "\n".join(fehler[:15]) if fehler else "") +
            _T.t("c_geraetefunktionen.vorherige_stand_liegt") + ordner)
      _job(geraet, _T.t("c_geraetefunktionen.schreibe_geraeteeinstellungen", "de"), arbeit, ende)
   _sicherung_lesen(geraet, fertig)


# ------------------------------------------------------------------------------ Firmware-Hinweise (3.1)
def firmware_hinweis(geraet):
   """Mac-App 3.1/3.2: Hinweise zur Firmware (kein Flashen in der App). Aufspielhinweis aus der ELV-Datei
   hinweis.txt, Versionsinfos, Conrad-Paket. / firmware notes (no flashing in the app)."""
   co = geraet.commobject
   t = (_T.t("c_geraetefunktionen.firmware_geraet_akku_werkzeug")) % (
        _e(co.b.name), _e(getattr(co, "version", "") or "unbekannt"))
   m = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, _T.t("c_geraetefunktionen.firmware_hinweise"), t, QtWidgets.QMessageBox.Ok, geraet.ui)
   m.setTextFormat(QtCore.Qt.RichText)
   # Mac-App 0.9.2: Knopf „Unterlagen und Artikel …“ / button "documents and articles …"
   from . import texte as _T092
   u = m.addButton(_T092.t("unterlagen.knopf"), QtWidgets.QMessageBox.ActionRole)
   m.exec()
   if m.clickedButton() is u:
      unterlagen_zeigen(geraet)


# ------------------------------------------------------------------------------ Unterlagen und Artikel (0.9.2)
def unterlagen_dialog(parent, treiber, name=""):
   """Mac-App 0.9.2: Fenster „Unterlagen und Artikel“ eines Treibers (ohne Netzabfrage; Links öffnen erst beim
   Anklicken im Standardbrowser). / window "documents and articles" of a driver (no network access; links open
   only when clicked, in the default browser)."""
   from . import unterlagen as _U
   d = QtWidgets.QDialog(parent)
   d.setWindowTitle("%s – %s" % (_T.t("unterlagen.titel"), name) if name else _T.t("unterlagen.titel"))
   d.resize(760, 560)
   lay = QtWidgets.QVBoxLayout(d)
   tb = QtWidgets.QTextBrowser(d)
   tb.setOpenExternalLinks(True)
   tb.setHtml(_U.html_text(treiber, _T.sprache()))
   lay.addWidget(tb)
   bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close, d)
   bb.rejected.connect(d.reject)
   lay.addWidget(bb)
   d.browser = tb
   return d


def unterlagen_zeigen(geraet):
   """Unterlagen des Treibers dieses Geräts zeigen. / show the documents of this device's driver."""
   co = geraet.commobject
   b = getattr(co, "b", None)
   key = getattr(b, "schluessel", "") or getattr(geraet, "modell", "")
   unterlagen_dialog(geraet.ui, key, getattr(b, "name", "") or key).exec()
