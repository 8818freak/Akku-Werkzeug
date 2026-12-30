# -*- coding: utf-8 -*-
"""
test_piupdate093.py – Mac-App 0.9.3: Pi-Update 0.9.0 → aktuell ohne neue SD-Karte (ohne root, ohne echten Pi).
test_piupdate093.py – Mac app 0.9.3: Pi update 0.9.0 → current without a new SD card (no root, no real Pi).

DE: Ein Scratch-Ordner spielt das Wurzelverzeichnis des Pi. dpkg und systemd sind Attrappen: Die dpkg-Attrappe packt
    das echte .deb aus (conffiles wie --force-confold), führt das echte preinst aus und führt eine kleine
    dpkg-Datenbank; die systemd-Attrappe startet den echten Dienst aus dem ausgepackten Paket (start.py --dienst
    --einrichtung) auf einem freien Port auf dem künstlichen 0.9.0-Datenstand (tests/daten/upgrade_0.9.0, erzeugt
    mit werkzeuge/upgrade_vorlage_pi_erzeugen.py aus dem 0.9.0-Quelltext – nur erfundene Werte). Das alte Programm
    ist das echte akkuwerkzeug_0.9.0-1_all.deb (fehlt es, werden diese Teile übersprungen); das neue wird aus dem
    Quelltext gebaut (pi/deb/bauen.py). Signiert wird mit einem Testschlüssel. Kein echtes Netz: Die Updatesuche
    spricht mit einem lokalen Testserver.
EN: a scratch folder plays the Pi's root. dpkg and systemd are fakes: the dpkg fake unpacks the real .deb (conffiles
    like --force-confold), runs the real preinst and keeps a small dpkg database; the systemd fake starts the real
    service from the unpacked package on a free port on the artificial 0.9.0 data state. The old program is the real
    0.9.0 .deb (skipped if missing); the new one is built from source. Signed with a test key. No real network.
Lizenz / licence: GPL v2 oder später / GPL v2 or later.
"""
import glob
import hashlib
import http.server
import io
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tomllib
import unittest
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
   raise SystemExit("Test nur mit HOME im Scratch-Ordner / test only with a scratch HOME")

from pyalc7t import piaktualisierung as PA, signatur as SG, einrichtung as E, updatepruefung as U  # noqa: E402
from pyalc7t import httpdienst as H, zustand as Z  # noqa: E402
from pyalc7t.alccore import MAC_VERSION  # noqa: E402

VORLAGE = os.path.join(HIER, "daten", "upgrade_0.9.0")
PAKET = os.path.join(WURZEL, "pi", "deb", "paket")
TESTSCHLUESSEL = bytes(range(1, 33))
TEST_PK = SG.oeffentlich(TESTSCHLUESSEL)


def _alt_deb():
   """Das echte 0.9.0-Paket (Umgebung AKKU_DEB_090, Projekt oder Hauptprojekt neben dem Worktree) oder None.
   the real 0.9.0 package (environment, project or main project next to the worktree) or None."""
   for p in [os.environ.get("AKKU_DEB_090", "")] + \
           glob.glob(os.path.join(WURZEL, "pi", "deb", "ausgabe", "akkuwerkzeug_0.9.0-1_all.deb")) + \
           glob.glob(os.path.join(WURZEL, "..", "..", "ALC7000-Mac", "pi", "deb", "ausgabe",
                                  "akkuwerkzeug_0.9.0-1_all.deb")):
      if p and os.path.isfile(p):
         return os.path.abspath(p)
   return None


def _freier_port():
   """Freier TCP-Port auf 127.0.0.1 (nie 8657). / free TCP port on 127.0.0.1 (never 8657)."""
   s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close()
   return p


def _md5(pfad):
   with open(pfad, "rb") as f:
      return hashlib.md5(f.read()).hexdigest()


# =========================================================================== Attrappen / fakes
class System(object):
   """Künstliches Pi-Wurzelverzeichnis mit dpkg- und systemd-Attrappe. / artificial Pi root with dpkg/systemd fakes."""

   def __init__(self, wurzel, home):
      self.w = wurzel
      self.home = home
      self.prozess = None
      self.kaputt_fuer = None          # Fassung, deren Dienst nicht hochkommt / version whose service fails
      self.aufrufe = []
      self.orte = PA.Orte(wurzel)
      os.makedirs(self.orte.dpkg + "/info", exist_ok=True)
      os.makedirs(self.orte.daten + "/daten", exist_ok=True)
      os.makedirs(self.orte.daten + "/aktualisierung", exist_ok=True)
      os.makedirs(self.orte.ablage + "/sicherungen", exist_ok=True)
      os.makedirs(self.orte.ablage + "/pakete", exist_ok=True)
      # DE: Der Dienst sucht seine Daten (Mac) unter HOME/Library/Application Support/pyalc7t → Verweis auf die
      #     Pi-Datenablage. / EN: the service looks for data under HOME/Library/… → link to the Pi data folder.
      lib = os.path.join(home, "Library", "Application Support")
      os.makedirs(lib, exist_ok=True)
      os.makedirs(self.daten, exist_ok=True)
      if not os.path.lexists(os.path.join(lib, "pyalc7t")):
         os.symlink(self.daten, os.path.join(lib, "pyalc7t"))

   @property
   def daten(self):
      return self.orte.daten + "/daten/pyalc7t"

   # ------------------------------------------------------------------ dpkg
   def fassung(self):
      """Installierte Fassung laut Attrappen-Datenbank. / installed version per the fake database."""
      try:
         with open(self.orte.dpkg + "/status", encoding="utf-8") as f:
            d = PA._felder(f.read())
         return d.get("Version", "") if "installed" in d.get("Status", "") else ""
      except OSError:
         return ""

   def dpkg_i(self, deb, umgebung=None):
      """Wie dpkg -i --force-confold: preinst, auspacken, conffiles behalten, Altes entfernen, Datenbank.
      like dpkg -i --force-confold: preinst, unpack, keep conffiles, remove old files, database."""
      info = PA.deb_lesen(deb, mit_daten=True)
      f = info["felder"]
      alt = self.fassung()
      aus = []
      if "preinst" in info["skripte"]:
         p = os.path.join(self.w, "preinst.tmp")
         with open(p, "wb") as q:
            q.write(info["skripte"]["preinst"])
         args = ["upgrade", alt, f["Version"]] if alt else ["install"]
         env = dict(os.environ, AKKUWERKZEUG_WURZEL=self.w, **(umgebung or {}))
         r = subprocess.run(["sh", p] + args, capture_output=True, text=True, env=env, timeout=120)
         aus.append(r.stdout + r.stderr)
         if r.returncode != 0:
            return 1, "preinst: " + "".join(aus)
      try:
         with open(self.orte.dpkg + "/info/akkuwerkzeug.md5conf.json", encoding="utf-8") as q:
            conf_alt = json.load(q)
      except OSError:
         conf_alt = {}
      try:
         with open(self.orte.dpkg + "/info/akkuwerkzeug.list", encoding="utf-8") as q:
            liste_alt = {z.strip() for z in q if z.strip()}
      except OSError:
         liste_alt = set()
      neu_liste, conf_neu = [], {}
      with tarfile.open(fileobj=io.BytesIO(info["daten"])) as t:
         for m in t.getmembers():
            rel = "/" + m.name.lstrip("./") if m.name not in (".", "./") else "/."
            if rel == "/.":
               continue
            ziel = self.w + rel
            neu_liste.append(rel)
            if m.isdir():
               os.makedirs(ziel, exist_ok=True)
               continue
            daten = t.extractfile(m).read() if m.isfile() else b""
            if rel in info["conffiles"]:
               conf_neu[rel] = hashlib.md5(daten).hexdigest()
               if os.path.exists(ziel) and _md5(ziel) != conf_alt.get(rel, ""):
                  aus.append("conffile %s geändert – behalten" % rel)
                  continue
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            if m.issym():
               if os.path.lexists(ziel):
                  os.unlink(ziel)
               os.symlink(m.linkname, ziel)
               continue
            if os.path.lexists(ziel):
               os.unlink(ziel)
            with open(ziel, "wb") as q:
               q.write(daten)
            os.chmod(ziel, m.mode & 0o777)
      for rel in sorted(liste_alt - set(neu_liste), reverse=True):
         p = self.w + rel
         if os.path.isfile(p) and rel not in info["conffiles"]:
            os.unlink(p)
      with open(self.orte.dpkg + "/info/akkuwerkzeug.list", "w", encoding="utf-8") as q:
         q.write("/.\n" + "\n".join(neu_liste) + "\n")
      with open(self.orte.dpkg + "/info/akkuwerkzeug.md5conf.json", "w", encoding="utf-8") as q:
         json.dump(conf_neu, q)
      with open(self.orte.dpkg + "/info/akkuwerkzeug.conffiles", "w", encoding="utf-8") as q:
         q.write("\n".join(info["conffiles"]) + "\n")
      for n in ("preinst", "postinst", "prerm", "postrm", "md5sums"):
         p = self.orte.dpkg + "/info/akkuwerkzeug." + n
         if n in info["skripte"]:
            with open(p, "wb") as q:
               q.write(info["skripte"][n])
         elif os.path.exists(p):
            os.unlink(p)
      felder = dict(f)
      block = "Package: %s\nStatus: install ok installed\n" % f["Package"] + "".join(
         "%s: %s\n" % (k, v) for k, v in felder.items() if k != "Package")
      with open(self.orte.dpkg + "/status", "w", encoding="utf-8") as q:
         q.write(block + "\n")
      return 0, "".join(aus) + "\nentpackt %s" % f["Version"]

   # ------------------------------------------------------------------ systemd
   def laeuft(self):
      return self.prozess is not None and self.prozess.poll() is None

   def starten(self):
      """Startet den Dienst aus dem ausgepackten Paket (wie akkuwerkzeug-dienst). / starts the unpacked service."""
      if self.laeuft():
         return
      start = self.w + "/usr/lib/akkuwerkzeug/start.py"
      self.log = log = open(os.path.join(self.w, "dienst.log"), "a")
      if self.kaputt_fuer and self.fassung() == self.kaputt_fuer:
         befehl = [sys.executable, "-c", "import sys; sys.exit(3)"]
      else:
         befehl = [sys.executable, "-X", "utf8", start, "--dienst", "--einrichtung", "--config",
                   os.path.join(self.daten, "Dienst.toml")]
      env = dict(os.environ, HOME=self.home, AKKUWERKZEUG_OHNE_QT="1", PYTHONDONTWRITEBYTECODE="1",
                 PYTHONPATH="", QT_QPA_PLATFORM="offscreen")
      self.prozess = subprocess.Popen(befehl, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=self.w)

   def anhalten(self):
      """Hält den Dienst an (SIGTERM, sonst kill). / stops the service (SIGTERM, else kill)."""
      if self.laeuft():
         self.prozess.terminate()
         try:
            self.prozess.wait(15)
         except subprocess.TimeoutExpired:
            self.prozess.kill(); self.prozess.wait(5)
      if self.prozess is not None:
         self.log.close()
      self.prozess = None

   def ausfuehren(self, befehl, umgebung=None, zeit=900):
      """Befehls-Attrappe für den Helfer. / command fake for the helper."""
      self.aufrufe.append(list(befehl))
      if befehl[0] == "dpkg-query":
         v = self.fassung()
         return (0, v) if v else (1, "nicht installiert")
      if befehl[0] == "dpkg":
         return self.dpkg_i(befehl[-1], umgebung)
      if befehl[0] == "systemctl":
         a = befehl[1]
         if a == "stop":
            self.anhalten()
         elif a in ("start", "restart"):
            if a == "restart":
               self.anhalten()
            self.starten()
         elif a == "is-active":
            return (0, "active") if self.laeuft() else (3, "inactive")
         return 0, ""
      return 127, "unbekannt"

   def datenstand_einspielen(self, port):
      """Den 0.9.0-Datenstand und die geänderte pi.conf einlegen; Port auf einen freien Port.
      put in the 0.9.0 data state and the changed pi.conf; port set to a free port."""
      for n in os.listdir(os.path.join(VORLAGE, "pyalc7t")):
         shutil.copy2(os.path.join(VORLAGE, "pyalc7t", n), os.path.join(self.daten, n))
      p = os.path.join(self.daten, "Dienst.toml")
      with open(p, encoding="utf-8") as f:
         text = f.read().replace("port = 8657", "port = %d" % port)
      with open(p, "w", encoding="utf-8") as f:
         f.write(text)
      os.makedirs(self.orte.etc, exist_ok=True)
      shutil.copy2(os.path.join(VORLAGE, "etc", "pi.conf"), os.path.join(self.orte.etc, "pi.conf"))


def _http_stand(port):
   """Wie PA._http_stand, nur mit kürzerer Wartezeit. / like PA._http_stand with a shorter timeout."""
   try:
      with urllib.request.urlopen("http://127.0.0.1:%d/api/v1/einrichtung/stand" % port, timeout=2) as a:
         return json.loads(a.read().decode("utf-8"))
   except Exception:          # noqa: BLE001
      return None


# =========================================================================== Bau einmal je Lauf / build once
class _Bau(object):
   """Baut das neue .deb (schwache Kompression) und die .akkuupdate-Datei einmal. / builds once."""
   deb = None
   update = None
   ordner = None

   @classmethod
   def holen(cls):
      if cls.deb:
         return cls
      cls.ordner = tempfile.mkdtemp(prefix="piupdate093-bau-")
      r = subprocess.run([sys.executable, os.path.join(WURZEL, "pi", "deb", "bauen.py"), "--ausgabe", cls.ordner,
                          "--xz-stufe", "0"], capture_output=True, text=True, timeout=600)
      assert r.returncode == 0, r.stdout + r.stderr
      cls.deb = glob.glob(os.path.join(cls.ordner, "akkuwerkzeug_*_all.deb"))[0]
      cls.update, cls.kopf = PA.akkuupdate_bauen(cls.deb, TESTSCHLUESSEL, cls.ordner)
      return cls


def _daten_lesen(daten):
   """Vergleichbarer Inhalt des Datenstands (Akkus, Vorgang, Benutzer, Sitzungen, Kopplung, Schnittstellen).
   comparable content of the data state."""
   c = sqlite3.connect(os.path.join(daten, "akkus.sqlite"))
   try:
      akkus = dict(c.execute("SELECT nummer, bezeichnung FROM akkus WHERE nummer LIKE 'P-%'").fetchall())
      notiz = c.execute("SELECT notiz FROM akkus WHERE nummer='P-001'").fetchone()[0]
      geladen = c.execute("SELECT geladen FROM vorgaenge WHERE nummer='P-001'").fetchone()[0]
   finally:
      c.close()
   with open(os.path.join(daten, "Konto.json"), encoding="utf-8") as f:
      konto = json.load(f)
   with open(os.path.join(daten, "Kopplungen.json"), encoding="utf-8") as f:
      kopplungen = json.load(f)
   with open(os.path.join(daten, "Dienst.toml"), "rb") as f:
      dienst = tomllib.load(f)
   return dict(akkus=akkus, notiz=notiz, geladen=geladen,
               benutzer=sorted((b.get("name"), b.get("rolle"), b.get("hash")) for b in konto["benutzer"]),
               # DE: nur dauerhafte Sitzungen (Kurzsitzungen laufen nach zwölf Stunden ab)
               # EN: persistent sessions only (short sessions expire after twelve hours)
               sitzungen=sorted(s.get("id") for s in konto.get("sitzungen", []) if s.get("dauerhaft")),
               fertig=konto.get("einrichtung_fertig"), kopplungen=kopplungen,
               mqtt=dienst.get("mqtt"), geraet=dienst.get("geraet"), token=dienst["http"].get("token"),
               einwilligung=dienst.get("einwilligung"))


# =========================================================================== Update-Durchläufe / update runs
class PiUpdate(unittest.TestCase):
   """0.9.0 installiert, Datenstand eingelegt, alter Dienst läuft; dann das Update. / 0.9.0 installed, then update."""

   @classmethod
   def setUpClass(cls):
      cls.alt = _alt_deb()
      if not cls.alt:
         raise unittest.SkipTest("akkuwerkzeug_0.9.0-1_all.deb nicht gefunden / not found (AKKU_DEB_090)")
      cls.bau = _Bau.holen()

   def setUp(self):
      self.w = tempfile.mkdtemp(prefix="piwurzel-")
      self.home = tempfile.mkdtemp(prefix="pihome-")
      self.sys = System(self.w, self.home)
      self.assertEqual(self.sys.dpkg_i(self.alt)[0], 0)
      self.assertEqual(self.sys.fassung(), "0.9.0-1")
      self.port = _freier_port()
      self.sys.datenstand_einspielen(self.port)
      self.vorher = _daten_lesen(self.sys.daten)
      self.sys.starten()
      ok = self._warten("0.9.0")
      # Mac-App 0.9.3.1: Portwettlauf im Gesamtlauf („Address already in use“) – einmal mit neuem Port wiederholen
      # 0.9.3.1: port race in the full run ("Address already in use") – retry once with a new port
      if not ok and "Address already in use" in self._log():
         self.sys.anhalten()
         self.port = _freier_port()
         self.sys.datenstand_einspielen(self.port)
         self.vorher = _daten_lesen(self.sys.daten)
         self.sys.starten()
         ok = self._warten("0.9.0")
      self.assertTrue(ok, self._log())

   def tearDown(self):
      self.sys.anhalten()
      shutil.rmtree(self.w, ignore_errors=True)
      shutil.rmtree(self.home, ignore_errors=True)
      for k in ("AKKUWERKZEUG_AKTUALISIEREN",):
         os.environ.pop(k, None)

   def _log(self):
      try:
         with open(os.path.join(self.w, "dienst.log"), encoding="utf-8", errors="replace") as f:
            return f.read()[-3000:]
      except OSError:
         return ""

   def _warten(self, fassung, s=40):
      """Wartet, bis die Webseite die Fassung meldet. / waits until the web page reports the version."""
      ende = time.monotonic() + s
      while time.monotonic() < ende:
         st = _http_stand(self.port)
         if st and PA.upstream(st.get("version")) == fassung:
            return True
         time.sleep(0.3)
      return False

   def _helfer(self, gesundheit_s=60):
      return PA.Helfer(self.sys.orte, ausfuehren=self.sys.ausfuehren, http_stand=_http_stand, schluessel=TEST_PK,
                       gesundheit_s=gesundheit_s, schlafen=lambda s: time.sleep(min(s, 0.5)))

   def _einrichtung(self):
      """Einrichtung des NEUEN Dienstes auf dem Pi-Datenstand, Helfer vorhanden. / setup object of the new service."""
      helfer = os.path.join(self.w, "usr", "lib", "akkuwerkzeug", "aktualisieren-test")
      open(helfer, "w").close()
      os.environ["AKKUWERKZEUG_AKTUALISIEREN"] = helfer
      e = E.Einrichtung(os.path.join(self.sys.daten, "Dienst.toml"))
      e.pi_orte = self.sys.orte
      os.environ["AKKUWERKZEUG_AKTUALISIERUNG_ORDNER"] = self.sys.orte.eingang
      self.addCleanup(os.environ.pop, "AKKUWERKZEUG_AKTUALISIERUNG_ORDNER", None)
      return e

   def _hochladen(self, e):
      """Upload über den Prüfweg des Dienstes (Prüfschlüssel = Testschlüssel). / upload through the service check."""
      # DE: Der prüfende Dienst ist auf dem Pi die installierte Fassung 0.9.0 / EN: the checking service is 0.9.0
      from pyalc7t import alccore
      alt, alt_v = SG.OEFFENTLICHER_SCHLUESSEL, alccore.MAC_VERSION
      SG.OEFFENTLICHER_SCHLUESSEL, alccore.MAC_VERSION = TEST_PK, "0.9.0"
      try:
         with open(self.bau.update, "rb") as f:
            roh = f.read()
         return e.aktualisierung_annehmen(io.BytesIO(roh), len(roh))
      finally:
         SG.OEFFENTLICHER_SCHLUESSEL, alccore.MAC_VERSION = alt, alt_v

   def _daten_gleich(self, nachher):
      """Alles aus dem 0.9.0-Datenstand ist noch da. / everything from the 0.9.0 data state is still there."""
      for k, v in self.vorher.items():
         if k == "mqtt":
            for kk, vv in v.items():
               self.assertEqual(nachher["mqtt"].get(kk), vv, "mqtt.%s" % kk)
         else:
            self.assertEqual(nachher[k], v, k)

   # ------------------------------------------------------------------ Weg 1: von Hand (0.9.0 hat noch keinen Helfer)
   def test_1_von_hand_mit_preinst_sicherung_und_rueckweg(self):
      """Update von Hand (apt/dpkg): preinst sichert selbst, Daten und pi.conf bleiben, der neue Dienst kommt auf
      den alten Daten hoch; danach „Zurück auf 0.9.0“ über die Einrichtungsseite mit genau dieser Sicherung.
      manual update: preinst backs up, data and pi.conf stay, the new service starts; then roll back via the page."""
      cache = self.w + "/var/cache/akkuwerkzeug"
      os.makedirs(cache)
      shutil.copy2(self.alt, cache)                     # wie das Abbild / like the image
      pi_conf = _md5(self.sys.orte.etc + "/pi.conf")
      self.sys.anhalten()                               # prerm von 0.9.0 / prerm of 0.9.0
      rc, aus = self.sys.dpkg_i(self.bau.deb)          # OHNE Helfer-Umgebung / WITHOUT helper environment
      self.assertEqual(rc, 0, aus)
      self.assertIn("Sicherung vor dem Update", aus)
      self.assertEqual(_md5(self.sys.orte.etc + "/pi.conf"), pi_conf)   # conffile bleibt / stays
      sich = glob.glob(self.sys.orte.sicherungen + "/*_von_Hand.json")
      self.assertEqual(len(sich), 1, aus)
      with open(sich[0], encoding="utf-8") as f:
         m = json.load(f)
      self.assertEqual((m["fassung"], m["aufbau"], m["paket_da"]), ("0.9.0-1", "wurzel", True))
      self.assertTrue(os.path.isfile(self.sys.orte.pakete + "/akkuwerkzeug_0.9.0-1_all.deb"))
      with tarfile.open(os.path.join(self.sys.orte.sicherungen, m["archiv"])) as t:
         namen = t.getnames()
      self.assertIn("var/lib/akkuwerkzeug/daten/pyalc7t/Konto.json", namen)
      self.assertIn("etc/akkuwerkzeug/pi.conf", namen)
      self.sys.starten()
      self.assertTrue(self._warten(MAC_VERSION), self._log())
      self._daten_gleich(_daten_lesen(self.sys.daten))
      # DE: Rückweg über die Einrichtungsseite / EN: roll back via the setup page
      e = self._einrichtung()
      st = e.aktualisierung_stand()
      self.assertEqual([x["id"] for x in st["sicherungen"]], [m["id"]])
      r = e.aktualisierung_zurueck(m["id"], "verwalter")
      self.assertTrue(r["ok"])
      with self.assertRaises(ValueError):                # zweiter Auftrag wartet nicht doppelt / no second order
         e.aktualisierung_zurueck(m["id"], "verwalter")
      self.assertEqual(self._helfer(40).ausfuehren(), 0, self._prot())
      self.assertEqual(self.sys.fassung(), "0.9.0-1")
      self.assertTrue(self._warten("0.9.0"), self._log())
      self._daten_gleich(_daten_lesen(self.sys.daten))
      st = e.aktualisierung_stand()
      self.assertEqual(st["lauf"]["ergebnis"], "ok")
      self.assertEqual(len(st["sicherungen"]), 2)        # „vor Rückweg“ dazu / plus "before roll-back"

   def _prot(self):
      try:
         with open(self.sys.orte.protokoll, encoding="utf-8") as f:
            return f.read()[-4000:]
      except OSError:
         return ""

   # ------------------------------------------------------------------ Weg 2: über die Einrichtungsseite
   def test_2_einrichtungsseite_erfolgreich(self):
      """Upload → prüfen → Auftrag → Helfer: Sicherung, altes Paket, einspielen, Gesundheit, Migrationsprotokoll.
      upload → check → order → helper: backup, old package, install, health, migration protocol."""
      cache = self.w + "/var/cache/akkuwerkzeug"
      os.makedirs(cache)
      shutil.copy2(self.alt, cache)
      e = self._einrichtung()
      r = self._hochladen(e)
      self.assertTrue(r["ok"]); self.assertIn("Jetzt einspielen", r["meldung"])
      st = e.aktualisierung_stand()
      self.assertEqual(st["bereit"]["version"], MAC_VERSION)
      self.assertFalse(os.path.exists(os.path.join(self.sys.orte.eingang, "auftrag.json")))   # nie selbsttätig
      e.aktualisierung_einspielen("verwalter")
      self.assertTrue(e.aktualisierung_stand()["auftrag_wartet"])
      self.assertEqual(self._helfer().ausfuehren(), 0, self._prot() + self._log())
      self.assertTrue(self.sys.fassung().startswith(MAC_VERSION))
      self.assertTrue(self._warten(MAC_VERSION), self._log())
      self._daten_gleich(_daten_lesen(self.sys.daten))
      st = e.aktualisierung_stand()
      self.assertEqual(st["lauf"]["ergebnis"], "ok", self._prot())
      self.assertIsNone(st["bereit"])                    # Eingang geleert / inbox emptied
      self.assertEqual(len(st["sicherungen"]), 1)
      self.assertTrue(st["sicherungen"][0]["paket_da"])
      self.assertTrue(os.path.isfile(self.sys.orte.pakete + "/akkuwerkzeug_0.9.0-1_all.deb"))
      prot = self._prot()
      for s in ("Signatur und Prüfsumme in Ordnung", "Sicherung", "Migration", "Gesundheitsprüfung: in Ordnung"):
         self.assertIn(s, prot)
      # DE: Sicherung enthält Zugänge und /etc / EN: backup holds credentials and /etc
      with tarfile.open(glob.glob(self.sys.orte.sicherungen + "/*.tar.gz")[0]) as t:
         namen = t.getnames()
      for n in ("daten/daten/pyalc7t/Konto.json", "daten/daten/pyalc7t/Kopplungen.json",
                "daten/daten/pyalc7t/Dienst.toml", "daten/daten/pyalc7t/akkus.sqlite", "etc/pi.conf"):
         self.assertIn(n, namen)
      self.assertFalse([n for n in namen if "aktualisierung" in n])     # Eingang nicht gesichert / inbox not
      self.assertIn(["systemctl", "stop", "akkuwerkzeug.service"], self.sys.aufrufe)

   def test_3_dienst_kommt_nicht_hoch_rueckweg_mit_nachbau(self):
      """Neuer Dienst startet nicht → selbsttätig zurück auf 0.9.0 samt Daten; ohne .deb im Cache wird das alte
      Paket aus den installierten Dateien nachgebaut. / new service fails → automatic roll-back; the old package is
      rebuilt from the installed files when no cached .deb exists."""
      e = self._einrichtung()
      self._hochladen(e)
      e.aktualisierung_einspielen("verwalter")
      self.sys.kaputt_fuer = _Bau.kopf["deb_version"]
      self.assertEqual(self._helfer(gesundheit_s=12).ausfuehren(), 1)
      self.assertEqual(self.sys.fassung(), "0.9.0-1", self._prot())
      self.assertTrue(self._warten("0.9.0"), self._log())
      self._daten_gleich(_daten_lesen(self.sys.daten))
      st = e.aktualisierung_stand()
      self.assertEqual(st["lauf"]["ergebnis"], "zurueckgestellt", self._prot())
      self.assertIn("nachgebaut", self._prot())
      self.assertTrue(os.path.isfile(self.sys.orte.etc + "/pi.conf"))
      self.assertTrue(os.path.isfile(self.w + "/usr/lib/akkuwerkzeug/start.py"))
      self.assertFalse(os.path.exists(self.w + "/usr/lib/akkuwerkzeug/aktualisieren"))   # 0.9.0 hat keinen

   def test_4_abgelehnt_ohne_aenderung(self):
      """Verfälschte Datei, Verweis-Tricks und unbekannte Aufträge: nichts wird angehalten oder eingespielt.
      tampered file, symlink tricks and unknown orders: nothing is stopped or installed."""
      e = self._einrichtung()
      self._hochladen(e)
      bereit = e.aktualisierung_stand()["bereit"]["datei"]
      with open(bereit, "r+b") as f:                    # nach der Prüfung verfälscht / tampered after the check
         f.seek(-10, 2); f.write(b"XXXXXXXXXX")
      e.aktualisierung_einspielen("verwalter")
      self.assertEqual(self._helfer().ausfuehren(), 1)
      st = e.aktualisierung_stand()
      self.assertEqual(st["lauf"]["ergebnis"], "abgelehnt")
      self.assertIn("Signatur", st["lauf"]["meldung"])
      self.assertEqual(self.sys.fassung(), "0.9.0-1")
      self.assertNotIn(["systemctl", "stop", "akkuwerkzeug.service"], self.sys.aufrufe)
      self.assertEqual(st["sicherungen"], [])
      # DE: Auftrag mit Pfad-Trick / EN: order with a path trick
      PA._json_schreiben(os.path.join(self.sys.orte.eingang, "auftrag.json"),
                         dict(art="einspielen", datei="../../../etc/x.akkuupdate"))
      self.assertEqual(self._helfer().ausfuehren(), 1)
      self.assertIn("ungültiger Dateiname", e.aktualisierung_stand()["lauf"]["meldung"])
      # DE: Datei als Verweis / EN: file as a symlink
      ziel = os.path.join(self.sys.orte.eingang, "akkuwerkzeug-9.akkuupdate")
      os.symlink(_Bau.update, ziel)
      PA._json_schreiben(os.path.join(self.sys.orte.eingang, "auftrag.json"),
                         dict(art="einspielen", datei="akkuwerkzeug-9.akkuupdate"))
      self.assertEqual(self._helfer().ausfuehren(), 1)
      PA._json_schreiben(os.path.join(self.sys.orte.eingang, "auftrag.json"), dict(art="rm -rf"))
      self.assertEqual(self._helfer().ausfuehren(), 1)
      self.assertEqual(self._helfer().ausfuehren(), 0)      # kein Auftrag → nichts / no order → nothing
      self.assertEqual(self.sys.fassung(), "0.9.0-1")
      self.assertTrue(self._warten("0.9.0", 5))


# =========================================================================== ohne altes Paket / without old package
class Pruefweg(unittest.TestCase):
   """Kopfprüfung, Eingang, Werkzeug und Paketinhalt (ohne Dienststart). / header check, inbox, tool, package."""

   def setUp(self):
      self.d = tempfile.mkdtemp(prefix="pipruef-")
      self.helfer = os.path.join(self.d, "aktualisieren")
      open(self.helfer, "w").close()
      os.environ["AKKUWERKZEUG_AKTUALISIEREN"] = self.helfer
      os.environ["AKKUWERKZEUG_AKTUALISIERUNG_ORDNER"] = os.path.join(self.d, "eingang")
      self.e = E.Einrichtung(os.path.join(self.d, "Dienst.toml"))
      self.e.pi_orte = PA.Orte(self.d)
      self.alt = SG.OEFFENTLICHER_SCHLUESSEL
      SG.OEFFENTLICHER_SCHLUESSEL = TEST_PK

   def tearDown(self):
      SG.OEFFENTLICHER_SCHLUESSEL = self.alt
      os.environ.pop("AKKUWERKZEUG_AKTUALISIEREN", None)
      os.environ.pop("AKKUWERKZEUG_AKTUALISIERUNG_ORDNER", None)
      shutil.rmtree(self.d, ignore_errors=True)

   def _laden(self, kopf, nutzlast=b"deb"):
      roh = SG.paket_bauen(TESTSCHLUESSEL, kopf, nutzlast)
      return self.e.aktualisierung_annehmen(io.BytesIO(roh), len(roh))

   def test_kopf(self):
      """Nur Pi-Pakete „akkuwerkzeug“ mit .deb, nur neuer, Mindestfassung beachtet. / Pi packages only, newer only."""
      gut = dict(paket="akkuwerkzeug", nutzlast="deb", plattform="pi", version="99.0.0", mindestens="0.9.0")
      self.assertTrue(self._laden(gut)["ok"])
      for falsch, wort in ((dict(gut, plattform="mac"), "Raspberry"), (dict(gut, paket="anderes"), "Raspberry"),
                           (dict(gut, version=MAC_VERSION), "nicht neuer"),
                           (dict(gut, mindestens="98.0.0"), "mindestens")):
         with self.assertRaises(ValueError) as c:
            self._laden(falsch)
         self.assertIn(wort, str(c.exception))
      # DE: ohne Helfer (Mac/Windows/alter Pi) wie bisher nur Signatur + Fassung / EN: without helper as before
      os.environ["AKKUWERKZEUG_AKTUALISIEREN"] = os.path.join(self.d, "fehlt")
      r = self._laden(dict(version="99.1.0", plattform="pi-arm64"))
      self.assertIn("von Hand", r["meldung"])
      with self.assertRaises(ValueError):
         self.e.aktualisierung_einspielen("x")

   def test_nur_eine_bereitgelegte_datei_und_verwerfen(self):
      """Neue Datei ersetzt die alte; Verwerfen leert den Eingang. / a new file replaces the old; discard empties."""
      gut = dict(paket="akkuwerkzeug", nutzlast="deb", plattform="pi", version="99.0.0")
      self._laden(gut); self._laden(dict(gut, version="99.0.1"))
      liste = [n for n in os.listdir(self.e.aktualisierung_ordner()) if n.endswith(".akkuupdate")]
      self.assertEqual(liste, ["akkuwerkzeug-99.0.1.akkuupdate"])
      self.assertTrue(self.e.aktualisierung_verwerfen()["ok"])
      self.assertIsNone(self.e.aktualisierung_stand()["bereit"])

   def test_sd_schonen_verhindert_auftrag(self):
      """Overlay-Wurzel („SD-Karte schonen“): Auftrag wird mit Grund abgelehnt. / overlay root: order refused."""
      self._laden(dict(paket="akkuwerkzeug", nutzlast="deb", plattform="pi", version="99.0.0"))
      os.makedirs(os.path.join(self.d, "proc"))
      with open(os.path.join(self.d, "proc", "mounts"), "w") as f:
         f.write("overlay / overlay rw 0 0\n")
      with self.assertRaises(ValueError) as c:
         self.e.aktualisierung_einspielen("x")
      self.assertIn("SD-Karte schonen", str(c.exception))
      self.assertTrue(self.e.aktualisierung_stand()["nur_lesen"])

   def test_werkzeug_und_paketinhalt(self):
      """akkuupdate_bauen.py baut und prüft; das .deb enthält preinst, Helfer (ausführbar) und Pfadeinheit.
      the tool builds and verifies; the .deb contains preinst, helper (executable) and path unit."""
      bau = _Bau.holen()
      k = os.path.join(self.d, "test.key")
      with open(k, "w") as f:
         f.write(TESTSCHLUESSEL.hex())
      os.chmod(k, 0o600)
      r = subprocess.run([sys.executable, os.path.join(WURZEL, "werkzeuge", "akkuupdate_bauen.py"), "--schluessel", k,
                          "--deb", bau.deb, "--ausgabe", self.d], capture_output=True, text=True, timeout=120)
      # DE: Testschlüssel paßt nicht zum eingebauten Prüfschlüssel → Rückgabe 1 mit klarer Warnung
      # EN: the test key does not match the built-in public key → exit 1 with a clear warning
      self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
      self.assertIn("ACHTUNG", r.stdout)
      datei = os.path.join(self.d, PA.ASSET_NAME % MAC_VERSION)
      kopf, _l = SG.paket_datei_pruefen(datei, TEST_PK)
      self.assertEqual((kopf["paket"], kopf["plattform"], kopf["nutzlast"], kopf["version"]),
                       ("akkuwerkzeug", "pi", "deb", MAC_VERSION))
      import re
      self.assertRegex(PA.ASSET_NAME % "0.9.3", PA.ASSET_MUSTER)
      self.assertRegex((PA.ASSET_NAME % "0.9.3").replace(" ", "."), PA.ASSET_MUSTER)
      self.assertIsNone(re.search(PA.ASSET_MUSTER, "Mathias Akku-Werkzeug Ver. 0.9.3 Mac.dmg"))
      info = PA.deb_lesen(bau.deb, mit_daten=True)
      self.assertIn("preinst", info["skripte"])
      with tarfile.open(fileobj=io.BytesIO(info["daten"])) as t:
         m = {x.name: x for x in t.getmembers()}
      self.assertEqual(m["./usr/lib/akkuwerkzeug/aktualisieren"].mode & 0o777, 0o755)
      for n in ("akkuwerkzeug-aktualisieren.path", "akkuwerkzeug-aktualisieren.service"):
         self.assertIn("./usr/lib/systemd/system/" + n, m)
      self.assertIn("./usr/lib/akkuwerkzeug/pyalc7t/piaktualisierung.py", m)

   def test_betreuerskripte(self):
      """Syntax ok; Daten nur bei purge gelöscht; Pfadeinheit an, beim Update nicht angehalten; Umgebung im Dienst.
      syntax ok; data deleted only on purge; path unit enabled, not stopped on upgrade; environment in the unit."""
      for n in ("preinst", "postinst", "prerm", "postrm"):
         p = os.path.join(PAKET, "DEBIAN", n)
         self.assertEqual(subprocess.run(["sh", "-n", p]).returncode, 0, n)
         with open(p, encoding="utf-8") as f:
            text = f.read()
         if n == "postrm":
            vor, nach = text.split('= "purge"')
            self.assertNotIn("rm -rf", vor)
            self.assertIn("rm -rf /var/lib/akkuwerkzeug-aktualisierung", nach)
         else:
            self.assertNotIn("rm -rf", text, n)
      with open(os.path.join(PAKET, "DEBIAN", "postinst"), encoding="utf-8") as f:
         self.assertIn("enable --now akkuwerkzeug-aktualisieren.path", f.read())
      with open(os.path.join(PAKET, "DEBIAN", "prerm"), encoding="utf-8") as f:
         prerm = f.read()
      self.assertIn("akkuwerkzeug-aktualisieren.path", prerm.split('"remove"')[1])
      self.assertNotIn("akkuwerkzeug-aktualisieren", prerm.split('"remove"')[0])
      with open(os.path.join(PAKET, "usr", "lib", "systemd", "system", "akkuwerkzeug.service"), encoding="utf-8") as f:
         self.assertIn("AKKUWERKZEUG_AKTUALISIERUNG_ORDNER=/var/lib/akkuwerkzeug/aktualisierung", f.read())

   def test_preinst_ohne_platz_bricht_ab(self):
      """Scheitert die Sicherung, bricht preinst ab (außer mit AKKUWERKZEUG_OHNE_SICHERUNG).
      if the backup fails, preinst stops (unless AKKUWERKZEUG_OHNE_SICHERUNG)."""
      w = os.path.join(self.d, "w")
      os.makedirs(w + "/var/lib/akkuwerkzeug/daten")
      os.makedirs(w + "/var/lib/akkuwerkzeug-aktualisierung/sicherungen")
      os.chmod(w + "/var/lib/akkuwerkzeug-aktualisierung/sicherungen", 0o500)       # nicht beschreibbar
      try:
         p = os.path.join(PAKET, "DEBIAN", "preinst")
         env = dict(os.environ, AKKUWERKZEUG_WURZEL=w)
         r = subprocess.run(["sh", p, "upgrade", "0.9.0-1", "0.9.3-1"], env=env, capture_output=True, text=True)
         self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
         self.assertIn("abgebrochen", r.stdout)
         env["AKKUWERKZEUG_OHNE_SICHERUNG"] = "1"
         r = subprocess.run(["sh", p, "upgrade", "0.9.0-1", "0.9.3-1"], env=env, capture_output=True, text=True)
         self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
         env.pop("AKKUWERKZEUG_OHNE_SICHERUNG"); env["AKKUWERKZEUG_SICHERUNG_GEMACHT"] = "1"
         r = subprocess.run(["sh", p, "upgrade", "0.9.0-1", "0.9.3-1"], env=env, capture_output=True, text=True)
         self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
      finally:
         os.chmod(w + "/var/lib/akkuwerkzeug-aktualisierung/sicherungen", 0o700)


# =========================================================================== Updatesuche / update search
class _Releases(http.server.BaseHTTPRequestHandler):
   """Spielt die GitHub-Releases-API samt Pi-Asset. / plays the GitHub releases API with a Pi asset."""
   inhalt = b""
   anfragen = []

   def log_message(self, *a):
      """Keine Ausgabe. / no output."""

   def do_GET(self):
      """Antwortet auf /releases und /dl/pi. / answers /releases and /dl/pi."""
      _Releases.anfragen.append(self.path)
      b = "http://127.0.0.1:%d" % self.server.server_address[1]
      if self.path.startswith("/releases"):
         roh = json.dumps([{"tag_name": "v99.0.0", "draft": False, "prerelease": True, "html_url": b + "/r", "assets": [
            {"name": "Mathias.Akku-Werkzeug.Ver.99.0.0.Mac.dmg", "size": 5, "browser_download_url": b + "/dl/mac"},
            {"name": "Mathias.Akku-Werkzeug.Ver.99.0.0.Pi.akkuupdate", "size": len(_Releases.inhalt),
             "browser_download_url": b + "/dl/pi"}]}]).encode()
      elif self.path == "/dl/pi":
         roh = _Releases.inhalt
      else:
         self.send_response(404); self.end_headers(); return
      self.send_response(200); self.send_header("Content-Length", str(len(roh))); self.end_headers()
      self.wfile.write(roh)


class Updatesuche(unittest.TestCase):
   """„Nach Updates suchen“ auf dem Pi: ab Werk aus, nur mit Einwilligung, Laden nur auf Knopfdruck, nie einspielen.
   update search on the Pi: off by default, consent only, download on request only, never installs."""

   @classmethod
   def setUpClass(cls):
      cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Releases)
      threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
      os.environ[U.UMGEBUNG_URL] = "http://127.0.0.1:%d/releases" % cls.srv.server_address[1]
      _Releases.inhalt = SG.paket_bauen(TESTSCHLUESSEL, dict(paket="akkuwerkzeug", nutzlast="deb", plattform="pi",
                                                             version="99.0.0"), b"deb-attrappe" * 100)

   @classmethod
   def tearDownClass(cls):
      cls.srv.shutdown()
      os.environ.pop(U.UMGEBUNG_URL, None)

   def setUp(self):
      self.d = tempfile.mkdtemp(prefix="pisuche-")
      self.helfer = os.path.join(self.d, "aktualisieren")
      open(self.helfer, "w").close()
      os.environ["AKKUWERKZEUG_AKTUALISIEREN"] = self.helfer
      os.environ["AKKUWERKZEUG_AKTUALISIERUNG_ORDNER"] = os.path.join(self.d, "eingang")
      self.e = E.Einrichtung(os.path.join(self.d, "Dienst.toml"))
      self.e.pi_orte = PA.Orte(self.d)
      try:
         os.remove(U._datei())
      except OSError:
         pass
      self.alt = SG.OEFFENTLICHER_SCHLUESSEL
      SG.OEFFENTLICHER_SCHLUESSEL = TEST_PK
      _Releases.anfragen.clear()

   def tearDown(self):
      SG.OEFFENTLICHER_SCHLUESSEL = self.alt
      os.environ.pop("AKKUWERKZEUG_AKTUALISIEREN", None)
      os.environ.pop("AKKUWERKZEUG_AKTUALISIERUNG_ORDNER", None)
      shutil.rmtree(self.d, ignore_errors=True)

   def test_ab_werk_aus(self):
      """Ohne Einwilligung keine Anfrage, auch nicht bei „Jetzt suchen“ oder der Automatik. / no request without consent."""
      st = self.e.aktualisierung_stand()["suche"]
      self.assertFalse(st["einwilligung"]); self.assertFalse(st["automatisch"])
      with self.assertRaises(ValueError):
         self.e.suche_jetzt()
      with self.assertRaises(ValueError):
         self.e.suche_laden()
      self.assertFalse(self.e.automatik_tick())
      with self.assertRaises(ValueError):
         self.e.suche_einstellen(dict(automatisch=True))
      self.assertEqual(_Releases.anfragen, [])

   def test_suchen_laden_pruefen_nie_einspielen(self):
      """Suchen findet das Pi-Asset, Laden legt es nach Prüfung bereit, ein Auftrag entsteht nicht.
      the search finds the Pi asset, downloading stages it after checking, no order is created."""
      self.assertTrue(self.e.suche_einstellen(dict(einwilligung=True))["einwilligung"])
      r = self.e.suche_jetzt()
      self.assertTrue(r["ok"]); self.assertIn("99.0.0", r["meldung"])
      self.assertEqual(_Releases.anfragen, ["/releases"])
      st = self.e.aktualisierung_stand()["suche"]
      self.assertTrue(st["neu"]); self.assertTrue(st["paket"]["name"].endswith("Pi.akkuupdate"))
      r = self.e.suche_laden()
      self.assertEqual(r["version"], "99.0.0")
      st = self.e.aktualisierung_stand()
      self.assertEqual(st["bereit"]["version"], "99.0.0")
      self.assertFalse(st["auftrag_wartet"])
      self.assertFalse(os.path.exists(os.path.join(self.d, "eingang", "auftrag.json")))
      # DE: Automatik: erst mit Schalter, dann höchstens alle zehn Minuten / EN: automatic only when switched on
      self.e.suche_einstellen(dict(automatisch=True))
      d = U.lesen(); d["letzte_pruefung"] = "2000-01-01T00:00:00"; U.schreiben(d)
      self.e._automatik_zuletzt = -1e9
      self.assertTrue(self.e.automatik_tick())
      self.assertFalse(self.e.automatik_tick())
      for _ in range(50):                                   # Hintergrundsuche abwarten / wait for the search
         if U.lesen()["letzte_pruefung"] != "2000-01-01T00:00:00":
            break
         time.sleep(0.1)
      self.assertEqual(_Releases.anfragen.count("/releases"), 2)
      self.e.suche_einstellen(dict(einwilligung=False))
      self.assertFalse(U.lesen()["automatisch"])

   def test_verfaelschter_download_wird_abgelehnt(self):
      """Ein verändertes Asset fällt bei der Signaturprüfung durch und wird nicht bereitgelegt.
      a modified asset fails the signature check and is not staged."""
      alt = _Releases.inhalt
      _Releases.inhalt = alt[:-1] + bytes([alt[-1] ^ 1])
      try:
         self.e.suche_einstellen(dict(einwilligung=True))
         self.e.suche_jetzt()
         with self.assertRaises(ValueError):
            self.e.suche_laden()
         self.assertIsNone(self.e.aktualisierung_stand()["bereit"])
      finally:
         _Releases.inhalt = alt


# =========================================================================== Rechte / rights (HTTP)
class Rechte(unittest.TestCase):
   """Nur mit dem Recht „aktualisieren“. / only with the right "aktualisieren"."""

   def setUp(self):
      self.d = tempfile.mkdtemp(prefix="pirechte-")
      os.environ["AKKUWERKZEUG_AKTUALISIERUNG_ORDNER"] = os.path.join(self.d, "eingang")
      self.e = E.Einrichtung(os.path.join(self.d, "Dienst.toml"))
      self.e.pi_orte = PA.Orte(self.d)
      try:
         os.remove(U._datei())
      except OSError:
         pass
      self.e.konfig_schreiben(self.e.grundkonfig())
      self.e.passwort_erst("verwalter-kennwort-1", "chef")
      self.e.konto.benutzer_anlegen("tobi", "tobi-kennwort-12", "bediener")
      self.z = Z.Zustand(); self.z.setzen([], {})
      self.srv = H.Server(self.z, dict(self.e.konfig()["http"], port=0, heimnetz=False), self.e)
      self.srv.starten()
      self.basis = "http://127.0.0.1:%d" % self.srv.port()

   def tearDown(self):
      self.srv.stoppen()
      os.environ.pop("AKKUWERKZEUG_AKTUALISIERUNG_ORDNER", None)
      shutil.rmtree(self.d, ignore_errors=True)

   def hole(self, pfad, daten=None, schl=""):
      body = json.dumps(daten).encode() if daten is not None else None
      r = urllib.request.Request(self.basis + pfad, data=body, method="POST" if body is not None else "GET")
      if schl:
         r.add_header("Authorization", "Bearer " + schl)
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            return a.status, json.loads(a.read())
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")

   def test_rechte(self):
      """Bediener und Token: 403; Verwalter: Stand 200, Einspielen ohne bereitgelegte Datei 400.
      operator and token: 403; administrator: state 200, install without staged file 400."""
      chef = self.hole("/api/v1/anmelden", dict(benutzer="chef", passwort="verwalter-kennwort-1"))[1]["schluessel"]
      tobi = self.hole("/api/v1/anmelden", dict(benutzer="tobi", passwort="tobi-kennwort-12"))[1]["schluessel"]
      tok = self.e.konfig()["http"]["token"]
      for pfad, daten in (("/api/v1/einrichtung/aktualisierung/stand", None),
                          ("/api/v1/einrichtung/aktualisierung/einspielen", {}),
                          ("/api/v1/einrichtung/aktualisierung/zurueck", {"sicherung": "20260101-000000_x"}),
                          ("/api/v1/einrichtung/aktualisierung/suche", {"einwilligung": True}),
                          ("/api/v1/einrichtung/aktualisierung/laden", {})):
         self.assertEqual(self.hole(pfad, daten, tobi)[0], 403, pfad)
         self.assertEqual(self.hole(pfad, daten, tok)[0], 403, pfad)
      c, d = self.hole("/api/v1/einrichtung/aktualisierung/stand", None, chef)
      self.assertEqual(c, 200, d)
      self.assertEqual(d["laufend"], MAC_VERSION)
      self.assertFalse(d["suche"]["einwilligung"])
      c, d = self.hole("/api/v1/einrichtung/aktualisierung/einspielen", {}, chef)
      self.assertEqual(c, 400, d)
      self.assertEqual(self.hole("/api/v1/einrichtung/aktualisierung/zurueck", {"sicherung": "../x"}, chef)[0], 400)
      self.assertFalse(U.lesen()["einwilligung"])               # Bediener hat nichts verändert / unchanged
      html = urllib.request.urlopen(self.basis + "/einrichtung", timeout=10).read().decode("utf-8")
      self.assertIn('id="akt_such_an"', html)


if __name__ == "__main__":
   unittest.main()
