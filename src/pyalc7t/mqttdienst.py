# -*- coding: utf-8 -*-
# Mac-App 0.4.0: MQTT-Anbindung – kleiner eigener MQTT-3.1.1-Client (QoS 0, ohne Fremdbibliothek), Topics für
# AGFEO SmartHome und IP-Symcon (nackte Zahlwerte), JSON je Kanal und Home-Assistant-Discovery.
# Mac app 0.4.0: MQTT – small own MQTT 3.1.1 client (QoS 0, no third-party library), topics for AGFEO SmartHome and
# IP-Symcon (bare numbers), JSON per channel and Home Assistant discovery.
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
#
# Topics (Präfix einstellbar, Vorgabe „akkuwerkzeug“; Kennungen nur a–z, 0–9, „_“):
#   <p>/status                         online/offline (Last Will, retained) – Verfügbarkeit der App bzw. des Dienstes
#   <p>/<g>/status                     online/offline je Gerät (retained)
#   <p>/<g>/k<n>/spannung|strom|kapazitaet|temperatur|dauer|restzeit|statuscode|status|laeuft|fertig|fehler|akku
#   <p>/<g>/k<n>/programm              Mac-App 0.9.4: herstellerneutraler Programmname („Kapazität messen“)
#   <p>/<g>/k<n>/programm_schluessel   Mac-App 0.9.4: stabiler Schlüssel („test“) – für Automationen statt Anzeigetext
#   <p>/<g>/k<n>/json                  alle Werte als JSON (für Home Assistant und JSON-Schlüssel)
#   <p>/alle/laeuft|fertig|fehler      Sammelmeldungen über alle Kanäle (1/0)
#   <p>/<g>/k<n>/set                   Befehl (nie retained; retained Befehle werden verworfen)
#   <p>/<g>/k<n>/meldung               Antwort auf den letzten Befehl (Text, nicht retained)
# Status-Topics sind retained, QoS 0. Zahlen mit Dezimalpunkt, ohne Einheit; Spannung/Strom in V/A oder (einheiten =
# "milli") in mV/mA; Kapazität in mAh.

import logging as _logging
_plog = _logging.getLogger(__name__)   # Mac-App 0.9.3.1: Programmprotokoll (protokoll.py) / program log
import json
import socket
import ssl
import struct
import threading
import time

from . import texte as T, zustand as Z
from .alccore import MAC_VERSION, APP_NAME

FELDER = ("spannung", "strom", "kapazitaet", "temperatur", "dauer", "restzeit", "statuscode", "status", "laeuft",
          "fertig", "fehler", "akku", "programm", "programm_schluessel")   # Mac-App 0.9.4: Programm / program


# ------------------------------------------------------------------------------ MQTT-Paketebene / packet level
def _laenge(n):
   """MQTT-„Remaining Length“: je Byte 7 Bit, oberstes Bit = es folgt noch ein Byte.
   MQTT remaining length: 7 bits per byte, top bit set if another byte follows."""
   aus = bytearray()
   while True:
      b = n % 128
      n //= 128
      aus.append(b | (0x80 if n else 0))
      if not n:
         return bytes(aus)


def _str(s):
   b = s.encode("utf-8") if isinstance(s, str) else bytes(s)
   return struct.pack("!H", len(b)) + b


def paket(typ, flags, rumpf):
   return bytes([(typ << 4) | flags]) + _laenge(len(rumpf)) + rumpf


def connect_paket(client_id, benutzer="", passwort="", will=None, keepalive=60):
   """Baut das CONNECT-Paket (Protokollstufe 4 = 3.1.1) mit Last Will und Anmeldung.
   builds the CONNECT packet (protocol level 4 = 3.1.1) with last will and login."""
   # DE: Reihenfolge der Nutzlast ist vorgeschrieben: Kennung, Will-Topic, Will-Text, Benutzer, Paßwort.
   # EN: payload order is mandatory: client id, will topic, will message, user name, password.
   flags = 0x02                                     # clean session
   nutz = _str(client_id)
   if will:
      topic, nachricht, retain = will
      flags |= 0x04 | (0x20 if retain else 0)
      nutz += _str(topic) + _str(nachricht)
   if benutzer:
      flags |= 0x80
      nutz += _str(benutzer)
      if passwort:
         flags |= 0x40
         nutz += _str(passwort)
   return paket(1, 0, _str("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive) + nutz)


def publish_paket(topic, nachricht, retain=False):
   n = nachricht.encode("utf-8") if isinstance(nachricht, str) else bytes(nachricht)
   return paket(3, 0x01 if retain else 0, _str(topic) + n)


def subscribe_paket(paket_id, topic):
   return paket(8, 0x02, struct.pack("!H", paket_id) + _str(topic) + b"\x00")


def lese_paket(sock):
   """(typ, flags, rumpf) oder None bei Verbindungsende. / packet or None on close."""
   kopf = sock.recv(1)
   if not kopf:
      return None
   # Mac-App 0.9.2: Ist das erste Byte da, den Rest des Pakets mit längerer Frist (10 s) zu Ende lesen. Bisher galt
   # der kurze Schleifen-Timeout (1 s) auch mitten im Paket: das angefangene Paket ging verloren und der Datenstrom
   # war danach verschoben. Reißt es auch nach 10 s ab, Verbindungsfehler (→ neu verbinden) statt still weiter.
   # Mac app 0.9.2: once the first byte is there, finish the packet with a longer deadline (10 s). So far the short
   # loop timeout (1 s) also applied mid-packet: the started packet was lost and the stream was out of step
   # afterwards. If it still breaks off after 10 s: connection error (→ reconnect) instead of silently going on.
   alt = sock.gettimeout() if hasattr(sock, "gettimeout") else None
   if alt is not None and alt < 10:
      sock.settimeout(10)
   try:
      mult, n = 1, 0
      while True:
         b = sock.recv(1)
         if not b:
            return None
         n += (b[0] & 0x7F) * mult
         if not b[0] & 0x80:
            break
         mult *= 128
      rumpf = b""
      while len(rumpf) < n:
         t = sock.recv(n - len(rumpf))
         if not t:
            return None
         rumpf += t
   except socket.timeout:
      raise OSError(T.t("c_mqttdienst.zeitueberschreitung_mitten_im_mqtt_paket", "de"))
   finally:
      if alt is not None and alt < 10:
         try:
            sock.settimeout(alt)
         except OSError:
            pass
   return kopf[0] >> 4, kopf[0] & 0x0F, rumpf


def publish_zerlegen(flags, rumpf):
   """Zerlegt ein ankommendes PUBLISH in (topic, nutzlast, retain, qos, paket_id); die Paketkennung gibt es nur
   bei QoS > 0. / parses an incoming PUBLISH; the packet id is only present for QoS > 0."""
   lt = struct.unpack("!H", rumpf[:2])[0]
   topic = rumpf[2:2 + lt].decode("utf-8", "replace")
   pos = 2 + lt
   qos = (flags >> 1) & 3
   pid = None
   if qos:
      pid = struct.unpack("!H", rumpf[pos:pos + 2])[0]
      pos += 2
   return topic, rumpf[pos:], bool(flags & 1), qos, pid


class Client(object):
   """Minimaler MQTT-3.1.1-Client mit eigenem Lesefaden und automatischem Neuverbinden.
   minimal MQTT 3.1.1 client with its own reader thread and automatic reconnect."""

   def __init__(self, host, port=1883, client_id="akkuwerkzeug", benutzer="", passwort="", tls=False, will=None,
                keepalive=60, beim_verbinden=None, bei_nachricht=None):
      """Merkt nur die Einstellungen; verbunden wird erst mit starten(). / only stores settings; starten() connects."""
      self.host, self.port, self.client_id = host, int(port), client_id
      self.benutzer, self.passwort, self.tls, self.will, self.keepalive = benutzer, passwort, tls, will, keepalive
      self.beim_verbinden = beim_verbinden
      self.bei_nachricht = bei_nachricht
      self.sock = None
      self.verbunden = False
      self.fehler = ""
      self._lauf = False
      self._lock = threading.Lock()
      self._pid = 1

   def starten(self):
      self._lauf = True
      threading.Thread(target=self._schleife, name="MQTT", daemon=True).start()

   def stoppen(self, letzte=None):
      """Trennt sauber; letzte ist eine Liste (topic, nachricht, retain), die vor dem Trennen noch gesendet wird.
      disconnects cleanly; letzte is a list of messages that are sent before closing."""
      self._lauf = False
      if self.sock and self.verbunden:
         try:
            for t, n, r in letzte or []:
               self.senden(t, n, r)
            with self._lock:
               self.sock.sendall(paket(14, 0, b""))      # DISCONNECT (Last Will entfällt / no will)
         except OSError:
            pass
      self._schliessen()

   def _schliessen(self):
      """Schließt den Socket ohne Fehlermeldung. / closes the socket without raising."""
      self.verbunden = False
      if self.sock:
         try:
            self.sock.close()
         except OSError:
            pass
      self.sock = None

   def senden(self, topic, nachricht, retain=False):
      """Sendet ein PUBLISH (QoS 0); False, wenn nicht verbunden oder Fehler (dann wird getrennt).
      sends a PUBLISH (QoS 0); False if not connected or on error (the connection is then closed)."""
      if not self.verbunden or not self.sock:
         return False
      try:
         with self._lock:
            self.sock.sendall(publish_paket(topic, nachricht, retain))
         return True
      except OSError as e:
         self.fehler = str(e)
         self._schliessen()
         return False

   def abonnieren(self, topic):
      """SUBSCRIBE mit fortlaufender Paketkennung 1…65535 (nie 0). / SUBSCRIBE with a running packet id (never 0)."""
      with self._lock:
         self._pid = self._pid % 65535 + 1
         self.sock.sendall(subscribe_paket(self._pid, topic))

   def _verbinden(self):
      """Baut TCP (optional TLS) auf, sendet CONNECT und prüft das CONNACK; wirft OSError bei Ablehnung.
      opens TCP (optionally TLS), sends CONNECT and checks the CONNACK; raises OSError if refused."""
      s = socket.create_connection((self.host, self.port), timeout=10)
      if self.tls:
         kontext = ssl.create_default_context()
         s = kontext.wrap_socket(s, server_hostname=self.host)
      s.sendall(connect_paket(self.client_id, self.benutzer, self.passwort, self.will, self.keepalive))
      s.settimeout(10)
      p = lese_paket(s)
      if not p or p[0] != 2 or len(p[2]) < 2 or p[2][1] != 0:
         code = p[2][1] if p and len(p[2]) > 1 else -1
         s.close()
         raise OSError(T.t("c_mqttdienst.broker_lehnt_ab_connack", "de") % {
            1: T.t("piupd.protokoll", "de"), 2: "Client-Kennung", 3: T.t("c_mqttdienst.server_nicht_verfuegbar", "de"),
            4: T.t("c_mqttdienst.benutzer_passwort", "de"), 5: T.t("c_mqttdienst.nicht_berechtigt", "de")}.get(code, code))
      # DE: Kurzer Lese-Timeout, damit die Schleife Keepalive und Stoppen regelmäßig prüfen kann.
      # EN: short read timeout so the loop can check keepalive and stop requests regularly.
      s.settimeout(1.0)
      self.sock = s
      self.verbunden = True
      self.fehler = ""

   def _schleife(self):
      """Lesefaden: verbinden, Pakete lesen, PUBACK/PINGREQ senden; bei Fehler neu verbinden mit
      wachsender Wartezeit 2 … 60 s. / reader thread: connect, read, ack and ping; on error reconnect with a
      growing delay of 2 … 60 s."""
      warten = 2
      while self._lauf:
         try:
            self._verbinden()
            warten = 2
            if self.beim_verbinden:
               self.beim_verbinden()
            letzte = time.monotonic()
            while self._lauf and self.verbunden:
               try:
                  p = lese_paket(self.sock)
               except socket.timeout:
                  p = False
               if p is None:
                  raise OSError(T.t("c_mqttdienst.verbindung_vom_broker_getrennt", "de"))
               if p:
                  typ, flags, rumpf = p
                  if typ == 3:
                     topic, nutz, retain, qos, pid = publish_zerlegen(flags, rumpf)
                     if qos == 1 and pid is not None:
                        with self._lock:
                           self.sock.sendall(paket(4, 0, struct.pack("!H", pid)))
                     if self.bei_nachricht:
                        try:
                           self.bei_nachricht(topic, nutz, retain)
                        except Exception:
                           pass
               if time.monotonic() - letzte > self.keepalive / 2:
                  with self._lock:
                     self.sock.sendall(paket(12, 0, b""))   # PINGREQ
                  letzte = time.monotonic()
         except (OSError, ssl.SSLError) as e:
            self.fehler = str(e) or e.__class__.__name__
         self._schliessen()
         for _ in range(int(warten * 10)):
            if not self._lauf:
               return
            time.sleep(0.1)
         warten = min(60, warten * 2)


# ------------------------------------------------------------------------------ Befehle / commands
def befehl_deuten(nutzlast, json_schluessel="value"):
   """"start" | "stopp" | None aus 1/0, ON/OFF, START/STOP, true/false oder AGFEO-JSON {"value": …}.
   tolerant command parsing incl. AGFEO JSON."""
   try:
      t = nutzlast.decode("utf-8", "replace").strip() if isinstance(nutzlast, (bytes, bytearray)) else str(nutzlast).strip()
   except AttributeError:
      return None
   if t.startswith("{"):
      try:
         d = json.loads(t)
      except ValueError:
         return None
      w = None
      for k in (json_schluessel or "value", "value", "state", "wert"):
         if isinstance(d, dict) and k in d:
            w = d[k]
            break
      if w is None:
         return None
      t = str(w).strip()
   t = t.lower()
   if t in ("1", "on", "ein", "an", "start", "true", "yes"):
      return "start"
   if t in ("0", "off", "aus", "stop", "stopp", "false", "no"):
      return "stopp"
   return None


# ------------------------------------------------------------------------------ Brücke Zustand ↔ MQTT
def _zahl(x, n):
   """Zahl mit n Nachkommastellen ohne nachlaufende Nullen, nie „-0“. / number with n decimals, no trailing zeros."""
   if x is None:
      return ""
   s = ("%.*f" % (n, x)).rstrip("0").rstrip(".") if n else str(int(round(x)))
   return s if s not in ("", "-0") else "0"


def kanal_werte(k, milli=False):
   """Liefert je Topic-Feld den Nutzlast-Text eines Kanals. / returns the payload text of a channel per topic field."""
   return {
      "spannung": _zahl(k["spannung_v"] * 1000.0, 0) if milli else _zahl(k["spannung_v"], 4),
      "strom": _zahl(k["strom_a"] * 1000.0, 0) if milli else _zahl(k["strom_a"], 4),
      "kapazitaet": _zahl(k["kapazitaet_mah"], 0),
      "temperatur": _zahl(k["temperatur_c"], 1),
      "dauer": str(int(k["dauer_s"] or 0)),
      "restzeit": "" if k["restzeit_s"] is None else str(int(k["restzeit_s"])),
      "statuscode": str(k["statuscode"]),
      "status": k["status"],
      "laeuft": "1" if k["laeuft"] else "0",
      "fertig": "1" if k["fertig"] else "0",
      "fehler": "1" if k["fehler"] else "0",
      "akku": k.get("akku", ""),
   }


def programm_felder(g, k):
   """Mac-App 0.9.4: Programmfelder eines Kanals für MQTT – „programm“ ist der herstellerneutrale Name (Deutsch, wie
   die übrigen MQTT-Texte), dazu programm_schluessel (stabil, für Automationen), programm_neutral, programm_geraet,
   programm_anzeige, programm_beschreibung, programm_endwert. Die HTTP-Schnittstelle /api/v1 bleibt unberührt (dort
   behält „programm“ den bisherigen Wert). Unbekanntes Programm: Wert wie bisher, Schlüssel leer.
   0.9.4: program fields of a channel for MQTT – "programm" is the manufacturer-neutral name (German, like the other
   MQTT texts), plus programm_schluessel (stable, for automations) and the other program fields. The HTTP interface
   /api/v1 is not touched (there "programm" keeps its previous value). Unknown program: value as before, key empty."""
   from . import programmnamen as _PN
   alt = k.get("programm") or ""
   s = _PN.schluessel(alt) if alt else None
   if not s:
      return dict(programm=alt, programm_schluessel="")
   f = _PN.api_felder(g.get("treiber"), s, "de")
   f["programm"] = f.get("programm_neutral") or alt
   return f


def topics_aus_bild(bild, praefix, milli=False):
   """Liefert {topic: nutzlast} aller Status-Topics (retained) samt Sammelmeldungen.
   returns all status topics including the summary topics."""
   t = {}
   alle = {"laeuft": False, "fertig": False, "fehler": False}
   for g in bild["geraete"]:
      gid = Z.kennung_teil(g["id"])
      t["%s/%s/status" % (praefix, gid)] = "online" if g["verbunden"] else "offline"
      for k in g["kanaele"]:
         basis = "%s/%s/k%d" % (praefix, gid, k["nr"])
         pf = programm_felder(g, k)                     # Mac-App 0.9.4 / 0.9.4
         for f, w in kanal_werte(k, milli).items():
            t["%s/%s" % (basis, f)] = w
         t[basis + "/programm"] = pf["programm"]
         t[basis + "/programm_schluessel"] = pf["programm_schluessel"]
         t[basis + "/json"] = json.dumps(dict(k, einheiten="mV/mA" if milli else "V/A", **pf), ensure_ascii=False)
         for f in alle:
            alle[f] = alle[f] or bool(k[f])
   for f, w in alle.items():
      t["%s/alle/%s" % (praefix, f)] = "1" if w else "0"
   return t


def ha_discovery(bild, praefix, ha_praefix="homeassistant", steuern=False, milli=False):
   """{topic: config-JSON} für Home Assistant (retained); leere Nutzlast entfernt eine Entität.
   Home Assistant discovery configs; empty payload removes an entity."""
   erg = {}
   einheit_u, einheit_i = ("mV", "mA") if milli else ("V", "A")
   sensoren = [("spannung", T.t("detail.spannung", "de"), "voltage", einheit_u, "measurement"),
               ("strom", T.t("detail.strom", "de"), "current", einheit_i, "measurement"),
               ("kapazitaet", T.t("c_mqttdienst.kapazitaet", "de"), None, "mAh", "measurement"),
               ("temperatur", T.t("c_mqttdienst.temperatur", "de"), "temperature", "°C", "measurement"),
               ("restzeit", T.t("c_mqttdienst.restzeit", "de"), "duration", "s", None),
               ("dauer", T.t("w_ausw.dauer", "de"), "duration", "s", None),
               ("statuscode", T.t("c_mqttdienst.statuscode", "de"), None, None, None),
               ("status", T.t("c_mqttdienst.status", "de"), None, None, None),
               # Mac-App 0.9.4: herstellerneutraler Programmname / 0.9.4: manufacturer-neutral program name
               ("programm", T.t("c_kachel.programm", "de"), None, None, None)]
   binaer = [("laeuft", T.t("einfach.ampel_laeuft", "de"), "running"), ("fertig", T.t("w_einr.r_fertig", "de"), None),
             ("fehler", T.t("zustand.s6", "de"), "problem")]
   for g in bild["geraete"]:
      gid = Z.kennung_teil(g["id"])
      # Mac-App 0.9.2: eigener Name (kurz) und Hersteller aus der Treiberdatei, sonst wie bisher
      # Mac app 0.9.2: own name (short) and manufacturer from the driver file, otherwise as before
      geraet = {"identifiers": ["akkuwerkzeug_%s" % gid], "name": g.get("anzeige") or g["name"] or g["modell"],
                "model": g["modell"], "suggested_area": g.get("ort") or None,
                "manufacturer": g.get("hersteller") or ("ELV" if g["treiber"].startswith(("alc", "alm")) else ""),
                "sw_version": MAC_VERSION,
                "via_device": None}
      geraet = {k: v for k, v in geraet.items() if v}
      verf = [{"topic": "%s/status" % praefix}, {"topic": "%s/%s/status" % (praefix, gid)}]
      for k in g["kanaele"]:
         basis = "%s/%s/k%d" % (praefix, gid, k["nr"])
         for f, name, klasse, einheit, art in sensoren:
            uid = "akkuwerkzeug_%s_k%d_%s" % (gid, k["nr"], f)
            c = {"name": T.t("c_mqttdienst.kanal", "de") % (k["nr"], name), "unique_id": uid, "object_id": uid,
                 "state_topic": "%s/%s" % (basis, f),
                 "availability": verf, "availability_mode": "all", "device": geraet}
            if klasse:
               c["device_class"] = klasse
            if einheit:
               c["unit_of_measurement"] = einheit
            if art:
               c["state_class"] = art
            erg["%s/sensor/%s/config" % (ha_praefix, uid)] = json.dumps(c, ensure_ascii=False)
         for f, name, klasse in binaer:
            uid = "akkuwerkzeug_%s_k%d_%s" % (gid, k["nr"], f)
            c = {"name": T.t("c_mqttdienst.kanal", "de") % (k["nr"], name), "unique_id": uid, "object_id": uid,
                 "state_topic": "%s/%s" % (basis, f),
                 "payload_on": "1", "payload_off": "0", "availability": verf, "availability_mode": "all", "device": geraet}
            if klasse:
               c["device_class"] = klasse
            erg["%s/binary_sensor/%s/config" % (ha_praefix, uid)] = json.dumps(c, ensure_ascii=False)
         uid = T.kennung("akkuwerkzeug_%s_k%d_schalter") % (gid, k["nr"])   # unique_id
         if steuern and g.get("schreiben_freigegeben"):
            c = {"name": T.t("c_mqttdienst.kanal_start_stopp", "de") % k["nr"], "unique_id": uid, "object_id": uid,
                 "command_topic": basis + "/set", "state_topic": basis + "/laeuft", "payload_on": "1", "payload_off": "0",
                 "state_on": "1", "state_off": "0", "retain": False, "availability": verf, "availability_mode": "all",
                 "device": geraet}
            erg["%s/switch/%s/config" % (ha_praefix, uid)] = json.dumps(c, ensure_ascii=False)
         else:
            erg["%s/switch/%s/config" % (ha_praefix, uid)] = ""
   return erg


class Bruecke(object):
   """Verbindet ein Zustand-Objekt mit einem MQTT-Broker. / connects a Zustand object to an MQTT broker."""

   def __init__(self, zustand, cfg):
      """Legt den Client mit Last Will „offline“ an. / creates the client with last will "offline"."""
      self.zustand = zustand
      self.cfg = dict(cfg)
      self.praefix = Z.kennung_teil(cfg.get("praefix") or "akkuwerkzeug")
      self.milli = cfg.get("einheiten") == "milli"
      self._gesendet = {}
      self._disc_gesendet = {}
      self.verworfen = 0
      # Mac-App 0.8.0: weitere Abos (z. B. Temperaturfühler) als (topic, fn, mit_retain) / extra subscriptions
      self.zusatz_abos = []
      cid = cfg.get("client_id") or "akkuwerkzeug_%s" % __import__("secrets").token_hex(3)
      self.client = Client(cfg["host"], cfg.get("port", 1883), cid, cfg.get("benutzer", ""), cfg.get("passwort", ""),
                           bool(cfg.get("tls")), will=("%s/status" % self.praefix, "offline", True),
                           beim_verbinden=self._verbunden, bei_nachricht=self._nachricht)

   @property
   def verbunden(self):
      return self.client.verbunden

   @property
   def fehler(self):
      return self.client.fehler

   def starten(self):
      self.zustand.beobachter.append(self._aktualisiert)
      self.client.starten()

   def stoppen(self):
      """Meldet App und Geräte als offline und trennt. / reports app and devices offline and disconnects."""
      try:
         self.zustand.beobachter.remove(self._aktualisiert)
      except ValueError:
         pass
      letzte = [("%s/status" % self.praefix, "offline", True)]
      letzte += [(t, "offline", True) for t in self._gesendet if t.endswith("/status") and t.count("/") == 2]
      self.client.stoppen(letzte)

   def _verbunden(self):
      """Nach jedem (Neu-)Verbinden: online melden, Abos erneuern und alles neu senden.
      after each (re)connect: report online, renew subscriptions and resend everything."""
      self._gesendet = {}
      self._disc_gesendet = {}
      self.client.senden("%s/status" % self.praefix, "online", True)
      self.client.abonnieren("%s/+/+/set" % self.praefix)
      for t, _fn, _r in list(self.zusatz_abos):
         try:
            self.client.abonnieren(t)
         except OSError:
            pass
      self._aktualisiert(self.zustand.bild())

   def abo_dazu(self, topic, fn, mit_retain=False):
      """Mac-App 0.8.0: zusätzliches Abo; fn bekommt die Nutzlast als Bytes. Mac-App 0.9.4: mit mit_retain=True
      bekommt fn zusätzlich das retain-Kennzeichen (fn(nutzlast, retain)); ohne bleibt es bei fn(nutzlast).
      extra subscription; fn gets the payload as bytes. 0.9.4: with mit_retain=True fn also gets the retain flag
      (fn(nutzlast, retain)); without it stays fn(nutzlast)."""
      self.zusatz_abos.append((topic, fn, bool(mit_retain)))
      if self.client.verbunden:
         try:
            self.client.abonnieren(topic)
         except OSError:
            pass

   def _aktualisiert(self, bild):
      """Beobachter: sendet nur geänderte Topics (retained), dazu die HA-Discovery.
      observer: sends only changed topics (retained), plus the HA discovery."""
      if not self.client.verbunden:
         return
      for t, w in topics_aus_bild(bild, self.praefix, self.milli).items():
         if self._gesendet.get(t) != w:
            if self.client.senden(t, w, True):
               self._gesendet[t] = w
      if self.cfg.get("ha_discovery", True):
         for t, w in ha_discovery(bild, self.praefix, self.cfg.get("ha_praefix") or "homeassistant",
                                  bool(self.cfg.get("steuern")), self.milli).items():
            if self._disc_gesendet.get(t) != w:
               if w or t in self._disc_gesendet:        # leere Konfiguration nur zum Entfernen / empty only to remove
                  self.client.senden(t, w, True)
               self._disc_gesendet[t] = w

   def _nachricht(self, topic, nutzlast, retain):
      """Ankommende Nachricht: Zusatz-Abo oder Start/Stopp-Befehl für einen Kanal (nur mit Freigabe).
      incoming message: extra subscription or start/stop command for a channel (only if allowed)."""
      for t, fn, mit_retain in list(self.zusatz_abos):
         if t == topic:
            try:
               # Mac-App 0.9.4: retain weiterreichen, wenn gewünscht (gespeicherter Altwert ≠ aktueller Wert)
               # 0.9.4: pass on retain if wanted (stored old value ≠ current value)
               if mit_retain:
                  fn(nutzlast, bool(retain))
               else:
                  fn(nutzlast)
            except Exception:
               pass
            return
      teile = topic.split("/")
      if len(teile) != 4 or teile[0] != self.praefix or teile[3] != "set" or not teile[2].startswith("k"):
         return
      if retain:
         # gespeicherte (retained) Befehle nie ausführen / never execute retained commands
         self.verworfen += 1
         return
      gid, kn = teile[1], teile[2]
      basis = "%s/%s/%s" % (self.praefix, gid, kn)
      aktion = befehl_deuten(nutzlast, self.cfg.get("json_schluessel") or "value")
      if aktion is None:
         self.client.senden(basis + "/meldung", T.t("c_mqttdienst.befehl_nicht_verstanden", "de"))
         return
      try:
         nr = int(kn[1:])
      except ValueError:
         return
      ok, text = self.zustand.ausfuehren(gid, nr, aktion, erlaubt=bool(self.cfg.get("steuern")))
      self.client.senden(basis + "/meldung", ("OK: " if ok else T.t("c_mqttdienst.abgelehnt", "de")) + text)
      # Zustand sofort zurückmelden (AGFEO „Status Rückmeldung“) / report the state at once
      g = self.zustand.geraet(gid)
      k = next((x for x in (g or {}).get("kanaele", []) if x["nr"] == nr), None)
      laeuft = (aktion == "start") if ok else bool(k and k["laeuft"])
      self.client.senden(basis + "/laeuft", "1" if laeuft else "0", True)
      self._gesendet[basis + "/laeuft"] = "1" if laeuft else "0"


# ------------------------------------------------------------------------------ AGFEO-Einrichtungshilfe
# Feldwerte der AGFEO-Weboberfläche (dort deutsch auszuwählen) / AGFEO web interface field values (German there)
_EINGANG = T.kennung("Eingang")


def agfeo_tabelle(bild, praefix="akkuwerkzeug", broker="localhost", milli=False, steuern=False, sprache_="de"):
   """Zeilen für die AGFEO-Weboberfläche: dict(name, richtung, adresse, dpt, format, json_key, on, off, status_adresse).
   Mac-App 0.9.3.1 (erster Windows-Test): sprache_ für die Namen (Vorgabe Deutsch wie bisher); „richtung“ bleibt das
   Wort der AGFEO-Oberfläche.
   rows for the AGFEO web interface. 0.9.3.1: sprache_ for the names (default German as before); "richtung" stays
   the word of the AGFEO interface."""
   p = Z.kennung_teil(praefix)
   z = []
   z.append(dict(name=T.t("c_mqttdienst.akku_werkzeug_verbindung", sprache_), richtung=T.kennung("Eingang (Status Verbindung)"),
                 adresse="%s/%s/status" % (broker, p),
                 dpt="1.001", format="native", json_key="", on="online", off="offline", status_adresse=""))
   for f, n in (("fertig", T.t("c_mqttdienst.akku_fertig_alle_kanaele", sprache_)),
                ("fehler", T.t("c_mqttdienst.fehler_alle_kanaele", sprache_)),
                ("laeuft", T.t("c_mqttdienst.ladung_laeuft_alle_kanaele", sprache_))):
      z.append(dict(name=n, richtung=_EINGANG, adresse="%s/%s/alle/%s" % (broker, p, f), dpt="1.001", format="native",
                    json_key="", on="1", off="0", status_adresse=""))
   for g in bild["geraete"]:
      gid = Z.kennung_teil(g["id"])
      for k in g["kanaele"]:
         b = "%s/%s/%s/k%d" % (broker, p, gid, k["nr"])
         # Mac-App 0.9.2: eigener Name (kurz) und Kanalname / own name (short) and channel name
         nm = "%s K%d%s" % (g.get("anzeige") or g["name"] or g["modell"], k["nr"],
                            (" " + k["kanalname"]) if k.get("kanalname") else "")
         z.append(dict(name=nm + T.t("c_mqttdienst.spannung", sprache_), richtung=_EINGANG,
                       adresse=b + "/spannung", dpt="9.020" if milli else "14.027",
                       format="native", json_key="", on="", off="", status_adresse=""))
         z.append(dict(name=nm + T.t("c_mqttdienst.strom", sprache_), richtung=_EINGANG,
                       adresse=b + "/strom", dpt="9.021" if milli else "14.019",
                       format="native", json_key="", on="", off="", status_adresse=""))
         z.append(dict(name=nm + T.t("c_mqttdienst.kapazitaet_mah", sprache_), richtung=_EINGANG,
                       adresse=b + "/kapazitaet", dpt="12.001",
                       format="native", json_key="", on="", off="", status_adresse=""))
         z.append(dict(name=nm + T.t("c_mqttdienst.statuscode_2", sprache_), richtung=_EINGANG,
                       adresse=b + "/statuscode", dpt="5.010",
                       format="native", json_key="", on="", off="", status_adresse=""))
         z.append(dict(name=nm + T.t("c_mqttdienst.temperatur_2", sprache_), richtung=_EINGANG,
                       adresse=b + "/temperatur", dpt="9.001",
                       format="native", json_key="", on="", off="", status_adresse=""))
         z.append(dict(name=nm + T.t("c_mqttdienst.spannung_json", sprache_), richtung=_EINGANG,
                       adresse=b + "/json", dpt="9.020" if milli else "14.027",
                       format="JSON", json_key="spannung_v", on="", off="", status_adresse=""))
         for f in ("fertig", "fehler", "laeuft"):
            z.append(dict(name="%s %s" % (nm, f), richtung=_EINGANG, adresse="%s/%s" % (b, f), dpt="1.001", format="native",
                          json_key="", on="1", off="0", status_adresse=""))
         if steuern and g.get("schreiben_freigegeben"):
            z.append(dict(name=nm + " Start/Stopp", richtung=T.kennung("Ausgang"), adresse=b + "/set", dpt="1.001", format="native",
                          json_key="value", on="1", off="0", status_adresse=b + "/laeuft"))
   return z


def agfeo_text(zeilen, praefix="akkuwerkzeug", sprache_="de"):
   """Liefert die Tabelle als Tabulator-getrennten Text zum Kopieren; Mac-App 0.9.3.1: Kopf und Hinweise in sprache_.
   returns the table as tab-separated text; 0.9.3.1: header and notes in sprache_."""
   kopf = [T.t("web.name", sprache_), T.t("c_mqttdienst.richtung", sprache_), T.t("zugang.sp_adresse", sprache_),
           T.t("c_mqttdienst.datenpunkttyp", sprache_), T.t("c_mqttdienst.format", sprache_), T.t("c_mqttdienst.json_schluessel", sprache_),
           "On-Value", "Off-Value", "Status-Adresse"]
   z = [T.t("c_mqttdienst.abo_topic_des_mqtt_clients", sprache_) % Z.kennung_teil(praefix), "\t".join(kopf)]
   for r in zeilen:
      z.append("\t".join([r["name"], r["richtung"], r["adresse"], r["dpt"], r["format"], r["json_key"], r["on"], r["off"],
                          r["status_adresse"]]))
   z.append("")
   z.append(T.t("c_mqttdienst.hinweis_ohne_zusatzlizenz_sind_in", sprache_))
   return "\n".join(z)
