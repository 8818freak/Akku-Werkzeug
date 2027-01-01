# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Firmware-Hinweis – Versionsvergleich, Hinweis ja/nein, kein Update möglich (fest programmiert),
# Quelle offline/nur privat, Texte DE/EN, API-Feld firmware_hinweis, Treiber-Prüfsumme unverändert, Rückfrage bei
# Firmware neuer als bekannt. HTTP nur 127.0.0.1 mit freiem Port, Qt offscreen.
# Mac app 0.9.2: firmware notice – version comparison, notice yes/no, no update possible, source offline/private
# only, texts DE/EN, API field, driver checksum unchanged, confirmation for firmware newer than known.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import copy
import hashlib
import json
import os
import sys
import unittest
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import firmware as F, treiberdatei as T, sammlungen as S   # noqa: E402

TOKEN = "testtoken-092-firmware-abc"


class _B(object):
   """Kleine Ersatz-Beschreibung / small stand-in description."""
   def __init__(self, fw, getestet=False):
      self.daten = dict(schluessel="probe", firmware=fw)
      self.schluessel = "probe"
      self.getestet = getestet


class A_Versionen(unittest.TestCase):
   def test_zerlegen(self):
      self.assertEqual(F.zerlegen("h2.08     "), ("h", "2.08"))
      self.assertEqual(F.zerlegen("FW h2.06, Serien-Nr. WEQ0000001"), ("h", "2.06"))
      self.assertEqual(F.zerlegen("FW 1.27, HW 2.2"), ("", "1.27"))
      self.assertEqual(F.zerlegen("V1.6"), ("", "1.6"))
      self.assertEqual(F.zerlegen("h V2.08"), ("h", "2.08"))
      self.assertEqual(F.zerlegen("Kennung 3"), ("", ""))
      self.assertEqual(F.zerlegen(""), ("", ""))

   def test_vergleichen(self):
      self.assertEqual(F.vergleichen("2.05", "2.06"), -1)
      self.assertEqual(F.vergleichen("2.08", "2.08"), 0)
      self.assertEqual(F.vergleichen("1.27", "1.25"), 1)
      self.assertEqual(F.vergleichen("1.9", "2.00"), -1)
      self.assertEqual(F.vergleichen("1.12", "1.13"), -1)
      self.assertIsNone(F.vergleichen("2.1", "2.08"))        # unklar: ganzzahlig älter, dezimal neuer
      self.assertIsNone(F.vergleichen("1.5", "1.05"))        # ganzzahlig gleich, dezimal verschieden
      self.assertIsNone(F.vergleichen("x", "2.08"))


class B_Hinweis(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_aelter_neueste_gleich(self):
      b = T.beschreibung("alc8500-2")
      h = F.hinweis(b, "FW h2.06, Serien-Nr. X", "de")
      self.assertEqual((h["art"], h["neueste"], h["gemeldet"]), ("aelter", "2.08", "2.06"))
      self.assertEqual(h["zusatz"], "– neuere 2.08 bekannt")
      self.assertTrue(h["update_moeglich"])
      self.assertTrue(h["bezug"]["link"].startswith("https://"))
      self.assertTrue(h["warnungen"])
      self.assertIsNone(F.hinweis(b, "h2.08", "de"))
      self.assertEqual(F.zusatz(b, "h2.08"), "")
      # FW 1.x am -2-Gerät (Kennung d) → 2.08 bekannt / FW 1.x on -2 hardware
      self.assertEqual(F.hinweis(b, "d1.05", "de")["neueste"], "2.08")

   def test_alle_eingebauten_mit_firmware_gueltig(self):
      for k in ("alc8500-2", "alc8500", "alc8000", "alc5000", "alc3000", "alc7000", "skyrc-mc3000",
                "robbe-alc8500-2", "voltcraft-alc8500"):
         fw = F.daten(T.beschreibung(k))
         self.assertTrue(fw, k)
         if fw.get("neueste"):
            self.assertTrue(any(x["fassung"] == fw["neueste"] for x in fw.get("fassungen") or []), k)

   def test_alias_und_varianten(self):
      b = T.beschreibung("alc8000")
      self.assertIsNone(F.hinweis(b, "c1.5", "de"))            # „1.5“ = 1.05 (ELV-Dateiname)
      self.assertEqual(F.hinweis(b, "c1.04", "de")["neueste"], "1.05")
      self.assertIsNone(F.hinweis(b, "i2.06", "de"))           # Ausführung „i“: keine Fassung bekannt

   def test_kein_update_fest_programmiert(self):
      b = T.beschreibung("alc7000")
      fw = F.daten(b)
      self.assertFalse(fw["update_moeglich"])
      self.assertIsNone(F.hinweis(b, "V1.6", "de"))            # keine neuere Fassung bekannt
      p = _B(dict(neueste="2.0", update_moeglich=False, grund="fest programmiert",
                  fassungen=[dict(fassung="2.0")]))
      h = F.hinweis(p, "1.9", "de")
      self.assertFalse(h["update_moeglich"])
      self.assertIn("kein Firmware-Update möglich", h["update_text"])
      self.assertIsNone(h["bezug"])
      self.assertIn("no firmware update possible", F.hinweis(p, "1.9", "en")["update_text"])

   def test_offline_und_privat(self):
      p = _B(dict(neueste="1.1", fassungen=[dict(fassung="1.1")],
                  bezug=dict(name="Paket", url="https://example.invalid/a.zip", erreichbar=False),
                  werkzeug=dict(name="CD", quelle_art="keine", url="https://example.invalid/x")))
      h = F.hinweis(p, "1.0", "de")
      self.assertEqual(h["bezug"]["hinweis"], "beim Hersteller nicht mehr erhältlich")
      self.assertEqual(h["werkzeug"]["link"], "")
      self.assertEqual(h["werkzeug"]["hinweis"], "öffentlich nicht mehr erhältlich")
      self.assertEqual(F.hinweis(p, "1.0", "en")["werkzeug"]["hinweis"], "no longer publicly available")
      self.assertEqual(h["aenderungen"], "Änderungen unbekannt")

   def test_archiv_vor_original(self):
      p = _B(dict(neueste="1.1", fassungen=[dict(fassung="1.1")],
                  bezug=dict(name="P", url="https://hersteller.example/a.zip",
                             archiv="https://web.archive.org/web/20261226000000id_/https://hersteller.example/a.zip")))
      e = F.hinweis(p, "1.0", "de")["bezug"]
      self.assertTrue(e["link"].startswith("https://web.archive.org/"))
      self.assertEqual(e["url"], "https://hersteller.example/a.zip")

   def test_unklar_vorsichtig(self):
      p = _B(dict(neueste="2.08", fassungen=[dict(fassung="2.08")]))
      h = F.hinweis(p, "2.1", "de")
      self.assertEqual(h["art"], "unklar")
      self.assertIn("möglicherweise", h["zusatz"])

   def test_neuer_als_bekannt(self):
      b = T.beschreibung("alc8500-2")
      self.assertTrue(F.neuer_als_bekannt(b, "h2.09"))
      self.assertFalse(F.neuer_als_bekannt(b, "h2.08"))
      h = F.hinweis(b, "h2.09", "de")
      self.assertEqual(h["art"], "neuer")
      self.assertEqual(h["text"], "FW 2.09 ist neuer als vom Treiber bekannt – Funktionen können abweichen; bitte "
                                  "Treibertest ausführen und Ergebnis melden")
      self.assertIn("newer than known to the driver", F.hinweis(b, "h2.09", "en")["text"])

   def test_texte_de_en(self):
      b = T.beschreibung("skyrc-mc3000")
      de, en = F.hinweis(b, "FW 1.25, HW 2.2", "de"), F.hinweis(b, "FW 1.25, HW 2.2", "en")
      self.assertEqual(de["zusatz"], "– neuere 1.27 bekannt")
      self.assertEqual(en["zusatz"], "– newer 1.27 known")
      self.assertNotEqual(de["warnungen"], en["warnungen"])
      self.assertNotEqual(de["treiber_text"], en["treiber_text"])
      self.assertTrue(F.zeilen(de))
      from pyalc7t import texte
      for k in ("titel", "nicht_erhaeltlich", "nicht_oeffentlich", "kein_update", "aenderungen_unbekannt",
                "neuer_als_bekannt", "erststart_neuer", "api_neuer"):
         self.assertNotEqual(texte.t("firmware_hinweis." + k, "de"), texte.t("firmware_hinweis." + k, "en"), k)


class C_Hash(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_hash_ohne_firmware_abschnitt(self):
      for k in ("alc8500-2", "skyrc-mc3000", "voltcraft-alc8500", "alc7000"):
         b = T.beschreibung(k)
         self.assertIn("firmware", b.daten, k)
         # Mac-App 0.9.4: auch [merkmale] zählt nicht zur Prüfsumme / [merkmale] is not part of the checksum either
         # 0.9.4 (Geräteentwürfe): [[funktionen]] und [frontplatte] ebenso / likewise [[funktionen]] and [frontplatte]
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
         self.assertEqual(S.treiber_hash(b), hashlib.sha256(t.encode("utf-8")).hexdigest(), k)
         b2 = copy.copy(b)
         b2.daten = dict(b.daten, firmware=dict(neueste="9.99"))
         self.assertEqual(S.treiber_hash(b), S.treiber_hash(b2), k)

   def test_freigabe_bleibt_gueltig(self):
      b = T.beschreibung("alc8500-2")
      S.freigeben(b, "SN-FW", True)
      self.assertTrue(S.schreiben_freigegeben(b, "SN-FW"))
      b.daten = dict(b.daten, firmware=dict(b.daten["firmware"], neueste="2.09"))
      self.assertTrue(S.schreiben_freigegeben(b, "SN-FW"))
      self.assertEqual(S.aenderungen_seit_freigabe(b, "SN-FW"), [])
      S.freigeben(b, "SN-FW", False)


class D_Erststart(unittest.TestCase):
   def setUp(self):
      T.alle(True)

   def test_neuer_als_bekannt_fragt_auch_erprobt(self):
      b = T.beschreibung("alc8500-2")
      b.getestet = True
      self.assertFalse(S.erststart_noetig(b, "SN-E", "h2.08"))
      self.assertTrue(S.erststart_noetig(b, "SN-E", "h2.09"))
      S.erststart_merken(b, "SN-E", "h2.09")
      self.assertFalse(S.erststart_noetig(b, "SN-E", "h2.09"))
      self.assertTrue(S.erststart_noetig(b, "SN-E", "h2.10"))     # andere neue Fassung → wieder fragen

   def test_schreibsperre_bleibt(self):
      b = T.beschreibung("alc8500-2")
      self.assertTrue(b.ungeprueft)
      self.assertFalse(S.schreiben_freigegeben(b, "SN-NEU"))
      S.erststart_merken(b, "SN-NEU", "h2.09")
      self.assertFalse(S.schreiben_freigegeben(b, "SN-NEU"))


def _merkdatei_weg():
   from pyalc7t import geraetemerker as GM, plattform
   p = os.path.join(plattform.daten_ordner(), "Geraete.json")
   if os.path.exists(p):
      os.remove(p)
   GM._CACHE.update(pfad=None, mtime=None, daten=None)
   GM._GIDS.clear()


class E_Api(unittest.TestCase):
   def setUp(self):
      _merkdatei_weg()
      T.alle(True)

   def test_anzeige_zeile2_zusatz(self):
      from pyalc7t import geraetemerker as GM
      g = GM.verbunden("alc8500-2", "/dev/fw1", "SNFW1", name="A8", modellname="ALC 8500-2 Expert",
                       kennung="ALC 8500-2 Expert", version="h2.06")
      GM.benennen(g["id"], anzeigename="Großer ALC", ort="Regal")
      z1, z2 = GM.anzeige_zeilen(g["id"], "de")
      self.assertIn("– neuere 2.08 bekannt", z2)
      self.assertIn("– newer 2.08 known", GM.anzeige_zeilen(g["id"], "en")[1])
      f = GM.anzeige_felder(g["id"], "de")
      self.assertEqual(f["firmware_hinweis"]["neueste"], "2.08")
      g2 = GM.verbunden("alc8500-2", "/dev/fw2", "SNFW2", version="h2.08")
      self.assertIsNone(GM.anzeige_felder(g2["id"], "de")["firmware_hinweis"])

   def test_http_feld(self):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand()
      z.setzen([dict(id="g1", nr=1, name="A8", modell="ALC 8500-2 Expert", treiber="alc8500-2", kennung="",
                     version="h2.06", verbunden=False, schreiben_freigegeben=False,
                     kanaele=[Z.kanal_leer(1)], **Z.merk_felder("alc8500-2", "/dev/fw3"))], {})
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False), None)
      srv.starten()
      self.addCleanup(srv.stoppen)

      def hole(pfad):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer " + TOKEN)
         with urllib.request.urlopen(r, timeout=10) as a:
            roh = a.read()
            return json.loads(roh) if roh[:1] in (b"{", b"[") else roh.decode("utf-8")
      d = hole("/api/v1/geraete")
      x = d["geraete"][0]
      self.assertIn("firmware_hinweis", x)
      for f in ("name", "modell", "anzeige_zeile2", "firmware"):      # alte Felder bleiben / old fields stay
         self.assertIn(f, x)
      st = hole("/api/v1/status")
      fh = st["geraete"][0]["firmware_hinweis"]
      self.assertEqual((fh["neueste"], fh["zusatz"]), ("2.08", "– neuere 2.08 bekannt"))
      fh = hole("/api/v1/status?lang=en")["geraete"][0]["firmware_hinweis"]
      self.assertEqual(fh["zusatz"], "– newer 2.08 known")
      html = hole("/geraete")
      self.assertIn("fwHinweis", html)


if __name__ == "__main__":
   unittest.main()
