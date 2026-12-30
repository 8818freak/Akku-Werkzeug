# -*- coding: utf-8 -*-
# Mac-App 0.4.0: Schnittstellen (HTTP/JSON, Webseite, MQTT, Home Assistant, AGFEO) und Dienst ohne Bildschirm –
# nur über 127.0.0.1 mit Emulatoren, nie eine echte Schnittstelle, kein Netz nach außen.
# interfaces and headless service – loopback and emulators only.
import json, os, sys, time, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(__file__))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t.alccore import *
from pyalc7t import (zustand as Z, schnittstellen as S, httpdienst as H, mqttdienst as M, agfeo as AG, dienst as D,
                     scan, treiberdatei as T, treiber_alc8xxx as A8, emulator as E, sammlungen as SA)
import minibroker

TOKEN = "testtoken-1234567890"


def warte(bed, frist=8.0):
   ende = time.monotonic() + frist
   while time.monotonic() < ende:
      if bed():
         return True
      time.sleep(0.05)
   return False


def bild_beispiel(frei=True):
   k1 = Z.kanal_aus_werten(1, True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_LADEN, 1, AKKU_TYP_NIMH, 4, 2.0, 5.432, 1.0, 0.5,
                           600, 3000)
   k2 = Z.kanal_aus_werten(2, True, KSTAT_INAKTIV, AKSTAT_AKKU_VOLL, STRR_UNDEF, 1, AKKU_TYP_NIMH, 4, 2.0, 5.6, 0, 1.9)
   return [dict(id="g1", nr=1, name="ALC Test", modell="ALC 8500-2", treiber="alc8500-2", kennung="h2.08",
                verbunden=True, schreiben_freigegeben=frei, kanaele=[k1, k2])]


class Zustandsbild(unittest.TestCase):
   def test_statuscodes(self):
      self.assertEqual(Z.statuscode(False, 1, 1, 1), 0)
      self.assertEqual(Z.statuscode(True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_LADEN, 1.0), 2)
      self.assertEqual(Z.statuscode(True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_ENTLADEN, 1.0), 3)
      # Mac-App 0.9.3.1 (Gerätetest 28.12.): aktiv mit Richtung zählt die Richtung, nicht der Strom (Anfangsphase
      # Auffrischen); 4 nur ohne Richtung und Strom bzw. bei Erhaltung/Pause (zustand.kanal_code)
      # 0.9.3.1: active with a direction counts the direction, not the current; 4 only without direction and current
      self.assertEqual(Z.statuscode(True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_LADEN, 0.0), 2)
      self.assertEqual(Z.statuscode(True, KSTAT_AKTIV, AKSTAT_AKKU_ANG, STRR_UNDEF, 0.0), 4)
      self.assertEqual(Z.statuscode(True, KSTAT_INAKTIV, AKSTAT_AKKU_VOLL, 0), 5)
      self.assertEqual(Z.statuscode(True, KSTAT_INAKTIV, AKSTAT_FEHLER, 0), 6)
      self.assertEqual(Z.statuscode(True, KSTAT_INAKTIV, AKSTAT_AKKU_ANG, 0), 1)

   def test_kennung_teil(self):
      self.assertEqual(Z.kennung_teil("Akku-Wärkzeug 1"), "akku_waerkzeug_1")

   def test_befehl_gesperrt(self):
      z = Z.Zustand(); z.setzen(bild_beispiel(frei=False))
      z.befehl = lambda g, k, a: (True, "ausgeführt")
      self.assertFalse(z.ausfuehren("g1", 1, "start", erlaubt=False)[0])
      self.assertFalse(z.ausfuehren("g1", 1, "start", erlaubt=True)[0])        # Treiber nicht freigegeben
      self.assertTrue(z.ausfuehren("g1", 1, "stopp", erlaubt=True)[0])         # Stopp immer
      self.assertFalse(z.ausfuehren("g1", 9, "stopp", erlaubt=True)[0])


class Einstellungen(unittest.TestCase):
   def test_vorgaben_aus(self):
      c = S.laden(os.path.join(os.environ["HOME"], "gibtsnicht.toml"))
      self.assertFalse(c["http"]["an"] or c["mqtt"]["an"] or c["agfeo_http"]["an"])
      self.assertFalse(c["http"]["heimnetz"]); self.assertFalse(c["mqtt"]["steuern"])
      self.assertEqual(c["mqtt"]["praefix"], "akkuwerkzeug")

   def test_pruefen_und_speichern(self):
      c = S.laden("/nix"); c["http"]["an"] = True
      f = S.pruefen(c)
      self.assertTrue(any("Einwilligung" in x for x in f)); self.assertTrue(any("Token" in x for x in f))
      c["einwilligung"] = "2026-12-26"; c["http"]["token"] = S.neues_token()
      self.assertEqual(S.pruefen(c), [])
      c["mqtt"]["an"] = True; c["mqtt"]["host"] = "127.0.0.1"; c["mqtt"]["praefix"] = "akku-werkzeug"
      self.assertTrue(any("Präfix" in x for x in S.pruefen(c)))
      p = os.path.join(os.environ["HOME"], "s.toml"); c["mqtt"]["praefix"] = "akkuwerkzeug"
      S.speichern(c, p)
      self.assertEqual(S.laden(p)["http"]["token"], c["http"]["token"])
      self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o600")

   def test_ohne_einwilligung_startet_nichts(self):
      c = S.laden("/nix"); c["http"].update(an=True, token=TOKEN, port=0)
      v = S.Verwaltung(Z.Zustand(), c); v.starten()
      self.assertIsNone(v.http); v.stoppen()


class Http(unittest.TestCase):
   def setUp(self):
      self.z = Z.Zustand(); self.z.setzen(bild_beispiel(), {("g1", 1): [(0, 5.0, 1.0), (60, 5.4, 1.0)]})
      self.befehle = []
      self.z.befehl = lambda g, k, a: (self.befehle.append((g, k, a)) or True, "ok")
      self.srv = H.Server(self.z, dict(port=0, token=TOKEN, steuern=False, webseite=True))
      self.srv.httpd = None
      self.srv.cfg["port"] = 0
      self.srv.starten()
      self.basis = "http://127.0.0.1:%d" % self.srv.port()

   def tearDown(self):
      self.srv.stoppen()

   def hole(self, pfad, token=TOKEN, methode="GET"):
      r = urllib.request.Request(self.basis + pfad, method=methode, data=b"" if methode == "POST" else None)
      if token:
         r.add_header("Authorization", "Bearer " + token)
      try:
         with urllib.request.urlopen(r, timeout=5) as a:
            return a.status, a.read()
      except urllib.error.HTTPError as e:
         return e.code, e.read()

   def test_nur_loopback(self):
      self.assertEqual(self.srv.httpd.server_address[0], "127.0.0.1")

   def test_token_pflicht(self):
      self.assertEqual(self.hole("/api/v1/status", token=None)[0], 401)
      self.assertEqual(self.hole("/api/v1/status", token="falsch-falsch-falsch")[0], 401)
      c, d = self.hole("/api/v1/status")
      self.assertEqual(c, 200)
      d = json.loads(d)
      self.assertEqual(d["geraete"][0]["kanaele"][0]["statuscode"], 2)
      self.assertEqual(self.hole("/api/status?token=" + TOKEN, token=None)[0], 200)      # Kurzform + Query
      self.assertEqual(self.hole("/api/v2/status")[0], 404)

   def test_info_kurve_webseite(self):
      d = json.loads(self.hole("/api/v1/info")[1])
      self.assertEqual(d["api"], 1); self.assertEqual(d["version"], MAC_VERSION)
      self.assertEqual(json.loads(self.hole("/api/v1/kurve/g1/1")[1]), [[0, 5.0, 1.0], [60, 5.4, 1.0]])
      c, html = self.hole("/", token=None)
      self.assertEqual(c, 200); self.assertIn(b"BarcodeDetector", html); self.assertNotIn(TOKEN.encode(), html)

   def test_steuern_gesperrt_und_erlaubt(self):
      c, d = self.hole("/api/v1/g1/k1/stopp", methode="POST")
      self.assertEqual(c, 403); self.assertEqual(self.befehle, [])
      self.srv.httpd.cfg["steuern"] = True
      c, d = self.hole("/api/v1/g1/k1/stopp", methode="POST")
      self.assertEqual(c, 200); self.assertEqual(self.befehle, [("g1", 1, "stopp")])

   def test_scan(self):
      d = json.loads(self.hole("/api/v1/scan?text=" + urllib.parse.quote("akkuwerkzeug://akku/77"))[1])
      self.assertEqual((d["art"], d["nummer"]), ("neu", "77"))


import urllib.parse


class Scan(unittest.TestCase):
   def test_zerlegen(self):
      self.assertEqual(scan.zerlegen("akkuwerkzeug://akku/12"), ("kennung", "12"))
      self.assertEqual(scan.zerlegen("ALC://akku/A%2012"), ("kennung", "A 12"))
      self.assertEqual(scan.zerlegen("de.mathias.alc7000://akku/5"), ("kennung", "5"))
      self.assertEqual(scan.zerlegen("alcÖ--akku-12"), ("kennung", "12"))
      self.assertEqual(scan.zerlegen("4006381333931"), ("ean", "4006381333931"))
      self.assertEqual(scan.zerlegen("4006381333932"), ("nummer", "4006381333932"))
      self.assertEqual(scan.zerlegen("https://example.org/x")[0], "unbekannt")

   def test_akku_aus_datenbank(self):
      import sqlite3
      p = os.path.join(os.environ["HOME"], "scan.sqlite")
      c = sqlite3.connect(p)
      c.executescript("CREATE TABLE IF NOT EXISTS vorlagen(id INTEGER PRIMARY KEY, name TEXT, akkutyp INTEGER, zellen INTEGER,"
                      " cnenn REAL, ilad REAL, ientl REAL, notiz TEXT); CREATE TABLE IF NOT EXISTS akkus(nummer TEXT PRIMARY KEY,"
                      " bezeichnung TEXT, vorlage_id INTEGER, herkunft TEXT, notiz TEXT); DELETE FROM akkus;"
                      " INSERT INTO akkus VALUES('0815','Gigaset Lager',NULL,'','');")
      c.commit(); c.close()
      d = scan.aufloesen("akkuwerkzeug://akku/815", p)
      self.assertEqual((d["art"], d["nummer"]), ("akku", "0815"))
      self.assertEqual(scan.aufloesen("999", p)["art"], "neu")


class Mqtt(unittest.TestCase):
   def test_befehl_deuten(self):
      for t in ("1", "ON", "on", "Start", "true", '{"value": 1, "dpt": "1.001", "name": "x"}', '{"value":"ON"}'):
         self.assertEqual(M.befehl_deuten(t.encode()), "start", t)
      for t in ("0", "OFF", "stop", "STOPP", "false", '{"value": 0}'):
         self.assertEqual(M.befehl_deuten(t.encode()), "stopp", t)
      self.assertIsNone(M.befehl_deuten(b"vielleicht"))
      self.assertEqual(M.befehl_deuten(b'{"wert_x": true}', "wert_x"), "start")

   def test_topics_und_discovery(self):
      b = dict(zeit="", app="", geraete=bild_beispiel())
      t = M.topics_aus_bild(b, "akkuwerkzeug")
      self.assertEqual(t["akkuwerkzeug/g1/k1/spannung"], "5.432")
      self.assertEqual(t["akkuwerkzeug/g1/k1/kapazitaet"], "500")
      self.assertEqual(t["akkuwerkzeug/g1/k1/laeuft"], "1")
      self.assertEqual(t["akkuwerkzeug/alle/fertig"], "1")
      self.assertEqual(M.topics_aus_bild(b, "akkuwerkzeug", milli=True)["akkuwerkzeug/g1/k1/strom"], "1000")
      for topic in t:
         self.assertRegex(topic, r"^[a-z0-9_/]+$")
      d = M.ha_discovery(b, "akkuwerkzeug", steuern=False)
      self.assertEqual(d["homeassistant/switch/akkuwerkzeug_g1_k1_schalter/config"], "")
      c = json.loads(d["homeassistant/sensor/akkuwerkzeug_g1_k1_spannung/config"])
      self.assertEqual(c["unit_of_measurement"], "V")
      self.assertTrue(M.ha_discovery(b, "akkuwerkzeug", steuern=True)["homeassistant/switch/akkuwerkzeug_g1_k1_schalter/config"])

   def test_agfeo_tabelle(self):
      b = dict(zeit="", app="", geraete=bild_beispiel())
      z = M.agfeo_tabelle(b, broker="anlage", steuern=True)
      self.assertTrue(any(r["adresse"] == "anlage/akkuwerkzeug/g1/k1/kapazitaet" and r["dpt"] == "12.001" for r in z))
      self.assertTrue(any(r["richtung"] == "Ausgang" and r["status_adresse"].endswith("k1/laeuft") for r in z))
      text = M.agfeo_text(z)
      self.assertIn("akkuwerkzeug/#", text); self.assertIn("3 Eingänge und 3 Ausgänge", text)

   def test_broker_ende_zu_ende(self):
      br = minibroker.Broker(benutzer="u", passwort="p")
      z = Z.Zustand(); z.setzen(bild_beispiel())
      befehle = []
      z.befehl = lambda g, k, a: (befehle.append((g, k, a)) or True, "ok")
      cfg = dict(S.STANDARD["mqtt"], an=True, host="127.0.0.1", port=br.port, benutzer="u", passwort="p", steuern=True)
      bru = M.Bruecke(z, cfg); bru.starten()
      try:
         self.assertTrue(warte(lambda: br.wert("akkuwerkzeug/status") == "online"))
         self.assertTrue(warte(lambda: br.wert("akkuwerkzeug/g1/k1/spannung") == "5.432"))
         self.assertTrue(warte(lambda: br.wert("homeassistant/switch/akkuwerkzeug_g1_k1_schalter/config")))
         # gespeicherter (retained) Befehl wird verworfen / retained command is discarded
         br.senden("akkuwerkzeug/g1/k1/set", "0", retain=True)
         self.assertTrue(warte(lambda: bru.verworfen == 1)); self.assertEqual(befehle, [])
         br.senden("akkuwerkzeug/g1/k1/set", '{"value": 0, "dpt": "1.001"}')
         self.assertTrue(warte(lambda: befehle == [("g1", 1, "stopp")]))
         self.assertTrue(warte(lambda: br.wert("akkuwerkzeug/g1/k1/laeuft") == "0"))
         # neuer Wert → nur geänderte Topics / new value → only changed topics
         n = len(br.verlauf)
         z.setzen(bild_beispiel())
         # Mac-App 0.8.9: statt sleep eine Marke hinterherschicken – der Broker arbeitet eine Verbindung der Reihe nach
         # ab; ist die Marke da, ist alles davor angekommen / send a marker instead of sleeping – in-order per connection
         bru.client.senden("test/marke", "1")
         self.assertTrue(warte(lambda: any(t == "test/marke" for t, _n, _r in br.verlauf[n:])))
         self.assertEqual({t for t, _n, _r in br.verlauf[n:]} - {"test/marke"},
                          {"akkuwerkzeug/g1/k1/laeuft"})   # Bild sagt weiter „läuft“
      finally:
         bru.stoppen()
         # Mac-App 0.8.9: der Broker arbeitet „offline“+DISCONNECT in seinem eigenen Thread ab – darauf warten
         # the broker processes "offline"+DISCONNECT in its own thread – wait for it
         self.assertTrue(br.getrennt()); br.stoppen()
      self.assertEqual(br.wert("akkuwerkzeug/status"), "offline")

   def test_last_will(self):
      br = minibroker.Broker()
      z = Z.Zustand(); z.setzen(bild_beispiel())
      bru = M.Bruecke(z, dict(S.STANDARD["mqtt"], an=True, host="127.0.0.1", port=br.port, ha_discovery=False))
      bru.starten()
      try:
         self.assertTrue(warte(lambda: br.wert("akkuwerkzeug/status") == "online"))
         bru.client._lauf = False
         bru.client.sock.close()                          # Abbruch ohne DISCONNECT / abort without DISCONNECT
         self.assertTrue(warte(lambda: br.wert("akkuwerkzeug/status") == "offline"))
      finally:
         br.stoppen()

   def test_falsches_passwort(self):
      br = minibroker.Broker(benutzer="u", passwort="p")
      bru = M.Bruecke(Z.Zustand(), dict(S.STANDARD["mqtt"], an=True, host="127.0.0.1", port=br.port, benutzer="u",
                                         passwort="x"))
      bru.starten()
      try:
         self.assertTrue(warte(lambda: "Paßwort" in (bru.fehler or "")))
      finally:
         bru.stoppen(); br.stoppen()


class AgfeoHttp(unittest.TestCase):
   def test_url_und_melder(self):
      self.assertEqual(AG.url("192.168.1.5", 3, True),
                       "http://192.168.1.5/api/httpreq.php/v01?address=httpsensor.3:0&value=1")
      aufrufe = []

      class Antwort(object):
         status = 200
         def __enter__(s): return s
         def __exit__(s, *a): return False

      def oeffnen(r, timeout=5):
         aufrufe.append((r.full_url, r.get_header("Authorization")))
         return Antwort()
      z = Z.Zustand()
      m = AG.HttpMelder(z, dict(S.STANDARD["agfeo_http"], an=True, anlage="anlage", benutzer="a", passwort="b"), oeffnen)
      m.starten(); z.setzen(bild_beispiel())
      self.assertTrue(warte(lambda: len(aufrufe) == 2))
      self.assertTrue(all(a[1].startswith("Basic ") for a in aufrufe))
      z.setzen(bild_beispiel()); time.sleep(0.2)
      self.assertEqual(len(aufrufe), 2)                   # nur Änderungen / changes only
      m.stoppen()


class Dienst(unittest.TestCase):
   def test_dienst_mit_emulator(self):
      b = T.beschreibung("alc8500-2")
      emus = {}

      def oeffnen(modell, port):
         emu = E.aus_beschreibung(b, 600)
         emus[port] = emu
         return A8.Alc8xxxTreiber("emulator", modell, seriell=E.FakeSeriell(emu), beschreibung=b)
      ordner = os.path.join(os.environ["HOME"], "dienstmess")
      cfg = S.laden("/nix")
      cfg["einwilligung"] = "2026-12-26"
      cfg["http"].update(an=True, token=TOKEN, port=0, steuern=True)
      d = D.Dienst(dict(intervall_s=0.5, ordner=ordner), [dict(name="Test", modell="alc8500-2", port="emu1")], cfg,
                   melden=lambda t: None, oeffnen=oeffnen)
      d.starten()
      try:
         self.assertTrue(warte(lambda: d.faeden[0].verbunden))
         SA.freigeben(b, d.faeden[0].co.seriennummer, True)
         d.aktualisieren()
         self.assertTrue(warte(lambda: (d.aktualisieren() or True) and
                               d.zustand.geraet("g1")["kanaele"][0]["spannung_v"] > 0.1))
         basis = "http://127.0.0.1:%d/api/v1/" % d.verwaltung.http.port()
         r = urllib.request.Request(basis + "g1/k1/start", method="POST", data=b"")
         r.add_header("Authorization", "Bearer " + TOKEN)
         try:
            with urllib.request.urlopen(r, timeout=15) as a:
               antwort = json.loads(a.read())
         except urllib.error.HTTPError as e:
            antwort = json.loads(e.read())
         self.assertTrue(antwort["ok"], antwort)
         self.assertTrue(warte(lambda: (d.aktualisieren() or True) and
                               d.zustand.geraet("g1")["kanaele"][0]["laeuft"], 10))
         self.assertTrue(warte(lambda: os.path.isdir(ordner) and os.listdir(ordner)))
         time.sleep(1.2)
         ok, t = d.faeden[0].befehl(1, "stopp")
         self.assertTrue(ok)
         self.assertTrue(warte(lambda: not d.faeden[0].dateien, 10))
      finally:
         d.stoppen()
      datei = os.path.join(ordner, os.listdir(ordner)[0])
      text = open(datei, encoding="utf-8").read()
      self.assertTrue(text.startswith("# Messdatendatei des Programms pyalc7t angelegt"))
      self.assertIn("# Programmende:", text)
      zeilen = [z for z in text.splitlines() if z and not z.startswith("#")]
      self.assertGreater(len(zeilen), 1)

   def test_konfig_beispiel(self):
      p = os.path.join(os.environ["HOME"], "Dienst.toml")
      if os.path.exists(p):
         os.remove(p)
      self.assertEqual(D.main(["--beispiel", p]), 0)
      self.assertEqual(D.main(["--beispiel", p]), 1)          # nichts überschreiben / never overwrite
      dienst, geraete, cfg = D.konfig_laden(p)
      self.assertEqual(geraete[0]["modell"], "alc8500-2")
      self.assertFalse(cfg["http"]["an"] or cfg["mqtt"]["an"])
      self.assertEqual(D.konfig_pruefen(dienst, geraete, cfg), [])


if __name__ == "__main__":
   unittest.main()
