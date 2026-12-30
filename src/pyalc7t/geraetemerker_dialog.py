# -*- coding: utf-8 -*-
# Mac-App 0.8.6: Geräte merken – Frage beim ersten Verbinden und Liste der gemerkten Ladegeräte (Datei-Menü).
# Mac app 0.8.6: remember devices – question at the first connection and list of remembered chargers (File menu).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Die Logik steht in geraetemerker.py (ohne Qt). / the logic is in geraetemerker.py (no Qt).
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from PySide6 import QtCore, QtGui, QtWidgets

from . import geraetemerker as GM

_OFFEN = {}          # merk_id → offene Frage (nicht doppelt fragen) / open question (do not ask twice)


def _version(geraet):
   """Mac-App 0.9.3 (B2): Firmware/Seriennummer in der Programmsprache („Serien-Nr.“ → „serial no.“).
   0.9.3 (B2): firmware/serial number in the program language."""
   try:
      return geraet.version_anzeige()
   except AttributeError:
      return geraet.version or ""


def fragen(geraet, merk_id):
   """Nicht modale Frage „eigenes Gerät merken / Leih- oder Testgerät“. / non-modal question."""
   if merk_id in _OFFEN:
      return _OFFEN[merk_id]
   e = GM.eintrag(merk_id)
   if e is None or e.get("merken") is not None:
      return None
   eltern = getattr(getattr(geraet, "app", None), "ui", None)
   box = QtWidgets.QMessageBox(eltern)
   box.setObjectName("geraet_merken")
   box.setWindowTitle(T.t("c_geraetemerker_dialog.neues_ladegeraet"))
   box.setIcon(QtWidgets.QMessageBox.Question)
   box.setText(T.t("c_geraetemerker_dialog.erstes_mal") % _h(geraet.name))
   box.setInformativeText(
      T.t("c_geraetemerker_dialog.neu_info") % (
         _h(geraet.info.name), _h(geraet.port), (" · " + _h(_version(geraet))) if geraet.version else ""))
   b_eigen = box.addButton(T.t("c_geraetemerker_dialog.eigenes_geraet_merken"), QtWidgets.QMessageBox.AcceptRole)
   b_leih = box.addButton(T.t("c_geraetemerker_dialog.leih_testgeraet_merken"), QtWidgets.QMessageBox.DestructiveRole)
   box.addButton(T.t("c_geraetemerker_dialog.spaeter"), QtWidgets.QMessageBox.RejectRole)
   box.setDefaultButton(b_eigen)
   box.setModal(False)
   box.setAttribute(QtCore.Qt.WA_DeleteOnClose)

   def gewaehlt(knopf):
      """Antwort übernehmen („Später“ ändert nichts) und den Gerätekopf neu zeichnen.
         Stores the answer ("later" changes nothing) and redraws the device header."""
      _OFFEN.pop(merk_id, None)
      if knopf is b_eigen:
         GM.setzen(merk_id, GM.EIGEN)
      elif knopf is b_leih:
         GM.setzen(merk_id, GM.LEIH)
      try:
         geraet.kopf_zeigen()
      except RuntimeError:
         # DE: Gerätefenster kann inzwischen geschlossen (Qt-Objekt gelöscht) sein.
         # EN: the device window may have been closed meanwhile (Qt object deleted).
         pass
   box.buttonClicked.connect(gewaehlt)
   box.finished.connect(lambda *_a: _OFFEN.pop(merk_id, None))
   _OFFEN[merk_id] = box
   box.show()
   return box


def _h(t):
   import html
   return html.escape(str(t or ""))


class GeraeteListe(QtWidgets.QDialog):
   """Gemerkte und eingerichtete Ladegeräte: Status ändern, vergessen, Lotse-Einstellung.
   remembered and configured chargers: change status, forget, pilot setting."""

   SPALTEN = (T.KText("web.name"), T.KText("w_einr.modell"), T.KText("c_geraetemerker_dialog.schnittstelle"),
              T.KText("c_geraetemerker_dialog.verbunden"), T.KText("c_geraetemerker_dialog.status"), T.KText("c_geraetemerker_dialog.zuletzt_verbunden"), T.KText("c_geraetemerker_dialog.kanaele"))

   def __init__(self, alc, parent=None):
      """Baut Erklärtext, Tabelle, Knöpfe und den Lotse-Schalter und lädt die Liste.
         Builds the explanation, table, buttons and the pilot switch and loads the list."""
      super().__init__(parent)
      self.setObjectName("gemerkte_geraete")
      self.alc = alc
      self.setWindowTitle(T.t("c_geraetemerker_dialog.titel"))
      lay = QtWidgets.QVBoxLayout(self)
      t = QtWidgets.QLabel(
         T.t("c_geraetemerker_dialog.erklaerung"))
      t.setWordWrap(True)
      lay.addWidget(t)
      # Mac-App 0.9.2: zwei Spalten mehr (eigener Name, Aufstellort) – hinten, damit die bisherigen bleiben
      # Mac app 0.9.2: two more columns (own name, location) – at the end so the existing ones stay
      spalten = list(self.SPALTEN) + [T.t("geraetename.eigener_name"), T.t("geraetename.aufstellort")]
      self.tab = QtWidgets.QTableWidget(0, len(spalten))
      self.tab.setHorizontalHeaderLabels(spalten)
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.setMinimumSize(560, 180)     # 0.9.2: Breite richtet sich nach den Spalten / width follows the columns
      lay.addWidget(self.tab)
      knoepfe = QtWidgets.QHBoxLayout()
      self.k_eigen = QtWidgets.QPushButton(T.t("c_geraetemerker_dialog.als_eigenes_geraet_merken"))
      self.k_leih = QtWidgets.QPushButton(T.t("app_uebersicht.leih_testgeraet"))
      self.k_weg = QtWidgets.QPushButton(T.t("c_geraetemerker_dialog.vergessen_knopf"))
      self.k_name = QtWidgets.QPushButton(T.t("geraetename.umbenennen"))     # Mac-App 0.9.2
      self.k_name.setObjectName("geraet_umbenennen")
      self.k_eigen.clicked.connect(lambda: self._setzen(GM.EIGEN))
      self.k_leih.clicked.connect(lambda: self._setzen(GM.LEIH))
      self.k_weg.clicked.connect(self._vergessen)
      self.k_name.clicked.connect(lambda: self.umbenennen())
      for k in (self.k_eigen, self.k_leih, self.k_weg, self.k_name):
         knoepfe.addWidget(k)
      knoepfe.addStretch(1)
      lay.addLayout(knoepfe)
      self.cb_aus = QtWidgets.QCheckBox(T.t("c_geraetemerker_dialog.lotse_ausgeschaltete"))
      self.cb_aus.setChecked(GM.ausgeschaltete_anbieten())
      self.cb_aus.toggled.connect(GM.ausgeschaltete_anbieten_setzen)
      lay.addWidget(self.cb_aus)
      unten = QtWidgets.QHBoxLayout()
      unten.addStretch(1)
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen")); zu.clicked.connect(self.close)
      unten.addWidget(zu)
      lay.addLayout(unten)
      self.tab.itemSelectionChanged.connect(self._knoepfe)
      self.laden()

   def _bild(self):
      """Aktuelles Zustandsbild der Geräte (ohne Kurven) oder leere Liste. / current device snapshot or empty list."""
      from . import zustand
      try:
         return zustand.aus_app(self.alc, mit_kurven=False)[0]
      except Exception:
         _plog.warning("GeraeteListe._bild: Geräteliste leer", exc_info=True)
         return []

   def laden(self):
      """Füllt die Tabelle neu (Status farbig: grün eigen, orange Leihgerät/offen) und behält die Auswahl.
         Refills the table (status coloured: green own, orange loan/open) and keeps the selection."""
      sel = self._zeile()
      self.daten = GM.api_liste(self._bild())
      self.tab.setRowCount(len(self.daten))
      for r, g in enumerate(self.daten):
         # DE: 0.9.2: die Namensspalte zeigt den eigenen Namen, sobald einer vergeben ist (sonst den Gerätenamen)
         # EN: 0.9.2: the name column shows the own name once one is set (else the device name)
         werte = (g.get("anzeigename") or g.get("name") or "–", g.get("modell") or g.get("treiber") or "", g.get("port") or "",
                  "ja" if g.get("verbunden") else ("nein" if g.get("eingerichtet") else T.KText("app_uebersicht.nicht_eingerichtet")),
                  GM.TEXTE.get(g.get("merken")) if g.get("merk_id") else T.KText("c_geraetemerker_dialog.nie_verbunden"),
                  (g.get("zuletzt_verbunden") or "").replace("T", " ")[:16], str(g.get("kanaele") or ""),
                  g.get("anzeigename") or "", g.get("ort") or "")      # Mac-App 0.9.2 / Mac app 0.9.2
         for c, w in enumerate(werte):
            if c in (3, 4):
               # DE: Mac-App 0.9.2: Zustandswörter in der Programmsprache (nur Anzeige, der Code liest self.daten)
               # EN: Mac app 0.9.2: state words in the program language (display only, the code reads self.daten)
               from . import texte as _T
               w = _T.uebersetzen(w)
            it = QtWidgets.QTableWidgetItem(w)
            if c == 4 and g.get("merken") == GM.EIGEN:
               it.setForeground(QtGui.QColor("#2a4"))
            elif c == 4 and (g.get("merken") == GM.LEIH or g.get("frage_offen")):
               it.setForeground(QtGui.QColor("#c60"))
            self.tab.setItem(r, c, it)
      self._spalten_anpassen()
      if sel is not None and sel < len(self.daten):
         self.tab.selectRow(sel)
      self._knoepfe()

   def _spalten_anpassen(self):
      """Mac-App 0.9.2: Spalten nach Inhalt UND (übersetzter) Überschrift, mit etwas Luft; die letzte Spalte füllt
      den Rest. / Mac app 0.9.2: columns from content AND (translated) header, with some room; the last column
      fills the rest."""
      kopf = self.tab.horizontalHeader()
      self.tab.resizeColumnsToContents()
      fm = kopf.fontMetrics()
      for c in range(self.tab.columnCount()):
         h = self.tab.horizontalHeaderItem(c)
         noetig = max(self.tab.columnWidth(c), (fm.horizontalAdvance(h.text()) if h else 0) + 24) + 6
         self.tab.setColumnWidth(c, noetig)

   def _breite_anpassen(self):
      """Mac-App 0.9.2: Dialog so breit wie die Tabelle braucht, höchstens 90 % des Bildschirms.
      Mac app 0.9.2: dialog as wide as the table needs, at most 90 % of the screen."""
      summe = sum(self.tab.columnWidth(c) for c in range(self.tab.columnCount()))
      summe += self.tab.verticalHeader().width() + self.tab.verticalScrollBar().sizeHint().width() + 8
      m = self.layout().contentsMargins()
      schirm = (self.screen() or QtWidgets.QApplication.primaryScreen()).availableGeometry()
      b = min(max(summe + m.left() + m.right(), self.sizeHint().width()), int(schirm.width() * 0.9))
      h = min(max(self.sizeHint().height(), 320), int(schirm.height() * 0.9))
      self.resize(max(b, self.width()), max(h, self.height()))

   def showEvent(self, ev):
      """Beim ersten Zeigen (Schrift und Übersetzung stehen jetzt fest) Spalten und Größe anpassen.
      on first show (font and translation are final now) adjust columns and size."""
      super().showEvent(ev)
      if not getattr(self, "_angepasst", False):
         self._angepasst = True
         self._spalten_anpassen()
         self._breite_anpassen()

   def _zeile(self):
      r = self.tab.currentRow() if self.tab.selectionModel() and self.tab.selectionModel().hasSelection() else -1
      return r if r >= 0 else None

   def _gewaehlt(self):
      r = self._zeile()
      return self.daten[r] if r is not None and r < len(self.daten) else None

   def _knoepfe(self):
      """Knöpfe nur freigeben, wenn sie für die gewählte Zeile etwas ändern. / enable buttons only if they change something."""
      g = self._gewaehlt()
      self.k_eigen.setEnabled(g is not None and g.get("merken") != GM.EIGEN)
      self.k_leih.setEnabled(g is not None and g.get("merken") != GM.LEIH)
      self.k_weg.setEnabled(g is not None and bool(g.get("merk_id")))
      self.k_name.setEnabled(g is not None)

   def _setzen(self, merken):
      """Status der gewählten Zeile setzen; noch nie verbundene Geräte werden dabei neu angelegt.
         Sets the status of the selected row; devices never connected are created on the way."""
      g = self._gewaehlt()
      if g is None:
         return
      if g.get("merk_id"):
         GM.setzen(g["merk_id"], merken)
      else:
         GM.merken_fuer(g.get("treiber", ""), g.get("port", ""), "", merken, name=g.get("name", ""),
                        modellname=g.get("modell", ""))
      self._kopf_auffrischen()
      self.laden()

   def _vergessen(self):
      """Gewähltes Gerät nach Rückfrage vergessen (bleibt eingerichtet, wird beim nächsten Mal wieder gefragt).
         Forgets the selected device after asking (stays configured, will be asked about again next time)."""
      g = self._gewaehlt()
      if g is None or not g.get("merk_id"):
         return
      frage = T.t("c_geraetemerker_dialog.vergessen_frage") % (g.get("name") or g.get("modell") or g["merk_id"])
      if g.get("eingerichtet"):
         frage += (T.t("c_geraetemerker_dialog.bleibt_eingerichtet"))
      if QtWidgets.QMessageBox.question(self, T.t("c_geraetemerker_dialog.titel"), frage) != QtWidgets.QMessageBox.Yes:
         return
      GM.vergessen(g["merk_id"])
      self._kopf_auffrischen()
      self.laden()

   def _kopf_auffrischen(self):
      """Kopfzeilen aller offenen Gerätefenster neu zeichnen. / redraw the header of all open device windows."""
      for g in getattr(self.alc, "geraete", []) or []:
         try:
            g.kopf_zeigen()
         except Exception:
            pass

   def umbenennen(self, werte=None):
      """Mac-App 0.9.2: eigenen Namen, Aufstellort und Kanalnamen der gewählten Zeile ändern (Dialog; werte = dict
      ohne Dialog, für Tests). Ein noch nie verbundenes Gerät wird dabei gemerkt (ohne Merk-Entscheidung).
      Mac app 0.9.2: change own name, location and channel names of the selected row (dialog; werte = dict without
      dialog, for tests). A never connected device gets an entry (without a remember decision)."""
      g = self._gewaehlt()
      if g is None:
         return None
      mid = g.get("merk_id") or GM.anlegen(g.get("treiber", ""), g.get("port", ""), g.get("name", ""),
                                           g.get("modell", ""))["id"]
      if werte is None:
         d = NamensDialog(GM.eintrag(mid) or {}, g.get("kanaele"), self)
         if d.exec() != QtWidgets.QDialog.Accepted:
            return None
         werte = d.werte()
      e = GM.benennen(mid, werte.get("anzeigename"), werte.get("ort"), werte.get("kanalnamen"))
      anzeige_auffrischen(self.alc)
      self.laden()
      return e


class NamensDialog(QtWidgets.QDialog):
   """Mac-App 0.9.2: Ladegerät umbenennen – eigener Name, Aufstellort (Vorschläge aus den bisherigen Orten, wie der
   Einsatzort der Akkus) und Namen je Kanal. / rename a charger – own name, location (suggestions from previous
   locations, like the batteries' place of use) and names per channel."""

   def __init__(self, eintrag, kanaele=None, parent=None):
      """Baut die Felder; kanaele = Anzahl der Kanäle (sonst aus den vorhandenen Kanalnamen).
         Builds the fields; kanaele = number of channels (else from the existing channel names)."""
      super().__init__(parent)
      from . import texte as T
      self.setObjectName("geraet_namensdialog")
      self.setWindowTitle(T.t("geraetename.titel"))
      lay = QtWidgets.QVBoxLayout(self)
      z1, z2 = GM.anzeige_zeilen(eintrag)
      kopf = QtWidgets.QLabel("<b>%s</b><br>%s" % (_h(z1), _h(z2)))
      lay.addWidget(kopf)
      form = QtWidgets.QFormLayout()
      self.name = QtWidgets.QLineEdit(eintrag.get("anzeigename") or "")
      self.name.setMaxLength(GM.MAX_NAME)
      self.name.setPlaceholderText(T.t("geraetename.eigener_name_bsp"))
      form.addRow(T.t("geraetename.eigener_name") + ":", self.name)
      self.ort = QtWidgets.QLineEdit(eintrag.get("ort") or "")
      self.ort.setMaxLength(GM.MAX_NAME)
      self.ort.setPlaceholderText(T.t("geraetename.aufstellort_bsp"))
      c = QtWidgets.QCompleter(GM.orte(), self.ort)
      c.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
      self.ort.setCompleter(c)
      form.addRow(T.t("geraetename.aufstellort") + ":", self.ort)
      kn = eintrag.get("kanalnamen") or {}
      try:
         n = int(kanaele or eintrag.get("kanaele") or 0)
      except (TypeError, ValueError):
         n = 0
      n = max([n] + [int(k) for k in kn if str(k).isdigit()])
      self.kanal = {}
      if n:
         form.addRow(QtWidgets.QLabel(T.t("geraetename.kanalnamen")))
      for k in range(1, n + 1):
         e = QtWidgets.QLineEdit(kn.get(str(k), ""))
         e.setMaxLength(GM.MAX_NAME)
         e.setPlaceholderText(T.t("geraetename.kanal_bsp"))
         form.addRow(T.t("geraetename.kanal", nr=k) + ":", e)
         self.kanal[str(k)] = e
      lay.addLayout(form)
      h = QtWidgets.QLabel(T.t("geraetename.hinweis", max=GM.MAX_NAME))
      h.setWordWrap(True)
      lay.addWidget(h)
      kn_ = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
      kn_.accepted.connect(self.accept)
      kn_.rejected.connect(self.reject)
      lay.addWidget(kn_)

   def werte(self):
      """{anzeigename, ort, kanalnamen} wie für geraetemerker.benennen. / values for geraetemerker.benennen."""
      return dict(anzeigename=self.name.text(), ort=self.ort.text(),
                  kanalnamen={k: e.text() for k, e in self.kanal.items()})


def _eintrag_fuer(geraet):
   """Gemerkter Eintrag eines Geraet-Objekts oder None. / remembered entry of a device object or None."""
   sn = getattr(getattr(geraet, "commobject", None), "seriennummer", "") or ""
   return GM.finden(getattr(geraet, "modell", ""), getattr(geraet, "port", ""), sn)


def anzeige_auffrischen(alc):
   """Mac-App 0.9.2: eigene Namen im Programmfenster zeigen – Reiter (kurz), Gerätekopf (Zeile 1 über den
   Gerätedaten), Kacheltitel („Kanal 1 – Hochstrom“), Kanaltitel der Auswahllisten und Name in Mitteilungen.
   Mac app 0.9.2: show own names in the window – tabs (short), device header (line 1 above the device data), tile
   titles, channel titles of the selection lists and the name in notifications."""
   geraete = list(getattr(alc, "geraete", []) or [])
   tabs = getattr(alc, "tabs", None)
   for g in geraete:
      try:
         e = _eintrag_fuer(g)
         kurz = GM.anzeige(e, mit_ort=False) if (e and e.get("anzeigename")) else ""
         g.anzeige_kurz = kurz
         # Geräte-ID merken, damit anzeige("g1") (Ladelotse) auch ohne Schnittstelle trifft
         # remember the device id so anzeige("g1") (charging pilot) works without an interface too
         GM.bild_merken([dict(id="g%d" % int(getattr(g, "nr", 1) or 1), merk_id=(e or {}).get("id"), name=g.name,
                              modell=getattr(getattr(g, "info", None), "name", ""), treiber=getattr(g, "modell", ""),
                              port=getattr(g, "port", ""))])
         if tabs is not None:
            i = tabs.indexOf(g.ui)
            if i >= 0:
               tabs.setTabText(i, kurz or g.name)
         einzeln = getattr(g, "einzeln", False)
         for nr, kan in (getattr(g, "kanaele", {}) or {}).items():
            kname = GM.kanal_name(e, nr) if e else None
            kw = getattr(kan, "kwidget", None)
            if kw is not None and kname:
               kw.titel.setText(kname)
            # Mac-App 0.9.3 (neunter Windows-Test): kan.titel landet in gespeicherten Meldungen → deutsch (wird bei
            # der Anzeige übersetzt); die Kachel zeigt die Sprache der Oberfläche
            # 0.9.3 (ninth Windows test): kan.titel ends up in stored notes → German (translated when shown)
            kname_de = (GM.kanal_name(e, nr, "de") if e else None) or kname
            if kname:
               kan.titel = kname_de if einzeln else "%s · %s" % (kurz or g.name, kname_de)
         g.kopf_zeigen()
      except Exception as x:
         import sys
         print(T.t("c_geraetemerker_dialog.name_fehler") % x, file=sys.stderr)


def oeffnen(alc, parent=None):
   """Öffnet die Liste nicht modal. / opens the list non-modally."""
   d = GeraeteListe(alc, parent or getattr(alc, "ui", None))
   d.setAttribute(QtCore.Qt.WA_DeleteOnClose)
   d.show(); d.raise_()
   return d


def einrichten(alc):
   """Menüpunkt „Datei → Gemerkte Ladegeräte …“ (vor „Neu verbinden“, wenn es den gibt).
      Adds the menu item "File → remembered chargers" (before "reconnect" if it exists)."""
   m = alc.ui.menuFile
   a = QtGui.QAction(T.t("c_geraetemerker_dialog.menue"), alc.ui)
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: oeffnen(alc))
   vor = getattr(alc.ui, "actionReconnect", None)
   if vor is not None:
      m.insertAction(vor, a)
   else:
      m.addAction(a)
   return a


def beim_beenden(alc=None):
   """Programmende: Leih- und Testgeräte vergessen und aus den eingerichteten Ladegeräten entfernen.
   program end: forget loan and test devices and remove them from the configured chargers."""
   weg = GM.leih_vergessen()
   if not weg:
      return []
   try:
      from .geraet import geraeteliste, geraeteliste_speichern
      alt = geraeteliste()
      neu = GM.ohne_leih(alt, weg)
      if len(neu) != len(alt):
         geraeteliste_speichern(neu)
   except Exception:
      _plog.exception("beim_beenden: Leihgeräte bleiben in der gespeicherten Liste")
   return weg
