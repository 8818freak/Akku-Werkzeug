# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (Schritt 2): Verpolschutz je Gerät belegt und Warntext geräteabhängig – Werte und Quellen der
# eingebauten Treiber, Warnstufen (mild nur bei belegtem „ja“), Texte DE/EN, Schnellstart-Hinweis folgt der
# Kanalwahl, Treiber-Prüfsummen unberührt. Eigenes HOME (Scratch), keine Geräte.
# 0.9.4 (step 2): reverse-polarity protection documented per device, device-dependent warning – driver values and
# sources, warning levels (mild only for a documented "yes"), texts DE/EN, Quick start note follows the channel
# selection, driver checksums untouched. Own HOME (scratch), no devices.
import copy, os, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import merkmale as M, treiberdatei as T, texte as TX

# Erwartete Angaben nach Durchsicht der Anleitungen (30.12.2026): (wert, Teil der Quelle oder None)
# expected values after reviewing the manuals: (value, part of the source or None)
ERWARTET = {
   "alc7000": (M.NEIN, "ALC 7000 Expert Bau- und Bedienungsanleitung"),
   "alc8500-2": (M.UNBEKANNT, "ALC 8500-2 Expert Bedienungsanleitung"),
   "alc8500": (M.UNBEKANNT, "ALC 8500 Expert Bedienungsanleitung"),
   "alc8000": (M.UNBEKANNT, "ALC 8000 Plus Bedienungsanleitung"),
   "alc5000": (M.UNBEKANNT, "ALC 5000 Mobile Bedienungsanleitung"),
   "alc3000": (M.UNBEKANNT, "ALC 3000 PC Bedienungsanleitung"),
   "robbe-alc8500-2": (M.UNBEKANNT, "robbe ALC 8500-2 Expert"),
   "voltcraft-alc8500": (M.UNBEKANNT, "Voltcraft ALC-8500 Expert"),
   "skyrc-mc3000": (M.NEIN, "SkyRC MC3000"),
   "alm-basis": (M.UNBEKANNT, None),
   "alm7004": (M.UNBEKANNT, None),
   "alm7006": (M.UNBEKANNT, None),
   "alm7010": (M.UNBEKANNT, "ALM 7010"),
   "alm9010": (M.UNBEKANNT, "ALM 9010 M"),
}


def _mit_ja(schluessel="alc8500-2", **kanaele):
   """Kopie eines eingebauten Treibers mit belegtem „ja“ (nur im Test). / copy with a documented "yes" (test only)."""
   b = copy.copy(T.beschreibung(schluessel))
   e = {"wert": "ja", "quelle": "Testanleitung", "seite": "7"}
   if kanaele:
      e["kanaele"] = {k.lstrip("k"): w for k, w in kanaele.items()}
   b.merkmale, h = M.auswerten({"verpolschutz": e})
   assert h == [], h
   return b


class Belege(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_alle_eingebauten_belegt(self):
      bs = {b.schluessel: b for b in T.alle()[0]}
      self.assertEqual(set(ERWARTET), set(bs))
      for s, (wert, quelle) in ERWARTET.items():
         w = M.merkmal(bs[s], "verpolschutz")
         self.assertEqual(w.wert, wert, s)
         self.assertEqual(w.wirksam, M.NEIN, s)                     # niemand mild / nobody mild
         if quelle:
            self.assertIn(quelle, w.quelle, s)
            self.assertTrue(w.seite, s)                              # Fundstelle mit Seite / with page
         else:
            self.assertEqual(w.quelle, "", s)

   def test_alc7000_alle_kanaele_nein(self):
      # Kanal 3 am 30.12.2026 bestätigt: übersteht keine Verpolung. / channel 3 confirmed: no protection.
      for k in (1, 2, 3, 4):
         self.assertEqual(M.merkmal("alc7000", "verpolschutz", k).wert, M.NEIN, k)

   def test_kinder_eigene_quelle(self):
      # robbe/Voltcraft ersetzen den geerbten Eintrag durch die eigene Anleitung. / own manual replaces the inherited one.
      self.assertNotEqual(M.merkmal("robbe-alc8500-2", "verpolschutz").quelle,
                          M.merkmal("alc8500-2", "verpolschutz").quelle)
      self.assertIn("2019-03", M.merkmal("voltcraft-alc8500", "verpolschutz").quelle)

   def test_pruefsumme_ohne_merkmale(self):
      from pyalc7t import sammlungen as S
      for b in T.alle()[0]:
         b2 = copy.copy(b)
         b2.daten = {x: w for x, w in b.daten.items() if x != "merkmale"}
         self.assertEqual(S.treiber_hash(b), S.treiber_hash(b2), b.schluessel)


class Warnstufen(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_stufen(self):
      self.assertEqual(M.verpol_stufe(None), M.VERPOL_ALLGEMEIN)
      self.assertEqual(M.verpol_stufe("gibt-es-nicht"), M.VERPOL_ALLGEMEIN)
      self.assertEqual(M.verpol_stufe("alc7000", 1), M.VERPOL_HART)
      self.assertEqual(M.verpol_stufe("alc7000", 3), M.VERPOL_HART)
      self.assertEqual(M.verpol_stufe("skyrc-mc3000", 2), M.VERPOL_HART)
      self.assertEqual(M.verpol_stufe("alc8500-2", 1), M.VERPOL_UNBELEGT)
      self.assertEqual(M.verpol_stufe({"treiber": "alm7010"}), M.VERPOL_UNBELEGT)

   def test_mild_nur_bei_belegtem_ja_und_je_kanal(self):
      b = _mit_ja(k3="nein")
      self.assertEqual(M.verpol_stufe(b, 1), M.VERPOL_MILD)
      self.assertEqual(M.verpol_stufe(b, 3), M.VERPOL_HART)
      # „ja“ ohne Quelle zählt nicht → unbelegt / "yes" without source does not count
      b2 = copy.copy(T.beschreibung("alc8500-2"))
      b2.merkmale, _ = M.auswerten({"verpolschutz": {"wert": "ja"}})
      self.assertEqual(M.verpol_stufe(b2, 1), M.VERPOL_UNBELEGT)

   def test_texte_de_en(self):
      t, deutlich = M.verpol_hinweis("alc7000", 1, "de")
      self.assertTrue(deutlich)
      self.assertIn("zerstört den Kanal sofort", t)
      self.assertIn("keinen Verpolschutz", t)
      t, deutlich = M.verpol_hinweis("alc7000", 1, "en")
      self.assertIn("destroys the channel immediately", t)
      t, deutlich = M.verpol_hinweis("alc8500-2", 2, "de")
      self.assertTrue(deutlich)
      self.assertIn("nicht belegt", t)
      t, deutlich = M.verpol_hinweis(_mit_ja(), 1, "de")
      self.assertFalse(deutlich)
      self.assertIn("Testanleitung, S. 7", t)
      self.assertNotIn("⚠", t)
      t, deutlich = M.verpol_hinweis(_mit_ja(), 1, "en")
      self.assertIn("Testanleitung", t)
      self.assertEqual(M.verpol_hinweis(None, None, "de"), (TX.t("c_akkudb.polung", "de"), True))
      for schl in ("c_verpol.mild", "c_verpol.hart", "c_verpol.unbelegt"):
         de, en = TX.beide(schl)
         self.assertNotEqual(de, schl)
         self.assertNotEqual(de, en, schl)
         self.assertNotIn("dass ", de)                                # alte Rechtschreibung / old spelling


class Schnellstart(unittest.TestCase):
   """Hinweis in der Schnellstart-Leiste folgt Gerät und Kanal. / Quick start note follows device and channel."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def _leiste(self, kanaele):
      from pyalc7t import akkudb
      alc = type("Alc", (), {})()
      alc.kanaele = kanaele
      return akkudb.Schnellstart(alc)

   def _kanal(self, b, nr, titel):
      geraet = type("G", (), {})()
      geraet.commobject = type("C", (), {})()
      geraet.commobject.b = b
      k = type("K", (), {})()
      k.alc7t, k.kanalnummer, k.titel = geraet, nr, titel
      return k

   def test_farbe_und_text_folgen_der_kanalwahl(self):
      T.alle(True)
      mild = _mit_ja("alc8500-2", k2="nein")
      s = self._leiste({1: self._kanal(mild, 1, "A1"), 2: self._kanal(mild, 2, "A2"),
                        11: self._kanal(T.beschreibung("alc7000"), 1, "B1")})
      self.assertIn("gray", s.polung.styleSheet())
      self.assertIn("Testanleitung", s.polung.text())
      s.kanal.setCurrentIndex(s.kanal.findData(2))
      self.assertIn("#c33", s.polung.styleSheet())
      s.kanal.setCurrentIndex(s.kanal.findData(11))
      self.assertIn("#c33", s.polung.styleSheet())
      self.assertEqual(s.polung.text(), M.verpol_hinweis("alc7000", 1)[0])

   def test_ohne_geraet_bisherige_warnung(self):
      s = self._leiste({})
      self.assertEqual(s.polung.text(), TX.t("c_akkudb.polung"))
      self.assertIn("#c33", s.polung.styleSheet())


if __name__ == "__main__":
   unittest.main()
