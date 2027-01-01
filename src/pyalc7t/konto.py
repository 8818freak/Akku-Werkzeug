# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Benutzerverwaltung des Dienstes (Browser, App, Bedienfeld) – Benutzer mit Rollen und Einzelrechten,
# Sitzungen je Gerät (widerrufbar), Sperre nach Fehlversuchen, Heimnetzprüfung, Profil (Systemtelefone, Meldungen).
# Mac app 0.6.0: user management of the service – users with roles and single rights, per-device sessions
# (revocable), lockout after failed attempts, home-network check, profile (system phones, notifications).
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Datei Konto.json (Rechte 0600) neben der Dienst-Konfiguration. Gespeichert werden nur Hashes:
#   benutzer  = [{name, hash ("scrypt$n$r$p$<salz hex>$<hash hex>"), rolle, rechte {recht: bool}, aktiv,
#                 telefone [..], handys [..], meldungen {art: bool}, angelegt}]
#   sitzungen = [{id, hash (sha256 des Sitzungsschlüssels), benutzer, name, angelegt, zuletzt, dauerhaft}]
# Ältere Fassung (ein einziges Paßwort, PBKDF2) wird beim Laden zum Benutzer „admin“ (Verwalter) übernommen.
# Das Token aus den Schnittstellen-Einstellungen bleibt als Maschinenzugang (Skripte, Hausautomation) gültig.
# only hashes are stored; the older single password (PBKDF2) becomes user "admin" (administrator); the interface
# token stays valid as machine access.
#
from . import texte as T
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import datetime
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import threading
import time

RUNDEN = 200000                     # nur noch zum Prüfen alter PBKDF2-Hashes / only to verify old PBKDF2 hashes
SCRYPT = (2 ** 14, 8, 1)            # 16 MB je Prüfung, auch auf dem Raspberry Pi 3 flott / fast on a Pi 3 too
MIN_LAENGE = 10                     # Vorgabe der EMPFEHLUNG (0.9.3), keine Sperre mehr / default RECOMMENDATION
KURZ_GUELTIG_S = 12 * 3600          # Sitzung ohne „angemeldet bleiben“ / session without "stay signed in"
SPERRE_NACH = 5                     # Fehlversuche je Adresse bzw. Benutzer / failed attempts per address or user
SPERRE_S = 60
SPERRE_BENUTZER_NACH = 15           # je Benutzer über alle Adressen (verteiltes Raten) / per user over all addresses

# Rechte / rights
RECHTE = (("lesen", T.KText("recht.lesen")),
          ("steuern", T.KText("recht.steuern")),
          ("drucken", T.KText("recht.drucken")),
          ("akkus", T.KText("recht.akkus")),
          ("einstellungen", T.KText("recht.einstellungen")),
          ("aktualisieren", T.KText("recht.aktualisieren")),
          ("benutzer", T.KText("recht.benutzer")))
# Mac-App 0.9.3: vierte Rolle „Einfach“ (stark vereinfachte Oberfläche für Mitarbeiter, die nicht überfordert werden
# sollen): lesen, steuern NUR über den Ladelotsen mit dessen Vorschlag, Etiketten drucken. Die Einschränkung setzt der
# HTTP-Dienst durch (einfach.erlaubt): alles außer Status, Ladelotse, „herausnehmen“ quittieren, Etikett und eigenem
# Konto wird mit 403 abgelehnt. Zusätzliche Einzelrechte wirken bei „Einfach“ NICHT (nur Entziehen geht), damit die
# Rolle nicht versehentlich aufgeweicht wird – wer mehr braucht, bekommt die Rolle „Bediener“.
# Migration: nichts zu tun – bestehende Konten behalten ihre Rolle; eine ältere Programmfassung kennt „einfach“ nicht
# und gibt dann nur „lesen“ (Rückfall Betrachter), also nie mehr Rechte.
# 0.9.3: fourth role "Simple" (much simplified UI for staff who should not be overwhelmed): read, control ONLY via the
# charging pilot with its suggestion, print labels. The HTTP service enforces the restriction (einfach.erlaubt):
# everything except status, pilot, acknowledging "remove", label and own account gets 403. Additional single rights
# do NOT apply to "Simple" (only removing works) so the role is not softened by accident – who needs more gets the
# role "operator". Migration: nothing to do – existing accounts keep their role; an older program version does not
# know "einfach" and then grants only "lesen" (fallback viewer), i.e. never more rights.
EINFACH = "einfach"
ROLLEN = {"betrachter": (T.KText("rollen.betrachter"), {"lesen"}),
          EINFACH: (T.KText("einfach.rolle"), {"lesen", "steuern", "drucken"}),
          "bediener": (T.KText("rollen.bediener"), {"lesen", "steuern", "drucken", "akkus"}),
          "verwalter": (T.KText("rollen.verwalter"), {r for r, _ in RECHTE})}
MELDUNGEN = (("fertig", T.KText("meldungsart.fertig")), ("fehler", T.KText("meldungsart.fehler")),
             ("warnung", T.KText("meldungsart.warnung")), ("lotse", T.KText("meldungsart.lotse")),
             ("erinnerung", T.KText("meldungsart.erinnerung")),
             ("system", T.KText("meldungsart.system")))
# Mac-App 0.8.0: Vorgabe neuer Benutzer nur „fertig“ und „fehlgeschlagen“ (Fahrplan); Verwalter bekommen Fehler und
# Systemmeldungen ohnehin immer (meldungen.IMMER_VERWALTER).
# 0.8.0: new users default to "done" and "failed" only; admins always get errors/system anyway.
MELDUNGEN_STANDARD = dict(fertig=True, fehler=True, warnung=False, lotse=False, erinnerung=False, system=False)
# Mac-App 0.9.3: neu angelegte Konten mit Rolle „Einfach“ bekommen zusätzlich die Ladelotsen-Meldungen (Umstecken,
# nächster Schritt) – diese Nutzer arbeiten nur über den Lotsen. Bestehende Konten bleiben unverändert.
# 0.9.3: newly created "Simple" accounts additionally get the pilot notifications (re-plug, next step) – these users
# work only via the pilot. Existing accounts stay unchanged.
MELDUNGEN_STANDARD_EINFACH = dict(MELDUNGEN_STANDARD, lotse=True)
# Mac-App 0.9.3: Mitteilungen im Browser (Webseite bei offenem Tab) je Art – eigener Schalter neben dem Profil; ab
# Werk alles außer Systemmeldungen (der Browser fragt ohnehin erst nach der Erlaubnis).
# 0.9.3: browser notifications per kind – own switch next to the profile; default all except system messages (the
# browser asks for permission first anyway).
BROWSER_STANDARD = dict(fertig=True, fehler=True, warnung=True, lotse=True, erinnerung=True, system=False)
FILTER_NUR = (("alle", T.KText("c_konto.filter_alle")), ("eigene", T.KText("c_konto.filter_eigene")),
              ("ohne_gast", T.KText("c_konto.filter_ohne_gast")), ("gast", T.KText("liste.f_gast")))
_RE_NAME = re.compile(r"^[A-Za-z0-9ÄÖÜäöüß._ -]{1,32}$")


def heimnetz(adresse):
   """True für 127.0.0.1/::1, private (RFC 1918, fd00::/8) und Link-local-Adressen.
   True for loopback, private and link-local addresses (home network check)."""
   try:
      a = ipaddress.ip_address(str(adresse).split("%")[0])
   except ValueError:
      return False
   if getattr(a, "ipv4_mapped", None):
      a = a.ipv4_mapped
   return a.is_loopback or a.is_private or a.is_link_local


def hash_bilden(passwort, salz=None):
   """scrypt-Hash mit zufälligem Salz als Text „scrypt$n$r$p$salz$hash“; das Paßwort selbst wird nie gespeichert.
   scrypt hash with a random salt as text; the password itself is never stored."""
   salz = salz or secrets.token_bytes(16)
   n, r, p = SCRYPT
   h = hashlib.scrypt(passwort.encode("utf-8"), salt=salz, n=n, r=r, p=p, maxmem=64 * 1024 * 1024, dklen=32)
   return "scrypt$%d$%d$%d$%s$%s" % (n, r, p, salz.hex(), h.hex())


def hash_pruefen(passwort, gespeichert):
   """Prüft ein Paßwort gegen scrypt- oder alten PBKDF2-Hash, Vergleich in konstanter Zeit. Zu große scrypt-Werte
   werden abgelehnt (Schutz vor Speicher-/Rechenlast durch manipulierte Datei).
   Checks a password against a scrypt or old PBKDF2 hash with constant-time compare; oversized scrypt values are
   refused (protects against memory/CPU load from a tampered file)."""
   try:
      teile = gespeichert.split("$")
      if teile[0] == "scrypt":
         n, r, p, salz, soll = int(teile[1]), int(teile[2]), int(teile[3]), teile[4], teile[5]
         if n > 2 ** 20 or r > 16 or p > 4:
            return False
         ist = hashlib.scrypt(passwort.encode("utf-8"), salt=bytes.fromhex(salz), n=n, r=r, p=p,
                              maxmem=256 * 1024 * 1024, dklen=len(soll) // 2)
         return hmac.compare_digest(ist.hex(), soll)
      if teile[0] == "pbkdf2_sha256":                         # Fassung bis Stufe 2 / older format
         ist = hashlib.pbkdf2_hmac("sha256", passwort.encode("utf-8"), bytes.fromhex(teile[2]), int(teile[1]))
         return hmac.compare_digest(ist.hex(), teile[3])
   except (ValueError, AttributeError, IndexError):
      pass
   return False


# ------------------------------------------------------------------ Mac-App 0.9.3: Paßwortrichtlinie / password policy
# DE: Bisher fest „mindestens 10 Zeichen“ als harte Sperre, ohne Hinweis vorher. Jetzt einstellbar (Konto.json,
#     Schlüssel „richtlinie“): Mindestlänge ab 1, wahlweise Ziffer/Sonderzeichen/Groß+Klein, Schalter „hart“.
#     Ab Werk nur EMPFEHLUNG (10 Zeichen): Verstöße sind Warnungen mit Rückfrage („trotzdem verwenden?“), keine Sperre.
#     Leerzeichen am Rand sind immer nur eine Warnung, ein leeres Paßwort geht nie. Die Richtlinie gilt nur beim
#     SETZEN – Anmelden mit einem bestehenden kurzen Paßwort geht immer.
# EN: so far a fixed hard "at least 10 characters" without prior notice. Now configurable (Konto.json, key
#     "richtlinie"): minimum length from 1, optional digit/special character/upper+lower case, switch "hard".
#     Default is only a RECOMMENDATION (10 characters): violations are warnings with a question, no block. Spaces at
#     the edges are always only a warning, an empty password never works. The policy applies only when SETTING a
#     password – signing in with an existing short password always works.
RICHTLINIE_STANDARD = dict(laenge=MIN_LAENGE, ziffer=False, sonderzeichen=False, gross_klein=False, hart=False)
LAENGE_MAX = 128


def richtlinie_normal(r=None):
   """Richtlinie mit Vorgaben ergänzt und auf gültige Werte gebracht. / policy completed with defaults, values sane."""
   d = dict(RICHTLINIE_STANDARD)
   for k, v in dict(r or {}).items():
      if k in d:
         d[k] = v
   try:
      d["laenge"] = max(1, min(LAENGE_MAX, int(d["laenge"])))
   except (TypeError, ValueError):
      d["laenge"] = MIN_LAENGE
   for k in ("ziffer", "sonderzeichen", "gross_klein", "hart"):
      d[k] = bool(d[k])
   return d


def richtlinie_aus_datei(pfad):
   """Richtlinie aus einer Kontodatei lesen (fehlt sie: Vorgabe), ohne ein Konto-Objekt anzulegen (Programmsperre).
   read the policy from an account file (missing: default) without creating an account object (program lock)."""
   try:
      with open(pfad, "r", encoding="utf-8") as f:
         return richtlinie_normal(json.load(f).get("richtlinie"))
   except (OSError, ValueError, AttributeError):
      return richtlinie_normal()


def passwort_pruefen(pw, richtlinie=None):
   """(verstöße gegen Regeln, Randwarnungen) als Listen von Kennungen: "leer", "laenge", "ziffer", "sonderzeichen",
   "gross_klein" bzw. "rand". / (rule violations, edge warnings) as lists of codes."""
   r = richtlinie_normal(richtlinie)
   pw = pw or ""
   if not pw:
      return ["leer"], []
   v = []
   if len(pw) < r["laenge"]:
      v.append("laenge")
   if r["ziffer"] and not any(c.isdigit() for c in pw):
      v.append("ziffer")
   if r["sonderzeichen"] and all(c.isalnum() or c.isspace() for c in pw):
      v.append("sonderzeichen")
   if r["gross_klein"] and not (any(c.isupper() for c in pw) and any(c.islower() for c in pw)):
      v.append("gross_klein")
   return v, (["rand"] if pw.strip() != pw else [])


def _t(schluessel, sprache, **w):
   return T.t(schluessel, sprache or "de", **w)


def regeln_text(richtlinie=None, sprache="de"):
   """Die gültigen Regeln als kurzer Satz für die Anzeige VOR der Eingabe. / the rules as a short sentence."""
   r = richtlinie_normal(richtlinie)
   teile = [_t("pw.regel_laenge", sprache, n=r["laenge"])]
   for k in ("ziffer", "sonderzeichen", "gross_klein"):
      if r[k]:
         teile.append(_t("pw.regel_" + k, sprache))
   return _t("pw.regeln_hart" if r["hart"] else "pw.regeln_empfohlen", sprache, regeln=", ".join(teile))


def regeln_json(richtlinie=None, sprache="de"):
   """Richtlinie samt Anzeigetext für Webseite und App. / policy with display text for web page and app."""
   d = richtlinie_normal(richtlinie)
   d["text"] = regeln_text(d, sprache)
   return d


def gruende_text(kennungen, richtlinie=None, sprache="de"):
   """Kennungen → „kürzer als 10 Zeichen, ohne Ziffer“. / codes → readable reasons."""
   r = richtlinie_normal(richtlinie)
   return ", ".join(_t("pw.grund_" + k, sprache, n=r["laenge"]) for k in kennungen)


class PasswortRegel(ValueError):
   """Mac-App 0.9.3: Paßwort verstößt gegen die Richtlinie. hart=True → abgelehnt (mit Grund); hart=False → nur
   Warnung, mit trotzdem=True erneut versuchen. str() ist der deutsche Text; text(sprache) für andere Sprachen.
   0.9.3: password violates the policy. hart=True → refused (with reason); hart=False → only a warning, retry with
   trotzdem=True. str() is the German text; text(sprache) for other languages."""
   def __init__(self, kennungen, richtlinie, hart):
      """Merkt Gründe, Richtlinie und Härte; Ausnahmetext ist der deutsche Text.
      stores reasons, policy and hardness; the exception text is the German text."""
      self.kennungen = list(kennungen)
      self.richtlinie = richtlinie_normal(richtlinie)
      self.hart = bool(hart)
      self.code = "passwort_regel" if self.hart else "passwort_warnung"
      super().__init__(self.text("de"))

   def text(self, sprache="de"):
      """Meldung in der Sprache: abgelehnt (hart) oder Warnung, mit Gründen und Regeln.
      message in the language: refused (hard) or warning, with reasons and rules."""
      g = gruende_text(self.kennungen, self.richtlinie, sprache)
      if self.hart:
         return _t("pw.abgelehnt", sprache, gruende=g, regeln=regeln_text(self.richtlinie, sprache))
      return _t("pw.warnung", sprache, gruende=g, regeln=regeln_text(self.richtlinie, sprache))

   def antwort(self, sprache="de"):
      """JSON-Antwort für die Schnittstelle. / JSON answer for the interface."""
      return dict(ok=False, code=self.code, rueckfrage=not self.hart, gruende=self.kennungen,
                  meldung=self.text(sprache), passwortregeln=regeln_json(self.richtlinie, sprache))


def passwort_kontrolle(pw, richtlinie=None, trotzdem=False):
   """Wirft PasswortRegel bei harten Verstößen bzw. (ohne trotzdem) bei Warnungen; sonst nichts.
   raises PasswortRegel on hard violations or (without trotzdem) on warnings; otherwise nothing."""
   r = richtlinie_normal(richtlinie)
   v, rand = passwort_pruefen(pw, r)
   if "leer" in v:
      raise PasswortRegel(["leer"], r, True)
   if v and r["hart"]:
      raise PasswortRegel(v, r, True)
   if (v or rand) and not trotzdem:
      raise PasswortRegel(v + rand, r, False)


def passwort_fehler(pw, richtlinie=None):
   """Text des ersten Hindernisses (harte Regel oder Warnung ohne Rückfrage) oder "". / first obstacle text or ""."""
   try:
      passwort_kontrolle(pw, richtlinie)
   except PasswortRegel as x:
      return str(x)
   return ""


def _jetzt():
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def rechte_aus(rolle, einzel=None):
   """Menge der Rechte aus Rolle und Einzelrechten (True = zusätzlich, False = entzogen). Mac-App 0.9.3: bei „Einfach“
   wirkt nur das Entziehen. / rights from role + overrides; 0.9.3: for "Simple" only removing applies."""
   r = set(ROLLEN.get(rolle, ROLLEN["betrachter"])[1])
   for k, v in (einzel or {}).items():
      if k in dict(RECHTE):
         if v and rolle == EINFACH:
            continue
         (r.add if v else r.discard)(k)
   return r


def einzel_bereinigen(rolle, einzel):
   """Mac-App 0.9.3: Einzelrechte zum Speichern – bei „Einfach“ nur Entzüge (False), sonst alle bekannten.
   0.9.3: single rights to store – for "Simple" only removals (False), otherwise all known ones."""
   d = {k: bool(v) for k, v in dict(einzel or {}).items() if k in dict(RECHTE)}
   if rolle == EINFACH:
      d = {k: v for k, v in d.items() if not v}
   return d


def rolle_name(rolle, sprache=None):
   """Mac-App 0.9.3: Anzeigename einer Rolle in der gewünschten Sprache (Textkatalog „rollen.*“; unbekannt → der
   deutsche Name bzw. „?“). / 0.9.3: display name of a role in the requested language (catalogue "rollen.*")."""
   de = ROLLEN.get(rolle, ("?",))[0]
   if rolle not in ROLLEN:
      return de
   try:
      tx = T.t("rollen." + rolle, sprache)
      return tx if tx and tx != "rollen." + rolle else de
   except Exception:
      _plog.debug("rolle_name: Textkatalog", exc_info=True)
      return de


def rollen_namen(sprache=None):
   """Mac-App 0.9.3: {schlüssel: Anzeigename} aller Rollen in der Sprache. / {key: display name} of all roles."""
   return {k: rolle_name(k, sprache) for k in ROLLEN}


def ist_einfach(b):
   """Mac-App 0.9.3: True für einen (aktiven) Benutzer mit Rolle „Einfach“ (b = Eintrag oder öffentliche Daten).
   0.9.3: True for an (active) user with the role "Simple"."""
   return bool(b) and b.get("rolle") == EINFACH and bool(b.get("aktiv", True))


class Konto(object):
   """Benutzer, Rechte, Sitzungen und Sperren des Dienstes (Datei Konto.json), threadsicher über eine Sperre.
   Users, rights, sessions and lockouts of the service (file Konto.json), thread-safe via a lock."""
   def __init__(self, pfad):
      """Lädt die Kontodatei (fehlt sie, beginnt man leer) und übernimmt das alte Einzelpaßwort als „admin“.
      Loads the account file (missing = empty start) and migrates the old single password to "admin"."""
      self.pfad = pfad
      self.sperre = threading.RLock()
      self.fehlversuche = {}           # adresse bzw. "u:"+name → [anzahl, gesperrt_bis]
      self.d = dict(benutzer=[], sitzungen=[], einrichtung_fertig=False)
      try:
         with open(pfad, "r", encoding="utf-8") as f:
            self.d.update(json.load(f))
      except (OSError, ValueError):
         pass
      # Übernahme der Fassung mit einem einzigen Paßwort / migrate the single-password format
      alt = self.d.pop("passwort", "")
      if alt and not self.d["benutzer"]:
         self.d["benutzer"].append(self._neu("admin", alt, "verwalter"))
         for s in self.d["sitzungen"]:
            s.setdefault("benutzer", "admin")
         try:
            self._speichern()
         except OSError:
            pass

   # ------------------------------------------------------------------ Speichern / save
   def _speichern(self):
      """Atomar speichern: erst „.neu“ mit Rechten 0600 schreiben, dann ersetzen. / save atomically: write ".neu" (0600), then replace."""
      os.makedirs(os.path.dirname(os.path.abspath(self.pfad)), exist_ok=True)
      neu = self.pfad + ".neu"
      fd = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
      with os.fdopen(fd, "w", encoding="utf-8") as f:
         json.dump(self.d, f, ensure_ascii=False, indent=1)
      os.replace(neu, self.pfad)

   # ------------------------------------------------------------------ Benutzer / users
   @staticmethod
   def _neu(name, hash_, rolle):
      return dict(name=name, hash=hash_, rolle=rolle, rechte={}, aktiv=True, telefone=[], handys=[],
                  meldungen=dict(MELDUNGEN_STANDARD_EINFACH if rolle == EINFACH else MELDUNGEN_STANDARD),
                  filter=dict(geraete=[], nur="alle"), ruhe="", angelegt=_jetzt())

   def _b(self, name):
      n = str(name or "").strip().lower()
      return next((b for b in self.d["benutzer"] if b["name"].lower() == n), None)

   def hat_passwort(self):
      """True, sobald es mindestens einen Benutzer gibt. / any user exists."""
      return bool(self.d["benutzer"])

   def benutzer_liste(self, sprache=None):
      return [self.oeffentlich(b, sprache) for b in self.d["benutzer"]]

   def oeffentlich(self, b, sprache=None):
      """Benutzerdaten ohne Hash für die Oberfläche (b = Eintrag oder Name). Mac-App 0.9.3: rolle_text in der
      gewünschten Sprache (None = Deutsch). / user data without hash for the UI; 0.9.3: rolle_text in the requested
      language (None = German)."""
      if isinstance(b, str):
         b = self._b(b)
      if not b:
         return None
      return dict(name=b["name"], rolle=b["rolle"], rolle_text=rolle_name(b["rolle"], sprache or "de"),
                  rechte=sorted(rechte_aus(b["rolle"], b.get("rechte"))), einzel=dict(b.get("rechte") or {}),
                  aktiv=bool(b.get("aktiv", True)), telefone=list(b.get("telefone") or []),
                  handys=list(b.get("handys") or []), meldungen=dict(MELDUNGEN_STANDARD, **(b.get("meldungen") or {})),
                  filter=dict(dict(geraete=[], nur="alle"), **(b.get("filter") or {})), ruhe=b.get("ruhe", ""),
                  angelegt=b.get("angelegt", ""), sprache=b.get("sprache", "") or "",
                  einfach=b.get("rolle") == EINFACH,                   # Mac-App 0.9.3
                  browser=dict(BROWSER_STANDARD, **(b.get("browser") or {})))      # Mac-App 0.9.3

   def rechte(self, name):
      """Rechte eines Benutzers; gesperrte oder unbekannte haben keine. / rights of a user; locked or unknown ones have none."""
      b = self._b(name)
      if not b or not b.get("aktiv", True):
         return set()
      return rechte_aus(b["rolle"], b.get("rechte"))

   def einfach(self, name):
      """Mac-App 0.9.3: True, wenn der Benutzer die Rolle „Einfach“ hat (dann gilt die vereinfachte Oberfläche).
      0.9.3: True if the user has the role "Simple" (then the simplified interface applies)."""
      return ist_einfach(self._b(name))

   def _verwalter_uebrig(self, ohne=None):
      return [b for b in self.d["benutzer"] if b is not ohne and b.get("aktiv", True)
              and "benutzer" in rechte_aus(b["rolle"], b.get("rechte"))]

   def benutzer_anlegen(self, name, passwort, rolle="bediener", rechte=None, trotzdem=False):
      """Neuen Benutzer anlegen; der erste muß Benutzer verwalten dürfen (sonst sperrt man sich aus).
      Create a new user; the first one must be allowed to manage users (else nobody could)."""
      with self.sperre:
         name = str(name or "").strip()
         if not _RE_NAME.match(name):
            raise ValueError(T.t("c_api_texte.benutzername_1_32_zeichen_buchstaben", "de"))
         if self._b(name):
            raise ValueError(T.t("c_api_texte.diesen_benutzer_gibt_es_schon", "de"))
         if rolle not in ROLLEN:
            raise ValueError(T.t("c_api_texte.unbekannte_rolle", "de"))
         if not self.d["benutzer"] and "benutzer" not in rechte_aus(rolle, rechte):
            raise ValueError(T.t("c_api_texte.der_erste_benutzer_muss_benutzer", "de"))
         passwort_kontrolle(passwort, self.richtlinie(), trotzdem)        # Mac-App 0.9.3
         b = self._neu(name, hash_bilden(passwort), rolle)
         b["rechte"] = einzel_bereinigen(rolle, rechte)                  # Mac-App 0.9.3
         self.d["benutzer"].append(b)
         self._speichern()
         return self.oeffentlich(b)

   def benutzer_aendern(self, name, rolle=None, rechte=None, aktiv=None, passwort=None, trotzdem=False):
      """Durch Verwalter: Rolle, Einzelrechte, gesperrt/aktiv, neues Paßwort (beendet seine Sitzungen); mindestens
      ein aktiver Verwalter muß bleiben.
      By an administrator: role, single rights, active, new password (ends his sessions); at least one active
      administrator must remain."""
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError(T.t("c_api_texte.benutzer_unbekannt", "de"))
         neu = dict(b)
         if rolle is not None:
            if rolle not in ROLLEN:
               raise ValueError(T.t("c_api_texte.unbekannte_rolle", "de"))
            neu["rolle"] = rolle
         if rechte is not None:
            neu["rechte"] = {k: bool(v) for k, v in rechte.items() if k in dict(RECHTE)}
         neu["rechte"] = einzel_bereinigen(neu["rolle"], neu.get("rechte"))   # Mac-App 0.9.3: „Einfach“ / "Simple"
         if aktiv is not None:
            neu["aktiv"] = bool(aktiv)
         if "benutzer" not in rechte_aus(neu["rolle"], neu["rechte"]) or not neu["aktiv"]:
            if not self._verwalter_uebrig(ohne=b):
               raise ValueError(T.t("c_api_texte.mindestens_ein_aktiver_benutzer_muss", "de"))
         if passwort is not None:
            passwort_kontrolle(passwort, self.richtlinie(), trotzdem)     # Mac-App 0.9.3
            neu["hash"] = hash_bilden(passwort)
         b.update(neu)
         if passwort is not None or not b["aktiv"]:
            self._sitzungen_weg(b["name"])
         self._speichern()
         return self.oeffentlich(b)

   def benutzer_loeschen(self, name):
      """Benutzer samt Sitzungen löschen; der letzte Verwalter bleibt. / delete a user and his sessions; the last admin stays."""
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError(T.t("c_api_texte.benutzer_unbekannt", "de"))
         if not self._verwalter_uebrig(ohne=b):
            raise ValueError(T.t("c_api_texte.der_letzte_verwalter_kann_nicht", "de"))
         self.d["benutzer"].remove(b)
         self._sitzungen_weg(b["name"])
         self._speichern()

   def profil_setzen(self, name, telefone=None, handys=None, meldungen=None, filter=None, ruhe=None):
      """Eigenes Profil: Systemtelefone (Nebenstellen), Handys (Geräte-IDs der App), Meldungsarten.
      own profile: system phones (extensions), phones (app device ids), notification kinds."""
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError(T.t("c_api_texte.benutzer_unbekannt", "de"))
         if telefone is not None:
            t = [str(x).strip()[:20] for x in telefone if str(x).strip()]
            if len(t) > 8 or any(not re.match(r"^[0-9*#+ ]{1,20}$", x) for x in t):
               raise ValueError(T.t("vm093k.da_095", "de"))
            b["telefone"] = t
         if handys is not None:
            b["handys"] = [str(x).strip()[:64] for x in handys if str(x).strip()][:8]
         if meldungen is not None:
            alt = dict(MELDUNGEN_STANDARD, **(b.get("meldungen") or {}))
            b["meldungen"] = {k: bool(meldungen.get(k, alt[k])) for k in MELDUNGEN_STANDARD}
         # Mac-App 0.8.0: Filter (Geräte, eigene/Gastakkus) und Ruhezeit / filter and quiet time
         if filter is not None:
            nur = str(filter.get("nur") or "alle")
            if nur not in dict(FILTER_NUR):
               raise ValueError(T.t("c_api_texte.filter_alle_eigene_ohne_gast", "de"))
            b["filter"] = dict(geraete=[str(x)[:20] for x in (filter.get("geraete") or [])][:20], nur=nur)
         if ruhe is not None:
            from .meldungen import ruhe_pruefen
            r = str(ruhe or "").strip()
            f = ruhe_pruefen(r)
            if f:
               raise ValueError(f)
            b["ruhe"] = r
         self._speichern()
         return self.oeffentlich(b)

   # ------------------------------------------------------------------ Mac-App 0.9.3: Browser-Mitteilungen
   def browser_arten(self, name):
      """Meldungsarten, die dieser Benutzer als Browser-Mitteilung bekommt (Menge). / kinds shown as browser notice."""
      b = self._b(name)
      if not b or not b.get("aktiv", True):
         return set()
      d = dict(BROWSER_STANDARD, **(b.get("browser") or {}))
      return {k for k, v in d.items() if v}

   def browser_setzen(self, name, arten):
      """Schalter „im Browser“ je Art speichern (unbekannte Arten werden übergangen) → neues dict.
      store the "in the browser" switch per kind (unknown kinds are skipped) → new dict."""
      if not isinstance(arten, dict):
         raise ValueError(T.t("vm093k.da_096", "de"))
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError(T.t("c_api_texte.benutzer_unbekannt", "de"))
         alt = dict(BROWSER_STANDARD, **(b.get("browser") or {}))
         b["browser"] = {k: bool(arten.get(k, alt[k])) for k in BROWSER_STANDARD}
         self._speichern()
         return dict(b["browser"])

   # ------------------------------------------------------------------ Mac-App 0.8.10: Sprache, Ansichten
   def sprache(self, name):
      """Sprache eines Benutzers ("de", "en" oder "" = wie Browser/Handy). / language of a user ("" = like client)."""
      b = self._b(name)
      return (b or {}).get("sprache", "") or ""

   def sprache_setzen(self, name, sprache):
      """Sprache eines Benutzers setzen ("" = wie Browser/Handy). / set the language of a user ("" = like the client)."""
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError(T.t("c_api_texte.benutzer_unbekannt", "de"))
         s = str(sprache or "").strip().lower()[:3]
         if s and s not in T.sprachen():
            raise ValueError(T.t("vm093k.da_097", "de") % ", ".join(T.sprachen()))
         b["sprache"] = s
         self._speichern()
         return s

   def einstellungen(self, name):
      """Gemerkte Ansichten des Benutzers (z. B. Sortierung/Filter der Akkuliste). / remembered views of the user."""
      b = self._b(name)
      return dict((b or {}).get("ansichten") or {})

   def einstellungen_setzen(self, name, werte):
      """Gemerkte Ansichten ergänzen (Schlüssel auf 40 Zeichen gekürzt). / update remembered views (keys cut to 40 chars)."""
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError(T.t("c_api_texte.benutzer_unbekannt", "de"))
         a = dict(b.get("ansichten") or {})
         a.update({str(k)[:40]: v for k, v in dict(werte or {}).items()})
         b["ansichten"] = a
         self._speichern()
         return dict(a)

   # ------------------------------------------------------------------ Paßwort / password
   def passwort_setzen(self, neu, alt=None, name=None, trotzdem=False):
      """Ohne Benutzer: ersten Verwalter anlegen (Name Vorgabe „admin“). Sonst eigenes Paßwort ändern (altes nötig);
      beim Wechsel enden alle Sitzungen dieses Benutzers.
      no users: create first administrator; otherwise change own password (old needed)."""
      with self.sperre:
         if not self.d["benutzer"]:
            self.benutzer_anlegen(name or "admin", neu, "verwalter", trotzdem=trotzdem)
            return
         b = self._b(name) if name else (self.d["benutzer"][0] if len(self.d["benutzer"]) == 1 else None)
         if not b:
            raise ValueError(T.t("c_api_texte.benutzer_unbekannt", "de"))
         if not hash_pruefen(alt or "", b["hash"]):
            raise ValueError(T.t("c_api_texte.bisheriges_passwort_falsch", "de"))
         passwort_kontrolle(neu, self.richtlinie(), trotzdem)            # Mac-App 0.9.3
         b["hash"] = hash_bilden(neu)
         self._sitzungen_weg(b["name"])
         self._speichern()

   # ------------------------------------------------------------------ Mac-App 0.9.3: Richtlinie / policy
   def richtlinie(self):
      """Gültige Paßwortrichtlinie (ab Werk nur Empfehlung). / current password policy (default: recommendation)."""
      return richtlinie_normal(self.d.get("richtlinie"))

   def richtlinie_setzen(self, r):
      """Richtlinie speichern (durch Verwalter); gilt ab dem nächsten SETZEN eines Paßworts.
      store the policy (by an administrator); applies from the next time a password is SET."""
      with self.sperre:
         self.d["richtlinie"] = richtlinie_normal(dict(self.richtlinie(), **dict(r or {})))
         self._speichern()
         return dict(self.d["richtlinie"])

   # ------------------------------------------------------------------ Sitzungen / sessions
   def gesperrt(self, adresse, name=""):
      """True, wenn Adresse oder Benutzer nach Fehlversuchen noch gesperrt ist. / True if address or user is still locked out."""
      jetzt = time.monotonic()
      for k in (adresse, "u:" + str(name or "").lower()):
         e = self.fehlversuche.get(k)
         if e and e[1] > jetzt:
            return True
      return False

   def _fehlschlag(self, *schluessel):
      """Fehlversuch zählen; ab der Grenze (je Adresse 5, je Benutzer 15) für SPERRE_S Sekunden sperren.
      Count a failed attempt; at the limit (5 per address, 15 per user) lock for SPERRE_S seconds."""
      for k in schluessel:
         e = self.fehlversuche.setdefault(k, [0, 0.0])
         e[0] += 1
         if e[0] >= (SPERRE_BENUTZER_NACH if k.startswith("u:") else SPERRE_NACH):
            e[0] = 0; e[1] = time.monotonic() + SPERRE_S

   def anmelden(self, benutzer, passwort, adresse, name="", dauerhaft=False):
      """Sitzungsschlüssel oder ValueError. benutzer leer = der einzige Benutzer (Fassung mit einem Paßwort).
      session key or ValueError; empty user = the only user."""
      if not benutzer and len(self.d["benutzer"]) == 1:
         benutzer = self.d["benutzer"][0]["name"]
      with self.sperre:
         if self.gesperrt(adresse, benutzer):
            raise ValueError(T.t("c_api_texte.zu_viele_fehlversuche_bitte_eine", "de"))
         b = self._b(benutzer)
         ok = bool(b) and hash_pruefen(passwort or "", b["hash"])
         if not b:
            # DE: Unbekannter Benutzer: trotzdem einen Hash rechnen, damit die Laufzeit nicht verrät, ob es ihn gibt.
            # EN: unknown user: still compute a hash so the timing does not reveal whether the user exists.
            hash_pruefen(passwort or "", hash_bilden("x" * 10))   # ähnliche Laufzeit / similar timing
         if not ok:
            self._fehlschlag(adresse, "u:" + str(benutzer or "").lower())
            raise ValueError(T.t("c_api_texte.benutzername_oder_passwort_falsch", "de"))
         if not b.get("aktiv", True):
            raise ValueError(T.t("c_api_texte.dieser_benutzer_ist_gesperrt", "de"))
         self.fehlversuche.pop(adresse, None); self.fehlversuche.pop("u:" + b["name"].lower(), None)
         if b["hash"].startswith("pbkdf2"):                    # bei Gelegenheit auf scrypt heben / upgrade
            b["hash"] = hash_bilden(passwort)
         return self._sitzung_neu(b["name"], name, dauerhaft, adresse)

   def _sitzung_neu(self, benutzer, name, dauerhaft, adresse=""):
      """Neue Sitzung; gespeichert wird nur der SHA-256 des Schlüssels, der Schlüssel geht an den Aufrufer.
      New session; only the SHA-256 of the key is stored, the key goes to the caller."""
      schluessel = secrets.token_urlsafe(24)
      self.d["sitzungen"].append(dict(id=secrets.token_hex(4), hash=hashlib.sha256(schluessel.encode()).hexdigest(),
                                      benutzer=benutzer, name=str(name or T.t("c_konto.browser", "de"))[:60], angelegt=_jetzt(),
                                      zuletzt=_jetzt(), dauerhaft=bool(dauerhaft), adresse=str(adresse or "")[:64]))
      self._speichern()
      return schluessel

   def sitzung_gekoppelt(self, benutzer, name, adresse=""):
      """Mac-App 0.8.6: dauerhafte Sitzung für ein per Code gekoppeltes Handy → Schlüssel (ValueError bei unbekanntem
      oder gesperrtem Benutzer). / 0.8.6: permanent session for a phone paired by code."""
      with self.sperre:
         b = self._b(benutzer)
         if not b or not b.get("aktiv", True):
            raise ValueError(T.t("vm093k.da_098", "de") % benutzer)
         s = self._sitzung_neu(b["name"], name, True, adresse)
         self.d["sitzungen"][-1]["gekoppelt"] = True
         self._speichern()
         return s

   def sitzung(self, schluessel, adresse=None):
      """Sitzungseintrag zum Schlüssel oder None (abgelaufene Kurzsitzungen und Sitzungen gelöschter bzw. gesperrter
      Benutzer werden entfernt). / session or None."""
      if not schluessel or len(schluessel) < 20:
         return None
      h = hashlib.sha256(schluessel.encode()).hexdigest()
      with self.sperre:
         for s in list(self.d["sitzungen"]):
            if hmac.compare_digest(s["hash"], h):
               b = self._b(s.get("benutzer"))
               if not b or not b.get("aktiv", True):
                  self.d["sitzungen"].remove(s); self._speichern()
                  return None
               if not s.get("dauerhaft"):
                  try:
                     alt = (datetime.datetime.now() - datetime.datetime.fromisoformat(s["zuletzt"])).total_seconds()
                  except ValueError:
                     alt = KURZ_GUELTIG_S + 1
                  if alt > KURZ_GUELTIG_S:
                     self.d["sitzungen"].remove(s); self._speichern()
                     return None
               jetzt = _jetzt()
               # Mac-App 0.9.3: letzte Adresse merken (Liste „Zugänge“) / remember the last address (access list)
               neu_adr = adresse is not None and str(adresse)[:64] != s.get("adresse", "")
               if s["zuletzt"][:16] != jetzt[:16] or neu_adr:   # höchstens einmal je Minute / write ≤ 1/min
                  s["zuletzt"] = jetzt
                  if adresse is not None:
                     s["adresse"] = str(adresse)[:64]
                  self._speichern()
               return s
      return None

   def sitzungen(self, benutzer=None):
      return [{k: v for k, v in s.items() if k != "hash"} for s in self.d["sitzungen"]
              if benutzer is None or str(s.get("benutzer", "")).lower() == str(benutzer).lower()]

   def widerrufen(self, sid, benutzer=None):
      """Eine Sitzung beenden (mit benutzer: nur eigene). / end one session (with benutzer: only own)."""
      with self.sperre:
         n = len(self.d["sitzungen"])
         self.d["sitzungen"] = [s for s in self.d["sitzungen"] if not (s["id"] == sid and (
            benutzer is None or str(s.get("benutzer", "")).lower() == str(benutzer).lower()))]
         if len(self.d["sitzungen"]) != n:
            self._speichern()
            return True
      return False

   def _sitzungen_weg(self, benutzer):
      self.d["sitzungen"] = [s for s in self.d["sitzungen"]
                             if str(s.get("benutzer", "")).lower() != str(benutzer).lower()]

   def passwort_sitzungen_beenden(self):
      """Mac-App 0.9.3: Benutzeranmeldung abgeschaltet → alle mit Paßwort angemeldeten Sitzungen beenden; per Code
      gekoppelte Handys bleiben eingetragen (sie ruhen, solange die Benutzeranmeldung aus ist). Liefert die Anzahl.
      0.9.3: user sign-in switched off → end all password sessions; phones paired by code stay listed (dormant while
      sign-in is off). Returns the count."""
      with self.sperre:
         n = len(self.d["sitzungen"])
         self.d["sitzungen"] = [s for s in self.d["sitzungen"] if s.get("gekoppelt")]
         if len(self.d["sitzungen"]) != n:
            self._speichern()
         return n - len(self.d["sitzungen"])

   def alle_abmelden(self, benutzer=None):
      """„Überall abmelden“: alle Sitzungen eines Benutzers bzw. (None) aller Benutzer; liefert die Anzahl.
      Log out everywhere: all sessions of one user or (None) of all users; returns the count."""
      with self.sperre:
         n = len(self.d["sitzungen"])
         if benutzer is None:
            self.d["sitzungen"] = []
         else:
            self._sitzungen_weg(benutzer)
         self._speichern()
         return n - len(self.d["sitzungen"])

   # ------------------------------------------------------------------ Einrichtung / setup
   def einrichtung_fertig(self):
      return bool(self.d.get("einrichtung_fertig"))

   def einrichtung_abschliessen(self):
      """Ersteinrichtung als fertig vermerken. / mark the first-time setup as done."""
      with self.sperre:
         self.d["einrichtung_fertig"] = True
         self._speichern()


class AppAnmeldung(object):
   """Mac-App 0.8.5: Benutzeranmeldung im Desktop-Programm (Schnittstellen → HTTP → „Benutzeranmeldung“, ab Werk aus).
   Stellt dem HTTP-Dienst nur das Konto bereit – Anmelden, Abmelden, eigenes Profil/Handys und (für Verwalter) die
   Benutzerverwaltung. Die Browser-Einrichtung des Dienstes (Geräte, Netz, Aktualisierung, erstes Paßwort) gibt es
   hier nicht; den ersten Verwalter legt man im Programm an. Das Token bleibt als Maschinenzugang gültig.
   0.8.5: user sign-in in the desktop program (off by default). Gives the HTTP service only the account – sign-in,
   sign-out, own profile/phones and (for admins) user management. No browser setup; the first admin is created in the
   program. The token stays valid as machine access."""
   nur_anmeldung = True

   def __init__(self, konto):
      self.konto = konto

   def stand(self):
      """Stand für den HTTP-Dienst: Passwort gesetzt, Einrichtung fertig, Version, Desktop mit Anmeldung.
      state for the HTTP service: password set, setup done, version, desktop with sign-in."""
      from .alccore import MAC_VERSION
      return dict(passwort_gesetzt=self.konto.hat_passwort(), fertig=True, version=MAC_VERSION, desktop=True,
                  benutzeranmeldung=True)


def app_konto_pfad():
   """Kontodatei des Desktop-Programms (dieselbe, die die Meldungs-Zustellung liest). / desktop account file."""
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Konto.json")
