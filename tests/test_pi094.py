# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Pi-Umzug): Stromversorgung des Raspberry Pi (get_throttled, Temperatur, Übergänge) und USB-Laufwerke
# sicher auswerfen (lsblk-Auswertung, Befehlsaufbau), Schnittstelle /api/v1/system/…, Webseite und Desktop nur auf dem
# Pi. Alles mit Attrappen: kein echter Befehl, kein Gerät, kein Pi. Eigenes HOME (Scratch), PYALC7T_TEST=1.
# 0.9.4 (Pi move): Pi power supply (get_throttled, temperature, transitions) and safely ejecting USB drives (lsblk
# evaluation, command building), interface, web page and desktop only on the Pi. Everything with mock-ups.
import json, os, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from pyalc7t import pisystem as PS, texte as TX, webseiten as W


def lsblk_beispiel():
   """SD-Karte als System, USB-Stick, USB-Laufwerk mit Datenordner, USB-SSD als Startlaufwerk, Stick ohne Einhängung.
   SD card as system, USB stick, USB drive with the data folder, USB SSD as boot drive, stick without mount."""
   return json.dumps({"blockdevices": [
      {"name": "mmcblk0", "path": "/dev/mmcblk0", "mountpoint": None, "label": None, "size": "29.7G", "tran": None,
       "rm": False, "hotplug": False, "type": "disk", "children": [
          {"name": "mmcblk0p1", "path": "/dev/mmcblk0p1", "mountpoint": "/boot/firmware", "label": "bootfs",
           "size": "512M", "tran": None, "rm": False, "hotplug": False, "type": "part"},
          {"name": "mmcblk0p2", "path": "/dev/mmcblk0p2", "mountpoint": "/", "label": "rootfs", "size": "29.2G",
           "tran": None, "rm": False, "hotplug": False, "type": "part"}]},
      {"name": "sda", "path": "/dev/sda", "mountpoint": None, "label": None, "size": "14.9G", "tran": "usb",
       "rm": True, "hotplug": True, "type": "disk", "children": [
          {"name": "sda1", "path": "/dev/sda1", "mountpoint": "/media/stick", "label": "STICK", "size": "14.9G",
           "tran": None, "rm": True, "hotplug": True, "type": "part"}]},
      {"name": "sdb", "path": "/dev/sdb", "mountpoint": None, "label": None, "size": "119G", "tran": "usb",
       "rm": "0", "hotplug": "1", "type": "disk", "children": [
          {"name": "sdb1", "path": "/dev/sdb1", "mountpoint": "/media/akkudaten", "label": "AKKUDATEN",
           "size": "119G", "tran": None, "rm": "0", "hotplug": "1", "type": "part"}]},
      {"name": "sdc", "path": "/dev/sdc", "mountpoint": None, "label": None, "size": "238G", "tran": "usb",
       "rm": False, "hotplug": True, "type": "disk", "children": [
          {"name": "sdc1", "path": "/dev/sdc1", "mountpoint": "/media/root-ro", "label": "rootfs", "size": "238G",
           "tran": None, "rm": False, "hotplug": True, "type": "part"}]},
      {"name": "sdd", "path": "/dev/sdd", "mountpoint": None, "label": None, "size": "7.5G", "tran": "usb",
       "rm": True, "hotplug": True, "type": "disk"},
      {"name": "zram0", "path": "/dev/zram0", "mountpoint": "[SWAP]", "label": None, "size": "1G", "tran": None,
       "rm": False, "hotplug": False, "type": "disk"}]})


GESCHUETZT = ["/media/akkudaten/pyalc7t"]


class Attrappe(object):
   """Ersetzt pisystem.ausfuehren/lesen: schreibt Befehle mit, liefert feste Antworten.
   replaces pisystem.ausfuehren/lesen: records commands, returns fixed answers."""

   def __init__(self, throttled="throttled=0x0", temp="48312", antworten=None):
      """Startwerte. / initial values."""
      self.befehle = []
      self.throttled = throttled
      self.temp = temp
      self.antworten = dict(antworten or {})
      self.dateien = {PS.MODELL_DATEI: "Raspberry Pi 4 Model B Rev 1.5\x00", PS.THERMAL_DATEI: temp}

   def ausfuehren(self, befehl, frist=60):
      """Befehl mitschreiben (muß eine Liste aus Zeichenketten sein). / record the command (list of strings)."""
      assert isinstance(befehl, list) and all(isinstance(x, str) for x in befehl), befehl
      self.befehle.append(list(befehl))
      if befehl[:2] == ["vcgencmd", "get_throttled"]:
         return (0, self.throttled + "\n") if self.throttled is not None else (127, "")
      if befehl[0] == "lsblk":
         return 0, lsblk_beispiel()
      for k, v in self.antworten.items():
         if tuple(befehl[:len(k)]) == k:
            return v
      return 0, ""

   def lesen(self, pfad):
      """Datei aus dem Wörterbuch. / file from the dict."""
      return self.dateien.get(pfad)


class Basis(unittest.TestCase):
   """Attrappe einsetzen, Pi erzwingen, Zwischenspeicher leeren. / install mock-up, force Pi, clear cache."""

   def setUp(self):
      self.a = Attrappe()
      self.alt = (PS.ausfuehren, PS.lesen, PS._ERZWINGEN[0], PS.geschuetzte_ordner)
      PS.ausfuehren, PS.lesen = self.a.ausfuehren, self.a.lesen
      PS._ERZWINGEN[0] = True
      PS.geschuetzte_ordner = lambda: list(GESCHUETZT)
      PS.zuruecksetzen()

   def tearDown(self):
      PS.ausfuehren, PS.lesen, PS._ERZWINGEN[0], PS.geschuetzte_ordner = self.alt
      PS.zuruecksetzen()


# ----------------------------------------------------------------------------------------------- get_throttled
class Drossel(Basis):
   def test_beispielwerte(self):
      d = PS.auswerten(0x0)
      self.assertEqual(d["stufe"], "ok")
      self.assertFalse(any(d["jetzt"].values()) or any(d["seit_start"].values()))
      d = PS.auswerten(0x50005)
      self.assertEqual(d["stufe"], "fehler")
      self.assertEqual({k for k, v in d["jetzt"].items() if v}, {"unterspannung", "gedrosselt"})
      self.assertEqual({k for k, v in d["seit_start"].items() if v}, {"unterspannung", "gedrosselt"})
      self.assertTrue(d["unterspannung_jetzt"] and d["unterspannung_seit_start"])
      d = PS.auswerten(0x80008)
      self.assertEqual(d["stufe"], "warnung")
      self.assertEqual({k for k, v in d["jetzt"].items() if v}, {"temperatur_grenze"})
      self.assertEqual({k for k, v in d["seit_start"].items() if v}, {"temperatur_grenze"})
      self.assertFalse(d["unterspannung_jetzt"])
      self.assertEqual(PS.auswerten(0x50000)["stufe"], "warnung")      # nur seit Start / since boot only
      self.assertEqual(PS.auswerten(0x50005)["hex"], "0x50005")

   def test_zahlformen(self):
      for t in ("throttled=0x50005", "0x50005", "50005\n"):
         self.assertEqual(PS._zahl_aus(t), 0x50005, t)
      self.assertIsNone(PS._zahl_aus("VCHI initialization failed"))
      self.assertIsNone(PS._zahl_aus(None))

   def test_quellen_rueckfall(self):
      self.a.throttled = "throttled=0x50005"
      self.assertEqual(PS.drossel_lesen(), (0x50005, "vcgencmd", False))
      self.a.throttled = None                                          # vcgencmd fehlt / missing
      self.a.dateien[PS.SYSFS_DROSSEL] = "80008\n"
      self.assertEqual(PS.drossel_lesen(), (0x80008, "sysfs", False))
      del self.a.dateien[PS.SYSFS_DROSSEL]
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      os.makedirs(os.path.join(d, "hwmon3"))
      alt = PS.HWMON_MUSTER
      PS.HWMON_MUSTER = os.path.join(d, "hwmon*")
      try:
         self.a.dateien[os.path.join(d, "hwmon3", "name")] = "rpi_volt\n"
         self.a.dateien[os.path.join(d, "hwmon3", "in0_lcrit_alarm")] = "1\n"
         self.assertEqual(PS.drossel_lesen(), (1, "hwmon", True))
         x = PS.auswerten(1, nur_jetzt=True)
         self.assertTrue(x["unterspannung_jetzt"])
         self.assertIsNone(x["seit_start"]["unterspannung"])
         self.a.dateien[os.path.join(d, "hwmon3", "name")] = "cpu_thermal\n"
         self.assertEqual(PS.drossel_lesen(), (None, "", False))
      finally:
         PS.HWMON_MUSTER = alt

   def test_temperatur(self):
      self.assertEqual(PS.temperatur_c(), 48.3)
      self.a.dateien[PS.THERMAL_DATEI] = "kaputt"
      self.assertIsNone(PS.temperatur_c())

   def test_hoechstens_alle_30_s_und_uebergang_einmal(self):
      from pyalc7t import meldungen
      gemeldet = []
      alt = meldungen.melden
      meldungen.melden = lambda art, text, **k: gemeldet.append((art, text, k.get("text_en")))
      try:
         d = PS.zustand(jetzt=1000.0)
         self.assertEqual((d["pi"], d["stufe"], d["temperatur_c"]), (True, "ok", 48.3))
         self.a.throttled = "throttled=0x50005"
         self.assertEqual(PS.zustand(jetzt=1029.0)["stufe"], "ok")          # Zwischenspeicher / cache
         self.assertEqual(sum(1 for b in self.a.befehle if b[0] == "vcgencmd"), 1)
         with self.assertLogs("pyalc7t.pisystem", "WARNING"):
            self.assertEqual(PS.zustand(jetzt=1031.0)["stufe"], "fehler")
         self.assertEqual(len(gemeldet), 1)
         self.assertEqual(gemeldet[0][0], "system")
         self.assertIn("PoE", gemeldet[0][1])
         PS.zustand(jetzt=1062.0)                                          # gleich → nichts / same → nothing
         self.assertEqual(len(gemeldet), 1)
         self.a.throttled = "throttled=0x50000"
         with self.assertLogs("pyalc7t.pisystem", "INFO") as lg:
            PS.zustand(jetzt=1093.0)
         self.assertIn("wieder in Ordnung", "\n".join(lg.output))
         self.assertEqual(len(gemeldet), 1)
      finally:
         meldungen.melden = alt

   def test_anzeige(self):
      self.a.throttled = "throttled=0x50005"
      kurz, hinweis, stufe = PS.anzeige(PS.zustand(), "de")
      self.assertEqual(stufe, "fehler")
      self.assertIn("Netzteil/PoE-Versorgung zu schwach", hinweis)
      self.assertIn("48,3", kurz)
      kurz, hinweis, stufe = PS.anzeige(PS.auswerten(0x50000) | {"pi": True, "lesbar": True}, "en")
      self.assertIn("since boot", kurz)
      self.assertIn("Under-voltage occurred", hinweis)
      self.assertEqual(PS.anzeige({"pi": False}), ("", "", ""))


# ----------------------------------------------------------------------------------------------- Laufwerke / drives
class Laufwerke(Basis):
   def test_lsblk_auswertung(self):
      l = {d["geraet"]: d for d in PS.laufwerke_aus(lsblk_beispiel(), GESCHUETZT)}
      self.assertEqual(set(l), {"/dev/sda", "/dev/sdb", "/dev/sdd"})    # nie SD-Karte, Start-SSD, zram
      self.assertTrue(l["/dev/sda"]["auswerfbar"])
      self.assertEqual(l["/dev/sda"]["bezeichnung"], "STICK")
      self.assertEqual(l["/dev/sda"]["eingehaengt"], [dict(pfad="/dev/sda1", punkt="/media/stick", label="STICK")])
      self.assertFalse(l["/dev/sdb"]["auswerfbar"])
      self.assertEqual(l["/dev/sdb"]["grund"], "datenordner")
      self.assertIn("erst umziehen", l["/dev/sdb"]["hinweis"])
      self.assertTrue(l["/dev/sdd"]["auswerfbar"])
      self.assertEqual(l["/dev/sdd"]["eingehaengt"], [])
      self.assertEqual(PS.laufwerke_aus("kein json", GESCHUETZT), [])

   def test_datenordner_ueber_geraetenummer(self):
      d = tempfile.mkdtemp(dir=os.environ["HOME"])        # gleiche st_dev wie HOME / same st_dev as HOME
      j = json.loads(lsblk_beispiel())
      j["blockdevices"][1]["children"][0]["mountpoint"] = d
      l = {x["geraet"]: x for x in PS.laufwerke_aus(j, [os.environ["HOME"]])}
      self.assertFalse(l["/dev/sda"]["auswerfbar"])

   def test_auswerfen_befehle(self):
      e = PS.auswerfen("/dev/sda")
      self.assertTrue(e["ok"] and e["abgeschaltet"], e)
      self.assertIn("kann jetzt abgezogen werden", e["meldung"])
      self.assertEqual(self.a.befehle, [PS.LSBLK, ["sync"],
                                        ["udisksctl", "unmount", "--no-user-interaction", "-b", "/dev/sda1"],
                                        ["udisksctl", "power-off", "--no-user-interaction", "-b", "/dev/sda"]])

   def test_auswerfen_verweigert(self):
      for g in ("/dev/sdb", "/dev/mmcblk0", "/dev/mmcblk0p2", "/dev/sdc", "/dev/sda1", "/dev/sda; rm -rf /", "",
                None, "/dev/zram0"):
         self.a.befehle.clear()
         e = PS.auswerfen(g)
         self.assertFalse(e["ok"], g)
         self.assertEqual(self.a.befehle, [PS.LSBLK], g)               # nichts ausgeführt / nothing run
      self.assertIn("erst umziehen", PS.auswerfen("/dev/sdb")["meldung"])

   def test_auswerfen_fehler_und_rueckfall(self):
      self.a.antworten[("udisksctl", "unmount")] = (1, "Error unmounting /dev/sda1: GDBus.Error:org.freedesktop."
                                                       "UDisks2.Error.DeviceBusy: target is busy")
      e = PS.auswerfen("/dev/sda", "de")
      self.assertFalse(e["ok"])
      self.assertIn("wird benutzt", e["meldung"])
      self.assertNotIn(["udisksctl", "power-off", "--no-user-interaction", "-b", "/dev/sda"], self.a.befehle)
      self.a.antworten[("udisksctl", "unmount")] = (1, "GDBus.Error:org.freedesktop.UDisks2.Error.NotAuthorized")
      self.assertIn("polkit", PS.auswerfen("/dev/sda", "de")["meldung"])
      # udisksctl fehlt → umount des Einhängepunkts / udisksctl missing → umount of the mount point
      self.a.befehle.clear()
      self.a.antworten[("udisksctl",)] = (127, "")
      del self.a.antworten[("udisksctl", "unmount")]
      e = PS.auswerfen("/dev/sda", "en")
      self.assertTrue(e["ok"])
      self.assertFalse(e["abgeschaltet"])
      self.assertIn(["umount", "/media/stick"], self.a.befehle)
      self.assertIn("can be unplugged", e["meldung"])

   def test_nicht_pi(self):
      PS._ERZWINGEN[0] = False
      self.assertEqual(PS.zustand(), {"pi": False})
      self.assertEqual(PS.laufwerke(), [])
      self.assertFalse(PS.auswerfen("/dev/sda")["ok"])
      self.assertIsNone(PS.tick())
      self.assertEqual(self.a.befehle, [])

   def test_erkennung(self):
      PS._ERZWINGEN[0] = None
      if sys.platform.startswith("linux"):
         self.assertTrue(PS.ist_pi())
      else:
         self.assertFalse(PS.ist_pi())                    # Mac/Windows: nie / never

   def test_echter_aufruf_im_testlauf_gesperrt(self):
      self.assertEqual(PS._ausfuehren_echt(["udisksctl", "power-off", "-b", "/dev/sda"]), (1, ""))


# ----------------------------------------------------------------------------------------------- Schnittstelle / API
class Schnittstelle(Basis):
   @classmethod
   def setUpClass(cls):
      sys.path.insert(0, HIER)
      import test_einfach093 as E93
      cls.E = E93
      cls.srv = E93.server(E93.neues_konto())
      cls.chef, cls.anna, cls.bert = (E93.anmelden(cls.srv, n) for n in ("chef", "anna", "bert"))

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()

   def hole(self, pfad, daten=None, schl=None):
      return self.E.hole(self.srv, pfad, daten, schl=schl)

   def test_rechte(self):
      c, d = self.hole("/api/v1/system/pi", schl=self.chef)
      self.assertEqual((c, d["pi"], d["darf_auswerfen"], d["stufe"]), (200, True, True, "ok"), d)
      c, d = self.hole("/api/v1/system/pi", schl=self.bert)
      self.assertEqual((c, d["darf_auswerfen"]), (200, False))
      c, d = self.hole("/api/v1/system/pi", schl=self.E.TOKEN)
      self.assertEqual((c, d["darf_auswerfen"]), (200, False))
      for schl in (self.bert, self.E.TOKEN):
         self.assertEqual(self.hole("/api/v1/system/laufwerke", schl=schl)[0], 403)
         self.assertEqual(self.hole("/api/v1/system/auswerfen", {"geraet": "/dev/sda"}, schl=schl)[0], 403)
      for p, dt in (("/api/v1/system/pi", None), ("/api/v1/system/laufwerke", None),
                    ("/api/v1/system/auswerfen", {"geraet": "/dev/sda"})):
         c, d = self.hole(p, dt, schl=self.anna)
         self.assertEqual((c, d.get("code")), (403, "einfach"), p)
      self.assertNotIn(["sync"], self.a.befehle)

   def test_laufwerke_und_auswerfen(self):
      c, d = self.hole("/api/v1/system/laufwerke", schl=self.chef)
      self.assertEqual(c, 200)
      self.assertEqual([x["geraet"] for x in d["laufwerke"]], ["/dev/sda", "/dev/sdb", "/dev/sdd"])
      c, d = self.hole("/api/v1/system/auswerfen", {"geraet": "/dev/sdb"}, schl=self.chef)
      self.assertEqual((c, d["ok"]), (409, False))
      c, d = self.hole("/api/v1/system/auswerfen", {"geraet": ["/dev/sda"]}, schl=self.chef)
      self.assertEqual(c, 400)
      self.assertNotIn(["sync"], self.a.befehle)
      c, d = self.hole("/api/v1/system/auswerfen?lang=en", {"geraet": "/dev/sda"}, schl=self.chef)
      self.assertEqual((c, d["ok"]), (200, True), d)
      self.assertIn("can be unplugged now", d["meldung"])
      self.assertIn(["udisksctl", "power-off", "--no-user-interaction", "-b", "/dev/sda"], self.a.befehle)
      self.assertEqual(self.hole("/api/v1/system/auswerfen", schl=self.chef)[0], 405)   # GET → kein Auswurf
      self.assertEqual(self.hole("/api/v1/system/pi", {}, schl=self.chef)[0], 405)

   def test_nicht_pi_leer(self):
      PS._ERZWINGEN[0] = False
      self.assertEqual(self.hole("/api/v1/system/pi", schl=self.chef), (200, {"pi": False}))
      self.assertEqual(self.hole("/api/v1/system/laufwerke", schl=self.chef), (200, {"pi": False, "laufwerke": []}))
      self.assertEqual(self.hole("/api/v1/system/auswerfen", {"geraet": "/dev/sda"}, schl=self.chef)[0], 404)
      self.assertEqual(self.a.befehle, [])

   def test_bestehende_pfade_unveraendert(self):
      c, d = self.hole("/api/v1/info", schl=self.chef)
      self.assertEqual(c, 200)
      self.assertNotIn("system/pi", d["endpunkte"])

   def test_webseite_nur_auf_pi(self):
      c, html = self.hole("/", schl=None)
      self.assertEqual(c, 200)
      for s in ('id="pi_karte"', 'id="pi_lw_karte"', "piAuswerfen", "system/auswerfen"):
         self.assertIn(s, html)
      self.assertIn("Raspberry Pi: Stromversorgung", html)
      PS._ERZWINGEN[0] = False
      c, html = self.hole("/", schl=None)
      for s in ("pi_karte", "piAuswerfen", "system/auswerfen", "PI094"):
         self.assertNotIn(s, html)


class Seite(unittest.TestCase):
   def test_platzhalter(self):
      self.assertEqual(W.pi_einsetzen("a" + W.PI_PLATZ_KARTE + "b" + W.PI_PLATZ_SKRIPT, False), "ab")
      s = W.pi_einsetzen("a" + W.PI_PLATZ_KARTE + "b" + W.PI_PLATZ_SKRIPT, True)
      self.assertIn("pi_karte", s)
      self.assertIn("<script>", s)

   @unittest.skipUnless(os.path.exists("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"),
                        "JavaScriptCore fehlt / missing")
   def test_javascript_syntax(self):
      import re, subprocess
      jsc = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      js = re.findall(r"<script>(.*?)</script>", W.PI_SKRIPT, re.S)[0]
      f = os.path.join(d, "pi.js")
      with open(f, "w", encoding="utf-8") as h:
         h.write(js)
      pruef = os.path.join(d, "pruef.js")
      with open(pruef, "w", encoding="utf-8") as h:
         h.write("new Function(readFile(%s)); print('OK');" % json.dumps(f))
      r = subprocess.run([jsc, pruef], capture_output=True, text=True, timeout=30)
      self.assertEqual(r.stdout.strip(), "OK", r.stderr[:300])


# ----------------------------------------------------------------------------------------------- Desktop, Texte
class Desktop(Basis):
   def test_nur_auf_pi_und_dialog(self):
      from PySide6 import QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import pi_dialog as PD
      self.assertFalse(PD.einrichten(object(), pi=False))
      dlg = PD.AuswerfenDialog(None)
      self.assertEqual(dlg.tab.rowCount(), 3)
      self.assertFalse(dlg.knopf.isEnabled())
      dlg.tab.selectRow(1)                                   # Datenordner-Laufwerk / data folder drive
      self.assertFalse(dlg.knopf.isEnabled())
      dlg.tab.selectRow(0)
      self.assertTrue(dlg.knopf.isEnabled())
      self.assertIn("erst umziehen", dlg.tab.item(1, 2).text())
      self.a.throttled = "throttled=0x50005"
      ui = QtWidgets.QMainWindow()
      ui.statusbar = ui.statusBar()
      ui.menuFile = QtWidgets.QMenu()
      ui.actionExit = ui.menuFile.addAction("x")
      hf = type("HF", (), {})()
      hf.ui = ui
      self.assertTrue(PD.einrichten(hf, pi=True))
      hf.pi094_status.zeigen(PS.zustand())
      self.assertIn("PoE", hf.pi094_status.etikett.text())
      hf.pi094_status.zeit.stop()


class Texte(unittest.TestCase):
   def test_de_en_vollstaendig(self):
      self.assertEqual(TX.pruefen(), [])
      for k in ("unterspannung_hinweis", "knopf_auswerfen", "datenordner_hier", "ok", "fehler", "menue"):
         self.assertTrue(TX.hat("pi094." + k), k)
         self.assertNotEqual(TX.t("pi094." + k, "de"), TX.t("pi094." + k, "en"))


if __name__ == "__main__":
   unittest.main()
