# -*- coding: utf-8 -*-
# Mac-App 0.4.1: Etiketten je Bauform, DataMatrix, Kalibrierung ohne Qt, ALM-Mindestintervall.
# Nur Emulatoren, nie eine echte Schnittstelle; HOME im Scratch-Ordner.
# labels per cell size, DataMatrix, calibration without Qt, ALM minimum interval. Emulators only.
import base64, os, re, shutil, subprocess, sys, tempfile, textwrap, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import datamatrix_mini as DM, etiketten_bauform as EB
from pyalc7t.alccore import AKKU_TYP_NICD_NIMH
AKKU_NIMH = lambda: AKKU_TYP_NICD_NIMH

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HIER), "src")
SWIFT = os.path.join(HIER, "qr_dekodieren.swift")
DATEN = dict(name="eneloop pro Fernbedienung", cnenn=2.5, gemessen=2.31, gemessen_am="12/26", kaufdatum="03/2024",
             typ="NiMH LSD")
ALLE = [k for k, _ in EB.FELDER]


def _lesen(pfad, art):
   """Codes im Bild mit macOS Vision lesen. / read codes with macOS Vision."""
   r = subprocess.run(["swift", SWIFT, pfad, art], capture_output=True, text=True, timeout=180)
   return [base64.b64decode(x).decode("utf-8") for x in re.findall(r"QR:([A-Za-z0-9+/=]+)", r.stdout)]


def _matrix_png(m, pfad, px=8):
   from PySide6.QtGui import QImage, QColor
   n = len(m) + 4
   b = QImage(n * px, n * px, QImage.Format_RGB32); b.fill(QColor("white"))
   for z, zeile in enumerate(m):
      for s, v in enumerate(zeile):
         if v:
            for dy in range(px):
               for dx in range(px):
                  b.setPixel((s + 2) * px + dx, (z + 2) * px + dy, 0xff000000)
   b.save(pfad)


class DataMatrix(unittest.TestCase):
   def test_groessen_und_kodierung(self):
      self.assertEqual(DM.ascii_kodieren("12"), [142])
      self.assertEqual(DM.ascii_kodieren("A"), [66])
      self.assertEqual(len(DM.matrix("12")), 10)
      self.assertEqual(len(DM.matrix("akkuwerkzeug://akku/123")), 20)
      self.assertEqual(len(DM.matrix("x" * 60)), 32)      # vier Regionen / four regions
      with self.assertRaises(ValueError):
         DM.matrix("x" * 400)

   def test_muster(self):
      m = DM.matrix("E-0815")
      n = len(m)
      self.assertTrue(all(m[z][0] for z in range(n)))          # L links / L left
      self.assertTrue(all(m[n - 1]))                           # L unten / L bottom
      self.assertEqual([m[0][s] for s in range(n)], [s % 2 == 0 for s in range(n)])

   @unittest.skipUnless(shutil.which("swift"), "swift fehlt / swift missing")
   def test_rundlauf_vision(self):
      d = tempfile.mkdtemp()
      for i, t in enumerate(["12", "akkuwerkzeug://akku/123", "E-0815", "0123456789" * 12, "Größe"]):
         p = os.path.join(d, "%d.png" % i)
         _matrix_png(DM.matrix(t), p)
         self.assertEqual(_lesen(p, "datamatrix"), [t], t)


class Bauform(unittest.TestCase):
   def test_masse(self):
      self.assertAlmostEqual(EB.umfang("AA"), 45.55, 1)
      self.assertEqual(EB.wickel_hoehe("AA"), 45.5)
      self.assertEqual(EB.umfang("9V"), 88.0)
      self.assertEqual(EB.ideal("AAA", "wickel"), (33.0, 39.5))
      self.assertEqual(EB.ideal("AA", "fahne", dict(fahne_b=20, fahne_h=12)), (85.6, 12.0))
      self.assertEqual(EB.arten("Pack"), ("flach", "fahne"))

   def test_medien(self):
      b, h, hin, art = EB.groesse(dict(bauform="AA", art="wickel", medium="ptouch12"))
      self.assertEqual((b, h, art), (45.6, 9.0, "endlos"))
      self.assertTrue(any("Band" in x for x in hin))
      b, h, hin, art = EB.groesse(dict(bauform="AA", art="wickel", medium="dymo11353"))
      self.assertEqual((b, h), (9.5, 20.5)); self.assertTrue(any("nicht ganz herum" in x for x in hin))
      b, h, _, art = EB.groesse(dict(bauform="AA", art="wickel", medium="bogen:L4731"))
      self.assertEqual((b, h, art), (25.4, 10.0, "bogen"))
      b, h, _, _ = EB.groesse(dict(bauform="AA", art="wickel", medium="frei", frei_b=30, frei_h=15))
      self.assertEqual((b, h), (30.0, 15.0))

   def test_code_wahl(self):
      # Mac-App 0.6.0: ab Werk überall DataMatrix mit „AW:<Nummer>“, große Etiketten nur größer
      # from 0.6.0 always DataMatrix with "AW:<number>", large labels just bigger
      L = EB.anordnen("123", dict(bauform="AAA", art="wickel", medium="ql62", felder=ALLE), DATEN)
      self.assertEqual((L["code"]["typ"], L["code"]["text"]), ("dm", "AW:123"))
      self.assertGreaterEqual(L["code"]["modul"], EB.MIN_MODUL_MM - 0.01)
      L2 = EB.anordnen("123", dict(bauform="D", art="wickel", medium="ql62", felder=ALLE), DATEN)
      self.assertEqual((L2["code"]["typ"], L2["code"]["text"]), ("dm", "AW:123"))
      self.assertGreater(L2["code"]["modul"], L["code"]["modul"])
      # Module auf ganze Druckpunkte (300 dpi) / modules on whole printer dots
      pkt = 25.4 / 300
      self.assertAlmostEqual(L2["code"]["modul"] / pkt, round(L2["code"]["modul"] / pkt), places=6)
      self.assertEqual(EB.code_waehlen("1", 10, "qr")["typ"], "qr")
      self.assertIsNone(EB.code_waehlen("1", 10, "kein"))
      self.assertEqual(EB.code_waehlen("1", 10, "dm", "lang")["text"], "akkuwerkzeug://akku/1")

   def test_felder_fallen_weg(self):
      L = EB.anordnen("123", dict(bauform="AAA", art="wickel", medium="ptouch9", felder=ALLE), DATEN)
      self.assertTrue(L["weg"])
      # 0.6.0: Weglassen nach Priorität – Datum zuerst, Nummer nie / drop by priority – date first, never the number
      self.assertIn("kaufdatum", L["weg"]); self.assertNotIn("nummer", L["weg"])
      self.assertTrue(any(i["art"] == "text" and i["feld"] == "nummer" for i in L["items"]))
      L = EB.anordnen("123", dict(bauform="AA", art="wickel", medium="ql62", felder=ALLE), DATEN)
      self.assertEqual(L["weg"], [])
      self.assertTrue(all(i["rot"] == 90 for i in L["items"] if i["art"] == "text"))   # entlang der Achse

   def test_alles_im_etikett(self):
      for bf in EB.BAUFORMEN:
         for art in EB.arten(bf):
            for med in EB.MEDIEN:
               L = EB.anordnen("E-001", dict(bauform=bf, art=art, medium=med, felder=ALLE), DATEN)
               for i in L["items"]:
                  if i["art"] == "code":
                     box = (i["x"], i["y"], i["s"], i["s"])
                  elif i["art"] == "text":
                     box = (i["x"], i["y"], i["b"], i["h"]) if i["rot"] == 0 else (i["x"], i["y"] - i["b"], i["h"], i["b"])
                  else:
                     continue
                  self.assertGreaterEqual(box[0], -0.01, (bf, art, med, i["art"]))
                  self.assertGreaterEqual(box[1], -0.01, (bf, art, med, i["art"]))
                  self.assertLessEqual(box[0] + box[2], L["b"] + 0.01, (bf, art, med, i["art"]))
                  self.assertLessEqual(box[1] + box[3], L["h"] + 0.01, (bf, art, med, i["art"]))

   def test_serie_und_kennung(self):
      self.assertEqual(EB.serie("E-", 9, 3, 3), ["E-009", "E-010", "E-011"])
      from pyalc7t import etiketten
      for n in ("12", "E-0815", "a b"):
         self.assertEqual(EB.kennung(n), etiketten.kennung(n))
         self.assertEqual(etiketten.kennung_parsen(EB.kennung(n)), n)

   def test_pdf_exakte_groesse(self):
      d = tempfile.mkdtemp()
      p = os.path.join(d, "e.pdf")
      _, seiten = EB.pdf(["1", "2"], p, dict(bauform="AA", art="wickel", medium="ptouch12"), kopien=2,
                         daten={"1": DATEN, "2": DATEN})
      self.assertEqual(seiten, 4)
      with open(p, "rb") as f:
         roh = f.read()
      box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", roh)
      self.assertAlmostEqual(float(box.group(1)) * 25.4 / 72, 45.55, 0)
      self.assertAlmostEqual(float(box.group(2)) * 25.4 / 72, 9.0, 0)
      p2 = os.path.join(d, "b.pdf")
      _, seiten = EB.pdf([str(i) for i in range(30)], p2, dict(bauform="AAA", art="wickel", medium="bogen:3666"),
                         start=60, daten={})
      self.assertEqual(seiten, 2)                         # 5 frei auf Bogen 1, 25 auf Bogen 2 / 5 + 25

   @unittest.skipUnless(shutil.which("swift"), "swift fehlt / swift missing")
   def test_gedruckt_lesbar(self):
      d = tempfile.mkdtemp()
      for bf, med, art_code, erwartet in (("AAA", "ql62", "datamatrix", "AW:123"),
                                          ("D", "ql62", "datamatrix", "AW:123"),
                                          ("AA", "ptouch12", "datamatrix", "AW:123")):
         img, _ = EB.bild("123", dict(bauform=bf, art="wickel", medium=med, felder=ALLE), dpi=600, daten=DATEN)
         p = os.path.join(d, "%s.png" % bf)
         img.save(p)
         self.assertIn(erwartet, _lesen(p, art_code), bf)


class Dymo320(unittest.TestCase):
   def test_vorgaben(self):
      self.assertEqual(EB.drucker_vorgabe("dymo320", "AAA"), ("dymo11353", "wickel"))
      self.assertEqual(EB.drucker_vorgabe("dymo320", "AA"), ("dymo11355", "wickel"))
      for bf in ("C", "D", "18650"):
         self.assertEqual(EB.drucker_vorgabe("dymo320", bf)[0], "dymo11352")
      self.assertEqual(EB.drucker_vorgabe("dymo320", "Pack"), ("dymo99010", "flach"))
      self.assertEqual(EB.MEDIEN["dymo99010"]["seite"], (27.9, 89.0))
      # 11353: Inhalt innerhalb ImageableArea 4,08 4,32 69,12 65,28 pt + 0,5 mm, Mitte 36 pt frei
      # content inside the PPD imageable area plus 0.5 mm, centre at 36 pt kept free
      m = EB.MEDIEN["dymo11353"]; pt = 25.4 / 72
      for x, y in m["plaetze"]:
         self.assertGreaterEqual(x, 4.08 * pt + 0.49); self.assertLessEqual(x + m["b"], 69.12 * pt - 0.49)
         self.assertGreaterEqual(y, (72 - 65.28) * pt + 0.49); self.assertLessEqual(y + m["h"], 25.4 - 4.32 * pt - 0.49)
         self.assertTrue(x + m["b"] <= 36 * pt or x >= 36 * pt)
      for bf in EB.BAUFORMEN:
         med, art = EB.drucker_vorgabe("dymo320", bf)
         L = EB.anordnen("E-123", dict(bauform=bf, art=art, medium=med, felder=["nummer", "name"]), DATEN)
         self.assertGreaterEqual(L["code"]["modul"], 3 * 25.4 / 300 - 1e-9, bf)   # 0.6.0: ≥ 3 Punkte bei 300 dpi


   def test_ppd_seiten(self):
      d = tempfile.mkdtemp()
      p = os.path.join(d, "a.pdf")
      _, seiten = EB.pdf(["1", "2", "3"], p, dict(bauform="AAA", art="wickel", medium="dymo11353"), daten={})
      self.assertEqual(seiten, 2)                           # zwei Etiketten je Seite / two labels per page
      with open(p, "rb") as f:
         roh = f.read()
      self.assertEqual(set(re.findall(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", roh)), {(b"72.000000", b"72.000000")})
      _, seiten = EB.pdf(["1"], p, dict(bauform="AAA", art="wickel", medium="dymo11353"), start=1, daten={})
      self.assertEqual(seiten, 1)                           # rechte Hälfte / right half
      for med, ppd in (("dymo11355", (54, 144)), ("dymo11352", (72, 154)), ("dymo99010", (79, 252.2))):
         EB.pdf(["1"], p, dict(bauform="AA", art="wickel", medium=med), daten={})
         with open(p, "rb") as f:
            box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", f.read())
         self.assertAlmostEqual(float(box.group(1)), ppd[0], delta=0.6, msg=med)
         self.assertAlmostEqual(float(box.group(2)), ppd[1], delta=0.6, msg=med)
      self.assertIn("PageSize=w72h72", EB.ppd_hinweis("dymo11353"))


class Erinnerungen(unittest.TestCase):
   def test_endpunkt(self):
      import json, urllib.request, datetime
      from pyalc7t import akkudb, zustand as Z, httpdienst as H
      with akkudb.db() as c:
         c.execute("INSERT OR IGNORE INTO akkus(nummer,bezeichnung) VALUES('55','Lager')")
         c.execute("DELETE FROM lsd_pruefung WHERE nummer='55'")
         c.execute("INSERT INTO lsd_pruefung(nummer,phase,faellig_am,aktiv) VALUES('55','messen','2026-12-01',1)")
      srv = H.Server(Z.Zustand(), dict(port=0, token="t" * 20, steuern=False, webseite=True))
      srv.starten()
      try:
         r = urllib.request.Request("http://127.0.0.1:%d/api/v1/erinnerungen" % srv.port())
         r.add_header("Authorization", "Bearer " + "t" * 20)
         with urllib.request.urlopen(r, timeout=10) as a:
            d = json.loads(a.read())
      finally:
         srv.stoppen()
      e = [x for x in d["eintraege"] if x["id"] == "selbstentladung:55"]
      self.assertEqual(len(e), 1); self.assertEqual(e[0]["zustand"], "faellig")
      self.assertIn("stand", d)


class OhneQt(unittest.TestCase):
   def test_kalibrierung_und_etiketten_ohne_qt(self):
      code = textwrap.dedent('''
         import sys, os
         class Sperre:
            def find_spec(self, name, path=None, target=None):
               if name.split(".")[0] in ("PySide6", "shiboken6"):
                  raise ImportError("Qt gesperrt")
         sys.meta_path.insert(0, Sperre())
         os.environ["AKKUWERKZEUG_OHNE_QT"] = "1"
         sys.path.insert(0, %r)
         from pyalc7t import akkudb, restzeit, etiketten_bauform as EB
         with akkudb.db() as c:
            c.execute("INSERT INTO akkus(nummer,bezeichnung) VALUES('7','Testakku')")
            c.execute("INSERT INTO vorgaenge(nummer,kanal,programm,start,ende,geladen,entladen,ergebnis) "
                      "VALUES('7',1,'Laden','2026-12-20 10:00','2026-12-20 12:30',2.0,0,'Akku voll')")
         k = restzeit.kalibrierung_fuer_akku("7", "Laden")
         assert k["letzter"][0] == "voll", k
         assert EB.akkudaten("7")["name"] == "Testakku"
         from pyalc7t import erinnerungen_api
         assert "eintraege" in erinnerungen_api.erinnerungen()
         assert "PySide6" not in sys.modules
         print("OK")
      ''' % SRC)
      home = tempfile.mkdtemp(dir=os.environ["HOME"])
      r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         env=dict(os.environ, HOME=home))
      self.assertIn("OK", r.stdout, r.stderr[-2000:])


class DienstVorgang(unittest.TestCase):
   def test_vorgang_in_akkudb(self):
      import datetime, types
      from pyalc7t import dienst as D, akkudb
      g = D.Geraetefaden(1, dict(name="x", modell="alc8500-2", port="emulator", akkus=["31"]),
                         dict(intervall_s=1, ordner=tempfile.mkdtemp()), lambda t: None)
      w = types.SimpleNamespace(akku_nr="31", TStart=datetime.datetime(2026, 12, 26, 10, 0), Progr=1, kanalnummer=1,
                                CLad=1.234, CEntl=0.0, umax=5.6, umin=4.1)
      g._vorgang_eintragen(w, types.SimpleNamespace(pfad="/x.amw"), "Akku voll")
      with akkudb.db() as c:
         r = c.execute("SELECT * FROM vorgaenge WHERE nummer='31'").fetchone()
      self.assertEqual((r["ergebnis"], r["geladen"], r["geraet"], r["start"]), ("Akku voll", 1.234, 1, "2026-12-26 10:00"))


class AlmIntervall(unittest.TestCase):
   def test_mindestabstand(self):
      from pyalc7t import treiberdatei as T, treiber_alm as M, emulator as E, sammlungen as S
      b = T.beschreibung("alm7006")
      self.assertEqual(float(b.schnittstelle.get("abfrage_min_s")), 5.0)
      emu = E.aus_beschreibung(b, 3000)
      t = M.AlmTreiber("emulator", "alm7006", seriell=E.FakeSeriell(emu), beschreibung=b)
      S.freigeben(b, "", True)
      t.verbinden()
      zaehl = lambda: sum(1 for x in emu.log if x.startswith("w"))
      vorher = zaehl()
      t.read_Mess(1); t.read_Mess(1); t.read_Mess(1)
      self.assertEqual(zaehl() - vorher, 1)               # nur eine echte Abfrage / only one real query
      t.write_KanAktivieren(1, True)                      # anderer Befehl → wieder frisch / fresh again
      t.read_Mess(1)
      self.assertEqual(zaehl() - vorher, 2)
      t._zuletzt[(1, "w")] = (t._zuletzt[(1, "w")][0] - 6.0, t._zuletzt[(1, "w")][1])
      t.read_Mess(1)
      self.assertEqual(zaehl() - vorher, 3)

   def test_alm7006_zellen(self):
      from pyalc7t import treiberdatei as T
      b = T.beschreibung("alm7006")
      self.assertEqual(b.typ_nach_code(78)["zellen_max"], 12)
      self.assertEqual(T.beschreibung("alm7004").typ_nach_code(78)["zellen_max"], 12)

   def test_logview_nachtraege(self):
      from pyalc7t import treiberdatei as T, treiber_alm as M, emulator as E, sammlungen as S
      # 9010: kein Li-Ion, Entladeleistung höchstens 150 W / no Li-Ion, discharge at most 150 W
      b = T.beschreibung("alm9010")
      self.assertEqual(sorted(t["zeichen"] for t in b.akkutypen), ["B", "N"])
      t = M.AlmTreiber("emulator", "alm9010", seriell=E.FakeSeriell(E.aus_beschreibung(b, 3000)), beschreibung=b)
      k = type("K", (), dict(AKTyp=AKKU_NIMH(), AnzZellen=20, UMess=26.0, CNenn=20.0, ILad=1.0, IEntl=10.0,
                             kanalnummer=1, UNenn=24.0))()
      self.assertIn("Entladeleistung", t.start_pruefen(k))
      k.IEntl = 5.0
      self.assertNotIn("Entladeleistung", t.start_pruefen(k))
      # 7010: erst „k“, dann „w“; Präfix-Satz wird verworfen / first "k", then "w"; prefixed record rejected
      b = T.beschreibung("alm7010")
      emu = E.aus_beschreibung(b, 3000)
      t = M.AlmTreiber("emulator", "alm7010", seriell=E.FakeSeriell(emu), beschreibung=b)
      S.freigeben(b, "", True)
      t.verbinden()
      n = len(emu.log)
      t.read_Mess(1)
      neu = [x[:1] for x in emu.log[n:]]
      self.assertLess(neu.index("k"), neu.index("w"))
      emu.praefix_ab_mv = 1
      t._zuletzt.clear()
      from pyalc7t.alcrs232 import Rs232Error
      with self.assertRaises(Rs232Error):
         t.read_Mess(1)
      # Pause zwischen Einstellbefehlen / pause between settings commands
      self.assertAlmostEqual(t.PAUSE_SCHREIBEN_S, 0.4)

   def test_robbe_zubehoer(self):
      from pyalc7t import treiberdatei as T
      self.assertIn("84811000", T.beschreibung("robbe-alc8500-2").hinweis)


if __name__ == "__main__":
   unittest.main()
