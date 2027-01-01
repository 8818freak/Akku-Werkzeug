# -*- coding: utf-8 -*-
# Mac-App 0.9.4: herstellerneutrale Programmnamen – Katalog DE/EN, Treiberfelder (geraetename, beschreibung,
# beschreibung_en, endwert, quelle) in allen Treibern, Vererbung, Prüfsumme unverändert, alte gespeicherte Namen,
# Schnittstelle nur ergänzt. Eigenes HOME (Scratch), keine Geräte.
# 0.9.4: manufacturer-neutral program names – catalogue DE/EN, driver fields in all drivers, inheritance, checksum
# unchanged, old stored names, interface only extended. Own HOME (scratch), no devices.
import copy, json, os, sys, unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import programmnamen as P, treiberdatei as T, texte as TX
from pyalc7t.alccore import (PROG_LADEN, PROG_ENTLADEN, PROG_ENTLADEN_LADEN, PROG_TEST, PROG_REFRESH, PROG_ZYKLISCH,
                             PROG_WARTUNG, PROG_FORMIEREN, PROG_LAGERN, dict_programme)

# Prüfsummen aller eingebauten Treiber vor 0.9.4-Programmnamen (Stand Schritt 2) – müssen gleich bleiben
# checksums of all built-in drivers before the 0.9.4 program names (state after step 2) – must stay the same
HASH_VORHER = {
   "alc3000": "505b49119b79d22899cc6367f2381904efb2a7f1f9c2f2719cf4ffb2870c4d69",   # 0.9.4: schreibbar_wenn_roh (LowBat) / LowBat lock
   "alc5000": "467df1b9a6c796bb4bbb2865aaa0dc2fbd121b909d846a967c78d9612feedfab",   # 0.9.4: schreibbar_wenn_roh (LowBat) / LowBat lock
   "alc7000": "bb5761a9739034eb7bb9b73594f7c55f60b23b1a6c3d75ba2cf41dba525dcfd5",
   "alc8000": "ded0be80da4f624ad47d5d69be4e468b8caf35dda687244a51cf0ebbcd623418",
   "alc8500-2": "f224143d377c9a9bd3749cc2d1906321160c3e17e20f76e201035057f8e1c430",
   "alc8500": "94ec092e8c3d99723b0ad93ceb8034cc6b79a869d74e1a43c9081471beffa8cf",
   "alm-basis": "7f92b8e53a1079ce81371476464142feb550c13e8649b94a807849b323efeca5",
   "alm7004": "a2eed5ce43fd2791a0e2666fc63b19654e515ee9b2bdaa7aeb82c93b0b76b1c0",
   "alm7006": "89913429f5d7c49ff7c6cc167fbee89e4e5ef96b7da8a002168d5c045146a403",
   "alm7010": "298e0065539265c10cda45a770a4d50f1a87066490ade2e09444db06480a93de",
   "alm9010": "6a5f80fa75562caec2109fcb6563f6f7bcd3187679c32f5721c9d6bb59720914",
   "robbe-alc8500-2": "c198bf3b44dec5950ddde429646f89fa35a7a62aa9db5dda2ca73503c4020664",
   "skyrc-mc3000": "a94cdd2ab5c39936bef62fc55dfb6e4a745d858a02133721e53b59e3b5c6496c",
   "voltcraft-alc8500": "6794cbfba0c98dbc8cda9ea42cad4007e90649bdc3e628cfab2cf5ac4b8f553e",
}


def _lies(pfad):
   """Datei als Text lesen. / read a file as text."""
   with open(pfad, encoding="utf-8") as f:
      return f.read()


class Katalog(unittest.TestCase):
   def test_alle_programme_haben_namen_de_en(self):
      self.assertEqual(set(P.SCHLUESSEL.values()), set(T.PROGRAMM_APP))          # gleiche Schlüssel / same keys
      for s in P.SCHLUESSEL.values():
         for k in ("c_prog094.n_" + s, "c_prog094.i_" + s):
            self.assertTrue(TX.hat(k), k)
            self.assertTrue(TX.t(k, "de") and TX.t(k, "en"), k)
      self.assertEqual(P.neutral(PROG_TEST, "de"), "Kapazität messen")
      self.assertEqual(P.neutral(PROG_TEST, "en"), "Measure capacity")
      self.assertEqual(P.neutral(PROG_ENTLADEN_LADEN, "de"), "Entladen und laden")
      self.assertEqual(len({P.neutral(s, "de") for s in P.SCHLUESSEL.values()}), len(P.SCHLUESSEL))  # eindeutig


class Treiber(unittest.TestCase):
   def test_jeder_treiber_jedes_programm_belegt(self):
      for b in T.alle()[0]:
         self.assertEqual(P.pruefen(b.daten), [], b.schluessel)
         for p in b.programme:
            self.assertTrue(p.get("geraetename"), (b.schluessel, p["app"]))
            self.assertTrue(p.get("beschreibung") and p.get("beschreibung_en"), (b.schluessel, p["app"]))
            self.assertTrue(p.get("quelle"), (b.schluessel, p["app"]))
            self.assertIn(p.get("endwert", P.ENDWERT_GELADEN), P.ENDWERTE, (b.schluessel, p["app"]))

   def test_anzeige_mit_geraetenamen(self):
      sky = T.beschreibung("skyrc-mc3000")
      self.assertEqual(P.anzeige(sky, PROG_TEST, "de"), "Kapazität messen (am Gerät: Refresh)")
      self.assertEqual(P.anzeige(sky, PROG_TEST, "en"), "Measure capacity (on the device: Refresh)")
      self.assertEqual(P.anzeige("alc8500-2", PROG_REFRESH, "de"), "Auffrischen (am Gerät: Refresh)")
      self.assertEqual(P.anzeige("alc8500-2", PROG_REFRESH, "en"), "Refresh")          # gleich → ohne Zusatz
      self.assertEqual(P.anzeige("alc7000", PROG_ZYKLISCH, "de"), "Zyklen (am Gerät: Zyklus)")
      self.assertEqual(P.anzeige("alc7000", PROG_ENTLADEN_LADEN, "de"), "Entladen und laden")  # gleich bis auf „und“
      # Englisch: bloße Synonyme (deutsche Gerätenamen) entfallen, irreführende bleiben / EN: synonyms left out
      self.assertEqual(P.anzeige("alc7000", PROG_ZYKLISCH, "en"), "Cycles")
      self.assertEqual(P.anzeige("alc8500-2", PROG_WARTUNG, "en"), "Maintenance")
      self.assertEqual(P.anzeige("alc8500-2", PROG_WARTUNG, "de"), "Wartung (am Gerät: Maintain)")
      self.assertEqual(P.anzeige(None, PROG_LAGERN, "de"), "Einlagern")                  # ohne Gerät / no device
      self.assertIn("IEC 61951", P.beschreibung(sky, PROG_FORMIEREN, "de"))
      self.assertIn("IEC 61951", P.beschreibung(sky, PROG_FORMIEREN, "en"))
      self.assertNotEqual(P.beschreibung("alc7000", PROG_REFRESH, "de"), P.beschreibung("alc8500", PROG_REFRESH, "de"))
      self.assertTrue(P.tipp(sky, PROG_TEST, "de").startswith("Am Gerät: Refresh"))

   def test_endwert_belegt(self):
      # ALC 8xxx: „mit Ausnahme von Discharge immer die eingeladene Kapazität“ / except discharge always charged
      for k in ("alc3000", "alc5000", "alc8000", "alc8500", "alc8500-2", "voltcraft-alc8500", "robbe-alc8500-2"):
         self.assertEqual(P.endwert(k, PROG_ENTLADEN), P.ENDWERT_ENTLADEN, k)
         self.assertEqual(P.endwert(k, PROG_TEST), P.ENDWERT_GELADEN, k)
      self.assertEqual(P.endwert("alm7010", PROG_TEST), P.ENDWERT_ENTLADEN)
      self.assertEqual(P.endwert("skyrc-mc3000", PROG_LAGERN), P.ENDWERT_KEINER)
      self.assertEqual(P.endwert("alc7000", PROG_TEST), "")                              # nicht belegt / not documented
      self.assertEqual(P.endwert("alc7000", PROG_ENTLADEN), P.ENDWERT_ENTLADEN)

   def test_vererbung(self):
      for kind, basis in (("voltcraft-alc8500", "alc8500-2"), ("robbe-alc8500-2", "alc8500-2"), ("alm7006", "alm-basis"),
                          ("alm9010", "alm-basis")):
         self.assertEqual(P.geraete_liste(kind, "de"), P.geraete_liste(basis, "de"), kind)

   def test_alm7004_eigene_namen(self):
      # Bezeichnungen aus der eigenen Anleitung des ALM 7004 (Funktion, S. 5) / names from the ALM 7004's own manual
      li = {p["schluessel"]: p for p in P.geraete_liste("alm7004", "de")}
      self.assertEqual([p["schluessel"] for p in P.geraete_liste("alm7004", "de")],
                       [p["schluessel"] for p in P.geraete_liste("alm-basis", "de")])        # Reihenfolge / order
      self.assertEqual((li["test"]["geraet"], li["wartung"]["geraet"], li["zyklisch"]["geraet"]),
                       ("Testen", "Warten", "Regenerieren"))
      # Mac-App 0.9.4 (nach der Testfassung): gekürzt / shortened
      self.assertEqual(P.anzeige("alm7004", PROG_ZYKLISCH, "de"), "Zyklen (am Gerät: Regenerieren)")
      self.assertTrue(all("ALM 7004" in p["quelle"] for p in li.values()))
      self.assertEqual(li["test"]["endwert"], P.ENDWERT_ENTLADEN)
      self.assertEqual(li["auffrischen"]["endwert"], "")          # nicht von alm-basis gemischt / not mixed from base
      self.assertEqual(P.anzeige("alm7004", PROG_TEST, "de"), "Kapazität messen (am Gerät: Testen)")
      self.assertEqual(P.anzeige("alm7004", PROG_WARTUNG, "en"), "Maintenance")    # Synonym / synonym
      self.assertEqual(P.anzeige("alm7004", PROG_ZYKLISCH, "en"), "Cycles")
      # Protokollfelder unverändert aus der Basis / protocol fields unchanged from the base
      b, basis = T.beschreibung("alm7004"), T.beschreibung("alm-basis")
      ohne = lambda li_: [{f: v for f, v in p.items() if f not in P.ANZEIGEFELDER} for p in li_]
      self.assertEqual(ohne(b.programme), ohne(basis.programme))

   def test_programme_ergaenzen(self):
      basis = {"programme": [dict(app="laden", code=1, name="L", geraetename="A", endwert="geladen", quelle="Q1"),
                             dict(app="test", code=2, name="T", geraetename="B", quelle="Q1")]}
      kind = {"programme_ergaenzen": True, "programme": [dict(app="test", geraetename="C", quelle="Q2"),
                                                         dict(app="entladen", code=3, name="E")]}
      erg = T.zusammenfuehren(basis, kind)
      self.assertNotIn("programme_ergaenzen", erg)
      self.assertEqual([p["app"] for p in erg["programme"]], ["laden", "test", "entladen"])
      self.assertEqual(erg["programme"][0], basis["programme"][0])
      self.assertEqual(erg["programme"][1], dict(app="test", code=2, name="T", geraetename="C", quelle="Q2"))
      # ohne Schalter: Liste ersetzt (wie bisher) / without the switch: list replaced (as before)
      self.assertEqual(len(T.zusammenfuehren(basis, {"programme": [dict(app="test", code=2)]})["programme"]), 1)

   def test_alc7000_endwert_begruendet(self):
      # Test/Zyklus: endwert bewußt nicht belegt, Begründung im Treiber / deliberately not set, reason in the driver
      text = _lies(os.path.join(os.path.dirname(T.__file__), "treiber", "alc7000.toml"))
      self.assertIn("V 7.3", text)
      self.assertIn("endwert bei „Test“ und „Zyklus“ bewußt NICHT belegt", text)
      self.assertEqual(P.endwert("alc7000", PROG_ZYKLISCH), "")

   def test_pruefsumme_unveraendert(self):
      from pyalc7t import sammlungen as S
      gesehen = set()
      for b in T.alle()[0]:
         if b.schluessel in HASH_VORHER:
            gesehen.add(b.schluessel)
            self.assertEqual(S.treiber_hash(b), HASH_VORHER[b.schluessel], b.schluessel)
         # Anzeigefelder ändern die Prüfsumme nicht, andere Felder schon / display fields don't change it, others do
         b2 = copy.copy(b)
         b2.daten = dict(b.daten, programme=[dict(p, geraetename="X", beschreibung="Y", endwert="keiner")
                                             for p in b.daten["programme"]])
         self.assertEqual(S.treiber_hash(b), S.treiber_hash(b2), b.schluessel)
         b2.daten = dict(b.daten, programme=[dict(p, name="X") for p in b.daten["programme"]])
         self.assertNotEqual(S.treiber_hash(b), S.treiber_hash(b2), b.schluessel)
      self.assertEqual(gesehen, set(HASH_VORHER))

   def test_pruefer_meldet(self):
      d = {"programme": [dict(app="laden", code=1, name="L", endwert="voll"),
                         dict(app="test", code=2, name="T", endwert="entladen"),
                         dict(app="entladen", code=3, name="E", beschreibung=5)]}
      f = P.pruefen(d)
      self.assertEqual(len(f), 4, f)        # endwert unbekannt + zwei ohne quelle + Feld kein Text


class Altdaten(unittest.TestCase):
   def test_gespeicherte_namen_bleiben_zuordenbar(self):
      from pyalc7t import akkudb
      for p, n in akkudb.PROGRAMME:                           # gespeicherte Werte unverändert / stored values unchanged
         self.assertEqual(P.prog_nummer(n), p, n)
      for p, n in dict_programme.items():
         if n != "----":
            self.assertEqual(P.prog_nummer(n), p, n)
      for n, s in (("Entl./Laden", "entladen_laden"), ("Entladen-Laden", "entladen_laden"), ("Disch./Charge", "entladen_laden"),
                   ("Zyklus (Regenerieren)", "zyklisch"), ("Kapazität messen", "test"), ("Measure capacity", "test"),
                   ("Charge (Laden)", "laden"), ("Testen", "test"), ("Automatik (Entl./Laden)", "entladen_laden")):
         self.assertEqual(P.schluessel(n), s, n)
      self.assertIsNone(P.schluessel("----"))
      self.assertEqual(P.gespeichert_anzeige("Test", "de"), "Kapazität messen")
      self.assertEqual(P.gespeichert_anzeige("Entl./Laden", "en"), "Discharge and charge")
      self.assertEqual(P.gespeichert_anzeige("unbekannt-xyz", "de"), "unbekannt-xyz")
      # Gerätename mit Gerät: „Refresh“ ist beim MC3000 die Kapazitätsmessung / device name with device
      self.assertEqual(P.schluessel("Refresh", "skyrc-mc3000"), "test")
      self.assertEqual(P.schluessel("Refresh", "alc8500"), "auffrischen")
      self.assertEqual(P.schluessel("Refresh"), "auffrischen")

   def test_akkudb_programme_unveraendert(self):
      from pyalc7t import akkudb
      self.assertEqual([n for _, n in akkudb.PROGRAMME], ["Laden", "Entladen/Laden", "Entladen", "Test", "Auffrischen",
                                                          "Zyklisch", "Wartung", "Formieren", "Lagern"])


class Schnittstelle(unittest.TestCase):
   """GET /api/v1/status: programm unverändert, programm_neutral/programm_geraet/… nur ergänzt.
   GET /api/v1/status: programm unchanged, the new fields only added."""

   def test_status_mit_programmnamen(self):
      import urllib.request
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand()
      k = Z.kanal_aus_werten(1, True, 1, 1, 1, PROG_TEST, 3, 4, 2.0, 5.0, 0.5, 0.1)
      z.setzen([dict(id="g1", nr=1, name="Emu", modell="MC3000", treiber="skyrc-mc3000", verbunden=True,
                     schreiben_freigegeben=True, kanaele=[k])], {})
      srv = H.Server(z, dict(port=0, token="testtoken-094-programme", steuern=False, webseite=False, drucken=False))
      srv.starten()
      self.addCleanup(srv.stoppen)

      def hole(pfad):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer testtoken-094-programme")
         with urllib.request.urlopen(r, timeout=10) as a:
            return json.loads(a.read())
      k = hole("/api/v1/status")["geraete"][0]["kanaele"][0]
      self.assertEqual(k["programm"], "Test")                                   # bisheriger Wert / previous value
      self.assertEqual((k["programm_schluessel"], k["programm_neutral"], k["programm_geraet"]),
                       ("test", "Kapazität messen", "Refresh"))
      self.assertEqual(k["programm_anzeige"], "Kapazität messen (am Gerät: Refresh)")
      self.assertEqual(k["programm_endwert"], "entladen")
      k = hole("/api/v1/status?lang=en")["geraete"][0]["kanaele"][0]
      self.assertEqual(k["programm"], "Test")                                   # wie bisher / as before
      self.assertEqual(k["programm_anzeige"], "Measure capacity (on the device: Refresh)")


class Meldungen(unittest.TestCase):
   """Meldungen/Logbuch: neutrale Namen mit Gerätebezeichnung, deutsch gespeichert, beim Anzeigen übersetzt.
   messages/log: neutral names with the device's name, stored in German, translated when shown."""

   def test_meldungsname(self):
      import types
      sky = T.beschreibung("skyrc-mc3000")
      k = types.SimpleNamespace(alc7t=types.SimpleNamespace(commobject=types.SimpleNamespace(b=sky)))
      self.assertIs(P.kanal_geraet(k), sky)
      self.assertEqual(P.meldungsname(sky, PROG_TEST), "Kapazität messen (am Gerät: Refresh)")
      self.assertEqual(P.meldungsname(None, PROG_ENTLADEN_LADEN), "Entladen und laden")
      self.assertEqual(P.meldungsname(sky, 99, "Programm"), "Programm")
      self.assertEqual(P.meldungsname(sky, None), "?")
      # gespeicherter deutscher Satz → Englisch (Rückwärtssuche) / stored German sentence → English
      de = TX.t("c_alckanal2.programm_abweichend", "de") % (P.meldungsname(sky, PROG_TEST), P.meldungsname(sky, PROG_LADEN))
      en = TX.uebersetzen(de, "en")
      self.assertIn("Measure capacity (on the device: Refresh)", en)
      self.assertNotIn("am Gerät", en)

   def test_alckanal_ohne_alte_namen(self):
      # Meldungen in alckanal.py nur noch über _prog_name; dict_programme nur noch für die Meßdatei-Kopfzeile
      # messages only via _prog_name; dict_programme only for the measurement file header (parsed when read)
      quelle = _lies(os.path.join(os.path.dirname(T.__file__), "alckanal.py"))
      zeilen = [z for z in quelle.splitlines() if "dict_programme" in z and not z.lstrip().startswith(("#", "from"))]
      self.assertEqual(len(zeilen), 2, zeilen)          # display_conf (ungenutzt) + Kopfzeile / header line
      self.assertTrue(any("Programm:" in z for z in zeilen))

   def test_akkuliste_letztes_programm(self):
      from pyalc7t import akkuliste as AL
      quelle = _lies(AL.__file__)
      self.assertIn("letztes_programm_neutral", quelle)
      self.assertEqual(P.gespeichert_anzeige("Entladen/Laden", "de"), "Entladen und laden")
      self.assertEqual(P.gespeichert_anzeige("Test", "en"), "Measure capacity")


class Mqtt(unittest.TestCase):
   """MQTT vereinheitlicht: programm = neutraler Name, dazu programm_schluessel (Topic und JSON); /api/v1 unverändert.
   MQTT unified: programm = neutral name plus programm_schluessel (topic and JSON); /api/v1 unchanged."""

   def _bild(self, prog, treiber="skyrc-mc3000"):
      from pyalc7t import zustand as Z
      k = Z.kanal_aus_werten(1, True, 1, 1, 1, prog, 3, 4, 2.0, 5.0, 0.5, 0.1)
      return dict(zeit="", app="", geraete=[dict(id="g1", nr=1, name="Emu", modell="X", treiber=treiber, verbunden=True,
                                                    kanaele=[k])])

   def test_topics(self):
      from pyalc7t import mqttdienst as M
      b = self._bild(PROG_TEST)
      self.assertEqual(b["geraete"][0]["kanaele"][0]["programm"], "Test")        # Abbild/API unverändert / unchanged
      t = M.topics_aus_bild(b, "akkuwerkzeug")
      self.assertEqual(t["akkuwerkzeug/g1/k1/programm"], "Kapazität messen")
      self.assertEqual(t["akkuwerkzeug/g1/k1/programm_schluessel"], "test")
      j = json.loads(t["akkuwerkzeug/g1/k1/json"])
      self.assertEqual((j["programm"], j["programm_schluessel"], j["programm_geraet"]),
                       ("Kapazität messen", "test", "Refresh"))
      self.assertEqual(j["programm_anzeige"], "Kapazität messen (am Gerät: Refresh)")
      j = json.loads(M.topics_aus_bild(self._bild(PROG_ENTLADEN_LADEN, "alc7000"), "p")["p/g1/k1/json"])
      self.assertEqual((j["programm"], j["programm_schluessel"]), ("Entladen und laden", "entladen_laden"))
      for topic in t:
         self.assertRegex(topic, r"^[a-z0-9_/]+$")
      d = M.ha_discovery(b, "akkuwerkzeug")
      c = json.loads(d["homeassistant/sensor/akkuwerkzeug_g1_k1_programm/config"])
      self.assertEqual(c["state_topic"], "akkuwerkzeug/g1/k1/programm")

   def test_unbekannt_und_getrennt(self):
      from pyalc7t import mqttdienst as M
      self.assertEqual(M.programm_felder({}, {"programm": ""}), dict(programm="", programm_schluessel=""))
      self.assertEqual(M.programm_felder({}, {"programm": "----"}), dict(programm="----", programm_schluessel=""))


class Lotse(unittest.TestCase):
   def test_einstellen_mit_geraetenamen(self):
      import types
      from pyalc7t import lotse as L
      b = T.beschreibung("skyrc-mc3000")
      w = types.SimpleNamespace(AKTyp=3, AnzZellen=1, Progr=PROG_LADEN, CNenn=2.0, ILad=0.5, IEntl=0.2,
                                alc7t=types.SimpleNamespace(commobject=types.SimpleNamespace(b=b)))
      a = dict(nummer="X1", akkutyp=3, zellen=1, cnenn=2.0)
      li = [x for x in L.einstellen_liste(w, a, PROG_TEST, 0.5, 0.2) if x["feld"] == "programm"]
      self.assertEqual(li[0]["wert"], "Kapazität messen (am Gerät: Refresh)")
      self.assertEqual(li[0]["wert_en"], "Measure capacity (on the device: Refresh)")


if __name__ == "__main__":
   unittest.main()
