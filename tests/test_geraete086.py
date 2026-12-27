# -*- coding: utf-8 -*-
# Mac-App 0.8.6: Geräte merken – eigene Geräte dauerhaft (auch ausgeschaltet), Leih-/Testgeräte vergessen,
# Ladelotse mit Aufforderung „Bitte … einschalten und verbinden“, Schnittstelle /api/v1/geraete.
# Echtes Programmfenster mit Emulatoren (wie test_lotse070), Dienst ohne Geräteöffnung, HTTP nur 127.0.0.1.
# 0.8.6: remember devices – own devices permanently, loan devices forgotten, pilot request "switch on and connect",
# interface /api/v1/geraete. Real window with emulators, service without opening devices, loopback only.
import json, os, sys, time, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-086-abcdef"


def akku_anlegen(nr, typ, zellen, cnenn, name=None):
   from pyalc7t import akkudb
   name = name or "T-%s" % nr
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, "normal"))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


def merkdatei_weg():
   from pyalc7t import geraetemerker as GM, plattform
   p = os.path.join(plattform.daten_ordner(), "Geraete.json")
   if os.path.exists(p):
      os.remove(p)
   GM._CACHE.update(pfad=None, mtime=None, daten=None)


# =========================================================================== reine Logik / pure logic
class A_Merker(unittest.TestCase):
   def setUp(self):
      merkdatei_weg()
      from pyalc7t import geraetemerker
      self.GM = geraetemerker

   def test_neu_fragen_dann_merken(self):
      GM = self.GM
      self.assertFalse(GM.ausgeschaltete_anbieten())                    # ab Werk aus / off by default
      g = GM.verbunden("alc8500-2", "/dev/ttyX", "SN1", name="A8", kanaele=4, akkutypen=["NiMH"], fuehler=[1])
      self.assertTrue(g["neu"]); self.assertIsNone(g["merken"])
      self.assertEqual(GM.status("alc8500-2", "/dev/ttyX", "SN1"), (None, g["id"]))
      g2 = GM.verbunden("alc8500-2", "/dev/ttyX", "SN1", version="FW 1")
      self.assertFalse(g2["neu"]); self.assertEqual(g2["id"], g["id"])
      GM.setzen(g["id"], GM.EIGEN)
      # ausgeschaltet: keine Seriennummer bekannt → Schnittstelle zählt / off: no serial → port counts
      self.assertEqual(GM.status("alc8500-2", "/dev/ttyX", ""), ("eigen", g["id"]))
      # andere Seriennummer an derselben Schnittstelle = anderes Gerät / other serial = other device
      self.assertEqual(GM.status("alc8500-2", "/dev/ttyX", "SN2"), (None, None))
      # gleiche Seriennummer an anderer Schnittstelle = dasselbe Gerät / same serial elsewhere = same device
      self.assertEqual(GM.status("alc8500-2", "/dev/ttyY", "SN1")[0], "eigen")
      e = GM.eintrag(g["id"])
      self.assertEqual((e["kanaele"], e["akkutypen"], e["fuehler"], e["version"]), (4, ["NiMH"], [1], "FW 1"))
      with self.assertRaises(ValueError):
         GM.setzen(g["id"], "vielleicht")

   def test_leih_vergessen_und_konfig(self):
      GM = self.GM
      a = GM.merken_fuer("alc7000", "/dev/a", "", GM.EIGEN)
      b = GM.merken_fuer("alc8500-2", "/dev/b", "", GM.LEIH)
      weg = GM.leih_vergessen()
      self.assertEqual([x["id"] for x in weg], [b["id"]])
      self.assertEqual([x["id"] for x in GM.liste()], [a["id"]])
      konfig = [dict(modell="alc7000", port="/dev/a"), dict(modell="alc8500-2", port="/dev/b")]
      self.assertEqual(GM.ohne_leih(konfig, weg), [konfig[0]])
      self.assertEqual(GM.vergessen(a["id"])["id"], a["id"])
      self.assertEqual(GM.liste(), [])

   def test_api_liste(self):
      GM = self.GM
      a = GM.merken_fuer("alc7000", "/dev/a", "", GM.EIGEN, name="Werkbank")
      GM.merken_fuer("alc8500-2", "/dev/z", "", GM.EIGEN, name="Schrank")         # nicht eingerichtet
      bild = [dict(id="g1", name="A7", modell="ALC 7000", treiber="alc7000", port="/dev/a", verbunden=False,
                   kanaele=[{}]),
              dict(id="g2", name="Neu", modell="ALC 3000", treiber="alc3000", port="/dev/n", verbunden=True,
                   kanaele=[{}, {}])]
      l = GM.api_liste(bild)
      self.assertEqual([(x["id"], x["merken"], x["eingerichtet"]) for x in l],
                       [("g1", "eigen", True), ("g2", None, True), (None, "eigen", False)])
      self.assertEqual(l[0]["merk_id"], a["id"])
      self.assertFalse(l[1]["frage_offen"])                     # noch nie verbunden: keine Frage / never connected
      self.assertEqual(GM.merk_id_aufloesen("g1", bild), a["id"])
      self.assertEqual(GM.api_liste(bild, en=True)[0]["merken_text"], "own device")


# =========================================================================== Dienst / service
class B_Dienst(unittest.TestCase):
   def setUp(self):
      merkdatei_weg()

   def test_ausgeschaltet_im_dienst(self):
      from pyalc7t import dienst as D, lotse as L, geraetemerker as GM, lotse_quelle as LQ
      a = akku_anlegen("D1", AKKU_TYP_NIMH, 1, 2.0)
      # Geräte werden nicht geöffnet (kein starten()) / devices are never opened (no starten())
      d = D.Dienst(dict(intervall_s=2.0), [dict(modell="alc8500-2", port="/dev/gibtsnicht-086", name="Schrank")],
                   {"einwilligung": False, "http": {"an": False}, "mqtt": {"an": False},
                    "agfeo_http": {"an": False}})
      g = L.aus_dienst(d)[0]
      self.assertFalse(g.verbunden); self.assertIsNone(g.merken)
      self.assertEqual(sorted(g.kanaele), [1, 2, 3, 4])            # Abbilder aus dem Treiber / stand-ins
      e = L.bewerten(a, "voll", [g], ausgeschaltete=True)
      self.assertIsNone(e["nicht_verbunden_besser"])               # nicht gemerkt → nicht angeboten
      self.assertTrue(all(u["grund"] == "Gerät nicht verbunden" for u in e["ungeeignet"]))
      GM.merken_fuer("alc8500-2", "/dev/gibtsnicht-086", "", GM.EIGEN, name="Schrank")
      g = L.aus_dienst(d)[0]
      self.assertEqual(g.merken, "eigen")
      e = L.bewerten(a, "voll", [g], ausgeschaltete=False)
      self.assertIsNone(e["nicht_verbunden_besser"])               # Einstellung aus / setting off
      e = L.bewerten(a, "voll", [g], ausgeschaltete=True)
      nv = e["nicht_verbunden_besser"]
      self.assertIsNotNone(nv, e["ungeeignet"])
      self.assertEqual(e["aufforderung"], "Bitte Schrank einschalten und verbinden.")
      self.assertEqual(e["aufforderung_en"], "Please switch on and connect Schrank.")
      self.assertIsNone(e["vorschlag"]); self.assertEqual(e["alle"], [])
      # Einstellung aus der Datei / setting from the file
      GM.ausgeschaltete_anbieten_setzen(True)
      self.assertTrue(L.einstellungen()["ausgeschaltete"])
      x, fehler, _ = LQ.plan_pruefen("D1", "voll", nv["gid"], nv["kanal"], [g])
      self.assertIsNone(x); self.assertEqual(fehler, "Bitte Schrank einschalten und verbinden.")
      # Angabe merken = "leih" in Dienst.toml geht vor / config wins
      d.faeden[0].eintrag["merken"] = "leih"
      e = L.bewerten(a, "voll", L.aus_dienst(d), ausgeschaltete=True)
      self.assertIsNone(e["nicht_verbunden_besser"])
      self.assertTrue(all("Leih" in u["grund"] for u in e["ungeeignet"]))
      self.assertEqual(d.faeden[0].abbild()["merken"], "leih")

   def test_warten_auf_verbindung(self):
      from pyalc7t import lotse as L
      akku_anlegen("D2", AKKU_TYP_NIMH, 1, 2.0)
      L.plan_entfernen("D2")
      p = L.warten_anlegen("D2", "voll", "g7", 1, True, "Schrank")
      self.assertEqual(p["zustand"], "wartet_verbindung")
      self.assertIn("Bitte Schrank einschalten und verbinden", L.meldungen(1)[0]["text"])
      bild = {"geraete": [dict(id="g7", verbunden=False, kanaele=[dict(nr=1, laeuft=False)])]}
      L.beobachten(bild)
      self.assertEqual(next(x for x in L.plaene() if x["nummer"] == "D2")["zustand"], "wartet_verbindung")
      bild["geraete"][0]["verbunden"] = True
      L.beobachten(bild)
      self.assertEqual(next(x for x in L.plaene() if x["nummer"] == "D2")["zustand"], "frei_gemeldet")
      self.assertIn("Schrank ist jetzt verbunden", L.meldungen(1)[0]["text"])
      from pyalc7t import api_texte as AT
      self.assertTrue(AT.en(L.meldungen(1)[0]["text"]).startswith("Charging pilot: Schrank is connected now"))
      L.plan_entfernen("D2")


# =========================================================================== HTTP
class C_Http(unittest.TestCase):
   def setUp(self):
      merkdatei_weg()

   def server(self, einrichtung=None, steuern=False):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand()
      z.setzen([dict(id="g1", nr=1, name="A7", modell="ALC 7000", treiber="alc7000", kennung="", verbunden=False,
                     schreiben_freigegeben=True, kanaele=[Z.kanal_leer(1)], **Z.merk_felder("alc7000", "/dev/a"))],
               {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=steuern, webseite=True, drucken=False), einrichtung)
      srv.starten()
      self.addCleanup(srv.stoppen)
      return srv, z

   def hole(self, srv, pfad, daten=None, schl=TOKEN, kopf=None):
      body = json.dumps(daten).encode() if daten is not None else None
      r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                                 method="POST" if body is not None else "GET")
      if schl:
         r.add_header("Authorization", "Bearer " + schl)
      for k, v in (kopf or {}).items():
         r.add_header(k, v)
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            return a.status, json.loads(a.read())
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")

   def test_liste_und_rechte(self):
      import tempfile
      from pyalc7t import konto as K, geraetemerker as GM
      k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      k.benutzer_anlegen("bed", "bed-bed-bed-bed", "bediener")
      srv, _ = self.server(K.AppAnmeldung(k))
      c, d = self.hole(srv, "/api/v1/geraete")
      self.assertEqual(c, 200, d)
      self.assertEqual([(x["id"], x["merken"], x["eingerichtet"]) for x in d["geraete"]], [("g1", None, True)])
      self.assertFalse(d["ausgeschaltete_anbieten"])
      self.assertIn("geraete", self.hole(srv, "/api/v1/info")[1]["endpunkte"])
      # Token (Maschinenzugang) darf nicht ändern / token may not change
      self.assertEqual(self.hole(srv, "/api/v1/geraete/merken", dict(geraet="g1", merken="eigen"))[0], 403)
      bed = self.hole(srv, "/api/v1/anmelden", dict(benutzer="bed", passwort="bed-bed-bed-bed"), schl=None)[1]
      self.assertEqual(self.hole(srv, "/api/v1/geraete/merken", dict(geraet="g1", merken="eigen"),
                                 schl=bed["schluessel"])[0], 403)
      v = self.hole(srv, "/api/v1/anmelden", dict(benutzer="mathias", passwort="geheim-geheim"), schl=None)[1]
      s = v["schluessel"]
      self.assertEqual(self.hole(srv, "/api/v1/geraete/merken", dict(geraet="g1", merken="egal"), schl=s)[0], 400)
      c, d = self.hole(srv, "/api/v1/geraete/merken", dict(geraet="g1", merken="eigen", name="Werkbank"), schl=s)
      self.assertEqual(c, 200, d)
      self.assertEqual((d["geraet"]["merken"], d["geraet"]["name"]), ("eigen", "Werkbank"))
      self.assertEqual(GM.status("alc7000", "/dev/a")[0], "eigen")
      c, d = self.hole(srv, "/api/v1/geraete/einstellungen", dict(ausgeschaltete_anbieten=True), schl=s)
      self.assertEqual((c, d["ausgeschaltete_anbieten"]), (200, True))
      c, d = self.hole(srv, "/api/v1/geraete?lang=en")
      self.assertEqual(d["geraete"][0]["merken_text"], "own device")
      c, d = self.hole(srv, "/api/v1/geraete/vergessen", dict(geraet="g1"), schl=s)
      self.assertEqual(c, 200, d)
      self.assertEqual(self.hole(srv, "/api/v1/geraete/vergessen", dict(geraet="g1"), schl=s)[0], 404)
      self.assertIsNone(GM.status("alc7000", "/dev/a")[0])


   def test_lotse_abbrechen(self):
      """Mac-App 0.8.6: begonnenen Vorgang abbrechen (Handy, Webseite). / abort a started process."""
      from pyalc7t import lotse as L
      akku_anlegen("AB1", AKKU_TYP_NIMH, 1, 2.0)
      L.plan_entfernen("AB1")
      L.plan_anlegen("AB1", "voll", "g1", 1)
      srv, z = self.server()
      self.assertEqual(self.hole(srv, "/api/v1/lotse/abbrechen", dict(akku="XX9", stoppen=True))[0], 404)
      c, d = self.hole(srv, "/api/v1/lotse/abbrechen", dict(akku="AB1", stoppen=True))
      self.assertEqual(c, 403, d)
      self.assertIn("ausgeschaltet", d["meldung"])
      self.assertTrue(any(p["nummer"] == "AB1" for p in L.plaene()))          # Plan bleibt / plan stays
      c, d = self.hole(srv, "/api/v1/lotse/abbrechen", dict(akku="AB1", stoppen=True), kopf={"Accept-Language": "en"})
      self.assertTrue(d["meldung"].startswith("Control via the interface is switched off"), d)
      c, d = self.hole(srv, "/api/v1/lotse/abbrechen", dict(akku="AB1", stoppen=False))
      self.assertEqual((c, d["gestoppt"]), (200, False))
      self.assertFalse(any(p["nummer"] == "AB1" for p in L.plaene()))
      self.assertIn("Kanal läuft weiter", L.meldungen(1)[0]["text"])
      # mit Steuern: Kanal wird gestoppt / with control: the channel is stopped
      L.plan_anlegen("AB1", "voll", "g1", 1)
      srv2, z2 = self.server(steuern=True)
      befehle = []
      z2.befehl = lambda g, k, a: (befehle.append((g, k, a)) or (True, "gestoppt"))
      c, d = self.hole(srv2, "/api/v1/lotse/abbrechen", dict(akku="AB1", stoppen=True))
      self.assertEqual((c, d["gestoppt"]), (200, True), d)
      self.assertEqual(befehle, [("g1", 1, "stopp")])
      self.assertFalse(any(p["nummer"] == "AB1" for p in L.plaene()))


# =========================================================================== Programmfenster / window
class D_Fenster(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      merkdatei_weg()
      from tests import test_bedienung051 as B
      cls.B = B
      B.setUpModule()

   @classmethod
   def tearDownClass(cls):
      cls.B.tearDownModule()

   def test_1_frage_beim_ersten_verbinden(self):
      from pyalc7t import geraetemerker as GM, geraetemerker_dialog as GD
      B = self.B
      self.assertTrue(B.warte(lambda: len(GM.liste()) == 4, 30), GM.liste())
      self.assertTrue(all(g["merken"] is None for g in GM.liste()))
      self.assertTrue(B.warte(lambda: len(GD._OFFEN) == 4, 10), GD._OFFEN)
      # Antwort „eigenes Gerät“ für A8, „Leih-/Testgerät“ für ALM / answer for A8 and ALM
      g8 = next(g for g in GM.liste() if g["modell"] == "alc8500-2")
      gal = next(g for g in GM.liste() if g["modell"] == "alm7004")
      for mid, text in ((g8["id"], "Eigenes Gerät merken"), (gal["id"], "Leih- oder Testgerät (nicht merken)")):
         box = GD._OFFEN[mid]
         knopf = next(b for b in box.buttons() if b.text() == text)
         knopf.click()
         B.pumpen(0.2)
      self.assertEqual(GM.eintrag(g8["id"])["merken"], "eigen")
      self.assertEqual(GM.eintrag(gal["id"])["merken"], "leih")
      self.assertEqual(GM.eintrag(g8["id"])["kanaele"], 4)
      a8 = next(g for g in B.ALC.geraete if g.modell == "alc8500-2")
      a8.kopf_zeigen()
      self.assertIn("Eigenes Gerät", a8.ui.kopf.text())
      for b in list(GD._OFFEN.values()):
         b.close()
      B.pumpen(0.2)

   def test_2_lotse_bietet_ausgeschaltetes_an(self):
      from pyalc7t import lotse as L, geraetemerker as GM, lotse_dialog as LD
      B = self.B
      a = akku_anlegen("F86", AKKU_TYP_NIMH, 1, 2.0)
      geraete = L.aus_app(B.ALC)
      self.assertEqual({g.gid: g.merken for g in geraete}["g2"], "eigen")
      # Leihgerät (ALM) nie angeboten, auch verbunden / loan device never offered, even connected
      e = L.bewerten(a, "voll", geraete)
      self.assertFalse(any(x["gid"] == "g4" for x in e["alle"]))
      self.assertTrue(any(u["gid"] == "g4" and "Leih" in u["grund"] for u in e["ungeeignet"]))
      self.assertEqual((e["vorschlag"]["gid"], e["vorschlag"]["kanal"]), ("g2", 1))   # Fühler am A8
      # A8 „ausgeschaltet“ (Abbild mit verbunden=False) / A8 "off"
      aus = [L.Geraetesicht(g.gid, g.nr, g.name, g.co, g.kanaele, g.gid != "g2", g.freigegeben, g.merken,
                            g.merk_id) for g in geraete]
      e = L.bewerten(a, "voll", aus, ausgeschaltete=False)
      self.assertIsNone(e["nicht_verbunden_besser"])
      self.assertTrue(any(u["gid"] == "g2" and u["grund"] == "Gerät nicht verbunden" for u in e["ungeeignet"]))
      e = L.bewerten(a, "voll", aus, ausgeschaltete=True)
      nv = e["nicht_verbunden_besser"]
      self.assertIsNotNone(nv)
      self.assertEqual((nv["gid"], nv["kanal"]), ("g2", 1))
      self.assertEqual(e["aufforderung"], "Bitte A8 einschalten und verbinden.")
      self.assertNotEqual(e["vorschlag"]["gid"], "g2")                                # nächstbester verbunden
      self.assertIn("ohne Temperaturfühler", e["vorschlag"]["gruende_schlechter"])
      self.assertFalse(any(x["gid"] == "g2" for x in e["alle"]))
      # Lotse-Fenster zeigt die Aufforderung / pilot window shows the request
      GM.ausgeschaltete_anbieten_setzen(True)
      alt = LD.LotseDialog._geraete
      LD.LotseDialog._geraete = lambda self: aus
      try:
         d = LD.LotseDialog(B.ALC, None, "F86", "voll")
         self.assertIn("Bitte A8 einschalten und verbinden", d.kanaltext.text())
         self.assertFalse(d.k_verbinden.isHidden()); self.assertFalse(d.k_warten_verb.isHidden())
         self.assertTrue(d.aus.isChecked())
         d.naechstbester()
         self.assertNotIn("einschalten", d.kanaltext.text())
         self.assertTrue(d.k_verbinden.isHidden())
         d.close()
      finally:
         LD.LotseDialog._geraete = alt
         GM.ausgeschaltete_anbieten_setzen(False)

   def test_3_geraeteliste_dialog(self):
      from pyalc7t import geraetemerker as GM, geraetemerker_dialog as GD
      B = self.B
      d = GD.GeraeteListe(B.ALC)
      self.assertEqual(d.tab.rowCount(), 4)
      status = [d.tab.item(r, 4).text() for r in range(4)]
      self.assertIn("eigenes Gerät", status); self.assertIn("Leih- oder Testgerät", status)
      r = next(i for i, g in enumerate(d.daten) if g["treiber"] == "alc7000")
      d.tab.selectRow(r)
      d.k_eigen.click()
      self.assertEqual(GM.status("alc7000", d.daten[r]["port"])[0], "eigen")
      d.cb_aus.setChecked(True)
      self.assertTrue(GM.ausgeschaltete_anbieten())
      d.cb_aus.setChecked(False)
      d.close()

   def test_4_beenden_vergisst_leihgeraet(self):
      from pyalc7t import geraetemerker as GM, geraetemerker_dialog as GD
      from pyalc7t.geraet import geraeteliste
      vorher = geraeteliste()
      self.assertTrue(any(e["modell"] == "alm7004" for e in vorher))
      weg = GD.beim_beenden()
      self.assertEqual([g["modell"] for g in weg], ["alm7004"])
      nachher = geraeteliste()
      self.assertEqual([e["modell"] for e in nachher], [e["modell"] for e in vorher if e["modell"] != "alm7004"])
      self.assertFalse(any(g["merken"] == "leih" for g in GM.liste()))


if __name__ == "__main__":
   unittest.main()
