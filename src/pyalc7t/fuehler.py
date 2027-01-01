# -*- coding: utf-8 -*-
# Mac-App 0.8.0: externe Temperaturfühler – USB-TEMPer (hidapi, ungetestet), DS18B20 über 1-Wire (/sys/bus/w1, z. B.
# am Raspberry Pi) und Werte aus einem MQTT-Topic. Ab Werk AUS (Schnittstellen.toml [fuehler] an = false). Nur lesen:
# an TEMPer-Fühler geht ausschließlich der bekannte Lesebefehl. Über der Grenze kommt eine Meldung „warnung“
# (meldungen.melden), mit 2 K Rückschaltabstand. Fühler lassen sich einem Kanal zuordnen (Anzeige, API).
# Mac app 0.8.0: external temperature sensors – USB TEMPer (hidapi, untested), DS18B20 via 1-Wire, values from an
# MQTT topic. Off by default; read only; a warning notification above the limit (2 K hysteresis); channel mapping.
#
# Mac-App 0.9.4 (Sicherheitsfehler): Ein Wert gilt als veraltet, wenn er älter als VERALTET_S (zwei Abfragetakte)
# bzw. bei MQTT älter als MQTT_VERALTET_S ist. Veraltete Fühler liefern keine Temperatur mehr (fuer_kanal → None,
# also keine Fühlerangabe in der Meßdatei), liste()/api_liste() kennzeichnen sie mit fehlt=True und
# temperatur_c=None (letzter Wert in zuletzt_c), und es kommt einmal eine Meldung „warnung“; bei Wiederkehr eine
# Entwarnung, ebenfalls als „warnung“ (gleiche Empfänger wie die Warnung; eine Art „info“ gibt es nicht).
# Gespeicherte MQTT-Werte (retain, vom Broker nach jedem Verbinden erneut geliefert) gelten nie als aktuell: sie
# setzen höchstens zuletzt_c bei einem noch unbekannten Fühler, heben „fehlt“ nicht auf und kommen nicht in die
# Meßdatei. Nur laufend gesendete Werte zählen.
# 0.9.4 (safety bug): a value is stale when older than VERALTET_S (two polling cycles) or, for MQTT, older than
# MQTT_VERALTET_S. Stale sensors no longer deliver a temperature (fuer_kanal → None, so nothing in the measurement
# file), liste()/api_liste() mark them with fehlt=True and temperatur_c=None (last value in zuletzt_c), and one
# "warnung" notification is sent; when the sensor comes back an all-clear, also as "warnung" (same recipients as
# the warning; there is no kind "info"). Stored MQTT values (retain, re-sent by the broker after every connect) never
# count as current: they at most set zuletzt_c for a sensor not known yet, do not lift "fehlt" and do not go into
# the measurement file. Only values sent live count.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import datetime
import glob
import json
import os
import threading
import time

from . import texte as T

W1_PFAD = "/sys/bus/w1/devices"         # Tests setzen einen eigenen Ordner / tests use their own folder
TAKT_S = 30
RUECK_K = 2.0
# Mac-App 0.9.4: Alter, ab dem ein Wert als veraltet gilt. Lokale Fühler (DS18B20, TEMPer) werden im Takt gelesen:
# zwei Takte heißt, ein einzelner verpaßter Lesevorgang (z. B. CRC-Fehler) löst noch nichts aus, ein zweiter schon.
# MQTT-Fühler senden nicht im Takt des Programms, sondern meist nur bei Änderung bzw. im eigenen Berichtstakt
# (zigbee2mqtt typisch 1–5 min) – zwei Takte (60 s) gäben dort ständig Fehlalarme. Daher eigene Grenze 5 min,
# in Schnittstellen.toml als [fuehler] mqtt_veraltet_s änderbar (sicherer: Fühler auf 60 s Bericht stellen und
# den Wert senken).
# 0.9.4: age from which a value is stale. Local sensors are read every cycle: two cycles means one missed reading
# (e.g. CRC error) triggers nothing, a second one does. MQTT sensors do not follow the program's cycle but usually
# report on change or on their own interval (zigbee2mqtt typically 1–5 min) – 60 s would raise constant false
# alarms there. Hence an own limit of 5 min, adjustable as [fuehler] mqtt_veraltet_s.
VERALTET_S = 2 * TAKT_S
MQTT_VERALTET_S = 300
# bekannte TEMPer-Kennungen (USB VID, PID) / known TEMPer ids
TEMPER_IDS = ((0x0C45, 0x7401), (0x0C45, 0x7402), (0x413D, 0x2107))
TEMPER_LESEN = bytes((0x00, 0x01, 0x80, 0x33, 0x01, 0x00, 0x00, 0x00, 0x00))   # Report-ID 0 + Lesebefehl / read

_LOCK = threading.Lock()
WERTE = {}            # id → dict(id, name, quelle, temperatur_c, zeit, kanal, _t, _max)
_AKTIV = []


def _jetzt():
   return datetime.datetime.now().replace(microsecond=0).isoformat()


def _uhr():
   """Mac-App 0.9.4: monotone Uhr für das Alter der Werte (unabhängig von Uhrumstellungen); Tests ersetzen sie.
   monotonic clock for the age of values (independent of clock changes); tests replace it."""
   return time.monotonic()


def _veraltet(v, jetzt=None):
   """Mac-App 0.9.4: Ist der Wert älter als seine Grenze? Einträge ohne Zeitstempel (_t) gelten als frisch.
   is the value older than its limit? Entries without a time stamp (_t) count as fresh."""
   if v.get("_gespeichert"):         # nur gespeicherter MQTT-Wert: nie aktuell / stored MQTT value only: never current
      return True
   t = v.get("_t")
   if t is None:
      return False
   return ((_uhr() if jetzt is None else jetzt) - t) > float(v.get("_max") or VERALTET_S)


def _aussen(v, jetzt=None):
   """Mac-App 0.9.4: Eintrag für Anzeige/API ohne interne Felder; veraltet → fehlt=True, temperatur_c=None,
   letzter Wert in zuletzt_c. / entry for display/API without internal fields; stale → fehlt=True, temperatur_c=None,
   last value in zuletzt_c."""
   x = {k: w for k, w in v.items() if not k.startswith("_")}
   x["zuletzt_c"] = v.get("temperatur_c")
   x["fehlt"] = _veraltet(v, jetzt)
   if x["fehlt"]:
      x["temperatur_c"] = None
   return x


# --------------------------------------------------------------------------- Quellen / sources
def ds18b20_lesen(pfad=None):
   """{id: °C} aller DS18B20 (Familie 28-) unter /sys/bus/w1/devices; CRC-Fehler werden übersprungen.
   all DS18B20 sensors; CRC errors are skipped."""
   erg = {}
   for d in sorted(glob.glob(os.path.join(pfad or W1_PFAD, "28-*"))):
      sid = "ds18b20:" + os.path.basename(d)
      try:
         t = os.path.join(d, "temperature")
         if os.path.isfile(t):
            with open(t) as f:
               erg[sid] = int(f.read().strip()) / 1000.0
            continue
         with open(os.path.join(d, "w1_slave")) as f:
            z = f.read().splitlines()
         if len(z) >= 2 and z[0].strip().endswith("YES") and "t=" in z[1]:
            erg[sid] = int(z[1].split("t=")[1]) / 1000.0
      except (OSError, ValueError, IndexError):
         continue
   # 85,0 °C ist der Einschaltwert ohne Messung / 85.0 °C is the power-on value without a measurement
   return {k: v for k, v in erg.items() if v != 85.0 and -55.0 <= v <= 125.0}


def temper_deuten(antwort):
   """°C aus der Antwort eines TEMPer (Bytes 2–3, vorzeichenbehaftet, 1/256 K) oder None.
   °C from a TEMPer response (bytes 2–3, signed, 1/256 K) or None."""
   if not antwort or len(antwort) < 4:
      return None
   roh = (antwort[2] << 8) | antwort[3]
   if roh >= 0x8000:
      roh -= 0x10000
   t = roh / 256.0
   return t if -40.0 <= t <= 125.0 else None


def temper_lesen():
   """{id: °C} der angeschlossenen TEMPer; leer ohne hidapi oder Gerät. UNGETESTET (kein Gerät vorhanden).
   connected TEMPer sensors; empty without hidapi or device. UNTESTED."""
   # Mac-App 0.8.9: hid über hidhilfe laden (Abfrage im Thread → SIGILL beim Beenden) / via hidhilfe (SIGILL at exit)
   from .hidhilfe import hid_laden
   hid = hid_laden()
   if hid is None:
      return {}
   erg = {}
   try:
      geraete = hid.enumerate()
   except Exception:
      return {}
   for g in geraete:
      if (g.get("vendor_id"), g.get("product_id")) not in TEMPER_IDS:
         continue
      # die meisten TEMPer haben zwei Schnittstellen; gemessen wird an der zweiten (interface 1)
      # most TEMPer have two interfaces; measurement is on the second one
      if g.get("interface_number", 1) not in (1, -1):
         continue
      try:
         h = hid.device()
         h.open_path(g["path"])
         try:
            h.write(TEMPER_LESEN)
            t = temper_deuten(h.read(8, 1000))
         finally:
            h.close()
      except Exception:
         continue
      if t is not None:
         erg["temper:%04x:%04x:%s" % (g["vendor_id"], g["product_id"], str(g.get("serial_number") or len(erg)))] = t
   return erg


def mqtt_deuten(nutzlast):
   """°C aus einer MQTT-Nutzlast: Zahl oder JSON mit temperature/temp/value/temperatur. / °C from an MQTT payload."""
   try:
      s = nutzlast.decode("utf-8") if isinstance(nutzlast, (bytes, bytearray)) else str(nutzlast)
      s = s.strip()
      try:
         return float(s.replace(",", "."))
      except ValueError:
         pass
      d = json.loads(s)
      for k in ("temperature", "temperatur", "temp", "value", T.kennung("Temperature")):
         if isinstance(d, dict) and k in d:
            return float(d[k])
   except (ValueError, TypeError, UnicodeDecodeError):
      return None
   return None


# --------------------------------------------------------------------------- Abfrage / polling
class Abfrage(object):
   """Fragt die eingeschalteten Quellen alle 30 s ab, übernimmt MQTT-Werte, meldet Grenzüberschreitungen.
   polls the enabled sources every 30 s, takes MQTT values, reports limit violations."""

   def __init__(self, cfg, mqtt=None):
      """Merkt Einstellungen und MQTT-Verbindung; gestartet wird erst mit starten().
         Stores settings and the MQTT connection; nothing runs before starten()."""
      self.cfg = dict(cfg)
      self.mqtt = mqtt
      self._lauf = threading.Event()
      self._faden = None
      self.ueber = set()                 # ids über der Grenze / ids above the limit
      self.fehlend = set()               # 0.9.4: ids als fehlend gemeldet / ids reported as missing

   def starten(self):
      _AKTIV.append(self)
      if self.mqtt is not None:
         for t in self._topics():
            # Mac-App 0.9.4: mit retain-Kennzeichen; gespeicherte Werte zählen nicht als aktuell
            # 0.9.4: with the retain flag; stored values do not count as current
            self.mqtt.abo_dazu(t, lambda n, r=False, t=t: self.wert("mqtt:" + t, mqtt_deuten(n), "MQTT",
                                                                    gespeichert=r), mit_retain=True)
      # Mac-App 0.9.4: der Faden läuft auch bei reiner MQTT-Einrichtung, damit verstummte Fühler gemeldet werden
      # 0.9.4: the thread also runs for an MQTT-only setup so that silent sensors are reported
      if self.cfg.get("temper") or self.cfg.get("ds18b20") or self._topics():
         self._lauf.clear()
         self._faden = threading.Thread(target=self._schleife, name=T.kennung("Fühler"), daemon=True)
         self._faden.start()

   def _topics(self):
      """Eingetragene MQTT-Topics (mit Komma getrennt). / configured MQTT topics (comma separated)."""
      return [x.strip() for x in str(self.cfg.get("mqtt_topic") or "").split(",") if x.strip()]

   def _mqtt_max(self):
      """Mac-App 0.9.4: Veraltet-Grenze für MQTT-Fühler in s (Einstellung mqtt_veraltet_s, sonst MQTT_VERALTET_S).
      stale limit for MQTT sensors in s (setting mqtt_veraltet_s, else MQTT_VERALTET_S)."""
      try:
         w = float(self.cfg.get("mqtt_veraltet_s") or MQTT_VERALTET_S)
      except (TypeError, ValueError):
         w = MQTT_VERALTET_S
      return max(w, float(VERALTET_S))

   def stoppen(self):
      """Beendet die Abfrageschleife (spätestens nach dem laufenden Warten). / stops the polling loop."""
      self._lauf.set()
      if self in _AKTIV:
         _AKTIV.remove(self)

   def _schleife(self):
      """Hintergrund-Faden: alle TAKT_S Sekunden einmal abfragen; wait() endet sofort bei stoppen().
         Background thread: poll every TAKT_S seconds; wait() returns at once on stoppen()."""
      while not self._lauf.is_set():
         self.einmal()
         self._lauf.wait(TAKT_S)

   def einmal(self):
      """Liest alle eingeschalteten lokalen Fühler einmal aus und prüft danach auf veraltete Werte.
         reads all enabled local sensors once, then checks for stale values."""
      if self.cfg.get("ds18b20"):
         for k, v in ds18b20_lesen().items():
            self.wert(k, v, "DS18B20")
      if self.cfg.get("temper"):
         for k, v in temper_lesen().items():
            self.wert(k, v, "TEMPer")
      self.pruefen()

   def pruefen(self):
      """Mac-App 0.9.4: Fühler, deren letzter Wert veraltet ist, einmal als fehlend melden („warnung“, mit
         zugeordnetem Kanal); erneut erst, nachdem der Fühler wieder Werte geliefert hat. Gemeldet werden alle
         bisher gesehenen Fühler, nicht nur zugeordnete: ein verschwundener Fühler ist immer ein Befund, und die
         Zuordnung kann (ohne Vorsilbe, Tippfehler) unbemerkt fehlen.
         Report sensors whose last value is stale once as missing ("warnung", with mapped channel); again only
         after the sensor has delivered values again. All sensors seen so far are reported, not only mapped ones:
         a vanished sensor is always a finding, and the mapping may be missing unnoticed."""
      jetzt = _uhr()
      neu = []
      with _LOCK:
         for sid, v in WERTE.items():
            # nur gespeicherte MQTT-Werte: Fühler seit Start nie laufend gesehen, nicht melden
            # stored MQTT values only: sensor never seen live since start, not reported
            if v.get("_gespeichert"):
               continue
            if sid not in self.fehlend and _veraltet(v, jetzt):
               self.fehlend.add(sid)
               neu.append(dict(v))
      for v in neu:
         self._melden("warnung", "c_fuehler.fehlt", v, zeit=str(v.get("zeit") or "").replace("T", " ")[:16])
      return [v["id"] for v in neu]

   def _melden(self, art, schluessel, v, **werte):
      """Mac-App 0.9.4: Meldung zu einem Fühler mit Kanalangabe, deutsch + englisch.
         notification about a sensor with channel, German + English."""
      from . import meldungen
      zu = v.get("kanal") or ""
      k = T.KText(schluessel, fuehler=str(v.get("id") or "").split(":", 1)[-1], wo=(" (%s)" % zu) if zu else "",
                  **werte)
      meldungen.melden(art, k, geraet=zu.split("/")[0] if zu else "", text_en=k.text("en"))

   def wert(self, sid, temp, quelle, gespeichert=False):
      """Neuen Meßwert ablegen und gegen die Grenze prüfen: Meldung einmal beim Überschreiten, erneut erst nach
         Abkühlen um RUECK_K (Rückschaltabstand). Mac-App 0.9.4: gespeichert=True (MQTT retain) legt den Wert nur
         bei einem noch unbekannten Fühler als zuletzt_c ab (fehlt=True, ohne Zeit); sonst bleibt alles, wie es ist.
         Store a new reading and check it against the limit: one warning when exceeded, again only after it has
         cooled down by RUECK_K (hysteresis). 0.9.4: gespeichert=True (MQTT retain) stores the value only for a
         sensor not known yet, as zuletzt_c (fehlt=True, without time); otherwise everything stays as it is."""
      if temp is None:
         return
      zu = (self.cfg.get("zuordnung") or {}).get(sid, "")
      if gespeichert:
         with _LOCK:
            if sid not in WERTE:
               WERTE[sid] = dict(id=sid, name=sid.split(":", 1)[-1], quelle=quelle, temperatur_c=round(float(temp), 2),
                                 zeit="", kanal=zu, _t=None, _gespeichert=True,
                                 _max=self._mqtt_max() if quelle == "MQTT" else VERALTET_S)
         return
      with _LOCK:
         alt = WERTE.get(sid) or {}
         WERTE[sid] = dict(id=sid, name=alt.get("name") or sid.split(":", 1)[-1], quelle=quelle,
                           temperatur_c=round(float(temp), 2), zeit=_jetzt(), kanal=zu, _t=_uhr(),
                           _max=self._mqtt_max() if quelle == "MQTT" else VERALTET_S)
         zurueck = dict(WERTE[sid]) if sid in self.fehlend else None
         self.fehlend.discard(sid)
      if zurueck:                       # 0.9.4: Fühler liefert wieder Werte / sensor delivers values again
         # „warnung“ wie die Warnung selbst: erreicht dieselben Empfänger; „info“ kennt meldungen.ARTEN nicht
         # "warnung" like the warning itself: reaches the same recipients; meldungen.ARTEN has no "info"
         self._melden("warnung", "c_fuehler.wieder", zurueck, temp=T.Zahl(float(temp), 1))
      try:
         grenze = float(self.cfg.get("grenze_c") or 0)
      except (TypeError, ValueError):
         grenze = 0
      if grenze <= 0:
         return
      if temp > grenze and sid not in self.ueber:
         self.ueber.add(sid)
         from . import meldungen
         wo = (" (%s)" % zu) if zu else ""
         meldungen.melden("warnung", T.t("c_fuehler.ueber_grenze", "de") % (
            sid.split(":", 1)[-1], wo, temp, grenze), geraet=zu.split("/")[0] if zu else "")
      elif temp < grenze - RUECK_K and sid in self.ueber:
         self.ueber.discard(sid)


def liste():
   """Alle bisher gesehenen Fühler (Mac-App 0.9.4: mit fehlt und zuletzt_c; veraltet → temperatur_c None).
   all sensors seen so far (0.9.4: with fehlt and zuletzt_c; stale → temperatur_c None)."""
   jetzt = _uhr()
   with _LOCK:
      return [_aussen(v, jetzt) for v in WERTE.values()]


def fuer_kanal(gid, kanal):
   """Temperatur des dem Kanal zugeordneten Fühlers oder None. zuordnung: {fühler-id: "g1/k2"}.
   Mac-App 0.9.4: veraltete Werte zählen nicht (None statt einer falschen Temperatur in der Meßdatei).
   temperature of the sensor mapped to the channel or None. 0.9.4: stale values do not count."""
   ziel = "%s/k%d" % (gid, int(kanal))
   jetzt = _uhr()
   with _LOCK:
      for v in WERTE.values():
         if v.get("kanal") == ziel and not _veraltet(v, jetzt):
            return v["temperatur_c"]
   return None


def api_liste():
   return dict(an=bool(_AKTIV), fuehler=liste(), takt_s=TAKT_S)


# --------------------------------------------------------------------------- Meßdatei / measurement file
# Mac-App 0.9.0: Fühlerwerte gehen in die Meßdatei, als Zusatz der bekannten Temperaturzeile:
#   „# Temperatur: <sek> Akku <°C|-> Trafo <°C|-> Kühlkörper <°C|-> Fühler <°C>“
# Ältere Leser (bis 0.8.10) ignorieren den Zusatz, weil ihr Muster am Zeilenanfang prüft.
# 0.9.0: sensor values go into the measurement file as an addition to the known temperature line; older readers
# (up to 0.8.10) ignore the addition because their pattern only checks the beginning of the line.
def temperaturzeile(sek, geraet=None, fuehler_c=None):
   """Temperaturzeile für die .amw oder None, wenn weder Gerät noch Fühler einen Wert haben.
   temperature line for the .amw or None if neither device nor sensor has a value."""
   geraet = geraet or {}
   if not any(v is not None for v in geraet.values()) and fuehler_c is None:
      return None
   f = lambda v: "-" if v is None else "%.1f" % float(v)
   z = "# Temperatur: %06d Akku %s Trafo %s Kühlkörper %s" % (int(sek), f(geraet.get("akku")), f(geraet.get("trafo")),
                                                             f(geraet.get("kuehler")))
   if fuehler_c is not None:
      z += T.kennung(" Fühler %s") % f(fuehler_c)    # Meßdatei-Format / measurement file format
   return z + "\n"
