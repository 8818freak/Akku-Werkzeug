# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (achter Windows-Test): Ergebnis des letzten Vorgangs je Kanal – Endursache bestimmen, dauerhaft
# merken (übersteht Neustarts) und anzeigen, bis der Akku entnommen wird („kein Akku“) oder ein neuer Vorgang läuft.
# Gerätemeldungen (voll/leer/aktiv) haben Vorrang; angezeigt wird es nur, solange der Kanal sonst „bereit“ hieße.
# Ohne Qt: genutzt von Programmfenster (Kachel), Zustandsbild (API/Webseite/Einfach-Seite) und Dienst (Pi).
# 0.9.3 (eighth Windows test): result of the last run per channel – determine the end cause, remember it permanently
# (survives restarts) and show it until the battery is removed ("no battery") or a new run starts. Device states
# (full/empty/active) take precedence; it is only shown while the channel would otherwise read "ready".
# Without Qt: used by the window (tile), the state snapshot (API/web page/simple page) and the service (Pi).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import json
import os
import threading

from . import texte as T

from .alccore import AKSTAT_AKKU_ANG, AKSTAT_AKKU_LEER, AKSTAT_AKKU_VOLL, AKSTAT_FEHLER, AKSTAT_KEIN_AKKU, \
   KSTAT_AKTIV, KSTAT_INAKTIV, dict_akku_status

DATEI = "letzte_ergebnisse.json"
_SPERRE = threading.Lock()
_CACHE = {"pfad": None, "daten": None}

# Schlüssel → (Kachel-Art, Farbcode der Webseite = Zustand mit derselben Farbe wie die Kachel, Ampel der
# Einfach-Seite). Mac-App 0.9.3 (neunter Windows-Test): „von Hand beendet“ grau wie auf der Kachel, nicht grün.
# key → (tile kind, web colour code = state with the same colour as the tile, simple-page traffic light).
# 0.9.3 (ninth Windows test): "stopped by hand" grey as on the tile, not green.
ARTEN = {
   "voll": ("voll", 5, "fertig"),
   "leer": ("leer", 4, "fertig"),
   "geraet": ("voll", 5, "fertig"),
   "hand": ("aus", 1, "frei"),
   "umgestellt": ("aus", 1, "frei"),
   "kapazitaet": ("warnung", 6, "problem"),
   "strom": ("warnung", 6, "problem"),
   "notabschaltung": ("warnung", 6, "problem"),
}


def ende_ergebnis(kanstatus, akstatus, eigener_stopp=False, cgr=False, igr=False, igr_richtung=None,
                  umgestellt=None):
   """Endursache eines Vorgangs als gespeicherter Text (deutsch, wie in der Akku-Datenbank).
   „von Hand beendet“ nur, wenn das Programm (Fenster, Webseite, API, Lotse, Pflege) den Kanal selbst
   abgeschaltet hat; sonst „vom Gerät beendet“ – das Gerät meldet „angeschlossen“ auch nach eigenem Ende.
   end cause of a run as stored text (German, as in the battery database). "stopped by hand" only when the program
   (window, web page, API, pilot, care) switched the channel off itself; otherwise "ended by the device" – the device
   reports "connected" after its own end as well."""
   if cgr:
      return T.t("vm093e.abbruch_grenze", "de")
   if igr:
      return T.t("vm093e.abbruch_hoch", "de") % (igr_richtung or T.t("detail.strom", "de"))
   if umgestellt is not None:
      return T.t("vm093e.umgestellt", "de") % umgestellt
   if kanstatus == KSTAT_INAKTIV and akstatus == AKSTAT_AKKU_ANG:
      return T.t("vm093e.von_hand", "de") if eigener_stopp else T.t("vm093h.vom_geraet", "de")
   return dict_akku_status.get(akstatus, "beendet")


def schluessel_aus(ergebnis):
   """Anzeigeschlüssel zu einem gespeicherten Ergebnis oder None (nichts anzeigen).
   display key for a stored result or None (show nothing)."""
   e = (ergebnis or "").strip()
   if e.startswith("Abbruch: Kapazitätsgrenze"):
      return "kapazitaet"
   if e.startswith("Abbruch"):
      return "strom"
   if e.startswith("am Gerät umgestellt"):
      return "umgestellt"
   return {"von Hand beendet": "hand", "vom Gerät beendet": "geraet",
           dict_akku_status[AKSTAT_AKKU_VOLL]: "voll", dict_akku_status[AKSTAT_AKKU_LEER]: "leer",
           dict_akku_status[AKSTAT_FEHLER]: "notabschaltung"}.get(e)


def kanal_schluessel(gnr, kanal):
   """Speicherschlüssel eines Kanals aus Gerätenummer und Kanal („g1/k2“). / storage key of a channel built from the device number and the channel ("g1/k2")."""
   try:
      return "g%d/k%d" % (int(gnr or 1), int(kanal))
   except (TypeError, ValueError):
      return "g1/k%s" % kanal


def _pfad():
   """Pfad der Zustandsdatei. / path of the state file."""
   from . import plattform
   return os.path.join(plattform.daten_ordner(), DATEI)


def _laden():
   """Daten (mit Zwischenspeicher je Pfad). / data (cached per path)."""
   p = _pfad()
   if _CACHE["pfad"] != p or _CACHE["daten"] is None:
      try:
         with open(p, encoding="utf-8") as f:
            d = json.load(f)
         if not isinstance(d, dict):
            d = {}
      except (OSError, ValueError):
         d = {}
      _CACHE["pfad"], _CACHE["daten"] = p, d
   return _CACHE["daten"]


def _schreiben(d):
   """Atomar schreiben; Fehler nur schlucken (Anzeige, keine Nutzdaten). / write atomically; errors are swallowed."""
   p = _pfad()
   try:
      os.makedirs(os.path.dirname(p), exist_ok=True)
      tmp = p + ".tmp"
      with open(tmp, "w", encoding="utf-8") as f:
         json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
      os.replace(tmp, p)
   except OSError:
      pass


def merken(schl, ergebnis, akku=""):
   """Ergebnis eines beendeten Vorgangs merken (nur anzeigbare). / remember the result of a finished run."""
   if schluessel_aus(ergebnis) is None:
      return loeschen(schl)
   with _SPERRE:
      d = _laden()
      d[schl] = dict(ergebnis=ergebnis, akku=str(akku or ""), zeit=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
      _schreiben(d)


def loeschen(schl):
   """Gemerktes Ergebnis eines Kanals entfernen und die Datei schreiben. / removes the remembered result of a channel and writes the file."""
   with _SPERRE:
      d = _laden()
      if schl in d:
         del d[schl]
         _schreiben(d)


def holen(schl):
   """Eintrag dict(ergebnis, akku, zeit) oder None. / entry or None."""
   with _SPERRE:
      e = _laden().get(schl)
   return dict(e) if isinstance(e, dict) else None


def pruefen(schl, kanstatus, akstatus):
   """Nach jedem Lesen: neuer Vorgang (aktiv) oder Akku entnommen („kein Akku“) → Ergebnis vergessen.
   after each read: new run (active) or battery removed ("no battery") → forget the result."""
   if kanstatus == KSTAT_AKTIV or akstatus == AKSTAT_KEIN_AKKU:
      if schl in _laden():
         loeschen(schl)


def anzeige(schl, kanstatus, akstatus, sprache=None):
   """(schluessel, kachel_art, code, text) solange der Kanal sonst „bereit“ hieße, sonst None.
   (key, tile kind, code, text) while the channel would otherwise read "ready", else None."""
   if kanstatus == KSTAT_AKTIV or akstatus != AKSTAT_AKKU_ANG:
      return None
   e = holen(schl)
   s = schluessel_aus(e.get("ergebnis")) if e else None
   if s is None:
      return None
   art, code, _ampel = ARTEN[s]
   return s, art, code, T.t("ergebnis." + s, sprache)


def feld_setzen(kd, schl, kanstatus, akstatus):
   """Kanaleintrag des Zustandsbilds an die Kachel angleichen (Mac-App 0.9.3, neunter Windows-Test): gleicher Text
   und gleiche Farbart wie im Programmfenster. Gerät meldet voll/leer → „voll“/„leer“; „kein Akku“ → „kein Akku“;
   sonst bereit → Ergebnis des letzten Vorgangs (status/status_en, anzeige_code für die Farbe der Webseite,
   ergebnis_schluessel, ergebnis_ampel für die Einfach-Seite). Der Zahlcode statuscode bleibt der des Geräts
   (Meldungen, MQTT, Lotse).
   aligns the snapshot's channel entry with the tile (same text and colour kind as in the window): device full/empty
   → "full"/"empty"; "no battery" → "no battery"; otherwise ready → result of the last run. The numeric statuscode
   stays the device's (notifications, MQTT, pilot)."""
   code = int(kd.get("statuscode") or 0)
   if code == 5 and akstatus in (AKSTAT_AKKU_VOLL, AKSTAT_AKKU_LEER):
      s = "zustand_voll" if akstatus == AKSTAT_AKKU_VOLL else "zustand_leer"
      kd.update(status=T.t("ergebnis." + s, "de"), status_en=T.t("ergebnis." + s, "en"),
                anzeige_code=5 if akstatus == AKSTAT_AKKU_VOLL else 4)
      return kd
   if code != 1:
      return kd
   if akstatus == AKSTAT_KEIN_AKKU:
      kd.update(status=T.t("ergebnis.zustand_kein_akku", "de"), status_en=T.t("ergebnis.zustand_kein_akku", "en"))
      return kd
   a = anzeige(schl, kanstatus, akstatus, "de")
   if a:
      s, _art, web, text = a
      e = holen(schl) or {}
      kd.update(status=text, status_en=T.t("ergebnis." + s, "en"), anzeige_code=web, ergebnis_schluessel=s,
                ergebnis_ampel=ARTEN[s][2], ergebnis_zeit=e.get("zeit", ""))
   return kd
