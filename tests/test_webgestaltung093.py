# -*- coding: utf-8 -*-
# Mac-App 0.9.3: Gestaltungs-Durchgang der Webseite – Rechte-Matrix auf /konto (eine Spalte je Recht, Überschriften
# aus dem Katalog), eine Knopf-Familie (normal/primaer/gefahr), Gruppen wie QGroupBox aus gestaltung.toml, Hinweis im
# Desktop-Betrieb mit den echten Menünamen, Menüpunkt „Einrichtung“ im Dienst (auch nur mit Recht „aktualisieren“),
# Link „Ladelexikon“, keine fremden Ressourcen, JavaScript syntaktisch geprüft (node oder JavaScriptCore).
# Eigenes HOME, offscreen, nur 127.0.0.1 mit freiem Port, nie echt drucken.
# Mac app 0.9.3: web page design pass – rights matrix, one button family, groups like QGroupBox, desktop hint with the
# real menu names, "setup" menu item in the service, charging lexicon link, no foreign resources, JS syntax checked.
# Lizenz / licence: GPL v2 oder später / GPL v2 or later.
import json, os, re, shutil, subprocess, sys, tempfile, unittest, urllib.error, urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
WURZEL = os.path.dirname(HIER)
sys.path.insert(0, os.path.join(WURZEL, "src"))
if not os.environ.get("HOME", "").startswith(("/private/tmp", "/tmp")):
   raise SystemExit("Tests nur mit HOME im Scratch-Ordner starten / run tests only with a scratch HOME")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

TOKEN = "testtoken-093-webgestaltung"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/Current/Helpers/jsc"
SEITEN = ("/", "/lotse", "/akkus", "/akku?nr=1", "/auswertung", "/meldungen", "/konto", "/akku-neu", "/kiosk",
          "/geraete", "/zugaenge", "/einfach")
VOLL = ("/", "/lotse", "/akkus", "/akku?nr=1", "/auswertung", "/meldungen", "/konto", "/akku-neu", "/geraete",
        "/zugaenge")
KNOPF_KLASSEN = {"primaer", "gefahr", "gross", "riesig", "vorschlag", "rechts"}


def lesen(name):
   """Quelltext einer Programmdatei. / source text of a program file."""
   with open(os.path.join(WURZEL, "src", "pyalc7t", name), encoding="utf-8") as f:
      return f.read()


def hole(port, pfad, daten=None, schl=TOKEN):
   """HTTP-Anfrage an den Testdienst, Antwort als (Code, Text bzw. JSON).
   HTTP request to the test service, answer as (code, text or JSON)."""
   body = json.dumps(daten).encode() if daten is not None else None
   r = urllib.request.Request("http://127.0.0.1:%d%s" % (port, pfad), data=body,
                              method="POST" if body is not None else "GET")
   if schl:
      r.add_header("Authorization", "Bearer " + schl)
   try:
      with urllib.request.urlopen(r, timeout=20) as a:
         roh = a.read()
         return a.status, (json.loads(roh) if a.headers.get("Content-Type", "").startswith("application/json")
                           else roh.decode("utf-8"))
   except urllib.error.HTTPError as x:
      roh = x.read() or b"{}"
      try:
         return x.code, json.loads(roh)
      except ValueError:
         return x.code, roh.decode("utf-8", "replace")


def desktop_server():
   """Testdienst wie im Desktop-Programm mit Benutzeranmeldung. / test service like the desktop program."""
   from pyalc7t import httpdienst as H, konto as K, zustand as Z
   k = K.Konto(os.path.join(tempfile.mkdtemp(dir=os.environ["HOME"]), "Konto.json"))
   k.benutzer_anlegen("chef", "chef-chef-chef", "verwalter")
   z = Z.Zustand(); z.setzen([], {})
   srv = H.Server(z, dict(port=0, token=TOKEN, steuern=True, webseite=True, drucken=False, heimnetz=False,
                          benutzer=True), K.AppAnmeldung(k))
   srv.starten()
   return srv, k


class A_Gestaltung(unittest.TestCase):
   """Gemeinsames CSS und Knöpfe. / shared CSS and buttons."""

   @classmethod
   def setUpClass(cls):
      cls.srv, cls.konto = desktop_server()
      cls.html = {p: hole(cls.srv.port(), p, schl=None)[1] for p in SEITEN}

   @classmethod
   def tearDownClass(cls):
      cls.srv.stoppen()

   def test_css_aus_gestaltung(self):
      """Gruppen, Knopf-Familie, Kacheln, Schalter und Matrix kommen aus gestaltung.toml. / from gestaltung.toml."""
      from pyalc7t import gestaltung as G
      css = G.css()
      r = G.werte()["rahmen"]
      for t in ("--gruppe:%s" % r["gruppe"], "--kachel-rand:%dpx" % r["kachel_rand"], "button.primaer{",
                "button.gefahr{", ".karte>h2:first-child{", "input[type=checkbox].schalter", "table.matrix",
                ".kachel .band{", ".zs5{--zf:%s" % G.zustand(5)["farbe"], "prefers-color-scheme: dark", ".rechte{"):
         self.assertIn(t, css, t)
      # Desktop-Kachel und Webseite: gleicher Rand und gleiche Ecke wie in kachel.py / same as the desktop tile
      quelle = lesen("kachel.py")
      for n in ("kachel_rand", "kachel_ecke", "band_ecke"):
         self.assertIn('r.get("%s"' % n, quelle)

   def test_knopfklassen_einheitlich(self):
      """Jede Knopf-Klasse gehört zur gemeinsamen Familie; alte Klassen (haupt/warn/gruen) gibt es nicht mehr.
      every button class belongs to the shared family; old classes are gone."""
      from pyalc7t import httpdienst as H, webseiten as W
      quellen = [getattr(W, n) for n in dir(W) if n.isupper() and isinstance(getattr(W, n), str)] + [H.WEBSEITE]
      gefunden = set()
      for q in quellen:
         for m in re.finditer(r'<button[^>]*?class=\\?"([^"\\]*)', q):
            gefunden |= set(m.group(1).split())
      self.assertTrue({"primaer", "gefahr"} <= gefunden, gefunden)
      self.assertEqual(gefunden - KNOPF_KLASSEN, set())
      for p, h in self.html.items():
         self.assertNotRegex(h, r'<button[^>]*class=\\?"[^"]*\b(haupt|warn|gruen)\b', p)

   def test_keine_fremden_ressourcen(self):
      """Kein CDN, keine Webfonts, keine Skripte/Stile/Bilder von außen; CSP bleibt.
      no CDN, no web fonts, no outside scripts/styles/images; CSP stays."""
      from pyalc7t import gestaltung as G
      for p, h in list(self.html.items()) + [("/stil.css", G.css())]:
         self.assertNotRegex(h, r'(?i)<(script|link|img|iframe|source|video|audio)[^>]+(src|href)=["\']?(https?:)?//', p)
         self.assertNotRegex(h, r"(?i)@import|url\(\s*['\"]?(https?:)?//|@font-face|fonts\.googleapis|cdn\.", p)
         self.assertNotIn("<script src", h, p)
      r = urllib.request.urlopen("http://127.0.0.1:%d/konto" % self.srv.port(), timeout=10)
      self.assertIn("default-src 'self'", r.headers.get("Content-Security-Policy", ""))

   def test_lexikon_link(self):
      """Link „Ladelexikon“ neben dem Hilfe-„?“ auf allen Seiten außer der Einfach-Seite.
      link "charging lexicon" next to the help "?" on all pages except the simple page."""
      for p, h in self.html.items():
         nav = h[h.index('<nav class="haupt">'):h.index("</nav>")]
         if p == "/einfach":
            self.assertNotIn("/hilfe/lexikon", nav)
         else:
            self.assertIn('href="/hilfe/lexikon" target="_blank" data-t="lexikon093.link"', nav, p)

   def test_alte_web_schluessel_entfernt(self):
      """Unbenutzte Schlüssel mit „mindestens 10 Zeichen“ sind weg. / unused keys with "at least 10 characters" gone."""
      from pyalc7t import texte as T
      T.neu_laden()
      for k in ("w_einr.neues_passwort", "w_konto.neues", "w_konto.passwort_min", "w_konto.neues_passwort_fuer",
                "w_konto.gekoppelte_handys"):
         self.assertFalse(T.hat(k), k)
      self.assertEqual(T.pruefen(nur_keyed=False), [])

   @unittest.skipUnless(shutil.which("node") or os.path.exists(JSC), "weder node noch JavaScriptCore / neither")
   def test_javascript_syntax(self):
      """Ausgeliefertes JavaScript aller Seiten übersetzen (node --check, sonst JavaScriptCore).
      compile the delivered JavaScript of all pages (node --check, else JavaScriptCore)."""
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      node = shutil.which("node")
      for p, h in self.html.items():
         for i, js in enumerate(re.findall(r"<script>(.*?)</script>", h, re.S)):
            f = os.path.join(d, "s%d.js" % i)
            with open(f, "w", encoding="utf-8") as x:
               x.write(js)
            if node:
               r = subprocess.run([node, "--check", f], capture_output=True, text=True, timeout=30)
               self.assertEqual(r.returncode, 0, "%s: %s" % (p, r.stderr[:300]))
            else:
               pruef = os.path.join(d, "pruef.js")
               with open(pruef, "w", encoding="utf-8") as x:
                  x.write("new Function(readFile(%s)); print('OK');" % json.dumps(f))
               r = subprocess.run([JSC, pruef], capture_output=True, text=True, timeout=30)
               self.assertEqual(r.stdout.strip(), "OK", "%s: %s" % (p, r.stderr[:300]))


class B_Matrix(unittest.TestCase):
   """Rechte-Matrix auf /konto. / rights matrix on /konto."""

   def test_spalten_gleich_rechte(self):
      """Eine Spalte je Recht: feste Reihenfolge der Seite = konto.RECHTE, Überschriften DE groß, EN vorhanden.
      one column per right: the page's order = konto.RECHTE, headings capitalised in German, English present."""
      from pyalc7t import konto as K, texte as T, webseiten as W
      m = re.search(r"const RECHTE_REIHE = \[([^\]]*)\]", W.KONTO)
      reihe = re.findall(r'"([a-z]+)"', m.group(1))
      self.assertEqual(reihe, [r for r, _ in K.RECHTE])
      self.assertEqual(len(reihe), 7)
      for r in reihe:
         de, en = T.t("webg.recht_" + r, "de"), T.t("webg.recht_" + r, "en")
         self.assertTrue(de[:1].isupper() and en[:1].isupper(), r)
      self.assertEqual([T.t("webg.recht_" + r, "de") for r in reihe],
                       ["Lesen", "Steuern", "Drucken", "Akkus", "Einstellungen", "Aktualisieren", "Benutzer"])
      for t in ('class="matrix"', 'th class="recht"', 'class="schalter" role="switch"', 'class="gefahr rechts"',
                "webg.abw_plus", "webg.abw_minus", "webg.nur_entziehen", 'class="sr"', "tbody class=\"ben\"",
                "@media (max-width:820px)", "grid-template-columns:1fr 1fr", "loeschen_frage"):
         self.assertIn(t.replace('\\"', '"'), W.KONTO.replace('\\"', '"'), t)
      # Spaltenzahl: Name + Rolle + Rechte + Aktiv = colspan der Aktionszeile / column count = colspan of the actions
      self.assertIn("colspan=\"' + (rl.length + 3)", W.KONTO)

   def test_einfach_nur_entziehen(self):
      """Die Seite sperrt bei „Einfach“ genau die Rechte außerhalb der Rolle – wie der Dienst.
      the page disables exactly the rights outside the role for "Simple" – like the service."""
      from pyalc7t import konto as K, webseiten as W
      self.assertIn('gesp = einf && !soll', W.KONTO)
      self.assertEqual(K.rechte_aus("einfach", {"akkus": True, "drucken": False}), {"lesen", "steuern"})

   def test_matrix_daten_vom_dienst(self):
      """GET benutzer liefert alles, was die Matrix braucht (rechte, rollenrechte, einzel, aktiv).
      GET benutzer returns everything the matrix needs."""
      srv, k = desktop_server()
      try:
         k.benutzer_anlegen("anna", "anna-anna-anna", "einfach", rechte=dict(drucken=False))
         k.benutzer_anlegen("bert", "bert-bert-bert", "bediener", rechte=dict(einstellungen=True))
         s = k.anmelden("chef", "chef-chef-chef", "127.0.0.1", "Test")
         c, d = hole(srv.port(), "/api/v1/benutzer", schl=s)
         self.assertEqual(c, 200, d)
         from pyalc7t import konto as K
         self.assertEqual(list(d["rechte"]), [r for r, _ in K.RECHTE])
         b = {x["name"]: x for x in d["benutzer"]}
         self.assertNotIn("drucken", b["anna"]["rechte"])
         self.assertIn("einstellungen", b["bert"]["rechte"])
         self.assertNotIn("einstellungen", d["rollenrechte"]["bediener"])
      finally:
         srv.stoppen()


class C_Einrichtung(unittest.TestCase):
   """Hinweis im Desktop-Betrieb und Menüpunkt „Einrichtung“ im Dienst.
   hint in desktop mode and the "setup" menu item in the service."""

   def test_desktop_hinweis_mit_echten_menues(self):
      """Desktop-Betrieb: einrichtung/stand meldet desktop; /konto zeigt den Hinweis; die Menünamen im Hinweis gibt
      es wirklich im Programm. / desktop mode: stand says desktop; /konto shows the hint; the menu names exist."""
      from pyalc7t import texte as T
      srv, k = desktop_server()
      try:
         c, st = hole(srv.port(), "/api/v1/einrichtung/stand", schl=None)
         self.assertTrue(st.get("desktop"))
         c, html = hole(srv.port(), "/konto", schl=None)
         self.assertIn('id="einrichtung"', html)
         self.assertIn("webg.desktop_hinweis", html)
         self.assertIn('href = "/konto#einrichtung"', html)          # Menüpunkt im Desktop-Betrieb / menu item
         self.assertEqual(hole(srv.port(), "/einrichtung", schl=None)[0], 404)
      finally:
         srv.stoppen()
      hin = T.t("webg.desktop_hinweis", "de")
      # Mac-App 0.9.3.1: Menünamen kommen aus dem Katalog – Schlüssel im Code, deutscher Wert im Hinweis.
      # 0.9.3.1: menu names come from the catalogue – key in the code, German value in the hint.
      for datei, aufruf, schl, wert in (
            ("alcwidgets.py", "setText", "c_alcwidgets.einstellungen", "Einstellungen …"),
            ("schnittstellendialog.py", "QAction", "c_schnittstellendialog.schnittstellen_http_mqtt_home_assistant",
             "Schnittstellen (HTTP, MQTT, Home Assistant, AGFEO) …"),
            ("etiketten.py", "addAction", "c_etiketten.akku_etiketten_drucken", "Akku-Etiketten drucken …")):
         self.assertRegex(lesen(datei), r'%s\(T\.t\("%s"\)' % (aufruf, re.escape(schl)))
         self.assertEqual(T.t(schl, "de"), wert)
         self.assertIn("„%s“" % wert, hin)
      self.assertIn('QtWidgets.QMenu(T.t("c_pyalc7tmain.akkus")', lesen("pyalc7tmain.py"))
      self.assertEqual(T.t("c_pyalc7tmain.akkus", "de"), "Akkus")
      self.assertIn('addMenu(T.t("c_alcwidgets.datei"))', lesen("alcwidgets.py"))
      self.assertEqual(T.t("c_alcwidgets.datei", "de"), "Datei")
      self.assertIn("Einstellungen", T.t("webg.desktop_hinweis", "en"))   # Menünamen bleiben deutsch / stay German

   def test_menuepunkt_im_dienst(self):
      """Dienst: Menüpunkt „Einrichtung“ auf allen vollen Seiten; sichtbar für Recht einstellungen ODER
      aktualisieren; nur „aktualisieren“ → Konfiguration 403, Aktualisierungs-Schritt erreichbar.
      service: menu item on all full pages; visible for einstellungen OR aktualisieren; only aktualisieren → config 403,
      update step reachable."""
      from pyalc7t import einrichtung as E, httpdienst as H, zustand as Z, webseiten as W
      d = tempfile.mkdtemp(dir=os.environ["HOME"])
      e = E.Einrichtung(os.path.join(d, "Dienst.toml"))
      e.konfig_schreiben(e.grundkonfig())
      e.passwort_erst("chef-chef-chef", "chef")
      e.konto.einrichtung_abschliessen()
      e.konto.benutzer_anlegen("toni", "toni-toni-toni", "betrachter", rechte=dict(aktualisieren=True))
      z = Z.Zustand(); z.setzen([], {})
      srv = H.Server(z, dict(e.konfig()["http"], port=0, heimnetz=False), e)
      srv.starten()
      try:
         for p in VOLL:
            c, html = hole(srv.port(), p, schl=None)
            self.assertEqual(c, 200, p)
            nav = html[html.index('<nav class="haupt">'):html.index("</nav>")]
            self.assertIn('id="nav_einr" href="/einrichtung"', nav, p)
         self.assertFalse(hole(srv.port(), "/api/v1/einrichtung/stand", schl=None)[1].get("desktop"))
         s = e.konto.anmelden("toni", "toni-toni-toni", "127.0.0.1", "Test")
         c, ich = hole(srv.port(), "/api/v1/ich", schl=s)
         self.assertIn("aktualisieren", ich["rechte"]); self.assertNotIn("einstellungen", ich["rechte"])
         self.assertEqual(hole(srv.port(), "/api/v1/einrichtung/konfig", schl=s)[0], 403)
         c, html = hole(srv.port(), "/einrichtung", schl=None)
         self.assertEqual(c, 200)
         self.assertIn('x[0] === "s_akt"', html)
         self.assertIn("webg.nur_aktualisieren", html)
      finally:
         srv.stoppen()
      js = W.GEMEINSAM_JS
      self.assertIn('re.includes("einstellungen") || re.includes("aktualisieren")', js)


if __name__ == "__main__":
   unittest.main()
