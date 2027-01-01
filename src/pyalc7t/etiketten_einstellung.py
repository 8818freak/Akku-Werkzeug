# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Etiketten-Einstellungen ohne Qt – Etikettenwahl („alles auf eine Etikettenart“ / „zwei Arten“ /
# „passend je Bauform“), Tabelle je Bauform (Etikett, Anbringung, Felder mit Reihenfolge, Code ja/nein), Schalter
# „Akkunummer immer in Klarschrift“, eingelegte Rollen je Drucker (auch mehrere gleiche Drucker und Drucker mit zwei
# Rollen) und Hinweise aus dem Druck ohne Bediener. Gemeinsam für Programm, Dienst, Webseite und API.
# 0.9.4: label settings without Qt – label choice ("everything on one label type" / "two types" / "matching per cell
# size"), table per cell size (label, attachment, fields with order, code yes/no), switch "battery number always in
# plain text", loaded rolls per printer (also several identical printers and printers with two rolls) and notes from
# unattended printing. Shared by window, service, web page and API.
#
# Gespeichert als JSON unter „pyalc7t_etiketten_einstellung“. Fehlt der Eintrag, wird er bei jedem Lesen aus den alten
# Einstellungen abgeleitet (Migration, nichts wird überschrieben): „immer diese verwenden“ → „alles auf eine
# Etikettenart“; vom Werk abweichende globale Felder/Code/Inhalt (etikett_bauform) → Vorgabe für alle Bauformen.
# stored as JSON; if missing it is derived from the old settings on every read (migration, nothing is overwritten).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import datetime
import json
import logging as _logging

from . import etiketten_bauform as EB
from . import texte as T                    # Texte aus dem Katalog / texts from the catalogue

_plog = _logging.getLogger(__name__)
SCHLUESSEL = "etiketten_einstellung"
HINWEISE = "etiketten_hinweise"
HINWEISE_MAX = 20
VERSION = 1
# Etikettenwahl / label choice
MODI = (("eine", T.KText("e094.modus_eine")), ("zwei", T.KText("e094.modus_zwei")),
        ("bauform", T.KText("e094.modus_bauform")))
ROLLEN_MAX = 2                              # Drucker mit zwei Rollen (Twin) / printers with two rolls (twin)
STANDARD_PROFIL = "dymo320"                 # Vorgabe je Bauform ab Werk / factory preset per cell size


def _leer():
   """Werkseinstellung: „eine Etikettenart“ ohne feste Art = die eingelegte Rolle (wie bis 0.9.3).
   factory setting: "one label type" without a fixed type = the loaded roll (as up to 0.9.3)."""
   return dict(version=VERSION, modus="eine", arten=[], profil="", alle={}, bauformen={}, nummer_immer=True,
               drucker={})


def _get(k, vorgabe):
   from . import etiketten_wahl as EW
   return EW._get(k, vorgabe)


def _put(k, wert):
   from . import etiketten_wahl as EW
   EW._put(k, wert)


def _json(w):
   """JSON-Text oder schon gelesenes dict/list. / JSON text or an already parsed dict/list."""
   if isinstance(w, (dict, list)):
      return w
   try:
      return json.loads(w) if isinstance(w, str) and w else None
   except ValueError:
      return None


# --------------------------------------------------------------------------- Prüfen / validate
def _eintrag_bereinigen(e, mit_medium=True):
   """Eintrag je Bauform (oder „alle“) auf gültige Werte kürzen. / trims an entry to valid values."""
   aus = {}
   if not isinstance(e, dict):
      return aus
   if mit_medium and e.get("medium") in EB.MEDIEN:
      aus["medium"] = e["medium"]
   if e.get("art") in dict(EB.ARTEN):
      aus["art"] = e["art"]
   f = e.get("felder")
   if isinstance(f, list):
      namen = dict(EB.FELDER)
      aus["felder"] = [x for i, x in enumerate(f) if x in namen and x not in f[:i]]
   if e.get("code") in dict(EB.CODES):
      aus["code"] = e["code"]
   if e.get("inhalt") in dict(EB.INHALTE):
      aus["inhalt"] = e["inhalt"]
   return aus


def bereinigen(d):
   """Ganze Einstellung prüfen; Unbekanntes fällt weg, Fehlendes kommt aus der Werkseinstellung.
   validates the whole setting; unknown values are dropped, missing ones come from the factory setting."""
   aus = _leer()
   if not isinstance(d, dict):
      return aus
   if d.get("modus") in dict(MODI):
      aus["modus"] = d["modus"]
   aus["arten"] = [m for m in (d.get("arten") or []) if m in EB.MEDIEN][:2] if isinstance(d.get("arten"), list) else []
   if d.get("profil") in EB.DRUCKER:
      aus["profil"] = d["profil"]
   aus["alle"] = _eintrag_bereinigen(d.get("alle"), mit_medium=False)
   bf = d.get("bauformen") if isinstance(d.get("bauformen"), dict) else {}
   aus["bauformen"] = {k: _eintrag_bereinigen(v) for k, v in bf.items() if k in EB.BAUFORMEN}
   aus["bauformen"] = {k: v for k, v in aus["bauformen"].items() if v}
   if "nummer_immer" in d:
      aus["nummer_immer"] = bool(d["nummer_immer"])
   dr = d.get("drucker") if isinstance(d.get("drucker"), dict) else {}
   for name, e in dr.items():
      if not isinstance(name, str) or not name or not isinstance(e, dict):
         continue
      rollen = [m for m in (e.get("rollen") or []) if m in EB.MEDIEN][:ROLLEN_MAX] if isinstance(e.get("rollen"),
                                                                                                 list) else []
      faecher = [str(x)[:40] for x in (e.get("faecher") or [])][:ROLLEN_MAX] if isinstance(e.get("faecher"),
                                                                                           list) else []
      aus["drucker"][name[:120]] = dict(rollen=rollen, faecher=faecher)
   return aus


# --------------------------------------------------------------------------- Laden, Migration / load, migration
def migrieren():
   """Neue Einstellung aus den alten Schlüsseln ableiten (nur lesen). / derive the new setting from the old keys."""
   from . import etiketten_wahl as EW
   d = _leer()
   im = _get("etiketten_immer", "") or ""
   v = EW.vorhandene()
   if im in EB.MEDIEN and (not v or im in v):
      d["arten"] = [im]                     # „immer diese“ → alles auf eine Etikettenart / everything on one type
   alt = _json(_get("etikett_bauform", "")) or {}
   if isinstance(alt, dict):
      f = alt.get("felder")
      if isinstance(f, list) and list(f) != list(EB.STD_FELDER):
         d["alle"]["felder"] = f            # eigene Felder → Vorgabe für alle Bauformen / own fields → all cell sizes
      if alt.get("code") in ("qr", "kein"):
         d["alle"]["code"] = alt["code"]
      if alt.get("inhalt") in ("lang", "kurz"):
         d["alle"]["inhalt"] = alt["inhalt"]
      if alt.get("drucker") in EB.DRUCKER:
         d["profil"] = alt["drucker"]
   return bereinigen(d)


def gespeichert():
   """True, wenn die neue Einstellung schon gespeichert ist (sonst gilt die Migration). / stored already?"""
   return isinstance(_json(_get(SCHLUESSEL, "")), dict)


def laden():
   """Aktuelle Einstellung (gespeichert, sonst aus den alten Schlüsseln abgeleitet). / current setting."""
   d = _json(_get(SCHLUESSEL, ""))
   return bereinigen(d) if isinstance(d, dict) else migrieren()


def speichern(d):
   """Einstellung prüfen und speichern; „immer diese“ bleibt für ältere Fassungen gleichgezogen.
   validates and stores the setting; "always this one" is kept in step for older versions."""
   d = bereinigen(d)
   _put(SCHLUESSEL, json.dumps(d, ensure_ascii=False, sort_keys=True))
   _put("etiketten_immer", d["arten"][0] if d["modus"] == "eine" and d["arten"] else "")
   return d


# --------------------------------------------------------------------------- je Bauform / per cell size
def profil(d=None):
   d = d or laden()
   return d["profil"] if d.get("profil") in EB.DRUCKER and EB.DRUCKER[d["profil"]]["zuordnung"] else STANDARD_PROFIL


def werk(bauform, d=None):
   """Werksvorgabe einer Bauform: (medium, art) aus der Druckervorgabe. / factory (media, kind) of a cell size."""
   z = EB.DRUCKER[profil(d)]["zuordnung"].get(bauform) or EB.DRUCKER[STANDARD_PROFIL]["zuordnung"].get(bauform)
   return z or (EB.STANDARD["medium"], EB.arten(bauform)[0])


def eintrag(bauform, d=None):
   """Wirksamer Eintrag einer Bauform: dict(medium, art, felder (None = je Etikettengröße), code, inhalt, eigen).
   „eigen“ = vom Benutzer gesetzte Schlüssel. / effective entry of a cell size; "eigen" = keys set by the user."""
   d = d or laden()
   e = d["bauformen"].get(bauform, {})
   m, a = werk(bauform, d)
   alle = d.get("alle") or {}
   return dict(medium=e.get("medium", m), art=e.get("art", a),
               felder=e.get("felder", alle.get("felder")), code=e.get("code", alle.get("code", "auto")),
               inhalt=e.get("inhalt", alle.get("inhalt", "auto")), eigen=sorted(e.keys()))


def eintrag_setzen(d, bauform, **werte):
   """Werte einer Bauform setzen; ein Wert gleich der Vorgabe wird nicht gespeichert (Vorgaben bleiben beweglich).
   sets values of a cell size; a value equal to the default is not stored (defaults stay movable)."""
   if bauform not in EB.BAUFORMEN:
      return d
   e = dict(d["bauformen"].get(bauform, {}))
   vorgabe = eintrag(bauform, dict(d, bauformen={k: v for k, v in d["bauformen"].items() if k != bauform}))
   for k, w in werte.items():
      if k not in ("medium", "art", "felder", "code", "inhalt"):
         continue
      if k == "felder" and vorgabe["felder"] is None:
         # Vorgabe hängt von der Etikettengröße ab (Tabelle oder gewünschte Rolle) / default depends on the label size
         sm = soll(bauform, d)[0]
         gleich = w is None or list(w) in (EB.felder_vorgabe(e.get("medium", vorgabe["medium"])),
                                           EB.felder_vorgabe(sm) if sm else None)
      else:
         gleich = w == vorgabe[k]
      if gleich or w is None:
         e.pop(k, None)
      else:
         e[k] = list(w) if k == "felder" else w
   d["bauformen"][bauform] = _eintrag_bereinigen(e)
   if not d["bauformen"][bauform]:
      d["bauformen"].pop(bauform)
   return d


def soll(bauform, d=None):
   """Gewünschte Etikettenart für eine Bauform nach der Etikettenwahl: (medium oder None, art). None = keine feste
   Art („eine Etikettenart“ ohne Wahl) → die im Drucker eingelegte Rolle.
   wanted label type for a cell size: (media or None, kind); None = the roll loaded in the printer."""
   from . import etiketten_wahl as EW
   d = d or laden()
   e = eintrag(bauform, d)
   art = e["art"] if e["art"] in EB.arten(bauform) else EB.arten(bauform)[0]
   if d["modus"] == "eine":
      m = d["arten"][0] if d["arten"] else None
   elif d["modus"] == "zwei":
      a = d["arten"][:2]
      if not a:
         m = None
      else:
         ziel = EW._flaeche(e["medium"])
         m = min(a, key=lambda x: (abs(EW._flaeche(x) - ziel), a.index(x)))
   else:
      m = e["medium"]
      v = EW.vorhandene()
      if v and m not in v:
         m = EW.passend(bauform, m, art)[0]
   return m, art


def cfg_fuer(bauform, medium, d=None, basis=None):
   """Etiketten-Einstellung (für etiketten_bauform.anordnen) einer Bauform auf einem Etikett: Inhalt aus der Tabelle,
   Felder ohne eigene Wahl je Etikettengröße (klein → Code + Nummer), Schalter „Nummer immer“.
   label setting of a cell size on a label: content from the table, fields per label size, "number always"."""
   d = d or laden()
   cfg = dict(EB.STANDARD, **(basis or {}))
   bf = bauform if bauform in EB.BAUFORMEN else cfg.get("bauform", "AA")
   if bf not in EB.BAUFORMEN:
      bf = "AA"
   cfg["bauform"] = bf
   if medium in EB.MEDIEN:
      cfg["medium"] = medium
   e = eintrag(bf, d)
   erlaubt = EB.arten(bf)
   # Anbringung aus der Tabelle (Werk: Druckervorgabe) / attachment from the table (factory: printer preset)
   cfg["art"] = e["art"] if e["art"] in erlaubt else (cfg.get("art") if cfg.get("art") in erlaubt else erlaubt[0])
   cfg["felder"] = list(e["felder"]) if e["felder"] is not None else EB.felder_vorgabe(cfg["medium"])
   cfg["code"], cfg["inhalt"] = e["code"], e["inhalt"]
   cfg["nummer_immer"] = bool(d.get("nummer_immer", True))
   return cfg


def aktiv(d=None):
   """Etikettenwahl über „die eingelegte Rolle“ hinaus eingestellt (feste Art, Tabelle oder Rollen je Drucker)?
   Dann bietet der Druck „Automatisch je Etikettenart“ an. / is a label choice beyond "the loaded roll" set?"""
   d = d or laden()
   return d["modus"] != "eine" or bool(d["arten"]) or any(e.get("rollen") for e in d["drucker"].values())


# --------------------------------------------------------------------------- Drucker und Rollen / printers and rolls
def eingelegt(name, info=None, d=None):
   """Eingelegte Rollen eines Druckers: gemerkt bzw. eingestellt, sonst die CUPS-Vorgabe der Warteschlange
   (drucken.medium_geladen), sonst []. / loaded rolls of a printer: remembered/set, else the queue's CUPS default."""
   d = d or laden()
   e = d["drucker"].get(name) or {}
   if e.get("rollen"):
      return list(e["rollen"])
   try:
      from . import drucken
      g = drucken.medium_geladen(dict(info or {}, name=name))
   except Exception:
      _plog.debug("eingelegt: CUPS-Vorgabe", exc_info=True)
      g = None
   return [g] if g else []


def fach(name, medium, d=None):
   """lp-Fach (z. B. „Left“ beim Twin) für eine Rolle oder "". / lp input slot for a roll or ""."""
   d = d or laden()
   e = d["drucker"].get(name) or {}
   r, f = e.get("rollen") or [], e.get("faecher") or []
   i = r.index(medium) if medium in r else -1
   return f[i] if 0 <= i < len(f) else ""


def rolle_merken(name, medium, platz=0, d=None):
   """„Gewechselt“: neue Rolle eines Druckers merken (Platz 0 = erste bzw. einzige Rolle) und speichern.
   "changed": remember the new roll of a printer (slot 0 = first or only roll) and store it."""
   d = d or laden()
   if medium not in EB.MEDIEN or not name:
      return d
   e = d["drucker"].setdefault(name, dict(rollen=[], faecher=[]))
   r = list(e.get("rollen") or [])
   platz = max(0, min(int(platz or 0), ROLLEN_MAX - 1))
   while len(r) <= platz:
      r.append(medium)
   r[platz] = medium
   e["rollen"] = r[:ROLLEN_MAX]
   return speichern(d)


def drucker_setzen(d, name, rollen, faecher=None):
   """Eingelegte Rollen eines Druckers einstellen ([] = vergessen → CUPS-Vorgabe). / set the rolls of a printer."""
   rollen = [m for m in (rollen or []) if m in EB.MEDIEN][:ROLLEN_MAX]
   if not rollen and not faecher:
      d["drucker"].pop(name, None)
   else:
      d["drucker"][name] = dict(rollen=rollen, faecher=[str(x) for x in (faecher or [])][:ROLLEN_MAX])
   return d


# --------------------------------------------------------------------------- Hinweise / notes
def hinweis(schluessel, werte_je_sprache=None, akkus=(), drucker="", rolle="", quelle="automatisch", wer=""):
   """Hinweis aus dem Druck ohne Bediener merken (z. B. „auf eingelegter Rolle gedruckt“). werte_je_sprache(sprache)
   liefert die Platzhalterwerte in dieser Sprache. Mac-App 0.9.4 (Schritt 7): steht jetzt in der zentralen
   Hinweisliste (etiketten_hinweise) und bleibt offen, bis er bestätigt ist. Liefert dict(zeit, de, en, id).
   remembers a note from unattended printing; since 0.9.4 step 7 in the central note list (open until
   acknowledged)."""
   from . import etiketten_hinweise as EH
   w = werte_je_sprache or (lambda _s: {})
   de, en = T.t(schluessel, "de", **w("de")), T.t(schluessel, "en", **w("en"))
   h = EH.anlegen("info", dict(de=de, en=en, schluessel=schluessel, werte=w("de")), akkus, drucker, rolle, quelle, wer)
   _plog.info("Etikettendruck: %s", de)
   return dict(zeit=h["zeit"], de=de, en=en, id=h["id"])


def hinweise():
   """[dict(zeit, de, en, id)] der offenen Hinweise „auf eingelegter Rolle gedruckt“ (älteste zuerst; Mac-App 0.9.4
   Schritt 7: aus der zentralen Liste). / open notes "printed on the loaded roll", oldest first (central list)."""
   from . import etiketten_hinweise as EH
   return [dict(zeit=h["zeit"], de=h["texte"].get("de", ""), en=h["texte"].get("en", ""), id=h["id"])
           for h in EH.offen() if h.get("schluessel") == "e094.hinweis_ignoriert"]


def hinweise_leeren(wer="", quelle=""):
   """Diese Hinweise als gelesen bestätigen. / acknowledges these notes as read."""
   from . import etiketten_hinweise as EH
   EH.quittieren([h["id"] for h in hinweise()], wer, quelle)


def hinweis_text(h, sprache_=None):
   """Text eines Hinweises in der Sprache. / text of a note in the language."""
   s = sprache_ or T.sprache()
   return h.get("de") if s == "de" else (h.get("en") or h.get("de"))


# --------------------------------------------------------------------------- für API/Webseite / for API and web page
def als_api(d=None):
   """Einstellung mit wirksamen Werten je Bauform und Namen für die Schnittstelle (additiv).
   the setting with effective values per cell size and names for the interface (additive)."""
   d = d or laden()
   bf = {}
   for k in EB.BAUFORMEN:
      e = eintrag(k, d)
      m, a = soll(k, d)
      bf[k] = dict(medium=e["medium"], art=e["art"], felder=e["felder"] if e["felder"] is not None else None,
                   felder_wirksam=cfg_fuer(k, m or e["medium"], d)["felder"], code=e["code"], inhalt=e["inhalt"],
                   eigen=e["eigen"], soll=m, name=T.uebersetzen(EB.BAUFORMEN[k]["name"]))
   return dict(modus=d["modus"], arten=d["arten"], nummer_immer=d["nummer_immer"], drucker=d["drucker"],
               profil=d["profil"], alle=d["alle"], bauformen=bf, aktiv=aktiv(d), gespeichert=gespeichert(),
               modi=[[k, T.uebersetzen(t)] for k, t in MODI],
               medien=[[k, T.uebersetzen(m["name"]), EB.ist_klein(k)] for k, m in EB.MEDIEN.items()
                       if not k.startswith("ppd:")],
               felder_namen=[[k, T.uebersetzen(t)] for k, t in EB.FELDER],
               anbringungen=[[k, T.uebersetzen(t)] for k, t in EB.ARTEN])


def aus_api(neu, d=None):
   """Änderungen aus der Schnittstelle übernehmen (nur genannte Teile) und speichern. / apply API changes and store."""
   d = d or laden()
   if not isinstance(neu, dict):
      raise ValueError(T.KText("e094.api_ungueltig"))
   for k in ("modus", "arten", "nummer_immer", "profil", "alle"):
      if k in neu:
         d[k] = neu[k]
   if isinstance(neu.get("drucker"), dict):
      for name, e in neu["drucker"].items():
         if isinstance(e, dict):
            drucker_setzen(d, str(name), e.get("rollen") or [], e.get("faecher"))
   if isinstance(neu.get("bauformen"), dict):
      for k, e in neu["bauformen"].items():
         if k in EB.BAUFORMEN and isinstance(e, dict):
            if e.get("vorgabe"):
               d["bauformen"].pop(k, None)
            else:
               eintrag_setzen(d, k, **{x: e[x] for x in ("medium", "art", "felder", "code", "inhalt") if x in e})
   return speichern(d)
