# -*- coding: utf-8 -*-
# Mac-App 0.8.0: externe Temperaturfühler – USB-TEMPer (hidapi, ungetestet), DS18B20 über 1-Wire (/sys/bus/w1, z. B.
# am Raspberry Pi) und Werte aus einem MQTT-Topic. Ab Werk AUS (Schnittstellen.toml [fuehler] an = false). Nur lesen:
# an TEMPer-Fühler geht ausschließlich der bekannte Lesebefehl. Über der Grenze kommt eine Meldung „warnung“
# (meldungen.melden), mit 2 K Rückschaltabstand. Fühler lassen sich einem Kanal zuordnen (Anzeige, API).
# Mac app 0.8.0: external temperature sensors – USB TEMPer (hidapi, untested), DS18B20 via 1-Wire, values from an
# MQTT topic. Off by default; read only; a warning notification above the limit (2 K hysteresis); channel mapping.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
import datetime
import glob
import json
import os
import threading

from . import texte as T

W1_PFAD = "/sys/bus/w1/devices"         # Tests setzen einen eigenen Ordner / tests use their own folder
TAKT_S = 30
RUECK_K = 2.0
# bekannte TEMPer-Kennungen (USB VID, PID) / known TEMPer ids
TEMPER_IDS = ((0x0C45, 0x7401), (0x0C45, 0x7402), (0x413D, 0x2107))
TEMPER_LESEN = bytes((0x00, 0x01, 0x80, 0x33, 0x01, 0x00, 0x00, 0x00, 0x00))   # Report-ID 0 + Lesebefehl / read

_LOCK = threading.Lock()
WERTE = {}            # id → dict(id, name, quelle, temperatur_c, zeit, kanal)
_AKTIV = []


def _jetzt():
   return datetime.datetime.now().replace(microsecond=0).isoformat()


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

   def starten(self):
      _AKTIV.append(self)
      if self.mqtt is not None:
         for t in [x.strip() for x in str(self.cfg.get("mqtt_topic") or "").split(",") if x.strip()]:
            self.mqtt.abo_dazu(t, lambda n, t=t: self.wert("mqtt:" + t, mqtt_deuten(n), "MQTT"))
      if self.cfg.get("temper") or self.cfg.get("ds18b20"):
         self._lauf.clear()
         self._faden = threading.Thread(target=self._schleife, name=T.kennung("Fühler"), daemon=True)
         self._faden.start()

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
      """Liest alle eingeschalteten lokalen Fühler einmal aus. / reads all enabled local sensors once."""
      if self.cfg.get("ds18b20"):
         for k, v in ds18b20_lesen().items():
            self.wert(k, v, "DS18B20")
      if self.cfg.get("temper"):
         for k, v in temper_lesen().items():
            self.wert(k, v, "TEMPer")

   def wert(self, sid, temp, quelle):
      """Neuen Meßwert ablegen und gegen die Grenze prüfen: Meldung einmal beim Überschreiten, erneut erst nach
         Abkühlen um RUECK_K (Rückschaltabstand).
         Store a new reading and check it against the limit: one warning when exceeded, again only after it has
         cooled down by RUECK_K (hysteresis)."""
      if temp is None:
         return
      zu = (self.cfg.get("zuordnung") or {}).get(sid, "")
      with _LOCK:
         alt = WERTE.get(sid) or {}
         WERTE[sid] = dict(id=sid, name=alt.get("name") or sid.split(":", 1)[-1], quelle=quelle,
                           temperatur_c=round(float(temp), 2), zeit=_jetzt(), kanal=zu)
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
   with _LOCK:
      return [dict(v) for v in WERTE.values()]


def fuer_kanal(gid, kanal):
   """Temperatur des dem Kanal zugeordneten Fühlers oder None. zuordnung: {fühler-id: "g1/k2"}.
   temperature of the sensor mapped to the channel or None."""
   ziel = "%s/k%d" % (gid, int(kanal))
   with _LOCK:
      for v in WERTE.values():
         if v.get("kanal") == ziel:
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
