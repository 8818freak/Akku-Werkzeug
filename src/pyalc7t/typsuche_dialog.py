# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): Desktop-Fenster „Akkutyp nach Eigenschaften suchen“ (Rangfolge aus typsuche.py, gleich
# wie Webseite und App) und „Wo steckt …? / Was steckt in …?“ (akkuliste.wo). Alle Texte aus dem gemeinsamen Katalog.
# Mac app 0.8.10 (0.9 part 2): desktop windows "find battery type by properties" (ranking from typsuche.py, same as
# web page and app) and "where is …? / what is in …?" (akkuliste.wo). All texts from the shared catalogue.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from PySide6 import QtCore, QtGui, QtWidgets

from . import texte as T
from . import typsuche as TS


class _Zahl(QtWidgets.QTableWidgetItem):
   """Tabellenzelle, die nach der Zahl in UserRole sortiert. / table cell that sorts by the number in UserRole."""

   def __lt__(self, other):
      """Vergleicht die Zahlen; ohne Zahl wird wie Text verglichen. / compares the numbers; without a number it compares as text."""
      a, b = self.data(QtCore.Qt.UserRole), other.data(QtCore.Qt.UserRole)
      try:
         return float(a) < float(b)
      except (TypeError, ValueError):
         return super().__lt__(other)


def _z(x, st=0):
   """Zahl mit st Nachkommastellen, im Deutschen mit Komma; leer bleibt leer.
   number with st decimals, with a decimal comma in German; empty stays empty."""
   if x is None or x == "":
      return ""
   s = ("%." + str(st) + "f") % float(x)
   return s.replace(".", ",") if T.sprache() == "de" else s


class TypsucheDialog(QtWidgets.QDialog):
   """Fenster „Akkutyp nach Eigenschaften suchen“ mit Eingabefeldern und Treffertabelle.
   window "find battery type by properties" with input fields and a result table."""

   def __init__(self, parent=None):
      """Baut die Felder, Auswahllisten und die Tabelle auf. / builds the fields, combo boxes and the table."""
      super().__init__(parent)
      self.setWindowTitle(T.t("typsuche.titel"))
      self.resize(1000, 620)
      v = QtWidgets.QVBoxLayout(self)
      hinweis = QtWidgets.QLabel(T.t("typsuche.erklaerung"))
      hinweis.setWordWrap(True)
      v.addWidget(hinweis)
      g = QtWidgets.QGridLayout()
      self.felder = {}
      self.chemie = QtWidgets.QComboBox()
      self.chemie.addItem("", "")
      from .alccore import dict_akku_typ
      for code, name in sorted(dict_akku_typ.items(), key=lambda kv: kv[1].lower()):
         self.chemie.addItem(name, name)
      self.bauform = QtWidgets.QComboBox(); self.bauform.setEditable(True)
      self.bauform.addItem("")
      for b in TS.BAUFORMEN:
         self.bauform.addItem(b)
      self.quelle = QtWidgets.QComboBox()
      for d, k in (("alle", "typsuche.quelle_alle"), ("eigene", "typsuche.quelle_eigene"),
                   ("katalog", "typsuche.quelle_katalog")):
         self.quelle.addItem(T.t(k), d)
      eintraege = [("chemie", self.chemie), ("bauform", self.bauform)]
      for n in ("spannung", "zellen", "kapazitaet_von", "kapazitaet_bis", "laenge", "durchmesser", "gewicht",
                "stecker", "hersteller", "freitext"):
         e = QtWidgets.QLineEdit(); e.returnPressed.connect(self.suchen)
         self.felder[n] = e
         eintraege.append((n, e))
      eintraege.append(("quelle", self.quelle))
      for i, (n, w) in enumerate(eintraege):
         zeile, spalte = divmod(i, 3)
         g.addWidget(QtWidgets.QLabel(T.t("typsuche." + n) + ":"), zeile, spalte * 2)
         g.addWidget(w, zeile, spalte * 2 + 1)
      v.addLayout(g)
      h = QtWidgets.QHBoxLayout()
      self.info = QtWidgets.QLabel("")
      h.addWidget(self.info, 1)
      b = QtWidgets.QPushButton(T.t("knopf.zuruecksetzen")); b.clicked.connect(self.leeren); h.addWidget(b)
      b = QtWidgets.QPushButton(T.t("knopf.suchen")); b.setDefault(True); b.clicked.connect(self.suchen); h.addWidget(b)
      v.addLayout(h)
      # Mac-App 0.9.2: Spalte „Datenblatt“ mit Archivkopie (archive.org) vor den Befunden
      # 0.9.2: column "datasheet" with archived copy before the findings
      self.tab = QtWidgets.QTableWidget(0, 11)
      self.tab.setHorizontalHeaderLabels([T.t("typsuche.trefferquote"), T.t("liste.akkutyp"), T.t("typsuche.quelle"),
                                          T.t("detail.hersteller"), T.t("detail.chemie"), T.t("detail.zellen"),
                                          T.t("detail.nennspannung"), T.t("liste.kapazitaet"), T.t("detail.bauform"),
                                          T.t("quellen.datenblatt"), T.t("detail.befunde")])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.cellClicked.connect(self._quelle_oeffnen)
      v.addWidget(self.tab, 1)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
      bb.rejected.connect(self.reject)
      v.addWidget(bb)

   def _quellzelle(self, t):
      """Mac-App 0.9.2: Zelle „Datenblatt · Archivkopie“; die Adressen stehen in UserRole (sortierfest, ohne Zell-
      Widget). / 0.9.2: cell "datasheet · archived copy"; the addresses are kept in UserRole (survives sorting)."""
      u, a = t.get("quelle_url") or "", t.get("quelle_archiv") or ""
      it = QtWidgets.QTableWidgetItem(" · ".join(x for x in (T.t("quellen.datenblatt") if u else "",
                                                             T.t("ueber.archiv") if a else "") if x))
      it.setData(QtCore.Qt.UserRole, (u, a))
      if u:
         it.setForeground(QtGui.QColor("#2a6fd6"))
         it.setToolTip(u + (("\n" + a) if a else ""))
      return it

   def _quelle_oeffnen(self, zeile, spalte):
      """Mac-App 0.9.2: Klick auf „Datenblatt“ – Auswahl Original oder Archivkopie, Öffnen im Browser.
      0.9.2: click on "datasheet" – choose original or archived copy, open in the browser."""
      if spalte != 9:
         return
      it = self.tab.item(zeile, spalte)
      u, a = (it.data(QtCore.Qt.UserRole) if it is not None else None) or ("", "")
      if not u:
         return
      m = QtWidgets.QMenu(self)
      ziele = [(T.t("quellen.datenblatt"), u)] + ([(T.t("ueber.archiv"), a)] if a else [])
      for name, ziel in ziele:
         m.addAction(name, lambda z=ziel: QtGui.QDesktopServices.openUrl(QtCore.QUrl(z)))
      m.exec(QtGui.QCursor.pos())

   def werte(self):
      """Sammelt die ausgefüllten Suchfelder als dict (leere fehlen). / collects the filled search fields as a dict (empty ones are left out)."""
      q = {n: e.text().strip() for n, e in self.felder.items() if e.text().strip()}
      if self.chemie.currentData():
         q["chemie"] = self.chemie.currentData()
      if self.bauform.currentText().strip():
         q["bauform"] = self.bauform.currentText().strip()
      return q

   def leeren(self):
      """Setzt alle Felder und die Treffer zurück. / resets all fields and the results."""
      for e in self.felder.values():
         e.clear()
      self.chemie.setCurrentIndex(0); self.bauform.setEditText(""); self.tab.setRowCount(0); self.info.setText("")

   def suchen(self):
      """Sucht über typsuche.py (höchstens 200 Treffer) und füllt die Tabelle. / searches via typsuche.py (at most 200 hits) and fills the table."""
      erg = TS.suchen(self.werte(), self.quelle.currentData(), 200, T.sprache())
      if erg.get("fehlt"):
         self.info.setText(T.t("typsuche.mindestens_ein")); self.tab.setRowCount(0)
         return
      tr = erg["treffer"]
      self.info.setText(T.t("typsuche.treffer", anzahl=erg["anzahl"]) if tr else T.t("typsuche.keine"))
      self.tab.setSortingEnabled(False)
      self.tab.setRowCount(len(tr))
      for i, t in enumerate(tr):
         q = _Zahl(("%s %%  %s" % (_z(t["quote"], 0), T.t("typsuche.exakt"))) if t["exakt"] else "%s %%" % _z(t["quote"]))
         q.setData(QtCore.Qt.UserRole, t["quote"])
         farbe = "#22aa44" if t["exakt"] else ("#cc9900" if t["quote"] >= 60 else "#888888")
         q.setForeground(QtGui.QColor(farbe))
         merk = []
         for m in t["merkmale"]:
            if m["abweichung"]:
               merk.append(T.t("typsuche.abweichung", merkmal=m["name"], abweichung=_z(m["abweichung"], 0)))
            elif m["punkte"] >= 0.999:
               merk.append(T.t("typsuche.passt", merkmal=m["name"]))
            elif m["punkte"] <= 0.001:
               merk.append(T.t("typsuche.passt_nicht", merkmal=m["name"]))
         zellen = [q, QtWidgets.QTableWidgetItem(t["name"]),
                   QtWidgets.QTableWidgetItem(T.t("typsuche.eigen") if t["quelle"] == "eigen" else T.t("typsuche.katalog")),
                   QtWidgets.QTableWidgetItem(t["hersteller"]), QtWidgets.QTableWidgetItem(t["chemie_name"]),
                   QtWidgets.QTableWidgetItem(str(t["zellen"] or "")),
                   QtWidgets.QTableWidgetItem((_z(t["spannung_v"], 1) + " V") if t["spannung_v"] else ""),
                   QtWidgets.QTableWidgetItem((_z(t["kapazitaet_mah"], 0) + " mAh") if t["kapazitaet_mah"] else ""),
                   QtWidgets.QTableWidgetItem(t["bauform"] or ""), self._quellzelle(t),
                   QtWidgets.QTableWidgetItem("; ".join(merk))]
         for j, it in enumerate(zellen):
            self.tab.setItem(i, j, it)
      self.tab.setSortingEnabled(True)
      self.tab.resizeColumnsToContents()


def wo_steckt(parent, vorbelegt=""):
   """„Wo steckt Akku X / was steckt in Y?“ – Eingabe, Ergebnis als Nachricht; liefert eine Akkunummer zum Wählen
   (bei eindeutigem Akku-Treffer) oder "". / ask, show the result; returns a battery number to select or ""."""
   from . import akkuliste as AL
   text, ok = QtWidgets.QInputDialog.getText(parent, T.t("einsatzort.titel"),
                                             T.t("einsatzort.wo_ist") + " / " + T.t("einsatzort.was_steckt"),
                                             QtWidgets.QLineEdit.Normal, vorbelegt)
   if not ok or not text.strip():
      return ""
   bild = None
   try:
      from .akkudb import _ALC
      alc = _ALC[0]
      bild = alc.schnittstellen.zustand.bild() if getattr(alc, "schnittstellen", None) else None
   except Exception:
      _plog.debug("wo_steckt: Zustandsbild optional", exc_info=True)
   r = AL.wo(text.strip(), bild)
   zeilen = []
   nr = ""
   a = r.get("akku")
   if a:
      nr = a["nummer"]
      ort = a.get("einsatzort") or ""
      if a.get("einsatzgeraet"):
         ort = (ort + " · " if ort else "") + a["einsatzgeraet"]
      ig = a.get("im_geraet") or {}
      if ig.get("art") == "ladegeraet":
         ort = (ort + " · " if ort else "") + T.t("liste.im_ladegeraet", ort="%s · %s %s" % (
            ig.get("geraet"), T.t("begriffe.kanal"), ig.get("kanal")))
      zeilen.append(T.t("einsatzort.ort_von", nummer=nr, ort=ort) if ort else
                    "%s: %s" % (T.t("detail.titel", nummer=nr), T.t("einsatzort.kein_ort")))
   for o in r.get("orte") or []:
      zeilen.append(T.t("einsatzort.treffer", ort=o["ort"], anzahl=len(o["akkus"])) + " " +
                    ", ".join("%s%s" % (x["nummer"], (" (%s)" % x["bezeichnung"]) if x["bezeichnung"] else "")
                              for x in o["akkus"]))
   if not zeilen:
      zeilen.append(T.t("einsatzort.leer_ort", ort=text.strip()))
   QtWidgets.QMessageBox.information(parent, T.t("einsatzort.titel"), "\n\n".join(zeilen))
   return nr
