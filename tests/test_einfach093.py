# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Rolle „Einfach“ – Rolle und Migration (Konto.json), Durchsetzung im Dienst (Freigabeliste: JEDER
# bekannte Schnittstellenpfad außerhalb der Liste gibt 403, auch künftige), Lotse-Einschränkungen (nur Programm des
# Lotsen, nur „Voll machen“/nächster Schritt, nur eigene Pläne abbrechen), Startseite /einfach mit Umleitung, Ablauf
# scannen → einlegen → Start → fertig → herausnehmen mit einer Lotse-Attrappe (ohne Gerät, ohne Fenster).
# Eigenes HOME, HTTP nur 127.0.0.1 mit freiem Port, nie ein echter Drucker oder eine echte Schnittstelle.
# Mac app 0.9.3: role "Simple" – role and migration, enforcement in the service (allow list: EVERY known interface
# path outside the list gives 403, future ones too), pilot restrictions, start page /einfach with redirect, flow
# scan → insert → start → done → remove with a pilot stand-in (no device, no window). Own HOME, loopback only.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json, os, re, subprocess, sys, tempfile, types, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *            # noqa: E402,F401

TOKEN = "testtoken-093-einfach-xyz"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"


def hole(srv, pfad, daten=None, schl=TOKEN, methode=None, kopf=None):
   """HTTP-Anfrage an den Testdienst, Antwort als (Code, JSON bzw. Text). / HTTP request to the test service, answer as (code, JSON or text)."""
   body = json.dumps(daten).encode() if daten is not None else None
   r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                              method=methode or ("POST" if body is not None else "GET"))
   if schl:
      r.add_header("Authorization", "Bearer " + schl)
   for k, v in (kopf or {}).items():
      r.add_header(k, v)
   try:
      with urllib.request.urlopen(r, timeout=10) as a:
         roh = a.read()
         return a.status, (json.loads(roh) if a.headers.get("Content-Type", "").startswith("application/json")
                           else roh.decode("utf-8", "replace"))
   except urllib.error.HTTPError as x:
      roh = x.read() or b"{}"
      try:
         return x.code, json.loads(roh)
      except ValueError:
         return x.code, {}


def akku_anlegen(nr, typ=AKKU_TYP_NIMH, zellen=1, cnenn=2.0):
   """Akku mit eigener Vorlage in der Test-Datenbank anlegen. / create a battery with its own template in the test database."""
   from pyalc7t import akkudb
   name = "T-%s" % nr
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


def kanal(nr=1, code=1, akku="", **mehr):
   """Kanaleintrag des Zustandsbilds mit Statuscode und Akku. / channel entry of the snapshot with status code and battery."""
   from pyalc7t import zustand as Z
   k = Z.kanal_leer(nr)
   k.update(statuscode=code, status=Z.STATUSCODES[code], laeuft=code in (2, 3, 4), fertig=code == 5,
            fehler=code == 6, akku=akku, **mehr)
   return k


def geraet(*kanaele):
   """Geräteeintrag g1 (ALC 7000 Expert) mit den gegebenen Kanälen. / device entry g1 with the given channels."""
   return dict(id="g1", nr=1, name="ALC 7000 Expert", modell="ALC 7000", treiber="alc7000", kennung="",
               verbunden=True, schreiben_freigegeben=True, kanaele=list(kanaele))


class Attrappe(object):
   """Lotse-Quelle ohne Gerät: fester Vorschlag g1 · Kanal 1, Spannung einstellbar, Start wird mitgeschrieben.
   pilot source without device: fixed suggestion, adjustable voltage, start is recorded."""
   programmiert = True

   def __init__(self):
      """Startwerte: Spannung paßt, Kanal frei. / initial values: voltage fits, channel free."""
      self.u = 1.30
      self.frei = True
      self.starts = []

   def bewerten(self, a, zweck):
      """Fester Vorschlag bzw. belegter Kanal. / fixed suggestion or busy channel."""
      x = dict(gid="g1", geraet=1, kanal=1, titel="ALC 7000 Expert · Kanal 1", titel_en="ALC 7000 Expert · channel 1",
               programm=1, programm_name="Laden", ilad=1.0, ientl=0.4, dauer_s=5400, belegt=not self.frei,
               restzeit_s=None if self.frei else 1800)
      return dict(zweck=zweck, vorschlag=x if self.frei else None, belegt_besser=None if self.frei else x,
                  alternativen=[], ungeeignet=[], alle=[x], nicht_verbunden_besser=None, nicht_verbunden=[])

   def spannung(self, gid, kanal):
      """Eingestellte Spannung. / configured voltage."""
      return self.u

   def starten(self, nummer, zweck, gid, kanal, ilad=None, ientl=None, programm=None, benutzer=""):
      """Start mitschreiben und Plan anlegen. / record the start and create the plan."""
      from pyalc7t import lotse as L
      self.starts.append(dict(nummer=nummer, zweck=zweck, gid=gid, kanal=kanal, ilad=ilad, ientl=ientl,
                              programm=programm, benutzer=benutzer))
      L.plan_anlegen(nummer, zweck, gid, kanal, benutzer)
      return True, "gestartet"


def neues_konto():
   """Kontodatei mit Verwalter, Einfach-Benutzerin und Bediener. / account file with admin, simple user and operator."""
   from pyalc7t import konto as K
   k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
   k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
   k.benutzer_anlegen("anna", "anna-anna-anna", "einfach")
   k.benutzer_anlegen("bert", "bert-bert-bert", "bediener")
   return k


def server(konto, z=None, **mehr):
   """Testdienst wie im Desktop-Programm (Benutzeranmeldung an) auf freiem Port. / test service like the desktop program on a free port."""
   from pyalc7t import httpdienst as H, konto as K, zustand as Z
   if z is None:
      z = Z.Zustand(); z.setzen([geraet(kanal(1), kanal(2))], {})
   cfg = dict(port=0, token=TOKEN, steuern=True, webseite=True, drucken=True, heimnetz=False, benutzer=True)
   cfg.update(mehr)
   srv = H.Server(z, cfg, K.AppAnmeldung(konto))
   srv.starten()
   return srv


def anmelden(srv, name):
   """Anmelden und Sitzungsschlüssel holen. / sign in and get the session key."""
   c, d = hole(srv, "/api/v1/anmelden", dict(benutzer=name, passwort=name + "-" + name + "-" + name), schl=None)
   assert c == 200, d
   return d["schluessel"]


def plaene_leeren():
   """Alle Lotse-Pläne entfernen. / remove all pilot plans."""
   from pyalc7t import lotse as L
   for p in L.plaene():
      L.plan_entfernen(p["nummer"])


# =========================================================================== Rolle, Einzelrechte, Migration
class A_Rolle(unittest.TestCase):
   """Rolle, Einzelrechte, Migration. / role, single rights, migration."""
   def test_rolle_und_rechte(self):
      """Rolle „Einfach“ mit lesen/steuern/drucken, Meldungen ab Werk. / role with read/control/print, default notifications."""
      from pyalc7t import konto as K
      self.assertEqual(K.ROLLEN["einfach"][1], {"lesen", "steuern", "drucken"})
      self.assertEqual(list(K.ROLLEN), ["betrachter", "einfach", "bediener", "verwalter"])
      k = neues_konto()
      self.assertTrue(k.einfach("anna")); self.assertFalse(k.einfach("bert")); self.assertFalse(k.einfach("chef"))
      self.assertTrue(k.oeffentlich("anna")["einfach"])
      self.assertEqual(k.rechte("anna"), {"lesen", "steuern", "drucken"})
      # neue Einfach-Benutzer: „fertig“, „fehlgeschlagen“ und (Entscheidung 27.12.2026) „Ladelotse“; andere Rollen
      # nur „fertig“ und „fehlgeschlagen“ / new simple users: done, failed and (decision) pilot; other roles done+failed
      self.assertEqual(k.oeffentlich("anna")["meldungen"], K.MELDUNGEN_STANDARD_EINFACH)
      self.assertEqual({a for a, an in K.MELDUNGEN_STANDARD_EINFACH.items() if an}, {"fertig", "fehler", "lotse"})
      self.assertEqual({a for a, an in K.MELDUNGEN_STANDARD.items() if an}, {"fertig", "fehler"})

   def test_einzelrechte_nur_entziehen(self):
      """Bei „Einfach“ wirken zusätzliche Einzelrechte nicht; Entziehen geht. / additions ignored, removal works."""
      from pyalc7t import konto as K
      k = neues_konto()
      b = k.benutzer_anlegen("carl", "carl-carl-carl", "einfach", rechte=dict(akkus=True, benutzer=True, drucken=False))
      self.assertEqual(b["einzel"], {"drucken": False})
      self.assertEqual(set(b["rechte"]), {"lesen", "steuern"})
      # Bediener mit Zusatzrecht wird „Einfach“ → Zusatzrecht fällt weg / extra right vanishes
      k.benutzer_aendern("bert", rechte=dict(einstellungen=True))
      self.assertIn("einstellungen", k.rechte("bert"))
      k.benutzer_aendern("bert", rolle="einfach")
      self.assertEqual(k.rechte("bert"), {"lesen", "steuern", "drucken"})
      self.assertEqual(K.Konto(k.pfad).oeffentlich("bert")["einzel"], {})
      # auch eine von Hand bearbeitete Datei gibt keine Zusatzrechte / a hand-edited file gives no extras either
      self.assertEqual(K.rechte_aus("einfach", dict(einstellungen=True, benutzer=True)), {"lesen", "steuern", "drucken"})
      # Einfach-Benutzer kann nie der erste (einzige Verwalter) sein / never the first user
      k2 = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      with self.assertRaises(ValueError):
         k2.benutzer_anlegen("x", "xxxxxxxxxxxx", "einfach", rechte=dict(benutzer=True))

   def test_migration_bestehende_konten_unveraendert(self):
      """Alte Kontodatei: Rollen und Einzelrechte bleiben, nichts wird umgeschrieben. Unbekannte Rolle (ältere
      Fassung liest „einfach“) gibt nur „lesen“. / old file stays as it is; unknown role gives only "lesen"."""
      from pyalc7t import konto as K
      p = os.path.join(tempfile.mkdtemp(), "Konto.json")
      alt = dict(benutzer=[
         dict(name="chef", hash=K.hash_bilden("chef-chef-chef"), rolle="verwalter", rechte={}, aktiv=True),
         dict(name="bert", hash=K.hash_bilden("b"), rolle="bediener", rechte={"einstellungen": True, "akkus": False},
              aktiv=True, meldungen=dict(fertig=True, fehler=True, warnung=True)),
         dict(name="vera", hash=K.hash_bilden("v"), rolle="betrachter", rechte={"drucken": True}, aktiv=False)],
         sitzungen=[], einrichtung_fertig=True)
      with open(p, "w", encoding="utf-8") as f:
         json.dump(alt, f)
      k = K.Konto(p)
      self.assertEqual(k.rechte("bert"), {"lesen", "steuern", "drucken", "einstellungen"})
      self.assertEqual(k.oeffentlich("vera")["rechte"], ["drucken", "lesen"])
      self.assertTrue(k.oeffentlich("bert")["meldungen"]["warnung"])
      k.sprache_setzen("chef", "en")                       # irgendein Speichern / any save
      with open(p, encoding="utf-8") as f:
         neu = json.load(f)
      for a, n in zip(alt["benutzer"], neu["benutzer"]):
         for f_ in ("name", "rolle", "rechte", "aktiv", "hash"):
            self.assertEqual(a[f_], n[f_], (a["name"], f_))
      # Rückfall für ältere Fassungen: unbekannte Rolle = Betrachter / fallback: unknown role = viewer
      self.assertEqual(K.rechte_aus("gibtsnicht", {}), {"lesen"})


# =========================================================================== Durchsetzung im Dienst / enforcement
def alle_pfade():
   """Alle Pfade, die httpdienst.py kennt: Listen-Literale aus dem Quelltext, mit und ohne die bekannten Vorsilben,
   dazu die Pfade mit Platzhaltern. Neue Pfade landen so automatisch im Test.
   all paths httpdienst.py knows: list literals from the source, with and without the known prefixes, plus paths
   with placeholders. New paths thus end up in the test automatically."""
   from pyalc7t import httpdienst
   with open(httpdienst.__file__, encoding="utf-8") as f:
      q = f.read()
   teile = set()
   for m in re.finditer(r'\[\s*("[a-z0-9_.]+"(?:\s*,\s*"[a-z0-9_.]+")*)\s*\]', q):
      teile.add(tuple(re.findall(r'"([a-z0-9_.]+)"', m.group(1))))
   vorsilben = {(), ("lotse",), ("einrichtung",), ("ich",), ("benutzer",), ("zugaenge",), ("etikett",),
                ("geraete",), ("gast",), ("auswertung",), ("akkus",), ("einfach",), ("etikett", "warteschlange")}
   pfade = set()
   for t in teile:
      if t and t[0] in ("api", "v1"):
         continue
      for v in vorsilben:
         pfade.add(v + t)
   pfade |= {("g1", "k1", "start"), ("g1", "k1", "stopp"), ("g1", "k1", "stop"), ("kurve", "g1", "1"),
             ("geraet", "g1"), ("geraete", "g1", "name"), ("akkus", "12"), ("akkus", "12", "bearbeiten"),
             ("akkus", "12", "kurve"), ("akkus", "12", "bericht"), ("akkus", "12", "einsatzort"),
             ("akkus", "neu"), ("akkus", "typ"), ("akkus", "auswahl"), ("akkutypen", "suche"), ("aktualisierung",),
             ("aktualisierung", "app.apk"), ("unterlagen",), ("ueber",), ("fuehler",), ("erinnerungen",),
             ("gibts", "nicht", "neu")}
   return sorted(pfade)


class B_Durchsetzung(unittest.TestCase):
   """Durchsetzung der Freigabeliste im Dienst. / enforcement of the allow list in the service."""
   @classmethod
   def setUpClass(cls):
      """Testdienste (Programm und Dienst) mit angemeldeten Benutzern. / test services with signed-in users."""
      cls.k = neues_konto()
      cls.srv = server(cls.k)
      cls.anna = anmelden(cls.srv, "anna")
      cls.chef = anmelden(cls.srv, "chef")
      # Dienst mit Einrichtung (Raspberry Pi): dort gibt es auch einrichtung/… / service with setup: einrichtung/… too
      from pyalc7t import einrichtung as E, httpdienst as H, zustand as Z
      cls.e = E.Einrichtung(os.path.join(tempfile.mkdtemp(), "Dienst.toml"))
      cls.e.konto.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
      cls.e.konto.benutzer_anlegen("anna", "anna-anna-anna", "einfach")
      z = Z.Zustand(); z.setzen([geraet(kanal(1))], {})
      cls.dienst = H.Server(z, dict(port=0, token=TOKEN, steuern=True, webseite=True, drucken=True), cls.e)
      cls.dienst.starten()
      cls.anna_d = anmelden(cls.dienst, "anna")

   @classmethod
   def tearDownClass(cls):
      """Testdienste beenden. / stop the test services."""
      cls.srv.stoppen()
      cls.dienst.stoppen()

   # vor jeder Anmeldung erreichbar (Anmelden, Koppeln per Code, erster Verwalter) / reachable before any sign-in
   OEFFENTLICH = {("anmelden",), ("koppeln",), ("einrichtung", "passwort"), ("einrichtung", "stand")}

   def test_jeder_pfad_ausserhalb_der_freigabe_ist_403(self):
      from pyalc7t import einfach as EF
      pfade = alle_pfade()
      self.assertGreater(len(pfade), 150)
      geprueft = 0
      for srv, schl, desktop in ((self.srv, self.anna, True), (self.dienst, self.anna_d, False)):
         for p in pfade:
            if p in self.OEFFENTLICH:
               continue
            for methode in ("POST", "GET"):
               if EF.erlaubt(methode, p):
                  continue
               c, d = hole(srv, "/api/v1/" + "/".join(p), {} if methode == "POST" else None, schl=schl,
                           methode=methode)
               if desktop and p[:1] == ("einrichtung",) and c == 404:
                  continue                    # gibt es im Programm gar nicht / does not exist in the program
               self.assertEqual(c, 403, (desktop, methode, p, d))
               self.assertEqual(d.get("code"), "einfach", (desktop, methode, p, d))
               geprueft += 1
      self.assertGreater(geprueft, 600)
      # auch die Kurzform ohne v1 / also the short form without v1
      self.assertEqual(hole(self.srv, "/api/benutzer/anlegen", dict(name="x"), schl=self.anna)[0], 403)

   def test_beispiele_aus_dem_auftrag(self):
      """Beispiele: eigene Ströme, ändern, löschen, Einstellungen, Benutzer → 403. / examples → 403."""
      a = self.anna
      for pfad, daten in (("/api/v1/g1/k1/start", dict(ilad=3.0)),                     # eigene Ströme
                          ("/api/v1/akkus/12/bearbeiten", dict(ausgemustert=True)),      # Akku ändern/ausmustern
                          ("/api/v1/gast/entfernen", dict(akku="G-1")),                  # löschen
                          ("/api/v1/benutzer/anlegen", dict(name="x", passwort="y")),    # Benutzer
                          ("/api/v1/benutzer/passwortregeln", dict(laenge=1)),
                          ("/api/v1/geraete/g1/name", dict(anzeigename="x")),
                          ("/api/v1/ich/profil", dict(meldungen=dict(warnung=True))),
                          ("/api/v1/zugaenge/token_neu", dict(bestaetigt=True)),
                          ("/api/v1/etikett/warteschlange/leeren", {}),
                          ("/api/v1/lotse/plan_entfernen", dict(akku="1")),
                          ("/api/v1/lotse/erstaufnahme", dict(akku="1"))):
         c, d = hole(self.srv, pfad, daten, schl=a)
         self.assertEqual(c, 403, (pfad, d))
         self.assertIn("einfachen Oberfläche", d["meldung"])
      for pfad in ("/api/v1/g1/k1/start", "/api/v1/kurve/g1/1", "/api/v1/auswertung/laeufe?akku=1", "/api/v1/zugaenge",
                   "/api/v1/benutzer", "/api/v1/geraete", "/api/v1/akkus/12"):
         self.assertEqual(hole(self.srv, pfad, schl=a)[0], 403, pfad)              # auch Lesen / reading too
      # Dienst: Einstellungen / service: settings
      for pfad, daten in (("/api/v1/einrichtung/schnittstellen", dict(steuern=True)), ("/api/v1/einrichtung/netz", {}),
                          ("/api/v1/einrichtung/fertig", {}), ("/api/v1/einrichtung/geraete", dict(geraete=[]))):
         c, d = hole(self.dienst, pfad, daten, schl=self.anna_d)
         self.assertEqual((c, d.get("code")), (403, "einfach"), (pfad, d))
      self.assertEqual(hole(self.dienst, "/api/v1/einrichtung/konfig", schl=self.anna_d)[0], 403)
      self.assertEqual(hole(self.srv, "/api/v1/benutzer/anlegen", dict(name="x"), schl=a,
                            kopf={"Accept-Language": "en"})[1]["meldung"],
                       "This is not possible in the simple interface. Please ask an operator or administrator.")

   def test_erlaubtes_geht(self):
      """Freigegebene Pfade antworten, Verwalter und Token unberührt. / allowed paths answer, admin and token unaffected."""
      a = self.anna
      for pfad in ("/api/v1/info", "/api/v1/status", "/api/v1/einfach/stand", "/api/v1/lotse/plaene",
                   "/api/v1/ich", "/api/v1/ich/sprache", "/api/v1/meldungen", "/api/v1/scan?text=1"):
         c, d = hole(self.srv, pfad, schl=a)
         self.assertEqual(c, 200, (pfad, d))
      self.assertTrue(hole(self.srv, "/api/v1/ich", schl=a)[1]["einfach"])
      self.assertTrue(hole(self.srv, "/api/v1/ich/sprache", schl=a)[1]["einfach"])
      self.assertFalse(hole(self.srv, "/api/v1/ich/sprache", schl=self.chef)[1]["einfach"])
      c, d = hole(self.srv, "/api/v1/ich/sprache", dict(sprache="en"), schl=a)
      self.assertEqual(c, 200, d)
      hole(self.srv, "/api/v1/ich/sprache", dict(sprache=""), schl=a)
      # Etikett: Recht da, Drucker unbekannt → 400 mit Grund (nicht 403) / right present, unknown printer → 400
      c, d = hole(self.srv, "/api/v1/etikett", dict(akkus=["1"], drucker="gibtsnicht-093"), schl=a)
      self.assertEqual(c, 400, d)
      # Verwalter und Token bleiben unberührt / admin and token unaffected
      self.assertEqual(hole(self.srv, "/api/v1/benutzer", schl=self.chef)[0], 200)
      self.assertEqual(hole(self.srv, "/api/v1/kurve/g1/1")[0], 200)

   def test_freigabeliste_ohne_gefaehrliches(self):
      """Freigabeliste enthält keine Lösch-/Einstellungspfade. / allow list holds no delete/settings paths."""
      from pyalc7t import einfach as EF
      for p in EF.ERLAUBT_SCHREIBEN:
         self.assertNotIn(p[0], ("benutzer", "einrichtung", "zugaenge", "geraete", "akkus", "gast", "auswertung"), p)
         self.assertNotIn(p, (("lotse", "plan_entfernen"), ("ich", "profil"), ("etikett", "warteschlange", "leeren")))
      self.assertFalse(EF.erlaubt("PUT", ("status",)))
      self.assertFalse(EF.erlaubt("DELETE", ("einfach", "stand")))


# =========================================================================== Ablauf mit Lotse-Attrappe / flow
class C_Ablauf(unittest.TestCase):
   """Ablauf mit Lotse-Attrappe. / flow with a pilot stand-in."""
   def setUp(self):
      """Dienst mit Lotse-Attrappe und zwei Testakkus. / service with pilot stand-in and two test batteries."""
      from pyalc7t import zustand as Z
      plaene_leeren()
      akku_anlegen("E1"); akku_anlegen("E2")
      self.k = neues_konto()
      self.z = Z.Zustand(); self.z.setzen([geraet(kanal(1), kanal(2))], {})
      self.q = Attrappe(); self.z.lotse = self.q
      self.srv = server(self.k, self.z)
      self.addCleanup(self.srv.stoppen)
      self.addCleanup(plaene_leeren)
      self.anna = anmelden(self.srv, "anna")

   def test_scannen_einlegen_start_fertig_herausnehmen(self):
      """Ganzer Ablauf bis zur Quittung. / whole flow up to the acknowledgement."""
      a = self.anna
      c, v = hole(self.srv, "/api/v1/einfach/vorschlag?akku=E1", schl=a)
      self.assertEqual(c, 200, v)
      self.assertEqual((v["akku"], v["zweck"], v["kanal"]["gid"], v["kanal"]["kanal"]), ("E1", "voll", "g1", 1))
      self.assertEqual(v["meldung"], "Akku in ALC 7000 Expert · Kanal 1 einlegen.")
      self.assertEqual(v["kanal"]["dauer_text"], "1:30 h")
      # Start mit Strömen/Programm vom Aufrufer: im Dienst verworfen / currents/program from the caller dropped
      c, d = hole(self.srv, "/api/v1/einfach/start", dict(akku="E1", geraet="g1", kanal=1, ilad=5, programm=3), schl=a)
      self.assertEqual(c, 200, d)
      s = self.q.starts[-1]
      self.assertEqual((s["ilad"], s["ientl"], s["programm"], s["zweck"], s["benutzer"]), (None, None, None, "voll", "anna"))
      # eigener Plan steht auf der Startseite / own plan on the start page
      c, st = hole(self.srv, "/api/v1/einfach/stand", schl=a)
      self.assertEqual([p["nummer"] for p in st["plaene"]], ["E1"])
      self.assertTrue(st["einfach"]); self.assertTrue(st["steuern"]); self.assertTrue(st["drucken"])
      # zweiter Start desselben Akkus → 409 / second start → 409
      self.assertEqual(hole(self.srv, "/api/v1/einfach/start", dict(akku="E1", geraet="g1", kanal=1), schl=a)[0], 409)
      self.assertIn("läuft schon", hole(self.srv, "/api/v1/einfach/vorschlag?akku=E1", schl=a)[1]["meldung"])
      # Kanal läuft → gelb mit Restzeit / running → yellow with remaining time
      self.z.setzen([geraet(kanal(1, 2, "E1", restzeit_s=1800), kanal(2))], {})
      t1 = hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["kacheln"][0]
      self.assertEqual((t1["ampel"], t1["symbol"], t1["text"]), ("laeuft", "\u25b6", "Läuft – noch etwa 30 min"))
      self.assertFalse(t1["quittieren"])
      # fertig → grün „Akku fertig – herausnehmen“ mit Quittung / done → green with acknowledgement
      self.z.setzen([geraet(kanal(1, 5, "E1"), kanal(2))], {})
      t1 = hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["kacheln"][0]
      self.assertEqual((t1["ampel"], t1["text"], t1["quittieren"]), ("fertig", "Akku fertig – herausnehmen", True))
      self.assertEqual(t1["symbol"], "\u2714")
      c, d = hole(self.srv, "/api/v1/einfach/quittieren", dict(geraet="g1", kanal=1), schl=a)
      self.assertEqual(c, 200, d)
      t1 = hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["kacheln"][0]
      self.assertEqual((t1["ampel"], t1["quittiert"]), ("frei", True))
      # freier Kanal: nichts zu quittieren / free channel: nothing to acknowledge
      self.assertEqual(hole(self.srv, "/api/v1/einfach/quittieren", dict(geraet="g1", kanal=2), schl=a)[0], 409)
      # neuer Vorgang im Kanal → Quittung verfällt / new process → acknowledgement expires
      self.z.setzen([geraet(kanal(1, 2, "E2"), kanal(2))], {})
      self.assertEqual(hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["kacheln"][0]["ampel"], "laeuft")
      self.z.setzen([geraet(kanal(1, 5, "E2"), kanal(2))], {})
      self.assertEqual(hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["kacheln"][0]["ampel"], "fertig")

   def test_problem_mit_hinweis_und_englisch(self):
      """Problem-Ampel mit Zusatzhinweis aus dem Kanal, englisch, Gerät aus. / problem light with channel hint, English, device off."""
      a = self.anna
      self.z.setzen([geraet(kanal(1, 6, "E1", abbruch_hinweis="Flachkopf-Zelle – Kontakt prüfen"), kanal(2))], {})
      t1 = hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["kacheln"][0]
      self.assertEqual((t1["ampel"], t1["symbol"], t1["text"]), ("problem", "\u26a0", "Problem"))
      self.assertIn("herausnehmen, Kontakt prüfen, neu einlegen", t1["anweisung"])
      self.assertEqual(t1["hinweis"], "Flachkopf-Zelle – Kontakt prüfen")
      self.assertTrue(t1["quittieren"])
      t1 = hole(self.srv, "/api/v1/einfach/stand?lang=en", schl=a)[1]["kacheln"][0]
      self.assertIn("check the contacts", t1["anweisung"])
      # Gerät nicht verbunden → „Ladegerät aus“ / device not connected → "charger off"
      g = geraet(kanal(1, 0), kanal(2, 0)); g["verbunden"] = False
      self.z.setzen([g], {})
      t1 = hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["kacheln"][0]
      self.assertEqual((t1["ampel"], t1["text"]), ("aus", "Ladegerät aus"))

   def test_fehlertexte_mit_handlungsanweisung(self):
      """Fehlertexte mit Handlungsanweisung. / error texts with instruction."""
      a = self.anna
      # Akku sitzt nicht / keine Spannung → kein Start / no voltage → no start
      self.q.u = 0.0
      c, d = hole(self.srv, "/api/v1/einfach/start", dict(akku="E1", geraet="g1", kanal=1), schl=a)
      self.assertEqual((c, d["code"]), (409, "spannung"), d)
      self.assertIn("Akku sitzt nicht richtig – herausnehmen, Kontakt prüfen, neu einlegen", d["meldung"])
      self.assertEqual(self.q.starts, [])
      # kein freier Kanal → warten anbieten / no free channel → offer waiting
      self.q.frei = False
      c, v = hole(self.srv, "/api/v1/einfach/vorschlag?akku=E1", schl=a)
      self.assertIsNone(v["kanal"]); self.assertEqual(v["warten"]["gid"], "g1")
      self.assertIn("Kein freier Kanal – warten, bis ein Akku fertig ist", v["meldung"])
      c, d = hole(self.srv, "/api/v1/lotse/warten", dict(akku="E1", zweck="voll", geraet="g1", kanal=1), schl=a)
      self.assertEqual(c, 200, d)
      self.assertEqual(d["plan"]["benutzer"], "anna")
      # unbekannter Akku / unknown battery
      c, d = hole(self.srv, "/api/v1/einfach/vorschlag?akku=ZZ-unbekannt-9", schl=a)
      self.assertEqual((c, d["code"]), (404, "nicht_im_bestand"))
      self.assertIn("Bediener oder Verwalter", d["meldung"])

   def test_lotse_einschraenkungen(self):
      """Nur Voll machen, Ströme verworfen, nur eigene Pläne. / only charge full, currents dropped, only own plans."""
      from pyalc7t import lotse as L
      a = self.anna
      # anderer Zweck als „Voll machen“ → 403 / other purpose → 403
      for pfad in ("lotse/start", "lotse/pruefen", "lotse/warten"):
         c, d = hole(self.srv, "/api/v1/" + pfad, dict(akku="E1", zweck="leer_voll", geraet="g1", kanal=1,
                                                       bestaetigt=True), schl=a)
         self.assertEqual((c, d.get("code")), (403, "einfach"), (pfad, d))
      self.assertEqual(hole(self.srv, "/api/v1/lotse/vorschlag?akku=E1&zweck=messen", schl=a)[0], 403)
      # lotse/start direkt: Ströme verworfen / direct start: currents dropped
      c, d = hole(self.srv, "/api/v1/lotse/start", dict(akku="E2", zweck="voll", geraet="g1", kanal=1, ilad=9,
                                                        ientl=9, programm=4, bestaetigt=True), schl=a)
      self.assertEqual(c, 200, d)
      self.assertEqual((self.q.starts[-1]["ilad"], self.q.starts[-1]["programm"]), (None, None))
      # fremden Plan abbrechen → 403, eigenen → 200 / abort someone else's plan → 403, own → 200
      L.plan_anlegen("E1", "voll", "g1", 2, "bert")
      c, d = hole(self.srv, "/api/v1/lotse/abbrechen", dict(akku="E1", stoppen=False), schl=a)
      self.assertEqual((c, d.get("code")), (403, "einfach"), d)
      self.assertIn("selbst gestartete", d["meldung"])
      c, d = hole(self.srv, "/api/v1/lotse/abbrechen", dict(akku="E2", stoppen=False), schl=a)
      self.assertEqual(c, 200, d)
      # Einfach-Startseite zeigt nur eigene Pläne / start page shows only own plans
      self.assertEqual([p["nummer"] for p in hole(self.srv, "/api/v1/einfach/stand", schl=a)[1]["plaene"]], [])
      self.assertEqual([p["nummer"] for p in hole(self.srv, "/api/v1/einfach/stand")[1]["plaene"]], ["E1"])

   def test_steuern_aus(self):
      """Steuern aus: kein Start, klarer Hinweis. / control off: no start, clear note."""
      srv = server(self.k, self.z, steuern=False)
      self.addCleanup(srv.stoppen)
      a = anmelden(srv, "anna")
      st = hole(srv, "/api/v1/einfach/stand", schl=a)[1]
      self.assertFalse(st["steuern"]); self.assertIn("ausgeschaltet", st["steuern_hinweis"])
      c, d = hole(srv, "/api/v1/einfach/start", dict(akku="E1", geraet="g1", kanal=1), schl=a)
      self.assertEqual(c, 403, d)
      self.assertEqual(self.q.starts, [])


# =========================================================================== Webseite / web page
class D_Webseite(unittest.TestCase):
   """Startseite /einfach, Umleitung, Benutzerverwaltung. / start page, redirect, user management."""
   @classmethod
   def setUpClass(cls):
      """Testdienste (Programm und Dienst) mit angemeldeten Benutzern. / test services with signed-in users."""
      cls.k = neues_konto()
      cls.srv = server(cls.k)

   @classmethod
   def tearDownClass(cls):
      """Testdienste beenden. / stop the test services."""
      cls.srv.stoppen()

   def test_einfache_seite(self):
      """Inhalt der einfachen Startseite. / content of the simple start page."""
      from pyalc7t import gestaltung as G, texte as T
      c, html = hole(self.srv, "/einfach", schl=None)
      self.assertEqual(c, 200)
      for t in ("einfach/stand", "einfach/vorschlag", "einfach/start", "einfach/quittieren", "lotse/warten",
                "lotse/abbrechen", '"etikett"', "ich/passwort", "pwFeld", "BarcodeDetector", "setInterval(",
                'aria-live="polite"', "k.symbol", "k.hinweis", "a-problem", "a-fertig", "a-laeuft", "riesig",
                'data-titel="w_einfach.titel"'):
         self.assertIn(t, html, t)
      self.assertIn(".s5{background:%s" % G.zustand(5)["farbe"], html)
      self.assertNotIn("/*SYMBOLE*/", html)
      self.assertNotIn('href="/akkus"', html)                    # keine volle Navigation / no full navigation
      self.assertNotIn('href="/auswertung"', html)
      for k in set(re.findall(r'["\']((?:einfach|w_einfach)\.[a-z0-9_]+)["\']', html)):
         self.assertTrue(T.hat(k), k)

   def test_umleitung_auf_anderen_seiten(self):
      """Jede andere Seite leitet Einfach-Benutzer um (über spracheLaden). / every other page redirects."""
      for p in ("/", "/lotse", "/akkus", "/akku?nr=1", "/auswertung", "/meldungen", "/konto", "/akku-neu",
                "/geraete", "/zugaenge", "/kiosk"):
         html = hole(self.srv, p, schl=None)[1]
         self.assertIn('if (EINFACH && location.pathname !== "/einfach") { location.replace("/einfach");', html, p)
         self.assertIn("EINFACH = !!j.einfach", html, p)

   def test_benutzerverwaltung_mit_einfach(self):
      """Rolle „Einfach“ in der Benutzerverwaltung. / role in user management."""
      html = hole(self.srv, "/konto", schl=None)[1]
      self.assertIn("einfach.rollen_text", html)
      self.assertIn('t("einfach.rolle_erklaerung")', html)
      self.assertIn("n_rolle_erkl", html)
      chef = anmelden(self.srv, "chef")
      d = hole(self.srv, "/api/v1/benutzer", schl=chef)[1]
      self.assertEqual(d["rollen"]["einfach"], "Einfach")
      self.assertEqual(d["rollenrechte"]["einfach"], ["drucken", "lesen", "steuern"])
      c, d = hole(self.srv, "/api/v1/benutzer/anlegen", dict(name="dora", passwort="dora-dora-dora", rolle="einfach",
                                                             rechte=dict(akkus=True)), schl=chef)
      self.assertEqual(c, 200, d)
      self.assertEqual((d["benutzer"]["rolle"], d["benutzer"]["einzel"]), ("einfach", {}))

   @unittest.skipUnless(os.path.exists(JSC), "JavaScriptCore fehlt / missing")
   def test_javascript_syntax(self):
      """Skripte per JavaScriptCore übersetzen. / compile the scripts with JavaScriptCore."""
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      for p in ("/einfach", "/konto", "/"):
         html = hole(self.srv, p, schl=None)[1]
         for i, js in enumerate(re.findall(r"<script>(.*?)</script>", html, re.S)):
            f = os.path.join(d, "s%d.js" % i)
            with open(f, "w", encoding="utf-8") as h:
               h.write(js)
            pruef = os.path.join(d, "pruef.js")
            with open(pruef, "w", encoding="utf-8") as h:
               h.write("new Function(readFile(%s)); print('OK');" % json.dumps(f))
            r = subprocess.run([JSC, pruef], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.stdout.strip(), "OK", "%s: %s" % (p, r.stderr[:300]))


# =========================================================================== Desktop-Dialog „Benutzer …“
class E_Desktop(unittest.TestCase):
   """Desktop-Dialog „Benutzer …“. / desktop dialog "Users …"."""
   def test_dialog_zeigt_einfach(self):
      """Dialog nennt „Einfach“ mit Erklärtext. / dialog names "Simple" with an explanation."""
      from PySide6 import QtWidgets
      from unittest import mock
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import schnittstellendialog as SD, konto as K, texte as T
      k = neues_konto()
      with mock.patch.object(K, "app_konto_pfad", return_value=k.pfad):
         dlg = SD.BenutzerDialog(None) if hasattr(SD, "BenutzerDialog") else None
         if dlg is None:
            self.skipTest("Dialogklasse anders benannt")
         texte = [w.text() for w in dlg.findChildren(QtWidgets.QLabel)]
         self.assertTrue(any("Einfach (vereinfachte Oberfläche" in t for t in texte), texte)
         gefragt = {}

         def get_item(parent, titel, label, liste, i, editierbar):
            """Ersatz für QInputDialog.getItem. / stand-in for QInputDialog.getItem."""
            gefragt.update(label=label, liste=liste)
            return "Einfach", True
         with mock.patch.object(QtWidgets.QInputDialog, "getItem", side_effect=get_item):
            self.assertEqual(dlg._rolle_waehlen(), "einfach")
         self.assertIn("Einfach", gefragt["liste"])
         self.assertIn(T.t("einfach.rolle_erklaerung"), gefragt["label"])
         dlg.deleteLater()
      app.processEvents()


class FlachkopfHinweis093(unittest.TestCase):
   """Mac-App 0.9.3: Flachkopf-Hinweis erscheint in der Problem-Kachel der Rolle „Einfach“ in der Benutzersprache.
   0.9.3: the flat-top hint appears in the problem tile of the "Simple" role in the user's language."""
   def test_hinweis_sprache(self):
      from pyalc7t import einfach as E, flachkopf as FK
      k = {"flachkopf_hinweis": "x"}
      self.assertEqual(E.hinweis_aus_kanal(k, "en"), FK.hinweis("en"))
      self.assertEqual(E.hinweis_aus_kanal(k, "de"), FK.hinweis("de"))
      self.assertNotEqual(FK.hinweis("en"), FK.hinweis("de"))
      self.assertEqual(E.hinweis_aus_kanal({}), "")


if __name__ == "__main__":
   unittest.main()
