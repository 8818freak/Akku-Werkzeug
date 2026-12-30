# -*- coding: utf-8 -*-
# Mac-App 0.8.0: Zustellung von Meldungen (ohne Qt, für App und Dienst). Erkennt Übergänge der Kanäle (fertig,
# fehlgeschlagen), nimmt Meldungen des Ladelotsen, der Temperaturfühler und anderer Module an und stellt sie zu:
#   - global je Meldungsart: MQTT-Topic <praefix>/meldungen/<art> (JSON), AGFEO-HTTP-Sensor je Art, Webhook (z. B. IPS)
#   - je Benutzer (nur wenn es Benutzer gibt, also im Dienst mit Anmeldung): nach Profil, Filtern und Ruhezeit an
#     „mein Systemtelefon“ (MQTT <praefix>/meldungen/telefon/<nebenstelle>/<art> 1→0 bzw. AGFEO-HTTP-Sensor je
#     Nebenstelle) und in den Eingang für Handys (GET /api/v1/meldungen?seit=…)
#   - an den Starter eines Vorgangs („Meldung an: mein Telefon / meine Handys / niemand / andere Person“)
# Ab Werk AUS (Schnittstellen.toml [meldungen] an = false) und nur mit der Einwilligung der Schnittstellen.
# Fehler- und Systemmeldungen bekommen Verwalter immer (auch wenn sie die Art abgewählt haben).
# Mac app 0.8.0: delivery of notifications (no Qt). Detects channel transitions, accepts notes from the pilot,
# sensors and other modules, and delivers them globally per kind (MQTT, AGFEO HTTP sensor, webhook), per user
# (system phone, phone inbox) and to the starter of a process. Off by default; admins always get errors/system.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import base64
import datetime
import json
import os
import threading
import urllib.request

from . import texte as T

# Mac-App 0.9.3.1: Namen aus dem Katalog [meldungsart] (deutsch wie bisher) / names from the catalogue (German as before)
ARTEN = tuple((k, T.t("meldungsart." + k, "de")) for k in ("fertig", "fehler", "warnung", "lotse", "erinnerung", "system"))
ART_NAMEN = dict(ARTEN)
IMMER_VERWALTER = ("fehler", "system")
STARTER_ARTEN = ("fertig", "fehler", "lotse")
MAX_EINGANG = 500

STANDARD = {
   "an": False,
   "mqtt_topics": True,                 # <praefix>/meldungen/<art> (nur wenn MQTT eingeschaltet ist)
   "agfeo_sensoren": {k: 0 for k, _ in ARTEN},   # AGFEO-HTTP-Sensor je Art, 0 = keiner / per kind, 0 = none
   "telefon_weg": "mqtt",               # "mqtt" | "agfeo" | "aus" – Weg zum Systemtelefon / way to the system phone
   "nebenstellen_sensoren": {},         # AGFEO-HTTP: {"21": 11, …} Sensor je Nebenstelle / sensor per extension
   "telefon_dauer_s": 60,               # so lange steht die Meldung am Telefon auf 1 / how long the flag stays 1
   "webhook": "",                       # URL, POST JSON (z. B. IP-Symcon WebHook); leer = aus
   # Mac-App 0.8.10: Sprache für MQTT-Text und Webhook (beide Fassungen stehen zusätzlich in text_de/text_en)
   # 0.8.10: language of the MQTT text and webhook (both versions are also in text_de/text_en)
   "sprache": "de",
}

_LOCK = threading.RLock()
_AKTIV = []          # laufende Zustellungen (eine je Zustand) / running deliveries
# Mac-App 0.8.5: Long-Poll – wer auf neue Meldungen wartet, wird über diese Bedingung geweckt.
# 0.8.5: long poll – waiting requests are woken through this condition.
_NEU = threading.Condition(_LOCK)
WARTEN_MAX_S = 55                    # längste Wartezeit je Anfrage / longest wait per request
WARTENDE_MAX = 32                    # höchstens so viele gleichzeitig Wartende / at most this many waiting at once
_wartende = [0]


def _ordner():
   from . import plattform
   return plattform.daten_ordner()


def _eingang_pfad():
   return os.path.join(_ordner(), "meldungen_eingang.json")


def _geraete_pfad():
   return os.path.join(_ordner(), "meldungen_geraete.json")


def _json_lesen(pfad, vorgabe):
   """JSON-Datei lesen, bei Fehler die Vorgabe. / reads a JSON file, the default value on errors."""
   try:
      with open(pfad, encoding="utf-8") as f:
         return json.load(f)
   except (OSError, ValueError):
      return vorgabe


def _json_schreiben(pfad, d):
   """JSON-Datei sicher schreiben (erst .neu, dann umbenennen – nie halb geschrieben).
   EN: writes a JSON file safely (first .neu, then rename – never half written)."""
   os.makedirs(os.path.dirname(pfad), exist_ok=True)
   with open(pfad + ".neu", "w", encoding="utf-8") as f:
      json.dump(d, f, ensure_ascii=False, indent=1)
   os.replace(pfad + ".neu", pfad)


# --------------------------------------------------------------------------- Ruhezeit / quiet time
def ruhe_gilt(ruhe, jetzt=None):
   """True, wenn jetzt Ruhezeit ist; ruhe "22:00-07:00" (über Mitternacht erlaubt); leer = keine.
   EN: True if it is quiet time now; the range may span midnight; empty = no quiet time."""
   if not ruhe or "-" not in str(ruhe):
      return False
   try:
      a, b = [datetime.datetime.strptime(x.strip(), "%H:%M").time() for x in str(ruhe).split("-", 1)]
   except ValueError:
      return False
   t = (jetzt or datetime.datetime.now()).time()
   return (a <= t < b) if a <= b else (t >= a or t < b)


def ruhe_pruefen(ruhe):
   """"" oder Fehlertext. / "" or error text."""
   if not ruhe:
      return ""
   if "-" not in ruhe:
      return T.t("c_meldungen.ruhezeit_format", "de")
   try:
      [datetime.datetime.strptime(x.strip(), "%H:%M") for x in ruhe.split("-", 1)]
   except ValueError:
      return T.t("c_meldungen.ruhezeit_format", "de")
   return ""


# --------------------------------------------------------------------------- Empfänger / recipients
def empfaenger(meldung, benutzer):
   """Liste (name, wege) der Benutzer, die die Meldung bekommen. wege ⊆ {"telefon", "handy"}.
   meldung: dict(art, geraet, kanal, akku, gast, starter={benutzer, meldung_an, ziel} oder None).
   benutzer: Liste wie konto.oeffentlich (name, rolle, rechte, aktiv, telefone, meldungen, filter, ruhe).
   EN: returns (name, ways) of the users that get the notification; ways ⊆ {"telefon", "handy"}."""
   art = meldung.get("art")
   st = meldung.get("starter") or {}
   aktiv = [b for b in benutzer if b.get("aktiv", True)]
   nach_name = {b["name"].lower(): b for b in aktiv}
   erg = {}

   def dazu(b, wege):
      """Wege für einen Benutzer ergänzen. / adds ways for a user."""
      if b is None or not wege:
         return
      erg.setdefault(b["name"], set()).update(wege)

   def profilwege(b):
      """Handy immer, Telefon nur mit eingetragener Nebenstelle. / phone inbox always, desk phone only if set."""
      w = {"handy"}
      if b.get("telefone"):
         w.add("telefon")
      return w

   def filter_ok(b):
      """Paßt die Meldung zu den Filtern des Benutzers (Geräte, nur eigene …)? / does it pass the user's filters?"""
      f = b.get("filter") or {}
      g = f.get("geraete") or []
      if g and meldung.get("geraet") and meldung["geraet"] not in g:
         return False
      nur = f.get("nur") or "alle"
      if nur == "eigene" and (st.get("benutzer") or "").lower() != b["name"].lower():
         return False
      if nur == "ohne_gast" and meldung.get("gast"):
         return False
      if nur == "gast" and not meldung.get("gast"):
         return False
      return True

   starter_hat = bool(st.get("benutzer")) and art in STARTER_ARTEN
   if starter_hat:
      an = st.get("meldung_an") or "profil"
      sb = nach_name.get(st["benutzer"].lower())
      if an == "person":
         ziel = nach_name.get(str(st.get("ziel") or "").lower())
         dazu(ziel, profilwege(ziel) if ziel else set())
      elif an == "telefon" and sb:
         dazu(sb, {"telefon"} if sb.get("telefone") else {"handy"})
      elif an == "handys" and sb:
         dazu(sb, {"handy"})
      elif an == "profil" and sb and (sb.get("meldungen") or {}).get(art, False):
         dazu(sb, profilwege(sb))
   for b in aktiv:
      verwalter = "benutzer" in (b.get("rechte") or [])
      if art in IMMER_VERWALTER and verwalter:
         dazu(b, profilwege(b))                 # Verwalter immer / admins always
         continue
      if starter_hat:
         continue                               # Vorgang mit Starter: nur der Starter / process with starter
      if (b.get("meldungen") or {}).get(art, False) and filter_ok(b):
         dazu(b, profilwege(b))
   return sorted((n, w) for n, w in erg.items())


# --------------------------------------------------------------------------- Eingang / inbox
def eingang_schreiben(meldung, an):
   """Meldung in den Eingang (für Handys/Webseite). an = [Benutzernamen]. Liefert die neue id."""
   with _LOCK:
      d = _json_lesen(_eingang_pfad(), {"naechste": 1, "liste": []})
      e = dict(id=d["naechste"], zeit=meldung.get("zeit") or datetime.datetime.now().replace(microsecond=0).isoformat(),
               art=meldung.get("art"), art_text=ART_NAMEN.get(meldung.get("art"), ""), text=meldung.get("text", ""),
               akku=meldung.get("akku") or "", geraet=meldung.get("geraet") or "", kanal=meldung.get("kanal"),
               an=list(an), still=list(meldung.get("still") or []))
      if meldung.get("text_en"):                 # Mac-App 0.8.5: englischer Text, wenn bekannt / English text
         e["text_en"] = str(meldung["text_en"])
      d["naechste"] += 1
      d["liste"] = (d["liste"] + [e])[-MAX_EINGANG:]
      _json_schreiben(_eingang_pfad(), d)
      _NEU.notify_all()
      return e["id"]


def wecken():
   """Alle Wartenden wecken (neue Meldung oder Beenden). / wake all waiting requests (new entry or shutdown)."""
   with _LOCK:
      _NEU.notify_all()


def eingang_warten(benutzer=None, seit=0, geraet_id="", warten_s=0, ende=None, grenze=100):
   """Mac-App 0.8.5: wie eingang(), wartet aber höchstens warten_s Sekunden (≤ WARTEN_MAX_S), bis eine passende
   Meldung da ist. ende: threading.Event, das das Warten sofort beendet (Dienst/Programm wird beendet). Schreibt ein
   anderer Vorgang in die Datei, merkt das die Prüfung der Änderungszeit spätestens nach einer Sekunde.
   like eingang(), but waits at most warten_s seconds for a matching entry; ende = Event that ends the wait at once;
   writes by another process are noticed by the modification time within a second."""
   import time
   try:
      warten_s = max(0.0, min(float(warten_s or 0), WARTEN_MAX_S))
   except (TypeError, ValueError):
      warten_s = 0.0
   erg = eingang(benutzer, seit, geraet_id, grenze)
   if erg["meldungen"] or warten_s <= 0:
      return erg
   with _LOCK:
      if _wartende[0] >= WARTENDE_MAX:              # zu viele Wartende: sofort antworten / too many: answer now
         return erg
      _wartende[0] += 1
   try:
      bis = time.monotonic() + warten_s
      stand = (erg.get("letzte"), _mtime())
      while True:
         rest = bis - time.monotonic()
         if rest <= 0 or (ende is not None and ende.is_set()):
            return erg
         with _LOCK:
            _NEU.wait(min(1.0, rest))
         if ende is not None and ende.is_set():
            return erg
         neu = (None, _mtime())
         if neu[1] != stand[1]:
            stand = neu
            erg = eingang(benutzer, seit, geraet_id, grenze)
            if erg["meldungen"]:
               return erg
   finally:
      with _LOCK:
         _wartende[0] -= 1


def _mtime():
   """(Änderungszeit, Größe) der Eingangsdatei oder None – zum Erkennen fremder Änderungen.
   EN: (mtime, size) of the inbox file or None – to detect changes by other processes."""
   try:
      st = os.stat(_eingang_pfad())
      return (st.st_mtime_ns, st.st_size)
   except OSError:
      return None


def eingang(benutzer=None, seit=0, geraet_id="", grenze=100):
   """Meldungen mit id > seit. benutzer None = alle (Maschinenzugang), sonst nur an ihn gerichtete. geraet_id: die
   Einstellungen dieses Handys (Arten, Ruhezeit) werden angewendet; still=True heißt „ohne Ton“.
   entries with id > seit; per user; device settings applied (kinds, quiet time)."""
   d = _json_lesen(_eingang_pfad(), {"naechste": 1, "liste": []})
   g = geraet(benutzer, geraet_id) if (benutzer and geraet_id) else None
   erg = []
   for e in d["liste"]:
      if e["id"] <= int(seit or 0):
         continue
      if benutzer is not None and benutzer.lower() not in [x.lower() for x in e.get("an", [])]:
         continue
      if g and not g["arten"].get(e["art"], True):
         continue
      x = {k: v for k, v in e.items() if k not in ("an", "still")}
      x["still"] = bool(benutzer and benutzer in e.get("still", [])) or bool(g and ruhe_gilt(g.get("ruhe")))
      erg.append(x)
   return dict(meldungen=erg[-int(grenze):], letzte=d["naechste"] - 1, arten=dict(ARTEN))


# --------------------------------------------------------------------------- Handys / devices
def geraete(benutzer):
   d = _json_lesen(_geraete_pfad(), {})
   return list((d.get((benutzer or "").lower()) or {}).values())


def geraet(benutzer, gid):
   return next((g for g in geraete(benutzer) if g["id"] == gid), None)


def geraet_setzen(benutzer, gid, name="", arten=None, ruhe=""):
   """Einstellungen eines Handys (Android-App, 0.85) für einen Benutzer: welche Arten es zeigt und Ruhezeit.
   settings of one phone for a user: kinds shown and quiet time."""
   gid = str(gid or "").strip()[:64]
   if not gid or not benutzer:
      raise ValueError(T.t("c_meldungen.geraet_anmeldung", "de"))
   f = ruhe_pruefen(str(ruhe or ""))
   if f:
      raise ValueError(f)
   with _LOCK:
      d = _json_lesen(_geraete_pfad(), {})
      je = d.setdefault(benutzer.lower(), {})
      if gid not in je and len(je) >= 8:
         raise ValueError(T.t("c_meldungen.hoechstens_handys", "de"))
      alt = je.get(gid) or {}
      je[gid] = dict(id=gid, name=str(name or alt.get("name") or T.t("w_konto.handy", "de"))[:60],
                     arten={k: bool((arten or alt.get("arten") or {}).get(k, True)) for k, _ in ARTEN},
                     ruhe=str(ruhe or ""), zuletzt=datetime.datetime.now().replace(microsecond=0).isoformat())
      _json_schreiben(_geraete_pfad(), d)
      return je[gid]


def geraet_entfernen(benutzer, gid):
   """Handy eines Benutzers abmelden; True, wenn es eingetragen war. / removes a phone of a user; True if it existed."""
   with _LOCK:
      d = _json_lesen(_geraete_pfad(), {})
      weg = (d.get((benutzer or "").lower()) or {}).pop(str(gid), None)
      _json_schreiben(_geraete_pfad(), d)
      return weg is not None


# --------------------------------------------------------------------------- Zustellung / delivery
def melden(art, text, akku="", geraet="", kanal=None, gast=None, starter=None, text_en=None):
   """Meldung von außen (Lotse, Fühler, Erinnerungen, System) an alle laufenden Zustellungen. Ohne laufende
   Zustellung (ab Werk) passiert nichts. text_en (Mac-App 0.9.1): fertige englische Fassung, sonst übersetzt.
   note from outside to all running deliveries; nothing if off. text_en: ready English version, else translated."""
   # Mac-App 0.9.3: auch an die Ereignisse für Browser-Mitteilungen (bleibt im Programm, unabhängig vom Schalter)
   # 0.9.3: also to the events for browser notifications (stays inside the program, independent of the switch)
   try:
      from . import ereignisse
      ereignisse.aufnehmen(art, text, text_en, akku, geraet, kanal, "melden")
   except Exception:
      _plog.warning("melden: Ereignisaufnahme", exc_info=True)
   for z in list(_AKTIV):
      try:
         m = dict(art=art, text=text, akku=akku, geraet=geraet, kanal=kanal, gast=gast, starter=starter)
         if text_en:
            m["text_en"] = text_en
         z.zustellen(m)
      except Exception:
         pass


def _gast(akku):
   """Ist der Akku ein Gastakku? (Ersatz: Nummer beginnt mit G). / is the battery a guest battery?"""
   if not akku:
      return False
   try:
      from . import gast
      return bool(gast.ist_gast(akku))
   except Exception:
      _plog.debug("_gast: Rückfall über Nummernpräfix", exc_info=True)
      return str(akku).upper().startswith("G")


class Zustellung(object):
   """Beobachtet ein Zustand-Objekt und stellt Meldungen zu. mqtt: mqttdienst.Bruecke oder None; cfg: Schnittstellen
   (gesamt). konto: konto.Konto oder None. oeffnen ersetzt urlopen in Tests.
   EN: watches a Zustand object and delivers the notifications."""

   def __init__(self, zustand, cfg, mqtt=None, konto=None, oeffnen=None):
      """Einstellungen übernehmen und als Beobachter anmelden. / takes the settings and registers as an observer."""
      self.zustand = zustand
      self.cfg = dict(STANDARD, **(cfg.get("meldungen") or {}))
      self.mqtt_cfg = cfg.get("mqtt") or {}
      self.agfeo_cfg = cfg.get("agfeo_http") or {}
      self.mqtt = mqtt
      self.konto = konto
      self.oeffnen = oeffnen
      self.letzt = {}                   # (gid, nr) → statuscode
      self.vorgang = {}                 # (gid, nr) → starter des laufenden Vorgangs / starter of the running process
      self.protokoll = []               # (zeit, weg, ziel, ok, text) – für Tests und Anzeige / log
      self._timer = []

   def starten(self):
      self.zustand.beobachter.append(self._aktualisiert)
      _AKTIV.append(self)
      try:
         from . import lotse
         lotse.BEOBACHTER.append(self._lotse)
      except Exception:
         _plog.warning("Zustellung.starten: Beobachter-Anmeldung", exc_info=True)

   def stoppen(self):
      """Beobachter abmelden, Zeitgeber beenden. / unregisters the observer and stops the timers."""
      try:
         self.zustand.beobachter.remove(self._aktualisiert)
      except ValueError:
         pass
      if self in _AKTIV:
         _AKTIV.remove(self)
      try:
         from . import lotse
         lotse.BEOBACHTER.remove(self._lotse)
      except Exception:
         pass
      for t in self._timer:
         t.cancel()

   def _lotse(self, text, nummer):
      self.zustellen(dict(art="lotse", text=text, akku=nummer))

   # ------------------------------------------------------------------ Übergänge / transitions
   def _aktualisiert(self, bild):
      """Neues Zustandsbild: Statusübergänge je Kanal erkennen (erstes Bild nur merken, nicht melden).
      EN: new state image: detect status transitions per channel (the first image is only stored, not reported)."""
      for g in bild.get("geraete", []):
         for k in g.get("kanaele", []):
            sch = (g["id"], int(k["nr"]))
            alt, neu = self.letzt.get(sch), k.get("statuscode")
            self.letzt[sch] = neu
            if alt is None:
               if k.get("laeuft"):
                  self.vorgang[sch] = self._frischer_starter(sch, 10 ** 9)
               continue
            if neu == alt:
               continue
            if k.get("laeuft") and alt not in (2, 3, 4):
               self.vorgang[sch] = self._frischer_starter(sch, 300)
            if alt in (2, 3, 4) and neu in (5, 6):
               art = "fertig" if neu == 5 else "fehler"
               # Mac-App 0.8.7: „Gerätename · Kanal 1“ statt „… K1“ / device name and channel instead of "K1"
               # Mac-App 0.9.2: eigener Name kurz („Großer ALC (ALC 7000 Expert)“) und Kanalname, sonst wie bisher
               # Mac app 0.9.2: own name in short form and channel name, otherwise as before
               gname = g.get("anzeige") or g.get("name") or g.get("modell") or g["id"]
               kname = (" – %s" % k["kanalname"]) if k.get("kanalname") else ""
               titel = T.t("c_ereignisse.titel", "de") % (gname, k["nr"], kname)
               titel_en = T.t("c_ereignisse.titel", "en") % (gname, k["nr"], kname)
               akku = k.get("akku") or ""
               k_ = "c_meldungen.fertig" if neu == 5 else "c_meldungen.fehlgeschlagen"
               text = T.t(k_, "de") % (titel, (T.t("c_ereignisse.mit_akku", "de") % akku) if akku else "")
               # Mac-App 0.8.5: englischer Text für die API (lang=en) / English text for the API
               text_en = T.t(k_, "en") % (titel_en, (T.t("c_ereignisse.mit_akku", "en") % akku) if akku else "")
               if neu == 5 and k.get("kapazitaet_mah"):
                  text += ", %d mAh" % round(k["kapazitaet_mah"])
                  text_en += ", %d mAh" % round(k["kapazitaet_mah"])
               st = self.vorgang.pop(sch, None)
               self.zustellen(dict(art=art, text=text, text_en=text_en, akku=akku, geraet=g["id"], kanal=k["nr"],
                                   starter=st))

   def _frischer_starter(self, sch, alter_s):
      """Starter des Kanals, wenn er höchstens alter_s Sekunden vor dem Lauf gesetzt wurde. / fresh starter only."""
      try:
         st = self.zustand.starter_von(*sch)
      except Exception:
         _plog.debug("Zustellung._frischer_starter: Starter unbekannt", exc_info=True)
         return None
      if not st:
         return None
      try:
         alt = (datetime.datetime.now() - datetime.datetime.fromisoformat(st["zeit"])).total_seconds()
      except (KeyError, ValueError):
         return None
      return st if alt <= alter_s else None

   # ------------------------------------------------------------------ Zustellen / deliver
   def zustellen(self, m):
      """Meldung an alle Wege zustellen (global, je Benutzer, an den Starter).
      EN: delivers a notification on all ways (global, per user, to the starter)."""
      m = dict(m)
      m.setdefault("zeit", datetime.datetime.now().replace(microsecond=0).isoformat())
      if m.get("gast") is None:
         m["gast"] = _gast(m.get("akku"))
      art = m.get("art")
      if art not in ART_NAMEN:
         return []
      # Mac-App 0.8.10: Text immer auch englisch; MQTT/Webhook in der eingestellten Sprache (meldungen.sprache, Vorgabe
      # de) mit beiden Fassungen, der Eingang liefert jedem Empfänger seine Sprache (Benutzerkonto bzw. Handy).
      # 0.8.10: text always in English too; MQTT/webhook in the configured language with both versions, the inbox
      # gives every recipient his language (account or phone).
      if not m.get("text_en"):
         try:
            from . import api_texte as AT
            m["text_en"] = AT.en(m.get("text", "")) or m.get("text", "")
         except Exception:
            _plog.debug("Zustellung.zustellen: Übersetzung", exc_info=True)
            m["text_en"] = m.get("text", "")
      m["text_de"] = m.get("text", "")
      sp_ziel = str(self.cfg.get("sprache") or "de")
      if sp_ziel == "de":
         text_ziel = m["text_de"]
      elif sp_ziel == "en":
         text_ziel = m["text_en"]
      else:                                     # Mac-App 0.9.1: weitere Sprache, Rückfall Englisch / further language
         try:
            text_ziel = T.ueber(m["text_de"], sp_ziel) or m["text_en"]
         except Exception:
            _plog.debug("Zustellung.zustellen: Übersetzung", exc_info=True)
            text_ziel = m["text_en"]
      wege = []
      # global / global
      if self.cfg.get("mqtt_topics") and self.mqtt is not None:
         wege.append(self._mqtt("%s/meldungen/%s" % (self._praefix(), art), json.dumps(
            dict(art=art, text=text_ziel, text_de=m["text_de"], text_en=m["text_en"], akku=m.get("akku") or "",
                 geraet=m.get("geraet") or "", kanal=m.get("kanal"), zeit=m["zeit"]), ensure_ascii=False)))
      s = int((self.cfg.get("agfeo_sensoren") or {}).get(art) or 0)
      if s and self.agfeo_cfg.get("anlage"):
         self._agfeo_puls(s, T.t("c_meldungen.sensor_n", n=s))
         wege.append("agfeo:%d" % s)
      if str(self.cfg.get("webhook") or "").startswith(("http://", "https://")):
         self._webhook(dict(m, text=text_ziel))
         wege.append("webhook")
      # je Benutzer / per user
      benutzer = self._benutzer()
      if benutzer:
         empf = empfaenger(m, benutzer)
         nach = {b["name"]: b for b in benutzer}
         still = []
         for name, w in empf:
            b = nach.get(name) or {}
            ruhig = ruhe_gilt(b.get("ruhe"))
            if ruhig:
               still.append(name)
            if "telefon" in w and not (ruhig and art not in IMMER_VERWALTER):
               for nst in b.get("telefone") or []:
                  self._telefon(nst, art)
                  wege.append("telefon:%s" % nst)
         if empf:
            m["still"] = still
            eingang_schreiben(m, [n for n, _ in empf])
            wege.append("eingang:%s" % ",".join(n for n, _ in empf))
      else:
         eingang_schreiben(m, [])
      return wege

   def _benutzer(self):
      """Benutzerliste des Kontos (leer ohne Anmeldung). / the user list of the account (empty without login)."""
      k = self.konto
      if k is None:
         return []
      try:
         return k.benutzer_liste()
      except Exception:
         _plog.warning("Zustellung._benutzer: Benutzerliste leer", exc_info=True)
         return []

   def _praefix(self):
      return str(self.mqtt_cfg.get("praefix") or "akkuwerkzeug")

   def _log(self, weg, ziel, ok, text):
      self.protokoll.append((datetime.datetime.now().isoformat(timespec="seconds"), weg, ziel, ok, text))
      del self.protokoll[:-200]

   def _mqtt(self, topic, nachricht):
      """Über die MQTT-Brücke senden und protokollieren. / sends via the MQTT bridge and logs the result."""
      ok = False
      try:
         ok = bool(self.mqtt.client.senden(topic, nachricht))
      except Exception as e:
         self._log("mqtt", topic, False, str(e))
         return "mqtt:" + topic
      self._log("mqtt", topic, ok, nachricht[:80])
      return "mqtt:" + topic

   def _spaeter(self, s, fn):
      """fn nach s Sekunden ausführen (Daemon-Zeitgeber, abgelaufene werden aufgeräumt).
      EN: runs fn after s seconds (daemon timer, expired ones are cleaned up)."""
      t = threading.Timer(max(1, int(s)), fn)
      t.daemon = True
      self._timer = [x for x in self._timer if x.is_alive()] + [t]
      t.start()

   def _agfeo_puls(self, sensor, ziel):
      """AGFEO-HTTP-Sensor kurz auf „an“ setzen (Puls) – im Hintergrund, damit nichts blockiert.
      EN: sets an AGFEO HTTP sensor to "on" briefly (pulse) – in the background, so that nothing blocks."""
      from . import agfeo

      def senden(w):
         # DE: Sensorwert w senden und protokollieren. / EN: send the sensor value w and log it.
         ok, text = agfeo.senden(self.agfeo_cfg, sensor, w, self.oeffnen)
         self._log("agfeo", ziel, ok, text)
      threading.Thread(target=senden, args=(True,), daemon=True).start()
      self._spaeter(self.cfg.get("telefon_dauer_s") or 60, lambda: senden(False))

   def _telefon(self, nst, art):
      """Systemtelefon einer Nebenstelle benachrichtigen: MQTT 1 → nach telefon_dauer_s wieder 0, sonst AGFEO-Sensor.
      EN: notifies the system phone of an extension: MQTT 1 → back to 0 after telefon_dauer_s, else AGFEO sensor."""
      weg = self.cfg.get("telefon_weg") or "mqtt"
      nst = str(nst).strip()
      if weg == "mqtt" and self.mqtt is not None:
         t = "%s/meldungen/telefon/%s/%s" % (self._praefix(), "".join(c for c in nst if c.isalnum()), art)
         self._mqtt(t, "1")
         self._spaeter(self.cfg.get("telefon_dauer_s") or 60, lambda: self._mqtt(t, "0"))
      elif weg == "agfeo" and self.agfeo_cfg.get("anlage"):
         s = int((self.cfg.get("nebenstellen_sensoren") or {}).get(nst) or 0)
         if s:
            self._agfeo_puls(s, T.t("c_meldungen.nebenstelle_sensor", nst=nst, n=s))
         else:
            self._log("agfeo", T.t("c_meldungen.nebenstelle", nst=nst), False, T.t("c_meldungen.kein_sensor"))

   def _webhook(self, m):
      """Meldung als JSON per POST an den Webhook (Hintergrund, 5 s Zeitlimit).
      EN: posts the notification as JSON to the webhook (background, 5 s timeout)."""
      url = str(self.cfg["webhook"])
      daten = json.dumps({k: m.get(k) for k in ("art", "text", "text_de", "text_en", "akku", "geraet", "kanal", "zeit")},
                         ensure_ascii=False).encode("utf-8")

      def senden():
         # DE: nur 2xx gilt als Erfolg. / EN: only 2xx counts as success.
         r = urllib.request.Request(url, data=daten, method="POST", headers={"Content-Type": "application/json"})
         try:
            with (self.oeffnen or urllib.request.urlopen)(r, timeout=5) as a:
               self._log("webhook", url, 200 <= a.status < 300, "HTTP %s" % a.status)
         except Exception as e:
            self._log("webhook", url, False, str(e))
      threading.Thread(target=senden, daemon=True).start()


def pruefen(cfg):
   """Fehlerliste des Abschnitts [meldungen]. / errors of the [meldungen] section."""
   f = []
   m = dict(STANDARD, **(cfg.get("meldungen") or {}))
   if not m.get("an"):
      return f
   if str(m.get("sprache") or "de") not in T.sprachen():        # Mac-App 0.8.10, 0.9.1: jede vorhandene Sprache
      f.append(T.t("c_meldungen.pruef_sprache", "de") % ", ".join(T.sprachen()))
   if m.get("telefon_weg") not in ("mqtt", "agfeo", "aus"):
      f.append(T.t("c_meldungen.pruef_telefon_weg", "de"))
   w = str(m.get("webhook") or "")
   if w and not w.startswith(("http://", "https://")):
      f.append(T.t("c_meldungen.pruef_webhook", "de"))
   for k, v in (m.get("nebenstellen_sensoren") or {}).items():
      try:
         int(v)
      except (TypeError, ValueError):
         f.append(T.t("c_meldungen.pruef_sensor", "de") % k)
   return f
