# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später):
# Vergleich gleicher Modelle – Rangliste aller eigenen Akkus eines Akkutyps (Kapazität, Innenwiderstand, Alter,
# Zyklen), der schwächste wird markiert; von hier aus geht es zur Zellen-Paarung.
# Comparison of identical models – ranking of all own batteries of one battery type (capacity, internal
# resistance, age, cycles), the weakest is marked; leads on to cell matching.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime

RI_AUFFAELLIG = 1.3        # Ri über 1,3 × Median der Gruppe = auffällig / Ri above 1.3 × group median


def _median(w):
   """Median einer Zahlenliste, None bei leerer Liste. / median of a number list, None for an empty list."""
   w = sorted(w)
   if not w:
      return None
   n = len(w)
   return w[n // 2] if n % 2 else (w[n // 2 - 1] + w[n // 2]) / 2.0


def typen_mit_akkus():
   """[(vorlagen-id, Name, Anzahl Akkus)] – nur Akkutypen mit mindestens einem nicht ausgemusterten Akku.
   [(template id, name, count)] – only battery types with at least one battery that is not retired."""
   from .akkudb import db
   with db() as c:
      return [(r[0], r[1], r[2]) for r in c.execute(
         """SELECT v.id, v.name, COUNT(a.nummer) FROM vorlagen v JOIN akkus a ON a.vorlage_id=v.id
            WHERE COALESCE(a.ausgemustert,0)=0 GROUP BY v.id ORDER BY v.name""")]


def rangliste(vorlage_id, jetzt=None, mit_ausgemusterten=False):
   """Rangliste der Akkus eines Akkutyps: Liste dict(rang, nummer, bezeichnung, kap, kap_prozent, gemessen_am,
   ri_mohm (je Zelle), alter, zyklen, schwaechster, ri_auffaellig, hinweis), beste zuerst.
   Ohne Kapazitätsmessung stehen Akkus am Ende (ohne Rang).
   Ranking of the batteries of one type, best first; batteries without capacity measurement at the end."""
   from .akkudb import db, gemessene_kapazitaet
   from . import gesundheit as GES
   from . import lebenslauf as LL
   with db() as c:
      v = c.execute("SELECT * FROM vorlagen WHERE id=?", (vorlage_id,)).fetchone()
      rows = c.execute("""SELECT a.*, v.cnenn, v.zellen FROM akkus a JOIN vorlagen v ON v.id=a.vorlage_id
                          WHERE a.vorlage_id=? AND COALESCE(a.gast,0)=0 %s""" % ("" if mit_ausgemusterten else "AND COALESCE(a.ausgemustert,0)=0"),
                       (vorlage_id,)).fetchall()
      zyk = {r[0]: r[1] for r in c.execute(
         """SELECT nummer, COUNT(*) FROM vorgaenge WHERE entladen >= 0.05 AND COALESCE(ergebnis,'') NOT LIKE 'Abbruch%'
            GROUP BY nummer""")}
   if v is None:
      return []
   erg = []
   for a in rows:
      kap, am = gemessene_kapazitaet(a["nummer"])
      ri = None
      try:
         e = GES.kurzbewertung(a["nummer"])[3]
         if e and e.get("r_zelle"):
            ri = e["r_zelle"] * 1000.0
      except Exception:
         _plog.debug("rangliste: Innenwiderstand fehlt in der Rangliste", exc_info=True)
      erg.append(dict(nummer=a["nummer"], bezeichnung=a["bezeichnung"] or "", kap=kap,
                      kap_prozent=(100.0 * kap / v["cnenn"]) if (kap and v["cnenn"]) else None,
                      gemessen_am=(am or "")[:10], ri_mohm=ri, alter=LL.alter_jahre(a, jetzt),
                      zyklen=zyk.get(a["nummer"], 0), schwaechster=False, ri_auffaellig=False, hinweis="", rang=None))
   mit = [x for x in erg if x["kap"]]
   ohne = [x for x in erg if not x["kap"]]
   mit.sort(key=lambda x: (-x["kap"], x["ri_mohm"] if x["ri_mohm"] is not None else 1e9))
   for i, x in enumerate(mit, 1):
      x["rang"] = i
   med = _median([x["ri_mohm"] for x in erg if x["ri_mohm"]])
   for x in erg:
      if med and x["ri_mohm"] and x["ri_mohm"] > RI_AUFFAELLIG * med and len([y for y in erg if y["ri_mohm"]]) >= 3:
         x["ri_auffaellig"] = True
         x["hinweis"] = T.KText("c_vergleich.ri_ueber_median") % round(100 * (x["ri_mohm"] / med - 1))
   if len(mit) >= 2:
      mit[-1]["schwaechster"] = True
      mit[-1]["hinweis"] = (T.KText("c_vergleich.schwaechster") % round(100 * mit[-1]["kap"] / mit[0]["kap"])
                            + ("; " + mit[-1]["hinweis"] if mit[-1]["hinweis"] else ""))
   for x in ohne:
      x["hinweis"] = T.KText("c_vergleich.keine_messung")
   return mit + ohne


def _z(x, n=0):
   """Zahl mit n Nachkommastellen im Dezimalzeichen der Programmsprache (Mac-App 0.9.3.1, erster Windows-Test:
   vorher immer mit Komma). / number with n decimals in the decimal sign of the program language."""
   return T.Zahl(x, n).text(T.sprache())


def html(vorlage_id):
   """Rangliste als HTML-Tabelle (für Bericht/Ansicht). / ranking as HTML table."""
   r = rangliste(vorlage_id)
   if not r:
      return T.t("c_vergleich.keine_akkus")
   z = ["<table cellspacing=0 cellpadding=3 border=1 style='border-collapse:collapse'>",
        T.t("c_vergleich.tabellenkopf")]
   for x in r:
      farbe = "#fdd" if x["schwaechster"] else ("#ffe8c0" if x["ri_auffaellig"] else "")
      z.append("<tr%s><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td></tr>" % (
         (T.kennung(" style='background:%s'") % farbe) if farbe else "", x["rang"] or "–",
         x["nummer"] + ((" " + x["bezeichnung"]) if x["bezeichnung"] else ""),
         ("%s Ah (%d %%)" % (_z(x["kap"], 3), round(x["kap_prozent"])) if x["kap_prozent"] is not None
          else ("%s Ah" % _z(x["kap"], 3) if x["kap"] else "–")),
         ("%s mΩ" % _z(x["ri_mohm"])) if x["ri_mohm"] else "–",
         (T.t("c_vergleich.jahre") % _z(x["alter"], 1)) if x["alter"] is not None else "–", x["zyklen"],
         T.uebersetzen(x["hinweis"])))
   z.append("</table>")
   return "".join(z)


def Dialog(parent=None, vorlage_id=None):
   """Fenster „Vergleich gleicher Modelle“ (Qt erst hier importiert). / "compare same models" window (Qt imported here)."""
   from PySide6 import QtCore, QtWidgets, QtGui

   class _D(QtWidgets.QDialog):
      """Rangliste der Akkus eines Typs. / ranking of the batteries of one type."""

      def __init__(self):
         """Typauswahl und Tabelle aufbauen. / builds the type choice and the table."""
         super().__init__(parent)
         self.setWindowTitle(T.t("c_vergleich.titel"))
         self.resize(900, 520)
         lay = QtWidgets.QVBoxLayout(self)
         oben = QtWidgets.QHBoxLayout()
         oben.addWidget(QtWidgets.QLabel(T.t("c_vergleich.akkutyp")))
         self.typ = QtWidgets.QComboBox()
         for vid, name, n in typen_mit_akkus():
            self.typ.addItem(T.t("c_vergleich.typ_eins" if n == 1 else "c_vergleich.typ_mehr", name=name, n=n), vid)
         if vorlage_id is not None:
            self.typ.setCurrentIndex(max(0, self.typ.findData(vorlage_id)))
         self.typ.currentIndexChanged.connect(self.fuellen)
         oben.addWidget(self.typ, 1)
         lay.addLayout(oben)
         self.tab = QtWidgets.QTableWidget(0, 7)
         self.tab.setHorizontalHeaderLabels([T.t("c_vergleich.rang"), T.t("c_vergleich.akku"),
                                             T.t("c_vergleich.kapazitaet"), T.t("c_vergleich.ri_je_zelle"), T.t("detail.alter"), T.t("c_vergleich.zyklen"), T.t("c_vergleich.hinweis")])
         self.tab.verticalHeader().setVisible(False)
         self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
         self.tab.horizontalHeader().setStretchLastSection(True)
         lay.addWidget(self.tab, 1)
         hin = QtWidgets.QLabel(T.t("c_vergleich.erklaerung"))
         hin.setWordWrap(True); hin.setStyleSheet("color: gray"); lay.addWidget(hin)
         kn = QtWidgets.QHBoxLayout()
         b = QtWidgets.QPushButton("Zellen-Paarung …"); b.clicked.connect(self._paarung); kn.addWidget(b)
         kn.addStretch(1)
         zu = QtWidgets.QPushButton(T.t("knopf.schliessen")); zu.clicked.connect(self.accept); kn.addWidget(zu)
         lay.addLayout(kn)
         self.fuellen()

      def fuellen(self, *a):
         """Tabelle mit der Rangliste des gewählten Typs füllen. / fills the table with the ranking of the chosen type."""
         vid = self.typ.currentData()
         daten = rangliste(vid) if vid is not None else []
         self.tab.setRowCount(len(daten))
         for i, x in enumerate(daten):
            werte = [str(x["rang"] or "–"), x["nummer"] + ((" " + x["bezeichnung"]) if x["bezeichnung"] else ""),
                     ("%s Ah (%d %%)" % (_z(x["kap"], 3), round(x["kap_prozent"]))) if x["kap_prozent"] is not None
                     else (("%s Ah" % _z(x["kap"], 3)) if x["kap"] else "–"),
                     ("%s mΩ" % _z(x["ri_mohm"])) if x["ri_mohm"] else "–",
                     (T.t("c_vergleich.jahre") % _z(x["alter"],
                                                    1)) if x["alter"] is not None else "–", str(x["zyklen"]),
                     T.uebersetzen(x["hinweis"])]     # Mac-App 0.9.3.1: Programmsprache / program language
            for j, w in enumerate(werte):
               it = QtWidgets.QTableWidgetItem(w)
               if x["schwaechster"]:
                  it.setBackground(QtGui.QColor("#fdd"))
               elif x["ri_auffaellig"]:
                  it.setBackground(QtGui.QColor("#ffe8c0"))
               self.tab.setItem(i, j, it)
         self.tab.resizeColumnsToContents()

      def _paarung(self):
         from . import paarung
         paarung.PaarungDialog(self).exec()

   return _D()


def einrichten(alc, menu):
   """Menüpunkt anlegen (NoRole, damit macOS ihn nicht verschiebt). / adds the menu entry (NoRole so macOS does not move it)."""
   from PySide6 import QtGui
   a = menu.addAction(T.t("c_vergleich.menue"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: __import__("pyalc7t.fenster", fromlist=["x"]).zeigen("vergleich", lambda: Dialog(alc.ui)))
   return a
