# -*- coding: utf-8 -*-
# Mac-App 0.7.0: Ladelotse (Kanalwahl, belegt/warten, Spannungsprüfung, Folgeschritte), Gastakkus, Erstaufnahme.
# Echtes Programmfenster mit vier Emulatoren (ALC 7000, ALC 8500-2, MC3000 über emulator:usb, ALM 7004) wie in
# test_bedienung051 – nie eine echte Schnittstelle, eigenes HOME.
# charging pilot, guest batteries, first check-in – real window with four emulators, never a real port.
import os, sys, time, types, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests import test_bedienung051 as B
from pyalc7t.alccore import *


def setUpModule():
   B.setUpModule()


def tearDownModule():
   B.tearDownModule()


def akku_anlegen(nr, typ, zellen, cnenn, name=None, profil="normal"):
   from pyalc7t import akkudb
   name = name or "T-%s" % nr
   with akkudb.db() as c:
      c.execute("INSERT OR IGNORE INTO vorlagen(name,akkutyp,zellen,cnenn,ilad,ientl,profil) VALUES(?,?,?,?,?,?,?)",
                (name, typ, zellen, cnenn, cnenn * 0.5, cnenn * 0.2, profil))
      vid = c.execute("SELECT id FROM vorlagen WHERE name=?", (name,)).fetchone()[0]
      c.execute("INSERT OR REPLACE INTO akkus(nummer, vorlage_id, datum) VALUES(?,?,date('now'))", (nr, vid))
   return akkudb.akku(nr)


class Lotse(unittest.TestCase):

   def setUp(self):
      from pyalc7t import lotse
      self.L = lotse
      self.geraete = lotse.aus_app(B.ALC)

   def test_geraete_bereit(self):
      self.assertEqual([g.gid for g in self.geraete], ["g1", "g2", "g3", "g4"])
      self.assertTrue(all(g.verbunden and g.freigegeben for g in self.geraete), [(g.gid, g.verbunden, g.freigegeben)
                                                                                for g in self.geraete])

   def test_messen_bevorzugt_je_zelle(self):
      a = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      e = self.L.bewerten(a, "messen", self.geraete)
      self.assertIsNotNone(e["vorschlag"], e["ungeeignet"])
      self.assertEqual(e["vorschlag"]["gid"], "g3")                       # MC3000 mißt je Zelle
      self.assertTrue(e["vorschlag"]["je_zelle"])
      # schonend: höchstens 0,5 C / gentle: at most 0.5 C
      self.assertLessEqual(e["vorschlag"]["ilad"], 1.0 + 1e-6)

   def test_voll_bevorzugt_fuehler_und_niedrigsten_kanal(self):
      a = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      e = self.L.bewerten(a, "voll", self.geraete)
      v = e["vorschlag"]
      self.assertEqual((v["gid"], v["kanal"]), ("g2", 1), [(x["titel"], x["rang"]) for x in e["alle"]])
      self.assertTrue(v["fuehler"])
      self.assertEqual(v["programm"], PROG_LADEN)
      # Rangfolge bei Gleichstand: niedrigster Kanal / tie: lowest channel
      gleich = [x for x in e["alle"] if x["rang"][:3] == e["alle"][1]["rang"][:3]]
      self.assertEqual(gleich, sorted(gleich, key=lambda x: (x["geraet"], x["kanal"])))

   def test_auffrischen_nur_alc(self):
      a = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      e = self.L.bewerten(a, "auffrischen", self.geraete)
      self.assertTrue(e["alle"])
      self.assertTrue(all(x["alc"] for x in e["alle"]))
      self.assertTrue(any("nur an ALC" in u["grund"] for u in e["ungeeignet"]))

   def test_leer_und_voll_je_geraet(self):
      a = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      e = self.L.bewerten(a, "leer_voll", self.geraete)
      prog = {x["gid"]: x["programm"] for x in e["alle"]}
      self.assertEqual(prog.get("g1"), PROG_ENTLADEN_LADEN)
      self.assertEqual(prog.get("g3"), PROG_TEST)                         # MC3000: Refresh
      self.assertEqual(prog.get("g4"), PROG_ENTLADEN_LADEN)               # ALM: Automatik
      li = akku_anlegen("L2", AKKU_TYP_LIPO, 1, 2.5)
      self.assertTrue(self.L.leer_voll_hinweis(li)[1])
      self.assertFalse(self.L.leer_voll_hinweis(a)[1])

   def test_blei_leer_voll_nur_alc(self):
      a = akku_anlegen("P1", AKKU_TYP_BLEI, 3, 1.2)
      e = self.L.bewerten(a, "leer_voll", self.geraete)
      self.assertTrue(all(x["alc"] for x in e["alle"]), [x["gid"] for x in e["alle"]])

   def test_bester_belegt_warten_oder_naechstbester(self):
      a = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      ziel = B.ALC.kanaele[21]                     # Gerät 2 Kanal 1 (Fühler) / device 2 channel 1 (sensor)
      alt_b, alt_r = self.L.belegt, self.L.restzeit_s
      self.L.belegt = lambda w: w is ziel
      self.L.restzeit_s = lambda w: 3600
      try:
         e = self.L.bewerten(a, "voll", self.geraete)
      finally:
         self.L.belegt, self.L.restzeit_s = alt_b, alt_r
      self.assertIsNotNone(e["belegt_besser"])
      self.assertEqual((e["belegt_besser"]["gid"], e["belegt_besser"]["kanal"]), ("g2", 1))
      self.assertEqual(e["belegt_besser"]["restzeit_s"], 3600)
      v = e["vorschlag"]
      self.assertNotEqual((v["gid"], v["kanal"]), ("g2", 1))
      self.assertIn("ohne Temperaturfühler", v["gruende_schlechter"])
      self.assertTrue(all(x.get("gruende_schlechter") for x in e["alternativen"]))

   def test_nicht_freigegeben_und_getrennt_fallen_weg(self):
      a = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      g = list(self.geraete)
      g[2] = self.L.Geraetesicht(g[2].gid, g[2].nr, g[2].name, g[2].co, g[2].kanaele, True, False)
      g[3] = self.L.Geraetesicht(g[3].gid, g[3].nr, g[3].name, g[3].co, g[3].kanaele, False, True)
      e = self.L.bewerten(a, "messen", g)
      self.assertFalse(any(x["gid"] in ("g3", "g4") for x in e["alle"]))
      self.assertTrue(any(u["grund"] == "Treiber nicht freigegeben" for u in e["ungeeignet"]))
      self.assertTrue(any(u["grund"] == "Gerät nicht verbunden" for u in e["ungeeignet"]))

   def test_innerhalb_der_treibergrenzen(self):
      # 8 Zellen NiMH passen nicht ans MC3000 (ein Akku je Schacht) / 8 cells do not fit the MC3000
      a = akku_anlegen("P8", AKKU_TYP_NIMH, 8, 2.0)
      e = self.L.bewerten(a, "voll", self.geraete)
      self.assertFalse(any(x["gid"] == "g3" for x in e["alle"]))
      for x in e["alle"]:
         g = next(gg for gg in self.geraete if gg.gid == x["gid"])
         grenze = g.co.kanalgrenze(x["kanal"], 8 * 1.2, True)
         self.assertLessEqual(x["ilad"], grenze + 1e-6)

   def test_spannung_pruefen(self):
      ni = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      ok, stufe, _ = self.L.spannung_pruefen(ni, 1.31)
      self.assertEqual((ok, stufe), (True, "ok"))
      self.assertFalse(self.L.spannung_pruefen(ni, 0.0)[0])
      self.assertFalse(self.L.spannung_pruefen(ni, 1.3, u_vorher=1.25)[0])          # Kanal war nicht leer
      vier = akku_anlegen("P4", AKKU_TYP_NIMH, 4, 2.0)
      ok, stufe, t = self.L.spannung_pruefen(vier, 8.4)
      self.assertFalse(ok); self.assertIn("Zellen", t)
      li = akku_anlegen("L2", AKKU_TYP_LIPO, 1, 2.5)
      ok, stufe, t = self.L.spannung_pruefen(li, 2.2)
      self.assertFalse(ok); self.assertIn("tiefentladen", t)
      self.assertEqual(self.L.spannung_pruefen(li, 3.4)[1], "ok")

   def test_dienst_start_nur_wenn_eingestellt(self):
      a = akku_anlegen("L1", AKKU_TYP_NIMH, 1, 2.0)
      w = types.SimpleNamespace(AKTyp=AKKU_TYP_NIMH, AnzZellen=1, Progr=PROG_LADEN, CNenn=2.0, ILad=1.0, IEntl=0.4)
      self.assertEqual(self.L.dienst_start_pruefen(w, a, PROG_LADEN, 1.0, 0.4), "")
      w.ILad = 2.0
      self.assertIn("Ladestrom höchstens", self.L.dienst_start_pruefen(w, a, PROG_LADEN, 1.0, 0.4))

   def test_vorschlaege_und_folgeschritt_umstecken(self):
      li = akku_anlegen("L3", AKKU_TYP_LIION, 1, 2.5)
      zwecke = [v["zweck"] for v in self.L.vorschlaege(li)]
      self.assertIn("erstaufnahme", zwecke); self.assertIn("lagern", zwecke)
      self.assertNotIn("auffrischen", zwecke)
      p = self.L.plan_anlegen("L3", "erstaufnahme", "g2", 1)
      self.assertEqual(p["schritte"], ["erstaufnahme", "lagern"])
      bild = lambda laeuft, fertig: dict(geraete=[dict(id="g2", kanaele=[dict(nr=1, laeuft=laeuft, fertig=fertig,
                                                                                fehler=False)])])
      self.L.beobachten(bild(True, False), lambda: self.geraete)
      self.L.beobachten(bild(False, True), lambda: self.geraete)
      m = [x["text"] for x in self.L.meldungen() if x["akku"] == "L3"]
      self.assertTrue(any("nächster Schritt Lagern" in t for t in m), m)
      self.assertTrue(any("umstecken nach" in t and "MC" in t for t in m), m)     # Lagern nur am MC3000
      from pyalc7t import akkudb
      with akkudb.db() as c:
         self.assertTrue(c.execute("SELECT COUNT(*) FROM logbuch WHERE nummer='L3' AND art='lotse'").fetchone()[0] >= 2)
      self.L.plan_entfernen("L3")

   def test_warten_meldet_wenn_frei(self):
      self.L.warten_anlegen("L1", "voll", "g1", 2)
      bild = lambda laeuft: dict(geraete=[dict(id="g1", kanaele=[dict(nr=2, laeuft=laeuft, fertig=False, fehler=False)])])
      self.L.beobachten(bild(True))
      self.L.beobachten(bild(False))
      self.assertTrue(any("ist frei" in x["text"] for x in self.L.meldungen() if x["akku"] == "L1"))
      self.L.plan_entfernen("L1")

   def test_erstaufnahme(self):
      a = akku_anlegen("E1", AKKU_TYP_NIMH, 1, 2.0)
      self.assertEqual(self.L.erstaufnahme_bewerten(a, 1.9)["urteil"], "neu und gut")
      schlecht = self.L.erstaufnahme_bewerten(a, 1.4)
      self.assertTrue(schlecht["auffaellig"]); self.assertIn("reklamieren", schlecht["text"])
      self.L.erstaufnahme_speichern("E1", dict(schlecht, u_leer=1.28))
      self.assertEqual(self.L.erstaufnahme_von("E1")["u_leer"], 1.28)
      self.assertNotIn("erstaufnahme", [v["zweck"] for v in self.L.vorschlaege(a)])


class Gast(unittest.TestCase):

   def test_anlegen_filtern_uebernehmen_papierkorb(self):
      from pyalc7t import gast, erinnerung, akkudb
      nr = gast.anlegen(akkutyp=AKKU_TYP_NIMH, zellen=4, cnenn=1.9, besitzer="Nachbar")
      self.assertTrue(nr.startswith("G-") and gast.ist_gast(nr))
      nr2 = gast.anlegen(akkutyp=AKKU_TYP_NIMH, zellen=4, cnenn=1.9)
      self.assertEqual(int(nr2[2:]), int(nr[2:]) + 1)
      # nicht in den eigenen Fälligkeiten / not in own due lists
      self.assertNotIn(nr, [r["nummer"] for r, _s in erinnerung.alle()])
      self.assertNotIn(nr, [str(x) for x in erinnerung.aufgaben()])
      # Papierkorb mit Wiederherstellen / bin with restore
      akkudb.ereignis(nr2, 1, "info", "Testeintrag")
      gast.entfernen(nr2)
      self.assertIsNone(akkudb.akku(nr2))
      eintrag = gast.papierkorb()[0]
      self.assertEqual(eintrag["nummer"], nr2)
      self.assertEqual(gast.naechste_nummer(), "G-%03d" % (int(nr2[2:]) + 1))      # Nummer bleibt belegt
      gast.wiederherstellen(eintrag["id"])
      self.assertIsNotNone(akkudb.akku(nr2))
      with akkudb.db() as c:
         self.assertEqual(c.execute("SELECT COUNT(*) FROM logbuch WHERE nummer=? AND text='Testeintrag'",
                                    (nr2,)).fetchone()[0], 1)
      # Übernehmen: eigene Nummer, Geschichte bleibt / take over: own number, history kept
      neu = gast.uebernehmen(nr2)
      self.assertFalse(gast.ist_gast(neu))
      with akkudb.db() as c:
         self.assertEqual(c.execute("SELECT COUNT(*) FROM logbuch WHERE nummer=? AND text='Testeintrag'",
                                    (neu,)).fetchone()[0], 1)


if __name__ == "__main__":
   unittest.main()


class Schnittstelle(unittest.TestCase):
   """Ladelotse über HTTP (Programmfenster als Quelle): Vorschlag, Prüfen, Start nur mit Bestätigung, aus → 403.
   charging pilot over HTTP (window as source): suggestion, check, start only when confirmed, off → 403."""

   @classmethod
   def setUpClass(cls):
      from pyalc7t import schnittstellendialog as SD, httpdienst as H
      cls.anb = SD.Anbindung(B.ALC)
      cls.srv = H.Server(cls.anb.zustand, dict(port=0, token="t-lotse-123456", steuern=True, webseite=True))
      cls.srv.starten()
      cls.basis = "http://127.0.0.1:%d/api/v1/" % cls.srv.port()

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()

   def rufen(self, pfad, daten=None, frist=30):
      """Anfrage in einem Faden, GUI-Thread läuft weiter (AppQuelle braucht ihn). / request in a thread."""
      import json, threading, urllib.request, urllib.error
      erg = {}

      def lauf():
         r = urllib.request.Request(self.basis + pfad, data=json.dumps(daten).encode() if daten is not None else None,
                                    headers={"Authorization": "Bearer t-lotse-123456",
                                             "Content-Type": "application/json"})
         try:
            with urllib.request.urlopen(r, timeout=frist) as a:
               erg["code"], erg["d"] = a.status, json.loads(a.read())
         except urllib.error.HTTPError as e:
            erg["code"], erg["d"] = e.code, json.loads(e.read() or b"{}")
      t = threading.Thread(target=lauf); t.start()
      B.warte(lambda: not t.is_alive(), frist)
      return erg.get("code"), erg.get("d")

   def test_vorschlag_pruefen_start(self):
      akku_anlegen("H1", AKKU_TYP_NIMH, 1, 2.0)
      c, d = self.rufen("lotse/einstellungen")
      self.assertEqual((c, d["name"]), (200, "Ladelotse"))
      c, d = self.rufen("lotse/vorschlag?akku=H1&zweck=voll")
      self.assertEqual(c, 200, d)
      v = d["vorschlag"]
      self.assertIsNotNone(v)
      self.assertTrue(any(x["zweck"] == "erstaufnahme" for x in d["vorschlaege"]))
      c, d = self.rufen("lotse/pruefen", dict(akku="H1", zweck="voll", geraet=v["gid"], kanal=v["kanal"]))
      self.assertEqual(c, 200, d)
      self.assertIn("spannung_text", d)
      # überstimmter Strom wird auf die Kanalgrenze begrenzt und als Abweichung vermerkt
      c, d = self.rufen("lotse/pruefen", dict(akku="H1", zweck="voll", geraet=v["gid"], kanal=v["kanal"], ilad=99))
      self.assertEqual(c, 200, d)
      if d["kanal"]:
         self.assertLess(d["kanal"]["ilad"], 99)
      # ohne Bestätigung kein Start / no start without confirmation
      c, d = self.rufen("lotse/start", dict(akku="H1", zweck="voll", geraet=v["gid"], kanal=v["kanal"]))
      self.assertEqual(c, 400, d)
      # Mac-App 0.8.9: Im Emulatorkanal steckt ab Werk ein 4-Zellen-Akku. Früher prüfte do_start() die Spannung nur,
      # wenn zufällig eine Abfrage zwischen Programmieren und Start lag (Wettlauf, behoben in alckanal.py
      # _spannung_auffrischen) – darum wurde der 1-Zellen-Akku mal gestartet, mal abgelehnt. Jetzt wird immer geprüft;
      # der Test legt deshalb einen passenden 1-Zellen-Akku in den Emulator und erwartet sicher den Start.
      # 0.8.9: the emulator channel holds a 4-cell pack by default. do_start() used to check the voltage only when a poll
      # happened to fall between programming and start (race, fixed in alckanal.py) – now it always checks, so the test
      # puts a matching 1-cell pack into the emulator and expects the start for sure.
      self.assertEqual(v["gid"], "g2")
      emu_akku = B.EMU["8500"].kan[v["kanal"] - 1]["akku"]
      k = B.ALC.kanaele[v["schluessel"]]
      # falscher (4-Zellen-)Akku im Kanal → Start immer abgelehnt / wrong (4-cell) pack → start always refused
      self.assertEqual(emu_akku.zellen, 4)
      n_meld = len(B.Meldungen.liste)
      c, d = self.rufen("lotse/start", dict(akku="H1", zweck="voll", geraet=v["gid"], kanal=v["kanal"], bestaetigt=True))
      self.assertEqual(c, 200, d)
      self.assertTrue(B.warte(lambda: any("Akkuspannung zu hoch" in str(m) for m in B.Meldungen.liste[n_meld:]), 30),
                      (B.Meldungen.liste[n_meld:], lotse_meld()))
      self.assertNotEqual(k.KanStatus, KSTAT_AKTIV)
      zellen_vorher, emu_akku.zellen = emu_akku.zellen, 1
      try:
         c, d = self.rufen("lotse/start", dict(akku="H1", zweck="voll", geraet=v["gid"], kanal=v["kanal"],
                                               bestaetigt=True))
         self.assertEqual(c, 200, d)
         self.assertTrue(B.warte(lambda: k.KanStatus == KSTAT_AKTIV, 30), (d, B.Meldungen.liste[-3:], lotse_meld()))
         self.assertTrue(B.warte(lambda: any(p["nummer"] == "H1" for p in self.L_plaene()), 10))
         k.do_stop(); B.warte(lambda: k.KanStatus != KSTAT_AKTIV, 20)
      finally:
         emu_akku.zellen = zellen_vorher
         from pyalc7t import lotse
         lotse.plan_entfernen("H1")

   def L_plaene(self):
      from pyalc7t import lotse
      return lotse.plaene()

   def test_aus_ist_403_und_gast_api(self):
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.put("pyalc7t", "lotse_an", False)
      try:
         c, d = self.rufen("lotse/vorschlag?akku=H1&zweck=voll")
         self.assertEqual(c, 403, d)
      finally:
         ALCCONFIG.put("pyalc7t", "lotse_an", True)
      # Maschinenzugang (Token) darf Akkudaten nicht ändern – nur angemeldete Benutzer mit Recht „akkus“
      # machine access (token) may not change battery data – only signed-in users with right "akkus"
      c, d = self.rufen("gast/anlegen", dict(akkutyp=AKKU_TYP_NIMH, zellen=2, cnenn=0.8, besitzer="Test"))
      self.assertEqual(c, 403, d)
      from pyalc7t import gast
      nr = gast.anlegen(akkutyp=AKKU_TYP_NIMH, zellen=2, cnenn=0.8, besitzer="Test")
      c, d = self.rufen("gast/liste")
      self.assertEqual(c, 200, d)
      self.assertIn(nr, [g["nummer"] for g in d["gaeste"]])
      gast.entfernen(nr)


class Fenster(unittest.TestCase):
   """Lotse-Fenster: Akku → Voll machen → Spannung prüfen → Leg los (startet nur auf Knopfdruck).
   pilot window: battery → full → check voltage → go (starts only on button press)."""

   def test_ablauf(self):
      from pyalc7t import lotse_dialog as LD, lotse
      akku_anlegen("F1", AKKU_TYP_NIMH, 4, 2.0)
      d = LD.LotseDialog(B.ALC, None, "F1", "voll")
      self.assertIsNotNone(d.a)
      self.assertIsNotNone(d.wahl, d.kanaltext.text())
      k = B.ALC.kanaele[d.wahl["schluessel"]]
      self.assertNotEqual(k.KanStatus, KSTAT_AKTIV)         # noch nichts gestartet / nothing started yet
      self.assertFalse(d.k_los.isEnabled())
      d.pruefen()
      # Emulator meldet eine passende Spannung → Leg los frei / emulator voltage fits → go enabled
      self.assertTrue(d.pruef_ok, d.pruef_text.text())
      d.ilad.setValue(d.ilad.value() * 0.5)                  # überstimmen → erneut prüfen nötig
      self.assertFalse(d.k_los.isEnabled())
      d.pruefen()
      self.assertTrue(d.pruef_ok, d.pruef_text.text())
      d.leg_los()
      self.assertTrue(B.warte(lambda: k.KanStatus == KSTAT_AKTIV, 30), d.pruef_text.text())
      # der Plan entsteht erst nach dem Zurücklesen (fertig-Rückruf) / plan appears after the read-back
      self.assertTrue(B.warte(lambda: any(x["nummer"] == "F1" for x in lotse.plaene()), 20), lotse_meld())
      p = next(x for x in lotse.plaene() if x["nummer"] == "F1")
      self.assertIn("Ladestrom", p["abweichung"])
      self.assertIsNotNone(p["u_start"])
      k.do_stop(); B.warte(lambda: k.KanStatus != KSTAT_AKTIV, 20)
      lotse.plan_entfernen("F1")
      d.close()

   def test_nach_scan_aus(self):
      from pyalc7t import lotse_dialog as LD
      from pyalc7t.alcconfig import ALCCONFIG
      ALCCONFIG.put("pyalc7t", "lotse_an", False)
      try:
         self.assertFalse(LD.nach_scan(B.ALC, "F1"))
      finally:
         ALCCONFIG.put("pyalc7t", "lotse_an", True)


def lotse_meld():
   from pyalc7t import lotse
   return [x["text"] for x in lotse.meldungen(5)]
