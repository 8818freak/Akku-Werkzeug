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
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
from .alcconfig import AlcConfigError as _AlcConfigError
from PySide6 import QtCore, QtGui, QtWidgets

from .alccore import *
from . import lotse as L, lotse_quelle as LQ
from . import texte as _TX


# DE: Mac-App 0.9.3 (neunter Windows-Test): alle zusammengesetzten Texte des Fensters in der Sprache der Oberfläche –
#     Satzbau aus dem Katalog [lotse_dlg], Bausteine aus lotse.py (Gründe, Prüftexte, Kanalnamen) über die
#     Rückwärtssuche (_TX.uebersetzen), Zahlen mit dem Dezimalzeichen der Sprache. Nutzerdaten (Typname) bleiben.
# EN: 0.9.3 (ninth Windows test): all composed texts of the window in the UI language – sentence structure from the
#     catalogue [lotse_dlg], building blocks from lotse.py via the reverse lookup, numbers with the language's
#     decimal sign. User data (type name) stays as entered.
def _en():
   """True, wenn die Oberfläche nicht deutsch ist. / True if the UI is not German."""
   return _TX.sprache() != "de"


def _t(schluessel, **werte):
   """Katalogtext aus [lotse_dlg] in der Sprache der Oberfläche. / catalogue text from [lotse_dlg] in the UI language."""
   return _TX.t("lotse_dlg." + schluessel, **werte)


def _u(text):
   """Deutschen Baustein (aus lotse.py) übersetzen; leer bleibt leer. / translate a German building block."""
   return _TX.uebersetzen(text) if text else text


def _prog(x):
   """Mac-App 0.9.4: Programm eines Kanaleintrags herstellerneutral mit Bezeichnung am Gerät (programm_anzeige),
   sonst wie bisher. / 0.9.4: program of a channel entry, neutral with the device's name, else as before."""
   if _TX.sprache() != "de" and x.get("programm_anzeige_en"):
      return x["programm_anzeige_en"]
   if _TX.sprache() == "de" and x.get("programm_anzeige"):
      return x["programm_anzeige"]
   return _u(x.get("programm_name"))


def _gross(text):
   """Erster Buchstabe groß (Fachwortliste schreibt z. B. „first check-in“ klein). / first letter upper case."""
   return text[:1].upper() + text[1:] if text else text


def _zahl(x, n=3):
   """Zahl wie lotse._z, im Englischen mit Punkt. / number as lotse._z, with a point in English."""
   t = L._z(x, n)
   return t.replace(",", ".") if _en() else t


def _dauer(sek):
   """Grobe Dauer („ca. 2 h 05 min“) in der Sprache der Oberfläche. / rough duration in the UI language."""
   return _u(L.dauer_text(sek))


def _kanal(x):
   """Gerät · Kanal eines Kanaleintrags in der Sprache der Oberfläche. / device · channel in the UI language."""
   if x is None:
      return ""
   return (x.get("titel_en") or _u(x.get("titel", ""))) if _en() else x.get("titel", "")


def _wert(text):
   """Wert mit Dezimalkomma (z. B. „0,5 A“) im Englischen mit Punkt, Wörter übersetzt. / value in the UI language."""
   import re
   w = _u(text)
   return re.sub(r"(\d),(\d)", r"\1.\2", w) if _en() and isinstance(w, str) else w


def _meldung(parent, text):
   """DE: Nicht-modaler Hinweis mit dem Fenster als Eltern: Wird das Fenster geschlossen, während der Hinweis offen
   ist, verschwindet er mit (kein verschachtelter Ereignisschleifen-Lauf über einem gelöschten Fenster – Absturz
   0xc0000374 im neunten Windows-Test). EN: non-modal note parented to the window: closing the window while the note
   is open removes it too (no nested event loop over a deleted window – crash 0xc0000374 in the ninth Windows test)."""
   box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, L.NAME, text, QtWidgets.QMessageBox.Ok, parent)
   box.setAttribute(QtCore.Qt.WA_DeleteOnClose)
   box.setWindowModality(QtCore.Qt.NonModal)
   box.show()    # nicht open(): das wäre fenstermodal / not open(): that would be window-modal
   return box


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
      # DE: Mac-App 0.9.3.1: Stand für das Nachbewerten im Takt – Kennung der Kanalbelegung, überstimmte Ströme,
      #     laufende Rückfrage/Prüfung/Start, vom Nutzer weggeklickter „besser wäre …“-Hinweis.
      # EN: 0.9.3.1: state for the periodic re-rating – channel occupancy signature, overridden currents, question/
      #     check/start in progress, "better would be …" note dismissed by the user.
      self._kennung = None
      self._stroeme_ueberstimmt = False
      self._beschaeftigt = False
      self._besser_weg = False
      # DE: Mac-App 0.9.3.1 (erster Windows-Test): (Akku, Zweck, Gerät, Kanal) des zuletzt hier erfolgreich
      #     gestarteten Vorgangs – daß dieser Kanal danach belegt ist, ist kein Grund für „inzwischen belegt – neuer
      #     Vorschlag … kein passender Kanal frei“.
      # EN: 0.9.3.1 (first Windows test): (battery, purpose, device, channel) of the run last started successfully
      #     here – that this channel is busy afterwards is no reason for "busy now – new suggestion … none free".
      self._gestartet = None
      lay = QtWidgets.QVBoxLayout(self)

      # --- Akku / battery
      zeile = QtWidgets.QHBoxLayout()
      zeile.addWidget(QtWidgets.QLabel(_TX.t("c_selbstentladung.akku")))
      self.nummer = QtWidgets.QLineEdit(); self.nummer.setPlaceholderText(_TX.t("c_lotse_dialog.nummer_tip"))
      try:
         from .akkudb import akku_vervollstaendiger
         akku_vervollstaendiger(self.nummer)
      except Exception:
         _plog.debug("LotseDialog.__init__: Akkudaten ergänzen optional", exc_info=True)
      self.nummer.returnPressed.connect(self.akku_laden)
      zeile.addWidget(self.nummer, 1)
      b = QtWidgets.QPushButton(_TX.t("knopf.uebernehmen")); b.clicked.connect(self.akku_laden); zeile.addWidget(b)
      lay.addLayout(zeile)
      self.akkutext = QtWidgets.QLabel(""); self.akkutext.setWordWrap(True)
      lay.addWidget(self.akkutext)

      # --- zwei große Knöpfe / two big buttons
      gross = QtWidgets.QHBoxLayout()
      self.k_voll = QtWidgets.QPushButton(_TX.t("app_lotse.voll_machen"))
      self.k_leer = QtWidgets.QPushButton(_TX.t("app_lotse.leer_voll"))
      for k, z in ((self.k_voll, "voll"), (self.k_leer, "leer_voll")):
         k.setMinimumHeight(64)
         f = k.font(); f.setPointSize(f.pointSize() + 6); f.setBold(True); k.setFont(f)
         k.clicked.connect(lambda _=False, zz=z: self.zweck_waehlen(zz))
         gross.addWidget(k)
      lay.addLayout(gross)

      # --- Vorschläge / suggestions
      self.vorschlag_box = QtWidgets.QGroupBox(_TX.t("c_lotse_dialog.vorschlaege_titel"))
      self.vorschlag_lay = QtWidgets.QVBoxLayout(self.vorschlag_box)
      lay.addWidget(self.vorschlag_box)

      # --- Kanal / channel
      self.kanal_box = QtWidgets.QGroupBox(_TX.t("c_lotse_dialog.kanal_titel"))
      kl = QtWidgets.QGridLayout(self.kanal_box)
      self.kanaltext = QtWidgets.QLabel(""); self.kanaltext.setWordWrap(True)
      self.kanaltext.setTextFormat(QtCore.Qt.RichText)
      kl.addWidget(self.kanaltext, 0, 0, 1, 4)
      self.k_warten = QtWidgets.QPushButton(_TX.t("c_lotse_dialog.warten_frei_knopf"))
      self.k_warten.clicked.connect(self.warten)
      self.k_naechst = QtWidgets.QPushButton(_TX.t("w_lotse.naechstbester"))
      self.k_naechst.clicked.connect(self.naechstbester)
      kl.addWidget(self.k_warten, 1, 0, 1, 2); kl.addWidget(self.k_naechst, 1, 2, 1, 2)
      # Mac-App 0.8.6: bestes Gerät ausgeschaltet → verbinden oder warten, bis verbunden
      # 0.8.6: best device switched off → connect, or wait until connected
      self.k_verbinden = QtWidgets.QPushButton(_TX.t("c_lotse_dialog.verbinden_knopf"))
      self.k_verbinden.clicked.connect(self.verbinden)
      self.k_warten_verb = QtWidgets.QPushButton(_TX.t("c_lotse_dialog.warten_verbunden_knopf"))
      self.k_warten_verb.clicked.connect(self.warten_verbindung)
      kl.addWidget(self.k_verbinden, 4, 0, 1, 2); kl.addWidget(self.k_warten_verb, 4, 2, 1, 2)
      kl.addWidget(QtWidgets.QLabel(_TX.t("c_lotse_dialog.anderer_kanal")), 2, 0)
      self.andere = QtWidgets.QComboBox(); self.andere.activated.connect(self.anderer_kanal)
      kl.addWidget(self.andere, 2, 1, 1, 3)
      kl.addWidget(QtWidgets.QLabel(_TX.t("c_lotse_dialog.laden_a")), 3, 0)
      self.ilad = QtWidgets.QDoubleSpinBox(); self.ilad.setDecimals(3); self.ilad.setSingleStep(0.05)
      kl.addWidget(self.ilad, 3, 1)
      kl.addWidget(QtWidgets.QLabel(_TX.t("c_lotse_dialog.entladen_a")), 3, 2)
      self.ientl = QtWidgets.QDoubleSpinBox(); self.ientl.setDecimals(3); self.ientl.setSingleStep(0.05)
      kl.addWidget(self.ientl, 3, 3)
      for sp in (self.ilad, self.ientl):
         sp.valueChanged.connect(self._ueberstimmt)
      lay.addWidget(self.kanal_box)

      # --- Einlegen / insertion
      self.einleg_box = QtWidgets.QGroupBox(_TX.t("c_lotse_dialog.einlegen_titel"))
      el = QtWidgets.QGridLayout(self.einleg_box)
      # Mac-App 0.9.3: Flachkopf-Akku → Kontakt-Hinweis schon beim Einlegen (sonst unsichtbar)
      # 0.9.3: flat-top battery → contact hint already when inserting (hidden otherwise)
      self.fk_text = QtWidgets.QLabel(""); self.fk_text.setWordWrap(True)
      self.fk_text.setStyleSheet("color:#b35c00; font-weight:600")
      self.fk_text.setVisible(False)
      el.addWidget(self.fk_text, 0, 0, 1, 2)
      self.k_liegt = QtWidgets.QPushButton(_TX.t("c_lotse_dialog.liegt_knopf"))
      self.k_liegt.clicked.connect(self.pruefen)
      el.addWidget(self.k_liegt, 1, 0, 1, 2)
      self.pruef_text = QtWidgets.QLabel(""); self.pruef_text.setWordWrap(True)
      el.addWidget(self.pruef_text, 2, 0, 1, 2)
      self.k_los = QtWidgets.QPushButton(_TX.t("app_lotse.leg_los_3"))
      self.k_los.setMinimumHeight(48)
      f = self.k_los.font(); f.setPointSize(f.pointSize() + 4); f.setBold(True); self.k_los.setFont(f)
      self.k_los.clicked.connect(self.leg_los)
      el.addWidget(self.k_los, 3, 0, 1, 2)
      # Mac-App 0.9.3.1: Tiefentlade-Hinweis (NiCd/NiMH) → auf Auffrischen umstellen / switch to refresh
      self.k_auffrischen = QtWidgets.QPushButton(_t("auf_auffrischen"))
      self.k_auffrischen.clicked.connect(lambda: self.zweck_waehlen("auffrischen"))
      self.k_auffrischen.setVisible(False)
      el.addWidget(self.k_auffrischen, 4, 0, 1, 2)
      lay.addWidget(self.einleg_box)

      # --- Mac-App 0.8.7: laufende und wartende Pläne mit klarem Zustand („wartet, bis … frei ist“)
      # 0.8.7: running and waiting plans with a clear state ("waiting until … is free")
      self.plan_box = QtWidgets.QGroupBox(_TX.t("app_lotse.laufende_wartende_plaene"))
      pl = QtWidgets.QVBoxLayout(self.plan_box)
      # DE: Mac-App 0.9.3 (achter Windows-Test): Die Liste füllt die Gruppe (vorher höchstens 130 px hoch und mittig
      #     mit Leerraum darüber und darunter, sobald das Fenster größer war); Platz für „Am Ladegerät“ bleibt.
      # EN: 0.9.3 (eighth Windows test): the list fills the group (before at most 130 px, centred with empty space
      #     above and below once the window was larger); room for "at the charger" stays.
      self.planliste = QtWidgets.QListWidget(); self.planliste.setMinimumHeight(90)
      pl.addWidget(self.planliste, 1)
      self.k_plan_weg = QtWidgets.QPushButton(_TX.t("c_lotse_dialog.plan_beenden_knopf"))
      self.k_plan_weg.setToolTip(_TX.t("c_lotse_dialog.plan_beenden_tip"))
      self.k_plan_weg.clicked.connect(self.plan_beenden)
      pl.addWidget(self.k_plan_weg, 0, QtCore.Qt.AlignLeft)
      # Mac-App 0.9.3.1: wartenden Plan nach Tiefentlade-Hinweis auf Auffrischen umstellen / switch waiting plan
      self.k_plan_auffrischen = QtWidgets.QPushButton(_t("plan_auffrischen"))
      self.k_plan_auffrischen.clicked.connect(self.plan_auffrischen)
      self.k_plan_auffrischen.setVisible(False)
      pl.addWidget(self.k_plan_auffrischen, 0, QtCore.Qt.AlignLeft)
      lay.addWidget(self.plan_box, 1)

      # --- Meldungen und Einstellungen / notes and settings
      self.meldliste = QtWidgets.QListWidget(); self.meldliste.setMaximumHeight(110)
      lay.addWidget(QtWidgets.QLabel(_TX.t("c_lotse_dialog.letzte_meldungen")))
      lay.addWidget(self.meldliste)
      ein = QtWidgets.QHBoxLayout()
      e = L.einstellungen()
      self.an = QtWidgets.QCheckBox(_TX.t("c_lotse_dialog.eingeschaltet")); self.an.setChecked(e["an"])
      self.an.toggled.connect(self._einstellungen_merken)
      ein.addWidget(self.an)
      ein.addWidget(QtWidgets.QLabel(_TX.t("c_lotse_dialog.nach_scan")))
      self.nach_scan = QtWidgets.QComboBox()
      self.nach_scan.addItem(_TX.t("c_lotse_dialog.vorschlaege_zeigen"), "vorschlaege"); self.nach_scan.addItem(_TX.t("c_lotse_dialog.gleich_voll"), "voll")
      self.nach_scan.setCurrentIndex(1 if e["nach_scan"] == "voll" else 0)
      self.nach_scan.currentIndexChanged.connect(self._einstellungen_merken)
      ein.addWidget(self.nach_scan)
      # Mac-App 0.8.6: auch ausgeschaltete eigene Geräte anbieten (ab Werk aus) / also offer own devices that are off
      self.aus = QtWidgets.QCheckBox(_TX.t("c_lotse_dialog.ausgeschaltete"))
      self.aus.setChecked(bool(e.get("ausgeschaltete")))
      self.aus.setToolTip(_TX.t("c_lotse_dialog.ausgeschaltete_tip"))
      self.aus.toggled.connect(self._einstellungen_merken)
      ein.addWidget(self.aus); ein.addStretch(1)
      # Mac-App 0.9.4: Geräte ohne PC-Steuerung – „am Gerät einstellen“, Vorgang von Hand eintragen
      # 0.9.4: devices without PC control – "set on the device", enter the run by hand
      self.k_hand = QtWidgets.QPushButton(_TX.t("c_hand094.knopf_lotse"))
      self.k_hand.setToolTip(_TX.t("c_hand094.knopf_lotse_tip"))
      self.k_hand.clicked.connect(self._ohne_steuerung)
      ein.addWidget(self.k_hand)
      zu = QtWidgets.QPushButton(_TX.t("knopf.schliessen")); zu.clicked.connect(self.close); ein.addWidget(zu)
      lay.addLayout(ein)

      self._zeigen_fuer(None)
      self.meldungen_laden()
      self._melde_timer = QtCore.QTimer(self); self._melde_timer.timeout.connect(self.meldungen_laden)
      # Mac-App 0.9.3.1: im selben Takt die Kanäle neu bewerten / 0.9.3.1: re-rate the channels in the same beat
      self._melde_timer.timeout.connect(self._neu_bewerten)
      self._melde_timer.start(3000)
      if nummer:
         self.nummer.setText(str(nummer))
         self.akku_laden()
         if zweck and self.a is not None:
            self.zweck_waehlen(zweck)

   # ------------------------------------------------------------------ Hilfen / helpers
   def _ohne_steuerung(self):
      """Mac-App 0.9.4: Ladelotse für Geräte ohne Steuerung mit dem gewählten Akku und Zweck. / pilot without control."""
      from . import handeingabe_dialog as HD
      nr = self.a["nummer"] if getattr(self, "a", None) is not None else ""
      HD.lotse_ohne_steuerung(self, nr, self.zweck or "voll")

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
      except (_AlcConfigError, AttributeError):
         _plog.debug("LotseDialog._einstellungen_merken", exc_info=True)

   def meldungen_laden(self):
      """Letzte Lotsenmeldungen (für den Akku) zeigen, Liste nur bei Änderung neu füllen.
      EN: shows the latest pilot messages (for the battery), refills the list only when it changed."""
      nr = self.a["nummer"] if self.a is not None else None
      m = [x for x in L.meldungen(30) if not nr or x.get("akku") in (nr, "")][-8:]
      # Mac-App 0.9.3: Meldungen werden deutsch gemerkt und in der Sprache der Oberfläche gezeigt
      # 0.9.3: notes are stored in German and shown in the UI language
      texte = ["%s  %s" % (x.get("zeit", "")[11:16], _TX.uebersetzen(x.get("text", ""))) for x in m]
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
         _plog.debug("LotseDialog.plaene_laden: Gerätenamen merken", exc_info=True)
      pl = L.plaene()
      # Mac-App 0.9.3 (achter Windows-Test): Zeile in der Sprache der Oberfläche (vorher immer deutsch)
      # 0.9.3 (eighth Windows test): line in the UI language (before always German)
      en = _TX.sprache() != "de"
      texte = ["%s · %s · %s" % (_TX.t("c_lotse_dialog.akku_n", nr=p.get("nummer")),
                                 _TX.uebersetzen(L.ZWECKE.get(p.get("zweck"), (p.get("zweck"),))[0]),
                                 L.plan_status(p, en)) for p in pl]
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
      self.plan_box.setTitle(_TX.t("c_lotse_dialog.plaene_n", n=len(pl)) if pl else _TX.t("app_lotse.laufende_wartende_plaene"))
      self.k_plan_weg.setEnabled(bool(pl))
      # Mac-App 0.9.3.1: Knopf nur, wenn ein Plan den Vorschlag „Auffrischen“ trägt / only with a refresh suggestion
      if hasattr(self, "k_plan_auffrischen"):
         self.k_plan_auffrischen.setVisible(any(p.get("vorschlag_zweck") == "auffrischen" for p in pl))

   def plan_auffrischen(self):
      """DE: Mac-App 0.9.3.1: gewählten (sonst den einzigen) Plan mit Vorschlag „Auffrischen“ umstellen.
      EN: 0.9.3.1: switch the selected (else the only) plan with a "refresh" suggestion."""
      it = self.planliste.currentItem()
      kand = [p for p in L.plaene() if p.get("vorschlag_zweck") == "auffrischen"]
      nr = it.data(QtCore.Qt.UserRole) if it is not None else (kand[0]["nummer"] if len(kand) == 1 else None)
      if nr is None or not any(str(p["nummer"]) == str(nr) for p in kand):
         self._hinweis = _meldung(self, _t("plan_waehlen")); return
      L.plan_zweck_aendern(nr, "auffrischen")
      self.plaene_laden(); self.meldungen_laden()

   def plan_beenden(self):
      """Gewählten Plan nach Rückfrage beenden (der Kanal läuft weiter). / ends the selected plan (the channel keeps
      running)."""
      it = self.planliste.currentItem()
      if it is None:
         self._hinweis = _meldung(self, _t("plan_waehlen")); return
      nr = it.data(QtCore.Qt.UserRole)
      if QtWidgets.QMessageBox.question(self, L.NAME, _t("plan_beenden_frage", nr=nr)) != QtWidgets.QMessageBox.Yes \
            or not self.isVisible():          # Mac-App 0.9.3: inzwischen geschlossen / closed meanwhile
         return
      L.plan_entfernen(nr)
      L.melden(_TX.t("c_lotse_dialog.abgebrochen", "de") % nr, nr)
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
         self.akkutext.setText(_t("akku_nicht_erfasst", nr=nr) if nr else "")
         self._zeigen_fuer(None); return
      if self.a["vorlage_id"] is None or self.a["vname"] is None:
         self.akkutext.setText(_t("ohne_typ", nr=self.a["nummer"]))
         self.a = None; self._zeigen_fuer(None); return
      gast = _t("gast") if str(self.a["nummer"]).startswith("G-") else ""
      self.akkutext.setText(_t("akkuzeile", nr=self.a["nummer"], gast=gast, name=self.a["vname"],
                               zellen=self.a["zellen"] or 0, typ=_u(dict_akku_typ.get(self.a["akkutyp"], "?")),
                               cnenn=_zahl(self.a["cnenn"] or 0, 3)))
      self.akkutext.setTextFormat(QtCore.Qt.RichText)
      o = L.offener_schritt(self.a["nummer"])
      if o:
         b = QtWidgets.QPushButton(_t("naechster_schritt", zweck=_u(L.ZWECKE.get(o[0], (o[0],))[0])))
         b.clicked.connect(lambda _=False, zz=o[0]: self.zweck_waehlen(zz))
         self.vorschlag_lay.addWidget(b)
      for v in L.vorschlaege(self.a):
         b = QtWidgets.QPushButton("%s – %s" % (_gross(_u(v["name"])), _u(v["grund"])))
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
         # Mac-App 0.9.3.1: während der Rückfrage nicht im Takt nachbewerten / no periodic re-rating meanwhile
         self._beschaeftigt = True
         try:
            antwort = QtWidgets.QMessageBox.question(self, L.NAME, _u(text)) if frage else QtWidgets.QMessageBox.Yes
         finally:
            self._beschaeftigt = False
         if antwort != QtWidgets.QMessageBox.Yes or not self.isVisible():   # Mac-App 0.9.3: inzwischen geschlossen
            return
      self.zweck = zweck
      self._besser_weg = False
      self._stroeme_ueberstimmt = False
      geraete = self._geraete()
      self.erg = L.bewerten(self.a, zweck, geraete, self._schritt())
      self._kennung = self._kennung_von(geraete)
      self.wahl = self.erg["vorschlag"]
      self._liste_fuellen()
      self._kanal_zeigen()

   def _schritt(self):
      """Schritt des offenen Plans für den gewählten Zweck, sonst 0. / step of the open plan for the purpose, else 0."""
      o = L.offener_schritt(self.a["nummer"])
      return o[1] if o and o[0] == self.zweck else 0

   def _liste_fuellen(self):
      """Auswahlliste „Anderer Kanal“ aus self.erg füllen. / fills the "other channel" list from self.erg."""
      self.andere.clear()
      for x in self.erg["alle"]:
         self.andere.addItem("%s – %s%s" % (_kanal(x), _prog(x),
                                           (_t("belegt_frei", dauer=_dauer(x["restzeit_s"]))
                                            if x.get("restzeit_s") else _t("belegt")) if x["belegt"] else ""), x)

   @staticmethod
   def _kennung_von(geraete):
      """DE: Mac-App 0.9.3.1: billige Kennung der Kanallage (gid, Kanal, belegt, fertig, verbunden) – ohne
      Gerätezugriff. Nur wenn sie sich ändert, wird neu bewertet (bewerten() ruft die Startprüfung der Treiber auf;
      beim MC3000 über USB liest die das Gerät).
      EN: 0.9.3.1: cheap signature of the channel situation (gid, channel, busy, finished, connected) – no device
      access. Only when it changes is the rating redone (bewerten() calls the drivers' start check, which reads the
      device on the MC3000 via USB)."""
      erg = []
      for g in geraete:
         for k in sorted(g.kanaele):
            w = g.kanaele[k]
            erg.append((g.gid, k, bool(L.belegt(w)), bool(L.fertig(w)), bool(g.verbunden)))
      return tuple(erg)

   def _neu_bewerten(self):
      """DE: Mac-App 0.9.3.1: im 3-s-Takt die Kanäle neu bewerten, wenn sich die Belegung geändert hat – nur bei
      gewähltem Akku und Zweck, sichtbarem Fenster, geschlossener Auswahlliste und ohne laufende Rückfrage/Prüfung/
      Start. Ruft bewerten() direkt (keine Leer→voll-Rückfrage). Die Auswahl bleibt (gleiches Gerät + Kanal); wird
      sie belegt oder fällt weg, kommt der neue Vorschlag mit Hinweis. Überstimmte Ströme und eine bestandene
      Prüfung bleiben stehen.
      EN: 0.9.3.1: re-rate the channels every 3 s if the occupancy changed – only with battery and purpose chosen,
      window visible, choice list closed and no question/check/start in progress. Calls bewerten() directly (no
      empty→full question). The choice stays (same device + channel); if it becomes busy or disappears, the new
      suggestion comes with a note. Overridden currents and a passed check stay."""
      try:
         if (self.a is None or not self.zweck or self.erg is None or not self.isVisible() or self._beschaeftigt
               or self.andere.view().isVisible() or QtWidgets.QApplication.activeModalWidget() is not None):
            return
         geraete = self._geraete()
         kennung = self._kennung_von(geraete)
         if kennung == self._kennung:
            return
         erg = L.bewerten(self.a, self.zweck, geraete, self._schritt())
      except RuntimeError:          # Fenster schon gelöscht / window already deleted
         return
      self._kennung = kennung
      alt_ = self.wahl
      if alt_ is not None and self._gestartet == (self.a["nummer"], self.zweck, alt_["gid"], alt_["kanal"]):
         return                    # selbst gestartet: Anzeige bleibt / started here: the display stays
      if self._besser_weg:
         erg = dict(erg, belegt_besser=None, nicht_verbunden_besser=None)
      alt = self.wahl
      zusatz = ""
      behalten = False
      if alt is None:
         neu = erg["vorschlag"]
      else:
         neu = next((x for x in erg["alle"] if (x["gid"], x["kanal"]) == (alt["gid"], alt["kanal"])), None)
         if neu is not None and not neu["belegt"]:
            behalten = True
         else:
            zusatz = _t("wahl_belegt" if neu is not None else "wahl_weg", titel=_kanal(alt))
            neu = erg["vorschlag"]
      self.erg, self.wahl = erg, neu
      self._liste_fuellen()
      self._kanal_zeigen(behalten=behalten, zusatz=zusatz)

   def _kanal_zeigen(self, behalten=False, zusatz=""):
      """Gewählten Kanal mit Begründung zeigen; Hinweis, wenn ein besserer belegt oder nicht verbunden ist.
      Mac-App 0.9.3.1: behalten=True (Nachbewerten, gleicher Kanal) läßt überstimmte Ströme und eine bestandene
      Prüfung stehen; zusatz steht als erste Zeile (z. B. „… ist inzwischen belegt“).
      EN: shows the chosen channel with reasons; a hint if a better one is busy or not connected. 0.9.3.1:
      behalten=True (re-rating, same channel) keeps overridden currents and a passed check; zusatz is the first line."""
      e, w = self.erg, self.wahl
      zn = _gross(_u(L.ZWECKE.get(self.zweck, (self.zweck,))[0]))
      teile = [zusatz] if zusatz else []
      nv = e.get("nicht_verbunden_besser")
      if nv is not None:
         teile.append(_t("nv_besser", titel=_kanal(nv), programm=_prog(nv), dauer=_dauer(nv["dauer_s"]),
                         aufforderung=nv.get("aufforderung_en") if _en() and nv.get("aufforderung_en")
                         else nv["aufforderung"]))
      if e["belegt_besser"] is not None:
         b = e["belegt_besser"]
         # Mac-App 0.9.3: „frei in ca. …“ statt „frei in etwa ca. …“ / without the doubled "about"
         teile.append(_t("belegt_besser", titel=_kanal(b),
                         frei=_t("frei_in", dauer=_dauer(b["restzeit_s"])) if b.get("restzeit_s") else ""))
      if w is None and nv is not None:
         teile.append(_t("kein_verbunden"))
      elif w is None:
         teile.append(_t("kein_frei") if e["alle"] else
                      _t("kein_passt", liste="; ".join("%s: %s" % (_kanal(u), _u(u["grund"]))
                                                       for u in e["ungeeignet"][:6])))
      else:
         if nv is not None:
            # Mac-App 0.9.3.1: bester Kanal am ausgeschalteten Gerät → sagen, was an einem eingeschalteten auch ginge
            # 0.9.3.1: best channel on a switched-off device → say what would also work on a switched-on one
            teile.append(_t("nv_auch"))
         teile.append(_t("wahl", zweck=zn, titel=_kanal(w), programm=_prog(w), ilad=_zahl(w["ilad"], 3),
                         ientl=_zahl(w["ientl"], 3), dauer=_dauer(w["dauer_s"])))
         if w.get("gruende_schlechter"):
            teile.append(_t("schlechter", liste=", ".join(_u(g) for g in w["gruende_schlechter"])))
         if w.get("hinweise"):
            teile.append(_t("hinweis", liste="; ".join(_u(h) for h in w["hinweise"])))
      self.kanaltext.setText("<br>".join(teile))
      self.k_warten.setVisible(e["belegt_besser"] is not None)
      self.k_naechst.setVisible((e["belegt_besser"] is not None or nv is not None) and w is not None)
      self.k_verbinden.setVisible(nv is not None)
      self.k_warten_verb.setVisible(nv is not None)
      stehen_lassen = behalten and (self._stroeme_ueberstimmt or self.pruef_ok)
      if w is not None:
         if not stehen_lassen:
            for sp, wert in ((self.ilad, w["ilad"]), (self.ientl, w["ientl"])):
               sp.blockSignals(True); sp.setRange(0.0, max(wert, 0.001) * 4); sp.setValue(wert); sp.blockSignals(False)
            self._stroeme_ueberstimmt = False
         self.k_liegt.setText(_t("liegt_in", titel=_kanal(w)))
      elif e["belegt_besser"] is not None and not stehen_lassen:
         # DE: Mac-App 0.9.3.1 (Gerätetest): kein freier Kanal, der beste wartet – die für ihn vorgesehenen Ströme zeigen
         #     statt 0,000 (gestartet wird erst nach „Warten“ bzw. wenn er frei ist).
         # EN: 0.9.3.1: no free channel, the best one is busy – show its planned currents instead of 0.000.
         b = e["belegt_besser"]
         for sp, wert in ((self.ilad, b.get("ilad") or 0.0), (self.ientl, b.get("ientl") or 0.0)):
            sp.blockSignals(True); sp.setRange(0.0, max(wert, 0.001) * 4); sp.setValue(wert); sp.blockSignals(False)
         self._stroeme_ueberstimmt = False
      # Mac-App 0.9.3: Flachkopf-Hinweis beim Einlegen / flat-top hint when inserting
      from . import flachkopf as FK, texte as TX
      fk = FK.einlegen_hinweis(self.a["nummer"] if self.a is not None else "", TX.sprache())
      self.fk_text.setText(("⚠ " + fk) if fk else ""); self.fk_text.setVisible(bool(fk))
      if not behalten:
         self.pruef_ok = False; self.pruef_text.setText("")
      self._zeigen_fuer("kanal")

   def warten(self):
      b = self.erg["belegt_besser"]
      # Mac-App 0.8.7: kein zweiter offener Plan für denselben Akku / no second open plan for the same battery
      self.k_warten.setEnabled(False)
      try:
         L.warten_anlegen(self.a["nummer"], self.zweck, b["gid"], b["kanal"])
      except L.PlanVorhanden as x:
         self._hinweis = _meldung(self, _u(x.text)); return
      finally:
         self.k_warten.setEnabled(True)
      self.meldungen_laden()
      # Mac-App 0.9.3 (neunter Windows-Test): nicht modal – Schließen des Fensters bei offener Box stürzte ab
      # 0.9.3 (ninth Windows test): non-modal – closing the window with the box open crashed
      self._hinweis = _meldung(self, _t("warten_info", titel=_kanal(b)))

   def naechstbester(self):
      """Den nächstbesten freien Kanal nehmen statt zu warten. / takes the next best free channel instead of waiting."""
      self._besser_weg = True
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
         self._hinweis = _meldung(self, _t("verbinden_nicht", fehler=x)); return
      QtCore.QTimer.singleShot(2500, lambda: self.zweck_waehlen(self.zweck) if self.zweck else None)

   def warten_verbindung(self):
      """Plan „warten, bis das bessere Gerät verbunden ist“ anlegen. / creates a plan that waits for the better device."""
      nv = (self.erg or {}).get("nicht_verbunden_besser")
      if nv is None:
         return
      try:
         L.warten_anlegen(self.a["nummer"], self.zweck, nv["gid"], nv["kanal"], True, nv.get("geraet_name") or "")
      except L.PlanVorhanden as x:
         self._hinweis = _meldung(self, _u(x.text)); return
      self.meldungen_laden()
      self._hinweis = _meldung(self, _t("verbunden_info", name=nv.get("geraet_name") or _kanal(nv)))

   def anderer_kanal(self, i):
      """Vorschlag überstimmen: anderen (freien) Kanal aus der Liste nehmen. / overrides with another free channel."""
      x = self.andere.itemData(i)
      if x is None:
         return
      if x["belegt"]:
         # DE: Mac-App 0.9.3 (zehnter Windows-Test): Der Hinweis kam direkt aus „activated“, während die Liste des
         #     Auswahlfelds noch die Maus hielt – unter Windows wirkten danach Mausklicks im Lotsen nicht, solange der
         #     Hinweis offen war. Darum erst nach dem Schließen der Liste zeigen (nächster Ereignisdurchlauf).
         # EN: 0.9.3 (tenth Windows test): the note came straight from "activated" while the combo box popup still
         #     held the mouse – on Windows, mouse clicks in the pilot then did nothing while the note was open. So
         #     show it only after the popup has closed (next event loop pass).
         text = _t("ist_belegt", titel=_kanal(x))
         QtCore.QTimer.singleShot(0, self, lambda: self._belegt_hinweis(text))
         return
      self.wahl = x
      self._besser_weg = True
      self.erg = dict(self.erg, belegt_besser=None, nicht_verbunden_besser=None)
      self._kanal_zeigen()

   def _belegt_hinweis(self, text):
      """DE: Hinweis „… ist belegt.“ nicht-modal zeigen, nachdem die Liste des Auswahlfelds zu ist; die Liste wird
      vorher sicher geschlossen und das Lotsenfenster bleibt aktiv bedienbar.
      EN: shows the note "… is busy." non-modally after the combo box popup has closed; the popup is closed for
      sure first and the pilot window stays usable with the mouse."""
      if not self.isVisible():
         return
      self.andere.hidePopup()
      if QtWidgets.QWidget.mouseGrabber() is not None:
         QtWidgets.QWidget.mouseGrabber().releaseMouse()
      self._hinweis = _meldung(self, text)

   def _ueberstimmt(self):
      self._stroeme_ueberstimmt = True        # Mac-App 0.9.3.1: beim Nachbewerten stehen lassen / keep on re-rating
      self.pruef_ok = False; self.k_los.setEnabled(False)
      self.pruef_text.setText(_t("stroeme_geaendert"))

   def pruefen(self):
      """Einlegen bestätigt: Kanal + Werte neu prüfen (Startprüfung), Spannung lesen.
      EN: insertion confirmed: checks the channel and values again (start check), reads the voltage."""
      w = self.wahl
      geraete = self._geraete()
      x, fehler, abw = LQ.plan_pruefen(self.a["nummer"], self.zweck, w["gid"], w["kanal"], geraete,
                                       self.ilad.value(), self.ientl.value())
      if x is None:
         self.pruef_ok = False; self.pruef_text.setText(_t("nicht_moeglich", fehler=_u(fehler)))
         self._zeigen_fuer("kanal"); return
      u = LQ.spannung_von(geraete, w["gid"], w["kanal"])
      ok, stufe, text = L.spannung_pruefen(self.a, u)
      text = _u(text)
      self._abw = abw
      self._u = u
      if abw:
         text += _t("abweichend", liste=", ".join("%s %s" % (_u(k), _wert(v)) for k, v in abw.items()))
      if x["ilad"] < self.ilad.value() - 0.0005 or x["ientl"] < self.ientl.value() - 0.0005:
         text += _t("begrenzt", ilad=_zahl(x["ilad"], 3), ientl=_zahl(x["ientl"], 3))
      # DE: Mac-App 0.9.3.1: Tiefentlade-/Kontakt-Hinweis je Chemie; Lithium und Blei nie laden, NiCd/NiMH: Knopf
      #     „Auf Auffrischen umstellen“ und welcher Kanal dafür paßt (alle Geräte).
      # EN: 0.9.3.1: deep-discharge/contact note per chemistry; never charge lithium or lead, NiCd/NiMH: button
      #     "switch to refresh" and which channel suits it (all devices).
      h = L.tiefentladen_hinweis(self.a, u, self.zweck) if u is not None and u > L.ENTNAHME_U else None
      if h is not None:
         text += " " + _u(h[1])
         if h[0] == "auffrischen":
            text += " " + _u(L.auffrischen_alternativen(self.a, geraete, w["gid"], w["kanal"]))
         if h[0] in ("nicht_laden", "blei"):
            ok, stufe = False, "fehler"
      self.k_auffrischen.setVisible(h is not None and h[0] == "auffrischen")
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
      # DE: Mac-App 0.9.3.1: Kanal noch aktiv, der Vorgang aber fertig (Erhaltungsladung/Entladeende) oder aktiv ohne
      #     Akku und Aufzeichnung → nachfragen, dann erst beenden (do_stop) und danach programmieren und starten
      #     (programmieren_und_starten lehnt aktive Kanäle ab). Wie der Schnellstart (akkudb).
      # EN: 0.9.3.1: channel still active but its run finished (trickle charge/end of discharge) or active without
      #     battery and recording → ask, then stop first (do_stop), then program and start (programmieren_und_starten
      #     refuses active channels). Like the quick start (akkudb).
      # Mac-App 0.9.3.1: offener Plan eines anderen Akkus auf diesem Kanal/Partner → Rückfrage / plan conflict
      # (Sichtbarkeit nur nach einer echten Rückfrage prüfen / check visibility only after a real question)
      if L.start_konflikt_frage(k, nr):
         self._beschaeftigt = True
         try:
            if not plan_konflikt_fragen(self, k, nr) or not self.isVisible():
               return
         finally:
            self._beschaeftigt = False
      erst_stoppen = k.KanStatus == KSTAT_AKTIV and (L.fertig(k) or not L.belegt(k))
      # DE: Mac-App 0.9.3.1: gemeinsame Endstufe – ist der Partner fertig, wird er vorher beendet (der Kanal rückt
      #     sonst nicht nach); danach Hinweis „Akku aus dem Partner entnehmen“. Sind beide fertig, beide beenden.
      # EN: 0.9.3.1: shared output stage – if the partner has finished, it is ended first (else the channel would
      #     not move up); afterwards the note "remove the battery from the partner". Both finished → end both.
      partner, art = L.EMP.ladeteil_lage(k)
      if art != "fertig":
         partner = None
      ptitel = L.kanal_text(x["gid"], getattr(partner, "kanalnummer", 0), _en(),
                            name=x.get("geraet_name") if x.get("geraet_name") != x["gid"] else None) if partner else ""
      if erst_stoppen or partner is not None:
         if partner is not None and erst_stoppen:
            frage = _t("beide_frage", titel=_kanal(x), partner=ptitel)
         elif partner is not None:
            frage = _t("partner_frage" if getattr(partner, "AkStatus", 0) == AKSTAT_AKKU_VOLL else "partner_frage_aktiv",
                       titel=_kanal(x), partner=ptitel)
         else:
            frage = _t("erhaltung_frage" if L.fertig(k) and getattr(k, "AkStatus", 0) == AKSTAT_AKKU_VOLL
                       else "fertig_frage", titel=_kanal(x))
         self._beschaeftigt = True
         try:
            antwort = QtWidgets.QMessageBox.question(self, L.NAME, frage)
         finally:
            self._beschaeftigt = False
         if antwort != QtWidgets.QMessageBox.Yes or not self.isVisible():
            return
      self.k_los.setEnabled(False); self.pruef_ok = False
      self._beschaeftigt = True        # Mac-App 0.9.3.1: bis zur Rückmeldung nicht nachbewerten / no re-rating
      self.pruef_text.setText(_t("wird_gestartet"))

      def fertig(ok, text):
         # DE: Rückmeldung des Starts; bei Erfolg Plan anlegen. Das Fenster kann schon zu sein (RuntimeError).
         # EN: result of the start; on success create the plan. The window may already be closed (RuntimeError).
         try:
            self._beschaeftigt = False
         except RuntimeError:
            pass
         L.melden("%s: %s" % (L.NAME, text), nr)
         if ok:
            L.plan_anlegen(nr, zweck, x["gid"], x["kanal"], "", abw, u_start=u, ri_mohm=ri)
            try:
               self._gestartet = (nr, zweck, x["gid"], x["kanal"])
            except RuntimeError:
               pass
         try:
            self.pruef_text.setText(_u(text))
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

      def starten():
         """Programmieren und starten. / program and start."""
         if partner is not None:
            # Mac-App 0.9.3.1: Akku-Entnahme-Hinweis für den beendeten Partner / removal note for the ended partner
            entnehmen = _t("entnehmen", partner=ptitel)
            L.melden("%s: %s" % (L.NAME, entnehmen), nr)
            try:
               QtCore.QTimer.singleShot(0, self, lambda: _meldung(self, entnehmen))
            except RuntimeError:
               pass
         if LQ.programmieren_und_starten(k, a, x["programm"], x["ilad"], x["ientl"], fertig) is False:
            self._beschaeftigt = False

      # DE: Mac-App 0.9.3.1: der Reihe nach beenden – erst der Partner, dann der eigene Kanal –, danach starten.
      # EN: 0.9.3.1: stop one after the other – partner first, then the own channel –, then start.
      zu_stoppen = ([partner] if partner is not None else []) + ([k] if erst_stoppen else [])
      if not zu_stoppen:
         starten(); return

      def stoppe(i):
         """Beendet zu_stoppen[i] und danach rekursiv den nächsten; am Ende starten.
         stops zu_stoppen[i] and then the next one recursively; starts at the end."""
         if i >= len(zu_stoppen):
            starten(); return
         w_ = zu_stoppen[i]
         gemeldet = []

         def nach_stopp(ok=True):
            # DE: Rückruf von do_stop: nur nach erfolgreichem Beenden weiter; Fehlschlag genau einmal melden.
            # EN: callback of do_stop: go on only after a successful stop; report a failure exactly once.
            if gemeldet:
               return
            gemeldet.append(True)
            if ok:
               stoppe(i + 1)
            else:
               fertig(False, _TX.t("lotse0931.stopp_fehler", "de") % (ptitel if w_ is partner else
                                                                   (getattr(k, "titel", None) or x["titel"])))
         if not w_.do_stop(nach_stopp):
            nach_stopp(False)
      stoppe(0)


def plan_konflikt_fragen(parent, k, nummer=""):
   """DE: Mac-App 0.9.3.1 (Gerätetest 28.12.): vor jedem Start im Programmfenster (Kachel, Schnellstart, Pflege,
   Lotse) prüfen, ob ein offener Plan eines anderen Akkus diesen Kanal oder seinen Endstufen-Partner vorgesehen hat →
   Rückfrage mit Nennung des Plans. True = starten (kein Konflikt oder „Ja“). Der Plan wird danach von
   lotse.beobachten neu bewertet.
   EN: 0.9.3.1: before every start in the window, check whether an open plan of another battery reserved this
   channel or its output-stage partner → question naming the plan. True = start (no conflict or "yes"). The plan is
   re-rated by lotse.beobachten afterwards."""
   try:
      frage = L.start_konflikt_frage(k, nummer)
   except Exception:
      _plog.warning("plan_konflikt_fragen: Plan-Konflikt-Frage", exc_info=True)
      frage = ""
   if not frage:
      return True
   return QtWidgets.QMessageBox.question(parent, L.NAME, frage, QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                                         QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes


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
