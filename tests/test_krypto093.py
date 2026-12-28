# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (Nachbesserung): bewährte Kryptographie statt Eigenbau, neuer Signaturschlüssel, Pi-Zertifikate bleiben
# lokal (nicht im RAM-Abgleich/auf der Netzablage), öffentliche Kurzanleitung statt interner Notizen im .deb,
# Abhängigkeit python3-cryptography, Paketprüfung findet geheime Schlüssel und prüft .deb-Pakete.
# Eigenes HOME im Scratch, keine Netzzugriffe, nichts wird am System installiert.
# 0.9.3 (follow-up): proven cryptography instead of own code, new signing key, Pi certificates stay local (not in the
# RAM sync / on the share), public short guide instead of internal notes in the .deb, dependency python3-cryptography,
# package check finds secret keys and checks .deb packages. Scratch HOME, no network, nothing installed.
import glob, importlib.util, io, json, os, shutil, sqlite3, stat, subprocess, sys, tarfile, tempfile, unittest

WURZEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import signatur as SG  # noqa: E402


def modul(name, pfad):
   """Python-Datei als Modul laden (Werkzeuge, Pi-Skripte). / load a Python file as a module."""
   spec = importlib.util.spec_from_file_location(name, pfad)
   m = importlib.util.module_from_spec(spec)
   spec.loader.exec_module(m)
   return m


def lies(p):
   with open(p, encoding="utf-8") as f:
      return f.read()


class Signatur(unittest.TestCase):
   def test_cryptography_statt_eigenbau(self):
      """Ed25519 über cryptography, RFC-8032-Testvektor 1, keine Eigenbau-Kurvenrechnung mehr.
      Ed25519 via cryptography, RFC 8032 test vector 1, no hand-written curve maths left."""
      sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
      self.assertEqual(SG.oeffentlich(sk).hex(), "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
      self.assertEqual(SG.signieren(sk, b"").hex()[:16], "e5564300c360ac72")
      for alt in ("_add", "_mul", "_xr", "_dekodieren", "P", "L", "D"):
         self.assertFalse(hasattr(SG, alt), alt)
      self.assertIn("cryptography", lies(SG.__file__))

   def test_neuer_oeffentlicher_schluessel(self):
      """Der neue Prüfschlüssel ist eingetragen, der alte (c18a3637…) nirgends mehr.
      the new public key is built in, the old one nowhere any more."""
      self.assertTrue(SG.OEFFENTLICHER_SCHLUESSEL.hex().startswith("344c0456"))
      for f in glob.glob(os.path.join(WURZEL, "src", "pyalc7t", "*.py")) + \
            glob.glob(os.path.join(WURZEL, "pi", "deb", "paket", "usr", "lib", "akkuwerkzeug", "*")):
         if os.path.isfile(f):
            with open(f, "rb") as d:
               self.assertNotIn(b"c18a3637e9ca74ca", d.read(), f)

   def test_datei_pruefen_mmap(self):
      """Datei mit Testschlüssel: gültig, verändert abgelehnt, falscher Schlüssel abgelehnt.
      file with a test key: valid, tampered rejected, wrong key rejected."""
      sk = bytes(range(32))
      t = tempfile.mkdtemp()
      p = os.path.join(t, "x.akkuupdate")
      with open(p, "wb") as f:
         f.write(SG.paket_bauen(sk, {"version": "9.9.9"}, os.urandom(200000)))
      kopf, lage = SG.paket_datei_pruefen(p, SG.oeffentlich(sk))
      self.assertEqual(kopf["groesse"], 200000)
      with self.assertRaises(ValueError):
         SG.paket_datei_pruefen(p)                                         # eingebauter Schlüssel / built-in key
      with open(p, "r+b") as f:
         f.seek(-1, 2); b = f.read(1); f.seek(-1, 2); f.write(bytes([b[0] ^ 1]))
      with self.assertRaises(ValueError):
         SG.paket_datei_pruefen(p, SG.oeffentlich(sk))
      shutil.rmtree(t)

   def test_neuer_schluessel_werkzeug(self):
      """--neuer-schluessel: Ordner 0700, Datei 0600, nie überschreiben, geheimer Teil nie auf dem Bildschirm;
      Vorgabeort außerhalb des Projekts, ohne Benutzernamen im Quelltext.
      new key: folder 0700, file 0600, never overwrite, secret never printed; default outside the project."""
      t = tempfile.mkdtemp()
      p = os.path.join(t, "neu", "k.key")
      wz = os.path.join(WURZEL, "werkzeuge", "akkuupdate_bauen.py")
      r = subprocess.run([sys.executable, wz, "--neuer-schluessel", p], capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stderr)
      self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(p)).st_mode), 0o700)
      self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
      geheim = lies(p).strip()
      self.assertNotIn(geheim, r.stdout + r.stderr)
      self.assertIn(SG.oeffentlich(bytes.fromhex(geheim)).hex(), r.stdout)
      # 0.9.3: LIESMICH.txt daneben, zweisprachig, ohne geheimen Teil / companion text, bilingual, no secret
      lm = os.path.join(os.path.dirname(p), "LIESMICH.txt")
      self.assertEqual(stat.S_IMODE(os.stat(lm).st_mode), 0o600)
      txt = lies(lm)
      self.assertNotIn(geheim, txt)
      self.assertIn(SG.oeffentlich(bytes.fromhex(geheim)).hex()[:8] + "…", txt)
      self.assertIn("NIE VERÖFFENTLICHEN", txt); self.assertIn("NEVER PUBLISH", txt); self.assertIn("k.key ist der", txt)
      os.remove(p)                                                        # vorhandenes LIESMICH bleibt / kept
      with open(lm, "a") as f:
         f.write("eigene Notiz\n")
      r3 = subprocess.run([sys.executable, wz, "--neuer-schluessel", p], capture_output=True, text=True)
      self.assertEqual(r3.returncode, 0, r3.stderr)
      self.assertTrue(lies(lm).endswith("eigene Notiz\n"))
      geheim = lies(p).strip()
      r2 = subprocess.run([sys.executable, wz, "--neuer-schluessel", p], capture_output=True, text=True)
      self.assertNotEqual(r2.returncode, 0)
      self.assertEqual(lies(p).strip(), geheim)                           # nicht überschrieben / not overwritten
      q = lies(wz)
      self.assertNotIn("/Users/", q)
      self.assertIn("AKKUWERKZEUG_SIGNATURSCHLUESSEL", q)
      w = modul("akkuupdate_bauen_t", wz)
      self.assertFalse(os.path.realpath(w.STANDARD_SCHLUESSEL).startswith(os.path.realpath(WURZEL) + os.sep))
      shutil.rmtree(t)


class PiZertifikateLokal(unittest.TestCase):
   """Frage 10: privater CA-Schlüssel nie im RAM-Abgleich, nie auf der Netzablage. / never synced, never on the share."""

   def setUp(self):
      self.t = tempfile.mkdtemp()
      os.environ["AKKUWERKZEUG_BASIS"] = os.path.join(self.t, "var")
      os.environ["AKKUWERKZEUG_RAM"] = os.path.join(self.t, "run")
      os.environ["AKKUWERKZEUG_PI_CONF"] = os.path.join(self.t, "pi.conf")
      os.environ.pop("AKKUWERKZEUG_ZERTIFIKATE_ORDNER", None)
      with open(os.environ["AKKUWERKZEUG_PI_CONF"], "w") as f:
         f.write("ABLAGE=smb\n")
      self.ra = modul("ram_abgleich_t", os.path.join(WURZEL, "pi", "deb", "paket", "usr", "lib", "akkuwerkzeug",
                                                     "ram_abgleich.py"))
      self.ra.melden = lambda text: None
      self.ra.eingehaengt = lambda pfad: True
      self.ra.besitzer = lambda o: None

   def tearDown(self):
      for k in ("AKKUWERKZEUG_BASIS", "AKKUWERKZEUG_RAM", "AKKUWERKZEUG_PI_CONF"):
         os.environ.pop(k, None)
      shutil.rmtree(self.t, ignore_errors=True)

   def _zert(self, ordner, inhalt="geheim"):
      z = os.path.join(ordner, "pyalc7t", "Zertifikate")
      os.makedirs(z)
      for n in ("ca.key", "ca.crt", "server.key", "kette.pem", "info.json"):
         with open(os.path.join(z, n), "w") as f:
            f.write(inhalt + n)
      return z

   def test_kopieren_laesst_zertifikate_aus(self):
      q = os.path.join(self.t, "q")
      self._zert(q)
      os.makedirs(os.path.join(q, "pyalc7t", "Akkus"))
      with open(os.path.join(q, "pyalc7t", "Akkus", "a.txt"), "w") as f:
         f.write("x")
      with open(os.path.join(q, "pyalc7t", "irgendwo.key"), "w") as f:
         f.write("x")
      sqlite3.connect(os.path.join(q, "pyalc7t", "akkus.sqlite")).close()
      z = os.path.join(self.t, "z")
      self.ra.kopieren(q, z)
      self.assertTrue(os.path.isfile(os.path.join(z, "pyalc7t", "Akkus", "a.txt")))
      self.assertTrue(os.path.isfile(os.path.join(z, "pyalc7t", "akkus.sqlite")))
      self.assertFalse(os.path.exists(os.path.join(z, "pyalc7t", "Zertifikate")))
      self.assertFalse(os.path.exists(os.path.join(z, "pyalc7t", "irgendwo.key")))

   def test_holen_uebernimmt_und_raeumt_ablage(self):
      """Alte Zertifikate auf der Netzablage → lokal auf SD übernommen, auf der Ablage gelöscht, nicht im RAM.
      old certificates on the share → taken over to the SD card, deleted on the share, not in RAM."""
      ablage = self.ra.dauerhaft()
      self.assertIn(os.sep + "ablage" + os.sep, ablage)
      self._zert(ablage, "alt")
      self.ra.holen()
      lokal = os.path.join(os.environ["AKKUWERKZEUG_BASIS"], "zertifikate")
      self.assertEqual(lies(os.path.join(lokal, "ca.key")), "altca.key")
      self.assertEqual(stat.S_IMODE(os.stat(lokal).st_mode), 0o700)
      self.assertEqual(stat.S_IMODE(os.stat(os.path.join(lokal, "ca.key")).st_mode), 0o600)
      self.assertFalse(os.path.exists(os.path.join(ablage, "pyalc7t", "Zertifikate")))
      self.assertFalse(os.path.exists(os.path.join(os.environ["AKKUWERKZEUG_RAM"], "daten", "pyalc7t", "Zertifikate")))

   def test_sichern_bringt_nichts_auf_die_ablage(self):
      """Auch wenn im RAM (alter Dienst) Zertifikate liegen: die Ablage bekommt sie nicht; vorhandene lokale CA bleibt.
      even with certificates in RAM (old service) the share does not get them; an existing local CA stays."""
      ram = os.path.join(os.environ["AKKUWERKZEUG_RAM"], "daten")
      self._zert(ram, "ram")
      with open(os.path.join(os.environ["AKKUWERKZEUG_RAM"], "ram-puffer-aktiv"), "w") as f:
         f.write("x")
      lokal = os.path.join(os.environ["AKKUWERKZEUG_BASIS"], "zertifikate")
      os.makedirs(lokal)
      with open(os.path.join(lokal, "ca.key"), "w") as f:
         f.write("lokal")
      ablage = self.ra.dauerhaft()
      self._zert(ablage, "stale")                                       # Rest von früher / leftover
      self.assertEqual(self.ra.sichern(), 0)
      self.assertFalse(os.path.exists(os.path.join(ablage, "pyalc7t", "Zertifikate")))
      self.assertEqual(lies(os.path.join(lokal, "ca.key")), "lokal")

   def test_dienst_setzt_eigenen_ort(self):
      """systemd-Einheit, Startskript und postinst legen den Ort auf die SD-Karte fest (außerhalb von daten/).
      unit, start script and postinst put the place on the SD card (outside daten/)."""
      p = os.path.join(WURZEL, "pi", "deb", "paket")
      dienst = lies(os.path.join(p, "usr", "lib", "systemd", "system", "akkuwerkzeug.service"))
      self.assertIn("Environment=AKKUWERKZEUG_ZERTIFIKATE_ORDNER=/var/lib/akkuwerkzeug/zertifikate", dienst)
      self.assertIn("AKKUWERKZEUG_ZERTIFIKATE_ORDNER:=/var/lib/akkuwerkzeug/zertifikate",
                    lies(os.path.join(p, "usr", "bin", "akkuwerkzeug-dienst")))
      self.assertIn('install -d -m 0700 -o "$BENUTZER" -g "$BENUTZER" "$DATEN/zertifikate"',
                    lies(os.path.join(p, "DEBIAN", "postinst")))


class Paket(unittest.TestCase):
   deb = None

   @classmethod
   def setUpClass(cls):
      cls.ordner = tempfile.mkdtemp(prefix="krypto093-bau-")
      r = subprocess.run([sys.executable, os.path.join(WURZEL, "pi", "deb", "bauen.py"), "--ausgabe", cls.ordner,
                          "--xz-stufe", "0"], capture_output=True, text=True, timeout=600)
      assert r.returncode == 0, r.stdout + r.stderr
      cls.deb = glob.glob(os.path.join(cls.ordner, "akkuwerkzeug_*_all.deb"))[0]
      cls.pp = modul("paket_pruefen_t", os.path.join(WURZEL, "werkzeuge", "paket_pruefen.py"))

   @classmethod
   def tearDownClass(cls):
      shutil.rmtree(cls.ordner, ignore_errors=True)

   def _teile(self):
      with open(self.deb, "rb") as f:
         d = f.read()
      i, teile = 8, {}
      while i + 60 <= len(d):
         n = int(d[i + 48:i + 58])
         teile[d[i:i + 16].decode().strip()] = d[i + 60:i + 60 + n]
         i += 60 + n + (n % 2)
      return teile

   def test_inhalt_und_abhaengigkeit(self):
      t = self._teile()
      with tarfile.open(fileobj=io.BytesIO(t["control.tar.xz"])) as c:
         control = c.extractfile("./control").read().decode()
      self.assertRegex(control, r"(?m)^Depends: .*python3-cryptography")
      with tarfile.open(fileobj=io.BytesIO(t["data.tar.xz"])) as d:
         namen = d.getnames()
         readme = d.extractfile("./usr/share/doc/akkuwerkzeug/README").read().decode()
      self.assertNotIn("./usr/share/doc/akkuwerkzeug/LIESMICH.md", namen)
      self.assertFalse([n for n in namen if n.endswith(".md")])
      for muss in ("akkuwerkzeug.local:8657", "/var/lib/akkuwerkzeug", "github.com/8818freak/Akku-Werkzeug",
                   "Ersteinrichtung", "First setup", "apt install"):
         self.assertIn(muss, readme)
      for nie in ("192.168.102", "/Users/", "ZUGANG", "@", "Tobi"):
         self.assertNotIn(nie, readme)

   def test_paketpruefung_deb_sauber(self):
      self.assertEqual(self.pp.pruefen(self.deb), [])

   def test_paketpruefung_findet_geheime_schluessel(self):
      """Signaturschlüssel-Datei (64 Hex), PEM-Privatschlüssel, Ordner Signatur/Schluessel → Fund.
      signing key file (64 hex), PEM private key, folders Signatur/Schluessel → finding."""
      t = tempfile.mkdtemp()
      a = os.path.join(t, "app")
      os.makedirs(os.path.join(a, "Signatur"))
      os.makedirs(os.path.join(a, "daten"))
      with open(os.path.join(a, "daten", "unauffaellig"), "w") as f:
         f.write(os.urandom(32).hex() + "\n")
      with open(os.path.join(a, "daten", "x.txt"), "w") as f:
         f.write("-----BEGIN EC PRIVATE KEY-----\nabc\n-----END EC PRIVATE KEY-----\n")
      with open(os.path.join(a, "Signatur", "notiz"), "w") as f:
         f.write("x")
      with open(os.path.join(a, "signatur.py"), "w") as f:                 # das Modul ist erlaubt / module is fine
         f.write("OEFFENTLICHER_SCHLUESSEL = 1\n")
      funde = self.pp.pruefen(a)
      dateien = {d for d, _g in funde}
      self.assertIn(os.path.join("daten", "unauffaellig"), dateien)
      self.assertIn(os.path.join("daten", "x.txt"), dateien)
      self.assertIn(os.path.join("Signatur", "notiz"), dateien)
      self.assertNotIn("signatur.py", dateien)
      # auch in einem .deb / also inside a .deb
      puffer = io.BytesIO()
      with tarfile.open(fileobj=puffer, mode="w:xz") as tf:
         roh = (os.urandom(32).hex() + "\n").encode()
         ti = tarfile.TarInfo("./usr/lib/akkuwerkzeug/k"); ti.size = len(roh)
         tf.addfile(ti, io.BytesIO(roh))
      daten = puffer.getvalue()
      kopf = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % ("data.tar.xz", 0, 0, 0, "100644", len(daten))
      p = os.path.join(t, "x.deb")
      with open(p, "wb") as f:
         f.write(b"!<arch>\n" + kopf.encode() + daten + (b"\n" if len(daten) % 2 else b""))
      self.assertTrue(self.pp.pruefen(p))
      shutil.rmtree(t)


class Abbild(unittest.TestCase):
   def test_virtuelle_pakete_werden_aufgeloest(self):
      """pakete_holen: python3-cryptography mit virtuellen Abhängigkeiten (Provides) wird aufgelöst.
      virtual dependencies (Provides) are resolved."""
      ph = modul("pakete_holen_t", os.path.join(WURZEL, "pi", "abbild", "pakete_holen.py"))
      index = {
         "python3-serial": {"Package": "python3-serial", "Depends": "python3:any"},
         "python3-cryptography": {"Package": "python3-cryptography",
                                  "Depends": "python3-cffi-backend-api-min (<= 9729), python3-cffi-backend-api-max "
                                             "(>= 9729), libssl3t64 (>= 3.0.0), python3 (<< 3.14), python3:any"},
         "python3-cffi-backend": {"Package": "python3-cffi-backend", "Depends": "libffi8",
                                  "Provides": "python3-cffi-backend-api-9729, python3-cffi-backend-api-max (= 9729), "
                                              "python3-cffi-backend-api-min (= 9729)"},
      }
      noetig, notizen = ph.aufloesen(["python3 (>= 3.11), python3-serial, python3-cryptography, adduser, systemd"],
                                     index, {"python3", "adduser", "systemd", "libssl3t64", "libffi8"})
      self.assertEqual([n["Package"] for n in noetig], ["python3-serial", "python3-cryptography", "python3-cffi-backend"])
      # cffi-Backend schon im Grundabbild → über Provides erkannt / already in the base image → found via Provides
      noetig, notizen = ph.aufloesen(["python3-cryptography"], index,
                                     {"python3", "libssl3t64", "python3-cffi-backend"})
      self.assertEqual([n["Package"] for n in noetig], ["python3-cryptography"])
      self.assertTrue(any("python3-cffi-backend-api-min: im Grundabbild" in n for n in notizen))
      self.assertIn("python3-cryptography", lies(os.path.join(WURZEL, "pi", "deb", "paket", "DEBIAN", "control.in")))


class Abhaengigkeit(unittest.TestCase):
   def test_requirements_und_specs(self):
      for p in ("requirements.txt", os.path.join("windows", "requirements-win.txt")):
         t = lies(os.path.join(WURZEL, p))
         for paket in ("cryptography==", "cffi==", "pycparser=="):
            self.assertIn(paket, t, p)
      for s in ("ALC7000.spec", "ALC7000-win.spec", "ALC7000-linux.spec"):
         self.assertIn("'cryptography.hazmat.primitives.asymmetric.ed25519'", lies(os.path.join(WURZEL, s)), s)


if __name__ == "__main__":
   unittest.main()
