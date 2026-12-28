# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Liste ALLER Zugänge zu Webseite und Schnittstelle (Befund 27.12.2026: „Gekoppelte Handys …“ zeigte
# nur per Code gekoppelte Geräte, ein mit Token oder Benutzer+Paßwort verbundenes Handy fehlte).
#   - per Code gekoppelte Handys ohne Benutzer (kopplung.py, Kopplungen.json),
#   - Konto-Sitzungen (Benutzer, Gerätename, angelegt, letzter Zugriff, Adresse; per Code gekoppelte Benutzer-Handys
#     sind auch Sitzungen),
#   - Zugriffe mit dem Token: nur Adresse, Programmkennung (User-Agent, gekürzt) und Zeit, NIE das Token selbst;
#     Datei Zugriffe.json (Rechte 0600) im Datenordner, höchstens MAX Einträge, höchstens einmal je Minute geschrieben.
# Entziehen: Kopplung widerrufen, Sitzung abmelden; das Token gibt es nur einmal → „Token neu erzeugen“ (Rückfrage
# in der Oberfläche), danach sind die alten Token-Einträge gegenstandslos und werden geleert.
# Mac app 0.9.3: list of ALL accesses to web page and interface (finding: "paired phones" only showed phones paired by
# code). Code pairings, account sessions and token accesses (only address, user agent, time – never the token; file
# Zugriffe.json 0600, at most MAX entries, written at most once a minute). Revoking: revoke pairing, end session; the
# token exists only once → "create a new token" (confirmed in the UI), then the old token entries are cleared.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import datetime
import json
import os
import secrets
import threading

MAX = 50
DATEI = "Zugriffe.json"
_SPERRE = threading.Lock()
_D = {"pfad": None, "eintraege": None}


def _jetzt():
   return datetime.datetime.now().isoformat(timespec="seconds")


def _pfad():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), DATEI)


def _laden():
   """Einträge (im Speicher gehalten, solange der Pfad gleich bleibt). / entries (kept in memory)."""
   p = _pfad()
   if _D["pfad"] != p or _D["eintraege"] is None:
      try:
         with open(p, encoding="utf-8") as f:
            e = [x for x in json.load(f).get("token", []) if isinstance(x, dict)]
      except (OSError, ValueError, AttributeError):
         e = []
      _D.update(pfad=p, eintraege=e[:MAX])
   return _D["eintraege"]


def _speichern():
   """Atomar mit 0600 schreiben (die Datei verrät, wer wann zugreift). / write atomically with mode 0600."""
   p = _pfad()
   os.makedirs(os.path.dirname(p), exist_ok=True)
   fd = os.open(p + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
   try:
      os.fchmod(fd, 0o600)
   except (OSError, AttributeError):
      pass
   with os.fdopen(fd, "w", encoding="utf-8") as f:
      json.dump({"version": 1, "token": _D["eintraege"]}, f, ensure_ascii=False, indent=1)
   os.replace(p + ".neu", p)


def vermerken(adresse, programm=""):
   """Zugriff mit dem Token vermerken (Adresse + gekürzter User-Agent); schreibt höchstens einmal je Minute und
   Eintrag. / note a token access (address + shortened user agent); writes at most once a minute per entry."""
   adr = str(adresse or "")[:64]
   prg = " ".join(str(programm or "").split())[:80]
   jetzt = _jetzt()
   with _SPERRE:
      e = _laden()
      x = next((y for y in e if y.get("adresse") == adr and y.get("programm") == prg), None)
      schreiben = False
      if x is None:
         x = dict(id=secrets.token_hex(4), adresse=adr, programm=prg, erst=jetzt, zuletzt=jetzt, anzahl=0)
         e.insert(0, x)
         schreiben = True
      x["anzahl"] = int(x.get("anzahl") or 0) + 1
      if x.get("zuletzt", "")[:16] != jetzt[:16]:
         x["zuletzt"] = jetzt
         schreiben = True
      if schreiben:
         e.sort(key=lambda y: y.get("zuletzt", ""), reverse=True)
         del e[MAX:]
         try:
            _speichern()
         except OSError:
            pass


def token_zugriffe():
   with _SPERRE:
      return [dict(x) for x in _laden()]


def vergessen():
   """Alle Token-Einträge leeren (nach „Token neu erzeugen“). / clear all token entries (after a new token)."""
   with _SPERRE:
      _laden()
      _D["eintraege"] = []
      try:
         _speichern()
      except OSError:
         pass


def alle(konto_obj=None, benutzeranmeldung=True):
   """Alle Zugänge als Liste von dicts: art ("kopplung" | "sitzung" | "token"), id, name, benutzer, gekoppelt,
   angelegt, zuletzt, adresse, programm, ruht (Sitzung, während die Benutzeranmeldung aus ist).
   all accesses as a list of dicts."""
   from . import kopplung
   erg = [dict(art="kopplung", id=g["id"], name=g.get("name", ""), benutzer="", gekoppelt=True,
               angelegt=g.get("angelegt", ""), zuletzt=g.get("zuletzt", ""), adresse=g.get("adresse", ""),
               programm="", ruht=False) for g in kopplung.geraete()]
   if konto_obj is not None:
      erg += [dict(art="sitzung", id=s["id"], name=s.get("name", ""), benutzer=s.get("benutzer", ""),
                   gekoppelt=bool(s.get("gekoppelt")), angelegt=s.get("angelegt", ""), zuletzt=s.get("zuletzt", ""),
                   adresse=s.get("adresse", ""), programm="", ruht=not benutzeranmeldung,
                   dauerhaft=bool(s.get("dauerhaft"))) for s in konto_obj.sitzungen()]
   erg += [dict(art="token", id=x["id"], name=x.get("programm", "") or "–", benutzer="", gekoppelt=False,
                angelegt=x.get("erst", ""), zuletzt=x.get("zuletzt", ""), adresse=x.get("adresse", ""),
                programm=x.get("programm", ""), anzahl=x.get("anzahl", 0), ruht=False) for x in token_zugriffe()]
   return erg


def entziehen(art, zid, konto_obj=None):
   """Kopplung widerrufen bzw. Sitzung beenden → True, wenn es den Zugang gab. Token-Einträge gehen nur über
   token_neu() (es gibt nur ein Token). / revoke a pairing or end a session; token entries only via token_neu()."""
   from . import kopplung
   if art == "kopplung":
      return kopplung.widerrufen(str(zid))
   if art == "sitzung" and konto_obj is not None:
      return konto_obj.widerrufen(str(zid))
   return False


def token_neu(server_cfg=None, einrichtung=None):
   """Neues Token erzeugen und speichern: im Programm in Schnittstellen.toml, im Dienst in dessen Konfiguration;
   ein laufender HTTP-Dienst übernimmt es sofort (server_cfg ist sein Einstellungs-dict). → neues Token.
   create and store a new token (program: Schnittstellen.toml, service: its config); a running HTTP service takes it
   over at once (server_cfg is its settings dict). → new token."""
   from . import schnittstellen as S
   neu = S.neues_token()
   if einrichtung is not None and not getattr(einrichtung, "nur_anmeldung", False):
      with einrichtung.sperre:
         d = einrichtung.konfig()
         d.setdefault("http", {})["token"] = neu
         einrichtung.konfig_schreiben(d)
   else:
      c = S.laden()
      c["http"]["token"] = neu
      S.speichern(c)
   if server_cfg is not None:
      server_cfg["token"] = neu
   vergessen()
   return neu
