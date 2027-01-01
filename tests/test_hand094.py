# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Handeingabe – Vorgang von Hand, Innenwiderstand von Hand (Vierleiter), Gerätebeschreibungen ohne
# Protokoll, neue Merkmale (pc_schnittstelle, anbindung, temperaturfuehler, verpolschutz_ri), Ladelotse ohne Steuerung,
# Schema-Umbau einer alten Datenbank (Altdaten unberührt), Schnittstelle /api/v1/hand/…, Texte DE/EN.
# Eigenes HOME (Scratch), keine Geräte, nichts wirkt nach außen (PYALC7T_TEST=1).
# 0.9.4: manual entry – run by hand, internal resistance by hand, descriptions without protocol, new features, pilot
# without control, schema upgrade of an old database (old data untouched), interface, texts. Scratch HOME, no devices.
import datetime, json, os, sqlite3, sys, tempfile, textwrap, unittest, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from pyalc7t import treiberdatei as TD, merkmale as M, programmnamen as PN, texte as TX

HAND_GERAETE = {"alc9000", "liitokala-lii500", "vapcell-s4plus", "powerex-mh-c9000", "powerex-mh-c9000pro",
                "xtar-vc8", "opus-bt-c3100",
                # 0.9.4: Geräteentwürfe des Zwillings / device drafts (tests/test_entwuerfe094.py)
                "alc1000-expert", "alc1010-expert", "alc2000-expert", "alm7003", "alc100", "alm7000", "alm7002",
                "pml9000", "akku-kapazitaets-messgeraet", "rim1000",
                # 0.9.4 (nach der Testfassung): Ausführung ohne RS-232 (tests/test_format094b.py) / version without RS-232
                "alc7000-422-51",
                # 0.9.4 (Geräteentwürfe Runde 2): / device drafts round 2 (tests/test_runde2_094.py)
                "gzm500", "pb500", "dlyfull-t5"}
NEUE_SPALTEN = ("herkunft", "treiber", "geraeteprogramm", "endwert", "aus_voll", "u_ende", "strom", "bemerkung",
                "eingetragen")
NEUE_TABELLEN = ("ri_messungen", "hand_offen")


def _eigene_leeren():
   from pyalc7t import handeingabe as H
   for t in list(H.eigene_handgeraete()):
      H.eigenes_setzen(t, False)


def _leeren(A):
   for m in (A._GEPRUEFT, A._SCHEMA_OK, A._UMBAU_SPERRE, A._UMBAU_GEMELDET, A._UMBAU_VERWEIGERT,
             A._RUECKFRAGE_OFFEN, A._ABGEGLICHEN):
      m.clear()
   A._cache.clear()


def _alte_db(pfad):
   """Datenbank im Stand VOR 0.9.4 anlegen (ohne neue Tabellen und Spalten) und mit Testdaten füllen.
   create a database as BEFORE 0.9.4 (without new tables/columns) and fill it with test data."""
   from pyalc7t import akkudb as A
   tab, namen, sp = A._TABELLEN, A._TABELLENNAMEN, A._SPALTEN
   try:
      alt = tab
      for t in NEUE_TABELLEN:
         i = alt.index("CREATE TABLE IF NOT EXISTS %s(" % t)
         j = alt.index(");", i) + 2
         alt = alt[:i] + alt[j:]
      alt = alt.replace("CREATE INDEX IF NOT EXISTS ri_messungen_nummer ON ri_messungen(nummer);", "")
      A._TABELLEN = alt
      A._TABELLENNAMEN = tuple(t for t in namen if t not in NEUE_TABELLEN)
      A._SPALTEN = dict(sp, vorgaenge={k: v for k, v in sp["vorgaenge"].items() if k not in NEUE_SPALTEN})
      A.DBPFAD = pfad
      _leeren(A)
      with A.db() as c:
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl) VALUES(1,'Eneloop AA',3,1,1.9,0.95,0.38)")
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl) VALUES(2,'Pack 4',3,4,2.0,1.0,0.4)")
         c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id,erstaufnahme) VALUES('1','Zelle',1,?)",
                   (json.dumps({"ri_mohm": 23, "zeit": "2026-01-02 10:00", "urteil": "gut"}),))
         c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id) VALUES('2','Pack',2)")
         c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id) VALUES('3','Zelle 3',1)")
         c.execute("""INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,umax,umin,deltapeak,
                      ergebnis,messdatei,geraet) VALUES('1',1,'Test','2026-01-01 10:00','2026-01-01 18:00',2.2,1.85,
                      1.5,1.0,0.0,'Akku voll','',1)""")
      cols = [r[1] for r in sqlite3.connect(pfad).execute("PRAGMA table_info(vorgaenge)")]
      assert "herkunft" not in cols, cols
   finally:
      A._TABELLEN, A._TABELLENNAMEN, A._SPALTEN = tab, namen, sp
      _leeren(A)


class _MitDB(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from pyalc7t import akkudb as A
      cls.alt_pfad = A.DBPFAD
      cls.pfad = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "alt093.sqlite")
      _alte_db(cls.pfad)
      A.DBPFAD = cls.pfad
      TD.alle(True)

   @classmethod
   def tearDownClass(cls):
      from pyalc7t import akkudb as A
      A.DBPFAD = cls.alt_pfad
      _leeren(A)


# ---------------------------------------------------------------------------------------------- Datenbank / migration
class Umbau(_MitDB):
   def test_altdaten_unberuehrt_und_neue_spalten(self):
      from pyalc7t import akkudb as A
      with A.db() as c:
         cols = {r[1] for r in c.execute("PRAGMA table_info(vorgaenge)")}
         self.assertTrue(set(NEUE_SPALTEN) <= cols)
         for t in NEUE_TABELLEN:
            self.assertTrue(c.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone(), t)
         r = c.execute("SELECT * FROM vorgaenge WHERE nummer='1' AND programm='Test'").fetchone()
      self.assertEqual((r["herkunft"], r["aus_voll"], r["entladen"], r["geladen"], r["ergebnis"]),
                       ("geraet", None, 1.85, 2.2, "Akku voll"))
      # Kapazität wie vorher / capacity as before
      self.assertEqual(A.gemessene_kapazitaet("1"), (1.85, "2026-01-01 18:00"))
      # alte Erstaufnahme mit ganzen mΩ bleibt lesbar / old first check-in stays readable
      from pyalc7t import lotse as L
      self.assertEqual(L.erstaufnahme_von("1")["ri_mohm"], 23)
      self.assertIn("Ri 23 mΩ", L.erstaufnahme_html("1"))


# ---------------------------------------------------------------------------------------------- Vorgang von Hand
class VorgangVonHand(_MitDB):
   def test_eintragen_und_kapazitaet_nur_aus_voll(self):
      from pyalc7t import akkudb as A, handeingabe as H
      # Entladen ohne „aus voll“ → zählt nicht / discharge not from full → does not count
      vid, w = H.vorgang_von_hand("3", treiber="vapcell-s4plus", programm="entladen", start="2026-12-01 08:00",
                                  ende="2026-12-01 12:00", kanal=2, entladen_mah=900)
      self.assertEqual(A.gemessene_kapazitaet("3"), (None, None))
      with A.db() as c:
         r = c.execute("SELECT * FROM vorgaenge WHERE id=?", (vid,)).fetchone()
      self.assertEqual((r["herkunft"], r["treiber"], r["geraeteprogramm"], r["endwert"], r["aus_voll"], r["programm"],
                        r["entladen"], r["kanal"], r["geraet"]),
                       ("hand", "vapcell-s4plus", "Discharge", "entladen", 0, "Entladen", 0.9, 2, 0))
      self.assertFalse(H.kapazitaet_zaehlt(r))
      self.assertIn(TX.t("c_hand094.nicht_kapazitaet", "de"), H.anzeige_ergebnis(r, "de"))
      # „Cap test“ (test) lädt vorher selbst voll → zählt / charges first → counts
      vid2, w = H.vorgang_von_hand("3", treiber="vapcell-s4plus", programm="Cap test", start="2026-12-02 08:00",
                                   ende="2026-12-02 16:00", entladen_mah=1800, geladen_mah=2100)
      self.assertEqual(w, [])
      self.assertEqual(A.gemessene_kapazitaet("3"), (1.8, "2026-12-02 16:00"))
      # Gesundheit/Verlauf: dieselbe Regel / health/history: same rule
      from pyalc7t import gesundheit as GES
      kap = GES.bewerten("3")["kapazitaeten"]
      self.assertEqual([round(k[1], 3) for k in kap], [1.8])
      # Entladen ausdrücklich aus vollem Akku → zählt / explicitly from full → counts
      H.vorgang_von_hand("3", treiber="vapcell-s4plus", programm="entladen", ende="2026-12-03 12:00",
                         entladen_mah=1750, aus_voll=True)
      self.assertEqual(A.gemessene_kapazitaet("3")[0], 1.75)
      # Schnittstellenform / interface form
      d = H.vorgang_api(r, "en")
      self.assertEqual((d["herkunft"], d["kapazitaet_zaehlt"], d["entladen_mah"], d["kennzeichen"]),
                       ("hand", False, 900.0, "by hand"))
      self.assertIn("Discharge", d["programm_anzeige"])

   def test_pruefung(self):
      from pyalc7t import handeingabe as H
      with self.assertRaises(H.Eingabefehler):
         H.vorgang_pruefen("999", treiber="xtar-vc8", programm="laden", ende="2026-12-01 10:00")
      with self.assertRaises(H.Eingabefehler):
         H.vorgang_pruefen("3", treiber="gibtsnicht", programm="laden", ende="2026-12-01 10:00")
      with self.assertRaises(H.Eingabefehler):
         H.vorgang_pruefen("3", treiber="xtar-vc8", programm="laden", start="2026-12-01 10:00",
                           ende="2026-12-01 09:00")
      with self.assertRaises(H.Eingabefehler):
         H.vorgang_pruefen("3", treiber="xtar-vc8", programm="laden", ende="2026-12-01 10:00", kanal=9)
      zukunft = (datetime.datetime.now() + datetime.timedelta(days=2)).strftime("%Y-%m-%d %H:%M")
      with self.assertRaises(H.Eingabefehler) as e:
         H.vorgang_pruefen("3", treiber="xtar-vc8", programm="laden", ende=zukunft)
      self.assertIn("future", e.exception.args[0].text("en"))
      # Plausibilität: Tippfehler (Ah statt mAh), Endwert-Bedeutung / plausibility
      w, warn = H.vorgang_pruefen("3", treiber="xtar-vc8", programm="Grad.", ende="2026-12-01 10:00",
                                  entladen_mah=19000)
      self.assertTrue(any("19000" in x or "19.000" in x for x in warn), warn)
      w, warn = H.vorgang_pruefen("3", treiber="xtar-vc8", programm="laden", ende="2026-12-01 10:00",
                                  entladen_mah=500)
      self.assertTrue(any(str(x) == TX.t("c_hand094.w_endwert_geladen", "de") for x in warn), warn)
      self.assertIsNone(w["aus_voll"])                   # Laden: bedeutungslos / meaningless for charging

   def test_logbuch_deutsch_und_englisch(self):
      from pyalc7t import akkudb as A, handeingabe as H
      H.vorgang_von_hand("2", treiber="alc9000", programm="test", ende="2026-12-05 10:00", entladen_mah=1950,
                         kanal=4)
      with A.db() as c:
         t = c.execute("SELECT text FROM logbuch WHERE nummer='2' ORDER BY id DESC").fetchone()["text"]
      self.assertTrue(t.startswith("Von Hand eingetragen:"), t)
      self.assertIn("ALC 9000", t)
      en = TX.uebersetzen(t, "en")
      self.assertIn("Entered by hand", en)


# ---------------------------------------------------------------------------------------------- Innenwiderstand
class RiVonHand(_MitDB):
   def test_eine_nachkommastelle_mehrfach_und_getrennt(self):
      from pyalc7t import handeingabe as H, verlauf as V, lebenslauf as LL
      H.ri_von_hand("2", "80.04", treiber="alc8500-2", strom_a=1.0, ladezustand="voll", temp_c="21,5",
                    zeit="2026-10-01 10:00")
      H.ri_von_hand("2", 120.0, treiber="alc8500-2", ladezustand="voll", zeit="2026-11-01 10:00")
      H.ri_von_hand("2", 130.0, ladezustand="leer", zeit="2026-11-02 10:00")
      H.ri_von_hand("2", 125.0, ladezustand="voll", zeit="2026-12-01 10:00")
      rows = H.ri_messungen("2")
      self.assertEqual([r["mohm"] for r in rows], [80.0, 120.0, 130.0, 125.0])
      self.assertEqual(rows[0]["temp_c"], 21.5)
      self.assertEqual(rows[0]["herkunft"], "hand_vierleiter")
      # Anstieg nur beim selben Ladezustand (voll), je Zelle (4 Zellen) / same state only, per cell
      an = H.ri_anstieg("2")
      self.assertEqual((round(an[0], 2), round(an[1], 2), an[3]), (20.0, 31.25, 3))
      # Verlauf: eigene Reihe, Schätzwerte unberührt / history: own series, estimates untouched
      d = V.daten("2")
      self.assertEqual(d["ri"], [])
      self.assertEqual(len(d["ri_hand"]), 4)
      w = V.warnung("2", schwelle_ri=50, sprache="de")
      self.assertIn("Innenwiderstand von Hand (Vierleiter)", w)
      self.assertIn("Vierleiter", V.html("2", sprache="de"))
      self.assertIn("four-wire", V.html("2", sprache="en"))
      # Alterungsvorschlag: eigener Grund / ageing suggestion: own reason
      self.assertIn("Vierleiter", str(LL.vorschlag("2") or ""))
      # Paarung: Quelle wählbar, nicht gemischt / pairing: source selectable, never mixed
      from pyalc7t import paarung as PA
      self.assertAlmostEqual(H.ri_aktuell("2"), 0.03125)
      self.assertIn("Vierleiter", H.ri_html("2", "de"))

   def test_pruefung_und_api_form(self):
      from pyalc7t import handeingabe as H
      for falsch in (0, -1, "x", 200000):
         with self.assertRaises(H.Eingabefehler):
            H.ri_pruefen("1", falsch)
      with self.assertRaises(H.Eingabefehler):
         H.ri_pruefen("1", 20, ladezustand="viertel")
      w, warn = H.ri_pruefen("1", 0.4)
      self.assertTrue(warn)                                   # sehr niedrig / very low
      rid = H.ri_eintragen(w)
      d = H.ri_api(next(r for r in H.ri_messungen("1") if r["id"] == rid), "en")
      self.assertEqual((d["mohm"], d["ladezustand_text"], d["herkunft_text"]), (0.4, "unknown", "by hand, four-wire"))
      self.assertTrue(H.ri_loeschen(rid))

   def test_erstaufnahme_wird_vorgang(self):
      from pyalc7t import handeingabe as H
      rid = H.erstaufnahme_ri("1", 23.47)
      r = next(x for x in H.ri_messungen("1") if x["id"] == rid)
      self.assertEqual((r["mohm"], r["bemerkung"]), (23.5, "Erstaufnahme"))
      self.assertIsNone(H.erstaufnahme_ri("1", None))

   def test_gast_nimmt_ri_mit(self):
      from pyalc7t import gast as G, handeingabe as H
      g = G.anlegen(vorlage_id=1)
      H.ri_von_hand(g, 44.4, ladezustand="voll")
      neu = G.uebernehmen(g)
      self.assertEqual([r["mohm"] for r in H.ri_messungen(neu)], [44.4])
      self.assertEqual(H.ri_messungen(g), [])

   def test_verpol_warnung(self):
      t, deutlich = M.verpol_ri_hinweis("alc8500-2", "de")
      self.assertTrue(deutlich)
      self.assertIn("keinen Verpolungsschutz", t)
      self.assertIn("S. 14", t)
      t, deutlich = M.verpol_ri_hinweis("robbe-alc8500-2", "en")          # geerbt / inherited
      self.assertTrue(deutlich); self.assertIn("no reverse-polarity protection", t)
      t, deutlich = M.verpol_ri_hinweis(None, "de")                       # anderes Meßgerät / other meter
      self.assertTrue(deutlich)
      self.assertEqual(M.merkmal("voltcraft-alc8500", "verpolschutz_ri").seite, "24")


# ---------------------------------------------------------------------------------------------- Geräte / Merkmale
class Geraete(unittest.TestCase):
   def setUp(self):
      TD.alle(True)

   def test_getrennt_von_den_treibern(self):
      bs, fehler = TD.alle()
      self.assertEqual(fehler, [])
      self.assertEqual(len(bs), 14)                          # Treiber unverändert / drivers unchanged
      self.assertFalse(HAND_GERAETE & {b.schluessel for b in bs})
      self.assertEqual({b.schluessel for b in TD.handgeraete()}, HAND_GERAETE)
      self.assertEqual(len(TD.alle_geraete()), 13 + len(HAND_GERAETE))     # ohne alm-basis (Vorlage)
      for s in HAND_GERAETE:
         b = TD.beschreibung(s)
         self.assertTrue(b.ohne_protokoll, s)
         self.assertEqual(b.merkmal_hinweise, [], s)
         self.assertEqual(PN.pruefen(b.daten), [], s)
         self.assertEqual(M.merkmal(b, "anbindung").wert, M.ANB_KEINE, s)
         self.assertFalse(M.angebunden(b), s)
         # 0.9.4: Vapcell S4 Plus (je Schacht) und ALM 7002 (ansteckbar) haben belegt einen Fühler
         # 0.9.4: Vapcell S4 Plus (per slot) and ALM 7002 (pluggable) have a documented sensor
         self.assertEqual(M.temperaturgrenze_wirksam(b), s in ("vapcell-s4plus", "alm7002"), s)
         for p in b.programme:
            self.assertIn(p["app"], PN.PROG, s)
            if p.get("endwert"):
               self.assertTrue(p.get("quelle"), (s, p))

   def test_werte_laut_blatt(self):
      self.assertEqual(M.merkmal("alc9000", "pc_schnittstelle").wert, M.JA)
      self.assertEqual(M.merkmal("alc9000", "verpolschutz").wert, M.UNBEKANNT)
      self.assertEqual(M.merkmal("liitokala-lii500", "verpolschutz").wirksam, M.JA)
      self.assertIn("anti-reverse", M.merkmal("liitokala-lii500", "verpolschutz").quelle)
      self.assertEqual(M.merkmal("vapcell-s4plus", "verpolschutz").wirksam, M.JA)
      for s in ("powerex-mh-c9000", "xtar-vc8", "opus-bt-c3100"):
         self.assertEqual(M.merkmal(s, "verpolschutz").wert, M.UNBEKANNT, s)
      self.assertEqual(PN.endwert("liitokala-lii500", "entladen_laden"), "geladen")      # FAST TEST
      self.assertEqual(PN.endwert("liitokala-lii500", "test"), "entladen")               # NOR TEST
      self.assertEqual(PN.geraetename("powerex-mh-c9000", "formieren"), "Break-In")
      # PRO: kein Cycle, nur NiMH / PRO: no cycle, NiMH only
      pro = TD.beschreibung("powerex-mh-c9000pro")
      self.assertNotIn("zyklisch", [p["app"] for p in pro.programme])
      self.assertEqual([t["app"] for t in pro.akkutypen], ["nimh"])
      self.assertIn("1000 mA", pro.hinweis)                                            # geerbt / inherited
      self.assertEqual(PN.anzeige("xtar-vc8", "test", "de"), "Kapazität messen (am Gerät: Grad.)")

   def test_bestehende_treiber_neue_merkmale(self):
      for b in TD.alle()[0]:
         self.assertEqual(M.merkmal(b, "anbindung").wert, M.ANB_STEUERN, b.schluessel)
         self.assertTrue(M.angebunden(b), b.schluessel)
         self.assertEqual(M.merkmal(b, "pc_schnittstelle").wert, M.JA, b.schluessel)
      for s in ("alc5000", "alc8500", "alc8500-2", "robbe-alc8500-2", "voltcraft-alc8500"):
         w = M.merkmal(s, "verpolschutz_ri")
         self.assertEqual((w.wert, w.wirksam), (M.NEIN, M.NEIN), s)
         self.assertTrue(w.quelle and w.seite, s)
      self.assertEqual(M.merkmal("alc7000", "verpolschutz_ri").wert, M.UNBEKANNT)
      self.assertTrue(M.temperaturgrenze_wirksam("skyrc-mc3000"))
      self.assertFalse(M.temperaturgrenze_wirksam("alc8500-2"))             # unbekannt wie fehlt / unknown = missing
      self.assertIn(TX.t("c_hand094.temp_grenze_unwirksam", "de"), M.anzeige_zeilen("alc8500-2", "de"))
      self.assertNotIn(TX.t("c_hand094.temp_grenze_unwirksam", "de"), M.anzeige_zeilen("skyrc-mc3000", "de"))

   def test_pruefsummen_der_vierzehn_unveraendert(self):
      # Feste Werte aus dem Stand vor der Handeingabe (Commit e10d992) / fixed values from before this step
      from pyalc7t import sammlungen as S
      erwartet = _PRUEFSUMMEN
      ist = {b.schluessel: S.treiber_hash(b) for b in TD.alle()[0]}
      self.assertEqual(ist, erwartet)

   def test_funktionen_und_frontplatte(self):
      from pyalc7t import funktionen as FN
      fl = {f["schluessel"]: f for f in FN.funktionen("liitokala-lii500")}
      self.assertEqual(fl["ri_messen"]["geraetename"], "mR")
      # Mac-App 0.9.4 (Zwilling Nr. 241): EIN Druck, alle Werte stehen zugleich in der Anzeige / ONE press
      self.assertEqual(fl["ri_messen"]["tasten"], [{"taste": "kanal_1", "anzeige": "mR"}])
      self.assertEqual(fl["laden"]["herkunft"], "programm")
      basis = dict(format="akku-werkzeug-treiber", formatversion=1, schluessel="x", name="X", protokoll="keine",
                   kanaele=dict(anzahl=2), programme=[dict(app="laden", name="Laden")])
      d = dict(basis, funktionen=[
         dict(schluessel="ri_messen", geraetename="IR", kanaele=[1], chemien=["liion"],
              parameter={"strom": {"art": "strom", "min": 0.1, "max": 1.0, "raster": 0.1},
                         "chemie": {"art": "chemie", "werte": ["liion", "nimh"]}},
              tasten=[{"taste": "mode", "anzahl": 2, "anzeige": "IR"}, {"taste": "ok"}]),
         dict(schluessel="zukunftsfunktion", geraetename="??")],
         frontplatte=dict(quelle="eigene Nachzeichnung", lizenz="CC0",
                          gehaeuse=dict(breite=120, hoehe=90, umriss="M 10 0 L 110 0 Q 120 45 110 90 L 10 90 Q 0 45 10 0 Z"),
                          display=dict(pos=[20, 10, 80, 30]),
                          tasten=[dict(kennung="mode", aufdruck="MODE", form="kreis", pos=[30, 60, 12, 12]),
                                  dict(kennung="ok", aufdruck="OK", form="pfad", pfad="M 70 60 l 10 0 l -5 10 z",
                                       drehung=15)]))
      self.assertEqual(TD.pruefen(d), [])
      # unbekannter Schlüssel: ladbar, Lotse ignoriert / unknown key: loadable, ignored by the pilot
      b = TD.Beschreibung(d, "x.toml")
      self.assertFalse(FN.fuer_lotse(b, "zukunftsfunktion"))
      self.assertIn("zukunftsfunktion", [x["schluessel"] for x in FN.funktionen(b)])    # Handwahl / manual choice
      self.assertTrue(FN.fuer_lotse(b, "ri_messen", "liion"))
      self.assertFalse(FN.fuer_lotse(b, "ri_messen", "nimh"))
      schlecht = dict(d, frontplatte=dict(d["frontplatte"], lizenz="",
                                         tasten=[dict(kennung="mode", form="stern", pos=[1, 2, 3, 4])],
                                         gehaeuse=dict(breite=120, hoehe=90, umriss="kein pfad")))
      f = TD.pruefen(schlecht)
      self.assertTrue(any("lizenz" in x for x in f), f)
      self.assertTrue(any("mode" in x for x in f), f)
      self.assertTrue(any("umriss" in x for x in f), f)
      self.assertTrue(any("„ok“" in x for x in f), f)                     # Taste fehlt in Frontplatte
      d2 = dict(basis, funktionen=[dict(schluessel="ri_messen", parameter={"strom": {"art": "strom", "min": 2, "max": 1}},
                                        endwert="halb", kanaele=[5])])
      self.assertEqual(len(TD.pruefen(d2)), 3)

   def test_auswahl_typ(self):
      erg, h = M.auswerten({"anbindung": "nur_lesen", "temperaturfuehler": {"wert": "fehlt", "kanaele": {"2": "vorhanden"}}})
      self.assertEqual(h, [])
      self.assertEqual(erg["anbindung"]["wert"], M.ANB_LESEN)
      erg, h = M.auswerten({"anbindung": "ja"})
      self.assertEqual(erg["anbindung"]["wert"], M.UNBEKANNT)
      self.assertEqual(len(h), 1)
      self.assertEqual(M.KATALOG["anbindung"].werte(), ("keine", "nur_lesen", "steuern", "unbekannt"))
      self.assertEqual(M.merkmal("alc7000", "temperaturfuehler").wirksam, M.FUEHLER_FEHLT)

   def test_treiberdatei_ohne_protokoll_ohne_befehle(self):
      d = dict(format="akku-werkzeug-treiber", formatversion=1, schluessel="x", name="X", protokoll="keine",
               kanaele=dict(anzahl=2), programme=[dict(app="laden", name="Laden")],
               saetze={"kanal": {"felder": []}})
      f = TD.pruefen(d)
      self.assertTrue(any("saetze" in x for x in f), f)
      d.pop("saetze")
      self.assertEqual(TD.pruefen(d), [])
      d["protokoll"] = "gibtsnicht"
      self.assertTrue(TD.pruefen(d))


# ---------------------------------------------------------------------------------------------- Ladelotse ohne Steuerung
class LotseOhneSteuerung(_MitDB):
   def test_vorschlag_und_offener_vorgang(self):
      from pyalc7t import handeingabe as H, akkudb as A
      # nur eigene Geräte / own devices only
      for t in list(H.eigene_handgeraete()):
         H.eigenes_setzen(t, False)
      with self.assertRaises(H.Eingabefehler) as e:
         H.lotse_vorschlag("3", "liitokala-lii500", "voll", sprache="de")
      self.assertIn("nicht unter Deinen Geräten", e.exception.args[0].text("de"))
      self.assertEqual(H.geraete_mit_funktion("ri_messen"), [])
      for t in ("liitokala-lii500", "vapcell-s4plus", "xtar-vc8"):
         H.eigenes_setzen(t)
      self.assertEqual([x["treiber"] for x in H.geraete_mit_funktion("ri_messen")],
                       ["liitokala-lii500", "vapcell-s4plus", "xtar-vc8"])   # geräteübergreifend / across devices
      self.assertEqual([x["treiber"] for x in H.geraete_mit_funktion("temperatur_messen")], ["vapcell-s4plus"])
      self.assertEqual(H.geraete_mit_funktion("gibt_es_nicht"), [])
      v = H.lotse_vorschlag("3", "liitokala-lii500", "voll", sprache="de")
      self.assertTrue(v["ok"])
      self.assertEqual((v["programm"], v["geraetename"]), ("laden", "CHARGE"))
      self.assertTrue(v["einstellen"].startswith("Am Gerät einstellen:"))
      self.assertIn("CHARGE", v["einstellen"])
      self.assertLessEqual(v["ilad"], 1.0)
      self.assertIn(TX.t("c_hand094.lotse_nicht_ueberwacht", "de"), v["hinweise"])
      # Grenze des Geräts: 1,9 Ah × 0,5 C = 0,95 A; Vapcell Schacht 2 entlädt höchstens 0,5 A
      v = H.lotse_vorschlag("3", "vapcell-s4plus", "messen", kanal=2, sprache="en")
      self.assertEqual(v["programm"], "test")
      self.assertLessEqual(v["ientl"], 0.5)
      self.assertTrue(v["einstellen"].startswith("Set on the device:"))
      # offener Vorgang mit Erinnerung / open run with reminder
      oid = H.offen_anlegen("3", "vapcell-s4plus", "test", kanal=2, start="2026-12-01 08:00", dauer_min=60,
                            erinnern=True)
      self.assertEqual(H.offene("3")[0]["erwartet"], "2026-12-01 09:00")
      faellig = H.faellige_erinnerungen()
      self.assertEqual([r["id"] for r in faellig], [oid])
      self.assertEqual(H.faellige_erinnerungen(), [])        # nur einmal / only once
      self.assertIn("Vapcell S4 Plus", H.erinnerung_text(faellig[0], "de"))
      vid, w = H.offen_beenden(oid, ende="2026-12-01 09:30", entladen_mah=1820, geladen_mah=1900)
      self.assertEqual(H.offene("3"), [])
      with A.db() as c:
         r = c.execute("SELECT * FROM vorgaenge WHERE id=?", (vid,)).fetchone()
      self.assertEqual((r["start"], r["ende"], r["kanal"], r["programm"], r["aus_voll"]),
                       ("2026-12-01 08:00", "2026-12-01 09:30", 2, "Test", 1))
      # verwerfen / discard
      oid = H.offen_anlegen("3", "xtar-vc8", "laden")
      self.assertEqual(H.offen_beenden(oid, verwerfen=True), (None, []))


# ---------------------------------------------------------------------------------------------- Schnittstelle / API
class Schnittstelle(_MitDB):
   @classmethod
   def setUpClass(cls):
      super().setUpClass()
      from pyalc7t import httpdienst as HD, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      cls.srv = HD.Server(z, dict(port=0, token="t0k3n-hand-094", steuern=False, webseite=True, akkus=True))
      cls.srv.starten()

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()
      super().tearDownClass()

   def hole(self, pfad, daten=None):
      url = "http://127.0.0.1:%d%s" % (self.srv.port(), pfad)
      req = urllib.request.Request(url, data=json.dumps(daten).encode() if daten is not None else None,
                                   headers={"Authorization": "Bearer t0k3n-hand-094", "Content-Type": "application/json"},
                                   method="POST" if daten is not None else "GET")
      try:
         with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
      except urllib.error.HTTPError as e:
         return e.code, json.loads(e.read() or b"{}")

   def test_geraete_vorgang_ri(self):
      c, d = self.hole("/api/v1/hand/geraete?lang=en")
      self.assertEqual(c, 200)
      s = {g["schluessel"]: g for g in d["geraete"]}
      self.assertTrue(HAND_GERAETE <= set(s))
      self.assertFalse(s["xtar-vc8"]["angebunden"])
      self.assertTrue(s["alc7000"]["angebunden"])
      self.assertTrue(s["alc8500-2"]["verpol_ri"]["deutlich"])
      c, d = self.hole("/api/v1/hand/vorgang", dict(akku="1", treiber="xtar-vc8", programm="test",
                                                    ende="2026-12-10 10:00", entladen_mah=1880, nur_pruefen=True))
      self.assertEqual((c, d["gespeichert"], d["vorgang"]), (200, False, None))
      c, d = self.hole("/api/v1/hand/vorgang", dict(akku="1", treiber="xtar-vc8", programm="test",
                                                    ende="2026-12-10 10:00", entladen_mah=1880, kanal=3))
      self.assertEqual((c, d["ok"]), (200, True))
      c, d2 = self.hole("/api/v1/hand/vorgaenge?akku=1&nur_hand=1")
      self.assertEqual([v["id"] for v in d2["vorgaenge"]], [d["vorgang"]])
      self.assertEqual(d2["vorgaenge"][0]["herkunft"], "hand")
      c, d = self.hole("/api/v1/hand/vorgang", dict(akku="1", treiber="xtar-vc8", programm="laden"))
      self.assertEqual(c, 400)
      c, d = self.hole("/api/v1/hand/ri", dict(akku="1", mohm="31,26", treiber="alc8500-2", ladezustand="halb"))
      self.assertEqual((c, d["mohm"], d["verpol_ri"]["deutlich"]), (200, 31.3, True))
      c, d = self.hole("/api/v1/hand/ri?akku=1")
      self.assertIn(31.3, [x["mohm"] for x in d["ri"]])
      _eigene_leeren()
      c, d = self.hole("/api/v1/hand/lotse?akku=1&treiber=xtar-vc8&zweck=voll&lang=en")
      self.assertEqual(c, 400)                                             # nicht eigen / not own
      c, d = self.hole("/api/v1/hand/eigene", dict(treiber="xtar-vc8", eigen=True))
      self.assertEqual(c, 200); self.assertIn("xtar-vc8", d["handgeraete"])
      c, d = self.hole("/api/v1/hand/funktion?schluessel=laden")
      self.assertIn("xtar-vc8", [x["treiber"] for x in d["geraete"]])
      c, d = self.hole("/api/v1/hand/lotse?akku=1&treiber=xtar-vc8&zweck=voll&lang=en")
      self.assertEqual((c, d["ok"], d["programm"]), (200, True, "laden"))
      self.assertTrue(d["einstellen"].startswith("Set on the device:"))
      c, d = self.hole("/api/v1/hand/offen_anlegen", dict(akku="1", treiber="xtar-vc8", programm="laden"))
      self.assertEqual(c, 200)
      c, d2 = self.hole("/api/v1/hand/offen")
      self.assertIn(d["offen"], [x["id"] for x in d2["offen"]])
      c, d = self.hole("/api/v1/hand/offen_beenden", dict(id=d["offen"], geladen_mah=1500))
      self.assertEqual((c, d["ok"]), (200, True), d)
      # Erstaufnahme über den bestehenden Pfad: zusätzlich Ri-Vorgang / existing path: Ri run in addition
      c, d = self.hole("/api/v1/lotse/erstaufnahme", dict(akku="2", ri_mohm=88.8))
      self.assertEqual(c, 200, d)
      self.assertTrue(d.get("ri_vorgang"))

   def test_ohne_recht_akkus(self):
      from pyalc7t import httpdienst as HD, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      srv = HD.Server(z, dict(port=0, token="t0k3n-hand-094", steuern=False, webseite=True))
      srv.starten()
      try:
         alt, self.srv = self.srv, srv
         c, d = self.hole("/api/v1/hand/ri", dict(akku="1", mohm=20))
         self.assertEqual(c, 403)
         c, d = self.hole("/api/v1/hand/geraete")
         self.assertEqual(c, 200)
      finally:
         self.srv = alt
         srv.stoppen()


# ---------------------------------------------------------------------------------------------- Webseite / web page
class Weboberflaeche(_MitDB):
   """Mac-App 0.9.4: Akku-Seite liefert die Formulare der Handeingabe; Rolle „Einfach“ sieht nichts davon.
   0.9.4: the battery page delivers the manual entry forms; the role "Simple" sees none of it."""
   @classmethod
   def setUpClass(cls):
      super().setUpClass()
      from pyalc7t import httpdienst as HD, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      cls.srv = HD.Server(z, dict(port=0, token="t0k3n-hand-094", steuern=False, webseite=True, akkus=True))
      cls.srv.starten()

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()
      super().tearDownClass()

   def seite(self, pfad):
      with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.srv.port(), pfad), timeout=10) as r:
         return r.status, r.read().decode("utf-8")

   def test_akku_seite_mit_formularen(self):
      import re
      c, html = self.seite("/akku?nr=1")
      self.assertEqual(c, 200)
      for s in ('id="hv_geraet"', 'id="hv_prog"', 'id="hv_kanal"', 'id="hv_start"', 'id="hv_ende"', 'id="hv_geladen"',
                'id="hv_entladen"', 'id="hv_aus_voll"', 'id="hv_u"', 'id="hv_i"', 'id="hv_bem"', 'id="hr_mohm"',
                'step="0.1"', 'id="hr_strom"', 'id="hr_lz"', 'id="hr_temp"', 'id="hr_verpol"', 'id="h_offen"',
                'id="h_ri"', 'id="hl_geraet"', 'type="datetime-local"', "hand/geraete", "hand/vorgang",
                "nur_pruefen: true", "hand/ri_loeschen", "hand/offen_beenden", "hand/offen_anlegen", "hand/lotse",
                "hand/eigene", "verwerfen: true", "confirm(", "c_hand094.ri_verpol_unbelegt", "hverpol",
                "Math.round(m * 10) / 10", "#hand_lotse", "D.darf_aendern"):
         self.assertIn(s, html, s)
      # Texte vom Dienst eingesetzt, alle Schlüssel vorhanden / texts filled in, all keys exist
      self.assertIn(TX.t("w_hand094.knopf_ri", "de"), html)
      for k in set(re.findall(r'["\']((?:w_hand094|c_hand094|c_prog094)\.[a-z0-9_]*[a-z0-9])["\']', html)):
         self.assertTrue(TX.hat(k), k)
      self.assertIn(TX.t("w_hand094.knopf_vorgang", "en"), self.seite("/akku?nr=1&lang=en")[1])
      # Ladelotse-Seite verweist auf „am Gerät einstellen“ / pilot page links to "set on the device"
      c, html = self.seite("/lotse")
      self.assertIn("hand_lotse", html); self.assertIn("w_hand094.lotse_link", html)

   @unittest.skipUnless(os.path.exists("/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"),
                        "JavaScriptCore fehlt / missing")
   def test_javascript_syntax(self):
      import re, subprocess
      jsc = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      for p in ("/akku?nr=1", "/lotse"):
         for i, js in enumerate(re.findall(r"<script>(.*?)</script>", self.seite(p)[1], re.S)):
            f = os.path.join(d, "s%d.js" % i)
            with open(f, "w", encoding="utf-8") as h:
               h.write(js)
            pruef = os.path.join(d, "pruef.js")
            with open(pruef, "w", encoding="utf-8") as h:
               h.write("new Function(readFile(%s)); print('OK');" % json.dumps(f))
            r = subprocess.run([jsc, pruef], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.stdout.strip(), "OK", "%s: %s" % (p, r.stderr[:300]))

   def test_rolle_einfach_sieht_nichts(self):
      sys.path.insert(0, HIER)
      import test_einfach093 as E93
      k = E93.neues_konto()
      srv = E93.server(k)
      try:
         anna, bert = E93.anmelden(srv, "anna"), E93.anmelden(srv, "bert")
         html = E93.hole(srv, "/akku?nr=1", schl=None)[1]
         self.assertIn('if (EINFACH && location.pathname !== "/einfach") { location.replace("/einfach");', html)
         self.assertNotIn("hv_geraet", E93.hole(srv, "/einfach", schl=None)[1])
         for pfad, daten in (("/api/v1/hand/geraete", None), ("/api/v1/hand/offen?akku=1", None),
                             ("/api/v1/hand/ri?akku=1", None), ("/api/v1/hand/eigene", None),
                             ("/api/v1/hand/vorgang", dict(akku="1", nur_pruefen=True)),
                             ("/api/v1/hand/ri", dict(akku="1", mohm=20, nur_pruefen=True))):
            c, d = E93.hole(srv, pfad, daten, schl=anna)
            self.assertEqual((c, d.get("code")), (403, "einfach"), pfad)
         self.assertEqual(E93.hole(srv, "/api/v1/hand/geraete", schl=bert)[0], 200)   # andere Rollen / other roles
      finally:
         srv.stoppen()


# ---------------------------------------------------------------------------------------------- Texte / texts
class Texte(unittest.TestCase):
   def test_de_en_vollstaendig(self):
      self.assertEqual(TX.pruefen(), [])
      for s in ("pc_schnittstelle", "anbindung", "temperaturfuehler", "verpolschutz_ri"):
         self.assertNotEqual(TX.t("merkmal." + s, "de"), TX.t("merkmal." + s, "en"))
      for w in ("keine", "nur_lesen", "steuern", "vorhanden", "fehlt"):
         self.assertTrue(TX.hat("merkmal_wert." + w), w)

   def test_dialoge_bauen(self):
      from PySide6 import QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import akkudb as A, handeingabe_dialog as HDLG
      alt = A.DBPFAD
      A.DBPFAD = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "dialog094.sqlite")
      _leeren(A)
      try:
         TD.alle(True)
         d = HDLG.VorgangDialog(None, "", treiber="powerex-mh-c9000", programm="Break-In")
         self.assertEqual(d.programm.currentData(), "formieren")
         self.assertTrue(d.aus_voll.isChecked())                 # lädt vorher selbst voll / charges first
         d.programm.setCurrentIndex(d.programm.findData("laden"))
         self.assertFalse(d.aus_voll.isEnabled())
         r = HDLG.RiDialog(None, "", treiber="alc8500-2")
         self.assertTrue(r.deutlich)
         self.assertIn("Verpolungsschutz", r.warnung.text())
         r.geraet.setCurrentIndex(r.geraet.findData("liitokala-lii500"))
         self.assertTrue(r.deutlich)                             # Ri-Buchsen nicht belegt / sockets not documented
         from pyalc7t import handeingabe as H
         _eigene_leeren()
         H.eigenes_setzen("xtar-vc8"); H.eigenes_setzen("alc9000")
         l = HDLG.HandLotseDialog(None, "", "voll")
         self.assertEqual({l.geraet.itemData(i) for i in range(l.geraet.count())}, {"xtar-vc8", "alc9000"})
         self.assertTrue(all(not M.angebunden(l.geraet.itemData(i)) for i in range(l.geraet.count())))
      finally:
         A.DBPFAD = alt
         _leeren(A)


_PRUEFSUMMEN = {
   "alc3000": "505b49119b79d22899cc6367f2381904efb2a7f1f9c2f2719cf4ffb2870c4d69",   # 0.9.4: schreibbar_wenn_roh (LowBat) / LowBat lock
   "alc5000": "467df1b9a6c796bb4bbb2865aaa0dc2fbd121b909d846a967c78d9612feedfab",   # 0.9.4: schreibbar_wenn_roh (LowBat) / LowBat lock
   "alc7000": "bb5761a9739034eb7bb9b73594f7c55f60b23b1a6c3d75ba2cf41dba525dcfd5",
   "alc8000": "ded0be80da4f624ad47d5d69be4e468b8caf35dda687244a51cf0ebbcd623418",
   "alc8500": "94ec092e8c3d99723b0ad93ceb8034cc6b79a869d74e1a43c9081471beffa8cf",
   "alc8500-2": "f224143d377c9a9bd3749cc2d1906321160c3e17e20f76e201035057f8e1c430",
   "alm-basis": "7f92b8e53a1079ce81371476464142feb550c13e8649b94a807849b323efeca5",
   "alm7004": "a2eed5ce43fd2791a0e2666fc63b19654e515ee9b2bdaa7aeb82c93b0b76b1c0",
   "alm7006": "89913429f5d7c49ff7c6cc167fbee89e4e5ef96b7da8a002168d5c045146a403",
   "alm7010": "298e0065539265c10cda45a770a4d50f1a87066490ade2e09444db06480a93de",
   "alm9010": "6a5f80fa75562caec2109fcb6563f6f7bcd3187679c32f5721c9d6bb59720914",
   "robbe-alc8500-2": "c198bf3b44dec5950ddde429646f89fa35a7a62aa9db5dda2ca73503c4020664",
   "skyrc-mc3000": "a94cdd2ab5c39936bef62fc55dfb6e4a745d858a02133721e53b59e3b5c6496c",
   "voltcraft-alc8500": "6794cbfba0c98dbc8cda9ea42cad4007e90649bdc3e628cfab2cf5ac4b8f553e",
}
