# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Sicherheitsfehler): veraltete Fühlerwerte. Fällt ein Fühler ab, darf sein letzter Wert nicht
# stehenbleiben: fuer_kanal → None (keine Temperatur in der Meßdatei), liste/api_liste mit fehlt=True und
# temperatur_c=None, einmalige Meldung „warnung“, bei Wiederkehr Entwarnung (ebenfalls „warnung“, echte Zustellung
# geprüft); Anzeige „fehlt seit …“. Gespeicherte MQTT-Werte (retain) heben „fehlt“ nicht auf (VM-Test B1).
# Zeit über fuehler._uhr gesteuert, eigenes HOME, kein Netz, keine echte Schnittstelle.
# 0.9.4 (safety bug): stale sensor values. When a sensor drops out its last value must not stay: fuer_kanal → None,
# liste/api_liste with fehlt=True and temperatur_c=None, one "warnung" notification, all-clear on return (also
# "warnung", real delivery checked); display "missing since …". Stored MQTT values (retain) do not lift "fehlt"
# (VM test B1). Time controlled via fuehler._uhr, own HOME, no network, no real port.
import json, os, shutil, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import fuehler as FU, meldungen as MZ


class Uhr(object):
   """Stellbare Uhr anstelle von time.monotonic. / adjustable clock instead of time.monotonic."""
   def __init__(self):
      self.t = 1000.0

   def __call__(self):
      return self.t


class FuehlerVeraltet094(unittest.TestCase):

   def setUp(self):
      self.uhr = Uhr()
      self._alt_uhr, self._alt_melden, self._alt_w1 = FU._uhr, MZ.melden, FU.W1_PFAD
      FU._uhr = self.uhr
      self.meldungen = []
      MZ.melden = lambda art, text, **kw: self.meldungen.append((art, str(text), kw))
      self.w1 = tempfile.mkdtemp(dir=os.environ["HOME"])
      FU.W1_PFAD = self.w1
      with FU._LOCK:
         FU.WERTE.clear()

   def tearDown(self):
      FU._uhr, MZ.melden, FU.W1_PFAD = self._alt_uhr, self._alt_melden, self._alt_w1
      with FU._LOCK:
         FU.WERTE.clear()

   def _ds(self, sid, milli):
      d = os.path.join(self.w1, sid)
      os.makedirs(d, exist_ok=True)
      with open(os.path.join(d, "temperature"), "w") as f:
         f.write("%d\n" % milli)

   def _abfrage(self, **cfg):
      c = dict(an=True, ds18b20=True, temper=False, mqtt_topic="", grenze_c=45.0, zuordnung={})
      c.update(cfg)
      return FU.Abfrage(c, None)

   def test_ds18b20_faellt_ab(self):
      self._ds("28-0001", 23500)
      a = self._abfrage(zuordnung={"ds18b20:28-0001": "g1/k2"})
      a.einmal()
      self.assertEqual(FU.fuer_kanal("g1", 2), 23.5)
      x = FU.liste()[0]
      self.assertFalse(x["fehlt"])
      self.assertEqual((x["temperatur_c"], x["zuletzt_c"]), (23.5, 23.5))
      self.assertFalse(any(k.startswith("_") for k in x))           # keine internen Felder / no internal fields
      shutil.rmtree(os.path.join(self.w1, "28-0001"))              # Fühler abgezogen / sensor unplugged
      self.uhr.t += FU.TAKT_S
      a.einmal()
      self.assertEqual(FU.fuer_kanal("g1", 2), 23.5)               # ein verpaßter Takt: noch gültig / still valid
      self.assertEqual(self.meldungen, [])
      self.uhr.t += FU.TAKT_S + 1
      a.einmal()
      self.assertIsNone(FU.fuer_kanal("g1", 2))                    # keine falsche Temperatur / no wrong value
      x = FU.api_liste()["fuehler"][0]
      self.assertTrue(x["fehlt"])
      self.assertIsNone(x["temperatur_c"])
      self.assertEqual(x["zuletzt_c"], 23.5)
      self.assertEqual(len(self.meldungen), 1)
      art, text, kw = self.meldungen[0]
      self.assertEqual(art, "warnung")
      self.assertIn("28-0001 (g1/k2)", text)
      self.assertEqual(kw.get("geraet"), "g1")
      self.assertIn("no longer", kw.get("text_en"))
      for _ in range(3):                                           # nur einmal melden / report once only
         self.uhr.t += FU.TAKT_S
         a.einmal()
      self.assertEqual(len(self.meldungen), 1)
      self._ds("28-0001", 24250)                                   # wieder da / back again
      a.einmal()
      self.assertEqual(FU.fuer_kanal("g1", 2), 24.25)
      self.assertFalse(FU.liste()[0]["fehlt"])
      self.assertEqual([m[0] for m in self.meldungen], ["warnung", "warnung"])
      self.assertIn("wieder", self.meldungen[1][1])
      self.assertIn("24,2", self.meldungen[1][1])                  # Deutsch mit Komma / German with comma
      shutil.rmtree(os.path.join(self.w1, "28-0001"))              # erneut weg → erneut gemeldet / again
      self.uhr.t += 3 * FU.TAKT_S
      a.einmal()
      self.assertEqual([m[0] for m in self.meldungen], ["warnung", "warnung", "warnung"])
      for art, _t, _kw in self.meldungen:                          # nur gültige Arten (VM-Test B2) / valid kinds only
         self.assertIn(art, MZ.ART_NAMEN)

   def test_auch_nicht_zugeordnete(self):
      self._ds("28-0002", 20000)
      a = self._abfrage()
      a.einmal()
      shutil.rmtree(os.path.join(self.w1, "28-0002"))
      self.uhr.t += FU.VERALTET_S + 1
      self.assertEqual(a.pruefen(), ["ds18b20:28-0002"])
      self.assertEqual(len(self.meldungen), 1)
      self.assertNotIn("(", self.meldungen[0][1].split("liefert")[0])   # ohne Kanalangabe / without channel

   def test_mqtt_eigene_grenze(self):
      a = self._abfrage(ds18b20=False, mqtt_topic="haus/temp")
      a.wert("mqtt:haus/temp", 30.0, "MQTT")
      self.uhr.t += FU.VERALTET_S + 1                              # zwei Takte reichen bei MQTT nicht / not stale
      self.assertEqual(a.pruefen(), [])
      self.assertFalse(FU.liste()[0]["fehlt"])
      self.uhr.t += FU.MQTT_VERALTET_S
      self.assertEqual(a.pruefen(), ["mqtt:haus/temp"])
      self.assertTrue(FU.liste()[0]["fehlt"])
      # eigene Einstellung / own setting
      with FU._LOCK:
         FU.WERTE.clear()
      b = self._abfrage(ds18b20=False, mqtt_topic="haus/temp", mqtt_veraltet_s=900)
      b.wert("mqtt:haus/temp", 30.0, "MQTT")
      self.uhr.t += 600
      self.assertEqual(b.pruefen(), [])
      self.uhr.t += 301
      self.assertEqual(b.pruefen(), ["mqtt:haus/temp"])

   def test_nur_mqtt_startet_pruefaden(self):
      class Mq(object):
         def __init__(self):
            self.abos = []

         def abo_dazu(self, t, f, mit_retain=False):
            self.abos.append((t, f, mit_retain))
      a = FU.Abfrage(dict(an=True, ds18b20=False, temper=False, mqtt_topic="a, b", grenze_c=45.0), Mq())
      a.starten()
      try:
         self.assertIsNotNone(a._faden)
         self.assertEqual([t for t, _f, _r in a.mqtt.abos], ["a", "b"])
         self.assertTrue(all(r for _t, _f, r in a.mqtt.abos))       # 0.9.4: retain gewünscht / retain wanted
      finally:
         a.stoppen()

   def _mqtt_bruecke(self, a):
      """Echte mqttdienst.Bruecke (ohne Verbindung) mit den Abos der Abfrage a. / real bridge, not connected."""
      from pyalc7t import mqttdienst as MD, zustand as Z
      b = MD.Bruecke(Z.Zustand(), dict(host="127.0.0.1", port=9))
      a.mqtt = b
      a.starten()
      return b

   def test_mqtt_retain_hebt_fehlt_nicht_auf(self):
      # VM-Test B1: nach Neuverbindung liefert der Broker den gespeicherten Altwert (retain) – Fühler bleibt „fehlt“
      # VM test B1: after reconnecting the broker re-sends the stored old value (retain) – sensor stays missing
      a = self._abfrage(ds18b20=False, mqtt_topic="haus/temp", zuordnung={"mqtt:haus/temp": "g1/k2"})
      b = self._mqtt_bruecke(a)
      try:
         b._nachricht("haus/temp", b"23.5", False)                 # laufender Wert / live value
         self.assertEqual(FU.fuer_kanal("g1", 2), 23.5)
         self.uhr.t += FU.MQTT_VERALTET_S + 1
         self.assertEqual(a.pruefen(), ["mqtt:haus/temp"])
         for _ in range(3):                                        # jede Neuverbindung / every reconnect
            b._nachricht("haus/temp", b"23.5", True)
            self.uhr.t += 10
            x = FU.liste()[0]
            self.assertTrue(x["fehlt"])
            self.assertIsNone(x["temperatur_c"])
            self.assertEqual(x["zuletzt_c"], 23.5)
            self.assertIsNone(FU.fuer_kanal("g1", 2))              # nicht in die Meßdatei / not into the file
            self.assertIsNone(FU.temperaturzeile(103, {}, FU.fuer_kanal("g1", 2)))
         self.assertEqual([m[0] for m in self.meldungen], ["warnung"])   # keine Entwarnung / no all-clear
         b._nachricht("haus/temp", b"24.0", False)                 # wieder laufend / live again
         self.assertEqual(FU.fuer_kanal("g1", 2), 24.0)
         self.assertFalse(FU.liste()[0]["fehlt"])
         self.assertEqual(len(self.meldungen), 2)
      finally:
         a.stoppen()

   def test_mqtt_retain_beim_start(self):
      # Programmstart: erster Wert ist der gespeicherte → nur zuletzt_c, fehlt, keine Meßdatei, keine Meldung
      # program start: first value is the stored one → only zuletzt_c, missing, no file, no notification
      a = self._abfrage(ds18b20=False, mqtt_topic="haus/temp", zuordnung={"mqtt:haus/temp": "g1/k2"}, grenze_c=20.0)
      b = self._mqtt_bruecke(a)
      try:
         b._nachricht("haus/temp", b'{"temperature": 22.5}', True)
         x = FU.liste()[0]
         self.assertEqual((x["fehlt"], x["temperatur_c"], x["zuletzt_c"], x["zeit"]), (True, None, 22.5, ""))
         self.assertIsNone(FU.fuer_kanal("g1", 2))
         self.assertEqual(a.pruefen(), [])
         self.assertEqual(self.meldungen, [])                      # auch keine Grenzwarnung / no limit warning
         b._nachricht("haus/temp", b'{"temperature": 21.0}', False)
         self.assertEqual(FU.fuer_kanal("g1", 2), 21.0)
         self.assertFalse(FU.liste()[0]["fehlt"])
         b._nachricht("haus/temp", b'{"temperature": 22.5}', True)  # Altwert überschreibt nicht / does not overwrite
         self.assertEqual(FU.fuer_kanal("g1", 2), 21.0)
      finally:
         a.stoppen()

   def test_zusatz_abo_ohne_retain_wie_bisher(self):
      # andere Zusatz-Abos ohne mit_retain bekommen weiter nur die Nutzlast / others still get the payload only
      from pyalc7t import mqttdienst as MD, zustand as Z
      b = MD.Bruecke(Z.Zustand(), dict(host="127.0.0.1", port=9))
      erhalten = []
      b.abo_dazu("x/y", lambda n: erhalten.append(n))
      b._nachricht("x/y", b"1", True)
      self.assertEqual(erhalten, [b"1"])

   def test_entwarnung_echte_zustellung(self):
      # VM-Test B2: echte meldungen.melden + Zustellung (MQTT-Attrappe) + Ereignisse, nichts ersetzt
      # VM test B2: real meldungen.melden + delivery (MQTT dummy) + events, nothing replaced
      from pyalc7t import ereignisse as E, konto, zustand as Z
      MZ.melden = self._alt_melden

      class Cl(object):
         def __init__(self):
            self.gesendet = []

         def senden(self, t, n, retain=False):
            self.gesendet.append((t, n))
            return True

      class Mq(object):
         client = Cl()
      zs = MZ.Zustellung(Z.Zustand(), dict(meldungen=dict(MZ.STANDARD, an=True), mqtt=dict(praefix="akkuwerkzeug")),
                         Mq())
      MZ._AKTIV.append(zs)
      vorher = E.liste()["letzte"]
      # Zusammenfassen abgeschaltet: hier wird nur die Zustellung geprüft (Zusammenfassung selbst siehe
      # test_ereignisse_zusammen094, VM-Test B4) / merging off: only delivery is checked here (merging: see there)
      alt_zus, E.ZUSAMMEN_S = E.ZUSAMMEN_S, -1
      try:
         self._ds("28-0003", 23000)
         a = self._abfrage(zuordnung={"ds18b20:28-0003": "g1/k1"})
         a.einmal()
         shutil.rmtree(os.path.join(self.w1, "28-0003"))
         self.uhr.t += FU.VERALTET_S + 1
         a.einmal()
         self._ds("28-0003", 23250)
         a.einmal()
      finally:
         MZ._AKTIV.remove(zs)
         E.ZUSAMMEN_S = alt_zus
      texte = [json.loads(n)["text"] for t, n in Mq.client.gesendet if t == "akkuwerkzeug/meldungen/warnung"]
      self.assertEqual(len(texte), 2)
      self.assertIn("keine Werte mehr", texte[0])
      self.assertIn("wieder", texte[1])
      ev = [e for e in E.liste(vorher)["ereignisse"] if "28-0003" in e["text"]]
      self.assertEqual(len(ev), 2)
      for e in ev:
         self.assertIn(e["art"], dict(konto.MELDUNGEN))

   def test_ohne_zeitstempel_gilt_frisch(self):
      with FU._LOCK:                                               # ältere Form (Tests, Fremdeintrag)
         FU.WERTE["ds18b20:28-9"] = dict(id="ds18b20:28-9", name="", quelle="ds18b20", temperatur_c=22.0,
                                         zeit="", kanal="g1/k1")
      self.assertEqual(FU.fuer_kanal("g1", 1), 22.0)
      self.assertFalse(FU.liste()[0]["fehlt"])

   def test_anzeige_fehlt_seit(self):
      from pyalc7t import schnittstellendialog as SD
      l = [dict(id="28-0001", temperatur_c=None, zuletzt_c=21.5, fehlt=True, zeit="2026-12-31T14:05:00"),
           dict(id="temper-1", temperatur_c=21.5, zuletzt_c=21.5, fehlt=False, zeit="2026-12-31T14:06:00")]
      self.assertEqual(SD.fuehler_text(l, "de"), "28-0001 fehlt seit 2026-12-31 14:05; temper-1 21,5 °C")
      self.assertEqual(SD.fuehler_text(l, "en"), "28-0001 missing since 2026-12-31 14:05; temper-1 21.5 °C")

   def test_webseite_kennt_fehlt(self):
      from pyalc7t import webseiten as W, texte as T
      with open(W.__file__, encoding="utf-8") as f:
         self.assertIn('t("w_ausw.fuehler_fehlt_seit"', f.read())
      self.assertEqual(T.t("w_ausw.fuehler_fehlt_seit", "de", zeit="x"), "fehlt seit x")


if __name__ == "__main__":
   unittest.main()
