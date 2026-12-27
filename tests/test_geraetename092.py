# -*- coding: utf-8 -*-
# Mac-App 0.9.2: eigene Namen für Ladegeräte – Migration der Geraete.json, anzeige()/anzeige_zeilen() mit Rückfall auf
# den Modellnamen, Ändern über POST /api/v1/geraete/<g>/name mit und ohne Recht, Länge und Steuerzeichen,
# Umbenennen am Rechner (Gemerkte Ladegeräte). HTTP nur 127.0.0.1 mit freiem Port, Qt offscreen.
# Mac app 0.9.2: own names for chargers – migration, display with fallback to the model name, changing via the API
# with and without permission, length and control characters, renaming in the desktop program.
import json, os, sys, tempfile, unittest, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-092-namen-abc"


def merkdatei():
   from pyalc7t import plattform
   return os.path.join(plattform.daten_ordner(), "Geraete.json")


def merkdatei_weg():
   from pyalc7t import geraetemerker as GM
   p = merkdatei()
   if os.path.exists(p):
      os.remove(p)
   GM._CACHE.update(pfad=None, mtime=None, daten=None)
   GM._GIDS.clear()


# =========================================================================== reine Logik / pure logic
class A_Logik(unittest.TestCase):
   def setUp(self):
      merkdatei_weg()
      from pyalc7t import geraetemerker
      self.GM = geraetemerker

   def test_migration_alte_datei(self):
      """Alte Geraete.json (0.8.6) bleibt lesbar; neue Felder mit Standardwerten, „name“ unverändert.
         An old file stays readable; new fields get defaults, "name" unchanged."""
      GM = self.GM
      alt = {"version": 1, "ausgeschaltete_anbieten": True, "geraete": [
         {"id": "m12345678", "merken": "eigen", "modell": "alc7000", "modellname": "ALC 7000 Expert",
          "port": "/dev/a", "name": "Werkbank", "version": "1.6", "zuletzt_verbunden": "2026-12-01T10:00:00"}]}
      os.makedirs(os.path.dirname(merkdatei()), exist_ok=True)
      with open(merkdatei(), "w", encoding="utf-8") as f:
         json.dump(alt, f)
      GM._CACHE.update(pfad=None, mtime=None, daten=None)
      g = GM.eintrag("m12345678")
      self.assertEqual((g["name"], g["anzeigename"], g["ort"], g["kanalnamen"]), ("Werkbank", "", "", {}))
      self.assertEqual(g["merken"], "eigen")
      self.assertTrue(GM.ausgeschaltete_anbieten())
      # Schreiben erhält alle alten Felder / writing keeps all old fields
      GM.benennen("m12345678", ort="Keller")
      with open(merkdatei(), encoding="utf-8") as f:
         neu = json.load(f)["geraete"][0]
      for k, v in alt["geraete"][0].items():
         self.assertEqual(neu[k], v, k)
      self.assertEqual(neu["ort"], "Keller")

   def test_anzeige_rueckfall_und_eigen(self):
      GM = self.GM
      g = GM.verbunden("alc7000", "/dev/a", "", name="ALC 7000 Expert", modellname="ALC 7000 Expert", version="1.6")
      self.assertEqual(GM.anzeige(g["id"]), "ALC 7000 Expert")                   # Rückfall Modellname
      self.assertEqual(GM.anzeige_zeilen(g["id"]), ("ELV · ALC 7000 Expert", "FW 1.6"))
      GM.benennen(g["id"], "Großer ALC", "Arbeitszimmer Regal", {"1": "Hochstrom", "x": "weg", "2": ""})
      self.assertEqual(GM.anzeige(g["id"]), "Großer ALC (ALC 7000 Expert · Arbeitszimmer Regal)")
      self.assertEqual(GM.anzeige(g["id"], mit_ort=False), "Großer ALC (ALC 7000 Expert)")
      self.assertEqual(GM.anzeige_zeilen(g["id"]), ("Großer ALC · Arbeitszimmer Regal", "ELV · ALC 7000 Expert · FW 1.6"))
      self.assertEqual(GM.eintrag(g["id"])["kanalnamen"], {"1": "Hochstrom"})
      self.assertEqual(GM.kanal_name(g["id"], 1, "de"), "Kanal 1 – Hochstrom")
      self.assertEqual(GM.kanal_name(g["id"], 2, "en"), "Channel 2")
      self.assertEqual(GM.kanal_anzeige(g["id"], 1, "en"), "Großer ALC (ALC 7000 Expert) · Channel 1 – Hochstrom")
      self.assertEqual(GM.orte(), ["Arbeitszimmer Regal"])
      # Geräte-ID aus dem Zustandsbild (Ladelotse ruft anzeige("g1")) / device id from the snapshot
      from pyalc7t import zustand as Z
      z = Z.Zustand()
      z.setzen([dict(id="g1", nr=1, name="ALC 7000 Expert", modell="ALC 7000 Expert", treiber="alc7000",
                     kanaele=[Z.kanal_leer(1)], **Z.merk_felder("alc7000", "/dev/a"))])
      self.assertEqual(GM.anzeige("g1"), "Großer ALC (ALC 7000 Expert · Arbeitszimmer Regal)")
      b = z.bild()["geraete"][0]
      self.assertEqual((b["anzeige_zeile1"], b["hersteller"], b["firmware"]), ("Großer ALC · Arbeitszimmer Regal", "ELV", "1.6"))
      self.assertEqual(b["kanaele"][0]["kanalname"], "Hochstrom")
      self.assertEqual(GM.anzeige("g9"), "")                                     # unbekannt / unknown
      # Ladelotse: Hilfsfunktion nimmt anzeige() / pilot helper uses anzeige()
      from pyalc7t import lotse
      if hasattr(lotse, "_geraet_anzeige"):
         self.assertEqual(lotse._geraet_anzeige("g1"), "Großer ALC (ALC 7000 Expert · Arbeitszimmer Regal)")
      # eigener Name gelöscht → wieder Modellname / own name removed → model name again
      GM.benennen(g["id"], "", "")
      self.assertEqual(GM.anzeige(g["id"]), "ALC 7000 Expert")

   def test_laenge_und_steuerzeichen(self):
      GM = self.GM
      self.assertEqual(GM.bereinigen("Gro\x00ßer\x1b ALC\n\tneu"), "Großer ALC neu")
      self.assertEqual(len(GM.bereinigen("x" * 100)), 40)
      g = GM.verbunden("alc7000", "/dev/b", "")
      e = GM.benennen(g["id"], "A\u202eB" + "y" * 60, "Ort\r\nZwei", {"3": "z" * 50})
      self.assertEqual(e["anzeigename"], "AB" + "y" * 38)
      self.assertEqual(e["ort"], "Ort Zwei")
      self.assertEqual(e["kanalnamen"]["3"], "z" * 40)

   def test_mqtt_agfeo_meldungen_texte(self):
      GM = self.GM
      from pyalc7t import zustand as Z, mqttdienst as MQ
      g = GM.verbunden("alc7000", "/dev/a", "", name="A7", modellname="ALC 7000 Expert")
      GM.benennen(g["id"], "Großer ALC", "", {"1": "Hochstrom"})
      z = Z.Zustand()
      z.setzen([dict(id="g1", nr=1, name="A7", modell="ALC 7000 Expert", treiber="alc7000",
                     kanaele=[Z.kanal_leer(1)], **Z.merk_felder("alc7000", "/dev/a"))])
      zeilen = MQ.agfeo_tabelle(z.bild())
      self.assertTrue(any(r["name"].startswith("Großer ALC (ALC 7000 Expert) K1 Hochstrom") for r in zeilen), zeilen[:3])
      ha = MQ.ha_discovery(z.bild(), "akkuwerkzeug")
      self.assertIn("Großer ALC", json.dumps(ha, ensure_ascii=False))


# =========================================================================== HTTP
class B_Http(unittest.TestCase):
   def setUp(self):
      merkdatei_weg()

   def server(self, einrichtung=None, steuern=False):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand()
      z.setzen([dict(id="g1", nr=1, name="A7", modell="ALC 7000 Expert", treiber="alc7000", kennung="",
                     verbunden=False, schreiben_freigegeben=True, kanaele=[Z.kanal_leer(1), Z.kanal_leer(2)],
                     **Z.merk_felder("alc7000", "/dev/a"))], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=steuern, webseite=True, drucken=False), einrichtung)
      srv.starten()
      self.addCleanup(srv.stoppen)
      return srv, z

   def hole(self, srv, pfad, daten=None, schl=TOKEN):
      body = json.dumps(daten).encode() if daten is not None else None
      r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                                 method="POST" if body is not None else "GET")
      if schl:
         r.add_header("Authorization", "Bearer " + schl)
      try:
         with urllib.request.urlopen(r, timeout=10) as a:
            roh = a.read()
            return a.status, (json.loads(roh) if roh[:1] in (b"{", b"[") else roh.decode("utf-8"))
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")

   def test_ohne_recht_token(self):
      srv, _ = self.server(steuern=False)
      c, d = self.hole(srv, "/api/v1/geraete/g1/name", dict(anzeigename="Großer ALC"))
      self.assertEqual(c, 403, d)
      self.assertIn("steuern", d["meldung"])
      c, d = self.hole(srv, "/api/v1/geraete")
      self.assertFalse(d["umbenennen"])
      self.assertIn("geraete/<g>/name", self.hole(srv, "/api/v1/info")[1]["endpunkte"])

   def test_mit_recht_token_und_felder(self):
      from pyalc7t import geraetemerker as GM
      srv, z = self.server(steuern=True)
      c, d = self.hole(srv, "/api/v1/geraete/g1/name",
                       dict(anzeigename="Großer\x07 ALC" + "x" * 50, ort="Arbeitszimmer Regal", kanalnamen={"1": "Hoch\nstrom"}))
      self.assertEqual(c, 200, d)
      g = d["geraet"]
      self.assertEqual(len(g["anzeigename"]), 40)
      self.assertTrue(g["anzeigename"].startswith("Großer ALC"))
      self.assertEqual(g["kanalnamen"], {"1": "Hoch strom"})
      mid = g["id"]
      self.assertEqual(GM.eintrag(mid)["ort"], "Arbeitszimmer Regal")
      # Felder in Geräteliste, Status und Geräteansicht (nur ergänzt) / fields in list, status, device view
      c, d = self.hole(srv, "/api/v1/geraete")
      x = d["geraete"][0]
      for f in ("name", "modell", "merken", "anzeigename", "ort", "kanalnamen", "anzeige", "anzeige_zeile1",
                "anzeige_zeile2", "hersteller", "firmware"):
         self.assertIn(f, x)
      self.assertEqual(x["name"], "A7")                                          # alter Name bleibt / old name stays
      self.assertEqual(d["orte"], ["Arbeitszimmer Regal"])
      self.assertTrue(d["umbenennen"])
      c, st = self.hole(srv, "/api/v1/status?lang=en")
      sg = st["geraete"][0]
      self.assertEqual(sg["name"], "A7")
      self.assertTrue(sg["anzeige"].startswith("Großer ALC"))
      self.assertEqual(sg["kanaele"][0]["kanal_anzeige"], "Channel 1 – Hoch strom")
      self.assertEqual(sg["kanaele"][1]["kanal_anzeige"], "Channel 2")
      self.assertTrue(self.hole(srv, "/api/v1/geraet/g1")[1]["anzeige_zeile1"].startswith("Großer ALC"))
      # nur ein Feld ändern: die anderen bleiben / change one field: the others stay
      c, d = self.hole(srv, "/api/v1/geraete/%s/name" % mid, dict(ort=""))
      self.assertEqual((c, d["geraet"]["ort"], d["geraet"]["kanalnamen"]), (200, "", {"1": "Hoch strom"}))
      self.assertEqual(self.hole(srv, "/api/v1/geraete/m00000000/name", dict(ort="x"))[0], 404)
      self.assertEqual(self.hole(srv, "/api/v1/geraete/g1/name")[0], 405)
      # Webseite „Ladegeräte“ / web page
      c, html = self.hole(srv, "/geraete")
      self.assertEqual(c, 200)
      self.assertIn("geraetename.seite_titel", html)

   def test_benutzerrechte(self):
      from pyalc7t import konto as K
      k = K.Konto(os.path.join(tempfile.mkdtemp(), "Konto.json"))
      k.benutzer_anlegen("mathias", "geheim-geheim", "verwalter")
      k.benutzer_anlegen("bed", "bed-bed-bed-bed", "bediener")
      k.benutzer_anlegen("sieh", "sieh-sieh-sieh", "betrachter")
      srv, _ = self.server(K.AppAnmeldung(k), steuern=False)
      def schl(b, p):
         return self.hole(srv, "/api/v1/anmelden", dict(benutzer=b, passwort=p), schl=None)[1]["schluessel"]
      self.assertEqual(self.hole(srv, "/api/v1/geraete/g1/name", dict(anzeigename="X"),
                                 schl=schl("sieh", "sieh-sieh-sieh"))[0], 403)
      c, d = self.hole(srv, "/api/v1/geraete/g1/name", dict(anzeigename="Bank"), schl=schl("bed", "bed-bed-bed-bed"))
      self.assertEqual((c, d["geraet"]["anzeigename"]), (200, "Bank"))
      c, d = self.hole(srv, "/api/v1/geraete/g1/name", dict(anzeigename="Großer ALC"),
                       schl=schl("mathias", "geheim-geheim"))
      self.assertEqual((c, d["geraet"]["anzeigename"]), (200, "Großer ALC"))
      self.assertEqual(self.hole(srv, "/api/v1/geraete/g1/name", dict(anzeigename="Y"))[0], 403)   # Token ohne Schalter


# =========================================================================== Rechner / desktop
class C_Rechner(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def setUp(self):
      merkdatei_weg()

   def test_umbenennen_in_der_liste(self):
      from PySide6 import QtWidgets
      from pyalc7t import geraetemerker as GM, geraetemerker_dialog as GD
      g = GM.verbunden("alc7000", "/dev/a", "", name="ALC 7000 Expert", modellname="ALC 7000 Expert", kanaele=1)

      class Kachel(object):
         def __init__(self):
            self.titel = QtWidgets.QLabel("Kanal 1")

      class Kanal(object):
         def __init__(self):
            self.kwidget, self.titel = Kachel(), "Kanal 1"

      class Geraet(object):
         nr, modell, port, name, einzeln, commobject = 1, "alc7000", "/dev/a", "ALC 7000 Expert", True, None

         def __init__(self):
            self.ui = QtWidgets.QWidget()
            self.kanaele = {1: Kanal()}
            self.kopf = 0

         def kopf_zeigen(self):
            self.kopf += 1

      class Alc(object):
         pass
      alc = Alc()
      alc.tabs = QtWidgets.QTabWidget()
      ger = Geraet()
      alc.geraete = [ger]
      alc.tabs.addTab(ger.ui, ger.name)
      d = GD.GeraeteListe(alc)
      self.assertEqual(d.tab.columnCount(), len(GD.GeraeteListe.SPALTEN) + 2)
      d.tab.selectRow(0)
      self.assertTrue(d.k_name.isEnabled())
      e = d.umbenennen(dict(anzeigename="Großer ALC", ort="Arbeitszimmer Regal", kanalnamen={"1": "Hochstrom"}))
      self.assertEqual(e["anzeigename"], "Großer ALC")
      self.assertEqual(d.tab.item(0, len(GD.GeraeteListe.SPALTEN)).text(), "Großer ALC")
      self.assertEqual(alc.tabs.tabText(0), "Großer ALC (ALC 7000 Expert)")
      self.assertEqual(ger.kanaele[1].kwidget.titel.text(), "Kanal 1 – Hochstrom")
      self.assertEqual(ger.anzeige_kurz, "Großer ALC (ALC 7000 Expert)")
      self.assertGreaterEqual(ger.kopf, 1)
      # Dialog: Felder vorbelegt, Ortsvorschläge, Länge begrenzt / dialog: prefilled, suggestions, length
      nd = GD.NamensDialog(GM.eintrag(g["id"]), 2, d)
      self.assertEqual(nd.name.text(), "Großer ALC")
      self.assertEqual(nd.name.maxLength(), 40)
      self.assertEqual(nd.ort.completer().model().stringList(), ["Arbeitszimmer Regal"])
      nd.kanal["2"].setText("Normal")
      self.assertEqual(nd.werte()["kanalnamen"], {"1": "Hochstrom", "2": "Normal"})
      nd.close(); d.close()


if __name__ == "__main__":
   unittest.main()
