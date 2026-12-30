# -*- coding: utf-8 -*-
# Mac-App-Erweiterung zu pyalc7t (GPLv2 oder später), Version 3.2:
# Freischaltungen je Gerät (Modell + Seriennummer) für Parametergruppen, die die Treiberdatei erst nach einer
# Prüfung am Gerät zum Schreiben freigibt (z. B. Lagerspannung „z“ des ALC 8500-2). Gespeichert wird, welche
# Felder am Gerät bestätigt wurden; nur diese dürfen geändert werden.
# Mac app extension to pyalc7t (GPLv2 or later), version 3.2:
# per-device (model + serial number) unlocks for parameter groups the driver file only allows writing after
# a check at the device (e.g. storage voltage „z“). Stores which fields were confirmed; only those may change.
from . import texte as T
import datetime
import json
import os


def _datei():
   """Pfad der Freischaltungsdatei im Datenordner. / path of the unlock file in the data folder."""
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Freischaltungen.json")


def _laden():
   """Alle Freischaltungen lesen; fehlt die Datei oder ist sie kaputt, gibt es keine.
   reads all unlocks; if the file is missing or broken there are none."""
   try:
      with open(_datei(), encoding="utf-8") as f:
         return json.load(f)
   except (OSError, ValueError):
      return {}


def _schluessel(modell, seriennummer, art):
   return "%s|%s|%s" % (modell, (seriennummer or "").strip(), art)


def kennung(b, art):
   """Mac-App 3.4.1: SHA-256 der AUFGELÖSTEN Definition der Parametergruppe (Befehle, Felder, Lagen, Grenzen –
   inkl. aller basiert_auf-Stufen). Ändert sie sich, gilt eine frühere Freischaltung nicht mehr.
   SHA-256 of the RESOLVED parameter group definition; if it changes, an earlier unlock no longer applies."""
   import hashlib
   g = (b.parameter or {}).get(art) or {}
   t = json.dumps(g, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
   return hashlib.sha256(t.encode("utf-8")).hexdigest()


def felder(modell, seriennummer, art, kennung_=None):
   """Bestätigte Felder (Liste) oder []. Ohne Seriennummer keine Freischaltung. Mit kennung_: nur gültig, wenn
   die Gruppendefinition seit der Freischaltung gleich ist (Einträge von vor 3.4.1 bekommen beim ersten Lesen
   die heutige Kennung). / confirmed fields or []; with kennung_ only while the group definition is unchanged."""
   if not (seriennummer or "").strip():
      return []
   d = _laden()
   k = _schluessel(modell, seriennummer, art)
   e = d.get(k, {})
   if not e:
      return []
   if kennung_:
      if not e.get("kennung"):
         e["kennung"] = kennung_          # Altbestand übernehmen / adopt legacy entry
         d[k] = e
         _speichern(d)
      elif e["kennung"] != kennung_:
         return []
   return list(e.get("felder", []))


def definition_geaendert(modell, seriennummer, art, kennung_):
   """True, wenn eine Freischaltung besteht, die Gruppendefinition sich aber geändert hat. / unlock exists but
   the definition changed."""
   e = _laden().get(_schluessel(modell, seriennummer, art), {})
   return bool(e and e.get("kennung") and e["kennung"] != kennung_)


def _speichern(d):
   """Speichert über eine .neu-Datei und os.replace, damit nie eine halbe Datei entsteht.
   saves via a .neu file and os.replace so a half-written file never remains."""
   os.makedirs(os.path.dirname(_datei()), exist_ok=True)
   with open(_datei() + ".neu", "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(_datei() + ".neu", _datei())


def setzen(modell, seriennummer, art, bestaetigt, zuordnung=None, kennung_=None):
   """Bestätigte Felder speichern (ergänzt frühere); ohne Seriennummer wird nicht freigeschaltet.
   stores confirmed fields (adds to earlier ones); without a serial number there is no unlock."""
   if not (seriennummer or "").strip():
      raise ValueError(T.t("c_freischaltung.ohne_seriennummer_kann_nicht_freigeschaltet", "de"))
   d = _laden()
   k = _schluessel(modell, seriennummer, art)
   alt = d.get(k, {})
   if kennung_ and alt.get("kennung") and alt["kennung"] != kennung_:
      alt = {}                          # Definition geändert: frühere Felder verfallen / definition changed
   fl = sorted(set(alt.get("felder", [])) | set(bestaetigt))
   d[k] = dict(modell=modell, seriennummer=seriennummer.strip(), art=art, felder=fl,
               zuordnung=dict(alt.get("zuordnung", {}), **(zuordnung or {})),
               datum=datetime.datetime.now().isoformat(timespec="seconds"))
   if kennung_:
      d[k]["kennung"] = kennung_
   _speichern(d)
   return fl


def entziehen(modell, seriennummer, art):
   """Nimmt die Freischaltung einer Parametergruppe für ein Gerät zurück.
   revokes the unlock of a parameter group for one device."""
   d = _laden()
   if d.pop(_schluessel(modell, seriennummer, art), None) is not None:
      # Mac-App 0.9.2: über _speichern (.neu + os.replace) statt direkt – nie eine halbe Datei
      # Mac app 0.9.2: via _speichern (.neu + os.replace) instead of directly – never a half-written file
      _speichern(d)


def geaendert(vorher, nachher):
   """Feldnamen, deren Rohwert sich zwischen zwei Lesungen geändert hat. / fields whose raw value changed."""
   return [k for k in vorher if k in nachher and vorher[k] != nachher[k]]


def plausibel(satz, werte):
   """Plausibilitätsprüfung gelesener Werte gegen min/max der Felder. Liefert (Hinweise, cp_verdacht).
   cp_verdacht: Muster des ChargeProfessional-3.0-Fehlers (Antwort ab dem Befehlsbuchstaben gelesen und so
   zurückgeschrieben → erster Wert beginnt mit 7Ah = „z“ bzw. alle Werte um ein Byte verschoben).
   Plausibility check of read values against field min/max. Returns (hints, cp_suspected)."""
   hinweise = []
   for f in satz.felder:
      if f.name not in werte or f.art != "zahl":
         continue
      a = f.anzeige(werte[f.name])
      if a is None:
         continue
      if (f.min is not None and a < f.min - 1e-9) or (f.max is not None and a > f.max + 1e-9):
         hinweise.append(T.t("c_freischaltung.liegt_ausserhalb", "de") % (f.titel, ("%g" % a).replace(".", ","), f.einheit,
                         ("%g" % f.min).replace(".", ","), ("%g" % f.max).replace(".", ","), f.einheit))
   roh = [werte[f.name] for f in satz.felder if f.name in werte and f.bytes == 2]
   cp = bool(roh) and (roh[0] >> 8) == 0x7A
   if not cp and len(roh) >= 2 and hinweise:
      # um ein Byte verschoben: Rohwerte passen erst, wenn man Byte-Grenzen neu bildet
      # shifted by one byte: raw values only fit once the byte boundaries are rebuilt
      folge = b"".join(r.to_bytes(2, "big") for r in roh)
      vers = [int.from_bytes(folge[i:i + 2], "big") for i in range(1, len(folge) - 1, 2)]
      cp = any(2000 <= v <= 5000 for v in vers) and not any(2000 <= r <= 5000 for r in roh)
   return hinweise, cp
