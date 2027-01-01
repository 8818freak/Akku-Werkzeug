# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Herstellerneutrale Programmnamen mit der Gerätebezeichnung aus dem Treiber.
# Ohne Qt (läuft auch im Dienst auf dem Raspberry Pi).
# Mac app 0.9.4: manufacturer-neutral program names with the device's own name from the driver.
# No Qt (also runs in the service on the Raspberry Pi).
#
# Warum / why:
#   Gleiche Namen bedeuten je Gerät Verschiedenes: „Refresh“ ist beim SkyRC MC3000 eine Kapazitätsmessung
#   (Laden–Entladen–Laden), beim ALC 8500 dagegen das Auffrischen schadhafter Akkus. Das Programm zeigt deshalb einen
#   eigenen, herstellerneutralen Namen und dazu die Bezeichnung am Gerät, damit die Geräteanleitung nutzbar bleibt:
#   „Kapazität messen (am Gerät: Refresh)“. Die kurze Beschreibung je Gerät steht im Treiber.
#   The same names mean different things per device. The program therefore shows its own neutral name plus the
#   device's name, so the device manual stays usable. The short description per device is in the driver.
#
# Aufbau / structure:
#   Schlüssel        die App-Namen der Programme aus den Treibern (treiberdatei.PROGRAMM_APP: laden, entladen,
#                    entladen_laden, test, auffrischen, zyklisch, wartung, formieren, lagern).
#                    the app names of the programs as used in the drivers.
#   Neutrale Namen   Textkatalog texte/{de,en}/code094_programme.toml, Abschnitt [c_prog094]: n_<schlüssel> (Name),
#                    i_<schlüssel> (allgemeine Erklärung). / neutral names and general explanations from the catalogue.
#   Treiber          je [[programme]]-Eintrag optional:
#                      geraetename     Bezeichnung am Gerät bzw. in seiner Anleitung („Refresh“, „Zyklus“ …)
#                      beschreibung    kurze Beschreibung, was DIESES Gerät tut (Deutsch)
#                      beschreibung_en dieselbe auf Englisch (fehlt sie: Deutsch)
#                      endwert         „geladen“ | „entladen“ | „keiner“ – was der am Ende angezeigte Kapazitätswert
#                                      bedeutet; nur „entladen“ (aus vollem Akku) taugt als Kapazität. Nur mit Beleg.
#                      quelle          Fundstelle für geraetename/endwert (Anleitung, Kapitel/Seite)
#                    Fehlt geraetename, gilt das alte Feld „name“. / per [[programme]] entry, optional fields;
#                    without geraetename the old field "name" applies.
#   Prüfsumme        Diese Anzeigefelder zählen NICHT zur Treiber-Prüfsumme (sammlungen._kanonisch), wie [merkmale]
#                    und [firmware]: Freigaben ungeprüfter Treiber bleiben gültig.
#                    These display fields are NOT part of the driver checksum: releases stay valid.
#
# Gespeicherte Daten / stored data:
#   Datenbank und Verlauf speichern weiter die bisherigen deutschen Programmnamen („Laden“, „Entladen/Laden“,
#   „Test“ …, akkudb.PROGRAMME). Nichts wird umgeschrieben; schluessel() ordnet alte und neue Bezeichnungen (auch
#   „Entl./Laden“, englische Namen, Gerätenamen) dem Programm zu, gespeichert_anzeige() zeigt sie neutral an.
#   Database and history keep the previous German program names. Nothing is rewritten; schluessel() maps old and new
#   names (also abbreviations, English names, device names) to the program, gespeichert_anzeige() shows them neutrally.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Programmprotokoll (protokoll.py) / program log
import re

from . import texte as _T
from .alccore import (PROG_LADEN, PROG_ENTLADEN, PROG_ENTLADEN_LADEN, PROG_TEST, PROG_ZYKLISCH, PROG_REFRESH,
                      PROG_WARTUNG, PROG_FORMIEREN, PROG_LAGERN)

# App-Programmnummer → Schlüssel (wie treiberdatei.PROGRAMM_APP, umgekehrt) / app program number → key
SCHLUESSEL = {PROG_LADEN: "laden", PROG_ENTLADEN: "entladen", PROG_ENTLADEN_LADEN: "entladen_laden",
              PROG_TEST: "test", PROG_ZYKLISCH: "zyklisch", PROG_REFRESH: "auffrischen", PROG_WARTUNG: "wartung",
              PROG_FORMIEREN: "formieren", PROG_LAGERN: "lagern"}
PROG = {s: p for p, s in SCHLUESSEL.items()}
# Reihenfolge für Listen (wie die Kachel) / order for lists (as in the tile)
REIHENFOLGE = ("laden", "entladen_laden", "entladen", "test", "auffrischen", "zyklisch", "wartung", "formieren",
               "lagern")

# Zulässige Werte von endwert / allowed values of endwert
ENDWERT_GELADEN = "geladen"
ENDWERT_ENTLADEN = "entladen"
ENDWERT_KEINER = "keiner"
ENDWERTE = (ENDWERT_GELADEN, ENDWERT_ENTLADEN, ENDWERT_KEINER)

# Reine Anzeigefelder je [[programme]]-Eintrag – nicht in der Treiber-Prüfsumme (sammlungen._kanonisch)
# display-only fields per [[programme]] entry – not part of the driver checksum
ANZEIGEFELDER = ("geraetename", "beschreibung", "beschreibung_en", "endwert", "quelle")

# Bisher gespeicherte bzw. früher angezeigte Namen → Schlüssel (Datenbank, Meßdateinamen, ältere Programmfassungen,
# Kurzformen). Neue Namen kommen aus dem Katalog und den Treibern dazu (siehe _namen()).
# previously stored or displayed names → key (database, file names, older versions, short forms).
_ALT = {
   "laden": "laden", "charge": "laden",
   "entladen": "entladen", "discharge": "entladen",
   "entladen/laden": "entladen_laden", "entl./laden": "entladen_laden", "entladen-laden": "entladen_laden",
   "entl.-laden": "entladen_laden", "discharge/charge": "entladen_laden", "disch./charge": "entladen_laden",
   "dis/chg": "entladen_laden", "automatik (entl./laden)": "entladen_laden",
   "test": "test", "testen": "test",
   "auffrischen": "auffrischen", "refresh": "auffrischen",
   "zyklisch": "zyklisch", "zyklus": "zyklisch", "zyklen": "zyklisch", "cycle": "zyklisch",
   "zyklus (regenerieren)": "zyklisch", "regenerieren": "zyklisch", "regenerieren (zyklen)": "zyklisch",
   "wartung": "wartung", "warten": "wartung", "maintain": "wartung", "maintenance": "wartung",
   "formieren": "formieren", "forming": "formieren", "break_in": "formieren",
   "lagern": "lagern", "storage": "lagern",
}


def _klein(text):
   return re.sub(r"\s+", " ", str(text or "").strip().lower())


_NAMEN = None


def _namen():
   """Alle bekannten Namen (alt, neutral in allen Sprachen) → Schlüssel; einmal gebildet. / all known names → key."""
   global _NAMEN
   if _NAMEN is not None:
      return _NAMEN
   d = dict(_ALT)
   for s in SCHLUESSEL.values():
      for code in _T.sprachen():
         try:
            d.setdefault(_klein(_T.t("c_prog094.n_" + s, code)), s)
            # Mac-App 0.9.4: auch die Kurznamen der Kachel / also the short names of the tile
            if _T.hat("c_prog094.k_" + s):
               d.setdefault(_klein(_T.t("c_prog094.k_" + s, code)), s)
         except Exception:
            _plog.debug("programmnamen._namen: Sprache %s", code, exc_info=True)
   _NAMEN = d
   return d


def _beschreibung(geraet):
   """Treiberbeschreibung aus Beschreibung | Treiberschlüssel | dict mit „treiber“ | None (wie merkmale).
   driver description from a description, a driver key, a dict with "treiber", or None."""
   from . import merkmale as _MK
   return _MK._beschreibung(geraet)


def schluessel(programm, geraet=None):
   """Schlüssel („test“ …) zu einer App-Programmnummer, einem Schlüssel oder einem gespeicherten/angezeigten Namen
   (alt oder neu, deutsch oder englisch, auch Geräte- und Treibernamen); None, wenn unbekannt.
   key for an app program number, a key or a stored/displayed name (old or new, also device names); None if unknown."""
   if programm is None or isinstance(programm, bool):
      return None
   if isinstance(programm, int):
      return SCHLUESSEL.get(programm)
   s = _klein(programm)
   if not s:
      return None
   if s in PROG:
      return s
   # Mit Gerät zuerst dessen Bezeichnungen: „Refresh“ ist beim MC3000 „test“, beim ALC 8500 „auffrischen“
   # with a device its names first: "Refresh" is "test" on the MC3000 but "auffrischen" on the ALC 8500
   b = _beschreibung(geraet) if geraet is not None else None
   for p in (getattr(b, "programme", None) or []):
      if s in (_klein(p.get("geraetename")), _klein(p.get("name"))) and p.get("app") in PROG:
         return p["app"]
   n = _namen().get(s)
   if n:
      return n
   # Treibernamen wie „Charge (Laden)“ oder „Refresh (Laden–Entladen–Laden)“: Teil vor der Klammer
   # driver names like "Charge (Laden)": part before the bracket
   vor = s.split(" (")[0].strip()
   return _ALT.get(vor) if vor != s else None


def prog_nummer(programm, geraet=None):
   """App-Programmnummer (PROG_…) oder None. / app program number or None."""
   s = schluessel(programm, geraet)
   return PROG.get(s) if s else None


def neutral(programm, sprache=None):
   """Herstellerneutraler Name in der Sprache; unbekannt → der übergebene Text (übersetzt) bzw. „?“.
   neutral name in the language; unknown → the given text (translated) or "?"."""
   s = schluessel(programm)
   if s:
      return _T.t("c_prog094.n_" + s, sprache)
   if isinstance(programm, str) and programm:
      return _T.uebersetzen(programm, sprache)
   return "?"


def kurzname(programm, sprache=None):
   """Mac-App 0.9.4 (nach der Testfassung): kurzer Anzeigename für enge Stellen (Kanalfeld der Kachel), z. B.
   „Entl./Laden“ statt „Entladen und laden“; ohne eigenen Kurznamen (c_prog094.k_<schlüssel>) der neutrale Name.
   0.9.4 (after the test build): short display name for narrow places (channel field of the tile); without an own short
   name the neutral name."""
   s = schluessel(programm)
   if s and _T.hat("c_prog094.k_" + s):
      return _T.t("c_prog094.k_" + s, sprache)
   return neutral(programm, sprache)


def erklaerung(programm, sprache=None):
   """Allgemeine Erklärung des neutralen Programms (ohne Gerät). / general explanation (without device)."""
   s = schluessel(programm)
   return _T.t("c_prog094.i_" + s, sprache) if s else ""


def eintrag(geraet, programm):
   """[[programme]]-Eintrag des Treibers zu diesem Programm oder None. / the driver's entry for the program or None."""
   b = _beschreibung(geraet)
   s = schluessel(programm, b)
   if b is None or not s:
      return None
   for p in (getattr(b, "programme", None) or []):
      if p.get("app") == s:
         return p
   return None


def geraetename(geraet, programm):
   """Bezeichnung am Gerät (geraetename, sonst das alte Feld name) oder "". Gerätenamen werden nicht übersetzt: das
   Gerät zeigt sie so an. / the device's name (geraetename, else the old field name) or "". Not translated."""
   p = eintrag(geraet, programm)
   if not p:
      return ""
   return str(p.get("geraetename") or p.get("name") or "")


def beschreibung(geraet, programm, sprache=None):
   """Kurze Beschreibung, was dieses Gerät in dem Programm tut (Treiber), in der Sprache; Rückfall: Deutsch; ohne
   Treiberangabe die allgemeine Erklärung. / short description of what this device does (driver); fallback German;
   without a driver text the general explanation."""
   p = eintrag(geraet, programm)
   s = _T.sprache_pruefen(sprache) if sprache else _T.sprache()
   if p:
      t = (p.get("beschreibung_" + s) if s != "de" else None) or (p.get("beschreibung_en") if s != "de" else None) \
          or p.get("beschreibung")
      if t:
         return str(t)
   return erklaerung(programm, sprache)


def endwert(geraet, programm):
   """„geladen“ | „entladen“ | „keiner“ – Bedeutung des am Ende angezeigten Kapazitätswerts – oder "" (nicht belegt).
   meaning of the capacity value shown at the end, or "" (not documented)."""
   p = eintrag(geraet, programm)
   w = str((p or {}).get("endwert") or "")
   return w if w in ENDWERTE else ""


def _gleich(a, b):
   """Gleicher Name bis auf Schreibweise, Satzzeichen und „und/and“? / same name apart from spelling and "and"?"""
   def n(x):
      x = re.sub(r"\b(und|and)\b", " ", _klein(x))
      return re.sub(r"[^a-z0-9äöüß]", "", x)
   return n(a) == n(b)


def anzeige(geraet, programm, sprache=None):
   """„Neutraler Name (am Gerät: Gerätename)“; ist die Gerätebezeichnung gleich (oder unbekannt), nur der neutrale
   Name. / "neutral name (on the device: device name)"; only the neutral name if equal or unknown."""
   n = neutral(programm, sprache)
   g = geraetename(geraet, programm)
   if not g or _gleich(n, g):
      return n
   # Außer Deutsch: eine Gerätebezeichnung, die nur ein anderes Wort für DASSELBE Programm ist (z. B. „Laden“,
   # „Zyklus“, „Maintain“), entfällt – sonst stünden deutsche Wörter in der englischen Oberfläche. Irreführende Namen
   # („Refresh“ beim MC3000 = Kapazität messen) bleiben immer stehen.
   # Other languages: a device name that is only another word for the SAME program is left out (otherwise German
   # words would appear in the English UI). Misleading names (MC3000 "Refresh" = measure capacity) always stay.
   s = _T.sprache_pruefen(sprache) if sprache else _T.sprache()
   if s != "de" and _namen().get(_klein(g)) == schluessel(programm, geraet):
      return n
   return _T.t("c_prog094.mit_geraet", sprache, neutral=n, geraet=g)


def kanal_geraet(kanal):
   """Treiberbeschreibung zum Kanalobjekt (kanal.alc7t.commobject.b) oder None. / driver description of a channel."""
   return getattr(getattr(getattr(kanal, "alc7t", None), "commobject", None), "b", None)


def meldungsname(geraet, programm, ersatz="?", sprache="de"):
   """Programmname für Meldungen, Logbuch und Gründe: wie anzeige(), Vorgabe Deutsch (gespeicherte Texte sind deutsch,
   die Rückwärtssuche übersetzt sie über c_prog094.mit_geraet_muster); unbekanntes Programm → ersatz.
   program name for messages, the log and reasons: like anzeige(), German by default (stored texts are German, the
   reverse lookup translates them); unknown program → ersatz."""
   if schluessel(programm, geraet) is None:
      return ersatz
   try:
      return anzeige(geraet, programm, sprache)
   except Exception:
      _plog.debug("programmnamen.meldungsname", exc_info=True)
      return neutral(programm, sprache)


def tipp(geraet, programm, sprache=None):
   """Text für einen Tooltip: Gerätebezeichnung, Beschreibung, Bedeutung des Endwerts. / tooltip text."""
   teile = []
   g = geraetename(geraet, programm)
   if g:
      teile.append(_T.t("c_prog094.am_geraet", sprache, geraet=g))
   t = beschreibung(geraet, programm, sprache)
   if t:
      teile.append(t)
   e = endwert(geraet, programm)
   if e:
      teile.append(_T.t("c_prog094.endwert_" + e, sprache))
   return "\n".join(teile)


def gespeichert_anzeige(name, sprache=None):
   """Gespeicherten Programmnamen (Datenbank/Verlauf, alt oder neu) neutral anzeigen; Unbekanntes bleibt (übersetzt)
   stehen. / show a stored program name neutrally; unknown names stay (translated)."""
   if not name:
      return ""
   if schluessel(name):
      return neutral(name, sprache)
   return _T.uebersetzen(str(name), sprache)


def api_felder(geraet, programm, sprache="de"):
   """Zusätzliche Schnittstellenfelder (nur ergänzend, bestehende Felder bleiben unverändert):
   programm_schluessel, programm_neutral, programm_geraet, programm_anzeige, programm_beschreibung, programm_endwert.
   additional interface fields (added only; existing fields stay unchanged)."""
   s = schluessel(programm, geraet)
   if not s:
      return {}
   return dict(programm_schluessel=s, programm_neutral=neutral(s, sprache), programm_geraet=geraetename(geraet, s),
               programm_anzeige=anzeige(geraet, s, sprache), programm_beschreibung=beschreibung(geraet, s, sprache),
               programm_endwert=endwert(geraet, s))


def geraete_liste(geraet, sprache=None):
   """Alle Programme eines Geräts für Geräteinfo, Webseite und Anleitung: Liste von dict(schluessel, neutral, geraet,
   anzeige, beschreibung, endwert, quelle) in Treiberreihenfolge. / all programs of a device, in driver order."""
   b = _beschreibung(geraet)
   erg = []
   for p in (getattr(b, "programme", None) or []):
      s = p.get("app")
      if s not in PROG:
         continue
      erg.append(dict(schluessel=s, neutral=neutral(s, sprache), geraet=geraetename(b, s),
                      anzeige=anzeige(b, s, sprache), beschreibung=beschreibung(b, s, sprache),
                      endwert=endwert(b, s), quelle=str(p.get("quelle") or "")))
   return erg


def pruefen(daten):
   """Anzeigefelder der [[programme]] eines (aufgelösten) Treibers prüfen; Liste deutscher Hinweise (sperren nichts).
   checks the display fields of a driver's [[programme]]; list of German notes (nothing is blocked)."""
   f = []
   for p in (daten or {}).get("programme", []) or []:
      if not isinstance(p, dict):
         continue
      name = p.get("geraetename") or p.get("name") or p.get("app")
      w = p.get("endwert")
      if w is not None and w not in ENDWERTE:
         f.append(_T.t("c_prog094.p_endwert", "de", name=name, wert=w, erlaubt=", ".join(ENDWERTE)))
      if w is not None and not p.get("quelle"):
         f.append(_T.t("c_prog094.p_endwert_quelle", "de", name=name))
      for x in ANZEIGEFELDER:
         if x in p and not isinstance(p[x], str):
            f.append(_T.t("c_prog094.p_text", "de", name=name, feld=x))
   return f
