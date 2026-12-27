# -*- coding: utf-8 -*-
"""
test_update092.py – Mac-App 0.9.2: Updateprüfung, Über-Inhalt, Erststart-Rückfrage, Treibertest-Kurzmeldung.
test_update092.py – Mac app 0.9.2: update check, about content, first-start question, driver test short text.

DE: Kein echtes Netz: ein lokaler Testserver (127.0.0.1, freier Port) spielt die GitHub-Releases-API; die Adresse
    wird über AKKU_WERKZEUG_UPDATE_URL umgebogen. Läuft nur mit HOME im Scratch-Ordner.
EN: No real network: a local test server (127.0.0.1, free port) plays the GitHub releases API; the URL is redirected
    via AKKU_WERKZEUG_UPDATE_URL. Runs only with HOME in a scratch folder.
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
   raise SystemExit("Test nur mit HOME im Scratch-Ordner / test only with a scratch HOME")

from pyalc7t import updatepruefung as U      # noqa: E402

APK_INHALT = b"PK-test-apk" * 100


class _Server(http.server.BaseHTTPRequestHandler):
   """Spielt /releases und die Asset-Downloads. / plays /releases and the asset downloads."""
   releases = []
   zaehler = {"anfragen": 0}

   def log_message(self, *a):
      """Keine Ausgabe. / no output."""

   def do_GET(self):
      """Antwortet auf die Testpfade. / answers the test paths."""
      _Server.zaehler["anfragen"] += 1
      if self.path.startswith("/releases"):
         roh = json.dumps(_Server.releases).encode()
         self.send_response(200); self.send_header("Content-Type", "application/json")
         self.send_header("Content-Length", str(len(roh))); self.end_headers(); self.wfile.write(roh)
      elif self.path.startswith("/dl/"):
         self.send_response(200); self.send_header("Content-Length", str(len(APK_INHALT))); self.end_headers()
         self.wfile.write(APK_INHALT)
      else:
         self.send_response(404); self.end_headers()


class UpdateTest(unittest.TestCase):
   """Prüft die Updateprüfung gegen den lokalen Testserver ohne echtes Netz. / checks the update check against the local test server without a real network."""

   @classmethod
   def setUpClass(cls):
      """Testserver auf freiem Port starten. / start the test server on a free port."""
      cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Server)
      cls.basis = "http://127.0.0.1:%d" % cls.srv.server_address[1]
      threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
      os.environ[U.UMGEBUNG_URL] = cls.basis + "/releases"

   @classmethod
   def tearDownClass(cls):
      """Beendet den Testserver und entfernt die Umleitung. / stops the test server and removes the redirection."""
      cls.srv.shutdown()
      os.environ.pop(U.UMGEBUNG_URL, None)

   def setUp(self):
      """Löscht die Einstellungsdatei, damit jeder Test mit der Werkseinstellung beginnt. / deletes the settings file so each test starts with the factory default."""
      try:
         os.remove(U._datei())
      except OSError:
         pass
      b = self.basis
      _Server.releases = [
         {"tag_name": "0.9.1", "draft": False, "prerelease": True, "html_url": b + "/r/0.9.1", "assets": []},
         {"tag_name": "v9.9.9", "draft": True, "assets": []},                                    # Entwurf / draft
         {"tag_name": "0.9.7", "draft": False, "prerelease": True, "html_url": b + "/r/0.9.7", "assets": [
            {"name": "Akku-Werkzeug-0.9.7-Mac.dmg", "size": 5, "browser_download_url": b + "/dl/mac"},
            {"name": "Akku-Werkzeug-0.9.7.apk", "size": len(APK_INHALT), "browser_download_url": b + "/dl/apk"},
            {"name": "Akku-Werkzeug-0.9.7-Bedienungsanleitung-EN.pdf", "size": 3, "browser_download_url": b + "/dl/b"},
            {"name": "Akku-Werkzeug-0.9.7-Kurzbeschreibung-DE.pdf", "size": 3, "browser_download_url": b + "/dl/k"}]}]

   def test_ab_werk_aus_und_ohne_einwilligung_kein_netz(self):
      """Werkseinstellung: aus; ohne Einwilligung keine Anfrage. / default off; no request without consent."""
      d = U.lesen()
      self.assertIsNone(d["einwilligung"]); self.assertFalse(d["automatisch"])
      self.assertTrue(d["teile"]["programm"]); self.assertFalse(d["teile"]["bedienung_de"])
      vorher = _Server.zaehler["anfragen"]
      erg = U.pruefen()
      self.assertFalse(erg["ok"]); self.assertEqual(_Server.zaehler["anfragen"], vorher)
      self.assertFalse(U.faellig())
      with self.assertRaises(ValueError):
         U.einstellen(automatisch=True)
      with self.assertRaises(PermissionError):
         U.herunterladen({"teil": "app", "name": "x.apk", "url": self.basis + "/dl/apk"}, tempfile.mkdtemp())

   def test_pruefen_waehlt_neuestes_und_teile(self):
      """Neuestes Release ohne Entwurf; nur gewählte Teile. / newest non-draft release; only selected parts."""
      U.einwilligen(True)
      U.einstellen(teile={"bedienung_en": True})
      erg = U.pruefen()
      self.assertTrue(erg["ok"], erg)
      self.assertEqual(erg["neueste"], "0.9.7"); self.assertTrue(erg["neu"]); self.assertTrue(erg["vorabversion"])
      teile = {t["teil"] for t in erg["teile"]}
      self.assertIn("app", teile); self.assertIn("bedienung_en", teile)
      self.assertNotIn("kurz_de", teile)                  # nicht gewählt / not selected
      self.assertIn("programm", teile)                    # Mac → dmg
      self.assertEqual(U.lesen()["ergebnis"]["neueste"], "0.9.7")

   def test_nichts_neues(self):
      """Eigene Fassung ist neuer → nichts gemeldet. / own version newer → nothing reported."""
      U.einwilligen(True)
      _Server.releases = [{"tag_name": "0.1.0", "draft": False, "assets": []}]
      erg = U.pruefen()
      self.assertTrue(erg["ok"]); self.assertFalse(erg["neu"]); self.assertEqual(erg["teile"], [])

   def test_faellig_und_automatik(self):
      """Automatik nur mit Einwilligung, höchstens täglich. / automatic only with consent, at most daily."""
      import datetime
      U.einwilligen(True); U.einstellen(automatisch=True)
      self.assertTrue(U.faellig())
      U.pruefen()
      self.assertFalse(U.faellig())
      self.assertTrue(U.faellig(datetime.datetime.now() + datetime.timedelta(hours=25)))
      U.einwilligen(False)
      self.assertFalse(U.lesen()["automatisch"]); self.assertFalse(U.faellig())

   def test_herunterladen_und_api(self):
      """APK laden (Größe geprüft), API meldet sie für die App. / download APK, API reports it to the app."""
      U.einwilligen(True)
      erg = U.pruefen()
      app = next(t for t in erg["teile"] if t["teil"] == "app")
      ordner = tempfile.mkdtemp()
      p = U.herunterladen(app, ordner)
      self.assertTrue(os.path.isfile(p))
      with open(p, "rb") as f:
         self.assertEqual(f.read(), APK_INHALT)
      st = U.api_stand("0.9.2")
      self.assertTrue(st["app"]["neu"]); self.assertTrue(st["app"]["apk"]); self.assertEqual(st["app"]["fassung"], "0.9.7")
      self.assertFalse(U.api_stand("0.9.8")["app"]["neu"])          # App schon neuer / app already newer
      self.assertEqual(U.apk_pfad(), p)

   def test_falsche_groesse_und_fremder_server(self):
      """Größenfehler und fremde Server werden abgelehnt. / size mismatch and foreign hosts are refused."""
      U.einwilligen(True)
      with self.assertRaises(ValueError):
         U.herunterladen({"teil": "app", "name": "a.apk", "url": self.basis + "/dl/apk", "groesse": 7},
                         tempfile.mkdtemp())
      with self.assertRaises(ValueError):
         U.herunterladen({"teil": "app", "name": "a.apk", "url": "https://example.org/a.apk"}, tempfile.mkdtemp())

   def test_netzfehler_still(self):
      """Server nicht erreichbar → Ergebnis mit Fehler, keine Ausnahme. / unreachable → error result, no exception."""
      U.einwilligen(True)
      alt = os.environ[U.UMGEBUNG_URL]
      os.environ[U.UMGEBUNG_URL] = "http://127.0.0.1:9/releases"
      try:
         erg = U.pruefen()
      finally:
         os.environ[U.UMGEBUNG_URL] = alt
      self.assertFalse(erg["ok"]); self.assertTrue(erg["fehler"])

   def test_fassungsvergleich(self):
      """Vergleicht Fassungsnummern: 0.9 gleich 0.9.0, 0.10 größer als 0.9.9. / compares versions: 0.9 equals 0.9.0, 0.10 is greater than 0.9.9."""
      self.assertFalse(U.neuer("0.9", "0.9.0")); self.assertTrue(U.neuer("0.10", "0.9.9"))
      self.assertTrue(U.neuer("v1.0", "0.9.2")); self.assertFalse(U.neuer("0.9.1", "0.9.2"))


class UeberTest(unittest.TestCase):
   """Über-Inhalt mit Dank und Ursprung. / about content with thanks and origin."""

   def test_daten(self):
      """Prüft Links, Dank und Prüfstand in beiden Sprachen. / checks links, thanks and test status in both languages."""
      from pyalc7t import ueber
      for sp in ("de", "en"):
         d = ueber.daten(sp)
         urls = [l["url"] for l in d["links"]]
         self.assertIn("https://www.franksteinberg.de/fstAlt/alc7t.html", urls)
         self.assertIn("https://github.com/bug400/pyalc7t", urls)
         self.assertIn("Siebold", d["dank"]); self.assertIn("Steinberg", d["dank"])
         stufen = {p["schluessel"]: p["stufe"] for p in d["pruefstand"]}
         self.assertEqual(stufen["alc7000"], "echt"); self.assertEqual(stufen["alc8500-2"], "emulator")
      self.assertIn("franksteinberg", ueber.html_text("en"))


class ErststartTest(unittest.TestCase):
   """Rückfrage vor dem ersten Start mit nicht erprobtem Treiber. / question before the first start."""

   def test_erststart(self):
      """Nötig für ungetestete, nicht für ALC 7000; gemerkt je Gerät. / needed for untested, not for ALC 7000."""
      from pyalc7t import treiberdatei, sammlungen
      alle = {b.schluessel: b for b in treiberdatei.alle(True)[0]}
      self.assertFalse(sammlungen.erststart_noetig(alle["alc7000"], "X"))
      b = alle["alc8500-2"]
      self.assertTrue(sammlungen.erststart_noetig(b, "SN1"))
      sammlungen.erststart_merken(b, "SN1")
      self.assertFalse(sammlungen.erststart_noetig(b, "SN1"))
      self.assertTrue(sammlungen.erststart_noetig(b, "SN2"))


class KurzmeldungTest(unittest.TestCase):
   """Treibertest als ein Text ohne persönliche Daten. / driver test as one text without personal data."""

   def test_kurzmeldung(self):
      """Enthält Gerät, Firmware, Fassung, Zählung; keine Seriennummer. / contains device, firmware, counts."""
      from pyalc7t import treibertest as TT
      d = {"treiber": {"schluessel": "alc8500-2", "name": "ALC 8500-2 Expert", "status": "ungeprüft", "hash": "abc"},
           "app": {"name": "Mathias Akku-Werkzeug", "version": "0.9.2"}, "datum": "2026-12-26",
           "geraet": {"kennung": "b", "firmware": "2.06", "seriennummer_hash": "h"},
           "feld": [{"id": "u1", "name": "Spannung", "deutung": "1,2 V", "befehl": "m", "urteil": "ok",
                     "roh_rx": "02 41 03"}, {"id": "u2", "name": "Strom", "deutung": "", "befehl": "m",
                                             "urteil": "falsch", "bemerkung": "zu hoch"}]}
      t = TT.kurzmeldung(d)
      for s in ("ALC 8500-2 Expert", "2.06", "0.9.2", "ok 1", "falsch/wrong 1", "02 41 03"):
         self.assertIn(s, t)


class OberflaecheTest(unittest.TestCase):
   """Baut die neuen Fenster unsichtbar auf, damit Fehler beim Aufbau auffallen. / builds the new windows invisibly so that construction errors show up."""

   def test_dialoge(self):
      """Update-Fenster und Über-Fenster lassen sich aufbauen. / update and about windows can be built."""
      os.environ["QT_QPA_PLATFORM"] = "offscreen"
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import updatepruefung_dialog as UD
      d = UD.UpdateDialog()
      self.assertFalse(d.auto.isEnabled())                 # ohne Einwilligung / without consent
      self.assertEqual(len(d.teile), len(U.SCHLUESSEL))
      d.close()
      from pyalc7t.alcwidgets import cls_AboutWindow
      w = cls_AboutWindow("1.1.1")
      self.assertIn("pyalc7t", w.view.text()); self.assertIn("franksteinberg", w.view.text())
      w.close()
      app.processEvents()


if __name__ == "__main__":
   unittest.main()
