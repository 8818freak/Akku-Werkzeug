# -*- coding: utf-8 -*-
# Mac-App 0.4.0: Einstellungen und Start/Stopp der lokalen Schnittstellen (HTTP/JSON mit Webseite, MQTT mit
# Home-Assistant-Discovery und AGFEO-Topics, wahlweise AGFEO-HTTP-Eingang). Ohne Qt – auch für den Dienst.
# Mac app 0.4.0: settings and start/stop of the local interfaces. Without Qt – also for the service.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Grundsätze / principles:
#  - Ab Werk ist alles AUS; Einschalten nur nach ausdrücklicher Einwilligung (Feld einwilligung).
#  - HTTP lauscht standardmäßig nur auf 127.0.0.1; das Heimnetz nur auf Wunsch (heimnetz = true). Ein Token ist Pflicht.
#  - Die App ruft nichts im Internet auf – nur den vom Nutzer eingetragenen MQTT-Broker bzw. die AGFEO-Anlage.
#  - Steuern (Start/Stopp) nur, wenn je Schnittstelle erlaubt und der Treiber freigegeben ist.
#  - everything OFF by default; HTTP on 127.0.0.1 only unless heimnetz; token required; only user-entered hosts.

from . import texte as T
import copy
import os
import secrets
import tomllib

STANDARD = {
   "einwilligung": "",                  # Datum der Einwilligung; leer = Schnittstellen bleiben aus / consent date
   "http": {"an": False, "heimnetz": False, "port": 8657, "token": "", "webseite": True, "steuern": False,
            "drucken": False,        # Mac-App 0.6.0: Etiketten über HTTP drucken, ab Werk aus / off by default
            # Mac-App 0.8.8: Akkus/Akkutypen über HTTP mit dem Token anlegen, ab Werk aus (Benutzer brauchen das
            # Recht „akkus“) / 0.8.8: create batteries/types with the token, off by default (users need "akkus")
            "akkus": False,
            "benutzer": False,       # Mac-App 0.8.5: Benutzeranmeldung im Programm, ab Werk aus / user sign-in, off
            # Mac-App 0.9.3: HTTPS mit eigener Zertifizierungsstelle (zertifikat.py), ab Werk aus; https_port eigener
            # Port, nur_https = http abschalten (sonst beides) / HTTPS with own CA, off by default; own port; https only
            "https": False, "https_port": 8658, "nur_https": False},
   "mqtt": {"an": False, "host": "", "port": 1883, "benutzer": "", "passwort": "", "tls": False,
            "praefix": "akkuwerkzeug", "ha_discovery": True, "ha_praefix": "homeassistant", "einheiten": "si",
            "steuern": False, "json_schluessel": "value", "client_id": ""},
   "agfeo_http": {"an": False, "anlage": "", "benutzer": "", "passwort": "", "sensor_fertig": 1, "sensor_fehler": 2,
                  "sensor_laeuft": 0},
   # Mac-App 0.8.0: Zustellung von Meldungen (meldungen.py), ab Werk aus / notification delivery, off by default
   "meldungen": {"an": False, "mqtt_topics": True,
                 "agfeo_sensoren": {"fertig": 0, "fehler": 0, "warnung": 0, "lotse": 0, "erinnerung": 0, "system": 0},
                 "telefon_weg": "mqtt", "nebenstellen_sensoren": {}, "telefon_dauer_s": 60, "webhook": "", "sprache": "de"},
   # Mac-App 0.8.0: externe Temperaturfühler (fuehler.py), ab Werk aus / external temperature sensors, off by default
   "fuehler": {"an": False, "temper": False, "ds18b20": False, "mqtt_topic": "", "grenze_c": 45.0,
               "zuordnung": {},
               # Mac-App 0.9.4: MQTT-Fühlerwert gilt nach so vielen Sekunden als veraltet / MQTT value stale after s
               "mqtt_veraltet_s": 300},
}


def datei():
   from . import plattform
   return os.path.join(plattform.daten_ordner(), "Schnittstellen.toml")


def _mischen(basis, neu):
   """Mischt neu rekursiv über eine Kopie von basis (fehlende Schlüssel behalten ihre Vorgabe).
      Merges neu recursively over a copy of basis (missing keys keep their default)."""
   erg = copy.deepcopy(basis)
   for k, v in (neu or {}).items():
      if isinstance(v, dict) and isinstance(erg.get(k), dict):
         erg[k] = _mischen(erg[k], v)
      else:
         erg[k] = v
   return erg


def laden(pfad=None):
   """Liest die Einstellungen und ergänzt sie mit den Vorgaben (kaputte Datei = nur Vorgaben).
      Reads the settings and completes them with the defaults (broken file = defaults only)."""
   pfad = pfad or datei()
   try:
      with open(pfad, "rb") as f:
         d = tomllib.load(f)
   except (OSError, tomllib.TOMLDecodeError):
      d = {}
   return _mischen(STANDARD, {k: d[k] for k in STANDARD if k in d})


def speichern(cfg, pfad=None):
   """Schreibt die Einstellungen atomar (erst .neu, dann umbenennen) und nur für den Besitzer lesbar.
      Writes the settings atomically (first .neu, then rename) and readable by the owner only."""
   from . import tomlschreiber
   pfad = pfad or datei()
   os.makedirs(os.path.dirname(pfad), exist_ok=True)
   text = tomlschreiber.dumps({k: cfg[k] for k in STANDARD}, kopf=[
      "Schnittstellen – Mathias Akku-Werkzeug (local interfaces)",
      "Ab Werk alles aus. HTTP nur 127.0.0.1, außer heimnetz = true. Token ist Pflicht.",
      "Everything off by default. HTTP on 127.0.0.1 only unless heimnetz = true. Token is required."])
   with open(pfad + ".neu", "w", encoding="utf-8") as f:
      f.write(text)
   os.replace(pfad + ".neu", pfad)
   try:
      os.chmod(pfad, 0o600)             # enthält Paßwörter / contains passwords
   except OSError:
      pass


def neues_token():
   return secrets.token_urlsafe(18)


def pruefen(cfg):
   """Fehlerliste der Einstellungen. / list of errors."""
   f = []
   h, m, a = cfg["http"], cfg["mqtt"], cfg["agfeo_http"]
   if (h["an"] or m["an"] or a["an"] or cfg.get("meldungen", {}).get("an") or cfg.get("fuehler", {}).get("an")) \
         and not cfg.get("einwilligung"):
      f.append(T.t("c_schnittstellen.ohne_einwilligung_bleiben_alle_schnittstellen", "de"))
   if h["an"]:
      if len(str(h.get("token") or "")) < 12:
         f.append(T.t("c_schnittstellen.http_token_fehlt_oder_ist", "de"))
      if not (1024 <= int(h.get("port") or 0) <= 65535 or h.get("port") == 0):     # 0 = frei (Tests) / any (tests)
         f.append(T.t("c_schnittstellen.http_port_muss_zwischen_1024", "de"))
      f += https_pruefen(h)
   if m["an"]:
      if not str(m.get("host") or "").strip():
         f.append(T.t("c_schnittstellen.mqtt_broker_adresse_fehlt", "de"))
      if not 1 <= int(m.get("port") or 0) <= 65535:
         f.append(T.t("c_schnittstellen.mqtt_port_ungueltig", "de"))
      from .zustand import kennung_teil
      if kennung_teil(m.get("praefix"), "") != str(m.get("praefix")):
         f.append(T.t("c_schnittstellen.mqtt_praefix_nur_aus_a", "de"))
      if m.get("einheiten") not in ("si", "milli"):
         f.append(T.t("c_schnittstellen.mqtt_einheiten_muss_si_oder", "de"))
   if a["an"] and not str(a.get("anlage") or "").strip():
      f.append(T.t("c_schnittstellen.agfeo_http_adresse_der_anlage", "de"))
   from . import meldungen
   f += meldungen.pruefen(cfg)
   return f


def https_pruefen(h):
   """Mac-App 0.9.3: Fehlerliste der HTTPS-Einstellungen (eigener Port 1024–65535, bei „beides“ ungleich dem
   http-Port). / 0.9.3: errors of the HTTPS settings (own port, different from the http port when both run)."""
   if not h.get("https"):
      return []
   try:
      sp = int(h.get("https_port") if h.get("https_port") not in (None, "") else 8658)
   except (TypeError, ValueError):
      return [T.t("vm093k.da_034", "de")]
   if not (1024 <= sp <= 65535 or sp == 0):                                # 0 = frei (Tests) / any (tests)
      return [T.t("c_schnittstellen.https_port_muss_zwischen_1024", "de")]
   if sp and not h.get("nur_https") and sp == int(h.get("port") or 0):
      return [T.t("c_schnittstellen.https_port_muss_sich_vom", "de")]
   return []


def benutzeranmeldung_umstellen(alt_http, neu_http, konto_obj):
   """Mac-App 0.9.3: Wird der Schalter „Benutzeranmeldung“ ausgeschaltet (gespeichert), enden alle mit Paßwort
   angemeldeten Sitzungen; per Code gekoppelte Handys bleiben eingetragen und ruhen (aus = nur Token). → Anzahl.
   0.9.3: when the "user sign-in" switch is turned off (saved), all password sessions end; phones paired by code stay
   listed and are dormant (off = token only). → count."""
   if konto_obj is None or not (alt_http or {}).get("benutzer") or (neu_http or {}).get("benutzer"):
      return 0
   return konto_obj.passwort_sitzungen_beenden()


class Verwaltung(object):
   """Startet und stoppt die eingeschalteten Schnittstellen für ein Zustand-Objekt.
   starts and stops the enabled interfaces for a Zustand object."""

   def __init__(self, zustand, cfg=None, einrichtung=None):
      """Merkt Zustand und Einstellungen; noch wird nichts gestartet.
         Stores state and settings; nothing is started yet."""
      self.zustand = zustand
      self.einrichtung = einrichtung       # Mac-App 0.6.0: Browser-Einrichtung im Dienst / browser setup
      self.cfg = cfg or laden()
      self.http = None
      self.mqtt = None
      self.agfeo = None
      self.zustellung = None            # Mac-App 0.8.0
      self.fuehler = None               # Mac-App 0.8.0
      self.konto_obj = None             # Mac-App 0.8.5: gemeinsames Konto-Objekt / shared account object
      self.meldungen = []

   def _konto(self):
      """Konto der Einrichtung (Dienst) oder – in der App – die Kontodatei im Datenordner, falls vorhanden.
      account of the setup (service) or the account file in the data folder (app), if any."""
      if self.einrichtung is not None:
         return self.einrichtung.konto
      from . import konto
      p = konto.app_konto_pfad()
      return konto.Konto(p) if os.path.isfile(p) else None

   def _anmeldung(self, c):
      """Mac-App 0.8.5: Einrichtung (Dienst) bzw. – im Programm mit eingeschalteter Benutzeranmeldung und mindestens
      einem Benutzer – konto.AppAnmeldung; sonst None (nur Token). Liefert (objekt, konto).
      0.8.5: setup (service) or AppAnmeldung (program with sign-in on and a user); else None (token only)."""
      if self.einrichtung is not None:
         return self.einrichtung, self.einrichtung.konto
      k = self._konto()
      if c["http"].get("benutzer") and k is not None and k.hat_passwort():
         from . import konto
         return konto.AppAnmeldung(k), k
      return None, k

   def starten(self):
      """Startet alle eingeschalteten Schnittstellen neu; liefert Meldungen (Fehler und Adressen) für die Anzeige.
         Ohne Einwilligung bleibt alles aus; eine fehlerhafte Schnittstelle hält die übrigen nicht auf.
         (Re)starts all enabled interfaces; returns messages (errors and addresses) for display.
         Without consent everything stays off; one faulty interface does not stop the others."""
      self.stoppen()
      self.meldungen = []
      c = self.cfg
      fehler = pruefen(c)
      if fehler:
         self.meldungen = fehler
         if not c.get("einwilligung"):
            return self.meldungen
      anmeldung, konto_obj = self._anmeldung(c)     # ein Konto-Objekt für HTTP und Zustellung / one account object
      self.konto_obj = konto_obj                     # auch für den Benutzerdialog (kein zweites Objekt) / for dialog
      if c["http"]["an"] and not any(x.startswith("HTTP") for x in fehler):
         from . import httpdienst
         try:
            self.http = httpdienst.Server(self.zustand, c["http"], anmeldung)
            self.http.starten()
            self.meldungen.append("HTTP: %s" % self.http.adresse())
            if self.einrichtung is None and c["http"].get("benutzer"):
               self.meldungen.append(T.t("c_schnittstellen.http_benutzeranmeldung_an", "de") if anmeldung is not None else
                                     T.t("c_schnittstellen.http_benutzeranmeldung_eingeschaltet_aber_noch", "de"))
         except OSError as e:
            self.http = None
            self.meldungen.append(T.t("c_schnittstellen.http_kann_nicht_starten", "de") % e)
      if c["mqtt"]["an"] and not any(x.startswith("MQTT") for x in fehler):
         from . import mqttdienst
         self.mqtt = mqttdienst.Bruecke(self.zustand, c["mqtt"])
         self.mqtt.starten()
         self.meldungen.append(T.t("c_schnittstellen.mqtt_verbinde_mit", "de") % (c["mqtt"]["host"], c["mqtt"]["port"]))
      if c["agfeo_http"]["an"] and not any(x.startswith("AGFEO") for x in fehler):
         from . import agfeo
         self.agfeo = agfeo.HttpMelder(self.zustand, c["agfeo_http"])
         self.agfeo.starten()
         self.meldungen.append(T.t("c_schnittstellen.agfeo_http_meldungen_an", "de") % c["agfeo_http"]["anlage"])
      if c["meldungen"]["an"] and not any(x.startswith("Meldungen") for x in fehler):
         from . import meldungen
         self.zustellung = meldungen.Zustellung(self.zustand, c, self.mqtt, konto_obj)
         self.zustellung.starten()
         self.meldungen.append(T.t("c_schnittstellen.meldungen_zustellung_eingeschaltet", "de"))
      if c["fuehler"]["an"]:
         from . import fuehler
         self.fuehler = fuehler.Abfrage(c["fuehler"], self.mqtt)
         self.fuehler.starten()
         self.meldungen.append(T.t("c_schnittstellen.temperaturfuehler_abfrage_eingeschaltet", "de"))
      return self.meldungen

   def stoppen(self):
      """Stoppt alle laufenden Schnittstellen; Fehler beim Stoppen werden verschluckt.
         Stops all running interfaces; errors while stopping are swallowed."""
      for x in (self.zustellung, self.fuehler, self.http, self.mqtt, self.agfeo):
         if x is not None:
            try:
               x.stoppen()
            except Exception:
               pass
      self.http = self.mqtt = self.agfeo = self.zustellung = self.fuehler = None

   def zustand_text(self):
      """Kurzer Zustandstext aller Schnittstellen für die Statuszeile. / short state text of all interfaces."""
      z = []
      if self.http:
         z.append(T.t("c_schnittstellen.http_an", "de") % self.http.adresse())
      if self.mqtt:
         z.append(T.t("c_schnittstellen.mqtt_verbunden", "de") if self.mqtt.verbunden else
                  T.t("c_schnittstellen.mqtt_nicht_verbunden", "de") % (self.mqtt.fehler or T.t("app_konto.verbinde", "de")))
      if self.agfeo:
         z.append(T.t("c_schnittstellen.agfeo_an", "de"))
      return " · ".join(z) or T.t("c_schnittstellendialog.alle_schnittstellen_aus", "de")
