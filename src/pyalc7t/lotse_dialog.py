# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Fenster des Ladelotsen – Akku wählen/scannen, zwei große Knöpfe, Vorschläge, Kanalwahl mit
# Begründung, belegt → warten oder nächstbester, Einlegen bestätigen + Spannung prüfen, „Leg los“.
# Mac app 0.7.0: window of the charging pilot – choose/scan a battery, two big buttons, suggestions, channel choice
# with reasons, busy → wait or next best, confirm insertion + check voltage, "go".
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Der Lotse startet NIE von selbst: gestartet wird nur mit „Leg los“. Jeder Schritt läßt sich überstimmen (anderer
# Kanal, andere Ströme, anderes Programm); Abweichungen werden am Akku vermerkt.
# the pilot NEVER starts by itself: only "go" starts. Every step can be overridden; deviations are recorded.
#
from PySide6 import QtCore, QtGui, QtWidgets

from .alccore import *
from . import lotse as L, lotse_quelle as LQ


def _akku(nr):
   """Akku zur (auch alten/umbenannten) Nummer oder None. / the battery for a number (also an old one) or None."""
   from .akkudb import akku, nummer_belegt
   n = nummer_belegt(nr) if nr else None
   return akku(n) if n else None


class LotseDialog(QtWidgets.QDialog):
   """Fenster des Ladelotsen: führt Schritt für Schritt vom Akku zum Start.
   EN: window of the charging pilot: leads step by step from the battery to the start."""

   def __init__(self, alc, parent=None, nummer="", zweck=None):
      """Oberfläche aufbauen; nummer/zweck belegen den ersten Schritt vor. / builds the UI; nummer/zweck prefill it."""
      super().__init__(parent)
      self.setObjectName("lotse")
      self.alc = alc
      self.setWindowTitle(L.NAME)
      self.a = None
      self.erg = None              # Ergebnis von bewerten / result of bewerten
      self.wahl = None             # gewählter Kanal-Eintrag / chosen channel entry
      self.zweck = None
      self.pruef_ok = False
      lay = QtWidgets.QVBoxLayout(self)

      # --- Akku / battery
      zeile = QtWidgets.QHBoxLayout()
      zeile.addWidget(QtWidgets.QLabel("Akku:"))
      self.nummer = QtWidgets.QLineEdit(); self.nummer.setPlaceholderText("Nummer eingeben oder scannen")
      try:
         from .akkudb import akku_vervollstaendiger
         akku_vervollstaendiger(self.nummer)
      except Exception:
         pass
      self.nummer.returnPressed.connect(self.akku_laden)
      zeile.addWidget(self.nummer, 1)
      b = QtWidgets.QPushButton("Übernehmen"); b.clicked.connect(self.akku_laden); zeile.addWidget(b)
      lay.addLayout(zeile)
      self.akkutext = QtWidgets.QLabel(""); self.akkutext.setWordWrap(True)
      lay.addWidget(self.akkutext)

      # --- zwei große Knöpfe / two big buttons
      gross = QtWidgets.QHBoxLayout()
      self.k_voll = QtWidgets.QPushButton("Voll machen")
      self.k_leer = QtWidgets.QPushButton("Leer und voll")
      for k, z in ((self.k_voll, "voll"), (self.k_leer, "leer_voll")):
         k.setMinimumHeight(64)
         f = k.font(); f.setPointSize(f.pointSize() + 6); f.setBold(True); k.setFont(f)
         k.clicked.connect(lambda _=False, zz=z: self.zweck_waehlen(zz))
         gross.addWidget(k)
      lay.addLayout(gross)

      # --- Vorschläge / suggestions
      self.vorschlag_box = QtWidgets.QGroupBox("Vorschläge für diesen Akku")
      self.vorschlag_lay = QtWidgets.QVBoxLayout(self.vorschlag_box)
      lay.addWidget(self.vorschlag_box)

      # --- Kanal / channel
      self.kanal_box = QtWidgets.QGroupBox("Kanal")
      kl = QtWidgets.QGridLayout(self.kanal_box)
      self.kanaltext = QtWidgets.QLabel(""); self.kanaltext.setWordWrap(True)
      self.kanaltext.setTextFormat(QtCore.Qt.RichText)
      kl.addWidget(self.kanaltext, 0, 0, 1, 4)
      self.k_warten = QtWidgets.QPushButton("Warten, mit Meldung wenn frei")
      self.k_warten.clicked.connect(self.warten)
      self.k_naechst = QtWidgets.QPushButton("Nächstbesten nehmen")
      self.k_naechst.clicked.connect(self.naechstbester)
      kl.addWidget(self.k_warten, 1, 0, 1, 2); kl.addWidget(self.k_naechst, 1, 2, 1, 2)
      # Mac-App 0.8.6: bestes Gerät ausgeschaltet → verbinden oder warten, bis verbunden
      # 0.8.6: best device switched off → connect, or wait until connected
      self.k_verbinden = QtWidgets.QPushButton("Jetzt verbinden")
      self.k_verbinden.clicked.connect(self.verbinden)
      self.k_warten_verb = QtWidgets.QPushButton("Warten, mit Meldung wenn verbunden")
      self.k_warten_verb.clicked.connect(self.warten_verbindung)
      kl.addWidget(self.k_verbinden, 4, 0, 1, 2); kl.addWidget(self.k_warten_verb, 4, 2, 1, 2)
      kl.addWidget(QtWidgets.QLabel("Anderer Kanal:"), 2, 0)
      self.andere = QtWidgets.QComboBox(); self.andere.activated.connect(self.anderer_kanal)
      kl.addWidget(self.andere, 2, 1, 1, 3)
      kl.addWidget(QtWidgets.QLabel("Laden (A):"), 3, 0)
      self.ilad = QtWidgets.QDoubleSpinBox(); self.ilad.setDecimals(3); self.ilad.setSingleStep(0.05)
      kl.addWidget(self.ilad, 3, 1)
      kl.addWidget(QtWidgets.QLabel("Entladen (A):"), 3, 2)
      self.ientl = QtWidgets.QDoubleSpinBox(); self.ientl.setDecimals(3); self.ientl.setSingleStep(0.05)
      kl.addWidget(self.ientl, 3, 3)
      for sp in (self.ilad, self.ientl):
         sp.valueChanged.connect(self._ueberstimmt)
      lay.addWidget(self.kanal_box)

      # --- Einlegen / insertion
      self.einleg_box = QtWidgets.QGroupBox("Einlegen")
      el = QtWidgets.QGridLayout(self.einleg_box)
      self.k_liegt = QtWidgets.QPushButton("Liegt im vorgeschlagenen Kanal – Spannung prüfen")
      self.k_liegt.clicked.connect(self.pruefen)
      el.addWidget(self.k_liegt, 0, 0, 1, 2)
      self.pruef_text = QtWidgets.QLabel(""); self.pruef_text.setWordWrap(True)
      el.addWidget(self.pruef_text, 1, 0, 1, 2)
      self.k_los = QtWidgets.QPushButton("Leg los")
      self.k_los.setMinimumHeight(48)
      f = self.k_los.font(); f.setPointSize(f.pointSize() + 4); f.setBold(True); self.k_los.setFont(f)
      self.k_los.clicked.connect(self.leg_los)
      el.addWidget(self.k_los, 2, 0, 1, 2)
      lay.addWidget(self.einleg_box)

      # --- Mac-App 0.8.7: laufende und wartende Pläne mit klarem Zustand („wartet, bis … frei ist“)
      # 0.8.7: running and waiting plans with a clear state ("waiting until … is free")
      self.plan_box = QtWidgets.QGroupBox("Laufende und wartende Pläne")
      pl = QtWidgets.QVBoxLayout(self.plan_box)
      self.planliste = QtWidgets.QListWidget(); self.planliste.setMaximumHeight(130)   # 0.9.2: Platz für „Am Ladegerät“ / room for "at the charger"
      pl.addWidget(self.planliste)
      self.k_plan_weg = QtWidgets.QPushButton("Gewählten Plan beenden …")
      self.k_plan_weg.setToolTip("Beendet nur den Plan; ein laufender Kanal läuft weiter (Stoppen am Gerät bzw. "
                                 "in der Kachel).")
      self.k_plan_weg.clicked.connect(self.plan_beenden)
      pl.addWidget(self.k_plan_weg, 0, QtCore.Qt.AlignLeft)
      lay.addWidget(self.plan_box)

      # --- Meldungen und Einstellungen / notes and settings
      self.meldliste = QtWidgets.QListWidget(); self.meldliste.setMaximumHeight(110)
      lay.addWidget(QtWidgets.QLabel("Letzte Meldungen:"))
      lay.addWidget(self.meldliste)
      ein = QtWidgets.QHBoxLayout()
      e = L.einstellungen()
      self.an = QtWidgets.QCheckBox("%s eingeschaltet" % L.NAME); self.an.setChecked(e["an"])
      self.an.toggled.connect(self._einstellungen_merken)
      ein.addWidget(self.an)
      ein.addWidget(QtWidgets.QLabel("Nach dem Scannen:"))
      self.nach_scan = QtWidgets.QComboBox()
      self.nach_scan.addItem("Vorschläge zeigen", "vorschlaege"); self.nach_scan.addItem("gleich „Voll machen“", "voll")
      self.nach_scan.setCurrentIndex(1 if e["nach_scan"] == "voll" else 0)
      self.nach_scan.currentIndexChanged.connect(self._einstellungen_merken)
      ein.addWidget(self.nach_scan)
      # Mac-App 0.8.6: auch ausgeschaltete eigene Geräte anbieten (ab Werk aus) / also offer own devices that are off
      self.aus = QtWidgets.QCheckBox("auch ausgeschaltete eigene Geräte anbieten")
      self.aus.setChecked(bool(e.get("ausgeschaltete")))
      self.aus.setToolTip("Gemerkte eigene Ladegeräte (Datei → Gemerkte Ladegeräte …) auch vorschlagen, wenn sie "
                          "gerade nicht verbunden sind – mit der Aufforderung, sie einzuschalten und zu verbinden.")
      self.aus.toggled.connect(self._einstellungen_merken)
      ein.addWidget(self.aus); ein.addStretch(1)
      zu = QtWidgets.QPushButton("Schließen"); zu.clicked.connect(self.close); ein.addWidget(zu)
      lay.addLayout(ein)

      self._zeigen_fuer(None)
      self.meldungen_laden()
      self._melde_timer = QtCore.QTimer(self); self._melde_timer.timeout.connect(self.meldungen_laden)
      self._melde_timer.start(3000)
      if nummer:
         self.nummer.setText(str(nummer))
         self.akku_laden()
         if zweck and self.a is not None:
            self.zweck_waehlen(zweck)

   # ------------------------------------------------------------------ Hilfen / helpers
   def _geraete(self):
      return L.aus_app(self.alc)

   def _einstellungen_merken(self):
      """Schalter des Fensters in der Konfiguration speichern. / stores the switches of the window in the config."""
      from .alcconfig import ALCCONFIG
      ALCCONFIG.put("pyalc7t", "lotse_an", bool(self.an.isChecked()))
      ALCCONFIG.put("pyalc7t", "lotse_nach_scan", self.nach_scan.currentData())
      if hasattr(self, "aus"):
         from . import geraetemerker
         geraetemerker.ausgeschaltete_anbieten_setzen(self.aus.isChecked())
      try:
         ALCCONFIG.save()
      except Exception:
         pass

   def meldungen_laden(self):
      """Letzte Lotsenmeldungen (für den Akku) zeigen, Liste nur bei Änderung neu füllen.
      EN: shows the latest pilot messages (for the battery), refills the list only when it changed."""
      nr = self.a["nummer"] if self.a is not None else None
      m = [x for x in L.meldungen(30) if not nr or x.get("akku") in (nr, "")][-8:]
      texte = ["%s  %s" % (x.get("zeit", "")[11:16], x.get("text", "")) for x in m]
      if texte != [self.meldliste.item(i).text() for i in range(self.meldliste.count())]:
         self.meldliste.clear(); self.meldliste.addItems(texte); self.meldliste.scrollToBottom()
      self.plaene_laden()

   def plaene_laden(self):
      """Mac-App 0.8.7: Pläne mit Gerätename · Kanal und Zustand als Satz. / plans with device name and state."""
      if not hasattr(self, "planliste"):
         return
      try:
         L.namen_merken(L.aus_app(self.alc))
      except Exception:
         pass
      pl = L.plaene()
      texte = ["Akku %s · %s · %s" % (p.get("nummer"), L.ZWECKE.get(p.get("zweck"), (p.get("zweck"),))[0],
                                      L.plan_status(p)) for p in pl]
      # Mac-App 0.9.2: Schritte am Ladegerät als eigene, fette Zeile mit Symbol (Text aus dem Katalog)
      # Mac app 0.9.2: steps at the charger as an extra bold line with a symbol (text from the catalogue)
      ag = [L.am_geraet(p) for p in pl]
      texte = [t if g is None else "%s\n%s %s" % (t, L.AM_GERAET_SYMBOL, g["text"]) for t, g in zip(texte, ag)]
      if texte != [self.planliste.item(i).text() for i in range(self.planliste.count())]:
         alt = self.planliste.currentRow()
         self.planliste.clear()
         for t, p, g in zip(texte, pl, ag):
            it = QtWidgets.QListWidgetItem(t); it.setData(QtCore.Qt.UserRole, p.get("nummer"))
            if g is not None:
               from . import texte as TX
               f = it.font(); f.setBold(True); it.setFont(f)
               it.setForeground(QtGui.QColor("#b36b00")); it.setToolTip(TX.t("lotse_geraet.hinweis"))
            self.planliste.addItem(it)
         if 0 <= alt < self.planliste.count():
            self.planliste.setCurrentRow(alt)
      self.plan_box.setTitle("Laufende und wartende Pläne (%d)" % len(pl) if pl else "Laufende und wartende Pläne")
      self.k_plan_weg.setEnabled(bool(pl))

   def plan_beenden(self):
      """Gewählten Plan nach Rückfrage beenden (der Kanal läuft weiter). / ends the selected plan (the channel keeps
      running)."""
      it = self.planliste.currentItem()
      if it is None:
         QtWidgets.QMessageBox.information(self, L.NAME, "Bitte zuerst einen Plan in der Liste wählen."); return
      nr = it.data(QtCore.Qt.UserRole)
      if QtWidgets.QMessageBox.question(self, L.NAME, "Plan für Akku %s beenden?\n\nEin laufender Kanal läuft "
                                        "weiter; stoppen bitte am Gerät bzw. in der Kachel." % nr) != \
            QtWidgets.QMessageBox.Yes:
         return
      L.plan_entfernen(nr)
      L.melden("%s: Akku %s – Vorgang abgebrochen" % (L.NAME, nr), nr)
      self.meldungen_laden()

   def _zeigen_fuer(self, stufe):
      """stufe None: nur Akku; "akku": Knöpfe; "kanal": Kanal + Einlegen. / which parts are enabled."""
      hat_akku = self.a is not None
      self.k_voll.setEnabled(hat_akku); self.k_leer.setEnabled(hat_akku)
      self.vorschlag_box.setVisible(hat_akku)
      self.kanal_box.setVisible(stufe == "kanal")
      self.einleg_box.setVisible(stufe == "kanal" and self.wahl is not None)
      self.k_los.setEnabled(self.pruef_ok)

   # ------------------------------------------------------------------ Schritte / steps
   def akku_laden(self):
      """Schritt 1: Akku aus Nummer oder gescanntem Etikett holen, Vorschläge zurücksetzen.
      EN: step 1: gets the battery from the number or a scanned label, resets the suggestions."""
      from . import etiketten
      text = self.nummer.text().strip()
      nr = etiketten.kennung_parsen(text) or text
      self.a = _akku(nr)
      self.erg = self.wahl = None; self.pruef_ok = False
      while self.vorschlag_lay.count():
         w = self.vorschlag_lay.takeAt(0).widget()
         if w is not None:
            w.deleteLater()
      if self.a is None:
         self.akkutext.setText("Akku „%s“ ist nicht erfaßt." % nr if nr else "")
         self._zeigen_fuer(None); return
      if self.a["vorlage_id"] is None or self.a["vname"] is None:
         self.akkutext.setText("Akku %s hat keinen Akkutyp – bitte zuerst in der Akku-Liste zuordnen." % self.a["nummer"])
         self.a = None; self._zeigen_fuer(None); return
      gast = " (Gastakku)" if str(self.a["nummer"]).startswith("G-") else ""
      self.akkutext.setText("<b>Akku %s</b>%s: %s – %d Zelle(n) %s, %s Ah" % (
         self.a["nummer"], gast, self.a["vname"], self.a["zellen"] or 0, dict_akku_typ.get(self.a["akkutyp"], "?"),
         L._z(self.a["cnenn"] or 0, 3)))
      self.akkutext.setTextFormat(QtCore.Qt.RichText)
      o = L.offener_schritt(self.a["nummer"])
      if o:
         b = QtWidgets.QPushButton("Nächster Schritt: %s" % L.ZWECKE.get(o[0], (o[0],))[0])
         b.clicked.connect(lambda _=False, zz=o[0]: self.zweck_waehlen(zz))
         self.vorschlag_lay.addWidget(b)
      for v in L.vorschlaege(self.a):
         b = QtWidgets.QPushButton("%s – %s" % (v["name"], v["grund"]))
         b.setStyleSheet("text-align:left; padding:4px 8px")
         b.clicked.connect(lambda _=False, zz=v["zweck"]: self.zweck_waehlen(zz))
         self.vorschlag_lay.addWidget(b)
      self._zeigen_fuer("akku")
      self.meldungen_laden()

   def zweck_waehlen(self, zweck):
      """Schritt 2: Zweck wählen (z. B. leer→voll mit Rückfrage) und besten Kanal suchen.
      EN: step 2: chooses the purpose (e.g. empty→full with a question) and searches the best channel."""
      if self.a is None:
         return
      if zweck == "leer_voll":
         text, frage = L.leer_voll_hinweis(self.a)
         if frage and QtWidgets.QMessageBox.question(self, L.NAME, text) != QtWidgets.QMessageBox.Yes:
            return
      self.zweck = zweck
      o = L.offener_schritt(self.a["nummer"])
      schritt = o[1] if o and o[0] == zweck else 0
      self.erg = L.bewerten(self.a, zweck, self._geraete(), schritt)
      self.wahl = self.erg["vorschlag"]
      self.andere.clear()
      for x in self.erg["alle"]:
         self.andere.addItem("%s – %s%s" % (x["titel"], x["programm_name"],
                                           (", belegt (frei in %s)" % L.dauer_text(x["restzeit_s"])
                                            if x.get("restzeit_s") else ", belegt") if x["belegt"] else ""), x)
      self._kanal_zeigen()

   def _kanal_zeigen(self):
      """Gewählten Kanal mit Begründung zeigen; Hinweis, wenn ein besserer belegt oder nicht verbunden ist.
      EN: shows the chosen channel with reasons; a hint if a better one is busy or not connected."""
      e, w = self.erg, self.wahl
      zn = L.ZWECKE.get(self.zweck, (self.zweck,))[0]
      teile = []
      nv = e.get("nicht_verbunden_besser")
      if nv is not None:
         teile.append("<span style='color:#c60'>Am besten wäre <b>%s</b> (%s, etwa %s), aber das Gerät ist nicht "
                      "verbunden. <b>%s</b></span>" % (nv["titel"], nv["programm_name"], L.dauer_text(nv["dauer_s"]),
                                                     nv["aufforderung"]))
      if e["belegt_besser"] is not None:
         b = e["belegt_besser"]
         teile.append("Am besten wäre <b>%s</b>, aber belegt%s." % (
            b["titel"], (" – frei in etwa %s" % L.dauer_text(b["restzeit_s"])) if b.get("restzeit_s") else ""))
      if w is None and nv is not None:
         teile.append("Zur Zeit ist kein verbundener Kanal passend frei.")
      elif w is None:
         teile.append("Zur Zeit ist kein passender Kanal frei." if e["alle"] else
                      "Kein Kanal paßt: " + "; ".join("%s: %s" % (u["titel"], u["grund"]) for u in e["ungeeignet"][:6]))
      else:
         teile.append("<b>%s:</b> %s mit %s (Laden %s A, Entladen %s A, etwa %s)." % (
            zn, w["titel"], w["programm_name"], L._z(w["ilad"], 3), L._z(w["ientl"], 3), L.dauer_text(w["dauer_s"])))
         if w.get("gruende_schlechter"):
            teile.append("Schlechter als der beste: " + ", ".join(w["gruende_schlechter"]))
         if w.get("hinweise"):
            teile.append("Hinweis: " + "; ".join(w["hinweise"]))
      self.kanaltext.setText("<br>".join(teile))
      self.k_warten.setVisible(e["belegt_besser"] is not None)
      self.k_naechst.setVisible((e["belegt_besser"] is not None or nv is not None) and w is not None)
      self.k_verbinden.setVisible(nv is not None)
      self.k_warten_verb.setVisible(nv is not None)
      if w is not None:
         for sp, wert in ((self.ilad, w["ilad"]), (self.ientl, w["ientl"])):
            sp.blockSignals(True); sp.setRange(0.0, max(wert, 0.001) * 4); sp.setValue(wert); sp.blockSignals(False)
         self.k_liegt.setText("Liegt in %s – Spannung prüfen" % w["titel"])
      self.pruef_ok = False; self.pruef_text.setText("")
      self._zeigen_fuer("kanal")

   def warten(self):
      b = self.erg["belegt_besser"]
      # Mac-App 0.8.7: kein zweiter offener Plan für denselben Akku / no second open plan for the same battery
      self.k_warten.setEnabled(False)
      try:
         L.warten_anlegen(self.a["nummer"], self.zweck, b["gid"], b["kanal"])
      except L.PlanVorhanden as x:
         QtWidgets.QMessageBox.information(self, L.NAME, x.text); return
      finally:
         self.k_warten.setEnabled(True)
      self.meldungen_laden()
      QtWidgets.QMessageBox.information(self, L.NAME, "Sobald %s frei ist, kommt eine Meldung." % b["titel"])

   def naechstbester(self):
      """Den nächstbesten freien Kanal nehmen statt zu warten. / takes the next best free channel instead of waiting."""
      self.wahl = self.erg["vorschlag"]
      self.erg = dict(self.erg, belegt_besser=None, nicht_verbunden_besser=None)
      self._kanal_zeigen()

   def _geraet_von(self, gid):
      return next((g for g in getattr(self.alc, "geraete", []) or [] if "g%d" % int(g.nr) == gid), None)

   def verbinden(self):
      """Mac-App 0.8.6: das ausgeschaltete Gerät neu verbinden (nach dem Einschalten), dann neu bewerten.
      0.8.6: reconnect the switched-off device (after switching it on), then rate again."""
      nv = (self.erg or {}).get("nicht_verbunden_besser")
      g = self._geraet_von(nv["gid"]) if nv else None
      if g is None:
         return
      try:
         g.do_Reconnect()
      except Exception as x:
         QtWidgets.QMessageBox.warning(self, L.NAME, "Verbinden nicht möglich: %s" % x); return
      QtCore.QTimer.singleShot(2500, lambda: self.zweck_waehlen(self.zweck) if self.zweck else None)

   def warten_verbindung(self):
      """Plan „warten, bis das bessere Gerät verbunden ist“ anlegen. / creates a plan that waits for the better device."""
      nv = (self.erg or {}).get("nicht_verbunden_besser")
      if nv is None:
         return
      try:
         L.warten_anlegen(self.a["nummer"], self.zweck, nv["gid"], nv["kanal"], True, nv.get("geraet_name") or "")
      except L.PlanVorhanden as x:
         QtWidgets.QMessageBox.information(self, L.NAME, x.text); return
      self.meldungen_laden()
      QtWidgets.QMessageBox.information(self, L.NAME, "Sobald %s verbunden ist, kommt eine Meldung."
                                        % (nv.get("geraet_name") or nv["titel"]))

   def anderer_kanal(self, i):
      """Vorschlag überstimmen: anderen (freien) Kanal aus der Liste nehmen. / overrides with another free channel."""
      x = self.andere.itemData(i)
      if x is None:
         return
      if x["belegt"]:
         QtWidgets.QMessageBox.information(self, L.NAME, "%s ist belegt." % x["titel"]); return
      self.wahl = x
      self.erg = dict(self.erg, belegt_besser=None, nicht_verbunden_besser=None)
      self._kanal_zeigen()

   def _ueberstimmt(self):
      self.pruef_ok = False; self.k_los.setEnabled(False)
      self.pruef_text.setText("Ströme geändert – bitte erneut prüfen.")

   def pruefen(self):
      """Einlegen bestätigt: Kanal + Werte neu prüfen (Startprüfung), Spannung lesen.
      EN: insertion confirmed: checks the channel and values again (start check), reads the voltage."""
      w = self.wahl
      geraete = self._geraete()
      x, fehler, abw = LQ.plan_pruefen(self.a["nummer"], self.zweck, w["gid"], w["kanal"], geraete,
                                       self.ilad.value(), self.ientl.value())
      if x is None:
         self.pruef_ok = False; self.pruef_text.setText("Nicht möglich: %s" % fehler); self._zeigen_fuer("kanal"); return
      u = LQ.spannung_von(geraete, w["gid"], w["kanal"])
      ok, stufe, text = L.spannung_pruefen(self.a, u)
      self._abw = abw
      self._u = u
      if abw:
         text += "  Abweichend vom Vorschlag: " + ", ".join("%s %s" % kv for kv in abw.items())
      if x["ilad"] < self.ilad.value() - 0.0005 or x["ientl"] < self.ientl.value() - 0.0005:
         text += "  Ströme auf die Kanalgrenze begrenzt (Laden %s A, Entladen %s A)." % (L._z(x["ilad"], 3),
                                                                                     L._z(x["ientl"], 3))
      self._x = x
      self.pruef_ok = bool(ok)
      self.pruef_text.setText(("✔ " if stufe == "ok" else "⚠ " if stufe == "warnung" else "✖ ") + text)
      self._zeigen_fuer("kanal")

   def leg_los(self):
      """„Leg los“: nur nach bestandener Prüfung starten – der einzige Weg, auf dem der Lotse etwas startet.
      EN: "go": starts only after a passed check – the only way the pilot ever starts anything."""
      if not self.pruef_ok:
         return
      x = self._x
      geraete = self._geraete()
      g = next(gg for gg in geraete if gg.gid == x["gid"])
      k = g.kanaele[int(x["kanal"])]
      a = self.a
      nr, zweck, abw, u = a["nummer"], self.zweck, dict(self._abw), self._u
      ri = LQ.ri_von(geraete, x["gid"], x["kanal"])
      self.k_los.setEnabled(False); self.pruef_ok = False
      self.pruef_text.setText("Wird programmiert und gestartet …")

      def fertig(ok, text):
         # DE: Rückmeldung des Starts; bei Erfolg Plan anlegen. Das Fenster kann schon zu sein (RuntimeError).
         # EN: result of the start; on success create the plan. The window may already be closed (RuntimeError).
         L.melden("%s: %s" % (L.NAME, text), nr)
         if ok:
            L.plan_anlegen(nr, zweck, x["gid"], x["kanal"], "", abw, u_start=u, ri_mohm=ri)
         try:
            self.pruef_text.setText(text)
            self.meldungen_laden()
         except RuntimeError:
            pass
         # Mac-App 0.7.0: nach dem Start der Erstaufnahme „Etikett drucken?“ (der Akku ist gerade in der Hand)
         # 0.7.0: after starting the first check-in "print label?" (the battery is in hand right now)
         if ok and zweck == "erstaufnahme":
            def _etikett():
               try:
                  from . import etiketten_bauform_dialog
                  etiketten_bauform_dialog.nach_anlegen(self, nr)
               except RuntimeError:
                  pass
            QtCore.QTimer.singleShot(0, _etikett)
      LQ.programmieren_und_starten(k, a, x["programm"], x["ilad"], x["ientl"], fertig)


def oeffnen(alc, nummer="", zweck=None, parent=None):
   """Lotse-Fenster öffnen (nicht modal). / open the pilot window (non-modal)."""
   d = LotseDialog(alc, parent or getattr(alc, "ui", None), nummer, zweck)
   d.setAttribute(QtCore.Qt.WA_DeleteOnClose)
   d.show(); d.raise_()
   return d


def nach_scan(alc, nummer, parent=None):
   """Nach dem Scannen: Lotse öffnen, je nach Einstellung mit „Voll machen“ vorgewählt. Liefert True, wenn der
   Lotse übernommen hat. / after scanning: open the pilot (with "full" preselected if so set)."""
   e = L.einstellungen()
   if not e["an"]:
      return False
   oeffnen(alc, nummer, "voll" if e["nach_scan"] == "voll" else None, parent)
   return True


def einrichten(alc, menu):
   """Menüpunkt „Akkus → Ladelotse …“ mit Tastenkürzel. / adds the menu item with a shortcut."""
   a = menu.addAction("%s …" % L.NAME)
   a.setShortcut(QtGui.QKeySequence("Ctrl+Shift+L"))
   a.setMenuRole(QtGui.QAction.NoRole)
   a.triggered.connect(lambda: oeffnen(alc))
