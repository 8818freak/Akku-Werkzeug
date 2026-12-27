# -*- coding: utf-8 -*-
# Mac-App 0.4.0: AGFEO-HTTP-Eingang als Rückfallweg (Anlagen mit Firmware 1.15 bis 3.0 ohne MQTT). Nur Binärmeldungen:
# „fertig“, „Fehler“ und wahlweise „läuft“ über alle Kanäle als HTTP-Sensor. Nur nach ausdrücklicher Einstellung;
# angesprochen wird ausschließlich die eingetragene Anlage.
# Mac app 0.4.0: AGFEO HTTP input as fallback; binary messages only; only the entered PBX is contacted.
#
#   GET http://[benutzer:paßwort@]<anlage>/api/httpreq.php/v01?address=httpsensor.<N>:0&value=1|0
#
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.

import base64
import threading
import urllib.parse
import urllib.request


def url(anlage, sensor, wert):
   """Baut die httpreq-Adresse für einen HTTP-Sensor (ohne Schema wird http:// ergänzt).
      Builds the httpreq URL for one HTTP sensor (http:// is added if no scheme is given)."""
   a = anlage.strip().rstrip("/")
   if not a.startswith(("http://", "https://")):
      a = "http://" + a
   return "%s/api/httpreq.php/v01?%s" % (a, urllib.parse.urlencode({"address": "httpsensor.%d:0" % int(sensor),
                                                                      "value": "1" if wert else "0"}, safe=":"))


def senden(cfg, sensor, wert, oeffnen=None):
   """Eine Binärmeldung senden; liefert (ok, text). oeffnen ersetzt urlopen in Tests. / send one binary message."""
   u = url(cfg["anlage"], sensor, wert)
   r = urllib.request.Request(u, method="GET")
   if cfg.get("benutzer"):
      r.add_header("Authorization", "Basic " + base64.b64encode(
         ("%s:%s" % (cfg["benutzer"], cfg.get("passwort", ""))).encode("utf-8")).decode("ascii"))
   try:
      with (oeffnen or urllib.request.urlopen)(r, timeout=5) as a:
         return 200 <= a.status < 300, "HTTP %s" % a.status
   except Exception as e:
      return False, str(e)


class HttpMelder(object):
   """Beobachtet das Zustandsbild und meldet Änderungen der Sammelzustände an die Anlage.
   watches the snapshot and reports changes of the summary states to the PBX."""

   def __init__(self, zustand, cfg, oeffnen=None):
      """Merkt Zustandsbild und Einstellungen; letzt = zuletzt gemeldete Werte.
         Stores snapshot and settings; letzt = values reported last."""
      self.zustand = zustand
      self.cfg = dict(cfg)
      self.oeffnen = oeffnen
      self.letzt = {}
      self.protokoll = []

   def starten(self):
      self.zustand.beobachter.append(self._aktualisiert)

   def stoppen(self):
      """Meldet sich vom Zustandsbild ab. / unsubscribes from the snapshot."""
      try:
         self.zustand.beobachter.remove(self._aktualisiert)
      except ValueError:
         pass

   def _aktualisiert(self, bild):
      """Sammelzustand je Sensor bilden und nur Änderungen senden – im eigenen Thread, damit die Anlage nie bremst.
         Builds the summary state per sensor and only sends changes – in its own thread so the PBX never blocks."""
      kan = [k for g in bild["geraete"] for k in g["kanaele"]]
      for feld, sensor in (("fertig", self.cfg.get("sensor_fertig")), ("fehler", self.cfg.get("sensor_fehler")),
                           ("laeuft", self.cfg.get("sensor_laeuft"))):
         if not sensor:
            continue
         wert = any(k[feld] for k in kan)
         if self.letzt.get(feld) != wert:
            self.letzt[feld] = wert
            # DE: Senden im Hintergrund-Thread; Ergebnis landet in self.protokoll (für Tests/Anzeige).
            # EN: send in a background thread; the result goes to self.protokoll (for tests/display).
            # Mac-App 0.9.2: s/w als Standardargumente binden – sonst sah ein später startender Thread schon die Werte
            # des nächsten Sensors (Schleifenvariablen). / bind s/w as default arguments – otherwise a thread that
            # starts late already saw the next sensor's values (loop variables).
            s, w = int(sensor), wert
            threading.Thread(target=lambda s=s, w=w: self.protokoll.append((s, w, senden(self.cfg, s, w, self.oeffnen))),
                             daemon=True).start()
