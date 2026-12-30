# -*- coding: utf-8 -*-
# Mac-App 0.9.3.1, Zusatzpunkt „Weg A – Pi ohne eigenes Abbild“: Prüftest für die Starter „Auf Pi-Karte kopieren“
# und das Bauskript pi/karte/ordner_bauen.py.
#   1. Mac-Starter (.command): bash -n (shellcheck, falls vorhanden); Lauf gegen Probe-Ordner als „bootfs“:
#      kopiert, Prüfsummen ok; Imager-user-data bleibt erhalten und wird zusammengeführt (runcmd eingerückt oder nicht,
#      ohne runcmd, ohne hostname), Sicherung user-data.vor-akkuwerkzeug; Vorlage ohne Anpassung → Vorgabe + Warnung;
#      zweiter Lauf trägt nichts doppelt ein; ältere Fassung (firstrun.sh), keine Karte, falsche Prüfsumme und
#      nicht zusammenführbares runcmd → Fehler ohne Änderung an user-data.
#   2. Windows-Starter (.bat): nur inhaltlich (Windows-Lauf macht der VM-Zwilling): Stapelteil reines ASCII,
#      PowerShell-Teil genau einmal markiert, UTF-8 ohne BOM, gleicher Aufruf wie am Mac, Klammern ausgeglichen.
#   3. Bauskript: Ordner + Zip aus einem Probe-.deb, CRLF in der .bat, ausführbarer Mac-Starter, SHA256SUMS stimmt;
#      fehlen Offline-Zusatzpakete → Ordner ja, Zip nein (Rückgabe 3), nichts wird geladen.
# Nichts wirkt nach außen: nur Scratch-Ordner, kein Auswerfen, kein Netz.
# 0.9.3.1 "way A": tests for the "copy to Pi card" starters and the folder build script (scratch only, no network).
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

WURZEL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KARTE = os.path.join(WURZEL, "pi", "karte")
MAC = os.path.join(KARTE, "Auf Pi-Karte kopieren.command")
WIN = os.path.join(KARTE, "Auf Pi-Karte kopieren.bat")
AUFRUF = "[ bash, /boot/firmware/akkuwerkzeug/erststart.sh ]"
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

VORLAGE = "#cloud-config\n\n# This is the user-data configuration file for cloud-init.\n#hostname: raspberrypi\n" \
          "#runcmd:\n#- [ ls, -l, / ]\n"
# So ähnlich schreibt der Raspberry Pi Imager (cloudinit-rpi) / roughly what the Imager writes
IMAGER = ("#cloud-config\nmanage_resolv_conf: false\n\nhostname: ladepi\nmanage_etc_hosts: true\npackages:\n"
          "- avahi-daemon\n\ntimezone: Europe/Berlin\nkeyboard:\n  model: pc105\n  layout: \"de\"\n\nuser:\n"
          "  name: mathe\n  passwd: \"$6$abc$def\"\n  lock_passwd: false\n\nssh_pwauth: true\n\nruncmd:\n"
          "  - systemctl enable --now ssh\n  - [ chmod, \"0440\", /etc/sudoers.d/010_mathe-nopasswd ]\n")


def lies(p, **k):
   with open(p, encoding="utf-8", **k) as f:
      return f.read()


def schreib(p, text):
   with open(p, "w", encoding="utf-8") as f:
      f.write(text)


def sha(p):
   with open(p, "rb") as f:
      return hashlib.sha256(f.read()).hexdigest()


class Grund(unittest.TestCase):
   def setUp(self):
      self.tmp = tempfile.mkdtemp(prefix="wega_")
      # Probe-Ordner „Akku-Werkzeug-Pi“ mit kleinen Attrappen / probe folder with small dummies
      self.quelle = os.path.join(self.tmp, "Akku-Werkzeug-Pi")
      k = os.path.join(self.quelle, "akkuwerkzeug")
      os.makedirs(os.path.join(k, "pakete"))
      shutil.copy(MAC, self.quelle)
      for rel, inhalt in (("akkuwerkzeug_9.9.9-1_all.deb", b"deb-attrappe\n"),
                          ("pakete/python3-serial_3.5-2_all.deb", b"serial\n"), ("erststart.sh", b"#!/bin/bash\n")):
         with open(os.path.join(k, rel), "wb") as f:
            f.write(inhalt)
      shutil.copy(os.path.join(KARTE, "user-data"), os.path.join(k, "user-data.akkuwerkzeug"))
      with open(os.path.join(k, "SHA256SUMS"), "w") as f:
         for rel in ("akkuwerkzeug_9.9.9-1_all.deb", "erststart.sh", "pakete/python3-serial_3.5-2_all.deb",
                     "user-data.akkuwerkzeug"):
            f.write("%s  %s\n" % (sha(os.path.join(k, rel)), rel))

   def tearDown(self):
      shutil.rmtree(self.tmp, ignore_errors=True)

   def bootfs(self, user_data=VORLAGE, name="bootfs", meta=True):
      b = os.path.join(self.tmp, name)
      os.makedirs(b)
      for n in ("cmdline.txt", "config.txt"):
         schreib(os.path.join(b, n), "x\n")
      if meta:
         schreib(os.path.join(b, "meta-data"), "instance_id: rpios-image\n")
      if user_data is not None:
         schreib(os.path.join(b, "user-data"), user_data)
      return b

   def starten(self, ziel):
      env = dict(os.environ, AKKU_NICHT_AUSWERFEN="1")
      r = subprocess.run(["/bin/bash", os.path.join(self.quelle, os.path.basename(MAC)), ziel],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=60)
      return r.returncode, r.stdout + r.stderr

   def kopiert(self, b):
      r = subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=os.path.join(b, "akkuwerkzeug"),
                         capture_output=True, text=True)
      return r.returncode == 0

   @staticmethod
   def runcmd(text):
      """Einträge des runcmd-Blocks (ohne YAML-Bibliothek). / entries of the runcmd block."""
      z = text.split("\n")
      i = z.index("runcmd:")
      out = []
      for zeile in z[i + 1:]:
         if zeile and not zeile[0].isspace() and not zeile.startswith(("-", "#")):
            break
         m = re.match(r"^\s*- (.*)$", zeile)
         if m:
            out.append((zeile[:len(zeile) - len(zeile.lstrip())], m.group(1)))
      return out


class MacStarter(Grund):

   def test_syntax(self):
      self.assertEqual(subprocess.run(["bash", "-n", MAC]).returncode, 0)
      self.assertTrue(os.stat(MAC).st_mode & stat.S_IXUSR, "Mac-Starter muß ausführbar sein / must be executable")
      if shutil.which("shellcheck"):
         self.assertEqual(subprocess.run(["shellcheck", "-S", "warning", MAC]).returncode, 0)

   def test_vorlage_ohne_anpassung(self):
      b = self.bootfs()
      rc, aus = self.starten(b)
      self.assertEqual(rc, 0, aus)
      self.assertTrue(self.kopiert(b))
      self.assertIn("Prüfsummen OK", aus)
      self.assertEqual(lies(os.path.join(b, "user-data")), lies(os.path.join(KARTE, "user-data")))
      self.assertEqual(lies(os.path.join(b, "user-data.vor-akkuwerkzeug")), VORLAGE)
      self.assertIn("WARNUNG", aus)
      self.assertIn("WARNING", aus)
      self.assertFalse([n for n in os.listdir(os.path.join(b, "akkuwerkzeug")) if n.startswith("._")])

   def test_imager_runcmd_eingerueckt(self):
      b = self.bootfs(IMAGER)
      rc, aus = self.starten(b)
      self.assertEqual(rc, 0, aus)
      self.assertTrue(self.kopiert(b))
      neu = lies(os.path.join(b, "user-data"))
      self.assertEqual(lies(os.path.join(b, "user-data.vor-akkuwerkzeug")), IMAGER)
      # alle Imager-Zeilen bleiben in Reihenfolge erhalten / all Imager lines kept in order
      self.assertEqual([z for z in neu.split("\n") if AUFRUF not in z], IMAGER.split("\n"))
      eintraege = self.runcmd(neu)
      self.assertEqual(eintraege[-1], ("  ", AUFRUF))
      self.assertEqual(len(eintraege), 3)
      self.assertEqual(neu.count("hostname:"), 1, "kein zweiter Rechnername / no second host name")
      self.assertNotIn("WARNUNG", aus)
      self.assertIn("ladepi.local", aus)

   def test_imager_runcmd_nicht_eingerueckt_mit_folgeschluessel(self):
      ud = "#cloud-config\nhostname: akkuwerkzeug\nruncmd:\n- [ rfkill, unblock, wifi ]\n# Kommentar\n\nuser:\n  name: a\n"
      b = self.bootfs(ud)
      rc, aus = self.starten(b)
      self.assertEqual(rc, 0, aus)
      neu = lies(os.path.join(b, "user-data"))
      self.assertEqual(self.runcmd(neu), [("", "[ rfkill, unblock, wifi ]"), ("", AUFRUF)])
      self.assertLess(neu.index(AUFRUF), neu.index("user:"))
      self.assertIn("\nuser:\n  name: a\n", neu)

   def test_imager_ohne_runcmd_ohne_hostname_crlf(self):
      ud = "#cloud-config\r\nuser:\r\n  name: a\r\n  passwd: \"x\"\r\n"
      b = self.bootfs(ud)
      rc, aus = self.starten(b)
      self.assertEqual(rc, 0, aus)
      neu = lies(os.path.join(b, "user-data"), newline="")
      self.assertNotIn("\r", neu)
      self.assertTrue(neu.startswith("#cloud-config\nuser:\n"))
      self.assertEqual(self.runcmd(neu), [("  ", AUFRUF)])
      self.assertEqual(neu.count("runcmd:"), 1)
      self.assertIn("\nhostname: akkuwerkzeug\nmanage_etc_hosts: true\n", neu)

   def test_zweiter_lauf_nichts_doppelt(self):
      b = self.bootfs(IMAGER)
      self.assertEqual(self.starten(b)[0], 0)
      erst = lies(os.path.join(b, "user-data"))
      rc, aus = self.starten(b)
      self.assertEqual(rc, 0, aus)
      self.assertIn("schon eingetragen", aus)
      self.assertEqual(lies(os.path.join(b, "user-data")), erst)
      self.assertEqual(erst.count(AUFRUF), 1)
      self.assertEqual(lies(os.path.join(b, "user-data.vor-akkuwerkzeug")), IMAGER)
      self.assertTrue(self.kopiert(b))

   def test_aeltere_fassung_firstrun(self):
      b = self.bootfs(None, meta=False)
      schreib(os.path.join(b, "firstrun.sh"), "#!/bin/bash\n")
      rc, aus = self.starten(b)
      self.assertEqual(rc, 1, aus)
      self.assertIn("ältere Fassung", aus)
      self.assertFalse(os.path.exists(os.path.join(b, "akkuwerkzeug")))
      self.assertFalse(os.path.exists(os.path.join(b, "user-data")))

   def test_keine_karte(self):
      leer = os.path.join(self.tmp, "leer")
      os.makedirs(leer)
      rc, aus = self.starten(leer)
      self.assertEqual(rc, 1)
      self.assertIn("keine Pi-Karte", aus)
      self.assertEqual(os.listdir(leer), [])

   def test_pruefsumme_falsch(self):
      with open(os.path.join(self.quelle, "akkuwerkzeug", "erststart.sh"), "ab") as f:
         f.write(b"# geaendert\n")
      b = self.bootfs(IMAGER)
      rc, aus = self.starten(b)
      self.assertEqual(rc, 1, aus)
      self.assertIn("Prüfsummen auf der Karte falsch", aus)
      self.assertEqual(lies(os.path.join(b, "user-data")), IMAGER, "user-data unverändert / unchanged")
      self.assertFalse(os.path.exists(os.path.join(b, "user-data.vor-akkuwerkzeug")))

   def test_runcmd_fluss_form_wird_nicht_angefasst(self):
      ud = "#cloud-config\nuser:\n  name: a\nruncmd: [ [ ls ] ]\n"
      b = self.bootfs(ud)
      rc, aus = self.starten(b)
      self.assertEqual(rc, 1, aus)
      self.assertIn("von Hand", aus)
      self.assertEqual(lies(os.path.join(b, "user-data")), ud)


class WinStarter(unittest.TestCase):

   def setUp(self):
      with open(WIN, "rb") as f:
         self.roh = f.read()
      self.text = self.roh.decode("utf-8")
      self.stapel, self.ps = self.text.split("\n#POWERSHELL-TEIL#\n")

   def test_aufbau(self):
      self.assertFalse(self.roh.startswith(b"\xef\xbb\xbf"), "kein BOM / no BOM")
      self.assertEqual(self.text.count("#POWERSHELL-TEIL#"), 1, "Marke nur einmal wörtlich / marker once")
      self.stapel.encode("ascii")          # Stapelteil reines ASCII / batch part pure ASCII
      self.assertTrue(self.stapel.startswith("@echo off"))
      self.assertIn("-ExecutionPolicy Bypass", self.stapel)
      self.assertIn("'#'+'POWERSHELL-TEIL'+'#'", self.stapel)
      self.assertRegex(self.stapel, r"exit /b %AKKU_RC%\s*$")
      self.assertNotRegex(self.text, r"(?im)^\s*(python|py)(3|\.exe)?\s", "ohne Python / no Python")

   def test_powershell_teil(self):
      ps = self.ps
      self.assertIn(AUFRUF, ps)
      self.assertIn("UTF8Encoding $false", ps)            # user-data ohne BOM / without BOM
      self.assertIn("Get-FileHash", ps)
      self.assertIn("user-data.vor-akkuwerkzeug", ps)
      self.assertIn("firstrun.sh", ps)
      self.assertIn("$global:AkkuRC = 0", ps)
      self.assertNotRegex(ps, r"(?m)^\s*exit\b", "kein exit im PowerShell-Teil / no exit in the PS part")
      ohne = re.sub(r"'(?:[^']|'')*'|\"(?:[^\"`]|`.)*\"", "", ps)
      ohne = re.sub(r"(?m)#.*$", "", ohne)
      for a, z in ("{}", "()", "[]"):
         self.assertEqual(ohne.count(a), ohne.count(z), "Klammern %s / brackets" % (a + z))
      # Gleiche Meldungsschlüssel wie am Mac / same messages as on the Mac
      mac = lies(MAC)
      for satz in ("Prüfsummen auf der Karte falsch", "ältere Fassung von Raspberry Pi OS", "schon eingetragen",
                   "keine Imager-Anpassung gefunden", "Mehrere Pi-Karten"):
         self.assertIn(satz, mac)
         self.assertIn(satz, ps)


class Bauskript(unittest.TestCase):

   def setUp(self):
      self.tmp = tempfile.mkdtemp(prefix="wega_bau_")
      self.pakete = os.path.join(self.tmp, "pakete")
      os.makedirs(self.pakete)
      with open(os.path.join(self.pakete, "python3-serial_3.5-2_all.deb"), "wb") as f:
         f.write(b"serial\n")
      with open(os.path.join(self.pakete, "SHA256SUMS"), "w") as f:
         f.write("%s  python3-serial_3.5-2_all.deb\n" % sha(os.path.join(self.pakete, "python3-serial_3.5-2_all.deb")))
      schreib(os.path.join(self.pakete, "HERKUNFT.txt"), "Probe\n")
      sys.path.insert(0, KARTE)
      import ordner_bauen
      self.ob = ordner_bauen
      self.deb = os.path.join(WURZEL, "pi", "deb", "ausgabe", "akkuwerkzeug_%s-1_all.deb" % ordner_bauen.fassung())

   def tearDown(self):
      shutil.rmtree(self.tmp, ignore_errors=True)

   def info(self, pakete):
      p = os.path.join(self.tmp, "grund.info")
      schreib(p, "".join("ii  %s:arm64  1.0  arm64  x\n" % n for n in pakete))
      return p

   def bauen(self, info, ausgabe):
      return subprocess.run([sys.executable, os.path.join(KARTE, "ordner_bauen.py"), "--ohne-deb-bau",
                             "--pakete", self.pakete, "--info", info, "--ausgabe", ausgabe],
                            capture_output=True, text=True, timeout=300)

   def test_ordner_und_zip(self):
      if not os.path.isfile(self.deb):
         self.skipTest("kein gebautes .deb (python3 pi/deb/bauen.py) / no built .deb")
      aus = os.path.join(self.tmp, "aus")
      r = self.bauen(self.info(["python3", "python3-cryptography", "adduser", "systemd"]), aus)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
      z = os.path.join(aus, "Akku-Werkzeug-%s-Pi-Karte.zip" % self.ob.fassung())
      self.assertTrue(os.path.isfile(z))
      with zipfile.ZipFile(z) as zf:
         namen = zf.namelist()
         self.assertTrue(all(n.startswith("Akku-Werkzeug-Pi/") for n in namen))
         for n in ("LIESMICH.txt", "Auf Pi-Karte kopieren.command", "Auf Pi-Karte kopieren.bat",
                   "akkuwerkzeug/erststart.sh", "akkuwerkzeug/user-data.akkuwerkzeug", "akkuwerkzeug/SHA256SUMS",
                   "akkuwerkzeug/pakete/python3-serial_3.5-2_all.deb", "akkuwerkzeug/" + os.path.basename(self.deb)):
            self.assertIn("Akku-Werkzeug-Pi/" + n, namen)
         modus = lambda n: (zf.getinfo("Akku-Werkzeug-Pi/" + n).external_attr >> 16) & 0o777
         self.assertEqual(modus("Auf Pi-Karte kopieren.command"), 0o755)
         self.assertEqual(modus("akkuwerkzeug/erststart.sh"), 0o755)
         bat = zf.read("Akku-Werkzeug-Pi/Auf Pi-Karte kopieren.bat")
         self.assertEqual(bat.count(b"\n"), bat.count(b"\r\n"), ".bat mit CRLF / with CRLF")
         self.assertNotIn(b"\r", zf.read("Akku-Werkzeug-Pi/akkuwerkzeug/erststart.sh"))
         zf.extractall(os.path.join(self.tmp, "ausgepackt"))
      k = os.path.join(self.tmp, "ausgepackt", "Akku-Werkzeug-Pi", "akkuwerkzeug")
      r = subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=k, capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stdout)
      self.assertEqual(len(r.stdout.strip().split("\n")), 6)
      self.assertEqual(sha(os.path.join(k, "erststart.sh")),
                       sha(os.path.join(WURZEL, "pi", "abbild", "boot", "erststart.sh")))
      self.assertIn("bootfs", r.stdout + lies(os.path.join(k, "..", "LIESMICH.txt")))

   def test_pakete_unvollstaendig_kein_zip(self):
      if not os.path.isfile(self.deb):
         self.skipTest("kein gebautes .deb / no built .deb")
      aus = os.path.join(self.tmp, "aus")
      r = self.bauen(self.info(["python3", "adduser", "systemd"]), aus)
      self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
      self.assertIn("python3-cryptography", r.stdout)
      self.assertIn("pakete_holen.py", r.stdout)
      self.assertTrue(os.path.isdir(os.path.join(aus, "Akku-Werkzeug-Pi", "akkuwerkzeug")))
      self.assertFalse([n for n in os.listdir(aus) if n.endswith(".zip")])

   def test_bauskript_laedt_nichts(self):
      text = lies(os.path.join(KARTE, "ordner_bauen.py"))
      self.assertNotRegex(text, r"urllib|requests|http\.client|socket|curl|wget")


class AltesAbbildIntern(unittest.TestCase):

   def test_kopf(self):
      kopf = lies(os.path.join(WURZEL, "pi", "abbild", "abbild_bauen.sh"))[:600]
      self.assertIn("INTERN, NICHT FÜR NUTZER", kopf)


if __name__ == "__main__":
   unittest.main()
