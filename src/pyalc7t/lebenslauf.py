# -*- coding: utf-8 -*-
# Mac-App: Akku-Lebenslauf (Kauf, Alter, Einsatz, Nutzung, Kapazitätsverlauf, Energie) und
# Ausmusterungs-Vorschlag: gemessene Kapazität unter Schwelle, Innenwiderstand gestiegen, Alter je Chemie.
# Schwellen einstellbar (ALCCONFIG), Vorschläge nur als Hinweis – ausgemustert wird nur von Hand.
# Mac app: battery life cycle and retirement suggestion (capacity below threshold, internal resistance
# risen, age per chemistry). Thresholds configurable (ALCCONFIG); suggestions only – retiring is manual.
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
import datetime

from . import texte as _T

# Mac-App 0.4.1: ohne Bildschirm (AKKUWERKZEUG_OHNE_QT=1 oder ohne PySide6) nur Platzhalter, die Berechnungen
# arbeiten trotzdem (z. B. für /api/v1/erinnerungen im Dienst). / headless: placeholders; calculations still work.
import os as _os
if _os.environ.get("AKKUWERKZEUG_OHNE_QT") == "1":
   from .qtersatz import QtCore, QtWidgets, QtGui
else:
   try:
      from PySide6 import QtCore, QtWidgets, QtGui
   except ImportError:
      from .qtersatz import QtCore, QtWidgets, QtGui

NAME = "pyalc7t"
STD_KAP = 70          # % der Nennkapazität / % of nominal capacity
STD_RI = 50           # % Anstieg des Innenwiderstands gegen den ersten Meßwert / % rise vs. first value
# Richtwerte Lebensdauer in Jahren je Chemie-Gruppe (Kalenderalterung, auch ungenutzt)
# typical life in years per chemistry group (calendar ageing, also when unused)
STD_ALTER = {"nimh": 6, "nicd": 8, "li": 5, "blei": 5}
# Mac-App 0.9.3.1: Katalogschlüssel der Gruppennamen / catalogue keys of the group names
GRUPPENNAME = {"nimh": "c_lebenslauf.gruppe_nimh", "nicd": "c_lebenslauf.gruppe_nicd", "li": "c_lebenslauf.gruppe_li",
               "blei": "c_lebenslauf.gruppe_blei"}


# --------------------------------------------------------------------------- Einstellungen
def _cfg(k, d):
   """Wert aus ALCCONFIG, bei jedem Fehler die Vorgabe. / value from ALCCONFIG, the default on any error."""
   from .alcconfig import ALCCONFIG
   try:
      return ALCCONFIG.get(NAME, k, d)
   except _AlcConfigError:
      return d


def einstellungen():
   """Liefert die Ausmusterungs-Einstellungen: dict(an, kap, ri, alter={gruppe: Jahre}).
      Returns the retirement settings: dict(an, kap, ri, alter={group: years})."""
   def zahl(k, d):
      """Ganzzahl aus der Einstellung, sonst die Vorgabe. / integer from the setting, else the default."""
      try:
         return int(_cfg(k, d))
      except (TypeError, ValueError):
         return d
   return dict(an=bool(_cfg("ausmuster_vorschlag", True)), kap=zahl("ausmuster_kap", STD_KAP),
               ri=zahl("ausmuster_ri", STD_RI),
               alter={g: zahl("ausmuster_alter_" + g, j) for g, j in STD_ALTER.items()})


def einstellungen_setzen(an=None, kap=None, ri=None, alter=None):
   """Speichert die übergebenen Einstellungen (None = unverändert). / stores the given settings (None = unchanged)."""
   from .alcconfig import ALCCONFIG
   if an is not None:
      ALCCONFIG.put(NAME, "ausmuster_vorschlag", bool(an))
   if kap is not None:
      ALCCONFIG.put(NAME, "ausmuster_kap", int(kap))
   if ri is not None:
      ALCCONFIG.put(NAME, "ausmuster_ri", int(ri))
   for g, j in (alter or {}).items():
      ALCCONFIG.put(NAME, "ausmuster_alter_" + g, int(j))
   try:
      ALCCONFIG.save()
   except (_AlcConfigError, AttributeError):
      _plog.debug("einstellungen_setzen", exc_info=True)


# --------------------------------------------------------------------------- Berechnung
def gruppe(a):
   """Chemie-Gruppe des Akkus: nimh | nicd | li | blei (LSD zählt als NiMH).
      Chemistry group of the battery: nimh | nicd | li | blei (LSD counts as NiMH)."""
   from .erinnerung import familie, LITHIUM
   f = familie(a)
   if f in LITHIUM:
      return "li"
   return {"lsd": "nimh"}.get(f, f)


def _datum(s):
   """Datumstext (mit oder ohne Uhrzeit) → datetime, sonst None. / date text (with or without time) → datetime,
   else None."""
   for f in ("%Y-%m-%d", "%Y-%m-%d %H:%M"):
      try:
         return datetime.datetime.strptime((s or "").strip(), f)
      except ValueError:
         pass
   return None


def alter_jahre(a, jetzt=None):
   """Alter in Jahren ab Kaufdatum bzw. akkus.datum, sonst None. / age in years from the purchase date or the
   entry date, else None."""
   d = _datum(a["kaufdatum"] if "kaufdatum" in a.keys() else "") or _datum(a["datum"])
   if d is None:
      return None
   return ((jetzt or datetime.datetime.now()) - d).days / 365.25


def _widerstaende(nummer):
   """Innenwiderstands-Meßwerte des Akkus aus der Gesundheitsbewertung (leer bei Fehler).
      Internal resistance readings of the battery from the health rating (empty on error)."""
   from . import gesundheit as GES
   try:
      e = GES.kurzbewertung(nummer)[3]
   except Exception:
      _plog.debug("_widerstaende: Kurzbewertung", exc_info=True)
      e = None
   return (e or {}).get("widerstaende") or []


def ri_anstieg(nummer):
   """(erster Wert, aktueller Wert, Anstieg in %) des geschätzten Innenwiderstands oder None.
   Aktuell = Median der letzten bis zu drei Schätzungen ohne die erste.
   (first, current, rise in %) of the estimated internal resistance, or None."""
   w = [x[2] for x in _widerstaende(nummer)]
   if len(w) < 2 or w[0] <= 0:
      return None
   rest = sorted(w[1:][-3:])
   akt = rest[len(rest) // 2]
   return w[0], akt, 100.0 * (akt / w[0] - 1.0)


def vorschlag(nummer, jetzt=None):
   """Ausmusterungs-Vorschlag: None oder Grund-Text (mehrere Gründe mit „; “ verbunden).
   Retirement suggestion: None or reason text."""
   from .akkudb import akku, gemessene_kapazitaet
   # Mac-App 0.9.0: Gründe als Katalog-Bausteine (deutsch unverändert) / reasons as catalogue blocks
   from .texte import KText, Zahl
   a = akku(nummer)
   if a is None or a["ausgemustert"]:
      return None
   st = einstellungen()
   gruende = []
   g, am = gemessene_kapazitaet(nummer)
   if g and a["cnenn"]:
      p = 100.0 * g / a["cnenn"]
      if p < st["kap"]:
         gruende.append(KText("alterung.kapazitaet", prozent=int(round(p)), schwelle=int(st["kap"])))
   r = ri_anstieg(nummer)
   if r and r[2] > st["ri"]:
      gruende.append(KText("alterung.ri_gestiegen", prozent=int(round(r[2])), schwelle=int(st["ri"])))
   # Mac-App 0.9.4: Ri von Hand (Vierleiter) getrennt bewertet – gleicher Ladezustand, eigener Grund
   # 0.9.4: manual Ri (four-wire) rated separately – same state of charge, own reason
   try:
      from . import handeingabe as _H
      rh = _H.ri_anstieg(nummer)
   except Exception:
      _plog.debug("vorschlag: Ri von Hand", exc_info=True)
      rh = None
   if rh and rh[2] > st["ri"]:
      gruende.append(KText("c_hand094.alterung_ri_hand", prozent=int(round(rh[2])), schwelle=int(st["ri"])))
   j = alter_jahre(a, jetzt)
   gr = gruppe(a)
   grenze = st["alter"].get(gr)
   if j is not None and grenze and j > grenze:
      gruende.append(KText("alterung.alter", jahre=Zahl(j, 1), gruppe=KText(GRUPPENNAME[gr]), grenze=int(grenze)))
   return KText.verbinden(gruende, "; ") if gruende else None


def alle_vorschlaege(jetzt=None):
   """[(nummer, bezeichnung, grund)] aller Akkus in Gebrauch mit Vorschlag. / all suggestions."""
   from .akkudb import db, _nr_sort
   with db() as c:
      rows = c.execute("SELECT nummer, bezeichnung FROM akkus WHERE COALESCE(ausgemustert,0)=0 AND COALESCE(gast,0)=0").fetchall()
   erg = []
   for r in sorted(rows, key=lambda r: _nr_sort(r["nummer"])):
      try:
         v = vorschlag(r["nummer"], jetzt)
      except Exception:
         _plog.debug("alle_vorschlaege: Akku fällt still aus den Vorschlägen", exc_info=True)
         v = None
      if v:
         erg.append((r["nummer"], r["bezeichnung"] or "", v))
   return erg


def ausmustern(nummer, grund, jetzt=None):
   """Akku als ausgemustert vermerken (wie „Bearbeiten → ausgemustert“) mit Logbuch-Eintrag; der Akku wird auch
   aus dem Einsatz genommen.
   Mark the battery as retired (like "edit → retired") with a log entry; it is also taken out of service."""
   from .akkudb import db, ereignis
   heute = (jetzt or datetime.datetime.now()).strftime("%Y-%m-%d")
   with db() as c:
      c.execute("UPDATE akkus SET ausgemustert=1, ausgemustert_seit=?, ausgemustert_grund=? WHERE nummer=?",
                (heute, grund or "", nummer))
   try:
      from . import einsatz
      einsatz.entnehmen(nummer)
   except Exception:
      _plog.exception("ausmustern: Ausmustern: Entnahme aus dem Einsatz schlägt still fehl")
   ereignis(nummer, None, "notiz", _T.t("c_lebenslauf.ausgemustert_seit", "de") % (datetime.datetime.strptime(heute, "%Y-%m-%d").strftime("%d.%m.%Y"),
                                                              (": " + grund) if grund else ""))


def _z(x, n=0):
   return ("%.*f" % (n, x)).replace(".", ",")


def html(nummer, jetzt=None, sprache=None):
   """Baustein „Lebenslauf“ für die Akku-Detailansicht und den Bericht. sprache (Mac-App 0.9.1): Vorgabe
   Programmsprache; deutsche Vorlagen bleiben im Code und laufen über die Übersetzungstabelle.
   "life cycle" part for the battery detail view and the report. sprache: default program language; German
   templates stay in the code and go through the translation table."""
   from .akkudb import akku, db
   sp = _T.sprache_pruefen(sprache) if sprache else _T.sprache()
   if sp == "de":
      u, z_, tag = (lambda x: x), _z, (lambda d: d.strftime("%d.%m.%Y"))
   else:
      u = lambda x: _T.uebersetzen(x, sp)                                   # noqa: E731
      z_ = lambda x, n=0: _T.Zahl(x, n).text(sp)                           # noqa: E731
      tag = lambda d: _T.Datum(d).text(sp)                                  # noqa: E731
   a = akku(nummer)
   if a is None:
      return ""
   z = ["<p style='margin:10px 0 2px 0'><b>%s</b></p><table cellspacing=0 cellpadding=2>" % _T.t("c_lebenslauf.titel", sp)]

   def zeile(k, v):
      z.append("<tr><td valign=top style='color:gray'>%s</td><td>%s</td></tr>" % (k, v))

   kauf = [x for x in ((tag(_datum(a["kaufdatum"])) if _datum(a["kaufdatum"]) else ""),
                       _T.t("nachtrag091.bei_haendler", sp, haendler=a["haendler"]) if a["haendler"] else "",
                       _T.t("nachtrag091.fuer_preis", sp, preis=z_(a["preis"], 2)) if a["preis"] else "") if x]
   if kauf:
      zeile(_T.t("c_lebenslauf.kauf", sp), " ".join(kauf))
   j = alter_jahre(a, jetzt)
   if j is not None:
      zeile(_T.t("c_lebenslauf.alter", sp), _T.t("nachtrag091.jahre", sp, jahre=z_(j, 1)))
   if a["einsatzort"]:
      zeile(_T.t("c_lebenslauf.einsatzort", sp), a["einsatzort"])
   with db() as c:
      rows = c.execute("SELECT programm, ende, entladen, ergebnis FROM vorgaenge WHERE nummer=? ORDER BY id",
                       (nummer,)).fetchall()
   if rows:
      zyklen = sum(1 for r in rows if (r["entladen"] or 0) >= 0.05 and not (r["ergebnis"] or "").startswith("Abbruch"))
      zeile(_T.t("c_lebenslauf.nutzung", sp), _T.t("c_lebenslauf.nutzung_text", sp) % (
         len(rows), zyklen, (rows[0]["ende"] or "")[:10], (rows[-1]["ende"] or "")[:10]))
      if a["preis"] and zyklen:
         zeile(_T.t("c_lebenslauf.preis_zyklus", sp), "%s €" % z_(a["preis"] / zyklen, 2))
   try:
      from . import gesundheit as GES
      e = GES.kurzbewertung(nummer)[3] or {}
      kap = e.get("kapazitaeten") or []
      if kap and a["cnenn"]:
         t = "%d %%" % round(100 * kap[-1][1] / a["cnenn"])
         if len(kap) >= 2:
            t = _T.t("c_lebenslauf.kapazitaet_text", sp) % (
               round(100 * kap[0][1] / a["cnenn"]), round(100 * kap[-1][1] / a["cnenn"]), kap[0][0][:10], kap[-1][0][:10])
         zeile(_T.t("c_lebenslauf.kapazitaet", sp), t)
   except Exception:
      _plog.debug("html: Abschnitt Kapazität fehlt", exc_info=True)
   r = ri_anstieg(nummer)
   if r:
      zeile(_T.t("c_lebenslauf.innenwiderstand", sp), "%s Ω → %s Ω (%+d %%)" % (z_(r[0], 2), z_(r[1], 2), round(r[2])))
   try:
      from . import energie
      n, k, anz = energie.akku_summe(nummer)
      if anz:
         zeile(_T.t("c_lebenslauf.strom_netz", sp), _T.t("c_lebenslauf.strom_netz_text", sp) % (z_(n / 1000.0, 3), z_(k, 2), anz))
   except Exception:
      _plog.debug("html: Abschnitt Energie fehlt", exc_info=True)
   # Mac-App 3.3: Alterungswarnung und Selbstentladung / ageing warning and self-discharge
   try:
      from . import verlauf as VER
      w = VER.warnung(nummer, sprache=sp)
      if w:
         zeile(_T.t("c_lebenslauf.alterung", sp), "<span style='color:#d22'>%s</span>" % w.replace(_T.t("c_lebenslauf.alterung_praefix", sp), ""))
   except Exception:
      _plog.debug("html: Abschnitt Alterung fehlt", exc_info=True)
   try:
      from . import lsd as LSD
      with db() as c:
         se = c.execute("""SELECT * FROM lsd_pruefung WHERE nummer=? AND phase='fertig' AND pro_monat IS NOT NULL
                           ORDER BY id DESC LIMIT 1""", (nummer,)).fetchone()
      if se is not None:
         zeile(_T.t("c_lebenslauf.selbstentladung", sp), _T.t("c_lebenslauf.selbstentladung_text", sp) % (z_(se["pro_monat"], 1), (se["beendet"] or "")[:10],
                                                                        round(se["tage"] or 0)))
   except Exception:
      _plog.debug("html: Abschnitt Selbstentladung fehlt", exc_info=True)
   z.append("</table>")
   if einstellungen()["an"]:
      v = vorschlag(nummer, jetzt)
      if v:
         # Mac-App 0.9.0: Grund in der Programmsprache; 0.9.1: Sprache des Aufrufers / reason in the caller's language
         z.append("<p style='margin:4px 0 2px 0;color:#d22'><b>%s</b> %s. "
                  "<span style='color:gray'>%s</span></p>" % (_T.t("c_lebenslauf.erwaegen", sp), _T.uebersetzen(v, sp),
                                                              _T.t("c_lebenslauf.bearbeiten_hinweis", sp)))
   return "".join(z)


# --------------------------------------------------------------------------- Dialog
class AusmusterDialog(QtWidgets.QDialog):
   """Einstellungen und Liste der Ausmusterungs-Vorschläge. / settings and list of suggestions."""

   def __init__(self, parent=None):
      """Baut Schwellen-Formular, Vorschlagsliste und Knöpfe; jede Änderung wird sofort gespeichert.
         Builds the threshold form, the suggestion list and the buttons; every change is saved at once."""
      super().__init__(parent)
      self.setWindowTitle(_T.t("c_lebenslauf.vorschlaege_titel"))
      self.resize(860, 520)
      lay = QtWidgets.QVBoxLayout(self)
      st = einstellungen()
      form = QtWidgets.QFormLayout()
      self.an = QtWidgets.QCheckBox(_T.t("c_lebenslauf.vorschlaege_zeigen")); self.an.setChecked(st["an"])
      self.kap = QtWidgets.QSpinBox(); self.kap.setRange(10, 100); self.kap.setSuffix(_T.t("c_hinweise.nenn_suffix"))
      self.kap.setValue(st["kap"])
      self.ri = QtWidgets.QSpinBox(); self.ri.setRange(5, 1000); self.ri.setSuffix(_T.t("c_lebenslauf.ri_suffix"))
      self.ri.setValue(st["ri"])
      form.addRow("", self.an)
      form.addRow(_T.t("c_hinweise.kapazitaet_unter"), self.kap)
      form.addRow(_T.t("c_hinweise.ri_gestiegen"), self.ri)
      self.alter = {}
      w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
      for g, name in GRUPPENNAME.items():
         s = QtWidgets.QSpinBox(); s.setRange(0, 40); s.setSuffix(_T.t("c_lebenslauf.jahre_suffix")); s.setSpecialValueText("–")
         s.setValue(st["alter"][g]); s.setToolTip(_T.t("c_lebenslauf.alter_tip"))
         h.addWidget(QtWidgets.QLabel(_T.t("c_hinweise.familie_zeile", name=_T.t(name)))); h.addWidget(s)
         self.alter[g] = s
      h.addStretch(1)
      form.addRow(_T.t("c_lebenslauf.aelter_als"), w)
      lay.addLayout(form)
      for s in [self.kap, self.ri] + list(self.alter.values()):
         s.valueChanged.connect(self._speichern)
      self.an.toggled.connect(self._speichern)
      self.tab = QtWidgets.QTableWidget(0, 3)
      self.tab.setHorizontalHeaderLabels([_T.t("c_lebenslauf.spalte_akku"), _T.t("c_lebenslauf.spalte_bezeichnung"), _T.t("c_lebenslauf.spalte_grund")])
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.verticalHeader().setVisible(False)
      self.tab.horizontalHeader().setStretchLastSection(True)
      self.tab.doubleClicked.connect(self.oeffnen)
      lay.addWidget(self.tab, 1)
      kn = QtWidgets.QHBoxLayout()
      for t, fn in ((_T.t("c_lebenslauf.oeffnen_knopf"), self.oeffnen), (_T.t("c_lebenslauf.ausmustern_knopf"), self.ausmustern)):
         b = QtWidgets.QPushButton(t); b.clicked.connect(fn); kn.addWidget(b)
      kn.addStretch(1)
      zu = QtWidgets.QPushButton(_T.t("knopf.schliessen")); zu.clicked.connect(self.reject); kn.addWidget(zu)
      lay.addLayout(kn)
      self.laden()

   def _speichern(self, *a):
      """Schwellen speichern und die Liste neu berechnen. / save thresholds and recompute the list."""
      einstellungen_setzen(self.an.isChecked(), self.kap.value(), self.ri.value(),
                           {g: s.value() for g, s in self.alter.items()})
      self.laden()

   def laden(self):
      """Füllt die Tabelle mit allen aktuellen Vorschlägen. / fills the table with all current suggestions."""
      from .akkudb import _NrItem
      daten = alle_vorschlaege()
      self.tab.setSortingEnabled(False)
      self.tab.setRowCount(len(daten))
      for i, (nr, bez, grund) in enumerate(daten):
         self.tab.setItem(i, 0, _NrItem(nr)); self.tab.setItem(i, 1, QtWidgets.QTableWidgetItem(bez))
         # Mac-App 0.9.0: Anzeige in der Programmsprache, der deutsche Grund (fürs Logbuch/DB) in UserRole
         # display in the program language, the German reason (for log/DB) in UserRole
         zeig = _T.uebersetzen(grund)
         it = QtWidgets.QTableWidgetItem(zeig); it.setToolTip(zeig); it.setData(QtCore.Qt.UserRole, str(grund))
         self.tab.setItem(i, 2, it)
      self.tab.setSortingEnabled(True)
      self.tab.resizeColumnsToContents()

   def _gewaehlt(self):
      """(Nummer, deutscher Grund) der gewählten Zeile oder (None, None).
         (number, German reason) of the selected row or (None, None)."""
      r = self.tab.currentRow()
      if r < 0 or not self.tab.selectedItems():
         return None, None
      it = self.tab.item(r, 2)
      return self.tab.item(r, 0).text(), (it.data(QtCore.Qt.UserRole) or it.text())

   def oeffnen(self, *a):
      """Öffnet den gewählten Akku in der Akkuverwaltung, danach wird die Liste neu geladen.
         Opens the selected battery in the battery manager; the list is reloaded afterwards."""
      nr, _ = self._gewaehlt()
      if nr:
         from .akkudb import AkkusDialog
         AkkusDialog(self, auswahl=nr).exec()
         self.laden()

   def ausmustern(self):
      """Gewählten Akku nach Rückfrage ausmustern (Grund = Vorschlagstext).
         Retire the selected battery after confirmation (reason = suggestion text)."""
      nr, grund = self._gewaehlt()
      if not nr:
         return
      if QtWidgets.QMessageBox.question(self, _T.t("c_lebenslauf.ausmustern_titel"), _T.t("c_lebenslauf.ausmustern_frage", nr=nr, grund=grund)
                                        ) != QtWidgets.QMessageBox.Yes:
         return
      ausmustern(nr, grund)
      self.laden()


def einrichten(alc, menu):
   """Legt den Menüpunkt „Ausmusterungs-Vorschläge …“ im Akkus-Menü an. / creates the menu item in the
   batteries menu."""
   a = menu.addAction(_T.t("c_lebenslauf.menue"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.setToolTip(_T.t("c_lebenslauf.menue_tip"))
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("ausmustern", lambda: AusmusterDialog(getattr(alc, "ui", None))))
   alc.lebenslauf_aktion = a
   return a
