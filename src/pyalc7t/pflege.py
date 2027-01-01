# -*- coding: utf-8 -*-
# Mac-App: Pflegeempfehlungen aus der Gesundheitsauswertung und Pflegeketten
# (mehrere Geräteprogramme nacheinander, z. B. Auffrischen → Zyklus), gesteuert von der App.
# Mac app: care recommendations from the health evaluation and care chains
# (several charger programs in a row, e.g. refresh → cycle), driven by the app.
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import os
import copy
import json
import datetime
# Mac-App 0.7.0: ohne Qt (Dienst, Ladelotse) nur Platzhalter – die Empfehlung arbeitet auch ohne Bildschirm
# without Qt (service, charging pilot) only placeholders – the recommendation also works headless
if os.environ.get("AKKUWERKZEUG_OHNE_QT") == "1":
   from .qtersatz import QtCore, QtWidgets
else:
   try:
      from PySide6 import QtCore, QtWidgets
   except ImportError:
      from .qtersatz import QtCore, QtWidgets
from .alccore import *
from . import empfehlung as EMP
from . import plattform
# Mac-App 0.9.3.1: alle Texte aus dem Katalog [c_pflege] (texte/*/code0931_kern_lsd.toml); Empfehlung, Logbuch und
# Mitteilungen bleiben deutsch (_de, Übersetzung bei der Anzeige), Dialoge in der Desktop-Sprache (_tx).
# 0.9.3.1: all texts from the catalogue [c_pflege]; recommendation, log book and notifications stay German (_de,
# translated on display), dialogs in the desktop language (_tx).
from . import texte as _T


def _de(schluessel):
   """Deutsche %-Vorlage eines Katalogschlüssels (gespeicherte Texte). / German %-template (stored texts)."""
   return _T.t("c_pflege." + schluessel, "de")


def _tx(schluessel):
   """Katalogtext in der Desktop-Sprache. / catalogue text in the desktop language."""
   return _T.t("c_pflege." + schluessel)


# deutsche Programmnamen (Logbuch; Anzeige über _T.uebersetzen) / German program names (log; display translated)
NAME = {PROG_LADEN: _de("prog_laden"), PROG_ENTLADEN: _de("prog_entladen"), PROG_ENTLADEN_LADEN: _de("prog_entladen_laden"),
        PROG_TEST: _de("prog_test"), PROG_ZYKLISCH: _de("prog_zyklus"), PROG_REFRESH: _de("prog_auffrischen")}


def _z(x, n=3):
   return ("%.*f" % (n, x)).replace(".", ",")


# --------------------------------------------------------------------------- Empfehlung
def empfehlung(nummer, bewertung=None):
   """Pflegeempfehlung für einen Akku aus seiner Gesundheitsbewertung ableiten.
   Derive a care recommendation for a battery from its health evaluation.
   dict(kette=[Programme], titel, gruende=[...], ladegrenze=None|'normal', hinweise=[...], aussortieren=bool)"""
   from . import gesundheit as GES
   from .akkudb import akku, db
   a = akku(nummer)
   e = bewertung or GES.bewerten(nummer)
   fl = e.get("flags", set())
   fam = e.get("familie") or (EMP.familie(a) if a is not None and a["vname"] else "nimh")
   # Titel, Gründe und Hinweise deutsch (erinnerung.py und html() übersetzen) / German (translated on display)
   erg = dict(kette=[], titel=_de("keine_pflege"), gruende=[], ladegrenze=None, hinweise=[], aussortieren=False, familie=fam)
   if a is None:
      return erg
   # schon gepflegt und trotzdem schlecht? / already cared for and still bad?
   with db() as c:
      pfl = c.execute("SELECT zeit, text FROM logbuch WHERE nummer=? AND art='pflege' AND text LIKE 'Pflege beendet%' "
                      "ORDER BY id DESC LIMIT 1", (nummer,)).fetchone()
   gepflegt = pfl is not None
   schwach = {"r_hoch", "strom", "einbruch", "frueh_voll"} & fl
   if fam == "li":
      # Mac-App 3.0: Lithium – keine Zyklen, kein Auffrischen; nur testen und richtig lagern
      # lithium – no cycling, no refresh; only test and store correctly
      if not e.get("vorgaenge") or "nie_gemessen" in fl or {"kap_schlecht", "kap_schwach", "kap_sinkt"} & fl:
         erg.update(kette=[PROG_TEST], titel=_de("kap_messen"), gruende=[_de("kap_pruefen")])
      if gepflegt is False and ("kap_schlecht" in fl or "r_hoch" in fl):
         erg.update(titel=_de("aussortieren_erwaegen"), aussortieren=True, gruende=[_de("li_nicht_regenerieren")])
      erg["hinweise"].append(_de("li_hinweis"))
      return erg
   if fam == "blei":
      if not e.get("vorgaenge") or "nie_gemessen" in fl:
         erg.update(kette=[PROG_TEST], titel=_de("kap_messen"), gruende=[_de("noch_keine_messung")])
      erg["hinweise"].append(_de("blei_hinweis"))
      return erg
   if gepflegt and ("kap_schlecht" in fl or "r_hoch" in fl):
      erg.update(titel=_de("aussortieren_empfohlen"), aussortieren=True,
                 gruende=[_de("trotz_pflege") % (pfl["zeit"][:10], _de("zu_wenig_kap") if "kap_schlecht" in fl
                                                 else _de("zu_hoher_ri"))])
   elif schwach or ("kap_schlecht" in fl):
      erg.update(kette=[PROG_REFRESH, PROG_ZYKLISCH], titel=_de("auffrischen_regenerieren"))
      erg["gruende"] = [_de("g_" + f) for f in ("r_hoch", "strom", "einbruch", "frueh_voll", "kap_schlecht") if f in fl]
   elif {"kap_schwach", "kap_sinkt", "r_erhoeht"} & fl:
      erg.update(kette=[PROG_ZYKLISCH], titel=_de("regenerieren"))
      erg["gruende"] = [_de("g_" + f) for f in ("kap_schwach", "kap_sinkt", "r_erhoeht") if f in fl]
   elif "nie_gemessen" in fl or not e.get("vorgaenge"):
      erg.update(kette=[PROG_TEST], titel=_de("kap_messen_test"), gruende=[_de("noch_keine_messung")])
   elif "memory" in fl:
      erg.update(kette=[PROG_ENTLADEN_LADEN], titel=_de("nicd_entladen"), gruende=[_de("nicd_memory")])
   elif fam == "nimh":
      # gelagerte NiMH: Messung älter als ein halbes Jahr? / stored NiMH: measurement older than six months?
      kap = e.get("kapazitaeten") or []
      try:
         alt = kap and (datetime.datetime.now() - datetime.datetime.strptime(kap[-1][0], "%Y-%m-%d %H:%M")).days > 180
      except (ValueError, TypeError, IndexError):
         alt = False
      if alt:
         erg.update(kette=[PROG_TEST], titel=_de("kap_neu_messen"), gruende=[_de("messung_alt")])
   # Ladestrom begrenzen (geschwächte Akkus nicht schnell laden)
   # limit charge current (do not fast-charge weakened batteries)
   if schwach or {"r_erhoeht", "ladefaktor", "spannung_schnell", "kap_schlecht"} & fl:
      erg["ladegrenze"] = "normal"
      erg["hinweise"].append(_de("nicht_schnell"))
   if fam == "nicd":
      erg["hinweise"].append(_de("nicd_hinweis"))
   else:
      erg["hinweise"].append(_de("nimh_hinweis"))
   if PROG_REFRESH in erg["kette"]:
      erg["hinweise"].append(_de("kontakte"))
   return erg


def ladegrenze(nummer):
   """'normal', wenn der Akku nicht schnell geladen werden sollte, sonst None (mit Zwischenspeicher).
   'normal' if the battery should not be fast-charged, else None (cached)."""
   try:
      from . import gesundheit as GES
      st, wort, farbe, e = GES.kurzbewertung(nummer)
      return empfehlung(nummer, e)["ladegrenze"] if e else None
   except Exception:
      _plog.debug("ladegrenze: Ladegrenze unbekannt", exc_info=True)
      return None


def html(nummer, bewertung=None):
   """Pflegeempfehlung (und laufende Pflege) als HTML-Absatz für Dialoge.
   Care recommendation (and running care) as HTML for dialogs."""
   # Mac-App 0.9.3 (fünfter Windows-Test): alle Teile in der Programmsprache (Katalog [vm093e]); Deutsch unverändert
   # 0.9.3 (fifth Windows test): all parts in the program language (catalogue [vm093e]); German unchanged
   from . import texte as _T
   tr = _T.uebersetzen
   p = empfehlung(nummer, bewertung)
   z = ["<p style='margin:8px 0 2px 0'><b>%s</b>" % (_tx("html_pflege") % tr(p["titel"]))]
   if p["kette"]:
      z.append(" – " + " → ".join(tr(NAME[x]) for x in p["kette"]))
   z.append("</p>")
   if p["gruende"]:
      z.append("<p style='margin:0;color:gray'>%s</p>" % (_tx("html_grund") % "; ".join(tr(g) for g in p["gruende"])))
   if p["aussortieren"]:
      z.append("<p style='margin:2px 0;color:#d22'>%s</p>" % _tx("html_aussortieren"))
   if p["hinweise"]:
      z.append("<ul style='margin-top:2px'>" + "".join("<li>%s</li>" % tr(h) for h in p["hinweise"]) + "</ul>")
   lauf = laufende_pflege(nummer)
   if lauf:
      z.append("<p style='color:#36c'><b>%s</b> %s</p>" % (
         _tx("html_laeuft") % tr(titel(lauf["kanal"])),
         _tx("html_schritt") % (lauf["schritt"] + 1, len(lauf["kette"]), tr(NAME[lauf["kette"][lauf["schritt"]]]))))
   return "".join(z)


# --------------------------------------------------------------------------- Zustand (je Kanal)
def _pfad(kanal):
   return os.path.join(plattform.daten_ordner(), "pflege_kanal%d.json" % kanal)   # Mac-App: Datenordner je System / per-OS data folder


_ZUSTAND_CACHE = {}


def zustand(kanal):
   """Gespeicherten Pflegezustand eines Kanals lesen (Kopie) oder None.
   Read the stored care state of a channel (a copy) or None."""
   # Mac-App 0.4.0: nur neu lesen, wenn sich die Datei geändert hat (wird je Kachel und Sekunde gefragt)
   # re-read only when the file changed (asked per tile and second)
   p = _pfad(kanal)
   try:
      st = os.stat(p)
   except OSError:
      _ZUSTAND_CACHE.pop(p, None)
      return None
   merk = (st.st_mtime_ns, st.st_size)
   z = _ZUSTAND_CACHE.get(p)
   if z and z[0] == merk:
      return copy.deepcopy(z[1])
   try:
      with open(p) as f:
         d = json.load(f)
   except Exception:
      return None
   _ZUSTAND_CACHE[p] = (merk, d)
   return copy.deepcopy(d)


def _sichern(d):
   """Pflegezustand atomar schreiben (erst .neu, dann umbenennen). / Write care state atomically (.neu, then rename)."""
   p = _pfad(d["kanal"])
   with open(p + ".neu", "w") as f:
      json.dump(d, f)
   os.replace(p + ".neu", p)


def _entfernen(kanal):
   """Pflegezustand eines Kanals löschen. / Delete a channel's care state."""
   try:
      os.remove(_pfad(kanal))
   except OSError:
      pass


def _haupt(kanal=None):
   """Mac-App 3.0: Hauptobjekt (alle Kanäle aller Geräte, Schlüssel wie geraet.schluessel).
   main object (all channels of all devices)."""
   try:
      from .akkudb import _ALC
      if _ALC[0] is not None:
         return _ALC[0]
   except Exception:
      pass
   return kanal.alc7t if kanal is not None else None


def _schluessel_liste():
   h = _haupt()
   return sorted(h.kanaele) if h is not None and getattr(h, "kanaele", None) else [1, 2, 3, 4]


def titel(schluessel):
   """Anzeigename eines Kanals (Ersatz deutsch „Kanal n“, steht auch im Logbuch).
   Display name of a channel (fallback German "Kanal n", also used in the log book)."""
   h = _haupt()
   kan = h.kanaele.get(schluessel) if h is not None else None
   return getattr(kan, "titel", None) or (_T.t("c_alckanal.kanal_n", "de") % schluessel)


def laufende_pflege(nummer):
   """Laufende Pflege dieses Akkus auf irgendeinem Kanal oder None. / Running care of this battery on any channel, or None."""
   for k in _schluessel_liste():
      d = zustand(k)
      if d and d.get("nummer") == nummer:
         return d
   return None


def text_fuer_kachel(kanal):
   """Kurzzeile zur laufenden Pflege für die Kanalkachel. / Short line about running care for the channel tile."""
   d = zustand(kanal)
   if not d:
      return ""
   return _tx("kachel") % (d["nummer"], d["schritt"] + 1, len(d["kette"]), _T.uebersetzen(NAME[d["kette"][d["schritt"]]]))


# --------------------------------------------------------------------------- Ablauf
def _mitteilung(titel, text):
   """Systemmitteilung zeigen, Fehler still schlucken. / Show a system notification, silently ignoring errors."""
   try:
      from .kachel import mitteilung
      mitteilung(titel, text, "fehler")
   except Exception:
      _plog.debug("_mitteilung: Mitteilung", exc_info=True)


def starten(alc7t, kanalnr, nummer, kette, profil=None, fertig=None):
   """Pflegekette auf einem Kanal beginnen (GUI-Thread). / Start a care chain on a channel (GUI thread)."""
   from .akkudb import ereignis, gemessene_kapazitaet
   g, _ = gemessene_kapazitaet(nummer)
   d = dict(kanal=kanalnr, nummer=nummer, kette=list(kette), schritt=0, profil=profil,
            kap_vorher=g, beginn=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
   _sichern(d)
   ablauf = " → ".join(NAME[x] for x in kette)
   if g:
      ereignis(nummer, kanalnr, "pflege", _de("lb_begonnen_kap") % (titel(kanalnr), ablauf, _z(g)))
   else:
      ereignis(nummer, kanalnr, "pflege", _de("lb_begonnen") % (titel(kanalnr), ablauf))
   _schritt_starten(alc7t, d, fertig)


def abbrechen(kanalnr, grund=None):
   """Pflege beenden und den Grund (deutsch, Vorgabe „von Hand abgebrochen“) ins Logbuch schreiben.
   Stop care and log the reason (German, default "cancelled by hand")."""
   from .akkudb import ereignis
   grund = _de("von_hand") if grund is None else grund
   d = zustand(kanalnr)
   if not d:
      return
   _entfernen(kanalnr)
   ereignis(d["nummer"], kanalnr, "pflege", _de("lb_abbruch") % (
      grund, d["schritt"] + 1, len(d["kette"]), NAME[d["kette"][d["schritt"]]]))


def _schritt_starten(alc7t, d, fertig=None):
   """Aktuellen Schritt der Kette starten: Kanal ggf. stoppen, programmieren, Programm wählen, starten.
   Jeder Geräteschritt ist asynchron, daher die Kette verschachtelter Rückruffunktionen.
   Start the current chain step: stop the channel if needed, program it, select the program, start.
   Each device step is asynchronous, hence the chain of nested callbacks."""
   from .akkudb import akku, ereignis
   k = alc7t.kanaele[d["kanal"]]
   a = akku(d["nummer"])
   prog = d["kette"][d["schritt"]]
   if a is None or a["vname"] is None:
      abbrechen(d["kanal"], _de("fehlt_akku")); return
   e = EMP.empfehlen(a, k.schluessel, alc7t, d.get("profil"))
   config = {'AKTyp': a["akkutyp"], 'AnzZellen': a["zellen"], 'CNenn': a["cnenn"],
             'ILad': e["ilad"], 'IEntl': e["ientl"], 'Beschreibung': ""}
   nr = d["nummer"]

   def ende(ok, text):
      """Abschluß des Startversuchs: bei Fehler abbrechen und melden. / End of start attempt: abort and notify on error."""
      if not ok:
         abbrechen(d["kanal"], _de("abgebrochen_grund") % text)
         _mitteilung(_de("mt_abgebrochen"), _de("mt_abgebrochen_text") % (nr, titel(d["kanal"]), text))
      if fertig:
         fertig(ok, text)

   def gestartet(ok):
      """Rückruf nach dem Start: Schritt protokollieren. / Callback after start: log the step."""
      if not ok:
         ende(False, _de("start_fehl") % NAME[prog]); return
      ereignis(nr, k.schluessel, "pflege", _de("lb_schritt_start") % (
         d["schritt"] + 1, len(d["kette"]), NAME[prog], _z(e["ilad"]), _z(e["ientl"])))
      ende(True, _de("schritt_laeuft") % (d["schritt"] + 1, len(d["kette"]), NAME[prog]))

   def start():
      """Akku am Kanal vermerken und Programm starten. / Mark the battery on the channel and start the program."""
      k.Beschreibung = _T.t("c_pflege.beschreibung", "de") % nr
      k.akku_anzeige = nr
      k.akku_nr = nr
      k.von_app = True
      k.show_conf()
      if not k.do_start(gestartet):
         ende(False, _de("start_abgelehnt"))

   def nach_programm(ok):
      start() if ok else ende(False, _de("nicht_einstellbar"))

   def nach_konfig(ok):
      """Nach dem Programmieren: Programm wählen (Laden ist Vorgabe). / After programming: select program (charge is default)."""
      if not ok:
         ende(False, _de("programmieren_fehl")); return
      if prog != PROG_LADEN:
         if not k.do_config_program(prog, nach_programm):
            ende(False, _de("nicht_einstellbar"))
      else:
         start()

   def programmieren(ok=True):
      """Akkudaten zum Kanal schicken. / Send battery data to the channel."""
      if not ok:
         ende(False, _de("nicht_beendet")); return
      if not k.kanal_programmieren(config, nach_konfig):
         ende(False, _de("programmieren_fehl"))

   if k.KanStatus == KSTAT_AKTIV:
      # Mac-App 0.9.3.1 (dritter Windows-Test): eigener Stopp der Pflege – das Ende des alten Laufs ist kein
      # „von Hand“-Abbruch dieser Kette / own stop of the care chain – the old run's end does not abort this chain
      k._pflege_stopp = True
      if not k.do_stop(programmieren):
         k._pflege_stopp = False
         ende(False, _de("nicht_beendet"))
   else:
      programmieren()


def schritt_fertig(kanal, ergebnis):
   """Vom Kanal (GUI-Thread) aufgerufen, wenn eine Aufzeichnung endet: nächster Schritt oder Abschluß.
   Called by the channel (GUI thread) when a recording ends: next step or finish."""
   from .akkudb import ereignis, gemessene_kapazitaet
   d = zustand(kanal.schluessel)
   if not d:
      return
   prog = d["kette"][d["schritt"]]
   if ergebnis.startswith("Abbruch") or ergebnis.startswith("von Hand"):
      abbrechen(kanal.schluessel, _de("abgebrochen_grund") % ergebnis)
      _mitteilung(_de("mt_abgebrochen"), _de("mt_abbruch_bei") % (d["nummer"], titel(d["kanal"]), ergebnis, NAME[prog]))
      return
   ereignis(d["nummer"], kanal.schluessel, "pflege", _de("lb_schritt_ende") % (
      d["schritt"] + 1, len(d["kette"]), NAME[prog], ergebnis))
   d["schritt"] += 1
   if d["schritt"] < len(d["kette"]):
      _sichern(d)
      _mitteilung(_de("mt_pflege"), _de("mt_weiter") % (d["nummer"], NAME[prog], NAME[d["kette"][d["schritt"]]]))
      alc7t = _haupt(kanal)
      # DE: 5 s Pause, damit das Gerät den Kanal sauber abgeschlossen hat
      # EN: 5 s pause so the charger has cleanly finished the channel
      QtCore.QTimer.singleShot(5000, lambda: _schritt_starten(alc7t, d))
      return
   # fertig: vorher/nachher vergleichen / done: compare before/after
   _entfernen(kanal.schluessel)
   g, _ = gemessene_kapazitaet(d["nummer"])
   vorher = d.get("kap_vorher")
   if g and vorher:
      vergl = _de("kap_vergleich") % (_z(vorher), _z(g), round(100 * (g - vorher) / vorher))
   elif g:
      vergl = _de("kap_jetzt") % _z(g)
   else:
      vergl = _de("keine_kap_messung")
   ereignis(d["nummer"], kanal.schluessel, "pflege", _de("lb_beendet") % (" → ".join(NAME[x] for x in d["kette"]), vergl))
   _mitteilung(_de("mt_fertig"), _T.t("c_lsd.mt_akku", "de") % (d["nummer"], vergl))
   try:
      from . import gesundheit as GES
      GES._cache.pop(d["nummer"], None)
   except Exception:
      pass


def nach_neustart(kanal):
   """GUI-Thread: Pflege war unterbrochen (App zu, Kanal läuft nicht mehr) – fortsetzen?
   GUI thread: care was interrupted (app closed, channel idle) – ask whether to resume."""
   d = zustand(kanal.schluessel)
   if not d or getattr(kanal, _T.kennung("Aufz"), False) or getattr(kanal, "_pflege_gefragt", False):
      return
   kanal._pflege_gefragt = True
   prog = d["kette"][d["schritt"]]
   box = QtWidgets.QMessageBox(kanal.kwidget.window())
   box.setIcon(QtWidgets.QMessageBox.Question)
   box.setWindowTitle(_tx("fortsetzen_titel") % kanal.titel)
   box.setText(_tx("fortsetzen_text") % (d["nummer"], kanal.titel, d["schritt"] + 1, len(d["kette"]),
                                         _T.uebersetzen(NAME[prog])))
   neu = box.addButton(_tx("neu_starten") % (d["schritt"] + 1), QtWidgets.QMessageBox.YesRole)
   weiter = None
   if d["schritt"] + 1 < len(d["kette"]):
      weiter = box.addButton(_tx("weitermachen") % (d["schritt"] + 2), QtWidgets.QMessageBox.ActionRole)
   stop = box.addButton(_tx("abbrechen_knopf"), QtWidgets.QMessageBox.NoRole)
   box.exec()
   b = box.clickedButton()
   if b == neu:
      _schritt_starten(_haupt(kanal), d)
   elif weiter is not None and b == weiter:
      d["schritt"] += 1; _sichern(d); _schritt_starten(_haupt(kanal), d)
   else:
      abbrechen(kanal.schluessel, _de("nach_neustart"))


# --------------------------------------------------------------------------- Startdialog
class PflegeStart(QtWidgets.QDialog):
   """Dialog zum Starten einer Pflegekette (Ablauf, Ströme, Kanal).
   Dialog for starting a care chain (sequence, currents, channel)."""
   def __init__(self, nummer, alc7t, parent=None):
      """Dialog mit Empfehlung als Vorauswahl aufbauen. / Build the dialog with the recommendation preselected."""
      super().__init__(parent)
      from .akkudb import akku
      self.nummer = nummer; self.alc7t = alc7t
      self.setWindowTitle(_tx("dlg_titel") % nummer)
      self.a = akku(nummer)
      p = empfehlung(nummer)
      lay = QtWidgets.QVBoxLayout(self)
      kopf = QtWidgets.QLabel(html(nummer)); kopf.setWordWrap(True); kopf.setMinimumWidth(520)
      lay.addWidget(kopf)
      form = QtWidgets.QFormLayout()
      form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)  # Mac: Felder sonst schmal
      self.kette = QtWidgets.QComboBox()
      angebote = []
      if p["kette"]:
         angebote.append((_tx("empfehlung") % " → ".join(_T.uebersetzen(NAME[x]) for x in p["kette"]), p["kette"]))
      fam = p["familie"]
      if fam not in ("blei", "li"):
         angebote += [(_tx("k_auffrischen_zyklus"), [PROG_REFRESH, PROG_ZYKLISCH]),
                      (_tx("k_auffrischen_zyklus_test"), [PROG_REFRESH, PROG_ZYKLISCH, PROG_TEST]),
                      (_tx("prog_zyklus"), [PROG_ZYKLISCH]),
                      (_tx("prog_entladen_laden"), [PROG_ENTLADEN_LADEN]),
                      (_tx("k_entladen_laden_2"), [PROG_ENTLADEN_LADEN, PROG_ENTLADEN_LADEN]),
                      (_tx("k_test"), [PROG_TEST])]
      else:
         angebote += [(_tx("k_test"), [PROG_TEST])]
      for t, k in angebote:
         self.kette.addItem(t, k)
      form.addRow(_tx("ablauf"), self.kette)
      self.profil = QtWidgets.QComboBox()
      for key, name in EMP.PROFILE:
         if key in ("schnell", "maximal") and p["ladegrenze"]:
            continue
         self.profil.addItem(name, key)
      i = self.profil.findData(p["ladegrenze"] or (self.a["profil"] if self.a is not None and self.a["profil"] else "normal"))
      self.profil.setCurrentIndex(max(i, 0))
      form.addRow(_tx("stroeme"), self.profil)
      self.kanal = QtWidgets.QComboBox()
      for kn in _schluessel_liste():
         self.kanal.addItem(titel(kn), kn)
      try:
         bk = EMP.bester_kanal(self.a, alc7t, self.profil.currentData())
         if bk:
            self.kanal.setCurrentIndex(self.kanal.findData(bk if isinstance(bk, int) else bk[0]))
      except Exception:
         _plog.debug("PflegeStart.__init__: Kanalvorauswahl", exc_info=True)
      form.addRow(_tx("kanal"), self.kanal)
      lay.addLayout(form)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True); self.info.setStyleSheet("color: gray")
      lay.addWidget(self.info)
      self.kanal.currentIndexChanged.connect(self._info); self.profil.currentIndexChanged.connect(self._info)
      self._info()
      knoepfe = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      self.los = knoepfe.addButton(_tx("starten_knopf"), QtWidgets.QDialogButtonBox.AcceptRole)
      knoepfe.accepted.connect(self._starten); knoepfe.rejected.connect(self.reject)
      from .akkudb import hilfeknopf
      knoepfe.addButton(hilfeknopf(self, "pflege", _T.t("nav.hilfe")), QtWidgets.QDialogButtonBox.HelpRole)
      lay.addWidget(knoepfe)

   def _info(self, *a):
      """Ströme für Kanal und Profil anzeigen. / Show currents for channel and profile."""
      if self.a is None or self.a["vname"] is None:
         self.info.setText("<span style='color:#d22'>%s</span>" % _tx("kein_akkutyp")); return
      e = EMP.empfehlen(self.a, self.kanal.currentData(), self.alc7t, self.profil.currentData())
      t = _tx("info_stroeme") % (_z(e["ilad"], 2), _z(e["ientl"], 2), _T.uebersetzen(e["grund"]))
      if e["hinweise"]:
         t += "<br>" + "; ".join(_T.uebersetzen(h) for h in e["hinweise"])
      t += "<br>" + _tx("info_app")
      self.info.setText(t)

   def _starten(self):
      """Sicherheitsprüfungen (Verbindung, Kanal frei, Strom frei, ausgemustert), dann Pflege starten.
      Safety checks (connection, channel free, current available, retired), then start care."""
      if self.a is None or self.a["vname"] is None:
         return
      kn = self.kanal.currentData()
      k = self.alc7t.kanaele[kn]
      if k.alc7t.status != STAT_ENABLED:
         QtWidgets.QMessageBox.warning(self, _tx("mt_pflege"), _tx("keine_verbindung")); return
      if EMP.belegt(k):
         QtWidgets.QMessageBox.warning(self, _tx("mt_pflege"), _tx("belegt") % _T.uebersetzen(titel(kn))); return
      # DE: Mac-App 0.9.3.1: gemeinsame Endstufe – ist der Partner fertig, rückt dieser Kanal nie nach → Rückfrage,
      #     Partner beenden (Hinweis „Akku entnehmen“), dann starten. Lädt der Partner, wartet der Kanal im Gerät.
      # EN: 0.9.3.1: shared output stage – if the partner has finished this channel never moves up → question, end
      #     the partner (note "remove the battery"), then start. If the partner charges, the channel waits in the device.
      # Mac-App 0.9.3.1: offener Plan eines anderen Akkus auf diesem Kanal/Partner → Rückfrage / plan conflict
      from . import lotse_dialog as _LD
      if not _LD.plan_konflikt_fragen(self, k, self.nummer):
         return
      partner, part_art = EMP.ladeteil_lage(k)
      if part_art != "fertig":
         partner = None
      if zustand(kn):
         QtWidgets.QMessageBox.warning(self, _tx("mt_pflege"), _tx("laeuft_schon") % _T.uebersetzen(titel(kn))); return
      e = EMP.empfehlen(self.a, kn, self.alc7t, self.profil.currentData())
      if e["ilad"] < 0.05 or e["ientl"] < 0.05:
         QtWidgets.QMessageBox.warning(self, _tx("mt_pflege"), _tx("zu_wenig_strom") % _T.uebersetzen(titel(kn))); return
      if self.a["ausgemustert"] and QtWidgets.QMessageBox.question(self, _tx("mt_pflege"),
            _tx("ausgemustert_frage") % self.nummer) != QtWidgets.QMessageBox.Yes:
         return
      if partner is not None:
         from . import texte as _TX
         ptitel = getattr(partner, "titel", None) or _T.t("c_alckanal.kanal_n", "de") % partner.kanalnummer
         schl = "lotse_dlg.partner_frage" if partner.AkStatus == AKSTAT_AKKU_VOLL else "lotse_dlg.partner_frage_aktiv"
         if QtWidgets.QMessageBox.question(self, _tx("mt_pflege"), _TX.t(schl, titel=titel(kn), partner=ptitel)) \
               != QtWidgets.QMessageBox.Yes:
            return
         alc7t, nummer, kette, profil = self.alc7t, self.nummer, self.kette.currentData(), self.profil.currentData()
         eltern = self.parent()

         def nach_stopp(ok=True):
            """Nach dem Partner-Stopp Pflege starten und „Akku entnehmen“ zeigen, sonst warnen.
            after the partner stop start the care run and show "remove the battery", else warn."""
            if ok:
               starten(alc7t, kn, nummer, kette, profil)
               QtWidgets.QMessageBox.information(eltern, _tx("mt_pflege"), _TX.t("lotse_dlg.entnehmen", partner=ptitel))
            else:
               QtWidgets.QMessageBox.warning(eltern, _tx("mt_pflege"), _tx("nicht_beendet_partner") % ptitel)
         partner.do_stop(nach_stopp)
         self.accept()
         return
      starten(self.alc7t, kn, self.nummer, self.kette.currentData(), self.profil.currentData())
      self.accept()
