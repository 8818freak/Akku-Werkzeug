# -*- coding: utf-8 -*-
"""
test_upgrade092.py – Mac-App 0.9.2: Upgrade-Test. Ein künstlicher Datenstand der Fassung 0.9.1
(tests/daten/upgrade_0.9.1/, erzeugt mit werkzeuge/upgrade_vorlage_erzeugen.py aus dem 0.9.1-Quelltext, nur
erfundene Werte) wird in ein frisches Scratch-HOME gelegt; dann startet die neue Fassung darauf (Hauptprogramm
offscreen und Dienst mit --pruefen). Geprüft wird, daß Einstellungen, Schnittstellen, Akkudatenbank, Gerätenamen und
Druckervorwahl erhalten bleiben bzw. richtig umgewandelt werden und nichts zurückgesetzt wird. Dazu der Pi-Paketweg:
Daten liegen getrennt vom Programm, Einstellungen in /etc sind conffiles (dpkg ersetzt sie beim Update nicht).
test_upgrade092.py – Mac app 0.9.2: upgrade test. An artificial data state of version 0.9.1 is put into a fresh
scratch HOME; the new version then starts on it (main program offscreen and service with --pruefen). Checks that
settings, interfaces, battery database, device names and printer preselection survive or are converted correctly
and nothing is reset. Plus the Pi package path: data separate from the program, /etc settings are conffiles.
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
SRC = os.path.join(WURZEL, "src")
VORLAGE = os.path.join(HIER, "daten", "upgrade_0.9.1")
PAKET = os.path.join(WURZEL, "pi", "deb", "paket")


def _env(home):
   """Umgebung für Kindprozesse mit eigenem HOME. / environment for child processes with their own HOME."""
   return dict(os.environ, HOME=home, PYTHONPATH=SRC, QT_QPA_PLATFORM="offscreen")


def _daten_ordner(home):
   """Datenordner der neuen Fassung für ein gegebenes HOME. / data folder of the new version for a given HOME."""
   code = "from pyalc7t import plattform; print(plattform.daten_ordner())"
   p = subprocess.run([sys.executable, "-c", code], env=_env(home), capture_output=True, text=True, timeout=60)
   return p.stdout.strip().splitlines()[-1]


class Upgrade091(unittest.TestCase):
   """Neue Fassung auf altem Datenstand. / new version on an old data state."""

   @classmethod
   def setUpClass(cls):
      """Datenstand kopieren, Hauptprogramm und Dienst starten. / copy the data state, start program and service."""
      cls.home = tempfile.mkdtemp(prefix="upgrade092-")
      cls.daten = _daten_ordner(cls.home)
      os.makedirs(os.path.dirname(cls.daten), exist_ok=True)
      shutil.copytree(VORLAGE, cls.daten)
      cls.vorher = {}
      for n in os.listdir(cls.daten):
         with open(os.path.join(cls.daten, n), "rb") as f:
            cls.vorher[n] = f.read()
      env = _env(cls.home)
      p = subprocess.run([sys.executable, "-u", os.path.join(HIER, "hilfe_upgrade092.py")], env=env,
                         capture_output=True, text=True, timeout=120)
      cls.aus_main = p.stdout + p.stderr
      toml = os.path.join(cls.home, "Dienst.toml")
      start = os.path.join(SRC, "start.py")
      subprocess.run([sys.executable, start, "--dienst", "--beispiel", toml], env=env, capture_output=True,
                     timeout=120)
      p = subprocess.run([sys.executable, start, "--dienst", "--config", toml, "--pruefen"], env=env,
                         capture_output=True, text=True, timeout=120)
      cls.rc_dienst, cls.aus_dienst = p.returncode, p.stdout + p.stderr

   @classmethod
   def tearDownClass(cls):
      """Scratch-HOME entfernen. / remove the scratch HOME."""
      shutil.rmtree(cls.home, ignore_errors=True)

   def test_programm_startet(self):
      """Hauptprogramm startet auf dem alten Stand und endet regulär. / main program starts and ends normally."""
      self.assertIn("GESTARTET", self.aus_main, self.aus_main[-2000:])
      self.assertNotIn("Traceback", self.aus_main, self.aus_main[-3000:])

   def test_dienst_pruefen(self):
      """Dienst --pruefen ist mit dem alten Stand in Ordnung. / service --pruefen is fine with the old state."""
      self.assertEqual(self.rc_dienst, 0, self.aus_dienst[-2000:])

   def test_einstellungen_erhalten(self):
      """Alle alten Einstellungen sind noch da, mit gleichem Wert. / all old settings are still there, same value."""
      alt = json.loads(self.vorher["pyalc7t1"])
      with open(os.path.join(self.daten, "pyalc7t1"), encoding="utf-8") as f:
         neu = json.load(f)
      for k in ("pyalc7t_sprache", "pyalc7t_etikett_lp_drucker", "pyalc7t_etikett_bauform", "pyalc7t_workdir"):
         self.assertEqual(neu.get(k), alt[k], k)
      # DE: Geräteliste: Modell, Port und Name bleiben. / EN: device list: model, port and name stay.
      g = [(x.get("modell"), x.get("port"), x.get("name")) for x in neu.get("pyalc7t_geraete", [])]
      self.assertIn(("alc7000", "/dev/upgrade-test", "Werkbank links"), g)

   def test_druckervorwahl(self):
      """Etiketten-Vorwahl bleibt der zuletzt benutzte Etikettendrucker, nicht der Standarddrucker.
      label preselection stays the last used label printer, not the default printer."""
      code = ("from pyalc7t.alcconfig import ALCCONFIG; from pyalc7t import alccore, drucken;"
              "ALCCONFIG.open('pyalc7t', alccore.CONFIG_VERSION, '');"
              "l=[dict(name='Buero_A4', standard=True, dymo=False, profil=''),"
              "dict(name='Test_Etikettendrucker_11353', standard=False, dymo=True, profil='dymo')];"
              "print(drucken.etikettendrucker_vorwahl(l))")
      p = subprocess.run([sys.executable, "-c", code], env=_env(self.home), capture_output=True, text=True,
                         timeout=60)
      self.assertEqual((p.stdout.strip().splitlines() or [""])[-1], "Test_Etikettendrucker_11353", p.stderr[-1500:])

   def test_schnittstellen_erhalten(self):
      """Einwilligung, HTTP-Schalter, Token, Port und MQTT bleiben. / consent, switches, token, port and MQTT stay."""
      alt = tomllib.loads(self.vorher["Schnittstellen.toml"].decode("utf-8"))
      with open(os.path.join(self.daten, "Schnittstellen.toml"), "rb") as f:
         neu = tomllib.load(f)
      self.assertEqual(neu["einwilligung"], alt["einwilligung"])
      for bereich in ("http", "mqtt"):
         for k, v in alt[bereich].items():
            self.assertEqual(neu[bereich].get(k), v, "%s.%s" % (bereich, k))

   def test_datenbank_erhalten(self):
      """Akkus, Vorgang und Logbuch sind noch da. / batteries, operation and log entry are still there."""
      c = sqlite3.connect(os.path.join(self.daten, "akkus.sqlite"))
      try:
         akkus = dict(c.execute("SELECT nummer, bezeichnung FROM akkus WHERE nummer LIKE 'U-%'").fetchall())
         self.assertEqual(akkus, {"U-001": "Upgrade-Testakku eins", "U-002": "Upgrade-Testakku zwei"})
         self.assertEqual(c.execute("SELECT notiz FROM akkus WHERE nummer='U-001'").fetchone()[0],
                          "Notiz bleibt erhalten")
         self.assertEqual(c.execute("SELECT geladen FROM vorgaenge WHERE nummer='U-001'").fetchone()[0], 1234.5)
         self.assertGreaterEqual(c.execute("SELECT COUNT(*) FROM logbuch").fetchone()[0], 1)
      finally:
         c.close()

   def test_geraetename_erhalten(self):
      """Gemerktes Gerät behält Namen und Port (Umwandlung ohne Verlust). / remembered device keeps name and port."""
      with open(os.path.join(self.daten, "Geraete.json"), encoding="utf-8") as f:
         text = json.dumps(json.load(f), ensure_ascii=False)
      self.assertIn("Werkbank links", text)
      self.assertIn("/dev/upgrade-test", text)


class PiPaket(unittest.TestCase):
   """Pi-Paketweg: Programm und Daten getrennt, Einstellungen als conffiles. / Pi package path."""

   def setUp(self):
      """Ohne Pi-Paketordner überspringen. / skip without the Pi package folder."""
      if not os.path.isdir(PAKET):
         self.skipTest("kein Pi-Paketordner / no Pi package folder")

   def test_etc_sind_conffiles(self):
      """Jede Datei unter /etc steht in DEBIAN/conffiles (dpkg ersetzt geänderte Einstellungen nicht stillschweigend).
      every file under /etc is listed in DEBIAN/conffiles."""
      with open(os.path.join(PAKET, "DEBIAN", "conffiles"), encoding="utf-8") as f:
         conf = {z.strip() for z in f if z.strip()}
      for wurzel, _o, dateien in os.walk(os.path.join(PAKET, "etc")):
         for d in dateien:
            self.assertIn("/" + os.path.relpath(os.path.join(wurzel, d), PAKET), conf)

   def test_daten_getrennt_und_nur_bei_purge_geloescht(self):
      """Das Paket liefert nichts nach /var/lib; der Dienst nutzt dort eigene Datenordner; gelöscht wird nur bei purge.
      the package ships nothing into /var/lib; data is removed only on purge."""
      self.assertFalse(os.path.exists(os.path.join(PAKET, "var")))
      with open(os.path.join(PAKET, "usr", "lib", "systemd", "system", "akkuwerkzeug.service"), encoding="utf-8") as f:
         dienst = f.read()
      self.assertIn("XDG_DATA_HOME=/var/lib/akkuwerkzeug", dienst)
      with open(os.path.join(PAKET, "DEBIAN", "postrm"), encoding="utf-8") as f:
         postrm = f.read()
      vor_purge = postrm.split('"purge"')[0]
      self.assertNotIn("rm -rf /var/lib/akkuwerkzeug", vor_purge)
      for n in ("postinst", "prerm"):
         with open(os.path.join(PAKET, "DEBIAN", n), encoding="utf-8") as f:
            self.assertNotIn("rm -rf", f.read(), n)


if __name__ == "__main__":
   unittest.main()
