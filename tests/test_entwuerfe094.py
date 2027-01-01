# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Übernahme der Geräteentwürfe des Zwillings – Formaterweiterungen (nur_am_geraet, neues Vokabular,
# bis 32 Kanäle, Grenzen je Schacht und Bauform, Wert 0 und reine Meßgeräte ohne Protokoll), [[funktionen]] in den
# 14 Treibern (Prüfsumme unverändert), neue Gerätebeschreibungen, Korrekturen aus den Belegen. Eigenes HOME (Scratch),
# keine Geräte, nichts wirkt nach außen (PYALC7T_TEST=1).
# 0.9.4: adoption of the twin's device drafts – format extensions, [[funktionen]] in the 14 drivers (checksum
# unchanged), new device descriptions, corrections from the evidence. Scratch HOME, no devices.
import copy, os, sys, tempfile, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from pyalc7t import treiberdatei as TD, merkmale as M, programmnamen as PN, funktionen as FN, texte as TX

# Neue Gerätebeschreibungen aus geraeteaufnahme/entwuerfe (Stand 2026-12-30) / new device descriptions
NEUE = ("alc1000-expert", "alc1010-expert", "alc2000-expert", "alm7003", "alc100", "alm7000", "alm7002", "pml9000",
        "akku-kapazitaets-messgeraet", "rim1000")
# Treiber, die [[funktionen]] bekommen haben / drivers that received [[funktionen]]
MIT_FUNKTIONEN = ("alc3000", "alc5000", "alc7000", "alc8000", "alc8500", "alc8500-2", "alm7004", "alm7010",
                  "alm9010", "robbe-alc8500-2", "skyrc-mc3000", "voltcraft-alc8500")


def _basis(**kw):
   d = dict(format="akku-werkzeug-treiber", formatversion=1, schluessel="x", name="X", protokoll="keine",
            kanaele=dict(anzahl=2), programme=[dict(app="laden", name="Laden")])
   d.update(kw)
   return d


class Format(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      TD.alle(True)

   def test_nur_am_geraet(self):
      self.assertEqual(TD.pruefen(_basis(funktionen=[dict(schluessel="ri_messen", nur_am_geraet=True)])), [])
      f = TD.pruefen(_basis(funktionen=[dict(schluessel="ri_messen", nur_am_geraet="ja")]))
      self.assertEqual(len(f), 1, f)
      self.assertIn("nur_am_geraet", f[0])
      for s in ("alc5000", "alc8500", "alc8500-2", "robbe-alc8500-2", "voltcraft-alc8500", "skyrc-mc3000"):
         self.assertTrue(FN.nur_am_geraet(s, "ri_messen"), s)
         self.assertFalse(FN.steuerbar(s, "ri_messen"), s)
      # Mac-App 0.9.4 (nach der Testfassung): Maintain über die Schnittstelle startbar, nur das Einstellen der
      # Lagerspannung geht nur am Gerät / Maintain can be started via the interface, only setting the voltage cannot
      for s in ("alc8500-2", "voltcraft-alc8500"):
         self.assertFalse(FN.nur_am_geraet(s, "lagern"), s)
         self.assertTrue(FN.steuerbar(s, "lagern"), s)
         self.assertTrue(FN.nur_am_geraet(s, "lagerspannung_einstellen"), s)
         self.assertFalse(FN.fuer_lotse(s, "lagerspannung_einstellen"), s)
      # 0.9.4 (Entscheidung des Benutzers): robbe wie ELV, lagern erst ab gemeldeter FW 2.08 / robbe as ELV from FW 2.08
      self.assertFalse(FN.nur_am_geraet("robbe-alc8500-2", "lagern"))
      self.assertEqual(FN.funktion("robbe-alc8500-2", "lagern")["ab_firmware"], "2.08")
      self.assertTrue(FN.steuerbar("alc8500-2", "aktivator"))                 # über die Schnittstelle / via interface
      self.assertFalse(FN.steuerbar("rim1000", "ri_messen"))                  # ohne Anbindung / not connected
      self.assertTrue(FN.fuer_lotse("rim1000", "ri_messen"))                  # Handeingabe bleibt / manual stays

   def test_lotse_laesst_programm_nur_am_geraet_weg(self):
      from pyalc7t import lotse as L
      from pyalc7t.alccore import PROG_TEST, AKKU_TYP_NIMH
      b = TD.beschreibung("alc8500-2")
      a = {"akkutyp": AKKU_TYP_NIMH, "chemie": "", "zellen": 1, "cnenn": 2.0}
      self.assertEqual(L.programm_fuer("messen", a, type("C", (), {"b": b})())[0], PROG_TEST)
      b2 = copy.copy(b)
      b2.daten = dict(b.daten, funktionen=[dict(schluessel="test", nur_am_geraet=True)])
      self.assertNotEqual(L.programm_fuer("messen", a, type("C", (), {"b": b2})())[0], PROG_TEST)

   def test_vokabular_und_texte(self):
      for s in ("aktivator", "tiefentladene_wecken", "schonladung"):
         self.assertTrue(FN.bekannt(s), s)
      for s in FN.FUNKTIONEN:
         de, en = FN.neutral(s, "de"), FN.neutral(s, "en")
         self.assertTrue(de and en and de != s, s)
         self.assertNotEqual(de, en, s)
      self.assertEqual(FN.neutral("test", "de"), PN.neutral("test", "de"))
      self.assertEqual(FN.neutral("zukunft", "de"), "zukunft")
      for s in TD.BAUFORMEN:
         self.assertTrue(TX.t("c_fn094.bf_" + s, "de") and TX.t("c_fn094.bf_" + s, "en"), s)
      # alle Funktionsschlüssel der Treiber gehören zum Vokabular / all function keys are vocabulary
      for b in TD.alle()[0] + TD.handgeraete():
         for fn in b.daten.get("funktionen") or []:
            self.assertTrue(FN.bekannt(fn["schluessel"]), (b.schluessel, fn["schluessel"]))

   def test_parameterarten(self):
      ok = _basis(funktionen=[dict(schluessel="zyklisch", parameter={
         "zyklen_max": {"art": "anzahl", "min": 2, "max": 20, "raster": 1},
         "stromvorgabe": {"art": "prozent", "min": 10, "max": 100, "raster": 5, "einheit": "%"}})])
      self.assertEqual(TD.pruefen(ok), [])
      f = TD.pruefen(_basis(funktionen=[dict(schluessel="zyklisch", parameter={
         "zyklen_max": {"art": "auswahl", "min": 2, "max": 20}})]))
      self.assertEqual(len(f), 1, f)
      self.assertIn("auswahl", f[0])
      self.assertTrue(TD.pruefen(_basis(funktionen=[dict(schluessel="ri_messen", ergebnisse="mohm")])))

   def test_kanalzahl_bis_32(self):
      for n, ok in ((1, True), (10, True), (32, True), (33, False), (0, False)):
         f = TD.pruefen(_basis(kanaele=dict(anzahl=n)))
         self.assertEqual(f == [], ok, (n, f))
      self.assertIn("32", TD.pruefen(_basis(kanaele=dict(anzahl=40)))[0])

   def test_grenzen_je_bauform(self):
      g = [dict(kanal=1, i_laden=1.6, i_entladen=0.7), dict(kanal=2, i_laden=1.6, i_entladen=0.7),
           dict(kanal=2, bauform="9v_block", i_laden=0.02, i_entladen=0.06)]
      self.assertEqual(TD.pruefen(_basis(kanaele=dict(anzahl=2, grenzen=g))), [])
      f = TD.pruefen(_basis(kanaele=dict(anzahl=2, grenzen=g + [dict(kanal=1, bauform="9V-Block", i_laden=0.02,
                                                                     i_entladen=0.06)])))
      self.assertEqual(len(f), 1, f)                                   # nur neutraler Schlüssel / neutral key only
      f = TD.pruefen(_basis(kanaele=dict(anzahl=2, grenzen=g + [g[2]])))
      self.assertEqual(len(f), 1, f)                                   # doppelt / twice
      b = TD.Beschreibung(_basis(kanaele=dict(anzahl=2, grenzen=g)), "x.toml")
      self.assertEqual(sorted(b.grenzen), [1, 2])
      self.assertEqual(b.grenzen[2]["i_laden"], 1.6)                   # allgemeine Grenze bleibt / general stays
      self.assertEqual(TD.kanal_grenze(b, 2, "9V-Block")["i_laden"], 0.02)
      self.assertIsNone(TD.kanal_grenze(b, 1, "9V-Block"))             # 9 V nur in Schacht 2 / 9 V only slot 2
      self.assertEqual(TD.kanal_grenze(b, 2, "AA (Mignon)")["i_laden"], 1.6)
      self.assertEqual(TD.kanal_grenze(b, 2, "")["i_laden"], 0.02)     # unbekannt → kleinerer Wert / smaller
      self.assertEqual(TD.kanal_grenze(b, 2, "", vorsichtig=False)["i_laden"], 1.6)
      # Mac-App 0.9.4 (nach der Testfassung, Zwilling Nr. 222): ALC 1010 – 9-V-Block nur Kanal 5 (eigene Kontakte),
      # Kanal 3 normaler Rundzellenschacht / 9 V block channel 5 only, channel 3 a normal round-cell slot
      b = TD.beschreibung("alc1010-expert")
      self.assertEqual(TD.kanal_grenze(b, 3, "AA (Mignon)")["i_laden"], 1.7)
      self.assertIsNone(TD.kanal_grenze(b, 3, "9V-Block"))
      self.assertIsNone(TD.kanal_grenze(b, 5, "AA (Mignon)"))
      self.assertEqual(TD.kanal_grenze(b, 5, "")["i_entladen"], 0.06)
      self.assertIsNone(TD.kanal_grenze(b, 5, "", vorsichtig=False))
      self.assertEqual(TD.kanal_grenze(b, 3, "")["i_entladen"], 0.7)
      # ALC 1000: ebenso Kanal 5 (mit Vorbehalt) / likewise channel 5 (with reservation)
      b = TD.beschreibung("alc1000-expert")
      self.assertEqual(TD.kanal_grenze(b, 5, "9V-Block")["i_entladen"], 0.06)
      self.assertEqual(TD.kanal_grenze(b, 3, "D (Mono)")["i_laden"], 1.6)
      self.assertIsNone(TD.kanal_grenze(b, 3, "9V-Block"))
      self.assertEqual(TD.bauform_schluessel("9V-Block"), "9v_block")
      self.assertEqual(TD.bauform_schluessel("Prismatisch"), "")

   def test_null_und_ohne_programm(self):
      null = dict(anzahl=1, grenzen=[dict(kanal=1, i_laden=0.0, i_entladen=3.0)])
      self.assertEqual(TD.pruefen(_basis(kanaele=null)), [])
      self.assertTrue(TD.pruefen(_basis(kanaele=null, protokoll="elv-alm")))       # mit Protokoll nie 0
      self.assertEqual(TD.pruefen(_basis(programme=[], funktionen=[dict(schluessel="ri_messen")])), [])
      self.assertTrue(TD.pruefen(_basis(programme=[])))

   def test_pruefsumme_ohne_funktionen(self):
      from pyalc7t import sammlungen as S
      b = TD.beschreibung("alc8500-2")
      b2 = copy.copy(b)
      b2.daten = dict(b.daten, funktionen=[dict(schluessel="ri_messen", nur_am_geraet=False)],
                      frontplatte=dict(quelle="q", lizenz="CC0"))
      self.assertEqual(S.treiber_hash(b), S.treiber_hash(b2))
      b2.daten = dict(b.daten, name="anders")
      self.assertNotEqual(S.treiber_hash(b), S.treiber_hash(b2))


class Uebernahme(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      TD.alle(True)

   def test_alle_drei_pruefungen(self):
      bs, fehler = TD.alle()
      self.assertEqual(fehler, [])
      for b in bs + TD.handgeraete():
         self.assertEqual(TD.pruefen(b.daten) + PN.pruefen(b.daten) + FN.pruefen(b.daten), [], b.schluessel)
         self.assertEqual(b.merkmal_hinweise, [], b.schluessel)

   def test_funktionen_in_den_treibern(self):
      for s in MIT_FUNKTIONEN:
         self.assertTrue(TD.beschreibung(s).daten.get("funktionen"), s)
      for s in ("alm-basis", "alm7006"):
         self.assertFalse(TD.beschreibung(s).daten.get("funktionen"), s)
      f = FN.funktion("alc8500-2", "lagern")
      self.assertEqual(f["chemien"], ["liion", "lipo", "li435", "lifepo4", "nizn"])
      self.assertEqual(f["parameter"]["lagerspannung_lifepo4"]["max"], 3.65)
      self.assertEqual(FN.funktion("alc5000", "aktivator")["kanaele"], [1])
      self.assertEqual(FN.funktion("alc3000", "zyklisch")["parameter"]["zyklen_max"]["art"], "anzahl")
      self.assertEqual(FN.funktion("alc7000", "auffrischen")["herkunft"], "programm")   # ergänzt das Programm

   def test_neue_geraete(self):
      for s in NEUE:
         b = TD.beschreibung(s)
         self.assertIsNotNone(b, s)
         self.assertTrue(b.ohne_protokoll, s)
         self.assertFalse(M.angebunden(b), s)
         self.assertNotIn("elv", s)
      self.assertEqual(TD.beschreibung("alc2000-expert").kanaele, 10)
      self.assertEqual(TD.beschreibung("rim1000").programme, [])
      self.assertEqual(TD.beschreibung("akku-kapazitaets-messgeraet").grenzen[1]["i_laden"], 0.0)
      self.assertEqual(FN.funktion("rim1000", "ri_messen")["parameter"]["stromvorgabe"]["art"],
                       "prozent")
      reihe = [int(b.daten.get("reihenfolge", 100)) for b in TD.handgeraete()]
      self.assertEqual(len(reihe), len(set(reihe)))                     # keine doppelten Plätze / no duplicates

   def test_korrekturen_aus_den_belegen(self):
      # Mac-App 0.9.4 (Nr. 220): Opus nach Anleitung V2.2; Endwert bei Refresh und Test offen (Quellen widersprechen
      # sich) / Opus from manual V2.2; end value of Refresh and Test open (sources contradict)
      self.assertEqual(PN.schluessel("Refresh", "opus-bt-c3100"), "auffrischen")
      self.assertEqual(PN.endwert("opus-bt-c3100", "auffrischen"), "")
      self.assertEqual(PN.endwert("opus-bt-c3100", "test"), "")
      self.assertEqual(PN.endwert("opus-bt-c3100", "laden"), "geladen")
      self.assertTrue(FN.nur_am_geraet("opus-bt-c3100", "ri_messen"))
      w = M.merkmal("vapcell-s4plus", "temperaturfuehler")
      self.assertEqual((w.wert, w.seite), (M.FUEHLER_JA, "8"))
      self.assertTrue(M.temperaturgrenze_wirksam("vapcell-s4plus"))
      self.assertEqual(FN.funktion("xtar-vc8", "ri_messen")["geraetename"], "IR")
      self.assertIn("S. 2", FN.funktion("xtar-vc8", "ri_messen")["quelle"])
      self.assertTrue(FN.nur_am_geraet("skyrc-mc3000", "ri_messen"))
      # Mac-App 0.9.4 (nach der Testfassung): Powerex „Cycle“ = entnommene Kapazität des letzten Zyklus (Maha rev1
      # Punkt 9, Maha-FAQ, lygte-info; ELV 2017-05 Übersetzungsfehler) / discharge capacity of the final cycle
      self.assertEqual(PN.endwert("powerex-mh-c9000", "zyklisch"), "entladen")
      self.assertIn("FAQ-C9000", TD.beschreibung("powerex-mh-c9000").programme[-1]["quelle"])
      # Opus: Anzeigename laut lygte-info / display name per lygte-info
      self.assertEqual(PN.geraetename("opus-bt-c3100", "auffrischen"), "Discharge Refresh")


class LotseBauform(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from pyalc7t import akkudb as A, handeingabe as H
      cls.alt = A.DBPFAD
      A.DBPFAD = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "bauform.sqlite")
      with A.db() as c:
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl,bauform) "
                   "VALUES(1,'Block',3,7,0.2,0.02,0.04,'9V-Block')")
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl,bauform) "
                   "VALUES(2,'Mignon',3,1,2.0,1.0,0.4,'AA (Mignon)')")
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl) VALUES(3,'Ohne',3,1,2.0,1.0,0.4)")
         for nr, v in (("91", 1), ("92", 2), ("93", 3)):
            c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id) VALUES(?,?,?)", (nr, "A" + nr, v))
      TD.alle(True)
      for t in list(H.eigene_handgeraete()):
         H.eigenes_setzen(t, False)
      H.eigenes_setzen("alc1010-expert")

   @classmethod
   def tearDownClass(cls):
      from pyalc7t import akkudb as A, handeingabe as H
      H.eigenes_setzen("alc1010-expert", False)
      A.DBPFAD = cls.alt

   def test_vorschlag_beachtet_bauform(self):
      from pyalc7t import handeingabe as H
      # Mac-App 0.9.4 (nach der Testfassung): 9-V-Block nur Kanal 5 / 9 V block channel 5 only
      v = H.lotse_vorschlag("91", "alc1010-expert", "messen", sprache="de")    # 9-V-Block → nur Schacht 5
      self.assertTrue(v["ok"], v)
      self.assertLessEqual(v["ilad"], 0.02)
      self.assertLessEqual(v["ientl"], 0.06)
      v = H.lotse_vorschlag("91", "alc1010-expert", "messen", kanal=3, sprache="de")   # Block in Schacht 3
      self.assertFalse(v["ok"])
      self.assertIn("3", v["grund"])
      v = H.lotse_vorschlag("92", "alc1010-expert", "messen", kanal=5, sprache="de")   # AA in Schacht 5: geht nicht
      self.assertFalse(v["ok"], v)
      v = H.lotse_vorschlag("92", "alc1010-expert", "messen", kanal=3, sprache="de")   # AA im Mittelschacht
      self.assertTrue(v["ok"], v)
      self.assertGreater(v["ientl"], 0.06)
      v = H.lotse_vorschlag("92", "alc1010-expert", "messen", sprache="de")
      self.assertTrue(v["ok"])
      self.assertGreater(v["ientl"], 0.06)
      v = H.lotse_vorschlag("93", "alc1010-expert", "messen", sprache="en")    # Bauform unbekannt → Hinweis
      self.assertTrue(any("9 V block" in h for h in v["hinweise"]), v["hinweise"])

   def test_handeingabe_warnt(self):
      from pyalc7t import handeingabe as H
      _, w = H.vorgang_pruefen("91", "alc1010-expert", "test", ende="2026-12-30 10:00", kanal=3, entladen_mah=150,
                               aus_voll=True)
      self.assertTrue(any("Schacht 3" in x.text("de") and "Bauform" in x.text("de") for x in w),
                      [x.text("de") for x in w])
      _, w = H.vorgang_pruefen("91", "alc1010-expert", "entladen", ende="2026-12-30 10:00", kanal=5,
                               entladen_mah=150, strom_a=0.5, aus_voll=True)
      self.assertTrue(any("0,06" in x.text("de") for x in w), [x.text("de") for x in w])



# Mac-App 0.9.4 (Nr. 220): Belege des Zwillings eingearbeitet – 9-V-Schächte, Grenzen je Chemie, nur_am_geraet bei
# den gespeicherten Entladekapazitäten, PC-Schnittstelle „unbekannt“. / evidence from the twin worked in.
class Nachtrag220(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      TD.alle(True)

   def test_seiten_und_9v_schaechte(self):
      for s in ("alc1010-expert", "alc2000-expert"):
         q = M.merkmal(s, "pc_schnittstelle").quelle
         self.assertIn("S. 16", q, s)
         with open(os.path.join(os.path.dirname(HIER), "src", "pyalc7t", "treiber", s + ".toml"), encoding="utf-8") as d:
            self.assertNotIn("S. 15", d.read(), s)
      # Mac-App 0.9.4 (nach der Testfassung, Zwilling Nr. 222): 9-V-Block = Kanal 5 (und 10), eigene Kontakte, keine
      # Rundzelle; Kanal 3 und 8 normale Rundzellenschächte / 9 V block = channel 5 (and 10), no round cell
      for s, schaechte in (("alc1000-expert", (5,)), ("alc1010-expert", (5,)), ("alc2000-expert", (5, 10))):
         b = TD.beschreibung(s)
         self.assertEqual(sorted(b.grenzen_bauform), list(schaechte), s)
         for k in schaechte:
            g = TD.kanal_grenze(b, k, "9V-Block")
            self.assertEqual((g["i_laden"], g["i_entladen"]), (0.02, 0.06), (s, k))
            self.assertIsNone(TD.kanal_grenze(b, k, "AA"), (s, k))                     # keine Rundzelle / no cell
         self.assertEqual(len(b.grenzen), b.kanaele - len(schaechte), s)
         for k in (1, 3) + ((8,) if s == "alc2000-expert" else ()):
            self.assertIsNone(TD.kanal_grenze(b, k, "9V-Block"), (s, k))
            self.assertGreater(TD.kanal_grenze(b, k, "AA")["i_laden"], 1.0, (s, k))
      with open(os.path.join(os.path.dirname(HIER), "src", "pyalc7t", "treiber", "alc1000-expert.toml"),
                encoding="utf-8") as d:
         # Mac-App 0.9.4 (Runde 2, Zwilling Nr. 238): Vorbehalt entfällt – Farbfoto ELVjournal 6/2000 belegt die Anordnung
         # 0.9.4 (round 2): reservation removed – colour photo documents the layout
         self.assertNotIn("VORBEHALT", d.read())

   def test_pc_schnittstelle_unbekannt(self):
      for s in ("alc100", "alc1000-expert", "alc1010-expert", "alc2000-expert", "alm7003"):
         self.assertEqual(M.merkmal(s, "pc_schnittstelle").wert, M.UNBEKANNT, s)
         self.assertFalse(M.angebunden(s), s)
         self.assertEqual(TD.beschreibung(s).daten["merkmale"]["anbindung"], "keine", s)

   def test_gespeicherte_entladekapazitaeten_nur_am_geraet(self):
      for s in ("alm7004", "alm7010", "alm9010"):
         self.assertTrue(FN.nur_am_geraet(s, "kapazitaet_anzeigen"), s)
         self.assertFalse(FN.steuerbar(s, "kapazitaet_anzeigen"), s)
      f = FN.funktion("alm9010", "kapazitaet_anzeigen")
      self.assertIn("Teil 2, S. 3", f["quelle"])
      self.assertEqual(f["ergebnisse"], ["mah"])

   def test_chemie_pruefung(self):
      ok = dict(anzahl=1, grenzen=[dict(kanal=1, i_laden=2.0, i_entladen=1.0),
                                   dict(kanal=1, chemie=["nicd", "nimh"], i_laden=2.0, i_entladen=0.7),
                                   dict(kanal=1, chemie="liion", i_laden=2.0, i_entladen=1.0)])
      self.assertEqual(TD.pruefen(_basis(kanaele=ok)), [])
      f = TD.pruefen(_basis(kanaele=dict(anzahl=1, grenzen=[dict(kanal=1, chemie="nimhh", i_laden=1, i_entladen=1)])))
      self.assertEqual(len(f), 1, f)
      self.assertIn("nimhh", f[0])
      f = TD.pruefen(_basis(kanaele=dict(anzahl=1, grenzen=[dict(kanal=1, chemie=[], i_laden=1, i_entladen=1)])))
      self.assertEqual(len(f), 1, f)
      f = TD.pruefen(_basis(kanaele=dict(anzahl=1, grenzen=[
         dict(kanal=1, chemie="nimh", bauform="aa", i_laden=1, i_entladen=1)])))
      self.assertEqual(len(f), 1, f)
      self.assertIn("bauform", f[0])
      f = TD.pruefen(_basis(kanaele=dict(anzahl=1, grenzen=[dict(kanal=1, chemie="nimh", i_laden=1, i_entladen=1),
                                                            dict(kanal=1, chemie=["nimh"], i_laden=1, i_entladen=1)])))
      self.assertEqual(len(f), 1, f)                                                   # doppelt / twice

   def test_opus_grenze_je_chemie(self):
      b = TD.beschreibung("opus-bt-c3100")
      self.assertEqual([t["app"] for t in b.akkutypen], ["nicd", "nimh", "liion"])
      for k, il in ((1, 2.0), (2, 1.0), (3, 1.0), (4, 2.0)):
         self.assertEqual(TD.kanal_grenze(b, k, chemie="liion")["i_entladen"], 1.0, k)
         for ch in ("nimh", "nicd", "nicd_nimh", "eneloop", ""):                       # "" = unbekannt → kleiner
            g = TD.kanal_grenze(b, k, chemie=ch)
            self.assertEqual((g["i_laden"], g["i_entladen"]), (il, 0.7), (k, ch))
         self.assertEqual(TD.kanal_grenze(b, k, "AA", chemie="liion")["i_laden"], il)  # Bauform egal / no effect
      self.assertEqual(TD.kanal_grenze(b, 1, vorsichtig=False, chemie="")["i_entladen"], 0.7)   # immer vorsichtig

   def test_chemie_mit_bauform_kleinerer_wert(self):
      d = _basis(kanaele=dict(anzahl=1, grenzen=[dict(kanal=1, i_laden=2.0, i_entladen=1.0),
                                                 dict(kanal=1, bauform="9v_block", i_laden=0.02, i_entladen=0.06),
                                                 dict(kanal=1, chemie="nimh", i_laden=1.5, i_entladen=0.7)]))
      self.assertEqual(TD.pruefen(d), [])
      b = TD.Beschreibung(d, "")
      self.assertEqual(TD.kanal_grenze(b, 1, "9V-Block", chemie="nimh")["i_entladen"], 0.06)
      self.assertEqual(TD.kanal_grenze(b, 1, "AA", chemie="nimh")["i_laden"], 1.5)
      self.assertEqual(TD.kanal_grenze(b, 1, "AA", chemie="liion")["i_laden"], 2.0)
      self.assertEqual(TD.kanal_grenze(b, 1, "", chemie="nimh")["i_entladen"], 0.06)        # Bauform unbekannt
      self.assertEqual(TD.kanal_grenze(b, 1, "", vorsichtig=False, chemie="nimh")["i_laden"], 1.5)


class LotseChemie(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from pyalc7t import akkudb as A, handeingabe as H
      cls.alt = A.DBPFAD
      A.DBPFAD = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "chemie.sqlite")
      with A.db() as c:
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl,bauform) "
                   "VALUES(1,'NiMH',3,1,2.5,1.0,0.5,'AA')")
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl,bauform) "
                   "VALUES(2,'LiIon',4,1,3.0,1.0,0.5,'18650')")
         for nr, v in (("81", 1), ("82", 2)):
            c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id) VALUES(?,?,?)", (nr, "A" + nr, v))
      TD.alle(True)
      for t in list(H.eigene_handgeraete()):
         H.eigenes_setzen(t, False)
      H.eigenes_setzen("opus-bt-c3100")

   @classmethod
   def tearDownClass(cls):
      from pyalc7t import akkudb as A, handeingabe as H
      H.eigenes_setzen("opus-bt-c3100", False)
      A.DBPFAD = cls.alt

   def test_lotse_und_handeingabe(self):
      from pyalc7t import handeingabe as H
      v = H.lotse_vorschlag("81", "opus-bt-c3100", "messen", kanal=1, sprache="de")
      self.assertTrue(v["ok"], v)
      self.assertLessEqual(v["ientl"], 0.7)
      _, w = H.vorgang_pruefen("81", "opus-bt-c3100", "entladen", ende="2026-12-30 10:00", kanal=1,
                               entladen_mah=2000, strom_a=0.9, aus_voll=True)
      self.assertTrue(any("0,7" in x.text("de") for x in w), [x.text("de") for x in w])
      _, w = H.vorgang_pruefen("82", "opus-bt-c3100", "entladen", ende="2026-12-30 10:00", kanal=1,
                               entladen_mah=2500, strom_a=0.9, aus_voll=True)
      self.assertFalse(any("Grenze" in x.text("de") for x in w), [x.text("de") for x in w])


if __name__ == "__main__":
   unittest.main()
