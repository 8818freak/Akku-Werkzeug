# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Dialog zum Import fremder Meßreihen (ChargeProfessional, Logview, allgemeine CSV, ältere .amw) als Vorgang
# eines Akkus.
# Mac app extension to pyalc7t (GPLv2 or later):
# dialog for importing foreign measurement series as a run of a battery.
#
# Ablauf / flow: importe.erkennen → Leser → importe.als_amw (Arbeitsordner/Importe) →
# akkudb.messdatei_lesen → akkudb.messung_zuordnen(d, nummer).
# Die Kernlogik importieren(pfad, nummer, optionen) ist ohne Dialog testbar.
# The core logic importieren(pfad, nummer, optionen) is testable without the dialog.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import importe as IMP

NAME = "pyalc7t"
FORMATNAMEN = {"chargeprofessional": "ELV ChargeProfessional (CSV)", "logview": T.KText("c_importdialog.logview_csv"),
               "csv": T.KText("c_importdialog.allgemeine_csv_spalten_zuordnen"), "amw": T.KText("c_importdialog.eigene_messdatei_amw"), "unbekannt": "unbekannt"}


def _u(text):
   """Mac-App 0.9.2: Anzeige-Text in die Programmsprache (Deutsch bleibt; sonst Übersetzungstabelle). Für Zeilen im
   Ergebnisfeld und in der Vorschau, die qt_sprache nicht umhüllt (setHtml/setPlainText).
   Mac app 0.9.2: display text into the program language (German stays; otherwise translation table). For lines in
   the result box and preview that qt_sprache does not wrap (setHtml/setPlainText)."""
   from . import texte as T
   return T.uebersetzen(str(text))


def _ah(x):
   """Mac-App 0.9.2: Ah-Wert mit drei Stellen und dem Dezimalzeichen der Programmsprache.
   Mac app 0.9.2: Ah value with three places and the decimal sign of the program language."""
   from . import texte as T
   return T.Zahl(x, 3).text(T.sprache())


def _datum_zeit(d):
   """Mac-App 0.9.2: Datum und Uhrzeit im Format der Programmsprache (Deutsch TT.MM.JJJJ HH:MM).
   Mac app 0.9.2: date and time in the format of the program language (German DD.MM.YYYY HH:MM)."""
   from . import texte as T
   return "%s %s" % (T.Datum(d).text(T.sprache()), d.strftime("%H:%M"))


# --------------------------------------------------------------------------- Kern / core
def arbeitsordner():
   """Arbeitsordner der App (ALCCONFIG workdir), sonst aktueller Ordner.
   Working folder of the app (ALCCONFIG workdir), else current folder."""
   try:
      from .alcconfig import ALCCONFIG
      w = ALCCONFIG.get(NAME, "workdir", os.getcwd())
      if w and os.path.isdir(w):
         return w
   except Exception:
      pass
   return os.getcwd()


def import_ordner():
   return os.path.join(arbeitsordner(), "Importe")


def reihe_lesen(pfad, optionen=None):
   """Meßreihe gemäß Optionen lesen.  Liefert (reihe, format).
   Read a measurement series according to the options.  Returns (series, format).

   optionen: format ("auto" oder Formatname), start (datetime), intervall (s), richtung ("auto"|"laden"|
   "entladen"), zuordnung (dict für lesen_csv)."""
   o = dict(optionen or {})
   fmt = o.get("format") or "auto"
   if fmt == "auto":
      fmt = IMP.erkennen(pfad)["format"]
   if fmt == "chargeprofessional":
      return IMP.lesen_chargeprofessional(pfad, start=o.get("start"), intervall=o.get("intervall") or 5,
                                          richtung=o.get("richtung") or "auto"), fmt
   if fmt == "logview":
      return IMP.lesen_logview(pfad, start=o.get("start")), fmt
   if fmt == "amw":
      return IMP.lesen_amw(pfad, start=o.get("start")), fmt
   if fmt == "csv":
      if not o.get("zuordnung"):
         raise ValueError(T.KText("c_importdialog.allgemeine_csv_spalten_zuordnen_2"))
      zo = dict(o["zuordnung"])
      if o.get("start") and not zo.get("start"):
         zo["start"] = o["start"]
      return IMP.lesen_csv(pfad, zo), fmt
   raise ValueError(T.KText("c_importdialog.format_datei_wurde_erkannt"))


def _vorlagewerte(nummer):
   """Zellen, Kapazität, Ströme und Akkutyp aus der Akkuvorlage holen.
   Fetch cells, capacity, currents and battery type from the battery's template."""
   from .akkudb import akku
   a = akku(nummer)
   if a is None:
      raise ValueError(T.KText("c_importdialog.akku_erfasst") % nummer)
   from .alccore import dict_akku_typ
   return dict(zellen=a["zellen"] or 0, cnenn=a["cnenn"] or 0.0, ilad=a["ilad"] or 0.0, ientl=a["ientl"] or 0.0,
               akkutyp_text=dict_akku_typ.get(a["akkutyp"], "NiCd/NiMH") if a["akkutyp"] is not None else "NiCd/NiMH")


def _freier_name(ordner, name):
   """Freien Dateinamen bilden („name (2)“ usw.), damit nichts überschrieben wird.
   Build a free file name ("name (2)" etc.) so that nothing gets overwritten."""
   ziel = os.path.join(ordner, name)
   stamm, endung = os.path.splitext(ziel)
   i = 2
   while os.path.exists(ziel):
      ziel = "%s (%d)%s" % (stamm, i, endung); i += 1
   return ziel


def importieren(pfad, nummer, optionen=None):
   """Eine Datei als Vorgang des Akkus nummer importieren.
   Import one file as a run of battery nummer.

   optionen (alle optional / all optional): format, start, intervall, richtung, zuordnung (siehe reihe_lesen),
   kanal (Std. 1), zellen, cnenn, ilad, ientl, akkutyp_text (Std. aus der Vorlage des Akkus / default from the
   battery's template), ordner (Ziel der .amw, Std. <Arbeitsordner>/Importe), doppelt_erlaubt (False: eine schon
   zugeordnete Messung gleichen Starts wird nicht noch einmal eingetragen).
   Liefert dict(ziel, d, format, hinweise, zusammenfassung, doppelt) – doppelt = Nummer des Akkus, dem die
   Messung schon gehört (dann wurde nichts eingetragen), sonst None.
   Returns dict(...) – doppelt = number of the battery that already owns the measurement (then nothing was
   entered), else None."""
   from . import akkudb
   o = dict(optionen or {})
   gefunden = akkudb.nummer_belegt(nummer)
   if not gefunden:
      raise ValueError(T.KText("c_importdialog.akku_erfasst") % nummer)
   nummer = gefunden
   werte = _vorlagewerte(nummer)
   for k in ("zellen", "cnenn", "ilad", "ientl", "akkutyp_text"):
      if o.get(k) not in (None, ""):
         werte[k] = o[k]
   reihe, fmt = reihe_lesen(pfad, o)
   if not reihe.original and not reihe.punkte:
      raise ValueError(T.KText("c_importdialog.datei_enthaelt_keine_messwerte"))
   zs = IMP.zusammenfassung(reihe) if reihe.punkte else None
   ordner = o.get("ordner") or import_ordner()
   os.makedirs(ordner, exist_ok=True)
   try:
      from . import plattform
      teil = plattform.dateiname_teil(nummer)
   except Exception:
      teil = nummer.replace("/", "-")
   stamm = os.path.splitext(os.path.basename(pfad))[0]
   zeit = (reihe.start or datetime.datetime.now()).strftime("%Y-%m-%d %H-%M")
   ziel = _freier_name(ordner, T.kennung("%s Akku %s %s.amw") % (zeit, teil, stamm))
   IMP.als_amw(reihe, ziel, kanal=o.get("kanal") or reihe.meta.get("kanal") or 1, **werte)
   d = akkudb.messdatei_lesen(ziel)
   if not d or not d["start"]:
      raise ValueError(T.KText("c_importdialog.umgewandelte_messdatei_lesbar") % ziel)
   if d["kanal"] is None:
      d["kanal"] = int(o.get("kanal") or 1)
   erg = dict(ziel=ziel, d=d, format=fmt, hinweise=list(reihe.hinweise), zusammenfassung=zs, doppelt=None, nummer=nummer)
   schon = akkudb.zugeordnet_an(d)
   if schon and not o.get("doppelt_erlaubt"):
      erg["doppelt"] = schon
      return erg
   akkudb.messung_zuordnen(d, nummer)
   return erg


# --------------------------------------------------------------------------- Dialog
class _Kombi(QtWidgets.QComboBox):
   """Auswahlliste, die per Datenwert gesetzt wird (unbekannt → erster Eintrag).
   Combo box set by data value (unknown → first entry)."""
   def setze(self, daten):
      i = self.findData(daten)
      self.setCurrentIndex(max(0, i))


class ImportDialog(QtWidgets.QDialog):
   """Meßreihen anderer Programme als Vorgang eines Akkus übernehmen.
   Take over measurement series of other programs as a run of a battery."""

   def __init__(self, parent=None, nummer=None, dateien=None):
      """Dialog aufbauen: Dateiliste, Vorschau, Formatseiten, Akkufelder, Knöpfe.
      Build the dialog: file list, preview, format pages, battery fields, buttons."""
      super().__init__(parent)
      self.setWindowTitle(T.t("c_importdialog.messungen_importieren_2"))
      self.resize(900, 720)
      self.info = None
      lay = QtWidgets.QVBoxLayout(self)
      # Dateien / files
      zeile = QtWidgets.QHBoxLayout()
      self.liste = QtWidgets.QListWidget(); self.liste.setMaximumHeight(90)
      self.liste.currentRowChanged.connect(self._datei_gewaehlt)
      zeile.addWidget(self.liste, 1)
      knoepfe = QtWidgets.QVBoxLayout()
      b = QtWidgets.QPushButton(T.t("c_importdialog.dateien_waehlen")); b.clicked.connect(self._dateien_waehlen); knoepfe.addWidget(b)
      b = QtWidgets.QPushButton(T.t("c_importdialog.entfernen")); b.clicked.connect(self._entfernen); knoepfe.addWidget(b)
      knoepfe.addStretch(1)
      zeile.addLayout(knoepfe)
      lay.addLayout(zeile)
      # Vorschau / preview
      self.vorschau = QtWidgets.QPlainTextEdit(); self.vorschau.setReadOnly(True)
      self.vorschau.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
      f = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont); self.vorschau.setFont(f)
      self.vorschau.setMaximumHeight(150)
      lay.addWidget(QtWidgets.QLabel(T.t("c_importdialog.anfang_datei")))
      lay.addWidget(self.vorschau)
      # Format
      fz = QtWidgets.QHBoxLayout()
      fz.addWidget(QtWidgets.QLabel(T.t("c_importdialog.format")))
      self.format = _Kombi()
      for k in ("chargeprofessional", "logview", "csv", "amw"):
         self.format.addItem(FORMATNAMEN[k], k)
      self.format.currentIndexChanged.connect(self._format_gewechselt)
      fz.addWidget(self.format)
      self.erkannt = QtWidgets.QLabel(); self.erkannt.setStyleSheet("color: gray")
      fz.addWidget(self.erkannt, 1)
      lay.addLayout(fz)
      self.stapel = QtWidgets.QStackedWidget()
      self.stapel.addWidget(self._seite_cp())
      self.stapel.addWidget(self._seite_logview())
      self.stapel.addWidget(self._seite_csv())
      self.stapel.addWidget(self._seite_amw())
      lay.addWidget(self.stapel)
      # Akku
      ag = QtWidgets.QGroupBox(T.t("c_importdialog.akku"))
      al = QtWidgets.QGridLayout(ag)
      self.akku = QtWidgets.QLineEdit(nummer or ""); self.akku.setPlaceholderText(T.t("c_importdialog.akkunummer"))
      self.akku.editingFinished.connect(self._akku_vorbelegen)
      b = QtWidgets.QPushButton(T.t("c_importdialog.waehlen")); b.clicked.connect(self._akku_waehlen)
      self.akku_info = QtWidgets.QLabel(); self.akku_info.setStyleSheet("color: gray")
      al.addWidget(QtWidgets.QLabel(T.t("c_importdialog.nummer")), 0, 0); al.addWidget(self.akku, 0,
                                                                                       1); al.addWidget(b, 0, 2)
      al.addWidget(self.akku_info, 0, 3, 1, 3)
      self.zellen = QtWidgets.QSpinBox(); self.zellen.setRange(0, 40)
      self.cnenn = QtWidgets.QDoubleSpinBox(); self.cnenn.setDecimals(3); self.cnenn.setRange(0, 500); self.cnenn.setSuffix(" Ah")
      self.ilad = QtWidgets.QDoubleSpinBox(); self.ilad.setDecimals(3); self.ilad.setRange(0, 50); self.ilad.setSuffix(" A")
      self.ientl = QtWidgets.QDoubleSpinBox(); self.ientl.setDecimals(3); self.ientl.setRange(0, 50); self.ientl.setSuffix(" A")
      self.kanal = QtWidgets.QSpinBox(); self.kanal.setRange(1, 9)
      self.kanal.setToolTip(T.t("c_importdialog.kanalnummer_unter_messung_verlauf"))
      # in zwei Zeilen zu je drei Feldern / in two rows of three fields
      paare = ((T.KText("c_importdialog.zellen"), self.zellen), (T.KText("c_importdialog.nennkapazitaet"), self.cnenn), (T.KText("c_importdialog.kanal"), self.kanal),
               (T.KText("c_importdialog.ladestrom"), self.ilad), (T.KText("c_importdialog.entladestrom"), self.ientl))
      for j, (t, w) in enumerate(paare):
         r, s = 1 + j // 3, 2 * (j % 3)
         al.addWidget(QtWidgets.QLabel(t), r, s); al.addWidget(w, r, s + 1)
      lay.addWidget(ag)
      # Ergebnis / result
      self.ergebnis = QtWidgets.QTextBrowser(); self.ergebnis.setMaximumHeight(130)
      lay.addWidget(self.ergebnis)
      unten = QtWidgets.QHBoxLayout()
      b = QtWidgets.QPushButton(T.t("c_importdialog.probe_lesen")); b.clicked.connect(self.probe); unten.addWidget(b)
      try:
         from .akkudb import hilfeknopf
         unten.addWidget(hilfeknopf(self, "import"))
      except Exception:
         _plog.debug("ImportDialog.__init__: nur Hilfeknopf", exc_info=True)
      unten.addStretch(1)
      self.los1 = QtWidgets.QPushButton(T.t("c_importdialog.diese_datei_importieren")); self.los1.clicked.connect(lambda: self.importieren(False))
      self.losalle = QtWidgets.QPushButton(T.t("c_importdialog.alle_importieren")); self.losalle.clicked.connect(lambda: self.importieren(True))
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen")); zu.clicked.connect(self.accept)
      for w in (self.los1, self.losalle, zu):
         unten.addWidget(w)
      lay.addLayout(unten)
      self.importiert = 0
      if nummer:
         self._akku_vorbelegen()
      for p in dateien or []:
         self._datei_hinzu(p)
      if self.liste.count():
         self.liste.setCurrentRow(0)
      self._knoepfe()

   # --- Seiten / pages
   def _startfeld(self):
      """Ankreuzfeld plus Datum/Uhrzeit für eine abweichende Startzeit.
      Checkbox plus date/time field for an overriding start time."""
      cb = QtWidgets.QCheckBox(T.t("c_importdialog.startzeit"))
      dt = QtWidgets.QDateTimeEdit(QtCore.QDateTime.currentDateTime()); dt.setDisplayFormat("dd.MM.yyyy HH:mm:ss")
      dt.setCalendarPopup(True); dt.setEnabled(False)
      cb.toggled.connect(dt.setEnabled)
      return cb, dt

   def _seite_cp(self):
      """Einstellseite für ChargeProfessional (Start, Intervall, Richtung).
      Settings page for ChargeProfessional (start, interval, direction)."""
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
      self.cp_start_an, self.cp_start = self._startfeld()
      self.cp_start_an.setChecked(True)
      f.addRow(self.cp_start_an, self.cp_start)
      self.cp_intervall = QtWidgets.QDoubleSpinBox(); self.cp_intervall.setRange(0.1, 3600); self.cp_intervall.setValue(5)
      self.cp_intervall.setSuffix(" s")
      f.addRow(T.t("c_importdialog.messintervall"), self.cp_intervall)
      self.cp_richtung = _Kombi()
      for t, d in ((T.t("c_importdialog.automatisch_erkennen"), "auto"), (T.t("c_importdialog.laden"), "laden"),
                   (T.t("c_importdialog.entladen"), "entladen")):
         self.cp_richtung.addItem(t, d)
      f.addRow(T.t("c_importdialog.richtung"), self.cp_richtung)
      return w

   def _seite_logview(self):
      """Einstellseite für LogView (nur Startzeit). / Settings page for LogView (start time only)."""
      w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
      self.lv_start_an, self.lv_start = self._startfeld()
      f.addRow(self.lv_start_an, self.lv_start)
      f.addRow(QtWidgets.QLabel(T.t("c_importdialog.spalten_einheiten_aus_kopfzeile")))
      return w

   def _seite_csv(self):
      """Einstellseite für allgemeine CSV: Spaltenzuordnung, Einheiten, Trenner, Kopfzeilen.
      Settings page for generic CSV: column mapping, units, separator, header lines."""
      w = QtWidgets.QWidget(); g = QtWidgets.QGridLayout(w); g.setContentsMargins(0, 0, 0, 0)
      self.sp = {}
      for j, (schl, titel) in enumerate((("zeit", T.KText("detail.zeit")), ("spannung", T.KText("detail.spannung")), ("strom", T.KText("detail.strom")),
                                         ("kapazitaet", T.KText("c_importdialog.kapazitaet")), ("richtung",
                                                                                                T.KText("c_importdialog.richtung_2")))):
         cb = _Kombi(); self.sp[schl] = cb
         g.addWidget(QtWidgets.QLabel(titel + ":"), j, 0); g.addWidget(cb, j, 1)
      self.zeit_art = _Kombi()
      for t, d in ((T.t("c_importdialog.sekunden"), "sekunden"), (T.t("c_importdialog.minuten"), "minuten"),
                   ("hh:mm:ss", "hh:mm:ss"), (T.t("c_importdialog.datum_uhrzeit"), "datum_zeit")):
         self.zeit_art.addItem(t, d)
      self.u_einheit = _Kombi(); self.u_einheit.addItem("V", 1.0); self.u_einheit.addItem("mV", 0.001)
      self.i_einheit = _Kombi(); self.i_einheit.addItem("A", 1.0); self.i_einheit.addItem("mA", 0.001)
      self.c_einheit = _Kombi(); self.c_einheit.addItem("Ah", 1.0); self.c_einheit.addItem("mAh", 0.001)
      self.vorzeichen = _Kombi()
      for t, d in ((T.t("c_importdialog.laden_positiv"), "laden_positiv"), (T.t("c_importdialog.entladen_positiv"), "entladen_positiv"),
                   (T.t("c_importdialog.ohne_vorzeichen_richtung_schaetzen"), "ohne")):
         self.vorzeichen.addItem(t, d)
      g.addWidget(self.zeit_art, 0, 2); g.addWidget(self.u_einheit, 1, 2); g.addWidget(self.i_einheit, 2, 2)
      g.addWidget(self.vorzeichen, 2, 3); g.addWidget(self.c_einheit, 3, 2)
      self.trenner = _Kombi()
      for t, d in (("automatisch", None), (T.t("c_importdialog.semikolon"), ";"), (T.t("c_importdialog.komma"), ","),
                   (T.t("c_importdialog.tabulator"), "\t"), (T.t("c_importdialog.leerzeichen"), " ")):
         self.trenner.addItem(t, d)
      self.dezimal = _Kombi()
      for t, d in (("automatisch", None), (T.t("c_importdialog.komma"), ","), (T.t("c_importdialog.punkt"), ".")):
         self.dezimal.addItem(t, d)
      self.kopfzeilen = QtWidgets.QSpinBox(); self.kopfzeilen.setRange(0, 200)
      self.intervall = QtWidgets.QDoubleSpinBox(); self.intervall.setRange(0.1, 3600); self.intervall.setValue(1); self.intervall.setSuffix(" s")
      self.csv_start_an, self.csv_start = self._startfeld()
      g.addWidget(QtWidgets.QLabel(T.t("c_importdialog.trenner")), 0, 4); g.addWidget(self.trenner, 0, 5)
      g.addWidget(QtWidgets.QLabel(T.t("c_importdialog.dezimalzeichen")), 1, 4); g.addWidget(self.dezimal, 1, 5)
      g.addWidget(QtWidgets.QLabel(T.t("c_importdialog.kopfzeilen_ueberspringen")), 2, 4); g.addWidget(self.kopfzeilen,
                                                                                                       2, 5)
      g.addWidget(QtWidgets.QLabel(T.t("c_importdialog.abstand_ohne_zeitspalte")), 3, 4); g.addWidget(self.intervall,
                                                                                                      3, 5)
      g.addWidget(self.csv_start_an, 4, 4); g.addWidget(self.csv_start, 4, 5)
      g.setColumnStretch(1, 1)
      return w

   def _seite_amw(self):
      """Hinweisseite für eigene .amw-Dateien. / Info page for own .amw files."""
      w = QtWidgets.QWidget(); f = QtWidgets.QVBoxLayout(w); f.setContentsMargins(0, 0, 0, 0)
      f.addWidget(QtWidgets.QLabel(T.t("c_importdialog.eigene_messdateien_unveraendert_uebernom")))
      return w

   # --- Dateien / files
   def _dateien_waehlen(self):
      """Dateiauswahl öffnen und gewählte Dateien in die Liste aufnehmen.
      Open the file picker and add the chosen files to the list."""
      pfade, _ = QtWidgets.QFileDialog.getOpenFileNames(self, T.t("c_importdialog.messdateien_waehlen"), arbeitsordner(),
                                                        T.t("c_importdialog.messdaten_csv_txt_amw"))
      for p in pfade:
         self._datei_hinzu(p)
      if pfade:
         self.liste.setCurrentRow(self.liste.count() - len(pfade))
      self._knoepfe()

   def _datei_hinzu(self, pfad):
      """Datei in die Liste aufnehmen, Doppelte überspringen. / Add a file to the list, skip duplicates."""
      for i in range(self.liste.count()):
         if self.liste.item(i).data(QtCore.Qt.UserRole) == pfad:
            return
      it = QtWidgets.QListWidgetItem(os.path.basename(pfad)); it.setData(QtCore.Qt.UserRole, pfad)
      it.setToolTip(pfad)
      self.liste.addItem(it)

   def _entfernen(self):
      """Gewählte Datei aus der Liste nehmen. / Remove the selected file from the list."""
      r = self.liste.currentRow()
      if r >= 0:
         self.liste.takeItem(r)
      self._knoepfe()

   def _pfad(self):
      it = self.liste.currentItem()
      return it.data(QtCore.Qt.UserRole) if it else None

   def _knoepfe(self):
      self.los1.setEnabled(self.liste.count() > 0)
      self.losalle.setEnabled(self.liste.count() > 1)

   def _datei_gewaehlt(self, *a):
      """Vorschau zeigen, Format erkennen und Felder vorbelegen (Startzeit = Dateidatum).
      Show the preview, detect the format and prefill fields (start time = file date)."""
      pfad = self._pfad()
      self.vorschau.clear(); self.erkannt.clear(); self.info = None
      if not pfad:
         return
      try:
         text, _ = IMP._text_lesen(pfad)
      except Exception as e:
         self.vorschau.setPlainText(_u(T.KText("c_importdialog.lesbar")) % e); return
      self.vorschau.setPlainText("\n".join(text.splitlines()[:25]))
      self.info = IMP.erkennen(pfad)
      fmt = self.info["format"]
      self.erkannt.setText(_u(T.KText("c_importdialog.erkannt")) % _u(FORMATNAMEN.get(fmt, fmt)))
      if fmt in ("chargeprofessional", "logview", "csv", "amw"):
         self.format.setze(fmt)
      else:
         self.format.setze("csv")
      self._csv_vorbelegen()
      zeit = datetime.datetime.fromtimestamp(os.path.getmtime(pfad))
      for feld in (self.cp_start, self.lv_start, self.csv_start):
         feld.setDateTime(QtCore.QDateTime(zeit))
      self._format_gewechselt()

   def _csv_vorbelegen(self):
      """Spaltenzuordnung, Einheiten und Zeitformat aus Kopfzeile und Beispielzeilen raten.
      Guess column mapping, units and time format from the header and sample rows."""
      info = self.info or {}
      spalten = info.get("spalten") or []
      for cb in self.sp.values():
         cb.clear(); cb.addItem(T.t("c_importdialog.keine", "de"), None)
         for j, n in enumerate(spalten):
            cb.addItem("%d: %s" % (j + 1, n), j)
      try:
         z = IMP._logview_spalten(spalten)
      except Exception:
         _plog.debug("ImportDialog._csv_vorbelegen: Vorbelegung der Spalten", exc_info=True)
         z = {}
      for schl, quelle in (("zeit", "zeit"), ("spannung", "spannung"), ("strom", "strom"),
                           ("kapazitaet", "ladung"), ("richtung", "richtung")):
         self.sp[schl].setze(z.get(quelle))
      if self.sp["spannung"].currentData() is None and len(spalten) >= 2:
         self.sp["spannung"].setze(1)
      # Einheiten aus den Spaltennamen raten / guess units from the column names
      def name(schl):
         j = self.sp[schl].currentData()
         return (spalten[j] if j is not None and j < len(spalten) else "").lower()
      self.u_einheit.setze(0.001 if "mv" in name("spannung") else 1.0)
      self.i_einheit.setze(0.001 if "ma" in name("strom") else 1.0)
      self.c_einheit.setze(0.001 if "mah" in name("kapazitaet") else 1.0)
      if self.sp["richtung"].currentData() is not None:
         self.vorzeichen.setze("ohne")
      beispiel = [r[self.sp["zeit"].currentData()] for r in info.get("beispiel", [])
                  if self.sp["zeit"].currentData() is not None and len(r) > self.sp["zeit"].currentData()]
      if beispiel and ":" in beispiel[0]:
         self.zeit_art.setze("datum_zeit" if ("." in beispiel[0] or "-" in beispiel[0]) and " " in beispiel[0].strip() else "hh:mm:ss")
      elif "min" in name("zeit"):
         self.zeit_art.setze("minuten")
      else:
         self.zeit_art.setze("sekunden")
      self.trenner.setze(info.get("trenner"))
      self.dezimal.setze(info.get("dezimal"))
      kz = info.get("kopfzeile")
      self.kopfzeilen.setValue(kz + 1 if kz is not None else 0)

   def _format_gewechselt(self, *a):
      """Passende Formatseite zeigen; bei .amw die Akkufelder sperren (Werte stehen in der Datei).
      Show the matching format page; for .amw lock the battery fields (values are in the file)."""
      fmt = self.format.currentData()
      self.stapel.setCurrentIndex(("chargeprofessional", "logview", "csv", "amw").index(fmt))
      amw = fmt == "amw"
      for w in (self.zellen, self.cnenn, self.ilad, self.ientl, self.kanal):
         w.setEnabled(not amw)

   # --- Akku
   def _akku_waehlen(self):
      """Akku aus der Datenbank wählen lassen. / Let the user pick a battery from the database."""
      from .akkudb import akku_waehlen
      nr = akku_waehlen(self, T.t("c_importdialog.import"), T.t("c_importdialog.messung_welchem_akku_zuordnen"),
                        self.akku.text().strip())
      if nr:
         self.akku.setText(nr)
         self._akku_vorbelegen()

   def _akku_vorbelegen(self):
      """Akkunummer prüfen und Zellen/Kapazität/Ströme aus dem Akku übernehmen.
      Check the battery number and take cells/capacity/currents from the battery."""
      from .akkudb import akku, nummer_belegt
      nr = nummer_belegt(self.akku.text().strip()) if self.akku.text().strip() else None
      if not nr:
         self.akku_info.setText(T.t("c_importdialog.erfasst") if self.akku.text().strip() else ""); return
      a = akku(nr)
      self.akku.setText(nr)
      self.akku_info.setText(" · ".join(x for x in (a["bezeichnung"],
                                                    a["vname"]) if x) or T.t("c_importdialog.kein_akkutyp"))
      self.zellen.setValue(a["zellen"] or 0); self.cnenn.setValue(a["cnenn"] or 0)
      self.ilad.setValue(a["ilad"] or 0); self.ientl.setValue(a["ientl"] or 0)

   # --- Optionen und Ablauf / options and flow
   def optionen(self, fmt=None):
      """Dialogfelder zu einem Optionen-dict für importieren() bündeln.
      Bundle the dialog fields into an options dict for importieren()."""
      fmt = fmt or self.format.currentData()
      o = dict(format=fmt, kanal=self.kanal.value(), zellen=self.zellen.value() or None,
               cnenn=self.cnenn.value() or None, ilad=self.ilad.value() or None, ientl=self.ientl.value() or None)
      if fmt == "chargeprofessional":
         o.update(intervall=self.cp_intervall.value(), richtung=self.cp_richtung.currentData())
         if self.cp_start_an.isChecked():
            o["start"] = self.cp_start.dateTime().toPython()
      elif fmt == "logview":
         if self.lv_start_an.isChecked():
            o["start"] = self.lv_start.dateTime().toPython()
      elif fmt == "csv":
         zo = dict(zeit=self.sp["zeit"].currentData(), zeit_art=self.zeit_art.currentData(),
                   spannung=self.sp["spannung"].currentData(), spannung_faktor=self.u_einheit.currentData(),
                   strom=self.sp["strom"].currentData(), strom_faktor=self.i_einheit.currentData(),
                   strom_vorzeichen=self.vorzeichen.currentData(), kapazitaet=self.sp["kapazitaet"].currentData(),
                   kapazitaet_faktor=self.c_einheit.currentData(), richtung=self.sp["richtung"].currentData(),
                   kopfzeilen=self.kopfzeilen.value(), trenner=self.trenner.currentData(),
                   dezimal=self.dezimal.currentData(), intervall=self.intervall.value())
         if self.csv_start_an.isChecked():
            zo["start"] = self.csv_start.dateTime().toPython()
         o["zuordnung"] = zo
      return o

   def probe(self):
      """Aktuelle Datei nur probeweise lesen und Zusammenfassung zeigen (nichts eintragen).
      Read the current file as a trial and show a summary (nothing is entered)."""
      pfad = self._pfad()
      if not pfad:
         return
      try:
         reihe, fmt = reihe_lesen(pfad, self.optionen())
         zs = IMP.zusammenfassung(reihe) if reihe.punkte else None
      except Exception as e:
         self.ergebnis.setHtml("<span style='color:#d22'>%s</span>" % (_u(T.KText("c_importdialog.fehler")) % _u(e))); return
      self.ergebnis.setHtml(self._zusammenfassung_html(os.path.basename(pfad), reihe, zs))

   @staticmethod
   def _zusammenfassung_html(name, reihe, zs):
      """Kurzbericht einer gelesenen Reihe als HTML. / Short report of a read series as HTML."""
      # Mac-App 0.9.2: jede Teilzeile einzeln übersetzt, Zahlen und Datum je Sprache
      # Mac app 0.9.2: every part translated on its own, numbers and date per language
      z = ["<b>%s</b>: " % name + _u(T.KText("c_importdialog.programm")) % _u(reihe.programm or "?")]
      if reihe.start:
         z.append(_u(T.KText("c_importdialog.beginn")) % _datum_zeit(reihe.start))
      if zs:
         z.append(_u(T.KText("c_importdialog.dauer_h_messpunkte")) % (zs["dauer"] // 3600, zs["dauer"] % 3600 // 60,
                                                                      zs["n"]))
         if zs["geladen"]:
            z.append(_u(T.KText("c_importdialog.geladen_ah")) % _ah(zs["geladen"]))
         if zs["entladen"]:
            z.append(_u(T.KText("c_importdialog.entladen_ah")) % _ah(zs["entladen"]))
      z.append(".")
      if reihe.hinweise:
         z.append("<ul style='margin:2px 0'>" + "".join("<li>%s</li>" % _u(h) for h in reihe.hinweise) + "</ul>")
      return "".join(z)

   def importieren(self, alle):
      """Aktuelle oder alle Dateien importieren; bei schon zugeordneter Messung nachfragen.
      Import the current or all files; ask if a measurement is already assigned."""
      from .akkudb import nummer_belegt
      nr = nummer_belegt(self.akku.text().strip()) if self.akku.text().strip() else None
      if not nr:
         QtWidgets.QMessageBox.information(self, T.t("c_importdialog.import"),
                                           T.t("c_importdialog.zuerst_erfassten_akku_waehlen")); return
      if alle:
         pfade = [self.liste.item(i).data(QtCore.Qt.UserRole) for i in range(self.liste.count())]
      else:
         pfade = [self._pfad()] if self._pfad() else []
      aktuell = self._pfad()
      zeilen = []
      for pfad in pfade:
         if pfad == aktuell:
            o = self.optionen()
         else:
            # andere Dateien: Format selbst erkennen; allgemeine CSV mit der aktuellen Zuordnung
            # other files: detect the format; generic CSV with the current mapping
            fmt = IMP.erkennen(pfad)["format"]
            o = self.optionen("csv" if fmt in ("csv", "unbekannt") else fmt)
            o["format"] = fmt if fmt != "unbekannt" else "csv"
            o.pop("start", None)
         try:
            erg = importieren(pfad, nr, o)
         except Exception as e:
            zeilen.append("<li style='color:#d22'>%s: %s</li>" % (os.path.basename(pfad), _u(e))); continue
         if erg["doppelt"]:
            if QtWidgets.QMessageBox.question(
                  self, T.t("c_importdialog.import"), T.t("c_importdialog.schon_als_vorgang_akku") % (os.path.basename(pfad), erg["doppelt"], nr)) \
                  == QtWidgets.QMessageBox.Yes:
               from . import akkudb
               akkudb.messung_zuordnen(erg["d"], nr)
            else:
               try:
                  os.remove(erg["ziel"])
               except OSError:
                  pass
               zeilen.append("<li>%s: %s</li>" % (os.path.basename(pfad),
                                                  _u(T.KText("c_importdialog.uebersprungen_schon_akku")) % erg["doppelt"]))
               continue
         self.importiert += 1
         d = erg["d"]
         # Mac-App 0.9.2: Zeile je Sprache (Dezimalzeichen, Datum, Wörter) / line per language
         t = "%s → %s: %s, %s" % (os.path.basename(pfad), _u(T.KText("c_importdialog.akku_2")) % nr, _u(d["programm"]),
                                  _datum_zeit(d["start"]))
         if d["entladen"]:
            t += _u(T.KText("c_importdialog.entladen_ah")) % _ah(d["entladen"])
         if d["geladen"]:
            t += _u(T.KText("c_importdialog.geladen_ah")) % _ah(d["geladen"])
         if erg["hinweise"]:
            t += " <span style='color:gray'>(%s)</span>" % "; ".join(_u(h) for h in erg["hinweise"])
         zeilen.append("<li>%s</li>" % t)
      self.ergebnis.setHtml("<b>%s</b><ul style='margin:2px 0'>%s</ul>" % (_u(T.KText("c_importdialog.import")),
                                                                           "".join(zeilen)))


def import_dialog(parent, nummer=None, dateien=None):
   """Import-Dialog öffnen; liefert die Anzahl importierter Dateien.
   Open the import dialog; returns the number of imported files."""
   d = ImportDialog(parent, nummer, dateien)
   d.exec()
   return d.importiert


def einrichten(alc, menu):
   """Menüpunkt „Messungen importieren …“ anlegen. / Create the menu item "Messungen importieren …"."""
   a = menu.addAction(T.t("c_importdialog.messungen_importieren"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: import_dialog(alc.ui))
   alc.import_aktion = a
   return a
