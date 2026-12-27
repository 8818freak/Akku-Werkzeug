# -*- coding: utf-8 -*-
# Mac-App 0.6.0: Etiketten ohne Bildschirm (eigener PDF-Schreiber, CUPS-Druck über Attrappe, HTTP-Recht „drucken“).
# Nie echt drucken: drucken.ausfuehren wird ersetzt. Nur 127.0.0.1.
# headless labels: own PDF writer, CUPS printing via a fake, HTTP right "drucken". Never prints for real.
import json, os, subprocess, sys, unittest, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")

from pyalc7t import etiketten_pdf as P, etiketten_bauform as EB, drucken as DR, httpdienst as H, zustand as Z

TOKEN = "testtoken-1234567890"
DATEN = dict(name="eneloop pro", cnenn=0.9, gemessen=0.85, gemessen_am="12/26", kaufdatum="03/2024", typ="NiMH")


class LpAttrappe(object):
   """Ersetzt lpstat/lp/lpoptions; merkt Aufrufe und PDF-Inhalte. / fake CUPS tools."""
   def __init__(self, drucker=("DYMO_LabelWriter_320", "Buero")):
      self.drucker = drucker; self.aufrufe = []; self.pdfs = []

   def __call__(self, befehl):
      self.aufrufe.append(list(befehl))
      if befehl[:2] == ["lpstat", "-e"]:
         return 0, "\n".join(self.drucker) + "\n"
      if befehl[:2] == ["lpstat", "-d"]:
         return 0, "system default destination: Buero\n"
      if befehl[0] == "lpoptions":
         return 0, "PageSize/Media Size: w72h72 *w79h252 w167h288\nResolution/Resolution: *300dpi\n"
      if befehl[0] == "lp":
         with open(befehl[-1], "rb") as f:
            self.pdfs.append(f.read())
         return 0, "request id is %s-%d (1 file(s))\n" % (befehl[2], len(self.pdfs))
      return 1, "unbekannt"


class PdfOhneQt(unittest.TestCase):
   def test_kein_qt_geladen(self):
      code = ("import sys; sys.modules['PySide6'] = None\n"
              "from pyalc7t import etiketten_pdf as P\n"
              "d = dict(name='x', cnenn=1.0)\n"
              "r, n, ppd = P.pdf_bytes(['1', '2', '3'], dict(bauform='AAA', medium='dymo11353'), daten={'1': d, '2': d, '3': d})\n"
              "assert r.startswith(b'%PDF-1.4') and n == 2 and ppd == 'w72h72', (n, ppd)\n"
              "print('OK')")
      r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         env=dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(__file__), "..", "src")))
      self.assertIn("OK", r.stdout, r.stderr)

   def test_aufbau_und_seiten(self):
      roh, n, ppd = P.pdf_bytes(["A-17"], dict(bauform="D", medium="ptouch12"), daten={"A-17": DATEN})
      self.assertEqual(n, 1); self.assertEqual(ppd, "")
      self.assertIn(b"/MediaBox [0 0 ", roh); self.assertIn(b"/Helvetica-Bold", roh)
      self.assertTrue(roh.rstrip().endswith(b"%%EOF"))
      # xref-Lagen stimmen / xref offsets are right
      xref = int(roh.rsplit(b"startxref", 1)[1].split()[0])
      self.assertTrue(roh[xref:].startswith(b"xref"))
      zeilen = roh[xref:].split(b"\n")
      anzahl = int(zeilen[1].split()[1])
      for i in range(1, anzahl):
         lage = int(zeilen[2 + i].split()[0])
         self.assertTrue(roh[lage:].startswith(b"%d 0 obj" % i), i)

   def test_seitengroesse_wie_qt(self):
      seite, seiten, ppd = P.seitenplan(["1", "2", "3"], dict(bauform="AAA", medium="dymo11353"),
                                        daten={"1": DATEN, "2": DATEN, "3": DATEN})
      self.assertEqual([len(s) for s in seiten], [2, 1]); self.assertEqual(ppd, "w72h72")
      self.assertEqual(seite, tuple(EB.MEDIEN["dymo11353"]["seite"]))
      seite, seiten, _ = P.seitenplan(["1"] * 3, dict(bauform="AA", art="flach", medium="bogen:L4731"),
                                      daten={"1": DATEN})
      self.assertEqual(seite, EB.A4); self.assertEqual(len(seiten), 1)

   def test_text_einpassen_und_kuerzen(self):
      g, t = P._passend(dict(b=10.0, h=3.0, text="eine sehr lange Bezeichnung", fett=False))
      self.assertTrue(t.endswith("…")); self.assertGreaterEqual(g, 1.5)
      self.assertLessEqual(P.breite(t, False, g), 10.0 + 1e-6)
      g, t = P._passend(dict(b=30.0, h=5.0, text="AA", fett=True))
      self.assertEqual(t, "AA")

   def test_umlaute_und_klammern(self):
      self.assertEqual(P._kodieren("Größe (ä)"), b"Gr\xf6\xdfe \\(\xe4\\)")

   def test_pypdf_liest(self):
      try:
         import pypdf
      except ImportError:
         self.skipTest("pypdf fehlt")
      import io
      roh, _, _ = P.pdf_bytes(["B-4711"], dict(bauform="AA", medium="dymo11355"), daten={"B-4711": DATEN})
      r = pypdf.PdfReader(io.BytesIO(roh))
      self.assertIn("B-4711", r.pages[0].extract_text())


EB_STANDARD_AA = dict(bauform="AA", art="wickel")


class Drucken(unittest.TestCase):
   def setUp(self):
      self.lp = LpAttrappe(); DR.ausfuehren = self.lp

   def tearDown(self):
      DR.ausfuehren = DR._ausfuehren_echt

   def test_drucker_liste(self):
      l = DR.drucker_liste()
      self.assertEqual([d["name"] for d in l], ["DYMO_LabelWriter_320", "Buero"])
      self.assertTrue(l[0]["dymo"]); self.assertTrue(l[1]["standard"])

   def test_unbekannter_drucker(self):
      e = DR.etikett_drucken(["1"], "Fremd", daten={"1": DATEN})
      self.assertFalse(e["ok"]); self.assertIn("nicht eingerichtet", e["meldung"])
      self.assertFalse([a for a in self.lp.aufrufe if a[0] == "lp"])

   def test_dymo_mit_ppd_seite(self):
      e = DR.etikett_drucken(["1", "2"], "DYMO_LabelWriter_320", vorlage="dymo11353", daten={"1": DATEN, "2": DATEN})
      self.assertTrue(e["ok"], e)
      lp = [a for a in self.lp.aufrufe if a[0] == "lp"]
      self.assertEqual(len(lp), 1); self.assertIn("PageSize=w72h72", lp[0])
      self.assertTrue(self.lp.pdfs[0].startswith(b"%PDF"))
      self.assertFalse(os.path.exists(lp[0][-1]))        # Zwischendatei gelöscht / temp file removed

   def test_ohne_ppd_seite_eigenes_mass(self):
      e = DR.etikett_drucken(["1"], "Buero", vorlage="ptouch12", daten={"1": DATEN})
      self.assertTrue(e["ok"], e)
      lp = [a for a in self.lp.aufrufe if a[0] == "lp"][0]
      self.assertFalse(any(x.startswith("PageSize=") for x in lp))

   def test_fehler_von_lp(self):
      DR.ausfuehren = lambda b: (0, "Buero\n") if b[:2] == ["lpstat", "-e"] else ((1, "lp: kaputt") if b[0] == "lp" else (0, ""))
      e = DR.etikett_drucken(["1"], "Buero", vorlage="ptouch12", daten={"1": DATEN})
      self.assertFalse(e["ok"]); self.assertIn("kaputt", e["meldung"])

   def test_profil_raten(self):
      self.assertEqual(DR.profil_raten("DYMO_LabelWriter_450"), "dymo4xx")
      self.assertEqual(DR.profil_raten("DYMO_LabelWriter_550"), "dymo5xx")
      self.assertEqual(DR.profil_raten("Brother_QL-700"), "brother_ql")
      self.assertEqual(DR.profil_raten("Brother_PT-P750W"), "ptouch")
      self.assertEqual(DR.profil_raten("Zebra_ZD420"), "zebra203")
      self.assertEqual(DR.profil_raten("Buero"), "")

   def test_zebra_zpl_roh(self):
      self.lp.drucker = ["Zebra_ZD420"]
      e = DR.etikett_drucken(["1"], "Zebra_ZD420", daten={"1": DATEN})
      self.assertTrue(e["ok"], e)
      lp = [a for a in self.lp.aufrufe if a[0] == "lp"][0]
      self.assertIn("raw", lp)
      z = self.lp.pdfs[0].decode()
      self.assertTrue(z.startswith("^XA")); self.assertIn("^BXN,", z); self.assertIn("^FDAW:1^FS", z)
      self.assertTrue(z.rstrip().endswith("^XZ"))

   def test_zpl_feld_bereinigt(self):
      from pyalc7t import etiketten_zpl
      z = etiketten_zpl.zpl(["1"], dict(EB_STANDARD_AA, drucker="zebra203", medium="zebra51x25"),
                            dict(name="Böse^XZ~JR", cnenn=1.0))
      self.assertEqual(z.count("^XZ"), 1); self.assertNotIn("~JR", z)

   def test_beliebiger_drucker_ppd_groesse(self):
      self.lp.drucker = ["Etikettendrucker"]
      e = DR.etikett_drucken(["1"], "Etikettendrucker", daten={"1": DATEN})
      self.assertTrue(e["ok"], e)
      lp = [a for a in self.lp.aufrufe if a[0] == "lp"][0]
      self.assertIn("PageSize=w72h72", lp)                # erste Größe aus dem PPD / first PPD size

   def test_vorlage_unbekannt(self):
      with self.assertRaises(ValueError):
         DR.vorlage_fuer("1", None, "gibtsnicht")


class HttpDrucken(unittest.TestCase):
   def setUp(self):
      self.lp = LpAttrappe(); DR.ausfuehren = self.lp
      self.z = Z.Zustand(); self.z.setzen([], {})
      self.srv = H.Server(self.z, dict(port=0, token=TOKEN, webseite=True))
      self.srv.starten()
      self.basis = "http://127.0.0.1:%d" % self.srv.port()

   def tearDown(self):
      self.srv.stoppen(); DR.ausfuehren = DR._ausfuehren_echt

   def hole(self, pfad, daten=None):
      r = urllib.request.Request(self.basis + pfad, method="POST" if daten is not None else "GET",
                                 data=json.dumps(daten).encode() if daten is not None else None)
      r.add_header("Authorization", "Bearer " + TOKEN)
      try:
         with urllib.request.urlopen(r, timeout=5) as a:
            return a.status, json.loads(a.read())
      except urllib.error.HTTPError as e:
         return e.code, json.loads(e.read())

   def test_ab_werk_aus(self):
      self.assertEqual(self.hole("/api/v1/drucker")[0], 403)
      self.assertEqual(self.hole("/api/v1/etikett", dict(akkus=["1"], drucker="Buero"))[0], 403)
      self.assertEqual(self.lp.aufrufe, [])
      self.assertFalse(self.hole("/api/v1/info")[1]["drucken"])

   def test_erlaubt(self):
      self.srv.httpd.cfg["drucken"] = True
      c, d = self.hole("/api/v1/drucker")
      self.assertEqual(c, 200); self.assertEqual(len(d["drucker"]), 2)
      c, d = self.hole("/api/v1/etikett", dict(akkus=["77"], drucker="DYMO_LabelWriter_320", vorlage="dymo11353"))
      self.assertEqual(c, 200, d); self.assertTrue(d["ok"])
      self.assertEqual(len(self.lp.pdfs), 1)
      self.assertEqual(self.hole("/api/v1/etikett")[0], 405)               # GET / GET not allowed
      self.assertEqual(self.hole("/api/v1/etikett", dict(akkus="1", drucker="Buero"))[0], 400)
      self.assertEqual(self.hole("/api/v1/status")[1]["drucken"], True)


if __name__ == "__main__":
   unittest.main()
