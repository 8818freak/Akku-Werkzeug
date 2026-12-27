# -*- coding: utf-8 -*-
# Mac-App 0.9.2: Archivkopien zu Quellen-Links – Zuordnung (archivlinks.toml), id_-Form für Dateien, API-Felder
# quelle_url/quelle_archiv (Typsuche), Anzeige „Archivkopie“ im Katalog-Detail, Datei ohne Treffer bzw. fehlende Datei.
# Kein Netz: die Zuordnung kommt aus einer Probedatei im Scratch-HOME. HTTP nur 127.0.0.1 mit freiem Port.
# Mac app 0.9.2: archived copies of source links – mapping, id_ form for files, API fields, display "archived copy"
# in the catalogue detail, file without hits or missing file. No network; HTTP only on 127.0.0.1 with a free port.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json
import os
import sys
import tomllib
import unittest
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, "..", "src"))
sys.path.insert(0, os.path.join(HIER, "..", "werkzeuge"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pyalc7t import archivlinks as ARL, akkukatalog as K, typsuche as TS   # noqa: E402

TOKEN = "testtoken-092-archivlinks-abc"
PDF = "https://farnell.com/datasheets/3684493.pdf"
SEITE = "https://www.skyrc.com/MC3000_Charger"
PDF_ARCHIV = "https://web.archive.org/web/20261226120000id_/" + PDF
SEITE_ARCHIV = "https://web.archive.org/web/20261023114507/" + SEITE


def _probedatei(name, links):
   """Schreibt eine Probe-Zuordnung ins Scratch-HOME. / writes a sample mapping into the scratch HOME."""
   p = os.path.join(os.environ["HOME"], name)
   with open(p, "w", encoding="utf-8") as fh:
      fh.write('stand = "2026-12-26"\n\n[links]\n')
      for k, v in links.items():
         fh.write('"%s" = "%s"\n' % (k, v))
   return p


class _MitProbe(unittest.TestCase):
   """Biegt die Zuordnungsdatei auf eine Probedatei um. / points the mapping file to a sample file."""
   links = {PDF: PDF_ARCHIV, SEITE: SEITE_ARCHIV, "https://x.example/kaputt.pdf": "https://anderswo.example/x"}

   def setUp(self):
      self._alt = ARL.DATEI
      ARL.DATEI = _probedatei("archivlinks_probe.toml", self.links)
      ARL._CACHE.clear()

   def tearDown(self):
      ARL.DATEI = self._alt
      ARL._CACHE.clear()


class A_Zuordnung(_MitProbe):
   def test_archiv(self):
      self.assertEqual(ARL.archiv(PDF), PDF_ARCHIV)
      self.assertEqual(ARL.archiv(SEITE), SEITE_ARCHIV)
      self.assertEqual(ARL.archiv(" " + PDF + " "), PDF_ARCHIV)

   def test_keine_zuordnung(self):
      self.assertEqual(ARL.archiv("https://unbekannt.example/a.pdf"), "")
      self.assertEqual(ARL.archiv("generisch nach Chemie"), "")       # Text statt Link / text, not a link
      self.assertEqual(ARL.archiv(""), "")
      self.assertEqual(ARL.archiv(None), "")
      self.assertEqual(ARL.archiv(PDF_ARCHIV), "")                    # schon Archiv / already archive

   def test_nur_wayback_ziele(self):
      # Ziele außerhalb der Wayback Machine werden verworfen / targets outside the Wayback Machine are dropped
      self.assertEqual(ARL.archiv("https://x.example/kaputt.pdf"), "")

   def test_html_zusatz(self):
      h = ARL.html_zusatz(PDF, "de")
      self.assertIn(PDF_ARCHIV, h)
      self.assertIn("Archivkopie", h)
      self.assertIn("archived copy", ARL.html_zusatz(PDF, "en"))
      self.assertEqual(ARL.html_zusatz("https://unbekannt.example/a.pdf"), "")

   def test_api_felder(self):
      self.assertEqual(ARL.api_felder(PDF), dict(quelle_url=PDF, quelle_archiv=PDF_ARCHIV))
      self.assertEqual(ARL.api_felder("CSV-Import x.csv"), dict(quelle_url="", quelle_archiv=""))
      self.assertEqual(ARL.api_felder("https://unbekannt.example/"),
                       dict(quelle_url="https://unbekannt.example/", quelle_archiv=""))


class B_IdForm(unittest.TestCase):
   def test_werkzeug_id_form(self):
      import links_archivieren as LA
      self.assertEqual(LA.archivadresse("20261226120000", PDF), PDF_ARCHIV)
      self.assertEqual(LA.archivadresse("20261023114507", SEITE), SEITE_ARCHIV)
      self.assertTrue(LA.archivadresse("1", "https://a.example/x.ZIP").endswith("1id_/https://a.example/x.ZIP"))
      self.assertNotIn("id_", LA.archivadresse("1", "https://a.example/produkt?id=5"))
      # Herunterlade-Adressen ohne Endung gelten als Datei / download addresses without extension count as files
      self.assertIn("1id_/", LA.archivadresse("1", "https://a.example/forum/getfile.php?id=5"))
      self.assertIn("1id_/", LA.archivadresse("1", "https://api.example/file_stream/main/fileversion/3452"))

   def test_zeitstempel(self):
      self.assertEqual(ARL.zeitstempel(PDF_ARCHIV), "20261226120000")
      self.assertEqual(ARL.zeitstempel(SEITE_ARCHIV), "20261023114507")
      self.assertEqual(ARL.zeitstempel("https://example.org/"), "")

   def test_mitgelieferte_datei(self):
      # die echte Zuordnung (falls vorhanden): lesbar, nur Wayback-Ziele, Dateien in id_-Form
      # the real mapping (if present): readable, Wayback targets only, files in id_ form
      if not os.path.exists(ARL.DATEI):
         self.skipTest("archivlinks.toml fehlt / missing")
      with open(ARL.DATEI, "rb") as fh:
         d = tomllib.load(fh)["links"]
      self.assertGreater(len(d), 0)
      for u, a in d.items():
         self.assertTrue(a.startswith(ARL.WAYBACK), a)
         self.assertTrue(a.endswith("/" + u), a)
         if u.lower().split("?")[0].endswith((".pdf", ".zip")):
            self.assertIn("id_/", a)
      # keine Sammlung: der Katalog liest sie nicht als Akkuvorlagen / not a collection for the catalogue
      self.assertFalse(K.ist_vorlagendatei("archivlinks.toml"))
      self.assertTrue(K.ist_vorlagendatei("mitgeliefert.toml"))


class C_Anzeige(_MitProbe):
   def test_katalog_detail(self):
      v = dict(K.vorlage("panasonic-eneloop-bk3mcce-aa-1900"))
      v["quelle"] = PDF
      v["quellen"] = {"zyklen": SEITE, "lagerhinweis": "generisch nach Chemie"}
      h = K.html(v)
      self.assertIn("href='%s'" % PDF, h)                    # Original bleibt / original stays
      self.assertIn(PDF_ARCHIV, h)
      self.assertIn(SEITE_ARCHIV, h)
      self.assertIn("Archivkopie", h)


class D_Api(_MitProbe):
   def test_typsuche_felder(self):
      v = K.vorlage("panasonic-eneloop-bk3mcce-aa-1900")
      self.assertEqual(v["quelle"], PDF)
      erg = TS.suchen(dict(bauform="AA", kapazitaet="1900", chemie="nimh"), "katalog", 500)
      t = next(x for x in erg["treffer"] if x["id"] == "panasonic-eneloop-bk3mcce-aa-1900")
      self.assertEqual((t["quelle_url"], t["quelle_archiv"]), (PDF, PDF_ARCHIV))
      self.assertEqual(t["quelle"], "katalog")                # altes Feld unverändert / old field unchanged

   def test_http(self):
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand()
      srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False), None)
      srv.starten()
      self.addCleanup(srv.stoppen)

      def hole(pfad):
         r = urllib.request.Request("http://127.0.0.1:%d%s" % (srv.port(), pfad))
         r.add_header("Authorization", "Bearer " + TOKEN)
         with urllib.request.urlopen(r, timeout=10) as a:
            roh = a.read()
            return json.loads(roh) if roh[:1] in (b"{", b"[") else roh.decode("utf-8")
      d = hole("/api/v1/akkutypen/suche?quelle=katalog&bauform=AA&kapazitaet=1900&chemie=nimh&grenze=500")
      t = next(x for x in d["treffer"] if x["id"] == "panasonic-eneloop-bk3mcce-aa-1900")
      self.assertEqual(t["quelle_archiv"], PDF_ARCHIV)
      for f in ("quelle", "id", "name", "quote", "merkmale", "quelle_url"):
         self.assertIn(f, t)
      self.assertIn("quellLinks", hole("/akkus"))
      self.assertIn("quellen.datenblatt", json.dumps(hole("/texte.json"), ensure_ascii=False))


class E_OhneTreffer(unittest.TestCase):
   """Datei ohne passende Einträge bzw. fehlende/kaputte Datei → nur das Original. / no hits → original only."""
   def tearDown(self):
      ARL._CACHE.clear()

   def test_leere_datei(self):
      p = _probedatei("archivlinks_leer.toml", {"https://anderes.example/": "https://web.archive.org/web/1/x"})
      self.assertEqual(ARL.archiv(PDF, p), "")
      self.assertEqual(ARL.zuordnung(p), {"https://anderes.example/": "https://web.archive.org/web/1/x"})

   def test_fehlende_und_kaputte_datei(self):
      self.assertEqual(ARL.zuordnung(os.path.join(os.environ["HOME"], "gibtsnicht.toml")), {})
      p = os.path.join(os.environ["HOME"], "kaputt.toml")
      with open(p, "w", encoding="utf-8") as fh:
         fh.write("[links\n= =")
      self.assertEqual(ARL.zuordnung(p), {})
      alt = ARL.DATEI
      try:
         ARL.DATEI = p
         ARL._CACHE.clear()
         v = dict(K.vorlage("panasonic-eneloop-bk3mcce-aa-1900"))
         h = K.html(v)
         self.assertIn("href='%s'" % PDF, h)
         self.assertNotIn("Archivkopie", h)
         self.assertEqual(ARL.api_felder(PDF)["quelle_archiv"], "")
      finally:
         ARL.DATEI = alt
         ARL._CACHE.clear()


if __name__ == "__main__":
   unittest.main()
