# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): gemeinsamer Textkatalog DE/EN, Gestaltungswerte, Akkuliste sortieren/filtern (API),
# Ansicht je Benutzer, Akku-Detail, Einsatzort, Akkutyp-Suche mit Rangfolge, Sprache je Benutzer, Meldungstexte.
# Eigenes HOME, offscreen, nur 127.0.0.1, nie echt drucken.
# 0.8.10: shared catalogue, design values, battery list sort/filter, view per user, detail, place of use, type search,
# language per user, notification texts. Loopback only, no printing.
import datetime, json, os, sys, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t.alccore import *

TOKEN = "testtoken-0810-abcdef"


class Katalog(unittest.TestCase):
   def test_katalog_ohne_fehler(self):
      from pyalc7t import texte as T
      T.neu_laden()
      self.assertEqual(T.pruefen(nur_keyed=False), [])

   def test_nachschlagen_und_platzhalter(self):
      from pyalc7t import texte as T
      self.assertEqual(T.t("detail.titel", "de", nummer="12"), "Akku 12")
      self.assertEqual(T.t("detail.titel", "en", nummer="12"), "Battery 12")
      self.assertEqual(T.t("liste.anzahl", "en", anzahl=3, gesamt=9), "3 of 9 batteries")
      self.assertEqual(T.t("gibt.es.nicht", "en"), "gibt.es.nicht")
      self.assertEqual(T.t("begriffe.programmname", "en"), "Mathias Akku-Werkzeug")

   def test_uebersetzung_muster(self):
      from pyalc7t import texte as T
      self.assertEqual(T.en("Abbrechen"), "Cancel")
      self.assertIsNone(T.en("Diesen Text gibt es sicher nicht 0815"))
      self.assertEqual(T.uebersetzen("Diesen Text gibt es nicht", "en"), "Diesen Text gibt es nicht")
      self.assertEqual(T.uebersetzen("Abbrechen", "de"), "Abbrechen")
      # %-Muster aus den Desktop-Texten / %-pattern from the desktop texts
      muster = [d for d in T._U if d.count("%s") == 1 and "%%" not in d and len(d) > 8][:1]
      if muster:
         probe = muster[0] % "XYZ"
         self.assertIn("XYZ", T.en(probe))

   def test_gleiche_begriffe(self):
      """Begriffsverzeichnis: Katalogtexte mit „Akkutyp“ sagen englisch „battery type“ usw. (in pruefen enthalten),
      und die Gliederung hat die vereinbarte Reihenfolge. / glossary and structure."""
      from pyalc7t import texte as T
      self.assertEqual(T.t("begriffe.einsatzort", "en"), "place of use")
      for k in ("nav.uebersicht", "nav.ladelotse", "nav.akkus", "nav.auswertung", "nav.meldungen",
                "nav.einstellungen_konto"):
         self.assertTrue(T.hat(k), k)

   def test_sprache_normieren(self):
      from pyalc7t import texte as T
      self.assertEqual(T.sprache_pruefen("en-GB"), "en")
      self.assertEqual(T.sprache_pruefen("de_DE.UTF-8"), "de")
      self.assertEqual(T.sprache_pruefen(""), "de")

   def test_erzeugte_dateien_aktuell(self):
      """android/assets/texte.json, colors.xml, dimens.xml passen zu den Quellen. / generated files up to date."""
      import subprocess
      r = subprocess.run([sys.executable, os.path.join(WURZEL, "werkzeuge", "gemeinsam_erzeugen.py"), "--pruefen"],
                         capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

   def test_gestaltung(self):
      from pyalc7t import gestaltung as G, kachel
      self.assertEqual(G.zustand(5)["farbe"], "#22aa44")
      self.assertIn(".s6{background:#dd2222", G.css())
      self.assertIn("zustand_s2", G.android_colors_xml())
      # Desktop-Kacheln nehmen dieselben Werte / desktop tiles use the same values
      self.assertEqual(kachel.FARBEN["voll"][1], G.kachel_farben()["voll"][1])


class Api(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      from pyalc7t.akkudb import db
      with db() as c:
         c.execute("DELETE FROM akkus"); c.execute("DELETE FROM vorgaenge")
         c.execute("DELETE FROM vorlagen WHERE name LIKE 'T810%'")
         c.execute("INSERT INTO vorlagen(name, akkutyp, zellen, cnenn, ilad, ientl, hersteller, bauform) "
                   "VALUES('T810 AA', ?, 1, 2.0, 1.0, 0.5, 'Panasonic', 'AA')", (AKKU_TYP_NIMH,))
         v1 = c.execute("SELECT id FROM vorlagen WHERE name='T810 AA'").fetchone()[0]
         c.execute("INSERT INTO vorlagen(name, akkutyp, zellen, cnenn, ilad, ientl, hersteller, bauform) "
                   "VALUES('T810 18650', ?, 1, 3.0, 1.0, 1.0, 'EVE', '18650')", (AKKU_TYP_LIION,))
         v2 = c.execute("SELECT id FROM vorlagen WHERE name='T810 18650'").fetchone()[0]
         for nr, vid, bez, ort, gast in (("1", v1, "Fernbedienung", "Fernbedienung Rolladen 1 Wohnzimmer", 0),
                                         ("2", v1, "Uhr", "Küchenuhr", 0), ("10", v2, "Lampe", "", 0),
                                         ("G-001", v1, "Gast", "", 1)):
            c.execute("INSERT INTO akkus(nummer, vorlage_id, bezeichnung, einsatzort, gast, datum) "
                      "VALUES(?,?,?,?,?,?)", (nr, vid, bez, ort, gast, "2024-01-01"))
         heute = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
         # Akku 2: 1,0 Ah von 2,0 Ah gemessen = 50 %; Akku 1: 1,9 Ah = 95 %
         c.execute("INSERT INTO vorgaenge(nummer, kanal, programm, start, ende, geladen, entladen, ergebnis) "
                   "VALUES('2', 1, 'Entladen/Laden', ?, ?, 1.1, 1.0, 'Programmende')", (heute, heute))
         c.execute("INSERT INTO vorgaenge(nummer, kanal, programm, start, ende, geladen, entladen, ergebnis) "
                   "VALUES('1', 1, 'Entladen/Laden', ?, ?, 2.0, 1.9, 'Programmende')", (heute, heute))

   def server(self, akkus=True, einrichtung=None):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False, akkus=akkus),
                     einrichtung)
      srv.starten()
      self.addCleanup(srv.stoppen)
      return srv

   def hole(self, srv, pfad, daten=None, roh=False, schluessel=TOKEN, kopf=None):
      body = json.dumps(daten).encode() if daten is not None else None
      r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad), data=body,
                                 method="POST" if body is not None else "GET")
      if schluessel:
         r.add_header("Authorization", "Bearer " + schluessel)
      for k, v in (kopf or {}).items():
         r.add_header(k, v)
      try:
         with urllib.request.urlopen(r, timeout=20) as a:
            t = a.read()
            return a.status, (t if roh else json.loads(t))
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read() or b"{}")

   def test_liste_sortieren_filtern(self):
      srv = self.server()
      c, d = self.hole(srv, "/api/v1/akkus")
      self.assertEqual(c, 200, d)
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["1", "2", "10"])     # ohne Gast / without guest
      self.assertEqual(d["akkus"][0]["vorlage"], "T810 AA")                     # alte Felder / legacy fields
      self.assertEqual(d["akkus"][0]["akkutyp"], AKKU_TYP_NIMH)
      c, d = self.hole(srv, "/api/v1/akkus?sort=zustand&richtung=ab")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["1", "2", "10"])     # 95 %, 50 %, leer am Ende
      c, d = self.hole(srv, "/api/v1/akkus?sort=zustand&richtung=auf")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["2", "1", "10"])
      self.assertEqual(d["akkus"][0]["zustand_prozent"], 50)
      c, d = self.hole(srv, "/api/v1/akkus?filter=chemie:Li-Ion")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["10"])
      c, d = self.hole(srv, "/api/v1/akkus?herkunft=gast")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["G-001"])
      c, d = self.hole(srv, "/api/v1/akkus?gast=1&sort=nummer")
      self.assertEqual(len(d["akkus"]), 4)
      c, d = self.hole(srv, "/api/v1/akkus?einsatzort=rolladen")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["1"])
      c, d = self.hole(srv, "/api/v1/akkus?einsatzort=-")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["10"])
      c, d = self.hole(srv, "/api/v1/akkus?sort=einsatzort")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["1", "2", "10"])
      self.assertIn("Küchenuhr", d["auswahl"]["einsatzorte"])

   def test_ansicht_merken(self):
      srv = self.server()
      c, d = self.hole(srv, "/api/v1/akkus?sort=nummer&richtung=ab&chemie=NiMH&merken=1")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["2", "1"])
      c, a = self.hole(srv, "/api/v1/akkus/ansicht")
      self.assertEqual((a["sort"], a["richtung"], a["filter"]), ("nummer", "ab", {"chemie": "NiMH"}))
      c, d = self.hole(srv, "/api/v1/akkus?ansicht=1")
      self.assertEqual([x["nummer"] for x in d["akkus"]], ["2", "1"])
      c, r = self.hole(srv, "/api/v1/akkus/ansicht", dict(sort="zyklen", richtung="auf", filter={"unsinn": "x"}))
      self.assertEqual(r["ansicht"], {"sort": "zyklen", "richtung": "auf", "filter": {}})

   def test_detail_und_einsatzort(self):
      srv = self.server()
      c, d = self.hole(srv, "/api/v1/akkus/1")
      self.assertEqual(c, 200, d)
      self.assertEqual(d["stamm"]["akkutyp"], "T810 AA")
      self.assertEqual(d["zustand"]["zustand_prozent"], 95)
      self.assertEqual(len(d["vorgaenge"]), 1)
      self.assertTrue(d["darf_aendern"])
      self.assertEqual(self.hole(srv, "/api/v1/akkus/999")[0], 404)
      c, k = self.hole(srv, "/api/v1/akkus/1/kurve")
      self.assertEqual((c, k["vorhanden"]), (200, False))
      c, r = self.hole(srv, "/api/v1/akkus/10/einsatzort", dict(einsatzort="  Taschenlampe   Auto "))
      self.assertEqual((c, r["einsatzort"]), (200, "Taschenlampe Auto"))
      c, w = self.hole(srv, "/api/v1/wo?text=taschenlampe")
      self.assertEqual(w["orte"][0]["akkus"][0]["nummer"], "10")
      c, w = self.hole(srv, "/api/v1/wo?text=1")
      self.assertEqual(w["akku"]["einsatzort"], "Fernbedienung Rolladen 1 Wohnzimmer")
      c, e = self.hole(srv, "/api/v1/einsatzorte")
      self.assertIn("Taschenlampe Auto", e["einsatzorte"])
      c, r = self.hole(srv, "/api/v1/akkus/10/bearbeiten", dict(notiz="neu", kaufdatum="2025-02-03", preis="3,5"))
      self.assertEqual(c, 200, r)
      self.assertEqual(self.hole(srv, "/api/v1/akkus/10/bearbeiten", dict(kaufdatum="03.02.2025"))[0], 400)
      c, d = self.hole(srv, "/api/v1/akkus/10")
      self.assertEqual((d["stamm"]["notiz"], d["stamm"]["kaufdatum"], d["stamm"]["preis"]), ("neu", "2025-02-03", 3.5))
      c, r = self.hole(srv, "/api/v1/akkus/10/einsatzort", dict(einsatzort=""))
      self.assertEqual(r["einsatzort"], "")

   def test_rechte(self):
      srv = self.server(akkus=False)
      c, r = self.hole(srv, "/api/v1/akkus/1/einsatzort", dict(einsatzort="x"))
      self.assertEqual(c, 403)
      c, r = self.hole(srv, "/api/v1/akkus/1/einsatzort", dict(einsatzort="x"), kopf={"Accept-Language": "en"})
      self.assertIn("permission", r["meldung"])
      self.assertEqual(self.hole(srv, "/api/v1/akkus/1", schluessel="falsch")[0], 401)

   def test_typsuche(self):
      srv = self.server()
      c, d = self.hole(srv, "/api/v1/akkutypen/suche?chemie=NiMH&bauform=Mignon&kapazitaet_von=1900&kapazitaet_bis=2100")
      self.assertEqual(c, 200, d)
      t = d["treffer"]
      self.assertTrue(t[0]["exakt"])
      self.assertEqual(t[0]["quelle"], "eigen")                  # eigene bei Gleichstand zuerst / own first on tie
      self.assertEqual(t[0]["name"], "T810 AA")
      quoten = [x["quote"] for x in t]
      self.assertEqual(quoten, sorted(quoten, reverse=True))
      self.assertTrue(any(not x["exakt"] for x in t))
      c, d = self.hole(srv, "/api/v1/akkutypen/suche?quelle=eigene&spannung=3,6&bauform=18650")
      self.assertEqual(d["treffer"][0]["name"], "T810 18650")
      c, d = self.hole(srv, "/api/v1/akkutypen/suche", kopf={"Accept-Language": "en"})
      self.assertTrue(d["fehlt"]); self.assertIn("at least one", d["meldung"])

   def test_typsuche_rangfolge_logik(self):
      from pyalc7t import typsuche as S
      k = dict(chemie="nimh", spannung=1.2, zellen=1, kapazitaet=2000, bauform="AA", bauform_text="AA",
               laenge=50.5, durchmesser=14.5, gewicht=27, hersteller="Panasonic", text="eneloop", name="x")
      self.assertEqual(S.bewerten(k, dict(chemie="NiMH", kapazitaet_von=1900))[0], 100.0)
      nah = S.bewerten(k, dict(chemie="NiMH", kapazitaet_von=2200))[0]
      fern = S.bewerten(k, dict(chemie="NiMH", kapazitaet_von=3500))[0]
      self.assertTrue(100 > nah > fern > 0)
      self.assertEqual(S.bauform_norm("HR6"), "AA")
      self.assertEqual(S.bauform_norm("Mignon"), "AA")
      self.assertEqual(S.bauform_norm("eneloop AAA 800"), "AAA")

   def test_texte_css_symbol(self):
      srv = self.server()
      c, d = self.hole(srv, "/texte.json?sprache=en", schluessel=None)
      self.assertEqual((c, d["sprache"], d["texte"]["nav.akkus"]), (200, "en", "Batteries"))
      c, d = self.hole(srv, "/texte.json?alle=1", schluessel=None)
      self.assertEqual(d["de"]["nav.akkus"], "Akkus")
      c, css = self.hole(srv, "/stil.css", schluessel=None, roh=True)
      self.assertIn(b".s5{", css)
      c, png = self.hole(srv, "/favicon.png", schluessel=None, roh=True)
      self.assertTrue(png.startswith(b"\x89PNG"))
      c, gpl = self.hole(srv, "/lizenz", schluessel=None, roh=True)
      self.assertEqual(c, 200); self.assertIn(b"GNU GENERAL PUBLIC LICENSE", gpl)

   def test_sprache_je_benutzer(self):
      import tempfile
      from pyalc7t import konto as K, einrichtung as E
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      e = E.Einrichtung(os.path.join(d, "Dienst.toml"))
      e.konto.benutzer_anlegen("chef", "geheim-geheim-0", "verwalter")
      e.konto.benutzer_anlegen("anna", "geheim-geheim-1", "bediener")
      srv = self.server(einrichtung=e)
      c, r = self.hole(srv, "/api/v1/anmelden", dict(benutzer="anna", passwort="geheim-geheim-1"), schluessel=None)
      self.assertEqual(c, 200, r)
      sch = r["schluessel"]
      c, r = self.hole(srv, "/api/v1/ich/sprache", dict(sprache="en"), schluessel=sch)
      self.assertEqual((c, r["sprache"]), (200, "en"), r)
      self.assertEqual(r["meldung"], "Language saved.")
      c, r = self.hole(srv, "/api/v1/ich/sprache", schluessel=sch)
      self.assertEqual(r["sprache"], "en")
      # ohne ?lang= gilt die Sprache des Kontos / without ?lang= the account language applies
      c, r = self.hole(srv, "/api/v1/akkus/999", schluessel=sch)
      self.assertEqual(r["meldung"], "Unknown battery")
      c, r = self.hole(srv, "/api/v1/akkus/999?lang=de", schluessel=sch)
      self.assertEqual(r["meldung"], "Akku unbekannt")
      self.assertEqual(self.hole(srv, "/api/v1/ich/sprache", dict(sprache="fr"), schluessel=sch)[0], 400)


class Meldungstexte(unittest.TestCase):
   def test_mqtt_beide_sprachen(self):
      from pyalc7t import meldungen as MZ

      class Client(object):
         def __init__(self):
            self.n = []

         def senden(self, t, n):
            self.n.append((t, n)); return True

      class Bruecke(object):
         client = Client()

      class Zst(object):
         beobachter = []
      for sprache, erwartet in (("de", "Ladelotse: Akku 7 umstecken"), ("en", None)):
         b = Bruecke(); b.client = Client()
         z = MZ.Zustellung(Zst(), {"meldungen": {"an": True, "sprache": sprache}, "mqtt": {}}, mqtt=b)
         z.zustellen(dict(art="fertig", text="Gerät · Kanal 1: fertig – Akku 7",
                          text_en="Gerät · channel 1: finished – battery 7"))
         d = json.loads(b.client.n[0][1])
         self.assertEqual(d["text_de"], "Gerät · Kanal 1: fertig – Akku 7")
         self.assertEqual(d["text_en"], "Gerät · channel 1: finished – battery 7")
         self.assertEqual(d["text"], d["text_%s" % sprache])
      self.assertEqual(MZ.pruefen({"meldungen": {"an": True, "sprache": "fr"}}),
                       ["Meldungen: sprache muß eine dieser sein: de, en"])   # 0.9.1: Liste aus texte/<code>/


if __name__ == "__main__":
   unittest.main()
