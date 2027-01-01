# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Rolle „Einfach“ – was ein Einfach-Benutzer über die Schnittstelle darf (Freigabeliste), die
# Kanalkacheln mit Ampel (läuft / fertig / Problem) samt Handlungsanweisung und das Quittieren „Akku fertig –
# herausnehmen“. Eine Stelle für Webseite (/einfach) und Android-App; ohne Qt.
# Mac app 0.9.3: role "Simple" – what a simple user may do over the interface (allow list), the channel tiles with a
# traffic light (running / done / problem) including an instruction, and acknowledging "battery done – remove it".
# One place for the web page (/einfach) and the Android app; no Qt.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# DE: Freigabeliste statt Sperrliste: Neue Schnittstellenpfade sind für Einfach-Benutzer automatisch gesperrt, bis sie
#     hier ausdrücklich eingetragen werden (Test test_einfach093 prüft jeden registrierten Schreibpfad).
# EN: allow list instead of block list: new interface paths are automatically blocked for simple users until they are
#     entered here explicitly (test test_einfach093 checks every registered write path).

import threading

# (Methode, Pfad ohne /api/v1) – HEAD zählt wie GET / (method, path without /api/v1) – HEAD counts as GET
ERLAUBT_LESEN = {
   ("info",), ("status",), ("statuscodes",), ("scan",), ("meldungen",), ("akkus",),
   ("lotse", "einstellungen"), ("lotse", "vorschlag"), ("lotse", "plaene"), ("lotse", "meldungen"),
   ("drucker",), ("etikett", "warteschlange"),
   ("etikett", "hinweise"),                 # Mac-App 0.9.4: Etiketten-Hinweise / label notes
   ("einfach",), ("einfach", "stand"), ("einfach", "vorschlag"),
   ("einrichtung", "stand"), ("ich",), ("ich", "sprache"), ("ich", "sitzungen"), ("ich", "geraete"),
}
ERLAUBT_SCHREIBEN = {
   # Ladelotse: nur mit dem Programm des Lotsen (Ströme/Programm werden im Dienst verworfen), Abbrechen nur eigene
   # pilot: only with the pilot's program (currents/program are dropped in the service), abort only own plans
   ("lotse", "pruefen"), ("lotse", "start"), ("lotse", "warten"), ("lotse", "abbrechen"),
   ("einfach", "start"), ("einfach", "quittieren"),
   ("etikett",), ("etikett", "warteschlange", "drucken"),
   # Mac-App 0.9.4: Etiketten-Rückfragen beantworten, Hinweise bestätigen / answer label questions, acknowledge
   ("etikett", "hinweis_antwort"), ("etikett", "hinweise_bestaetigen"),
   # eigenes Konto: Sprache, Paßwort, Abmelden, eigenes Handy für Mitteilungen / own account
   ("abmelden",), ("ich", "sprache"), ("ich", "passwort"), ("ich", "widerrufen"), ("ich", "abmelden_alle"),
   ("ich", "geraet"), ("ich", "geraet_entfernen"),
}
# Zwecke, die ein Einfach-Benutzer starten darf: „Voll machen“ und der vom Lotsen geplante nächste Schritt
# purposes a simple user may start: "charge full" and the next step planned by the pilot
ZWECK = "voll"


def erlaubt(methode, rest):
   """True, wenn ein Einfach-Benutzer diesen Pfad aufrufen darf. rest = Pfadteile ohne „api“/„v1“.
   True if a simple user may call this path; rest = path parts without "api"/"v1"."""
   r = tuple(rest or ())
   if methode in ("GET", "HEAD"):
      return r in ERLAUBT_LESEN
   if methode == "POST":
      return r in ERLAUBT_SCHREIBEN
   return False


# ------------------------------------------------------------------------------ Quittieren / acknowledge
_LOCK = threading.Lock()


def _signatur(k):
   """Kennzeichen eines fertigen Vorgangs im Kanal: ändert es sich, gilt die Quittung nicht mehr.
   marker of a finished process in the channel: if it changes, the acknowledgement no longer applies."""
   return "%s|%s|%s|%s" % (k.get("ergebnis_schluessel") or k.get("statuscode"), k.get("akku") or "", k.get("programm") or "",
                           k.get("kapazitaet_nenn_ah") or "")


def _quittungen(z):
   """Quittungen am Zustandsobjekt (legt das dict beim ersten Mal an).
   acknowledgements stored on the state object (creates the dict on first use)."""
   q = getattr(z, "einfach_quittiert", None)
   if q is None:
      q = {}
      try:
         z.einfach_quittiert = q
      except AttributeError:
         pass
   return q


def quittieren(z, gid, kanal, wer=""):
   """„Akku fertig – herausnehmen“ bestätigen. Nur bei fertig (5) oder Problem (6); liefert (ok, schluessel_meldung).
   acknowledge "battery done – remove it"; only for done (5) or problem (6); returns (ok, message key)."""
   g = next((x for x in (z.bild() or {}).get("geraete", []) if x.get("id") == gid), None)
   if g is None:
      return False, "einfach.geraet_unbekannt"
   try:
      k = next((x for x in g.get("kanaele", []) if int(x.get("nr")) == int(kanal)), None)
   except (TypeError, ValueError):
      k = None
   if k is None:
      return False, "einfach.geraet_unbekannt"
   # Mac-App 0.9.3: auch ein gemerktes Ergebnis (fertig/Problem) ist quittierbar / a remembered result too
   if k.get("statuscode") not in (5, 6) and k.get("ergebnis_ampel") not in ("fertig", "problem"):
      return False, "einfach.nichts_zu_quittieren"
   with _LOCK:
      _quittungen(z)[(gid, int(kanal))] = dict(signatur=_signatur(k), wer=str(wer or "")[:32])
   return True, "einfach.quittiert"


# ------------------------------------------------------------------------------ Kacheln / tiles
def hinweis_aus_kanal(k, sprache=None):
   """Zusätzlicher Hinweis aus dem Kanalstatus (z. B. Abbruchgrund, Flachkopf-Zelle) oder "". Gelesen werden die
   Felder „hinweis“, „abbruch_hinweis“ und „abbruchgrund“ – wer einen Hinweis liefern will, setzt eines davon im
   Kanaleintrag des Zustandsbilds.
   additional hint from the channel status (e.g. abort reason, flat-top cell) or ""; read from the fields "hinweis",
   "abbruch_hinweis" and "abbruchgrund" – whoever wants to provide a hint sets one of them in the channel entry."""
   # Mac-App 0.9.3: Flachkopf-Hinweis (Feld flachkopf_hinweis) in der Sprache des Benutzers zuerst
   # 0.9.3: flat-top hint (field flachkopf_hinweis) first, in the user's language
   if isinstance(k.get("flachkopf_hinweis"), str) and k["flachkopf_hinweis"].strip():
      from . import flachkopf as FK
      return FK.hinweis(sprache)
   # Mac-App 0.9.3: Ergebnis des letzten Vorgangs in der Sprache des Benutzers / last result in the user's language
   if k.get("ergebnis_schluessel"):
      from . import texte as T
      return T.t("ergebnis." + k["ergebnis_schluessel"], sprache)
   for f in ("abbruch_hinweis", "hinweis", "abbruchgrund"):
      v = k.get(f)
      if isinstance(v, str) and v.strip():
         return v.strip()
   return ""


def kachel(g, k, sprache="de", quittung=None):
   """Eine Kanalkachel für die einfache Oberfläche: ampel ∈ aus/frei/laeuft/fertig/problem, Symbol und Text (nie nur
   Farbe), Handlungsanweisung, Zusatzhinweis, ob „herausnehmen“ quittiert werden kann.
   one channel tile for the simple UI: traffic light, symbol and text (never colour only), instruction, extra hint,
   whether "remove" can be acknowledged."""
   from . import texte as T
   code = int(k.get("statuscode") or 0)
   if quittung is not None and quittung.get("signatur") != _signatur(k):
      quittung = None
   if code == 0 or g.get("verbunden") is False:
      ampel = "aus"
   elif code in (2, 3, 4):
      ampel = "laeuft"
   elif code == 5:
      ampel = "frei" if quittung else "fertig"
   elif code == 6:
      ampel = "frei" if quittung else "problem"
   elif code == 1 and k.get("ergebnis_ampel") in ("fertig", "problem"):
      # Mac-App 0.9.3: gemerktes Ergebnis des letzten Vorgangs wie auf der Kachel / remembered result as on the tile
      ampel = "frei" if quittung else k["ergebnis_ampel"]
   else:
      ampel = "frei"
   name = g.get("anzeige") or g.get("anzeigename") or g.get("name") or g.get("id") or ""
   kanal = k.get("kanal_anzeige") or T.t("einfach.kanal", sprache, n=k.get("nr"))
   d = dict(gid=g.get("id"), kanal=k.get("nr"), titel="%s · %s" % (name, kanal), ampel=ampel,
            symbol=SYMBOLE[ampel], text=T.t("einfach.ampel_" + ampel, sprache),
            anweisung=T.t("einfach.anweisung_" + ampel, sprache), akku=k.get("akku") or "",
            restzeit_s=k.get("restzeit_s"), dauer_s=k.get("dauer_s"), statuscode=code,
            quittieren=ampel in ("fertig", "problem"), hinweis="", quittiert=bool(quittung))
   if ampel in ("problem", "fertig") or k.get("ergebnis_schluessel"):
      d["hinweis"] = hinweis_aus_kanal(k, sprache)            # Stelle für Flachkopf-/Abbruchhinweise / place for hints
   if ampel == "laeuft" and k.get("restzeit_s"):
      d["text"] = T.t("einfach.ampel_laeuft_rest", sprache, dauer=_dauer(k.get("restzeit_s"), sprache))
   elif ampel == "laeuft" and k.get("restzeit_ermitteln"):
      # Mac-App 0.9.3: direkt nach dem Start, Strom noch nicht stabil / right after the start, current not stable
      d["text"] = T.t("einfach.ampel_laeuft_ermitteln", sprache)
   return d


# Symbole zusätzlich zur Farbe (barrierearm) / symbols in addition to colour (accessible)
SYMBOLE = {"aus": "\u23fb", "frei": "\u25cb", "laeuft": "\u25b6", "fertig": "\u2714", "problem": "\u26a0"}


def _dauer(s, sprache="de"):
   try:
      s = int(s)
   except (TypeError, ValueError):
      return ""
   h, m = s // 3600, (s % 3600) // 60
   from . import texte as T
   return T.t("einfach.dauer_hm", sprache, h=h, m="%02d" % m) if h else T.t("einfach.dauer_m", sprache, m=max(1, m))


def stand(z, sprache="de", wer=None, plaene=None):
   """Alles für die einfache Startseite: Kacheln aller Kanäle und die eigenen Lotse-Pläne (wer=None: alle).
   everything for the simple start page: tiles of all channels and the own pilot plans (wer=None: all)."""
   bild = z.bild() or {}
   q = _quittungen(z)
   kacheln = []
   with _LOCK:
      for g in bild.get("geraete", []):
         for k in g.get("kanaele", []):
            schl = (g.get("id"), int(k.get("nr") or 0))
            qu = q.get(schl)
            if qu is not None and qu.get("signatur") != _signatur(k):
               q.pop(schl, None); qu = None                 # neuer Vorgang/Akku entnommen / new process
            kacheln.append(kachel(g, k, sprache, qu))
   eigene = []
   for p in (plaene or []):
      if wer is not None and str(p.get("benutzer") or "").lower() != str(wer).lower():
         continue
      eigene.append(p)
   return dict(zeit=bild.get("zeit", ""), kacheln=kacheln, plaene=eigene)
