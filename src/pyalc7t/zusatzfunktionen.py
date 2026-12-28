# -*- coding: utf-8 -*-
# Mac-App 3.8: Bedienoberfläche für die Echtzeituhr (ALC 5000 Mobile, Befehle c/C) und für Transponder und aktiven
# Akku (ALC 3000 PC, Befehle K und n/N), dazu die automatische Erkennung eingelegter Transponder-Akkus.
# Mac app 3.8: UI for the real-time clock (ALC 5000 Mobile, c/C) and for transponders and the active battery
# (ALC 3000 PC, K and n/N), plus automatic detection of inserted transponder batteries.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Schreiben (Uhr stellen, Transponder anlernen/löschen, aktiven Akku setzen) nur, wenn sammlungen.befehl_gesperrt()
# nichts meldet: allgemeine Treiberfreigabe und – solange der Befehl nicht durch mehrere Quellen bestätigt ist – eine
# eigene Befehlsfreigabe. / writing only if sammlungen.befehl_gesperrt() reports nothing.
#
# Das Protokoll kennt keinen Befehl, der die Kennung eines Transponders selbst ausgibt. Das Gerät erkennt einen
# angelernten Akku beim Einlegen und macht dessen Datenbankplatz zum aktiven Akku; die App liest diesen Platz mit „n“
# und ordnet ihm einen Akku ihrer Datenbank zu.
# The protocol has no command returning a transponder's own ID. The device recognises a learned battery on insertion
# and makes its database slot the active battery; the app reads that slot with "n" and maps it to one of its batteries.

import datetime
import json
import os

from PySide6 import QtCore, QtGui, QtWidgets

from .alccore import *


def _gesperrt(geraet, faehigkeit):
   """Sperrgrund für einen Schreibbefehl als Text, leer wenn er erlaubt ist.
   reason why a write command is blocked as text, empty if it is allowed."""
   from . import sammlungen
   co = geraet.commobject
   return sammlungen.befehl_gesperrt(co.b, getattr(co, "seriennummer", "") or "", faehigkeit)


def _freigabe_erfragen(parent, geraet, faehigkeit, was):
   """True, wenn geschrieben werden darf – fragt bei fehlender Befehlsfreigabe nach. / True if writing is allowed."""
   from . import sammlungen
   co = geraet.commobject
   sn = getattr(co, "seriennummer", "") or ""
   if not sammlungen.schreiben_freigegeben(co.b, sn):
      QtWidgets.QMessageBox.warning(parent, was, sammlungen.sperrtext(co.b, sn))
      return False
   grund = sammlungen.befehl_gesperrt(co.b, sn, faehigkeit)
   if not grund:
      return True
   t = ("%s\n\nQuelle: %s. Ein falscher Befehl kann die Einstellung im Gerät verstellen; Ladeströme und Programme "
        "berührt er nicht.\n\nDiesen Befehl für %s freigeben?" % (grund, co.b.quelle or "Treiberdatei", geraet.name))
   if QtWidgets.QMessageBox.question(parent, "%s – Befehl freigeben?" % was, t) != QtWidgets.QMessageBox.Yes:
      return False
   sammlungen.befehl_freigeben(co.b, sn, faehigkeit, True)
   return True


# ------------------------------------------------------------------------------ Uhr / clock
def uhr_text(z):
   """Datum und Uhrzeit in der Form der Oberflächensprache (Mac-App 0.9.3: Englisch JJJJ-MM-TT).
   date and time in the UI language's format (0.9.3: English YYYY-MM-DD)."""
   from . import texte as _T
   return (_T.Datum(z).text(_T.sprache()) + z.strftime(" %H:%M:%S")) if z else "?"


# DE: Mac-App 0.9.3 (vierter Windows-Test): „Mac-Uhr“ nur auf macOS, sonst „Rechneruhr“ (Windows/Linux). Die Vorlagen
#     werden erst übersetzt und dann befüllt (robuster als die Rückwärtssuche über den fertigen Text).
# EN: 0.9.3 (fourth Windows test): "Mac clock" on macOS only, otherwise "computer clock" (Windows/Linux). The templates
#     are translated first and filled afterwards (more robust than the reverse lookup of the finished text).
UHR_TEXTE = {
   True: dict(knopf="Mit Mac-Uhr stellen …", zeile="Mac-Uhr: %s", abweichung="Mac-Uhr: %s · Abweichung %s%d s",
              frage="Uhr des Geräts stellen?\n\nalt: %s\nneu: %s (Mac-Uhr)"),
   False: dict(knopf="Mit Rechneruhr stellen …", zeile="Rechneruhr: %s",
               abweichung="Rechneruhr: %s · Abweichung %s%d s",
               frage="Uhr des Geräts stellen?\n\nalt: %s\nneu: %s (Rechneruhr)"),
}


def uhr_vorlage(art, mac=None):
   """Übersetzte Vorlage art („knopf“, „zeile“, „abweichung“, „frage“) für die Uhr dieses Rechners.
   translated template for the clock of this computer."""
   from . import texte as _T, plattform
   if mac is None:
      mac = plattform.ist_mac()
   return _T.uebersetzen(UHR_TEXTE[bool(mac)][art])


class UhrDialog(QtWidgets.QDialog):
   """Uhr des Geräts lesen und mit der Mac-Uhr stellen (Vorschau alt → neu). / read and set the device clock."""

   def __init__(self, geraet):
      """Baut Anzeige, Vorschau und Knöpfe auf, tickt jede Sekunde und liest die Uhr gleich nach dem Öffnen.
      builds display, preview and buttons, ticks every second and reads the clock right after opening."""
      super().__init__(geraet.ui)
      self.geraet = geraet
      self.co = geraet.commobject
      self.geraet_zeit = None
      self.gelesen_um = None
      self.setWindowTitle("Uhr – %s" % geraet.name)
      lay = QtWidgets.QVBoxLayout(self)
      self.anzeige = QtWidgets.QLabel("Uhrzeit im Gerät: noch nicht gelesen")
      f = self.anzeige.font(); f.setPointSize(f.pointSize() + 3); self.anzeige.setFont(f)
      lay.addWidget(self.anzeige)
      self.vorschau = QtWidgets.QLabel(); self.vorschau.setWordWrap(True)
      lay.addWidget(self.vorschau)
      kn = QtWidgets.QHBoxLayout()
      # Mac-App 0.9.3: ohne das Häkchen-Argument von clicked/triggered (sonst landet False im ersten Parameter)
      # 0.9.3: without the checked argument of clicked/triggered (otherwise False ends up in the first parameter)
      self.lesen_knopf = QtWidgets.QPushButton("Uhrzeit lesen"); self.lesen_knopf.clicked.connect(lambda *_: self.lesen())
      self.stellen_knopf = QtWidgets.QPushButton(uhr_vorlage("knopf")); self.stellen_knopf.clicked.connect(self.stellen)
      kn.addWidget(self.lesen_knopf); kn.addWidget(self.stellen_knopf); kn.addStretch(1)
      zu = QtWidgets.QPushButton("Schließen"); zu.clicked.connect(self.accept); kn.addWidget(zu)
      lay.addLayout(kn)
      self.status = QtWidgets.QLabel(); self.status.setStyleSheet("color: gray"); self.status.setWordWrap(True)
      lay.addWidget(self.status)
      grund = _gesperrt(geraet, "echtzeituhr")
      from . import texte as _T
      self.status.setText((_T.uebersetzen("Stellen: %s") % _T.uebersetzen(grund)) if grund else
                          "Der Uhrbefehl ist durch zwei Quellen bestätigt (ChargeProfessional, ELVjournal 3/2009).")
      self.takt = QtCore.QTimer(self); self.takt.timeout.connect(self._ticken); self.takt.start(1000)
      self.resize(520, 180)
      QtCore.QTimer.singleShot(0, self.lesen)

   def _ticken(self):
      """Geräteuhr zwischen den Lesevorgängen fortschreiben und die Vorschau aktualisieren. / tick and preview."""
      jetzt = datetime.datetime.now().replace(microsecond=0)
      if self.geraet_zeit is not None:
         g = self.geraet_zeit + (datetime.datetime.now() - self.gelesen_um)
         g = g.replace(microsecond=0)
         ab = int(round((g - jetzt).total_seconds()))
         self.anzeige.setText("Uhrzeit im Gerät: %s" % uhr_text(g))
         self.vorschau.setText(uhr_vorlage("abweichung") % (uhr_text(jetzt), "+" if ab > 0 else "", ab))
      else:
         self.vorschau.setText(uhr_vorlage("zeile") % uhr_text(jetzt))

   def lesen(self, fertig_danach=None):
      """Uhr im Gerätethread lesen; Lesezeitpunkt merken, damit die Anzeige danach weiterläuft.
      reads the clock in the device thread; remembers when, so the display keeps running afterwards."""
      from .geraetefunktionen import _job

      def fertig(z):
         """Gelesene Zeit übernehmen (GUI-Thread). / takes over the time read (GUI thread)."""
         self.geraet_zeit = z
         self.gelesen_um = datetime.datetime.now()
         self._ticken()
         if fertig_danach:
            fertig_danach()
      _job(self.geraet, "Lese Uhrzeit", self.co.uhr_lesen, fertig, self)

   def stellen(self):
      """Geräteuhr nach Freigabe und Rückfrage (alt → neu) auf die Mac-Uhr stellen.
      sets the device clock to the Mac clock after unlock and confirmation (old → new)."""
      if not _freigabe_erfragen(self, self.geraet, "echtzeituhr", "Uhr stellen"):
         return
      alt = (self.geraet_zeit + (datetime.datetime.now() - self.gelesen_um)) if self.geraet_zeit else None
      neu = datetime.datetime.now().replace(microsecond=0)
      from . import texte as _T
      t = uhr_vorlage("frage") % (uhr_text(alt.replace(microsecond=0)) if alt else _T.uebersetzen("nicht gelesen"),
                                  uhr_text(neu))
      if QtWidgets.QMessageBox.question(self, "Uhr stellen", t) != QtWidgets.QMessageBox.Yes:
         return
      from .geraetefunktionen import _job

      def arbeit():
         # Zeit erst im Gerätethread nehmen: Wartezeit vor dem Auftrag zählt nicht mit / take the time in the thread
         # DE: +300 ms gleichen die Übertragungsdauer grob aus. EN: +300 ms roughly make up for the transfer time.
         self.co.uhr_stellen(datetime.datetime.now() + datetime.timedelta(milliseconds=300))
         return self.co.uhr_lesen()

      def fertig(z):
         """Nach dem Stellen gelesene Zeit übernehmen und melden. / takes over the time read after setting and reports it."""
         self.geraet_zeit = z
         self.gelesen_um = datetime.datetime.now()
         self._ticken()
         self.status.setText("Uhr gestellt um %s." % datetime.datetime.now().strftime("%H:%M:%S"))
      _job(self.geraet, "Stelle Uhr", arbeit, fertig, self)


# ------------------------------------------------------------------------------ Transponder
def _zuordnung_datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Transponder.json")


def _geraet_schluessel(co):
   return "%s|%s" % (co.b.schluessel, (getattr(co, "seriennummer", "") or "").strip() or "-")


def zuordnungen(co):
   """{platz (0-basiert): dict(akku, angelernt)} für dieses Gerät. / slot mapping for this device."""
   try:
      with open(_zuordnung_datei(), encoding="utf-8") as f:
         d = json.load(f)
   except (OSError, ValueError):
      d = {}
   return {int(k): v for k, v in d.get(_geraet_schluessel(co), {}).items()}


def zuordnung_setzen(co, platz, akku=None, angelernt=None):
   """akku="" löscht die Akku-Zuordnung, angelernt=False vermerkt „Transponder gelöscht“. / set or clear."""
   p = _zuordnung_datei()
   try:
      with open(p, encoding="utf-8") as f:
         d = json.load(f)
   except (OSError, ValueError):
      d = {}
   g = d.setdefault(_geraet_schluessel(co), {})
   e = g.setdefault(str(int(platz)), {})
   if akku is not None:
      e["akku"] = akku
   if angelernt is not None:
      e["angelernt"] = datetime.datetime.now().isoformat(timespec="seconds") if angelernt else ""
   if not e.get("akku") and not e.get("angelernt"):
      g.pop(str(int(platz)), None)
   os.makedirs(os.path.dirname(p), exist_ok=True)
   tmp = p + ".neu"
   with open(tmp, "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(tmp, p)


def automatik_an():
   """True, wenn erkannte Akkus automatisch an Kanal 1 vorgewählt werden (ab Werk an).
   True if recognised batteries are preselected on channel 1 automatically (on by default)."""
   from .alcconfig import ALCCONFIG
   try:
      w = ALCCONFIG.get("pyalc7t", "transponder_automatik")
   except Exception:
      w = None
   return True if w is None else bool(w)


def akku_erkannt(geraet, platz):
   """GUI-Thread: der aktive Akku des Geräts hat gewechselt (Transponder erkannt oder am Gerät gewählt). Ist dem
   Platz ein Akku zugeordnet, wird er an Kanal 1 vorgewählt – nur wenn dort keine Aufzeichnung läuft.
   GUI thread: the active battery changed; preselect the mapped battery on channel 1 unless a recording runs."""
   co = geraet.commobject
   e = zuordnungen(co).get(int(platz), {})
   nr = e.get("akku", "")
   geraet.transponder_platz = int(platz)
   if not nr or not automatik_an():
      return False
   k = geraet.kanaele.get(1) if isinstance(geraet.kanaele, dict) else None
   if k is None or getattr(k, "Aufz", False) or k.akku_nr == nr:
      return False
   k.akku_nr = nr
   k.akku_anzeige = nr
   k.Beschreibung = "Akku %s" % nr
   try:
      k.show_conf()
   except Exception:
      pass
   try:
      from .akkudb import ereignis
      ereignis(nr, k.kanalnummer, "info", "Am %s erkannt (Datenbankplatz %d) und an Kanal 1 vorgewählt" % (
         geraet.name, int(platz) + 1))
   except Exception:
      pass
   try:
      geraet.show_message("Akku %s erkannt (Platz %d) – an Kanal 1 vorgewählt" % (nr, int(platz) + 1))
   except Exception:
      pass
   return True


class TransponderDialog(QtWidgets.QDialog):
   """Dialog, der den aktiven Akku liest/setzt, Datenbankplätze eigenen Akkus zuordnet und Transponder anlernt/löscht.
   dialog that reads/sets the active battery, maps slots to own batteries and learns/deletes transponders."""

   SPALTEN = ["Platz", "Name im Gerät", "Akku (App)", "Transponder"]

   def __init__(self, geraet):
      """Baut Tabelle der 40 Datenbankplätze und Knöpfe auf und liest gleich den aktiven Akku.
      builds the table of the 40 database slots and buttons and reads the active battery right away."""
      super().__init__(geraet.ui)
      self.geraet = geraet
      self.co = geraet.commobject
      self.namen = {}
      self.setWindowTitle("Transponder und aktiver Akku – %s" % geraet.name)
      lay = QtWidgets.QVBoxLayout(self)
      hinweis = QtWidgets.QLabel(
         "Das Gerät erkennt einen angelernten Akku beim Einlegen und macht seinen Datenbankplatz zum aktiven Akku. "
         "Eine eigene Transponderkennung gibt das Protokoll nicht aus – die App liest den aktiven Platz und wählt den "
         "zugeordneten Akku an Kanal 1 vor.")
      hinweis.setWordWrap(True); lay.addWidget(hinweis)
      self.aktiv = QtWidgets.QLabel("Aktiver Akku: noch nicht gelesen")
      f = self.aktiv.font(); f.setBold(True); self.aktiv.setFont(f)
      lay.addWidget(self.aktiv)
      self.tab = QtWidgets.QTableWidget(40, len(self.SPALTEN))
      self.tab.setHorizontalHeaderLabels(self.SPALTEN)
      self.tab.verticalHeader().setVisible(False)
      self.tab.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
      self.tab.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
      self.tab.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
      self.tab.horizontalHeader().setStretchLastSection(True)
      lay.addWidget(self.tab)
      self.auto = QtWidgets.QCheckBox("Erkannten Akku automatisch an Kanal 1 vorwählen")
      self.auto.setChecked(automatik_an()); self.auto.toggled.connect(self._auto)
      lay.addWidget(self.auto)
      k1 = QtWidgets.QHBoxLayout()
      for text, fn in (("Aktiven Akku lesen", self.aktiv_lesen), ("Namen aus dem Gerät lesen", self.namen_lesen),
                       ("Akku zuordnen …", self.zuordnen), ("Zuordnung lösen", self.loesen)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); k1.addWidget(b)
      k1.addStretch(1)
      lay.addLayout(k1)
      k2 = QtWidgets.QHBoxLayout()
      for text, fn in (("Als aktiven Akku setzen", self.aktiv_setzen), ("Transponder anlernen …", self.anlernen),
                       ("Transponder im Gerät löschen …", self.loeschen)):
         b = QtWidgets.QPushButton(text); b.clicked.connect(fn); k2.addWidget(b)
      k2.addStretch(1)
      zu = QtWidgets.QPushButton("Schließen"); zu.clicked.connect(self.accept); k2.addWidget(zu)
      lay.addLayout(k2)
      self.status = QtWidgets.QLabel(); self.status.setStyleSheet("color: gray"); self.status.setWordWrap(True)
      lay.addWidget(self.status)
      grund = _gesperrt(geraet, "transponder")
      from . import texte as _T
      self.status.setText((_T.uebersetzen("Anlernen, Löschen und Setzen: %s Lesen und Zuordnen gehen sofort.") %
                           _T.uebersetzen(grund))
                          if grund else "")
      self.resize(720, 640)
      self._fuellen()
      QtCore.QTimer.singleShot(0, self.aktiv_lesen)

   def _auto(self, an):
      """Schalter „automatisch vorwählen“ speichern. / stores the "preselect automatically" switch."""
      from .alcconfig import ALCCONFIG
      try:
         ALCCONFIG.put("pyalc7t", "transponder_automatik", bool(an)); ALCCONFIG.save()
      except Exception:
         pass

   def _fuellen(self):
      """Tabelle aus Gerätenamen und Zuordnungen füllen, aktiven Platz fett. / fills the table, active slot in bold."""
      z = zuordnungen(self.co)
      aktiv = getattr(self.geraet, "transponder_platz", None)
      for r in range(40):
         e = z.get(r, {})
         werte = [str(r + 1), self.namen.get(r, ""), e.get("akku", ""),
                  ("angelernt %s" % e["angelernt"][:10]) if e.get("angelernt") else ""]
         for c, w in enumerate(werte):
            it = QtWidgets.QTableWidgetItem(w)
            if r == aktiv:
               f = it.font(); f.setBold(True); it.setFont(f)
            self.tab.setItem(r, c, it)

   def _platz(self):
      """Gewählter Platz (0-basiert) oder None mit Hinweis. / selected slot (0-based) or None with a hint."""
      r = self.tab.currentRow()
      if r < 0:
         QtWidgets.QMessageBox.information(self, "Transponder", "Bitte zuerst einen Platz in der Liste wählen.")
         return None
      return r

   def aktiv_lesen(self):
      """Aktiven Datenbankplatz mit „n“ lesen und mit dem zugeordneten Akku anzeigen.
      reads the active database slot with "n" and shows it with the mapped battery."""
      from .geraetefunktionen import _job

      def fertig(p):
         """Ergebnis anzeigen und die Zeile wählen (GUI-Thread). / shows the result and selects the row (GUI thread)."""
         self.geraet.transponder_platz = p
         nr = zuordnungen(self.co).get(p, {}).get("akku", "")
         # Mac-App 0.9.3: Teile einzeln übersetzen / translate the parts one by one
         from . import texte as _T
         _u = _T.uebersetzen
         self.aktiv.setText(_u("Aktiver Akku: Platz %d%s%s") % (
            p + 1, (" „%s“" % self.namen[p]) if self.namen.get(p) else "",
            (" " + _u("→ Akku %s") % nr) if nr else " " + _u("(keinem Akku zugeordnet)")))
         self._fuellen()
         self.tab.selectRow(p)
      _job(self.geraet, "Lese aktiven Akku", self.co.aktiver_akku_lesen, fertig, self)

   def namen_lesen(self):
      """Namen aller 40 Plätze aus der Akku-Datenbank des Geräts lesen. / reads the names of all 40 slots from the device."""
      from .geraetefunktionen import _job

      def fertig(liste):
         self.namen = {e.platz: e.name or "" for e in liste}
         self._fuellen()
      _job(self.geraet, "Lese Akku-Datenbank des Geräts", lambda: [self.co.db_lesen(p) for p in range(40)], fertig, self)

   def zuordnen(self):
      """Gewähltem Platz einen Akku der App zuordnen; ist er gerade aktiv, gleich vorwählen.
      maps an app battery to the selected slot; if the slot is active, preselect it right away."""
      p = self._platz()
      if p is None:
         return
      from . import akkudb
      alt = zuordnungen(self.co).get(p, {}).get("akku", "")
      nr = akkudb.akku_waehlen(self, "Akku zuordnen", "Welcher Akku gehört zu Datenbankplatz %d?" % (p + 1), alt)
      if not nr:
         return
      zuordnung_setzen(self.co, p, akku=nr)
      self._fuellen()
      if getattr(self.geraet, "transponder_platz", None) == p:
         akku_erkannt(self.geraet, p)

   def loesen(self):
      """Akku-Zuordnung des gewählten Platzes lösen. / removes the battery mapping of the selected slot."""
      p = self._platz()
      if p is not None:
         zuordnung_setzen(self.co, p, akku="")
         self._fuellen()

   def aktiv_setzen(self):
      """Gewählten Platz nach Freigabe als aktiven Akku setzen und zur Kontrolle zurücklesen.
      sets the selected slot as active battery after unlock and reads it back to verify."""
      p = self._platz()
      if p is None or not _freigabe_erfragen(self, self.geraet, "transponder", "Aktiven Akku setzen"):
         return
      from .geraetefunktionen import _job

      def arbeit():
         self.co.aktiven_akku_setzen(p)
         return self.co.aktiver_akku_lesen()

      def fertig(neu):
         """Zurückgelesenen Platz übernehmen und Akku vorwählen. / takes the slot read back and preselects the battery."""
         self.geraet.transponder_platz = neu
         self.status.setText("Aktiver Akku: Platz %d." % (neu + 1))
         self._fuellen()
         akku_erkannt(self.geraet, neu)
      _job(self.geraet, "Setze aktiven Akku", arbeit, fertig, self)

   def anlernen(self):
      """Transponder für den gewählten Platz anlernen (Freigabe, Rückfrage, Warnung beim Ersetzen).
      learns a transponder for the selected slot (unlock, confirmation, warning when replacing)."""
      p = self._platz()
      if p is None or not _freigabe_erfragen(self, self.geraet, "transponder", "Transponder anlernen"):
         return
      e = zuordnungen(self.co).get(p, {})
      frage = "Transponder für Datenbankplatz %d anlernen?\n\nDen Akku mit Transponder jetzt in Kanal 1 einlegen." % (p + 1)
      if e.get("angelernt"):
         frage += "\n\nAchtung: Für diesen Platz wurde schon am %s ein Transponder angelernt – er wird ersetzt." % e["angelernt"][:10]
      if QtWidgets.QMessageBox.question(self, "Transponder anlernen", frage) != QtWidgets.QMessageBox.Yes:
         return
      self._k(p, True)

   def loeschen(self):
      """Transponder-Zuordnung des Platzes im Gerät löschen (Freigabe und Rückfrage).
      deletes the transponder mapping of the slot in the device (unlock and confirmation)."""
      p = self._platz()
      if p is None or not _freigabe_erfragen(self, self.geraet, "transponder", "Transponder löschen"):
         return
      if QtWidgets.QMessageBox.question(self, "Transponder löschen",
                                        "Transponder-Zuordnung von Datenbankplatz %d im Gerät löschen?" % (p + 1)) != QtWidgets.QMessageBox.Yes:
         return
      self._k(p, False)

   def _k(self, p, anlernen):
      """Befehl „K“ (anlernen bzw. löschen) im Gerätethread senden. / sends command "K" (learn or delete) in the device thread."""
      from .geraetefunktionen import _job

      def fertig(_):
         """Ergebnis vermerken; das Gerät bestätigt nicht, daher Hinweis zum Prüfen am Gerät.
         records the result; the device gives no confirmation, so the user is asked to check on the device."""
         zuordnung_setzen(self.co, p, angelernt=anlernen)
         self.status.setText("Platz %d: Transponder %s. (Das Gerät beschreibt seine Antwort nicht – bitte am Gerät prüfen.)" % (
            p + 1, "angelernt" if anlernen else "gelöscht"))
         self._fuellen()
      _job(self.geraet, "Transponder %s" % ("anlernen" if anlernen else "löschen"),
           lambda: self.co.transponder(p, anlernen), fertig, self)


def menue_punkte(geraet):
   """Menüpunkte für geraetefunktionen.menue, nur für Fähigkeiten, die Treiber und Gerät haben.
   menu entries for geraetefunktionen.menue, only for abilities the driver and device have."""
   from . import texte as _T          # Mac-App 0.9.3: Beschriftungen aus dem Katalog / labels from the catalogue
   b = geraet.commobject.b
   p = []
   if b.kann("echtzeituhr") and hasattr(geraet.commobject, "uhr_lesen"):
      p.append((_T.t("desktop093.menue_uhr"), lambda: UhrDialog(geraet).exec()))
   if b.kann("transponder") and hasattr(geraet.commobject, "aktiver_akku_lesen"):
      p.append((_T.t("desktop093.menue_transponder"), lambda: TransponderDialog(geraet).exec()))
   return p
