# -*- coding: utf-8 -*-
# Tests der Treiberdateien, Gerätesicherung, Gerätesuche und Diagrammhilfen (Mac-App 3.1).
# Nie eine echte Schnittstelle – nur Emulatoren und nachgebildete Portlisten.
# Tests of driver files, device backup, device search and chart helpers. Never a real port.
import os, sys, time, json, tempfile, unittest, tomllib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import freigabe_hilfe  # noqa: E402  0.9.1: Emulator-Freigabe der schreibgesperrten Treiber / emulator unlock
freigabe_hilfe.emulator_freigeben()

from pyalc7t.alccore import *
from pyalc7t import treiberdatei as T, treiber, treiber_alc8xxx as A8, emulator as E
from pyalc7t import geraetesicherung as GS, geraetesuche as SU, diagramm as DG


def treiber_aus(schluessel, kennung=None, raffer=3000):
   b = T.beschreibung(schluessel)
   emu = E.aus_beschreibung(b, raffer)
   if kennung:
      emu.kennung = kennung
   t = A8.Alc8xxxTreiber("emulator", schluessel, seriell=E.FakeSeriell(emu), beschreibung=b)
   return emu, t


def minimal():
   return {"format": "akku-werkzeug-treiber", "formatversion": 1, "schluessel": "test", "name": "Test",
           "protokoll": "alc7000", "kanaele": {"anzahl": 1, "grenzen": [{"kanal": 1, "i_laden": 1.0, "i_entladen": 1.0,
                                                                       "w_laden": 10.0, "w_entladen": 10.0}]},
           "akkutypen": [{"code": 0, "name": "NiCd", "app": "nicd"}],
           "programme": [{"code": 1, "app": "laden"}]}


class Dateien(unittest.TestCase):
   def test_alle_eingebauten_laden(self):
      bs, fehler = T.alle(True)
      self.assertEqual(fehler, [])
      schl = [b.schluessel for b in bs]
      for s in ("alc7000", "alc8500-2", "alc8500", "alc8000", "alc3000", "alc5000"):
         self.assertIn(s, schl)
      self.assertEqual(schl[0], "alc7000")

   def test_8500_2_tabellen(self):
      b = T.beschreibung("alc8500-2")
      self.assertEqual([t["code"] for t in b.akkutypen], list(range(9)))
      self.assertIn("auffrischen", b.typ_nach_code(7)["programme"])
      self.assertNotIn("formieren", b.typ_nach_code(3)["programme"])
      self.assertEqual(b.typ_nach_code(5)["vollfaktor_max"], 120)
      self.assertEqual(b.parameter_saetze["e"].laenge(True), 21)
      self.assertEqual(b.parameter_saetze["z"].laenge(True), 8)
      self.assertTrue(b.parameter["z"].get("nur_lesen"))
      f = b.parameter_saetze["g"].feld("ue_pb")
      self.assertEqual((f.min, f.vorgabe, f.max), (1.7, 1.85, 2.0))

   def test_pruefung_meldet_fehler(self):
      d = minimal(); self.assertEqual(T.pruefen(d), [])
      d = minimal(); d["protokoll"] = "elv-stx"
      self.assertTrue(any("saetze" in m for m in T.pruefen(d)))
      d = minimal(); d["protokoll"] = "quatsch"
      self.assertTrue(any("Protokoll" in m for m in T.pruefen(d)))
      d = minimal(); d["akkutypen"][0]["app"] = "plutonium"
      self.assertTrue(T.pruefen(d))
      d = minimal(); del d["kanaele"]
      self.assertTrue(T.pruefen(d))

   def test_eigene_datei_ersetzt_eingebaute(self):
      ordner = T.eigener_ordner(); os.makedirs(ordner, exist_ok=True)
      pfad = os.path.join(ordner, "kaputt.toml")
      with open(pfad, "w") as f:
         f.write('format = "akku-werkzeug-treiber"\nformatversion = 1\nschluessel = "x"\n')
      try:
         bs, fehler = T.alle(True)
         self.assertTrue(fehler)
         self.assertIn("kaputt.toml", str(fehler[0]))
      finally:
         os.remove(pfad); T.alle(True)

   def test_emulator_aus_datei(self):
      for s in ("alc8500-2", "alc8500", "alc8000", "alc3000", "alc5000"):
         emu, t = treiber_aus(s)
         i = t.verbinden()
         self.assertEqual(i["kanaele"], T.beschreibung(s).kanaele, s)


class Protokoll3_1(unittest.TestCase):
   def test_seriennummer_u(self):
      emu, t = treiber_aus("alc8500-2")
      emu.seriennr = "ABC1234567"
      i = t.verbinden()
      self.assertEqual(t.seriennummer, "ABC1234567")
      self.assertTrue(t.fw_mindestens("2.08"))

   def test_e_lesen_z_nicht_schreiben(self):
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      e = t.parameter_lesen("e")
      self.assertEqual(len(e), 12)
      z = t.parameter_lesen("z")
      self.assertEqual(len(z), 4)
      with self.assertRaises(A8.Rs232Error):
         t.parameter_schreiben("z", z)

   def test_alte_firmware_ohne_neue_typen(self):
      emu, t = treiber_aus("alc8500-2", kennung="h2.05")
      t.verbinden()
      with self.assertRaises(A8.Rs232Error):
         t.write_AKTyp(1, AKKU_TYP_NIZN)
      self.assertNotIn("e", [g[0] for g in t.parameter_gruppen()])
      self.assertIn("g", [g[0] for g in t.parameter_gruppen()])

   def test_vollfaktor_li_begrenzt(self):
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      t.write_AKTyp(1, AKKU_TYP_LIION); t.write_AnzZellen(1, 1); t.write_CNenn(1, 2.0); t.write_ILad(1, 1.0)
      t.write_Zusatz(1, vollfaktor=150)
      t.write_Progr(1, PROG_LADEN)
      self.assertEqual(t.kanalparameter(1).vollfaktor, 120)
      self.assertIn("120", t.korrektur_text(1))

   def test_fuehler_bit(self):
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      emu.t_akku = 2500        # Mac-App 0.8.8 (G10): Fühler mißt 25,00 °C / sensor measures 25.00 °C
      t.write_AKTyp(1, AKKU_TYP_NIMH); t.write_AnzZellen(1, 4); t.write_CNenn(1, 2.0); t.write_ILad(1, 1.0)
      t.write_Zusatz(1, fuehler=True); t.write_Progr(1, PROG_LADEN)
      self.assertEqual(t.kanalparameter(1).flags & 2, 2)
      # Kanal 2 hat keinen Fühleranschluß / channel 2 has no sensor input
      t.write_AKTyp(2, AKKU_TYP_NIMH); t.write_AnzZellen(2, 4); t.write_CNenn(2, 2.0); t.write_ILad(2, 1.0)
      t.write_Zusatz(2, fuehler=True); t.write_Progr(2, PROG_LADEN)
      self.assertEqual(t.kanalparameter(2).flags & 2, 0)

   def test_logger_vorgaenge(self):
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      for prog in (PROG_LADEN, PROG_ENTLADEN):
         t.write_AKTyp(2, AKKU_TYP_NIMH); t.write_AnzZellen(2, 4); t.write_CNenn(2, 2.0)
         t.write_ILad(2, 1.0); t.write_IEntl(2, 0.5); t.write_Progr(2, prog); t.write_KanAktivieren(2, True)
         for _ in range(4):
            t.read_Mess(2); time.sleep(0.12)
         t.write_KanAktivieren(2, False)
      v = t.logger_vorgaenge(2)
      self.assertEqual(len(v), 2)
      # Mac-App 3.6: Datum nur beim ALC 5000 Mobile gültig; Bytes 19/20 = Typ/Zellen
      self.assertIsNone(v[0]["kopf"]["zeit"])
      self.assertEqual(v[0]["kopf"]["zellen"], 4)
      self.assertEqual(v[0]["kopf"]["zellen2"], 4)
      self.assertEqual(v[0]["kopf"]["prog"], 2)          # neuester = Entladen
      self.assertEqual(v[1]["kopf"]["prog"], 1)
      pkt = t.logger_lesen(2, vorgang=v[1], mit_kapazitaet=True)
      self.assertGreater(len(pkt), 5)
      self.assertEqual(len(pkt[0]), 4)
      self.assertAlmostEqual(pkt[0][2], 1.0)               # kein Kopfsatz als Meßwert / no header as value

   def test_startpruefung_grenzen(self):
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      k = type("K", (), {})()
      k.AKTyp = AKKU_TYP_BLEI; k.AnzZellen = 3; k.UMess = 6.0; k.CNenn = 2.0; k.ILad = 1.5; k.IEntl = 0.1; k.kanalnummer = 1
      m = t.start_pruefen(k)
      self.assertIn("0,5 C", m)
      k.AKTyp = AKKU_TYP_LIION; k.AnzZellen = 8; k.UMess = 29.0; k.ILad = 1.0
      self.assertIn("Höchstens 7 Zellen", t.start_pruefen(k))


class Sicherung(unittest.TestCase):
   def test_rundlauf(self):
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      e = A8.DatenbankEintrag(platz=3, name="Funk", typ=1, zellen=6, kap=20000000, ientl=5000, ilad=10000, pause=60, flags=0)
      t.db_schreiben(e)
      s = GS.auslesen(t, [1, 2, 3, 4])
      self.assertEqual(s["geraet"]["modell"], "alc8500-2")
      self.assertIn("e", s["parameter"]); self.assertIn("z", s["parameter"])
      pfad = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "s.json")
      GS.speichern(s, pfad)
      s2 = GS.laden(pfad)
      ok, _ = GS.passt(s2, t); self.assertTrue(ok)
      # Gerät verändern, dann Unterschiede sehen und zurückschreiben / change device, diff, restore
      g = t.parameter_lesen("g"); g["ue_nimh"] = 1.05 if g["ue_nimh"] < 50 else 1050; t.parameter_schreiben("g", g)
      t.db_schreiben(A8.DatenbankEintrag(platz=3, name="Anders", typ=0, zellen=1, kap=1000000, ientl=1000, ilad=1000, pause=0, flags=0))
      jetzt = GS.auslesen(t, [1, 2, 3, 4])
      diff = GS.vergleichen(jetzt, s2)
      teile = {d[0] for d in diff}
      self.assertIn("parameter", teile); self.assertIn("datenbank", teile)
      GS.wiederherstellen(t, s2, ["parameter", "datenbank"])
      self.assertEqual(t.db_lesen(3).name, "Funk")
      self.assertEqual(GS.vergleichen(GS.auslesen(t, [1, 2, 3, 4]), s2), [])

   def test_falsches_geraet(self):
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      s = GS.auslesen(t, [1])
      s["geraet"]["modell"] = "alc5000"
      ok, hinweise = GS.passt(s, t)
      self.assertFalse(ok); self.assertTrue(hinweise)


class Suche(unittest.TestCase):
   def test_vorschlaege(self):
      class P:
         def __init__(self, dev, vid, pid, desc=""):
            self.device, self.vid, self.pid, self.description, self.serial_number, self.manufacturer = dev, vid, pid, desc, "", ""
      liste = SU.schnittstellen(lambda: [P("/dev/cu.fake1", 0x0403, 0xF06E, "ALC"), P("/dev/cu.fake2", None, None)])
      self.assertEqual(len(liste), 2)
      self.assertTrue(liste[0]["vorschlag"])
      self.assertFalse(liste[1]["vorschlag"])


class Diagramm(unittest.TestCase):
   def test_gradient(self):
      werte = [(t, 1.2 + 0.001 * t / 60.0) for t in range(0, 1200, 5)]   # 1 mV/min
      g = DG.gradient(werte, 120)
      self.assertTrue(g)
      self.assertAlmostEqual(g[len(g) // 2][1], 1.0, places=1)


if __name__ == "__main__":
   unittest.main()


class Pruefassistent(unittest.TestCase):
   """Mac-App 3.1: Prüfassistent – nur Emulator, liest nur. / accuracy check assistant – emulator only."""

   def test_schritte(self):
      from pyalc7t import pruefassistent as PA
      s = PA.schritte_fuer(T.beschreibung("alc8500-2"))
      self.assertEqual(len(s), 24)
      self.assertEqual([x["kanal"] for x in s[:6]], [1] * 6)
      self.assertEqual(len(PA.schritte_fuer(T.beschreibung("alc7000"))), 16)
      self.assertEqual(PA.schritte_fuer(T.beschreibung("alc5000")), [])

   def test_messen_schreibt_nichts(self):
      from pyalc7t import pruefassistent as PA
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      emu.log.clear()
      m = PA.messen(t, 1, anzahl=3, pause=0.01)
      self.assertIn("u", m); self.assertFalse(m["aktiv"])
      self.assertTrue(all(c[:1] in (b"m", b"a") for c in emu.log), emu.log)

   def test_bewerten(self):
      from pyalc7t import pruefassistent as PA
      st = dict(kanal=1, art="laden", titel="Ladestrom", toleranz=0.005, strom_min=0.01, strom_max=0.6)
      self.assertEqual(PA.bewerten(st, dict(u=5, i=0.302, aktiv=True), 0.300)["ergebnis"], "bestanden")
      self.assertEqual(PA.bewerten(st, dict(u=5, i=0.310, aktiv=True), 0.300)["ergebnis"], "nicht bestanden")
      self.assertEqual(PA.bewerten(st, dict(u=5, i=0.3, aktiv=False), 0.300)["ergebnis"], "nicht prüfbar")
      self.assertEqual(PA.bewerten(st, dict(u=5, i=1.0, aktiv=True), 1.0)["ergebnis"], "nicht prüfbar")
      st = dict(kanal=1, art="spannung", titel="U", toleranz=0.1)
      self.assertEqual(PA.bewerten(st, dict(u=5.05, i=0, aktiv=False), 5.0)["ergebnis"], "bestanden")
      st = dict(kanal=1, art="nullstrom", titel="0", toleranz=0.0025)
      self.assertEqual(PA.bewerten(st, dict(u=5, i=0.001, aktiv=False), None)["ergebnis"], "bestanden")
      self.assertEqual(PA.bewerten(st, dict(u=5, i=0.001, aktiv=True), None)["ergebnis"], "nicht prüfbar")

   def test_protokoll_pdf_und_dialog(self):
      from PySide6 import QtWidgets
      app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import pruefassistent as PA
      st = dict(kanal=1, art="spannung", titel="Akkuspannung", toleranz=0.1)
      erg = [PA.bewerten(st, dict(u=5.3, i=0, aktiv=False), 5.0)]
      self.assertEqual(PA.gesamtergebnis(erg), "nicht bestanden")
      ziel = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "p.pdf")
      PA.protokoll_pdf(dict(geraet="ALC 8500-2", seriennummer="X", firmware="2.08", datum="heute", referenz="DMM"), erg, ziel)
      self.assertTrue(open(ziel, "rb").read(5) == b"%PDF-")
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      g = type("G", (), {})()
      g.ui = None; g.commobject = t; g.name = "Werkbank"; g.port = "emulator"; g.version = "2.08"
      g.info = type("I", (), {"anzeigename": lambda self: "ALC 8500-2 Expert"})()
      d = PA.PruefDialog(g, t.b)
      d._gehe(0); d._gehe(len(d.schritte)); d.close()


class Version3_2(unittest.TestCase):
   """Mac-App 3.2: Vererbung, Voltcraft, j-Klartext, Freischaltung z, Mindeststrom."""

   def test_voltcraft_erbt(self):
      T.alle(True)
      v, e = T.beschreibung("voltcraft-alc8500"), T.beschreibung("alc8500-2")
      self.assertEqual(v.daten.get("basis"), "alc8500-2")
      self.assertNotEqual(v.name, e.name)
      self.assertEqual([t["code"] for t in v.akkutypen], [t["code"] for t in e.akkutypen])
      self.assertEqual(list(v.parameter), list(e.parameter))
      self.assertEqual(v.emulator["kennung"], e.emulator["kennung"])        # Tabelle ergänzt / table merged
      self.assertEqual(v.emulator["seriennummer"], "VC00000001")
      emu, t = treiber_aus("voltcraft-alc8500"); self.assertEqual(t.verbinden()["kanaele"], 4)

   def test_vererbung_fehler(self):
      ordner = T.eigener_ordner(); os.makedirs(ordner, exist_ok=True)
      kopf = 'format = "akku-werkzeug-treiber"\nformatversion = 1\n'
      dateien = {"a.toml": kopf + 'basiert_auf = "kreis-b"\nschluessel = "kreis-a"\n',
                 "b.toml": kopf + 'basiert_auf = "kreis-a"\nschluessel = "kreis-b"\n',
                 "c.toml": kopf + 'basiert_auf = "gibtsnicht"\nschluessel = "waise"\n',
                 "d.toml": kopf + 'basiert_auf = "alc8500-2"\nschluessel = "mein8500"\nname = "Mein 8500"\n'}
      try:
         for n, t in dateien.items():
            open(os.path.join(ordner, n), "w").write(t)
         bs, fehler = T.alle(True)
         text = "\n".join(str(f) for f in fehler)
         self.assertIn("Kreis", text); self.assertIn("gibtsnicht", text)
         m = T.beschreibung("mein8500")
         self.assertEqual(m.name, "Mein 8500"); self.assertEqual(m.kanaele, 4)
      finally:
         for n in dateien:
            os.remove(os.path.join(ordner, n))
         T.alle(True)

   def test_j_klartext_und_mindeststrom(self):
      b = T.beschreibung("alc8500-2")
      cfg = b.parameter_saetze["j"].feld("config")
      self.assertEqual(cfg.bits[0]["werte"][2]["titel"], "1 min")
      self.assertEqual(b.daten["kanaele"]["strom_min"][2], 0.010)
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      k = type("K", (), {})()
      k.AKTyp = AKKU_TYP_NIMH; k.AnzZellen = 2; k.UMess = 2.5; k.CNenn = 0.5; k.ILad = 0.009; k.IEntl = 0.05; k.kanalnummer = 3
      self.assertIn("Mindeststrom", t.start_pruefen(k))

   def test_freischaltung_lagerspannung(self):
      from pyalc7t import freischaltung as FS
      emu, t = treiber_aus("alc8500-2"); t.verbinden()
      satz = t.b.parameter_saetze["z"]
      vorher = t.parameter_lesen("z")
      with self.assertRaises(A8.Rs232Error):
         t.parameter_schreiben("z", dict(vorher, lager_li41=3700))
      # Nutzer ändert am Gerät die Li-Ion-Lagerspannung / user changes Li-ion value at the device
      roh = bytearray(emu.z); roh[0:2] = (3650).to_bytes(2, "big"); emu.z = bytes(roh)
      nachher = t.parameter_lesen("z")
      self.assertEqual(FS.geaendert(vorher, nachher), ["lager_li41"])
      FS.setzen(t.b.schluessel, t.seriennummer, "lagerspannung", ["lager_li41"])
      self.assertEqual(t.freigeschaltet("z"), ["lager_li41"])
      w = t.parameter_schreiben("z", dict(nachher, lager_li41=3800))
      self.assertEqual(w["lager_li41"], 3800)
      with self.assertRaises(A8.Rs232Error):          # nicht bestätigt / not confirmed
         t.parameter_schreiben("z", dict(w, lager_nizn=1700))
      with self.assertRaises(A8.Rs232Error):          # außerhalb der Grenzen / out of range
         t.parameter_schreiben("z", dict(w, lager_li41=4500))
      FS.entziehen(t.b.schluessel, t.seriennummer, "lagerspannung")
      self.assertEqual(t.freigeschaltet("z"), [])

   def test_plausibel_cp_versatz(self):
      from pyalc7t import freischaltung as FS
      satz = T.beschreibung("alc8500-2").parameter_saetze["z"]
      gut = dict(lager_li41=3600, lager_li42=3700, lager_li435=3700, lager_nizn=1730)
      self.assertEqual(FS.plausibel(satz, gut), ([], False))
      # CP 3.0: Antwort ab „z“ gelesen und zurückgeschrieben / read from „z“ and written back
      antwort = b"z" + b"".join(gut[f.name].to_bytes(2, "big") for f in satz.felder)
      kaputt = {f.name: int.from_bytes(antwort[2 * i:2 * i + 2], "big") for i, f in enumerate(satz.felder)}
      hinw, cp = FS.plausibel(satz, kaputt)
      self.assertTrue(hinw); self.assertTrue(cp)
