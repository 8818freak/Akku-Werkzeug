# -*- coding: utf-8 -*-
# Mac-App 0.9.3 (B10): HTTPS mit eigener Zertifizierungsstelle und Systemmitteilungen der Webseite bei offenem Tab.
# Zertifikat (SAN, Laufzeit, Rechte 0600, Namenseinschränkung), Server mit https auf freien Ports (nie 8657/8658 fest),
# Abruf mit einem ssl-Kontext, der NUR die eigene CA kennt, http und https parallel, „nur https“, /ca.crt,
# Ereignis-Endpunkt mit Rechten und Meldungsarten je Benutzer, Doppelmeldungs-Schutz, Kopplungscode mit Pin,
# Pi-Einstellung, Desktop-Gruppe „HTTPS“, Syntax des ausgelieferten Webseiten-Skripts (node bzw. jsc, falls da).
# Eigenes HOME, offscreen, nur 127.0.0.1, nie ein echter Browser, nichts wird am System installiert.
# 0.9.3 (B10): HTTPS with own CA and web page notifications while a tab is open. Own HOME, offscreen, loopback only.
import datetime, json, os, shutil, socket, ssl, stat, subprocess, sys, tempfile, unittest, urllib.error, urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-093-https-abcdef"
OPENSSL = shutil.which("openssl")
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"


def ca_kontext():
   """ssl-Kontext, der nur die eigene CA kennt (keine System-CAs). / context that knows only the own CA."""
   from pyalc7t import zertifikat
   k = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
   k.load_verify_locations(cadata=zertifikat.ca_pem())
   return k


def hole(url, daten=None, schl=TOKEN, kontext=None):
   """GET/POST → (Status, JSON oder Bytes). / GET/POST → (status, JSON or bytes)."""
   body = json.dumps(daten).encode() if daten is not None else None
   r = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET")
   if schl:
      r.add_header("Authorization", "Bearer " + schl)
   try:
      with urllib.request.urlopen(r, timeout=10, context=kontext) as a:
         roh = a.read()
         return a.status, (json.loads(roh) if a.headers.get("Content-Type", "").startswith("application/json") else roh)
   except urllib.error.HTTPError as x:
      return x.code, json.loads(x.read() or b"{}")


def server(einrichtung=None, **mehr):
   from pyalc7t import httpdienst as H, zustand as Z
   z = Z.Zustand(); z.setzen([], {})
   cfg = dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False, heimnetz=False)
   cfg.update(mehr)
   srv = H.Server(z, cfg, einrichtung)
   srv.starten()
   return srv


def lies(p):
   with open(p, encoding="utf-8") as f:
      return f.read()


def schreib(p, text):
   with open(p, "w", encoding="utf-8") as f:
      f.write(text)


def zert_info(pem_pfad):
   """Inhalt eines Zertifikats (CPython-Helfer, nur lesen). / certificate content (CPython helper, read only)."""
   return ssl._ssl._test_decode_cert(pem_pfad)


# =========================================================================== Zertifikat / certificate
class B10_Zertifikat(unittest.TestCase):
   def test_erzeugen_san_laufzeit_rechte(self):
      from pyalc7t import zertifikat as ZT
      d = ZT.sicherstellen(namen_ips=(["localhost", "mac.local", "akkuwerkzeug.local"], ["127.0.0.1", "192.168.102.128"]))
      self.assertTrue(d["vorhanden"] and d["erzeugt_neu"])
      o = ZT.ordner()
      self.assertEqual(stat.S_IMODE(os.stat(o).st_mode), 0o700)
      for n in ("ca.key", "server.key"):
         self.assertEqual(stat.S_IMODE(os.stat(os.path.join(o, n)).st_mode), 0o600, n)
      i = zert_info(os.path.join(o, "server.crt"))
      san = sorted(i["subjectAltName"])
      self.assertEqual(san, sorted([("DNS", "localhost"), ("DNS", "mac.local"), ("DNS", "akkuwerkzeug.local"),
                                    ("IP Address", "127.0.0.1"), ("IP Address", "192.168.102.128")]))
      tage = (ssl.cert_time_to_seconds(i["notAfter"]) - ssl.cert_time_to_seconds(i["notBefore"])) / 86400
      self.assertLessEqual(tage, 825)                                     # Apple-Regel / Apple rule
      self.assertGreater(tage, 700)
      ca = zert_info(os.path.join(o, "ca.crt"))
      self.assertGreater(ssl.cert_time_to_seconds(ca["notAfter"]) - ssl.cert_time_to_seconds(ca["notBefore"]),
                         3600 * 86400)
      # Fingerabdruck = SHA-256 des DER / fingerprint = SHA-256 of the DER
      import hashlib
      self.assertEqual(d["fingerabdruck"].replace(":", "").lower(), hashlib.sha256(ZT.ca_der()).hexdigest())
      self.assertEqual(len(d["pin"]), 43)
      # Schlüssel nie in info.json / keys never in info.json
      self.assertNotIn("PRIVATE", lies(os.path.join(o, "info.json")))

   def test_neu_bei_adressen_ca_bleibt(self):
      from pyalc7t import zertifikat as ZT
      a = ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))
      b = ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))
      self.assertFalse(b["erzeugt_neu"])                                  # nichts geändert / nothing changed
      c = ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1", "10.0.0.7"]))
      self.assertTrue(c["erzeugt_neu"])
      self.assertEqual(a["fingerabdruck"], c["fingerabdruck"])            # CA bleibt / CA stays
      self.assertIn("10.0.0.7", c["ips"])
      # info.json verloren → CA bleibt trotzdem / info.json lost → CA still stays
      os.remove(os.path.join(ZT.ordner(), "info.json"))
      self.assertEqual(ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))["fingerabdruck"], a["fingerabdruck"])
      n = ZT.neu_erzeugen_alles()
      self.assertNotEqual(n["fingerabdruck"], a["fingerabdruck"])

   def test_eigene_namen_nur_erlaubte(self):
      from pyalc7t import zertifikat as ZT
      namen, ips = ZT.eigene_namen(extra=("akkuwerkzeug.local", "8.8.8.8", "fremd.example.com", "172.20.1.2"))
      self.assertIn("akkuwerkzeug.local", namen)
      self.assertIn("172.20.1.2", ips)
      self.assertNotIn("8.8.8.8", ips)                                    # nicht privat / not private
      self.assertNotIn("fremd.example.com", namen)
      self.assertEqual(ips[0], "127.0.0.1")

   def test_cryptography_p256_und_signatur(self):
      """0.9.3: Schlüssel/Zertifikate kommen aus „cryptography“ (P-256, ECDSA-SHA256, Kette prüfbar).
      0.9.3: keys/certificates come from "cryptography" (P-256, ECDSA-SHA256, chain verifiable)."""
      from cryptography import x509
      from cryptography.hazmat.primitives.asymmetric import ec
      from pyalc7t import zertifikat as ZT
      ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))
      o = ZT.ordner()
      ca = x509.load_pem_x509_certificate(lies(os.path.join(o, "ca.crt")).encode())
      srv = x509.load_pem_x509_certificate(lies(os.path.join(o, "server.crt")).encode())
      self.assertEqual(ca.public_key().curve.name, "secp256r1")
      self.assertEqual(srv.signature_hash_algorithm.name, "sha256")
      srv.verify_directly_issued_by(ca)
      self.assertTrue(ca.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
      self.assertEqual(ca.extensions.get_extension_for_class(x509.BasicConstraints).value.path_length, 0)
      nc = ca.extensions.get_extension_for_class(x509.NameConstraints)
      self.assertFalse(nc.critical)
      self.assertIn(x509.DNSName("local"), nc.value.permitted_subtrees)
      self.assertFalse(srv.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
      self.assertIn("EC PRIVATE KEY", lies(os.path.join(o, "ca.key")))       # SEC1 wie bisher / SEC1 as before
      self.assertIsInstance(ZT._schluessel_laden(lies(os.path.join(o, "ca.key"))), ec.EllipticCurvePrivateKey)
      self.assertIsNone(ZT._schluessel_laden("Unsinn"))
      # keine Eigenbau-Kryptographie mehr / no hand-written cryptography any more
      self.assertFalse(hasattr(ZT, "_jac_plus") or hasattr(ZT, "_signieren"))

   def test_eigener_ordner_und_umzug(self):
      """0.9.3 (Frage 10): AKKUWERKZEUG_ZERTIFIKATE_ORDNER (Pi: SD-Karte) – vorhandene Zertifikate aus dem
      Datenordner werden umgezogen (CA bleibt), danach liegt im Datenordner kein Schlüssel mehr.
      0.9.3: own folder (Pi: SD card) – existing certificates move over (CA stays), no key left in the data folder."""
      from pyalc7t import zertifikat as ZT
      alt_o = ZT.ordner()
      a = ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))
      self.assertTrue(os.path.isfile(os.path.join(alt_o, "ca.key")))
      neu_o = os.path.join(tempfile.mkdtemp(), "zertifikate")
      os.environ["AKKUWERKZEUG_ZERTIFIKATE_ORDNER"] = neu_o
      try:
         self.assertEqual(ZT.ordner(), neu_o)
         b = ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))
         self.assertEqual(a["fingerabdruck"], b["fingerabdruck"])
         self.assertFalse(b["erzeugt_neu"])
         self.assertFalse(os.path.exists(alt_o))
         self.assertEqual(stat.S_IMODE(os.stat(neu_o).st_mode), 0o700)
         for n in ("ca.key", "server.key"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(neu_o, n)).st_mode), 0o600, n)
         # später auftauchende Reste im Datenordner (z. B. von der Netzablage zurückgeholt) werden entfernt
         # leftovers reappearing in the data folder (e.g. fetched back from the share) are removed
         os.makedirs(alt_o)
         schreib(os.path.join(alt_o, "ca.key"), "alt")
         c = ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))
         self.assertEqual(c["fingerabdruck"], a["fingerabdruck"])
         self.assertFalse(os.path.exists(alt_o))
      finally:
         del os.environ["AKKUWERKZEUG_ZERTIFIKATE_ORDNER"]
         shutil.rmtree(os.path.dirname(neu_o), ignore_errors=True)

   @unittest.skipUnless(OPENSSL, "openssl fehlt / missing")
   def test_alte_dateien_bleiben_lesbar(self):
      """SEC1-Schlüssel + CA von außen (wie die ersten 0.9.3-Proben) werden übernommen, nicht ersetzt.
      SEC1 key + CA from outside (like the first 0.9.3 trials) are taken over, not replaced."""
      from pyalc7t import zertifikat as ZT
      o = ZT.ordner()
      shutil.rmtree(o, ignore_errors=True)
      os.makedirs(o, mode=0o700)
      k, c = os.path.join(o, "ca.key"), os.path.join(o, "ca.crt")
      r = subprocess.run([OPENSSL, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", k],
                         capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stderr)
      self.assertIn("EC PRIVATE KEY", lies(k))
      r = subprocess.run([OPENSSL, "req", "-x509", "-new", "-key", k, "-out", c, "-days", "3650", "-subj",
                          "/O=Mathias Akku-Werkzeug/CN=Akku-Werkzeug CA Alt", "-addext",
                          "basicConstraints=critical,CA:TRUE,pathlen:0", "-addext", "keyUsage=critical,keyCertSign,cRLSign"],
                         capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stderr)
      vorher = ZT.fingerabdruck(ZT.ca_der())
      d = ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))
      self.assertEqual(d["fingerabdruck"], vorher)                        # CA bleibt / CA stays
      r = subprocess.run([OPENSSL, "verify", "-CAfile", c, os.path.join(o, "server.crt")], capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
      # Schlüssel paßt nicht zum Zertifikat → neue CA statt kaputter Kette / key does not match → new CA
      subprocess.run([OPENSSL, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", k], capture_output=True)
      self.assertNotEqual(ZT.sicherstellen(namen_ips=(["localhost"], ["127.0.0.1"]))["fingerabdruck"], vorher)

   @unittest.skipUnless(OPENSSL, "openssl fehlt / missing")
   def test_openssl_prueft_kette_und_namenseinschraenkung(self):
      from pyalc7t import zertifikat as ZT
      ZT.sicherstellen(namen_ips=(["localhost", "mac.local"], ["127.0.0.1"]))
      o = ZT.ordner()
      r = subprocess.run([OPENSSL, "verify", "-CAfile", os.path.join(o, "ca.crt"), os.path.join(o, "server.crt")],
                         capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
      r = subprocess.run([OPENSSL, "x509", "-in", os.path.join(o, "ca.crt"), "-noout", "-fingerprint", "-sha256"],
                         capture_output=True, text=True)
      self.assertIn(ZT.zustand()["fingerabdruck"], r.stdout)
      # fremder Name mit der eigenen CA signiert → abgelehnt (Namenseinschränkung)
      # foreign name signed with the own CA → rejected (name constraints)
      ca_key = ZT._schluessel_laden(lies(os.path.join(o, "ca.key")))
      ca_zert = ZT._zert_laden(lies(os.path.join(o, "ca.crt")))
      ds = ZT.schluessel_neu()
      boese, _ = ZT._zertifikat(ca_key, ca_zert.subject, ds.public_key(), ZT._name("x", "x"), 30, False,
                                ["bank.example.com"], [])
      p = os.path.join(tempfile.mkdtemp(), "boese.crt")
      schreib(p, ZT._zert_pem(boese))
      r = subprocess.run([OPENSSL, "verify", "-CAfile", os.path.join(o, "ca.crt"), p], capture_output=True, text=True)
      self.assertNotEqual(r.returncode, 0)
      self.assertTrue(any(w in (r.stdout + r.stderr).lower() for w in ("constraint", "subtree")), r.stdout + r.stderr)
      r = subprocess.run([OPENSSL, "ec", "-in", os.path.join(o, "server.key"), "-noout", "-check"],
                         capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stderr)


# =========================================================================== Server https / server https
class B10_Server(unittest.TestCase):
   def test_http_und_https_parallel(self):
      srv = server(https=True, https_port=0)
      self.addCleanup(srv.stoppen)
      hp, sp = srv.port_http(), srv.port_https()
      self.assertTrue(hp and sp and hp != sp)
      self.assertNotIn(8657, (hp, sp)); self.assertNotIn(8658, (hp, sp))
      k = ca_kontext()
      for host in ("127.0.0.1", "localhost"):
         c, r = hole("https://%s:%d/api/v1/info" % (host, sp), kontext=k)
         self.assertEqual(c, 200, host); self.assertIn("version", r)
      self.assertEqual(hole("http://127.0.0.1:%d/api/v1/info" % hp)[0], 200)
      # ohne die eigene CA: Zertifikatsfehler / without the own CA: certificate error
      with self.assertRaises(urllib.error.URLError) as x:
         hole("https://127.0.0.1:%d/api/v1/info" % sp, kontext=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
      self.assertIn("CERTIFICATE_VERIFY_FAILED", str(x.exception))
      # http auf den https-Port: Verbindung wird still beendet, Server läuft weiter
      # http to the https port: connection dropped silently, server keeps running
      with self.assertRaises((urllib.error.URLError, ConnectionError, OSError)):
         urllib.request.urlopen("http://127.0.0.1:%d/" % sp, timeout=5).close()
      self.assertEqual(hole("https://127.0.0.1:%d/api/v1/info" % sp, kontext=k)[0], 200)
      self.assertIn("https://127.0.0.1:%d/" % sp, srv.adresse())
      self.assertIn("http://127.0.0.1:%d/" % hp, srv.adresse())
      # TLS 1.2 oder neuer / TLS 1.2 or newer
      with socket.create_connection(("127.0.0.1", sp), timeout=5) as s:
         with k.wrap_socket(s, server_hostname="localhost") as t:
            self.assertIn(t.version(), ("TLSv1.2", "TLSv1.3"))

   def test_nur_https(self):
      srv = server(https=True, https_port=0, nur_https=True)
      self.addCleanup(srv.stoppen)
      self.assertEqual(srv.port_http(), 0)
      self.assertEqual(srv.port(), srv.port_https())
      self.assertEqual(hole("https://127.0.0.1:%d/api/v1/status" % srv.port_https(), kontext=ca_kontext())[0], 200)
      self.assertTrue(srv.adresse().startswith("https://"))

   def test_ohne_https_wie_bisher(self):
      srv = server()
      self.addCleanup(srv.stoppen)
      self.assertEqual(srv.port_https(), 0)
      self.assertTrue(srv.adresse().startswith("http://127.0.0.1:"))
      self.assertEqual(hole("http://127.0.0.1:%d/ca.crt" % srv.port())[0] in (200, 404), True)

   def test_ca_herunterladen_und_zustand(self):
      from pyalc7t import zertifikat as ZT
      srv = server(https=True, https_port=0)
      self.addCleanup(srv.stoppen)
      with urllib.request.urlopen("http://127.0.0.1:%d/ca.crt" % srv.port_http(), timeout=10) as a:
         self.assertEqual(a.headers.get("Content-Type"), "application/x-x509-ca-cert")
         self.assertIn("Akku-Werkzeug-CA.crt", a.headers.get("Content-Disposition"))
         self.assertEqual(a.headers.get("X-Fingerabdruck-SHA256"), ZT.zustand()["fingerabdruck"])
         pem = a.read().decode()
      self.assertEqual(pem, ZT.ca_pem())
      self.assertNotIn("PRIVATE", pem)
      c, d = hole("http://127.0.0.1:%d/api/v1/zertifikat" % srv.port_http())
      self.assertEqual(c, 200)
      self.assertTrue(d["https"] and d["vorhanden"])
      self.assertEqual(d["fingerabdruck"], ZT.zustand()["fingerabdruck"])
      self.assertFalse(d["darf_einstellen"])                              # Token darf nicht einstellen / token may not
      self.assertTrue(any(a.startswith("https://") for a in d["adressen"]))
      self.assertEqual(hole("http://127.0.0.1:%d/api/v1/zertifikat/neu" % srv.port_http(), dict(bestaetigt=True))[0], 403)
      self.assertEqual(hole("http://127.0.0.1:%d/api/v1/zertifikat" % srv.port_http(), schl=None)[0], 401)

   def test_serverzertifikat_neu_ohne_neustart(self):
      from pyalc7t import konto as K, zertifikat as ZT
      k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      srv = server(K.AppAnmeldung(k), benutzer=True, https=True, https_port=0)
      self.addCleanup(srv.stoppen)
      b = "https://127.0.0.1:%d" % srv.port_https()
      s = hole(b + "/api/v1/anmelden", dict(benutzer="chef", passwort="chef-chef-chef"), schl=None, kontext=ca_kontext())[1]["schluessel"]
      alt = lies(os.path.join(ZT.ordner(), "server.crt"))
      c, r = hole(b + "/api/v1/zertifikat/neu", dict(), schl=s, kontext=ca_kontext())
      self.assertEqual(c, 400)                                            # ohne Bestätigung / without confirmation
      c, r = hole(b + "/api/v1/zertifikat/neu", dict(bestaetigt=True), schl=s, kontext=ca_kontext())
      self.assertEqual(c, 200, r)
      self.assertNotEqual(lies(os.path.join(ZT.ordner(), "server.crt")), alt)
      self.assertEqual(hole(b + "/api/v1/info", kontext=ca_kontext())[0], 200)   # neue Kette sofort aktiv / at once
      # Desktop: Einstellen nur im Programm / desktop: settings only in the program
      c, r = hole(b + "/api/v1/zertifikat/einstellungen", dict(https=False), schl=s, kontext=ca_kontext())
      self.assertEqual(c, 409)


# =========================================================================== Ereignisse / events
class B10_Ereignisse(unittest.TestCase):
   def setUp(self):
      from pyalc7t import ereignisse
      ereignisse.leeren()

   def test_doppelmeldung_und_kennung(self):
      from pyalc7t import ereignisse as E
      a = E.aufnehmen("fertig", "G1 · Kanal 1: fertig", akku="12", geraet="g1", kanal=1)
      b = E.aufnehmen("fertig", "G1 · Kanal 1: fertig – Akku 12, 900 mAh", akku="12", geraet="g1", kanal=1)
      self.assertEqual(a, b)                                              # zusammengefaßt / merged
      c = E.aufnehmen("fertig", "G1 · Kanal 2: fertig", geraet="g1", kanal=2)
      self.assertGreater(c, a)
      l = E.liste(0)
      self.assertEqual(len(l["ereignisse"]), 2)
      self.assertIn("900 mAh", l["ereignisse"][0]["text"])               # längerer Text bleibt / longer text kept
      self.assertEqual(E.liste(a)["ereignisse"][0]["id"], c)
      self.assertEqual(E.liste(c)["ereignisse"], [])
      self.assertEqual(E.aufnehmen("unsinn", "x"), 0)
      self.assertEqual(E.liste(0, arten={"fehler"})["ereignisse"], [])
      self.assertEqual(len(E.liste(0, geraete=["g2"])["ereignisse"]), 0)

   def test_beobachter_uebergaenge(self):
      from pyalc7t import ereignisse as E, zustand as Z
      z = Z.Zustand()
      b = E.Beobachter(z); b.starten(); self.addCleanup(b.stoppen)

      def bild(code, fk="", akku="7"):
         k = dict(Z.kanal_leer(1), statuscode=code, akku=akku, kapazitaet_mah=1234.0)
         if fk:
            k["flachkopf_hinweis"] = fk
         return {"geraete": [dict(id="g1", name="ALC", kanaele=[k])]}
      b.verarbeiten(bild(2))                                              # erstes Bild nur merken / first only stored
      self.assertEqual(E.liste(0)["ereignisse"], [])
      b.verarbeiten(bild(5))
      e = E.liste(0)["ereignisse"]
      self.assertEqual([x["art"] for x in e], ["fertig"])
      self.assertIn("1234 mAh", e[0]["text"])
      self.assertIn("finished", E.liste(0, englisch=True)["ereignisse"][0]["text"])
      b.verarbeiten(bild(2))
      b.verarbeiten(bild(1, fk="Kontakt prüfen"))                         # Abbruch + Hinweis → eine Meldung
      e = E.liste(0)["ereignisse"]
      self.assertEqual([x["art"] for x in e], ["fertig", "fehler"])
      self.assertIn("kein Akku", e[1]["text"])

   def test_melden_ohne_zustellung(self):
      from pyalc7t import ereignisse as E, meldungen as MZ
      MZ.melden("erinnerung", "Fällige Akku-Aufgaben: Lagerladung: 12", text_en="Due battery tasks: storage: 12")
      e = E.liste(0)["ereignisse"]
      self.assertEqual((e[-1]["art"], e[-1]["text"]), ("erinnerung", "Fällige Akku-Aufgaben: Lagerladung: 12"))
      self.assertEqual(E.liste(0, englisch=True)["ereignisse"][-1]["text"], "Due battery tasks: storage: 12")

   def test_endpunkt_rechte_und_arten(self):
      from pyalc7t import ereignisse as E, konto as K
      k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      k.benutzer_anlegen("anna", "anna-anna-anna", "betrachter")
      k.benutzer_anlegen("otto", "otto-otto-otto", "betrachter", rechte={"lesen": False})
      srv = server(K.AppAnmeldung(k), benutzer=True)
      self.addCleanup(srv.stoppen)
      b = "http://127.0.0.1:%d/api/v1/" % srv.port()

      def an(n, p):
         return hole(b + "anmelden", dict(benutzer=n, passwort=p), schl=None)[1]["schluessel"]
      s_chef, s_anna, s_otto = an("chef", "chef-chef-chef"), an("anna", "anna-anna-anna"), an("otto", "otto-otto-otto")
      E.aufnehmen("fertig", "fertig 1", geraet="g1", kanal=1)
      E.aufnehmen("system", "Speicher knapp")
      self.assertEqual(hole(b + "ereignisse", schl=None)[0], 401)
      self.assertEqual(hole(b + "ereignisse", schl=s_otto)[0], 403)       # ohne Recht „lesen“ / without "lesen"
      c, d = hole(b + "ereignisse")                                       # Token: alle Arten / token: all kinds
      self.assertEqual((c, d["arten"], len(d["ereignisse"])), (200, None, 2))
      self.assertEqual(d["lauf"], E.LAUF)
      c, d = hole(b + "ereignisse", schl=s_anna)                          # Vorgabe ohne system / default without system
      self.assertEqual([x["art"] for x in d["ereignisse"]], ["fertig"])
      self.assertNotIn("system", d["arten"])
      # Schalter „im Browser“ je Art speichern / store the "in the browser" switch per kind
      c, d = hole(b + "ereignisse/arten", dict(browser={"fertig": False, "system": True}), schl=s_anna)
      self.assertEqual(c, 200)
      self.assertEqual((d["browser"]["fertig"], d["browser"]["system"], d["browser"]["fehler"]), (False, True, True))
      self.assertEqual([x["art"] for x in hole(b + "ereignisse", schl=s_anna)[1]["ereignisse"]], ["system"])
      self.assertFalse(k.oeffentlich("anna")["meldungen"]["system"])     # Profil unberührt / profile untouched
      c, d = hole(b + "ereignisse/arten", schl=s_anna)
      self.assertTrue(d["benutzer"]); self.assertIn("fertig", d["arten"])
      self.assertEqual(hole(b + "ereignisse/arten", dict(browser={}))[0], 409)   # Token: Browser merkt selbst
      self.assertEqual(hole(b + "ereignisse/arten", dict(browser=[1]), schl=s_anna)[0], 400)
      # seit/lauf: anderer Lauf → von vorn; gleicher Lauf → nur Neues
      # seit/lauf: other run → from the start; same run → only new entries
      letzte = hole(b + "ereignisse")[1]["letzte"]
      self.assertEqual(hole(b + "ereignisse?seit=%d&lauf=%s" % (letzte, E.LAUF))[1]["ereignisse"], [])
      self.assertEqual(len(hole(b + "ereignisse?seit=%d&lauf=alt12345" % letzte)[1]["ereignisse"]), 2)
      self.assertEqual(len(hole(b + "ereignisse?seit=0&lang=en", schl=s_chef)[1]["ereignisse"]), 1)   # chef: ohne system


# =========================================================================== Kopplung mit HTTPS / pairing with HTTPS
class B10_Kopplung(unittest.TestCase):
   def test_code_mit_pin_rueckwaertsvertraeglich(self):
      from pyalc7t import kopplung as KP, datamatrix_mini
      pin = "E9dgvzUuVpABsLGLaLL5TBnwqy3Wj74h_vjrJ8_8HR0"
      k = KP.code_neu(8657, "", "Test", adr=["192.168.102.128", "10.0.0.5", "172.16.3.4", "mbp-von-mathias.local"],
                      https_port=8658, pin=pin)
      self.assertTrue(k["inhalt"].endswith(";s=8658;f=" + pin))
      self.assertEqual(KP.zerlegen(k["inhalt"]), (["192.168.102.128", "10.0.0.5", "172.16.3.4", "mbp-von-mathias.local"],
                                                  8657, k["code"]))
      self.assertEqual(KP.zusatz(k["inhalt"]), dict(https_port=8658, pin=pin))
      self.assertEqual(len(k["inhalt"].split(":")), 4)                    # alte Apps: weiter vier Felder / old apps
      self.assertLessEqual(len(datamatrix_mini.matrix(k["inhalt"])), 48)  # paßt in den App-Dekoder / fits the decoder
      # alte App schickt den Code samt Zusatz / an old app sends the code with the suffix
      self.assertEqual(KP.einloesen(k["inhalt"].split(":")[3], "127.0.0.1")["name"], "Test")
      ohne = KP.code_neu(8657, adr=["192.168.1.2"])
      self.assertNotIn(";", ohne["inhalt"]); self.assertEqual(KP.zusatz(ohne["inhalt"]), {})
      nur = KP.code_neu(0, adr=["192.168.1.2"], https_port=8658, pin=pin)
      self.assertEqual((nur["port"], KP.zusatz(nur["inhalt"])["https_port"]), (8658, 8658))

   def test_kopplung_ueber_https_server(self):
      from pyalc7t import zertifikat as ZT
      srv = server(https=True, https_port=0, heimnetz=False)
      self.addCleanup(srv.stoppen)
      from pyalc7t import httpdienst as H
      hp, sp, pin = H.kopplung_angaben(srv)
      self.assertEqual((hp, sp, pin), (srv.port_http(), srv.port_https(), ZT.zustand()["pin"]))

   def test_webadressen_https(self):
      from pyalc7t import kopplung as KP
      w = KP.webadressen(dict(an=True, heimnetz=True, port=8700, https=True, https_port=8701), ["192.168.1.5"])
      self.assertEqual(w["adressen"], ["https://192.168.1.5:8701/", "https://127.0.0.1:8701/",
                                       "http://192.168.1.5:8700/", "http://127.0.0.1:8700/"])
      w = KP.webadressen(dict(an=True, heimnetz=True, port=8700, https=True, https_port=8701, nur_https=True), ["192.168.1.5"])
      self.assertEqual(w["adressen"], ["https://192.168.1.5:8701/", "https://127.0.0.1:8701/"])
      self.assertEqual((KP.ports(dict(https=True, nur_https=True)), KP.ports({})), ((0, 8658), (8657, 0)))


# =========================================================================== Einstellungen / settings
class B10_Einstellungen(unittest.TestCase):
   def test_pruefen(self):
      from pyalc7t import schnittstellen as S
      c = S.laden()
      self.assertEqual((c["http"]["https"], c["http"]["https_port"], c["http"]["nur_https"]), (False, 8658, False))
      c.update(einwilligung="2026-12-27")
      c["http"].update(an=True, token=TOKEN, https=True, https_port=8657)
      self.assertTrue(any("unterscheiden" in f for f in S.pruefen(c)))
      c["http"]["nur_https"] = True
      self.assertEqual(S.pruefen(c), [])
      c["http"]["https_port"] = 80
      self.assertTrue(any("HTTPS: Port" in f for f in S.pruefen(c)))

   def test_pi_einrichtung(self):
      from pyalc7t import einrichtung as E
      d = tempfile.mkdtemp()
      neu = []
      e = E.Einrichtung(os.path.join(d, "Dienst.toml"), neu_laden=lambda: neu.append(1))
      e.konfig_schreiben(e.grundkonfig())
      cfg = e.konfig()["http"]
      srv = server(e, **dict(cfg, port=0, heimnetz=False))
      self.addCleanup(srv.stoppen)
      b = "http://127.0.0.1:%d/api/v1/" % srv.port()
      hole(b + "einrichtung/passwort", dict(benutzer="admin", passwort="admin-admin-1", trotzdem=True), schl=None)
      s = hole(b + "anmelden", dict(benutzer="admin", passwort="admin-admin-1"), schl=None)[1]["schluessel"]
      c, r = hole(b + "zertifikat", schl=s)
      self.assertTrue(r["dienst"] and r["darf_einstellen"] and not r["https"])
      c, r = hole(b + "zertifikat/einstellungen", dict(https=True, https_port=8657), schl=s)
      self.assertEqual(c, 400)                                            # gleicher Port / same port
      c, r = hole(b + "zertifikat/einstellungen", dict(https=True, https_port=8658, nur_https=False), schl=s)
      self.assertEqual(c, 200, r)
      h = e.konfig()["http"]
      self.assertEqual((h["https"], h["https_port"], h["nur_https"], h["token"]), (True, 8658, False, cfg["token"]))
      import time
      time.sleep(0.8)
      self.assertEqual(neu, [1])                                          # Dienst lädt neu / service reloads
      # allgemeines Speichern der Schnittstellen ändert HTTPS nicht / generic save does not change HTTPS
      e.schnittstellen_setzen(dict(http=dict(https=False, steuern=True)))
      self.assertTrue(e.konfig()["http"]["https"])
      # Bediener ohne Recht „einstellungen“ / operator without "einstellungen"
      e.konto.benutzer_anlegen("bob", "bob-bob-bob-1", "bediener")
      s2 = hole(b + "anmelden", dict(benutzer="bob", passwort="bob-bob-bob-1"), schl=None)[1]["schluessel"]
      self.assertEqual(hole(b + "zertifikat/einstellungen", dict(https=False), schl=s2)[0], 403)
      self.assertEqual(hole(b + "zertifikat", schl=s2)[1]["darf_einstellen"], False)


# =========================================================================== Desktop / desktop
class B10_Desktop(unittest.TestCase):
   def test_gruppe_https(self):
      from PySide6 import QtGui, QtWidgets
      from pyalc7t import schnittstellendialog as SD, zertifikat as ZT
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

      class Schn(object):
         verwaltung = None
         def text(self): return "aus"
         def starten(self, c): return []
      class Alc(object):
         schnittstellen = Schn(); geraete = []; kanaele = {}
      geoeffnet = []
      alt = QtGui.QDesktopServices.openUrl
      QtGui.QDesktopServices.openUrl = staticmethod(lambda u: geoeffnet.append(u.toString()))
      self.addCleanup(lambda: setattr(QtGui.QDesktopServices, "openUrl", staticmethod(alt)))
      d = SD.SchnittstellenDialog(Alc())
      self.assertIsNotNone(d.findChild(QtWidgets.QGroupBox, "h_https"))
      self.assertFalse(d.h_https.isChecked())
      self.assertEqual(d.h_https_port.value(), 8658)
      self.assertFalse(d.h_https_sichern.isEnabled())                     # noch kein Zertifikat / no certificate yet
      d._https_erzeugen(False)
      self.assertTrue(ZT.vorhanden())
      self.assertIn(ZT.zustand()["fingerabdruck"], d.h_https_info.text())
      self.assertTrue(d.h_https_sichern.isEnabled())
      ziel = os.path.join(tempfile.mkdtemp(), "ca.crt")
      self.assertEqual(d._https_sichern(ziel), ziel)
      self.assertEqual(lies(ziel), ZT.ca_pem())
      fp = ZT.zustand()["fingerabdruck"]
      d._https_erzeugen(True, frage=False)
      self.assertNotEqual(ZT.zustand()["fingerabdruck"], fp)
      a = d._https_anleitung()
      t = a.findChild(QtWidgets.QPlainTextEdit).toPlainText()
      for wort in ("Immer vertrauen", "Vertrauenswürdige Stammzertifizierungsstellen", "CA-Zertifikat",
                   "security.enterprise_roots.enabled"):
         self.assertIn(wort, t)
      a.close()
      d.h_https.setChecked(True); d.h_https_modus.setCurrentIndex(1)
      c = d._sammeln()
      self.assertEqual((c["http"]["https"], c["http"]["nur_https"], c["http"]["https_port"]), (True, True, 8658))
      self.assertTrue(d._lokale_url().startswith("https://127.0.0.1:8658/"))
      self.assertEqual(geoeffnet, [])                                     # nichts von selbst geöffnet
      d.close()


# =========================================================================== Webseite / web page
class B10_Webseite(unittest.TestCase):
   def _skripte(self, html):
      import re
      return re.findall(r"<script>(.*?)</script>", html, re.S)

   def test_skripte_vorhanden_und_syntax(self):
      from pyalc7t import webseiten as W, httpdienst as H
      seiten = {"konto": W.ausliefern(W.KONTO).decode(), "einrichtung": W.ausliefern(W.EINRICHTUNG).decode(),
                "start": W.ausliefern(H.WEBSEITE).decode(), "lotse": W.ausliefern(W.LOTSE).decode()}
      for name, html in seiten.items():
         self.assertIn("function mittRunde()", html, name)               # Mitteilungen auf jeder Seite / every page
         self.assertNotIn("serviceWorker", html, name)                    # kein Push / no push
         self.assertNotIn("PushManager", html, name)
      self.assertIn('id="k_mitt"', seiten["konto"]); self.assertIn('id="k_https"', seiten["konto"])
      self.assertIn("b10Start", seiten["konto"]); self.assertIn('id="https_einr"', seiten["einrichtung"])
      self.assertIn("ereignisse?seit=", seiten["konto"])
      self.assertIn("isSecureContext", seiten["konto"])
      pruefer = shutil.which("node") or (JSC if os.path.exists(JSC) else None)
      if not pruefer:
         self.skipTest("weder node noch jsc / neither node nor jsc")
      tmp = tempfile.mkdtemp()
      for name, html in seiten.items():
         for i, s in enumerate(self._skripte(html)):
            p = os.path.join(tmp, "%s_%d.js" % (name, i))
            with open(p, "w", encoding="utf-8") as f:
               f.write(s)
            if pruefer.endswith("node"):
               r = subprocess.run([pruefer, "--check", p], capture_output=True, text=True, timeout=60)
            else:
               r = subprocess.run([pruefer, "-e", "new Function(read(%s)); print('ok')" % json.dumps(p)],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, "%s: %s%s" % (p, r.stdout, r.stderr))

   def test_texte_de_en(self):
      from pyalc7t import texte as T
      for k in ("https.anl_mac", "https.anl_windows", "https.anl_android", "https.anl_firefox", "mitt.unsicher",
                "mitt.erlauben", "https.app_gepinnt"):
         self.assertNotEqual(T.t(k, "de"), k); self.assertNotEqual(T.t(k, "en"), T.t(k, "de"))
      self.assertIn("Immer vertrauen", T.t("https.anl_mac", "de"))
      self.assertIn("HTTPS", T.t("mitt.unsicher", "de"))


if __name__ == "__main__":
   unittest.main()
