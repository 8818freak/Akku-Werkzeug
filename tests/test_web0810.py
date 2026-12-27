# -*- coding: utf-8 -*-
# Mac-App 0.8.10 (0.9 Teil 2): Webseite „wie aus einem Guß“ – alle Seiten zweisprachig aus dem Textkatalog
# (data-t/t()), gemeinsame Gestaltung (CSS aus gestaltung.toml, Favicon, Zustandssymbole), gleiche Gliederung, neue
# Seiten /akkus, /akku?nr=, /meldungen; JavaScript syntaktisch geprüft (JavaScriptCore, falls vorhanden).
# Eigenes HOME, offscreen, nur 127.0.0.1, nie echt drucken.
# 0.8.10: web page "all of a piece" – bilingual pages from the catalogue, shared design, same navigation, new pages;
# JavaScript syntax checked (JavaScriptCore if present). Loopback only, no printing.
import json, os, re, subprocess, sys, tempfile, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-web0810-abcdef"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
SEITEN = ("/", "/lotse", "/akkus", "/akku?nr=1", "/auswertung", "/meldungen", "/konto", "/akku-neu", "/kiosk")
GLIEDERUNG = ['href="/"', 'href="/lotse"', 'href="/akkus"', 'href="/auswertung"', 'href="/meldungen"',
              'href="/konto"']


class Webseite(unittest.TestCase):
   @classmethod
   def setUpClass(cls):
      from pyalc7t.alccore import CONFIG_VERSION
      from pyalc7t.alcconfig import ALCCONFIG
      try:
         ALCCONFIG.open("pyalc7t", CONFIG_VERSION, 0)
      except Exception:
         pass
      from pyalc7t import httpdienst as H, zustand as Z
      z = Z.Zustand(); z.setzen([], {})
      cls.srv = H.Server(z, dict(port=0, token=TOKEN, steuern=False, webseite=True, drucken=False, akkus=True), None)
      cls.srv.starten()

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()

   def hole(self, pfad, mit_token=True):
      r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.srv.port(), pfad))
      if mit_token:
         r.add_header("Authorization", "Bearer " + TOKEN)
      try:
         with urllib.request.urlopen(r, timeout=20) as a:
            return a.status, a.read().decode("utf-8")
      except urllib.error.HTTPError as x:
         return x.code, x.read().decode("utf-8", "replace")

   def test_seiten_gemeinsam(self):
      """Jede Seite: Favicon, gemeinsames CSS eingesetzt, Symbole eingesetzt, Sprachumschalter, kein Token im HTML.
      every page: favicon, shared CSS inserted, symbols inserted, language switch, no token in the HTML."""
      from pyalc7t import gestaltung as G
      for p in SEITEN:
         c, html = self.hole(p, mit_token=False)
         self.assertEqual(c, 200, p)
         self.assertIn('<link rel="icon" href="/favicon.png">', html, p)
         self.assertIn('<img src="/favicon.png"', html, p)
         self.assertIn(".s5{background:%s" % G.zustand(5)["farbe"], html, p)          # aus gestaltung.toml
         self.assertNotIn("/*SYMBOLE*/", html, p)
         self.assertIn(G.zustand(5)["symbol"], html, p)
         self.assertIn('id="sprachknopf"', html, p)
         self.assertIn("/texte.json?sprache=", html, p)
         self.assertIn("lang=", html, p)
         self.assertNotIn(TOKEN, html, p)

   def test_gliederung(self):
      """Volle Seiten: gleiche Gliederung in gleicher Reihenfolge, aktive Seite markiert; Bedienfeld schlank.
      full pages: same navigation in the same order, active page marked; kiosk slim."""
      for p in ("/", "/lotse", "/akkus", "/akku?nr=1", "/auswertung", "/meldungen", "/konto", "/akku-neu"):
         html = self.hole(p)[1]
         nav = html[html.index('<nav class="haupt">'):html.index("</nav>")]
         lagen = [nav.find(a) for a in GLIEDERUNG]
         self.assertTrue(all(x >= 0 for x in lagen), (p, lagen))
         self.assertEqual(lagen, sorted(lagen), p)
         self.assertIn('class="aktiv"', nav, p)
         self.assertIn('href="/hilfe', nav, p)
      kiosk = self.hole("/kiosk")[1]
      self.assertNotIn('href="/akkus"', kiosk[:kiosk.index("</nav>")])

   def test_schluessel_im_katalog(self):
      """Alle data-t/data-tp/data-tt und t("…")-Schlüssel stehen im Katalog; Katalog ohne Fehler.
      all keys used by the pages exist in the catalogue; catalogue without errors."""
      from pyalc7t import texte as T
      T.neu_laden()
      self.assertEqual(T.pruefen(), [])
      bereiche = set(k.split(".")[0] for k in T.alle("de"))
      muster = re.compile(r'["\']((?:%s)\.[a-z0-9_]+)["\']' % "|".join(sorted(bereiche)))
      for p in SEITEN:
         html = self.hole(p)[1]
         for k in set(muster.findall(html)):
            self.assertTrue(T.hat(k), "%s: %s" % (p, k))
      for k in ("web.bitte_anmelden", "w_akku.zur_liste", "w_start.akku_oeffnen"):
         self.assertNotEqual(T.t(k, "de"), T.t(k, "en"), k)

   def test_web_toml_ohne_doppelte(self):
      """web.toml: kein Schlüssel, der schon in katalog.toml steht. / no key that is already in katalog.toml."""
      from pyalc7t import texte as T
      ordner = os.path.join(os.path.dirname(HIER), "src", "pyalc7t", "texte", "de")   # 0.9.1: je Sprache ein Ordner / one folder per language
      kat, web = T._toml(os.path.join(ordner, "katalog.toml")), T._toml(os.path.join(ordner, "web.toml"))
      k1 = {"%s.%s" % (b, k) for b, d in kat.items() if isinstance(d, dict) for k in d}
      k2 = {"%s.%s" % (b, k) for b, d in web.items() if isinstance(d, dict) for k in d}
      self.assertEqual(k1 & k2, set())
      self.assertGreater(len(k2), 100)

   def test_texte_beider_sprachen(self):
      c, d = self.hole("/texte.json?sprache=en", mit_token=False)
      d = json.loads(d)
      self.assertEqual(d["texte"]["w_start.akku_oeffnen"], "Open battery")
      self.assertEqual(d["texte"]["nav.einstellungen_konto"], "Settings/Account")
      c, d = self.hole("/texte.json?sprache=de", mit_token=False)
      self.assertEqual(json.loads(d)["texte"]["w_start.akku_oeffnen"], "Akku öffnen")

   def test_akkus_seite_inhalt(self):
      """/akkus nutzt die API für Sortieren/Filtern/Merken, Wo-Suche und Typsuche; /akku das Detail.
      /akkus uses the API for sort/filter/remember, where-search and type search; /akku the detail."""
      html = self.hole("/akkus")[1]
      for t in ("ansicht=1", "merken=1", "&sort=", "richtung", "wo?text=", "akkutypen/suche?quelle=", 'href="/akku-neu"',
                "f_chemie", "f_akkutyp", "f_zustand", "f_faellig", "f_im_geraet", "f_herkunft", "f_ausgemustert",
                "f_einsatzort", "f_suche", "min-height", "ts_kapazitaet_von", "ts_stecker", "exakt", "balken"):
         self.assertIn(t, html, t)
      self.assertNotIn(".sort(", html)                                     # nie im Browser sortieren / never sort here
      d = self.hole("/akku?nr=1")[1]
      for t in ("/bericht", "createObjectURL", "/kurve", "/einsatzort", "/bearbeiten", "darf_aendern", "darf_drucken",
                "datalist", "var(--k-u)", "var(--k-i)", '"etikett"', "/lotse?akku="):
         self.assertIn(t, d, t)
      start = self.hole("/")[1]
      self.assertIn("/akku?nr=", start)
      self.assertIn("w_start.akku_oeffnen", start)

   def test_konto_ohne_einrichtung(self):
      """Konto-Seite auch beim reinen Token-Zugang (Sprache im Browser). / account page with token-only access."""
      c, html = self.hole("/konto")
      self.assertEqual(c, 200)
      self.assertIn("sp_wahl", html); self.assertIn("akkusprache", html)
      self.assertEqual(self.hole("/gibtsnicht")[0], 404)

   @unittest.skipUnless(os.path.exists(JSC), "JavaScriptCore fehlt / missing")
   def test_javascript_syntax(self):
      """Skripte aller Seiten (so wie ausgeliefert) per JavaScriptCore übersetzen. / compile all page scripts."""
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      for p in SEITEN:
         html = self.hole(p)[1]
         for i, js in enumerate(re.findall(r"<script>(.*?)</script>", html, re.S)):
            f = os.path.join(d, "s%d.js" % i)
            with open(f, "w", encoding="utf-8") as h:
               h.write(js)
            pruef = os.path.join(d, "pruef.js")
            with open(pruef, "w", encoding="utf-8") as h:
               h.write("new Function(readFile(%s)); print('OK');" % json.dumps(f))
            r = subprocess.run([JSC, pruef], capture_output=True, text=True, timeout=30)
            self.assertEqual(r.stdout.strip(), "OK", "%s: %s" % (p, r.stderr[:300]))


if __name__ == "__main__":
   unittest.main()
