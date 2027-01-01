# -*- coding: utf-8 -*-
# Mac-App 0.9.4: Verweise in den Handbuch-PDFs (werkzeuge/pdf_verweise.py, werkzeuge/pdf_fusszeile.py).
# Mac app 0.9.4: links in the manual PDFs.
# Prüft: file://-Verweise werden zu internen Sprüngen bzw. relativen GoToR-Sprüngen, die Prüfung schlägt bei
# file:// und absoluten Pfaden an, die Druckkopie bekommt Ziel-Anker für jede id, die Bauskripte rufen die Prüfung.
# Checks: file:// links become internal jumps or relative GoToR jumps, the check fails on file:// and absolute
# paths, the print copy gets destination anchors for every id, the build scripts call the check.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
WERK = os.path.join(HIER, "..", "werkzeuge")
sys.path.insert(0, os.path.join(HIER, "..", "src"))
sys.path.insert(0, WERK)
import pdf_verweise as PV   # noqa: E402
import pdf_fusszeile as PF  # noqa: E402

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
QPDF = shutil.which("qpdf") or next((p for p in ("/usr/local/bin/qpdf", "/opt/homebrew/bin/qpdf")
                                     if os.path.exists(p)), None)


def mini_pdf(pfad, aktionen, ziele=()):
   """Kleinste PDF mit einer Seite, je Aktion einer Verweisfläche und benannten Zielen.
   smallest PDF with one page, one link area per action and named destinations."""
   objekte = ["<< /Type /Catalog /Pages 2 0 R /Dests 3 0 R >>",
              "<< /Type /Pages /Kids [4 0 R] /Count 1 >>",
              "<< %s >>" % " ".join("/%s [4 0 R /XYZ 0 800 0]" % z for z in ziele),
              "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Annots [%s] >>"
              % " ".join("%d 0 R" % (5 + i) for i in range(len(aktionen)))]
   for i, a in enumerate(aktionen):
      objekte.append("<< /Type /Annot /Subtype /Link /Rect [10 %d 200 %d] /Border [0 0 0] %s >>"
                     % (700 - 20 * i, 715 - 20 * i, a))
   daten = b"%PDF-1.4\n"
   stellen = []
   for n, o in enumerate(objekte, 1):
      stellen.append(len(daten))
      daten += b"%d 0 obj\n%s\nendobj\n" % (n, o.encode("latin-1"))
   x = len(daten)
   daten += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objekte) + 1)
   daten += b"".join(b"%010d 00000 n \n" % s for s in stellen)
   daten += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objekte) + 1, x)
   os.makedirs(os.path.dirname(pfad), exist_ok=True)
   with open(pfad, "wb") as fh:
      fh.write(daten)


def uri(u):
   return "/A << /S /URI /URI (%s) >>" % u


class Grundlagen(unittest.TestCase):
   def test_titel_wie_programm(self):
      from pyalc7t import pyalc7tmain as M
      self.assertEqual(PV.TITEL, {k: str(v) for k, v in M.HANDBUCH_TITEL.items()})

   def test_ziel_anker_in_druckkopie(self):
      t = PF.ziel_anker('<h2 id="a">A</h2><p id="b&amp;c">x</p><h3 id="a">dup</h3>')
      self.assertIn('style="display:none"', t)
      self.assertIn('<a href="#a"></a>', t)
      self.assertIn('<a href="#b&amp;c"></a>', t)
      self.assertEqual(t.count('href="#a"'), 1)
      self.assertEqual(PF.ziel_anker("<p>ohne</p>"), "")

   def test_druckkopie_hat_anker_und_fusszeile(self):
      with tempfile.TemporaryDirectory() as t:
         q, k = os.path.join(t, "q.html"), os.path.join(t, "k.html")
         with open(q, "w", encoding="utf-8") as fh:
            fh.write('<html><head></head><body><h1 id="x">X</h1></body></html>')
         self.assertEqual(PF.main([q, k, "de", "0.9.4", "2026-12-31"]), 0)
         text = open(k, encoding="utf-8").read()
         self.assertIn("@bottom-center", text)
         self.assertIn('<a href="#x"></a></div>\n</body>', text)

   def test_bauskripte_rufen_pruefung(self):
      for n, muster in (("handbuecher_pdf.sh", "pdf_verweise.py $M || exit 1"),
                        ("kurzbeschreibung_pdf.sh", "pdf_verweise.py --pruefen"),
                        ("lexikon_erzeugen.py", "pdf_verweise.alle(")):
         with open(os.path.join(WERK, n), encoding="utf-8") as fh:
            self.assertIn(muster, fh.read(), n)


@unittest.skipUnless(QPDF, "qpdf fehlt / qpdf missing")
class MitQpdf(unittest.TestCase):
   def setUp(self):
      self.t = tempfile.mkdtemp()
      self.addCleanup(shutil.rmtree, self.t, True)
      self.m = os.path.join(self.t, "Manual")
      self.b = os.path.join(self.m, "bedienung", "Mathias Akku-Werkzeug Bedienungsanleitung V 0.9.4 2026-12.pdf")
      self.e = os.path.join(self.m, "einrichtung",
                            "Mathias Akku-Werkzeug Einrichtung und Verwaltung V 0.9.4 2026-12.pdf")
      self.e_en = os.path.join(self.m, "einrichtung",
                               "Mathias Akku-Werkzeug Einrichtung und Verwaltung V 0.9.4 [EN] 2026-12.pdf")

   def test_pruefung_schlaegt_bei_file_an(self):
      mini_pdf(self.b, [uri("file:///Users/jemand/Projekt/Manual/einrichtung/einrichtung.de.html#rolle")])
      z, f = PV.pruefen(self.b)
      self.assertEqual(z["file"], 1)
      self.assertTrue(f)
      self.assertEqual(PV.main(["--pruefen", self.b]), 1)

   def test_pruefung_schlaegt_bei_absolutem_pfad_an(self):
      for a in ("/A << /S /GoToR /F (/Users/jemand/x.pdf) /D [0 /Fit] >>",
                "/A << /S /GoToR /F (C:\\\\Daten\\\\x.pdf) /D [0 /Fit] >>"):
         mini_pdf(self.b, [a])
         self.assertTrue(PV.pruefen(self.b)[1], a)

   def test_web_und_interne_ziele_in_ordnung(self):
      mini_pdf(self.b, [uri("https://example.org/"), "/Dest /da"], ziele=["da"])
      z, f = PV.pruefen(self.b)
      self.assertEqual(f, [])
      self.assertEqual((z["web"], z["intern"], z["file"]), (1, 1, 0))
      mini_pdf(self.b, ["/Dest /fehlt"], ziele=["da"])
      self.assertTrue(PV.pruefen(self.b)[1])

   def test_umschreiben(self):
      basis = "file:///Users/jemand/Projekt/src/pyalc7t/Manual/"
      mini_pdf(self.b, [uri(basis + "einrichtung/einrichtung.de.html#rolle"),
                        uri(basis + "einrichtung/einrichtung.de.html"),
                        uri(basis + "bedienung/bedienung.de.html#selbst"),
                        uri("https://example.org/")], ziele=["selbst"])
      mini_pdf(self.e, [], ziele=["rolle"])
      mini_pdf(self.e_en, [], ziele=["rolle"])
      self.assertEqual(PV.alle(self.m), 0)
      z, f = PV.pruefen(self.b, PV._ziel_speicher())
      self.assertEqual(f, [])
      self.assertEqual((z["intern"], z["andere_pdf"], z["web"], z["file"]), (1, 2, 1, 0))
      o = PV.lesen(self.b)
      gotor = [v["value"]["/A"] for v in o.values() if isinstance(v.get("value"), dict)
               and isinstance(v["value"].get("/A"), dict) and v["value"]["/A"].get("/S") == "/GoToR"]
      self.assertEqual(PV._text(gotor[0]["/F"]["/F"]), "../einrichtung/" + os.path.basename(self.e))
      self.assertIn("/rolle", [g["/D"] for g in gotor])
      with open(self.b, "rb") as fh:
         self.assertNotIn(b"/Users/", fh.read())
      # DE: zweiter Lauf ändert nichts mehr / EN: a second run changes nothing
      self.assertEqual(PV.alle(self.m), 0)

   def test_fehlendes_ziel_im_anderen_pdf(self):
      mini_pdf(self.b, [uri("file:///x/Manual/einrichtung/einrichtung.de.html#gibtsnicht")])
      mini_pdf(self.e, [], ziele=["rolle"])
      self.assertEqual(PV.alle(self.m), 1)

   def test_unbekanntes_file_ziel(self):
      mini_pdf(self.b, [uri("file:///x/bilder/bild.png")])
      self.assertEqual(PV.alle(self.m), 1)

   def test_weitergabe(self):
      """Mac-App 0.9.4: Weitergabe-Kopien – GoToR → Downloadbereich, intern und Web bleiben, Quellen unverändert.
      Mac app 0.9.4: hand-out copies – GoToR → download area, internal and web stay, sources unchanged."""
      basis = "file:///Users/jemand/Projekt/src/pyalc7t/Manual/"
      mini_pdf(self.b, [uri(basis + "einrichtung/einrichtung.de.html#rolle"),
                        uri(basis + "einrichtung/einrichtung.de.html"),
                        uri(basis + "bedienung/bedienung.de.html#selbst"),
                        uri("https://example.org/")], ziele=["selbst"])
      mini_pdf(self.e, [], ziele=["rolle"])
      mini_pdf(self.e_en, [], ziele=["rolle"])
      self.assertEqual(PV.alle(self.m), 0)
      with open(self.b, "rb") as fh:
         vorher = fh.read()
      a, g = os.path.join(self.t, "archiv"), os.path.join(self.t, "archiv", "_github", "assets")
      self.assertEqual(PV.main(["--weitergabe", self.m, a, g]), 0)
      with open(self.b, "rb") as fh:
         self.assertEqual(fh.read(), vorher)
      self.assertEqual(sorted(n for n in os.listdir(a) if n.endswith(".pdf")), [
         "Mathias Akku-Werkzeug Ver. 0.9.4 Bedienungsanleitung 2026-12-#00-00#.pdf",
         "Mathias Akku-Werkzeug Ver. 0.9.4 Einrichtung und Verwaltung 2026-12-#00-00#.pdf",
         "Mathias Akku-Werkzeug Ver. 0.9.4 Einrichtung und Verwaltung EN 2026-12-#00-00#.pdf"])
      self.assertEqual(sorted(os.listdir(g)), ["Akku-Werkzeug-0.9.4-Bedienungsanleitung-DE.pdf",
                                               "Akku-Werkzeug-0.9.4-Einrichtung-und-Verwaltung-DE.pdf",
                                               "Akku-Werkzeug-0.9.4-Einrichtung-und-Verwaltung-EN.pdf"])
      k = os.path.join(a, "Mathias Akku-Werkzeug Ver. 0.9.4 Bedienungsanleitung 2026-12-#00-00#.pdf")
      z, f = PV.pruefen(k, weitergabe=True)
      self.assertEqual(f, [])
      self.assertEqual((z["intern"], z["andere_pdf"], z["download"], z["web"], z["file"]), (1, 0, 2, 1, 0))
      uris = [PV._text(v["value"]["/A"]["/URI"]) for v in PV.lesen(k).values()
              if isinstance(v.get("value"), dict) and isinstance(v["value"].get("/A"), dict)
              and v["value"]["/A"].get("/S") == "/URI"]
      self.assertEqual(sorted(uris), sorted([PV.DOWNLOAD_URL] * 2 + ["https://example.org/"]))
      self.assertTrue(PV.DOWNLOAD_URL.startswith("https://") and "#" not in PV.DOWNLOAD_URL)
      # DE: GoToR in einer Weitergabe-Kopie ist ein Fehler, im Programmpaket nicht
      # EN: GoToR in a hand-out copy is an error, in the program package not
      self.assertTrue(PV.pruefen(self.b, weitergabe=True)[1])
      self.assertEqual(PV.pruefen(self.b)[1], [])

   def test_weitergabe_verlangt_richtiggestellte_quelle(self):
      mini_pdf(self.b, [uri("file:///x/Manual/einrichtung/einrichtung.de.html#rolle")])
      self.assertEqual(PV.weitergabe(self.m, os.path.join(self.t, "archiv")), 1)

   def test_weitergabe_skript(self):
      with open(os.path.join(WERK, "pdf_weitergabe.sh"), encoding="utf-8") as fh:
         self.assertIn('pdf_verweise.py --weitergabe "$M" "$Z" "$Z/_github/assets"', fh.read())

   @unittest.skipUnless(os.path.exists(CHROME), "Chrome fehlt / Chrome missing")
   def test_chrome_beispiel(self):
      """Kleines Beispiel wie handbuecher_pdf.sh: Chrome-PDF → umschreiben → kein file://, Ziele vorhanden.
      small example like handbuecher_pdf.sh: Chrome PDF → rewrite → no file://, destinations present."""
      seiten = {"bedienung": '<h1 id="oben">B</h1><p><a href="#unten">intern</a> '
                             '<a href="../einrichtung/einrichtung.de.html#rolle">E</a> '
                             '<a href="https://example.org/">Web</a></p><h2 id="unten">U</h2>',
                "einrichtung": '<h1 id="kopf">E</h1><p>Text</p><h2 id="rolle">Rolle</h2>'}
      prof = os.path.join(self.t, "prof")
      for o, rumpf in seiten.items():
         d = os.path.join(self.m, o)
         os.makedirs(d, exist_ok=True)
         q = os.path.join(d, "%s.de.html" % o)
         with open(q, "w", encoding="utf-8") as fh:
            fh.write("<!DOCTYPE html><html><head><meta charset='utf-8'><title>%s</title></head><body>%s</body></html>"
                     % (o, rumpf))
         k = os.path.join(d, ".pdfdruck_%s.de.html" % o)
         self.assertEqual(PF.main([q, k, "de", "0.9.4", "2026-12-31"]), 0)
         ziel = self.b if o == "bedienung" else self.e
         subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                         "--user-data-dir=" + prof, "--no-first-run", "--generate-pdf-document-outline",
                         "--run-all-compositor-stages-before-draw", "--virtual-time-budget=5000",
                         "--print-to-pdf=" + ziel, "file://" + k],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
         self.assertTrue(os.path.exists(ziel), ziel)
      self.assertEqual(PV.main(["--pruefen", self.b]), 1)     # DE: vorher file:// / EN: file:// before
      self.assertIn("rolle", PV.ziele(PV.lesen(self.e)))       # DE: Ziel-Anker wirkt / EN: anchor works
      self.assertEqual(PV.alle(self.m), 0)
      z, f = PV.pruefen(self.b, PV._ziel_speicher())
      self.assertEqual(f, [])
      self.assertEqual((z["andere_pdf"], z["web"], z["file"]), (1, 1, 0))
      self.assertGreaterEqual(z["intern"], 1)


if __name__ == "__main__":
   unittest.main()
