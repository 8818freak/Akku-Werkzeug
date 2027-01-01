# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Zellen-Paarung – Gruppen gleichwertiger Akkus (Kapazität und Innenwiderstand innerhalb einer Toleranz).
# Mac app extension to pyalc7t (GPLv2 or later):
# cell matching – groups of equivalent batteries (capacity and internal resistance within a tolerance).
#
# gruppen() ist rein (ohne Datenbank, ohne Qt) und damit testbar; kandidaten() liest die Datenbank.
# gruppen() is pure (no database, no Qt) and thus testable; kandidaten() reads the database.
#
# Übernahme als Satz: einsatz.satz_anlegen(name, nummern, typ, standort), wenn das Modul vorhanden ist.
# Ersatz ohne einsatz-Modul: je Akku ein Logbuch-Eintrag (Art „notiz“) „Satz <Name>: …“ und die Nummern
# in die Zwischenablage – so geht die Zusammenstellung nicht verloren und ist im Logbuch auffindbar.
# Taking over as set: einsatz.satz_anlegen(...) if the module exists.  Fallback without the einsatz module:
# one log entry (kind "notiz") "Satz <name>: …" per battery and the numbers to the clipboard.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import itertools

from . import texte as T
from PySide6 import QtCore, QtGui, QtWidgets

STD_N = 4
STD_TOL_KAP = 3.0       # ± % Kapazität / capacity
STD_TOL_RI = 15.0       # ± % Innenwiderstand / internal resistance


# --------------------------------------------------------------------------- Kern (rein) / core (pure)
def _abweichung(werte):
   """Größte Abweichung vom Mittelwert in % / largest deviation from the mean in %."""
   m = sum(werte) / len(werte)
   if m <= 0:
      return float("inf")
   return 100.0 * max(abs(w - m) for w in werte) / m


def _bewerten(gruppe, tol_kap, tol_ri):
   """Streuung einer Kandidatengruppe; None, wenn Kapazität oder Ri außerhalb der Toleranz liegt.
   spread of a candidate group; None if capacity or Ri is outside the tolerance."""
   kap = [a["kap"] for a in gruppe]
   sk = _abweichung(kap)
   if sk > tol_kap:
      return None
   sr = None
   if tol_ri is not None:
      sr = _abweichung([a["ri"] for a in gruppe])
      if sr > tol_ri:
         return None
   # Streuung: Summe der auf die Toleranz bezogenen Abweichungen (0 = völlig gleich)
   # spread: sum of deviations relative to the tolerance (0 = identical)
   streuung = sk / tol_kap if tol_kap else sk
   if sr is not None:
      streuung += sr / tol_ri if tol_ri else sr
   ris = [a["ri"] for a in gruppe if a.get("ri") is not None]
   return dict(nummern=[a["nummer"] for a in gruppe], kap_mittel=sum(kap) / len(kap),
               ri_mittel=(sum(ris) / len(ris)) if len(ris) == len(gruppe) else None,
               streuung_kap=sk, streuung_ri=sr, streuung=streuung, schluessel=gruppe[0].get("schluessel"))


def gruppen(akkus_daten, n=STD_N, tol_kap=STD_TOL_KAP, tol_ri=STD_TOL_RI, max_kandidaten=14):
   """Gruppen aus je n Akkus bilden, deren Kapazität (und Innenwiderstand) innerhalb ±tol % des
   Gruppenmittels liegt.  Jeder Akku kommt höchstens in einer Gruppe vor; die engsten Gruppen zuerst.
   Form groups of n batteries whose capacity (and internal resistance) lie within ±tol % of the group mean.
   Each battery is in at most one group; tightest groups first.

   akkus_daten: Liste dict(nummer, kap [Ah], ri [Ohm] oder None, schluessel optional).
     Nur Akkus gleichen „schluessel“ (z. B. Chemie, Vorlage) werden zusammengefaßt.
     Only batteries with the same "schluessel" (e.g. chemistry, template) are combined.
   tol_ri=None: Innenwiderstand nicht berücksichtigen; sonst werden Akkus ohne Ri-Wert übergangen.
     tol_ri=None: ignore internal resistance; otherwise batteries without Ri value are skipped.
   Liefert Liste dict(nummern, kap_mittel, ri_mittel, streuung_kap, streuung_ri, streuung, schluessel),
   sortiert nach streuung (aufsteigend).
   Returns list of dict(...), sorted by streuung (ascending)."""
   n = int(n)
   if n < 2:
      raise ValueError("%s / %s" % T.beide("c_paarung.n_mindestens_2"))
   brauchbar = [a for a in akkus_daten if a.get("kap") and a["kap"] > 0
                and (tol_ri is None or (a.get("ri") is not None and a["ri"] > 0))]
   nach_schl = {}
   for a in brauchbar:
      nach_schl.setdefault(a.get("schluessel"), []).append(a)
   kandidaten = []
   for liste in nach_schl.values():
      liste = sorted(liste, key=lambda a: a["kap"])
      gesehen = set()
      for i in range(len(liste)):
         # Akkus, deren Kapazität höchstens 2·tol über dem kleinsten liegt, können zusammenpassen
         # batteries whose capacity is at most 2·tol above the smallest may fit together
         grenze = liste[i]["kap"] * (1 + 2 * tol_kap / 100.0) * 1.0000001
         fenster = [a for a in liste[i:] if a["kap"] <= grenze]
         if len(fenster) < n:
            continue
         if len(fenster) > max(max_kandidaten, n):
            # zu viele für alle Kombinationen: die mit Kapazität nahe am Fenster-Anfang, dazu Ri-Nachbarn
            # too many for all combinations: those closest in capacity
            fenster = fenster[:max(max_kandidaten, n)]
         erster, rest = fenster[0], fenster[1:]
         for komb in itertools.combinations(rest, n - 1):
            g = (erster,) + komb
            schl = tuple(sorted(a["nummer"] for a in g))
            if schl in gesehen:
               continue
            gesehen.add(schl)
            b = _bewerten(g, tol_kap, tol_ri)
            if b:
               kandidaten.append(b)
   kandidaten.sort(key=lambda g: (g["streuung"], -g["kap_mittel"]))
   vergeben, erg = set(), []
   for g in kandidaten:
      if vergeben.isdisjoint(g["nummern"]):
         erg.append(g)
         vergeben.update(g["nummern"])
   return erg


# --------------------------------------------------------------------------- Datenbank / database
def _chemie(r):
   """Chemie des Akkus; wenn leer, aus dem Akkutyp abgeleitet. / chemistry of the battery; if empty, derived from the type."""
   from .alccore import dict_akku_typ
   c = (r["chemie"] or "").strip()
   return c or dict_akku_typ.get(r["akkutyp"], "?")


RI_SCHAETZUNG = "schaetzung"   # Mac-App 0.9.4: Ri aus Stromsprüngen (wie bisher) / Ri from current steps (as before)
RI_HAND = "hand"               # Mac-App 0.9.4: Ri von Hand (Vierleiter), jüngste Messung / manual Ri, latest reading


def kandidaten(chemie=None, gleiche_vorlage=False, ri_quelle=RI_SCHAETZUNG):
   """Nicht ausgemusterte Akkus mit gemessener Kapazität als dict-Liste für gruppen().
   Non-retired batteries with measured capacity as dict list for gruppen().
   chemie: nur diese Chemie (Text wie in der Vorlage, sonst Akkutyp-Name) oder None = alle.
   gleiche_vorlage: Schlüssel enthält auch die Vorlage.
   ri_quelle (Mac-App 0.9.4): RI_SCHAETZUNG (Schätzwerte aus Stromsprüngen, wie bisher) oder RI_HAND (jüngste Messung
   von Hand, Vierleiter) – die beiden Meßarten werden nie gemischt. / the two kinds of Ri are never mixed."""
   from .akkudb import db, gemessene_kapazitaet
   from . import gesundheit as GES
   with db() as c:
      rows = c.execute("""SELECT a.nummer, a.bezeichnung, a.vorlage_id, v.name AS vname, v.akkutyp, v.chemie,
                                 v.zellen, v.cnenn
                          FROM akkus a LEFT JOIN vorlagen v ON v.id=a.vorlage_id
                          WHERE COALESCE(a.ausgemustert,0)=0 AND COALESCE(a.gast,0)=0""").fetchall()
   erg = []
   for r in rows:
      ch = _chemie(r) if r["vname"] is not None else "?"
      if chemie and ch.lower() != chemie.lower():
         continue
      kap, am = gemessene_kapazitaet(r["nummer"])
      if not kap:
         continue
      ri = None
      try:
         if ri_quelle == RI_HAND:
            from . import handeingabe as _H
            ri = _H.ri_aktuell(r["nummer"])
         else:
            st, wort, farbe, e = GES.kurzbewertung(r["nummer"])
            if e:
               ri = e.get("r_zelle")
      except Exception:
         _plog.debug("kandidaten: Innenwiderstand fehlt je Akku", exc_info=True)
      schl = (ch.lower(), r["vorlage_id"]) if gleiche_vorlage else ch.lower()
      erg.append(dict(nummer=r["nummer"], kap=kap, ri=ri, schluessel=schl, chemie=ch, vname=r["vname"] or "",
                      bezeichnung=r["bezeichnung"] or "", cnenn=r["cnenn"], gemessen_am=am or ""))
   return erg


def chemien():
   """Vorkommende Chemien nicht ausgemusterter Akkus / chemistries of non-retired batteries."""
   from .akkudb import db
   with db() as c:
      rows = c.execute("""SELECT DISTINCT v.akkutyp, v.chemie FROM akkus a JOIN vorlagen v ON v.id=a.vorlage_id
                          WHERE COALESCE(a.ausgemustert,0)=0 AND COALESCE(a.gast,0)=0""").fetchall()
   return sorted({_chemie(r) for r in rows}, key=str.lower)


def satz_uebernehmen(name, nummern, typ="", standort=""):
   """Gruppe als Satz speichern.  Liefert (art, ergebnis): ("einsatz", Rückgabe) oder ("logbuch", None).
   Store group as set.  Returns (kind, result)."""
   try:
      from . import einsatz
      fn = einsatz.satz_anlegen
   except (ImportError, AttributeError):
      fn = None
   if fn is not None:
      return "einsatz", fn(name, list(nummern), typ=typ, standort=standort)
   from .akkudb import ereignis
   text = T.t("c_paarung.satz_notiz", "de") % (name, ", ".join(nummern))   # Logbuch deutsch / log in German
   for nr in nummern:
      ereignis(nr, None, "notiz", text)
   return "logbuch", None


# --------------------------------------------------------------------------- Dialog
def _zahl(x, st=3):
   """Zahl mit dem Dezimalzeichen der Programmsprache (Mac-App 0.9.3, B6: unter Englisch Punkt statt Komma).
   number with the decimal separator of the program language (0.9.3, B6: point instead of comma in English)."""
   return T.Zahl(x, st).text(T.sprache())


class PaarungDialog(QtWidgets.QDialog):
   """Vorschläge für gleichwertige Akku-Gruppen; Übernahme als Satz.
   Suggestions for equivalent battery groups; taking over as set."""

   def __init__(self, parent=None):
      """Baut den Dialog: Filter, Toleranzen, Ergebnistabelle und Knöpfe.
      builds the dialog: filters, tolerances, result table and buttons."""
      super().__init__(parent)
      self.setWindowTitle("Zellen-Paarung")
      self.resize(860, 560)
      lay = QtWidgets.QVBoxLayout(self)
      erkl = QtWidgets.QLabel(
         T.t("c_paarung.sucht_unter_den_nicht_ausgemusterten"))
      erkl.setWordWrap(True)
      lay.addWidget(erkl)
      form = QtWidgets.QGridLayout()
      self.chemie = QtWidgets.QComboBox()
      self.chemie.addItem(T.t("c_paarung.alle_getrennt_nach_chemie"), None)
      try:
         for c in chemien():
            self.chemie.addItem(c, c)
      except Exception:
         pass
      form.addWidget(QtWidgets.QLabel(T.t("c_paarung.chemie")), 0, 0); form.addWidget(self.chemie, 0, 1)
      self.vorlage = QtWidgets.QCheckBox(T.t("c_paarung.nur_gleicher_akkutyp_vorlage"))
      form.addWidget(self.vorlage, 0, 2, 1, 2)
      self.n = QtWidgets.QSpinBox(); self.n.setRange(2, 24); self.n.setValue(STD_N); self.n.setSuffix(T.t("c_paarung.zellen"))
      form.addWidget(QtWidgets.QLabel(T.t("c_paarung.gruppengroesse")), 1, 0); form.addWidget(self.n, 1, 1)
      self.tk = QtWidgets.QDoubleSpinBox(); self.tk.setRange(0.5, 30); self.tk.setSingleStep(0.5)
      self.tk.setValue(STD_TOL_KAP); self.tk.setPrefix("± "); self.tk.setSuffix(" %")
      form.addWidget(QtWidgets.QLabel(T.t("c_paarung.toleranz_kapazitaet")), 1, 2); form.addWidget(self.tk, 1, 3)
      self.mit_ri = QtWidgets.QCheckBox(T.t("c_paarung.innenwiderstand_beruecksichtigen_toleranz")); self.mit_ri.setChecked(True)
      self.tr = QtWidgets.QDoubleSpinBox(); self.tr.setRange(1, 100); self.tr.setValue(STD_TOL_RI)
      self.tr.setPrefix("± "); self.tr.setSuffix(" %")
      self.mit_ri.toggled.connect(self.tr.setEnabled)
      form.addWidget(self.mit_ri, 2, 0, 1, 2); form.addWidget(self.tr, 2, 3)
      # Mac-App 0.9.4: Quelle des Innenwiderstands – Schätzwerte ODER von Hand (nie gemischt)
      # 0.9.4: source of the internal resistance – estimates OR by hand (never mixed)
      self.ri_quelle = QtWidgets.QComboBox()
      self.ri_quelle.addItem(T.t("c_hand094.paarung_ri_schaetzung"), RI_SCHAETZUNG)
      self.ri_quelle.addItem(T.t("c_hand094.paarung_ri_hand"), RI_HAND)
      self.mit_ri.toggled.connect(self.ri_quelle.setEnabled)
      form.addWidget(self.ri_quelle, 2, 2)
      b = QtWidgets.QPushButton(T.t("knopf.suchen")); b.setDefault(True); b.clicked.connect(self.suchen)
      form.addWidget(b, 2, 4)
      lay.addLayout(form)
      self.tab = QtWidgets.QTableWidget(0, 6)
      self.tab.setHorizontalHeaderLabels([
          T.t("begriffe.akkus"),
          T.t("begriffe.chemie"),
          T.t("c_paarung.kapazitaet"),
          T.t("c_paarung.streuung_kap"),
          T.t("c_paarung.ri_je_zelle"),
          T.t("c_paarung.streuung_ri")])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      lay.addWidget(self.tab, 1)
      self.status = QtWidgets.QLabel(); self.status.setStyleSheet("color: gray"); self.status.setWordWrap(True)
      lay.addWidget(self.status)
      unten = QtWidgets.QHBoxLayout()
      self.ueber = QtWidgets.QPushButton(T.t("c_paarung.als_satz_uebernehmen")); self.ueber.clicked.connect(self.uebernehmen)
      unten.addWidget(self.ueber)
      kopie = QtWidgets.QPushButton(T.t("c_paarung.liste_kopieren")); kopie.clicked.connect(self.kopieren)
      unten.addWidget(kopie)
      unten.addStretch(1)
      zu = QtWidgets.QPushButton(T.t("knopf.schliessen")); zu.clicked.connect(self.accept)
      unten.addWidget(zu)
      lay.addLayout(unten)
      self.ergebnis = []
      self.suchen()

   def suchen(self):
      """Kandidaten laden, Gruppen bilden und die Tabelle füllen. / load candidates, form groups and fill the table."""
      QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
      try:
         daten = kandidaten(self.chemie.currentData(), self.vorlage.isChecked(),
                            self.ri_quelle.currentData() or RI_SCHAETZUNG)
         tol_ri = self.tr.value() if self.mit_ri.isChecked() else None
         self.ergebnis = gruppen(daten, self.n.value(), self.tk.value(), tol_ri)
      finally:
         QtWidgets.QApplication.restoreOverrideCursor()
      chem = {a["nummer"]: a["chemie"] for a in daten}
      self.tab.setRowCount(len(self.ergebnis))
      for i, g in enumerate(self.ergebnis):
         werte = (", ".join(g["nummern"]), chem.get(g["nummern"][0], ""), "%s Ah" % _zahl(g["kap_mittel"]),
                  "± %s %%" % _zahl(g["streuung_kap"], 1),
                  ("%s mΩ" % _zahl(g["ri_mittel"] * 1000, 0)) if g["ri_mittel"] else "–",
                  ("± %s %%" % _zahl(g["streuung_ri"], 1)) if g["streuung_ri"] is not None else "–")
         for j, w in enumerate(werte):
            self.tab.setItem(i, j, QtWidgets.QTableWidgetItem(w))
      self.tab.resizeColumnsToContents()
      ohne_ri = sum(1 for a in daten if a["ri"] is None)
      # Mac-App 0.9.3: beide Sätze einzeln übersetzen (zusammengesetzt fand der Katalog sie nicht)
      # 0.9.3: translate both sentences separately (joined, the catalogue did not find them)
      t = T.t("vm093.paarung_gefunden") % (len(daten), len(self.ergebnis))
      if self.mit_ri.isChecked() and ohne_ri:
         t += " " + T.t("vm093e.paarung_ohne_ri") % ohne_ri
      self.status.setText(t)
      if self.ergebnis:
         self.tab.selectRow(0)
      self.ueber.setEnabled(bool(self.ergebnis))

   def _gewaehlt(self):
      r = self.tab.currentRow()
      return self.ergebnis[r] if 0 <= r < len(self.ergebnis) else None

   def kopieren(self):
      """Ganze Tabelle tabulatorgetrennt in die Zwischenablage. / copies the whole table tab-separated to the clipboard."""
      zeilen = ["\t".join(self.tab.item(i, j).text() for j in range(self.tab.columnCount()))
                for i in range(self.tab.rowCount())]
      QtWidgets.QApplication.clipboard().setText("\n".join(zeilen))

   def uebernehmen(self):
      """Gewählte Gruppe als Satz übernehmen (einsatz-Modul oder Logbuch-Ersatz, siehe Dateikopf).
      take the selected group over as a set (einsatz module or log fallback, see the file header)."""
      g = self._gewaehlt()
      if not g:
         return
      name, ok = QtWidgets.QInputDialog.getText(self, T.t("c_paarung.als_satz_uebernehmen_2"),
                                                T.t("c_paarung.name_des_satzes_fuer_die") % ", ".join(g["nummern"]))
      if not ok or not name.strip():
         return
      try:
         art, _ = satz_uebernehmen(name.strip(), g["nummern"])
      except Exception as e:
         QtWidgets.QMessageBox.warning(self, T.t("c_paarung.satz"), T.t("c_paarung.der_satz_konnte_nicht_angelegt") % e); return
      if art == "einsatz":
         QtWidgets.QMessageBox.information(self, T.t("c_paarung.satz"), T.t("c_paarung.satz_angelegt") % name.strip())
      else:
         QtWidgets.QApplication.clipboard().setText(", ".join(g["nummern"]))
         QtWidgets.QMessageBox.information(
            self, T.t("c_paarung.satz"), T.t("c_paarung.die_verwaltung_von_saetzen_ist") % name.strip())


def einrichten(alc, menu):
   """Menüpunkt „Zellen-Paarung …“ anlegen. / adds the menu item for cell matching."""
   a = menu.addAction("Zellen-Paarung …")
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("paarung", lambda: PaarungDialog(alc.ui)))
   alc.paarung_aktion = a
   return a
