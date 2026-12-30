# -*- coding: utf-8 -*-
# Mac-App 0.8.0: Fenster „Auswertung“ – Läufe übereinanderlegen (Zeit oder Ladung), Zweipunkt-Cursor (Klick = Marke A,
# ⇧-Klick bzw. Rechtsklick = Marke B), Statistik je Lauf mit Grenzwerten, CSV und Bild je Lauf bzw. Diagramm,
# Kapazitätsverlauf mit Trendprognose und Ausreißer-Ausblenden, Darstellungsvorlagen.
# Mac app 0.8.0: window "analysis" – overlay runs, two-point cursor, statistics with limits, CSV/image export,
# capacity trend with forecast and outlier hiding, view presets.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import os

from PySide6 import QtCharts, QtCore, QtGui, QtWidgets

from . import auswertung as AW

FARBEN = ("#1f5fbf", "#d2691e", "#2e8b3d", "#8b1fbf", "#c0392b", "#008b8b", "#b8860b", "#555555")

# Mac-App 0.8.9: neue Texte zentral (später übersetzbar) / new texts in one place (translatable later)
TEXTE = dict(
   berechnet=T.KText("vm093c.ausw_berechnet"),
   berechnet_tip=T.KText("vm093c.ausw_berechnet_tip"),
   rechts=T.KText("c_auswertung_dialog.rechte_achse"),
   keine=T.KText("c_auswertung_dialog.keine"),
   beschneiden=T.KText("vm093c.ausw_beschneiden"),
   beschneiden_tip=T.KText("vm093c.ausw_beschneiden_tip"),
   zuruecksetzen=T.KText("vm093c.ausw_zurueck"),
   titel=T.KText("vm093c.ausw_titel"),
   von=T.KText("c_auswertung_dialog.anfang_abschneiden_bis_minute"),
   bis=T.KText("c_auswertung_dialog.ende_abschneiden_ab_minute"),
   start_aendern=T.KText("vm093c.ausw_start"),
   start=T.KText("c_auswertung_dialog.neue_startzeit"),
   hinweis=T.KText("vm093c.ausw_hinweis"),
   marken=T.KText("vm093c.ausw_marken"),
   dauer=T.KText("vm093c.ausw_lauf"),
   fertig=T.KText("vm093c.ausw_beschnitten"),
   zurueck_fertig=T.KText("vm093c.ausw_wiederhergestellt"),
   fehler=T.KText("vm093c.ausw_nicht_moeglich"),
   ri=T.KText("vm093c.ausw_ri"),
   ri_wert=T.KText("vm093c.ausw_ri_wert"),
   p_max=T.KText("vm093c.ausw_leistung"),
   p_max_wert=T.KText("vm093c.ausw_hoechstens"),
)


def _tr(text):
   """Mac-App 0.9.3 (fünfter Windows-Test): Text in die Programmsprache (Katalog, eingesetzte Werte mit).
   0.9.3 (fifth Windows test): text into the program language (catalogue, filled-in values too)."""
   from . import texte as _T
   return _T.uebersetzen(text)


def _zahl(x, n=2):
   """Mac-App 0.9.3: Zahl mit dem Dezimalzeichen der Programmsprache (Deutsch Komma, sonst Punkt).
   0.9.3: number with the decimal mark of the program language (German comma, otherwise point)."""
   from . import texte as _T
   return AW.zahl_de(x, n) if _T.sprache() == "de" else AW.zahl(x, n)



def dateiname_sprache(name, sprache=None):
   """Mac-App 0.9.3: deutschen Meßdateinamen („2026-12-27 23-45 Laden Kanal 1“, „… Gerät 1 Kanal 2“, „0_kanal1“)
   für einen Vorschlag in die Programmsprache bringen; Datum, Nummern und Unbekanntes bleiben.
   brings a German measurement file name into the program language for a suggestion; dates, numbers and anything
   unknown stay."""
   import re
   from . import texte as T, api_texte as AT
   s = T.sprache_pruefen(sprache) if sprache else T.sprache()
   if s == "de":
      return name
   wort = {"Kanal": T.t("dateiname.kanal", s), "kanal": T.t("dateiname.kanal", s).lower(),
           "Gerät": T.t("dateiname.geraet", s), "Logger": T.kennung("Logger")}
   name = re.sub(r"(?<![A-Za-zÄÖÜäöüß])(Kanal|kanal|Gerät)(\s?)(\d+)", lambda m: wort[m.group(1)] + m.group(2) + m.group(3), name)
   for de in sorted(AT.PROGRAMME_EN, key=len, reverse=True):
      for form in {de, de.replace("/", "-")}:
         en = AT.PROGRAMME_EN[de] if s == "en" else T.uebersetzen(de, s)
         name = re.sub(r"(?<![\w-])%s(?![\w-])" % re.escape(form), en.replace("/", "-"), name)
   return name

class Diagramm(QtCharts.QChartView):
   """Diagramm mit zwei Marken: Klick setzt A, ⇧-Klick oder Rechtsklick setzt B. / chart with two markers."""
   marke = QtCore.Signal(str, float)

   def __init__(self, parent=None):
      """Leeres Diagramm mit Kantenglättung anlegen. / Create an empty antialiased chart."""
      self.chart_ = QtCharts.QChart()
      super().__init__(self.chart_, parent)
      self.setRenderHint(QtGui.QPainter.Antialiasing)
      self.setMinimumHeight(280)

   def mousePressEvent(self, ev):
      """Klickposition in X-Wert umrechnen und als Marke A oder B melden.
      Convert the click position to an X value and emit it as marker A or B."""
      try:
         p = self.chart_.mapToValue(self.chart_.mapFromScene(self.mapToScene(ev.position().toPoint())))
      except Exception:
         return super().mousePressEvent(ev)
      b = ev.button() == QtCore.Qt.RightButton or bool(ev.modifiers() & QtCore.Qt.ShiftModifier)
      self.marke.emit("B" if b else "A", float(p.x()))


class AuswertungDialog(QtWidgets.QDialog):
   """Fenster „Auswertung“: Läufe übereinanderlegen, Marken, Statistik, Trend und Vorlagen.
   Window "Auswertung" (analysis): overlay runs, markers, statistics, trend, presets."""
   def __init__(self, parent=None, nummer=None):
      """Bedienelemente und Reiter aufbauen, Läufe des Akkus laden. / Build controls and tabs, load the battery's runs."""
      super().__init__(parent)
      self.setObjectName("auswertung")
      self.setWindowTitle(T.t("c_auswertung_dialog.auswertung"))
      self.resize(1100, 760)
      self.laeufe = {}           # pfad → Lauf
      self.marken = {"A": None, "B": None}
      lay = QtWidgets.QVBoxLayout(self)
      oben = QtWidgets.QHBoxLayout()
      oben.addWidget(QtWidgets.QLabel(T.t("c_auswertung_dialog.akku")))
      self.nummer = QtWidgets.QLineEdit(nummer or ""); self.nummer.setMaximumWidth(120)
      self.nummer.returnPressed.connect(self.liste_laden)
      try:
         from .akkudb import akku_vervollstaendiger
         akku_vervollstaendiger(self.nummer)
      except Exception:
         _plog.debug("AuswertungDialog.__init__: Akkudaten ergänzen optional (schreibt ggf. in die", exc_info=True)
      oben.addWidget(self.nummer)
      self.gleiche = QtWidgets.QCheckBox(T.t("c_auswertung_dialog.auch_gleiche_akkus_akkutyp"))
      self.gleiche.toggled.connect(self.liste_laden)
      oben.addWidget(self.gleiche)
      b = QtWidgets.QPushButton(T.t("c_auswertung_dialog.datei_hinzufuegen")); b.clicked.connect(self.datei_hinzu); oben.addWidget(b)
      oben.addStretch(1)
      oben.addWidget(QtWidgets.QLabel(T.t("c_auswertung_dialog.vorlage")))
      self.vorlage = QtWidgets.QComboBox(); self.vorlage.setMinimumWidth(160)
      self.vorlage.activated.connect(self.vorlage_anwenden)
      oben.addWidget(self.vorlage)
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      b = QtWidgets.QPushButton(T.t("c_auswertung_dialog.speichern")); b.clicked.connect(lambda *_: self.vorlage_speichern()); oben.addWidget(b)
      b = QtWidgets.QPushButton(T.t("knopf.loeschen")); b.clicked.connect(self.vorlage_loeschen); oben.addWidget(b)
      lay.addLayout(oben)

      self.reiter = QtWidgets.QTabWidget()
      lay.addWidget(self.reiter, 1)
      # --- Reiter Läufe / runs tab
      seite = QtWidgets.QWidget(); sl = QtWidgets.QHBoxLayout(seite)
      links = QtWidgets.QVBoxLayout()
      self.liste = QtWidgets.QListWidget(); self.liste.setMinimumWidth(260)
      self.liste.itemChanged.connect(self.zeichnen)
      self.liste.currentItemChanged.connect(lambda *_: self.statistik_zeigen())
      links.addWidget(QtWidgets.QLabel(T.t("c_auswertung_dialog.laeufe_anhaken_uebereinanderlegen")))
      links.addWidget(self.liste, 1)
      sl.addLayout(links)
      rechts = QtWidgets.QVBoxLayout()
      st = QtWidgets.QHBoxLayout()
      st.addWidget(QtWidgets.QLabel("x-Achse:"))
      self.x = QtWidgets.QComboBox()
      for k, t in AW.X_ARTEN:
         self.x.addItem(t, k)
      st.addWidget(self.x)
      st.addWidget(QtWidgets.QLabel(T.t("c_auswertung_dialog.wert")))
      self.y = QtWidgets.QComboBox()
      for k, t in AW.REIHEN:
         self.y.addItem(t, k)
      st.addWidget(self.y)
      self.je_zelle = QtWidgets.QCheckBox(T.t("c_auswertung_dialog.spannung_je_zelle"))
      st.addWidget(self.je_zelle)
      # Mac-App 0.8.9: berechnete Kurven zuschaltbar, zweite Kurve auf der rechten Achse
      # 0.8.9: computed curves can be switched on, second curve on the right axis
      self.berechnet = QtWidgets.QCheckBox(TEXTE["berechnet"]); self.berechnet.setToolTip(TEXTE["berechnet_tip"])
      st.addWidget(self.berechnet)
      st.addWidget(QtWidgets.QLabel(TEXTE["rechts"]))
      self.rechts = QtWidgets.QComboBox()
      st.addWidget(self.rechts)
      self._reihen_fuellen()
      self.berechnet.toggled.connect(self._berechnet_umschalten)
      for w in (self.x, self.y, self.rechts):
         w.currentIndexChanged.connect(self.zeichnen)
      self.je_zelle.toggled.connect(self.zeichnen)
      st.addStretch(1)
      b = QtWidgets.QPushButton(T.t("c_auswertung_dialog.marken_loeschen")); b.clicked.connect(self.marken_loeschen); st.addWidget(b)
      rechts.addLayout(st)
      self.diagramm = Diagramm()
      self.diagramm.marke.connect(self.marke_setzen)
      rechts.addWidget(self.diagramm, 3)
      self.messung = QtWidgets.QLabel(T.t("c_auswertung_dialog.klick_ins_diagramm_setzt"))
      self.messung.setWordWrap(True); self.messung.setTextFormat(QtCore.Qt.RichText)
      rechts.addWidget(self.messung)
      # Statistik und Grenzwerte / statistics and limits
      gl = QtWidgets.QHBoxLayout()
      gl.addWidget(QtWidgets.QLabel(T.t("c_auswertung_dialog.grenzwerte")))
      self.grenzen = {}
      for k, t, suf, hi in (("u_max", "U max", " V", 100), ("u_min", "U min", " V", 100), ("i_max", "I max", " A", 50),
                            ("t_max", "T max", " °C", 120), ("dauer_max_h", T.KText("c_auswertung_dialog.dauer_max"),
                                                             " h", 500)):
         s = QtWidgets.QDoubleSpinBox(); s.setRange(0, hi); s.setDecimals(2 if k != "t_max" else 1); s.setSuffix(suf)
         s.setSpecialValueText("–"); s.valueChanged.connect(lambda *_: self.statistik_zeigen())
         self.grenzen[k] = s
         gl.addWidget(QtWidgets.QLabel(t)); gl.addWidget(s)
      gl.addStretch(1)
      rechts.addLayout(gl)
      self.stat = QtWidgets.QTextBrowser(); self.stat.setMaximumHeight(150)
      rechts.addWidget(self.stat)
      ex = QtWidgets.QHBoxLayout()
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      b = QtWidgets.QPushButton(T.t("c_auswertung_dialog.lauf_als_csv")); b.clicked.connect(lambda *_: self.csv_sichern()); ex.addWidget(b)
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      b = QtWidgets.QPushButton(T.t("c_auswertung_dialog.diagramm_als_bild")); b.clicked.connect(lambda *_: self.bild_sichern()); ex.addWidget(b)
      ex.addStretch(1)
      # Mac-App 0.8.9: Datensatz beschneiden / trim the data set
      self.knopf_beschneiden = QtWidgets.QPushButton(TEXTE["beschneiden"])
      self.knopf_beschneiden.setToolTip(TEXTE["beschneiden_tip"]); self.knopf_beschneiden.clicked.connect(self.beschneiden)
      ex.addWidget(self.knopf_beschneiden)
      self.knopf_zurueck = QtWidgets.QPushButton(TEXTE["zuruecksetzen"])
      self.knopf_zurueck.clicked.connect(self.zuruecksetzen); self.knopf_zurueck.setEnabled(False)
      ex.addWidget(self.knopf_zurueck)
      rechts.addLayout(ex)
      sl.addLayout(rechts, 1)
      self.reiter.addTab(seite, T.t("c_auswertung_dialog.laeufe"))
      # --- Reiter Trend / trend tab
      ts = QtWidgets.QWidget(); tl = QtWidgets.QVBoxLayout(ts)
      tz = QtWidgets.QHBoxLayout()
      self.ausreisser = QtWidgets.QCheckBox(T.t("c_auswertung_dialog.ausreisser_ausblenden")); self.ausreisser.setChecked(True)
      self.ausreisser.toggled.connect(self.trend_zeigen)
      tz.addWidget(self.ausreisser)
      tz.addWidget(QtWidgets.QLabel(T.t("c_auswertung_dialog.schwelle")))
      self.schwelle = QtWidgets.QDoubleSpinBox(); self.schwelle.setRange(10, 100); self.schwelle.setValue(80)
      self.schwelle.setSuffix(T.t("c_auswertung_dialog.nennkapazitaet")); self.schwelle.valueChanged.connect(self.trend_zeigen)
      tz.addWidget(self.schwelle); tz.addStretch(1)
      b = QtWidgets.QPushButton(T.t("c_auswertung_dialog.als_bild")); b.clicked.connect(lambda: self.bild_sichern(self.trend_ansicht)); tz.addWidget(b)
      tl.addLayout(tz)
      self.trend_ansicht = QtCharts.QChartView(QtCharts.QChart())
      self.trend_ansicht.setRenderHint(QtGui.QPainter.Antialiasing)
      tl.addWidget(self.trend_ansicht, 1)
      self.trend_text = QtWidgets.QLabel(""); self.trend_text.setWordWrap(True)
      tl.addWidget(self.trend_text)
      self.reiter.addTab(ts, T.t("w_ausw.trend_titel"))
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
      bb.rejected.connect(self.reject)
      lay.addWidget(bb)
      self._vorlagen_fuellen()
      self.liste_laden()

   # ------------------------------------------------------------------ Läufe / runs
   def liste_laden(self, *a):
      """Meßdateien des eingegebenen Akkus in die Liste laden. / Load the entered battery's measurement files into the list."""
      nr = self.nummer.text().strip()
      self.liste.blockSignals(True)
      # Dateien von Hand bleiben / manually added files stay
      von_hand = [self.liste.item(i) for i in range(self.liste.count())
                  if self.liste.item(i).data(QtCore.Qt.UserRole + 1)]
      behalten = [(it.text(), it.data(QtCore.Qt.UserRole), it.checkState()) for it in von_hand]
      self.liste.clear()
      if nr:
         try:
            from .akkudb import nummer_belegt
            nr = nummer_belegt(nr) or nr
            for v in reversed(AW.laeufe_fuer(nr, self.gleiche.isChecked())):
               # Mac-App 0.9.3: Programmname und „Akku“ in der Programmsprache / in the program language
               it = QtWidgets.QListWidgetItem("%s · %s%s" % ((v["ende"] or "")[:16], _tr(v["programm"] or ""),
                                                             "" if v["nummer"] == nr else " · " + _tr(T.KText("c_auswertung_dialog.akku_2")) % v["nummer"]))
               it.setData(QtCore.Qt.UserRole, v["messdatei"])
               it.setData(QtCore.Qt.UserRole + 2, v["id"])        # Mac-App 0.8.9: Vorgang / run id
               it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable)
               it.setCheckState(QtCore.Qt.Unchecked)
               self.liste.addItem(it)
         except Exception as e:
            self.messung.setText(T.t("c_auswertung_dialog.laeufe_lesbar") % e)
      for text, pfad, zustand in behalten:
         it = QtWidgets.QListWidgetItem(text); it.setData(QtCore.Qt.UserRole, pfad); it.setData(QtCore.Qt.UserRole + 1, True)
         it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable); it.setCheckState(zustand)
         self.liste.addItem(it)
      if self.liste.count() and not any(self.liste.item(i).checkState() == QtCore.Qt.Checked
                                        for i in range(self.liste.count())):
         self.liste.item(0).setCheckState(QtCore.Qt.Checked)
         self.liste.setCurrentRow(0)
      self.liste.blockSignals(False)
      self.zeichnen()
      self.trend_zeigen()

   def datei_hinzu(self):
      """Meßdateien von Hand auswählen und hinzufügen. / Pick measurement files manually and add them."""
      pfade, _ = QtWidgets.QFileDialog.getOpenFileNames(self, T.t("c_auswertung_dialog.messdateien_waehlen"), os.path.expanduser("~"),
                                                         T.t("c_auswertung_dialog.filter_amw"))
      for p in pfade:
         self.datei_aufnehmen(p)

   def datei_aufnehmen(self, pfad):
      """Eine Datei als angehakten Listeneintrag aufnehmen (UserRole+1 = von Hand).
      Add a file as a checked list entry (UserRole+1 = added manually)."""
      it = QtWidgets.QListWidgetItem(os.path.basename(pfad))
      it.setData(QtCore.Qt.UserRole, pfad); it.setData(QtCore.Qt.UserRole + 1, True)
      it.setFlags(it.flags() | QtCore.Qt.ItemIsUserCheckable); it.setCheckState(QtCore.Qt.Checked)
      self.liste.addItem(it)
      self.liste.setCurrentItem(it)
      # DE: Mac-App 0.9.3 (siebter Windows-Test): addItem mit schon gesetztem Häkchen löst kein itemChanged aus –
      #     ohne dieses Neuzeichnen erschien der neue Lauf erst nach dem Abwählen eines anderen.
      # EN: 0.9.3 (seventh Windows test): addItem with the box already ticked emits no itemChanged – without this
      #     redraw the new run only appeared after unticking another one.
      self.zeichnen()
      return it

   def _lauf(self, pfad):
      """Lauf lesen, zwischengespeichert für jeden Pfad. / Read a run, cached per path."""
      if pfad not in self.laeufe:
         self.laeufe[pfad] = AW.lauf_lesen(pfad)
      return self.laeufe[pfad]

   def gewaehlte(self):
      """Alle angehakten Läufe. / All checked runs."""
      erg = []
      for i in range(self.liste.count()):
         it = self.liste.item(i)
         if it.checkState() == QtCore.Qt.Checked:
            l = self._lauf(it.data(QtCore.Qt.UserRole))
            if l is not None:
               erg.append((it.text(), l))
      return erg

   def aktueller(self):
      """Markierter Lauf, sonst der erste angehakte. / Selected run, else the first checked one."""
      it = self.liste.currentItem()
      if it is None:
         g = self.gewaehlte()
         return g[0][1] if g else None
      return self._lauf(it.data(QtCore.Qt.UserRole))

   def zeichnen(self, *a):
      """Diagramm der gewählten Läufe neu zeichnen. / Redraw the chart of the selected runs."""
      ch = QtCharts.QChart()
      x, y = self.x.currentData(), self.y.currentData()
      ax = QtCharts.QValueAxis(); ax.setTitleText(dict(AW.X_ARTEN)[x]); ax.setLabelFormat("%.0f")
      ay = QtCharts.QValueAxis(); ay.setTitleText(dict(AW.ALLE_REIHEN)[y]); ay.setLabelFormat("%.2f")
      ch.addAxis(ax, QtCore.Qt.AlignBottom); ch.addAxis(ay, QtCore.Qt.AlignLeft)
      xs, ys = [], []
      ylast = []         # Mac-App 0.9.1: Spannungen unter Last für die Achse / load voltages for the axis
      for n, (titel, l) in enumerate(self.gewaehlte()):
         werte = AW.reihe(l, x, y, self.je_zelle.isChecked())
         if not werte:
            continue
         if y == "u" and len(werte) == len(l["punkte"]):
            from . import kurvenachse as KA
            maske = KA.lastmaske([q[2] for q in l["punkte"]])
            ylast += [b for (_a, b), ok in zip(werte, maske) if ok]
         s = QtCharts.QLineSeries(); s.setName(titel)
         pen = QtGui.QPen(QtGui.QColor(FARBEN[n % len(FARBEN)])); pen.setWidth(2); s.setPen(pen)
         s.replace([QtCore.QPointF(a, b) for a, b in werte])
         ch.addSeries(s); s.attachAxis(ax); s.attachAxis(ay)
         xs += [a for a, _ in werte]; ys += [b for _, b in werte]
      if xs:
         rand = (max(ys) - min(ys)) * 0.05 or 0.1
         # Mac-App 0.9.3 (sechster Windows-Test): runde Teilung, keine doppelten Beschriftungen bei kurzen Läufen
         # 0.9.3 (sixth Windows test): nice division, no duplicate labels for short runs
         from .diagramm import x_achse_setzen
         x_achse_setzen(ax, min(xs), max(max(xs), min(xs) + 1)); ay.setRange(min(ys) - rand, max(ys) + rand)
         if ylast:
            # Mac-App 0.9.1: Spannungsachse ohne Leerlauf-/Abklemmspitzen / voltage axis without no-load spikes
            from . import kurvenachse as KA
            lo, hi = KA.bereich(ylast)
            ys = [lo, hi]; rand = 0.0
            ay.setRange(lo, hi)
         for k, farbe in (("A", "#c0392b"), ("B", "#2b5d8a")):
            if self.marken[k] is not None:
               m = QtCharts.QLineSeries(); m.setName(T.t("c_auswertung_dialog.marke") % k)
               pen = QtGui.QPen(QtGui.QColor(farbe)); pen.setWidth(1); pen.setStyle(QtCore.Qt.DashLine); m.setPen(pen)
               m.append(self.marken[k], min(ys) - rand); m.append(self.marken[k], max(ys) + rand)
               ch.addSeries(m); m.attachAxis(ax); m.attachAxis(ay)
      # Mac-App 0.8.9: zweite Kurve (gestrichelt) auf der rechten Achse / second curve (dashed) on the right axis
      y2 = self.rechts.currentData() or ""
      if y2 and xs:
         ay2 = QtCharts.QValueAxis(); ay2.setTitleText(dict(AW.ALLE_REIHEN)[y2]); ay2.setLabelFormat("%.2f")
         ch.addAxis(ay2, QtCore.Qt.AlignRight)
         ys2 = []
         for n, (titel, l) in enumerate(self.gewaehlte()):
            werte = AW.reihe(l, x, y2, self.je_zelle.isChecked())
            if not werte:
               continue
            s = QtCharts.QLineSeries(); s.setName("%s – %s" % (titel, dict(AW.ALLE_REIHEN)[y2]))
            pen = QtGui.QPen(QtGui.QColor(FARBEN[n % len(FARBEN)])); pen.setWidth(1); pen.setStyle(QtCore.Qt.DashLine)
            s.setPen(pen)
            s.replace([QtCore.QPointF(a, b) for a, b in werte])
            ch.addSeries(s); s.attachAxis(ax); s.attachAxis(ay2)
            ys2 += [b for _, b in werte]
         if ys2:
            rand2 = (max(ys2) - min(ys2)) * 0.05 or 0.1
            ay2.setRange(min(ys2) - rand2, max(ys2) + rand2)
      ch.legend().setVisible(True); ch.legend().setAlignment(QtCore.Qt.AlignBottom)
      self.diagramm.chart_ = ch
      self.diagramm.setChart(ch)
      self.messung_zeigen()
      self.statistik_zeigen()

   def marke_setzen(self, welche, x):
      self.marken[welche] = x
      self.zeichnen()

   def marken_loeschen(self):
      self.marken = {"A": None, "B": None}
      self.zeichnen()

   def messung_zeigen(self):
      """Meßwerte zwischen Marke A und B anzeigen. / Show measurements between markers A and B."""
      l = self.aktueller()
      a, b = self.marken["A"], self.marken["B"]
      if l is None or a is None or b is None:
         if a is not None or b is not None:
            self.messung.setText(T.t("c_auswertung_dialog.marke_gesetzt") % (
               "A" if a is not None else "B",
               T.t("c_auswertung_dialog.klick_b") if a is not None else T.t("c_auswertung_dialog.klick_a")))
         return
      m = AW.zweipunkt(l, a, b, self.x.currentData())
      if not m:
         return
      z = _zahl                                       # Mac-App 0.9.3: Zahlen nach Sprache / per language
      self.messung.setText(_tr(
         T.KText("c_auswertung_dialog.zwischen_ab")) % (os.path.basename(l["pfad"]), z(m["dt_s"] / 60.0, 1), z(m["du"], 3), z(m["u1"], 3),
                                     z(m["u2"], 3), z(m["di"], 3), z(m["dc_mah"], 0), z(m["e_wh"], 3),
                                     z(m["p_mittel_w"], 2)))
      self.letzte_messung = m

   def grenzwerte(self):
      return {k: (s.value() or None) for k, s in self.grenzen.items()}

   def statistik_zeigen(self):
      """Statistik des aktuellen Laufs mit Grenzwerten anzeigen. / Show statistics of the current run with limits."""
      l = self.aktueller()
      if l is None:
         self.stat.setHtml("<p style='color:gray'>%s</p>" % _tr(T.KText("vm093e.aw_kein_lauf"))); return
      s = AW.statistik(l, self.grenzwerte())
      if s is None:
         return
      # DE: Mac-App 0.9.3 (fünfter Windows-Test): Beschriftungen und Werte in der Programmsprache, Zahlen mit deren
      #     Dezimalzeichen (bisher immer deutsch mit Komma).
      # EN: 0.9.3 (fifth Windows test): labels and values in the program language, numbers with its decimal mark
      #     (so far always German with a comma).
      z = _zahl
      zeilen = [(_tr(T.KText("w_ausw.dauer")), "%s h" % z(s["dauer_s"] / 3600.0, 2)), (_tr(T.KText("detail.spannung")), _tr(T.KText("vm093e.aw_spannung")) % (
                   z(s["u_min"], 3), z(s["u_max"], 3), z(s["u_mittel"], 3))),
                (_tr(T.KText("detail.strom")), _tr(T.KText("vm093e.aw_strom")) % (z(s["i_max"], 3), z(s["i_mittel"],
                                                                                                      3))),
                (_tr(T.KText("vm093e.aw_geladen")), "%s / %s mAh" % (z(s["lade_mah"], 0), z(s["entl_mah"], 0))),
                (_tr(T.KText("w_ausw.energie")), "%s Wh" % z(s["e_wh"], 2)),
                (_tr(T.KText("c_auswertung_dialog.temperatur")), (_tr(T.KText("vm093e.aw_temp")) % z(s["t_max"],
                                                                                                     1)) if s["t_max"] is not None else "–")]
      if self.berechnet.isChecked():
         zeilen += [(_tr(TEXTE["p_max"]), _tr(TEXTE["p_max_wert"]) % z(s["p_max_w"], 2)),
                    (_tr(TEXTE["ri"]), (_tr(TEXTE["ri_wert"]) % (z(s["ri_mohm"], 0), s["ri_anzahl"])) if s["ri_mohm"] else "–")]
      h = "<b>%s</b><table cellspacing=0 cellpadding=2>" % os.path.basename(l["pfad"]) + "".join(
         "<tr><td>%s</td><td>%s</td></tr>" % r for r in zeilen) + "</table>"
      if s["verletzungen"]:
         h += "<p style='color:#c0392b'><b>%s</b> %s</p>" % (_tr(T.KText("vm093e.aw_grenzen")),
                                                            "; ".join(_tr(v) for v in s["verletzungen"]))
      self.stat.setHtml(h)
      self.letzte_statistik = s
      self._knoepfe_beschneiden()

   # ------------------------------------------------------------------ Ausgabe / export
   def csv_sichern(self, pfad=None):
      """Aktuellen Lauf als CSV speichern (ohne Pfad mit Dateiwahl). / Save current run as CSV (file dialog if no path)."""
      l = self.aktueller()
      if l is None:
         return None
      if pfad is None:
         from . import plattform
         # Mac-App 0.9.3 (neunter Windows-Test): Name der Meßdatei in der Programmsprache vorschlagen
         # 0.9.3 (ninth Windows test): suggest the measurement file name in the program language
         vorschlag = os.path.join(plattform.dokumente_ordner(),
                                  dateiname_sprache(os.path.splitext(os.path.basename(l["pfad"]))[0]) + ".csv")
         # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ / two buttons
         from .speichern import speichern_unter, oeffnen_falls
         pfad, oeffnen = speichern_unter(self, T.KText("vm093g.dlg_lauf_csv"), vorschlag, "CSV (*.csv)", "csv")
         if not pfad:
            return None
      else:
         oeffnen = False
      with open(pfad, "w", encoding="utf-8") as f:
         f.write(AW.csv_text(l, mit_berechnet=self.berechnet.isChecked()))
      if oeffnen:
         oeffnen_falls(pfad, True)
      return pfad

   def bild_sichern(self, ansicht=None, pfad=None):
      """Diagramm (oder andere Ansicht) als PNG speichern. / Save the chart (or another view) as PNG."""
      ansicht = ansicht if isinstance(ansicht, QtWidgets.QWidget) else self.diagramm
      if pfad is None:
         from . import plattform
         # Mac-App 0.9.3 (achter Windows-Test): vorgeschlagener Dateiname in der Programmsprache
         # 0.9.3 (eighth Windows test): suggested file name in the program language
         from . import texte as _TXT
         vorschlag = os.path.join(plattform.dokumente_ordner(),
                                  _TXT.t("dateiname.auswertung", datum=datetime.date.today().isoformat()))
         # Mac-App 0.8.8: „Speichern“ / „Speichern und öffnen“ / two buttons
         from .speichern import speichern_unter
         pfad, oeffnen = speichern_unter(self, T.KText("vm093g.dlg_diagramm_sichern"), vorschlag,
                                         T.kennung("PNG (*.png);;PDF (*.pdf)"))
         if not pfad:
            return None
         if not pfad.lower().endswith((".png", ".pdf")):
            pfad += ".png"
      else:
         oeffnen = False
      if pfad.lower().endswith(".pdf"):
         w = QtGui.QPdfWriter(pfad)
         w.setPageSize(QtGui.QPageSize(QtGui.QPageSize.A4)); w.setPageOrientation(QtGui.QPageLayout.Landscape)
         w.setCreator("Mathias Akku-Werkzeug")
         p = QtGui.QPainter(w)
         ansicht.render(p)
         p.end()
      else:
         bild = ansicht.grab()
         bild.save(pfad, "PNG")
      if oeffnen:
         from .speichern import oeffnen_falls
         oeffnen_falls(pfad, True)
      return pfad

   # ------------------------------------------------------------------ berechnete Kurven / computed curves
   def _reihen_fuellen(self):
      """Wert- und Rechtsachsen-Auswahl je nach Schalter „berechnete Kurven“. / fill the series choices."""
      reihen = AW.ALLE_REIHEN if self.berechnet.isChecked() else AW.REIHEN
      for box, mit_keine in ((self.y, False), (self.rechts, True)):
         alt = box.currentData()
         box.blockSignals(True)
         box.clear()
         if mit_keine:
            box.addItem(TEXTE["keine"], "")
         for k, t in reihen:
            box.addItem(t, k)
         box.setCurrentIndex(max(0, box.findData(alt)) if alt is not None else 0)
         box.blockSignals(False)

   def _berechnet_umschalten(self, *a):
      self._reihen_fuellen()
      self.zeichnen()

   # ------------------------------------------------------------------ Beschneiden / trimming
   def _aktuelles_item(self):
      """Markierter Listeneintrag, sonst der erste angehakte. / Selected list item, else the first checked one."""
      it = self.liste.currentItem()
      if it is None:
         for i in range(self.liste.count()):
            if self.liste.item(i).checkState() == QtCore.Qt.Checked:
               return self.liste.item(i)
      return it

   def _knoepfe_beschneiden(self):
      """Knöpfe für Beschneiden und Wiederherstellen passend freigeben. / Enable trim/restore buttons as appropriate."""
      from . import beschneiden as BS
      it = self._aktuelles_item()
      pfad = it.data(QtCore.Qt.UserRole) if it is not None else None
      self.knopf_beschneiden.setEnabled(bool(pfad))
      self.knopf_zurueck.setEnabled(bool(pfad) and it.data(QtCore.Qt.UserRole + 2) is not None
                                    and BS.original_von(pfad) is not None)

   def _marken_sekunden(self, l):
      """Marken A/B als Sekunden ab Dateibeginn (bei x = Ladung über den Lauf umgerechnet). / marks as seconds."""
      a, b = self.marken["A"], self.marken["B"]
      if a is None or b is None or l is None:
         return None
      art = self.x.currentData()
      if art == "zeit":
         t1, t2 = a * 60.0, b * 60.0
      else:
         pa, pb = AW._bei(l["punkte"], a, art), AW._bei(l["punkte"], b, art)
         if pa is None or pb is None:
            return None
         t1, t2 = pa[0], pb[0]
      return (min(t1, t2), max(t1, t2))

   def beschneiden(self, *a, werte=None):
      """Dialog „Lauf beschneiden“; werte=(von_s, bis_s, start|None) für Tests ohne Dialog.
      trim dialog; werte for tests without the dialog."""
      from . import beschneiden as BS
      it = self._aktuelles_item()
      if it is None:
         return None
      pfad, vid = it.data(QtCore.Qt.UserRole), it.data(QtCore.Qt.UserRole + 2)
      try:
         v = BS.vorschau(pfad)
      except BS.Fehler as e:
         QtWidgets.QMessageBox.information(self, TEXTE["titel"], TEXTE["fehler"] % e); return None
      if werte is None:
         werte = BeschneidenDialog(self, v, self._marken_sekunden(self._lauf(pfad))).abfragen()
         if werte is None:
            return None
      von_s, bis_s, start = werte
      try:
         if vid is not None:
            erg = BS.vorgang_beschneiden(vid, von_s, bis_s, start)
         else:
            erg = BS.beschneiden(pfad, von_s, bis_s, start)
      except (BS.Fehler, OSError) as e:
         QtWidgets.QMessageBox.information(self, TEXTE["titel"], TEXTE["fehler"] % e); return None
      self.laeufe.pop(pfad, None)
      if vid is not None:
         self.marken = {"A": None, "B": None}
         self.liste_laden()
      else:
         self.datei_aufnehmen(erg["pfad"])
      self.messung.setText(TEXTE["fertig"] % (os.path.basename(erg["pfad"]), erg["punkte"]))
      return erg

   def zuruecksetzen(self, *a):
      """Beschnittenen Lauf durch das Original ersetzen. / Replace a trimmed run with the original."""
      from . import beschneiden as BS
      it = self._aktuelles_item()
      if it is None or it.data(QtCore.Qt.UserRole + 2) is None:
         return None
      try:
         erg = BS.vorgang_zuruecksetzen(it.data(QtCore.Qt.UserRole + 2))
      except BS.Fehler as e:
         QtWidgets.QMessageBox.information(self, TEXTE["titel"], TEXTE["fehler"] % e); return None
      self.laeufe.pop(it.data(QtCore.Qt.UserRole), None)
      self.liste_laden()
      self.messung.setText(TEXTE["zurueck_fertig"] % os.path.basename(erg["pfad"]))
      return erg

   # ------------------------------------------------------------------ Trend / trend
   def trend_zeigen(self, *a):
      """Kapazitätsverlauf mit Trendprognose zeichnen. / Draw capacity history with trend forecast."""
      ch = QtCharts.QChart()
      self.trend_ansicht.setChart(ch)
      nr = self.nummer.text().strip()
      if not nr:
         self.trend_text.setText(T.t("c_auswertung_dialog.oben_akku_eingeben")); return
      try:
         from . import verlauf
         from .akkudb import nummer_belegt
         d = verlauf.daten(nummer_belegt(nr) or nr)
      except Exception as e:
         self.trend_text.setText(T.t("c_auswertung_dialog.verlauf_lesbar") % e); return
      if not d or not d["kap"]:
         self.trend_text.setText(T.t("c_auswertung_dialog.diesen_akku_gibt_keine")); return
      tr = AW.trend(d["kap"], d["cnenn"], self.schwelle.value(), self.ausreisser.isChecked())
      ax = QtCharts.QDateTimeAxis(); ax.setFormat("MM.yyyy"); ax.setTitleText(T.t("c_auswertung_dialog.datum"))
      ay = QtCharts.QValueAxis(); ay.setTitleText(T.t("w_neu.kapazitaet_ah")); ay.setLabelFormat("%.2f")
      ch.addAxis(ax, QtCore.Qt.AlignBottom); ch.addAxis(ay, QtCore.Qt.AlignLeft)
      weg = set(tr["ausreisser"]) if tr else set()
      gut = QtCharts.QScatterSeries(); gut.setName(T.t("c_auswertung_dialog.messungen")); gut.setMarkerSize(9)
      aus = QtCharts.QScatterSeries(); aus.setName(T.t("c_auswertung_dialog.ausreisser")); aus.setMarkerSize(9)
      aus.setColor(QtGui.QColor("#bbbbbb"))
      ms = lambda t: QtCore.QDateTime(t).toMSecsSinceEpoch()
      ys = []
      for k, (t, ah, *_r) in enumerate(d["kap"]):
         (aus if k in weg else gut).append(ms(t), ah)
         ys.append(ah)
      for s in (gut, aus):
         ch.addSeries(s); s.attachAxis(ax); s.attachAxis(ay)
      t0, t1 = d["kap"][0][0], d["kap"][-1][0]
      if tr:
         ende = max(t1, datetime.datetime.now())
         if tr["prognose"] and tr["prognose"] > ende and (tr["prognose"] - t0).days < 365 * 15:
            ende = tr["prognose"]
         li = QtCharts.QLineSeries(); li.setName(T.t("c_auswertung_dialog.trend"))
         li.append(ms(t0), AW.trend_wert(tr, t0)); li.append(ms(ende), AW.trend_wert(tr, ende))
         ch.addSeries(li); li.attachAxis(ax); li.attachAxis(ay)
         ys += [AW.trend_wert(tr, t0), AW.trend_wert(tr, ende)]
         if tr["schwelle_ah"]:
            sw = QtCharts.QLineSeries(); sw.setName(T.t("c_auswertung_dialog.schwelle_reihe"))
            pen = QtGui.QPen(QtGui.QColor("#c0392b")); pen.setStyle(QtCore.Qt.DashLine); sw.setPen(pen)
            sw.append(ms(t0), tr["schwelle_ah"]); sw.append(ms(ende), tr["schwelle_ah"])
            ch.addSeries(sw); sw.attachAxis(ax); sw.attachAxis(ay)
            ys.append(tr["schwelle_ah"])
         t1 = ende
         z = _zahl                                    # Mac-App 0.9.3: Zahlen und Texte nach Sprache / per language
         text = _tr(T.KText("vm093e.aw_trend")) % (
            z(tr["steigung_ah_jahr"], 3), z(tr["r2"], 2), tr["punkte_genutzt"],
            (_tr(T.KText("vm093e.aw_ausreisser")) % len(weg)) if weg else "")
         if tr["prognose"]:
            text += _tr(T.KText("vm093e.aw_schwelle")) % (
               z(tr["schwelle_ah"], 2), tr["prognose"].strftime("%m.%Y"))
         elif tr["steigung_ah_jahr"] >= 0:
            text += _tr(T.KText("vm093e.aw_kein_verlust"))
         self.trend_text.setText(text + " <span style='color:gray'>%s</span>" % _tr(
            T.KText("vm093e.aw_prognose")))
         self.letzter_trend = tr
      else:
         self.trend_text.setText(T.t("c_auswertung_dialog.trendlinie_braucht_mindestens_drei"))
      ax.setRange(QtCore.QDateTime(t0 - datetime.timedelta(days=10)), QtCore.QDateTime(t1 + datetime.timedelta(days=10)))
      if ys:
         rand = (max(ys) - min(ys)) * 0.1 or 0.1
         ay.setRange(max(0.0, min(ys) - rand), max(ys) + rand)

   # ------------------------------------------------------------------ Vorlagen / presets
   def cfg(self):
      """Aktuelle Darstellung als Vorlagen-dict. / Current view settings as a preset dict."""
      return dict(x=self.x.currentData(), reihe=self.y.currentData(), je_zelle=self.je_zelle.isChecked(),
                  ausreisser=self.ausreisser.isChecked(), schwelle=self.schwelle.value(),
                  berechnet=self.berechnet.isChecked(), rechts=self.rechts.currentData() or "")

   def _vorlagen_fuellen(self, wahl=""):
      """Die Vorlagen-Auswahlliste neu füllen. / Refill the preset combo box."""
      self.vorlage.clear()
      self.vorlage.addItem(T.t("c_auswertung_dialog.keine"), "")
      for n in sorted(AW.vorlagen()):
         self.vorlage.addItem(n, n)
      self.vorlage.setCurrentIndex(max(0, self.vorlage.findData(wahl)))

   def vorlage_anwenden(self, *a):
      """Gewählte Vorlage auf die Bedienelemente übertragen. / Apply the chosen preset to the controls."""
      v = AW.vorlagen().get(self.vorlage.currentData() or "")
      if not v:
         return
      self.x.setCurrentIndex(max(0, self.x.findData(v["x"])))
      self.berechnet.setChecked(bool(v.get("berechnet")))
      self.y.setCurrentIndex(max(0, self.y.findData(v["reihe"])))
      self.rechts.setCurrentIndex(max(0, self.rechts.findData(v.get("rechts") or "")))
      self.je_zelle.setChecked(bool(v["je_zelle"]))
      self.ausreisser.setChecked(bool(v["ausreisser"]))
      self.schwelle.setValue(float(v["schwelle"]))
      self.zeichnen()

   def vorlage_speichern(self, name=None):
      """Aktuelle Darstellung als benannte Vorlage speichern. / Save current view as a named preset."""
      if not name:
         name, ok = QtWidgets.QInputDialog.getText(self, T.t("c_auswertung_dialog.vorlage_2"),
                                                   T.t("c_auswertung_dialog.name_darstellungsvorlage"))
         if not ok:
            return
      try:
         AW.vorlage_speichern(name, self.cfg())
      except ValueError as e:
         QtWidgets.QMessageBox.information(self, T.t("c_auswertung_dialog.vorlage_2"), str(e)); return
      self._vorlagen_fuellen(name.strip())

   def vorlage_loeschen(self):
      """Die gewählte Vorlage löschen. / Delete the chosen preset."""
      n = self.vorlage.currentData()
      if n:
         AW.vorlage_loeschen(n)
         self._vorlagen_fuellen()


class BeschneidenDialog(QtWidgets.QDialog):
   """Mac-App 0.8.9: Bereich (Minuten) und Startzeit für das Beschneiden. / range (minutes) and start time."""

   def __init__(self, parent, vorschau, marken=None):
      """Eingabefelder für Bereich und Startzeit aufbauen. / Build input fields for range and start time."""
      super().__init__(parent)
      self.setObjectName("beschneiden")
      self.setWindowTitle(TEXTE["titel"])
      self.v = vorschau
      lay = QtWidgets.QFormLayout(self)
      ende_min = max(vorschau["t_letzter"], 1) / 60.0
      start_txt = vorschau["start"].strftime("%d.%m.%Y %H:%M:%S") if vorschau["start"] else "–"
      lay.addRow(QtWidgets.QLabel(TEXTE["dauer"] % (_zahl(ende_min, 1), vorschau["punkte"], start_txt)))
      self.von = QtWidgets.QDoubleSpinBox(); self.von.setRange(0, ende_min); self.von.setDecimals(2)
      self.von.setSuffix(" min")
      self.bis = QtWidgets.QDoubleSpinBox(); self.bis.setRange(0, ende_min); self.bis.setDecimals(2)
      self.bis.setSuffix(" min"); self.bis.setValue(ende_min)
      lay.addRow(TEXTE["von"], self.von)
      lay.addRow(TEXTE["bis"], self.bis)
      if marken:
         b = QtWidgets.QPushButton(TEXTE["marken"])
         b.clicked.connect(lambda: (self.von.setValue(marken[0] / 60.0), self.bis.setValue(marken[1] / 60.0)))
         lay.addRow("", b)
      self.start_an = QtWidgets.QCheckBox(TEXTE["start_aendern"])
      self.start = QtWidgets.QDateTimeEdit(); self.start.setDisplayFormat("dd.MM.yyyy HH:mm:ss")
      self.start.setCalendarPopup(True); self.start.setEnabled(False)
      self._start_vorschlag()
      self.von.valueChanged.connect(self._start_vorschlag)
      self.start_an.toggled.connect(self.start.setEnabled)
      lay.addRow(self.start_an)
      lay.addRow(TEXTE["start"], self.start)
      h = QtWidgets.QLabel(TEXTE["hinweis"]); h.setWordWrap(True); h.setStyleSheet("color: gray")
      lay.addRow(h)
      bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
      bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
      lay.addRow(bb)

   def _start_vorschlag(self, *a):
      """Neue Startzeit aus dem abgeschnittenen Anfang vorschlagen. / Suggest a new start time from the trimmed beginning."""
      if self.start_an.isChecked():
         return
      s = self.v["start"] or datetime.datetime.now().replace(microsecond=0)
      self.start.setDateTime(QtCore.QDateTime(s + datetime.timedelta(seconds=round(self.von.value() * 60))))

   def werte(self):
      von_s = round(self.von.value() * 60)
      bis_s = round(self.bis.value() * 60)
      if bis_s >= self.v["t_letzter"]:
         bis_s = None                      # bis zum Ende / up to the end
      start = self.start.dateTime().toPython().replace(microsecond=0) if self.start_an.isChecked() else None
      return von_s, bis_s, start

   def abfragen(self):
      return self.werte() if self.exec() == QtWidgets.QDialog.Accepted else None


def oeffnen(parent=None, nummer=None):
   """Fenster „Auswertung“ öffnen oder nach vorn holen. / Open the analysis window or bring it to front."""
   from . import fenster
   try:
      return fenster.zeigen("auswertung", lambda: AuswertungDialog(parent, nummer))
   except Exception:
      return AuswertungDialog(parent, nummer).exec()


def einrichten(alc, menu):
   """Menüpunkt für das Fenster „Auswertung …“ (⌘⇧A) anlegen. / Add the menu item for the analysis window (⌘⇧A)."""
   a = menu.addAction(T.t("c_auswertung_dialog.auswertung_laeufe_statistik_trend"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.setShortcut(QtGui.QKeySequence("Ctrl+Shift+A"))
   a.triggered.connect(lambda: oeffnen(getattr(alc, "ui", None)))
   alc.auswertung_aktion = a
   return a
