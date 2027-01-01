# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Ereignisse für Systemmitteilungen der Webseite (Web-Notification-API bei offenem Tab).
#
# Kleiner Ringpuffer im Speicher (höchstens 200 Einträge), gespeist aus
#   - Kanal-Übergängen des Zustandsbilds (fertig, Fehler, Abbruch ohne Fertigmeldung, Flachkopf-/„kein Akku“-Hinweis;
#     0.9.3: selbst gestoppt → „gestoppt“ statt Fehler, siehe stopp_merken),
#   - allen Aufrufen von meldungen.melden() (Erinnerungen, Fühler-Warnungen, Ladelotse, Flachkopf, System) –
#     unabhängig davon, ob die Meldungs-Zustellung (MQTT/AGFEO/Webhook, ab Werk aus) eingeschaltet ist; hier wird
#     nichts nach außen geschickt, die Webseite holt die Einträge selbst ab (GET /api/v1/ereignisse?seit=…).
# Jeder Eintrag hat eine fortlaufende Kennung (id) und die Kennung des Programmlaufs (lauf): so zeigt der Browser
# nichts doppelt (auch nicht in mehreren Tabs: Notification-„tag“ = lauf-id), und nach einem Neustart weiß die Seite,
# daß neu gezählt wird. Gleiche Meldung zum selben Kanal innerhalb von 20 s wird zusammengefaßt (0.9.4: nur bei
# gleichem Text oder als Doppelmeldung desselben Kanal-Übergangs; Warnungen nie mit anderem Text, siehe _zusammen).
# Kein Push über Apple/Google/Mozilla, kein Service-Worker.
#
# 0.9.3: events for system notifications of the web page (Web Notification API while a tab is open). Small in-memory
# ring buffer fed by channel transitions and by every meldungen.melden() call (independent of the delivery switch;
# nothing is sent anywhere, the page fetches the entries). Every entry has a running id plus the run id, so the
# browser shows nothing twice (notification tag = run-id) and notices restarts; the same kind for the same channel
# within 20 s is merged (0.9.4: only with the same text or as duplicate of the same channel transition; warnings
# never with a different text, see _zusammen). No push via Apple/Google/Mozilla, no service worker.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import secrets
import threading
import time

from . import texte as T

MAX = 200
ZUSAMMEN_S = 20
LAUF = secrets.token_hex(4)          # Kennung dieses Programmlaufs / id of this program run
_SPERRE = threading.Lock()
_LISTE = []
_NAECHSTE = [1]


def _jetzt():
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def _zusammen(e, art, text, akku, geraet, kanal):
   """Mac-App 0.9.4: True, wenn das neue Ereignis nur eine Doppelmeldung des Eintrags e ist.
   Zusammengefaßt wird (gleiche Art, gleiches Gerät, verträglicher Akku vorausgesetzt):
     - gleicher Text (dieselbe Meldung zweimal), oder
     - gleicher echter Kanal (kanal gesetzt) und keine Warnung: derselbe Kanal-Übergang aus zwei Quellen
       (Zustandsbild-Beobachter und melden(), z. B. „fertig“ mit/ohne mAh, „kein Akku“ vom Flachkopf-Hinweis).
   Meldungen ohne Kanal (Fühler, System) mit anderem Text und Warnungen mit anderem Text bleiben getrennt:
   zwei ausfallende Fühler, Übertemperatur nach Fühlerausfall oder die Entwarnung dürfen nie verschluckt werden.
   0.9.4: True if the new event is only a duplicate of entry e. Merged (same kind, same device, compatible battery
   required): same text (the same message twice), or the same real channel (kanal set) and not a warning: the same
   channel transition from two sources (state observer and melden(), e.g. "fertig" with/without mAh, flat-top
   "no battery"). Messages without channel (sensors, system) or warnings with a different text stay separate: two
   failing sensors, over-temperature after a sensor failure or the all-clear must never be swallowed."""
   if e["art"] != art or e["geraet"] != str(geraet or "") or e["kanal"] != kanal:
      return False
   if not (e["akku"] == str(akku or "") or not akku or not e["akku"]):
      return False
   if e["text"] == str(text or ""):
      return True
   return bool(geraet) and kanal is not None and art != "warnung"


def aufnehmen(art, text, text_en=None, akku="", geraet="", kanal=None, quelle=""):
   """Ereignis aufnehmen → id (bzw. id des zusammengefaßten Eintrags). art wie konto.MELDUNGEN.
   add an event → id (or the id of the merged entry). art as in konto.MELDUNGEN."""
   from . import konto
   if art not in dict(konto.MELDUNGEN):
      return 0
   t = time.monotonic()
   with _SPERRE:
      for e in reversed(_LISTE):
         if t - e["_t"] > ZUSAMMEN_S:
            break
         if _zusammen(e, art, text, akku, geraet, kanal):
            # zusammenfassen: längeren (ausführlicheren) Text behalten / merge: keep the longer text
            if len(text or "") > len(e["text"]):
               e["text"], e["text_en"] = text, text_en or text
            return e["id"]
      e = dict(id=_NAECHSTE[0], zeit=_jetzt(), art=art, text=str(text or ""), text_en=str(text_en or text or ""),
               akku=str(akku or ""), geraet=str(geraet or ""), kanal=kanal, quelle=quelle, _t=t)
      _NAECHSTE[0] += 1
      _LISTE.append(e)
      del _LISTE[:-MAX]
      return e["id"]


def liste(seit=0, arten=None, geraete=None, englisch=False, grenze=50):
   """Einträge mit id > seit (höchstens grenze, die neuesten). arten: Menge erlaubter Arten (None = alle); geraete:
   nur diese Geräte (leer/None = alle). → dict(lauf, letzte, ereignisse).
   entries with id > seit; arten = allowed kinds (None = all); geraete = only these devices."""
   try:
      seit = int(seit or 0)
   except (TypeError, ValueError):
      seit = 0
   with _SPERRE:
      letzte = _NAECHSTE[0] - 1
      aus = []
      for e in _LISTE:
         if e["id"] <= seit:
            continue
         if arten is not None and e["art"] not in arten:
            continue
         if geraete and e["geraet"] and e["geraet"] not in geraete:
            continue
         x = {k: v for k, v in e.items() if not k.startswith("_") and k not in ("text_en", "quelle")}
         if englisch:
            x["text"] = e["text_en"] or e["text"]
         aus.append(x)
   return dict(lauf=LAUF, letzte=letzte, ereignisse=aus[-int(grenze):])


def leeren():
   """Nur für Tests. / tests only."""
   with _SPERRE:
      del _LISTE[:]
      _STOPPS.clear()


# Mac-App 0.9.3: vom Benutzer ausgelöste Stopps je Kanal merken (Programm-Knopf, Webseite/App/MQTT über
# zustand.ausfuehren, Abbruch im Ladelotsen). Endet ein laufender Kanal danach ohne Fertigmeldung, ist das kein
# Fehler, sondern „gestoppt“ (Art „fertig“). Die Marke gilt STOPP_FRIST_S Sekunden und wird beim nächsten Übergang
# bzw. beim nächsten Start verbraucht. Abbrüche ohne eigenen Stopp (kein Akku, Gerät bricht ab) bleiben Fehler.
# 0.9.3: remember user-triggered stops per channel (program button, web/app/MQTT via zustand.ausfuehren, abort in the
# charging pilot). If a running channel then ends without a finish report, that is not an error but "stopped" (kind
# "fertig"). The mark is valid for STOPP_FRIST_S seconds and is consumed by the next transition or the next start.
# Aborts without an own stop (no battery, device aborts) stay errors.
STOPP_FRIST_S = 120
_STOPPS = {}                           # (gid, kanal) → monotonic Zeit / time


def stopp_merken(gid, kanal):
   """Eigenen Stopp für einen Kanal vormerken (gid wie im Zustandsbild, z. B. „g1“).
   remember an own stop for a channel (gid as in the snapshot, e.g. "g1")."""
   try:
      sch = (str(gid), int(kanal))
   except (TypeError, ValueError):
      return
   with _SPERRE:
      _STOPPS[sch] = time.monotonic()


def _stopp_holen(gid, kanal):
   """True, wenn für den Kanal ein frischer eigener Stopp vorgemerkt war (die Marke wird verbraucht).
   True if a fresh own stop was remembered for the channel (the mark is consumed)."""
   with _SPERRE:
      t = _STOPPS.pop((str(gid), int(kanal)), None)
   return t is not None and time.monotonic() - t <= STOPP_FRIST_S


# --------------------------------------------------------------------------- Kanal-Übergänge / channel transitions
class Beobachter(object):
   """Hängt sich an ein Zustand-Objekt (zustand.beobachter) und erkennt Übergänge je Kanal. Erstes Bild nur merken.
   attaches to a Zustand object and detects transitions per channel; the first snapshot is only remembered."""

   def __init__(self, zustand):
      self.zustand = zustand
      self.letzt = {}                  # (gid, nr) → (statuscode, flachkopf_hinweis)

   def starten(self):
      """Am Zustand und am Ladelotsen anmelden. / register with the state and the charging pilot."""
      if self.zustand is not None and self._neu not in self.zustand.beobachter:
         self.zustand.beobachter.append(self._neu)
      try:
         from . import lotse
         lotse.BEOBACHTER.append(self._lotse)
      except Exception:
         _plog.warning("Beobachter.starten: Beobachter-Anmeldung", exc_info=True)

   def stoppen(self):
      """Abmelden. / unregister."""
      try:
         self.zustand.beobachter.remove(self._neu)
      except (ValueError, AttributeError):
         pass
      try:
         from . import lotse
         lotse.BEOBACHTER.remove(self._lotse)
      except Exception:
         pass

   def _lotse(self, text, nummer):
      """Hinweis des Ladelotsen (Umstecken, nächster Schritt) als Ereignis „lotse“. / pilot hint as event."""
      try:
         from . import api_texte as AT
         en = AT.en(text) or text
      except Exception:
         _plog.debug("Beobachter._lotse: Übersetzung", exc_info=True)
         en = text
      aufnehmen("lotse", text, en, nummer, "", None, "lotse")

   def _neu(self, bild):
      try:
         self.verarbeiten(bild)
      except Exception:
         pass                          # nie den Zustand stören / never disturb the state

   def verarbeiten(self, bild):
      for g in (bild or {}).get("geraete", []):
         for k in g.get("kanaele", []):
            sch = (g.get("id"), int(k.get("nr") or 0))
            neu = (k.get("statuscode"), k.get("flachkopf_hinweis") or "")
            alt = self.letzt.get(sch)
            self.letzt[sch] = neu
            if alt is None or alt == neu:
               continue
            gname = g.get("anzeige") or g.get("name") or g.get("modell") or g.get("id") or ""
            kname = (" – %s" % k["kanalname"]) if k.get("kanalname") else ""
            titel = T.t("c_ereignisse.titel", "de") % (gname, sch[1], kname)
            titel_en = T.t("c_ereignisse.titel", "en") % (gname, sch[1], kname)
            akku = k.get("akku") or ""
            mit_akku = (T.t("c_ereignisse.mit_akku", "de") % akku) if akku else ""
            mit_akku_en = (T.t("c_ereignisse.mit_akku", "en") % akku) if akku else ""
            a, n = alt[0], neu[0]
            if a not in (2, 3, 4) and n in (2, 3, 4):
               _stopp_holen(sch[0], sch[1])      # neuer Lauf: alte Stopp-Marke verwerfen / new run: drop old mark
            if a in (2, 3, 4) and n == 1 and _stopp_holen(sch[0], sch[1]):
               # Mac-App 0.9.3: selbst gestoppt → „gestoppt“, keine Fehlermeldung / own stop → "stopped", no error
               aufnehmen("fertig", T.t("c_ereignisse.gestoppt", "de") % (titel, mit_akku),
                         T.t("c_ereignisse.gestoppt", "en") % (titel_en, mit_akku_en),
                         akku, sch[0], sch[1], "stopp")
            elif a in (2, 3, 4) and n == 5:
               mah = (", %d mAh" % round(k["kapazitaet_mah"])) if k.get("kapazitaet_mah") else ""
               aufnehmen("fertig", T.t("c_ereignisse.fertig", "de") % (titel, mit_akku, mah),
                         T.t("c_ereignisse.fertig", "en") % (titel_en, mit_akku_en, mah), akku, sch[0], sch[1], "kanal")
            elif a in (2, 3, 4) and n == 6:
               aufnehmen("fehler", T.t("c_ereignisse.fehler", "de") % (titel, mit_akku),
                         T.t("c_ereignisse.fehler", "en") % (titel_en, mit_akku_en),
                         akku, sch[0], sch[1], "kanal")
            elif a in (2, 3, 4) and n in (0, 1):
               # Abbruch ohne Fertigmeldung (von Hand gestoppt, kein Akku, Verbindung weg)
               # abort without finish (stopped by hand, no battery, connection lost)
               # Mac-App 0.9.3: eigene Stopps sind oben schon „gestoppt“; hier bleibt Stopp am Gerät oder kein Akku
               # 0.9.3: own stops are already "stopped" above; what remains is a stop at the device or no battery
               k_ = "c_ereignisse.verbindung_verloren" if n == 0 else "c_ereignisse.abgebrochen"
               aufnehmen("fehler", T.t(k_, "de") % (titel, mit_akku), T.t(k_, "en") % (titel_en, mit_akku_en),
                         akku, sch[0], sch[1], "kanal")
            if neu[1] and neu[1] != alt[1]:
               from . import flachkopf as FK
               aufnehmen("fehler", T.t("c_ereignisse.kein_akku", "de") % (titel, mit_akku, FK.hinweis("de")),
                         T.t("c_ereignisse.kein_akku", "en") % (titel_en, mit_akku_en, FK.hinweis("en")),
                         akku, sch[0], sch[1], "flachkopf")
