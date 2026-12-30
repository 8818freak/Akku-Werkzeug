# -*- coding: utf-8 -*-
# Mac-App: Einsatzgeräte und Zuordnungs-Verlauf – in welchem Gerät (Funkgerät, Taschenlampe, Akkupack …)
# steckt welcher Akku, seit wann, und wo steckte er früher. Ein Akku hat höchstens ein offenes Intervall
# (bis = ''); mehrere Akkus im selben Einsatzgerät bilden einen „Satz“.
# Mac app: devices of use and assignment history – which battery is in which device since when, and
# where it was before. At most one open interval per battery; several batteries in one device form a "set".
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime

from . import texte as T

from PySide6 import QtCore, QtWidgets, QtGui


def _jetzt(t=None):
   return (t or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")


def _tag(s):
   """Datum „JJJJ-MM-TT…“ als „TT.MM.JJJJ“; sonst der Text unverändert. / date "YYYY-MM-DD…" as "DD.MM.YYYY"; else the text unchanged."""
   try:
      return datetime.datetime.strptime(s[:10], "%Y-%m-%d").strftime("%d.%m.%Y")
   except (ValueError, TypeError):
      return s or ""


# --------------------------------------------------------------------------- Daten (ohne Qt)
def geraete():
   """Alle Einsatzgeräte mit Zahl der zur Zeit eingesetzten Akkus (Spalte anzahl).
   All devices of use with the number of batteries currently inside (column anzahl)."""
   from .akkudb import db
   with db() as c:
      return c.execute("""SELECT g.*, (SELECT COUNT(*) FROM einsatz e WHERE e.geraet_id=g.id AND e.bis='') AS anzahl
                          FROM einsatzgeraete g ORDER BY g.name COLLATE NOCASE""").fetchall()


def geraet(gid):
   """Ein Einsatzgerät nach id oder None. / one device of use by id, or None."""
   from .akkudb import db
   with db() as c:
      return c.execute("SELECT * FROM einsatzgeraete WHERE id=?", (gid,)).fetchone()


def geraet_anlegen(name, typ="", standort="", notiz=""):
   """Neues Einsatzgerät; liefert die id. / new device of use; returns its id."""
   from .akkudb import db
   name = (name or "").strip()
   if not name:
      raise ValueError(T.t("c_einsatz.name_fehlt", "de"))
   with db() as c:
      cur = c.execute("INSERT INTO einsatzgeraete(name,typ,standort,notiz,angelegt) VALUES(?,?,?,?,?)",
                      (name, typ or "", standort or "", notiz or "", _jetzt()))
      return cur.lastrowid


def geraet_aendern(gid, name, typ="", standort="", notiz=""):
   """Ändert die Angaben eines Einsatzgeräts. / changes the data of a device of use."""
   from .akkudb import db
   with db() as c:
      c.execute("UPDATE einsatzgeraete SET name=?, typ=?, standort=?, notiz=? WHERE id=?",
                ((name or "").strip(), typ or "", standort or "", notiz or "", gid))


def geraet_loeschen(gid):
   """Gerät samt Verlauf löschen; vorher eingesetzte Akkus werden entnommen (Logbuch).
   Delete a device including its history; batteries inside are removed first (log)."""
   from .akkudb import db
   for r in inhalt(gid):
      entnehmen(r["nummer"])
   with db() as c:
      c.execute("DELETE FROM einsatz WHERE geraet_id=?", (gid,))
      c.execute("DELETE FROM einsatzgeraete WHERE id=?", (gid,))


def aktuell(nummer):
   """Offenes Intervall eines Akkus mit Gerätedaten (name, typ, standort) oder None.
   Open interval of a battery with device data, or None."""
   from .akkudb import db
   with db() as c:
      return c.execute("""SELECT e.*, g.name, g.typ, g.standort FROM einsatz e
                          LEFT JOIN einsatzgeraete g ON g.id=e.geraet_id
                          WHERE e.nummer=? AND e.bis='' ORDER BY e.id DESC LIMIT 1""", (nummer,)).fetchone()


def verlauf(nummer):
   """Alle Intervalle eines Akkus, neueste zuerst. / all intervals of a battery, newest first."""
   from .akkudb import db
   with db() as c:
      return c.execute("""SELECT e.*, g.name, g.typ, g.standort FROM einsatz e
                          LEFT JOIN einsatzgeraete g ON g.id=e.geraet_id
                          WHERE e.nummer=? ORDER BY e.von DESC, e.id DESC""", (nummer,)).fetchall()


def inhalt(gid):
   """Zur Zeit eingesetzte Akkus eines Geräts. / batteries currently in a device."""
   from .akkudb import db
   with db() as c:
      return c.execute("""SELECT e.*, a.bezeichnung FROM einsatz e LEFT JOIN akkus a ON a.nummer=e.nummer
                          WHERE e.geraet_id=? AND e.bis='' ORDER BY e.id""", (gid,)).fetchall()


def geraet_verlauf(gid):
   """Alle Einsätze in einem Gerät, neueste zuerst. / all uses in a device, newest first."""
   from .akkudb import db
   with db() as c:
      return c.execute("""SELECT e.*, a.bezeichnung FROM einsatz e LEFT JOIN akkus a ON a.nummer=e.nummer
                          WHERE e.geraet_id=? ORDER BY e.von DESC, e.id DESC""", (gid,)).fetchall()


def uebersicht():
   """Alle offenen Zuordnungen: (nummer, bezeichnung, gerät, typ, standort, seit).
   All open assignments."""
   from .akkudb import db
   with db() as c:
      return c.execute("""SELECT e.nummer, a.bezeichnung, g.id AS geraet_id, g.name, g.typ, g.standort, e.von
                          FROM einsatz e LEFT JOIN einsatzgeraete g ON g.id=e.geraet_id
                          LEFT JOIN akkus a ON a.nummer=e.nummer WHERE e.bis=''""").fetchall()


def entnehmen(nummer, bis=None, notiz=""):
   """Offenes Intervall eines Akkus schließen (Verlauf bleibt). Liefert True, wenn eins offen war.
   Close the open interval of a battery (history is kept)."""
   from .akkudb import db, ereignis
   a = aktuell(nummer)
   if a is None:
      return False
   with db() as c:
      c.execute("UPDATE einsatz SET bis=?, notiz=CASE WHEN ?<>'' THEN TRIM(COALESCE(notiz,'')||' '||?) ELSE notiz END "
                "WHERE nummer=? AND bis=''", (_jetzt(bis), notiz or "", notiz or "", nummer))
   ereignis(nummer, None, "notiz", T.t("vm093f.lb_entnommen", "de") % (a["name"] or "?"))
   return True


def zuordnen(nummer, gid, von=None, notiz=""):
   """Akku in ein Einsatzgerät stecken; ein offenes Intervall in einem anderen Gerät wird vorher geschlossen.
   Put a battery into a device; an open interval in another device is closed first."""
   from .akkudb import db, ereignis
   a = aktuell(nummer)
   if a is not None and a["geraet_id"] == gid:
      return False
   if a is not None:
      entnehmen(nummer, von)
   g = geraet(gid)
   with db() as c:
      c.execute("INSERT INTO einsatz(nummer,geraet_id,von,bis,notiz) VALUES(?,?,?,'',?)",
                (nummer, gid, _jetzt(von), notiz or ""))
   ereignis(nummer, None, "notiz", T.t("c_einsatz.eingesetzt_in", "de") % (g["name"] if g else "?",
                                                            (" (%s)" % g["standort"]) if g and g["standort"] else ""))
   return True


def satz_anlegen(name, nummern, typ="", standort="", notiz=""):
   """Einsatzgerät für einen Satz zusammengehöriger Akkus anlegen und alle zuordnen (z. B. aus der
   Zellen-Paarung). Liefert die id des Geräts.
   Create a device of use for a matched set and assign all batteries (e.g. from cell matching)."""
   gid = geraet_anlegen(name, typ or T.t("c_einsatz.typ_satz", "de"), standort, notiz)
   for n in nummern:
      if n:
         zuordnen(n, gid)
   return gid


def satz(nummer):
   """Andere Akkus, die zur Zeit im selben Gerät stecken (der „Satz“). / other batteries in the same device."""
   a = aktuell(nummer)
   if a is None:
      return []
   return [r["nummer"] for r in inhalt(a["geraet_id"]) if r["nummer"] != nummer]


def html(nummer):
   """Baustein für die Akku-Detailansicht: „steckt in …“ und Verlauf.
   Part for the battery detail view: "is in …" and history."""
   v = verlauf(nummer)
   if not v:
      return ""
   z = []
   a = next((r for r in v if not r["bis"]), None)
   if a is not None:
      mit = satz(nummer)
      z.append("<p style='margin:6px 0 2px 0'>%s</p>" % T.t("c_einsatz.steckt_in_html", wo="%s%s" % (
         a["name"] or "?", (" (%s)" % ", ".join(x for x in (a["typ"], a["standort"]) if x)) if (a["typ"] or a["standort"]) else "",
         ), seit=_tag(a["von"]), mit=T.t("c_einsatz.zusammen_mit", akkus=", ".join(mit)) if mit else ""))
   else:
      z.append("<p style='margin:6px 0 2px 0'>%s</p>" % T.t("c_einsatz.kein_geraet_html"))
   frueher = [r for r in v if r["bis"]]
   if frueher:
      z.append("<p style='margin:0;color:gray'>%s</p>" % T.t("c_einsatz.frueher", liste="; ".join(
         "%s (%s – %s)" % (r["name"] or "?", _tag(r["von"]), _tag(r["bis"])) for r in frueher[:8])))
   return "".join(z)


# --------------------------------------------------------------------------- Dialog
class EinsatzDialog(QtWidgets.QDialog):
   """Fenster für die Einsatzgeräte: verwalten, Akkus zuordnen und entnehmen, Übersicht wo welche Akkus stecken.
   Window for the devices of use: manage, assign and remove batteries, overview where which battery is."""

   def __init__(self, parent=None):
      """Baut die Reiter „Geräte“ und „Übersicht“ auf und lädt die Liste. / builds the tabs for devices and overview and loads the list."""
      super().__init__(parent)
      self.setWindowTitle(T.t("c_einsatz.titel"))
      self.resize(980, 580)
      lay = QtWidgets.QVBoxLayout(self)
      self.tabs = QtWidgets.QTabWidget(); lay.addWidget(self.tabs, 1)
      # Seite 1: Geräte / page 1: devices
      s1 = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(s1)
      links = QtWidgets.QVBoxLayout()
      self.suche = QtWidgets.QLineEdit(); self.suche.setPlaceholderText(T.t("c_einsatz.suchen_tip"))
      self.suche.setClearButtonEnabled(True); self.suche.textChanged.connect(self._filtern)
      links.addWidget(self.suche)
      self.liste = QtWidgets.QListWidget(); self.liste.currentRowChanged.connect(self.zeige)
      links.addWidget(self.liste, 1)
      kn = QtWidgets.QHBoxLayout()
      for t, fn in ((T.t("knopf.neu"), self.neu), (T.t("knopf.loeschen"), self.loeschen)):
         b = QtWidgets.QPushButton(t); b.clicked.connect(fn); kn.addWidget(b)
      links.addLayout(kn)
      h.addLayout(links, 1)
      rechts = QtWidgets.QVBoxLayout()
      form = QtWidgets.QFormLayout()
      form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
      self.name = QtWidgets.QLineEdit()
      self.typ = QtWidgets.QComboBox(); self.typ.setEditable(True)
      self.typ.addItems([""] + [T.t("c_einsatz.typ_" + k, "de") for k in (
         "funkgeraet", "telefon", "taschenlampe", "fernbedienung", "kamera", "werkzeug", "spielzeug", "akkupack", "satz",
         "notstrom", "messgeraet")])   # deutsch gespeichert, Anzeige über qt_sprache / stored German, shown via qt_sprache
      self.standort = QtWidgets.QLineEdit()
      self.notiz = QtWidgets.QPlainTextEdit(); self.notiz.setMaximumHeight(70)
      form.addRow(T.t("c_einsatz.name"), self.name); form.addRow(T.t("c_einsatz.typ"), self.typ)
      form.addRow(T.t("c_einsatz.standort"), self.standort); form.addRow(T.t("c_einsatz.notiz"), self.notiz)
      sp = QtWidgets.QPushButton(T.t("knopf.speichern")); sp.clicked.connect(self.speichern); form.addRow(sp)
      rechts.addLayout(form)
      rechts.addWidget(QtWidgets.QLabel("<b>%s</b>" % T.t("c_einsatz.eingesetzte")))
      self.inh = QtWidgets.QTableWidget(0, 3)
      self.inh.setHorizontalHeaderLabels([T.t("c_einsatz.sp_akku"), T.t("c_einsatz.sp_bezeichnung"), T.t("c_einsatz.sp_seit")])
      self._tabelle(self.inh)
      rechts.addWidget(self.inh, 1)
      kn2 = QtWidgets.QHBoxLayout()
      for t, fn in ((T.t("c_einsatz.einsetzen_knopf"), self.einsetzen), (T.t("c_einsatz.entnehmen"), self.entnehmen),
                    (T.t("c_einsatz.alle_entnehmen"), self.alle_entnehmen), (T.t("c_einsatz.verlauf_knopf"), self.verlauf_zeigen)):
         b = QtWidgets.QPushButton(t); b.clicked.connect(fn); kn2.addWidget(b)
      kn2.addStretch(1)
      rechts.addLayout(kn2)
      h.addLayout(rechts, 2)
      self.tabs.addTab(s1, T.t("c_einsatz.reiter_geraete"))
      # Seite 2: Übersicht / page 2: overview
      s2 = QtWidgets.QWidget(); v2 = QtWidgets.QVBoxLayout(s2)
      self.ueb = QtWidgets.QTableWidget(0, 6)
      self.ueb.setHorizontalHeaderLabels([T.t("c_einsatz.sp_akku"), T.t("c_einsatz.sp_bezeichnung"), T.t("c_einsatz.sp_steckt_in"), T.t("c_einsatz.sp_typ"), T.t("c_einsatz.sp_standort"), T.t("c_einsatz.sp_seit")])
      self._tabelle(self.ueb)
      self.ueb.doubleClicked.connect(self._ueb_doppel)
      v2.addWidget(self.ueb)
      hinweis = QtWidgets.QLabel(T.t("c_einsatz.doppelklick"))
      hinweis.setStyleSheet("color: gray"); v2.addWidget(hinweis)
      self.tabs.addTab(s2, T.t("c_einsatz.reiter_uebersicht"))
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
      bb.rejected.connect(self.reject); lay.addWidget(bb)
      self.aktuell = None
      self.laden()

   def _tabelle(self, t):
      """Gemeinsame Einstellungen der Tabellen (nur lesen, eine Zeile wählbar). / shared table settings (read only, one row selectable)."""
      t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      t.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      t.verticalHeader().setVisible(False)
      t.horizontalHeader().setStretchLastSection(True)
      t.setSortingEnabled(True)

   def laden(self, waehle=None):
      """Lädt Geräteliste und Übersicht neu, wählt auf Wunsch ein Gerät. / reloads the device list and overview, optionally selects a device."""
      from .akkudb import _NrItem
      self.daten = list(geraete())
      self.liste.blockSignals(True)
      self.liste.clear()
      idx = -1
      for i, g in enumerate(self.daten):
         zus = " · ".join(x for x in (g["typ"], g["standort"]) if x)
         self.liste.addItem("%s%s  (%d)" % (g["name"], ("  –  " + zus) if zus else "", g["anzahl"]))
         if g["id"] == (waehle if waehle is not None else self.aktuell):
            idx = i
      self.liste.blockSignals(False)
      self._filtern()
      if self.daten:
         self.liste.setCurrentRow(max(idx, 0)); self.zeige(max(idx, 0))
      else:
         self.neu()
      rows = uebersicht()
      self.ueb.setSortingEnabled(False)
      self.ueb.setRowCount(len(rows))
      for i, r in enumerate(rows):
         for j, w in enumerate((r["nummer"], r["bezeichnung"] or "", r["name"] or "?", r["typ"] or "",
                                r["standort"] or "", _tag(r["von"]))):
            it = _NrItem(w) if j == 0 else QtWidgets.QTableWidgetItem(w)
            it.setData(QtCore.Qt.UserRole, r["geraet_id"])
            self.ueb.setItem(i, j, it)
      self.ueb.setSortingEnabled(True)
      self.ueb.resizeColumnsToContents()

   def _filtern(self, *a):
      """Blendet Geräte aus, die nicht zum Suchtext passen. / hides devices that do not match the search text."""
      from .akkudb import _passt
      t = self.suche.text().strip()
      for i, g in enumerate(self.daten):
         self.liste.item(i).setHidden(not _passt(t, g["name"], g["typ"], g["standort"], g["notiz"]))

   def zeige(self, i):
      """Zeigt die Angaben und den Inhalt des Geräts in Zeile i. / shows the data and contents of the device in row i."""
      if i < 0 or i >= len(self.daten):
         return
      g = self.daten[i]
      self.aktuell = g["id"]
      self.name.setText(g["name"]); self.typ.setCurrentText(g["typ"] or "")
      self.standort.setText(g["standort"] or ""); self.notiz.setPlainText(g["notiz"] or "")
      rows = inhalt(g["id"])
      self.inh.setSortingEnabled(False)
      self.inh.setRowCount(len(rows))
      for j, r in enumerate(rows):
         for k, w in enumerate((r["nummer"], r["bezeichnung"] or "", _tag(r["von"]))):
            self.inh.setItem(j, k, QtWidgets.QTableWidgetItem(w))
      self.inh.setSortingEnabled(True)
      self.inh.resizeColumnsToContents()

   def neu(self):
      """Leert die Felder für ein neues Gerät. / clears the fields for a new device."""
      self.aktuell = None
      self.liste.clearSelection()
      self.name.clear(); self.typ.setCurrentText(""); self.standort.clear(); self.notiz.clear()
      self.inh.setRowCount(0)
      self.name.setFocus()

   def speichern(self):
      """Legt das Gerät an oder speichert die Änderungen (Name ist Pflicht). / creates the device or saves the changes (name is required)."""
      name = self.name.text().strip()
      if not name:
         QtWidgets.QMessageBox.warning(self, T.t("c_einsatz.einsatzgeraet"), T.t("c_einsatz.name_eingeben")); return
      werte = (name, self.typ.currentText().strip(), self.standort.text().strip(), self.notiz.toPlainText())
      if self.aktuell is None:
         self.aktuell = geraet_anlegen(*werte)
      else:
         geraet_aendern(self.aktuell, *werte)
      self.laden(self.aktuell)

   def loeschen(self):
      """Löscht das Gerät nach Rückfrage samt Verlauf. / deletes the device with its history after asking."""
      if self.aktuell is None:
         return
      n = len(geraet_verlauf(self.aktuell))
      if QtWidgets.QMessageBox.question(self, T.t("c_einsatz.einsatzgeraet"), T.t("c_einsatz.loeschen_frage", name=self.name.text(), zusatz=(
            T.t("c_einsatz.loeschen_verlauf", n=n) if n else ""))) != QtWidgets.QMessageBox.Yes:
         return
      geraet_loeschen(self.aktuell)
      self.aktuell = None
      self.laden()

   def _gewaehlt_akku(self):
      r = self.inh.currentRow()
      return self.inh.item(r, 0).text() if r >= 0 and self.inh.selectedItems() else None

   def einsetzen(self):
      """Fragt nach einem Akku und setzt ihn in das gewählte Gerät ein. / asks for a battery and puts it into the selected device."""
      from .akkudb import akku_waehlen
      if self.aktuell is None:
         QtWidgets.QMessageBox.information(self, T.t("c_einsatz.einsetzen"), T.t("c_einsatz.zuerst_speichern")); return
      nr = akku_waehlen(self, T.t("c_einsatz.akku_einsetzen"), T.t("c_einsatz.welcher_akku", name=self.name.text()))
      if not nr:
         return
      a = aktuell(nr)
      if a is not None and a["geraet_id"] != self.aktuell and QtWidgets.QMessageBox.question(
            self, T.t("c_einsatz.einsetzen"), T.t("c_einsatz.umsetzen_frage", nr=nr, name=a["name"])
            ) != QtWidgets.QMessageBox.Yes:
         return
      zuordnen(nr, self.aktuell)
      self.laden(self.aktuell)

   def entnehmen(self):
      """Entnimmt den markierten Akku aus dem Gerät. / removes the selected battery from the device."""
      nr = self._gewaehlt_akku()
      if nr:
         entnehmen(nr)
         self.laden(self.aktuell)

   def alle_entnehmen(self):
      """Entnimmt nach Rückfrage alle Akkus aus dem Gerät. / removes all batteries from the device after asking."""
      if self.aktuell is None:
         return
      rows = inhalt(self.aktuell)
      if rows and QtWidgets.QMessageBox.question(self, T.t("c_einsatz.entnehmen"), T.t("c_einsatz.alle_frage", n=len(rows), name=self.name.text())) == QtWidgets.QMessageBox.Yes:
         for r in rows:
            entnehmen(r["nummer"])
         self.laden(self.aktuell)

   def verlauf_zeigen(self):
      """Zeigt den Einsatz-Verlauf des Geräts in einem eigenen Fenster. / shows the usage history of the device in its own window."""
      if self.aktuell is None:
         return
      rows = geraet_verlauf(self.aktuell)
      d = QtWidgets.QDialog(self); d.setWindowTitle(T.t("c_einsatz.verlauf_titel", name=self.name.text())); d.resize(640, 400)
      v = QtWidgets.QVBoxLayout(d)
      t = QtWidgets.QTableWidget(len(rows), 4); t.setHorizontalHeaderLabels([T.t("c_einsatz.sp_akku"), T.t("c_einsatz.sp_bezeichnung"), T.t("c_einsatz.sp_von"), T.t("c_einsatz.sp_bis")])
      self._tabelle(t)
      for i, r in enumerate(rows):
         for j, w in enumerate((r["nummer"], r["bezeichnung"] or "", _tag(r["von"]), _tag(r["bis"]) or T.t("c_einsatz.steckt_noch"))):
            t.setItem(i, j, QtWidgets.QTableWidgetItem(w))
      t.resizeColumnsToContents()
      v.addWidget(t)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close); bb.rejected.connect(d.reject); v.addWidget(bb)
      d.exec()

   def _ueb_doppel(self, idx):
      """Doppelklick in der Übersicht: zum Gerät springen. / double click in the overview: jump to the device."""
      if not idx.isValid():
         return
      gid = self.ueb.item(idx.row(), 0).data(QtCore.Qt.UserRole)
      self.tabs.setCurrentIndex(0)
      self.laden(gid)


def einrichten(alc, menu):
   """Legt den Menüpunkt „Einsatzgeräte …“ im Akkus-Menü an. / adds the menu item "Einsatzgeräte …" to the Akkus menu."""
   a = menu.addAction(T.t("c_einsatz.menue"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.setToolTip(T.t("c_einsatz.menue_tip"))
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("einsatz", lambda: EinsatzDialog(getattr(alc, "ui", None))))
   alc.einsatz_aktion = a
   return a
