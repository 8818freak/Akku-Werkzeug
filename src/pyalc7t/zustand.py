# -*- coding: utf-8 -*-
# Mac-App 0.4.0: gemeinsames Zustandsbild für die lokalen Schnittstellen (HTTP/JSON, Webseite, MQTT) – ohne Qt.
# Eine Quelle (Programmfenster oder Dienst ohne Bildschirm) liefert regelmäßig ein Abbild aller Geräte und Kanäle;
# Befehle (Start/Stopp) gehen über eine Befehlsfunktion der Quelle, die selbst Freigabe und Erlaubnis prüft.
# Mac app 0.4.0: common state snapshot for the local interfaces (HTTP/JSON, web page, MQTT) – without Qt.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import queue
import datetime
import re
import threading

from .alccore import *
from . import texte as T

# Zustand als Zahlcode (für AGFEO und andere Systeme ohne Text) / state as numeric code
# Mac-App 0.9.3.1: Wortlaut aus dem Katalog [zustand] s0–s6 / wording from the catalogue
STATUSCODES = {i: T.t("zustand.s%d" % i, "de") for i in range(7)}
STATUSCODES_EN = {i: T.t("zustand.s%d" % i, "en") for i in range(7)}


def vorgang_fertig_setzen(kd, k, verbunden):
   """DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026, ALC 7000 Kanal 2 nach Entl./Laden): aktiver Kanal, dessen Vorgang
   sicher fertig ist (Erhaltungsladung nach „voll“ bzw. Entladeende, empfehlung.fertig) – mit Erhaltungsstrom von
   wenigen mA hieß er bisher „lädt“. Jetzt Zahlcode 4 „Erhaltung/Pause“ (vorhandener Code) und neues Feld
   vorgang_fertig=True (für Lotse und Oberflächen: der Kanal ist mit Rückfrage nutzbar). Sonst vorgang_fertig=False.
   EN: 0.9.3.1 (device test, ALC 7000 channel 2 after discharge/charge): active channel whose run has surely ended
   (trickle charge after "full" or end of discharge) – with a trickle current of a few mA it read "charging". Now
   code 4 "trickle/pause" (existing code) and the new field vorgang_fertig=True. Else vorgang_fertig=False."""
   code, fe = _code_nachgebessert(kd.get("statuscode"), k, verbunden)
   kd["vorgang_fertig"] = fe
   if code != kd.get("statuscode"):
      kd.update(statuscode=code, status=STATUSCODES[code])
   return kd


def pause_von(k):
   """DE: Mac-App 0.9.3.1: Meldet der Treiber für den Kanal ausdrücklich eine Pause (ALC 8xxx: Ladestufe
   „Pause/Warten“ zwischen zwei Schritten)? Liest nichts vom Gerät; Treiber ohne diese Angabe (ALC 7000) → False.
   EN: 0.9.3.1: does the driver explicitly report a pause for the channel (ALC 8xxx: stage "pause/wait" between two
   steps)? Reads nothing from the device; drivers without this information (ALC 7000) → False."""
   co = getattr(getattr(k, "alc7t", None), "commobject", None)
   f = getattr(co, "stufe_pause", None)
   if f is None:
      return False
   try:
      return bool(f(getattr(k, "kanalnummer", 1)))
   except Exception:
      _plog.debug("pause_von: Treiberpause", exc_info=True)
      return False


def _code_nachgebessert(code, k, verbunden):
   """DE: Mac-App 0.9.3.1: Zahlcode „lädt/entlädt“ eines aktiven Kanals mit dem, was nur das Kanalobjekt weiß,
   nachbessern: Vorgang sicher fertig (empfehlung.fertig) bzw. vom Treiber gemeldete Pause → 4. Liefert (Code,
   vorgang_fertig). EINE Stelle für Zustandsbild (Schnittstelle, Webseite, App, MQTT) und Kachel.
   EN: 0.9.3.1: refine the code "charging/discharging" of an active channel with what only the channel object
   knows: run surely finished or a pause reported by the driver → 4. Returns (code, vorgang_fertig). ONE place for
   the snapshot (interface, web page, app, MQTT) and the tile."""
   fe = False
   try:
      from . import empfehlung as EMP
      fe = bool(verbunden and EMP.fertig(k))
   except Exception:
      _plog.debug("_code_nachgebessert: fertig-Regel", exc_info=True)
      fe = False
   if code in (2, 3) and (fe or (verbunden and pause_von(k))):
      code = 4
   return code, fe


def kanal_code(k, verbunden):
   """DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026: Kachel „lädt“, Schnittstelle „Erhaltung/Pause“ in den ersten
   Minuten des Auffrischens bei 0,000 A): Zahlcode eines Kanalobjekts (Programmfenster oder Dienst), genau wie im
   Zustandsbild. Die Kachel leitet „lädt/entlädt/Pause“ daraus ab – so zeigen beide dasselbe.
   EN: 0.9.3.1 (device test: tile "charging", interface "trickle/pause" in the first minutes of a refresh at
   0.000 A): numeric code of a channel object (window or service), exactly as in the snapshot. The tile derives
   "charging/discharging/pause" from it – so both show the same."""
   code = statuscode(verbunden, getattr(k, "KanStatus", KSTAT_UNKNOWN), getattr(k, "AkStatus", AKSTAT_KEIN_AKKU),
                     getattr(k, "IRichtg", STRR_UNDEF), getattr(k, "IMess", 0.0) or 0.0)
   return _code_nachgebessert(code, k, verbunden)[0]


def statuscode(verbunden, kanstatus, akstatus, irichtg, strom_a=0.0):
   """Zahlcode aus den Gerätewerten. / numeric code from the device values."""
   if not verbunden:
      return 0
   # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026): Kanal seit dem (Neu-)Start noch nicht gelesen – nichts bekannt,
   #     nicht „bereit“. Sonst hielt der Ladelotse nach dem App-Neustart einen laufenden Schritt für fertig (Pflegekette
   #     Akku 62: „umstecken nach Kanal 1“, obwohl Kanal 4 noch auffrischte).
   # EN: 0.9.3.1 (device test): channel not read yet since the (re)start – nothing known, not "ready". Otherwise the
   #     pilot took a running step for finished after an app restart (care chain battery 62).
   if kanstatus == KSTAT_UNKNOWN:
      return 0
   if akstatus == AKSTAT_FEHLER:
      return 6
   if kanstatus == KSTAT_AKTIV:
      # DE: Mac-App 0.9.3.1 (Gerätetest 28.12.2026, Auffrischen von 0 V): in der Anfangsphase fließt einige Minuten
      #     kein meßbarer Strom, das Gerät meldet aber „aktiv, Laden“ – wie die Kachel zählt die Stromrichtung, nicht
      #     der Strom. „Erhaltung“ erkennt vorgang_fertig_setzen (fertiger Vorgang), „Pause“ nur der Treiber
      #     (pause_von); ohne Richtung und ohne Strom bleibt es bei 4.
      # EN: 0.9.3.1 (device test, refresh from 0 V): at the start no measurable current flows for some minutes but
      #     the device reports "active, charging" – as on the tile the current direction counts, not the current.
      #     "Trickle" is detected by vorgang_fertig_setzen, "pause" only by the driver; no direction and no current → 4.
      if irichtg == STRR_ENTLADEN:
         return 3
      if irichtg == STRR_LADEN:
         return 2
      if abs(strom_a or 0.0) < 0.0005:
         return 4
      return 2
   if akstatus in (AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
      return 5
   return 1


# DE: Mac-App 0.9.3.1 (Mathias 29.12.2026, Gerätetest 28.12.): Das ALC 7000 zählt im Auffrischen beim Laden nicht
#     (Zähler blieb stundenlang auf 0,54 Ah bzw. 0) – Ladezähler und Restzeit standen. Die App zählt den gemessenen
#     Strom darum selbst über die Zeit auf und zeigt diesen Wert, SOLANGE das Gerät in der laufenden Phase keinen
#     Zähler liefert (Gerätezähler bewegt sich nicht). Bewegt er sich, gilt wieder der Gerätezähler.
# EN: 0.9.3.1 (device test 28.12.): the ALC 7000 does not count while charging during refresh (counter stayed at
#     0.54 Ah or 0 for hours) – charge counter and remaining time stood still. So the app adds up the measured current
#     over time itself and shows this value AS LONG AS the device delivers no counter in the current phase (device
#     counter does not move). Once it moves, the device counter applies again.
class Ladezaehler(object):
   """DE: Zähler je Kanal (eine Instanz je Kanal, vom Aufrufer gehalten). / EN: counter per channel (one instance
   per channel, kept by the caller)."""

   BEWEGT_AH = 0.005          # Gerätezähler gilt als „zählt“ ab dieser Zunahme in der Phase / counts from this rise
   LUECKE_S = 120.0           # längere Lücken zwischen zwei Messungen nicht aufaddieren / do not add longer gaps
   FAKTOR = 0.975             # wie alckanal (Korrektur aus dem Originalprogramm) / as alckanal (original program)

   def __init__(self):
      self._neu(None, 0.0)

   def _neu(self, richtung, geraet_ah):
      self.richtung, self.g_min, self.bewegt, self.eigen, self.t = richtung, float(geraet_ah or 0.0), False, 0.0, None

   def wert(self, aktiv, richtung, geraet_ah, strom_a=0.0, eigen_ah=None, jetzt=None):
      """DE: Anzuzeigende Ladung (Ah) der laufenden Phase. aktiv/richtung: Kanalzustand und Stromrichtung;
      geraet_ah: Zähler des Geräts; eigen_ah: schon von der App gezählte Ladung (Programmfenster: CLad/CEntl), sonst
      None → hier aus strom_a und der Zeit aufaddieren. Ohne Vorgang oder Richtung: Gerätezähler.
      EN: charge (Ah) to show for the current phase. eigen_ah: charge already counted by the app (window), else
      None → add up here from strom_a and the time. Without a run or direction: device counter."""
      import time as _time
      geraet_ah = float(geraet_ah or 0.0)
      if not aktiv or richtung not in (STRR_LADEN, STRR_ENTLADEN):
         self._neu(None, geraet_ah)
         return geraet_ah
      if richtung != self.richtung:
         self._neu(richtung, geraet_ah)
      if geraet_ah < self.g_min:
         self.g_min = geraet_ah            # Gerät setzt zu Phasenbeginn zurück / device resets at phase start
      elif geraet_ah - self.g_min > self.BEWEGT_AH:
         self.bewegt = True
      if eigen_ah is None:
         t = _time.monotonic() if jetzt is None else jetzt
         if self.t is not None:
            dt = min(max(t - self.t, 0.0), self.LUECKE_S)
            self.eigen += abs(float(strom_a or 0.0)) * dt / 3600.0 * self.FAKTOR
         self.t = t
         eigen = self.eigen
      else:
         eigen = float(eigen_ah or 0.0)
      return geraet_ah if self.bewegt else eigen

   @property
   def selbst_gezaehlt(self):
      """DE: True, solange der eigene Zähler gilt. / EN: True while the own counter applies."""
      return self.richtung is not None and not self.bewegt


def zaehler_von(k):
   """DE: Mac-App 0.9.3.1: Ladezaehler eines Kanalobjekts (wird beim ersten Aufruf angelegt). / EN: counter of a
   channel object (created on first use)."""
   z = getattr(k, "_ladezaehler", None)
   if z is None:
      z = Ladezaehler()
      try:
         k._ladezaehler = z
      except Exception:
         _plog.debug("zaehler_von: Ladezähler", exc_info=True)
   return z


def kennung_teil(text, ersatz="x"):
   """Topic-/Kennungsteil nur aus a–z, 0–9 und „_“ (AGFEO: keine Bindestriche, keine Umlaute).
   topic part only from a–z, 0–9 and "_" (AGFEO: no dashes, no umlauts)."""
   t = (text or "").lower()
   for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
      t = t.replace(a, b)
   t = re.sub(r"[^a-z0-9_]+", "_", t).strip("_")
   return t or ersatz


def kanal_leer(nr):
   """Kanaleintrag für einen nicht verbundenen Kanal (alle Werte auf null). / channel entry for a disconnected channel."""
   return dict(id="k%d" % nr, nr=nr, statuscode=0, status=STATUSCODES[0], programm="", akkutyp="", zellen=0,
               kapazitaet_nenn_ah=0.0, spannung_v=0.0, strom_a=0.0, kapazitaet_mah=0.0, temperatur_c=None,
               dauer_s=0, restzeit_s=None, laeuft=False, fertig=False, fehler=False, akku="")


def kanal_aus_werten(nr, verbunden, kanstatus, akstatus, irichtg, progr, aktyp, zellen, cnenn, u, i, c_ah,
                     dauer_s=0, restzeit_s=None, temperatur=None, akku=""):
   """Ein Kanaleintrag des Abbilds aus Rohwerten (Spannung V, Strom A, Ladung Ah). / channel entry from values."""
   code = statuscode(verbunden, kanstatus, akstatus, irichtg, i)
   return dict(id="k%d" % nr, nr=nr, statuscode=code, status=STATUSCODES[code],
               programm=dict_programme.get(progr, "") if verbunden else "",
               akkutyp=dict_akku_typ.get(aktyp, "") if verbunden else "", zellen=int(zellen or 0),
               kapazitaet_nenn_ah=round(float(cnenn or 0.0), 3), spannung_v=round(float(u or 0.0), 4),
               strom_a=round(float(i or 0.0), 4), kapazitaet_mah=round(float(c_ah or 0.0) * 1000.0, 1),
               temperatur_c=None if temperatur is None else round(float(temperatur), 1),
               dauer_s=int(dauer_s or 0), restzeit_s=None if restzeit_s is None else int(restzeit_s),
               laeuft=code in (2, 3, 4), fertig=code == 5, fehler=code == 6, akku=akku or "")


class Zustand(object):
   """Threadsicherer Halter des aktuellen Abbilds und der Befehlsfunktion.
   thread-safe holder of the current snapshot and the command function.
   befehl(geraet_id, kanal_nr, aktion) → (ok, text); aktion "start" | "stopp"."""

   def __init__(self):
      """Leeres Abbild, Befehlsfunktion ohne Wirkung, bis eine Quelle sie setzt.
      empty snapshot and a no-op command function until a source sets one."""
      self._lock = threading.Lock()
      self._bild = dict(zeit="", app=MAC_VERSION, geraete=[])
      self._kurven = {}
      self.befehl = lambda g, k, a: (False, T.t("c_zustand.keine_befehle", "de"))
      self.beobachter = []                   # fn(bild) nach jeder Aktualisierung / called after every update
      # Mac-App 0.6.0: wer hat den Vorgang je Kanal gestartet und wohin gehen dessen Meldungen (0.8: Zustellung)
      # who started the process per channel and where its notifications go (0.8: delivery)
      self.starter = {}                      # (geraet_id, kanal_nr) → {benutzer, meldung_an, ziel, zeit}
      # Mac-App 0.7.0: Ladelotse-Anbindung (lotse_quelle.AppQuelle/DienstQuelle) oder None
      # 0.7.0: charging pilot binding or None
      self.lotse = None

   def starter_setzen(self, geraet_id, kanal_nr, benutzer, meldung_an="profil", ziel=""):
      """meldung_an: "profil" (Vorgabe aus dem Profil) | "telefon" | "handys" | "niemand" | "person" (ziel = Name)."""
      import datetime
      if meldung_an not in ("profil", "telefon", "handys", "niemand", "person"):
         raise ValueError(T.t("c_zustand.meldung_an_fehler", "de"))
      with self._lock:
         self.starter[(geraet_id, int(kanal_nr))] = dict(
            benutzer=benutzer or "", meldung_an=meldung_an, ziel=str(ziel or "")[:32],
            zeit=datetime.datetime.now().replace(microsecond=0).isoformat())

   def starter_von(self, geraet_id, kanal_nr):
      with self._lock:
         return dict(self.starter.get((geraet_id, int(kanal_nr))) or {})

   def setzen(self, geraete, kurven=None):
      """Neues Abbild unter Sperre ablegen, dann die Beobachter außerhalb der Sperre benachrichtigen.
      store a new snapshot under the lock, then notify the observers outside the lock."""
      # Mac-App 0.9.2: eigener Name, Aufstellort, Kanalnamen und Anzeigezeilen je Gerät (eine Stelle für Programm und
      # Dienst; Status-API, MQTT, AGFEO, Meldungen und Ladelotse lesen sie aus dem Bild)
      # Mac app 0.9.2: own name, location, channel names and display lines per device (one place for program and
      # service; status API, MQTT, AGFEO, notifications and charging pilot read them from the snapshot)
      try:
         from . import geraetemerker
         geraete = geraetemerker.bild_ergaenzen(geraete)
      except Exception:
         _plog.debug("Zustand.setzen: Gerätebild ohne Ergänzung", exc_info=True)
      bild = dict(zeit=datetime.datetime.now().isoformat(timespec="seconds"), app=MAC_VERSION, geraete=geraete)
      with self._lock:
         self._bild = bild
         if kurven is not None:
            self._kurven = kurven
      for f in list(self.beobachter):
         try:
            f(bild)
         except Exception:
            pass

   def bild(self):
      with self._lock:
         return self._bild

   def anzeige_auffrischen(self):
      """Mac-App 0.9.2: nach dem Umbenennen die Anzeigefelder im aktuellen Bild sofort neu setzen (ohne Beobachter;
      die nächste Aktualisierung der Quelle tut es ohnehin). / after renaming, refresh the display fields in the
      current snapshot right away (no observers; the source's next update does it anyway)."""
      try:
         from . import geraetemerker
         with self._lock:
            self._bild = dict(self._bild, geraete=geraetemerker.bild_ergaenzen(self._bild.get("geraete") or []))
      except Exception:
         _plog.debug("Zustand.anzeige_auffrischen: Anzeige auffrischen", exc_info=True)

   def kurve(self, geraet_id, kanal_nr):
      with self._lock:
         return list(self._kurven.get((geraet_id, int(kanal_nr)), []))

   def geraet(self, geraet_id):
      return next((g for g in self.bild()["geraete"] if g["id"] == geraet_id), None)

   def ausfuehren(self, geraet_id, kanal_nr, aktion, erlaubt=False):
      """Befehl prüfen und an die Quelle geben. erlaubt = „steuern“ der jeweiligen Schnittstelle.
      check a command and hand it to the source; erlaubt = "steuern" of the interface."""
      if aktion not in ("start", "stopp"):
         return False, T.t("c_zustand.aktion_unbekannt", "de") % aktion
      if not erlaubt:
         return False, T.t("c_zustand.steuern_verboten", "de")
      g = self.geraet(geraet_id)
      if g is None:
         return False, T.t("c_zustand.geraet_unbekannt", "de") % geraet_id
      if aktion == "start" and not g.get("schreiben_freigegeben"):
         # Mac-App 0.9.1: klarer Grund (Katalogtext, API übersetzt ihn) / clear reason (catalogue text)
         return False, T.KText("treiber.schreibsperre_start", name=g.get("modell") or g.get("name") or geraet_id)
      k = next((x for x in g["kanaele"] if x["nr"] == int(kanal_nr)), None)
      if k is None:
         return False, T.t("c_zustand.kanal_unbekannt", "de") % kanal_nr
      # Mac-App 0.9.3: eigenen Stopp (Webseite, App, MQTT, Ladelotse) merken → „gestoppt“ statt Fehlermeldung
      # 0.9.3: remember an own stop (web page, app, MQTT, pilot) → "stopped" instead of an error notification
      if aktion == "stopp":
         from . import ereignisse
         ereignisse.stopp_merken(geraet_id, kanal_nr)
      return self.befehl(geraet_id, int(kanal_nr), aktion)


# ------------------------------------------------------------------------------ Abbild aus dem Programmfenster
def aus_app(alc, mit_kurven=True):
   """GUI-Thread: Abbild aller Geräte des Programmfensters. / GUI thread: snapshot of all devices of the window."""
   from . import sammlungen, restzeit
   geraete, kurven = [], {}
   for g in getattr(alc, "geraete", []):
      co = getattr(g, "commobject", None)
      b = getattr(co, "b", None)
      verbunden = getattr(g, "status", STAT_DISABLED) == STAT_ENABLED and getattr(g, "commthread", None) is not None
      gid = "g%d" % int(getattr(g, "nr", 1) or 1)
      kan = []
      temp = getattr(g, "temperatur", None) or {}
      for nr in sorted(getattr(g, "kanaele", {})):
         k = g.kanaele[nr]
         rz, rz_ermitteln = None, False
         try:
            if verbunden and k.KanStatus == KSTAT_AKTIV:
               rz, rz_ermitteln = restzeit.fuer_bild(k)       # Mac-App 0.9.3: Anlauf → „wird ermittelt“
            else:
               restzeit.anlauf_zuruecksetzen(k)               # 0.9.3: nächster Start zählt neu / next start anew
         except Exception:
            _plog.debug("aus_app: Restzeit, im Takt", exc_info=True)
            rz = None
         dauer = 0
         try:
            if k.Aufz and k.TStart:
               dauer = (datetime.datetime.now() - k.TStart).total_seconds()
         except Exception:
            pass
         c_ah = getattr(k, "CMess", 0.0)          # laufend gemessene Ladung (Ah) / live measured charge
         # Mac-App 0.9.3.1: zählt das Gerät in dieser Phase nicht, die von der App gezählte Ladung (CLad/CEntl)
         # 0.9.3.1: if the device does not count in this phase, the charge counted by the app (CLad/CEntl)
         try:
            aktiv_ = verbunden and k.KanStatus == KSTAT_AKTIV
            eigen = None
            if getattr(k, T.kennung("Aufz"), False):
               eigen = k.CEntl if k.IRichtg == STRR_ENTLADEN else k.CLad
            c_ah = zaehler_von(k).wert(aktiv_, k.IRichtg, c_ah, k.IMess, eigen)
         except Exception:
            _plog.debug("aus_app: Ladezähler", exc_info=True)
         kan.append(kanal_aus_werten(nr, verbunden, k.KanStatus, k.AkStatus, k.IRichtg, k.Progr, k.AKTyp, k.AnzZellen,
                                     k.CNenn, k.UMess, k.IMess, c_ah, dauer, rz,
                                     temp.get("akku") if nr == 1 else None,
                                     # Mac-App 0.9.3: wie die Kachel – nach dem Ende bleibt der gezeigte Akku
                                     # as the tile – after the end the shown battery stays
                                     getattr(k, "akku_nr", "") or getattr(k, "akku_anzeige", "") or ""))
         vorgang_fertig_setzen(kan[-1], k, verbunden)      # Mac-App 0.9.3.1
         # Mac-App 0.9.3: Ergebnis des letzten Vorgangs statt „bereit“ (dauerhaft gemerkt) / last result instead of "ready"
         try:
            from . import letztes_ergebnis as _LE
            _LE.feld_setzen(kan[-1], _LE.kanal_schluessel(getattr(g, "nr", 1), nr), k.KanStatus, k.AkStatus)
         except Exception:
            _plog.debug("aus_app: Zusatzfeld, im Takt", exc_info=True)
         # Mac-App 0.9.3: Kontakt-Hinweis nur bei Flachkopf-Akkus und „kein Akku“ (Feld fehlt sonst wie bisher)
         # 0.9.3: contact hint only for flat-top batteries and "no battery" (field absent otherwise, as before)
         from . import flachkopf as FK
         fk = FK.kanal_feld(k, verbunden)
         if fk:
            kan[-1]["flachkopf_hinweis"] = fk
         if rz_ermitteln:
            kan[-1]["restzeit_ermitteln"] = True
         if mit_kurven:
            werte = []
            for w in restzeit.ausduennen(list(getattr(k, "messwerte", []) or []), 600):
               try:
                  werte.append((int(float(w[0])), float(w[1]), float(w[2])))
               except (ValueError, TypeError, IndexError):
                  pass
            kurven[(gid, nr)] = werte
      frei = bool(b is not None and sammlungen.schreiben_freigegeben(b, getattr(co, "seriennummer", "") or ""))
      geraete.append(dict(id=gid, nr=int(getattr(g, "nr", 1) or 1), name=getattr(g, "name", ""),
                          modell=getattr(b, "name", ""), treiber=getattr(b, "schluessel", ""),
                          kennung=getattr(g, "kennung", ""), verbunden=verbunden, schreiben_freigegeben=frei,
                          kanaele=kan, **merk_felder(getattr(g, "modell", "") or getattr(b, "schluessel", ""),
                                                     getattr(g, "port", ""), getattr(co, "seriennummer", ""))))
   return geraete, kurven


def merk_felder(modell, port, sn="", vorgabe=None):
   """Mac-App 0.8.6: Felder port, seriennummer, merken, merk_id fürs Geräteabbild (Status, API, Lotse).
   Liefert die Felder für das Abbild. / 0.8.6: returns the fields port, serial number, remembered status for the
   device snapshot."""
   try:
      from . import geraetemerker
      merken, mid = geraetemerker.status(modell, port, sn or "")
   except Exception:
      _plog.debug("merk_felder: Merkstatus", exc_info=True)
      merken, mid = None, None
   if vorgabe in ("eigen", "leih"):
      merken = vorgabe
   return dict(port=port or "", seriennummer=sn or "", merken=merken, merk_id=mid)


def befehl_in_app(alc, ui_call):
   """Befehlsfunktion für das Programmfenster: führt Start/Stopp im GUI-Thread aus.
   command function for the window: runs start/stop in the GUI thread."""
   import queue

   def befehl(geraet_id, kanal_nr, aktion):
      """Kanal suchen und Start/Stopp im GUI-Thread ausführen; wartet höchstens 10 s auf das Ergebnis.
      find the channel and run start/stop in the GUI thread; waits at most 10 s for the result."""
      g = next((x for x in alc.geraete if "g%d" % int(getattr(x, "nr", 1) or 1) == geraet_id), None)
      if g is None or kanal_nr not in g.kanaele:
         return False, "unbekannt"
      k = g.kanaele[kanal_nr]
      erg = queue.Queue()

      def im_gui():
         """Läuft im GUI-Thread, legt (ok, text) in die Schlange. / runs in the GUI thread, puts (ok, text) into the queue."""
         try:
            erg.put(start_stopp(k, aktion))
         except Exception as e:
            erg.put((False, str(e)))
      ui_call(im_gui)
      try:
         return erg.get(timeout=10)
      except queue.Empty:
         return False, T.t("c_zustand.zeitueberschreitung", "de")
   return befehl


def start_stopp(k, aktion):
   """GUI-Thread: Start nur mit dem eingestellten Programm, nur mit erkanntem Akku und bestandener Startprüfung;
   Stopp immer. / start only with the set program, detected battery and passed start check; stop always."""
   if aktion == "stopp":
      # Mac-App 0.9.3.1 (vierter Windows-Test): Stopp kurz nach dem Start (Startauftrag läuft noch, KanStatus noch
      # nicht aktiv) wurde verworfen und der Kanal lud weiter – jetzt vormerken, er folgt direkt nach dem Auftrag.
      # 0.9.3.1 (fourth Windows test): a stop right after the start (start job still running, KanStatus not yet
      # active) was dropped and the channel kept charging – now queued, it follows right after the job.
      if getattr(k, "busy", False) or getattr(k, "_start_steht_bevor", False):
         k._stopp_vorgemerkt = True
         return True, T.t("c_zustand.stopp_vorgemerkt", "de")
      if k.KanStatus != KSTAT_AKTIV:
         return True, T.t("vm093k.da_064", "de")
      k.do_stop()
      return True, T.t("vm093k.da_002", "de")
   # Mac-App 0.9.3.1 (fünfter Windows-Test): erst „beschäftigt“ prüfen – läuft schon ein Stopp, ist „läuft bereits“ falsch
   # 0.9.3.1 (fifth Windows test): check "busy" first – while a stop is under way, "already running" is wrong
   if getattr(k, "busy", False):
      return False, T.t("c_zustand.kanal_beschaeftigt", "de")
   if k.KanStatus == KSTAT_AKTIV:
      return True, T.t("vm093k.da_003", "de")
   # Mac-App 0.9.3.1 (vierter Windows-Test): beschäftigter Kanal → klare Antwort statt Wartefenster am Rechner
   # 0.9.3.1: busy channel → clear answer instead of a waiting dialog on the computer
   if getattr(k, "busy", False):
      return False, T.t("c_zustand.kanal_beschaeftigt", "de")
   if k.AkStatus != AKSTAT_AKKU_ANG or not k.CNenn or k.Progr in (None, PROG_UNKNOWN):
      return False, T.t("vm093k.da_065", "de")
   m = k.alc7t.commobject.start_pruefen(k)
   if m:
      # Mac-App 0.9.3: Zeilen mit „; “ verbinden – so übersetzt der Katalog jede Zeile
      # 0.9.3: join lines with "; " so the catalogue translates each line
      return False, T.t("vm093i.u_startpruefung", "de") % "; ".join(z_.strip() for z_ in m.strip().splitlines() if z_.strip())
   # Mac-App 0.9.2: erster Start mit einem nicht am echten Gerät erprobten Treiber nur mit Rückfrage im Programm
   # 0.9.2: first start with a driver not tried on a real device only with the question in the program
   from . import sammlungen
   co = k.alc7t.commobject
   # Mac-App 0.9.2: mit gemeldeter Firmware (neuer als bekannt → erst Rückfrage im Programm)
   # 0.9.2: with the reported firmware (newer than known → question in the program first)
   fw = getattr(co, "version", "") or getattr(k.alc7t, "version", "") or ""
   if sammlungen.erststart_noetig(getattr(co, "b", None), getattr(co, "seriennummer", "") or "", fw):
      from . import firmware as _FW
      if _FW.neuer_als_bekannt(getattr(co, "b", None), fw):
         return False, T.t("firmware_hinweis.api_neuer", "de", fw=_FW.zerlegen(fw)[1])
      return False, T.t("erststart.api_nur_programm", "de")
   # Mac-App 0.9.2: nie ohne Akku starten (sonst wird die Messung nirgends gespeichert)
   # 0.9.2: never start without a battery (else the measurement is stored nowhere)
   from . import programmnamen as _PN094     # Mac-App 0.9.4: neutrale Programmnamen / neutral program names
   hatte = bool(getattr(k, "akku_nr", ""))
   nr = k.akku_vor_start() if hasattr(k, "akku_vor_start") else getattr(k, "akku_nr", "x")
   if not nr:
      return False, T.t("c_zustand.kein_akku_zugeordnet", "de")
   k.von_app = True
   k.do_start()
   if not hatte:
      try:
         from . import akkudb
         akkudb.ereignis(nr, k.schluessel, "start", T.t("vm093e.gestartet_schnittstelle", "de") % (
            _PN094.meldungsname(_PN094.kanal_geraet(k), k.Progr, T.t("detail.v_programm", "de")), nr))
      except Exception:
         _plog.exception("start_stopp: Logbucheintrag zum Start geht verloren")
   return True, T.t("vm093k.da_007", "de") % _PN094.meldungsname(_PN094.kanal_geraet(k), k.Progr)
