# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Etiketten-Einstellungen ohne Qt – „Vorhandene Etiketten“, „immer diese verwenden“, „Etikett
# drucken?“ nach Anlegen/Erstaufnahme, „Freie Hälfte bei ungerader Anzahl“ (Rollen mit zwei Etiketten je Seite wie
# Dymo 11353) und die Sammel-Warteschlange. Gemeinsam für Programm, Dienst, Webseite und API.
# Mac app 0.7.0: label settings without Qt – "labels on hand", "always use this one", "print label?" after creating/
# first check-in, "free half with an odd count" (rolls with two labels per page such as Dymo 11353) and the collect
# queue. Shared by window, service, web page and API.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import datetime
import json
import os
import threading

from . import etiketten_bauform as EB
from . import texte as T                    # Mac-App 0.9.3.1: Texte aus dem Katalog / texts from the catalogue

NAME = "pyalc7t"
NACH_ANLEGEN = (("fragen", "fragen"), ("immer", T.KText("vm093c.ew_immer")), ("nie", "nie"))
UNGERADE = (("doppelt", T.KText("vm093c.ew_doppelt")),
            ("sammeln", T.KText("vm093c.ew_sammeln")),
            ("leer", T.KText("vm093c.ew_leer")))
_LOCK = threading.Lock()


# --------------------------------------------------------------------------- Einstellungen / settings
def _get(schluessel, vorgabe):
   """Einstellung lesen, bei jedem Fehler die Vorgabe. / reads a setting, the default on any error."""
   try:
      from .alcconfig import ALCCONFIG
      return ALCCONFIG.get(NAME, schluessel, vorgabe)
   except Exception:
      return vorgabe


def _put(schluessel, wert):
   """Einstellung setzen und sofort speichern (Fehler still). / sets a setting and saves it at once (errors ignored)."""
   try:
      from .alcconfig import ALCCONFIG
      ALCCONFIG.put(NAME, schluessel, wert)
      ALCCONFIG.save()
   except Exception:
      pass


def vorhandene():
   """Angehakte Etiketten (MEDIEN-Schlüssel). Leer = nichts angehakt, alle werden angeboten.
   checked labels (MEDIEN keys); empty = none checked, all are offered."""
   w = _get("etiketten_vorhanden", [])
   if isinstance(w, str):
      try:
         w = json.loads(w) if w else []
      except ValueError:
         w = []
   return [m for m in (w or []) if m in EB.MEDIEN]


def vorhandene_setzen(liste):
   _put("etiketten_vorhanden", [m for m in (liste or []) if m in EB.MEDIEN])


def immer_diese():
   """„Immer diese verwenden“: MEDIEN-Schlüssel oder "" (nur gültig, wenn genau dieses Etikett vorhanden ist).
   Mac-App 0.9.4: = „alles auf eine Etikettenart“ der Etiketten-Einstellung (etiketten_einstellung).
   "always use this one": MEDIEN key or "" (only valid if that label is on hand). 0.9.4: = "everything on one label
   type" of the label setting."""
   from . import etiketten_einstellung as ES
   d = ES.laden()
   m = d["arten"][0] if d["modus"] == "eine" and d["arten"] else ""
   v = vorhandene()
   if m not in EB.MEDIEN or (v and m not in v):
      return ""
   return m


def immer_setzen(medium):
   """„Immer diese“ setzen; Mac-App 0.9.4: in der neuen Einstellung = „alles auf eine Etikettenart“ (bzw. ohne Art).
   sets "always this one"; 0.9.4: in the new setting = "everything on one label type" (or without a type)."""
   medium = medium if medium in EB.MEDIEN else ""
   _put("etiketten_immer", medium)
   from . import etiketten_einstellung as ES
   if ES.gespeichert():
      d = ES.laden()
      if medium:
         d["modus"], d["arten"] = "eine", [medium]
      elif d["modus"] == "eine":
         d["arten"] = []
      ES.speichern(d)


def erlaubt(medium):
   v = vorhandene()
   return not v or medium in v


def nach_anlegen():
   """„Etikett drucken?“ nach Anlegen bzw. Erstaufnahme: fragen | immer | nie (ab Werk fragen).
   "print label?" after creating/first check-in: ask | always | never (default ask)."""
   w = _get("etikett_nach_anlegen", "fragen")
   return w if w in dict(NACH_ANLEGEN) else "fragen"


def nach_anlegen_setzen(w):
   _put("etikett_nach_anlegen", w if w in dict(NACH_ANLEGEN) else "fragen")


def ungerade_regel():
   """Freie Hälfte bei ungerader Anzahl: doppelt (Vorgabe) | sammeln | leer.
   free half with an odd count: doppelt (default) | sammeln | leer."""
   w = _get("etikett_ungerade", "doppelt")
   return w if w in dict(UNGERADE) else "doppelt"


def ungerade_setzen(w):
   _put("etikett_ungerade", w if w in dict(UNGERADE) else "doppelt")


# --------------------------------------------------------------------------- Auswahl / choice
def _flaeche(m):
   """Ungefähre Etikettenfläche in mm² für den Größenvergleich (Endlos: Druckhöhe × 40 mm).
      Approximate label area in mm² for the size comparison (continuous: print height × 40 mm)."""
   d = EB.MEDIEN.get(m, {})
   if d.get("art") == "endlos":
      return float(d.get("druckhoehe", 10)) * 40.0
   if d.get("art") == "bogen":
      from .etiketten_formate import FORMATE
      f = FORMATE.get(d.get("fmt") or "")
      return float(f["b"] * f["h"]) if f else 600.0
   return float(d.get("b", 20) or 20) * float(d.get("h", 20) or 20)


def passend(bauform, medium=None, art=None):
   """(medium, art) unter den vorhandenen Etiketten: „immer diese“ hat Vorrang, sonst das gewünschte Etikett, wenn
   es vorhanden ist, sonst das vorhandene mit der ähnlichsten Größe. Nie ein nicht angehaktes Etikett vorschlagen
   (nur 11353 angehakt → nie 11355).
   (media, kind) among the labels on hand: "always" wins, else the wanted one if on hand, else the closest size."""
   v = vorhandene()
   bf_arten = EB.arten(bauform) if bauform in EB.BAUFORMEN else ["wickel", "fahne", "flach"]

   def art_fuer(m, gewuenscht):
      """Gewünschte Etikettenart, wenn die Bauform sie kennt; sonst flach (Pack) oder wickel.
         Wanted label kind if the cell type knows it; else flat (pack) or wrap."""
      if gewuenscht in bf_arten:
         return gewuenscht
      if bauform == "Pack" and "flach" in bf_arten:
         return "flach"
      return "wickel" if "wickel" in bf_arten else bf_arten[0]

   im = immer_diese()
   if im:
      return im, art_fuer(im, art)
   if medium and (not v or medium in v):
      return medium, art_fuer(medium, art)
   if not v:
      return medium or EB.STANDARD["medium"], art_fuer(medium, art)
   ziel = _flaeche(medium) if medium in EB.MEDIEN else 250.0
   art_ziel = EB.MEDIEN.get(medium, {}).get("art")

   def familie(x):
      import re as _re
      return _re.match(r"[a-z]+", x).group(0) if _re.match(r"[a-z]+", x) else x
   # zuerst derselbe Drucker (dymo…, ql…), dann dieselbe Art (Rolle/Bogen/Band), dann die ähnlichste Größe
   # first the same printer family, then the same kind, then the closest size
   m = min(v, key=lambda x: (medium is not None and familie(x) != familie(medium),
                             art_ziel is not None and EB.MEDIEN[x].get("art") != art_ziel,
                             abs(_flaeche(x) - ziel), v.index(x)))
   return m, art_fuer(m, art)


# --------------------------------------------------------------------------- ungerade Anzahl / odd count
def plaetze(cfg):
   """Etiketten je Seite einer Rolle (11353: 2), Bögen/Bänder: 1 (Bögen haben eigene Startposition).
   labels per roll page (11353: 2); sheets/tapes: 1."""
   m = EB.MEDIEN.get((cfg or {}).get("medium"), {})
   if m.get("art") == "bogen" or not m.get("seite"):
      return 1
   return max(1, len(m.get("plaetze") or [1]))


def ist_bogen(cfg):
   return EB.MEDIEN.get((cfg or {}).get("medium"), {}).get("art") == "bogen"


def _datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "etikett_warteschlange.json")


def _lesen():
   """Warteschlange lesen; kaputte oder fehlende Datei → leer. / reads the queue; broken or missing file → empty."""
   try:
      with open(_datei(), encoding="utf-8") as f:
         d = json.load(f)
      return d if isinstance(d, list) else []
   except (OSError, ValueError):
      return []


def _schreiben(d):
   """Warteschlange atomar schreiben (*.neu + os.replace). / writes the queue atomically (*.neu + os.replace)."""
   p = _datei()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   tmp = p + ".neu"
   with open(tmp, "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(tmp, p)


def _cfg_schluessel(cfg):
   """Mac-App 0.9.2: Sammelschlüssel = die Seite (Etikett/Rolle), nicht die ganze Einstellung – Akkus verschiedener
   Bauform füllen gemeinsam eine Seite (vorher: je Bauform eigene Warteschlange, die Seite wurde nie voll).
   0.9.2: collect key = the page (label/roll), not the whole setting – batteries of different cell sizes fill one
   page together (before: one queue per cell size, the page never filled)."""
   return json.dumps({"medium": (cfg or {}).get("medium")}, sort_keys=True, ensure_ascii=False)


def _ohne_drucker(cfg):
   return {k: v for k, v in (cfg or {}).items() if k != "drucker"}


def _eintrag(nummer, cfg_e, cfg):
   """Druckeintrag: bloße Nummer, wenn die Einstellung gleich ist, sonst (nummer, eigene Einstellung).
   print entry: plain number if the setting is the same, else (number, own setting)."""
   return str(nummer) if _ohne_drucker(cfg_e) == _ohne_drucker(cfg) else (str(nummer), dict(cfg_e))


def _zerlegen(e, cfg):
   """(nummer, cfg) aus einem Eintrag (Nummer oder (nummer, cfg)). / (number, cfg) from an entry."""
   if isinstance(e, (tuple, list)):
      return str(e[0]), dict(e[1] or {})
   return str(e), dict(cfg or {})


def aufteilen(nummern, cfg, regel=None, kopien=1):
   """Etiketten für eine Rolle mit mehreren Etiketten je Seite aufteilen.
   Liefert dict(drucken=[einträge], gesammelt=[nummern], aufgefuellt=n, regel, wartend=n, plaetze=n).
   doppelt: freie Plätze mit demselben Akku füllen; leer: frei lassen; sammeln: Rest in die Warteschlange (und
   vorher Wartende desselben Etiketts mitnehmen, auch anderer Bauform – dann als (nummer, cfg)).
   split labels for a roll with several labels per page; waiting labels of the same roll (also other cell sizes,
   then as (number, cfg)) are taken along."""
   regel = regel if regel in dict(UNGERADE) else ungerade_regel()
   # Einträge: Nummer oder (nummer, cfg) / entries: number or (number, cfg)
   liste = [e if isinstance(e, (tuple, list)) else str(e) for e in nummern for _ in range(max(1, int(kopien or 1)))]
   n = plaetze(cfg)
   erg = dict(drucken=list(liste), gesammelt=[], aufgefuellt=0, regel=regel, wartend=0, plaetze=n)
   if n <= 1:
      return erg
   if regel == "sammeln":
      schl = _cfg_schluessel(cfg)
      with _LOCK:
         d = _lesen()
         # Schlüssel aus der gespeicherten Einstellung (auch Einträge älterer Fassungen) / key from the stored cfg
         wartend = [(e["nummer"], e.get("cfg") or cfg) for e in d if _cfg_schluessel(e.get("cfg")) == schl]
         rest_d = [e for e in d if _cfg_schluessel(e.get("cfg")) != schl]
         alle = wartend + [_zerlegen(e, cfg) for e in liste]
         k = len(alle) // n * n
         erg["drucken"] = [_eintrag(x, c, cfg) for x, c in alle[:k]]
         erg["gesammelt"] = [x for x, _c in alle[k:]]
         erg["wartend"] = len(alle) - k
         jetzt = datetime.datetime.now().replace(microsecond=0).isoformat()
         rest_d += [dict(nummer=x, schluessel=schl, cfg=c, zeit=jetzt) for x, c in alle[k:]]
         _schreiben(rest_d)
      return erg
   frei = (-len(liste)) % n
   if regel == "doppelt" and frei and liste:
      erg["drucken"] = liste + [liste[-1]] * frei
      erg["aufgefuellt"] = frei
   return erg


def warteschlange():
   """[dict(nummer, cfg, zeit)] aller gesammelten Etiketten.
   [dict(number, cfg, time)] of all collected labels in the queue."""
   with _LOCK:
      return [dict(nummer=e["nummer"], cfg=e.get("cfg") or {}, zeit=e.get("zeit", ""),
                   medium=(e.get("cfg") or {}).get("medium", "")) for e in _lesen()]


def anzahl():
   return len(warteschlange())


def stand(cfg):
   """Mac-App 0.9.2: (wartend, plaetze) für die Seite dieses Etiketts – für „1 von 2 gesammelt“.
   0.9.2: (waiting, places) for this label's page – for "1 of 2 collected"."""
   schl = _cfg_schluessel(cfg)
   with _LOCK:
      return sum(1 for e in _lesen() if _cfg_schluessel(e.get("cfg")) == schl), plaetze(cfg)


def entnehmen(auffuellen=True):
   """Warteschlange leeren und als [(cfg, druckliste, original)] je Seite (Etikett) liefern; Einträge der Druckliste
   sind Nummern oder (nummer, cfg). Ungerade Reste werden (auffuellen) mit einem zweiten Etikett des letzten Akkus
   aufgefüllt. / empty the queue, grouped per page (label); entries are numbers or (number, cfg)."""
   with _LOCK:
      d = _lesen()
      _schreiben([])
   gruppen = {}
   for e in d:
      c = e.get("cfg") or {}
      g = gruppen.setdefault(_cfg_schluessel(c), (c, []))
      g[1].append(_eintrag(e["nummer"], c, g[0]))
   aus = []
   for cfg, nrn in gruppen.values():
      n = plaetze(cfg)
      frei = (-len(nrn)) % n if n > 1 else 0
      druck = nrn + [nrn[-1]] * frei if (auffuellen and frei) else list(nrn)
      aus.append((cfg, druck, nrn))
   return aus


def zurueckstellen(gruppen):
   """Entnommene Gruppen (z. B. nach einem Druckfehler) wieder einreihen: [(cfg, _, original)].
   puts taken groups back into the queue (e.g. after a print error)."""
   jetzt = datetime.datetime.now().replace(microsecond=0).isoformat()
   with _LOCK:
      d = _lesen()
      for cfg, _druck, original in gruppen:
         for e in original:
            x, c = _zerlegen(e, cfg)
            d.append(dict(nummer=x, schluessel=_cfg_schluessel(c), cfg=c, zeit=jetzt))
      _schreiben(d)


def einreihen(nummern, cfg):
   """Etiketten vorn in die Warteschlange stellen (z. B. nach einem Druckfehler). / put labels at the queue front."""
   jetzt = datetime.datetime.now().replace(microsecond=0).isoformat()
   neu = []
   for e in nummern:
      x, c = _zerlegen(e, cfg)
      neu.append(dict(nummer=x, schluessel=_cfg_schluessel(c), cfg=c, zeit=jetzt))
   with _LOCK:
      d = _lesen()
      _schreiben(neu + d)


def gespeicherte_vorgaben():
   """Mac-App 0.9.2: Inhalt der Etiketten wie zuletzt im Programm eingestellt (Felder, Code, Inhalt, Falz, Maße der
   Fahne/des Aufklebers) – damit Handy/Webseite dieselben Etiketten erzeugen wie der Desktop. Bauform, Etikett und
   Drucker kommen je Akku bzw. Drucker dazu. / 0.9.2: label content as last set in the program (fields, code, …) so
   phone/web page create the same labels as the desktop; cell size, label and printer are added per battery/printer."""
   t = _get("etikett_bauform", "")
   try:
      d = json.loads(t) if isinstance(t, str) and t else (t if isinstance(t, dict) else {})
   except ValueError:
      d = {}
   aus = {}
   for k in ("felder", "code", "inhalt", "falz", "fahne_b", "fahne_h", "flach_b", "flach_h",
             "ft"):                                   # Mac-App 0.9.3: „FT“ bei Flachkopf / "FT" for flat top
      if k in d and k in EB.STANDARD:
         aus[k] = d[k]
   if not isinstance(aus.get("felder", []), list) or not all(f in dict(EB.FELDER) for f in aus.get("felder", [])):
      aus.pop("felder", None)
   return aus


def leeren():
   with _LOCK:
      _schreiben([])
