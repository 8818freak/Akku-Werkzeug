# -*- coding: utf-8 -*-
# Mac-App 0.8.6: Geräte merken – eigene Ladegeräte dauerhaft kennen (auch ausgeschaltet), Leih- und Testgeräte
# vergessen. Ohne Qt: Programmfenster, Dienst, Schnittstelle und Ladelotse teilen diese Logik.
# Mac app 0.8.6: remember devices – know own chargers permanently (even switched off), forget loan and test
# devices. No Qt: window, service, interface and charging pilot share this logic.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Datei „Geraete.json“ im Datenordner / file "Geraete.json" in the data folder:
#   {"version": 1, "ausgeschaltete_anbieten": false,
#    "geraete": [{"id": "m1a2b3c4", "merken": "eigen"|"leih"|null, "modell": "alc8500-2", "modellname": "ALC 8500-2",
#                 "port": "/dev/cu.usbserial-…", "name": "A8", "kennung": "…", "version": "…", "seriennummer": "…",
#                 "kanaele": 4, "akkutypen": ["NiCd", …], "fuehler": [1], "erstmals": "…", "zuletzt_verbunden": "…",
#                 "gefragt": "…"}]}
# merken null = neu verbunden, noch nicht entschieden (Frage offen). / null = newly connected, not decided yet.
#
# Wiedererkennen: gleiches Modell (Treiberschlüssel) und – wenn beide Seiten eine Seriennummer kennen – gleiche
# Seriennummer, sonst gleiche Schnittstelle. Ein ausgeschaltetes Gerät kennt keine Seriennummer, darum zählt dann
# die Schnittstelle. / recognising: same model and – if both sides know a serial number – same serial number,
# otherwise the same port. A switched-off device reports no serial number, so the port counts then.
#
# Leih- und Testgeräte: nie vom Ladelotsen angeboten; beim Programmende bzw. Dienstende vergessen (im Programm auch
# aus der Liste der eingerichteten Ladegeräte entfernt). / loan and test devices: never offered by the pilot;
# forgotten at program/service end (in the program also removed from the configured chargers).
#
# „Auch ausgeschaltete eigene Geräte anbieten“ ist ab Werk AUS: Mathias wünschte es „wenn aktiviert“, und ein
# Vorschlag für ein Gerät, das gerade nicht antwortet, ist ein zusätzlicher Handgriff – das soll man bewußt wählen.
# "also offer switched-off own devices" is OFF by default: requested "when activated", and suggesting a device that
# does not answer right now costs an extra step – a deliberate choice.
#
import logging as _logging
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import hashlib
import json
import os
import threading

EIGEN, LEIH = "eigen", "leih"
WERTE = (EIGEN, LEIH)
TEXTE = {EIGEN: T.KText("app_uebersicht.eigenes_geraet"), LEIH: T.KText("app_uebersicht.leih_testgeraet"),
         None: T.KText("c_geraetemerker.nicht_entschieden")}
TEXTE_EN = {EIGEN: T.t("app_uebersicht.eigenes_geraet", "en"), LEIH: T.t("app_uebersicht.leih_testgeraet", "en"),
            None: T.t("c_geraetemerker.nicht_entschieden", "en")}

_LOCK = threading.RLock()
_CACHE = {"pfad": None, "mtime": None, "daten": None}


# =========================================================================== Datei / file
def _datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Geraete.json")


def _leer():
   return {"version": 1, "ausgeschaltete_anbieten": False, "geraete": []}


def _lesen():
   """Inhalt der Datei (zwischengespeichert nach Änderungszeit). / file content (cached by mtime)."""
   p = _datei()
   try:
      mt = os.path.getmtime(p)
   except OSError:
      mt = None
   if _CACHE["pfad"] == p and _CACHE["mtime"] == mt and _CACHE["daten"] is not None:
      return json.loads(json.dumps(_CACHE["daten"]))
   d = _leer()
   if mt is not None:
      try:
         with open(p, encoding="utf-8") as f:
            x = json.load(f)
         if isinstance(x, dict):
            d.update(x)
            d["geraete"] = [g for g in (d.get("geraete") or []) if isinstance(g, dict) and g.get("id")]
            # Mac-App 0.9.2: fehlende Felder (eigener Name, Aufstellort, Kanalnamen) ergänzen, „name“ bleibt
            # Mac app 0.9.2: add missing fields (own name, location, channel names), "name" stays as it is
            for g in d["geraete"]:
               _migrieren(g)
      except (OSError, ValueError):
         pass
   _CACHE.update(pfad=p, mtime=mt, daten=d)
   return json.loads(json.dumps(d))


def _schreiben(d):
   """Schreibt atomar (erst *.neu, dann os.replace) und frischt den Zwischenspeicher auf.
      Writes atomically (first *.neu, then os.replace) and refreshes the cache."""
   p = _datei()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   tmp = p + ".neu"
   with open(tmp, "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(tmp, p)
   try:
      mt = os.path.getmtime(p)
   except OSError:
      mt = None
   _CACHE.update(pfad=p, mtime=mt, daten=json.loads(json.dumps(d)))


def _jetzt():
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def _neue_id(modell, port, sn):
   h = hashlib.sha1(("%s|%s|%s|%s" % (modell, port, sn, _jetzt())).encode("utf-8")).hexdigest()
   return "m" + h[:8]


# =========================================================================== Abfragen / queries
def liste():
   """Alle gemerkten Einträge (Kopie). / all remembered entries (copy)."""
   with _LOCK:
      return _lesen()["geraete"]


def eintrag(merk_id):
   return next((g for g in liste() if g.get("id") == merk_id), None)


def _passt(g, modell, port, sn):
   """Gleiches Modell; Seriennummer entscheidet, wenn beide eine haben, sonst die Schnittstelle.
      Same model; the serial number decides when both have one, otherwise the port."""
   if (g.get("modell") or "") != (modell or ""):
      return False
   gsn = (g.get("seriennummer") or "").strip()
   sn = (sn or "").strip()
   if gsn and sn:
      return gsn == sn
   return bool(port) and (g.get("port") or "") == port


def finden(modell, port, sn="", eintraege=None):
   """Gemerkter Eintrag zu Modell/Schnittstelle/Seriennummer oder None. / remembered entry or None."""
   for g in (liste() if eintraege is None else eintraege):
      if _passt(g, modell, port, sn):
         return g
   return None


def status(modell, port, sn=""):
   """(merken, merk_id): merken "eigen" | "leih" | None (unbekannt oder unentschieden).
   (remember, id): remember "eigen" | "leih" | None (unknown or undecided) for the device."""
   g = finden(modell, port, sn)
   return (g.get("merken"), g.get("id")) if g else (None, None)


def ausgeschaltete_anbieten():
   """Einstellung „auch ausgeschaltete eigene Geräte im Ladelotsen anbieten“ (ab Werk aus).
   setting "also offer switched-off own devices in the pilot" (off by default)."""
   with _LOCK:
      return bool(_lesen().get("ausgeschaltete_anbieten", False))


def ausgeschaltete_anbieten_setzen(an):
   """Speichert die Einstellung „ausgeschaltete anbieten“. / stores the "offer switched-off devices" setting."""
   with _LOCK:
      d = _lesen()
      d["ausgeschaltete_anbieten"] = bool(an)
      _schreiben(d)


# =========================================================================== Ändern / change
def verbunden(modell, port, sn="", name="", modellname="", kennung="", version="", kanaele=None, akkutypen=None,
              fuehler=None):
   """Ein Gerät hat sich verbunden: Eintrag anlegen (merken = None → Frage offen) oder Angaben auffrischen.
   Liefert den Eintrag. / a device connected: create the entry (merken None → question open) or refresh it."""
   with _LOCK:
      d = _lesen()
      g = finden(modell, port, sn, d["geraete"])
      neu = g is None
      if neu:
         g = dict(id=_neue_id(modell, port, sn), merken=None, modell=modell or "", erstmals=_jetzt(),
                  anzeigename="", ort="", kanalnamen={})      # Mac-App 0.9.2 / Mac app 0.9.2
         d["geraete"].append(g)
      g.update(port=port or g.get("port", ""), zuletzt_verbunden=_jetzt())
      for k, v in (("seriennummer", sn), ("name", name), ("modellname", modellname), ("kennung", kennung),
                   ("version", version)):
         if v:
            g[k] = str(v)
      if kanaele:
         g["kanaele"] = int(kanaele)
      if akkutypen is not None:
         g["akkutypen"] = list(akkutypen)
      if fuehler is not None:
         g["fuehler"] = [int(x) for x in fuehler]
      _schreiben(d)
      return dict(g, neu=neu)


def setzen(merk_id, merken, name=None):
   """Merk-Status ändern ("eigen" | "leih"). Liefert den Eintrag oder None. / change the status."""
   if merken not in WERTE:
      raise ValueError(T.KText("c_geraetemerker.merken_eigen_leih"))
   with _LOCK:
      d = _lesen()
      g = next((x for x in d["geraete"] if x.get("id") == merk_id), None)
      if g is None:
         return None
      g["merken"] = merken
      g["gefragt"] = _jetzt()
      if name is not None:
         g["name"] = str(name)[:60]
      _schreiben(d)
      return dict(g)


def merken_fuer(modell, port, sn, merken, **angaben):
   """Eintrag (falls nötig) anlegen und gleich entscheiden. / create the entry if needed and decide at once."""
   g = verbunden(modell, port, sn, **angaben)
   return setzen(g["id"], merken)


def vergessen(merk_id):
   """Eintrag löschen. Liefert den gelöschten Eintrag oder None. / delete the entry."""
   with _LOCK:
      d = _lesen()
      g = next((x for x in d["geraete"] if x.get("id") == merk_id), None)
      if g is None:
         return None
      d["geraete"] = [x for x in d["geraete"] if x.get("id") != merk_id]
      _schreiben(d)
      return g


def leih_vergessen():
   """Alle Leih- und Testgeräte vergessen (Programm-/Dienstende). Liefert die vergessenen Einträge.
   forget all loan and test devices (program/service end); returns the forgotten entries."""
   with _LOCK:
      d = _lesen()
      weg = [g for g in d["geraete"] if g.get("merken") == LEIH]
      if weg:
         d["geraete"] = [g for g in d["geraete"] if g.get("merken") != LEIH]
         _schreiben(d)
      return weg


def ohne_leih(konfig_liste, weg):
   """Konfigurierte Geräteliste ohne die vergessenen Leihgeräte (Programmfenster, Einstellung „geraete“).
   configured device list without the forgotten loan devices."""
   return [e for e in konfig_liste if not any(_passt(g, e.get("modell"), e.get("port"), "") for g in weg)]


# =========================================================================== Fähigkeiten / capabilities
def faehigkeiten(co):
   """(kanaele, akkutypen, fuehler) aus dem Treiber, soweit bekannt. / from the driver, as far as known."""
   b = getattr(co, "b", None)
   kanaele, typen, fuehler = None, [], []
   if b is None:
      return kanaele, typen, fuehler
   try:
      kanaele = int(getattr(b, "kanaele", 0) or 0) or None
   except (TypeError, ValueError):
      kanaele = None
   try:
      from .alccore import dict_akku_typ
      for t, n in sorted(dict_akku_typ.items()):
         try:
            if b.typ_nach_app(t, "") is not None:
               typen.append(n)
         except Exception:
            _plog.debug("faehigkeiten: Typ wird in der Fähigkeitenliste ausgelassen", exc_info=True)
   except Exception:
      _plog.debug("faehigkeiten: Fähigkeiten unvollständig", exc_info=True)
   try:
      fuehler = [int(x) for x in (getattr(b, "daten", {}) or {}).get("kanaele", {}).get("fuehler", [])]
   except (ValueError, TypeError, AttributeError):
      fuehler = []
   return kanaele, typen, fuehler


# =========================================================================== Schnittstelle / interface
def api_liste(bild_geraete, en=False):
   """Geräteliste für GET /api/v1/geraete: eingerichtete Geräte (aus dem Zustandsabbild, mit Merk-Status) und
   gemerkte, aber nicht eingerichtete. / device list: configured devices with status plus remembered-only ones."""
   eintraege = liste()
   erg, gesehen = [], set()
   for g in bild_geraete or []:
      m = finden(g.get("treiber") or "", g.get("port") or "", g.get("seriennummer") or "", eintraege)
      if m:
         gesehen.add(m["id"])
      merken = m.get("merken") if m else None
      erg.append(dict(
         id=g.get("id"), merk_id=m.get("id") if m else None, eingerichtet=True, verbunden=bool(g.get("verbunden")),
         name=g.get("name") or (m or {}).get("name", ""), modell=g.get("modell") or (m or {}).get("modellname", ""),
         treiber=g.get("treiber", ""), port=g.get("port", ""), merken=merken,
         merken_text=(TEXTE_EN if en else TEXTE).get(merken), frage_offen=bool(m) and merken is None,
         kennung=g.get("kennung") or (m or {}).get("kennung", ""), version=(m or {}).get("version", ""),
         seriennummer=(m or {}).get("seriennummer", ""),
         kanaele=(m or {}).get("kanaele") or len(g.get("kanaele") or []) or None,
         akkutypen=(m or {}).get("akkutypen", []), zuletzt_verbunden=(m or {}).get("zuletzt_verbunden", "")))
   for m in eintraege:
      if m["id"] in gesehen:
         continue
      merken = m.get("merken")
      erg.append(dict(id=None, merk_id=m["id"], eingerichtet=False, verbunden=False, name=m.get("name", ""),
                      modell=m.get("modellname", ""), treiber=m.get("modell", ""), port=m.get("port", ""),
                      merken=merken, merken_text=(TEXTE_EN if en else TEXTE).get(merken),
                      frage_offen=merken is None, kennung=m.get("kennung", ""), version=m.get("version", ""),
                      seriennummer=m.get("seriennummer", ""), kanaele=m.get("kanaele"),
                      akkutypen=m.get("akkutypen", []), zuletzt_verbunden=m.get("zuletzt_verbunden", "")))
   # Mac-App 0.9.2: eigener Name, Aufstellort, Kanalnamen und Anzeige nur ERGÄNZT (alte Apps lesen weiter „name“)
   # Mac app 0.9.2: own name, location, channel names and display only ADDED (old apps keep reading "name")
   sp = "en" if en else "de"
   # DE: Mac-App 0.9.3.1 (zweiter Windows-Test): „akkutypen“ sind reine Anzeigenamen des Treibers – mit lang=en
   #     übersetzt („Blei“ → „Lead-acid“); gespeichert bleibt im Merker der deutsche Name.
   # EN: 0.9.3.1 (second Windows test): "akkutypen" are plain display names of the driver – translated with lang=en;
   #     the remembered entry keeps the German name.
   if en:
      from . import texte as _T
      for x in erg:
         x["akkutypen"] = [_T.uebersetzen(a, "en") if isinstance(a, str) else a for a in x.get("akkutypen") or []]
   return [dict(x, **anzeige_felder(x, sp)) for x in erg]


def merk_id_aufloesen(wert, bild_geraete):
   """„geraet“ der Änderungsaufrufe: Merk-ID (m…) oder Geräte-ID (g1 …). / merk id or device id."""
   wert = str(wert or "")
   if eintrag(wert):
      return wert
   for g in api_liste(bild_geraete):
      if g.get("id") == wert and g.get("merk_id"):
         return g["merk_id"]
   return None


# =========================================================================== Mac-App 0.9.2: eigene Namen / own names
# Mac-App 0.9.2: Eigene Namen für Ladegeräte („Großer ALC“), Aufstellort („Arbeitszimmer Regal“) und Namen je Kanal
# („Hochstrom“). Felder je Eintrag: anzeigename, ort, kanalnamen {"1": "…"}; „name“ (automatisch, Modellname) bleibt
# unverändert. Anzeige überall in zwei Zeilen: Zeile 1 eigener Name · Aufstellort (ohne eigenen Namen Hersteller ·
# Typ), Zeile 2 Hersteller · Typ · Firmware – die Gerätedaten bleiben immer sichtbar. Knappe Texte (Meldungen, MQTT,
# AGFEO, Ladelotse) nehmen anzeige(): „Großer ALC (ALC 7000 Expert)“.
# Mac app 0.9.2: own names for chargers, location and names per channel. Fields per entry: anzeigename, ort,
# kanalnamen {"1": "…"}; "name" (automatic, model name) stays unchanged. Display everywhere in two lines: line 1 own
# name · location (without own name manufacturer · type), line 2 manufacturer · type · firmware – the device data
# always stay visible. Short texts (notifications, MQTT, AGFEO, charging pilot) use anzeige().
MAX_NAME = 40                 # Höchstlänge je Name/Ort / maximum length per name/location
_GIDS = {}                    # Geräte-ID (g1 …) → Angaben aus dem letzten Zustandsbild / device id → snapshot data
_HERSTELLER = {}              # Treiberschlüssel → (Typ, Hersteller) / driver key → (type, manufacturer)


def bereinigen(text, laenge=MAX_NAME):
   """Steuerzeichen entfernen, Leerraum zusammenfassen, auf „laenge“ Zeichen kürzen.
      Removes control characters, collapses white space, cuts to "laenge" characters."""
   import unicodedata
   # Zeilenumbruch/Tabulator → Leerzeichen, übrige Steuerzeichen fallen weg / line breaks, tabs → space, others go
   t = "".join(" " if (c in "\t\n\r" or unicodedata.category(c) in ("Zl", "Zp")) else
               ("" if unicodedata.category(c) in ("Cc", "Cf") else c) for c in str(text or ""))
   return " ".join(t.split())[:laenge].strip()


def _kanalnamen_bereinigen(werte):
   """{"1": "Hochstrom"} – nur Kanalnummern 1…99, leere Namen fallen weg. / only channels 1…99, empty names dropped."""
   erg = {}
   if not isinstance(werte, dict):
      return erg
   for k, v in werte.items():
      try:
         nr = int(str(k).strip())
      except (TypeError, ValueError):
         continue
      v = bereinigen(v)
      if 1 <= nr <= 99 and v:
         erg[str(nr)] = v
   return erg


def _migrieren(g):
   """Fehlende Felder mit Standardwerten ergänzen (alte Geraete.json bleibt lesbar, nichts geht verloren).
      Adds missing fields with defaults (an old Geraete.json stays readable, nothing is lost)."""
   g["anzeigename"] = str(g.get("anzeigename") or "")
   g["ort"] = str(g.get("ort") or "")
   g["kanalnamen"] = _kanalnamen_bereinigen(g.get("kanalnamen"))
   return g


def benennen(merk_id, anzeigename=None, ort=None, kanalnamen=None):
   """Eigenen Namen, Aufstellort und/oder Kanalnamen setzen (None = unverändert, "" = löschen; kanalnamen ersetzt
   die bisherigen ganz). Liefert den Eintrag oder None. / sets own name, location and/or channel names (None =
   unchanged, "" = delete; kanalnamen replaces the previous ones). Returns the entry or None."""
   with _LOCK:
      d = _lesen()
      g = next((x for x in d["geraete"] if x.get("id") == merk_id), None)
      if g is None:
         return None
      if anzeigename is not None:
         g["anzeigename"] = bereinigen(anzeigename)
      if ort is not None:
         g["ort"] = bereinigen(ort)
      if kanalnamen is not None:
         g["kanalnamen"] = _kanalnamen_bereinigen(kanalnamen)
      _schreiben(d)
      return dict(g)


def anlegen(modell, port, name="", modellname=""):
   """Eintrag für ein eingerichtetes, aber noch nie verbundenes Gerät anlegen (ohne Merk-Entscheidung), damit es
   einen eigenen Namen bekommen kann. Liefert den (vorhandenen oder neuen) Eintrag.
   creates an entry for a configured but never connected device (no remember decision) so it can be named."""
   with _LOCK:
      d = _lesen()
      g = finden(modell, port, "", d["geraete"])
      if g is None:
         g = dict(id=_neue_id(modell, port, ""), merken=None, modell=modell or "", port=port or "",
                  erstmals=_jetzt(), name=str(name or ""), modellname=str(modellname or ""), anzeigename="",
                  ort="", kanalnamen={})
         d["geraete"].append(g)
         _schreiben(d)
      return dict(g)


def orte():
   """Bisherige Aufstellorte (häufigste zuerst) als Vorschläge – wie akkuliste.einsatzorte() für Akkus.
      Previous locations (most frequent first) as suggestions – like akkuliste.einsatzorte() for batteries."""
   zaehler = {}
   for g in liste():
      o = str(g.get("ort") or "").strip()
      if o:
         zaehler[o] = zaehler.get(o, 0) + 1
   return sorted(zaehler, key=lambda o: (-zaehler[o], o.lower()))


def bild_merken(geraete):
   """Geräte-IDs (g1 …) aus einem Zustandsbild merken, damit anzeige("g1") den Eintrag findet.
      Remembers the device ids of a snapshot so anzeige("g1") finds the entry."""
   for g in geraete or []:
      if isinstance(g, dict) and g.get("id"):
         _GIDS[str(g["id"])] = dict(merk_id=g.get("merk_id"), name=g.get("name", ""), modell=g.get("modell", ""),
                                    treiber=g.get("treiber", ""), port=g.get("port", ""),
                                    seriennummer=g.get("seriennummer", ""))


def bild_ergaenzen(geraete):
   """Zustandsbild: Anzeigefelder je Gerät ergänzen und die Geräte-IDs merken (Zustand.setzen, für Programm und
   Dienst gleich). Fehler ändern nichts am Bild. / adds display fields per device and remembers the ids."""
   try:
      bild_merken(geraete)
      eintraege = {g["id"]: g for g in liste()}
      erg = []
      for g in geraete:
         if not isinstance(g, dict):
            erg.append(g)
            continue
         f = anzeige_felder(g, eintraege=eintraege)
         kn = f.get("kanalnamen") or {}
         # je Kanal nur der eigene Name (sprachneutral) / per channel only the own name (language neutral)
         kan = [dict(k, kanalname=kn.get(str(k.get("nr")), "")) if isinstance(k, dict) else k
                for k in (g.get("kanaele") or [])]
         erg.append(dict(g, kanaele=kan, **f) if "kanaele" in g else dict(g, **f))
      return erg
   except Exception:
      _plog.exception("bild_ergaenzen: gesamte Ergänzung des Gerätebildes entfällt")
      return geraete


def _typ_hersteller(treiber):
   """(Typ, Hersteller) aus der Treiberdatei (zwischengespeichert). / (type, manufacturer) from the driver file."""
   treiber = str(treiber or "")
   if not treiber:
      return "", ""
   if treiber not in _HERSTELLER:
      try:
         from . import treiberdatei
         b = treiberdatei.beschreibung(treiber)
         _HERSTELLER[treiber] = (getattr(b, "name", "") or "", getattr(b, "hersteller", "") or "") if b else ("", "")
      except Exception:
         _plog.debug("_typ_hersteller: Herstellername leer", exc_info=True)
         _HERSTELLER[treiber] = ("", "")
   return _HERSTELLER[treiber]


def _aufloesen(x, eintraege=None):
   """(Eintrag oder None, Grunddaten) zu Merk-ID, Geräte-ID (g1), Kennung oder einem dict (Eintrag, Zustandsbild,
   API-Zeile). / (entry or None, base data) for a merk id, device id, identity string or a dict."""
   def such(mid):
      """Eintrag zur Merk-ID, aus eintraege falls übergeben, sonst aus dem Speicher.
      entry for the merk id, from eintraege if given, else from storage."""
      if not mid:
         return None
      if eintraege is not None:
         return eintraege.get(mid)
      return eintrag(mid)
   basis = {}
   e = None
   if isinstance(x, dict):
      if "merk_id" in x or str(x.get("id") or "")[:1] == "g":
         # Zustandsbild oder API-Zeile: modell = Modellname, treiber = Schlüssel / snapshot or API row
         basis = dict(name=x.get("name", ""), modellname=x.get("modell", ""), treiber=x.get("treiber", ""),
                      version=x.get("version", ""))
         e = such(x.get("merk_id"))
         if e is None and x.get("id") in _GIDS:
            e = such(_GIDS[x["id"]].get("merk_id"))
         if e is None and x.get("treiber") and x.get("port"):
            # erst nach dem Zustandsbild gemerkt: über Modell/Schnittstelle finden / remembered after the snapshot
            e = finden(x.get("treiber"), x.get("port"), x.get("seriennummer") or "",
                       list(eintraege.values()) if eintraege is not None else None)
      else:
         # Eintrag aus Geraete.json: frisch lesen, sonst so nehmen / entry: read fresh, else take as is
         e = such(x.get("id")) or x
   elif x is not None:
      s = str(x)
      e = such(s)
      if e is None and s in _GIDS:
         b = _GIDS[s]
         basis = dict(name=b.get("name", ""), modellname=b.get("modell", ""), treiber=b.get("treiber", ""))
         e = such(b.get("merk_id"))
         if e is None and b.get("treiber") and b.get("port"):
            e = finden(b["treiber"], b["port"], b.get("seriennummer") or "",
                       list(eintraege.values()) if eintraege is not None else None)
      if e is None and s and not basis:
         e = next((g for g in (eintraege.values() if eintraege is not None else liste())
                   if s in (g.get("kennung"), g.get("seriennummer"))), None)
   return e, basis


def _teile(x, eintraege=None):
   """Bausteine der Anzeige: eigen, ort, name (automatisch), typ, hersteller, fw, kanalnamen.
      Building blocks of the display."""
   e, b = _aufloesen(x, eintraege)
   e = e or {}
   if not e and not b:
      return None
   treiber = e.get("modell") or b.get("treiber") or ""
   typ_t, hersteller = _typ_hersteller(treiber)
   typ = e.get("modellname") or b.get("modellname") or typ_t
   return dict(eigen=bereinigen(e.get("anzeigename")), ort=bereinigen(e.get("ort")),
               name=e.get("name") or b.get("name") or typ, typ=typ, hersteller=hersteller,
               fw=str(e.get("version") or b.get("version") or "").strip(),
               kanalnamen=_kanalnamen_bereinigen(e.get("kanalnamen")),
               treiber=treiber)       # Mac-App 0.9.2: für den Firmware-Hinweis / for the firmware notice


def fw_zusatz(treiber, fw, sprache_=None):
   """Mac-App 0.9.2: Zusatz zur Firmware in Zeile 2, z. B. „– neuere 2.06 bekannt“ (firmware.py); sonst "".
      0.9.2: suffix to the firmware in line 2, e.g. "– newer 2.06 known"; else ""."""
   if not (treiber and fw):
      return ""
   try:
      from . import firmware
      return firmware.zusatz_fuer(treiber, fw, sprache_ or "de")
   except Exception:
      _plog.debug("fw_zusatz: Firmware-Zusatz", exc_info=True)
      return ""


def _fw_text(fw, sprache_=None):
   if not fw:
      return ""
   if fw[:2].upper() == "FW":
      return fw                    # schon „FW 1.6“ / already "FW 1.6"
   from . import texte
   return texte.t("geraetename.firmware", sprache_ or "de", fw=fw)


def anzeige_zeilen(kennung_oder_eintrag, sprache_=None, eintraege=None):
   """(Zeile 1, Zeile 2): „Großer ALC · Arbeitszimmer Regal“ / „ELV · ALC 7000 Expert · FW 1.6“. Ohne eigenen Namen
   steht Hersteller · Typ (· Ort) oben und die Firmware unten. Unbekannt → ("", "").
   (line 1, line 2); without own name manufacturer · type (· location) on top and the firmware below."""
   p = _teile(kennung_oder_eintrag, eintraege)
   if p is None:
      return "", ""
   fw = _fw_text(p["fw"], sprache_)
   zs = fw_zusatz(p.get("treiber"), p["fw"], sprache_)      # Mac-App 0.9.2: „– neuere 2.06 bekannt“
   if fw and zs:
      fw = fw + " " + zs
   if p["eigen"]:
      z1 = " · ".join(t for t in (p["eigen"], p["ort"]) if t)
      z2 = " · ".join(t for t in (p["hersteller"], p["typ"], fw) if t)
   else:
      z1 = " · ".join(t for t in (p["hersteller"], p["name"], p["ort"]) if t)
      z2 = fw
   return z1, z2


def anzeige(kennung_oder_eintrag, mit_ort=True, sprache_=None, eintraege=None):
   """Kurze Anzeige für knappe Texte: „Großer ALC (ALC 7000 Expert · Arbeitszimmer Regal)“; ohne eigenen Namen der
   Modellname („ALC 7000 Expert (Arbeitszimmer Regal)“). Unbekannt → "". Angenommen werden Merk-ID, Geräte-ID (g1),
   Kennung/Seriennummer oder ein dict (Eintrag, Zustandsbild, API-Zeile).
   short display for terse texts; without own name the model name; unknown → "". Accepts merk id, device id (g1),
   identity/serial number or a dict (entry, snapshot, API row)."""
   p = _teile(kennung_oder_eintrag, eintraege)
   if p is None:
      return ""
   ort = p["ort"] if mit_ort else ""
   if p["eigen"]:
      zusatz = " · ".join(t for t in (p["typ"] if p["typ"] != p["eigen"] else "", ort) if t)
      return "%s (%s)" % (p["eigen"], zusatz) if zusatz else p["eigen"]
   n = p["name"] or p["typ"]
   return "%s (%s)" % (n, ort) if (n and ort) else (n or ort)


def kanal_name(kennung_oder_eintrag, kanal, sprache_=None, eintraege=None):
   """„Kanal 1 – Hochstrom“ bzw. „Kanal 1“ (Sprache: Vorgabe Programmsprache). / "channel 1 – high current"."""
   from . import texte
   try:
      nr = int(kanal)
   except (TypeError, ValueError):
      nr = 0
   p = _teile(kennung_oder_eintrag, eintraege) or {}
   n = (p.get("kanalnamen") or {}).get(str(nr), "")
   if n:
      return texte.t("geraetename.kanal_mit_name", sprache_, nr=nr, name=n)
   return texte.t("geraetename.kanal", sprache_, nr=nr)


def kanal_anzeige(kennung_oder_eintrag, kanal, sprache_=None, mit_ort=False, eintraege=None):
   """„Großer ALC (ALC 7000 Expert) · Kanal 1 – Hochstrom“; ohne bekanntes Gerät nur der Kanal.
      device display and channel; without a known device only the channel."""
   g = anzeige(kennung_oder_eintrag, mit_ort, sprache_, eintraege)
   k = kanal_name(kennung_oder_eintrag, kanal, sprache_, eintraege)
   return "%s · %s" % (g, k) if g else k


def anzeige_felder(kennung_oder_eintrag, sprache_=None, eintraege=None):
   """API-Felder: anzeigename, ort, kanalnamen, anzeige, anzeige_zeile1, anzeige_zeile2, hersteller, firmware.
      API fields for device and state answers."""
   p = _teile(kennung_oder_eintrag, eintraege)
   if p is None:
      return dict(anzeigename="", ort="", kanalnamen={}, anzeige="", anzeige_zeile1="", anzeige_zeile2="",
                  hersteller="", firmware="", firmware_hinweis=None, firmware_abdeckung=None)
   z1, z2 = anzeige_zeilen(kennung_oder_eintrag, sprache_, eintraege)
   # Mac-App 0.9.2: firmware_hinweis (dict oder None) – nur zusätzlich, nie eingespielt / only additional
   fh = fa = None
   if p.get("treiber") and p["fw"]:
      try:
         from . import firmware
         fh = firmware.hinweis_fuer(p["treiber"], p["fw"], sprache_ or "de")
         # Mac-App 0.9.4: Firmware außerhalb „abgedeckt“ (nur Hinweis) / firmware not covered (notice only)
         fa = firmware.abdeckung_fuer(p["treiber"], p["fw"], sprache_ or "de")
      except Exception:
         _plog.debug("anzeige_felder: Firmware-Hinweis", exc_info=True)
         fh = fa = None
   return dict(anzeigename=p["eigen"], ort=p["ort"], kanalnamen=p["kanalnamen"],
               anzeige=anzeige(kennung_oder_eintrag, True, sprache_, eintraege), anzeige_zeile1=z1,
               anzeige_zeile2=z2, hersteller=p["hersteller"], firmware=p["fw"], firmware_hinweis=fh,
               firmware_abdeckung=fa)
