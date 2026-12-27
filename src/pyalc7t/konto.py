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
MIN_LAENGE = 10
KURZ_GUELTIG_S = 12 * 3600          # Sitzung ohne „angemeldet bleiben“ / session without "stay signed in"
SPERRE_NACH = 5                     # Fehlversuche je Adresse bzw. Benutzer / failed attempts per address or user
SPERRE_S = 60
SPERRE_BENUTZER_NACH = 15           # je Benutzer über alle Adressen (verteiltes Raten) / per user over all addresses

# Rechte / rights
RECHTE = (("lesen", "Status, Kurven und Akkus ansehen"),
          ("steuern", "Kanäle starten und stoppen"),
          ("drucken", "Etiketten drucken"),
          ("akkus", "Akkus anlegen und ändern"),
          ("einstellungen", "Geräte, Schnittstellen, Netz und Drucker einrichten"),
          ("aktualisieren", "Programm-Aktualisierung einspielen"),
          ("benutzer", "Benutzer verwalten"))
ROLLEN = {"betrachter": ("Betrachter", {"lesen"}),
          "bediener": ("Bediener", {"lesen", "steuern", "drucken", "akkus"}),
          "verwalter": ("Verwalter", {r for r, _ in RECHTE})}
MELDUNGEN = (("fertig", "Vorgang fertig"), ("fehler", "Vorgang fehlgeschlagen / Fehler"),
             ("warnung", "Warnungen (Temperatur, Abweichung)"), ("lotse", "Ladelotse: Umstecken, nächster Schritt"),
             ("erinnerung", "Ladeerinnerungen"),
             ("system", "Systemmeldungen (Speicher, Netzlaufwerk, Aktualisierung)"))
# Mac-App 0.8.0: Vorgabe neuer Benutzer nur „fertig“ und „fehlgeschlagen“ (Fahrplan); Verwalter bekommen Fehler und
# Systemmeldungen ohnehin immer (meldungen.IMMER_VERWALTER).
# 0.8.0: new users default to "done" and "failed" only; admins always get errors/system anyway.
MELDUNGEN_STANDARD = dict(fertig=True, fehler=True, warnung=False, lotse=False, erinnerung=False, system=False)
FILTER_NUR = (("alle", "alle Vorgänge"), ("eigene", "nur selbst gestartete"), ("ohne_gast", "ohne Gastakkus"),
              ("gast", "nur Gastakkus"))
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


def passwort_fehler(pw):
   """Fehlertext oder "". / error text or empty."""
   if len(pw or "") < MIN_LAENGE:
      return "Das Paßwort braucht mindestens %d Zeichen" % MIN_LAENGE
   if pw.strip() != pw:
      return "Bitte keine Leerzeichen am Anfang oder Ende"
   return ""


def _jetzt():
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def rechte_aus(rolle, einzel=None):
   """Menge der Rechte aus Rolle und Einzelrechten (True = zusätzlich, False = entzogen). / rights from role + overrides."""
   r = set(ROLLEN.get(rolle, ROLLEN["betrachter"])[1])
   for k, v in (einzel or {}).items():
      if k in dict(RECHTE):
         (r.add if v else r.discard)(k)
   return r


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
                  meldungen=dict(MELDUNGEN_STANDARD), filter=dict(geraete=[], nur="alle"), ruhe="", angelegt=_jetzt())

   def _b(self, name):
      n = str(name or "").strip().lower()
      return next((b for b in self.d["benutzer"] if b["name"].lower() == n), None)

   def hat_passwort(self):
      """True, sobald es mindestens einen Benutzer gibt. / any user exists."""
      return bool(self.d["benutzer"])

   def benutzer_liste(self):
      return [self.oeffentlich(b) for b in self.d["benutzer"]]

   def oeffentlich(self, b):
      """Benutzerdaten ohne Hash für die Oberfläche (b = Eintrag oder Name). / user data without hash for the UI."""
      if isinstance(b, str):
         b = self._b(b)
      if not b:
         return None
      return dict(name=b["name"], rolle=b["rolle"], rolle_text=ROLLEN.get(b["rolle"], ("?",))[0],
                  rechte=sorted(rechte_aus(b["rolle"], b.get("rechte"))), einzel=dict(b.get("rechte") or {}),
                  aktiv=bool(b.get("aktiv", True)), telefone=list(b.get("telefone") or []),
                  handys=list(b.get("handys") or []), meldungen=dict(MELDUNGEN_STANDARD, **(b.get("meldungen") or {})),
                  filter=dict(dict(geraete=[], nur="alle"), **(b.get("filter") or {})), ruhe=b.get("ruhe", ""),
                  angelegt=b.get("angelegt", ""), sprache=b.get("sprache", "") or "")

   def rechte(self, name):
      """Rechte eines Benutzers; gesperrte oder unbekannte haben keine. / rights of a user; locked or unknown ones have none."""
      b = self._b(name)
      if not b or not b.get("aktiv", True):
         return set()
      return rechte_aus(b["rolle"], b.get("rechte"))

   def _verwalter_uebrig(self, ohne=None):
      return [b for b in self.d["benutzer"] if b is not ohne and b.get("aktiv", True)
              and "benutzer" in rechte_aus(b["rolle"], b.get("rechte"))]

   def benutzer_anlegen(self, name, passwort, rolle="bediener", rechte=None):
      """Neuen Benutzer anlegen; der erste muß Benutzer verwalten dürfen (sonst sperrt man sich aus).
      Create a new user; the first one must be allowed to manage users (else nobody could)."""
      with self.sperre:
         name = str(name or "").strip()
         if not _RE_NAME.match(name):
            raise ValueError("Benutzername: 1–32 Zeichen, Buchstaben, Ziffern, Punkt, Strich, Leerzeichen")
         if self._b(name):
            raise ValueError("Diesen Benutzer gibt es schon")
         if rolle not in ROLLEN:
            raise ValueError("Unbekannte Rolle")
         if not self.d["benutzer"] and "benutzer" not in rechte_aus(rolle, rechte):
            raise ValueError("Der erste Benutzer muß Benutzer verwalten dürfen")
         f = passwort_fehler(passwort)
         if f:
            raise ValueError(f)
         b = self._neu(name, hash_bilden(passwort), rolle)
         b["rechte"] = {k: bool(v) for k, v in (rechte or {}).items() if k in dict(RECHTE)}
         self.d["benutzer"].append(b)
         self._speichern()
         return self.oeffentlich(b)

   def benutzer_aendern(self, name, rolle=None, rechte=None, aktiv=None, passwort=None):
      """Durch Verwalter: Rolle, Einzelrechte, gesperrt/aktiv, neues Paßwort (beendet seine Sitzungen); mindestens
      ein aktiver Verwalter muß bleiben.
      By an administrator: role, single rights, active, new password (ends his sessions); at least one active
      administrator must remain."""
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError("Benutzer unbekannt")
         neu = dict(b)
         if rolle is not None:
            if rolle not in ROLLEN:
               raise ValueError("Unbekannte Rolle")
            neu["rolle"] = rolle
         if rechte is not None:
            neu["rechte"] = {k: bool(v) for k, v in rechte.items() if k in dict(RECHTE)}
         if aktiv is not None:
            neu["aktiv"] = bool(aktiv)
         if "benutzer" not in rechte_aus(neu["rolle"], neu["rechte"]) or not neu["aktiv"]:
            if not self._verwalter_uebrig(ohne=b):
               raise ValueError("Mindestens ein aktiver Benutzer muß Benutzer verwalten dürfen")
         if passwort is not None:
            f = passwort_fehler(passwort)
            if f:
               raise ValueError(f)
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
            raise ValueError("Benutzer unbekannt")
         if not self._verwalter_uebrig(ohne=b):
            raise ValueError("Der letzte Verwalter kann nicht gelöscht werden")
         self.d["benutzer"].remove(b)
         self._sitzungen_weg(b["name"])
         self._speichern()

   def profil_setzen(self, name, telefone=None, handys=None, meldungen=None, filter=None, ruhe=None):
      """Eigenes Profil: Systemtelefone (Nebenstellen), Handys (Geräte-IDs der App), Meldungsarten.
      own profile: system phones (extensions), phones (app device ids), notification kinds."""
      with self.sperre:
         b = self._b(name)
         if not b:
            raise ValueError("Benutzer unbekannt")
         if telefone is not None:
            t = [str(x).strip()[:20] for x in telefone if str(x).strip()]
            if len(t) > 8 or any(not re.match(r"^[0-9*#+ ]{1,20}$", x) for x in t):
               raise ValueError("Systemtelefone: höchstens 8 Rufnummern/Nebenstellen (Ziffern, *, #, +)")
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
               raise ValueError("Filter: alle, eigene, ohne_gast oder gast")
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
            raise ValueError("Benutzer unbekannt")
         s = str(sprache or "").strip().lower()[:3]
         from . import texte as T                    # Mac-App 0.9.1: jede vorhandene Sprache / any available language
         if s and s not in T.sprachen():
            raise ValueError("Sprache: %s oder leer" % ", ".join(T.sprachen()))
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
            raise ValueError("Benutzer unbekannt")
         a = dict(b.get("ansichten") or {})
         a.update({str(k)[:40]: v for k, v in dict(werte or {}).items()})
         b["ansichten"] = a
         self._speichern()
         return dict(a)

   # ------------------------------------------------------------------ Paßwort / password
   def passwort_setzen(self, neu, alt=None, name=None):
      """Ohne Benutzer: ersten Verwalter anlegen (Name Vorgabe „admin“). Sonst eigenes Paßwort ändern (altes nötig);
      beim Wechsel enden alle Sitzungen dieses Benutzers.
      no users: create first administrator; otherwise change own password (old needed)."""
      with self.sperre:
         if not self.d["benutzer"]:
            self.benutzer_anlegen(name or "admin", neu, "verwalter")
            return
         b = self._b(name) if name else (self.d["benutzer"][0] if len(self.d["benutzer"]) == 1 else None)
         if not b:
            raise ValueError("Benutzer unbekannt")
         if not hash_pruefen(alt or "", b["hash"]):
            raise ValueError("Bisheriges Paßwort falsch")
         f = passwort_fehler(neu)
         if f:
            raise ValueError(f)
         b["hash"] = hash_bilden(neu)
         self._sitzungen_weg(b["name"])
         self._speichern()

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
            raise ValueError("Zu viele Fehlversuche – bitte eine Minute warten")
         b = self._b(benutzer)
         ok = bool(b) and hash_pruefen(passwort or "", b["hash"])
         if not b:
            # DE: Unbekannter Benutzer: trotzdem einen Hash rechnen, damit die Laufzeit nicht verrät, ob es ihn gibt.
            # EN: unknown user: still compute a hash so the timing does not reveal whether the user exists.
            hash_pruefen(passwort or "", hash_bilden("x" * MIN_LAENGE))   # ähnliche Laufzeit / similar timing
         if not ok:
            self._fehlschlag(adresse, "u:" + str(benutzer or "").lower())
            raise ValueError("Benutzername oder Paßwort falsch")
         if not b.get("aktiv", True):
            raise ValueError("Dieser Benutzer ist gesperrt")
         self.fehlversuche.pop(adresse, None); self.fehlversuche.pop("u:" + b["name"].lower(), None)
         if b["hash"].startswith("pbkdf2"):                    # bei Gelegenheit auf scrypt heben / upgrade
            b["hash"] = hash_bilden(passwort)
         return self._sitzung_neu(b["name"], name, dauerhaft)

   def _sitzung_neu(self, benutzer, name, dauerhaft):
      """Neue Sitzung; gespeichert wird nur der SHA-256 des Schlüssels, der Schlüssel geht an den Aufrufer.
      New session; only the SHA-256 of the key is stored, the key goes to the caller."""
      schluessel = secrets.token_urlsafe(24)
      self.d["sitzungen"].append(dict(id=secrets.token_hex(4), hash=hashlib.sha256(schluessel.encode()).hexdigest(),
                                      benutzer=benutzer, name=str(name or "Browser")[:60], angelegt=_jetzt(),
                                      zuletzt=_jetzt(), dauerhaft=bool(dauerhaft)))
      self._speichern()
      return schluessel

   def sitzung_gekoppelt(self, benutzer, name):
      """Mac-App 0.8.6: dauerhafte Sitzung für ein per Code gekoppeltes Handy → Schlüssel (ValueError bei unbekanntem
      oder gesperrtem Benutzer). / 0.8.6: permanent session for a phone paired by code."""
      with self.sperre:
         b = self._b(benutzer)
         if not b or not b.get("aktiv", True):
            raise ValueError("Benutzer „%s“ gibt es nicht (mehr) oder er ist gesperrt" % benutzer)
         s = self._sitzung_neu(b["name"], name, True)
         self.d["sitzungen"][-1]["gekoppelt"] = True
         self._speichern()
         return s

   def sitzung(self, schluessel):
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
               if s["zuletzt"][:16] != jetzt[:16]:          # höchstens einmal je Minute schreiben / write ≤ 1/min
                  s["zuletzt"] = jetzt; self._speichern()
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
      from .alccore import MAC_VERSION
      return dict(passwort_gesetzt=self.konto.hat_passwort(), fertig=True, version=MAC_VERSION, desktop=True)


def app_konto_pfad():
   """Kontodatei des Desktop-Programms (dieselbe, die die Meldungs-Zustellung liest). / desktop account file."""
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Konto.json")
