# -*- coding: utf-8 -*-
# Mac-App: Pflegeempfehlungen aus der Gesundheitsauswertung und Pflegeketten
# (mehrere Geräteprogramme nacheinander, z. B. Auffrischen → Zyklus), gesteuert von der App.
# Mac app: care recommendations from the health evaluation and care chains
# (several charger programs in a row, e.g. refresh → cycle), driven by the app.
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

NAME = {PROG_LADEN: "Laden", PROG_ENTLADEN: "Entladen", PROG_ENTLADEN_LADEN: "Entladen/Laden",
        PROG_TEST: "Test", PROG_ZYKLISCH: "Zyklus (Regenerieren)", PROG_REFRESH: "Auffrischen"}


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
   erg = dict(kette=[], titel="Keine Pflege nötig", gruende=[], ladegrenze=None, hinweise=[], aussortieren=False, familie=fam)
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
         erg.update(kette=[PROG_TEST], titel="Kapazität messen", gruende=["Kapazität prüfen"])
      if gepflegt is False and ("kap_schlecht" in fl or "r_hoch" in fl):
         erg.update(titel="Aussortieren erwägen", aussortieren=True,
                    gruende=["Lithium-Zellen lassen sich nicht regenerieren"])
      erg["hinweise"].append("Lithium-Akkus: keine Pflegezyklen, kein Auffrischen; zum Lagern auf 50–60 % laden "
                             "(am ALC 8500-2: Wartung bzw. „Maximale Ladung“ 50–60 %), kühl lagern.")
      return erg
   if fam == "blei":
      if not e.get("vorgaenge") or "nie_gemessen" in fl:
         erg.update(kette=[PROG_TEST], titel="Kapazität messen", gruende=["noch keine Kapazitätsmessung"])
      erg["hinweise"].append("Bleiakkus: kein Auffrischen und keine Zyklen – nur laden und gelegentlich testen; "
                             "immer voll geladen lagern.")
      return erg
   if gepflegt and ("kap_schlecht" in fl or "r_hoch" in fl):
      erg.update(titel="Aussortieren empfohlen", aussortieren=True,
                 gruende=["trotz Pflege (%s) weiterhin %s" % (pfl["zeit"][:10], "zu wenig Kapazität" if "kap_schlecht" in fl
                                                               else "zu hoher Innenwiderstand")])
   elif schwach or ("kap_schlecht" in fl):
      erg.update(kette=[PROG_REFRESH, PROG_ZYKLISCH], titel="Auffrischen, dann regenerieren")
      gr = {"r_hoch": "Innenwiderstand sehr hoch", "strom": "Entladestrom nicht gehalten",
            "einbruch": "Spannung bricht unter Last ein", "frueh_voll": "vorzeitig als „voll“ erkannt",
            "kap_schlecht": "Kapazität unter 60 %"}
      erg["gruende"] = [gr[f] for f in ("r_hoch", "strom", "einbruch", "frueh_voll", "kap_schlecht") if f in fl]
   elif {"kap_schwach", "kap_sinkt", "r_erhoeht"} & fl:
      erg.update(kette=[PROG_ZYKLISCH], titel="Regenerieren (Zyklus)")
      erg["gruende"] = [g for f, g in (("kap_schwach", "Kapazität 60–80 %"), ("kap_sinkt", "Kapazität sinkt"),
                                       ("r_erhoeht", "Innenwiderstand erhöht")) if f in fl]
   elif "nie_gemessen" in fl or not e.get("vorgaenge"):
      erg.update(kette=[PROG_TEST], titel="Kapazität messen (Test)", gruende=["noch keine Kapazitätsmessung"])
   elif "memory" in fl:
      erg.update(kette=[PROG_ENTLADEN_LADEN], titel="Einmal vollständig entladen (NiCd)",
                 gruende=["NiCd: Memory-Effekt vorbeugen"])
   elif fam == "nimh":
      # gelagerte NiMH: Messung älter als ein halbes Jahr? / stored NiMH: measurement older than six months?
      kap = e.get("kapazitaeten") or []
      try:
         alt = kap and (datetime.datetime.now() - datetime.datetime.strptime(kap[-1][0], "%Y-%m-%d %H:%M")).days > 180
      except Exception:
         alt = False
      if alt:
         erg.update(kette=[PROG_TEST], titel="Kapazität neu messen", gruende=["letzte Messung älter als ein halbes Jahr"])
   # Ladestrom begrenzen (geschwächte Akkus nicht schnell laden)
   # limit charge current (do not fast-charge weakened batteries)
   if schwach or {"r_erhoeht", "ladefaktor", "spannung_schnell", "kap_schlecht"} & fl:
      erg["ladegrenze"] = "normal"
      erg["hinweise"].append("Nicht schnell laden: höchstens 0,5 C – ein geschwächter Akku wird beim Schnelladen warm "
                             "und die Voll-Erkennung wird unzuverlässig. (Unter 0,3 C ist sie bei NiMH aber auch unsicher.)")
   if fam == "nicd":
      erg["hinweise"].append("NiCd verträgt Schnelladen (1 C) gut, solange er gesund ist; gelegentlich vollständig entladen "
                             "(Entladen/Laden) beugt dem Memory-Effekt vor. Nicht dauerhaft in der Erhaltungsladung lassen.")
   else:
      erg["hinweise"].append("NiMH: kein echter Memory-Effekt – nicht routinemäßig zyklieren, jeder Zyklus kostet Lebensdauer. "
                             "Gelagerte Akkus etwa alle 3–6 Monate nachladen.")
   if PROG_REFRESH in erg["kette"]:
      erg["hinweise"].append("Vorher Kontakte reinigen – ein Teil des „Innenwiderstands“ kann am Kontakt liegen.")
   return erg


def ladegrenze(nummer):
   """'normal', wenn der Akku nicht schnell geladen werden sollte, sonst None (mit Zwischenspeicher).
   'normal' if the battery should not be fast-charged, else None (cached)."""
   try:
      from . import gesundheit as GES
      st, wort, farbe, e = GES.kurzbewertung(nummer)
      return empfehlung(nummer, e)["ladegrenze"] if e else None
   except Exception:
      return None


def html(nummer, bewertung=None):
   """Pflegeempfehlung (und laufende Pflege) als HTML-Absatz für Dialoge.
   Care recommendation (and running care) as HTML for dialogs."""
   # Mac-App 0.9.3 (fünfter Windows-Test): alle Teile in der Programmsprache (Katalog [vm093e]); Deutsch unverändert
   # 0.9.3 (fifth Windows test): all parts in the program language (catalogue [vm093e]); German unchanged
   from . import texte as _T
   tr = _T.uebersetzen
   p = empfehlung(nummer, bewertung)
   z = ["<p style='margin:8px 0 2px 0'><b>%s</b>" % (tr("Pflege: %s") % tr(p["titel"]))]
   if p["kette"]:
      z.append(" – " + " → ".join(tr(NAME[x]) for x in p["kette"]))
   z.append("</p>")
   if p["gruende"]:
      z.append("<p style='margin:0;color:gray'>%s</p>" % (tr("Grund: %s") % "; ".join(tr(g) for g in p["gruende"])))
   if p["aussortieren"]:
      z.append("<p style='margin:2px 0;color:#d22'>%s</p>" % tr(
         "Der Akku hat sich durch die Pflege nicht erholt. Aussortieren: Bearbeiten → ausgemustert."))
   if p["hinweise"]:
      z.append("<ul style='margin-top:2px'>" + "".join("<li>%s</li>" % tr(h) for h in p["hinweise"]) + "</ul>")
   lauf = laufende_pflege(nummer)
   if lauf:
      z.append("<p style='color:#36c'><b>%s</b> %s</p>" % (
         tr("Pflege läuft auf %s:") % titel(lauf["kanal"]),
         tr("Schritt %s von %s (%s)") % (lauf["schritt"] + 1, len(lauf["kette"]), tr(NAME[lauf["kette"][lauf["schritt"]]]))))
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
   except Exception:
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
   """Anzeigename eines Kanals. / Display name of a channel."""
   h = _haupt()
   kan = h.kanaele.get(schluessel) if h is not None else None
   return getattr(kan, "titel", None) or ("Kanal %d" % schluessel)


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
   return "Pflege Akku %s: Schritt %d/%d – %s" % (d["nummer"], d["schritt"] + 1, len(d["kette"]), NAME[d["kette"][d["schritt"]]])


# --------------------------------------------------------------------------- Ablauf
def _mitteilung(titel, text):
   """Systemmitteilung zeigen, Fehler still schlucken. / Show a system notification, silently ignoring errors."""
   try:
      from .kachel import mitteilung
      mitteilung(titel, text, "fehler")
   except Exception:
      pass


def starten(alc7t, kanalnr, nummer, kette, profil=None, fertig=None):
   """Pflegekette auf einem Kanal beginnen (GUI-Thread). / Start a care chain on a channel (GUI thread)."""
   from .akkudb import ereignis, gemessene_kapazitaet
   g, _ = gemessene_kapazitaet(nummer)
   d = dict(kanal=kanalnr, nummer=nummer, kette=list(kette), schritt=0, profil=profil,
            kap_vorher=g, beginn=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
   _sichern(d)
   ereignis(nummer, kanalnr, "pflege", "Pflege begonnen auf %s: %s%s" % (
      titel(kanalnr), " → ".join(NAME[x] for x in kette), (" (Kapazität vorher %s Ah)" % _z(g)) if g else ""))
   _schritt_starten(alc7t, d, fertig)


def abbrechen(kanalnr, grund="von Hand abgebrochen"):
   """Pflege beenden und den Grund ins Logbuch schreiben. / Stop care and log the reason."""
   from .akkudb import ereignis
   d = zustand(kanalnr)
   if not d:
      return
   _entfernen(kanalnr)
   ereignis(d["nummer"], kanalnr, "pflege", "Pflege %s (bei Schritt %d von %d: %s)" % (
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
      abbrechen(d["kanal"], "abgebrochen – Akku oder Akkutyp fehlt"); return
   e = EMP.empfehlen(a, k.schluessel, alc7t, d.get("profil"))
   config = {'AKTyp': a["akkutyp"], 'AnzZellen': a["zellen"], 'CNenn': a["cnenn"],
             'ILad': e["ilad"], 'IEntl': e["ientl"], 'Beschreibung': ""}
   nr = d["nummer"]

   def ende(ok, text):
      """Abschluß des Startversuchs: bei Fehler abbrechen und melden. / End of start attempt: abort and notify on error."""
      if not ok:
         abbrechen(d["kanal"], "abgebrochen – " + text)
         _mitteilung("Pflege abgebrochen", "Akku %s (%s): %s" % (nr, titel(d["kanal"]), text))
      if fertig:
         fertig(ok, text)

   def gestartet(ok):
      """Rückruf nach dem Start: Schritt protokollieren. / Callback after start: log the step."""
      if not ok:
         ende(False, "Start von %s fehlgeschlagen" % NAME[prog]); return
      ereignis(nr, k.schluessel, "pflege", "Pflege Schritt %d/%d: %s gestartet (Laden %s A, Entladen %s A)" % (
         d["schritt"] + 1, len(d["kette"]), NAME[prog], _z(e["ilad"]), _z(e["ientl"])))
      ende(True, "Pflege Schritt %d/%d (%s) läuft" % (d["schritt"] + 1, len(d["kette"]), NAME[prog]))

   def start():
      """Akku am Kanal vermerken und Programm starten. / Mark the battery on the channel and start the program."""
      k.Beschreibung = "Akku %s" % nr
      k.akku_anzeige = nr
      k.akku_nr = nr
      k.von_app = True
      k.show_conf()
      if not k.do_start(gestartet):
         ende(False, "Start abgelehnt (Prüfung)")

   def nach_programm(ok):
      start() if ok else ende(False, "Programm nicht einstellbar")

   def nach_konfig(ok):
      """Nach dem Programmieren: Programm wählen (Laden ist Vorgabe). / After programming: select program (charge is default)."""
      if not ok:
         ende(False, "Programmieren fehlgeschlagen"); return
      if prog != PROG_LADEN:
         if not k.do_config_program(prog, nach_programm):
            ende(False, "Programm nicht einstellbar")
      else:
         start()

   def programmieren(ok=True):
      """Akkudaten zum Kanal schicken. / Send battery data to the channel."""
      if not ok:
         ende(False, "Kanal ließ sich nicht beenden"); return
      if not k.kanal_programmieren(config, nach_konfig):
         ende(False, "Programmieren fehlgeschlagen")

   if k.KanStatus == KSTAT_AKTIV:
      if not k.do_stop(programmieren):
         ende(False, "Kanal ließ sich nicht beenden")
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
      abbrechen(kanal.schluessel, "abgebrochen – %s" % ergebnis)
      _mitteilung("Pflege abgebrochen", "Akku %s (%s): %s bei %s" % (d["nummer"], titel(d["kanal"]), ergebnis, NAME[prog]))
      return
   ereignis(d["nummer"], kanal.schluessel, "pflege", "Pflege Schritt %d/%d: %s beendet (%s)" % (
      d["schritt"] + 1, len(d["kette"]), NAME[prog], ergebnis))
   d["schritt"] += 1
   if d["schritt"] < len(d["kette"]):
      _sichern(d)
      _mitteilung("Pflege", "Akku %s: %s fertig, jetzt %s" % (d["nummer"], NAME[prog], NAME[d["kette"][d["schritt"]]]))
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
      vergl = "Kapazität %s → %s Ah (%+d %%)" % (_z(vorher), _z(g), round(100 * (g - vorher) / vorher))
   elif g:
      vergl = "Kapazität jetzt %s Ah" % _z(g)
   else:
      vergl = "keine Kapazitätsmessung erhalten"
   ereignis(d["nummer"], kanal.schluessel, "pflege", "Pflege beendet: %s · %s" % (" → ".join(NAME[x] for x in d["kette"]), vergl))
   _mitteilung("Pflege fertig", "Akku %s: %s" % (d["nummer"], vergl))
   try:
      from . import gesundheit as GES
      GES._cache.pop(d["nummer"], None)
   except Exception:
      pass


def nach_neustart(kanal):
   """GUI-Thread: Pflege war unterbrochen (App zu, Kanal läuft nicht mehr) – fortsetzen?
   GUI thread: care was interrupted (app closed, channel idle) – ask whether to resume."""
   d = zustand(kanal.schluessel)
   if not d or getattr(kanal, "Aufz", False) or getattr(kanal, "_pflege_gefragt", False):
      return
   kanal._pflege_gefragt = True
   prog = d["kette"][d["schritt"]]
   box = QtWidgets.QMessageBox(kanal.kwidget.window())
   box.setIcon(QtWidgets.QMessageBox.Question)
   box.setWindowTitle("%s: Pflege fortsetzen?" % kanal.titel)
   box.setText("Die Pflege von Akku %s auf %s war unterbrochen (Schritt %d von %d: %s).\n\n"
               "Ob dieser Schritt fertig wurde, ist nicht bekannt." % (
                  d["nummer"], kanal.titel, d["schritt"] + 1, len(d["kette"]), NAME[prog]))
   neu = box.addButton("Schritt %d neu starten" % (d["schritt"] + 1), QtWidgets.QMessageBox.YesRole)
   weiter = None
   if d["schritt"] + 1 < len(d["kette"]):
      weiter = box.addButton("Mit Schritt %d weitermachen" % (d["schritt"] + 2), QtWidgets.QMessageBox.ActionRole)
   stop = box.addButton("Pflege abbrechen", QtWidgets.QMessageBox.NoRole)
   box.exec()
   b = box.clickedButton()
   if b == neu:
      _schritt_starten(_haupt(kanal), d)
   elif weiter is not None and b == weiter:
      d["schritt"] += 1; _sichern(d); _schritt_starten(_haupt(kanal), d)
   else:
      abbrechen(kanal.schluessel, "nach Neustart abgebrochen")


# --------------------------------------------------------------------------- Startdialog
class PflegeStart(QtWidgets.QDialog):
   """Dialog zum Starten einer Pflegekette (Ablauf, Ströme, Kanal).
   Dialog for starting a care chain (sequence, currents, channel)."""
   def __init__(self, nummer, alc7t, parent=None):
      """Dialog mit Empfehlung als Vorauswahl aufbauen. / Build the dialog with the recommendation preselected."""
      super().__init__(parent)
      from .akkudb import akku
      self.nummer = nummer; self.alc7t = alc7t
      self.setWindowTitle("Pflegeprogramm – Akku %s" % nummer)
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
         angebote.append(("Empfehlung: " + " → ".join(NAME[x] for x in p["kette"]), p["kette"]))
      fam = p["familie"]
      if fam not in ("blei", "li"):
         angebote += [("Auffrischen → Zyklus", [PROG_REFRESH, PROG_ZYKLISCH]),
                      ("Auffrischen → Zyklus → Test", [PROG_REFRESH, PROG_ZYKLISCH, PROG_TEST]),
                      ("Zyklus (Regenerieren)", [PROG_ZYKLISCH]),
                      ("Entladen/Laden", [PROG_ENTLADEN_LADEN]),
                      ("Entladen/Laden, zweimal", [PROG_ENTLADEN_LADEN, PROG_ENTLADEN_LADEN]),
                      ("Test (Kapazität messen)", [PROG_TEST])]
      else:
         angebote += [("Test (Kapazität messen)", [PROG_TEST])]
      for t, k in angebote:
         self.kette.addItem(t, k)
      form.addRow("Ablauf:", self.kette)
      self.profil = QtWidgets.QComboBox()
      for key, name in EMP.PROFILE:
         if key in ("schnell", "maximal") and p["ladegrenze"]:
            continue
         self.profil.addItem(name, key)
      i = self.profil.findData(p["ladegrenze"] or (self.a["profil"] if self.a is not None and self.a["profil"] else "normal"))
      self.profil.setCurrentIndex(max(i, 0))
      form.addRow("Ströme:", self.profil)
      self.kanal = QtWidgets.QComboBox()
      for kn in _schluessel_liste():
         self.kanal.addItem(titel(kn), kn)
      try:
         bk = EMP.bester_kanal(self.a, alc7t, self.profil.currentData())
         if bk:
            self.kanal.setCurrentIndex(self.kanal.findData(bk if isinstance(bk, int) else bk[0]))
      except Exception:
         pass
      form.addRow("Kanal:", self.kanal)
      lay.addLayout(form)
      self.info = QtWidgets.QLabel(); self.info.setWordWrap(True); self.info.setStyleSheet("color: gray")
      lay.addWidget(self.info)
      self.kanal.currentIndexChanged.connect(self._info); self.profil.currentIndexChanged.connect(self._info)
      self._info()
      knoepfe = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Cancel)
      self.los = knoepfe.addButton("Pflege starten", QtWidgets.QDialogButtonBox.AcceptRole)
      knoepfe.accepted.connect(self._starten); knoepfe.rejected.connect(self.reject)
      from .akkudb import hilfeknopf
      knoepfe.addButton(hilfeknopf(self, "pflege", "Hilfe"), QtWidgets.QDialogButtonBox.HelpRole)
      lay.addWidget(knoepfe)

   def _info(self, *a):
      """Ströme für Kanal und Profil anzeigen. / Show currents for channel and profile."""
      if self.a is None or self.a["vname"] is None:
         self.info.setText("<span style='color:#d22'>Diesem Akku ist kein Akkutyp zugeordnet.</span>"); return
      e = EMP.empfehlen(self.a, self.kanal.currentData(), self.alc7t, self.profil.currentData())
      t = "Laden %s A, Entladen %s A (%s)" % (_z(e["ilad"], 2), _z(e["ientl"], 2), e["grund"])
      if e["hinweise"]:
         t += "<br>" + "; ".join(e["hinweise"])
      t += "<br>Die App steuert den Ablauf: sie sollte laufen, bis die Pflege fertig ist (sonst fragt sie beim nächsten Start)."
      self.info.setText(t)

   def _starten(self):
      """Sicherheitsprüfungen (Verbindung, Kanal frei, Strom frei, ausgemustert), dann Pflege starten.
      Safety checks (connection, channel free, current available, retired), then start care."""
      if self.a is None or self.a["vname"] is None:
         return
      kn = self.kanal.currentData()
      k = self.alc7t.kanaele[kn]
      if k.alc7t.status != STAT_ENABLED:
         QtWidgets.QMessageBox.warning(self, "Pflege", "Keine Verbindung zum Ladegerät."); return
      if EMP.belegt(k):
         QtWidgets.QMessageBox.warning(self, "Pflege", "%s ist belegt. Bitte einen anderen wählen." % titel(kn)); return
      if zustand(kn):
         QtWidgets.QMessageBox.warning(self, "Pflege", "Auf %s läuft schon eine Pflege." % titel(kn)); return
      e = EMP.empfehlen(self.a, kn, self.alc7t, self.profil.currentData())
      if e["ilad"] < 0.05 or e["ientl"] < 0.05:
         QtWidgets.QMessageBox.warning(self, "Pflege", "Auf %s ist zu wenig Strom frei." % titel(kn)); return
      if self.a["ausgemustert"] and QtWidgets.QMessageBox.question(self, "Pflege",
            "Akku %s ist als ausgemustert vermerkt. Trotzdem pflegen?" % self.nummer) != QtWidgets.QMessageBox.Yes:
         return
      starten(self.alc7t, kn, self.nummer, self.kette.currentData(), self.profil.currentData())
      self.accept()
