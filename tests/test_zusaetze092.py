# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Zusätze vor der Erstveröffentlichung – Akkuvorlagen „schnell anlegen“, geführter Praxistest im
# Treibertest (nur Emulatoren, nie eine echte Schnittstelle), Unterlagen und Artikel je Gerät.
# 0.9.2: additions before the first release – quick battery templates, guided practical test in the driver test
# (emulators only, never a real port), documents and articles per device.
import os, sys, tomllib, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *                      # noqa: E402
from pyalc7t import schnellvorlagen as SV, praxistest as PT, treibertest as TT  # noqa: E402
from test_treibertest import mk                    # noqa: E402


class Schnellvorlagen(unittest.TestCase):
   def test_datei_stimmig(self):
      self.assertEqual(SV.pruefen(), [])
      ids = [v["id"] for v in SV.laden()]
      self.assertEqual(len(ids), len(set(ids)))
      self.assertGreater(len(ids), 100)
      for g in SV.GRUPPEN:                                     # jede Gruppe belegt / every group used
         self.assertTrue([v for v in SV.laden() if v["gruppe"] == g], g)

   def test_9v_varianten_und_hinweis(self):
      l = SV.liste("de", ["alc7000"])
      nimh = [e for e in l if e["gruppe"] == "9v" and e["chemie"] == "NiMH"]
      self.assertEqual({e["zellen"] for e in nimh}, {6, 7, 8})
      self.assertTrue(all(170 <= e["cnenn"] * 1000 <= 300 for e in nimh))
      self.assertTrue(any("sieben Zellen" in h for h in nimh[0]["hinweise"]))
      nicd = [e for e in l if e["gruppe"] == "9v" and e["chemie"] == "NiCd"]
      self.assertEqual({e["zellen"] for e in nicd}, {6, 7})
      self.assertTrue(all(e["ilad"] <= 0.5 * e["cnenn"] + 1e-9 for e in l if not e["gesperrt"]))

   def test_sperren_nach_geraet(self):
      l = {e["id"]: e for e in SV.liste("de", ["alc7000"])}
      li = [e for e in l.values() if e["familie"] == "li"]
      self.assertTrue(li and all(e["gesperrt"] for e in li))
      self.assertTrue(all(not e["gesperrt"] for e in l.values() if e["familie"] == "blei"))   # ALC 7000 kann Blei
      self.assertTrue(all(e["gesperrt"] for e in l.values() if e["familie"] in ("einweg", "ram")))
      m = {e["id"]: e for e in SV.liste("de", ["skyrc-mc3000"])}
      self.assertFalse(m["9v-9v-lipo-2z-500"]["gesperrt"])
      self.assertTrue(m["blei-blei-blei-6z-7000"]["gesperrt"])
      self.assertTrue(m["hinweis-einweg-3lr12"]["gesperrt"])
      with self.assertRaises(ValueError):
         SV.formular(l["9v-9v-lipo-2z-500"])

   def test_knopfzellen_mindeststrom(self):
      e = {x["id"]: x for x in SV.liste("de", ["alc7000"])}["knopf-knopf-nimh-1z-15"]
      self.assertTrue(e["ilad"] <= 0.0015 + 1e-9)
      self.assertTrue(any("zu stark" in h for h in e["hinweise"]))

   def test_suche_und_englisch(self):
      l = SV.liste("en", ["alc7000"])
      self.assertTrue(SV.filtern(l, "9 V block 8.4"))
      self.assertEqual({e["gruppe"] for e in SV.filtern(l, "", gruppe="dect")}, {"dect"})
      self.assertTrue(all(e["familie"] == "blei" for e in SV.filtern(l, "", familie="blei")))
      self.assertTrue(any("cells" in e["name"] for e in l))

   def test_anlegen_mit_festen_stroemen(self):
      from pyalc7t import akku_anlegen as AN, akkudb
      akkudb.db()
      e = {x["id"]: x for x in SV.liste("de", ["alc7000"])}["9v-9v-nimh-7z-200"]
      t = AN.typ_anlegen(SV.formular(e))
      with akkudb.db() as c:
         r = c.execute("SELECT zellen, cnenn, ilad, ientl, profil, bauform FROM vorlagen WHERE id=?", (t["id"],)).fetchone()
      self.assertEqual(tuple(r), (7, 0.2, 0.1, 0.04, "fest", "9V-Block"))
      a = AN.auswahl("de", ["alc7000"])
      self.assertIn("fest", a["profile"])
      self.assertGreater(len(a["schnellvorlagen"]["vorlagen"]), 100)

   def test_desktop_formular(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import akkudb, schnellvorlagen_dialog as SVD
      akkudb.db()
      d = akkudb.VorlagenDialog()
      w = SVD.SchnellvorlagenDialog(d, ["alc7000"])
      w.suche.setText("Knopfzellen-Pack 3,6")
      self.assertTrue(w.sichtbar)
      e = w.sichtbar[0]
      SVD.in_formular(d, e)
      self.assertEqual(d.zellen.value(), 3)
      self.assertEqual(d.profil.currentData(), "fest")
      self.assertAlmostEqual(d.ilad.value(), e["ilad"], places=3)
      w.close(); d.close()


class Praxistest(unittest.TestCase):
   def lauf_alle(self, emu, t, key, sn="", abziehen=True):
      uhr = [0.0]
      erg = []
      for s in PT.schritte(t, sn, abziehen, "de"):
         l = PT.Lauf(s, 1, AKKU_TYP_NIMH, 4, 2.0, "de", uhr=lambda: uhr[0], warten_s=4, laufzeit_s=1, frist_s=8)
         if s["art"] == "vorbereiten":
            self.assertTrue(l.anweisung())
            l.erledigt()
         n = 0
         while not l.tick(t):
            uhr[0] += 1; n += 1
            if l.phase == "warten_aus" and s["art"] == "geraet_stopp":
               if key == "alc7000":
                  emu.kan[0]["a"] = 0                         # Abbruch am Gerät / stop at the device
               else:
                  emu.kan[min(emu.kan)]["stufe"] = 0
            if l.phase == "warten_abzug" and key == "alc7000":
               emu.kan[0]["akku"].vorhanden = False           # Akku abziehen / remove the battery
            self.assertLess(n, 40, s["id"])
         erg.append(l)
      return erg

   def test_alle_schritte_im_emulator(self):
      for key in ("alc7000", "alc8500-2"):
         emu, t = mk(key)
         erg = self.lauf_alle(emu, t, key, getattr(t, "seriennummer", ""))
         d = {l.s["id"]: l for l in erg}
         for p in ("programm.0", "programm.1", "programm.2", "programm.3", "programm.5"):
            self.assertEqual(d[p].ergebnis, "ok", (key, p, d[p].zeilen))
         self.assertEqual(d["geraet_stopp"].ergebnis, "ok", (key, d["geraet_stopp"].zeilen))
         self.assertEqual(d["abziehen"].ergebnis, "beobachtet")
         self.assertNotEqual(t.read_KanStatus(1), KSTAT_AKTIV)         # am Ende steht der Kanal / channel stopped

   def test_abziehen_erkannt(self):
      emu, t = mk("alc7000")
      erg = self.lauf_alle(emu, t, "alc7000")
      z = " ".join(erg[-1].zeilen)
      self.assertIn("kein Akku", z)

   def test_gesperrt_nur_beobachten(self):
      emu, t = mk("alm7004", freigeben=False)
      s = PT.schritte(t, "", True, "de")
      self.assertEqual({x["art"] for x in s}, {"vorbereiten", "beobachten"})
      vorher = len(emu.log)
      uhr = [0.0]
      l = PT.Lauf(s[1], 1, AKKU_TYP_NIMH, 4, 2.0, "de", uhr=lambda: uhr[0], frist_s=3)
      while not l.tick(t):
         uhr[0] += 1
      self.assertEqual(l.ergebnis, "fehler")                      # niemand hat am Gerät gestartet / nobody started
      neu = emu.log[vorher:]
      self.assertFalse(any(str(x).startswith(("S", "F", "P", "I", "T", "A")) for x in neu), neu)

   def test_startpruefung(self):
      emu, t = mk("alc7000")
      self.assertEqual(PT.startpruefung(t, 1, AKKU_TYP_NIMH, 4, 2.0, 0.05), [])
      f = PT.startpruefung(t, 1, AKKU_TYP_NIMH, 4, 0.1, 0.2)
      self.assertTrue(any("1 C" in x for x in f), f)
      self.assertTrue(PT.startpruefung(t, 3, AKKU_TYP_NIMH, 12, 2.0, 0.05))     # Kanal 3: höchstens zehn Zellen
      self.assertTrue(PT.startpruefung(t, 1, AKKU_TYP_LIPO, 2, 2.0, 0.05))      # kein Lithium / no lithium

   def test_ueberspringen_stoppt(self):
      emu, t = mk("alc7000")
      s = [x for x in PT.schritte(t) if x["art"] == "programm"][0]
      l = PT.Lauf(s, 1, AKKU_TYP_NIMH, 4, 2.0, "de")
      l.tick(t)
      self.assertEqual(t.read_KanStatus(1), KSTAT_AKTIV)
      l.ueberspringen(t)
      self.assertEqual(l.ergebnis, "uebersprungen")
      self.assertNotEqual(t.read_KanStatus(1), KSTAT_AKTIV)

   def test_bericht_und_kurzmeldung(self):
      emu, t = mk("alc7000")
      erg = self.lauf_alle(emu, t, "alc7000", abziehen=False)
      p = PT.bericht(1, AKKU_TYP_NIMH, 4, 2.0, 0.05, True, erg)
      lese = [TT.schritt_ausfuehren(t, s) for s in TT.lese_schritte(t)]
      d = TT.bericht(t, lese, {}, praxis=p)
      text = TT.bericht_text(d)
      self.assertEqual(TT.bericht_pruefen(text), [])
      r = tomllib.loads(text)
      self.assertEqual(len(r["praxistest"]["schritte"]), len(erg))
      k = TT.kurzmeldung(d)
      self.assertIn("Praxistest / practical test", k)
      self.assertIn("geraet_stopp: ok", k)

   def test_dialog_offscreen(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import treibertestdialog as TD
      emu, t = mk("alc7000")

      class Faden(object):
         def auftrag(self, job, text=""):
            job()

      class Geraet(object):
         ui = None; name = "ALC 7000 (Emulator)"; commobject = t; commthread = Faden(); status = STAT_ENABLED
         kanaele = {1: None, 2: None, 3: None, 4: None}; treibertest = None
         def pause_commthread(self): pass
         def resume_commthread(self): pass
         def kopf_zeigen(self): pass
         def show_message(self, m): pass

      d = TD.TreibertestDialog(Geraet())
      d.p_zellen.setValue(4); d.p_kap.setValue(2.0)
      d.praxis_start()
      self.assertIsNone(d.praxis_schritte)                       # ohne Haken nichts / nothing without the tick
      d.p_ja.setChecked(True)
      d.praxis_start(); d.praxis_erledigt()                      # Vorbereiten / prepare
      d.praxis_start(ohne_frage=True)                            # Laden / charge
      self.assertEqual(t.read_KanStatus(1), KSTAT_AKTIV)
      self.assertIn("✋", d.p_anweisung.text())
      d.praxis_ueberspringen()
      self.assertNotEqual(t.read_KanStatus(1), KSTAT_AKTIV)
      b = d._bericht()
      self.assertEqual([s["ergebnis"] for s in b["praxistest"]["schritte"]], ["ok", "uebersprungen"])
      d.done(0)


class Unterlagen(unittest.TestCase):
   TOKEN = "testtoken-092-zusaetze-unterlagen"

   def test_datei_und_zuordnung(self):
      from pyalc7t import unterlagen as U
      self.assertTrue(U.laden())
      for key in ("alc7000", "alc8500-2", "alc5000", "skyrc-mc3000", "alm7010"):
         d = U.fuer(key, "de")
         self.assertTrue(d["dokumente"] or d["artikel"], key)
      a = U.fuer("alc7000", "de")["artikel"]
      self.assertTrue(any("ELVjournal" in x["zusatz"] for x in a))         # Heftangabe / issue
      for x in U.fuer("voltcraft-alc8500", "de")["dokumente"]:
         self.assertTrue(all(l["url"].startswith(("https://", "http://")) for l in x["links"]))
         if x["links"]:
            self.assertIn(x["links"][0]["text"], ("Archivkopie", "Original"))
      self.assertEqual(U.fuer("gibtsnicht", "de"), dict(dokumente=[], artikel=[]))

   def test_nicht_verlinkt_nur_text(self):
      from pyalc7t import unterlagen as U
      import tempfile
      p = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "u.toml")
      with open(p, "w", encoding="utf-8") as fh:
         fh.write('format = "akku-werkzeug-geraeteunterlagen"\nformatversion = 1\n[[eintrag]]\nart = "dokument"\n'
                  'treiber = ["x"]\ntitel = "Geheim"\noriginal = "https://example.invalid/a.pdf"\nnicht_verlinkt = true\n'
                  '[[eintrag]]\nart = "dokument"\ntreiber = ["x"]\ntitel = "Böse"\narchiv = "javascript:alert(1)"\n')
      U._CACHE[U.DATEI] = U.laden(p)
      try:
         d = U.fuer("x", "de")["dokumente"]
         self.assertEqual(d[0]["links"], [])
         self.assertEqual(d[0]["hinweis"], "bewußt nicht verlinkt")
         self.assertEqual(d[1]["links"], [])                            # nur http(s) / only http(s)
         self.assertNotIn("example.invalid", U.html_text("x", "de"))
      finally:
         U.laden(neu=True)

   def test_werkzeug_aktuell(self):
      import subprocess
      w = os.path.join(os.path.dirname(__file__), "..", "werkzeuge", "unterlagen_erzeugen.py")
      r = subprocess.run([sys.executable, w, "--pruefen"], capture_output=True, text=True)
      self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

   def test_http_und_web(self):
      import json, urllib.request, urllib.error
      from pyalc7t import httpdienst as H, zustand as Z
      srv = H.Server(Z.Zustand(), dict(port=0, token=self.TOKEN, steuern=False, webseite=True, drucken=False), None)
      srv.starten()
      self.addCleanup(srv.stoppen)

      def hole(pfad):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer " + self.TOKEN)
         with urllib.request.urlopen(r, timeout=10) as a:
            roh = a.read()
            return json.loads(roh) if roh[:1] in (b"{", b"[") else roh.decode("utf-8")
      d = hole("/api/v1/unterlagen?treiber=alc7000&lang=en")
      self.assertEqual(d["titel"], "Documents and articles")
      self.assertTrue(d["artikel"] and d["dokumente"])
      with self.assertRaises(urllib.error.HTTPError) as f:
         hole("/api/v1/unterlagen?treiber=../x")
      self.assertEqual(f.exception.code, 400)
      self.assertIn("unterlagenKasten", hole("/geraete"))
      a = hole("/api/v1/akkus/auswahl")
      self.assertGreater(len(a["schnellvorlagen"]["vorlagen"]), 100)
      self.assertIn("sv_wahl", hole("/akku-neu"))

   def test_zugang_unklar_nicht_anklickbar(self):
      from pyalc7t import archivlinks as ARL, akkukatalog as K
      u = "https://archive.org/download/manualsonline-id-107b8837-90aa-47f1-8030-1015e4552f79/x.pdf"
      f = ARL.api_felder(u, "de")
      self.assertEqual((f["quelle_url"], f["quelle_archiv"], f["quelle_text"]), ("", "", u))
      self.assertEqual(f["quelle_hinweis"], "bewußt nicht verlinkt")
      self.assertNotIn("<a ", ARL.link_html(u))
      self.assertIn("<a ", ARL.link_html("https://example.invalid/a.pdf"))
      v = [x for x in K.alle()["vorlagen"].values() if "manualsonline" in str(x.get("quelle"))]
      self.assertEqual(len(v), 2)
      for x in v:
         h = K.html(x)
         self.assertIn("manualsonline-id", h)                           # als Angabe da / shown as text
         self.assertNotIn("href='" + x["quelle"], h)                    # aber kein Link / but no link

   def test_alc3000_hefte(self):
      from pyalc7t import unterlagen as U
      a = {x["titel"]: x for x in U.fuer("alc3000", "de")["artikel"]}
      self.assertEqual(a["ALC 3000 PC – Teil 2/4"]["zusatz"], "ELVjournal 5/2008, S. 52 ff.")
      self.assertTrue(any("2008_05" in l["url"] for l in a["ALC 3000 PC – Teil 2/4"]["links"]))

   def test_desktop_dialog(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import geraetefunktionen as GF
      d = GF.unterlagen_dialog(None, "alc7000", "ALC 7000 Expert")
      self.assertTrue(d.browser.openExternalLinks())
      self.assertIn("ELVjournal", d.browser.toPlainText())
      d.close()


class Etikettendrucker(unittest.TestCase):
   """Mac-App 0.9.2: Vorwahl des Etikettendruckers für Webseite/App (Attrappe statt lpstat, es wird nie gedruckt).
   0.9.2: label printer preselection for web page/app (fake instead of lpstat, nothing is ever printed)."""
   TOKEN = "testtoken-092-zusaetze-drucker"

   def setUp(self):
      from pyalc7t import drucken
      from pyalc7t.alcconfig import ALCCONFIG
      self.befehle = []

      def attrappe(befehl):
         self.befehle.append(list(befehl))
         if befehl[:2] == ["lpstat", "-e"]:
            return 0, "Buero_Laser\nBrother_QL_820NWB\nZebra_GK420d\n"
         if befehl[:2] == ["lpstat", "-d"]:
            return 0, "system default destination: Buero_Laser\n"
         return 1, "nicht erlaubt"
      self._alt = drucken.ausfuehren
      drucken.ausfuehren = attrappe
      self._cfg = (ALCCONFIG.get("pyalc7t", "etikett_lp_drucker", ""), ALCCONFIG.get("pyalc7t", "etikett_bauform", ""))
      ALCCONFIG.put("pyalc7t", "etikett_lp_drucker", "")
      ALCCONFIG.put("pyalc7t", "etikett_bauform", "")

   def tearDown(self):
      from pyalc7t import drucken
      from pyalc7t.alcconfig import ALCCONFIG
      drucken.ausfuehren = self._alt
      ALCCONFIG.put("pyalc7t", "etikett_lp_drucker", self._cfg[0])
      ALCCONFIG.put("pyalc7t", "etikett_bauform", self._cfg[1])
      self.assertFalse([b for b in self.befehle if b[0] in ("lp", "lpr")])     # nie gedruckt / never printed

   def test_reihenfolge(self):
      import json
      from pyalc7t import drucken
      from pyalc7t.alcconfig import ALCCONFIG
      self.assertEqual(drucken.etikettendrucker_vorwahl(), "Brother_QL_820NWB")        # erkannt, nicht Standard
      ALCCONFIG.put("pyalc7t", "etikett_bauform", json.dumps({"drucker": "zebra203"}))
      self.assertEqual(drucken.etikettendrucker_vorwahl(), "Zebra_GK420d")             # gespeicherte Vorgabe
      ALCCONFIG.put("pyalc7t", "etikett_lp_drucker", "Buero_Laser")
      self.assertEqual(drucken.etikettendrucker_vorwahl(), "Buero_Laser")              # wie im Desktop / as desktop
      ALCCONFIG.put("pyalc7t", "etikett_lp_drucker", "Gibt_es_nicht")
      self.assertEqual(drucken.etikettendrucker_vorwahl(), "Zebra_GK420d")
      self.assertEqual(drucken.etikettendrucker_vorwahl([dict(name="A", standard=False), dict(name="B", standard=True)]),
                       "B")                                                            # sonst Standard / else default

   def test_api_und_web(self):
      import json, urllib.request
      from pyalc7t import httpdienst as H, zustand as Z
      srv = H.Server(Z.Zustand(), dict(port=0, token=self.TOKEN, steuern=False, webseite=True, drucken=True), None)
      srv.starten()
      self.addCleanup(srv.stoppen)

      def hole(pfad):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer " + self.TOKEN)
         with urllib.request.urlopen(r, timeout=10) as a:
            roh = a.read()
            return json.loads(roh) if roh[:1] in (b"{", b"[") else roh.decode("utf-8")
      d = hole("/api/v1/drucker")
      self.assertEqual(d["etikettendrucker"], "Brother_QL_820NWB")
      self.assertEqual(d["berichtsdrucker"], "Buero_Laser")                   # Berichte: Standard / reports: default
      self.assertEqual([x["name"] for x in d["drucker"] if x["etikettendrucker"]], ["Brother_QL_820NWB"])
      self.assertTrue(next(x for x in d["drucker"] if x["name"] == "Buero_Laser")["standard"])
      for seite in ("/akku?nr=1", "/lotse", "/akku-neu", "/"):
         h = hole(seite)
         self.assertNotIn("akkudrucker", h, seite)                        # alter Merker weg / old key gone
      self.assertIn("etDruckerMerken(this)", hole("/akku?nr=1"))


if __name__ == "__main__":
   unittest.main()
