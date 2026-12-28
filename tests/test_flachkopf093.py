# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Flachkopf-Zellen (ohne Pluspol-Nippel). Anlaß: Abbruch „aktiv, kein Akku“ in Kanal 1 am 27.12.2026
# bei einer Flat-Top-AA-Zelle. Geprüft: Datenbank-Migration ohne Verlust, Merkmal am Akkutyp mit Erben/Überschreiben
# am Akku, Schnellvorlagen „… Flachkopf“ (AA/AAA), API lesen/schreiben nur mit Recht „akkus“, Desktop-Formulare,
# Kontakt-Hinweis bei „kein Akku“ (Logbuch, Mitteilung, Meldungsziele, Zustandsbild für Webseite/App) – und bei
# nicht markierten Akkus alles wie bisher –, „FT“ auf dem Etikett (Desktop und API gleich, abschaltbar), Webseite
# und App-Quelltext. Nur Emulator (Pseudo-Terminal), nie echt drucken, eigenes HOME, offscreen, nur 127.0.0.1.
# 0.9.3: flat-top cells (no positive nub). Checked: lossless migration, attribute on type with inherit/override,
# quick templates, API read/write with right "akkus" only, desktop forms, contact hint on "no battery" (log,
# notification, delivery targets, snapshot for web/app) and unchanged behaviour for unmarked batteries, "FT" on labels
# (desktop and API identical, switchable), web page and app source. Emulator only, never print.
import json, os, re, sqlite3, sys, time, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
sys.path.insert(0, HIER)
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtWidgets                                   # noqa: E402

TOKEN = "testtoken-flachkopf093-xyz"
HINWEIS_DE = "Flachkopf-Zelle – Kontakt prüfen"


def _app():
   return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def _konfig():
   from pyalc7t.alccore import CONFIG_VERSION
   from pyalc7t.alcconfig import ALCCONFIG
   try:
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
   except Exception:
      pass


def typ(name, flachkopf=False, bauform="AA (Mignon)"):
   from pyalc7t import akku_anlegen as AN
   return AN.typ_anlegen(dict(name=name, akkutyp=3, zellen=1, cnenn=2.0, bauform=bauform, flachkopf=flachkopf))["id"]


def akku(nr, vid, **x):
   from pyalc7t import akku_anlegen as AN
   return AN.akku_anlegen(dict(vorlage_id=vid, nummer=nr, **x))


def logbuch(nr):
   from pyalc7t import akkudb
   with akkudb.db() as c:
      return [(r["art"], r["text"]) for r in c.execute("SELECT art, text FROM logbuch WHERE nummer=? ORDER BY id", (nr,))]


class Datenbank(unittest.TestCase):
   def test_migration_ohne_verlust(self):
      """Alte Datenbank ohne Spalten flachkopf: Spalten kommen dazu, alle Zeilen bleiben, Akku erbt (NULL).
      old database without flachkopf columns: columns are added, all rows stay, battery inherits (NULL)."""
      from pyalc7t import akkudb, flachkopf as FK
      alt = akkudb.DBPFAD
      pfad = os.path.join(os.environ["HOME"], "alt093.sqlite")
      c = sqlite3.connect(pfad)
      c.executescript("""CREATE TABLE vorlagen(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, akkutyp INTEGER NOT NULL,
                           zellen INTEGER NOT NULL, cnenn REAL NOT NULL, ilad REAL NOT NULL, ientl REAL NOT NULL,
                           notiz TEXT DEFAULT '');
                         CREATE TABLE akkus(nummer TEXT PRIMARY KEY, bezeichnung TEXT DEFAULT '', vorlage_id INTEGER,
                           herkunft TEXT DEFAULT '', notiz TEXT DEFAULT '');
                         INSERT INTO vorlagen VALUES(1, 'Alt AA', 3, 1, 2.0, 0.2, 0.2, 'n');
                         INSERT INTO akkus VALUES('7', 'Lampe', 1, 'h', 'z');""")
      c.commit(); c.close()
      try:
         akkudb.DBPFAD = pfad
         with akkudb.db() as c2:
            vsp = {r[1] for r in c2.execute("PRAGMA table_info(vorlagen)")}
            asp = {r[1] for r in c2.execute("PRAGMA table_info(akkus)")}
            r = c2.execute("SELECT * FROM akkus WHERE nummer='7'").fetchone()
         self.assertIn("flachkopf", vsp); self.assertIn("flachkopf", asp)
         self.assertEqual((r["bezeichnung"], r["herkunft"], r["notiz"], r["vorlage_id"]), ("Lampe", "h", "z", 1))
         self.assertIsNone(r["flachkopf"])
         a = akkudb.akku("7")
         self.assertEqual(a["vflachkopf"], 0)
         self.assertFalse(FK.von_zeile(a))
      finally:
         akkudb.DBPFAD = alt

   def test_erben_und_ueberschreiben(self):
      """Akku erbt vom Typ; am Akku ja/nein überschreibt; „wie Akkutyp“ setzt zurück; Logbuch nennt die Änderung.
      battery inherits from the type; yes/no on the battery overrides; "like type" resets; log names the change."""
      from pyalc7t import akkudb, flachkopf as FK
      ft = typ("FK Erben AA", True)
      nt = typ("FK Normal AA", False)
      akku("FK1", ft); akku("FK2", nt); akku("FK3", nt, flachkopf="1"); akku("FK4", ft, flachkopf=False)
      self.assertEqual([FK.ist(n, frisch=True) for n in ("FK1", "FK2", "FK3", "FK4")], [True, False, True, False])
      self.assertEqual(FK.api_felder(akkudb.akku("FK1")), dict(flachkopf=True, flachkopf_akku=None, flachkopf_typ=True))
      self.assertEqual(FK.quelle(akkudb.akku("FK3")), "akku")
      FK.akku_setzen("FK3", None, "Test")
      self.assertFalse(FK.ist("FK3", frisch=True))
      self.assertTrue(any("Flachkopf wie Akkutyp" in t for _a, t in logbuch("FK3")), logbuch("FK3"))
      with self.assertRaises(ValueError):
         FK.eingabe("vielleicht")


class Schnellvorlagen(unittest.TestCase):
   def test_varianten_aa_aaa(self):
      """Nur die gängigen Zellen haben eine Variante „… Flachkopf“ (Entscheidung 27.12.2026: je eine AA- und AAA-NiMH,
      dazu Li-Ion 18650, falls vorhanden) mit identischen Werten; sonst keine.
      only the common cells have a "… flat top" variant (decision: one AA and one AAA NiMH, plus Li-ion 18650 if
      present) with identical values; no others."""
      from pyalc7t import schnellvorlagen as SV
      roh = SV.laden()
      fk = [v for v in roh if v.get("flachkopf")]
      grund = [v for v in roh if not v.get("flachkopf")]
      self.assertEqual(sorted(v["id"] for v in fk), sorted(i + "-flachkopf" for i in SV._flachkopf_grund(grund)))
      for i in SV.FLACHKOPF_VORLAGEN:                                # beide Grundvorlagen gibt es / both exist
         self.assertIsNotNone(SV.vorlage(i), i)
      self.assertEqual({(v["form"], v["akkutyp"]) for v in fk if v["form"] != "18650"}, {("aa", "nimh"), ("aaa", "nimh")})
      self.assertLess(len(fk), 14)
      self.assertEqual(SV.pruefen(), [])
      for v in fk:
         self.assertIn(v["form"], ("aa", "aaa", "18650"))
         self.assertTrue(v["id"].endswith("-flachkopf"))
         grund = SV.vorlage(v["id"][:-len("-flachkopf")])
         self.assertEqual({k: w for k, w in v.items() if k not in ("id", "flachkopf")},
                          {k: w for k, w in grund.items() if k != "id"})
         self.assertTrue(SV.name(v, "de").endswith(" Flachkopf"), SV.name(v, "de"))
         self.assertTrue(SV.name(v, "en").endswith(" flat top"), SV.name(v, "en"))
      self.assertFalse(any(v.get("flachkopf") for v in roh if v.get("form") not in ("aa", "aaa", "18650")))
      e = [x for x in SV.liste("de") if x["flachkopf"]][0]
      w = SV.formular(e)
      self.assertTrue(w["flachkopf"])
      self.assertIn("flat top", e["suchtext"])
      self.assertEqual(len(SV.filtern(SV.liste("de"), "aa flachkopf")) > 0, True)

   def test_typ_aus_vorlage(self):
      """Akkutyp aus der Flachkopf-Vorlage trägt das Merkmal. / a type from the flat-top template carries it."""
      from pyalc7t import schnellvorlagen as SV, akku_anlegen as AN, akkudb
      e = [x for x in SV.liste("de") if x["flachkopf"] and not x["gesperrt"]][0]
      t = AN.typ_anlegen(dict(SV.formular(e), name="SV " + e["name"]))
      with akkudb.db() as c:
         self.assertEqual(c.execute("SELECT flachkopf FROM vorlagen WHERE id=?", (t["id"],)).fetchone()[0], 1)
      self.assertTrue(next(x for x in AN.auswahl("de")["typen"] if x["id"] == t["id"])["flachkopf"])


class Api(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      _konfig()
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      cls.cfg = dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False, akkus=True)
      cls.srv = H.Server(z, cls.cfg, None)
      cls.srv.starten()
      cls.vid = typ("API FK AA", True)
      akku("API1", cls.vid)

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()

   def ruf(self, pfad, daten=None):
      r = urllib.request.Request("http://127.0.0.1:%d/api/v1/%s" % (self.srv.port(), pfad),
                                 data=json.dumps(daten).encode() if daten is not None else None)
      r.add_header("Authorization", "Bearer " + TOKEN)
      if daten is not None:
         r.add_header("Content-Type", "application/json")
      try:
         with urllib.request.urlopen(r, timeout=20) as a:
            return a.status, json.loads(a.read().decode("utf-8"))
      except urllib.error.HTTPError as x:
         return x.code, json.loads(x.read().decode("utf-8", "replace") or "{}")

   def test_lesen(self):
      """Liste und Detail liefern flachkopf, flachkopf_akku, flachkopf_typ. / list and detail deliver the fields."""
      c, d = self.ruf("akkus")
      self.assertEqual(c, 200)
      a = next(x for x in d["akkus"] if x["nummer"] == "API1")
      self.assertTrue(a["flachkopf"]); self.assertIsNone(a["flachkopf_akku"])
      c, d = self.ruf("akkus/API1")
      self.assertEqual((c, d["stamm"]["flachkopf"], d["stamm"]["flachkopf_typ"]), (200, True, True))
      c, d = self.ruf("akkus/auswahl")
      self.assertTrue(next(x for x in d["typen"] if x["id"] == self.vid)["flachkopf"])
      self.assertTrue(any(v["flachkopf"] for v in d["schnellvorlagen"]["vorlagen"]))

   def test_schreiben_mit_recht(self):
      """bearbeiten {flachkopf} setzt/überschreibt; neu {flachkopf}; typ aus Flachkopf-Vorlage ohne Feld → Merkmal.
      editing sets/overrides; new battery; type from a flat-top template without the field → attribute set."""
      c, d = self.ruf("akkus/API1/bearbeiten", {"flachkopf": "0"})
      self.assertEqual(c, 200, d)
      self.assertFalse(self.ruf("akkus/API1")[1]["stamm"]["flachkopf"])
      c, d = self.ruf("akkus/API1/bearbeiten", {"flachkopf": "", "notiz": "x"})
      self.assertEqual(c, 200, d)
      s = self.ruf("akkus/API1")[1]["stamm"]
      self.assertEqual((s["flachkopf"], s["flachkopf_akku"], s["notiz"]), (True, None, "x"))
      self.assertEqual(self.ruf("akkus/API1/bearbeiten", {"flachkopf": "quatsch"})[0], 400)
      c, d = self.ruf("akkus/neu", {"vorlage_id": self.vid, "nummer": "API2", "flachkopf": "0"})
      self.assertEqual((c, d.get("flachkopf")), (200, False), d)
      from pyalc7t import schnellvorlagen as SV
      e = [x for x in SV.liste("de") if x["flachkopf"] and not x["gesperrt"]][0]
      c, d = self.ruf("akkus/typ", {"name": "API SV FK", "akkutyp": e["akkutyp"], "zellen": 1, "cnenn": e["cnenn"],
                                    "schnellvorlage": e["id"]})
      self.assertEqual(c, 200, d)
      from pyalc7t import akkudb
      with akkudb.db() as c2:
         self.assertEqual(c2.execute("SELECT flachkopf FROM vorlagen WHERE id=?", (d["typ"]["id"],)).fetchone()[0], 1)

   def test_ohne_recht(self):
      """Ohne Recht „akkus“ kein Schreiben (403), Lesen geht. / without the right no writing (403), reading works."""
      self.srv.cfg["akkus"] = False
      try:
         self.assertEqual(self.ruf("akkus/API1/bearbeiten", {"flachkopf": "1"})[0], 403)
         self.assertEqual(self.ruf("akkus/API1")[0], 200)
      finally:
         self.srv.cfg["akkus"] = True


class Desktop(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      cls.app = _app()
      _konfig()
      for n in ("critical", "warning", "information"):
         setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))

   def test_typ_formular(self):
      """Akkutyp-Fenster: Häkchen speichert, Schnellvorlage „… Flachkopf“ setzt es. / type window checkbox."""
      from pyalc7t import akkudb, schnellvorlagen as SV, schnellvorlagen_dialog as SVD
      d = akkudb.VorlagenDialog(None, neu=True)
      e = [x for x in SV.liste("de") if x["flachkopf"] and not x["gesperrt"]][0]
      SVD.in_formular(d, e)
      self.assertTrue(d.flachkopf.isChecked())
      d.name.setText("Desk FK"); d.speichern()
      with akkudb.db() as c:
         self.assertEqual(c.execute("SELECT flachkopf FROM vorlagen WHERE name='Desk FK'").fetchone()[0], 1)
      d.neu(); self.assertFalse(d.flachkopf.isChecked())
      d.close()

   def test_akku_formular(self):
      """Akku-Fenster: „wie Akkutyp (ja)“ beschriftet, „nein“ speichert 0 mit Logbuch; Kurzinfo nennt das Merkmal.
      battery window: "like type (yes)" label, "no" stores 0 with log entry; short info names the attribute."""
      from pyalc7t import akkudb, flachkopf as FK
      vid = typ("Desk FK2", True)
      akku("D1", vid)
      self.assertIn("Flachkopf", akkudb.akku_kurzinfo("D1")[1])
      d = akkudb.AkkuBearbeiten(None, "D1")
      self.assertEqual(d.flachkopf.currentData(), None)
      self.assertIn("ja", d.flachkopf.itemText(0))
      d.flachkopf.setCurrentIndex(d.flachkopf.findData(0))
      d.speichern()
      self.assertEqual(akkudb.akku("D1")["flachkopf"], 0)
      self.assertFalse(FK.ist("D1", frisch=True))
      self.assertTrue(any("abgeschaltet" in t for _a, t in logbuch("D1")))

   def test_akkuliste_marke(self):
      """Akkuliste: „· FT“ hinter dem Akkutyp nur bei Flachkopf. / battery list: "· FT" after the type only for flat top."""
      from pyalc7t import akkudb
      vid = typ("Liste FK", True)
      akku("L1", vid)
      d = akkudb.AkkusDialog(None)
      d.suche.setText("L1"); d.laden()
      texte = [d.tab.item(r, 3).text() for r in range(d.tab.rowCount()) if d.tab.item(r, 0).text() == "L1"]
      self.assertTrue(texte and texte[0].endswith("· FT"), texte)
      d.close()

   def test_kachel_hinweis(self):
      """Kachel: Hinweis nur bei Flachkopf und „kein Akku“. / tile: hint only for flat top and "no battery"."""
      import types
      from pyalc7t import kachel, flachkopf as FK
      from pyalc7t.alccore import AKSTAT_KEIN_AKKU, AKSTAT_AKKU_ANG
      vid = typ("Kachel FK", True); akku("K1", vid)
      nvid = typ("Kachel N", False); akku("K2", nvid)
      FK.vergessen()
      k = types.SimpleNamespace(akku_nr="K1", akku_anzeige="K1", flachkopf_hinweis="")
      f = kachel.Kachel._flachkopf_hinweis
      self.assertIn(HINWEIS_DE, f(k, True, True, AKSTAT_KEIN_AKKU, ""))
      self.assertEqual(f(k, True, True, AKSTAT_AKKU_ANG, ""), "")
      self.assertIn(HINWEIS_DE, f(k, True, False, AKSTAT_KEIN_AKKU, "Gerät hat beendet"))
      k.akku_nr = k.akku_anzeige = "K2"
      self.assertEqual(f(k, True, True, AKSTAT_KEIN_AKKU, ""), "")


class Etikett(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      cls.app = _app()
      _konfig()
      from test_etiketten070 import akku_anlegen
      akku_anlegen("E1", "AA", 2.0); akku_anlegen("E2", "AA", 2.0)
      from pyalc7t import flachkopf as FK
      FK.akku_setzen("E1", 1)

   def texte(self, nr, cfg):
      from pyalc7t import etiketten_bauform as EB
      return [it["text"] for it in EB.anordnen(nr, dict(EB.STANDARD, **cfg))["items"] if it["art"] == "text"]

   def test_ft_nur_bei_flachkopf(self):
      """„FT“ steht vorn an der Kapazitätszeile (Entscheidung 27.12.2026, keine eigene Zeile), nur bei Flachkopf,
      abschaltbar; ab Werk an. / "FT" in front of the capacity line (no own line), flat top only, switchable."""
      from pyalc7t import etiketten_bauform as EB
      self.assertTrue(EB.STANDARD["ft"])
      cfg = dict(medium="dymo11355", bauform="AA", art="wickel")
      t1 = self.texte("E1", cfg)
      t2 = self.texte("E2", cfg)
      self.assertNotIn("FT", t1)                                     # keine eigene Zeile / no own line
      self.assertEqual(len(t1), len(t2))                             # gleich viele Zeilen / same line count
      kap = [x for x in t1 if x.startswith("FT ")]
      self.assertEqual(len(kap), 1, t1)
      self.assertIn(kap[0][3:], t2)                                  # sonst gleiche Kapazitätszeile / same capacity
      self.assertFalse(any("FT" in x for x in t2))
      self.assertFalse(any("FT" in x for x in self.texte("E1", dict(cfg, ft=False))))
      # 11353 (9,5 × 20,5 mm): FT verdrängt den Namen nicht mehr / FT no longer pushes the name off
      k1 = self.texte("E1", dict(medium="dymo11353", bauform="AA", art="wickel"))
      k2 = self.texte("E2", dict(medium="dymo11353", bauform="AA", art="wickel"))
      self.assertTrue(any(x.startswith("FT ") for x in k1), k1)
      self.assertEqual(len(k1), len(k2))
      # ohne Kapazitätszeile bleibt FT als eigene kurze Zeile (Merkmal geht nicht verloren)
      # without a capacity line FT stays a short line of its own (the mark is not lost)
      ohne = self.texte("E1", dict(cfg, felder=["nummer", "name"]))
      self.assertEqual(ohne[:2], ["E1", "FT"])

   def test_desktop_und_api_gleich(self):
      """Desktop-Dialog und API: gleiche Einstellung „ft“ und bytegleiches PDF (mit FT); abgeschaltet ebenso.
      desktop dialog and API: same "ft" setting and byte-identical PDF (with FT); likewise when off."""
      from test_etiketten092 import ohne_datum
      from pyalc7t import drucken, etiketten_bauform_dialog as D, etiketten_pdf as P
      info = dict(name="DYMO_LabelWriter_320", dymo=True, profil="dymo320")
      d = D.BauformDialog(None, ["E1", "E2"])
      pdfs = {}
      for an in (True, False):
         d.ft.setChecked(an); d._merken()
         d.medium.setCurrentIndex(d.medium.findData("dymo11353"))
         d.bauform.setCurrentIndex(d.bauform.findData("AA"))
         self.assertEqual(d.cfg()["ft"], an)
         cfg = drucken.vorlage_fuer("E1", info, "dymo11353")
         self.assertEqual(cfg["ft"], an)
         desk = ohne_datum(P.pdf_bytes(["E1", "E2"], d.cfg(), 0, 1, False)[0])
         api = ohne_datum(P.pdf_bytes(["E1", "E2"], dict(cfg, art=d.cfg()["art"]), 0, 1, False)[0])
         self.assertEqual(desk, api, an)
         pdfs[an] = desk
      self.assertNotEqual(pdfs[True], pdfs[False])          # mit FT anders als ohne / with FT differs from without
      d.ft.setChecked(True); d._merken()
      d.close()

   def test_zpl(self):
      """ZPL-Weg (Zebra) bekommt „FT“ ebenso vorn an der Kapazitätszeile. / the ZPL path likewise."""
      from pyalc7t import etiketten_bauform as EB, etiketten_zpl as Z
      cfg = dict(EB.STANDARD, medium="zebra51x25", bauform="AA", art="wickel", drucker="zebra203")
      roh = Z.zpl(["E1", "E2"], cfg) if hasattr(Z, "zpl") else None
      if roh is None:
         self.skipTest("etiketten_zpl.zpl fehlt")
      roh = roh.decode("latin-1") if isinstance(roh, bytes) else roh
      self.assertEqual(roh.count("^FDFT "), 1, roh)
      self.assertEqual(roh.count("^FDFT^FS"), 0, roh)


class Oberflaechen(unittest.TestCase):
   def test_webseite_und_app(self):
      """Webseite: Formularfelder und Anzeige; App: Felder lesen/schreiben und Hinweis in der Kanalkarte.
      web page: form fields and display; app: read/write fields and hint on the channel card."""
      from pyalc7t import webseiten as W
      self.assertIn('id="t_flachkopf"', W.AKKU_NEU); self.assertIn('id="a_flachkopf"', W.AKKU_NEU)
      self.assertIn("flachkopf: document.getElementById(\"a_flachkopf\").value", W.AKKU_NEU)
      self.assertIn('id="e_flachkopf"', W.AKKU); self.assertIn("flachkopf.marke", W.AKKUS)
      self.assertIn("k.flachkopf_hinweis", W.KIOSK)
      src = os.path.join(WURZEL, "android", "src", "de", "herbers", "akkuwerkzeug")
      with open(os.path.join(src, "MainActivity.java"), encoding="utf-8") as f:
         main = f.read()
      with open(os.path.join(src, "AkkuActivity.java"), encoding="utf-8") as f:
         det = f.read()
      self.assertIn('"flachkopf_hinweis"', main); self.assertIn('d.put("flachkopf", flachkopf.isChecked())', main)
      self.assertIn('"flachkopf", new String[] {"", "1", "0"}', det)
      with open(os.path.join(WURZEL, "android", "assets", "texte.json"), encoding="utf-8") as f:
         t = json.load(f)
      self.assertIn("Flachkopf", json.dumps(t, ensure_ascii=False))


# --------------------------------------------------------------------------- Gerät (Emulator) / device (emulator)
class Geraet(unittest.TestCase):
   """„aktiv, kein Akku“ nach dem Start im Emulator: Flachkopf → Hinweis überall; normal → wie bisher.
   "active, no battery" after start in the emulator: flat top → hint everywhere; normal → as before."""
   ALC = None; EMU = None

   @classmethod
   def setUpClass(cls):
      from pyalc7t import emulator as E, plattform, alckanal, meldungen as MZ
      from pyalc7t.alccore import CONFIG_VERSION, VERSION, STAT_ENABLED, PROG_UNKNOWN
      cls.mitteilungen, cls.meldungen, cls.fragen = [], [], []
      plattform.mitteilung = lambda titel, text, art="info": cls.mitteilungen.append((titel, text, art))
      cls._melden_alt = MZ.melden
      MZ.melden = lambda art, text, **k: cls.meldungen.append((art, text, k))
      alckanal.PROGR_NACHLESEN_S = 0.5
      cls.EMU = E.Alc7000Emulator(zeitraffer=1)
      port, _ = E.pty_starten(cls.EMU, verzoegerung=0.002)
      assert port.startswith("/dev/ttys"), port                   # nur Pseudo-Terminals / pseudo terminals only
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.open("pyalc7t", CONFIG_VERSION, "")
      w = os.path.join(os.environ["HOME"], "work"); os.makedirs(w, exist_ok=True)
      ALCCONFIG.put("pyalc7t", "workdir", w); ALCCONFIG.put("pyalc7t", "position", [60, 60])
      ALCCONFIG.put("pyalc7t", "version", VERSION); ALCCONFIG.put("pyalc7t", "delay", 0)
      ALCCONFIG.put("pyalc7t", "geraete", [dict(modell="alc7000", port=port, name="A7")])
      ALCCONFIG.save()
      _app()
      for n in ("critical", "warning", "information"):
         setattr(QtWidgets.QMessageBox, n, staticmethod(lambda *a, **k: None))
      QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes)
      alckanal.cls_kanal._akku_fragen = lambda self, text: cls.fragen.append((self.kanalnummer, text))
      alckanal.cls_kanal._uebernahme_fragen = lambda self, nr, seit, text: cls.fragen.append((self.kanalnummer, text))
      alckanal.cls_kanal._abweichung_melden = lambda self, liste: None
      alckanal.cls_AlcMessageBox.exec = lambda self: cls.fragen.append(("box", self.detailedText())) or 0
      from pyalc7t.pyalc7tmain import cls_alc7t

      class A:
         instance = ""
      cls.ALC = cls_alc7t(A())
      assert warte(lambda: all(cls.ALC.kanaele.get(s) is not None and cls.ALC.kanaele[s].status == STAT_ENABLED
                               and cls.ALC.kanaele[s].Progr != PROG_UNKNOWN for s in (1, 2, 3, 4)), 40)
      from pyalc7t import sammlungen as SA
      co = cls.ALC.kanaele[1].alc7t.commobject
      SA.erststart_merken(co.b, getattr(co, "seriennummer", "") or "")
      typ_fk = typ("Gerät FK AA", True); typ_n = typ("Gerät N AA", False)
      akku("G58", typ_fk); akku("G59", typ_n)

   @classmethod
   def tearDownClass(cls):
      from pyalc7t import meldungen as MZ
      MZ.melden = cls._melden_alt
      if cls.ALC is not None and hasattr(cls.ALC, "do_Exit"):
         cls.ALC.do_Exit()
      ende = time.monotonic() + 1.0
      while time.monotonic() < ende:
         QtWidgets.QApplication.processEvents(); time.sleep(0.02)

   def starten(self, kanal, nr):
      from pyalc7t.alccore import PROG_ENTLADEN_LADEN
      k = self.ALC.kanaele[kanal]
      k.akku_nr = nr; k.akku_anzeige = nr
      self.EMU.abbruch_kein_akku(kanal, beim_start=True)
      ok = []
      k.do_config_program(PROG_ENTLADEN_LADEN, lambda x: ok.append(x))
      self.assertTrue(warte(lambda: ok and not k.busy, 20))
      ok.clear()
      k.do_start(lambda x: ok.append(x), soll_progr=PROG_ENTLADEN_LADEN)
      self.assertTrue(warte(lambda: ok and not k.busy, 25))
      self.assertTrue(ok[0], self.fragen)
      self.assertTrue(warte(lambda: any(a == "warnung" and "kein Akku" in t for a, t in logbuch(nr)), 15), logbuch(nr))
      return k

   def test_1_flachkopf_hinweis(self):
      """Flachkopf-Akku: Logbuch, Mitteilung, Meldung „fehler“ (DE+EN) und Zustandsbild tragen den Hinweis.
      flat-top battery: log, notification, "fehler" delivery (DE+EN) and snapshot carry the hint."""
      from pyalc7t import zustand as Z
      k = self.starten(1, "G58")
      warn = [t for a, t in logbuch("G58") if a == "warnung"]
      self.assertTrue(any(HINWEIS_DE in t and "nicht auflöten" in t for t in warn), warn)
      self.assertTrue(any(HINWEIS_DE in m[1] for m in self.mitteilungen), self.mitteilungen)
      mel = [m for m in self.meldungen if m[2].get("akku") == "G58"]
      self.assertTrue(mel and mel[0][0] == "fehler" and HINWEIS_DE in mel[0][1], self.meldungen)
      self.assertIn("Flat-top cell", mel[0][2].get("text_en", ""))
      self.assertEqual(mel[0][2].get("kanal"), 1)
      self.assertTrue(k.flachkopf_hinweis)
      kan = Z.aus_app(self.ALC, mit_kurven=False)[0][0]["kanaele"]
      self.assertIn(HINWEIS_DE, next(x for x in kan if x["nr"] == 1).get("flachkopf_hinweis", ""))

   def test_2_normal_wie_bisher(self):
      """Normaler Akku: kein Hinweis, keine zusätzliche Meldung, kein Feld im Zustandsbild.
      normal battery: no hint, no extra delivery, no field in the snapshot."""
      from pyalc7t import zustand as Z
      vorher = len(self.meldungen)
      k = self.starten(2, "G59")
      self.assertFalse(any(HINWEIS_DE in t for _a, t in logbuch("G59")))
      self.assertFalse(any("G59" in m[1] and HINWEIS_DE in m[1] for m in self.mitteilungen))
      self.assertEqual(len([m for m in self.meldungen[vorher:] if m[2].get("akku") == "G59"]), 0)
      self.assertEqual(k.flachkopf_hinweis, "")
      kan = Z.aus_app(self.ALC, mit_kurven=False)[0][0]["kanaele"]
      self.assertNotIn("flachkopf_hinweis", next(x for x in kan if x["nr"] == 2))


def warte(bed, frist=20.0):
   ende = time.monotonic() + frist
   while time.monotonic() < ende:
      QtWidgets.QApplication.processEvents()
      try:
         if bed():
            return True
      except Exception:
         pass
      time.sleep(0.03)
   return False


if __name__ == "__main__":
   unittest.main()
