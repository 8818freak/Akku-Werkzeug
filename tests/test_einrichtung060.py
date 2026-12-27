# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Browser-Einrichtung des Dienstes, Anmeldung/Sitzungen, signierte Offline-Aktualisierung.
# Nur 127.0.0.1, nmcli/lpadmin/lpinfo sind Attrappen – nichts am System wird verändert.
# browser setup, login/sessions, signed offline update; loopback only, system tools are fakes.
import hashlib, json, os, socket, subprocess, sys, tempfile, time, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t.alccore import MAC_VERSION
from pyalc7t import konto as K, signatur as SG, einrichtung as E, httpdienst as H, zustand as Z

TESTSCHLUESSEL = bytes(range(32))


class Signatur(unittest.TestCase):
   def test_rfc8032_vektor1(self):
      sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
      self.assertEqual(SG.oeffentlich(sk).hex(), "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
      sig = SG.signieren(sk, b"")
      self.assertEqual(sig.hex()[:32], "e5564300c360ac729086e2cc806e828a")
      self.assertTrue(SG.pruefen(SG.oeffentlich(sk), b"", sig))
      self.assertFalse(SG.pruefen(SG.oeffentlich(sk), b"x", sig))

   def test_paket(self):
      pk = SG.oeffentlich(TESTSCHLUESSEL)
      p = SG.paket_bauen(TESTSCHLUESSEL, dict(version="9.9.9", plattform="pi-arm64"), b"nutzlast" * 1000)
      kopf, n = SG.paket_pruefen(p, pk)
      self.assertEqual(kopf["version"], "9.9.9"); self.assertEqual(n, b"nutzlast" * 1000)
      kaputt = bytearray(p); kaputt[-1] ^= 1
      with self.assertRaises(ValueError):
         SG.paket_pruefen(bytes(kaputt), pk)
      with self.assertRaises(ValueError):                   # fremder Schlüssel / foreign key
         SG.paket_pruefen(p, SG.oeffentlich(bytes(32)))
      d = tempfile.mkdtemp()
      f = os.path.join(d, "a.akkuupdate")
      open(f, "wb").write(p)
      kopf, lage = SG.paket_datei_pruefen(f, pk)
      self.assertEqual(open(f, "rb").read()[lage:], b"nutzlast" * 1000)
      open(f, "wb").write(bytes(kaputt))
      with self.assertRaises(ValueError):
         SG.paket_datei_pruefen(f, pk)

   def test_echter_schluessel_gesetzt(self):
      self.assertNotEqual(SG.OEFFENTLICHER_SCHLUESSEL, bytes(32))

   def test_version(self):
      self.assertTrue(SG.version_tupel("0.6.1") > SG.version_tupel("0.6.0"))
      self.assertTrue(SG.version_tupel("0.10.0") > SG.version_tupel("0.9.9"))


class Konto(unittest.TestCase):
   def setUp(self):
      self.d = tempfile.mkdtemp(); self.k = K.Konto(os.path.join(self.d, "Konto.json"))

   def test_heimnetz(self):
      for a in ("127.0.0.1", "192.168.1.5", "10.0.0.2", "172.16.4.4", "169.254.1.1", "::1", "fd00::5", "fe80::1%en0",
                "::ffff:192.168.0.2"):
         self.assertTrue(K.heimnetz(a), a)
      for a in ("8.8.8.8", "2001:4860::1", "100.64.1.1", "quatsch"):
         self.assertFalse(K.heimnetz(a), a)

   def test_passwort_sitzung_sperre(self):
      with self.assertRaises(ValueError):
         self.k.passwort_setzen("kurz")
      self.k.passwort_setzen("geheim-geheim")
      self.assertNotIn("geheim-geheim", open(self.k.pfad).read())
      self.assertEqual(os.stat(self.k.pfad).st_mode & 0o777, 0o600)
      s = self.k.anmelden("admin", "geheim-geheim", "192.168.1.2", "Test", True)
      self.assertTrue(self.k.sitzung(s)); self.assertNotIn(s, open(self.k.pfad).read())
      for _ in range(K.SPERRE_NACH):
         with self.assertRaises(ValueError):
            self.k.anmelden("admin", "falsch", "192.168.1.9")
      with self.assertRaises(ValueError) as c:
         self.k.anmelden("admin", "geheim-geheim", "192.168.1.9")
      self.assertIn("warten", str(c.exception))
      self.assertTrue(self.k.anmelden("admin", "geheim-geheim", "192.168.1.2"))     # andere Adresse geht / other address ok
      sid = self.k.sitzungen()[0]["id"]
      self.assertTrue(self.k.widerrufen(sid)); self.assertIsNone(self.k.sitzung(s))
      with self.assertRaises(ValueError):
         self.k.passwort_setzen("neu-neu-neu-neu", "falsch")
      self.k.passwort_setzen("neu-neu-neu-neu", "geheim-geheim")
      self.assertEqual(self.k.sitzungen(), [])                             # Wechsel beendet alle / change ends all

   def test_kurzsitzung_laeuft_ab(self):
      self.k.passwort_setzen("geheim-geheim")
      s = self.k.anmelden("admin", "geheim-geheim", "127.0.0.1", "kurz", False)
      self.k.d["sitzungen"][0]["zuletzt"] = "2000-01-01T00:00:00"
      self.assertIsNone(self.k.sitzung(s))
      s = self.k.anmelden("admin", "geheim-geheim", "127.0.0.1", "lang", True)
      self.k.d["sitzungen"][0]["zuletzt"] = "2000-01-01T00:00:00"
      self.assertTrue(self.k.sitzung(s))


class Benutzer(unittest.TestCase):
   """Mac-App 0.6.0: Benutzerverwaltung mit Rollen, Einzelrechten, scrypt, Übernahme der alten Datei."""
   def setUp(self):
      self.d = tempfile.mkdtemp(); self.k = K.Konto(os.path.join(self.d, "Konto.json"))

   def test_rollen_und_rechte(self):
      with self.assertRaises(ValueError):
         self.k.benutzer_anlegen("gast", "geheim-geheim", "betrachter")      # erster muß verwalten dürfen
      self.k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      self.assertTrue(json.load(open(self.k.pfad))["benutzer"][0]["hash"].startswith("scrypt$"))
      self.k.benutzer_anlegen("tobi", "tobi-tobi-tobi", "bediener")
      self.k.benutzer_anlegen("gast", "gast-gast-gast", "betrachter", rechte=dict(drucken=True))
      self.assertEqual(self.k.rechte("tobi"), {"lesen", "steuern", "drucken", "akkus"})
      self.assertEqual(self.k.rechte("gast"), {"lesen", "drucken"})
      self.k.benutzer_aendern("tobi", rechte=dict(steuern=False))
      self.assertNotIn("steuern", self.k.rechte("tobi"))
      with self.assertRaises(ValueError):
         self.k.benutzer_anlegen("Tobi", "x" * 12)                           # doppelt (Groß/klein egal)
      with self.assertRaises(ValueError):
         self.k.benutzer_loeschen("mathias")                                 # letzter Verwalter
      with self.assertRaises(ValueError):
         self.k.benutzer_aendern("mathias", rolle="bediener")
      s = self.k.anmelden("tobi", "tobi-tobi-tobi", "192.168.1.3", "Handy", True)
      self.assertEqual(self.k.sitzung(s)["benutzer"], "tobi")
      self.k.benutzer_aendern("tobi", aktiv=False)                           # gesperrt → Sitzung weg
      self.assertIsNone(self.k.sitzung(s))
      with self.assertRaises(ValueError):
         self.k.anmelden("tobi", "tobi-tobi-tobi", "192.168.1.3")
      self.k.benutzer_aendern("tobi", aktiv=True, passwort="neu-neu-neu-1")
      s2 = self.k.anmelden("tobi", "neu-neu-neu-1", "192.168.1.3")
      self.k.anmelden("mathias", "geheim-geheim", "192.168.1.4")
      self.assertEqual(self.k.alle_abmelden("tobi"), 1); self.assertIsNone(self.k.sitzung(s2))
      self.assertEqual(len(self.k.sitzungen()), 1)
      self.assertEqual(self.k.alle_abmelden(), 1)

   def test_profil(self):
      self.k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      p = self.k.profil_setzen("mathias", telefone=["21", " 22 "], meldungen=dict(fertig=True, fehler=True, warnung=False))
      self.assertEqual(p["telefone"], ["21", "22"]); self.assertFalse(p["meldungen"]["warnung"])
      with self.assertRaises(ValueError):
         self.k.profil_setzen("mathias", telefone=["21; rm"])

   def test_uebernahme_alte_datei(self):
      pf = os.path.join(self.d, "Alt.json")
      json.dump(dict(passwort=_pbkdf2("altes-passwort"), sitzungen=[], einrichtung_fertig=True), open(pf, "w"))
      k = K.Konto(pf)
      self.assertEqual([b["name"] for b in k.benutzer_liste()], ["admin"])
      self.assertTrue(k.einrichtung_fertig())
      self.assertTrue(k.anmelden("", "altes-passwort", "127.0.0.1"))        # einziger Benutzer, ohne Namen
      self.assertTrue(json.load(open(pf))["benutzer"][0]["hash"].startswith("scrypt$"))   # angehoben

   def test_sperre_je_benutzer(self):
      self.k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      for i in range(K.SPERRE_BENUTZER_NACH):
         with self.assertRaises(ValueError):
            self.k.anmelden("mathias", "falsch", "10.0.%d.1" % i)
      with self.assertRaises(ValueError) as c:
         self.k.anmelden("mathias", "geheim-geheim", "10.9.9.9")
      self.assertIn("warten", str(c.exception))


def _pbkdf2(pw):
   salz = b"s" * 16
   return "pbkdf2_sha256$1000$%s$%s" % (salz.hex(), hashlib.pbkdf2_hmac("sha256", pw.encode(), salz, 1000).hex())


class Attrappe(object):
   def __init__(self):
      self.aufrufe = []

   def __call__(self, b, eingabe=None):
      self.aufrufe.append(list(b))
      if b[:2] == ["lpinfo", "-v"]:
         return 0, "network socket\ndirect usb://DYMO/LabelWriter%20320?serial=01010112345600\n"
      if b[:2] == ["lpinfo", "-m"]:
         return 0, "lw320.ppd DYMO LabelWriter 320\ndrv:///sample.drv/generic.ppd Generic\n"
      if b[0] == "lpadmin":
         return 0, ""
      if b[0] == "lpstat":
         return 0, ""
      if b[:2] == ["ip", "-j"]:
         return 0, json.dumps([{"ifname": "lo", "addr_info": [{"local": "127.0.0.1", "prefixlen": 8, "family": "inet"}]},
                               {"ifname": "eth0", "addr_info": [{"local": "192.168.1.40", "prefixlen": 24, "family": "inet"}]}])
      if b[0] == "nmcli":
         if "show" in b:
            return 0, "Wired connection 1:802-3-ethernet:eth0\n"
         return 0, ""
      return 127, "fehlt"


class HttpEinrichtung(unittest.TestCase):
   def setUp(self):
      self.d = tempfile.mkdtemp()
      self.fake = Attrappe(); E.ausfuehren = self.fake
      from pyalc7t import drucken
      drucken.ausfuehren = self.fake
      self.neu = []
      self.e = E.Einrichtung(os.path.join(self.d, "Dienst.toml"), neu_laden=lambda: self.neu.append(1))
      self.e.konfig_schreiben(self.e.grundkonfig())
      cfg = self.e.konfig()["http"]
      self.z = Z.Zustand(); self.z.setzen([], {})
      self.srv = H.Server(self.z, dict(cfg, port=0, heimnetz=False), self.e)
      self.srv.starten()
      self.basis = "http://127.0.0.1:%d" % self.srv.port()
      self.s = ""

   def tearDown(self):
      self.srv.stoppen()
      from pyalc7t import drucken
      E.ausfuehren = E._ausfuehren_echt; drucken.ausfuehren = drucken._ausfuehren_echt

   def hole(self, pfad, daten=None, roh=None, schl=None):
      body = roh if roh is not None else (json.dumps(daten).encode() if daten is not None else None)
      r = urllib.request.Request(self.basis + pfad, data=body, method="POST" if body is not None else "GET")
      s = self.s if schl is None else schl
      if s:
         r.add_header("Authorization", "Bearer " + s)
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            inhalt = a.read()
            return a.status, (json.loads(inhalt) if a.headers.get_content_type() == "application/json" else inhalt)
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")

   def anmelden(self):
      c, d = self.hole("/api/v1/einrichtung/passwort", dict(passwort="mein-paßwort-1"))
      self.assertEqual(c, 200, d); self.s = d["schluessel"]

   def test_paßwort_zuerst(self):
      c, html = self.hole("/")
      self.assertEqual(c, 200); self.assertIn("Paßwort festlegen".encode(), html)
      self.assertFalse(self.hole("/api/v1/einrichtung/stand")[1]["passwort_gesetzt"])
      self.assertEqual(self.hole("/api/v1/einrichtung/konfig")[0], 401)
      self.assertEqual(self.hole("/api/v1/einrichtung/geraete", dict(geraete=[]))[0], 401)
      self.assertEqual(self.hole("/api/v1/einrichtung/passwort", dict(passwort="kurz"))[0], 400)
      self.anmelden()
      self.assertEqual(self.e.konfig().get("einwilligung"), time.strftime("%Y-%m-%d"))
      # zweites „erstes Paßwort“ ohne Anmeldung geht nicht / no second first password
      self.assertEqual(self.hole("/api/v1/einrichtung/passwort", dict(passwort="anderes-pw-1"), schl="-")[0], 401)
      self.assertEqual(self.hole("/api/v1/einrichtung/konfig")[0], 200)
      self.assertEqual(self.hole("/api/v1/status")[0], 200)                 # Sitzung gilt für die API / session works
      c, d = self.hole("/api/v1/anmelden", dict(passwort="falsch"), schl="-")
      self.assertEqual(c, 400)
      c, d = self.hole("/api/v1/anmelden", dict(passwort="mein-paßwort-1", dauerhaft=True, name="Bedienfeld"), schl="-")
      self.assertEqual(c, 200); zweit = d["schluessel"]
      c, d = self.hole("/api/v1/einrichtung/sitzungen")
      self.assertEqual(len(d["sitzungen"]), 2)
      sid = [x["id"] for x in d["sitzungen"] if x["name"] == "Bedienfeld"][0]
      self.assertEqual(self.hole("/api/v1/einrichtung/widerrufen", dict(id=sid))[0], 200)
      self.assertEqual(self.hole("/api/v1/status", schl=zweit)[0], 401)

   def test_benutzer_und_rechte_http(self):
      self.anmelden()                                                        # Verwalter „admin“
      c, d = self.hole("/api/v1/benutzer/anlegen", dict(name="gast", passwort="gast-gast-gast", rolle="betrachter"))
      self.assertEqual(c, 200, d)
      self.hole("/api/v1/benutzer/anlegen", dict(name="tobi", passwort="tobi-tobi-tobi", rolle="bediener"))
      c, d = self.hole("/api/v1/anmelden", dict(benutzer="gast", passwort="gast-gast-gast"), schl="-")
      gast = d["schluessel"]
      c, d = self.hole("/api/v1/anmelden", dict(benutzer="tobi", passwort="tobi-tobi-tobi"), schl="-")
      tobi = d["schluessel"]
      self.assertEqual(self.hole("/api/v1/status", schl=gast)[0], 200)
      self.assertEqual(self.hole("/api/v1/g1/k1/start", {}, schl=gast)[0], 403)        # Betrachter darf nicht
      self.assertEqual(self.hole("/api/v1/einrichtung/konfig", schl=tobi)[0], 403)     # Bediener richtet nicht ein
      self.assertEqual(self.hole("/api/v1/benutzer", schl=tobi)[0], 403)
      c, d = self.hole("/api/v1/ich", schl=tobi)
      self.assertEqual((c, d["name"], d["rolle"]), (200, "tobi", "bediener"))
      c, d = self.hole("/api/v1/ich/profil", dict(telefone=["23"]), schl=tobi)
      self.assertEqual(d["profil"]["telefone"], ["23"])
      # Token = Maschinenzugang: lesen ja, einrichten/Benutzer nein / token: read yes, setup/users no
      tok = self.e.konfig()["http"]["token"]
      self.assertEqual(self.hole("/api/v1/status", schl=tok)[0], 200)
      self.assertEqual(self.hole("/api/v1/einrichtung/konfig", schl=tok)[0], 403)
      self.assertEqual(self.hole("/api/v1/benutzer", schl=tok)[0], 403)
      self.assertEqual(self.hole("/api/v1/ich", schl=tok)[0], 403)
      # Verwalter: Rechte geben, Benutzer abmelden / admin: grant rights, log a user out
      self.assertEqual(self.hole("/api/v1/benutzer/aendern", dict(name="tobi", rechte=dict(einstellungen=True)))[0], 200)
      self.assertEqual(self.hole("/api/v1/einrichtung/konfig", schl=tobi)[0], 200)
      self.assertEqual(self.hole("/api/v1/benutzer/abmelden", dict(name="tobi"))[0], 200)
      self.assertEqual(self.hole("/api/v1/status", schl=tobi)[0], 401)
      self.assertEqual(self.hole("/api/v1/benutzer/loeschen", dict(name="admin"))[0], 400)   # sich selbst nicht
      self.assertIn(b"Benutzer verwalten", self.hole("/konto")[1])

   def test_hilfe(self):
      c, html = self.hole("/hilfe")                                          # Umleitung wird verfolgt
      # 0.9.0: drei Handbücher DE/EN / three manuals DE/EN
      self.assertEqual(c, 200); self.assertIn(b'id="lotse"', html); self.assertIn(b'id="konto"', html)
      self.assertIn(b'id="benutzer"', self.hole("/hilfe/einrichtung")[1])
      self.assertIn(b'lang="en"', self.hole("/hilfe/einrichtung?sprache=en")[1])
      self.assertIn(b'lang="en"', self.hole("/hilfe/en")[1])
      self.assertIn(b"Schnittstellen", self.hole("/hilfe/schnittstellen")[1])
      self.assertIn(b'id="treiber"', self.hole("/hilfe/treiber")[1])
      for boese in ("/hilfe/../httpdienst.py", "/hilfe/%2e%2e/konto.py", "/hilfe/de/..%2F..%2Fkonto.py",
                    "/hilfe/de/anleitung.py"):
         self.assertEqual(self.hole(boese)[0], 404, boese)

   def test_starter_wird_gemerkt(self):
      self.anmelden()
      self.z.ausfuehren = lambda g, n, a, erlaubt=False: (True, "ok")
      c, d = self.hole("/api/v1/g1/k2/start", dict(meldung_an="person", ziel="tobi"))
      self.assertEqual(c, 200, d)
      st = self.z.starter_von("g1", 2)
      self.assertEqual((st["benutzer"], st["meldung_an"], st["ziel"]), ("admin", "person", "tobi"))

   def test_nur_heimnetz(self):
      alt = K.heimnetz
      K.heimnetz = lambda a: False
      try:
         self.assertEqual(self.hole("/")[0], 403)
         self.assertEqual(self.hole("/api/v1/einrichtung/stand")[0], 403)
      finally:
         K.heimnetz = alt

   def test_assistent(self):
      self.anmelden()
      c, d = self.hole("/api/v1/einrichtung/suche")
      self.assertEqual(c, 200); self.assertTrue(any(m["schluessel"] == "alc8500-2" for m in d["modelle"]))
      self.assertEqual(d["druckeranschluesse"][0]["uri"], "usb://DYMO/LabelWriter%20320?serial=01010112345600")
      self.assertEqual(d["netz"]["adressen"][0]["adresse"], "192.168.1.40")
      c, d = self.hole("/api/v1/einrichtung/geraete", dict(geraete=[dict(name="ALC", modell="alc8500-2", port="emulator")]))
      self.assertEqual(c, 200, d)
      self.assertEqual(self.hole("/api/v1/einrichtung/geraete", dict(geraete=[dict(modell="gibtsnicht", port="x")]))[0], 400)
      c, d = self.hole("/api/v1/einrichtung/schnittstellen", dict(mqtt=dict(an=True, host="192.168.1.9", passwort="mq-geheim"),
                                                                  http=dict(drucken=True, token="boese", an=False)))
      self.assertEqual(c, 200, d)
      k = self.hole("/api/v1/einrichtung/konfig")[1]
      self.assertEqual(k["mqtt"]["passwort"], E.VERDECKT); self.assertTrue(k["http"]["drucken"])
      self.assertTrue(k["http"]["an"])                                       # Zugang bleibt / access stays
      self.hole("/api/v1/einrichtung/schnittstellen", dict(mqtt=dict(passwort=E.VERDECKT, port=1884)))
      roh = self.e.konfig()
      self.assertEqual(roh["mqtt"]["passwort"], "mq-geheim"); self.assertEqual(roh["mqtt"]["port"], 1884)
      self.assertEqual(roh["geraet"][0]["modell"], "alc8500-2")
      self.assertEqual(os.stat(self.e.konfig_pfad).st_mode & 0o777, 0o600)
      self.assertEqual(self.hole("/api/v1/einrichtung/schnittstellen", dict(mqtt=dict(an=True, host="")))[0], 400)
      # Drucker / printer
      c, d = self.hole("/api/v1/einrichtung/drucker", dict(uri="usb://DYMO/LabelWriter%20320?serial=01010112345600",
                                                            name="DYMO LW;rm -rf"))
      self.assertEqual(c, 200, d)
      lpadmin = [a for a in self.fake.aufrufe if a[0] == "lpadmin"][0]
      self.assertEqual(lpadmin[2], "DYMO_LW_rm_-rf"); self.assertIn("lw320.ppd", lpadmin)
      self.assertEqual(self.hole("/api/v1/einrichtung/drucker", dict(uri="usb://fremd"))[0], 400)
      # fertig → neu laden / done → reload
      c, d = self.hole("/api/v1/einrichtung/fertig", {})
      self.assertEqual(c, 200); time.sleep(0.8); self.assertEqual(self.neu, [1])
      c, html = self.hole("/")
      self.assertNotIn("Paßwort festlegen".encode(), html)                         # jetzt die Übersicht / now overview
      self.assertIn("Paßwort festlegen".encode(), self.hole("/einrichtung")[1])
      self.assertIn(b"Bedienfeld", self.hole("/kiosk")[1])

   def test_netz(self):
      self.anmelden()
      c, d = self.hole("/api/v1/einrichtung/netz", dict(art="fest", adresse="192.168.1.50/24", gateway="10.0.0.1"))
      self.assertEqual(c, 400)                                               # Gateway im anderen Netz
      alt = E.NETZ_PROBEZEIT_S; E.NETZ_PROBEZEIT_S = 0.3
      try:
         c, d = self.hole("/api/v1/einrichtung/netz", dict(art="fest", adresse="192.168.1.50/24", gateway="192.168.1.1"))
         self.assertEqual(c, 200, d)
         time.sleep(0.8)
         auto = [a for a in self.fake.aufrufe if a[:3] == ["nmcli", "connection", "modify"] and "auto" in a]
         self.assertTrue(auto)                                               # ohne Bestätigung zurück / reverted
         self.fake.aufrufe.clear()
         self.hole("/api/v1/einrichtung/netz", dict(art="fest", adresse="192.168.1.50/24", gateway="192.168.1.1"))
         self.assertEqual(self.hole("/api/v1/einrichtung/netz/bestaetigen", {})[1]["meldung"], "Feste Adresse bestätigt")
         time.sleep(0.8)
         self.assertFalse([a for a in self.fake.aufrufe if "auto" in a])
      finally:
         E.NETZ_PROBEZEIT_S = alt
      c, d = self.hole("/api/v1/einrichtung/netz", dict(art="wlan", ssid="Heim", passwort="12345678"))
      self.assertEqual(c, 200, d)
      self.assertEqual(self.hole("/api/v1/einrichtung/netz", dict(art="wlan", ssid="Heim", passwort="kurz"))[0], 400)

   def test_aktualisierung(self):
      self.anmelden()
      alt = SG.OEFFENTLICHER_SCHLUESSEL
      SG.OEFFENTLICHER_SCHLUESSEL = SG.oeffentlich(TESTSCHLUESSEL)
      try:
         p = SG.paket_bauen(TESTSCHLUESSEL, dict(version="99.0.0", plattform="pi-arm64"), os.urandom(300000))
         c, d = self.hole("/api/v1/einrichtung/aktualisierung", roh=p)
         self.assertEqual(c, 200, d); self.assertEqual(d["version"], "99.0.0")
         b = json.load(open(os.path.join(self.e.aktualisierung_ordner(), "bereit.json")))
         self.assertTrue(os.path.exists(b["datei"]))
         alt_p = SG.paket_bauen(TESTSCHLUESSEL, dict(version=MAC_VERSION), b"x")
         c, d = self.hole("/api/v1/einrichtung/aktualisierung", roh=alt_p)
         self.assertEqual(c, 400); self.assertIn("nicht neuer", d["meldung"])
         kaputt = bytearray(p); kaputt[200] ^= 1
         c, d = self.hole("/api/v1/einrichtung/aktualisierung", roh=bytes(kaputt))
         self.assertEqual(c, 400); self.assertIn("Signatur", d["meldung"])
         self.assertFalse(os.path.exists(os.path.join(self.e.aktualisierung_ordner(), "eingang.tmp")))
         self.assertEqual(self.hole("/api/v1/einrichtung/aktualisierung", roh=p, schl="-")[0], 401)
      finally:
         SG.OEFFENTLICHER_SCHLUESSEL = alt

   def test_zu_grosse_anfrage(self):
      self.assertEqual(self.hole("/api/v1/anmelden", roh=b"x" * 70000, schl="-")[0], 413)


class DienstEinrichtung(unittest.TestCase):
   def test_dienst_mit_einrichtung(self):
      d = tempfile.mkdtemp(); cfg = os.path.join(d, "Dienst.toml")
      s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
      open(cfg, "w").write('[dienst]\nintervall_s = 1\n\n[http]\nan = true\nheimnetz = false\nport = %d\n'
                           'token = "abcdefghijklmnop"\n' % port)
      src = os.path.join(os.path.dirname(__file__), "..", "src")
      p = subprocess.Popen([sys.executable, "-m", "pyalc7t.dienst", "--config", cfg, "--einrichtung", "--dauer", "6"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           env=dict(os.environ, PYTHONPATH=src, AKKUWERKZEUG_OHNE_QT="1"))
      try:
         html = b""
         for _ in range(40):
            try:
               html = urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=2).read(); break
            except OSError:
               time.sleep(0.2)
         self.assertIn("Paßwort festlegen".encode(), html)
      finally:
         aus = p.communicate(timeout=30)[0]
      self.assertIn("Einrichtung im Browser", aus); self.assertIn("Dienst beendet", aus)


if __name__ == "__main__":
   unittest.main()
