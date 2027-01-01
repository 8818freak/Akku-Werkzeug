# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Merkmalskatalog – Katalog, Abschnitt [merkmale] in allen Treibern, Prüfer (unbekannte Schlüssel,
# ungültige Werte, fehlende Quelle), Vererbung über basiert_auf, Abfrage mit vorsichtigem Rückfall, Prüfsumme
# unverändert, Texte DE/EN, Schnittstelle nur ergänzt. Eigenes HOME (Scratch), keine Geräte.
# 0.9.4: feature catalogue – catalogue, [merkmale] in all drivers, checker, inheritance, query with cautious fallback,
# checksum unchanged, texts DE/EN, interface only extended. Own HOME (scratch), no devices.
import copy, hashlib, json, os, sys, tempfile, textwrap, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import merkmale as M, treiberdatei as T, texte as TX


def _kind(basis, merkmale_text=""):
   """Kind-Treiber als TOML-Text (basiert_auf) mit optionalem [merkmale]. / child driver text."""
   return textwrap.dedent('''\
      format = "akku-werkzeug-treiber"
      formatversion = 1
      basiert_auf = "%s"
      schluessel = "test-kind-094"
      name = "Testkind 0.9.4"
      ''' % basis) + merkmale_text


class Katalog(unittest.TestCase):
   def test_eintraege_und_texte(self):
      self.assertEqual(list(M.KATALOG)[0], "verpolschutz")            # erstes Merkmal / first feature
      v = M.KATALOG["verpolschutz"]
      self.assertTrue(v.sicherheitsrelevant)
      self.assertEqual((v.vorsichtig, v.art, v.je_kanal), (M.NEIN, M.EINGETRAGEN, True))
      for s, m in M.KATALOG.items():
         self.assertIn(m.typ, M.TYPEN, s)
         self.assertNotEqual(m.vorsichtig, M.UNBEKANNT, s)
         for k in ("merkmal." + s, "merkmal." + s + "_erklaerung"):
            self.assertTrue(TX.hat(k), k)
            self.assertNotEqual(TX.t(k, "de"), TX.t(k, "en"), k)
         for w in m.werte():
            self.assertTrue(TX.hat("merkmal_wert." + w), w)
         if m.art == M.ABGELEITET:
            self.assertIn(s, M.ABLEITUNGEN)
      self.assertEqual((TX.t("merkmal_wert.unbekannt", "de"), TX.t("merkmal_wert.unbekannt", "en")),
                       ("unbekannt", "unknown"))


class Treiber(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_jeder_treiber_hat_abschnitt(self):
      for datei in T.dateien_in(T.eingebaut_ordner()):
         d = T._roh_lesen(datei)
         self.assertIn("merkmale", d, datei)
         self.assertIsInstance(d["merkmale"], dict, datei)

   def test_eingebaute_ohne_hinweise_und_verpolschutz_vorsichtig(self):
      # 0.9.4 Schritt 2: Werte belegt (Einzelwerte: tests/test_verpol094.py). Kein Gerät hat ein wirksames „ja“;
      # jede bekannte Angabe trägt eine Quelle; Lücke nur, solange der Wert unbekannt ist.
      # step 2: values documented (details in test_verpol094); no device is effectively "yes"; known values have a source.
      bs, fehler = T.alle()
      self.assertEqual(fehler, [])
      self.assertGreaterEqual(len(bs), 14)
      for b in bs:
         self.assertEqual(b.merkmal_hinweise, [], b.schluessel)
         w = M.merkmal(b, "verpolschutz")
         self.assertEqual(w.wirksam, M.NEIN, b.schluessel)
         if w.bekannt:
            self.assertTrue(w.quelle, b.schluessel)
         # 0.9.4 Handeingabe: neue sicherheitsrelevante Merkmale (temperaturfuehler, verpolschutz_ri) dürfen eigene
         # Lücken haben; hier zählt nur der Verpolschutz. / new features may have own gaps; only polarity counts here.
         self.assertEqual("verpolschutz" in M.luecken(b), not w.bekannt, b.schluessel)

   def test_pruefsumme_unveraendert(self):
      # [merkmale] zählt nicht zur Treiber-Prüfsumme – Freigaben ungeprüfter Treiber bleiben gültig.
      from pyalc7t import sammlungen as S
      for b in T.alle()[0]:
         # 0.9.4 (Geräteentwürfe): [[funktionen]] und [frontplatte] ebenso / likewise [[funktionen]], [frontplatte]
         ohne = {x: w for x, w in b.daten.items()
                 if x not in ("basis", "firmware", "merkmale", "funktionen", "frontplatte",
                              # 0.9.4 (nach der Testfassung) / (after the test build)
                              "anzeige", "vertriebsnamen", "ausfuehrungen", "bezugsquellen")}
         # 0.9.4 (Programmnamen): Anzeigefelder in [[programme]] zählen ebenfalls nicht / display fields don't count
         from pyalc7t.programmnamen import ANZEIGEFELDER
         if "programme" in ohne:
            ohne["programme"] = [{f: v for f, v in p.items() if f not in ANZEIGEFELDER} for p in ohne["programme"]]
         t = json.dumps(json.loads(json.dumps(ohne, sort_keys=True, ensure_ascii=False, default=str)),
                        sort_keys=True, ensure_ascii=False, separators=(",", ":"))
         self.assertEqual(S.treiber_hash(b), hashlib.sha256(t.encode("utf-8")).hexdigest(), b.schluessel)
         b2 = copy.copy(b)
         b2.daten = dict(b.daten, merkmale={"verpolschutz": {"wert": "ja", "quelle": "x"}})
         self.assertEqual(S.treiber_hash(b), S.treiber_hash(b2), b.schluessel)

   def test_endstufe_abgeleitet_ohne_verhaltensaenderung(self):
      b = T.beschreibung("alc7000")
      self.assertEqual(b.endstufen, {1: 2, 2: 1})                     # Verhalten unverändert / behaviour unchanged
      self.assertEqual(M.merkmal(b, "gemeinsame_endstufe").wert, M.JA)
      self.assertEqual(M.merkmal(b, "gemeinsame_endstufe", 1).wert, M.JA)
      self.assertEqual(M.merkmal(b, "gemeinsame_endstufe", 3).wert, M.NEIN)
      self.assertEqual(M.merkmal("alc8500-2", "gemeinsame_endstufe").wert, M.NEIN)    # leere Liste / empty list
      w = M.merkmal("skyrc-mc3000", "gemeinsame_endstufe")                            # keine Angabe / not given
      self.assertEqual((w.wert, w.wirksam), (M.UNBEKANNT, M.JA))
      self.assertNotIn("gemeinsame_endstufe", M.luecken(b))           # abgeleitet: keine Lücke / derived: no gap


class Pruefer(unittest.TestCase):
   def test_gueltig_mit_quelle_und_kanal(self):
      erg, h = M.auswerten({"verpolschutz": {"wert": "ja", "quelle": "Anleitung Kap. 3", "seite": "12",
                                             "kanaele": {"3": "nein"}}})
      self.assertEqual(h, [])
      self.assertEqual(erg["verpolschutz"], dict(wert="ja", quelle="Anleitung Kap. 3", seite="12", kanaele={3: "nein"}))

   def test_kurzform(self):
      erg, h = M.auswerten({"verpolschutz": "nein"})
      self.assertEqual((h, erg["verpolschutz"]["wert"]), ([], "nein"))   # „nein“ braucht keine Quelle (vorsichtig)

   def test_fehler_werden_gemeldet_und_vorsichtig(self):
      erg, h = M.auswerten({"verpolschutz": {"wert": "vielleicht", "farbe": "rot"}, "gibtsnicht": "ja",
                            "gemeinsame_endstufe": "ja"})
      self.assertEqual(erg["verpolschutz"]["wert"], M.UNBEKANNT)
      texte = [str(x) for x in h]
      self.assertEqual(len(texte), 4, texte)
      self.assertTrue(any("gibtsnicht" in x for x in texte))           # unbekannter Schlüssel / unknown key
      self.assertTrue(any("vielleicht" in x for x in texte))           # ungültiger Wert / invalid value
      self.assertTrue(any("farbe" in x for x in texte))                # unbekanntes Feld / unknown field
      self.assertTrue(any("gemeinsame_endstufe" in x for x in texte))  # abgeleitet / derived
      # Meldungen sind Bausteine: englisch neu setzbar / messages are building blocks: rebuildable in English
      self.assertIn("unknown", h[0].text("en"))

   def test_ja_ohne_quelle_gilt_nicht(self):
      erg, h = M.auswerten({"verpolschutz": {"wert": "ja"}})
      self.assertEqual(erg["verpolschutz"]["wert"], M.UNBEKANNT)
      self.assertEqual(len(h), 1)
      erg, h = M.auswerten({"verpolschutz": {"wert": "nein", "kanaele": {"1": "ja", "x": "nein", "2": "kaputt"}}})
      self.assertEqual(erg["verpolschutz"]["kanaele"], {})
      self.assertEqual(len(h), 3)

   def test_abschnitt_keine_tabelle(self):
      erg, h = M.auswerten(["verpolschutz"])
      self.assertEqual((erg, len(h)), ({}, 1))
      self.assertEqual(M.auswerten(None), ({}, []))


class Abfrage(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_rueckfall_ohne_geraet(self):
      for g in (None, "", "gibt-es-nicht", {"treiber": "gibt-es-nicht"}, {}):
         w = M.merkmal(g, "verpolschutz")
         self.assertEqual((w.wert, w.wirksam), (M.UNBEKANNT, M.NEIN), g)
      self.assertEqual(M.wirksam({"treiber": "alc7000"}, "verpolschutz"), M.NEIN)
      with self.assertRaises(KeyError):
         M.merkmal("alc7000", "gibt-es-nicht")                          # Programmierfehler / programming error

   def test_kanalwert_und_rueckfall(self):
      b = copy.copy(T.beschreibung("alc7000"))
      b.merkmale, _ = M.auswerten({"verpolschutz": {"wert": "ja", "quelle": "Test", "kanaele": {"3": "nein"}}})
      self.assertEqual(M.merkmal(b, "verpolschutz").wirksam, M.JA)
      self.assertEqual(M.merkmal(b, "verpolschutz", 1).wirksam, M.JA)
      self.assertEqual(M.merkmal(b, "verpolschutz", 3).wirksam, M.NEIN)
      # 0.9.4 Handeingabe: weitere Merkmale können eigene Lücken haben / further features may have own gaps
      self.assertNotIn("verpolschutz", M.luecken(b))
      self.assertEqual(M.anzeige_zeilen(b, "de")[0], "Verpolschutz: ja (Quelle: Test)")
      self.assertEqual(M.anzeige_zeilen(b, "en")[0], "Reverse-polarity protection: yes (source: Test)")

   def test_luecke_je_kanal_vollstaendig(self):
      b = copy.copy(T.beschreibung("alc7000"))
      b.merkmale, h = M.auswerten({"verpolschutz": {"wert": "unbekannt", "quelle": "Test",
                                                    "kanaele": {"1": "ja", "2": "ja", "3": "nein", "4": "nein"}}})
      self.assertEqual(h, [])
      self.assertNotIn("verpolschutz", M.luecken(b))                     # 0.9.4: nur der Verpolschutz / only polarity
      self.assertEqual(M.merkmal(b, "verpolschutz").wirksam, M.NEIN)    # Gerät gesamt unbekannt / device unknown

   def test_api_liste(self):
      li = M.api_liste("alc7000", "en")
      self.assertEqual([x["schluessel"] for x in li], list(M.KATALOG))
      v = li[0]
      self.assertEqual((v["name"], v["wert"], v["wert_text"], v["wirksam"], v["sicherheitsrelevant"]),
                       ("Reverse-polarity protection", "nein", "no", "nein", True))    # 0.9.4: belegt / documented


class Vererbung(unittest.TestCase):
   def setUp(self):
      self.ordner = tempfile.mkdtemp(prefix="merkmale094_", dir=os.environ["HOME"])
      T.alle(True)

   def _laden(self, text):
      p = os.path.join(self.ordner, "kind.toml")
      with open(p, "w", encoding="utf-8") as f:
         f.write(text)
      return T.laden(p, True)

   def test_erbt_von_basis(self):
      b = self._laden(_kind("alc8500-2"))
      self.assertEqual(b.merkmale, T.beschreibung("alc8500-2").merkmale)

   def test_ersetzt_eintrag_ganz(self):
      # Basis mit Quelle, Kind ohne – die Quelle der Basis darf nicht zum Wert des Kindes gemischt werden.
      roh = {"basis-094": ("b.toml", {"schluessel": "basis-094",
                                      "merkmale": {"verpolschutz": {"wert": "nein", "quelle": "Basisanleitung",
                                                                    "seite": "7"}}})}
      d = T._aufloesen({"basiert_auf": "basis-094", "schluessel": "kind",
                        "merkmale": {"verpolschutz": {"wert": "ja"}}}, "k.toml", roh)
      self.assertEqual(d["merkmale"]["verpolschutz"], {"wert": "ja"})
      erg, h = M.auswerten(d["merkmale"])
      self.assertEqual(erg["verpolschutz"]["wert"], M.UNBEKANNT)       # „ja“ ohne eigene Quelle gilt nicht
      self.assertEqual(len(h), 1)

   def test_fehler_sperren_treiber_nicht(self):
      b = self._laden(_kind("alc8500-2", '[merkmale]\nverpolschutz = { wert = "jaa" }\nneu_ab_095 = "ja"\n'))
      self.assertEqual(M.merkmal(b, "verpolschutz").wirksam, M.NEIN)
      self.assertEqual(len(b.merkmal_hinweise), 2)

   def test_kanal_ueber_kanalzahl(self):
      b = self._laden(_kind("alc8500-2", '[merkmale]\nverpolschutz = { wert = "nein", kanaele = { 7 = "nein" } }\n'))
      self.assertEqual(len(b.merkmal_hinweise), 1)
      self.assertIn("7", str(b.merkmal_hinweise[0]))

   def test_export_aufgeloest_lesbar(self):
      b = T.beschreibung("voltcraft-alc8500")
      import tomllib
      d = tomllib.loads(T.export_text(b, aufloesen=True))
      self.assertEqual(d["merkmale"]["verpolschutz"]["wert"], "unbekannt")


class Schnittstelle(unittest.TestCase):
   """GET /api/v1/status: Feld „merkmale“ nur ergänzt, bisherige Felder unverändert.
   GET /api/v1/status: field "merkmale" only added, existing fields unchanged."""

   def test_status_mit_merkmalen(self):
      import urllib.request
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand()
      z.setzen([dict(id="g1", nr=1, name="Emu", modell="ALC 7000", treiber="alc7000", verbunden=True,
                     schreiben_freigegeben=True, kanaele=[])], {})
      srv = H.Server(z, dict(port=0, token="testtoken-094-merkmale", steuern=False, webseite=False, drucken=False))
      srv.starten()
      self.addCleanup(srv.stoppen)

      def hole(pfad):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer testtoken-094-merkmale")
         with urllib.request.urlopen(r, timeout=10) as a:
            return json.loads(a.read())
      g = hole("/api/v1/status")["geraete"][0]
      for feld in ("id", "name", "modell", "treiber", "verbunden", "kanaele"):
         self.assertIn(feld, g)
      self.assertEqual(g["merkmale"][0]["schluessel"], "verpolschutz")
      self.assertEqual(g["merkmale"][0]["name"], "Verpolschutz")
      g = hole("/api/v1/status?lang=en")["geraete"][0]
      self.assertEqual((g["merkmale"][0]["name"], g["merkmale"][0]["wert_text"]),
                       ("Reverse-polarity protection",                   # 0.9.4 Schritt 2: Wert je Treiber
                        M.merkmal(g["treiber"], "verpolschutz").wert_text("en")))  # step 2: value per driver


if __name__ == "__main__":
   unittest.main()
