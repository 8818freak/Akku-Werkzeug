# -*- coding: utf-8 -*-
# Mac-App 0.9.4 (nach der Testfassung): Treiberformat Frontplatte mit Leuchten/Buchsen, [anzeige] mit Feldern, Marken,
# Ansichten und gilt_wenn, Klasse „Geräteeinstellung“, Vertriebsnamen, Ausführungen (ALC 7000 422-51 ohne RS-232 →
# Handeingabe), Firmware bekannt/abgedeckt/geprüft mit Warnhinweis, Bezugsquellen; Vererbung und Prüfsumme. Eigenes
# HOME (Scratch), keine Geräte, nichts wirkt nach außen (PYALC7T_TEST=1).
# 0.9.4 (after the test build): driver format front panel with LEDs/sockets, [anzeige] with fields, marks, views and
# gilt_wenn, class "device setting", sales names, versions (ALC 7000 422-51 without RS-232 → manual entry), firmware
# known/covered/checked with warning, sources; inheritance and checksum. Scratch HOME, no devices.
import copy, os, sys, tempfile, types, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PYALC7T_TEST"] = "1"

from pyalc7t import treiberdatei as TD, funktionen as FN, firmware as FW, texte as TX, sammlungen as S

QUELLE = os.path.join(os.path.dirname(HIER), "src", "pyalc7t")


def _basis(**kw):
   d = dict(format="akku-werkzeug-treiber", formatversion=1, schluessel="x", name="X", protokoll="keine",
            kanaele=dict(anzahl=2), programme=[dict(app="laden", name="Laden")])
   d.update(kw)
   return d


def _fp(**kw):
   fp = dict(quelle="eigene Nachzeichnung", lizenz="CC0", gehaeuse=dict(breite=100, hoehe=50),
             tasten=[dict(kennung="ok", aufdruck="OK/Menü ↑", form="kreis", pos=[10, 10, 8, 8])],
             leuchten=[dict(kennung="led_strom", aufdruck="Strom", farbe="gruen", pos=[30, 10, 3, 3])],
             buchsen=[dict(kennung="k1_plus", kanal=1, pol="plus", farbe="rot", pos=[50, 10, 9, 9]),
                      dict(kennung="k1_minus", kanal=1, pol="minus", farbe="schwarz", pos=[50, 25, 9, 9])])
   fp.update(kw)
   return fp


def _an(**kw):
   an = dict(art="segment", blasse_segmente=False, quelle="Foto",
             felder=[dict(kennung="strom", bedeutung="strom", schrift="7segment", stellen=4, einheiten=["mA"],
                          pos=[0.0, 0.0, 1.0, 0.9], gilt_wenn=dict(leuchte="led_strom", an=True)),
                     dict(kennung="strom", bedeutung="spannung", schrift="7segment", stellen=4, einheiten=["V"],
                          pos=[0.0, 0.0, 1.0, 0.9], gilt_wenn=dict(leuchte="led_strom", an=False))],
             marken=[dict(kennung="m_test", aufdruck="TEST", bedeutung="programm", wert="test",
                          pos=[0.1, 0.9, 0.2, 0.1])])
   an.update(kw)
   return an


class FrontplatteAnzeige(unittest.TestCase):
   def test_gueltig(self):
      d = _basis(frontplatte=_fp(), anzeige=_an(ansichten=[dict(kennung="menue", erkennung="Pfeil links oben",
                                                               felder=[dict(kennung="zeile", bedeutung="text",
                                                                            schrift="punktraster",
                                                                            pos=[0, 0, 1, 0.5])])]),
                 funktionen=[dict(schluessel="ri_messen", tasten=[dict(taste="ok")])])
      self.assertEqual(TD.pruefen(d), [])
      b = TD.Beschreibung(d, "x.toml")
      self.assertEqual([e["kennung"] for e in FN.buchsen(b, 1)], ["k1_plus", "k1_minus"])
      self.assertEqual(FN.buchsen(b, 2), [])
      self.assertEqual([e["kennung"] for e in FN.leuchten(b)], ["led_strom"])
      self.assertEqual(FN.anzeige(b)["felder"][0]["bedeutung"], "strom")

   def test_fehler_frontplatte(self):
      falsch = (
         (dict(tasten=[dict(kennung="OK/Menu", pos=[1, 1, 2, 2])]), "OK/Menu"),          # nicht ASCII klein
         (dict(leuchten=[dict(kennung="kanal 1", pos=[1, 1, 2, 2])]), "kanal 1"),
         (dict(leuchten=[dict(kennung="ok", pos=[1, 1, 2, 2])]), "doppelt"),             # wie Taste
         (dict(leuchten=[dict(kennung="l1", farbe="grün", pos=[1, 1, 2, 2])]), "grün"),
         (dict(leuchten=[dict(kennung="l1", form="stern", pos=[1, 1, 2, 2])]), "l1"),
         (dict(buchsen=[dict(kennung="b3", kanal=3, pol="plus", pos=[1, 1, 2, 2])]), "Kanal 3"),
         (dict(buchsen=[dict(kennung="b1", kanal=1, pol="Plus", pos=[1, 1, 2, 2])]), "Plus"),
         (dict(buchsen="b1"), "Liste"))
      for teil, wort in falsch:
         f = TD.pruefen(_basis(frontplatte=_fp(**teil)))
         self.assertTrue(f, teil)
         self.assertTrue(any(wort in x for x in f), (teil, f))

   def test_fehler_anzeige(self):
      falsch = (
         (dict(felder=[dict(kennung="u", bedeutung="volt", schrift="7segment", pos=[0, 0, 1, 1])]), "volt"),
         (dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="lcd", pos=[0, 0, 1, 1])]), "lcd"),
         (dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="text", pos=[0.5, 0, 0.7, 1])]), "pos"),
         (dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="text", pos=[10, 5, 30, 8])]), "pos"),
         (dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="text", pos=[0, 0, 1, 1],
                            einheit_pos=[0, 0, 2, 1])]), "einheit_pos"),
         (dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="text", pos=[0, 0, 1, 1], stellen=0)]),
          "stellen"),
         (dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="text", pos=[0, 0, 1, 1],
                            gilt_wenn=dict(leuchte="gibt_es_nicht", an=True))]), "gilt_wenn"),
         (dict(felder=[dict(kennung="u", bedeutung="spannung", schrift="text", pos=[0, 0, 1, 1]),
                       dict(kennung="u", bedeutung="strom", schrift="text", pos=[0, 0, 1, 1])]), "doppelt"),
         (dict(felder=[], marken=[], ansichten=[dict(kennung="a")]), "Erkennungsmerkmal"),
         (dict(felder=[], marken=[]), "weder"),
         (dict(blasse_segmente="ja"), "blasse_segmente"))
      for teil, wort in falsch:
         f = TD.pruefen(_basis(frontplatte=_fp(), anzeige=_an(**teil)))
         self.assertTrue(any(wort in x for x in f), (teil, f))
      # gilt_wenn ohne Frontplatte: keine Leuchte da / without a front panel there is no LED
      self.assertTrue(TD.pruefen(_basis(anzeige=_an())))
      self.assertEqual(TD.pruefen(_basis(anzeige=_an(felder=[dict(kennung="u", bedeutung="spannung", schrift="text",
                                                                    pos=[0, 0, 1, 1])]))), [])

   def test_schaechte(self):
      ok = _fp(buchsen=[], schaechte=[dict(kennung="s1", kanal=1, form="rund_aa", pos=[10, 30, 15, 52], laenge=51,
                                           breite=14.5),
                                      dict(kennung="s1b", kanal=1, form="9v_block", pos=[30, 30, 27, 49]),
                                      dict(kennung="s2", kanal=2, form="universal", pos=[60, 30, 22, 70])])
      d = _basis(frontplatte=ok)
      self.assertEqual(TD.pruefen(d), [])
      b = TD.Beschreibung(d, "x.toml")
      self.assertEqual([e["kennung"] for e in FN.schaechte(b, 1)], ["s1", "s1b"])
      self.assertEqual(len(FN.schaechte(b)), 3)
      falsch = ((dict(kennung="s1", kanal=3, form="rund_aa", pos=[1, 1, 2, 2]), "Kanal 3"),
                (dict(kennung="s1", kanal=1, form="AA", pos=[1, 1, 2, 2]), "AA"),
                (dict(kennung="s1", kanal=1, form="rund_aa"), "s1"),
                (dict(kennung="s1", kanal=1, form="rund_aa", pos=[1, 1, 2, 2], laenge=0), "laenge"),
                (dict(kennung="Schacht 1", kanal=1, form="rund_aa", pos=[1, 1, 2, 2]), "Schacht 1"),
                (dict(kennung="ok", kanal=1, form="rund_aa", pos=[1, 1, 2, 2]), "doppelt"))
      for e, wort in falsch:
         f = TD.pruefen(_basis(frontplatte=_fp(schaechte=[e])))
         self.assertTrue(any(wort in x for x in f), (e, f))

   def test_bedienschritt_mit_kennung(self):
      d = _basis(frontplatte=_fp(), funktionen=[dict(schluessel="ri_messen", tasten=[dict(taste="OK/Menu")])])
      self.assertTrue(any("OK/Menu" in x for x in TD.pruefen(d)))

   def test_entwuerfe_uebernommen(self):
      for s in ("alc7000", "alc8500-2"):
         fp, an = FN.frontplatte(s), FN.anzeige(s)
         self.assertEqual(fp["lizenz"], "CC0", s)
         self.assertTrue(fp["leuchten"] and fp["buchsen"] and an["felder"] and an["marken"], s)
         self.assertEqual(len(FN.buchsen(s)), 8, s)
         for e in fp["tasten"] + fp["leuchten"] + fp["buchsen"] + an["felder"] + an["marken"]:
            self.assertTrue(FN._kennung(e["kennung"]), (s, e["kennung"]))
      self.assertEqual(FN.frontplatte("alc7000")["gehaeuse"], {"breite": 272, "hoehe": 92})
      self.assertIn("drehgeber", [t["kennung"] for t in FN.frontplatte("alc8500-2")["tasten"]])
      self.assertEqual([t["taste"] for t in FN.funktion("alc8500-2", "ri_messen")["tasten"]][:2],
                       ["ok_menu", "drehgeber"])
      # Prüfbilder (Fotos) gehören nie ins Paket / test photos never go into the package
      for wurzel, _o, dateien in os.walk(QUELLE):
         self.assertFalse([x for x in dateien if "pruefbild" in x], wurzel)
      for b in TD.alle(True)[0] + TD.handgeraete():
         self.assertNotIn("pruefbilder", b.daten.get("anzeige") or {}, b.schluessel)


class Vererbung(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      TD.alle(True)

   def test_ableger_erben(self):
      for s in ("voltcraft-alc8500", "robbe-alc8500-2"):
         self.assertEqual(FN.frontplatte(s), FN.frontplatte("alc8500-2"), s)
         self.assertEqual(FN.anzeige(s), FN.anzeige("alc8500-2"), s)
         self.assertEqual(FW.daten(TD.beschreibung(s))["abgedeckt"], FW.daten(TD.beschreibung("alc8500-2"))["abgedeckt"])

   def test_eigene_angabe_ersetzt_ganz(self):
      basis = _basis(frontplatte=_fp(), anzeige=_an())
      kind = dict(frontplatte=dict(quelle="q", lizenz="CC0", tasten=[dict(kennung="enter")]))
      erg = TD.zusammenfuehren(basis, kind)
      self.assertEqual(erg["frontplatte"], kind["frontplatte"])            # nicht gemischt / not mixed
      self.assertNotIn("leuchten", erg["frontplatte"])
      self.assertEqual(erg["anzeige"], basis["anzeige"])                   # geerbt / inherited
      # andere Kanalzahl ohne eigene Angabe → beide entfallen / other channel count → both dropped
      erg = TD.zusammenfuehren(basis, dict(kanaele=dict(anzahl=1)))
      self.assertNotIn("frontplatte", erg)
      self.assertNotIn("anzeige", erg)
      erg = TD.zusammenfuehren(basis, dict(kanaele=dict(anzahl=2)))
      self.assertIn("frontplatte", erg)


class Geraeteeinstellung(unittest.TestCase):
   def test_klasse(self):
      for s in FN.GERAETEEINSTELLUNGEN:
         self.assertTrue(FN.bekannt(s), s)
         self.assertEqual(FN.klasse(s), FN.KLASSE_EINSTELLUNG, s)
         de, en = FN.neutral(s, "de"), FN.neutral(s, "en")
         self.assertTrue(de and en and de != s and de != en, s)
      self.assertEqual(FN.klasse("laden"), FN.KLASSE_PROGRAMM)
      self.assertEqual(FN.klasse("ri_messen"), FN.KLASSE_MESSUNG)
      self.assertEqual(FN.klasse("zukunft"), FN.KLASSE_UNBEKANNT)
      d = _basis(funktionen=[dict(schluessel="abgleich", nur_am_geraet=True)])
      b = TD.Beschreibung(d, "x.toml")
      self.assertFalse(FN.fuer_lotse(b, "abgleich"))                       # nie für den Lotsen / never for the pilot
      TD.alle(True)
      for s in ("abgleich", "anzeigekanal_waehlen", "einstellungen_anzeigen"):
         e = FN.funktion("alc7000", s)
         self.assertTrue(e["nur_am_geraet"] and e["klasse"] == FN.KLASSE_EINSTELLUNG, s)
         self.assertFalse(FN.fuer_lotse("alc7000", s), s)
      self.assertFalse(FN.fuer_lotse("alc8500-2", "lagerspannung_einstellen"))
      from pyalc7t import handeingabe as H
      self.assertEqual(H.geraete_mit_funktion("abgleich"), [])


class NamenFirmware(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      TD.alle(True)

   def test_pruefung(self):
      ok = _basis(vertriebsnamen=[dict(name="A", hersteller="B", bestellnr="1", quelle="Heft")],
                  ausfuehrungen=[dict(name="ohne Port", bestellnr="12-3", anbindung="keine", hinweis="nur Hand")],
                  bezugsquellen=[dict(titel="Anleitung", url="https://example.invalid/a.pdf", art="anleitung",
                                      geprueft="2026-12-31"),
                                 dict(titel="Software", url="https://example.invalid/s.zip", art="software",
                                      geprueft=False)],
                  firmware=dict(bekannt=[dict(version="1.02", datum="2009-05", neu="x", neu_en="y", quelle="q")],
                                abgedeckt="1.00 bis 1.05", geprueft=["1.02"]))
      self.assertEqual(TD.pruefen(ok), [])
      falsch = (dict(vertriebsnamen=[dict(hersteller="B")]),
                dict(vertriebsnamen="A"),
                dict(ausfuehrungen=[dict(name="x", anbindung="ja")]),
                dict(ausfuehrungen=[dict(name="x", anbindung="keine")]),                   # ohne bestellnr
                dict(ausfuehrungen=[dict(name="x", bestellnr="1"), dict(name="y", bestellnr="1")]),
                dict(bezugsquellen=[dict(titel="x", url="http://a", art="anleitung")]),
                dict(bezugsquellen=[dict(titel="x", url="https://a", art="handbuch")]),
                dict(bezugsquellen=[dict(titel="x", url="https://a", art="anleitung", geprueft="gestern")]),
                dict(firmware=dict(bekannt=[dict(version="neu", quelle="q")])),
                dict(firmware=dict(bekannt=[dict(version="1.0")])),
                dict(firmware=dict(bekannt=[dict(version="1.0", quelle="q", datum="31.12.2026")])),
                dict(firmware=dict(abgedeckt="alle")),
                dict(firmware=dict(geprueft="1.6")))
      for kw in falsch:
         self.assertEqual(len(TD.pruefen(_basis(**kw))), 1, kw)

   def test_daten_uebernommen(self):
      from pyalc7t import unterlagen as U
      g = U.geraeteinfo("alc7000", "de")
      self.assertEqual([v["bestellnr"] for v in g["vertriebsnamen"]], ["422-51", "422-52", "386-21 / 038621",
                                                                      "443-95 / 044395"])
      self.assertEqual(g["firmware"]["geprueft"], ["1.6"])
      self.assertEqual(g["ausfuehrungen"][0]["anbindung"], "keine")
      g = U.geraeteinfo("alc8500-2", "en")
      self.assertEqual(len(g["firmware"]["bekannt"]), 11)          # Runde 2: + 2.04 (Nutzerbericht) / round 2: + 2.04
      self.assertEqual(g["firmware"]["bekannt"][-1]["datum"], "2017-03-29")
      self.assertIn("NiZn", g["firmware"]["bekannt"][-1]["neu"])
      self.assertTrue(g["firmware"]["abgedeckt"].startswith("according"))
      self.assertEqual(g["firmware"]["geprueft_text"], TX.t("c_fmt094.keine_geprueft", "en"))
      self.assertTrue(all(q["url"].startswith("https://") for q in g["bezugsquellen"]))
      # Runde 2: neu geprüfte Listen (Zwilling Nr. 238); robbe mit Reichelt-Anleitung und ELV-Firmware als Quelle
      # round 2: rechecked lists; robbe with the Reichelt manual and ELV firmware as a source
      self.assertEqual([q["art"] for q in U.geraeteinfo("voltcraft-alc8500")["bezugsquellen"]],
                       ["anleitung", "anleitung", "anleitung", "software"])
      self.assertEqual([q["art"] for q in U.geraeteinfo("robbe-alc8500-2")["bezugsquellen"]], ["anleitung", "firmware"])
      self.assertEqual([v["bestellnr"] for v in U.geraeteinfo("robbe-alc8500-2")["vertriebsnamen"]], ["8481"])
      h = U.html_text("alc8500-2", "de")
      for w in ("Vertriebsnamen", "Bezugsquellen", "2.08", "Vom Treiber abgedeckt"):
         self.assertIn(w, h)
      a = U.api("alc7000", "en")
      self.assertIn("dokumente", a)                                      # bestehende Felder bleiben / fields stay
      self.assertEqual(a["geraeteinfo_titel"]["vertriebsnamen"], "Sales names")
      self.assertEqual(U.geraeteinfo("gibt-es-nicht")["vertriebsnamen"], [])

   def test_robbe_oem_und_ab_firmware(self):
      from pyalc7t import unterlagen as U
      for s in ("alc8500-2", "voltcraft-alc8500", "robbe-alc8500-2"):
         self.assertTrue(FN.verfuegbar(s, "lagern", "FW h2.08, Serien-Nr. 1"), s)
         self.assertFalse(FN.verfuegbar(s, "lagern", "h2.07"), s)
         self.assertFalse(FN.verfuegbar(s, "lagern", "h1.05"), s)
         self.assertFalse(FN.verfuegbar(s, "lagern"), s)                   # Firmware unbekannt / unknown
         self.assertFalse(FN.fuer_lotse(s, "lagern", "liion"), s)           # ohne Meldung nie / never unreported
         self.assertTrue(FN.fuer_lotse(s, "lagern", "liion", "h2.08"), s)
         self.assertFalse(FN.fuer_lotse(s, "lagern", "liion", "h2.07"), s)
         self.assertTrue(FN.nur_am_geraet(s, "lagerspannung_einstellen"), s)
      self.assertTrue(FN.verfuegbar("alc8500-2", "ri_messen", "h1.05"))    # ohne ab_firmware / without
      self.assertTrue(FN.fuer_lotse("alc8500-2", "ri_messen"))
      ok = _basis(firmware=dict(eignung="nur Ausführung -2", eignung_en="only version -2",
                                bekannt=[dict(version="1.0", quelle="q", eignung="nicht für Bausatz")]))
      self.assertEqual(TD.pruefen(ok), [])
      self.assertEqual(len(TD.pruefen(_basis(firmware=dict(eignung=3)))), 1)
      self.assertEqual(len(TD.pruefen(_basis(firmware=dict(bekannt=[dict(version="1.0", quelle="q", eignung=[])])))), 1)
      self.assertFalse(FN.verfuegbar("alc7000", "lagern", "V1.6"))
      g = U.geraeteinfo("robbe-alc8500-2", "de")
      self.assertIn("2.08", [v["version"] for v in g["firmware"]["bekannt"]])
      self.assertEqual(g["firmware"]["oem_hinweis"], TX.t("c_fmt094.oem_annahme", "de"))
      self.assertIn("Gleichheit", U.html_text("robbe-alc8500-2", "de"))
      self.assertEqual(U.geraeteinfo("alc8500-2")["firmware"]["oem_hinweis"], "")
      self.assertIsNone(FW.abdeckung_fuer("robbe-alc8500-2", "h2.08"))      # keine Warnung / no warning
      self.assertTrue(any("ab_firmware" in x for x in TD.pruefen(_basis(funktionen=[dict(schluessel="lagern",
                                                                                       ab_firmware="neu")]))))

   def test_bezugsquellen_inhalt(self):
      sys.path.insert(0, os.path.join(os.path.dirname(HIER), "werkzeuge"))
      import bezugsquellen_pruefen as BQ
      fehlerseite = b"<!DOCTYPE html><html><head><title>404 - Seite nicht gefunden | ELV</title></head><body>x</body>"
      self.assertFalse(BQ.inhalt_passt("pdf", fehlerseite, "text/html"))   # 200 mit Fehlerseite / 200 with error page
      self.assertFalse(BQ.inhalt_passt("zip", fehlerseite, "application/zip"))
      self.assertFalse(BQ.inhalt_passt("html", fehlerseite, "text/html"))
      self.assertFalse(BQ.inhalt_passt(None, fehlerseite, "text/html"))
      self.assertTrue(BQ.inhalt_passt("pdf", b"%PDF-1.4\n...", "application/octet-stream"))
      self.assertTrue(BQ.inhalt_passt("zip", b"PK\x03\x04....", ""))
      self.assertTrue(BQ.inhalt_passt("html", b"<!doctype html><html><title>ALC 8500-2</title>", "text/html"))
      self.assertEqual(len(TD.pruefen(_basis(bezugsquellen=[dict(titel="x", url="https://a", art="anleitung",
                                                                 dateityp="docx")]))), 1)
      # Runde 2: alle Bezugsquellen mit dateityp (Zwilling Nr. 238) / round 2: every source has a file type
      self.assertEqual(sorted({e.get("dateityp") for _s, e in BQ.quellen()}), ["pdf", "zip"])

   def test_abdeckung(self):
      self.assertTrue(FW.abgedeckt(TD.beschreibung("alc7000"), "V1.6"))
      self.assertIsNone(FW.abdeckung_fuer("alc7000", "V1.6"))
      h = FW.abdeckung_fuer("alc7000", "V1.7", "en")
      self.assertEqual((h["art"], h["gemeldet"]), ("nicht_abgedeckt", "1.7"))
      self.assertIn("blocks nothing", h["text"])
      self.assertIsNone(FW.abdeckung_fuer("alc8500-2", "h2.08"))
      self.assertIsNone(FW.abdeckung_fuer("alc8500-2", "FW h2.01, Serien-Nr. 1"))
      self.assertEqual(FW.abdeckung_fuer("robbe-alc8500-2", "h1.05")["art"], "nicht_abgedeckt")
      self.assertEqual(FW.abdeckung_fuer("alc7000", "1.06")["art"], "unklar")       # 1.06 gegen 1.6 / vs. 1.6
      self.assertIsNone(FW.abdeckung_fuer("alc3000", "2.04"))                        # ohne abgedeckt / none given
      self.assertEqual(FW.abgedeckt_bereiche(dict(abgedeckt="1.0; 2.01 bis 2.08, 3.0–3.2")),
                       [("1.0", "1.0"), ("2.01", "2.08"), ("3.0", "3.2")])
      # nur Hinweis: Schreibfreigabe und Rückfrage unverändert / notice only: write release unchanged
      self.assertFalse(FW.neuer_als_bekannt(TD.beschreibung("alc7000"), "V1.7"))
      from pyalc7t import geraetemerker as GM
      self.assertIsNone(GM.anzeige_felder("gibt-es-nicht", "de")["firmware_abdeckung"])

   def test_abdeckung_im_geraetekopf(self):
      from PySide6 import QtWidgets
      QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
      from pyalc7t import geraet as G
      b = TD.beschreibung("alc7000")
      g = types.SimpleNamespace(version="V1.7", commobject=types.SimpleNamespace(b=b), info=None)
      self.assertIn(TX.t("c_fmt094.fw_titel"), G.Geraet._firmware_hinweis_html(g))
      g.version = "V1.6"
      self.assertEqual(G.Geraet._firmware_hinweis_html(g), "")


class Ausfuehrung(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from pyalc7t import akkudb as A, handeingabe as H
      cls.alt = A.DBPFAD
      A.DBPFAD = os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "ausfuehrung.sqlite")
      with A.db() as c:
         c.execute("INSERT INTO vorlagen(id,name,akkutyp,zellen,cnenn,ilad,ientl,bauform) "
                   "VALUES(1,'Mignon',3,1,2.0,1.0,0.4,'AA (Mignon)')")
         c.execute("INSERT INTO akkus(nummer,bezeichnung,vorlage_id) VALUES('71','A71',1)")
      TD.alle(True)
      for t in list(H.eigene_handgeraete()):
         H.eigenes_setzen(t, False)

   @classmethod
   def tearDownClass(cls):
      from pyalc7t import akkudb as A, handeingabe as H
      H.eigenes_setzen("alc7000-422-51", False)
      A.DBPFAD = cls.alt

   def test_ohne_rs232_nur_handeingabe(self):
      from pyalc7t import merkmale as M, handeingabe as H
      b = TD.beschreibung("alc7000-422-51")
      self.assertIsNotNone(b)
      self.assertTrue(b.ohne_protokoll)
      self.assertFalse(M.angebunden(b))
      self.assertEqual(M.merkmal(b, "pc_schnittstelle").wert, M.NEIN)
      for k in ("saetze", "parameter", "varianten", "emulator", "pruefung", "erkennung", "schnittstelle"):
         self.assertNotIn(k, b.daten, k)
      self.assertEqual([p["app"] for p in b.programme], [p["app"] for p in TD.beschreibung("alc7000").programme])
      self.assertNotIn(b.schluessel, [x.schluessel for x in TD.alle()[0]])     # nie verbindbar / never connectable
      self.assertIn(b.schluessel, [x.schluessel for x in TD.handgeraete()])
      self.assertTrue(M.angebunden("alc7000"))                                  # Treiber selbst unverändert
      self.assertEqual(H.geraet_name(b), TX.t("c_fmt094.ausfuehrung_name", name="ELV ALC 7000 Expert",
                                              bestellnr="422-51"))
      self.assertIn("RS-232", H.geraet_hinweis(b, "de"))
      self.assertIn("RS-232", H.geraet_hinweis(b, "en"))
      H.eigenes_setzen("alc7000-422-51")
      v = H.lotse_vorschlag("71", "alc7000-422-51", "messen", sprache="de")
      self.assertTrue(v["ok"], v)
      self.assertIn("alc7000-422-51", [g["treiber"] for g in H.geraete_mit_funktion("test")])
      self.assertFalse(next(g for g in H.geraete_mit_funktion("test") if g["treiber"] == "alc7000-422-51")["angebunden"])

   def test_pruefsumme(self):
      bs = {b.schluessel: b for b in TD.alle()[0]}
      for s in ("alc7000", "alc8500-2", "voltcraft-alc8500", "robbe-alc8500-2"):
         b = bs[s]
         b2 = copy.copy(b)
         b2.daten = {k: w for k, w in b.daten.items() if k not in ("anzeige", "vertriebsnamen", "ausfuehrungen",
                                                                   "bezugsquellen", "frontplatte")}
         self.assertEqual(S.treiber_hash(b), S.treiber_hash(b2), s)
      self.assertEqual(S.AUSSERHALB_PRUEFSUMME[-4:], ("anzeige", "vertriebsnamen", "ausfuehrungen", "bezugsquellen"))


class KachelProgrammname(unittest.TestCase):
   """Befund aus der Testfassung: lange neutrale Namen („Entladen und laden“) stapelten die Spalten „Eingestellt“/
   „Gemessen“ (Knöpfe unter dem Fensterrand) und wurden vorn abgeschnitten („aden und laden“). Jetzt: Kurzname im Feld,
   voller Name im Tooltip, Breite unabhängig vom Programm, nie gestapelt, nichts vorn abgeschnitten.
   Finding from the test build: long neutral names stacked the columns and were cut at the start. Now: short name in the
   field, full name in the tooltip, width independent of the program, never stacked, nothing cut at the start."""

   @classmethod
   def setUpClass(cls):
      from PySide6 import QtWidgets
      cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

   def tearDown(self):
      TX.sprache_setzen("de")

   def test_alle_namen_de_en(self):
      from pyalc7t import kachel, programmnamen as PN
      from pyalc7t.alccore import PROG_LADEN, dict_programme, PROG_UNKNOWN
      sys.path.insert(0, HIER)
      import test_endstufe0931 as E
      progs = [PN.PROG[s] for s in PN.REIHENFOLGE if PN.PROG.get(s) in dict_programme and PN.PROG[s] != PROG_UNKNOWN]
      self.assertGreaterEqual(len(progs), 6)
      for sp in ("de", "en"):
         TX.sprache_setzen(sp)
         breiten = {}
         for p in progs:
            kan = {k: E.kanal(k, progr=p) for k in (1, 2, 3, 4)}
            E.geraet(kan)
            t = kachel.Kachel(kan[2])
            t._refresh()
            breit, schmal = t._breiten()
            breiten[p] = breit
            rand = t._rand()
            t.resize(breit + rand, max(t.sizeHint().height(), t.minimumSizeHint().height()))
            t.show(); self.app.processEvents()
            self.assertFalse(t._schmal, (sp, p))                        # Spalten nie gestapelt / never stacked
            for k in (t.start, t.stopp, t.konfig, t.akkuknopf, t.kurven):
               r = kachel.QtCore.QRect(k.mapTo(t, kachel.QtCore.QPoint(0, 0)), k.size())
               self.assertTrue(t.rect().contains(r), (sp, p, k.text(), r, t.rect()))
            w = t.wl[0]
            kurz, voll = PN.kurzname(p, sp), PN.neutral(p, sp)
            self.assertEqual(w.text(), kurz, (sp, p))
            sichtbar = w.fontMetrics().elidedText(kurz, kachel.QtCore.Qt.ElideRight, w.contentsRect().width())
            self.assertEqual(sichtbar, kurz, (sp, p, sichtbar))         # Kurzname paßt ganz / short name fits
            if kurz != voll:
               self.assertEqual(w.toolTip(), voll, (sp, p))
            t.hide(); t.deleteLater()
         # Breite hängt nicht vom Programm ab (wie 0.9.3.1) / width independent of the program
         self.assertEqual(len(set(breiten.values())), 1, (sp, breiten))
      self.assertEqual(PN.kurzname(PROG_LADEN, "de"), "Laden")
      self.assertEqual(PN.schluessel("Entl./Laden"), "entladen_laden")

   def test_kurzlabel_kuerzt_am_ende(self):
      from pyalc7t import kachel
      w = kachel._KurzLabel("")
      w.setMinimumWidth(40); w.resize(40, 20)
      w.setText("Entladen und laden")
      self.assertEqual(w.minimumSizeHint().width(), 40)
      self.assertEqual(w.sizeHint().width(), 40)
      self.assertEqual(w.toolTip(), "Entladen und laden")


if __name__ == "__main__":
   unittest.main()
