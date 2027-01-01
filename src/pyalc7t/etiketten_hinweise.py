# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Zentrale Hinweisliste „Etiketten“ – jeder Hinweis und jede Rückfrage, die beim Etikettendruck
# entsteht (Rolle wechseln, auf eingelegter Rolle gedruckt, Hinweise der Anordnung, Druckfehler, Drucker nicht
# erreichbar, Auftrag hängt / Drucker gestoppt laut CUPS), landet hier – egal, ob der Druck am Desktop, auf der
# Webseite, über die API (Handy) oder ohne Bediener ausgelöst wurde. Ein Hinweis bleibt offen, bis er bestätigt bzw.
# die Rückfrage beantwortet ist; beantworten darf JEDE Oberfläche (Desktop, Webseite, API). Danach läuft der wartende
# Druck weiter (Gewechselt / Ignorieren) bzw. wird verworfen (Abbrechen). Neue Hinweise gehen zusätzlich über den
# vorhandenen Meldungsweg (meldungen.melden → Handy-/Browser-Mitteilungen). Ohne Qt.
# 0.9.4: central note list "labels" – every note and every question that arises while printing labels (change roll,
# printed on the loaded roll, layout notes, print errors, printer not reachable, job stuck / printer stopped according
# to CUPS) ends up here – whether printing was started on the desktop, the web page, the API (phone) or unattended.
# A note stays open until it is acknowledged or the question is answered; ANY interface may answer. Then the waiting
# print continues (changed / ignore) or is dropped (cancel). New notes also go through the existing notification path
# (meldungen.melden → phone/browser notifications). No Qt.
#
# Datenhaltung / storage: JSON-Datei „etiketten_hinweise.json“ im Datenordner (plattform.daten_ordner), atomar
# geschrieben (Zwischendatei + replace). Offene Hinweise bleiben immer, erledigte höchstens ERLEDIGT_MAX.
# JSON file in the data folder, written atomically; open notes are always kept, done ones at most ERLEDIGT_MAX.
#
# Eintrag / entry: id, zeit, art (info | rueckfrage | fehler), zustand (offen | laeuft | erledigt), schluessel,
#   werte, texte {de, en}, akkus, drucker, rolle, quelle (desktop | schnittstelle | automatisch | cups), wer,
#   anzahl (zusammengefaßt), rueckfragen [{drucker, soll, ist, akkus, entscheidung}], auftrag (wartender Druck),
#   antwort, erledigt_zeit, erledigt_von, ergebnis {de, en}, folge (id einer neuen Rückfrage).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import datetime
import json
import logging as _logging
import os
import threading

from . import texte as T

_plog = _logging.getLogger(__name__)

DATEI = "etiketten_hinweise.json"
ARTEN = ("info", "rueckfrage", "fehler")
ENTSCHEIDUNGEN = ("gewechselt", "ignorieren", "abbrechen")
QUITTUNG = "ok"
ERLEDIGT_MAX = 200
# Meldungsart für meldungen.melden je Hinweisart / notification kind per note kind
MELDUNGSART = {"info": "warnung", "rueckfrage": "warnung", "fehler": "fehler"}
# Felder des wartenden Drucks (Parameter von drucken.etikett_drucken) / fields of the waiting print
AUFTRAG_FELDER = ("nummern", "drucker", "vorlage", "kopien", "start", "ungerade", "sofort")

_LOCK = threading.RLock()
_CACHE = {"mtime": None, "daten": None}


# --------------------------------------------------------------------------- Datei / file
def _pfad():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), DATEI)


def _jetzt():
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def _leer():
   return {"version": 1, "naechste": 1, "liste": []}


def _lesen():
   """Ganze Liste lesen (mit Zwischenspeicher nach Änderungszeit). / reads the whole list (cached by mtime)."""
   p = _pfad()
   try:
      st = os.stat(p)
      m = (st.st_mtime_ns, st.st_size)
   except OSError:
      return _leer()
   if _CACHE["mtime"] == m and _CACHE["daten"] is not None:
      return json.loads(json.dumps(_CACHE["daten"]))
   try:
      with open(p, encoding="utf-8") as f:
         d = json.load(f)
      if not isinstance(d, dict) or not isinstance(d.get("liste"), list):
         raise ValueError(p)
   except (OSError, ValueError):
      _plog.warning("Etiketten-Hinweise: Datei unlesbar, neu begonnen", exc_info=True)
      return _leer()
   _CACHE.update(mtime=m, daten=d)
   return json.loads(json.dumps(d))


def _schreiben(d):
   """Atomar schreiben; erledigte über ERLEDIGT_MAX fallen (älteste zuerst). / writes atomically."""
   erledigt = [h for h in d["liste"] if h.get("zustand") == "erledigt"]
   if len(erledigt) > ERLEDIGT_MAX:
      weg = {h["id"] for h in erledigt[:len(erledigt) - ERLEDIGT_MAX]}
      d["liste"] = [h for h in d["liste"] if h["id"] not in weg]
   p = _pfad()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   tmp = p + ".neu"
   with open(tmp, "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(tmp, p)
   _CACHE.update(mtime=None, daten=None)


def _alt_uebernehmen(d):
   """Einmalig: Hinweise der ersten 0.9.4-Fassung (Einstellung „etiketten_hinweise“) übernehmen.
   once: take over the notes of the first 0.9.4 version (setting "etiketten_hinweise")."""
   try:
      from . import etiketten_einstellung as ES
      alt = ES._json(ES._get(ES.HINWEISE, ""))
   except Exception:                       # noqa: BLE001
      return False
   if not isinstance(alt, list) or not alt:
      return False
   for x in alt:
      if isinstance(x, dict) and x.get("de"):
         d["liste"].append(_neu(d, "info", "e094.hinweis_ignoriert", {}, {"de": x["de"], "en": x.get("en") or x["de"]},
                                quelle="automatisch", zeit=x.get("zeit")))
   ES._put(ES.HINWEISE, "")
   return True


def _neu(d, art, schluessel, werte, texte, akkus=(), drucker="", rolle="", quelle="", wer="", zeit=None):
   """Neuer Hinweis (dict, Zustand „offen“) mit der nächsten Nummer; zählt die Nummer weiter.
   new note (dict, state "offen") with the next number; advances the number."""
   h = dict(id=d["naechste"], zeit=zeit or _jetzt(), art=art, zustand="offen", schluessel=schluessel or "",
            werte={k: str(v) for k, v in (werte or {}).items()}, texte=texte, akkus=[str(a) for a in akkus or []],
            drucker=drucker or "", rolle=rolle or "", quelle=quelle or "", wer=wer or "", anzahl=1)
   d["naechste"] += 1
   return h


def texte_von(text):
   """{de, en} eines Bausteins (KText) oder Textes. / {de, en} of a building block or text."""
   return {"de": T.uebersetzen(text, "de") if isinstance(text, T.KText) else str(text),
           "en": T.uebersetzen(text, "en")}


# --------------------------------------------------------------------------- Anlegen / create
def anlegen(art, text, akkus=(), drucker="", rolle="", quelle="", wer="", rueckfragen=None, auftrag=None,
            erledigt=None, zusammenfassen=False, melden=True):
   """Hinweis anlegen und liefern. text: KText (Schlüssel + Werte bleiben erhalten) oder {de, en}. erledigt: Antwort
   (z. B. am Desktop schon beantwortet) → gleich erledigt, ohne Mitteilung. zusammenfassen: gleicher offener Hinweis
   (Art, Text, Drucker) → nur Zeit, Anzahl und Akkus ergänzen.
   creates and returns a note. erledigt: answer given already (desktop) → done at once, no notification.
   zusammenfassen: same open note → only update time, count and batteries."""
   if art not in ARTEN:
      raise ValueError(art)
   if isinstance(text, dict):
      texte, schluessel, werte = {"de": text.get("de", ""), "en": text.get("en") or text.get("de", "")}, \
         text.get("schluessel", ""), text.get("werte") or {}
   else:
      texte = texte_von(text)
      schluessel = getattr(text, "schluessel", None) or ""
      werte = {k: T.uebersetzen(v, "de") if isinstance(v, T.KText) else v
               for k, v in (getattr(text, "werte", None) or {}).items()}
   with _LOCK:
      d = _lesen()
      _alt_uebernehmen(d)
      if zusammenfassen and erledigt is None:
         for h in d["liste"]:
            if h["zustand"] == "offen" and h["art"] == art and h["texte"].get("de") == texte["de"] \
                  and h.get("drucker") == (drucker or ""):
               h["zeit"] = _jetzt(); h["anzahl"] = int(h.get("anzahl") or 1) + 1
               h["akkus"] = list(dict.fromkeys(h["akkus"] + [str(a) for a in akkus or []]))[-50:]
               _schreiben(d)
               return dict(h)
      h = _neu(d, art, schluessel, werte, texte, akkus, drucker, rolle, quelle, wer)
      if rueckfragen:
         h["rueckfragen"] = [dict(drucker=str(q.get("drucker") or ""), soll=str(q.get("soll") or ""),
                                  ist=str(q.get("ist") or ""), akkus=[str(a) for a in q.get("akkus") or []],
                                  entscheidung=q.get("entscheidung") if q.get("entscheidung") in ENTSCHEIDUNGEN
                                  else None) for q in rueckfragen]
      if auftrag:
         h["auftrag"] = {k: auftrag.get(k) for k in AUFTRAG_FELDER if k in auftrag}
      if erledigt is not None:
         h.update(zustand="erledigt", antwort=str(erledigt), erledigt_zeit=h["zeit"], erledigt_von=wer or "",
                  erledigt_quelle=quelle or "")
      d["liste"].append(h)
      _schreiben(d)
   _plog.info("Etiketten-Hinweis %s (%s): %s", h["id"], art, texte["de"])
   if melden and erledigt is None:
      _melden(h)
   return dict(h)


def _melden(h):
   """Über den vorhandenen Meldungsweg (Handy, Browser-Mitteilung, MQTT …). / through the notification path."""
   try:
      from . import meldungen
      vor_de, vor_en = T.t("e094h.mitteilung_vorsilbe", "de"), T.t("e094h.mitteilung_vorsilbe", "en")
      meldungen.melden(MELDUNGSART.get(h["art"], "warnung"), vor_de + h["texte"]["de"],
                       akku=h["akkus"][0] if len(h["akkus"]) == 1 else "", text_en=vor_en + h["texte"]["en"])
   except Exception:                       # noqa: BLE001 – Mitteilung darf nie den Druck stören / never disturb
      _plog.warning("Etiketten-Hinweis: Mitteilung", exc_info=True)


def rueckfrage_anlegen(rueckfragen, auftrag, quelle="schnittstelle", wer=""):
   """Rückfrage „Rolle wechseln?“ mit dem wartenden Druck anlegen. / creates the roll question with the waiting print."""
   akkus = list(dict.fromkeys(a for q in rueckfragen for a in q.get("akkus") or []))
   # dieselbe Frage zum selben Druck schon offen (Client fragt erneut) → keine zweite / same question already open
   schl = sorted((str(q.get("drucker") or ""), str(q.get("soll") or "")) for q in rueckfragen)
   nrn = sorted(str(n) for n in (auftrag or {}).get("nummern") or [])
   with _LOCK:
      d = _lesen()
      for h in d["liste"]:
         if h["zustand"] == "offen" and h["art"] == "rueckfrage" and \
               sorted((q["drucker"], q["soll"]) for q in h.get("rueckfragen") or []) == schl and \
               sorted(str(n) for n in (h.get("auftrag") or {}).get("nummern") or []) == nrn:
            h["zeit"] = _jetzt(); h["anzahl"] = int(h.get("anzahl") or 1) + 1
            h["auftrag"] = {k: auftrag.get(k) for k in AUFTRAG_FELDER if k in auftrag}
            _schreiben(d)
            return dict(h)
   tx = {s: T.t("e094h.rueckfrage_text", s, akkus=", ".join(akkus),
                fragen=" ".join(frage_text(q, s) for q in rueckfragen)) for s in ("de", "en")}
   tx.update(schluessel="e094h.rueckfrage_text", werte=dict(akkus=", ".join(akkus)))
   return anlegen("rueckfrage", tx, akkus, rueckfragen[0].get("drucker", ""), rueckfragen[0].get("soll", ""), quelle,
                  wer, rueckfragen=rueckfragen, auftrag=auftrag)


def frage_text(q, sprache_=None):
   """„Bitte Rolle X in Drucker Y einlegen (vermutlich eingelegt: Z).“ in der Sprache. / the question in a language."""
   from . import etiketten_verteilen as EV
   return T.t("e094.frage_text", sprache_, soll=EV.medium_name(q.get("soll"), sprache_), drucker=q.get("drucker", ""),
              ist=EV.medium_name(q.get("ist"), sprache_))


# --------------------------------------------------------------------------- Lesen / read
def alle():
   """Alle Einträge (älteste zuerst). / all entries, oldest first."""
   with _LOCK:
      return _lesen()["liste"]


def offen():
   """Offene (und gerade laufende) Hinweise. / open (and currently running) notes."""
   return [h for h in alle() if h.get("zustand") != "erledigt"]


def hole(hid):
   """Eintrag mit dieser id oder None. / entry with this id or None."""
   try:
      hid = int(hid)
   except (TypeError, ValueError):
      return None
   return next((h for h in alle() if h["id"] == hid), None)


def zaehlen():
   """dict(offen, rueckfragen, fehler) der offenen Hinweise. / counts of the open notes."""
   o = offen()
   return dict(offen=len(o), rueckfragen=sum(1 for h in o if h["art"] == "rueckfrage"),
               fehler=sum(1 for h in o if h["art"] == "fehler"))


def text(h, sprache_=None):
   """Text eines Hinweises in der Sprache (Rückfall Englisch, dann Deutsch). / text in the language."""
   s = sprache_ or T.sprache()
   tx = h.get("texte") or {}
   return tx.get(s) or tx.get("en") or tx.get("de") or ""


def als_api(h, sprache_=None):
   """Ein Hinweis für API/Webseite in der Sprache. / one note for API and web page."""
   from . import etiketten_verteilen as EV
   s = sprache_ or T.sprache()
   aus = dict(id=h["id"], zeit=h["zeit"], art=h["art"], zustand=h["zustand"], text=text(h, s),
              schluessel=h.get("schluessel", ""), werte=h.get("werte") or {}, akkus=h.get("akkus") or [],
              drucker=h.get("drucker", ""), rolle=h.get("rolle", ""),
              rolle_name=EV.medium_name(h["rolle"], s) if h.get("rolle") else "",
              quelle=h.get("quelle", ""), wer=h.get("wer", ""), anzahl=int(h.get("anzahl") or 1),
              antworten=list(ENTSCHEIDUNGEN) if h["art"] == "rueckfrage" else [QUITTUNG])
   if h.get("rueckfragen"):
      aus["rueckfragen"] = [dict(q, frage=EV.schluessel(q["drucker"], q["soll"]),
                                 soll_name=EV.medium_name(q["soll"], s), ist_name=EV.medium_name(q["ist"], s),
                                 text=frage_text(q, s)) for q in h["rueckfragen"]]
   for k in ("antwort", "erledigt_zeit", "erledigt_von", "folge"):
      if h.get(k) not in (None, ""):
         aus[k] = h[k]
   if h.get("ergebnis"):
      aus["ergebnis"] = h["ergebnis"].get(s) or h["ergebnis"].get("en") or h["ergebnis"].get("de")
   return aus


def liste_api(sprache_=None, mit_erledigten=False, grenze=100):
   """Antwort für GET /api/v1/etikett/hinweise: neueste zuerst. / answer for GET etikett/hinweise, newest first."""
   l = alle() if mit_erledigten else offen()
   l = list(reversed(l))[:max(1, min(500, int(grenze or 100)))]
   return dict(zaehlen(), hinweise=[als_api(h, sprache_) for h in l])


# --------------------------------------------------------------------------- Antworten / answers
def _ergebnis(meldung):
   return texte_von(meldung) if meldung else None


def _abschliessen(d, h, antwort, wer, quelle, ergebnis=None):
   """Hinweis als erledigt markieren (Antwort, Zeit, wer, Quelle, ggf. Ergebnis).
   mark the note as done (answer, time, who, source, result if any)."""
   h.update(zustand="erledigt", antwort=antwort, erledigt_zeit=_jetzt(), erledigt_von=wer or "",
            erledigt_quelle=quelle or "")
   if ergebnis:
      h["ergebnis"] = ergebnis


def quittieren(ids=None, wer="", quelle="", alle_=False):
   """Info-/Fehler-Hinweise bestätigen (Rückfragen brauchen eine Antwort). Liefert die Anzahl.
   acknowledges info/error notes (questions need an answer); returns the count."""
   ids = {int(i) for i in (ids or []) if str(i).strip().lstrip("-").isdigit()}
   n = 0
   with _LOCK:
      d = _lesen()
      for h in d["liste"]:
         if h["zustand"] == "offen" and h["art"] != "rueckfrage" and (alle_ or h["id"] in ids):
            _abschliessen(d, h, QUITTUNG, wer, quelle); n += 1
      if n:
         _schreiben(d)
   return n


def beantworten(hid, antwort, frage=None, wer="", quelle="", drucken_fn=None):
   """Antwort auf einen Hinweis. Info/Fehler: antwort "ok" = bestätigt. Rückfrage: "gewechselt" | "ignorieren" |
   "abbrechen" für die Frage „Drucker|Rolle“ (frage) bzw. alle noch offenen Fragen; sind alle entschieden, läuft der
   wartende Druck mit diesen Entscheidungen weiter (alle „abbrechen“ = verworfen). Liefert dict(ok, code?, meldung,
   hinweis, druck?). drucken_fn ersetzt drucken.etikett_drucken (Tests).
   answer to a note; for a question the waiting print continues once all questions are decided."""
   from . import etiketten_verteilen as EV
   with _LOCK:
      d = _lesen()
      h = next((x for x in d["liste"] if str(x["id"]) == str(hid)), None)
      if h is None:
         return dict(ok=False, code="unbekannt", meldung=T.KText("e094h.unbekannt", id=hid))
      if h["zustand"] != "offen":
         return dict(ok=False, code="erledigt", meldung=T.KText("e094h.schon_erledigt", id=h["id"]), hinweis=dict(h))
      if h["art"] != "rueckfrage":
         if antwort not in (QUITTUNG,) + ENTSCHEIDUNGEN:
            return dict(ok=False, code="antwort", meldung=T.KText("e094h.antwort_ungueltig"))
         _abschliessen(d, h, QUITTUNG, wer, quelle)
         _schreiben(d)
         return dict(ok=True, meldung=T.KText("e094h.bestaetigt"), hinweis=dict(h))
      if antwort not in ENTSCHEIDUNGEN:
         return dict(ok=False, code="antwort", meldung=T.KText("e094h.antwort_ungueltig"))
      fragen = h.get("rueckfragen") or []
      getroffen = False
      for q in fragen:
         if q.get("entscheidung") is None and (not frage or EV.schluessel(q["drucker"], q["soll"]) == frage):
            q["entscheidung"] = antwort; getroffen = True
      if not getroffen:
         return dict(ok=False, code="frage", meldung=T.KText("e094h.frage_unbekannt"), hinweis=dict(h))
      if any(q.get("entscheidung") is None for q in fragen):
         _schreiben(d)
         return dict(ok=True, code="weitere_fragen", meldung=T.KText("e094h.weitere_fragen"), hinweis=dict(h))
      wechsel = {EV.schluessel(q["drucker"], q["soll"]): q["entscheidung"] for q in fragen}
      auftrag = dict(h.get("auftrag") or {})
      alle_ab = all(e == "abbrechen" for e in wechsel.values())
      if alle_ab or not auftrag.get("nummern"):
         _abschliessen(d, h, "abbrechen" if alle_ab else antwort, wer, quelle, _ergebnis(T.KText("e094h.verworfen")))
         _schreiben(d)
         return dict(ok=True, meldung=T.KText("e094h.verworfen"), hinweis=dict(h))
      h["zustand"] = "laeuft"                 # kein zweiter Druck aus einer anderen Oberfläche / no second print
      _schreiben(d)
   if drucken_fn is None:
      from . import drucken as _DR
      drucken_fn = _DR.etikett_drucken
   try:
      erg = drucken_fn(auftrag.get("nummern") or [], auftrag.get("drucker") or "", auftrag.get("vorlage"),
                       int(auftrag.get("kopien") or 1), int(auftrag.get("start") or 0), None,
                       auftrag.get("ungerade"), bool(auftrag.get("sofort")), wechsel=wechsel, rueckfrage=True,
                       quelle=quelle or "schnittstelle", wer=wer)
   except Exception as x:                  # noqa: BLE001
      _plog.warning("Etiketten-Hinweis: wartender Druck", exc_info=True)
      erg = dict(ok=False, meldung=str(x))
   with _LOCK:
      d = _lesen()
      h = next((x for x in d["liste"] if x["id"] == h["id"]), h)
      e = T.KText("e094h.druck_ergebnis", meldung=erg.get("meldung") or "")
      _abschliessen(d, h, ",".join(sorted(set(wechsel.values()))), wer, quelle, _ergebnis(e))
      if erg.get("code") == "rolle_wechseln" and erg.get("hinweis_id"):
         h["folge"] = erg["hinweis_id"]
      _schreiben(d)
   return dict(ok=bool(erg.get("ok")) or erg.get("code") == "rolle_wechseln", meldung=erg.get("meldung") or "",
               hinweis=dict(h), druck=erg)


def durch_neuversand_erledigt(nummern, wechsel, hinweis_id=None, wer="", quelle=""):
   """Ein Client hat die Rückfrage selbst beantwortet und den Druck mit „wechsel“ neu gesendet (Webseite, alte
   Clients): passende offene Rückfrage(n) schließen, damit nichts doppelt gedruckt wird. Liefert die ids.
   a client answered the question itself and resent the print with "wechsel": close matching open questions."""
   nummern = sorted(str(n) for n in nummern or [])
   fertig = []
   with _LOCK:
      d = _lesen()
      for h in d["liste"]:
         if h["zustand"] != "offen" or h["art"] != "rueckfrage":
            continue
         schl = [(q["drucker"], q["soll"]) for q in h.get("rueckfragen") or []]
         passt = str(h["id"]) == str(hinweis_id) or (
            sorted(str(n) for n in (h.get("auftrag") or {}).get("nummern") or []) == nummern
            and schl and all(k in wechsel for k in schl))
         if passt:
            for q in h.get("rueckfragen") or []:
               q["entscheidung"] = wechsel.get((q["drucker"], q["soll"]), q.get("entscheidung"))
            _abschliessen(d, h, ",".join(sorted({e for e in wechsel.values()})), wer, quelle,
                          _ergebnis(T.KText("e094h.neu_gesendet")))
            fertig.append(h["id"])
      if fertig:
         _schreiben(d)
   return fertig


def leeren_fuer_test():
   """Nur für Tests: alles löschen. / tests only: delete everything."""
   with _LOCK:
      try:
         os.unlink(_pfad())
      except OSError:
         pass
      _CACHE.update(mtime=None, daten=None)
