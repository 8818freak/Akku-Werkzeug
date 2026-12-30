# -*- coding: utf-8 -*-
# Mac-App: Energie und Stromkosten je Vorgang aus den Meßdateien (.amw).
# Energie = Integral U×I×dt über die Datenzeilen, Lade- und Entladephasen getrennt (Phasen wie
# gesundheit.amw_lesen); Netzenergie ≈ Ladeenergie / Wirkungsgrad; Kosten = Netzenergie × Strompreis.
# Dazu die Temperaturzeilen „# Temperatur: <sek> Akku <°C|-> Trafo <°C|-> Kühlkörper <°C|->“.
# Mac app: energy and electricity cost per run from the measurement files (.amw): integral of U×I×dt,
# charge and discharge phases separated (phases as gesundheit.amw_lesen); mains energy ≈ charge energy /
# efficiency; cost = mains energy × price. Plus the temperature lines.
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
import datetime
import os
import re

from PySide6 import QtCore, QtWidgets, QtGui

NAME = "pyalc7t"              # Schlüssel-Präfix in ALCCONFIG / key prefix in ALCCONFIG
STD_PREIS = 35.0              # ct/kWh
STD_WIRKUNGSGRAD = 75.0       # % (Ladegerät + Akku: Netzenergie → im Akku gespeicherte Energie)
MAX_LUECKE = 900              # s: längere Lücken zwischen Datenzeilen nicht integrieren (Neustart, Ausfall)
                              # s: do not integrate longer gaps between data lines (restart, outage)

# „# Temperatur: 000120 Akku 25.3 Trafo - Kühlkörper 31,0“ (°C wahlweise, Sekunden wahlweise vorn)
# "# Temperatur: ..." (°C optional, seconds optionally in front as "# 000120 Temperatur: ...")
_RE_TEMP = re.compile(r"^#\s*(?:(\d+)\s+)?Temperatur:\s*(?:(\d+)\s+)?Akku\s+(\S+)(?:\s*°C)?\s+Trafo\s+(\S+)(?:\s*°C)?"
                      r"\s+K\S*hlk\S*rper\s+(\S+)(?:\s*°C)?(?:\s+F\S*hler\s+(\S+))?")
# Mac-App 0.9.0: wahlweise „Fühler <°C>“ am Ende (externer Temperaturfühler, fuehler.temperaturzeile)
# 0.9.0: optional "Fühler <°C>" at the end (external temperature sensor, fuehler.temperaturzeile)


# --------------------------------------------------------------------------- Einstellungen
def _cfg(k, d):
   """Liest einen Wert aus ALCCONFIG, bei jedem Fehler die Vorgabe. / reads a config value, default on any error."""
   from .alcconfig import ALCCONFIG
   try:
      return ALCCONFIG.get(NAME, k, d)
   except _AlcConfigError:
      return d


def strompreis():
   """Strompreis in ct/kWh (Vorgabe 35, nie negativ). / electricity price in ct/kWh (default 35, never negative)."""
   try:
      return max(0.0, float(_cfg("strompreis_ct", STD_PREIS)))
   except (TypeError, ValueError):
      return STD_PREIS


def wirkungsgrad():
   """Wirkungsgrad Netz → Akku in % (Vorgabe 75, außerhalb 5–100 die Vorgabe).
   efficiency mains → battery in % (default 75, outside 5–100 the default is used)."""
   try:
      w = float(_cfg("lade_wirkungsgrad", STD_WIRKUNGSGRAD))
      return w if 5 <= w <= 100 else STD_WIRKUNGSGRAD
   except (TypeError, ValueError):
      return STD_WIRKUNGSGRAD


def einstellungen_setzen(preis=None, wg=None):
   """Speichert Strompreis und/oder Wirkungsgrad. / saves the electricity price and/or the efficiency."""
   from .alcconfig import ALCCONFIG
   if preis is not None:
      ALCCONFIG.put(NAME, "strompreis_ct", float(preis))
   if wg is not None:
      ALCCONFIG.put(NAME, "lade_wirkungsgrad", float(wg))
   try:
      ALCCONFIG.save()
   except (_AlcConfigError, AttributeError):
      _plog.debug("einstellungen_setzen", exc_info=True)


def netz_wh(lade_wh, wg=None):
   """Netzenergie (Wh) zur Ladeenergie. / mains energy (Wh) for a charge energy."""
   return (lade_wh or 0.0) / ((wg or wirkungsgrad()) / 100.0)


def kosten_eur(netz, preis=None):
   return (netz or 0.0) / 1000.0 * (preis if preis is not None else strompreis()) / 100.0


# --------------------------------------------------------------------------- Meßdatei
def _temp(w):
   """Temperaturtext → float oder None („-“, leer, unlesbar). / temperature text → float or None."""
   w = (w or "").replace(",", ".").replace("°C", "").strip()
   if w in ("", "-", "–", "?"):
      return None
   try:
      return float(w)
   except ValueError:
      return None


def temperaturen(pfad, mit_fuehler=False):
   """Temperaturzeilen einer .amw: Liste (sek, akku, trafo, kuehler) – fehlende Werte None; mit_fuehler=True hängt
   den Wert des externen Fühlers als fünftes Feld an (0.9.0).
   Temperature lines of an .amw: list (sec, battery, transformer, heat sink) – missing values None; mit_fuehler=True
   appends the external sensor value as a fifth field (0.9.0)."""
   erg = []
   try:
      with open(pfad, encoding="utf-8", errors="replace") as f:
         for z in f:
            if not z.startswith("#") or "Temperatur:" not in z:
               continue
            m = _RE_TEMP.match(z.strip())
            if not m:
               continue
            sek = m.group(2) or m.group(1)
            z = (int(sek) if sek else None, _temp(m.group(3)), _temp(m.group(4)), _temp(m.group(5)))
            erg.append(z + (_temp(m.group(6)),) if mit_fuehler else z)
   except OSError:
      return []
   return erg


def aus_amw(pfad):
   """Energie einer Meßdatei: dict(lade_wh, entl_wh, temp_max, dauer) oder None (Datei fehlt/unlesbar).
   Integriert wird trapezförmig zwischen aufeinanderfolgenden Datenzeilen derselben Phase.
   Energy of a measurement file (trapezoidal between consecutive data lines of the same phase)."""
   if not pfad or not os.path.isfile(pfad):
      return None
   from . import gesundheit as GES
   d = GES.amw_lesen(pfad)
   if d is None:
      return None
   # DE: Punkte sind (sek, U, I, Phase); Phasenwechsel und lange Lücken werden nicht überbrückt.
   # EN: points are (sec, U, I, phase); phase changes and long gaps are not bridged.
   wh = {"L": 0.0, "E": 0.0}
   pk = d["punkte"]
   for a, b in zip(pk, pk[1:]):
      dt = b[0] - a[0]
      if a[3] != b[3] or dt <= 0 or dt > MAX_LUECKE or b[3] not in wh:
         continue
      wh[b[3]] += dt * (a[1] * a[2] + b[1] * b[2]) / 2.0 / 3600.0
   # Akkutemperatur des Geräts, sonst die des externen Fühlers (0.9.0) / device battery temp, else external sensor
   temps = [t[1] if t[1] is not None else t[4] for t in temperaturen(pfad, mit_fuehler=True)
            if t[1] is not None or t[4] is not None]
   return dict(lade_wh=round(wh["L"], 3), entl_wh=round(wh["E"], 3),
               temp_max=max(temps) if temps else None, dauer=(pk[-1][0] - pk[0][0]) if pk else 0)


def nachberechnen(nummer=None):
   """Für alte Vorgänge ohne Energiewert nachträglich aus der Meßdatei rechnen (faul, beim Öffnen des Dialogs).
   Liefert die Zahl der ergänzten Vorgänge.
   Compute energy for old runs lazily from their measurement files; returns the number of runs filled."""
   from .akkudb import db
   with db() as c:
      sql = "SELECT id, messdatei FROM vorgaenge WHERE energie_wh IS NULL AND COALESCE(messdatei,'')<>''"
      rows = c.execute(sql + (" AND nummer=?" if nummer else ""), (nummer,) if nummer else ()).fetchall()
   neu = []
   for r in rows:
      e = aus_amw(r["messdatei"])
      if e:
         neu.append((e["lade_wh"], e["entl_wh"], e["temp_max"], r["id"]))
   if neu:
      with db() as c:
         c.executemany("UPDATE vorgaenge SET energie_wh=?, energie_entl_wh=?, temp_max=COALESCE(temp_max, ?) WHERE id=?", neu)
   return len(neu)


# --------------------------------------------------------------------------- Summen
def zeitraum(art, jetzt=None):
   """(von, bis) als 'JJJJ-MM-TT' für 'monat', 'vormonat', 'jahr', 'vorjahr', 'gesamt' (None, None).
   (from, to) for the named periods; bis is exclusive."""
   j = (jetzt or datetime.datetime.now()).date()
   if art == "monat":
      von = j.replace(day=1)
      bis = (von + datetime.timedelta(days=32)).replace(day=1)
   elif art == "vormonat":
      bis = j.replace(day=1)
      von = (bis - datetime.timedelta(days=1)).replace(day=1)
   elif art == "jahr":
      von, bis = j.replace(month=1, day=1), j.replace(year=j.year + 1, month=1, day=1)
   elif art == "vorjahr":
      von, bis = j.replace(year=j.year - 1, month=1, day=1), j.replace(month=1, day=1)
   else:
      return None, None
   return von.isoformat(), bis.isoformat()


def summen(von=None, bis=None, gliederung="akku", preis=None, wg=None):
   """Energiesummen der Vorgänge mit Ende in [von, bis) (Texte 'JJJJ-MM-TT', None = offen).
   gliederung: 'akku' | 'monat' | 'jahr'. Liefert (zeilen, gesamt); je Zeile dict(schluessel, titel,
   vorgaenge, lade_wh, entl_wh, netz_wh, kosten, ohne) – ohne = Vorgänge ohne Energiewert (keine Meßdatei).
   Energy sums of runs ending in [von, bis); grouped by battery, month or year."""
   from .akkudb import db, _nr_sort
   bed, arg = [], []
   if von:
      bed.append("g.ende >= ?"); arg.append(von)
   if bis:
      bed.append("g.ende < ?"); arg.append(bis)
   with db() as c:
      rows = c.execute("""SELECT g.nummer, g.ende, g.energie_wh, g.energie_entl_wh, a.bezeichnung
                          FROM vorgaenge g LEFT JOIN akkus a ON a.nummer=g.nummer %s""" %
                       (("WHERE " + " AND ".join(bed)) if bed else ""), arg).fetchall()
   gruppen = {}
   ges = dict(schluessel="", titel=T.KText("c_energie.gesamt"), vorgaenge=0, lade_wh=0.0, entl_wh=0.0, ohne=0)
   for r in rows:
      if gliederung == "monat":
         k, t = (r["ende"] or "")[:7], (r["ende"] or "")[:7]
      elif gliederung == "jahr":
         k, t = (r["ende"] or "")[:4], (r["ende"] or "")[:4]
      else:
         k, t = r["nummer"], ("%s  %s" % (r["nummer"], r["bezeichnung"] or "")).strip()
      g = gruppen.setdefault(k, dict(schluessel=k, titel=t, vorgaenge=0, lade_wh=0.0, entl_wh=0.0, ohne=0))
      for z in (g, ges):
         z["vorgaenge"] += 1
         if r["energie_wh"] is None:
            z["ohne"] += 1
         else:
            z["lade_wh"] += r["energie_wh"] or 0.0
            z["entl_wh"] += r["energie_entl_wh"] or 0.0
   for z in list(gruppen.values()) + [ges]:
      z["netz_wh"] = netz_wh(z["lade_wh"], wg)
      z["kosten"] = kosten_eur(z["netz_wh"], preis)
   if gliederung == "akku":
      zeilen = sorted(gruppen.values(), key=lambda z: _nr_sort(z["schluessel"]))
   else:
      zeilen = sorted(gruppen.values(), key=lambda z: z["schluessel"])
   return zeilen, ges


def akku_summe(nummer):
   """(Netzenergie Wh, Kosten €, Vorgänge mit Wert) eines Akkus über alle Zeit – für den Lebenslauf.
   (mains energy Wh, cost €, runs with a value) of one battery over all time – for the life record."""
   from .akkudb import db
   with db() as c:
      r = c.execute("SELECT SUM(energie_wh), COUNT(energie_wh) FROM vorgaenge WHERE nummer=?", (nummer,)).fetchone()
   n = netz_wh(r[0] or 0.0)
   return n, kosten_eur(n), r[1] or 0


# --------------------------------------------------------------------------- Dialog
def _z(x, n=1):
   """Zahl mit dem Dezimalzeichen der Programmsprache (Mac-App 0.9.3, B6: unter Englisch Punkt statt Komma).
   number with the decimal separator of the program language (0.9.3, B6: point instead of comma in English)."""
   from . import texte as T
   return T.Zahl(x, n).text(T.sprache())


class _ZahlItem(QtWidgets.QTableWidgetItem):
   """Tabellenzelle, die nach dem Zahlwert statt nach dem Text sortiert. / table cell sorting by number, not text."""

   def __init__(self, text, wert):
      """Text anzeigen, Zahl für die Sortierung merken. / shows the text, keeps the number for sorting."""
      super().__init__(text)
      self.setData(QtCore.Qt.UserRole, wert)
      self.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)

   def __lt__(self, other):
      """Vergleich nach Zahl, sonst nach Text. / compare by number, else by text."""
      a, b = self.data(QtCore.Qt.UserRole), other.data(QtCore.Qt.UserRole)
      try:
         return float(a) < float(b)
      except (TypeError, ValueError):
         return super().__lt__(other)


class EnergieDialog(QtWidgets.QDialog):
   """Energiekosten je Akku bzw. je Monat/Jahr für einen Zeitraum. / Energy cost per battery or month/year."""

   def __init__(self, parent=None):
      """Rechnet alte Vorgänge nach und baut Auswahl, Tabelle und Summenzeile auf.
      fills in old runs and builds the selection, the table and the totals line."""
      super().__init__(parent)
      self.setWindowTitle(T.t("c_energie.titel"))
      self.resize(900, 560)
      lay = QtWidgets.QVBoxLayout(self)
      QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
      try:
         n = nachberechnen()
      except Exception:
         _plog.exception("EnergieDialog.__init__: Nachberechnung fehlgeschlagen, meldet „0 Vorgänge“")
         n = 0
      finally:
         QtWidgets.QApplication.restoreOverrideCursor()
      oben = QtWidgets.QHBoxLayout()
      self.zr = QtWidgets.QComboBox()
      for k, t in (("monat", T.t("c_energie.dieser_monat")), ("vormonat", T.t("c_energie.letzter_monat")), ("jahr", T.t("c_energie.dieses_jahr")),
                   ("vorjahr", T.t("c_energie.letztes_jahr")), ("gesamt", T.t("c_energie.gesamte_zeit")), ("frei",
                                                                                                           T.t("c_energie.frei_waehlen"))):
         self.zr.addItem(t, k)
      self.zr.setCurrentIndex(self.zr.findData("jahr"))
      self.von = QtWidgets.QDateEdit(QtCore.QDate.currentDate().addMonths(-1)); self.von.setCalendarPopup(True)
      self.bis = QtWidgets.QDateEdit(QtCore.QDate.currentDate()); self.bis.setCalendarPopup(True)
      for w in (self.von, self.bis):
         w.setDisplayFormat("dd.MM.yyyy"); w.dateChanged.connect(self.laden)
      self.gl = QtWidgets.QComboBox()
      for k, t in (("akku", T.t("c_energie.je_akku")), ("monat", T.t("c_energie.je_monat")), ("jahr",
                                                                                              T.t("c_energie.je_jahr"))):
         self.gl.addItem(t, k)
      oben.addWidget(QtWidgets.QLabel(T.t("c_energie.zeitraum"))); oben.addWidget(self.zr)
      oben.addWidget(self.von); oben.addWidget(QtWidgets.QLabel(T.t("c_energie.bis"))); oben.addWidget(self.bis)
      oben.addWidget(QtWidgets.QLabel(T.t("c_energie.gliederung"))); oben.addWidget(self.gl); oben.addStretch(1)
      lay.addLayout(oben)
      zwei = QtWidgets.QHBoxLayout()
      self.preis = QtWidgets.QDoubleSpinBox(); self.preis.setRange(0, 500); self.preis.setDecimals(1)
      self.preis.setSuffix(" ct/kWh"); self.preis.setValue(strompreis())
      self.wg = QtWidgets.QDoubleSpinBox(); self.wg.setRange(5, 100); self.wg.setDecimals(0); self.wg.setSuffix(" %")
      self.wg.setValue(wirkungsgrad())
      self.wg.setToolTip(T.t("c_energie.wirkungsgrad_tip"))
      zwei.addWidget(QtWidgets.QLabel(T.t("c_energie.strompreis"))); zwei.addWidget(self.preis)
      zwei.addWidget(QtWidgets.QLabel(T.t("c_energie.wirkungsgrad_netz_akku"))); zwei.addWidget(self.wg); zwei.addStretch(1)
      lay.addLayout(zwei)
      self.tab = QtWidgets.QTableWidget(0, 7)
      self.tab.setHorizontalHeaderLabels([T.t("c_energie.akku_zeitraum"), T.t("detail.vorgaenge"), T.t("c_energie.geladen_wh"), T.t("c_energie.aus_netz_wh"),
                                          T.t("c_energie.entladen_wh"), T.t("c_energie.kosten"), T.t("c_energie.ohne_messdatei")])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      lay.addWidget(self.tab, 1)
      self.gesamt = QtWidgets.QLabel(); self.gesamt.setTextFormat(QtCore.Qt.RichText); lay.addWidget(self.gesamt)
      info = QtWidgets.QLabel(T.t("c_energie.erklaerung")
                              + ((T.t("c_energie.nachberechnet") % n) if n else ""))
      info.setWordWrap(True); info.setStyleSheet("color: gray"); lay.addWidget(info)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
      bb.rejected.connect(self.reject); lay.addWidget(bb)
      self.zr.currentIndexChanged.connect(self.laden)
      self.gl.currentIndexChanged.connect(self.laden)
      self.preis.valueChanged.connect(self._einstellung)
      self.wg.valueChanged.connect(self._einstellung)
      self.laden()

   def _einstellung(self, *a):
      einstellungen_setzen(self.preis.value(), self.wg.value())
      self.laden()

   def laden(self, *a):
      """Füllt Tabelle und Summe für Zeitraum und Gliederung; „bis“ im freien Zeitraum zählt einschließlich.
      fills table and totals; the free period's end date is inclusive (one day is added)."""
      # DE: Signale können schon während __init__ feuern, bevor die Tabelle existiert.
      # EN: signals may fire during __init__ before the table exists.
      if not hasattr(self, "tab"):
         return
      art = self.zr.currentData()
      frei = art == "frei"
      self.von.setVisible(frei); self.bis.setVisible(frei)
      if frei:
         von = self.von.date().toString("yyyy-MM-dd")
         bis = self.bis.date().addDays(1).toString("yyyy-MM-dd")
      else:
         von, bis = zeitraum(art)
      zeilen, ges = summen(von, bis, self.gl.currentData(), self.preis.value(), self.wg.value())
      self.tab.setSortingEnabled(False)
      self.tab.setRowCount(len(zeilen))
      for i, z in enumerate(zeilen):
         werte = [QtWidgets.QTableWidgetItem(z["titel"]), _ZahlItem(str(z["vorgaenge"]), z["vorgaenge"]),
                  _ZahlItem(_z(z["lade_wh"]), z["lade_wh"]), _ZahlItem(_z(z["netz_wh"]), z["netz_wh"]),
                  _ZahlItem(_z(z["entl_wh"]), z["entl_wh"]), _ZahlItem(_z(z["kosten"], 2) + " €", z["kosten"]),
                  _ZahlItem(str(z["ohne"]) if z["ohne"] else "", z["ohne"])]
         for j, it in enumerate(werte):
            self.tab.setItem(i, j, it)
      self.tab.setSortingEnabled(True)
      self.tab.resizeColumnsToContents()
      from .texte import uebersetzen as _ue          # Mac-App 0.9.3 (B6)
      self.gesamt.setText(T.t("c_energie.gesamt_zeile") % (ges["vorgaenge"], _z(ges["lade_wh"]), _z(ges["netz_wh"] / 1000.0, 3),
                                             _z(ges["entl_wh"]), _z(ges["kosten"], 2),
                                             (" <span style='color:gray'>%s</span>" % _ue(T.KText("vm093b.ohne_messdatei") % ges["ohne"]))
                                             if ges["ohne"] else ""))


def einrichten(alc, menu):
   """Legt den Menüpunkt „Energiekosten …“ im Akkus-Menü an. / adds the menu item to the Akkus menu."""
   a = menu.addAction(T.t("c_energie.menue"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.setToolTip(T.t("c_energie.menue_tip"))
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("energie", lambda: EnergieDialog(getattr(alc, "ui", None))))
   alc.energie_aktion = a
   return a
