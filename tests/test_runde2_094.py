# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Geräteentwürfe Runde 2): neue Handgeräte ALC 9000 (zwei Ansichten), GZM 500, PB 500, Dlyfull T5
# (ELV ML10000); Frontplatte/Anzeige/Namen/Bezugsquellen für die übrigen Geräte; neu geprüfte Bezugsquellen;
# ALC 7000 443-95 mit RS-232; Abgleich bei Voltcraft/robbe; ASCII-Tastennamen; Formatergänzungen (kanal, zeilen,
# erkennung_kopf, Marke mit Kanalnummer, frontplatte_erben). Prüfsummen der Protokolltreiber unverändert. Eigenes HOME
# (Scratch), keine Geräte, nichts wirkt nach außen (PYALC7T_TEST=1).
# 0.9.4 (device drafts round 2): new manual devices, front panels/displays/names/sources for the other devices,
# format additions; checksums of the protocol drivers unchanged. Scratch HOME, no devices.
import copy, glob, os, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from pyalc7t import treiberdatei as TD, funktionen as FN, programmnamen as PN, merkmale as M, sammlungen as S, \
   texte as TX

TREIBER = os.path.join(os.path.dirname(HIER), "src", "pyalc7t", "treiber")
# Geräte, die in Runde 2 Frontplatte und Anzeige bekommen haben / devices that got a front panel and display
MIT_FRONT = ("alc1000-expert", "alc1010-expert", "alc2000-expert", "alc3000", "alc5000", "alc8000", "alc8500",
             "alc9000", "alm7004", "alm7006", "alm7010", "alm9010", "rim1000", "liitokala-lii500", "vapcell-s4plus",
             "opus-bt-c3100", "skyrc-mc3000", "powerex-mh-c9000", "gzm500", "pb500", "dlyfull-t5")


def _basis(**kw):
   d = dict(format="akku-werkzeug-treiber", formatversion=1, schluessel="x", name="X", protokoll="keine",
            kanaele=dict(anzahl=4), programme=[dict(app="laden", name="Laden")])
   d.update(kw)
   return d


def _anz(**kw):
   return _basis(anzeige=dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="7segment",
                                           pos=[0.1, 0.1, 0.3, 0.3])], **kw))


class NeueGeraete(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      TD.alle(True)

   def test_handgeraete_und_reihenfolge(self):
      for s, platz in (("gzm500", 250), ("pb500", 251), ("opus-bt-c3100", 255), ("alc9000", 256),
                       ("dlyfull-t5", 257)):
         b = TD.beschreibung(s)
         self.assertIsNotNone(b, s)
         self.assertTrue(b.ohne_protokoll, s)
         self.assertFalse(M.angebunden(b), s)
         self.assertEqual(b.daten["reihenfolge"], platz, s)
      reihe = [int(b.daten.get("reihenfolge", 100)) for b in TD.handgeraete()]
      self.assertEqual(len(reihe), len(set(reihe)))

   def test_dlyfull_t5(self):
      b = TD.beschreibung("dlyfull-t5")
      nummern = " ".join(v.get("bestellnr", "") for v in b.daten["vertriebsnamen"])
      self.assertIn("144246", nummern)
      self.assertIn("2250367", nummern)
      self.assertIn("ML10000", " ".join(v["name"] for v in b.daten["vertriebsnamen"]))
      self.assertIsNone(FN.funktion("dlyfull-t5", "ri_messen"))            # Ri unbrauchbar / Ri useless
      self.assertIn("Innenwiderstand", b.daten["hinweis"])
      self.assertIn("Schächte 1 und 4", b.daten["hinweis"])
      self.assertIn("internal resistance", b.daten["hinweis_en"])
      # Mac-App 0.9.4 (Zwilling Nr. 241): jetzt mit Quelle belegt / now documented with a source
      w = M.merkmal("dlyfull-t5", "verpolschutz")
      self.assertEqual((w.wert, w.seite), (M.JA, "2"))
      self.assertIn("Datenblatt", w.quelle)

   def test_alc9000_ansichten_und_endwerte(self):
      an = FN.anzeige("alc9000")
      self.assertEqual(sorted({f["kanal"] for f in an["felder"]}), [1, 2, 3, 4, 5, 6])
      self.assertEqual([a["kennung"] for a in an["ansichten"]], ["kanalfenster"])
      self.assertTrue(all(b.get("pol") in ("plus", "minus") for b in FN.buchsen("alc9000")))
      for p in ("entladen_laden", "test", "auffrischen", "zyklisch", "formieren"):
         self.assertEqual(PN.endwert("alc9000", p), "", p)                     # offen / open
      self.assertEqual(PN.endwert("alc9000", "laden"), "geladen")
      self.assertEqual(PN.endwert("alc9000", "entladen"), "entladen")
      # Anschluß vorhanden, Fühler extern und nicht sicher gesteckt → vorsichtig unbekannt, aber mit Quelle
      # socket present, sensor external → cautious unknown, with a source
      w = M.merkmal("alc9000", "temperaturfuehler")
      self.assertEqual(w.wert, M.UNBEKANNT)
      self.assertIn("BU 1–6", w.quelle)
      self.assertFalse(M.temperaturgrenze_wirksam("alc9000", 1))
      self.assertIn("6/2004", FN.frontplatte("alc9000")["quelle"])

   def test_pb500_zustand(self):
      self.assertTrue(FN.bekannt("zustand_anzeigen"))
      self.assertEqual(FN.klasse("zustand_anzeigen"), FN.KLASSE_MESSUNG)
      self.assertNotEqual(FN.neutral("zustand_anzeigen", "de"), FN.neutral("zustand_anzeigen", "en"))
      self.assertTrue(FN.nur_am_geraet("pb500", "zustand_anzeigen"))
      # Mac-App 0.9.4 (Zwilling Nr. 241) / (twin no. 241)
      w = M.merkmal("pb500", "verpolschutz")
      self.assertEqual((w.wert, w.seite), (M.JA, "18"))
      self.assertIn("4/2005", w.quelle)
      self.assertEqual(M.merkmal("pb500", "temperaturfuehler").wert, M.FUEHLER_FEHLT)
      self.assertEqual([(l["kennung"], l["farbe"]) for l in FN.leuchten("pb500")], [("led_impuls", "rot")])
      self.assertEqual(FN.frontplatte("pb500")["tasten"][0]["pos"][0], 20.2)
      self.assertIn("Stift", TD.beschreibung("pb500").daten["hinweis"])
      self.assertIn("pen", TD.beschreibung("pb500").daten["hinweis_en"])

   def test_rueckfragen_nr241(self):
      # Lii-500: EIN Druck auf die Schachttaste (alle Werte zugleich) / ONE press on the slot key
      for s in ("ri_messen", "spannung_messen"):
         t = FN.funktion("liitokala-lii500", s)["tasten"]
         self.assertEqual([x["taste"] for x in t], ["kanal_1"], s)
         self.assertEqual(t[0].get("anzahl", 1), 1, s)
      # XTAR VC8: Schacht 5–8 nur laden / slots 5–8 charge only
      g = {e["kanal"]: e for e in TD.beschreibung("xtar-vc8").daten["kanaele"]["grenzen"]}
      self.assertEqual(sorted(g), list(range(1, 9)))
      self.assertTrue(all(g[k]["i_laden"] == 3.0 for k in g))
      self.assertEqual([g[k]["i_entladen"] for k in (4, 5, 8)], [0.3, 0.0, 0.0])
      self.assertIn("0,5 A × 8", TD.beschreibung("xtar-vc8").daten["hinweis"])
      self.assertIn("0.5 A × 8", TD.beschreibung("xtar-vc8").daten["hinweis_en"])
      # MH-C9000: CYL = zyklus / CYL means cycle
      self.assertIn("zyklus", FN.BEDEUTUNGEN)
      f = [x for x in FN.anzeige("powerex-mh-c9000")["felder"] if x["kennung"] == "zyklus"]
      self.assertEqual([x["bedeutung"] for x in f], ["zyklus"])


class Uebernahme(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      TD.alle(True)

   def test_frontplatten(self):
      for s in MIT_FRONT:
         self.assertTrue(FN.frontplatte(s), s)
         self.assertTrue(FN.anzeige(s), s)
      # Ableger erben vom ALC 8500-2, der MH-C9000PRO nicht / rebrands inherit, the MH-C9000PRO does not
      for s in ("voltcraft-alc8500", "robbe-alc8500-2"):
         self.assertEqual(FN.frontplatte(s), FN.frontplatte("alc8500-2"), s)
      self.assertFalse(FN.frontplatte("powerex-mh-c9000pro"))
      self.assertFalse(FN.anzeige("powerex-mh-c9000pro"))
      self.assertEqual(TD.beschreibung("powerex-mh-c9000pro").daten.get("vertriebsnamen"), [])
      self.assertNotIn("frontplatte_erben", TD.beschreibung("powerex-mh-c9000pro").daten)
      self.assertFalse(FN.frontplatte("xtar-vc8"))                              # kein Bild / no picture

   def test_tasten_ascii(self):
      for s in ("alc100", "alm7003", "alc1000-expert", "alc2000-expert", "rim1000", "opus-bt-c3100", "skyrc-mc3000",
                "liitokala-lii500", "alc5000", "alc8500", "alm7004"):
         for fn in TD.beschreibung(s).daten.get("funktionen") or []:
            for t in fn.get("tasten") or []:
               self.assertRegex(t["taste"], r"^[a-z0-9][a-z0-9_]*$", (s, fn["schluessel"]))
      self.assertEqual(FN.funktion("alc100", "kapazitaet_anzeigen")["tasten"][0]["taste"], "pfeil_rechts")

   def test_bezugsquellen_neu(self):
      alle = [(b.schluessel, e) for b in TD.alle()[0] + TD.handgeraete() for e in b.daten.get("bezugsquellen") or []]
      self.assertGreater(len(alle), 20)
      for s, e in alle:
         self.assertIn(e.get("dateityp"), TD.DATEITYPEN, (s, e["titel"]))
         self.assertTrue(e.get("titel_en"), (s, e["titel"]))
         self.assertEqual(e.get("geprueft"), "2026-12-31", (s, e["titel"]))    # Liste vom 26.12. ersetzt / replaced
      dl01 = [e for s, e in alle if s == "voltcraft-alc8500" and "000200850DL01" in e["url"]]
      self.assertEqual([e["dateityp"] for e in dl01], ["zip"])
      robbe = [e for s, e in alle if s == "robbe-alc8500-2"]
      self.assertEqual(len(robbe), 2)
      fw = [e for e in TD.beschreibung("robbe-alc8500-2").daten["firmware"]["bekannt"] if e["version"] == "2.08"]
      self.assertIn("angenommen", fw[0]["eignung"])
      self.assertNotIn("Mathias", fw[0]["eignung"])
      self.assertIn("2.04", [e["version"] for e in TD.beschreibung("alc8500-2").daten["firmware"]["bekannt"]])

   def test_alc7000_ausfuehrungen(self):
      au = {a["bestellnr"]: a.get("anbindung") for a in TD.beschreibung("alc7000").daten["ausfuehrungen"]}
      self.assertEqual(au["443-95 / 044395"], "steuern")
      self.assertEqual([k for k, v in au.items() if v == "keine"], ["422-51"])

   def test_abgleich_bei_ablegern(self):
      for s in ("voltcraft-alc8500", "robbe-alc8500-2", "alc8500-2"):
         f = FN.funktion(s, "abgleich")
         self.assertIsNotNone(f, s)
         self.assertTrue(FN.nur_am_geraet(s, "abgleich"), s)
         self.assertEqual(FN.klasse("abgleich"), FN.KLASSE_EINSTELLUNG)
         self.assertFalse(FN.fuer_lotse(s, "abgleich"), s)
      self.assertIn("angenommen", FN.funktion("robbe-alc8500-2", "abgleich")["quelle"])

   def test_opus_charge_test_offen(self):
      self.assertEqual(PN.endwert("opus-bt-c3100", "test"), "")

   def test_keine_pfade_und_pruefbilder(self):
      for p in glob.glob(os.path.join(TREIBER, "*.toml")):
         with open(p, encoding="utf-8") as d:
            t = d.read()
         for x in ("/Volumes", "displayvorlagen", ".jpg", "pruefbilder", "server2", "claudekommunikation"):
            self.assertNotIn(x, t, (os.path.basename(p), x))

   def test_pruefsumme_ohne_neue_abschnitte(self):
      b = TD.beschreibung("skyrc-mc3000")
      self.assertTrue(b.daten.get("frontplatte") and b.daten.get("anzeige") and b.daten.get("vertriebsnamen"))
      d = copy.deepcopy(b.daten)
      for k in ("frontplatte", "anzeige", "vertriebsnamen", "bezugsquellen", "funktionen", "firmware"):
         d.pop(k, None)
      self.assertEqual(S._kanonisch(b.daten), S._kanonisch(d))


class Format(unittest.TestCase):
   def test_erkennung_kopf_und_zeilen(self):
      ok = _anz(erkennung_kopf="Kopf", ansichten=[dict(kennung="v", erkennung_kopf="#1", zeilen=[
         dict(beschriftung="Volt:", bedeutung="spannung", einheiten=["V"])])])
      self.assertEqual(TD.pruefen(ok), [])
      self.assertTrue(TD.pruefen(_anz(ansichten=[dict(kennung="v")])))                       # ohne Erkennung
      self.assertTrue(TD.pruefen(_anz(ansichten=[dict(kennung="v", erkennung_kopf="#1",
                                                      zeilen=[dict(beschriftung="", bedeutung="spannung")])])))
      self.assertTrue(TD.pruefen(_anz(ansichten=[dict(kennung="v", erkennung_kopf="#1",
                                                      zeilen=[dict(beschriftung="X:", bedeutung="quatsch")])])))

   def test_kanal_an_feldern_und_marken(self):
      f = dict(kennung="u", bedeutung="spannung", schrift="7segment", pos=[0.1, 0.1, 0.3, 0.3])
      self.assertEqual(TD.pruefen(_basis(anzeige=dict(felder=[dict(f, kanal=4)]))), [])
      self.assertTrue(TD.pruefen(_basis(anzeige=dict(felder=[dict(f, kanal=5)]))))           # nur 4 Kanäle
      self.assertTrue(TD.pruefen(_basis(anzeige=dict(felder=[dict(f, kanal=True)]))))
      m = dict(kennung="m1", aufdruck="1", bedeutung="kanal", pos=[0.1, 0.1, 0.1, 0.1])
      self.assertEqual(TD.pruefen(_basis(anzeige=dict(marken=[dict(m, wert=1)]))), [])
      self.assertTrue(TD.pruefen(_basis(anzeige=dict(marken=[dict(m, wert=9)]))))
      self.assertTrue(TD.pruefen(_basis(anzeige=dict(marken=[dict(m, bedeutung="programm", wert=1)]))))

   def test_frontplatte_erben(self):
      basis = _basis(schluessel="b", frontplatte=dict(quelle="q", lizenz="CC0", tasten=[dict(kennung="a")]),
                     anzeige=dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="7segment",
                                                pos=[0.1, 0.1, 0.3, 0.3])]))
      self.assertIn("frontplatte", TD.zusammenfuehren(basis, dict(schluessel="k")))
      erg = TD.zusammenfuehren(basis, dict(schluessel="k", frontplatte_erben=False))
      self.assertNotIn("frontplatte", erg)
      self.assertNotIn("anzeige", erg)
      self.assertNotIn("frontplatte_erben", erg)

   def test_texte(self):
      for sp in ("de", "en"):
         self.assertIn("erkennung_kopf", TX.t("c_fmt094.p_ansicht_erkennung", sp, kennung="v"))
         self.assertTrue(TX.t("c_fn094.n_zustand_anzeigen", sp))


if __name__ == "__main__":
   unittest.main()
